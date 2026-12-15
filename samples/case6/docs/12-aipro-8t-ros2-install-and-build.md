# 香橙派 AIpro 8T 安装 ROS 2 Humble、Nav2、SLAM Toolbox 与编译轮趣 Atlas 源码

2026-12-14 在 Orange Pi AIpro 8T（Ascend310B4）上完成原生安装。ROS 2 本机通信、rosdep 依赖检查、11 个轮趣包编译、动态链接和启动参数解析均为 `observed-pass`。**没有启动底盘、雷达、导航或建图任务，没有做 NPU 推理回归。** 接车步骤见 [R550 硬件接入](08-r550-ros2.md)。

已经装好时直接跳到“重新登录后加载工作空间”。从空白 ROS 环境复现时，按顺序在同一个板端 Bash 会话执行，标有 Windows 的步骤在电脑另开 PowerShell。这里将实际分批执行的命令整理为可重跑的流程，提前安装了现场补装的消息依赖，保留原始故障及处置记录。APT 仓库会变化，下面的版本和耗时是这次测量值。

## 环境和文件位置

| 项目 | 实测值 |
| --- | --- |
| 系统 | Ubuntu 22.04.3 LTS，Jammy，arm64，内核 5.10.0+ |
| 资源 | 可见内存 7.4 GiB，无交换空间，根分区 59 GB，安装前可用 21 GB，完成后约 18 GB |
| 昇腾 | CANN 8.0.0，驱动 25.2.0，`ascend` Python 3.9.25。首次盘点时 NPU Health 为 Alarm，未据此推断推理状态 |
| ROS | 系统 Python 3.10.12，`ros-humble-ros-base` 0.10.0，rosdep 0.27.0，ROS Base 不含完整桌面套件 |
| 导航和建图 | Navigation2 与 Nav2 Bringup 1.1.20，SLAM Toolbox 2.6.10，robot_localization 3.5.5，PCL 1.12.1，系统 OpenCV 4.5.4 |

先在 Windows 中将 `$Board` 设为已核实的 SSH 主机名或地址，例如 `$Board = Read-Host 'ROS 2 板地址'`，执行 `ssh "HwHiAiUser@$Board"`。同一局域网有多块同名板，按设备登记的 MAC、启动时间和板型确认目标。下文不保存密码、私钥或固定 DHCP 地址。使用有 sudo 权限的普通用户，遇到错误先停下排查。

```bash
hostname
uptime -s
ip -br link
cat /proc/device-tree/model; echo
cat /etc/os-release
uname -rm
dpkg --print-architecture
/usr/bin/python3 --version
locale charmap
free -h
df -h /
apt-mark showhold
dpkg --audit
ls /etc/apt/sources.list.d
ls -d /opt/ros/* 2>/dev/null || true
```

确认 Jammy、arm64、UTF-8、板型和磁盘空间。若已有 ROS 源或其他 ROS 发行版，先核实来源与冲突，避免覆盖。以下命令以该板的预装 Miniconda 和 CANN 路径为准。新开干净子 Shell，避免登录脚本加载的 CANN 库或 Conda 覆盖 ROS 的 Python。退出此子 Shell 后原环境仍保留。

```bash
env -i HOME="$HOME" USER="$USER" TERM="${TERM:-xterm}" PATH=/usr/bin:/bin:/usr/sbin:/sbin LANG=C.UTF-8 bash --noprofile --norc
```

```bash
set -eo pipefail
D=/home/HwHiAiUser/Documents/Ascend310/workspaces/case6/ros2-humble
W=/home/HwHiAiUser/Documents/Ascend310/workspaces/case6/r550-atlas
test "$(realpath -m "$D")" = "$D"
test "$(realpath -m "$W")" = "$W"
test ! -e "$D" && test ! -e "$W" || { echo "已有工作空间，请保留并检查"; exit 1; }
mkdir -p "$D" "$W"
cd "$D"
export PYTHONNOUSERSITE=1
snapshot() (
  source /usr/local/miniconda3/etc/profile.d/conda.sh
  conda activate ascend
  source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null
  python -B -c 'import sys,acl; print(sys.executable, sys.version.split()[0], acl.__file__)'
  sha256sum /usr/local/Ascend/ascend-toolkit/latest/aarch64-linux/ascend_toolkit_install.info \
    "$(command -v atc)" "$(command -v python)" ~/.bashrc ~/.profile
  find "$CONDA_PREFIX/conda-meta" -name '*.json' -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum
  apt-mark showhold
)
snapshot > before.txt
cat before.txt
```

`D` 放安装记录，`W` 放轮趣工作空间。若中途断开，重连后恢复变量、函数和环境，检查上一步日志，从未完成的步骤继续。不要再次创建目录或覆盖原始快照。现场冻结的 `firefox`、`netplan.io` 均保持不变。

## 配置签名校验和限定 APT 源

首次模拟安装找不到 `ros-humble-ros-base` 和 `ros-dev-tools`。板上只有 Ubuntu 和 Docker 源，访问 ROS 官方 HTTPS 端点还出现证书链校验失败。现场使用[清华 ROS 2 镜像](https://mirrors.tuna.tsinghua.edu.cn/help/ros2/)与 Open Robotics 公钥。这里复现本次手动配置，不要同时重复安装其他 ROS 源。若公钥轮换，先按 [Humble 安装说明](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html)核对，禁止关闭 TLS 或签名校验。

```bash
cd "$D"
test ! -e /etc/apt/keyrings/ros2-humble.gpg
test ! -e /etc/apt/sources.list.d/ros2-humble.list
mkdir -m 700 gnupg
curl -fsSL https://raw.githubusercontent.com/ros/rosdistro/master/ros.key -o ros.gpg
fingerprint=$(gpg --homedir "$D/gnupg" --batch --show-keys --with-colons ros.gpg | awk -F: '$1=="fpr" {print $10}')
test "$fingerprint" = C1CF6E31E6BADE8868B172B4F42ED6FBAB17C654
curl -fsSL https://mirrors.tuna.tsinghua.edu.cn/ros2/ubuntu/dists/jammy/InRelease -o ros.InRelease
gpgv --keyring "$D/ros.gpg" ros.InRelease
echo 'deb [arch=arm64 signed-by=/etc/apt/keyrings/ros2-humble.gpg] https://mirrors.tuna.tsinghua.edu.cn/ros2/ubuntu jammy main' > ros2-humble.list
grep -E '^deb http://repo.huaweicloud.com/ubuntu-ports/ jammy(-security|-updates)? ' /etc/apt/sources.list > jammy.list
test "$(wc -l < jammy.list)" -eq 3
cat ros2-humble.list >> jammy.list
cat jammy.list
```

核实有 `jammy`、`jammy-security`、`jammy-updates`，包含 `universe`，另有一条 ROS 2 镜像。若镜像与本机不同，按实际 Ubuntu Ports 地址筛选。原板启用了 `jammy-proposed`，本次只从事务清单排除它和 Docker 源，未改原系统源。下面的 `opts` 要用于每次 APT 操作，后续普通 `apt` 命令不会自动沿用。

```bash
sudo install -m 0644 ros.gpg /etc/apt/keyrings/ros2-humble.gpg
sudo install -m 0644 ros2-humble.list /etc/apt/sources.list.d/ros2-humble.list
opts=(-o Dir::Etc::sourcelist="$D/jammy.list" -o Dir::Etc::sourceparts=-
      -o Acquire::Languages=none -o Acquire::Retries=2 -o Acquire::https::Timeout=20
      -o Acquire::http::Timeout=20 -o APT::Get::List-Cleanup=false)
sudo apt-get "${opts[@]}" -o APT::Update::Error-Mode=any update 2>&1 | tee update.log
apt-cache "${opts[@]}" policy ros-humble-ros-base ros-dev-tools systemd udev
```

## 安装 Humble 基础版并验证本机通信

每次模拟完成都先审查变更。遇到卸载、修改锁定包、替换 CANN、Conda、系统 Python、内核、驱动或固件的提议就停止。不要直接运行全量升级。现场 `systemd` 与 `udev` 均为 `249.11-0ubuntu3.11`，本次未替换它们。

```bash
base=(ros-humble-ros-base ros-dev-tools ros-humble-demo-nodes-cpp ros-humble-demo-nodes-py)
apt-get "${opts[@]}" -s --no-install-recommends --no-remove install "${base[@]}" > simulation.log
grep -E 'upgraded,|^Remv|^Inst [^ ]+ \[' simulation.log || true
```

基础阶段实测新增 296 个包，升级和删除均为 0，下载 40.1 MB，预计新增占用 206 MB。确认后执行安装。`NEEDRESTART_MODE=l` 只列出建议重启的服务，未安排整板重启。

```bash
sudo env NEEDRESTART_MODE=l apt-get "${opts[@]}" --no-install-recommends --no-remove install "${base[@]}" 2>&1 | tee install.log
snapshot > after.txt
diff -u before.txt after.txt
(
  source /opt/ros/humble/setup.bash
  export ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=46 ROS_LOG_DIR="$D/log" ROS_HOME="$D/ros-home"
  echo "$ROS_DISTRO"
  command -v python3 ros2 colcon rosdep
  python3 -B -c 'import rclpy; print(rclpy.__file__)'
  timeout -s INT -k 3 10 ros2 run demo_nodes_py listener > listener.log 2>&1 &
  lp=$!
  sleep 1
  timeout -s INT -k 3 6 ros2 run demo_nodes_cpp talker > talker.log 2>&1 || test "$?" = 124
  wait "$lp" || test "$?" = 124
  grep -c 'Publishing:' talker.log
  grep -c 'I heard:' listener.log
)
```

现场 `ROS_DISTRO=humble`，系统解释器为 `/usr/bin/python3`，C++ 发布 5 条、Python 收到 5 条。`timeout` 的 124 表示到时主动结束示例进程。根据两份日志中的序号确认收发，不能只检查退出状态。

## 初始化 rosdep 并安装导航与建图依赖

```bash
cd "$D"
snapshot > nav-before.txt
if [ ! -f /etc/ros/rosdep/sources.list.d/20-default.list ]; then
  sudo /usr/bin/rosdep init
fi
rosdep update --rosdistro humble 2>&1 | tee rosdep-update.log
nav=(ros-humble-navigation2 ros-humble-nav2-bringup ros-humble-slam-toolbox
     ros-humble-nav2-mppi-controller ros-humble-nav2-rotation-shim-controller
     ros-humble-robot-localization ros-humble-joint-state-publisher
     ros-humble-robot-state-publisher ros-humble-xacro ros-humble-turtlesim
     ros-humble-pcl-conversions libpcl-dev libpcap-dev libboost-thread-dev
     python3-opencv python3-pil ros-humble-ackermann-msgs)
apt-get "${opts[@]}" -s --no-install-recommends --no-remove install "${nav[@]}" > nav-sim.log
grep -E 'upgraded,|^Remv|^Inst [^ ]+ \[' nav-sim.log || true
```

仅初始化系统源需要 sudo。普通用户更新结束后应出现 `updated cache`，其他发行版显示 `Skip distro` 属于预期。现场主批次新增 453 个包、更新 44 个 Ubuntu 依赖、删除 0 个，下载 376 MB，预计新增占用 1688 MB。随后补装 1 个消息包。上面的清单已合并两批，模拟数字可能不同。审查通过后分开下载和安装。

```bash
sudo apt-get "${opts[@]}" --no-install-recommends --no-remove --download-only install "${nav[@]}" 2>&1 | tee nav-download.log
sudo env NEEDRESTART_MODE=l apt-get "${opts[@]}" -o DPkg::Lock::Timeout=45 \
  --no-install-recommends --no-remove --no-download install "${nav[@]}" 2>&1 | tee nav-install.log
dpkg --audit | tee nav-dpkg-audit.txt
test ! -s nav-dpkg-audit.txt
dpkg-query -W ros-humble-ros-base ros-humble-navigation2 ros-humble-nav2-bringup \
  ros-humble-slam-toolbox ros-humble-robot-localization ros-humble-ackermann-msgs libpcl-dev
snapshot > nav-after.txt
diff -u nav-before.txt nav-after.txt
```

两次 `diff` 在现场均无差异。校验覆盖工具包安装信息、ATC、Conda Python、环境包元数据、`.bashrc`、`.profile`、锁定清单及 PyACL 导入路径。结果不涵盖全部系统库或 NPU 推理性能。

## Windows 端准备轮趣离线源码

使用轮趣资料“7.ROS源码 / ROS2源码 / Humble源码”中的 `Atlas_wheeltec_ros2_src_20260901.zip`，847464109 字节，SHA-256 为 `923b28e2665adc829c92684d96752c4be96d0639810e40a09e8a7938670e08e6`。这是 `offline-bundle` 调试记录。厂家源码再分发许可未核实，未将 ZIP、地图或编译产物纳入 Git。与树莓派版的差异见[源码对比](09-r550-source-comparison.md)。

在 Windows 仓库根目录运行，使用带 PyYAML 的 Python。复核环境为 Python 3.12.7、PyYAML 6.0.1。下面的打包示例复用 [chassis/r550.py](../chassis/r550.py) 的白名单、哈希和配置检查，将现场的提取、裁剪和补丁合并成一次操作。它仅写入不存在的 `tmp/r550-atlas/replay`，保留原始 ZIP。若仅执行 `chassis/r550.py prepare`，得到的副本还包含其他车型资源，缺少本次的重定位安装修正。

```powershell
$env:ATLAS_ZIP = Read-Host 'Atlas ZIP 完整路径（不带引号）'
@'
from pathlib import Path
import hashlib, os, sys, tarfile, zipfile, yaml
sys.path.insert(0, 'samples/case6')
from chassis.r550 import PACKAGES, SHA256, check_config

z = Path(os.environ['ATLAS_ZIP'])
h = hashlib.sha256()
with z.open('rb') as f:
    for block in iter(lambda: f.read(1 << 20), b''):
        h.update(block)
if z.stat().st_size != 847464109 or h.hexdigest() != SHA256:
    raise SystemExit('Atlas ZIP mismatch')
out = Path('tmp/r550-atlas/replay')
out.mkdir(parents=True, exist_ok=False)
prefixes = tuple('src/' + p + '/' for p in PACKAGES)
files = []
with zipfile.ZipFile(z) as archive:
    for k in sorted(archive.namelist()):
        if not k.startswith(prefixes) or k.endswith(('/', '.pyc')) or '__pycache__' in k:
            continue
        if k.startswith('src/wheeltec_robot_urdf/meshes/') and '/mini_diff_robot_meshes/' not in k:
            continue
        if k.startswith('src/wheeltec_robot_urdf/urdf/') and not k.endswith('/mini_diff_robot.urdf'):
            continue
        if 'simple_relocalization' in k and not k.endswith('/simple_relocalization.py'):
            continue
        p = out / k
        if out.resolve() not in p.resolve().parents:
            raise SystemExit(k)
        p.parent.mkdir(parents=True, exist_ok=True)
        data = archive.read(k)
        if k.endswith('/wheeltec_param.yaml'):
            cfg = yaml.safe_load(data)
            if cfg['car_mode'] != 'mini_mec':
                raise SystemExit('Unexpected chassis')
            cfg['car_mode'] = 'mini_diff'
            data = yaml.safe_dump(cfg, sort_keys=False).replace('\n', '\r\n').encode()
        if k == 'src/auto_relocalization/setup.py':
            mark = b"    ],\n    install_requires="
            if data.count(mark) != 1:
                raise SystemExit('Unexpected setup.py')
            data = data.replace(mark, b"        ('share/' + package_name + '/config', ['config/relocalization.yaml']),\n" + mark)
        p.write_bytes(data)
        files.append(p)
check_config(out / 'src/turn_on_wheeltec_robot/config/wheeltec_param.yaml')
files.sort()
manifest = out / 'source.sha256'
manifest.write_bytes(''.join(hashlib.sha256(p.read_bytes()).hexdigest() + '  ' +
    p.relative_to(out).as_posix() + '\n' for p in files).encode())
digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
print(len(files), digest)
if len(files) != 309 or digest != '6f6aa34a907354ddc745469c4ba5ea9284a3fd0363a5826ff2e82bf20a8d7573':
    raise SystemExit('Review manifest before transferring')
with tarfile.open(out / 'atlas-r550.tar.gz', 'x:gz') as tar:
    for p in files + [manifest]:
        tar.add(p, arcname=p.relative_to(out).as_posix())
'@ | python -B -
if ($LASTEXITCODE -ne 0) { throw '源码准备失败' }
$Bundle = 'tmp/r550-atlas/replay/atlas-r550.tar.gz'
Get-FileHash -Algorithm SHA256 $Bundle
```

程序只保留差速车型的 URDF 和网格，排除字节码与重定位备份脚本。用 Windows 路径顺序和车型 YAML 的 CRLF 行尾复现清单。现场归档为 3921563 字节，SHA-256 为 `1316198c35b87fbf6c60b839a8239f7077aa5a3de0f8edf1e9d4b2f50d1afc72`。压缩时间戳变化会改变归档哈希，传输时使用**本次** `Get-FileHash` 输出，源码内容则对照清单哈希。

先在原板端会话确认 `W` 的绝对路径和空目录。已有源码或构建目录时不要覆盖。

```bash
test "$(realpath "$W")" = "$W"
test -z "$(ls -A "$W")"
```

回到本机 PowerShell，使用前面核实过的 `$Board`。

```powershell
scp -o StrictHostKeyChecking=yes $Bundle "HwHiAiUser@${Board}:/home/HwHiAiUser/Documents/Ascend310/workspaces/case6/r550-atlas/atlas-r550.tar.gz"
if ($LASTEXITCODE -ne 0) { throw '传输失败' }
```

## 在板端校验和串行编译

回到之前的板端 Bash 会话，输入本机归档的 64 位十六进制 SHA-256。只解压自己刚生成的已校验归档。

```bash
cd "$W"
read -r -p '输入本次归档 SHA-256: ' digest
[[ "$digest" =~ ^[[:xdigit:]]{64}$ ]]
printf '%s  atlas-r550.tar.gz\n' "$digest" | sha256sum -c -
test ! -e src
tar -xzf atlas-r550.tar.gz --no-same-owner --no-same-permissions
echo '6f6aa34a907354ddc745469c4ba5ea9284a3fd0363a5826ff2e82bf20a8d7573  source.sha256' | sha256sum -c -
sha256sum --quiet -c source.sha256
source /opt/ros/humble/setup.bash
export ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=46 ROS_LOG_DIR="$W/log/ros"
export CMAKE_BUILD_PARALLEL_LEVEL=1 MAKEFLAGS=-j1 OPENBLAS_NUM_THREADS=1
colcon list --base-paths src
rosdep check --from-paths src --ignore-src --rosdistro humble 2>&1 | tee rosdep-check.txt
```

确认发现 11 个包且显示 `All system dependencies have been satisfied`。若缺包，先按下方问题表处理。不要在已加载旧版轮趣工作空间的终端重新编译。仅限制 colcon 的包级并发仍可能使 CMake 同时编译多个文件，因此也限制包内并发。

```bash
cd "$W"
colcon build --executor sequential --base-paths src \
  --cmake-args -DBUILD_TESTING=OFF -DPython3_EXECUTABLE=/usr/bin/python3 \
  > build.log 2>&1 || { tail -40 build.log; exit 1; }
tail -5 build.log
```

实测 `11 packages finished [15min 40s]`。其中 `lslidar_driver` 用时 8 分 8 秒，`turn_on_wheeltec_robot` 用时 3 分 28 秒。关闭了构建期测试，未执行整套上游单元测试。若总日志长时间不更新，可在另一个 SSH 终端查看 `log/latest_build/包名/stdout.log` 和 `stderr.log`。

| 分组 | 编译通过的包 |
| --- | --- |
| 底盘、串口和消息 | `serial`、`wheeltec_robot_msg`、`turn_on_wheeltec_robot` |
| 车体和传感器 | `wheeltec_robot_urdf`、`wheeltec_ultrasonic`、`lslidar_msgs`、`lslidar_driver` |
| 建图导航 | `wheeltec_slam_toolbox`、`wheeltec_nav2`、`auto_relocalization`、`nav2_waypoint_cycle` |

Nav2 核心来自系统 Humble 二进制包。没有编译厂商的整套 Navigation2、RRT 探索、语音或机械臂源码。`wheeltec_robot_rrt` 和 `wheeltec_rrt_msg` 仍需在后续探索阶段单独接入。

## 重新登录后加载工作空间

已安装的板从这里开始。新开 SSH 终端，先启动干净的系统 Bash。下方仅核对软件，不启动实车节点。

```bash
env -i HOME="$HOME" USER="$USER" TERM="${TERM:-xterm}" PATH=/usr/bin:/bin:/usr/sbin:/sbin LANG=C.UTF-8 bash --noprofile --norc
```

```bash
set -eo pipefail
W=/home/HwHiAiUser/Documents/Ascend310/workspaces/case6/r550-atlas
test "$(realpath "$W")" = "$W"
cd "$W"
export PYTHONNOUSERSITE=1 ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=46 ROS_LOG_DIR="$W/log/ros"
source /opt/ros/humble/setup.bash
source install/setup.bash
echo "$ROS_DISTRO"
command -v python3 ros2
ros2 pkg prefix wheeltec_nav2
ros2 pkg prefix nav2_bringup
ros2 pkg prefix slam_toolbox
```

应显示 `humble`、`/usr/bin/python3`。`wheeltec_nav2` 应指向本工作空间的 `install/wheeltec_nav2`，另两个系统包指向 `/opt/ros/humble`。无需在 `.bashrc` 中自动加载，退出这个子 Shell 后可继续使用原有昇腾环境。

## 检查安装资源、动态库和启动参数

同一终端继续执行。`--show-args` 只解析启动描述，复核阶段不要省略该选项。

```bash
python3 -B - <<'PY'
from pathlib import Path
from xml.etree import ElementTree as ET
from ament_index_python.packages import get_package_prefix, get_package_share_directory
import ctypes, os, yaml, cv2, rclpy, lslidar_msgs, wheeltec_robot_msg
pkgs = [ET.parse(p).findtext('name') for p in Path('src').rglob('package.xml')]
assert len(set(pkgs)) == 11
for name in pkgs:
    assert Path(get_package_prefix(name)).resolve() == Path('install', name).resolve(), name
def share(name):
    return Path(get_package_share_directory(name))
cfg = yaml.safe_load((share('turn_on_wheeltec_robot')/'config/wheeltec_param.yaml').read_text())
assert (cfg['car_mode'], cfg['lidar_type'], cfg['imu_mode']) == ('mini_diff', 'ls_M10P_uart', 'stm32')
for name, rel in [('auto_relocalization', 'config/relocalization.yaml'),
                  ('wheeltec_nav2', 'param/wheeltec_params/param_mini_diff.yaml'),
                  ('wheeltec_slam_toolbox', 'config/mapper_params_online_async.yaml'),
                  ('lslidar_driver', 'config/lslidar_x10.yaml')]:
    yaml.safe_load((share(name)/rel).read_text())
urdf = share('wheeltec_robot_urdf')/'urdf/mini_diff_robot.urdf'
for mesh in ET.parse(urdf).iter('mesh'):
    rel = mesh.get('filename').split('wheeltec_robot_urdf/')[1]
    assert (urdf.parent.parent/rel).is_file(), rel
for lib in ('libmppi_controller.so', 'libmppi_critics.so', 'libnav2_rotation_shim_controller.so'):
    ctypes.CDLL('/opt/ros/humble/lib/' + lib, mode=os.RTLD_NOW)
print('11 packages, configuration, meshes and plugins OK')
PY
for exe in /opt/ros/humble/lib/nav2_planner/planner_server \
           /opt/ros/humble/lib/nav2_controller/controller_server \
           /opt/ros/humble/lib/slam_toolbox/async_slam_toolbox_node \
           install/turn_on_wheeltec_robot/lib/turn_on_wheeltec_robot/{wheeltec_robot_node,ImuProcessor} \
           install/lslidar_driver/lib/lslidar_driver/lslidar_driver_node; do
  test -x "$exe"
  libs=$(ldd "$exe")
  if grep -E 'not found|conda|/Ascend/' <<< "$libs"; then exit 1; fi
  echo "$exe OK"
done
ros2 launch nav2_bringup navigation_launch.py --show-args
ros2 launch slam_toolbox online_async_launch.py --show-args
ros2 launch wheeltec_nav2 wheeltec_nav2.launch.py --show-args
ros2 launch wheeltec_slam_toolbox online_async_launch.py --show-args
```

## 现场问题和处理方法

| 现象 | 处理与复核 |
| --- | --- |
| 默认 SSH 地址失效或指定密钥认证被拒 | 用板卡登记信息核对地址，使用已授权的 SSH 身份登录。普通用户免密登录与 sudo 权限分开处理，不将口令写入命令或脚本 |
| APT 找不到 ROS 包，官方 HTTPS 提示证书错误 | 采用上面的清华镜像，核实密钥指纹与 InRelease 签名，再检查 Jammy arm64 候选包。没有修改系统的 TLS 校验策略 |
| `rosdep update` 处理时间较长 | 等待普通用户缓存写完。若出现下载错误，查看 `rosdep-update.log` 中失败的具体 URL，恢复网络后重试更新，无需重复 init |
| `rosdep check` 缺少 `ros-humble-ackermann-msgs` | 轮趣底盘的 `package.xml` 声明了它，差速车型也会检查。现场单独补装后重新检查通过，本文已纳入导航清单 |
| 补装时 `Could not get lock /var/lib/dpkg/lock-frontend` | 查看 `ps -C apt-get,apt,dpkg -o pid,etime,comm`。等原事务结束，使用 `-o DPkg::Lock::Timeout=45` 重试，随后执行 `dpkg --audit`。不要删除锁文件或强杀进程 |
| 重定位参数文件未列入上游 `setup.py` | Windows 打包步骤在副本的 `data_files` 中加入 `config/relocalization.yaml`。安装后已验证文件可读。启用前仍需覆盖原车地图路径 |
| 构建中找不到 `install/setup.bash`，或单查雷达程序提示缺少 `liblslidar_msgs__rosidl_typesupport_cpp.so` | 等全部包构建结束，再依次加载系统和工作空间。现场重新检查确认该库来自 `install/lslidar_msgs` |
| `serial` 出现有符号与无符号比较、未使用变量警告 | 保留上游源码，链接通过。串口枚举和真实设备读写留待硬件验收 |
| PCL 提示禁用可选 PCAP 功能 | 雷达程序实际能解析到 `libpcap.so.0.8`。动态链接结果不能证明 PCL 文件回放或 M10P 实时收包可用 |
| `wheeltec_robot.cpp` 第 860、863 行整数转换警告 | 上游将 1570、391 写入 8 位字段，编译器报告截断为 34、135。相邻字段另写高字节。未修改协议，须在隔离驱动时核对帧和退出行为后再验收运动 |

## 证据位置与复现边界

板端 `ros2-humble/` 中的 `update.log`、`simulation.log`、`install.log`、`talker.log`、`listener.log` 记录基础安装和通信。`rosdep-update.log`、`nav-sim.log`、`nav-download.log`、`nav-install.log`、`nav-ackermann.log` 记录导航依赖和现场补装。合并安装时不会产生单独的补装日志。两组环境快照为 `before.txt` 与 `after.txt`、`nav-before.txt` 与 `nav-after.txt`。

板端 `r550-atlas/` 保留 `source.sha256`、`rosdep-check.txt`、`build.log`、`log/latest_build/`、`*.libs` 及 `*-args.txt`。上面的只读复核命令输出到终端，避免覆盖现场文件。问题状态见[统一问题台账](06-troubleshooting.md)，后续按[迁移计划](10-r550-aipro-8t-migration-plan.md)独立验收硬件与运动。
