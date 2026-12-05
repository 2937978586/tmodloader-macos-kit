# 07 · 在 Mac 上装模组、开启灾厄

> 本节只讲"怎么把合法的模组文件放到正确位置、怎么处理依赖"，**不提供任何下载源，也不分发任何模组或游戏文件**。模组请从作者发布页获取。

## 为什么不能像 Windows 那样点一下就好

tModLoader 的"模组浏览器"下载走的是 Steam 创意工坊接口。如果你的泰拉不是 Steam 渠道（例如 GOG、独立安装包），客户端会提示：

```
Steam Game Server failed to Init. Steam Workshop downloading on GoG is unavailable. Make sure Steam is installed
```

这句是**预期提示**，不代表坏了，只代表"在线下载这条路不通"。改用手动安装即可，其余功能不受影响。

## 手动安装一个模组

```bash
# 1) 从模组作者发布页拿到 .tmod 文件
# 2) 丢进 Mods 目录
cp ~/Downloads/XXX.tmod "$HOME/Library/Application Support/Terraria/tModLoader-preview/Mods/"

# 3) 启动游戏 → 模组 → 勾选 → 重载
```

`Mods/enabled.json` 是启用列表（JSON 数组，元素是模组**内部名**，不是文件名）。命令行改也行，但游戏运行时会回写，所以**游戏关着时改**。

## 灾厄（Calamity）在 mac 上怎么开

灾厄不是单个文件，是一套依赖链。顺序不重要（tML 会自己排），但**缺一个就起不来**。

实测可用的一套（2026.11 预览版 tML + 灾厄系）：

| 类别 | 模组 | 作用 |
|---|---|---|
| 核心 | `CalamityMod` | 灾厄本体 |
| 音乐 | `CalamityModMusic` | 灾厄 BGM（不装也能玩） |
| 汉化 | `CalamityCN` | 中文补丁，依赖 `ChineseLocalization` |
| 附属 | `CalamityEntropy`（虚空召唤）、`CatalystMod`、`CalamityOreNPC`、`ColoredCalRelics` | 各自需要本体；Entropy 还要 `InnoVault` |
| 前置库 | `InnoVault`、`Luminance`、`SilkyUIFramework`、`SerousCommonLib`、`StructureHelper`、`SubworldLibrary` | 上面那些模组的运行库 |

典型依赖关系（箭头表示"依赖"）：

```
CalamityEntropy ─→ InnoVault ─→ (基础库)
CalamityEntropy ─→ Luminance
CalamityMod     ─→ CatalystMod / CalamityOreNPC / ColoredCalRelics
ImproveGame     ─→ SilkyUIFramework, SerousCommonLib
MagicStorage    ─→ SerousCommonLib
```

装完后的自检（不用开图形界面）：

```bash
cd ~/Applications/tModLoader
./dotnet/dotnet tModLoader.dll -server 2>&1 | grep -E "Adding Content: Calamity|Fatal|Missing|depend"
```

看到 `Adding Content: Calamity Mod` 就说明依赖齐了、灾厄内容已经进游戏了。

## 三个高频坑

### 坑 1：文件夹名 = 模组内部名

从源码编译时，**产物名跟着文件夹走**。把源码解压成 `HEROsMod-1.4.4` 再编译，产出的是 `HEROsMod-1.4.4.tmod`，内部名也变成 `HEROsMod-1.4.4`，于是所有依赖它的地方都对不上。

```bash
# 正确做法：先改名
mv HEROsMod-1.4.4 HEROsMod
./scripts/build-mod.sh --mod-name HEROsMod   # 或用 tML CLI 直接 -build 该目录
```

### 坑 2：`enabled.json` 里留下已删除的条目

删了 `.tmod` 但没清 `enabled.json`，启动时报"找不到模组"，甚至卡在加载。清理：

```bash
python3 - "$HOME/Library/Application Support/Terraria/tModLoader-preview/Mods/enabled.json" <<'PY'
import json, os, sys
p = sys.argv[1]; mods_dir = os.path.dirname(p)
d = json.load(open(p))
keep = [m for m in d if os.path.exists(os.path.join(mods_dir, m + ".tmod"))]
if keep != d:
    json.dump(keep, open(p, "w"), ensure_ascii=False, indent=2)
    print("清掉", len(d) - len(keep), "条:", sorted(set(d) - set(keep)))
else:
    print("没有多余条目")
PY
```

### 坑 3：只发布了旧版本的 `.tmod`

有些模组的 GitHub release 还停在 1.4.3 时代，直接装到 1.4.4 会加载失败。判断方法：看 release 时间与 tML 小版本是否匹配。不匹配就**从源码编**（下一节）。

## 从源码编一个模组（以 HERO's Mod 为例）

适合：官方 release 只有老版本、或你想和本地 tML 版本严格对齐。

```bash
# 1) 拿源码（注意选对分支：很多模组用 1.4.4 / stable 分支）
curl -L -o /tmp/src.tar.gz \
  "https://github.com/JavidPack/HEROsMod/archive/refs/heads/1.4.4.tar.gz"
mkdir -p /tmp/mod && tar xzf /tmp/src.tar.gz -C /tmp/mod
mv /tmp/mod/HEROsMod-1.4.4 /tmp/mod/HEROsMod          # ← 坑 1：文件夹名要是模组名

# 2) 编译（用你本地的 tML，产物直接进 Mods/）
cd ~/Applications/tModLoader
DOTNET_ROOT="$HOME/.dotnet" ~/.dotnet/dotnet tModLoader.dll -build /tmp/mod/HEROsMod

# 3) 确认产物名正确
ls -la "$HOME/Library/Application Support/Terraria/tModLoader-preview/Mods/" | grep -i hero
```

源码可以留在 `ModSources/` 下，以后 tML 更新时重编即可。

## 更新 tML 之后

所有从源码编的模组都要**重编一次**（`.tmod` 是针对具体 tML 版本编译的）。现成的 `.tmod` 通常无需处理，除非它依赖的 API 变了。重编方式同上。
