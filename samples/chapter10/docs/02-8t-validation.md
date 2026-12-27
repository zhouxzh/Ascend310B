# Ascend310B4（8T）区域告警开发验证

## 验证范围

2026-12-27 在板端工作目录 `/home/HwHiAiUser/Ascend310B/samples/chapter10` 运行。代码为未发布的离线调试包，板端已有仓库的基准提交为 `ec62dee6db3fb9d307ab05e9bf8c9c2f068d5b43`。此次使用板端现有模型，没有重新下载或转换，无法从实物摘要单独还原下载当时的远端修订。结果仅适用于本次组合，不作为公开版本复现证据。

- 系统为 Ascend310B4、CANN 8.0.0、驱动 25.2.0。设备报告 `Health: Alarm`。保留该状态，另行检查模型调用、设备计数、输出与退出码。
- 统一环境为 ascend，Python 3.9.25，ABI 为 `cpython-39-aarch64-linux-gnu`，用户包已隔离。PyACL 来自 CANN，NumPy 1.26.4。板上实际使用 opencv-python-headless 4.10.0.84，与工程建议的 opencv-python 4.11.0.86 不同，未替换环境。
- 复用案例 2 的 `om/8T/ssd300_resnet50.om`。文件为 47534263 字节，SHA-256 为 `9ec2daaede1211be957ebbb90ccebbd04953a40de104bbf96bef04ae042c4cac`。模型精度策略未另行核实。
- 板端 `docs/evidence/system-20261227-220036.txt` 保存运行前状态。以下报告相对于板端 `docs/evidence/8T/debug-20261227/`。文件清单为 `board.json`，对照清单为 `controller.json`。初次跨平台核对报告案例 2 的 manifest 字节不同，确认控制端 CRLF 转 LF 后与板端摘要一致，目标模型条目相同。未改写共用清单。板端实物与板端清单复核通过。

## 功能与回归

**observed-pass**。10 项单元与组合测试通过。合成回放在 1200、3400 ms 各确认一次。单独改为 800 ms 确认后没有事件，程序按预期拒绝。恢复默认配置后，两次确认重新出现。交换左右边界的配置在加载模型之前被拒绝。见 `unit.log`、`base.json`、`long.json`、`restored.json` 和 `rejection.log`。该练习只覆盖规则恢复。

**observed-pass**。使用 C922 的 `/dev/video0`，实际图像 640×480，V4L2 报告 MJPG、30 FPS、缓冲数 1。执行 `python app.py --camera 0 --frames 10` 的有限帧路径，加载设备 0，输入 300×300，返回形状 (1, 4, 8732) 和 (1, 81, 8732)。见 `smoke.log` 和 `smoke.jsonl`。三个采样进程 PID 分别为 3970、4259、4545，采样时 AICore 使用率分别为 29%、47%、38%。这些瞬时读数不代表整轮平均负载。

**observed-pass**。在板端回环地址访问首页、健康接口、JPEG 和事件接口。可解码尺寸为 640×480 的图像。第一轮检查时处理数从 144 增至 158，重新启动后从 104 增至 117。两次历史事件列表为空。见 `http.log` 和 `restarted-http.log`。未保存摄像头画面，未通过浏览器检查真实画面。

## 固定视频与事件写入

使用案例 2 的 OpenCV 示例 `data/demo/vtest.avi`，SHA-256 为 `45cddc9490be69345cbdab64ca583be65987e864ca408038e648db99e10516cf`。取前 150 帧，按 10 FPS 视频时间逐帧执行 NPU 检测，无应用队列覆盖。默认区域与阈值下，前七帧的区域人数依次为 2、2、1、2、2、2、1。第一帧为 0 ms，第七帧为 600 ms，触发一条记录，确认人数 1。通过事件接口读取内存 SQLite 中的唯一记录，不污染现场数据库。

原始实验见 `video.py` 和 `video.log`。首次启动验证脚本时单独赋值 PYTHONPATH 遮蔽了 CANN 路径，导入 acl 失败。保留原有搜索路径后运行成功。可在第 10 章目录执行 `python scripts/check_video.py` 复测。无需打开摄像头。视频未标注，不据此报告准确率或实时帧率。

**observed-pass**。单独运行 `python scripts/check_video.py` 复测，前七帧计数、确认时刻和写入条数与第一次一致，见 `video-repeat.json`。该验证脚本在初始文件清单生成后增加，脚本 SHA-256 为 `258aa2c2a11e5068e546691ba60c6918ede974b8e4a5832832e3bc9471a67e9d`。

## 摄像头性能

每轮独立启动 `python app.py --camera 0 --frames 350 --report "$E/run1.jsonl"`，逐轮替换编号，用 `python benchmark.py "$E/run1.jsonl" --warmup 50` 汇总。E 为本次证据目录。预热后每轮处理 300 帧。用相邻完成时间计算帧率，各项 p95 独立取升序第 285 项。第一轮另有一次 HTTP 检查。现场内容随时间变化，各轮都没有触发新事件。

| 轮次 | 采集 | 覆盖 | 处理 FPS | 排队 p95（ms） | 后端 p95（ms） | 读帧至编码 p95（ms） | 读帧至发布 p95（ms） |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 556 | 256 | 8.092 | 20.855 | 100.509 | 144.024 | 144.309 |
| 2 | 553 | 253 | 8.133 | 20.460 | 100.225 | 143.022 | 143.245 |
| 3 | 551 | 251 | 8.162 | 20.605 | 99.864 | 142.736 | 142.998 |

**observed-fail**。按教材示例目标 25 FPS、读帧至编码 p95 小于 80 ms 判定，三轮均未达标。后端计时包含模型执行和数据拷贝。覆盖率是程序覆盖的帧数除以读到的帧数。不能把未处理的所有摄像头帧都归为应用覆盖。原始数据见各轮 `runN.jsonl`、`runN.summary`、`runN.smi`、`runN.proc`、`runN.log`。

## 连续运行与退出

**observed-pass**。另起进程 5103，执行 1200 帧连续采样。首帧读取至末帧编码约 147.85 秒。扣除 50 帧预热后，1150 帧处理速率为 8.119 FPS，读帧至编码 p95 为 142.888 ms。共采集 18 个进程 RSS 样本，范围为 607116～607464 KiB。进程正常结束，端口 7810 和摄像头均已释放。见 `steady.jsonl`、`steady.summary`、`steady.rss`、`steady.log` 及 `after.smi`。短时采样不能证明长时间无泄漏。

**untested**。真人按规定路线进入、离开、遮挡和再次进入的现场验收，带标注的准确率评估，长时间稳定性，完整软件版本回滚及 20T 验证均未由本次记录覆盖。
