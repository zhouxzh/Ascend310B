# 案例 8：实时手势识别

本案例在8T（Ascend310B4）和20T（Ascend310B1）上运行HaGRID YOLOv10手势
检测模型：摄像头帧由 ACL/OM 在 NPU 上推理，结果绘制后通过 H.264/WebRTC
发送到浏览器。

## 下载并核对板端模型

在 `~/Ascend310B/samples/case8` 激活 `ascend` 并加载 CANN。脚本根据本板算力下载[教材模型仓库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/main/case8)，默认选择运行所需的文件。另需 ONNX 时执行 `python scripts/download_models.py --onnx`。

```bash
python scripts/download_models.py
python scripts/download_models.py --check
```

镜像未同步时，执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。`--check` 按 `models/manifest.json` 离线校验大小和 SHA-256。

需要手势测试数据时，执行 `python scripts/download_datasets.py` 从[教材数据集仓库](https://huggingface.co/datasets/zhouxzh/Ascend310B-Datasets/tree/main/case8)取得 HaGRIDv2 索引并按索引获取原作者图片，再执行 `python scripts/download_datasets.py --check` 离线校验。石头剪刀布练习包使用 `--subset rps100`。

## 目录

```text
case8/
├── hagrid_yolo/       # 预处理、检测器、ACL/ONNX 后端和后处理
├── webrtc_app/        # CANN VENC、DVPP JPEGD、V4L2 采集
├── scripts/            # ONNX/OM 推理、ATC 和 WebRTC 入口
├── web/                # 浏览器页面
├── models/             # ONNX/OM/标签/元数据（模型文件不提交）
└── docs/               # 教程配套工程文档
```

详细设计和程序解析从 [工程文档入口](docs/README.md) 开始；教材说明见
[`src/experiment/case8.md`](../../src/experiment/case8.md)。

## 环境

- Ascend 310B4 / 8T 开发板和 USB 摄像头
- CANN、驱动和固件已在板端安装
- Python 环境包含 `acl`、OpenCV、aiortc、PyAV 和 NumPy
- 模型输入为静态 `1x3x640x640`

当前已验证的运行范围、CANN VENC 限制和系统版本对照见
[问题与版本兼容性](docs/05-known-issues-and-version-compatibility.md)。

## 不接摄像头检查程序

进入 `samples/case8`，在已安装 NumPy、OpenCV 和 pytest 的环境运行 `python -m pytest -q`。测试使用合成图像和临时标签文件，检查模型配套文件、颜色通道、缩放补边、检测框还原和空结果。无需下载模型。

## 摄像头权限

官方昇腾 310B 系统通常把 V4L2 摄像头节点设置为 `root:video`、`0660`。
先检查当前用户实际访问权限。只有确认缺少组权限时才请管理员执行以下命令。

```bash
sudo usermod -aG video "$(id -un)"
```

执行后退出当前 SSH 会话并重新登录。根据官方 Atlas 开发板的实际验证，随后还要
拔下并重新插入 USB 摄像头，让 UVC 设备重新初始化；否则用户组已经更新，旧的
摄像头设备会话仍可能在打开视频流时超时。完成重新插拔后再确认：

```bash
id "$(id -un)"
ls -l /dev/video0 /dev/video1
```

`id` 输出中应包含 `video`。`/dev/video0` 通常是真实的视频采集节点，
`/dev/video1` 可能是 UVC metadata 节点；case8 默认使用 `/dev/video0`。
不要使用 `chmod 666` 临时放开设备权限，也不要把 metadata 节点作为视频源。

## 官方 Atlas 开发板验证

当前代码已经在官方 Huawei Atlas 开发板上完成验证。可复核的板端基线如下：

| 项目 | 已验证值 |
| --- | --- |
| 板卡/芯片 | Huawei Atlas，Ascend 310B4 |
| `npu-smi` 产品标识 | `Atlas 200I A2` |
| 系统 | Ubuntu 22.04.5 LTS |
| 内核 | `6.6.0-72.0.0.76.h914.eulerosv2r15.ascend.aarch64` |
| 固件 | `7.8.0.5.216` |
| 驱动包 | `25.5.0`，内部版本 `V100R001C23SPC005B219` |
| CANN | `9.2.0-beta.2` |
| `npu-smi` | `25.5.0`，Ascend 310B4 Health OK |

板端安装目录没有单独名为 `HDK` 的版本字段，因此不把固件、驱动或 CANN
误称为 HDK 版本；上表是本次验证使用的完整软件栈基线。完成 `video` 组配置、
重新登录和摄像头重新插拔后，case8 已确认可以使用 CANN VENC 进行 H.264
硬件编码，并通过 WebRTC 连续推流；OM 推理仍在 NPU 上执行。VENC 失败时不会
自动回退到 CPU 编码。

## 快速部署

新板按[部署与测试](docs/04-deployment-and-testing.md)从固定Git提交获取程序并核对模型清单。Git不包含模型。按[ONNX 下载说明](models/README.md)取得模型、标签和元数据，在目标板上用 ATC 转换。已准备好OM后，在板端执行以下命令。20T将目录中的8t改为20t，发行版本按实际安装填写。

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
cd ~/Ascend310B/samples/case8 || exit 1
python scripts/download_models.py --check
v4l2-ctl --list-devices
```

只有ONNX时，先在当前案例目录按[模型转换](docs/03-model-dataset-and-conversion.md)指定目标芯片，验证后再部署。

先做 OM 推理冒烟：

```bash
python scripts/infer_om_camera.py \
  --benchmark-runs 20 --warmup-runs 5 --print-model-info
```

启动 WebRTC 服务：

```bash
python scripts/webrtc_om_app.py
```

浏览器打开服务打印的地址，默认端口从8080开始。填写实际USB采集节点，然后点击「开始」。

## 编码器行为

网页默认选择 `CANN VENC`。选择该模式后，ACL 不可用、VENC 通道创建失败或
单帧编码失败都会明确报错并停止连接，程序不会自动回退到 CPU。

只有在明确测试 CPU 编码时，才选择网页中的 `CPU libx264`，或使用：

```bash
python scripts/webrtc_om_app.py --no-hardware-encode
```

该选项只替换 H.264 编码，OM 推理仍然在 NPU 上执行。

## 常用参数

```bash
python scripts/webrtc_om_app.py \
  --model "models/om/$(cat models/.active-tier)/YOLOv10n_gestures.om" \
  --source /dev/video0 \
  --camera-width 1280 --camera-height 720 --camera-fps 30 \
  --camera-backend opencv --camera-fourcc MJPG \
  --infer-every-n 1 --bitrate-kbps 4000
```

模型输入尺寸在导出时固定。摄像头分辨率、推理间隔、码率、
置信度和 IoU 可以按测试需要调整。

## 服务检查

```bash
curl http://127.0.0.1:8080/health
curl http://127.0.0.1:8080/models
curl http://127.0.0.1:8080/stats
```

`/health` 的 `status=ok` 只表示 HTTP 服务在线，不能代替 CANN VENC 视频
连接验收。完整测试顺序见 [部署与测试](docs/04-deployment-and-testing.md)。

## 文档入口

- [项目设计](docs/01-project-design.md)
- [程序解析](docs/02-program-analysis.md)
- [模型、数据集与转换](docs/03-model-dataset-and-conversion.md)
- [部署与测试](docs/04-deployment-and-testing.md)
- [问题与版本兼容性](docs/05-known-issues-and-version-compatibility.md)
