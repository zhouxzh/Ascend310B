"""CPU-only SUNRGB-D decoding; Ascend inference is provided by PyACL."""
import cv2
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy.spatial import cKDTree

MAX_INSTANCES = 65536


def semantic_labels(logits, shape):
    if logits.shape[-2:] == tuple(shape):
        return logits.argmax(1)[0] + 1
    height, width = shape
    resized = cv2.resize(
        np.ascontiguousarray(logits[0].transpose(1, 2, 0)),
        (width, height), interpolation=cv2.INTER_LINEAR,
    )
    return resized.argmax(2) + 1


def nearest_labels(labels, shape):
    if labels.shape == tuple(shape):
        return labels
    height, width = shape
    rows = np.minimum(np.floor(np.arange(height, dtype=np.float32) * np.float32(labels.shape[0] / height)).astype(np.intp), labels.shape[0] - 1)
    cols = np.minimum(np.floor(np.arange(width, dtype=np.float32) * np.float32(labels.shape[1] / width)).astype(np.intp), labels.shape[1] - 1)
    return labels[np.ix_(rows, cols)]


def instance_centers(heatmap):
    heat = np.where(heatmap[0, 0] > .1, heatmap[0, 0], -1)
    height, width = heat.shape
    # Separable valid max pool. Argmax returns the first row-major maximum,
    # including ties, as in the original 17x17 pooling with indices.
    horizontal = sliding_window_view(heat, 17, axis=1)
    horizontal_argmax = horizontal.argmax(-1)
    horizontal_max = np.take_along_axis(horizontal, horizontal_argmax[..., None], axis=-1)[..., 0]
    vertical = sliding_window_view(horizontal_max, 17, axis=0)
    vertical_argmax = vertical.argmax(-1)
    maxima = np.take_along_axis(vertical, vertical_argmax[..., None], axis=-1)[..., 0]
    rows = np.arange(height - 16)[:, None] + vertical_argmax
    cols = np.arange(width - 16)[None, :]
    selected_cols = cols + horizontal_argmax[rows, cols]
    pooled_values = np.pad(maxima, 8)
    pooled_indices = np.pad(rows * width + selected_cols, 8)
    valid = (pooled_indices == np.arange(height * width).reshape(height, width)) & (heat == pooled_values)
    heat[~valid] = -1
    cutoff = max(0, float(np.partition(heat.ravel(), -64)[-64]))
    return np.argwhere(heat >= cutoff)


def panoptic_decode(semantic, heatmap, offset, orientation, things, oriented):
    centers = instance_centers(heatmap)
    foreground = np.isin(semantic, things)
    instance = np.zeros(semantic.shape, dtype=np.int32)
    if len(centers):
        y, x = np.where(foreground)
        positions = np.column_stack((y + offset[0, 0, y, x] * semantic.shape[0], x + offset[0, 1, y, x] * semantic.shape[1]))
        instance[y, x] = cKDTree(centers).query(positions)[1] + 1
    panoptic = np.zeros(semantic.shape, dtype=np.int64)
    angles = {}
    counts = np.zeros(41, dtype=np.int64)
    for k in np.unique(instance):
        if k == 0:
            continue
        mask = instance == k
        label = int(np.bincount(semantic[mask]).argmax())
        counts[label] += 1
        pid = label * MAX_INSTANCES + counts[label]
        panoptic[mask] = pid
        if label in oriented:
            vector = orientation[0][:, mask].sum(axis=1)
            angles[int(pid)] = float(np.arctan2(vector[1], vector[0]))
    for label in np.unique(semantic):
        if label not in things:
            panoptic[(semantic == label) & (instance == 0)] = int(label) * MAX_INSTANCES
    return panoptic, angles


def match_panoptic(target, pred):
    def counts(array):
        ids, count = np.unique(array, return_counts=True)
        return dict(zip(ids.tolist(), count.tolist()))
    target_areas, pred_areas = counts(target), counts(pred)
    pair_offset = 1 << 23
    intersections = counts(target.astype(np.int64) * pair_offset + pred)
    iou, tp, fp, fn = [np.zeros(41) for _ in range(4)]
    matched = {}
    pred_match = set()
    for pair, intersection in intersections.items():
        gt, p = divmod(pair, pair_offset)
        category = gt // MAX_INSTANCES
        if category == 0 or category != p // MAX_INSTANCES:
            continue
        union = target_areas[gt] + pred_areas[p] - intersection - intersections.get(p, 0)
        score = intersection / union
        if score > .5:
            iou[category] += score
            tp[category] += 1
            matched[gt] = p
            pred_match.add(p)
    for gt in target_areas:
        if gt and gt not in matched:
            fn[gt // MAX_INSTANCES] += 1
    for p, area in pred_areas.items():
        if p and p not in pred_match and intersections.get(p, 0) / area <= .5:
            fp[p // MAX_INSTANCES] += 1
    return iou, tp, fp, fn, matched
