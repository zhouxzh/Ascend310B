"""从八次板端快速导航会话的保存地图和位姿记录绘制对照图。"""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import yaml
from PIL import Image


CASE = Path(__file__).resolve().parents[1]
RUNS = (
    ("ESANet", "20261222-082029"),
    ("EMSANet", "20261222-075855"),
    ("DFNet", "20261221-210155"),
    ("FDCT", "20261222-080708"),
    ("DROW3", "20261221-204212"),
    ("DR-SPAAM", "20261221-204752"),
    ("PointNet", "20261221-205208"),
    ("PointNet++", "20261221-205641"),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path,
                        default=CASE / "docs/evidence/8T/driver/nav")
    parser.add_argument("--output", type=Path,
                        default=CASE.parents[1] / "src/experiment/img6/r550-mobile-eight-maps.png")
    parser.add_argument("--occupied-dir", type=Path,
                        help="directory with occupied-leaf CSV exports named by session date and time")
    parser.add_argument("--occupied-output", type=Path,
                        default=CASE.parents[1] / "src/experiment/img6/r550-mobile-eight-octomaps.png")
    args = parser.parse_args()
    maps = []
    bounds = []

    for model, run in RUNS:
        folder = args.evidence / f"{run}-native"
        metadata = yaml.safe_load((folder / "final.yaml").read_text())
        grid = np.asarray(Image.open(folder / metadata["image"]))
        resolution = float(metadata["resolution"])
        x0, y0, yaw = metadata["origin"]
        if yaw != 0:
            raise ValueError(f"{model}: map origin is rotated")
        height, width = grid.shape
        extent = (x0, x0 + width * resolution, y0, y0 + height * resolution)
        rows, columns = np.where(grid != 205)
        poses = np.genfromtxt(folder / "pose_trace.csv", delimiter=",", names=True,
                              dtype=None, encoding="utf-8")
        bounds.append((min(x0 + columns.min() * resolution, poses['x_m'].min()),
                       max(x0 + (columns.max() + 1) * resolution, poses['x_m'].max()),
                       min(y0 + (height - rows.max() - 1) * resolution, poses['y_m'].min()),
                       max(y0 + (height - rows.min()) * resolution, poses['y_m'].max())))
        maps.append((model, grid, extent, poses))

    # 所有地图使用同一米制坐标范围，起点为各会话的地图原点。
    limits = np.asarray(bounds)
    xlim = (limits[:, 0].min() - .2, limits[:, 1].max() + .2)
    ylim = (limits[:, 2].min() - .2, limits[:, 3].max() + .2)
    fig, axes = plt.subplots(2, 4, figsize=(13, 8), layout="constrained")
    for ax, (model, grid, extent, poses) in zip(axes.flat, maps):
        ax.set_facecolor("#cdcdcd")
        ax.imshow(grid, cmap="gray", vmin=0, vmax=255, extent=extent,
                  interpolation="nearest", origin="upper")
        ax.plot(poses["x_m"], poses["y_m"], color="#e67e22", linewidth=1.8)
        ax.scatter(poses["x_m"][0], poses["y_m"][0], c="#17854b", marker="*", s=55, zorder=3)
        ax.scatter(poses["x_m"][-1], poses["y_m"][-1], c="#b82429", marker="D", s=18, zorder=4)
        ax.set(title=model, xlim=xlim, ylim=ylim, aspect="equal", xlabel="x (m)", ylabel="y (m)")
        ax.tick_params(labelsize=8)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, dpi=180, facecolor="white", bbox_inches="tight")
    plt.close(fig)

    if args.occupied_dir:
        occupied = [np.loadtxt(args.occupied_dir / f"{run}.csv", delimiter=",", skiprows=1)
                    for _, run in RUNS]
        low = np.min([points[:, :3].min(axis=0) for points in occupied], axis=0)
        high = np.max([points[:, :3].max(axis=0) for points in occupied], axis=0)
        fig, axes = plt.subplots(2, 4, figsize=(14, 7.2),
                                 subplot_kw={"projection": "3d"})
        fig.subplots_adjust(left=.02, right=.95, bottom=.03, top=.95, wspace=.07, hspace=.04)
        for index, (ax, (model, _), points) in enumerate(zip(axes.flat, RUNS, occupied)):
            ax.scatter(points[:, 0], points[:, 1], points[:, 2], c=points[:, 2],
                       cmap="viridis", vmin=low[2], vmax=high[2], marker="s",
                       s=12 * (points[:, 3] / .05) ** 2, linewidths=0, depthshade=False)
            ax.set(title=model, xlim=(low[0], high[0]), ylim=(low[1], high[1]),
                   zlim=(low[2], high[2]), xlabel="x (m)", ylabel="y (m)")
            if index % 4 == 3:
                ax.set_zlabel("z (m)")
                ax.set_zticks(np.linspace(low[2], high[2], 4))
            else:
                ax.set_zticklabels([])
            ax.set_box_aspect(high - low)
            ax.set_proj_type("ortho")
            ax.view_init(elev=30, azim=-65)
            ax.tick_params(labelsize=7)
        fig.savefig(args.occupied_output, dpi=180, facecolor="white", bbox_inches="tight")
        plt.close(fig)


if __name__ == "__main__":
    main()
