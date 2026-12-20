"""Static car perception workers. Each process owns exactly one ACL context."""
import argparse
import os
from multiprocessing.connection import Listener
import signal
import time
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment

from esanet_npu_bench import AclModel
from semantic_postprocess import panoptic_decode
from semantic_lidar_geometry import scans_to_cutout, nms_predicted_center
from semantic_models import MODELS, model_path
from semantic_point_geometry import point_block, pointnet2_geometry

LABELS = ("void", "wall", "floor", "cabinet", "bed", "chair", "sofa", "table", "door", "window",
          "bookshelf", "picture", "counter", "blinds", "desk", "shelves", "curtain", "dresser",
          "pillow", "mirror", "floor mat", "clothes", "ceiling", "books", "refrigerator",
          "television", "paper", "towel", "shower curtain", "box", "whiteboard", "person",
          "night stand", "toilet", "sink", "lamp", "bathtub", "bag")
THINGS = np.array([i for i in range(3, 38) if i != 22])
ORIENTED = np.array([3, 4, 5, 6, 10, 15, 17, 24, 25, 31, 32, 33])
COLORS = np.random.default_rng(12).integers(45, 235, (38, 3), dtype=np.uint8)
COLORS[0] = (0, 0, 0)
COLORS[1] = (172, 181, 194)
COLORS[2] = (76, 116, 128)


class LockedModel:
    """Serialize ACL execution across worker processes, leaving CPU work independent."""
    def __init__(self, model, lock_path):
        self.model = model
        self.lock_path = lock_path

    def infer(self, inputs):
        import fcntl
        with self.lock_path.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return self.model.infer(inputs)


def encode_sunrgbd_depth(depth_mm):
    """Invert SUNRGB-D's documented 16-bit three-bit rotation."""
    raw = np.clip(depth_mm, 0, 8191).astype(np.uint16)
    return (raw << 3) | (raw >> 13)


def prepare_rgbd(rgb, depth_mm):
    rgb = cv2.resize(rgb, (640, 480), interpolation=cv2.INTER_LINEAR)
    depth = cv2.resize(depth_mm, (640, 480), interpolation=cv2.INTER_NEAREST)
    encoded = encode_sunrgbd_depth(depth).astype(np.float32)
    image = (rgb.astype(np.float32) / 255 - np.array([.485, .456, .406], np.float32)) / np.array([.229, .224, .225], np.float32)
    return {"rgb": np.ascontiguousarray(image.transpose(2, 0, 1)[None]),
            "depth": np.ascontiguousarray(((encoded - 19025.14930492213) / 9880.916071806689)[None, None])}


def project_depth(depth_mm, intrinsics):
    fx, fy, cx, cy = intrinsics
    if not np.isfinite(intrinsics).all() or fx <= 0 or fy <= 0:
        raise ValueError('invalid camera intrinsics')
    ys, xs = np.indices(depth_mm.shape)
    z = depth_mm.astype(np.float32) / 1000
    xyz = np.stack(((xs-cx)*z/fx, (ys-cy)*z/fy, z), axis=-1)
    return xyz.astype(np.float32), np.isfinite(z) & (z >= .20) & (z <= 4.)


def jpeg_overlay(rgb, colors):
    overlay = np.round(rgb.astype(np.float32)*.45 + colors.astype(np.float32)*.55).astype(np.uint8)
    return cv2.imencode('.jpg', cv2.cvtColor(overlay, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 75])[1].tobytes()


def decode_rgbd(model, request, name='emsanet'):
    rgb, depth_mm = request["rgb"], request["depth"]
    started = time.monotonic()
    inputs = prepare_rgbd(rgb, depth_mm)
    pre = time.monotonic()
    outputs = model.infer(inputs)
    inferred = time.monotonic()
    sem = outputs[0].argmax(1)[0] + 1
    panoptic = None
    orientation = {}
    if name == 'emsanet':
        panoptic, orientation = panoptic_decode(sem, *outputs[1:4], THINGS, ORIENTED)
    h, w = depth_mm.shape
    sem = cv2.resize(sem.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
    if panoptic is not None:
        panoptic = cv2.resize(panoptic.astype(np.float64), (w, h), interpolation=cv2.INTER_NEAREST).astype(np.int32)
    xyz, valid = project_depth(depth_mm, request['intrinsics'])
    objects = []
    for pid in np.unique(panoptic[valid]) if panoptic is not None else []:
        cls, instance = divmod(int(pid), 65536)
        if not instance or cls not in THINGS or cls == 31:
            continue
        mask = valid & (panoptic == pid)
        points = xyz[mask]
        if len(points) < 80:
            continue
        low, high = np.percentile(points, [5, 95], axis=0)
        objects.append({"class_id": cls, "label": LABELS[cls], "instance": instance, "points": len(points),
                        "low": low.tolist(), "high": high.tolist(), 'orientation_rad': orientation.get(int(pid))})
    subsample = valid[::4, ::4] & (sem[::4, ::4] != 31)
    cloud = xyz[::4, ::4][subsample].astype(np.float32)
    classes = sem[::4, ::4][subsample].astype(np.uint8)
    jpeg = jpeg_overlay(rgb, COLORS[sem])
    ended = time.monotonic()
    return {"stamp": request["stamp"], "frame": request["frame"], "points": cloud, "classes": classes,
            "objects": objects, "jpeg": jpeg, "model": name, "palette": COLORS, "labels": LABELS,
            "semantic_pixels": int(valid.sum()), "scene_class": int(outputs[4].argmax()) if name == 'emsanet' else None,
            "timing_ms": [(pre-started)*1000, (inferred-pre)*1000, (ended-inferred)*1000]}


def decode_dfnet(model, request):
    """TransCG real-test no-inpainting protocol; retain only bounded predictions."""
    started = time.monotonic()
    rgb, depth_mm = request['rgb'], request['depth']
    depth = cv2.resize(depth_mm.astype(np.float32)/1000, (320, 240), interpolation=cv2.INTER_NEAREST)
    color = cv2.resize(rgb, (320, 240), interpolation=cv2.INTER_NEAREST)
    depth = np.where(np.isfinite(depth) & (depth >= .3) & (depth <= 1.), depth, 0.)
    available = depth[depth > 0]
    if not len(available):
        raise ValueError('DFNet requires measured depth within 0.3–1.0 m')
    mean, std = available.mean(), available.std()
    depth = np.where(abs(depth-mean) <= 10*std, depth, 0.)
    low = depth.min() - .5*depth.std() - 1e-6
    high = depth.max() + .5*depth.std() + 1e-6
    inputs = {'rgb': np.ascontiguousarray(color.transpose(2,0,1)[None], dtype=np.float32)/255,
              'depth': np.ascontiguousarray(((depth-low)/(high-low))[None,None], dtype=np.float32)}
    pre = time.monotonic()
    prediction = model.infer(inputs)[0][0] * (high-low) + low
    inferred = time.monotonic()
    h, w = depth_mm.shape
    prediction = cv2.resize(prediction, (w,h), interpolation=cv2.INTER_NEAREST)
    predicted = (depth_mm == 0) & np.isfinite(prediction) & (prediction >= .3) & (prediction <= 1.)
    completed = np.where(predicted, prediction*1000, depth_mm)
    xyz, valid = project_depth(completed, request['intrinsics'])
    sample = np.zeros(valid.shape, dtype=bool)
    sample[::4, ::4] = valid[::4, ::4] & ~predicted[::4, ::4]
    # Retain sparse predicted points even when they fall between regular
    # preview samples. Limit dense predicted regions to the same display budget.
    prediction_indices = np.flatnonzero(predicted & valid)
    if len(prediction_indices) > 4096:
        prediction_indices = prediction_indices[np.linspace(0, len(prediction_indices)-1, 4096, dtype=int)]
    sample.flat[prediction_indices] = True
    palette = np.array([[105, 125, 140], [255, 205, 48]], dtype=np.uint8)
    jpeg = jpeg_overlay(rgb, palette[predicted.astype(np.uint8)])
    ended = time.monotonic()
    return {'stamp': request['stamp'], 'frame': request['frame'], 'model': 'dfnet',
            'points': xyz[sample], 'classes': predicted[sample].astype(np.uint8),
            'palette': palette, 'labels': ('measured', 'predicted'), 'objects': [], 'jpeg': jpeg,
            'completed_depth': completed.astype(np.uint16), 'completion_mask': predicted.astype(np.uint8)*255,
            'predicted_pixels': int(predicted.sum()),
            'timing_ms': [(pre-started)*1000, (inferred-pre)*1000, (ended-inferred)*1000]}


S3DIS_LABELS = ('ceiling', 'floor', 'wall', 'beam', 'column', 'window', 'door', 'table', 'chair', 'sofa', 'bookcase', 'board', 'clutter')


def decode_points(model, request, name):
    started = time.monotonic()
    rgb, depth_mm = request['rgb'], request['depth']
    xyz, valid = project_depth(depth_mm, request['intrinsics'])
    cloud = xyz[valid]
    if not len(cloud):
        raise ValueError('no measured depth points')
    points, indices = point_block(cloud, rgb[valid], request['rotation'])
    inputs = {'points': points}
    if name == 'pointnet2':
        inputs.update(pointnet2_geometry(points))
    pre = time.monotonic()
    logits = model.infer(inputs)[0]
    inferred = time.monotonic()
    classes = logits.argmax(-1)[0]
    selected, first = np.unique(indices, return_index=True)
    classes = classes[first].astype(np.uint8)
    palette = COLORS[1:14]
    image = rgb.copy()
    image[tuple(np.argwhere(valid)[selected].T)] = palette[classes]
    jpeg = cv2.imencode('.jpg', cv2.cvtColor(image, cv2.COLOR_RGB2BGR))[1].tobytes()
    ended = time.monotonic()
    return {'stamp': request['stamp'], 'frame': request['frame'], 'model': name,
            'points': cloud[selected], 'classes': classes, 'palette': palette, 'labels': S3DIS_LABELS,
            'objects': [], 'jpeg': jpeg, 'sampled_points': len(selected), 'valid_points': len(cloud),
            'timing_ms': [(pre-started)*1000, (inferred-pre)*1000, (ended-inferred)*1000]}


class Radar:
    def __init__(self, model, name='dr-spaam'):
        self.model = model
        self.name = name
        self.phi = np.linspace(-np.pi, np.pi, 1091, dtype=np.float32)
        self.memory = np.zeros((1, 1091, 256, 14), dtype=np.float32)
        self.last = None
        self.tracks = {}
        self.next_id = 1

    def update_tracks(self, detections, scores, stamp):
        self.tracks = {k:v for k,v in self.tracks.items() if stamp-v["last"] <= 3.0}
        ids = list(self.tracks)
        assigned = set()
        if ids and len(detections):
            pred = np.array([self.tracks[k]["position"] + self.tracks[k]["velocity"]*(stamp-self.tracks[k]["last"]) for k in ids])
            distances = np.linalg.norm(pred[:, None]-detections[None], axis=2)
            a, b = linear_sum_assignment(distances)
            for row, col in zip(a, b):
                if distances[row, col] > 0.9:
                    continue
                track = self.tracks[ids[row]]
                dt = max(stamp-track["last"], .1)
                velocity = (detections[col]-track["position"])/dt
                track["velocity"] = .5*track["velocity"]+.5*velocity
                track["position"] = detections[col]
                track["last"] = stamp
                track["hits"] += 1
                track["score"] = float(scores[col])
                track["history"].append(detections[col].tolist())
                track["history"] = track["history"][-20:]
                assigned.add(col)
        for i, detection in enumerate(detections):
            if i in assigned:
                continue
            self.tracks[self.next_id] = {"position": detection, "velocity": np.zeros(2), "last": stamp,
                                         "hits": 1, "score": float(scores[i]), "history": [detection.tolist()]}
            self.next_id += 1
        return [{"id": i, "position": v["position"].tolist(), "velocity": v["velocity"].tolist(),
                 "history": v["history"], "confirmed": v["hits"] >= 2, "score": v["score"], "age": stamp-v["last"]}
                for i,v in self.tracks.items()]

    def __call__(self, request):
        started = time.monotonic()
        angles = -(request["angle_min"] + np.arange(len(request["ranges"])) * request["angle_increment"])
        angles = (angles + np.pi) % (2*np.pi)-np.pi
        order = np.argsort(angles)
        source = np.asarray(request["ranges"])[order]
        source = np.where(np.isfinite(source) & (source >= .15) & (source <= 29.99), source, 29.99)
        scan = np.interp(self.phi, angles[order], source, period=2*np.pi).astype(np.float32)
        cutout = scans_to_cutout(scan[None], self.phi, fixed=True, centered=True, window_width=1., window_depth=.5, num_cutout_pts=56, padding_val=29.99, area_mode=True)[None]
        current = request["stamp"]
        reset = self.last is None or not 0 < current-self.last < 2.5
        if reset:
            self.memory.fill(0)
        pre = time.monotonic()
        inputs = {'cutout': cutout}
        if self.name == 'dr-spaam':
            inputs.update(memory=self.memory, initialized=np.array([not reset], np.float32))
        out = self.model.infer(inputs)
        inferred = time.monotonic()
        if self.name == 'dr-spaam':
            self.memory = out[2]
        self.last = current
        confidence = 1/(1+np.exp(-np.clip(out[0][0,:,0],-100,100)))
        centers, scores, _ = nms_predicted_center(scan, self.phi, confidence, out[1][0])
        keep = (scores >= .60) & (np.linalg.norm(centers, axis=1) >= .15) & (np.linalg.norm(centers, axis=1) <= 8.)
        centers = centers[keep]
        centers[:, 1] *= -1
        # Mobile comparison displays independent observations. Static sessions
        # retain their original track display, where laser coordinates are fixed.
        if request.get('mobile'):
            tracks = [{'id': i, 'position': xy.tolist(), 'velocity': [0.,0.],
                       'history': [xy.tolist()], 'confirmed': False, 'score': float(score), 'age': 0.}
                      for i, (xy, score) in enumerate(zip(centers, scores[keep]))]
        else:
            if reset:
                self.tracks.clear()
            tracks = self.update_tracks(centers, scores[keep], current)
        ended = time.monotonic()
        return {"stamp": current, "frame": request["frame"], "tracks": tracks, "detections": len(centers), "model": self.name,
                "timing_ms": [(pre-started)*1000, (inferred-pre)*1000, (ended-inferred)*1000], "scan_valid": int(np.sum(scan<29.99))}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("rgbd", "radar"))
    parser.add_argument('--model', choices=MODELS)
    parser.add_argument("--om", type=Path)
    parser.add_argument("--socket", type=Path, required=True)
    args = parser.parse_args()
    name = args.model or {'rgbd': 'emsanet', 'radar': 'dr-spaam'}.get(args.mode)
    if name is None or (args.mode and MODELS[name][0] != args.mode):
        parser.error('select a compatible model or legacy mode')
    path = model_path(Path(__file__).resolve().parents[1], name) if args.model else args.om
    if path is None:
        parser.error('legacy mode requires --om')
    cv2.setNumThreads(1)
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, interrupt)
    model = AclModel(path)
    locked = LockedModel(model, args.socket.parent / "npu_execution.lock")
    if MODELS[name][0] == 'radar':
        decoder = Radar(locked, name)
    elif name == 'dfnet':
        decoder = lambda request: decode_dfnet(locked, request)
    elif name in ('pointnet', 'pointnet2'):
        decoder = lambda request: decode_points(locked, request, name)
    else:
        decoder = lambda request: decode_rgbd(locked, request, name)
    try:
        with Listener(str(args.socket), family="AF_UNIX") as listener:
            os.chmod(args.socket, 0o600)
            print(name, model.description(), flush=True)
            while True:
                with listener.accept() as conn:
                    try:
                        request = conn.recv()
                        conn.send(decoder(request))
                    except (EOFError, BrokenPipeError):
                        continue
                    except ValueError as exc:
                        conn.send({'error': str(exc)})
    except KeyboardInterrupt:
        pass
    finally:
        model.release()


if __name__ == "__main__":
    main()
