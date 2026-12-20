"""Read-only acceptance of the M10P scan and optional RGB-D preview."""
import argparse
import json
import math
import statistics
import time

import rclpy
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import LaserScan, PointCloud2
from tf2_ros import Buffer, TransformListener


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--combined", action="store_true")
    args = parser.parse_args()
    rclpy.init()
    node = rclpy.create_node("case6_scan_acceptance")
    scans = []
    clouds = []
    buffer = Buffer()
    listener = TransformListener(buffer, node)

    def on_scan(message):
        scans.append((time.monotonic(), message))

    def on_cloud(message):
        clouds.append((time.monotonic(), message.width, message.height, message.header.frame_id))

    node.create_subscription(LaserScan, "/scan", on_scan, qos_profile_sensor_data)
    if args.combined:
        node.create_subscription(PointCloud2, "/camera/preview/depth/points", on_cloud,
                                 qos_profile_sensor_data)
    deadline = time.monotonic() + 15.0
    try:
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
            if len(scans) >= 60 and (not args.combined or len(clouds) >= 20):
                break
        if len(scans) < 15:
            raise RuntimeError(f"Only {len(scans)} scans received")
        _, scan = scans[-1]
        sectors = {"front": [], "left": [], "rear": [], "right": []}
        for _, item in scans:
            for index, value in enumerate(item.ranges):
                angle = math.remainder(item.angle_min + index * item.angle_increment, 2.0 * math.pi)
                if math.isfinite(value) and item.range_min <= value <= item.range_max:
                    if abs(angle) < math.pi / 12:
                        sectors["front"].append(value)
                    if abs(angle - math.pi / 2) < math.pi / 12:
                        sectors["left"].append(value)
                    if abs(angle) > 11 * math.pi / 12:
                        sectors["rear"].append(value)
                    if abs(angle + math.pi / 2) < math.pi / 12:
                        sectors["right"].append(value)
        report = {
            "scan_frames": len(scans),
            "scan_hz": round((len(scans)-1)/(scans[-1][0]-scans[0][0]), 2),
            "frame_id": scan.header.frame_id,
            "beams": len(scan.ranges),
            "angular_span_deg": round(math.degrees(scan.angle_max-scan.angle_min), 2),
            "range_min": scan.range_min,
            "range_max": scan.range_max,
            "sector_medians_m": {key: round(statistics.median(values), 3) if values else None
                                 for key, values in sectors.items()},
        }
        frames = ["laser"]
        if args.combined:
            if len(clouds) < 10:
                raise RuntimeError(f"Only {len(clouds)} preview clouds received")
            report["cloud_frames"] = len(clouds)
            report["cloud_hz"] = round((len(clouds)-1)/(clouds[-1][0]-clouds[0][0]), 2)
            report["cloud_size"] = list(clouds[-1][1:3])
            frames.append(clouds[-1][3])
        report["tf"] = {}
        for frame in frames:
            transform = buffer.lookup_transform("base_footprint", frame, Time()).transform
            report["tf"][frame] = [round(transform.translation.x, 3),
                                   round(transform.translation.y, 3),
                                   round(transform.translation.z, 3)]
        print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
