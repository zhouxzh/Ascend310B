from PIL import Image
import numpy as np

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def preprocess(path):
    with Image.open(path) as source:
        image = source.convert("RGB").resize((256, 256), Image.BILINEAR)
    image = image.crop((16, 16, 240, 240))
    pixels = (np.asarray(image, dtype=np.float32) / 255.0 - MEAN) / STD
    return np.ascontiguousarray(pixels.transpose(2, 0, 1)[None, ...])


if __name__ == "__main__":
    tensor = preprocess("data/dog1_1024_683.jpg")
    tensor.tofile("data/dog1_224_float32.bin")
    print("bytes:", tensor.nbytes)
