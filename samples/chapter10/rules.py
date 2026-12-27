"""只处理观测，不依赖摄像头、系统时钟或 PyACL。"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT = ROOT / "configs/default.json"


def config(path=DEFAULT):
    values = json.loads(Path(path).read_bytes())
    left, top, right, bottom = values["roi"]
    if any(type(value) not in (int, float) for value in
           (left, top, right, bottom, values["score"], values["nms"])):
        raise ValueError("区域与阈值必须是数值")
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        raise ValueError("区域应为归一化的左、上、右、下边界")
    for key in ("score", "nms"):
        if not 0 < values[key] <= 1:
            raise ValueError(key)
    for key in ("hold_ms", "cooldown_ms", "max_gap_ms"):
        if type(values[key]) is not int or values[key] <= 0:
            raise ValueError(key)
    return values


def people(detections, width, height, cfg):
    """输入为原图像素坐标。以框底边中点近似脚部位置。"""
    left, top, right, bottom = cfg["roi"]
    for item in detections:
        if item["class_id"] != 1 or not cfg["score"] <= item["score"] <= 1:
            continue
        x1, y1, x2, y2 = map(float, item["box"])
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            continue
        x, y = (x1 + x2) / (2 * width), y2 / height
        if left <= x < right and top <= y < bottom:
            yield (x1, y1, x2, y2)


class Alarm:
    def __init__(self, cfg):
        self.cfg = cfg
        self.reset()

    def reset(self):
        self.state = "idle"
        self.since = self.last = None

    def observe(self, t, count):
        """单调毫秒。仅在确认新事件的那一帧返回事件。"""
        if not math.isfinite(t) or t < 0 or count < 0:
            raise ValueError("非法观测")
        if self.last is not None:
            if t <= self.last:
                raise ValueError("时间必须严格递增")
            if t - self.last > self.cfg["max_gap_ms"]:
                self.reset()
        self.last = t
        if self.state == "cooling" and t - self.since >= self.cfg["cooldown_ms"]:
            self.state = "idle"
        if count:
            if self.state == "idle":
                self.state, self.since = "pending", t
            elif self.state == "cooling":
                self.state = "active"
            elif self.state == "pending" and t - self.since >= self.cfg["hold_ms"]:
                self.state = "active"
                return {"start_ms": self.since, "confirmed_ms": t, "count": count}
        elif self.state == "pending":
            self.state = "idle"
        elif self.state == "active":
            self.state, self.since = "cooling", t
        return None
