# 纯激光雷达房间建图实测与规划器能力

本页记录当前纯激光雷达房间建图的实测证据、规划器能力、调试中确认的问题，以及单层 2D 雷达的结构性边界。当前导航链路见[原生导航与自动探索](07-r550-native-navigation.md)，底盘与驱动见[底盘与自研驱动](06-r550-chassis-driver.md)。

## 这份地图说明什么

2026-12-18 在 Orange Pi AIpro 8T（Ascend310B4 / 8T，ROS 2 Humble）上运行 `20261218-214657-native`：连续到达 5 个 Nav2 目标，随后操作者执行 `native_room.py --stop` 人工暂停并保存地图。下图与下表是本轮地图的预览和统计；原始 PGM/YAML 与会话日志留在板端报告目录，不随仓库复制。

这是**部分地图**。探索器没有报告 `exploration_complete`，人工暂停前仍有大量未知格；它是教学与后续调试的实测证据，不是全屋覆盖或低矮障碍安全证明。

![本次保存的纯激光雷达房间地图](images/pure-lidar-map.png)

白色为已观测空闲（254），黑色为占用（0），灰色为未知（205）；没有修改原始地图。

| 项目 | 实测值 |
| --- | --- |
| 会话 | `20261218-214657-native`；2026-12-18 21:46:57 开始，21:52:41 人工暂停 |
| 地图 | 284 × 219 格，分辨率 0.03999999910593033 m/格（约 0.04 m） |
| 原点 | `[-5.788249405147502, -2.970325398877558, 0.0]` |
| 已知格 | 24328 / 62196，约 39.12% |
| 空闲 / 占用 / 未知 | 22105 / 2223 / 37868 |
| 导航结果 | `Goal succeeded` 5 次，`Goal failed` 0 次，`disarmed reason` 0 次 |
| 过程告警 | `Failed to make progress` 2 次（恢复后到达目标）；碰撞监控器 1 次 0.370 s 扫描时间差警告 |
| 驱动反馈 | `valid=6646 bad_bcc=0 bad_tail=0 discarded=0 auxiliary=0 batched=1` |
| `no valid path` / 控制器 TF 外推异常 | 0 次 / 0 次 |

两个计数口径需要区分：`Failed to make progress` 是控制器的一次恢复触发，不等于整轮 `Goal failed`；碰撞监控器当前只配置了 `FootprintApproach`，日志没有 `Robot to stop` 不证明没有触发减速保护，实际以 `Robot to approach`、速度变化和扫描告警为准。

`final.pgm`/`final.yaml` 是 `native_room.py` 在收尾时把最后一次收到的 `/map` 通过 `mapping.save_grid` 写出的占栅地图，不是 SLAM 节点自行导出的最终栅格；它可能滞后至多一个 `map_update_interval`（当前 4 s）。原始 PGM/YAML 留在板端报告目录，本页保留统计与教程预览图。

## 规划器与轨迹跟踪能力

全局规划器是 Nav2 Humble `planner_server` 加载的 `nav2_smac_planner/SmacPlannerHybrid`。参数按 `nav.yaml → track.yaml → room.yaml` 覆盖，`tolerance`、RPP 速度等最终以 `room.yaml` 为准。

### SmacPlannerHybrid 能力清单

`nav2_smac_planner` 包提供三个插件：`SmacPlannerHybrid`（Hybrid-A\*）、`SmacPlanner2D`（网格 A\*）和 `SmacPlannerLattice`（状态格）。本案例只用 `SmacPlannerHybrid`。[官方说明](https://github.com/ros-navigation/navigation2/blob/humble/nav2_smac_planner/README.md)列出的能力及本案例状态如下。

| 能力 | 本案例取值或状态 |
| --- | --- |
| **带朝向搜索** | 在 `(x, y, θ)` 状态空间做 Hybrid-A\*；`angle_quantization_bins: 72` |
| **运动模型** | `DUBIN` 只能前进；`REEDS_SHEPP` 允许前进和倒车弧线。本案例最终用 `REEDS_SHEPP`；`DUBIN` 在起点处无可行路径，已回退 |
| **运动学约束** | `minimum_turning_radius: 0.40 m`；`reverse_penalty: 10.0` 提高倒车代价，但狭窄处仍允许倒车 |
| **足迹碰撞检查** | 使用非圆形机器人足迹、代价地图、`allow_unknown: false`；`tolerance: 0.40 m` 允许在目标附近取最近可行路径 |
| **代价感知搜索** | 支持成本、非直线、换向、倒车、回看等惩罚项绕开高代价区域；本案例只显式调大了倒车惩罚 |
| **搜索加速** | 支持解析扩展、运动模型查找表、多分辨率/地图降采样、障碍启发式缓存；本案例启用解析扩展（最大 2.0 m）和 3.0 m 查找表，最大规划时间 2.0 s，未启用降采样 |
| **路径平滑** | 自带平滑器可用；本案例 `smooth_path: false`，由 RPP 控制器跟踪搜索结果 |
| **输出与恢复** | 只负责全局路径；1 Hz 重规划、目标容差、恢复等待/倒车和清代价地图由 `planner_server`、行为树和参数共同控制 |

### 执行、速度与安全链路

| 模块 | 当前配置和作用 |
| --- | --- |
| RPP 控制器 | `desired_linear_vel: 0.05 m/s`，`lookahead_dist: 0.70 m`；`allow_reversing: true`；`use_rotate_to_heading: false`（不原地旋转）；`use_collision_detection: true`，预测 3.0 s 碰撞；按代价/曲率降速 |
| 速度平滑器 | 前进上限 0.08 m/s、倒车 0.05 m/s、偏航 ±0.09 rad/s；加/减速 `[0.20, 0, 0.36]` / `[-0.5, 0, -0.90]`；速度超时 0.2 s |
| 进度检查 | 10 s 内至少移动 0.04 m，否则 `FollowPath` 中止并交给行为树恢复 |
| 行为树 `room.xml` | 1 Hz 重规划；`Wait 5 s` → `BackUp 0.30 m @ 0.05 m/s` → 清局部/全局代价地图；无 `Spin` |
| 碰撞监控器 | 仅 `FootprintApproach`：局部代价地图足迹、沿当前速度预测 3.0 s、步长 0.05 s、`max_points: 1`；不再有全向 `BodyStop` |
| 驱动保护 | 唯一上游、激活/选择状态、命令范围、串口反馈 150 ms、命令超时 300 ms、雷达年龄 350 ms；异常撤销使能并写零 |
| 探索器 | 固定提交 `326cf8a0` 的 `explore_lite` 加 `room_observation` 补丁；`min_frontier_size: 0.75`、`planner_frequency: 0.5`、`progress_timeout: 30` |
| SLAM Toolbox | 在线异步建图，Ceres；`resolution: 0.04`、`minimum_time_interval: 0.5`、`minimum_travel_distance: 0.06`、`minimum_travel_heading: 0.10`、`map_update_interval: 4.0`、`max_laser_range: 6.0`、`transform_timeout: 1.0` |
| EKF | 25 Hz、2D；只融合 `/odom` 的 `vx` 与 `/nav_imu` 的 yaw 角速度，发布 `odom_combined → base_footprint` |

#### 换向与恢复的当前规则

- RPP 和驱动都不支持原地旋转；差速车通过前进/倒车弧线转向。`reverse_penalty: 10.0` 只提高倒车代价，不禁止倒车。
- 发出非零命令后，驱动要等**连续三帧零反馈且距最近一次非零命令至少 1 s**才接受反向命令，覆盖实测约 0.7–0.8 s 起步响应。更早的“三帧零反馈即放行”会在轮子尚未起步时误判停稳，已修复并加单测。
- 全向 `BodyStop` 与恢复 `BackUp` 互锁，且会把起点标成致命占用，已从 `room.yaml` 移除；只保留方向性 `FootprintApproach`。这个取舍降低了侧后方保护能力，必须有人监护和净空。
- 探索器在活动目标期间不抢占 Nav2 恢复；超过 `progress_timeout: 30` 仍无进展时，取消目标、黑名单当前前沿并重新选点。地图尚无前沿时发布暂停，不再误报 `EXPLORATION_COMPLETE`。两条修复已在 8T 重新构建并通过禁电启动检查，尚未做长时实车回归。

## 已确认的问题与处理

以下结论已经进入当前源码或配置；历史实测日志留在板端报告目录，不随仓库复制。

| 问题 | 根因与处理 |
| --- | --- |
| TF 失败时机器人被当成位于地图原点 | Humble 默认四元数 `w=1`，旧空位姿守卫失效。补丁设 `empty_pose.w=0` 并检查 TF 年龄，过期返回空位姿后跳过选点 |
| 首帧反馈前允许直接正传→反转 | 非零命令后清零静止计数；后续又发现三帧零反馈不足以覆盖起步延迟，改为至少 1 s 加三帧零反馈 |
| 串口部分写超时后关闭阶段重发帧头 | 跟踪未完成帧偏移，先补完旧帧再发零速；保留短写/EINTR/EAGAIN 检查 |
| 驱动写零失败未被启动器发现 | 驱动退出码 2；`native_room.py` 逐进程检查退出码并做终止/强杀收尾 |
| 雷达时间戳与本地接收时间混算年龄 | 所有模式统一按 `header.stamp` 折算消息年龄 |
| 悬空/空 axis 模式陀螺阈值过严 | 空 axis 阈值改为 1.65 rad/s，导航仍为 0.65 rad/s |
| 启动瞬间 IMU 抖动导致 `IMU not stationary` | 最多等 10 s，要求最近 60 帧原始 `gz` 连续稳定 |
| 碰撞后驱动误判轮速反馈尖峰 | 导航轮速反馈上限从 0.80 放宽到 1.8 rad/s；陀螺 0.65 rad/s 独立检查保留，不能用这项放宽掩盖真实超速 |
| TF 短暂滞后引发大量 `Goal failed` | TF 容忍提高到 2.0 s、`failure_tolerance: 2.5`、控制器 10 Hz；SLAM 最小间隔 0.5 s、地图更新 4 s、最大距离 6 m |
| 全向 `BodyStop` 与恢复互锁 | 删除 `BodyStop`，只保留 `FootprintApproach`；代价和限制见上文 |
| `DUBIN` 只前进在角落无路径 | 回退 `REEDS_SHEPP`，并用 `reverse_penalty: 10` 偏好前进 |
| 目标朝向总是最近的前/后方向 | 目标 yaw 改为指向观测点；但 RPP 仍可能为通过窄角选倒车弧线 |
| 空前沿被误报为探索完成、活动目标超时逻辑不可达 | 空前沿改为暂停；活动目标超时改为取消、黑名单并重新选点 |

## 纯激光雷达方案的能力边界

1. **低矮障碍物是结构性盲区。** 本次历史建图试验的单层二维激光雷达扫描平面约离地 0.15 m，后续更换开发板及顶层安装后已提高至 0.220 m。鞋、拖鞋、袜子、线缆、门槛、玩具、宠物等低于扫描平面且没有轮廓穿过该平面时不会产生激光回波；它们不会进入代价地图，也不会触发 `FootprintApproach`。这是本方案最重要的安全边界。
2. **透明、反光和细薄物体不可靠。** 玻璃门、镜子、黑色低反射表面、细椅脚、网状物可能漏检或产生多径回波。
3. **地图没有高度和语义。** 输出只有占用/空闲/未知三态二维栅格；没有桌面高度、悬空物、台阶、坑洞、地面材质等信息，也不能区分墙、家具和人的腿。
4. **动态障碍没有预测保证。** 不能识别人或动物，不能预测其轨迹；当前只有方向性足迹预测和代价地图检查，必须由操作者立即切断驱动。
5. **覆盖不等于完成。** 灰色未知格不能当空闲；39.12% 已知格只是人工暂停时的部分地图。探索器暂停、没有可用前沿或人工停止都不证明全覆盖。
6. **定位依赖里程计和 IMU。** 轮子打滑、碰撞、陀螺异常和 SLAM 延迟都会污染地图；地图需要人工复核。
7. **深度相机尚未启用。** 启动深度相机不会自动解决低矮障碍；还要标定内参、与雷达的外参、做时间同步和盲区融合。相机也受视野、光照、透明/黑色表面影响。
8. **Humble 碰撞监控的失效边界。** 当前只依赖方向性 `FootprintApproach`；Scan 源过期或 TF 不可用时 Humble 可能忽略该源，需要保持驱动雷达新鲜度和人工监护。当前驱动只检查 `frame_id=laser`、至少 100 个有限点与消息年龄，不校验完整 FOV/扇区完整性；雷达被遮挡或缺少扇区时应视为已知限制。

在无人看管、有人或宠物走动、地面有低矮杂物、楼梯或跌落风险的场景中，不能只靠这套纯激光雷达方案保证安全。

## 复现与参考资料

- 运行、构建、停止与地图保存方法见[原生导航与自动探索](07-r550-native-navigation.md)。
- 原始 PGM/YAML 与会话日志留在板端 `docs/evidence/8T/driver/nav/`，不随仓库复制。
- [Nav2 Smac Planner 官方说明（Humble）](https://github.com/ros-navigation/navigation2/blob/humble/nav2_smac_planner/README.md)
- [Nav2 Regulated Pure Pursuit 官方说明（Humble）](https://github.com/ros-navigation/navigation2/blob/humble/nav2_regulated_pure_pursuit_controller/README.md)
- [Nav2 Collision Monitor 官方说明（Humble）](https://github.com/ros-navigation/navigation2/blob/humble/nav2_collision_monitor/README.md)
- 底盘、标定与驱动安全边界见[底盘与自研驱动](06-r550-chassis-driver.md)。
