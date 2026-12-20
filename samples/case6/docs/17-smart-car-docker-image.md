# 智能小车 Docker 镜像创建与复用

## 镜像用途

电脑端统一使用 `smart-car:humble`，提供 ROS 2 Humble、RViz2、Cyclone DDS、深度图像处理和 OctoMap 查看能力。纯雷达、RGB-D 融合、相机预览和离线地图回放共用这一镜像。

开发板使用其已安装的 ARM64 ROS 2 和底盘驱动。这里构建的是 x86-64 电脑端镜像，适用于 Windows WSL2 Ubuntu 和 Docker Desktop。地图、URDF、RViz 配置和相机预览脚本通过绑定挂载读取仓库文件，因此修改配置不需要重新构建镜像。

## 环境准备

启动 Docker Desktop，启用 Ubuntu 的 WSL 集成，并在 WSL Ubuntu 中验证 Docker 和 WSLg。

```bash
docker info --format '{{.ServerVersion}}'
test -S /mnt/wslg/.X11-unix/X0
```

获取 Ascend310 仓库，进入本地案例目录。已有仓库时直接使用本地路径。

```bash
git clone https://github.com/zhouxzh/Ascend310B.git
cd Ascend310B/samples/case6
```

Windows 本项目检出路径示例为 `/path/to/Ascend310/samples/case6`。

## 首次构建

构建文件为 [Dockerfile](../ros2/astra_preview/Dockerfile)。它固定官方 ROS 2 Humble 桌面基础镜像的摘要，安装 Cyclone DDS、压缩图像传输、depth_image_proc、image_proc、topic_tools、OctoMap server 和消息包。依赖通过 APT 安装，默认使用清华 ROS 镜像站。构建需要访问基础镜像仓库和软件包源。

在尚无基础镜像的电脑上，先从 Docker Hub 下载固定版本。

```bash
docker pull --platform linux/amd64 \
  osrf/ros:humble-desktop@sha256:fb07245b32187d74350be25323d8ad2f8ca5c25c325759911a1eff2267a49c1e
```

确认拉取成功后，执行以下构建。

```bash
docker build --platform linux/amd64 -t smart-car:humble ros2/astra_preview
```

如果清华镜像站不可达，可指定 ROS 官方二进制包源。

```bash
docker build --platform linux/amd64 \
  --build-arg ROS_APT_MIRROR=http://packages.ros.org/ros2/ubuntu \
  -t smart-car:humble ros2/astra_preview
```

日常启动直接使用已建成的镜像。需要独立验证可重建性时使用以下命令，重新执行依赖安装步骤。APT 软件包版本可能随仓库更新，基础镜像则按摘要固定。

```bash
docker build --no-cache --platform linux/amd64 --pull=false \
  -t smart-car:humble ros2/astra_preview
```

## 验证和运行

```bash
docker image ls smart-car:humble
docker run --rm --pull=never smart-car:humble bash -lc '
  source /opt/ros/humble/setup.bash
  for pkg in rviz2 rmw_cyclonedds_cpp depth_image_proc octomap_server \
             compressed_depth_image_transport topic_tools; do
    ros2 pkg prefix "$pkg" || exit 1
  done
'
```

每项应返回 `/opt/ros/humble`。确认 WSL 中已配置 SSH 密钥并能够访问开发板。启动板端导航之后，在相同案例目录中打开实时地图。

```bash
bash ros2/rviz/run_live.sh board-user@192.0.2.10 \
  -i ~/.ssh/id_ed25519
```

将示例 IP 替换为实际开发板地址。实时查看器容器名为 `r550-live-rviz`；它只订阅导航数据，使用容器内 ROS 域 91 与板端 ROS 域 90 隔离。联合传感器预览通过 `bash ros2/rviz/run_combined.sh` 启动，相机预览通过 `bash ros2/astra_preview/run_rviz.sh` 启动。

检查运行容器引用的镜像是否为固定标签对应的镜像。

```bash
docker image inspect smart-car:humble --format '{{.Id}}'
docker inspect r550-live-rviz --format '{{.Image}}'
```

两个 ID 应相同。三个脚本都使用 `--pull=never`，镜像不存在时需要先按本教程构建。运行过程中使用 `--rm` 清理退出的临时容器。

## 旧版本迁移与清理

旧机曾使用名称 `case6-astra-dds:humble`。只有在新镜像构建并完成包检查之后，再结束旧查看器，检查引用旧镜像的已退出容器。保存的地图和轨迹应位于宿主机文件，容器中的独有数据需先保存。

```bash
docker ps -a --filter ancestor=case6-astra-dds:humble
docker image ls
```

关闭对应旧容器，按实际容器名称删除已退出的旧查看器，再删除旧应用镜像。

```bash
docker image rm case6-astra-dds:humble
```

如果镜像仍被容器引用，按上一步的清单确认并清理对应容器。基础镜像可供其他 ROS 项目使用，也用于以后重建，保留即可。避免执行全局 `docker system prune -a`，因为它可能删除其他项目需要的镜像。

## 重装验证记录

本机使用 WSL2 Ubuntu、Docker Engine 28.1.1。本轮 先删除小车桌面容器、旧应用镜像和 ROS 基础镜像，并按已识别的 ROS 构建缓存 ID 清除相关缓存。确认列表只剩其他项目镜像后，执行本节固定摘要的 `docker pull`，全部 11 个基础层均从公开仓库下载并通过校验，随后重新执行无缓存构建。构建成功，镜像 ID 为 `sha256:fbfb1f8eca643b07347799a8325a66589a63c0b5df812f489aff8f51fa950746`，逻辑大小约 3.5 GB。六项 ROS 包检查均通过（`observed-pass`）。

旧的 `case6-astra-dds:humble` 及此前无标签的小车显示镜像已删除。构建后解除基础镜像的独立引用，当前仅保留一个智能小车应用镜像 `smart-car:humble`。应用镜像包含运行所需的基础层，因此仍可启动。新镜像已启动 RViz2 并用于实车地图显示。
