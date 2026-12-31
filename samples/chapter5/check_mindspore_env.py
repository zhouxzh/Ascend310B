"""第5章样例 0：报告 MindSpore 环境、版本与导入来源。

本脚本记录版本和导入路径，并在独立 Python 进程中验证 Ascend 加法。板端需要先加载
CANN 环境，再使用与 MindSpore 配套的 Python 解释器运行：

    source /usr/local/Ascend/ascend-toolkit/set_env.sh
    python check_mindspore_env.py
"""

from __future__ import annotations

import argparse
from pathlib import Path

from chapter5_utils import (
    BLOCKED,
    PASS,
    emit_result,
    ensure_output_dir,
    env_snapshot,
    first_ascend_message,
    run_isolated,
    parse_last_result,
    print_section,
    tail_lines,
    write_json,
)

DEVICE_PROBE = """
import json
import mindspore as ms
from mindspore import Tensor, ops
ms.set_context(mode=ms.PYNATIVE_MODE, device_target="Ascend", device_id={device_id})
a = Tensor([1.0, 2.0], ms.{dtype})
value = ops.add(a, a).asnumpy().tolist()
print("RESULT " + json.dumps({{"device": ms.get_context("device_target"), "value": value}}))
"""

IMPORT_PROBE = """
import json
import sys
sys.path.insert(0, {sample_dir!r})
from chapter5_utils import module_probe
print("RESULT " + json.dumps(module_probe({name!r})))
"""


def check_device(device_id, dtype):
    child = run_isolated(DEVICE_PROBE.format(device_id=device_id, dtype=dtype), timeout=180)
    result = parse_last_result(child["stdout"]) or {}
    passed = child["returncode"] == 0 and result == {"device": "Ascend", "value": [2.0, 4.0]}
    diagnostic = first_ascend_message(child["stdout"]) or tail_lines(child["stdout"], 6)
    record = {
        "dtype": dtype,
        "status": PASS if passed else BLOCKED,
        "returncode": child["returncode"],
        "timeout": child["timeout"],
        **result,
    }
    if not passed:
        record["message"] = diagnostic
    print(f"Ascend {dtype} add: {record['status'].upper()} {result.get('value', diagnostic)}")
    return record


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Report MindSpore runtime versions and import origins.")
    parser.add_argument("--device-id", type=int, default=0, help="Ascend device id for the optional device probe.")
    parser.add_argument("--skip-device-probe", action="store_true", help="Only report versions, do not touch the device.")
    parser.add_argument("--output", default="outputs/env-report.json", help="JSON report path.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    print_section("interpreter")
    snapshot = env_snapshot()
    for key in ("python_version", "python_executable", "machine", "python_no_user_site", "cann_toolkit_env"):
        print(f"{key}: {snapshot[key]}")

    print_section("modules")
    modules = {}
    for name in ("mindspore", "mindspore_lite", "mindnlp", "acl"):
        child = run_isolated(
            IMPORT_PROBE.format(name=name, sample_dir=str(Path(__file__).resolve().parent)), timeout=120,
        )
        probe = parse_last_result(child["stdout"]) if child["returncode"] == 0 else None
        if probe is None:
            probe = {"name": name, "found": True, "imported": False,
                     "error": tail_lines(child["stdout"], 6), "returncode": child["returncode"]}
        modules[name] = probe
        if not probe.get("found"):
            print(f"{name}: NOT FOUND")
        elif not probe.get("imported"):
            print(f"{name}: import failed -> {probe.get('error')}")
        else:
            print(f"{name}: {probe.get('version')} <- {probe.get('file')}")

    mindspore_ok = bool(modules["mindspore"].get("imported"))
    device_probe: dict[str, object] = {"skipped": True, "status": "skipped" if args.skip_device_probe else BLOCKED}
    if not args.skip_device_probe and mindspore_ok:
        print_section("ascend device probe")
        fp16 = check_device(args.device_id, "float16")
        fp32 = check_device(args.device_id, "float32")
        device_probe = {"skipped": False, "status": fp16["status"], "fp16": fp16, "fp32": fp32}

    report = {
        "environment": snapshot,
        "modules": modules,
        "device_probe": device_probe,
    }
    report_path = ensure_output_dir() / args.output.split("/")[-1]
    write_json(report_path, report)

    status = PASS if mindspore_ok and device_probe.get("status") == PASS else BLOCKED
    if args.skip_device_probe:
        status = PASS if mindspore_ok else BLOCKED

    emit_result(
        "check_mindspore_env",
        status,
        {
            "report": str(report_path),
            "mindspore": modules["mindspore"].get("version", "missing"),
            "mindspore_file": modules["mindspore"].get("file", ""),
            "mindspore_lite": modules["mindspore_lite"].get("version", "missing"),
            "mindnlp": modules["mindnlp"].get("version", "missing"),
            "acl": modules["acl"].get("version", "missing"),
            "device_probe": device_probe.get("status", "skipped"),
        },
    )
    return 0 if status == PASS else 1


if __name__ == "__main__":
    raise SystemExit(main())
