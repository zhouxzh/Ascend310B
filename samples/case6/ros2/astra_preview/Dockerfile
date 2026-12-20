FROM osrf/ros:humble-desktop@sha256:fb07245b32187d74350be25323d8ad2f8ca5c25c325759911a1eff2267a49c1e
ARG ROS_APT_MIRROR=https://mirrors.tuna.tsinghua.edu.cn/ros2/ubuntu
RUN sed -i -e "s|http://packages.ros.org/ros2/ubuntu|${ROS_APT_MIRROR}|" -e 's/^Types: deb deb-src/Types: deb/' /etc/apt/sources.list.d/ros2.sources \
    && apt-get update -o Acquire::Retries=2 \
    && apt-get install -y --no-install-recommends ros-humble-rmw-cyclonedds-cpp ros-humble-compressed-image-transport ros-humble-compressed-depth-image-transport \
       ros-humble-image-proc ros-humble-depth-image-proc ros-humble-topic-tools \
       ros-humble-octomap-server ros-humble-octomap-msgs \
    && rm -rf /var/lib/apt/lists/*
