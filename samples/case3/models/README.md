# Model Artifacts

All runtime OM files are stored directly in one directory. They are not split
by board, precision, or test run:

```text
models/
|-- om/                     # 22 Control OMs, one Feature OM, and the MIDI-DDSP reverb IR
|-- conversion_logs/
|   |-- ddsp_vst/           # Ascend 8T ATC logs, summaries, and source hashes
|-- ddsp_vst/               # Published DDSP-VST ONNX/OM metadata
|-- midi_ddsp/              # Published MIDI-DDSP ONNX/OM bundles and references
|-- piano_ddsp/
|   |-- model-suite-v1.0.1/ # Pinned FP32 ONNX release, metadata, licenses
|   |-- references/         # Deterministic 10,000-frame NPZ/WAV fixtures
|   |-- bundles/            # Immutable Ascend310B4 FP32 OM bundles
|   `-- active-bundle.json  # Atomic rollback pointer
`-- manifests/
    `-- SHA256SUMS.txt       # Runtime OM hashes relative to models/
```

The canonical DDSP-VST OMs were generated on `ascend8t` for Ascend310B4 with
CANN 8.3.RC1. The same OMs were verified on the 20T board, so no second copy is
kept for that board. Historical compatibility and failed-conversion evidence
is retained under `docs/evidence/`, not in the runtime model directory.

The DDSP-VST Effect Feature runtime is
`om/ddsp_vst_feature_mixed_float16.om`, SHA256
`a1973830eca98111642dcb331e0a1a163f7a664d871e6d15f40fdc70f9b98db4`.
It was generated separately on `ascend8t` with CANN 8.0.0 for Ascend310B4.
The 1,000-frame board comparison passed with Feature p95 `10.207 ms`, combined
Feature+Control p95 `11.321 ms`, and maximum `f0_hz` error `0.141 Hz`.
The `force_fp16` candidate was rejected for large power-feature errors; only the
verified `mixed_float16` OM is listed in the runtime manifest.

Both DDSP-VST FP16 and `mixed_float16` files remain because DDSP-VST benchmark
and comparison tasks use both precision modes. MIDI-DDSP runtime components are
stored in origin stateful bundles under `models/midi_ddsp/bundles/`. The original
ONNX, TFLite, weights, and reference files are not duplicated in `models/om/`.

`models/om/midi_ddsp_reverb_ir.npz` contains the 20 checkpoint-derived,
48,000-sample MIDI-DDSP impulse responses. Its SHA256 is
`ecbc733bc9a17516dc00897e64eaae70114aa79ed97e2bbc59dedb334f356058`;
the Web service rejects playback if this runtime asset changes.

在完整教材源码中进入 `samples/case3`。[教材模型库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/main/case3)的下载文件清单由 `models/manifest.json` 管理。下载脚本复用 `samples/common/` 的统一下载器，默认使用 `hf-mirror.com`，按板卡选择算力并校验字节数和 SHA-256。

```bash
TIER=8T  # 20T 开发板改为 20T
python scripts/download_models.py --tier "$TIER"
python scripts/download_models.py --tier "$TIER" --check
```

Piano-DDSP 的验证记录随对应算力的模型一起准备。脚本按 `models/manifest.json` 中的 `path` 放置文件，并按各条目的字节数和 SHA-256 校验。DDSP-VST 的校验表由已验证的 OM 清单生成。

镜像不可用时，执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。`--check` 可离线复核。若同名文件校验失败，请保留原文件，查明原因后重新准备资产。
