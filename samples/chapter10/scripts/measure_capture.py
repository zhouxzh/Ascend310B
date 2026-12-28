"""板端 C922 独立采样。关闭应用后执行，测量结束恢复控制项。"""
import argparse
import json
from pathlib import Path
import sys
import signal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline import milliseconds
from scripts import camera_controls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=0)
    camera_controls.options(parser)
    parser.add_argument("--fixed-cadence", action="store_true")
    parser.add_argument("--log", type=Path)
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    import cv2
    supported = "exposure_auto_priority" in camera_controls.inspect(args.camera)
    sweep = supported and not args.fixed_cadence and args.exposure_mode == "native"
    for fixed in ((False, True, False) if sweep else (args.fixed_cadence,)):
        args.fixed_cadence = fixed
        with camera_controls.temporary(args, args.log) as record:
            cap = cv2.VideoCapture(args.camera, cv2.CAP_V4L2)
            try:
                cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                mode = camera_controls.values(args.camera)
                if not record["requested"].items() <= mode.items():
                    raise RuntimeError("相机控制项不匹配")
                brightness = []
                stamps = []
                for i in range(131):
                    ok, frame = cap.read()
                    if not ok:
                        raise RuntimeError("读取失败")
                    if i >= 30:
                        stamps.append(milliseconds())
                        brightness.append(float(cv2.cvtColor(frame[::8, ::8], cv2.COLOR_BGR2GRAY).mean()))
                print(json.dumps(dict(mode=mode, brightness=brightness, nominal=cap.get(cv2.CAP_PROP_FPS),
                                      shape=frame.shape, read_ms=stamps,
                                      actual=100000/(stamps[-1]-stamps[0]))))
            finally:
                cap.release()


if __name__ == "__main__":
    main()
