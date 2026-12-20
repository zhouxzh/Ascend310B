---
marp: true
theme: ascend310
paginate: true
size: 16:9
author: "周贤中"
header: "《昇腾310B实战》教材配套演示"
footer: "案例 6：智能小车"
---

<!-- _class: cover -->

# 案例 6：智能小车

<div class="byline">周贤中</div>

## ROS 2 自主导航、空间建图与 NPU 感知

<div class="source"><a href="../experiment/case6.html">案例教程</a> · <a href="https://github.com/zhouxzh/Ascend310B/tree/main/samples/case6">配套样例</a></div>

---

## ROS 2 连接传感器与导航控制

- R550 底盘：差速运动与里程计
- M10P 雷达：二维环境扫描
- Astra S：RGB-D 图像与三维点云
- SLAM Toolbox / RTAB-Map：地图与位姿估计
- Nav2：路径规划、控制和避障；explore_lite 提交探索目标

RViz2 在电脑端显示实时地图、机器人、局部代价地图及传感器观测。

---

## CPU 导航与 NPU 感知独立运行

![w:575](../experiment/img6/board-mapping-flow.png)

<!--
几何地图和 Nav2 在板端 CPU 执行。模型通过可选的 PyACL 工作进程运行在 NPU，语义结果通过 TF 对齐并单向转发到电脑。现场控制链保持独立。
-->

---

## 从 ROS 2 话题到控制闭环

- EKF：`/odom`、`/nav_imu` → `odom_combined`
- SLAM：`map → odom_combined`，更新占用地图。
- explore_lite：通过 `/navigate_to_pose` 提交探索目标。
- Nav2：规划、跟随路径与速度控制。

`/room/nav_vel` → `/room/smoothed` → `/room/safe_cmd_vel` → 底盘

RViz2 的 Fixed Frame 设为 `map`，在统一坐标系观察环境。

---

## 二维占用地图

![w:650](../experiment/img6/pure-lidar-map.png)

白色为空闲，黑色为占用，灰色为未知区域。机器人根据地图规划可行路径。

---

## 静止建图及 RViz2

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor lidar --localization wheel-imu --check-seconds 90

# 电脑端：替换示例账号和 IP
bash ros2/rviz/run_live.sh board-user@192.0.2.10
```

通过 ROS 2 话题查看扫描、地图、里程计和 TF。默认禁用运动，完成静止检查后才进行现场监督实验。

---

## 从二维雷达融合到三维建图

- 深度图结合相机内参反投影为点云。
- TF 将点云转换到地图坐标。
- OctoMap 使用体素记录三维占用。
- RTAB-Map 基于 RGB-D 观测建立位姿图。

比较 5 cm 与 2.5 cm 体素的地图细节、吞吐和资源负载。

---

## 自主探索与返航

![w:760](../experiment/img6/smart-car-navigation-flow.png)

案例程序与 explore_lite 管理探索和返航，Nav2 执行每次目标导航。运动实验需要现场监护。

---

## 按需启用 NPU 语义感知

| 模型 | 应用 |
| --- | --- |
| EMSANet / ESANet | RGB-D 实例与语义分割 |
| DR-SPAAM / DROW3 | 激光雷达人员检测 |
| DFNet | 深度补全 |
| PointNet / PointNet++ | 三维点云分割 |

CPU 准备模型输入、解码与坐标转换，NPU 执行 OM 推理。几何导航与运动控制仍由 CPU 完成。

---

## RViz2 静止语义实验

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --localization wheel-imu --depth-memory --depth-width 320 \
  --semantic-model emsanet --rgb-preview --check-seconds 90

bash ros2/rviz/run_live.sh --semantic --rgb-preview board-user@192.0.2.10
```

每轮选择一种模型，检查识别结果、更新频率与资源占用。导航集成显示当前帧语义及人员候选，独立固定雷达实验可显示短期人员轨迹。

---

## 实验总结

1. 观察 ROS 2 话题与 TF，分析地图、传感器和底盘的数据关系。
2. 对比两种体素分辨率和三种传感器配置的建图效果。
3. 记录监督探索、返航及导航状态。
4. 根据实测精度、延迟和资源选择语义模型。

<div class="source"><a href="../experiment/case6.html#src-experiment-case6-h34">教材实验与迁移练习</a></div>
