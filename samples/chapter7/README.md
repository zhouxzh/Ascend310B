# 第7章 算子开发样例

本目录配套[第7章：自定义算子开发](../../src/book/chapter7.md)，收录 TBE DSL 与
Ascend C 两类加法示例。接口、输入和故障处理见[样例文档索引](docs/README.md)。

| 目录 | 入口 | 验证内容 |
| --- | --- | --- |
| [`add_tbe/`](add_tbe/) | `add.py` | 用 TBE DSL 描述广播加法，调用 `dsl.build()` 面向 CCE 编译 |
| [`add_tbe/`](add_tbe/) | `run.py` | 在 TBE CPU 调试后端验证 `x + y` 和 `x + 2y` |
| [`add_ascendc/`](add_ascendc/) | `add_custom.cpp` | Ascend C 向量加法 Kernel |
| [`mat_add_tiling/`](mat_add_tiling/) | `mat_add_custom.cpp` | Ascend C 双缓冲与分块矩阵加法 Kernel |
| 本目录 | `CMakeLists.txt`、`add_host.cpp` | 在板上构建和调用两个 Ascend C Kernel |

## 前置环境

TBE 入口依赖 CANN 提供的 `tbe`，以及 NumPy。TBE 测试模块还需要
`pytest`。Ascend C 构建需要 CMake 3.16 及以上版本，以及 CANN Toolkit
自带的 Ascend C Kernel CMake 模块。

```bash
source /usr/local/miniconda3/etc/profile.d/conda.sh
conda activate ascend
export PYTHONNOUSERSITE=1
source /usr/local/Ascend/ascend-toolkit/set_env.sh
cd ~/Ascend310B/samples/chapter7
```

## TBE DSL编译与CPU调试

```bash
cd add_tbe
python add.py
python run.py
```

`add.py` 的直接入口使用 shape `(5, 6, 7)`、dtype `float16` 和 Kernel 名称
`add`。两块受测开发板都在 `kernel_meta/` 中生成了 `add.o` 和 `add.json`。
三个子目录中的 `run.py` 均可各自在所在目录调用，用 `llvm` CPU 后端验证
`a + b` 与 `a + 2b`。`add_tbe/run.py` 会在当前目录写出 `samplefile.txt`。

## Ascend C板端验证

回到仓库根目录，为目标 SoC 单独构建。Toolkit 安装在其他路径时，可在 CMake
配置中传入 `-DASCEND_CANN_PACKAGE_PATH=<Toolkit目录>`。

```bash
cd ~/Ascend310B
export SOC_VERSION=Ascend310B4  # 20T 改为 Ascend310B1
build_dir="tmp/test-runs/chapter7-ascendc-$SOC_VERSION"
cmake -S samples/chapter7 -B "$build_dir" -DSOC_VERSION="$SOC_VERSION" \
  -DASCEND_PYTHON_EXECUTABLE="$(command -v python)"
cmake --build "$build_dir" -j 2
"$build_dir/chapter7_add"
```

程序直接调用两个 Kernel，逐元素比较有效区及补齐区与 CPU 参考值。成功时打印
`vector PASS` 和 `matrix 128x257 PASS`，并退出 `0`。传入 `vector` 或 `matrix`
可单独验证一种用例。

- [TBE 字典输入和输出契约](docs/01-tbe-dsl-workflow.md)
- [Ascend C 输入输出与分块约束](docs/02-ascend-c-kernels-and-tiling.md)
- [双板验证结果和故障处理](docs/03-failures-and-evidence.md)
