"""在板端Case8工作目录中对固定HaGRIDv2子集做一次原生OM推理。"""
import argparse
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
from hagrid_yolo.preprocess import preprocess_image

DATA = ROOT / "data"
MANIFEST_SHA = "ff9acc4280f1e8d4a9eef178bf128300719d343dd35620dc7fb5e26e8cb6f7e2"
MODELS = ["YOLOv10" + s + "_" + task for s in "nx" for task in ("gestures", "hands")]


def manifest():
    data = (DATA / "manifest.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != MANIFEST_SHA:
        raise ValueError("HaGRIDv2测试子集清单不匹配")
    return json.loads(data)


def run(name):
    from hagrid_yolo.backends.acl_backend import AclModel

    items = manifest()
    path = om_dir(ROOT) / (name + ".om")
    labels = (ROOT / "models/labels" / (name + "_labels.txt")).read_text().splitlines()
    if labels != json.loads((ROOT / "models/metadata" / (name + "_metadata.json")).read_text())["names"]:
        raise ValueError("标签与模型元数据不一致")
    dest = ROOT / "docs/evidence" / ("hg340-" + name + ".npz")
    if dest.exists():
        raise FileExistsError(dest)
    cv2.setNumThreads(1)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    outputs, transforms = [], []
    device = AclModel(path)
    try:
        for filename, item in items.items():
            data = (DATA / "val" / filename).read_bytes()
            if len(data) != item["bytes"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
                raise ValueError(filename)
            image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            if list(image.shape[1::-1]) != item["size"]:
                raise ValueError(filename)
            tensor, info = preprocess_image(image, 640)
            out = device.infer(tensor)[0]
            if out.shape != (1, 300, 6) or not np.isfinite(out).all():
                raise ValueError(filename)
            outputs.append(out[0].copy())
            transforms.append([info.scale, info.pad_left, info.pad_top])
            if len(outputs) % 50 == 0:
                print(name, len(outputs), flush=True)
    finally:
        device.release()
    np.savez(dest, predictions=np.stack(outputs), transforms=transforms, names=list(items),
             model=name, labels=labels, sha256=digest, manifest=MANIFEST_SHA)
    print(name, digest, len(outputs), hashlib.sha256(dest.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=MODELS)
    run(parser.parse_args().model)
