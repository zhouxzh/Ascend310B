"""采集线程只发布最新帧，主线程独占推理上下文。"""
from collections import deque
from contextlib import contextmanager
import subprocess
from math import ceil
from threading import Condition
from time import monotonic_ns


def milliseconds():
    return monotonic_ns() / 1_000_000


class Latest:
    def __init__(self):
        self.lock = Condition()
        self.item = None
        self.captured = self.dropped = 0
        self.error = None

    def put(self, item):
        with self.lock:
            self.captured += 1
            self.dropped += int(self.item is not None)
            self.item = item
            self.lock.notify()

    def fail(self, error):
        with self.lock:
            self.error = error
            self.lock.notify()

    def take(self, timeout=3):
        with self.lock:
            if not self.lock.wait_for(lambda: self.item is not None or self.error, timeout):
                raise TimeoutError("摄像头超时")
            if self.error:
                raise self.error
            item, self.item = self.item, None
            return item, self.captured, self.dropped


@contextmanager
def fixed_cadence(index, enabled):
    """仅在明确要求时临时关闭 UVC 自动降帧，退出时恢复。"""
    if not enabled:
        yield
        return
    cmd = ["v4l2-ctl", "-d", str(index)]
    key = "exposure_auto_priority"
    current = subprocess.check_output(cmd + ["-C", key], text=True)
    old = int(current.split(":")[-1].strip())
    try:
        subprocess.run(cmd + ["-c", key + "=0"], check=True)
        yield
    finally:
        subprocess.run(cmd + ["-c", f"{key}={old}"], check=True)


def capture(cv2, index, slot, stop):
    try:
        camera = cv2.VideoCapture(index, cv2.CAP_V4L2)
        try:
            if not camera.isOpened():
                raise RuntimeError("摄像头打开失败")
            camera.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            fourcc = int(camera.get(cv2.CAP_PROP_FOURCC))
            slot.nominal_fps = camera.get(cv2.CAP_PROP_FPS)
            slot.fourcc = fourcc.to_bytes(4, "little").decode("ascii", errors="replace")
            from scripts.camera_controls import values
            slot.controls = values(index)
            print("V4L2", fourcc.to_bytes(4, "little").decode("ascii", errors="replace"),
                  "FPS", camera.get(cv2.CAP_PROP_FPS),
                  "buffers", camera.get(cv2.CAP_PROP_BUFFERSIZE), flush=True)
            while not stop.is_set():
                ok, frame = camera.read()
                if not ok or frame is None:
                    raise RuntimeError("摄像头读取失败")
                slot.put((milliseconds(), frame))
        finally:
            camera.release()
    except Exception as exc:
        slot.fail(exc)


class Window:
    def __init__(self, size=300):
        self.samples = deque(maxlen=size)

    def record(self, end, start):
        self.samples.append((end, end - start))
        n = len(self.samples)
        elapsed = end - self.samples[0][0]
        return {"window": n, "p95_ms": round(sorted(x[1] for x in self.samples)[ceil(.95*n)-1], 2),
                "fps": round(1000*(n-1)/elapsed, 2) if elapsed > 0 else None}
