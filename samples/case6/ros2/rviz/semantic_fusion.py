"""Sparse class votes and class-independent instance association for mesh coloring.

Inspired by SemanticNDT and PanopticNDT; here the surface geometry is TSDF,
and instance matching uses visible 3-D voxel overlap instead of NDT rendering.
"""
from collections import defaultdict, Counter
import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree


class SemanticFusion:
    def __init__(self, resolution=.035, limit=60000):
        self.resolution = resolution
        self.limit = limit
        self.classes = {}
        self.instances = {}
        self.instance_masks = {}
        self.next_instance = 1
        self.palette = None
        self.labels = []
        self.frames = 0
        self._tree = None

    def update(self, points, classes, instances, palette, labels):
        self.palette = np.asarray(palette, dtype=np.uint8)
        self.labels = labels
        frame = defaultdict(Counter)
        observed = defaultdict(set)
        new_voxels = 0
        for key, cls, ident in zip(np.floor(points/self.resolution).astype(np.int32), classes, instances):
            key = tuple(key)
            if key not in self.classes and key not in frame:
                if len(self.classes)+new_voxels >= self.limit:
                    continue
                new_voxels += 1
            frame[key][int(cls)] += 1
            if ident:
                observed[int(ident)].add(key)
        visible = set(frame)
        incoming = sorted(ident for ident, keys in observed.items() if len(keys) >= 3)
        existing = sorted(self.instance_masks)
        scores = np.zeros((len(incoming), len(existing)))
        visible_masks = [self.instance_masks[old] & visible for old in existing]
        for i, ident in enumerate(incoming):
            current = observed[ident]
            for j, old_visible in enumerate(visible_masks):
                overlap = len(current & old_visible)
                scores[i,j] = overlap / (len(current) + len(old_visible) - overlap)
        assigned = {}
        if scores.size:
            rows, cols = linear_sum_assignment(-scores)
            assigned = {incoming[i]:existing[j] for i,j in zip(rows,cols) if scores[i,j] >= .15}
        for i, ident in enumerate(incoming):
            if ident not in assigned and (not existing or scores[i].max() < .03):
                assigned[ident] = self.next_instance
                self.next_instance += 1
        for key,votes in frame.items():
            winner = votes.most_common(1)[0][0]
            self.classes.setdefault(key, Counter())[winner] += 1
        for local, global_id in assigned.items():
            if len(observed[local]) < 3:
                continue
            keys = observed[local] & self.classes.keys()
            self.instance_masks.setdefault(global_id,set()).update(keys)
            for key in keys:
                self.instances.setdefault(key,Counter())[global_id] += 1
        self.frames += 1
        self._tree = None

    def _index_votes(self):
        # The display mesh and the full PLY use the same vote snapshot.
        keys = list(self.classes)
        centers = (np.asarray(keys, dtype=np.float32)+.5)*self.resolution
        self._labels = np.asarray([self.classes[key].most_common(1)[0][0] for key in keys])
        self._ids = np.asarray([self.instances[key].most_common(1)[0][0] if key in self.instances else 0 for key in keys])
        self._tree = cKDTree(centers)

    def clear_surface(self, vertices, retained=None):
        """Remove semantic votes only in the cells of suppressed geometry."""
        if not self.classes or not len(vertices):
            return
        keys = {tuple(key) for key in np.unique(
            np.floor(vertices/self.resolution).astype(np.int32), axis=0)} & self.classes.keys()
        if keys and retained is not None and len(retained):
            keys.difference_update(map(tuple, np.floor(retained/self.resolution).astype(np.int32)))
        if not keys:
            return
        for key in keys:
            self.classes.pop(key, None)
            self.instances.pop(key, None)
        for ident, mask in list(self.instance_masks.items()):
            mask.difference_update(keys)
            if not mask:
                del self.instance_masks[ident]
        self._tree = None

    def label_vertices(self, vertices):
        classes = np.full(len(vertices), -1, dtype=np.int32)
        instances = np.zeros(len(vertices), dtype=np.int32)
        if not self.classes:
            return classes, instances
        if self._tree is None:
            self._index_votes()
        distances, indices = self._tree.query(vertices, distance_upper_bound=2*self.resolution)
        valid = np.isfinite(distances)
        classes[valid] = self._labels[indices[valid]]
        instances[valid] = self._ids[indices[valid]]
        # One class per associated instance, consistent with panoptic propagation.
        for ident in np.unique(instances[instances > 0]):
            mask = instances == ident
            classes[mask] = np.bincount(classes[mask]).argmax()
        return classes, instances

    def colors(self, classes, instances, panoptic=False):
        colors = np.full((len(classes),3), .42)
        valid = classes >= 0
        if self.palette is None:
            return colors
        colors[valid] = self.palette[classes[valid]]/255.
        if panoptic:
            for ident in np.unique(instances[instances > 0]):
                mask = instances == ident
                color = np.random.default_rng(int(ident)).uniform(.15,.95,3)
                colors[mask] = .45*colors[mask]+.55*color
        return colors
