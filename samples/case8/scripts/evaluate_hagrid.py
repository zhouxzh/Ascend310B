"""对每个模型的同一份原始输出比较三种后处理。"""
from collections import defaultdict
import json
from statistics import mean
import sys

import cv2
import numpy as np

from infer_hagrid import ROOT, MANIFEST_SHA, MODELS, manifest
from evaluate_rps import iou
from hagrid_yolo.preprocess import PreprocessInfo
from hagrid_yolo.postprocess import decode_detections

MODES = ("none", "global", "class")


def targets(item, hands):
    w, h = item["size"]
    merged = not hands and item["united_bbox"] is not None
    boxes = item["united_bbox"] if merged else item["bboxes"]
    labels = item["united_label"] if merged else item["labels"]
    if len(boxes) != len(labels):
        raise ValueError("框数与标签数不同")
    return [["hand" if hands else label, x*w, y*h, (x+bw)*w, (y+bh)*h]
            for label, (x, y, bw, bh) in zip(labels, boxes)]


def decode(raw, transform, size, labels, hands):
    w, h = size
    scale, left, top = transform
    rows = raw[raw[:, 4] > np.float32(.001)]
    boxes = rows[:, :4].copy()
    boxes[:, [0, 2]] = ((boxes[:, [0, 2]] - int(left)) / float(scale)).clip(0, w-1)
    boxes[:, [1, 3]] = ((boxes[:, [1, 3]] - int(top)) / float(scale)).clip(0, h-1)
    xywh = [[int(x), int(y), int(u-x), int(v-y)] for x, y, u, v in boxes]
    scores = rows[:, 4].tolist()
    names = ["hand" if hands else labels[int(c)] for c in rows[:, 5]]
    groups = defaultdict(list)
    for i, name in enumerate(names):
        groups[name].append(i)

    def suppress(indices):
        if not indices:
            return []
        keep = cv2.dnn.NMSBoxes([xywh[i] for i in indices], [scores[i] for i in indices], .001, .45)
        return [indices[j] for j in np.asarray(keep).reshape(-1)]

    all_ids = list(range(len(rows)))
    selected = [all_ids, suppress(all_ids), sorted(i for ids in groups.values() for i in suppress(ids))]
    result = {}
    for mode, ids in zip(MODES, selected):
        predictions = []
        for i in ids:
            x, y, bw, bh = xywh[i]
            predictions.append([names[i], scores[i], x, y, x+bw, y+bh])
        result[mode] = sorted(predictions, key=lambda d: -d[1])
    # 横向对照网页默认阈值下的实际解码，避免把坐标处理差异算作NMS效果。
    app = decode_detections(raw.copy(), (h, w), PreprocessInfo(float(scale), int(left), int(top)), .25, .45)
    check = [["hand" if hands else labels[d["class_id"]], d["score"], *d["box"]] for d in app]
    if check != [d for d in result["global"] if d[1] > .25]:
        raise ValueError("默认后处理与应用不一致")
    return result


def measure(images, mode):
    truth, pred = defaultdict(lambda: defaultdict(list)), defaultdict(list)
    for idx, item in enumerate(images):
        for c, *b in item["gt"]:
            truth[c][idx].append(b)
        count = defaultdict(int)
        for c, score, *box in item[mode]:
            if count[c] < 100:
                pred[c].append((score, idx, box))
            count[c] += 1
    if set(pred) - set(truth):
        raise ValueError("存在标注集之外的预测类别")
    total = tp = reported = 0
    aps = []
    for c, targets_by_image in truth.items():
        ng = sum(map(len, targets_by_image.values()))
        total += ng
        ordered = sorted(pred[c], key=lambda p: -p[0])
        reported += sum(s > .25 for s, _, _ in ordered)
        class_ap = []
        for threshold in np.linspace(.5, .95, 10):
            remaining = {k: v.copy() for k, v in targets_by_image.items()}
            hits = []
            for score, idx, box in ordered:
                candidates = remaining.get(idx, [])
                overlaps = [iou(box, gt) for gt in candidates]
                ok = bool(overlaps) and max(overlaps) >= threshold
                if ok:
                    candidates.pop(overlaps.index(max(overlaps)))
                    if threshold == .5 and score > .25:
                        tp += 1
                hits.append(ok)
            cumulative = np.cumsum(hits)
            precision = cumulative / np.arange(1, len(hits)+1)
            envelope = np.r_[np.maximum.accumulate(precision[::-1])[::-1], 0.]
            indices = np.searchsorted(cumulative / ng, np.linspace(0, 1, 101))
            class_ap.append(float(envelope[indices].mean()))
        aps.append(class_ap)
    return dict(mode=mode, classes=len(truth), gt=total, tp=tp, fp=reported-tp, fn=total-tp,
                precision=tp/reported if reported else 0, recall=tp/total,
                ap50=mean(a[0] for a in aps), ap=float(np.mean(aps)))


def run(model):
    path = ROOT / "docs/evidence" / ("hg340-" + model)
    items = manifest()
    data = np.load(path.with_suffix(".npz"), allow_pickle=False)
    if str(data["manifest"]) != MANIFEST_SHA or data["names"].tolist() != list(items) or str(data["model"]) != model:
        raise ValueError("模型或样本顺序错误")
    hands = model.endswith("_hands")
    labels = data["labels"].tolist()
    images = []
    for item, raw, tr in zip(items.values(), data["predictions"], data["transforms"]):
        images.append(dict(gt=targets(item, hands), **decode(raw, tr, item["size"], labels, hands)))
    if len(images) != 340:
        raise ValueError("图片数错误")
    path.with_suffix(".boxes.json").write_text(json.dumps(images, allow_nan=False))
    summary = dict(model=model, sha256=str(data["sha256"]), rows=[measure(images, m) for m in MODES])
    path.with_suffix(".scores.json").write_text(json.dumps(summary, allow_nan=False))
    print(json.dumps(summary))


if __name__ == "__main__":
    for name in sys.argv[1:] or MODELS:
        if name not in MODELS:
            raise ValueError(name)
        run(name)
