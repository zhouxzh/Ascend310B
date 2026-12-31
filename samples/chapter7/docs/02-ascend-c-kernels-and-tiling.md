# Ascend C Kernel与Tiling边界

本章的[向量 Kernel](../add_ascendc/add_custom.cpp)和[矩阵 Kernel](../mat_add_tiling/mat_add_custom.cpp)
都将两组等长的 `float32` 数据逐元素相加。矩阵输入按行连续存储，Kernel 分块处理扁平数据。
每个核以 `GetBlockIdx()` 计算起始偏移，并通过双缓冲队列执行 CopyIn、Compute 和 CopyOut。

## Host与Kernel的契约

[Host 验证程序](../add_host.cpp)通过 [CMake 工程](../CMakeLists.txt)生成的调用接口启动 Kernel。
Host 把补齐后的 `totalLength` 和每块的 `tileNum` 写入 [`AddTiling`](../add_tiling.h)，
并与输入一起搬到设备内存。Kernel 每次搬运的元素数为
`totalLength / blockDim / tileNum / 2`，其中 `2` 对应双缓冲。

长度须满足每次搬运 32 字节对齐的要求。Host 因此将有效元素数向上补齐到
`blockDim * tileNum * 2 * (32 / sizeof(float))` 的整数倍，尾部填零。Host 在流同步后取回结果，
逐元素校验有效区和补齐区。板端入口见[样例 README](../README.md)。

| 用例 | 有效元素数 | 补齐后元素数 | 核数 | 每块分片数 |
| --- | ---: | ---: | ---: | ---: |
| 向量 | 4093 | 4096 | 1 | 1 |
| 矩阵 `128×257` | 32896 | 33280 | 2 | 16 |

两个目录中的 `run.py` 是单独的 TBE CPU 表达式实验，验证 `a + b` 和 `a + 2b`。
