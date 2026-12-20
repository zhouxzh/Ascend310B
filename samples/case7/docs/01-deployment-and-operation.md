# Case7 部署与日常运行

_面向 310B 操作者的服务部署、启动、检查和重启手册。_

---

本文是 310B 板端服务的部署和日常运维手册。完整架构、模型原理和迁移方法请阅读 [`src/experiment/case7.md`](../../../src/experiment/case7.md)。

## 运行边界

Case7 是运行在 Orange Pi AIpro / Ascend 310B 上的 FastAPI 相册服务器。手机、310B HDMI 触摸屏和远端 ESP32 通过同一个 HTTP 服务访问相册。

| 项目 | 当前约定 |
| --- | --- |
| 服务入口 | `app.py` |
| 监听地址 | `0.0.0.0` |
| 服务端口 | `7860` |
| 发布目录 | `/home/HwHiAiUser/Ascend310B/samples/case7` |
| 用户照片 | `/home/HwHiAiUser/Pictures/ai-album/imports/` |
| 上传临时目录 | `/home/HwHiAiUser/Pictures/ai-album/.upload-tmp/` |
| 运行模式 | `--backend npu --touchscreen` |
| 电子纸输出 | 默认 `dry-run` |

服务只建议部署在可信局域网。当前接口没有公网级用户认证，不要把 `7860` 端口映射到公网。

## 从固定版本部署原生模型

在开发板上使用完整的教材仓库。首次安装执行 `git clone https://github.com/zhouxzh/Ascend310B.git ~/Ascend310B`。已有仓库请核对课程指定的提交，保留本地改动。

```bash
cd ~/Ascend310B/samples/case7 || exit 1
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python scripts/download_models.py &&
python scripts/download_models.py --check
```

脚本从 `models/manifest.json` 读取[固定版本](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/b1a498e2af91da8e44aec6e7569d3c5ac743190f/case7)，按芯片选择本板文件。OM 分别保存在 `models/om/8T/` 和 `models/om/20T/`。看到本案例的算力和已校验文件数后再继续。`--check` 只在本地核对字节数和 SHA-256。镜像未同步时，执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。

需要课堂测试数据时，在同一目录运行 `python scripts/download_datasets.py`，再运行 `python scripts/download_datasets.py --check` 复核 `data/`。

启动前确认 `models/om/<算力>/registry.json` 和 `models/.active-tier` 可读。个人照片由工作台保存在 `~/Pictures/ai-album/`，版本更新时保留该目录和索引。无需将模型目录链接到仓库外。

## 板端预检与启动

以下用于单独启动已备好的发行目录。若部署时已经启动，请跳到健康检查。所有硬件操作都在开发板执行。

```bash
cd /home/HwHiAiUser/Ascend310B/samples/case7

source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh

bash scripts/collect_system_status.sh
bash scripts/run_smart_album_service.sh --root "$PWD"
```

启动脚本会在同一个 shell 中预检 `acl`、FAISS、OpenCV、FastAPI、multipart 和模型注册表，然后以 NPU 后端启动服务。不要直接在没有加载 CANN 的 shell 中运行 `python app.py`。

## 健康检查

```bash
curl http://127.0.0.1:7860/api/health
curl http://127.0.0.1:7860/api/models
curl http://127.0.0.1:7860/api/index/stats
curl -fsS -o /dev/null http://127.0.0.1:7860/
```

应至少确认：

- 服务状态为可用；
- NPU 后端已初始化；
- 需要运行的模型处于 `admitted`；
- 照片数量、可用照片数量和 embedding 数量可解释；
- 静态首页可以访问。

`npu-smi` 中的 `Health: Alarm` 只记录为诊断信息，不能单独判定服务失败。真正的阻断项是 `import acl` 失败、模型加载失败、ACL 执行失败、服务进程退出或 API 返回错误。

## 重启服务

只停止 Case7 自己的 PID，不结束其他服务：

```bash
bash scripts/run_smart_album_service.sh \
  --root /home/HwHiAiUser/Ascend310B/samples/case7 \
  --stop
bash scripts/run_smart_album_service.sh \
  --root /home/HwHiAiUser/Ascend310B/samples/case7
```

默认日志为 `docs/evidence/smart_album.log`，PID 文件为 `data/smart_album.pid`。重启后重新检查 `/api/health`、`/api/index/stats` 和 `/api/display/current`。

## 服务架构

```mermaid
flowchart LR
    accTitle: Case7 服务边界
    accDescr: 手机、触摸屏和 ESP32 通过 FastAPI 访问照片；SQLite 与 FAISS 保存索引，NPU 负责模型编码。
    phone[手机浏览器] --> api[FastAPI 7860]
    touch[310B HDMI 触摸屏] --> api
    esp[ESP32 电子相册] -->|主动 URL 拉取| api
    api --> db[(SQLite 元数据)]
    api --> faiss[(每模型 FAISS 索引)]
    api --> npu[Ascend 310B NPU]
    api --> photos[独立图库原图]
```

## 常见运维规则

- 发布前先 dry-run，再 `--apply`。
- 只在板端执行 ATC 和 ACL；开发机不安装 CANN。
- 不把个人照片、OM、数据库和报告复制进 Git。
- 不通过修改 shell 启动文件加载 CANN；启动脚本负责显式加载环境。
- 不使用服务端 CPU fallback 掩盖模型准入或 ACL 问题。
