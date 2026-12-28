import json
import unittest
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory

import release
from scripts.check_events import evaluate


class ReleaseTests(unittest.TestCase):
    def test_drill_contract(self):
        from operate import accepted
        event = dict(start_ms=0, confirmed_ms=600, count=2)
        rows = [[1, 0, 600, 2, "20T"]]
        self.assertTrue(accepted(event, rows, "20T"))
        self.assertFalse(accepted(dict(event, confirmed_ms=700), rows, "20T"))
        self.assertFalse(accepted(event, rows*2, "20T"))
        self.assertFalse(accepted(event, rows, "8T"))

    def test_manifest_is_frozen(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)
            with patch.object(release, "release_dir", return_value=dest/"old"):
                folder = release.stage("old", "8T", "baseline", release.DEFAULT)
                with patch.dict(release.MODELS_BY_PROFILE, baseline="ssd300_resnet18"), \
                        patch.object(release, "TOOLS", release.TOOLS+("future.py",)):
                    self.assertEqual(release.verify("old")["model"]["path"], "om/8T/ssd300_resnet50.om")

    def test_delayed_poll_at_tenth_frame(self):
        import operate
        from unittest.mock import MagicMock
        data = dict(tier="20T", profile="optimized", model={"sha256": "expected"})
        health = dict(version="opt", demo=True, inject_miss=False, model_sha256="expected",
                      tier="20T", profile="optimized", processed=10, model="r18",
                      last_event=dict(start_ms=0, confirmed_ms=600, count=1))
        proc = MagicMock(returncode=0)
        proc.poll.return_value = None
        proc.__enter__.return_value = proc
        with patch.object(operate, "last_id", return_value=0), \
                patch.object(operate, "command", return_value=([], None, data)), \
                patch.object(operate.subprocess, "Popen", return_value=proc), \
                patch.object(operate, "urlopen"), patch.object(operate.time, "sleep"), \
                patch.object(operate.json, "load", side_effect=[health, [[1, 0, 600, 1, "20T"]],
                                                              dict(health, model_sha256="wrong")]):
            self.assertTrue(operate.trial("opt", 17811)["passed"])
            with self.assertRaises(RuntimeError):
                operate.trial("opt", 17811)

    def test_event_matching(self):
        events = [{"confirmed_ms": i} for i in (600, 700, 1000)]
        self.assertEqual(evaluate(events, [(0, 1000), (2000, 3000)]),
                         dict(missed=1, false=1, repeats=1, delays_ms=[600]))

    def test_snapshots(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)
            with patch.object(release, "release_dir", side_effect=lambda name: dest/name):
                folder = release.stage("test", "8T", "baseline", release.DEFAULT)
                self.assertEqual(release.verify("test")["mode"], "bytes")
                with self.assertRaises(FileExistsError):
                    release.stage("test", "8T", "baseline", release.DEFAULT)
                for name in ("scripts/check_video.py", "configs/default.json", "app.py"):
                    target = folder/"chapter10"/name
                    data = target.read_bytes()
                    target.write_bytes(data+b" ")
                    with self.assertRaises(ValueError):
                        release.verify("test")
                    target.write_bytes(data)

    def test_wrong_tier(self):
        with self.assertRaises(ValueError):
            release.compare(release.inventory("8T"), release.inventory("20T"))

    def test_version_path(self):
        with self.assertRaises(ValueError):
            release.release_dir("../escape")

    def test_config_and_models(self):
        with TemporaryDirectory() as tmp:
            custom = Path(tmp)/"config.json"
            custom.write_text(json.dumps(dict(release.config(), hold_ms=800)), encoding="utf8")
            with self.assertRaises(ValueError):
                release.compare(release.inventory("8T"), release.inventory("8T", cfg=custom))
        for tier in ("8T", "20T"):
            for profile in release.MODELS_BY_PROFILE:
                self.assertEqual(release.artifact(tier, profile)[1]["tier"], tier)
