# HaGRIDv2测试子集与三种NMS策略

## 测试子集

在独立工作目录中按[教材数据下载步骤](../../../src/experiment/case8.md#case8-data)取得并核验 `fetch8.py`。两档开发板使用同一份[固定索引和标注](https://huggingface.co/datasets/zhouxzh/Ascend310B-Datasets/tree/ff8d98f3a7ae09218aa086e0526a7a069b9189e6/case8)。脚本默认从 HF Mirror 取索引，再向原作者服务器分段读取选中的 JPEG，约 468 MB。需要能访问两个站点。已有完整数据时直接执行第二条命令即可离线校验。

```bash
python fetch8.py --case 8 --output hagrid-v1
python fetch8.py --case 8 --output hagrid-v1 --check
```

校验通过后可直接使用下文的推理和计分命令。若只想复现实测，可跳过手工抽样和打包过程。

图片及标注来自[HaGRIDv2官方仓库](https://github.com/hukenovs/hagrid/tree/1f2ff7b2a6e648ad50328e565428bb1130cced01)。使用前阅读[原始许可](https://github.com/hukenovs/hagrid/blob/1f2ff7b2a6e648ad50328e565428bb1130cced01/license/en_us.pdf)。本仓库不分发样本、个人标识或原始推理文件。340张子集只用于教学，不代表全部165500张测试图的成绩。

1. 使用固定版本README中的34个类别压缩包及[标注压缩包](https://rndml-team-cv.obs.ru-moscow-1.hc.sbercloud.ru/datasets/hagrid_v2/annotations_with_landmarks/annotations.zip)。后者为719041314字节，ETag为 `dce88057a11a665ec53ef1ac9bf2acd4-138`。本次通过HTTP Range读取ZIP目录和所需成员，逐项检查ZIP成员大小和CRC32。
2. 只从 `annotations/test/<类别>.json` 中选图。按下列代码生成固定顺序，每类前10个，不参考预测。33个手势类各有5000张候选，no_gesture有500张。使用原始JPEG，不作旋转或二次编码。340个文件的SHA256互不相同，总计467972124字节。
3. 按[官方YOLO转换器](https://github.com/hukenovs/hagrid/blob/1f2ff7b2a6e648ad50328e565428bb1130cced01/converters/hagrid_to_yolo.py)的规则，手势检测优先使用非空的 `united_bbox` 与 `united_label`，其余用 `bboxes` 和 `labels`。两手动作合为一框，共408框，其中78框为no_gesture。手部定位直接使用478个单手框，预测和标注都映射为hand。原标注为归一化的左上角坐标、宽和高。

以下代码在开发电脑上从已取得的测试标注和对应类别目录生成离线包。目录内的JPEG按原始图片ID命名。将代码保存到与 `annotations/` 和 `images/` 同级的位置运行，依赖Pillow。SHA256与本次两板清单不一致时先检查数据版本。

```python
import hashlib
import json
from pathlib import Path
from PIL import Image

dest = Path("hagrid-v1")
(dest / "val").mkdir(parents=True, exist_ok=False)
manifest = {}
for path in sorted(Path("annotations/test").glob("*.json")):
    c = path.stem
    records = json.loads(path.read_text(encoding="utf-8"))
    def order(key):
        return hashlib.sha256(f"case8-v1/{c}/{key}".encode()).digest()
    for i, key in enumerate(sorted(records, key=order)[:10]):
        src = Path("images") / c / (key + ".jpg")
        data = src.read_bytes()
        with Image.open(src) as im:
            size = im.size
        name = f"{c}-{i:02d}.jpg"
        (dest / "val" / name).write_bytes(data)
        fields = {k: records[key][k] for k in ("bboxes", "labels", "united_bbox", "united_label")}
        manifest[name] = dict(key=key, group=c, size=size, bytes=len(data),
                              sha256=hashlib.sha256(data).hexdigest(), **fields)
payload = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
assert hashlib.sha256(payload).hexdigest() == "ff9acc4280f1e8d4a9eef178bf128300719d343dd35620dc7fb5e26e8cb6f7e2"
(dest / "manifest.json").write_bytes(payload)
```

## 板端复核

两板分别使用[已核验的原生OM与程序](08-native-model-checks.md)。环境为ascend、Python 3.9.25、CANN 8.0.0、OpenCV 4.10.0。8T和20T均记录到Health Alarm。系统快照分别为 `docs/evidence/system-20261213-195457.txt` 和 `docs/evidence/system-20261213-195458.txt`。工作目录为各板的 `/home/HwHiAiUser/Documents/Ascend310/workspaces/case8/native-1213`。复跑时用新工作目录，避免覆盖报告。

将校验过的离线包放在工作目录的 `hagrid-v1/`，附带原许可。把本目录上一级的 `scripts/infer_hagrid.py`、`scripts/evaluate_hagrid.py`、`scripts/evaluate_rps.py` 放到同一子目录。最后一个脚本只提供IoU函数。激活ascend、禁用用户站点并加载CANN后，从含有 `models/` 与 `hagrid_yolo/` 的工作目录执行。

```bash
set -e
bash scripts/collect_system_status.sh
for name in YOLOv10{n,x}_{gestures,hands}; do
  python -B hagrid-v1/infer_hagrid.py "$name"
  python -B hagrid-v1/evaluate_hagrid.py "$name"
done
```

每块板每个模型逐图运行一次，不预热、不重复计时。输入为批次1、640×640、RGB、FP32，经等比补边并除以255。每张图仅生成一份300×6的候选预测，按原程序恢复坐标、裁剪并取整数。以下三种策略使用同一份预测，不改变模型权重。

- none保留通过分数过滤的候选，不额外调用NMS。
- global使用OpenCV统一NMS，与应用默认分数阈值下的输出逐图核对。
- class按评估类别拆组后执行相同的NMS。定位任务只有hand一类。

NMS阈值为0.45。默认分数大于0.25，按同图同类、匹配IoU至少0.50计算全局TP、FP、FN。精确率为TP/(TP+FP)，召回率为TP/(TP+FN)。计算AP时用大于0.001的候选，每图每类至多100个，按置信度降序匹配，101点插值，按类平均。mAP50–95取0.50至0.95间距0.05的十个阈值平均。用pycocotools 2.0.11在同一批还原后的框上独立复算，24组计数与两项AP均一致。两个任务的类别和框定义不同。

## 各板计数和比例

原始输出、各策略的框及汇总分别在 `docs/evidence/hg340-<模型名>.npz`、`.boxes.json`、`.scores.json`。下表指标是比例，模型省略YOLOv10前缀。在仓库根目录运行 `python src/experiment/img8/plot-hagrid.py`，用Seaborn、Matplotlib和微软雅黑重绘统计图。

```csv
board,model,mode,gt,tp,fp,fn,precision,recall,ap50,ap
8T,n_gestures,none,408,407,12,1,0.9713603819,0.9975490196,0.9994707941,0.8924090187
8T,n_gestures,global,408,406,7,2,0.9830508475,0.9950980392,0.9965858886,0.8906186217
8T,n_gestures,class,408,407,8,1,0.9807228916,0.9975490196,0.9994979445,0.8923658552
8T,n_hands,none,478,477,10,1,0.9794661191,0.9979079498,0.9987256040,0.8732551781
8T,n_hands,global,478,477,7,1,0.9855371901,0.9979079498,0.9897622077,0.8696717717
8T,n_hands,class,478,477,7,1,0.9855371901,0.9979079498,0.9897622077,0.8696717717
8T,x_gestures,none,408,408,15,0,0.9645390071,1.0000000000,0.9998024686,0.9026640331
8T,x_gestures,global,408,408,7,0,0.9831325301,1.0000000000,0.9998024686,0.9024972517
8T,x_gestures,class,408,408,7,0,0.9831325301,1.0000000000,0.9998024686,0.9024972517
8T,x_hands,none,478,478,13,0,0.9735234216,1.0000000000,0.9991971277,0.8806545983
8T,x_hands,global,478,478,7,0,0.9855670103,1.0000000000,0.9992849732,0.8807257407
8T,x_hands,class,478,478,7,0,0.9855670103,1.0000000000,0.9992849732,0.8807257407
20T,n_gestures,none,408,407,12,1,0.9713603819,0.9975490196,0.9994707941,0.8924090187
20T,n_gestures,global,408,406,7,2,0.9830508475,0.9950980392,0.9965858886,0.8906186217
20T,n_gestures,class,408,407,8,1,0.9807228916,0.9975490196,0.9994979445,0.8923658552
20T,n_hands,none,478,477,10,1,0.9794661191,0.9979079498,0.9987256040,0.8732551781
20T,n_hands,global,478,477,7,1,0.9855371901,0.9979079498,0.9897622077,0.8696717717
20T,n_hands,class,478,477,7,1,0.9855371901,0.9979079498,0.9897622077,0.8696717717
20T,x_gestures,none,408,408,15,0,0.9645390071,1.0000000000,0.9998024686,0.9026640331
20T,x_gestures,global,408,408,7,0,0.9831325301,1.0000000000,0.9998024686,0.9024972517
20T,x_gestures,class,408,408,7,0,0.9831325301,1.0000000000,0.9998024686,0.9024972517
20T,x_hands,none,478,478,13,0,0.9735234216,1.0000000000,0.9991971277,0.8806545983
20T,x_hands,global,478,478,7,0,0.9855670103,1.0000000000,0.9992849732,0.8807257407
20T,x_hands,class,478,478,7,0,0.9855670103,1.0000000000,0.9992849732,0.8807257407
```

8T轻量手势模型中，按清单顺序从0计数的第144项标注为ok。grabbing与ok两种预测分数分别为0.30322和0.28662，和标注的IoU均为0.7597。统一NMS只留下前者。第214项中的no_gesture分数为0.0545，三种策略在默认阈值下均漏检。以上样本仅用于解释本次差异。跨数据集的三类映射及计数见[石头、布、剪刀验证](09-gesture-accuracy.md)。
