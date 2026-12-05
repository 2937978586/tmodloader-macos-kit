#!/bin/bash
# 一键验收：确认封装身份、全屏、输入法闸门、光标修复、原生库 rpath 是否都正常
#
# 用法：./scripts/check-env.sh [--app /path/to/App.app] [--install-dir DIR]
set -uo pipefail

APP="$HOME/Applications/tModLoader.app"
INSTALL_DIR="$HOME/Applications/tModLoader"

while [ $# -gt 0 ]; do
  case "$1" in
    --app)         APP="${2:?}";         shift 2 ;;
    --install-dir) INSTALL_DIR="${2:?}"; shift 2 ;;
    -h|--help)     sed -n '2,6p' "$0"; exit 0 ;;
    *) echo "未知参数：$1"; exit 2 ;;
  esac
done

SAVE="$HOME/Library/Application Support/Terraria/tModLoader-preview"
[ -d "$SAVE" ] || SAVE="$HOME/Library/Application Support/Terraria/tModLoader"

ok()   { printf '  \033[32m✓\033[0m %s\n' "$*"; }
bad()  { printf '  \033[31m✗\033[0m %s\n' "$*"; }
info() { printf '  · %s\n' "$*"; }

echo "=== 1. .app 封装 ==="
if [ -d "$APP" ]; then
  ok "存在：$APP"
  codesign -v "$APP" 2>/dev/null && ok "签名有效" || bad "签名无效（重新跑 launcher/build-app.sh）"
  plutil -p "$APP/Contents/Info.plist" 2>/dev/null | grep -q "public.app-category.games" \
    && ok "游戏分类已声明（游戏模式依赖它）" || bad "Info.plist 缺 LSApplicationCategoryType"
  [ -f "$APP/Contents/MacOS/dotnet" ] && ok "bundle 内置 dotnet（进程才有 bundle 身份）" \
    || bad "bundle 内没有 dotnet，游戏会以裸进程运行"
else
  bad "没有 $APP"
fi

echo
echo "=== 2. 运行中的进程身份 ==="
PID="$(pgrep -f 'tModLoader.dll' | head -1)"
if [ -n "${PID:-}" ]; then
  BUNDLE="$(lsappinfo info -only bundlepath "$PID" 2>/dev/null | cut -d'"' -f4)"
  if [ "$BUNDLE" = "$APP" ]; then ok "LSBundlePath 指向 app：$BUNDLE"
  else bad "LSBundlePath = $BUNDLE（不是 $APP，游戏模式不会触发）"; fi
else
  info "游戏没在运行（启动后再跑本脚本才能验证）"
fi

echo
echo "=== 3. 全屏 ==="
if [ -f "$SAVE/config.json" ]; then
  FS=$(python3 -c "import json;print(json.load(open('$SAVE/config.json')).get('Fullscreen'))" 2>/dev/null)
  [ "$FS" = "True" ] && ok "config.json 里 Fullscreen=true" || info "Fullscreen=$FS（可在游戏里设置，或改成 true）"
fi
grep -o "Fullscreen: True" "$INSTALL_DIR/tModLoader-Logs/client.log" 2>/dev/null | head -1 \
  | grep -q True && ok "最近一次启动日志里出现过 Fullscreen: True" || info "启动日志里没看到全屏记录"

echo
echo "=== 4. 输入法闸门（Mac IME Fix） ==="
MT="$SAVE/Mods/MacIME.tmod"
[ -f "$MT" ] && ok "已安装：$MT（$(ls -la "$MT" | awk '{print $5}') 字节）" || bad "没装 MacIME.tmod（跑 scripts/build-mod.sh）"
if grep -q '"MacIME"' "$SAVE/Mods/enabled.json" 2>/dev/null; then ok "在启用列表里"; else bad "未启用（游戏内模组列表勾选）"; fi

LOG="$SAVE/MacIME.log"
if [ -f "$LOG" ]; then
  echo "  ── 日志摘要 ──"
  grep -E "闸门就绪|挂上 Main.Update|摘除文本输入|挂回文本输入|光标接口就绪" "$LOG" 2>/dev/null | tail -5 | sed 's/^/    /'
  STOPS=$(grep -c "摘除文本输入" "$LOG" 2>/dev/null || echo 0)
  STARTS=$(grep -c "挂回文本输入" "$LOG" 2>/dev/null || echo 0)
  if [ "$STOPS" -gt 60 ]; then bad "摘除 $STOPS 次 / 挂回 $STARTS 次 —— 疑似抖动，把日志发出来"
  else ok "状态切换 $STOPS 次摘除 / $STARTS 次挂回（不抖动）"; fi
  grep -q "光标接口就绪" "$LOG" && ok "光标修复接口已加载" || info "还没触发到光标修复（进游戏点一下就会触发）"
else
  info "还没有 MacIME.log（启动游戏并进一次世界再看）"
fi

echo
echo "=== 5. 原生库 rpath（新版包缺陷） ==="
NATIVE="$INSTALL_DIR/Libraries/Native/OSX"
for f in "$NATIVE"/libFNA3D.0.dylib "$NATIVE"/libFAudio.0.dylib; do
  [ -f "$f" ] || continue
  printf '  %-22s ' "$(basename "$f")"
  otool -l "$f" | grep -A2 LC_RPATH | grep -q "@loader_path" \
    && printf '\033[32m✓\033[0m @loader_path\n' \
    || printf '\033[31m✗\033[0m 缺 rpath（跑 scripts/patch-native-rpath.sh）\n'
done

echo
echo "=== 6. 日志位置 ==="
info "输入法/光标：$SAVE/MacIME.log"
info "游戏本体  ：$INSTALL_DIR/tModLoader-Logs/client.log"
info "启动器    ：$INSTALL_DIR/tModLoader-Logs/launch-app.log"
