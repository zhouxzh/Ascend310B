"""Measured surface points and mesh frames retain the actual depth and pose."""
from pathlib import Path
import sys

import numpy as np

CASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CASE / 'ros2' / 'src' / 'ascend_r550_navigation'))
sys.path.insert(0, str(CASE / 'ros2' / 'rviz'))

from surface_geometry import project_surface, merge_surface, box_edges
from mesh_protocol import encode_frame, decode_frame, encode_observation, decode_observation


def test_surface_excludes_invalid_depth_and_keeps_color():
    depth = np.array([[1000,0],[500,5000]], dtype=np.uint16)
    rgb = np.arange(12,dtype=np.uint8).reshape(2,2,3)
    points, colors = project_surface(depth, rgb, [1,1,0,0], stride=1)
    np.testing.assert_allclose(points, [[0,0,1], [0,.5,.5]])
    np.testing.assert_array_equal(colors, rgb[[0,1],[0,0]])


def test_merge_retains_actual_new_measurement():
    points, colors = merge_surface(np.array([[.006,0,1]]), np.array([[12,13,14]]),
                                   np.array([[.002,0,1]]), np.array([[1,2,3]]))
    np.testing.assert_allclose(points, [[.006,0,1]])
    np.testing.assert_array_equal(colors, [[12,13,14]])
    assert len(box_edges([0,0,0], [1,2,3])) == 24


def test_mesh_packet_round_trip():
    rgb = np.arange(18,dtype=np.uint8).reshape(2,3,3)
    depth = np.arange(6,dtype=np.uint16).reshape(2,3)
    pose = np.eye(4)
    pose[:3,3] = [1,2,3]
    for compress in (False, True):
        packet = encode_frame(rgb, depth, [100,101,1,1], pose, 4.5, 2, compress=compress)
        image, distances, intrinsic, reconstructed_pose, stamp, segment, model = decode_frame(packet)
        np.testing.assert_array_equal(image, rgb)
        np.testing.assert_array_equal(distances, depth)
        np.testing.assert_array_equal(reconstructed_pose, pose)
        assert (intrinsic, stamp, segment) == ([100,101,1,1], 4.5, 2)
        assert model == ''


def test_hd_mesh_packet_preserves_depth_with_jpeg_color():
    import pytest
    pytest.importorskip('cv2')
    pytest.importorskip('PIL')
    depth = np.random.default_rng(1).integers(0, 4001, (480,640), dtype=np.uint16)
    rgb = np.full((480,640,3), [40,100,180], dtype=np.uint8)
    packet = encode_frame(rgb, depth, [525,525,320,240], np.eye(4), 5., 0, 'esanet', jpeg_color=True)
    image, distances, intrinsic, pose, stamp, segment, model = decode_frame(packet)
    np.testing.assert_array_equal(distances, depth)
    np.testing.assert_allclose(image, rgb, atol=3)
    np.testing.assert_array_equal(pose, np.eye(4))
    assert (intrinsic, stamp, segment, model) == ([525,525,320,240],5.,0,'esanet')
    assert len(packet) < len(encode_frame(rgb, depth, intrinsic, pose, stamp, segment, model))


def test_instance_association_retains_id_across_local_id_changes():
    import pytest
    pytest.importorskip('scipy')
    from semantic_fusion import SemanticFusion
    points = np.array([[.01,.01,1.], [.05,.01,1.], [.09,.01,1.]], dtype=np.float32)
    palette = [[0,0,0], [255,0,0], [0,255,0]]
    packet = encode_observation('emsanet', 1., 0, points, [1,1,1], [5,5,5], palette, ['void','chair','table'])
    meta, xyz, classes, instances = decode_observation(packet)
    fusion = SemanticFusion()
    fusion.update(xyz, classes, instances, meta['palette'], meta['labels'])
    fusion.update(points, [1,1,1], [17,17,17], palette, meta['labels'])
    classes, ids = fusion.label_vertices(np.vstack((points, [10,10,10])))
    np.testing.assert_array_equal(classes, [1,1,1,-1])
    np.testing.assert_array_equal(ids, [1,1,1,0])
    np.testing.assert_array_equal(fusion.label_vertices(points)[0], [1,1,1])
    for _ in range(3):
        fusion.update(points, [2,2,2], [9,9,9], palette, meta['labels'])
    classes, ids = fusion.label_vertices(points)
    np.testing.assert_array_equal(classes, [2,2,2])
    np.testing.assert_array_equal(ids, [1,1,1])
    fusion.clear_surface(points[:1], retained=points[:1]+[.005,0,0])
    assert fusion.label_vertices(points[:1])[0][0] == 2
    fusion.clear_surface(points)
    classes, ids = fusion.label_vertices(points)
    np.testing.assert_array_equal(classes, [-1,-1,-1])
    np.testing.assert_array_equal(ids, [0,0,0])
    assert not fusion.instance_masks


def test_dynamic_surface_requires_positive_free_space_evidence():
    import pytest
    pytest.importorskip('scipy')
    from dynamic_surface import DynamicSurface
    cleanup = DynamicSurface()
    vertices = np.array([[0., 0., 1.], [0., 0., 1.5], [0., 0., 2.], [.8, 0., 1.]])
    intrinsic = [100, 100, 8, 8]
    pose = np.eye(4)
    for stamp in range(1, 4):
        cleanup.observe(np.full((16, 16), 1500, np.uint16), intrinsic, pose, stamp)
    np.testing.assert_array_equal(cleanup.remove_mask(vertices), [True, False, False, False])
    for stamp in range(4, 7):
        cleanup.observe(np.zeros((16, 16), np.uint16), intrinsic, pose, stamp)
    np.testing.assert_array_equal(cleanup.remove_mask(vertices), [True, False, False, False])
    for stamp in range(7, 10):
        cleanup.observe(np.full((16, 16), 1000, np.uint16), intrinsic, pose, stamp)
    np.testing.assert_array_equal(cleanup.remove_mask(vertices), [False, False, False, False])
    cleanup.observe_people(vertices[:1], 9)
    assert cleanup.remove_mask(vertices)[0]


def test_stationary_background_drops_departed_foreground_even_without_back_wall():
    import pytest
    pytest.importorskip('scipy')
    from dynamic_surface import stationary_background
    person = np.array([[800, 1400, 500]], dtype=np.uint16)
    background = np.array([[0, 1400, 1200]], dtype=np.uint16)
    np.testing.assert_array_equal(stationary_background([person, background, background]), background)
    np.testing.assert_array_equal(stationary_background([background, person, background]), background)


def test_dynamic_surface_clears_with_intermittent_depth_and_delayed_person():
    import pytest
    pytest.importorskip('scipy')
    from dynamic_surface import DynamicSurface
    cleanup = DynamicSurface()
    vertices = np.array([[0., 0., 1.], [.01, 0., 2.]])
    intrinsics = [100, 100, 9, 9]
    pose = np.eye(4)
    background = np.zeros((20, 20), dtype=np.uint16)
    background[9, 9] = 1500  # Native odd pixel lost by the previous stride.
    missing = np.zeros_like(background)
    cleanup.observe(background, intrinsics, pose, 1.)
    cleanup.observe(missing, intrinsics, pose, 2.)
    assert not cleanup.remove_mask(vertices).any()
    cleanup.observe(background, intrinsics, pose, 3.)
    np.testing.assert_array_equal(cleanup.remove_mask(vertices), [True, False])
    # One repeated/stale timestamp cannot supply independent evidence.
    cleanup.observe(background, intrinsics, pose, 3.)
    assert len(cleanup.views) == 3
    cleanup.observe(missing, intrinsics, pose, 12.)
    cleanup.observe_people(vertices[1:], 4.)  # Delayed NPU response.
    cleanup.observe_people(np.empty((0, 3)), 12.)
    np.testing.assert_array_equal(cleanup.remove_mask(vertices), [True, True])
    restored = np.full((20, 20), 1000, np.uint16)
    cleanup.observe(restored, intrinsics, pose, 25.)
    cleanup.observe(restored, intrinsics, pose, 26.)
    np.testing.assert_array_equal(cleanup.remove_mask(vertices), [False, True])


def test_semantic_navigation_only_restricts_fresh_person_observations():
    from semantic_navigation import person_nearby, speed_limit
    result = {'model': 'esanet', 'stamp': 10.,
              'dynamic_points': np.tile([.1, 0., .9], (8, 1))}
    assert person_nearby(result, 11.)
    assert not person_nearby(result, 14.)
    assert not person_nearby({**result, 'model': 'pointnet'}, 11.)
    radar = {'model': 'drow3', 'stamp': 10., 'tracks': [
        {'age': 0., 'score': .85, 'position': [1., 0.]}]}
    assert person_nearby(radar, 11.)
    radar['tracks'][0]['age'] = 1.
    assert not person_nearby(radar, 11.)
    assert speed_limit(True, 1.) == 75.
    assert speed_limit(True, 4.) == 0.
    assert speed_limit(False, 1.) == 0.


def test_dynamic_near_fragment_requires_adjacent_free_evidence():
    import pytest
    pytest.importorskip('scipy')
    from dynamic_surface import DynamicSurface
    vertices = np.array([[0., 0., 1.], [.08, 0., 1.], [.4, 0., 1.],
                         [.08, .08, 1.], [0., 0., 2.], [.08, 0., 2.]])
    intrinsics = [100, 100, 50, 50]
    depth = np.zeros((100, 100), np.uint16)
    depth[50, 50] = 2500  # Positive free-space evidence at the seed ray.
    depth[58, 58] = 1000  # Adjacent but observed occupied; preserve.
    cleanup = DynamicSurface()
    for stamp in range(1, 4):
        cleanup.observe(depth, intrinsics, np.eye(4), stamp)
    np.testing.assert_array_equal(cleanup.remove_mask(vertices),
                                  [True, True, False, False, True, False])
