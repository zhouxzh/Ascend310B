"""实验室区域告警。仅在开发板上启动。"""
import argparse
import json
from contextlib import ExitStack
from pathlib import Path
from threading import Event, Thread
import sys

from monitor import Monitor, make_server
from person_decoder import configure
from pipeline import Latest, Window, capture, milliseconds
from scripts import camera_controls
import hashlib
import signal
import uuid
import os
from rules import Alarm, ROOT, DEFAULT, config, people
from scripts.download_models import HOST, MODELS_BY_PROFILE, checked, detect_tier

VERSION = "2.3"


def process(cv2, backend, slot, monitor, cfg, info, limit, report=None):
    alarm, window = Alarm(cfg), Window()
    processed = 0
    first_stamp = None
    while not limit or processed < limit:
        (stamp, frame), captured, dropped = slot.take()
        taken = milliseconds()
        if first_stamp is None:
            first_stamp, first_count = stamp, captured
        capture_fps = (round(1000*(captured-first_count)/(stamp-first_stamp), 2)
                       if stamp > first_stamp else None)
        height, width = frame.shape[:2]
        if not processed and report is not None and info.get("schema") == 2:
            if not info["requested"].items() <= slot.controls.items():
                raise RuntimeError("打开视频流后控制项变化")
            info.update(width=width, height=height, fourcc=slot.fourcc, controls=slot.controls,
                        nominal_fps=slot.nominal_fps)
            print(json.dumps(dict(info, config=cfg, frames=limit)), file=report, flush=True)
        detections, profile = backend.infer_with_profile(
            frame, cfg["score"], cfg["nms"], 100, allowed_class_ids=[1])
        boxes = list(people(detections, width, height, cfg))
        if info.get("demo") and info.get("inject_miss"):
            boxes = []
        event = alarm.observe(stamp, len(boxes))
        processed += 1
        l, t, r, b = cfg["roi"]
        cv2.rectangle(frame, (int(l*width), int(t*height)), (int(r*width), int(b*height)),
                      (60, 200, 255), 2)
        for box in boxes:
            x1, y1, x2, y2 = map(int, box)
            cv2.rectangle(frame, (x1, y1), (x2, y2), (90, 230, 110), 2)
        if width > 800:
            frame = cv2.resize(frame, (800, round(height*800/width)))
        ok, image = cv2.imencode(".jpg", frame)
        if not ok:
            raise RuntimeError("预览编码失败")
        encoded = milliseconds()
        stats = ({"fps": None, "window": 0, "p95_ms": None} if info.get("demo")
                 else window.record(encoded, stamp))
        status = dict(info, state=alarm.state, people=len(boxes), captured=captured,
                      nominal_fps=vars(slot).get("nominal_fps"),
                      dropped=dropped, processed=processed, width=width, height=height,
                      stages_ms=profile, capture_fps=capture_fps, **stats)
        if not info.get("demo"):
            status["read_ms"] = stamp
        elif event:
            info["last_event"] = event
            status["last_event"] = event
        status.update(uptime_s=round((stamp-first_stamp)/1000, 2),
                      drop_fraction=dropped/captured)
        monitor.publish(status, image.tobytes(), event)
        if report is not None:
            print(json.dumps(dict(status, read_ms=stamp, taken_ms=taken, encoded_ms=encoded,
                                  published_ms=milliseconds(), alarm=event is not None),
                             separators=(",", ":")), file=report)
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=MODELS_BY_PROFILE, default="baseline")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--demo", action="store_true", help="固定视频演练，独立数据库")
    parser.add_argument("--drill", action="store_true", help="演练前十帧后短暂保留 HTTP 结果")
    parser.add_argument("--inject-miss", action="store_true", help="仅在演练中模拟丢失全部检测框")
    parser.add_argument("--build", default=VERSION)
    parser.add_argument("--fixed-cadence", action="store_true", help="临时关闭 C922 自动曝光降帧")
    parser.add_argument("--port", type=int, default=7810)
    parser.add_argument("--config", default=DEFAULT)
    parser.add_argument("--frames", type=int, default=0, help="处理指定帧数后退出，0 为持续运行")
    parser.add_argument("--report", type=Path, help="有限帧实验的 JSONL 记录，不能覆盖已有文件")
    camera_controls.options(parser)
    args = parser.parse_args()
    if args.demo and (args.exposure_mode != "native" or args.exposure_value is not None):
        parser.error("演练视频不能设置曝光")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    if args.drill and (not args.demo or args.frames != 10) or args.inject_miss and not args.drill:
        parser.error("故障注入仅限 --demo --drill --frames 10")
    if args.frames < 0:
        parser.error("帧数不能为负")
    if args.report and not args.frames:
        parser.error("保存报告时必须指定正数 --frames")
    if args.demo and (args.report or args.fixed_cadence or args.frames > 150):
        parser.error("演练模式只允许前 150 帧，不输出性能报告")
    cfg = config(args.config)
    tier = detect_tier()
    path, digest = checked(tier, args.profile)
    info = dict(tier=tier, model_sha256=digest, profile=args.profile, inject_miss=args.inject_miss,
                model=path.stem, version=VERSION, build=args.build, schema=2,
                config_sha256=hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest(),
                run_id=uuid.uuid4().hex, pid=os.getpid(), camera=args.camera, fixed_cadence=args.fixed_cadence, demo=args.demo)
    sys.path.insert(0, str(ROOT.parent / "case2"))
    from ssdlite.npu_backend import NpuBackend
    from utils.opencv_runtime import cv2

    with ExitStack() as stack:
        report = None
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            report = stack.enter_context(args.report.open("x", encoding="utf-8"))
        backend = NpuBackend(path, device_id=0)
        stack.callback(backend.release)
        configure(backend, args.profile)
        backend.print_model_io()
        data = HOST / "chapter10/data"
        data.mkdir(exist_ok=True)
        monitor = Monitor(data / ("demo.sqlite3" if args.demo else "events.sqlite3"))
        stack.callback(monitor.db.close)
        server = stack.enter_context(make_server(monitor, args.port))
        Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.shutdown)
        if args.demo:
            from scripts.check_video import Video, VIDEO_SHA256
            from hashlib import sha256
            video = HOST / "case2/data/demo/vtest.avi"
            if sha256(video.read_bytes()).hexdigest() != VIDEO_SHA256:
                raise ValueError("演练视频摘要不同")
            cap = cv2.VideoCapture(str(video))
            stack.callback(cap.release)
            if cap.get(cv2.CAP_PROP_FPS) != 10:
                raise ValueError("视频时钟要求 10 FPS")
            print(process(cv2, backend, Video(cap), monitor, cfg, info, args.frames or 150))
            if args.drill:
                Event().wait(2.8)
            return
        controls = stack.enter_context(camera_controls.temporary(
            args, args.report.with_suffix(".controls") if report else None))
        info.update(device=controls["name"], requested=controls["requested"], controls=controls["active"])
        stop, slot = Event(), Latest()
        worker = Thread(target=capture, args=(cv2, args.camera, slot, stop), daemon=True)
        worker.start()
        stack.callback(worker.join, 4)
        stack.callback(stop.set)
        print(f"http://127.0.0.1:{args.port}/", flush=True)
        print(process(cv2, backend, slot, monitor, cfg, info, args.frames, report))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
