from ament_index_python.packages import get_package_share_path
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    package = "ascend_r550_driver"
    config = get_package_share_path(package) / "config" / "aipro_8t_diff.yaml"
    return LaunchDescription([
        Node(package=package, executable="r550_driver", parameters=[str(config)], output="screen")
    ])
