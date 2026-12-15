#!/usr/bin/env bash
# 仅在本案例已解包 Ubuntu 22.04 ARM64 开发库时启用。
case5_native_env() {
  local root lib
  root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/outputs/native-deps-jammy/deps"
  lib="$root/usr/lib/aarch64-linux-gnu"
  [[ -f "$lib/pkgconfig/libsigrok.pc" ]] || return 0
  export PATH="$root/usr/bin:$PATH"
  export LD_LIBRARY_PATH="$lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  export LIBRARY_PATH="$lib${LIBRARY_PATH:+:$LIBRARY_PATH}"
  export C_INCLUDE_PATH="$root/usr/include${C_INCLUDE_PATH:+:$C_INCLUDE_PATH}"
  export PKG_CONFIG_PATH="$lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
  export PKG_CONFIG_SYSROOT_DIR="$root"
}
case5_native_env
unset -f case5_native_env
