# 案例 6 测试与调试问题台账

本页只保留当前有用的故障结论和仍然开放的边界；逐轮原始日志不再随仓库复制。后续新增问题按 `CASE6-ISS-YYYYMMDD-NN` 追加，写明环境、复现、证据和回归。

## 环境与证据口径

- 实车证据：Orange Pi AIpro 8T（Ascend310B4 / 8T）、Ubuntu 22.04 arm64、ROS 2 Humble、M10P 2D 雷达、轮趣 R550 差速底盘。20T 未验证。
- 地图会话：`20261218-214657-native`。当前源码在本轮修复后未做新的实车长跑；已有 5 目标运动证据早于最后的换向/探索器补丁，见[验证与限制](09-validation-and-limitations.md)。
- 板端原始日志在 `/home/HwHiAiUser/Ascend310B/samples/case6/reports/8T/driver/nav/<会话>/`，包括各节点日志和 `final.pgm/yaml`；这些原始产物不随仓库复制，文档只保留统计和结论。
- 状态用语：`resolved` 表示根因已确认且回归通过；`mitigated` 表示通过配置/边界降低风险；`open` 表示仍需处理。

## 当前问题

| 编号 | 状态 / 层级 | 现象与根因 | 处理 / 回归 |
| --- | --- | --- | --- |
| `CASE6-ISS-20261218-08` | open / safety | 低矮障碍（鞋、拖鞋、线缆、门槛、宠物等）低于约 0.15 m 扫描面时无回波；玻璃/反光/细薄物也漏检。没有高度与语义 | 结构性边界。清理场地、有人监护、可立即切断驱动；不能靠软件参数修复 |
| `CASE6-ISS-20261218-07` | open / safety | 当前只保留方向性 `FootprintApproach`，无全向 `BodyStop`；侧方/后方和不在预测方向内的近障碍没有全向停车区 | 已改为方向性保护以避免恢复死锁；保留 RPP 碰撞预测、代价地图和驱动保护。发布说明限定有人监护与净空，不能宣称安全自主导航 |
| `CASE6-ISS-20261218-10` | open / safety | Humble 扫描源过期或 TF 不可用时会忽略碰撞源；驱动只校验原始扫描年龄/发布者，没有监控器有效观测闭环；驱动也不校验扫描 FOV 完整性 | 当前作为已知边界并保持人工可断电；若用于更高安全等级，需补心跳/FOV 检查和故障注入 |
| `CASE6-ISS-20261218-11` | open / test | 最新换向停稳、空前沿暂停、活动目标超时取消已完成构建，但尚未做有人监护实车回归 | 发布前在封闭场地短时低速复测并记录日志；不能把旧 5 目标会话当作新二进制的运动证据 |
| `CASE6-ISS-20261218-12` | open / release | 工作树尚未形成固定提交；驱动/探索器/文档/证据的组合无法从公开 commit 固定复现 | 按范围提交，再从干净 clone 重建；保存二进制哈希与 CTest 输出 |
| `CASE6-ISS-20261218-13` | mitigated / safety | 停止余转、起转延迟和左右响应差异不稳定；原地旋转无可靠固定提前量 | 仍禁用原地旋转，`Spin` 不进入行为树；只允许前进/倒车弧线，必须低速监护 |

## 已修复并验证的问题

| 编号 | 状态 | 根因 | 修复与验证 |
| --- | --- | --- | --- |
| `CASE6-ISS-20261218-01` | resolved | 换向只要求三帧零反馈（约 150 ms），早于实车约 0.7–0.8 s 起步响应，轮子尚未动就被判为停稳 | 增加距最近非零命令至少 1 s 的静默门限；`test_serial`、`room_axis`、`calibration`、`control` 通过，CTest 7/7 |
| `CASE6-ISS-20261218-02` | resolved | Humble `empty_pose` 默认四元数 `w=1`，旧哨兵判断失效；TF 失败时位姿被当成 `(0,0,0)` | 设 `empty_pose.w=0` 并检查 TF 年龄；日志 `Skipping stale frontier pose` 时跳过选点 |
| `CASE6-ISS-20261218-03` | resolved | 非零命令后首帧反馈前即允许反向 | 成功写出非零命令即清零静止计数；该项再由 1 秒门限补强 |
| `CASE6-ISS-20261218-04` | resolved | 串口部分写超时后关闭阶段从帧头重发零速导致失步 | 保存未完成帧偏移并先续写；`serial` CTest 与关闭测试通过 |
| `CASE6-ISS-20261218-05` | resolved | 驱动写零失败未被启动器感知 | 驱动返回 2；`native_room.py` 检查子进程退出码并做终止/强杀收尾；`shutdown` CTest 通过 |
| `CASE6-ISS-20261218-06` | resolved | SLAM 占用执行器使 TF 长时间不更新；控制器 0.3 s 容忍和 1 Hz 处理间隔不够 | TF 容忍 2.0 s、`failure_tolerance: 2.5`、控制器 10 Hz；SLAM 最小时间间隔 0.5 s、地图更新 4 s、最大距离 6 m；`214657` 会话 TF 外推 0 次、5 目标成功 |
| `CASE6-ISS-20261218-14` | resolved | 碰撞监控全向 `BodyStop` 与恢复 `BackUp` 互锁；代价地图起点变致命占用 | 删除 `BodyStop`，仅保留方向性 `FootprintApproach`；`214657` 会话 0 次 `Robot to stop`，但仍不能证明无减速保护 |
| `CASE6-ISS-20261218-15` | resolved | `DUBIN` 只前进在角落起点无可行路径 | 回退 `REEDS_SHEPP`，`reverse_penalty: 10.0`；`214657` 会话 5 目标成功、`no valid path` 0 次 |
| `CASE6-ISS-20261218-16` | resolved | 导航轮速反馈 `|wz|` 尖峰被 0.80 阈值误判为 invalid，导致整轮退出 | 导航反馈上限放宽到 1.8 rad/s；陀螺 0.65 rad/s 独立检查保留 |
| `CASE6-ISS-20261218-17` | resolved | 空前沿分支仍发布 `EXPLORATION_COMPLETE` | 补丁改为 `stop(false)` 暂停；板端构建通过，但待实车边界复测 |
| `CASE6-ISS-20261218-18` | resolved | `goal_active_` 提前返回使 `progress_timeout` 超时分支不可达 | 活动目标期间保留恢复优先，超时后取消、黑名单并重选；板端构建通过，待实车边界复测 |

## 计数与证据边界

- `Goal failed` 与 `Failed to make progress` 不是同一计数：后者可由行为树恢复；`Goal failed` 是导航 action 终态。
- `collision_monitor.log` 中 `Robot to stop` 为 0 不能证明 `FootprintApproach` 没触发；`20261218-214657-native` 有 1 条 0.370 s 扫描时间差警告。应同时看 `Robot to approach`、速度变化和警告。
- `final.pgm` 由 `native_room.py` 在收尾时把最后一次收到的 `/map` 导出，可能滞后最多 4 s；不是 SLAM 节点自己保存的最终地图。
- 地图已知格比例不是覆盖率；人工暂停、探索器暂停或没有可用前沿都不等于完成。

## 复测命令

```bash
cd /home/HwHiAiUser/Ascend310B/samples/case6
python3 -B -m pytest -q tests
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
bash ros2/src/ascend_r550_navigation/build_room_driver.sh
bash ros2/src/ascend_r550_navigation/build_room_explorer.sh
python -Bu ros2/src/ascend_r550_navigation/native_room.py
```
