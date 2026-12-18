---
name: ascend310b-ros2-debug
description: 昇腾 310B1/310B4 机器人 ROS 2 调试。用于香橙派 AIpro、R550、Humble 的节点与 QoS、雷达、IMU 漂移、TF、SLAM、Nav2 代价地图、RViz2 和底盘停车异常。支持离线分析 case6 报告。
---

# 昇腾 310B 的 ROS 2 故障定位

先明确要验证的是数据采集、定位、规划、下位机响应还是显示。按现有证据从最早出现异常的位置排查。只分析日志时不连接板卡。此技能不授予部署、调参、驱动或重启权限。

## 选择证据来源

- 已有报告时，先读文件、核对时长、单位、采样窗口和来源版本。仓库内从 `samples/case6` 运行下列离线命令，按文件类型二选一。静态文件有 `events` 字典和 `tf`，悬空文件有 `trial.writes`。没有这些程序时直接分析用户给出的字段，明确缺项。
- 现场只读检查先核对已授权目标、板型、算力、ROS 发行版、RMW、域号、是否仅限本机以及已加载的工作空间。遵守宿主工具的命令范围和确认流程。已有驱动时先查串口占用，不重复启动或抢读。设备枚举、ROS 包安装和收到有效消息分别判断。
- 案例父进程使用现有 `ascend` 环境及用户站点隔离。先核对 Python 路径和 ABI。Humble 的 CPython 3.10 扩展不能直接加载到 CPython 3.9。采用案例现有的 ROS 子进程传递 JSON，保留 CANN 和 conda 配置。不同板卡、不同会话的证据分开记录。

```bash
python -B -m diagnostics.r550_static --read "$STATIC_REPORT"
python -B -m diagnostics.r550_pi_read --read "$BENCH_REPORT"
```

## 宿主工具中的现场查询边界

在 DSH/ChatGPT 插件中，有限的 ROS 2 图查询可以交给 `ascend_board_exec`，但必须保留 `--no-daemon`，也不要加管道、重定向或额外参数。节点名和话题名按实车替换：

```bash
ros2 node list --no-daemon
ros2 node info /controller --no-daemon
ros2 topic list -t --no-daemon
ros2 topic info -v /imu/data_raw --no-daemon
```

插件只接受上述有限查询形式；`ros2 run`、`ros2 topic echo`/`hz`、发布、参数修改、生命周期切换、服务调用、动作目标、launch 和 `daemon` 子命令仍会被 `ascend_board_exec` 拒绝。需要这些操作时先取得明确授权，再使用对应受控工具或用户终端。只读图查询仍可能产生本地 ROS 日志或缓存，不代表允许写驱动参数、发布速度或启动节点。

`tf2_echo` 会持续订阅，不在 `ascend_board_exec` 白名单内。只在已授权的终端或受控任务中短时运行，用远端 `timeout` 限时或在确认后结束进程，并检查没有残留进程：

```bash
ros2 run tf2_ros tf2_echo map base_footprint
```

## 按症状缩小范围

1. **无消息或频率不稳**。比较板端与接收端的 `ros2 node list`、`ros2 topic list -t` 和目标话题的 `ros2 topic info -v`。核对发布者、类型、命名空间、重映射与 QoS 兼容性。限制订阅时间并退出。分别记录接收间隔、消息时间戳和时钟来源。跨机器时间未同步时，不以系统时钟差判断网络延迟。
2. **静止地图旋转或重影**。先确认车体静止，对齐原始轮速、IMU 偏航角速度和融合航向。角度跨越 ±π 时先展开。轮速近零而陀螺持续偏置时暂停运动验收，比较原始计数、单位、轴序与初始化前后的静止均值。不要直接用软件扣除一次异常值。保留异常地图，独立验证重启或校准后的新会话。
3. **TF 缺失或过期**。从实际扫描头的 frame_id 反查到机器人基座、里程计和 map。需要查看指定边时，只在已授权终端或受控任务中短时运行 `ros2 run tf2_ros tf2_echo map base_footprint`，核对连通性、时间和变换方向，按实车替换坐标系名；不要把这条常驻命令交给 `ascend_board_exec`。区分动态与静态变换。相同节点出现多个发布端点时核对每条边的父节点和发布来源，不凭节点名称计数判冲突或唯一。
4. **雷达有点而代价地图异常**。确认局部地图生命周期、传感器话题、标记与清除、有效距离、轮廓和遮挡。将占用格中心转换到同一采样时刻的雷达坐标系，比较放置前、放置后、移走后的距离与占用帧比例。检查相邻波束和栅格分辨率。区分 SLAM 静态地图与动态代价地图。
5. **Docker RViz2 不显示或丢帧**。先比较板端与转发端的地图、扫描、TF 及静态 TF，再查固定坐标系、仿真时间、持久性、队列和 OpenGL。若通过单向桥转发，两端域号可以不同。显示正常不能证明控制和停车正常。
6. **导航无响应或停车后运动**。追踪目标、规划、控制器、速度平滑、仲裁、最终串口写入和轮速。核对取消、停止时间与恢复行为。若驱动连接只读桥或伪终端，明确实际写入者。遇到零速后迟发、失联或意外动作时停止继续发令，先确认现场停驱。不得自动放宽限速、发测试目标、写 PI、刷固件或启动连续探索。

## R550 的实测判读

在仓库中优先查 `samples/case6/docs/06-r550-chassis-driver.md`、`samples/case6/docs/07-r550-native-navigation.md`、`samples/case6/docs/08-r550-pure-lidar-mapping.md` 和 `samples/case6/docs/10-troubleshooting.md`。以下只适用于对应现场条件。

- 已有隔离驱动、建图和代价地图时，按需用 `python -B -m diagnostics.r550_static 60` 采集。它不会启动驱动。检查 `issues` 之外的 `gyro_mean`、`yaw_change_deg`、原始速度和地图变化。150 ms 是本项目关键反馈间隔的复核线，不套用到低频电压或地图。静止均值约 2.266 rad/s 的历史异常即使数据连续也需拦截。
- 悬空记录中时间以主机写入首帧零速为基准。分开报告首次轮速反馈、最后超阈值时间和持续静止。空值表示窗口内未观测到。历史右轮约 +0.676 s 才明显响应。BLE 和里程计共用编码器，需独立录像或下位机数据区分采样、传输、积分残留和机械因素。没有 STM32 收包时间时不要把主机时间当成接收确认。
- `chassis/r550_bench.py` 仅用于悬空短测。实车分支直接依赖 rclpy，先核对当前版本的运行环境。不能将静态采集器的跨进程验证外推给控制程序。建图、已有地图导航、边建图边导航和连续探索分别验收。

## 输出与参考

按 `observed-pass`、`observed-fail`、`inferred`、`documented`、`untested` 区分证据。列出首个异常、可复核数字、仍缺的观察和下一步最小试验。对实车明确说明是否有运动输出、是否修改参数、哪些进程仍在运行。

诊断方法参考 [Robium ROS 2](https://github.com/robium-ai/robium/blob/ce944953d11ccdbd32613c4746389bc78a24e8c5/skills/ros2/SKILL.md)、[Navigation](https://github.com/robium-ai/robium/blob/ce944953d11ccdbd32613c4746389bc78a24e8c5/skills/navigation/SKILL.md)、[RViz2](https://github.com/robium-ai/robium/blob/ce944953d11ccdbd32613c4746389bc78a24e8c5/skills/rviz2/SKILL.md) 和 [Humble TF2 调试指南](https://docs.ros.org/en/humble/Tutorials/Intermediate/Tf2/Debugging-Tf2-Problems.html)。
