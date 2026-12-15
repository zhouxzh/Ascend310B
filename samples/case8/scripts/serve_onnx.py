"""仅在开发电脑回环地址提供已校验的 Case8 ONNX 及配套文件。"""

import hashlib
import json
import shutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "models"


def available_files():
    files = {}
    for row in json.loads((ROOT / "manifest.json").read_bytes())["files"]:
        path = ROOT / row["path"]
        name = path.name
        digest = row["sha256"]
        if not name.endswith((".onnx", "_metadata.json", "_labels.txt")):
            continue
        if path.resolve() != path or not path.is_relative_to(ROOT):
            raise ValueError(name)
        if path.is_file():
            with path.open("rb") as stream:
                sha = hashlib.sha256()
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    sha.update(chunk)
            if sha.hexdigest() != digest:
                raise ValueError(f"校验失败：{name}")
            files["/" + name] = path
    if not files:
        raise SystemExit("请先在 models 目录准备清单对应的 ONNX、标签和元数据。")
    return files


class Download(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.server.files.get(self.path)
        if path is None:
            self.send_error(404)
            return
        with path.open("rb") as stream:
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(path.stat().st_size))
            self.end_headers()
            shutil.copyfileobj(stream, self.wfile)


if __name__ == "__main__":
    files = available_files()
    with ThreadingHTTPServer(("127.0.0.1", 18646), Download) as server:
        server.files = files
        print(f"已校验 {len(files)} 个文件，监听 127.0.0.1:18646", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
