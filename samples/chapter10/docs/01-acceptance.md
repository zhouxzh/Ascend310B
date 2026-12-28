# 部署验收与回退演练

## 记录实验条件

区分合成测试和实机测试。每轮记录运行日期、Git 提交及工作区状态、模型来源与实际版本、模型摘要、SoC、驱动、CANN、Python、依赖、输入设备与实际模式、配置和启动命令。发布验证采用公开仓库固定提交。未提交的本地调试代码只能提供开发验证。

从 samples/chapter10 目录执行，先激活 ascend、隔离用户包并加载 CANN。相机和端口须空闲。程序自动识别档位。按需运行下列命令。

```bash
python scripts/download_models.py --profile lut
python scripts/check_video.py --prepare-only
python scripts/run_acceptance.py --suite preflight --profile lut
python scripts/run_acceptance.py --suite smoke --profile lut
python scripts/run_acceptance.py --suite events --profile lut
python scripts/run_acceptance.py --suite performance --profile lut
python scripts/run_acceptance.py --suite steady --profile lut
```

要比较全部配置，先准备全部四种 OM。下列 Bash 示例中，最后一条命令会把对照组的性能不足和漏报也计为失败。可根据输出目录中的 summary.json 逐项查看。

```bash
for p in baseline r18 fast v2; do
  python scripts/download_models.py --profile "$p" || exit 1
done
python scripts/run_acceptance.py --suite full
```

输出目录按 docs/evidence/档位/dual23/时间和实验名组织。将末尾的路径换成程序打印的实际路径，再执行 `python scripts/verify_evidence.py 目录路径`。如要复现实测的相机设置，参见[双板实验条件](06-v23-board-validation.md)。

JSONL 首行为配置、设备选择、模型摘要和计划帧数。后续每行记录一帧的时间、累计计数、状态与分段耗时，不写照片。报告含行为时间信息，应限制访问。中断产生的不完整报告保留用于诊断，不作为有效跑次。采样写文件会增加开销，对照组也要开启同一选项。

## 复核指标

- 运行前保存板端系统状态。按相同输入协议独立运行三轮，分别保留原始记录。摄像头画面随时间变化，控制不了输入时说明差异。
- 每轮去掉前 50 帧，核对 300 个有效样本。区间覆盖数与采集数扣除预热累计值。按完成时间间隔计算 FPS。每项耗时独立排序，取向上取整的第 95 百分位，不能把各段 p95 直接相加。
- 同一事件可能跨越预热边界。汇总中的告警数只统计有效段内新确认的事件，不能代替带标注的召回率。另按人工标注区间一对一匹配，记录重复、漏报和空场误报。
- 手动检查预览、状态、事件、新帧增长、设备释放与重启。长稳实验还需记录内存趋势、进程退出及设备日志，短测无法替代。

## 回退演练

保留旧版本、对应模型、配置及数据库兼容性说明。在独立目录核对候选版本，禁止在运行中的工作树切换版本。先用合成回放的 800 ms 配置重现漏报。实机切换时只停止已确认属于本实验的服务，检查端口和相机已经释放。恢复原版本后重新核对清单，先做有限帧检查，再启动持续服务。记录恢复后第一条新事件及用时，验证旧记录可读。若数据库结构不兼容，暂停切换并按事先验证的备份恢复方案处理。

按档位分别填写文件校验、模型执行、事件效果、处理性能、网页和回退结果。未执行的项目标为未测，前置条件缺失标为受阻。
