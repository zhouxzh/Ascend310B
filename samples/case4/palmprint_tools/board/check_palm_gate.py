"""在板端对照 EfficientNet-B0 的 ONNX 与当前 OM，只使用合成输入。"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def samples():
    import cv2
    from palmprint_workbench.config import ROOT

    for seed in range(19):
        if seed == 12:
            image = cv2.imread(str(ROOT / "data/synthetic-roi.png"))
            if image is None:
                raise FileNotFoundError("请先运行 python scripts/download_datasets.py")
        else:
            shape = (416, 416, 3) if seed < 12 else (30, 32, 3)
            image = np.random.default_rng(seed).integers(0, 256, shape, dtype=np.uint8)
            if seed in (10, 11):
                image = cv2.GaussianBlur(image, (15, 15), 4)
            if seed > 12:
                image = cv2.resize(image, (416, 416))
        yield seed, image


def evaluate(ref, outputs, threshold):
    """每轮都与同一个 ONNX 输出比较，保留首次输出和最差偏差。"""
    if not outputs or ref.shape != (1, 2) or any(y.shape != ref.shape for y in outputs):
        raise ValueError("输出形状不符合双分类模型")
    values = np.vstack([ref, *outputs]).astype(np.float64)
    if not np.isfinite(values).all():
        raise ValueError("输出包含 NaN 或 Inf")
    exp = np.exp(values - values.max(axis=1, keepdims=True))
    probs = exp[:, 0] / exp.sum(axis=1)
    decisions = probs >= threshold
    return dict(
        max_abs=float(np.abs(values[0] - values[1:]).max()),
        palm_probabilities=probs.tolist(),
        same_decision=bool(np.all(decisions[1:] == decisions[0])),
        changed=sum(not np.array_equal(outputs[0], other) for other in outputs[1:]),
    )


def compare(repeats, candidate=None):
    import onnxruntime as ort
    from palmprint_workbench.config import MODEL_ASSET_ROOT, ROOT
    from palmprint_workbench.domain.registry import resolve_model_asset
    from palmprint_workbench.runtime.candidate_runners import (
        _CandidateRunner, _preprocess, candidate_spec, verify_candidate_asset,
    )

    spec = candidate_spec("palm_reject_efficientnet_b0")
    if candidate is None:
        om = verify_candidate_asset(spec)
    else:
        om = candidate.resolve(strict=True)
        if om.suffix != ".om" or (ROOT / "docs/evidence").resolve() not in om.parents:
            raise ValueError("测试转换结果时请指定当前案例 reports 下的 OM 文件")
    onnx = resolve_model_asset(spec["onnx_path"], "onnx_path", MODEL_ASSET_ROOT)
    manifest = json.loads((MODEL_ASSET_ROOT / "models/manifest.json").read_bytes())
    relative = onnx.relative_to(MODEL_ASSET_ROOT / "models").as_posix()
    row, = [item for item in manifest["files"] if item["path"] == relative]
    if onnx.stat().st_size != row["bytes"] or hashlib.sha256(onnx.read_bytes()).hexdigest() != row["sha256"]:
        raise ValueError("ONNX 与下载清单不匹配")
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(onnx), sess_options=options, providers=["CPUExecutionProvider"])
    threshold = float(spec["threshold"])
    inputs = [(seed, _preprocess(image, spec["input_kind"], tuple(spec["input_shape"])))
              for seed, image in samples()]
    refs = [session.run(None, {session.get_inputs()[0].name: x})[0] for _, x in inputs]
    runs = [[] for _ in inputs]
    runner = _CandidateRunner(om)
    try:
        order = np.arange(len(inputs))
        rng = np.random.default_rng(310)
        for _ in range(repeats):
            for index in order:
                output, = runner.run([inputs[index][1]])
                runs[index].append(output.copy())
            rng.shuffle(order)
    finally:
        runner.close()
    results = [dict(seed=seed, group="noise" if seed < 10 else "structured",
                    input_sha256=hashlib.sha256(x.tobytes()).hexdigest(),
                    **evaluate(ref, outputs, threshold))
               for (seed, x), ref, outputs in zip(inputs, refs, runs)]
    return dict(om=om.name, repeats=repeats, om_sha256=hashlib.sha256(om.read_bytes()).hexdigest(),
                onnx_sha256=row["sha256"], threshold=threshold, results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=4, help="首轮顺序推理，后续每轮打乱输入顺序")
    parser.add_argument("--candidate", type=Path, help="对照尚未启用的板端转换结果")
    args = parser.parse_args()
    if args.repeats < 2:
        parser.error("至少执行两轮才能检查重复性")
    report = compare(args.repeats, args.candidate)
    print(json.dumps(report, indent=2, allow_nan=False))
    raise SystemExit(0 if all(r["same_decision"] and not r["changed"] for r in report["results"]) else 1)
