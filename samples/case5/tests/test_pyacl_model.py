import ctypes
import sys
from types import ModuleType, SimpleNamespace

import numpy as np
import pytest

from time_frequency_dashboard.acl_model import PyAclModel


@pytest.fixture
def fake_acl(monkeypatch):
    allocations = {}
    events = []

    def malloc(size, policy):
        storage = ctypes.create_string_buffer(size)
        pointer = ctypes.addressof(storage)
        allocations[pointer] = storage
        return pointer, 0

    def free(pointer):
        del allocations[pointer]
        return 0

    def memcpy(dst, max_size, src, size, direction):
        assert size <= max_size
        ctypes.memmove(dst, src, size)
        events.append(direction)
        return 0

    def add_buffer(dataset, buffer):
        dataset.append(buffer)
        return dataset, 0

    def execute(model, inputs, outputs):
        source = np.frombuffer(allocations[inputs[0]], dtype=np.float32)
        doubled = source * 2
        total = np.asarray([source.sum()], dtype=np.float16)
        ctypes.memmove(outputs[0], doubled.ctypes.data, 8)
        ctypes.memmove(outputs[1], total.ctypes.data, 2)
        return 0

    def record(name):
        def call(*args):
            events.append(name)
            return 0
        return call

    acl = ModuleType("acl")
    acl.__dict__.update(
        init=record("init"), finalize=record("finalize"),
        rt=SimpleNamespace(set_device=record("set_device"), reset_device=record("reset"),
                           create_context=lambda _: (1, 0), set_context=record("context"),
                           destroy_context=record("destroy_context"), malloc=malloc, free=free, memcpy=memcpy),
        mdl=SimpleNamespace(load_from_file=lambda _: (0, 0), unload=record("unload"),
                            create_desc=lambda: object(), get_desc=lambda *_: 0, destroy_desc=record("destroy_desc"),
                            create_dataset=list, destroy_dataset=record("destroy_dataset"),
                            get_num_inputs=lambda _: 1, get_num_outputs=lambda _: 2,
                            get_input_dims=lambda *_: ({"dimCount": 2, "dims": [1, 2]}, 0),
                            get_output_dims=lambda _, i: ({"dimCount": 2, "dims": [1, 2 if i == 0 else 1]}, 0),
                            get_input_data_type=lambda *_: 0, get_output_data_type=lambda _, i: i,
                            get_input_size_by_index=lambda *_: 8, get_output_size_by_index=lambda _, i: 8 if i == 0 else 2,
                            add_dataset_buffer=add_buffer, execute=execute),
        create_data_buffer=lambda p, _: p, destroy_data_buffer=record("destroy_buffer"),
    )
    monkeypatch.setitem(sys.modules, "acl", acl)
    return acl, allocations, events


def test_fixed_shape_multi_output_and_buffer_reuse(fake_acl, tmp_path):
    _, allocations, events = fake_acl
    model = PyAclModel(tmp_path / "model.om", 0)
    try:
        pointers = set(allocations)
        first = model.run(np.asarray([[2, 3]], dtype=np.float32))
        second = model.run(np.asarray([[4, 5]], dtype=np.float32))
        np.testing.assert_array_equal(first[0], [[4, 6]])
        np.testing.assert_array_equal(first[1], [[5]])
        np.testing.assert_array_equal(second[1], [[9]])
        assert first[1].dtype == np.float32
        assert set(allocations) == pointers
        with pytest.raises(ValueError, match="input shape"):
            model.run(np.zeros((2, 1), dtype=np.float32))
        assert events.count(1) == 2 and events.count(2) == 4
    finally:
        model.close()
    model.close()
    assert not allocations
    assert events.count("finalize") == 1


def test_partial_allocation_failure_releases_first_buffer(fake_acl, tmp_path):
    acl, allocations, events = fake_acl
    original = acl.mdl.add_dataset_buffer

    def fail_on_output(dataset, buffer):
        if len(allocations) == 2:
            return dataset, 123
        return original(dataset, buffer)

    acl.mdl.add_dataset_buffer = fail_on_output
    with pytest.raises(RuntimeError, match="add_dataset_buffer"):
        PyAclModel(tmp_path / "model.om", 0)
    assert not allocations
    assert events.count("finalize") == 1
