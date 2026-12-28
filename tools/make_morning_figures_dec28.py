#!/usr/bin/env python3
"""In-article figures for the Dec 28, 2026 morning articles (1200x630 webp):
Mt. Gox 34,358 BTC move, and Strategy pausing bitcoin purchases for STRC buybacks.

Usage: .venv/bin/python tools/make_morning_figures_dec28.py
Facts: Stalkchain, 99Bitcoins, The Block, mempool.space (Mt. Gox); Strategy Form 8-K Dec 28, 2026,
earlier Strategy 8-K filings, Bitcoin Magazine, Kraken OHLC (Strategy). No logos or photos.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
GOX = "mt-gox-moves-34358-bitcoin-1-66-billion-fresh-wallets-six-month-pause-dec-2026"
MSTR = "strategy-pauses-bitcoin-purchases-242-6-million-strc-buyback-dec-2026"

def f(p, s): return ImageFont.truetype(p, s)

def vgrad(top, bottom, w=1200, h=630):
    im = Image.new("RGB", (w, h)); d = ImageDraw.Draw(im)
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

def arrow(d, p0, p1, col, w=3):
    d.line([p0, p1], fill=col, width=w)
    import math
    a = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    L = 12
    d.polygon([p1, (p1[0] - L * math.cos(a - 0.45), p1[1] - L * math.sin(a - 0.45)),
               (p1[0] - L * math.cos(a + 0.45), p1[1] - L * math.sin(a + 0.45))], fill=col)

# ---------------- Mt. Gox ----------------
PLUM = (58, 20, 62); ROSE = (190, 60, 110); GOLD = (214, 160, 40); INK = (40, 26, 44)

def gox_flow():
    im = vgrad((253, 248, 240), (246, 236, 226)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 10], fill=PLUM)
    d.text((60, 34), "MT. GOX: 34,358 BTC MOVED INTO EIGHT NEW ADDRESSES", font=f(FB, 34), fill=PLUM)
    d.text((60, 84), "Dec. 28, 2026, 04:27 to 05:57 UTC. Wallets labeled by Arkham; the trustee has not commented.", font=f(FR, 21), fill=(120, 100, 110))
    # sources
    src = [("Wallet 1N7jw...", "24,051.76 BTC", "held since Dec. 5, 2024", 170),
           ("Wallet 14FEE...", "10,306.35 BTC", "held since Jun. 2, 2026", 350)]
    for name, amt, since, y in src:
        d.rounded_rectangle([60, y, 350, y + 130], radius=14, fill=PLUM)
        d.text((80, y + 16), name, font=f(FR, 20), fill=(230, 200, 220))
        d.text((80, y + 46), amt, font=f(FB, 32), fill=(255, 214, 120))
        d.text((80, y + 94), since, font=f(FR, 18), fill=(220, 200, 214))
    # middle node
    d.rounded_rectangle([440, 236, 640, 364], radius=60, fill=(255, 255, 255), outline=ROSE, width=3)
    d.text((540, 270), "12 transactions", font=f(FB, 21), fill=ROSE, anchor="mm")
    d.text((540, 300), "split into", font=f(FR, 19), fill=INK, anchor="mm")
    d.text((540, 328), "round lots", font=f(FR, 19), fill=INK, anchor="mm")
    arrow(d, (350, 235), (440, 275), ROSE)
    arrow(d, (350, 415), (440, 325), ROSE)
    # destinations
    lots = [("6,000.1 BTC", "tested with 0.001 BTC first"), ("6,000.1 BTC", "tested with 0.001 BTC first"),
            ("6,000.1 BTC", "tested with 0.001 BTC first"), ("4,250.1 BTC", "tested with 0.001 BTC first"),
            ("6,000.1 BTC", "tested with 0.001 BTC first"), ("6,000.1 BTC", "tested with 0.001 BTC first")]
    for i, (amt, sub) in enumerate(lots):
        col = i % 2; row = i // 2
        x = 720 + col * 225; y = 140 + row * 118
        d.rounded_rectangle([x, y, x + 210, y + 100], radius=12, fill=(255, 255, 255), outline=(222, 200, 206), width=2)
        d.rectangle([x, y + 14, x + 6, y + 86], fill=GOLD)
        d.text((x + 20, y + 14), "New address", font=f(FR, 17), fill=(130, 110, 120))
        d.text((x + 20, y + 38), amt, font=f(FB, 26), fill=PLUM)
        d.text((x + 20, y + 74), sub, font=f(FR, 13), fill=(130, 110, 120))
    arrow(d, (640, 300), (712, 300), GOLD, 4)
    # leftovers
    d.rounded_rectangle([440, 470, 1155, 560], radius=12, fill=(244, 232, 214), outline=(222, 200, 170), width=2)
    d.text((460, 484), "Two leftovers: 56.15 BTC and 51.36 BTC (no test payment)", font=f(FB, 19), fill=INK)
    d.text((460, 520), "None of the eight addresses had spent coins by 14:12 UTC (mempool.space)", font=f(FR, 16), fill=(110, 90, 100))
    d.text((60, 590), "Sources: Stalkchain on-chain trace, 99Bitcoins, The Block (Arkham data), mempool.space", font=f(FR, 17), fill=(120, 100, 110))
    d.text((1140, 590), "PlainBTC", font=f(FB, 18), fill=PLUM, anchor="rm")
    save(im, GOX, "flow-mt-gox-34358-btc-dec-2026.webp")

def gox_fact():
    im = vgrad((46, 16, 52), (28, 10, 34)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 10], fill=GOLD)
    d.text((60, 36), "MT. GOX MOVE, DEC. 28, 2026: THE NUMBERS", font=f(FB, 34), fill=(250, 240, 230))
    d.text((60, 86), "Moved is not sold: no receiving address had an exchange label or spent coins.", font=f(FR, 21), fill=(200, 176, 196))
    tiles = [
        ("34,358 BTC", "Moved from two Mt. Gox-linked", "wallets, about $1.66 billion", "Arkham data via The Block"),
        ("12", "Transactions between 04:27", "and 05:57 UTC, fees about $8.40", "Stalkchain, mempool.space"),
        ("6 round lots", "Five of 6,000.1 BTC and one of", "4,250.1 BTC, 34,250.6 BTC total", "Stalkchain, 99Bitcoins"),
        ("107.5 BTC", "Left over in two addresses:", "56.15 BTC and 51.36 BTC", "Stalkchain"),
        ("0", "Receiving addresses that had", "spent coins by 14:12 UTC", "mempool.space check"),
        ("28.813 BTC", "Left in Arkham-linked Mt. Gox", "wallets, if receivers are outside", "The Block, crypto.news"),
    ]
    for i, (big, l1, l2, src) in enumerate(tiles):
        x = 60 + (i % 3) * 370; y = 136 + (i // 3) * 216
        d.rounded_rectangle([x, y, x + 340, y + 192], radius=14, fill=(64, 26, 70), outline=(96, 46, 100), width=2)
        d.rectangle([x, y + 20, x + 6, y + 172], fill=GOLD)
        d.text((x + 26, y + 16), big, font=f(FB, 48), fill=(255, 214, 120))
        for ln in (l1, l2):
            assert d.textlength(ln, font=f(FR, 17)) < 300, ln
        d.text((x + 26, y + 88), l1, font=f(FR, 17), fill=(232, 220, 228))
        d.text((x + 26, y + 116), l2, font=f(FR, 17), fill=(232, 220, 228))
        d.text((x + 26, y + 152), src, font=f(FB, 17), fill=(206, 160, 196))
    d.text((60, 590), "Sources: The Block, Stalkchain, 99Bitcoins, mempool.space", font=f(FR, 17), fill=(200, 176, 196))
    d.text((1140, 590), "PlainBTC", font=f(FB, 18), fill=GOLD, anchor="rm")
    save(im, GOX, "fact-mt-gox-move-numbers-dec-2026.webp")

# ---------------- Strategy ----------------
FOREST = (18, 64, 52); MINT = (120, 200, 160); AMBER = (232, 150, 40)

def mstr_chart():
    im = vgrad((250, 250, 246), (236, 242, 236)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 10], fill=FOREST)
    d.text((60, 34), "STRATEGY: STRC BUYBACKS VS. BITCOIN SPENDING, BY WEEK", font=f(FB, 32), fill=FOREST)
    d.text((60, 82), "Millions of dollars, four weeks of SEC Form 8-K filings, Nov. 30 to Dec. 27, 2026", font=f(FR, 21), fill=(100, 116, 108))
    weeks = [("Nov 30 to Dec 6", 292.7, 24.1, "500 BTC"), ("Dec 7 to 13", 307.2, 23.8, "500 BTC"),
             ("Dec 14 to 20", 328.3, 68.3, "1,500 BTC"), ("Dec 21 to 27", 242.6, 0.0, "0 BTC")]
    x0, y0, y1 = 130, 150, 500
    maxv = 360
    for gv in range(0, 361, 90):
        y = y1 - (y1 - y0) * gv / maxv
        d.line([(x0, y), (1140, y)], fill=(214, 222, 216), width=2)
        d.text((x0 - 14, y), f"{gv}", font=f(FR, 18), fill=(110, 124, 116), anchor="rm")
    gw = (1140 - x0) / 4
    for i, (wk, strc, btc, bl) in enumerate(weeks):
        cx = x0 + gw * i + gw / 2
        bw = 80
        for j, (val, col) in enumerate([(strc, FOREST), (btc, AMBER)]):
            bx = cx - bw - 6 + j * (bw + 12)
            h = (y1 - y0) * val / maxv
            if val > 0:
                d.rectangle([bx, y1 - h, bx + bw, y1], fill=col)
            lab = f"{val:.1f}" if val else "0"
            d.text((bx + bw / 2, y1 - h - 10), lab, font=f(FB, 22), fill=col if val else (170, 90, 20), anchor="mb")
        d.text((cx, y1 + 14), wk, font=f(FB, 20), fill=(40, 56, 48), anchor="ma")
        d.text((cx, y1 + 42), "bought " + bl, font=f(FR, 18), fill=(100, 116, 108), anchor="ma")
    d.line([(x0, y1), (1140, y1)], fill=(120, 136, 128), width=3)
    # highlight last group
    cx = x0 + gw * 3 + gw / 2
    d.rounded_rectangle([cx - gw / 2 + 14, y0 - 16, cx + gw / 2 - 14, y1 + 70], radius=12, outline=AMBER, width=3)
    d.rectangle([130, 118, 148, 136], fill=FOREST); d.text((156, 116), "STRC buybacks", font=f(FR, 18), fill=(40, 56, 48))
    d.rectangle([310, 118, 328, 136], fill=AMBER); d.text((336, 116), "Bitcoin purchases", font=f(FR, 18), fill=(40, 56, 48))
    d.text((60, 592), "Sources: Strategy Inc. Form 8-K filings (SEC), Dec. 7, 14, 21 and 28, 2026; Bitcoin Magazine", font=f(FR, 17), fill=(100, 116, 108))
    d.text((1140, 592), "PlainBTC", font=f(FB, 18), fill=FOREST, anchor="rm")
    save(im, MSTR, "chart-strategy-strc-vs-bitcoin-weekly-dec-2026.webp")

def mstr_fact():
    im = Image.new("RGB", (1200, 630), (252, 250, 244)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 16, 630], fill=AMBER)
    d.text((60, 36), "STRATEGY'S WEEK IN ITS DEC. 28, 2026 FORM 8-K", font=f(FB, 34), fill=(30, 40, 36))
    d.text((60, 86), "Period Dec. 21 to Dec. 27, 2026. \"No bitcoin purchases or sales were made this week.\"", font=f(FR, 21), fill=(110, 112, 104))
    # allocation bar of $300.0M
    bx0, bx1, by0, by1 = 60, 1140, 140, 210
    w = bx1 - bx0
    ws = round(w * 242.6 / 300.0)
    d.text((60, 140 - 0), "", font=f(FR, 10))
    d.rounded_rectangle([bx0, by0, bx0 + ws, by1], radius=8, fill=FOREST)
    d.rounded_rectangle([bx0 + ws + 3, by0, bx1, by1], radius=8, fill=(70, 120, 170))
    d.text((bx0 + 20, (by0 + by1) / 2), "$242.6M to STRC buybacks (about 81%)", font=f(FB, 24), fill=(255, 255, 255), anchor="lm")
    d.text((bx1 - 14, (by0 + by1) / 2), "$57.4M", font=f(FB, 22), fill=(255, 255, 255), anchor="rm")
    d.text((bx0, by1 + 10), "How the $300.0M net proceeds from 4,870,765 MSTR shares were used. Blue: USD Cash.", font=f(FR, 18), fill=(110, 112, 104))
    tiles = [
        ("855,000 BTC", "Holdings unchanged, bought for", "$64.42B, average $75,340 per BTC"),
        ("2,477,886", "STRC shares repurchased for", "$242.6M, about $97.91 per share"),
        ("$722.5M", "Still available under the preferred", "stock repurchase program"),
        ("$4.78B", "USD Reserve $3.64B plus USD", "Cash $1.14B, as of Dec. 27"),
    ]
    for i, (big, l1, l2) in enumerate(tiles):
        x = 60 + (i % 2) * 550; y = 270 + (i // 2) * 150
        d.rounded_rectangle([x, y, x + 530, y + 132], radius=14, fill=(255, 255, 255), outline=(222, 218, 206), width=2)
        d.text((x + 24, y + 14), big, font=f(FB, 38), fill=FOREST if i != 1 else (190, 110, 20))
        d.text((x + 24, y + 72), l1, font=f(FR, 18), fill=(50, 56, 52))
        d.text((x + 24, y + 98), l2, font=f(FR, 18), fill=(50, 56, 52))
    d.text((60, 590), "Sources: Strategy Inc. Form 8-K filed Dec. 28, 2026 (SEC EDGAR); average STRC price per Bitcoin Magazine", font=f(FR, 17), fill=(110, 112, 104))
    d.text((1140, 590), "PlainBTC", font=f(FB, 18), fill=FOREST, anchor="rm")
    save(im, MSTR, "fact-strategy-week-8k-dec-2026.webp")

if __name__ == "__main__":
    gox_flow(); gox_fact(); mstr_chart(); mstr_fact()
