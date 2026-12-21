# R550 导航建图中的多模型感知对照实验

本教程利用现有 R550 的导航、SLAM、Nav2、OctoMap 及 ROSBoard/RViz2，将已经转换和测试的八种模型接入同一传感器与地图链路。学生通过切换模型，观察不同网络提供的语义信息、深度补全、人员检测和三维点云分割能力，并比较在真实车辆上的感知效果及计算开销。

现有模型离线基准见[模型实测报告](15-r550-npu-multisensor-model-plan.md)，EMSANet 与 DR-SPAAM 的早期静态实车推理、语义地图叠加及资源测量见[语义感知部署记录](22-r550-semantic-mapping-and-dynamic-tracking.md)。本轮七种模型已在 Ascend310B4 / 8T 的真实传感器输入上执行 ACL 推理并发布结果，完成各自独立的移动探索、返航及三维建图（`observed-pass`）。真实场景标注精度仍需专项验证，教学实验重点为模型输入输出、能力和运行开销。

后续新增 FDCT（`fdct`）作为第二种 RGB-D 深度补全模型，复用深度补全与辅助点云显示接口。其独立板端离线转换、数值、数据集精度和性能证据见[模型实测报告](15-r550-npu-multisensor-model-plan.md#fdct-实测与发布)。原七模型的实车记录对应历史采集轮次，后文新增八模型可乐瓶同场景静态对照和 FDCT 移动导航实测。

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

所有感知输出先通过已有显示接口叠加到实时几何地图，并按采集时刻 TF 转为地图坐标。每次只加载一种待测模型、使用独立会话记录，保留原生导航和碰撞保护链。八种网络提供的任务不同，采用四组同任务实验比较。展示两种模型联合运行属于选做环节，持久化全景建图、物体目标导航、社会代价插件及场景图留作拓展方向。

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

模型名称统一为 `esanet`、`emsanet`、`dfnet`、`fdct`、`drow3`、`dr-spaam`、`pointnet`、`pointnet2`，默认无语义模型。[semantic_models.py](../vision/semantic_models.py) 固定八个已通过离线推理验证的 8T OM 的字节数和 SHA-256，加载前逐个核验。训练标签和输入输出合同沿用文档 15、22。开源代码与模型权重分别按对应上游许可使用。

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

在 R550 Ascend310B4 / 8T / 8 GB、CANN 8.0.0、驱动 25.2.0、`ascend` Python 3.9.25、NumPy 1.26.4、OpenCV 4.11.0、SciPy 1.13.1 上完成实测。板卡 Health 为 Alarm，实际 PyACL 模型加载和推理正常。该历史实验新增五个 OM 来自当时的授权实验仓库 revision `15eeab6874066ba90526e4426efafeb687e21d2c`，七份模型大小和 SHA-256 均与目录合同一致。源码通过显式 `offline-bundle` 部署并核验，属于开发调试证据。现行复现实验通过 `python scripts/download_models.py --tier 8T` 从[教材公开模型仓库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/main/case6) 获取运行模型，并执行 `python scripts/download_models.py --tier 8T --check` 离线校验。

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

早期教材使用的 5 cm OctoMap 组合图 `r550-semantic-3d-comparison.png` 为 3179051 字节，SHA-256 `1ae1be9289e9afd476b99ba2b4fbd65d8053688b5b68d45d357a6a93d8dd936b`；该历史图片保留在本记录，现行教程改用后续 PointNet 的 2 cm Open3D 网格图。二维图 `r550-semantic-mobile-maps.png` 为 131519 字节，SHA-256 `8b033a97d078b22030e7454089a4c8a0bcc7788f85f42b99a2d4a9be6963006c`。旧组合图中的 PointNet++ 截图位于地图坐标修正前的返航阶段，最终输出分两段保存。图中仅含渲染的地图、机器人模型与模型预测标记。

## 实测彩色表面与 TSDF 三角网格

RViz2 原有人员显示使用固定高度 1.6 m 的圆柱，表示二维雷达预测位置。新实现参考 [DROW3/DR-SPAAM 官方 ROS 显示代码](https://github.com/RWTHVision/2D_lidar_person_detection/blob/master/dr_spaam_ros/src/dr_spaam_ros/dr_spaam_ros.py)，采用扫描平面上的候选圆圈和置信度；EMSANet 的家具实例边界采用三维线框。这样便于与由深度相机真实测量得到的表面几何共同观察。圆圈为目标位置标记，真实人体表面需要 RGB-D 观测。

上游 [ESANet](https://github.com/TUI-NICR/ESANet) 与 [EMSANet](https://github.com/TUI-NICR/EMSANet) 分别提供像素语义和全景分割，作者的后续 [SemanticNDT](https://github.com/TUI-NICR/semantic-mapping) 与 [PanopticNDT](https://github.com/TUI-NICR/panoptic-mapping) 将分割、深度和定位结果融合到占据正态分布地图，并进行三维语义或实例评价。PanopticNDT 的原始建图阶段基于 MIRA 中间件。上游 [PointNet/PointNet++](https://github.com/yanx27/Pointnet_Pointnet2_pytorch/blob/master/test_semseg.py) 对场景滑动分块、逐点投票后导出带颜色的 OBJ 顶点；现有小车单帧仅取一个 4096 点局部块，因此覆盖范围更小。[DFNet 的抓取示例](https://github.com/Galaxies99/TransCG/blob/main/assets/docs/grasping.md) 把补全深度反投影为点云供抓取检测使用。这些上游方法可以为彩色网格附加类别或实例信息，连续物理表面的几何仍由实测 RGB-D 多视角融合获得。

选用 [Open3D](https://github.com/isl-org/Open3D) 的 `ScalableTSDFVolume` 融合配准 RGB-D 帧，利用截断有符号距离场（TSDF）和 Marching Cubes 提取有 RGB 顶点颜色的三角网格。[官方实现示例](https://www.open3d.org/docs/release/tutorial/pipelines/rgbd_integration.html)可用于学习算法。RTAB-Map 提供图优化定位及多视角重建，[Voxblox](https://github.com/ethz-asl/voxblox)提供增量 TSDF/ESDF 建图，[nvblox](https://github.com/nvidia-isaac/nvblox)提供基于 CUDA 的加速。当前 8T 的既有 SLAM/TF 仍用于采集位姿，Open3D CPU 网格处理在电脑 Docker 中执行。

桥接程序以相机配准的 RGB、深度、内参及采集时刻的 `map` 坐标变换组成关键帧，通过只读 SSH 转发至桌面。静止彩色点云使用 1 cm 体素选取实测点，移动彩色点云使用 2 cm 体素，累计上限 60000 点；TSDF 三角网格分辨率为 1.5 cm，截断距离 4.5 cm，显示面数限制约 25000，完整网格保存至电脑的 `outputs/mesh/`。若 SLAM 地图坐标发生较大修正则按段重新融合。未观测或缺失深度区域保持空缺，需要后续多视点观测补充。相机水平安装，继续使用已有外参。

2026-12-21 的 8T 静止验证使用 EMSANet 单模型，RGB-D 模型与实测表面请求频率均为 0.25 Hz，Astra S 320×240 配准输入。板端会话 `docs/evidence/8T/driver/nav/mesh-static-20261221-01/`。桌面 Open3D CPU 0.19.0 连续融合 14 份有效关键帧时，输出 44801 个顶点、72799 个三角面，RViz2 显示简化后的 25000 个三角面，当次桌面处理耗时 1.67 s。已确认生成真实彩色表面、实例线框、完整 PLY 文件和实时图像；未运行底盘驱动。移动多视点 TSDF 的覆盖、漂移及资源性能仍待实车验证。此前双模型静态会话后板端失联，重连观测启动时间重新归零，缺少上次故障内核日志，无法确定重启原因。本次验证采用低频单模型，并保留原始记录。

### 模型与表面融合方法

在桌面端采用 SemanticNDT 的跨帧类别统计思路，每个 3.5 cm 语义体素每帧投票一次，再以最近邻关系将类别分配到 1.5 cm TSDF 网格顶点。EMSANet 额外输出逐像素实例编号，参考 PanopticNDT 的类别无关实例关联，使用当前可见三维体素交并比和 SciPy 匈牙利匹配为局部实例分配持续编号，同一实例的网格顶点采用一致的类别与实例颜色。当前是基于 TSDF 的轻量教学实现，实例匹配使用三维可见体素交并比，原论文使用 NDT 地图投影计算交并比。

PointNet 与 PointNet++ 复用现有 4096 点分块前处理和网络输出，连续请求轮换当前可见的 1 m XY 区块，跨帧投票扩展表面语义覆盖。DFNet 在有效深度观测之外建立独立的黄色预测区域，预测点不足以提取三角面时保留点状显示。DROW3 与 DR-SPAAM 的二维人员候选用平面圆圈显示，并仅对其水平位置附近的已有三维表面着色。无相机重叠观测时只保留候选标记。未获得语义标签的网格顶点以灰色显示。

板端负责传感器、深度配准、模型推理及采集时刻的 TF。电脑端通过只读 ROS2 SSH 转发接收实测 RGB-D 关键帧和模型观测，使用 Open3D 与 SciPy 完成 TSDF、语义投票、实例关联及 RViz2 渲染。模型或地图分段发生变化时重新初始化融合状态，完整表面 PLY、语义 PLY 和逐顶点类别/实例 NPZ 分别保存在模型目录中。

### 七种模型静态融合与资源实测（8T）

2026-12-21 在充电停车状态进行静态对照，Astra S 配准分辨率 320×240，水平安装。视觉推理和网格关键帧目标频率均为 0.25 Hz，雷达推理目标频率为 1 Hz，各模型在首次有效推理后测量 30 s。板端证据为 `docs/evidence/8T/driver/nav/mesh7a/`（ESANet、EMSANet）与 `mesh7b/`（其余五种）。DFNet 测试前现场将物体放入 0.5～0.8 m 范围，因此后五种模型的可见几何与前两种有所变化。全程未启动底盘驱动或导航任务。以下为冻结后的电脑端网格状态与板端 `comparison.csv` 实测结果（`observed-pass`）。

| 模型 | 实测网格三角面 | 显示顶点有类别标签数 | 实例、补深、候选 | 有效推理帧 | ACL 均值 ms | 板端 CPU 均值 % | NPU 抽样均值 % | 最低可用 RAM MiB | NPU 内存峰值 MiB |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ESANet | 65419 | 16524 | 类别分割 | 7 | 254.213 | 37.035 | 0 | 5187 | 3555 |
| EMSANet | 64807 | 16613 | 2 个关联实例 | 8 | 314.863 | 40.201 | 7.684 | 5137 | 3596 |
| DFNet | 42069 | — | 24 个预测点，预测面 0 | 7 | 118.623 | 35.125 | 0 | 5492 | 3270 |
| DROW3 | 42267 | — | 6 个候选，重叠表面顶点 0 | 30 | 362.884 | 38.697 | 23.368 | 5467 | 3295 |
| DR-SPAAM | 42251 | — | 6 个候选，重叠表面顶点 0 | 30 | 470.502 | 40.221 | 22.421 | 5376 | 3386 |
| PointNet | 42828 | 14788 | 逐点类别分割 | 7 | 43.347 | 35.184 | 0 | 5494 | 3268 |
| PointNet++ | 41780 | 10943 | 逐点类别分割 | 7 | 176.969 | 43.901 | 0 | 5414 | 3359 |

所有模型的有效测量窗口均无推理错误与未发布请求。NPU 使用率是低频 `npu-smi` 瞬时抽样均值，可能错过短时推理峰值。PointNet++ 前处理均值 1093.112 ms，EMSANet 后处理均值 728.310 ms，分别反映 CPU 点云分组、插值以及实例解码的开销。桌面 Docker 的 CPU 抽样均值约 130%～156%（100% 表示一个逻辑核），抽样内存峰值 522.4 MiB，包含 Open3D、RViz2 与 ROS2 转发，采样覆盖模型切换期，属于桌面整容器资源观察。完整网格提取、写盘与 ROS 发布最后一帧耗时约 1.7～2.5 s。静态 CPU 负载仍需在相同移动路线下重新测量，三角面数量不直接代表语义准确率或几何误差。

附加会话 `mesh7followup/` 验证文件保存与实例文字显示。DFNet 输出 22 个预测点的 PLY，DROW3 输出候选表面 PLY，EMSANet 输出 39634 个三角面及一个可见关联实例，RViz2 显示 `desk #1`（模型预测类别，未经真实标注核对）。追加会话后段 SSH 出现连接中断（`observed-fail`），桌面保留已收到的网格，无法通过 SSH 核对追加批次的最终退出记录与故障日志，原因尚待板卡恢复后诊断。正式七种静态测量的两份对照 CSV 已在此前读取。移动测试需在板卡恢复并确认状态后开展。

### 分任务 RViz2 显示与桌面负载优化

桌面端根据 `--profile` 选择转发话题与显示项。`lidar` 为二维地图、雷达、机器人及规划路径；`rgbd` 为 RGB-D 点云、占据网格和实时图像；七种模型的网格配置共享实测 TSDF 几何，ESANet、PointNet、PointNet++ 显示类别表面，EMSANet 额外提供实例编号和纯类别表面切换，DFNet 将预测深度单独着色，DROW3、DR-SPAAM 叠加人员候选。`auto` 用于连续切换模型的教学对照。模型预览图下方叠加当前帧主要类别的颜色及名称，顶部显示模型、数据更新状态和三角面数。导航及辅助对照项收进可折叠分组。

网格显示上限从 25000 调整为 16000 个三角面，完整 PLY 仍保存 1.5 cm TSDF 的重建结果。原始彩色网格与纯类别网格仅在对应显示订阅时发布，停止新关键帧后仍可从已缓存的网格切换视图。RViz 渲染帧率设为 12 FPS，加快交互并减少电脑 CPU 占用。电脑端可选 `CASE6_GPU_RENDER=1` 尝试 WSLg D3D12 渲染；本次 Intel Arc GLX 独立探测通过，但实际 RViz2 界面提前退出，正式配置继续使用软件渲染。

使用已保存的 EMSANet 实测网格进行独立离线 GPU 回放，GLX 报告 `D3D12 (Intel(R) Arc(TM) Graphics)`、OpenGL 4.2，RViz2 已订阅三角网格，但测试窗口截图出现彩色噪声与黑色图像区域，且日志出现 `D3D12: Removing Device.`。约 20 秒后主动结束这一测试窗口，原有软件渲染窗口继续运行。当前 WSLg/D3D12 与 RViz2 组合的可视化验收为 `observed-fail`（截图异常），GPU 前端仍为实验选项。该验证仅重放电脑端既有网格，不涉及板卡推理或小车运动。

### Intel Arc 的独立加速验证（2026-12-21）

开发电脑的显卡为 Intel Arc 集成显卡，Windows 驱动 31.0.101.5382，WSLg 1.0.65。原 RViz2 容器使用 Mesa 23.2.1；WSL 主系统 Mesa 25.2.8 可通过 GLX 建立 OpenGL 4.6 上下文。使用原 Humble 镜像的独立派生镜像安装签名 PPA 的 Mesa 25.0.7，GLX 同样确认 Intel Arc 和 OpenGL 4.6，但 RViz2 回放实测 16000 面网格时约 15～20 s 后退出码为 `-11`，故 GPU 渲染仍为 `observed-fail`。WSLg 项目中已有[相似兼容问题](https://github.com/microsoft/wslg/issues/744)。

Open3D 0.20 提供 [SYCL Tensor VoxelBlockGrid](https://www.open3d.org/docs/latest/sycl.html) 支持 Intel GPU。在电脑 Windows 的独立 Python 3.12 环境安装官方 `open3d-xpu==0.20.0`。默认 Level Zero 适配器及其 V1 路径在初始化时发生访问异常；指定 `UR_ADAPTERS_FORCE_LOAD` 为该环境的 `ur_adapter_opencl.dll`，并使用 `ONEAPI_DEVICE_SELECTOR=opencl:gpu` 后，成功识别 `SYCL:0` 为 Intel Arc，并得到 GPU 张量平方输出 `[1, 4, 9]`。

板端停车会话 `gpu-keyframe-capture` 完成 11 次有效 EMSANet 推理，无错误，ACL 均值 306.544 ms，CPU 均值 36.544%。只读转发采集同一场景 8 帧实际 320×240 RGB-D 关键帧，包含相机内参与采集时刻位姿。电脑端在同一 Open3D 0.20 环境采用相同 1.5 cm 体素、4.5 cm 截断距离、512 初始体素块及权重阈值 1.0，分别用 CPU:0 与 SYCL:0 完成融合及网格提取（`observed-pass`）。

| 设备 | 8 帧融合耗时（含首次运行） | 稳态融合典型耗时 | 最终网格提取（首次） | 顶点 | 三角面 |
| --- | ---: | ---: | ---: | ---: | ---: |
| CPU:0 | 0.101 s | 约 4.2 ms | 0.021 s | 39663 | 65768 |
| SYCL:0（Intel Arc / OpenCL） | 13.324 s | 约 3.2 ms | 4.333 s | 39739 | 65935 |

GPU 首次融合涉及 JIT 编译及随后的体素块扩展，首次网格提取也包含编译成本；该轮仅进行一次 GPU 重建，未测预热后提取速度或连续导航吞吐。CPU 与 GPU 顶点双向最近邻距离 P95 约 0.00048 mm，GPU 对 CPU 均值 0.090 mm，验证本次几何输出接近。两路实验 PLY 写入均有颜色范围截断提示，后续采用 Tensor 后端前还需核验顶点颜色单位与完整实时融合链路。实验未修改 Windows 显卡驱动或原有 Docker 镜像，使用完成后停止测试进程。当前正式建图入口保持已验证的软件渲染与 CPU 后端。

2026-12-21 EMSANet 专用配置静态验证（`frontend-emsanet-profile`）获得 10 帧有效推理且无错误，ACL 均值 305.487 ms，板端整机 CPU 均值 37.901%，NPU 抽样均值 11.538%，最低可用 RAM 5129.957 MiB，NPU 内存峰值 3705 MiB。桌面输出 68656 个完整三角面、16000 个显示面、4 个关联实例，末帧网格处理耗时 1.355 s。此前全量发布界面测得 3.194 s 及 Docker 瞬时 CPU 247.54%；新配置的活跃抽样为 82.26%～143.28%，内存约 425～478 MiB，最终停车查看时抽样 CPU 为 82.54%。Docker CPU 的 100% 对应一个逻辑核。独立订阅检查确认暂停时原始网格和类别网格均可收到 48000 个三角顶点。上述为静态感知与 UI 实测，导航仍未启动。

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

## ESANet 与 EMSANet 移动三维网格对照（2026-12-21）

采用 Ascend 310B4 / 8T、独立充电宝供电、水平 Astra S、物理激光雷达导航及碰撞保护。板端 RGB-D 感知与 5 cm OctoMap 并行，电脑端运行 Open3D CPU TSDF（体素 1.5 cm、截断距离 4.5 cm）和各模型专用软件渲染 RViz2 配置，最多显示 16000 个三角面。两轮均采用 `--sensor lidar --perception-rgbd --perception-3d --rgb-preview --localization wheel-imu --depth-width 320 --octomap-resolution 0.05 --octomap-hz 0.25 --semantic-hz 0.25 --explore-radius 2.5 --max-explore-goals 2 --supervised`。独立雷达配准以首次停车位置为共同参考，第二轮起点距参考 10.3 cm、航向差 3.4°，符合 12 cm、8° 比较门限。探索目标由环境地图决定，实际轨迹和持续时间存在差异。

| 实测指标 | ESANet | EMSANet |
| --- | ---: | ---: |
| 探索目标完成数 | 2 | 2 |
| 实际轨迹长度 | 4.789 m | 5.072 m |
| 位姿记录时长 | 199.1 s | 143.9 s |
| 有效推理帧 / 错误 | 37 / 0 | 17 / 0 |
| ACL 推理均值 / P95 | 850.8 / 1339.2 ms | 970.4 / 1328.1 ms |
| 前处理 / 后处理均值 | 314.3 / 2139.9 ms | 359.0 / 4881.2 ms |
| 有效发布频率 | 0.199 Hz | 0.130 Hz |
| 采集至发布年龄 P95 | 8.01 s | 11.68 s |
| 移动阶段整机 CPU 均值 / 峰值 | 96.98% / 99.86% | 97.47% / 99.45% |
| 移动阶段最低可用 RAM | 4989 MiB | 4919 MiB |
| npu-smi 内存峰值 | 3696 MiB | 3893 MiB |
| 电脑 RViz2 容器 CPU 均值 / 峰值 | 140.64% / 244.23% | 124.75% / 228.00% |
| 电脑 RViz2 容器 RAM 均值 / 峰值 | 610 / 847 MiB | 522 / 616 MiB |
| 激光二维地图已知面积 | 32.576 m² | 33.830 m² |
| OctoMap 节点数 | 26760 | 29847 |
| 板端语义体素数（5 cm） | 16927 | 8390 |
| 电脑 TSDF 几何关键帧 | 15 | 7 |
| 电脑语义观测帧 | 32 | 16 |
| 完整网格顶点 / 三角面 | 135543 / 213551 | 85253 / 130850 |
| RViz2 显示面 | 16000 | 15999 |
| 累计关联实例 ID | — | 21 |
| 独立雷达单轮返航偏移 | 10.35 cm | 9.35 cm |
| 独立雷达共同原点偏移 | 10.29 cm | 18.89 cm |

电脑端 CPU 统计取位姿记录时间窗口，分别有 55 和 40 次 Docker 抽样，100% 代表一个逻辑核；内存为容器总量，包含 RViz2、转发与网格融合。板端 NPU 利用率低频抽样均值均为 0%，采样没有命中短时计算，不能据此评价计算核心饱和度；ACL 计时和成功输出独立证明实际推理已执行。

两轮均完成探索与返航，驱动日志末尾为零速度且无底盘、雷达、相机、SLAM 或语义推理任务遗留。板卡始终保持同一启动 ID `1536edd1-32d3-45cf-ac27-3054bc6ec464`，本轮未观察到 SSH 中断或重启。ESANet 保存二维地图、OctoMap 和电脑端网格后，SLAM Toolbox 在关闭阶段抛出 `karto::Exception`（进程 -6、原生会话退出 1），收尾为 `observed-fail`；EMSANet 原生会话退出 0，但距共同原点 18.89 cm，比较脚本已按门限停止后续测试。实车移动与建图产物为 `observed-pass`，尚未完成长期稳定性和全流程无错误复验。

本轮 ESANet 累计网格较丰富，实际 RViz2 可见墙面、家具等局部连续表面。EMSANet 同时输出类别与实例关联，RViz2 可见 `chair`、`desk` 等类别及实例编号，但 21 个 ID 可能包含分裂或重复关联，不能视为 21 件经验证的物体。两者均有缺面、碎片和未覆盖区域。水平相机、实际观察角度、约 97% 的板端 CPU 负载，以及 15/7 个几何关键帧的差别共同影响覆盖；EMSANet 的实例后处理更耗时、实际发布率更低。本次没有等轨迹等帧数或真实三维参考模型，因此网格面数不能直接解释为网络几何精度差异，也没有证明闭合实体重建。建议先降低板端重复三维处理开销并提高 RGB-D 关键帧有效率，再在固定观测点、相同帧数条件下比较两模型。当前教学对实时类别地图可优先使用 ESANet，需要区分同类物体及追踪实例时可使用 EMSANet。

原始板端记录位于 `docs/evidence/8T/driver/nav/tsdf-mobile-20261221/`（共同原点、返航配准及运行索引），两模型会话分别为同级 `20261221-101501-native/` 和 `20261221-102019-native/`。电脑端完整 PLY、语义标签 NPZ、RViz2 实测地图截图及容器资源记录保存在 `outputs/mesh/tsdf-mobile-20261221-esanet/` 与 `outputs/mesh/tsdf-mobile-20261221-emsanet/`。本轮使用作者本地源码校验后的离线调试部署，属于工程实测记录。

## 640×480 高频几何融合的停车实测（2026-12-21）

此前移动实测仅融合 15/7 个几何关键帧。新增 `--mesh-only` 桥接路径，板端直接传输配准 RGB、毫米深度、相机内参和采集时刻位姿，关闭重复的板端彩色点云与语义体素累计。模型推理和几何采集分别限频至 0.25 Hz 与 3 Hz。电脑端继续复用 Open3D `ScalableTSDFVolume` 提取物理表面，几何融合与 RViz2 网格提取分开调度，后者每 6 s 更新一次并保留完整 PLY。RGB 纹理以质量 90 的 JPEG 压缩，16 位深度使用 zlib 无损压缩，未改变原始几何测量或 NPU 模型输入。保留历史原始、无损压缩关键帧协议的解码兼容性。

Astra S 驱动日志确认 RGB 和深度均为 640×480@30 Hz，深度单位为 1 mm。按照 [Orbbec 官方规格](https://www.orbbec.com/products/structured-light-camera/astra-series/)，Astra S 标称测距范围为 0.4–2 m，最终对照将 TSDF 有效深度限制在此区间，采用完整像素步长 1。初始停车位置有效深度占比仅约 5%–6%，远离相机的表面形成明显空缺。现场将一个物体摆放在相机前方约 0.8–1.5 m 后，不移动小车，此范围有效深度增至约 15.5%；另外约 22% 像素报告 2–4 m 的读数，本轮未纳入标称范围内的几何精度观察。

| 640×480 实测路径 | 模型 | 板端发布帧 | 电脑融合帧 | 实际融合 Hz | 板端 CPU 平均 / 峰值 |
| --- | --- | ---: | ---: | ---: | ---: |
| 原始 RGB-D，初始场景 | ESANet | 144 | 22 | 0.373 | 66.37% / 73.11% |
| 无损 RGB-D，摆放物体后 | ESANet | 149 | 44 | 0.738 | 69.97% / 75.09% |
| JPEG RGB + 无损深度，关闭独立 RGB 预览 | ESANet | 159 | 159 | 2.516 | 58.97% / 68.33% |
| 同一优化路径 | EMSANet | 164 | 164 | 2.578 | 62.75% / 73.24% |
| 同一优化路径，1 cm TSDF | EMSANet | 130 | 130 | 2.619 | 62.06% / 73.03% |

对相同摆放场景，ESANet 的平均 RGB-D 数据包由约 617 kB 降至 119 kB，实际融合频率提高约 3.4 倍，整机 CPU 均值减少 11.0 个百分点。最终两轮各统计 60 s 的模型推理与系统资源，另测 45 s 的 1 cm 网格。几何帧的计数和融合频率覆盖各完整传输会话（含模型预热），资源和推理统计使用脚本固定测量窗口。相机仍以 30 Hz 工作，板端实际几何打包约 2.51–2.63 Hz。CPU 统计是整机比例；相机、桥接、模型进程的单核比例另见原始 JSONL。

| 指标 | ESANet（1.5 cm） | EMSANet（1.5 cm） | EMSANet（1 cm） |
| --- | ---: | ---: | ---: |
| 有效 NPU 推理 / 错误 | 15 / 0 | 15 / 0 | 11 / 0 |
| 平均 ACL 推理耗时 | 315.5 ms | 375.2 ms | 373.0 ms |
| 有效语义发布 Hz | 0.249 | 0.248 | 0.245 |
| 最低可用 RAM | 5040 MiB | 4976 MiB | 4995 MiB |
| npu-smi 内存峰值 | 3840 MiB | 3894 MiB | 3914 MiB |
| 平均 TSDF 单帧积分耗时（电脑 CPU） | 7.12 ms | 7.60 ms | 7.50 ms |
| 完整顶点 / 三角面 | 1070 / 1583 | 1081 / 1586 | 2792 / 4364 |
| 重建网格面积 | 0.1480 m² | 0.1470 m² | 0.1713 m² |
| 最大连通表面面积 | 0.0771 m² | 0.0772 m² | 0.0823 m² |
| 主平面拟合内点 RMS（1 cm RANSAC 门限） | 1.94 mm | 1.94 mm | 2.18 mm |

1 cm TSDF 在该固定观测位置保留约 2.75 倍的三角面数，几何融合频率与 1.5 cm 方案接近，适合作为下一轮细节重建的候选参数。主平面 RMS 衡量网格自身平面一致性，不提供绝对尺寸准确度；当前没有真实三维参考测量，且停车单视角仅覆盖可见表面，遮挡的背面和侧面尚无证据。精确闭合性、相机外参误差及全局位姿漂移仍需后续多视角实车测试。模型输出的类别和实例编号仍是预测结果。

所有静态会话均未启动底盘驱动或 Nav2；同一 310B4 启动 ID 持续至结束，未出现 SSH 中断或重启。1 cm 试验相机组件退出时超过等待时限，脚本对所属进程组执行强制清理并确认退出，板端未遗留相机、雷达或推理进程。该轮源代码为校验后的本地离线调试部署。编解码、深度精确保留与实例关联的电脑端单元测试 5 项通过；新增 HTTP 快照的实例坐标转换通过板端合成输入检查。

复现实测的板端静态入口如下（电脑先启动网格显示，使用新的证据目录）。

```bash
CASE6_STATIC_DEPTH_WIDTH=640 CASE6_STATIC_MESH_ONLY=1 \
CASE6_STATIC_SURFACE_HZ=3 CASE6_STATIC_RGBD_HZ=.25 \
bash ros2/src/ascend_r550_navigation/semantic_static_compare.sh \
  docs/evidence/8T/driver/nav/hd-static-new 60 esanet emsanet
```

电脑 WSL 从案例目录运行，按现场地址和 SSH 密钥替换连接参数。

```bash
CASE6_MESH_RESOLUTION=.01 CASE6_MESH_DEPTH_STRIDE=1 \
CASE6_MESH_UPDATE_SECONDS=6 CASE6_MESH_MIN_DEPTH_MM=400 \
CASE6_MESH_MAX_DEPTH_MM=2000 \
bash ros2/rviz/run_live.sh --semantic-static --mesh --profile auto user@board
```

移动测试在原 `semantic_mobile_compare.sh` 入口设置 `CASE6_MOBILE_DESKTOP_MESH_HZ=3`，启用 640×480 独立桌面重建、纯激光导航和模型计算。该分支关闭独立板端 RGB-D OctoMap。实际移动验证见下文。

板端原始会话位于 `docs/evidence/8T/driver/nav/hd-static-esanet`、`hd-near-esanet`、`hd-final` 和 `hd-1cm`。电脑端原始网格、逐帧 `fusion_metrics.jsonl`、语义标签及 RViz2 图像位于 `outputs/mesh/hd-static-20261221-esanet`、`hd-static-20261221-esanet-near`、`hd-static-20261221-compressed` 与 `hd-static-20261221-1cm`。

## 客厅前后条带限界与移动重建排障（2026-12-21）

现场确认以小车后方直墙为基准，向前 3 m 内允许探索，左右方向遵循实际客厅墙面和物理障碍；右后方走廊位于后墙基准线之外。`reference_lidar.py wall` 使用原点独立雷达扫描拟合后墙直线，计算车心距后墙的距离、前向余量及墙法线相对车头的角度。`mapping.bounded_strip` 将超出前后限界的导航栅格标为占用，保留实际测量地图。全局规划器与前沿探索共同使用 `/room/exploration_map`，移动过程中检查车心投影，防止越过确认的前后限界。预选观测点仅从已有激光自由空间且具有足够局部净空的栅格中选择，采用 Nav2 动作进行观察和移动，结束后尝试回到原点。

早期移动诊断实测如下（Ascend 310B4 / 8T，水平 Astra S、640×480、1 cm TSDF）。

| 场景 | 原生会话 | 轨迹 / 目标 | 电脑完整三角面 | 返航 | 主要限制 |
| --- | --- | --- | ---: | --- | --- |
| 原 2.5 m 圆形范围 | `20261221-104649-native` | 3.654 m / 2 | 4329 | 通过，独立雷达偏移约 10.0 cm | 起始转向超时；仅融合 10 帧 |
| 用户确认的前后条带 | `20261221-110152-native` | 15.090 m / 5 | 19099 | 失败后安全停车 | RGB 中断，返航起始位置致命占用 |

条带初试的实测法线投影范围为 −0.129 至 1.866 m，均在允许的 −0.419 至 2.581 m 内，左右各行进约 1.5 m。初始分段转向约 7.05 rad，两处测量自由区观测点均到达，随后完成多个前沿目标。由于 RGB 更新中断，10 个几何帧集中在约 10 s，无法代表整个约 737 s 的位姿记录。可用三核平均 CPU 达 99.96%，整机采样均值约 75.30%。自动返航时前方自行车造成 `Starting point in lethal space`；日志显示标准 `BackUp` 多次超时且驱动输出零速度。导航被终止，最终地图位姿距原点约 1.51 m，独立雷达匹配比例仅约 50%，无法提供可信的全局返航偏移。板卡未重启，任务进程全部退出。

诊断后接入仓库已有的方向相关碰撞监控实现，并在纯激光条带任务优先调用低速直线 `BackUp`。仅对正在远离的初始前方重叠点放宽该投影判断，后侧、新接近及转弯碰撞点仍完整检查。已在原板卡通过 `polygons_test`，激活及后退脱困的实车表现另行验证。补充 RGB 独立低频预览，在模型画面过期时自动使用最新 RGB；桌面仍保留同一个预览窗口。几何输出停止时新会话将结束无效探索并尝试返航。

禁运动全导航验证 `20261221-111834-native-check` 记录彩色图像精确停于第 10 帧，而深度收到 936 帧，定位变换继续更新，实际仅融合 4 帧。彩色 CameraInfo 仍在更新，问题集中在高分辨率 RGB 数据传输。新增专用于相机和语义桥接的 `cyclonedds_rgbd.xml` 回环配置（32 kB DDSI 分片、60 kB 消息上限及 8 MiB 接收缓冲），彩色订阅改为可靠且深度为 1 的有限队列。板端保留 RGB 640×480@15 Hz、深度 640×480@30 Hz，固定相机外参与采集时刻底盘位姿组合，另通过 `mesh_health.jsonl` 记录两个传感流、位姿和几何帧进度。后续 `20261221-112148-native-check` 实测彩色接收 372 帧、深度 272 帧、电脑融合 72 帧（1.67 Hz），有效 NPU 输出 6 帧且无推理错误，底盘驱动最终 1477 个有效反馈，检查期间保持禁运动状态。该证据为持续感知及零位移联调。

在修复后的条带会话 `20261221-112417-native` 中，ESANet 完成 9 个导航目标，轨迹 17.676 m，持续接收 RGB-D 并重建超过 75 万个三角面（完整分段 PLY 保留于电脑 `outputs/mesh/hd-strip2-20261221-esanet/`）。前沿探索在相邻目标间重复往返，演示时间过长；现场要求缩短演示，自动返航阶段由操作者停止并手动复位，未将该轮标记为成功返航。另有一次实际超速保护触发并恢复，停机末尾速度为零。

新增 `--quick-demo` 使用一次转向采集与两个测量自由空间中的观测点，单个目标限时，观测路线完成后直接自动返航，不继续搜索全部前沿。第一轮短路线 `20261221-113646-native` 在约 168 s 内完成，轨迹 3.436 m，一个观测点超时、另一个到达，电脑端融合 223 帧、1.653 Hz、完整网格 315684 个三角面，原生会话退出 0，独立雷达返航位移 9.66 cm、航向差 10.43°。返航动作完成，但航向超出原点对照门限；运行结束后无任务进程遗留。根据现场反馈，下一轮快速演示采用用户确认的前后条带与半径 2 m 的交集，选取约 1.2–1.6 m 距离的分散观测点，仍按两点、限时及返航方式运行，待两模型实车复验。

2 m 快速对照的共同参考保存于 `docs/evidence/8T/driver/nav/hd-quick2m-1221/`。ESANet 会话 `20261221-120337-native` 完成两个导航目标并自动返航，原生退出码 0。实际轨迹长度 3.845 m，位姿记录时长 165.307 s，车心最大径向距离 1.193 m，前向投影范围 −0.038～1.125 m，均处于半径 2 m 和已确认的前后限界内。实际选择的观测点取决于激光测得的自由空间，可以覆盖周边可见区域，不能由此证明完整覆盖半径 2 m 内的每个位置。板端输出 242 个几何帧（1.632 Hz，RGB-D 平均时间差 42.94 ms），电脑实际融合 227 帧（1.514 Hz、单帧积分均值 7.72 ms），生成 145665 个顶点、241737 个三角面，完整 PLY 和 RViz2 实测地图位于 `outputs/mesh/hd-quick2m-20261221-esanet/`。22 次有效模型推理、1 次过期丢弃，ACL 推理均值 1160.054 ms、有效语义发布 0.144 Hz。整机 CPU 均值 75.29%，三可用核移动 CPU 均值 99.979%，最低可用 RAM 4592 MiB，npu-smi 内存峰值 4326 MiB。返航独立雷达测得位移 10.08 cm、航向差 11.93°，后者超过 8° 对照门限，暂停 EMSANet 启动，等待现场对齐。

现场复位后，EMSANet 的独立雷达起点偏移 1.84 mm、航向差 −1.24°，通过共同原点门限。会话 `20261221-122206-native` 使用与 ESANet 相同的 2 m 半径与后墙前方 3 m 条带交集、640×480 RGB-D（彩色 15 Hz、深度 30 Hz）、1 cm TSDF、3 Hz 几何采集目标及 0.25 Hz 语义推理目标。两轮均完成两个预选观测目标后直接自动返航，原生退出码均为 0。独立雷达确认 EMSANet 本轮返航距共同原点 9.51 cm、航向差 4.98°，符合 12 cm 和 8° 门限。

| 2 m 快速移动验证指标 | ESANet | EMSANet |
| --- | ---: | ---: |
| 观测目标成功数 | 2 / 2 | 2 / 2 |
| 位姿记录时长 | 165.3 s | 193.0 s |
| 轨迹长度 / 最大径向距离 | 3.845 / 1.193 m | 5.664 / 1.553 m |
| 板端几何发布帧 / Hz | 242 / 1.632 | 294 / 1.667 |
| 电脑几何融合帧 / Hz | 227 / 1.514 | 251 / 1.405 |
| 平均单帧 TSDF 积分 | 7.72 ms | 8.88 ms |
| 完整三角面 / 顶点 | 241737 / 145665 | 344799 / 209168 |
| 有效语义发布 / 过期丢弃 | 22 / 1 | 6 / 11 |
| 所有推理尝试的 ACL 均值 | 1185.6 ms | 1467.0 ms |
| 有效发布帧的后处理均值 | 3768.9 ms | 6291.2 ms |
| 有效语义发布频率 | 0.144 Hz | 0.030 Hz |
| 板端整机 CPU 均值 | 75.29% | 75.29% |
| 三可用核移动 CPU 均值 | 99.979% | 99.988% |
| 板端最低可用 RAM | 4592 MiB | 4546 MiB |
| npu-smi 内存峰值 | 4326 MiB | 4365 MiB |
| 电脑容器 CPU 均值 / 峰值 | 165.02% / 231.29% | 172.56% / 276.77% |
| 电脑容器 RAM 均值 / 峰值 | 561 / 761 MiB | 686 / 994 MiB |
| 关联实例 ID | — | 4 |
| 独立雷达共同原点位移 / 航向差 | 10.08 cm / −11.93° | 9.51 cm / 4.98° |

两轮位姿均未越过确认的前后条带或 2 m 圆形限界。根据实测自由栅格重新选择观测点，EMSANet 实际路径更长、观测帧更多，因此三角面数的差异不能直接归因于网络的几何精度。TSDF 几何数据独立于语义推理；EMSANet 的 11 次丢弃均为超过 12 s 的模型结果，实例关联和后处理开销在满载板端明显限制有效语义更新。实时类别展示可优先使用 ESANet，需要区分同类物体时使用 EMSANet，并考虑降低语义请求负载或将适合的后处理移至电脑。电脑端 CPU 比例以 100% 代表一个逻辑核；统计取位姿时间范围，分别采样 46 次和 54 次。绝对几何精度和实例正确率尚无真值标注，当前结果用于工程功能、运行负载与更新率对照。

两轮均完成实车移动与自动返航，驱动日志末尾均为零速度，进程全部退出，310B 启动 ID 在测试期间未改变。正式两轮的板端原始记录、公共原点以及备份校验清单已按现场要求同步至电脑 `docs/evidence/8T/driver/nav/` 的 `hd-quick2m-1221`、`20261221-120337-native`、`20261221-122206-native`，139 个文件逐个 SHA-256 匹配。前期 18 组记录另存 `hd-quick2m-1221/preliminary-board-evidence.tar.gz`（SHA-256 `15b0b36a0083b05e5b81b87fe7c4a948d6bbcb6df0aa891d33e4b5f3370fafce`）。电脑端完整 PLY、语义标签、融合记录、容器资源和 RViz2 地图位于 `outputs/mesh/hd-quick2m-20261221-esanet/` 和 `outputs/mesh/hd-quick2m-20261221-emsanet/`。这些原始产物按仓库证据规则存放在 Git 忽略路径。

### 实车 RViz2 网格与图像证据

![ESANet 快速移动三维网格](../../../src/experiment/img6/r550-quick2m-esanet-rviz.png)

ESANet 实测网格包含 145665 个顶点、241737 个三角面，类别着色基于逐像素分割的三维累计。图像取自本轮 RViz2 地图窗口。

![EMSANet 快速移动三维网格](../../../src/experiment/img6/r550-quick2m-emsanet-rviz.png)

EMSANet 实测网格包含 209168 个顶点、344799 个三角面，另累计 4 个跨帧关联 ID，屏幕可见 `chair`、`clothes` 预测文字及编号。灰黑色平面栅格为激光二维地图，青色轨迹给出观测路线，彩色立体表面是 TSDF 网格。两图可见家具表面的局部连续结构，也都存在遮挡缺面和碎片。两图均使用最多 16000 个三角面的显示网格，完整 PLY 保留了较高几何细节。图片直接由原始 `rviz-map.png` 复制，字节数及 SHA-256 如下。

| 模型 | PNG 字节数 | SHA-256 |
| --- | ---: | --- |
| ESANet | 155590 | `9012ea6f445eb036fcf9362cd0b7b66569aacafb79166cd59b7cf14b1808a49f` |
| EMSANet | 164423 | `04eb7ae42bb62130b25b7144f37792866f8043a5f9a8ad8ba11389615ceb46b9` |

实际观测点由每轮自由空间决定，ESANet 选择约 (0.803, 0.739)、(1.123, −0.341) m，EMSANet 选择约 (0.813, 0.782)、(1.453, −0.658) m。EMSANet 的路径长度增加 47.3%，位姿记录时间增加 16.8%，电脑累计几何帧增加 10.6%，完整面数增加 42.6%。同一 TSDF 算法在不同视角的覆盖范围也不同。水平相机的 0.4～2 m 有效范围、遮挡及位姿误差决定可观察的表面，未获得闭合实体、真实尺寸或实例正确率的验证。两轮都处于 2 m 半径和墙前 3 m 条带的交集内，无法据此评价全部区域的覆盖率。

### 分阶段性能与资源瓶颈

| 补充计时指标 | ESANet | EMSANet |
| --- | ---: | ---: |
| 推理尝试次数 | 23 | 17 |
| 有效结果比例 | 95.65% | 35.29% |
| 有效帧 CPU 前处理均值 | 567.6 ms | 492.7 ms |
| 有效帧 ACL 均值 | 1160.1 ms | 1086.6 ms |
| 有效帧采集至发布 P95 | 11.57 s | 11.18 s |
| 完整网格最后一次处理耗时 | 4.634 s | 6.119 s |

全部尝试 ACL 均值 EMSANet 比 ESANet 高 23.7%，有效发布帧 CPU 后处理均值高 66.9%。EMSANet 的 11 次过期结果采集至发布候选时间约为 12.46～16.30 s，日志均为 `expired model result`。已发布帧的 ACL 与 P95 排除了过期帧，故存在样本筛选效应。移动语义发布频率分别为 0.144 Hz 和 0.030 Hz，约相差 4.8 倍。静态 1.5 cm 对照的 ACL 均值为 315.5 ms 与 375.2 ms，发布频率接近 0.25 Hz，两个阶段的差别说明分析必须同时考虑移动导航的 CPU 竞争以及原始输入。

ESANet 执行 RGB-D 双编码器融合与语义解码，CPU 侧完成逐像素类别解码、投影及采样。EMSANet 还输出实例中心、偏移、朝向与场景信息，增加像素中心分配和实例统计等阶段，桌面融合层另执行可见体素交并比及匈牙利关联。三可用核接近 100%，两轮整机 CPU 均值约 75.29%，表明当前限制主要出现在板端共享 CPU 调度与处理链路。记录的 `npu-smi` 内存峰值包含共享系统内存，离散 AI Core 利用率抽样不足以推断实际 NPU 饱和度。电脑侧 TSDF 单帧积分平均约 8 ms，但最终完整网格提取及处理耗时达到数秒，EMSANet 网格规模较大且还需处理实例信息。应保留 6 s 网格刷新间隔和 16000 面显示上限以控制 CPU 渲染开销。

当前默认快速移动演示选择 ESANet，实例编号教学选择 EMSANet 并增加停车观测或降低语义请求负荷。未来可在同一 RGB-D 与位姿序列上验证两模型类别和实例精度，并测试把 EMSANet 实例分组移至电脑的收益。现有两轮结果为 `observed-pass` 的功能、资源与自动返航证据，绝对几何精度、实例正确率以及长期连续运行仍为 `untested`。

### 快速移动验证参数与复现入口

电脑 WSL 在案例目录启动专用 CPU 网格界面。若容器镜像尚不存在，先运行 `docker build -f ros2/rviz/Dockerfile.mesh -t smart-car:humble-mesh ros2/rviz`。`user@board` 替换为实际 SSH 地址。

```bash
CASE6_MESH_RESOLUTION=.01 bash ros2/rviz/run_live.sh --quick-2m --profile esanet user@board
```

确认现场断开充电线、后墙参考明确、原点及车头朝向已标记、路线畅通和现场有人监护后，在板端案例目录采集独立原点扫描并启动快速实车验证。

```bash
demo=ros2/src/ascend_r550_navigation/semantic_mobile_compare.sh
r=docs/evidence/8T/driver/nav/quick2m-new
bash "$demo" --capture-origin "$r"

# 确认现场具备移动条件后，单独执行下面一行
bash "$demo" --quick-2m --supervised "$r" esanet
```

第二轮先结束旧 RViz2 会话，修改模型 profile 和电脑输出目录，再以同一 `$r` 运行 `emsanet`。脚本核验独立雷达扫描匹配率至少 70%、初始位移至多 12 cm 和绝对航向差至多 8°。返航超门限时停止后续轮次，人工复位并再次启动下一模型。采集、推理与资源原始数据分别查看 `mesh_capture.jsonl`、`mesh_health.jsonl`、`inference.jsonl`、`resource_trace.csv`，电脑查看 `fusion_metrics.jsonl`、`mesh_status.json` 和 `desktop-resources.txt`。原生任务退出、地图保存、驱动末尾零速度与独立返航误差分别核对。
## 同场景七模型静态动态建图对照（2026-12-21）

用户在水平 Astra S 正前方约 0.5～0.8 m 摆放圆凳，并在七轮期间保持小车停车充电、场景固定。Ascend310B4 / 8T 按 DFNet、DROW3、DR-SPAAM、PointNet、PointNet++、ESANet、EMSANet 顺序独立启动模型，不同时运行多个模型。相机和激光雷达连续工作，底盘驱动与 Nav2 均未启动。启动 ID 在采集前后均为 `5dec818c-7968-46c5-8eef-b1429df10355`。RGB-D 640×480、1 cm TSDF、几何请求 3 Hz、6 s 网格刷新、0.4～2 m 实测深度范围及 16000 面的 RViz2 显示限制一致。RGB-D 模型采用 0.25 Hz 请求，雷达检测模型采用 1 Hz 请求，每轮在首次有效结果后测量 30 s。停车显示采用最近 8 帧背景重建与 3 帧一致性过滤，移动时保留累计 TSDF 与自由空间证据机制。

### RViz2 实测对比图

七图均为本次相同场景直接采集的 1102×856 实际 RViz2 地图窗口 PNG，红色点线为物理激光扫描，立体表面为实测 RGB-D 重建。各轮使用相同启动视角配置，实际截图缩放可能随现场观察调整。截图只包含地图窗口，保留各模型真实着色与标记。

![DFNet 同场景静态深度补全](images/r550-static-stool-dfnet.png)

**DFNet** 实测近距离输入后成功执行推理，当前普通圆凳场景未产生满足深度补全条件的预测像素，画面中的彩色表面为实测深度重建。该结果说明当前场景适合验证模型运行及几何数据流，透明物体补全质量仍需专门布置。

![DROW3 同场景静态人员候选](images/r550-static-stool-drow3.png)

**DROW3** 在实测几何中标示雷达人员候选及位置。5 个最终候选可能包含家具误检，未经人工标注无法评价正确率。

![DR-SPAAM 同场景静态人员候选](images/r550-static-stool-dr-spaam.png)

**DR-SPAAM** 使用连续雷达输入显示候选及跟踪信息，最终输出 8 个候选。静止场景仍可能出现估计速度和候选漂移，需结合真实人员标注判断。

![PointNet 同场景静态点云类别](images/r550-static-stool-pointnet.png)

**PointNet** 将局部点云类别投票赋予连续网格，画面可见彩色家具表面与未分类区域。单块采样范围和语义域决定着色覆盖。

![PointNet++ 同场景静态点云类别](images/r550-static-stool-pointnet2.png)

**PointNet++** 使用层次邻域特征进行点云分割，同一位置的颜色分布与 PointNet 有差别，CPU 几何索引准备耗时更高。

![ESANet 同场景静态语义重建](images/r550-static-stool-esanet.png)

**ESANet** 显示像素类别融合后的连续表面，额外启用人员语义证据过滤。该轮剔除 1198 个网格顶点，可能包含类别误判造成的静态表面缺失，缺少三维标注时不能把剔除数当作真实动态点数。

![EMSANet 同场景静态实例重建](images/r550-static-stool-emsanet.png)

**EMSANet** 叠加类别与实例编号，画面显示两个 `chair` 关联编号，并同样启用人员语义证据过滤。实际物体实例数量及识别正确性仍需人工核对。

### 资源与推理性能

| 模型 | 发布/尝试 | ACL 均值 ms | CPU 前/后处理 ms | 板端 CPU % | 板端最低可用 RAM MiB | 工作进程峰值 RSS MiB | 电脑 CPU % | 电脑内存 MiB | 实际融合 Hz |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| DFNet | 7/7 | 119.1 | 32.7/157.9 | 53.74 | 5394 | 628.8 | 142.15 | 413.4 | 1.834 |
| DROW3 | 30/30 | 363.1 | 129.5/71.8 | 59.17 | 5385.9 | 631.3 | 197.29 | 415.5 | 2.439 |
| DR-SPAAM | 31/31 | 484.1 | 125.2/72.1 | 60.64 | 5301.4 | 646.8 | 206.10 | 402.4 | 2.531 |
| PointNet | 8/8 | 44.2 | 614.7/40.1 | 56.30 | 5403.8 | 616.9 | 160.26 | 413.6 | 2.506 |
| PointNet++ | 7/7 | 219.9 | 1865.7/37.9 | 63.83 | 5324.5 | 689.5 | 155.69 | 410.8 | 2.334 |
| ESANet | 8/8 | 338.7 | 86.2/657.0 | 57.68 | 5129.0 | 673.0 | 163.93 | 418.7 | 2.260 |
| EMSANet | 8/8 | 349.7 | 96.1/1147.9 | 59.40 | 5037.8 | 712.8 | 140.78 | 417.2 | 2.125 |

板端 CPU 为整机采样均值，电脑容器 CPU 的 100% 对应一个逻辑核，容器内存为 Docker 统计均值。电脑实际融合帧率由桌面容器资源采样窗口内第一帧到最后一帧的单调时钟计算，ACL、前后处理只统计 30 s 窗口内有效发布结果。全部 99 次推理尝试均成功发布。实际融合频率为 1.83～2.53 Hz。板端 CPU 为 53.74%～63.83%，PointNet++ 的几何邻域预处理为 1.87 s，是最高的 CPU 前处理开销。PointNet ACL 仅 44.2 ms，前处理仍约 615 ms。EMSANet 实例后处理 1.15 s 高于 ESANet 的 657 ms，并占用最多的模型 RSS。雷达网络请求频率较高且显示候选环与轨迹，电脑容器 CPU 达约两个逻辑核；不能仅根据本表推导模型独占 CPU 开销。

| 模型 | 有效深度比例 % | 完整网格三角面 | 末次过滤顶点 | 模型特有输出 |
| --- | ---: | ---: | ---: | --- |
| DFNet | 18.88 | 10205 | 28 | 0 个预测点 |
| DROW3 | 17.26 | 7900 | 22 | 5 个候选 |
| DR-SPAAM | 18.07 | 8246 | 17 | 8 个候选 |
| PointNet | 18.04 | 8221 | 29 | 逐点语义 |
| PointNet++ | 16.53 | 6459 | 21 | 逐点语义 |
| ESANet | 16.74 | 4655 | 1198 | 像素类别语义 |
| EMSANet | 16.24 | 5134 | 714 | 2 个关联实例 |

同一物理场景的相机有效深度比例仍有波动。三角面数还随近期采集帧与人员语义过滤而变化。ESANet、EMSANet 的过滤数明显更高，应关注人员类别误判造成的表面缺失，后续可将动态掩码与连续几何证据联合确认。对实时类别建图仍推荐 ESANet，对实例教学推荐 EMSANet；点云分割入门优先 PointNet，PointNet++ 用于讲解局部邻域特征成本。

### 动态表面清理复用验证

本轮静态实车七模型对照保持圆凳不动，动态物体实体移走验证沿用发布审查中 EMSANet 的真实圆凳放置与移除记录。在隔离 ROS 2 Docker 中，另外通过实际 `MeshFusion` 入口向 DFNet、DROW3、DR-SPAAM、PointNet、PointNet++ 五个配置输入相同的 160×120 合成 RGB-D 序列，前八帧包含 0.7 m 前景，后八帧只包含 1.4 m 背景。每种配置放置阶段均生成 1079 个 0.6～0.8 m 前景顶点，移走阶段均减少为 0，五项回放通过。该回放验证公共几何处理与输出逻辑，不包含板端 NPU 模型精度或真实动态场景检测。七轮实车静态功能验证为 `observed-pass`，动态移除的真实场景专项验证仅 EMSANet 已完成，其余模型真实动态移除仍为 `untested`。

板端原始记录已复制到案例 `docs/evidence/8T/driver/nav/static-stool-20261221-<model>/`，电脑完整网格、融合记录、RViz2 图片及 Docker 资源记录位于 `outputs/mesh/static-stool-20261221-<model>/`。本次属本地调试版本实测，未启动任何运动节点，未发生板卡重启或连接中断。

## 优化后移动回归与体素尺度选择（2026-12-21）

ESANet 优化版本在 `20261221-151641-native` 完成实车 2 m 快速路线的两个观测目标及自动返航，退出码 0。保持 640×480 RGB-D、1 cm 体素，几何请求降至 2 Hz、语义请求降至 0.125 Hz。独立雷达相对本轮起点偏移 8.95 cm、航向差 −1.89°，相对共同原点位移 9.75 cm、航向差 −2.11°。轨迹长度 5.359 m，最大径向距离 1.550 m。完整三角面数为 237945，桌面实际融合 1.304 Hz，最后一次处理网格耗时 4.454 s。驱动、保护与故障恢复细节见[发布审查](11-release-readiness.md)。

![ESANet 优化后移动网格及返航](../../../src/experiment/img6/r550-review-esanet-rviz.png)

返航后，在同一固定视点采集 24 帧 640×480 实测 RGB-D，有效深度比例 5.13%，至少 90% 帧有效的像素共 14939 个。深度时间标准差中位数 1.66 mm、第 95 百分位 4.43 mm。该值衡量时间重复性，绝对测距误差仍需外部参考量测。使用同一序列最近 8 帧的背景一致性结果，在电脑端回放四种 TSDF 体素边长。

| TSDF 体素边长 | 顶点数 | 三角面数 | 八帧积分耗时 ms | 提取及显示准备耗时 ms |
| --- | ---: | ---: | ---: | ---: |
| 1 cm | 1894 | 2842 | 46.57 | 3.05 |
| 1.5 cm | 768 | 1029 | 35.22 | 1.38 |
| 2 cm | 393 | 470 | 36.17 | 1.17 |
| 3 cm | 143 | 162 | 30.50 | 0.34 |

2 cm 网格面数相对 1 cm 减少 83.5%。课堂快速模式从 1 cm 调整为 2 cm，采集仍使用 640×480，保留 1 cm 和 1.5 cm 参数供精细重建与对照实验。以上为同一真实静态序列的电脑端处理测量，移动地图完整提取、语义映射、渲染与文件保存的总负载应在新分辨率下另行验证。

### 2 cm 移动建图复测

共同参考为 `quick2cm-seven-20261221/lidar-origin.npz`，采用半径 2 m 与后墙前 3 m 的交集、两个观测目标及自动返航。两轮初始设置均为 640×480、2 cm 体素、2 Hz 几何请求和 0.125 Hz 语义请求。实际融合频率由电脑端日志测量。

| 模型 | 会话 | 融合帧数 | 实际融合 Hz | 完整网格三角面 | 末次网格处理 s | 导航结果 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| ESANet | `20261221-153524-native` | 267 | 1.459 | 46452 | 0.625 | 一个目标成功、一个超时，自动返航；相对本轮起点 12.60 cm、−6.34°，超过 12 cm 比较门限 |
| EMSANet | `20261221-154102-native` | 56 | 1.452 | 20599 | 0.363 | 地图位姿更新超时，触发停车保护；距本轮起点约 70 cm，返航未完成 |

两轮均保存真实 RViz2 网格与原始数据，分别位于 `outputs/mesh/quick2cm-seven-20261221-esanet/` 和 `outputs/mesh/quick2cm-seven-20261221-emsanet/`。ESANet 板端整机 CPU 采样均值为 75.71%，ACL 推理尝试均值为 1074.88 ms。由于路线完成状态不同，三角面数量不能直接用于模型几何精度排名。EMSANet 的移动测试触发位姿更新保护，复位后将几何请求降至 1 Hz 重新验证，保持 2 cm 体素和原有保护门限。

EMSANet 重试会话 `20261221-154752-native` 完成两个观测点并自动返航，退出码 0，独立雷达相对本轮起点偏移 11.95 cm、航向差 −4.14°。融合 94 帧、实际 0.785 Hz，完整地图含 30611 个顶点、47145 个三角面，末次处理耗时 0.797 s。板端所分配 CPU 核的平均利用率为 91.67%，最低可用内存 4690 MiB，12 次 ACL 推理尝试均值 1338.91 ms。该轮和前两轮的几何请求频率不同，记录时保留此区别。

![ESANet 2 cm 移动建图（一个目标超时）](images/r550-mobile-2cm-esanet.png)

![EMSANet 2 cm 移动建图及自动返航（1 Hz 几何请求）](images/r550-mobile-2cm-emsanet.png)

DFNet 会话 `20261221-155130-native` 使用相同的 1 Hz 几何请求，完成两个观测点和自动返航，独立雷达相对本轮起点的偏移为 14.49 cm、航向差 −7.56°，超过比较距离门限，停车后暂停并等待人工复位。融合 137 帧、实际 0.869 Hz、完整三角面 42584、末次网格处理 0.538 s。20 次模型请求中 5 次产生有效输出，15 次因实测深度不在 0.3～1.0 m 范围内拒绝；5 次 ACL 推理均值 150.89 ms。板端所分配 CPU 核平均利用率 93.85%，最低可用内存 5044 MiB。融合网格包含独立 RGB-D 实测表面，DFNet 最后提供 68 个预测点。

![DFNet 2 cm 移动建图及返航（距离超过比较门限）](images/r550-mobile-2cm-dfnet.png)

DROW3 会话 `20261221-164716-native` 使用 1 Hz 几何请求，首个观测点到达，第二个观测点途中地图位姿更新超过 2 s，触发停车保护，未完成返航。融合 87 帧、实际 0.891 Hz，完整网格含 46120 个三角面，末次处理 0.568 s。8 次推理均成功发布，ACL 均值 373.76 ms；所分配 CPU 核平均利用率 91.25%，最低可用内存 5033 MiB。雷达匹配比例仅 31.1%，不足以可靠估计本次停车位置，需人工复位。末次模型观测未保留人员候选。

![DROW3 2 cm 移动建图（位姿更新超时后安全停车）](images/r550-mobile-2cm-drow3.png)

DROW3 重试 `20261221-165155-native` 将几何请求降至 0.75 Hz，完成两个观测点和自动返航，退出码 0。独立雷达偏移 9.91 cm、航向差 −3.70°。融合 109 帧、实际 0.662 Hz，完整三角面 59832，末次处理 0.735 s。11 次 ACL 推理均成功发布，均值 379.12 ms；板端分配核平均利用率 94.80%，最低可用内存 5014 MiB。最后一帧累计 10 个候选环、1794 个关联表面顶点，供雷达候选可视化；其类别真实性未通过人工标注评价。

![DROW3 2 cm 重试建图及返航](images/r550-mobile-2cm-drow3-retry.png)

DR-SPAAM 会话 `20261221-165608-native` 在 0.75 Hz 请求下完成两个观测点和自动返航，独立雷达相对本轮起点偏移 11.99 cm、航向差 −3.91°，相对共同原点偏移 16.58 cm、航向差 −5.09°，超过共同参考距离门限。融合 146 帧、实际 0.641 Hz、完整网格 71297 个三角面、末次处理 0.883 s。24 次 ACL 推理均成功发布，均值 843.64 ms；板端分配核平均利用率 95.27%，最低可用内存 4943 MiB。Nav2 的观测点/返航位置容差均为 14 cm，本轮地图内部返航残差 9.7 cm，累计原点漂移由独立雷达比较门限检出。小车已发送零速度并暂停下一轮。

![DR-SPAAM 2 cm 移动建图及返航](images/r550-mobile-2cm-dr-spaam.png)

PointNet 会话 `20261221-170243-native` 使用 0.75 Hz 几何请求，完成两个观测点及自动返航，退出码 0，独立雷达偏移 7.61 cm、航向差 −1.12°。融合 89 帧、实际 0.669 Hz、完整三角面 39723、末次处理 0.669 s。17 次 ACL 均成功发布，平均 53.63 ms；板端分配核平均利用率 92.90%，最低可用内存 5045 MiB。末次显示 3682 个关联语义顶点。

![PointNet 2 cm 移动建图及返航](images/r550-mobile-2cm-pointnet.png)

PointNet++ 会话 `20261221-170627-native` 以 0.75 Hz 请求完成两个观测点及自动返航，退出码 0。独立雷达相对本轮起点偏移 6.14 cm、航向差 2.27°，相对共同原点偏移 7.50 cm、航向差 4.27°。融合 98 帧、实际 0.696 Hz，完整三角面 55234，末次处理 0.795 s。12 次 ACL 推理尝试中有 3 次发布，ACL 均值 283.86 ms，前处理和传输等延迟导致其余结果过期。所分配核平均利用率 92.52%，最低可用内存 4975 MiB。最终已发送零速度，驱动收到 3374 帧有效反馈，未记录坏校验或坏帧尾。

![PointNet++ 2 cm 移动建图及返航](images/r550-mobile-2cm-pointnet2.png)

### 七种模型移动资源对照

下表选用每种模型最后一次移动会话。CPU 为板端分配核利用率和桌面容器 CPU（100% 对应一个逻辑核）的采样均值，板端内存为最低可用量，桌面内存为容器使用量均值。ACL 包含实际执行的尝试，发布数还受输入范围和结果新鲜度影响。

| 模型 | 几何请求 Hz | ACL 均值 ms | 发布/请求 | 板端 CPU % | 板端可用内存 MiB | 桌面 CPU % | 桌面内存 MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ESANet | 2 | 1074.88 | 20/22 | 94.20 | 4772 | 144.0 | 406.7 |
| EMSANet | 1 | 1338.91 | 6/12 | 91.67 | 4690 | 133.2 | 409.7 |
| DFNet | 1 | 150.89 | 5/20 | 93.85 | 5044 | 135.1 | 401.3 |
| DROW3 | 0.75 | 379.12 | 11/11 | 94.80 | 5014 | 128.4 | 418.5 |
| DR-SPAAM | 0.75 | 843.64 | 24/24 | 95.27 | 4943 | 135.1 | 442.6 |
| PointNet | 0.75 | 53.63 | 17/17 | 92.90 | 5045 | 121.8 | 397.9 |
| PointNet++ | 0.75 | 283.86 | 3/12 | 92.52 | 4975 | 130.6 | 416.1 |

全部七种模型均取得 2 cm 真实移动地图，六种最终会话完成两个观测目标，且均启动并完成自动返航。ESANet 的最终会话完成一个观测目标；DFNet 与 DR-SPAAM 超过独立共同原点的比较门限，已人工复位。地图更新的主要瓶颈仍包括板端 CPU 竞争与模型端到端延迟。此轮频率受实际安全保护触发而逐步调低，适宜用于教学运行验证与资源量级比较，严格同参数模型性能排名应使用此前七模型静态对照。

## 动态表面与多传感器语义导航

### 动态表面清理

移动实测中发现人员离开后部分累计网格仍可见。原方案需要最近三帧全部提供自由空间证据，且仅使用隔点抽样的深度图。Astra S 的深度孔洞会打断连续证据，移动采集实际只有约 0.6～1.5 Hz，ESANet/EMSANet 的人体语义也可能在采集后数秒才到达电脑。此次调整公共 `DynamicSurface` 实现，所有模型共享下列处理。

- 使用深度原始像素，三帧窗口内至少两次有效自由空间观测，并要求最近有效证据为自由空间。无效深度与被遮挡区域保持未知；再次出现有效占用证据可恢复表面。
- 保存最近三组已定位的人体语义点，在 20 s 时间窗内关联附近网格顶点，避免空检测覆盖尚未消化的人体观测。已过滤表面同步清除同体素的语义和实例投票。人体类别处理适用于 ESANet/EMSANet，其他模型继续共享几何证据清理。
- 实物移除后，深度缺失处可能留下细小碎片。补充规则仅在相机前 1.5 m 内，对连续缺失深度、无占用证据、且距当前已确认自由空间表面不超过 15 cm 的顶点做局部显示清理。推断范围不递归扩大，之后的实测占用可以恢复表面；该规则只处理电脑端三维网格。
- 采用同一 Open3D 2 cm 累计 TSDF 入口进行七种配置合成回放。八帧 0.7 m 前景之后输入 1.4 m 背景、中间一帧缺失、再次输入背景，七种配置的前景顶点均由 315 降至 0。该结果属于电脑端算法回归；实际人体、无背景深度以及移动视角中的清理速度需要实体复测。

充电停车实体复测在 `dynamic-object-confirm-20261221` 采集。以放置前背景网格为参考，在车前 0.4～1.5 m、横向 ±0.7 m 范围内，取得 353 个距背景超过 3 cm 的物体前景候选点。物体移走后，原累计实时网格在 3 cm 最近邻判据下清除 225 个，残留 128 个，集中于车前约 0.72～0.75 m、地面以上 0.03～0.17 m 的深度缺失区域。进一步将移除后采集的五帧真实 640×480 深度输入相同清理函数，对保存的物体在场网格回放。仅使用直接自由空间证据时剩余 193 个候选点，加入限定近场碎片规则后剩余 0 个。相同五帧回放对原背景网格的过滤数由 5384 增至 5388，新增 4 个顶点；现有深度噪声仍影响原背景覆盖。该真实回放和 25 项自动测试验证了修正逻辑，最终版本的实际移动清理延迟及长时间地图质量仍需现场确认。

![真实物体在场的累计网格](images/r550-dynamic-object-present-2cm.png)

![真实物体移走后的旧清理规则网格](images/r550-dynamic-object-removed-2cm.png)

完整 PLY、移除后五帧深度及最终修正回放网格位于 `outputs/mesh/dynamic-object-confirm-20261221/`，其中 `removed-replay-refined.ply` 为应用近场碎片清理后的回放结果。现场与离线回放分开记录，避免将回放完成时间写成实车实时清理延迟。

### 融合导航的教学实现

采用现有激光 SLAM、轮编码器与 IMU 的 EKF 位姿、Nav2 规划与控制、独立 RGB-D 障碍层和碰撞监控。电脑端继续接收 640×480 RGB-D 与 NPU 结果，按 2 cm 体素累计语义/实例网格；启用桌面网格且未选择板端深度记忆时省去独立 OctoMap 进程，避免重复重建。

可选 `--semantic-navigation` 将人员观测作为 Nav2 的限速输入。ESANet/EMSANet 使用实测深度投影的人体像素，DROW3/DR-SPAAM 使用新鲜激光人员候选；结果最大年龄 3 s，满足近距离条件时向 `/room/semantic_speed_limit` 发布 75% 巡航速度限制。过期或没有候选时发布 0，释放该附加限制（Nav2 的消息定义中 0 表示不限制速度）。DFNet 预测深度、PointNet 与 PointNet++ 的室内语义仅用于教学建图。所有模型共用激光与实测深度障碍保护。语义限速机制为附加的控制器速度输入，底盘驱动、碰撞保护、定位超时、界限及返航仍由现有导航流程处理。参考 [Nav2 Controller Server](https://docs.nav2.org/rolling/configuration_and_development/configuration_guide/core_servers/controller_server/) 与 [Speed Filter](https://docs.nav2.org/rolling/configuration_and_development/configuration_guide/core_servers/costmap_2d/costmap_filters/speed_filter/)。

静态复验从案例目录执行，保持底盘禁用，无需 `--supervised`，仅检查 ROS 图、出生位姿、真实传感器、模型输出、地图保存及速度仲裁。

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --semantic-model esanet --semantic-navigation \
  --semantic-hz .125 --desktop-mesh-hz .75 --depth-width 640 \
  --rgb-preview --check-seconds 30
```

电脑端以 `CASE6_MESH_RESOLUTION=.02 bash ros2/rviz/run_live.sh --semantic --mesh --rgb-preview --profile esanet <board>` 启用显示。移动测试须等待静态验收后另行开始，继续采用共同起点、2 m 快速路线和独立雷达返航复核。现有 `semantic_mobile_compare.sh` 接受 `--quick-2m --fusion --supervised <参考目录> <模型>`，默认几何请求 0.75 Hz、模型请求 0.125 Hz，沿用同一自动探索及返航入口。该移动组合在此次充电期间未执行。

### 充电停车状态下的融合实测

板卡重启后 SSH、Python 3.9.25、`ascend` 环境和 PyACL 均可用，310B4 的已知 `Alarm` 状态仍存在。板端只运行禁电检查，测得下列数据。

| 模型 | 会话 | 深度有效帧 | 发布/请求 | ACL 均值 ms | 发布平均年龄 ms | 分配核 CPU % | 最低可用内存 MiB | 桌面融合 Hz |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ESANet | `20261221-172521-native-check` | 822/822 | 28/28 | 1082.0 | 7307.1 | 90.57 | 4719 | 0.925 |
| DROW3 | `20261221-173002-native-check` | 398/398 | 10/10 | 369.5 | 3493.8 | 81.62 | 5031 | 0.722 |
| ESANet 低频复验 | `20261221-174122-native-check` | 408/408 | 6/6 | 954.2 | 5991.6 | 83.58 | 4785 | 0.716 |

ESANet 会话的深度点云已连接 Nav2 局部代价地图和碰撞监控，`SpeedLimit` 有一个发布者和控制器订阅者。28 次模型结果均可用于显示，平均年龄超过导航的 3 s 限制，未触发人员限速。该会话结束时旧的 OctoMap 保存判定报错，已修正为检查桌面网格输入记录。DROW3 的复验退出码 0，实际观测触发 75% 限速，随后在结果超过 3 s 时解除。该限速事件属于真实模型候选的接口测试，候选是否为人未通过人工标注确认。两轮串口 `tx` 记录均无非零运动命令，底盘持续禁用。静态检查验证了激光、RGB-D、模型和 Nav2 的连接，实车运动和返航的新组合仍为 `untested`。

ESANet 低频复验使用 0.75 Hz 几何请求、0.125 Hz 模型请求、最终动态清理代码，完整退出码 0。与首次 1 Hz 几何、0.25 Hz 模型请求的融合检查相比，分配核 CPU 利用率降低 6.99 个百分点，模型平均发布年龄由 7.31 s 降至 5.99 s，仍不适合 3 s 人员限速输入。复验完整融合 34 帧，地图 32434 个三角面，末次处理 0.517 s。驱动共收到 1541 帧有效反馈，串口非零运动命令为零。两次 ESANet 运行的场景和请求频率发生变化，因此该对照反映运行配置的实测差异，不能归因于单一参数。

![ESANet 充电停车融合静态网格](images/r550-fusion-static-esanet.png)

![DROW3 充电停车融合静态网格](images/r550-fusion-static-drow3.png)

### 剩余五种模型的统一切换与融合静态验证

2026-12-21，继续使用同一板卡启动 `--sensor fusion --semantic-navigation` 的禁电检查，逐次切换 EMSANet、DFNet、DR-SPAAM、PointNet 和 PointNet++。每轮几何请求 0.75 Hz、模型请求 0.125 Hz，640×480 相机、2 cm TSDF、40 s 禁电观察窗口。全部会话中底盘驱动保持禁用，串口非零运动命令均为 0，板卡启动 ID 保持一致。首次 DFNet 的深度输入超出模型范围，在相机前放置物体后补测；PointNet、PointNet++ 和 DFNet 补测在近距离物体场景下运行。因此以下数据用于模型切换和融合运行验证，场景变化会影响网格顶点数及模型延迟。

| 模型 | 会话 | 发布/请求 | ACL 均值 ms | 发布平均年龄 ms | 实际融合 Hz | 完整三角面 | 模型输出 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| EMSANet | `20261221-175731-native-check` | 7/7 | 1152.5 | 10238.8 | 0.704 | 35081 | 11311 个语义顶点、2 个实例 |
| DFNet（远距离） | `20261221-175945-native-check` | 0/8 | — | — | 0.717 | 36279 | 八次输入范围拒绝；实测深度几何正常 |
| DR-SPAAM | `20261221-180200-native-check` | 7/7 | 900.6 | 4405.0 | 0.694 | 41308 | 每次模型输出 3～9 个候选 |
| PointNet | `20261221-180417-native-check` | 8/8 | 61.7 | 5963.8 | 0.726 | 22618 | 8925 个语义顶点 |
| PointNet++ | `20261221-180634-native-check` | 2/5 | 290.5 | 11106.0 | 0.718 | 22324 | 3058 个语义顶点，3 次结果过期 |
| DFNet（近距离补测） | `20261221-180844-native-check` | 8/8 | 149.8 | 3743.4 | 0.692 | 26695 | 100 个预测补全点 |

所有会话的导航检查退出码均为 0。DFNet 的近距离输出独立于实测深度 TSDF；预测点不会成为导航自由空间证据。DR-SPAAM 在真实场景发布了人员候选，但结果平均年龄超过 3 s，本轮附加限速未生效，关停过程中候选环随过期清除。候选类别准确率未进行人工标注验证。PointNet++ 的前处理均值达 10171.6 ms，显著高于 ACL 计算时间；EMSANet 后处理均值为 5587.9 ms，说明完整语义实例输出的端到端开销仍高。PointNet ACL 约 61.7 ms，但本轮前处理平均仍达 3425.8 ms。

| 模型 | 板端分配核 CPU % | 最低可用内存 MiB | 桌面容器 CPU % | 桌面容器内存 MiB | 末次网格处理 s | 末次几何过滤顶点 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| EMSANet | 85.79 | 4697 | 180.2 | 420.6 | 1.233 | 3651 |
| DFNet（远距离） | 84.40 | 5062 | 117.3 | 395.9 | 0.417 | 3355 |
| DR-SPAAM | 84.95 | 4941 | 115.7 | 401.2 | 0.588 | 3284 |
| PointNet | 84.13 | 5045 | 113.7 | 379.1 | 0.353 | 2314 |
| PointNet++ | 84.38 | 4956 | 114.8 | 371.2 | 0.353 | 1324 |
| DFNet（近距离补测） | 84.40 | 5040 | 117.3 | 387.0 | 0.331 | 4610 |

CPU 与内存采样覆盖启动、禁电导航检查和清理过程，桌面 CPU 的 100% 对应一个逻辑核。EMSANet 期间电脑同时进行了短时离线回放，桌面 CPU 样本存在竞争影响。末次几何过滤顶点数包含历史表面与当前深度冲突，不能直接用作真实动态物体的清除率。

在单个电脑端 `MeshFusion` 节点中，用之前实物移除后保存的五帧真实深度与物体在场网格，依次执行七种模型切换。每次切换均重置 TSDF 和动态清理状态，同一 353 个前景候选顶点均清除至 0。另以可控合成序列经同一累计 TSDF 提取接口复核，七种配置的前景顶点均由 315 降至 0。前者为实测深度回放，后者为算法回归；两者验证公共几何清除能力，未分别进行五次真实物体搬移，也未验证新融合导航在运动中的清除时延。

![EMSANet 统一融合静态网格](images/r550-fusion-static-emsanet.png)

![DFNet 近距离融合静态网格](images/r550-fusion-static-dfnet-near.png)

![DR-SPAAM 统一融合静态网格](images/r550-fusion-static-dr-spaam.png)

![PointNet 统一融合静态网格](images/r550-fusion-static-pointnet.png)

![PointNet++ 统一融合静态网格](images/r550-fusion-static-pointnet2.png)

板端证据保存在各会话目录，电脑端完整输出、RViz2 图片及采样记录位于 `outputs/mesh/fusion-static-five-20261221-<model>/` 和 `outputs/mesh/fusion-static-near-20261221-dfnet/`。加上此前 ESANet 和 DROW3，七种模型均通过真实融合静态导航连接验证并产生各自的模型输出，统一切换获得 `observed-pass`。实际移动及返航的新融合组合仍待验证。

## 310B 低负载导航链路复测

面向三个可用 CPU 核的 310B4 / 8T 运行环境，继续减少导航、深度障碍与感知后处理的重复开销。原始 RGB-D 保持 640×480，桌面网格保持 2 cm，板端实际输出约 RGB 3 Hz、深度 6 Hz。

- 导航会话复用 ROS 2 单线程执行器，深度点云直接重映射到导航输入，省去约 6 Hz 输入之后的重复限频与 DDS 转发。
- 相机外参使用静态 TF。融合模式的全局代价地图以 1 Hz 更新，保留原独立激光与深度障碍层、碰撞监控、控制器及底盘保护。
- ESANet 的移动网格和 320×240 模型预览使用对应采样位置的语义 logits，保留分类与人员点的采样一致性。EMSANet 保留完整实例解码，网格模式仅对实际使用的深度样本计算三维坐标。
- 感知桥使用单线程 ROS 执行器，ACL 请求仍在独立线程中完成；导航中的 NPU 资源采样间隔改为 5 s，导航资源统计保持原有采样周期。

本地 28 项相关测试通过，其中包含 ESANet 全量解码与网格采样解码的类别、坐标、人员点和实测深度像素数量一致性测试。两轮真实禁电会话记录如下。

| 会话 | 实测深度点云 | ESANet 后处理及完整链路 | 验收情况 |
| --- | --- | --- | --- |
| `20261221-195427-native-check` | 503/503 新鲜非空 | 后处理均值 293 ms，导航 CPU 均值 85.36%，峰值 94.27% | 主动停止，板卡在线 |
| `20261221-195647-native-check` | 602/602 新鲜非空 | 后处理均值 297 ms，导航 CPU 均值 86.95%，峰值 99.26%；RViz2 成功生成 2 cm 网格 | 主动停止，板卡在线 |

两轮均未使能底盘，分别记录 1398、1756 条底盘发送指令，非零速度指令为 0。触发主动停止后 Nav2 正常清理，板卡启动 ID 保持一致。此前 `20261221-194921-native-check` 在未启动 RViz2 的条件下 CPU 均值 90.70%、后处理均值 1102 ms；第一轮优化后后处理均值下降约 73%。各轮观测时间与桌面订阅负载不同，CPU 差值只能作为阶段性负载对照。

试验会话 `20261221-195926-native-check` 将导航点云改为 64×48，局部代价地图以 4 Hz 更新，桌面网格请求频率为 0.5 Hz。Nav2 各节点正常激活，深度点云持续非空，ESANet 实际后处理约 190 ms，启动 RViz2 前 CPU 样本一度降至 71.21%。RViz2 收到 640×480 RGB-D 并生成首帧 25,351 个三角面后，SSH 与 ICMP 同时失联，静态稳定性验收为 `observed-fail`。用户重启后读取到两条网格发布、三条推理记录，最后完整 CPU 样本依次为 91.38%、95.61%、90.83%，可用内存仍约 5 GiB。没有开启实车运动。由于该设置的低障碍实测覆盖尚未完成，源码及板端恢复已验证的 80×60 导航点云和 5 Hz 局部代价地图频率，保留前述直接转发、静态 TF、执行器及后处理优化。

用户再次恢复板卡后，启动 ID 为 `d4d27c7c-f80c-4563-8e7c-10722d21642c`。进行两轮禁电隔离对照，原始证据保留在板端会话目录。

| 会话 | 负载 | 观测结果 | 验收 |
| --- | --- | --- | --- |
| `20261221-191820-native-check`（启动时板端时钟随后校准） | 纯激光雷达 SLAM 与 Nav2 | 120 s 检查正常结束，57 个导航阶段样本，CPU 均值 30.55%、峰值 50.29%，最低可用内存 6012.75 MiB；2546 条底盘发送记录均为零速度 | `observed-pass` |
| `20261221-200553-native-check` | 激光雷达导航、RGB-D、ESANet、RViz2，深度代价层未启用 | 桌面获得 17 帧实际网格，融合 0.481 Hz，末次 29,345 个完整三角面、10,099 个已标注显示顶点；失联前可读取的 CPU 样本约 75%～81%，可用内存约 5 GiB，随后 SSH 与 ICMP 同时中断 | `observed-fail` |

纯雷达基线的运行期间未出现控制链路故障。即使暂时关闭深度代价层，联合 RGB-D 感知与 RViz2 仍复现失联，因此完整组合的稳定性仍未解决，无法将故障唯一归因于深度障碍层或 CPU 满载。应优先获取失联时的串口内核日志、有线连接对照及供电状态，再继续完整链路的长时间验证。小车移动试验尚未启动。

## 板端低分辨率语义建图

按照教学演示需求，恢复 310B 内的传统 OctoMap 建图，并叠加板端 5 cm 语义体素。用户确认采用水平 Astra S 与较粗的几何精度。相机实际协商 320×240@30 Hz，驱动按 RGB 步长 10、深度步长 5 发布约 3 Hz、6 Hz 数据，保留 80×60 导航点云和独立的激光、深度障碍层。OctoMap 的输入限制为 0.5 Hz，语义推理请求为 0.125 Hz。电脑 RViz2 只订阅三维占用体素、语义体素、模型预览、定位及规划等显示结果。

板端禁电验收命令如下。

```bash
python -Bu ros2/src/ascend_r550_navigation/native_room.py \
  --sensor fusion --semantic-model esanet --semantic-navigation \
  --semantic-hz .125 --depth-width 320 \
  --octomap-resolution .05 --octomap-hz .5 --check-seconds 120
```

电脑端采用专用显示配置。

```bash
bash ros2/rviz/run_live.sh --profile board-semantic HwHiAiUser@<板卡IP>
```

| 实测指标 | 320×240、5 cm 板端静态 | 320×240、5 cm 板端移动 |
| --- | ---: | ---: |
| 会话 | `20261221-201342-native-check` | `20261221-201846-native` |
| 导航阶段 CPU 均值 / 峰值 | 68.15% / 84.09% | 84.50% / 95.96% |
| 最低可用内存 | 5052 MiB | 5064 MiB |
| ESANet 发布次数 | 16 | 16 |
| ESANet 后处理均值 | 179.20 ms | 282.13 ms |
| 新鲜非空深度点云 | 1079/1079 | 1046/1046 |
| 最终语义体素 | 3401 | 11388 |
| 观测目标到达 | 禁电检查 | 2/2 |
| 返航定位残差 / 航向差 | — | 0.038 m / 2.01° |

静态会话连续运行 120 秒，正常退出，3212 条底盘发送记录均为零速度。在 RViz2 连续接收的 60 秒内，SSH 转发累计约 2.61 MB，平均约 0.35 Mbps，待发送队列为空。相机进程稳定阶段约占单核 23%～26%，相对此前 640×480 模式约 70% 的单核占用明显下降。板端启动 ID 全程一致。

用户确认拔除充电线、原点对齐和现场监护后，使用同一参数追加 `--explore-strip .2 2 0 --explore-radius 2 --quick-demo --supervised`，开启两点观测和自动返航。导航完成两目标，随后返回起点。末尾底盘零速度，串口反馈 3229 帧有效，校验及帧尾错误均为 0。返航后已经保存 `final.bt`（10139 B，文件头分辨率 0.05 m、23213 个 OcTree 节点）与 `semantic_map.ply`（182411 B，11388 个语义体素），板卡在线。地图和物理任务完成为实测通过；清理阶段 OctoMap 进程异常退出（SIGSEGV，-11），会话退出码为 1，完整进程生命周期仍有待复测。尚未验证此板端低分辨率方案的其余六模型及动态语义残影清理。

![板端 5 cm OctoMap 与 ESANet 静态语义地图](images/r550-board-semantic-5cm.png)

![板端 5 cm OctoMap 与 ESANet 移动建图返航](images/r550-board-semantic-5cm-mobile.png)

### OctoMap 退出排查与同参数模型对照

通过 ROS 2 Humble 的 OctoMap 2.3.1 单节点加载已保存的 `final.bt`（23213 个 OcTree 节点），在独立 ROS 域中发送 SIGINT，进程以 0 正常退出。将导航退出顺序调整为底盘安全停止、停止感知与相机、冻结点云输入并保存 OctoMap、关闭 Nav2、停止 TF 发布源、最后退出 OctoMap server。进程异常退出仍会保留实际退出码。

首次 EMSANet 禁电复测 `20261221-202542-native-check` 完成 60 s 观察并开始 Nav2 生命周期清理，随后 SSH 与 ICMP 同时失联，未到达 OctoMap 最终停止步骤。此前产生实际语义与实例输出，后处理约 0.9～1.4 s，末次可读取的 CPU 样本约 67%～69%。继续调整相机与 NPU 的停止顺序后，需要板端复验。

新增板端低分辨率对照入口 `semantic_mobile_compare.sh --board-quick-2m`，统一使用 RGB-D 融合导航、320×240、5 cm OctoMap、0.5 Hz 地图、0.125 Hz 模型请求及共同的 2 m 半径和前后条带。每轮在启动和结束时分别以独立雷达配准共同原点，采用既有 12 cm / 8° 门限。模型的 320×240 语义实例后处理直接在半分辨率采样网格执行，保留原网络网格的实例中心及归一化偏移坐标，减少重复像素分类与最近中心查询。合成回归测试验证采样位置的实例中心分配一致。

重启后复测会话 `20261221-203249-native-check` 完成 40 s 禁电观察并以退出码 0 结束。EMSANet 实际发布 5 次，后处理均值 391.10 ms，CPU 均值 75.83%，最低可用内存 5036.56 MiB；559 帧新鲜深度点云均非空，1721 条底盘发送记录均为零速度。板端保存 `final.bt`，OctoMap 在 SIGINT/SIGTERM 后正常退出，启动 ID 未改变。该轮验证为 `observed-pass`。

随后以 `board-semantic-six-20261221/lidar-origin.npz` 为共同原点启动 EMSANet 实车会话 `20261221-203540-native`，独立雷达起点配准通过。两个观测点均由导航反馈确认到达。返航阶段最后一次成功读取的定位约为 (-0.0025, 0.0092) m，距起点约 0.01 m，仍在航向对齐过程。此后 SSH 与 ICMP 再次中断，未能确认最终停车、返航航向、地图保存和完整退出，标记为 `observed-fail`。末次读取的 CPU 样本 72.97%～84.07%、可用内存约 5 GiB。其余五种模型尚未启动；待板卡恢复后读取末次日志并核对原点。

重启后确认 EMSANet 最后完整推理记录的累计语义体素为 10088，但未生成最终地图文件。此次空闲系统仍报告 LPM 电流采集异常 `80E3A203` 和 DDRA RAS 内部配置异常 `80F18003`，内核记录可恢复硬件错误。原始日志留存在 `board-semantic-six-20261221/emsanet-reboot-diagnostics/`，根因尚未确认。

用户现场确认停车及监护条件后，继续按同参数运行 DROW3 会话 `20261221-204212-native`。两观测点与自动返航均完成，退出码 0，OctoMap 正常保存与退出。独立雷达测得本轮返航位移 5.56 cm、航向差 2.42°，距共同原点 4.55 cm、航向差 0.99°，满足门限。DROW3 输出雷达人员候选，三维几何仍由实测深度 OctoMap 提供。

| 模型 | 会话 | 实测发布帧 | ACL 均值 ms | 后处理均值 ms | 导航 CPU 均值 / 峰值 | 最低可用内存 MiB | OctoMap 节点 | 独立雷达返航位移 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| DROW3 | `20261221-204212-native` | 23 | 352.91 | 65.83 | 80.94% / 95.95% | 5312 | 22514 | 5.56 cm |
| DR-SPAAM | `20261221-204752-native` | 18 | 580.84 | 60.98 | 85.00% / 93.84% | 5203 | 27459 | 4.99 cm |
| PointNet | `20261221-205208-native` | 14 | 50.33 | 20.26 | 82.75% / 95.21% | 5312 | 25497 | 3.08 cm |
| PointNet++ | `20261221-205641-native` | 20 | 225.02 | 11.92 | 82.24% / 97.65% | 5244 | 19910 | 0.88 cm |
| DFNet | `20261221-210155-native` | 7 | 135.20 | 161.80 | 83.20% / 95.97% | 5302 | 25855 | 6.32 cm |

![DROW3 板端五厘米实车地图](images/r550-board-semantic-5cm-drow3.png)

雷达模型不生成 RGB 模型叠加图，故 DROW3 截图中该预览为空。后续统一启用约 1 Hz、320×240 压缩实时 RGB 图像，RViz2 默认只打开实时 RGB 窗口，模型预览可按需切换。

DR-SPAAM 完成两目标与返航，退出码 0，独立雷达测得航向差 −5.96°、距共同原点 6.88 cm，符合对照门限。

![DR-SPAAM 板端五厘米实车地图与 RGB 预览](images/r550-board-semantic-5cm-dr-spaam.png)

PointNet 完成两目标、返航及正常退出，累计 3254 个 5 cm 语义体素。独立雷达测得本轮返航位移 3.08 cm、航向差 −6.07°。累计距共同原点 8.98 cm、航向差 −11.39°，超出共同航向门限，程序主动暂停后续对照，等待人工复位。

![PointNet 板端五厘米实车地图](images/r550-board-semantic-5cm-pointnet.png)

PointNet++ 完成两目标与自动返航，退出码 0，累计 5861 个语义体素。其前处理平均 1323.32 ms，相比 ACL 推理平均 225.02 ms，点云分组与采样占据主要端到端延时。本轮独立雷达返航位移 0.88 cm、航向差 5.96°；累计距共同原点 3.39 cm、航向差 10.15°，按同一门限暂停等待复位。

![PointNet++ 板端五厘米实车地图](images/r550-board-semantic-5cm-pointnet2.png)

DFNet 完成两目标与自动返航，退出码 0，累计 5279 个语义/深度体素。7 次有效推理和 9 次测距范围拒绝均予以记录；有效输出中两帧分别存在 3 个、2 个预测补全像素，其余帧无范围内缺失像素预测。独立雷达测得本轮返航位移 6.32 cm、航向差 −1.20°，累计距共同原点 6.80 cm、航向差 1.91°，满足门限。

![DFNet 板端五厘米实车地图](images/r550-board-semantic-5cm-dfnet.png)

### 同参数测试的端到端性能与资源占用

以下五轮采用相同的 320×240、5 cm 体素、2 m 快速路线及模型请求频率 0.125 Hz，执行每轮两个观测点、返航及共同原点复核。前处理、ACL 和后处理分别取成功发布的实际推理记录平均值；导航 CPU 为板端三个可用核的总体占用，NPU 利用率为间隔 5 s 采样，不能直接作为瞬时峰值。

| 模型 | 有效推理 Hz | 前处理 ms | ACL ms | ACL P95 ms | 后处理 ms | 导航 CPU 均值/峰值 | 最低可用内存 MiB | 采样 NPU 内存峰值 MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| DROW3 | 0.124 | 180.57 | 352.91 | 357.31 | 65.83 | 80.94% / 95.95% | 5312 | 3249 |
| DR-SPAAM | 0.128 | 227.16 | 580.84 | 842.07 | 60.98 | 85.00% / 93.84% | 5203 | 3433 |
| PointNet | 0.125 | 136.80 | 50.33 | 76.41 | 20.26 | 82.75% / 95.21% | 5312 | 3346 |
| PointNet++ | 0.126 | 1323.32 | 225.02 | 263.52 | 11.92 | 82.24% / 97.65% | 5244 | 3425 |
| DFNet | 0.068 | 59.81 | 135.20 | 158.57 | 161.80 | 83.20% / 95.97% | 5302 | 3375 |

五轮均完成两观测点、自动返航及 OctoMap 保存与正常退出，连续运行期间未复现 OctoMap 退出进程异常。实际路径由测量自由空间和障碍决定，路径长度及各目标坐标存在差异。DFNet 有效帧率包含输入距离不满足时的时间间隔。

最后重试 EMSANet 的会话 `20261221-210622-native` 在共同原点检查通过、Nav2 激活并开始观测后再现 SSH 与 ICMP 中断，未完成移动任务或最终地图保存。由于曾两次在 EMSANet 移动过程中失联，该模型连续实车建图仍未取得通过证据。DROW3、DR-SPAAM、PointNet、PointNet++ 和 DFNet 的实测地图及记录保留在各板端会话目录。

此次失联后用户现场报告小车仍在运动。SSH 恢复时板卡启动 ID 已改变为 `02a51d44-24fc-48f9-bf80-97bc96e83d59`，导航进程不存在。立即要求现场关闭底盘电源，并通过已确认设备身份、无其他串口占用的底盘串口发送协议单元测试所定义的零速度帧。再次发送零速度同时读取到 45 帧校验有效的底盘反馈，最后 10 帧线速度、角速度均为零。该记录表明主控失联/重启场景的底盘独立停车能力必须单独验证。暂停后续运动验收，不能用导航进程内的速度保护结果替代主控失效时的底盘安全验收。

用户确认小车已经停止。进一步增加 `scripts/r550_safe_stop.py`，该程序只接受序列号 0002 的物理底盘串口，采用与原驱动一致的独占方式写入零速度，并检查有效反馈。板端停车验证实际发送 40 帧零速度命令、获得 40 帧有效反馈，末次速度检查通过。程序及 `ros2/src/ascend_r550_driver/config/r550-startup-stop.service` 已同步到 310B。

开机停车服务的安装需要板端管理员权限，命令如下。

```bash
sudo install -m 644 ros2/src/ascend_r550_driver/config/r550-startup-stop.service /etc/systemd/system/r550-startup-stop.service
sudo systemctl daemon-reload
sudo systemctl enable --now r550-startup-stop.service
systemctl status r550-startup-stop.service
```

该服务在 Linux 启动且底盘串口完成枚举后发送零速度并核对反馈。主控系统完全失效或无法访问串口的期间仍需要独立硬件停车机制，后续应单独检验这一故障条件。

板端管理员安装与开机验收为 `observed-pass`。首次启用服务于 2026-12-21 21:20:38 开始执行，21:20:41 返回成功。实际重启后，启动 ID 变为 `1f1af5d0-2052-4dfd-83ae-08c515e7c1d7`，服务自动运行，`systemctl is-enabled` 为 `enabled`，`Result=success`、`ExecMainStatus=0`，说明脚本自身的零速度反馈检查已通过。该次验收保持车辆静止。

内核诊断期间，空闲状态下仍可见周期性的 `DRV_LPM_FAULT 0x80E3A203`（电流采集异常）。上一启动周期的持久 journal 不存在，`/sys/fs/pstore` 为空，尚未获得可确认 EMSANet 整板失联原因的崩溃记录。

独立 EMSANet OM 检查（`observed-pass`）采用固定生成的 320×240 RGB-D 输入、8 s 请求间隔和 8 次推理，关闭相机、ROS 2 导航及底盘运动。板端记录为 `docs/evidence/8T/driver/nav/emsanet-phase-20261221-2122/phases.jsonl`，每个计算阶段写入后同步到磁盘。全部 8 帧完成且模型释放成功，启动 ID 未变化。平均纯 ACL 执行耗时 195.74 ms，输出拷贝 70.51 ms，CPU 后处理 140.20 ms，端到端耗时 478.73 ms（含输入准备及诊断记录开销）。该检查验证独立推理短时运行，尚不足以确认移动导航并行运行的稳定性。

随后启动 180 s 禁电融合导航检查 `20261221-212350-native-check`，使用 320×240 深度图、5 cm OctoMap、0.5 Hz 几何建图以及 0.125 Hz EMSANet 请求。启动后约 130 s 的最后一次成功读取显示底盘里程计速度和角速度均为零、CPU 样本 60.74%、可用内存 5076.23 MiB。后续 SSH 与 Ping 中断，原 IP 无 ARP 响应；同网段其他在线板卡均无本轮证据目录。该轮为 `observed-fail`，180 s 验收与地图保存未确认，暂停移动测试。待本板恢复后读取实际末次资源与推理记录，分别检查相机和 EMSANet 联合运行、融合导航及系统告警。

用户重启板卡后，启动 ID 变为 `83358595-44c3-4623-8092-fdffb1bc26d3`。读取上轮 `inference.jsonl` 共 4096 B，其中 1754 B 为零字节，仅恢复 5 条完整推理记录；最后一条有效记录包含 2199 个累计语义体素。`motion_trace.csv` 同样存在零字节尾部，表明日志写入遭遇异常中断，无法由该现象确定具体故障层。开机停车服务本次首次执行失败，随后手动停车脚本发送 40 帧零速度并获得 41 帧有效反馈。服务增加失败后间隔 5 s 的有限重试（180 s 窗口至多 3 次启动），重新安装后执行返回成功。本次隔离实验全程关闭底盘运动任务。

隔离测试使用独立 ROS Domain 91 和板端回环通信，320×240 RGB-D 相机以原生 30 Hz 捕获，RGB 每 10 帧、深度每 5 帧发布。与完整融合导航不同，这些测试初期没有固定每个进程的 CPU 亲和性，整板 CPU 利用率由 `/proc/stat` 的全核计数器计算。

| 隔离阶段 | 观察时长 | 全核 CPU 均值 | 最低可用内存 | 观察结果 |
| --- | ---: | ---: | ---: | --- |
| Astra S RGB-D | 120 s | 8.48% | 6041 MiB | `observed-pass`，收到注册深度消息 |
| RGB-D + EMSANet 及语义体素 | 150 s | 13.54% | 5218 MiB | `observed-pass`，19 帧累计发布 |
| RGB-D + EMSANet + 5 cm OctoMap | 150 s | 14.28% | 5200 MiB | `observed-pass`，累计推理 39 帧，收到 OctoMap 消息 |
| 加入物理激光雷达及 SLAM（独立静态里程计 TF） | 180 s | 19.55% | 5167 MiB | `observed-pass`，24 帧推理，收到雷达、SLAM 与 OctoMap 消息 |

三阶段原始记录均在板端 `docs/evidence/8T/driver/nav/emsanet-isolation-20261221-staged-v2/`。相机与 EMSANet 并行阶段的采样间隔内 Wi-Fi 收发累计约 213 kB，未观察到大流量占满无线链路。三个阶段启动 ID 一致。相机单独运行时已经出现 LPM 电流采集异常，因而该告警无法单独说明 EMSANet 并行故障的原因。

第四阶段证据位于板端 `docs/evidence/8T/driver/nav/emsanet-isolation-20261221-slam-v2/`，180 s 内持续在线，启动 ID 一致。该阶段没有启动实际底盘驱动、EKF 或 Nav2。为排查原先两核导航、一核传感器的 CPU 亲和性分配，在 `native_room.py` 中加入仅允许定时禁电检查的 `--check-shared-cpu` 参数，共享板端实际允许的 0～2 号 CPU，保持原有模型、分辨率、建图及导航参数。导航单元测试 16 项全部通过。

完整静态对照 `20261221-214525-native-check` 为 `observed-fail`。放开 CPU 亲和性后 Nav2、融合导航、EMSANet 均成功启动，最后一条远程采样在会话 175.819 s，CPU 62.62%、可用内存 5044.25 MiB，最后一条推理记录累计 2948 个语义体素。随后 SSH 及 ARP 再次中断，未确认地图保存、180 s 观测期及正常退出。实测表明修改固定 CPU 分配无法单独解决失联。剩余待隔离的差异包括实际底盘反馈与 EKF、Nav2 代价地图及规划控制、完整会话健康检查与 DDS 回调负载；尚不能从观测结果确定内核或硬件层最终失效机制。

再次重启后启动 ID 为 `43e74bb3-3812-4852-942e-0e2c6b652e0f`，开机停车服务执行成功。代码审查确认 EMSANet 的 OM 固定输入为 640×480，320×240 相机输入仍需要上采样。五个输出张量共 51,609,640 B，每次推理原本重新分配同等大小的主机 NumPy 缓冲区。改为仅在串行 EMSANet 感知工作进程中复用已分配主机输出缓冲区，保留其他评估调用的独立数组语义。板端语义桥接节点在无需 HTTP 雷达预览、未启用雷达模型时取消重复雷达订阅，同时把低流量模式的结果轮询从 20 Hz 降至 10 Hz。Nav2 的物理雷达、RGB-D 障碍输入和底盘保护保持原参数。

修改后 310B 真实 OM 独立烟测 3 帧全部通过，释放成功，启动 ID 未变，证据位于 `docs/evidence/8T/driver/nav/emsanet-reuse-buffer-smoke-20261221/phases.jsonl`。该结果验证缓冲区复用路径能够执行真实推理；尚未验证优化后 EMSANet 完整融合导航的长时间稳定性。发布时应以实车已通过的 ESANet 为首选语义建图演示，EMSANet 保留静态实例感知和三维建图实验，并明确列出未通过的融合导航复测记录。

### EMSANet 优化后完整融合导航静态复测

恢复默认的 CPU 分配，保留一个核用于底盘和传感器，使用 320×240 RGB-D、0.05 m OctoMap、0.5 Hz 几何更新及 0.125 Hz EMSANet 请求。启动参数含 `--check-seconds 180`，底盘禁止运动。观察期从启动探索节点算起，CPU 按导航可用的三个核统计，ACL 耗时包含输入及输出拷贝。

会话 `20261221-215529-native-check` 完成 180 s 静态观察，发布 22/22 帧，保存 2847 个语义体素和 4207 个 OctoMap 节点，4500 条里程计记录的线速度和角速度均为零。退出时 `follow_path` 动作未结束，控制器停用超时，进程返回 1，整轮记为 `observed-fail`。板卡持续在线。针对该退出异常，静态检查结束时先请求探索暂停，等待导航动作结束，再关闭传感器和 Nav2。

会话 `20261221-220101-native-check` 完成修复后的 180 s 禁电观察，探索暂停得到确认，Nav2 六个生命周期节点均成功清理，退出码为 0，静态验收为 `observed-pass`。22/22 帧推理发布成功，实测 0.1242 Hz，前处理、ACL、后处理均值分别为 118.23、373.42、392.28 ms。导航 CPU 均值 63.43%，峰值 84.26%，最低可用内存 5038.11 MiB。1356 帧新鲜深度均非空，4489 条里程计记录的前向速度和角速度均为零。已核对 `final.bt` 的 4027 个节点和 `semantic_map.ply` 的 3481 个顶点。

实车会话 `20261221-220612-native` 为 `observed-fail`。独立雷达起点配准通过，初始旋转未完成，记录旋转 1.529 rad。前往第一个观测点时会话遥测中断，最后里程计记录在 93.365 s，最后地图位姿约为 (0.346, 0.514) m，末次语义体素数为 3165。最后资源样本 CPU 62.73%，可用内存 5047.52 MiB。SSH 和 ICMP 同时中断，远程停止命令未确认送达。缺少两目标、返航和最终地图验收证据。静态退出修正已验证，移动期间失联问题仍未解决。

### 关闭神经网络的融合导航实车对照

会话 `20261221-221638-native` 使用 `semantic_mobile_compare.sh --board-quick-2m` 的 `none` 对照选项。关闭推理进程、语义桥接、语义限速建议和 RGB 预览，保留激光雷达、轮速与 IMU、320×240 注册深度、5 cm OctoMap、0.5 Hz 几何更新及 2 m 快速路线。初始旋转提前结束，实测转角 1.455 rad。两个观测点均到达，自动返航后退出码为 0，启动 ID 未变。独立雷达测得相对本轮起点的偏移 2.02 cm、航向差 1.96°，相对共同原点偏移 1.15 cm。829 帧新鲜深度均非空，`final.bt` 保存 21966 个节点。

观测和返航期间 55 个样本的可用三核 CPU 平均 54.69%、峰值 63.01%，最低可用内存 5850.44 MiB，案例进程 RSS 合计峰值 567.29 MiB。本轮为 `observed-pass`。对照同时移除了多项感知负载，无法单独归因于 EMSANet 输出拷贝。相机历史按容量淘汰旧帧，推理忙时跳过新请求，单个请求的张量拷贝量仍由 OM 输出定义决定。

### 推理主动丢帧与监控减负复测

板端移动语义桥接使用 6 帧 RGB、12 帧深度循环缓存和单模型容量为 1 的结果队列，监测与导航共享的 CPU 核。负载达到 80% 时跳过推理请求，低于 70% 后恢复。会话 `20261221-222207-native-check` 在约 127 s 时失联，最后远程记录为 7 条推理、7 次负载跳帧、CPU 59.08%、可用内存 5034.82 MiB、里程计速度为零，判为 `observed-fail`。

导航入口随后移除周期性 NPU 查询进程，统一使用既有资源采样器记录 CPU/RSS。在 `20261221-221745-native-check` 中完成 180 s 静态观察，22/22 帧成功发布、1 次负载跳帧，CPU 均值 62.64%、峰值 79.15%，最低可用内存 5048.79 MiB。保存 3588 个语义体素、3943 个 OctoMap 节点，4604 条里程计记录速度均为零，退出码为 0，判为 `observed-pass`。

实车会话 `20261221-223226-native` 完成两个观测点并执行返航，最后遥测显示距起点约 2.8 cm，7 条推理结果、26 次负载跳帧。约 156 s 时 SSH 超时，板卡随后恢复且启动 ID 从 `99f024c7-ab73-4eac-869d-cd98dd9e3332` 变为 `ca70ac12-ab99-401e-a2a3-213b887f64b8`，确认主控重启。现场报告车辆继续旋转，恢复 SSH 后手动发出 40 帧零速度命令，收到 45 帧有效反馈，停车检查通过。未生成最终地图，完整移动及返航验收为 `observed-fail`。重复 NPU 查询已从导航入口移除，静态验收通过，移动故障根因仍需确认。

### 更换数据线后的 EMSANet 实车复测

用户更换数据线并复位车辆，沿用上一轮代码及导航配置，按现场要求提前结束静态会话 `20261221-221751-native-check`（操作员停止），随后启动实车会话 `20261221-224100-native`。起点配准通过，两处观测点均到达，自动返航、地图保存、Nav2 生命周期清理和独立雷达复核全部完成。退出码为 0，板卡启动 ID `9856397c-031b-4d68-8434-2221dc97a55b` 全程一致，判为 `observed-pass`。独立雷达返航误差为 3.53 cm、航向差 -6.43°，距共同原点 5.75 cm、航向差 -1.11°，符合原对照门限。

导航期间 58 个资源样本的三核 CPU 均值 66.33%、峰值 77.03%，最低可用内存 5052.20 MiB。主动负载跳帧 36 次，发布 7/7 个推理结果，前处理、ACL 和后处理均值分别为 157.54 ms、396.22 ms 和 386.66 ms。994 帧有效深度均非空，最终 OctoMap 节点数 24746，累计语义体素数 5767。末次里程计线速度与角速度均为零。此次单轮实测通过，后续重复试验可验证故障是否稳定消失。地图文件已同步至电脑临时检查目录，SHA-256 与板端一致。

### 换回原数据线的对照

在软件 SHA-256 及导航参数一致的条件下，用户换回原数据线并复位后执行 `20261221-224744-native`。起点配准通过，两个观测点均到达。开始返航后 SSH 和 ICMP 中断，末次遥测为 136.623 s，前向速度及角速度为零，地图位姿约 (1.103, -0.424) m。最后资源样本为 CPU 58.17%、可用内存 5051.93 MiB，5 条推理结果、22 次负载跳帧。返航和最终地图保存未获确认，判为 `observed-fail`。与更换数据线后的完整成功轮次相比，该现象支持原数据线或 USB 连接相关的假设，仍需结合板卡重启证据核实。

### 新数据线再次复测

换回新数据线并重启后执行 `20261221-221800-native`，启动 ID `0ddb4365-65f6-4303-bbd8-21476e6ba504` 保持一致。软件哈希及测试参数与前两轮一致。两个观测点完成，导航程序报告返航并成功保存地图、退出码 0，末次速度为零。独立雷达实测相对本轮起点平移偏差 5.92 cm、航向差 24.82°，距共同原点 4.90 cm、航向差 27.76°。航向超出 8° 门限，批次停止。因此系统与建图稳定性为 `observed-pass`，共同原点航向验收为 `observed-fail`。

导航 CPU 均值 64.11%、峰值 77.03%，最低可用内存 5049.55 MiB，12/12 帧推理发布、21 次负载跳帧，1065 帧有效深度均非空，OctoMap 节点 25591，语义体素 8045。地图同步后的 SHA-256 与板端一致。新线、原线、新线三轮中，新线两轮均完整保存地图并正常退出，原线在返航阶段失联。实测支持数据线或 USB 连接链路影响系统稳定性的判断；原线具体电气故障未测定。

### 供电线确认与返航航向修正

用户随后确认前述更换对象为香橙派供电线。实验使用安克充电宝独立供电，两根线均为绿联产品，原故障线为 PD60，替换线为 PD100。相同软件下 PD100 首轮完整通过、PD60 返航前失联、PD100 再次运行完成并保存地图。该实测序列支持原 PD60 供电链路异常的判断。测试未测量瞬时电压、电流或 PD 协商过程，具体电气故障机制及其他同规格线材尚未验证。

PD100 第二轮的起始地图航向 36.07°、末次地图航向约 40.63°，地图到里程计的航向修正约 −21.60°，独立雷达相对起始航向偏差 24.82°。原返航航向以 SLAM 地图坐标为参考，地图修正引起实体车头偏差。修正后在起步前记录轮速与 IMU 融合的 `odom_combined` 坐标系初始方向，返航末段恢复该连续里程计方向，并检查反馈时间戳、静止状态和地图位置残差。16 项导航单元测试通过。

PD100 实车修正会话 `20261221-230044-native` 完成两个观测点、自动返航、地图保存及正常退出，退出码 0，启动 ID `0ddb4365-65f6-4303-bbd8-21476e6ba504` 未变。独立雷达测得本轮起点位移 8.03 cm、航向差 −4.87°，相对共同原点 6.76 cm、−2.65°，均符合 12 cm / 8° 门限。里程计对齐误差 3.69°，地图返航残差 4.3 cm，末次底盘反馈速度为零。该轮为 `observed-pass`。

| 模型 | 最终列示会话 | 发布帧 | CPU 均值 / 峰值 | 最低可用内存 MiB | OctoMap 节点 | 返航偏移 | 验收状态 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| ESANet | `20261221-201846-native` | 16 | 84.50% / 95.96% | 5064 | 23213 | 地图残差 3.8 cm | 任务及地图完成，早期退出异常 |
| EMSANet | `20261221-230044-native` | 11 | 66.07% / 77.02% | 5056.75 | 26656 | 雷达 8.03 cm | 完整通过 |
| DFNet | `20261221-210155-native` | 7 | 83.20% / 95.97% | 5302 | 25855 | 雷达 6.32 cm | 完整通过 |
| DROW3 | `20261221-204212-native` | 23 | 80.94% / 95.95% | 5312 | 22514 | 雷达 5.56 cm | 完整通过 |
| DR-SPAAM | `20261221-204752-native` | 18 | 85.00% / 93.84% | 5203 | 27459 | 雷达 4.99 cm | 完整通过 |
| PointNet | `20261221-205208-native` | 14 | 82.75% / 95.21% | 5312 | 25497 | 雷达 3.08 cm | 任务完成，共同原点航向超限 |
| PointNet++ | `20261221-205641-native` | 20 | 82.24% / 97.65% | 5244 | 19910 | 雷达 0.88 cm | 任务完成，共同原点航向超限 |
| FDCT | `20261221-233625-native` | 2 | 74.31% / 96.66% | 5330.66 | 25411 | 雷达 4.71 cm | 完整通过 |

EMSANet 本轮 21 次负载跳帧，11/11 帧有效推理发布，前处理、ACL、后处理均值 143.81、400.08、368.71 ms，982 帧新鲜深度全部非空，累计 8087 个语义体素。八种模型的列示会话均为 320×240、5 cm 快速路线，EMSANet 和 FDCT 使用后续航向修正及供电线优化，其他六种保留原实测版本与结果。不同轮次的自动选点、负载及图像转发配置存在差异，耗时和资源数据用于实际运行开销对照；固定场景的性能比较见下文。地图文件已同步到电脑 `tmp/case6-audit-optimization/emsanet-odom-heading-map/`，SHA-256 与板端一致。

### 更换充电宝复测

用户更换另一台充电宝（品牌型号尚未提供），继续使用 PD100 供电线与修正后的航向控制代码。会话 `20261221-221754-native` 完成两个目标、自动返航、保存地图、正常退出，启动 ID `03f680dd-a13a-4834-acd0-461360257d2a` 全程一致。运行期间 CPU 均值 65.43%、峰值 77.89%，最低可用内存 5042.34 MiB，10/10 帧推理发布、39 次负载跳帧、1203 帧新鲜深度全非空，OctoMap 节点 25749、语义体素 7803。末次底盘反馈速度为零。相对本轮起点的独立雷达偏移 7.18 cm、航向差 6.84°；相对共同原点偏移 14.18 cm、航向差 3.46°，共同原点位置超出 12 cm 门限，批次按规定停止。本轮系统稳定性、地图及相对返航验收通过，共同原点位置验收未通过。

### DFNet 与 FDCT 的透明物体静态对照

使用同一固定相机视角及透明杯、不透明参照物，板端 320×240 RGB-D、0.25 Hz 模型请求，桌面 2 cm TSDF、1 Hz 几何请求。底盘驱动未启动，连续切换 DFNet、FDCT，每种首次有效输出后测量 90 s，显示端各自重新初始化。FDCT 的 8T OM 直接从模型仓库固定 revision `23a1a859daed2b3a4f580e43a325310762c62039` 下载，文件大小 4825446 B，SHA-256 `5c2237b2ba3a6ae94ad7dc61b713e57147594b3c3bf80fa5726d20da1cb3dc99`。本轮使用板端同步源码进行作者调试实验。资源采样只读取 CPU 和内存。

| 模型 | 推理发布 | ACL 均值 ms | CPU 前处理/后处理 ms | 全核 CPU 均值 | 最低可用内存 MiB | 每帧补全预测像素均值 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| DFNet | 22/22 | 117.381 | 11.324 / 28.074 | 17.73% | 5509.78 | 0 |
| FDCT | 22/22 | 87.290 | 4.933 / 30.456 | 17.77% | 5512.05 | 53629.23 |

FDCT 每帧预测像素范围 52435–57918，显示点数上限为 4096，单独以黄色显示。大面积背景缺测也可能产生预测，因此预测覆盖数量需要结合实物深度真值评价。两轮均正常完成，启动 ID 一致。原始日志位于 `docs/evidence/8T/driver/nav/dfnet-fdct-transparent-static/`。

![DFNet 同场景透明杯静态三维图](images/r550-static-transparent-dfnet.png)

![FDCT 同场景透明杯静态三维图](images/r550-static-transparent-fdct.png)

### 八种模型可乐瓶同场景静态三维对照

用户更换透明可乐瓶，保留旁边不透明参照物，车辆保持静止。相机输入 320×240，桌面 2 cm TSDF、1 Hz 几何请求，DFNet 和 FDCT 的两个测量窗口各为 90 s，其余六种模型各为 45 s；RGB-D 与点云模型请求 0.25 Hz，两种雷达模型请求 1 Hz，显示端每轮重新初始化。原始 RGB 在八轮完成后、现场移开瓶子之前另行采集，分辨率 320×240，SHA-256 `2c99be936faa41eaaf31ee8dfbb4d39fc1acaeeed3644ed11e5bbcbdd24a6e36`。

![同场景 Astra S 原始 RGB](images/r550-static-bottle-rgb.png)

| 模型 | 发布帧 | 有效 Hz | 前处理 ms | ACL ms | 后处理 ms | 全核 CPU 均值 | 最低可用内存 MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| DFNet | 22/22 | 0.247 | 9.614 | 116.912 | 27.694 | 17.82% | 5511 |
| FDCT | 22/22 | 0.247 | 5.259 | 87.300 | 31.259 | 16.75% | 5511 |
| ESANet | 11/11 | 0.247 | 60.206 | 246.011 | 274.026 | 21.54% | 5248 |
| EMSANet | 11/11 | 0.248 | 58.600 | 267.298 | 172.136 | 21.65% | 5186 |
| DROW3 | 43/43 | 0.931 | 45.471 | 360.099 | 17.173 | 24.62% | 5501 |
| DR-SPAAM | 43/43 | 0.939 | 48.072 | 458.119 | 16.766 | 25.16% | 5412 |
| PointNet | 11/11 | 0.247 | 31.331 | 42.320 | 4.854 | 20.20% | 5517 |
| PointNet++ | 11/11 | 0.246 | 466.244 | 148.895 | 4.829 | 24.10% | 5450 |

FDCT 22 帧预测像素范围 53527–53968，均值 53789.86，每帧最多显示 4096 个预测点，最后保存显示网格状态中的预测三角面 421 个。DFNet 22 帧预测像素均为零。两者在相同真实深度缺失场景下输出覆盖有明显差异，较宽的 FDCT 深度范围以及大面积未知背景补全均会影响输出数量。未获取独立像素深度真值，无法计算透明瓶实物的 MAE。

![DFNet 可乐瓶静态三维建图](images/r550-static-bottle-dfnet.png)

![FDCT 可乐瓶静态补全](images/r550-static-bottle-fdct.png)

![ESANet 可乐瓶静态语义地图](images/r550-static-bottle-esanet.png)

![EMSANet 可乐瓶静态实例地图](images/r550-static-bottle-emsanet.png)

![DROW3 可乐瓶场景静态人员候选](images/r550-static-bottle-drow3.png)

![DR-SPAAM 可乐瓶场景静态人员候选](images/r550-static-bottle-dr-spaam.png)

![PointNet 可乐瓶场景静态点云分割](images/r550-static-bottle-pointnet.png)

![PointNet++ 可乐瓶场景静态点云分割](images/r550-static-bottle-pointnet2.png)

雷达候选轮廓和点云类别属于模型输出，含潜在误识别；所有模型共享真实 RGB-D 表面，截图采集时的融合帧数有所差异。八轮有效发布、采样结束和进程清理通过，板卡启动 ID 一致。板端原始记录分别位于 `docs/evidence/8T/driver/nav/dfnet-fdct-bottle-static/` 和 `docs/evidence/8T/driver/nav/bottle-six-static/`。

按相同输入任务比较，FDCT 的 ACL 延迟比 DFNet 降低 25.3%，且静态全核 CPU 均值低 1.07 个百分点，适合透明物体补全演示；DFNet 在共同 TransCG 协议下的 MAE 更低。EMSANet 比 ESANet 的 ACL 延迟高 8.7%，同时可输出实例信息，本次后处理时间低 37.2%，整体开销仍取决于场景与后处理算法。DR-SPAAM 较 DROW3 多出时序和注意力处理，ACL 延迟高 27.2%，适用于连续雷达观测。PointNet++ 的局部邻域构造使前处理时间约为 PointNet 的 14.9 倍，因此高频教学演示优先 PointNet，PointNet++ 适合关键帧对照。默认移动演示每次仅启用一种模型，保留导航负载自适应与几何独立更新。

动态清理的实物移除证据与此前七模型共享几何回放结论见本文件早期对应章节。FDCT 复用实测深度清理和独立预测层更新，新增的静态及移动会话均正常结束；尚无 FDCT 独立实物移除计时和透明瓶深度真值测试。

### FDCT 的 2 米融合导航与自动返航

移除瓶子并复位小车后，采用 320×240 RGB-D、5 cm OctoMap、0.5 Hz 几何更新、0.125 Hz 模型请求和 2 m 快速路线，执行 `semantic_mobile_compare.sh --board-quick-2m` 的 FDCT 对照。会话 `20261221-233625-native` 起点配准通过，两个观测点均到达，返航后地图保存，原生程序及对照脚本退出码均为 0。板卡启动 ID `03f680dd-a13a-4834-acd0-461360257d2a` 全程一致。独立雷达本轮返航偏移 4.71 cm、航向差 −2.99°，共同原点偏移 3.26 cm、航向差 3.09°，均通过门限，末次前向速度与角速度均为零。

| 指标 | FDCT |
| --- | ---: |
| 观测与返航三核 CPU 均值/峰值 | 74.31% / 96.66% |
| 最低可用内存 | 5330.66 MiB |
| 有效发布/执行尝试 | 2/3 |
| 主动负载跳帧 | 52 |
| 前处理/ACL/后处理均值 | 30.26 / 92.65 / 70.00 ms |
| 预测像素数（两帧） | 53512 / 55616 |
| 新鲜非空深度 | 1022/1022 |
| 最终 OctoMap 节点 | 25411 |
| 累计实测与辅助语义体素 | 2143 |

另一次请求因场景缺少 0.3–1.5 m 有效测量而拒绝。RViz2 转发在移动会话中分段启用，增加 CPU 负载，实际输出频率低于固定请求率。预测补全点的显示预算为每帧 4096 个，几何占据及避障仍采用实测深度。最终文件已同步至本机临时检查目录，SHA-256 与板端一致。完整实车任务验收为 `observed-pass`。

![FDCT 5 cm 板端三维建图与实时 RGB](images/r550-board-semantic-5cm-fdct.png)
