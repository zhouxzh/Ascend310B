"""为教材掌纹识别模型生成分板清单、上传并核验。默认只做本地检查。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, Iterable, List, Mapping, Optional


sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from publish_case_models import (
    REPO, SOC, PublishError as AssetError, check_local, digest as _sha256,
    hub_api, missing_files, publish, snapshot,
)

DEFAULT_FILES = (
    "palm_ccnet__8t__cann8.0.0__mixed_fp16.om",
    "compnet_tongji_600__8t__cann8.0.0__mixed_fp16.om",
    "compnet_iitd_460__8t__cann8.0.0__mixed_fp16.om",
    "compnet_rest_358__8t__cann8.0.0__mixed_fp16.om",
    "compnet_xjtu_flash_200__8t__cann8.0.0__mixed_fp16.om",
    "compnet_xjtu_natural_200__8t__cann8.0.0__mixed_fp16.om",
)
DEFAULT_HUB_PREFIX = "cases/case04/om"
FILES = {
    "8T": DEFAULT_FILES,
    "20T": ("ccnet_20t_cann8.0_mixed_fp16.om",) + tuple(
        name.replace("__8t__", "__20t__") for name in DEFAULT_FILES[1:]
    ),
}
SHA256_LENGTH = 64

MODEL_METADATA: Dict[str, Dict[str, Any]] = {
    "palm_ccnet__8t__cann8.0.0__mixed_fp16.om": {
        "model_id": "ccnet",
        "feature_dim": 2048,
        "source": "https://huggingface.co/kyereboatengcaleb/palm-ccnet-onnx",
        "source_revision": "a20685bdc844e153227a0d7bf7b6bdb3d2da4ff6",
        "license": "other",
    },
    "compnet_tongji_600__8t__cann8.0.0__mixed_fp16.om": {
        "model_id": "compnet_tongji_600",
        "feature_dim": 512,
        "source": "https://github.com/JonnyLewis/compnet",
        "source_revision": "21f8b56bcbcb620eafa85eaff5ea1f5a9675f194",
        "license": "BSD-3-Clause",
    },
    "compnet_iitd_460__8t__cann8.0.0__mixed_fp16.om": {
        "model_id": "compnet_iitd_460",
        "feature_dim": 512,
        "source": "https://github.com/JonnyLewis/compnet",
        "source_revision": "21f8b56bcbcb620eafa85eaff5ea1f5a9675f194",
        "license": "BSD-3-Clause",
    },
    "compnet_rest_358__8t__cann8.0.0__mixed_fp16.om": {
        "model_id": "compnet_rest_358",
        "feature_dim": 512,
        "source": "https://github.com/JonnyLewis/compnet",
        "source_revision": "21f8b56bcbcb620eafa85eaff5ea1f5a9675f194",
        "license": "BSD-3-Clause",
    },
    "compnet_xjtu_flash_200__8t__cann8.0.0__mixed_fp16.om": {
        "model_id": "compnet_xjtu_flash_200",
        "feature_dim": 512,
        "source": "https://github.com/JonnyLewis/compnet",
        "source_revision": "21f8b56bcbcb620eafa85eaff5ea1f5a9675f194",
        "license": "BSD-3-Clause",
    },
    "compnet_xjtu_natural_200__8t__cann8.0.0__mixed_fp16.om": {
        "model_id": "compnet_xjtu_natural_200",
        "feature_dim": 512,
        "source": "https://github.com/JonnyLewis/compnet",
        "source_revision": "21f8b56bcbcb620eafa85eaff5ea1f5a9675f194",
        "license": "BSD-3-Clause",
    },
}


def _relative_name(path: str) -> str:
    """Return a safe basename and reject path traversal in user manifests."""
    candidate = Path(path)
    if candidate.name != path or candidate.name in {"", ".", ".."}:
        raise AssetError(f"asset name must be a simple filename: {path!r}")
    if candidate.suffix.lower() != ".om":
        raise AssetError(f"asset is not an OM file: {path!r}")
    return candidate.name


def _load_manifest(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AssetError(f"cannot read manifest {path}: {exc}") from exc
    _validate_manifest(payload)
    return payload


def _validate_manifest(payload):
    if not isinstance(payload, dict):
        raise AssetError("manifest root must be an object")
    hardware = payload.get("hardware")
    tier = hardware.get("compute_tier") if isinstance(hardware, dict) else None
    if (payload.get("repo_id") != REPO or tier not in SOC or
            hardware.get("soc") != SOC[tier] or hardware.get("cann") != "8.0.0"):
        raise AssetError("仓库、算力、芯片或 CANN 版本不匹配")
    assets = payload.get("assets")
    if not isinstance(assets, list) or not assets:
        raise AssetError("manifest.assets must be a non-empty list")
    seen: set[str] = set()
    for index, item in enumerate(assets):
        if not isinstance(item, dict):
            raise AssetError(f"manifest.assets[{index}] must be an object")
        name = _relative_name(str(item.get("filename", "")))
        if name in seen:
            raise AssetError(f"duplicate asset filename: {name}")
        seen.add(name)
        sha = item.get("sha256")
        if not isinstance(sha, str) or len(sha) != SHA256_LENGTH:
            raise AssetError(f"{name}: sha256 must be a 64-character string")
        try:
            int(sha, 16)
        except ValueError as exc:
            raise AssetError(f"{name}: sha256 is not hexadecimal") from exc
        size = item.get("bytes")
        if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
            raise AssetError(f"{name}: bytes must be a positive integer")
        hub_path = item.get("hub_path")
        if name not in FILES[tier] or hub_path != f"{DEFAULT_HUB_PREFIX}/{tier}/{name}":
            raise AssetError(f"{name}: invalid hub_path for {tier}")
    if seen != set(FILES[tier]):
        raise AssetError("分板文件清单不完整")


def _iter_assets(manifest: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
    assets = manifest.get("assets")
    if not isinstance(assets, list):
        raise AssetError("manifest.assets must be a list")
    return (item for item in assets if isinstance(item, Mapping))


def _check_license(manifest: Mapping[str, Any]) -> None:
    """Block publication unless the manifest records explicit approval.

    A permissive source-code license is not automatically a permission to
    redistribute a trained weight.  The manifest therefore needs an explicit
    ``redistribution_status`` of ``approved`` for every asset.
    """
    blocked = [
        str(item.get("filename"))
        for item in _iter_assets(manifest)
        if item.get("redistribution_status") != "approved"
    ]
    if blocked:
        joined = ", ".join(blocked)
        raise AssetError(
            "public redistribution is not approved for: "
            f"{joined}. Obtain and record upstream permission first."
        )


def make_manifest(
    input_dir: Path,
    *,
    repo_id: str,
    release_id: str,
    tier: str = "8T",
    redistribution: Optional[Mapping[str, str]] = None,
) -> Dict[str, Any]:
    """Hash the six expected OM files without copying them into the repo."""
    input_dir = input_dir.resolve()
    if not input_dir.is_dir():
        raise AssetError(f"input directory does not exist: {input_dir}")
    redistribution = redistribution or {}
    assets: list[dict[str, Any]] = []
    if repo_id != REPO or tier not in FILES:
        raise AssetError("未知仓库或算力")
    for template, filename in zip(DEFAULT_FILES, FILES[tier]):
        path = input_dir / filename
        if path.is_symlink() or not path.is_file():
            raise AssetError(f"missing OM asset: {path}")
        assets.append(
            {
                "filename": filename,
                "hub_path": f"{DEFAULT_HUB_PREFIX}/{tier}/{filename}",
                "bytes": path.stat().st_size,
                "sha256": _sha256(path),
                "redistribution_status": redistribution.get(filename, "review_required"),
                **MODEL_METADATA[template],
            }
        )
    return {
        "schema_version": 1,
        "repo_id": repo_id,
        "release_id": release_id,
        "hardware": {
            "soc": SOC[tier],
            "compute_tier": tier,
            "cann": "8.0.0",
        },
        "contract": {
            "input": "float32[1,1,128,128]",
            "output": "CCNet 2048-D; CompNet 512-D L2-normalized embedding",
            "precision": "mixed_fp16",
        },
        "assets": assets,
        "excluded": [
            "FP32 origin OM",
            "legacy compnet_static_gabor__8t__cann8.0.0__mixed_fp16.om",
            "checkpoints, ONNX files, datasets, templates, reports, and real biometric images",
        ],
    }


def validate_local_assets(input_dir: Path, manifest: Mapping[str, Any]) -> None:
    _validate_manifest(manifest)
    for item in _iter_assets(manifest):
        check_local(input_dir.resolve() / item["filename"], item)


def verify_remote(repo_id, manifest, revision=None, endpoint=None):
    _validate_manifest(manifest)
    if repo_id != REPO:
        raise AssetError("仓库不匹配")
    api = hub_api(endpoint)
    resolved, files = snapshot(api, revision)
    if missing_files(api, manifest["assets"], resolved, files):
        raise AssetError("远端缺少清单文件")
    return resolved


def upload(repo_id, input_dir, manifest, commit_message, *, dry_run=False, endpoint=None):
    if repo_id != REPO:
        raise AssetError("仓库不匹配")
    validate_local_assets(input_dir, manifest)
    rows = [dict(item, local=input_dir.resolve() / item["filename"]) for item in manifest["assets"]]
    if dry_run:
        for item in rows:
            print(item["hub_path"], item["sha256"])
        return None
    _check_license(manifest)
    return publish(hub_api(endpoint), rows, commit_message)


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    manifest_parser = subparsers.add_parser("manifest", help="hash local OM files")
    manifest_parser.add_argument("--input-dir", type=Path, required=True)
    manifest_parser.add_argument("--output", type=Path, required=True)
    manifest_parser.add_argument("--repo-id", choices=[REPO], default=REPO)
    manifest_parser.add_argument("--tier", choices=SOC, type=str.upper, required=True)
    manifest_parser.add_argument("--release-id", default="1.0.0")
    manifest_parser.add_argument(
        "--approve", action="append", default=[], metavar="FILENAME",
        help="mark one filename redistribution_status=approved; repeat per file",
    )

    upload_parser = subparsers.add_parser("upload", help="upload approved files, then verify")
    upload_parser.add_argument("--repo-id", choices=[REPO], default=REPO)
    upload_parser.add_argument("--input-dir", type=Path, required=True)
    upload_parser.add_argument("--manifest", type=Path, required=True)
    upload_parser.add_argument("--commit-message", default="Publish verified palmprint OM assets")
    upload_parser.add_argument("--endpoint", default=None)
    mode = upload_parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true", help="实际提交，默认仅核查")

    verify_parser = subparsers.add_parser("verify", help="download and verify remote files")
    verify_parser.add_argument("--repo-id", choices=[REPO], default=REPO)
    verify_parser.add_argument("--manifest", type=Path, required=True)
    verify_parser.add_argument("--revision", default=None)
    verify_parser.add_argument("--endpoint", default=None)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "manifest":
            approved = {_relative_name(name) for name in arguments.approve}
            if not approved.issubset(FILES[arguments.tier]):
                raise AssetError("批准名单含其他档位或未知文件")
            payload = make_manifest(
                arguments.input_dir,
                repo_id=arguments.repo_id,
                tier=arguments.tier,
                release_id=arguments.release_id,
                redistribution={name: "approved" for name in approved},
            )
            _write_json(arguments.output, payload)
            print(f"wrote {arguments.output}")
            for item in _iter_assets(payload):
                print(f"{item['filename']} {item['bytes']} {item['sha256']}")
            return 0
        manifest = _load_manifest(arguments.manifest)
        if arguments.command == "upload":
            revision = upload(arguments.repo_id, arguments.input_dir, manifest, arguments.commit_message,
                              dry_run=arguments.dry_run or not arguments.apply, endpoint=arguments.endpoint)
            if revision is None:
                return 0
            print(f"uploaded and verified {arguments.repo_id}@{revision}")
            return 0
        if arguments.command == "verify":
            revision = verify_remote(arguments.repo_id, manifest, arguments.revision, arguments.endpoint)
            print(f"verified {arguments.repo_id}@{revision}")
            return 0
        raise AssetError(f"unknown command: {arguments.command}")
    except AssetError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
