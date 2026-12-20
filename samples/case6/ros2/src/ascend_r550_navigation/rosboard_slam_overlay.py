"""Match a stationary live laser scan to a saved SLAM occupancy map for display."""
import argparse
import json
import math
from pathlib import Path

import cv2
import numpy as np
import yaml


def rotation(angle):
    return np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]])


def load_map(path):
    meta = yaml.safe_load(path.read_text())
    image = cv2.imread(str(path.parent / meta['image']), cv2.IMREAD_GRAYSCALE)
    if image is None or meta['negate'] != 0 or abs(meta['origin'][2]) > 1e-6:
        raise ValueError('Expected a non-negated, axis-aligned occupancy map')
    return meta, image[::-1].copy()


def match(meta, grid, points):
    res = float(meta['resolution'])
    origin = np.asarray(meta['origin'][:2])
    occupied = grid <= 255 * (1 - meta['occupied_thresh'])
    free = grid >= 255 * (1 - meta['free_thresh'])
    distance = cv2.distanceTransform((~occupied).astype(np.uint8), cv2.DIST_L2, 5) * res
    step = max(1, round(.12 / res))
    rows, cols = np.where(free[::step, ::step])
    candidates = np.column_stack((cols, rows)) * step
    if len(candidates) == 0:
        raise ValueError('No observed free map cells')

    def evaluate(cells, angle):
        offsets = np.rint(points @ rotation(angle).T / res).astype(int)
        coords = cells[:, None, :] + offsets[None, :, :]
        x, y = coords[..., 0], coords[..., 1]
        valid = (x >= 0) & (x < grid.shape[1]) & (y >= 0) & (y < grid.shape[0])
        values = distance[y.clip(0, grid.shape[0]-1), x.clip(0, grid.shape[1]-1)]
        values = np.where(valid, np.minimum(values, .35), .35)
        return values.mean(axis=1)

    coarse = []
    for angle in np.radians(np.arange(-180, 180, 10)):
        scores = evaluate(candidates, angle)
        ids = np.argsort(scores)[:4]
        coarse.extend((float(scores[i]), candidates[i], angle) for i in ids)
    refined = []
    d = np.arange(-step, step+1)
    offsets = np.stack(np.meshgrid(d, d), axis=-1).reshape(-1, 2)
    for _, center, angle in sorted(coarse, key=lambda x: x[0])[:12]:
        cells = center + offsets
        valid = (cells[:, 0] >= 0) & (cells[:, 0] < grid.shape[1]) & (cells[:, 1] >= 0) & (cells[:, 1] < grid.shape[0])
        cells = cells[valid]
        cells = cells[free[cells[:, 1], cells[:, 0]]]
        for a in angle + np.radians(np.arange(-10, 11, 2)):
            scores = evaluate(cells, a)
            i = int(scores.argmin())
            refined.append((float(scores[i]), cells[i], a))
    score, cell, angle = min(refined, key=lambda x: x[0])
    t = origin + (cell + .5) * res
    coords = np.rint(points @ rotation(angle).T / res).astype(int) + cell
    x, y = coords.T
    valid = (x >= 0) & (x < grid.shape[1]) & (y >= 0) & (y < grid.shape[0])
    errors = np.full(len(points), .35)
    errors[valid] = distance[y[valid], x[valid]]
    inliers = errors < .15
    alternatives = [v[0] for v in coarse if np.linalg.norm(v[1]-cell)*res > .5 or abs(math.atan2(math.sin(v[2]-angle), math.cos(v[2]-angle))) > math.radians(30)]
    return {'x_m': float(t[0]), 'y_m': float(t[1]), 'yaw_rad': float(angle),
            'score_m': score, 'matched_fraction': float(inliers.mean()),
            'inlier_rmse_m': float(np.sqrt(np.mean(errors[inliers]**2))) if inliers.any() else None,
            'distinct_coarse_score_m': min(alternatives, default=None), 'points': len(points)}


def capture_scan():
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import LaserScan
    import time
    rclpy.init()
    node = rclpy.create_node('rosboard_static_scan_match')
    scans = []

    def receive(msg):
        if msg.header.frame_id != 'laser':
            return
        ranges = np.asarray(msg.ranges)
        angles = msg.angle_min + np.arange(len(ranges))*msg.angle_increment
        scans.append((ranges, angles))

    node.create_subscription(LaserScan, '/scan', receive, qos_profile_sensor_data)
    deadline = time.monotonic() + 12
    try:
        while len(scans) < 7 and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=.2)
    finally:
        node.destroy_node()
        rclpy.shutdown()
    if len(scans) < 7:
        raise RuntimeError('Insufficient live scans')
    ranges = np.array([s[0] for s in scans])
    ranges = np.nanmedian(np.where((ranges > .15) & (ranges < 5.), ranges, np.nan), axis=0)
    angles = scans[0][1]
    valid = np.isfinite(ranges)
    points = np.column_stack((ranges[valid]*np.cos(angles[valid])+.121, ranges[valid]*np.sin(angles[valid])))
    if len(points) < 80:
        raise RuntimeError('Insufficient valid scan endpoints')
    return points[::max(1, len(points)//160)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('map', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    meta, grid = load_map(args.map)
    result = match(meta, grid, capture_scan())
    result['map'] = str(args.map)
    args.output.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
