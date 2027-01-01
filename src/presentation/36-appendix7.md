---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
email: "zhouxzh@gdut.edu.cn"
header: "附录 4：ROS2 基础"
---

<!-- _class: cover -->

# 附录 4：ROS2 基础

<div class="byline">周贤中</div>

## 从通信原理到ROS 2编程


<!--
以距离监测为例，区分持续读数、一次请求和长时间任务。
-->

---

<!-- header: "附录 4：ROS2 基础　›　**ROS 2 运行环境**" -->

## ROS 2应用怎样通过客户端库调用下层通信功能？

![w:610](../appendix/img7/ros2-layered-architecture.svg)


<!--
从应用节点向下找到消息传递所依赖的中间件。
-->

---

## 在Docker中运行ROS 2 Humble

先按教材拉取固定的Humble桌面镜像，并设置本地标签。Windows使用WSL2 Ubuntu与Docker Desktop。

```bash
mkdir -p "$HOME/ros2_ws"
docker run --name ros2-classroom --network none -it \
  --mount type=bind,source="$HOME/ros2_ws",target=/root/ros2_ws \
  ros2-humble:classroom bash
```

挂载目录保留源码。保持容器运行，在宿主机的第二个终端进入同一容器。

```bash
docker exec -it ros2-classroom bash
```


<!--
确认多个终端位于同一容器，工作空间正确挂载。
-->

---

<!-- header: "附录 4：ROS2 基础　›　**话题发布与订阅**" -->

## 第一个发布与订阅实验

在同一容器的三个终端中都执行前两行，再分头运行节点。

```bash
source /opt/ros/humble/setup.bash
export ROS_DOMAIN_ID=88 ROS_LOCALHOST_ONLY=1

# 终端 A
ros2 run demo_nodes_cpp talker
# 终端 B
ros2 run demo_nodes_cpp listener
# 终端 C，核对节点、发布端和订阅端
ros2 node list
ros2 topic info /chatter --verbose
```


<!--
先启动发布者，再启动订阅者，观察连续消息。
-->

---

<!-- _class: center -->

## 找不到 /chatter，先检查什么？

<div class="split lesson"><div><h3>先看节点</h3><p>在第三个终端运行ros2 node list。</p><p>若发布者不在列表，核对容器、域号和本机通信设置。</p></div><div><h3>再看端点</h3><p>运行ros2 topic info /chatter --verbose。</p><p>对照消息类型、发布者和订阅者的QoS。</p></div></div>

> 只把订阅者换到另一个域，原来的发布者还能被它发现吗？


<!--
没有跨域桥接时不能。恢复相同域号并重启该节点，再观察输出。
-->

---

<!-- header: "附录 4：ROS2 基础　›　**通信接口与工作空间**" -->

## 连续数据、一次应答和长时任务分别用哪种通信模型？

![w:900](../appendix/img7/ros2-communication-models.svg)


<!--
让学生用一次传感器上报、一次查询和一次导航解释三类通信。
-->

---

## 通信接口与节点参数

| 接口 | 用途 | 机器人示例 |
| --- | --- | --- |
| Topic | 持续发布与订阅 | 激光扫描、点云 |
| Service | 请求与响应 | 状态查询 |
| Action | 目标、反馈、结果 | Nav2目标导航 |
| Parameter | 节点配置 | 地图分辨率 |

QoS规定传输可靠性、历史样本和队列深度。话题类型与通信策略都须兼容。


<!--
按是否连续、是否需要反馈逐行对照。
-->

---

## 能看到话题却收不到消息，怎样验证QoS？

在两个已加载ROS 2 Humble的终端使用相同的域号。终端A每秒发两次，终端B只读一条。

```bash
# 终端 A
ros2 topic pub -r 2 /classroom/qos_test std_msgs/msg/Float32 \
  '{data: 1.0}' --qos-reliability best_effort
# 终端 B
ros2 topic echo /classroom/qos_test \
  --qos-reliability best_effort --once
```

只把B改为reliable，发布端还能满足接收端的要求吗？

<!-- 要求可靠传输的订阅者与尽力传输的发布者不匹配。恢复订阅设置再试一次。 -->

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


<!--
区分源码目录、构建产物和加载环境的位置。
-->

---

<!-- header: "附录 4：ROS2 基础　›　**执行器与回调**" -->

## 执行器调度回调

![w:900](../appendix/img7/ros2-executor.svg)

默认单线程执行器串行处理回调。耗时回调会影响其他消息与定时事件。


<!--
举例说明长时间回调怎样影响下一个定时任务。
-->

---

<!-- _class: center -->

## 一次计时器回调怎样发布一条消息？

下面是节点类的片段，消息类型为 `std_msgs.msg.String`。

```python
# 在 __init__ 中注册发布者和计时器
self.pub = self.create_publisher(String, "status", 10)
self.timer = self.create_timer(0.5, self.tick)

# 在节点类中定义回调
def tick(self):
    self.pub.publish(String(data="ready"))
```

执行器持续运行时，理想情况下每秒发布几条消息？


<!--
周期为半秒，理想频率为 2 Hz。回调阻塞时要观察实际间隔。
-->

---

## 从源文件到可运行节点，哪一步登记了入口？

准备好教材中的classroom_ros功能包。检查setup.py中的console_scripts，再在工作空间根目录运行。

```bash
cd ~/ros2_ws
colcon build --symlink-install --packages-select classroom_ros
source install/setup.bash
ros2 pkg executables classroom_ros
ros2 run classroom_ros sensor_demo
```

若列表里没有sensor_demo，先核对入口名称和当前终端加载的工作空间。

<!-- 构建成功后，新终端也需要加载工作空间。解释包名、入口名与 Python 文件的关系。 -->

---

## 修改参数，消息中的距离怎样变化？

在另一个终端加载相同环境，保持模拟传感器运行。

```bash
source ~/ros2_ws/install/setup.bash
ros2 topic echo /classroom/range --once
ros2 param get /sensor_demo offset
ros2 param set /sensor_demo offset 0.25
ros2 topic echo /classroom/range --once
```

示例原始读数为1.0，偏移量从0变为0.25。为什么不用重启就能读到1.25？

<!-- 模拟节点在运行中读取 offset。把参数改回 0，观察读数是否恢复。 -->

---

## 订阅者、服务和动作客户端

- `create_subscription()` 注册距离消息回调。
- `create_service()` 提供开启或暂停监测的服务。
- `call_async()` 返回Future，由执行器处理响应。
- `ActionClient.send_goal_async()` 发送目标并接收反馈与结果。

通过 `ros2 param set` 修改距离参数，观察监测状态；用C++ 订阅节点验证跨语言通信。


<!--
比较订阅回调和异步请求返回时的处理方式。
-->

---

<!-- header: "附录 4：ROS2 基础　›　**节点编排与跨语言通信**" -->

## 用一份launch文件启动两个传感器

停止上一个模拟节点。在已准备好dual_sensor.launch.py的工作空间中执行。

```bash
cd ~/ros2_ws
ros2 launch ./dual_sensor.launch.py
```

| 节点名 | 重映射后的话题 | 偏移量 | 预期值 |
|---|---|---:|---:|
| front_sensor | /classroom/front_range | 0 | 1.0 |
| rear_sensor | /classroom/rear_range | 0.5 | 1.5 |

同一份程序通过参数区分读数，通过话题重映射区分来源。

<!-- 在另一终端查看节点列表并分别订阅两路读数。 -->

---

## Python发布的距离，C++ 能直接读取吗？

先结束双传感器演示。在工作空间根目录打开两个终端。

```bash
# 终端 A，编译并启动C++订阅节点
colcon build --packages-select cpp_classroom
source install/setup.bash
ros2 run cpp_classroom range_listener
# 终端 B，启动Python发布节点
source install/setup.bash
ros2 run classroom_ros sensor_demo
```

观察终端A的距离值。若沿用上一页的新话题名，原订阅端还能收到数据吗？

<!-- 若没有数据，核对话题名、消息类型和QoS。 -->

<!-- 两端共享消息定义即可跨语言通信。还要保证域号、名称、通信策略匹配。 -->

---

<!-- header: "附录 4：ROS2 基础　›　**坐标变换与可视化**" -->

## TF2与URDF

![w:390](../appendix/img7/ros2-transform-tree.svg)

TF2保存坐标系的变换，URDF描述刚体、关节及机器人结构。使用 `tf2_echo` 查询变换，并在RViz2的统一坐标系观察数据。


<!--
在机器人树中找出底盘与雷达之间的固定变换。
-->

---

<!-- _class: center -->

## 同一个点在两个坐标系中为何数值不同？

<div class="split lesson"><div><h3>雷达坐标系</h3><p>假设雷达位于底盘中心前方0.2 m，两个坐标系朝向一致。</p><p>目标在雷达正前方1 m。</p></div><div><h3>底盘坐标系</h3><p>把安装位置的平移加到测量值上。</p><p>目标在底盘中心正前方1.2 m。</p></div></div>

> 如果雷达朝向反转，直接加0.2 m还对吗？


<!--
先旋转再平移。雷达反向时，该点在底盘坐标中为 −0.8 m。
-->

---

<!-- header: "附录 4：ROS2 基础　›　**坐标变换与数据回放**" -->

## 怎样核对激光雷达在底盘上的安装位置？

模拟雷达向前偏移0.12 m、向上偏移0.22 m，坐标轴方向与底盘一致。

```bash
ros2 run tf2_ros static_transform_publisher \
  --x 0.12 --y 0 --z 0.22 \
  --roll 0 --pitch 0 --yaw 0 \
  --frame-id demo_base --child-frame-id demo_laser
```

在另一终端查询变换。交换两个坐标系的顺序，平移量如何变化？

```bash
ros2 run tf2_ros tf2_echo demo_base demo_laser
```

<!-- 本例没有旋转，逆变换的位移逐项取反。若有旋转，需先按逆旋转变换位移。 -->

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


<!--
说明录制哪些话题才能重现当前观察。
-->

---

<!-- header: "附录 4：ROS2 基础　›　**多机通信与排查**" -->

## 两台电脑上的节点为什么互相看不见？

在同一个课堂网络中，两个终端都加载Humble，在启动示例节点前检查发现域和本机限制。

```bash
export ROS_DOMAIN_ID=88
export ROS_LOCALHOST_ONLY=0
```

一台运行talker，另一台运行listener。先确认能收消息，再只改接收端域号并重启接收节点。

> 恢复域号后仍然收不到，怎样区分没有发现发布者与QoS不兼容？

<!-- 先看节点和端点数量，再用 ros2 topic info /chatter --verbose 核对通信策略。 -->

---

## 实验练习

1. 启动示例节点，观察话题、QoS和域号变化。
2. 编译Python功能包，修改参数并使用服务控制监测状态。
3. 编写动作客户端，观察目标、反馈、结果。
4. 使用launch启动两个实例，验证Python与C++ 节点通信。
5. 计算并查询TF，记录和回放消息。


<!--
每组选择一次通信实验，改变一个变量并解释观察结果。
-->
