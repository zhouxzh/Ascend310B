---
title: "附录 4：ROS2 基础"
author: [周贤中]
subject: "Markdown"
keywords: [ROS2, Humble, Docker, DDS, QoS, colcon, rclpy, rclcpp, launch, TF2, URDF, RViz2]
lang: zh-cn
pdfPluginLayout: true
pdfCompactListings: true
next: /appendix/appendix4.html
---

# 附录 4：ROS2 基础

机器人中的设备驱动、算法和人机交互程序需要交换数据、协调任务。ROS 2（Robot Operating System 2）提供组织这些程序的通信接口、开发工具和功能包。本附录以Ubuntu 22.04上的ROS 2 Humble为例，学习软件分层、通信与执行机制，并通过同一个模拟距离传感器逐步掌握发布订阅、服务、动作客户端、参数、launch与TF2编程。所有基础实验均可在电脑上的ROS 2环境中完成。

## ROS 2的软件架构 {#src-appendix-appendix7-scope}

### 节点、客户端库与中间件

ROS 2是运行在Linux等操作系统上的机器人软件框架。一个节点（Node）是具有名称及通信接口的计算单元，一个进程可以运行一个或多个节点。假设距离测量节点用C++ 编写，数据监测节点用Python编写，两个进程仍然能够按照统一的消息定义交换数据。

![ROS 2两个进程通过rcl、RMW和DDS通信的软件分层](img7/ros2-layered-architecture.png){#fig:appendix7-ros2-architecture .appendix7-figure width=100mm}

*图1　ROS 2客户端库、核心接口、中间件抽象及DDS通信层。*

- 应用层使用 `rclpy`（Python）或 `rclcpp`（C++）创建节点、发布者、订阅者与回调。
- `rcl` 是共同的C语言核心接口，管理节点、通信对象及相关运行机制。
- RMW（ROS Middleware）是中间件抽象层，使上层通过统一接口访问不同的通信实现，例如Fast DDS或Cyclone DDS。
- DDS（Data Distribution Service，数据分发服务）提供分布式发现、端点匹配和消息传输，并通过QoS配置传输质量。

### 一条消息怎样到达另一个节点

发布者调用 `publish()` 后，ROS 2将消息按接口定义交给中间件传输。订阅端在同一发现域内匹配话题名、类型与兼容的QoS，消息到达后由执行器安排订阅回调。通过这一机制，节点可以跨语言、跨进程或跨主机协作。节点不需要预先硬编码另一个节点的IP和端口，DDS的发现配置负责建立可达端点之间的通信关系。ROS 2的命令行daemon用于加速部分图查询，应用节点的DDS通信可独立运行。

本附录学习可迁移的ROS 2原理与编程方法。真实硬件、导航方案、NPU模型部署及实车测试见[案例 6：智能小车](../experiment/case6.md)。

## 环境与第一个通信实验

### 准备ROS 2 Humble

推荐在Ubuntu 22.04电脑、虚拟机或Docker容器中学习ROS 2。桌面环境提供RViz2和rqt。若选择直接安装系统版本，按 [ROS 2 Humble官方安装指南](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debians.html) 配置ROS软件源，再安装 `ros-humble-desktop` 与 `python3-colcon-common-extensions`。纳入程序开发的练习需要 `colcon`、`rclpy` 和标准接口包。

### 使用Docker安装与运行ROS 2 {#appendix7-docker}

Docker镜像包含ROS 2、Ubuntu用户空间和依赖，工作空间通过挂载保存在宿主机。以下以x86-64 Linux或Windows WSL2 Ubuntu为例。Windows用户启用Docker Desktop的Ubuntu WSL集成，Linux用户使用Docker Engine。[Docker基础操作](appendix2.md)见附录2。

<!-- pdf-needspace:9 -->

**获取镜像。** 在宿主机Ubuntu或WSL终端中执行以下命令，使用与案例6一致的固定Humble桌面镜像。SHA-256摘要分两行拼接，以保留完整的版本标识。

```bash
docker info --format '{{.ServerVersion}}'
ROS_SHA='fb07245b32187d74350be25323d8ad2f8'\
'ca5c25c325759911a1eff2267a49c1e'
ROS_IMAGE="osrf/ros:humble-desktop@sha256:$ROS_SHA"
docker pull --platform linux/amd64 "$ROS_IMAGE"
docker tag "$ROS_IMAGE" ros2-humble:classroom
```

`docker pull` 下载镜像，`docker tag` 为其设置本地名称。其他CPU架构应选择对应平台的镜像。如果已有 `smart-car:humble` 镜像，可以直接复用，也可为课堂练习添加以下标签。

```bash
docker tag smart-car:humble ros2-humble:classroom
```

**创建容器。** 在宿主机创建工作空间并挂载到容器内：

```bash
mkdir -p "$HOME/ros2_ws"
docker run --name ros2-classroom --network none -it \
  -v "$HOME/ros2_ws:/root/ros2_ws" \
  ros2-humble:classroom bash
```

**检查ROS环境。** 进入容器后执行：

```bash
source /opt/ros/humble/setup.bash
echo "$ROS_DISTRO"
command -v colcon
ros2 pkg executables demo_nodes_cpp
```

应显示 `humble`、`colcon` 路径与示例节点列表。`--network none` 保留容器内部回环通信，`-v` 挂载使容器内的 `~/ros2_ws` 对应宿主工作空间。不同架构或系统环境的构建产物须分别生成。

**在多个终端中使用同一容器**

如果容器仍在运行，在宿主机上另开一个终端，进入同一容器。

```bash
docker exec -it ros2-classroom bash
```

如果容器已经停止，在宿主机上重新启动它并连接到主终端。

```bash
docker start -ai ros2-classroom
```

进入容器后，每个终端都要按下一节的步骤加载ROS环境。

**运行RViz2（Windows WSLg）。** 使用以下命令创建支持图形显示的独立容器：

```bash
test -S /mnt/wslg/.X11-unix/X0
docker run --rm -it --name ros2-classroom-gui --network none \
  -e DISPLAY=:0 -e QT_X11_NO_MITSHM=1 \
  -e LIBGL_ALWAYS_SOFTWARE=1 \
  -v /mnt/wslg/.X11-unix:/tmp/.X11-unix:ro \
  -v "$HOME/ros2_ws:/root/ros2_ws" \
  ros2-humble:classroom bash
```

加载ROS环境后，在图形容器中执行 `rviz2`。如需发布数据，另开宿主机终端，用下面的命令进入同一个容器。

```bash
docker exec -it ros2-classroom-gui bash
```

退出容器后，挂载的工作空间仍保存在宿主机上。

项目需要额外功能包时，可在Dockerfile中用 `FROM` 指定基础镜像，用 `RUN` 安装依赖。以案例 6 的显示端为例，在x86-64电脑的WSL Ubuntu中进入 `samples/case6`，构建并检查镜像。

```bash
docker build --platform linux/amd64 -t smart-car:humble ros2/astra_preview
docker image inspect smart-car:humble
```

第一条命令的最后一个参数指定构建目录。第二条命令用于核对镜像名称和架构。这里生成的是电脑端的显示镜像。

### 加载环境与隔离实验域

无论直接安装还是通过容器运行，每个新终端都先加载ROS环境，再设置课堂实验的域号。此处使用域88和本机通信。

```bash
source /opt/ros/humble/setup.bash
export ROS_DOMAIN_ID=88
export ROS_LOCALHOST_ONLY=1
echo "$ROS_DISTRO"
ros2 pkg executables demo_nodes_cpp
```

预期发行版为 `humble`，内置示例功能包包含 `talker` 和 `listener`。如果示例功能包尚未安装，可在已配置ROS软件源的教学电脑安装 `ros-humble-demo-nodes-cpp`。本节命令均不需要NPU和机器人硬件。

### 发布与订阅

在终端A启动发布者：

```bash
ros2 run demo_nodes_cpp talker
```

在终端B加载相同的ROS环境和域号，启动订阅者：

```bash
ros2 run demo_nodes_cpp listener
```

观察两个终端。发布者持续发送递增编号的字符串，订阅者收到对应内容。另开终端C，在相同ROS环境下执行：

```bash
ros2 node list
ros2 node info /talker
ros2 topic list -t
ros2 topic info /chatter --verbose
ros2 topic echo /chatter --once
ros2 topic hz /chatter
```

预期可看到 `/talker` 与 `/listener` 节点，以及类型为 `std_msgs/msg/String` 的 `/chatter` 话题。

`topic info --verbose` 显示通信端点与QoS，`topic echo` 读取实际消息，`topic hz` 统计接收频率。实验结束后分别按 `Ctrl+C` 停止程序。

## 节点、话题、服务与动作

节点（Node）是ROS 2的基本计算单元。一个节点具有名称、接口和参数，能够同时提供多个通信端点。节点和通信连接共同形成ROS计算图。

![话题、服务和动作的三种消息交互方式](img7/ros2-communication-models.png){#fig:appendix7-communication .appendix7-figure width=93mm}

*图2　话题、服务与动作的通信模型。*

<!-- pdf-needspace:6 -->

**表1　ROS 2常用接口及机器人用途**

| 接口 | 适用方式 | 示例 |
| ---------------- | -------------------------------- | -------------------------------- |
| 话题 | 发布与订阅连续数据 | 激光扫描、图像 |
| 服务 | 请求与响应 | 查询状态、修改配置 |
| 动作 | 目标、反馈、结果、取消 | 导航到指定位置 |
| 参数 | 读取或修改节点配置 | 速度上限、分辨率 |

### 话题与消息类型

话题名是通信双方约定的逻辑通道，DDS在匹配的通信端点间传输数据。消息类型规定数据字段。例如 `/scan` 使用 `sensor_msgs/msg/LaserScan`，包含时间戳、角度范围和距离数组。ROS 2接口定义文件使用 `.msg` 描述消息字段、`.srv` 描述请求和响应、`.action` 描述目标、结果、反馈，构建时生成相应语言的类型支持。使用以下命令查看类型定义：

```bash
ros2 interface show sensor_msgs/msg/LaserScan
ros2 interface show geometry_msgs/msg/Twist
ros2 interface show std_srvs/srv/SetBool
ros2 interface show action_tutorials_interfaces/action/Fibonacci
```

`Twist` 包含线速度 `linear` 与角速度 `angular`，差速底盘常使用 `linear.x`（m/s）和 `angular.z`（rad/s）。

练习时使用独立的字符串话题。先在第一个终端启动订阅，等待消息。

```bash
ros2 topic echo /classroom/text std_msgs/msg/String
```

再在第二个终端发布一次字符串，观察第一个终端收到的内容。

```bash
ros2 topic pub --once /classroom/text \
  std_msgs/msg/String '{data: "hello ROS 2"}'
```

这样可以直接验证消息的内容、类型和连接关系。话题允许多个发布者和多个订阅者，发布端定期发送数据时不必等待接收方完成处理。消息也可以包含数组、时间戳及坐标系等结构化信息。

### 服务与动作

服务适合短时请求。使用ROS 2自带的加法服务演示：

```bash
# 终端 A
ros2 run demo_nodes_cpp add_two_ints_server

# 终端 B
ros2 service list -t
ros2 service type /add_two_ints
ros2 service call /add_two_ints \
  example_interfaces/srv/AddTwoInts '{a: 3, b: 5}'
```

预期返回 `sum=8`。在终端A停止服务后，再尝试调用，观察客户端等待服务出现的行为。

动作适合需要持续执行的工作。使用示例Fibonacci动作服务器（需要 `ros-humble-action-tutorials-py`）：

```bash
# 终端 A
ros2 run action_tutorials_py fibonacci_action_server

# 终端 B
ros2 action list -t
ros2 action info /fibonacci
ros2 action send_goal /fibonacci \
  action_tutorials_interfaces/action/Fibonacci \
  '{order: 5}' --feedback
```

程序接收目标，执行期间返回部分序列作为反馈，结束后返回结果。动作服务器还可以拒绝目标，执行期间客户端能够提出取消请求。服务的通信过程为一次请求和响应，动作在此基础上提供目标状态、反馈和结果，适用于需要较长时间的任务。

### QoS与通信质量

QoS（Quality of Service，服务质量）规定消息如何传输及保存。常用策略如下。

- Reliability（可靠性）选择 `reliable` 或 `best_effort`。高频雷达等传感器常采用尽力传送，地图及关键低频信息可以采用可靠传送。
- Durability（持久性）采用 `transient_local` 时，发布者可为后来加入的订阅者保留历史样本。占用地图常用这一策略。
- History（历史）与Depth（深度）决定队列保留方式及样本数量。

同名同类型的话题只有在通信策略兼容时才能建立连接。例如，仅提供 `best_effort` 的发布者无法满足要求 `reliable` 的订阅者。使用课堂话题可以直接验证。终端A持续发布距离值，终端B查询发布策略和接收数据：

```bash
# 终端 A
ros2 topic pub -r 2 /classroom/qos_test std_msgs/msg/Float32 \
  '{data: 1.0}' --qos-reliability best_effort

# 终端 B
ros2 topic info /classroom/qos_test --verbose
ros2 topic echo /classroom/qos_test --qos-reliability best_effort --once
```

把终端B的 `best_effort` 改成 `reliable` 后应无法接收此发布者的消息，并可能出现QoS不兼容提示，按 `Ctrl+C` 退出即可。将订阅端重新设置为 `best_effort` 后恢复接收。ROS 2官方文档的 [QoS策略及兼容关系](https://github.com/ros2/ros2_documentation/blob/humble/source/Concepts/Intermediate/About-Quality-of-Service-Settings.rst) 可用于进一步理解通信匹配。

## 工作空间与节点编程

### 建立工作空间

ROS 2工作空间包含源码与构建产物。`colcon` 根据功能包的构建类型和依赖进行编译与安装。

```text
ros2_ws/
├── src/           # 自己维护的功能包源码
├── build/         # 编译中间文件
├── install/       # 安装后的程序及环境入口
└── log/           # 构建日志
```

功能包使用 `package.xml` 声明名称、版本和依赖。

- C++ 包通常采用 `ament_cmake`，编译配置位于 `CMakeLists.txt`。
- Python包通常采用 `ament_python`，由 `setup.py` 和 `setup.cfg` 指定安装及可执行入口。

以下在已安装ROS 2 Humble和 `colcon` 的课堂电脑上创建独立练习目录。

```bash
source /opt/ros/humble/setup.bash
mkdir -p ~/ros2_ws/src
cd ~/ros2_ws/src
ros2 pkg create --build-type ament_python \
  --dependencies rclpy std_msgs std_srvs \
  --node-name sensor_demo classroom_ros
```

指定 `--node-name sensor_demo` 后，创建功能包的工具会生成节点文件，并在 `console_scripts` 中登记入口。以后用 `ros2 run` 启动该节点时，系统会调用相应Python模块的 `main()` 函数。

增加节点后，须在 `setup.py` 中登记入口并重新构建。在 `~/ros2_ws/src/classroom_ros/` 下，将 `classroom_ros/sensor_demo.py` 替换为以下程序。

### 编写模拟传感器节点

```python
import rclpy
from rclpy.node import Node
from std_msgs.msg import Float32


class SensorDemo(Node):
    def __init__(self):
        super().__init__('sensor_demo')
        self.declare_parameter('offset', 0.0)
        self.publisher = self.create_publisher(
            Float32, 'classroom/range', 10)
        self.timer = self.create_timer(0.5, self.publish_range)

    def publish_range(self):
        offset = self.get_parameter('offset').value
        message = Float32()
        message.data = 1.0 + offset
        self.publisher.publish(message)


def main(args=None):
    rclpy.init(args=args)
    node = SensorDemo()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
```

程序每隔0.5秒发布一个模拟距离值。`create_publisher` 创建发布接口，其中参数 `10` 为保持最近消息的队列深度。`create_timer` 注册定时回调，`offset` 是可修改的浮点参数。`rclpy.init` 初始化ROS通信上下文，`rclpy.spin` 将节点加入执行器，处理回调直至程序结束。

![ROS 2执行器等待通信及定时事件并调用相应回调](img7/ros2-executor.png){#fig:appendix7-executor .appendix7-figure width=84mm}

*图3　ROS 2执行器与订阅、定时器、服务回调。*

执行器（Executor）等待通信和定时事件就绪，再调用相应函数。默认的单线程执行器串行处理回调。如果一次回调执行时间很长，其他已就绪的订阅、定时器和服务处理也会延迟。因此不宜在订阅回调中使用长时间阻塞等待。对于确实需要并行处理的任务，可以选择多线程执行器并配合回调组控制并发范围，同时同步共享数据。服务与动作客户端使用异步请求，可在等待结果期间继续处理其他回调。

在工作空间根目录构建功能包，并加载生成的环境：

```bash
cd ~/ros2_ws
colcon build --symlink-install --packages-select classroom_ros
source install/setup.bash
ros2 pkg executables classroom_ros
ros2 run classroom_ros sensor_demo
```

在另一终端加载相同的ROS环境和工作空间，设置与此前一致的课堂域号，并执行：

```bash
source ~/ros2_ws/install/setup.bash
ros2 topic echo /classroom/range --once
ros2 param list /sensor_demo
ros2 param get /sensor_demo offset
ros2 param set /sensor_demo offset 0.25
ros2 topic echo /classroom/range --once
```

参数修改前距离为1.0，修改后为1.25。节点在运行中读取参数，因而无需重启。若要在启动时就设定初始偏移量，先停止原节点，再执行以下命令。

```bash
ros2 run classroom_ros sensor_demo --ros-args -p offset:=0.5
```

### 编写订阅者与服务节点

接下来编写一个距离监测节点。当收到距离消息时，比较阈值并输出监测结果。另提供 `/classroom/monitor_enabled` 服务，用于开启或暂停监测。创建 `~/ros2_ws/src/classroom_ros/classroom_ros/range_monitor.py`：

```python
import rclpy
from rclpy.node import Node
from std_msgs.msg import Float32
from std_srvs.srv import SetBool


class RangeMonitor(Node):
    def __init__(self):
        super().__init__('range_monitor')
        self.enabled = True
        self.declare_parameter('threshold', 0.8)
        self.subscription = self.create_subscription(
            Float32, 'classroom/range', self.on_range, 10)
        self.service = self.create_service(
            SetBool, 'classroom/monitor_enabled', self.on_enable)

    def on_range(self, message):
        if not self.enabled:
            return
        threshold = self.get_parameter('threshold').value
        state = 'near' if message.data < threshold else 'clear'
        self.get_logger().info(f'{state}: {message.data:.2f} m')

    def on_enable(self, request, response):
        self.enabled = request.data
        response.success = True
        response.message = 'enabled' if self.enabled else 'disabled'
        return response


def main(args=None):
    rclpy.init(args=args)
    node = RangeMonitor()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
```

`create_subscription()` 指定消息类型、话题、订阅回调与队列深度。收到消息后，`on_range()` 读取消息的 `data` 字段。

本例服务使用 `std_srvs/srv/SetBool`，请求携带布尔值，`on_enable()` 修改监测状态并返回 `success` 和 `message`。由于默认执行器串行处理两个回调，这个布尔状态不需要额外的并发保护。

在 `classroom_ros/setup.py` 的 `entry_points` 中保留原有入口，并增加监测节点入口：

```python
entry_points={
    'console_scripts': [
        'sensor_demo = classroom_ros.sensor_demo:main',
        'range_monitor = classroom_ros.range_monitor:main',
    ],
},
```

重新编译并加载环境。各终端沿用课堂域设置，分别执行对应命令。

```bash
cd ~/ros2_ws
colcon build --symlink-install --packages-select classroom_ros
source install/setup.bash
# 终端A：模拟传感器
ros2 run classroom_ros sensor_demo
# 终端B：加载工作空间后运行监测节点
source ~/ros2_ws/install/setup.bash
ros2 run classroom_ros range_monitor
```

第三个终端查询并修改监测状态：

```bash
ros2 service call /classroom/monitor_enabled \
  std_srvs/srv/SetBool '{data: false}'
ros2 service call /classroom/monitor_enabled \
  std_srvs/srv/SetBool '{data: true}'
ros2 param set /sensor_demo offset -0.5
```

预计监测节点暂停后不再输出测量信息，恢复后继续输出；距离为0.50 m时输出 `near`。这里已经形成一个完整的应用链路：模拟传感器发布数据、监测节点处理数据、服务接口改变工作状态，参数调整判断条件。

<!-- pdf-needspace:11 -->

## 服务与动作客户端编程

### 服务客户端：异步请求与Future

上述CLI服务调用也可以由程序发起。保存以下示例为 `~/ros2_ws/enable_monitor.py`，在监测节点运行时使用 `python3 enable_monitor.py` 执行。

```python
import rclpy
from std_srvs.srv import SetBool


def main():
    rclpy.init()
    node = rclpy.create_node('monitor_client')
    try:
        client = node.create_client(SetBool, 'classroom/monitor_enabled')
        if not client.wait_for_service(timeout_sec=5.0):
            raise RuntimeError('monitor service unavailable')
        request = SetBool.Request()
        request.data = True
        future = client.call_async(request)
        rclpy.spin_until_future_complete(node, future, timeout_sec=5.0)
        if not future.done():
            raise TimeoutError('monitor service timeout')
        response = future.result()
        print(response.success, response.message)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
```

`call_async()` 返回Future对象，代表尚未完成的请求。执行器在等待期间继续处理通信事件，收到服务响应后Future完成。这里在主函数中调用 `spin_until_future_complete`，可以清楚展示一次请求的生命周期；在节点已有的回调中，通常为Future注册完成回调，避免阻塞执行器。

### 动作客户端：发送目标、接收反馈与结果

将下面的程序保存为 `~/ros2_ws/fibonacci_client.py`。确认已安装 `action_tutorials_interfaces`，在另一个终端启动前文的Fibonacci动作服务器。保存程序后，在 `~/ros2_ws` 目录执行 `python3 fibonacci_client.py`，观察反馈和最终结果。

```python
import rclpy
from rclpy.action import ActionClient
from action_tutorials_interfaces.action import Fibonacci


def main():
    rclpy.init()
    node = rclpy.create_node('fibonacci_client')
    try:
        client = ActionClient(node, Fibonacci, 'fibonacci')
        if not client.wait_for_server(timeout_sec=5.0):
            raise RuntimeError('action server unavailable')
        goal = Fibonacci.Goal()
        goal.order = 5
        accepted = client.send_goal_async(
            goal,
            feedback_callback=lambda msg: print(
                msg.feedback.partial_sequence))
        rclpy.spin_until_future_complete(node, accepted, timeout_sec=5.0)
        if not accepted.done() or not accepted.result().accepted:
            raise RuntimeError('goal not accepted')
        result = accepted.result().get_result_async()
        rclpy.spin_until_future_complete(node, result, timeout_sec=15.0)
        if not result.done():
            raise TimeoutError('action result timeout')
        response = result.result()
        print(response.status, list(response.result.sequence))
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
```

动作包含三个不同阶段：等待目标应答、执行过程中接收反馈、等待最终结果。目标被接收后返回目标句柄，客户端通过它获取结果或调用 `cancel_goal_async()` 请求取消。服务端使用 `ActionServer` 接收目标，在执行回调中发布反馈，并在结束时报告成功、失败或取消状态。完整动作服务器编程可参考 [ROS 2 Humble动作示例](https://github.com/ros2/ros2_documentation/blob/humble/source/Tutorials/Intermediate/Writing-an-Action-Server-Client/Py.rst)。

<!-- pdf-needspace:10 -->

## 节点编排与跨语言通信

### 用launch启动多个节点

复杂系统需要按一组配置启动多个进程。ROS 2的launch文件描述功能包、可执行程序、节点名称、参数及话题重映射。将以下内容保存为 `~/ros2_ws/dual_sensor.launch.py`：

```python
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(package='classroom_ros', executable='sensor_demo',
             name='front_sensor', parameters=[{'offset': 0.0}],
             remappings=[('classroom/range', 'classroom/front_range')]),
        Node(package='classroom_ros', executable='sensor_demo',
             name='rear_sensor', parameters=[{'offset': 0.5}],
             remappings=[('classroom/range', 'classroom/rear_range')]),
    ])
```

停止前一轮的独立示例节点，在工作空间环境下运行：

```bash
cd ~/ros2_ws
ros2 launch ./dual_sensor.launch.py
```

在另一终端查询 `ros2 node list` 与两个输出话题。预计前置和后置模拟传感器分别发布1.0与1.5。重映射可以在启动时修改通信名称，通用节点就能够在多个位置复用同一份实现。

### C++ 节点与Python节点互相通信

ROS 2的消息接口与语言无关。为了验证跨语言通信，再使用 `ament_cmake` 创建一个C++ 订阅节点：

```bash
cd ~/ros2_ws/src
ros2 pkg create --build-type ament_cmake \
  --dependencies rclcpp std_msgs --node-name range_listener cpp_classroom
```

将 `~/ros2_ws/src/cpp_classroom/src/range_listener.cpp` 替换为：

```cpp
#include <memory>
#include "rclcpp/rclcpp.hpp"
#include "std_msgs/msg/float32.hpp"

class RangeListener : public rclcpp::Node {
public:
    RangeListener() : Node("cpp_range_listener") {
        subscription_ = create_subscription<std_msgs::msg::Float32>(
            "classroom/range", 10,
            [this](const std_msgs::msg::Float32 & msg) {
                RCLCPP_INFO(get_logger(), "range %.2f m", msg.data);
            });
    }

private:
    rclcpp::Subscription<std_msgs::msg::Float32>::SharedPtr subscription_;
};
int main(int argc, char **argv) {
    rclcpp::init(argc, argv);
    rclcpp::spin(std::make_shared<RangeListener>());
    rclcpp::shutdown();
    return 0;
}
```

`--node-name` 已生成CMake编译目标及安装规则。在工作空间根目录执行：

```bash
cd ~/ros2_ws
colcon build --packages-select cpp_classroom
source install/setup.bash
ros2 run cpp_classroom range_listener
```

保持C++订阅节点运行，在另一个已加载工作空间的终端中启动前面编写的Python模拟传感器。

```bash
ros2 run classroom_ros sensor_demo
```

回到第一个终端，观察收到的距离值。两个节点使用相同的话题和消息类型，服务质量（QoS）设置也相互兼容，因此用不同语言编写的节点可以通信。

## 坐标变换TF2与机器人模型URDF

### 坐标系与时间戳

机器人上的传感器通常在各自坐标系中输出数据。一台激光雷达测得前方1 m有障碍，这个位置随机器人运动而改变。ROS 2的TF2保存坐标系之间随时间变化的刚体变换，使应用能够把不同来源的数据变换到同一坐标系。

![参考坐标、机器人坐标与传感器的TF树](img7/ros2-transform-tree.png){#fig:appendix7-transform-tree .appendix7-figure width=104mm}

*图4　动态位姿与固定传感器安装变换组成坐标树。*

设子坐标系中的点为 $\mathbf p_s$。若子坐标系相对于父坐标系的旋转矩阵为 $R$，平移向量为 $\mathbf t$，则父坐标系中的点为

$$
\mathbf p_b=R\mathbf p_s+\mathbf t.
$$

例如 `demo_laser` 相对于 `demo_base` 平移 $(0.12,0,0.22)$ m，旋转为零，雷达测到局部点 $(1,0,0)$ m，则在机器人坐标系中为 $(1.12,0,0.22)$ m。如果机器人在 `world` 中有新的位置与方向，还可以继续通过上一级变换求得世界坐标。

在ROS 2中，`/tf` 传播随时间变化的变换，`/tf_static` 传播固定变换。`geometry_msgs/msg/TransformStamped` 包含参考坐标系、子坐标系、时间戳、平移和四元数旋转。TF2的Buffer缓存收到的变换，并可沿坐标树组合多级关系。传感器点的变换应与采集时间匹配，尤其在机器人运动时，使用较晚的位姿可能造成环境模型错位。

### 实验：发布与查询静态变换

在独立课堂域88的终端A发布两坐标系间的静态变换，平移分别为0.12 m、0 m、0.22 m：

```bash
ros2 run tf2_ros static_transform_publisher \
  --x 0.12 --y 0 --z 0.22 \
  --roll 0 --pitch 0 --yaw 0 \
  --frame-id demo_base --child-frame-id demo_laser
```

终端B查询变换：

```bash
ros2 run tf2_ros tf2_echo demo_base demo_laser
```

平移向量应接近 `[0.12, 0.0, 0.22]`，旋转应为单位旋转。这组数值描述了雷达相对车身的安装位置。雷达固定在车身上，两者之间的变换保持不变。小车行驶时，运动估计节点会持续更新车身相对里程计坐标系的变换。

运行下面的命令生成当前的TF树图，沿着雷达到车身的路径检查坐标系之间的连接是否缺失或重复。

```bash
ros2 run tf2_tools view_frames
```

### 在Python节点中查询TF

命令行工具便于检查数据，实际算法通常需要在节点中获取变换。保留上一实验的静态变换发布者，将下面的程序保存为 `~/ros2_ws/read_tf.py` 并运行 `python3 read_tf.py`。

```python
import rclpy
from rclpy.node import Node
from rclpy.time import Time
from tf2_ros import Buffer, TransformException, TransformListener


class TFReader(Node):
    def __init__(self):
        super().__init__('tf_reader')
        self.buffer = Buffer()
        self.listener = TransformListener(self.buffer, self)
        self.timer = self.create_timer(1.0, self.read_transform)

    def read_transform(self):
        try:
            transform = self.buffer.lookup_transform(
                'demo_base', 'demo_laser', Time())
            t = transform.transform.translation
            self.get_logger().info(f'{t.x:.2f}, {t.y:.2f}, {t.z:.2f}')
        except TransformException as exc:
            self.get_logger().warning(str(exc))


def main():
    rclpy.init()
    node = TFReader()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
```

`TransformListener` 订阅变换消息并更新Buffer，`lookup_transform(target_frame, source_frame, time)` 查询将源坐标变换到目标坐标的关系。`Time()` 在该接口中表示最新可获得的变换。处理带时间戳的传感器消息时，应将查询时间改成该消息的采集时间。本例捕获暂时缺少变换的异常，等待下一次定时查询。

### URDF：机器人的结构描述

URDF（Unified Robot Description Format）使用XML描述机器人。`link` 表示刚体，`joint` 关联两个刚体并定义运动方式及相对位姿。例如，将雷达固定在机器人底座上：

```xml
<robot name="example_robot">
  <link name="base_link"/>
  <link name="laser"/>
  <joint name="laser_mount" type="fixed">
    <parent link="base_link"/>
    <child link="laser"/>
    <origin xyz="0.12 0 0.22" rpy="0 0 0"/>
  </joint>
</robot>
```

完整机器人模型的 `link` 包含几何外观、碰撞几何与惯性参数。`robot_state_publisher` 读取URDF及关节状态并发布TF。RViz2的RobotModel据此绘制机器人姿态。固定关节描述安装关系，可转动关节则根据 `/joint_states` 更新实际位置。

## 可视化与数据记录

### RViz2与rqt

RViz2用于显示ROS 2发布的空间数据。启动后先设置Global Options中的Fixed Frame，再增加所需显示项。

```bash
rviz2
```

<!-- pdf-needspace:7 -->

**表2　常用RViz2显示项**

| 显示项 | 数据与用途 |
| ------------------------- | --------------------------------------------------------- |
| TF | 坐标变换；检查坐标系位置与方向 |
| RobotModel | URDF与TF；显示机器人外形与姿态 |
| LaserScan | `LaserScan`；查看二维激光扫描 |
| PointCloud2 | `PointCloud2`；查看三维点云 |
| Map | `OccupancyGrid`；查看占用栅格与代价地图 |
| MarkerArray | `MarkerArray`；显示目标标记及轨迹 |

激光扫描和点云属于传感器消息，`LaserScan` 与 `PointCloud2` 都由 `sensor_msgs` 提供。

地图和可视化标记来自不同的功能包。栅格地图使用 `nav_msgs/msg/OccupancyGrid`，标记集合使用 `visualization_msgs/msg/MarkerArray`。

可在前面的静态TF实验运行期间把Fixed Frame设置为 `demo_base`，添加TF显示并观察 `demo_laser` 是否位于预期位置。若显示状态出现变换错误，应核对消息的 `frame_id`、Fixed Frame以及TF树。

`rqt_graph` 可显示节点和话题连接，学习发布与订阅时用于辅助理解计算图。`rqt_plot` 可以随时间绘制数值类型的话题。在模拟传感器节点运行时，可用 `rqt_plot /classroom/range/data` 观察修改参数前后的数值变化。

### rosbag2数据记录与回放

使用rosbag2可以记录指定话题，在同一输入下重复分析算法。在模拟传感器节点运行期间录制约十秒：

```bash
cd ~/ros2_ws
ros2 bag record -o range_demo /classroom/range
```

按 `Ctrl+C` 结束录制。`range_demo` 是新生成的录制目录，包含元数据及消息存储文件。停止模拟传感器原进程，再检查与回放：

```bash
ros2 bag info range_demo
ros2 bag play range_demo
```

在另一终端订阅 `/classroom/range`，核对回放消息。重复录制时应使用新的输出目录。机器人数据回放宜使用独立域及无驱动环境，以便重现传感器和定位输入，同时避免历史控制消息进入真实底盘。

## 多机通信与现场调试

### 发现范围及环境变量

ROS 2节点的发现依赖中间件、网络可达性和环境配置。连接两台普通教学电脑时，可分别加载Humble，设置相同的 `ROS_DOMAIN_ID=88` 和 `ROS_LOCALHOST_ONLY=0`，然后在一台运行talker、另一台运行listener。再改变其中一台的域号，观察发现和通信关系变化。

`ROS_LOCALHOST_ONLY=1` 将通信限制在本机，`ROS_DOMAIN_ID` 将不同实验的发现域分开。真实网络还可能受多网卡、组播限制、防火墙或Docker网络影响，排查时要共同考虑这些因素。可以通过 `ros2 doctor --report` 查看当前发行版与通信环境，通过 `ros2 topic info --verbose` 核实端点和QoS。

### 从通信现象定位问题

如果模拟距离监测节点没有收到数据，可以按软件的分层关系逐项检查：

```bash
ros2 node list
ros2 topic list -t
ros2 topic info /classroom/range --verbose
ros2 topic echo /classroom/range --once
ros2 topic hz /classroom/range
ros2 param get /range_monitor threshold
```

- 节点不可见时，先确认进程已启动，域号与本机通信选项一致。
- 话题可见而没有数据时，检查发布者数量、话题类型及QoS兼容性。
- 消息接收正常而监测节点没有输出时，检查服务控制的 `enabled` 状态、参数及回调是否阻塞。
- 空间数据无法在RViz2中显示时，结合 `frame_id`、消息时间戳和 `tf2_echo` 检查坐标关系。

这些基本调试方法可迁移到传感器、导航与神经网络应用。将所学方法用于昇腾智能小车时，按[案例6实际导航与语义感知实验](../experiment/case6.md)进入系统，而无需另写一套设备专用接口。

## 课堂练习

1. 启动talker和listener，使用 `ros2 topic info --verbose` 画出发布订阅图，并解释改变域号后的现象。
2. 编译模拟传感器与监测节点，修改 `offset` 或 `threshold` 参数，记录输出变化。用Python服务客户端控制监测状态。
3. 编写并运行Fibonacci动作客户端，比较目标接受、持续反馈与最终结果。
4. 使用launch启动两个独立传感器实例，编译C++ 订阅者并接收Python节点发布的消息。
5. 发布静态TF，预测局部点变换后的坐标，使用Python查询与RViz2验证，并录制、回放模拟距离数据。

**注意事项。** 在Humble Docker环境中练习时，先加载容器里的ROS 2环境和当前工作空间，再检查发布订阅、服务、坐标变换或记录回放。换到实际机器人后，另行核对设备权限和通信配置。进一步学习可查阅 [ROS 2 Humble文档源码](https://github.com/ros2/ros2_documentation/tree/humble/source/Tutorials)。
