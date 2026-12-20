"""在 Case8 板端工作目录执行，只接受已校验的公开验证集。"""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.case_assets import om_dir


import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hagrid_yolo.backends.acl_backend import AclModel
from hagrid_yolo.postprocess import decode_detections
from hagrid_yolo.preprocess import preprocess_image

DATA = ROOT / "data"
SHA = "cc5dece730a966670f8d964587f5db65f9f0900941c8e7ff7fd375d2d5497f25"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(name):
    if name not in ["YOLOv10" + s + "_" + t for s in "nx" for t in ("gestures", "hands")]:
        raise ValueError(name)
    manifest = DATA / "SHA256SUMS"
    if digest(manifest) != SHA:
        raise ValueError("数据清单不匹配")
    for line in manifest.read_text().splitlines():
        sha, filename = line.split()
        if digest(DATA / filename) != sha:
            raise ValueError(filename)
    cv2.setNumThreads(1)
    path = om_dir(ROOT) / (name + ".om")
    labels = (ROOT / "models/labels" / (name + "_labels.txt")).read_text().splitlines()
    report = dict(model=name, om=digest(path), dataset=SHA, images={})
    device = AclModel(path)
    try:
        for i in range(1, 101):
            key = f"val_{i:03d}"
            image = cv2.imread(str(DATA / "images/val" / (key + ".jpg")))
            h, w = image.shape[:2]
            tensor, info = preprocess_image(image, 640)
            out = device.infer(tensor)[0]
            if out.shape != (1, 300, 6) or not np.isfinite(out).all():
                raise ValueError(key)
            target = []
            for line in (DATA / "labels/val" / (key + ".txt")).read_text().splitlines():
                cls, cx, cy, bw, bh = map(float, line.split())
                target.append([int(cls), (cx-bw/2)*w, (cy-bh/2)*h, (cx+bw/2)*w, (cy+bh/2)*h])
            item = dict(size=[w, h], gt=target)
            for field, conf in (("operating", .25), ("ranked", .001)):
                det = decode_detections(out[0].copy(), image.shape, info, conf, .45)
                item[field] = [[labels[d["class_id"]], d["score"], *d["box"]] for d in det]
            report["images"][key] = item
    finally:
        device.release()
    dest = ROOT / "docs/evidence" / ("rps-" + name + ".json")
    dest.write_text(json.dumps(report, allow_nan=False))
    print(name, len(report["images"]), digest(dest))


if __name__ == "__main__":
    run(sys.argv[1])
