# 20T开发板的固定提交部署与验收

2026年12月10日，在Ascend 310B1 / 20T开发板上重新部署智能考勤机。环境为CANN 8.0.0、驱动25.2.0和`ascend`环境中的Python 3.9.25（`cpython-39-aarch64-linux-gnu`）。板端从GitHub取得源码，从Hugging Face镜像取得ONNX，并在目标板重新生成OM。

## 从固定提交下载样例

在开发机通过GitHub检出[固定提交](https://github.com/zhouxzh/Ascend310B/commit/d081bef5bd2c2f83c9001743bebdada7483f6247)。在该仓库根目录用Git生成样例文件清单，再将清单传给板端。清单只有路径、模式和Git blob摘要。

```bash
revision=d081bef5bd2c2f83c9001743bebdada7483f6247
git -c core.quotepath=false ls-tree -r "$revision" samples/case1 > github-tree.txt
```

在板端激活`ascend`，将`github-tree.txt`放到下列任务目录。在Bash执行下载命令。目标发布目录必须是新目录。下载失败或摘要不匹配时停止，检查失败路径后使用新的发布目录重试。

```bash
set -e
revision=d081bef5bd2c2f83c9001743bebdada7483f6247
root=/home/HwHiAiUser/Documents/Ascend310
release="$root/deployments/case1/20t/$revision"
task="$root/workspaces/case1/github-release-20t-$revision"
test "$(realpath -m "$release")" = "$release"
test "$(realpath -m "$task")" = "$task"
test -f "$task/github-tree.txt"
mkdir "$release"
cd "$release"
python - "$task/github-tree.txt" "$revision" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1
from pathlib import Path
from subprocess import run
import sys
from urllib.parse import quote


def download(entry):
    descriptor, name = entry.split("\t", 1)
    mode, kind, digest = descriptor.split()
    path = Path(name)
    if kind != "blob" or mode not in {"100644", "100755"}:
        raise ValueError(f"Unexpected Git entry: {entry}")
    if path.parts[:2] != ("samples", "case1") or ".." in path.parts:
        raise ValueError(f"Unexpected sample path: {name}")

    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    url = f"https://raw.githubusercontent.com/zhouxzh/Ascend310B/{sys.argv[2]}/{quote(name)}"
    run(["curl", "-fsSL", "--retry", "2", "--connect-timeout", "8",
         "--max-time", "30", url, "-o", str(partial)], check=True)
    data = partial.read_bytes()
    if sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != digest:
        raise ValueError(f"Git blob mismatch: {name}")
    partial.chmod(int(mode, 8) & 0o777)
    partial.replace(path)


entries = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
if len(entries) != 65:
    raise ValueError(f"Expected 65 sample files, got {len(entries)}")
with ThreadPoolExecutor(max_workers=8) as pool:
    list(pool.map(download, entries))
print(f"GitHub source verified: {len(entries)} files")
PY
```

开发机用同一提交运行`npm ci`、`npm test`和`npm run build`。将构建产物`frontend/dist`打包传到板端，核对两端的归档SHA-256，再解包到`$release/samples/case1/frontend`。本次前端5项测试全部通过，归档SHA-256为`8e293656ebca2ba4e0df2227a76acb191aef34a3df24a1d96af41193edda98ed`。

## 安装模型并启动应用

在板端激活`ascend`与CANN，设置`PYTHONNOUSERSITE=1`。进入`$release/samples/case1`，先验证`acl`、`cv2`、`numpy`、`fastapi`、`uvicorn`和`multipart`可导入。已有可用的无界面OpenCV时，遵循[OpenCV排障记录](04-troubleshooting.md#opencv安装冲突)，避免混装两个提供`cv2`的发行包。

按[模型下载与转换指南](08-onnx-to-om.md)下载`buffalo_s`固定修订版`4e1f33d3fe0e50a0945f3a53ab94ae8977ae7ddb`中的两份ONNX，校验SHA-256，再用`Ascend310B1`执行ATC。检测模型输入为`1×3×640×640`，特征模型输入为`1×3×112×112`。检测模型首次200秒超时，重试将单模型时限设为600秒，两份OM均转换成功。

安装OM后先执行[板端验收](03-board-acceptance.md)中的PyACL检查。确认5000端口空闲，按`v4l2-ctl --list-devices`选用实际采集设备。本次使用`/dev/video0`，在样例目录启动服务。

```bash
CASE1_CAMERA_INDEX=0 python app.py --host 127.0.0.1 --port 5000
```

## 模型与摄像头验收

| 检查 | 实测 |
| --- | --- |
| PyACL检测与特征提取 | `observed-pass`，设备0运行两份新OM，纯色输入得到0个人脸框和512维有限数值向量 |
| 页面与接口 | `observed-pass`，首页、JS、CSS和`/api/users`均返回HTTP 200，健康接口报告`ready=true`与`camera_ready=true` |
| 摄像头 | `observed-pass`，UGREEN USB摄像头从`/dev/video0`取流，应用的`/video_feed`返回HTTP 200，连续解码3帧640×480的MJPEG画面 |

板端原始记录在`workspaces/case1/github-release-20t-d081bef5bd2c2f83c9001743bebdada7483f6247/`。其中`atc-*-retry.log`记录转换，`om.sha256`记录两份产物摘要，`acl-smoke.log`和`service-smoke.log`记录推理和应用验收。识别准确率与正式打卡流程在本次复部署中未测。

本次新转换的`face_detection.om`摘要为`e8668263e8f88efaf6d0ebb376e30297c8e7d2829226ed863061524f0dad01ab`，`face_recognition.om`摘要为`5c798f7f63cf42597e8ed5cd17e8bbfbb688a00c577b8542bc0031d510f50ceb`。
