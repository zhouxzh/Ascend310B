#!/usr/bin/env python3
"""
Case 6: Model preparation — ResNet18 scene classifier → ONNX → Ascend OM.

Exports a ResNet18 with 5-class driving-scene head to ONNX, then
optionally converts to OM via ATC.

Usage:
    python3 prepare_models.py              # Full pipeline: ONNX + ATC
    python3 prepare_models.py --onnx-only  # ONNX only (no CANN needed)
    python3 prepare_models.py --force      # Rebuild ONNX/OM, keeping PTH
"""

import argparse
import os
import re
import subprocess
import sys

import tempfile
from pathlib import Path

from config import (
    IMAGE_SIZE,
    NUM_SCENES,
    ONNX_MODEL_PATH,
    OM_MODEL_PATH,
    MODEL_DIR,
    PTH_MODEL_PATH,
)


def get_soc_version():
    """Resolve an explicit SoC name reported by npu-smi."""
    try:
        out = subprocess.check_output(
            ["npu-smi", "info"], stderr=subprocess.STDOUT, timeout=10
        )
    except (OSError, subprocess.SubprocessError):
        return None
    chips = set(re.findall(r"\b(?:Ascend)?(310B[14]|910)\b", out.decode(errors="replace")))
    if len(chips) == 1:
        return f"Ascend{chips.pop()}"
    return None


def save_pretrained_resnet18(pth_path):
    """Save a torchvision ResNet18 with 5-class head (ImageNet backbone).

    This provides a baseline model for CPU fallback when no trained
    weights are available. The head is randomly initialized — real
    training on a driving-scene dataset is needed for accurate results.
    """
    import torch
    import torchvision.models as models
    print("[PTH] Creating baseline ResNet18 (5-class head) ...")
    model = models.resnet18(weights=models.ResNet18_Weights.IMAGENET1K_V1)
    in_features = model.fc.in_features
    model.fc = torch.nn.Linear(in_features, NUM_SCENES)
    model.eval()

    os.makedirs(os.path.dirname(pth_path), exist_ok=True)
    torch.save(model.state_dict(), pth_path)
    print(f"[PTH] Saved {pth_path}")


def export_onnx(onnx_path, opset=11):
    """Export ResNet18 (5-class head) to ONNX."""
    import torch
    import torchvision.models as models
    print("[ONNX] Building ResNet18 (5-class scene classifier) ...")

    model = models.resnet18(weights=None)
    in_features = model.fc.in_features
    model.fc = torch.nn.Linear(in_features, NUM_SCENES)

    # Load trained weights if available
    if os.path.exists(PTH_MODEL_PATH):
        state = torch.load(PTH_MODEL_PATH, map_location="cpu",
                           weights_only=True)
        model.load_state_dict(state)
        print(f"[ONNX] Loaded weights from {PTH_MODEL_PATH}")
    else:
        save_pretrained_resnet18(PTH_MODEL_PATH)
        state = torch.load(PTH_MODEL_PATH, map_location="cpu",
                           weights_only=True)
        model.load_state_dict(state)
        print("[ONNX] Using baseline ImageNet+random-head weights "
              "(needs training for real accuracy)")

    model.eval()
    dummy = torch.randn(1, 3, IMAGE_SIZE, IMAGE_SIZE)

    print(f"[ONNX] Exporting to {onnx_path} ...")
    torch.onnx.export(
        model,
        dummy,
        onnx_path,
        input_names=["input"],
        output_names=["output"],
        opset_version=opset,
        dynamic_axes={},
    )

    import onnx
    onnx_model = onnx.load(onnx_path)
    onnx.checker.check_model(onnx_model)
    print(f"[ONNX] OK  — {onnx_path}")
    print(f"[ONNX]       input : {onnx_model.graph.input[0].name}  "
          f"{[d.dim_value for d in onnx_model.graph.input[0].type.tensor_type.shape.dim]}")  # noqa: E501
    print(f"[ONNX]       output: {onnx_model.graph.output[0].name} "
          f"{[d.dim_value for d in onnx_model.graph.output[0].type.tensor_type.shape.dim]}")  # noqa: E501


def convert_om(onnx_path, om_path, soc):
    """ATC: convert ONNX to Ascend offline model."""
    print(f"[ATC] Converting {onnx_path} → {om_path}")
    print(f"[ATC] SOC version: {soc}")

    cmd = [
        "atc",
        f"--model={onnx_path}",
        "--framework=5",
        f"--soc_version={soc}",
        "--input_format=NCHW",
        "--input_shape=input:1,3,224,224",
    ]

    # ATC's default parallel compiler workers can exhaust memory on an 8T
    # board and trigger the OOM killer. Keep this conversion deterministic and
    # bounded unless the operator explicitly raises the limit.
    env = os.environ.copy()
    env.setdefault("TE_PARALLEL_COMPILER", "1")
    target = Path(om_path)
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        staged = Path(work) / target.name
        cmd.append(f"--output={staged.with_suffix('')}")
        print(f"[ATC] Running: {' '.join(cmd)}")
        subprocess.run(cmd, check=True, env=env)
        if not staged.is_file() or staged.stat().st_size == 0:
            raise RuntimeError("ATC 未生成有效的 OM 文件，保留原文件")
        staged.replace(target)
    print(f"[ATC] OK  — {om_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Case 6: ResNet18 scene classifier — ONNX + OM prep"
    )
    parser.add_argument("--onnx-only", action="store_true",
                        help="Export ONNX only, skip ATC conversion")
    parser.add_argument("--force", action="store_true",
                        help="Rebuild ONNX/OM without replacing PTH")
    parser.add_argument("--soc-version",
                        choices=("Ascend310B4", "Ascend310B1", "Ascend910"),
                        help="Explicit ATC target for the confirmed board")
    args = parser.parse_args()

    if args.force and not os.path.isfile(PTH_MODEL_PATH):
        parser.error(f"--force 需要已有权重 {PTH_MODEL_PATH}，拒绝用随机权重覆盖模型")
    if not args.onnx_only:
        detected = get_soc_version()
        if not detected or (args.soc_version and args.soc_version != detected):
            parser.error(f"请核对本板芯片 {detected} 和 --soc-version {args.soc_version}")
        args.soc_version = detected
    for path in (PTH_MODEL_PATH, ONNX_MODEL_PATH):
        os.makedirs(os.path.dirname(path), exist_ok=True)
    soc = args.soc_version
    tier = {"Ascend310B4": "8T", "Ascend310B1": "20T"}.get(soc, soc)
    om_path = os.path.join(MODEL_DIR, "om", tier, "resnet18_scene.om") if tier else OM_MODEL_PATH

    print("=" * 50)
    print("Case 6 — Model Preparation")
    print("=" * 50)
    print(f"  PTH  : {'✓' if os.path.exists(PTH_MODEL_PATH) else '✗'} "
          f"{PTH_MODEL_PATH}")
    print(f"  ONNX : {'✓' if os.path.exists(ONNX_MODEL_PATH) else '✗'} "
          f"{ONNX_MODEL_PATH}")
    print(f"  OM   : {'✓' if os.path.exists(om_path) else '✗'} "
          f"{om_path}")
    print("-" * 50)

    # --- .pth baseline ---
    if not os.path.exists(PTH_MODEL_PATH) and not os.path.exists(ONNX_MODEL_PATH):
        save_pretrained_resnet18(PTH_MODEL_PATH)

    # --- ONNX export ---
    if os.path.exists(ONNX_MODEL_PATH) and not args.force:
        print("[SKIP] ONNX already exists (use --force to overwrite)")
    else:
        try:
            export_onnx(ONNX_MODEL_PATH)
        except ImportError as e:
            print(f"[ERROR] Missing dependency: {e}")
            print("  Install: pip install onnx")
            sys.exit(1)

    # --- ATC conversion ---
    if args.onnx_only:
        print("[SKIP] ATC conversion (--onnx-only)")
        print("\nDone. To convert on the Ascend device, run:")
        print("  python3 prepare_models.py")
        return

    if os.path.exists(om_path) and not args.force:
        print("[SKIP] OM already exists (use --force to overwrite)")
    else:
        if soc is None:
            parser.exit(1, "Unable to identify the SoC. Confirm the board and pass --soc-version.\n")
        try:
            os.makedirs(os.path.dirname(om_path), exist_ok=True)
            convert_om(ONNX_MODEL_PATH, om_path, soc)
        except FileNotFoundError:
            parser.exit(1, "ATC was not found. Load CANN or use --onnx-only.\n")
        except (RuntimeError, subprocess.CalledProcessError) as exc:
            parser.exit(1, f"ATC conversion failed: {exc}\n")

    print("\nDone.")


if __name__ == "__main__":
    main()
