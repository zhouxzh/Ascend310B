# 失败模式与证据边界

## 可复现结果

2026-12-31，在 `ascend`（Python 3.9.25）下做了以下板端验证。新增 C++ 工程使用隔离调试副本，执行[样例 README](../README.md)中的配置、构建与验证命令。

| 项目 | Ascend310B4 / 8T | Ascend310B1 / 20T |
| --- | --- | --- |
| TBE CCE 编译 `add_tbe/add.py` | `observed-pass`，生成 `add.o` 和 `add.json` | `observed-pass`，生成 `add.o` 和 `add.json` |
| 三个 TBE CPU 调试入口 | `observed-pass`，逐阶段校验通过 | `blocked`，TBE 检查器导入 `pytest` 失败 |
| Ascend C CMake 构建 | `observed-pass` | `observed-pass` |
| Ascend C 向量与矩阵数值 | `observed-pass`，两项均输出 `PASS` | `observed-pass`，两项均输出 `PASS` |
| NPU 性能 | `untested` | `untested` |

两块板的 C++ 配置、构建与运行日志位于各自的
`~/Ascend310B/tmp/test-runs/chapter-fixes/ascendc/{configure,build,run}.log`。
向量、矩阵及尾部的验收范围见 [Tiling 约束](02-ascend-c-kernels-and-tiling.md)。

## 定位失败阶段

- TBE 导入或 CPU 编译失败时，检查实际解释器、`tbe.__file__`、NumPy 和 `pytest` 的导入结果，以及是否在同一 shell 加载了 CANN。
- Ascend C 配置找不到 `ascendc.cmake` 时，检查 `ASCEND_CANN_PACKAGE_PATH` 所指的 Toolkit。切换 SoC 时新建构建目录。
- Host 运行失败时，从错误信息区分流同步、数据搬运和首个数值不匹配的位置。尾部不匹配时，检查补齐长度与每块分片数是否对齐。
