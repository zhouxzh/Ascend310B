"""用相同图片比较 ONNX 与板端 OM 原始输出，并测量推理和检测耗时。"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import cv2
import numpy as np
import onnxruntime as ort

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ssdlite.backend_base import preprocess_frame
from ssdlite.npu_backend import NpuBackend


def stats(ms):
    return dict(mean_ms=float(np.mean(ms)), p50_ms=float(np.percentile(ms, 50)),
                p95_ms=float(np.percentile(ms, 95)), fps=1000 / float(np.mean(ms)))


def error(ref, actual):
    if ref.shape != actual.shape or not np.isfinite(actual).all() or not np.isfinite(ref).all():
        raise ValueError("输出形状或数值异常")
    a, b = ref.astype(np.float64).ravel(), actual.astype(np.float64).ravel()
    delta = np.abs(a - b)
    norm = np.linalg.norm(a) * np.linalg.norm(b)
    if not norm:
        raise ValueError("存在全零输出")
    return float(delta.max()), float(delta.mean()), float(a.dot(b) / norm)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--om", required=True, type=Path)
    ap.add_argument("--onnx", type=Path)
    ap.add_argument("--data", type=Path, default=Path("datasets"))
    ap.add_argument("--report", type=Path, required=True)
    args = ap.parse_args()
    if args.report.exists():
        raise FileExistsError(args.report)
    source = args.onnx or Path("models/onnx") / args.om.with_suffix(".onnx").name
    files = sorted((args.data / "val2017").glob("*.jpg"))
    if len(files) != 32:
        raise ValueError("请先下载并校验 COCO 32 张测试图片")
    cv2.setNumThreads(1)
    images = [cv2.imread(str(p)) for p in files]
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
    cpu = ort.InferenceSession(str(source), options, providers=["CPUExecutionProvider"])
    backend = NpuBackend(args.om, 0)
    try:
        xs = [np.ascontiguousarray(preprocess_frame(img, backend.input_hw)) for img in images]
        for _ in range(10):
            backend._run_model(xs[0])
        raw, full, counts = [], [], []
        for _ in range(3):
            for x in xs:
                start = time.perf_counter_ns()
                backend._run_model(x)
                raw.append((time.perf_counter_ns() - start) / 1e6)
        for img in images:
            start = time.perf_counter_ns()
            detections = backend.infer(img, 0.5, 0.45, 100)
            full.append((time.perf_counter_ns() - start) / 1e6)
            counts.append(len(detections))
        errors = {"boxes": [], "scores": []}
        for x in xs:
            refs = cpu.run(None, {cpu.get_inputs()[0].name: x})
            outs = backend._run_model(x)
            if len(outs) != 2 or sorted(t.shape for t in refs) != sorted(t.shape for t in outs):
                raise ValueError("ONNX 与 OM 的输出不匹配")
            for ref in refs:
                actual = next(t for t in outs if t.shape == ref.shape)
                key = {4: "boxes", 81: "scores"}[ref.shape[1]]
                errors[key].append(error(ref, actual))
        summary = {key: dict(max_abs=max(t[0] for t in v), mean_abs=float(np.mean([t[1] for t in v])),
                             mean_cosine=float(np.mean([t[2] for t in v]))) for key, v in errors.items()}
        result = dict(model=args.om.stem, onnx_sha256=digest(source), om_sha256=digest(args.om),
                      images={p.name: digest(p) for p in files}, warmup=10, repeats=3,
                      inference=stats(raw), detection=stats(full), errors=summary,
                      raw_ms=raw, detection_ms=full, counts=counts, per_image_errors=errors)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        with args.report.open("x", encoding="utf8") as out:
            json.dump(result, out, allow_nan=False)
        print(args.om.stem, result["inference"], summary)
    finally:
        backend.release()


if __name__ == "__main__":
    main()
