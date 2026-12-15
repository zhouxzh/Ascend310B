"""用同一 JPEG 执行无采集基线或 msprof 采集任务。"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import acl
import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ssdlite.backend_base import preprocess_frame
from ssdlite.npu_backend import NpuBackend


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--om", type=Path, required=True)
    p.add_argument("--image", type=Path, default=Path("datasets/val2017/000000053994.jpg"))
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--profile", action="store_true")
    args = p.parse_args()
    if args.report.exists():
        raise FileExistsError(args.report)
    cv2.setNumThreads(1)
    image = args.image.read_bytes()
    frame = cv2.imdecode(np.frombuffer(image, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError("图片解码失败")
    model = NpuBackend(args.om, 0)
    try:
        x = np.ascontiguousarray(preprocess_frame(frame, model.input_hw))
        warmup, loops, repeats = 20, 10 if args.profile else 100, 3
        times = []
        for i in range(warmup + loops * repeats):
            start = time.perf_counter_ns()
            out = model._run_model(x)
            elapsed = (time.perf_counter_ns() - start) / 1e6
            # _run_model 使用同步 acl.mdl.execute 和同步输出拷贝。
            if not all(np.isfinite(t).all() for t in out):
                raise ValueError(f"第 {i+1} 次出现非有限值")
            if i == 0:
                reference = out
            elif any(not np.array_equal(a, b) for a, b in zip(reference, out)):
                raise ValueError(f"第 {i+1} 次原始输出变化")
            if i >= warmup:
                times.append(elapsed)
        if acl.rt.synchronize_device() != 0:
            raise RuntimeError("设备同步失败")
        data = dict(model=args.om.stem, sha256=hashlib.sha256(args.om.read_bytes()).hexdigest(),
                    image=hashlib.sha256(image).hexdigest(), tensor=hashlib.sha256(x.tobytes()).hexdigest(),
                    warmup=warmup, loops=loops, repeats=repeats, profile=args.profile,
                    host_ms=times, mean_ms=float(np.mean(times)), p50_ms=float(np.median(times)),
                    p95_ms=float(np.percentile(times, 95)))
        args.report.parent.mkdir(parents=True, exist_ok=True)
        with args.report.open("x", encoding="utf8") as f:
            json.dump(data, f, allow_nan=False)
    finally:
        model.release()


if __name__ == "__main__":
    main()
