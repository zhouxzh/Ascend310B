---
name: ascend310b-case-testing
description: 昇腾310B专用。用 ascend_sample_index 核对案例入口，检查发布复现记录。仅适用于 Ascend 310B1/310B4。
---

# 昇腾310B案例复现测试

这个 skill 解决的是“作者电脑上能跑，但读者无法复现”的问题。案例测试必须从**公开源码来源**和**模型来源**重建运行现场，不能把控制器上的本地模型、OM、数据集或未提交源码复制到开发板后宣称通过。

只适用于 Ascend 310B1 / 310B4。探测到其他 SoC 时停止，不要套用 310B 的结论。

## 源码和模型来源

| 资产 | 发布测试允许的来源 | 发布测试禁止的做法 |
| --- | --- | --- |
| 案例程序 | 公开 GitHub 仓库的固定 commit/tag；板端 `git clone`、`git fetch` 或 `git archive` | 从作者电脑 `scp`/`rsync` 整个源码目录后当作可复现来源 |
| 模型权重 | 教材 Hugging Face 仓库 `main`，默认通过 `hf-mirror.com` 下载，并记录实际 revision | 从作者电脑 `scp`/`rsync` 模型、ONNX、OM、tokenizer 到板端 |
| 配置和密钥 | profile/environment，不含明文提交 | 把 token、cookie、SSH 密码写入仓库或命令日志 |
| 生成物 | 板端生成 OM、报告和日志，记录大小与 SHA-256 | 把本地生成的 OM/报告当作公开模型发布内容 |

源码和模型可以分开发布，但都必须有稳定的来源标识：

```text
source_repo   = https://github.com/<owner>/<repo>.git
source_commit = <40 位 SHA，不是仅分支名>
model_repo    = <owner>/<model>
model_revision= <下载时 main 实际解析到的 commit SHA>
```

## 板端准备

先运行 `ascend_probe`，记录 SoC、档位、CANN、驱动、Python、统一 `ascend` 环境、`acl`、`atc` 和存储空间。然后确认：

- 板端能访问 GitHub；不能访问时，明确把测试标为 `blocked`，不能改用本地副本冒充公开下载。
- 板端能访问 `https://hf-mirror.com`；不能访问时，记录网络失败，不要悄悄切到作者私有缓存。
- target 的 `workdir` 固定为 `/home/HwHiAiUser/Ascend310B`。`cwd` 仅限仓库及其子目录或 `/tmp/ascend310b-debug/` 外设诊断目录。进入 `samples/caseN/` 后使用 `python scripts/download_models.py` 和按需使用 `python scripts/download_datasets.py`。模型、数据分别落在当前案例的 `models/`、`data/`，不得回退到 home。详见 `ascend310b-case-testing`。

## 案例目录和下载入口

ChatGPT 与 DSH 使用相同的案例目录。开发板保留 GitHub 仓库结构，首次用 `git clone <教材公开仓库地址> ~/Ascend310B` 获取源码。已有仓库先检查远端、工作树和运行中的服务，日常更新用 `git pull --ff-only`。发布复现核对公开的完整提交。无需另外建发布目录、复制源码或设置 `RELEASE_ROOT`。

操作从进入案例开始。先激活 `ascend`，设置 `PYTHONNOUSERSITE=1` 并加载 CANN。以下以 Case1 为例，先核对当前提交中的脚本及其 `--help`。缺少入口或参数时标明差异，开发任务中补齐入口，教程和验收只使用已实现的命令。按需下载数据集。

```bash
cd ~/Ascend310B/samples/case1
python scripts/download_models.py
python scripts/download_models.py --check
python scripts/download_datasets.py
```

- Case1 至 Case9 各自在 `scripts/` 提供入口。脚本按自身位置确定案例根目录，不要求读者传 `--case`、`--output` 或调用上级脚本。公共下载、校验和设备识别逻辑可复用 `samples/common/`。程序从同一目录读取资源。
- 模型下载器无参数时识别板端算力，仅下载运行必需文件。识别失败时明确指定 `--tier 8T` 或 `--tier 20T`，禁止猜测。开发电脑用 `--all` 获取本案例全部可用模型。统一参数包括 `--onnx`、`--list`、`--missing-only` 和离线 `--check`。
- ONNX 放入 `models/onnx/`，OM 放入 `models/om/8T/` 和 `models/om/20T/`。原始权重、分词器和配置按需放入 `models/checkpoints/`、`models/tokenizer/`、`models/configs/`。多组件模型在格式或算力目录下按系列分组。导出与转换沿用相同路径。
- 测试数据放入当前案例的 `data/`，原始报告放入 `docs/evidence/`，运行结果放入 `outputs/`。禁止把模型写到主目录、脚本目录、报告目录或其他案例。Git 跟踪清单，忽略模型二进制、数据和运行产物。
- 板端默认通过 `hf-mirror.com` 从清单指定的 `Ascend310B-Models` 和 `Ascend310B-Datasets` 的 `main` 下载。按清单核对字节数和 SHA-256，跳过已验证文件，失败时保留原文件。重跑已有发布证据时，可以使用已记录的固定 revision。

发布验收先用 `git rev-parse HEAD` 和 `git status --short` 核对完整 commit 与工作树，记录远端和实际下载的 HF revision。禁止在有未保存修改或服务正在使用时切换提交。先激活 conda 环境 `ascend`、设置 `PYTHONNOUSERSITE=1` 并加载 CANN。

如果案例使用单个文件，也可以用插件的板端下载工具。先用 `ascend_model_download` 的 `dryRun: true`，再以 `source: "hf"`、`repoId`、`filename`、`revision: "main"` 和预期 `sha256` 执行。核对来源记录的字节数和 SHA-256。工具输出中的 `integrity` 必须为 `verified`，否则不能进入 ATC/ACL。

下载后必须：

- 检查文件字节数、SHA-256、tokenizer/config 和许可证；
- 保存 Hugging Face 仓库、revision、文件名、大小和哈希到本次报告；
- 确认模型不属于 Git 跟踪文件，且没有从本地模型目录复制；
- 如果模型需要登录，token 只从板端环境或 profile 读取，不写入命令输出。

禁止的发布证据：

```text
scp ./models/model.safetensors HwHiAiUser@board:...
rsync -a ./models/ HwHiAiUser@board:...
# 从作者本地缓存复制模型后直接运行
```

## 测试和证据顺序

按以下顺序执行，前一层失败不要用后一层结果覆盖：

1. **source gate**：板端 checkout 的 commit 与记录一致，工作树干净。
2. **model gate**：HF revision、大小、SHA-256、许可证和文件集合一致。
3. **environment gate**：统一 `ascend` 环境、`PYTHONNOUSERSITE=1`、CANN source、`import acl`、ATC 路径。
4. **load/smoke gate**：加载真实模型或 OM，记录路径、哈希、返回码和输入合同。
5. **task gate**：运行案例测试/服务/摄像头/API，记录输入、输出和原始报告。
6. **release gate**：从固定 commit 和固定 HF revision 重跑，确认没有本地模型或未提交源码依赖。

推荐报告字段：

```text
case:
source_repo:
source_commit:
model_repo:
model_revision:
model_files: [{name, bytes, sha256, license}]
board: {soc, tier, hostname, mac}
software: {cann, driver, python, conda_env}
commands: [probe, download, test, atc, inference]
result: observed-pass | observed-fail | untested | blocked
raw_report:
```

可复制模板见 [references/case-release-manifest.json](references/case-release-manifest.json)；发布前把模板中的 commit、revision、文件大小、哈希和许可证替换为本次实测值。

## 离线例外

只有在用户明确要求离线包、且网络不可用时，才允许使用离线资产；必须满足：

- 包内带来源仓库、HF 仓库、revision、文件清单、字节数、SHA-256 和许可证；
- 板端重新校验所有哈希后才可使用；
- 报告标记 `offline-bundle`，不能声称“从公开 HF 下载成功”；
- 不能把离线包当成发布后的默认安装路径，也不能把本地模型清单写成公开可复现证据。

## 停止条件

出现以下任一情况，停止测试并把结果标为 `blocked` 或 `untested`：

- 只有分支名、没有完整 commit；
- 模型 revision 是 `main` 或未记录；
- 命令依赖作者电脑上的模型路径、私有缓存或未提交补丁；
- 板端下载失败后用本地复制绕过，却没有改变证据标签；
- 模型文件进入 Git、源码工作树不干净，或测试命令引用了 当前案例 `models/` 之外的本地绝对路径；
- 没有重新校验模型哈希就进入 ATC/ACL；
- 只验证 HTTP 200，没有真实模型加载或任务证据。

## 汇报模板

```text
已从 <GitHub URL> 的 commit <SHA> 在板端重建源码。
已从 <HF repo> revision <SHA> 通过 <hf-mirror/ascend_model_download> 下载模型。
模型文件 <name> = <bytes> bytes，SHA-256 <hash>。
本地控制器没有向板端复制模型或未提交源码。
环境：<SoC/档位>，CANN <version>，驱动 <version>，conda ascend。
测试：<命令/输入/输出/退出码>。
结论：observed-pass / observed-fail / untested / blocked。
原始报告：<path>。
```
