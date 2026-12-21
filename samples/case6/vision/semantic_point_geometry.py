"""S3DIS-compatible local blocks and split PointNet++ CPU geometry.

Based on the MIT-licensed Pointnet_Pointnet2_pytorch sampling/ball-query
algorithms and the case6 evaluated split ONNX contract. Uses NumPy, not torch.
"""
# Pointnet_Pointnet2_pytorch, Copyright (c) 2019 benny, MIT License.
# https://github.com/yanx27/Pointnet_Pointnet2_pytorch/tree/eb64fe0b4c24055559cea26299cb485dcb43d8dd
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
import numpy as np


def point_block(xyz, rgb, rotation, tile_index=0):
    """One deterministic 1 m XY tile from the visible scene, in a Z-up frame."""
    world = np.asarray(xyz, dtype=np.float32) @ np.asarray(rotation, dtype=np.float32).T
    world -= world.min(axis=0)
    maximum = np.maximum(world.max(axis=0), 1e-6)
    tiles = np.floor(world[:, :2]).astype(np.int64)
    # The coordinates are nonnegative after subtracting the scene minimum.
    # Linear keys preserve the previous lexicographic tile ordering without
    # sorting structured 2-D records for every measured depth pixel.
    width = int(tiles[:, 1].max()) + 1
    keys = tiles[:, 0] * width + tiles[:, 1]
    unique, inverse, counts = np.unique(keys, return_inverse=True, return_counts=True)
    order = np.argsort(-counts, kind='stable')
    tile = order[tile_index % len(order)]
    members = np.flatnonzero(inverse == tile)
    rng = np.random.default_rng(20261220)
    if len(members) >= 4096:
        indices = rng.choice(members, 4096, replace=False)
    else:
        indices = np.concatenate((members, rng.choice(members, 4096-len(members), replace=True)))
        rng.shuffle(indices)
    selected = world[indices].copy()
    normalized = selected / maximum
    selected[:, :2] -= np.asarray(divmod(int(unique[tile]), width), dtype=np.float32) + .5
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
        x, y, z = np.ascontiguousarray(xyz.T)
        distance = np.empty(len(xyz), dtype=np.float32)
        scratch = np.empty_like(distance)
        for j in range(count):
            selected[j] = center
            np.subtract(x, x[center], out=distance)
            np.square(distance, out=distance)
            np.subtract(y, y[center], out=scratch)
            np.square(scratch, out=scratch)
            distance += scratch
            np.subtract(z, z[center], out=scratch)
            np.square(scratch, out=scratch)
            distance += scratch
            np.minimum(closest, distance, out=closest)
            center = int(closest.argmax())
        centers = xyz[selected]
        d = distances(centers, xyz)
        # Radius query selects the first 32 valid point indices. Directly
        # collect those indices rather than partitioning a second full matrix.
        group = np.empty((count, 32), dtype=np.int32)
        for row, distances_to_center in enumerate(d):
            members = np.flatnonzero(distances_to_center <= radius**2)[:32]
            group[row] = members[0]
            group[row, :len(members)] = members
        relative = xyz[group] - centers[:, None]
        result[f'group{i}'] = group
        result[f'offset{i}'] = np.ascontiguousarray(relative.transpose(2, 1, 0)[None])
        levels.append(centers)
    for i in range(4, 0, -1):
        d = distances(levels[i-1], levels[i])
        rows = np.arange(len(d))
        indices = np.empty((len(d), 3), dtype=np.int32)
        nearest = np.empty((len(d), 3), dtype=np.float32)
        # Three stable minimum reductions avoid sorting each entire row.
        for j in range(3):
            col = d.argmin(axis=1)
            indices[:, j] = col
            nearest[:, j] = d[rows, col]
            d[rows, col] = np.inf
        inverse = 1/(nearest + 1e-8)
        result[f'interp{i}'] = indices
        result[f'weights{i}'] = (inverse / inverse.sum(1, keepdims=True))[None, None]
    return result
