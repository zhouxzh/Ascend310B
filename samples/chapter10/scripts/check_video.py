"""在板端用案例 2 的固定视频复测区域告警，按视频时钟判定，不测吞吐。"""
import hashlib
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import process
from person_decoder import configure
from monitor import Monitor
from rules import config
from scripts.download_models import HOST, MODELS_BY_PROFILE, checked, detect_tier

VIDEO_SHA256 = "45cddc9490be69345cbdab64ca583be65987e864ca408038e648db99e10516cf"


def prepare_video():
    from common.model_downloader import child, fetch, verified
    path = child(HOST / "case2", "data/demo/vtest.avi")
    row = {"bytes": 8131690, "sha256": VIDEO_SHA256}
    if not path.exists():
        fetch("https://raw.githubusercontent.com/opencv/opencv/4.x/samples/data/vtest.avi", path, row)
    if not verified(path, row):
        raise ValueError(f"保留现有文件，请核对视频大小和摘要 {path}")
    print(path, row["bytes"], VIDEO_SHA256)


class Video:
    def __init__(self, cap):
        self.cap = cap
        self.index = 0

    def take(self):
        ok, frame = self.cap.read()
        if not ok:
            raise RuntimeError(f"不能读取第 {self.index + 1} 帧")
        stamp = self.index * 100
        self.index += 1
        return (stamp, frame), self.index, 0


class Recorder(Monitor):
    def __init__(self):
        super().__init__(":memory:")
        self.events = []
        self.counts = []

    def publish(self, status, image, event):
        # 时间来自视频，不能把与计算机单调时钟的差值当成延迟。
        super().publish({"tier": status["tier"]}, image, event)
        self.counts.append(status["people"])
        if event:
            self.events.append(event)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=MODELS_BY_PROFILE, default="baseline")
    parser.add_argument("--prepare-only", action="store_true", help="仅准备并校验 OpenCV 示例视频")
    args = parser.parse_args()
    if args.prepare_only:
        prepare_video()
        return
    tier = detect_tier()
    model, digest = checked(tier, args.profile)
    path = HOST / "case2/data/demo/vtest.avi"
    if hashlib.sha256(path.read_bytes()).hexdigest() != VIDEO_SHA256:
        raise ValueError("视频摘要不同，不能直接比较")
    sys.path.insert(0, str(ROOT.parent / "case2"))
    from ssdlite.npu_backend import NpuBackend
    from utils.opencv_runtime import cv2

    recorder = Recorder()
    cap = cv2.VideoCapture(str(path))
    try:
        if cap.get(cv2.CAP_PROP_FPS) != 10:
            raise ValueError("回放时钟要求视频为 10 FPS")
        backend = NpuBackend(model, device_id=0)
        try:
            configure(backend, args.profile)
            process(cv2, backend, Video(cap), recorder, config(), {"tier": tier, "demo": True}, 150)
        finally:
            backend.release()
        rows = json.loads(recorder.read("/api/events")[2])
        result = dict(tier=tier, profile=args.profile, counts=recorder.counts,
                      model_sha256=digest, video_sha256=VIDEO_SHA256,
                      frames=len(recorder.counts), first_seven=recorder.counts[:7],
                      events=recorder.events, stored=len(rows))
        from operate import accepted
        result["matches_8t_event"] = recorder.events == [{"start_ms": 0, "confirmed_ms": 600, "count": 1}]
        result["passed"] = len(recorder.events) == 1 and accepted(recorder.events[0], rows, tier)
        print(json.dumps(result))
        if not result["passed"]:
            raise SystemExit("固定视频事件验收失败，请核对配置、模型与逐帧结果")
    finally:
        cap.release()
        recorder.db.close()


if __name__ == "__main__":
    main()
