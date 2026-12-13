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
is retained under `reports/`, not in the runtime model directory.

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

在包含 `samples/download_case_models.py` 的教材源码中进入 `samples/case3`。[教材模型库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/d1e5ed882b5908bd5ebfe7048bc22b36fc66c910/cases/case03)固定到 `d1e5ed882b5908bd5ebfe7048bc22b36fc66c910`。在新版本目录中按板卡选择算力。仅检出单个案例时，请从同一源码提交一并取出下载脚本，保持相对路径。

```bash
TIER=8T  # 20T 开发板改为 20T
python ../download_case_models.py --case 3 --tier "$TIER" --output models
python ../download_case_models.py --case 3 --tier "$TIER" --output models --check
```

Piano-DDSP 的四份验证记录随对应算力的模型一起下载。脚本按清单中的 `runtime_path` 放置文件，并核对每份记录与模型包内的 SHA-256 是否一致。DDSP-VST 的校验表由已验证的 OM 清单生成。

脚本默认使用 HF Mirror。镜像不可用时，执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。脚本先核对清单摘要，再逐个核对字节数和 SHA-256。`--check` 可离线复核。若同名文件校验失败，请保留原目录，换用新的空目录。
