import unittest
from unittest.mock import patch
from chassis import r550_ble_bench as ble


class BluetoothTests(unittest.TestCase):
    def test_stop_on_heartbeat_loss(self):
        writes = []
        with patch.object(ble.time, "sleep"):
            self.assertEqual(ble.drive(writes.append, lambda: False, .5), "guard")
        self.assertEqual(writes, ["Z", "J"] + ["Z"] * 8)

    def test_stop_on_error(self):
        writes = []
        def send(code):
            writes.append(code)
            if code == "A":
                raise IOError("write failed")
        with patch.object(ble.time, "sleep"), self.assertRaises(IOError):
            ble.drive(send, lambda: True, 2)
        self.assertEqual(writes, ["Z", "J", "A"] + ["Z"] * 8)

    def test_duration(self):
        writes = []
        self.assertEqual(ble.drive(writes.append, lambda: True, .5), "elapsed")
        self.assertGreater(writes.count("A"), 1)
        self.assertEqual(writes[-8:], ["Z"]*8)
        self.assertEqual(set(writes), set("JAZ"))
        with self.assertRaises(RuntimeError):
            ble.drive(writes.append, lambda: True, 61)
