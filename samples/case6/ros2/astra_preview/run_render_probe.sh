#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/humble/setup.bash
gcc -O2 -Wall -Wextra -shared -fPIC /viewer/measure_glx.c -o /tmp/measure_glx.so -ldl -pthread
exec env LD_PRELOAD=/tmp/measure_glx.so rviz2 -d /viewer/preview.rviz
