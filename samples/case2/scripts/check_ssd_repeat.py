"""对每张图片重复运行同一 OM，分别统计输出变化和非有限值。"""
import argparse
import hashlib
from pathlib import Path
import sys

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ssdlite.backend_base import preprocess_frame
from ssdlite.npu_backend import NpuBackend


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--om", type=Path, required=True)
    parser.add_argument("--data", type=Path, default=Path("datasets"))
    parser.add_argument("--shuffle", action="store_true", help="按不同顺序复用 32 张图，比较 512 次")
    args = parser.parse_args()
    files = sorted((args.data / "val2017").glob("*.jpg"))
    if len(files) != 32:
        raise ValueError("请先下载并校验 32 张图片")
    cv2.setNumThreads(1)
    model = NpuBackend(args.om, 0)
    changed = nonfinite = baseline_bad = 0
    try:
        if args.shuffle:
            xs = [np.ascontiguousarray(preprocess_frame(cv2.imread(str(p)), model.input_hw)) for p in files]
            def signature(outputs):
                if not all(np.isfinite(t).all() for t in outputs):
                    raise ValueError("出现非有限值")
                return tuple(hashlib.sha256(t.tobytes()).digest() for t in outputs)
            refs = [signature(model._run_model(x)) for x in xs]
            for repeat in range(16):
                for j in range(32):
                    index = (j * 13 + repeat) % 32
                    changed += int(signature(model._run_model(xs[index])) != refs[index])
            print(f"{args.om.name} 交错输入后输出变化 {changed}/512")
            return int(bool(changed))
        for path in files:
            frame = cv2.imread(str(path))
            x = np.ascontiguousarray(preprocess_frame(frame, model.input_hw))
            ref = model._run_model(x)
            baseline_bad += int(any(not np.isfinite(t).all() for t in ref))
            for _ in range(3):
                out = model._run_model(x)
                if any(not np.array_equal(a, b, equal_nan=True) for a, b in zip(ref, out)):
                    changed += 1
                if any(not np.isfinite(t).all() for t in out):
                    nonfinite += 1
    finally:
        model.release()
    print(f"{args.om.name} 首次输出非有限 {baseline_bad}/32，重复输出变化 {changed}/96，重复输出非有限 {nonfinite}/96")
    return int(bool(nonfinite or baseline_bad or changed))


if __name__ == "__main__":
    sys.exit(main())
