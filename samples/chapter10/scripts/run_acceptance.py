"""在板端按实测档位运行，始终为每次实验新建证据目录。"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from urllib.request import urlopen
from urllib.error import URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.download_models import checked, detect_tier, MODELS_BY_PROFILE
from scripts.verify_evidence import verify, checksums
from scripts import camera_controls
from release import inventory


def select_tier(actual, expected):
    if actual not in ("8T", "20T") or expected and expected != actual:
        raise ValueError("硬件档位与参数不符")
    return actual


def business(kind, output, code, tier, profile):
    if output["tier"] != tier or output["profile"] != profile or code not in (0, 1):
        raise ValueError("结果身份或退出码异常")
    if len(output["counts"]) != (150 if kind == "video" else 52):
        raise ValueError("回放不完整")
    ok = output["passed"] if kind == "video" else (
        output["missed"] == output["false"] == output["repeats"] == 0 and output["delays_ms"] == [600, 600])
    if ok != (code == 0):
        raise ValueError("退出码与业务结果不符")
    return dict(output, passed=ok)


def monitor(proc, path, port, profile):
    with path.open("x") as out:
        while proc.poll() is None:
            try:
                with urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as r:
                    h = json.load(r)
                if h["profile"] != profile or h.get("pid") != proc.pid:
                    raise ValueError("服务身份不匹配")
                with urlopen(f"http://127.0.0.1:{port}/preview.jpg", timeout=2) as r:
                    jpeg = r.read(2) == b"\xff\xd8"
                rss = next(x for x in Path(f"/proc/{proc.pid}/status").read_text().splitlines()
                           if x.startswith("VmRSS:"))
                npu = subprocess.check_output(["npu-smi", "info"], text=True, timeout=10)
                print(json.dumps(dict(health=h, jpeg=jpeg, rss=rss, npu=npu,
                                      cpu=Path("/proc/stat").read_text().splitlines()[0])), file=out, flush=True)
            except ConnectionError:
                # 最后一帧发布后 HTTP 服务先关闭，等子进程释放设备并核对退出码。
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired as exc:
                    raise RuntimeError("监控连接在运行中断开") from exc
                return
            except (URLError, TimeoutError, FileNotFoundError):
                pass
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass


def run(args, root, tier, results):
    def execute(key, *cmd, watch=False):
        with (root/"commands.jsonl").open("a") as f:
            print(json.dumps(cmd), file=f)
        with (root/(key+".log")).open("x") as out, (root/(key+".err")).open("x") as err:
            with subprocess.Popen(cmd, cwd=ROOT, stdout=out, stderr=err) as proc:
                try:
                    if watch:
                        monitor(proc, root/(key+".monitor"), args.port, key.split("-")[0])
                    return proc.wait()
                finally:
                    if proc.poll() is None:
                        proc.send_signal(signal.SIGINT)
                        proc.wait(20)

    def write(name, data):
        (root/(name+".json")).write_text(json.dumps(data, indent=2, allow_nan=False))

    if execute("environment", "bash", "scripts/collect_system_status.sh"):
        raise RuntimeError("环境检查失败")
    profiles = args.profile or list(MODELS_BY_PROFILE)
    write("inventory", {p: inventory(tier, p) for p in profiles})
    for p in profiles:
        checked(tier, p)
    results["preflight"] = dict(passed=True)
    opts = ["--fixed-cadence"] if args.fixed_cadence else []
    if args.exposure_mode == "manual":
        opts += ["--exposure-mode", "manual", "--exposure-value", str(args.exposure_value)]
    py = sys.executable
    if args.suite in ("capture", "full"):
        for i in range(3):
            key = f"capture-{i+1}"
            if execute(key, py, "scripts/measure_capture.py", "--log", str(root/(key+".controls")), *opts):
                raise RuntimeError(key)
            results[key] = dict(passed=True, samples=[json.loads(x) for x in (root/(key+".log")).read_text().splitlines()])
    for p in profiles:
        if args.suite in ("events", "full"):
            for kind in ("video", "events"):
                key = f"{p}-{kind}"
                code = execute(key, py, f"scripts/check_{kind}.py", "--profile", p)
                lines = [x for x in (root/(key+".log")).read_text().splitlines() if x.startswith("{")]
                if not lines:
                    raise RuntimeError(key+" 未生成业务记录")
                results[key] = business(kind, json.loads(lines[-1]), code, tier, p)
        jobs = []
        if args.suite in ("performance", "full"):
            jobs += [(str(i), 350, 50) for i in range(1, 4)]
        if args.suite == "smoke":
            jobs.append(("smoke", 10, 0))
        if args.suite in ("steady", "full") and (args.profile or p in ("optimized", "lut")):
            jobs.append(("steady", args.frames, 50))
        for label, frames, warmup in jobs:
            key = f"{p}-{label}"
            print(root.name, key, flush=True)
            path = root/(key+".jsonl")
            watch = label == "steady"
            if execute(key, py, "app.py", "--port", str(args.port), "--profile", p, *opts,
                       "--frames", str(frames), "--report", str(path), watch=watch):
                raise RuntimeError(key)
            item = verify(path, tier, p, warmup)
            if frames != item["conditions"]["frames"]:
                raise ValueError("计划帧数不符")
            if watch:
                samples = [json.loads(x) for x in (root/(key+".monitor")).read_text().splitlines()]
                if (len(samples) < 2 or any(not s["jpeg"] or s["health"]["run_id"] !=
                        item["conditions"]["run_id"] for s in samples)
                        or samples[-1]["health"]["processed"] <= samples[0]["health"]["processed"]):
                    raise ValueError("预览或进度复核失败")
            write(key, item)
            if args.suite == "smoke":
                results[key+"-execution"] = dict(passed=True, frames=frames)
            else:
                results[key] = item


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", required=True, choices=["preflight","smoke","capture","performance","events","steady","full"])
    parser.add_argument("--tier", choices=["8T","20T"])
    parser.add_argument("--profile", choices=MODELS_BY_PROFILE, action="append")
    parser.add_argument("--port", type=int, default=7810)
    parser.add_argument("--frames", type=int, default=5400)
    parser.add_argument("--fixed-cadence", action="store_true")
    camera_controls.options(parser)
    a = parser.parse_args()
    if a.frames < 5400 or len(set(a.profile or [])) != len(a.profile or []):
        parser.error("持续测试至少 5400 帧，配置不可重复")
    if os.getenv("CONDA_DEFAULT_ENV") != "ascend" or os.getenv("PYTHONNOUSERSITE") != "1":
        parser.error("需激活 ascend 并隔离用户包")
    tier = select_tier(detect_tier(), a.tier)
    root = ROOT/"docs/evidence"/tier/"dual23"/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ-")+a.suite)
    if root.resolve() != root:
        raise ValueError("拒绝重定向目录")
    root.mkdir(parents=True)
    print(root, flush=True)
    results = {}
    status = "INVALID"
    error = None
    try:
        if a.suite not in ("preflight", "events"):
            camera_controls.requested(a, camera_controls.inspect(0))
        run(a, root, tier, results)
        status = "PASS" if all(r["passed"] for r in results.values()) else "FAIL"
    except (ValueError, KeyError, TypeError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        error = str(exc)
        if isinstance(exc, (OSError, RuntimeError, subprocess.SubprocessError)):
            status = "BLOCKED"
    finally:
        data = dict(tier=tier, args=vars(a), status=status, results=results, error=error)
        (root/"summary.json").write_text(json.dumps(data, indent=2, allow_nan=False))
        (root/"summary.md").write_text(f"# {tier} {a.suite} {status}\n\n"+"\n".join(
            f"- {k} {'通过' if v['passed'] else '未通过'}" for k,v in results.items()), encoding="utf8")
        (root/"checksums.sha256").write_text(checksums(root))
        print(status, error or "", flush=True)
    return {"PASS":0, "FAIL":1, "BLOCKED":2, "INVALID":3}[status]


if __name__ == "__main__":
    sys.exit(main())
