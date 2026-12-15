"""从固定 COCO 2017 val 版本按哈希抽取 500 张，含空标注图片。"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import time
from urllib.request import Request, urlopen

REVISION = "9e50abcdc1361852f34841af4939cbcd2d37c92f"
ANNOTATIONS = "e8c7f7908f1d7278341fae127d0da654f102f11bd7b21d8aeefa635b8c810b6f"
INDEX = "837662970e3f7f7229a077a57f4c39180386c51e4ac706658914fbf14f03b4a3"


def checked(path, sha):
    data = path.read_bytes()
    if sha == INDEX:
        data = data.replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError(f"SHA-256 不符 {path}")
    return json.loads(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("datasets/coco500"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rows = checked(Path(__file__).with_name("coco500.json"), INDEX)
    rows["annotations/instances_val2017.json"] = [19987840, ANNOTATIONS]
    base = os.getenv("HF_ENDPOINT", "https://hf-mirror.com").rstrip("/")
    def get(name):
        f = args.output / name
        size, expected = rows[name]
        if f.is_symlink():
            raise ValueError(name)
        if f.exists() or args.check:
            data = f.read_bytes()
        else:
            for i in range(6):
                try:
                    req = Request(f"{base}/datasets/merve/coco/resolve/{REVISION}/{name}",
                                  headers={"User-Agent": "Ascend310B-Datasets/1.0"})
                    with urlopen(req, timeout=45) as stream:
                        data = stream.read(size + 1)
                    if len(data) != size:
                        raise OSError("响应长度不符")
                    break
                except OSError:
                    if i == 5:
                        print("重试仍失败", name, flush=True)
                        return False
                    time.sleep(2 ** i)
        if len(data) != size or hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(name)
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            with f.open("xb") as out:
                out.write(data)
        return True

    with ThreadPoolExecutor(4) as pool:
        if sum(pool.map(get, rows)) != 501:
            raise RuntimeError("文件不齐，请重新执行以补下载")
    labels = checked(args.output / "annotations/instances_val2017.json", ANNOTATIONS)
    names = sorted((i["file_name"] for i in labels["images"]),
                   key=lambda n: hashlib.sha256(("case2-coco500-v1/" + n).encode()).digest())
    if set("val2017/" + n for n in names[:500]) != set(rows) - {"annotations/instances_val2017.json"}:
        raise ValueError("抽样列表不匹配")
    print("COCO val2017 的 500 张图片和标注已校验")


if __name__ == "__main__":
    main()
