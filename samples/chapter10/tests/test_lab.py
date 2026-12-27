import json
import io
import unittest
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen
from unittest.mock import Mock, patch

from app import process
from benchmark import summarize
from monitor import Monitor, make_server
from pipeline import Latest, Window
from replay import FIXTURE, run
from rules import Alarm, config, people


class TestLab(unittest.TestCase):
    def setUp(self):
        self.cfg = config()
        self.data = json.loads(FIXTURE.read_bytes())

    def test_edges(self):
        boxes = self.data["boxes"]
        for x, y, expected in [(25, 20, 1), (75, 40, 0), (50, 90, 0), (50, 89, 1)]:
            item = dict(boxes["A"], box=[x-5, 0, x+5, y])
            self.assertEqual(len(list(people([item], 100, 100, self.cfg))), expected)
        invalid = [dict(boxes["A"], class_id=2), dict(boxes["A"], score=.54)]
        self.assertFalse(list(people(invalid, 100, 100, self.cfg)))

    def test_bad_config(self):
        for change in ({"roi": [.75, .2, .25, .9]}, {"hold_ms": 0.6},
                       {"nms": True}, {"score": 1.1}):
            raw = json.dumps(dict(self.cfg, **change)).encode()
            with patch("pathlib.Path.read_bytes", return_value=raw), self.assertRaises(ValueError):
                config()

    def test_score_change(self):
        result = run(self.data, dict(self.cfg, score=.8))
        self.assertEqual(result["events_ms"], [1200])
        self.assertEqual(result["trace"][6][1], 1)

    def test_replay(self):
        report = run(self.data, self.cfg)
        self.assertEqual(report["events_ms"], [1200, 3400])
        self.assertEqual(report["trace"][6], [1200, 2, "active", True])
        self.assertEqual(run(self.data, dict(self.cfg, hold_ms=800))["events_ms"], [])

    def test_gap_and_order(self):
        alarm = Alarm(self.cfg)
        alarm.observe(0, 1)
        self.assertIsNone(alarm.observe(600, 1))
        with self.assertRaises(ValueError):
            alarm.observe(600, 1)
        alarm.observe(900, 1)
        self.assertTrue(alarm.observe(1200, 1))
        self.assertIsNone(alarm.observe(1500, 1))

    def test_hidden_regressions(self):
        for change, ms, field in [({"roi": [.25, .2, .8, .9]}, 0, "people"),
                                  ({"cooldown_ms": 200}, 1600, "state")]:
            result = run(self.data, dict(self.cfg, **change))
            self.assertEqual(result["events_ms"], [1200, 3400])
            self.assertFalse(result["passed"])
            self.assertEqual(result["first_change"]["ms"], ms)
            self.assertEqual(result["first_change"]["field"], field)

    def test_event_payload(self):
        self.data["expected"][6][3]["count"] = 1
        self.assertEqual(run(self.data, self.cfg)["first_change"]["field"], "event")

    def test_exact_cooldown_boundary(self):
        alarm = Alarm(self.cfg)
        for t in (0, 300, 600, 900, 1200, 1500, 1900):
            alarm.observe(t, int(t <= 600 or t == 1900))
        self.assertEqual(alarm.state, "pending")

    def test_latest(self):
        slot = Latest()
        slot.put("old")
        slot.put("new")
        self.assertEqual(slot.take(), ("new", 2, 1))
        with self.assertRaises(TimeoutError):
            slot.take(0)
        slot.fail(RuntimeError())
        with self.assertRaises(RuntimeError):
            slot.take()

    def test_window(self):
        window = Window(20)
        for i in range(1, 21):
            result = window.record(i*40, i*39)
        self.assertEqual(result, {"window": 20, "p95_ms": 19, "fps": 25})
        self.assertEqual(window.record(840, 819)["p95_ms"], 20)

    def test_pipeline_and_http(self):
        monitor = Monitor(":memory:")
        self.addCleanup(monitor.db.close)
        with make_server(monitor, 0) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            base = "http://127.0.0.1:%d" % server.server_port

            def get(path):
                with urlopen(base + path, timeout=3) as res:
                    return res.read()

            try:
                with self.assertRaises(HTTPError) as err:
                    get("/api/health")
                self.assertEqual(err.exception.code, 503)
                slot, backend, codec = Mock(), Mock(), Mock()
                codec.imencode.return_value = True, Mock(tobytes=lambda: b"fixture")
                slot.take.side_effect = [((i*300, Mock(shape=(100, 100, 3))), i+1, 0)
                                         for i in range(3)]
                stages = dict(preprocess=1, inference=2, decode=3)
                backend.infer_with_profile.return_value = ([self.data["boxes"]["A"]], stages)
                log = io.StringIO()
                info = {"tier": "test", "model_sha256": "fixture"}
                process(codec, backend, slot, monitor, self.cfg, info, 3, log)
                rows = [json.loads(line) for line in log.getvalue().splitlines()]
                self.assertEqual([row["alarm"] for row in rows], [False, False, True])
                self.assertIn(b"preview", get("/"))
                self.assertEqual(json.loads(get("/api/health"))["state"], "active")
                self.assertEqual(json.loads(get("/api/events"))[0][2:], [600, 1, "test"])
                self.assertEqual(get("/preview.jpg"), b"fixture")
                monitor.updated -= 3100
                self.assertEqual(monitor.read("/preview.jpg")[0], 503)
            finally:
                server.shutdown()

    def test_report(self):
        info = dict(tier="test", model_sha256="fixture")
        rows = [dict(info, processed=i, captured=i+1, dropped=1, alarm=i == 3,
                     read_ms=t, taken_ms=t+1, encoded_ms=t+10, published_ms=t+11,
                     stages_ms=dict(preprocess=1, inference=2, decode=3))
                for i, t in enumerate((0, 40, 80), 1)]
        header = dict(info, frames=3)
        result = summarize(header, rows, 1)
        self.assertEqual(result["fps"], 25)
        self.assertEqual(result["dropped"], 0)
        self.assertEqual(result["p95_ms"]["read_to_publish"], 11)
        self.assertEqual(result["alarms"], 1)
        with self.assertRaises(ValueError):
            summarize(header, rows[:-1], 0)
        rows[1]["tier"] = "other"
        with self.assertRaises(ValueError):
            summarize(header, rows, 0)
