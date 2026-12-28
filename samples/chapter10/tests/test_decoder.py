import sys
from pathlib import Path
import unittest
import importlib.util

from person_decoder import PersonDecoder

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "case2"))


@unittest.skipUnless(importlib.util.find_spec("numpy"), "完整解码对照需要 NumPy")
class DecoderTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("cv2"), "查表对照需要 OpenCV")
    def test_lut(self):
        import numpy as np
        from ssdlite.backend_base import preprocess_frame
        from person_decoder import make_lut
        lookup = make_lut()
        ramp = np.arange(256, dtype=np.uint8)
        image = np.stack([ramp, ramp[::-1], np.roll(ramp, 71)], axis=-1)[None]
        rng = np.random.default_rng(310)
        for frame, size in [(image, (1, 256)),
                            (rng.integers(0, 256, (480, 640, 3), dtype=np.uint8), (300, 300)),
                            (rng.integers(0, 256, (576, 768, 3), dtype=np.uint8), (320, 320))]:
            actual = lookup(frame, size)
            self.assertEqual(actual.dtype, np.float32)
            self.assertTrue(actual.flags.c_contiguous)
            np.testing.assert_array_equal(actual, preprocess_frame(frame, size))

    def test_selection(self):
        import numpy as np
        from ssdlite.decoder import SSDDecoder, dboxes300_coco
        full = SSDDecoder(dboxes300_coco())
        fast = PersonDecoder(full)
        rng = np.random.default_rng(310)
        boxes = rng.normal(size=(1, 4, full.nboxes)).astype("float32")
        for k in (0, 1, 4, 81, 124):
            scores = np.full((1, 81, full.nboxes), -10, dtype="float32")
            scores[:, 0] = 1
            scores[:, 1, ::11][:, :k] = rng.uniform(2, 6, k)
            for threshold in (.55, .4):
                opts = dict(allowed_class_ids=[1], score_threshold=threshold)
                a = full.decode_batch(boxes.copy(), scores, **opts)
                b = fast.decode_batch(boxes.copy(), scores, **opts)
                if not b:
                    self.assertEqual(a[0][2].size, 0)
                else:
                    for left, right in zip(a[0], b[0]):
                        np.testing.assert_allclose(left, right, atol=1e-6)
