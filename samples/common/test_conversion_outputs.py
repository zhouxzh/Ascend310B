import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest


def load_script(path):
    spec = importlib.util.spec_from_file_location("conversion", Path(__file__).resolve().parents[1] / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_second_conversion_missing_preserves_face_pair(tmp_path, monkeypatch):
    m = load_script("case1/scripts/prepare_models.py")
    monkeypatch.setattr(m, "CASE_ROOT", tmp_path)
    monkeypatch.setattr(m, "native_target", lambda *args: ("8T", "Ascend310B4"))
    monkeypatch.setattr(m, "download", lambda *args: None)
    monkeypatch.setattr(sys, "argv", ["prepare", "--tier", "8T", "--convert-only", "--force"])
    out = tmp_path / "models/om/8T"
    out.mkdir(parents=True)
    for name in ("face_detection.om", "face_recognition.om"):
        (out / name).write_bytes(b"original")

    def run(cmd, check):
        prefix = Path(next(arg.split("=", 1)[1] for arg in cmd if arg.startswith("--output=")))
        if prefix.name == "face_detection":
            prefix.with_suffix(".om").write_bytes(b"new")

    monkeypatch.setattr(m, "subprocess", SimpleNamespace(run=run))
    with pytest.raises(RuntimeError, match="face_recognition"):
        m.main()
    assert [p.read_bytes() for p in out.iterdir()] == [b"original", b"original"]


def test_ssd_stale_om_not_accepted(tmp_path, monkeypatch):
    m = load_script("case2/scripts/convert_onnx_to_om.py")
    monkeypatch.setattr(sys, "argv", ["convert", "--force", "--soc-version", "Ascend310B1"])
    source = tmp_path / "ssd320.v2.onnx"
    source.touch()
    om = source.with_suffix(".om")
    om.write_bytes(b"original")
    monkeypatch.setattr(m, "subprocess", SimpleNamespace(run=lambda *a, **k: SimpleNamespace(returncode=0)))
    assert not m.convert_one(source, tmp_path, m.parse_args())
    assert om.read_bytes() == b"original"
