import pytest

from time_frequency_dashboard.model import paths


@pytest.mark.parametrize("tier,soc", [("8T", "Ascend310B4"), ("20T", "Ascend310B1")])
def test_iq_target_matches_runtime(tmp_path, monkeypatch, tier, soc):
    monkeypatch.setattr(paths, "CASE", tmp_path)
    monkeypatch.setattr(paths, "detect_tier", lambda: tier)
    monkeypatch.delenv("ASCEND_MODEL_TIER", raising=False)
    models = tmp_path / "models"
    models.mkdir()
    (models / ".active-tier").write_text(tier, encoding="ascii")
    assert paths.iq_target() == (soc, models / "om" / tier)
    assert paths.iq_target(soc)[1] == paths.runtime_dir()
    other = "8T" if tier == "20T" else "20T"
    with pytest.raises(ValueError, match="soc-version"):
        paths.iq_target(paths.SOC[other])
    monkeypatch.setenv("ASCEND_MODEL_TIER", other)
    with pytest.raises(ValueError, match="download_models"):
        paths.iq_target()
