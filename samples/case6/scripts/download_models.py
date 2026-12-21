"""按 models/manifest.json 从教材公开模型仓库下载并校验案例 6 的固定版本模型。"""
from pathlib import Path
import sys

CASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CASE.parent))
sys.path.insert(0, str(CASE))

from common.model_downloader import main
from vision.semantic_models import MODELS


if __name__ == "__main__":
    main(CASE, model_catalog=MODELS)
