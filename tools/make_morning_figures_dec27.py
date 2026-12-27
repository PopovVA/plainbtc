#!/usr/bin/env python3
"""In-article figures for the Dec 27, 2026 morning articles (1200x630 webp).

Usage: .venv/bin/python tools/make_morning_figures_dec27.py
Difficulty figures use mempool.space adjustment data frozen in tools/data/mempool-difficulty-adjustments-dec27-2026.json.
Paribu figures use figures from Paribu's preliminary report (Dec 26, 2026); the Paribu logo is the official logo from paribu.com.
"""
import io, json, datetime
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import cairosvg

ROOT = Path(__file__).resolve().parents[1]
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
S1 = "bitcoin-mining-difficulty-falls-5-94-percent-second-straight-cut-annual-decline-dec-2026"
S2 = "paribu-preliminary-report-ai-assisted-attack-third-party-security-tool-dec-2026"

def f(p, s): return ImageFont.truetype(p, s)

def vgrad(top, bottom, w=1200, h=630):
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / (h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    return im

def save(im, slug, name):
    out = ROOT / "assets" / "img" / slug
    out.mkdir(parents=True, exist_ok=True)
    p = out / name
    im.save(p, "WEBP", quality=86, method=6)
    print(p.relative_to(ROOT), p.stat().st_size, "bytes")

def wrap(d, text, fnt, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=fnt) <= maxw: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def adj():
    d = sorted(json.load(open(ROOT / "tools/data/mempool-difficulty-adjustments-dec27-2026.json")))
    return [(datetime.datetime.fromtimestamp(a[0], datetime.UTC), a[1], a[2], a[3]) for a in d]

# ---------- Story 1: difficulty ----------
INK = (41, 33, 24); COPPER = (184, 92, 32); AMBER = (217, 119, 6); CREAM = (250, 246, 238)
GRID = (226, 216, 200); MUTED = (120, 106, 90); RED = (185, 28, 28); GREEN = (21, 128, 61)

def s1_chart():
    im = vgrad((252, 249, 243), (243, 236, 224)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 10], fill=COPPER)
    d.text((60, 36), "BITCOIN MINING DIFFICULTY IN 2026", font=f(FB, 36), fill=INK)
    d.text((60, 88), "Difficulty in force after each adjustment, in trillions", font=f(FR, 22), fill=MUTED)
    A = adj()
    start_2026 = [a for a in A if a[0].year == 2025][-1]
    pts = [start_2026] + [a for a in A if a[0].year == 2026]
    x0, x1, y0, y1 = 120, 1130, 150, 520
    t0 = datetime.datetime(2025, 12, 25, tzinfo=datetime.UTC).timestamp()
    t1 = datetime.datetime(2027, 1, 12, tzinfo=datetime.UTC).timestamp()
    vmin, vmax = 120, 155
    X = lambda t: x0 + (t - t0) / (t1 - t0) * (x1 - x0)
    Y = lambda v: y1 - (v / 1e12 - vmin) / (vmax - vmin) * (y1 - y0)
    for v in range(120, 156, 5):
        d.line([(x0, Y(v * 1e12)), (x1, Y(v * 1e12))], fill=GRID, width=2)
        d.text((x0 - 12, Y(v * 1e12)), f"{v}T", font=f(FR, 18), fill=MUTED, anchor="rm")
    for m in range(1, 13):
        t = datetime.datetime(2026, m, 1, tzinfo=datetime.UTC).timestamp()
        d.text((X(t), y1 + 12), datetime.date(2026, m, 1).strftime("%b"), font=f(FR, 18), fill=MUTED, anchor="mt")
    # start-of-year reference
    ys = Y(start_2026[2])
    for xx in range(x0, x1, 16):
        d.line([(xx, ys), (xx + 8, ys)], fill=(150, 130, 105), width=2)
    d.text((x0 + 8, ys - 8), "Start of 2026: 148.26T", font=f(FB, 18), fill=(120, 100, 80), anchor="lb")
    # step line
    coords = []
    for i, a in enumerate(pts):
        t = a[0].timestamp() if i else t0
        if i: coords.append((X(t), Y(pts[i - 1][2])))
        coords.append((X(t), Y(a[2])))
    coords.append((X(pts[-1][0].timestamp() + 0), Y(pts[-1][2])))
    # extend to now
    coords.append((X(datetime.datetime(2026, 12, 27, 14, tzinfo=datetime.UTC).timestamp()), Y(pts[-1][2])))
    d.line(coords, fill=COPPER, width=5, joint="curve")
    for i, a in enumerate(pts[1:], 1):
        cx, cy = X(a[0].timestamp()), Y(a[2])
        col = RED if a[3] < 1 else GREEN
        d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=col, outline=CREAM, width=2)
    # annotations
    last = pts[-1]; prev = pts[-2]
    lx, ly = X(last[0].timestamp()), Y(last[2])
    d.text((lx - 16, ly + 4), "Dec 27: 126.67T (-5.94%)", font=f(FB, 20), fill=RED, anchor="rm")
    px, py = X(prev[0].timestamp()), Y(prev[2])
    d.text((px - 14, py + 6), "Dec 12: -7.18%", font=f(FB, 19), fill=RED, anchor="rm")
    oct_ = [a for a in pts if a[1] == 973728][0]
    d.text((X(oct_[0].timestamp()), Y(oct_[2]) - 14), "Oct 29: 148.36T", font=f(FB, 18), fill=INK, anchor="mb")
    aug = [a for a in pts if a[1] == 963648][0]
    d.text((X(aug[0].timestamp()), Y(aug[2]) + 16), "Aug 23: 125.81T", font=f(FR, 18), fill=MUTED, anchor="mt")
    # legend
    d.ellipse([120, 580, 132, 592], fill=RED); d.text((140, 586), "cut", font=f(FR, 18), fill=MUTED, anchor="lm")
    d.ellipse([190, 580, 202, 592], fill=GREEN); d.text((210, 586), "increase", font=f(FR, 18), fill=MUTED, anchor="lm")
    d.text((300, 586), "Source: mempool.space difficulty adjustment data", font=f(FR, 18), fill=MUTED, anchor="lm")
    d.text((1140, 586), "PlainBTC", font=f(FB, 19), fill=COPPER, anchor="rm")
    save(im, S1, "chart-bitcoin-difficulty-adjustments-2026.webp")

def year_changes():
    A = adj()
    def at(ts):
        v = None
        for a in A:
            if a[0].timestamp() <= ts: v = a[2]
        return v
    out = []
    for y in range(2021, 2027):
        s = at(datetime.datetime(y, 1, 1, tzinfo=datetime.UTC).timestamp())
        e = at(datetime.datetime(y + 1, 1, 1, tzinfo=datetime.UTC).timestamp()) if y < 2026 else A[-1][2]
        out.append((y, (e / s - 1) * 100))
    return out

def s1_fact():
    im = vgrad((46, 36, 26), (28, 22, 17)); d = ImageDraw.Draw(im)
    amber = (245, 176, 65); white = (250, 246, 238); muted = (196, 180, 160); panel = (58, 46, 34); line = (92, 74, 54)
    red = (248, 113, 113); green = (134, 239, 172)
    d.rectangle([0, 0, 1200, 10], fill=amber)
    d.text((60, 36), "BITCOIN DIFFICULTY: DEC. 27 ADJUSTMENT AND ANNUAL CHANGE", font=f(FB, 31), fill=white)
    d.text((60, 84), "Second straight cut, and 2026 set to be the first annual decline since 2010", font=f(FR, 21), fill=muted)
    tiles = [
        ("126.67T", ["difficulty after the", "Dec. 27 cut of 5.94%", "(was 134.68T)"], amber),
        ("-14.6%", ["vs. 148.26T at the", "start of 2026"], red),
        ("2nd", ["straight cut, after", "-7.18% on Dec. 12"], amber),
        ("~Jan 10", ["next adjustment,", "at block 983,808"], white),
    ]
    for i, (big, lines, col) in enumerate(tiles):
        x = 60 + i * 275
        d.rounded_rectangle([x, 130, x + 255, 310], radius=14, fill=panel, outline=line, width=2)
        d.text((x + 20, 144), big, font=f(FB, 46), fill=col)
        for j, ln in enumerate(lines):
            d.text((x + 20, 214 + j * 28), ln, font=f(FR, 19), fill=muted)
    # annual change bars
    d.text((60, 334), "Change in difficulty over each calendar year", font=f(FB, 22), fill=white)
    yc = year_changes()
    bx0, base_y = 110, 520
    maxv = 110
    for i, (y, ch) in enumerate(yc):
        x = bx0 + i * 175
        h = abs(ch) / maxv * 120
        if ch >= 0:
            d.rounded_rectangle([x, base_y - h, x + 90, base_y], radius=6, fill=(180, 140, 80))
            d.text((x + 45, base_y - h - 8), f"+{ch:.1f}%", font=f(FB, 20), fill=white, anchor="mb")
        else:
            d.rounded_rectangle([x, base_y, x + 90, base_y + h * 0.9 + 6], radius=6, fill=red)
            d.text((x + 45, base_y + h * 0.9 + 12), f"{ch:.1f}%", font=f(FB, 20), fill=red, anchor="mt")
        d.text((x + 45, base_y + 44 if ch >= 0 else base_y - 8), str(y) + ("*" if y == 2026 else ""), font=f(FB, 20), fill=muted, anchor="mt" if ch >= 0 else "mb")
    d.line([(80, base_y), (1140, base_y)], fill=line, width=2)
    d.text((60, 596), "*2026 through the Dec. 27 adjustment; the next adjustment is due after year end.  Source: mempool.space", font=f(FR, 17), fill=muted)
    d.text((1140, 596), "PlainBTC", font=f(FB, 18), fill=amber, anchor="rm")
    save(im, S1, "fact-bitcoin-difficulty-2026-annual-change.webp")

# ---------- Story 2: Paribu ----------
LIME = (155, 186, 60); LIME_L = (190, 214, 110); PW = (245, 245, 245); PM = (160, 160, 160); PP = (26, 26, 26); PL = (56, 56, 56)
RED2 = (239, 83, 80)

def paribu_logo(width):
    png = cairosvg.svg2png(url=str(ROOT / "tools/data/paribu-logo.svg"), output_width=width)
    return Image.open(io.BytesIO(png)).convert("RGBA")

def s2_chain():
    im = Image.new("RGB", (1200, 630), (17, 17, 17)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 10], fill=LIME)
    logo = paribu_logo(190)
    im.paste(logo, (60, 36), logo)
    d.text((270, 40), "PRELIMINARY REPORT  ·  DEC. 26, 2026", font=f(FB, 20), fill=LIME_L)
    d.text((270, 68), "How the Dec. 22 attack reached the hot wallet", font=f(FR, 20), fill=PM)
    steps = [
        ("1", "Outside scan", "Attacker scans systems and identifies a third-party security product"),
        ("2", "SQL injection", "Finds a SQL injection flaw in that product and gains initial access"),
        ("3", "GitHub cookie", "Takes an employee's GitHub session cookie from the product's request logs"),
        ("4", "Code repositories", "Pushes changes via GitHub's web interface, bypassing the GPG signature rule"),
        ("5", "Deployment keys", "Reaches deployment keys and runs its own code in the live environment"),
        ("6", "Hot wallet", "Creates fake withdrawal records: 39 sent, 214 left unsigned"),
    ]
    bw, bh, gx, gy = 340, 190, 30, 34
    for i, (n, title, desc) in enumerate(steps):
        col, row = i % 3, i // 3
        if row == 1: col = 2 - col
        x = 60 + col * (bw + gx); y = 130 + row * (bh + gy)
        last = i == 5
        d.rounded_rectangle([x, y, x + bw, y + bh], radius=14, fill=(40, 22, 22) if last else PP, outline=RED2 if last else PL, width=2)
        d.ellipse([x + 18, y + 18, x + 58, y + 58], fill=RED2 if last else LIME)
        d.text((x + 38, y + 38), n, font=f(FB, 22), fill=(17, 17, 17), anchor="mm")
        d.text((x + 72, y + 38), title, font=f(FB, 25), fill=PW, anchor="lm")
        for j, ln in enumerate(wrap(d, desc, f(FR, 19), bw - 40)):
            d.text((x + 20, y + 80 + j * 27), ln, font=f(FR, 19), fill=(210, 210, 210))
        # arrows
        if i < 5:
            if row == 0 and col < 2:
                ax = x + bw; ay = y + bh / 2
                d.line([(ax + 4, ay), (ax + gx - 8, ay)], fill=LIME, width=4); d.polygon([(ax + gx - 10, ay - 8), (ax + gx - 1, ay), (ax + gx - 10, ay + 8)], fill=LIME)
            elif i == 2:
                ax = x + bw / 2
                d.line([(ax, y + bh + 4), (ax, y + bh + gy - 8)], fill=LIME, width=4); d.polygon([(ax - 8, y + bh + gy - 10), (ax, y + bh + gy - 1), (ax + 8, y + bh + gy - 10)], fill=LIME)
            elif row == 1:
                ax = x; ay = y + bh / 2
                d.line([(ax - 4, ay), (ax - gx + 8, ay)], fill=LIME, width=4); d.polygon([(ax - gx + 10, ay - 8), (ax - gx + 1, ay), (ax - gx + 10, ay + 8)], fill=LIME)
    d.text((60, 592), "Source: Paribu preliminary report on the Dec. 22, 2026 incident. Logo: Paribu, used for identification.", font=f(FR, 17), fill=PM)
    d.text((1140, 592), "PlainBTC", font=f(FB, 18), fill=LIME, anchor="rm")
    save(im, S2, "diagram-paribu-attack-chain-dec-2026.webp")

def s2_fact():
    im = vgrad((22, 24, 20), (12, 12, 12)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 10], fill=LIME)
    logo = paribu_logo(170)
    im.paste(logo, (60, 34), logo)
    d.text((256, 36), "HOT WALLET THEFT: KEY FIGURES FROM THE PRELIMINARY REPORT", font=f(FB, 23), fill=PW)
    d.text((256, 72), "Dec. 22, 2026 incident, findings published Dec. 26, 2026", font=f(FR, 19), fill=PM)
    tiles = [
        ("$13.58M", ["taken from the hot wallet", "in 39 unauthorized", "withdrawals"], LIME_L),
        ("214", ["unauthorized withdrawal", "records that were", "never signed"], PW),
        ("~37 min", ["from detecting the", "anomaly to full", "containment"], PW),
        ("~6,718 ETH", ["held unmoved in 17", "wallets since 00:38", "on Dec. 23"], LIME_L),
        (">50%", ["of the shortfall already", "replaced by Paribu", "from company funds"], PW),
        ("~12 min", ["span of the 39", "withdrawals, 22:24", "to 22:36 local time"], PW),
    ]
    for i, (big, lines, col) in enumerate(tiles):
        x = 60 + (i % 3) * 370; y = 130 + (i // 3) * 220
        d.rounded_rectangle([x, y, x + 340, y + 196], radius=14, fill=PP, outline=PL, width=2)
        d.rectangle([x, y + 20, x + 6, y + 176], fill=LIME)
        d.text((x + 26, y + 18), big, font=f(FB, 50), fill=col)
        for j, ln in enumerate(lines):
            d.text((x + 26, y + 92 + j * 30), ln, font=f(FR, 21), fill=(205, 205, 205))
    d.text((60, 590), "Logo: Paribu, used for identification.  Sources: Paribu preliminary report, Crypto Briefing, PANews", font=f(FR, 17), fill=PM)
    d.text((1140, 590), "PlainBTC", font=f(FB, 18), fill=LIME, anchor="rm")
    save(im, S2, "fact-paribu-report-key-numbers-dec-2026.webp")

if __name__ == "__main__":
    s1_chart(); s1_fact(); s2_chain(); s2_fact()
    print(year_changes())
