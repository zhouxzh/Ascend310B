"""Build print/web copies of the R550 comparisons without changing the captures."""
from pathlib import Path
import hashlib
import json

from PIL import Image


ROOT = Path(__file__).resolve().parents[1] / "src/experiment/img6"


def publish(stem, expected, size, dpi, split=False):
    source = ROOT / f"r550-{stem}.png"
    with Image.open(source) as image:
        if image.size != expected:
            raise ValueError(f"Review the layout before processing {source}")
        panels = {"book": image}
        if split:
            mid = image.height // 2
            # Only split the original 2 x 4 grid at the white gutter.
            if min(lo for lo, _ in image.crop((0, mid, image.width, mid + 1)).convert("RGB").getextrema()) < 240:
                raise ValueError(f"Panel boundary crosses content in {source}")
            panels = {
                "rgbd": image.crop((0, 0, image.width, mid)),
                "lidar-pointcloud": image.crop((0, mid, image.width, image.height)),
            }
        for suffix, panel in panels.items():
            output = source.with_name(f"{source.stem}-{suffix}.png")
            panel.thumbnail(size, Image.Resampling.LANCZOS)
            panel.save(output, dpi=(dpi, dpi), optimize=True)
            print(output.name, panel.size, output.stat().st_size)


def publish_rviz_views():
    """Keep the exact RViz viewport pixels from each verified capture."""
    repo = ROOT.parents[2]
    catalog = json.loads((repo / "scripts/textbook-image-sources.json").read_text("utf-8"))
    for filename, record in catalog["originalResults"].items():
        source = repo / filename
        if source.parent != ROOT or not source.name.startswith("r550-board-5cm-"):
            continue
        if hashlib.sha256(source.read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError(f"Unexpected capture: {source}")
        with Image.open(source) as original:
            if original.size != (1180, 800):
                raise ValueError(f"Check viewport bounds: {source}")
            view = original.crop((442, 68, 1155, 764))
            target = source.with_name(source.stem + "-view.png")
            view.save(target)
            with Image.open(target) as saved:
                if saved.size != (713, 696) or saved.tobytes() != view.tobytes():
                    raise ValueError(f"Viewport mismatch: {target}")


def publish_maps():
    """Transcode native grayscale maps with no overlays, resampling or recoloring."""
    nav = ROOT.parents[2] / "samples/case6/docs/evidence/8T/driver/nav"
    runs = {
        "esanet": "20261222-082029",
        "emsanet": "20261222-075855",
        "dfnet": "20261221-210155",
        "fdct": "20261222-080708",
        "drow3": "20261221-204212",
        "dr-spaam": "20261221-204752",
        "pointnet": "20261221-205208",
        "pointnet2": "20261221-205641",
    }
    for model, run in runs.items():
        source = nav / f"{run}-native/final.pgm"
        target = ROOT / f"r550-grid-{model}.png"
        if not source.exists():
            if target.exists():
                continue
            raise FileNotFoundError(source)
        with Image.open(source) as grid:
            grid.save(target)
            with Image.open(target) as result:
                if result.size != grid.size or result.tobytes() != grid.tobytes():
                    raise ValueError(f"Grid mismatch for {model}")


if __name__ == "__main__":
    publish_rviz_views()
    publish_maps()
    frames = ROOT.parents[2] / "samples/case6/docs/images/r550-fdct-vessel-dynamic-comparison.png"
    with Image.open(frames) as image:
        image.thumbnail((1600, 1000), Image.Resampling.LANCZOS)
        image.save(ROOT / "r550-vessel-stages-book.png", optimize=True)
    publish("static-vessel-eight", (3354, 2820), (1600, 1000), 200)
    publish("mobile-eight-tsdf", (2228, 3736), (1600, 1000), 200, split=True)
