import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

pytest.importorskip("cv2")
import app
import prepare_models
from vision.scene_classifier import SceneClassifier


def test_rgb_upload_and_overlay(monkeypatch):
    pixels = np.array([[[255, 80, 1]]], dtype=np.uint8)
    detector = Mock()
    detector.detect.return_value = dict(left_lane=None, right_lane=None)
    detector.draw_overlay.side_effect = lambda bgr, _: bgr.copy()
    sc = Mock(use_npu=False, random_head=True)
    sc.classify.return_value = dict(label_cn="测试", label_en="test", confidence=.8, all_probs=[])
    monkeypatch.setattr(app, "_detector", detector)
    monkeypatch.setattr(app, "_classifier", sc)
    result, message = app.perceive(pixels)
    np.testing.assert_array_equal(sc.classify.call_args.args[0], pixels[..., ::-1])
    np.testing.assert_array_equal(detector.detect.call_args.args[0], pixels[..., ::-1])
    np.testing.assert_array_equal(result, pixels)
    assert "随机" in message


@pytest.mark.parametrize("output", [[0, 1], [0, 0, 0, 0, np.nan]])
def test_bad_logits_rejected(monkeypatch, output):
    monkeypatch.setattr(SceneClassifier, "_init_backend", lambda self: None)
    sc = SceneClassifier()
    sc.use_npu = True
    sc._om_model = SimpleNamespace(execute=lambda _: [np.array(output, np.float32)])
    with pytest.raises(RuntimeError, match="finite"):
        sc.classify(np.zeros((2, 3, 3), np.uint8))


def test_empty_atc_output_preserves_existing_model(tmp_path, monkeypatch):
    om = tmp_path / "scene.om"
    om.write_bytes(b"old")
    monkeypatch.setattr(prepare_models, "subprocess", SimpleNamespace(run=lambda *a, **kw: None))
    with pytest.raises(RuntimeError, match="ATC"):
        prepare_models.convert_om("scene.onnx", str(om), "Ascend310B1")
    assert om.read_bytes() == b"old"


def test_atc_promotes_only_fresh_output(tmp_path, monkeypatch):
    target = tmp_path / "scene.om"
    target.write_bytes(b"old")

    def run(cmd, **kwargs):
        prefix = Path(next(x.split("=", 1)[1] for x in cmd if x.startswith("--output=")))
        assert prefix.parent != target.parent
        assert target.read_bytes() == b"old"
        prefix.with_suffix(".om").write_bytes(b"new")

    monkeypatch.setattr(prepare_models, "subprocess", SimpleNamespace(run=run))
    prepare_models.convert_om("scene.onnx", str(target), "Ascend310B4")
    assert target.read_bytes() == b"new"


@pytest.mark.parametrize("args", [["--share"], ["--host", "0.0.0.0"]])
def test_remote_access_requires_password(monkeypatch, args):
    monkeypatch.delenv("CASE6_PASSWORD", raising=False)
    monkeypatch.setattr(sys, "argv", ["app.py", *args])
    with pytest.raises(SystemExit) as exc:
        app.main()
    assert exc.value.code == 2


def test_force_requires_existing_weights(monkeypatch, tmp_path):
    monkeypatch.setattr(prepare_models, "PTH_MODEL_PATH", str(tmp_path / "missing.pth"))
    monkeypatch.setattr(sys, "argv", ["prepare_models.py", "--onnx-only", "--force"])
    with pytest.raises(SystemExit) as exc:
        prepare_models.main()
    assert exc.value.code == 2
