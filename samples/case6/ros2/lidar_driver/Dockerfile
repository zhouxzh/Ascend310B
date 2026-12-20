FROM ros:humble-ros-base

# Build the vendor driver in an isolated ARM64 ROS environment.
RUN sed -i 's|http://ports.ubuntu.com/ubuntu-ports|http://repo.huaweicloud.com/ubuntu-ports|g' /etc/apt/sources.list \
    && if [ -f /etc/apt/sources.list.d/ros2.sources ]; then \
       sed -i -e 's|http://packages.ros.org/ros2/ubuntu|https://mirrors.tuna.tsinghua.edu.cn/ros2/ubuntu|' \
       -e 's/^Types: deb deb-src/Types: deb/' /etc/apt/sources.list.d/ros2.sources; fi \
    && apt-get update -o Acquire::Retries=2 \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       python3-colcon-common-extensions libpcl-dev libpcap-dev \
       ros-humble-pcl-conversions ros-humble-rmw-cyclonedds-cpp \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /ws
COPY src/ /ws/src/
ARG BUILD_JOBS=1
RUN bash -c 'source /opt/ros/humble/setup.bash && CMAKE_BUILD_PARALLEL_LEVEL="$BUILD_JOBS" MAKEFLAGS="-j$BUILD_JOBS" colcon build --packages-select lslidar_msgs --executor sequential --parallel-workers 1 --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF'
RUN bash -c 'source /opt/ros/humble/setup.bash && source install/setup.bash && CMAKE_BUILD_PARALLEL_LEVEL="$BUILD_JOBS" MAKEFLAGS="-j$BUILD_JOBS" colcon build --packages-select lslidar_driver --executor sequential --parallel-workers 1 --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF'
