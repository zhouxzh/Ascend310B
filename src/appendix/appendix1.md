# 附录 1：开发板环境

## 昇腾310B开发板介绍 {#src-appendix-appendix1-h1}

OrangePi AIpro(8T)开发板由香橙派联合华为推出。它采用昇腾AI技术路线，搭载昇腾310B处理器（4核64位处理器 + AI处理器），集成图形处理器，支持8TOPS INT8的AI算力。板载8GB/16GB LPDDR4X内存，并支持外接32GB至256GB的eMMC模块，同时支持双4K高清输出。

OrangePi AIpro(8T)拥有丰富的接口资源，包括两个HDMI输出、GPIO接口、Type-C电源接口、支持SATA/NVMe SSD 2280的M.2插槽、TF插槽、千兆网口、两个USB3.0、一个USB Type-C 3.0、一个Micro USB（用于串口打印调试）、两个MIPI摄像头接口以及一个MIPI屏幕接口等。此外，还预留了电池接口。

该开发板广泛适用于AI边缘计算、深度视觉学习、视频流AI分析、自然语言处理、智能小车、机械臂、无人机、云计算、AR/VR、智能安防及智能家居等领域，覆盖AIoT的各个行业。在软件方面，OrangePi AIpro(8T)支持Ubuntu和openEuler操作系统，能够满足大多数AI算法原型验证及推理应用开发的需求。在这个教程中，我们只介绍基于Ubuntu操作系统的昇腾310B开发流程。

![香橙派 AI Pro 开发板外观](img1/aipro.png){#fig:aipro width=70% .center}

*图1　香橙派AI Pro开发板外观*

### 开发板详细视图 {#src-appendix-appendix1-h2}

接线时先看正面接口，安装存储模块或调整启动拨码时再看背面。使用 GPIO 前，对照引脚编号和电压标注，避免把供电引脚当作信号引脚。

![正面标注视图](img1/1.png){#fig:1 width=100% .center}

*图2　开发板正面接口与部件*

![背面标注视图](img1/2.png){#fig:2 width=100% .center}

*图3　开发板背面接口与部件*

![GPIO接口定义](img1/3.png){#fig:3 width=70% .center}

*图4　开发板GPIO引脚定义*

---

## 配件准备 {#src-appendix-appendix1-h4}

先备齐启动介质和电源。需要在本机桌面操作时，再准备显示器、HDMI 线、USB 键盘和鼠标。下面按用途说明常见配件。

### 启动介质与桌面连接

刷写系统镜像时，TF 卡用于存放系统，读卡器用于把卡接到电脑。建议准备 64 GB 及以上、Class 10 或更高等级的 TF 卡。图中的 32 GB 卡用于辨认外形。选择 USB 3.0 读卡器可以缩短写入时间。

![TF卡](img1/tf.jpg){#fig:tf width=46% .figure-group data-brand-cover="ffffff:3,2 52,2 52,12 3,12;cf171c:29,39 64,39 64,55 29,55"} ![TF卡读卡器](img1/reader.jpg){#fig:reader width=46% data-brand-cover="066c3c:4,1 25,1 25,12 4,12;777890:48,42 69,33 73,38 51,46;d33731:74,47 82,51 79,55 72,51"}

*图5　刷写系统镜像所需的 TF 卡和读卡器*

开发板端使用标准 HDMI 接头。显示端如果也是标准接口，选两端均为标准 HDMI 的线；如果是小型接口，先确认属于 Mini HDMI 还是 Micro HDMI，再选相应转接线。这两种小型接头的尺寸不同。

![两端均为标准 HDMI 的线缆](img1/hdmi.jpg){#fig:hdmi width=46% .figure-group data-brand-cover="066b3b:4,1 25,1 25,12 4,12;777588:54,77 71,65 75,69 58,81"} ![标准 HDMI 转小型 HDMI 线](img1/minihdmi.jpg){#fig:minihdmi width=46% data-brand-cover="02c383:3,1 30,1 30,10 3,10;28282b:70,34 83,42 72,48 64,42"}

*图6　显示器接线时可选的 HDMI 接头组合*

供电使用支持 USB-C PD 20 V 输出、额定功率为 65 W 的适配器。USB OTG 转接线用于数据接口扩展，Micro USB 数据线用于连接电脑和开发板调试串口。连接时先认清接口的用途。需要有线网络时，可接开发板的千兆网口。

![USB-C PD电源](img1/power.png){#fig:power width=30% .figure-group} ![USB OTG 数据转接线](img1/otg.png){#fig:otg width=30%} ![Micro USB 串口调试线](img1/microusb.png){#fig:microusb width=30%}

*图7　供电、USB 外设连接与串口调试所用配件*

### 散热与扩展存储

外壳用于保护开发板。持续高负载运行时，建议准备散热片和主动风扇；安装后确认外壳没有堵住进出风口。板载风扇接口为 2 针、12 V。

![保护外壳](img1/cover.png){#fig:cover width=46% .figure-group} ![散热风扇与散热片](img1/fan.png){#fig:fan width=46%}

*图8　开发板的保护外壳与主动散热配件*

板背面的 M.2 接口支持 2280 规格的 PCIe NVMe SSD，也支持 SATA（NGFF）SSD。两者外形相近，选购时核对接口协议，装作系统盘前还要核对镜像和启动方式。

![PCIe NVMe 固态硬盘](img1/nvme.png){#fig:nvme width=46% .figure-group} ![SATA（NGFF）固态硬盘](img1/ngff.png){#fig:ngff width=46%}

*图9　两种外形相近的 M.2 SSD*

如果选用 eMMC 启动，需准备与开发板适配的专用模块。安装前先辨认正面的芯片和背面的连接器，再按板上接口方向对齐。

![eMMC模块正面](img1/emmc1.png){#fig:emmc1 width=46% .figure-group} ![eMMC模块背面](img1/emmc2.png){#fig:emmc2 width=46%}

*图10　eMMC 模块的两个安装识别面*

### 摄像头与显示屏

USB 摄像头接 USB 口，IMX219 摄像头的排线接 MIPI-CSI，MIPI 显示屏的排线接 MIPI-DSI。摄像头和显示屏的排线外观可能相似，接线时以板上的接口标识为准。

![USB摄像头](img1/camera.png){#fig:camera width=30% .figure-group} ![MIPI-CSI 摄像头（输入）](img1/csi.png){#fig:csi width=30%} ![MIPI-DSI 显示屏（输出）](img1/dsi.png){#fig:dsi width=30%}

*图11　图像采集和显示所用的三种外设*

## 操作系统安装 {#src-appendix-appendix1-h5}

作为华为昇腾生态的重要成员，OrangePi AIpro(8T)支持Ubuntu和openEuler两种操作系统。由于开发板板载无预装系统，我们需要通过电脑将系统镜像刷写到TF卡中。建议使用Windows 11或Ubuntu 22.04及以上版本的PC进行操作。

首先，访问香橙派官网的[技术支持页面](http://www.orangepi.cn/html/hardWare/computerAndMicrocontrollers/service-and-support/Orange-Pi-AIpro.html)。

![技术支持页面](img1/技术支持.png){#fig:技术支持 width=70% .center}

*图12　香橙派AI Pro技术支持入口*

在页面下方找到“官方镜像”区域。官方提供了预装昇腾NPU应用环境及软件的Ubuntu和openEuler镜像，极大地方便了开发者快速上手。

![官方镜像](img1/官方镜像.png){#fig:官方镜像 width=70% .center}

*图13　香橙派AI Pro官方系统镜像列表*

### 镜像下载 {#src-appendix-appendix1-h6}

#### Ubuntu {#src-appendix-appendix1-h7}

1. **点击下载**：点击Ubuntu镜像对应的下载按钮。

   ![Ubuntu 镜像卡片上的下载按钮](img1/download_ubuntu.png){#fig:download_ubuntu width=30% .center}

   *图14　Ubuntu镜像下载入口*

2. **获取提取码**：复制弹出的百度网盘提取码，并点击跳转链接。

   ![镜像下载弹窗中的提取码和跳转按钮](img1/copyandjump.png){#fig:copyandjump width=50% .center}

   *图15　Ubuntu镜像网盘提取码与跳转入口*

3. **选择镜像文件**：在网盘中找到名为`Ubuntu`的文件夹并进入。

   ![网盘文件列表中标出的 Ubuntu 镜像目录](img1/folder.png){#fig:folder width=100% .center}

   *图16　网盘中的Ubuntu镜像目录*

4. **文件说明**：
   - `.xz`后缀文件为镜像压缩包。
   - 同目录中提供的校验文件用于验证下载完整性。使用校验文件或下载页注明的摘要算法。

5. **选择版本**：
   - **Desktop**：包含GUI图形化界面，适合初学者和需要桌面环境的用户。
   - **Minimal**：仅包含命令行界面，适合高级用户或服务器用途。

   **建议初学者下载带有`Desktop`字样的镜像。**

   ![选择镜像](img1/chooseubuntu.png){#fig:chooseubuntu width=100% .center}

   *图17　选择Ubuntu系统镜像版本*

6. **下载与解压**：下载完成后，请先校验文件完整性，再解压`.xz`压缩包得到`.img`镜像文件。

<!-- #### openEuler

1. **点击下载**：点击openEuler镜像对应的下载按钮。

   ![下载](img1/download_openeuler.png){#fig:download_openeuler width=70%}

2. **获取提取码**：复制提取码并跳转。

   ![跳转](img1/cpjp.png){#fig:cpjp width=70%}

3. **选择镜像文件**：在网盘中进入`OpenEuler`文件夹。

   ![文件夹](img1/folderr.png){#fig:folderr width=70%}

4. **选择版本**：目前官方仅提供带有GUI图形化界面的openEuler镜像。

   ![OpenEuler](img1/chooseeuler.png){#fig:chooseeuler width=70%}

5. **下载与解压**：同样，下载后请先校验再解压。 -->

### 校验下载文件 (MD5) {#src-appendix-appendix1-h8}

先校验下载的压缩文件，再解压。下面以发布方提供 MD5 摘要为例。若发布方注明使用 SHA-256 等其他算法，应使用对应命令，不能把不同算法的摘要互相比较。

- **Windows**：
  在镜像文件所在文件夹内按住 **Shift** 键并点击鼠标右键，选择“在终端中打开”或“在此处打开Powershell窗口”。输入以下命令（文件名请根据实际情况修改）：

   ```powershell
   certutil -hashfile opiaipro_ubuntu22.04_desktop_aarch64_20241128.img.xz md5
   ```

   将输出的MD5值与同目录下`.sha`文件中的内容进行比对。

   ![终端](img1/shell.png){#fig:shell width=30% .center}

   *图18　在Windows中打开镜像目录的终端*

   ![md5校验](img1/md5.png){#fig:md5 width=100% .center}

   *图19　在Windows中校验镜像的MD5*

- **Ubuntu**：

   ```bash
   md5sum <filename>
   ```

- **macOS**：

   ```bash
   md5 <filename>
   ```

若校验值一致，说明文件完整，可进行解压；若不一致，请重新下载。

### 刷写系统到TF卡 {#src-appendix-appendix1-h9}

#### 工具准备 {#src-appendix-appendix1-h10}

- **下载链接**： [官网](http://www.orangepi.cn/html/hardWare/computerAndMicrocontrollers/service-and-support/Orange-Pi-AIpro.html) ｜ [百度网盘](https://pan.baidu.com/s/1Jho73pw91r5GJD2KijY45Q?pwd=3xuz#list/path=%2F)

1. **SD Card Formatter**：用于格式化TF卡，确保存储卡状态良好。
2. **balenaEtcher**：用于将`.img`镜像文件烧录到TF卡。**注意：建议使用1.19.25及以下版本，以避免兼容性问题。**

#### 格式化TF卡 {#src-appendix-appendix1-h11}

1. 将TF卡插入读卡器，连接至电脑。
2. 打开 **SD Card Formatter**，确认选中了TF卡对应的盘符，再点击右下角的 **Format**。

   ![核对 TF 卡盘符](img1/SDFmt.png){#fig:SDFmt width=46% .figure-group .figure-detail} ![确认盘符后点击 Format](img1/fmt.png){#fig:fmt width=46%}

   *图20　在 SD Card Formatter 中选择目标盘并启动格式化*

3. **格式化将清除TF卡上的所有数据。** 再次核对目标盘符，确认无误后点击“是”。看到完成提示后点击“确定”。

   ![确认将清除 TF 卡上的数据](img1/warning.png){#fig:warning width=46% .figure-group .figure-detail} ![确认格式化成功](img1/fmtfin.png){#fig:fmtfin width=46%}

   *图21　TF 卡格式化前后的确认提示*

#### 烧录镜像（以Ubuntu为例） {#src-appendix-appendix1-h12}

1. 打开 **balenaEtcher**，选择“Flash from file”（从文件烧录）。

   ![balenaEtcher 起始页上标出的 Flash from file 按钮](img1/ether1.png){#fig:ether1 width=70% .center}

   *图22　balenaEtcher烧录工具*

2. 选择解压后的镜像文件（`.img`格式），然后点击“Select target”选择您的TF卡。

   ![balenaEtcher 的目标磁盘选择界面](img1/chooseether.png){#fig:chooseether width=70% .center}

   *图23　选择镜像及目标TF卡*

3. 点击“Flash!”开始烧录。
4. 写入结束后，等待软件自动校验。显示完成提示后关闭软件，再安全弹出TF卡。

   ![正在写入镜像](img1/dd.png){#fig:dd width=30% .figure-group .figure-detail} ![正在校验写入结果](img1/val.png){#fig:val width=30%} ![烧录和校验完成](img1/finish.png){#fig:finish width=30%}

   *图24　balenaEtcher 烧录镜像的三个阶段*

#### 其他存储介质说明 {#src-appendix-appendix1-h13}
- **eMMC**：板载无eMMC，需购买专用模块。刷写方法请参考香橙派用户手册。
- **SSD**：支持M.2 SSD启动，但兼容性有限（仅支持特定品牌型号），且需自行准备。初学者不推荐直接使用SSD作为系统盘。

#### 设置启动模式 {#src-appendix-appendix1-h14}

香橙派 AIpro 8T 支持从 TF 卡、eMMC 或 M.2 SSD 启动。背面的 `BOOT1` 和 `BOOT2` 共同选择启动介质。按开关旁的 `L`、`R` 丝印定位，避免翻板后把左右看反。

![boot开关](img1/bootswitch.png){#fig:bootswitch width=50% .center}

*图25　开发板启动拨码开关的位置*

**表1　拨码开关与启动设备对应关系**

| BOOT1 | BOOT2 | 启动设备 |
| :---: | :---: | :---: |
| L（左） | L（左） | 未使用 |
| R（右） | R（右） | TF 卡 |
| L（左） | R（右） | eMMC |
| R（右） | L（左） | M.2 SSD（NVMe 或 SATA） |

关闭系统并拔掉电源线后调整拨码，再重新接通电源。新的启动配置在上电时生效，仅按 `RESET` 不会重新读取拨码。SSD 需要有可启动的系统镜像。进入系统后，可用 `findmnt -no SOURCE /` 和 `lsblk -o NAME,TYPE,TRAN,MOUNTPOINT` 核对根文件系统所在的磁盘。

## 启动开发板 {#src-appendix-appendix1-h15}

### 观察上电指示灯 {#src-appendix-appendix1-power-and-system-leds}

香橙派 AIpro 8T 有两颗板载绿灯，可按位置区分。

| 指示灯 | 位置 | 上电后如何判断 |
| --- | --- | --- |
| 电源指示灯 | 靠近关机按键 | 由硬件控制。亮起表示开发板已上电。熄灭时先检查 Type-C 电源和线缆。 |
| 系统指示灯 | `MIPI LCD` 与 `CAMERA0` 之间 | 由 `GPIO4_19` 控制。香橙派官方 Linux 镜像默认点亮，亮起可确认内核已启动。灯的行为取决于所用镜像。 |

电源灯亮而系统灯未亮时，记录两灯状态，核对拨码和启动介质，再看 HDMI0 或调试串口的启动输出。系统灯亮后，接入同一局域网，在板端运行 `ip -br -4 addr` 或查看路由器的 DHCP 租约，并用网口 MAC 核对设备身份。SSH 是否可用需要单独验证。[香橙派 AIpro 快速上手指南](https://www.hiascend.com/zh/developer/techArticles/20240301-1)

### 方式一：图形化界面启动 {#src-appendix-appendix1-h16}

1. **硬件连接**：
   - 装好已刷写系统镜像的启动介质。使用 TF 卡时两个开关均拨至 `R`。使用 M.2 SSD 时，`BOOT1` 拨至 `R`，`BOOT2` 拨至 `L`。
   - 将HDMI线连接至**HDMI0**接口（靠近USB 3.0接口的那个）。
   - 连接鼠标和键盘。
   - 最后，接入Type-C电源。

   ![显示器接 HDMI0](img1/HDMI0.png){#fig:HDMI0 width=46% .figure-group .figure-detail} ![电源接 USB-C 供电口](img1/typecp.png){#fig:typecp width=46%}

   *图26　图形界面启动所用的显示接口和供电接口*

2. **系统启动**：
   - 上电后，风扇会全速旋转，随后声音变小，屏幕显示启动画面。
   - 稍候进入登录界面。

   ![连接显示器后出现的 Ubuntu 图形登录界面](img1/beforelogin.png){#fig:beforelogin width=70% .center}

   *图27　Ubuntu图形界面的登录页*

3. **登录系统**：
   这些账号密码是Orange Pi公开发布的出厂默认值，不是课程私密凭据。首次登录后应立即修改。
   - 默认普通用户：`HwHiAiUser`，密码：`Mind@123`
   - 默认Root用户：`root`，密码：`Mind@123`

   输入密码登录进入桌面环境。

   ![登录成功后出现的 Ubuntu 桌面](img1/logingui.png){#fig:desktop width=70% .center}

   *图28　开发板登录后的Ubuntu桌面*

   若无法登陆请检查输入的密码是否正确，大小写以及符号是否正确

   默认账户表格：

   **表2　开发板镜像的默认账户**

   | 用户名 | 密码 |
   | :---: | :---: |
   | root | Mind@123 |
   | HwHiAiUser | Mind@123 |

### 方式二：串口登录 {#src-appendix-appendix1-h17}

如果暂时没有显示器、键盘和鼠标，也可以通过串口登录开发板。建议初学者使用开发板自带的Micro USB接口，该方法不需要额外接线，只需要一根Micro USB数据线，接入电脑后打开设备管理器查询对应的串口，然后使用PUTTY进行连接即可。

![红色箭头标出开发板的 Micro USB 调试串口](img1/microusbser.png){#fig:microusbser width=65% .center .text-flow}

*图29　开发板Micro USB调试串口*

1. **使用Micro USB数据线连接开发板和电脑，此时请不要给开发板上电。**
2. **打开电脑的设备管理器，选择端口，寻找开发板对应的串口端口号**

   ![在设备管理器的端口列表中读取串口号](img1/ttl.png){#fig:ttl width=65% .center .text-flow}

   *图30　Windows设备管理器中的串口号*

3. **打开串口调试软件（PUTTY）**

   ![PuTTY 的 Serial 连接设置界面](img1/putty.png){#fig:putty width=70% .center}

   *图31　PuTTY串口连接参数*

   将Connection Type选择为```Serial```，然后在Serial Line处将端口号修改为设备管理器中查到的端口号，如作者此处端口号为```COM3```，此外，还需要将Speed从9600修改为115200，最后点击Open打开串口。
4. **给开发板上电，等待出现```Ubuntu 22.04.3 LTS orangepiaipro ttyAM0```字样，输入登录的用户名HwHiAiUser并回车，然后输入密码Mind@123并回车，注意在输入密码的时候屏幕并不会显示任何东西，登陆后的界面如图所示。**

   ![串口](img1/serial.png){#fig:serial width=70% .center}

   *图32　开发板串口登录提示*

   ![登录成功](img1/login.png){#fig:login width=70% .center}

   *图33　开发板串口登录成功界面*

## 网络连接 {#src-appendix-appendix1-h18}

### 无线网络连接 (WiFi) {#src-appendix-appendix1-h19}

开发板板载了WiFi模块，可以通过命令行工具`nmcli`轻松连接无线网络。

1. **扫描WiFi**
   ```bash
   nmcli dev wifi list
   ```

2. **连接WiFi**
   按提示输入 Wi-Fi 名称和密码。密码由 NetworkManager 交互读取。
   ```bash
   read -r -p "Wi-Fi SSID: " wifi_ssid
   nmcli --ask dev wifi connect "$wifi_ssid"
   ```

3. **查看连接状态**
   ```bash
   nmcli connection show
   ```

如果不熟悉命令参数，也可以使用`nmtui`提供的终端图形界面连接WiFi：

1. **打开NetworkManager终端界面**
   ```bash
   sudo nmtui
   ```
   接着就会出现如下的界面：

   ![nmtui](img1/nmtui.png)

   *图34　NetworkManager终端界面主菜单*

2. **选择无线网络**
   在界面中选择`Activate a connection`，进入连接列表后选择需要连接的WiFi名称。

   ![nmtui2](img1/nmtui2.png)

   *图35　在NetworkManager连接列表中选择无线网络（网络名称已匿名化）*

3. **输入密码并连接**
   按提示输入WiFi密码，确认后等待连接状态变为已连接。完成后选择`Back`返回，再选择`Quit`退出。

   ![nmtui3](img1/nmtui3.png)

   *图36　NetworkManager无线网络连接界面（网络名称已匿名化）*

4. **确认网络状态**
   ```bash
   nmcli connection show
   ip addr
   ```

### 有线网络连接 {#src-appendix-appendix1-h20}

如果有线网络可用，直接插入网线即可。可以通过以下命令查看IP地址：
```bash
ip addr
```
或者
```bash
ifconfig
```

## 远程连接 (SSH) {#src-appendix-appendix1-h21}

为了方便开发，通常我们会使用个人电脑通过SSH远程连接到开发板。

1. **获取开发板IP地址**
   使用上述`ip addr`命令获取开发板的IP地址（通常在`wlan0`或`eth0`接口下）。

2. **使用SSH客户端连接**
   在你的个人电脑终端（Windows可以使用CMD、PowerShell或Putty，Mac/Linux使用Terminal）中输入：
   ```bash
   ssh HwHiAiUser@<开发板IP地址>
   ```
   例如，以下文档专用地址需替换为实际开发板 IP：
   ```bash
   ssh HwHiAiUser@192.0.2.10
   ```
   默认密码为：`Mind@123`。这是公开发布的出厂默认值，首次登录后必须修改。

### Windows PowerShell 配置 SSH 密钥免密码登录 {#src-appendix-appendix1-h21-key-login}

首次使用密码登录确认开发板身份后，可以把开发机的公钥写入开发板账户。以后使用相同的
开发机账户连接同一块板时，SSH 会使用私钥认证，不再要求输入开发板密码。密钥登录只省去
认证步骤；它不替代对开发板 IP、用户名和主机密钥指纹的核对。

1. **先核对主机身份**

   第一次连接会显示开发板的主机密钥指纹。应在开发板本地终端核对后再接受，而不是因为
   连接方便就直接输入 `yes`：

   ```bash
   ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
   ```

   若某个 IP 曾属于另一台板，SSH 可能报告主机密钥变化。先确认该 IP 确实是目标板，再只
   删除该目标的旧记录：

   ```powershell
   ssh-keygen -R <开发板IP地址>
   ```

   不要删除整个 `known_hosts` 文件。

2. **在 Windows PowerShell 生成 Ed25519 密钥**

   以下命令只在本机尚未创建该密钥时生成它。私钥文件不得发送给开发板、其他电脑或 Git
   仓库；只有 `.pub` 公钥可以安装到开发板。

   ```powershell
   $key = Join-Path $env:USERPROFILE '.ssh\id_ed25519'

   if (-not (Test-Path -LiteralPath $key)) {
     ssh-keygen -t ed25519 -a 64 -f $key
   }
   ```

   根据提示设置私钥口令。口令保护的是开发机上的私钥，不是开发板账户密码。若需要自动化
   执行部署，可通过受保护的本机 SSH agent 管理私钥；不要为了省事把私钥提交到项目中。

3. **使用一次开发板密码安装公钥**

   将 `<开发板IP地址>` 替换为实际地址。此命令会要求输入一次 `HwHiAiUser` 的开发板密码，
   并创建权限正确的 `.ssh` 目录和 `authorized_keys` 文件。`${key}.pub` 使用花括号明确
   指出变量边界，避免 PowerShell 将 `$key.pub` 误解析为名为 `pub` 的属性。

   ```powershell
   Get-Content -Raw -LiteralPath "${key}.pub" | ssh HwHiAiUser@<开发板IP地址> `
     'umask 077; mkdir -p ~/.ssh; cat >> ~/.ssh/authorized_keys; chmod 700 ~/.ssh; chmod 600 ~/.ssh/authorized_keys'
   ```

   对同一把密钥只需执行一次。若误重复执行，只会在 `authorized_keys` 中留下重复的同一公钥，
   不会生成新的访问权限；可在开发板上人工去重，但不要修改其他用户的条目。

4. **验证免密码登录**

   `BatchMode=yes` 会禁止 SSH 回退到交互式密码输入，因此该命令成功才说明公钥认证已生效：

   ```powershell
   ssh -o BatchMode=yes -o IdentitiesOnly=yes -i $key `
     HwHiAiUser@<开发板IP地址> 'hostname; whoami'
   ```

   正常情况下会输出开发板主机名和 `HwHiAiUser`，且不再要求输入开发板密码。若仍然要求密码，
   先在开发板本地终端检查目录、文件权限和归属：

   ```bash
   ls -ld ~/.ssh
   ls -l ~/.ssh/authorized_keys
   ```

   `.ssh` 应为 `700`，`authorized_keys` 应为 `600`，两者均应归 `HwHiAiUser` 所有。还应确认
   当前 PowerShell 会话中的 `$key` 指向实际私钥文件，公钥路径写法为 `"${key}.pub"`，而不是
   未定义变量时会指向当前目录 `.pub` 的 `"$key.pub"`。

5. **可选：为常用开发板设置别名**

   在 `C:\Users\<Windows用户名>\.ssh\config` 中添加一段配置后，可以用别名连接。不要把真实
   IP、用户名、私钥或口令写入公开仓库。

   ```text
   Host ascend310b
     HostName <开发板IP地址>
     User HwHiAiUser
     IdentityFile ~/.ssh/id_ed25519
     IdentitiesOnly yes
   ```

   之后可使用：

   ```powershell
   ssh ascend310b
   scp .\example.txt ascend310b:~/
   ```

## 验证开发环境 {#src-appendix-appendix1-h22}

系统启动并连接网络后，我们需要验证昇腾AI处理器的状态以及开发环境是否正常。

1. **查看NPU状态**
   使用`npu-smi`工具查看NPU的详细信息，包括温度、功耗、算力利用率等。
   ```bash
   npu-smi info
   ```
   下面摘录了输出中的主要字段。设备型号为310B4，健康状态显示为`OK`。
   ```text
   npu-smi 23.0.0
   NPU 0: 310B4, Health OK
   Power: 12.8 W, Temperature: 45 C
   Chip 0, Device 0, Bus-Id 0000:00:00.0
   AICore: 0%, Memory: 2433 / 7564 MB
   Hugepages: 0 / 0
   ```

2. **检查CANN环境**
   官方镜像通常已预装CANN（Compute Architecture for Neural Networks）。可以通过检查环境变量或运行简单命令来确认。
   通常环境变量设置在`.bashrc`中，尝试执行：
   ```bash
   echo $ASCEND_HOME_PATH
   ```
   或者检查编译器版本：
   ```bash
   c++ --version
   ```

## 安装统一的案例 Python 环境

案例 1 至案例 9 共用用户拥有的 `ascend` Conda 环境，Python 固定为 3.9.25，ABI 为 `cpython-39-aarch64-linux-gnu`。CANN、NPU 驱动与固件由开发板系统提供。首次配置前，核对板端 CANN 与驱动的版本，并确认所用案例的要求。

在开发板终端执行下列命令。已克隆仓库时直接进入已有目录。

```bash
git clone https://github.com/zhouxzh/Ascend310B.git ~/Ascend310B
cd ~/Ascend310B
bash dependencies/setup_ascend.sh --check
```

| 安装入口 | 用途 |
| --- | --- |
| `--check` | 逐案例核对分发包版本、真实导入、系统包和 `pip check` |
| `--repair` | 在现有 `ascend` 环境只安装尚未存在的 Python 分发包，报告版本差异和依赖冲突 |
| `--create` | 在没有 `ascend` 环境的新板上创建 Python 3.9.25 环境，按统一清单安装并检查 |
| `--system-plan` / `--system-install` | 模拟查看系统依赖变更，再由管理员交互确认安装 |

```bash
# 尚未创建 ascend 时
bash dependencies/setup_ascend.sh --create
# 已有 ascend、存在缺失 Python 包时
bash dependencies/setup_ascend.sh --repair
```

统一清单 `dependencies/requirements-ascend.txt` 列出了案例所需的 Python 包及其版本，并为 MindSpore、`aclruntime` 和 `ais-bench` 指定了官方 wheel 和 SHA-256 校验值。`aclruntime` 供案例 3 的 AIS Bench 对照工具使用，案例 5 使用 CANN 自带的 PyACL。新建环境时，由统一脚本按清单和约束文件安装依赖。

### 系统依赖与外设

摄像头枚举、音频播放、示波器和 SDR 采集需要 Ubuntu 系统库。统一脚本提供 `--system-plan` 和 `--system-install`，也可使用下列等价命令。先模拟安装并检查是否会升级或删除已有组件，再在有管理员权限的开发板终端执行安装。

```bash
apt-get -s install --no-install-recommends \
  v4l-utils alsa-utils pulseaudio-utils libportaudio2 \
  gcc pkg-config libsigrok-dev sigrok-cli libfftw3-single3 rtl-sdr espeak-ng
sudo apt-get install -y --no-install-recommends \
  v4l-utils alsa-utils pulseaudio-utils libportaudio2 \
  gcc pkg-config libsigrok-dev sigrok-cli libfftw3-single3 rtl-sdr espeak-ng
```

ROS 2、Docker 和机器人外设的可选依赖按案例 6 的说明准备；真实摄像头、音频、仪器的功能验收需要接入对应设备。系统包安装不替代 CANN 安装。

### 激活并验证运行环境

每次开展案例实验，先在同一个终端激活环境及 CANN。

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
python -V
python -c "import acl, aclruntime; print(acl.__file__, aclruntime.__file__)"
python -m pip check
```

使用统一环境检查脚本复核九个案例的依赖，之后按案例的 README 下载与所用算力档位匹配的模型。具体 NPU、Web、音频与外设的运行验证在各案例中完成。

## 注意事项 {#src-appendix-appendix1-notes}

- **按芯片和可用内存选模型。** NPU 算力档位相同的开发板可能配有不同容量的内存。选模型时，同时检查芯片型号和运行前的可用内存，并为服务进程、中间张量及缓存留出空间。聊天模型还受上下文长度和缓存配置影响，具体选择见[案例 9 的板卡内存说明](../experiment/case9.md#case9-model-memory)。
- **更新环境前先检查依赖与运行中的服务。** 使用统一脚本定位缺项。若软件源返回 404，先检查软件源地址并刷新索引，再模拟安装，确认变更范围。已有案例服务正在运行时，先安排停机维护，再切换环境。
- **启动前核对模型、数据与前端文件。** 下载中断后，按案例说明重新校验文件完整性。Web 页面无法加载时，检查前端构建产物是否齐全。聊天服务首次加载模型可能需要较长时间，可结合服务日志、健康接口和可用内存判断是否已就绪。
- **遇到存储异常时先恢复存储。** 如果出现持续的 I/O 错误或文件系统转为只读，暂停部署和写入。待存储恢复后，先核对模型、数据和程序文件的完整性，再继续运行案例。
- **逐步确认案例功能。** 依赖导入和健康接口可用于初步检查。接着用代表性输入运行一次 NPU 推理，再连接案例所需的外设验证实际功能。

## 结语 {#src-appendix-appendix1-h24}

至此，你的昇腾310B开发板（OrangePi AIpro）已经完成了基本的环境搭建。接下来，你可以进入[案例 1：智能考勤机](../experiment/case1.md)的学习，开始你的第一个AI应用开发之旅。
