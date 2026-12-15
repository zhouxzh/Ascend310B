"""板端对照实验。输入和原始结果保留在 Case8 独立工作目录。"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.case_assets import om_dir

from time import perf_counter_ns

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hagrid_yolo.postprocess import decode_detections
from hagrid_yolo.preprocess import PreprocessInfo, preprocess_image


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def compare_nms(rows, shape, info):
    """保留样例的坐标还原和过滤规则，只改变分组。"""
    def decode(group):
        return decode_detections(group.copy(), shape, info, 0.25, 0.45)
    keep = rows[rows[:, 4] >= 0.25]
    combined = decode(rows)
    separate = [item for c in np.unique(keep[:, 5])
                for item in decode(keep[keep[:, 5] == c])]
    return [len(keep), len(combined), len(separate)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=["YOLOv10" + s + "_" + t
                        for s in ("n", "x") for t in ("gestures", "hands")])
    name = parser.parse_args().model
    from hagrid_yolo.backends.acl_backend import AclModel
    import onnxruntime as ort
    cv2.setNumThreads(1)
    base = ROOT / "models" / name
    om, onnx = om_dir(ROOT) / (name + ".om"), base.parent / "onnx" / (name + ".onnx")
    labels = (base.parent / "labels" / (name + "_labels.txt")).read_text().splitlines()
    report = dict(model=name, om=digest(om), onnx=digest(onnx), bytes=om.stat().st_size,
                  images={}, times=[], nms_fixture={})
    for test, cls in (("same", 0), ("different", 1)):
        rows = np.array([[10, 10, 110, 110, .9, 0],
                         [20, 20, 120, 120, .8, cls]], np.float32)
        report["nms_fixture"][test] = compare_nms(rows, (640, 640), PreprocessInfo(1, 0, 0))
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    ref = ort.InferenceSession(str(onnx), options, providers=["CPUExecutionProvider"])
    device = AclModel(om)
    try:
        tensor = np.zeros((1, 3, 640, 640), dtype=np.float32)
        for _ in range(5):
            device.infer(tensor)
        for _ in range(3):
            times = []
            for _ in range(20):
                begin = perf_counter_ns()
                device.infer(tensor)
                times.append((perf_counter_ns() - begin) / 1e6)
            report["times"].append(times)
        report["ms"] = np.round(np.percentile(report["times"], [50, 95]), 2).tolist()
        for stem in ("fist", "thumb_up", "pointing_up", "victory", "left_hands", "right_hands"):
            path = ROOT / "inputs" / (stem + ".jpg")
            frame = cv2.imread(str(path))
            tensor, info = preprocess_image(frame, 640)
            item = {"sha256": digest(path)}
            for kind, result in (("onnx", ref.run(None, {"images": tensor})[0]),
                                 ("om", device.infer(tensor)[0])):
                assert result.shape == (1, 300, 6) and np.isfinite(result).all()
                rows = result[0]
                best = rows[rows[:, 4].argmax()]
                item[kind] = [labels[int(best[5])], round(float(best[4]), 6),
                              compare_nms(rows, frame.shape, info)]
            report["images"][stem] = item
    finally:
        device.release()
    print(json.dumps(report))


if __name__ == "__main__":
    main()
