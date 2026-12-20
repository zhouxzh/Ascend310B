# R550 导航建图中的多模型感知对照实验

本教程利用现有 R550 的导航、SLAM、Nav2、OctoMap 及 ROSBoard/RViz2，将已经转换和测试的七种模型接入同一传感器与地图链路。学生通过切换模型，观察不同网络提供的语义信息、深度补全、人员检测和三维点云分割能力，并比较在真实车辆上的准确性及计算开销。

现有模型离线基准见[模型实测报告](15-r550-npu-multisensor-model-plan.md)，EMSANet 与 DR-SPAAM 的早期静态实车推理、语义地图叠加及资源测量见[语义感知部署记录](22-r550-semantic-mapping-and-dynamic-tracking.md)。本轮七种模型已在 Ascend310B4 / 8T 的真实传感器输入上执行 ACL 推理并发布结果，完成各自独立的移动探索、返航及三维建图（`observed-pass`）。真实场景标注精度仍需专项验证，教学实验重点为模型输入输出、能力和运行开销。

## 教学实验架构

```mermaid
flowchart TD
    R["M10P 雷达"] --> G["SLAM Toolbox / Nav2 / 碰撞监控"]
    C["Astra S RGB-D 相机"] --> O["OctoMap 三维占据地图"]
    R --> S["模型选择与 PyACL 推理"]
    C --> S
    S --> V["语义分割、补全深度、人员检测、点云分割"]
    G --> M["二维导航地图与机器人位姿"]
    O --> W
    M --> W["原有 ROSBoard / RViz2"]
    V --> A["采集时刻 TF 与语义体素累计"]
    A --> W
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
| [`native_room.py`](../ros2/src/ascend_r550_navigation/native_room.py) | 外层和内部 worker 接口增加一个可选 `--semantic-model` 参数；复用当前相机、雷达和 TF，由同一个会话管理感知进程的启动、日志和退出 |
| [`rosboard_semantic_adapter.py`](../ros2/src/ascend_r550_navigation/rosboard_semantic_adapter.py)、[`ros2/rviz/run_live.sh`](../ros2/rviz/run_live.sh) | 复用现有语义点云、对象/人员 MarkerArray、几何地图和相机显示；按所选模型呈现对应结果 |
| [`semantic_static_resources.py`](../ros2/src/ascend_r550_navigation/semantic_static_resources.py) | 复用 CPU、NPU、RAM 及进程采样，在会话记录增加模型 ID、传感器 stamp、前/后处理耗时与有效输出数量 |

模型名称统一为 `esanet`、`emsanet`、`dfnet`、`drow3`、`dr-spaam`、`pointnet`、`pointnet2`，默认无语义模型。[semantic_models.py](../vision/semantic_models.py) 固定七个已测 8T OM 的字节数和 SHA-256，加载前逐个核验。训练标签和输入输出合同沿用文档 15、22。开源代码和模型权重分开检查许可，既有实验资产的公开再分发权限待审核。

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

已实现的性能实验在同一真实室内场景和传感器会话中逐个运行模型，获得实际帧率和资源占用。需要严格的同输入精度对照时，可进一步采集 RGB、配准深度、CameraInfo、物理雷达、地图、TF 与里程计，按固定录包重放和人工标注来控制车辆路线、物体移动及光照差异。该录包精度实验仍待实施。

| 场景 | 对照模型或基线 | 展示和测量方式 |
| --- | --- | --- |
| 室内桌椅、门、墙和地板 | ESANet、EMSANet | 相同 RGB-D 帧，颜色语义叠加及三维点云，比较相同类别和 EMSANet 实例能力 |
| 透明容器或局部缺失深度 | 原始 Astra S 深度、DFNet | 原始/补全深度和点云并排，固定约 0.3–1.0 m 实测距离，以已知目标距离或独立测量对照预测误差 |
| 静止人员、横穿、短时遮挡 | DROW3、DR-SPAAM | 相同物理雷达扫描序列和标注，按置信度/中心距离匹配统计检测结果；DR-SPAAM 按真实顺序消费输入并在断流时重置状态 |
| 室内配准 RGB-D 生成的共同点云块 | PointNet、PointNet++ | 固定点块、采样索引及训练所需颜色和归一化特征，分类结果映射回真实点云，并排观察边界与家具细节 |

相机模型输出语义点云及实例框，雷达模型输出人员中心标记，DFNet 输出补全深度和独立的预测点云，PointNet 系列输出真实点云的分类颜色。动态点和预测深度的显示数据独立于原有几何避障消息。静态语义体素复用原来的累计投票并在每轮开始清零，移动三维模式通过采集时刻的 TF 累积体素，地图坐标发生较大修正时分段保存。

移动对照采用纯雷达导航与独立 RGB-D 三维建图，每轮选择一个待测模型，原有导航过程由 SLAM、Nav2 和真实传感器执行。本次统一设置模型请求 0.25 Hz，记录实际发布频率作为实测指标。静态运行的 EMSANet 约 0.493 Hz、DR-SPAAM 约 0.969 Hz 联合输出采用另一套实验参数。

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

## 已实现入口与运行方式

当前源码已提供七模型选择、单模型实时输出、静态对照采样与 CSV 汇总。PointNet 和 PointNet++ 使用同一种确定性采样方式，在一帧中选择点数最多的 1 m XY 局部块并采样 4096 点；输入采用 Z-up 坐标、局部块中心和当前可见场景归一化坐标。PointNet++ 的显式几何输入由 [semantic_point_geometry.py](../vision/semantic_point_geometry.py) 根据原算法使用 NumPy 生成。该单块实验用于实时教学，场景归一化与 S3DIS 整房间评价存在域差异，报告有效三维点数、实际分割覆盖点数和几何预处理开销。

板端使用已核验的实验模型资产，从案例目录运行停车比较。此命令启动相机和雷达但不启动底盘驱动，各模型依次加载、释放，共用同一传感器和静态 TF。参数 `60` 为每个模型测量秒数，末尾可以指定部分模型；输出各独立会话及 `comparison.csv`。每轮使用新的证据目录。

```bash
cd ~/Ascend310B/samples/case6
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
bash ros2/src/ascend_r550_navigation/semantic_static_compare.sh \
  docs/evidence/8T/driver/nav/semantic-compare-001 60
```

使用原生导航会话进行禁运动联调，模型切换使用相同参数、不同的 `--semantic-model`。视觉模型可使用 `--sensor fusion`、`depth` 或 `lidar --perception-rgbd`，雷达模型要求 `lidar` 或 `fusion`。`--semantic-hz` 可调整调度频率，默认视觉 0.5 Hz、雷达 1 Hz。语义桥仅发布感知话题，底盘与原始碰撞监控仍由原生导航会话负责。

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --depth-width 320 --semantic-model emsanet \
  --explore-radius 5 --max-explore-goals 5 --check-seconds 60
```

Windows/WSL 端复用统一 RViz2 入口。将 `<board>` 替换为实车当前 SSH 地址，复用已配置的密钥选项。

```bash
cd /mnt/d/Github/Ascend310/samples/case6
bash ros2/rviz/run_live.sh --semantic HwHiAiUser@<board>
```

RViz2 同时显示实时几何地图、语义点云、模型图像、物体或人员标记。通过现有只读 SSH 转发访问桥接器的本机端口 7866，可观察模型输出、帧数、错误和耗时。DFNet 的预测点云与实测点分别着色，补全图和预测掩膜独立发布 `/perception/depth_completed`、`/perception/depth_completion_mask`。移动模式默认显示当帧模型投影，使用 `--perception-3d` 开启累计三维建图。切换模型时重新开启 RViz2 可清除上一轮保留的显示对象。

单独汇总多个已完成的静态或导航日志目录，输出 CSV 至标准输出。不同板型、采样时长和导航/静态实验须独立比较。

```bash
python scripts/compare_semantic_runs.py \
  docs/evidence/8T/driver/nav/semantic-compare-001/{esanet,emsanet}
```

工作量集中于五个模型适配及一次通用导航入口接线，现有两个模型、NPU 运行时、原始导航、语义显示和资源采样均直接沿用。先做静止/同数据对照，再做移动展示，本轮教学交付无需新增导航算法。

## 8T 实车静态性能对照（2026-12-20）

在 R550 Ascend310B4 / 8T / 8 GB、CANN 8.0.0、驱动 25.2.0、`ascend` Python 3.9.25、NumPy 1.26.4、OpenCV 4.11.0、SciPy 1.13.1 上完成实测。板卡 Health 为 Alarm，实际 PyACL 模型加载和推理正常。新增五个 OM 从授权 Hugging Face 实验仓库固定 revision `15eeab6874066ba90526e4426efafeb687e21d2c` 下载，七份模型大小和 SHA-256 均与目录合同一致。源码通过显式 `offline-bundle` 部署并核验，属于开发调试证据。

首轮每种模型完成首次有效输出后采样 20 s，共用 Astra S 320×240 配准 RGB-D 和 M10P，实车未启动底盘驱动。DFNet 首轮场景不含 0.3–1.0 m 有效深度，十个请求均被输入合同拒绝。现场在相机前补充物体后执行第二轮 DFNet、优化版 PointNet++ 测试。以下为各自实际采样窗口的结果。

| 模型 | 有效帧 / 错误 | 更新 Hz | 前处理均值 ms | ACL 含拷贝均值 ms | 后处理均值 ms | 采集至发布 P95 ms | 总体 CPU 均值 | NPU 抽样均值 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ESANet | 10/0 | 0.496 | 60.077 | 261.562 | 334.934 | 1009.311 | 38.30% | 7.62% |
| EMSANet | 10/0 | 0.493 | 67.256 | 310.781 | 739.098 | 1497.032 | 42.57% | 9.62% |
| DFNet（近距离场景） | 10/0 | 0.495 | 12.563 | 117.990 | 38.066 | 410.705 | 32.14% | 1.00% |
| DROW3 | 20/0 | 0.975 | 75.931 | 362.167 | 48.407 | 659.712 | 34.58% | 15.69% |
| DR-SPAAM | 20/0 | 0.976 | 75.609 | 458.286 | 44.404 | 743.276 | 33.65% | 23.54% |
| PointNet | 10/0 | 0.498 | 159.513 | 43.492 | 11.762 | 523.758 | 34.63% | 0% |
| PointNet++（优化后） | 10/0 | 0.498 | 1098.375 | 168.901 | 11.729 | 1802.700 | 50.53% | 0% |

第一轮 PointNet++ 的 CPU 前处理均值为 2103.302 ms、更新频率为 0.412 Hz，总体 CPU 均值为 57.58%。将球邻域的整行排序改为局部选取后排序，并以三次最小值归约代替插值邻居整行排序，本地固定输入的全部 16 路几何张量逐元素一致，最大绝对差为零。第二轮实车前处理下降至 1098.375 ms，两个采样窗口的实时输入有差异，改善幅度属于本轮运行观察。首、次轮 PointNet/PointNet++ 各次输出 4096 个实际采样点，整帧实际有效深度点约 3.8 万。DFNet 补测每帧生成 9–18 个通过范围门限的缺失深度预测像素，具体预测值仍须与独立量测对照。

所有有效模型的性能日志均包含真实 ACL 输出和采集时间戳。NPU 利用率为离散抽样，因此 PointNet、PointNet++ 的 0% 样本均值不能说明未使用 NPU。本文记录 20 s 实时窗口和可视化输出有效性，真实场景 mIoU、实例精度、行人检测精度及深度误差还需固定数据标注；各模型配置的限制频率也影响实测更新率。

原始板端证据位于 `docs/evidence/8T/driver/nav/semantic-teaching-compare-20261220-01/` 和 `semantic-teaching-compare-20261220-02/`。两个 CSV 的 SHA-256 分别为 `c6f8b2a5b18a4b90ab2a0443983eb4654199a5d77083c1e8462fe73b955493e4`、`2308002e2e74587b5b253d9d556afe0632d42c3b62bee0656bd329392809a783`，各模型目录保存 `inference.jsonl`、`inference_measured.jsonl`、`resources_*.jsonl` 及 worker/bridge 日志。源文件哈希及环境记录保存在会话 `offline-code.sha256` 和 `semantic-offline-bundle-20261220-224120/`。

## 移动三维几何与语义建图对照

实车采用纯激光雷达导航（M10P、轮式里程计与 IMU、SLAM Toolbox、Nav2），RGB-D 用于语义推理、OctoMap 三维占据建图与低频图像预览。每轮使用 Astra S 320×240、5 cm OctoMap 与语义体素，OctoMap 和模型请求频率均为 0.25 Hz，探索范围半径 2.5 m，目标数为 2，结束后自动返航。每轮从共同原点附近独立构图，探索算法自主选择目标，实际行程与观察区域可能有差异。

开启 `--perception-3d` 后，深度点云独立进入 OctoMap 服务器。语义桥在采集时刻保存 TF，将分割结果投影至 `map` 坐标系并在体素中累计类别投票。桥接器限制地图容量为 50,000 个体素，检测到超过 0.20 m 或 0.15 rad 的地图坐标修正时分段保存。雷达人员检测模型输出当帧候选，DFNet 补全预测单独显示，原始深度构成各模型共用的三维几何输入。

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor lidar --perception-rgbd --perception-3d --rgb-preview \
  --localization wheel-imu --depth-width 320 \
  --octomap-resolution 0.05 --octomap-hz 0.25 \
  --semantic-model esanet --semantic-hz 0.25 \
  --explore-radius 2.5 --max-explore-goals 2 --supervised
```

板端对照批次为 `docs/evidence/8T/driver/nav/semantic-3d-compare-20261220/`。每轮开始和返航后独立采集 12 帧静止激光扫描，和共同起始扫描匹配，平移门限 0.12 m、航向门限 8°、匹配比例门限 70%。门限之外暂停批次，现场复位后再继续。`run-index.tsv` 记录各模型会话路径和退出码，`offline-code.sha256` 记录本轮调试源码校验值。各会话保留 `final.pgm`、`final.yaml`、`final.bt`、`pose_trace.csv`、`inference.jsonl`、`resource_trace.csv` 和模型资源采样，分割模型另保存 `semantic_map.ply`、`semantic_map.json`。`scripts/compare_semantic_runs.py --navigation` 汇总同一会话的推理、资源和建图指标。

### 移动实测数据（8T）

以下统计来自完整原生会话，包括探索和返航。ACL 均值为有效发布帧的主机拷贝及模型执行时间，地图年龄为从采集到发布的 P95，CPU 为运动任务阶段的实车可用 CPU 平均使用率。OctoMap 节点数含八叉树内部节点和叶节点。返航偏移通过同一轮起止两份独立激光扫描估计。

| 模型 | 发布帧/未发布请求 | ACL 均值 ms | 更新 Hz | 地图年龄 P95 s | 运动 CPU % | NPU 抽样均值 % | 最低可用 RAM MiB | OctoMap 节点 | 累计模型体素 | 路程 m | 返航偏移 cm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ESANet | 26/0 | 896.2 | 0.192 | 7.97 | 99.02 | 2.82 | 4965 | 26288 | 11203 | 4.642 | 10.0 |
| EMSANet | 15/0 | 794.2 | 0.152 | 9.51 | 98.98 | 2.52 | 4886 | 22539 | 9787 | 2.178 | 8.7 |
| DFNet | 7/32 | 155.5 | 0.149 | 3.21 | 97.18 | 0.00 | 5276 | 20777 | 3274 | 2.941 | 12.8 |
| DROW3 | 21/0 | 376.6 | 0.242 | 4.62 | 98.73 | 9.00 | 5264 | 18893 | — | 2.780 | 10.7 |
| DR-SPAAM | 32/0 | 705.7 | 0.249 | 3.92 | 98.29 | 2.16 | 5156 | 21615 | — | 3.272 | 8.0 |
| PointNet | 20/0 | 52.3 | 0.226 | 3.92 | 98.83 | 0.00 | 5283 | 23274 | 5989 | 2.824 | 7.2 |
| PointNet++ | 11/0 | 257.9 | 0.121 | 11.89 | 99.33 | 0.00 | 5207 | 20846 | 381（另存前段 3822） | 3.867 | 13.4 |

ESANet、EMSANet、DFNet 均完成两个探索目标并返航，退出码均为 0。三轮会话依次为 `20261220-232426-native`、`20261220-232807-native`、`20261220-233204-native`。DFNet 的 32 次未发布请求均因相机画面缺少 0.3–1.0 m 的有效深度，7 帧有效输出中累计得到 1 个预测深度像素，最终地图中 3273 个实测体素和 1 个预测体素。三轮累计地图分段次数均为零。EMSANet 与 DFNet 返航后共同原点偏移分别为 19.1 cm、12.7 cm，批次自动暂停，现场复位后继续。每轮独立导航图的已知面积分别为 31.958、27.664、30.912 m²。

DROW3 会话 `20261220-233834-native` 同样完成两个目标及返航，退出码 0，二维地图已知面积 30.589 m²。21 帧各输出 6～13 个候选人员位置，平均 9.71 个，RViz2 使用黄色圆柱及分数显示候选。人员候选需要人工标注才能计算误检和漏检。该轮返航后共同原点航向差 10.9°，批次暂停等待现场复位。

DR-SPAAM 会话 `20261220-234206-native` 完成两个目标及返航，退出码 0，二维地图已知面积 31.706 m²。32 帧各输出 3～13 个候选，平均 8.84 个，返航后共同原点偏移 8.6 cm、航向差 -3.2°，通过门限后继续下一轮。

复核该会话 `inference.jsonl` 的 32 个有效发布帧，按采集时间戳计算得到 31 个相邻间隔，最小 2.8368 s、中位数 4.0024 s、最大 5.7511 s。`vision/semantic_static_worker.py` 仅在相邻输入间隔满足 `0 < dt < 2.5` 时保留 DR-SPAAM 记忆，因此根据本轮时间戳和代码逻辑可推得 32 次推理均执行记忆初始化或重置。该结论是已有日志上的复核与源码推断，未进行新的实车运动。日志 SHA-256 为 `6f9ad7121c7d5c63b2361f35c1dea1d7c1c0f9a1465808f01c2c73e695568f1a`，对应工作进程源码 SHA-256 为 `c7f78a93fef4c53f27df03657104026bd2fe3e97cc48cbeaa7826cf173cc7512`。本轮低频对照仅验证人员候选发布，连续记忆实验应使用更紧密的扫描间隔并独立验证动态感知质量。

PointNet 会话 `20261220-234545-native` 完成两个目标和返航，退出码 0，二维地图已知面积 28.232 m²，累计 5989 个类别体素，分段次数为零。20 帧各分割 4096 个点，运动阶段平均 CPU 为 98.83%。返航后共同原点偏移 15.6 cm、航向差 -11.1°，批次暂停等待复位。

PointNet++ 会话 `20261220-234954-native` 完成两个目标和返航，退出码 0，二维地图已知面积 31.835 m²。11 帧均成功发布，CPU 几何前处理均值 6673.5 ms，地图坐标修正触发一次分段。修正前保存 `semantic_segment_0.ply`（3822 个体素），修正后保存 `semantic_map.ply`（381 个体素）。两份点云采用各自的地图坐标阶段，不直接合并计数。最后一次返航后共同原点偏移 13.2 cm，已停车并完成批次，不再启动运动任务。

七轮均为原生任务退出码 0、完成两个探索目标并返航，原始几何 `final.bt` 均有效且分辨率为 0.05 m。活跃导航阶段 CPU 均值 97.18%～99.33%，最低可用 RAM 4886～5283 MiB。NPU 内存峰值分别为 5040、5110、4741、4749、4858、4734、4810 MiB。PointNet 的 ACL 含拷贝均值最快，PointNet++ 的 CPU 几何计算、EMSANet 的后处理均会显著降低整条感知链路的更新频率。DROW3、DR-SPAAM 的人员候选数量需要标注评价，DFNet 的 0.3–1.0 m 输入条件限制较强。相机观测范围、实际路线、SLAM 修正和模型采样密度均影响累计体素数量，实测地图不能据此直接计算分类准确率。

完整板端汇总 `comparison.csv` SHA-256 为 `b86cbdc744584545810892e134e3aefc3d590a5a4dd2c68ece8f8e8a56a7b377`，`run-index.tsv` SHA-256 为 `daffae98e739c16a3c5587f0445939b99cb4eab7c14385de9e069084337965d3`，`offline-code.sha256` SHA-256 为 `3e316752e6cacc453493e45d00fbbce5f1c4e5c46a99cc7eef0262945be4140e`。该批次为开发调试部署的实车证据。最终检查无遗留底盘、导航、OctoMap 或语义推理进程，驱动尾部连续发送零速度。

实验结束后使用更新的统计脚本从既有 `final.bt` 文件头读取八叉树节点数与分辨率，生成 `comparison-with-octomap.csv`（SHA-256 `0319d2127474eaa8d298b494bf381c4d791164ae45ff85db12b2c038346f9d57`）。该次仅分析已保存的会话，分析脚本校验值记录于 `analysis-code.sha256`。

### RViz2 实车地图与轨迹

![R550 8T 移动三维地图及模型感知对照](../../../src/experiment/img6/r550-semantic-3d-comparison.png)

图中为实际 RViz2 三维地图视窗，蓝色为 OctoMap 占据体素，彩色点为类别或深度结果。文字、框与圆柱为模型输出的类别、实例和人员候选标记。每幅画面采自对应模型返航阶段或刚结束时，截取 713×696 地图渲染区域。相机 RGB 预览区域未纳入图中。

![R550 8T 各轮最终二维导航地图与轨迹](../../../src/experiment/img6/r550-semantic-mobile-maps.png)

二维图以 `final.pgm`、`final.yaml`、`pose_trace.csv` 渲染，使用相同米制坐标范围。橙线是 SLAM 位姿轨迹，绿点和红叉分别为起点及结束位置。各轮导出的三维原始数据与资源日志均保留在板端会话目录。

地图窗口截取时间均为 2026-12-20 板端本地时段（UTC+8）。RViz2 桌面窗口为 1180×800，地图渲染区域为 713×696。`map_relay.py` SHA-256 为 `ec818a0b79ef0a99f8304403b168332663deef3fb1065b4f38cc92ea2fda4806`，`live.rviz` SHA-256 为 `0cfd287dcf798e1e8594961a1475464424efbbfde84faaa10595a01dd84a48fc`。原始地图视窗 PNG 的校验记录如下。

| 模型 | 截取时间 | 字节数 | SHA-256 |
| --- | --- | ---: | --- |
| ESANet | 23:27:01 | 194629 | `5a81ceea791fccd4ed1147dd1ef3a93250e76a23abc94db48a1e39c7d182a611` |
| EMSANet | 23:30:18 | 228451 | `43b1ef43af1c917c9aea7892212901978c5bcdb8f6362749925263dacc87006a` |
| DFNet | 23:33:39 | 134895 | `427e6feb9cf973454228ad719645a8431b7ef9ccc090ef05442b2d16d944a557` |
| DROW3 | 23:40:32 | 238917 | `3ddc4bf2e171dfe9d637e2ef329c4782e4fe1c50e9efd60a6b8b8ca658bd443f` |
| DR-SPAAM | 23:44:39 | 199944 | `85b15076f8c34791a649d711f9d51e46dfa6dad89c3eca82e61799eca007fa7b` |
| PointNet | 23:48:03 | 145296 | `c168d1ee352676d8090b8e317a29c15bb1d05074e9d7ac568d0abdb9a025dd7e` |
| PointNet++ | 23:51:56 | 125508 | `b9e17d98dbce0221bcecab6839dcdfbd3ef72f0b6b2d747e999d7bbea9cb6e57` |

教材中的组合图 `r550-semantic-3d-comparison.png` 为 3179051 字节，SHA-256 `1ae1be9289e9afd476b99ba2b4fbd65d8053688b5b68d45d357a6a93d8dd936b`。二维图 `r550-semantic-mobile-maps.png` 为 131519 字节，SHA-256 `8b033a97d078b22030e7454089a4c8a0bcc7788f85f42b99a2d4a9be6963006c`。PointNet++ 截图位于地图坐标修正前的返航阶段，最终输出分两段保存。图中仅含渲染的地图、机器人模型与模型预测标记。

## 融合导航禁运动联调

在同一 8T 实车进一步运行原生 `--sensor fusion --semantic-model dfnet --check-seconds 20` 会话。首轮 `20261220-225157-native-check` 因绝对 Unix socket 路径过长退出，短相对路径修复后，两次视觉会话均正常结束（`observed-pass`）。第二次联调验证 SLAM 真正运行时的延迟 TF 匹配和 NPU 资源采样，随后使用 `--sensor lidar --semantic-model dr-spaam --check-seconds 15` 验证雷达感知分支。

| 会话及模型 | 有效帧 | 更新 Hz | 采集至发布 P95 | 退出及地图 |
| --- | ---: | ---: | ---: | --- |
| `20261220-225323-native-check` | 8 | 0.190 | 846.789 ms | 退出码 0，8010 个已知格，408/408 新鲜深度帧非空 |
| `20261220-225622-native-check` | 20 | 0.471 | 2939.877 ms | 退出码 0，8088 个已知格，394/394 新鲜深度帧非空 |
| `20261220-230003-native-check`（DR-SPAAM） | 23 | 0.895 | 2681.714 ms | 退出码 0，8015 个已知格，771 次底盘发送均为零速度 |

第二次联调六个 Nav2 生命周期节点正常激活和清理，驱动日志 1278 次发送均为零速度，退出后无遗留底盘、相机、雷达、SLAM 或语义工作进程。模型前处理、ACL 和后处理平均分别为 87.136、135.707、199.229 ms，整体 CPU 平均 66.86%，最低可用内存 5292.05 MiB，NPU 内存峰值 4714 MiB。TF 历史匹配提高有效更新率，同时允许较旧帧投影，故端到端年龄 P95 增加。HTTP 快照在该会话中观察到有效模型帧、预测像素、实时 JPEG 且无当前错误，真实 ROS2 图已确认 `/map`、`/perception/semantic_points`、`/perception/depth_completed`、`/perception/depth_completion_mask`、`/perception/model_preview/compressed` 与原有 `/room/safe_cmd_vel`。预测点类别在模型输出日志中可独立计数。

雷达分支 DR-SPAAM 共 23 帧有效输出且无推理错误，前处理、ACL 和后处理平均分别为 184.669、604.309、107.061 ms，整体 CPU 平均 45.23%，NPU 抽样均值 11.40%。模型发布当帧人员候选位置与检测分数，实际人员数量仍需人工标注。该会话 Nav2 正常收尾，退出后无遗留任务进程。原始推理 JSONL SHA-256 为 `87f63b1db5884db5aae119a7e82fd414209bb1729f24f7aec262a4a24b88c315`。

上述原生联调为禁运动测试，未评价移动探索与返航完成率，也未对模型的预测值生成实车真实标注精度结论。原始报告目录 `docs/evidence/8T/driver/nav/20261220-225622-native-check/`，推理 JSONL SHA-256 `6197b31d1e7f9e25995dfb72fae2cf0cfabb87480017409a17eb26d3d115038f`。
