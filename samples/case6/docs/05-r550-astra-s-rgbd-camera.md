# R550 的 Orbbec Astra S RGB-D 深度相机

2026-12-18 在案例 6 的香橙派 AIpro 8T 上只读核对，板端时间为 `2026-12-18T22:38:33+08:00`，主机名 `orangepiaipro`。**识别结论：当前接在 R550 小车上的深度相机是奥比中光 Orbbec Astra S，属于短距离结构光 RGB-D 相机，不是通用 UVC 摄像头。** 本轮只确认了设备身份、USB 接口和音频枚举，没有启动深度、红外或彩色取流。

## 识别结果与板端依据

`observed`。`lsusb -d 2bc5:0402` 返回：

```text
Bus 005 Device 012: ID 2bc5:0402 Orbbec 3D Technology International, Inc ASTRA S
```

`sysfs` 同时报告 `idVendor=2bc5`、`idProduct=0402`、`manufacturer=ORBBEC`、`product=ASTRA S`，`udevadm` 报告 `ID_MODEL=ASTRA_S`。三个独立入口一致，因此可以按 USB 产品字符串确定为 **Astra S**。总线号和设备号在重新插拔后会变化，复用身份时应匹配 `2bc5:0402`，不要写死 `Bus 005 Device 012` 或 `/sys/bus/usb/devices/5-1.3`。

板端 `arecord -l` 还列出 `card 1: S [ASTRA S], device 0: USB Audio [USB Audio]`，与 USB 产品字符串一致。查询结果来自 `lsusb`、`sysfs`、`udevadm`、`v4l2-ctl`、`arecord` 和 USB 配置描述符，没有通过拆机或外壳丝印判断。随车资料与本次结果的关系见[底盘与自研驱动](06-r550-chassis-driver.md)。

Astra S 是 Astra 系列中的短距型号。奥比中光[归档的 Astra 系列产品页](https://www.orbbec.com/products/archived-products/astra-series/)把 Astra（长距）、Astra S（短距）和 Astra Pro Plus（高分辨率彩色）列为不同型号。这里记录的是经典结构光 **Astra S**，不是 Astra Pro、Astra Mini S、Astra 2，也不是名称相近的 Astra Stereo S U3。

## 厂家标称的功能与规格

`documented`。以下数值来自奥比中光归档产品页和《[Astra S 3D 摄像头产品规格书 v1.0](https://ai.baidu.com/file/D6BD868D70D0436C84491BCE55BF4130)》（2018-05-26，公开转载）。规格书声明参数为理论值、存在个体差异，所以下表是选型和验证的起点，不是本车的实测结果。

| 项目 | 厂家标称值 | 对使用者的含义 |
| --- | --- | --- |
| 深度原理 | 结构光；硬件含一个 IR 摄像头、一个 RGB 摄像头、一个 LDM 红外激光发射器，以及奥比中光 ASIC 和 ISP | 深度由相机内部芯片计算后输出，不要求昇腾 NPU 参与原始深度采集 |
| 标称波长、激光安全 | 850 nm；Class 1 激光 | 用于室内深度感知；不要直视发射口，也不要把标称 Class 1 解读为可随意照射镜头 |
| 深度距离 | 0.4–2 m | 适合近距离感知；比长距 Astra 的 0.6–8 m 更近，但不能据此期待 2 m 以外的深度 |
| 标称精度 | 1 m 处 ±3 mm | 是特定条件下的厂家指标，不是本车在全量程、所有材质上的精度保证 |
| 基线 | 75 mm | 结构光三角测量的硬件基线 |
| 深度视场角 | H 58.4°、V 45.5° | 用于估算车头前向覆盖；实际安装还需加支架倾角 |
| 彩色视场角 | H 63.1°、V 49.4° | 与深度视场不同，叠加彩色与深度时不能把两者的像素直接一一对应 |
| 输出 | 深度图、IR、RGB；SDK 可将原始深度和彩色转换为点云 | 点云是 SDK 计算的产物；本轮没有验证输出格式、配准或点云质量 |
| IMU、触发接口 | 均为 N/A | 相机本身不提供姿态、角速度或硬件触发，不能替代车上的 IMU 或雷达 |
| 数据与供电 | USB 2.0 Type-A 单缆同时传输数据和供电；功耗平均小于 2.4 W | 接入带电源的 USB 端口；实际分配到的电流还受主机、Hub 和其他外设影响 |
| 使用环境 | 室内，10–40 ℃，10%–85% RH | 强光、逆光、反光和透明物体对结果的影响仍需实测 |

### 厂家资料中的分辨率差异

产品规格书内部有两种写法。确定工程档位前，需要以实际设备通过匹配的 SDK 协商出的流能力为准：

| 数据流 | 规格书第五节规格表 | 规格书 3.2 节功能介绍 | 归档产品页 |
| --- | --- | --- | --- |
| 深度 | `1280×1024@7 FPS`、`640×480@30 FPS`、`320×240@30 FPS`、`160×120@30 FPS` | 列出相同的四档 | 写最高 `640×480@30 FPS` |
| 彩色 | `1280×960@7 FPS`、`640×480@30 FPS` | `1280×720@7 FPS`、`640×480@30 FPS` | 系列通用表写 `640×480@30 FPS`，高分辨率行另标 Pro Plus |

量程也有同类差异：规格书简介和第五节规格表写 0.4–2 m，归档产品页同样写 S 为 0.4–2 m；规格书 3.2 节却写输出 20–400 cm。本文采用出现于简介、规格总表和官网归档页的 **0.4–2 m**，不把单处 20–400 cm 当作更高性能的证据。

`inferred`。工程上先以多处一致的 `640×480@30 FPS` 作为候选基础档位，不能把 1280 档直接写进启动参数或性能预算。高分辨率档位是否存在、实际帧率、丢帧与带宽，都必须由 Astra S 自己的 SDK 枚举和取流确认。**本轮没有取流，因此上述任何深度或彩色模式在本车上都仍是 `untested`。**

## 在 R550 上位机上看到的接口形态

`observed`。当前相机以 USB 2.0 高速模式枚举（`bcdUSB=2.00`、`speed=480`，即 480 Mbit/s），配置描述符声明 `bMaxPower=500 mA`，共有三个接口：

| 接口 | USB 描述符 | 当前绑定或用途 |
| --- | --- | --- |
| 0 | Vendor Specific `ff/00/00`，无内核驱动，两个 Bulk IN 端点 `0x81`、`0x82`，`wMaxPacketSize=512` | 相机厂商自定义数据通道；本次未从端点取流，未判定两条流与端点的对应关系 |
| 1 | Audio Control `01/01/00` | `snd-usb-audio`；UAC 1 音频控制 |
| 2 | Audio Streaming `01/02/00`，备用设置 1 有一个等时 IN 端点 `0x83` | `snd-usb-audio`；UAC 1 音频采集 |

这说明相机是一个复合 USB 设备：相机数据走厂商自定义接口，拾音则走标准 USB Audio Class。后者不需要 Orbbec 相机驱动。

### 它不是即插即用的 UVC 深度摄像头

`observed`。板端 `v4l2-ctl --list-devices` 只有 `vin-media_mainpath (platform:media:isp-vir0)` 及其 `/dev/video0`、`/dev/video1`，属于平台 ISP 的 `media:isp` 设备；没有 `/dev/v4l/by-id` 指向 Astra S。`uvcvideo` 模块虽已加载，但引用计数为 0，三个 Astra S 接口中也没有 `uvcvideo`。规格书还明确写着彩色数据“非 UVC”。

因此：

- 不能用 `/dev/video0`、`cv2.VideoCapture(0)` 或普通 V4L2 预览工具判断这台相机是否正常；那些节点不是 Astra S。
- 需要与 Astra S 匹配的 **Orbbec OpenNI SDK／OpenNI2 驱动**或基于该栈的 ROS 驱动，才能走厂商接口取得深度、IR 和彩色。只凭系统包里有 `libOpenNI2.so.0` 不能证明 Astra S 已能出流。
- 本轮在常规库目录查到 `libOpenNI2.so.0` 和 `libDummyDevice`、`libOniFile`、`libPS1080`、`libPSLink` 等驱动文件，检索范围内没有查到名称含 Orbbec 的驱动库；没有据此判断现有驱动能否识别 Astra S，因为尚未调用 SDK 枚举设备。系统 Python 3 也没有 `openni` 或 `openni2` 模块。
- 系统 udev 规则中没有匹配 `2bc5` 的条目。当前 `/dev/bus/usb/005/012` 为 `root:root`、`0644`；`HwHiAiUser` 属于 `video` 等组，但不是 `root`。`inferred`：默认的 USB 设备写权限可能不足，实际打开前要核对适用驱动要求的 udev 规则和权限。本轮没有修改规则，也没有尝试打开相机，不能把权限问题写成硬件故障。

## 麦克风与相机的不同接入路径

`observed`。ALSA 已把 `card 1: S [ASTRA S]` 识别为采集声卡。UAC 描述符声明两声道、16 bit PCM，支持 8000、16000、32000、48000 Hz；这只能证明接口能力和枚举状态，尚未录音验证音质、各采样率或两声道拾音的一致性。

`documented`。规格书的硬件组成写有 MIC，但相机图像数据是非 UVC；本次描述符进一步确认音频部分走标准 UAC。拾音可以按普通 ALSA 声卡处理，深度和彩色不能照搬这条路径。

## 对智能小车使用的实际意义

- `inferred`。Astra S 的优势是约半米到两米内提供密集的深度和彩色信息，可补二维激光雷达只有一个扫描面、难以描述低矮或悬空物体形状的不足；它也可用于近距离手势、物体识别和三维点云实验。量程短、厂家限定室内使用，且没有 IMU，因此不应把单个相机当作当前建图的替代品，也不能仅凭有深度图就宣称已完成避障验证。
- `inferred`。使用前需确认镜头前的雷达支架、车体、线缆是否遮挡其深度或彩色视场；安装后还要标定彩色与深度的关系、相机相对车体或雷达的外参，并为融合处理时间同步。厂家给出的视场角不能代替实车安装后的有效视场测试。
- `inferred`。相机自身的 ASIC 只解决结构光深度计算；若还要做目标检测、点云分割、DVPP 预处理或昇腾 NPU 推理，需另做数据拷贝、格式转换、模型输入合同和精度验证。相机可枚举不等于 NPU 推理链路已经打通。
- `observed` 与 `inferred`。它走 USB 2.0 高速链路，单缆供电；车端同一 USB 总线上还有多路串口和其他 USB 音频设备。同时开启深度、彩色、红外或高分辨率时，应核对 USB Hub、供电余量和有效带宽，不能只比较“最高帧率”。

## 本轮证据边界

| 项目 | 状态 | 依据 |
| --- | --- | --- |
| USB 枚举、型号、VID/PID | `observed-pass` | `lsusb`、`sysfs`、`udevadm` 三处一致 |
| UAC 枚举、声卡注册 | `observed-pass` | ALSA `card 1`、UAC 描述符 |
| 相机专用 udev 权限、SDK 可用性 | `untested` | 只读检查到现状与潜在权限缺口，未修改、未打开设备 |
| 深度、IR、RGB 取流和实际帧率 | `untested` | 本轮未调用 SDK，未开始取流 |
| 实际测距范围、精度、延迟、强光与材质影响 | `untested` | 仅有厂家标称值 |
| 彩色—深度配准、点云、ROS 2 话题 | `untested` | 需匹配驱动与实车采集后再验证 |
| 外参、遮挡、时间同步和感知融合 | `untested` | 尚无本轮测量数据 |
| NPU/DVPP 推理与避障 | `untested` | 不能用 USB 枚举代替模型和实车验收 |

## 复现只读识别与建议的下一步

在已连接相机的板端执行下列命令即可复核身份与接口形态；它们不启动相机流，也不改变硬件状态：

```bash
lsusb -d 2bc5:0402
udevadm info -q property -p /sys/bus/usb/devices/5-1.3 |
  grep -E '^(ID_USB_DRIVER|ID_VENDOR|ID_VENDOR_ID|ID_MODEL|ID_MODEL_ID|ID_BUS)='
v4l2-ctl --list-devices
arecord -l
```

`sysfs` 路径 `5-1.3` 是本次枚举路径，重插后可能变化。`lsusb` 的 `2bc5:0402` 才是最稳定的定位键；`/dev/video0`、`/dev/video1` 不是 Astra S。

`untested` 的后续最小验收建议是：先让匹配的 Orbbec OpenNI SDK 或 ROS 驱动在正确的设备权限下枚举到 Astra S，并查询设备实际支持的流配置；再从 `640×480@30 FPS` 的深度或彩色单流开始，记录实际分辨率、像素格式、帧率、丢帧和异常日志；深度和彩色分别通过后，再串到 ROS 2、点云或 NPU 应用。升级固件、修改 udev 权限或安装 SDK 都不在本次只读识别范围内。

参考资料：

- Orbbec，[Astra Series: Structured Light Cameras](https://www.orbbec.com/products/archived-products/astra-series/)，归档产品页，2026-12-18 查阅。
- 深圳奥比中光科技有限公司，[《Astra S 3D 摄像头 产品规格书 v1.0》](https://ai.baidu.com/file/D6BD868D70D0436C84491BCE55BF4130)，2018-05-26，公开转载，2026-12-18 查阅。
- 本仓库，[底盘与自研驱动](06-r550-chassis-driver.md)、[纯雷达房间建图](08-r550-pure-lidar-mapping.md)。
