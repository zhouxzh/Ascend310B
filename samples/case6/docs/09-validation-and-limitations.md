# 验证与限制

本页汇总本轮的本地与 8T 板端验证状态，以及当前仍不能声称的结论。R550 的发布判断见[发布审查](11-release-readiness.md)，已登记的问题见[问题台账](10-troubleshooting.md)。

2026-12-20 七模型移动三维对照已在 8T 实车完成，每轮完成两个探索目标、返航及独立 OctoMap 保存，原生会话退出码均为 0。各轮推理、资源、地图体素、返航独立测量及 RViz2 图见[实车语义导航集成记录](23-r550-semantic-navigation-integration.md)。本次为开发调试部署，真实场景语义标注精度及发布复现仍待专项验证。

## 道路感知双板历史启动与 NPU 验收

### 双板启动

| 检查项 | 8T | 20T |
| --- | --- | --- |
| SoC | `Ascend310B4` | `Ascend310B1` |
| CANN | 8.0.0 | 8.0.0 |
| 驱动 | 25.2.0 | 25.2.0 |
| Python | 3.9.2 | 3.9.2 |
| Gradio 启动与首页 HTTP | 成功，200 | 成功，200 |
| 启动时下载 ResNet18 CPU 权重 | 成功 | 成功 |

表中 Python 是当次记录所用版本。两块板当时均显示 `Health: Alarm`，启动结果按实际 HTTP 响应记录。该轮检查没有上传道路图像，证据覆盖服务启动和页面打开。原登记的两张截图内容相同，教材中的道路感知页面图保留一张作操作示意。

### NPU 分类记录

使用[同一版程序](https://github.com/zhouxzh/Ascend310B/tree/b6d6bb8da28e280917afccea116650dc19574546/samples/case6)和各自的原生 OM 再做一次检查，8T 与 20T 都将测试图送入 NPU 完成分类。复测使用 `ascend` 环境和 Python 3.9.25。早期环境矩阵中 8T 与 CANN 8 的组合曾标为待复测，阅读时要区分这两次记录。默认模型的五类分类头未经训练，该次验收未提供同条件推理时延或场景准确率。后续固定输入性能见[完整模型实测记录](15-r550-npu-multisensor-model-plan.md)。

本轮 更新：板端单分辨率 5 cm 和 2.5 cm 的静止建图对照已完成，两轮退出码均为 0、底盘非零发送帧皆为 0。2.5 cm 建图保留 80×60 点云，导航点云实测 6.95 Hz（5 cm 为 6.99 Hz），OctoMap 平均 CPU 为 10.48%（5 cm 为 3.56%），无线接口发送约 1.221 Mbit/s（5 cm 为 1.183 Mbit/s）。该结果支持选定 2.5 cm 精细建图教学实验配置；5 cm 移动任务已经完成五目标及返航，2.5 cm 动态避障和返航属于待测项。证据见[文档 14 单分辨率实测](14-r550-hybrid-3d-mapping-optimization.md#单分辨率-5-cm-与-25-cm-板端实测对照)。

本轮 最新融合导航验收和接手步骤见[融合自主探索、三维建图与返航](13-r550-fused-navigation-handoff.md)。最新 0.40 rad/s 驱动 CTest 7/7 通过（51.69 s），完整五目标实车会话启动后板卡失联，实车运动、五目标、自动返航及最终保存尚待验证。下文保留此前纯雷达版本的测试记录。

## 已验证的范围

| 范围 | 证据 | 结论 |
| --- | --- | --- |
| 视觉感知与模型准备 | 本地 pytest（WSL） | 可离线验证的测试通过；本机缺少 `cv2` 的项跳过，不能代替板端 Gradio/NPU 验收 |
| 自研驱动 | 8T 板端 `build_room_driver.sh` 的 CTest | **7/7 通过**（51.77 s）；含协议、串口、里程计、room axis、标定、控制、退出 |
| explore_lite 补丁 | 8T 板端 `build_room_explorer.sh` | 补丁按固定上游提交应用并编译成功 |
| 原生导航启动（禁电） | 8T `run-002-native-check` | 退出码 0；Nav2 控制器、行为树、碰撞监控、探索器启动，速度话题发布者符合预期；未使能电机 |
| 有人监护实车 | 8T `run-001-native` | 5 个目标成功、0 目标失败、0 撤使能；人工暂停形成 39.12% 已知格的部分地图 |
| 本地测试套件 | `python3 -B -m pytest -q tests`（WSL） | 75 passed, 2 skipped；删除旧链路测试后保留当前视觉、驱动辅助、原生导航与导出测试 |
| 板端测试套件 | `python3 -B -m pytest -q tests`（8T `ascend`） | **84 passed, 1 skipped**；跳过的是未下载课堂数据集图时的 `test_teaching_overlay`，不是失败 |

### 本轮 板端构建与检查

```text
driver CTest: 7/7 passed (protocol, serial, odometry, room_axis, calibration, control, shutdown)
driver binary sha256: 7ff58ba5ad5f3b081f0217d93308feba2f6f32f918c4bc06c7de9f2a66d822d2
explore_lite binary sha256: 0024776b57fa6ea48f473cfda429cce16af1e365937cf4d0f3c4d19f76dd85be
no-motion check: run-002-native-check, exit 0
board pytest (ascend): 84 passed, 1 skipped
```

`native_room.py` 的禁电检查启动后收到过一次由 Nav2 产生的候选速度，探索器状态为 `exploration_started`，随后按检查模式退出并写出地图。这里**没有使能电机**，不能当作新的实车运动验收。

### 实车证据与最新源码的对应关系

`run-001-native` 是地图证据对应的实车会话；它早于本次两项最后修改——驱动“三帧零反馈 + 至少 1 秒”换向保护和探索器“空前沿暂停 + 活动目标超时取消”。最新源码已完成板端编译和禁电检查，但**尚未再进行一次有人监护实车运动**。发布前应在封闭场地补一轮短时、低速、可随时断驱的复测，确认恢复与换向行为后再把二进制哈希与本轮地图绑定。

## 本地与板端检查怎么跑

```bash
cd ~/Ascend310B/samples/case6
python3 -B -m pytest -q tests

source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
bash ros2/src/ascend_r550_navigation/build_room_driver.sh
bash ros2/src/ascend_r550_navigation/build_room_explorer.sh
python -Bu ros2/src/ascend_r550_navigation/native_room.py
```

- 本机没有 `cv2`、`torch`、ROS 2 或串口时，记录为环境限制，不要写成板端失败。
- 仓库没有自动运行 case6 测试的 CI；发布前须手工执行上面的命令并保留输出。
- 需要真实 ROS/PTY 的手工脚本在 `tests/hardware/`，不进入默认 pytest；它们依赖已编译的驱动工作空间。

## 当前限制与未验证项

- **2.5 cm 实车探索**：5 m 范围五目标、自动返航及保存通过。最新采用与纯雷达相同的历史经过点返航策略，融合任务完成 14 个导航动作，返航残差 0.202 m、二维融合已知面积 43.45 m²，三维 OctoMap 文件 129315 B，退出码 0。返航中一次驱动保护恢复实车通过；TF 外推及控制时序警告仍需关注。参见[同策略实车比较](16-r550-lidar-rgbd-comparison.md#同一经过点返航策略的完整结果)。

- **安全范围**：仅完成封闭场地、有人监护、有人能立即切断驱动的低速度演示。不能宣称通用安全自主导航或行人保护。
- **低矮与动态障碍**：最新顶层安装后，单层二维雷达扫描面离地 0.220 m；鞋、线缆、门槛、宠物等可能无回波；系统没有行人识别、轨迹预测或全向停车区。
- **方向性碰撞保护**：当前只保留 `FootprintApproach`；侧方、后方和不在预测路径内的近障碍不由全向 `BodyStop` 兜底。Humble 的 Scan 源过期或 TF 不可用时还可能忽略源；驱动单独检查扫描新鲜度，但监控器“有效观测”没有额外心跳闭环。
- **覆盖**：保存的地图是人工暂停的部分地图，已知格 39.12%；探索器没有报告全屋覆盖完成，未知格不能视为空闲。
- **最新探索器行为**：空前沿暂停和活动目标超时取消已构建，但未做长时实车回归；现有 5 目标证据来自旧二进制。
- **20T**：R550 的串口、标定、驱动和导航只在 8T 验证；20T 需另测，不能合并结论。
- **离线依赖**：原生导航依赖固定路径的 Atlas 雷达工作空间（`~/Documents/Ascend310/workspaces/case6/r550-atlas`）、系统 Humble、源码中的固定 explore_lite 提交和私有 PTY 调试脚本；换板或换路径须按[底盘文档](06-r550-chassis-driver.md)重新准备。
- **视觉质量**：无训练权重时分类 head 随机初始化，分类结果没有质量意义；板端 NPU 成功样本与自动 CPU 回退不能混为性能或精度结论。
- **已知未闭环项**：驾驶模式扫描只校验帧名、点数和时间年龄，不校验完整 FOV/扇区；清理错误在原始异常存在时只打印 stderr；部分驱动测试依赖计时等待，CI 环境需给足时间。

证据与原始报告位置：地图统计与边界见[08-r550-pure-lidar-mapping.md](08-r550-pure-lidar-mapping.md)；板端会话日志与原始 PGM/YAML 在 `~/Ascend310B/samples/case6/docs/evidence/8T/driver/nav/`，不随仓库复制。
