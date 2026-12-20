# Case7 验证与故障排查

_区分本地检查、板端验证、设备协议和真实电子纸验收证据。_

---

本文区分本地检查、板端验证和真实硬件验收，避免把一种成功误认为整个系统成功。

## 固定版本的公开下载复验

8T 与 20T 分别从 GitHub 取得提交 `9b7f87594a0bbbc9cd996572abbfe99a1052a860` 的归档，核对提交号后只解出 `samples/case7`。两份源码归档 SHA-256 均为 `ac4dbfcf3ab84756429de1e38122590468f79490f4eadbab2e112fa09b868397`。两板通过 hf-mirror.com 下载 `case7-native-v1.0.0` 对应目录，固定提交 `39aca8ac556fcf4232a4d4222b97c58680239e06`。当前[教材模型库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/2e8a601c192a800b09fce590d7edfc1281703e8e/case7)的命令及校验步骤见[部署手册](01-deployment-and-operation.md)。

- Ascend310B4 / 8T 的 `8t-ascend310b4-v1.0.0` 清单和 21 个文件校验通过。三条查询首项得分依次为 0.524766、0.284209 和 0.560118。
- Ascend310B1 / 20T 的 `20t-ascend310b1-v1.0.0` 清单和 21 个文件校验通过。三条查询首项得分依次为 0.524778、0.284268 和 0.560115。公开提交的健康接口只显示 310B，芯片型号以板端 npu-smi 和模型登记表交叉确认。

两板都在 `deployments/case7/<板型>/native-v1.0.0` 用本机端口 17861 试运行，未替换 7860 上的课堂服务。PyACL 可用，后端为 NPU，三张练习图新建九条向量。中文、英文查询均先返回红黄图，“黑白条纹”先返回黑白图。板端记录在该版本的 `docs/evidence/hf-smoke.json`，下载验证记录在 `workspaces/case7/<板型>/hf-v1.0.0/check.txt`。本轮检查公开下载、索引和搜索，未重测性能。

## 三张练习图与两套原生 OM

两次实验使用相同的代码基础和离线 ONNX。8T 保留 `8t/album-v1` 的 310B4 OM 与三图索引，20T 在新目录 `20t/album-b1` 用 ATC 将五个 ONNX 串行转换为 310B1 OM，从空图库重建索引。原有 `20t/album-v1` 仅供回退。两板均为 CANN 8.0.0、驱动 25.2.0、ascend Python 3.9.25，均报告 Alarm。实测使用 NPU。这组计时使用离线资产，公开下载复验见上节。

### 编译与数值核对

20T 转换参数为 `--soc_version=Ascend310B1`、`--precision_mode=allow_fp32_to_fp16`、`--op_select_implmode=high_precision`、`--enable_graph_parallel=0`、`--op_compiler_cache_mode=disable`。五次 ATC 退出码均为 0。MobileCLIP 文本的 ArgMaxV2 出现 W11001 性能提示。板上 ONNX Runtime 缺少 ArgMax(13) 实现，该文本参考值由 ONNX ReferenceEvaluator 计算。ONNX 参考计算和 ACL 执行分进程进行，以免混用两套 protobuf 运行库。服务始终由 PyACL 执行 OM。

| 310B1 组件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| MobileCLIP 图像 | 34179403 | `c588af9262236381b36c43508b899633815008201adce8e76ab0fa9c1bf9fda2` |
| MobileCLIP 文本 | 137089049 | `d4dc935fae11a77c81bd62aaf8b66da527bd653e1a40aaf3adbfe356981ab685` |
| Chinese-CLIP 图像 | 77965678 | `a00f1bb0a4f4059211a6e010a9d19a266db6a1588dda1b521b00d6fb36ba18fa` |
| Chinese-CLIP 文本 | 109969750 | `911358b6ea0176f6f119f29e0d763106121e4e4a39a3c5378cd57406b1bd93fa` |
| ResNet50 图像 | 47664715 | `daf0169fe17ec5b81e142bee71a3fd71e58f724b9042cb686073ec69977a4390` |

20T 的 `assets/case7/20t/album-b1/models/SHA256SUMS` 覆盖登记表、五个 ONNX、五个 OM 和两个分词文件。登记表 SHA-256 为 `f08fd8c93d1f89c71b7e256edecef2459ca81440fbb64b89addc89ce25fa7e53`。8T 登记表沿用下节所列版本。

原校验脚本直接生成均值为 0、标准差为 0.25 的正态张量。MobileCLIP 图像输出余弦在 8T 和 20T 上分别为 0.213486 和 0.213486。保留原始输入在 `docs/evidence/normal-input/`。同一 OM 改用种子 310 的 uint8 图片和相册预处理后分别为 0.999989 和 0.999989。阈值始终为 0.995。

另取红黄、黑白、蓝绿三图和种子 310 至 313 的四张合成图，每个图像模型比较 7 次，英文和中文文本模型分别比较 1 次和 2 次。两板各 24 对输出均通过，最低余弦约 0.999961。此项只检查数值一致性，不替代 COCO-CN 召回率或历史精度扫描。

### 检索和计时

| 项目 | 8T 原生 | 20T 原生 |
| --- | ---: | ---: |
| 中文查询红黄图首项得分 | 0.524766 | 0.524778 |
| 英文查询红黄图首项得分 | 0.284209 | 0.284268 |
| 黑白条纹首项得分 | 0.560118 | 0.560115 |
| ResNet50 红黄图查蓝绿图、黑白图 | 0.8595、0.7187 | 0.8595、0.7187 |
| MobileCLIP 图像 P50 / P95（ms） | 34.5724 / 34.8884 | 35.8247 / 37.5345 |
| Chinese-CLIP 图像 | 39.8541 / 40.0272 | 40.9789 / 42.1299 |
| ResNet50 图像 | 32.0197 / 32.1675 | 33.3533 / 34.2385 |
| MobileCLIP 文本 | 12.5781 / 12.6620 | 9.2235 / 9.5348 |
| Chinese-CLIP 文本 | 12.0051 / 12.0691 | 8.0181 / 8.1233 |
| FAISS 查找 | 0.1993 / 0.2152 | 0.2040 / 0.3093 |
| MobileCLIP 以图搜图 | 34.7036 / 35.3924 | 36.1719 / 38.1906 |
| 英文接口 | 18.4176 / 18.8245 | 15.8325 / 16.5381 |
| 中文接口 | 17.6779 / 18.1228 | 14.4157 / 14.9071 |
| pytest | 249 通过，3 条警告 | 249 通过，1 条警告 |

两板均有三张照片，每个模型各三条向量。浏览器重传红黄图显示新增 0、重复 1。最小宽度 700 时返回空列表。图库点选、前后切换、暂停和恢复均可操作。电子纸为 dry-run。

原始记录在上述两个版本目录的 `docs/evidence/`，包括 `model_pipeline/`、`native-cosines.json`、`native-recheck.json`、`native-similar.txt`、`native-tests.txt` 和 `native-timing.json`。计时脚本和输入相同，首图为红黄图，单线程预热 20 次，每轮 100 次，共 3 轮，板内访问 7860 端口。两份计时报告的 SHA-256 分别是 `89932740fa96a63887da3e8e03a1de9b5bcb2b6a722f6b68628015125787467f` 和 `a7b8c6b536929c2412e88ff2f06d49f9317a1fdfced3853d323bec146b666cc6`。复测命令见下节，务必进入对应版本目录。

## 早期三图实验与 20T 兼容运行

本次验证为离线模型调试，源码基础版本为 GitHub `9b7f87594a0bbbc9cd996572abbfe99a1052a860`，另有本地的版本目录、板型显示、上传计数和轮播按钮修正。两板分别从 GitHub 取得源码，8T 模型取自本地离线副本，20T 复用板上已有文件。两板都按 `models/registry.json` 校验 5 个 OM、5 个 ONNX 和 2 个分词文件。登记文件的 SHA-256 为 `e2210468a664d18e3a232662eb7f4f678744b5a4bba391b46b88c48d48cfc2a6`。本次未验证固定 Hugging Face 版本的公开下载。

| 验证项 | 8T | 20T |
| --- | --- | --- |
| 芯片与模型 | 310B4，310B4 OM | 310B1，兼容运行同一组 310B4 OM |
| 环境 | CANN 8.0.0、驱动 25.2.0、ascend Python 3.9.25 | CANN 8.0.0、驱动 25.2.0、ascend Python 3.9.25 |
| 板卡状态 | Alarm，NPU 查询通过 | Alarm，NPU 查询通过 |
| 重启后照片与向量 | 3 张，每模型 3 条 | 3 张，每模型 3 条 |
| 中文、英文、黑白条纹首项得分 | 0.524766、0.284209、0.560118 | 0.524766、0.284209、0.560118 |
| ResNet50 红黄图查蓝绿图、黑白图 | 0.8595、0.7187 | 0.8595、0.7187 |
| 板端 pytest | 247 通过、3 条警告 | 247 通过、1 条警告 |

浏览器从教材下载三个 PNG，实际提交给两个实例。确认重传红黄图为新增 0、重复 1，最小宽度 700 时三张均被过滤。两板完成图库点选、前后切换、重复抑制数从 12 改为 2 再恢复、暂停与继续。暂停 63 秒后照片未变，恢复后在显示历史中观察到约 60 秒的换图间隔。天气接口返回 `ok`。电子纸后端为 `dry-run`，未据此判断独立相框或实体触摸操作。

在各板 `/home/HwHiAiUser/Documents/Ascend310/deployments/case7/<tier>/album-v1/reports/` 查看 `system-status-20261213-105714.txt`、`classroom.json`、`classroom-timing.json`、`classroom-recheck.json`、`similar.txt` 和 `classroom-tests-final.txt`。前两份历史 500 图计时使用的是不同输入，不与本次三图计时合并。重测时在已激活 ascend 和 CANN 的发行目录执行，先暂停轮播，保持本地服务运行，结束后恢复。输入清单中的第一张为红黄图，查询内容见教材。下列命令使用新的输出路径。

```bash
bash scripts/collect_system_status.sh
export SMART_ALBUM_PHOTO_DIR="/home/HwHiAiUser/Documents/Ascend310/workspaces/case7/$(basename "$(dirname "$PWD")")/$(basename "$PWD")/library"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
PYTHONPATH="$PWD:${PYTHONPATH:-}" python scripts/benchmark_case7.py \
  --manifest docs/evidence/classroom.json --output "docs/evidence/recheck-$(date +%s).json" \
  --warmup 20 --loops 100 --repeats 3
```

## 本地检查

开发机不运行 CANN、ATC、ACL、OM 或 `npu-smi`：

```bash
python -m unittest discover -s tests -v
python -m py_compile app.py config.py server_config.py photo_index.py smart_selector.py display_policy.py
node --check web/app.js
git diff --check
```

如果本地缺少 `acl`、OpenCV 或 FAISS，应记录为本地环境限制，在板端 conda 环境执行对应检查。

## 板端验收顺序

1. `bash scripts/collect_system_status.sh` 保存硬件、CANN、驱动和内存快照。
2. 检查 `import acl`、FAISS、OpenCV、FastAPI 和 multipart。
3. 检查模型注册表和 OM hash。
4. 启动服务并访问 `/api/health`、`/api/models`、`/api/index/stats`。
5. 上传合成图片，等待任务 `completed`。
6. 确认三个模型各自生成向量，执行中文和英文搜索。
7. 检查触摸屏图库、搜索、上传、下一张、暂停和恢复。
8. 唤醒一台 ESP32，完成探测、profile 验证和注册。
9. 确认首次 PhotoFrame 请求 `200`，相同 ETag 请求 `304`。
10. 执行 E6 dry-run；真实七色电子纸刷新另行验收。

## 常见问题

| 现象 | 检查 | 处理 |
| --- | --- | --- |
| 首页显示没有照片 | `/api/index/stats`、`/api/jobs/{id}` | 先上传并等待 NPU 索引完成，再刷新当前显示 |
| 上传卡住 | 浏览器网络、临时目录和磁盘 | 查看任务状态；确认 `~/Pictures/ai-album/.upload-tmp/` 可写 |
| 上传后没有新增照片 | 任务中的 `duplicates`、`skipped` | 内容哈希重复或图片损坏，不是索引失败 |
| 下一张很慢 | 服务日志、NPU 锁和 JPEG 渲染 | 下一张只选择已建立 embedding 的照片，不应每次请求天气 |
| 模型未准入 | `/api/models` 和 registry | 在板端完成 ONNX、ATC、ACL 准入，不启用 CPU fallback |
| 触摸屏偏移或横向滚动 | kiosk URL 和浏览器缩放 | 使用 `launch_touchscreen_kiosk.sh`，检查显示器原生分辨率 |
| 文件名遮挡照片 | `display.show_filename` | 在设置中关闭水印；控制栏隐藏时水印也隐藏 |
| 查询“房子”没有结果 | 实际图库内容和模型状态 | 先确认图片已索引；中文查询走 Chinese-CLIP，英文查询走 MobileCLIP |
| 发现不到 ESP32 | 唤醒状态、串口 IP、DHCP 租约 | 先实体唤醒，再 mDNS 发现或手工探测确认的 IPv4 |
| 注册显示成功但没有拉图 | 设备状态 `awaiting_pull` | 注册只完成控制面；检查设备固件是否真的启用 URL Rotation |
| 设备睡眠后无法更新 | 深度睡眠和按键行为 | 310B 不能网络唤醒；先按实体键或上电，再等待 HTTP 恢复 |
| Waveshare 方向倒置 | profile、方向和设备安装 | 只使用 `landscape`/`portrait`，检查固定硬件安装补偿，不使用任意角度 |
| E1002 选择竖屏 | profile 合同 | E1002 只允许横屏 |
| E6 dry-run 通过但实屏不刷新 | SPI/GPIO/驱动板接线 | dry-run 不等于实屏验收，单独确认硬件映射和 BUSY 信号 |

## 2026-10-23 8T 板端记录

Orange Pi `.249`（Ascend310B4 / 8T、CANN 8.0、driver 25.2.0）使用 conda
`ascend` Python 3.9.25：

- `tests`：`246 passed`。
- `/api/health`：`status=ready`、`backend=npu`，三个 admitted 模型
  `mobileclip_s0`、`chinese_clip_rn50`、`resnet50_feature` 均无缺失。
- 上传一张 640×480 合成图，任务约 11.96 秒完成；`embedding_total=3`，
  `embedding_completed=3`。
- 中文查询“黄色和红色的几何图形”由 Chinese-CLIP 返回同一照片，
  score `0.502389`。
- 英文查询“yellow and red geometric artwork”由 MobileCLIP 返回同一照片，
  score `0.241618`。
- `/api/index/stats` 显示三个模型各有 1 个 embedding。

该结果覆盖上传、NPU 索引和文本检索，不包含 COCO-CN Recall、P50/P95、
触摸屏人工操作、ESP32 PhotoFrame 或真实电子纸刷新。

## 证据分层

| 验证层 | 结论范围 |
| --- | --- |
| Python/JavaScript 语法 | 代码可解析 |
| API 冒烟 | 服务路由和基本依赖可访问 |
| 模型准入 | 指定板卡、CANN 和输入下 ACL 数值满足门槛 |
| COCO-CN Recall | 固定查询集上的检索质量 |
| P50/P95 | 指定硬件和协议的性能 |
| 触摸屏 UI | 指定显示器和浏览器的交互结果 |
| PhotoFrame HTTP | 设备能完成协议请求和 304 |
| 真实电子纸刷新 | 指定屏幕、固件、接线和电源下的物理结果 |

任何报告缺少硬件、软件版本、输入、命令或 hash 时，只能标记为“待验证”。
