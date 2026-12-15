# Case 5 model artifacts

`time_frequency_dashboard.model.prepare_models` creates the following
board-local files here:

- `generated/npu_dft_1ms_10000_20khz.onnx`
- `generated/npu_dft_1ms_10000_20khz.om`
- a metadata sidecar with model hashes, the DFT frequency contract and ATC
  command

The heterogeneous SDR study additionally creates board-local artifacts under
`generated/volk/` and `generated/inference/candidates/`. Each accepted
third-party inference manifest records source revision, upstream weight SHA256,
human-readable sampling convention, a structured versioned preprocessing
contract, ONNX/OM hashes, ATC command, CANN version and model/NPU admission
result. The v3 live manifest requires the executable preprocessing contract and
separates an OM window-budget pass from a short-run pipeline window check.
After an RTL-SDR capture run, `attach_pipeline_realtime_evidence` writes a sibling
v4 manifest that binds the JSONL report, CU8 capture, and source v3 manifest
SHA256 without rewriting the evidence-bound source manifest. `--verify-attached`
reopens and recomputes that short-run evidence. It is structurally validated
self-reported provenance, not signed hardware attestation.
When present, its separate continuous-pipeline result requires an operator-declared
connected RF input, at least 600 seconds of observation, no dropped batches, and
every post-capture batch within its fixed window budget.
Neither model weights nor generated ONNX/OM files are committed.

These generated model binaries are intentionally not committed. Run the script
on `ascend8t` after sourcing CANN and activating the existing `base` Conda
environment.

The DFT model builder uses NumPy for fixed Hann/DFT coefficients and constructs
the ONNX graph with the ONNX API. The model-preparation and runtime paths do not
use PyTorch, `torch_npu`, or `torch.onnx`.
