"""下载案例 2 的固定测试子集。只用 Python 标准库，支持离线复核。"""
import argparse
import hashlib
import io
import os
from pathlib import Path
import time
from urllib.request import Request, urlopen
import zipfile

REPO = "zhouxzh/Ascend310B-Datasets"
REVISION = "6840406c3a56a0e4a9fea06a326fbaa82c2a9cd5"
FILES = {
    2: ("coco32.zip", "e9e6d8b569fb616bf52981e47d27362aac67cf12db38501cf561fbb286e266d0"),
}


def fetch(url):
    headers = {"Accept-Encoding": "identity", "User-Agent": "Ascend310B-Datasets/1.0"}
    for attempt in range(4):
        try:
            with urlopen(Request(url, headers=headers), timeout=60) as r:
                return r.read(6_000_000)
        except OSError:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


def checked(path, digest, check, producer):
    if path.is_symlink():
        raise ValueError(f"拒绝符号链接 {path}")
    if path.exists() or check:
        data = path.read_bytes()
    else:
        data = producer()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 不匹配 {path}")
    if not check and not path.exists():
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as out:
            out.write(data)
    return data


def coco(root, data, check):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            raw = z.read(name)
            checked(root / name, hashlib.sha256(raw).hexdigest(), check, lambda: raw)
    print("COCO 32 张图、标注及署名已校验")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=int, required=True, choices=FILES)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--endpoint", default=os.getenv("HF_ENDPOINT", "https://hf-mirror.com"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    name, digest = FILES[args.case]
    url = f"{args.endpoint.rstrip('/')}/datasets/{REPO}/resolve/{REVISION}/case{args.case}/{name}"
    data = checked(args.output / name, digest, args.check, lambda: fetch(url))
    coco(args.output, data, args.check)


if __name__ == "__main__":
    main()
