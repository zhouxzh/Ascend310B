import json
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts.publish import publish_static_kv as tool


class StaticKVPublishTests(unittest.TestCase):
    def test_local_model_layout(self):
        base = tool.ROOT / "models"
        for tier in ("8T", "20T"):
            with self.subTest(tier=tier), patch.object(tool, "check_local"):
                rows = tool.inventory(tier, None)
                paths = {item["name"]: item["local"] for item in rows}
                self.assertEqual(paths["onnx"].parent, base / "onnx" / "qwen25-kv1024")
                self.assertEqual(paths["tokenizer"].parent, base / "tokenizer" / "qwen25-kv1024")
                self.assertEqual(paths["license"], base / "licenses/licenses/qwen/LICENSE")
                self.assertEqual([p.parent for p in paths.values() if p.suffix == ".om"],
                                 [base / "om" / tier / "qwen25-kv1024"])

    def test_only_selected_tier_and_shared_files(self):
        for tier in ("8T", "20T"):
            with self.subTest(tier=tier), patch.object(tool, "check_local") as verify:
                rows = tool.inventory(tier, Path.cwd())
                self.assertEqual(verify.call_count, 9)
                self.assertEqual(len(rows), 5)
                self.assertTrue(all(r["hub_path"].startswith("case9/") for r in rows))
                om = [r for r in rows if r["hub_path"].endswith(".om")]
                self.assertEqual(len(om), 1)
                self.assertTrue(om[0]["hub_path"].startswith(f"case9/om/{tier}/"))
                self.assertFalse(any("contracts/" in r["hub_path"] for r in rows))

    def test_default_is_offline(self):
        with patch.object(tool, "check_local"), patch.object(tool, "hub_api") as api:
            self.assertEqual(tool.main(["--tier", "8t"]), 0)
            self.assertEqual(tool.main([], default_tier="20T"), 0)
            api.assert_not_called()

    def test_reject_wrong_tier_and_escaped_path(self):
        config = tool.ROOT / "configs" / tool.LOCKS["20T"]
        for value in ("case9/om/8T/wrong.om", "../other.om"):
            lock = json.loads(config.read_text(encoding="utf8"))
            next(x for x in lock["artifacts"] if x["name"] == "b1-om")["source_path"] = value
            with patch.object(Path, "read_text", return_value=json.dumps(lock)), patch.object(tool, "check_local"):
                with self.assertRaises(tool.PublishError):
                    tool.inventory("20T", None)
