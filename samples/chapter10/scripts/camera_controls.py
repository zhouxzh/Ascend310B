"""V4L2 临时控制。读回失败时停止实验，并保留恢复记录。"""
from contextlib import contextmanager
import json
from pathlib import Path
import re
import subprocess


def ctl(index, *args):
    return subprocess.check_output(["v4l2-ctl", "-d", str(index), *args], text=True, timeout=5)


def inspect(index):
    result = {}
    for line in ctl(index, "--list-ctrls-menus").splitlines():
        match = re.match(r"\s*(\w+) 0x.*?: (.*)", line)
        if match:
            name, details = match.groups()
            if any(k in name for k in ("exposure", "gain", "white_balance")):
                result[name] = {k: int(v) for k, v in re.findall(r"(\w+)=(-?\d+)", details)}
    return result


def values(index):
    return {k: v.get("value") for k, v in inspect(index).items()}


def options(parser):
    parser.add_argument("--exposure-mode", choices=["native", "manual"], default="native")
    parser.add_argument("--exposure-value", type=int)


def requested(args, caps):
    changes = {}
    if args.fixed_cadence:
        changes["exposure_auto_priority"] = 0
    if args.exposure_mode == "manual":
        value = args.exposure_value
        limits = caps.get("exposure_absolute", {})
        if (value is None or not limits.get("min", 1) <= value <= limits.get("max", 0)
                or (value-limits["min"]) % limits.get("step", 1)):
            raise ValueError("手动曝光值无效")
        changes.update(exposure_auto=1, exposure_absolute=value)
    elif args.exposure_value is not None:
        raise ValueError("曝光值仅限手动模式")
    if any("value" not in caps.get(k, {}) for k in changes):
        raise ValueError("缺少摄像头控制项")
    return changes


@contextmanager
def temporary(args, log=None):
    index = args.camera
    caps = inspect(index)
    changes = requested(args, caps)
    before = {k: v.get("value") for k, v in caps.items()}
    record = dict(device=index, name=Path(f"/sys/class/video4linux/video{index}/name").read_text().strip(),
                  before=before, requested=changes)

    def save():
        if log:
            with log.open("a", encoding="utf8") as out:
                print(json.dumps(record), file=out)

    save()
    changed = []
    try:
        for key, value in changes.items():
            ctl(index, "-c", f"{key}={value}")
            changed.append(key)
        record["active"] = values(index)
        if not changes.items() <= record["active"].items():
            raise RuntimeError("曝光控制读回不符")
        save()
        yield record
    finally:
        errors = []
        for key in reversed(changed):
            try:
                ctl(index, "-c", f"{key}={before[key]}")
            except subprocess.SubprocessError:
                errors.append(key)
        record["after"] = values(index)
        record["restored"] = not errors and all(record["after"].get(k) == before[k] for k in changed)
        save()
        if not record["restored"]:
            raise RuntimeError("摄像头控制未恢复，请核对原值")
