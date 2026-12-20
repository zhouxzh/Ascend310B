"""Fixed-shape, single-input OM inference through the board's PyACL binding."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import threading

import numpy as np


def _check(result, operation):
    status = result[-1] if isinstance(result, tuple) else result
    if status != 0:
        raise RuntimeError(f"{operation} failed, ret={status}")
    return result[0] if isinstance(result, tuple) else None


@dataclass
class _Tensor:
    shape: tuple[int, ...]
    dtype: np.dtype
    size: int
    pointer: int | None = None
    buffer: object = None


class PyAclModel:
    """Own model/context and reusable device buffers; return host-owned arrays."""

    _runtime_lock = threading.Lock()
    _runtime_refs: dict[int, dict] = {}

    def __init__(self, path: Path, device_id: int):
        import acl

        self.acl = acl
        self.device_id = device_id
        self.context = self.model_id = self.desc = None
        self.input_dataset = self.output_dataset = None
        self.inputs: list[_Tensor] = []
        self.outputs: list[_Tensor] = []
        self._runtime_key = None
        self._lock = threading.Lock()
        try:
            self._acquire_runtime()
            self.context = _check(acl.rt.create_context(device_id), "acl.rt.create_context")
            self.model_id = _check(acl.mdl.load_from_file(str(path)), "acl.mdl.load_from_file")
            self.desc = self._handle(acl.mdl.create_desc(), "acl.mdl.create_desc")
            _check(acl.mdl.get_desc(self.desc, self.model_id), "acl.mdl.get_desc")
            if acl.mdl.get_num_inputs(self.desc) != 1 or acl.mdl.get_num_outputs(self.desc) < 1:
                raise ValueError("Case5 requires one fixed-shape input and at least one output")
            self.input_dataset = self._handle(acl.mdl.create_dataset(), "acl.mdl.create_dataset input")
            self.output_dataset = self._handle(acl.mdl.create_dataset(), "acl.mdl.create_dataset output")
            self._allocate(True, self.input_dataset, self.inputs)
            self._allocate(False, self.output_dataset, self.outputs)
        except BaseException:
            self.close(suppress_errors=True)
            raise

    @staticmethod
    def _handle(value, operation):
        if value is None or value == 0:
            raise RuntimeError(f"{operation} returned an invalid handle")
        return value

    def _acquire_runtime(self):
        key = id(self.acl)
        with self._runtime_lock:
            state = self._runtime_refs.get(key)
            if state is None:
                status = self.acl.init()
                if status not in (0, 100002):
                    _check(status, "acl.init")
                state = {"count": 0, "owned": status == 0, "devices": set()}
                self._runtime_refs[key] = state
            state["count"] += 1
            self._runtime_key = key
            _check(self.acl.rt.set_device(self.device_id), "acl.rt.set_device")
            state["devices"].add(self.device_id)

    def _allocate(self, is_input: bool, dataset, tensors: list[_Tensor]):
        mdl = self.acl.mdl
        kind = "input" if is_input else "output"
        count = getattr(mdl, f"get_num_{kind}s")(self.desc)
        for index in range(count):
            dims = _check(getattr(mdl, f"get_{kind}_dims")(self.desc, index), f"get {kind} dims")
            shape = tuple(int(value) for value in dims["dims"][:dims["dimCount"]])
            if not shape or any(value <= 0 for value in shape):
                raise ValueError(f"Unsupported dynamic {kind} shape {shape}")
            dtype_code = getattr(mdl, f"get_{kind}_data_type")(self.desc, index)
            dtypes = {0: np.dtype(np.float32), 1: np.dtype(np.float16)}
            if dtype_code not in dtypes:
                raise ValueError(f"Unsupported {kind} dtype {dtype_code}")
            dtype = dtypes[dtype_code]
            size = int(getattr(mdl, f"get_{kind}_size_by_index")(self.desc, index))
            if size != int(np.prod(shape, dtype=np.int64)) * dtype.itemsize:
                raise ValueError(f"OM {kind} shape/dtype does not match allocated byte size")
            tensor = _Tensor(shape, dtype, size)
            tensors.append(tensor)
            tensor.pointer = _check(self.acl.rt.malloc(size, 0), f"alloc {kind}[{index}]")
            tensor.buffer = self._handle(self.acl.create_data_buffer(tensor.pointer, size), "acl.create_data_buffer")
            _check(mdl.add_dataset_buffer(dataset, tensor.buffer), "acl.mdl.add_dataset_buffer")

    @property
    def input_shape(self):
        return self.inputs[0].shape

    @property
    def output_shape(self):
        return self.outputs[0].shape

    def run(self, values: np.ndarray) -> list[np.ndarray]:
        with self._lock:
            if self.model_id is None:
                raise RuntimeError("OM model is closed")
            source = self.inputs[0]
            if values.shape != source.shape:
                raise ValueError(f"OM input shape {values.shape}, expected {source.shape}")
            values = np.ascontiguousarray(values, dtype=source.dtype)
            if not np.isfinite(values).all():
                raise ValueError("OM input contains non-finite values after dtype conversion")
            _check(self.acl.rt.set_context(self.context), "acl.rt.set_context")
            _check(self.acl.rt.memcpy(source.pointer, source.size, values.ctypes.data, values.nbytes, 1), "host_to_device")
            _check(self.acl.mdl.execute(self.model_id, self.input_dataset, self.output_dataset), "acl.mdl.execute")
            results = []
            for tensor in self.outputs:
                output = np.empty(tensor.shape, dtype=tensor.dtype)
                _check(self.acl.rt.memcpy(output.ctypes.data, output.nbytes, tensor.pointer, tensor.size, 2), "device_to_host")
                results.append(output.astype(np.float32, copy=False))
            return results

    def close(self, *, suppress_errors=False):
        errors = []

        def cleanup(operation, *args):
            try:
                _check(operation(*args), operation.__name__)
            except Exception as exc:
                errors.append(exc)

        with self._lock:
            if self.context is not None:
                cleanup(self.acl.rt.set_context, self.context)
            for dataset, tensors in ((self.input_dataset, self.inputs), (self.output_dataset, self.outputs)):
                for tensor in tensors:
                    if tensor.buffer is not None:
                        cleanup(self.acl.destroy_data_buffer, tensor.buffer)
                if dataset is not None:
                    cleanup(self.acl.mdl.destroy_dataset, dataset)
                for tensor in tensors:
                    if tensor.pointer is not None:
                        cleanup(self.acl.rt.free, tensor.pointer)
                tensors.clear()
            self.input_dataset = self.output_dataset = None
            if self.model_id is not None:
                cleanup(self.acl.mdl.unload, self.model_id)
                self.model_id = None
            if self.desc is not None:
                cleanup(self.acl.mdl.destroy_desc, self.desc)
                self.desc = None
            if self.context is not None:
                cleanup(self.acl.rt.destroy_context, self.context)
                self.context = None
            with self._runtime_lock:
                if self._runtime_key is not None:
                    state = self._runtime_refs[self._runtime_key]
                    state["count"] -= 1
                    if state["count"] == 0:
                        self._runtime_refs.pop(self._runtime_key)
                        if state["owned"]:
                            for device in state["devices"]:
                                cleanup(self.acl.rt.reset_device, device)
                            cleanup(self.acl.finalize)
                    self._runtime_key = None
        if errors and not suppress_errors:
            raise RuntimeError(f"ACL resource cleanup failed: {errors[0]}") from errors[0]
