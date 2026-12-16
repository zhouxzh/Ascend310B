# 验证与限制

## R550 的验证范围

[树莓派 5 调试记录](11-r550-raspberry-pi-5-validation.md)覆盖底盘反馈、建图、Nav2 动作超时与单目标探索取消。香橙派 AIpro 8T 已通过[软件安装、消息收发与 11 包编译检查](12-aipro-8t-ros2-install-and-build.md)。[8T 接车实测](13-r550-aipro-8t-motion-validation.md)确认雷达、实时建图、前进与原地左转。单次直行 50 cm 未通过，定角转向、倒车和实车导航仍待按[迁移计划](10-r550-aipro-8t-migration-plan.md)验收。未解决项见[问题台账](06-troubleshooting.md)。下文视觉模型的板端结果不能代替底盘实测。

## 本地可执行检查

在开发机上至少执行：

```bash
cd samples/case6
python3 -m py_compile app.py config.py vision/lane_detector.py vision/scene_classifier.py prepare_models.py
python3 prepare_models.py --onnx-only
```

如果本机缺少 `torch`、`torchvision`、`onnx`、OpenCV 或 Gradio，记录为本地环境限制，不要把它写成板端失败。

## 板端验收顺序

1. 记录板卡型号、8T/20T、CANN、驱动、Python 和 `npu-smi`。
2. 激活正确的 conda/CANN 环境，`import acl` 通过。
3. 确认 `models/om/<算力>/resnet18_scene.om` 的生成记录、大小和 SHA-256。
4. 启动 `python3 app.py`，记录实际后端。
5. 上传合成/匿名道路图，记录标注图、Top-1/Top-3、耗时和后端。
6. 记录一次 NPU 成功样本；如果没有成功，保留回退 CPU 日志。
7. 停止服务，确认端口释放和 ACL 资源释放。

## 证据分层

| 层 | 能证明什么 |
| --- | --- |
| `py_compile` | Python 语法可解析 |
| `--onnx-only` | PTH/ONNX 导出成功 |
| ATC | 指定 SoC 上 ONNX→OM 成功 |
| ACL smoke | OM 能在目标板加载并执行 |
| 页面 | Gradio 路由和静态展示可用 |
| 任务质量 | 需要经过训练和独立验证集，当前文档未建立 |
| 性能 | 需要固定输入、warmup、重复次数和统计方法 |

## 当前限制

- 缺少训练数据与质量评估协议；无训练权重时 CPU head 是随机分类器。
- `setup.sh` 要求使用 `ascend` 环境。
- 默认只监听 `127.0.0.1`。使用 `--host 0.0.0.0` 或 `--share` 前必须设置 `CASE6_PASSWORD`，登录账号为 `case6`。推荐使用 SSH 转发。
- ROI 实际为全宽矩形，不是透视梯形。
- NPU 失败会自动 CPU 回退；页面显示后端，但文档不能把回退写成 NPU 通过。
- `tests/` 中的合成输入和模拟故障检查不能证明分类准确率或摄像头可用性。
