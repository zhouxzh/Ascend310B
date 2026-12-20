---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "《昇腾310B实战》教材配套演示"
footer: "附录 7：ROS2 基础"
---

<!-- _class: cover -->

# 附录 7：ROS2 基础

<div class="byline">周贤中</div>

## 从通信原理到 ROS 2 编程

<div class="source"><a href="../appendix/appendix7.html">附录教程</a> · <a href="../experiment/case6.html">智能小车案例</a></div>

---

## ROS 2 的软件分层

![w:610](../appendix/img7/ros2-layered-architecture.svg)

---

## 在 Docker 中运行 ROS 2 Humble

先按教材拉取固定的 Humble 桌面镜像，并设置本地标签。Windows 使用 WSL2 Ubuntu 与 Docker Desktop。

```bash
mkdir -p "$HOME/ros2_ws"
docker run --name ros2-classroom --network none -it \
  --mount type=bind,source="$HOME/ros2_ws",target=/root/ros2_ws \
  ros2-humble:classroom bash
```

第二个宿主终端可使用 `docker exec -it ros2-classroom bash` 进入同一个 ROS 环境。挂载目录保留源码。

---

## 第一个发布与订阅实验

每个终端加载 Humble，并采用独立课堂域。

```bash
source /opt/ros/humble/setup.bash
export ROS_DOMAIN_ID=88 ROS_LOCALHOST_ONLY=1

# 终端 A
ros2 run demo_nodes_cpp talker
# 终端 B
ros2 run demo_nodes_cpp listener
```

另开终端查询 `ros2 node list` 和 `ros2 topic info /chatter --verbose`。

---

## 三种通信模型

![w:900](../appendix/img7/ros2-communication-models.svg)

---

## 通信接口与节点参数

| 接口 | 用途 | 机器人示例 |
| --- | --- | --- |
| Topic | 持续发布与订阅 | 激光扫描、点云 |
| Service | 请求与响应 | 状态查询 |
| Action | 目标、反馈、结果 | Nav2 目标导航 |
| Parameter | 节点配置 | 地图分辨率 |

QoS 规定传输可靠性、历史样本和队列深度。话题类型与通信策略都须兼容。

---

## 功能包与工作空间

```bash
mkdir -p ~/ros2_ws/src
cd ~/ros2_ws/src
ros2 pkg create --build-type ament_python \
  --dependencies rclpy std_msgs std_srvs --node-name sensor_demo classroom_ros
cd ~/ros2_ws
colcon build --symlink-install --packages-select classroom_ros
source install/setup.bash
```

在 `src` 维护源码。`build`、`install` 和 `log` 由构建过程生成。

---

## 执行器调度回调

![w:900](../appendix/img7/ros2-executor.svg)

默认单线程执行器串行处理回调。耗时回调会影响其他消息与定时事件。

---

## 使用 Python 节点和 launch

- `create_publisher` 创建消息发布者。
- `create_timer` 注册周期回调。
- `declare_parameter` 与 `get_parameter` 提供可配置参数。
- `rclpy.spin` 运行节点并处理回调。

教材的 `sensor_demo` 模拟距离值，`dual_sensor.launch.py` 同时启动前后两个节点，通过重映射区分话题。

---

## 订阅者、服务和动作客户端

- `create_subscription()` 注册距离消息回调。
- `create_service()` 提供开启或暂停监测的服务。
- `call_async()` 返回 Future，由执行器处理响应。
- `ActionClient.send_goal_async()` 发送目标并接收反馈与结果。

通过 `ros2 param set` 修改距离参数，观察监测状态；用 C++ 订阅节点验证跨语言通信。

---

## TF2 与 URDF

![w:390](../appendix/img7/ros2-transform-tree.svg)

TF2 保存坐标系的变换，URDF 描述刚体、关节及机器人结构。使用 `tf2_echo` 查询变换，并在 RViz2 的统一坐标系观察数据。

---

## 可视化与数据回放

- RViz2：地图、TF、机器人、激光、点云和语义标记。
- rqt_graph：节点和话题连接。
- rqt_plot：数值话题的时间曲线。
- rosbag2：记录、检查、回放消息。

```bash
ros2 bag record -o range_demo /classroom/range
ros2 bag info range_demo
ros2 bag play range_demo
```

---

## 实验练习

1. 启动示例节点，观察话题、QoS 和域号变化。
2. 编译 Python 功能包，修改参数并使用服务控制监测状态。
3. 编写动作客户端，观察目标、反馈、结果。
4. 使用 launch 启动两个实例，验证 Python 与 C++ 节点通信。
5. 计算并查询 TF，记录和回放消息。

<div class="source"><a href="../appendix/appendix7.html">附录 7 教程及练习</a></div>
