# case8 部署与测试

## 🖥️ 推荐环境

case8 的硬件相关操作必须在 Ascend 310B 开发板上执行。本地 Windows 工作
区只负责源码、文档和模型准备，不能在本地运行 ACL、ATC、DVPP、VENC 或
`npu-smi`。

| 项目 | 推荐/已验证值 |
| --- | --- |
| 板卡 | Orange Pi AI Pro，或官方 Huawei Atlas，按Ascend310B4 / 8T和Ascend310B1 / 20T分别选择模型 |
| 板端地址 | 使用实际网卡地址和服务打印的端口 |
| 部署目录 | `/home/HwHiAiUser/Documents/Ascend310/deployments/case8/<板型>/<版本>` |
| 摄像头 | `/dev/video0`，优先 MJPG |
| 模型输入 | 静态 `1x3x640x640` |
| 默认服务 | `0.0.0.0:8080` |
| 推荐旧系统 | `20241128`；CANN 8.0 的 case8 运行已验证 |

完整版本对照和 VENC 限制见 [问题与版本兼容性](05-known-issues-and-version-compatibility.md)。

## 📷 摄像头权限与重新初始化

先用 `v4l2-ctl --list-devices` 核对USB节点和当前用户的访问权限。只有访问被拒绝且确实缺少用户组权限时才请管理员操作。以下为官方Atlas上的处理示例。

```bash
sudo usermod -aG video HwHiAiUser
# 退出当前 SSH 会话后重新登录
# 重新登录后拔下并插回 USB 摄像头，让 UVC 设备重新初始化
id HwHiAiUser
ls -l /dev/video0 /dev/video1
```

`id` 输出应包含 `video`。重新插拔用于让 UVC 设备重新初始化；在本次官方
Atlas 验证中，缺少这一步会出现首帧等待超时。`/dev/video0` 是实际视频采集
节点，`/dev/video1` 可能是 metadata 节点。不要使用 `chmod 666` 替代用户组
配置，也不要把 metadata 节点作为视频源。

## 📦 获取源码和模型

课堂已准备好模型时，直接检查下一节中的发行目录。自行复现时，先在板端独立工作目录提取固定版本的代码。以下示例需要 Git，目录已存在时停止，避免覆盖之前的实验。

```bash
(
  set -e
  TASK=/home/HwHiAiUser/Documents/Ascend310/workspaces/case8/source-3a27fb1
  REV=3a27fb1c4d4b0c7e557236602e187eb31e47cd83
  test "$(realpath -m "$TASK")" = "$TASK"
  mkdir -p "$(dirname "$TASK")"
  mkdir "$TASK"
  cd "$TASK"
  git init source
  git -C source remote add origin https://github.com/zhouxzh/Ascend310B.git
  git -C source config http.version HTTP/1.1
  git -C source config remote.origin.promisor true
  git -C source config remote.origin.partialclonefilter blob:none
  git -C source fetch --depth=1 --filter=blob:none origin "$REV"
  test "$(git -C source rev-parse FETCH_HEAD)" = "$REV"
  git -C source archive -o "$TASK/case8.tar" "$REV:samples/case8"
  git -C source show "$REV:samples/download_case_models.py" > download_case_models.py
  tar -xf case8.tar
)
```

固定版本包含运行程序和 ATC 脚本。若 Git 报 HTTP/2 framing 错误，检查上述仓库是否已单独设置 HTTP/1.1，随后只重试获取和提取步骤。

上面的括号结束后会返回原目录。在同一个终端进入工作目录，执行从同一提交提取的脚本。只练习 ATC 时跳过以下下载步骤。

```bash
cd /home/HwHiAiUser/Documents/Ascend310/workspaces/case8/source-3a27fb1 || exit 1
TIER=8T  # 20T 开发板改为 20T
python download_case_models.py --case 8 --tier "$TIER" --output models
python download_case_models.py --case 8 --tier "$TIER" --output models --check
```

默认下载四套模型。安装时若需要全部四套，按下一节注释修改 `names`。若只下载 ONNX，核对摘要后按[板端转换](03-model-dataset-and-conversion.md)编译为本机 OM。8T 使用 Ascend310B4，20T 使用 Ascend310B1。

模型、数据集和运行报告不进入 Git。保留上游来源、文件大小、SHA256、芯片型号和转换参数。

### 从工作目录安装到新版本

以下示例以8T为例。20T把 `tier` 改成 `20t`，并用310B1生成的OM。先在工作目录的 `models/` 中准备好转换后的文件。逐个检查 ATC 结果。下面生成的清单只检查复制前后是否一致。

```bash
(
  set -e
  base=/home/HwHiAiUser/Documents/Ascend310
  tier=8t
  task=$base/workspaces/case8/source-3a27fb1
  dest=$base/deployments/case8/$tier/3a27fb1-study1
  test "$(realpath -m "$task")" = "$task"
  test "$(realpath -m "$dest")" = "$dest"
  cd "$task"
  names=(YOLOv10n_gestures)
  # 四个模型均已准备好时改用 names=(YOLOv10{n,x}_{gestures,hands})
  (cd models
   for name in "${names[@]}"; do
     sha256sum "$name.om" "${name}_labels.txt" "${name}_metadata.json"
   done) > copy.sha256
  mkdir -p "$(dirname "$dest")"
  mkdir "$dest"
  tar -xf case8.tar -C "$dest"
  mkdir -p "$dest/models"
  for name in "${names[@]}"; do
    cp "models/$name.om" "models/${name}_labels.txt" \
      "models/${name}_metadata.json" "$dest/models/"
  done
  cp copy.sha256 "$dest/models/SHA256SUMS"
  cd "$dest/models"
  sha256sum -c SHA256SUMS
)
```

下文进入发行目录时，将 `4eb2012-lab1` 换成新建的 `3a27fb1-study1`。固定提交中的旧转换程序不会阻止覆盖，务必使用空工作目录。

## 🧪 激活板端环境

```bash
# 在板端执行，20T将路径中的8t替换为20t，版本名按实际部署填写
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
cd /home/HwHiAiUser/Documents/Ascend310/deployments/case8/8t/4eb2012-lab1 || exit 1
```

在同一个终端确认Python来自ascend环境并检查模型文件。 依赖清单固定了 aiortc 1.9.0 和 av 12.3.0，20T使用该组合。8T实测环境为 aiortc 1.5.0 和 av 10.0.0。保留能正常运行的环境，不能从该结果推断8T已验证清单中的所有版本。

```bash
python -c "import acl; print('acl import ok')"
ls -l models/*.om models/*_labels.txt models/*_metadata.json
```

## 🔬 最小测试顺序

### OM 加载和 benchmark

```bash
python scripts/infer_om_camera.py \
  --benchmark-runs 20 \
  --warmup-runs 5 \
  --print-model-info
```

通过标准：能够加载 OM，打印输入输出信息和延迟统计；这只验证 ACL 推理。

### 摄像头推理

```bash
python scripts/infer_om_camera.py \
  --source /dev/video0 \
  --camera-width 1280 \
  --camera-height 720 \
  --camera-fps 30 \
  --max-frames 60 \
  --no-window
```

通过标准：处理指定帧数并打印统计信息，退出时释放摄像头和 ACL 资源。

### 摄像头格式检查

```bash
v4l2-ctl --device=/dev/video0 --list-formats-ext
```

优先选择支持 1280x720@30 的 MJPG；程序日志和 `/stats` 中的实际 FourCC
才是最终采集模式，不以请求参数代替实际结果。

### WebRTC 服务

```bash
python scripts/webrtc_om_app.py
```

浏览器访问服务打印的局域网地址，以下检查使用实际端口。

1. 页面能加载模型列表。
2. 选择模型、摄像头后端，在「摄像头」文本框填入采集节点。
3. 选择 `CANN VENC` 并点击「开始」。若测试软件编码，单独选择 `CPU libx264`，分别记录。
4. `/stats` 出现实际编码状态、采集帧率和推理指标。
5. 视频连续运行后正常停止，日志没有未释放资源错误。

服务端接口可用 `curl` 检查：

```bash
curl http://127.0.0.1:8080/health
curl http://127.0.0.1:8080/models
curl http://127.0.0.1:8080/stats
```

`/health` 返回 `status=ok` 只证明 HTTP 服务在线；不能替代一次真正的
CANN VENC 视频连接验收。

## 🧰 常用启动参数

```bash
python scripts/webrtc_om_app.py \
  --model models/YOLOv10n_gestures.om \
  --source /dev/video0 \
  --camera-width 1280 \
  --camera-height 720 \
  --camera-fps 30 \
  --infer-every-n 1 \
  --bitrate-kbps 4000
```

`--camera-backend` 可选 `opencv` 或 `dvpp`；`--camera-fourcc` 可选 `MJPG`、
`YUYV` 或 `DEFAULT`；`--conf` 和 `--iou` 控制后处理；模型输入尺寸不在
这些参数中，因为它由 OM 固定。

只有在明确测试 CPU 编码时使用：

```bash
python scripts/webrtc_om_app.py --no-hardware-encode
```

这仍然使用 NPU 做 OM 推理，只替换 H.264 编码器。CANN VENC 失败时程序不
会自动执行这条路径。

## ✅ 验收项目

| 层级 | 通过信号 |
| --- | --- |
| 环境 | CANN 已加载，`import acl` 成功 |
| 模型 | OM 加载、输入输出形状和 benchmark 正常 |
| 摄像头 | 实际 FourCC、分辨率和帧率可见，能处理 60 帧 |
| WebRTC | Offer/Answer 成功，浏览器收到 H.264 |
| 持续运行 | 视频连续运行，`/stats` 持续更新 |
| VENC 失败路径 | 页面显示明确错误，连接停止，未切换 CPU |

每次测试应保存命令、时间、环境版本、模型哈希和关键日志。不要用 CPU
编码通过替代 CANN VENC 验收。
