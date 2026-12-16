import cv2
import numpy as np


def normalize_output(output):
    rows = np.asarray(output)
    if rows.ndim == 3 and rows.shape[0] == 1:
        rows = rows[0]
    if rows.ndim == 1 and rows.size % 6 == 0:
        rows = rows.reshape(-1, 6)
    if rows.ndim == 2 and rows.shape[1] != 6 and rows.shape[0] == 6:
        rows = rows.T
    if rows.ndim != 2 or rows.shape[1] != 6:
        raise ValueError(f"Expected YOLOv10 [N,6] output, got {rows.shape}")
    if not np.isfinite(rows).all():
        raise ValueError("Non-finite YOLOv10 output")
    return rows


def decode_detections(output, image_shape, preprocess_info, conf_threshold, iou_threshold):
    detections = normalize_output(output)
    if detections.size == 0:
        return []

    boxes = detections[:, :4].astype(np.float32)
    scores = detections[:, 4].astype(np.float32)
    class_ids = detections[:, 5].astype(np.int32)

    keep = scores >= conf_threshold
    boxes = boxes[keep]
    scores = scores[keep]
    class_ids = class_ids[keep]
    if boxes.size == 0:
        return []

    # All four published exports use xyxy. A bad row must not change other boxes.
    boxes[:, [0, 2]] = (boxes[:, [0, 2]] - preprocess_info.pad_left) / preprocess_info.scale
    boxes[:, [1, 3]] = (boxes[:, [1, 3]] - preprocess_info.pad_top) / preprocess_info.scale

    height, width = image_shape[:2]
    boxes[:, [0, 2]] = boxes[:, [0, 2]].clip(0, width - 1)
    boxes[:, [1, 3]] = boxes[:, [1, 3]].clip(0, height - 1)

    valid = (boxes[:, 2] - boxes[:, 0] >= 1) & (boxes[:, 3] - boxes[:, 1] >= 1)
    if not valid.any():
        return []
    boxes, scores, class_ids = boxes[valid], scores[valid], class_ids[valid]
    nms_boxes = []
    for box in boxes:
        x1, y1, x2, y2 = box
        nms_boxes.append([int(x1), int(y1), int(x2 - x1), int(y2 - y1)])

    indices = cv2.dnn.NMSBoxes(nms_boxes, scores.tolist(), conf_threshold, iou_threshold)
    if len(indices) == 0:
        return []

    results = []
    for index in np.array(indices).reshape(-1):
        x, y, w, h = nms_boxes[index]
        results.append(
            {
                "box": (x, y, x + w, y + h),
                "score": float(scores[index]),
                "class_id": int(class_ids[index]),
            }
        )
    return results

