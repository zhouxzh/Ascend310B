# 实践案例

第一次上板可从[案例 2 的视频文件实验](./case2.md)开始。按[运行说明](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case2/README.md)准备模型和视频，观察检测框和跟踪 ID，并核对实际使用的模型与推理后端。

从下方列表进入案例教程。需要运行代码或查看部署记录时，可从[样例索引](https://github.com/zhouxzh/Ascend310B/blob/main/samples/README.md)进入对应案例的运行说明和工程文档。涉及摄像头、雷达或麦克风时，先核对教程列出的外设要求。

## 下载课堂测试数据

[教材数据集](https://huggingface.co/datasets/zhouxzh/Ascend310B-Datasets/tree/main)按案例保存测试包或抽样索引。下载前请阅读对应目录的 README，了解数据来源和使用条件。人脸演示使用虚构人物，掌纹几何图只用于检查输入。请勿将个人照片或登记模板上传到公共仓库。

在开发板上激活 `ascend` 环境，进入对应的案例目录。以案例 4 为例，第一条 Python 命令下载练习包，第二条在断网时也能校验文件。

```bash
cd ~/Ascend310B/samples/case4 || exit 1
python scripts/download_datasets.py
python scripts/download_datasets.py --check
```

测试文件保存在当前案例的 `data/` 中。请保留压缩包和索引，供离线校验使用。需要用电脑浏览器上传测试文件时，先将文件复制到电脑。九个案例均提供 `scripts/download_datasets.py`，使用 `--list` 可查看该案例提供的子集。

扩展实验可在相应案例目录按需选择 `--subset`，再次执行时在末尾加 `--check` 即可复核。案例 2 的 500 张 COCO 图片单独保存在 `case2/data/coco500/`，与默认的 32 张样本分开。

```bash
cd ~/Ascend310B/samples/case2
python scripts/download_datasets.py --subset coco500
cd ~/Ascend310B/samples/case4
python scripts/download_datasets.py --subset palm-test
cd ~/Ascend310B/samples/case8
python scripts/download_datasets.py --subset rps100
```

脚本统一使用教材数据集仓库的 `main` 分支，默认通过 HF Mirror 获取练习包或抽样索引。镜像未同步时，可执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。案例 2 的 COCO500、案例 4 的掌纹测试分片、案例 7 的 COCO 图库和案例 8 的 HaGRID 照片还需要访问原始数据服务器，脚本只获取索引指定的内容并校验 SHA-256。案例 6 的 `lane-demo` 属于历史道路感知练习，当前 ROS 2 导航实验使用实时传感器数据。

## 案例列表

### 案例 1：智能考勤机
[查看案例](case1.md)
利用人脸识别技术，实现一个自动化的员工或学生打卡系统。本项目将涵盖从摄像头捕捉人脸、进行身份识别到记录考勤信息的全过程。

### 案例 2：目标跟踪检测
[查看案例](case2.md)
在昇腾310B上部署一个高效的目标跟踪模型，实现对视频流中特定对象的实时追踪。这对于安防监控、机器人导航等领域具有重要意义。

### 案例 3：智能电子琴
[查看案例](case3.md)
在昇腾310B上构建 DDSP 音乐工作站，支持触控与实体 MIDI 键盘实时演奏、MIDI-DDSP 离线音频渲染，以及通过实体麦克风完成 DDSP-VST 单音音色转换。

### 案例 4：掌纹识别
[查看案例](case4.md)
本案例从整帧手掌检测、掌心判断和ROI提取出发，使用CCNet特征与模板检索完成身份候选，并分别记录运行、数值、任务质量和硬件边界。

### 案例 5：智能数据采集分析仪
[查看案例](case5.md)
以 Hantek 6022BE 的固定 DFT 与 RTL-SDR 的时频检测为两条实践路径，学习连续采集、固定窗口、NPU 推理、会话追溯和实时流水线的证据边界。

### 案例 6：智能小车
[查看案例](case6.md)
使用 ROS 2 Humble、Nav2 与 RViz2 完成室内智能小车定位、二维和三维建图、自主探索与返航，并按需使用昇腾 NPU 补充物体语义和人员轨迹。

### 案例 7：智能相册
[查看案例](case7.md)
在 Orange Pi AIpro 的 Ascend 310B4 上运行 NPU-only 智能相册：MobileCLIP 和 Chinese-CLIP 提供中英文语义搜索，ResNet50 保留经典相似图兼容模式，SQLite/FAISS 管理多模型向量，并先在 10 寸触摸屏验收，再输出微雪 E6 六色电子墨水 dry-run 帧。配套运行手册是 [samples/case7/README.md](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case7/README.md)，工程文档从 [samples/case7/docs/README.md](https://github.com/zhouxzh/Ascend310B/blob/main/samples/case7/docs/README.md) 开始。

### 案例 8：实时手势识别
[查看案例](case8.md)
基于 HaGRID YOLOv10，在昇腾310B上完成手势目标检测、ONNX 到 OM 转换、NPU 推理和 WebRTC 远程视频推流。

### 案例 9：智能聊天机器人
[查看案例](case9.md)
在开发板上运行小型语言模型，通过网页比较一次返回和流式返回。默认 MindSpore/MindNLP 路线使用 Qwen1.5-0.5B-Chat。不同板型和内存容量的运行条件，以及可选的 PyACL 静态 KV 实验，见案例正文。

---

这些案例覆盖从模型转换到板端部署的完整链路。
