"""固定视频亮度敏感性诊断。像素乘法不能模拟真实的曝光或噪声。"""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.check_events import Sequence, evaluate
from scripts.check_video import Recorder, VIDEO_SHA256
from scripts.download_models import SAMPLES, HOST, checked, detect_tier
from app import process
from rules import config
from person_decoder import configure


def main():
    tier = detect_tier()
    path, digest = checked(tier, "lut")
    video = HOST/"case2/data/demo/vtest.avi"
    if hashlib.sha256(video.read_bytes()).hexdigest() != VIDEO_SHA256:
        raise ValueError("视频摘要不一致")
    sys.path.insert(0, str(SAMPLES/"case2"))
    from ssdlite.npu_backend import NpuBackend
    from utils.opencv_runtime import cv2
    import numpy as np

    reader = cv2.VideoCapture(str(video))
    try:
        original = []
        if reader.get(cv2.CAP_PROP_FPS) != 10:
            raise ValueError("回放要求 10 FPS")
        for _ in range(10):
            ok, image = reader.read()
            if not ok:
                raise ValueError("片段过短")
            original.append(image)
    finally:
        reader.release()
    net = NpuBackend(path, 0)
    try:
        configure(net, "lut")
        blank = np.zeros_like(original[0])
        for scale in (1, .5, .25, .15):
            segment = [cv2.convertScaleAbs(frame, alpha=scale) for frame in original]
            frames = segment[:3]+[blank]*5+segment+[blank]*2+segment+[blank]*12+segment
            recorder = Recorder()
            try:
                process(cv2, net, Sequence(frames), recorder, config(), dict(tier=tier, demo=True), len(frames))
                score = evaluate(recorder.events, [(800, 3000), (4200, 5200)])
                print(json.dumps(dict(tier=tier, model_sha256=digest, video_sha256=VIDEO_SHA256,
                                      scale=scale, counts=recorder.counts, events=recorder.events, **score)))
            finally:
                recorder.db.close()
    finally:
        net.release()


if __name__ == "__main__":
    main()
