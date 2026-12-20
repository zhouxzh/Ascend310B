from __future__ import annotations

import json
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ascend_edge_chat.static_kv import b1_store
from ascend_edge_chat.static_kv.b1_store import B1DownloadError, DEFAULT_B1_DOWNLOAD_LOCK, load_b1_download_lock


class B1StoreTests(unittest.TestCase):
    def test_local_contracts_match_redacted_download_and_candidate_locks(self) -> None:
        lock = load_b1_download_lock(DEFAULT_B1_DOWNLOAD_LOCK)
        root = DEFAULT_B1_DOWNLOAD_LOCK.parent
        candidate = json.loads((root / "20t-acl-b1-candidate.lock.json").read_text(encoding="utf-8"))
        for artifact in lock.artifacts:
            if artifact.source_path.startswith("contracts/"):
                content = (root / artifact.source_path).read_bytes()
                self.assertEqual(len(content), artifact.expected_bytes)
                self.assertEqual(hashlib.sha256(content).hexdigest(), artifact.sha256)
            if artifact.name == "b1-descriptor-contract":
                self.assertEqual(candidate["runtime_contract_sha256"], artifact.sha256)

    def test_download_migrates_exact_previous_metadata_but_rejects_unknown_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "configs/contracts/descriptor.json"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"redacted descriptor")
            candidate = root / "candidate"
            candidate.mkdir()
            destination = candidate / "descriptor.json"
            previous = b"previous descriptor"
            destination.write_bytes(previous)
            name = "b1-descriptor-contract"
            artifact = b1_store.B1Artifact(
                name, "contracts/descriptor.json", "descriptor.json", source.stat().st_size,
                hashlib.sha256(source.read_bytes()).hexdigest(),
            )
            lock = b1_store.B1DownloadLock("repository", "revision", (artifact,))
            fingerprints = {name: (len(previous), hashlib.sha256(previous).hexdigest())}
            with patch.object(b1_store, "PROJECT_ROOT", root), patch.object(
                b1_store, "load_b1_download_lock", return_value=lock
            ), patch.object(b1_store, "_PREVIOUS_LOCAL_METADATA", fingerprints), patch.object(
                b1_store, "load_acl_candidate"
            ):
                b1_store.download_b1_candidate(candidate)
                self.assertEqual(destination.read_bytes(), source.read_bytes())
                destination.write_bytes(b"unknown descriptor")
                with self.assertRaises(B1DownloadError):
                    b1_store.download_b1_candidate(candidate)
                self.assertEqual(destination.read_bytes(), b"unknown descriptor")

    def _document(self, *, revision: str = "b1a498e2af91da8e44aec6e7569d3c5ac743190f") -> dict[str, object]:
        entries = []
        names = (
            "onnx", "tokenizer", "tokenizer-config", "license", "controller-contract",
            "b1-om", "b1-descriptor-contract", "tokenizer-lock", "b1-om-upstream-lock",
        )
        for index, name in enumerate(names):
            entries.append(
                {
                    "name": name,
                    "source_path": "models/test/%s.bin" % name,
                    "destination": "candidate/%s.bin" % name,
                    "bytes": index + 1,
                    "sha256": ("%x" % index) * 64,
                }
            )
        return {
            "schema_version": 1,
            "candidate_id": "qwen2.5-0.5b-instruct-static-kv-1024-b1-offline",
            "release_status": "experimental-machine",
            "source": {
                "repository": "zhouxzh/Ascend310B-Models",
                "revision": revision,
                "mirror": "https://hf-mirror.com",
            },
            "base_model": {
                "repository": "Qwen/Qwen2.5-0.5B-Instruct",
                "revision": "7ae557604adf67be50417f59c2c2f167def9a775",
            },
            "target": {"soc": "Ascend310B1", "tier": "20T", "cann": "8.0.0", "python": "3.9.25"},
            "artifacts": entries,
        }

    def test_source_lock_requires_a_full_commit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "b1.json"
            path.write_text(json.dumps(self._document(revision="main")), encoding="utf-8")
            with self.assertRaises(B1DownloadError):
                load_b1_download_lock(path)

    def test_source_lock_accepts_exact_revision_and_all_nine_assets(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "b1.json"
            path.write_text(json.dumps(self._document()), encoding="utf-8")
            lock = load_b1_download_lock(path)
        self.assertEqual(lock.revision, "b1a498e2af91da8e44aec6e7569d3c5ac743190f")
        self.assertEqual(len(lock.artifacts), 9)
        self.assertEqual({artifact.name for artifact in lock.artifacts}, {
            "onnx", "tokenizer", "tokenizer-config", "license", "controller-contract",
            "b1-om", "b1-descriptor-contract", "tokenizer-lock", "b1-om-upstream-lock",
        })


if __name__ == "__main__":
    unittest.main()
