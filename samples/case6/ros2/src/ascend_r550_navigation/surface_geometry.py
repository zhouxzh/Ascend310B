"""Colorize measured RGB-D surfaces without inferring missing geometry."""
import numpy as np


def project_surface(depth_mm, rgb, intrinsics, stride=2):
    fx, fy, cx, cy = intrinsics
    if not np.isfinite(intrinsics).all() or fx <= 0 or fy <= 0:
        raise ValueError('invalid camera intrinsics')
    if rgb.shape != (*depth_mm.shape, 3):
        raise ValueError('registered RGB and depth dimensions differ')
    ys, xs = np.indices(depth_mm.shape, dtype=np.float32)
    z = depth_mm[::stride, ::stride].astype(np.float32) / 1000
    valid = np.isfinite(z) & (z >= .20) & (z <= 4.)
    x = (xs[::stride, ::stride][valid] - cx) * z[valid] / fx
    y = (ys[::stride, ::stride][valid] - cy) * z[valid] / fy
    return np.column_stack((x, y, z[valid])), rgb[::stride, ::stride][valid]


def merge_surface(points, colors, previous_points, previous_colors, resolution=.02, limit=60000):
    """Keep one actual measured point per voxel, preferring the newest frame."""
    points = np.concatenate((points, previous_points), axis=0).astype(np.float32)
    colors = np.concatenate((colors, previous_colors), axis=0).astype(np.uint8)
    keys = np.floor(points / resolution).astype(np.int32)
    _, indices = np.unique(keys, axis=0, return_index=True)
    indices = np.sort(indices)[:limit]
    return points[indices], colors[indices]


def box_edges(low, high):
    """Return endpoints of the twelve edges of an observed bounding box."""
    corners = np.array([[x, y, z] for x in (low[0], high[0])
                        for y in (low[1], high[1]) for z in (low[2], high[2])])
    return [corners[i] for edge in ((0, 1), (0, 2), (0, 4), (1, 3), (1, 5),
                                     (2, 3), (2, 6), (3, 7), (4, 5), (4, 6),
                                     (5, 7), (6, 7)) for i in edge]
