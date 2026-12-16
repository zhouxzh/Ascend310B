"""案例 3 的模型下载入口及旧版校验辅助函数。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import time
from typing import Iterable
import urllib.error
import urllib.parse
import urllib.request


REPOSITORY = "zhouxzh/Ascend310B-Models"
DEFAULT_PIANO_COMMIT = "b1a498e2af91da8e44aec6e7569d3c5ac743190f"
# Pin the immutable commit directly so the tutorial repository does not need a
# separate source-release tag in the Hugging Face revision selector.
DEFAULT_PIANO_REVISION = DEFAULT_PIANO_COMMIT
LEGACY_PIANO_TAG = "model-suite-v1.0.1"
DEFAULT_PIANO_MANIFEST_SHA256 = (
    "1a4a2500ae357577a4a6f7378c28d54235f543663b9b69cc3cf5938929c458d7"
)
DEFAULT_PIANO_TARGET = Path("models/onnx/piano_ddsp/model-suite-v1.0.1")
DEFAULT_PIANO_FILES = (
    "model-suite.json",
    "README.md",
    "VALIDATION.md",
    "LICENSE",
    "LICENSES/Apache-2.0.txt",
    "LICENSES/CC-BY-NC-SA-4.0.txt",
    "THIRD_PARTY_NOTICES.md",
    "ddsp_piano_gru_ir_96_64.onnx",
    "ddsp_piano_gru_ir_96_64.json",
    "ddsp_piano_film_fdn_128_96.onnx",
    "ddsp_piano_film_fdn_128_96.json",
    "ddsp_piano_gru_ir_fullwet_96_64.onnx",
    "ddsp_piano_gru_ir_fullwet_96_64.json",
    "ddsp_piano_film_ir_fullwet_96_64.onnx",
    "ddsp_piano_film_ir_fullwet_96_64.json",
)
SOURCE_ONLY_SUFFIXES = {".ckpt", ".pb", ".pt", ".pth", ".tflite"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_release_path(name: str) -> str:
    path = PurePosixPath(name)
    if not name or path.is_absolute() or ".." in path.parts or path == PurePosixPath("."):
        raise ValueError(f"Unsafe release path: {name!r}")
    return path.as_posix()


def parse_sha256s(text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split(maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"Invalid SHA256 entry: {raw_line!r}")
        digest, name = parts
        name = safe_release_path(name.lstrip("*"))
        if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            raise ValueError(f"Invalid SHA256 entry: {raw_line!r}")
        if name in result:
            raise ValueError(f"Duplicate SHA256 entry: {name}")
        result[name] = digest
    if not result:
        raise ValueError("SHA256SUMS contains no file entries")
    return result


def build_opener(proxy: str | None) -> urllib.request.OpenerDirector:
    handlers: list[urllib.request.BaseHandler] = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener(*handlers)


def request_headers(token: str | None) -> dict[str, str]:
    headers = {"User-Agent": "case3-model-release-downloader/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def resolve_revision(
    opener: urllib.request.OpenerDirector,
    repository: str,
    revision: str,
    token: str | None,
    timeout: float,
) -> str:
    if not revision:
        raise ValueError("--revision is required and must identify a fixed release")
    repository_path = urllib.parse.quote(repository, safe="/")
    revision_path = urllib.parse.quote(revision, safe="")
    url = f"https://huggingface.co/api/models/{repository_path}/revision/{revision_path}"
    request = urllib.request.Request(url, headers=request_headers(token))
    with opener.open(request, timeout=timeout) as response:
        payload = json.load(response)
    commit = str(payload.get("sha", ""))
    if len(commit) != 40 or any(char not in "0123456789abcdef" for char in commit):
        raise RuntimeError(f"HF revision returned an invalid commit: {commit!r}")
    return commit


def validate_requested_revision(revision: str) -> None:
    if not revision or revision.lower() in {"head", "main", "master"}:
        raise ValueError("--revision must be a fixed release tag or commit, not a moving branch")


def validate_pinned_revision(repository: str, revision: str, commit: str) -> None:
    """Reject a moved default release tag before fetching model payloads."""
    if (
        repository == REPOSITORY
        and revision == LEGACY_PIANO_TAG
        and commit != DEFAULT_PIANO_COMMIT
    ):
        raise RuntimeError(
            f"HF tag {DEFAULT_PIANO_REVISION} resolved to {commit}, "
            f"expected {DEFAULT_PIANO_COMMIT}"
        )


def hf_url(repository: str, commit: str, name: str) -> str:
    return (
        f"https://huggingface.co/{urllib.parse.quote(repository, safe='/')}/resolve/"
        f"{urllib.parse.quote(commit, safe='')}/"
        f"{urllib.parse.quote(safe_release_path(name), safe='/')}"
    )


def download_http(
    opener: urllib.request.OpenerDirector,
    url: str,
    target: Path,
    token: str | None,
    timeout: float,
) -> None:
    """Resume ``target.part`` when the server supports ranges, then atomically replace."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    offset = partial.stat().st_size if partial.is_file() else 0
    headers = request_headers(token)
    if offset:
        headers["Range"] = f"bytes={offset}-"
    request = urllib.request.Request(url, headers=headers)
    with opener.open(request, timeout=timeout) as response:
        status = getattr(response, "status", response.getcode())
        if offset and status != 206:
            partial.unlink(missing_ok=True)
            return download_http(opener, url, target, token, timeout)
        mode = "ab" if offset else "wb"
        with partial.open(mode) as output:
            shutil.copyfileobj(response, output, length=1024 * 1024)
            output.flush()
            os.fsync(output.fileno())
    os.replace(partial, target)


def verified(path: Path, expected: str | None) -> bool:
    return bool(path.is_file() and expected and sha256_file(path) == expected)


def validate_release(target: Path, hashes: dict[str, str], names: Iterable[str]) -> None:
    for name in names:
        safe_name = safe_release_path(name)
        path = target / safe_name
        if not path.is_file():
            raise FileNotFoundError(path)
        expected_hash = hashes.get(safe_name)
        if expected_hash is None:
            raise ValueError(f"SHA256SUMS does not contain {safe_name}")
        actual = sha256_file(path)
        if actual != expected_hash:
            raise ValueError(f"SHA256 mismatch for {path}: {actual} != {expected_hash}")


def release_path(release_dir: str, name: str) -> str:
    normalized_name = safe_release_path(name)
    if not release_dir:
        return normalized_name
    return f"{safe_release_path(release_dir).rstrip('/')}/{normalized_name}"


def default_release_files(hashes: dict[str, str]) -> tuple[str, ...]:
    """Select deployable release assets, not source checkpoints or TFLite files."""
    return tuple(
        name for name in hashes if Path(name).suffix.lower() not in SOURCE_ONLY_SUFFIXES
    )


def main():
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from common.model_downloader import main as download

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tier", required=True)
    parser.add_argument("--target-dir", default=str(Path(__file__).resolve().parents[1] / "models"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if Path(args.target_dir).resolve() != root / "models":
        parser.error("请使用当前案例的 models 目录")
    download(root, ["--tier", args.tier]
             + (["--check"] if args.check else []))


if __name__ == "__main__":
    main()
