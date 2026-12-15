"""不访问网络的目录与摘要回归测试。"""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import download_case_models as models


class DownloadTests(unittest.TestCase):
    def test_case4_gate_matches_runtime_for_each_tier(self):
        case = Path(__file__).resolve().parent / "case4"
        catalog = json.loads((case / "candidate_runtime_manifest.json").read_bytes())
        manifest = json.loads((case / "models/manifest.json").read_bytes())
        self.assertEqual(manifest["revision"], models.CASE_REVISIONS[4])
        gate = next(x for x in catalog["models"] if x["id"] == "palm_reject_efficientnet_b0")
        for tier in ("8T", "20T"):
            spec = next(x for x in [gate, *gate["artifact_variants"]] if x["tier"] == tier)
            path = Path(spec["om_path"]).relative_to("models")
            row, = [x for x in manifest["files"] if Path(x["path"]) == path]
            self.assertEqual((row["tier"], row["role"]), (tier, "runtime"))
            self.assertEqual((row["bytes"], row["sha256"]), (spec["bytes"], spec["sha256"]))
            self.assertEqual(models.destination(4, dict(path=row["remote"], source="case4/onnx/gate.onnx")), path)

    def test_torchsig_offline_rejects_modified_checksum_list_and_mixed_tiers(self):
        with TemporaryDirectory() as temp:
            for tier in ("8T", "20T"):
                root = Path(temp) / tier
                folder = root / "generated" / "inference" / tier
                folder.mkdir(parents=True)
                args = ["--case", "5", "--profile", "torchsig", "--output", str(root)]
                (folder / "SHA256SUMS").write_bytes(b"x" * 487)
                with patch.object(models, "urlopen", side_effect=AssertionError):
                    with self.assertRaisesRegex(ValueError, "SHA-256"):
                        models.main(args + ["--tier", tier, "--check"])
                    other = "20T" if tier == "8T" else "8T"
                    with self.assertRaises(SystemExit):
                        models.main(args + ["--tier", other])

    def test_each_tier_selects_one_om_with_shared_onnx(self):
        rows = [{"path": p} for p in ("onnx/a.onnx", "om/8T/a.om", "om/20T/a.om")]
        raw = json.dumps({"files": rows}).encode()
        with patch.dict(models.MANIFESTS, {1: hashlib.sha256(raw).hexdigest()}):
            for tier in ("8T", "20T"):
                selected = models.plan(1, tier, raw)
                self.assertEqual(set(selected), {Path("a.onnx"), Path("a.om")})
                self.assertEqual(selected[Path("a.om")]["path"], f"om/{tier}/a.om")
            with self.assertRaises(ValueError):
                models.plan(1, "8T", raw + b" ")

    def test_wrong_digest_never_installs_or_overwrites(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            source = root / "payload"
            source.write_bytes(b"bad")
            row = {"bytes": 3, "sha256": hashlib.sha256(b"abc").hexdigest(),
                   "path": source.name}
            name = Path("model.om")
            with self.assertRaises(ValueError):
                models.fetch(root.as_uri() + "/", root, name, row, False)
            self.assertFalse((root / name).exists())
            (root / name).write_bytes(b"old")
            with self.assertRaises(ValueError):
                models.fetch("", root, name, row, True)
            self.assertEqual((root / name).read_bytes(), b"old")

    def test_piano_uses_only_pinned_manifest_paths(self):
        rows = []
        for tier in ("8T", "20T"):
            for index in range(4):
                relative = f"piano_ddsp/bundles/demo/validation/{index}.json"
                rows.append({"path": f"metadata/{tier}/{relative}", "runtime_path": relative})
            rows.append({"path": f"om/{tier}/demo.om", "runtime_path": "om/demo.om"})
        raw = json.dumps({"files": rows}).encode()
        with patch.dict(models.MANIFESTS, {3: hashlib.sha256(raw).hexdigest()}):
            for tier in ("8T", "20T"):
                files = models.plan(3, tier, raw)
                self.assertEqual(len(files), 5)
                for path, row in files.items():
                    self.assertEqual(path.as_posix(), row["runtime_path"])
                    self.assertIn("/" + tier + "/", row["path"])

    def test_runtime_paths(self):
        self.assertEqual(models.destination(5, {"path": "om/8T/fft.om"}),
                         Path("generated/fft.om"))
        self.assertEqual(models.destination(7, {"path": "metadata/20T/registry.json"}),
                         Path("registry.json"))
        self.assertEqual(models.destination(8, {"path": "labels/x_labels.txt"}),
                         Path("x_labels.txt"))


if __name__ == "__main__":
    unittest.main()
