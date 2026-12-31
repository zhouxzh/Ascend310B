# 第10章：AI项目工程化与交付

这个实验把人员检测框转换为区域占用事件。普通计算机用标准库回放规则，安装 NumPy 后还可以对照两种解码实现。实时服务只在昇腾 310B 上执行。请保留同一仓库中的 `samples/common/` 与 `samples/case2/`。以下命令从 `samples/chapter10/` 执行。

## 先在普通计算机上验证规则

使用 Python 3.9 或更高版本。下列操作不启动摄像头，不加载 PyACL，也不下载模型。

```bash
python -m unittest discover -s tests -v
python replay.py --output outputs/base.json
python replay.py --hold-ms 800 --baseline outputs/base.json --output outputs/long.json
```

默认序列在 1200 和 3400 ms 确认两次。最后一条是故意失败的实验，预期没有告警并返回退出码 1。用下面的命令复测原始配置。

```bash
python replay.py --baseline outputs/base.json --output outputs/restored.json
python scripts/download_models.py --list
python release.py --tier 8T --create outputs/inventory-8T.json
python release.py --tier 8T --check outputs/inventory-8T.json
```

清单练习只核对源文件和模型元数据。报告和清单不覆盖已有文件，重复操作需换用新文件名。自定义回放可用 `--input` 指向合成序列，或用 `--config` 指向配置副本。时间戳为严格递增的毫秒值，框使用原图像素坐标。每条 `expected` 依次给出时刻、人数、状态和新事件（无事件为 null）。报告中的 `first_change` 给出第一处差异。旧版只含 expected_ms 的样例须补齐逐帧预期。

## 在开发板准备环境与模型

使用已配置的 `ascend` 环境和板载 CANN。依赖见 `requirements.txt`，PyACL 由板端环境提供。使用已核对来源的完整仓库，在同一终端中执行以下命令。

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
cd ~/Ascend310B/samples/chapter10
python -c "import sys,site,sysconfig,acl,cv2,numpy; print(sys.version,sysconfig.get_config_var('SOABI'),site.ENABLE_USER_SITE,acl.__file__,cv2.__version__,numpy.__version__)"
python scripts/download_models.py
python scripts/download_models.py --check
python -m unittest discover -s tests -v
```

核对 Python 3.9.25、aarch64、用户包隔离和实际导入位置。两次实测中 8T 和 20T 的 NumPy 分别为 1.26.4 和 1.22.4，均使用 opencv-python-headless 4.10.0.84。requirements.txt 给出 8T 的复现版本，已有可用的 cv2 时不要再叠加安装另一个 OpenCV 包。模型取自教材模型库 main，默认经 hf-mirror.com 下载，复用案例 2 的分档文件，不改写其活动档位。

省略 `--profile` 时默认运行 baseline。下载器支持 `--tier 8T`、`--tier 20T`、`--onnx`、`--all`、`--list`、`--missing-only` 和离线 `--check`。未指定 profile 的 all 和 list 覆盖全部模型并去重。启动服务时重新识别设备并校验 OM。

批量验收从当前样例脚本的位置定位仓库。也可使用另一处完整检出进行隔离复测，保留同一仓库中的 `samples/common/` 和 `samples/case2/`。

## 直接运行摄像头示例

连接 USB 摄像头，确认已安装 `v4l2-ctl`。从相机原设置开始。

```bash
python scripts/download_models.py --profile lut
python app.py --profile lut --camera 0
```

在开发板打开 `http://127.0.0.1:7810/`。看到画面和处理计数后，进入黄色区域并停留，观察人数、状态与新增记录。Ctrl+C 退出。没有摄像头时，先执行 `python scripts/check_video.py --prepare-only`，再执行 `python scripts/check_events.py --profile lut`。正常时最后一行的 delays_ms 为 [600, 600]。

要自动连跑三轮，可用 `python scripts/run_acceptance.py --suite performance --profile lut`。每轮 350 帧。详见[实验步骤](docs/01-acceptance.md)与[双板数据](docs/06-v23-board-validation.md)。

## 对照教学版与优化版

教学基线 baseline 采用 ResNet-50。r18 和 optimized 共用 ResNet-18，后者增加人员候选预筛。lut 在预筛基础上使用归一化查表，要求同步更新案例 2 的 ssdlite/backend_base.py。fast 和 v2 分别用于 MobileNetV3 Small 0.5 与 MobileNetV2 0.5 反例实验。

先准备 OpenCV 视频。以下首条命令会检查案例 2 的 data/demo/vtest.avi，仅在缺失时从 OpenCV 上游下载。若校验失败，请保留原件并核对来源。准备视频不需要摄像头。

```bash
python scripts/check_video.py --prepare-only
python scripts/download_models.py --profile optimized
python scripts/check_video.py --profile optimized
python scripts/check_events.py --profile optimized
python scripts/measure_capture.py
python app.py --profile optimized --camera 0 --frames 350 --report docs/evidence/opt01.jsonl
python benchmark.py docs/evidence/opt01.jsonl --warmup 50
```

采集实验要求相机空闲并且已有 v4l2-ctl。支持 exposure_auto_priority 时，采集脚本依次测原值、0 和恢复后的值。否则仅测原生模式。复现 C922 固定节奏实验时给 app.py 增加 `--fixed-cadence`，正常退出时还原，异常断电或强制结束后复查相机控制。测 lut 时替换 profile 和报告名。批量复测见[验收步骤](docs/01-acceptance.md)。

## 交接和回退

按顺序执行，20T 请把 T 改为 20T。重复建快照使用新版本名。drill 只启动自己的有限帧子进程，写入 `data/demo.sqlite3`，保留历史行。运行快照以 Ctrl+C 停止。

```bash
T=8T
python release.py --tier "$T" --stage base01 --require-model
python release.py --tier "$T" --stage opt01 --profile optimized --require-model
python operate.py check opt01
python operate.py drill base01 --candidate opt01 --port 17811 --inject-miss
python operate.py drill base01 --candidate opt01 --port 17811
python operate.py run opt01
```

故障注入只对演练候选生效，在推理后清空检测框。检查最后一行 JSON，预期故障应同时满足 candidate.passed 为 false、restored.passed 和 drill_passed 为 true。正常切换时三者均应为 true。非预期失败返回非零退出码。支持十帧演练的 2.2 快照可与 2.3 快照配合使用。

check 校验代码和快照内的模型元数据，run 与 drill 还校验设备档位和 OM 实物。快照不复制 OM，替换模型前须另行保存可恢复的原件。若要恢复教学版本，先停止本次启动的服务，确认端口和相机空闲，再执行 `python operate.py run base01`。跨数据库结构的迁移需要另行验证备份和恢复。

## 用固定行人视频核对告警

完成上面的准备步骤后，在板端执行 `python scripts/check_video.py`。程序校验视频摘要，逐帧推理，用视频时间判断事件并写入内存数据库。默认规则下，第七帧应确认一条事件。passed 表示业务验收结果，matches_8t_event 只用于对照历史事件。该检查不使用摄像头，不评估实时吞吐量。参见[分档复测记录](docs/04-board-validation.md)。

## 运行和观察

确认摄像头没有被其他服务占用，并在获准的演示场景下运行。先做有限帧测试，再启动持续服务。

```bash
python app.py --camera 0 --frames 10
python app.py --camera 0 --port 7810
```

开发板本机打开 <http://127.0.0.1:7810/>。远程工作站可另开终端，使用实际 SSH 别名建立转发，例如 `ssh -N -L 7810:127.0.0.1:7810 ascend8t`，再访问同一地址。服务不对外网监听。按 Ctrl+C 结束服务，单独关闭浏览器不会停止采集。

1. 确认 `/api/health` 从首帧前的 503 变为 200，处理数持续增加，宽高与实际输入相符。
2. 在黄框外经过，检查人数为零。在区域内持续停留超过确认时间，观察绿色人框和新事件编号。
3. 离开后在冷却到期前返回，确认没有新增事件。再次离开并等待冷却结束，持续进入后应出现下一条记录。
4. 在 `/api/events` 核对最近 20 条。事件保存在 `data/events.sqlite3`，预览只保留在内存中。短测也会产生真实事件，以新增编号区分轮次。

## 处理常见故障

- 模型校验失败时先核对设备档位、清单和文件，不覆盖可疑文件。
- 摄像头无法打开时检查实际设备编号和占用情况。通过 `--camera` 选择设备，读取失败后先排除故障再重新启动。
- 首帧之后健康接口返回 503 时检查主循环、采集和 age_ms。相机模式从读帧完成时计时，演练模式从发布时间计时，达到 3000 ms 即过期。连接失败时另查进程是否已经退出。
- 画面有人却没有告警时先核对底边中点、分数、相邻观测间隔和冷却状态，再核对数据库是否可写。

[工程文档与验收步骤](docs/README.md)
