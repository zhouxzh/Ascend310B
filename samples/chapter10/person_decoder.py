"""对单类人员任务安全预筛。模型仍在 NPU 执行，保留原始先验框顺序。"""
from copy import copy


class PersonDecoder:
    def __init__(self, decoder):
        self.full = decoder

    def decode_batch(self, boxes, scores, **options):
        n = self.full.nboxes
        if (options.get("allowed_class_ids") != [1] or options.get("score_threshold", 0) <= .5
                or boxes.shape != (1, 4, n) or scores.shape != (1, 81, n)):
            return self.full.decode_batch(boxes, scores, **options)
        # 若人员 logit 低于背景，分母至少包含二者，人员概率不可能超过 0.5。
        keep = scores[0, 1] >= scores[0, 0]
        count = int(keep.sum())
        if not count:
            return []
        # 至少两列，保持原解码器按类别轴跨列求和的 FP32 运算顺序。
        if count == 1:
            keep[:2] = True
            count = int(keep.sum())
        # 子集中的偏移、分数与先验框必须使用同一个索引。
        subset = copy(self.full)
        subset.dboxes_xywh = self.full.dboxes_xywh[:, keep, :]
        subset.dboxes = self.full.dboxes[keep]
        subset.nboxes = count
        selected = scores[:, :, keep].copy(order="C").transpose(0, 2, 1)
        return subset.decode_batch(boxes[:, :, keep], selected,
                                   **options)


def make_lut():
    """用原始预处理生成 256 行 RGB 归一化表，保留 FP32 运算顺序。"""
    import numpy as np
    from ssdlite.backend_base import preprocess_frame, cv2
    ramp = np.repeat(np.arange(256, dtype=np.uint8)[:, None, None], 3, axis=2)
    table = np.ascontiguousarray(preprocess_frame(ramp, (256, 1))[0].transpose(1, 2, 0))

    # 单推理线程复用中间缓冲，返回值仍独占内存。
    buffers = {}

    def lookup(frame, input_hw):
        if frame.dtype != np.uint8 or frame.ndim != 3 or frame.shape[2] != 3:
            return preprocess_frame(frame, input_hw)
        shape = (*input_hw, 3)
        if "image" not in buffers or buffers["image"].shape != shape:
            buffers.update(image=np.empty(shape, np.uint8), rgb=np.empty(shape, np.uint8),
                           norm=np.empty(shape, np.float32))
        resized = cv2.resize(frame, input_hw[::-1], dst=buffers["image"], interpolation=cv2.INTER_LINEAR)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB, dst=buffers["rgb"])
        normalized = cv2.LUT(rgb, table, dst=buffers["norm"])
        return np.ascontiguousarray(normalized.transpose(2, 0, 1)[None])

    return lookup


def configure(backend, profile):
    if profile in ("optimized", "lut"):
        backend.ssd_decoder["decoder"] = PersonDecoder(backend.ssd_decoder["decoder"])
    if profile == "lut":
        if not hasattr(backend, "preprocess"):
            raise RuntimeError("请同步案例 2 的 backend_base.py 后再启用查表")
        backend.preprocess = make_lut()
