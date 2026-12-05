#!/usr/bin/env python3
# 生成本项目的抖音竖屏介绍视频（1080x1920 / 30fps）。
# 依赖：pip install pillow numpy qrcode；系统自带 ffmpeg 与 say（中文音色）。
# 用法：OUT_DIR=./build python3 promo/make_video.py
# 注意：音色名必须带语言后缀，例如 "Flo (中文（中国大陆）)"；只写 "Flo" 会回退成英文音色，
#      中文会念不出来（实测时长 0.8s 的"空音频"）。
# 生成「tModLoader macOS 畅玩套件」介绍视频（抖音竖屏 1080x1920）
# 画面全部用 PIL 程序化绘制：渐变背景 + 樱花瓣 + 伪二次元小人 + 图解 + 终端样式
import os, math, random, subprocess, textwrap, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import qrcode

W, H = 1080, 1920
FPS = 30
ROOT = os.environ.get("OUT_DIR", "/tmp/tml-promo")
FRAMES = os.path.join(ROOT, "frames")
AUDIO = os.path.join(ROOT, "audio")
REPO_URL = "https://github.com/2937978586/tmodloader-macos-kit"
GITEE_URL = "https://gitee.com/qq2937978586/tmodloader-macos-kit"
VOICE = "Flo (中文（中国大陆）)"

F_HIRA = "/System/Library/Fonts/Hiragino Sans GB.ttc"
F_HEI  = "/System/Library/Fonts/STHeiti Medium.ttc"

BG1 = (10, 14, 27)
BG2 = (28, 34, 62)
CYAN = (94, 225, 255)
PINK = (255, 123, 176)
YEL  = (255, 209, 102)
GREY = (150, 162, 190)
WHITE = (238, 244, 255)
RED  = (255, 92, 110)
GREEN = (110, 231, 168)

_fc = {}
def font(size, bold=False):
    key = (size, bold)
    if key not in _fc:
        _fc[key] = ImageFont.truetype(F_HEI if bold else F_HIRA, size, index=0)
    return _fc[key]

def ease(x):
    return 1 - (1 - max(0.0, min(1.0, x))) ** 3

def lerp(a, b, t):
    return a + (b - a) * t

def with_a(c, a):
    return (c[0], c[1], c[2], int(max(0, min(255, a))))

# ── 背景 ────────────────────────────────────────────────────────────
def make_bg():
    img = Image.new("RGB", (W, H), BG1)
    d = ImageDraw.Draw(img)
    for y in range(H):
        k = y / H
        d.line([(0, y), (W, y)], fill=(int(lerp(BG1[0], BG2[0], k)),
                                       int(lerp(BG1[1], BG2[1], k)),
                                       int(lerp(BG1[2], BG2[2], k))))
    # 光斑
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.ellipse([-300, -420, 700, 620], fill=(24, 70, 92))
    g.ellipse([500, 900, 1500, 1900], fill=(52, 26, 60))
    glow = glow.filter(ImageFilter.GaussianBlur(220))
    img = Image.blend(img, Image.blend(img, glow, 0.55), 0.5)
    # 细网格（走叠加层，alpha 才会真正混合）
    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for x in range(0, W, 60):
        gd.line([(x, 0), (x, H)], fill=(255, 255, 255, 12), width=1)
    for y in range(0, H, 60):
        gd.line([(0, y), (W, y)], fill=(255, 255, 255, 12), width=1)
    img = Image.alpha_composite(img.convert("RGBA"), grid).convert("RGB")
    return img

BG = make_bg()

PETALS = [(random.uniform(0, W), random.uniform(0, H),
           random.uniform(6, 16), random.uniform(0.25, 0.9),
           random.uniform(0, math.tau)) for _ in range(46)]

def draw_petals(d, t, alpha=1.0):
    for (x0, y0, r, sp, ph) in PETALS:
        x = (x0 + math.sin(t * 0.8 + ph) * 26) % (W + 60) - 30
        y = (y0 + t * 26 * sp) % (H + 60) - 30
        a = int(70 * alpha * (0.4 + 0.6 * sp))
        col = with_a(PINK, a)
        d.ellipse([x, y, x + r, y + r * 0.62], fill=col)

# ── 通用组件 ────────────────────────────────────────────────────────
def panel(img, box, radius=28, fill=(18, 24, 44, 225), outline=None, width=3, glow=None):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    if glow:
        g = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(g).rounded_rectangle(box, radius, fill=glow)
        img.alpha_composite(g.filter(ImageFilter.GaussianBlur(26)))
    d.rounded_rectangle(box, radius, fill=fill, outline=outline, width=width)
    img.alpha_composite(layer)

def text(d, xy, s, size=54, fill=WHITE, anchor="la", bold=False, alpha=255, spacing=10):
    f = font(size, bold)
    col = with_a(fill, alpha)
    if "\n" in s:
        d.multiline_text(xy, s, font=f, fill=col, anchor=anchor, spacing=spacing)
    else:
        d.text(xy, s, font=f, fill=col, anchor=anchor)

def title(d, y, s, size=92, fill=WHITE, alpha=255, accent=None):
    text(d, (W // 2, y), s, size=size, fill=fill, anchor="ma", bold=True, alpha=alpha)
    if accent:
        f = font(size, True)
        w = d.textlength(s, font=f)
        d.rounded_rectangle([W // 2 - w / 2, y + size + 14, W // 2 + w / 2, y + size + 24],
                            6, fill=with_a(accent, alpha))

def tag(d, xy, s, fill=CYAN, alpha=255, size=34):
    f = font(size)
    w = d.textlength(s, font=f)
    box = [xy[0], xy[1], xy[0] + w + 44, xy[1] + size + 26]
    d.rounded_rectangle(box, 16, fill=with_a((fill[0], fill[1], fill[2]), int(alpha * 0.16)),
                        outline=with_a(fill, int(alpha * 0.75)), width=2)
    text(d, (xy[0] + 22, xy[1] + 11), s, size=size, fill=fill, alpha=alpha)

def arrow(d, p1, p2, col=CYAN, w=5, alpha=255):
    d.line([p1, p2], fill=with_a(col, alpha), width=w)
    ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    L = 22
    for s in (+1, -1):
        d.line([p2, (p2[0] - L * math.cos(ang - s * 0.4), p2[1] - L * math.sin(ang - s * 0.4))],
               fill=with_a(col, alpha), width=w)

# ── 伪二次元小人 ─────────────────────────────────────────────────────
def mascot(img, cx, cy, s=1.0, t=0.0, mood="happy"):
    d = ImageDraw.Draw(img)
    cy += math.sin(t * 2.2) * 8 * s
    HR = 150 * s
    HAIR = (176, 158, 250)
    HAIR_D = (120, 104, 190)
    HAIR_L = (208, 194, 255)
    SKIN = (255, 227, 214)
    DRESS = (84, 212, 238)
    LINE = (58, 54, 96)

    # 双马尾（先画，压在头后面）
    for side in (-1, 1):
        bx = cx + side * HR * 1.28
        d.ellipse([bx - 56 * s, cy - 30 * s, bx + 56 * s, cy + 250 * s], fill=HAIR_D)
        d.ellipse([bx - 44 * s, cy - 20 * s, bx + 44 * s, cy + 210 * s], fill=HAIR)
        d.ellipse([bx - 22 * s, cy + 10 * s, bx + 10 * s, cy + 120 * s], fill=HAIR_L)

    # 身体 + 领口
    d.rounded_rectangle([cx - 100 * s, cy + HR * 0.66, cx + 100 * s, cy + HR * 0.66 + 220 * s],
                        48 * s, fill=DRESS)
    d.rounded_rectangle([cx - 34 * s, cy + HR * 0.56, cx + 34 * s, cy + HR * 0.74], 12 * s, fill=SKIN)
    d.polygon([(cx - 46 * s, cy + HR * 0.7), (cx, cy + HR * 0.86), (cx + 46 * s, cy + HR * 0.7)],
              fill=(240, 250, 255))

    # 头
    d.ellipse([cx - HR, cy - HR, cx + HR, cy + HR], fill=SKIN)
    d.ellipse([cx - HR, cy - HR, cx + HR, cy + HR], outline=LINE, width=max(1, int(3 * s)))

    # 刘海（尖角）
    fringe = [
        (cx - HR * 1.00, cy - HR * 0.05),
        (cx - HR * 0.92, cy - HR * 0.70),
        (cx - HR * 0.45, cy - HR * 1.02),
        (cx, cy - HR * 1.08),
        (cx + HR * 0.45, cy - HR * 1.02),
        (cx + HR * 0.92, cy - HR * 0.70),
        (cx + HR * 1.00, cy - HR * 0.05),
        (cx + HR * 0.62, cy - HR * 0.28),
        (cx + HR * 0.34, cy - HR * 0.02),
        (cx + HR * 0.06, cy - HR * 0.30),
        (cx - HR * 0.22, cy - HR * 0.02),
        (cx - HR * 0.52, cy - HR * 0.30),
    ]
    d.polygon(fringe, fill=HAIR)
    d.line([(cx - HR * 0.7, cy - HR * 0.66), (cx - HR * 0.1, cy - HR * 0.9)], fill=HAIR_L, width=max(2, int(6 * s)))

    # 眼睛
    phase = (t * 0.7) % 4.0
    blink = 0.14 if phase > 3.74 else 1.0
    for side in (-1, 1):
        ex = cx + side * 54 * s
        ey = cy + 34 * s
        ew, eh = 36 * s, 50 * s * blink
        if blink > 0.5:
            d.ellipse([ex - ew / 2, ey - eh / 2, ex + ew / 2, ey + eh / 2], fill=(46, 44, 84))
            d.ellipse([ex - 12 * s, ey - 16 * s, ex + 4 * s, ey + 4 * s], fill=(170, 245, 255))
            d.ellipse([ex - 4 * s, ey + 4 * s, ex + 9 * s, ey + 18 * s], fill=(255, 255, 255))
        else:
            d.line([(ex - ew / 2, ey), (ex + ew / 2, ey)], fill=(46, 44, 84), width=max(2, int(6 * s)))

    # 腮红
    for side in (-1, 1):
        d.ellipse([cx + side * 98 * s - 26 * s, cy + 62 * s,
                   cx + side * 98 * s + 26 * s, cy + 88 * s], fill=(255, 148, 174, 150))

    # 嘴（微笑：下弧）
    if mood == "happy":
        d.arc([cx - 24 * s, cy + 58 * s, cx + 24 * s, cy + 96 * s], 15, 165,
              fill=(150, 78, 90), width=max(2, int(5 * s)))

    # 耳机
    d.arc([cx - HR * 1.04, cy - HR * 1.08, cx + HR * 1.04, cy + HR * 0.5], 198, 342,
          fill=LINE, width=max(3, int(14 * s)))
    for side in (-1, 1):
        cxp = cx + side * HR * 0.99
        d.rounded_rectangle([cxp - 24 * s, cy - 22 * s, cxp + 24 * s, cy + 56 * s], 16 * s, fill=LINE)
        d.ellipse([cxp - 8 * s, cy + 12 * s, cxp + 8 * s, cy + 28 * s], fill=CYAN)


# ── 场景绘制 ────────────────────────────────────────────────────────
def scene1(img, d, t):
    a = ease(t * 2.2)
    draw_petals(d, t, 0.8)
    text(d, (W // 2, 210), "macOS 上的", size=46, fill=CYAN, anchor="ma", alpha=int(220 * a))
    text(d, (W // 2, 280), "tModLoader", size=118, fill=WHITE, anchor="ma", bold=True, alpha=int(255 * a))
    title(d, 440, "畅玩套件", 86, alpha=int(255 * a), accent=PINK)
    text(d, (W // 2, 600), "中文输入法 · 双光标 · 游戏模式", size=42, fill=GREY, anchor="ma", alpha=int(230 * a))
    text(d, (W // 2, 665), "外加一份灾厄开箱指南", size=42, fill=GREY, anchor="ma", alpha=int(230 * a))

    mascot(img, W // 2, 1010, 1.45, t)

    if t > 0.6:
        aa = int(255 * ease((t - 0.6) * 3))
        tag(d, (W // 2 - 250, 1500), "开源 · 双端公开", fill=YEL, alpha=aa, size=40)
    text(d, (W // 2, 1660), "全部实测，代码与思路都能复现", size=38, fill=(200, 210, 235),
         anchor="ma", alpha=int(220 * a))
    text(d, (W // 2, 1760), "往下看，三个坑逐个拆", size=40, fill=CYAN, anchor="ma", alpha=int(200 * a))

def scene2(img, d, t):
    a = ease(t * 2)
    draw_petals(d, t, 0.5)
    tag(d, (70, 190), "坑 01", fill=RED, alpha=int(255 * a))
    title(d, 260, "WASD 走不动", 92, alpha=int(255 * a), accent=RED)

    panel(img, [70, 470, 1010, 860], 34)
    # 键盘
    keys = ["W", "A", "S", "D"]
    for i, k in enumerate(keys):
        x = 210 + (i if k != "W" else 0) * 0
    layout = {"W": (480, 520), "A": (360, 640), "S": (480, 640), "D": (600, 640)}
    for k, (x, y) in layout.items():
        shake = math.sin(t * 40 + x) * 4
        d.rounded_rectangle([x + shake, y, x + 100, y + 100], 18,
                            fill=(30, 38, 66), outline=with_a(RED, 200), width=3)
        text(d, (x + 50, y + 50), k, size=46, fill=with_a(RED, 230), anchor="mm", bold=True)

    # 输入法候选框
    if t > 0.5:
        aa = int(255 * ease((t - 0.5) * 3))
        panel(img, [600, 520, 990, 700], 20, fill=(14, 18, 34, 245),
              outline=with_a(CYAN, 180), width=2)
        text(d, (626, 545), "候选词", size=32, fill=GREY, alpha=aa)
        text(d, (626, 596), "是的 / 撒旦 / 萨达", size=40, fill=CYAN, alpha=aa)
        text(d, (626, 648), "1  2  3", size=30, fill=GREY, alpha=aa)

    text(d, (540, 760), "输入法把按键全接走了", size=44, fill=RED, anchor="ma", alpha=int(255*a))
    text(d, (540, 900), "游戏根本没收到 keyDown", size=38, fill=GREY, anchor="ma", alpha=int(255*a))

    if t > 0.9:
        aa = int(255 * ease((t - 0.9) * 3))
        panel(img, [90, 1010, 990, 1290], 30, fill=(30, 16, 30, 220), outline=with_a(PINK, 160), width=2)
        text(d, (130, 1050), "注意", size=34, fill=PINK, alpha=aa, bold=True)
        text(d, (130, 1110), "不是输入法抢焦点，是 SDL 的应答器\n把键盘事件截走了", size=40,
             fill=WHITE, alpha=aa, spacing=14)
        text(d, (130, 1270), "跟从终端启动还是从访达启动无关", size=34, fill=GREY, alpha=aa)

    mascot(img, 900, 1530, 0.72, t + 1.2, "happy")

def scene3(img, d, t):
    a = ease(t * 2)
    draw_petals(d, t, 0.4)
    tag(d, (70, 190), "原理", fill=CYAN, alpha=int(255 * a))
    title(d, 260, "SDL 抢走了键盘", 84, alpha=int(255 * a), accent=CYAN)

    nodes = [("按键事件", 300), ("SDLTranslator\nResponder", 660), ("输入法组字", 1020)]
    for i, y in enumerate([520, 860, 1200]):
        aa = int(255 * ease((t - i * 0.15) * 2.5))
        panel(img, [140, y - 70, 940, y + 70], 26,
              fill=(20, 28, 50, 220), outline=with_a(CYAN, 150), width=2)
        text(d, (540, y), nodes[i][0], size=44, fill=WHITE, anchor="mm", alpha=aa)
        if i < 2:
            arrow(d, (540, y + 80), (540, y + 170), CYAN, 5, aa)

    if t > 0.8:
        aa = int(255 * ease((t - 0.8) * 3))
        # 被截断的箭头：游戏收不到
        d.line([(540, 1280), (540, 1400)], fill=with_a(GREY, aa), width=5)
        d.line([(470, 1340), (610, 1340)], fill=with_a(RED, aa), width=8)
        text(d, (540, 1470), "游戏进程：收不到", size=44, fill=RED, anchor="ma", alpha=aa, bold=True)
        text(d, (540, 1560), "所以人物不动、也不挥剑", size=36, fill=GREY, anchor="ma", alpha=aa)

    text(d, (540, 1700), "源码：SDL_cocoakeyboard.m  332-430 行", size=30, fill=GREY, anchor="ma", alpha=int(255*a))

def scene4(img, d, t):
    a = ease(t * 2)
    draw_petals(d, t, 0.4)
    tag(d, (70, 190), "修法", fill=GREEN, alpha=int(255 * a))
    title(d, 260, "按需开关", 92, alpha=int(255 * a), accent=GREEN)

    panel(img, [70, 470, 1010, 760], 30, fill=(16, 30, 30, 220), outline=with_a(GREEN, 150), width=2)
    text(d, (110, 510), "不在输入框里", size=46, fill=WHITE, alpha=int(255*a), bold=True)
    text(d, (110, 590), "→ StopTextInput()", size=44, fill=GREEN, alpha=int(255*a))
    text(d, (110, 660), "按键直通，候选窗不弹", size=34, fill=GREY, alpha=int(255*a))

    panel(img, [70, 800, 1010, 1090], 30, fill=(16, 24, 44, 220), outline=with_a(CYAN, 150), width=2)
    text(d, (110, 840), "在输入框里", size=46, fill=WHITE, alpha=int(255*a), bold=True)
    text(d, (110, 920), "→ StartTextInput()", size=44, fill=CYAN, alpha=int(255*a))
    text(d, (110, 990), "聊天、告示牌、角色名、搜索框", size=34, fill=GREY, alpha=int(255*a))

    if t > 0.45:
        aa = int(255 * ease((t - 0.45) * 3))
        text(d, (540, 1170), "怎么知道在不在输入框？", size=44, fill=YEL, anchor="ma", alpha=aa, bold=True)
        panel(img, [110, 1240, 970, 1400], 24, fill=(14, 18, 34, 240), outline=with_a(YEL, 160), width=2)
        text(d, (140, 1270), "PlayerInput.WritingText", size=42, fill=CYAN, alpha=aa)
        text(d, (140, 1330), "tModLoader 自己的输入框标志", size=30, fill=GREY, alpha=aa)
        text(d, (540, 1460), "别用 menuMode 猜，会误判", size=36, fill=RED, anchor="ma", alpha=aa)

    mascot(img, 210, 1700, 0.55, t + 0.6)

def scene5(img, d, t):
    a = ease(t * 2)
    draw_petals(d, t, 0.4)
    tag(d, (70, 190), "坑 02", fill=PINK, alpha=int(255 * a))
    title(d, 260, "游戏模式不出现", 84, alpha=int(255 * a), accent=PINK)

    panel(img, [70, 470, 1010, 700], 26, fill=(30, 14, 24, 220), outline=with_a(RED, 140), width=2)
    text(d, (110, 505), "改之前", size=32, fill=RED, alpha=int(255*a), bold=True)
    text(d, (110, 560), 'LSBundlePath = "/Users/…/.dotnet/dotnet"', size=30, fill=WHITE, alpha=int(255*a))
    text(d, (110, 620), "裸进程，没有 app 身份", size=32, fill=GREY, alpha=int(255*a))

    if t > 0.55:
        aa = int(255 * ease((t - 0.55) * 3))
        arrow(d, (540, 720), (540, 810), GREEN, 6, aa)
        text(d, (540, 770), "exec 进 bundle", size=34, fill=GREEN, anchor="mm", alpha=aa)

    if t > 0.85:
        aa = int(255 * ease((t - 0.85) * 3))
        panel(img, [70, 830, 1010, 1060], 26, fill=(14, 28, 24, 220), outline=with_a(GREEN, 150), width=2)
        text(d, (110, 865), "改之后", size=32, fill=GREEN, alpha=aa, bold=True)
        text(d, (110, 920), 'LSBundlePath = "…/tModLoader.app"', size=30, fill=WHITE, alpha=aa)
        text(d, (110, 980), "Dock 正常 + 游戏模式可触发", size=32, fill=GREY, alpha=aa)

    if t > 1.3:
        aa = int(255 * ease((t - 1.3) * 3))
        panel(img, [70, 1110, 1010, 1330], 26, fill=(16, 22, 42, 220), outline=with_a(CYAN, 120), width=2)
        text(d, (110, 1145), "app 包里要真的有一份 dotnet", size=36, fill=WHITE, alpha=aa)
        text(d, (110, 1205), "Contents/MacOS/dotnet", size=32, fill=CYAN, alpha=aa)
        text(d, (110, 1262), "host/ shared/ 用软链指向 ~/.dotnet", size=30, fill=GREY, alpha=aa)

    mascot(img, 860, 1640, 0.66, t + 0.4)

def scene6(img, d, t):
    a = ease(t * 2)
    draw_petals(d, t, 0.4)
    tag(d, (70, 190), "坑 03", fill=YEL, alpha=int(255 * a))
    title(d, 260, "出现两个光标", 84, alpha=int(255 * a), accent=YEL)

    panel(img, [70, 470, 1010, 900], 30, fill=(24, 22, 40, 220), outline=with_a(YEL, 140), width=2)

    # 两个光标叠在一起
    cx, cy = 380, 690
    d.polygon([(cx, cy), (cx, cy + 120), (cx + 34, cy + 92), (cx + 58, cy + 140),
               (cx + 80, cy + 128), (cx + 56, cy + 82), (cx + 96, cy + 78)],
              fill=(20, 24, 40), outline=WHITE, width=3)
    if t > 0.5:
        aa = int(255 * ease((t - 0.5) * 3))
        d.polygon([(cx + 26, cy + 26), (cx + 26, cy + 146), (cx + 60, cy + 118), (cx + 84, cy + 166),
                   (cx + 106, cy + 154), (cx + 82, cy + 108), (cx + 122, cy + 104)],
                  fill=(240, 244, 255), outline=(120, 130, 160), width=3)
        text(d, (560, 640), "系统箭头", size=36, fill=WHITE, alpha=aa)
        text(d, (560, 700), "＋ 游戏光标", size=36, fill=CYAN, alpha=aa)
        text(d, (560, 790), "叠在一起", size=40, fill=YEL, alpha=aa, bold=True)

    if t > 1.0:
        aa = int(255 * ease((t - 1.0) * 3))
        panel(img, [70, 950, 1010, 1260], 26, fill=(14, 18, 34, 235), outline=with_a(CYAN, 140), width=2)
        text(d, (110, 985), "SDL_ShowCursor(0) 是空操作", size=40, fill=RED, alpha=aa, bold=True)
        text(d, (110, 1055), "它自认为已经隐藏了，就直接返回", size=34, fill=GREY, alpha=aa)
        text(d, (110, 1130), "修法：先翻成显示，再翻回隐藏", size=34, fill=WHITE, alpha=aa)
        text(d, (110, 1195), "ShowCursor(1)  →  ShowCursor(0)", size=36, fill=GREEN, alpha=aa)

    text(d, (540, 1340), "点击当帧收回 · 另有 0.25 秒兜底", size=36, fill=GREY, anchor="ma", alpha=int(255*a))

def scene7(img, d, t):
    a = ease(t * 2)
    draw_petals(d, t, 0.3)
    tag(d, (70, 190), "用法", fill=GREEN, alpha=int(255 * a))
    title(d, 260, "三步装好", 92, alpha=int(255 * a), accent=GREEN)

    panel(img, [60, 460, 1020, 1010], 26, fill=(8, 12, 22, 240), outline=with_a(GREY, 100), width=2)
    # 终端标题栏
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([90 + i * 34, 490, 114 + i * 34, 514], fill=c)
    text(d, (210, 490), "zsh — 安装", size=28, fill=GREY)

    lines = [
        ("$ git clone https://github.com/2937978586/", CYAN),
        ("  tmodloader-macos-kit.git", CYAN),
        ("$ ./scripts/build-mod.sh", CYAN),
        ("  [ok] MacIME.tmod", GREEN),
        ("$ ./launcher/build-app.sh", CYAN),
        ("  [ok] tModLoader.app 签名有效", GREEN),
        ("$ open ~/Applications/tModLoader.app", CYAN),
    ]
    y = 570
    shown = int(t * 7.5) + 1
    for i, (s, c) in enumerate(lines):
        if i < shown:
            aa = int(255 * ease((t * 7.5) - i + 1))
            text(d, (95, y), s, size=34, fill=c, alpha=aa)
        y += 62

    if t > 1.4:
        aa = int(255 * ease((t - 1.4) * 3))
        text(d, (540, 1080), "验收：./scripts/check-env.sh", size=40, fill=YEL, anchor="ma", alpha=aa, bold=True)
        text(d, (540, 1150), "身份 / 全屏 / 输入法日志，一次全查", size=34, fill=GREY, anchor="ma", alpha=aa)

    if t > 1.8:
        aa = int(255 * ease((t - 1.8) * 3))
        panel(img, [90, 1230, 990, 1500], 26, fill=(16, 22, 42, 220), outline=with_a(PINK, 140), width=2)
        text(d, (130, 1265), "灾厄依赖链也整理了", size=40, fill=PINK, alpha=aa, bold=True)
        text(d, (130, 1335), "本体 / 音乐 / 汉化 / 附属 / 前置库", size=32, fill=WHITE, alpha=aa)
        text(d, (130, 1400), "缺哪个装哪个，附自检命令", size=32, fill=GREY, alpha=aa)

def scene8(img, d, t):
    a = ease(t * 2)
    draw_petals(d, t, 0.28)
    title(d, 210, "tmodloader-macos-kit", 62, alpha=int(255 * a), accent=PINK)
    text(d, (540, 330), "GitHub 和 Gitee 双端公开", size=40, fill=GREY, anchor="ma", alpha=int(255*a))

    # 二维码
    qr = qrcode.make(REPO_URL)
    qr = qr.resize((460, 460), Image.NEAREST).convert("RGB")
    panel(img, [300, 420, 780, 960], 28, fill=(255, 255, 255, 250))
    img.paste(qr, (310, 470))

    text(d, (540, 1010), "扫码进仓库", size=38, fill=CYAN, anchor="ma", alpha=int(255*a))
    text(d, (540, 1090), "github.com/2937978586", size=34, fill=WHITE, anchor="ma", alpha=int(255*a))
    text(d, (540, 1140), "tmodloader-macos-kit", size=34, fill=WHITE, anchor="ma", alpha=int(255*a))
    text(d, (540, 1220), "gitee.com/qq2937978586", size=30, fill=GREY, anchor="ma", alpha=int(255*a))
    text(d, (540, 1270), "（同名仓库）", size=30, fill=GREY, anchor="ma", alpha=int(255*a))

    if t > 0.8:
        aa = int(255 * ease((t - 0.8) * 3))
        panel(img, [110, 1380, 970, 1600], 26, fill=(30, 18, 24, 230), outline=with_a(YEL, 160), width=2)
        text(d, (540, 1410), "只提供思路与代码", size=40, fill=YEL, anchor="ma", alpha=aa, bold=True)
        text(d, (540, 1480), "不含游戏本体、不含模组文件", size=34, fill=WHITE, anchor="ma", alpha=aa)
        text(d, (540, 1540), "请通过 Steam / GOG 官方渠道购买 · 支持正版", size=30, fill=GREY, anchor="ma", alpha=aa)

    text(d, (540, 1700), "Linux / Windows 不需要这些改动", size=30, fill=GREY, anchor="ma", alpha=int(200 * a))

SCENES = [
    dict(id="cover", draw=scene1, dur_hint=5.0,
         talk="Mac 上玩泰拉，装了 tModLoader，是不是一堆毛病？这套开源方案，全给你修好。"),
    dict(id="pain", draw=scene2, dur_hint=6.5,
         talk="第一个坑：开着中文输入法，WASD 走不动，屏幕上一直弹候选词。这不是输入法的锅。"),
    dict(id="sdl", draw=scene3, dur_hint=6.0,
         talk="SDL 一旦打开文本输入，就会塞一个应答器抢走键盘，游戏根本收不到按键。"),
    dict(id="fix", draw=scene4, dur_hint=6.5,
         talk="修法很简单：不玩游戏的时候把它摘掉，要打字的时候再挂回去。判断依据用游戏自己的 WritingText。"),
    dict(id="app", draw=scene5, dur_hint=7.0,
         talk="第二个坑：Dock 里显示的是 dotnet，游戏模式永远不出现。把 dotnet 塞进 app 包，再 exec 进去就好了。"),
    dict(id="cursor", draw=scene6, dur_hint=6.0,
         talk="第三个坑：出现两个光标。SDL 的隐藏是空操作，得先翻成显示，再翻回隐藏。"),
    dict(id="usage", draw=scene7, dur_hint=7.5,
         talk="用法三步：克隆仓库、编译模组、封装成 app。验收脚本也写好了。"),
    dict(id="end", draw=scene8, dur_hint=7.5,
         talk="仓库地址在屏幕中间，GitHub 和 Gitee 同名公开。代码和思路都给全了，请支持正版。"),
]

def synth(text, path):
    aiff = path + ".aiff"
    subprocess.run(["say", "-v", VOICE, "-r", "175", "-o", aiff, text], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", aiff,
                    "-ar", "44100", "-ac", "1", path + ".wav"], check=True)
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", path + ".wav"],
                         capture_output=True, text=True, check=True)
    return float(out.stdout.strip())

def build_audio(scenes):
    total = scenes[-1]["start"] + scenes[-1]["dur"]
    n = int(total * 44100)
    track = np.zeros(n, dtype=np.float32)
    for sc in scenes:
        wav = sc["wav"]
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-f", "s16le",
                              "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "1", "-"],
                             capture_output=True, check=True).stdout
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        at = int(sc["start"] * 44100)
        end = min(n, at + len(data))
        track[at:end] += data[:end - at]

    # 简易 BGM：Am - F - C - G 的柔和 pad + 轻拨弦
    sr = 44100
    t = np.arange(n) / sr
    chords = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63),
              (261.63, 329.63, 392.0), (196.0, 246.94, 293.66)]
    bgm = np.zeros(n, dtype=np.float32)
    bar = 4.0
    for i in range(int(total / bar) + 1):
        base = int(i * bar * sr)
        if base >= n:
            break
        seg_len = min(int(bar * sr), n - base)
        tt = np.arange(seg_len) / sr
        chord = chords[i % len(chords)]
        env = np.minimum(1.0, tt / 0.6) * np.minimum(1.0, (bar - tt) / 0.8)
        pad = sum(np.sin(2 * np.pi * f * tt) * 0.5 + np.sin(2 * np.pi * f * 2 * tt) * 0.12 for f in chord)
        arp = np.zeros(seg_len)
        for k in range(4):
            st = int(k * bar / 4 * sr)
            if st >= seg_len:
                break
            ln = min(int(0.35 * sr), seg_len - st)
            at = np.arange(ln) / sr
            arp[st:st + ln] += np.sin(2 * np.pi * chord[k % 3] * 2 * at) * np.exp(-at * 6) * 0.16
        bgm[base:base + seg_len] += (pad * env * 0.05 + arp * env)

    mix = track * 1.0 + bgm * 0.55
    peak = float(np.max(np.abs(mix))) or 1.0
    mix = mix / peak * 0.92
    out = os.path.join(AUDIO, "mix.wav")
    import wave
    with wave.open(out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())
    return out, total

def main():
    for p in (ROOT, FRAMES, AUDIO):
        os.makedirs(p, exist_ok=True)

    # 1. 配音 + 时长
    cursor = 0.35
    for sc in SCENES:
        wav = os.path.join(AUDIO, sc["id"] + ".wav")
        if not os.path.exists(wav):
            d = synth(sc["talk"], os.path.join(AUDIO, sc["id"]))
        else:
            out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                  "-of", "default=nw=1:nk=1", wav], capture_output=True, text=True)
            d = float(out.stdout.strip())
        sc["start"] = cursor
        sc["dur"] = max(sc["dur_hint"], d + 0.75)
        sc["wav"] = wav
        cursor += sc["dur"]
        print(f"  {sc['id']:8s} 配音 {d:5.2f}s  场景 {sc['dur']:5.2f}s  起点 {sc['start']:6.2f}s")

    audio_path, total = build_audio(SCENES)
    print(f"总时长 {total:.2f}s")

    # 2. 渲染帧
    n_frames = int(total * FPS)
    print(f"渲染 {n_frames} 帧 …")
    for i in range(n_frames):
        tt = i / FPS
        sc = next((s for s in SCENES if s["start"] <= tt < s["start"] + s["dur"]), SCENES[-1])
        t = (tt - sc["start"]) / sc["dur"]
        img = BG.convert("RGBA")
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer, "RGBA")
        sc["draw"](img, d, t)
        img = Image.alpha_composite(img, layer)
        # 场景切换淡入
        if t < 0.08:
            fade = int(255 * (t / 0.08))
            black = Image.new("RGBA", img.size, (0, 0, 0, 255 - fade))
            img.alpha_composite(black)
        img.convert("RGB").save(os.path.join(FRAMES, f"{i:05d}.jpg"), quality=90)
        if i % 150 == 0:
            print(f"  {i}/{n_frames}")

    # 3. 合成
    out = os.path.join(ROOT, "tmodloader-macos-kit.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-framerate", str(FPS), "-i", os.path.join(FRAMES, "%05d.jpg"),
        "-i", audio_path,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium",
        "-c:a", "aac", "-b:a", "160k", "-shortest",
        "-movflags", "+faststart", out
    ], check=True)
    print("完成:", out, f"({os.path.getsize(out)/1e6:.1f} MB)")

if __name__ == "__main__":
    main()
