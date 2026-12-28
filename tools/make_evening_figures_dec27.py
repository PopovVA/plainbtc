#!/usr/bin/env python3
"""In-article figures for the Dec 27, 2026 evening article on the Antarctic Wallet hack (1200x630 webp).

Usage: .venv/bin/python tools/make_evening_figures_dec27.py
All figures are cited from PublicAML, Bitquery and Anceta Research (via Stalkchain) and 99Bitcoins. No logos or photos.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SLUG = "antarctic-wallet-hack-plans-reopen-24-hours-restore-balances-dec-2026"

def f(p, s): return ImageFont.truetype(p, s)

def vgrad(top, bottom, w=1200, h=630):
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / (h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    return im

def save(im, name):
    out = ROOT / "assets" / "img" / SLUG
    out.mkdir(parents=True, exist_ok=True)
    p = out / name
    im.save(p, "WEBP", quality=86, method=6)
    print(p.relative_to(ROOT), p.stat().st_size, "bytes")

INK = (24, 32, 44); PAPER = (247, 244, 238); MUTED = (110, 112, 120)
TEAL = (15, 118, 110); CORAL = (200, 70, 52); NAVY = (30, 58, 95); GREEN = (21, 128, 61)

def timeline():
    im = vgrad((250, 248, 243), (240, 236, 228)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 10], fill=TEAL)
    d.text((60, 36), "ANTARCTIC WALLET HACK: WHAT HAPPENED, AND WHEN", font=f(FB, 34), fill=INK)
    d.text((60, 86), "Company statements and on-chain findings, all times UTC", font=f(FR, 22), fill=MUTED)
    rows = [
        ("Dec 26", "04:59", "First unauthorized transfers leave the service's wallets on TRON", "PublicAML", TEAL),
        ("Dec 26", "07:26", 'Company reports a "technical failure", says funds are "completely safe"', "Company post", CORAL),
        ("Dec 26", "08:05", "Second wave empties 4,032 deposit addresses on TON of 484,883 USDT", "Anceta Research", CORAL),
        ("Dec 26", "11:12", "CEO confirms a hack of internal systems, promises full compensation", "CEO statement", NAVY),
        ("Dec 27", "16:11", "Company plans to reopen within 24 hours, log-ins and balances first", "Company post", GREEN),
    ]
    x_line = 300
    d.line([(x_line, 150), (x_line, 540)], fill=(200, 196, 186), width=4)
    for i, (day, t, txt, src, col) in enumerate(rows):
        y = 160 + i * 80
        d.text((x_line - 30, y + 22), day, font=f(FR, 20), fill=MUTED, anchor="rm")
        d.text((x_line - 30, y + 48), t, font=f(FB, 26), fill=col, anchor="rm")
        d.ellipse([x_line - 13, y + 25, x_line + 13, y + 51], fill=col, outline=PAPER, width=3)
        d.rounded_rectangle([x_line + 36, y, 1160, y + 68], radius=12, fill=(255, 255, 255), outline=(222, 216, 206), width=2)
        d.rectangle([x_line + 36, y + 12, x_line + 42, y + 56], fill=col)
        assert d.textlength(txt, font=f(FB, 19)) < 1160 - (x_line + 60) - 16, txt
        d.text((x_line + 60, y + 12), txt, font=f(FB, 19), fill=INK)
        d.text((x_line + 60, y + 40), "Source: " + src, font=f(FR, 17), fill=MUTED)
    d.text((60, 590), "Sources: PublicAML, Anceta Research via Stalkchain, 99Bitcoins", font=f(FR, 17), fill=MUTED)
    d.text((1140, 590), "PlainBTC", font=f(FB, 18), fill=TEAL, anchor="rm")
    save(im, "timeline-antarctic-wallet-hack-dec-2026.webp")

def fact():
    im = vgrad((28, 36, 50), (16, 22, 32)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1200, 10], fill=(94, 200, 190))
    d.text((60, 36), "HOW MUCH WAS TAKEN? ON-CHAIN LOSS ESTIMATES", font=f(FB, 34), fill=(240, 244, 248))
    d.text((60, 84), "Antarctic Wallet hack, Dec. 26, 2026. The company has not published a loss figure.", font=f(FR, 21), fill=(160, 172, 186))
    tiles = [
        ("~1,565 ETH", "Received by the thief's main", "Ethereum wallet, about $2.5M", "PublicAML"),
        ("$2.4M+", "Taken across eight networks,", "starting at 04:59 UTC on Dec. 26", "Bitquery"),
        ("~$3.14M", "Both waves: ~$2.65M from", "wallets, 484,883 USDT on TON", "Anceta Research"),
        ("4,032", "TON deposit addresses emptied", "08:05 UTC, after the 'safe' post", "Anceta Research"),
        ("913.5 ETH", "Sent from the main wallet to 55", "addresses, 06:03 to 10:10 UTC", "PublicAML"),
        ("28.11 BTC", "Paid out of Relay bridge for", "884.7 ETH, to two BTC wallets", "PublicAML"),
    ]
    for i, (big, l1, l2, src) in enumerate(tiles):
        x = 60 + (i % 3) * 370; y = 136 + (i // 3) * 216
        d.rounded_rectangle([x, y, x + 340, y + 192], radius=14, fill=(36, 46, 62), outline=(60, 74, 94), width=2)
        d.rectangle([x, y + 20, x + 6, y + 172], fill=(94, 200, 190))
        d.text((x + 26, y + 16), big, font=f(FB, 50), fill=(140, 226, 216))
        for ln in (l1, l2):
            assert d.textlength(ln, font=f(FR, 16)) < 340 - 26 - 14, ln
        d.text((x + 26, y + 88), l1, font=f(FR, 16), fill=(214, 220, 228))
        d.text((x + 26, y + 116), l2, font=f(FR, 16), fill=(214, 220, 228))
        d.text((x + 26, y + 152), src, font=f(FB, 18), fill=(150, 164, 180))
    d.text((60, 590), "Sources: PublicAML; Bitquery and Anceta Research via Stalkchain", font=f(FR, 17), fill=(150, 164, 180))
    d.text((1140, 590), "PlainBTC", font=f(FB, 18), fill=(94, 200, 190), anchor="rm")
    save(im, "fact-antarctic-wallet-loss-estimates-dec-2026.webp")

if __name__ == "__main__":
    timeline(); fact()
