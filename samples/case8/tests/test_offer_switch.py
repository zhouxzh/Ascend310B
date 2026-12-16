import asyncio
import json
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, patch

try:
    from scripts import webrtc_om_app as w
    from aiortc import RTCConfiguration, RTCPeerConnection, VideoStreamTrack
except ModuleNotFoundError as exc:
    if exc.name not in {"av", "aiohttp", "aiortc", "cv2"}:
        raise
    raise unittest.SkipTest(str(exc)) from exc


class SyntheticTrack(VideoStreamTrack):
    def describe_settings(self, **kwargs):
        return kwargs


class SwitchTests(unittest.IsolatedAsyncioTestCase):
    async def test_switch(self):
        def peer():
            return RTCPeerConnection(RTCConfiguration(iceServers=[]))

        browser, old = peer(), peer()
        browser.addTransceiver("video", direction="recvonly")
        await browser.setLocalDescription(await browser.createOffer())
        params = w.parse_offer_payload({"type": "offer", "sdp": browser.localDescription.sdp})
        with patch.object(w, "pcs", {old}), patch.object(w, "pc_tracks", {}), \
                patch.object(w, "patch_h264_encoder") as encoder, \
                patch.object(w, "YoloOmVideoTrack", side_effect=lambda **kw: SyntheticTrack()), \
                patch.object(w, "set_offer_bitrate_override"):
            try:
                for failure in (ValueError("invalid SDP"), asyncio.CancelledError()):
                    candidate = peer()
                    candidate.setLocalDescription = AsyncMock(side_effect=failure)
                    with patch.object(w, "RTCPeerConnection", return_value=candidate), \
                            self.assertRaises((w.web.HTTPBadRequest, asyncio.CancelledError)):
                        await w._answer_offer(params, Path("demo.om"), 2500)
                    self.assertEqual(candidate.connectionState, "closed")
                    self.assertEqual(w.pcs, {old})
                    self.assertEqual(old.connectionState, "new")
                    encoder.assert_not_called()
                with patch.object(w, "RTCPeerConnection", side_effect=peer):
                    answer = await w._answer_offer(params, Path("demo.om"), 2500)
                self.assertEqual(old.connectionState, "closed")
                self.assertEqual(len(w.pcs), 1)
                self.assertIn("a=sendonly", answer.text)
                self.assertIsInstance(next(iter(w.pcs)).getSenders()[0].track, SyntheticTrack)
            finally:
                for pc in list(w.pcs):
                    await w.close_peer_connection(pc)
                await browser.close()

    async def test_loopback_receives_synthetic_video(self):
        config = RTCConfiguration(iceServers=[])
        browser = RTCPeerConnection(config)
        browser.addTransceiver("video", direction="recvonly")
        await browser.setLocalDescription(await browser.createOffer())
        params = w.parse_offer_payload({"type": "offer", "sdp": browser.localDescription.sdp,
                                        "encoder_mode": "cpu"})
        with patch.object(w, "pcs", set()), patch.object(w, "pc_tracks", {}), \
                patch.object(w, "RTCPeerConnection", side_effect=lambda: RTCPeerConnection(config)), \
                patch.object(w, "patch_h264_encoder"), patch.object(w, "set_offer_bitrate_override"), \
                patch.object(w, "YoloOmVideoTrack", side_effect=lambda **kw: SyntheticTrack()):
            try:
                response = await w._answer_offer(params, Path("demo.om"), 2500)
                answer = json.loads(response.text)
                await browser.setRemoteDescription(w.RTCSessionDescription(
                    type=answer["type"], sdp=answer["sdp"]))
                frame = await asyncio.wait_for(browser.getReceivers()[0].track.recv(), timeout=5)
                self.assertGreater(frame.width, 0)
                self.assertGreater(frame.height, 0)
            finally:
                for pc in list(w.pcs):
                    await w.close_peer_connection(pc)
                await browser.close()
