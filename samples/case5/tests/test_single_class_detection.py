import numpy as np

from time_frequency_dashboard.inference_processing import decode_yolo_detections


def test_candidate_channels_cannot_create_modulation_labels():
    raw = np.zeros((1, 55, 2), dtype=np.float32)
    raw[0, :4, :] = 10
    raw[0, 4, 0] = .8
    raw[0, 54, 1] = .9
    boxes = decode_yolo_detections(raw, ["unused"] * 51, single_class=True,
                                   confidence_threshold=.25, iou_threshold=.7, max_detections=300)
    assert len(boxes) == 1
    assert boxes[0]["label"] == "信号候选区域"
    assert boxes[0]["class_index"] == 0
    assert np.isclose(boxes[0]["confidence"], .9)


def test_multiclass_limit_keeps_best_score_across_classes():
    raw = np.array([[5, 5, 2, 2, .4, .1], [5, 5, 2, 2, .1, .9]], dtype=np.float32)
    boxes = decode_yolo_detections(raw, ["a", "b"], confidence_threshold=.25,
                                   iou_threshold=.7, max_detections=1)
    assert [item["label"] for item in boxes] == ["b"]
