#!/usr/bin/env python3
"""In-article figures for the Dec 26, 2026 evening articles (1200x630 webp).

Usage: .venv/bin/python tools/make_evening_figures_dec26.py
Only figures reported by WSJ (via The Block), The Block, CNBC, Decrypt, Symantec and the U.S. DOJ are drawn.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
S1 = "north-korean-hackers-breached-binance-executives-ai-video-scams-dec-2026"
S2 = "uae-firm-exits-49-percent-world-liberty-financial-proposed-bank-dec-2026"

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

# ---------- Story 1 ----------
def s1_chart():
    bg = (8, 30, 38); panel = (12, 42, 50); teal = (45, 212, 191); white = (241, 245, 249); slate = (148, 163, 184)
    im = vgrad((6, 34, 42), (14, 22, 31)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 10], fill=teal)
    d.text((60, 40), "AI CHATBOT USE BY NORTH KOREAN HACKERS", font=f(FB, 34), fill=white)
    d.text((60, 92), "Separate days visited over one year, from the browsing history reviewed by WSJ", font=f(FR, 22), fill=slate)
    rows = [("Google Gemini", 121, (45, 212, 191)), ("ChatGPT", 107, (20, 184, 166)), ("Claude", 49, (13, 148, 136)), ("Grok", 39, (82, 120, 130))]
    x0, maxw = 330, 680
    for gx in range(0, 151, 30):
        x = x0 + gx / 150 * maxw
        d.line([(x, 150), (x, 520)], fill=(22, 56, 64), width=2)
        d.text((x, 530), str(gx), font=f(FR, 18), fill=slate, anchor="mt")
    for i, (name, val, col) in enumerate(rows):
        y = 170 + i * 88
        d.text((300, y + 30), name, font=f(FB, 28), fill=white, anchor="rm")
        bw = val / 150 * maxw
        d.rounded_rectangle([x0, y, x0 + bw, y + 60], radius=8, fill=col)
        d.text((x0 + bw + 16, y + 30), f"{val} days", font=f(FB, 28), fill=teal if i == 0 else white, anchor="lm")
    d.text((60, 590), "Gemini was the hackers' most visited site after Google Search.  Source: WSJ via The Block", font=f(FR, 19), fill=slate)
    d.text((1140, 590), "PlainBTC", font=f(FB, 19), fill=teal, anchor="ra")
    save(im, S1, "chart-ai-chatbot-days-visited-north-korean-hackers-dec-2026.webp")

def s1_fact():
    teal = (45, 212, 191); white = (241, 245, 249); slate = (148, 163, 184); panel = (12, 40, 48); line = (32, 70, 78)
    amber = (251, 191, 36); red = (248, 113, 113)
    im = vgrad((7, 32, 40), (16, 24, 33)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 10], fill=teal)
    d.text((60, 38), "BINANCE STAFF BREACHES AND THE FACESTEALER SCHEME", font=f(FB, 32), fill=white)
    d.text((60, 86), "Key figures reported by WSJ, Symantec and the U.S. Justice Department", font=f(FR, 21), fill=slate)
    tiles = [
        ("5+", ["Binance employees", "compromised, including", "2 executives"], teal),
        ("1,400+", ["victims whose stolen", "files WSJ reviewed"], teal),
        (">$400M", ["in crypto netted in", "18 months, per the DOJ", "(FaceStealer)"], amber),
        ("50+", ["new victims added in", "the server's final", "week"], red),
    ]
    for i, (big, lines, col) in enumerate(tiles):
        x = 60 + i * 275
        d.rounded_rectangle([x, 140, x + 255, 330], radius=14, fill=panel, outline=line, width=2)
        d.rectangle([x, 160, x + 6, 310], fill=col)
        d.text((x + 26, 156), big, font=f(FB, 50), fill=col)
        for j, ln in enumerate(lines):
            d.text((x + 26, 232 + j * 26), ln, font=f(FR, 18), fill=white)
    # timeline
    d.rounded_rectangle([60, 360, 1140, 560], radius=14, fill=panel, outline=line, width=2)
    d.text((84, 376), "TIMELINE", font=f(FB, 18), fill=teal)
    y = 470
    d.line([(140, y), (1060, y)], fill=line, width=4)
    pts = [
        (170, "Nearly a year ago", "Breaches of Binance staff", "computers begin (WSJ)", slate),
        (470, "Oct. 29, 2026", "Separate group TraderTraitor", "steals about $6.3B from Binance", amber),
        (760, "Nov. 12, 2026", "DOJ announces seizure of", "FaceStealer cloud infrastructure", teal),
        (1030, "Dec. 12, 2026", "Server reviewed by WSJ", "goes offline", red),
    ]
    for x, date, l1, l2, col in pts:
        d.ellipse([x - 12, y - 12, x + 12, y + 12], fill=col)
        d.text((x, y - 26), date, font=f(FB, 19), fill=white, anchor="mb")
        d.text((x, y + 24), l1, font=f(FR, 16), fill=slate, anchor="mt")
        d.text((x, y + 46), l2, font=f(FR, 16), fill=slate, anchor="mt")
    d.text((60, 590), "Sources: WSJ via The Block, Symantec, U.S. Department of Justice", font=f(FR, 19), fill=slate)
    d.text((1140, 590), "PlainBTC", font=f(FB, 19), fill=teal, anchor="ra")
    save(im, S1, "fact-binance-breaches-facestealer-timeline-dec-2026.webp")

# ---------- Story 2 ----------
NAVY = (23, 37, 84); GOLD = (184, 142, 47); INK = (30, 41, 59); SLATE = (100, 116, 139); BD = (222, 212, 188)

def s2_flow():
    im = vgrad((252, 250, 244), (243, 238, 225)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 10], fill=NAVY); d.rectangle([0, 10, 1200, 15], fill=GOLD)
    d.text((60, 40), "UAE-BACKED FIRM EXITS WORLD LIBERTY FINANCIAL", font=f(FB, 34), fill=NAVY)
    d.text((60, 92), "Aryam Investment 1 gives up its 49% stakes, as reported by WSJ, CNBC and Decrypt", font=f(FR, 22), fill=SLATE)
    d.rounded_rectangle([60, 150, 420, 400], radius=16, fill=NAVY)
    d.text((86, 170), "ARYAM INVESTMENT 1", font=f(FB, 20), fill=(222, 190, 110))
    d.text((86, 205), "49%", font=f(FB, 84), fill=(255, 255, 255))
    d.text((86, 310), "stake in World Liberty Financial", font=f(FR, 20), fill=(226, 232, 240))
    d.text((86, 340), "bought for $500 million", font=f(FB, 22), fill=(255, 255, 255))
    d.text((86, 370), "4 days before Jan. 2025 inauguration", font=f(FR, 17), fill=(203, 213, 225))
    d.line([(430, 275), (500, 275)], fill=GOLD, width=6)
    d.polygon([(500, 260), (524, 275), (500, 290)], fill=GOLD)
    d.text((477, 240), "donated", font=f(FB, 18), fill=GOLD, anchor="mm")
    d.rounded_rectangle([536, 150, 1140, 400], radius=16, fill=(255, 255, 255), outline=GOLD, width=3)
    d.text((562, 170), "U.S. HEALTH AND EDUCATION TRUST", font=f(FB, 24), fill=GOLD)
    d.text((562, 208), "Former Sen. Tom Harkin oversees payouts, unpaid", font=f(FR, 19), fill=INK)
    bens = ["Beacon College (Florida)", "Buck Institute (California)", "Drake University (Iowa)", "USS Iowa museum (Los Angeles)"]
    for i, b in enumerate(bens):
        x = 562 + (i % 2) * 285; y = 252 + (i // 2) * 66
        d.rounded_rectangle([x, y, x + 270, y + 52], radius=10, fill=(250, 245, 230), outline=BD, width=2)
        d.ellipse([x + 16, y + 21, x + 28, y + 33], fill=GOLD)
        d.text((x + 40, y + 26), b, font=f(FB, 17), fill=NAVY, anchor="lm")
    d.rounded_rectangle([60, 425, 1140, 560], radius=16, fill=(255, 255, 255), outline=BD, width=2)
    d.text((86, 442), "ALSO EXITED: 49% OF THE PROPOSED BANK'S PARENT", font=f(FB, 20), fill=GOLD)
    d.text((86, 478), "CNBC reported the Emirati investors also left the parent of World Liberty's proposed national trust bank.", font=f(FR, 20), fill=INK)
    d.text((86, 510), "\"The UAE investors are fully exited, bank included.\" The trust company got OCC conditional approval in Aug. 2026.", font=f(FR, 19), fill=SLATE)
    d.text((60, 590), "Sources: WSJ via The Block, CNBC, Decrypt", font=f(FR, 19), fill=SLATE)
    d.text((1140, 590), "PlainBTC", font=f(FB, 19), fill=NAVY, anchor="ra")
    save(im, S2, "fact-uae-stake-exit-health-education-trust-dec-2026.webp")

def s2_timeline():
    im = vgrad((252, 250, 244), (243, 238, 225)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 10], fill=NAVY); d.rectangle([0, 10, 1200, 15], fill=GOLD)
    d.text((60, 40), "WORLD LIBERTY FINANCIAL: KEY DATES AND FIGURES", font=f(FB, 34), fill=NAVY)
    d.text((60, 92), "From the $500 million UAE-backed investment to the December 2026 exit", font=f(FR, 22), fill=SLATE)
    items = [
        ("Jan. 2025", "$500M for 49%", ["Aryam Investment 1", "agrees to pay $500M", "for 49% of World", "Liberty, 4 days before", "Trump's second", "inauguration"]),
        ("May 2025", "AI chip deal", ["U.S. agrees to let the", "UAE buy up to 500,000", "advanced AI chips a", "year; White House", "denies any link to", "the stake"]),
        ("Aug. 2026", "OCC approval", ["World Liberty Trust", "Company gets", "preliminary conditional", "OCC approval; it plans", "to issue and redeem", "USD1"]),
        ("Dec. 2026", "49% stakes exited", ["Stake donated to U.S.", "Health and Education", "Trust (Dec. 23); bank", "parent stake exit", "reported Dec. 24"]),
        ("Jan. 4, 2027", "Senate deadline", ["Deadline Sen.", "Blumenthal set in a", "Nov. 5 letter for World", "Liberty to turn over", "records to Senate", "investigators"]),
    ]
    n = len(items); w = 204; gap = 18
    x_start = 60
    yline = 190
    d.line([(x_start + 30, yline), (1140 - 30, yline)], fill=GOLD, width=4)
    for i, (date, head, lines) in enumerate(items):
        x = x_start + i * (w + gap)
        cx = x + w / 2
        d.ellipse([cx - 13, yline - 13, cx + 13, yline + 13], fill=NAVY, outline=GOLD, width=3)
        d.rounded_rectangle([x, 225, x + w, 545], radius=14, fill=(255, 255, 255), outline=BD, width=2)
        d.rectangle([x, 225, x + w, 231], fill=GOLD if i % 2 else NAVY)
        d.text((x + 16, 246), date, font=f(FB, 22), fill=GOLD)
        d.text((x + 16, 282), head, font=f(FB, 19), fill=NAVY)
        for j, ln in enumerate(lines):
            d.text((x + 16, 322 + j * 28), ln, font=f(FR, 16), fill=INK)
    d.text((60, 590), "Sources: WSJ via The Block, CNBC, Decrypt", font=f(FR, 19), fill=SLATE)
    d.text((1140, 590), "PlainBTC", font=f(FB, 19), fill=NAVY, anchor="ra")
    save(im, S2, "timeline-world-liberty-uae-stake-occ-trust-dec-2026.webp")

if __name__ == "__main__":
    s1_chart(); s1_fact(); s2_flow(); s2_timeline()
