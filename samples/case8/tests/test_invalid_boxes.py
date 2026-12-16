import numpy as np
import pytest

from hagrid_yolo.preprocess import PreprocessInfo
from hagrid_yolo.postprocess import decode_detections


def decode(rows):
    return decode_detections(np.asarray(rows, np.float32), (640, 640), PreprocessInfo(1, 0, 0), .25, .45)


def test_one_bad_box_does_not_reinterpret_all_coordinates():
    result = decode([[10, 10, 110, 110, .9, 1], [100, 90, 80, 70, .8, 2]])
    assert [item["box"] for item in result] == [(10, 10, 110, 110)]


def test_invalid_model_output_is_not_a_negative_detection():
    with pytest.raises(ValueError, match="Non-finite"):
        decode([[0, 0, 10, 10, np.nan, 1]])
    with pytest.raises(ValueError, match="YOLOv10"):
        decode(np.zeros((100, 5)))


def test_inconsistent_descriptor_does_not_guess_output_type():
    from hagrid_yolo.backends.acl_backend import AclModel

    with pytest.raises(ValueError, match="Output shape"):
        AclModel._output_dtype(None, 16, (1, 300, 6))
