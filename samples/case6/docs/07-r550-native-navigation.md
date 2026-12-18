# R550 原生导航与自动探索

本页记录当前正式链路：`native_room.py` 拉起雷达、EKF、SLAM Toolbox、Nav2 和固定的 explore_lite，使用 2D 激光雷达、轮式里程计与 IMU 完成有人监护的房间探索。视觉页面不在速度链上。实测地图、规划器能力和雷达盲区见[纯激光雷达房间建图实测](08-r550-pure-lidar-mapping.md)；底盘、串口、安全门限与标定见[底盘与自研驱动](06-r550-chassis-driver.md)。

当前适用边界是 **8T、封闭场地、有人监护、可立即切断驱动**。这不是“全屋无人自主导航”或行人安全证明。

## 链路与节点

| 模块 | 职责 |
| --- | --- |
| [native_room.py](../ros2/src/ascend_r550_navigation/native_room.py) | 检查串口设备和占用、等待静止 IMU、启动节点、执行使能/零速握手、监控会话、收尾并保存地图 |
| [lslidar_driver](../ros2/src/ascend_r550_navigation/build_room_driver.sh) | 从固定 Atlas 工作空间加载 M10P 驱动，发布 `/scan`（`laser` 坐标系，约 10–12 Hz） |
| EKF（robot_localization） | 25 Hz、2D；只融合 `/odom` 的 `vx` 与 `/nav_imu` 的 yaw 角速度，发布 `odom_combined → base_footprint` |
| SLAM Toolbox | 在线异步建图，Ceres；发布 `map → odom_combined` 和 `/map` |
| [explore_lite 补丁](../ros2/src/ascend_r550_navigation/room_explorer.patch) | 固定提交 `326cf8a0` 的选点器；用 `room_observation.hpp` 选已知空闲观测点，向量化目标位姿发给 Nav2 |
| Nav2 行为树（[room.xml](../ros2/src/ascend_r550_navigation/config/room.xml)） | 1 Hz 重规划；失败时清局部/全局代价地图；继续失败时轮换 `Wait`、`BackUp`、清图 |
| RPP 控制器 | 依据全局路径生成速度，按曲率、代价和 3 s 碰撞预测降速；不原地旋转，可在需要时倒车弧线 |
| 速度平滑器 | 限制前进/倒车/偏航速度和加加速度；速度超时 0.2 s |
| 碰撞监控器 | 仅保留方向性 `FootprintApproach`；输入 `/room/smoothed`，输出 `/room/safe_cmd_vel` |
| [自研底盘驱动](../ros2/src/ascend_r550_driver/src/control.cpp) | 独占串口、单一上游、扫描/电压/陀螺/轮速反馈保护、换向停稳和退出零速 |

坐标链为 `map → odom_combined → base_footprint → laser/gyro_link/base_link`。雷达在轮轴中心前方 0.121 m、高约 0.15 m。

## 当前生效配置

`nav.yaml` 被 `room.yaml` 和 `track.yaml` 依次覆盖，下表是最终生效值。

| 项目 | 当前值 |
| --- | --- |
| 全局规划器 | `nav2_smac_planner/SmacPlannerHybrid`；`REEDS_SHEPP`；`reverse_penalty: 10.0`；`minimum_turning_radius: 0.40`；`angle_quantization_bins: 72`；`tolerance: 0.40`；`allow_unknown: false`；`max_planning_time: 2.0`；`analytic_expansion_max_length: 2.0`；`smooth_path: false` |
| 控制器 | `controller_frequency: 10.0`；`failure_tolerance: 2.5`；`desired_linear_vel: 0.05`；`lookahead_dist: 0.70`；`use_rotate_to_heading: false`；`allow_reversing: true`；`use_collision_detection: true`；`max_allowed_time_to_collision_up_to_carrot: 3.0`；`transform_tolerance: 2.0` |
| 目标/进度 | `xy_goal_tolerance: 0.14`；`yaw_goal_tolerance: 3.141593`；`movement_time_allowance: 10.0`；`required_movement_radius: 0.04` |
| 速度限制 | 平滑器上限 `[0.08, 0, 0.09]`、下限 `[-0.05, 0, -0.09]`；加/减速 `[0.20, 0, 0.36]` / `[-0.5, 0, -0.90]`；对应速度上限由驱动再次核对 |
| 碰撞监控 | `polygons: [FootprintApproach]`；`action_type: approach`；使用 `/local_costmap/published_footprint`；`time_before_collision: 3.0`；`simulation_time_step: 0.05`；`max_points: 1`；`source_timeout: 0.35` |
| TF 容忍 | 全局/局部代价地图和 RPP 均为 `2.0 s`；`failure_tolerance: 2.5 s` |
| SLAM | `resolution: 0.04`；`minimum_time_interval: 0.5`；`minimum_travel_distance: 0.06`；`minimum_travel_heading: 0.10`；`map_update_interval: 4.0`；`max_laser_range: 6.0`；`transform_timeout: 1.0` |
| 行为树恢复 | `Wait 5 s`；`BackUp 0.30 m @ 0.05 m/s`；清除局部/全局代价地图；无 `Spin` |
| 探索器 | `min_frontier_size: 0.75`；`planner_frequency: 0.5`；`progress_timeout: 30`；无可用观测点时发布暂停而不是覆盖完成 |

### 为什么移除全向 `BodyStop`

旧配置在轮轴前后 0.45 m、左右 0.245 m 内使用全向多边形停车。它被侧前方回波触发后会输出零速，但**同一个障碍也挡住恢复动作 `BackUp`**；代价地图还可能把机器人起点标成致命占用，规划器报 `Starting point in lethal space`，形成“不起步—倒不了—更不起步”的死锁。

当前只保留方向性 `FootprintApproach`：沿当前速度方向预测足迹并在 3 s 内靠近时减速/停车；机器人停稳后可倒车离开再重规划。代价地图碰撞检查、RPP 碰撞预测、驱动扫描时效/速度保护和串口零速检查仍保留。**代价是侧方、后方和不在预测路径内的近障碍不再由全向停车区兜底**，必须保持现场监护和净空。

### 为什么允许倒车但不原地旋转

实测停止后的停车余转、起步延迟和迟发运动不稳定，无法用固定提前量保证原地定角或净空。因此 RPP `use_rotate_to_heading: false`，行为树没有 `Spin`，驱动也拒绝 `vx=0, wz≠0` 的纯偏航命令。差速车只能通过前进或倒车弧线改变航向。

`REEDS_SHEPP` 规划允许前进/倒车弧线，`reverse_penalty: 10.0` 只是提高倒车代价。强制 `DUBIN` 只前进时，当前角落起点直接没有可行路径，已回退。倒车不等于后方安全，后方遮挡和低矮障碍仍然存在。

## 换向与安全门限

- **换向**：导航模式发出非零命令后清零静止计数；反向命令必须同时满足“连续三帧零反馈”和“距最近一次非零命令至少 1 s”。这覆盖实测约 0.7–0.8 s 的起步响应，避免轮子尚未起步时被当成已经停稳。单独的起步延迟、停车余转和左右差异仍不可精确预测。
- **命令/反馈超时**：非零命令 300 ms 未更新、有效反馈 150 ms 未更新都会撤销使能并写零；导航模式下雷达消息年龄超过 350 ms 同样撤销。故障锁存，不自动重新使能。
- **使能检查**：最近三帧零反馈、反馈年龄 <150 ms、`|gz| < 0.07`、电压在 `10.8–12.7 V`、单发布者且扫描有效；`native_room.py` 在启动时最多等 10 s，要求最近 60 帧原始 `gz` 都 <0.04 rad/s 且均值绝对值 <0.01 rad/s。
- **驱动范围保护**：导航模式接受 `vx ∈ [-0.05, 0.08] m/s`、`|wz| ≤ 0.091 rad/s`，拒绝纯偏航；轮速反馈异常会触发 `disarmed reason=invalid` 并写零。
- **退出码**：驱动退出码 2 表示串口失联或零速写出未被确认；`native_room.py` 逐个检查子进程退出码。`--stop` 是文件协作的正常停止，不是硬件急停；现场必须有独立断电手段。

## 选点、暂停与覆盖边界

`room_observation.hpp` 把占用格投影到轮轴坐标系，从边界中心向车体回退找净空 0.35 m 的已知空闲点；一端受阻时优先选另一端，候选方向不替代 Nav2 路径可行性检查。目标朝向指向观测点。

- 没有已知空闲观测点时，探索器以 `stop(false)` 发布 `EXPLORATION_PAUSED`，保留地图。
- 地图尚无前沿时同样按暂停处理，不再把空前沿当作 `EXPLORATION_COMPLETE`。
- 活动目标期间不抢占 Nav2 恢复；但超过 `progress_timeout` 仍无进展时，探索器会取消目标、把当前前沿加入黑名单并让计时器重新选点。该修复已重新构建并通过禁电启动检查，尚未做长时实车回归。
- 暂停、人工 `--stop` 或探索器退出都不代表全屋覆盖；需要查看未知格分布和实际现场。

## 首次构建

专用 8T 需已有 ROS 2 Humble、原厂 Atlas 雷达工作空间（含 `lslidar_driver`）和固定版本的 explore_lite 消息包。固定工作目录与外部路径：

- 案例根目录：`/home/HwHiAiUser/Ascend310B/samples/case6`
- Atlas 雷达工作空间：`/home/HwHiAiUser/Documents/Ascend310/workspaces/case6/r550-atlas`
- explore_lite 工作空间：`ros2/external/explore_326cf8a0`
- 驱动产物：`ros2/external/room_driver/install`
- 探索器产物：`ros2/external/room_explorer/install`

在板端案例根目录执行；构建时底盘串口必须空闲，不要同时启动原厂驱动：

```bash
cd /home/HwHiAiUser/Ascend310B/samples/case6
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
N=ros2/src/ascend_r550_navigation
bash "$N/build_explore_lite.sh"    # 首次构建或清空外部工作空间后
bash "$N/build_room_driver.sh"     # 编译驱动并运行 CTest
bash "$N/build_room_explorer.sh"   # 应用补丁并编译固定版本 explore_lite
```

`build_room_driver.sh` 和 `build_room_explorer.sh` 会校验固定案例路径；`build_room_explorer.sh` 使用 `git apply --unidiff-zero` 应用 [room_explorer.patch](../ros2/src/ascend_r550_navigation/room_explorer.patch) 并安装 `room_observation.hpp`。构建产物不提交。

## 运行、停止与地图保存

```bash
# 只检查：不调用 enable，不使能电机
python -Bu "$N/native_room.py"

# 现场监护下使能，确认 Nav2 已产生速度候选且驱动只写零速后再让车动
python -Bu "$N/native_room.py" --supervised

# 另一个已激活 ascend 的终端中请求停止
python -B "$N/native_room.py" --stop
```

- 会话报告目录：`reports/8T/driver/nav/<时间>-native/`（检查模式为 `-native-check`）。
- `collision_monitor` 只配置了 `FootprintApproach`，日志里没有 `Robot to stop` 不等于没有触发减速保护；要查 `Robot to approach`、扫描时间差警告和实际速度。
- `final.pgm`/`final.yaml` 是 `native_room.py` 在收尾时把最后一次收到的 `/map` 通过 `mapping.save_grid` 写出的结果，不是 SLAM 节点自己导出的最终栅格；可能比最后一次建图更新滞后至多一个 `map_update_interval`（4 s）。证据记录应保留此口径。
- 停止后进程退出、串口释放；`--stop` 不是硬件急停，异常情况下直接切断驱动电源。

## 本地验证

```bash
cd /home/HwHiAiUser/Ascend310B/samples/case6
python3 -B -m pytest -q tests
```

测试说明见 [tests/README.md](../tests/README.md)。其中 `test_nav_native.py` 校验当前导航配置/行为树、原生链路静态约束、扫描与 `FootprintApproach` 参数；`test_room_observation.py` 编译运行 C++ 选点测试；`test_native_mapping_export.py` 校验 `/map` 导出格式。依赖真实 ROS 或 PTY 的手工脚本在 `tests/hardware/`，不随默认 pytest 运行。板端 CTest 和统一 pytest 结果记入[验证与限制](09-validation-and-limitations.md)及[发布审查](11-release-readiness.md)。
