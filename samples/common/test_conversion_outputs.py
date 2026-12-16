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


@pytest.mark.parametrize("existing", [False, True])
def test_face_pair_install_rollback(tmp_path, monkeypatch, existing):
    module = load_script("case1/scripts/prepare_models.py")
    work = tmp_path / "new"
    work.mkdir()
    names = ["detection.om", "recognition.om"]
    for name in names:
        (work / name).write_bytes(b"candidate")
        if existing:
            (tmp_path / name).write_bytes(b"previous")
    replace = Path.replace

    def fail_second(path, dest):
        if path == work / names[1]:
            raise OSError("replace failed")
        return replace(path, dest)

    monkeypatch.setattr(Path, "replace", fail_second)
    with pytest.raises(OSError, match="replace failed"):
        module.install_pair(work, tmp_path, names)
    for name in names:
        if existing:
            assert (tmp_path / name).read_bytes() == b"previous"
        else:
            assert not (tmp_path / name).exists()
    assert not list(tmp_path.glob("*.bak"))
