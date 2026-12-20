# 四份权重的来源与校验

[HaGRID 模型列表](https://github.com/hukenovs/hagrid/blob/1f2ff7b2a6e648ad50328e565428bb1130cced01/README.md)中的四个链接指向上游对象存储。提交号固定的是链接列表，文件内容以 SHA256 为准。按清单顺序，文件大小分别为 22442394、5765412、255403522、64252091 字节。四份上游文件已逐个读取并与本地权重比对。

在开发电脑的仓库根目录用 Bash 操作。以下命令在新工作目录中准备一次导出所需的输入，已存在同名工作目录时停止。

```bash
(
  set -e
  mkdir -p tmp/case8-export
  mkdir tmp/case8-export/four
  cd tmp/case8-export/four
  cat > SHA256SUMS <<'EOF'
bf628ce3a1638ab19a7ab635c0f674cfec2988989f42f1eef394a6dce5a35b9f  YOLOv10n_gestures.pt
c6ea3b5f0323d94d9ee461ebb2bcb21bd1c743b19b5aa6a008d118d83c97dc03  YOLOv10n_hands.pt
8d1faefb7506c557c37943565eee783addfefd9d614225036344a3ebcbd36fc4  YOLOv10x_gestures.pt
f7925d7b03883de8c2efa763e7c6c8278f870a8f4c321e881882efa52ef3ea6e  YOLOv10x_hands.pt
EOF
  url=https://rndml-team-cv.obs.ru-moscow-1.hc.sbercloud.ru/datasets/hagrid_v2/models
  while read -r digest name; do
    curl -fsSL --retry 2 "$url/$name" -o "$name"
  done < SHA256SUMS
  sha256sum -c SHA256SUMS
  for file in YOLOv10{n,x}_{gestures,hands}.pt; do
    python ../../../samples/case8/scripts/export_yolo_to_onnx.py \
      --weights "$file" --output-dir "${file%.pt}" --opset 13 --device cpu
  done
)
```

每个子目录生成 ONNX、标签和元数据。只传这三类文件到开发板的独立工作目录。已测 ONNX 内记录的导出版本为 Ultralytics 8.4.60、PyTorch 2.10.0。重新导出时生成时间等元数据可能变化，需为新文件另记摘要并复核形状、标签和推理结果。临时目录仅供本次转换使用。

使用前查看[上游许可文本](https://github.com/hukenovs/hagrid/blob/1f2ff7b2a6e648ad50328e565428bb1130cced01/license/en_us.pdf)。导出文件另含 Ultralytics 的 AGPL-3.0 标记。权重来源核对与衍生文件的再分发许可需分别确认。以上命令直接读取原作者提供的文件。

