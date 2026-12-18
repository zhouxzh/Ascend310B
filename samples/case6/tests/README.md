# case6 测试

默认测试全部位于本目录，使用 `pytest` 从案例根目录统一运行，不需要实车、串口或 ROS 2：

```bash
cd ~/Ascend310B/samples/case6
python3 -B -m pytest -q tests
```

测试分两类：

- `test_*.py`：离线单元测试。覆盖视觉/模型准备入口、R550 驱动辅助模块、标定/诊断分析、原生导航配置以及 `mapping.save_grid` 导出。
- `test_room_observation.cpp`：当前 `explore_lite` 观测点选择器的 C++ 测试，由 `test_room_observation.py` 通过 `g++` 编译运行；没有编译器时该项跳过。

`hardware/` 下是手工运行的 ROS 2 驱动集成脚本，依赖已编译的 Humble 驱动工作空间和私有 PTY，不会被默认 pytest 收集：

```bash
cd ~/Ascend310B/samples/case6
python3 -B tests/hardware/r550_heading_pty.py
python3 -B tests/hardware/r550_latency_pty.py
```

若本机未下载 `samples/case6/datasets/case6-lane-demo-input.png`，`test_teaching_overlay.py` 中的课堂图测试会跳过；这不是失败。缺少 `cv2` 时相关视觉用例同样跳过，应在安装完整依赖的板端环境补跑。

旧的 `explore.py`、`tracking.py`、`trial.py`、`lite_room.py` 分段导航已被 `native_room.py` + Nav2 取代，不再作为当前回归测试入口。
