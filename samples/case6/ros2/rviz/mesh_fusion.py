"""Desktop RGB-D TSDF surface reconstruction using Open3D.

See https://www.open3d.org/docs/release/tutorial/pipelines/rgbd_integration.html.
Only matched, measured RGB-D keyframes are integrated, with capture-time poses.
"""
import json
from collections import deque
from io import BytesIO
import os
from pathlib import Path
import time

import numpy as np
import open3d as o3d
from PIL import Image as PILImage, ImageDraw, ImageFont
import rclpy
from rclpy.node import Node
from rclpy.executors import ExternalShutdownException
from rclpy.qos import QoSProfile, DurabilityPolicy, qos_profile_sensor_data
from geometry_msgs.msg import Point
from sensor_msgs.msg import CompressedImage, Image
from std_msgs.msg import UInt8MultiArray, ColorRGBA
from visualization_msgs.msg import Marker, MarkerArray

from mesh_protocol import decode_frame, decode_observation
from semantic_fusion import SemanticFusion
from dynamic_surface import DynamicSurface, stationary_background


class MeshFusion(Node):
    def __init__(self):
        super().__init__('desktop_tsdf_mesh')
        self.resolution = float(os.environ.get('CASE6_MESH_RESOLUTION', '.015'))
        self.display_limit = int(os.environ.get('CASE6_MESH_DISPLAY_TRIANGLES', '16000'))
        self.mesh_interval = float(os.environ.get('CASE6_MESH_UPDATE_SECONDS', '2'))
        self.depth_stride = int(os.environ.get('CASE6_MESH_DEPTH_STRIDE', '2'))
        self.min_depth_mm = int(os.environ.get('CASE6_MESH_MIN_DEPTH_MM', '200'))
        self.max_depth_mm = int(os.environ.get('CASE6_MESH_MAX_DEPTH_MM', '4000'))
        self.output = Path(os.environ.get('CASE6_MESH_OUTPUT_DIR', '/mesh_output'))
        self.output.mkdir(parents=True, exist_ok=True)
        self.volume = None
        self.segment = None
        self.model = None
        self.semantic = SemanticFusion()
        self.dynamic = DynamicSurface(resolution=self.resolution)
        self.stationary = (os.environ.get('CASE6_STATIC_SEMANTIC') == '1' and
                           os.environ.get('CASE6_MESH_STATIC_BACKGROUND', '1') == '1')
        self.recent_frames = deque(maxlen=8)
        self.predicted_volume = None
        self.predicted_points = np.empty((0,3), dtype=np.float32)
        self.last_completion = 0.
        self.last_completion_arrival = 0.
        self.prediction_active = False
        self.candidates = np.empty((0,3), dtype=np.float32)
        self.last_observation = 0.
        self.last_observation_arrival = 0.
        self.observation_frames = 0
        self.frames = 0
        self.last_stamp = 0.
        self.last_mesh = 0.
        self.last_arrival = 0.
        self.first_arrival = 0.
        self.frame_shape = (0, 0)
        self.valid_depth_fraction = 0.
        self.integration_ms = 0.
        self.stats = None
        self.current_legend = []
        self.camera_path = []
        self.preview_images = {}
        self.cached_display = None
        self.cached_generation = 0
        self.rendered_frames = 0
        self.rendered_observations = 0
        self.rendered_completion = 0.
        self.optional_colors = {}
        self.optional_published = {}
        self.publisher = self.create_publisher(MarkerArray, '/perception/tsdf_mesh',
                                               QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.fused = self.create_publisher(MarkerArray, '/perception/fused_mesh',
                                          QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.class_mesh = self.create_publisher(MarkerArray, '/perception/class_mesh', latched)
        self.instance_labels = self.create_publisher(MarkerArray, '/perception/mesh_instance_labels', latched)
        self.path_mesh = self.create_publisher(MarkerArray, '/perception/mesh_camera_path', latched)
        self.status_image = self.create_publisher(Image, '/perception/mesh_status_image', QoSProfile(depth=1))
        self.create_timer(1., self.publish_status_image)
        self.create_timer(.5, self.publish_optional_meshes)
        self.create_timer(1., self.refresh_mesh)
        self.create_subscription(CompressedImage, '/camera/live/color/image_raw/compressed',
                                 lambda message: self.on_preview(message, 'rgb'), qos_profile_sensor_data)
        self.create_subscription(CompressedImage, '/perception/model_preview/compressed',
                                 lambda message: self.on_preview(message, 'model'), qos_profile_sensor_data)
        self.create_subscription(UInt8MultiArray, '/perception/mesh_rgbd', self.on_frame, qos_profile_sensor_data)
        self.create_subscription(UInt8MultiArray, '/perception/mesh_observation', self.on_observation, qos_profile_sensor_data)
        self.create_subscription(UInt8MultiArray, '/perception/mesh_completion_rgbd', self.on_completion, qos_profile_sensor_data)

    def new_volume(self):
        return o3d.pipelines.integration.ScalableTSDFVolume(
            voxel_length=self.resolution, sdf_trunc=3*self.resolution,
            color_type=o3d.pipelines.integration.TSDFVolumeColorType.RGB8,
            depth_sampling_stride=self.depth_stride)

    def reset(self, segment, model):
        self.volume = self.new_volume()
        self.segment = segment
        self.model = model
        self.semantic = SemanticFusion()
        self.dynamic = DynamicSurface(resolution=self.resolution)
        self.recent_frames.clear()
        self.predicted_volume = self.new_volume() if model in ('dfnet', 'fdct') else None
        self.predicted_points = np.empty((0,3), dtype=np.float32)
        self.last_completion = 0.
        self.last_completion_arrival = 0.
        self.prediction_active = False
        self.candidates = np.empty((0,3), dtype=np.float32)
        self.last_observation = 0.
        self.last_observation_arrival = 0.
        self.observation_frames = 0
        self.last_stamp = 0.
        self.first_arrival = 0.
        self.last_mesh = 0.
        self.frames = 0
        self.last_mesh = 0.
        self.stats = None
        self.current_legend = []
        self.camera_path = []
        self.preview_images.pop('model', None)
        self.cached_display = None
        self.cached_generation = 0
        self.rendered_frames = 0
        self.rendered_observations = 0
        self.rendered_completion = 0.
        self.optional_colors.clear()
        self.optional_published.clear()
        delete = Marker(action=Marker.DELETEALL)
        delete.header.frame_id = 'map'
        for publisher in (self.publisher, self.fused, self.class_mesh, self.instance_labels, self.path_mesh):
            publisher.publish(MarkerArray(markers=[delete]))

    def on_observation(self, message):
        try:
            meta, points, classes, instances = decode_observation(message.data)
            if meta['model'] != self.model or meta['segment'] != self.segment or meta['stamp'] <= self.last_observation:
                return
            if self.model in ('dfnet', 'fdct') and meta['stamp'] < self.last_completion:
                return
            self.last_observation = meta['stamp']
            self.last_observation_arrival = time.monotonic()
            self.observation_frames += 1
            known, counts = np.unique(classes, return_counts=True)
            self.current_legend = [(meta['labels'][int(cls)], tuple(meta['palette'][int(cls)]))
                                   for cls in known[np.argsort(-counts)][:6]]
            if self.model in ('drow3','dr-spaam'):
                self.candidates = points.copy()
            elif self.model in ('dfnet', 'fdct'):
                if meta['stamp'] > self.last_completion:
                    self.predicted_volume = self.new_volume()
                    self.prediction_active = False
                self.predicted_points = points[classes == 1].copy()
                self.prediction_active = bool(len(self.predicted_points)) or self.prediction_active
            else:
                if self.model in ('esanet','emsanet'):
                    person = classes == 31
                    self.dynamic.observe_people(points[person], meta['stamp'])
                    points, classes, instances = points[~person], classes[~person], instances[~person]
                self.semantic.update(points,classes,instances,meta['palette'],meta['labels'])
        except Exception as exc:
            self.get_logger().error(f'mesh observation: {exc}')

    def on_completion(self, message):
        try:
            rgb, depth, intrinsics, pose, stamp, segment, model = decode_frame(message.data)
            if (model != self.model or segment != self.segment or self.predicted_volume is None
                    or stamp <= self.last_completion or stamp < self.last_observation):
                return
            # Predictions describe this frame, not persistent measured geometry.
            self.predicted_volume = self.new_volume()
            if stamp > self.last_observation:
                self.predicted_points = np.empty((0,3), dtype=np.float32)
            self.last_completion = stamp
            self.last_completion_arrival = time.monotonic()
            has_prediction = bool(np.any(depth))
            if has_prediction:
                self.integrate(self.predicted_volume, rgb, depth, intrinsics, pose)
            self.prediction_active = has_prediction or bool(len(self.predicted_points))
        except Exception as exc:
            self.get_logger().error(f'completion mesh: {exc}')

    @staticmethod
    def integrate(volume, rgb, depth, intrinsics, pose):
        height,width = depth.shape
        image = o3d.geometry.RGBDImage.create_from_color_and_depth(
            o3d.geometry.Image(rgb), o3d.geometry.Image(depth), depth_scale=1000.,
            depth_trunc=4., convert_rgb_to_intensity=False)
        camera = o3d.camera.PinholeCameraIntrinsic(width, height, *intrinsics)
        volume.integrate(image, camera, np.linalg.inv(pose))

    def on_frame(self, message):
        try:
            rgb, depth, intrinsics, pose, stamp, segment, model = decode_frame(message.data)
            if self.model == model and stamp <= self.last_stamp:
                return
            if self.segment != segment or self.model != model:
                self.reset(segment, model)
            # Astra S depth is encoded in millimetres. Retain observed depth only.
            depth[(depth < self.min_depth_mm) | (depth > self.max_depth_mm)] = 0
            valid = np.count_nonzero(depth)
            if not valid and not self.stationary:
                return
            started = time.monotonic()
            if not self.frames:
                self.first_arrival = started
            self.last_arrival = started
            self.frame_shape = depth.shape
            self.valid_depth_fraction = valid/depth.size
            if valid:
                self.integrate(self.volume,rgb,depth,intrinsics,pose)
            if self.stationary:
                self.recent_frames.append((rgb,depth,intrinsics,pose))
            self.dynamic.observe(depth,intrinsics,pose,stamp)
            self.integration_ms = (time.monotonic()-started)*1000
            position = pose[:3,3].copy()
            if not self.camera_path or np.linalg.norm(position-self.camera_path[-1]) >= .03:
                self.camera_path.append(position)
            self.frames += 1
            self.last_stamp = stamp
            with (self.output/'fusion_metrics.jsonl').open('a',encoding='utf-8') as file:
                file.write(json.dumps({'model':model, 'segment':segment, 'frame':self.frames,
                    'stamp':stamp, 'received_at':time.time(), 'monotonic_s':started,
                    'width':depth.shape[1], 'height':depth.shape[0], 'valid_fraction':self.valid_depth_fraction,
                    'integration_ms':self.integration_ms})+'\n')
            if self.frames == 1:
                self.refresh_mesh()
        except Exception as exc:
            self.get_logger().error(str(exc))

    def refresh_mesh(self):
        started = time.monotonic()
        if self.volume is None or started-self.last_mesh < self.mesh_interval:
            return
        expired = self.expire_overlays(started)
        if (not expired and self.frames == self.rendered_frames and
                self.observation_frames == self.rendered_observations and self.last_completion == self.rendered_completion):
            return
        try:
            self.publish_mesh(started)
            self.last_mesh = time.monotonic()
        except Exception as exc:
            self.get_logger().error(f'mesh refresh: {exc}')

    def expire_overlays(self, current):
        if self.model in ('drow3','dr-spaam') and len(self.candidates) and (
                self.last_stamp-self.last_observation > 8. or current-self.last_observation_arrival > 8.):
            self.candidates = np.empty((0,3), dtype=np.float32)
            return True
        if self.model in ('dfnet', 'fdct') and self.prediction_active and (
                self.last_stamp-max(self.last_observation,self.last_completion) > 8. or
                current-max(self.last_observation_arrival,self.last_completion_arrival) > 8.):
            self.predicted_volume = self.new_volume()
            self.predicted_points = np.empty((0,3),dtype=np.float32)
            self.prediction_active = False
            return True
        return False

    def mesh_marker(self, display, colors, namespace, ident=0):
        vertices = np.asarray(display.vertices)
        triangles = np.asarray(display.triangles).reshape(-1)
        marker = Marker()
        marker.header.frame_id = 'map'
        marker.header.stamp = self.get_clock().now().to_msg()
        marker.ns, marker.id = namespace, ident
        marker.type, marker.action = Marker.TRIANGLE_LIST, Marker.ADD
        marker.pose.orientation.w = 1.
        marker.scale.x = marker.scale.y = marker.scale.z = 1.
        marker.color.a = 1.
        # Adjacent triangles share immutable vertex messages until serialization.
        points = [Point(x=float(x), y=float(y), z=float(z)) for x,y,z in vertices]
        palette = [ColorRGBA(r=float(r), g=float(g), b=float(b), a=1.) for r,g,b in colors]
        marker.points = [points[index] for index in triangles]
        marker.colors = [palette[index] for index in triangles]
        return marker

    def publish_camera_path(self):
        marker = Marker()
        marker.header.frame_id = 'map'
        marker.ns = 'observed_camera_path'
        marker.type, marker.action = Marker.LINE_STRIP, Marker.ADD
        marker.pose.orientation.w = 1.
        marker.scale.x = .025
        marker.color = ColorRGBA(r=.15, g=.8, b=1., a=1.)
        marker.points = [Point(x=float(x), y=float(y), z=float(z)) for x,y,z in self.camera_path]
        self.path_mesh.publish(MarkerArray(markers=[marker]))

    def publish_optional_meshes(self):
        if self.cached_display is None:
            return
        for publisher, name in ((self.publisher,'measured_tsdf'), (self.class_mesh,'semantic_class')):
            if (publisher.get_subscription_count() and name in self.optional_colors and
                    self.optional_published.get(name) != self.cached_generation):
                marker = self.mesh_marker(self.cached_display,self.optional_colors[name],name)
                publisher.publish(MarkerArray(markers=[marker]))
                self.optional_published[name] = self.cached_generation

    def on_preview(self, message, name):
        try:
            with PILImage.open(BytesIO(bytes(message.data))) as image:
                capture = message.header.stamp.sec+message.header.stamp.nanosec/1e9
                age = max(0.,time.time()-capture) if capture else 0.
                self.preview_images[name] = (image.convert('RGB'), time.monotonic()-age)
        except (OSError, ValueError) as exc:
            self.get_logger().warning(f'{name} preview: {exc}')

    def publish_status_image(self):
        canvas = PILImage.new('RGB', (480, 360), (28, 35, 44))
        draw = ImageDraw.Draw(canvas)
        try:
            title = ImageFont.truetype('DejaVuSans.ttf', 22)
            body = ImageFont.truetype('DejaVuSans.ttf', 18)
        except OSError:
            title = body = ImageFont.load_default()
        stats = self.stats
        name = 'model' if 'model' in self.preview_images else 'rgb'
        if ('rgb' in self.preview_images and
                (name != 'model' or time.monotonic()-self.preview_images['model'][1]>6.)):
            name = 'rgb' if time.monotonic()-self.preview_images['rgb'][1] <= 6. else name
        if name in self.preview_images:
            preview, stamp = self.preview_images[name]
            scale = min(480/preview.width, 300/preview.height)
            thumb = preview.resize((round(preview.width*scale),round(preview.height*scale)), PILImage.Resampling.BILINEAR)
            canvas.paste(thumb, ((480-thumb.width)//2, 30+(300-thumb.height)//2))
            stale = time.monotonic()-stamp > 8.
            draw.rectangle((0, 30, 157, 53), fill=(28,35,44))
            draw.text((6,32), 'LAST FRAME' if stale else 'LIVE RGB' if name=='rgb' else 'MODEL',
                      fill=(255,193,88) if stale else (80,218,165),font=body)
        else:
            draw.text((12, 150), 'Waiting for image', fill=(160,172,185), font=body)
        if stats is None:
            draw.text((8, 4), 'Waiting for RGB-D', fill='white', font=title)
        else:
            age = time.monotonic()-self.last_arrival
            active = age < 12.
            draw.text((8,4), stats['model'].upper(), fill='white', font=title)
            draw.text((150,6), f'{"LIVE" if active else "PAUSED"} {age:.0f}s',
                      fill=(80,218,165) if active else (255,193,88), font=body)
            draw.text((314,6), f'{stats["triangles"]:,} faces', fill='white', font=body)
            legend = self.current_legend
            if stats['model'] in ('dfnet', 'fdct'):
                legend = [(f'{stats["predicted_points"]} predicted points',(255,205,48))]
            elif stats['model'] in ('drow3','dr-spaam'):
                legend = [(f'{stats["person_candidates"]} person candidates',(255,205,48))]
            if legend:
                rows = (len(legend)+2)//3
                draw.rectangle((0,360-rows*26,480,360), fill=(28,35,44))
                for index, (label, color) in enumerate(legend):
                    x, y = 6+160*(index%3), 360-rows*26+26*(index//3)
                    draw.rectangle((x,y+5,x+14,y+19), fill=color)
                    width = 450 if len(legend) == 1 else 136
                    while draw.textlength(label,font=body)>width and len(label)>1:
                        label = label[:-1]
                    draw.text((x+19,y+2),label,fill='white',font=body)
        message = Image(height=360, width=480, encoding='rgb8', step=480*3, data=canvas.tobytes())
        message.header.stamp = self.get_clock().now().to_msg()
        self.status_image.publish(message)

    @staticmethod
    def save_mesh(output, mesh):
        temporary = output.with_suffix('.pending.ply')
        if not len(mesh.vertices):
            temporary.write_text('ply\nformat ascii 1.0\nelement vertex 0\nproperty float x\nproperty float y\nproperty float z\nelement face 0\nproperty list uchar int vertex_indices\nend_header\n', encoding='ascii')
            temporary.replace(output)
        elif o3d.io.write_triangle_mesh(str(temporary), mesh):
            temporary.replace(output)
        else:
            raise OSError(f'could not save mesh {output}')

    @staticmethod
    def save_labels(output, classes, instances):
        temporary = output.with_suffix('.pending.npz')
        np.savez(temporary, classes=classes, instances=instances)
        temporary.replace(output)

    def save_status(self, directory, stats):
        self.stats = stats
        for path in (self.output/'mesh_status.json', directory/'mesh_status.json'):
            temporary = path.with_suffix('.pending.json')
            temporary.write_text(json.dumps(stats,indent=2),encoding='utf-8')
            temporary.replace(path)
        self.get_logger().info(str(stats))

    def publish_mesh(self, started):
        self.expire_overlays(started)
        volume = self.volume
        # Static inspection uses a bounded recent-frame background. In a moving
        # session the persistent TSDF and map-frame clearance remain active.
        if self.stationary:
            reference = stationary_background([frame[1] for frame in self.recent_frames])
            if reference is not None:
                volume = self.new_volume()
                for rgb, depth, intrinsics, pose in self.recent_frames:
                    agree = (reference > 0) & (depth > 0) & (np.abs(depth.astype(np.int32)-reference) <= 50)
                    stable = np.where(agree, depth, 0).astype(np.uint16)
                    if np.any(stable):
                        self.integrate(volume,rgb,stable,intrinsics,pose)
                self.volume = volume
        mesh = volume.extract_triangle_mesh()
        dynamic = self.dynamic.remove_mask(np.asarray(mesh.vertices))
        removed_vertices = int(dynamic.sum())
        if removed_vertices:
            vertices = np.asarray(mesh.vertices)
            self.semantic.clear_surface(vertices[dynamic], vertices[~dynamic])
        mesh.remove_vertices_by_mask(dynamic)
        mesh.remove_degenerate_triangles()
        mesh.remove_unreferenced_vertices()
        if not len(mesh.triangles):
            delete = Marker(action=Marker.DELETEALL)
            delete.header.frame_id = 'map'
            for publisher in (self.publisher,self.fused,self.class_mesh,self.instance_labels):
                publisher.publish(MarkerArray(markers=[delete]))
            self.cached_display = None
            self.rendered_frames = self.frames
            self.rendered_observations = self.observation_frames
            self.rendered_completion = self.last_completion
            directory = self.output / (self.model or 'geometry')
            directory.mkdir(exist_ok=True)
            self.save_mesh(directory / f'mesh_segment_{self.segment}.ply',mesh)
            if self.semantic.frames:
                self.save_mesh(directory / f'semantic_mesh_segment_{self.segment}.ply',mesh)
                self.save_labels(directory/f'semantic_labels_segment_{self.segment}.npz',
                                 np.empty(0,dtype=np.int32), np.empty(0,dtype=np.int32))
            self.save_status(directory, {'model':self.model, 'segment':self.segment,
                'frames':self.frames, 'vertices':0, 'triangles':0, 'display_triangles':0,
                'dynamic_removed_vertices':removed_vertices, 'stationary_background_frames':len(self.recent_frames),
                'predicted_triangles':0, 'predicted_points':0, 'person_candidates':len(self.candidates),
                'processing_s':round(time.monotonic()-started,3)})
            return
        mesh.compute_vertex_normals()
        directory = self.output / (self.model or 'geometry')
        directory.mkdir(exist_ok=True)
        self.save_mesh(directory / f'mesh_segment_{self.segment}.ply', mesh)
        # Bound the ROS visualization payload independently from the saved mesh.
        display = mesh.simplify_quadric_decimation(self.display_limit) if len(mesh.triangles) > self.display_limit else mesh
        raw_colors = np.asarray(display.vertex_colors)
        self.cached_display = display
        self.cached_generation += 1
        self.rendered_frames = self.frames
        self.rendered_observations = self.observation_frames
        self.rendered_completion = self.last_completion
        self.optional_colors = {'measured_tsdf':raw_colors.copy()}
        vertices = np.asarray(display.vertices)
        classes, instances = self.semantic.label_vertices(vertices)
        colors = raw_colors.copy()
        associated = np.zeros(len(vertices), dtype=bool)
        if self.model in ('drow3','dr-spaam'):
            for center in self.candidates:
                associated |= (np.linalg.norm(vertices[:,:2]-center[:2],axis=1) <= .35) & (vertices[:,2] > .10) & (vertices[:,2] < 1.8)
            colors[associated] = [1.,.8,.1]
        elif self.model not in ('dfnet', 'fdct') and self.semantic.frames:
            colors = self.semantic.colors(classes,instances,self.model=='emsanet')
        delete = Marker(action=Marker.DELETEALL)
        delete.header.frame_id = 'map'
        fused_markers = [delete, self.mesh_marker(display,colors,'model_surface')]
        labels_markers = [delete]
        if self.semantic.frames:
            class_colors = self.semantic.colors(classes,instances)
            self.optional_colors['semantic_class'] = class_colors
        if self.model == 'emsanet':
            for ident in np.unique(instances[instances > 0]):
                mask = instances == ident
                if mask.sum() < 5:
                    continue
                center = np.median(vertices[mask], axis=0)
                center[2] = vertices[mask,2].max()+.06
                label = Marker()
                label.header.frame_id = 'map'
                label.ns, label.id = 'instance_labels', int(ident)
                label.type, label.action = Marker.TEXT_VIEW_FACING, Marker.ADD
                label.pose.position = Point(x=float(center[0]), y=float(center[1]), z=float(center[2]))
                label.pose.orientation.w = 1.
                label.scale.z = .09
                label.color = ColorRGBA(r=1.,g=1.,b=1.,a=1.)
                cls = int(classes[mask][0])
                label.text = f'{self.semantic.labels[cls]} #{ident}'
                labels_markers.append(label)
        self.instance_labels.publish(MarkerArray(markers=labels_markers))
        self.publish_camera_path()
        predicted_triangles = 0
        if self.predicted_volume is not None:
            prediction = self.predicted_volume.extract_triangle_mesh()
            predicted_triangles = len(prediction.triangles)
            prediction_path = directory/f'predicted_segment_{self.segment}.ply'
            if predicted_triangles or prediction_path.exists():
                self.save_mesh(prediction_path,prediction)
            if predicted_triangles:
                fused_markers.append(self.mesh_marker(prediction,np.asarray(prediction.vertex_colors),'predicted_surface',1))
            points_path = directory/f'predicted_points_segment_{self.segment}.ply'
            if len(self.predicted_points):
                samples = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(self.predicted_points))
                samples.paint_uniform_color([1.,.8,.1])
                temporary = points_path.with_suffix('.pending.ply')
                if o3d.io.write_point_cloud(str(temporary), samples):
                    temporary.replace(points_path)
                else:
                    raise OSError(f'could not save predicted points {points_path}')
            elif points_path.exists():
                points_path.unlink()
            dots = Marker()
            dots.header.frame_id = 'map'
            dots.ns, dots.id, dots.type, dots.action = 'predicted_samples',2,Marker.POINTS,Marker.ADD
            dots.pose.orientation.w = 1.
            dots.scale.x = dots.scale.y = .02
            dots.color.r, dots.color.g, dots.color.a = 1.,.8,1.
            dots.points = [Point(x=float(x), y=float(y), z=float(z)) for x,y,z in self.predicted_points]
            fused_markers.append(dots)
        self.fused.publish(MarkerArray(markers=fused_markers))
        if self.semantic.frames:
            full_classes, full_instances = self.semantic.label_vertices(np.asarray(mesh.vertices))
            mesh.vertex_colors = o3d.utility.Vector3dVector(self.semantic.colors(full_classes,full_instances,self.model=='emsanet'))
            self.save_mesh(directory/f'semantic_mesh_segment_{self.segment}.ply',mesh)
            self.save_labels(directory/f'semantic_labels_segment_{self.segment}.npz',full_classes,full_instances)
        elif self.model in ('drow3','dr-spaam'):
            display.vertex_colors = o3d.utility.Vector3dVector(colors)
            self.save_mesh(directory/f'candidate_mesh_segment_{self.segment}.ply',display)
        stats = {'frames': self.frames, 'segment': self.segment, 'resolution_m': self.resolution,
                 'width':self.frame_shape[1], 'height':self.frame_shape[0],
                 'valid_depth_fraction':round(self.valid_depth_fraction,4),
                 'fusion_hz':round((self.frames-1)/max(self.last_arrival-self.first_arrival,1e-6),3),
                 'last_integration_ms':round(self.integration_ms,2),
                 'model': self.model, 'semantic_frames':self.semantic.frames,
                 'observation_frames':self.observation_frames,
                 'labelled_display_vertices':int((classes>=0).sum()), 'instance_ids':int(len(np.unique(instances[instances>0]))),
                 'predicted_points':len(self.predicted_points), 'predicted_triangles':predicted_triangles,
                 'person_candidates':len(self.candidates),'candidate_surface_vertices':int(associated.sum()),
                 'dynamic_removed_vertices': removed_vertices,
                 'stationary_background_frames': len(self.recent_frames),
                 'vertices': len(mesh.vertices), 'triangles': len(mesh.triangles),
                 'display_triangles': len(display.triangles), 'processing_s': round(time.monotonic()-started, 3)}
        self.save_status(directory,stats)


def main():
    rclpy.init()
    node = MeshFusion()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
