# 模型转换与 NPU 后端

> 历史道路感知实验记录。现行语义模型入口见 [README](../README.md)，历史程序见 Git 提交 `b6d6bb8`。

## 教材模型获取

在 `~/Ascend310B/samples/case6` 激活 `ascend` 并加载 CANN。脚本根据本板算力下载[教材模型仓库](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/main/case6)，默认选择当前语义感知运行所需的文件。另需 ONNX 时执行 `python scripts/download_models.py --onnx`。

```bash
python scripts/download_models.py
python scripts/download_models.py --check
```

镜像未同步时，执行 `export HF_ENDPOINT=https://huggingface.co` 后重试。`--check` 按 `models/manifest.json` 离线校验大小和 SHA-256。

教材仓库也保留历史场景分类模型 `resnet18_scene` 的 ONNX 和双档 OM，归入实验产物，可通过 `python scripts/download_models.py --all` 获取全部清单文件。只有重新训练或自行导出历史场景分类模型时才需要 PTH。
## 模型文件

```text
models/checkpoints/resnet18_scene.pth     PyTorch state_dict
models/onnx/resnet18_scene.onnx    ONNX 模型
models/om/<算力>/resnet18_scene.om      Ascend 离线模型
```

路径由 `config.py` 生成，均位于 `samples/case6/models/`。模型和生成物默认不提交到 Git。

## prepare_models.py

```bash
# 只导出 PTH/ONNX，不要求板端 ATC
python3 prepare_models.py --onnx-only

# 完整流程，在配置好 CANN/ATC 的板端执行
python3 prepare_models.py --soc-version Ascend310B4  # 8T
python3 prepare_models.py --soc-version Ascend310B1  # 20T

# 重建 ONNX 和 OM，保留已有 PTH，以 20T 为例
python3 prepare_models.py --force --soc-version Ascend310B1
```

脚本行为：

- 没有 ONNX 和 PTH 时创建 torchvision ResNet18，替换成 5 类 head 并保存；
- 导出输入 `input:1,3,224,224`，输出 `output`，opset 11；
- 加载 ONNX 后执行 `onnx.checker.check_model`；
- 非 `--onnx-only` 时调用 `atc --framework=5`；
- 未找到 ATC 或转换失败时返回非零退出码。只需要 ONNX 时显式传入 `--onnx-only`；
- `--force` 要求已有 PTH，重新导出 ONNX 并转换 OM，输出保存在 `models/experiments/scene/`，保留已有 PTH 和发布模型。转换成功后用 `ASCEND_MODEL_TIER=20T CASE6_MODEL=experiment python app.py` 启动，8T 对应修改算力。实验模式缺少 OM 或初始化失败时会报错。

### 重要限制

`save_pretrained_resnet18()` 保存的是 ImageNet backbone + **随机初始化 5 类 head**。在缺少训练权重时，CPU 页面仍能返回分类，但预测没有质量意义。运行日志会打印 warning，文档和验收不得把随机分类器写成已训练模型。

新生成的 PTH 同时写入同名 `.pth.json`，记录分类头状态、权重来源及 SHA-256。重新导出 ONNX 和转换 OM 时传递经过哈希核对的状态，并记录各级产物及上一级来源的 SHA-256。运行时核对模型文件哈希，缺失元数据或哈希不符时显示训练状态未经验证。已存在的 PTH、ONNX 和 OM 不能仅凭文件存在或实验目录名称判断是否经过训练。

未传入 `--soc-version` 时，脚本只接受 `npu-smi` 明确报告的单一 SoC。若只看到 `310B` 系列名或参数和实机不符，脚本在导出前停止。ONNX 导出、ATC 转换和 NPU 推理应分别记录。

## NPU 运行

`SceneClassifier._init_backend()` 只有在以下条件同时满足时使用 NPU：

1. `models/om/<算力>/resnet18_scene.om` 存在；
2. `import acl` 成功；
3. `acl.init`、`set_device`、`create_context`、`create_stream` 成功；
4. OM 加载和输入输出 buffer 创建成功。

任何一步失败都会打印错误并回退到 CPU PyTorch。页面会显示实际 `use_npu` 状态；必须把“页面可用”和“NPU 推理通过”分开记录。

`AscendResource.release()` 和 `AscendModel.release()` 负责 stream、context、dataset、buffer 和 model 的释放。异常路径的释放仍需独立板端验证。
