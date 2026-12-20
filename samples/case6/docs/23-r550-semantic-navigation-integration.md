# R550 导航建图中的多模型感知对照实验

本教程利用现有 R550 的导航、SLAM、Nav2、OctoMap 及 ROSBoard/RViz2，将已经转换和测试的七种模型接入同一传感器与地图链路。学生通过切换模型，观察不同网络提供的语义信息、深度补全、人员检测和三维点云分割能力，并比较在真实车辆上的准确性及计算开销。

现有模型离线基准见[模型实测报告](15-r550-npu-multisensor-model-plan.md)，EMSANet 与 DR-SPAAM 的静态实车推理、语义地图叠加及资源测量见[语义感知部署记录](22-r550-semantic-mapping-and-dynamic-tracking.md)。本方案以已有代码为基础，新增功能属于 `untested`。实验目标是完成七种模型的实车感知对照，验收重点为模型输入输出、效果和运行性能。

## 教学实验架构

```mermaid
flowchart TD
    R["M10P 雷达"] --> G["原有 SLAM / OctoMap / Nav2"]
    C["Astra S RGB-D 相机"] --> G
    R --> S["模型选择与 PyACL 推理"]
    C --> S
    S --> V["语义分割、补全深度、人员检测、点云分割"]
    G --> M["实时几何地图与机器人位姿"]
    M --> W["原有 ROSBoard / RViz2"]
    V --> W
    S --> E["效果、延迟、帧率和资源记录"]
```

所有感知输出先通过已有显示接口叠加到实时几何地图，并按采集时刻 TF 转为地图坐标。每次只加载一种待测模型、使用独立会话记录，保留原生导航和碰撞保护链。七种网络提供的任务不同，采用四组同任务实验比较。展示两种模型联合运行属于选做环节，持久化全景建图、物体目标导航、社会代价插件及场景图留作拓展方向。

## 模型与对照内容

| 实验组 | 模型 | 现有 8T 离线平均推理时间 | 在小车中观察的能力 | 实车比较指标 |
| --- | --- | ---: | --- | --- |
| RGB-D 语义分割 | ESANet SUNRGB-D | 182.959 ms/张 | 墙、地板、家具等语义类别和彩色点云 | 语义 mIoU、有效区域覆盖率、输出更新频率 |
| RGB-D 语义分割 | EMSANet SUNRGB-D | 224.410 ms/张 | 语义点云、同类物体实例框、支持类别的朝向及场景输出 | 同上，另记录物体数、实例分割质量、朝向及场景分类输出 |
| 深度补全 | DFNet | 114.750 ms/张 | 透明物体及缺失深度区域的预测补全 | 与原始深度对照，缺失区域 MAE/RMSE、有效像素变化和误补全 |
| 激光雷达人员检测 | DROW3 | 363.284 ms/帧 | 单帧人员中心及置信度 | Precision、Recall、位置误差、误报、漏检 |
| 激光雷达人员检测 | DR-SPAAM | 426.279 ms/帧 | 连续扫描的人员检测及检测稳定性 | 同上，另记录连续漏检、遮挡后再检测表现 |
| 三维点云语义分割 | PointNet | 42.465 ms/4096 点块 | 室内真实点云的点级语义分割 | 点级 mIoU、准确率、全帧处理时间 |
| 三维点云语义分割 | PointNet++ | 80.615 ms/4096 点块 | 利用局部几何区分室内点类别 | 同上，另记录邻域构造等 CPU 开销 |

表中耗时沿用文档 15、22 的独立模型实测，同一感知源的模型才直接对照任务指标，异任务模型并列展示能力及资源成本。PointNet 系列的每块推理时间和整帧处理时间分别统计。EMSANet 的实例、朝向和场景展示应以实际 OM 输出合同及标签验证为准。

## 最小代码改造

| 现有文件 | 复用和调整内容 |
| --- | --- |
| [`vision/esanet_npu_bench.py`](../vision/esanet_npu_bench.py) | 复用 `AclModel`、输入复制、模型执行、输出读取和资源释放 |
| [`vision/semantic_static_worker.py`](../vision/semantic_static_worker.py) | 增加模型选择，提取现有 `prepare_rgbd`、`decode_rgbd`、`Radar` 及共享执行锁。补充 ESANet、DFNet、DROW3、PointNet、PointNet++ 五种适配器；EMSANet、DR-SPAAM 已有静态入口 |
| [`vision/semantic_postprocess.py`](../vision/semantic_postprocess.py)、[`vision/semantic_lidar_geometry.py`](../vision/semantic_lidar_geometry.py) | 继续复用现有语义、实例、雷达窗口重采样、NMS 后处理和已验证的模型输入合同 |
| [`semantic_static_bridge.py`](../ros2/src/ascend_r550_navigation/semantic_static_bridge.py) | 共用 RGB-D 和雷达订阅、帧匹配、真实深度反投影、采集时刻 TF、每模型仅一个在途请求和性能计时。人员显示使用当帧检测位置和置信度；移动状态的检测历史按各自采集时刻转换到连续坐标系 |
| [`semantic_static_start.sh`](../ros2/src/ascend_r550_navigation/semantic_static_start.sh) | 保留停车静态实验，增加模型参数和资产哈希核验，按选择启动对应传感器和推理进程 |
| [`native_room.py`](../ros2/src/ascend_r550_navigation/native_room.py) | 在外层和内部 worker 接口增加一个可选 `--semantic-model` 参数（拟实现）；复用当前相机、雷达和 TF，由同一个会话管理感知进程的启动、日志和退出 |
| [`rosboard_semantic_adapter.py`](../ros2/src/ascend_r550_navigation/rosboard_semantic_adapter.py)、[`ros2/rviz/run_live.sh`](../ros2/rviz/run_live.sh) | 复用现有语义点云、对象/人员 MarkerArray、几何地图和相机显示；按所选模型呈现对应结果 |
| [`semantic_static_resources.py`](../ros2/src/ascend_r550_navigation/semantic_static_resources.py) | 复用 CPU、NPU、RAM 及进程采样，在会话记录增加模型 ID、传感器 stamp、前/后处理耗时与有效输出数量 |

正式支持的模型名称拟统一为 `esanet`、`emsanet`、`dfnet`、`drow3`、`dr-spaam`、`pointnet`、`pointnet2`，默认无语义模型。按照文档 15、22 固定模型资产 revision、字节数、SHA-256、训练标签和输入输出合同，下载并验证需要的 OM。开源代码和模型权重分开检查许可，既有实验资产的公开再分发权限待审核。

ROS2 节点仍由系统 Python 运行。PyACL worker 使用 `ascend` Python 3.9.25 和板端 CANN 环境，通过现有本地 Unix socket 通信。真实相机/雷达继续由原生导航会话独占管理。相机语义实验启用彩深同步和深度配准，320×240 采集后按模型合同重采样。雷达实验使用 M10P 真实 `/scan`，纯深度模式生成的虚拟 `/scan` 不能作为雷达模型对照输入。

## 成熟算法复用范围

此前已检查八个上游仓库源码。教学阶段选择局部算法和现有模型适配，不需要安装额外的大型 SLAM 框架。

| 上游项目及源码版本 | 教学复用方式 |
| --- | --- |
| [PanopticNDT](https://github.com/TUI-NICR/panoptic-mapping/tree/85b0cf96567a056f60b077dd31232787c88f0c2e)（Apache-2.0） | 借鉴置信度和语义体素融合思路，现有 5 cm 体素每帧类别投票已足够展示；MIRA 建图核心未随公开仓库提供 |
| [Semantic SLAM](https://github.com/floatlazer/semantic_slam/tree/657814a1ba484de6b7f6f9d07c564566c8121f13)（GPL-3.0） | 参考其语义点云叠加 OctoMap 的流程，复用 Case 6 现有点云投影 |
| [DR-SPAAM ROS2](https://github.com/TeamSOBITS/2d_lidar_person_detection/tree/e71667b26aecc0574427efa05fda7dd19f164ad3)（GPL-3.0） | 参考 LaserScan、PoseArray、Marker 发布接口，使用已有 NumPy 几何处理与 ACL 推理 |
| [Semantic-Nav](https://github.com/TingdeLiu/Semantic-Nav/tree/59f493de8718176cfcfe0b9ac03d9da49dca93db)（Apache-2.0）、[Social Costmap](https://github.com/robotics-upo/nav2_social_costmap_plugin/tree/398a7e5e9937189a5a4b19000bc30a025421e103)（MIT）、[people_msgs](https://github.com/wg-perception/people/tree/0ae47f6e0208cedd84d19d066743fdc1d05fcafa/people_msgs)（BSD） | 作为物体导航和行人避障的选做阅读。其中 SocialLayer 需要补全消息超时和旧代价刷新后才能接入控制 |
| [Panoptic Mapping](https://github.com/ethz-asl/panoptic_mapping/tree/3926396d92f6e3255748ced61f5519c9b102570f)（BSD-3-Clause）、[Hydra](https://github.com/MIT-SPARK/Hydra/tree/2e58a35baea629eee8838409771876acff015daf)（BSD-2-Clause） | 作为实例持久化、TSDF 和场景图拓展阅读 |

实际迁移代码须保留上游版权、许可和固定版本。现有测试所用模型前后处理优先采用各自上游合同，尤其是 DFNet 的实际深度单位、PointNet 系列的 S3DIS 归一化/分块及 4096 个点映射、PointNet++ 的 17 路模型输入、DROW3 与 DR-SPAAM 的扫描角度及各自状态输入。SUNRGB-D 与 S3DIS 的类别表分别显示，跨模型同类需要显式映射。

## 统一对照实验操作

实验使用同一真实室内场景和同一组传感器输入。先由物理车辆在静止、环视或原有自主探索时采集一次 RGB、配准深度、CameraInfo、物理雷达、地图、TF 与里程计，保存时间戳和实际传感器参数。用固定记录回放分别测量七种模型，尽量消除车辆路线、物体移动、照明和输入难度差异。再使用同一停车位/路线做实时运行采样，获得实际帧率和资源占用。每组记录原始输入、模型输出、标注及有效时间窗口。

| 场景 | 对照模型或基线 | 展示和测量方式 |
| --- | --- | --- |
| 室内桌椅、门、墙和地板 | ESANet、EMSANet | 相同 RGB-D 帧，颜色语义叠加及三维点云，比较相同类别和 EMSANet 实例能力 |
| 透明容器或局部缺失深度 | 原始 Astra S 深度、DFNet | 原始/补全深度和点云并排，固定约 0.3–1.0 m 实测距离，以已知目标距离或独立测量对照预测误差 |
| 静止人员、横穿、短时遮挡 | DROW3、DR-SPAAM | 相同物理雷达扫描序列和标注，按置信度/中心距离匹配统计检测结果；DR-SPAAM 按真实顺序消费输入并在断流时重置状态 |
| 室内配准 RGB-D 生成的共同点云块 | PointNet、PointNet++ | 固定点块、采样索引及训练所需颜色和归一化特征，分类结果映射回真实点云，并排观察边界与家具细节 |

相机模型输出语义点云及实例框，雷达模型输出人员中心标记，DFNet 输出补全深度和独立的预测点云，PointNet 系列输出同一真实点云的分类颜色。动态点和预测深度的显示数据不进入原有几何避障消息，彩色地图只作为课堂感知展示。静态语义体素可复用原来的累计投票并在每轮实验开始清零，移动中用低频局部语义点云演示，遇到回环则清空旧累计体素或直接显示当前帧，减少教学代码复杂度。

移动展示时，运行原有的融合导航任务并选择一个待测模型即可，原有导航过程仍由 SLAM、Nav2 和真实传感器执行。初步建议视觉语义 0.5 Hz、人员检测 1 Hz，DFNet 与点云模型优先停车或低频采样。记录实际更新频率而非仅用配置频率作为成绩。现有静态运行已证实 EMSANet 约 0.493 Hz、DR-SPAAM 约 0.969 Hz 的联合输出，移动状态下须重新测量。

## 实验记录表与实施顺序

每种模型独立记录以下字段，已有离线精度和推理时间直接引用对应报告，新增真实场景数据另列。

| 指标 | 测量口径 |
| --- | --- |
| 模型感知效果 | 同任务固定样本的定量标注指标与至少一组失败示例，不同任务分别记录 |
| 推理开销 | 预处理、ACL 推理、后处理、感知到 ROS 消息的总延迟，均值和 P95 |
| 实时性 | 实际有效输出 Hz、输入丢帧、过期结果、处理点数或有效目标数 |
| 硬件资源 | 三核总体 CPU、进程 CPU/RSS、RAM、NPU 利用率及内存，记录同路线上无语义导航基线 |
| 综合展示 | 实时地图、模型可视化结果、机器人轨迹、感知效果和运行状态，保持显示配置一致 |

建议每个模型使用固定回放样本做三次性能测量，实时展示可采用 60 秒静态窗口及一次同配置短路线。准确率使用人工标注、实际量距或独立参考数据，未标注场景只报告视觉观察。所有 8T/20T 数据分别存储，原始实验报告留在板端对应 `docs/evidence/<tier>/driver/nav/<session>/`。

| 实施批次 | 工作内容 | 完成标志 |
| --- | --- | --- |
| 首批 | 参数化已有 EMSANet、DR-SPAAM，增加 ESANet 与 DROW3，复用显示功能 | 两组模型能够切换并生成同格式的对照记录 |
| 第二批 | 增加 DFNet、PointNet、PointNet++ 的已有测试代码适配 | 七种模型均能输出对应感知结果，资源计时完整 |
| 第三批 | 增加 `native_room.py` 语义模型选择入口，进行真实传感器静止及移动展示、保存对照表 | 现有导航任务可带单模型运行，完成教程展示及总结 |

工作量集中于五个模型适配及一次通用导航入口接线，现有两个模型、NPU 运行时、原始导航、语义显示和资源采样均直接沿用。先做静止/同数据对照，再做移动展示，本轮教学交付无需新增导航算法。
