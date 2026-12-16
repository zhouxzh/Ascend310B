"""检查独立 MIDI 渲染入口，不打开音频设备。"""
import sys

import pytest

import midi_ddsp_realtime as midi


@pytest.mark.parametrize("tier", ["8T", "20T"])
def test_midi_uses_matching_runtime_bundle(tmp_path, monkeypatch, tier):
    monkeypatch.setattr(midi, "CASE_ROOT", tmp_path)
    monkeypatch.setenv("ASCEND_MODEL_TIER", tier)
    root = tmp_path / "models" / "om" / tier
    bundle = root / "midi_ddsp/bundles/google-urmp-stateful-v2-batched-origin/manifest.json"
    bundle.parent.mkdir(parents=True)
    bundle.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["render", "--midi", "demo.mid"])
    args = midi.parse_args()
    assert args.model_bundle == bundle
    assert args.reverb_ir == root / "midi_ddsp_reverb_ir.npz"
    monkeypatch.setattr(sys, "argv", ["render", "--midi", "demo.mid", "--expression-om", "manual.om"])
    explicit = midi.parse_args()
    assert explicit.model_bundle is None
    assert explicit.expression_om.name == "manual.om"
    assert explicit.synthesis_om.parent == root


def test_missing_20t_bundle_does_not_select_8t(tmp_path, monkeypatch):
    monkeypatch.setattr(midi, "CASE_ROOT", tmp_path)
    monkeypatch.setenv("ASCEND_MODEL_TIER", "20T")
    monkeypatch.setattr(sys, "argv", ["render", "--midi", "demo.mid"])
    with pytest.raises(SystemExit) as error:
        midi.parse_args()
    assert error.value.code == 2
