# R550 原生导航与自动探索

本页记录当前正式链路：`native_room.py` 拉起雷达、EKF、SLAM Toolbox、Nav2 和固定的 explore_lite，使用 2D 激光雷达、轮式里程计与 IMU 完成有人监护的房间探索。视觉页面不在速度链上。实测地图、规划器能力和雷达盲区见[纯激光雷达房间建图实测](08-r550-pure-lidar-mapping.md)；底盘、串口、安全门限与标定见[底盘与自研驱动](06-r550-chassis-driver.md)。

当前适用边界是 **8T、封闭场地、有人监护、可立即切断驱动**。这不是“全屋无人自主导航”或行人安全证明。

建图时在电脑端运行 `bash ros2/rviz/run_live.sh board-user@192.0.2.10`（从 case6 目录启动，地址按实际开发板调整）。地图与传感器视图共用同一份 R550 模型，详见[自主建图 RViz2 启动与模型复用](12-r550-sensor-model-and-rviz.md#自主建图时查看小车位置)。

当前五目标教学任务通过 `--sensor lidar`、`--sensor fusion`、`--sensor depth` 选择传感器模式，统一使用 `--explore-radius 5 --max-explore-goals 5 --supervised`。两种深度模式使用 `--depth-width 320 --octomap-resolution 0.025`，融合模式额外启用 `--depth-memory`。三种模式均记录地图坐标位姿 `pose_trace.csv`，优先直接规划回原点，受阻时按本次历史经过点分段返航。最新实车对照和运行命令见[文档 19](19-smart-car-three-sensor-navigation.md)，上一轮实测见[文档 18](18-smart-car-recovery-regression.md)。

## 链路与节点

| 模块 | 职责 |
| --- | --- |
| [native_room.py](../ros2/src/ascend_r550_navigation/native_room.py) | 检查串口设备和占用、等待静止 IMU、启动节点、执行使能/零速握手、监控会话、收尾并保存地图 |
| [lslidar_driver](../ros2/src/ascend_r550_navigation/build_room_driver.sh) | 从固定 Atlas 工作空间加载 M10P 驱动，发布 `/scan`（`laser` 坐标系，约 10–12 Hz） |
| EKF（robot_localization） | 25 Hz、2D；只融合 `/odom` 的 `vx` 与 `/nav_imu` 的 yaw 角速度，发布 `odom_combined → base_footprint` |
| SLAM Toolbox | 在线异步建图，Ceres；发布 `map → odom_combined` 和 `/map` |
| [explore_lite 补丁](../ros2/src/ascend_r550_navigation/room_explorer.patch) | 固定提交 `326cf8a0` 的选点器；用 `room_observation.hpp` 选已知空闲观测点，向量化目标位姿发给 Nav2 |
| Nav2 行为树（[room.xml](../ros2/src/ascend_r550_navigation/config/room.xml)） | 0.5 Hz 重规划；轮换清代价地图、`DriveOnHeading`、`BackUp`、`Wait` |
| RPP 控制器 | 依据全局路径生成速度，按曲率、代价和 3 s 碰撞预测降速；不原地旋转，可在需要时倒车弧线 |
| 速度平滑器 | 限制前进/倒车/偏航速度和加加速度；速度超时 0.2 s |
| 碰撞监控器 | 仅保留方向性 `FootprintApproach`；输入 `/room/smoothed`，输出 `/room/safe_cmd_vel` |
| [自研底盘驱动](../ros2/src/ascend_r550_driver/src/control.cpp) | 独占串口、单一上游、扫描/电压/陀螺/轮速反馈保护、换向停稳和退出零速 |

坐标链为 `map → odom_combined → base_footprint → laser/gyro_link/base_link`。最新顶层安装后，雷达在轮轴中心前方 0.121 m、扫描面高度 0.220 m，左右居中且朝向不变。

## 当前生效配置

**最新三维建图参数**：`native_room.py` 新增 `--octomap-resolution`（单位 m，默认 0.05）。单分辨率教学静止实验显式使用 `--octomap-resolution 0.025`，保持 320×240 深度、80×60 导航点云、8 Hz 导航支路配置和 0.5 Hz OctoMap 支路配置。两轮 5 cm、2.5 cm 实测均正常保存地图、实际底盘非零帧数为 0；2.5 cm 的 OctoMap 平均 CPU 为 10.48%，导航点云实测 6.95 Hz。完整 5 m、3 m 自主运动和返航的既有实测基线是 5 cm；2.5 cm 连续实车导航待验收。详细参数、带宽及地图对照见[单分辨率建图实测](14-r550-hybrid-3d-mapping-optimization.md#单分辨率-5-cm-与-25-cm-板端实测对照)。

`native_room.py` 按 `nav.yaml`、`diff_straight.yaml`、`lite_planner.yaml`、`track.yaml`、`room.yaml` 顺序加载参数，融合及教学模式继续叠加 `rgbd.yaml`、`depth_memory.yaml`、`bounded_exploration.yaml`。下表是 本轮 最后部署的教学配置，实车完整流程尚待验收。接手步骤和证据见[融合导航教学任务](13-r550-fused-navigation-handoff.md)。

| 项目 | 当前值 |
| --- | --- |
| 全局规划器 | `nav2_smac_planner/SmacPlannerHybrid`；`REEDS_SHEPP`；`reverse_penalty: 3.0`；`minimum_turning_radius: 0.25`；`angle_quantization_bins: 72`；`tolerance: 0.40`；`allow_unknown: false`；`max_planning_time: 2.0`；`analytic_expansion_max_length: 2.0`；`smooth_path: false` |
| 控制器 | `controller_frequency: 10.0`；`failure_tolerance: 2.5`；`desired_linear_vel: 0.10`；`lookahead_dist: 0.35`；`regulated_linear_scaling_min_speed: 0.08`；`min_approach_linear_velocity: 0.05`；`use_rotate_to_heading: false`；`allow_reversing: true`；`use_collision_detection: true`；`max_allowed_time_to_collision_up_to_carrot: 3.0`；`transform_tolerance: 0.08` |
| 目标/进度 | `xy_goal_tolerance: 0.14`；`yaw_goal_tolerance: 3.141593`；`movement_time_allowance: 10.0`；`required_movement_radius: 0.04` |
| 速度配置 | 平滑器上限 `[0.07, 0, 0.22]`、下限 `[-0.05, 0, -0.22]`；加/减速 `[0.12, 0, 0.12]` / `[-0.25, 0, -0.25]`；对应速度范围由驱动协议入口核对 |
| 碰撞监控 | `polygons: [FootprintApproach]`；`action_type: approach`；使用 `/local_costmap/published_footprint`；`time_before_collision: 3.0`；`simulation_time_step: 0.05`；`max_points: 1`；`source_timeout: 0.35` |
| TF 容忍 | 全局/局部代价地图 `2.0 s`，RPP `0.08 s`，EKF `transform_time_offset: 0.10 s`；`failure_tolerance: 2.5 s` |
| SLAM | `resolution: 0.04`；`minimum_time_interval: 0.5`；`minimum_travel_distance: 0.06`；`minimum_travel_heading: 0.10`；`map_update_interval: 4.0`；`max_laser_range: 6.0`；`transform_timeout: 1.0` |
| 行为树恢复 | 0.5 Hz 重规划；轮换清除局部/全局代价地图、`DriveOnHeading 0.20 m @ 0.05 m/s`、`BackUp 0.20 m @ 0.05 m/s`、`Wait 5 s`；无 `Spin` |
| 探索器 | `min_frontier_size: 0.75`；`planner_frequency: 0.5`；由 Nav2 执行进度检查及恢复，无可用观测点时结束本次探索，教学任务也可按成功动作计数结束 |

### 为什么移除全向 `BodyStop`

旧配置在轮轴前后 0.45 m、左右 0.245 m 内使用全向多边形停车。它被侧前方回波触发后会输出零速，但**同一个障碍也挡住恢复动作 `BackUp`**；代价地图还可能把机器人起点标成致命占用，规划器报 `Starting point in lethal space`，形成“不起步—倒不了—更不起步”的死锁。

当前只保留方向性 `FootprintApproach`：沿当前速度方向预测足迹并在 3 s 内靠近时减速/停车；机器人停稳后可倒车离开再重规划。代价地图碰撞检查、RPP 碰撞预测、驱动扫描时效/速度保护和串口零速检查仍保留。**代价是侧方、后方和不在预测路径内的近障碍不再由全向停车区兜底**，必须保持现场监护和净空。

### 为什么允许倒车但不原地旋转

实测停止后的停车余转、起步延迟和迟发运动不稳定，无法用固定提前量保证原地定角或净空。因此 RPP `use_rotate_to_heading: false`，行为树没有 `Spin`，驱动也拒绝 `vx=0, wz≠0` 的纯偏航命令。差速车只能通过前进或倒车弧线改变航向。

`REEDS_SHEPP` 规划允许前进/倒车弧线，`reverse_penalty: 3.0` 提高倒车代价。此前强制 `DUBIN` 前进时，角落起点没有可行路径，已回退。倒车仍需考虑后方遮挡和低矮障碍。

## 换向与安全门限

- **换向**：导航模式发出非零命令后清零静止计数；反向命令必须同时满足“连续三帧零反馈”和“距最近一次非零命令至少 1 s”。这覆盖实测约 0.7–0.8 s 的起步响应，避免轮子尚未起步时被当成已经停稳。单独的起步延迟、停车余转和左右差异仍不可精确预测。
- **命令/反馈超时**：非零命令 300 ms 未更新、有效反馈 150 ms 未更新都会撤销使能并写零；导航模式下雷达消息年龄超过 350 ms 同样撤销。短时故障可在任务取消、反馈恢复且静止后由驱动授权恢复。
- **使能检查**：最近三帧零反馈、反馈年龄 <150 ms、`|gz| < 0.07`、电压在 `10.8–12.7 V`、单发布者且扫描有效；`native_room.py` 在启动时最多等 10 s，要求最近 60 帧原始 `gz` 都 <0.04 rad/s 且均值绝对值 <0.01 rad/s。
- **驱动范围保护**：导航模式接受 `vx ∈ [-0.08, 0.10] m/s`、`|wz| ≤ 0.401 rad/s`，独立于平滑器限速。纯偏航和平滑停车时亚毫米每秒线速度转换为零速。实际速度超限触发 `disarmed reason=overspeed` 并写零。
- **退出码**：驱动退出码 2 表示串口失联或零速写出未被确认；`native_room.py` 逐个检查子进程退出码。`--stop` 是文件协作的正常停止，不是硬件急停；现场必须有独立断电手段。

## 选点、暂停与覆盖边界

`room_observation.hpp` 把占用格投影到轮轴坐标系，从边界中心向车体回退找净空 0.35 m 的已知空闲点；一端受阻时优先选另一端，候选方向不替代 Nav2 路径可行性检查。目标朝向指向观测点。

- 没有已知空闲观测点时，探索器以 `stop(false)` 发布 `EXPLORATION_PAUSED`，保留地图。
- 地图无可达前沿时发布 `EXPLORATION_COMPLETE`，表示本次探索任务结束，覆盖率仍以地图测量为准。
- 活动目标期间等待 Nav2 动作结果，依靠 Nav2 的进度检查和行为树恢复。原先 explore_lite 的独立进度超时取消逻辑已移除；失败目标及已重复成功观测的前沿可延后选择。教学模式完整回归尚未通过。
- 暂停、人工 `--stop` 或探索器退出都不代表全屋覆盖；需要查看未知格分布和实际现场。
- 达到目标数量上限、无可达前沿或连续 90 秒无 0.10 m 位移时，结束探索并尝试返航。人工暂停结束运动。三种传感器模式统一优先直接规划到原点，受阻后按本次探索记录的历史经过点分段返航。单个返航动作最多等待 300 秒，连续 90 秒无 0.10 m 位移时取消并切换方案。原点动作必须成功；未达到显式探索目标数量的会话标记为探索未完成。
- 速度平滑器限制前进 0.07 m/s、后退 0.05 m/s、角速度 0.22 rad/s。实际线速度超过 0.20 m/s 立即停驱。导航陀螺仪角速度达到 0.85 rad/s 立即停驱，达到 0.65 rad/s 持续 250 ms 时停驱。
- 可恢复原因包括指令或反馈短时中断、扫描中断、速度超限及深度点云暂停。每次恢复等待动作取消、驱动反馈静止及传感器恢复，由 `recover_navigation` 原子检查并重新使能。连续最多三次，恢复后位移达到 0.50 m 可重置连续计数，单次任务最多十二次。人工停驱、底盘停止标志、非法指令及控制源冲突禁止自动恢复。
- 深度导航点云为 5 Hz，持续断流 2.5 s 才由任务监督器进入恢复流程，碰撞监控仍独立检查 0.35 s 数据时效。新鲜但无有效返回的点云记录为测量质量缺失，三维投影尚未生成时使用二维 SLAM 栅格，生成后合并。融合模式的碰撞预测时域为 1.5 s，纯雷达仍为 3 s。最新状态与实车结果见[本轮回归记录](18-smart-car-recovery-regression.md)。

## 首次构建

专用 8T 需已有 ROS 2 Humble、原厂 Atlas 雷达工作空间（含 `lslidar_driver`）和固定版本的 explore_lite 消息包。固定工作目录与外部路径：

- 案例根目录：`~/Ascend310B/samples/case6`
- 新板雷达工作空间：`ros2/lidar_ws/install`，正式导航复用该工作空间的 M10P 驱动。旧板仍兼容历史 Atlas 安装路径。
- explore_lite 工作空间：`ros2/external/explore_326cf8a0`
- 驱动产物：`ros2/external/room_driver/install`
- 探索器产物：`ros2/external/room_explorer/install`

在板端案例根目录执行；构建时底盘串口必须空闲，不要同时启动原厂驱动：

```bash
cd ~/Ascend310B/samples/case6
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
N=ros2/src/ascend_r550_navigation
bash "$N/build_explore_lite.sh"    # 首次构建或清空外部工作空间后
bash "$N/build_room_driver.sh"     # 编译驱动并运行 CTest
bash "$N/build_room_explorer.sh"   # 应用补丁并编译固定版本 explore_lite
```

`build_room_driver.sh` 和 `build_room_explorer.sh` 会校验固定案例路径。`build_room_explorer.sh` 使用 `git apply --unidiff-zero` 应用 [room_explorer.patch](../ros2/src/ascend_r550_navigation/room_explorer.patch) 并安装 `room_observation.hpp`。三个脚本均采用单任务构建，编译前暂停相机、点云和雷达预览。构建产物不提交。

## 运行、停止与地图保存

### 激光雷达与 Astra S 点云融合避障

安装 Astra S 驱动并保持传感器安装与 [模型及 TF 文档](12-r550-sensor-model-and-rviz.md) 一致后，使用相同原生导航入口启动融合模式。

```bash
cd ~/Ascend310B/samples/case6
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
python -Bu ros2/src/ascend_r550_navigation/native_room.py --rgbd
# 禁用电机的融合配置、数据流及规划验证通过后
python -Bu ros2/src/ascend_r550_navigation/native_room.py --supervised --rgbd
```

融合模式使用 [rgbd.yaml](../ros2/src/ascend_r550_navigation/config/rgbd.yaml) 叠加原有 Nav2 配置，自动启动 Astra S 深度采集，RGB 和图像压缩预览关闭。相机直接连接开发板独立 USB 接口时，导航默认采用 640×480@30 Hz，必要时指定 `--depth-width 320`。两种模式均通过 ROS 图像组件生成 80×60 XYZ 点云，话题为 `/camera/preview/depth/points`。两张代价地图分别加载独立的 `depth_obstacles` 层，避免雷达清除射线从同一障碍层删除深度独有的障碍。点云障碍高度范围 0.04–1.0 m，测距上限 2.0 m。Collision Monitor 加载深度点云与激光扫描两个观测源，继续采用方向性足迹接近模型。SLAM Toolbox 使用原始二维雷达构建地图。本机域 90 内完成采集和融合，桌面 RViz2 通过 SSH 接收地图、局部代价地图及 TF。USB 直连与 640×480 的实测见[相机复测记录](05-r550-astra-s-rgbd-camera.md#usb-直连后的-640480-静止验收)。

本轮 在新 8T 板上进行禁用电机实车验证，会话 `run-005-native-check`。用户将小车移动并移出原箱子，当前场景点云光学坐标系为 `camera_depth_optical_frame`。在轮轴前 0.70–1.02 m、左右各 0.30 m、高 0.04–0.35 m 的区域，收到 733 个深度点、61 个激光点。深度点中位坐标为 (0.821, 0.140, 0.216) m，453 个点投影到局部致命代价格，721 个投影到全局致命代价格。两张代价地图均记录 `depth_obstacles` 初始化成功，Collision Monitor 记录 `[depth]: Creating PointCloud`，正式使能前完成了速度话题链路检查。数据证明当前场景的真实点云与代价地图障碍标记一致（`observed-pass`）。原箱子的独立避障复测尚未完成（`untested`），不能把该场景的点云数据归属为原箱。

Astra S 有近距测量盲区，标称有效深度距离为 0.4–2 m，且相机视场为前向。小车周边及紧贴车身的障碍仍需由现场监管补充检查。

首次融合使用 640×480@30 Hz，正式会话 `run-006-native` 使能后在探索器启动时出现 `stale_feedback` 并撤销驱动，未形成有效运动。底盘与 Astra S 共用 USB 5 Hub，且系统允许用户进程使用 CPU 0–2，采集负载与串口调度竞争为待进一步验证的原因。将设备深度流调整到 320×240@30 Hz，驱动日志确认设备模式实际生效，点云保持 80×60。同一场景禁用电机验证会话 `run-007-native-check` 的 230 条里程计接收间隔最大 52 ms、平均 20.02 Hz，现有 150 ms 底盘反馈门限未调整，导航节点和规划候选均成功。

融合自主探索会话 `run-008-native` 成功激活六个 Nav2 节点并使能底盘，explore_lite 首个目标为 (0.50, -0.63) m。检查时驱动存在非零写出，RViz2 实际收到 100×100 格、0.03 m 分辨率的局部代价地图，会话仍在运行。复查 `ascend` Python 3.9.25 和 CANN PyACL 导入通过。完整房间覆盖与箱体独立避障回归仍待验收。

三维建图现已在板端同一导航会话中运行。融合模式同时启动 OctoMap 和 4 Hz 点云节流支路，采用较低调度优先级，导航仍使用原始深度点云。板端自动保存三维地图 `final.bt`。安装与实测记录见[三维建图与 RViz2](12-r550-sensor-model-and-rviz.md#三维点云与-octomap-建图)。

### 新 8T 上位机部署验证

本轮测试中，新 8T 板（无线 MAC `网卡-02`）完成系统 Nav2、SLAM Toolbox 和 robot_localization 安装。底盘驱动单线程构建，CTest 7/7 通过。将该板上已经构建成功的 ARM64 雷达容器安装树 `/ws/install` 复制到案例的 `ros2/lidar_ws/install`，系统 ROS 环境可解析 `lslidar_driver`。固定版本 explore_lite 及本案例补丁版均单线程构建成功。ROS 系统依赖安装后，`ascend` Python 3.9.25 和 CANN PyACL 导入复查正常。

首次切换正式导航时停止 `case6-m10p` 预览容器，串口 0001、0002 分别对应雷达、底盘。本次在 `/dev` 建立 `wheeltec_lidar`、`wheeltec_controller` 别名，并将运行用户加入 `dialout`。临时别名重启后需恢复或通过匹配 USB 序列号的 udev 规则持久化。

启动会话 `docs/evidence/8T/driver/nav/run-004-native/`（`observed-pass`）：六个 Nav2 生命周期节点已激活，速度话题链路检查通过，explore_lite 自主下发首个目标 (0.42, -0.45) m，底盘已收到非零指令。桌面 RViz2 域 91 实际接收 122×257 格、0.04 m 分辨率的地图，`map → base_footprint` 变换有效，并已生成 `snapshot.pgm` 与 `snapshot.yaml`。记录时自主探索仍在运行，房间覆盖程度待会话结束后核对。

```bash
# 只检查：不调用 enable，不使能电机
python -Bu "$N/native_room.py"

# 现场监护下使能，确认 Nav2 已产生速度候选且驱动只写零速后再让车动
python -Bu "$N/native_room.py" --supervised

# 另一个已激活 ascend 的终端中请求停止
python -B "$N/native_room.py" --stop
```

- 会话报告目录：`docs/evidence/8T/driver/nav/<时间>-native/`（检查模式为 `-native-check`）。
- `collision_monitor` 只配置了 `FootprintApproach`，日志里没有 `Robot to stop` 不等于没有触发减速保护；要查 `Robot to approach`、扫描时间差警告和实际速度。
- `final.pgm`/`final.yaml` 是 `native_room.py` 在收尾时把最后一次收到的 `/map` 通过 `mapping.save_grid` 写出的结果，不是 SLAM 节点自己导出的最终栅格；可能比最后一次建图更新滞后至多一个 `map_update_interval`（4 s）。证据记录应保留此口径。
- 停止后进程退出、串口释放；`--stop` 不是硬件急停，异常情况下直接切断驱动电源。

## 本地验证

```bash
cd ~/Ascend310B/samples/case6
python3 -B -m pytest -q tests
```

测试说明见 [tests/README.md](../tests/README.md)。其中 `test_nav_native.py` 校验当前导航配置/行为树、原生链路静态约束、扫描与 `FootprintApproach` 参数；`test_room_observation.py` 编译运行 C++ 选点测试；`test_native_mapping_export.py` 校验 `/map` 导出格式。依赖真实 ROS 或 PTY 的手工脚本在 `tests/hardware/`，不随默认 pytest 运行。板端 CTest 和统一 pytest 结果记入[验证与限制](09-validation-and-limitations.md)及[发布审查](11-release-readiness.md)。
