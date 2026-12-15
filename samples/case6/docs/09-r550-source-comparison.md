# 轮趣 ROS 2 Humble 源码对比与香橙派 AIpro 8T 适配

建议继续使用 [R550 接入步骤](08-r550-ros2.md)中的 Atlas 源码子集，保留树莓派 5 实车配置作为对照。两包的 STM32 通信、M10P 驱动、差速导航参数和 SLAM Toolbox 文件内容一致。未发现需要因更换主控而重写这些模块的源码证据。轮趣资料中的华为 Atlas 手册指向 Atlas 200I DK A2，未找到本包已在香橙派上通过实测的记录。

## 比较范围与文件校验

2026-12-14 在本地只读检查轮趣“7.ROS源码 / ROS2源码 / Humble源码”下的两份原始 ZIP。以下文件统计为 `observed-pass`。范围不含树莓派上运行的容器、编译目录、现场修改和外部调试脚本。

| 源码包 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `树5_wheeltec_ros2_src_20260903.zip` | 701884522 | `31f62b7a3828d08700520942fe1f2c181fd8afee448460e29a2f07a59c1d50a9` |
| `Atlas_wheeltec_ros2_src_20260901.zip` | 847464109 | `923b28e2665adc829c92684d96752c4be96d0639810e40a09e8a7938670e08e6` |

按 ZIP 内相对路径配对，忽略目录项，逐文件读取解压后的字节并计算 SHA-256。修正树莓派包中文文件名解码后，两个包中的 `wheeltec_imu/imu_tf_broadcaster/使用说明.txt` 匹配。未忽略换行、缓存或二进制文件。权限单独比较。

| 范围 | 树莓派 5 | Atlas | 同路径同内容 | 同路径不同内容 | 树莓派独有 | Atlas 独有 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 完整源码包 | 3892 | 4118 | 3799 | 49 | 44 | 270 |
| `chassis/r550.py` 选中的 11 个包 | 891 | 894 | 880 | 10 | 1 | 4 |

完整包中的 49 项内容变化含 10 个 Python 字节码文件。另有 1524 个共有文件的 ZIP 执行权限位不同，选中范围内有 204 个。部署时使用构建系统安装可执行入口，排除旧缓存，避免照搬宽松权限。

## 影响 R550 的源码差异

下表路径相对压缩包的 `src/`。行号采用 Atlas 原包，生成副本中的 YAML 行号可能变化。

| 模块 | 逐文件比较 | 对案例 6 的影响 |
| --- | --- | --- |
| 串口与底盘 | `depend/serial_ros2` 59 个文件相同。`turn_on_wheeltec_robot` 26 个文件中仅 `launch/robot_mode_description.launch.py` 的日志与 URDF 存在性提示不同 | 保留 `wheeltec_robot.cpp`、串口协议与启动逻辑。两个包的默认车型都需要调整 |
| 车型与外设 | `wheeltec_robot_urdf` 共享的 583 个文件相同，树莓派额外提供 `s300_mini_robot.urdf`。消息包 4 个文件、超声波包 16 个文件均相同 | R550 使用的 `mini_diff_robot.urdf` 无版本差异 |
| M10P | `lslidar_driver` 47 个文件、`lslidar_msgs` 15 个文件全部相同 | Atlas 另带点云转换包，选用 M10P UART 分支时直接发布扫描数据 |
| 建图 | `wheeltec_robot_slam/wheeltec_slam_toolbox` 的 9 个文件全部相同 | Atlas 另含 246 个 ORB-SLAM2 目录文件，含 Git 元数据。二维雷达建图无需引入 |
| 导航 | `wheeltec_robot_nav2` 105 个文件中只改了保存地图的路径和示例地图 PGM、YAML。两包 `navigation2-humble` 的 1257 个文件仅两个字节码不同 | `param_mini_diff.yaml` 相同。板上系统 Nav2 与包内源码的插件兼容性仍需检查 |
| 自动重定位 | Atlas 改了算法和启动文件，加入距离场搜索与分级细化。另有两项字节码变化，新增三个 Python 副本及一份参数文件 | 先保持关闭。启用前补齐参数安装并传入实际地图，不能据源码推断定位精度提升 |
| 航点 | `nav2_waypoint_cycle` 只有两个字节码不同 | 两包都有键盘线程，无终端部署需单独处理 |

选中范围外，树莓派包独有 `ollama_ros_chat-ros2` 和 `stepper_arm`。Atlas 的 AIUI 启动默认麦克风从 `M2` 改为 `NEW_M2`，Qt 脚本、路径跟随和充电代码也有目录变化。RTAB-Map 的导航参数另有差异。上述功能不在当前二维导航入口内。

## 香橙派接入前的修改与核对

下表分析原包，处理建议标为 `inferred`。后续[香橙派 AIpro 8T 编译记录](12-aipro-8t-ros2-install-and-build.md)已验证裁剪副本能构建，并补齐自动重定位 YAML 的安装项。设备与实车行为仍为 `untested`。

| 时机 | 源码位置 | 应采取的措施 |
| --- | --- | --- |
| 准备源码 | `turn_on_wheeltec_robot/config/wheeltec_param.yaml` 第 17、29、45 行 | 原包均为 `mini_mec`。现有 `chassis/r550.py prepare` 已在副本改成 `mini_diff`，保留 `ls_M10P_uart` 和 `stm32`。检查安装目录生效值 |
| 接通串口 | `turn_on_wheeltec_robot/wheeltec_udev.sh` 第 2–13 行、`launch/base_serial.launch.py` 第 45–55 行 | 两包规则都假定底盘序列号 `0002`、雷达 `0001`，覆盖 ttyUSB、ttyCH343USB、ttyACM。逐个核实实际设备标识与驱动。沿用两个独立别名，底盘为 115200。若需新规则，限定到实测设备并用 dialout 组和 0660 权限，避免原脚本批量写入 0777 |
| 编译和启动 | `wheeltec_robot_nav2/launch/wheeltec_nav2.launch.py` 第 18、33、69–71 行 | 关闭重定位仍会查询该包，保留安装。检查系统 Nav2 的 MPPI 和 Rotation Shim 插件是否可加载。航点节点默认启动，`nav2_waypoint_cycle/waypoint_cycle.py` 的监听线程在第 31–32 行尝试打开 `/dev/tty`。无终端服务应将该节点改为可选或禁用键盘线程 |
| 保存及加载地图 | `wheeltec_robot_nav2/launch/save_map.launch.py`、`wheeltec_robot_slam/wheeltec_slam_toolbox/config/mapper_params_localization.yaml` 第 21 行 | 保存路径从树莓派的 `/home/wheeltec/wheeltec_ros2` 改成 Atlas 的 `/home/HwHiAiUser/wheeltec_ros2`。两者均偏离案例工作空间。继续用外部地图前缀和显式地图路径。若切换到 SLAM Toolbox 定位，另改其残留路径 |
| 启用自动重定位前 | `auto_relocalization/launch/auto_relocalization.launch.py` 第 8–19 行、`setup.py` 第 9–14 行 | Atlas 启动文件读取包共享目录中的 `config/relocalization.yaml`，安装清单只列出索引、描述文件和启动文件。需把 YAML 加入安装清单，并覆盖 YAML 及节点中残留的树莓派地图路径 |
| 接入传感器 | `turn_on_wheeltec_robot/config/robot_model.yaml` 第 32–37 行、`launch/robot_mode_description.launch.py` 第 85–113 行 | 雷达驱动使用 `laser`，静态 TF 默认前移约 5.13 cm、高约 9.45 cm。URDF 的 `laser_link` 是另一个坐标系。按实测核对扫描朝向和安装位置。启用 URDF 时检查 `camera_link`，静态发布和 URDF 分别使用 `base_footprint`、`base_link` 作为父坐标系，应只保留一条有效父链 |
| 允许车辆运动前 | `wheeltec_robot_nav2/param/wheeltec_params/param_mini_diff.yaml` 第 124–127、227、281 行 | 默认局部与全局轮廓均为纵向 −0.03 至 0.20 m、横向 ±0.09 m。按实车外廓复核两份参数。雷达裁剪为 110° 至 250°，控制器允许负向速度。复核后方盲区、倒车恢复、里程计尺度、停车距离及转向超调 |

先把静止数据、TF 和导航插件加载作为独立验收项。原车现场改过车型，树莓派压缩包的出厂参数无法代表实车现状。更换主控也不能据此判定原有停车和转向超程已解决。
