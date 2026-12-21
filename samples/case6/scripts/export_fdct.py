"""Export the official TransCG FDCT checkpoint with the case6 RGB-D contract."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import onnx
import torch


REVISION = "e68d2aaf727d271bf74d08e18d8224dc25d62bbd"
WEIGHT_SHA256 = "14e138c5d735c5e324d6f6997e96f933431709ddd3fc14398d1f327b4eb06353"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class DepthInput(torch.nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, rgb, depth):
        return self.model(rgb, depth[:, 0])


def restore_checkpoint_fusion(network):
    # The parameter positions and 64-channel projection tensors in the
    # published checkpoint match this reconstruction. Max pooling is inferred
    # from the paper; the checkpoint cannot identify parameter-free layers.
    # The upstream HEAD instead uses strided convolutions and shifted keys.
    for name, channels in (("skip_down1", 64), ("skip_down2", 128), ("skip_down3", 128)):
        setattr(network, name, torch.nn.Sequential(
            torch.nn.Conv2d(channels, channels, 3, padding=1, groups=channels),
            torch.nn.MaxPool2d(3, stride=2, ceil_mode=True),
            torch.nn.BatchNorm2d(channels), torch.nn.ReLU6(),
            torch.nn.Conv2d(channels, 64, 1), torch.nn.BatchNorm2d(64), torch.nn.ReLU6(),
        ))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--onnx", type=Path, required=True)
    parser.add_argument("--golden", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    revision = subprocess.check_output(["git", "-C", str(args.upstream), "rev-parse", "HEAD"], text=True).strip()
    if revision != REVISION or digest(args.checkpoint) != WEIGHT_SHA256:
        raise RuntimeError("Unexpected upstream revision or checkpoint SHA-256")
    changes = subprocess.check_output(["git", "-C", str(args.upstream), "status", "--porcelain", "--", "Model.py", "module.py"], text=True)
    if changes.strip():
        raise RuntimeError("Upstream model source has uncommitted changes")
    sys.path.insert(0, str(args.upstream.resolve()))
    from Model import FDCT

    torch.manual_seed(20261220)
    torch.set_num_threads(4)
    safe_globals = [np.core.multiarray.scalar, np.dtype, type(np.dtype(np.float64)), type(np.dtype(np.float32))]
    with torch.serialization.safe_globals(safe_globals):
        checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    network = FDCT()
    restore_checkpoint_fusion(network)
    network.load_state_dict(checkpoint["model_state_dict"], strict=True)
    model = DepthInput(network).eval()
    inputs = (torch.rand(1, 3, 240, 320), torch.rand(1, 1, 240, 320))
    with torch.no_grad():
        output = model(*inputs)
        if tuple(output.shape) != (1, 240, 320) or not torch.isfinite(output).all():
            raise RuntimeError("Invalid FDCT output")
        torch.onnx.export(model, inputs, str(args.onnx), input_names=["rgb", "depth"],
                          output_names=["completed_depth"], opset_version=11,
                          do_constant_folding=True, dynamo=False)
    onnx.checker.check_model(str(args.onnx))
    np.savez_compressed(args.golden, in_rgb=inputs[0].numpy(), in_depth=inputs[1].numpy(), out_0=output.numpy())
    report = {"source": "https://github.com/Nonmy/FDCT", "revision": revision,
              "checkpoint_source": "https://drive.google.com/file/d/1LxtspC_nTcysyMWU4RnhBsVm0r_pTgoO/view",
              "checkpoint_bytes": args.checkpoint.stat().st_size, "checkpoint_sha256": WEIGHT_SHA256,
              "onnx_bytes": args.onnx.stat().st_size, "onnx_sha256": digest(args.onnx),
              "golden_sha256": digest(args.golden), "torch": torch.__version__,
              "parameters": sum(p.numel() for p in network.parameters()), "opset": 11,
              "checkpoint_adapter": "three fusion stages restored with stride-1 depthwise convolution, max pooling, and 64-channel projection; dataset validation required",
              "inputs": {"rgb": [1, 3, 240, 320], "depth": [1, 1, 240, 320]},
              "output": [1, 240, 320]}
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
