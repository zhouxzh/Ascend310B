"""Map-only ESANet decoding preserves the consumed semantic and depth samples."""
from pathlib import Path
import sys

import numpy as np
import pytest

pytest.importorskip("cv2")
pytest.importorskip("scipy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vision"))
import semantic_static_worker as worker


@pytest.mark.parametrize("height,width", [(480, 640), (240, 320)])
def test_map_only_samples_match_full_decode(monkeypatch, height, width):
    rng = np.random.default_rng(12)
    logits = rng.random((1, 37, 480, 640), dtype=np.float32)
    depth = rng.integers(0, 5000, (height, width), dtype=np.uint16)
    request = {
        "rgb": np.zeros((height, width, 3), dtype=np.uint8),
        "depth": depth, "intrinsics": [570., 570., 319.5, 239.5],
        "stamp": 1., "frame": "camera", "mobile": True,
    }

    class Model:
        def infer(self, inputs):
            return [logits]

    monkeypatch.setattr(worker, "prepare_rgbd", lambda rgb, depth: {})
    full = worker.decode_rgbd(Model(), request, "esanet")
    sampled = worker.decode_rgbd(Model(), {**request, "map_only": True}, "esanet")
    np.testing.assert_array_equal(sampled["classes"], full["classes"])
    np.testing.assert_allclose(sampled["points"], full["points"], atol=1e-6)
    np.testing.assert_allclose(sampled["dynamic_points"], full["dynamic_points"], atol=1e-6)
    assert sampled["semantic_pixels"] == full["semantic_pixels"]


def test_panoptic_samples_preserve_full_grid_center_assignment():
    from semantic_postprocess import panoptic_decode
    semantic = np.full((64, 64), 5, dtype=np.int32)
    heat = np.zeros((1, 1, 64, 64), dtype=np.float32)
    heat[0, 0, 20, 20] = 1.
    heat[0, 0, 44, 44] = .9
    offsets = np.zeros((1, 2, 64, 64), dtype=np.float32)
    orientation = np.ones_like(offsets)
    full, _ = panoptic_decode(semantic, heat, offsets, orientation, [5], [])
    sampled, _ = panoptic_decode(semantic[::2, ::2], heat,
                                  offsets[:, :, ::2, ::2], orientation[:, :, ::2, ::2],
                                  [5], [], pixel_stride=2)
    np.testing.assert_array_equal(sampled, full[::2, ::2])


def test_fdct_uses_metric_depth_and_keeps_predictions_separate():
    depth = np.full((240, 320), 800, dtype=np.uint16)
    depth[10:12, 10:12] = 0
    depth[20, 20] = 1400
    request = {"rgb": np.zeros((240, 320, 3), dtype=np.uint8),
               "depth": depth, "intrinsics": [300., 300., 160., 120.],
               "stamp": 1., "frame": "camera", "map_only": True}

    class Model:
        def infer(self, inputs):
            assert inputs['depth'].shape == (1, 1, 240, 320)
            np.testing.assert_allclose(inputs['depth'][0, 0], depth / 1000., atol=1e-6)
            return [np.full((1, 240, 320), 1.2, dtype=np.float32)]

    result = worker.decode_dfnet(Model(), request, 'fdct')
    assert result['model'] == 'fdct'
    assert result['predicted_pixels'] == 4
    np.testing.assert_array_equal(result['completion_mask'] > 0, depth == 0)
    np.testing.assert_array_equal(result['completed_depth'][depth > 0], depth[depth > 0])
    np.testing.assert_array_equal(result['completed_depth'][depth == 0], 1200)
