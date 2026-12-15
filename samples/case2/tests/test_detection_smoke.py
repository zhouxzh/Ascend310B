"""使用合成检测框验证模型选择、SSD 解码和跨帧跟踪。"""

import numpy as np
import pytest

from ssdlite.decoder import SSDDecoder, dboxes320_coco
from tracking.deepsort import DeepSORT


@pytest.mark.parametrize("tier", ["8T", "20T"])
def test_model_discovery_isolated_by_tier(tmp_path, monkeypatch, tier):
    from utils import preprocessing as prep

    root = tmp_path / "models"
    for directory in ("om/8T", "om/20T", "onnx"):
        (root / directory).mkdir(parents=True)
    (root / "manifest.json").write_text("{}", encoding="utf-8")
    (root / ".active-tier").write_text(tier, encoding="ascii")
    monkeypatch.delenv("ASCEND_MODEL_TIER", raising=False)
    monkeypatch.setattr(prep, "MODEL_DIR", root)
    for target in ("8T", "20T"):
        (root / "om" / target / "ssd320_demo.om").touch()
    onnx = root / "onnx/ssd320_demo.onnx"
    onnx.touch()
    selected = root / "om" / tier / "ssd320_demo.om"
    assert prep.resolve_model_path("", "demo", root, "npu") == selected.resolve()
    assert prep.discover_models(root, "cpu") == {"demo": onnx}
    selected.unlink()
    with pytest.raises(FileNotFoundError):
        prep.resolve_model_path("", "demo", root, "npu")


@pytest.mark.parametrize("channels_first", [False, True])
def test_ssd_zero_offsets_restore_anchor(channels_first):
    decoder = SSDDecoder(dboxes320_coco())
    offsets = np.zeros((1, decoder.nboxes, 4), dtype=np.float32)
    scores = np.zeros((1, decoder.nboxes, 3), dtype=np.float32)
    scores[:, :, 0] = 1000
    scores[0, 7] = [0, 1000, 0]
    if channels_first:
        offsets, scores = offsets.transpose(0, 2, 1), scores.transpose(0, 2, 1)
    boxes, labels, probs = decoder.decode_batch(offsets, scores, score_threshold=0.5)[0]
    np.testing.assert_allclose(boxes, decoder.dboxes[7:8], atol=1e-6)
    assert labels.tolist() == [1]
    np.testing.assert_allclose(probs, [1.0])


@pytest.mark.parametrize("allowed, expected", [(None, [1, 2]), ([2], [2]), ([0, 99], [])])
def test_nms_keeps_distinct_classes(allowed, expected):
    decoder = SSDDecoder(dboxes320_coco())
    boxes = np.tile(np.array([0.1, 0.2, 0.6, 0.8], dtype=np.float32), (3, 1))
    scores = np.array([[0, .95, .01], [0, .85, .01], [0, .01, .9]])
    kept, labels, probs = decoder.decode_single(boxes, scores, .5, 10, allowed_class_ids=allowed)
    assert labels.tolist() == expected
    assert kept.shape == (len(expected), 4)
    assert len(probs) == len(expected)


def test_track_identity_survives_motion_and_expires():
    tracker = DeepSORT(min_hits=1, max_age=1)
    def step(x):
        return tracker.update([[x, 20, x + 40, 80, .95, 1]])[0].track_id

    first = step(10)
    assert step(12) == first
    assert tracker.update([]) == []
    assert tracker.update([]) == []
    assert step(12) != first
