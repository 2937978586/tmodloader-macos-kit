#!/bin/bash
# 修复 tModLoader 新版 macOS 原生库缺 LC_RPATH 导致的启动崩溃
#
# 现象（2026.11.x 起出现）：
#   客户端启动弹 "An unexpected error occurred during tML startup" 的 Fatal Error 窗口，
#   连 client.log 都不写；命令行跑能看到：
#       Library not loaded: @rpath/libSDL2-2.0.0.dylib
#       Referenced from: .../libFNA3D.0.dylib
#       Reason: no LC_RPATH's found
#
# 原因：官方包里的 libFNA3D.0.dylib 等用 @rpath 引用同目录的 libSDL2-2.0.0.dylib，
#       却没有写 LC_RPATH（旧版是带 @loader_path 的），dyld 无处解析。
#
# 修法：给这些库补一条 @loader_path，然后重签（改过的 Mach-O 原签名会失效）。
#
# 用法：./scripts/patch-native-rpath.sh [--install-dir DIR] [--dry-run]
set -uo pipefail

INSTALL_DIR="$HOME/Applications/tModLoader"
DRY=0

while [ $# -gt 0 ]; do
  case "$1" in
    --install-dir) INSTALL_DIR="${2:?}"; shift 2 ;;
    --dry-run)     DRY=1; shift ;;
    -h|--help)     sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "未知参数：$1"; exit 2 ;;
  esac
done

say() { printf '\033[32m%s\033[0m\n' "$*"; }
warn() { printf '\033[33m%s\033[0m\n' "$*"; }
die() { printf '\033[31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

NATIVE="$INSTALL_DIR/Libraries/Native/OSX"
[ -d "$NATIVE" ] || die "找不到 $NATIVE"

echo "== 检查原生库 =="
changed=0
for f in "$NATIVE"/*.dylib; do
  [ -f "$f" ] || continue
  name="$(basename "$f")"

  # 不依赖 @rpath 的库不用动
  otool -L "$f" 2>/dev/null | grep -q "@rpath" || { echo "  跳过（不依赖 @rpath）: $name"; continue; }

  if otool -l "$f" 2>/dev/null | grep -A2 LC_RPATH | grep -q "@loader_path"; then
    echo "  已就绪（有 @loader_path）: $name"
    continue
  fi

  if [ "$DRY" -eq 1 ]; then
    warn "  需要修复: $name（dry-run，未改动）"
    continue
  fi

  if install_name_tool -add_rpath @loader_path "$f" 2>/dev/null; then
    codesign --force --sign - --timestamp=none "$f" 2>/dev/null \
      || warn "  重签失败：$name（先备份后自行处理）"
    say "  ✓ 已补 @loader_path 并重签: $name"
    changed=$((changed + 1))
  else
    warn "  ! 补 rpath 失败: $name"
  fi
done

if [ "$DRY" -eq 0 ] && [ "$changed" -gt 0 ]; then
  BK="$HOME/Applications/tModLoader-backups/native-rpath-$(date +%Y%m%d-%H%M%S)"
  echo
  warn "注意：本次直接改动了 $changed 个库。建议按下面的方式留个备份（首次执行前备份最保险）："
  echo "  cp -a \"$NATIVE\" \"\$HOME/Applications/tModLoader-backups/native-\$(date +%Y%m%d-%H%M%S)\""
  echo
fi

echo
echo "== 校验 =="
for f in "$NATIVE/libFNA3D.0.dylib" "$NATIVE/libFAudio.0.dylib"; do
  [ -f "$f" ] || continue
  printf '  %-22s ' "$(basename "$f")"
  if otool -l "$f" | grep -A2 LC_RPATH | grep -q "@loader_path"; then echo "✓ @loader_path"; else echo "✗ 仍缺 rpath"; fi
done

echo
echo "改完直接启动游戏即可（不需要重装）。若仍报 Fatal Error，把 \`clang --version\` 与"
echo "\`ls $NATIVE\` 的输出发出来。"
