#!/usr/bin/env python3
"""兼容原有的 20T 发布命令。"""
from publish_static_kv import main

if __name__ == "__main__":
    raise SystemExit(main(default_tier="20T"))
