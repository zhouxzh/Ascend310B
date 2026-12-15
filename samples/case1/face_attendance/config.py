"""Filesystem locations shared by the Case 1 runtime components."""


import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.case_assets import om_dir



CASE_ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = om_dir(CASE_ROOT)
DATA_DIR = CASE_ROOT / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "attendance.db"
