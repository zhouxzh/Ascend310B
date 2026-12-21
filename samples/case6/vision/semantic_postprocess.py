"""CPU-only SUNRGB-D decoding; Ascend inference is provided by PyACL."""
import cv2
import numpy as np
from scipy.spatial import cKDTree

MAX_INSTANCES = 65536


def semantic_labels(logits, shape):
    if logits.shape[-2:] == tuple(shape):
        # Bound NumPy's temporary class-last buffer on the 8T board.
        labels = np.empty(shape, dtype=np.intp)
        for row in range(0, len(labels), 32):
            logits[0, :, row:row+32].argmax(axis=0, out=labels[row:row+32])
        labels += 1
        return labels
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
    # OpenCV's morphology avoids materializing overlapping window arrays.
    # Exclude equal maxima on earlier rows or to the left on the same row
    # to preserve the upstream first row-major argmax tie convention.
    kernel = np.ones((17, 17), np.uint8)
    earlier_rows = np.ones((9, 17), np.uint8)
    earlier_rows[-1] = 0
    earlier_columns = np.ones((1, 9), np.uint8)
    earlier_columns[0, -1] = 0
    maximum = cv2.dilate(heat, kernel)
    earlier = cv2.dilate(heat, earlier_rows, anchor=(8, 8))
    left = cv2.dilate(heat, earlier_columns, anchor=(8, 0))
    valid = (heat == maximum) & (heat > earlier) & (heat > left)
    valid[:8] = valid[-8:] = False
    valid[:, :8] = valid[:, -8:] = False
    heat[~valid] = -1
    cutoff = max(0, float(np.partition(heat.ravel(), -64)[-64]))
    return np.argwhere(heat >= cutoff)


def panoptic_decode(semantic, heatmap, offset, orientation, things, oriented, pixel_stride=1):
    centers = instance_centers(heatmap)
    foreground = np.isin(semantic, things)
    instance = np.zeros(semantic.shape, dtype=np.int32)
    if len(centers):
        y, x = np.where(foreground)
        # Offsets are normalized to the network grid. When decoding a smaller
        # camera grid, keep the original centers and transform sample positions.
        height, width = semantic.shape[0] * pixel_stride, semantic.shape[1] * pixel_stride
        positions = np.column_stack((y * pixel_stride + offset[0, 0, y, x] * height,
                                     x * pixel_stride + offset[0, 1, y, x] * width))
        instance[y, x] = cKDTree(centers).query(positions)[1] + 1
    panoptic = np.where(foreground, 0, semantic.astype(np.int64)*MAX_INSTANCES)
    angles = {}
    counts = np.zeros(41, dtype=np.int64)
    if len(centers):
        # One histogram computes semantic votes for all instances. Small LUT
        # construction preserves instance numbering and argmax tie ordering.
        keys = instance[foreground].astype(np.int64)*41 + semantic[foreground]
        votes = np.bincount(keys, minlength=(len(centers)+1)*41).reshape(-1,41)
        identifiers = np.zeros(len(centers)+1, dtype=np.int64)
        for k in np.flatnonzero(votes[1:].sum(axis=1)) + 1:
            label = int(votes[k].argmax())
            counts[label] += 1
            pid = label * MAX_INSTANCES + counts[label]
            identifiers[k] = pid
            if label in oriented:
                vector = orientation[0][:, instance == k].sum(axis=1)
                angles[int(pid)] = float(np.arctan2(vector[1], vector[0]))
        panoptic[foreground] = identifiers[instance[foreground]]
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
