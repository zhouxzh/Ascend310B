import json
import unittest
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory

import release
from scripts.check_events import evaluate


class ReleaseTests(unittest.TestCase):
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
