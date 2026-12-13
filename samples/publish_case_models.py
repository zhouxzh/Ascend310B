"""按已审核的案例清单向教材模型库补交文件，不覆盖已有内容。"""
import hashlib
import os
from pathlib import Path
import re

from download_case_models import REPO

SOC = {"8T": "Ascend310B4", "20T": "Ascend310B1"}


class PublishError(RuntimeError):
    pass


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def check_local(path, row):
    if path.is_symlink() or not path.is_file() or path.resolve() != path.absolute():
        raise PublishError(f"缺少常规文件或路径含链接 {path}")
    if path.stat().st_size != row["bytes"] or digest(path) != row["sha256"]:
        raise PublishError(f"字节数或 SHA-256 不匹配 {path}")


def hub_api(endpoint=None):
    from huggingface_hub import HfApi
    return HfApi(endpoint=endpoint or "https://huggingface.co",
                 token=os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_TOKEN") or None)


def snapshot(api, revision=None):
    info = api.model_info(REPO, revision=revision, files_metadata=True)
    if not re.fullmatch("[0-9a-f]{40}", info.sha or ""):
        raise PublishError("HF 未返回完整提交号")
    if revision and re.fullmatch("[0-9a-f]{40}", revision) and revision != info.sha:
        raise PublishError("HF 返回的提交与指定版本不同")
    return info.sha, {s.rfilename: s for s in info.siblings}


def missing_files(api, rows, revision, files):
    missing = []
    for row in rows:
        name = row["hub_path"]
        remote = files.get(name)
        if remote is None:
            missing.append(row)
            continue
        if remote.lfs:
            sha = remote.lfs.sha256
        else:
            # 普通 Git 文件的 blob_id 是 SHA-1，必须读取原文件再核对 SHA-256。
            from huggingface_hub import hf_hub_download
            sha = digest(Path(hf_hub_download(repo_id=REPO, filename=name, revision=revision,
                                             endpoint=api.endpoint, token=api.token)))
        if (remote.size, sha) != (row["bytes"], row["sha256"]):
            raise PublishError(f"远端内容不同，拒绝覆盖 {name}")
    return missing


def publish(api, rows, message):
    from huggingface_hub import CommitOperationAdd
    base, files = snapshot(api)
    missing = missing_files(api, rows, base, files)
    if not missing:
        return base
    operations = []
    for row in missing:
        op = CommitOperationAdd(path_in_repo=row["hub_path"], path_or_fileobj=str(row["local"]))
        if (op.upload_info.size, op.upload_info.sha256.hex()) != (row["bytes"], row["sha256"]):
            raise PublishError(f"提交前文件发生变化 {row['hub_path']}")
        operations.append(op)
    result = api.create_commit(repo_id=REPO, repo_type="model", parent_commit=base,
                               operations=operations, commit_message=message)
    if not re.fullmatch("[0-9a-f]{40}", result.oid or ""):
        raise PublishError("提交结果缺少完整版本号")
    revision, files = snapshot(api, result.oid)
    if missing_files(api, rows, revision, files):
        raise PublishError("提交后仍缺少模型文件")
    return revision
