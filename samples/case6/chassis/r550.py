"""Prepare the Atlas sources and launch one WHEELTEC ROS 2 stack at a time."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import zipfile

import yaml


SHA256 = "923b28e2665adc829c92684d96752c4be96d0639810e40a09e8a7938670e08e6"
PACKAGES = (
    "depend/serial_ros2", "wheeltec_robot_msg", "turn_on_wheeltec_robot",
    "wheeltec_robot_urdf", "wheeltec_ultrasonic", "wheeltec_robot_nav2",
    "wheeltec_robot_slam/wheeltec_slam_toolbox", "auto_relocalization",
    "nav2_waypoint_cycle", "wheeltec_lidar_ros2/lslidar_ros2/lslidar_driver",
    "wheeltec_lidar_ros2/lslidar_ros2/lslidar_msgs",
)
CONFIG = Path("config/wheeltec_param.yaml")
STOCK_DRIVER = "c96da6f956f3568f0ba2fe3de2c151c41127fe5a0b3f386f1213c5b3609ee55d"
FIXED_DRIVER = "09fe5cdd31fd90fe33cb5c854d247a3c420e20fb4082182a459bcea82d5fcef6"
OVERLAY = Path(__file__).resolve().parents[1] / "ros2_ws/install/turn_on_wheeltec_robot"
DEVICES = (Path("/dev/wheeltec_controller"), Path("/dev/wheeltec_lidar"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_config(path):
    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    for key, expected in (("car_mode", "mini_diff"), ("lidar_type", "ls_M10P_uart"),
                          ("imu_mode", "stm32")):
        require(cfg.get(key) == expected, f"{path} 需要 {key}={expected}")
    require(cfg["x10"]["lidar_port"] == DEVICES[1].as_posix(), "M10P 串口不匹配")


def apply_shutdown_fix(package):
    """Patch only the reviewed Atlas version, without modifying the vendor ZIP."""
    package = package.resolve()
    source = package / "src/wheeltec_robot.cpp"
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest == FIXED_DRIVER:
        return
    require(digest == STOCK_DRIVER, "底盘驱动源码版本不符，未应用退出补丁")
    patch = Path(__file__).resolve().parent / "patches/wheeltec-shutdown.patch"
    # Work on the extracted package even when it is nested inside the project repo.
    subprocess.run(["git", "apply", "--no-index", "-"], cwd=package, check=True,
                   env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(package.parent)),
                   input=patch.read_text(encoding="utf-8").encode("utf-8"))
    require(hashlib.sha256(source.read_bytes()).hexdigest() == FIXED_DRIVER,
            "修正后的底盘驱动校验失败")


def prepare(archive, workspace):
    digest = hashlib.sha256()
    with archive.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
        require(digest.hexdigest() == SHA256, "Atlas 源码包 SHA-256 不符")
        stream.seek(0)
        with zipfile.ZipFile(stream) as source:
            prefixes = tuple(f"src/{name}/" for name in PACKAGES)
            for prefix in prefixes:
                source.getinfo(prefix + "package.xml")
            workspace.mkdir(parents=True, exist_ok=False)
            for item in source.infolist():
                if item.is_dir() or not item.filename.startswith(prefixes):
                    continue
                target = workspace / item.filename
                require(workspace in target.resolve().parents, "压缩包路径越界")
                target.parent.mkdir(parents=True, exist_ok=True)
                with source.open(item) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
    config = workspace / "src/turn_on_wheeltec_robot" / CONFIG
    apply_shutdown_fix(workspace / "src/turn_on_wheeltec_robot")
    cfg = yaml.safe_load(config.read_text(encoding="utf-8"))
    require(cfg["car_mode"] == "mini_mec", "源码车型与基线不同")
    cfg["car_mode"] = "mini_diff"
    config.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    check_config(config)
    print(f"已准备 {len(PACKAGES)} 个源码包，尚未编译。工作空间 {workspace}")


def launch_args(mode, map_path):
    if mode == "mapping":
        return ["wheeltec_slam_toolbox", "online_async_launch.py"]
    require(mode == "navigation" and map_path.is_file(), "需要当前场地的地图 YAML")
    data = yaml.safe_load(map_path.read_text(encoding="utf-8"))
    require((map_path.parent / data["image"]).is_file(), "地图图像不存在")
    return ["wheeltec_nav2", "wheeltec_nav2.launch.py", "slam:=False",
            "auto_relocalization:=False", f"map:={map_path.resolve()}"]


def ros(*args):
    return subprocess.check_output(["ros2", *args], text=True, timeout=15).strip()


def preflight():
    require(os.environ.get("ROS_DISTRO") == "humble", "需要 ROS 2 Humble")
    require(os.environ.get("ROS_LOCALHOST_ONLY") == "1", "首次接入限本机 ROS 通信")
    for device in DEVICES:
        require(device.is_char_device() and os.access(device, os.R_OK | os.W_OK),
                f"串口不存在或不可读写 {device}")
    require(DEVICES[0].stat().st_rdev != DEVICES[1].stat().st_rdev, "两个串口重复")
    share = Path(ros("pkg", "prefix", "--share", "turn_on_wheeltec_robot"))
    if OVERLAY.is_dir():
        require(share.resolve() == (OVERLAY / "share/turn_on_wheeltec_robot").resolve(),
                "尚未加载案例底盘驱动，请在案例目录执行 source ros2_ws/install/setup.bash")
    check_config(share / CONFIG)
    for package in ("lslidar_driver", "wheeltec_robot_urdf", "robot_localization",
                    "wheeltec_slam_toolbox", "slam_toolbox"):
        ros("pkg", "prefix", package)
    topics = set(ros("topic", "list", "--no-daemon", "--spin-time", "2").splitlines())
    busy = topics.intersection({"/cmd_vel", "/odom", "/scan", "/map"})
    require(not busy, f"发现已有控制或传感器话题 {sorted(busy)}")
    print("已检查车型、串口、基础功能包和话题。尚未验证传感器数据或电机。", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("archive", type=Path)
    prep.add_argument("workspace", type=Path)
    commands.add_parser("check")
    commands.add_parser("mapping")
    nav = commands.add_parser("navigation")
    nav.add_argument("--map", required=True, type=Path)
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare(args.archive, args.workspace.resolve())
        return
    preflight()
    if args.mode == "check":
        return
    if args.mode == "navigation":
        for package in ("wheeltec_nav2", "nav2_bringup", "nav2_mppi_controller",
                        "nav2_rotation_shim_controller", "auto_relocalization",
                        "nav2_waypoint_cycle"):
            ros("pkg", "prefix", package)
    os.execvp("ros2", ["ros2", "launch", *launch_args(args.mode, getattr(args, "map", None))])


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError, subprocess.SubprocessError,
            zipfile.BadZipFile) as error:
        raise SystemExit(f"R550 操作中止，{error}") from error
