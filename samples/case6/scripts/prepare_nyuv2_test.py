"""Prepare the official NYUv2 test split for ESANet on the local controller.

The official NYUv2 labeled .mat stores images as (N, 3, 640, 480) and
depth/label maps as (N, 640, 480). ESANet's prepare_dataset.py dimshuffle
('bc10' -> 'b01c' for RGB, 'b10' -> 'b01' for depth/label) produces H=480,
W=640 for all three. This helper writes only the 654 test frames needed for
evaluation: RGB, refined depth (uint16 mm), and the 40-class label map
(0=void, matching upstream ESANet). It also writes a manifest.

Usage (from the case6 directory, with the export venv active):
  python scripts/prepare_nyuv2_test.py
"""

import argparse
import hashlib
import json
import time
from pathlib import Path

import cv2
import h5py
import numpy as np
from scipy.io import loadmat


CASE_DIR = Path(__file__).resolve().parents[1]


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mat", default=str(CASE_DIR / "data/nyuv2/nyu_depth_v2_labeled.mat"))
    parser.add_argument("--splits", default=str(CASE_DIR / "data/nyuv2/esanet_meta/splits.mat"))
    parser.add_argument("--class-map", default=str(CASE_DIR / "data/nyuv2/esanet_meta/classMapping40.mat"))
    parser.add_argument("--out", default=str(CASE_DIR / "data/nyuv2/test_esanet"))
    args = parser.parse_args()
    started = time.time()
    out = Path(args.out)
    rgb_dir = out / "rgb"
    depth_dir = out / "depth"
    label_dir = out / "labels_40"
    for directory in (rgb_dir, depth_dir, label_dir):
        directory.mkdir(parents=True, exist_ok=True)
    test_idxs = loadmat(args.splits)["testNdxs"][:, 0].astype(int)
    mapping = np.concatenate([[0], loadmat(args.class_map)["mapClass"][0]])
    count = 0
    with h5py.File(args.mat, "r") as handle:
        for one_based in test_idxs:
            index = int(one_based) - 1
            # Upstream dimshuffle is equivalent to these per-image transposes:
            # (3, 640, 480) -> (480, 640, 3); (640, 480) -> (480, 640).
            rgb = np.transpose(np.asarray(handle["images"][index]), (2, 1, 0))
            depth = (np.transpose(np.asarray(handle["depths"][index]), (1, 0)) * 1e3).astype("uint16")
            label = mapping[np.transpose(np.asarray(handle["labels"][index]), (1, 0))].astype("uint8")
            if rgb.shape != (480, 640, 3) or depth.shape != (480, 640) or label.shape != (480, 640):
                raise RuntimeError(f"unexpected NYUv2 orientation for {name}: {rgb.shape} {depth.shape} {label.shape}")
            name = f"{int(one_based):04d}.png"
            if not cv2.imwrite(str(rgb_dir / name), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)):
                raise RuntimeError(f"failed to write {rgb_dir / name}")
            if not cv2.imwrite(str(depth_dir / name), depth):
                raise RuntimeError(f"failed to write {depth_dir / name}")
            if not cv2.imwrite(str(label_dir / name), label):
                raise RuntimeError(f"failed to write {label_dir / name}")
            count += 1
            if count % 100 == 0:
                print(f"prepared {count}/{len(test_idxs)}", flush=True)
    manifest = {
        "source_mat": args.mat,
        "source_mat_sha256": sha256(args.mat),
        "splits": args.splits,
        "class_map": args.class_map,
        "split": "test",
        "count": count,
        "rgb_dir": str(rgb_dir),
        "depth_dir": str(depth_dir),
        "labels_40_dir": str(label_dir),
        "image_shape": "H=480, W=640, C=3; depth and label H=480, W=640 (upstream ESANet dimshuffle orientation)",
        "preprocessing": {
            "rgb": "cv2.INTER_LINEAR to width,height; /255; ImageNet mean/std",
            "depth": "refined depths x1000 uint16; cv2.INTER_NEAREST; (x-2841.94941272766)/1417.2594281672277",
            "label": "mapClass 894->40; uint8; 0=void; official ESANet test split",
        },
        "elapsed_sec": round(time.time() - started, 2),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "count": count, "out": str(out), "elapsed_sec": manifest["elapsed_sec"]}))


if __name__ == "__main__":
    main()
