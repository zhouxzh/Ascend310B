"""Resolve and verify Hugging Face model files for the Chapter 4 samples."""

import json
import re
import sys
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.model_downloader import child, fetch, verified


def resolve_repository(endpoint, repo, revision):
    url = f"{endpoint.rstrip('/')}/api/models/{quote(repo, safe='/')}/revision/{quote(revision, safe='')}?blobs=true"
    request = Request(url, headers={"User-Agent": "ascend310-chapter4/1.0"})
    with urlopen(request, timeout=25) as response:
        metadata = json.load(response)
    commit = metadata.get("sha", "")
    if not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError(f"{repo} did not return a resolved revision")
    return commit, {item["rfilename"]: item for item in metadata["siblings"]}


def model_url(endpoint, repo, revision, filename):
    return (
        f"{endpoint.rstrip('/')}/{quote(repo, safe='/')}/resolve/"
        f"{quote(revision, safe='')}/{quote(filename, safe='/')}?download=true"
    )


def download_model(endpoint, repo, commit, files, remote_name, destination, *, force=False):
    metadata = files.get(remote_name, {})
    lfs = metadata.get("lfs") or {}
    digest = lfs.get("sha256", "")
    size = metadata.get("size")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError(f"{repo}@{commit}:{remote_name} has no usable SHA-256")
    if not isinstance(size, int) or size <= 0:
        raise ValueError(f"{repo}@{commit}:{remote_name} has no usable size")
    row = {"bytes": size, "sha256": digest}
    path = child(destination.parent, destination.name)
    if path.exists() and not force:
        if not verified(path, row):
            raise ValueError(f"{path} does not match the published metadata. Use --force to replace it.")
    else:
        fetch(model_url(endpoint, repo, commit, remote_name), path, row)
    print(f"Verified {repo}@{commit}:{remote_name} -> {path} ({size} bytes, SHA-256 {digest})")
    return path
