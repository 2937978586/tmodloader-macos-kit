# 变更记录

## 1.0.0 — 2026-12-05

首个公开版本，基于 tModLoader `2026.11.2.1` 与 `2026.10.2.3` 实测。

- `launcher/`：真正的 .app 封装（exec 进 bundle 内的 dotnet），补齐 `LSApplicationCategoryType`
  等 Info.plist 键；处理 arm64/x86_64 运行时选择与 `DOTNET_ROLL_FORWARD` 坑；自动回退可用 SDK。
- `mod/`：Mac IME Fix v2.4.0 —— 以 `PlayerInput.WritingText` 为信号开关 FNA 的文本输入，
  Update/Draw 双阶段采样 + 400ms 粘滞 + 150ms 冷却；同时修复"双光标"
  （强制 `SDL_ShowCursor(1)→(0)` 绕过短路，另有 0.25s 兜底）。
- `scripts/`：模组编译、原生库 rpath 修复、一键验收。
- `docs/`：原理、封装、输入法、双光标、全屏与游戏模式、更新与排障、装模组与开启灾厄、证据记录。
