from __future__ import annotations

import subprocess
import unittest
from unittest.mock import patch

from midi_ddsp_webui.bluetooth import (
    connect_bluetooth_audio_device,
    normalize_address,
    parse_bluetooth_controller,
    parse_bluetooth_device_info,
    query_bluetooth_audio_devices,
    select_a2dp_profile,
)


def completed(stdout: str, returncode: int = 0) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], returncode, stdout, "")


class BluetoothParsingTest(unittest.TestCase):
    def test_controller_state_is_parsed_from_bluetoothctl_show(self) -> None:
        controller = parse_bluetooth_controller(
            "\n".join(
                [
                    "Controller 02:00:00:00:00:02 test-controller",
                    "    Name: test-controller",
                    "    Powered: yes",
                    "    Discovering: no",
                    "    Pairable: yes",
                ]
            )
        )
        self.assertIsNotNone(controller)
        assert controller is not None
        self.assertEqual(controller["address"], "02:00:00:00:00:02")
        self.assertTrue(controller["powered"])
        self.assertFalse(controller["discovering"])

    def test_audio_speaker_info_is_marked_as_audio(self) -> None:
        device = parse_bluetooth_device_info(
            "02:ab:cd:00:00:01",
            "\n".join(
                [
                    "Device 02:AB:CD:00:00:01 EDIFIER M16 Pro",
                    "    Name: EDIFIER M16 Pro",
                    "    Alias: EDIFIER M16 Pro",
                    "    Icon: audio-card",
                    "    Paired: yes",
                    "    Trusted: yes",
                    "    Connected: yes",
                    "    UUID: Audio Sink (0000110b-0000-1000-8000-00805f9b34fb)",
                    "    RSSI: -48",
                ]
            ),
        )
        self.assertEqual(device["address"], "02:AB:CD:00:00:01")
        self.assertEqual(device["name"], "EDIFIER M16 Pro")
        self.assertTrue(device["is_audio"])
        self.assertEqual(device["status"], "connected")
        self.assertEqual(device["rssi"], -48)

    def test_invalid_address_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "Bluetooth address"):
            normalize_address("not-a-mac")


class BluetoothCatalogTest(unittest.TestCase):
    def test_query_returns_connected_audio_first(self) -> None:
        info = {
            "02:AB:CD:00:00:01": "\n".join(
                [
                    "Device 02:AB:CD:00:00:01 EDIFIER M16 Pro",
                    "    Name: EDIFIER M16 Pro",
                    "    Icon: audio-card",
                    "    Connected: yes",
                    "    UUID: Audio Sink (0000110b-0000-1000-8000-00805f9b34fb)",
                ]
            ),
            "02:00:00:00:00:03": "\n".join(
                [
                    "Device 02:00:00:00:00:03 Keyboard",
                    "    Name: Keyboard",
                    "    Connected: no",
                ]
            ),
        }

        def run(args, **_kwargs):
            if args == ["show"]:
                return completed("Controller 02:00:00:00:00:02 test-controller\n    Powered: yes\n")
            if args == ["devices"]:
                return completed(
                    "\n".join(
                        [
                            "Device 02:00:00:00:00:03 Keyboard",
                            "Device 02:AB:CD:00:00:01 EDIFIER M16 Pro",
                        ]
                    )
                )
            if args[0] == "info":
                return completed(info[args[1]])
            raise AssertionError(args)

        with patch("midi_ddsp_webui.bluetooth.run_bluetoothctl", side_effect=run):
            state = query_bluetooth_audio_devices()
        self.assertEqual(state["devices"][0]["name"], "EDIFIER M16 Pro")
        self.assertTrue(state["devices"][0]["connected"])
        self.assertTrue(state["devices"][0]["is_audio"])

    def test_connect_uses_validated_bluetoothctl_sequence(self) -> None:
        initial_info = "\n".join(
            [
                "Device 02:AB:CD:00:00:01 EDIFIER M16 Pro",
                "    Name: EDIFIER M16 Pro",
                "    Paired: yes",
                "    Trusted: no",
                "    Connected: no",
                "    UUID: Audio Sink (0000110b-0000-1000-8000-00805f9b34fb)",
            ]
        )
        trusted_info = initial_info.replace("Trusted: no", "Trusted: yes")
        connected_info = trusted_info.replace("Connected: no", "Connected: yes")

        def wait(_address, field, _expected, **_kwargs):
            return parse_bluetooth_device_info(
                "02:AB:CD:00:00:01",
                connected_info if field == "connected" else trusted_info,
            )

        with patch("midi_ddsp_webui.bluetooth.run_bluetoothctl_script") as script:
            with patch("midi_ddsp_webui.bluetooth.wait_for_bluetooth_device", side_effect=wait):
                with patch(
                    "midi_ddsp_webui.bluetooth.run_bluetoothctl",
                    return_value=completed(initial_info),
                ) as command:
                    with patch(
                        "midi_ddsp_webui.bluetooth.select_a2dp_profile",
                        return_value={"selected": "a2dp_sink", "error": None},
                    ):
                        result = connect_bluetooth_audio_device(
                            "02:ab:cd:00:00:01",
                            pair=False,
                            trust=True,
                        )

        calls = [item.args[0] for item in command.call_args_list]
        self.assertIn(["power", "on"], calls)
        self.assertIn(["agent", "on"], calls)
        self.assertIn(["default-agent"], calls)
        self.assertIn(["trust", "02:AB:CD:00:00:01"], calls)
        self.assertIn(["connect", "02:AB:CD:00:00:01"], calls)
        self.assertNotIn(["pair", "02:AB:CD:00:00:01"], calls)
        script.assert_not_called()
        self.assertEqual(result["profile"]["selected"], "a2dp_sink")
        self.assertTrue(result["device"]["connected"])

    def test_select_a2dp_profile_accepts_active_pulse_profile(self) -> None:
        card = "\n".join(
            [
                "Card #3",
                "    Name: bluez_card.02_AB_CD_00_00_01",
                "    Profiles:",
                "        a2dp_sink: High Fidelity Playback (A2DP Sink) (sinks: 1, sources: 0, priority: 40, available: yes)",
                "        handsfree_head_unit: Handsfree Head Unit (HFP) (sinks: 1, sources: 1, priority: 30, available: yes)",
                "        off: Off (sinks: 0, sources: 0, priority: 0, available: yes)",
                "    Active Profile: a2dp_sink",
            ]
        )
        sinks = (
            "3\tbluez_sink.02_AB_CD_00_00_01.a2dp_sink\t"
            "module-bluez5-device.c\ts16le 2ch 44100Hz\tSUSPENDED\n"
        )
        calls = []

        def pactl(args, **_kwargs):
            calls.append(args)
            if args == ["list", "cards"]:
                return completed(card)
            if args == ["list", "short", "sinks"]:
                return completed(sinks)
            if args == ["set-default-sink", "bluez_sink.02_AB_CD_00_00_01.a2dp_sink"]:
                return completed("")
            raise AssertionError(args)

        with patch("midi_ddsp_webui.bluetooth.shutil.which", return_value="/usr/bin/pactl"):
            with patch("midi_ddsp_webui.bluetooth._run_pactl", side_effect=pactl):
                result = select_a2dp_profile("02:AB:CD:00:00:01")

        self.assertEqual(result["selected"], "a2dp_sink")
        self.assertEqual(result["sink"], "bluez_sink.02_AB_CD_00_00_01.a2dp_sink")
        self.assertIsNone(result["error"])
        self.assertNotIn(
            ["set-card-profile", "bluez_card.02_AB_CD_00_00_01", "a2dp_sink"],
            calls,
        )


if __name__ == "__main__":
    unittest.main()
