"""对公开 RPS 验证集按图、按类匹配。仅依赖 Python 标准库。"""
import json
from pathlib import Path
from statistics import mean
import sys

CLASSES = {"fist": 0, "palm": 1, "stop": 1, "stop_inverted": 1,
           "peace": 2, "peace_inverted": 2}


def iou(a, b):
    def area(box):
        return max(0, box[2]-box[0]) * max(0, box[3]-box[1])
    inter = area((max(a[0], b[0]), max(a[1], b[1]),
                  min(a[2], b[2]), min(a[3], b[3])))
    union = area(a) + area(b) - inter
    return inter / union if union > 0 else 0


def match(images, field, hands, cls, threshold):
    gt, predictions = {}, []
    for key, item in images.items():
        gt[key] = [box for c, *box in item["gt"] if hands or c == cls]
        for label, score, *box in item[field]:
            if hands or CLASSES.get(label) == cls:
                predictions.append((key, score, box))
    total = sum(map(len, gt.values()))
    if not total:
        raise ValueError("评估类别缺少标注")
    tp = 0
    envelope = [0.0] * 101
    for rank, (key, _, box) in enumerate(sorted(predictions, key=lambda p: -p[1]), 1):
        candidates = gt[key]
        if not candidates:
            continue
        j = max(range(len(candidates)), key=lambda i: iou(box, candidates[i]))
        if iou(box, candidates[j]) >= threshold:
            candidates.pop(j)
            tp += 1
            for r in range(101):
                # 与 COCOeval 的 linspace(0, 1, 101) 保持相同浮点边界。
                if r * .01 > tp / total:
                    break
                envelope[r] = max(envelope[r], tp / rank)
    return tp, len(predictions)-tp, total-tp, mean(envelope)


def evaluate(report):
    images = report["images"]
    if len(images) != 100 or [sum(c == j for item in images.values()
                              for c, *_ in item["gt"]) for j in range(3)] != [58, 56, 46]:
        raise ValueError("验证集不完整")
    hands = report["model"].endswith("_hands")
    classes = range(1 if hands else 3)
    counts = [match(images, "operating", hands, c, .50)[:3] for c in classes]
    tp, fp, fn = map(sum, zip(*counts))
    excluded = sum(len(item["operating"]) for item in images.values()) - tp - fp
    aps = [[match(images, "ranked", hands, c, t/100)[3] for t in range(50, 96, 5)]
           for c in classes]
    return dict(model=report["model"], om=report["om"], dataset=report["dataset"],
                counts=counts, tp=tp, fp=fp, fn=fn, excluded=excluded,
                precision=tp/(tp+fp) if tp+fp else 0, recall=tp/(tp+fn),
                ap50=mean(row[0] for row in aps), ap=mean(map(mean, aps)))


if __name__ == "__main__":
    for filename in sys.argv[1:]:
        print(json.dumps(evaluate(json.loads(Path(filename).read_text()))))
