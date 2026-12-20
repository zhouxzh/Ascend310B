FROM osrf/ros:humble-desktop
RUN sed -i -e 's|http://packages.ros.org/ros2/ubuntu|https://mirrors.tuna.tsinghua.edu.cn/ros2/ubuntu|' -e 's/^Types: deb deb-src/Types: deb/' /etc/apt/sources.list.d/ros2.sources \
    && apt-get update -o Acquire::Retries=2 \
    && apt-get install -y --no-install-recommends ros-humble-rmw-cyclonedds-cpp ros-humble-compressed-image-transport ros-humble-compressed-depth-image-transport \
       ros-humble-image-proc ros-humble-depth-image-proc ros-humble-topic-tools \
       ros-humble-octomap-server ros-humble-octomap-msgs \
    && rm -rf /var/lib/apt/lists/*
