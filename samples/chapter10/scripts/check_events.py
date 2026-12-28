"""拼接固定视频首秒和空白帧，在可控时间线上复核两次占用。"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import process
from person_decoder import configure
from rules import config
from scripts.check_video import Recorder, VIDEO_SHA256
from scripts.download_models import SAMPLES, HOST, MODELS_BY_PROFILE, checked, detect_tier


class Sequence:
    def __init__(self, frames):
        self.frames = frames
        self.index = 0

    def take(self):
        i = self.index
        self.index += 1
        return (100*i, self.frames[i].copy()), i+1, 0


def evaluate(events, intervals):
    hits = set()
    delays = []
    false = repeats = 0
    for event in events:
        at = event["confirmed_ms"]
        match = next((k for k, (a, b) in enumerate(intervals) if a <= at < b), None)
        if match is None:
            false += 1
        elif match in hits:
            repeats += 1
        else:
            hits.add(match)
            delays.append(at-intervals[match][0])
    return dict(missed=len(intervals)-len(hits), false=false, repeats=repeats, delays_ms=delays)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=MODELS_BY_PROFILE, default="baseline")
    args = parser.parse_args()
    tier = detect_tier()
    model, digest = checked(tier, args.profile)
    path = HOST / "case2/data/demo/vtest.avi"
    if hashlib.sha256(path.read_bytes()).hexdigest() != VIDEO_SHA256:
        raise ValueError("视频摘要不同")
    sys.path.insert(0, str(SAMPLES/"case2"))
    from ssdlite.npu_backend import NpuBackend
    from utils.opencv_runtime import cv2
    import numpy as np

    cap = cv2.VideoCapture(str(path))
    try:
        if cap.get(cv2.CAP_PROP_FPS) != 10:
            raise ValueError("回放时钟要求视频为 10 FPS")
        segment = []
        for _ in range(10):
            ok, frame = cap.read()
            if not ok:
                raise RuntimeError("片段过短")
            segment.append(frame)
    finally:
        cap.release()
    blank = np.zeros_like(segment[0])
    # 短暂出现、持续出现、短遮挡后返回、超过冷却再进入。
    frames = segment[:3] + [blank]*5 + segment + [blank]*2 + segment + [blank]*12 + segment
    intervals = [(800, 3000), (4200, 5200)]
    recorder = Recorder()
    net = NpuBackend(model, 0)
    try:
        configure(net, args.profile)
        process(cv2, net, Sequence(frames), recorder, config(), dict(tier=tier, demo=True), len(frames))
        score = evaluate(recorder.events, intervals)
        print(json.dumps(dict(profile=args.profile, tier=tier, model=digest, counts=recorder.counts,
                              events=recorder.events, intervals=intervals, **score)))
        if score != dict(missed=0, false=0, repeats=0, delays_ms=[600, 600]):
            raise SystemExit(1)
    finally:
        net.release()
        recorder.db.close()


if __name__ == "__main__":
    main()
