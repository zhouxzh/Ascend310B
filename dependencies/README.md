# Ascend 310B 统一 Python 环境与历史锁

当前入口为 `setup_ascend.sh`，基线为 `requirements-ascend.txt`，16 GB 板全新环境实际解析出的传递依赖固定在 `ascend-py39-cann80-20261220.constraints.txt`，逐案例审计由 `check_ascend_environment.py` 实现。

```bash
# 在开发板仓库根目录执行
bash dependencies/setup_ascend.sh --check
bash dependencies/setup_ascend.sh --repair
# 仅用于尚无 ascend 环境的首次创建
bash dependencies/setup_ascend.sh --create
# 查看系统依赖变更计划；确认后交互安装
bash dependencies/setup_ascend.sh --system-plan
bash dependencies/setup_ascend.sh --system-install
```

`--repair` 只补缺失分发包，输出版本差异、导入来源、系统依赖及 `pip check` 状态。新建基线固定 45 个直接依赖及 94 个传递依赖版本，厂商 wheel 指定来源和校验值。16 GB B4 板实际完成独立新建环境、切换及九案例复测，其他两板完成依赖补齐与复测，详见[三板环境审计](../docs/audits/20261220-unified-ascend-environment.md)。已有 Conda 环境中的差异不要通过混用各案例历史锁强制覆盖。

16 GB 板的旧环境目录保留在 `~/.conda/envs/ascend-legacy-20261220`，内部路径仍属于原来的 `ascend` 前缀。若需回滚，先停止使用环境的已识别服务并退出 Conda 环境，将新环境目录移至新的留存路径，再将旧环境目录恢复到原始 `~/.conda/envs/ascend`，重新激活后执行 `--check`。旧环境原始包清单及迁移记录保留在板端 `tmp/environment-audit/migration-20261220/`。

## 历史兼容组冻结记录

以下文件保留各 CANN 兼容组以前的 `ascend` 快照。

| 锁文件 | SoC / 算力 | CANN | NPU driver | 源快照 SHA-256 |
| --- | --- | --- | --- | --- |
| `ascend-py39-cann70.lock` | Ascend310B4 / 8T | 7.0.0 | 23.0.0 | `3354e353fef4c1552cd7c4f58f490036d1c7a85163ba4cb0a6b4ae5d05aaa763` |
| `ascend-py39-cann80.lock` | Ascend310B1 / 20T | 8.0.0 | 25.2.0 | `d5fb5facfa9031fb28a9c64c88a6c0b84d227cb9459b98929b2fa8b86f42c662` |

两份历史锁均为 Python 3.9.25、用户站点隔离的实测快照，保留其 CANN 兼容组和版本来源。CANN 系统自带的 `hccl`、`te`、`op_compile_tool` 等由板端软件管理。Case5 的 OM 推理使用 CANN 自带的 PyACL；统一清单中的 `aclruntime` 官方 wheel 保留供 Case3 的 AIS Bench 对照工具使用。不要将历史两套锁混装到当前案例环境。
