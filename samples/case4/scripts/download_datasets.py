"""下载并校验案例 4 的合成 ROI 或掌纹测试分片。"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import time
from urllib.request import Request, urlopen
import zipfile

REPO = "zhouxzh/Ascend310B-Datasets"
REVISION = "00d1b11533bba4dcdac7439f9191fc5cae1b9128"
FILES = {
    "palm-test": ("palm-test.json", "9222e0e4f5195fb3ff42d9394e3caaac45b29308f365945092022d201f171713"),
    "palm-demo": ("palm-demo.zip", "7c1b551bda9eefd9ce2b98e7343955e98383a218884921d092f0e12fbf59f3f7"),
}


def fetch(url, *, size=None):
    headers = {"Accept-Encoding": "identity", "User-Agent": "Ascend310B-Datasets/1.0"}
    for attempt in range(4):
        try:
            with urlopen(Request(url, headers=headers), timeout=60) as r:
                if size is None:
                    return r.read(6_000_000)
                data = r.read(size + 1)
                if len(data) != size:
                    raise OSError("文件长度不匹配")
                return data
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


def unpack(root, data, check):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if not (root / name).resolve().is_relative_to(root.resolve()):
                raise ValueError(f"压缩包路径越界 {name}")
            raw = z.read(name)
            destination = root / ("classroom-data.md" if name == "README.md" else name)
            checked(destination, hashlib.sha256(raw).hexdigest(), check, lambda: raw)


def palm_test(root, data, check, endpoint):
    index = json.loads(data)
    base = f"{endpoint.rstrip('/')}/datasets/{index['repo']}/resolve/{index['revision']}/"
    for item in index["files"]:
        name = item["path"]
        target = root / name if name.startswith("palm-reject-roi/") else root / "source" / name
        checked(target, item["sha256"], check, lambda: fetch(base + name, size=item["size"]))



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subset", choices=FILES, default="palm-demo")
    parser.add_argument("--endpoint", default=os.getenv("HF_ENDPOINT", "https://hf-mirror.com"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / "data"
    if root.resolve() != root:
        parser.error("数据目录不能重定向到其他位置")
    name, digest = FILES[args.subset]
    url = f"{args.endpoint.rstrip('/')}/datasets/{REPO}/resolve/{REVISION}/case4/{name}"
    data = checked(root / name, digest, args.check, lambda: fetch(url))
    if args.subset == "palm-test":
        palm_test(root, data, args.check, args.endpoint)
    else:
        unpack(root, data, args.check)
    print(f"{args.subset} 已校验")


if __name__ == "__main__":
    main()
