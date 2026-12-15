"""使用固定 500 张 COCO val2017 图片评测单个 SSD OM。"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import cv2
import numpy as np
from pycocotools.coco import COCO
from pycocotools.cocoeval import COCOeval

from download_coco500 import ANNOTATIONS, INDEX, checked
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ssdlite.backend_base import preprocess_frame, decode_detections
from ssdlite.npu_backend import NpuBackend


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("datasets/coco500"))
    p.add_argument("--om", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    args = p.parse_args()
    if args.report.exists():
        raise FileExistsError(args.report)
    rows = checked(Path(__file__).with_name("coco500.json"), INDEX)
    annotation = args.data / "annotations/instances_val2017.json"
    checked(annotation, ANNOTATIONS)
    gt = COCO(str(annotation))
    cats = sorted(gt.getCatIds())
    ids = sorted(int(Path(k).stem) for k in rows)
    if len(cats) != 80 or len(set(ids)) != 500:
        raise ValueError("COCO 类别数或图片数异常")
    cv2.setNumThreads(1)
    model = NpuBackend(args.om, 0)
    predictions = []
    repeat = "mobilenetv4" in args.om.name
    try:
        for image_id in ids:
            meta = gt.imgs[image_id]
            name = "val2017/" + meta["file_name"]
            raw = (args.data / name).read_bytes()
            if hashlib.sha256(raw).hexdigest() != rows[name][1]:
                raise ValueError(name)
            frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
            if frame.shape[:2] != (meta["height"], meta["width"]):
                raise ValueError(name)
            x = np.ascontiguousarray(preprocess_frame(frame, model.input_hw))
            out = model._run_model(x)
            if not all(np.isfinite(a).all() for a in out):
                raise ValueError(f"{name} 原始输出含非有限值")
            if repeat:
                other = model._run_model(x)
                if any(not np.array_equal(a, b) for a, b in zip(out, other)):
                    raise ValueError(f"{name} 同图两次原始输出不一致")
            boxes = decode_detections(out, frame.shape, 0.01, 0.45, 100, model.ssd_decoder, True)
            for det in boxes:
                left, top, right, bottom = map(float, det["box"])
                if right > left and bottom > top:
                    predictions.append(dict(image_id=image_id, category_id=cats[det["class_id"]-1],
                                            bbox=[left, top, right-left, bottom-top], score=float(det["score"])))
    finally:
        model.release()
    ev = COCOeval(gt, gt.loadRes(predictions), "bbox")
    ev.params.imgIds = ids
    ev.evaluate()
    ev.accumulate()
    ev.summarize()
    scores = ev.stats[:3].tolist()
    if not all(0 <= score <= 1 for score in scores):
        raise ValueError(scores)
    result = dict(model=args.om.stem, sha256=hashlib.sha256(args.om.read_bytes()).hexdigest(),
                  subset=INDEX, images=len(ids), detections=len(predictions), repeated=repeat,
                  mAP=scores[0], AP50=scores[1], AP75=scores[2])
    args.report.parent.mkdir(exist_ok=True, parents=True)
    with args.report.open("x", encoding="utf8") as f:
        json.dump(result, f, allow_nan=False)
    print(result)


if __name__ == "__main__":
    main()
