"""用假对象检查模型构造失败时的资源所有权，不加载真实 ACL。"""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest


@pytest.mark.parametrize("case", [1, 2, 3, 6, 7, 8])
@pytest.mark.parametrize("output", [False, True])
@pytest.mark.parametrize("stage", ["create", "register"])
def test_partial_allocation(case, output, stage, monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / f"case{case}"))
    fake = MagicMock()
    fake.init.return_value = 0
    fake.rt.set_device.return_value = fake.rt.set_context.return_value = 0
    fake.rt.create_context.return_value = (3, 0)
    fake.rt.create_stream.return_value = (4, 0)
    fake.rt.malloc.side_effect = [(11, 0), (12, 0)]
    mdl = fake.mdl
    mdl.load_from_file.return_value = (0, 0)
    mdl.get_desc.return_value = 0
    mdl.get_num_inputs.return_value = mdl.get_num_outputs.return_value = 1
    for side, dims in (("input", [1, 3, 224, 224]), ("output", [1, 5])):
        getattr(mdl, f"get_{side}_data_type").return_value = 0
        getattr(mdl, f"get_{side}_dims").return_value = ({"dims": dims, "dimCount": len(dims)}, 0)
        getattr(mdl, f"get_{side}_size_by_index").return_value = int(np.prod(dims)) * 4
    prior = output and case != 3
    fake.create_data_buffer.side_effect = ([21] if prior else []) + [
        RuntimeError("create failed") if stage == "create" else 22
    ]
    mdl.add_dataset_buffer.side_effect = ([0] if prior else []) + [9]
    model = tmp_path / "ssd300.om"
    model.touch()
    with patch.dict(sys.modules, {"acl": fake, "cv2": MagicMock(), "utils.opencv_runtime": MagicMock()}):
        sys.modules.pop("config", None)
        if case == 1:
            from face_attendance import inference
            monkeypatch.setattr(inference, "acl", fake)
            make = lambda: inference.AscendModel(3, str(model))
        elif case == 2:
            from ssdlite import npu_backend
            monkeypatch.setattr(npu_backend, "acl", fake)
            make = lambda: npu_backend.NpuBackend(model, 0)
        elif case == 3:
            from pyacl_midi_ddsp import MidiDdspAclRunner, TensorSpec
            runner = SimpleNamespace(acl=fake, model_desc=1, input_dataset=2, output_dataset=3)
            shape = (1, 5) if output else (1, 3, 224, 224)
            spec = TensorSpec("test", shape, np.dtype("float32"))
            make = lambda: MidiDdspAclRunner._allocate_buffer(runner, 0, spec, not output)
        elif case == 6:
            from vision.scene_classifier import AscendModel
            make = lambda: AscendModel(SimpleNamespace(acl=fake, context=3), str(model))
        elif case == 7:
            from embedding_backend import AclModel
            make = lambda: AclModel(SimpleNamespace(acl=fake, activate=lambda: None), model)
        else:
            from hagrid_yolo.backends import acl_backend
            monkeypatch.setattr(acl_backend, "acl", fake)
            make = lambda: acl_backend.AclModel(model)
        with pytest.raises(Exception, match="create failed|add.*buffer"):
            make()
    assert sorted(c.args[0] for c in fake.rt.free.call_args_list) == ([11, 12] if prior else [11])
    expected = ([21] if prior else []) + ([22] if stage == "register" else [])
    assert sorted(c.args[0] for c in fake.destroy_data_buffer.call_args_list) == expected
    if case != 3:
        mdl.unload.assert_called_once_with(0)


def test_ssd_short_input_never_reaches_device(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "case2"))
    fake = MagicMock()
    with patch.dict(sys.modules, {"acl": fake, "utils.opencv_runtime": MagicMock()}):
        from ssdlite import npu_backend
        monkeypatch.setattr(npu_backend, "acl", fake)
        model = SimpleNamespace(input_buffers=[{"size": 64}])
        with pytest.raises(ValueError, match="input size"):
            npu_backend.NpuBackend._run_model(model, np.zeros(1, np.float32))
        fake.rt.memcpy.assert_not_called()
