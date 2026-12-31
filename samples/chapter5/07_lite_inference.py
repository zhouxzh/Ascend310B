"""第5章样例 7：MindSpore Lite 端侧推理边界。

MindSpore Lite 是与全量 MindSpore 独立的运行时，有自己的版本与模型格式要求。
CPU 和 Ascend 后端分别在独立子进程加载工件。使用 --predict 时，两个后端执行同一组输入，
父进程比较实际输出，并记录原生信号和失败阶段。
"""

from __future__ import annotations

import argparse
import math
import os
import signal
from pathlib import Path

from chapter5_utils import (
    BLOCKED,
    PASS,
    emit_result,
    ensure_output_dir,
    first_ascend_message,
    parse_last_result,
    print_section,
    run_isolated,
    tail_lines,
    write_json,
)

LITE_PROBE = """
import faulthandler
import json
import os

faulthandler.enable()
print("STAGE import", flush=True)
import mindspore_lite as mslite

compiler_path = {compiler_path!r}
compiler = None
if compiler_path:
    print("STAGE load_cann_compiler", flush=True)
    import ctypes
    compiler = ctypes.CDLL(compiler_path, mode=os.RTLD_NOW | os.RTLD_GLOBAL | os.RTLD_DEEPBIND)

path = {mindir!r}
context = mslite.Context()
context.target = ["{target}"]
{device_line}

model = mslite.Model()
stage = "build_from_file"
print("STAGE " + stage, flush=True)
try:
    model.build_from_file(path, mslite.ModelType.MINDIR, context)
    inputs = model.get_inputs()
    info = [{{"name": item.name, "shape": list(item.shape), "dtype": str(item.dtype)}} for item in inputs]
    prediction = None
    if {predict!r}:
        stage = "predict"
        print("STAGE " + stage, flush=True)
        import numpy as np
        if len(inputs) != 1 or list(inputs[0].shape) != [1, 4]:
            raise ValueError("The chapter prediction requires one input with shape [1, 4]")
        dtypes = {{mslite.DataType.FLOAT16: np.float16, mslite.DataType.FLOAT32: np.float32}}
        data = np.asarray([[1.0, -0.5, 0.25, 2.0]], dtype=dtypes[inputs[0].dtype])
        inputs[0].set_data_from_numpy(data)
        outputs = model.predict(inputs)
        if len(outputs) != 1 or list(outputs[0].shape) != [1, 1]:
            raise ValueError("The chapter prediction requires one output with shape [1, 1]")
        prediction = float(outputs[0].get_data_to_numpy().item())
except Exception as exc:
    print("RESULT " + json.dumps({{"status": "fail", "stage": stage,
                                   "error": (type(exc).__name__ + ": " + str(exc))[:400]}}))
    raise SystemExit(0)

print("RESULT " + json.dumps({{"status": "pass", "stage": stage, "inputs": info,
                               "prediction": prediction, "compiler_path": compiler_path,
                               "version": getattr(mslite, "__version__", "unknown"), "file": mslite.__file__}}))
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Probe the MindSpore Lite MindIR/Ascend boundary.")
    parser.add_argument("--mindir", default="outputs/chapter5_linear.mindir", help="MindIR path (default: 06 output).")
    parser.add_argument("--device-id", type=int, default=0, help="Ascend device id.")
    parser.add_argument("--cann8-load-fe", action="store_true", help="Load the active CANN 8.0.0 compiler in the Lite Ascend child before build.")
    parser.add_argument("--predict", action="store_true", help="Run the chapter's fixed [1, 4] input and compare CPU and Ascend output.")
    parser.add_argument("--output", default="07_lite_inference.json", help="JSON report file name under outputs/.")
    return parser.parse_args()


def cann8_compiler_path() -> Path:
    root = os.environ.get("ASCEND_TOOLKIT_HOME") or os.environ.get("ASCEND_HOME_PATH")
    if not root:
        raise ValueError("Source the CANN 8.0.0 Toolkit set_env.sh before using --cann8-load-fe")
    root = Path(root).resolve()
    version_file = root / "aarch64-linux/ascend_toolkit_install.info"
    compiler = root / "lib64/plugin/opskernel/libfe.so"
    if not version_file.is_file() or "version=8.0.0" not in version_file.read_text(encoding="utf-8").splitlines():
        raise ValueError(f"--cann8-load-fe requires CANN 8.0.0, checked {version_file}")
    if not compiler.is_file():
        raise ValueError(f"CANN compiler was not found at {compiler}")
    return compiler.resolve()


def run_lite_probe(mindir: Path, target: str, device_id: int, *, predict: bool, compiler: Path | None = None) -> dict[str, object]:
    device_line = f"context.ascend.device_id = {device_id}" if target == "ascend" else ""
    code = LITE_PROBE.format(
        mindir=str(mindir), target=target, device_line=device_line, predict=predict,
        compiler_path=str(compiler) if compiler else "",
    )
    child = run_isolated(code, timeout=300)
    payload = parse_last_result(child["stdout"] or "")
    combined = (child["stderr"] or "") + (child["stdout"] or "")
    stage = (payload or {}).get("stage")
    if not stage:
        stage = next((line[6:] for line in reversed(combined.splitlines()) if line.startswith("STAGE ")), "startup")
    if child["returncode"] == 0 and payload and payload.get("status") == PASS:
        return {"target": target, "returncode": 0, **payload}
    return {
        "target": target,
        "status": BLOCKED,
        "stage": stage,
        "returncode": child["returncode"],
        "timeout": child.get("timeout", False),
        "error": (payload or {}).get("error", ""),
        "message": tail_lines(combined, 6),
        "diagnostic": first_ascend_message(combined),
    }


def find_diagnostic(probe: dict[str, object]) -> str:
    stage = probe.get("stage", "startup")
    if probe.get("timeout"):
        return f"Lite {stage} timed out"
    returncode = probe.get("returncode")
    if isinstance(returncode, int) and returncode < 0:
        try:
            return f"Lite {stage} terminated by {signal.Signals(-returncode).name}"
        except ValueError:
            return f"Lite {stage} terminated by signal {-returncode}"
    text = " ".join(str(probe.get(key, "")) for key in ("error", "message", "diagnostic"))
    for marker in ("mind ir version", "MindIR", "not support", "Fail to support"):
        if marker.lower() in text.lower():
            for line in text.replace(" | ", "\n").splitlines():
                if marker.lower() in line.lower():
                    return line.strip()[:300]
    return str(probe.get("error") or probe.get("diagnostic") or probe.get("message") or "")[:300]


def main() -> int:
    args = parse_args()

    output_dir = ensure_output_dir()
    mindir_path = Path(args.mindir)
    if not mindir_path.is_absolute():
        mindir_path = Path(__file__).resolve().parent / mindir_path

    print_section("lite runtime")
    print(f"mindir: {mindir_path} (exists={mindir_path.exists()})")
    setup_error = ""
    compiler = None
    if args.cann8_load_fe:
        try:
            compiler = cann8_compiler_path()
        except (ValueError, OSError) as exc:
            setup_error = str(exc)

    if not mindir_path.is_file() or setup_error:
        report = {
            "mindir": str(mindir_path),
            "mindir_exists": mindir_path.is_file(),
            "status": BLOCKED,
            "note": setup_error or "run 06_checkpoint_mindir.py first to produce the MindIR artifact",
        }
        report_path = write_json(output_dir / args.output, report)
        emit_result("07_lite_inference", BLOCKED, {"report": str(report_path)}, note=report["note"])
        return 1

    print_section("cpu backend (artifact/format check)")
    cpu_probe = run_lite_probe(mindir_path, "cpu", args.device_id, predict=args.predict)
    print(f"cpu {cpu_probe['stage']}: {cpu_probe['status'].upper()} rc={cpu_probe['returncode']} {find_diagnostic(cpu_probe)}")

    print_section("ascend backend")
    ascend_probe = run_lite_probe(mindir_path, "ascend", args.device_id, predict=args.predict, compiler=compiler)
    print(f"ascend {ascend_probe['stage']}: {ascend_probe['status'].upper()} rc={ascend_probe['returncode']}")
    if ascend_probe["status"] != PASS:
        print(str(ascend_probe.get("message", ""))[:400])

    numeric_match = None
    if args.predict and all(probe["status"] == PASS for probe in (cpu_probe, ascend_probe)):
        values = (cpu_probe["prediction"], ascend_probe["prediction"])
        numeric_match = all(map(math.isfinite, values)) and math.isclose(*values, rel_tol=0.0, abs_tol=1e-3)
        print(f"cpu={cpu_probe['prediction']}, ascend={ascend_probe['prediction']}, match={numeric_match}")
    passed = ascend_probe["status"] == PASS and (not args.predict or numeric_match is True)
    status = PASS if passed else BLOCKED
    note = "" if passed else (find_diagnostic(ascend_probe) or find_diagnostic(cpu_probe) or "prediction mismatch")
    lite = {key: ascend_probe.get(key) or cpu_probe.get(key) for key in ("version", "file")}

    report = {
        "mindir": str(mindir_path),
        "mindir_exists": True,
        "mindir_bytes": mindir_path.stat().st_size,
        "lite": lite,
        "cpu_probe": cpu_probe,
        "ascend_probe": ascend_probe,
        "numeric_match": numeric_match,
        "status": status,
        "note": note,
    }
    report_path = write_json(output_dir / args.output, report)

    emit_result(
        "07_lite_inference",
        status,
        {
            "report": str(report_path),
            "lite_version": lite["version"],
            "mindir_bytes": mindir_path.stat().st_size,
            "cpu_build": PASS if cpu_probe["stage"] == "predict" else cpu_probe["status"],
            "ascend_build": PASS if ascend_probe["stage"] == "predict" else ascend_probe["status"],
            "cpu_stage": cpu_probe["stage"],
            "ascend_stage": ascend_probe["stage"],
            "ascend_returncode": ascend_probe.get("returncode"),
            "numeric_match": numeric_match,
        },
        note=str(note)[:300],
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
