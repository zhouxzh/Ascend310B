"""Verify lazy RGB-D decoding with Humble's actual message serializer."""

from pathlib import Path
import sys

import pytest

pytest.importorskip("rclpy")
from rclpy.serialization import serialize_message
from sensor_msgs.msg import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
                       "ros2/src/ascend_r550_navigation"))
from semantic_static_bridge import BufferedImage, image_array, stamp


@pytest.mark.parametrize("encoding,step,pixels", [
    ("rgb8", 6, [1, 2, 3, 4, 5, 6]),
    ("16UC1", 4, [232, 3, 208, 7]),
])
def test_serialized_frame_retains_timestamp_and_pixels(encoding, step, pixels):
    original = Image(height=1, width=2, encoding=encoding, step=step, data=pixels)
    original.header.stamp.sec = 123
    original.header.stamp.nanosec = 456000000
    original.header.frame_id = "camera_color_optical_frame"
    buffered = BufferedImage(serialize_message(original))

    assert stamp(buffered) == pytest.approx(stamp(original))
    assert buffered.decoded is None
    decoded = buffered.message()
    assert decoded == original
    assert buffered.message() is decoded
    assert buffered.payload is None
    assert image_array(decoded).tolist() == image_array(original).tolist()
