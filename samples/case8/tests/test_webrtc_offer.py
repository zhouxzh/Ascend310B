import asyncio
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

try:
    from scripts import webrtc_om_app as w
except ModuleNotFoundError as exc:
    if exc.name not in {"av", "aiohttp", "aiortc", "cv2"}:
        raise
    raise unittest.SkipTest(str(exc)) from exc


OFFER = {"type": "offer", "sdp": "v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\na=rtpmap:96 H264/90000\r\n"}


class OfferTests(unittest.TestCase):
    def test_defaults(self):
        params = w.parse_offer_payload(OFFER)
        self.assertEqual((params["conf"], params["iou"]), (0.25, 0.45))
        self.assertEqual(params["model_name"], w.DEFAULT_MODEL_NAME)

    def test_invalid_fields(self):
        for data in [[], {}, *({**OFFER, key: value} for key, value in (
            ("type", "answer"), ("sdp", " "), ("width", True), ("fps", 1.5),
            ("device_id", False), ("iou", "nan"), ("conf", float("inf")),
            ("camera_fourcc", "invalid"), ("camera_backend", "invalid"),
        ))]:
            with self.subTest(data=data), self.assertRaises(w.web.HTTPBadRequest):
                w.parse_offer_payload(data)

    def test_bad_model_preserves_connection(self):
        peer = object()
        with patch.object(w, "pcs", {peer}):
            for name in ("../bad.om", "missing-test-model.om"):
                req = SimpleNamespace(json=AsyncMock(return_value={**OFFER, "model": name}), config_dict={})
                with self.assertRaises(w.web.HTTPBadRequest):
                    asyncio.run(w.offer(req))
                self.assertEqual(w.pcs, {peer})

    def test_tier_labels(self):
        with tempfile.TemporaryDirectory() as folder:
            models = Path(folder) / "models"
            tier = models / "om" / "20T"
            tier.mkdir(parents=True)
            (tier / "demo.om").touch()
            (models / "manifest.json").write_text("{}")
            (models / "labels").mkdir()
            (models / "labels/demo_labels.txt").touch()
            with patch.object(w, "MODELS_DIR", tier):
                self.assertEqual(w.list_om_models()[0]["labels"], "demo_labels.txt")
