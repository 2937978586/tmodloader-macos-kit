#!/bin/bash
# 把一份现成的 tModLoader 安装封装成真正的 .app
#
# 用法：
#   ./launcher/build-app.sh                       # 默认 ~/Applications/tModLoader → ~/Applications/tModLoader.app
#   ./launcher/build-app.sh --app ~/Applications/Terraria-Modded.app
#   ./launcher/build-app.sh --icon /path/to/icon.icns --app-name "Terraria-Modded"
#
# 依赖：Xcode Command Line Tools（clang）
set -uo pipefail

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
TPL="$REPO_DIR/launcher/Info.plist.template"
SRC="$REPO_DIR/launcher/launcher.m"

INSTALL_DIR="$HOME/Applications/tModLoader"
APP_PATH="$HOME/Applications/tModLoader.app"
APP_NAME="Terraria-Modded"
BUNDLE_ID="local.tmodloader.macos"
VERSION="1.0.0"
ICON=""

while [ $# -gt 0 ]; do
  case "$1" in
    --install-dir) INSTALL_DIR="${2:?}"; shift 2 ;;
    --app)         APP_PATH="${2:?}";    shift 2 ;;
    --app-name)    APP_NAME="${2:?}";    shift 2 ;;
    --bundle-id)   BUNDLE_ID="${2:?}";   shift 2 ;;
    --version)     VERSION="${2:?}";     shift 2 ;;
    --icon)        ICON="${2:?}";        shift 2 ;;
    -h|--help)     sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "未知参数：$1"; exit 2 ;;
  esac
done

say() { printf '\033[32m%s\033[0m\n' "$*"; }
warn() { printf '\033[33m%s\033[0m\n' "$*"; }
die() { printf '\033[31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

[ -f "$INSTALL_DIR/tModLoader.dll" ] || die "找不到 $INSTALL_DIR/tModLoader.dll（用 --install-dir 指定）"
command -v clang >/dev/null || die "没有 clang，请先装 Xcode Command Line Tools：xcode-select --install"

EXEC_NAME="tModLoader"
MACOS_DIR="$APP_PATH/Contents/MacOS"
RES_DIR="$APP_PATH/Contents/Resources"

# ── 1. 编译启动器 ────────────────────────────────────────────────
# macOS 27 的 CLT SDK 里 tbd 声明了新架构 arm64e.x1，老一点的 ld 解析不了，
# 会报 "tapi error: malformed file"。这里逐个 SDK 重试，直到编出一个能用的。
compile_launcher() {
  local out="$1"

  try_build() {
    local args=(-O2 -fobjc-arc -x objective-c -target arm64-apple-macos11.0 -framework AppKit -framework Foundation)
    [ -n "$1" ] && args+=(-isysroot "$1")
    clang "${args[@]}" "$SRC" -o "$out" 2>/dev/null
  }

  rm -f "$out"
  if try_build ""; then return 0; fi

  local sdks=()
  for base in /Library/Developer/CommandLineTools/SDKs \
              /Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs; do
    [ -d "$base" ] || continue
    while IFS= read -r d; do sdks+=("$d"); done < <(ls -d "$base"/MacOSX*.sdk 2>/dev/null | sort -rV)
  done

  for sdk in "${sdks[@]}"; do
    if try_build "$sdk"; then
      warn "默认 SDK 编译失败，已回退到 $(basename "$sdk")"
      return 0
    fi
  done
  die "启动器编译失败（试过 ${#sdks[@]} 个 SDK）。手动试一次看报错：clang -fobjc-arc -framework AppKit -framework Foundation $SRC -o /tmp/l"
}

echo "== 1/5 编译启动器 =="
mkdir -p "$MACOS_DIR" "$RES_DIR"
compile_launcher "$MACOS_DIR/$EXEC_NAME" || exit 1
chmod +x "$MACOS_DIR/$EXEC_NAME"
say "  ✓ $MACOS_DIR/$EXEC_NAME"
file "$MACOS_DIR/$EXEC_NAME" | grep -q arm64 || warn "  产物不是 arm64，请检查 Xcode 工具链"

# ── 2. 把 arm64 dotnet 壳搬进 bundle ─────────────────────────────
# 为什么要把 dotnet 复制进来：进程的可执行文件必须在 .app 内部，
# NSBundle mainBundle 才会认出这个 app（游戏模式/Dock 身份都依赖它）。
# host/ 与 shared/ 用软链指向 ~/.dotnet，避免复制几百 MB 运行时。
echo "== 2/5 内置 .NET 运行时壳 =="
USER_DOTNET="$HOME/.dotnet/dotnet"
if [ -f "$USER_DOTNET" ]; then
  cp -f "$USER_DOTNET" "$MACOS_DIR/dotnet"
  chmod +x "$MACOS_DIR/dotnet"
  for sub in host shared; do
    rm -rf "${MACOS_DIR:?}/$sub"
    ln -s "$HOME/.dotnet/$sub" "$MACOS_DIR/$sub"
  done
  say "  ✓ dotnet（arm64 壳）+ host/shared 软链"
else
  warn "  ! 没有 ~/.dotnet/dotnet，启动器会退回 PATH 上的 dotnet（不推荐：可能是 x86_64）"
fi

# ── 3. 图标（可选） ─────────────────────────────────────────────
echo "== 3/5 图标 =="
if [ -n "$ICON" ]; then
  [ -f "$ICON" ] || die "图标不存在：$ICON"
  cp -f "$ICON" "$RES_DIR/AppIcon.icns"
  ICON_VALUE="AppIcon.icns"
  say "  ✓ 使用 $ICON"
else
  ICON_VALUE=""
  warn "  ! 未指定 --icon（泰拉图标版权归 Re-Logic，不随本仓库分发）。可用游戏内的 .icns 自行指定"
fi

# ── 4. 写 Info.plist ───────────────────────────────────────────
echo "== 4/5 Info.plist =="
plist="$APP_PATH/Contents/Info.plist"
sed -e "s|__APP_NAME__|$APP_NAME|g" \
    -e "s|__EXEC_NAME__|$EXEC_NAME|g" \
    -e "s|__BUNDLE_ID__|$BUNDLE_ID|g" \
    -e "s|__VERSION__|$VERSION|g" \
    -e "s|__TML_DIR__|$INSTALL_DIR|g" \
    -e "s|__ICON__|$ICON_VALUE|g" \
    "$TPL" > "$plist"
plutil -lint "$plist" >/dev/null || die "Info.plist 格式错误"
say "  ✓ 写好了（LSApplicationCategoryType=games）"

# ── 5. 签名 ────────────────────────────────────────────────────
echo "== 5/5 ad-hoc 签名 =="
codesign --force --sign - --timestamp=none "$APP_PATH" 2>/dev/null || die "签名失败"
codesign -v "$APP_PATH" 2>/dev/null || die "验证签名失败"
say "  ✓ 签名有效"

echo
say "完成：$APP_PATH"
echo "  open \"$APP_PATH\"        # 启动"
echo "  ./scripts/check-env.sh   # 验收（bundle 身份 / 全屏 / 日志）"
echo
echo "提示：首次启动请保持窗口在前台。FNA 在 macOS 上遇到窗口被完全遮挡时"
echo "      OpenGL swap 会阻塞，表现是卡在加载画面（与封装无关）。"
