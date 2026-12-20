"""Measure DDS preview reception without saving image data."""

import json
import time

import cv2
import numpy as np
import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CompressedImage, PointCloud2

TOPICS = {
    "/camera/preview/color/image_raw/compressed": CompressedImage,
    "/camera/preview/depth_full/image_raw/compressedDepth": CompressedImage,
    "/camera/preview/depth/points": PointCloud2,
}


def main():
    rclpy.init()
    node = rclpy.create_node("astra_preview_measure")
    statistics = {}

    def receive(topic, message):
        now = time.monotonic()
        stat = statistics.setdefault(topic, {
            "count": 0, "bytes_total": 0, "first": now, "last": now,
            "bytes_min": len(message.data), "bytes_max": len(message.data),
        })
        size = len(message.data)
        stat["count"] += 1
        stat["bytes_total"] += size
        stat["bytes_min"] = min(stat["bytes_min"], size)
        stat["bytes_max"] = max(stat["bytes_max"], size)
        stat["last"] = now
        if stat["count"] != 1:
            return
        if isinstance(message, CompressedImage):
            stat["format"] = message.format
            payload = bytes(message.data)
            # compressedDepth prepends its transport header before the PNG.
            if "compressedDepth" in message.format:
                png = payload.find(b"\x89PNG\r\n\x1a\n")
                if png < 0:
                    raise ValueError("compressedDepth PNG header missing")
                payload = payload[png:]
            image = cv2.imdecode(np.frombuffer(payload, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
            if image is None:
                raise ValueError(f"Cannot decode {topic}")
            stat.update(width=image.shape[1], height=image.shape[0], dtype=str(image.dtype))
        else:
            stat.update(width=message.width, height=message.height, frame=message.header.frame_id)
            field = next(field for field in message.fields if field.name == "z")
            z = np.ndarray((message.height, message.width),
                           dtype=">f4" if message.is_bigendian else "<f4",
                           buffer=message.data, offset=field.offset,
                           strides=(message.row_step, message.point_step))
            stat["finite_points"] = int(np.count_nonzero(np.isfinite(z)))
            stat["in_range_points"] = int(np.count_nonzero((z >= 0.4) & (z <= 2.0)))

    try:
        for topic, message_type in TOPICS.items():
            node.create_subscription(message_type, topic,
                                     lambda message, name=topic: receive(name, message),
                                     qos_profile_sensor_data)
        warmup = time.monotonic() + 3
        while time.monotonic() < warmup:
            rclpy.spin_once(node, timeout_sec=0.1)
        statistics.clear()
        start = time.monotonic()
        while time.monotonic() - start < 18:
            rclpy.spin_once(node, timeout_sec=0.1)
        elapsed = time.monotonic() - start
        for topic, stat in statistics.items():
            duration = stat.pop("last") - stat.pop("first")
            stat["hz"] = round((stat["count"] - 1) / duration, 2) if duration else 0
            stat["mean_payload_bytes"] = round(stat["bytes_total"] / stat["count"])
            stat["payload_mbps"] = round(stat["bytes_total"] * 8 / elapsed / 1e6, 3)
            print(topic, json.dumps(stat))
        if set(statistics) != set(TOPICS):
            raise SystemExit("Missing topics: " + ", ".join(set(TOPICS) - set(statistics)))
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
