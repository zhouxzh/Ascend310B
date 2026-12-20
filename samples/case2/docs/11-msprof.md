# 20 款 SSD 检测模型的推理耗时与算子分布

[文件大小](11-model-sizes.csv)、[逐板测速](11-msprof.csv)、[算子汇总](11-operators.csv)与 [COCO 500 张精度](10-coco500.csv)使用同一批[发布模型](https://huggingface.co/zhouxzh/Ascend310B-Models/tree/b1a498e2af91da8e44aec6e7569d3c5ac743190f/case2)。按 `tier` 和 `model` 对应各行，用 `sha256` 核对 OM。模型文件大小以字节记录。图中 1 MB 等于 1,000,000 字节。

## 计时范围

8T（310B4）和 20T（310B1）各自使用 Python 3.9.25、CANN 8.0.0 和设备 0。每次输入一张图，固定使用课堂包中的 `000000053994.jpg`。ResNet 输入为 300 × 300，MobileNet 为 320 × 320。`image` 和 `tensor` 分别是 JPEG 和预处理后输入张量的 SHA-256。图片解码、预处理、检测框解码、跟踪和绘制均不计时。

- 关闭采集，预热 20 次后连续测 3 组，每组 100 次。`host_ms` 是同步调用 `_run_model` 的平均毫秒数，包含输入拷贝、执行、输出拷贝和主机端返回数组的开销。`fps` 取 1000 除以该均值。
- 另起进程开启 msprof，预热 20 次后测 3 组，每组 10 次。`profiled_host_ms` 仅用于观察采集开销。`device_ms` 取 `step_trace` 后 30 行的 `Iteration Time(us)` 均值并换算成毫秒。两组 P50、P95 都以毫秒计。
- 用每次迭代的结束时间划分 `op_summary` 中的任务，核对每次任务数 `ops_per_step` 相同。按 `OP Type` 累加后 30 次的 `Task Duration(us)` 得到 `total_us`。各类占比以该模型在该板上的任务时长总和为分母。任务可能并行，时长之和不能代替迭代时间。
- 每次计时结束后检查输出数值是否有限，并与本进程第一次输出逐元素比较。重复输入检查不能替代多图精度评测。

## 在板端复测

在独立工作目录的 `samples/case2` 下激活 `ascend` 和 CANN，确认 `msprof` 可用。按板卡修改 `TIER`。以下命令默认测全部模型，另一次复测请改用新目录。

```bash
(
  set -euo pipefail
  export PYTHONNOUSERSITE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
  TIER=8T
  python scripts/download_models.py --tier "$TIER"
  python scripts/download_models.py --tier "$TIER" --check
  python scripts/download_datasets.py
  python scripts/download_datasets.py --check
  root=docs/evidence/ssd-msprof
  mkdir -p docs/evidence
  mkdir "$root"
  npu-smi info > "$root/system.txt"
  for om in models/om/$(cat models/.active-tier)/ssd*.om; do
    name=$(basename "$om" .om)
    out="$root/$name"
    mkdir "$out"
    python scripts/profile_ssd.py --om "$om" --report "$out/base.json"
    msprof --output="$out" --task-time=on --model-execution=on --type=text \
      --application="python scripts/profile_ssd.py --om $om --profile --report $out/profile.json"
    test -s "$out/profile.json"
  done
  python scripts/summarize_msprof.py "$root" > "$root/summary.json"
  python -c 'import json,sys; assert len(json.load(open(sys.argv[1]))) == 20' "$root/summary.json"
)
```

只测一个模型时，把循环里的 `models/om/$(cat models/.active-tier)/ssd*.om` 换成一个具体文件，并将最后的记录数改为 1。若本板 msprof 的导出目录或字段不同，先核对原始 CSV 的单位和迭代数，再调整解析脚本。

本次测量沿用板端已有后端，原始记录保存在 `/home/HwHiAiUser/Documents/Ascend310/workspaces/case2/ssd20-<tier>-208ac19/reports/msprof1/<model>/<run>/mindstudio_profiler_output/`。目录中档位写作 `8t` 或 `20t`，`run` 取自逐板测速表。两块板的健康快照均记录了 Alarm。此次只核对模型运行与性能，未进行全新安装验收。

在开发电脑安装 NumPy、Pandas、Seaborn、Matplotlib 及中文字体后，从仓库根目录运行 `python src/experiment/img2/plot-ssd.py` 重绘六张图。
