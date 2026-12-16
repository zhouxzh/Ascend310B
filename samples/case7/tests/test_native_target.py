"""不启动 ATC 或 ACL，检查两套模型的转换和登记表选择。"""
from unittest.mock import patch

import pytest

import prepare_models
from common import case_assets
from scripts import benchmark_case7, evaluate_coco_cn, run_mobileclip_precision_sweep


@pytest.mark.parametrize("tier,other", [("8T", "20T"), ("20T", "8T")])
def test_native_conversion_and_wrong_tier(tmp_path, monkeypatch, tier, other):
    monkeypatch.setenv("ASCEND_MODEL_TIER", tier)
    monkeypatch.setattr(case_assets, "detect_tier", lambda: tier)
    monkeypatch.setattr(prepare_models, "ROOT", tmp_path)
    monkeypatch.setattr(prepare_models, "OM_DIR", tmp_path / "models" / "om")
    soc = case_assets.SOC_BY_TIER[tier]
    with patch.object(prepare_models, "_selected", return_value=[]), patch.object(
        prepare_models, "convert"
    ) as convert:
        assert prepare_models.main(["convert", "--model", "all"]) == 0
        assert convert.call_args.args[1] == soc
        convert.reset_mock()
        assert prepare_models.main(["convert", "--model", "all", "--soc-version",
                                    case_assets.SOC_BY_TIER[other]]) == 1
        monkeypatch.setenv("ASCEND_MODEL_TIER", other)
        assert prepare_models.main(["convert", "--model", "all"]) == 1
        convert.assert_not_called()
    assert not list(tmp_path.iterdir())


def test_offline_target_never_probes_board(tmp_path, monkeypatch):
    monkeypatch.setenv("ASCEND_MODEL_TIER", "20T")
    monkeypatch.setattr(case_assets, "detect_tier", lambda: pytest.fail("board probe"))
    assert case_assets.native_target(tmp_path, dry_run=True) == ("20T", "Ascend310B1")
    wrong = tmp_path / "models" / "om" / "8T" / "experiment"
    with pytest.raises(ValueError, match="8T"):
        case_assets.native_target(tmp_path, "Ascend310B1", wrong, dry_run=True)


def test_benchmark_and_sweep_share_app_registry():
    for module in (benchmark_case7, evaluate_coco_cn, run_mobileclip_precision_sweep):
        assert module.parser().get_default("registry") == str(prepare_models.DEFAULT_REGISTRY)
    assert run_mobileclip_precision_sweep.parser().get_default("worker_registry") == str(
        prepare_models.DEFAULT_REGISTRY
    )
