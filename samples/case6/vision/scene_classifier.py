"""
Case 6: Smart Car Perception — Ascend NPU scene classification with
CPU fallback.

Reuses the AscendResource / AscendModel pattern from case8.
Classifies driving scenes into 5 types with ResNet18.
"""

import os
import hashlib
import json
from pathlib import Path
from contextlib import ExitStack
from threading import Lock

import numpy as np

from config import (
    USE_EXPERIMENT,
    IMAGE_SIZE,
    IMAGENET_MEAN,
    IMAGENET_STD,
    NUM_SCENES,
    SCENE_CLASSES,
    NPU_DEVICE_ID,
    OM_MODEL_PATH,
    PTH_MODEL_PATH,
)


def head_status(path):
    """Trust training metadata only when it identifies the actual artifact."""
    artifact = Path(path)
    try:
        meta = json.loads(artifact.with_suffix(artifact.suffix + ".json").read_text(encoding="utf8"))
        if meta["sha256"] == hashlib.sha256(artifact.read_bytes()).hexdigest():
            if meta["head"] in ("random", "trained"):
                return meta["head"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return "unknown"


# ======================================================================
# AscendResource / AscendModel — same pattern as case1/case8
# ======================================================================

def _check_ret(ret, message):
    if isinstance(ret, tuple):
        ret = ret[-1]
    if ret != 0:
        raise RuntimeError(f"{message} failed ret={ret}")


class AscendResource:
    """Thin wrapper around acl.init / device / context / stream."""

    def __init__(self, device_id=NPU_DEVICE_ID):
        import acl

        self.acl = acl
        self.device_id = device_id
        self.context = None
        self.stream = None
        with ExitStack() as cleanup:
            self._init(cleanup)
            self._cleanup = cleanup.pop_all()

    def _init(self, cleanup):
        ret = self.acl.init()
        _check_ret(ret, "acl.init")
        cleanup.callback(self.acl.finalize)
        ret = self.acl.rt.set_device(self.device_id)
        _check_ret(ret, "acl.rt.set_device")
        cleanup.callback(self.acl.rt.reset_device, self.device_id)
        self.context, ret = self.acl.rt.create_context(self.device_id)
        _check_ret(ret, "acl.rt.create_context")
        cleanup.callback(self.acl.rt.destroy_context, self.context)
        self.stream, ret = self.acl.rt.create_stream()
        _check_ret(ret, "acl.rt.create_stream")

        cleanup.callback(self.acl.rt.destroy_stream, self.stream)

    def release(self):
        self._cleanup.close()


class AscendModel:
    """Load an .om model, manage device buffers, execute inference."""

    def __init__(self, ascend_res, model_path):
        self._res = ascend_res
        self._acl = ascend_res.acl
        self.model_path = model_path
        self.model_id = None
        self.desc = None
        self.input_dataset = None
        self.output_dataset = None
        self.input_buffers = []
        self.output_buffers = []
        with ExitStack() as cleanup:
            self._cleanup = cleanup
            self._load()
            self._cleanup = cleanup.pop_all()

    def _load(self):
        acl = self._acl
        _check_ret(acl.rt.set_context(self._res.context), "acl.rt.set_context")

        self.model_id, ret = acl.mdl.load_from_file(self.model_path)
        _check_ret(ret, f"acl.mdl.load_from_file {self.model_path}")

        self._cleanup.callback(acl.mdl.unload, self.model_id)
        self.desc = acl.mdl.create_desc()
        if self.desc is None:
            raise RuntimeError("acl.mdl.create_desc failed")
        self._cleanup.callback(acl.mdl.destroy_desc, self.desc)
        ret = acl.mdl.get_desc(self.desc, self.model_id)
        _check_ret(ret, "acl.mdl.get_desc")

        self._init_buffers()

    def _init_buffers(self):
        acl = self._acl

        mdl = acl.mdl
        if mdl.get_num_inputs(self.desc) != 1 or mdl.get_num_outputs(self.desc) != 1:
            raise RuntimeError("ResNet18 expects one input and one output")
        for side, expected, buffers in (
            ("input", (1, 3, IMAGE_SIZE, IMAGE_SIZE), self.input_buffers),
            ("output", (1, NUM_SCENES), self.output_buffers),
        ):
            size = getattr(mdl, f"get_{side}_size_by_index")(self.desc, 0)
            dtype = getattr(mdl, f"get_{side}_data_type")(self.desc, 0)
            dims, ret = getattr(mdl, f"get_{side}_dims")(self.desc, 0)
            _check_ret(ret, f"get_{side}_dims")
            shape = tuple(dims["dims"][:dims.get("dimCount", len(dims["dims"]))])
            if shape != expected or dtype != 0 or size != int(np.prod(expected)) * 4:
                raise RuntimeError(f"Expected float32 {side} {expected}, got {shape}, dtype={dtype}, bytes={size}")
            ptr, ret = acl.rt.malloc(size, 2)
            _check_ret(ret, f"acl.rt.malloc {side}")
            self._cleanup.callback(acl.rt.free, ptr)
            dataset = mdl.create_dataset()
            if dataset is None:
                raise RuntimeError(f"create_dataset failed for {side}")
            self._cleanup.callback(mdl.destroy_dataset, dataset)
            buf = acl.create_data_buffer(ptr, size)
            if buf is None:
                raise RuntimeError(f"create_data_buffer failed for {side}")
            self._cleanup.callback(acl.destroy_data_buffer, buf)
            _check_ret(mdl.add_dataset_buffer(dataset, buf), f"add_dataset_buffer {side}")
            setattr(self, f"{side}_dataset", dataset)
            buffers.append({"ptr": ptr, "size": size})

    def execute(self, input_data_list):
        """Copy host→device, run, copy device→host, return output bytes."""
        acl = self._acl
        _check_ret(acl.rt.set_context(self._res.context), "acl.rt.set_context")

        if len(input_data_list) != 1:
            raise ValueError("Expected one input tensor")
        for i, data in enumerate(input_data_list):
            if data.shape != (1, 3, IMAGE_SIZE, IMAGE_SIZE) or data.dtype != np.float32:
                raise ValueError("Invalid ResNet18 input shape or dtype")
            data = np.ascontiguousarray(data)
            ptr = acl.util.numpy_to_ptr(data)
            size = data.nbytes
            ret = acl.rt.memcpy(
                self.input_buffers[i]["ptr"],
                self.input_buffers[i]["size"],
                ptr, size, 1,
            )
            _check_ret(ret, "acl.rt.memcpy host->device")

        ret = acl.mdl.execute(self.model_id, self.input_dataset,
                              self.output_dataset)
        _check_ret(ret, "acl.mdl.execute")

        outputs = []
        for i in range(len(self.output_buffers)):
            size = self.output_buffers[i]["size"]
            host_data = np.zeros(size, dtype=np.byte)
            host_ptr = acl.util.numpy_to_ptr(host_data)
            ret = acl.rt.memcpy(
                host_ptr, size,
                self.output_buffers[i]["ptr"], size, 2,
            )
            _check_ret(ret, "acl.rt.memcpy device->host")
            outputs.append(host_data)
        return outputs

    def release(self):
        self._cleanup.close()


# ======================================================================
# SceneClassifier — NPU path + CPU fallback
# ======================================================================

class SceneClassifier:
    """ResNet18 driving-scene classifier (5 classes).

    Two backends:
      - NPU (Ascend 310B .om model) — requires Cann ACL
      - CPU (PyTorch) — automatic fallback when .om not found or acl not
        importable
    """

    def __init__(self):
        self._acl_resource = None
        self._om_model = None
        self._torch_model = None
        self.random_head = False
        self.head_status = "unknown"
        self.use_npu = False
        self._inference_lock = Lock()
        self._init_backend()

    def _init_backend(self):
        if os.path.exists(OM_MODEL_PATH):
            try:
                self._acl_resource = AscendResource(NPU_DEVICE_ID)
                self._om_model = AscendModel(self._acl_resource, OM_MODEL_PATH)
                self.use_npu = True
                self.head_status = head_status(OM_MODEL_PATH)
                self.random_head = self.head_status == "random"
                print("[SceneClassifier] Backend: NPU (Ascend 310B)")
                return
            except Exception as exc:
                print(f"[SceneClassifier] NPU init failed ({exc})")
                if self._acl_resource:
                    try:
                        self._acl_resource.release()
                    except Exception:
                        pass
                    self._acl_resource = None

                if USE_EXPERIMENT:
                    raise
        if USE_EXPERIMENT:
            raise FileNotFoundError(OM_MODEL_PATH)
        self._init_cpu_backend()
        print("[SceneClassifier] Backend: CPU (PyTorch ResNet18)")

    def _init_cpu_backend(self):
        import torch
        import torchvision.models as models

        has_checkpoint = os.path.isfile(PTH_MODEL_PATH)
        self.head_status = head_status(PTH_MODEL_PATH) if has_checkpoint else "random"
        self.random_head = self.head_status == "random"
        weights = None if has_checkpoint else models.ResNet18_Weights.IMAGENET1K_V1
        self._torch_model = models.resnet18(weights=weights)
        in_features = self._torch_model.fc.in_features
        self._torch_model.fc = torch.nn.Linear(in_features, NUM_SCENES)

        if not has_checkpoint:
            print("[SceneClassifier] 未加载 PTH，随机分类头仅用于演示")
        else:
            state = torch.load(PTH_MODEL_PATH, map_location="cpu", weights_only=True)
            self._torch_model.load_state_dict(state)
        self._torch_model.eval()

    # ------------------------------------------------------------------
    # Preprocessing
    # ------------------------------------------------------------------

    def preprocess(self, image_bgr):
        """Convert BGR numpy image (H,W,3) to normalized tensor
        (1,3,224,224)."""
        import cv2

        img = cv2.resize(image_bgr, (IMAGE_SIZE, IMAGE_SIZE))
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

        img = img.astype(np.float32) / 255.0

        mean = np.array(IMAGENET_MEAN, dtype=np.float32)
        std = np.array(IMAGENET_STD, dtype=np.float32)
        img = (img - mean) / std

        img = img.transpose(2, 0, 1)
        img = np.expand_dims(img, axis=0)
        return img.astype(np.float32)

    # ------------------------------------------------------------------
    # Classification
    # ------------------------------------------------------------------

    def classify(self, image_bgr):
        """Classify a driving scene image.

        Returns:
            dict with:
                class_id: int
                label_en: str
                label_cn: str
                advice: str
                confidence: float
                all_probs: list of (label_cn, prob) sorted descending
        """
        input_tensor = self.preprocess(image_bgr)

        if self.use_npu:
            with self._inference_lock:
                raw = self._om_model.execute([input_tensor])
            logits = np.frombuffer(raw[0], dtype=np.float32)
        else:
            import torch
            with torch.no_grad():
                tensor = torch.from_numpy(input_tensor)
                output = self._torch_model(tensor)
                logits = output.squeeze(0).numpy()

        if logits.shape != (NUM_SCENES,) or not np.isfinite(logits).all():
            raise RuntimeError("Expected five finite ResNet18 logits")

        # Softmax
        exp = np.exp(logits - np.max(logits))
        probs = exp / np.sum(exp)

        top_idx = int(np.argmax(probs))
        scene = SCENE_CLASSES[top_idx]

        all_probs = []
        for i in np.argsort(probs)[::-1]:
            s = SCENE_CLASSES[i]
            all_probs.append({
                "label_cn": s["cn"],
                "label_en": s["en"],
                "confidence": float(probs[i]),
            })

        return {
            "class_id": top_idx,
            "label_en": scene["en"],
            "label_cn": scene["cn"],
            "advice": scene["advice"],
            "confidence": float(probs[top_idx]),
            "all_probs": all_probs,
        }

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    def release(self):
        with self._inference_lock:
            try:
                if self._om_model:
                    self._om_model.release()
            finally:
                if self._acl_resource:
                    self._acl_resource.release()
