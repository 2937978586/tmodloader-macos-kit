# 02 · 把 tModLoader 封装成真正的 .app

## 先看症状：桌面上明明有 .app，游戏模式却不出现

原因不在"有没有 .app"，而在**真正持 NSWindow 的进程是不是这个 .app**。

判断方法（游戏运行时执行）：

```bash
PID=$(pgrep -f "tModLoader.dll" | head -1)
lsappinfo info -only name,bundlepath "$PID"
```

改之前：

```
"LSDisplayName"="dotnet"
"LSBundlePath"="/Users/xxx/.dotnet/dotnet"
```

这说明桌面上那个 `.app` 只是个壳，游戏进程是外部的裸 dotnet。于是：

- Dock 图标/名字不对
- **macOS 的游戏模式不会触发**（它认的是"bundle 在 .app 里的游戏"）

改之后：

```
"LSBundlePath"="/Users/xxx/Applications/tModLoader.app"
```

---

## 关键做法：exec，而不是 fork

两种常见写法对比：

| 写法 | 结果 |
|---|---|
| 启动器 fork 出子进程跑 `~/.dotnet/dotnet`，自己留着 NSApp 跑 runloop | ❌ 持有窗口的是子进程，bundle 身份在子进程那边丢了 |
| 启动器 `execv` 成 `bundle/Contents/MacOS/dotnet` | ✅ 进程可执行文件路径落在 .app 内，`NSBundle mainBundle` 认出这个 app |

所以 bundle 里必须有 dotnet 本体：

```
tModLoader.app/
└── Contents/
    ├── Info.plist
    ├── MacOS/
    │   ├── Terraria-Modded   ← 启动器（原生 arm64）
    │   ├── dotnet            ← ~/.dotnet/dotnet 的副本（arm64 壳）
    │   ├── host -> ~/.dotnet/host       ← 软链，避免复制几百 MB 运行时
    │   └── shared -> ~/.dotnet/shared
    └── Resources/AppIcon.icns
```

`host/` 和 `shared/` 必须是**同目录软链**：dotnet 的 muxer 会先在自己的目录里找 `host/fxr`，找不到才回退到 `DOTNET_ROOT`。

---

## 我给你的一键脚本

```bash
./launcher/build-app.sh                          # 默认 ~/Applications/tModLoader → ~/Applications/tModLoader.app
./launcher/build-app.sh --app ~/Applications/Terraria-Modded.app \
                        --app-name "Terraria-Modded" \
                        --icon /path/to/icon.icns
```

它做四件事：编译启动器 → 内置 dotnet 壳与软链 → 按模板生成 Info.plist → ad-hoc 签名。

启动器源码 [`launcher/launcher.m`](../launcher/launcher.m) 的要点：

1. 安装目录解析顺序：`TML_ROOT` 环境变量 → `Info.plist` 的 `TMLInstallDir` → `~/Applications/tModLoader`
2. 校验 `tModLoader.dll` 存在，否则弹原生对话框说明原因（而不是闪退）
3. `chdir` 到安装目录、设置 `DOTNET_ROOT`、`execv(dotnet, ["dotnet","tModLoader.dll", ...args])`

---

## Info.plist 里真正起作用的键

```xml
<key>LSApplicationCategoryType</key><string>public.app-category.games</string>  <!-- 游戏模式识别 -->
<key>NSHighResolutionCapable</key><true/>                                        <!-- Retina -->
<key>LSMultipleInstancesProhibited</key><true/>                                  <!-- 防双开 -->
<key>NSSupportsSuddenTermination</key><false/>                                   <!-- 不被系统静默收掉 -->
<key>NSPrincipalClass</key><string>NSApplication</string>                        <!-- 让 NSApp 正常 -->
<key>TMLInstallDir</key><string>…</string>                                       <!-- 启动器自用 -->
```

---

## 踩过的三个坑

### 坑 1：装的是 x86_64 的 dotnet

tModLoader 官方 zip 里自带的 `dotnet/` 常常是 **osx-x64**（跑在 Rosetta 上）。此时：

```bash
$ ~/Applications/tModLoader/dotnet/dotnet --info | head -5
Architecture: x64
RID:          osx-x64
```

用它的后果：进程被拉成 x86_64，`DYLD_INSERT_LIBRARIES` 等行为都按 x86 走，性能也更差。
做法：优先用 `~/.dotnet/dotnet`（官方安装器装的是 arm64），`file ~/.dotnet/dotnet` 应显示 `Mach-O 64-bit executable arm64`。

### 坑 2：照抄官方脚本的 `DOTNET_ROLL_FORWARD=Disable`

官方 `ScriptCaller.sh` 里有这一行，但它是配合"自带 8.0.0 runtime"的目录用的。
如果你用 `~/.dotnet`（里面通常是 8.0.31 / 8.0.34 这种补丁版），又禁掉 roll-forward，就会启动失败：

```
You must install or update .NET to run this application.
Framework: 'Microsoft.NETCore.App', version '8.0.0'
```

本项目的启动器**不设**这个变量。

### 坑 3：macOS 27 SDK 编译不了

```bash
$ clang -dynamiclib -framework AppKit launcher.m -o /tmp/x
ld: multiple errors: tapi error: malformed file
.../libobjc.A.tbd:4:54: error: unknown architecture
                  arm64e-macos, arm64e-maccatalyst, arm64e.x1-macos, ...
```

原因是 macOS 27 SDK 的 tbd 里声明了 `arm64e.x1` 新架构，而当前 `ld` 不认识。
`build-app.sh` 会自动枚举机器上可用的 `MacOSX*.sdk` 逐个重试（会跳过编不过的），也可以手动指定：

```bash
clang -fobjc-arc -framework AppKit -framework Foundation \
      -isysroot /Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk \
      launcher/launcher.m -o /tmp/launcher-test
```

---

## 验证清单

```bash
# 1) 进程身份
PID=$(pgrep -f "tModLoader.dll" | head -1)
lsappinfo info -only bundlepath "$PID"     # 必须是你那个 .app 的路径

# 2) Dock/名字
lsappinfo info -only name "$PID"           # 应显示 CFBundleDisplayName 或 app 名

# 3) 游戏模式
#    进游戏后把窗口切全屏（F11 / Alt+Enter），系统会在菜单栏右侧显示"游戏模式"
```

一键验收：`./scripts/check-env.sh`。
