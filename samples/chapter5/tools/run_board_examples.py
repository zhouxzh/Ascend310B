"""顺序执行第5章全部样例，并把每条 RESULT 汇总成一份板端报告。

    source /usr/local/Ascend/ascend-toolkit/set_env.sh
    python tools/run_board_examples.py

每个样例在子进程中运行，因此样例自身崩溃不会中断整轮测试；汇总报告会记录
命令、退出码与样例输出的 RESULT 行。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

CHAPTER_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = CHAPTER_DIR / "outputs"
sys.path.insert(0, str(CHAPTER_DIR))
from chapter5_utils import run_logged_command

EXAMPLES: list[tuple[str, list[str]]] = [
    ("check_mindspore_env.py", ["--output", "env-report.json"]),
    ("01_tensor_ops.py", []),
    ("02_cell_network.py", []),
    ("03_dataset_pipeline.py", []),
    ("04_graph_mode.py", ["--mode", "pynative", "--output", "04_graph_mode_pynative.json"]),
    ("04_graph_mode.py", ["--mode", "graph", "--output", "04_graph_mode_graph.json"]),
    ("05_autograd_train.py", []),
    ("06_checkpoint_mindir.py", []),
    ("07_lite_inference.py", []),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run every chapter 5 sample and collect RESULT lines.")
    parser.add_argument("--timeout", type=int, default=900, help="Per-example timeout in seconds.")
    parser.add_argument("--only", default="", help="Comma separated script names to run.")
    parser.add_argument("--graph-memory-limit", help="Ascend memory limit passed to both graph-mode examples.")
    parser.add_argument("--cann8-load-fe", action="store_true", help="Use the CANN 8.0.0 compiler initialization path for the Lite prediction example.")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    args.only = {item.strip() for item in args.only.split(",") if item.strip()}
    unknown = args.only - {script for script, _ in EXAMPLES}
    if unknown:
        parser.error(f"unknown example(s): {', '.join(sorted(unknown))}")
    return args


def last_result(output: str) -> dict[str, object] | None:
    for line in reversed(output.splitlines()):
        if line.startswith("RESULT "):
            try:
                payload = json.loads(line[len("RESULT ") :])
            except json.JSONDecodeError:
                return None
            return payload if isinstance(payload, dict) else None
    return None


def main() -> int:
    args = parse_args()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, object]] = []
    for script, extra in EXAMPLES:
        if args.only and script not in args.only:
            continue
        if script == "04_graph_mode.py" and args.graph_memory_limit:
            extra = [*extra, "--max-device-memory", args.graph_memory_limit]
        if script == "07_lite_inference.py" and args.cann8_load_fe:
            extra = [*extra, "--cann8-load-fe", "--predict"]
        command = [sys.executable, str(CHAPTER_DIR / script), *extra]
        print(f"\n=== RUN {script} {' '.join(extra)} ===", flush=True)
        completed = run_logged_command(command, args.timeout, cwd=CHAPTER_DIR)
        output = completed["stdout"]
        exit_code = completed["returncode"]
        if completed["timeout"]:
            print(f"TIMEOUT after {args.timeout}s", flush=True)

        result = last_result(output)
        label = " ".join([script, *extra])
        status = result.get("status", "missing") if result else "missing"
        if completed["timeout"]:
            status = "timeout"
        elif status == "pass" and exit_code != 0:
            status = "fail"
        tail = "\n".join([line for line in output.splitlines() if line.strip()][-6:])
        if tail:
            print(tail, flush=True)
        print(f"--- exit={exit_code} status={status}", flush=True)

        records.append(
            {
                "script": script,
                "args": extra,
                "exit_code": exit_code,
                "result": result,
                "label": label,
                "verdict": status,
                "passed": status == "pass",
            }
        )

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    summary = {
        "timestamp": stamp,
        "python": sys.executable,
        "chapter_dir": str(CHAPTER_DIR),
        "examples": records,
        "verdicts": {record["label"]: record["verdict"] for record in records},
        "missing_verdicts": [record["label"] for record in records if not (record["result"] or {}).get("status")],
    }
    summary_path = OUTPUT_DIR / f"board-run-{stamp}.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print("\n=== summary ===")
    for record in records:
        print(f"{record['label']:<26} exit={record['exit_code']} status={record['verdict']}")
    print(f"summary: {summary_path}")

    return 0 if all(record["passed"] for record in records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
