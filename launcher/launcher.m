/*
 * tModLoader macOS 启动器
 *
 * 核心只有一件事：用 execv 把自己替换成 bundle 内的 Contents/MacOS/dotnet。
 *
 * 为什么必须这样：
 *   如果只是 fork 出子进程去跑外部的 ~/.dotnet/dotnet，那么真正持有 NSWindow 的进程
 *   是那个裸 dotnet —— 它没有 bundle 身份，lsappinfo 会显示
 *       LSBundlePath=/Users/xxx/.dotnet/dotnet
 *   于是 Dock 图标/名字不对，macOS 的「游戏模式」也永远不会触发。
 *   exec 之后，进程的可执行文件路径落在 .app 内部，NSBundle mainBundle 就是这个 .app。
 *
 * 安装目录的解析顺序：
 *   1. 环境变量 TML_ROOT
 *   2. Info.plist 里的 TMLInstallDir
 *   3. ~/Applications/tModLoader
 *
 * 不注入 dylib，不改游戏文件，不碰输入法设置。
 */
#import <AppKit/AppKit.h>
#include <mach-o/dyld.h>
#include <sys/stat.h>
#include <unistd.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>

static int is_file(const char *p) {
    struct stat st;
    return p && stat(p, &st) == 0 && S_ISREG(st.st_mode);
}

static void logline(NSString *path, NSString *fmt, ...) {
    FILE *f = fopen(path.UTF8String, "a");
    if (!f) return;
    va_list ap;
    va_start(ap, fmt);
    vfprintf(f, fmt.UTF8String, ap);
    va_end(ap);
    fputc('\n', f);
    fclose(f);
}

static void fail(NSString *msg) {
    fprintf(stderr, "tModLoader launcher: %s\n", msg.UTF8String);
    @autoreleasepool {
        [NSApplication sharedApplication];
        NSAlert *a = [[NSAlert alloc] init];
        a.messageText = @"tModLoader 启动失败";
        a.informativeText = msg;
        a.alertStyle = NSAlertStyleCritical;
        [a addButtonWithTitle:@"好"];
        [a runModal];
    }
}

int main(int argc, char *argv[]) {
    @autoreleasepool {
        NSString *home = NSHomeDirectory();

        /* 自己（启动器）所在目录 = <app>/Contents/MacOS */
        char exePath[4096];
        uint32_t sz = sizeof(exePath);
        if (_NSGetExecutablePath(exePath, &sz) != 0) {
            fail(@"无法定位启动器路径");
            return 1;
        }
        NSString *macosDir = [[NSString stringWithUTF8String:exePath] stringByDeletingLastPathComponent];

        /* 游戏安装目录 */
        NSString *root = nil;
        const char *envRoot = getenv("TML_ROOT");
        if (envRoot && envRoot[0]) {
            root = @(envRoot);
        } else {
            NSString *fromPlist = [[NSBundle mainBundle] objectForInfoDictionaryKey:@"TMLInstallDir"];
            if ([fromPlist isKindOfClass:[NSString class]] && fromPlist.length > 0) {
                root = [fromPlist stringByExpandingTildeInPath];
            } else {
                root = [home stringByAppendingPathComponent:@"Applications/tModLoader"];
            }
        }

        NSString *dll = [root stringByAppendingPathComponent:@"tModLoader.dll"];
        if (!is_file(dll.UTF8String)) {
            fail([NSString stringWithFormat:
                  @"找不到 tModLoader 安装目录：\n%@\n\n"
                  @"请确认该目录下有 tModLoader.dll，或用环境变量 TML_ROOT 指定，"
                  @"或在 Info.plist 里改 TMLInstallDir。", root]);
            return 1;
        }

        /* .NET 运行时：优先 bundle 内的 arm64 壳，其次 ~/.dotnet，最后交给 PATH */
        NSString *dotnet = nil;
        NSString *dotnetRoot = nil;
        NSString *bundled = [macosDir stringByAppendingPathComponent:@"dotnet"];
        NSString *userDotnet = [home stringByAppendingPathComponent:@".dotnet/dotnet"];

        if (is_file(bundled.UTF8String)) {
            dotnet = bundled;
            dotnetRoot = [home stringByAppendingPathComponent:@".dotnet"];
        } else if (is_file(userDotnet.UTF8String)) {
            dotnet = userDotnet;
            dotnetRoot = [home stringByAppendingPathComponent:@".dotnet"];
        } else {
            dotnet = @"dotnet";
        }

        /* 启动日志（跟着游戏日志放，方便排查） */
        NSString *logDir = [root stringByAppendingPathComponent:@"tModLoader-Logs"];
        [[NSFileManager defaultManager] createDirectoryAtPath:logDir
                                  withIntermediateDirectories:YES attributes:nil error:nil];
        NSString *log = [logDir stringByAppendingPathComponent:@"launch-app.log"];
        NSDateFormatter *df = [[NSDateFormatter alloc] init];
        df.dateFormat = @"yyyy-MM-dd HH:mm:ss";
        logline(log, @"=== %@ 启动 ===", [df stringFromDate:[NSDate date]]);
        logline(log, @"  安装目录: %@", root);
        logline(log, @"  运行时  : %@", dotnet);

        /* 参数：dotnet tModLoader.dll + 透传 */
        NSMutableArray<NSString *> *args = [NSMutableArray arrayWithObjects:dotnet, @"tModLoader.dll", nil];
        for (int i = 1; i < argc; i++) [args addObject:@(argv[i])];

        static char *cargs[128];
        NSUInteger n = MIN(args.count, 127u);
        for (NSUInteger i = 0; i < n; i++) cargs[i] = (char *)args[i].UTF8String;
        cargs[n] = NULL;

        if (chdir(root.UTF8String) != 0) {
            fail(@"无法切换到安装目录");
            return 1;
        }
        if (dotnetRoot) setenv("DOTNET_ROOT", dotnetRoot.UTF8String, 1);
        setenv("DOTNET_CLI_TELEMETRY_OPTOUT", "1", 1);
        /* 注意：不要设 DOTNET_ROLL_FORWARD=Disable。
           runtimeconfig 要 8.0.0，而用户目录里通常装的是 8.0.x 补丁版，
           禁掉 roll-forward 会直接 "You must install or update .NET" 起不来。 */

        execv(dotnet.UTF8String, cargs);
        fail([NSString stringWithFormat:@"启动 %@ 失败（%s）", dotnet, strerror(errno)]);
        return 127;
    }
}
