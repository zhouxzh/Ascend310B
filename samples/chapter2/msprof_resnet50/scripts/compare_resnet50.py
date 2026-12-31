"""Compare ONNX Runtime and Ascend OM logits using the same preprocessed images."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

from run_om import OmRunner, file_sha256

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sample_resnet_quick_start/src"))
from make_bin_resnet224_float32 import preprocess

IMAGE_SUFFIXES = {".jpeg", ".jpg", ".png", ".webp", ".bmp"}


def onnx_logits(session, inputs):
    entry, = session.get_inputs()
    shape = entry.shape
    if len(shape) != 4 or list(shape[1:]) != [3, 224, 224] or entry.type != "tensor(float)":
        raise ValueError(f"Expected an FP32 NCHW ResNet50 input, got {entry.type} {shape}")
    batch = shape[0] if isinstance(shape[0], int) else 1
    predictions = []
    for start in range(0, len(inputs), batch):
        current = inputs[start:start + batch]
        padded = np.pad(current, ((0, batch - len(current)), (0, 0), (0, 0), (0, 0)))
        output, = session.run(None, {entry.name: padded})
        if output.shape != (batch, 1000):
            raise ValueError(f"Expected 1000 ONNX logits per image, got {output.shape}")
        predictions.append(output[:len(current)])
    return np.concatenate(predictions), {"name": entry.name, "shape": shape, "dtype": entry.type}


def om_logits(path, device, inputs):
    predictions = []
    with OmRunner(path, None, device) as runner:
        if runner.output_size != 1000 * np.dtype(np.float32).itemsize:
            raise ValueError(f"Expected 4000 OM output bytes, got {runner.output_size}")
        for image in inputs:
            runner.write_input(image.tobytes())
            runner.run(warmup=0, loops=1)
            predictions.append(np.frombuffer(runner.read_output(), dtype=np.float32))
    return np.stack(predictions)


def artifact(path):
    return {"path": str(path.resolve()), "bytes": path.stat().st_size, "sha256": file_sha256(path)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--onnx", required=True, type=Path)
    parser.add_argument("--om", required=True, type=Path)
    parser.add_argument("--image-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--atc-log", type=Path, help="Original conversion log, if available.")
    parser.add_argument("--samples", type=int, default=50)
    parser.add_argument("--device", type=int, default=0)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("--samples must be positive")
    images = sorted(path for path in args.image_dir.rglob("*") if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES)
    if len(images) < args.samples:
        parser.error(f"Requested {args.samples} images but found {len(images)} in {args.image_dir}")
    images = images[:args.samples]
    inputs = np.concatenate([preprocess(image) for image in images])

    import onnxruntime as ort

    session = ort.InferenceSession(str(args.onnx), providers=["CPUExecutionProvider"])
    reference, input_signature = onnx_logits(session, inputs)
    candidate = om_logits(args.om, args.device, inputs)
    if not np.isfinite(reference).all() or not np.isfinite(candidate).all():
        raise ValueError("Non-finite logits detected")
    difference = np.abs(reference.astype(np.float64) - candidate)
    disagreements = np.flatnonzero(reference.argmax(axis=1) != candidate.argmax(axis=1))
    signature = {
        "onnx_input": input_signature, "om_input_shape": [1, 3, 224, 224],
        "om_input_dtype": "float32", "logits_per_image": 1000,
        "image_list": [str(image.relative_to(args.image_dir)) for image in images],
        "input_sha256": hashlib.sha256(inputs.tobytes()).hexdigest(),
    }
    metrics = {
        "samples": len(inputs), "mean_abs_logit_delta": float(difference.mean()),
        "max_abs_logit_delta": float(difference.max()), "top1_disagreements": len(disagreements),
        "top1_disagreeing_images": [signature["image_list"][index] for index in disagreements],
    }
    conversion = {
        "onnx": artifact(args.onnx), "om": artifact(args.om),
        "atc_log": artifact(args.atc_log) if args.atc_log else None,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    # JSON object syntax is also valid YAML 1.2.
    for name, data in (("signature.json", signature), ("metrics.json", metrics), ("conversion_meta.yaml", conversion)):
        (args.output_dir / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(metrics, ensure_ascii=False))


if __name__ == "__main__":
    main()
