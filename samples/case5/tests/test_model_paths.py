from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from time_frequency_dashboard.model import paths


@pytest.mark.parametrize("tier,soc", [("8T", "Ascend310B4"), ("20T", "Ascend310B1")])
def test_conversion_target_matches_runtime(tmp_path, monkeypatch, tier, soc):
    monkeypatch.setattr(paths, "CASE", tmp_path)
    monkeypatch.setattr(paths, "detect_tier", lambda: tier)
    monkeypatch.delenv("ASCEND_MODEL_TIER", raising=False)
    models = tmp_path / "models"
    models.mkdir()
    (models / ".active-tier").write_text(tier, encoding="ascii")
    assert paths.conversion_target() == (soc, models / "om" / tier)
    assert paths.conversion_target(soc)[1] == paths.runtime_dir()
    other = "8T" if tier == "20T" else "20T"
    with pytest.raises(ValueError, match="soc-version"):
        paths.conversion_target(paths.SOC[other])
    monkeypatch.setenv("ASCEND_MODEL_TIER", other)
    with pytest.raises(ValueError, match="download_models"):
        paths.conversion_target()

    monkeypatch.delenv("ASCEND_MODEL_TIER")
    with pytest.raises(ValueError, match="cannot write"):
        paths.conversion_target(output=models / "om" / other / "experiment")


def test_sdr_entry_points_follow_active_tier(tmp_path, monkeypatch):
    from time_frequency_dashboard import main, rtl_sdr_npu_inference
    from time_frequency_dashboard.rtl_sdr_service import RtlSdrRunConfig

    monkeypatch.setattr(paths, "CASE", tmp_path)
    monkeypatch.delenv("ASCEND_MODEL_TIER", raising=False)
    monkeypatch.setattr(sys, "argv", ["inference"])
    models = tmp_path / "models"
    models.mkdir()
    for tier in paths.SOC:
        (models / ".active-tier").write_text(tier, encoding="ascii")
        expected = models / "om" / tier / "torchsig"
        assert main.parse_args([]).sdr_models_dir == expected
        assert rtl_sdr_npu_inference.parse_args().models_dir == expected
        assert RtlSdrRunConfig().models_dir == expected
    assert RtlSdrRunConfig(models_dir=tmp_path).models_dir == tmp_path


def mock_conversion(module, monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "CASE", tmp_path)
    monkeypatch.setattr(paths, "detect_tier", lambda: "20T")
    monkeypatch.setenv("ASCEND_MODEL_TIER", "20T")
    monkeypatch.setattr(module, "shutil", SimpleNamespace(which=lambda _: "fake-atc"))
    monkeypatch.setattr(module, "cann_version", lambda: "test")

    def run(cmd, **kwargs):
        output = cmd[cmd.index("--output") + 1]
        if cmd[0] == sys.executable:
            Path(output).write_bytes(b"export")
        else:
            assert cmd[0] == "fake-atc"
            assert cmd[cmd.index("--soc_version") + 1] == paths.SOC[paths.detect_tier()]
            Path(output + ".om").write_bytes(b"compiled")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(module, "subprocess", SimpleNamespace(run=run))


def test_volk_shared_export_and_separate_om(tmp_path, monkeypatch):
    from time_frequency_dashboard.model import prepare_volk_benchmarks as prepare
    from time_frequency_dashboard.benchmark_volk_npu import load_model_provenance

    mock_conversion(prepare, monkeypatch, tmp_path)
    argv = ["prepare", "--kernels", "magnitude_squared", "--batch-sizes", "1"]
    monkeypatch.setattr(sys, "argv", argv + ["--skip-atc"])
    monkeypatch.setattr(paths, "detect_tier", lambda: pytest.fail("unexpected board probe"))
    assert prepare.main() == 0
    monkeypatch.setattr(sys, "argv", argv)
    for tier in paths.SOC:
        monkeypatch.setattr(paths, "detect_tier", lambda: tier)
        monkeypatch.setenv("ASCEND_MODEL_TIER", tier)
        assert prepare.main() == 0
        source, target = paths.volk_dirs()
        assert source == tmp_path / "models" / "onnx" / "volk"
        assert target == tmp_path / "models" / "om" / tier / "volk"
        onnx = next(source.glob("*.onnx"))
        om = target / (onnx.stem + ".om")
        assert load_model_provenance(om, onnx)["onnx_sha256"] == prepare.sha256(onnx)
        with pytest.raises(FileExistsError):
            prepare.main()
    onnx.write_bytes(b"changed")
    with pytest.raises(RuntimeError, match="ONNX SHA256"):
        load_model_provenance(om, onnx)
    assert paths.volk_dirs(tmp_path) == (tmp_path, tmp_path)


def test_candidate_keeps_dotted_name(tmp_path, monkeypatch):
    pytest.importorskip("onnx")
    from time_frequency_dashboard.model import compile_inference_candidate as compile_model

    mock_conversion(compile_model, monkeypatch, tmp_path)
    monkeypatch.setattr(compile_model, "onnx", SimpleNamespace(
        load=lambda _: None, checker=SimpleNamespace(check_model=lambda _: None)
    ))
    source = tmp_path / "test.v2.onnx"
    source.write_bytes(b"test")
    monkeypatch.setattr(sys, "argv", ["compile", "--onnx", str(source), "--input-shape", "1,3,32,32"])
    assert compile_model.main() == 0
    target = tmp_path / "models" / "om" / "20T" / "candidates"
    assert (target / "test.v2.om").is_file()
    assert (target / "test.v2.atc.json").is_file()
    with pytest.raises(FileExistsError):
        compile_model.main()
