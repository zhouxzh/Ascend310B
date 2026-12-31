from __future__ import annotations

from contextlib import ExitStack

import numpy as np

ACL_MEM_MALLOC_HUGE_FIRST = 0
ACL_MEMCPY_HOST_TO_DEVICE = 1
ACL_MEMCPY_DEVICE_TO_HOST = 2
acl = None


class OnnxCpuRunner:
    def __init__(self, model_path: str):
        import onnxruntime as ort

        self.session = ort.InferenceSession(
            str(model_path),
            ort.SessionOptions(),
            providers=["CPUExecutionProvider"],
        )
        self.input_name = self.session.get_inputs()[0].name

    def infer(self, image_batch):
        return self.session.run(["boxes", "scores"], {self.input_name: image_batch})


def _ret_code(result):
    if isinstance(result, tuple):
        result = result[-1]
    if not isinstance(result, int):
        raise RuntimeError(f"ACL call returned non-integer status: {result}")
    return result


def _check_ret(ret, msg):
    ret = _ret_code(ret)
    if ret != 0:
        recent_error = ""
        if acl is not None and hasattr(acl, "get_recent_err_msg"):
            recent_error = f", recent_error={acl.get_recent_err_msg()}"
        raise RuntimeError(f"{msg} failed, ret={ret}{recent_error}")
    return ret


class AclSession:
    """Keep the ACL device context alive across sequential model loads."""

    def __init__(self, device_id: int):
        self.device_id = device_id
        self.context = None
        self._resources = ExitStack()

    def __enter__(self):
        global acl
        if acl is None:
            import acl as acl_module

            acl = acl_module

        with ExitStack() as resources:
            ret = acl.init()
            if ret == 0:
                resources.callback(acl.finalize)
            elif ret != 100002:
                _check_ret(ret, "acl.init")
            _check_ret(acl.rt.set_device(self.device_id), "acl.rt.set_device")
            resources.callback(acl.rt.reset_device, self.device_id)
            context, ret = acl.rt.create_context(self.device_id)
            _check_ret(ret, "acl.rt.create_context")
            resources.callback(acl.rt.destroy_context, context)
            self.context = context
            self._resources = resources.pop_all()
        return self

    def __exit__(self, exc_type, exc, traceback):
        try:
            self._resources.close()
        finally:
            self.context = None


class AclNpuRunner:
    def __init__(self, model_path: str, device_id: int = 0, *, session: AclSession | None = None):
        self.model_path = model_path
        self.model_id = None
        self.model_desc = None
        self.input_dataset = None
        self.output_dataset = None
        self.input_buffers = []
        self.output_buffers = []
        self.output_shapes = []
        self._resources = ExitStack()
        try:
            if session is None:
                self._resources.enter_context(AclSession(device_id))
            elif session.context is None or session.device_id != device_id:
                raise ValueError("The supplied ACL session must be active on the requested device")
            else:
                _check_ret(acl.rt.set_context(session.context), "acl.rt.set_context")
            self._load_model()
            self._prepare_io_buffers()
        except BaseException:
            self.release()
            raise

    def _load_model(self):
        self.model_id, ret = acl.mdl.load_from_file(self.model_path)
        _check_ret(ret, "acl.mdl.load_from_file")
        self._resources.callback(acl.mdl.unload, self.model_id)

        self.model_desc = acl.mdl.create_desc()
        if not self.model_desc:
            raise RuntimeError("acl.mdl.create_desc failed")
        self._resources.callback(acl.mdl.destroy_desc, self.model_desc)
        ret = acl.mdl.get_desc(self.model_desc, self.model_id)
        _check_ret(ret, "acl.mdl.get_desc")

    def _get_output_shape(self, output_idx):
        dims_info, ret = acl.mdl.get_output_dims(self.model_desc, output_idx)
        if ret != 0:
            return None

        dim_count = dims_info.get("dimCount", 0)
        dims = dims_info.get("dims", [])
        if dim_count <= 0 or not dims:
            return None

        shape = tuple(int(x) for x in dims[:dim_count])
        if np.prod(shape) <= 0:
            return None
        return shape

    def _prepare_io_buffers(self):
        input_num = acl.mdl.get_num_inputs(self.model_desc)
        output_num = acl.mdl.get_num_outputs(self.model_desc)
        if input_num != 1 or output_num != 2:
            raise ValueError(f"SSDLite requires one input and two outputs, got {input_num} and {output_num}")

        self.input_dataset = self._create_dataset()
        self.output_dataset = self._create_dataset()
        input_size = acl.mdl.get_input_size_by_index(self.model_desc, 0)
        self.input_buffers.append(self._add_buffer(self.input_dataset, input_size, "input[0]"))
        for idx in range(output_num):
            output_size = acl.mdl.get_output_size_by_index(self.model_desc, idx)
            self.output_buffers.append(self._add_buffer(self.output_dataset, output_size, f"output[{idx}]"))
            self.output_shapes.append(self._get_output_shape(idx))

    def _create_dataset(self):
        dataset = acl.mdl.create_dataset()
        if not dataset:
            raise RuntimeError("acl.mdl.create_dataset failed")
        self._resources.callback(acl.mdl.destroy_dataset, dataset)
        return dataset

    def _add_buffer(self, dataset, size: int, name: str):
        ptr, ret = acl.rt.malloc(size, ACL_MEM_MALLOC_HUGE_FIRST)
        _check_ret(ret, f"acl.rt.malloc {name}")
        self._resources.callback(acl.rt.free, ptr)
        buffer = acl.create_data_buffer(ptr, size)
        if not buffer:
            raise RuntimeError(f"acl.create_data_buffer {name} failed")
        self._resources.callback(acl.destroy_data_buffer, buffer)
        _check_ret(acl.mdl.add_dataset_buffer(dataset, buffer), f"acl.mdl.add_dataset_buffer {name}")
        return {"ptr": ptr, "size": size}

    def infer(self, input_np):
        if not isinstance(input_np, np.ndarray):
            raise TypeError("input_np must be numpy.ndarray")

        input_np = np.ascontiguousarray(input_np.astype(np.float32, copy=False))
        input_bytes = input_np.tobytes()

        first_input = self.input_buffers[0]
        if len(input_bytes) != first_input["size"]:
            raise ValueError(f"Input bytes {len(input_bytes)} differ from model input size {first_input['size']}")

        host_in_ptr = acl.util.bytes_to_ptr(input_bytes)
        ret = acl.rt.memcpy(
            first_input["ptr"],
            first_input["size"],
            host_in_ptr,
            len(input_bytes),
            ACL_MEMCPY_HOST_TO_DEVICE,
        )
        _check_ret(ret, "acl.rt.memcpy host_to_device")

        ret = acl.mdl.execute(self.model_id, self.input_dataset, self.output_dataset)
        _check_ret(ret, "acl.mdl.execute")

        outputs = []
        for idx, out in enumerate(self.output_buffers):
            host_ptr, ret = acl.rt.malloc_host(out["size"])
            _check_ret(ret, f"acl.rt.malloc_host output[{idx}]")
            try:
                ret = acl.rt.memcpy(
                    host_ptr,
                    out["size"],
                    out["ptr"],
                    out["size"],
                    ACL_MEMCPY_DEVICE_TO_HOST,
                )
                _check_ret(ret, f"acl.rt.memcpy device_to_host output[{idx}]")

                output_bytes = acl.util.ptr_to_bytes(host_ptr, out["size"])
                tensor = np.frombuffer(output_bytes, dtype=np.float32).copy()
                shape = self.output_shapes[idx]
                if shape is not None and int(np.prod(shape)) == tensor.size:
                    tensor = tensor.reshape(shape)
                outputs.append(tensor)
            finally:
                acl.rt.free_host(host_ptr)

        return outputs

    def release(self):
        self._resources.close()
