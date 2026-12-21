"""Remove measured surfaces contradicted by repeated, valid depth observations.

The TSDF remains the geometry accumulator. Free-space evidence suppresses
obsolete vertices in both the exported and displayed meshes.
"""
from collections import deque

import numpy as np
from scipy.spatial import cKDTree


def stationary_background(depths, threshold_mm=50):
    """Recent depth consensus for a fixed camera; missing depth stays unknown."""
    if len(depths) < 3:
        return None
    recent = np.stack(depths[-3:]).astype(np.int32)
    reference = np.median(recent, axis=0).astype(np.uint16)
    agreement = ((recent > 0) & (np.abs(recent-reference) <= threshold_mm)).sum(axis=0)
    reference[agreement < 2] = 0
    return reference


class DynamicSurface:
    def __init__(self, resolution=.02, threshold=.05, confirmations=2, fragment_radius=.15):
        self.resolution = resolution
        self.threshold = threshold
        self.confirmations = confirmations
        self.fragment_radius = fragment_radius
        self.views = deque(maxlen=confirmations + 1)
        self.cleared = set()
        self.people = deque(maxlen=3)
        self.latest_stamp = 0.
        self.limit = 250000

    def observe(self, depth, intrinsics, pose, stamp):
        if self.views and stamp <= self.latest_stamp:
            return
        # Project to native pixels. Decimation can miss thin features and valid
        # background rays next to depth holes on the Astra S.
        self.views.append((depth.copy(), np.asarray(intrinsics), np.linalg.inv(pose)))
        self.latest_stamp = stamp

    def observe_people(self, points, stamp):
        if len(points):
            self.people.append((stamp, np.asarray(points).copy()))

    def remove_mask(self, vertices):
        vertices = np.asarray(vertices)
        if not len(vertices):
            return np.zeros(0, dtype=bool)
        free = np.zeros(len(vertices), dtype=np.uint8)
        occupied = np.zeros_like(free)
        missing = np.zeros_like(free)
        last_observed = np.zeros(len(vertices), dtype=np.int8)
        for depth, intrinsics, world_to_camera in self.views:
            camera = vertices @ world_to_camera[:3, :3].T + world_to_camera[:3, 3]
            z = camera[:, 2]
            indices = np.flatnonzero(z > 0)
            fx, fy, cx, cy = intrinsics
            u = np.rint(camera[indices, 0] * fx / z[indices] + cx).astype(int)
            v = np.rint(camera[indices, 1] * fy / z[indices] + cy).astype(int)
            inside = (u >= 0) & (u < depth.shape[1]) & (v >= 0) & (v < depth.shape[0])
            indices = indices[inside]
            measured = depth[v[inside], u[inside]] / 1000.
            valid = measured > 0
            # Only the near field is eligible for fragment inference. Distant
            # walls with unreliable returns require positive depth evidence.
            missing[indices[~valid & (z[indices] <= 1.5)]] += 1
            difference = measured - z[indices]
            free_indices = indices[valid & (difference > self.threshold)]
            occupied_indices = indices[valid & (np.abs(difference) <= self.resolution)]
            free[free_indices] += 1
            occupied[occupied_indices] += 1
            last_observed[free_indices] = -1
            last_observed[occupied_indices] = 1

        cells = np.floor(vertices / self.resolution).astype(np.int64)
        # Signed 21-bit coordinates cover over 20 km at the default resolution.
        offset = 1 << 20
        if np.any(cells < -offset) or np.any(cells >= offset):
            raise ValueError('dynamic surface coordinates outside key range')
        cells += offset
        keys = (cells[:, 0] << 42) | (cells[:, 1] << 21) | cells[:, 2]
        for key in keys[(occupied >= self.confirmations) & (last_observed == 1)]:
            self.cleared.discard(int(key))
        confirmed = (free >= self.confirmations) & (last_observed == -1)
        # Small fragments of an object can fall into invalid depth pixels as
        # the object is moved. Extend only current, positively confirmed
        # clearance to adjacent repeatedly unmeasured surface vertices.
        # Never propagate recursively or erase an observed occupied vertex.
        uncertain = (missing >= self.confirmations) & (occupied == 0)
        if self.fragment_radius > 0 and np.any(confirmed) and np.any(uncertain):
            distances, _ = cKDTree(vertices[confirmed]).query(
                vertices[uncertain], distance_upper_bound=self.fragment_radius)
            confirmed[uncertain] |= np.isfinite(distances)
        # Mobile NPU results can arrive several seconds after capture. Retain
        # recent world-frame person observations even when the next frame is
        # empty; geometry can restore an occupied surface after they expire.
        recent_people = [points for stamp, points in self.people
                         if 0 <= self.latest_stamp-stamp <= 20.]
        if recent_people:
            distances, _ = cKDTree(np.concatenate(recent_people)).query(
                vertices, distance_upper_bound=max(.035, 2.5*self.resolution))
            confirmed |= np.isfinite(distances)
        # Keep evidence across viewpoint changes. Re-observation of a real
        # surface reverses clearance. Never treat missing depth as free.
        for key in keys[confirmed]:
            if len(self.cleared) < self.limit:
                self.cleared.add(int(key))
        return confirmed | np.fromiter((int(key) in self.cleared for key in keys),
                                      dtype=bool, count=len(keys))
