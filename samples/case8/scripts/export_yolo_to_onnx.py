import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path


def restart_without_system_cuda_ld_library_path():
    ld_library_path = os.environ.get("LD_LIBRARY_PATH")
    if not ld_library_path:
        return
    paths = [
        path
        for path in ld_library_path.split(":")
        if path and not path.startswith("/usr/local/cuda")
    ]
    cleaned = ":".join(paths)
    if cleaned == ld_library_path:
        return
    os.environ["LD_LIBRARY_PATH"] = cleaned
    os.environ["HAGRID_CLEANED_LD_LIBRARY_PATH"] = "1"
    os.execv(sys.executable, [sys.executable, *sys.argv])


if os.environ.get("HAGRID_CLEANED_LD_LIBRARY_PATH") != "1":
    restart_without_system_cuda_ld_library_path()


def parse_args():
    parser = argparse.ArgumentParser(description="Export HaGRID YOLO weights to ONNX for Ascend conversion.")
    parser.add_argument(
        "-w",
        "--weights",
        required=True,
        type=Path,
        help="Path to YOLO .pt weights.",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        required=True,
        type=Path,
        help="New directory for ONNX, labels and metadata. Must not exist.",
    )
    parser.add_argument(
        "--imgsz",
        default=640,
        type=int,
        help="Static square input size for export.",
    )
    parser.add_argument(
        "--batch",
        default=1,
        type=int,
        help="Static batch size for export.",
    )
    parser.add_argument(
        "--opset",
        default=13,
        type=int,
        help="ONNX opset. Start with 13 for Ascend ATC; try 17 if export/conversion needs it.",
    )
    parser.add_argument(
        "--device",
        default="cpu",
        type=str,
        help="Export device. CPU is recommended for reproducible ONNX export.",
    )
    parser.add_argument(
        "--dynamic",
        action="store_true",
        help="Export dynamic shapes. Static shape is recommended for Ascend 310B.",
    )
    parser.add_argument(
        "--simplify",
        action="store_true",
        help="Ask Ultralytics to simplify the ONNX graph.",
    )
    parser.add_argument(
        "--half",
        action="store_true",
        help="Export FP16 ONNX. For Ascend, FP32 ONNX plus ATC precision settings is usually safer.",
    )
    parser.add_argument(
        "--skip-check",
        action="store_true",
        help="Skip ONNX checker validation.",
    )
    return parser.parse_args()


def sorted_names(names):
    if isinstance(names, dict):
        return [names[index] for index in sorted(names)]
    return list(names)


def write_labels(output_dir, stem, names):
    labels_path = output_dir / f"{stem}_labels.txt"
    labels_path.write_text("\n".join(names) + "\n", encoding="utf-8")
    return labels_path


def get_onnx_io(onnx_path):
    import onnx

    model = onnx.load(onnx_path)
    inputs = [node.name for node in model.graph.input]
    outputs = [node.name for node in model.graph.output]
    input_shapes = {}
    for node in model.graph.input:
        dims = []
        for dim in node.type.tensor_type.shape.dim:
            dims.append(dim.dim_value if dim.dim_value else dim.dim_param)
        input_shapes[node.name] = dims
    return inputs, outputs, input_shapes


def main():
    args = parse_args()
    if not args.weights.is_file() or args.weights.suffix != ".pt":
        raise SystemExit("Expected a local .pt file")
    # Reserve a fresh directory before invoking the exporter. Ultralytics
    # writes beside its checkpoint, even when the caller wants a different path.
    try:
        args.output_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        raise SystemExit(f"输出目录已存在，请换用新目录：{args.output_dir}")
    with tempfile.TemporaryDirectory(dir=args.output_dir) as staging:
        checkpoint = Path(staging).resolve() / args.weights.name
        shutil.copyfile(args.weights, checkpoint)
        export_model(args, checkpoint)


def export_model(args, checkpoint):
    import onnx
    from ultralytics import YOLO

    model = YOLO(str(checkpoint))
    names = sorted_names(model.names)

    exported = model.export(
        format="onnx",
        imgsz=args.imgsz,
        batch=args.batch,
        opset=args.opset,
        device=args.device,
        dynamic=args.dynamic,
        simplify=args.simplify,
        half=args.half,
    )

    exported_path = Path(exported)
    if not exported_path.exists():
        exported_path = args.weights.with_suffix(".onnx")
    if not exported_path.exists():
        raise FileNotFoundError(f"Ultralytics export finished, but ONNX file was not found: {exported}")

    destination = args.output_dir / exported_path.name
    if exported_path.resolve() != destination.resolve():
        shutil.copy2(exported_path, destination)

    if not args.skip_check:
        onnx.checker.check_model(onnx.load(destination))

    inputs, outputs, input_shapes = get_onnx_io(destination)
    labels_path = write_labels(args.output_dir, destination.stem, names)

    metadata = {
        "weights": str(args.weights),
        "onnx": str(destination),
        "labels": str(labels_path),
        "num_classes": len(names),
        "names": names,
        "imgsz": args.imgsz,
        "batch": args.batch,
        "opset": args.opset,
        "dynamic": args.dynamic,
        "half": args.half,
        "inputs": inputs,
        "outputs": outputs,
        "input_shapes": input_shapes,
    }
    metadata_path = args.output_dir / f"{destination.stem}_metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    print(f"ONNX: {destination}")
    print(f"Labels: {labels_path}")
    print(f"Metadata: {metadata_path}")
    print(f"Inputs: {inputs}")
    print(f"Outputs: {outputs}")


if __name__ == "__main__":
    main()
