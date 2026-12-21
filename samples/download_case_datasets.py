"""下载案例 1 至 9 的课堂测试数据。只用 Python 标准库，支持离线复核。"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import time
from urllib.request import Request, urlopen
import zipfile
import zlib

REPO = "zhouxzh/Ascend310B-Datasets"
REVISION = "main"
DEFAULTS = {
    1: "face-demo", 2: "coco32", 3: "ddsp-demo", 4: "palm-demo",
    5: "signal-demo", 6: "lane-demo", 7: "coco-cn500", 8: "hagrid340", 9: "chat-demo",
}
FILES = {
    "face-demo": (1, "face-demo.zip", "1006e462175ab84caf5a5a85ed019eb348200108b1c4e398c54f5cf3096b835f"),
    "ddsp-demo": (3, "ddsp-demo.zip", "956aecb5643e3fb28bce8c35cfdac8a845c77efd6aadfe497fa032c335b86c6c"),
    "palm-test": (4, "palm-test.json", "9222e0e4f5195fb3ff42d9394e3caaac45b29308f365945092022d201f171713"),
    "palm-demo": (4, "palm-demo.zip", "7c1b551bda9eefd9ce2b98e7343955e98383a218884921d092f0e12fbf59f3f7"),
    "signal-demo": (5, "signal-demo.zip", "95b741668f1205b501ac9d136d623836e7505569f740e46b56e1c2ce56e782a3"),
    "lane-demo": (6, "lane-demo.zip", "789a751dcddbf8d0e8eb683594e5fe0679cb8a90be424cb3799ea8c1d099831a"),
    "chat-demo": (9, "chat-demo.zip", "8fe86d5ce21123cbf0bffbc0c2faa40dbdffa3a3de2157fc575d4d68ff08ed26"),
    "coco32": (2, "coco32.zip", "e9e6d8b569fb616bf52981e47d27362aac67cf12db38501cf561fbb286e266d0"),
    "coco500": (2, "coco500.json", "837662970e3f7f7229a077a57f4c39180386c51e4ac706658914fbf14f03b4a3"),
    "coco-cn500": (7, "coco-cn500.json", "b102a3f7f5527b231347f3c88b4c2f13bb634e53b92b5cf5d6b2fa3d52a7d8d7"),
    "hagrid340": (8, "hagrid340.json", "72f742960552f2851fbc4b1681462f29802ef1adfaaa780e03437e7698f751d6"),
    "rps100": (8, "rps100.zip", "a6645f3f52c918fc638de2d9636f4fa262a03e84972f94ddd8fd90b78d54ee74"),
}
MANIFEST = "ff9acc4280f1e8d4a9eef178bf128300719d343dd35620dc7fb5e26e8cb6f7e2"


def fetch(url, start=None, count=0, *, size=None):
    headers = {"Accept-Encoding": "identity", "User-Agent": "Ascend310B-Datasets/1.0"}
    if start is not None:
        interval = f"{start}-{start+count-1}"
        headers["Range"] = "bytes=" + interval
    for attempt in range(4):
        try:
            with urlopen(Request(url, headers=headers), timeout=60) as r:
                if start is not None:
                    if r.status != 206 or not r.headers.get("Content-Range", "").startswith(f"bytes {interval}/"):
                        raise ValueError("原站未返回所需范围，已停止以免下载整包")
                    data = r.read(count + 1)
                    if len(data) != count:
                        raise OSError("分段长度不符")
                    return data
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


def unpack(root, data, check, *, classroom_readme=False):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if not (root / name).resolve().is_relative_to(root.resolve()):
                raise ValueError(f"压缩包路径越界 {name}")
            raw = z.read(name)
            destination = root / ("classroom-data.md" if classroom_readme and name == "README.md" else name)
            checked(destination, hashlib.sha256(raw).hexdigest(), check, lambda: raw)


def palm_test(root, data, check, endpoint):
    index = json.loads(data)
    base = f"{endpoint.rstrip('/')}/datasets/{index['repo']}/resolve/{index['revision']}/"
    for item in index["files"]:
        name = item["path"]
        target = root / name if name.startswith("palm-reject-roi/") else root / "source" / name
        checked(target, item["sha256"], check, lambda: fetch(base + name, size=item["size"]))


def gallery(root, data, check, endpoint, subset):
    index = json.loads(data)
    jobs = []
    if subset == "coco500":
        base = endpoint.rstrip("/") + "/datasets/merve/coco/resolve/9e50abcdc1361852f34841af4939cbcd2d37c92f/"
        index["annotations/instances_val2017.json"] = [
            19987840, "e8c7f7908f1d7278341fae127d0da654f102f11bd7b21d8aeefa635b8c810b6f"]
        for name, (size, digest) in index.items():
            jobs.append((root / name, base + name, size, digest))
    else:
        for row in index["records"]:
            path = root / "images" / (row["image_id"] + ".jpg")
            row["path"] = str(path.resolve())
            jobs.append((path, row["source_url"], row["size_bytes"], row["sha256"]))

    def retrieve(job):
        path, url, size, digest = job
        checked(path, digest, check, lambda: fetch(url, size=size))

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(retrieve, jobs))
    if subset == "coco500":
        labels = json.loads((root / "annotations/instances_val2017.json").read_bytes())
        names = sorted((image["file_name"] for image in labels["images"]),
                       key=lambda name: hashlib.sha256(("case2-coco500-v1/" + name).encode()).digest())
        if {"val2017/" + name for name in names[:500]} != set(index) - {"annotations/instances_val2017.json"}:
            raise ValueError("COCO500 抽样列表不匹配")
    else:
        payload = json.dumps(index, ensure_ascii=False, indent=2).encode()
        checked(root / "coco_cn_case7_manifest.json", hashlib.sha256(payload).hexdigest(),
                check, lambda: payload)


def hagrid(root, data, check):
    index = json.loads(data)
    manifest = root / "manifest.json"
    if check or manifest.exists():
        rows = json.loads(checked(manifest, MANIFEST, True, None))
        for name, row in rows.items():
            checked(root / "val" / name, row["sha256"], True, None)
    else:
        def retrieve(name):
            entry = index[name]
            row = entry["row"]
            # 只读取单个成员，避免获取各类别的完整 ZIP。
            length = entry["length"]
            cached = (root / "val" / name).exists()
            raw = fetch(entry["url"], entry["start"], 1024 if cached else length + 1024)
            size, extra = struct.unpack_from("<HH", raw, 26)
            offset = 30 + size + extra
            method = struct.unpack_from("<H", raw, 8)[0]
            if raw[:4] != b"PK\x03\x04" or method not in (0, 8) or offset > 1024:
                raise ValueError(name)
            row["key"] = Path(raw[30:30+size].decode()).stem
            chunk = raw[offset:offset+length]
            checked(root / "val" / name, row["sha256"], False,
                    lambda: zlib.decompress(chunk, -15) if method == 8 else chunk)
            return name, row

        with ThreadPoolExecutor(4) as pool:
            rows = dict(pool.map(retrieve, index))
        checked(manifest, MANIFEST, False,
                lambda: json.dumps(rows, sort_keys=True, separators=(",", ":")).encode())
    print("HaGRIDv2 340 张图和标注已校验")


def main(argv=None, *, case_dir=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    if case_dir is None:
        parser.add_argument("--case", type=int, required=True, choices=DEFAULTS)
        parser.add_argument("--output", type=Path, help="指定独立目录，默认使用本案例的 data/")
    else:
        cases = {f"case{i}": i for i in DEFAULTS}
        if case_dir.name not in cases:
            parser.error("无法确定案例编号")
        parser.set_defaults(case=cases[case_dir.name], output=None)
    parser.add_argument("--subset", choices=FILES)
    parser.add_argument("--endpoint", default=os.getenv("HF_ENDPOINT", "https://hf-mirror.com"))
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--list", action="store_true", help="列出本案例可用的课堂数据子集")
    args = parser.parse_args(argv)
    if args.list:
        for subset, (case, name, _) in FILES.items():
            if case == args.case:
                print(f"{subset}: {name}")
        return
    subset = args.subset or DEFAULTS[args.case]
    case, name, digest = FILES[subset]
    if case != args.case:
        parser.error("案例与测试子集不匹配")
    if args.output is None:
        case_dir = case_dir or Path(__file__).resolve().parent / f"case{case}"
        args.output = case_dir / "data"
        # 两组 COCO 样本都有 val2017，分开保存以免混用。
        if subset == "coco500":
            args.output = args.output / "coco500"
        if args.output.resolve() != args.output:
            parser.error("数据目录不能重定向到其他位置")
    url = f"{args.endpoint.rstrip('/')}/datasets/{REPO}/resolve/{REVISION}/case{args.case}/{name}"
    data = checked(args.output / name, digest, args.check, lambda: fetch(url))
    if subset == "hagrid340":
        hagrid(args.output, data, args.check)
    elif subset == "palm-test":
        palm_test(args.output, data, args.check, args.endpoint)
    elif name.endswith(".zip"):
        unpack(args.output, data, args.check, classroom_readme=(case == 4))
    else:
        gallery(args.output, data, args.check, args.endpoint, subset)
    print(f"{subset} 已校验")


if __name__ == "__main__":
    main()
