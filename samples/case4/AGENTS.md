# 掌纹识别工作台维护约束

本目录采用手动部署版发布边界，优先级高于父仓库中针对旧版样例的说明。

## 正式入口

- `app.py` 只负责兼容启动参数；正式实现位于 `palmprint_workbench/`。
- 服务启动使用 `python -m palmprint_workbench.api --host ... --port ...`。
- 资产检查使用 `python -m palmprint_workbench.tools.verify_assets --strict`。
- `palmprint_tools/board/`、`palmprint_tools/offline/` 和 `palmprint_tools/export/` 分别承载板端诊断、离线评测和模型导出。
- 根目录平铺模块和历史 shell 文件不属于源码发行包；不要重新添加 `setup.sh`、启动/同步 shell 包装器或 wildcard 兼容导入。

## 环境边界

环境激活、依赖安装、文件同步和服务停止都由操作者按 `README.md` 手动执行。源码不得在 import 或启动时联网安装、下载数据、构建 EDCC 或修改系统环境。

整个工作台只有一个`test`教学上下文，它不是功能开关。模型能否进入某一任务菜单由任务适配器、输入输出合同、模型文件、SoC/CANN和真实可运行检查决定；数值、数据集聚类或其他质量结果独立展示，不能反向阻止一个技术可运行的模型被教学测试。CPU、EDCC和origin等无NPU执行适配器的基线仍只能由`palmprint_tools/offline/`使用，不能伪装成NPU模型进入识别路由。

## 资产与证据

OM、ONNX、checkpoint、数据集、模板和原始板端报告默认不进 Git。复制 OM 前按 `om_manifest.json` 核对字节数和 SHA-256。转换、数值一致性、识别精度、性能、温度和生命周期证据必须分开记录。

## 修改与验证

使用 `apply_patch` 编辑，保留用户已有改动。修改 Python 后运行 `python -m compileall -q app.py palmprint_workbench palmprint_tools` 和相关 pytest。修改前端后在 `frontend/` 运行 `npm test`、`npm run build`，再运行静态 bundle 校验。

CANN、ATC、PyACL、`npu-smi` 和摄像头硬件测试在配置正确的目标昇腾 310B 开发板上执行，不在开发电脑上运行。开发板不限算力版本。转换前确认实际芯片型号，按目标芯片选择 ATC 参数。按芯片型号、算力和 CANN 版本分别记录模型文件、校验值和实测结果。

独立教程 `src/experiment/case4.md` 是父仓库固定路径，必须自包含，不得依赖本目录的编号文档。
