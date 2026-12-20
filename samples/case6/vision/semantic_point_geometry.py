"""S3DIS-compatible local blocks and split PointNet++ CPU geometry.

Based on the MIT-licensed Pointnet_Pointnet2_pytorch sampling/ball-query
algorithms and the case6 evaluated split ONNX contract. Uses NumPy, not torch.
"""
import numpy as np


def point_block(xyz, rgb, rotation):
    """One deterministic 1 m XY tile from the visible scene, in a Z-up frame."""
    world = np.asarray(xyz, dtype=np.float32) @ np.asarray(rotation, dtype=np.float32).T
    world -= world.min(axis=0)
    maximum = np.maximum(world.max(axis=0), 1e-6)
    tiles = np.floor(world[:, :2]).astype(np.int32)
    unique, inverse, counts = np.unique(tiles, axis=0, return_inverse=True, return_counts=True)
    tile = counts.argmax()
    members = np.flatnonzero(inverse == tile)
    rng = np.random.default_rng(20261220)
    if len(members) >= 4096:
        indices = rng.choice(members, 4096, replace=False)
    else:
        indices = np.concatenate((members, rng.choice(members, 4096-len(members), replace=True)))
        rng.shuffle(indices)
    selected = world[indices].copy()
    normalized = selected / maximum
    selected[:, :2] -= unique[tile] + .5
    data = np.concatenate((selected, rgb[indices].astype(np.float32)/255, normalized), axis=1)
    return np.ascontiguousarray(data.T[None], dtype=np.float32), indices


def distances(a, b):
    return np.maximum((a*a).sum(1)[:, None] + (b*b).sum(1)[None, :] - 2*(a @ b.T), 0.)


def pointnet2_geometry(points):
    """Produce the 16 explicit group/offset/interpolation tensors for the OM."""
    levels = [np.ascontiguousarray(points[0, :3].T)]
    result = {}
    for i, (count, radius) in enumerate(zip((1024, 256, 64, 16), (.1, .2, .4, .8)), 1):
        xyz = levels[-1]
        selected = np.empty(count, dtype=np.int32)
        closest = np.full(len(xyz), np.inf, dtype=np.float32)
        center = 0
        for j in range(count):
            selected[j] = center
            closest = np.minimum(closest, ((xyz - xyz[center])**2).sum(1))
            center = int(closest.argmax())
        centers = xyz[selected]
        d = distances(centers, xyz)
        group = np.where(d <= radius**2, np.arange(len(xyz)), len(xyz))
        group = np.sort(group, axis=1)[:, :32]
        group = np.where(group < len(xyz), group, group[:, :1]).astype(np.int32)
        relative = xyz[group] - centers[:, None]
        result[f'group{i}'] = group
        result[f'offset{i}'] = np.ascontiguousarray(relative.transpose(2, 1, 0)[None])
        levels.append(centers)
    for i in range(4, 0, -1):
        d = distances(levels[i-1], levels[i])
        indices = np.argsort(d, axis=1, kind='stable')[:, :3].astype(np.int32)
        inverse = 1/(np.take_along_axis(d, indices, axis=1) + 1e-8)
        result[f'interp{i}'] = indices
        result[f'weights{i}'] = (inverse / inverse.sum(1, keepdims=True))[None, None]
    return result
