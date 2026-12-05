using System;
using System.IO;
using System.Runtime.InteropServices;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Input;
using Terraria;
using Terraria.ModLoader;

namespace MacIME;

public class MacIMEMod : Mod { }

/// <summary>
/// macOS 输入法闸门：只操作 FNA 自己的文本输入开关，不切换、不修改你的输入法。
///
/// 机制（SDL 2.28.2 / src/video/cocoa/SDL_cocoakeyboard.m）：
///   SDL_StartTextInput → Cocoa_StartTextInput 造 SDLTranslatorResponder 抢 first responder，
///                        之后按键先交给输入法，游戏收不到 keyDown → WASD 被吃
///   SDL_StopTextInput  → 把 responder 摘掉，按键回到 SDL 的 view → 游戏正常收键
///
/// 判定"是否在打字"用游戏自己的信号 PlayerInput.WritingText：
///   tML 的 UIInputTextField.DrawSelf() 里就是 WritingText = true; Main.instance.HandleIME();
///   聊天/告示牌/箱子改名/菜单里的角色名·世界名·搜索框都落在这个标志上。
///
/// 关键细节：WritingText 在 Draw 阶段被置真、Update 阶段被清掉，单看某一帧会看到它高频翻转。
/// 所以 Update 和 Draw 两个阶段都采样，并给 400ms 粘滞、150ms 冷却——否则 Start/Stop 会每帧反复横跳，
/// responder 拆了又装，反而更打不进字（上一版就是这么翻车的，日志里 10 秒 341 次）。
/// </summary>
public class ImeGate : ModSystem
{
    private static bool forceTyping;      // 隐藏兜底：F8，手动锁/解锁
    private static bool hinted;
    private static bool ready;
    private static DateTime lastTypingAt = DateTime.MinValue;   // 最近一次"在打字"的时刻
    private static DateTime lastActAt = DateTime.MinValue;      // 最近一次真正动开关的时刻
    private static DateTime lastBeat = DateTime.MinValue;
    private static int starts, stops;
    private static int cursorFixes;
    private static int clickFixes;
    private static bool prevClicking;
    private static DateTime lastForceAt = DateTime.MinValue;
    private static string logFile;

    public override void Load()
    {
        if (!RuntimeInformation.IsOSPlatform(OSPlatform.OSX)) return;
        On_Main.Update += HookUpdate;
        On_Main.Draw += HookDraw;
        Log("已挂上 Main.Update + Main.Draw 钩子（菜单与游戏内都生效）");
    }

    public override void Unload()
    {
        if (!RuntimeInformation.IsOSPlatform(OSPlatform.OSX)) return;
        On_Main.Update -= HookUpdate;
        On_Main.Draw -= HookDraw;
        forceTyping = false;
        Log("已卸载钩子");
    }

    private static void HookUpdate(On_Main.orig_Update orig, Main self, GameTime gameTime)
    {
        orig(self, gameTime);   // 先让游戏更新完，本帧状态才是最新的
        Tick();
    }

    private static void HookDraw(On_Main.orig_Draw orig, Main self, GameTime gameTime)
    {
        orig(self, gameTime);
        // 到这一步，UI 的 DrawSelf 已经把 WritingText 置真了，这一刻的采样才是准的
        Tick();
    }

    private static void Tick()
    {
        if (Main.dedServ || Main.instance == null) return;

        if (!ready)
        {
            ready = true;
            Log($"闸门就绪 · 首帧 IsTextInputActive={State()} · gameMenu={Main.gameMenu}");
        }

        if (Pressed(Keys.F8))
        {
            forceTyping = !forceTyping;
            Say(forceTyping ? "[MacIME] 已锁定输入（F8 解锁）" : "[MacIME] 已回到按键直通");
            Log($"F8 → forceTyping={forceTyping}");
        }

        Sample();

        // 双光标清理：泰拉自己画光标（IsMouseVisible=false 是它的正常态）。
        if (Main.instance.IsActive && Main.instance.IsMouseVisible)
        {
            Main.instance.IsMouseVisible = false;
            cursorFixes++;
            ReapplyCursor();
            if (cursorFixes <= 10 || cursorFixes % 50 == 0)
                Log($"强制隐藏系统光标（累计 {cursorFixes} 次 · 菜单={Main.gameMenu} 文本态={IsActive()}）");
        }

        // 点击会把 SDL 的"已隐藏"状态顶掉，而 SDL_ShowCursor(0) 在它自认为已隐藏时是空操作，
        // 所以这里在按下的那一帧强制走一遍 1→0，让驱动真的重新隐藏一次。
        bool clicking = Main.mouseLeft || Main.mouseRight;
        if (clicking && !prevClicking)
        {
            ForceHideCursor();
            clickFixes++;
            if (clickFixes <= 5) Log($"点击后重隐藏光标（第 {clickFixes} 次）");
        }
        prevClicking = clicking;

        // 兜底：每 0.25 秒强制重隐藏一次。有些冒出并不是点击触发的（鼠标移动、窗口服务器那侧
        // 顶出来的），只能靠这个把"看得见的时间"压到 1/4 秒以内。
        if (Main.instance.IsActive && !Main.instance.IsMouseVisible
            && (DateTime.UtcNow - lastForceAt).TotalMilliseconds > 250)
        {
            lastForceAt = DateTime.UtcNow;
            ForceHideCursor();
        }

        if (!hinted && !Main.gameMenu)
        {
            hinted = true;
            Say("[MacIME] 输入法闸门生效：游戏中按键直通，聊天/输入框自动可打中文。");
            Log("已进入世界，提示已显示");
        }

        bool want = Wanted();
        bool active = IsActive();

        if (want != active && (DateTime.UtcNow - lastActAt).TotalMilliseconds > 150)
        {
            try
            {
                if (want)
                {
                    TextInputEXT.StartTextInput();
                    starts++;
                    Log($"挂回文本输入 → {State()}（{Why()}）");
                }
                else
                {
                    TextInputEXT.StopTextInput();
                    stops++;
                    Log($"摘除文本输入 → {State()}（{Why()}）");
                }
                lastActAt = DateTime.UtcNow;
                ReapplyCursor();   // 抢第一响应者会让系统光标冒出来，切完立刻按回去
            }
            catch (Exception e)
            {
                lastActAt = DateTime.UtcNow;
                Log("切换失败: " + e.GetType().Name + ": " + e.Message);
            }
            return;
        }

        if ((DateTime.UtcNow - lastBeat).TotalSeconds >= 10)
        {
            lastBeat = DateTime.UtcNow;
            Log($"心跳 · 菜单={Main.gameMenu} menuMode={Main.menuMode} 聚焦={Main.instance.IsActive} " +
                $"文本态={active} 判定={want}({Why()}) 挂回={starts} 摘除={stops} " +
                $"writing={(DateTime.UtcNow - lastTypingAt).TotalMilliseconds < 400} " +
                $"chat={Main.drawingPlayerChat} sign={Main.editSign} chest={Main.editChest} " +
                $"blockInput={Main.blockInput} taker={(Main.CurrentInputTextTakerOverride != null)} " +
                $"mouseVisible={Main.instance.IsMouseVisible} 光标修正={cursorFixes} 点击修正={clickFixes}");
        }
    }

    /// <summary>Update / Draw 两个阶段都采一次样：WritingText 只活在 Draw 阶段。</summary>
    private static void Sample()
    {
        if (Terraria.GameInput.PlayerInput.WritingText
            || Main.drawingPlayerChat
            || Main.editSign
            || Main.editChest
            || Main.CurrentInputTextTakerOverride != null
            || Main.blockInput)
        {
            lastTypingAt = DateTime.UtcNow;
        }
    }

    /// <summary>要不要让游戏接收文本输入。400ms 粘滞用来抹平 WritingText 每帧翻转。</summary>
    private static bool Wanted()
    {
        if (!Main.instance.IsActive) return false;                    // 窗口不在前台就不占着输入法
        if (forceTyping) return true;
        return (DateTime.UtcNow - lastTypingAt).TotalMilliseconds < 400;
    }

    private static bool IsActive()
    {
        try { return TextInputEXT.IsTextInputActive(); }
        catch { return false; }
    }

    private static string State() => IsActive() ? "true" : "false";

    private static string Why()
    {
        if (forceTyping) return "F8 锁定";
        if (Terraria.GameInput.PlayerInput.WritingText) return "WritingText";
        if (Main.drawingPlayerChat) return "聊天";
        if (Main.editSign) return "告示牌";
        if (Main.editChest) return "箱子改名";
        if (Main.CurrentInputTextTakerOverride != null) return "搜索框/模组输入框";
        if (Main.blockInput) return "UI 吃文本";
        return "不在打字";
    }

    // ── 系统光标 ─────────────────────────────────────────────────────
    // 泰拉自己画光标；系统光标一旦被顶起来（输入框抢第一响应者、点窗口边框等），
    // FNA 因为"我记得已经隐藏了"不会再下发，于是两只光标同时出现。
    // 这里绕过缓存，直接把游戏想要的状态硬下发一次：dlopen 已加载的 libSDL2 → SDL_ShowCursor。
    [DllImport("libSystem.B.dylib", EntryPoint = "dlopen")] private static extern IntPtr dlopen(string path, int mode);
    [DllImport("libSystem.B.dylib", EntryPoint = "dlsym")] private static extern IntPtr dlsym(IntPtr handle, string symbol);

    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    private delegate int ShowCursorFn(int toggle);

    private static ShowCursorFn showCursor;
    private static bool cursorBroken;

    private static void EnsureCursorFn()
    {
        if (showCursor != null || cursorBroken) return;
        string baseDir = AppContext.BaseDirectory ?? "";
        string[] candidates = {
            "libSDL2-2.0.0.dylib",                                        // 已加载时按 leaf name 命中
            Path.Combine(baseDir, "Libraries/Native/OSX/libSDL2-2.0.0.dylib"),
            Path.Combine(Path.GetDirectoryName(typeof(Main).Assembly.Location) ?? "", "Libraries/Native/OSX/libSDL2-2.0.0.dylib"),
        };
        foreach (string path in candidates)
        {
            if (string.IsNullOrEmpty(path)) continue;
            IntPtr handle = dlopen(path, 2 /*RTLD_NOW*/);
            if (handle == IntPtr.Zero) continue;
            IntPtr sym = dlsym(handle, "SDL_ShowCursor");
            if (sym == IntPtr.Zero) continue;
            showCursor = Marshal.GetDelegateForFunctionPointer<ShowCursorFn>(sym);
            Log("光标接口就绪: " + path);
            return;
        }
        cursorBroken = true;
        Log("找不到 libSDL2 的 SDL_ShowCursor，光标只走 IsMouseVisible 兜底");
    }

    private static void ReapplyCursor()
    {
        if (Main.instance == null) return;
        EnsureCursorFn();
        if (showCursor == null) return;
        try { showCursor(Main.instance.IsMouseVisible ? 1 : 0); }
        catch (Exception e) { cursorBroken = true; Log("SDL_ShowCursor 调用失败: " + e.GetType().Name); }
    }

    /// <summary>
    /// 强制让驱动真的重新隐藏一次：SDL 的 SDL_ShowCursor(0) 在它自认为已隐藏时直接 return，
    /// 而点击/焦点变化会把 macOS 的系统光标顶出来，导致"两只光标"。先翻成 1 再翻回 0。
    /// </summary>
    private static void ForceHideCursor()
    {
        if (Main.instance == null) return;
        EnsureCursorFn();
        if (showCursor == null) return;
        try
        {
            showCursor(1);
            if (!Main.instance.IsMouseVisible) showCursor(0);
        }
        catch (Exception e) { cursorBroken = true; Log("SDL_ShowCursor 强制调用失败: " + e.GetType().Name); }
    }

    private static void Say(string message)    {
        try { Main.NewText(message, (byte)150, (byte)220, (byte)255); } catch { }
    }

    private static bool Pressed(Keys key) =>
        Main.keyState.IsKeyDown(key) && !Main.oldKeyState.IsKeyDown(key);

    private static void Log(string message)
    {
        try
        {
            if (logFile == null) logFile = Path.Combine(Main.SavePath, "MacIME.log");
            if (!File.Exists(logFile))
                File.WriteAllText(logFile, $"=== MacIME v2.4 {DateTime.Now:yyyy-MM-dd HH:mm:ss} 会话开始 ===\n");
            File.AppendAllText(logFile, $"[{DateTime.Now:HH:mm:ss.fff}] {message}\n");
        }
        catch { }
    }
}
