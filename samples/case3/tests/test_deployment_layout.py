from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_workbench_includes_vendored_partitura():
    vendor = ROOT / "midi_ddsp_webui/vendor/partitura"
    assert (vendor / "__init__.py").is_file()
    assert (vendor / "NOTICE.md").is_file()


def test_classroom_midi_is_visible_without_duplicate_entries(tmp_path, monkeypatch):
    from midi_ddsp_webui import core
    import mido

    monkeypatch.setattr(core, "ROOT", tmp_path)
    monkeypatch.setattr(core, "UPLOAD_ROOT", tmp_path / "uploads")
    demo = tmp_path / "data/ddsp-test.mid"
    demo.parent.mkdir()
    midi = mido.MidiFile()
    track = midi.add_track()
    track.append(mido.Message("note_on", note=60, velocity=80))
    track.append(mido.Message("note_off", note=60, time=480))
    midi.save(demo)
    (item,) = core.scan_midi_files()
    assert item["note_count"] == 1 and not item["uploaded"]
    library = tmp_path / "data/midi/ddsp-test.mid"
    library.parent.mkdir()
    library.write_bytes(demo.read_bytes())
    (item,) = core.scan_midi_files()
    assert Path(item["path"]) == library.resolve()
    track.append(mido.Message("note_on", note=63, velocity=80))
    midi.save(library)
    assert len(core.scan_midi_files()) == 2


@pytest.mark.skipif(
    os.environ.get("CASE3_REQUIRE_BOARD_ASSETS") != "1"
    and not (ROOT / "models/.active-tier").exists(),
    reason="ignored board runtime assets are checked only in an explicit board-asset job",
)
def test_installed_ddsp_vst_feature_runtime_matches_the_manifest() -> None:
    from midi_ddsp_webui.core import OM_ROOT

    models = ROOT / "models"
    files = json.loads((models / "manifest.json").read_bytes())["files"]
    tiers = [OM_ROOT.name] if OM_ROOT.name in ("8T", "20T") else ["8T", "20T"]
    for tier in tiers:
        name = f"om/{tier}/ddsp_vst_feature_mixed_float16.om"
        (row,) = [item for item in files if item["path"] == name]
        assert row["tier"] == tier
        feature = models / name
        assert feature.stat().st_size == row["bytes"]
        assert hashlib.sha256(feature.read_bytes()).hexdigest() == row["sha256"]


@pytest.mark.parametrize("tier", ["8T", "20T"])
def test_runtime_manifest_covers_both_bundles_and_control_models(tier):
    rows = json.loads((ROOT / "models/manifest.json").read_bytes())["files"]
    names = [
        r["path"]
        for r in rows
        if r["role"] == "runtime"
        and r["path"].startswith(f"om/{tier}/")
        and r["path"].endswith(".om")
    ]
    assert sum("/piano_ddsp/" in name for name in names) == 4
    assert sum("/midi_ddsp/" in name for name in names) == 8
    assert f"om/{tier}/ddsp_vst_feature_mixed_float16.om" in names
    controls = {
        Path(name).stem.removesuffix("_mixed_float16")
        for name in names
        if name.endswith("_mixed_float16.om") and Path(name).name[0].isupper()
    }
    assert controls == {
        "Bassoon",
        "Clarinet",
        "Flute",
        "Melodica",
        "Saxophone",
        "Sitar",
        "Trombone",
        "Trumpet",
        "Tuba",
        "Violin",
        "Vowels",
    }


def test_frontend_switch_preserves_previous_bundle(tmp_path, monkeypatch):
    import base64
    import io
    import sys
    from tools import deploy_webui

    monkeypatch.chdir(tmp_path)
    current = tmp_path / "webui/dist"
    current.mkdir(parents=True)
    (current / "index.html").write_text("old")
    request = dict(
        root=str(tmp_path),
        revision="abc",
        check_only=False,
        files={
            "index.html": [
                hashlib.sha256(b"new").hexdigest(),
                base64.b64encode(b"new").decode(),
            ]
        },
    )
    import subprocess
    import ctypes

    monkeypatch.setattr(
        subprocess,
        "check_output",
        lambda cmd, **opts: "abc" if cmd[0] == "git" else b"",
    )
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: None)

    class Exchange:
        def renameat2(self, fd1, src, fd2, dst, flags):
            assert flags == 2
            old, new = Path(os.fsdecode(src)), Path(os.fsdecode(dst))
            temp = tmp_path / "saved"
            old.rename(temp)
            new.rename(old)
            temp.rename(new)
            return 0

    monkeypatch.setattr(ctypes, "CDLL", lambda *args, **kwargs: Exchange())
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(request)))
    deploy_webui.install()
    assert (current / "index.html").read_text() == "new"
    (original,) = (tmp_path / "docs/evidence").glob("*/dist/index.html")
    assert original.read_text() == "old"
    request["files"]["index.html"][0] = "invalid"
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(request)))
    with pytest.raises(SystemExit, match="SHA-256"):
        deploy_webui.install()
    assert (current / "index.html").read_text() == "new"


def test_requirements_keep_runtime_validation_without_export_stack() -> None:
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    requirement_lines = {
        line.split("=", 1)[0].split("<", 1)[0].split(">", 1)[0].strip().lower()
        for line in requirements
        if line.strip() and not line.lstrip().startswith("#")
    }
    assert "pytest" in requirement_lines
    for package in ("onnx", "onnxruntime"):
        line = next(item for item in requirements if item.startswith(package))
        assert 'platform_machine != "aarch64"' in line
    for package in (
        "tensorflow",
        "tf2onnx",
        "ddsp",
        "pretty_midi",
        "tflite",
        "flatbuffers",
        "pandas",
        "soundfile",
    ):
        assert package not in requirement_lines
