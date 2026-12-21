"""ESANet RGB-D inference and fixed-input latency benchmark on Ascend 310B.

This is an experiment helper for the case6 ESANet ATC candidate. It loads the
OM once, sends two float32 inputs (rgb and depth), checks the output against the
export-side PyTorch golden tensor, then measures repeated fixed-input latency.

Run with the board's unified ``ascend`` conda environment and CANN sourced.
No camera, ROS graph or chassis interface is opened by this script.
"""

import argparse
import hashlib
import json
import os
import time
from contextlib import ExitStack
from pathlib import Path

import numpy as np


NP_DTYPE = {
    0: np.float32,
    1: np.float16,
    2: np.int8,
    3: np.int32,
    4: np.uint8,
    6: np.int16,
    7: np.uint16,
    8: np.uint32,
    9: np.int64,
    10: np.uint64,
    11: np.float64,
    12: np.bool_,
}


def _ret(value):
    return value[-1] if isinstance(value, tuple) else value


def check(ret, message):
    code = _ret(ret)
    if code != 0:
        raise RuntimeError(f"{message} failed ret={code}")


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def decode_name(value):
    if isinstance(value, tuple):
        value = value[0]
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value)


def read_dims(acl, desc, side, index):
    getter = getattr(acl.mdl, f"get_{side}_dims")
    value, ret = getter(desc, index)
    check(ret, f"get_{side}_dims {index}")
    if isinstance(value, dict):
        return [int(item) for item in value.get("dims", [])]
    if isinstance(value, (list, tuple)):
        return [int(item) for item in value]
    raise RuntimeError(f"cannot parse {side} dims for index {index}: {value!r}")


class AclModel:
    def __init__(self, om_path, device_id=0, reuse_host_outputs=False):
        import acl

        self.acl = acl
        self.om_path = str(om_path)
        self.device_id = device_id
        self._resources = ExitStack()
        self.inputs = []
        self.outputs = []
        # Serialized streaming callers may reuse output storage after consuming
        # the previous result. Benchmark and evaluation callers retain copies.
        self.reuse_host_outputs = reuse_host_outputs
        try:
            check(acl.init(), "acl.init")
            self._resources.callback(acl.finalize)
            check(acl.rt.set_device(device_id), "acl.rt.set_device")
            self._resources.callback(acl.rt.reset_device, device_id)
            self.context, ret = acl.rt.create_context(device_id)
            check(ret, "acl.rt.create_context")
            self._resources.callback(acl.rt.destroy_context, self.context)
            self.stream, ret = acl.rt.create_stream()
            check(ret, "acl.rt.create_stream")
            self._resources.callback(acl.rt.destroy_stream, self.stream)
            check(acl.rt.set_context(self.context), "acl.rt.set_context")
            self.model_id, ret = acl.mdl.load_from_file(self.om_path)
            check(ret, f"acl.mdl.load_from_file {self.om_path}")
            self._resources.callback(acl.mdl.unload, self.model_id)
            self.desc = acl.mdl.create_desc()
            if self.desc is None:
                raise RuntimeError("acl.mdl.create_desc failed")
            self._resources.callback(acl.mdl.destroy_desc, self.desc)
            check(acl.mdl.get_desc(self.desc, self.model_id), "acl.mdl.get_desc")
            self._init_io()
        except BaseException:
            self.release()
            raise

    def _init_io(self):
        acl = self.acl
        for side, store in (("input", self.inputs), ("output", self.outputs)):
            count = getattr(acl.mdl, f"get_num_{side}s")(self.desc)
            for index in range(count):
                size = getattr(acl.mdl, f"get_{side}_size_by_index")(self.desc, index)
                dtype_code = getattr(acl.mdl, f"get_{side}_data_type")(self.desc, index)
                shape = read_dims(acl, self.desc, side, index)
                name = decode_name(getattr(acl.mdl, f"get_{side}_name_by_index")(self.desc, index))
                np_dtype = NP_DTYPE.get(dtype_code)
                if np_dtype is None:
                    raise RuntimeError(f"unsupported {side} dtype code {dtype_code} for {name}")
                if int(np.prod(shape)) * np.dtype(np_dtype).itemsize != size:
                    raise RuntimeError(f"{side} size mismatch for {name}: shape={shape} bytes={size} dtype={dtype_code}")
                buffer_ptr, ret = acl.rt.malloc(size, 2)
                check(ret, f"acl.rt.malloc {side} {name}")
                self._resources.callback(acl.rt.free, buffer_ptr)
                info = {
                    "name": name,
                    "shape": shape,
                    "dtype_code": dtype_code,
                    "dtype": np.dtype(np_dtype).name,
                    "bytes": size,
                    "np_dtype": np_dtype,
                    "ptr": buffer_ptr,
                }
                store.append(info)
        self.input_dataset = acl.mdl.create_dataset()
        if self.input_dataset is None:
            raise RuntimeError("create input dataset failed")
        self._resources.callback(acl.mdl.destroy_dataset, self.input_dataset)
        self.output_dataset = acl.mdl.create_dataset()
        if self.output_dataset is None:
            raise RuntimeError("create output dataset failed")
        self._resources.callback(acl.mdl.destroy_dataset, self.output_dataset)
        for side, store, dataset in (
            ("input", self.inputs, self.input_dataset),
            ("output", self.outputs, self.output_dataset),
        ):
            for info in store:
                buffer = acl.create_data_buffer(info["ptr"], info["bytes"])
                if buffer is None:
                    raise RuntimeError(f"create data buffer failed for {side} {info['name']}")
                self._resources.callback(acl.destroy_data_buffer, buffer)
                check(acl.mdl.add_dataset_buffer(dataset, buffer), f"add_dataset_buffer {side} {info['name']}")
                info["data_buffer"] = buffer

    def description(self):
        return {
            "inputs": [{key: item[key] for key in ("name", "shape", "dtype", "dtype_code", "bytes")} for item in self.inputs],
            "outputs": [{key: item[key] for key in ("name", "shape", "dtype", "dtype_code", "bytes")} for item in self.outputs],
        }

    def _copy_inputs(self, arrays):
        acl = self.acl
        for info in self.inputs:
            key = info["name"] if info["name"] in arrays else info["name"].lower()
            if key not in arrays:
                raise RuntimeError(f"missing input array for {info['name']}; got {list(arrays)}")
            array = np.ascontiguousarray(arrays[key], dtype=info["np_dtype"])
            if list(array.shape) != info["shape"]:
                raise RuntimeError(f"input {info['name']} shape {array.shape} != OM {info['shape']}")
            if array.nbytes != info["bytes"]:
                raise RuntimeError(f"input {info['name']} bytes {array.nbytes} != OM {info['bytes']}")
            pointer = acl.util.numpy_to_ptr(array)
            check(acl.rt.memcpy(info["ptr"], info["bytes"], pointer, array.nbytes, 1), f"memcpy H2D {info['name']}")

    def _execute(self):
        check(self.acl.mdl.execute(self.model_id, self.input_dataset, self.output_dataset), "acl.mdl.execute")
        check(self.acl.rt.synchronize_stream(self.stream), "acl.rt.synchronize_stream")

    def _read_outputs(self):
        acl = self.acl
        outputs = []
        for info in self.outputs:
            host = info.get("host_output") if self.reuse_host_outputs else None
            if host is None:
                host = np.empty(info["shape"], dtype=info["np_dtype"])
                if self.reuse_host_outputs:
                    info["host_output"] = host
            pointer = acl.util.numpy_to_ptr(host)
            check(acl.rt.memcpy(pointer, info["bytes"], info["ptr"], info["bytes"], 2), f"memcpy D2H {info['name']}")
            outputs.append(host)
        return outputs

    def infer(self, arrays):
        self._copy_inputs(arrays)
        self._execute()
        return self._read_outputs()

    def preload(self, arrays):
        self._copy_inputs(arrays)

    def execute_loaded(self):
        self._execute()

    def release(self):
        try:
            self._resources.close()
        except Exception:
            pass


def percentiles(samples):
    values = np.asarray(samples, dtype=np.float64)
    return {
        "count": int(values.size),
        "mean_ms": round(float(np.mean(values)), 3),
        "min_ms": round(float(np.min(values)), 3),
        "p50_ms": round(float(np.percentile(values, 50)), 3),
        "p95_ms": round(float(np.percentile(values, 95)), 3),
        "p99_ms": round(float(np.percentile(values, 99)), 3),
        "max_ms": round(float(np.max(values)), 3),
        "stdev_ms": round(float(np.std(values, ddof=1)) if values.size > 1 else 0.0, 3),
        "throughput_fps_mean": round(float(1000.0 / np.mean(values)), 2),
    }


def timed_run(model, arrays, warmup, loops):
    for _ in range(warmup):
        model.infer(arrays)
    samples = []
    for _ in range(loops):
        started = time.perf_counter()
        model.infer(arrays)
        samples.append((time.perf_counter() - started) * 1000.0)
    return samples


def timed_execute(model, arrays, warmup, loops):
    model.preload(arrays)
    for _ in range(warmup):
        model.execute_loaded()
    samples = []
    for _ in range(loops):
        started = time.perf_counter()
        model.execute_loaded()
        samples.append((time.perf_counter() - started) * 1000.0)
    return samples


def main():
    case_dir = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("--om", default=str(case_dir / "models/om/8T/esanet_nyuv2_320x160.om"))
    parser.add_argument("--inputs", default=str(case_dir / "docs/evidence/8T/npu/esanet/esanet_nyuv2_320x160_inputs.npz"))
    parser.add_argument("--report", default=str(case_dir / "docs/evidence/8T/npu/esanet/esanet_npu_bench_320x160.json"))
    parser.add_argument("--npu-output", default=str(case_dir / "docs/evidence/8T/npu/esanet/esanet_npu_output_320x160.npy"))
    parser.add_argument("--warmup", type=int, default=20)
    parser.add_argument("--loops", type=int, default=200)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--smoke-only", action="store_true")
    parser.add_argument("--no-execute-only", action="store_true")
    parser.add_argument("--device-id", type=int, default=0)
    args = parser.parse_args()

    payload = np.load(args.inputs)
    arrays = {"rgb": np.asarray(payload["rgb"], dtype=np.float32), "depth": np.asarray(payload["depth"], dtype=np.float32)}
    golden = np.asarray(payload["logits"], dtype=np.float32)
    started_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    model = AclModel(args.om, args.device_id)
    try:
        description = model.description()
        infer_start = time.perf_counter()
        outputs = model.infer(arrays)
        first_infer_ms = (time.perf_counter() - infer_start) * 1000.0
        actual = outputs[0].astype(np.float32, copy=False)
        if actual.shape != golden.shape:
            raise RuntimeError(f"NPU output shape {actual.shape} != golden {golden.shape}")
        difference = actual - golden
        absolute = np.abs(difference)
        golden_norm = float(np.linalg.norm(golden.astype(np.float64).ravel()))
        actual_norm = float(np.linalg.norm(actual.astype(np.float64).ravel()))
        cosine = float(np.dot(golden.astype(np.float64).ravel(), actual.astype(np.float64).ravel()) / (golden_norm * actual_norm)) if golden_norm and actual_norm else None
        np.save(args.npu_output, actual)
        comparison = {
            "golden_shape": list(golden.shape),
            "actual_shape": list(actual.shape),
            "max_abs_diff": round(float(np.max(absolute)), 6),
            "mean_abs_diff": round(float(np.mean(absolute)), 6),
            "cosine_similarity": round(cosine, 8) if cosine is not None else None,
            "argmax_agreement": round(float(np.mean(np.argmax(actual, axis=1) == np.argmax(golden, axis=1))), 6),
            "golden_mean_abs": round(float(np.mean(np.abs(golden))), 6),
            "actual_mean_abs": round(float(np.mean(np.abs(actual))), 6),
            "actual_finite": bool(np.all(np.isfinite(actual))),
            "actual_min": round(float(np.min(actual)), 6),
            "actual_max": round(float(np.max(actual)), 6),
        }
        report = {
            "schema": 1,
            "model": "ESANet-R34-NBt1D (NYUv2, 40 classes)",
            "started_at": started_at,
            "device_id": args.device_id,
            "om_path": args.om,
            "om_bytes": os.path.getsize(args.om),
            "om_sha256": sha256(args.om),
            "inputs_path": args.inputs,
            "inputs_sha256": sha256(args.inputs),
            "description": description,
            "first_inference_ms": round(first_infer_ms, 3),
            "comparison_to_pytorch_golden": comparison,
            "npu_output_path": args.npu_output,
            "npu_output_sha256": sha256(args.npu_output),
            "benchmark": {"note": "fixed random input; not a dataset accuracy or camera pipeline measurement", "warmup": args.warmup, "loops_per_repeat": args.loops, "repeats": args.repeats},
        }
        if not args.smoke_only:
            e2e_repeats = []
            execute_repeats = []
            for repeat in range(args.repeats):
                e2e_samples = timed_run(model, arrays, args.warmup, args.loops)
                e2e_repeats.append(percentiles(e2e_samples))
                if not args.no_execute_only:
                    execute_samples = timed_execute(model, arrays, args.warmup, args.loops)
                    execute_repeats.append(percentiles(execute_samples))
                print(json.dumps({"repeat": repeat + 1, "e2e": e2e_repeats[-1], "execute": execute_repeats[-1] if execute_repeats else None}), flush=True)
            all_e2e = [value for group in e2e_repeats for value in [group["mean_ms"]]]
            report["benchmark"]["e2e_h2d_execute_d2h"] = e2e_repeats
            report["benchmark"]["execute_only"] = execute_repeats
            report["benchmark"]["e2e_mean_of_repeats_ms"] = round(float(np.mean(all_e2e)), 3)
            if execute_repeats:
                report["benchmark"]["execute_mean_of_repeats_ms"] = round(float(np.mean([group["mean_ms"] for group in execute_repeats])), 3)
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        with open(args.report, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
        print(json.dumps({"ok": True, "report": args.report, "comparison": comparison, "first_inference_ms": report["first_inference_ms"], "benchmark": report.get("benchmark")}, ensure_ascii=False))
    finally:
        model.release()


if __name__ == "__main__":
    main()
