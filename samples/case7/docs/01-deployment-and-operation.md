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
| 发布目录 | `/home/HwHiAiUser/Documents/Ascend310/deployments/case7/<tier>/<release-id>` |
| 用户照片 | `/home/HwHiAiUser/Documents/Ascend310/workspaces/case7/<tier>/<release-id>/library/imports/` |
| 上传临时目录 | `/home/HwHiAiUser/Documents/Ascend310/workspaces/case7/<tier>/<release-id>/library/.upload-tmp/` |
| 运行模式 | `--backend npu --touchscreen` |
| 电子纸输出 | 默认 `dry-run` |

服务只建议部署在可信局域网。当前接口没有公网级用户认证，不要把 `7860` 端口映射到公网。

## 从固定版本部署原生模型

适用于已有 `ascend` 环境和 Case7 依赖的开发板。已在运行的课堂相册无需重装。新建版本使用独立图库，原相册与索引保持不变。以下各段在同一板端 Bash 会话中按顺序执行，失败时停止。不要在已使用的目录重复执行。镜像不可用时，可在能访问官方站的网络中设置 `export HF_ENDPOINT=https://huggingface.co`，保持提交号不变。

### 选择芯片并核对文件

[Hugging Face 模型库](https://huggingface.co/zhouxzh/smart-album-ascend310/tree/39aca8ac556fcf4232a4d4222b97c58680239e06)的标签为 `case7-native-v1.0.0`。每套约 1.03 GB，含 5 个 OM、5 个 ONNX、两个分词文件和对应登记表。另有来源说明、字节数、许可与 SHA-256。MobileCLIP 衍生模型仅供非商业科学研究与学术开发，使用前请阅读包内的 `NOTICE.txt` 和 `licenses/`。

```bash
set -e
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
TIER=8t  # 20T 改为 20t
ROOT=/home/HwHiAiUser/Documents/Ascend310
case "$TIER" in
  8t)  SOC=Ascend310B4; SUM=b6864083e28f78dfea1e2086bcb1e085cd2bdef9e81eedd6ff90994c523bf677 ;;
  20t) SOC=Ascend310B1; SUM=3b433ab042db37859287a6bd6ca64cce3ec46a0110527fc11a3e1ba6bca1a5c2 ;;
  *) exit 1 ;;
esac
npu-smi info | grep -w "${SOC#Ascend}"
PKG="$TIER-${SOC,,}-v1.0.0"
REV=39aca8ac556fcf4232a4d4222b97c58680239e06
URL="${HF_ENDPOINT:-https://hf-mirror.com}/zhouxzh/smart-album-ascend310/resolve/$REV/$PKG"
ASSET="$ROOT/assets/case7/$TIER/native-v1.0.0"
test "$(realpath -m "$ASSET")" = "$ASSET"
mkdir -p "$(dirname "$ASSET")"
mkdir "$ASSET"
cd "$ASSET"
curl -fsSL --retry 3 "$URL/SHA256SUMS" -o SHA256SUMS
echo "$SUM  SHA256SUMS" | sha256sum -c -
while read -r hash file; do
  mkdir -p "$(dirname "$file")"
  curl -fsSL --retry 3 "$URL/$file" -o "$file"
done < SHA256SUMS
sha256sum -c SHA256SUMS
```

第一条 `OK` 校验清单本身。其余 21 条校验目录中的模型、配置、来源说明和许可。若下载中断，先确认是本次新建的下载目录，再重新校验清单并从 `while` 循环继续。若校验失败，停止部署，检查镜像返回内容、板型、版本号及文件大小。不要重写校验清单。

### 取得程序并在新目录启动

这段命令从 GitHub 下载指定提交的归档，核对 Git 提交号，仅提取 `samples/case7`。保留源码自带的模型目录，改用已通过校验的原生目录。该公开提交中的启动脚本沿用旧目录，故这里直接运行 `app.py`。在可信局域网内操作，另开终端执行下节的接口检查。

```bash
D="$ROOT/deployments/case7/$TIER/native-v1.0.0"
G="$ROOT/workspaces/case7/$TIER/hf-v1.0.0"
for dir in "$G" "$D"; do
  test "$(realpath -m "$dir")" = "$dir"
  mkdir -p "$(dirname "$dir")"
  mkdir "$dir"
done
cd "$G"
SRC=9b7f87594a0bbbc9cd996572abbfe99a1052a860
curl -fsSL --retry 3 "https://codeload.github.com/zhouxzh/Ascend310B/tar.gz/$SRC" -o source.tar.gz
test "$(gzip -dc source.tar.gz | git get-tar-commit-id)" = "$SRC"
tar -xzf source.tar.gz -C "$D" --strip-components=3 "Ascend310-$SRC/samples/case7"
cd "$D"
test "$(realpath -e models)" = "$D/models"
mv -T models models-source
ln -sT "$ASSET/models" models
export SMART_ALBUM_PHOTO_DIR="$G/library"
test "$(realpath -m "$SMART_ALBUM_PHOTO_DIR")" = "$SMART_ALBUM_PHOTO_DIR"
python -c 'from model_registry import ModelRegistry; print(ModelRegistry(require_artifacts=True).ids())'
if ss -H -lnt "sport = :7860" | grep -q .; then echo "7860 已被占用"; exit 1; fi
python app.py --host 0.0.0.0 --port 7860 --backend npu --touchscreen
```

预检应列出三个模型。首次建库后用三张练习图检查 `/api/index/stats`，三个模型应各有 3 条向量。公开提交的旧版界面未分别显示新增与重复数量，20T 的健康接口可能只显示 310B，核对芯片请使用 `npu-smi info` 和新目录的 `models/registry.json`。重新启动时只需恢复上述环境和 `SMART_ALBUM_PHOTO_DIR`，进入版本目录执行最后一行，不必重新下载或创建目录。

## 使用本地调试包部署

本课使用预装的 `ascend` 环境和已校验模型。示例中的 `8t/album-v1` 对应 8T，20T 原生版使用 `20t/album-b1`。原图按板型和发行版本隔离，不自动迁移旧图库。若已有服务，用健康接口确认后直接访问，勿重复启动。

本地调试包使用板端的 `/home/HwHiAiUser/Documents/Ascend310/assets/case7/`。先按[模型准备说明](05-models-and-npu.md)准备好 `om/`、`onnx/` 和 `tokenizers/`，再按板型存放。

- 8T 使用 `8t/registry-9b7f875/models/`，登记表随代码提供，目标为 Ascend310B4。
- 20T 使用 `20t/album-b1/models/`，还要放入本次转换并通过数值校验的 `registry.json`。激活脚本从这里读取 Ascend310B1 登记表。不要把仓库的 8T 登记表复制到这个目录。

启动时程序按登记表逐项校验 SHA-256。更换 OM 后在新版本中重新导入练习图，避免沿用旧模型生成的向量。

在开发机的 Bash 中设置本次实验的目标板、档位和未使用的版本名，核对文件列表和目标路径后再应用。脚本名称沿用旧名，两种板型由目录区分。发行目录已存在或服务端口占用时停止，不覆盖现有版本。

```bash
cd samples/case7
BOARD_IP='<开发板局域网地址>'
TIER=8t           # 20T 用 20t
RELEASE=album-v1  # 20T 原生版用 album-b1
args=(--ssh-target "HwHiAiUser@$BOARD_IP" --release-id "$RELEASE"
      --remote-dir "/home/HwHiAiUser/Documents/Ascend310/deployments/case7/$TIER")
bash scripts/deploy_ascend8t.sh "${args[@]}" --dry-run
bash scripts/deploy_ascend8t.sh "${args[@]}" --apply
```

`--apply` 只传白名单内的本地调试文件，链接已准备的模型并启动服务，不能代替公开版本复现。正式复现需另行固定公开源码提交和模型版本。切换回旧版时先停本次服务，再进入原版本目录启动。

## 板端预检与启动

以下用于单独启动已备好的发行目录。若部署时已经启动，请跳到健康检查。所有硬件操作都在开发板执行。

```bash
cd /home/HwHiAiUser/Documents/Ascend310/deployments/case7/8t/album-v1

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
  --root /home/HwHiAiUser/Documents/Ascend310/deployments/case7/8t/album-v1 \
  --stop
bash scripts/run_smart_album_service.sh \
  --root /home/HwHiAiUser/Documents/Ascend310/deployments/case7/8t/album-v1
```

默认日志为 `logs/smart_album.log`，PID 文件为 `run/smart_album.pid`。重启后重新检查 `/api/health`、`/api/index/stats` 和 `/api/display/current`。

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
