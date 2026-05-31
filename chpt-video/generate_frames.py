#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OpenMontage — CHPT 企業形象動畫 animatic（離線版）
畫面設計生成器：用 Pillow 依 10 段動態分鏡產出 key-visual 設計圖。

設計受網路白名單限制：無法下載 AI 影像 / stock / TTS 語音，
因此以「設計級動態分鏡（previs / animatic）」呈現企劃。
旁白改以畫面文字呈現；運鏡與轉場由 build_video.py 用 FFmpeg 加上。
"""
from __future__ import annotations
import math, random
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

# ----------------------------------------------------------------------------
# 規格
# ----------------------------------------------------------------------------
W, H = 2560, 1440           # 設計畫布（比 1080p 大，留給 FFmpeg 運鏡推拉空間）
M = 160                     # 邊界留白
ROOT = Path(__file__).resolve().parent
FRAMES = ROOT / "frames"
FRAMES.mkdir(parents=True, exist_ok=True)

# 字型
F_CJK = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
F_LAT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
F_LATB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def cjk(sz):  return ImageFont.truetype(F_CJK, sz, index=0)
def lat(sz):  return ImageFont.truetype(F_LAT, sz)
def latb(sz): return ImageFont.truetype(F_LATB, sz)

# 品牌色
BG_TOP   = (7, 11, 20)
BG_BOT   = (12, 19, 34)
WHITE    = (234, 240, 255)
SILVER   = (150, 165, 190)
DIM      = (95, 110, 140)
BLUE     = (14, 77, 255)      # Agent P 識別藍 #0E4DFF
BLUE_HI  = (90, 140, 255)
GREEN    = (0, 200, 150)      # ESG 能源綠 #00C896
ORANGE   = (255, 122, 26)     # 警示橘 / HPC
RED      = (255, 59, 78)      # 車用
PURPLE   = (155, 92, 255)     # ASIC
APP = {"手機": (46, 123, 255), "HPC": (255, 138, 30), "車用": (255, 59, 78), "ASIC": (155, 92, 255)}

# ----------------------------------------------------------------------------
# 低階繪圖工具（numpy 加速漸層與光暈）
# ----------------------------------------------------------------------------
def base_canvas(accent=BLUE, glow_xy=(0.72, 0.42), glow_r=0.62, glow_a=0.20):
    """深色垂直漸層 + 一道品牌色徑向光暈。"""
    top = np.array(BG_TOP, float); bot = np.array(BG_BOT, float)
    t = np.linspace(0, 1, H)[:, None, None]
    grad = (top[None, None, :] * (1 - t) + bot[None, None, :] * t)
    arr = np.repeat(grad, W, axis=1)
    # 徑向光暈
    yy, xx = np.mgrid[0:H, 0:W]
    cx, cy = glow_xy[0] * W, glow_xy[1] * H
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / (glow_r * H)
    glow = np.clip(1 - d, 0, 1) ** 2.2
    arr += glow[..., None] * (np.array(accent, float) * glow_a)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    return img

def glow_layer(draws):
    """回傳一張可被 alpha_composite 疊上的發光層；draws 為 callback(draw)."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    draws(d)
    layer = layer.filter(ImageFilter.GaussianBlur(6))
    return layer

def soft_dot(layer_draw, x, y, r, color, a=255):
    layer_draw.ellipse([x - r, y - r, x + r, y + r], fill=color + (a,))

def add_glow_dots(img, pts, r, color, a=180, blur=10):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for (x, y, rr) in pts:
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=color + (a,))
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    img.alpha_composite(layer)

def vignette(img, strength=0.55):
    yy, xx = np.mgrid[0:H, 0:W]
    cx, cy = W / 2, H / 2
    d = np.sqrt(((xx - cx) / (W / 2)) ** 2 + ((yy - cy) / (H / 2)) ** 2)
    v = np.clip(1 - (d - 0.6) * strength, 0, 1)
    arr = np.array(img).astype(float)
    arr[..., :3] *= v[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")

def hairline(draw, x0, y0, x1, y1, color=DIM, a=120, w=2):
    draw.line([x0, y0, x1, y1], fill=color + (a,), width=w)

# 字距文字（拉丁大寫 kicker 用）
def draw_tracked(draw, xy, text, font, fill, tracking=8, a=255):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill + (a,))
        w = draw.textlength(ch, font=font)
        x += w + tracking
    return x

def text_w(draw, text, font):
    return draw.textlength(text, font=font)

# ----------------------------------------------------------------------------
# 共用 chrome（時間碼 / 起承轉合 / kicker / 索引 / 框線）
# ----------------------------------------------------------------------------
PHASE_EN = {"起": "PRELUDE", "承": "DEVELOP", "轉": "TURN", "合": "RESOLVE"}

def draw_chrome(img, seg):
    d = ImageDraw.Draw(img)
    # 外框細線
    hairline(d, M, M, W - M, M, SILVER, 60, 2)
    hairline(d, M, H - M, W - M, H - M, SILVER, 60, 2)
    # 角落刻度
    for (cx, cy) in [(M, M), (W - M, M), (M, H - M), (W - M, H - M)]:
        sx = 26 if cx == M else -26
        sy = 26 if cy == M else -26
        d.line([cx, cy, cx + sx, cy], fill=BLUE_HI + (200,), width=3)
        d.line([cx, cy, cx, cy + sy], fill=BLUE_HI + (200,), width=3)

    # 左上：時間碼
    fc = lat(34)
    d.text((M + 20, M + 22), seg["tc"], font=fc, fill=WHITE + (235,))
    d.text((M + 20, M + 66), "TIMECODE", font=lat(22), fill=DIM + (200,))

    # 右上：起承轉合 chip
    ph = seg["phase"]; en = PHASE_EN[ph]
    chip_w = 250; chip_h = 64
    x0 = W - M - 20 - chip_w; y0 = M + 20
    d.rounded_rectangle([x0, y0, x0 + chip_w, y0 + chip_h], radius=10,
                        outline=BLUE_HI + (180,), width=2, fill=BLUE + (28,))
    d.text((x0 + 22, y0 + 10), ph, font=cjk(40), fill=WHITE + (245,))
    draw_tracked(d, (x0 + 80, y0 + 20), en, lat(24), SILVER, tracking=4, a=210)

    # 左下：kicker
    draw_tracked(d, (M + 20, H - M - 56), seg["kicker"], latb(28), BLUE_HI, tracking=7, a=235)
    # 右下：品牌 + 索引
    brand = "中華精測 CHPT"
    fb = cjk(28)
    bw = text_w(d, brand, fb)
    d.text((W - M - 20 - bw, H - M - 58), brand, font=fb, fill=SILVER + (220,))
    idx = f"{seg['n']:02d} / 10"
    fw = lat(26); iw = text_w(d, idx, fw)
    d.text((W - M - 20 - iw, H - M - 22), idx, font=fw, fill=DIM + (220,))

def draw_title_block(img, seg, x, y, maxw=1280):
    """錨點標題 + 旁白文字塊。回傳結束 y。"""
    d = ImageDraw.Draw(img)
    # 錨點標題（繁中，faux-bold 用 stroke）
    ft = cjk(78)
    d.text((x, y), seg["title"], font=ft, fill=WHITE + (255,),
           stroke_width=1, stroke_fill=WHITE + (90,))
    y += 104
    # 標題下細線
    hairline(d, x + 4, y, x + 220, y, BLUE_HI, 200, 4); y += 40
    # 旁白
    fn = cjk(46); lh = 74
    for line in seg.get("vo", []):
        if line == "":
            y += lh // 2; continue
        d.text((x, y), line, font=fn, fill=WHITE + (228,))
        y += lh
    return y

# ----------------------------------------------------------------------------
# 母題（motif）繪圖
# ----------------------------------------------------------------------------
def neural_grid(img, region, accent=BLUE, n=26, seed=7, labels=None, label_font=24,
                node_r=7, link_dist=320, core=True):
    """Agent P 神經網格：節點 + 鄰近連線 + 發光 + 工程意涵標籤。"""
    x0, y0, x1, y1 = region
    rng = random.Random(seed)
    pts = []
    for _ in range(n):
        pts.append((rng.uniform(x0, x1), rng.uniform(y0, y1)))
    # 連線（暗）
    line_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(line_layer)
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            dx = pts[i][0] - pts[j][0]; dy = pts[i][1] - pts[j][1]
            dist = math.hypot(dx, dy)
            if dist < link_dist:
                a = int(90 * (1 - dist / link_dist))
                ld.line([pts[i], pts[j]], fill=accent + (a,), width=2)
    img.alpha_composite(line_layer)
    # 節點發光
    glow = [(x, y, node_r * 2.2) for (x, y) in pts]
    add_glow_dots(img, glow, node_r, accent, a=150, blur=12)
    d = ImageDraw.Draw(img)
    for (x, y) in pts:
        d.ellipse([x - node_r, y - node_r, x + node_r, y + node_r],
                  fill=WHITE + (235,), outline=accent + (255,), width=2)
    if core:  # 中央更亮的核心
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        add_glow_dots(img, [(cx, cy, 70)], 30, accent, a=210, blur=24)
        d.ellipse([cx - 16, cy - 16, cx + 16, cy + 16], fill=WHITE + (255,),
                  outline=accent + (255,), width=4)
    # 標籤掛在部分節點旁（工程意涵）
    if labels:
        fl = cjk(label_font)
        for k, lab in enumerate(labels):
            if k >= len(pts): break
            px, py = pts[k]
            d.text((px + 16, py - 14), lab, font=fl, fill=SILVER + (220,))
    return pts

def motif_globe(img, accent=BLUE):
    """seg1：太空俯衝—地球弧線 + 城市光點群（台灣聚落）+ 呼吸脈衝環。"""
    d = ImageDraw.Draw(img)
    cx, cy, R = W * 0.5, H * 1.32, H * 1.05   # 地球大弧在畫面下方
    # 地平輝光
    add_glow_dots(img, [(cx, cy - R, R * 0.9)], int(R * 0.5), accent, a=70, blur=60)
    d.arc([cx - R, cy - R, cx + R, cy + R], 200, 340, fill=BLUE_HI + (180,), width=4)
    # 經緯弧
    for k in range(1, 5):
        rr = R + k * 26
        d.arc([cx - rr, cy - rr, cx + rr, cy + rr], 210, 330, fill=DIM + (70,), width=2)
    # 城市光點（隨機散布 + 一處密集＝台灣聚落）
    rng = random.Random(3)
    dots = []
    for _ in range(120):
        ang = math.radians(rng.uniform(212, 328))
        rr = R + rng.uniform(2, 16)
        x = cx + rr * math.cos(ang); y = cy + rr * math.sin(ang)
        dots.append((x, y, rng.uniform(1.5, 3.5)))
    # 台灣聚落
    tcx, tcy = W * 0.62, cy - R + 18
    for _ in range(46):
        x = tcx + rng.gauss(0, 60); y = tcy + rng.gauss(0, 90)
        dots.append((x, y, rng.uniform(2, 4.5)))
    add_glow_dots(img, dots, 3, WHITE, a=150, blur=4)
    add_glow_dots(img, [(tcx, tcy, 130)], 50, accent, a=120, blur=40)
    # 呼吸脈衝環（屋頂節律）
    for rr, a in [(60, 160), (110, 90), (165, 45)]:
        d.ellipse([tcx - rr, tcy - rr, tcx + rr, tcy + rr], outline=GREEN + (a,), width=3)
    d.text((tcx + 40, tcy - 200), "TAIWAN", font=latb(30), fill=SILVER + (210,))
    draw_tracked(d, (tcx + 40, tcy - 160), "SEMICONDUCTOR CLUSTER", lat(20), DIM, 3, 180)

def motif_lattice(img, region, accent=BLUE):
    """seg2：奈米電晶體晶格 + 探針陰影 + 晶圓彩虹繞射 + match-cut 首節點。"""
    x0, y0, x1, y1 = region
    d = ImageDraw.Draw(img)
    step = 96
    # 晶圓彩虹繞射底
    rainbow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rb = np.zeros((H, W, 4), np.uint8)
    for i, col in enumerate([(60, 40, 120), (40, 80, 140), (30, 120, 120), (120, 100, 40)]):
        yy = slice(int(y0 + (y1 - y0) * i / 4), int(y0 + (y1 - y0) * (i + 1) / 4))
        rb[yy, int(x0):int(x1)] = (*col, 40)
    rainbow = Image.fromarray(rb, "RGBA").filter(ImageFilter.GaussianBlur(40))
    img.alpha_composite(rainbow)
    # 電晶體晶格
    for gx in range(int(x0), int(x1), step):
        for gy in range(int(y0), int(y1), step):
            d.rectangle([gx, gy, gx + step - 28, gy + step - 28],
                        outline=BLUE_HI + (70,), width=2)
            d.line([gx + 12, gy + step - 28, gx + 12, gy + step - 6], fill=accent + (90,), width=3)
    # 探針陰影（右側垂直長三角）
    px = x1 - 120
    d.polygon([(px - 26, y0 - 40), (px + 26, y0 - 40), (px + 4, y0 + 230), (px - 4, y0 + 230)],
              fill=(20, 26, 40, 230), outline=SILVER + (180,))
    add_glow_dots(img, [(px, y0 + 235, 36)], 14, accent, a=210, blur=14)
    d.ellipse([px - 6, y0 + 229, px + 6, y0 + 241], fill=WHITE + (255,))
    # match-cut 首節點
    cx, cy = (x0 + x1) / 2, y1 - 70
    add_glow_dots(img, [(cx, cy, 60)], 24, accent, a=200, blur=22)
    d.ellipse([cx - 13, cy - 13, cx + 13, cy + 13], fill=WHITE + (255,), outline=accent + (255,), width=3)

def motif_probecard(img, region):
    """seg4：探針卡爆炸圖—六大組件分層 + callout 標籤。"""
    x0, y0, x1, y1 = region
    d = ImageDraw.Draw(img)
    comps = [("MEMS Probe Head", BLUE_HI), ("Space Transformer (ST)", BLUE),
             ("Probe Card PCB", (90, 160, 255)), ("Stiffener", SILVER),
             ("Supporter", SILVER), ("JIG", DIM)]
    cw, ch = 520, 92
    cx = (x0 + x1) / 2
    n = len(comps)
    for i, (name, col) in enumerate(comps):
        cy = y0 + i * ((y1 - y0 - ch) / (n - 1))
        sk = 70  # 斜角（等角投影感）
        pts = [(cx - cw / 2, cy), (cx + cw / 2, cy),
               (cx + cw / 2 - sk, cy + ch), (cx - cw / 2 - sk, cy + ch)]
        d.polygon(pts, outline=col + (220,), width=3, fill=col + (26,))
        d.text((cx - cw / 2 + 24, cy + 24), name, font=cjk(34), fill=WHITE + (235,))
        # callout
        d.line([cx + cw / 2, cy + ch / 2, x1 + 30, cy + ch / 2], fill=col + (150,), width=2)
        d.ellipse([x1 + 26, cy + ch / 2 - 4, x1 + 34, cy + ch / 2 + 4], fill=col + (255,))

def motif_three_platforms(img, region):
    """seg4 上半 / 也用於設計線：ISD / IPD / IPHD 三屏。"""
    x0, y0, x1, y1 = region
    d = ImageDraw.Draw(img)
    names = [("ISD", "ST 走線拓樸"), ("IPD", "PCB 多層板"), ("IPHD", "MEMS Probe Head")]
    pw = (x1 - x0 - 80) / 3
    for i, (en, zh) in enumerate(names):
        px = x0 + i * (pw + 40)
        d.rounded_rectangle([px, y0, px + pw, y1], radius=14, outline=BLUE_HI + (160,),
                            width=2, fill=BLUE + (20,))
        draw_tracked(d, (px + 22, y0 + 20), en, latb(30), BLUE_HI, 5, 235)
        d.text((px + 22, y0 + 64), zh, font=cjk(26), fill=SILVER + (220,))
        # 迷你圖
        midx, midy = px + pw / 2, (y0 + y1) / 2 + 30
        if en == "ISD":
            for k in range(5):
                yy = midy - 60 + k * 30
                d.line([px + 30, yy, px + pw - 30, yy + (12 if k % 2 else -12)],
                       fill=BLUE_HI + (180,), width=2)
        elif en == "IPD":
            for k in range(5):
                yy = midy - 60 + k * 26
                d.rectangle([px + 40, yy, px + pw - 40, yy + 14], outline=BLUE_HI + (170,), width=2)
        else:
            for k in range(7):
                xx = px + 36 + k * (pw - 72) / 6
                d.line([xx, midy - 60, xx, midy + 40], fill=BLUE_HI + (170,), width=3)
                d.line([xx, midy + 40, xx + 14, midy + 64], fill=accent_hi(), width=3)

def accent_hi():
    return BLUE_HI

def motif_rnd(img, region):
    """seg5：研發三區—材料 / 設備 / 機構（FEA 應力雲）+ Agent P holo-card。"""
    x0, y0, x1, y1 = region
    d = ImageDraw.Draw(img)
    zones = [("材料 MATERIAL", "電鏡微結構"), ("設備 EQUIPMENT", "測試治具"),
             ("機構 MECHANICAL", "FEA 應力雲")]
    zh = (y1 - y0 - 60) / 3
    for i, (t, s) in enumerate(zones):
        zy = y0 + i * (zh + 30)
        d.rounded_rectangle([x0, zy, x1, zy + zh], radius=12, outline=SILVER + (110,),
                            width=2, fill=(255, 255, 255, 8))
        d.text((x0 + 24, zy + 18), t, font=cjk(30), fill=WHITE + (230,))
        d.text((x0 + 24, zy + 58), s, font=cjk(24), fill=DIM + (220,))
        gx0 = x0 + (x1 - x0) * 0.52
        if i == 0:  # 六角晶粒
            for hx in range(int(gx0), int(x1) - 30, 70):
                for hy in range(int(zy) + 30, int(zy + zh) - 20, 60):
                    hexagon(d, hx, hy, 26, GREEN + (140,))
        elif i == 1:  # 治具括弧
            d.rectangle([gx0, zy + 40, x1 - 40, zy + zh - 30], outline=BLUE_HI + (150,), width=3)
            d.line([gx0 + 40, zy + 40, gx0 + 40, zy + zh - 30], fill=BLUE_HI + (120,), width=2)
        else:  # FEA 應力雲（紅藍漸層斑）
            blob = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            bd = ImageDraw.Draw(blob)
            for r, c in [(120, RED), (80, ORANGE), (44, (255, 220, 80))]:
                bd.ellipse([gx0 + 120 - r, zy + zh / 2 - r, gx0 + 120 + r, zy + zh / 2 + r],
                           fill=c + (90,))
            blob = blob.filter(ImageFilter.GaussianBlur(20))
            img.alpha_composite(blob)
    # holo-card（Agent P 推送）
    hx, hy = x1 - 150, y0 - 30
    d.rounded_rectangle([hx, hy, hx + 220, hy + 80], radius=8, outline=BLUE_HI + (200,),
                        width=2, fill=BLUE + (40,))
    d.text((hx + 16, hy + 12), "Agent P", font=latb(24), fill=BLUE_HI + (255,))
    d.text((hx + 16, hy + 44), "建議：優化走線", font=cjk(22), fill=WHITE + (220,))

def hexagon(draw, cx, cy, r, color):
    pts = [(cx + r * math.cos(math.radians(60 * k - 30)),
            cy + r * math.sin(math.radians(60 * k - 30))) for k in range(6)]
    draw.polygon(pts, outline=color, width=2)

def motif_production(img, region):
    """seg6：產線機械手臂 + MES 看板（SPC 上升 / 良率）+ 光流入核心。"""
    x0, y0, x1, y1 = region
    d = ImageDraw.Draw(img)
    # 機械手臂（分段線 + 夾爪）
    bx, by = x0 + 60, y1 - 40
    joints = [(bx, by), (bx + 120, by - 200), (bx + 320, by - 260), (bx + 470, by - 150)]
    for i in range(len(joints) - 1):
        d.line([joints[i], joints[i + 1]], fill=SILVER + (220,), width=10)
        d.ellipse([joints[i][0] - 12, joints[i][1] - 12, joints[i][0] + 12, joints[i][1] + 12],
                  fill=(30, 40, 60, 255), outline=BLUE_HI + (220,), width=3)
    gx, gy = joints[-1]
    d.line([gx, gy, gx + 26, gy + 30], fill=BLUE_HI + (230,), width=6)
    d.line([gx, gy, gx + 46, gy + 6], fill=BLUE_HI + (230,), width=6)
    # MES 看板
    px0, py0, px1, py1 = x1 - 620, y0, x1, y0 + 300
    d.rounded_rectangle([px0, py0, px1, py1], radius=12, outline=BLUE_HI + (170,),
                        width=2, fill=(10, 16, 30, 200))
    d.text((px0 + 22, py0 + 16), "MES · SPC", font=latb(26), fill=BLUE_HI + (255,))
    # 上升曲線
    pts = []
    for k in range(9):
        xx = px0 + 40 + k * (px1 - px0 - 80) / 8
        yy = py1 - 50 - (k / 8) * 150 - (10 if k % 2 else 0)
        pts.append((xx, yy))
    d.line(pts, fill=GREEN + (235,), width=4)
    for p in pts:
        d.ellipse([p[0] - 4, p[1] - 4, p[0] + 4, p[1] + 4], fill=WHITE + (255,))
    d.text((px1 - 200, py0 + 60), "良率 99.2%", font=cjk(30), fill=GREEN + (245,))
    # 光流 → 核心
    core = (x1 - 90, y1 - 90)
    add_glow_dots(img, [(core[0], core[1], 70)], 26, BLUE, a=210, blur=22)
    d.ellipse([core[0] - 15, core[1] - 15, core[0] + 15, core[1] + 15],
              fill=WHITE + (255,), outline=BLUE_HI + (255,), width=3)
    for sp in [(px0 + 200, py1), (gx + 40, gy + 40)]:
        d.line([sp, core], fill=GREEN + (120,), width=3)
    d.text((core[0] - 150, core[1] + 30), "強化學習回饋", font=cjk(26), fill=GREEN + (230,))

def motif_contact(img, accent=BLUE):
    """seg7：全片爆點—MEMS 針尖接觸晶圓 bond pad，bullet-time 凝結 + 訊號上行。"""
    d = ImageDraw.Draw(img)
    cx = W * 0.5
    pad_y = H * 0.66
    # bond pad
    d.rectangle([cx - 220, pad_y, cx + 220, pad_y + 70], outline=SILVER + (200,),
                width=3, fill=(40, 50, 70, 180))
    for k in range(-3, 4):
        d.line([cx + k * 60, pad_y + 70, cx + k * 60, pad_y + 110], fill=DIM + (160,), width=3)
    # 探針（上方降下）
    tip = (cx, pad_y - 8)
    d.polygon([(cx - 70, M + 60), (cx + 70, M + 60), (cx + 8, tip[1]), (cx - 8, tip[1])],
              fill=(24, 30, 46, 235), outline=SILVER + (220,), width=3)
    # 接觸閃光
    add_glow_dots(img, [(cx, pad_y, 260)], 90, WHITE, a=230, blur=50)
    add_glow_dots(img, [(cx, pad_y, 150)], 60, accent, a=210, blur=30)
    d.ellipse([cx - 10, pad_y - 10, cx + 10, pad_y + 10], fill=WHITE + (255,))
    # 訊號漣漪
    for rr, a in [(120, 200), (200, 130), (290, 70), (380, 35)]:
        d.ellipse([cx - rr, pad_y - rr, cx + rr, pad_y + rr], outline=accent + (a,), width=3)
    # 訊號上行波形（沿右側）
    wx = cx + 360
    pts = []
    for k in range(40):
        yy = pad_y - k * 11
        xx = wx + 30 * math.sin(k * 0.6)
        pts.append((xx, yy))
    d.line(pts, fill=BLUE_HI + (210,), width=3)
    d.text((wx + 50, pad_y - 220), "Signal Integrity", font=latb(24), fill=BLUE_HI + (230,))
    d.text((cx - 130, pad_y + 150), "50 μm 接觸", font=cjk(30), fill=WHITE + (235,))

def motif_apps(img, region):
    """seg8：四宮格應用—手機 / HPC / 車用 / ASIC，各自色彩分流。"""
    x0, y0, x1, y1 = region
    d = ImageDraw.Draw(img)
    cells = [("手機 ｜ SoC", "手機"), ("HPC ｜ 資料中心", "HPC"),
             ("車用 ｜ 即時感知", "車用"), ("ASIC ｜ 訂製晶片", "ASIC")]
    cw = (x1 - x0 - 40) / 2; chh = (y1 - y0 - 40) / 2
    for i, (label, key) in enumerate(cells):
        r, c = divmod(i, 2)
        px = x0 + c * (cw + 40); py = y0 + r * (chh + 40)
        col = APP[key]
        d.rounded_rectangle([px, py, px + cw, py + chh], radius=14, outline=col + (210,),
                            width=3, fill=col + (24,))
        add_glow_dots(img, [(px + cw / 2, py + chh / 2, 120)], 40, col, a=70, blur=40)
        d.text((px + 24, py + 22), label, font=cjk(32), fill=WHITE + (240,))
        # 迷你 icon
        midx, midy = px + cw / 2, py + chh / 2 + 20
        if key == "手機":
            d.rounded_rectangle([midx - 40, midy - 70, midx + 40, midy + 70], radius=12,
                                outline=col + (235,), width=4)
        elif key == "HPC":
            for k in range(4):
                d.rectangle([midx - 70, midy - 60 + k * 34, midx + 70, midy - 40 + k * 34],
                            outline=col + (235,), width=3)
        elif key == "車用":
            d.rounded_rectangle([midx - 80, midy - 24, midx + 80, midy + 24], radius=20,
                                outline=col + (235,), width=4)
            d.ellipse([midx - 56, midy + 14, midx - 24, midy + 46], outline=col + (235,), width=4)
            d.ellipse([midx + 24, midy + 14, midx + 56, midy + 46], outline=col + (235,), width=4)
        else:
            d.rectangle([midx - 50, midy - 50, midx + 50, midy + 50], outline=col + (235,), width=4)
            for k in range(-2, 3):
                d.line([midx + k * 25, midy - 70, midx + k * 25, midy - 50], fill=col + (235,), width=3)
                d.line([midx + k * 25, midy + 50, midx + k * 25, midy + 70], fill=col + (235,), width=3)
        d.text((px + 24, py + chh - 50), "tested by CHPT", font=lat(22), fill=col + (200,))

def motif_tunnel(img):
    """seg9：數據回流隧道—四色光河匯流回神經核心 + 加密光環 + 能源心跳。"""
    d = ImageDraw.Draw(img)
    cx, cy = W * 0.5, H * 0.46
    # 隧道（同心橢圓遞退）
    for k in range(10, 0, -1):
        rr = k * 70
        a = int(60 + (10 - k) * 14)
        d.ellipse([cx - rr * 1.4, cy - rr, cx + rr * 1.4, cy + rr], outline=BLUE + (a,), width=2)
    # 四色光河（自四角匯入）
    streams = [((M, M), APP["手機"]), ((W - M, M), APP["HPC"]),
               ((M, H - M), APP["車用"]), ((W - M, H - M), APP["ASIC"])]
    for (sx, sy), col in streams:
        pts = []
        for t in np.linspace(0, 1, 24):
            x = sx + (cx - sx) * t
            y = sy + (cy - sy) * t + 60 * math.sin(t * math.pi)
            pts.append((x, y))
        d.line(pts, fill=col + (200,), width=5)
        add_glow_dots(img, [(pts[-2][0], pts[-2][1], 30)], 12, col, a=180, blur=12)
    # 核心 + 擴張
    add_glow_dots(img, [(cx, cy, 110)], 44, BLUE, a=220, blur=30)
    d.ellipse([cx - 22, cy - 22, cx + 22, cy + 22], fill=WHITE + (255,), outline=BLUE_HI + (255,), width=4)
    # 加密光環（治理，虛線圈）
    for rr in (170, 200):
        for k in range(0, 360, 12):
            a1 = math.radians(k); a2 = math.radians(k + 6)
            d.arc([cx - rr, cy - rr, cx + rr, cy + rr], k, k + 6, fill=GREEN + (180,), width=3)
    d.text((cx + 220, cy - 200), "資安治理 · 加密", font=cjk(26), fill=GREEN + (220,))
    # 能源心跳（底部 ECG）
    ex0, ey = M + 40, H - M - 80
    pts = []
    for k in range(60):
        xx = ex0 + k * (W - 2 * M - 80) / 59
        base = ey
        if k % 12 == 6:
            yy = base - 70
        elif k % 12 == 7:
            yy = base + 40
        else:
            yy = base
        pts.append((xx, yy))
    d.line(pts, fill=GREEN + (220,), width=3)
    d.text((ex0, ey + 20), "再生能源 · 脈衝供電", font=cjk(24), fill=GREEN + (200,))

def motif_ecosystem(img):
    """seg10：循環生態智慧晶片—同心環（設計→研發→生產→應用→回饋）+ 中央核心 + 字標。"""
    d = ImageDraw.Draw(img)
    cx, cy = W * 0.5, H * 0.44
    rings = ["設計", "研發", "生產", "應用", "回饋"]
    for i, name in enumerate(rings):
        rr = 130 + i * 90
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=BLUE_HI + (150 - i * 12,), width=3)
        # 環上節點
        ang = -90 + i * 26
        nx = cx + rr * math.cos(math.radians(ang)); ny = cy + rr * math.sin(math.radians(ang))
        add_glow_dots(img, [(nx, ny, 26)], 10, BLUE, a=200, blur=12)
        d.ellipse([nx - 8, ny - 8, nx + 8, ny + 8], fill=WHITE + (255,), outline=BLUE_HI + (255,), width=2)
        d.text((nx + 16, ny - 14), name, font=cjk(28), fill=WHITE + (225,))
    # 中央晶片核心
    add_glow_dots(img, [(cx, cy, 120)], 50, BLUE, a=220, blur=34)
    d.rectangle([cx - 60, cy - 60, cx + 60, cy + 60], outline=BLUE_HI + (255,), width=4, fill=BLUE + (60,))
    for k in range(-2, 3):
        d.line([cx + k * 28, cy - 84, cx + k * 28, cy - 60], fill=BLUE_HI + (235,), width=3)
        d.line([cx + k * 28, cy + 60, cx + k * 28, cy + 84], fill=BLUE_HI + (235,), width=3)
        d.line([cx - 84, cy + k * 28, cx - 60, cy + k * 28], fill=BLUE_HI + (235,), width=3)
        d.line([cx + 60, cy + k * 28, cx + 84, cy + k * 28], fill=BLUE_HI + (235,), width=3)
    add_glow_dots(img, [(cx, cy, 40)], 16, WHITE, a=255, blur=10)

# ----------------------------------------------------------------------------
# 段落定義
# ----------------------------------------------------------------------------
SEGMENTS = [
    dict(n=1, tc="00:00 – 00:14", phase="起", kicker="GLOBAL PULSE",
         title="序", vo=[],
         epigraph=["在中華精測的一天裡，", "AI 與精密一起思考。"],
         motif="globe", accent=BLUE, glow=(0.62, 0.30)),
    dict(n=2, tc="00:14 – 00:32", phase="起", kicker="THE EDGE OF SCALE",
         title="原子尺度的盡頭",
         vo=["半導體的世界，正以原子的尺度前進。",
             "每一個世代的突破，都在改寫物理的極限。",
             "而在這條微縮的盡頭，需要一座被信任的橋樑——",
             "讓設計，能被驗證；讓品質，能被定義。"],
         motif="lattice", accent=BLUE_HI, glow=(0.74, 0.40)),
    dict(n=3, tc="00:32 – 00:54", phase="承", kicker="COGNITIVE CORE · AGENT P",
         title="Agent P 認知核心",
         vo=["中華精測的一天，從智慧設計處的核心開始。",
             "AI Agent P，並不是冷冰冰的工具，",
             "而是與工程師一同思考的協作夥伴。"],
         motif="neural", accent=BLUE, glow=(0.72, 0.42)),
    dict(n=4, tc="00:54 – 01:18", phase="承", kicker="ISD · IPD · IPHD",
         title="三套智慧設計平台",
         vo=["ISD、IPD、IPHD——三套智慧設計平台，",
             "沿著探針卡的結構同步展開：",
             "ST、PCB、MEMS Probe Head，",
             "以及承載精密接觸的支撐機構。"],
         motif="probecard", accent=BLUE, glow=(0.30, 0.40)),
    dict(n=5, tc="01:18 – 01:36", phase="承", kicker="R&D IN SYNC",
         title="研發協作",
         vo=["研發中心裡，", "材料、設備、機構，同步演進。"],
         motif="rnd", accent=GREEN, glow=(0.72, 0.42)),
    dict(n=6, tc="01:36 – 01:52", phase="承", kicker="THE LEARNING LINE",
         title="製造 × 軟體的閉環",
         vo=["產線之上，ERP 與 MES 與 Agent P 緊密交互。",
             "每一片產出的探針卡，",
             "都讓系統更懂得自己的下一步。"],
         motif="production", accent=BLUE, glow=(0.30, 0.34)),
    dict(n=7, tc="01:52 – 02:18", phase="轉", kicker="THE DECISIVE CONTACT",
         title="決定性的接觸",
         vo=["當針尖落在晶圓的那一刻，", "世界，開始連動。"],
         motif="contact", accent=BLUE_HI, glow=(0.50, 0.55), full=True),
    dict(n=8, tc="02:18 – 02:46", phase="轉", kicker="EVERY CHIP, TESTED",
         title="被測試的未來",
         vo=["手機、HPC、車用運算、ASIC 訂製晶片——",
             "每一次測試，",
             "都是一次對品質與時間的承諾。"],
         motif="apps", accent=BLUE, glow=(0.5, 0.5)),
    dict(n=9, tc="02:46 – 03:14", phase="轉", kicker="FEEDBACK ECOSYSTEM",
         title="回流與自我演化",
         vo=["而每一段經驗，都化為數據，",
             "回流到中華精測的 AI 生態。",
             "算力被強化；數據被整合；治理被深化。"],
         motif="tunnel", accent=BLUE, glow=(0.5, 0.46), full=True),
    dict(n=10, tc="03:14 – 03:40", phase="合", kicker="THE DAY PRECISION THINKS",
         title="精測的一天",
         vo=[],
         wordmark=True, motif="ecosystem", accent=BLUE, glow=(0.5, 0.44), full=True),
]

# ----------------------------------------------------------------------------
# 組裝每一段
# ----------------------------------------------------------------------------
def render_segment(seg):
    img = base_canvas(accent=seg["accent"], glow_xy=seg["glow"])
    full = seg.get("full", False)
    motif = seg["motif"]

    if motif == "globe":
        motif_globe(img, seg["accent"])
    elif motif == "lattice":
        motif_lattice(img, (W * 0.40, M + 120, W - M - 40, H - M - 220), seg["accent"])
    elif motif == "neural":
        neural_grid(img, (W * 0.40, M + 80, W - M - 30, H - M - 80), seg["accent"],
                    n=30, seed=11,
                    labels=["ST 走線", "MEMS", "PDN 阻抗", "SPC 良率", "材料疲勞",
                            "製程曲線", "本體論", "CAD"])
    elif motif == "probecard":
        motif_probecard(img, (W * 0.46, M + 60, W - M - 90, H - M - 70))
    elif motif == "rnd":
        motif_rnd(img, (W * 0.42, M + 80, W - M - 40, H - M - 60))
    elif motif == "production":
        motif_production(img, (W * 0.40, M + 60, W - M - 40, H - M - 60))
    elif motif == "contact":
        motif_contact(img, seg["accent"])
    elif motif == "apps":
        motif_apps(img, (W * 0.40, M + 70, W - M - 40, H - M - 70))
    elif motif == "tunnel":
        motif_tunnel(img)
    elif motif == "ecosystem":
        motif_ecosystem(img)

    # 文字層
    d = ImageDraw.Draw(img)
    if full and motif in ("contact", "tunnel"):
        # 全幅：標題置左上，旁白置左下
        draw_title_block(img, seg, M + 40, M + 110, maxw=900)
    elif motif == "ecosystem":
        pass  # 字標稍後置中
    else:
        draw_title_block(img, seg, M + 40, M + 150)

    # seg1 epigraph（置中、低調）
    if seg.get("epigraph"):
        fe = cjk(54)
        ty = H * 0.40
        for line in seg["epigraph"]:
            tw = text_w(d, line, fe)
            d.text(((W - tw) / 2, ty), line, font=fe, fill=WHITE + (210,))
            ty += 84
        # 大標題「序」淡置
        fb = cjk(120)
        d.text((M + 40, H - M - 240), seg["title"], font=fb, fill=WHITE + (40,))

    # seg10 字標
    if seg.get("wordmark"):
        line1 = "精測的一天"
        line2 = "AI 與精密一起思考"
        f1 = cjk(110); f2 = cjk(56)
        ty = H - M - 320
        tw = text_w(d, line1, f1)
        d.text(((W - tw) / 2, ty), line1, font=f1, fill=WHITE + (255,),
               stroke_width=1, stroke_fill=BLUE_HI + (120,))
        tw2 = text_w(d, line2, f2)
        d.text(((W - tw2) / 2, ty + 140), line2, font=f2, fill=BLUE_HI + (235,))
        # EN
        en = "THE DAY PRECISION THINKS"
        few = lat(30)
        ew = sum(text_w(d, ch, few) + 6 for ch in en)
        draw_tracked(d, ((W - ew) / 2, ty + 220), en, lat(30), SILVER, 6, 210)

    draw_chrome(img, seg)
    img = vignette(img, 0.5)
    out = FRAMES / f"seg{seg['n']:02d}.png"
    img.convert("RGB").save(out)
    return out

def main():
    print("Rendering CHPT animatic key visuals ...")
    for seg in SEGMENTS:
        p = render_segment(seg)
        print(f"  [{seg['n']:02d}] {seg['tc']}  {seg['title']}  -> {p.name}")
    print("Done. Frames in", FRAMES)

if __name__ == "__main__":
    main()
