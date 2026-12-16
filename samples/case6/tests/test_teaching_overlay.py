from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("cv2")
import app
from vision.lane_detector import LaneDetector


def test_examples_only_show_course_image(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "__file__", str(tmp_path / "app.py"))
    assert app.teaching_examples() == []
    target = tmp_path / "datasets" / "case6-lane-demo-input.png"
    target.parent.mkdir()
    target.write_bytes(b"other")
    assert app.teaching_examples() == []
    public = Path(__file__).resolve().parents[3] / "src/.vuepress/public/experiment/img6"
    target.write_bytes((public / target.name).read_bytes())
    assert app.teaching_examples() == [str(target.resolve())]


def test_lane_fill_preserves_image_and_requires_two_lines():
    image = np.full((100, 100, 3), 100, np.uint8)
    detector = LaneDetector()
    lanes = {"left_lane": (10, 99, 30, 40)}
    assert detector.draw_overlay(image, lanes)[70, 50].tolist() == [100] * 3
    lanes["right_lane"] = (90, 99, 70, 40)
    result = detector.draw_overlay(image, lanes)
    assert result[70, 50].tolist() == [60, 162, 60]
    assert result[10, 10].tolist() == [100] * 3
    assert np.all(image == 100)
