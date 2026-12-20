# 石头、布、剪刀的双板检测评估

## 图片和标注

使用rock-paper-scissors-2在Roboflow Universe发布的[Rock Paper Scissors v3](https://universe.roboflow.com/rock-paper-scissors-2/rock-paper-scissors-bwev7)，许可为[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。[Xuban整理版](https://huggingface.co/datasets/Xuban/rock-paper-scissors-roboflow/tree/425d28ee29ed2f13b0427b12bd70f49debb7fc45)重新命名、映射类别并划分数据。固定验证集100张，石头58框、布56框、剪刀46框。只使用验证集，不训练、不挑选计分样本。图示选用其中三张不含可辨认人脸的照片，叠加标注、预测框、原始标签和分数后排版。未使用摄像头。

本次为离线复核。两板共用[原生模型复核](08-native-model-checks.md)的工作目录、运行环境和各自四份OM，按其SHA256逐一匹配。8T为310B4，20T为310B1，均使用CANN 8.0.0、Python 3.9.25、OpenCV 4.10.0。先运行 `bash scripts/collect_system_status.sh`，两板状态记录均为 `docs/evidence/system-20261213-181305.txt`。不以推理耗时为指标，每个模型逐张处理验证集一次，批次1，无预热或重复采样。

## 复核步骤

推荐按[教材数据下载步骤](../../../src/experiment/case8.md#case8-data)校验 `fetch8.py`，在工作目录执行以下命令。已有校验过的图片时跳过 Git LFS 下载。

```bash
python fetch8.py --case 8 --subset rps100 --output rps-val
python fetch8.py --case 8 --subset rps100 --output rps-val --check
```

也可以在有Git LFS的电脑上取固定版本。先核对版本、授权和LFS对象。清单按文件名升序先列图片再列标签，使用小写十六进制、两个空格和LF换行。

```bash
set -e
GIT_LFS_SKIP_SMUDGE=1 git clone --no-checkout https://huggingface.co/datasets/Xuban/rock-paper-scissors-roboflow rps
cd rps
GIT_LFS_SKIP_SMUDGE=1 git checkout --detach 425d28ee29ed2f13b0427b12bd70f49debb7fc45
git lfs pull --include="images/val/*"
git diff --exit-code -- images/val labels/val
LC_ALL=C sha256sum images/val/*.jpg labels/val/*.txt > SHA256SUMS
echo "cc5dece730a966670f8d964587f5db65f9f0900941c8e7ff7fd375d2d5497f25  SHA256SUMS" | sha256sum -c -
```

两板各自在已核实的Case8工作目录下单独准备 `rps-val/`，保留上述两个验证子目录、清单、数据卡及许可。将本仓库的 `scripts/infer_rps.py` 和 `scripts/evaluate_rps.py` 放到该子目录。在工作目录根部、激活ascend和CANN后执行。若复跑，请另用新工作目录保留旧记录。当前工作目录为 `/home/HwHiAiUser/Documents/Ascend310/workspaces/case8/native-1213`。

```bash
set -e
(cd rps-val && sha256sum -c SHA256SUMS --quiet)
bash scripts/collect_system_status.sh
for n in YOLOv10{n,x}_{gestures,hands}; do
  python -B rps-val/infer_rps.py "$n"
done
python -B rps-val/evaluate_rps.py docs/evidence/rps-YOLOv10*.json > docs/evidence/rps-metrics.jsonl
```

## 计分方法

推理使用工程原有的等比缩放补边、640×640输入、PyACL及统一NMS，NMS阈值0.45。同一批输出分别按0.25和0.001调用原后处理，前者计算精确率与召回率，后者保留低分候选用于AP排序。先执行NMS，再映射标签。

- 手势检测将 `fist` 映射为石头，`palm、stop、stop_inverted` 映射为布，`peace、peace_inverted` 映射为剪刀。其余预测不进入三类精确率分母，未匹配的真值仍计漏检。该映射为本课程的评估约定。
- 手部定位将预测和标注都归为手。定位成功不代表动作分类正确。
- 同图同类按置信度降序，每个预测取尚未匹配且IoU最大的真值框。精确率和召回率按IoU不低于0.50的一对一匹配汇总计数。每类AP在101个召回点取插值精度均值，mAP50按类平均，mAP50–95再对0.50至0.95间隔0.05的十个阈值平均。定位只含一类。使用pycocotools 2.0.11独立复算，八组TP、FP、FN及两项AP均一致。

## 双板原始计数和比例

excluded为默认阈值下未映射到三类的预测数。结果保留为比例。两板独立执行，汇总值相同。

```csv
board,model,tp,fp,fn,excluded,precision,recall,ap50,ap
8T,n_gestures,12,2,148,85,0.8571428571,0.0750000000,0.0806223479,0.0395238095
8T,n_hands,101,37,59,0,0.7318840580,0.6312500000,0.6198709293,0.2147605850
8T,x_gestures,13,3,147,95,0.8125000000,0.0812500000,0.1007700770,0.0511548536
8T,x_hands,113,31,47,0,0.7847222222,0.7062500000,0.6954310312,0.2413017887
20T,n_gestures,12,2,148,85,0.8571428571,0.0750000000,0.0806223479,0.0395238095
20T,n_hands,101,37,59,0,0.7318840580,0.6312500000,0.6198709293,0.2147605850
20T,x_gestures,13,3,147,95,0.8125000000,0.0812500000,0.1007700770,0.0511548536
20T,x_hands,113,31,47,0,0.7847222222,0.7062500000,0.6954310312,0.2413017887
```

## 图片对应的预测

取8T的 `docs/evidence/rps-YOLOv10n_gestures.json`。gt按类别编号、左上角及右下角坐标排列，pred在坐标前列出标签和置信度。图示脚本按摘要核对原图。运行 `python src/experiment/img8/plot-rps.py` 重绘指标图，附加参数 `--images 验证集的images/val目录` 可同时重绘三张图片的检测示意图。

```json
{"val_046":{"sha256":"2ffec7591ed14c4f1c649d5fbe42d264914d3fdc7098699870c5d380f9afd6b7","gt":[[1,191,76.5,565,639.5]],"pred":[["palm",0.5361328125,234,86,487,468]]},"val_084":{"sha256":"95aa52c4bcfbfd1916ef1f5dd390196b9c966a1a4d12e0fefd4e0126cdfdd0c3","gt":[[2,85,58.5,357,309.5],[1,362,75.5,570,260.5]],"pred":[["peace",0.8671875,103,55,341,302],["no_gesture",0.51953125,378,72,565,250]]},"val_090":{"sha256":"cf0f0415c1f5240243d059c81ce9a359ace0b84c654d8dd309718ec4ddfa83f5","gt":[[0,451.5,135,556.5,265],[0,251.5,181,348.5,297]],"pred":[["fist",0.90234375,248,178,353,294],["no_gesture",0.6181640625,447,131,565,264]]}}
```
