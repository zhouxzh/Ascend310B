from __future__ import annotations

import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
CONTROLLER = ROOT / "configs" / "contracts" / "controller"
LOCK_PATH = CONTROLLER / "qwen25-static-kv-1024-v2.om.lock.json"
CONTRACT_PATH = CONTROLLER / "qwen25-static-kv-1024-v2-om-contract.json"


class Qwen25AclOmContractTests(unittest.TestCase):
    def test_lock_has_executable_atc_shape_and_matches_contract_artifact(self) -> None:
        lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
        expected_shape = ";".join(
            "%s:%s" % (item["name"], ",".join(str(value) for value in item["shape"]))
            for item in contract["acl_om"]["inputs"]
        )
        self.assertEqual(lock["atc_input_shape"], expected_shape)
        self.assertNotIn("derived-from", lock["atc_command"])
        self.assertIn('--input_shape="%s"' % expected_shape, lock["atc_command"])
        self.assertEqual(lock["om_path"], contract["om_artifact"]["path"])
        self.assertEqual(lock["bytes"], contract["om_artifact"]["bytes"])
        self.assertEqual(lock["sha256"], contract["om_artifact"]["sha256"])

    def test_both_runtime_contracts_match_downloaded_model_inventory(self):
        files = json.loads((ROOT / "models/manifest.json").read_bytes())["files"]
        for tier, prefix in (("8T", ""), ("20T", "20T-")):
            with self.subTest(tier=tier):
                artifact = json.loads((CONTROLLER.parent / (prefix + CONTRACT_PATH.name)).read_bytes())["om_artifact"]
                records = [r for r in files if r["path"].startswith(f"om/{tier}/qwen25-kv1024/")]
                self.assertEqual(len(records), 1)
                for field in ("bytes", "sha256"):
                    self.assertEqual(artifact[field], records[0][field])


if __name__ == "__main__":
    unittest.main()
