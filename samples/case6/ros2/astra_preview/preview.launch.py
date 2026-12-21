from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, TimerAction
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import ComposableNodeContainer, LoadComposableNodes, Node
from launch_ros.descriptions import ComposableNode
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    camera = ComposableNode(
        package="astra_camera",
        plugin="astra_camera::OBCameraNodeFactory",
        namespace="camera",
        name="camera",
        parameters=[{
            "camera_name": "camera",
            "enable_color": ParameterValue(LaunchConfiguration("enable_color"), value_type=bool),
            "color_width": ParameterValue(LaunchConfiguration("color_width"), value_type=int),
            "color_height": ParameterValue(LaunchConfiguration("color_height"), value_type=int),
            "color_fps": ParameterValue(LaunchConfiguration("color_fps"), value_type=int),
            "color_publish_stride": ParameterValue(LaunchConfiguration("color_publish_stride"), value_type=int),
            "enable_depth": True,
            "depth_width": ParameterValue(LaunchConfiguration("depth_width"), value_type=int),
            "depth_height": ParameterValue(LaunchConfiguration("depth_height"), value_type=int),
            "depth_fps": ParameterValue(LaunchConfiguration("depth_fps"), value_type=int),
            "depth_publish_stride": ParameterValue(LaunchConfiguration("depth_publish_stride"), value_type=int),
            # This Astra driver derives depth intrinsics from the IR mode, even
            # when IR streaming is disabled. Keep both resolutions identical.
            "enable_ir": False,
            "ir_width": ParameterValue(LaunchConfiguration("depth_width"), value_type=int),
            "ir_height": ParameterValue(LaunchConfiguration("depth_height"), value_type=int),
            "uvc_camera.enable": False,
            "depth_align": ParameterValue(LaunchConfiguration("depth_align"), value_type=bool),
            "color_depth_synchronization": ParameterValue(LaunchConfiguration("color_depth_sync"), value_type=bool),
            "publish_tf": True,
            # The camera extrinsics are fixed for the entire session.
            "tf_publish_rate": 0.0,
        }],
    )
    full_cloud = ComposableNode(
        package="astra_camera",
        plugin="astra_camera::PointCloudXyzNode",
        namespace="camera",
        name="point_cloud_xyz",
    )
    decimate = ComposableNode(
        package="image_proc",
        plugin="image_proc::CropDecimateNode",
        namespace="camera",
        name="preview_decimate",
        parameters=[{
            "decimation_x": ParameterValue(LaunchConfiguration("pointcloud_decimation"), value_type=int),
            "decimation_y": ParameterValue(LaunchConfiguration("pointcloud_decimation"), value_type=int),
            "interpolation": 0, "queue_size": 1,
        }],
        remappings=[
            ("in/image_raw", "/camera/depth/image_raw"),
            ("in/camera_info", "/camera/depth/camera_info"),
            ("out/image_raw", "/camera/preview/depth/image_raw"),
            ("out/camera_info", "/camera/preview/depth/camera_info"),
        ],
    )
    preview_cloud = ComposableNode(
        package="depth_image_proc",
        plugin="depth_image_proc::PointCloudXyzNode",
        namespace="camera/preview/depth",
        name="preview_cloud",
        parameters=[{"queue_size": 1}],
        remappings=[("image_rect", "image_raw"),
                    ("points", LaunchConfiguration("pointcloud_topic"))],
    )
    container = ComposableNodeContainer(
        name="astra_camera_container",
        namespace="",
        package="rclcpp_components",
        executable="component_container_mt",
        composable_node_descriptions=[camera],
        output="screen",
    )
    compress_color = Node(
        package="image_transport", executable="republish", name="preview_rgb_compress",
        arguments=["raw", "compressed"],
        parameters=[{"out.jpeg_quality": ParameterValue(LaunchConfiguration("jpeg_quality"), value_type=int)}],
        remappings=[("in", "/camera/color/image_raw"),
                    ("out/compressed", "/camera/preview/color/image_raw/compressed")],
        output="screen", condition=IfCondition(LaunchConfiguration("publish_previews")),
    )
    compress_depth = Node(
        package="image_transport", executable="republish", name="preview_depth_compress",
        arguments=["raw", "compressedDepth"],
        remappings=[("in", "/camera/depth/image_raw"),
                    ("out/compressedDepth", "/camera/preview/depth_full/image_raw/compressedDepth")],
        output="screen", condition=IfCondition(LaunchConfiguration("publish_previews")),
    )
    live_rgb_condition = IfCondition(LaunchConfiguration("publish_rgb_preview"))
    throttle_live_rgb = Node(
        package="topic_tools", executable="throttle", name="live_rgb_throttle",
        arguments=["messages", "/camera/color/image_raw", LaunchConfiguration("rgb_preview_hz"),
                   "/camera/live/color/image_raw"],
        output="screen", condition=live_rgb_condition,
    )
    compress_live_rgb = Node(
        package="image_transport", executable="republish", name="live_rgb_compress",
        arguments=["raw", "compressed"], parameters=[{"out.jpeg_quality": 65}],
        remappings=[("in", "/camera/live/color/image_raw"),
                    ("out/compressed", "/camera/live/color/image_raw/compressed")],
        output="screen", condition=live_rgb_condition,
    )
    hd_depth_condition = IfCondition(LaunchConfiguration("publish_depth_preview"))
    throttle_hd_depth = Node(
        package="topic_tools", executable="throttle", name="hd_depth_throttle",
        arguments=["messages", "/camera/depth/image_raw",
                   LaunchConfiguration("depth_preview_hz"), "/camera/hd/depth/image_raw"],
        output="screen", condition=hd_depth_condition,
    )
    compress_hd_depth = Node(
        package="image_transport", executable="republish", name="hd_depth_compress",
        arguments=["raw", "compressedDepth"],
        remappings=[("in", "/camera/hd/depth/image_raw"),
                    ("out/compressedDepth", "/camera/hd/depth/image_raw/compressedDepth")],
        output="screen", condition=hd_depth_condition,
    )
    # CropDecimate chooses QoS from the source publisher when constructed.
    # Load after the camera starts advertising its reliable image topics.
    delayed_preview = TimerAction(period=4.0, actions=[
        LoadComposableNodes(
            target_container="/astra_camera_container",
            composable_node_descriptions=[decimate, preview_cloud],
            condition=IfCondition(LaunchConfiguration("pointcloud_preview")),
        )
    ])
    optional_full_cloud = LoadComposableNodes(
        target_container="/astra_camera_container",
        composable_node_descriptions=[full_cloud],
        condition=IfCondition(LaunchConfiguration("full_cloud")),
    )
    return LaunchDescription([
        DeclareLaunchArgument("enable_color", default_value="true"),
        DeclareLaunchArgument("color_width", default_value="640"),
        DeclareLaunchArgument("color_height", default_value="480"),
        DeclareLaunchArgument("color_fps", default_value="30"),
        DeclareLaunchArgument("color_publish_stride", default_value="1"),
        DeclareLaunchArgument("depth_align", default_value="false"),
        DeclareLaunchArgument("color_depth_sync", default_value="false"),
        DeclareLaunchArgument("publish_previews", default_value="true"),
        DeclareLaunchArgument("publish_rgb_preview", default_value="false",
                              description="Publish a throttled JPEG RGB preview for the navigation display."),
        DeclareLaunchArgument("rgb_preview_hz", default_value="5.0"),
        DeclareLaunchArgument("publish_depth_preview", default_value="false",
                              description="Publish a throttled compressed-depth branch for desktop 3D mapping."),
        DeclareLaunchArgument("depth_preview_hz", default_value="5.0"),
        DeclareLaunchArgument("depth_width", default_value="640"),
        DeclareLaunchArgument("depth_height", default_value="480"),
        DeclareLaunchArgument("depth_fps", default_value="30"),
        DeclareLaunchArgument("depth_publish_stride", default_value="1"),
        DeclareLaunchArgument("full_cloud", default_value="false",
                              description="Also publish the original 640x480 XYZ cloud."),
        DeclareLaunchArgument("pointcloud_preview", default_value="true",
                              description="Publish decimated geometry for depth navigation and mapping."),
        DeclareLaunchArgument("pointcloud_decimation", default_value="8",
                              description="Nearest-neighbor depth preview stride in both axes."),
        DeclareLaunchArgument("pointcloud_topic", default_value="/camera/preview/depth/points"),
        DeclareLaunchArgument("jpeg_quality", default_value="75",
                              description="JPEG quality for the RGB preview, applied at startup."),
        container, compress_color, compress_depth, throttle_live_rgb, compress_live_rgb,
        throttle_hd_depth, compress_hd_depth,
        optional_full_cloud, delayed_preview,
    ])
