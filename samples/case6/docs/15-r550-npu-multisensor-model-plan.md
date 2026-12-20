# R550 多传感器神经网络模型选型与 Ascend 310B 移植方案

## 项目目标与硬件边界

案例 6 已使用 M10P、Astra S、轮式里程计和 IMU 运行 ROS 2 Humble、SLAM Toolbox、Nav2 与 OctoMap。现有建图与路径规划主要消耗 CPU，本阶段使用 Ascend 310B NPU 提供 RGB-D 语义感知、深度补全、二维激光雷达行人识别和三维点云语义理解能力，使传统几何地图扩展为可以区分物体类别的地图。

目标为 Orange Pi AIpro 8T（Ascend310B4），保留当前 CANN、驱动、固件和 `ascend` conda 环境。板端 ROS 2 使用系统 Python，PyACL 使用已有 conda Python，两者在独立进程中运行。20T 的 Ascend310B1 可以在后续独立验证。本方案只完成模型资料调研、选型和移植计划，尚未取得任何候选模型的 310B 转换、推理精度、性能或实车验证结果，全部模型的 310B 支持状态为 `untested`。

| 当前硬件 | 可用数据 | 与神经网络模型的匹配 |
| --- | --- | --- |
| M10P 二维激光雷达 | `/scan`，360° 平面距离序列，扫描面离地 220 mm | DROW3、DR-SPAAM 等二维距离序列检测模型 |
| Orbbec Astra S | 同步 RGB、深度及相机内参，支持 640×480，现有融合导航使用 320×240 | ESANet、DFNet、EMSANet |
| Astra S 派生点云 | `PointCloud2`，当前导航点云为 80×60 | PointNet 室内场景点分类模型；可离线提取高密度点云作精度对照 |
| 底盘里程计、IMU、SLAM | `map → odom_combined → base_footprint` 与传感器安装 TF | 将模型输出关联至机器人和地图坐标系，支持语义建图及动态目标标记 |

M10P 每帧只有一个水平扫描平面。PointPillars、SECOND 等面向多线三维激光雷达的自动驾驶网络，其数据分布与当前 M10P 不同。本轮重点选择室内 RGB-D 网络、二维雷达行人检测网络和可接收 Astra S 三维点云的模型。

## GitHub 仓库、Star 数与选型

以下信息于 2026-12-19 20:49（UTC+8）查询。Star 数取 GitHub API `stargazers_count` 或仓库页面内嵌的 `stargazerCount`，为查询时的精确计数，可能随时间变化。各源码提交通过 `git ls-remote <repo> HEAD` 核对。代码许可来自仓库自身 LICENSE 或 API 标识，仍需分别复核模型权重、训练数据集以及课程分发条件。Star 数反映社区关注度，模型适配性最终必须由输入合同、转换和板端测试决定。

| 优先级 | 模型 | GitHub 仓库 | Star | 代码许可 | 证据与初步选型理由 |
| --- | --- | --- | ---: | --- | --- |
| P1 | ESANet-R34-NBt1D | [TUI-NICR/ESANet](https://github.com/TUI-NICR/ESANet) | 285 | Apache-2.0 | 官方室内 RGB-D 语义分割，提供模型权重及 ONNX 导出入口，优先作为 NPU 语义地图主模型 |
| P2 | DFNet | [Galaxies99/TransCG](https://github.com/Galaxies99/TransCG) | 124 | CC BY-NC-SA 4.0（仓库 LICENSE） | 针对透明和不透明物体的深度补全，网络以卷积为主，源码和修订权重已公布，教学及分发使用范围交由人工审核 |
| P3 | DROW3 | [RWTHVision/2D_lidar_person_detection](https://github.com/RWTHVision/2D_lidar_person_detection) | 224 | GPL-3.0 | 二维激光点序列行人检测，共享仓库含两种行人检测模型，先评估单帧结构 |
| P4 | DR-SPAAM | [RWTHVision/2D_lidar_person_detection](https://github.com/RWTHVision/2D_lidar_person_detection) | 224（同一仓库） | GPL-3.0 | 引入跨帧关联和时序记忆，测试动态行人区域识别 |
| P5 | PointNet / PointNet++ | [yanx27/Pointnet_Pointnet2_pytorch](https://github.com/yanx27/Pointnet_Pointnet2_pytorch) | 4981 | MIT | PyTorch 实现，S3DIS 室内三维语义分割存在预训练权重；优先 PointNet，PointNet++ 作为后续精度对照 |
| P6 | EMSANet-R34-NBt1D | [TUI-NICR/EMSANet](https://github.com/TUI-NICR/EMSANet) | 71 | Apache-2.0 | ESANet 的多任务扩展，有语义、实例、场景和朝向预测能力及 ONNX 路径，放在单任务基线之后测试 |

历史 DR-SPAAM 独立仓库 [RWTHVision/DR-SPAAM-Detector](https://github.com/RWTHVision/DR-SPAAM-Detector) 查询时 93 Star，GPL-3.0。其 README 指向新版合并仓库，后续移植使用上表同一代码基线，避免将两个仓库的 Star 或测试结果合并。附加的 [HexboxRC/scan_detection_fusion](https://github.com/HexboxRC/scan_detection_fusion) 有 5 Star，代码许可 Apache-2.0，提供基于二维检测、平面雷达与 TF 的 ROS 2 几何关联；其目标发行版为 Jazzy，Humble 移植待验收，仅作为后期融合后处理参考。

### 固定源码版本和模型获取入口

| 源码 | 本次选型固定提交 | 权重与数据指引 |
| --- | --- | --- |
| [ESANet](https://github.com/TUI-NICR/ESANet/tree/820c5bb633e49e69dcd075d4330165bb540a0cc9) | `820c5bb633e49e69dcd075d4330165bb540a0cc9` | 官方 README 的 Pretrained models（NYUv2、SUNRGB-D），导出器 `model_to_onnx.py`；模型权重下载链接位于官方仓库 |
| [TransCG](https://github.com/Galaxies99/TransCG/tree/135f9e0ad20592cb40b288c152aff5eda033a765) | `135f9e0ad20592cb40b288c152aff5eda033a765` | README Quick Start 修订权重，官方 Google Drive / 百度网盘；配置 `configs/inference.yaml` 和 `models/DFNet.py` |
| [二维雷达行人检测](https://github.com/RWTHVision/2D_lidar_person_detection/tree/d12e90225d52ba6c85d20061f1e7286d6a64aade) | `d12e90225d52ba6c85d20061f1e7286d6a64aade` | README 中 DROW、JRDB 对应权重，优先固定 360° JRDB 模型；需记录不同训练模型的文件对应关系 |
| [历史 DR-SPAAM](https://github.com/RWTHVision/DR-SPAAM-Detector/tree/e5a5f73f69523b90829be06a2558b597c2934f9f) | `e5a5f73f69523b90829be06a2558b597c2934f9f` | 原始论文复现参考 |
| [PointNet / PointNet++](https://github.com/yanx27/Pointnet_Pointnet2_pytorch/tree/eb64fe0b4c24055559cea26299cb485dcb43d8dd) | `eb64fe0b4c24055559cea26299cb485dcb43d8dd` | Semantic Segmentation (S3DIS) 的 PointNet 与 PointNet2 权重，选择对应模型代码及数据口径 |
| [EMSANet](https://github.com/TUI-NICR/EMSANet/tree/9e739fd9abf445349028bb8e812d367362413bec) | `9e739fd9abf445349028bb8e812d367362413bec` | Results & Weights 部分的 NYUv2、SUNRGB-D 多任务权重及 ONNX 导出代码 |
| [几何后处理参考](https://github.com/HexboxRC/scan_detection_fusion/tree/0d7de316f49db2ee76e43866b3f07f1aba51444b) | `0d7de316f49db2ee76e43866b3f07f1aba51444b` | 几何融合参考代码，无神经网络权重 |

所有权重尚未下载并进行 SHA-256 校验。人工审核通过后逐个取得真实权重，记录文件字节数、SHA-256、上游下载地址、对应固定 Git 提交、模型训练数据、权重许可及输入输出。发布复现时，仅在许可允许且来源完整的情况下将资产发布至固定的 Hugging Face revision，并按仓库既有下载流程使用 `hf-mirror.com`。上游只提供网盘的研究权重先按研究/离线资产记录，不能把网盘中的未知文件或未经校验的复制当作发布证据。联合修改 GPL 代码及 DFNet 研究资产的使用、课程发布和再分发条件均以人工许可审核为准。

## 模型原理与单模型移植设计

### ESANet：RGB-D 室内语义分割

ESANet 对 RGB 外观信息与深度几何信息进行双编码器特征提取，在编码过程中融合深度特征，并通过上下文聚合和上采样解码器生成逐像素类别分数。像素分类可表示为 $c(u,v)=\arg\max_k z_k(u,v)$。经校准的深度像素反投影至三维后，类别信息随点进入 `map` 坐标系，可赋予墙壁、地板、家具等物体语义。

**首选权重**为官方 ESANet-R34-NBt1D NYUv2 室内模型，再单独测试 SUNRGB-D 模型。两个数据集的类别数、RGB/深度归一化、有效深度编码和标签索引必须与各自权重一致。[ESANet 论文](https://arxiv.org/abs/2011.06961) 与 [官方导出代码](https://github.com/TUI-NICR/ESANet/blob/820c5bb633e49e69dcd075d4330165bb540a0cc9/model_to_onnx.py)提供模型依据。

| 项目 | 初步移植方法 |
| --- | --- |
| 输入 | 双输入 `rgb`、`depth`，分别为 `[1,3,H,W]` 和 `[1,1,H,W]`，使用官方预处理；首个固定 shape 候选 480×640，再评估 240×320 |
| 输出 | 官方导出名称 `output`，检查是否为类别 logits，确认类别轴及空间尺寸后解码 |
| 导出 | 从固定提交加载对应权重，调用 `model_to_onnx.py`；显式传入 `--last_ckpt`，防止使用随机权重；官方默认 opset 11，若经 ATC 支持情况调整则保留对照记录 |
| 转换关注 | 学习式上采样、分支融合、上下文池化、Resize、固定 shape，与 ATC 算子支持进一步核对 |
| 验收 | 官方样例及真实 Astra S 配对帧，先比较原模型、ONNX、OM 数值一致性，再测像素准确率、mIoU、端到端延迟和已知场景语义投影 |

ESANet 需要重新启用导航时默认关闭的 RGB 数据源，先在车体静止下核对 RGB 与深度同步、分辨率、内参/外参和 RGB-Depth 对齐。当前相机预览默认 `depth_align: false`，后续要读取真实标定及驱动可用模式，采用正确配准而不是将两张同尺寸图片直接视为对齐。像素到三维投影的输入深度保留测量有效性和单位。

### DFNet：深度补全与图像质量增强

DFNet 是 TransCG 提出的 RGB-D 深度补全网络。其 U-Net 型结构使用密集卷积块、多尺度深度信息和学习式上采样产生修正深度，尤其针对透明物体造成的深度缺失。输出深度可以用于带增强深度的辅助点云和电脑/板端三维地图研究。官方修订检查点约 5.2 MB（上游文档记录）；当前默认推理配置使用 320×240 输入，采用两个输入在模型内部合并通道。[TransCG 论文](https://arxiv.org/abs/2202.08471)、[DFNet 说明](https://github.com/Galaxies99/TransCG/blob/135f9e0ad20592cb40b288c152aff5eda033a765/assets/docs/DFNet.md)。

| 项目 | 初步移植方法 |
| --- | --- |
| 输入 | `[1,3,240,320]` RGB 和 `[1,1,240,320]` 深度，以 `configs/inference.yaml`、`inference.py` 的缩放与有效范围为准 |
| 输出 | 修正深度张量，通过实际代码核对形状、归一化及单位；输出阶段统一转换为米供三维投影 |
| 导出 | 在隔离控制端环境加载官方修订 checkpoint；写薄的 `forward(rgb, depth)` 固定 shape 导出封装，使用当前模型原有上采样行为 |
| 转换关注 | 通道拼接、密集卷积、上采样/DUC（若实际导出为 DepthToSpace 或其他算子，以 ONNX 图为准）；验证不同深度输入范围 |
| 验收 | 对官方深度数据和自采实物距离计算 MAE、RMSE、有效点比例、墙及箱体边缘偏差，重点观察产生的新深度与真实障碍的差异 |

官方默认深度范围针对近距离操作场景，其中 `depth_min=0.3`、`depth_max=1.0`、`depth_norm=1.0`，迁移时不能直接声称可覆盖 R550 整个导航距离。后续单独比较原始有效点和模型补全点，在模型的实际适用距离内观察补空效果。原始雷达和深度观测继续负责 Nav2 的几何碰撞检查，初期只发布辅助深度 `/perception/depth_completed` 和可视化点云。对低置信度补全与透明目标使用单独标记，必须通过实际障碍验证，才考虑增添辅助障碍层；网络预测不得清除已有真实测量的占用格。

### DROW3：二维激光雷达行人检测

DROW3 将二维距离扫描切分为以各束为中心的局部距离窗口，提取局部卷积特征，输出候选行人置信度以及相对参考激光点的二维中心偏移，经坐标变换和候选合并得到行人中心。它与 M10P 的二维平面扫描形式直接相关，亦可覆盖前向相机之外的方位。

| 项目 | 初步移植方法 |
| --- | --- |
| 输入 | `sensor_msgs/LaserScan` 的距离、angle_min、angle_increment、range_min/max 等元数据；上游 360° 示例采用 1091 点，M10P 历史观测 1667 束 |
| 预处理 | 从实际角度栅格重采样至选定训练模型对应的角度范围和采样间隔，保留无效距离掩码、360° 边界及角度方向；复用官方 cutout 处理，固定扫描/窗口张量 shape |
| 输出 | 局部置信度和二维中心回归；候选合并及坐标变换在现有 ROS 2 适配器执行；维度与实际 checkpoint 及 ONNX 合同核对 |
| 导出 | 使用合并仓库的 `Detector` 和实际网络 forward，预/后处理留在适配器；先导出 DROW3 模型核心，不把 Python 可变数量候选合并强行编码为动态模型 |
| 验收 | 官方 JRDB 360° 权重及公开样本先复现，然后验证 M10P 真实扫描的站立/移动目标，记录 AP、召回、误报、中心定位误差及持续检测更新率 |

来源：[二维雷达检测源码与模型](https://github.com/RWTHVision/2D_lidar_person_detection/tree/d12e90225d52ba6c85d20061f1e7286d6a64aade)。M10P 扫描高度 220 mm 与上游踝部/膝部类型有一定匹配，但实际安装、束密度与训练环境存在域差异，必须重新评估。初期使用 RViz2 的独立行人标记，不直接驱动小车。复用二维雷达原有 `/scan`，不重复启动激光驱动。

### DR-SPAAM：基于连续扫描的人体检测与关联

DR-SPAAM 在类似 DROW 的局部扫描特征基础上，以空间注意力和递归记忆融合连续观测，增强对不同帧行人的识别和位置估计，还可形成简单相邻帧轨迹。对于自主探索中有行人经过的场景，可以在后续将检测结果与 RGB-D 语义结果关联。[原始论文](https://arxiv.org/abs/2004.14079)、[合并源码](https://github.com/RWTHVision/2D_lidar_person_detection)。

移植从已验证的 DROW3 适配器出发，复用固定角度采样、cutout 和后处理。首先检查时序模块、空间邻域聚合、索引/注意力算子的静态形状及 ATC 支持情况。若原模型内部保持 Python 状态，将状态显式化为固定尺寸的张量输入/输出，按同一扫描序列逐帧回送，重启、断流、时间倒退或更改源时重置状态。禁止通过每帧重新初始化状态来声称复现原模型的时序效果。

除逐帧检测 AP、召回和位置误差外，记录目标穿越视场、遮挡后重现、扫描断流与重启时的连续性指标。先对比软件参考模型与 OM 的同序列输出，再独立验证真实环境的动态感知，最后才接入符合 Nav2 生命周期的动态障碍表示。

### PointNet：Astra S 三维点云上的语义分割

PointNet 使用共享的逐点特征提取器和对称池化，将点顺序无关的特征聚合为全局表达，再与逐点局部表达结合得到点级语义分类。可表示为 $g=\max_i h(p_i)$，点分割头利用局部特征与 $g$ 获得类别。PointNet++ 进一步引入分层局部邻域采样和集合抽象，可提高空间局部结构表达能力，但移植算子和邻域预处理更复杂。[PointNet 论文](https://arxiv.org/abs/1612.00593)、[PyTorch 实现及 S3DIS 权重](https://github.com/yanx27/Pointnet_Pointnet2_pytorch/tree/eb64fe0b4c24055559cea26299cb485dcb43d8dd)。

首选 S3DIS 语义分割的 PointNet checkpoint，避免使用 ModelNet40 分类权重执行室内点分类。先核对上游语义分割模型的点数、通道和规范化方式，典型输入候选 `[1,9,4096]` 含 XYZ、颜色、场景坐标归一化特征，由实际权重代码确认。Astra S 现有 80×60 XYZ 预览不含完整 S3DIS 模型要求的 RGB 与全局特征，需使用对齐 RGB-D 和对应位姿构造符合训练合同的点云。一帧不足 4096 个有效点时按官方采样策略处理，不把无效深度设成真实障碍点。

输出点类别应按采样索引映射到原始点和地图坐标。PointNet 主网络先做固定 shape 的 ONNX/OM 导出，核对变换网络、矩阵乘法、共享卷积和对称 ReduceMax。PointNet++ 的最远点采样、Ball Query、Gather 等操作在基线通过后逐项分析算子兼容性，可将几何邻域预处理保留在 CPU 并将神经网络部分部署 NPU。官方昇腾社区已有 [PointNet 模型的 Ascend310P3 转换记录](https://gitee.com/ascend/ModelZoo-PyTorch/pulls/2639)，该记录为不同 SoC 和分类任务的可行性参考，不能代替 310B4 上的 S3DIS 语义分割验证。

验收采用上游 S3DIS 独立测试域，记录点分类准确率和类平均 IoU，随后用真实室内点云标注对照及地图语义覆盖检查实际效果。

### EMSANet：多任务室内语义、实例与场景理解

EMSANet 扩展 ESANet 双模态特征编码，支持像素语义分类、实例中心/偏移、物体朝向估计和场景分类，并可进行全景分割。可在语义地图基础上进一步区分同类的不同物体实例，为长期室内场景理解提供数据。[官方源码和预训练权重](https://github.com/TUI-NICR/EMSANet/tree/9e739fd9abf445349028bb8e812d367362413bec)。

优先固定 NYUv2 官方多任务 checkpoint，输入 RGB-D、正常配准以及固定 shape 与 ESANet 基线保持可比较。先明确多输出名称、类型及形状，只导出可部署的网络张量输出，实例聚合、朝向和全景后处理按上游算法在宿主进程完成。不能将仅导出语义头的结果写成本模型多任务完整通过。分别报告语义 mIoU、实例/全景 PQ、场景分类准确率和朝向角误差，再评估多任务 NPU 推理的 CPU、内存、预处理和后处理耗时。

## Ascend 310B 通用迁移路径

### 环境与资产管理

模型导出、依赖旧版本 PyTorch 的源码分析以及软件参考推理在电脑隔离的项目专用环境中进行，必要时复用现有 WSL/Docker。新版 ESANet 和 EMSANet 上游依赖的 Python/PyTorch 版本与板端现有 `ascend` 环境不同，控制端环境按各仓库固定版本准备。CANN 的 ATC、PyACL、实际 OM 加载和 NPU 性能检查仅在目标开发板完成。此过程不要求更换板端 PyTorch、conda、CANN、ROS 或运行固件。

沿用仓库统一模型目录，新增候选资产清单时核实来源、固定版本和许可。当前 `models/manifest.json` 包含已经发布的 ResNet18 模型；在六个候选模型尚未确认授权、真实权重和哈希之前不修改运行时发布清单。人工选型后新增候选模型目录或清单，采用可追溯的描述性模型 ID，保持现有下载脚本、视觉程序和 Nav2 入口兼容。

| 路径 | 计划归属 |
| --- | --- |
| `samples/case6/models/checkpoints/` | 审核通过并核对哈希的上游权重，文件忽略 Git |
| `samples/case6/models/onnx/` | 按候选模型、任务、shape 实际导出的模型，记录 opset、输入输出与 SHA-256 |
| `samples/case6/models/om/8T/` | 8T 目标 `Ascend310B4` 实际转换的 OM，20T 独立保存 |
| `samples/case6/models/manifest.json` | 通过发布审核的模型元数据，保留现有 ResNet18 资产 |
| `samples/case6/vision/` | 复用视觉感知目录，新增可测试的模型适配、预处理、后处理、推理进程代码 |
| `samples/case6/ros2/src/ascend_r550_navigation/` | 保留原生导航入口，通过现有 ROS 2 图增加只读感知发布/订阅，适配器须独立于底盘速度链 |
| `samples/case6/docs/evidence/8T/npu/` | 每个型号、模型、输入尺寸和运行会话的原始日志、计数及测量 |
| `samples/case6/docs/` | 归档经审核的结果摘要、问题台账和复现指引 |

### 目标板环境核对

首次测试一个候选模型时复核实际板型和 CANN 版本。在板端执行已有环境的查询即可，执行 ATC 前停止相机、导航等重负载或确认其已释放资源，单任务转换；之后逐步恢复。若运行导航正在使用模型以外的传感器，不抢占其设备。

```bash
cd ~/Ascend310B/samples/case6
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python -c 'import sys, numpy, acl; print(sys.version); print(numpy.__version__); print(acl.__file__)'
npu-smi info
atc --version
```

实际命令以已安装工具链为准，核对 CANN、驱动、Python 3.9.25、环境名称及 ABI。若查询失败，先判断现有 CANN 或启动环境的具体故障，不在本任务中自动升级工具链。

### ONNX 导出与 ATC 编译

按各模型真实输入输出选择 batch 1 固定 shape，导出验证过程同时记录原始模型的训练数据、处理单元、归一化、输入输出名称、dtype、shape、opset、算子列表及软件参考输出。使用 ONNX checker 和参考推理对比，避免随机权重、训练模式、缺失输入、固定尺寸错误或后处理错配导致伪通过。

以下命令为 **ESANet 双输入示例模板**，假设未来已通过参考模型验证并生成该名称的固定 640×480 ONNX。输入名称来自官方导出器，尺寸需与导出模型实际合同一致。其余模型根据各自输入张量替换对应内容，禁止把该示例直接套给 DROW3、PointNet 等模型。

```bash
# 在已激活 CANN 与 ascend 的 8T 板端 case6 目录执行
mkdir -p models/om/8T docs/evidence/8T/npu/esanet
atc --framework=5 \
  --model=models/onnx/esanet_nyuv2_480x640.onnx \
  --output=models/om/8T/esanet_nyuv2_480x640 \
  --input_format=NCHW \
  --input_shape='rgb:1,3,480,640;depth:1,1,480,640' \
  --soc_version=Ascend310B4 \
  > docs/evidence/8T/npu/esanet/atc.log 2>&1
```

成功后保留 ATC 退出码、模型文件大小、SHA-256、参数和日志。若发生算子不支持，先识别实际失败类型及节点，再通过静态 shape、等价标准 ONNX 算子、子图拆分或候选模型结构简化解决，变换后重新做精度比对。需要修改模型结构时记录原始和改写版本，不能以另一型号或软件参考推理成功作为 310B4 原网络通过的依据。相关命令参考[华为 CANN 8.0 开发指南](https://www.hiascend.com/doc_center/source/en/canncommercial/800/appdevg/aclcppdevg/aclcppdevg_000027.html)。

### PyACL 推理接口与 ROS 2 进程隔离

当前 [`vision/scene_classifier.py`](../vision/scene_classifier.py) 已管理 CANN `acl.init`、设备、Context、Stream、OM 加载、模型描述和输入输出缓冲资源，其 `AscendModel` 针对 ResNet18 单输入单输出。新模型可复用设备和清理生命周期的实现思路；多输入、多输出须依据 OM 描述查询和实际合同建立缓冲，不能直接套用现有 ResNet18 形状或分类后处理。

| 模块 | 责任 |
| --- | --- |
| 系统 ROS 2 进程 | 接收已存在的相机/雷达话题、同步消息、查询 TF、完成必要几何预/后处理，并发布标准感知消息 |
| `ascend` Python NPU 推理进程 | 初始化 PyACL、加载目标 OM、维护模型输入输出及设备缓冲，执行 NPU 推理并返回带帧标识的张量结果 |
| 进程通信 | 优先复用现有项目的跨进程接口；固定数据合同，采用容量有界的本地队列或共享内存，保留时间戳、frame_id、输入形状和错误状态 |
| ROS 2 语义融合 | 依据内参、外参和相应时刻 TF 将点、图像分割和行人结果转换至地图，发布供 RViz2 和后续导航验证的数据 |

推理进程复用设备上下文与缓冲，避免每一帧重新加载模型。优先逐个模型独立运行，确认资源释放和单模型推理性能之后再测试并行/串行多模型调度。输入过期、NPU 失败或进程退出应明确记录错误状态，失效语义信息由下游丢弃；不自动启用 CPU 推理替代 NPU 实测。CPU 参考推理只用于离线数值比对，不能作为 NPU 验收依据。

## ROS 2 与语义导航架构

```mermaid
flowchart LR
    R["M10P /scan"] --> L["DROW3 / DR-SPAAM NPU"]
    R --> SLAM["SLAM Toolbox"]
    D["Astra S RGB-D"] --> S["ESANet / EMSANet NPU"]
    D --> F["DFNet NPU"]
    D --> P["三维点云 → PointNet NPU"]
    O["EKF / IMU / 里程计"] --> SLAM
    SLAM --> MAP["定位与几何地图"]
    MAP --> NAV["Nav2、explore_lite 与原生避障"]
    S --> SEM["语义空间关联与地图"]
    F --> SEM
    P --> SEM
    L --> SEM
    MAP --> SEM
    SEM --> RVIZ["已有 Docker RViz2"]
    SEM -->|"独立验证后辅助障碍观测"| NAV
```

以下话题为待实现的接口命名建议，以实际类型和运行入口验收后固化。

| 输出话题 | 数据类型建议 | 语义 |
| --- | --- | --- |
| `/perception/semantic_mask` | `sensor_msgs/Image` | 逐像素类别索引、原始时间和 frame_id |
| `/perception/semantic_points` | `sensor_msgs/PointCloud2` | 带类别和置信度的三维点云 |
| `/perception/depth_completed` | `sensor_msgs/Image` | 深度补全结果及对应有效性信息 |
| `/perception/lidar_persons` | `vision_msgs/Detection2DArray` 或显式二维距离坐标的自定义消息；RViz 可用 `MarkerArray` | 行人检测位置、类别、置信度与有效时刻；地图坐标与像素坐标需明确区分 |
| `/perception/semantic_markers` | `visualization_msgs/MarkerArray` | 地图坐标下的物体与动态行人视图 |
| `/perception/diagnostics` | `diagnostic_msgs/DiagnosticArray` | 模型 ID、推理状态、输入年龄、延迟、丢帧和实际 backend |

RGB-D 语义信息可借助相机内参实现点投影并关联 SLAM 地图。雷达行人检测输出以雷达平面坐标为来源，经过同一时间 TF 转为 `map` 或局部代价地图坐标。先分别验证，再测试颜色、深度与雷达的空间关联。参考 [`scan_detection_fusion`](https://github.com/HexboxRC/scan_detection_fusion) 的关联方式，当前为 ROS 2 Jazzy 目标，Humble 的接口适配需实际验证；其几何后处理不属于 NPU 推理模型。

首轮使用原有 [RViz2 统一入口](12-r550-sensor-model-and-rviz.md)，追加语义点云和标记等显示项时在当前 `live.rviz` 配置中维护，不重复创建显示系统。原有 SLAM、Nav2、OctoMap 和 Collision Monitor 作为稳定几何导航路径继续工作。完成盲区、门槛、箱体和动态人群感知验证之后，才研究独立的语义障碍层或行人代价层，不能使用未验证预测替换现有传感器的真实占用观测或清除动态障碍。

按照[数据链路选定结论](14-r550-hybrid-3d-mapping-optimization.md#教学数据链路的最终选择)，教学使用板端单一三维地图，5 cm 为自主导航实测基线，2.5 cm 为已完成静止对照的精细建图配置。NPU 模型在昇腾 310B 推理，后续在板端地图中加入语义点云或标记，电脑复用现有 RViz2 订阅显示，几何导航与三维建图均由板端独立运行。

## 分阶段调试与验收计划

### 模型逐一部署顺序

每一轮从单个候选权重开始，不同时部署六个模型。下一轮保留前一轮已通过的源码、OM、配置和结果证据，实际并行组合在单模型验证完成后单独执行。

| 轮次 | 模型 | 核心交付与实验目标 |
| --- | --- | --- |
| 1 | ESANet | 双输入 OM 转换，实际 RGB-D 语义分割，带语义颜色的三维点云，优先建立 NPU 推理及 ROS 2 通用接口 |
| 2 | DFNet | 深度补全 OM；实测场景的深度误差、有效点变化和增强点云，授权审核通过后测试 |
| 3 | DROW3 | 360° M10P 行人检测 OM；单帧实际雷达扫描和检测中心映射 |
| 4 | DR-SPAAM | 连续扫描状态式 OM，比较 DROW3 与时序增强的检测性能及延迟 |
| 5 | PointNet | 真实 RGB-D 派生点云语义分割 OM，比较二维语义投影与三维点云语义；PointNet++ 可额外开展对照 |
| 6 | EMSANet | 多输出 OM 或通过明确合同拆分的模型，逐任务验收；对照 ESANet 的准确性及资源差异 |

### 单模型阶段验收

| 阶段 | 工作内容 | 验收证据 |
| --- | --- | --- |
| A：选型及来源审查 | 人工确认优先级、代码许可、权重许可、任务适用性；固定 commit 和权重来源 | 元数据、真实文件大小、SHA-256、输入输出、来源及授权记录 |
| B：控制端参考推理 | 使用单模型隔离环境复现上游官方样例和一批可记录的自采数据 | 原模型输出、预处理及后处理、数据样例、版本、评价指标（软件参考） |
| C：ONNX 导出 | 固定 shape 和输入输出，检查权重及网络图 | checker 通过；对照软件参考输出、算子列表和误差，完成 ONNX 合同 |
| D：8T ATC 编译 | 使用现有 CANN，串行转换 `Ascend310B4` | ATC 返回码、日志、OM 尺寸、SHA-256、模型输入输出描述，任何失败记录实际算子及原因 |
| E：真实 NPU 单次及批次推理 | 激活现有 `ascend`、加载 OM、执行代表性输入 | 实际设备/context、backend 路径、非空有效推理输出、软件参考数值误差、NPU 资源或执行分析证据 |
| F：模型质量与性能 | 分开执行样例精度、任务数据集评价以及性能重复测试 | 对应任务指标、样本数量、数据域、平均/P95 延迟、吞吐及 CPU/NPU/内存，记录预处理和后处理 |
| G：静止 ROS 2 联调 | 板端维持停驱，单个模型订阅当前传感器，发布语义、深度、行人或点云 | 话题类型、频率、时间戳/TF、RViz 显示及资源占用；验证任务输出符合模型合同 |
| H：连续导航结合 | 在已经验证的几何导航基础上，逐个启用语义观察与地图标记，再评估可用辅助障碍信息 | 同一场景的导航/建图对照、真实障碍与动态目标结果、串口/TF/控制周期、完整返航与地图保存 |

模型精度测试以真实样本和公开数据集的独立验证场景执行；ONNX/OM 数值一致性测试与任务指标分开记录。性能测试可从 batch 1、预热 20 次、正式 200 次 × 3 组开始，根据运行负载和采集数量调整；逐模型报告推理平均值、P50/P95、最大值、总输入转发与推理耗时、板端 CPU/NPU、内存，以及消息端到端频率。随后在连续融合导航场景中采样至少 60 秒，观察与现有纯几何导航基线的资源和控制连续性差异。上述采样数量用于形成可比较基线，具体性能目标基于实际应用及首轮测量确定。

NPU 可用性必须由实际 `acl.mdl.execute` 的成功返回、Ascend 设备及对应进程证据、模型输出和必要时 `msprof` 的 AI Core 执行记录支持。不能以 CANN 导入成功、OM 文件存在或 CPU 软件预测代替真实 NPU 推理证据。若出现 ATC 转换、算子不支持、数值偏差或内存异常，在 [问题台账](10-troubleshooting.md) 中记录准确层级和复现实验，优先保留现有工具链并进行模型静态化、等价算子或轻量替代选型。

## 选型人工审核与后续教材

| 审核问题 | 待决定 |
| --- | --- |
| 核心教学模型 | ESANet 是否作为第一阶段语义地图主体 |
| 透明物体/缺失深度研究 | DFNet 及相关数据和权重的非商业、再分发条件是否满足本教程的用途 |
| 二维雷达动态感知 | DROW3、DR-SPAAM 代码 GPL-3.0 以及各权重许可的复用和发布方式 |
| 三维语义辅助 | 是否先测试较易静态导出的 PointNet，再增加复杂的局部邻域模型 |
| 多任务扩展 | EMSANet 是否在单任务语义分割通过后测试 |
| 来源与发布 | 各候选实际授权、固定权重文件及 SHA-256、公开发布渠道或仅离线实验范围 |

人工审核后按轮次从 A 阶段开始执行，逐个固定资产、完成 NPU 编译推理和客观质量比较。本设计尚未实测新增模型，不将源码 Star 数、上游研究报告或其他 SoC 的成功当作本案例 310B 实测结果。课程正文待各模型的转换、感知和融合导航验证后，挑选有代表性的网络结构、推理效果、NPU 实际延迟和三维语义地图结果进行教学编写。
