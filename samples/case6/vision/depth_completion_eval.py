"""Evaluate depth-completion models on the existing case6 RGB-D batches."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def metrics(prediction, truth, mask):
    if not mask.any():
        return None
    estimate, target = prediction[mask], truth[mask]
    error = np.abs(estimate - target)
    ratio = np.maximum(estimate / np.maximum(target, 1e-6), target / np.maximum(estimate, 1e-6))
    return {"pixels": int(mask.sum()), "mae_m": float(error.mean()),
            "rmse_m": float(np.sqrt(np.mean(error ** 2))), "rel": float(np.mean(error / target)),
            **{f"delta_{str(value).replace('.', '_')}": float(np.mean(ratio < value))
               for value in (1.05, 1.1, 1.25)}}


def evaluate(model, path, model_hash, backend, depth_contract):
    with np.load(path) as data:
        names, rgb, depth, truth, low, high = [data[key] for key in
            ("names", "rgb", "depth", "depth_gt", "depth_min", "depth_max")]
        valid, transparent = data["zero_mask"], data["depth_gt_mask"]
    samples = []
    for index, name in enumerate(names):
        depth_input = depth[index:index + 1, None]
        if depth_contract == "metric":
            depth_input = depth_input * (high[index] - low[index]) + low[index]
        inputs = {"rgb": rgb[index:index + 1].astype(np.float32) / 255,
                  "depth": depth_input.astype(np.float32)}
        start = time.perf_counter()
        output = model.infer(inputs)[0][0]
        elapsed = (time.perf_counter() - start) * 1000
        if output.shape != truth[index].shape or not np.isfinite(output).all():
            raise RuntimeError(f"Invalid prediction on {name}")
        restored = output if depth_contract == "metric" else output * (high[index] - low[index]) + low[index]
        samples.append({"name": str(name), "all_valid": metrics(restored, truth[index], valid[index]),
                        "transparent_valid": metrics(restored, truth[index], valid[index] & transparent[index]),
                        "inference_ms": elapsed})
    return {"batch": path.stem, "data_sha256": sha256(path), "model_sha256": model_hash,
            "backend": backend, "depth_contract": depth_contract, "samples": samples}


def summarize(reports, args, model_hash):
    samples = [sample for report in reports for sample in report["samples"]]
    times = np.array([sample["inference_ms"] for sample in samples])
    result = {"backend": args.backend, "model_sha256": model_hash, "dataset": args.dataset,
              "depth_contract": args.depth_contract,
              "input_inpainting": not args.no_inpainting, "depth_range_m": args.depth_range,
              "completed_samples": len(samples), "expected_samples": args.expected_samples,
              "completed_batches": len(reports),
              "inference_ms": {"count": len(times), "mean_ms": float(times.mean()),
                               "p50_ms": float(np.percentile(times, 50)),
                               "p95_ms": float(np.percentile(times, 95)), "max_ms": float(times.max())},
              "batches": [{"batch": r["batch"], "sha256": r["data_sha256"]} for r in reports]}
    for key in ("all_valid", "transparent_valid"):
        values = [sample[key] for sample in samples if sample[key] is not None]
        result[key] = {"samples": len(values), "valid_pixels": sum(v["pixels"] for v in values)}
        if values:
            result[key].update({metric: float(np.mean([v[metric] for v in values]))
                                for metric in values[0] if metric != "pixels"})
    return result


def write_json(path, data):
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", choices=["npu", "cuda"], required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--expected-samples", type=int, required=True)
    parser.add_argument("--depth-contract", choices=["normalized", "metric"], required=True)
    parser.add_argument("--no-inpainting", action="store_true", help="Record a source batch prepared without inpainting")
    parser.add_argument("--depth-range", nargs=2, type=float, default=[0.3, 1.0])
    parser.add_argument("--report-dir", type=Path, required=True)
    parser.add_argument("--max-batches", type=int)
    args = parser.parse_args()
    if args.backend == "npu":
        from esanet_npu_bench import AclModel
        model = AclModel(args.model)
    else:
        from ace2_reference import CudaModel
        model = CudaModel(args.model)
    args.report_dir.mkdir(parents=True, exist_ok=True)
    model_hash = sha256(args.model)
    paths = sorted(args.data.glob("*.npz")) if args.data.is_dir() else [args.data]
    paths = paths[:args.max_batches]
    reports = []
    try:
        for path in paths:
            target = args.report_dir / f"{path.stem}.json"
            if target.exists():
                report = json.loads(target.read_text())
                if (report["data_sha256"] != sha256(path) or report["model_sha256"] != model_hash
                        or report["backend"] != args.backend or report["depth_contract"] != args.depth_contract):
                    raise RuntimeError(f"Stale report {target}")
            else:
                report = evaluate(model, path, model_hash, args.backend, args.depth_contract)
                write_json(target, report)
            reports.append(report)
            summary = summarize(reports, args, model_hash)
            write_json(args.report_dir / "summary.json", summary)
            print(f"COMPLETE {summary['completed_samples']}/{args.expected_samples} {path.stem}", flush=True)
        if not reports:
            raise RuntimeError("No evaluation batches found")
        if args.max_batches is None and summary["completed_samples"] != args.expected_samples:
            raise RuntimeError(f"Expected {args.expected_samples}, got {summary['completed_samples']}")
    finally:
        if args.backend == "npu":
            model.release()


if __name__ == "__main__":
    main()
