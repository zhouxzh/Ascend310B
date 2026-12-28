import argparse
import hashlib
import json
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmark import summarize
from rules import Alarm, config
from scripts.camera_controls import requested, temporary
from scripts.download_models import artifact
from scripts.run_acceptance import business, select_tier, monitor
from unittest.mock import Mock
import subprocess
from scripts.verify_evidence import audit, checksums
import release


def sample():
    header = dict(tier="20T", profile="lut", model="ssd300_resnet18",
                  model_sha256=artifact("20T", "lut")[1]["sha256"], version="2.3",
                  schema=2, run_id="test", controls={}, requested={}, camera=0, device="test",
                  fourcc="MJPG", width=640, height=480, nominal_fps=30, fixed_cadence=False,
                  inject_miss=False, demo=False, build="test",
                  config_sha256=hashlib.sha256(json.dumps(config(), sort_keys=True).encode()).hexdigest())
    rows = [dict(header, processed=i, captured=i, dropped=0, alarm=False, read_ms=t,
                 taken_ms=t+1, encoded_ms=t+20, published_ms=t+21,
                 stages_ms=dict(preprocess=2, inference=10, decode=1)) for i,t in enumerate([0,40,80],1)]
    return dict(header, frames=3, config=config()), rows


class Acceptance(unittest.TestCase):
    def test_http_shutdown(self):
        proc = Mock()
        proc.poll.return_value = None
        with TemporaryDirectory() as d, patch("scripts.run_acceptance.urlopen", side_effect=ConnectionResetError):
            monitor(proc, Path(d)/"normal", 7810, "lut")
            proc.wait.assert_called_once_with(timeout=3)
            proc.wait.side_effect = subprocess.TimeoutExpired("app", 3)
            with self.assertRaises(RuntimeError):
                monitor(proc, Path(d)/"abnormal", 7810, "lut")

    def test_model_conflict(self):
        h, rows = sample()
        for x in [h]+rows:
            x.update(model="ssd300_resnet50", model_sha256=artifact("20T")[1]["sha256"])
        with self.assertRaises(ValueError):
            summarize(h, rows, 0)

    def test_boundary(self):
        self.assertTrue(summarize(*sample(), 0)["passed"])

    def test_slow(self):
        h, rows = sample()
        rows[-1].update(encoded_ms=101, published_ms=102)
        self.assertFalse(summarize(h, rows, 0)["passed"])

    def test_wrong_tier(self):
        with self.assertRaises(ValueError):
            select_tier("20T", "8T")

    def test_no_tier(self):
        with self.assertRaises(ValueError):
            select_tier(None, None)

    def test_auto_tier(self):
        self.assertEqual(select_tier("20T", None), "20T")

    def test_missing_counts(self):
        with self.assertRaises(ValueError):
            business("video", dict(tier="8T", profile="lut", counts=[]), 1, "8T", "lut")

    def test_miss(self):
        out = dict(tier="8T", profile="v2", counts=[0]*52, missed=2, false=0, repeats=0, delays_ms=[])
        self.assertFalse(business("events",out,1,"8T","v2")["passed"])

    def test_wrong_code(self):
        with self.assertRaises(ValueError):
            business("video", dict(tier="8T", profile="lut", counts=[0]*150, passed=True),1,"8T","lut")

    def test_changed_archive(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            (root/"checksums.sha256").write_text(checksums(root))
            (root/"extra").touch()
            with self.assertRaises(ValueError):
                audit(root)

    def test_restore(self):
        args = argparse.Namespace(camera=0, fixed_cadence=True, exposure_mode="native", exposure_value=None)
        key = "exposure_auto_priority"
        with patch("scripts.camera_controls.inspect",return_value={key:dict(value=1)}), \
                patch.object(Path,"read_text",return_value="test"), \
                patch("scripts.camera_controls.values",side_effect=[{key:0},{key:1}]), \
                patch("scripts.camera_controls.ctl") as ctl:
            with self.assertRaises(TimeoutError):
                with temporary(args):
                    raise TimeoutError()
            ctl.assert_called_with(0,"-c",key+"=1")

    def test_exposure(self):
        args = argparse.Namespace(fixed_cadence=False, exposure_mode="manual", exposure_value=80)
        caps = dict(exposure_auto=dict(value=3), exposure_absolute=dict(value=80,min=80,max=120,step=2))
        self.assertEqual(requested(args,caps)["exposure_auto"],1)
        for value in (None,79,81,122):
            args.exposure_value = value
            with self.assertRaises(ValueError):
                requested(args,caps)

    def test_missing_control(self):
        with self.assertRaises(ValueError):
            requested(argparse.Namespace(fixed_cadence=True, exposure_mode="native", exposure_value=None),{})


def changed_row(field, value):
    def test(self):
        h, rows = sample()
        rows[1][field] = value
        with self.assertRaises(ValueError):
            summarize(h,rows,0)
    return test


for key, value in dict(width=1920,height=0,nominal_fps=20,camera=1,run_id="other",
                       build="new",tier="8T",config_sha256="",model_sha256="",profile="r18",
                       inject_miss=True,demo=True,controls={"gain":1},fourcc="YUYV",schema=1,
                       stages_ms=dict(preprocess=1234,inference=1,decode=1)).items():
    setattr(Acceptance,"test_changed_"+key,changed_row(key,value))


def alarm_case(stamps, state):
    def test(self):
        alarm = Alarm(config())
        for t in [0,300,600]:
            alarm.observe(t,1)
        for t in stamps[:-1]:
            alarm.observe(t,0)
        alarm.observe(stamps[-1],1)
        self.assertEqual(alarm.state,state)
    return test


for stamps, state in [([800,1200],"active"),([800,1201],"pending"),([800,1300],"pending"),
                      ([800,1200,1600,1799],"active"),([800,1200,1600,1800],"pending")]:
    setattr(Acceptance,"test_alarm_"+str(stamps[-1]),alarm_case(stamps,state))


def broken_snapshot(key, value):
    def test(self):
        with TemporaryDirectory() as d, patch.object(release,"release_dir",return_value=Path(d)/"old"):
            path = release.stage("old","8T","baseline",release.DEFAULT)/"inventory.json"
            data = json.loads(path.read_bytes())
            data[key] = value
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                release.verify("old")
    return test


for key, value in dict(schema=3,profiles={},model={},files={},config_sha256="",build="other").items():
    setattr(Acceptance,"test_snapshot_"+key,broken_snapshot(key,value))
