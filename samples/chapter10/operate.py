"""从已核对快照运行。运行时按 Ctrl+C 停止，演练只管理自身子进程。"""
import argparse
import json
import signal
import sqlite3
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

from release import ROOT, release_dir, verify
from scripts.download_models import detect_tier


def command(name, port, demo=False):
    data = verify(name, require_model=True)
    if data["tier"] != detect_tier():
        raise ValueError("清单档位与当前设备不同")
    args = [sys.executable, "-B", "-u", "app.py", "--port", str(port),
            "--profile", data["profile"], "--build", name]
    if demo:
        args.extend(["--demo", "--drill", "--frames", "10"])
    return args, release_dir(name) / "chapter10", data


def last_id():
    db = ROOT / "data/demo.sqlite3"
    if not db.exists():
        return 0
    connection = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
    try:
        return connection.execute("SELECT coalesce(max(id),0) FROM events").fetchone()[0]
    finally:
        connection.close()


def accepted(event, rows, tier):
    if not event or len(rows) != 1:
        return False
    return (event["start_ms"] == 0 and event["confirmed_ms"] == 600 and event["count"] > 0
            and rows[0][2:] == [600, event["count"], tier])


def trial(name, port, inject=False):
    before = last_id()
    args, directory, data = command(name, port, True)
    if inject:
        args.append("--inject-miss")
    start = time.monotonic()
    with subprocess.Popen(args, cwd=directory) as proc:
        try:
            first = None
            while proc.poll() is None and time.monotonic() - start < 60:
                time.sleep(.15)
                try:
                    with urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as response:
                        h = json.load(response)
                    if (h.get("build", h["version"]) != name or not h["demo"] or h["inject_miss"] != inject
                            or ("config_sha256" in data and h.get("config_sha256") != data["config_sha256"])
                            or h["model_sha256"] != data["model"]["sha256"]
                            or h["tier"] != data["tier"] or h["profile"] != data["profile"]):
                        raise RuntimeError("端口被其他服务使用")
                    if first is None:
                        first = h["processed"]
                    if h["processed"] != 10:
                        continue
                    with urlopen(f"http://127.0.0.1:{port}/api/events", timeout=2) as response:
                        rows = json.load(response)
                    new = [r for r in rows if r[0] > before]
                    if before and not any(r[0] == before for r in rows):
                        raise RuntimeError("历史事件不可读取")
                    if h["processed"] >= 10:
                        return dict(build=name, first=first, processed=h["processed"],
                                    verified_at=time.monotonic(),
                                    previous=before, new=new, model=h["model"],
                                    model_sha256=h["model_sha256"], injected=inject,
                                    event=h.get("last_event"),
                                    passed=accepted(h.get("last_event"), new, h["tier"]))
                except URLError:
                    continue
            raise RuntimeError("演练未取得第十帧结果")
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                proc.wait(timeout=15)
            if proc.returncode:
                raise RuntimeError(f"服务退出异常 {proc.returncode}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "run", "drill"])
    parser.add_argument("build")
    parser.add_argument("--candidate")
    parser.add_argument("--inject-miss", action="store_true", help="候选演练模拟丢失检测框")
    parser.add_argument("--port", type=int, default=7810)
    parser.add_argument("--fixed-cadence", action="store_true")
    args = parser.parse_args()
    if args.inject_miss and args.action != "drill":
        parser.error("仅 drill 支持故障注入")
    if args.action == "check":
        print(verify(args.build)["model"]["path"])
    elif args.action == "run":
        cmd, directory, _ = command(args.build, args.port)
        if args.fixed_cadence:
            cmd.append("--fixed-cadence")
        import os
        os.chdir(directory)
        os.execv(cmd[0], cmd)
    else:
        if not args.candidate or args.candidate == args.build:
            parser.error("指定不同的 --candidate 快照")
        old = trial(args.build, args.port)
        if not old["passed"]:
            raise RuntimeError(f"基线不通过 {old}")
        try:
            candidate = trial(args.candidate, args.port, args.inject_miss)
        finally:
            start = time.monotonic()
            restored = trial(args.build, args.port)
            seconds = restored["verified_at"]-start
            print(json.dumps(dict(restored=restored, recovery_s=seconds)))
            if not restored["passed"]:
                raise RuntimeError("恢复复测失败")
        ok = (not candidate["new"] and candidate["event"] is None
              if args.inject_miss else candidate["passed"])
        print(json.dumps(dict(baseline=old, candidate=candidate, restored=restored,
                              recovery_s=seconds, drill_passed=ok)))
        if not ok:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
