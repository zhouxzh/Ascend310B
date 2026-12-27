"""板端 C922 独立采样。关闭应用后执行，测量结束恢复控制项。"""
import argparse
import json
from pathlib import Path
import sys
import subprocess

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline import fixed_cadence, milliseconds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=0)
    args = parser.parse_args()
    import cv2
    for fixed in (False, True, False):
        with fixed_cadence(args.camera, fixed):
            cap = cv2.VideoCapture(args.camera, cv2.CAP_V4L2)
            try:
                cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                mode = subprocess.check_output(["v4l2-ctl", "-d", str(args.camera),
                                                "-C", "exposure_auto_priority"], text=True)
                stamps = []
                for i in range(131):
                    ok, frame = cap.read()
                    if not ok:
                        raise RuntimeError("读取失败")
                    if i >= 30:
                        stamps.append(milliseconds())
                print(json.dumps(dict(mode=mode.strip(), nominal=cap.get(cv2.CAP_PROP_FPS),
                                      shape=frame.shape, read_ms=stamps,
                                      actual=100000/(stamps[-1]-stamps[0]))))
            finally:
                cap.release()


if __name__ == "__main__":
    main()
