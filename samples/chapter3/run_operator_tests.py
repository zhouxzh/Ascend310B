"""Run all Chapter 3 operator and AlexNet cases in separate pytest processes."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path


CHAPTER = Path(__file__).resolve().parent
SUITES = {
    "operators": (
        "test/test_float16_ops.py",
        "test/test_nn_layers_float16.py",
        "test/test_float32_ops.py",
        "test/test_nn_layers_float32.py",
    ),
    "alexnet": (
        "AlexNet/test/test_alexnet_layers_fp16.py",
        "AlexNet/test/test_alexnet_layers_fp32.py",
    ),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("all", *SUITES), default="all")
    parser.add_argument("--timeout", type=int, default=900, help="Seconds allowed for each test file.")
    parser.add_argument("--keep-npu-dtype", action="store_true", help="Use the original dtype compile policy for FP32 files.")
    parser.add_argument("--output-dir", type=Path, default=CHAPTER / "outputs/operator-tests")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be positive")

    env = os.environ.copy()
    env.update(PYTHONNOUSERSITE="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "TE_PARALLEL_COMPILER", "MAX_COMPILE_CORE_NUMBER"):
        env.setdefault(name, "1")
    preflight = subprocess.run(
        [sys.executable, str(CHAPTER / "check_environment.py"), "--profile", "operators"],
        env=env,
    )
    if preflight.returncode:
        return preflight.returncode

    args.output_dir.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=args.output_dir.resolve()))
    selected = SUITES.values() if args.suite == "all" else (SUITES[args.suite],)
    records = []
    report = run_dir / "summary.json"
    for group in selected:
        for test_file in group:
            label = Path(test_file).stem
            log = run_dir / f"{label}.log"
            env["ASCEND310_PYTEST_LOG"] = str(run_dir / f"{label}.progress.log")
            command = [
                "timeout", "--kill-after=10s", f"{args.timeout}s",
                sys.executable, "-u", "-m", "pytest", "-p", "no:cacheprovider",
                "-vv", "--tb=short", "--durations=10", f"--junitxml={run_dir / (label + '.xml')}",
                str(CHAPTER / test_file),
            ]
            if args.keep_npu_dtype and ("float32" in label or "fp32" in label):
                command.append("--keep-npu-dtype")
            print(f"RUN {test_file} -> {log}", flush=True)
            started = time.monotonic()
            with log.open("w", encoding="utf-8") as output:
                completed = subprocess.run(command, cwd=run_dir, env=env, stdout=output, stderr=subprocess.STDOUT)
            record = {
                "file": test_file,
                "exit_code": completed.returncode,
                "elapsed_seconds": round(time.monotonic() - started, 2),
                "keep_npu_dtype": "--keep-npu-dtype" in command,
                "log": log.name,
            }
            records.append(record)
            report.write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
            print(f"EXIT {test_file} {completed.returncode} ({record['elapsed_seconds']} s)", flush=True)
    print(f"Summary: {report}")
    return 0 if all(record["exit_code"] == 0 for record in records) else 1


if __name__ == "__main__":
    sys.exit(main())
