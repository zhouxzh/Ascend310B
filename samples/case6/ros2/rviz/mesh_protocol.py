"""Registered RGB-D keyframe with capture-time map-to-camera pose."""
import struct
import json
import zlib
import numpy as np

HEADER = struct.Struct('<4sHHId4d16d12s')


def encode_frame(rgb, depth, intrinsics, camera_to_map, stamp, segment, model='', compress=False, jpeg_color=False):
    height, width = depth.shape
    if rgb.shape != (height, width, 3):
        raise ValueError('RGB-D size mismatch')
    magic = b'R55J' if jpeg_color else b'R55Z' if compress else b'R550'
    header = HEADER.pack(magic, width, height, segment, stamp, *intrinsics,
                         *np.asarray(camera_to_map).reshape(-1), model.encode('ascii'))
    depth_bytes = np.asarray(depth, dtype='<u2').tobytes()
    if jpeg_color:
        import cv2
        ok, encoded = cv2.imencode('.jpg', cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])
        if not ok:
            raise ValueError('RGB JPEG encoding failed')
        return header + struct.pack('<I', encoded.size) + encoded.tobytes() + zlib.compress(depth_bytes, level=1)
    body = np.asarray(rgb, dtype=np.uint8).tobytes() + depth_bytes
    return header + (zlib.compress(body, level=1) if compress else body)


def decode_frame(payload):
    data = bytes(payload)
    magic, w, h, segment, stamp, *calibration = HEADER.unpack_from(data)
    if magic not in (b'R550', b'R55Z', b'R55J') or not (0 < w <= 1280 and 0 < h <= 960):
        raise ValueError('invalid RGB-D keyframe packet')
    body = data[HEADER.size:]
    if magic == b'R55J':
        from io import BytesIO
        from PIL import Image
        length, = struct.unpack_from('<I', body)
        if not 0 < length < len(body)-4:
            raise ValueError('invalid RGB JPEG length')
        with Image.open(BytesIO(body[4:4+length])) as image:
            if image.size != (w,h):
                raise ValueError('invalid RGB JPEG dimensions')
            rgb = np.asarray(image.convert('RGB'), dtype=np.uint8).copy()
        body = body[4+length:]
    if magic in (b'R55Z', b'R55J'):
        expected = w*h*(2 if magic == b'R55J' else 5)
        decompressor = zlib.decompressobj()
        body = decompressor.decompress(body, expected+1)
        if len(body) != expected or not decompressor.eof or decompressor.unused_data:
            raise ValueError('invalid compressed RGB-D keyframe')
    if magic == b'R55J':
        depth = np.frombuffer(body, dtype='<u2').reshape(h,w).copy()
    elif len(body) == w*h*5:
        rgb = np.frombuffer(body, dtype=np.uint8, count=w*h*3).reshape(h,w,3).copy()
        depth = np.frombuffer(body, dtype='<u2', count=w*h, offset=w*h*3).reshape(h,w).copy()
    else:
        raise ValueError('invalid RGB-D keyframe size')
    model = calibration[-1].rstrip(b'\0').decode('ascii')
    pose = np.asarray(calibration[4:-1]).reshape(4,4)
    intrinsic = calibration[:4]
    if not np.isfinite(pose).all() or not np.isfinite(intrinsic).all() or min(intrinsic[:2]) <= 0:
        raise ValueError('invalid RGB-D calibration')
    return rgb, depth, intrinsic, pose, stamp, segment, model


def encode_observation(model, stamp, segment, points, classes, instances, palette, labels):
    points = np.asarray(points, dtype='<f4').reshape(-1,3)
    classes = np.asarray(classes, dtype=np.uint8).reshape(-1)
    instances = np.asarray(instances, dtype='<u4').reshape(-1)
    if len(points) != len(classes) or len(points) != len(instances):
        raise ValueError('observation arrays must have the same length')
    metadata = json.dumps({'model':model, 'stamp':stamp, 'segment':segment, 'count':len(points),
                           'palette':np.asarray(palette).tolist(), 'labels':list(labels)}).encode()
    return struct.pack('<I', len(metadata)) + metadata + points.tobytes() + classes.tobytes() + instances.tobytes()


def decode_observation(payload):
    data = bytes(payload)
    length, = struct.unpack_from('<I', data)
    if length > 16384 or len(data) < 4+length:
        raise ValueError('invalid observation metadata')
    meta = json.loads(data[4:4+length])
    count = int(meta['count'])
    offset = 4+length
    if not 0 <= count <= 76800 or len(data) != offset+17*count:
        raise ValueError('invalid observation size')
    points = np.frombuffer(data, dtype='<f4', count=3*count, offset=offset).reshape(-1,3)
    classes = np.frombuffer(data, dtype=np.uint8, count=count, offset=offset+12*count)
    instances = np.frombuffer(data, dtype='<u4', count=count, offset=offset+13*count)
    if not np.isfinite(points).all() or (count and classes.max() >= len(meta['palette'])):
        raise ValueError('invalid observation data')
    return meta, points, classes, instances
