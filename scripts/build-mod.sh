#!/bin/bash
# 编译 Mac IME Fix 模组到 tModLoader 的 Mods 目录
#
# 为什么用命令行编译：这个模组需要和你的 tModLoader 版本精确对齐，
# 而且它是源码而不是现成的 .tmod（GoG 版用不了创意工坊，源码编译最省事）。
#
# 用法：./scripts/build-mod.sh [--install-dir DIR] [--mod-name NAME]
set -uo pipefail

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
INSTALL_DIR="$HOME/Applications/tModLoader"
MOD_NAME="MacIME"

while [ $# -gt 0 ]; do
  case "$1" in
    --install-dir) INSTALL_DIR="${2:?}"; shift 2 ;;
    --mod-name)    MOD_NAME="${2:?}";    shift 2 ;;
    -h|--help)     sed -n '2,8p' "$0"; exit 0 ;;
    *) echo "未知参数：$1"; exit 2 ;;
  esac
done

say() { printf '\033[32m%s\033[0m\n' "$*"; }
warn() { printf '\033[33m%s\033[0m\n' "$*"; }
die() { printf '\033[31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

[ -f "$INSTALL_DIR/tModLoader.dll" ] || die "找不到 $INSTALL_DIR/tModLoader.dll"

# 存档目录：preview 与 stable 是两套，互不相通
SAVE="$HOME/Library/Application Support/Terraria/tModLoader-preview"
[ -d "$SAVE" ] || SAVE="$HOME/Library/Application Support/Terraria/tModLoader"
[ -d "$SAVE" ] || die "找不到存档目录（先启动一次 tModLoader 让它生成）"

# 运行时：优先原生 arm64（~/.dotnet），其次安装目录自带的
DOTNET="$HOME/.dotnet/dotnet"
DOTNET_ROOT_DIR="$HOME/.dotnet"
if [ ! -x "$DOTNET" ]; then
  DOTNET="$INSTALL_DIR/dotnet/dotnet"
  DOTNET_ROOT_DIR="$INSTALL_DIR/dotnet"
fi
[ -x "$DOTNET" ] || die "找不到可用的 dotnet"

if pgrep -f "tModLoader.dll" >/dev/null 2>&1; then
  die "游戏正在运行。先完全退出 tModLoader（编译会覆盖 Mods/$MOD_NAME.tmod）"
fi

SRC="$SAVE/ModSources/$MOD_NAME"
mkdir -p "$SRC"
cp -f "$REPO_DIR/mod/MacIME.cs" "$SRC/$MOD_NAME.cs"
cp -f "$REPO_DIR/mod/build.txt" "$SRC/build.txt"

# tML 的编译工程需要一个指向 tMLMod.targets 的 csproj，路径随安装位置变化，
# 所以这里按当前机器生成，而不是在仓库里写死。
cat > "$SRC/$MOD_NAME.csproj" <<EOF
<Project Sdk="Microsoft.NET.Sdk">
  <Import Project="$INSTALL_DIR/tMLMod.targets" />
  <PropertyGroup>
    <AssemblyName>$MOD_NAME</AssemblyName>
    <RootNamespace>$MOD_NAME</RootNamespace>
    <TargetFramework>net8.0</TargetFramework>
    <LangVersion>latest</LangVersion>
    <Nullable>disable</Nullable>
    <AllowUnsafeBlocks>true</AllowUnsafeBlocks>
    <EnableDefaultCompileItems>true</EnableDefaultCompileItems>
    <GenerateAssemblyInfo>false</GenerateAssemblyInfo>
  </PropertyGroup>
</Project>
EOF

echo "== 编译 $MOD_NAME =="
echo "  源码 : $SRC"
echo "  安装 : $INSTALL_DIR"

DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_ROOT="$DOTNET_ROOT_DIR" \
  "$DOTNET" "$INSTALL_DIR/tModLoader.dll" -build "$SRC" 2>&1 | tail -12

OUT="$SAVE/Mods/$MOD_NAME.tmod"
if [ -f "$OUT" ]; then
  say "✓ 产物：$OUT（$(ls -la "$OUT" | awk '{print $5}') 字节）"
  echo
  echo "模组列表里确认 $MOD_NAME 是启用状态；没看到就启动游戏 → 模组 → 勾选并重载。"
else
  die "没有产物，把上面的编译错误发出来"
fi
