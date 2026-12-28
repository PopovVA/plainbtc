#!/usr/bin/env python3
"""In-article figures for the Dec 28, 2026 afternoon articles (1200x630 webp):
BitMine $27 million buyback, and Vietnam's first crypto exchange license (SCEX).

Usage: .venv/bin/python tools/make_afternoon_figures_dec28.py
Facts: BitMine press release (Exhibit 99.1 to Form 8-K, Dec. 28, 2026), Unchained, CryptoPotato;
VietnamPlus (VNA), Cointelegraph, Stalkchain, The Block. No logos or photos.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BMNR = "bitmine-buys-back-27-million-stock-eth-holdings-6-117-million-dec-2026"
VN = "vietnam-grants-first-crypto-exchange-license-scex-dec-2026"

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

# ---------------- BitMine ----------------
INDIGO = (46, 42, 120); VIOLET = (118, 104, 220); LILAC = (236, 234, 250); CORAL = (226, 96, 84)

def bmnr_timeline():
    im = vgrad((247, 246, 253), (234, 232, 248)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 10], fill=INDIGO)
    d.text((60, 34), "BITMINE: FROM BUYING ETH TO BUYING BACK ITS OWN STOCK", font=f(FB, 33), fill=INDIGO)
    d.text((60, 84), "Weekly holdings updates and company statements, December 2026.", font=f(FR, 21), fill=(100, 96, 140))
    steps = [
        ("Dec. 20", "6,115,953 ETH", "Added 6,548 ETH", "Reached 5% of ETH supply", False),
        ("Dec. 21", "Tom Lee confirms", "last week's buy was", "BitMine's final ETH purchase", False),
        ("Dec. 27", "6,117,059 ETH", "Holdings up 1,106 ETH", "No purchase figure listed", True),
        ("Dec. 28", "$27.0M buyback", "About 2 million BMNR", "shares at $13.48 average", True),
    ]
    n = len(steps); x0 = 70; gap = 20
    w = (1200 - 2 * x0 - gap * (n - 1)) / n
    y0, y1 = 170, 500
    d.line([(x0 + w / 2, 150), (1200 - x0 - w / 2, 150)], fill=VIOLET, width=4)
    for i, (dt, big, l1, l2, hi) in enumerate(steps):
        x = x0 + i * (w + gap)
        cx = x + w / 2
        d.ellipse([cx - 13, 137, cx + 13, 163], fill=CORAL if hi else VIOLET, outline=(255, 255, 255), width=3)
        d.rounded_rectangle([x, y0, x + w, y1], radius=16, fill=(255, 255, 255), outline=CORAL if hi else (206, 202, 236), width=3 if hi else 2)
        d.text((cx, y0 + 22), dt + ", 2026", font=f(FB, 24), fill=CORAL if hi else INDIGO, anchor="ma")
        d.line([(x + 24, y0 + 66), (x + w - 24, y0 + 66)], fill=(222, 220, 240), width=2)
        # wrap big
        d.text((cx, y0 + 90), big, font=f(FB, 25 if len(big) < 16 else 22), fill=INDIGO, anchor="ma")
        d.text((cx, y0 + 150), l1, font=f(FR, 19), fill=(60, 58, 90), anchor="ma")
        # l2 may be long: split if needed
        words = l2.split(); lines = []; cur = ""
        for wd in words:
            t = (cur + " " + wd).strip()
            if d.textlength(t, font=f(FR, 19)) > w - 30:
                lines.append(cur); cur = wd
            else:
                cur = t
        lines.append(cur)
        for k, ln in enumerate(lines):
            d.text((cx, y0 + 180 + k * 28), ln, font=f(FR, 19), fill=(60, 58, 90), anchor="ma")
    d.rounded_rectangle([70, 522, 1130, 570], radius=10, fill=LILAC)
    d.text((600, 546), "Cash and marketable securities: $211 million (Dec. 20) to $185 million (Dec. 27)", font=f(FB, 21), fill=INDIGO, anchor="mm")
    d.text((60, 592), "Sources: BitMine press release, Exhibit 99.1 to Form 8-K, Dec. 28, 2026 (SEC); Unchained; CoinDesk", font=f(FR, 17), fill=(100, 96, 140))
    d.text((1140, 592), "PlainBTC", font=f(FB, 18), fill=INDIGO, anchor="rm")
    save(im, BMNR, "timeline-bitmine-buying-to-buybacks-dec-2026.webp")

def bmnr_fact():
    im = Image.new("RGB", (1200, 630), (28, 26, 70)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 10], fill=(160, 146, 255))
    d.text((60, 36), "BITMINE'S DEC. 28, 2026 HOLDINGS UPDATE", font=f(FB, 34), fill=(240, 238, 255))
    d.text((60, 86), "Figures as of Dec. 27, 2026, 8:30 p.m. ET. ETH marked at $1,570 (Coinbase).", font=f(FR, 21), fill=(176, 172, 220))
    tiles = [
        ("6,117,059 ETH", "Held by BitMine, 5.00% of the", "122.3 million ETH supply"),
        ("$26,960,700", "Spent buying back about 2 million", "BMNR shares at $13.48 average"),
        ("$547.3M", "Common stock bought back in 2026:", "35.1 million shares at $15.58"),
        ("$218,387", "Spent on 2,266 shares of 9.50%", "preferred stock BMNP at $96.38"),
        ("5,227,037 ETH", "Staked (85% of holdings), about", "$211M projected yearly rewards"),
        ("$10.1B", "Crypto, cash, securities and", "early-stage stakes combined"),
    ]
    for i, (big, l1, l2) in enumerate(tiles):
        x = 60 + (i % 3) * 365; y = 140 + (i // 3) * 215
        d.rounded_rectangle([x, y, x + 345, y + 195], radius=16, fill=(42, 39, 98), outline=(80, 74, 150), width=2)
        d.text((x + 22, y + 22), big, font=f(FB, 36), fill=(255, 206, 120) if i in (1, 3) else (170, 160, 255))
        d.text((x + 22, y + 100), l1, font=f(FR, 19), fill=(226, 224, 246))
        d.text((x + 22, y + 130), l2, font=f(FR, 19), fill=(226, 224, 246))
    d.text((60, 590), "Source: BitMine Immersion Technologies press release, Exhibit 99.1 to Form 8-K, Dec. 28, 2026 (SEC EDGAR)", font=f(FR, 17), fill=(176, 172, 220))
    d.text((1140, 590), "PlainBTC", font=f(FB, 18), fill=(240, 238, 255), anchor="rm")
    save(im, BMNR, "fact-bitmine-holdings-update-dec-2026.webp")

# ---------------- Vietnam ----------------
RED = (150, 22, 30); GOLD = (214, 160, 40); CREAM = (255, 250, 238); TEAL = (20, 110, 110)

def vn_license():
    im = Image.new("RGB", (1200, 630), CREAM); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 630], outline=RED, width=0)
    d.rectangle([30, 30, 1170, 600], outline=RED, width=4)
    d.rectangle([42, 42, 1158, 588], outline=GOLD, width=2)
    d.text((600, 70), "LICENSE No. 01/GP-BTC", font=f(FB, 44), fill=RED, anchor="ma")
    d.text((600, 130), "Vietnam's first license to organize a crypto asset trading market", font=f(FR, 24), fill=(90, 60, 50), anchor="ma")
    d.line([(300, 172), (900, 172)], fill=GOLD, width=3)
    rows = [
        ("Holder", "Sacom Crypto Asset Exchange (SCEX), Ho Chi Minh City"),
        ("Signed", "Dec. 24, 2026, by the State Securities Commission chair"),
        ("Signed for", "The Minister of Finance; in force the same day"),
        ("Framework", "Pilot under Government Resolution No. 05/2025/NQ-CP"),
        ("Charter capital", "VND 10 trillion (about $385 million)"),
    ]
    y = 196
    for k, v in rows:
        d.text((90, y), k, font=f(FB, 23), fill=RED)
        d.text((330, y), v, font=f(FR, 23), fill=(50, 40, 40))
        y += 46
    d.text((90, y + 8), "Permitted", font=f(FB, 23), fill=RED)
    d.text((90, y + 38), "activities", font=f(FB, 23), fill=RED)
    acts = ["Organizing crypto\nasset trading", "Proprietary\ntrading", "Custody\nservices", "Platforms for\ncrypto issuance"]
    for i, a in enumerate(acts):
        x = 330 + i * 205
        d.rounded_rectangle([x, y, x + 190, y + 78], radius=10, fill=(255, 255, 255), outline=TEAL, width=2)
        l1, l2 = a.split("\n")
        d.text((x + 95, y + 16), l1, font=f(FB, 18), fill=TEAL, anchor="ma")
        d.text((x + 95, y + 44), l2, font=f(FB, 18), fill=TEAL, anchor="ma")
    d.text((600, 556), "Sources: VietnamPlus (Vietnam News Agency), Cointelegraph, Stalkchain, The Block, Dec. 28, 2026", font=f(FR, 17), fill=(120, 90, 80), anchor="ma")
    save(im, VN, "fact-scex-license-01-gp-btc-dec-2026.webp")

def vn_timeline():
    im = vgrad((18, 70, 74), (10, 44, 50)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 10], fill=GOLD)
    d.text((60, 34), "VIETNAM'S CRYPTO PILOT: KEY DATES", font=f(FB, 34), fill=(255, 244, 220))
    d.text((60, 84), "From the pilot rules to the first license and the six-month grace period for offshore trading", font=f(FR, 21), fill=(170, 210, 206))
    items = [
        ("Sep. 9, 2025", "Resolution 05", "Government sets the rules", "for the crypto pilot"),
        ("Sep. 30, 2025", "LPEX founded", "Later renamed SCEX", "in April 2026"),
        ("Oct. 22, 2026", "Security plan OK", "Level-4 security plan approved", "by cybersecurity department"),
        ("Dec. 24, 2026", "License 01/GP-BTC", "SCEX becomes the first", "licensed crypto exchange"),
        ("Dec. 28, 2026", "Announced", "SCEX announces the license;", "launch date not yet set"),
        ("About Jun. 24, 2027", "Grace period ends", "Offshore trading may bring", "penalties (our count)"),
    ]
    x0, x1, yline = 110, 1090, 300
    d.line([(x0, yline), (x1, yline)], fill=GOLD, width=4)
    n = len(items)
    for i, (dt, big, l1, l2) in enumerate(items):
        cx = x0 + (x1 - x0) * i / (n - 1)
        last = i == n - 1
        d.ellipse([cx - 14, yline - 14, cx + 14, yline + 14], fill=(240, 110, 90) if last else GOLD, outline=(255, 255, 255), width=3)
        up = i % 2 == 0
        d.text((cx, yline - 40 if up else yline + 40), dt, font=f(FB, 20), fill=(255, 214, 120), anchor="mb" if up else "mt")
        ty = yline - 150 if up else yline + 76
        d.text((cx, ty), big, font=f(FB, 21), fill=(255, 255, 255), anchor="mt")
        d.text((cx, ty + 32), l1, font=f(FR, 15), fill=(190, 222, 218), anchor="mt")
        d.text((cx, ty + 54), l2, font=f(FR, 15), fill=(190, 222, 218), anchor="mt")
    d.rounded_rectangle([60, 520, 1140, 566], radius=10, fill=(26, 90, 92))
    d.text((600, 543), "SCEX simulator: 22,000+ accounts in 48 hours, 60,000+ participants after three months (company figures)", font=f(FB, 19), fill=(255, 244, 220), anchor="mm")
    d.text((60, 590), "Sources: VietnamPlus (VNA), Stalkchain (Resolution 05 text, VietnamNet), Cointelegraph", font=f(FR, 17), fill=(170, 210, 206))
    d.text((1140, 590), "PlainBTC", font=f(FB, 18), fill=(255, 244, 220), anchor="rm")
    save(im, VN, "timeline-vietnam-crypto-pilot-dec-2026.webp")

if __name__ == "__main__":
    bmnr_timeline(); bmnr_fact(); vn_license(); vn_timeline()
