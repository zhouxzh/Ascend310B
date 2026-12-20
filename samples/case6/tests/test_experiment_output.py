from pathlib import Path
import hashlib
import json
import sys

import pytest
import prepare_models as prep
from vision import scene_classifier as scene


def test_training_status_requires_matching_artifact(tmp_path):
    model = tmp_path / "scene.pth"
    model.write_bytes(b"random weights")
    assert scene.head_status(model) == "unknown"
    model.with_suffix(".pth.json").write_text(json.dumps({
        "head": "random", "sha256": hashlib.sha256(model.read_bytes()).hexdigest()
    }))
    assert scene.head_status(model) == "random"
    model.write_bytes(b"replacement weights")
    assert scene.head_status(model) == "unknown"


def test_experiment_isolation(tmp_path, monkeypatch):
    release = tmp_path / "onnx/resnet18_scene.onnx"
    om = tmp_path / "om/20T/resnet18_scene.om"
    pth = tmp_path / "checkpoints/resnet18_scene.pth"
    for path in (release, om, pth):
        path.parent.mkdir(parents=True)
        path.write_bytes(b"original")
    root = tmp_path / "experiments/scene"
    monkeypatch.setattr(prep, "EXPERIMENT_DIR", root)
    monkeypatch.setattr(prep, "MODEL_DIR", str(tmp_path))
    monkeypatch.setattr(prep, "PTH_MODEL_PATH", str(pth))
    monkeypatch.setattr(prep, "ONNX_MODEL_PATH", str(release))
    monkeypatch.setattr(prep, "get_soc_version", lambda: "Ascend310B1")
    monkeypatch.setattr(prep, "export_onnx", lambda p: Path(p).write_bytes(b"experiment"))
    monkeypatch.setattr(prep, "convert_om", lambda src, dst, soc: Path(dst).write_bytes(Path(src).read_bytes()))
    monkeypatch.setattr(sys, "argv", ["prepare_models.py", "--force"])
    prep.main()
    assert (root / release.relative_to(tmp_path)).read_bytes() == b"experiment"
    assert (root / om.relative_to(tmp_path)).read_bytes() == b"experiment"
    assert all(p.read_bytes() == b"original" for p in (release, om, pth))


def test_missing_experiment_does_not_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(scene, "USE_EXPERIMENT", True)
    monkeypatch.setattr(scene, "OM_MODEL_PATH", str(tmp_path / "missing.om"))
    with pytest.raises(FileNotFoundError):
        scene.SceneClassifier()


def test_existing_checkpoint_cannot_fill_missing_release(monkeypatch, tmp_path):
    weights = tmp_path / "trained.pth"
    weights.write_bytes(b"saved")
    monkeypatch.setattr(prep, "PTH_MODEL_PATH", str(weights))
    monkeypatch.setattr(prep, "ONNX_MODEL_PATH", str(tmp_path / "release.onnx"))
    monkeypatch.setattr(sys, "argv", ["prepare_models.py", "--onnx-only"])
    with pytest.raises(SystemExit) as exc:
        prep.main()
    assert exc.value.code == 2
    assert not (tmp_path / "release.onnx").exists()
