"""Check the imports and device operation needed by a Chapter 3 exercise."""

import argparse
import importlib
import os
import platform
import sysconfig

MODULES = {
    "npu": ("torch", "torch_npu"),
    "operators": ("torch", "torch_npu", "pytest"),
    "vision": ("torch", "torch_npu", "torchvision", "tqdm", "matplotlib"),
    "housing": ("torch", "torch_npu", "sklearn", "matplotlib", "tqdm"),
    "all": ("torch", "torch_npu", "torchvision", "pytest", "tqdm", "matplotlib", "sklearn"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=MODULES, default="all")
    parser.add_argument("--device-id", type=int, default=0)
    args = parser.parse_args()
    if args.device_id < 0:
        parser.error("--device-id must be non-negative")
    names = MODULES[args.profile]
    if "torch_npu" in names and (
        os.environ.get("CONDA_DEFAULT_ENV") != "ascend"
        or os.environ.get("PYTHONNOUSERSITE") != "1"
        or platform.python_version() != "3.9.25"
        or sysconfig.get_config_var("SOABI") != "cpython-39-aarch64-linux-gnu"
    ):
        parser.error("NPU profiles require the board's isolated ascend / Python 3.9.25 aarch64 environment")

    modules = {}
    for name in names:
        try:
            modules[name] = importlib.import_module(name)
            print(f"{name}: {getattr(modules[name], '__version__', '')} {modules[name].__file__}")
        except Exception as exc:
            print(f"{name}: {type(exc).__name__}: {exc}")

    if "torch_npu" in modules and "torch" in modules:
        torch = modules["torch"]
        device = f"npu:{args.device_id}"
        try:
            if not torch.npu.is_available() or args.device_id >= torch.npu.device_count():
                raise RuntimeError(f"{device} is not visible to torch_npu")
            expected = torch.tensor([2, 6], dtype=torch.float16)
            x = torch.tensor([1, 3], dtype=torch.float16, device=device)
            result = x + x
            if result.device.type != "npu" or not torch.equal(result.cpu(), expected):
                raise ValueError("NPU FP16 add output differs from the CPU reference")
            print(f"{device} FP16 add: PASS")
        except Exception as exc:
            print(f"{device} FP16 add: {type(exc).__name__}: {exc}")
            return 1

    return 0 if len(modules) == len(names) else 1


if __name__ == "__main__":
    raise SystemExit(main())
