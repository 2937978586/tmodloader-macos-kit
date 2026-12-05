# tModLoader macOS 畅玩套件

让 tModLoader 在 macOS 上像原生游戏一样跑：**真正的 .app 封装**、**中文输入法不再吃按键**、**系统光标不再和游戏光标叠在一起**、**启动即全屏并触发游戏模式**。

> 实测环境：macOS 26.6.2 / Apple M1 Pro / tModLoader 1.4.4.9 preview `2026.11.2.1`（GoG 分发版）/ FNA 23.10 / SDL 2.28.2
> 2026.10.2.3 与 2026.11.2.1 两个版本均验证通过。

**面向的场景**：MacBook（Apple Silicon）上把 tModLoader 玩顺，并且把**灾厄（Calamity）**这套依赖链完整开起来 —— 包括装模组、开灾厄、开附属、排依赖（[07](docs/07-在-Mac-上装模组与开启灾厄.md)）。

---

## 声明

- 本项目**不包含、不分发**任何《泰拉瑞亚》游戏本体、资源或模组文件，只提供**代码与思路**。
- 技术方案**不依赖 Steam 创意工坊**，因此同样适用于 GOG 等非 Steam 渠道的合法副本；Steam 用户当然也能用，只是少一步手动装模组。
- 请通过 **Steam / GOG 官方渠道**购买《泰拉瑞亚》并使用官方 tModLoader。**支持正版。**
- 仓库里的图标、截图一律不复用游戏资源；泰拉的图标版权归 Re-Logic，需要的话请从你自己的安装里取。

---

## 它解决什么问题

| 你在 mac 上遇到的现象 | 原因 | 本项目的处理 |
|---|---|---|
| 开着中文输入法，WASD 走不动，屏幕上一直弹候选词 | SDL 的文本输入开着时，按键被 `SDLTranslatorResponder` 抢走，游戏收不到 `keyDown` | 用游戏自己的 `PlayerInput.WritingText` 当信号，游戏态摘掉 responder、要打字时挂回（[原理](docs/03-中文输入法.md)） |
| Dock 里显示成 `dotnet`，**游戏模式（Game Mode）永远不出现** | 桌面上那个 `.app` 只是个壳，真正跑的是裸 `dotnet` 进程，没有 bundle 身份 | 把 arm64 `dotnet` 搬进 bundle 并 `exec` 进去，进程就长在 `.app` 里（[做法](docs/02-封装成-app.md)） |
| 鼠标移动后出现**两个光标**（mac 的箭头 + 泰拉的） | `SDL_ShowCursor(0)` 在它自认为"已隐藏"时是空操作，系统光标被点击顶出来后收不回去 | 点击那一帧强制 `1 → 0` 走一遍驱动，另有 0.25 秒兜底（[细节](docs/04-双光标.md)） |
| 每次都要手动全屏，全屏了也没见游戏模式 | 缺少 `LSApplicationCategoryType` + `Fullscreen` 配置 | Info.plist 补游戏分类、`config.json` 开 `Fullscreen`（[说明](docs/05-全屏与游戏模式.md)） |
| 更新 tML 后客户端弹 `Fatal Error` 直接起不来 | 官方 2026.11 起的包里 `libFNA3D` 缺 `LC_RPATH` | 补 `@loader_path` 并重签（[流程](docs/06-更新与排障.md)） |

---

## 快速开始

前提：你已经有一份能跑的 tModLoader（Steam 或 GoG 版都行），默认装在 `~/Applications/tModLoader`。

```bash
git clone https://github.com/2937978586/tmodloader-macos-kit.git
cd tmodloader-macos-kit

# 1) 把这个 mod 源码放进 tModLoader 的 ModSources，并编译
./scripts/build-mod.sh

# 2) 封装成 .app（会编译启动器、写入 Info.plist、ad-hoc 签名）
./launcher/build-app.sh

# 3) 打开
open ~/Applications/tModLoader.app
```

三步之后：Dock 里是 `Terraria-Modded` + 树图标，启动即全屏，中文输入法只在真正需要打字的输入框里生效。

验收（会打印 bundle 身份、全屏状态、闸门日志）：

```bash
./scripts/check-env.sh
```

---

## 目录结构

```
.
├── launcher/                 # .app 封装
│   ├── launcher.m            #   原生 arm64 启动器（exec 进 bundle 内的 dotnet）
│   ├── Info.plist.template   #   Info.plist 模板（游戏分类 / 高分辨率 / 单实例）
│   └── build-app.sh          #   一键组装 + 签名
├── mod/                      # Mac IME Fix 模组（客户端专用）
│   ├── MacIME.cs             #   输入法闸门 + 双光标修复
│   ├── build.txt
│   └── MacIME.csproj
├── scripts/
│   ├── build-mod.sh          #   用 tML CLI 编译模组到 Mods/
│   ├── patch-native-rpath.sh #   修复新版包的 LC_RPATH 缺陷
│   └── check-env.sh          #   验收：身份 / 全屏 / 日志
├── promo/
│   ├── make_video.py         #   抖音竖屏介绍视频的程序化生成脚本
│   └── poster.jpg            #   视频封面
├── docs/
│   ├── 01-为什么需要它.md
│   ├── 02-封装成-app.md
│   ├── 03-中文输入法.md
│   ├── 04-双光标.md
│   ├── 05-全屏与游戏模式.md
│   ├── 06-更新与排障.md
│   ├── 07-在-Mac-上装模组与开启灾厄.md
│   └── 08-证据记录.md        #   所有结论的实测输出，方便你复核
└── CHANGELOG.md
```

---

## 原理速览（完整版见 docs/）

**1. 输入法不是"抢焦点"，是 SDL 的 responder 抢按键**

SDL 2.28.2 `src/video/cocoa/SDL_cocoakeyboard.m`：

```
Cocoa_StartTextInput()   造一个 SDLTranslatorResponder，addSubview 到窗口，makeFirstResponder
Cocoa_StopTextInput()    removeFromSuperview 并置空
Cocoa_HandleKeyEvent()   按键只有到了 SDL 的 view，才 SDL_SendKeyboardKey()
```

文本输入一开，按键先被 responder 接走 → 游戏永远收不到 `keyDown`。所以正确的开关是 `TextInputEXT.StartTextInput/StopTextInput`，而不是去改系统输入源。

**2. "是否在打字"必须问游戏自己**

tModLoader 的 `UIInputTextField.DrawSelf()` 第一行就是：

```csharp
GameInput.PlayerInput.WritingText = true;
Main.instance.HandleIME();
```

聊天、告示牌、箱子改名、菜单里的角色名/世界名/搜索框，全都落在这个标志上。别用 `Main.menuMode == 888` 这类页面编号去猜——那是"选择玩家"页，会误判。

**3. 这个标志每帧翻转，必须做粘滞**

`WritingText` 只在 Draw 阶段置真、Update 阶段被清。单点采样会看到它高频翻转，直接 Start/Stop 会变成每帧反复横跳（实测 10 秒 341 次），responder 拆了又装，反而更打不进字。本项目在 Update 与 Draw 两个阶段都采样，并加 400ms 粘滞 + 150ms 冷却。

**4. `.app` 身份决定游戏模式**

macOS 认游戏看的是"可执行文件在 bundle 里 + 声明了游戏分类"。裸 `dotnet` 进程没有 bundle，所以：

```
$ lsappinfo info -only bundlepath <游戏pid>
"LSBundlePath"="/Users/xxx/.dotnet/dotnet"      ← 改之前，游戏模式永不触发
"LSBundlePath"="/Users/xxx/Applications/tModLoader.app"   ← 改之后
```

---

## 已知限制

- 遮挡即卡住：FNA 在 macOS 上遇到窗口被完全盖住时，OpenGL 的 swap 会阻塞，表现为"永远停在加载画面、日志不再推进"。窗口在前台就正常，这是 FNA 既有的问题，与本项目无关。
- 极少数自绘输入框不认 `WritingText`，模组内置了 `F8` 手动锁定兜底。
- 只处理 macOS；Windows/Linux 不需要这些改动。
- 不修改游戏本体文件，不改系统输入法设置，不向游戏注入 dylib（早期方案注入过一个会强切输入源的 dylib，已废弃，原因见 [01](docs/01-为什么需要它.md)）。

---

## 兼容性与复现

- tModLoader：1.4.4.x（preview/stable 均可）。模组源码针对 1.4.4 的 API 编写，换大版本需要跟着改钩子。
- .NET：8.0（`tModLoader.runtimeconfig.json` 要求的版本；启动器优先用 `~/.dotnet` 下的原生 arm64 运行时，避免被 Rosetta 拉成 x86_64）。
- 编译启动器时若你的 Command Line Tools 是 macOS 27 SDK，链接会报 `tapi error: malformed file`（`arm64e.x1` 新架构），`build-app.sh` 会自动回退到机器上其它可用 SDK。

## 宣传视频

<p align="center"><img src="promo/poster.jpg" width="360" alt="介绍视频封面"></p>

抖音竖屏版（1080×1920 / 30fps / 72s）由 [`promo/make_video.py`](promo/make_video.py) 程序化生成：画面全部用 PIL 绘制（渐变背景 + 樱花瓣 + 伪二次元小人 + 图解 + 终端样式），配音走 macOS 自带的 `say`，BGM 用 numpy 合成。

```bash
pip install pillow numpy qrcode
OUT_DIR=./build python3 promo/make_video.py     # 产出 build/tml-promo/tmodloader-macos-kit.mp4
```

> 音色名必须写全：`"Flo (中文（中国大陆）)"`。只写 `Flo` 会回退成英文音色，中文念不出来（会得到一个 0.8 秒的空音频）。

## 许可

MIT，见 [LICENSE](LICENSE)。泰拉的图标、内容资源版权归 Re-Logic 所有，本仓库不包含任何游戏资源。
