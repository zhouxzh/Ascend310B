# 附录 1：开发板环境

## 昇腾310B开发板介绍 {#src-appendix-appendix1-h1}

OrangePi AIpro(8T)开发板由香橙派联合华为推出。它采用昇腾AI技术路线，搭载昇腾310B处理器（4核64位处理器 + AI处理器），集成图形处理器，支持8TOPS INT8的AI算力。板载8GB/16GB LPDDR4X内存，并支持外接32GB至256GB的eMMC模块，同时支持双4K高清输出。

OrangePi AIpro(8T)拥有丰富的接口资源，包括两个HDMI输出、GPIO接口、Type-C电源接口、支持SATA/NVMe SSD 2280的M.2插槽、TF插槽、千兆网口、两个USB3.0、一个USB Type-C 3.0、一个Micro USB（用于串口打印调试）、两个MIPI摄像头接口以及一个MIPI屏幕接口等。此外，还预留了电池接口。

该开发板广泛适用于AI边缘计算、深度视觉学习、视频流AI分析、自然语言处理、智能小车、机械臂、无人机、云计算、AR/VR、智能安防及智能家居等领域，覆盖AIoT的各个行业。在软件方面，OrangePi AIpro(8T)支持Ubuntu和openEuler操作系统，能够满足大多数AI算法原型验证及推理应用开发的需求。在这个教程中，我们只介绍基于Ubuntu操作系统的昇腾310B开发流程。

![产品图](img1/aipro.png){#fig:aipro width=70% .center}

*图1　香橙派AI Pro开发板外观*

### 开发板详细视图 {#src-appendix-appendix1-h2}

<!-- ![正面视图](img1/4.png){#fig:4 width=70%}

![背面试图](img1/5.png){#fig:5 width=70%} -->

![正面标注视图](img1/1.png){#fig:1 width=100% .center}

*图2　开发板正面接口与部件*

![背面标注视图](img1/2.png){#fig:2 width=100% .center}

*图3　开发板背面接口与部件*

![GPIO接口定义](img1/3.png){#fig:3 width=70% .center}

*图4　开发板GPIO引脚定义*

---

## 配件准备 {#src-appendix-appendix1-h4}

为了顺利进行开发，请准备以下配件：

1. **TF卡**
   建议使用容量64GB及以上、速率为Class10级以上的闪迪（SanDisk）品牌TF卡。虽然最小支持32GB，但为了避免开发过程中出现磁盘空间不足的问题，推荐使用更大容量。

   ![tf卡](img1/tf.jpg){#fig:tf width=30% .center .text-flow}

   *图5　用于启动开发板的TF卡*

2. **TF卡读卡器**
   用于在电脑上读写TF卡以刷写系统镜像。建议选择USB 3.0速率的读卡器，以减少系统刷写的等待时间。

   ![读卡器](img1/reader.jpg){#fig:reader width=30% .center .text-flow}

   *图6　写入系统镜像用的TF卡读卡器*

3. **HDMI线**
   开发板配备标准HDMI接口。请根据您的显示器接口类型，准备标准的HDMI线或HDMI转Mini-HDMI/Micro-HDMI线。

   ![HDMI](img1/hdmi.jpg){#fig:hdmi width=30% .center .text-flow}

   *图7　连接显示器的HDMI线*

   ![Mini HDMI](img1/minihdmi.jpg){#fig:minihdmi width=30% .center .text-flow}

   *图8　Mini HDMI转接线*

4. **电源适配器**
   开发板采用PD协议供电（20V挡位），功率需求为65W。请务必使用支持PD协议20V输出的65W Type-C电源适配器。

   ![PD电源](img1/power.png){#fig:power width=30% .center .text-flow}

   *图9　开发板USB-C PD电源*

5. **USB鼠标和键盘**
   用于在本地桌面环境下对开发板进行操作和调试。

6. **金属外壳**
   用于保护开发板硬件，防止意外短路或物理损伤。

   ![外壳](img1/cover.png){#fig:cover width=70% .center .text-flow}

   *图10　开发板保护外壳*

7. **散热风扇及散热鳍片**
   由于昇腾310B处理器在高负载下发热量较大，强烈建议安装主动散热设备。开发板提供2pin风扇接口（12V），支持PWM调速。

   ![风扇](img1/fan.png){#fig:fan width=40% .center .text-flow}

   *图11　开发板散热风扇与散热片*

8. **Type-C转USB 3.0转接线（可选）**
   开发板的一个Type-C接口支持USB 3.0协议（不兼容USB 2.0），可通过转接线连接USB 3.0外设。

   ![转接线](img1/otg.png){#fig:otg width=30% .center .text-flow}

   *图12　USB OTG转接线*

9. **M.2 NVMe SSD（可选）**
   开发板背部的M.2接口支持PCIe协议（2280规格），可安装NVMe SSD作为系统盘或扩展存储。

   ![nvme ssd](img1/nvme.png){#fig:nvme width=40% .center .text-flow}

   *图13　NVMe固态硬盘*

10. **M.2 SATA SSD（可选）**
    该M.2接口同时也支持SATA协议，因此也可以使用M.2 SATA（NGFF）接口的SSD。

    ![ngff ssd](img1/ngff.png){#fig:ngff width=40% .center .text-flow}

    *图14　NGFF固态硬盘*

11. **eMMC模块（可选）**
    eMMC是一种高性能、低功耗的嵌入式存储方案。相比TF卡，eMMC读写速度更快（100-400MB/s）且更稳定。开发板预留了eMMC接口，需额外购买香橙派专用eMMC模块。

    ![emmc正面](img1/emmc1.png){#fig:emmc1 width=30% .center .text-flow}

    *图15　eMMC模块正面*

    ![emmc背面](img1/emmc2.png){#fig:emmc2 width=30% .center .text-flow}

    *图16　eMMC模块背面*

12. **USB摄像头（可选）**
    用于图像识别、视频通话等应用开发。

    ![摄像头](img1/camera.png){#fig:camera width=40% .center .text-flow}

    *图17　用于图像采集的USB摄像头*

13. **网线（可选）**
    虽然开发板板载Wi-Fi模块，但在需要更稳定网络连接的场景下，建议使用千兆网口连接有线网络。

14. **树莓派IMX219摄像头（MIPI-CSI）（可选）**
    开发板提供两个MIPI-CSI接口，兼容树莓派IMX219摄像头，可直接连接而无需占用USB接口。

    ![MIPI-CSI摄像头](img1/csi.png){#fig:csi width=30% .center .text-flow}

    *图18　MIPI-CSI摄像头*

15. **MIPI LCD显示屏（可选）**
    开发板配备MIPI-DSI显示接口，可直接驱动兼容的MIPI显示屏（如树莓派5寸屏），无需外接HDMI显示器。

    ![MIPI显示器](img1/dsi.png){#fig:dsi width=40% .center .text-flow}

    *图19　MIPI显示器*

16. **Micro USB数据线（可选）**
    开发板板载CH343P芯片，将UART调试串口转换为Micro USB接口。使用Micro USB数据线连接电脑，即可进行串口调试。

    ![Micro USB数据线](img1/microusb.png){#fig:microusb width=30% .center .text-flow}

    *图20　用于串口调试的Micro USB数据线*

## 操作系统安装 {#src-appendix-appendix1-h5}

作为华为昇腾生态的重要成员，OrangePi AIpro(8T)支持Ubuntu和openEuler两种操作系统。由于开发板板载无预装系统，我们需要通过电脑将系统镜像刷写到TF卡中。建议使用Windows 11或Ubuntu 22.04及以上版本的PC进行操作。

首先，访问香橙派官网的[技术支持页面](http://www.orangepi.cn/html/hardWare/computerAndMicrocontrollers/service-and-support/Orange-Pi-AIpro.html)。

![技术支持页面](img1/技术支持.png){#fig:技术支持 width=70% .center}

*图21　香橙派AI Pro技术支持入口*

在页面下方找到“官方镜像”区域。官方提供了预装昇腾NPU应用环境及软件的Ubuntu和openEuler镜像，极大地方便了开发者快速上手。

![官方镜像](img1/官方镜像.png){#fig:官方镜像 width=70% .center}

*图22　香橙派AI Pro官方系统镜像列表*

### 镜像下载 {#src-appendix-appendix1-h6}

#### Ubuntu {#src-appendix-appendix1-h7}

1. **点击下载**：点击Ubuntu镜像对应的下载按钮。

   ![下载](img1/download_ubuntu.png){#fig:download_ubuntu width=30% .center}

   *图23　Ubuntu镜像下载入口*

2. **获取提取码**：复制弹出的百度网盘提取码，并点击跳转链接。

   ![跳转](img1/copyandjump.png){#fig:copyandjump width=50% .center}

   *图24　Ubuntu镜像网盘提取码与跳转入口*

3. **选择镜像文件**：在网盘中找到名为`Ubuntu`的文件夹并进入。

   ![文件夹](img1/folder.png){#fig:folder width=100% .center}

   *图25　网盘中的Ubuntu镜像目录*

4. **文件说明**：
   - `.xz`后缀文件为镜像压缩包。
   - `.sha`后缀文件为MD5校验码，用于验证下载文件的完整性。

5. **选择版本**：
   - **Desktop**：包含GUI图形化界面，适合初学者和需要桌面环境的用户。
   - **Minimal**：仅包含命令行界面，适合高级用户或服务器用途。

   **建议初学者下载带有`Desktop`字样的镜像。**

   ![选择镜像](img1/chooseubuntu.png){#fig:chooseubuntu width=100% .center}

   *图26　选择Ubuntu系统镜像版本*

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

为了确保下载的镜像文件未损坏，建议在解压前进行MD5校验。

- **Windows**：
  在镜像文件所在文件夹内按住 **Shift** 键并点击鼠标右键，选择“在终端中打开”或“在此处打开Powershell窗口”。输入以下命令（文件名请根据实际情况修改）：

   ```powershell
   certutil -hashfile opiaipro_ubuntu22.04_desktop_aarch64_20241128.img.xz md5
   ```

   将输出的MD5值与同目录下`.sha`文件中的内容进行比对。

   ![终端](img1/shell.png){#fig:shell width=30% .center}

   *图27　在Windows中打开镜像目录的终端*

   ![md5校验](img1/md5.png){#fig:md5 width=100% .center}

   *图28　在Windows中校验镜像的MD5*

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
2. 打开 **SD Card Formatter** 软件。

   ![TF卡格式化](img1/SDFmt.png){#fig:SDFmt width=44% .center .text-flow}

   *图29　启动SD Card Formatter*

3. 确认选中了正确的盘符，点击右下角的 **Format** 按钮。

   ![格式化](img1/fmt.png){#fig:fmt width=44% .center .text-flow}

   *图30　选择TF卡并执行格式化*

   *警告：格式化将清除TF卡上所有数据，请确认无误后点击“是”。*

   ![TF 卡格式化确认对话框](img1/warning.png){#fig:warning width=44% .center .text-flow}

   *图31　TF卡格式化前的确认提示*

4. 等待格式化完成，点击确定。

   ![格式化完成](img1/fmtfin.png){#fig:fmtfin width=50% .center}

   *图32　TF卡格式化完成提示*

#### 烧录镜像（以Ubuntu为例） {#src-appendix-appendix1-h12}

1. 打开 **balenaEtcher**，选择“Flash from file”（从文件烧录）。

   ![balenaEther](img1/ether1.png){#fig:ether1 width=70% .center}

   *图33　balenaEtcher烧录工具*

2. 选择解压后的镜像文件（`.img`格式），然后点击“Select target”选择您的TF卡。

   ![选择磁盘](img1/chooseether.png){#fig:chooseether width=70% .center}

   *图34　选择镜像及目标TF卡*

3. 点击“Flash!”开始烧录。

   ![烧录过程](img1/dd.png){#fig:dd width=50% .center}

   *图35　系统镜像写入TF卡的进度*

4. 烧录完成后软件会自动进行校验，请耐心等待。

   ![校验过程](img1/val.png){#fig:val width=50% .center}

   *图36　balenaEtcher校验写入结果*

5. 校验通过后，关闭软件并安全弹出TF卡。

   ![完毕](img1/finish.png){#fig:finish width=50% .center}

   *图37　系统镜像烧录完成提示*

#### 其他存储介质说明 {#src-appendix-appendix1-h13}
- **eMMC**：板载无eMMC，需购买专用模块。刷写方法请参考香橙派用户手册。
- **SSD**：支持M.2 SSD启动，但兼容性有限（仅支持特定品牌型号），且需自行准备。初学者不推荐直接使用SSD作为系统盘。

#### 设置启动模式 {#src-appendix-appendix1-h14}

香橙派 AIpro 8T 支持从 TF 卡、eMMC 或 M.2 SSD 启动。背面的 `BOOT1` 和 `BOOT2` 共同选择启动介质。按开关旁的 `L`、`R` 丝印定位，避免翻板后把左右看反。

![boot开关](img1/bootswitch.png){#fig:bootswitch width=50% .center}

*图38　开发板启动拨码开关的位置*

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

   ![HDMI0](img1/HDMI0.png){#fig:HDMI0 width=70% .center}

   *图39　连接显示器的HDMI0接口*

   ![TYPE-C Power](img1/typecp.png){#fig:typecp width=70% .center}

   *图40　开发板Type-C供电接口*

2. **系统启动**：
   - 上电后，风扇会全速旋转，随后声音变小，屏幕显示启动画面。
   - 稍候进入登录界面。

   ![登录](img1/beforelogin.png){#fig:beforelogin width=70% .center}

   *图41　Ubuntu图形界面的登录页*

3. **登录系统**：
   这些账号密码是Orange Pi公开发布的出厂默认值，不是课程私密凭据。首次登录后应立即修改。
   - 默认普通用户：`HwHiAiUser`，密码：`Mind@123`
   - 默认Root用户：`root`，密码：`Mind@123`

   输入密码登录进入桌面环境。

   ![桌面](img1/logingui.png){#fig:desktop width=70% .center}

   *图42　开发板登录后的Ubuntu桌面*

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

*图43　开发板Micro USB调试串口*

1. **使用Micro USB数据线连接开发板和电脑，此时请不要给开发板上电。**
2. **打开电脑的设备管理器，选择端口，寻找开发板对应的串口端口号**

   ![在设备管理器的端口列表中读取串口号](img1/ttl.png){#fig:ttl width=65% .center .text-flow}

   *图44　Windows设备管理器中的串口号*

3. **打开串口调试软件（PUTTY）**

   ![PUTTY](img1/putty.png){#fig:putty width=70% .center}

   *图45　PuTTY串口连接参数*

   将Connection Type选择为```Serial```，然后在Serial Line处将端口号修改为设备管理器中查到的端口号，如作者此处端口号为```COM3```，此外，还需要将Speed从9600修改为115200，最后点击Open打开串口。
4. **给开发板上电，等待出现```Ubuntu 22.04.3 LTS orangepiaipro ttyAM0```字样，输入登录的用户名HwHiAiUser并回车，然后输入密码Mind@123并回车，注意在输入密码的时候屏幕并不会显示任何东西，登陆后的界面如图所示。**

   ![串口](img1/serial.png){#fig:serial width=70% .center}

   *图46　开发板串口登录提示*

   ![登录成功](img1/login.png){#fig:login width=70% .center}

   *图47　开发板串口登录成功界面*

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

   *图48　NetworkManager终端界面主菜单*

2. **选择无线网络**
   在界面中选择`Activate a connection`，进入连接列表后选择需要连接的WiFi名称。

   ![nmtui2](img1/nmtui2.png)

   *图49　在NetworkManager连接列表中选择无线网络（网络名称已匿名化）*

3. **输入密码并连接**
   按提示输入WiFi密码，确认后等待连接状态变为已连接。完成后选择`Back`返回，再选择`Quit`退出。

   ![nmtui3](img1/nmtui3.png)

   *图50　NetworkManager无线网络连接界面（网络名称已匿名化）*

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

案例 1 至案例 9 共用用户拥有的 `ascend` Conda 环境，Python 固定为 3.9.25，ABI 为 `cpython-39-aarch64-linux-gnu`。CANN、NPU 驱动与固件由开发板系统安装提供。首次配置前确认 CANN 和驱动兼容，三块实测板均使用 CANN 8.0.0、driver 25.2.0；310B4（8T）的物理内存可以是 8 GB 或 16 GB，310B1（20T）的本次验证板为 24 GB。内存容量影响模型执行边界，依赖导入成功不能证明大型模型能够加载。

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

清单 `dependencies/requirements-ascend.txt` 固定了 45 个直接依赖版本，明确指定了 MindSpore、`aclruntime` 和 `ais-bench` 的官方 wheel 及 SHA-256。其中 `aclruntime` 保留供案例 3 的 AIS Bench 对照工具使用，案例 5 的正式推理使用 CANN 自带的 PyACL。约束文件 `dependencies/ascend-py39-cann80-20261220.constraints.txt` 固定了 16 GB 板新建环境实际解析出的 94 个传递依赖版本。已有环境的版本差异应结合案例运行验证处理，已有任务运行时避免批量升级。旧兼容组的历史锁文件保存在 `dependencies/`，新环境以统一清单为入口。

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

## 五块开发板的分档实测对照

2026-12-20 汇总实验室五块板卡。此前 测试板 A、测试板 D、测试板 C 的统一环境实测来自 GitHub 提交 `80d52ec0b72ef92f22ec47283732fe1ba2ed7967` 及后续案例 5 的 PyACL 公开版本复测。新增 测试板 B和 测试板 C使用公开提交 `93f6ac160ad69cbdf0be38a9d188fec2e71c4b80` 完成 8T、20T 各自的九案例复测。表格使用匿名板卡编号区分同容量的实际设备。

| 项目 | 8 GB（测试板 A） | 8 GB（测试板 B） | 8 GB（测试板 E） | 16 GB（测试板 D） | 24 GB（测试板 C） |
| --- | --- | --- | --- | --- | --- |
| 芯片 | Ascend310B4 | Ascend310B4 | Ascend310B4 | Ascend310B4 | Ascend310B1 |
| NPU 算力 | 8T | 8T | 8T | 8T | 20T |
| Linux `MemTotal` | 7,727,148 kB | 7,727,148 kB | 7,727,144 kB | 15,984,680 kB | 24,241,372 kB |
| NPU 记账总量 | 7,546 MB | 7,546 MB | 7,546 MB | 15,610 MB | 23,673 MB |
| 环境核对 | 45 项直接依赖通过 | 45 项直接依赖通过 | 已同步源码；旧环境保留，候选环境未验收 | 45 项直接依赖通过 | 45 项直接依赖通过 |

已完成验收的四块板均采用 CANN 8.0.0、NPU 驱动 25.2.0、Python 3.9.25，使用 `ascend` 环境并关闭用户站点包，11 项必需系统依赖均已经核对。在 测试板 E上，旧版案例文件已经留存，用户随后要求暂停该板的环境切换和案例运行，其测试状态保持未测试。

### 九个案例的运行实测

下表给出各板最近一次已完成验收的 Python 测试通过数量及代表性 NPU 推理内容。测试板 B（8T）与 测试板 C（20T）在同一公开提交上重新执行全部九个案例，案例 1 至案例 8 的运行入口和实际 NPU 推理均通过。案例 9 分别按照内存容量采用已验证的推理路径。测试板 A、测试板 D 的数据来自已归档的历史测试与后续 Case5 正式复测。

同步公开提交 `6a48209655018a76b89de24d0cfb4577a1878465` 后，测试板 A 的统一环境再次通过 45 项 Python 依赖和 11 项系统依赖审计，案例 1 至案例 8 的软件测试、实际入口、模型和数据校验及代表性 NPU 推理均通过。案例 9 复查时发生文件系统 I/O 错误，完整聊天服务未测试；下表 测试板 A 的案例 9 及合计仍为历史已完成验收记录。随后以同规格的 测试板 B进行独立复测，案例 9 的目录契约、21 个模型文件、数据校验、CLI 和 206 项软件测试均通过。

| 案例 | 8 GB（测试板 A） | 8 GB（测试板 B） | 8 GB（测试板 E） | 16 GB（测试板 D） | 24 GB（测试板 C） | 实际 NPU 验证 |
| --- | --- | --- | --- | --- | --- | --- |
| 案例 1 智能考勤机 | 14 通过 | 14 通过 | 未测试 | 14 通过 | 14 通过 | 人脸检测与特征提取 |
| 案例 2 目标跟踪检测 | 8 通过 | 8 通过 | 未测试 | 8 通过 | 8 通过 | SSD 检测、跟踪 |
| 案例 3 智能电子琴 | 262 通过 | 262 通过 | 未测试 | 262 通过 | 262 通过 | DDSP 模型推理 |
| 案例 4 掌纹识别 | 272 通过 | 272 通过 | 未测试 | 272 通过 | 272 通过 | CompNet 特征模型 |
| 案例 5 智能数据采集分析仪 | 257 通过、1 跳过 | 257 通过、1 跳过 | 未测试 | 257 通过、1 跳过 | 257 通过、1 跳过 | PyACL DFT 数值计算 |
| 案例 6 智能小车 | 93 通过 | 93 通过 | 未测试 | 93 通过 | 93 通过 | ResNet18 场景分类 |
| 案例 7 智能相册 | 254 通过 | 254 通过 | 未测试 | 254 通过 | 254 通过 | ResNet50 图像特征 |
| 案例 8 实时手势识别 | 18 通过 | 18 通过 | 未测试 | 18 通过 | 18 通过 | YOLOv10n 手势检测 |
| 案例 9 智能聊天机器人 | 历史 206 通过；本轮存储故障中断 | 206 通过（本轮） | 未测试 | 206 通过 | 206 通过 | 8 GB 静态 KV；16 GB、24 GB MindSpore 默认模型短生成 |
| 合计 | 1,384 通过、1 跳过 | 1,384 通过、1 跳过 | 暂停验收 | 1,384 通过、1 跳过 | 1,384 通过、1 跳过 | 8T 与 20T 均完成九案例实际 NPU 验证 |

案例 5 的跳过项是尚未接入真实仪器的集成测试。本轮采用有限的合成输入和模型冒烟验证，真实摄像头、音频监听、运动控制、真人生物识别与完整精度等按各案例另行验收。

案例 5 改用 CANN 自带的 PyACL 后，新增两项缓冲区、输出及资源清理测试。表中使用新版的 257 项通过、1 项跳过记录，测试板 A 与 测试板 D 的合计属于跨轮次汇总。测试板 B 与 测试板 C 的 1,384 项通过来自同一公开提交的完整复测。[案例 5 PyACL 复测记录](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case5/docs/11-pyacl-migration-validation.md)记录了数值一致性和性能对照。

### 实测失败与修复记录

| 板卡与案例 | 实测失败或异常原因 | 修复与复测情况 |
| --- | --- | --- |
| 8 GB，案例 4 | 缺少 5 个 CompNet checkpoint 和 5 个 ONNX 离线资产 | 补齐并通过 SHA-256 校验，272 项测试通过 |
| 8 GB，案例 5 | 缺少 `aclruntime`，正式 NPU 入口无法导入 | 安装 0.0.2，DFT 数值验证及分析线程通过 |
| 8 GB、24 GB，案例 5 | 缺少 `libsigrok-dev`；8 GB 首次安装遇到 apt 索引失效 | 刷新索引并补齐系统包，采集桥编译成功 |
| 24 GB，案例 6 | 独立模型转换作业期间板端重启，作业中断 | 保留中断记录，代表性 NPU 推理复测通过 |
| 8 GB，案例 8 | HaGRID 联网下载中断，数据清单不完整 | 离线缓存补齐 340 张图像及标注，哈希校验通过 |
| 24 GB，案例 8 | aioice 事件循环关闭后出现异步异常 | 18 项测试通过，保留警告与异常记录 |
| 16 GB、24 GB，案例 9 | 已有 `.env` 与测试默认回环绑定地址冲突 | 隔离测试配置，206 项全部通过 |
| 8 GB，案例 9 | MindSpore 启动前 HBM 记账空闲不足 | B4 专用 PyACL 静态 KV 实际生成通过 |
| 16 GB，案例 9 | 两次 MindSpore 启动预检内存不足 | 已完成案例文件缓存释放后复测通过 |
| 24 GB，案例 9 | 首次完整服务启动超过 90 秒测试时限 | 延长等待后启动成功，随后实际生成通过 |
| 8 GB（测试板 B），环境配置 | 旧 apt 索引过期导致 404；旧环境存在版本差异与缺项 | 刷新索引、补齐系统包，在独立候选环境安装统一依赖，切换后 45 项直接依赖和 11 项系统依赖检查通过 |
| 8 GB（测试板 B），案例 1、3 | 新检出缺少生成的 Web 前端 `dist`，根页面返回 HTTP 503 | 控制端按同一公开提交构建前端、同步并校验静态文件，最终健康接口和网页均返回 HTTP 200 |
| 8 GB（测试板 B），案例 9 | 默认 MindSpore 启动前记账空闲 2,585 MB，低于 6,144 MB 门槛 | B4 专用 PyACL 静态 KV 完整服务实际生成「北京」，最高采样内存 6,969 MB |
| 8 GB（测试板 A），正式版本复查 | 案例 9 校验期间发生 I/O 错误，文件系统变为只读，软件测试、CLI 和 NPU 查询退出 -7（SIGBUS），随后 SSH 连接重置 | 案例 1 至案例 8 已通过；目录检查结果暂无法回读，案例 9 完整服务未测试，等待存储恢复；故障根因待查 |
| 8 GB（测试板 B），正式版本案例 9 复测 | 默认 MindSpore 启动前记账空闲 2,419 MB，低于 6,144 MB 门槛，退出 1 | PyACL 静态 KV 完整服务 67.64 秒就绪，HTTP 200、实际生成「北京」，记账内存峰值 6,966 / 7,546 MB |
| 24 GB（测试板 C），案例 9 最新复测 | MindSpore 短生成实际通过；停止 worker 后日志出现 multiprocessing 连接拒绝与 EOF 异常 | 保留退出异常记录，实际 HTTP 200、生成 2 token，最高采样内存 18,839 MB |
| 8 GB（测试板 E），环境配置 | 先前运行过智能小车 ROS2 服务，用户要求暂停本轮后续验收 | 已同步正式源码及留存旧文件；旧 `ascend` 保留，候选环境未验收，九案例均保持未测试 |

对于案例 1 至案例 8，两块已验收的 8 GB 板均已完成代表性推理验证；对于聊天模型，两块 8 GB 板都有静态 KV 实际生成证据，16 GB 和 24 GB 板已验证 MindSpore 默认模型。较大的模型仍受生成时可用内存、上下文和输出长度限制。进一步选择模型时，参阅[案例 9 的内存容量与模型对照](../experiment/case9.md#case9-model-memory)。本轮发现的另一块 24 GB/20T 测试板 F正在执行独立评估任务，暂停期间保持未测试状态。[8T 与 20T 扩展验收记录](https://github.com/zhouxzh/Ascend310B/blob/main/docs/audits/20261220-8t-20t-board-revalidation.md)及[历史三板环境审计](https://github.com/zhouxzh/Ascend310B/blob/main/docs/audits/20261220-unified-ascend-environment.md)记录测试条件、修复历史与证据路径。

## 结语 {#src-appendix-appendix1-h24}

至此，你的昇腾310B开发板（OrangePi AIpro）已经完成了基本的环境搭建。接下来，你可以进入[案例 1：智能考勤机](../experiment/case1.md)的学习，开始你的第一个AI应用开发之旅。
