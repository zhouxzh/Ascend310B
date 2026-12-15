"""用合成图和预测张量检查手势模型的配套文件与坐标还原。"""

import json

import numpy as np
import pytest

from hagrid_yolo.metadata import load_labels, resolve_imgsz


@pytest.mark.parametrize("folder", ["om/8T", "om/20T", "onnx"])
def test_labels_and_metadata_follow_case_layout(tmp_path, folder):
    root = tmp_path / "models"
    for directory in (folder, "metadata", "labels"):
        (root / directory).mkdir(parents=True)
    (root / "manifest.json").write_text("{}", encoding="utf-8")
    model = root / folder / ("demo.onnx" if folder == "onnx" else "demo.om")
    model.touch()
    with pytest.raises(FileNotFoundError):
        load_labels(model)
    (root / "labels/demo_labels.txt").write_text("fist\n\npalm\n", encoding="utf-8")
    meta = root / "metadata/demo_metadata.json"
    meta.write_text(json.dumps({"input_shapes": {"images": [1, 3, 320, 320]}}))
    assert load_labels(model) == ["fist", "palm"]
    assert resolve_imgsz(model) == 320
    assert resolve_imgsz(model, imgsz=640) == 640


@pytest.mark.parametrize("height,width", [(480, 640), (640, 480), (320, 320)])
def test_letterbox_round_trip_and_nms(height, width):
    from hagrid_yolo.preprocess import preprocess_image
    from hagrid_yolo.postprocess import decode_detections

    image = np.full((height, width, 3), (0, 0, 255), dtype=np.uint8)
    tensor, info = preprocess_image(image, 640)
    assert tensor.shape == (1, 3, 640, 640)
    assert tensor.dtype == np.float32
    np.testing.assert_allclose(tensor[0, :, 320, 320], [1, 0, 0])
    expected = (10, 20, 110, 120)
    scale = 640 / max(width, height)
    offset = [(640 - width * scale) / 2, (640 - height * scale) / 2] * 2
    box = np.array(expected) * scale + offset
    raw = np.array([[*box, .95, 24], [*box, .85, 24], [*box, .05, 7]], np.float32)
    result = decode_detections(raw[None], image.shape, info, .4, .5)
    assert len(result) == 1
    assert result[0]["box"] == expected
    assert result[0]["class_id"] == 24
    assert result[0]["score"] == pytest.approx(.95)


@pytest.mark.parametrize("layout", [(1, 0, 6), (1, 10, 6), (1, 6, 10)])
def test_no_confident_detection(layout):
    from hagrid_yolo.preprocess import PreprocessInfo
    from hagrid_yolo.postprocess import decode_detections

    assert decode_detections(np.zeros(layout), (640, 640), PreprocessInfo(1, 0, 0), .5, .5) == []
