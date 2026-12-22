# R550 多传感器神经网络模型选型与 Ascend 310B 移植方案

## 项目目标与硬件边界

模型移植后的整车部署、语义点云、静态实物建模、人员运动轨迹和动态导航验收方案见 [文档 22：R550 智能小车多传感器语义建图与动态目标跟踪部署方案](22-r550-semantic-mapping-and-dynamic-tracking.md)。

案例 6 已使用 M10P、Astra S、轮式里程计和 IMU 运行 ROS 2 Humble、SLAM Toolbox、Nav2 与 OctoMap。现有建图与路径规划主要消耗 CPU，本阶段使用 Ascend 310B NPU 提供 RGB-D 语义感知、深度补全、二维激光雷达行人识别和三维点云语义理解能力，使传统几何地图扩展为可以区分物体类别的地图。

目标为 Orange Pi AIpro 8T（Ascend310B4），保留当前 CANN、驱动、固件和 `ascend` conda 环境。板端 ROS 2 使用系统 Python，PyACL 使用已有 conda Python，两者在独立进程中运行。20T 的 Ascend310B1 独立验证，GPU参考机 的 RTX 5090D 提供 ONNX CUDA 对照。离线评价和 23 份 OM 的 msProf 采集均已完成，EMSANet 与 DR-SPAAM 的联合静态感知已在 8T 实车验证。

| 当前硬件 | 可用数据 | 与神经网络模型的匹配 |
| --- | --- | --- |
| M10P 二维激光雷达 | `/scan`，360° 平面距离序列，扫描面离地 220 mm | DROW3、DR-SPAAM 等二维距离序列检测模型 |
| Orbbec Astra S | 同步 RGB、深度及相机内参，支持 640×480，现有融合导航使用 320×240 | ESANet、DFNet、EMSANet |
| Astra S 派生点云 | `PointCloud2`，当前导航点云为 80×60 | PointNet 室内场景点分类模型；可离线提取高密度点云作精度对照 |
| 底盘里程计、IMU、SLAM | `map → odom_combined → base_footprint` 与传感器安装 TF | 将模型输出关联至机器人和地图坐标系，支持语义建图及动态目标标记 |

M10P 每帧只有一个水平扫描平面。PointPillars、SECOND 等面向多线三维激光雷达的自动驾驶网络，其数据分布与当前 M10P 不同。本轮重点选择室内 RGB-D 网络、二维雷达行人检测网络和可接收 Astra S 三维点云的模型。


## 最终模型实测总览与 8T 选型 {#case6-final-npu-model-selection}

### 验收范围和证据状态

截至本次统计，原有 23 份 OM（8T 11 份、20T 12 份）和新增 FDCT 的两份 OM 均通过 PyACL 实际执行和 msProf 算子级采集。20T 的 PointNet++ 包含两份独立转换产物，EMSANet NYUv2 包含默认精度与 force_fp32 两种产物。8T ESANet NYUv2 320×160 作为分辨率实验单独保留。未生成相应档位的配置不计为失败。原始 Gather、axis0 Gather 两条 PointNet++ 转换失败后，采用已验证的 GatherElements 方案；这些历史失败保留在后文，避免将单一导出路径的失败解释成模型或硬件不支持。

8T 实测档位为 Ascend310B4，20T 为 Ascend310B1，均采用 CANN 8.0.0、驱动 25.2.0 及 `ascend` Python 3.9.25；GPU 参考机使用 RTX 5090D 的 ONNX Runtime CUDA 执行同样本参考。模型 SHA-256、字节数及档位见 `models/manifest.json` 和 `models/om_experiment_manifest.json`。案例模型统一发布于教材公开仓库的 [case6 目录](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/main/case6)，运行下载器按文件清单及档位校验八种室内感知模型。代码、权重及数据集遵循相应上游使用许可。ResNet18 的两份 OM 属于历史道路感知实验，原始结果在本文保留，教材图表展示当前室内感知有关的 23 份 OM。

NPU 输出有限和转换退出码属于运行证据，固定张量误差属于数值一致性证据，公开数据集指标才用于任务精度评价。25 份 OM 的成功采集不意味着每个变体都有独立全数据集精度报告，例如未训练的 ResNet18 场景分类头、EMSANet force_fp32 均无对应完整独立场景任务精度；后者已有数值烟测和固定输入 msProf 性能记录。

FDCT 已完成与其余七种室内感知模型一致的离线验收项目，包括 ONNX 参考推理、两档 OM 转换及数值一致性、固定输入性能、完整公开数据集评价和 msProf 算子级分析。深度补全的统一精度对照采用与 DFNet 相同的 TransCG 23524 张和 ClearGrasp real-test 113 张预填充样本。0.3–1.5 m 原始米制深度协议的 104 张复验属于 FDCT 专项补充证据，全量原始协议的论文复现实验暂缓。

### 公开数据集精度与逐样本推理性能

教程中的模型精度、推理延迟、OM 文件大小及 msProf 对比图由本文件的实测表格生成。开发控制端安装 Matplotlib 和中文字体后，从仓库根目录运行 `python samples/case6/scripts/plot_model_benchmarks.py` 即可重绘图形，图表位于 `src/experiment/img6/`。图中标注按显示精度舍入，本文件保留完整记录。

各指标按任务解释：mIoU 是类别平均交并比，PQ 是全景分割质量，AP 是检测平均精度，MAE、RMSE 是深度误差。以下数值来自已完成的相同数据集评价，推理时间包含主机输入输出，CPU 预处理与后处理另计。分辨率按宽×高书写。S3DIS Area 5 共有 78589348 个原始点、65898 个 4096 点块。

| 模型与评价数据 | 8T 质量 / 推理均值 | 20T 质量 / 推理均值 | 5090D ONNX 质量 / 推理均值 |
| --- | --- | --- | --- |
| ESANet NYUv2 320×160（654 张） | mIoU 20.8959%，33.713 ms | — | 20.8841%，10.915 ms |
| ESANet NYUv2 640×480（654 张） | mIoU 50.3129%，184.965 ms | 50.3129%，160.905 ms | 50.3009%，16.246 ms |
| EMSANet NYUv2 640×480（654 张） | mIoU 50.7032%，PQ 41.2509%，229.907 ms | 50.7032%，41.2509%，201.387 ms | 50.9715%，41.9457%，20.591 ms |
| ESANet SUNRGB-D 640×480（5050 张） | mIoU 48.1761%，182.959 ms | 48.1761%，143.189 ms | 48.1699%，15.279 ms |
| EMSANet SUNRGB-D 640×480（5050 张） | mIoU 47.9876%，PQ 49.7889%，224.410 ms | 47.9876%，49.7889%，184.743 ms | 48.3871%，50.2710%，19.418 ms |
| DFNet TransCG（23524 张） | MAE 12.61 mm，RMSE 17.61 mm，114.750 ms | 14.12 mm，19.30 mm，86.592 ms | 12.61 mm，17.60 mm，4.281 ms |
| DFNet ClearGrasp real-test（113 张，最近邻预填充） | MAE 26.65 mm，RMSE 33.81 mm，113.795 ms | 23.67 mm，30.39 mm，86.652 ms | 26.65 mm，33.81 mm，4.250 ms |
| FDCT TransCG（23524 张） | MAE 22.27 mm，RMSE 27.47 mm，83.900 ms | 22.27 mm，27.46 mm，60.139 ms | 22.32 mm，27.51 mm，2.578 ms |
| FDCT ClearGrasp real-test（113 张，最近邻预填充） | MAE 22.49 mm，RMSE 28.82 mm，84.022 ms | 22.49 mm，28.82 mm，60.467 ms | 22.52 mm，28.83 mm，5.052 ms |
| DROW3 JRDB（6920 帧） | AP@0.3/0.5 m 76.1908% / 82.8639%，363.284 ms | 76.1908% / 82.8639%，176.314 ms | 76.2129% / 82.8655%，2.115 ms |
| DR-SPAAM JRDB（6920 帧） | AP@0.3/0.5 m 78.4731% / 84.8516%，426.279 ms | 78.4731% / 84.8516%，255.013 ms | 78.4772% / 84.8561%，5.231 ms |
| PointNet S3DIS Area 5（68 房间） | mIoU 43.1756%，点准确率 78.8917%，42.465 ms | 42.8738%，78.4414%，32.083 ms | 43.1760%，78.8933%，1.186 ms |
| PointNet++ S3DIS Area 5（68 房间） | mIoU 52.8827%，点准确率 83.2291%，80.615 ms | 52.8827%，83.2291%，86.236 ms | 52.8883%，83.2326%，1.394 ms |

8T ESANet 全分辨率 NYUv2 的 184.965 ms 来自 8 GB 板 8T-A；16 GB 板 8T-C 同测试集得到 185.727 ms。低分辨率的 mIoU 仅为 20.8959%，全分辨率提高至 50.3129%，不宜仅为帧率下降低输入分辨率。DFNet ClearGrasp 无预填充时 20T MAE 为 407.05 mm，CUDA 为 413.94 mm，预填充后降至约 23.67–26.65 mm，说明输入协议对深度补全质量的影响显著。PointNet 在 20T 上相对 CUDA 的 mIoU 低约 0.3022 个百分点，应保留精度差异；PointNet++ 两种 NPU 档位全区域预测指标一致。

EMSANet NYUv2 默认 precision 的 8T 与 20T 实例中心热图余弦相似度约 0.454。20T force_fp32 数值复测仍约 0.454，未改善中心偏差，未取得独立完整数据集指标。SUNRGB-D 权重的全量评价显示两档 NPU mIoU、PQ、thing PQ 和朝向 MAE 一致，thing PQ 为 46.9824%，朝向 MAE 为 15.0888°；与 CUDA 的 mIoU 和 PQ 差约 0.3995、0.482 个百分点。实例位置、跟踪真实身份、遮挡恢复及移动状态仍须真实场景验证。市政道路 ResNet18 的五类分类头未经过独立训练质量验收，故只保留程序功能、转换和推理性能证据。

### 全部 OM 转换与固定输入性能汇总

下表覆盖 25 份现有 OM。各有数值的档位都具有已转换 OM、实际推理输出有限和 msProf 导出成功证据。每档延迟按“含输入输出拷贝 / 预载输入执行及同步 / msProf 稳态迭代”排列，单位 ms，OM 大小使用十进制 MB。最后一列为 AI_CPU 每迭代任务耗时均值，0.000 表示未记录 AI_CPU 任务。除两份 PointNet++ 历史固定基准采用 20 次预热、200 次×3 组外，表中固定基准为 5 次预热、20 次；所有 msProf 采用 1 次核验、5 次预热、20 次采样。FDCT 另有 20 次预热、200 次×3 组的独立固定输入基准，见专项记录。报告索引和完整校验值见后文。

| 模型配置 | OM MB（8T / 20T） | 8T 三种延迟（ms） | 20T 三种延迟（ms） | AI_CPU（8T / 20T，ms） |
| --- | ---: | ---: | ---: | ---: |
| ResNet18 场景分类 | 22.727 / 22.723 | 5.386 / 5.232 / 5.263 | 3.762 / 3.315 / 3.324 | 0.000 / 0.000 |
| ESANet NYUv2 320×160 | 96.275 / — | 33.709 / 30.611 / 30.779 | — | 0.000 / — |
| ESANet NYUv2 640×480 | 96.474 / 96.474 | 231.363 / 170.309 / 168.546 | 159.827 / 101.733 / 102.161 | 0.000 / 0.000 |
| EMSANet NYUv2 640×480 | 130.597 / 130.596 | 265.278 / 203.956 / 217.425 | 200.171 / 140.660 / 141.368 | 0.000 / 0.000 |
| EMSANet NYUv2 FP32 | — / 131.738 | — | 432.067 / 382.053 / 383.290 | — / 0.000 |
| ESANet SUNRGB-D 640×480 | 96.474 / 96.473 | 224.163 / 167.725 / 169.909 | 143.920 / 100.264 / 100.635 | 0.000 / 0.000 |
| EMSANet SUNRGB-D 640×480 | 130.595 / 130.593 | 261.885 / 201.933 / 202.313 | 185.682 / 139.066 / 141.047 | 0.000 / 0.000 |
| DFNet 320×240 | 4.782 / 4.782 | 114.354 / 113.736 / 114.308 | 87.674 / 83.487 / 83.168 | 0.000 / 0.000 |
| FDCT 320×240 | 4.825 / 4.825 | 83.555 / 83.049 / 83.479 | 58.350 / 56.522 / 56.250 | 0.000 / 0.000 |
| DROW3 | 3.369 / 3.369 | 360.925 / 360.595 / 361.090 | 173.204 / 173.025 / 170.645 | 0.000 / 0.000 |
| DR-SPAAM | 9.257 / 9.257 | 428.858 / 419.574 / 422.061 | 249.994 / 233.349 / 230.260 | 0.000 / 0.000 |
| PointNet | 7.661 / 7.661 | 42.086 / 41.916 / 41.444 | 30.889 / 30.631 / 31.325 | 0.000 / 0.000 |
| PointNet++ GatherElements | 2.648 / 2.648 | 81.675 / 80.175 / 81.530 | 84.507 / 83.366 / 83.174 | 26.031 / 49.249 |
| PointNet++ 独立 20T b6d4d | — / 2.648 | — | 86.501 / 83.826 / 83.912 | — / 49.480 |

按同模型、同输入进行对照，除 PointNet++ 外，10 组配置的 20T 均更快。DROW3 的 msProf 整体加速为 2.12 倍，DR-SPAAM 为 1.83 倍，ESANet SUNRGB-D 为 1.69 倍，EMSANet SUNRGB-D 为 1.43 倍，DFNet 为 1.37 倍，FDCT 为 1.48 倍，PointNet 为 1.32 倍，ResNet18 为 1.58 倍。20T 的 BARRIER 同步等待、布局转换和访存使整网延迟未能按 2.5 倍理论算力等比例缩短。PointNet++ 是特例，8 个 Expand 实际由 AI_CPU 执行，8T 到 20T 的稳态累计时间从 25.381 ms 增至 48.768 ms，其 GatherElements 和 Conv2D 反而变快。当前 20T 固件或 CANN Runtime 的同步实现是待验证的原因，不能把历史配置下的结果外推至所有版本。各算子耗时前三类、任务时间线和 BARRIER 量化归因见后文专题。

### 8T 智能小车最终模型选型与运行频率

现有实车为 Ascend310B4、8 GB RAM，传感器为 M10P 与 Astra S。对于智能小车的语义建图、实物实例展示和人员轨迹功能，最终推荐采用 **EMSANet SUNRGB-D 640×480 + DR-SPAAM** 作为可按任务启用的两个主要模型。原有雷达、深度及里程计的几何建图、Nav2 与碰撞监控继续承担导航职责。语义或人员模型不输出底盘速度控制指令。

| 模型 | 最终角色 | 8T 实测依据与启用条件 |
| --- | --- | --- |
| EMSANet SUNRGB-D | 语义实例建图主模型，按任务启动 | SUNRGB-D mIoU 47.9876%、PQ 49.7889%，224.410 ms，能输出语义、实例中心与偏移、朝向和场景。提高模型功能覆盖，适合地图上的桌椅实例及空间范围展示。 |
| DR-SPAAM | 人员感知主模型，按任务启动 | JRDB AP@0.5 m 84.8516%，426.279 ms；比 DROW3 高 1.9877 个百分点。按顺序保存时序状态，外部关联器提供轨迹 ID、速度及超时淘汰。 |
| ESANet SUNRGB-D | 只需类别语义时的轻量替代 | mIoU 48.1761%，182.959 ms，比 EMSANet 的逐样本推理短约 41.45 ms。在无需实例和朝向时切换使用。 |
| DROW3 | 单帧雷达检测教学习作及降载替代 | AP@0.5 m 82.8639%，363.284 ms，较 DR-SPAAM 延迟低。 |
| DFNet | 近距离透明物体及深度缺失专题 | 官方 TransCG MAE 12.61 mm、114.750 ms。约 0.3–1.0 m 训练/评价适用域，优先静态观察或已确认场景的深度补全；预测点需标记来源。 |
| FDCT | 深度补全对照模型 | TransCG 共同预填充协议 MAE 22.27 mm、83.900 ms，ClearGrasp MAE 22.49 mm；原始米制输入与 DFNet 不同，后续静态及 2 米实车建图、返航已通过，见[实车集成记录](23-r550-semantic-navigation-integration.md)。 |
| PointNet | 三维语义入门与关键帧复核 | S3DIS mIoU 43.1756%，42.465 ms/块，用归一化 XYZ、RGB 和场景特征组成 4096 点输入。 |
| PointNet++ | 静态关键帧或离线三维语义精化 | S3DIS mIoU 52.8827%，比 PointNet 高 9.7071 个百分点，但 NPU 80.615 ms/块，需额外 CPU 几何预处理；8T 几何等价实现 24 块实测均值 375.705 ms。 |
| ResNet18（历史） | 已结束的道路图像实验 | 固定输入含拷贝 5.386 ms；默认五类分类头无独立场景准确率证据。 |

对于同时使用两个模型的静态展示，已经在实车 .116 实测 320×240 配准 RGB-D、5 cm 语义体素，RGB-D 数据在预处理阶段调整为 OM 的固定 640×480 输入。设定 EMSANet 0.5 Hz 和 DR-SPAAM 1 Hz，两个工作进程各做 CPU 前后处理，并用锁顺序调用同一 NPU。该方案 65 秒实测的语义与人员观测频率为 0.493 Hz、0.969 Hz，CPU 平均 49.46%、峰值 55.61%，NPU AICore 抽样平均 27.83%、峰值 82%，最低可用 RAM 4613 MiB。进程 RSS 分别约 674 MiB、634 MiB，8T 在该静态工作量下有实际运行余量。观测频率须区别于固定形状 NPU 推理 FPS。

| 实车显示方式（两个感知模型持续运行） | CPU 平均占用 | 最低可用内存 | NPU AICore 抽样平均 |
| --- | ---: | ---: | ---: |
| Web 预览 | 50.56% | 4589 MiB | 26.05% |
| RViz2（桌面只读转发） | 55.26% | 4551 MiB | 30.03% |
| ROSBoard | 61.40% | 4487 MiB | 24.66% |
| ROSBoard + 实时 SLAM（短时静态窗口） | 74.92% | 4415 MiB | 该窗口离散采样为 0%，不能推断真实 NPU 占用 |

教学展示选用已验证的 ROSBoard 四图布局，工程定位和导航调试采用 RViz2。前 3 行分别为 60 秒观测，显示载荷和现场数据不同；最后一行为 11 个有效采样间隔的静态 SLAM 显示验证，两者不能直接用于相减估算 SLAM 成本。实车尚未完成同时运行 Nav2、实时 SLAM、动态目标检测和语义建图的连续运动资源与精度验收，正式运动任务前须依据具体 CPU、NPU、内存、控制周期和实际帧率复测。启用更多模型时采用低频、关键帧或教师安排的独立实验，不预设全模型并行。模型的真实传感器域精度、跨场景定位与人员轨迹可靠性仍为后续实车工作。详见 [文档 22 实车静态联调与资源记录](22-r550-semantic-mapping-and-dynamic-tracking.md)。

## FDCT 实测与发布

2026 年 12 月 21 日，使用独立 Ascend310B4 / 8T / 16 GB、Ascend310B1 / 20T / 24 GB 开发板完成 FDCT 转换及离线验证。均为 CANN 8.0.0、驱动 25.2.0、`ascend` Python 3.9.25，RTX 5090D 使用 ONNX Runtime 1.24.4 CUDA。两块板均无外接深度相机；实车不参与本轮测试。ATC 参数为 `--framework=5 --input_format=ND --input_shape="rgb:1,3,240,320;depth:1,1,240,320"`，分别使用 `--soc_version=Ascend310B4` 和 `Ascend310B1`，采用默认编译精度策略。

| 产物 | 字节数 | SHA-256 |
| --- | ---: | --- |
| TransCG checkpoint | 5220113 | `14e138c5d735c5e324d6f6997e96f933431709ddd3fc14398d1f327b4eb06353` |
| FDCT ONNX | 5048433 | `28166bc00b2691bed9c7cc8101c80320d5eaae14846eaa415bc7a88806fc09b1` |
| 8T OM | 4825446 | `5c2237b2ba3a6ae94ad7dc61b713e57147594b3c3bf80fa5726d20da1cb3dc99` |
| 20T OM | 4825447 | `c08e116683eea3050a228a379b70e2cdf031ab71b629785a16fc3e3201ceafc1` |

两板 ATC 退出码均为 0，ACL 实际输出形状 `[1,240,320]` 且全部有限，数值一致性及固定输入基准使用同一 PyTorch golden 文件，SHA-256 为 `0d073063af978df123195bbd71c95f78ec352a05434bc450b4b939295e14c14a`。固定基准预热 20 次、正式执行 200 次、重复 3 组。

| 平台 | 最大绝对误差 | 平均绝对误差 | 余弦相似度 | 含拷贝均值（ms） | 预载执行均值（ms） |
| --- | ---: | ---: | ---: | ---: | ---: |
| 8T | 0.002939 | 0.000489 | 0.99999905 | 83.733 | 83.160 |
| 20T | 0.002939 | 0.000489 | 0.99999905 | 58.397 | 56.085 |
| RTX 5090D | 0.000004 | 0.000000228 | 1.00000000 | 2.537 | 2.445 |

三平台的共同评价批次 SHA-256 完全一致。TransCG 23524 张中有 23441 张具备透明区域有效真值。另从官方 52 个测试场景每场景选取两张原始深度图，以及进行 20 张先导复验。下表各单元为透明区域逐图平均 MAE / RMSE（mm）及推理均值（ms）。

| 输入协议和样本数 | 8T | 20T | RTX 5090D |
| --- | --- | --- | --- |
| TransCG 预填充 23524 张 | 22.27 / 27.47 / 83.900 | 22.27 / 27.46 / 60.139 | 22.32 / 27.51 / 2.578 |
| ClearGrasp 预填充 113 张 | 22.49 / 28.82 / 84.022 | 22.49 / 28.82 / 60.467 | 22.52 / 28.83 / 5.052 |
| ClearGrasp 无预填充 113 张 | 24.82 / 31.69 / 84.069 | 24.82 / 31.69 / 60.575 | 24.75 / 31.63 / 4.805 |
| TransCG 原始深度 104 张 | 18.41 / 26.01 / 84.194 | 18.41 / 26.01 / 60.320 | 18.40 / 25.97 / 4.995 |
| TransCG 原始深度先导 20 张 | 8.71 / 13.50 / 83.859 | 8.71 / 13.50 / 60.961 | 8.72 / 13.51 / 15.212 |

透明区域相对误差、阈值准确率及数据集推理 P95 如下。每个单元按 8T / 20T / RTX 5090D 的顺序排列。

| 输入协议 | REL | δ1.05（%） | δ1.10（%） | δ1.25（%） | 推理 P95（ms） |
| --- | --- | --- | --- | --- | --- |
| TransCG 预填充 23524 张 | 0.04690 / 0.04688 / 0.04700 | 61.77 / 61.79 / 61.59 | 88.93 / 88.94 / 88.86 | 99.74 / 99.74 / 99.74 | 84.158 / 61.755 / 2.674 |
| ClearGrasp 预填充 113 张 | 0.04213 / 0.04213 / 0.04218 | 70.74 / 70.74 / 70.69 | 91.61 / 91.61 / 91.63 | 99.58 / 99.58 / 99.58 | 84.398 / 61.373 / 2.586 |
| ClearGrasp 无预填充 113 张 | 0.04637 / 0.04637 / 0.04624 | 63.91 / 63.91 / 64.06 | 88.09 / 88.09 / 88.16 | 99.64 / 99.64 / 99.65 | 84.344 / 61.720 / 2.576 |
| TransCG 原始深度 104 张 | 0.03243 / 0.03243 / 0.03240 | 77.21 / 77.21 / 77.21 | 91.93 / 91.93 / 91.98 | 99.96 / 99.96 / 99.96 | 84.389 / 61.351 / 2.618 |
| TransCG 原始深度先导 20 张 | 0.01817 / 0.01817 / 0.01819 | 90.48 / 90.48 / 90.49 | 98.54 / 98.54 / 98.51 | 100.00 / 100.00 / 100.00 | 84.085 / 61.991 / 15.574 |

FDCT 在共享 TransCG 协议中精度低于 DFNet，但两档 NPU 推理更快；ClearGrasp 预填充协议中 FDCT 的误差更小。八模型统一离线评价已完成，原始米制深度全量论文复现作为扩展实验暂缓。msProf 取末 20 次迭代，8T 为 83.479 ms、20T 为 56.250 ms，实际加速 1.48 倍，20T 的 BARRIER 为 12.448 ms，占 22.1%。

| 平台 | 审阅汇总 SHA-256 |
| --- | --- |
| 8T | `764c7cf9f7f63080f657bc7231f45004a2f8aa7f4bb3f121e4736140b95def66` |
| 20T | `1e54538928359c76381b4b8c36ae45f38bca15240230bfc243aeba88f0dc9adc` |
| CUDA | `f203ea2f43dd002d64c541aba70fc89e539d99153ca6578251086d27da2b565c` |

板端原始记录位于 `docs/evidence/<tier>/npu/fdct/` 下的 `atc.log`、`benchmark.json`、`profile/`、`profile_summary.json`、`transcg_metric/summary.json`、`cleargrasp_metric/summary.json`、`cleargrasp_raw/summary.json`、`transcg_native_scene_sample/summary.json`、`transcg_original_probe/summary.json` 和 `reviewed_summary.json`。GPU 对应目录为 `evidence/fdct/`。转换、数值、性能及数据集评价均为 `observed-pass`（评价过程完整执行），实车为 `untested`。

全部案例 6 的 14 份 ONNX、12 份 8T OM、13 份 20T OM 已汇入 [教材公开模型目录](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/23a1a859daed2b3a4f580e43a325310762c62039/case6)，固定 revision `23a1a859daed2b3a4f580e43a325310762c62039`，39 份生成产物均通过本地和匿名远端摘要验证。`python scripts/download_models.py --model fdct --tier 8T` 已实际完成匿名下载及校验，可供后续实车测试。

### FDCT 长循环性能复验

2026 年 12 月 22 日，复用上述两块独立开发板、同一 OM 和固定输入 `profile_inputs.npz`（SHA-256 `817aa6a351ce7893b27cd83dc1d1f3901870775719ef4f09a35f09d458fb30c6`），在 `ascend` Python 3.9.25、CANN 8.0.0 下使用 `profile_om_fixed.py`。每组分别预热 50 次、含拷贝执行 500 次、预载执行 500 次，重复三组，单线程 OpenMP 和 OpenBLAS。每档共记录 3000 次正式执行，六份报告均通过模型与输入摘要、样本数及输出有限性核验。以下 P95 范围为三个独立组的 P95 最小值和最大值，最大延迟取全部三组最大值。

| 档位 | 测量方式 | 三组均值（ms） | P95 范围（ms） | 最大延迟（ms） |
| --- | --- | ---: | --- | ---: |
| Ascend310B4 / 8T / 16 GB | 含输入输出拷贝 | 83.762 | 83.934–84.079 | 85.937 |
| Ascend310B4 / 8T / 16 GB | 预载输入执行与同步 | 83.192 | 83.381–83.420 | 83.586 |
| Ascend310B1 / 20T / 24 GB | 含输入输出拷贝 | 58.329 | 58.987–59.260 | 60.524 |
| Ascend310B1 / 20T / 24 GB | 预载输入执行与同步 | 55.996 | 56.860–56.980 | 58.624 |

| 档位 / 组 | 含拷贝均值（ms） | 预载执行均值（ms） | `repeatN.json` SHA-256 |
| --- | ---: | ---: | --- |
| 8T / 1 | 83.792 | 83.198 | `392bc08ca886701224e74a4810ca112af1adec71112f7a7e16142cb0494b50bd` |
| 8T / 2 | 83.740 | 83.184 | `44a26355e4008636629bafaa0b43f425b69f6cb39fad13a1af132cb48aad9a7a` |
| 8T / 3 | 83.755 | 83.195 | `3cc2bde339bac01cad8aec72734694b2d6dd141b1678c1d946a27d4f681654f6` |
| 20T / 1 | 58.329 | 56.007 | `33d30c2baf23251c97d32759bcc9dd2f44cf2b87a70e69c0ddacd2138803915f` |
| 20T / 2 | 58.329 | 56.004 | `076bfff93987b64db31a7d3b6ebf3fce36be07c9d693f2ce9d06ba82bcdce43e` |
| 20T / 3 | 58.330 | 55.977 | `904848d6259ca98cc5c3abad78f5031d0b095a859e91b67293a8167da8c9ee7f` |

原始记录保存在两板 `docs/evidence/<tier>/npu/fdct/offline_followup_20261222_001551/`，含 `repeat1.json` 至 `repeat3.json`、对应日志及采集前后系统快照。8T 在第二组完成后 SSH 断开，重连确认前两组报告完整后补跑第三组并取得退出码 0；20T 三组连续执行退出码为 0。两板结束后无测试进程，AICore 利用率回到 0%。NPU 原有 `Alarm` 状态保留在系统快照，长循环性能复验为 `observed-pass`。本次测试为固定张量离线性能，教学图表继续使用各模型统一的 msProf 与数据集评价协议。

## 开发板分工与历史测试记录

本轮通过 SSH、网卡 MAC、`npu-smi info`、USB 枚举及 case6 资产和报告目录核对了三块在线测试板。三块均未连接 Astra S，专用于模型转换、离线样本推理、数据集精度和性能测试（阶段 A 至 F）。另有一块连接深度相机的实车板，专用于 R550 传感器、ROS 2 和导航实测（阶段 G、H），不承担 ATC 转换任务，其当前地址及 MAC 待上线复核。

截至本次统计，已确认五块专用测试板的设备身份与任务分配。8T-A、8T-B、20T-B 已完成分配任务并按任务安排释放，20T-A、8T-C 保持暂停。计划中的三平台离线数据集评价已完成。

| 设备代号 | 网卡代号 | SoC / 内存规格 | CANN / 驱动 | 测试任务状态 |
| --- | --- | --- | --- | --- |
| `8T-A` | `网卡-09` | Ascend310B4 / 8T / 8 GB | 8.0.0 / 25.2.0 | ESANet、EMSANet SUNRGB-D 完整评价及固定基准均完成，随后按要求释放 |
| `8T-B` | `网卡-10` | Ascend310B4 / 8T / 8 GB | 8.0.0 / 25.2.0 | PointNet、PointNet++ 完整 Area 5 与固定输入基准均完成，按任务安排释放 |
| `8T-C` | `网卡-12` | Ascend310B4 / 8T / 16 GB | 8.0.0 / 25.2.0 | 已暂停，保留历史 ESANet、EMSANet、PointNet、雷达及 DFNet 实测报告 |
| `20T-A` | `网卡-06`（eth1） | Ascend310B1 / 20T / 24 GB | 8.0.0 / 25.2.0 | 已暂停，PointNet++ 23/68 房间报告保留 |
| `20T-B` | `网卡-04`（无线） | Ascend310B1 / 20T / 24 GB | 8.0.0 / 25.2.0 | SUNRGB-D 两模型完整评价与固定基准均完成；PointNet++ ATC、固定输入基准及 Area 5 全部 68 房间完成 |

### 模型测试结论与未完成项目

截至本次统计，GPU参考机 的十个原始固定形状 ONNX 及两个 SUNRGB-D 权重的固定输入基准与离线数据集对照均已完成。大范围评价覆盖 JRDB 10 序列 6920 帧、S3DIS Area 5 全 68 房间 78589348 点、TransCG 官方 23524 张和 SUNRGB-D 官方 5050 张。下表的“完成”要求有对应设备的实测精度报告及模型推理性能记录，部分样本必须注明范围。

| 模型与数据集 | 8T 精度及性能 | 20T 精度及性能 | 5090D ONNX | 剩余测试 |
| --- | --- | --- | --- | --- |
| ESANet、EMSANet / NYUv2 654 张 | 完成 | 完成 | 完成 | 进入实车阶段 |
| DFNet / TransCG 23524 张 | 完成，MAE 12.61 mm，114.750 ms | 完成，MAE 14.12 mm，86.592 ms | 完成，MAE 12.61 mm，4.281 ms | 实车深度补全 |
| FDCT / TransCG 23524 张 | 完成，MAE 22.27 mm，83.900 ms | 完成，MAE 22.27 mm，60.139 ms | 完成，MAE 22.32 mm，2.578 ms | 统一离线项目已完成；原始米制协议全量扩展实验暂缓（已有 104 张独立复验） |
| DROW3 / JRDB 6920 帧 | 完成，AP@0.5 m 82.8639%，363.284 ms | 完成，82.8639%，176.314 ms | 完成，82.8655%，2.115 ms | 实车雷达检测 |
| DR-SPAAM / JRDB 6920 帧 | 完成，AP@0.5 m 84.8516%，426.279 ms | 完成，84.8516%，255.013 ms | 完成，84.8561%，5.231 ms | 实车连续扫描 |
| PointNet / Area 5 | 完成，mIoU 43.1756%，42.465 ms | 完成，42.8738%，32.083 ms | 完成，43.1760%，1.186 ms | 实车点云 |
| PointNet++ / Area 5 | 完成，mIoU 52.8827%，80.615 ms | 完成，mIoU 52.8827%，86.236 ms | 完成，52.8883%，1.394 ms | 实车阶段 |
| ESANet / SUNRGB-D | 完成，mIoU 48.1761%，182.959 ms | 完成，mIoU 48.1761%，143.189 ms | 完成，48.1699%，15.279 ms | 实车阶段 |
| EMSANet / SUNRGB-D | 完成，mIoU 47.9876%，PQ 49.7889%，224.410 ms | 完成，mIoU 47.9876%，PQ 49.7889%，184.743 ms | 完成，mIoU 48.3871%，PQ 50.271%，19.418 ms | 实车阶段 |

在已完成同样本评价中，DROW3、DR-SPAAM 两种昇腾 SoC 的 AP 一致，且与 5090D 参考接近。8T 的 DFNet 透明目标 MAE 与 ONNX 对照一致到 0.01 mm 精度，20T 的 MAE 高约 1.51 mm，需保留对应模型版本和误差证据。PointNet++ 在 8T 的全区域 mIoU 与 GPU参考机 相差约 0.0056 个百分点；ESANet SUNRGB-D 完整 8T 评价的 mIoU 与 GPU参考机 相差约 0.0062 个百分点。上述模型推理均值含主机输入输出，固定输入的纯执行时间与数据后处理时间另见后文。

8T-A 暂时无法建立 SSH 连接；该阶段 重新扫描后确认原板重新上线，重启前两种 SUNRGB-D 模型已获得完整、退出码为 0 的评价及基准报告，随后按要求释放。20T-B 随后继续执行 PointNet++ Area 5， 核查确认全部 68 房间、65898 块、78589348 点均已完成，评价退出码 0，已释放该板。至此 8T、20T 与 5090D 的计划离线精度和性能评价均已取得完整报告，PointNet、PointNet++ 的真实 RGB-D 点云实车精度和动态导航仍待验收。

初次盘点时三块板 NPU 健康状态均为 `Alarm`，均能正常查询设备信息。历史设备配置中 8T-C 曾标为 `board-camera-8t`，当前按实际连接及用户确认的测试用途登记；后续以 MAC 和实际传感器连接确认设备。

复核三台 USB、视频设备、串口及 ROS 相关进程，均未发现 Astra S 的 USB 枚举、USB 串口或活动的小车传感器驱动。8T-C 的视频节点为板载 `vin-media_mainpath` / `vin-media_selfpath`，以太网 MAC 为 `网卡-12`、无线 MAC 为 `网卡-05`。此前实车文档记录的无线 MAC 为 `网卡-02`（历史地址 .100），与此次三板记录不同。以太网雷达的物理连接状态仍需实车板上线后确认。

### ESANet 分辨率与首轮转换历史

官方 NYUv2 R34-NBt1D 权重（188218765 字节，SHA-256 `eb1e5ee8b7c8f46f0d3014ac8684069b8ae6f52ddc24d655ef163be5ef962150`）已取得并成功加载全部参数。已生成 opset 11 的两个固定输入 ONNX，板端核对哈希与导出报告一致。尺寸按宽×高书写，张量按 NCHW 排列。

| 项目 | 8T / 8 GB，320×160（8T-A） | 20T / 24 GB，640×480（20T-A） |
| --- | --- | --- |
| ONNX 导出 | `observed-pass`，RGB [1,3,160,320]，Depth [1,1,160,320] | `observed-pass`，RGB [1,3,480,640]，Depth [1,1,480,640] |
| ATC | `observed-pass`，96275494 字节 | `observed-pass`，退出码 0，96473754 字节 |
| OM SHA-256 | `274ef45c71804ebf6f17b361f42c8b96a87252683fd2a26315d6e21de12cec5f` | `f2c6707b037f964d5fda69eba05bd934ffac1310b10bc4a8ea21d02e658bb652` |
| NPU 单次推理及数值 | `observed-pass`，PyTorch 参考余弦相似度 0.99999942，像素 argmax 一致率 99.998%，平均绝对差 0.013029 | `observed-pass`，余弦相似度 0.99999914，argmax 一致率 99.9346%，平均绝对差 0.016821 |
| 固定输入性能 | 预热 20 次，200 次×3 组，纯执行平均 30.684 ms，含 H2D/D2H 平均 33.428 ms | 同一协议，纯执行平均 100.294 ms，含 H2D/D2H 平均 160.632 ms |
| NYUv2 官方测试集 | 654 张，40 类，mIoU 20.8959%，像素准确率 53.3331%，推理平均 33.713 ms、P95 33.910 ms | 654 张，40 类，mIoU 50.3129%，像素准确率 76.6845%，推理平均 160.905 ms、P95 163.014 ms |
| ROS 2 与实车语义地图 | `untested` | `untested` |

8T 低分辨率数据集总耗时平均 236.163 ms/张（含 PNG 解码、预处理、推理、上采样和混淆矩阵累计），其中后处理平均 173.260 ms。该指标使用离线数据集协议，实车消息端到端频率仍需测量。固定随机输入数值对照及全分辨率软件参考见后文。低分辨率适用性需结合全分辨率和低分辨率软件参考评价判定。

8T-A 的 640×480 ATC 日志仅记录启动，未发现对应 OM，结果未确认。此前另一块 .116 板曾发生退出码 137 的内存不足和一次中断，属于独立历史尝试。8T-C 的 8T/16 GB 板随后已完成全分辨率转换及评价，20T OM 仅适用于对应 SoC。

原始证据均位于各板 `~/Ascend310B/samples/case6/`：

- 8T-A：历史 `reports/8T/npu/esanet/` 下的 `atc_320x160.log`、`esanet_export_report_320x160.json`、`esanet_npu_bench_320x160.json`、`esanet_nyuv2_eval_320x160.json`；数据集现存于历史 `datasets/nyuv2/test_esanet/`。该板当前为离线实验文件目录，尚缺完整 Git checkout；后续按统一 `docs/evidence/`、`data/` 目录迁移并保留旧证据。
- 20T-A：`docs/evidence/20T/npu/esanet/atc_480x640.log`、`atc_480x640.exit`、`esanet_export_report_480x640.json`；数据集位于 `data/nyuv2/test_esanet/`。已现场核对 OM 的完整 SHA-256。
- 8T-C：初次盘点尚无本轮候选模型产物，后续报告位于 `docs/evidence/8T/npu/`，详见本节进展。

### 初期分配与全分辨率验收历史

本轮启动全分辨率并行实验（离线研究资产）：20T-A 运行 640×480 OM 的固定输入基准、随后完整 NYUv2 测试集；8T-C 核对 ONNX 后启动 Ascend310B4 ATC，并准备相同测试集；8T-A 运行 ONNX Runtime CPU 软件参考（4 线程），用于精度对照。三板实测均在 `ascend` Python 3.9.25、CANN 8.0.0、`PYTHONNOUSERSITE=1` 环境下执行。

8T-A 的 640×480 ONNX checker 已通过；ONNX Runtime 1.19.2 CPU 与固定 PyTorch 参考张量比较，最大绝对差 0.0000495911、平均绝对差 0.00000623781、argmax 一致率 100%，输出有限，报告位于 `docs/evidence/8T/npu/esanet/onnx_reference_480x640.json`。

8T-A 完成 654 张的软件参考测试集（退出码 0，4 个 ORT 线程），mIoU 50.30093%，像素准确率 76.68221%，CPU 模型执行平均 3130.427 ms、P95 3224.214 ms；与全分辨率 8T、20T NPU 的 mIoU 差约 0.012 个百分点。报告 `docs/evidence/8T/npu/esanet/onnx_reference_nyuv2_480x640.json`，SHA-256 `844b3ec6f36b9acc89c300758fc6699c6674b1f2a1d6da9994ec257356fe5ed4`。按任务安排取消该板尚未启动的 DFNet 排队任务，确认本轮模型进程全部退出，设备已释放，后续实验仅在 20T-A 和 8T-C 继续，8T-A 的 8T DFNet 转换仍为 `untested`。

20T-A 的全分辨率 NPU 固定输入基准已完成，首帧 162.891 ms，最大绝对差 0.094578，三组含拷贝 P95 分别为 162.417、161.509、166.961 ms，吞吐约 6.2 FPS。随后完成 654 张完整测试集评价，mIoU 50.3129%，像素准确率 76.6845%，离线数据集全流程平均 402.847 ms、P95 409.142 ms。原始报告为 `docs/evidence/20T/npu/esanet/esanet_npu_bench_480x640.json`（SHA-256 `8daad47cae1a4cc1545c14cdbbd35c1ab80d19fe95370f51fe446ef47d13a675`）和 `esanet_nyuv2_eval_480x640.json`（SHA-256 `0f1af6285996e663097e7a70e71ababb4cfe24c2c7a2f53a80ac2aba03b766c8`）。

8T-C 的 8T/16 GB 全分辨率 ATC  完成（该阶段 启动，退出码 0，`--soc_version=Ascend310B4`）；OM 为 96474133 字节，SHA-256 `ed17f14aebf7fb10a088e57376d8e41d0fda50d175ed4a17711a9f13ded509eb`。NPU 固定输入基准也已完成，余弦相似度 0.99999914、argmax 一致率 99.9346%、平均绝对差 0.016821；预热 20 次、200 次×3 组，纯执行平均 157.602 ms，含 H2D/D2H 平均 184.467 ms，三组含拷贝 P95 分别为 184.944、184.848、185.836 ms。证据目录为 `docs/evidence/8T/npu/esanet/`，固定输入报告为 `esanet_npu_bench_480x640.json`（SHA-256 `55d29cb52be66cf864f2d732599653ef6a171cde33dcf2c958417204fca0cab4`）。同一 NYUv2 测试集 654 张（归档 SHA-256 `e656f057f03e826752ceee50f4229e28e533e4ed8fb233c0fe37f7771349a5ce`）已完整评价，mIoU 50.3129%，像素准确率 76.6845%，推理平均 185.727 ms、P95 186.450 ms，离线全流程平均 402.176 ms、P95 408.191 ms。报告为 `esanet_nyuv2_eval_480x640.json`（SHA-256 `1a0c198d92779380d4796c121211713263c9f8ca1965e7985f3398eda07e5c53`）。

为下一轮准备了固定源码提交及上游权重，以下为已下载文件的字节数及实测 SHA-256，转换与任务质量尚待实验。

| 模型资产 | 字节数 | SHA-256 |
| --- | ---: | --- |
| DFNet 修订 checkpoint | 5373307 | `7d706a0b3ecf94e086e46abc9e640858790bb680f8994ad6c564f7e9c4ad83fe` |
| DROW3 JRDB 标注训练权重 | 24388120 | `d853b35ca0b6249e578eaca07a4419ad99b54dec705604e652b7b850394bb468` |
| DR-SPAAM JRDB 标注训练权重 | 31741507 | `1b62e50d9bcb954975bda28610e09921e8bde94216b0a291a704a579690b6324` |
| PointNet S3DIS 语义分割 checkpoint | 42488257 | `711e15ca18065444707f4351058cabf54b1e8e7f6ee08a209c26f7da24621bbb` |
| PointNet++ S3DIS 语义分割 checkpoint | 11761727 | `5ac6896d077ca7302fc263626f8239cffc9717785f067ea94221194dfcb79625` |
| EMSANet NYUv2 权重压缩包 | 238268027 | `0cfef2c8b57d366de5a325be46a8a85f397677aa1daecd25ff75665a331269bb` |

已解压 EMSANet checkpoint（257691065 字节，SHA-256 `2200465a5a99e39a019cfdf03363a551e911fb6ef9d5ae261c47d8208ded61fd`）。控制端已完成以下固定形状导出及 ONNX checker，均使用对应首选权重，非随机初始化权重。

| 模型 | 输入 → 输出形状 | ONNX SHA-256 |
| --- | --- | --- |
| DFNet | RGB [1,3,240,320]，Depth [1,1,240,320] → [1,240,320] | `ebec77075972195d53bba1bf205ac4d1e5e608578f683f01edfa43ee7a1703c6` |
| DROW3 | [1,1091,1,56] → [1,1091,1]， [1,1091,2] | `86d5e273c16f33da9a11174c5994f0d1cb86d628b728b148e0962753a61bd2fe` |
| DR-SPAAM | cutout [1,1091,1,56]，memory [1,1091,256,14]，initialized [1] → 分类、回归及 next_memory | `9db92ba2e2cb0405b2eb1435989c28a013fa8b4528c8af026b99adb5e5309324` |
| PointNet | [1,9,4096] → [1,4096,13] | `325a23df03adec1ea2046d95d39a1f71a39093c350746a6c6c27a95d0011be66` |
| EMSANet | RGB [1,3,480,640]，Depth [1,1,480,640] → 语义 [1,40,480,640]，实例中心 [1,1,480,640]，偏移与朝向各 [1,2,480,640]，场景 [1,10] | `94a16ea3dacc104817e64b0144b1c01efb89b513e6072e7f81f70dba7730830e` |
| PointNet++（CPU 几何预处理、固定 NPU 网络） | points [1,9,4096]，4 组邻域索引及相对坐标，4 组插值索引及权重 → [1,4096,13] | `dbe21c51440575d1583afe68a226ae6f7659120dced9b9583890654dc61a3de6` |

DROW3 将固定单帧模型的全局平均池化改写为等价 ReduceMean；DR-SPAAM 导出显式递归状态和首次帧初始化输入，三帧 PyTorch 序列已通过与上游模型的分类、回归和记忆张量断言。上述导出只代表阶段 C 的网络合同，后续仍需 NPU、数据集及真实传感器验证。

PointNet++ 使用上游 FPS、Ball Query 和三邻点加权插值在控制端生成几何索引，网络保留特征 Gather、卷积、池化与插值。固定随机点云和固定随机种子下，该封装与原始 PyTorch 模型输出最大绝对差为 0，ONNX checker 通过。

20T-A 的 PointNet++ 首次 ATC 转换 `observed-fail`，退出码 255；`/Gather_2` 的 GatherV2 动态算子在 TBE 编译阶段报告 `Unsupported instruction! SLD only have b16 and b32 type`。保留原始日志 `docs/evidence/20T/npu/pointnet2_split/atc.log`。另导出将特征布局转置后沿 axis 0 执行等价 Gather 的版本 `pointnet2_split_axis0.onnx`，Python 固定输入与原始 checkpoint 输出最大绝对差仍为 0，ONNX SHA-256 `c12b145d56e867f04df6799e31e3ba4abd0235b96b74f652ef7973a70abe21a7`，在 20T-A 复测 ATC。

布局改写版本 ATC 同样 `observed-fail`（退出码 255）。本次失败层变为 `/Mul_2` 的 TBE 广播形状预编译错误 E80013（`[1024,256]` 与 `[1,256,1024,3]` 无法广播）。原始日志 `docs/evidence/20T/npu/pointnet2_split_axis0/atc.log`，SHA-256 `546b46cbc0f9441e72a15f253496a7e330d0c5da2421f966eec1cba88bab5b00`。GPU参考机 对同一布局改写 ONNX 固定输入执行成功（118 个 CUDA 节点事件、最大绝对差 0.0000190735、主机输入输出平均 0.8457 ms），因此两次 310B1 结果分别记录为特定转换路径的失败，PointNet++ 暂无可推理的 OM。

第三种等价 GatherElements 布局（ONNX SHA-256 `96d5fa3a6382494c8c1eb6c0e84b6e1f1263ba5758eb53b97bc52b0c51ce4964`）在 20T-A ATC 退出码 0（`observed-pass`），OM 2648413 字节，SHA-256 `b2ffc5072847c0476a9c0fb81d5ce31ba3828bcea12845b83160cc0930e50c7a`。固定 NPU 输出 [1,4096,13] 有限，最大绝对差 0.034504、平均绝对差 0.0047283、余弦相似度 0.99999934；预热 20 次、200×3 组，含拷贝平均 85.129 ms、纯执行平均 83.429 ms。报告 `docs/evidence/20T/npu/pointnet2_split_elements/benchmark.json`（SHA-256 `0654ee03538973eccdf87c6c51d8377783f15b1f09db0990f01499b23d59f6b1`）。实际 S3DIS 房间评价随后进行。

20T-A 完成 GatherElements 版 S3DIS Area 5 `office_1` 单房间点云 816136 点、619 块，11 个实际标注类别 mIoU 57.0233%，点准确率 80.4892%，NPU 模型推理平均 85.720 ms、P95 87.291 ms。`s3dis_office_1.json` SHA-256 `947764ec9c867ddef06ed3a2dea942bc856ff3caf817ad72aa60a43908b8e349`。GPU参考机 使用同一 ONNX 和点云完成固定输入及单房间评价，CUDA mIoU 57.0177%、点准确率 80.4905%、GPU 推理平均 1.660 ms、CPU 几何平均 88.032 ms，两平台 mIoU 差约 0.0056 个百分点。固定输入 CUDA 节点事件 110，最大绝对差 0.0000190735，主机输入输出平均 0.882 ms、设备输入输出平均 0.725 ms。GPU参考机 报告 SHA-256 `478475729f5eb7603b93c13b0dc8d9c0bb1ddef0534d2173d41e7d538e748f93`（`evidence/pointnet2_split_elements/fixed_benchmark.json`）和 `961b25d26a1e5973014c259922a1beacafd77ddf1a599f5ee69fb3ec97901d45`（`dataset_eval.json`）。

8T-C（8T/16 GB）的独立 GatherElements ATC 转换退出码 0，OM 2648412 字节，SHA-256 `18a58456b8791033a9e72fa7f536791d7f68df3d1d54b72263df9ca7f77b6c1d`，证据位于 `docs/evidence/8T/npu/pointnet2_split_elements/`，随后固定输入和 S3DIS 单房间评价。

8T-C 固定输入基准退出码 0，输出 [1,4096,13] 有限，最大绝对差 0.034504、平均绝对差 0.0047283、余弦相似度 0.99999881；预热 20 次、200×3 组，含拷贝平均 82.210 ms、纯执行平均 80.810 ms。`benchmark.json` SHA-256 `cd8899c9103df9d8644ab9252f826114d48677522a4a9291a862d24e1de36ff7`。NYUv2 和 S3DIS 均使用数据集评价独立记录，当前仅 S3DIS 单房间评价尚在执行。

8T-C 完成 PointNet++ GatherElements 版同一 S3DIS 房间 816136 点、619 块评价（退出码 0），mIoU 57.0233%、点准确率 80.4892%，模型推理平均 81.243 ms、P95 81.437 ms，CPU 几何预处理平均 862.419 ms。20T-A 的 20T 房间报告记录 CPU 几何平均 1019.135 ms；GPU参考机 的同 ONNX CUDA 房间报告为 88.032 ms，各平台几何预处理和神经网络执行独立计时。8T 与 20T 的任务质量指标一致。8T 报告 `s3dis_office_1.json` SHA-256 `5b5fcebc5a2e649f31657e1069c85dea500dc25dbed623533594b4872e114c4f`，房间数据 SHA-256 `b6bc5e1ccda67a29a9c7109c6beac432f5bc50bc403938dc7af375f1dde6db12`。

### 其他候选模型板端结果

| 模型及板型 | ATC、OM | NPU 数值与性能（固定随机输入） | 任务级评价 |
| --- | --- | --- | --- |
| DFNet，20T/24 GB（20T-A） | `observed-pass`，4782190 字节，SHA-256 `66e9c3c854e3048a6a731f46850ff50db51f684c2c5d4452d4e3ecbf699d8612` | `observed-pass`，余弦相似度 0.99999917，最大绝对差 0.00089085、平均绝对差 0.00015207；预热 20、200×3，纯执行平均 83.330 ms，含拷贝平均 87.582 ms | ClearGrasp 真实测试集 113 张，最近邻预填充后透明目标 MAE 0.02367 m、RMSE 0.03039 m，推理平均 86.652 ms |
| DROW3，8T/16 GB（8T-C） | `observed-pass`，3369459 字节，SHA-256 `b6e2c639e62ab5ff1b26092744c7183b1949d1a0f431c7f82e546a30fd460c17` | `observed-pass`，分类和回归余弦相似度分别为 1.0、0.99999917；预热 20、200×3，纯执行平均 362.494 ms，含拷贝平均 362.685 ms，约 2.76 FPS | JRDB 467 帧，AP@0.3 m 29.5242%，AP@0.5 m 45.2971%，平均推理 364.197 ms |
| DR-SPAAM，8T/16 GB（8T-C） | `observed-pass`，9257318 字节，SHA-256 `15f7fe517aec8b2640bb7d7260b0ad43a3cc3efb4b697d9706ae2712d9db13f9` | `observed-pass`，分类、回归、下一帧记忆余弦相似度分别为 1.0、0.99999952、0.99999428；预热 20、200×3，纯执行平均 419.673 ms，含拷贝平均 427.980 ms，约 2.34 FPS | JRDB 467 帧，显式状态连续回送，AP@0.3 m 32.5754%、AP@0.5 m 48.0266%，平均推理 429.136 ms |
| PointNet，8T/16 GB（8T-C） | `observed-pass`，7661255 字节，SHA-256 `333406e8789c02d0b3414312d892407a12b182b7407de46226b82867cf9ecb9e` | `observed-pass`，余弦相似度 0.99999815，最大绝对差 0.186680、平均绝对差 0.026041；预热 20、200×3，纯执行平均 41.359 ms，含拷贝平均 41.537 ms | S3DIS Area 5 office_1 共 816136 点，619 个 4096 点块，单轮投票，11 个有标注类别的 mIoU 51.2487%，点准确率 75.0714%，推理平均 42.086 ms |
| EMSANet，20T/24 GB（20T-A） | `observed-pass`，130596098 字节，SHA-256 `362b3f710f38eee69d0cfe1199b4bfeeb265cfa3df82daaeee64582dfbe82beb` | 五个输出均成功执行且有限；实例中心张量与 PyTorch 参考存在明显偏差，详见下文；预热 20、200×3，纯执行平均 140.570 ms，含拷贝平均 201.325 ms | NYUv2 654 张，语义 mIoU 50.7032%，像素准确率 76.5456%，场景平衡准确率 76.3823%，全景 PQ 41.2509%，朝向 MAE 16.3210°（1341 个匹配实例） |

DFNet 原始报告位于 20T-A 的 `docs/evidence/20T/npu/dfnet/`，其中 `atc.log`、`atc.exit`、`om_sha256.txt`、`benchmark.json` 记录了转换和 NPU 证据。原始 DFNet 模型深度输入是三维 [1,H,W]，导出封装接受 [1,1,H,W]，调用原网络前去除固定通道维。

TransCG 的数据文件访问失败，替代研究对照使用 [ClearGrasp 真实测试集](https://sites.google.com/view/cleargrasp/real-world-dataset)，仅 real-test 的 113 张，深度范围 0.3–1.0 m。第一轮使用上游数据集 `process_data` 默认不进行输入深度预填充，共 289137 个透明目标有效像素，逐图平均 REL 0.76308、δ<1.05 为 6.4467%。误差较大，原始报告 `cleargrasp_real_test.json`。修订版 DFNet 的推理入口默认对缺失深度执行最近邻预填充，后续按这一协议复测并保留两种结果；当前误差不能直接归因于 ATC。

控制端 ONNX Runtime 113 张软件参考复现显示，不预填充时 MAE 0.41394 m、RMSE 0.43353 m；启用最近邻预填充后 MAE 0.02665 m、RMSE 0.03381 m。该对照支持输入预填充缺失是第一轮较大误差的主要因素。该阶段，20T-A 使用对应预填充数据（SHA-256 `5280ec0599ad8065a00f43f8ab17ccc1b5ffb8e18776beb39cc9a2292e11c63c`）完成 DFNet NPU 复测，113 张逐图平均 MAE 0.023671 m、RMSE 0.030392 m、REL 0.044995、δ<1.05 为 67.4901%，推理平均 86.652 ms、P95 90.301 ms。报告 `cleargrasp_real_test_inpaint.json`（SHA-256 `753f89518ca7487bd114a21c0028221898ed239bab5e0a986ac9f245b5e0883c`）。后续实车建议按已验证的预填充输入合同进行独立传感器测试。

PointNet 已验证的是 S3DIS 单个独立测试房间，checkpoint 训练日志明确使用 Area 5 作为测试区域。数据来自 [ETH 托管的 S3DIS 对齐数据集](https://cvg-data.inf.ethz.ch/s3dis/)，只读取该房间的 39 个原始标注文件。采用上游全场景分块和点投票，随机种子 archive。板端原始证据为 `docs/evidence/8T/npu/pointnet/benchmark.json` 与 `s3dis_office_1.json`，整 Area 5 多房间评价仍待完成。

EMSANet 20T 的固定输入报告 `docs/evidence/20T/npu/emsanet_nyuv2_480x640/benchmark.json` 显示五个输出的余弦相似度分别为语义 0.99933434、实例中心 0.45405617、实例偏移 0.99664575、朝向 0.99969441、场景分类 0.99999905。实例中心最大绝对差 0.458676、平均绝对差 0.00130174。控制端 ONNX Runtime 与同一 PyTorch 参考对照中，实例中心最大绝对差仅 0.00000038743，余弦相似度 0.99999988。上述证据将偏差定位到当前 ATC/OM 路径，数值一致性尚待排查，应结合真实数据集全景分割质量以及独立编译精度模式复测。

板端 `atc --help` 显示默认精度模式为 `force_fp16`，提供 `force_fp32` 参数。在现有默认精度 OM 完成评价及 DFNet 预填充复测后，安排 20T-A 独立编译 `emsanet_nyuv2_480x640_force_fp32.om`，验证是否可以改善中心热图偏差。转换能力以实际返回码为准。

独立 `force_fp32` ATC 成功，实际 ACL 固定输入烟雾测试也完成，OM SHA-256 `58940b78cd9d2a6c9ec8e9678d89c971b389318a656b69d28bec3455d5ec7884`。实例中心余弦相似度仍为 0.45400017，最大绝对差 0.458705、平均绝对差 0.00130171，未改善此前的中心热图偏差。语义、偏移、朝向、场景余弦相似度分别为 0.99935311、0.99665260、0.99967939、0.99999988。原始报告位于 `docs/evidence/20T/npu/emsanet_force_fp32/numerical_smoke.json`。该观察表明单独更改全图精度模式不足以解决偏差，仍需定位转换图或具体算子路径；该 FP32 产物未进行完整数据集和性能评价。

默认精度 EMSANet 已 完成 NYUv2 全部 654 张。场景总体准确率 78.8991%，全景 thing PQ 40.4284%，模型推理平均 201.387 ms、P95 205.694 ms，多任务 CPU 后处理平均 710.559 ms。复用上游 NYUv2 类别和实例编号、0.25% 最小实例面积、10 类场景映射和人工朝向标注；后处理按上游阈值 0.1、17×17 NMS、top-64 及像素偏移+最近中心分配执行。控制端以固定输入核对自编后处理与上游全景输出一致率为 100%，PQ 累计量差为 0，实际数据结果按离线多任务评价记录。报告为 20T-A `docs/evidence/20T/npu/emsanet_nyuv2_480x640/nyuv2_multitask_eval.json`（SHA-256 `add515109149120cf317fe0726427c48e87e69a5284a1851d8b880aebd997514`）。

DROW3 在 8T 的原始基准报告为 `docs/evidence/8T/npu/drow3/benchmark.json`（SHA-256 `9063a54dcf7c88d69e8231447e2db306005920995142b688f34638a99ae9e525`）。从 [JRDB 下载站](https://jrdb.erc.monash.edu/dataset/old) 的训练归档中提取上游指定的独立验证序列、3D 标注及点云时间戳，共 478 个真实 1091 束扫描、467 张有标注的对齐帧、3984 个符合上游可见性条件的行人标注；预处理序列 SHA-256 为 `d2b7c7442ebadfd04492a988257f85bbb7e9cda7b404b68ba74ff1628a637530`。DROW3 和 DR-SPAAM 使用同一验证序列评价。

DROW3 完成该序列，关联半径 0.3 m / 0.5 m 的峰值 F1 分别为 34.6331% / 42.9732%，EER 34.4126% / 42.4699%。模型含拷贝推理 P95 365.812 ms；未阈值筛选的 NMS 检测候选 83943 个。单个验证序列结果不代替完整 JRDB 验证集 AP；待补充固定阈值召回、误报及中心定位误差。原始报告 `docs/evidence/8T/npu/drow3/jrdb_sequence_eval.json`。

8T-C 的 DR-SPAAM ATC 成功；该阶段 已完成三组固定输入数值及性能基准，下一帧记忆张量 15640576 字节，最大绝对差 0.01818323、平均绝对差 0.00043683。板端报告 `docs/evidence/8T/npu/dr_spaam/benchmark.json`。该阶段 完成 JRDB 同一序列的全部 467 帧评价；关联半径 0.3 m / 0.5 m 的峰值 F1 为 41.9481% / 51.6359%，EER 为 41.4659% / 51.3554%，推理 P95 430.958 ms。状态输入由上一帧的实际 NPU 输出回送，首次初始化标志置零。原始报告 `jrdb_sequence_eval.json`（SHA-256 `44e7f473f609d19c6d2ff5d2e28f6a9d7f92fb5529dcb9492d49c7a00c9fd9ae`）。按任务安排确认 8T-C 全部本轮进程退出、NPU 使用率 0%，已释放此板，暂停后续模型转换与测试安排。

后用户重新授权使用两块已释放的 8T 板。重新通过 SSH、MAC、USB、NPU 状态和活动进程确认 8T-A、8T-C 无活动的小车驱动或本轮实验进程。恢复并行任务：8T-A 运行 DFNet 8T 的 ATC、真实 NPU 基准和 ClearGrasp 113 张预填充评价；8T-C 运行 EMSANet 8T 全分辨率 ATC、五输出数值及性能、NYUv2 654 张多任务评价。保留前一轮释放记录，并在下文补充独立板端证据。

8T-A 已从 8T-C 取得同为 Ascend310B4 的 ESANet 640×480 OM，SHA-256 核对一致（`ed17f14aebf7fb10a088e57376d8e41d0fda50d175ed4a17711a9f13ded509eb`），在 DFNet 任务后排队进行 8 GB 板的独立运行、性能和完整 NYUv2 评价。

两块 8T 板的独立 ATC 转换均返回 0（`observed-pass`）。DFNet (8T-A) OM 为 4782157 字节，SHA-256 `58815a1ac3d484f98c27ee413b034125abd443f5c0545107afdbb78427357de3`；EMSANet (8T-C) 640×480 OM 为 130596611 字节，SHA-256 `ea8ec2d2530063483dd6c96e0062a6498dee3beee7fd03ca71021c73b382c6be`。两板各自的 `docs/evidence/8T/npu/dfnet/` 和 `docs/evidence/8T/npu/emsanet_nyuv2_480x640/` 保留 `atc.log`、`atc.exit`、`om_sha256.txt` 和系统状态。随后分别启动固定输入 NPU 性能基准。

8T-A 完成 DFNet 固定输入和 ClearGrasp 113 张实测（`observed-pass`）。固定输入余弦相似度 0.99999917，最大绝对差 0.00089085，预热 20 次、200×3 组，纯执行平均 113.658 ms，含拷贝平均 114.234 ms。最近邻预填充下，透明目标 MAE 0.026646 m、RMSE 0.033807 m、REL 0.049849、δ<1.05 为 60.9566%，推理平均 113.795 ms、P95 114.085 ms。报告 SHA-256 分别为 `2057d82841f7bf6feb4a9edb070d8f11e9fc7c16d18f52cb92fa853e1f6bcf2f`（`benchmark.json`）和 `96900b13d10326361e5456aaec2b632698cae238dbb60433e8814177a510dd8c`（`cleargrasp_real_test_inpaint.json`）。与 GPU参考机 同输入的 MAE 0.02665 m 接近。

8T-C 完成 EMSANet 固定输入 NPU 基准（退出码 0）。五个输出均有限，语义、实例中心、偏移、朝向和场景余弦相似度分别为 0.99934715、0.45405480、0.99664563、0.99967468、0.99999905；实例中心最大绝对差 0.458676，与 20T 的偏差一致。预热 20 次、200×3 组，含拷贝平均 230.447 ms、纯执行平均 200.730 ms。`benchmark.json` SHA-256 `949cd283cf6d3fac9228d232aba7b172ecaebef61c4524fc57f0b09da21689ae`。已进入 NYUv2 654 张多任务评价。

8T-C 完成 EMSANet 640×480 NYUv2 全部 654 张多任务评价，退出码 0（`observed-pass`）。语义 mIoU 50.7032%、像素准确率 76.5456%、场景总体/平衡准确率 78.8991%/76.3823%、全景 PQ 41.2509%、thing PQ 40.4284%、朝向 MAE 16.3210°（1341 个匹配实例），与此前 20T 的同数据集指标一致。推理平均 229.907 ms、P95 230.716 ms，CPU 后处理平均 618.593 ms。报告 `nyuv2_multitask_eval.json` SHA-256 `a1f0f4345f3430d3110a72a2405532af37ea9af6608cacf8567d41896cff245a`。随后 8T-C 启动 PointNet++ GatherElements 的独立 8T 转换与单房间评价。

8T-A 完成 ESANet 全分辨率固定输入 NPU 基准（`observed-pass`，使用 8T-C 已转换的 8T OM）。像素 argmax 一致率 99.9346%，余弦相似度 0.99999914；预热 20 次、200×3 组，首次推理 188.197 ms、含拷贝平均 185.192 ms、纯执行平均 158.949 ms。报告 `docs/evidence/8T/npu/esanet/esanet_npu_bench_480x640_8gb.json`，SHA-256 `e1b50fdae40c15fccaea245b510f99683636e254275a584363fea67ad4a65451`。按任务安排完成当前 654 张评价后停止分配 8T-A。

8T-A 完成上述 ESANet 全分辨率 NYUv2 654 张评价（退出码 0），mIoU 50.3129%，像素准确率 76.6845%，推理平均 184.965 ms、P95 185.895 ms，离线全流程平均 410.590 ms。`esanet_nyuv2_eval_480x640_8gb.json` SHA-256 `7e54b5f780b54afb4c0e606cf769a992c74f802f10e4e8487b4c4a6f9212c5f1`。已确认本轮转换与推理进程退出，NPU 利用率 0%，按任务安排释放 8T-A。

### 新上线设备核查

后扫描本地网络 SSH 服务，确认 .96 是 8T-C 的无线 IP，.97 是 20T-A 的无线 IP；.116 的 USB 枚举存在 Orbbec Astra S（`2bc5:0402`）和三路 USB 串口，登记为实车设备，只执行只读身份查询。

重新扫描时 DHCP 无线地址发生变化。根据板端网卡标识确认 8T-C、20T-A 和 20T-B 仍为原登记设备，未重复计入设备数。

| 设备代号 | 设备及网卡代号 | 软件与功能实测 | 状态 |
| --- | --- | --- | --- |
| `20T-B` | Ascend310B1 / 20T / 24 GB；eth0 `网卡-07`，eth1 `网卡-08`，wlan0 `网卡-04` | CANN 8.0.0，组件 Version 7.6.0.1.220，驱动、npu-smi 25.2.0；`ascend` Python 3.9.25、ABI `cpython-39-aarch64-linux-gnu`；PyACL 初始化、设备枚举、上下文创建、释放均返回 0。DFNet 20T 已知 OM 单次实际推理输出有限，最大绝对差 0.00089085，余弦相似度 0.99999803 | `observed-pass`，Health: Alarm；无深度相机；单次推理报告 `docs/evidence/20T/npu/new_board_smoke/dfnet_smoke.json`，SHA-256 `6033107e572196cc4c36c7307dee07dca3a44740f49411118c80c9be02bfad7e` |
| `8T-B` | Ascend310B4 / 8T / 8 GB；eth0 `网卡-10`，wlan0 `网卡-02`（未启用） | CANN 8.0.0，组件 Version 7.6.0.1.220；驱动、npu-smi 25.2.0；用户确认后使用公版出厂账号登录并追加现有调试公钥，免密验证成功；USB 未枚举深度相机或 USB 串口 | `observed-pass`，Health: Alarm；`ascend` Python 3.9.25、案例依赖包导入、ATC 最小模型及 DFNet 实际 OM 推理均通过 |

20T-B 原先缺少 `~/Ascend310B` checkout，本次在指定 case6 路径保存已核验的同 SoC DFNet OM、固定输入和最小推理脚本，作为离线功能验证证据。

经授权在 8T-B 新建统一 `ascend` conda 环境（Python 3.9.25），安装 NumPy 1.26.4，使用 8T-A 已核验的同 SoC DFNet OM 进行单次实际 PyACL 推理，退出码 0，输出 [1,240,320] 有限，余弦相似度 0.99999917、最大绝对差 0.00089085。报告 `docs/evidence/8T/npu/new_board_smoke/dfnet_smoke.json`，SHA-256 `ce597626a279fdd306656c3e67b4a16bb44485d0b0d75a360ba774697a838f4e`。随后安装 case6 `requirements.txt` 及 CANN 8.0 锁定的必要依赖，保留安装日志和包检查结果。

8T-B 完成案例所需的 NumPy、OpenCV、ONNX、ONNX Runtime、Pillow、PyTorch、torchvision、Gradio、pytest 版本及导入检查，`PYTHONNOUSERSITE=1` 已生效，ABI 为 `cpython-39-aarch64-linux-gnu`。首次 Gradio 导入因 `huggingface_hub` 版本不匹配失败，按现有 CANN 8.0 依赖锁固定为 0.36.2 后复测退出码 0。`pip check` 报 CANN `op-compile-tool` 声明的 `getopt`、`inspect`、`multiprocessing` 缺少 pip 分发包，实际均成功从 Python 3.9.25 标准库导入。构造固定 1×16 FP32 Add ONNX，ATC 及真实 OM 推理均退出码 0，与 NumPy 参考最大绝对差 0。原始报告 `docs/evidence/8T/npu/new_board_smoke/compiler_smoke.json`（SHA-256 `ea25a8b73e1b0baa5cc57b840664fab289336e86d4c20b32a0c5ae8bc6212b60`），OM SHA-256 `719aec1044367b963b501561bde141b6b748ad7d46423a20debceab570591807`。功能检查完成后 NPU 利用率为 0%。

### GPU参考机 软件参考服务器

起加入 GPU参考机（SSH 别名 <GPU参考机SSH别名>，主机 <GPU参考机>）用于软件参考推理。实测 RTX 5090 D，显存 32607 MiB，驱动 595.80；现有 `retinaface` conda 环境中 PyTorch 2.10.0+cu128、CUDA 12.8、ONNX Runtime 1.24.4，已枚举 CUDAExecutionProvider。实验工作区为 `~/Documents/Ascend310/workspaces/case6-onnx-reference-archive/`。后续用同一 ONNX 哈希、同一输入与任务数据开展 GPU 软件参考、数值及质量对照，结果独立记录于本节；Ascend OM、ATC 和 PyACL 仍在开发板执行。

已同步并逐个核对八份 ONNX、PyTorch 固定输入参考张量及与各板相同的数据集。GPU 基准采用 CUDAExecutionProvider、`use_tf32=0`，预热 20 次、200 次×3 组。每个模型由 ORT profiling 验证 CUDA 节点实际执行；主机输入输出传输和 CUDA I/O Binding 的设备侧执行分别测量，原始证据在服务器 `evidence/<model>/fixed_benchmark.json`。

| ONNX 模型 | CUDA 节点事件 | 含主机输入输出平均耗时（ms） | CUDA I/O Binding 平均耗时（ms） | 与 PyTorch 参考最大绝对差 |
| --- | ---: | ---: | ---: | ---: |
| ESANet 640×480 | 483 | 15.1348 | 11.3731 | 0.0000438690 |
| ESANet 320×160 | 483 | 9.7435 | 8.7294 | 0.0000343323 |
| DFNet 320×240 | 339 | 4.2474 | 4.1599 | 0.0000005364 |
| FDCT 320×240 | 213 | 2.5372 | 2.4446 | 0.0000039935 |
| DROW3 | 31 | 1.8854 | 1.7658 | 0.0000286102（分类），0.0000018775（回归） |
| DR-SPAAM | 59 | 4.8437 | 2.9694 | 0.00005341（分类）、0.00000296（回归）、0.00003862（下一帧记忆） |
| PointNet | 63 | 1.1905 | 1.1434 | 0.00013733 |
| PointNet++ 分离几何路径 | 94 | 0.8013 | 0.6478 | 0.00001907 |
| PointNet++ axis0 布局 | 118 | 0.8457 | 0.6819 | 0.00001907 |
| PointNet++ GatherElements 布局 | 110 | 0.8819 | 0.7249 | 0.00001907 |
| EMSANet 640×480 | 608 | 19.1147 | 14.6244 | 语义 0.00004292、中心 0.00000122、偏移 0.00000051、朝向 0.00000243、场景 0.00000167 |

十个固定输入基准全部退出码 0，profiling 均只记录 CUDAExecutionProvider 节点事件，未记录 CPUExecutionProvider 节点执行。EMSANet 实例中心的 CUDA ONNX 参考与 PyTorch 一致（最大绝对差约 1.22×10⁻⁶），进一步确认 Ascend 的中心热图偏差发生在当前 OM 路径。

| 相同样本的 GPU ONNX 参考 | 任务质量 | 参考 NPU 实测及差异 |
| --- | --- | --- |
| ESANet 640×480，NYUv2 654 张 | mIoU 50.3009%，像素准确率 76.6822%，平均推理 16.246 ms | NPU mIoU 50.3129%，相差约 0.012 个百分点 |
| ESANet 320×160，NYUv2 654 张 | mIoU 20.8841%，像素准确率 53.3214%，平均推理 10.915 ms | 8T NPU mIoU 20.8959%，相差约 0.012 个百分点 |
| DFNet，ClearGrasp 113 张，无预填充 | MAE 0.41394 m，RMSE 0.43353 m | 20T NPU MAE 0.40705 m |
| DFNet，ClearGrasp 113 张，有预填充 | MAE 0.02665 m，RMSE 0.03381 m，平均推理 4.250 ms | 8T NPU MAE 0.02665 m、RMSE 0.03381 m；20T NPU MAE 0.02367 m、RMSE 0.03039 m |
| FDCT，ClearGrasp 113 张，无预填充 | MAE 0.02475 m，RMSE 0.03163 m，平均推理 4.805 ms | 8T、20T NPU MAE 均为 0.02482 m，RMSE 均为 0.03169 m |
| FDCT，ClearGrasp 113 张，有预填充 | MAE 0.02252 m，RMSE 0.02883 m，平均推理 5.052 ms | 8T、20T NPU MAE 均为 0.02249 m，RMSE 均为 0.02882 m |
| PointNet，S3DIS Area 5 office_1 | mIoU 51.2538%，点准确率 75.0636%，平均推理 1.579 ms | 8T NPU mIoU 51.2487%，点准确率 75.0714% |
| PointNet++ CPU 几何 + GatherElements CUDA ONNX，同一 S3DIS 房间 | mIoU 57.0177%，点准确率 80.4905%；GPU 推理平均 1.660 ms，CPU 几何平均 88.032 ms | 8T、20T NPU mIoU 均为 57.0233%、点准确率 80.4892%；模型推理分别为 81.243 ms、85.720 ms |
| DROW3，同一 JRDB 467 帧 | AP@0.3 m 29.5626%，AP@0.5 m 45.2778%，平均推理 2.324 ms | 8T NPU AP 分别为 29.5242%、45.2971% |
| DR-SPAAM，同一 JRDB 467 帧，状态回送 | AP@0.3 m 32.5860%，AP@0.5 m 47.9964%，平均推理 5.631 ms | 8T NPU AP 分别为 32.5754%、48.0266% |
| EMSANet，NYUv2 654 张 | 语义 mIoU 50.9715%，像素准确率 76.7223%，场景总体/平衡准确率 79.0520%/76.4570%，全景 PQ 41.9457%，thing PQ 41.1816%，朝向 MAE 16.3916°（1354 个匹配实例），平均推理 20.591 ms | 8T、20T 独立 NPU 结果均为语义 mIoU 50.7032%、全景 PQ 41.2509%、朝向 MAE 16.3210°（1341 个匹配实例）；与 CUDA mIoU、PQ 分别相差 0.268、0.695 个百分点 |

数据集评价报告为服务器 `evidence/<model>/dataset_eval.json`，包含模型、数据哈希和样本数。数据集推理时间包含主机输入输出且保留首次执行开销，固定输入基准另有预热协议。

八个 ONNX 模型的数据集评价均已完成。GPU参考机 首次 JRDB 评价因现有环境缺少 scikit-learn 的 `auc` 函数中止，随后在离线实验脚本中使用等价的 NumPy 梯形积分计算单调召回曲线面积，保留上游检测匹配逻辑；两个模型复测退出码均为 0，未改动服务器 conda 环境。GPU 与 Ascend 同输入、同数据集的语义分割和雷达 AP 可直接作软件参考精度对照。

新增的 PointNet++ GatherElements 和 axis0 布局均已独立完成固定输入与 S3DIS 同一房间的数据集评价。三种 PointNet++ ONNX 布局在 GPU参考机 的 mIoU 均为 57.0177%、点准确率均为 80.4905%。axis0 版 GPU 推理平均 1.602 ms、CPU 几何平均 87.636 ms，报告 `evidence/pointnet2_split_axis0/dataset_eval.json` SHA-256 `f8873a1a454bcfef367153d8eaeecdcdbc14d1b7c26c487ef755a77520668c62`。服务器实际清点 10 份固定输入基准及 10 份数据集评价，包含原始八个固定形状 ONNX 与两种等价 PointNet++ 布局改写，全部完成。GPU 利用率复核为 0%，显存 414/32607 MiB。

| 模型 | 阶段状态 | 当时尚需完成 |
| --- | --- | --- |
| ESANet | 8T、20T 全分辨率均完成转换、数值、654 张评价及性能，8T-A 已完成完整 ONNX 软件数据集基线 | SUNRGB-D 权重对照；实车 G、H |
| DFNet | 8T/8 GB、20T/24 GB 已分别完成转换、NPU 数值、性能及 ClearGrasp 113 张预填充对照 | TransCG 官方测试集评价；实车 |
| DROW3 | 8T 已完成固定 cutout ONNX、ATC、数值、性能及 JRDB 独立序列评价 | 更多 JRDB 序列和 M10P 实车 |
| DR-SPAAM | 8T 已完成显式时序状态合同、ONNX、ATC、性能及 JRDB 状态回送序列评价 | 更多 JRDB 序列和 M10P 实车 |
| PointNet / PointNet++ | PointNet 8T 完成转换、数值、性能及 S3DIS 单房间评价；PointNet++ GatherElements 8T、20T 均完成转换、数值、固定输入性能及同一单房间评价 | Area 5 全区域；真实 RGB-D 点云实车 |
| EMSANet | 8T/16 GB、20T/24 GB 已分别完成五输出 ONNX/ATC/NPU 基准及 NYUv2 654 张多任务评价；20T force_fp32 数值复测已完成 | 中心热图偏差定位；实车 |

后续在三块测试板上继续阶段 A–F，完成每种目标 SoC 的独立验证后，将已验证的匹配 OM、推理适配器和配置部署至实车板进行阶段 G–H。

本轮已启动的离线模型转换、固定输入基准及所选数据集评价全部结束。复核 20T-A、8T-C、8T-B、20T-B 四块测试板，NPU 利用率均为 0%，未发现本轮 ATC、模型基准或数据集评价进程。8T-A 此前已按任务安排释放；实车板未参与本轮模型转换。仍待扩大数据集范围及完成实车 G–H 的项目见上表。

## 大范围数据集精度与性能对照

本轮 后重新启用四块专用测试板，按硬件 MAC 核对身份并确认无 Astra S USB 设备。沿用 CANN 8.0.0、驱动 25.2.0 和 `ascend` Python 3.9.25。实车板与已释放的 8T-A 不参与。

| 设备 | 本轮任务 |
| --- | --- |
| Ascend310B4 / 8T / 8 GB (8T-B) | S3DIS Area 5 的 PointNet、PointNet++ |
| Ascend310B1 / 20T / 24 GB (20T-A) | PointNet 独立转换及 S3DIS Area 5 的 PointNet、PointNet++ |
| Ascend310B4 / 8T / 16 GB (8T-C) | JRDB 十个独立验证序列的 DROW3、DR-SPAAM，随后 DFNet 官方 TransCG 测试集 |
| Ascend310B1 / 20T / 24 GB (20T-B，原 20T-B) | DROW3、DR-SPAAM 独立转换及 JRDB 十序列，随后 DFNet 官方 TransCG 测试集 |
| GPU参考机 RTX 5090 D | 对同一预处理资产顺序运行对应 CUDA ONNX 模型，记录模型推理和必要的 CPU 预处理耗时 |

已取得 S3DIS 官方对齐版本 Area 5 全部 68 个房间，共 78589348 点。由 ETH 公共 ZIP 按房间下载所需压缩区间并逐条检查 CRC。`hallway_6/Annotations/ceiling_1.txt` 第 180389 行的两个颜色值 `185` 与 `187` 之间存在 NUL 分隔符，修复为标准空格后保留该行的完整六列和全部点。统一房间清单 `data/s3dis/area5_rooms/manifest.json` SHA-256 `d33d0399980040b1e7c7868adf6815a5e9bbc5f618fdc9a84dfe29b98066eb77`，每个房间使用同一随机种子 archive、4096 点块和单轮投票，跨房间累加混淆矩阵计算全区域 mIoU。

PointNet++ 全区域需要大量 CPU 几何计算。保留上游 PyTorch 距离、索引及插值合同，将最远点采样循环和球邻域按索引选取改为等价的 CPU C++ 实现，三平台各对 24 个真实点块验证所有几何张量及随机状态逐元素一致。8T/8 GB、20T/24 GB、GPU参考机 的小规模几何复测平均耗时分别为 375.705、448.957、53.027 ms；对应原始实现 918.958、1192.661、95.276 ms，属于同设备同协议探索性几何测试。原始报告 `pointnet2_geometry_check_v2.json`（8T `fe4660e3f13229ec841335c971b1f45c125c264415aeebbcfbf7c055357c3fa7`，20T `da6c77c9b1b0d3215b4330dd78bbc70ad934338f8badbc0cdd35ca50f6dfecef`，GPU参考机 `20f732a07e475f3b0c49c8ac4faf6c9d26e3040cb1669869f64b26aa14ca38e4`）。GPU参考机 按相同采样协议预计算 PointNet++ 17 个直接输入和回投索引，按房间分块同步到两板。缓存样本与重新计算的索引及全部 17 个输入张量复核一致。全区域 NPU 推理计时使用共享模型输入，CPU 几何时间另记录为 GPU参考机 预处理；各板独立实际端到端几何耗时仍参考前述单房间与等价性试验，不将预计算耗时算作板端 NPU 执行。

为减少共享几何文件传输量，后续只同步无损压缩的采样中心索引、邻域索引、插值索引和 FP32 权重。使用原始点块在板端重建相对坐标；每块首先校验共同的点输入与投票索引 SHA-256。GPU参考机 对 16 个已缓存真实块验证重建后的 17 个输入均逐位一致，8T-B 的 `Area_5/WC_1` 606 块也已通过全部输入点云及投票索引哈希验证。每房间完成后保留原始评价和几何清单，并回收板端暂存的派生几何批次。

GPU参考机 已完成 Area 5 全部 68 个房间的 PointNet++ 共享几何生成，共 65898 个 4096 点块，覆盖 78589348 个原始点。约 7.9 GiB 的压缩几何资产存于 GPU参考机 `data/s3dis/pointnet2_compact_cache/`，汇总清单 `geometry_manifest.json` SHA-256 `55ca093d1b05339ed52b6d6792e845977b198f2f90615925507bdc38e1c1d758`，每房间包含各分块 SHA-256 及原始房间/输入点云/投票索引校验值。

8T/8 GB 8T-B 的 PointNet Area 5 全区域评价退出码 0，68 个房间、78589348 点、65898 块；mIoU 43.1756%，点准确率 78.8917%，模型推理平均 42.465 ms，P95 42.603 ms。汇总报告 `docs/evidence/8T/npu/pointnet/extended/summary.json` SHA-256 `e84f78d53645379b767bf91b2c80b78380be1301bfe7ef7380eb67e02a6c1374`。与 GPU参考机 同样本 mIoU 43.1760% 相差约 0.0004 个百分点。随后 8T-B 已进入使用公共输入的 PointNet++ 全区域推理。

20T/24 GB 20T-A 的 PointNet 同 68 房间、78589348 点、65898 块评价完成（退出码 0），mIoU 42.8738%，点准确率 78.4414%，推理平均 32.083 ms，P95 33.057 ms。报告 `docs/evidence/20T/npu/pointnet/extended/summary.json` SHA-256 `b4828023539484d59a5c213364823c7a37eb275c2b25caab5971b9cfb34edd21`。逐房间比较确认两板 68 份原始点云 SHA-256 一致，20T 和 GPU参考机 的全区域 mIoU 相差 0.3022 个百分点，点准确率相差 0.4519 个百分点。`storage_1`、`office_13` 等房间点准确率差异分别约 1.575 和 1.326 个百分点，具体数值偏差原因尚待对同一真实输入块逐层定位。随后 20T-A 转入 PointNet++ 评价。

已取得 JRDB 上游自定义 `_JRDB_TEST_SEQUENCES` 的完整 10 个序列，6920 张有标注的对齐帧、51879 个符合可见性条件的行人标注。统一清单 `data/jrdb/validation_sequences/manifest.json` SHA-256 `6df50161966bc3a2f3cb18275d7ce6783865357735eeae593990ebf8929ec157`。每个序列独立初始化 DR-SPAAM 记忆状态，结合全局置信度排序和逐帧匹配计算整体 AP/F1/EER。每序列独立原始检测结果保留在对应 `extended/` 证据目录。

本轮补齐 20T 仪器档位缺少的 PointNet、DROW3、DR-SPAAM 三个 OM。均在 Ascend310B1 上独立 ATC 返回 0，固定 PyACL 输出有限；基准预热 20 次、200×3 组。

| 20T 模型及设备 | OM 字节数 | OM SHA-256 | 固定含拷贝/纯执行均值（ms） |
| --- | ---: | --- | ---: |
| PointNet 20T-A | 7661256 | `4761f777baa3742badf2cf2f7f9e572c542a46b0291ea8456349111d92e77f89` | 31.723 / 31.399 |
| DROW3 20T-B | 3369382 | `155fc5985b179ae2b68eaf6722245b6122019313c4bc1dfbc44aff87bffa586b` | 174.986 / 174.888 |
| DR-SPAAM 20T-B | 9257210 | `366b77cb3921f3eaa08b3d0c06f33375b1bac3efde82d7139c2601f4c23ac703` | 256.238 / 237.571 |

报告 `docs/evidence/20T/npu/<model>/benchmark.json`，SHA-256 分别为 `bbe4bba198bbaf9982d0b25783b7c62750a7c460c8e1a4f409b46e5801c12837`、`dcf569f82b7d1163fde35e3e910ecac722aabd2d856e6d8838665592c67e58be`、`a3e5cb583e4f9356f61886c9ed6b20cff9f36861e92295ed2720d42227ac143b`。三者固定输出均保留数值误差，PointNet 余弦 0.99999911，DROW3 回归 0.99999917，DR-SPAAM 下一帧状态余弦 0.99999428。

JRDB 全局 AP 统计使用增广路径维护每帧最大匹配。与上游匈牙利匹配方法在 20 组合成样例的所有置信度阈值下精确一致；对 GPU参考机 另一条公开验证序列 真实检测的两种半径 AP、F1、EER 均精确一致。20T-B  完成 DROW3 全部 6920 帧，AP@0.3/0.5 m 分别为 76.1908%/82.8639%，模型推理 176.314 ms、P95 176.994 ms。汇总报告 SHA-256 `34199468cae01fc4a4ce92b98d95f74a4eff3f54ed308b73da17b53d1767e76f`。8T-C 在已保存第五序列证据后切换至等价统计并继续，其前五序列的设备推理数据复用原始检测文件。

8T-C 的 8T DROW3 全 10 序列评价完成，6920 帧、51879 标注、1281931 检测，AP@0.3/0.5 m 分别为 76.1908%/82.8639%，与 20T 同数据集完全一致；F1 峰值分别为 72.8066%/75.4488%，EER 分别为 72.4243%/75.2848%。模型推理平均 363.284 ms、P95 364.924 ms。8T 汇总 SHA-256 `61caadae4400a532d1830e6c60f594c5b9863e7f227158282929a04dc4595f13`，当前已转入 DR-SPAAM 全序列评价。

GPU参考机 的四项扩展测试均已完整完成：JRDB 两模型各 6920 帧，S3DIS 两模型各 68 房间、65898 块。PointNet++ 的全区域 CUDA mIoU 52.8883%、点准确率 83.2326%，模型推理平均 1.394 ms、等价 CPU 几何平均 51.917 ms。GPU参考机 四个 `evidence/<model>/extended/summary.json` SHA-256 分别为 DROW3 `3c6543a1c06047fbf67dfe4f9fd5840b7db78dc9139acf67786502e5463a0f56`、DR-SPAAM `e46d71fdf30aca36d5fb2921be4f7fb609331c117d09d2c5df9786badf9c9f0f`、PointNet `ad85d441aee9e1056313a2024f08d0d2e8b60039297d2de0be49d76130091173`、PointNet++ `55c14edb9ecc2ef42190987f2ae780cf5116c507eeb87d364e66eb5eae372378`。GPU参考机 随后按队列进入官方 TransCG DFNet 评价。

20T-B 的 20T DR-SPAAM 全 10 序列评价结束，6920 帧、51879 标注、1312612 检测，AP@0.3/0.5 m 分别 78.4731%/84.8516%，F1 峰值 75.6203%/78.7395%，EER 75.5990%/78.7255%。模型推理均值 255.013 ms、P95 259.006 ms，报告 SHA-256 `02fd929cf711d8c0da8e175879f759a58176d0fc2cb190a13f4cb7e9c0b756b5`。同样本的 5090D AP 分别 78.4772%/84.8561%，差约 0.0041/0.0045 个百分点。20T-B 已进入 DFNet 官方 TransCG 实测。

TransCG 官方元数据明确测试划分含 52 个场景、23524 张样本（D435 11766、L515 11758）。重新测试 Google Drive 大文件直链的 HTTP Range，已成功取得 ZIP 内容及测试场景元数据，按存储顺序连续的有效视角批次读取需要的颜色、原始深度、真值和透明对象掩码，并复用官方 320×240、0.3–1.0 m、最近邻预填充及每相机深度裁剪规则。测试集资产获取进行中。

官方 Google Drive 已生成 259 批次、5010 张样本后返回 `Quota exceeded` 下载页。已核对 [fusinjay/transcg](https://huggingface.co/datasets/fusinjay/transcg/tree/f667995c1d6dfc5438006f24bf05eae0e7d74ea9) 和 [kronecker0122/transcg](https://huggingface.co/datasets/kronecker0122/transcg/tree/1c061dffe9b021d3ba02efb0ea51478cfdc9f668) 的固定 revision，14 份 ZIP 的 LFS 大小及 SHA-256 元数据完全一致，与本地官方 `transcg-info.zip` 的 156511163 字节和 SHA-256 `168edc435e297da64677d75b225d50ccc08f0ee4521ee2f1bbbce46f535cfa22` 相符。剩余批次由前者固定 revision 的公开原始 ZIP 镜像按区间读取，逐项核对 ZIP CRC，原有官方批次继续沿用。完整 ZIP 未全部下载，镜像 LFS SHA-256 属于来源元数据，所使用批次另行核对文件 SHA-256。

镜像与官方来源交叉验证：独立从固定镜像重新生成已由官方源取得的 `scene005_persp000.npz`（20 张），RGB、深度、真值、掩码和全部归一化字段逐元素完全一致，两个独立产物的 SHA-256 均为 `f82fefa5dbe7d13d58dd2d5e213ec9bb7dcc87607e516789eb653a5ef9caa88d`。

TransCG 全部 1213 批次、23524 张官方测试样本已取得并预处理完成，完整清单 SHA-256 `7fca9c2513d4ac256f2284b8e438f3916f42da6103950549c18e1d95c98affba`，失败数为 0。8T-C 已同步完整数据，GPU参考机 正补同步，20T-B 随后 SSH 握手暂时无法完成，待网络恢复后补齐剩余批次并继续评价；此前已获得的 23164 张结果保留。

两块 20T 板重启后重新通过 SSH 和 MAC 确认设备身份：20T-A 有线地址未变（无线 20T-A），20T-B 无线地址未变。两板均识别 Ascend310B1、24 GB 配置、CANN 8.0.0、驱动 25.2.0，NPU Health 为 Alarm。20T-A 已从 PointNet++ 的 23/68 个完整房间报告接续 S3DIS Area 5 测试，随后执行 SUNRGB-D；20T-B 已具备完整 1213 批 TransCG 数据，从已保存的 23164/23524 张结果恢复 DFNet 评价。两板的恢复进程均已启动。8T-C 的 TransCG 23524 张已跑完，现启动 ESANet SUNRGB-D ATC；8T-B 继续 PointNet++ 评价。各项最终结果以设备汇总报告为准。

按任务安排暂时释放 20T-A（20T/24 GB）和 8T-C（8T/16 GB）供其他任务使用。已停止本轮 20T-A 的 PointNet++ 及后续 SUNRGB-D 队列、8T-C 的 ESANet SUNRGB-D ATC，停止面向两板的同步、轮询和未完成对照统计。保留 20T-A 的 23 个房间报告、8T-C 的完整 TransCG 报告，以及此前各项已测结果；暂缓两板剩余测试直至用户重新安排。当前 8T-B、20T-B 与 GPU参考机 负责剩余在途任务；20T-B 恢复时逐批重读已完成的报告，阶段性汇总的样本计数会在校验期间重新累加。

20T-B 的 DFNet 官方 TransCG 测试集 1213 批、23524 张已全部完成，退出码 0。透明目标 MAE 0.014123 m、RMSE 0.019299 m、REL 0.029215，模型推理均值 86.592 ms、P95 88.658 ms；汇总报告 SHA-256 `6f5619c94455bf7d93104c36db13409d33d05a187e2a915c3f0264ef6fb4fe3e`。8T-B 的 PointNet++ 已完成 40/68 个房间，继续剩余房间推理。GPU参考机 已完成扩展数据集的 ONNX 对照。

按新的实验分配重新启用 8T-A（Ascend310B4、8 GB、CANN 8.0.0、驱动 25.2.0、Python 3.9.25），通过 MAC `网卡-09` 确认身份，USB 枚举未见深度相机。8T-A 启动 8T ESANet SUNRGB-D ATC，后续依次完成两种 SUNRGB-D 权重的固定输入基准及官方 5050 张评价；8T-B 继续既有 PointNet++ 的完整 Area 5 评价；20T-B 启动 20T SUNRGB-D 两模型的 ATC 和固定输入基准，并排队独立完成 PointNet++ 转换、基准及三维数据集评价。20T-B 的 ascend 环境缺少仓库锁定的 PyTorch 后处理依赖，SUNRGB-D 数据集评价等待安装批准；PointNet++ 共享几何路径仅调用上游 NumPy 整房间采样类，单独提取该类原文以便在 20T-B 独立评价，仍逐批检查原始房间、模型输入和点索引的 SHA-256。模型转换及数据同步先行。新板的精度与性能以各自设备报告为准，20T-A 之前的 23 个 PointNet++ 房间报告保留为独立历史结果。20T-A 与 8T-C 继续保留给其他任务，本轮不访问两板。

用户明确禁止在开发板安装 PyTorch。取消 20T-B 的 PyTorch 安装及等待流程；已将 SUNRGB-D 的语义双线性插值、实例最近邻缩放、17×17 最大池化与中心筛选、PQ 后处理改为 NumPy、OpenCV、SciPy，模型推理仍通过 PyACL 执行。GPU参考机 使用两种 ONNX 各 24 张官方测试样本核对旧、新后处理，每种模型 7,904,464 个语义像素中仅 1 个类别标签不同（浮点插值舍入差异）；EMSANet 实例输出像素、匹配统计和朝向结果一致，4 组含并列最大值的合成热图及 4 组最近邻尺寸验证完全一致。对照报告位于 GPU参考机 工作区 `evidence/sunrgbd_cpu_postprocess_equivalence.json`，SHA-256 `ec435c78040572bbd3c4a56e65b9b67aa5dcf797183b88cebb60c900d5a37e70`。8T-A 已从此前 900 张报告恢复，累计 960 张，其中 60 张采用无需 PyTorch 的新后处理；报告分别记录两种后处理的样本数和时间，进程映射中未加载 libtorch。20T-B 两个 SUNRGB-D 模型 ATC 均成功，后续使用新的评价程序，PointNet++ 仍使用共享几何输入。此次未在任何板上安装 PyTorch。

三块测试板任务持续运行，8T-A 和 20T-B 已完整同步 SUNRGB-D 官方测试集 253 批、5050 张。8T-A ESANet 累计 4220/5050 张，实测推理均值 182.983 ms，剩余约 5 分钟，后续执行 EMSANet 独立 ATC、基准和官方测试集评价。8T-B PointNet++ 累计 60/68 房间、61645/65898 个推理块，均值 80.615 ms，剩余 4253 块纯模型推理约 5.7 分钟，计入房间预处理与同步预计 10–20 分钟。20T-B 已完成两种 SUNRGB-D 和 PointNet++ 的独立 ATC 与固定输入基准，ESANet 累计 760/5050 张，推理均值 143.304 ms，后处理均值 231.086 ms，预计约 30 分钟完成。之后依次执行 EMSANet 5050 张以及 PointNet++ 68 房间；其固定输入含拷贝平均约 184.3 ms、86.5 ms。按当前处理速度与共享几何同步开销估算，8T-A 尚需约 1–2 小时，20T-B 尚需约 4–5.5 小时。以上时间为动态估算，EMSANet 的完整数据集后处理速度尚待实际测量。自动汇总继续每约 120 秒更新；20T-A、8T-C 保持暂停。

8T-A 完成 ESANet SUNRGB-D 官方 5050 张评价，退出码 0，mIoU 48.1761%、像素准确率 81.5990%，推理均值 182.959 ms、P95 183.790 ms。原始汇总 SHA-256 `3f676cd65961f646d27de04bb3b5fe4d13ca9a2a239dc116f54ce3e299ff4830`；其中原后处理 900 张，NumPy/OpenCV/SciPy 后处理 4150 张。该板正在执行 EMSANet SUNRGB-D ATC，尚需其转换、固定输入基准和完整评价。8T-B 已完成 PointNet++ 全 Area 5，68 房间、65898 块、78589348 点，退出码 0，mIoU 52.8827%、点准确率 83.2291%，推理均值 80.615 ms、P95 80.851 ms；原始汇总 SHA-256 `560f347e02e552d27c9f15bf3fd8b866dafbcd42dc2f3237c4001a996a96cbbe`。随后补做 8T-B 上 PointNet、PointNet++ 同板固定输入性能，预计约 3 分钟。20T-B 的 ESANet 已完成 2320/5050 张，推理均值 143.310 ms，预计约 20 分钟完成，随后执行 EMSANet 与 PointNet++ 全量评价。预计 8T-A 还需约 1–1.5 小时，20T-B 约 3.5–5 小时，完整数据集速度和数据同步开销将继续实测校正。自动汇总新增当前测试板固定输入基准表。

本轮同步准备 SUNRGB-D 官方测试划分的备选权重对照。已确认官方数据与工具箱 ZIP 均完整取得，`SUNRGBD.zip`（6885481608 字节，SHA-256 `1a6dbf2a1c9044c4805a35ee648d616ea39a231fd5bd6f77e84cd2b8287fe41c`）、`SUNRGBDtoolbox.zip`（570324301 字节，SHA-256 `946ee4dada878d508bcc0b754066c6d20e80160563d0277782cddaaee7b6e193`），官方 3D 标注 `SUNRGBDMeta3DBB_v2.mat` SHA-256 `0f8c97ab95630d2461212ffc9589facb8cf3444cafab4c6d93d97541b347e36b`。ESANet/EMSANet 的 SUNRGB-D 37 类官方权重已取得并完成固定形状 ONNX 导出，本轮另行准备官方 5050 张测试集及 EMSANet 原始 `emsanet` 实例注释口径。

| SUNRGB-D 权重 | ONNX 字节数 | 权重 SHA-256 | ONNX SHA-256 |
| --- | ---: | --- | --- |
| ESANet-R34-NBt1D | 187612357 | `80a058a90b81b0ec7c381a452d374d39aa4b917ff3c4b1abb9e76b501e44744e` | `c1336ea556e4e760a53aef869e01ff40ac63612d065d3f780ecd3255e9caa081` |
| EMSANet-R34-NBt1D | 253804317 | `5a4f9ce38cbb77147ec675b138c651671ab147e6829c7e3be90fd6339c3e75f6` | `3fb1ead5068b49184edb635bfd74ce3f3c90912e48d041f24fa6e56e525289c2` |

两个 SUNRGB-D ONNX 均为 RGB [1,3,480,640]、Depth [1,1,480,640]；ESANet 输出 37 类语义，EMSANet 输出 37 类语义、实例中心/偏移、朝向及 10 类场景。原始深度采用上游保留的编码值，归一化均值 19025.14930492213、标准差 9880.916071806689。8T/16 GB 8T-C 和 20T/24 GB 20T-A 排队进行各自独立 ATC 与同样本数据集评价；GPU参考机 排队运行同一 ONNX 及预处理批次。

SUNRGB-D 原始元数据部分路径包含空分隔段，旧预处理首次读取这些样本失败；同时检测到少数无符号 NumPy 朝向分量取负时溢出。采用与上游路径连接和 Python 列表数值转换一致的处理，重新生成全部批次。在任何 SUNRGB-D NPU/GPU 评价开始前已将早期派生批次移入临时隔离目录，后续各平台统一使用修订后的输入与标签。

SUNRGB-D 官方 test 5050 个不同样本、253 个批次全部生成，文件合计 3501493225 字节，统一清单 `data/sunrgbd/official_test_batches/manifest_complete.json` 带每批 SHA-256 与样本统计，完整测试索引唯一性校验通过。使用上游 legacy `emsanet` 3D 框匹配算法生成实例、类别和朝向目标，并保留原始大小语义标注；场景类按 SUNRGB-D 室内 10 类映射。该阶段 完成 8T-C、20T-A 和 GPU参考机 同步，三台对应 `manifest.json` 与本地最终清单 SHA-256 均为 `fcaaa6bb5dfbd87f9ecbea25baadcb0b88fa6d3248a5d90ca22dbc131c36435e`。

<!-- BEGIN EXTENDED_CAMPAIGN_LIVE -->

实测汇总（本轮，UTC+8，最终报告补录）。8T-B 的固定输入报告已补录，8T-A 和 20T-B 的 SUNRGB-D 两模型均已全量完成。20T-B 的 PointNet++ 已完成全区域评价。历史暂停板的部分样本以累计单元数及集合摘要为准；集合摘要一致的行可直接对照。模型推理时间为含主机输入输出的逐样本平均，设备侧与 CPU 预处理时间分别记录。

| 模型 | 实测平台 | 已完成范围 | 质量指标 | 模型推理均值 | 数据集合摘要 |
| --- | --- | --- | --- | ---: | --- |
| DROW3 | 8T/16 GB 8T-C | 10/10 序列，6920 帧 | AP@0.3 m 76.1908%，AP@0.5 m 82.8639% | 363.284 ms | `48acc6bf3b66` |
| DROW3 | 20T/24 GB 20T-B | 10/10 序列，6920 帧 | AP@0.3 m 76.1908%，AP@0.5 m 82.8639% | 176.314 ms | `48acc6bf3b66` |
| DROW3 | 5090D GPU参考机 | 10/10 序列，6920 帧 | AP@0.3 m 76.2129%，AP@0.5 m 82.8655% | 2.115 ms | `48acc6bf3b66` |
| DR-SPAAM | 8T/16 GB 8T-C | 10/10 序列，6920 帧 | AP@0.3 m 78.4731%，AP@0.5 m 84.8516% | 426.279 ms | `48acc6bf3b66` |
| DR-SPAAM | 20T/24 GB 20T-B | 10/10 序列，6920 帧 | AP@0.3 m 78.4731%，AP@0.5 m 84.8516% | 255.013 ms | `48acc6bf3b66` |
| DR-SPAAM | 5090D GPU参考机 | 10/10 序列，6920 帧 | AP@0.3 m 78.4772%，AP@0.5 m 84.8561% | 5.231 ms | `48acc6bf3b66` |
| PointNet | 8T/8 GB 8T-B | 68/68 房间，78589348 点 | mIoU 43.1756%，点准确率 78.8917% | 42.465 ms | `678bce32eda0` |
| PointNet | 20T/24 GB 20T-A | 68/68 房间，78589348 点 | mIoU 42.8738%，点准确率 78.4414% | 32.083 ms | `678bce32eda0` |
| PointNet | 5090D GPU参考机 | 68/68 房间，78589348 点 | mIoU 43.1760%，点准确率 78.8933% | 1.186 ms | `678bce32eda0` |
| PointNet++ | 20T/24 GB 20T-B | 68/68 房间，78589348 点 | mIoU 52.8827%，点准确率 83.2291% | 86.236 ms | `678bce32eda0` |
| PointNet++ | 8T/8 GB 8T-B | 68/68 房间，78589348 点 | mIoU 52.8827%，点准确率 83.2291% | 80.615 ms | `678bce32eda0` |
| PointNet++ | 20T/24 GB 20T-A | 23/68 房间，31804081 点 | mIoU 53.9018%，点准确率 87.4569% | 85.803 ms | `9a18b0310988` |
| PointNet++ | 5090D GPU参考机 | 68/68 房间，78589348 点 | mIoU 52.8883%，点准确率 83.2326% | 1.394 ms | `678bce32eda0` |
| DFNet | 8T/16 GB 8T-C | 23524/23524 张 | 透明目标 MAE 0.01261 m，RMSE 0.01761 m，REL 0.02576 | 114.750 ms | `3d04de9feb3b` |
| DFNet | 20T/24 GB 20T-B | 23524/23524 张 | 透明目标 MAE 0.01412 m，RMSE 0.01930 m，REL 0.02921 | 86.592 ms | `3d04de9feb3b` |
| DFNet | 5090D GPU参考机 | 23524/23524 张 | 透明目标 MAE 0.01261 m，RMSE 0.01760 m，REL 0.02576 | 4.281 ms | `3d04de9feb3b` |
| FDCT | 8T/16 GB | 23524/23524 张 | 透明目标 MAE 0.02227 m，RMSE 0.02747 m，REL 0.04690 | 83.900 ms | `c678d53bf949`（批次索引摘要） |
| FDCT | 20T/24 GB | 23524/23524 张 | 透明目标 MAE 0.02227 m，RMSE 0.02746 m，REL 0.04688 | 60.139 ms | `c678d53bf949`（批次索引摘要） |
| FDCT | 5090D GPU参考机 | 23524/23524 张 | 透明目标 MAE 0.02232 m，RMSE 0.02751 m，REL 0.04700 | 2.578 ms | `c678d53bf949`（批次索引摘要） |
| ESANet SUNRGB-D | 8T/8 GB 8T-A | 5050/5050 张 | 语义 mIoU 48.1761%，像素准确率 81.5990% | 182.959 ms | `7a448764506a` |
| ESANet SUNRGB-D | 8T/16 GB 8T-C | 暂停，未取得汇总 | — | — | — |
| ESANet SUNRGB-D | 20T/24 GB 20T-B | 5050/5050 张 | 语义 mIoU 48.1761%，像素准确率 81.5990% | 143.189 ms | `7a448764506a` |
| ESANet SUNRGB-D | 20T/24 GB 20T-A | 暂停，未取得汇总 | — | — | — |
| ESANet SUNRGB-D | 5090D GPU参考机 | 5050/5050 张 | 语义 mIoU 48.1699%，像素准确率 81.5986% | 15.279 ms | `7a448764506a` |
| EMSANet SUNRGB-D | 8T/8 GB 8T-A | 5050/5050 张 | 语义 mIoU 47.9876%，像素准确率 81.6214%，场景平衡准确率 61.790%，PQ 49.789% | 224.410 ms | `7a448764506a` |
| EMSANet SUNRGB-D | 8T/16 GB 8T-C | 暂停，未取得汇总 | — | — | — |
| EMSANet SUNRGB-D | 20T/24 GB 20T-B | 5050/5050 张 | 语义 mIoU 47.9876%，像素准确率 81.6214%，场景平衡准确率 61.790%，PQ 49.789% | 184.743 ms | `7a448764506a` |
| EMSANet SUNRGB-D | 20T/24 GB 20T-A | 暂停，未取得汇总 | — | — | — |
| EMSANet SUNRGB-D | 5090D GPU参考机 | 5050/5050 张 | 语义 mIoU 48.3871%，像素准确率 81.8308%，场景平衡准确率 61.762%，PQ 50.271% | 19.418 ms | `7a448764506a` |

本地 TransCG 官方测试划分已生成 1213 份预处理批次，文件合计 6.802 GiB；SUNRGB-D 已生成 253 份批次。各板和 GPU参考机 随后同步评测。

原始结果保存在各设备 `docs/evidence/<tier>/npu/<model>/extended/summary.json`、`transcg_official_test/summary.json`、`sunrgbd_official_test/summary.json` 及 GPU参考机 工作区对应 `evidence/` 路径。不同完成范围的阶段性聚合结果随新样本更新。

### 最近三块测试板的固定输入基准

| 实测平台 | 模型 | 含拷贝均值 | 纯执行均值 | 预热 / 每组次数 / 重复组数 |
| --- | --- | ---: | ---: | --- |
| 8T/8 GB 8T-A | ESANet SUNRGB-D | 182.815 ms | 157.293 ms | 20 / 200 / 3 |
| 8T/8 GB 8T-A | EMSANet SUNRGB-D | 243.389 ms | 216.223 ms | 20 / 200 / 3 |
| 20T/24 GB 20T-B | PointNet++ | 86.501 ms | 83.826 ms | 20 / 200 / 3 |
| 20T/24 GB 20T-B | ESANet SUNRGB-D | 146.410 ms | 99.696 ms | 20 / 200 / 3 |
| 20T/24 GB 20T-B | EMSANet SUNRGB-D | 184.317 ms | 139.542 ms | 20 / 200 / 3 |
| 8T/8 GB 8T-B | PointNet | 41.546 ms | 41.375 ms | 20 / 200 / 3 |
| 8T/8 GB 8T-B | PointNet++ | 81.675 ms | 80.175 ms | 20 / 200 / 3 |
| 8T/16 GB | FDCT | 83.733 ms | 83.160 ms | 20 / 200 / 3 |
| 20T/24 GB | FDCT | 58.397 ms | 56.085 ms | 20 / 200 / 3 |

8T-B 的两项基准均返回 0，PointNet 输出余弦相似度 0.99999911、最大绝对差 0.186680；PointNet++ 输出余弦相似度 0.99999934、最大绝对差 0.034504，输出均有限。板端 `docs/evidence/8T/npu/pointnet/benchmark.json` SHA-256 `b4a04275eacbfbc5f9ee454a1162d297f0fcce457244470f2a11bc6ea77bc5a4`；`docs/evidence/8T/npu/pointnet2_split_elements/benchmark.json` SHA-256 `e6ebe816d462d5ba9ab30cb47846a51cf36b55746093c8479875a23e8bd363fb`。固定输入队列已退出，8T-B 释放。

### 三平台已共同完成的相同样本对照

本表仅累加三个平台均已完成且每个数据单元 SHA-256 一致的公共样本。

| 模型 | 共同范围 | 8T 质量 / 推理均值 | 20T 质量 / 推理均值 | 5090D 质量 / 推理均值 |
| --- | --- | --- | --- | --- |
| DROW3 | 6920 帧 | 8T/16 GB 8T-C，AP@0.3/0.5 m 76.1908% / 82.8639%；363.284 ms | 20T/24 GB 20T-B，AP@0.3/0.5 m 76.1908% / 82.8639%；176.314 ms | 5090D GPU参考机，AP@0.3/0.5 m 76.2129% / 82.8655%；2.115 ms |
| DR-SPAAM | 6920 帧 | 8T/16 GB 8T-C，AP@0.3/0.5 m 78.4731% / 84.8516%；426.279 ms | 20T/24 GB 20T-B，AP@0.3/0.5 m 78.4731% / 84.8516%；255.013 ms | 5090D GPU参考机，AP@0.3/0.5 m 78.4772% / 84.8561%；5.231 ms |
| PointNet | 68 房间，78589348 点 | 8T/8 GB 8T-B，mIoU 43.1756%，点准确率 78.8917%；42.465 ms | 20T/24 GB 20T-A，mIoU 42.8738%，点准确率 78.4414%；32.083 ms | 5090D GPU参考机，mIoU 43.1760%，点准确率 78.8933%；1.186 ms |
| PointNet++ | 68 房间，78589348 点 | 8T/8 GB 8T-B，mIoU 52.8827%，点准确率 83.2291%；80.615 ms | 20T/24 GB 20T-B，mIoU 52.8827%，点准确率 83.2291%；86.236 ms | 5090D GPU参考机，mIoU 52.8883%，点准确率 83.2326%；1.394 ms |
| DFNet | 23524 张 | 8T/16 GB 8T-C，MAE 0.01261 m，RMSE 0.01761 m；114.750 ms | 20T/24 GB 20T-B，MAE 0.01412 m，RMSE 0.01930 m；86.592 ms | 5090D GPU参考机，MAE 0.01261 m，RMSE 0.01760 m；4.281 ms |
| FDCT | 23524 张 | 8T/16 GB，MAE 0.02227 m，RMSE 0.02747 m；83.900 ms | 20T/24 GB，MAE 0.02227 m，RMSE 0.02746 m；60.139 ms | 5090D GPU参考机，MAE 0.02232 m，RMSE 0.02751 m；2.578 ms |
| ESANet SUNRGB-D | 5050 张 | 8T/8 GB 8T-A，mIoU 48.1761%；182.959 ms | 20T/24 GB 20T-B，mIoU 48.1761%；143.189 ms | 5090D GPU参考机，mIoU 48.1699%；15.279 ms |
| EMSANet SUNRGB-D | 5050 张 | 8T/8 GB 8T-A，mIoU 47.9876%，PQ 49.7889%；224.410 ms | 20T/24 GB 20T-B，mIoU 47.9876%，PQ 49.7889%；184.743 ms | 5090D GPU参考机，mIoU 48.3871%，PQ 50.271%；19.418 ms |

20T-B 的 ESANet SUNRGB-D 完整评价已确认退出码 0，全部 5050 张使用 NumPy、OpenCV、SciPy 后处理，推理均值 143.189 ms、P95 144.331 ms，后处理均值 209.102 ms。板端汇总 SHA-256 `53f3b140a4b93026b2e10d3b68aeec98b8056d203c3bfd766d4d6a5d6b90afae`；固定输入基准 SHA-256 `3ee2b473abaa413cf3558e8e468ffa04c9c112f4a85ab27f99157fa3c6ebb347`。同一测试集上 20T 比 8T 含拷贝推理均值缩短约 21.7%，两者 mIoU 四位小数一致。

20T-B 的 EMSANet SUNRGB-D 已确认 ATC 和固定基准均返回 0，基准 SHA-256 `f93caa37df37613a174a7033cc2d498854175514283118411958229fd7bcd523`。4800 张阶段性汇总记录场景总体准确率 66.3803%、thing PQ 47.1510%、朝向 MAE 15.2546°，推理均值 184.754 ms、P95 188.540 ms，后处理均值 696.036 ms，报告 SHA-256 `224d3a6ebfe6d190baea4d53e6ecccb1abc598a00e3c011e43ca62d9ee583719`。这些阶段性指标等待最后 250 张完成后更新。PointNet++ 固定输入基准退出码 0，报告 SHA-256 `02518e5dc5b145ccc2647cbada1e9c533b613149d165661fb297e3e820f160e7`，完整 68 房间评价在 EMSANet 后顺序执行。

两块板的 EMSANet SUNRGB-D 全部 5050 张评价均确认退出码 0，后处理全部使用 NumPy、OpenCV、SciPy。8T 与 20T 的语义 mIoU、像素准确率、场景平衡准确率、PQ、thing PQ（46.9824%）及朝向 MAE（15.0888°）均一致。8T 推理 P95 226.057 ms、后处理均值 458.719 ms；20T 推理 P95 188.538 ms、后处理均值 697.040 ms。8T 完整报告 SHA-256 `43a54c5bf314207808f6d23e2a34124d65b834d5a25cba3ca9a582c300379b34`，固定输入基准 SHA-256 `492f04920b1bb373f3d912b9c826cf5761196ecb4364f9704ad5b56d77fea347`；20T 完整报告 SHA-256 `21c2d66a80e101ed7e99900d4bd5fde44af1b965645e1ff178850e911c18439d`。与 5090D 对照，NPU 的 mIoU 低约 0.3995 个百分点、PQ 低约 0.48 个百分点，同一模型推理时间分别约为 GPU 的 11.56 倍和 9.51 倍。20T 相对 8T 的模型推理均值缩短约 17.7%。

20T-B 的 PointNet++ 完成前三个房间、2076 块，阶段性报告 SHA-256 `a1e0786b2087df086ca3a133791facc0b6aa97b334527097c0335fa79d9c63e8`。包含主机输入输出的推理 P95 为 87.641 ms，继续同步 GPU参考机 的共享几何输入并评价剩余房间。全区域最终精度以完成报告为准。

20T-B 已完成 6/68 房间、8101/65898 块，推理均值 86.211 ms、P95 87.557 ms，阶段性汇总 SHA-256 `22cf0e0673d2431e8221cef6f21728a170a0504755be8ae5cb3e497e01861a71`，共享几何数据同步继续。

通过 SSH 再次核对五块测试板。PointNet 和 PointNet++ 的 8T、20T OM 转换与固定输入性能测试均已完成；8T-C 保留两者 ATC 和基准退出码 0 的原始结果，20T-A 同样保留两者退出码 0 的原始结果，且 PointNet 已完成全量评价。8T-B 的 PointNet、PointNet++ 均完整覆盖 68 房间、78589348 点、65898 块，基准退出码均为 0；PointNet++ 完整报告 SHA-256 `560f347e02e552d27c9f15bf3fd8b866dafbcd42dc2f3237c4001a996a96cbbe`。8T-A 已完成原分配 RGB-D 模型任务，没有额外 PointNet 转换分工。GPU参考机 的两种点云模型全量 ONNX 对照此前已完成。

20T-B 的 PointNet++ 最终转换和固定输入基准返回码均为 0，20T 独立 OM SHA-256 `b6d4ddce8f1b7ad5a75cdce6595d2630bedfd2330ce6196ce20bbd1a8b625cf2`。阶段性评价已完成 52/68 房间、52567/65898 块、62350536 点，阶段性 mIoU 58.9296%、点准确率 85.0263%，模型推理均值 86.214 ms、P95 87.520 ms。汇总报告 SHA-256 `fe1de5778dad796b5b1919cd3c5324c69399c3d1342dd152641dc3df2d23a671`。

### PointNet++ 全区域三平台最终对照

20T-B 的 PointNet++ Area 5 全量评价退出码 0，68 个房间、65898 个 4096 点块、78589348 个原始点均已完成。最终报告的全部 68 个房间输入 SHA-256 与 8T-B 和 GPU参考机 一致，公共样本集合摘要 `678bce32eda0`。

| 实测平台 | mIoU（%） | 点准确率（%） | 含主机输入输出推理均值（ms） | 推理 P95（ms） |
| --- | ---: | ---: | ---: | ---: |
| Ascend310B4 / 8T / 8 GB（8T-B，OM） | 52.8827 | 83.2291 | 80.615 | 80.851 |
| Ascend310B1 / 20T / 24 GB（20T-B，OM） | 52.8827 | 83.2291 | 86.236 | 87.529 |
| RTX 5090D（GPU参考机，ONNX CUDA） | 52.8883 | 83.2326 | 1.394 | 1.971 |

两个 NPU 平台的全区域 mIoU 和点准确率完全一致，与 CUDA 参考的 mIoU 差 0.0056 个百分点、点准确率差 0.0035 个百分点。本次模型与固定输入合同下，20T 的逐块平均推理耗时比 8T 高约 6.97%，CUDA 的逐块推理时间分别约为两种 NPU 的 1/57.8 和 1/61.8。所有平台使用 GPU参考机 预计算的共享几何输入，表中推理延迟不包含板端完整 FPS、Ball Query、插值几何计算及点云回投过程，不代表整车实时端到端性能。

原始完整报告 `docs/evidence/20T/npu/pointnet2_split_elements/extended/summary.json` SHA-256 `5f6f9c60dd872412887cbf464a861dd652779dc5119b123720b733ba24da3e2b`；8T `docs/evidence/8T/npu/pointnet2_split_elements/extended/summary.json` SHA-256 `560f347e02e552d27c9f15bf3fd8b866dafbcd42dc2f3237c4001a996a96cbbe`；GPU参考机 `evidence/pointnet2_split_elements/extended/summary.json` SHA-256 `55c14edb9ecc2ef42190987f2ae780cf5116c507eeb87d364e66eb5eae372378`。三平台均取得全区域精度及性能证据。该阶段 再次核查 20T-B 未运行该轮评价、固定基准、ATC 或共享输入同步进程，NPU AICore 为 0%，已释放该板供其他任务使用。

### PointNet++ 8T 与 20T 延迟差异复核

针对 20T 全区域平均推理耗时高于 8T 的现象，逐项读取四块测试板历史固定输入报告、ATC 日志和评估源文件，未重新占用已释放开发板。四板固定基准使用完全一致的黄金输入 SHA-256 `fa460b9f38bd61e675a69ed1f7638b113fedc7fc191f541c7bd74104d071ce64` 和基准脚本 SHA-256 `3b12f76613877f5372aca9966ce1f88132319e86bb4815a82dc77037de5bb34d`，PyACL 执行封装 SHA-256 `a89ee46b70b75e7c40cb6943a3605154ca20c80fff604d240e70a9e5822797e6`。16 个几何张量与点云张量合计 17 个输入、974336 字节，输出 212992 字节，固定形状、数据类型、输入输出顺序、每组 20 次预热、200 次推理、3 组重复一致。对应 ONNX 源模型 SHA-256 `96d5fa3a6382494c8c1eb6c0e84b6e1f1263ba5758eb53b97bc52b0c51ce4964`，ATC 均采用 ND 固定形状和默认精度配置，按实际 SoC 分别编译。

| 实测平台 | OM SHA-256 前缀 | 固定输入含拷贝平均（ms） | 预载输入执行及同步平均（ms） | 两种模式平均之差（ms） |
| --- | --- | ---: | ---: | ---: |
| 8T/8 GB 8T-B | `18a58456b879` | 81.675 | 80.175 | 1.500 |
| 8T/16 GB 8T-C | `18a58456b879` | 82.210 | 80.810 | 1.400 |
| 20T/24 GB 20T-A | `b2ffc5072847` | 85.129 | 83.429 | 1.700 |
| 20T/24 GB 20T-B | `b6d4ddce8f1b` | 86.501 | 83.826 | 2.674 |

固定输入 20T-B 较 8T-B 的含拷贝平均延迟增加 4.826 ms，其中预载输入的 `acl.mdl.execute` 与流同步阶段增加 3.651 ms，约占差值 75.7%；其余约 1.174 ms 体现两种模式平均差异，包括输入输出拷贝、主机端数组处理及不同测量窗口的波动。预载输入计时仍包含主机 API 调用与同步，不能直接当作硬件算子执行时间。两块 20T 与两块 8T 的固定输入均复现相同延迟方向。

全区域评价复核结果为 68 份几何清单文件 SHA-256 全部一致，每房间点块数一致。两板 `extended_eval.py` 仅共享数据加载器的模块导入名不同，几何重建、输入哈希检查、`model.infer` 计时及投票回投代码逐行一致。计时紧接输入重建后开始，在获取输出后结束，未计入 GPU参考机 预处理、同步、解压和投票。20T 在全部 68 个房间的平均延迟均高于 8T，差值范围 5.347–6.524 ms，加权平均 5.622 ms。这一差异具有跨房间及跨板重复证据。

静态检查 ONNX 图为 182 个节点，含 23 个 Conv、8 个 Expand、8 个 GatherElements、5 个 Transpose、4 个 ReduceMax、4 个 ReduceSum 和 LogSoftmax 等操作。GatherElements 的邻域与插值不规则索引、张量广播和归约包含地址计算、访存及数据搬移，与密集矩阵乘法的峰值算力指标关系不同。8T-C 和 20T 20T-A、20T-B 的 ATC 日志均对全部 8 个 Expand 节点发出 `W11001` 性能告警，表示未命中高优先级算子信息库。该告警证实此类操作存在性能优化机会，但两种 SoC 都存在告警，无法据此确认具体哪个算子导致平台间的差异。

四板安装的 CANN 编译器 `Ascend310B1.ini`、`Ascend310B4.ini` SHA-256 分别为 `ac10a1897cb944e4ada8246987dbf6b7c9791c295dec9073bd4e2b2f6a94bcbc`、`9a05a0b5e376d1d413f1f9dd33cc427b03cdacd4d8fcdafc38c6e248df93ba82`。两个配置均为 `ai_core_cnt=1`、`vector_core_cnt=1`、4 MiB L2，Cube/Vector 标称频率配置分别为 1224、500，DDR 读写速率配置分别为 17、8。上述数值来自编译器目标描述，非运行中的实测频率和带宽。不同算力档位并未增加这些核心的数量，且系统固件、编译器算子切分、实际运行频率等因素可能影响小批次延迟。历史测试未记录逐算子执行、AI Vector/AI CPU 时间、内存带宽或持续负载时的实际频率，暂无证据进一步锁定具体限制环节。

现阶段结论为测试口径一致，时间差主要落在模型执行与同步路径；GatherElements/Expand 相关访存、算子库实现、调度差异属于待验证的主要假设。下一次取得测试板使用时段后，可按相同固定输入在 310B4、310B1 上使用 CANN 8.0 对应的 msProf 采集算子级时间、执行核心类型、内存读写带宽、算子融合及 API/同步时间，定位实际增加耗时的算子，再进行针对性等价图改写。参考[昇腾 CANN 8.0 算子核心架构](https://www.hiascend.com/doc_center/source/en/canncommercial/800/opdevg/tbeaicpudevg/atlasopdev_10_0008.html)和[msProf 内存读写带宽指标](https://www.hiascend.com/en-sg/document/detail/en/canncommercial/800/devaids/optool/atlasopdev_16_0095.html)。

### PointNet++ msProf 算子级复核

本轮，重新启用 8T-B（8T/8 GB）、20T-B（20T/24 GB），CANN 8.0.0、驱动 25.2.0、`ascend` Python 3.9.25 环境一致。使用原始 GatherElements OM 和固定黄金输入执行 `msprof --ascendcl=on --model-execution=on --runtime-api=on --task-time=on --aicpu=on --ai-core=on --aic-mode=task-based --aic-metrics=PipeUtilization`。每板完成 26 次模型执行（1 次输出有限性校验、5 次预热、20 次预载输入执行），均成功导出 `op_summary`、`op_statistic`、`aicpu`、`step_trace` 和 API 统计。以下从各算子最后 20 次稳态记录计算每次推理的任务耗时总和。

| 算子类别 | 执行核心 | 8T（ms/帧） | 20T（ms/帧） |
| --- | --- | ---: | ---: |
| Expand（8 次） | AI_CPU | 25.381 | 48.768 |
| GatherElements（8 次） | AI_VECTOR_CORE | 37.928 | 17.143 |
| TransData | AI_VECTOR_CORE | 4.367 | 1.905 |
| Transpose | AI_VECTOR_CORE | 3.342 | 1.568 |
| Conv2D（23 次） | AI_CORE | 3.006 | 1.453 |
| ReduceSumD | AI_VECTOR_CORE | 2.324 | 1.175 |
| Cast | AI_VECTOR_CORE | 1.900 | 0.950 |
| ReduceMaxD | AI_VECTOR_CORE | 1.292 | 0.784 |
| Relu | AI_VECTOR_CORE | 0.712 | 0.189 |
| ConcatD | AI_VECTOR_CORE | 0.279 | 0.133 |
| LogSoftmaxV2 | AI_VECTOR_CORE | 0.072 | 0.029 |
| `step_trace` 稳态模型迭代平均（独立口径） | 整体 | 81.530 | 83.912 |

实际瓶颈为模型中 8 个 Expand 算子全部由 AI_CPU 执行，20T 的累计任务时间增加 23.387 ms（约 92.1%）。最慢三项为 `/Expand_7`（10.229 → 18.955 ms）、`/Expand_6`（4.535 → 9.143 ms）、`/Expand_1`（3.216 → 6.331 ms），全部 8 项均变慢。与此同时，20T 的 GatherElements 和 Conv2D 明显加速，说明其 NPU 加速能力在实际执行中已体现。AI_CPU 的额外开销抵消了其他任务的加速；不同任务存在调度、等待及重叠，算子耗时总和与整体迭代时间不具有直接等式关系。20T AI_CPU Expand 较慢的内部原因（实际 AICPU 运行状态、实现与访存行为）仍需要专项证据。`observed-pass` 结论限定于本轮原始模型和实测模式。

| 原始算子报告 | SHA-256 |
| --- | --- |
| 8T `op_summary_run-119.csv` | `a2ed51caf4501190727065a49c32b8e92504a43b06899d53bf69d7bdd89ead0c` |
| 20T `op_summary_run-119.csv` | `6b9d2348afa81f07705afec9832a34ced2f1098c9efa5e2d75041488905411d9` |
| 8T `op_statistic_run-119.csv` | `b2a2b93131d57aea8d2d216059b38062a3c8ca38c6da03801ec79ead85053e67` |
| 20T `op_statistic_run-119.csv` | `55bb04622c195a4eddcb02748f4080177761f3a5edd27b5b8f859ff7fbc34f07` |

报告位于对应板端 `docs/evidence/<tier>/npu/pointnet2_split_elements/msprof_archive/pipe/PROF_*/mindstudio_profiler_output/`。用户明确要求只记录原始 OM 的结果，本轮未部署或转换任何改写图，也未修改原始模型及其测试合同。


### 全部现有 OM 的 msProf 采集汇总

本轮，按任务安排补齐全部 23 份已登记的 OM（8T 11 份、20T 12 份，包括 20T 的两份独立编译 PointNet++ OM 及 EMSANet force_fp32）。测试仅使用 8T-B 和 20T-B，原模型未改写、未重新转换、未安装额外框架。依据授权实验版本对应的本地 `models/om_experiment_manifest.json` 逐一校验 OM SHA-256，板端缺失的文件从已验证的本地实验资产同步并校验；这是离线调试证据。板上已有不同哈希的模型文件时保留原文件并使用附带哈希的独立名称。

除此前已完成的两份 PointNet++ 原始 OM 外，其余 21 份均采用同一采集脚本，基准与采集各预热 5 次、正式执行 20 次；基准统计含输入输出拷贝和预载输入执行及同步。msProf 以一次实际推理输出有限性核验、5 次预热和 20 次预载输入执行共 26 次模型迭代，使用与前一节一致的采集选项。所有 23 份 OM 原始输出有限，均导出 `op_summary.csv` 和 `op_statistic.csv`，记录为 `observed-pass`。下表中的迭代均值取 msProf 最后 20 次，主要算子耗时和 AI_CPU 总耗时取 26 次采集全部算子任务时间之和除以 26（包含首次核验及预热），与上节单独排除首次核验及预热的 PointNet++ 稳态统计口径有所不同。

#### 8T 开发板算子级结果

| OM（SHA-256 前缀） | 含拷贝基准（ms） | 预载执行基准（ms） | msProf 迭代均值（ms） | 耗时前三类算子（ms/迭代） | AI_CPU（ms/迭代） |
| --- | ---: | ---: | ---: | --- | ---: |
| `dfnet` (`58815a1ac3d4`) | 114.354 | 113.736 | 114.308 | Conv2D 37.496；TransData 32.489；DepthToSpace 24.712 | 0.000 |
| `fdct` (`5c2237b2ba3a`) | 83.555 | 83.049 | 83.479 | Conv2D 28.531；DepthToSpace 24.724；TransData 23.766 | 0.000 |
| `dr_spaam` (`15f7fe517aec`) | 428.858 | 419.574 | 422.061 | Conv2D 199.952；TransData 128.775；LeakyRelu 34.819 | 0.000 |
| `drow3` (`b6e2c639e62a`) | 360.925 | 360.595 | 361.090 | Conv2D 202.276；TransData 108.548；LeakyRelu 32.985 | 0.000 |
| `emsanet_nyuv2_480x640` (`ea8ec2d25300`) | 265.278 | 203.956 | 217.425 | Conv2D 152.150；TransData 17.009；Cast 15.069 | 0.000 |
| `emsanet_sunrgbd_480x640` (`ca9e61a16fbd`) | 261.885 | 201.933 | 202.313 | Conv2D 140.356；TransData 16.192；Cast 14.324 | 0.000 |
| `esanet_nyuv2_320x160` (`274ef45c7180`) | 33.709 | 30.611 | 30.779 | Conv2D 23.133；Cast 2.282；TransData 2.165 | 0.000 |
| `esanet_nyuv2_480x640` (`ed17f14aebf7`) | 231.363 | 170.309 | 168.546 | Conv2D 113.177；Cast 14.680；TransData 14.360 | 0.000 |
| `esanet_sunrgbd_480x640` (`98882516d455`) | 224.163 | 167.725 | 169.909 | Conv2D 116.173；TransData 13.982；Cast 13.558 | 0.000 |
| `pointnet` (`333406e8789c`) | 42.086 | 41.916 | 41.444 | TransData 19.817；Conv2D 11.365；Relu 5.989 | 0.000 |
| `pointnet2_split_elements` (`18a58456b879`) | 81.675 | 80.175 | 81.530 | GatherElements 37.927；Expand 26.031；TransData 4.367 | 26.031 |
| `resnet18_scene` (`5b4e080fcc1d`) | 5.386 | 5.232 | 5.263 | Conv2D 4.726；TransData 0.177；MaxPoolV3 0.145 | 0.000 |

#### 20T 开发板算子级结果

| OM（SHA-256 前缀） | 含拷贝基准（ms） | 预载执行基准（ms） | msProf 迭代均值（ms） | 耗时前三类算子（ms/迭代） | AI_CPU（ms/迭代） |
| --- | ---: | ---: | ---: | --- | ---: |
| `dfnet` (`66e9c3c854e3`) | 87.674 | 83.487 | 83.168 | Conv2D 20.560；TransData 19.941；DepthToSpace 10.163 | 0.000 |
| `fdct` (`c08e116683ee`) | 58.350 | 56.522 | 56.250 | TransData 14.978；Conv2D 14.785；DepthToSpace 10.128 | 0.000 |
| `dr_spaam` (`366b77cb3921`) | 249.994 | 233.349 | 230.260 | Conv2D 72.416；TransData 69.072；LeakyRelu 22.861 | 0.000 |
| `drow3` (`155fc5985b17`) | 173.204 | 173.025 | 170.645 | Conv2D 72.971；TransData 58.401；LeakyRelu 22.154 | 0.000 |
| `emsanet_nyuv2_480x640` (`362b3f710f38`) | 200.171 | 140.660 | 141.368 | Conv2D 75.965；TransData 10.564；Cast 10.063 | 0.000 |
| `emsanet_nyuv2_480x640_force_fp32` (`58940b78cd9d`) | 432.067 | 382.053 | 383.290 | Conv2D 105.628；Cast 66.873；Add 46.605 | 0.000 |
| `emsanet_sunrgbd_480x640` (`3b0d867ce6eb`) | 185.682 | 139.066 | 141.047 | Conv2D 76.232；TransData 10.295；Cast 9.397 | 0.000 |
| `esanet_nyuv2_480x640` (`f2c6707b037f`) | 159.827 | 101.733 | 102.161 | Conv2D 59.545；Cast 9.558；TransData 8.777 | 0.000 |
| `esanet_sunrgbd_480x640` (`30d6d4d3040c`) | 143.920 | 100.264 | 100.635 | Conv2D 58.989；Cast 8.927；TransData 8.574 | 0.000 |
| `pointnet` (`4761f777baa3`) | 30.889 | 30.631 | 31.325 | TransData 12.293；Conv2D 6.495；Relu 3.688 | 0.000 |
| `pointnet2_split_elements` (`b2ffc5072847`) | 84.507 | 83.366 | 83.174 | Expand 49.249；GatherElements 17.260；TransData 1.900 | 49.249 |
| `pointnet2_split_elements_b6d4ddce8f1b` (`b6d4ddce8f1b`) | 86.501 | 83.826 | 83.912 | Expand 49.480；GatherElements 17.151；TransData 1.901 | 49.480 |
| `resnet18_scene` (`bd41a3834830`) | 3.762 | 3.315 | 3.324 | Conv2D 3.052；Cast 0.063；TransData 0.055 | 0.000 |

两份先前 PointNet++ 使用原 20 次预热、200 次×3 组固定基准，其余模型为 5 次预热、20 次基准；所有 msProf 迭代均采用相同 26 次采集。上述历史 23 份 OM 与后续独立 8T/16 GB、20T/24 GB 板采集的两份 FDCT OM 合计 25 份。两档同名模型使用同一输入文件。除 PointNet++ 三份独立 OM 外，其余 22 份均未记录 AI_CPU 算子任务；DFNet、FDCT、雷达检测及视觉模型主要耗时在卷积及张量搬移，PointNet 主要耗时为 TransData 和 Conv2D。20T 的默认精度 EMSANet NYUv2 预载执行为 140.660 ms，force_fp32 则为 382.053 ms，两者是不同实验精度配置。

#### 固定输入来源与完整性

| 输入模型 | 来源 | 本轮输入文件 SHA-256 |
| --- | --- | --- |
| `dfnet` | `dfnet_golden.npz`（原始文件 SHA-256 `daf0963541222beab95f3c5e21645f9c0cd61d3ea48a87ecbe05509897df0f06`） | `c9091405a0aad376734b59340f237926dc559f765048aa6495dcf5f6e85760b6` |
| `fdct` | `fdct_golden.npz`（原始文件 SHA-256 `0d073063af978df123195bbd71c95f78ec352a05434bc450b4b939295e14c14a`） | `817aa6a351ce7893b27cd83dc1d1f3901870775719ef4f09a35f09d458fb30c6` |
| `dr_spaam` | `dr_spaam_golden.npz`（原始文件 SHA-256 `72cf30e49c3c5c377ad6c03fb8dfdcd13f55df098dcbc23303e76e3839d968d0`） | `04e3b7991c4f01d00c674ceefbf2cbd7aa6d431b6bfd10930b7793b88d038f55` |
| `drow3` | `drow3_golden.npz`（原始文件 SHA-256 `85396ad83a9148f6908292559ea9b9aad1fd75a2d4f93d7a6c34437fa6e99e4e`） | `053921c36f40b84d04a1e9e6c99cfdff9c23c8d1567156d0777ee097e6a6c1ce` |
| `pointnet` | `pointnet_golden.npz`（原始文件 SHA-256 `f2ca62a52550a17994dc228b128fe068311dde03173fa25c4b99babbf73a615d`） | `ce31b55f6af73c1d0e51e89c42ee2d7dd7ccdf24791ca45aee63e5f2c6d246df` |
| `pointnet2_split_elements` | `pointnet2_split_elements_golden.npz`（原始文件 SHA-256 `fa460b9f38bd61e675a69ed1f7638b113fedc7fc191f541c7bd74104d071ce64`） | `cb5bff6af8bf80ccbdaad0e1f16e59382270bc570e2c76be00f38cc361981e26` |
| `emsanet_nyuv2_480x640` | `emsanet_golden.npz`（原始文件 SHA-256 `35ae9eb616e6e8944769e54c8b5ca9ee8f040815274cbca9199d0f75a3b57062`） | `b8b381799a42b9957ec943b9539633ac9bd8bb5ba6c8495a1e25a4d471bc4fd4` |
| `emsanet_sunrgbd_480x640` | `emsanet_sunrgbd_480x640_golden.npz`（原始文件 SHA-256 `e80057e425e795cbe9208e985ec8d6d7fd17f4cb3c2d9fcdb7a7eef35383f467`） | `dd6a89c5df76163d4cca045aaed71836f128197cd1225a9e7191f092a6f866e5` |
| `esanet_sunrgbd_480x640` | `esanet_sunrgbd_480x640_golden.npz`（原始文件 SHA-256 `e8cb810a27565978d37806663ed36f92cdad35cfbdc1e475a827c27fb70fc1fd`） | `2e9a8072d9cecc0be83da6d41ed859276be3a172f36c57488d583ebb34c5fb5a` |
| `esanet_nyuv2_320x160` | `esanet_nyuv2_320x160_inputs.npz`（原始文件 SHA-256 `31adfdd98836bf8be57a2ac3df92923334428c785805769e5229071627658a68`） | `a86fa2d42f630bb3f8222fc1773f22aa249b089579a5338a1e524c70724fa331` |
| `esanet_nyuv2_480x640` | `esanet_nyuv2_480x640_inputs.npz`（原始文件 SHA-256 `5ec84a932dd24053680681a30d57dd239154347ea41361af48c8a02d6de54ae2`） | `2e9a8072d9cecc0be83da6d41ed859276be3a172f36c57488d583ebb34c5fb5a` |
| `resnet18_scene` | 固定种子 archive 生成的合成 float32 图像 | `8ed925ea4174af9c23088ebccf696d976852d6ab9a886b82d64d6b52f8ed88e0` |

两份既有 PointNet++ 报告仍保留原始黄金 NPZ SHA-256 `fa460b9f38bd61e675a69ed1f7638b113fedc7fc191f541c7bd74104d071ce64`；本轮另一份 20T PointNet++ 使用从同一文件提取的输入张量。ResNet18 是确定性合成图像的性能采样，不代表分类精度。

#### 算子报告校验与路径

原始数据留在板端。历史采集路径为 `docs/evidence/<tier>/npu/msprof_inventory_archive/<model>_<OM SHA-256 前12位>/profile/PROF_*/mindstudio_profiler_output/`，同目录上级保存无采集的 `baseline.json` 和采集阶段的 `profile_timing.json`。既有 PointNet++ 原始路径见前节。FDCT 的独立采集保存在 `docs/evidence/<tier>/npu/fdct/profile/`，时间线复核保存在 `offline_profile_review.json`。每份算子明细和统计文件 SHA-256 如下。

| 档位 / OM（哈希前缀） | op_summary SHA-256 | op_statistic SHA-256 |
| --- | --- | --- |
| 8T / `dfnet` (`58815a1ac3d4`) | `2220d53e2fa24b4d1513e4d18340c8ccc6c2c20ab692f36cfd9a0a588210ec6c` | `5d2ce1ad0deeeec174afeca4ca40e2a6ded93f0be657d962d2fa8d7b45e44efc` |
| 8T / `fdct` (`5c2237b2ba3a`) | `55528656d90a08113e6157b282f3a86deaf631bd5f38b389f1fe26340b288708` | `c535cc547c1f19d36ff5aa4c47872c07fb7f8164236befbf446c53cd6c14838e` |
| 20T / `fdct` (`c08e116683ee`) | `006de05cefba05e83d4e00f84fb3485425b858805d775c034984a0abe40011e6` | `5e970447aca6ee508f2531109e44bcaaab9d3962a66574ff07df4105bc1a1db9` |
| 8T / `dr_spaam` (`15f7fe517aec`) | `86f40bec2abececdcf799538fcf1396a1166f6efaf678223f453dd2a5c4a824a` | `5353319f2affa37fa359caa144fec9c517c59305f4a28251db04f778a4346770` |
| 8T / `drow3` (`b6e2c639e62a`) | `622a427308b735d233fc14594268aca7fc6de74a25ea31b3a82401d9be7127c4` | `173247b6e799ef1f0076afd44e7320c8768ac0f9c7e74104e137995627e746f7` |
| 8T / `emsanet_nyuv2_480x640` (`ea8ec2d25300`) | `7ff0a0ed8df94978a4fb88c7347cddd6b102903379e324f808f07ccbc11e6e72` | `b74008d197405742a9765c18d985c5d19065df5c4f2e8f44e42b15949482d4de` |
| 8T / `emsanet_sunrgbd_480x640` (`ca9e61a16fbd`) | `11fb2e64022402c77dd53cab4c0d7e0e5bb5d821a63b0e77abf96a66c2787ca8` | `7714b6f4235280f6c5544a735f67997cb065da01966af670cfc317a796cdd474` |
| 8T / `esanet_nyuv2_320x160` (`274ef45c7180`) | `cfdd1e92531e781caad15133b569e912e77c9a8809465dba440e189e1452eba7` | `5fbfdd2ef30a8fb0bfc946d7425af83f3bb29edb52f61be65975865cd0e0ddbb` |
| 8T / `esanet_nyuv2_480x640` (`ed17f14aebf7`) | `d6e010fe743d6646b36c957faa4782d42f3595e945bfc22048746a1a3e344212` | `956979040f1f9f995e68049a2c5b34f0fb45926f1ffd4d6f6f7d664bab910aa0` |
| 8T / `esanet_sunrgbd_480x640` (`98882516d455`) | `5f0bb44d2602673fd75808b16f3e95ed8e84efedf910ab450bcdea715f9da70b` | `6b71ca157a1369d49c6fc90ae664f432da8d46c4f5e2f509ca2142c340f7b0f5` |
| 8T / `pointnet` (`333406e8789c`) | `a8bccad28638a71d9fb2e243963e47dfc9584f9078487428e802e45120cd1348` | `af9f31fd96dbe54a21cb4a23642b37ba78cda1eec5602dcb2a302573829187c7` |
| 8T / `pointnet2_split_elements` (`18a58456b879`) | `a2ed51caf4501190727065a49c32b8e92504a43b06899d53bf69d7bdd89ead0c` | `b2a2b93131d57aea8d2d216059b38062a3c8ca38c6da03801ec79ead85053e67` |
| 8T / `resnet18_scene` (`5b4e080fcc1d`) | `bf6ba864c4102ddaac3adfb700f55c904e8a68a9519098f3c5bb3872250792f4` | `8653af859b2f695fc3e6b7d30fe4fc7f6712b47c3bd409591dbef0d559eb07c9` |
| 20T / `dfnet` (`66e9c3c854e3`) | `c4f0b8346be62d03d527302cf40b565e67bb144db5a41dfcc2228efaf07d8d68` | `cbdcfe084cb2e78962ba537622330f9a32cd1ef6b84f1392caebc116801b5c4b` |
| 20T / `dr_spaam` (`366b77cb3921`) | `6dc07a1af282a10631f3e0a130d23d19a7224bbfae7798b92509b379ffee87fb` | `644313b75aa4a7b0bda1163ada3e1a0584771292b88bea85b650da07610d9820` |
| 20T / `drow3` (`155fc5985b17`) | `4c7690fe856d56ce675fd475b6a45718641eb553468b6cfc011a41d93c7fc943` | `8c6894e2c1744e39e4c1b88ab845e0254a119abe34bff5382f2cb470224ee803` |
| 20T / `emsanet_nyuv2_480x640` (`362b3f710f38`) | `183c4a3a855ff4879776c8273b6627391282721eaaa426f267015e0460bb58ae` | `c859e8b2f0e4c383a54ed8330912135918905f406368c1aae850f99d8dcc53fa` |
| 20T / `emsanet_nyuv2_480x640_force_fp32` (`58940b78cd9d`) | `8b80d53aceb4906abe98a29e72a0f1ffcdef02adf4edc603d022f3984b526e0b` | `a37a2e20418cad3f2c78f8a450575bd621ec878745c78f8459ca647920cbde5b` |
| 20T / `emsanet_sunrgbd_480x640` (`3b0d867ce6eb`) | `b4ee7fccdc4cb3fcd62488e900b9e83e9305005b242b9147a8f04faa1ef29ee7` | `96c02fd82398cbe01b061349c63693feb9b1e6201e2920b975029326342cb58a` |
| 20T / `esanet_nyuv2_480x640` (`f2c6707b037f`) | `07e38082eedb54384364557fbdcde7551255ff440beb4b101bc9180222a291b6` | `35d803852234a4acdb54a12277f5157a3a3ed0d6700d93f1a7c0a243c0514bad` |
| 20T / `esanet_sunrgbd_480x640` (`30d6d4d3040c`) | `6b796a52533114861db41493e50cf21b68372af0d1396293343e5cde49738dde` | `1d6acfb00ef43da285adadbb936580f1f2f9d1faba4da28473fdd401ea1342f2` |
| 20T / `pointnet` (`4761f777baa3`) | `bcf45d1ecd5dcf0ac5a1007fb212562be720970c008c606e4d3199bafecdaebb` | `d835b7a0a3297a03afb1a1bde2a4aab6eaf180e9936029b9dcc7547a264feb6a` |
| 20T / `pointnet2_split_elements` (`b2ffc5072847`) | `8aaae788a2f3006c31d0258b5620232816844c239a89c44d7907c604fd603b6a` | `1c1a221f9e32501718ff6e0aff7c3bd4eed5f1fa1c167db4775a06342cb87f04` |
| 20T / `pointnet2_split_elements_b6d4ddce8f1b` (`b6d4ddce8f1b`) | `6b9d2348afa81f07705afec9832a34ced2f1098c9efa5e2d75041488905411d9` | `55bb04622c195a4eddcb02748f4080177761f3a5edd27b5b8f859ff7fbc34f07` |
| 20T / `resnet18_scene` (`bd41a3834830`) | `c2d0bf64badeca5582404f7688b5661274cb3b2fa8f9ceb84b2cd639b8d108aa` | `1e5bf9745a76beba4f6a0a9d3fb59e3efb6b5d9cc0be5b996ba243af3044842f` |

以上 msProf 是固定输入算子及模型执行诊断，真实数据集精度与完整传感器链路延迟以此前相应验收记录为准。两板分别确认存在 11、12 份算子明细报告，采集进程和测试进程均已退出，NPU AICore 为 0%，已结束本轮 msProf 测试并释放测试资源。

#### AI_CPU 算子与两档位延迟汇总结论

25 份 OM 中只有 PointNet++ 的 3 份独立产物实际执行了 AI_CPU 算子，每次迭代均有 8 个 Expand。其余 22 份的算子统计未记录 AI_CPU 任务。11 组具有共同模型配置和固定输入的 8T、20T 对照中，除 PointNet++ 之外的 10 组在 20T 上均取得更短的 msProf 稳态迭代平均耗时，预载执行基准和含拷贝基准也具有相同变化方向。

| 模型及相同配置 | 8T msProf 迭代均值（ms） | 20T msProf 迭代均值（ms） | 20T 延迟变化 |
| --- | ---: | ---: | ---: |
| DFNet | 114.308 | 83.168 | -27.2% |
| FDCT | 83.479 | 56.250 | -32.6% |
| DR-SPAAM | 422.061 | 230.260 | -45.4% |
| DROW3 | 361.090 | 170.645 | -52.7% |
| EMSANet NYUv2 480×640 | 217.425 | 141.368 | -35.0% |
| EMSANet SUNRGB-D 480×640 | 202.313 | 141.047 | -30.3% |
| ESANet NYUv2 480×640 | 168.546 | 102.161 | -39.4% |
| ESANet SUNRGB-D 480×640 | 169.909 | 100.635 | -40.8% |
| PointNet | 41.444 | 31.325 | -24.4% |
| PointNet++（20T OM 后缀 `b2ffc5072847`） | 81.530 | 83.174 | +2.0% |
| PointNet++（20T OM 后缀 `b6d4ddce8f1b`） | 81.530 | 83.912 | +2.9% |
| ResNet18 场景分类 | 5.263 | 3.324 | -36.8% |

ESANet NYUv2 320×160 只有 8T 现有 OM，EMSANet NYUv2 force_fp32 只有 20T 现有 OM，两种配置无法进行同配置跨档位比较。20T force_fp32 的迭代均值 383.290 ms，高于 8T 默认精度 217.425 ms，这组结果属于不同编译精度配置，不能归因于硬件算力档位。PointNet++ 的实际 20T 反向延迟已在同一输入、同一配置下多次复现，具体瓶颈见上述算子级对照。


### 理论算力与实际推理加速差异的量化归因

用户提出的 20T/8T 理论算力比为 2.5。本节基于已经完成的全部原始 OM msProf 报告进一步复核，不再启动模型推理、转换或图改写。CANN 编译器目标配置中，310B4、310B1 的 AI Core 数量均为 1，Vector Core 数量均为 1，L2 容量均为 4 MiB，Cube/Vector 标称频率字段从 500 增至 1224（约 2.45 倍），DDR 读写速率字段从 8 增至 17（约 2.125 倍）。这些是目标配置参数，尚未测量负载期间实际时钟和 DDR 带宽，不能直接换算模型帧率或认定实测频率。峰值计算吞吐、访存和执行队列之间的等待是不同的性能量。AI Core 内部存在 Cube、Vector、Scalar 及内存搬运单元，卷积的实际完成时间亦受取数、布局转换与数据依赖影响。[CANN 8.0 AI Core 架构](https://www.hiascend.com/doc_center/source/en/canncommercial/800/opdevg/tbeaicpudevg/atlasopdev_10_0008.html)。

#### 设备时间线拆分及统计口径

原始报告包含 26 次固定输入模型迭代，剔除首次校验和 5 次预热，对最后 20 次的 `step_trace`、`op_summary` 及 `task_time` 采样时间戳按同一迭代区间对齐。分别累计 AI_CORE、AI_VECTOR_CORE、AI_CPU 算子 Task Duration，并计算各任务时间区间的并集。核对各模型算子任务并集与任务耗时之和几乎一致，设备侧主要呈串行执行。再从 `task_time` 提取 BARRIER 的持续时间和次数，核对其与算子区间之间的空隙是否匹配。`NOTIFY_WAIT` 覆盖模型执行过程，与计算任务重叠，未重复加到总耗时中。全部原始文件仍保留在前述报告目录，`task_time_*.csv` 与 `step_trace_*.csv` 可依据同一 PROF 会话定位。

下表时间单位为 ms/迭代，箭头前后分别为 8T 与 20T。算子阶段加速比采用算子任务时间总和，整体加速比采用 `step_trace` 稳态迭代均值。百分比以各自整体迭代时间为分母，可反映实际推理时间分配。

| 同模型配置 | AI_CORE（8T→20T） | AI_VECTOR_CORE（8T→20T） | AI_CPU（8T→20T） | BARRIER（8T→20T） | 算子阶段加速 | 整体加速 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| DFNet | 38.875 → 21.223 | 75.212 → 40.235 | 0.000 → 0.000 | 0.014 → 21.525 | 1.86× | 1.37× |
| FDCT | 28.945 → 15.019 | 54.357 → 28.547 | 0.000 → 0.000 | 0.005 → 12.448 | 1.91× | 1.48× |
| DR-SPAAM | 219.124 → 85.119 | 202.744 → 116.122 | 0.000 → 0.000 | 0.002 → 28.846 | 2.10× | 1.83× |
| DROW3 | 202.348 → 73.028 | 158.564 → 90.165 | 0.000 → 0.000 | 0.001 → 7.303 | 2.21× | 2.12× |
| EMSANet NYUv2 | 164.418 → 83.036 | 52.758 → 33.232 | 0.000 → 0.000 | 0.009 → 24.902 | 1.87× | 1.54× |
| EMSANet SUNRGB-D | 151.967 → 83.198 | 50.112 → 32.185 | 0.000 → 0.000 | 0.008 → 25.461 | 1.75× | 1.43× |
| ESANet NYUv2 | 122.017 → 64.837 | 46.325 → 29.230 | 0.000 → 0.000 | 0.007 → 7.915 | 1.79× | 1.65× |
| ESANet SUNRGB-D | 124.971 → 64.284 | 44.724 → 28.427 | 0.000 → 0.000 | 0.007 → 7.749 | 1.83× | 1.69× |
| PointNet | 12.181 → 7.049 | 29.143 → 17.985 | 0.000 → 0.000 | 0.001 → 6.166 | 1.65× | 1.32× |
| PointNet++（20T b2ffc） | 3.006 → 1.409 | 52.216 → 24.052 | 25.381 → 48.615 | 0.003 → 8.923 | 1.09× | 0.98× |
| PointNet++（20T b6d4d） | 3.006 → 1.453 | 52.216 → 23.876 | 25.381 → 48.768 | 0.003 → 9.003 | 1.09× | 0.97× |
| ResNet18 | 4.731 → 3.063 | 0.441 → 0.171 | 0.000 → 0.000 | 0.000 → 0.000 | 1.60× | 1.58× |

| 同模型配置 | 8T AI_CORE / Vector / AI_CPU 占比 | 20T AI_CORE / Vector / AI_CPU 占比 | 20T BARRIER 占比 | BARRIER 次数（8T/20T） |
| --- | ---: | ---: | ---: | ---: |
| DFNet | 34.0% / 65.8% / 0.0% | 25.5% / 48.4% / 0.0% | 25.9% | 140 / 140 |
| FDCT | 34.7% / 65.1% / 0.0% | 26.7% / 50.8% / 0.0% | 22.1% | 49 / 49 |
| DR-SPAAM | 51.9% / 48.0% / 0.0% | 37.0% / 50.4% / 0.0% | 12.5% | 22 / 22 |
| DROW3 | 56.0% / 43.9% / 0.0% | 42.8% / 52.8% / 0.0% | 4.3% | 7 / 7 |
| EMSANet NYUv2 | 75.6% / 24.3% / 0.0% | 58.7% / 23.5% / 0.0% | 17.6% | 87 / 87 |
| EMSANet SUNRGB-D | 75.1% / 24.8% / 0.0% | 59.0% / 22.8% / 0.0% | 18.1% | 85 / 85 |
| ESANet NYUv2 | 72.4% / 27.5% / 0.0% | 63.5% / 28.6% / 0.0% | 7.7% | 69 / 69 |
| ESANet SUNRGB-D | 73.6% / 26.3% / 0.0% | 63.9% / 28.2% / 0.0% | 7.7% | 67 / 67 |
| PointNet | 29.4% / 70.3% / 0.0% | 22.5% / 57.4% / 0.0% | 19.7% | 15 / 15 |
| PointNet++（20T b2ffc） | 3.7% / 64.0% / 31.1% | 1.7% / 28.9% / 58.4% | 10.7% | 30 / 30 |
| PointNet++（20T b6d4d） | 3.7% / 64.0% / 31.1% | 1.7% / 28.5% / 58.1% | 10.7% | 30 / 30 |
| ResNet18 | 89.9% / 8.4% / 0.0% | 92.2% / 5.2% / 0.0% | 0.0% | 3 / 3 |

#### 算子级实际加速和数据搬移占比

| 模型 | Conv2D（8T→20T，ms） | Conv2D 加速 | TransData（8T→20T，ms） | AI_CORE 类加速 | AI_VECTOR_CORE 类加速 |
| --- | ---: | ---: | ---: | ---: | ---: |
| DFNet | 37.499 → 20.566 | 1.82× | 32.487 → 19.946 | 1.83× | 1.87× |
| FDCT | 28.521 → 14.791 | 1.93× | 23.762 → 14.979 | 1.93× | 1.90× |
| DR-SPAAM | 200.033 → 72.450 | 2.76× | 128.753 → 69.073 | 2.57× | 1.75× |
| DROW3 | 202.308 → 73.012 | 2.77× | 108.587 → 58.401 | 2.77× | 1.76× |
| EMSANet NYUv2 | 152.153 → 75.978 | 2.00× | 17.009 → 10.563 | 1.98× | 1.59× |
| EMSANet SUNRGB-D | 140.355 → 76.177 | 1.84× | 16.192 → 10.293 | 1.83× | 1.56× |
| ESANet NYUv2 | 113.176 → 59.555 | 1.90× | 14.360 → 8.774 | 1.88× | 1.58× |
| ESANet SUNRGB-D | 116.173 → 58.974 | 1.97× | 13.980 → 8.566 | 1.94× | 1.57× |
| PointNet | 11.368 → 6.505 | 1.75× | 19.820 → 12.298 | 1.73× | 1.62× |
| PointNet++（20T b2ffc） | 3.006 → 1.409 | 2.13× | 4.367 → 1.903 | 2.13× | 2.17× |
| PointNet++（20T b6d4d） | 3.006 → 1.453 | 2.07× | 4.367 → 1.905 | 2.07× | 2.19× |
| ResNet18 | 4.724 → 3.060 | 1.54× | 0.177 → 0.056 | 1.54× | 2.57× |

对于卷积类模型，进一步从 `op_summary` 的 PipeUtilization 字段取 Conv2D 任务，以各任务持续时间加权平均。MAC 与 MTE2 指令占比是各自流水线的 cycle 占比，流水线可重叠，不能将两项直接相加当作模型级占比。CANN 8.0 性能调优文档定义 `memory_bound = mte2_ratio / max(mac_ratio, vec_ratio)`，大于 1 提示有访存瓶颈；下表为逐 Conv2D 任务的指标加权均值，不是整网 DDR 带宽或全网算术利用率，也不等于加权后的两个占比相除。[CANN 8.0 性能调优工具指南](https://www.hiascend.com/doc_center/source/zh/canncommercial/800/devaids/devtools/profiling/CANN%E5%95%86%E7%94%A8%E7%89%88%208.0.0%20%E6%80%A7%E8%83%BD%E8%B0%83%E4%BC%98%E5%B7%A5%E5%85%B7%E6%8C%87%E5%8D%97%2001.pdf#page=194)。

| 模型 | Conv2D MAC cycle 占比（8T→20T） | Conv2D MTE2 cycle 占比（8T→20T） | Conv2D memory_bound（8T→20T） |
| --- | ---: | ---: | ---: |
| DFNet | 40.6% → 36.2% | 79.7% → 83.8% | 4.09 → 6.65 |
| FDCT | 35.7% → 29.9% | 77.1% → 80.9% | 4.35 → 7.66 |
| DR-SPAAM | 33.4% → 38.5% | 99.6% → 99.3% | 3.07 → 2.64 |
| DROW3 | 33.1% → 38.5% | 99.5% → 99.3% | 3.10 → 2.64 |
| EMSANet NYUv2 | 40.8% → 36.0% | 77.6% → 81.9% | 2.93 → 4.19 |
| EMSANet SUNRGB-D | 43.1% → 35.9% | 77.0% → 82.0% | 2.75 → 4.33 |
| ESANet NYUv2 | 43.8% → 36.9% | 75.8% → 81.6% | 2.78 → 4.14 |
| ESANet SUNRGB-D | 41.8% → 37.3% | 76.6% → 81.3% | 2.81 → 4.10 |
| PointNet | 54.4% → 43.6% | 83.2% → 86.1% | 1.84 → 2.48 |
| PointNet++（20T b2ffc） | 67.1% → 56.0% | 53.7% → 61.7% | 1.00 → 2.63 |
| PointNet++（20T b6d4d） | 67.1% → 56.5% | 53.7% → 60.0% | 1.00 → 3.04 |
| ResNet18 | 30.4% → 18.9% | 85.1% → 90.5% | 5.49 → 10.24 |

不同网络的限制因素可通过上表直接区分。

- DROW3 的 Conv2D 从 202.308 ms 降至 73.012 ms（2.77 倍），DR-SPAAM 从 200.033 ms 降至 72.450 ms（2.76 倍），密集计算已达到接近或超过账面算力倍率的实测加速。DROW3 20T 的 TransData 仍消耗 58.401 ms（约占整网 34.2%），LeakyRelu 消耗 22.157 ms；DR-SPAAM 的对应值为 69.073 ms、22.859 ms。两网的 Vector 任务整体只加速约 1.76 倍、1.75 倍，另有 7.303 ms、28.846 ms 的 BARRIER 开销，因此整体加速分别为 2.12 倍和 1.83 倍。
- DFNet 8T 的卷积仅约占整网 32.8%，TransData（32.487 ms）、DepthToSpace（24.691 ms）、ConcatD（17.695 ms）合计约占 65.5%。20T 上分别为 19.946、10.148、9.955 ms，Tensor 格式变换和空间重排压低整体加速。额外 21.525 ms BARRIER 占 20T 总延迟 25.9%，实际只加速 1.37 倍。
- ESANet SUNRGB-D 的 20T Conv2D 为 58.974 ms、TransData 为 8.566 ms、Cast 为 8.942 ms；其余网络操作和 7.749 ms BARRIER 共同构成 100.635 ms。ESANet 两种 640×480 权重的 Conv2D 加速约 1.90–1.97 倍，Vector 约 1.57–1.58 倍，MTE2 占比高于 MAC，20T 卷积的 memory_bound 加权均值超过 4。EMSANet 两种权重的 Conv2D 加速约 1.84–2.00 倍，且 BARRIER 达到 24.902–25.461 ms（约占整网 17.6–18.1%）。两种视觉网络的 Tensor 布局转换与 Cast 仍可见，且卷积本身也受到数据搬入影响。
- PointNet 8T 的 Vector 类耗时约占 70.3%，其中 TransData 达 19.820 ms；20T TransData 为 12.298 ms，仅加速约 1.61 倍。20T 又有 6.166 ms BARRIER（占 19.7%），整体加速为 1.32 倍。
- ResNet18 的 BARRIER 在两板均低于 0.001 ms，延迟限制主要发生于卷积本身。20T Conv2D 平均 3.060 ms，对应 8T 的 4.724 ms，仅加速 1.54 倍；20T 的 Conv2D 加权 MAC 占比为 18.9%，MTE2 占比为 90.5%，memory_bound 为 10.24。这份固定单图形状下，搬运类流水线相对计算占比较高的证据充分。
- PointNet++ 保留前节的 AI_CPU 瓶颈。20T 的 GatherElements 加速超过 2.2 倍、Conv2D 超过 2 倍，但 AI_CPU Expand 耗时从 25.381 ms 增至 48.615 / 48.768 ms，同时出现 8.923 / 9.003 ms BARRIER。前者及同步代价抵消向量和卷积加速，最终迭代耗时略高于 8T。

#### 20T 的 BARRIER 时间线证据

在配对模型中，BARRIER 次数均相同，但多数 20T 报告的 BARRIER 时间远高于 8T。它们落于算子任务区间之间，而不是从 AI_CORE 或 AI_VECTOR_CORE 算子持续时间中重复计算。例如 DFNet 的 20T 算子区间并集为 61.457 ms，迭代时间 83.168 ms，算子覆盖之外的 21.711 ms 与 BARRIER 累计 21.525 ms 相符；8T 同样 140 次 BARRIER 总计约 0.014 ms。EMSANet SUNRGB-D、PointNet、DROW3 也存在相同方向的可重复时间开销。这里验证的是 Runtime 任务级同步／等待记录，尚无充分证据将其内部持续时间归因于某种固件缺陷、某个时钟域或独立的物理内存带宽不足。尤其 `NOTIFY_WAIT` 任务与整个模型任务序列重叠，不能再次计为同步开销。

#### 与 2.5 倍理想加速的差额

为量化各因素的贡献，设 8T 的实测模型迭代耗时为 \(T_8\)，理论等比例缩短的参照为 \(T_8 / 2.5\)。真实 20T 延迟与该参照之差，可以按相同口径分解为 AI_CORE、AI_VECTOR_CORE、AI_CPU、BARRIER 和其他少量时间。表中负数表示该阶段实际快于“按 2.5 倍缩短”的参照，正数表示慢于该参照；此处 2.5 倍仅是算术对照，不作为所有任务都能达到的假设或优化目标。

| 模型 | 20T 相对理想总差额（ms） | AI_CORE 差额（ms） | Vector 差额（ms） | AI_CPU 差额（ms） | BARRIER 差额（ms） |
| --- | ---: | ---: | ---: | ---: | ---: |
| DFNet | 37.45 | 5.67 | 10.15 | 0.00 | 21.52 |
| FDCT | 22.86 | 3.44 | 6.80 | 0.00 | 12.45 |
| DR-SPAAM | 61.44 | -2.53 | 35.02 | 0.00 | 28.85 |
| DROW3 | 26.21 | -7.91 | 26.74 | 0.00 | 7.30 |
| EMSANet NYUv2 | 54.40 | 17.27 | 12.13 | 0.00 | 24.90 |
| EMSANet SUNRGB-D | 60.12 | 22.41 | 12.14 | 0.00 | 25.46 |
| ESANet NYUv2 | 34.74 | 16.03 | 10.70 | 0.00 | 7.91 |
| ESANet SUNRGB-D | 32.67 | 14.29 | 10.54 | 0.00 | 7.75 |
| PointNet | 14.75 | 2.18 | 6.33 | 0.00 | 6.17 |
| PointNet++（20T b2ffc） | 50.56 | 0.21 | 3.17 | 38.46 | 8.92 |
| PointNet++（20T b6d4d） | 51.30 | 0.25 | 2.99 | 38.62 | 9.00 |
| ResNet18 | 1.22 | 1.17 | -0.00 | 0.00 | 0.00 |

例如 DFNet 的总差额 37.45 ms，包括 AI_CORE 5.67 ms、Vector 10.15 ms 和 BARRIER 21.52 ms；DROW3 的 AI_CORE 较理想参照还少 7.91 ms，Vector 高出 26.74 ms、BARRIER 高出 7.30 ms。ResNet18 的差额 1.22 ms 主要来自 AI_CORE，PointNet++（b6d4d）的差额 51.30 ms 主要来自 AI_CPU 38.62 ms 与 BARRIER 9.00 ms。上述结果说明网络的性能限制具有不同组成。表中各项由于四舍五入和少量剩余时间，可能与总差额略有差别。

另外两份无同配置对照的模型仍可分析自身时间构成：8T ESANet 320×160 的模型迭代均值 30.779 ms，AI_CORE 约 24.207 ms、Vector 约 6.394 ms、BARRIER 约 0.007 ms；20T EMSANet force_fp32 的模型迭代平均 383.290 ms，AI_CORE 约 121.878 ms、Vector 约 159.583 ms、BARRIER 约 101.563 ms（26.5%），该实验模型使用不同编译精度，不参与上述 2.5 倍跨档位归因。

综合上述证据，20T 和 8T 的理论计算吞吐差异不会在模型端直接均匀实现。msProf 已实测：密集卷积在 DROW3/DR-SPAAM 上达到约 2.76–2.77 倍，其他模型因计算与数据搬运的流水线实际占比不同，卷积加速约 1.54–2.00 倍；向量和布局变换通常加速约 1.5–1.9 倍；多数 20T 网络还包含显著 BARRIER 同步开销。PointNet++ 另受 AI_CPU Expand 限制。三类时间叠加后的实际模型加速与逐模型结果一致。所有分析均基于当前已保存的原始 OM 及 msProf 证据，此轮未进行模型优化或重新测试。


### 20T BARRIER 同步等待差异的原因与证据边界

本节基于已保存的 msProf `task_time`、`op_summary`、`step_trace` 与非采集固定输入基准进行二次分析。所有开发板已结束相关测试，本节未重新上板。BARRIER 在这里指设备侧任务时间线 `kernel_type=BARRIER` 记录的调度任务，其持续时间包含在模型迭代中；它不是应用程序每次推理结束时的 `aclrtSynchronizeStream` 调用，也不能将这一时间直接解释为单条 Ascend C `PipeBarrier` 指令的硬件执行周期。CANN 文档指出，设备时间线与 task_time 文件用于定位运行中任务调度耗时，算子等待时间反映相邻任务间隔。在算子内部，计算和数据搬移队列还需要满足读写依赖、完成信号与同步控制。[CANN Task Scheduler 数据字段](https://www.hiascend.com/doc_center/source/en/CANNCommunityEdition/910/devaids/Profiling/atlasprofiling_16_0062.html)及[CANN 8.0.RC2.2 Ascend C 同步机制](https://www.hiascend.com/doc_center/source/zh/canncommercial/80RC22/developmentguide/opdevg/Ascendcopdevg/CANN%208.0.RC2.2%20Ascend%20C%E8%87%AA%E5%AE%9A%E4%B9%89%E7%AE%97%E5%AD%90%E5%BC%80%E5%8F%91%E6%8C%87%E5%8D%97%2001.pdf#page=63)。

#### 相同任务次数与不同等待时间

从每板最后 20 次固定输入迭代的 `task_time` 统计 BARRIER 次数、累积持续时间及单次任务平均持续时间。全部 10 组同模型配置（其中 PointNet++ 的 20T 两份独立编译产物分别列示）的算子类型与逐类任务数、BARRIER 总次数均一致。次数相同不能证明任务拓扑、流分配或所有依赖条件完全一致，但可排除仅因 BARRIER 数量增加而带来的差异。

| 模型 | BARRIER 次数/迭代（8T/20T） | 8T 单次平均（μs） | 20T 单次平均（μs） | 20T 累计（ms/迭代） | 20T 算子内部间隙（ms/迭代） |
| --- | ---: | ---: | ---: | ---: | ---: |
| DFNet | 140 / 140 | 0.097 | 153.751 | 21.525 | 21.576 |
| FDCT | 49 / 49 | 0.097 | 254.045 | 12.448 | 12.478 |
| DR-SPAAM | 22 / 22 | 0.098 | 1311.195 | 28.846 | 28.855 |
| DROW3 | 7 / 7 | 0.095 | 1043.350 | 7.303 | 7.308 |
| EMSANet NYUv2 | 87 / 87 | 0.102 | 286.233 | 24.902 | 24.952 |
| EMSANet SUNRGB-D | 85 / 85 | 0.093 | 299.539 | 25.461 | 25.510 |
| ESANet NYUv2 | 69 / 69 | 0.095 | 114.705 | 7.915 | 7.953 |
| ESANet SUNRGB-D | 67 / 67 | 0.101 | 115.654 | 7.749 | 7.788 |
| PointNet | 15 / 15 | 0.098 | 411.053 | 6.166 | 6.175 |
| PointNet++（20T b2ffc） | 30 / 30 | 0.085 | 297.420 | 8.923 | 8.938 |
| PointNet++（20T b6d4d） | 30 / 30 | 0.085 | 300.100 | 9.003 | 9.018 |
| ResNet18 | 3 / 3 | 0.104 | 0.071 | 0.000 | 0.004 |

表中模型内部间隙采用每轮第一算子开始至最后算子完成之间的时间减去算子执行区间并集；它不等于单次设备指令周期。除 ResNet18 外，20T BARRIER 累计时间覆盖该间隔的 99.50%–99.97%，证实这些开销发生在设备任务链内部的同步位置。ResNet18 的 20T 每次 BARRIER 平均仅 0.071 μs，DR-SPAAM 却达到 1311.195 μs；相同设备和软件版本下平均任务时长相差多个数量级。固定的单个硬件同步指令延迟不能充分解释这种随模型变化的现象。8T BARRIER 时间接近时间线记录粒度，因而不计算两板单次任务时间的巨大比值。

#### 非采集基准交叉核对

排查 msProf 采集自身造成的时间增加，需要比较有无采集的固定输入模型执行均值。以下将无采集的预载输入执行及同步均值与有采集的稳态迭代时间及算子耗时对照。无采集测量与采集测量窗口独立，`基准－算子` 仅是跨窗口近似差额，不能直接当作无采集条件下实测的 BARRIER 时间。

| 20T 模型 | 无采集执行（ms） | msProf 迭代（ms） | msProf 算子总时间（ms） | 基准－算子近似差额（ms） |
| --- | ---: | ---: | ---: | ---: |
| DFNet | 83.487 | NaN | NaN | NaN |
| FDCT | 56.522 | 56.250 | 43.567 | 12.955 |
| DR-SPAAM | 233.349 | NaN | NaN | NaN |
| DROW3 | 173.025 | NaN | NaN | NaN |
| EMSANet NYUv2 | 140.660 | NaN | NaN | NaN |
| EMSANet SUNRGB-D | 139.066 | NaN | NaN | NaN |
| ESANet NYUv2 | 101.733 | NaN | NaN | NaN |
| ESANet SUNRGB-D | 100.264 | NaN | NaN | NaN |
| PointNet | 30.631 | NaN | NaN | NaN |
| PointNet++（20T b2ffc） | 83.366 | NaN | NaN | NaN |
| PointNet++（20T b6d4d） | 83.826 | NaN | NaN | NaN |
| ResNet18 | 3.315 | NaN | NaN | NaN |

以 DFNet 为例，无采集执行 83.487 ms，采集迭代 83.168 ms，算子任务合计 61.458 ms，无采集执行与采集算子时间的差额约 22.029 ms，接近 BARRIER 的 21.525 ms。EMSANet NYUv2 的相应差额为 24.392 ms，BARRIER 为 24.902 ms；PointNet 的相应差额 5.597 ms，BARRIER 6.166 ms。整体上，关闭采集后的真实固定输入延迟仍接近采集迭代时间。因此可以排除 msProf 采样本身导致整网延迟大幅增加的单一解释，但不能仅凭跨窗口差额证明未采集时每个 BARRIER 的内部时长完全相同。

#### 硬件、编译配置与 Runtime 的责任边界

- **设备侧调度／任务依赖（observed-pass，已定位现象）**：同步等待位于原始模型设备任务链内部。同样的算子类型、次数和 BARRIER 数量在两种 SoC 上产生不同的依赖等待时间，且 BARRIER 持续时间与任务间空隙在时间线上高度吻合。模型完成前有重叠的 `NOTIFY_WAIT`，该任务覆盖整体模型等待时间，不能重复相加。DFNet 等非 AI_CPU 模型也有显著 BARRIER，说明 AI_CPU 回退是 PointNet++ 的独立额外因素。
- **CANN 编译及 Runtime 针对 310B1 的任务依赖执行路径（inferred，主要排查方向）**：两档位采用相同 ONNX、输入、ATC 固定形状参数、PyACL 入口和 CANN 8.0.0/驱动 25.2.0，但 OM 针对各自 SoC 编译，任务切分、数据搬移、事件完成条件和设备侧调度可能存在不同实现。20T 上等待高度依赖网络结构的现象更符合任务依赖及同步完成条件的差别。不同模型的 BARRIER 次数相差很大，而单位 BARRIER 时间与次数并不呈固定关系，如 DROW3 仅 7 次却约 7.303 ms，DFNet 140 次约 21.525 ms。因而不能简单归结为编译器插入了更多同步任务。
- **芯片架构、固件与内存一致性路径（inferred，可能的底层参与因素）**：CANN 目标描述中 310B1 与 310B4 均使用 AIC-M-300、一个 AI Core 和一个 Vector Core，L2 容量一致，但频率及 DDR 速率字段不同。设备 TimeLine 的 BARRIER 等待窗口可能与异步数据搬移完成、缓存一致性、跨执行单元事件及设备任务调度器有关。现有采集没有单个同步指令微基准、单个 BARRIER 的依赖对象和对应固件调度记录，无法独立证明芯片物理架构缺陷、DDR 等待或固件问题。两板均有既知 Health Alarm，原始任务均执行成功；该状态不足以解释本差异。
- **Python／主机输入输出（已核实计时边界）**：有采集的实验预先把输入加载至设备，连续执行同一个固定输入和 OM，Python 端每次只执行 `acl.mdl.execute` 及其流同步。BARRIER 记录落在模型迭代设备时间线内部；主机 I/O 和额外的输入输出拷贝在独立含拷贝基准中记录。这些不能解释多个模型上反复出现的内部 7–29 ms BARRIER。

因此，目前可以明确的直接原因是 Ascend310B1 上原始 OM 在 CANN 8.0.0 环境下的设备任务同步等待变长，最值得检查的是 **针对该 SoC 的编译任务依赖与 Runtime/固件执行路径**。不能根据目前仅两块板和一个软件组合的设备时间线断言属于 CANN 软件缺陷或 20T 芯片硬件缺陷。PointNet++ 的两份 20T 独立编译 OM 均在 20T-B 重现约 9 ms BARRIER，但尚缺其他 20T 实体板的独立算子时间线证据。

后续若需要进一步归因，可在用户安排下一轮专项测试时，比较第二块 20T 板、同一 20T OM 的有无采集测试，并以保持模型输入、输出及精度一致的方式核查不同受支持 CANN/驱动组合。若等待接近固定值跨模型稳定，应关注设备同步微基准；若随具体 OM 依赖图、Runtime 版本或任务调度方式变化，应优先分析编译、运行时及固件的接口路径。最终只有观察到这些控制变量下的可重复差异，才可确定单一层级根因。本轮不开展任何模型修改或优化。

用户结合香橙派 AIpro 20T 当前固件版本的既往使用情况，判断异常 BARRIER 同步等待较可能与该版本的板端固件有关。将此工程判断记录为 `inferred`，优先关注 20T 固件与 CANN Runtime、设备调度器之间的同步实现。已确认的实测事实为现有软件组合下多个模型的 20T BARRIER 等待明显长于 8T；固件版本单独造成该差异尚未通过控制变量实验验证。按任务安排，本轮止于记录分析结论。

<!-- END EXTENDED_CAMPAIGN_LIVE -->

## GitHub 仓库、Star 数与选型

以下信息于 本轮查询。Star 数取 GitHub API `stargazers_count` 或仓库页面内嵌的 `stargazerCount`，为查询时的精确计数，可能随时间变化。各源码提交通过 `git ls-remote <repo> HEAD` 核对。代码许可来自仓库自身 LICENSE 或 API 标识，仍需分别复核模型权重、训练数据集以及课程分发条件。Star 数反映社区关注度，模型适配性最终必须由输入合同、转换和板端测试决定。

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

已从固定源码及其权重获取入口取得各候选的首选权重，文件字节数和 SHA-256 见当前测试进度。按各自模型合同核实可加载性、训练数据、权重许可及输入输出。发布复现时，仅在许可允许且来源完整的情况下将资产发布至固定的 Hugging Face revision，并按仓库既有下载流程使用 `hf-mirror.com`。上游只提供网盘的研究权重先按研究/离线资产记录，不能把网盘中的未知文件或未经校验的复制当作发布证据。联合修改 GPL 代码及 DFNet 研究资产的使用、课程发布和再分发条件均以人工许可审核为准。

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

### FDCT 深度补全网络

FDCT 在编码器采用单次聚合模块（OSA），在跨层捷径与融合分支中保留细节，并在解码器利用像素重排上采样。该网络接收 320×240 的 RGB-D 图像，适用于透明物体深度补全。它选用与 DFNet 相同的 TransCG 数据集开展对照。模型论文发表于 2023 年 IEEE Robotics and Automation Letters。[FDCT 论文](https://arxiv.org/abs/2307.12274)。

本次使用 [FDCT 固定源码](https://github.com/Nonmy/FDCT/tree/e68d2aaf727d271bf74d08e18d8224dc25d62bbd) 及作者发布的 [TransCG checkpoint](https://drive.google.com/file/d/1LxtspC_nTcysyMWU4RnhBsVm0r_pTgoO/view)。源码 README 声明 MIT 许可，权重公开再分发授权仍需核对。官方权重共 1,250,779 个模型参数。严格载入时三个 Shortcut Fusion 模块的参数键位置与源码存在差异；根据权重形状、论文中的最大池化设计与历史 TransCG 预处理合同恢复固定结构，使用 `scripts/export_fdct.py` 导出两个输入的 ONNX。恢复结构属于 `inferred`，原始训练网络的无参数算子配置仍缺少完整源码验证。

| 项目 | 实验合同 |
| --- | --- |
| 输入 | RGB `[1,3,240,320]`，Float32、0–1；深度 `[1,1,240,320]`，Float32、米制、缺失值为 0 |
| 输出 | `[1,240,320]`，Float32、米制修正深度 |
| 原始协议 | 0.3–1.5 m，最近邻缩放，保留缺失值；依据 FDCT 权重发布时期的 [TransCG 源码](https://github.com/Galaxies99/TransCG/tree/1e57338) |
| 共同数据对照 | 复用已有 0.3–1.0 m 最近邻预填充的 23,524 张 TransCG 和 113 张 ClearGrasp 样本；对 DFNet 后续版本的逐帧归一化深度做逆变换后供 FDCT 输入 |
| 原始数据对照 | ClearGrasp real-test 113 张无预填充，并从 TransCG 官方 52 个测试场景各取两张，使用原始米制深度和掩膜进行独立复验 |
| 车载显示 | 仅对原始缺失且预测处于 0.3–1.5 m 的像素生成辅助点，保留实测深度、预测深度和预测掩膜的独立来源 |

FDCT 与 DFNet 使用同一相机接口和三维显示通路，各自执行对应的深度预处理和输出尺度转换。原始协议的子集结果不能直接与全量 TransCG 论文结果等同。后续透明物体静态建图、预测点展示及 2 米实车返航已完成（见[实车集成记录](23-r550-semantic-navigation-integration.md)），透明物体的实际几何误差仍缺少独立深度真值，原生导航与避障仍由实测传感器观测负责。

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

沿用仓库统一模型目录，新增候选资产清单时核实来源、版本和许可。初期发布清单仅包含 ResNet18 模型，后续已扩展为八种室内感知模型及历史实验产物。课堂下载按 `models/manifest.json` 使用教材模型仓库的 `main` 分支，发布审查观测 revision 为 `23a1a859daed2b3a4f580e43a325310762c62039`，39 个资产的远端字节数及 LFS SHA-256 均与清单一致。新增候选模型采用可追溯的描述性模型 ID，保持下载脚本、视觉程序和 Nav2 入口兼容。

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

首次测试一个候选模型时复核实际板型和 CANN 版本。在三块专用测试板执行已有环境的查询，确认资源充足后单任务转换。连接深度相机的实车板专用于传感器、ROS 2 和导航联调。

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

现行 [`vision/esanet_npu_bench.py`](../vision/esanet_npu_bench.py) 的 `AclModel` 管理 CANN `acl.init`、设备、Context、Stream、OM 加载、模型描述和输入输出缓冲资源。多输入、多输出依据 OM 描述及各模型合同建立缓冲；语义推理由 `vision/semantic_static_worker.py` 调用。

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

下表保留设计阶段的话题合同。当前静态联调已经实现 `/perception/semantic_points`、`/perception/semantic_markers` 和 `/perception/person_markers` 等话题，详细实测接口见文档 22；其他话题仍按实际类型和运行入口验收后固化。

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

### 初期单模型移植与历史部署顺序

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

## 教学发布与整车验收边界

离线选型已完成，最终推荐与实车资源依据见[最终模型实测总览与 8T 选型](#case6-final-npu-model-selection)。教程正文同步记录模型原理、转换结果、精度与性能对照、按需部署和 msProf 诊断。

| 尚待完成的审核与验收 | 当前状态 |
| --- | --- |
| 权重及数据许可 | 核对 DFNet 的数据使用及再分发条件、DROW3/DR-SPAAM 的 GPL-3.0 代码以及各模型权重许可。教材配套转换产物归入公开模型仓库，按上游相应使用条款使用。 |
| 实车主模型 | EMSANet SUNRGB-D 与 DR-SPAAM 联合静态感知、语义地图、人员候选轨迹及预览已运行；真实场景类别精度、人员真值、遮挡、ID 稳定性及动态导航仍待测试。 |
| 深度与三维语义扩展 | DFNet、ESANet、DROW3、PointNet、PointNet++ 已取得板端离线结果，具体实车传感器输入及输出精度尚需相应场景验收。 |
| 20T 同步机制 | 模型执行时间和 BARRIER 的异常差异已有实测证据，固件、Runtime 与硬件的单独归因待控制变量验证。 |
| 发布复现 | 按固定公开 GitHub commit 和 Hugging Face revision 取得源码、模型及校验值，再进行板端教学复现；离线实验报告不替代公开发布验收。 |
