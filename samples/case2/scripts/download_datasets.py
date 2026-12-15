"""下载案例 2 的测试数据。"""
from pathlib import Path
import sys

CASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CASE.parent))
from common.case_assets import run_dataset


if __name__ == "__main__":
    run_dataset(CASE)
