# 实时手势识别双板模型复核

## 程序和输入

本次为离线调试（offline-bundle）。程序从 `zhouxzh/Ascend310B` 的 `4eb20121b52baf8b315ec05e2877a9e608d6e7d8:samples/case8` 导出，另加本目录上一级的 `scripts/collect_system_status.sh` 与 `scripts/check_gestures.py`。程序归档为266240字节，SHA256为 `3eee4cfe1ea0df09f358f9e2b5c9ded4924a3c611df60e37b2c160de7fc44639`。使用从HaGRID团队权重导出的模型，四份ONNX都通过静态检查，opset为13，模型内类别与标签、元数据逐项一致。后续按[上游模型列表和权重摘要](11-weight-provenance.md)核实了四个原始文件。[公开版本](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/b1a498e2af91da8e44aec6e7569d3c5ac743190f/case8)列出模型归属、上游许可和转换信息。

下列清单各列依次为字节数、SHA256和文件名。两板分别校验了全部12个文件。

```text
9327904 6b20d9077bb22e9e74cd09cfaef47e4a68d860bb3a3a32e8c9b1e36db7aec49c YOLOv10n_gestures.onnx
9327901 0dbbaaafb500d011ffd7111b4ef20cbdee58aa1eadc7dcaf4660f68f12d28cf4 YOLOv10n_hands.onnx
116349444 137f510873ea38f976a29f595f7c58f13ae41b1030fc8b406b48beb43e9bf5b3 YOLOv10x_gestures.onnx
118053480 b5712166d0ccbfa175d7beab876746cfc4677ba519a1c4ce48a5eb0091560b12 YOLOv10x_hands.onnx
282 69f2db691a40dd578993d799e3934370f913ddedabeef2f0459d57071a441156 YOLOv10n_gestures_labels.txt
282 69f2db691a40dd578993d799e3934370f913ddedabeef2f0459d57071a441156 YOLOv10n_hands_labels.txt
282 69f2db691a40dd578993d799e3934370f913ddedabeef2f0459d57071a441156 YOLOv10x_gestures_labels.txt
495 828f8e3f8621a72bf4efead4c653ca638914a964159070bdd96aacf5bbbfb211 YOLOv10x_hands_labels.txt
933 dffc1f3182648f6b1afaa08a129aecea690cc1afd45cabf57cf57899bf3ff184 YOLOv10n_gestures_metadata.json
924 7436d5d4a1a312a2dee893b862f305f0bd04a17fb547cb7f91b2b21615bbf5d7 YOLOv10n_hands_metadata.json
933 fc294b5ed6c258e5421834df3116ee60780ef067a1e95b192c2b3fed24096c73 YOLOv10x_gestures_metadata.json
1235 9fed77e6641a81935025227e52f6d8d723a9545ce8b6e0cbf846123aaf3861d3 YOLOv10x_hands_metadata.json
```

从[MediaPipe测试文件列表](https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/tasks/testdata/vision/BUILD)选择以下六张图，在每块板的独立实验目录中从 `https://storage.googleapis.com/mediapipe-assets/` 获取，置于 `inputs/`。下载后逐个核对。原图不进入仓库。

```text
71355 43fa1cabf3f90d574accc9a56986e2ee48638ce59fc65af1846487f73bb2ef24 fist.jpg
54888 240c082e80128ff1ca8a83ce645e2ba4d8bc30f0967b7991cf5fa375bab489e1 left_hands.jpg
74461 ecf8ca2611d08fa25948a4fc10710af9120e88243a54da6356bacea17ff3e36e pointing_up.jpg
54887 4b5134daa4cb60465535239535f9f74c2842aba3aa5fd30bf04ef5678f93d87f right_hands.jpg
80388 5d673c081ab13b8a1812269ff57047066f9c33c07db5f4178089e8cb3fdc0291 thumb_up.jpg
69362 84cb8853e3df614e0cb5c93a25e3e2f38ea5e4f92fd428ee7d867ed3479d5764 victory.jpg
```

## 转换和推理条件

板端工作目录为 `/home/HwHiAiUser/Documents/Ascend310/workspaces/case8/native-1213`。8T用Ascend310B4，20T用Ascend310B1。两板均为CANN 8.0.0、驱动25.2.0、Python 3.9.25、ascend环境、关闭用户站点、OpenCV 4.10.0。8T的NumPy、aiortc和av为1.22.4、1.5.0、10.0.0，20T分别为1.26.4、1.9.0、12.3.0，两端aiohttp为3.10.10。两块板均显示Health Alarm，实际执行情况单独判断。

运行 `bash scripts/collect_system_status.sh` 后检查 `docs/evidence/system-*.txt`。在工作目录内执行以下命令。首次转换因两板重启中断，不纳入性能统计。重启后重新校验，使用ATC默认精度策略，不指定额外精度参数。ATC调用包含 `--framework=5 --input_format=NCHW --input_shape=images:1,3,640,640`。两块板按同样顺序分别串行编译。脚本中的8T芯片名在20T上替换为Ascend310B1。

```bash
set -e
export SOC_VERSION=Ascend310B4
export MAX_COMPILE_CORE_NUMBER=1 MULTI_THREAD_COMPILE=0 TBE_PARALLEL_COMPILER=1
for m in models/YOLOv10{n,x}_{gestures,hands}.onnx; do
  n=$(basename "$m" .onnx)
  test ! -e "models/$n.om"
  nice -n 12 bash scripts/atc_convert.sh "$m" > "docs/evidence/$n.retry.atc" 2>&1
  python scripts/infer_om_camera.py --model "models/$n.om" \
    --warmup-runs 5 --benchmark-runs 20 --print-model-info > "docs/evidence/$n.smoke"
done
for n in YOLOv10{n,x}_{gestures,hands}; do
  python scripts/check_gestures.py "$n" > "docs/evidence/$n.results" 2> "docs/evidence/$n.errors"
done
```

第一轮20次仅检查能否执行。图表使用第二轮各模型预热5次、3组各20次的60个样本，按NumPy线性插值计算P50和P95。输入为全零的FP32张量，批次1，尺寸3×640×640。计时包括PyACL封装中的输入输出拷贝和同步执行。单图数值对照另用6张实际图片，OpenCV和ONNX Runtime算子内线程均为1。ONNX在CPU上单独作参考，不参与视频服务。每张图片提取两种后端分数最高的一行，比较其标签并计算分数差绝对值。该方法不检查所有框的匹配和定位精度。

## 双板汇总

模型列省略前缀YOLOv10。p50和p95单位为毫秒，delta为六张图最高分差的绝对值均值（百分点），same为最高分标签相同的图片数。raw、all、grouped分别为六张图中OM经过分数过滤、统一NMS和分组NMS后保留的总框数。bytes和sha256对应各板生成的OM。

```csv
board,model,p50,p95,delta,same,raw,all,grouped,bytes,sha256
8T,n_gestures,28.38,28.51,0.0629,6,6,6,6,6584052,4d5806360805bfa9d2ff490b68ac1ab9f9cec5ae17c3056792dceb1b2e35cdae
8T,n_hands,28.15,28.31,0.0424,6,6,6,6,6583949,f7c525c95bf8d163f6fa38d69c9d5a7811225ef1e1c478594153128a6940cc5a
8T,x_gestures,220.97,221.59,0.0372,6,6,6,6,66759133,9cb7b13497f02280e227fbffd43b9dba11af871b24f110082d62f36e653bf1da
8T,x_hands,222.84,223.36,0.0592,6,7,7,7,67670268,7c0e39d9a970f314f8ae700fc34aab62b5a2b24b18c34815981885478af9bb5e
20T,n_gestures,24.05,24.69,0.0629,6,6,6,6,6583997,5e86ba6422ae71d0307c7f667b81050d4ac00a50652f7e9496e35cc2a08c1aae
20T,n_hands,24.14,24.86,0.0424,6,6,6,6,6583894,0ddab91e49a869b62f161eb53adef10d68e32cbf3bfa4d86a49b7caf8bba0078
20T,x_gestures,166.86,169.57,0.0372,6,6,6,6,66758770,e82a40071dc6767999f3625232e0baf49bf1ebad60a2d4145d29c310fe65d747
20T,x_hands,169.14,172.35,0.0591,6,7,7,7,67669905,19b28f4a05dacbe734f74db6cd8a819231759de8ce16864e794bea60e5464d26
```

两板分别对握拳、点赞、食指向上、胜利手势、左手、右手六张图推理。两款 `gestures` 的最高分标签依次为 `fist, like, one, peace, palm, palm`。两款 `hands` 均给出索引0，按现有标签表显示为 `grabbing`，用途为手部定位。两板在发行目录另外使用 `--source inputs/fist.jpg --once --no-window` 复测默认模型，均返回索引14和分数0.943359375。

使用仓库根目录的 `python src/experiment/img8/plot-gestures.py` 重绘统计图。该脚本读取上表，依赖Matplotlib、Seaborn、NumPy和微软雅黑。

## 后处理与网页复核

两板都在OpenCV中运行当前 `decode_detections`，Conf为0.25，IoU为0.45。另按类别拆分同一批候选后逐组调用同一函数。人工构造两框 `[10,10,110,110]` 与 `[20,20,120,120]`，分数0.9与0.8。两框同类时三项计数为2、1、1，异类时为2、1、2。受控测试复现跨类别抑制，不把它算作自然样本漏检率。运行时代码和默认策略保持原样。

两端分别从 `deployments/case8/8t/4eb2012-lab1` 和 `deployments/case8/20t/4eb2012-lab1` 运行网页服务。测试时仅监听板端回环地址，SSH转发HTTP。用FFmpeg的smptebars生成640×480、30帧/秒、2400帧的MPEG-4文件 `pattern.avi`，标上芯片和帧号。服务使用 `--source pattern.avi --camera-width 640 --camera-height 480 --no-hardware-encode`。两板均选YOLOv10n_gestures、OpenCV、4000 kbps、推理间隔1。显式CPU libx264收到H.264视频，另选CANN VENC时均出现507018，网页停流。设备端日志位于各发行目录的 `docs/evidence/web.log`。彩条演示只验证视频通路，文件读取速度不代表USB采集帧率。截图取自网页，未向浏览器传送家庭画面。

## 新目录复核

两块板分别在 `workspaces/case8/recheck1` 获取上述 GitHub 提交。首次 HTTP/2 请求失败，改为 HTTP/1.1 后均成功。对 `scripts`、`web`、`webrtc_app`、`hagrid_yolo` 下22个运行文件逐一校验，和实际运行的程序一致。两板均使用板内已有的对应芯片原生模型，各自12项 SHA256 全部通过。该步骤验证离线模型复用。

在 `deployments/case8/<板型>/4eb2012-recheck1/reports/` 查阅 `verified`、`*.om.txt`、`bench.txt` 和 `web.log`。两块板重新下载并校验握拳图，按 n_gestures、n_hands、x_gestures、x_hands 顺序，类别编号均为14、0、14、0，得分依次约为0.9434、0.9248、0.9746、0.9434。默认模型预热5次后执行20次，8T平均28.63 ms，20T平均24.00 ms。该短测只检查运行情况，教材的性能图仍采用每板每模型60次的原记录。

FFmpeg 生成2400帧彩条，使用 CPU libx264 和默认 OM，经回环地址及 SSH 转发验证两路网页。Chrome 均显示 connected，接收尺寸640×480，浏览器帧计数均达到16，检测目标均为0。未访问摄像头。两板的 Health 仍为 Alarm，此次推理及回放均完成。

## 从 ONNX 重新编译轻量手势模型

两块板分别在 `workspaces/case8/onnx-atc1` 使用固定提交中的程序，经 SSH 端口转发从开发电脑下载 `YOLOv10n_gestures.onnx`、标签和元数据，逐一核对上述 SHA256。使用前述 ATC 参数在本机编译，详见各板的 `docs/evidence/atc.log` 和 `docs/evidence/system-*.txt`。两个 OM 的 SHA256 分别与双板汇总表中的 8T、20T 对应项相同。公开握拳图在两端均得到类别14、分数0.943359375和框坐标 (100, 70, 268, 232)。此次复核仅覆盖轻量手势模型的下载、转换和单图推理。

同用 `YOLOv10n_gestures` 和 `/dev/video0`，请求640×480、30帧/秒。20T的Logitech C922同步测试处理60帧并推理60次。编译结束后按正文异步命令复测，处理60帧，推理59次，采集13.73 FPS，推理13.50 FPS，平均NPU耗时31.67毫秒。8T的Jieli USB Composite Device能枚举，首帧等待超时，异步复测0帧。检查了MJPG、YUYV及低分辨率，未确定根因。同步记录在工作目录 `docs/evidence/camera.txt`，异步记录在对应发行目录 `docs/evidence/camera-async.txt`。相机测试只在板端无窗口执行，不保存帧。

以下三张截图位于 `src/experiment/img8/`。前两张为合成片源，第三张仅截取20T的编码错误提示。

```text
104923 dca0b8ac762a3a8b7be0f90a90fcd9e0bd50c80e401f94f68328e86b1bd5d39e gesture-20t.jpg
105203 e7dde7ae9e62f8c7bdcd76de7d3093de5ddff7fff12a9e87099f9b72291ebb63 gesture-8t.jpg
14762 1ee1d2fbaa23b495731bd3e070327a10213425a09c25845549cdb3faae778e56 gesture-venc.jpg
```
