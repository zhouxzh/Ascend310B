"""Read COCO val2017 images with their original instance annotations."""

import json
from collections import defaultdict
from pathlib import Path

from PIL import Image


class CocoVal2017:
    def __init__(self, root):
        root = Path(root)
        self.images_dir = root / "val2017"
        self.annotations = root / "annotations/instances_val2017.json"
        with self.annotations.open(encoding="utf-8") as source:
            data = json.load(source)
        self.images = sorted(data["images"], key=lambda image: image["id"])
        categories = sorted(data["categories"], key=lambda category: category["id"])
        self.category_ids = [None, *(category["id"] for category in categories)]
        self.category_names = ["background", *(category["name"] for category in categories)]
        if len(self.category_ids) != 81 or len(set(self.category_ids)) != 81:
            raise ValueError("Expected the 80 COCO instance categories")
        image_ids = {image["id"] for image in self.images}
        if len(self.images) != 5000 or len(image_ids) != 5000:
            raise ValueError("Expected 5000 unique images in COCO val2017 annotations")
        for image in self.images:
            name = image["file_name"]
            if Path(name).name != name or not (self.images_dir / name).is_file():
                raise FileNotFoundError(f"Missing COCO val2017 image {name!r} in {self.images_dir}")
        dense_ids = {category: index for index, category in enumerate(self.category_ids[1:])}
        self.objects = defaultdict(lambda: {"bbox": [], "category": []})
        for row in data["annotations"]:
            x, y, width, height = row["bbox"]
            objects = self.objects[row["image_id"]]
            objects["bbox"].append([x, y, x + width, y + height])
            objects["category"].append(dense_ids[row["category_id"]])

    def __len__(self):
        return len(self.images)

    def __getitem__(self, index):
        row = self.images[index]
        with Image.open(self.images_dir / row["file_name"]) as source:
            image = source.copy()
        if image.size != (row["width"], row["height"]):
            raise ValueError(f"Image {row['file_name']} does not match its annotated dimensions")
        return {"image_id": row["id"], "image": image, "objects": self.objects[row["id"]]}


def evaluate_coco(annotation_file, predictions, image_ids):
    from pycocotools.coco import COCO
    from pycocotools.cocoeval import COCOeval

    image_ids = sorted(image_ids)
    if not image_ids or len(set(image_ids)) != len(image_ids):
        raise ValueError("COCO mAP requires unique evaluated image IDs")
    ground_truth = COCO(str(annotation_file))
    if not set(image_ids) <= set(ground_truth.imgs):
        raise ValueError("Evaluated image IDs are absent from the COCO annotations")
    if predictions:
        detections = ground_truth.loadRes(predictions)
    else:
        detections = COCO()
        detections.dataset = {**ground_truth.dataset, "annotations": []}
        detections.createIndex()
    evaluator = COCOeval(ground_truth, detections, "bbox")
    evaluator.params.imgIds = image_ids
    evaluator.evaluate()
    evaluator.accumulate()
    evaluator.summarize()
    names = ("mAP", "mAP_50", "mAP_75", "mAP_small", "mAP_medium", "mAP_large")
    return {**dict(zip(names, map(float, evaluator.stats[:6]))), "images": len(image_ids)}
