"""Display relay queue backpressure; no hardware, network or ROS graph."""
from pathlib import Path
import sys

import pytest

pytest.importorskip('rclpy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'ros2'/'rviz'))
from geometry_msgs.msg import TransformStamped
from nav_msgs.msg import OccupancyGrid
from tf2_msgs.msg import TFMessage
from map_relay import LatestRelayQueue, TOPICS


def topic_index(name):
    return next(i for i, (topic, _, _) in enumerate(TOPICS) if topic == name)


def test_latest_map_replaces_pending_snapshot():
    queue = LatestRelayQueue()
    index = topic_index('/map')
    first, second = OccupancyGrid(), OccupancyGrid()
    queue.put(index, first)
    queue.put(index, second)
    assert queue.snapshot()['pending_topics'] == 1
    assert queue.snapshot()['overwritten'] == 1
    assert queue.pop() == (index, second)
    queue.close()
    assert queue.pop() is None


def test_tf_coalesces_by_child_and_retains_other_publishers():
    queue = LatestRelayQueue()
    index = topic_index('/tf')
    camera = TransformStamped(child_frame_id='camera')
    odom = TransformStamped(child_frame_id='odom')
    latest_camera = TransformStamped(child_frame_id='camera')
    latest_camera.transform.translation.x = 1.
    queue.put(index, TFMessage(transforms=[camera, odom]))
    queue.put(index, TFMessage(transforms=[latest_camera]))
    _, message = queue.pop()
    transforms = {t.child_frame_id:t for t in message.transforms}
    assert set(transforms) == {'camera', 'odom'}
    assert transforms['camera'].transform.translation.x == 1.
    queue.close()
