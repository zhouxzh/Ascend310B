"""Evaluate an ESANet OM on the official NYUv2 test split on Ascend 310B.

Reads the 654 test frames prepared by ``scripts/prepare_nyuv2_test.py``.
Uses the same test preprocessing as upstream ESANet (RGB linear resize,
refined-depth resize nearest, ImageNet/ImageNet-style RGB normalization,
depth mean 2841.94941272766 and std 1417.2594281672277), then follows the
official eval.py mIoU protocol: bilinear logits -> original 640x480 label
shape, argmax, ignore label 0, subtract 1 from labels, average IoU over
classes that have ground-truth pixels.

This is an offline PYACL experiment, not a ROS/camera runtime.
"""

import argparse
import hashlib
import json
import time
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn.functional as functional

from esanet_npu_bench import AclModel, percentiles


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def preprocess(rgb_path, depth_path, height, width):
    bgr = cv2.imread(str(rgb_path), cv2.IMREAD_COLOR)
    if bgr is None:
        raise RuntimeError(f"cannot read RGB: {rgb_path}")
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    depth = cv2.imread(str(depth_path), cv2.IMREAD_UNCHANGED)
    if depth is None:
        raise RuntimeError(f"cannot read depth: {depth_path}")
    rgb = cv2.resize(rgb, (width, height), interpolation=cv2.INTER_LINEAR)
    depth = cv2.resize(depth, (width, height), interpolation=cv2.INTER_NEAREST)
    rgb = rgb.astype(np.float32) / 255.0
    rgb -= np.array([0.485, 0.456, 0.406], dtype=np.float32)
    rgb /= np.array([0.229, 0.224, 0.225], dtype=np.float32)
    rgb = np.ascontiguousarray(np.transpose(rgb, (2, 0, 1))[None, ...], dtype=np.float32)
    depth = (depth.astype(np.float32) - 2841.94941272766) / 1417.2594281672277
    depth = np.ascontiguousarray(depth[None, None, ...], dtype=np.float32)
    return rgb, depth


def main():
    case_dir = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("--om", default=str(case_dir / "models/om/8T/esanet_nyuv2_320x160.om"))
    parser.add_argument("--data-dir", default=str(case_dir / "data/nyuv2/test_esanet"))
    parser.add_argument("--report", default=None)
    parser.add_argument("--limit", type=int, default=0, help="0 means all 654 test frames")
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument("--device-id", type=int, default=0)
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    rgb_dir = data_dir / "rgb"
    depth_dir = data_dir / "depth"
    label_dir = data_dir / "labels_40"
    names = sorted(path.name for path in rgb_dir.glob("*.png"))
    if args.limit > 0:
        names = names[: args.limit]
    if not names:
        raise RuntimeError(f"no test images under {rgb_dir}")
    started_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    model_started = time.perf_counter()
    model = AclModel(args.om, args.device_id)
    load_seconds = time.perf_counter() - model_started
    try:
        description = model.description()
        rgb_info = next(item for item in description["inputs"] if item["name"].lower() == "rgb")
        depth_info = next(item for item in description["inputs"] if item["name"].lower() == "depth")
        if len(rgb_info["shape"]) != 4 or len(depth_info["shape"]) != 4:
            raise RuntimeError(f"unexpected OM inputs: {description}")
        height, width = int(rgb_info["shape"][2]), int(rgb_info["shape"][3])
        if height <= 0 or width <= 0:
            raise RuntimeError(f"dynamic or invalid input shape: {description}")
        first_rgb, first_depth = preprocess(rgb_dir / names[0], depth_dir / names[0], height, width)
        for _ in range(args.warmup):
            model.infer({"rgb": first_rgb, "depth": first_depth})
        confusion = np.zeros((40, 40), dtype=np.int64)
        timings = {"total_ms": [], "load_ms": [], "preprocess_ms": [], "infer_ms": [], "post_ms": []}
        for index, name in enumerate(names):
            total_start = time.perf_counter()
            load_start = time.perf_counter()
            bgr = cv2.imread(str(rgb_dir / name), cv2.IMREAD_COLOR)
            depth = cv2.imread(str(depth_dir / name), cv2.IMREAD_UNCHANGED)
            label = cv2.imread(str(label_dir / name), cv2.IMREAD_UNCHANGED)
            if bgr is None or depth is None or label is None:
                raise RuntimeError(f"incomplete test sample {name}")
            load_ms = (time.perf_counter() - load_start) * 1000.0
            preprocess_start = time.perf_counter()
            image_rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            image_rgb = cv2.resize(image_rgb, (width, height), interpolation=cv2.INTER_LINEAR)
            depth = cv2.resize(depth, (width, height), interpolation=cv2.INTER_NEAREST)
            image_rgb = image_rgb.astype(np.float32) / 255.0
            image_rgb -= np.array([0.485, 0.456, 0.406], dtype=np.float32)
            image_rgb /= np.array([0.229, 0.224, 0.225], dtype=np.float32)
            image_rgb = np.ascontiguousarray(np.transpose(image_rgb, (2, 0, 1))[None, ...], dtype=np.float32)
            depth = (depth.astype(np.float32) - 2841.94941272766) / 1417.2594281672277
            depth = np.ascontiguousarray(depth[None, None, ...], dtype=np.float32)
            preprocess_ms = (time.perf_counter() - preprocess_start) * 1000.0
            infer_start = time.perf_counter()
            output = model.infer({"rgb": image_rgb, "depth": depth})[0]
            infer_ms = (time.perf_counter() - infer_start) * 1000.0
            post_start = time.perf_counter()
            logits = torch.from_numpy(output)
            logits = functional.interpolate(logits, size=(label.shape[0], label.shape[1]), mode="bilinear", align_corners=False)
            prediction = logits.argmax(dim=1)[0].numpy()
            valid = label > 0
            predicted = prediction[valid].astype(np.int64)
            target = (label[valid].astype(np.int64) - 1)
            confusion += np.bincount(target * 40 + predicted, minlength=1600).reshape(40, 40)
            post_ms = (time.perf_counter() - post_start) * 1000.0
            total_ms = (time.perf_counter() - total_start) * 1000.0
            timings["load_ms"].append(load_ms)
            timings["preprocess_ms"].append(preprocess_ms)
            timings["infer_ms"].append(infer_ms)
            timings["post_ms"].append(post_ms)
            timings["total_ms"].append(total_ms)
            if (index + 1) % 50 == 0 or index + 1 == len(names):
                print(f"evaluated {index + 1}/{len(names)} last={name} infer_ms={infer_ms:.2f}", flush=True)
        tp = np.diag(confusion).astype(np.float64)
        sum_pred = confusion.sum(axis=0).astype(np.float64)
        sum_gt = confusion.sum(axis=1).astype(np.float64)
        present = sum_gt != 0
        iou = np.divide(tp[present], (sum_pred[present] + sum_gt[present] - tp[present]), out=np.zeros(int(present.sum()), dtype=np.float64))
        miou = float(np.mean(iou)) if iou.size else 0.0
        pixel_accuracy = float(tp.sum() / max(confusion.sum(), 1))
        report = {
            "schema": 1,
            "model": "ESANet-R34-NBt1D (NYUv2, 40 classes)",
            "started_at": started_at,
            "device_id": args.device_id,
            "om_path": str(args.om),
            "om_sha256": sha256(args.om),
            "data_dir": str(data_dir),
            "data_manifest": str(data_dir / "manifest.json"),
            "num_samples": len(names),
            "split": "NYUv2 official test split (654 frames)" if args.limit <= 0 else f"first {args.limit} frames of official NYUv2 test split",
            "input_shape": {"rgb": rgb_info["shape"], "depth": depth_info["shape"]},
            "output_shape": description["outputs"][0]["shape"],
            "preprocessing": "upstream ESANet test preprocessing; refined depth; bilinear resize RGB; nearest depth; ImageNet RGB mean/std; depth mean 2841.94941272766 std 1417.2594281672277",
            "metric_protocol": "official eval.py: bilinear interpolate output to 640x480 original label, argmax, ignore label 0, labels-1, average IoU over classes with ground truth",
            "mIoU": round(miou * 100.0, 4),
            "pixel_accuracy": round(pixel_accuracy * 100.0, 4),
            "classes_with_gt": int(present.sum()),
            "per_class_iou": [None if not present[i] else round(float(tp[i] / (sum_pred[i] + sum_gt[i] - tp[i])) * 100.0, 4) for i in range(40)],
            "confusion_matrix": confusion.astype(int).tolist(),
            "model_load_seconds": round(load_seconds, 3),
            "warmup": args.warmup,
            "timings_ms": {key: percentiles(values) for key, values in timings.items()},
            "timings_note": "per-image end-to-end includes PNG decode, preprocessing, H2D+execute+D2H, bilinear upsample and confusion accumulation; not a camera pipeline latency",
        }
        report_path = args.report or str(case_dir / f"docs/evidence/8T/npu/esanet/esanet_nyuv2_eval_{height}x{width}.json")
        Path(report_path).parent.mkdir(parents=True, exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
        print(json.dumps({"ok": True, "report": report_path, "num_samples": len(names), "mIoU": report["mIoU"], "pixel_accuracy": report["pixel_accuracy"], "infer_ms": report["timings_ms"]["infer_ms"], "total_ms": report["timings_ms"]["total_ms"]}, ensure_ascii=False))
    finally:
        model.release()


if __name__ == "__main__":
    main()
