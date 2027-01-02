#!/usr/bin/env python3
"""Generate distinct 640x360 homepage card thumbnails for PlainBTC.

Topical thumbs from freely-licensed imagery (Wikimedia / U.S. government
public-domain works) and charts from real public market data (Kraken OHLC).
Article titles are NOT baked into the image.

Usage:
  .venv/bin/python tools/make_card_thumbs.py --all
  .venv/bin/python tools/make_card_thumbs.py <slug> [...]
  .venv/bin/python tools/make_card_thumbs.py --og [--all | <slug> ...]

Writes assets/img/<slug>/{thumb.webp,thumb.jpg,thumb.credits.json}
Unknown slugs: first mid-article figure. build_i18n falls back to OG if missing.

--og renders the SAME designs natively at 1200x630 (S=1.875, no upscaling) as the
per-article link preview assets/og/<slug>-v2.jpg used for og:image / twitter:image.
Builders therefore draw in 640x360 design units: use Draw(...) (not ImageDraw.Draw),
sz((w, h)) for Image.new / paste positions / resize, font(), paste_contain(), dw(im).
Crop coordinates on source images stay in source pixels.
"""
from __future__ import annotations

import argparse, io, json, re, ssl, sys, urllib.request
from datetime import datetime, timezone
from pathlib import Path

import cairosvg
import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
IMG = ROOT / "assets" / "img"
I18N = ROOT / "i18n" / "content"
CACHE = Path("/tmp/thumb-src"); CACHE.mkdir(parents=True, exist_ok=True)
W, H = 640, 360          # design units: every thumb_* builder draws in this 640x360 space
S = 1.0                  # render scale; --og renders the same designs natively at S=1.875 (1200x675)
OG_W, OG_H = 1200, 630   # link-preview size (X / Facebook)
OG_DIR = ROOT / "assets" / "og"
OG_SUFFIX = "-v2"
DATA_END = None          # --og: freeze live market data at the thumb's original "generated" time        # bump when previews change so X/Facebook refetch instead of using cached cards
UA = {"User-Agent": "PlainBTCThumbBot/1.0 (editorial thumbs; https://plainbtc.com)"}
CTX = ssl.create_default_context()
BG, NAVY, ORANGE = (15, 20, 28), (11, 22, 48), (247, 147, 26)
WHITE, MUTED, ACCENT = (255, 255, 255), (148, 163, 184), (59, 130, 246)
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

def font(path, size):
    try: return ImageFont.truetype(path, max(1, round(size * S)))
    except OSError: return ImageFont.load_default()

def fetch(url: str, dest: Path) -> Path:
    png_dest = dest.with_suffix(".png") if dest.suffix.lower() == ".svg" else dest
    if png_dest.exists() and png_dest.stat().st_size > 500:
        return png_dest
    if dest.exists() and dest.suffix.lower() != ".svg" and dest.stat().st_size > 500:
        return dest
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=90, context=CTX) as r:
        data = r.read()
    if dest.suffix.lower() == ".svg" or url.lower().endswith(".svg") or b"<svg" in data[:300].lower():
        cairosvg.svg2png(bytestring=data, write_to=str(png_dest), output_width=900)
        return png_dest
    dest.write_bytes(data)
    return dest

def open_rgb(path: Path) -> Image.Image:
    im = Image.open(path)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (*BG, 255))
        bg.paste(im, mask=im.split()[-1])
        return bg.convert("RGB")
    return im.convert("RGB")

def sz(t):
    """Design-unit tuple -> pixel tuple at the current render scale."""
    return tuple(int(round(v * S)) for v in t)

def _s(v):
    if isinstance(v, (int, float)): return v * S
    if isinstance(v, (list, tuple)): return type(v)(_s(x) for x in v)
    return v

def dw(im): return im.width / S
def dh(im): return im.height / S

class Draw:
    """ImageDraw.Draw that takes design-unit coordinates and scales them by S."""
    _SHAPES = {"rectangle", "rounded_rectangle", "ellipse", "arc", "chord", "pieslice", "polygon"}
    def __init__(self, im, mode=None):
        self._d = ImageDraw.Draw(im, mode) if mode else ImageDraw.Draw(im)
    def textbbox(self, xy, text, font=None, **kw):
        return tuple(v / S for v in self._d.textbbox(_s(xy), text, font=font, **kw))
    def textlength(self, text, font=None, **kw):
        return self._d.textlength(text, font=font, **kw) / S
    def __getattr__(self, name):
        fn = getattr(self._d, name)
        def call(*a, **kw):
            if a: a = (_s(a[0]),) + a[1:]
            if "xy" in kw: kw["xy"] = _s(kw["xy"])
            for k in ("width", "radius", "stroke_width", "spacing"):
                if kw.get(k): kw[k] = max(1, round(kw[k] * S))
            if S > 1 and name in self._SHAPES and kw.get("outline") is not None and "width" not in kw:
                kw["width"] = max(1, round(S))
            return fn(*a, **kw)
        return call

def cover_fit(im: Image.Image, w=None, h=None, cy=0.45) -> Image.Image:
    w = w or round(W * S); h = h or round(H * S)
    return ImageOps.fit(im.convert("RGB"), (w, h), method=Image.Resampling.LANCZOS, centering=(0.5, cy))

def save_thumb(im: Image.Image, slug: str, credits: dict) -> Path:
    out = IMG / slug; out.mkdir(parents=True, exist_ok=True)
    im = cover_fit(im)
    webp, jpg = out / "thumb.webp", out / "thumb.jpg"
    im.save(webp, "WEBP", quality=84, method=6)
    im.save(jpg, "JPEG", quality=88, optimize=True)
    payload = {**credits, "slug": slug, "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
               "size": [W, H], "files": ["thumb.webp", "thumb.jpg"]}
    (out / "thumb.credits.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  wrote {webp.relative_to(ROOT)} ({webp.stat().st_size // 1024} KB)")
    return webp

def gradient_bg(w=None, h=None, top=NAVY, bottom=BG) -> Image.Image:
    w = w or round(W * S); h = h or round(H * S)
    t = np.linspace(0, 1, h)[:, None]
    col = (np.array(top)[None, :] * (1 - t) + np.array(bottom)[None, :] * t).astype(np.uint8)
    return Image.fromarray(np.repeat(col[:, None, :], w, axis=1), "RGB")

def paste_contain(base: Image.Image, overlay: Image.Image, box, pad=8):
    x, y, bw, bh = sz(box); pad = pad * S
    ov = overlay.convert("RGBA")
    ow, oh = ov.size
    scale = min((bw - 2 * pad) / ow, (bh - 2 * pad) / oh)
    nw, nh = max(1, int(ow * scale)), max(1, int(oh * scale))
    ov = ov.resize((nw, nh), Image.Resampling.LANCZOS)
    ox, oy = x + (bw - nw) // 2, y + (bh - nh) // 2
    base_rgba = base.convert("RGBA"); base_rgba.paste(ov, (ox, oy), ov)
    base.paste(base_rgba.convert("RGB"))

def label_chip(im: Image.Image, text: str, xy=(16, 16)):
    rgba = im.convert("RGBA")
    chip = Image.new("RGBA", rgba.size, (0, 0, 0, 0))
    cd = Draw(chip); f = font(FONT_B, 14)
    bb = cd.textbbox((0, 0), text, font=f); tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x, y = xy
    cd.rounded_rectangle([x, y, x + tw + 18, y + th + 12], radius=10, fill=(15, 23, 42, 220))
    cd.text((x + 9, y + 5), text, font=f, fill=(255, 255, 255, 255))
    im.paste(Image.alpha_composite(rgba, chip).convert("RGB")); return im

def darken(im: Image.Image, alpha=120) -> Image.Image:
    return Image.alpha_composite(im.convert("RGBA"), Image.new("RGBA", im.size, (8, 14, 28, alpha))).convert("RGB")

def kraken_ohlc(interval_min=1440, pair="XBTUSD"):
    url = f"https://api.kraken.com/0/public/OHLC?pair={pair}&interval={interval_min}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60, context=CTX) as r:
        data = json.load(r)
    if data.get("error"): raise RuntimeError(data["error"])
    result = data["result"]; key = next(k for k in result if k != "last")
    rows = result[key]
    if DATA_END: rows = [r for r in rows if r[0] <= DATA_END.timestamp()]
    xs = [datetime.fromtimestamp(r[0], tz=timezone.utc) for r in rows]
    closes = [float(r[4]) for r in rows]
    return xs, closes

def chart_to_image(fig) -> Image.Image:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=140 * S, facecolor=fig.get_facecolor(), bbox_inches="tight", pad_inches=0.12)
    plt.close(fig); buf.seek(0); return Image.open(buf).convert("RGB")

def style_ax(ax, title):
    ax.set_facecolor("#0f1419"); ax.tick_params(colors="#9aa8bc", labelsize=7)
    for spine in ax.spines.values(): spine.set_color("#2d3a4f")
    ax.grid(True, color="#2d3a4f", alpha=0.45, linewidth=0.6)
    ax.set_title(title, color="white", fontsize=11, pad=8, loc="left")

def thumb_occ():
    seal = fetch("https://upload.wikimedia.org/wikipedia/commons/a/a0/Seal_of_the_Office_of_the_Comptroller_of_the_Currency.svg", CACHE/"occ-seal.svg")
    treasury = fetch("https://upload.wikimedia.org/wikipedia/commons/0/0d/Treasury_Building_%281%29.jpg", CACHE/"treasury.jpg")
    coinbase = fetch("https://upload.wikimedia.org/wikipedia/commons/5/5c/Coinbase_Icon.png", CACHE/"coinbase-icon.png")
    base = darken(cover_fit(open_rgb(treasury), cy=0.4), 90)
    panel = Image.new("RGBA", base.size, (0,0,0,0)); Draw(panel).rectangle([0,0,310,H], fill=(10,16,28,205))
    base = Image.alpha_composite(base.convert("RGBA"), panel).convert("RGB")
    paste_contain(base, Image.open(seal).convert("RGBA"), (24,50,200,220), pad=4)
    paste_contain(base, Image.open(coinbase).convert("RGBA"), (230,110,100,100), pad=2)
    label_chip(base, "OCC · Coinbase trust")
    return base, {"kind":"composite","sources":[
        {"file":"Seal_of_the_Office_of_the_Comptroller_of_the_Currency.svg","license":"Public domain (U.S. government)","url":"https://commons.wikimedia.org/wiki/File:Seal_of_the_Office_of_the_Comptroller_of_the_Currency.svg","credit":"OCC"},
        {"file":"Treasury_Building_(1).jpg","license":"CC BY-SA 3.0","url":"https://commons.wikimedia.org/wiki/File:Treasury_Building_(1).jpg","credit":"AutoErich / Wikimedia Commons"},
        {"file":"Coinbase_Icon.png","license":"Logo","url":"https://commons.wikimedia.org/wiki/File:Coinbase_Icon.png","credit":"Coinbase"},
    ],"note":"Editorial composite; trademarks belong to their owners."}

def thumb_fincen():
    fincen = fetch("https://upload.wikimedia.org/wikipedia/commons/c/ce/US-FinancialCrimesEnforcementNetwork-Seal.svg", CACHE/"fincen-seal.svg")
    fed = fetch("https://upload.wikimedia.org/wikipedia/commons/7/73/Seal_of_the_United_States_Federal_Reserve_Board.svg", CACHE/"fed-seal.svg")
    eccles = fetch("https://upload.wikimedia.org/wikipedia/commons/8/89/Eccles_Building_%2826088200676%29.jpg", CACHE/"eccles.jpg")
    base = darken(cover_fit(open_rgb(eccles), cy=0.4), 100)
    panel = Image.new("RGBA", base.size, (0,0,0,0)); Draw(panel).rounded_rectangle([36,40,W-36,H-40], radius=18, fill=(15,23,42,205))
    base = Image.alpha_composite(base.convert("RGBA"), panel).convert("RGB")
    paste_contain(base, Image.open(fincen).convert("RGBA"), (70,60,220,240), pad=10)
    paste_contain(base, Image.open(fed).convert("RGBA"), (350,60,220,240), pad=10)
    label_chip(base, "FinCEN · Federal Reserve")
    return base, {"kind":"composite","sources":[
        {"file":"US-FinancialCrimesEnforcementNetwork-Seal.svg","license":"Public domain","url":"https://commons.wikimedia.org/wiki/File:US-FinancialCrimesEnforcementNetwork-Seal.svg","credit":"FinCEN"},
        {"file":"Seal_of_the_United_States_Federal_Reserve_Board.svg","license":"Public domain","url":"https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Federal_Reserve_Board.svg","credit":"Federal Reserve Board"},
        {"file":"Eccles_Building_(26088200676).jpg","license":"Public domain","url":"https://commons.wikimedia.org/wiki/File:Eccles_Building_(26088200676).jpg","credit":"Federal Reserve / Wikimedia"},
    ]}

def thumb_btc_50w():
    xs, closes = kraken_ohlc(10080); xs, closes = xs[-80:], closes[-80:]
    window=50; ma=[float("nan")]*len(closes)
    for i in range(window-1, len(closes)): ma[i]=sum(closes[i+1-window:i+1])/window
    fig, ax = plt.subplots(figsize=(6.4,3.6), dpi=100); fig.patch.set_facecolor("#0f1419")
    style_ax(ax, "BTC weekly close vs 50-week MA")
    ax.plot(xs, closes, color="#f7931a", linewidth=1.8, label="Weekly close")
    ax.plot(xs, ma, color="#60a5fa", linewidth=1.8, linestyle="--", label="50-week MA")
    ax.legend(loc="upper left", facecolor="#1a2332", edgecolor="#2d3a4f", labelcolor="white", fontsize=8)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v,_: f"${v/1000:.0f}k"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %y"))
    return chart_to_image(fig), {"kind":"chart","sources":[
        {"file":"Kraken OHLC XBTUSD interval=10080","license":"Kraken public API","url":"https://docs.kraken.com/api/docs/rest-api/get-ohlc-data","credit":"Weekly BTC/USD from Kraken; 50-week SMA by PlainBTC"}
    ]}

def thumb_liquidations():
    xs, closes = kraken_ohlc(60); xs, closes = xs[-168:], closes[-168:]
    fig, ax = plt.subplots(figsize=(6.4,3.6), dpi=100); fig.patch.set_facecolor("#0f1419")
    style_ax(ax, "BTC hourly — weekend whipsaw")
    ax.plot(xs, closes, color="#f7931a", linewidth=1.6)
    if len(xs)>=48: ax.axvspan(xs[-48], xs[-1], color="#f87171", alpha=0.16)
    i_min=int(np.argmin(closes)); ax.scatter([xs[i_min]],[closes[i_min]], color="#f87171", s=40, zorder=5)
    ax.annotate(f"${closes[i_min]:,.0f}", (xs[i_min], closes[i_min]), textcoords="offset points", xytext=(6,-12), color="#fca5a5", fontsize=8)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v,_: f"${v/1000:.0f}k"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    im = chart_to_image(fig); d = Draw(im)
    d.rounded_rectangle([dw(im)-210,16,dw(im)-12,76], radius=10, fill=(127,29,29))
    d.text((dw(im)-198,26), "$1B+", font=font(FONT_B,18), fill=WHITE)
    d.text((dw(im)-198,50), "liquidations (CoinGlass)", font=font(FONT_R,10), fill=(254,202,202))
    return im, {"kind":"chart","sources":[
        {"file":"Kraken OHLC XBTUSD interval=60","license":"Kraken public API","url":"https://docs.kraken.com/api/docs/rest-api/get-ohlc-data","credit":"Hourly BTC/USD from Kraken; $1B+ liquidations from CoinGlass as cited in article"}
    ]}

def thumb_pnc_usdc():
    pnc = fetch("https://upload.wikimedia.org/wikipedia/commons/1/1b/PNClogo.svg", CACHE/"pnc-logo.svg")
    usdc = fetch("https://upload.wikimedia.org/wikipedia/commons/d/d2/USD_Coin_logo_%282024%29.png", CACHE/"usdc-logo.png")
    coinbase = fetch("https://upload.wikimedia.org/wikipedia/commons/5/5c/Coinbase_Icon.png", CACHE/"coinbase-icon.png")
    building = fetch("https://upload.wikimedia.org/wikipedia/commons/3/36/PNC_Firstside_Center%2C_Pittsburgh.jpg", CACHE/"pnc-building.jpg")
    base = darken(cover_fit(open_rgb(building), cy=0.35), 150)
    logos = [(Image.open(pnc).convert("RGBA"),"PNC"),(Image.open(usdc).convert("RGBA"),"USDC"),(Image.open(coinbase).convert("RGBA"),"Coinbase")]
    card_w, card_h, gap = 170, 200, 16; total = 3*card_w+2*gap; x0,y0=(W-total)//2, 68
    for i,(logo,name) in enumerate(logos):
        x=x0+i*(card_w+gap)
        card=Image.new("RGBA",sz((card_w,card_h)),(26,35,50,235))
        Draw(card).rounded_rectangle([0,0,card_w-1,card_h-1], radius=14, outline=(45,58,79,255), width=2)
        mask=Image.new("L",sz((card_w,card_h)),0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=14, fill=255)
        base.paste(card.convert("RGB"), sz((x,y0)), mask)
        paste_contain(base, logo, (x,y0+8,card_w,145), pad=14)
        d=Draw(base); f=font(FONT_B,13); bb=d.textbbox((0,0),name,font=f); tw=bb[2]-bb[0]
        d.text((x+(card_w-tw)//2, y0+165), name, font=f, fill=WHITE)
    label_chip(base, "PNC · USDC · Coinbase")
    return base, {"kind":"composite","sources":[
        {"file":"PNClogo.svg","license":"Logo","url":"https://commons.wikimedia.org/wiki/File:PNClogo.svg","credit":"PNC"},
        {"file":"USD_Coin_logo_(2024).png","license":"Logo","url":"https://commons.wikimedia.org/wiki/File:USD_Coin_logo_(2024).png","credit":"Circle/USDC"},
        {"file":"Coinbase_Icon.png","license":"Logo","url":"https://commons.wikimedia.org/wiki/File:Coinbase_Icon.png","credit":"Coinbase"},
        {"file":"PNC_Firstside_Center,_Pittsburgh.jpg","license":"CC BY-SA 2.0","url":"https://commons.wikimedia.org/wiki/File:PNC_Firstside_Center,_Pittsburgh.jpg","credit":"Wikimedia Commons"},
    ],"note":"Editorial composite; trademarks belong to their owners."}

def thumb_midterms():
    capitol = fetch("https://upload.wikimedia.org/wikipedia/commons/b/b2/United_States_Capitol_-_west_front.jpg", CACHE/"capitol.jpg")
    base = cover_fit(open_rgb(capitol), cy=0.35)
    overlay = Image.new("RGBA", base.size, (0,0,0,0)); Draw(overlay).rectangle([0,int(H*0.42),W,H], fill=(8,14,28,215))
    base = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")
    labels=["Jun","Jul","Aug","Sep","Oct","Nov"]; vals=[0.4,0.15,-0.1,0.2,-0.35,-1.0]
    fig, ax = plt.subplots(figsize=(3.5,1.45), dpi=120); fig.patch.set_facecolor("#0f1419"); ax.set_facecolor("#0f1419")
    ax.bar(labels, vals, color=["#34d399" if v>=0 else "#f87171" for v in vals], width=0.65)
    ax.axhline(0, color="#9aa8bc", linewidth=0.8); ax.set_ylim(-1.25,0.7)
    ax.tick_params(colors="white", labelsize=7)
    for spine in ax.spines.values(): spine.set_visible(False)
    ax.set_yticks([]); ax.set_title("Spot BTC ETF weekly flows (schematic)", color="white", fontsize=8, loc="left", pad=2)
    chart = ImageOps.fit(chart_to_image(fig), sz((340,145)), method=Image.Resampling.LANCZOS)
    base.paste(chart, sz((W-356, H-160))); label_chip(base, "Midterms · ETF outflows")
    return base, {"kind":"composite","sources":[
        {"file":"United_States_Capitol_-_west_front.jpg","license":"Public domain (Architect of the Capitol)","url":"https://commons.wikimedia.org/wiki/File:United_States_Capitol_-_west_front.jpg","credit":"Architect of the Capitol"},
        {"file":"ETF flow schematic","license":"PlainBTC chart","url":"","credit":"Schematic bars for Nov 2026 large weekly outflow; see article sources"},
    ]}

def thumb_howto():
    coinbase = fetch("https://upload.wikimedia.org/wikipedia/commons/5/5c/Coinbase_Icon.png", CACHE/"coinbase-icon.png")
    btc = fetch("https://upload.wikimedia.org/wikipedia/commons/e/e1/Bitcoin_logo_clean.svg", CACHE/"btc-logo.svg")
    base = gradient_bg(); d = Draw(base)
    px,py,pw,ph = 210,28,220,304
    d.rounded_rectangle([px,py,px+pw,py+ph], radius=28, fill=(26,35,50), outline=(45,58,79), width=3)
    d.rounded_rectangle([px+70,py+10,px+pw-70,py+22], radius=6, fill=(15,20,28))
    sx,sy,sw,sh = px+14, py+36, pw-28, ph-50
    d.rounded_rectangle([sx,sy,sx+sw,sy+sh], radius=12, fill=(15,23,42))
    paste_contain(base, Image.open(coinbase).convert("RGBA"), (sx+16,sy+14,sw-32,44), pad=0)
    d = Draw(base)
    d.text((sx+20,sy+66), "Buy Bitcoin", font=font(FONT_B,14), fill=WHITE)
    d.text((sx+20,sy+88), "BTC · Coinbase", font=font(FONT_R,10), fill=MUTED)
    paste_contain(base, Image.open(btc).convert("RGBA"), (sx+sw-66,sy+66,50,50), pad=0)
    d = Draw(base)
    d.rounded_rectangle([sx+14,sy+130,sx+sw-14,sy+168], radius=8, fill=(30,41,59))
    d.text((sx+26,sy+140), "$50.00", font=font(FONT_B,16), fill=WHITE)
    d.rounded_rectangle([sx+14,sy+188,sx+sw-14,sy+226], radius=10, fill=ACCENT)
    bb=d.textbbox((0,0),"Preview buy", font=font(FONT_B,12)); tw=bb[2]-bb[0]
    d.text((sx+(sw-tw)//2, sy+198), "Preview buy", font=font(FONT_B,12), fill=WHITE)
    for i,s in enumerate(["Create account","Verify ID","Add payment","Buy BTC"]):
        y=72+i*55; d.ellipse([46,y,70,y+24], fill=ORANGE)
        d.text((52,y+4), str(i+1), font=font(FONT_B,11), fill=(15,20,28))
        d.text((80,y+4), s, font=font(FONT_R,12), fill=WHITE)
    label_chip(base, "Beginner buy guide")
    return base, {"kind":"illustration","sources":[
        {"file":"Coinbase_Icon.png","license":"Logo","url":"https://commons.wikimedia.org/wiki/File:Coinbase_Icon.png","credit":"Coinbase"},
        {"file":"Bitcoin_logo_clean.svg","license":"CC0","url":"https://commons.wikimedia.org/wiki/File:Bitcoin_logo_clean.svg","credit":"Bitcoin logo"},
        {"file":"UI illustration","license":"PlainBTC original","url":"","credit":"Stylized buy-flow mockup — not an official Coinbase screenshot"},
    ]}


def thumb_coinbase_safe():
    coinbase = fetch("https://upload.wikimedia.org/wikipedia/commons/5/5c/Coinbase_Icon.png", CACHE/"coinbase-icon.png")
    # US Treasury / banking vibe optional — use lock illustration + Coinbase
    base = gradient_bg()
    d = Draw(base)
    # large shield
    d.rounded_rectangle([40, 50, 280, 310], radius=24, fill=(26, 35, 50), outline=(45, 58, 79), width=2)
    # lock body
    d.rounded_rectangle([110, 150, 210, 250], radius=16, fill=ACCENT)
    d.arc([120, 95, 200, 175], start=0, end=180, fill=ORANGE, width=10)
    d.ellipse([145, 185, 175, 215], fill=WHITE)
    d.rectangle([156, 210, 164, 235], fill=WHITE)
    paste_contain(base, Image.open(coinbase).convert("RGBA"), (320, 70, 140, 140), pad=4)
    d = Draw(base)
    d.text((320, 220), "Cold storage", font=font(FONT_B, 18), fill=WHITE)
    d.text((320, 248), "Coinbase holds >99% of", font=font(FONT_R, 12), fill=MUTED)
    d.text((320, 268), "customer assets offline", font=font(FONT_R, 12), fill=MUTED)
    d.text((320, 288), "(per Coinbase)", font=font(FONT_R, 11), fill=MUTED)
    label_chip(base, "Is Coinbase safe?")
    return base, {"kind":"illustration","sources":[
        {"file":"Coinbase_Icon.png","license":"Logo","url":"https://commons.wikimedia.org/wiki/File:Coinbase_Icon.png","credit":"Coinbase"},
        {"file":"cold-storage illustration","license":"PlainBTC original","url":"","credit":">99% cold-storage figure from Coinbase blog as cited in article"},
    ]}


def thumb_dca():
    # Real weekly BTC chart + DCA annotation
    xs, closes = kraken_ohlc(10080); xs, closes = xs[-104:], closes[-104:]  # ~2y weekly
    fig, ax = plt.subplots(figsize=(6.4, 3.6), dpi=100); fig.patch.set_facecolor("#0f1419")
    style_ax(ax, "BTC weekly — why DCA smooths entries")
    ax.plot(xs, closes, color="#f7931a", linewidth=1.7)
    # mark a few equal-spaced buy dots
    idxs = list(range(0, len(closes), max(1, len(closes)//8)))[:8]
    ax.scatter([xs[i] for i in idxs], [closes[i] for i in idxs], color="#60a5fa", s=28, zorder=5, label="Example weekly buys")
    ax.legend(loc="upper left", facecolor="#1a2332", edgecolor="#2d3a4f", labelcolor="white", fontsize=8)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v,_: f"${v/1000:.0f}k"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %y"))
    im = chart_to_image(fig)
    d = Draw(im)
    d.rounded_rectangle([dw(im)-200, 14, dw(im)-12, 70], radius=10, fill=(30, 58, 138))
    d.text((dw(im)-188, 22), "DCA", font=font(FONT_B, 16), fill=WHITE)
    d.text((dw(im)-188, 44), "small regular buys", font=font(FONT_R, 10), fill=(191, 219, 254))
    return im, {"kind":"chart","sources":[
        {"file":"Kraken OHLC XBTUSD interval=10080","license":"Kraken public API","url":"https://docs.kraken.com/api/docs/rest-api/get-ohlc-data","credit":"Weekly BTC/USD from Kraken; DCA markers illustrative"},
    ]}


def thumb_wallet():
    base = gradient_bg()
    d = Draw(base)
    # two columns
    for i, (title, color, lines) in enumerate([
        ("Custodial", (59, 130, 246), ["Exchange holds keys", "Login recovery OK", "Counterparty risk"]),
        ("Self-custody", (247, 147, 26), ["You hold the keys", "Seed phrase = access", "No company bailout"]),
    ]):
        x0 = 30 + i * 310
        d.rounded_rectangle([x0, 55, x0+280, 310], radius=18, fill=(26, 35, 50), outline=color, width=3)
        d.rounded_rectangle([x0+16, 70, x0+264, 110], radius=10, fill=color)
        bb = d.textbbox((0,0), title, font=font(FONT_B, 16)); tw=bb[2]-bb[0]
        d.text((x0 + (280-tw)//2, 80), title, font=font(FONT_B, 16), fill=(15,20,28) if i==1 else WHITE)
        # key icon circle
        d.ellipse([x0+105, 130, x0+175, 200], outline=color, width=4)
        d.rectangle([x0+135, 195, x0+145, 240], fill=color)
        for j, line in enumerate(lines):
            d.text((x0+28, 250+j*18), "• "+line, font=font(FONT_R, 12), fill=WHITE)
    label_chip(base, "Crypto wallets")
    return base, {"kind":"illustration","sources":[
        {"file":"wallet comparison illustration","license":"PlainBTC original","url":"","credit":"Concepts from Coinbase Help / Bitcoin.org / FINRA as cited in article"},
    ]}


def thumb_binance_hack():
    binance = fetch("https://upload.wikimedia.org/wikipedia/commons/e/e8/Binance_Logo.svg", CACHE/"binance-logo.svg")
    usdc = fetch("https://upload.wikimedia.org/wikipedia/commons/4/4a/Circle_USDC_Logo.svg", CACHE/"circle-usdc-logo.svg")
    base = gradient_bg()
    d = Draw(base)
    # schematic wallet trail: dots joined by lines across the bottom
    pts = [(40,300),(130,270),(220,310),(310,262),(400,300),(490,268),(600,296)]
    for a,b in zip(pts,pts[1:]):
        d.line([a,b], fill=(247,147,26), width=3)
    for x,y in pts:
        d.ellipse([x-9,y-9,x+9,y+9], fill=(26,35,50), outline=(247,147,26), width=3)
    logos=[(Image.open(binance).convert("RGBA"),"Binance"),(Image.open(usdc).convert("RGBA"),"USDC")]
    card_w, card_h, gap = 210, 180, 24; total = 2*card_w+gap; x0,y0=(W-total)//2, 56
    for i,(logo,name) in enumerate(logos):
        x=x0+i*(card_w+gap)
        card=Image.new("RGBA",sz((card_w,card_h)),(26,35,50,235))
        Draw(card).rounded_rectangle([0,0,card_w-1,card_h-1], radius=14, outline=(45,58,79,255), width=2)
        mask=Image.new("L",sz((card_w,card_h)),0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=14, fill=255)
        base.paste(card.convert("RGB"), sz((x,y0)), mask)
        paste_contain(base, logo, (x,y0+8,card_w,125), pad=16)
        d=Draw(base); f=font(FONT_B,14); bb=d.textbbox((0,0),name,font=f); tw=bb[2]-bb[0]
        d.text((x+(card_w-tw)//2, y0+145), name, font=f, fill=WHITE)
    label_chip(base, "Binance hack · laundering trail")
    return base, {"kind":"composite","sources":[
        {"file":"Binance_Logo.svg","license":"Logo","url":"https://commons.wikimedia.org/wiki/File:Binance_Logo.svg","credit":"Binance"},
        {"file":"Circle_USDC_Logo.svg","license":"Logo","url":"https://commons.wikimedia.org/wiki/File:Circle_USDC_Logo.svg","credit":"Circle/USDC"},
        {"file":"wallet-trail illustration","license":"PlainBTC original","url":"","credit":"PlainBTC"},
    ],"note":"Editorial composite; trademarks belong to their owners."}


def thumb_hot_cpi():
    xs, closes = kraken_ohlc(60); xs, closes = xs[-48:], closes[-48:]
    fig, ax = plt.subplots(figsize=(6.4,3.6), dpi=100); fig.patch.set_facecolor("#0f1419")
    style_ax(ax, "")
    ax.plot(xs, closes, color="#f7931a", linewidth=1.8)
    cpi = datetime(2026, 11, 10, 13, 30, tzinfo=timezone.utc)
    ax.axvline(cpi, color="#60a5fa", linestyle="--", linewidth=1.4)
    ax.text(cpi, max(closes), " CPI 8:30 ET", color="#93c5fd", fontsize=8, va="top", ha="right")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v,_: f"${v/1000:.1f}k"))
    ax.xaxis.set_major_locator(mdates.HourLocator(byhour=[0, 12]))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d %H:%M"))
    im = chart_to_image(fig)
    label_chip(im, "BTC/USD hourly (Kraken, UTC) · CPI day")
    return im, {"kind":"chart","sources":[
        {"file":"Kraken OHLC XBTUSD interval=60","license":"Kraken public API","url":"https://docs.kraken.com/api/docs/rest-api/get-ohlc-data","credit":"Hourly BTC/USD closes from Kraken; CPI release time from BLS"}
    ]}


def _logo_cards(base, logos, card_w, card_h, gap, y0, logo_h, name_y, pad=14):
    total = len(logos)*card_w + (len(logos)-1)*gap; x0 = (W-total)//2
    for i,(logo,name) in enumerate(logos):
        x=x0+i*(card_w+gap)
        card=Image.new("RGBA",sz((card_w,card_h)),(26,35,50,235))
        Draw(card).rounded_rectangle([0,0,card_w-1,card_h-1], radius=14, outline=(45,58,79,255), width=2)
        mask=Image.new("L",sz((card_w,card_h)),0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=14, fill=255)
        base.paste(card.convert("RGB"), sz((x,y0)), mask)
        paste_contain(base, logo, (x,y0+8,card_w,logo_h), pad=pad)
        d=Draw(base); f=font(FONT_B,13); bb=d.textbbox((0,0),name,font=f); tw=bb[2]-bb[0]
        d.text((x+(card_w-tw)//2, y0+name_y), name, font=f, fill=WHITE)
    return x0, total

def thumb_mexc():
    fincen = fetch("https://upload.wikimedia.org/wikipedia/commons/c/ce/US-FinancialCrimesEnforcementNetwork-Seal.svg", CACHE/"fincen-seal.svg")
    binance = fetch("https://upload.wikimedia.org/wikipedia/commons/e/e8/Binance_Logo.svg", CACHE/"binance-logo.svg")
    treasury = fetch("https://upload.wikimedia.org/wikipedia/commons/0/0d/Treasury_Building_%281%29.jpg", CACHE/"treasury.jpg")
    base = darken(cover_fit(open_rgb(treasury), cy=0.4), 150)
    card_w, card_h, gap, y0 = 200, 190, 120, 60
    x0, total = _logo_cards(base, [(Image.open(fincen).convert("RGBA"),"FinCEN"),(Image.open(binance).convert("RGBA"),"Binance")], card_w, card_h, gap, y0, 140, 160)
    # blocked-transfer symbol between the cards
    d = Draw(base); cx, cy = x0+card_w+gap//2, y0+card_h//2
    d.line([(cx-44,cy),(cx+44,cy)], fill=(148,163,184), width=4)
    d.ellipse([cx-24,cy-24,cx+24,cy+24], outline=(248,113,113), width=5)
    d.line([(cx-17,cy+17),(cx+17,cy-17)], fill=(248,113,113), width=5)
    f = font(FONT_B, 15); t = "Transfers with MEXC blocked"; bb = d.textbbox((0,0),t,font=f)
    d.text(((W-(bb[2]-bb[0]))//2, y0+card_h+26), t, font=f, fill=(254,202,202))
    label_chip(base, "FinCEN order · MEXC")
    return base, {"kind":"composite","sources":[
        {"file":"US-FinancialCrimesEnforcementNetwork-Seal.svg","license":"Public domain","url":"https://commons.wikimedia.org/wiki/File:US-FinancialCrimesEnforcementNetwork-Seal.svg","credit":"FinCEN"},
        {"file":"Binance_Logo.svg","license":"Logo","url":"https://commons.wikimedia.org/wiki/File:Binance_Logo.svg","credit":"Binance"},
        {"file":"Treasury_Building_(1).jpg","license":"CC BY-SA 3.0","url":"https://commons.wikimedia.org/wiki/File:Treasury_Building_(1).jpg","credit":"AutoErich / Wikimedia Commons"},
    ],"note":"Editorial composite; trademarks belong to their owners."}

def thumb_faro():
    gs = fetch("https://upload.wikimedia.org/wikipedia/commons/6/61/Goldman_Sachs.svg", CACHE/"goldman-sachs.svg")
    citi = fetch("https://upload.wikimedia.org/wikipedia/commons/1/1b/Citi.svg", CACHE/"citi.svg")
    san = fetch("https://upload.wikimedia.org/wikipedia/commons/b/b8/Banco_Santander_Logotipo.svg", CACHE/"santander.svg")
    db = fetch("https://upload.wikimedia.org/wikipedia/commons/7/7b/Deutsche_Bank_logo_without_wordmark.svg", CACHE/"deutsche-bank.svg")
    base = gradient_bg()
    d = Draw(base)
    # dollar-coin motif along the bottom
    for i,x in enumerate(range(60, W, 104)):
        y = 300 + (8 if i % 2 else 0)
        d.ellipse([x-22,y-22,x+22,y+22], fill=(26,35,50), outline=(52,211,153), width=3)
        fb = font(FONT_B, 20); bb = d.textbbox((0,0),"$",font=fb)
        d.text((x-(bb[2]-bb[0])//2, y-(bb[3]-bb[1])//2-4), "$", font=fb, fill=(52,211,153))
    logos=[(Image.open(gs).convert("RGBA"),"Goldman Sachs"),(Image.open(citi).convert("RGBA"),"Citi"),
           (Image.open(san).convert("RGBA"),"Santander"),(Image.open(db).convert("RGBA"),"Deutsche Bank")]
    # white tiles so dark logos stay visible
    card_w, card_h, gap, y0 = 132, 160, 14, 60
    total = 4*card_w+3*gap; x0=(W-total)//2
    for i,(logo,name) in enumerate(logos):
        x=x0+i*(card_w+gap)
        tile=Image.new("RGBA",sz((card_w,card_h)),(255,255,255,255))
        mask=Image.new("L",sz((card_w,card_h)),0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=14, fill=255)
        base.paste(tile.convert("RGB"), sz((x,y0)), mask)
        lg = logo.copy(); bgw = Image.new("RGBA", lg.size, (255,255,255,255)); bgw.paste(lg,sz((0,0)),lg)
        paste_contain(base, bgw, (x,y0+6,card_w,112), pad=14)
        dd=Draw(base); f=font(FONT_B,12); bb=dd.textbbox((0,0),name,font=f); tw=bb[2]-bb[0]
        dd.text((x+(card_w-tw)//2, y0+128), name, font=f, fill=(15,23,42))
    label_chip(base, "Bank stablecoin venture")
    return base, {"kind":"composite","sources":[
        {"file":"Goldman_Sachs.svg","license":"Public domain (logo)","url":"https://commons.wikimedia.org/wiki/File:Goldman_Sachs.svg","credit":"Goldman Sachs"},
        {"file":"Citi.svg","license":"Public domain (logo)","url":"https://commons.wikimedia.org/wiki/File:Citi.svg","credit":"Citigroup"},
        {"file":"Banco_Santander_Logotipo.svg","license":"Public domain (logo)","url":"https://commons.wikimedia.org/wiki/File:Banco_Santander_Logotipo.svg","credit":"Banco Santander"},
        {"file":"Deutsche_Bank_logo_without_wordmark.svg","license":"Public domain (logo)","url":"https://commons.wikimedia.org/wiki/File:Deutsche_Bank_logo_without_wordmark.svg","credit":"Deutsche Bank"},
    ],"note":"Editorial composite; trademarks belong to their owners."}


def thumb_btc_below_73k():
    xs, closes = kraken_ohlc(1440); xs, closes = xs[-120:], closes[-120:]
    fig, ax = plt.subplots(figsize=(6.4,3.6), dpi=100); fig.patch.set_facecolor("#0f1419")
    style_ax(ax, "")
    ax.plot(xs, closes, color="#f7931a", linewidth=1.8)
    ax.axhline(73000, color="#f87171", linestyle="--", linewidth=1.3)
    ax.text(xs[2], 73000, " $73,000", color="#fca5a5", fontsize=8, va="bottom")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v,_: f"${v/1000:.0f}k"))
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    im = chart_to_image(fig)
    label_chip(im, "BTC/USD daily closes (Kraken), last 120 days")
    return im, {"kind":"chart","sources":[
        {"file":"Kraken OHLC XBTUSD interval=1440","license":"Kraken public API","url":"https://docs.kraken.com/api/docs/rest-api/get-ohlc-data","credit":"Daily BTC/USD closes from Kraken"}
    ]}

def thumb_ios_flaw():
    phone = fetch("https://upload.wikimedia.org/wikipedia/commons/4/42/Front_of_iPhone_15_Pro_Max.jpg", CACHE/"iphone15promax-front.jpg")
    binance = fetch("https://upload.wikimedia.org/wikipedia/commons/e/e8/Binance_Logo.svg", CACHE/"binance-logo.svg")
    base = gradient_bg()
    ph = Image.open(phone).convert("RGB")
    pw, phh = ph.size
    ph = ph.crop((int(pw*0.04), int(phh*0.02), int(pw*0.96), int(phh*0.965)))   # trim white photo margins
    ph.thumbnail(sz((10000, 290)), Image.Resampling.LANCZOS)
    base.paste(ph, sz((80, 56)))
    d = Draw(base)
    # warning triangle between phone and logo
    cx, cy = 320, 196
    d.polygon([(cx, cy-46), (cx-52, cy+42), (cx+52, cy+42)], fill=(247,147,26))
    fb = font(FONT_B, 54); bb = d.textbbox((0,0),"!",font=fb)
    d.text((cx-(bb[2]-bb[0])//2-2, cy-34), "!", font=fb, fill=(15,20,28))
    cw, ch, x, y = 210, 180, 400, 106
    card = Image.new("RGB", sz((cw, ch)), (26,35,50))
    mask = Image.new("L", sz((cw, ch)), 0); Draw(mask).rounded_rectangle([0,0,cw-1,ch-1], radius=14, fill=255)
    base.paste(card, sz((x, y)), mask)
    paste_contain(base, Image.open(binance).convert("RGBA"), (x, y+8, cw, 130), pad=16)
    d = Draw(base); f = font(FONT_B, 13); t = "Security warning"; bb = d.textbbox((0,0),t,font=f)
    d.text((x+(cw-(bb[2]-bb[0]))//2, y+148), t, font=f, fill=WHITE)
    label_chip(base, "iOS flaw · wallet security")
    return base, {"kind":"composite","sources":[
        {"file":"Front_of_iPhone_15_Pro_Max.jpg","license":"CC BY 4.0","url":"https://commons.wikimedia.org/wiki/File:Front_of_iPhone_15_Pro_Max.jpg","credit":"Ayamano2021 / Wikimedia Commons"},
        {"file":"Binance_Logo.svg","license":"Logo","url":"https://commons.wikimedia.org/wiki/File:Binance_Logo.svg","credit":"Binance"},
    ],"note":"Editorial composite; trademarks belong to their owners."}


def thumb_across():
    """Generated graphic: a browser window on across.to swapped for a fake approval prompt (no third-party imagery)."""
    base = gradient_bg()
    d = Draw(base)
    # browser window
    bx, by, bw, bh = 70, 58, 500, 250
    d.rounded_rectangle([bx, by, bx+bw, by+bh], radius=16, fill=(26,35,50), outline=(45,58,79), width=2)
    d.rounded_rectangle([bx, by, bx+bw, by+44], radius=16, fill=(36,48,68))
    d.rectangle([bx, by+28, bx+bw, by+44], fill=(36,48,68))
    for i,c in enumerate([(248,113,113),(251,191,36),(52,211,153)]):
        d.ellipse([bx+16+i*20, by+16, bx+28+i*20, by+28], fill=c)
    # address bar with warning
    ax0 = bx+90; d.rounded_rectangle([ax0, by+10, bx+bw-16, by+36], radius=12, fill=(15,20,28))
    d.polygon([(ax0+16, by+15), (ax0+6, by+32), (ax0+26, by+32)], fill=(248,113,113))
    d.text((ax0+13, by+16), "!", font=font(FONT_B, 13), fill=(15,20,28))
    d.text((ax0+36, by+14), "across.to", font=font(FONT_B, 15), fill=WHITE)
    # fake approval prompt
    px, py = bx+110, by+76
    d.rounded_rectangle([px, py, px+280, py+150], radius=12, fill=(15,23,42), outline=(248,113,113), width=3)
    d.text((px+20, py+16), "Signature request", font=font(FONT_B, 17), fill=WHITE)
    d.text((px+20, py+46), "Approve unlimited token access?", font=font(FONT_R, 13), fill=MUTED)
    d.rounded_rectangle([px+20, py+86, px+130, py+126], radius=10, fill=(45,58,79))
    d.text((px+44, py+97), "Reject", font=font(FONT_B, 14), fill=WHITE)
    d.rounded_rectangle([px+150, py+86, px+260, py+126], radius=10, fill=(248,113,113))
    d.text((px+168, py+97), "Approve", font=font(FONT_B, 14), fill=(15,20,28))
    label_chip(base, "Domain hijack · phishing")
    return base, {"kind":"generated","sources":[
        {"file":"(generated)","license":"PlainBTC original graphic","url":"","credit":"PlainBTC illustration; no third-party imagery"}
    ]}

def thumb_okxice():
    okx = fetch("https://upload.wikimedia.org/wikipedia/commons/2/2c/OKX_logo.svg", CACHE/"okx-logo.svg")
    ice = fetch("https://upload.wikimedia.org/wikipedia/commons/a/a7/Intercontinental_Exchange_logo.svg", CACHE/"ice-logo.svg")
    base = gradient_bg()
    d = Draw(base)
    # faint candlestick motif along the bottom
    import random
    rnd = random.Random(23); y = 300
    for x in range(30, W, 26):
        o = y; y = max(270, min(330, y + rnd.randint(-12, 12))); c = (52,211,153) if y < o else (248,113,113)
        d.line([(x+6, min(o,y)-8), (x+6, max(o,y)+8)], fill=c, width=1)
        d.rectangle([x, min(o,y), x+12, max(o,y)+2], fill=c)
    card_w, card_h, gap, y0 = 220, 170, 60, 56
    total = 2*card_w+gap; x0 = (W-total)//2
    for i,(logo,name) in enumerate([(Image.open(okx).convert("RGBA"),"OKX"),(Image.open(ice).convert("RGBA"),"Intercontinental Exchange")]):
        x = x0+i*(card_w+gap)
        tile = Image.new("RGB",sz((card_w,card_h)),(255,255,255))
        mask = Image.new("L",sz((card_w,card_h)),0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=14, fill=255)
        base.paste(tile,sz((x,y0)),mask)
        lg = logo.copy(); bgw = Image.new("RGBA", lg.size, (255,255,255,255)); bgw.paste(lg,sz((0,0)),lg)
        paste_contain(base, bgw, (x, y0+6, card_w, 122), pad=18)
        dd = Draw(base); f = font(FONT_B, 12); bb = dd.textbbox((0,0),name,font=f)
        dd.text((x+(card_w-(bb[2]-bb[0]))//2, y0+140), name, font=f, fill=(15,23,42))
    d = Draw(base); fb = font(FONT_B, 34); bb = d.textbbox((0,0),"+",font=fb)
    d.text((x0+card_w+(gap-(bb[2]-bb[0]))//2, y0+card_h//2-24), "+", font=fb, fill=ORANGE)
    label_chip(base, "Tokenized stocks · OKXICE")
    return base, {"kind":"composite","sources":[
        {"file":"OKX_logo.svg","license":"Public domain (logo)","url":"https://commons.wikimedia.org/wiki/File:OKX_logo.svg","credit":"OKX"},
        {"file":"Intercontinental_Exchange_logo.svg","license":"Public domain (logo)","url":"https://commons.wikimedia.org/wiki/File:Intercontinental_Exchange_logo.svg","credit":"Intercontinental Exchange"},
    ],"note":"Editorial composite; trademarks belong to their owners. Candlestick motif is decorative, not market data."}


def thumb_stablecoin_supply():
    """Total USD-pegged stablecoin supply since Jan 1, 2026 (DefiLlama public API)."""
    url = "https://stablecoins.llama.fi/stablecoincharts/all"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60, context=CTX) as r:
        rows = json.load(r)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp()
    rows = [r for r in rows if int(r["date"]) >= start and (not DATA_END or int(r["date"]) <= DATA_END.timestamp())]
    xs = [datetime.fromtimestamp(int(r["date"]), tz=timezone.utc) for r in rows]
    ys = [r["totalCirculatingUSD"]["peggedUSD"] / 1e9 for r in rows]
    fig, ax = plt.subplots(figsize=(6.4,3.6), dpi=100); fig.patch.set_facecolor("#0f1419")
    style_ax(ax, "")
    ax.plot(xs, ys, color="#34d399", linewidth=1.9)
    ax.fill_between(xs, ys, min(ys) * 0.99, color="#34d399", alpha=0.12)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v,_: f"${v:.0f}B"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    im = chart_to_image(fig)
    label_chip(im, "Total stablecoin supply in 2026 (DefiLlama)")
    return im, {"kind":"chart","sources":[
        {"file":"DefiLlama stablecoincharts/all","license":"DefiLlama public API","url":"https://defillama.com/stablecoins","credit":"Total USD-pegged stablecoin supply from DefiLlama"}
    ]}

def thumb_sec_perps():
    sec = fetch("https://upload.wikimedia.org/wikipedia/commons/1/1c/Seal_of_the_United_States_Securities_and_Exchange_Commission.svg", CACHE/"sec-seal.svg")
    cftc = fetch("https://upload.wikimedia.org/wikipedia/commons/3/3e/Commodity_Futures_Trading_Commission_seal.svg", CACHE/"cftc-seal.svg")
    hq = fetch("https://upload.wikimedia.org/wikipedia/commons/1/19/U.S._Securities_and_Exchange_Commission_headquarters.JPG", CACHE/"sec-hq.jpg")
    base = darken(cover_fit(open_rgb(hq), cy=0.45), 110)
    panel = Image.new("RGBA", base.size, (0,0,0,0)); Draw(panel).rounded_rectangle([36,40,W-36,H-40], radius=18, fill=(15,23,42,190))
    base = Image.alpha_composite(base.convert("RGBA"), panel).convert("RGB")
    paste_contain(base, Image.open(sec).convert("RGBA"), (80,60,220,240), pad=10)
    paste_contain(base, Image.open(cftc).convert("RGBA"), (340,60,220,240), pad=10)
    label_chip(base, "SEC · CFTC")
    return base, {"kind":"composite","sources":[
        {"file":"Seal_of_the_United_States_Securities_and_Exchange_Commission.svg","license":"Public domain (U.S. government)","url":"https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Securities_and_Exchange_Commission.svg","credit":"SEC"},
        {"file":"Commodity_Futures_Trading_Commission_seal.svg","license":"Public domain (U.S. government)","url":"https://commons.wikimedia.org/wiki/File:Commodity_Futures_Trading_Commission_seal.svg","credit":"CFTC"},
        {"file":"U.S._Securities_and_Exchange_Commission_headquarters.JPG","license":"CC BY-SA 3.0","url":"https://commons.wikimedia.org/wiki/File:U.S._Securities_and_Exchange_Commission_headquarters.JPG","credit":"AgnosticPreachersKid / Wikimedia Commons"},
    ],"note":"Editorial composite."}


def thumb_msci_strategy():
    logo = fetch("https://upload.wikimedia.org/wikipedia/commons/2/2f/MSCI_logo.svg", CACHE/"msci-logo.svg")
    base = Image.new("RGB", sz((W, H)), (15, 20, 25))
    d = Draw(base)
    for i in range(0, W, 32):
        d.line([(i, 0), (i, H)], fill=(24, 32, 42))
    for j in range(0, H, 32):
        d.line([(0, j), (W, j)], fill=(24, 32, 42))
    card = Image.new("RGBA", sz((360, 180)), (255, 255, 255, 255))
    mask = Image.new("L", card.size, 0); Draw(mask).rounded_rectangle([0, 0, 359, 179], radius=16, fill=255)
    x0, y0 = (W - 360) // 2, (H - 180) // 2 - 10
    base.paste(card, sz((x0, y0)), mask)
    paste_contain(base, Image.open(logo).convert("RGBA"), (x0, y0, 360, 180), pad=34)
    label_chip(base, "Index review · Strategy (MSTR)")
    return base, {"kind":"composite","sources":[
        {"file":"MSCI_logo.svg","license":"Public domain (logo)","url":"https://commons.wikimedia.org/wiki/File:MSCI_logo.svg","credit":"MSCI"},
    ],"note":"Editorial use of the MSCI logo for identification; trademark belongs to its owner."}


def thumb_doj_binance_seizure():
    doj = fetch("https://upload.wikimedia.org/wikipedia/commons/5/54/Seal_of_the_United_States_Department_of_Justice.svg", CACHE/"doj-seal.svg")
    fbi = fetch("https://upload.wikimedia.org/wikipedia/commons/d/da/Seal_of_the_Federal_Bureau_of_Investigation.svg", CACHE/"fbi-seal.svg")
    base = gradient_bg()
    d = Draw(base)
    # schematic "frozen" trail: wallet dots, the last ones locked behind a bar
    pts = [(60,318),(150,296),(240,322),(330,298),(420,320),(510,300),(590,318)]
    for a,b in zip(pts,pts[1:]):
        d.line([a,b], fill=(247,147,26), width=3)
    for i,(x,y) in enumerate(pts):
        col = (52,211,153) if i >= 4 else (247,147,26)
        d.ellipse([x-9,y-9,x+9,y+9], fill=(26,35,50), outline=col, width=3)
    d.line([(375,280),(375,340)], fill=(52,211,153), width=4)
    paste_contain(base, Image.open(doj).convert("RGBA"), (120,48,190,210), pad=6)
    paste_contain(base, Image.open(fbi).convert("RGBA"), (330,48,190,210), pad=6)
    label_chip(base, "DOJ · FBI · Binance hack funds")
    return base, {"kind":"composite","sources":[
        {"file":"Seal_of_the_United_States_Department_of_Justice.svg","license":"Public domain (U.S. government insignia)","url":"https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Department_of_Justice.svg","credit":"U.S. Department of Justice"},
        {"file":"Seal_of_the_Federal_Bureau_of_Investigation.svg","license":"Public domain (U.S. government insignia)","url":"https://commons.wikimedia.org/wiki/File:Seal_of_the_Federal_Bureau_of_Investigation.svg","credit":"FBI"},
        {"file":"wallet-trail illustration","license":"PlainBTC original","url":"","credit":"PlainBTC"},
    ],"note":"Editorial composite for identification; no endorsement by DOJ or FBI implied."}


def thumb_btc_etf_outflows_nov():
    """U.S. spot bitcoin ETF daily net flows, Nov 2-12, 2026 (US$m), as published by Farside Investors."""
    days = ["Nov 2", "Nov 3", "Nov 4", "Nov 5", "Nov 6", "Nov 9", "Nov 10", "Nov 11", "Nov 12"]
    flows = [-398.6, -115.6, 74.6, -430.2, -411.9, -201.0, -95.0, -299.8, -284.1]   # farside.co.uk/btc, read Nov 13, 2026
    fig, ax = plt.subplots(figsize=(6.4,3.6), dpi=100); fig.patch.set_facecolor("#0f1419")
    style_ax(ax, "")
    cols = ["#34d399" if v > 0 else "#f87171" for v in flows]
    ax.bar(days, flows, color=cols, width=0.6)
    ax.axhline(0, color="#9aa8bc", linewidth=0.8)
    ax.set_ylim(min(flows) * 1.08, 230)   # headroom so the label chip does not cover the Nov 4 inflow bar
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v,_: f"${v:,.0f}M"))
    ax.tick_params(axis="x", labelsize=7)
    im = chart_to_image(fig)
    label_chip(im, "Spot bitcoin ETF net flows, US$m (Farside)")
    return im, {"kind":"chart","sources":[
        {"file":"Farside Investors Bitcoin ETF Flow table","license":"Public data, cited","url":"https://farside.co.uk/btc/","credit":"Daily U.S. spot bitcoin ETF net flows, Nov 2-12, 2026, from Farside Investors"}
    ]}


def thumb_sec_cftc_nominees():
    sec = fetch("https://upload.wikimedia.org/wikipedia/commons/1/1c/Seal_of_the_United_States_Securities_and_Exchange_Commission.svg", CACHE/"sec-seal.svg")
    cftc = fetch("https://upload.wikimedia.org/wikipedia/commons/3/3e/Commodity_Futures_Trading_Commission_seal.svg", CACHE/"cftc-seal.svg")
    capitol = fetch("https://upload.wikimedia.org/wikipedia/commons/b/b2/United_States_Capitol_-_west_front.jpg", CACHE/"capitol.jpg")
    base = darken(cover_fit(open_rgb(capitol), cy=0.5), 135)
    for i, (logo, x) in enumerate([(sec, 130), (cftc, 350)]):
        disc = Image.new("RGBA", sz((170, 170)), (0, 0, 0, 0))
        Draw(disc).ellipse([0, 0, 169, 169], fill=(255, 255, 255, 255))
        base.paste(disc.convert("RGB"), sz((x, 70)), disc)
        paste_contain(base, Image.open(logo).convert("RGBA"), (x, 70, 170, 170), pad=8)
    d = Draw(base); f = font(FONT_B, 16); t = "4 nominees await Senate confirmation"
    bb = d.textbbox((0,0), t, font=f); d.text(((W-(bb[2]-bb[0]))//2, 268), t, font=f, fill=WHITE)
    label_chip(base, "SEC · CFTC nominations")
    return base, {"kind":"composite","sources":[
        {"file":"Seal_of_the_United_States_Securities_and_Exchange_Commission.svg","license":"Public domain (U.S. government)","url":"https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Securities_and_Exchange_Commission.svg","credit":"SEC"},
        {"file":"Commodity_Futures_Trading_Commission_seal.svg","license":"Public domain (U.S. government)","url":"https://commons.wikimedia.org/wiki/File:Commodity_Futures_Trading_Commission_seal.svg","credit":"CFTC"},
        {"file":"United_States_Capitol_-_west_front.jpg","license":"Public domain (Architect of the Capitol)","url":"https://commons.wikimedia.org/wiki/File:United_States_Capitol_-_west_front.jpg","credit":"Architect of the Capitol"},
    ],"note":"Editorial composite for identification; no endorsement implied."}


def thumb_illinois_tax():
    il = fetch("https://upload.wikimedia.org/wikipedia/commons/e/e7/Seal_of_Illinois.svg", CACHE/"illinois-seal.svg")
    doj = fetch("https://upload.wikimedia.org/wikipedia/commons/5/54/Seal_of_the_United_States_Department_of_Justice.svg", CACHE/"doj-seal.svg")
    cap = fetch("https://upload.wikimedia.org/wikipedia/commons/7/70/State_Capitol_in_Springfield%2C_Illinois.jpg", CACHE/"illinois-capitol.jpg")
    base = darken(cover_fit(ImageOps.exif_transpose(Image.open(cap)).convert("RGB"), cy=0.4), 140)
    for logo, x in [(il, 130), (doj, 340)]:
        disc = Image.new("RGBA", sz((170, 170)), (0, 0, 0, 0))
        Draw(disc).ellipse([0, 0, 169, 169], fill=(255, 255, 255, 255))
        base.paste(disc.convert("RGB"), sz((x, 70)), disc)
        paste_contain(base, Image.open(logo).convert("RGBA"), (x, 70, 170, 170), pad=8)
    d = Draw(base); f = font(FONT_B, 18); t = "0.2% digital asset tax challenged in court"
    bb = d.textbbox((0,0), t, font=f); d.text(((W-(bb[2]-bb[0]))//2, 268), t, font=f, fill=WHITE)
    label_chip(base, "Illinois crypto tax")
    return base, {"kind":"composite","sources":[
        {"file":"Seal_of_Illinois.svg","license":"Public domain","url":"https://commons.wikimedia.org/wiki/File:Seal_of_Illinois.svg","credit":"State of Illinois"},
        {"file":"Seal_of_the_United_States_Department_of_Justice.svg","license":"Public domain (U.S. government)","url":"https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Department_of_Justice.svg","credit":"U.S. Department of Justice"},
        {"file":"State_Capitol_in_Springfield,_Illinois.jpg","license":"CC0","url":"https://commons.wikimedia.org/wiki/File:State_Capitol_in_Springfield,_Illinois.jpg","credit":"PhilDaBirdMan / Wikimedia Commons"},
    ],"note":"Editorial composite for identification; no endorsement implied."}


def thumb_dtcc_solana():
    dtcc = fetch("https://upload.wikimedia.org/wikipedia/commons/7/73/Depository_Trust_%26_Clearing_Corporation_logo.svg", CACHE/"dtcc-logo.svg")
    sol = fetch("https://cryptologos.cc/logos/solana-sol-logo.svg", CACHE/"solana-logo.svg")
    base = gradient_bg()
    card_w, card_h, gap, y0 = 220, 170, 110, 70
    x0 = (W - (2*card_w + gap))//2
    for i, (logo, bg) in enumerate([(dtcc, (255,255,255)), (sol, (0,0,0))]):
        x = x0 + i*(card_w+gap)
        tile = Image.new("RGBA", sz((card_w, card_h)), bg+(255,))
        mask = Image.new("L", sz((card_w, card_h)), 0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=16, fill=255)
        base.paste(tile.convert("RGB"), sz((x, y0)), mask)
        lg = Image.open(logo).convert("RGBA"); bgimg = Image.new("RGBA", lg.size, bg+(255,)); bgimg.paste(lg, sz((0,0)), lg)
        paste_contain(base, bgimg, (x, y0, card_w, card_h), pad=26)
    d = Draw(base); cx, cy = x0+card_w+gap//2, y0+card_h//2
    d.line([(cx-36,cy),(cx+30,cy)], fill=ORANGE, width=5); d.polygon([(cx+30,cy-11),(cx+46,cy),(cx+30,cy+11)], fill=ORANGE)
    f = font(FONT_B, 17); t = "Stocks, ETFs and Treasuries as tokens, 2H 2027"
    bb = d.textbbox((0,0), t, font=f); d.text(((W-(bb[2]-bb[0]))//2, y0+card_h+34), t, font=f, fill=WHITE)
    label_chip(base, "Tokenization · DTCC")
    return base, {"kind":"composite","sources":[
        {"file":"Depository_Trust_&_Clearing_Corporation_logo.svg","license":"Public domain (text logo)","url":"https://commons.wikimedia.org/wiki/File:Depository_Trust_%26_Clearing_Corporation_logo.svg","credit":"DTCC"},
        {"file":"solana-sol-logo.svg","license":"Logo","url":"https://cryptologos.cc/solana","credit":"Solana Foundation"},
    ],"note":"Editorial composite; trademarks belong to their owners."}


KRAKEN_ICON = "https://assets-cms.kraken.com/images/51n36hrp/facade/c8a90889d470969a2f7864a0bfa1814c28b21310-1024x1024.svg"

def thumb_payward_q3():
    icon = fetch(KRAKEN_ICON, CACHE/"kraken-app-icon-purple.svg")
    base = gradient_bg()
    d = Draw(base)
    paste_contain(base, Image.open(icon).convert("RGBA"), (60, 80, 200, 200), pad=0)
    # Payward Q3 2026 financial highlights (Nov 13, 2026)
    rows = [("Volume", "$353B", "-30% vs. Q3 2025"), ("Funded accounts", "7.1M", "+37% vs. Q3 2025"), ("Adj. EBITDA", "$60M", "vs. $178.6M a year ago")]
    fb, fs = font(FONT_B, 30), font(FONT_R, 15)
    for i, (k, v, sub) in enumerate(rows):
        y = 74 + i * 72
        d.text((300, y), k.upper(), font=font(FONT_B, 13), fill=MUTED)
        d.text((300, y + 16), v, font=fb, fill=WHITE)
        vw = d.textlength(v, font=fb)
        d.text((300 + vw + 14, y + 28), sub, font=fs, fill=ORANGE if sub.startswith("+") else (248, 113, 113) if sub.startswith("-") else MUTED)
    label_chip(base, "Kraken · Q3 2026 results")
    return base, {"kind":"composite","sources":[
        {"file":"Kraken app icon (SVG)","license":"Official press asset","url":"https://www.kraken.com/press/kraken-images","credit":"Kraken / Payward"},
        {"file":"Payward Q3 2026 financial highlights","license":"Figures cited","url":"https://www.payward.com/press-release/payward-q3-2026-financial-highlights","credit":"Payward"},
    ],"note":"Editorial composite; trademarks belong to their owners."}


def thumb_treasury_loans():
    btc = fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")
    eth = fetch("https://upload.wikimedia.org/wikipedia/commons/0/05/Ethereum_logo_2014.svg", CACHE/"ethereum-logo-2014.svg")
    base = gradient_bg()
    d = Draw(base)
    for logo, x in [(btc, 120), (eth, 350)]:
        disc = Image.new("RGBA", sz((170, 170)), (0, 0, 0, 0))
        Draw(disc).ellipse([0, 0, 169, 169], fill=(255, 255, 255, 255))
        base.paste(disc.convert("RGB"), sz((x, 62)), disc)
        paste_contain(base, Image.open(logo).convert("RGBA"), (x, 62, 170, 170), pad=22)
    # padlock-style chain between the coins
    cx, cy = 320, 147
    for k in (-14, 14):
        d.ellipse([cx + k - 16, cy - 10, cx + k + 16, cy + 10], outline=ORANGE, width=4)
    f = font(FONT_B, 18); t = "Coins pledged as loan collateral"
    bb = d.textbbox((0, 0), t, font=f); d.text(((W - (bb[2] - bb[0])) // 2, 262), t, font=f, fill=WHITE)
    label_chip(base, "Crypto treasury firms")
    return base, {"kind":"composite","sources":[
        {"file":"Bitcoin.svg","license":"Public domain","url":"https://commons.wikimedia.org/wiki/File:Bitcoin.svg","credit":"Bitcoin logo"},
        {"file":"Ethereum_logo_2014.svg","license":"CC BY 3.0","url":"https://commons.wikimedia.org/wiki/File:Ethereum_logo_2014.svg","credit":"Ethereum Foundation"},
    ],"note":"Editorial composite; trademarks belong to their owners."}


def thumb_btc_below_67k():
    """Kraken XBTUSD daily closes, Oct 1 - Nov 14, 2026 (Nov 14 = latest trade at build time)."""
    xs, closes = kraken_ohlc(1440)
    start = datetime(2026, 10, 1, tzinfo=timezone.utc); end = datetime(2026, 11, 15, tzinfo=timezone.utc)
    pts = [(x, c) for x, c in zip(xs, closes) if start <= x < end]
    xs, closes = [p[0] for p in pts], [p[1] for p in pts]
    fig, ax = plt.subplots(figsize=(6.4,3.6), dpi=100); fig.patch.set_facecolor("#0f1419")
    style_ax(ax, "")
    ax.plot(xs, closes, color="#f7931a", linewidth=2.0)
    ax.fill_between(xs, closes, min(closes) * 0.97, color="#f87171", alpha=0.18)
    ax.set_ylim(min(closes) * 0.97, max(closes) * 1.06)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v,_: f"${v/1000:.0f}k"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    im = chart_to_image(fig)
    label_chip(im, "Bitcoin daily close since Oct. 1 (Kraken)")
    return im, {"kind":"chart","sources":[
        {"file":"Kraken OHLC XBTUSD interval=1440","license":"Kraken public API","url":"https://docs.kraken.com/api/docs/rest-api/get-ohlc-data","credit":"Daily BTC/USD closes, Oct 1 - Nov 14, 2026, from Kraken"}
    ]}


def thumb_unocoin_keys():
    """Original 2-of-3 multisig diagram with Unocoin and BitGo logos (identification only)."""
    uno = fetch("https://upload.wikimedia.org/wikipedia/commons/f/f8/Unocoin-logo.png", CACHE/"unocoin-logo.png")
    bitgo = fetch("https://upload.wikimedia.org/wikipedia/commons/b/be/BitGo_Color_Large.png", CACHE/"bitgo-logo.png")
    base = gradient_bg(); d = Draw(base)
    RED, GRAYC = (248, 113, 113), (100, 116, 139)
    cols = [(60, "User key", "Unocoin", RED, "used"), (245, "Backup key", "Unocoin", RED, "used"), (430, "BitGo key", "BitGo", GRAYC, "not used")]
    for x, name, owner, col, status in cols:
        tile = Image.new("RGBA", sz((150, 150)), (0, 0, 0, 0))
        Draw(tile).rounded_rectangle([0, 0, 149, 149], radius=18, fill=(255, 255, 255, 255))
        base.paste(tile.convert("RGB"), sz((x, 62)), tile)
        logo = uno if owner == "Unocoin" else bitgo
        paste_contain(base, Image.open(logo).convert("RGBA"), (x, 62, 150, 70), pad=12)
        # simple key glyph
        kx, ky = x + 52, 160
        d.ellipse([kx - 18, ky - 18, kx + 18, ky + 18], outline=col, width=6)
        d.line([(kx + 18, ky), (kx + 66, ky)], fill=col, width=6)
        d.line([(kx + 50, ky), (kx + 50, ky + 14)], fill=col, width=6)
        d.line([(kx + 62, ky), (kx + 62, ky + 12)], fill=col, width=6)
        f = font(FONT_B, 16); tw = d.textlength(name, font=f); d.text((x + 75 - tw / 2, 226), name, font=f, fill=WHITE)
        f2 = font(FONT_R, 13); t2 = f"{owner} · {status}"; tw = d.textlength(t2, font=f2); d.text((x + 75 - tw / 2, 250), t2, font=f2, fill=col)
    f = font(FONT_B, 18); t = "2 of 3 keys signed, so a BitGo freeze could not stop it"
    tw = d.textlength(t, font=f); d.text(((W - tw) / 2, 296), t, font=f, fill=ORANGE)
    label_chip(base, "Unocoin · 2-of-3 multisig wallet")
    return base, {"kind":"composite","sources":[
        {"file":"Unocoin-logo.png","license":"CC BY-SA 4.0","url":"https://commons.wikimedia.org/wiki/File:Unocoin-logo.png","credit":"Unocoin / Wikimedia Commons"},
        {"file":"BitGo_Color_Large.png","license":"CC BY-SA 4.0","url":"https://commons.wikimedia.org/wiki/File:BitGo_Color_Large.png","credit":"BitGo / Wikimedia Commons"},
        {"file":"2-of-3 key diagram","license":"PlainBTC original","url":"https://www.bitgo.com/resources/blog/unocoin-security-incident/","credit":"PlainBTC, based on BitGo's Nov. 13, 2026 description"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}


def thumb_alt_selloff():
    """Kraken hourly closes for BTC, ETH, XRP, SOL as % change from Nov 13 19:00 UTC to Nov 14 19:00 UTC."""
    t0 = datetime(2026, 11, 13, 19, tzinfo=timezone.utc); t1 = datetime(2026, 11, 14, 19, tzinfo=timezone.utc)
    fig, ax = plt.subplots(figsize=(6.4,3.6), dpi=100); fig.patch.set_facecolor("#0f1419")
    style_ax(ax, "")
    for name, pair, col in [("BTC", "XBTUSD", "#f7931a"), ("ETH", "ETHUSD", "#818cf8"), ("XRP", "XRPUSD", "#cbd5e1"), ("SOL", "SOLUSD", "#f87171")]:
        xs, closes = kraken_ohlc(60, pair)
        pts = [(x, c) for x, c in zip(xs, closes) if t0 <= x <= t1]
        base_px = pts[0][1]
        ys = [(c / base_px - 1) * 100 for _, c in pts]
        ax.plot([p[0] for p in pts], ys, color=col, linewidth=2.0, label=name)
    ax.axhline(0, color="#475569", linewidth=1)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v,_: f"{v:.0f}%"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    leg = ax.legend(loc="lower left", fontsize=9, frameon=False)
    for t in leg.get_texts(): t.set_color("#e2e8f0")
    im = chart_to_image(fig)
    label_chip(im, "24-hour change, Nov. 13-14 (Kraken, UTC)")
    return im, {"kind":"chart","sources":[
        {"file":"Kraken OHLC XBTUSD/ETHUSD/XRPUSD/SOLUSD interval=60","license":"Kraken public API","url":"https://docs.kraken.com/api/docs/rest-api/get-ohlc-data","credit":"Hourly closes, Nov 13 19:00 - Nov 14 19:00 UTC, from Kraken"}
    ]}


def thumb_binance_reopen():
    """Binance logo (identification) with the figure from Binance's Nov 14, 2026 X post."""
    binance = fetch("https://upload.wikimedia.org/wikipedia/commons/e/e8/Binance_Logo.svg", CACHE/"binance-logo.svg")
    base = gradient_bg()
    card_w, card_h = 230, 200
    x, y = 70, 80
    tile = Image.new("RGBA", sz((card_w, card_h)), (26,35,50,235))
    mask = Image.new("L", sz((card_w, card_h)), 0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=16, fill=255)
    base.paste(tile.convert("RGB"), sz((x, y)), mask)
    paste_contain(base, Image.open(binance).convert("RGBA"), (x, y, card_w, card_h), pad=24)
    d = Draw(base)
    d.text((350, 92), "87", font=font(FONT_B, 92), fill=ORANGE)
    d.text((352, 200), "networks reopened", font=font(FONT_B, 22), fill=WHITE)
    d.text((352, 232), "for withdrawals this week", font=font(FONT_R, 18), fill=(203,213,225))
    label_chip(base, "Binance · withdrawals")
    return base, {"kind":"composite","sources":[
        {"file":"Binance_Logo.svg","license":"Logo","url":"https://commons.wikimedia.org/wiki/File:Binance_Logo.svg","credit":"Binance"},
        {"file":"Binance post on X, Nov. 14, 2026","license":"Figure cited","url":"https://x.com/binance/status/2121452596171010552","credit":"Binance"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}


def thumb_btc_below_64k():
    """Kraken XBTUSD daily lows, Aug 1 - Nov 14, 2026: back to the mid-August lows."""
    xs, _c = kraken_ohlc(1440)
    url = "https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1440"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60, context=CTX) as r:
        rows = next(v for k, v in json.load(r)["result"].items() if k != "last")
    start = datetime(2026, 8, 1, tzinfo=timezone.utc); end = datetime(2026, 11, 15, tzinfo=timezone.utc)
    pts = [(datetime.fromtimestamp(r[0], tz=timezone.utc), float(r[3])) for r in rows]
    pts = [p for p in pts if start <= p[0] < end]
    xs, lows = [p[0] for p in pts], [p[1] for p in pts]
    fig, ax = plt.subplots(figsize=(6.4,3.6), dpi=100); fig.patch.set_facecolor("#0f1419")
    style_ax(ax, "")
    ax.plot(xs, lows, color="#f7931a", linewidth=2.0)
    ax.axhline(lows[-1], color="#38bdf8", linestyle="--", linewidth=1.2)
    ax.set_ylim(min(lows) * 0.97, max(lows) * 1.04)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v,_: f"${v/1000:.0f}k"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    im = chart_to_image(fig)
    label_chip(im, "Bitcoin daily low since Aug. 1 (Kraken)")
    return im, {"kind":"chart","sources":[
        {"file":"Kraken OHLC XBTUSD interval=1440","license":"Kraken public API","url":"https://docs.kraken.com/api/docs/rest-api/get-ohlc-data","credit":"Daily BTC/USD lows, Aug 1 - Nov 14, 2026, from Kraken"}
    ]}


def thumb_kava_hack():
    """Kava logo (identification) with the drained amount from The Block's Nov 14, 2026 report."""
    kava = fetch("https://cryptologos.cc/logos/kava-kava-logo.svg", CACHE/"kava-logo.svg")
    base = gradient_bg()
    card_w, card_h = 230, 200
    x, y = 70, 80
    tile = Image.new("RGBA", sz((card_w, card_h)), (255,255,255,255))
    mask = Image.new("L", sz((card_w, card_h)), 0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=16, fill=255)
    base.paste(tile.convert("RGB"), sz((x, y)), mask)
    paste_contain(base, Image.open(kava).convert("RGBA"), (x, y, card_w, card_h), pad=30)
    d = Draw(base)
    d.text((350, 92), "55.2M", font=font(FONT_B, 80), fill=ORANGE)
    d.text((352, 200), "KAVA drained", font=font(FONT_B, 22), fill=WHITE)
    d.text((352, 232), "from Kava Lend, about $3.76M", font=font(FONT_R, 18), fill=(203,213,225))
    label_chip(base, "Kava Lend · exploit")
    return base, {"kind":"composite","sources":[
        {"file":"kava-kava-logo.svg","license":"Logo","url":"https://cryptologos.cc/kava","credit":"Kava"},
        {"file":"The Block, Nov. 14, 2026","license":"Figure cited","url":"https://www.theblock.co/news/defi/2026-11-14-kava-lend-loses-roughly-3-8-million-to-hack-sending-kava-token-down-nearly-40-440350","credit":"The Block"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}


def thumb_btc_62k_low():
    """Bitcoin logo (public domain, identification) with the Kraken low from Kraken's public OHLC data."""
    btc = fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")
    base = gradient_bg()
    card_w, card_h = 230, 200
    x, y = 60, 80
    tile = Image.new("RGBA", sz((card_w, card_h)), (255,255,255,255))
    mask = Image.new("L", sz((card_w, card_h)), 0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=16, fill=255)
    base.paste(tile.convert("RGB"), sz((x, y)), mask)
    paste_contain(base, Image.open(btc).convert("RGBA"), (x, y, card_w, card_h), pad=30)
    d = Draw(base)
    d.text((320, 100), "$61,970", font=font(FONT_B, 60), fill=ORANGE)
    d.text((322, 192), "Bitcoin low on Kraken", font=font(FONT_B, 22), fill=WHITE)
    d.text((322, 224), "lowest price since July 13", font=font(FONT_R, 18), fill=(203,213,225))
    label_chip(base, "Bitcoin · four-month low")
    return base, {"kind":"composite","sources":[
        {"file":"Bitcoin.svg","license":"Public domain","url":"https://commons.wikimedia.org/wiki/File:Bitcoin.svg","credit":"Bitcoin logo"},
        {"file":"Kraken OHLC XBTUSD","license":"Kraken public API","url":"https://docs.kraken.com/api/docs/rest-api/get-ohlc-data","credit":"Kraken BTC/USD low, Nov. 15, 2026 (UTC)"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}


def thumb_coinone_breach():
    """Coinone logo (cropped from Coinone's official share image, identification) with the count from Coinone's notice."""
    src = fetch("https://image-public.coinone.co.kr/og/og_talk.png", CACHE/"coinone-og.png")
    logo = Image.open(src).convert("RGBA").crop((261, 233, 917, 380))
    base = gradient_bg()
    card_w, card_h = 250, 200
    x, y = 50, 80
    tile = Image.new("RGBA", sz((card_w, card_h)), (0,68,210,255))
    mask = Image.new("L", sz((card_w, card_h)), 0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=16, fill=255)
    base.paste(tile.convert("RGB"), sz((x, y)), mask)
    paste_contain(base, logo, (x, y, card_w, card_h), pad=18)
    d = Draw(base)
    d.text((340, 92), "11", font=font(FONT_B, 92), fill=ORANGE)
    d.text((342, 200), "kinds of personal data", font=font(FONT_B, 22), fill=WHITE)
    d.text((342, 232), "may have leaked from support", font=font(FONT_R, 18), fill=(203,213,225))
    label_chip(base, "Coinone · data breach")
    return base, {"kind":"composite","sources":[
        {"file":"og_talk.png","license":"Logo","url":"https://image-public.coinone.co.kr/og/og_talk.png","credit":"Coinone"},
        {"file":"Coinone notice, Nov. 15, 2026","license":"Figure cited","url":"https://coinone.co.kr/info/notice/5950","credit":"Coinone"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}


def thumb_stusdt_wind_down():
    """stUSDT logo from stusdt.io (identification) with DefiLlama's value-locked figure."""
    logo = fetch("https://stusdt.io/logo192.png", CACHE/"stusdt-logo192.png")
    base = gradient_bg()
    card_w, card_h = 230, 200
    x, y = 60, 80
    tile = Image.new("RGBA", sz((card_w, card_h)), (255,255,255,255))
    mask = Image.new("L", sz((card_w, card_h)), 0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=16, fill=255)
    base.paste(tile.convert("RGB"), sz((x, y)), mask)
    paste_contain(base, Image.open(logo).convert("RGBA"), (x, y, card_w, card_h), pad=24)
    d = Draw(base)
    d.text((330, 100), "$8.4M", font=font(FONT_B, 76), fill=ORANGE)
    d.text((332, 200), "value locked in stUSDT", font=font(FONT_B, 22), fill=WHITE)
    d.text((332, 232), "down from a $2.3B peak in 2023", font=font(FONT_R, 18), fill=(203,213,225))
    label_chip(base, "stUSDT · wind down")
    return base, {"kind":"composite","sources":[
        {"file":"logo192.png","license":"Logo","url":"https://stusdt.io/logo192.png","credit":"stUSDT"},
        {"file":"DefiLlama stUSDT TVL, Nov. 15, 2026","license":"Figure cited","url":"https://defillama.com/protocol/stusdt","credit":"DefiLlama"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}


def thumb_luxor_hashrate_hijack():
    """Luxor logo (cropped from Luxor's official share image) and OCEAN logotype (ocean.xyz), identification only."""
    src = fetch("https://storage.googleapis.com/luxcorp-assets/images/corp-site-premium/product-banners/default-og.png", CACHE/"luxor-og.png")
    luxor = Image.open(src).convert("RGBA").crop((250, 226, 934, 400))
    ocean = Image.open(fetch("https://ocean.xyz/static/assets/home/logotype.svg", CACHE/"ocean-logotype.svg")).convert("RGBA")
    base = gradient_bg()
    card_w, card_h = 250, 110
    for (img, bg, y) in ((luxor, (10,10,10,255), 70), (ocean, (10,22,40,255), 196)):
        x = 40
        tile = Image.new("RGBA", sz((card_w, card_h)), bg)
        mask = Image.new("L", sz((card_w, card_h)), 0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=14, fill=255)
        base.paste(tile.convert("RGB"), sz((x, y)), mask)
        paste_contain(base, img, (x, y, card_w, card_h), pad=16)
    d = Draw(base)
    d.text((320, 100), "13 EH/s", font=font(FONT_B, 54), fill=ORANGE)
    d.text((322, 180), "of mining power", font=font(FONT_B, 22), fill=WHITE)
    d.text((322, 212), "sent to OCEAN, reports say", font=font(FONT_R, 18), fill=(203,213,225))
    label_chip(base, "Luxor Commander · hijack")
    return base, {"kind":"composite","sources":[
        {"file":"default-og.png","license":"Logo","url":"https://storage.googleapis.com/luxcorp-assets/images/corp-site-premium/product-banners/default-og.png","credit":"Luxor Technology"},
        {"file":"logotype.svg","license":"Logo","url":"https://ocean.xyz/static/assets/home/logotype.svg","credit":"OCEAN"},
        {"file":"CoreX Hosting estimate via Bitcoin.com News, Nov. 15, 2026","license":"Figure cited","url":"https://news.bitcoin.com/security/luxor-confirms-bitcoin-mining-hack-and-reveals-ai-enabled-attack/","credit":"Bitcoin.com News"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}


def thumb_germany_customs_crypto():
    """German customs (Zoll) logo, public domain on Wikimedia Commons, with the bill's threshold."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/1/11/Zoll.svg", CACHE/"zoll.svg")).convert("RGBA")
    base = gradient_bg()
    card_w, card_h = 250, 200
    x, y = 50, 80
    tile = Image.new("RGBA", sz((card_w, card_h)), (255,255,255,255))
    mask = Image.new("L", sz((card_w, card_h)), 0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=16, fill=255)
    base.paste(tile.convert("RGB"), sz((x, y)), mask)
    paste_contain(base, logo, (x, y, card_w, card_h), pad=20)
    d = Draw(base)
    d.text((320, 100), "€100,000", font=font(FONT_B, 50), fill=ORANGE)
    d.text((322, 180), "crypto, unclear origin", font=font(FONT_B, 22), fill=WHITE)
    d.text((322, 212), "held up to 180 days", font=font(FONT_R, 18), fill=(203,213,225))
    label_chip(base, "Germany · customs law")
    return base, {"kind":"composite","sources":[
        {"file":"Zoll.svg","license":"Public domain","url":"https://commons.wikimedia.org/wiki/File:Zoll.svg","credit":"German Federal Customs Service logo"},
        {"file":"Bundestag bill, Drucksache 21/9136","license":"Figure cited","url":"https://bundestag.parlamente.org/drucksache/21/9136","credit":"Deutscher Bundestag"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}



def thumb_strategy_485_btc():
    """Strategy logo (2025, public domain on Wikimedia Commons) with the holdings from Strategy's Nov. 16, 2026 Form 8-K."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/3/3e/Strategy_logo_%282025%29.svg", CACHE/"strategy-logo-2025.svg")).convert("RGBA")
    base = gradient_bg()
    card_w, card_h = 250, 200
    x, y = 50, 80
    tile = Image.new("RGBA", sz((card_w, card_h)), (255,255,255,255))
    mask = Image.new("L", sz((card_w, card_h)), 0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=16, fill=255)
    base.paste(tile.convert("RGB"), sz((x, y)), mask)
    paste_contain(base, logo, (x, y, card_w, card_h), pad=24)
    d = Draw(base)
    d.text((326, 104), "+485 BTC", font=font(FONT_B, 48), fill=ORANGE)
    d.text((332, 180), "850,849 BTC in total", font=font(FONT_B, 22), fill=WHITE)
    d.text((332, 212), "average cost $75,452 per coin", font=font(FONT_R, 18), fill=(203,213,225))
    label_chip(base, "Strategy · weekly buy")
    return base, {"kind":"composite","sources":[
        {"file":"Strategy_logo_(2025).svg","license":"Public domain","url":"https://commons.wikimedia.org/wiki/File:Strategy_logo_(2025).svg","credit":"Strategy logo"},
        {"file":"Strategy Form 8-K, Nov. 16, 2026","license":"Figure cited","url":"https://www.strategy.com/press/strategy-acquires-485-btc-and-repurchases-228-million-of-strc_11-16-2026","credit":"Strategy"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}


def thumb_fear_greed_10():
    """Original gauge graphic drawn from Alternative.me's Crypto Fear & Greed Index value (10 on Nov. 16, 2026)."""
    import math
    base = gradient_bg()
    d = Draw(base)
    cx, cy, r = 190, 270, 150
    bands = [(0, 25, (220, 38, 38)), (25, 46, (249, 115, 22)), (46, 55, (234, 179, 8)), (55, 75, (132, 204, 22)), (75, 100, (22, 163, 74))]
    for lo, hi, col in bands:
        d.arc([cx-r, cy-r, cx+r, cy+r], start=180 + lo*1.8, end=180 + hi*1.8, fill=col, width=34)
    val = 10
    ang = math.radians(180 + val*1.8)
    nx, ny = cx + (r-30)*math.cos(ang), cy + (r-30)*math.sin(ang)
    d.line([cx, cy, nx, ny], fill=WHITE, width=7)
    d.ellipse([cx-12, cy-12, cx+12, cy+12], fill=WHITE)
    d.text((cx-r-6, cy+12), "0", font=font(FONT_R, 16), fill=(203,213,225))
    d.text((cx+r-22, cy+12), "100", font=font(FONT_R, 16), fill=(203,213,225))
    d.text((390, 96), "10", font=font(FONT_B, 96), fill=ORANGE)
    d.text((392, 214), "Extreme fear", font=font(FONT_B, 24), fill=WHITE)
    d.text((392, 248), "lowest since June 10", font=font(FONT_R, 18), fill=(203,213,225))
    label_chip(base, "Crypto Fear & Greed Index")
    return base, {"kind":"graphic","sources":[
        {"file":"Alternative.me Crypto Fear & Greed Index, Nov. 16, 2026","license":"Data with attribution","url":"https://alternative.me/crypto/fear-and-greed-index/","credit":"Alternative.me"},
    ],"note":"Original PlainBTC gauge graphic; value from Alternative.me."}


def thumb_lighter_api_key():
    """Lighter logo (identification) with the withdrawn amount traced by Bitquery on Nov. 16, 2026."""
    logo = fetch("https://coin-images.coingecko.com/coins/images/71121/large/lighter.png", CACHE/"lighter-logo.png")
    base = gradient_bg()
    card_w, card_h = 230, 200
    x, y = 70, 80
    tile = Image.new("RGBA", sz((card_w, card_h)), (6,6,6,255))
    mask = Image.new("L", sz((card_w, card_h)), 0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=16, fill=255)
    base.paste(tile.convert("RGB"), sz((x, y)), mask)
    paste_contain(base, Image.open(logo).convert("RGBA"), (x, y, card_w, card_h), pad=20)
    d = Draw(base)
    d.text((350, 100), "$10.4M", font=font(FONT_B, 66), fill=ORANGE)
    d.text((352, 200), "USDC withdrawn", font=font(FONT_B, 22), fill=WHITE)
    d.text((352, 232), "via one trader's leaked API key", font=font(FONT_R, 18), fill=(203,213,225))
    label_chip(base, "Lighter · leaked API key")
    return base, {"kind":"composite","sources":[
        {"file":"lighter.png","license":"Logo","url":"https://www.coingecko.com/en/coins/lighter","credit":"Lighter (logo via CoinGecko)"},
        {"file":"Bitquery, Nov. 16, 2026","license":"Figure cited","url":"https://bitquery.io/investigations/lighter-hack","credit":"Bitquery"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}


def thumb_chainflip_vault_drain():
    """Chainflip logo (identification) + vault diagram; amounts from the Ethereum transaction
    0xc928950f... (block 26,461,896, Nov. 21, 2026 07:10:59 UTC) and the $4.86M estimate cited by The Block / CoinDesk."""
    logo = fetch("https://coin-images.coingecko.com/coins/images/25576/large/kdt_AgmT_400x400.png", CACHE/"chainflip-logo.png")
    base = gradient_bg(top=(28, 14, 40), bottom=(8, 10, 16))
    d = Draw(base)
    GREEN, PINK = (70, 218, 150), (255, 76, 160)
    # logo tile
    lx, ly, ls = 34, 70, 128
    tile = Image.new("RGBA", sz((ls, ls)), (0, 0, 0, 255))
    mask = Image.new("L", sz((ls, ls)), 0); Draw(mask).rounded_rectangle([0, 0, ls-1, ls-1], radius=18, fill=255)
    base.paste(tile.convert("RGB"), sz((lx, ly)), mask)
    paste_contain(base, Image.open(logo).convert("RGBA"), (lx, ly, ls, ls), pad=4)
    d = Draw(base)
    d.text((lx + 4, ly + ls + 14), "Chainflip", font=font(FONT_B, 20), fill=WHITE)
    d.text((lx + 4, ly + ls + 42), "cross-chain swaps", font=font(FONT_R, 13), fill=MUTED)
    # vault box
    vx0, vy0, vx1, vy1 = 190, 62, 392, 300
    d.rounded_rectangle([vx0, vy0, vx1, vy1], radius=16, fill=(18, 22, 32), outline=GREEN, width=2)
    d.text((vx0 + 16, vy0 + 14), "ETHEREUM VAULT", font=font(FONT_B, 14), fill=GREEN)
    rows = [("520.22", "ETH"), ("3,249,631", "USDC"), ("758,141", "USDT")]
    y = vy0 + 50
    for amt, sym in rows:
        d.rounded_rectangle([vx0 + 14, y, vx1 - 14, y + 50], radius=10, fill=(32, 38, 54))
        d.text((vx0 + 26, y + 8), amt, font=font(FONT_B, 22), fill=WHITE)
        d.text((vx0 + 26, y + 33), sym, font=font(FONT_R, 11), fill=MUTED)
        y += 60
    # arrow
    ay = 181
    d.line([(vx1 + 6, ay), (440, ay)], fill=PINK, width=4)
    d.polygon([(440, ay - 11), (458, ay), (440, ay + 11)], fill=PINK)
    # outflow box
    ox0 = 466
    d.text((ox0, 110), "≈ $4.86M", font=font(FONT_B, 27), fill=ORANGE)
    d.text((ox0, 150), "out in one", font=font(FONT_B, 16), fill=WHITE)
    d.text((ox0, 172), "validly signed", font=font(FONT_B, 16), fill=WHITE)
    d.text((ox0, 194), "transaction", font=font(FONT_B, 16), fill=WHITE)
    d.text((ox0, 232), "then into", font=font(FONT_R, 14), fill=(203, 213, 225))
    d.text((ox0, 252), "Tornado Cash", font=font(FONT_R, 14), fill=(203, 213, 225))
    d.text((ox0, 272), "within ~9 minutes", font=font(FONT_R, 14), fill=(203, 213, 225))
    label_chip(base, "Chainflip · Nov. 21, 2026 · vault drain")
    return base, {"kind": "composite", "sources": [
        {"file": "chainflip-logo.png", "license": "Logo", "url": "https://www.coingecko.com/en/coins/chainflip", "credit": "Chainflip (logo via CoinGecko)"},
        {"file": "Ethereum tx 0xc928950f79b4e4697af674310d1f3a08c2659adc4d60e719f3af90ab023ff20f", "license": "Public blockchain data", "url": "https://eth.blockscout.com/tx/0xc928950f79b4e4697af674310d1f3a08c2659adc4d60e719f3af90ab023ff20f", "credit": "Blockscout"},
        {"file": "The Block / CoinDesk, Nov. 21, 2026", "license": "Figure cited", "url": "https://www.theblock.co/news/defi/2026-11-21-chainflips-flip-drops-34-after-attacker-drains-4-86-million-from-vault-with-suspected-key-compromise-444804", "credit": "The Block"},
    ], "note": "Editorial composite for identification; trademarks belong to their owners."}


def thumb_custodia_scotus():
    """U.S. Supreme Court building (Joe Ravi, CC BY-SA 3.0) with the Fed seal for identification."""
    court = fetch("https://upload.wikimedia.org/wikipedia/commons/d/da/Panorama_of_United_States_Supreme_Court_Building_at_Dusk.jpg", CACHE/"scotus-dusk.jpg")
    fed = fetch("https://upload.wikimedia.org/wikipedia/commons/7/73/Seal_of_the_United_States_Federal_Reserve_Board.svg", CACHE/"fed-seal.svg")
    base = cover_fit(open_rgb(court), cy=0.5)
    overlay = Image.new("RGBA", base.size, (0,0,0,0)); Draw(overlay).rectangle([0,int(H*0.70),W,H], fill=(8,14,28,200))
    base = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")
    tile = Image.new("RGBA", sz((96, 96)), (255,255,255,255))
    mask = Image.new("L", sz((96, 96)), 0); Draw(mask).ellipse([0,0,95,95], fill=255)
    base.paste(tile.convert("RGB"), sz((W-116, H-112)), mask)
    paste_contain(base, Image.open(fed).convert("RGBA"), (W-116, H-112, 96, 96), pad=6)
    d = Draw(base)
    d.text((20, H-84), "Certiorari denied", font=font(FONT_B, 30), fill=WHITE)
    d.text((22, H-44), "Custodia Bank v. Fed Board, No. 26-62", font=font(FONT_R, 17), fill=(203,213,225))
    label_chip(base, "Supreme Court · Fed master account")
    return base, {"kind":"composite","sources":[
        {"file":"Panorama_of_United_States_Supreme_Court_Building_at_Dusk.jpg","license":"CC BY-SA 3.0","url":"https://commons.wikimedia.org/wiki/File:Panorama_of_United_States_Supreme_Court_Building_at_Dusk.jpg","credit":"Joe Ravi / Wikimedia Commons"},
        {"file":"Seal_of_the_United_States_Federal_Reserve_Board.svg","license":"Public domain","url":"https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Federal_Reserve_Board.svg","credit":"Federal Reserve Board"},
        {"file":"Supreme Court order list, Nov. 16, 2026","license":"Fact cited","url":"https://www.supremecourt.gov/orders/courtorders/111626zor_cb7d.pdf","credit":"Supreme Court of the United States"},
    ],"note":"Editorial composite; seal used for identification."}


def thumb_solana_1_0():
    """Solana logo (identification) with a SOL/USD daily chart from Kraken OHLC."""
    sol = fetch("https://cryptologos.cc/logos/solana-sol-logo.svg", CACHE/"solana-logo.svg")
    xs, closes = kraken_ohlc(1440, "SOLUSD")
    xs, closes = xs[-75:], closes[-75:]
    base = gradient_bg()
    tile = Image.new("RGBA", sz((170, 170)), (0,0,0,255))
    mask = Image.new("L", sz((170, 170)), 0); Draw(mask).rounded_rectangle([0,0,169,169], radius=18, fill=255)
    base.paste(tile.convert("RGB"), sz((36, 70)), mask)
    paste_contain(base, Image.open(sol).convert("RGBA"), (36, 70, 170, 170), pad=26)
    d = Draw(base)
    d.text((44, 262), "mainnet beta", font=font(FONT_R, 22), fill=MUTED)
    tw = d.textlength("mainnet beta", font=font(FONT_R, 22))
    d.line([(44, 276), (44+tw, 276)], fill=(248,113,113), width=3)
    d.text((44, 294), "→ Solana 1.0", font=font(FONT_B, 28), fill=ORANGE)
    fig, ax = plt.subplots(figsize=(3.4, 2.4), dpi=120); fig.patch.set_facecolor("#0f1419")
    style_ax(ax, "SOL/USD daily close (Kraken)")
    ax.plot(xs, closes, color="#f7931a", linewidth=1.8)
    ax.fill_between(xs, closes, min(closes)*0.97, color="#f7931a", alpha=0.12)
    ax.xaxis.set_major_locator(mdates.MonthLocator()); ax.xaxis.set_major_formatter(mdates.DateFormatter("%b")); ax.yaxis.set_major_formatter(lambda v, _p: f"${v:,.0f}")
    chart = ImageOps.fit(chart_to_image(fig), sz((372, 262)), method=Image.Resampling.LANCZOS)
    base.paste(chart, sz((W-392, 58)))
    label_chip(base, "Solana · protocol version 1.0")
    return base, {"kind":"composite","sources":[
        {"file":"solana-sol-logo.svg","license":"Logo","url":"https://cryptologos.cc/solana","credit":"Solana Foundation"},
        {"file":"Kraken SOLUSD daily OHLC","license":"Public market data","url":"https://api.kraken.com/0/public/OHLC?pair=SOLUSD&interval=1440","credit":"Kraken"},
    ],"note":"Editorial composite; trademarks belong to their owners."}


def thumb_optimizely_clipper():
    """Optimizely wordmark (identification, cropped from optimizely.com's share image) with Report URI's count."""
    src = fetch("https://images3.cmp.optimizely.com/Zz1hOTU5MjFjNDY5MWYxMWYxOTU5NmZlODFjZDBjMWExMg==?width=1200", CACHE/"optimizely-og.png")
    logo = Image.open(src).convert("RGBA").crop((130, 200, 1060, 430))
    base = gradient_bg()
    card_w, card_h = 270, 170
    x, y = 40, 95
    tile = Image.new("RGBA", sz((card_w, card_h)), (228,240,218,255))
    mask = Image.new("L", sz((card_w, card_h)), 0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=16, fill=255)
    base.paste(tile.convert("RGB"), sz((x, y)), mask)
    paste_contain(base, logo, (x, y, card_w, card_h), pad=18)
    d = Draw(base)
    d.text((340, 96), "178", font=font(FONT_B, 72), fill=ORANGE)
    d.text((342, 190), "organizations' sites", font=font(FONT_B, 22), fill=WHITE)
    d.text((342, 222), "served wallet-address-", font=font(FONT_R, 18), fill=(203,213,225))
    d.text((342, 246), "swapping code on Nov. 16", font=font(FONT_R, 18), fill=(203,213,225))
    label_chip(base, "Optimizely · supply-chain attack")
    return base, {"kind":"composite","sources":[
        {"file":"optimizely.com og:image","license":"Logo","url":"https://www.optimizely.com/","credit":"Optimizely (logo, identification only)"},
        {"file":"Report URI, Nov. 16, 2026","license":"Figure cited","url":"https://blog.report-uri.com/worlds-largest-brands-infected-with-malware-via-optimizely/","credit":"Report URI (Scott Helme)"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}


def thumb_coingecko_solana():
    """CoinGecko logo (cropped from coingecko.com's share image) and Solana logo, identification only."""
    src = fetch("https://static.coingecko.com/s/social_image_cards/social_image_card_standard-152325d6e2be21a5365b167d97eee4819d9565e232425c65ad47f3d2d7b2ea79.png", CACHE/"coingecko-og.png")
    cg = Image.open(src).convert("RGBA").crop((95, 125, 385, 200))
    sol = fetch("https://cryptologos.cc/logos/solana-sol-logo.svg", CACHE/"solana-logo.svg")
    base = gradient_bg()
    for (x, y, w, h, col, im, pad) in [(40, 70, 300, 120, (13,18,22,255), cg, 16), (40, 210, 300, 110, (0,0,0,255), Image.open(sol).convert("RGBA"), 22)]:
        tile = Image.new("RGBA", sz((w, h)), col)
        mask = Image.new("L", sz((w, h)), 0); Draw(mask).rounded_rectangle([0,0,w-1,h-1], radius=16, fill=255)
        base.paste(tile.convert("RGB"), sz((x, y)), mask)
        paste_contain(base, im, (x, y, w, h), pad=pad)
    d = Draw(base)
    d.text((372, 100), "18M", font=font(FONT_B, 72), fill=ORANGE)
    d.text((374, 192), "registered users", font=font(FONT_B, 22), fill=WHITE)
    d.text((374, 224), "majority interest, terms", font=font(FONT_R, 18), fill=(203,213,225))
    d.text((374, 248), "not disclosed", font=font(FONT_R, 18), fill=(203,213,225))
    label_chip(base, "Solana Foundation · CoinGecko")
    return base, {"kind":"composite","sources":[
        {"file":"coingecko.com og:image","license":"Logo","url":"https://www.coingecko.com/","credit":"CoinGecko (logo, identification only)"},
        {"file":"solana-sol-logo.svg","license":"Logo","url":"https://cryptologos.cc/solana","credit":"Solana Foundation"},
        {"file":"Solana Foundation via CoinDesk, Nov. 17, 2026","license":"Figure cited","url":"https://www.coindesk.com/business/2026/11/17/solana-foundation-takes-majority-stake-in-crypto-data-provider-coingecko","credit":"CoinDesk"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}



def thumb_trezor_skladon():
    """Trezor logo mark (official favicon from trezor.io, identification only) with Trezor's order count."""
    src = fetch("https://trezor.io/favicon/android-chrome-512x512.png", CACHE/"trezor-512.png")
    logo = Image.open(src).convert("RGBA")
    base = gradient_bg()
    x, y, cw, ch = 40, 80, 220, 200
    tile = Image.new("RGBA", sz((cw, ch)), (255,255,255,255))
    mask = Image.new("L", sz((cw, ch)), 0); Draw(mask).rounded_rectangle([0,0,cw-1,ch-1], radius=16, fill=255)
    base.paste(tile.convert("RGB"), sz((x, y)), mask)
    paste_contain(base, logo, (x, y, cw, ch), pad=10)
    d = Draw(base)
    d.text((292, 96), "~27,000", font=font(FONT_B, 64), fill=ORANGE)
    d.text((294, 182), "orders exposed", font=font(FONT_B, 22), fill=WHITE)
    d.text((294, 214), "at shipping partner", font=font(FONT_R, 18), fill=(203,213,225))
    d.text((294, 238), "Skladon (Aug. 9 to Nov. 7)", font=font(FONT_R, 18), fill=(203,213,225))
    label_chip(base, "Trezor · shipping data breach")
    return base, {"kind":"composite","sources":[
        {"file":"trezor.io android-chrome-512x512.png","license":"Logo","url":"https://trezor.io/","credit":"Trezor (logo, identification only)"},
        {"file":"Trezor blog, Nov. 16, 2026","license":"Figure cited","url":"https://trezor.io/blog/news/data-breach-at-trezor-shipping-partner-skladon","credit":"Trezor"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}


def thumb_coinbase_borrow_ny():
    """Coinbase icon (Wikimedia Commons) and Morpho logo (as listed on CoinGecko), identification only."""
    cb = fetch("https://upload.wikimedia.org/wikipedia/commons/5/5c/Coinbase_Icon.png", CACHE/"coinbase-icon.png")
    mo = fetch("https://coin-images.coingecko.com/coins/images/29837/large/Morpho-token-icon.png", CACHE/"morpho-logo.png")
    base = gradient_bg()
    for (x, y, w, h, col, im, pad) in [(40, 70, 130, 130, (255,255,255,255), Image.open(cb).convert("RGBA"), 14), (190, 70, 130, 130, (255,255,255,255), Image.open(mo).convert("RGBA"), 18)]:
        tile = Image.new("RGBA", sz((w, h)), col)
        mask = Image.new("L", sz((w, h)), 0); Draw(mask).rounded_rectangle([0,0,w-1,h-1], radius=16, fill=255)
        base.paste(tile.convert("RGB"), sz((x, y)), mask)
        paste_contain(base, im, (x, y, w, h), pad=pad)
    d = Draw(base)
    d.text((44, 222), "Borrow USDC against BTC, ETH, SOL", font=font(FONT_R, 18), fill=(203,213,225))
    d.text((44, 250), "New York added Nov. 16", font=font(FONT_B, 20), fill=WHITE)
    d.text((372, 82), "50", font=font(FONT_B, 96), fill=ORANGE)
    d.text((376, 196), "of 50 U.S. states", font=font(FONT_B, 22), fill=WHITE)
    label_chip(base, "Coinbase Borrow · Morpho on Base")
    return base, {"kind":"composite","sources":[
        {"file":"Coinbase_Icon.png","license":"Logo","url":"https://commons.wikimedia.org/wiki/File:Coinbase_Icon.png","credit":"Coinbase"},
        {"file":"Morpho-token-icon.png","license":"Logo","url":"https://www.coingecko.com/en/coins/morpho","credit":"Morpho (logo, identification only)"},
        {"file":"The Block / Coinbase, Nov. 16-17, 2026","license":"Fact cited","url":"https://www.theblock.co/news/business/2026-11-17-coinbase-borrow-new-york-morpho-442842","credit":"The Block"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}



def thumb_cftc_backpack():
    """CFTC seal (public domain, Wikimedia Commons) and Backpack logo mark (official favicon, identification only)."""
    cftc = fetch("https://upload.wikimedia.org/wikipedia/commons/3/3e/Commodity_Futures_Trading_Commission_seal.svg", CACHE/"cftc-seal.svg")
    bp = fetch("https://backpack.exchange/favicon/favicon-bb988748.svg", CACHE/"backpack-favicon.svg")
    base = gradient_bg()
    paste_contain(base, Image.open(cftc).convert("RGBA"), (34, 62, 210, 210), pad=6)
    x, y, cw, ch = 262, 92, 150, 150
    tile = Image.new("RGBA", sz((cw, ch)), (255,255,255,255))
    mask = Image.new("L", sz((cw, ch)), 0); Draw(mask).rounded_rectangle([0,0,cw-1,ch-1], radius=16, fill=255)
    base.paste(tile.convert("RGB"), sz((x, y)), mask)
    paste_contain(base, Image.open(bp).convert("RGBA"), (x, y, cw, ch), pad=18)
    d = Draw(base)
    d.text((440, 104), "DCM", font=font(FONT_B, 40), fill=ORANGE)
    d.text((440, 156), "+ DCO", font=font(FONT_B, 40), fill=ORANGE)
    d.text((440, 214), "Nov. 13-16", font=font(FONT_R, 18), fill=(203,213,225))
    d.text((44, 300), "Exchange + clearinghouse approvals for blockchain-based derivatives", font=font(FONT_R, 16), fill=(203,213,225))
    label_chip(base, "CFTC · Backpack · tZERO")
    return base, {"kind":"composite","sources":[
        {"file":"Commodity_Futures_Trading_Commission_seal.svg","license":"Public domain (U.S. government)","url":"https://commons.wikimedia.org/wiki/File:Commodity_Futures_Trading_Commission_seal.svg","credit":"CFTC"},
        {"file":"backpack.exchange favicon.svg","license":"Logo","url":"https://backpack.exchange/","credit":"Backpack (logo, identification only)"},
        {"file":"CFTC statement and orders, Nov. 13-16, 2026","license":"Fact cited","url":"https://www.cftc.gov/PressRoom/SpeechesTestimony/seligstatement111626","credit":"CFTC"},
    ],"note":"Editorial composite for identification; no endorsement by the CFTC implied; trademarks belong to their owners."}


def thumb_banks_btc_etf_13f():
    """Goldman Sachs and Wells Fargo logos (Wikimedia Commons, public domain) with 13F figures (Sept. 30, 2026)."""
    gs = fetch("https://upload.wikimedia.org/wikipedia/commons/6/61/Goldman_Sachs.svg", CACHE/"goldman-sachs.svg")
    wf = fetch("https://upload.wikimedia.org/wikipedia/commons/b/b3/Wells_Fargo_Bank.svg", CACHE/"wells-fargo.svg")
    base = gradient_bg()
    d = Draw(base)
    for (x, im, big, sub) in [(40, gs, "$1.28B", "bitcoin ETFs (Goldman)"), (340, wf, "$2.35B", "IBIT (Wells Fargo)")]:
        cw, ch = 130, 130
        tile = Image.new("RGBA", sz((cw, ch)), (255,255,255,255))
        mask = Image.new("L", sz((cw, ch)), 0); Draw(mask).rounded_rectangle([0,0,cw-1,ch-1], radius=16, fill=255)
        base.paste(tile.convert("RGB"), sz((x, 70)), mask)
        paste_contain(base, Image.open(im).convert("RGBA"), (x, 70, cw, ch), pad=14)
        d = Draw(base)
        d.text((x, 216), big, font=font(FONT_B, 46), fill=ORANGE)
        d.text((x + 2, 272), sub, font=font(FONT_R, 18), fill=(203,213,225))
    d.text((44, 316), "13F filings, holdings as of Sept. 30, 2026", font=font(FONT_R, 15), fill=(148,163,184))
    label_chip(base, "Wall Street banks · bitcoin ETF 13Fs")
    return base, {"kind":"composite","sources":[
        {"file":"Goldman_Sachs.svg","license":"Public domain (logo)","url":"https://commons.wikimedia.org/wiki/File:Goldman_Sachs.svg","credit":"Goldman Sachs"},
        {"file":"Wells_Fargo_Bank.svg","license":"Public domain (logo)","url":"https://commons.wikimedia.org/wiki/File:Wells_Fargo_Bank.svg","credit":"Wells Fargo"},
        {"file":"Bitcoin Magazine / CoinDesk, Nov. 17, 2026","license":"Figures cited","url":"https://bitcoinmagazine.com/news/goldman-sachs-bitcoin-etf-holdings","credit":"Bitcoin Magazine, CoinDesk"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}


def thumb_russia_retail_crypto():
    """Flag of Russia (public domain, Wikimedia Commons) with Bitcoin logo (public domain) and the Bank of Russia cap."""
    flag = fetch("https://upload.wikimedia.org/wikipedia/commons/f/f3/Flag_of_Russia.svg", CACHE/"flag-russia.svg")
    btc = fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")
    base = gradient_bg()
    fl = Image.open(flag).convert("RGB").resize(sz((210, 140)))
    base.paste(fl, sz((40, 74)))
    disc = Image.new("RGBA", sz((140, 140)), (0, 0, 0, 0))
    Draw(disc).ellipse([0, 0, 139, 139], fill=(255, 255, 255, 255))
    base.paste(disc.convert("RGB"), sz((210, 150)), disc)
    paste_contain(base, Image.open(btc).convert("RGBA"), (210, 150, 140, 140), pad=16)
    d = Draw(base)
    d.text((384, 84), "\u20bd300K", font=font(FONT_B, 60), fill=ORANGE)
    d.text((386, 160), "per year, per intermediary", font=font(FONT_R, 17), fill=(203,213,225))
    d.text((386, 200), "BTC \u00b7 ETH \u00b7 USDT", font=font(FONT_B, 24), fill=WHITE)
    d.text((386, 236), "from Nov. 17, 2026", font=font(FONT_R, 17), fill=(203,213,225))
    d.text((44, 316), "Ordinary investors must pass a knowledge test first", font=font(FONT_R, 16), fill=(148,163,184))
    label_chip(base, "Bank of Russia \u00b7 retail crypto rules")
    return base, {"kind":"composite","sources":[
        {"file":"Flag_of_Russia.svg","license":"Public domain","url":"https://commons.wikimedia.org/wiki/File:Flag_of_Russia.svg","credit":"Flag of Russia"},
        {"file":"Bitcoin.svg","license":"Public domain","url":"https://commons.wikimedia.org/wiki/File:Bitcoin.svg","credit":"Bitcoin logo"},
        {"file":"Bank of Russia press release, Nov. 6, 2026","license":"Fact cited","url":"https://www.cbr.ru/eng/press/event/?id=32966","credit":"Bank of Russia"},
    ],"note":"Editorial composite; no endorsement implied; trademarks belong to their owners."}


def thumb_mev_acquittal():
    """Ethereum logo (CC BY 3.0, Wikimedia Commons) with case figures from the court opinion as reported by CoinDesk."""
    eth = fetch("https://upload.wikimedia.org/wikipedia/commons/0/05/Ethereum_logo_2014.svg", CACHE/"ethereum-logo-2014.svg")
    base = gradient_bg()
    disc = Image.new("RGBA", sz((200, 200)), (0, 0, 0, 0))
    Draw(disc).ellipse([0, 0, 199, 199], fill=(255, 255, 255, 255))
    base.paste(disc.convert("RGB"), sz((50, 76)), disc)
    paste_contain(base, Image.open(eth).convert("RGBA"), (50, 76, 200, 200), pad=26)
    d = Draw(base)
    d.text((300, 80), "$25M", font=font(FONT_B, 72), fill=ORANGE)
    d.text((304, 170), "from trading bots in 12 seconds", font=font(FONT_R, 18), fill=(203,213,225))
    d.text((304, 212), "Acquitted", font=font(FONT_B, 34), fill=WHITE)
    d.text((304, 258), "Federal judge, Nov. 16, 2026", font=font(FONT_R, 17), fill=(203,213,225))
    d.text((44, 318), "First U.S. criminal case over an MEV exploit", font=font(FONT_R, 16), fill=(148,163,184))
    label_chip(base, "Ethereum \u00b7 MEV court ruling")
    return base, {"kind":"composite","sources":[
        {"file":"Ethereum_logo_2014.svg","license":"CC BY 3.0","url":"https://commons.wikimedia.org/wiki/File:Ethereum_logo_2014.svg","credit":"Ethereum Foundation"},
        {"file":"CoinDesk, Nov. 18, 2026","license":"Figures cited","url":"https://www.coindesk.com/policy/2026/11/18/u-s-judge-says-ethereum-has-no-terms-of-use-clears-mit-brothers-of-usd25-million-fraud","credit":"CoinDesk"},
    ],"note":"Editorial composite; trademarks belong to their owners."}


def thumb_fed_minutes_btc_63k():
    """Federal Reserve seal (public domain) with the fed funds range from the Oct. 27-28, 2026 minutes."""
    fed = fetch("https://upload.wikimedia.org/wikipedia/commons/1/1a/Seal_of_the_United_States_Federal_Reserve_System.svg", CACHE/"fed-seal.svg")
    base = gradient_bg()
    paste_contain(base, Image.open(fed).convert("RGBA"), (36, 70, 200, 200), pad=6)
    d = Draw(base)
    d.text((262, 88), "3.75-4%", font=font(FONT_B, 58), fill=ORANGE)
    d.text((264, 166), "Fed rate range, held Oct. 28", font=font(FONT_B, 19), fill=WHITE)
    d.text((264, 200), "Minutes: almost all officials", font=font(FONT_R, 17), fill=(203,213,225))
    d.text((264, 224), "see more hikes as likely", font=font(FONT_R, 17), fill=(203,213,225))
    label_chip(base, "Federal Reserve · FOMC minutes")
    return base, {"kind":"composite","sources":[
        {"file":"Seal_of_the_United_States_Federal_Reserve_System.svg","license":"Public domain (U.S. government insignia)","url":"https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Federal_Reserve_System.svg","credit":"Federal Reserve"},
        {"file":"FOMC minutes, Oct. 27-28, 2026","license":"Fact cited","url":"https://www.federalreserve.gov/monetarypolicy/fomcminutes20261028.htm","credit":"Federal Reserve"},
    ],"note":"Editorial composite for identification; no endorsement by the Federal Reserve implied."}


def thumb_binance_adgm_order():
    """Binance logo (identification) with the frozen amount from Binance's incident report (via Reuters)."""
    binance = fetch("https://upload.wikimedia.org/wikipedia/commons/e/e8/Binance_Logo.svg", CACHE/"binance-logo.svg")
    base = gradient_bg()
    card_w, card_h = 200, 190
    x, y = 46, 84
    tile = Image.new("RGBA", sz((card_w, card_h)), (26,35,50,235))
    mask = Image.new("L", sz((card_w, card_h)), 0); Draw(mask).rounded_rectangle([0,0,card_w-1,card_h-1], radius=16, fill=255)
    base.paste(tile.convert("RGB"), sz((x, y)), mask)
    paste_contain(base, Image.open(binance).convert("RGBA"), (x, y, card_w, card_h), pad=22)
    d = Draw(base)
    d.text((278, 96), "$2.85B", font=font(FONT_B, 64), fill=ORANGE)
    d.text((280, 186), "frozen or intercepted", font=font(FONT_B, 21), fill=WHITE)
    d.text((280, 220), "Abu Dhabi court order", font=font(FONT_R, 18), fill=(203,213,225))
    d.text((280, 244), "to help recover it", font=font(FONT_R, 18), fill=(203,213,225))
    label_chip(base, "Binance · hack recovery")
    return base, {"kind":"composite","sources":[
        {"file":"Binance_Logo.svg","license":"Logo","url":"https://commons.wikimedia.org/wiki/File:Binance_Logo.svg","credit":"Binance"},
        {"file":"Reuters, Nov. 18, 2026","license":"Figure cited","url":"https://www.investing.com/news/economy-news/binance-says-it-has-court-order-to-get-back-crypto-frozen-after-63-billion-heist-5036806","credit":"Reuters / Binance"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}


def thumb_ledger_berlin_dubai():
    """Ledger mark (official favicon from ledger.com, identification only) with the locations from Ledger's Nov. 18 update."""
    src = fetch("https://ledger-wp-website-s3-prd.ledger.com/uploads/2021/11/Ledger_favicon.png", CACHE/"ledger-favicon.png")
    logo = Image.open(src).convert("RGBA")
    base = gradient_bg()
    x, y, cw, ch = 40, 84, 200, 190
    tile = Image.new("RGBA", sz((cw, ch)), (255,255,255,255))
    mask = Image.new("L", sz((cw, ch)), 0); Draw(mask).rounded_rectangle([0,0,cw-1,ch-1], radius=16, fill=255)
    base.paste(tile.convert("RGB"), sz((x, y)), mask)
    paste_contain(base, logo, (x, y, cw, ch), pad=34)
    d = Draw(base)
    d.text((272, 92), "Berlin", font=font(FONT_B, 54), fill=ORANGE)
    d.text((272, 156), "+ 2 suspected in Dubai", font=font(FONT_B, 22), fill=WHITE)
    d.text((274, 196), "Tampered wallets built to", font=font(FONT_R, 18), fill=(203,213,225))
    d.text((274, 220), "capture recovery phrases", font=font(FONT_R, 18), fill=(203,213,225))
    label_chip(base, "Ledger · hardware implant probe")
    return base, {"kind":"composite","sources":[
        {"file":"ledger.com Ledger_favicon.png","license":"Logo","url":"https://www.ledger.com/","credit":"Ledger (logo, identification only)"},
        {"file":"Ledger support update, Nov. 18, 2026 (via Decrypt)","license":"Fact cited","url":"https://decrypt.co/383586/ledger-confirms-tampered-bitcoin-wallets-berlin-spreads-beyond-asia","credit":"Ledger / Decrypt"},
    ],"note":"Editorial composite for identification; trademarks belong to their owners."}


def thumb_genius_state_safe_harbor():
    """U.S. Treasury seal (public domain) with the GENIUS Act start date and state issuer threshold."""
    seal = fetch("https://upload.wikimedia.org/wikipedia/commons/c/cb/Seal_of_the_United_States_Department_of_the_Treasury.svg", CACHE/"treasury-seal.svg")
    base = gradient_bg()
    paste_contain(base, Image.open(seal).convert("RGBA"), (36, 70, 200, 200), pad=6)
    d = Draw(base)
    d.text((262, 88), "6 senators", font=font(FONT_B, 54), fill=ORANGE)
    d.text((264, 160), "ask Treasury for a state", font=font(FONT_B, 20), fill=WHITE)
    d.text((264, 188), "stablecoin safe harbor", font=font(FONT_B, 20), fill=WHITE)
    d.text((264, 224), "GENIUS Act starts Jan. 18, 2027", font=font(FONT_R, 17), fill=(203,213,225))
    label_chip(base, "GENIUS Act · stablecoins")
    return base, {"kind":"composite","sources":[
        {"file":"Seal_of_the_United_States_Department_of_the_Treasury.svg","license":"Public domain (U.S. government insignia)","url":"https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Department_of_the_Treasury.svg","credit":"U.S. Department of the Treasury"},
        {"file":"Sen. Lummis press release, Nov. 18, 2026","license":"Fact cited","url":"https://www.lummis.senate.gov/press-releases/lummis-gillibrand-colleagues-urge-treasury-to-give-state-stablecoin-issuers-equal-footing-with-federal-issuers/","credit":"Office of Sen. Cynthia Lummis"},
    ],"note":"Editorial composite for identification; no endorsement by the U.S. Treasury implied."}


def thumb_threat_disruption_center():
    """DHS seal (public domain) with FBI IC3 2025 loss figure."""
    seal = fetch("https://upload.wikimedia.org/wikipedia/commons/8/8a/Seal_of_the_United_States_Department_of_Homeland_Security.svg", CACHE/"dhs-seal.svg")
    base = gradient_bg()
    paste_contain(base, Image.open(seal).convert("RGBA"), (36, 70, 200, 200), pad=6)
    d = Draw(base)
    d.text((262, 88), "$20.9B", font=font(FONT_B, 54), fill=ORANGE)
    d.text((264, 160), "lost to cybercrime in 2025,", font=font(FONT_B, 20), fill=WHITE)
    d.text((264, 188), "FBI's IC3 reports", font=font(FONT_B, 20), fill=WHITE)
    d.text((264, 224), "New center: 30+ agencies, 440+ partners", font=font(FONT_R, 16), fill=(203,213,225))
    label_chip(base, "DHS · DOJ · Threat Disruption Center")
    return base, {"kind":"composite","sources":[
        {"file":"Seal_of_the_United_States_Department_of_Homeland_Security.svg","license":"Public domain (U.S. government insignia)","url":"https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Department_of_Homeland_Security.svg","credit":"U.S. Department of Homeland Security"},
        {"file":"FBI 2025 Internet Crime Report; HSTF press release, Nov. 18, 2026","license":"Facts cited","url":"https://www.hstf.gov/press/threat-disruption-center/","credit":"FBI IC3 / Homeland Security Task Force"},
    ],"note":"Editorial composite for identification; no endorsement by DHS implied."}


def thumb_sky_psm_illicit():
    """Generated flow graphic: USDC -> Sky PSM -> DAI/USDS with the Inca Digital figures (via CoinDesk)."""
    base = gradient_bg()
    d = Draw(base)
    def box(x, y, w, h, title, sub, col):
        d.rounded_rectangle([x, y, x+w, y+h], radius=14, fill=(20, 32, 60), outline=col, width=3)
        tw = d.textlength(title, font=font(FONT_B, 26))
        d.text((x + (w - tw)/2, y + 18), title, font=font(FONT_B, 26), fill=WHITE)
        sw = d.textlength(sub, font=font(FONT_R, 14))
        d.text((x + (w - sw)/2, y + 56), sub, font=font(FONT_R, 14), fill=(203,213,225))
    box(24, 70, 160, 90, "USDC", "freezable", (96,165,250))
    box(234, 70, 160, 90, "Sky PSM", "1:1 swap", ORANGE)
    box(444, 70, 176, 90, "DAI/USDS", "not freezable", (52,211,153))
    for x0 in (188, 398):
        d.line([(x0, 115), (x0+40, 115)], fill=WHITE, width=4)
        d.polygon([(x0+40, 107), (x0+40, 123), (x0+46, 115)], fill=WHITE)
    d.text((30, 196), "$518M", font=font(FONT_B, 54), fill=ORANGE)
    d.text((250, 204), "flagged, $101.9M tied", font=font(FONT_B, 19), fill=WHITE)
    d.text((250, 232), "to North Korea (Inca Digital)", font=font(FONT_B, 19), fill=WHITE)
    d.text((32, 276), "Reserve at risk of a freeze: about $2.7B in USDC", font=font(FONT_R, 17), fill=(203,213,225))
    label_chip(base, "Sky · stablecoin swap module")
    return base, {"kind":"generated","sources":[
        {"file":"Inca Digital report via CoinDesk, Nov. 19, 2026","license":"Facts cited","url":"https://www.coindesk.com/business/2026/11/19/north-korean-hackers-used-sky-s-stablecoin-system-putting-billions-at-freeze-risk","credit":"Inca Digital / CoinDesk"},
    ],"note":"PlainBTC-generated diagram; no logos or photos used."}



def thumb_btc_below_62k_july():
    """Paper-style chart: Kraken XBTUSD daily closes Jun 15 - Nov 19, 2026 and the Nov 19 intraday low ($61,353.20)."""
    url = "https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1440"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60, context=CTX) as r:
        rows = next(v for k, v in json.load(r)["result"].items() if k != "last")
    start = datetime(2026, 6, 15, tzinfo=timezone.utc); end = datetime(2026, 11, 20, tzinfo=timezone.utc)
    pts = [(datetime.fromtimestamp(r[0], tz=timezone.utc), float(r[4]), float(r[3])) for r in rows]
    pts = [p for p in pts if start <= p[0] < end]
    xs, closes = [p[0] for p in pts], [p[1] for p in pts]
    low_x, low_v = pts[-1][0], pts[-1][2]          # Nov 19 (UTC) daily low
    paper, ink = "#f6f1e7", "#1c1917"
    fig = plt.figure(figsize=(6.4, 3.6), dpi=100 * S); fig.patch.set_facecolor(paper)
    ax = fig.add_axes([0.06, 0.12, 0.90, 0.52]); ax.set_facecolor(paper)
    for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#a8a29e")
    ax.tick_params(colors="#57534e", labelsize=7, length=0)
    ax.grid(True, axis="y", color="#d6d3d1", linewidth=0.6)
    ax.plot(xs, closes, color="#f7931a", linewidth=2.2)
    ax.fill_between(xs, closes, min(closes + [low_v]) * 0.96, color="#f7931a", alpha=0.10)
    ax.axhline(low_v, color="#b91c1c", linestyle=(0, (4, 3)), linewidth=1.0)
    ax.scatter([low_x], [low_v], s=38, color="#b91c1c", zorder=5, edgecolors="white", linewidths=1.2)
    ax.set_ylim(min(closes + [low_v]) * 0.96, max(closes) * 1.03)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"${v/1000:.0f}k"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    fig.text(0.06, 0.86, "$61,353", color="#b91c1c", fontsize=30, fontweight="bold", va="center")
    fig.text(0.42, 0.89, "Bitcoin low on Kraken, Nov. 19", color=ink, fontsize=11, fontweight="bold", va="center")
    fig.text(0.42, 0.81, "lowest price since July 6, 2026", color="#57534e", fontsize=10, va="center")
    fig.text(0.06, 0.70, "Daily close since mid-June", color="#78716c", fontsize=7.5, va="center")
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100 * S, facecolor=paper); plt.close(fig); buf.seek(0)
    im = Image.open(buf).convert("RGB")
    return im, {"kind":"chart","sources":[
        {"file":"Kraken OHLC XBTUSD interval=1440","license":"Kraken public API","url":"https://docs.kraken.com/api/docs/rest-api/get-ohlc-data","credit":"Daily BTC/USD closes Jun 15 - Nov 19, 2026 and the Nov 19 low, from Kraken"}
    ]}


def thumb_coinbase_options_intl():
    """Coinbase icon (Wikimedia Commons, identification) on Coinbase blue, an illustrative option payoff line, and the six launch assets."""
    cb = fetch("https://upload.wikimedia.org/wikipedia/commons/5/5c/Coinbase_Icon.png", CACHE/"coinbase-icon.png")
    base = Image.new("RGB", sz((W, H)), (0, 82, 255))
    d = Draw(base)
    # tile with the Coinbase icon
    w = h = 116; x, y = 40, 46
    tile = Image.new("RGBA", sz((w, h)), (255, 255, 255, 255))
    mask = Image.new("L", sz((w, h)), 0); Draw(mask).rounded_rectangle([0, 0, w-1, h-1], radius=22, fill=255)
    base.paste(tile.convert("RGB"), sz((x, y)), mask)
    paste_contain(base, Image.open(cb).convert("RGBA"), (x, y, w, h), pad=14)
    d.text((176, 58), "Crypto options", font=font(FONT_B, 34), fill=WHITE)
    d.text((178, 104), "live outside the U.S. · settled in USDC", font=font(FONT_R, 17), fill=(219, 234, 254))
    d.text((178, 130), "powered by Deribit", font=font(FONT_R, 17), fill=(219, 234, 254))
    # illustrative long-call payoff ("hockey stick"), no numbers
    ox, oy = 420, 300
    d.line([(ox - 10, oy), (ox + 190, oy)], fill=(147, 197, 253), width=1)
    d.line([(ox, oy - 14), (ox + 90, oy - 14), (ox + 180, oy - 104)], fill=WHITE, width=4, joint="curve")
    d.text((ox, oy + 8), "call option payoff (illustration)", font=font(FONT_R, 11), fill=(191, 219, 254))
    # six asset pills
    px, py = 40, 200
    for i, sym in enumerate(["BTC", "ETH", "SOL", "AVAX", "HYPE", "XRP"]):
        f = font(FONT_B, 17); tw = d.textlength(sym, font=f)
        cx = px + (i % 3) * 112; cy = py + (i // 3) * 50
        d.rounded_rectangle([cx, cy, cx + 100, cy + 38], radius=19, fill=(255, 255, 255))
        d.text((cx + (100 - tw) / 2, cy + 9), sym, font=f, fill=(0, 52, 170))
    label_chip(base, "Coinbase · options via Deribit", xy=(16, 18))
    return base, {"kind":"composite","sources":[
        {"file":"Coinbase_Icon.png","license":"Logo","url":"https://commons.wikimedia.org/wiki/File:Coinbase_Icon.png","credit":"Coinbase"},
        {"file":"Coinbase on X, Nov. 19, 2026","license":"Fact cited","url":"https://x.com/coinbase/status/2123416234373067020","credit":"Coinbase"},
        {"file":"crypto.news, Nov. 19, 2026","license":"Fact cited","url":"https://crypto.news/coinbase-crypto-options-non-us-traders/","credit":"crypto.news (six assets, USDC settlement)"},
    ],"note":"Editorial composite for identification; payoff line is a generic illustration; trademarks belong to their owners."}



def thumb_ibit_record_outflow():
    """Black horizontal-bar ranking of IBIT's five largest daily net outflows (Farside Investors, read Nov 20, 2026)."""
    rows = [("Nov 14, 2025", 463.1), ("Nov 18, 2025", 523.2), ("May 27, 2026", 527.8), ("Jan 30, 2026", 528.3), ("Nov 19, 2026", 541.1)]
    bg, ink = "#070707", "#f5f5f4"
    fig = plt.figure(figsize=(6.4, 3.6), dpi=100 * S); fig.patch.set_facecolor(bg)
    ax = fig.add_axes([0.25, 0.08, 0.62, 0.50]); ax.set_facecolor(bg)
    labels = [r[0] for r in rows]; vals = [r[1] for r in rows]
    cols = ["#57534e"] * 4 + ["#ef4444"]
    ax.barh(labels, vals, color=cols, height=0.62)
    for i, v in enumerate(vals):
        ax.text(v + 6, i, f"-${v:,.1f}M", va="center", color=ink if i == 4 else "#a8a29e",
                fontsize=9 if i == 4 else 8, fontweight="bold" if i == 4 else "normal")
    ax.set_xlim(0, 640)
    for s in ("top", "right", "bottom"): ax.spines[s].set_visible(False)
    ax.spines["left"].set_color("#44403c")
    ax.tick_params(axis="y", colors="#d6d3d1", labelsize=8, length=0)
    ax.tick_params(axis="x", bottom=False, labelbottom=False)
    ax.get_yticklabels()[-1].set_color("#fca5a5"); ax.get_yticklabels()[-1].set_fontweight("bold")
    fig.text(0.05, 0.84, "-$541.1M", color="#ef4444", fontsize=34, fontweight="bold", va="center")
    fig.text(0.53, 0.88, "BlackRock IBIT, Nov. 19, 2026", color=ink, fontsize=11, fontweight="bold", va="center")
    fig.text(0.53, 0.80, "biggest one-day outflow since launch", color="#a8a29e", fontsize=9.5, va="center")
    fig.text(0.05, 0.66, "IBIT's five largest daily net outflows", color="#78716c", fontsize=8, va="center")
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100 * S, facecolor=bg); plt.close(fig); buf.seek(0)
    im = Image.open(buf).convert("RGB")
    return im, {"kind":"chart","sources":[
        {"file":"Farside Investors Bitcoin ETF Flow - All Data","license":"Public data, cited","url":"https://farside.co.uk/bitcoin-etf-flow-all-data/","credit":"IBIT daily net flows since Jan 2024, from Farside Investors (read Nov 20, 2026)"}
    ]}


def thumb_sec_fake_platforms():
    """Generated scam-chain graphic with the SEC seal (public domain) and the complaint's totals."""
    sec = fetch("https://upload.wikimedia.org/wikipedia/commons/1/1c/Seal_of_the_United_States_Securities_and_Exchange_Commission.svg", CACHE/"sec-seal.svg")
    base = gradient_bg(top=(69, 10, 10), bottom=(24, 8, 12))
    d = Draw(base)
    paste_contain(base, Image.open(sec).convert("RGBA"), (536, 18, 88, 88), pad=2)
    d.text((28, 70), "$37.4M", font=font(FONT_B, 58), fill=(254, 202, 202))
    d.text((32, 140), "taken from 1,500+ U.S. investors, the SEC says", font=font(FONT_B, 17), fill=WHITE)
    steps = [("Social ad", (96,165,250)), ("WhatsApp chat", (52,211,153)), ("Fake adviser", ORANGE), ("Fake crypto app", (248,113,113))]
    x, y, bw, bh, gap = 24, 214, 128, 64, 22
    for i, (t, col) in enumerate(steps):
        x0 = x + i * (bw + gap)
        d.rounded_rectangle([x0, y, x0 + bw, y + bh], radius=12, fill=(30, 12, 18), outline=col, width=3)
        f = font(FONT_B, 15)
        words = t.split(" ")
        lines = [t] if d.textlength(t, font=f) < bw - 14 else [words[0], " ".join(words[1:])]
        for j, ln in enumerate(lines):
            tw = d.textlength(ln, font=f)
            d.text((x0 + (bw - tw) / 2, y + bh / 2 - 9 * len(lines) + j * 19), ln, font=f, fill=WHITE)
        if i < 3:
            ax0 = x0 + bw + 3
            d.line([(ax0, y + bh / 2), (ax0 + gap - 9, y + bh / 2)], fill=(254, 202, 202), width=3)
            d.polygon([(ax0 + gap - 9, y + bh / 2 - 6), (ax0 + gap - 9, y + bh / 2 + 6), (ax0 + gap - 3, y + bh / 2)], fill=(254, 202, 202))
    d.text((26, 300), "A fee was demanded to withdraw, then the sites and chats went dark", font=font(FONT_R, 14), fill=(252, 165, 165))
    label_chip(base, "SEC complaint · Aug. 2024 - May 2026")
    return base, {"kind":"composite","sources":[
        {"file":"Seal_of_the_United_States_Securities_and_Exchange_Commission.svg","license":"Public domain (U.S. government)","url":"https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Securities_and_Exchange_Commission.svg","credit":"SEC"},
        {"file":"SEC press release 2026-115 and complaint, Nov. 19, 2026","license":"Facts cited","url":"https://www.sec.gov/newsroom/press-releases/2026-115-sec-eight-entities-used-fake-crypto-asset-trading-platforms-steal-more-37-million-us-investors","credit":"U.S. Securities and Exchange Commission"},
    ],"note":"Editorial graphic; no endorsement by the SEC implied."}



def thumb_btc_below_59k_2026_low():
    """Crimson full-year chart: Kraken XBTUSD daily closes Jan 1 - Nov 19, 2026, the 2026 low line ($57,740, Jul 1) and the Nov 20 intraday low ($58,005.00)."""
    url = "https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1440"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60, context=CTX) as r:
        rows = next(v for k, v in json.load(r)["result"].items() if k != "last")
    start = datetime(2026, 1, 1, tzinfo=timezone.utc); end = datetime(2026, 11, 20, tzinfo=timezone.utc)
    pts = [(datetime.fromtimestamp(r[0], tz=timezone.utc), float(r[4])) for r in rows]
    pts = [p for p in pts if start <= p[0] < end]
    xs, closes = [p[0] for p in pts], [p[1] for p in pts]
    year_low, low_now, x_now = 57740.0, 58005.0, datetime(2026, 11, 20, 18, tzinfo=timezone.utc)
    bg, ink = "#3b0a12", "#fff7ed"
    fig = plt.figure(figsize=(6.4, 3.6), dpi=100 * S); fig.patch.set_facecolor(bg)
    ax = fig.add_axes([0.07, 0.12, 0.89, 0.50]); ax.set_facecolor(bg)
    for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#9f5f68")
    ax.tick_params(colors="#fecdd3", labelsize=7, length=0)
    ax.grid(True, axis="y", color="#5b1a24", linewidth=0.6)
    ax.plot(xs + [x_now], closes + [low_now], color=ink, linewidth=1.8)
    ax.axhline(year_low, color="#fb923c", linestyle=(0, (4, 3)), linewidth=1.1)
    ax.text(datetime(2026, 1, 8, tzinfo=timezone.utc), year_low * 1.025, "2026 low $57,740 (Jul 1)", color="#fb923c", fontsize=7.5, fontweight="bold")
    ax.scatter([x_now], [low_now], s=40, color="#f87171", zorder=5, edgecolors="white", linewidths=1.2)
    ax.set_ylim(year_low * 0.95, max(closes) * 1.04)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"${v/1000:.0f}k"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    fig.text(0.07, 0.86, "$58,005", color="#fca5a5", fontsize=30, fontweight="bold", va="center")
    fig.text(0.46, 0.89, "Bitcoin low on Kraken, Nov. 20", color=ink, fontsize=11, fontweight="bold", va="center")
    fig.text(0.46, 0.81, "less than 0.5% above the 2026 low", color="#fecdd3", fontsize=10, va="center")
    fig.text(0.07, 0.70, "Daily close, 2026", color="#fda4af", fontsize=7.5, va="center")
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100 * S, facecolor=bg); plt.close(fig); buf.seek(0)
    im = Image.open(buf).convert("RGB")
    return im, {"kind":"chart","sources":[
        {"file":"Kraken OHLC XBTUSD interval=1440 and interval=60","license":"Kraken public API","url":"https://docs.kraken.com/api/docs/rest-api/get-ohlc-data","credit":"Daily BTC/USD closes Jan 1 - Nov 19, 2026, the Jul 1 low and the Nov 20 low, from Kraken"}
    ]}


def thumb_btc_new_2026_low():
    """Violet 'price ladder': the previous 2026 low ($57,740 on Kraken, Jul 1) vs the new Nov 20 low ($57,661.10, 1:26 p.m. CST), plus MSTR and Nasdaq daily moves (Yahoo Finance closes)."""
    base = gradient_bg(top=(46, 16, 101), bottom=(15, 10, 30))
    d = Draw(base)
    d.text((30, 50), "$57,661", font=font(FONT_B, 66), fill=(251, 191, 36))
    d.text((34, 136), "Bitcoin's new 2026 low on Kraken", font=font(FONT_B, 18), fill=WHITE)
    d.text((34, 162), "Nov. 20, 2026 · 1:26 p.m. Central time", font=font(FONT_R, 14), fill=(221, 214, 254))
    # previous low: dashed line
    y1, y2 = 214, 268
    x = 30
    while x < 600:
        d.line([(x, y1), (min(x + 14, 600), y1)], fill=(167, 139, 250), width=3); x += 22
    d.text((30, y1 - 24), "Previous low · July 1 · $57,740", font=font(FONT_R, 14), fill=(196, 181, 253))
    d.line([(30, y2), (600, y2)], fill=(251, 191, 36), width=5)
    d.text((30, y2 + 8), "New low · Nov. 20 · $57,661", font=font(FONT_B, 15), fill=(253, 230, 138))
    # down arrow between the two levels
    ax = 560
    d.line([(ax, y1 + 6), (ax, y2 - 12)], fill=(248, 113, 113), width=4)
    d.polygon([(ax - 9, y2 - 16), (ax + 9, y2 - 16), (ax, y2 - 4)], fill=(248, 113, 113))
    d.text((ax - 118, (y1 + y2) // 2 - 9), "−$78.90", font=font(FONT_B, 15), fill=(254, 202, 202))
    f = font(FONT_B, 14); px = 30
    for t in ("Strategy (MSTR) −9.7%", "Nasdaq −5.3%"):
        w = d.textlength(t, font=f) + 26
        d.rounded_rectangle([px, 306, px + w, 336], radius=15, fill=(40, 12, 24), outline=(248, 113, 113), width=2)
        d.text((px + 13, 313), t, font=f, fill=(254, 226, 226)); px += w + 12
    label_chip(base, "Bitcoin · new 2026 low")
    return base, {"kind":"diagram","sources":[
        {"file":"Kraken OHLC XBTUSD interval=1440 and interval=1","license":"Kraken public API","url":"https://docs.kraken.com/api/docs/rest-api/get-ohlc-data","credit":"Jul 1 and Nov 20, 2026 daily lows and the 1:26 p.m. CST minute low, from Kraken"},
        {"file":"MSTR and ^IXIC daily closes Nov 19-20, 2026","license":"Public market data, cited","url":"https://finance.yahoo.com/quote/MSTR/","credit":"Yahoo Finance"}
    ]}


def thumb_abraxas_withdrawals():
    """Emerald 'flow' diagram: 17,597 BTC (about $1.04B, average $59,206) withdrawn from Binance and Kraken
    to wallets Arkham labels Abraxas Capital / Heka Funds (Lookonchain, Nov. 22, 2026), plus Kraken's Sunday high."""
    base = gradient_bg(top=(6, 78, 59), bottom=(4, 20, 18))
    d = Draw(base)
    d.text((30, 52), "17,597 BTC", font=font(FONT_B, 58), fill=(110, 231, 183))
    d.text((34, 128), "moved off two exchanges in about a day", font=font(FONT_B, 17), fill=WHITE)
    d.text((34, 153), "≈ $1.04 billion · average price $59,206 · Lookonchain", font=font(FONT_R, 13), fill=(167, 243, 208))
    # exchanges -> wallet flow
    fb = font(FONT_B, 17)
    for i, name in enumerate(("Binance", "Kraken")):
        y = 200 + i * 62
        d.rounded_rectangle([30, y, 190, y + 44], radius=12, fill=(6, 40, 34), outline=(52, 211, 153), width=2)
        tw = d.textlength(name, font=fb); d.text((110 - tw / 2, y + 12), name, font=fb, fill=WHITE)
        # arrow
        ay = y + 22; ty = 253
        d.line([(196, ay), (380, ty)], fill=(247, 147, 26), width=4)
    d.polygon([(372, 241), (396, 253), (372, 265)], fill=(247, 147, 26))
    d.rounded_rectangle([400, 214, 610, 292], radius=14, fill=(15, 23, 42), outline=(247, 147, 26), width=3)
    d.text((416, 226), "Wallets Arkham labels", font=font(FONT_R, 13), fill=(203, 213, 225))
    d.text((416, 246), "Abraxas Capital", font=font(FONT_B, 18), fill=WHITE)
    d.text((416, 270), "(Heka Funds)", font=font(FONT_R, 12), fill=(203, 213, 225))
    d.text((30, 322), "Bitcoin on Kraken: Sunday high $61,590 (6:15 a.m. CT)", font=font(FONT_B, 13), fill=(253, 230, 138))
    label_chip(base, "On-chain · whale withdrawals")
    return base, {"kind":"diagram","sources":[
        {"file":"Lookonchain feed 83499 / Arkham entity abraxas-capital-heka-funds","license":"Figures cited","url":"https://www.lookonchain.com/feeds/83499","credit":"17,597 BTC, $1.04B, average $59,206, Binance and Kraken: Lookonchain (Arkham Intelligence labels)"},
        {"file":"Kraken OHLC XBTUSD interval=15","license":"Kraken public API","url":"https://docs.kraken.com/api/docs/rest-api/get-ohlc-data","credit":"Nov. 22, 2026 high $61,590 at 6:15 a.m. CST, from Kraken"}
    ]}


def thumb_btc_55100_rebound():
    """Graphite 'V' chart: Kraken XBTUSD 15-minute closes Nov 20 6 p.m. - Nov 21 8 a.m. CST (frozen in chart-data.json),
    the overnight low ($55,100 at 12:17 a.m. CST) and the morning high ($60,883.40 at 8:03 a.m. CST)."""
    rows = json.loads((I18N / "bitcoin-crashes-to-55100-rebounds-above-60000-nov-2026" / "chart-data.json").read_text(encoding="utf-8"))
    t0 = datetime(2026, 11, 21, 0, tzinfo=timezone.utc).timestamp()          # Nov 20 6 p.m. CST
    pts = [(datetime.fromtimestamp(r[0] - 6 * 3600, tz=timezone.utc), r[1]) for r in rows if r[0] >= t0]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    low_x, low_v = datetime(2026, 11, 21, 0, 17, tzinfo=timezone.utc), 55100.0     # CST wall-clock on a UTC axis
    hi_x, hi_v = datetime(2026, 11, 21, 8, 3, tzinfo=timezone.utc), 60883.4
    xs2, ys2 = xs[:], ys[:]
    for x, v in ((low_x, low_v), (hi_x, hi_v)):
        i = next((k for k, xx in enumerate(xs2) if xx > x), len(xs2)); xs2.insert(i, x); ys2.insert(i, v)
    bg, ink, teal = "#141414", "#fafafa", "#2dd4bf"
    fig = plt.figure(figsize=(6.4, 3.6), dpi=100 * S); fig.patch.set_facecolor(bg)
    ax = fig.add_axes([0.07, 0.12, 0.89, 0.50]); ax.set_facecolor(bg)
    for sp in ("top", "right", "left"): ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color("#525252")
    ax.tick_params(colors="#a3a3a3", labelsize=7, length=0)
    ax.grid(True, axis="y", color="#2a2a2a", linewidth=0.6)
    ax.plot(xs2, ys2, color=teal, linewidth=2.2)
    ax.fill_between(xs2, ys2, 54000, color=teal, alpha=0.10)
    ax.scatter([low_x], [low_v], s=40, color="#f87171", zorder=5, edgecolors="white", linewidths=1.2)
    ax.scatter([hi_x], [hi_v], s=40, color="#a3e635", zorder=5, edgecolors="white", linewidths=1.2)
    ax.annotate("$55,100 · 12:17 a.m.", (low_x, low_v), xytext=(10, -2), textcoords="offset points", color="#fca5a5", fontsize=8, fontweight="bold", va="center")
    ax.annotate("$60,883 · 8:03 a.m.", (hi_x, hi_v), xytext=(-8, 8), textcoords="offset points", color="#d9f99d", fontsize=8, fontweight="bold", ha="right")
    ax.set_ylim(54000, 62200)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"${v/1000:.0f}k"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%-I %p"))
    fig.text(0.07, 0.86, "+10.5%", color="#a3e635", fontsize=30, fontweight="bold", va="center")
    fig.text(0.40, 0.89, "Bitcoin's overnight bounce on Kraken", color=ink, fontsize=11, fontweight="bold", va="center")
    fig.text(0.40, 0.81, "from a low not seen since September 2024", color="#d4d4d4", fontsize=10, va="center")
    fig.text(0.07, 0.70, "15-minute closes, Nov. 20-21, 2026 (Central time)", color="#a3a3a3", fontsize=7.5, va="center")
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100 * S, facecolor=bg); plt.close(fig); buf.seek(0)
    im = Image.open(buf).convert("RGB")
    return im, {"kind":"chart","sources":[
        {"file":"Kraken OHLC XBTUSD interval=15 and interval=1","license":"Kraken public API","url":"https://docs.kraken.com/api/docs/rest-api/get-ohlc-data","credit":"BTC/USD 15-minute closes Nov 20-21, 2026, the 12:17 a.m. CST low and 8:03 a.m. CST high, from Kraken"}
    ]}


def thumb_kraken_cad_crash():
    """Paper-white 'gap' chart: Kraken XBTCAD 15-minute lows vs XBTUSD closes x 1.4325 (Bank of Canada USD/CAD, Nov 20, 2026),
    Nov 20 noon - Nov 21 7:45 a.m. CST (frozen in chart-data.json). Low C$24,250 at 2:00 a.m. CST (08:00 UTC candle)."""
    rows = json.loads((I18N / "kraken-bitcoin-cad-flash-crash-24250-trades-stand-nov-2026" / "chart-data.json").read_text(encoding="utf-8"))
    xs = [datetime.fromtimestamp(r[0] - 6 * 3600, tz=timezone.utc) for r in rows]
    cad = [r[1] for r in rows]; ref = [r[2] * 1.4325 for r in rows]
    bg, ink, red = "#f6efe3", "#1f2937", "#c8102e"
    fig = plt.figure(figsize=(6.4, 3.6), dpi=100 * S); fig.patch.set_facecolor(bg)
    ax = fig.add_axes([0.08, 0.12, 0.88, 0.50]); ax.set_facecolor(bg)
    for sp in ("top", "right", "left"): ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color("#a8a29e")
    ax.tick_params(colors="#57534e", labelsize=7, length=0)
    ax.grid(True, axis="y", color="#e7dccb", linewidth=0.6)
    ax.plot(xs, ref, color=ink, linewidth=1.4, linestyle=(0, (4, 2)))
    ax.plot(xs, cad, color=red, linewidth=2.0)
    ax.fill_between(xs, cad, ref, color=red, alpha=0.10)
    i = cad.index(min(cad))
    ax.scatter([xs[i]], [cad[i]], s=36, color=red, zorder=5, edgecolors="white", linewidths=1.2)
    ax.annotate("2 a.m. Central", (xs[i], cad[i]), xytext=(9, 0), textcoords="offset points", color=red, fontsize=7.5, fontweight="bold", va="center")
    ax.text(xs[2], 87500, "dollar price in C$", color=ink, fontsize=7, va="bottom")
    ax.set_ylim(18000, 95000)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"C${v/1000:.0f}k"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%-I %p"))
    fig.text(0.08, 0.86, "C$24,250", color=red, fontsize=30, fontweight="bold", va="center")
    fig.text(0.47, 0.89, "Bitcoin's lowest trade on Kraken's", color=ink, fontsize=10.5, fontweight="bold", va="center")
    fig.text(0.47, 0.81, "Canadian-dollar market, Nov. 21", color=ink, fontsize=10.5, fontweight="bold", va="center")
    fig.text(0.08, 0.70, "about 71% below its dollar price at the time · trades stand", color="#57534e", fontsize=7.5, va="center")
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100 * S, facecolor=bg); plt.close(fig); buf.seek(0)
    im = Image.open(buf).convert("RGB")
    return im, {"kind": "chart", "sources": [
        {"file": "Kraken OHLC XBTCAD and XBTUSD interval=15", "license": "Kraken public API", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "BTC/CAD 15-minute lows and BTC/USD closes Nov 20-21, 2026, from Kraken"},
        {"file": "FXUSDCAD 2026-11-20 = 1.4325", "license": "Public data", "url": "https://www.bankofcanada.ca/valet/observations/FXUSDCAD/json?recent=5", "credit": "Bank of Canada"},
    ]}


def thumb_death_bets_act():
    """U.S. Senate seal (Wikimedia Commons, CC BY-SA 2.5) with the five event-contract categories S. 4035 would ban."""
    seal = fetch("https://upload.wikimedia.org/wikipedia/commons/f/f0/Seal_of_the_United_States_Senate.svg", CACHE/"senate-seal.svg")
    base = gradient_bg(top=(10, 48, 44), bottom=(6, 20, 22))
    paste_contain(base, Image.open(seal).convert("RGBA"), (30, 56, 132, 132), pad=4)
    d = Draw(base)
    d.text((184, 66), "Passed the Senate", font=font(FONT_B, 36), fill=WHITE)
    d.text((186, 116), "S. 4035 · voice vote · Nov. 19, 2026", font=font(FONT_R, 17), fill=(253, 186, 116))
    d.text((186, 144), "next: the House", font=font(FONT_R, 15), fill=(167, 243, 208))
    items = ["Terrorism", "Assassination", "War", "Military ops", "A person's death"]
    f = font(FONT_B, 16)
    x, y = 30, 222
    for t in items:
        tw = d.textlength(t, font=f)
        w = tw + 28
        if x + w > 612: x, y = 30, y + 50
        d.rounded_rectangle([x, y, x + w, y + 38], radius=19, fill=(36, 14, 18), outline=(248, 113, 113), width=2)
        d.text((x + 14, y + 9), t, font=f, fill=(254, 226, 226))
        d.line([(x + 10, y + 19), (x + w - 10, y + 19)], fill=(248, 113, 113), width=3)
        x += w + 12
    d.text((30, 326), "Event contracts the bill would bar on CFTC-registered exchanges", font=font(FONT_R, 13), fill=(203, 213, 225))
    label_chip(base, "DEATH BETS Act · prediction markets")
    return base, {"kind":"composite","sources":[
        {"file":"Seal_of_the_United_States_Senate.svg","license":"CC BY-SA 2.5","url":"https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Senate.svg","credit":"Wikimedia Commons (vectorized U.S. Senate seal)"},
        {"file":"S.4035 as passed by the Senate, Nov. 19, 2026","license":"Facts cited (U.S. government work)","url":"https://www.govinfo.gov/content/pkg/BILLS-119s4035es/html/BILLS-119s4035es.htm","credit":"U.S. Senate / GovInfo"},
    ],"note":"Editorial composite for identification; no endorsement by the U.S. Senate implied."}


def thumb_chainflip_bounty():
    """Two vaults -> about $12M; 10%/90% bounty split. Amounts from Chainflip Labs (chainflip.io/return) and
    Bitcoin tx ac38a5ae... (block 976,865) / Ethereum tx 0xc928950f... (block 26,461,896); USD total at Kraken
    07:00 UTC Nov 21, 2026 prices (BTC 57,965.5, ETH 1,637.68)."""
    btc = fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")
    logo = fetch("https://coin-images.coingecko.com/coins/images/25576/large/kdt_AgmT_400x400.png", CACHE/"chainflip-logo.png")
    base = gradient_bg(top=(44, 24, 8), bottom=(10, 8, 6))
    d = Draw(base)
    RED, BLUE = (248, 113, 113), (129, 140, 248)
    # two vault boxes on the left
    boxes = [(btc, "BITCOIN SIDE", "122.86 BTC", ORANGE, 58), (None, "ETHEREUM VAULT", "520.22 ETH", BLUE, 188)]
    for img, title, amt, col, y in boxes:
        d.rounded_rectangle([28, y, 300, y + 112], radius=14, fill=(24, 20, 18), outline=col, width=2)
        if img is not None:
            paste_contain(base, Image.open(img).convert("RGBA"), (40, y + 26, 60, 60), pad=0)
        else:
            tile = Image.new("RGBA", sz((60, 60)), (0, 0, 0, 255))
            mask = Image.new("L", sz((60, 60)), 0); Draw(mask).rounded_rectangle([0, 0, 59, 59], radius=10, fill=255)
            base.paste(tile.convert("RGB"), sz((40, y + 26)), mask)
            paste_contain(base, Image.open(logo).convert("RGBA"), (40, y + 26, 60, 60), pad=2)
        d = Draw(base)
        d.text((114, y + 22), title, font=font(FONT_B, 13), fill=col)
        d.text((114, y + 46), amt, font=font(FONT_B, 19), fill=WHITE)
        if title.startswith("ETH"):
            d.text((114, y + 74), "+ 3.25M USDC, 758K USDT", font=font(FONT_R, 11), fill=(203, 213, 225))
    # arrows into the total
    for y in (114, 244):
        d.line([(306, y), (346, 179)], fill=RED, width=4)
    d.polygon([(342, 168), (362, 179), (342, 190)], fill=RED)
    d.text((372, 132), "≈ $12M", font=font(FONT_B, 40), fill=WHITE)
    d.text((374, 186), "taken Nov. 21", font=font(FONT_R, 15), fill=(214, 211, 209))
    # bounty split bar
    bx0, bx1, by = 372, 612, 232
    split = bx0 + (bx1 - bx0) * 0.9
    d.rounded_rectangle([bx0, by, bx1, by + 30], radius=8, fill=(34, 197, 94))
    d.rectangle([split, by, bx1, by + 30], fill=ORANGE)
    d.text((bx0 + 10, by + 6), "return 90%", font=font(FONT_B, 14), fill=(5, 46, 22))
    kw = d.textlength("keep 10%", font=font(FONT_B, 12))
    d.text((bx1 - kw, by + 38), "keep 10%", font=font(FONT_B, 12), fill=ORANGE)
    d.text((372, 292), "Offer ends 18:38 UTC, Nov. 23", font=font(FONT_R, 14), fill=(214, 211, 209))
    label_chip(base, "Chainflip · bounty offer")
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "chainflip-logo.png", "license": "Logo", "url": "https://www.coingecko.com/en/coins/chainflip", "credit": "Chainflip (logo via CoinGecko)"},
        {"file": "Message from Chainflip Labs", "license": "Figures cited", "url": "https://chainflip.io/return", "credit": "Chainflip Labs"},
        {"file": "Bitcoin tx ac38a5aea1ed81b84307a3709f502abd4c4d3af5502493f883c6d19624fd2cb4", "license": "Public blockchain data", "url": "https://mempool.space/tx/ac38a5aea1ed81b84307a3709f502abd4c4d3af5502493f883c6d19624fd2cb4", "credit": "mempool.space"},
    ], "note": "Editorial composite for identification; trademarks belong to their owners."}


def thumb_core_node_stall():
    """Bitcoin logo + 'inv x 50,000' stall diagram; versions from the Bitcoin Core advisory CVE-2026-117348 (Nov. 20, 2026)."""
    btc = fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")
    base = gradient_bg(top=(16, 32, 40), bottom=(6, 12, 16))
    d = Draw(base)
    TEAL, RED, GREEN = (94, 234, 212), (248, 113, 113), (52, 211, 153)
    # stacked "inv" messages
    for i in range(6):
        x, y = 30 + i * 7, 64 + i * 9
        d.rounded_rectangle([x, y, x + 196, y + 46], radius=8, fill=(20, 40, 48), outline=TEAL, width=1)
    x, y = 65, 109
    d.text((x + 10, y + 6), "inv: same tx ID", font=font(FONT_B, 14), fill=WHITE)
    d.text((x + 10, y + 26), "× 50,000", font=font(FONT_B, 14), fill=TEAL)
    # arrow to node
    d.line([(272, 132), (316, 132)], fill=RED, width=4)
    d.polygon([(314, 122), (332, 132), (314, 142)], fill=RED)
    # node circle with bitcoin logo
    paste_contain(base, Image.open(btc).convert("RGBA"), (340, 72, 120, 120), pad=0)
    d = Draw(base)
    d.text((474, 92), "node stalls", font=font(FONT_B, 22), fill=WHITE)
    d.text((474, 122), "12+ seconds", font=font(FONT_B, 22), fill=RED)
    d.text((474, 154), "per message", font=font(FONT_R, 14), fill=(203, 213, 225))
    # version chips
    chips = [("30.5", GREEN), ("31.3", GREEN), ("32.1", GREEN), ("29.x: no fix", RED)]
    x = 30
    f = font(FONT_B, 17)
    d.text((30, 222), "Update to a fixed Bitcoin Core version:", font=font(FONT_R, 15), fill=(203, 213, 225))
    for t, col in chips:
        w = d.textlength(t, font=f) + 30
        d.rounded_rectangle([x, 254, x + w, 294], radius=20, fill=(12, 24, 28), outline=col, width=2)
        d.text((x + 15, 264), t, font=f, fill=col)
        x += w + 12
    d.text((30, 314), "CVE-2026-117348 · medium severity · found by an AI scan", font=font(FONT_R, 13), fill=(148, 163, 184))
    label_chip(base, "Bitcoin Core · security fix")
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "CVE-2026-117348 advisory", "license": "Facts cited", "url": "https://bitcoincore.org/en/2026/11/20/disclose-orphan-inv-stall/", "credit": "Bitcoin Core"},
    ], "note": "Editorial diagram; no endorsement by Bitcoin Core implied."}



def thumb_fusionist_ace():
    """Indigo 'supply blow-up' diagram: ACE supply on BNB Chain before (about 53.7M) vs after Sunday's unbacked mints
    (about 10.02 quintillion, read from the BscScan/BNB Chain contract on Nov. 22, 2026) and the bridge reserve (53.7M -> 0.08 ACE, The Block)."""
    base = gradient_bg(top=(49, 18, 92), bottom=(12, 8, 28))
    d = Draw(base)
    d.text((30, 50), "10 quintillion", font=font(FONT_B, 54), fill=(196, 181, 253))
    d.text((34, 118), "fake ACE tokens minted on BNB Chain on Sunday", font=font(FONT_B, 17), fill=WHITE)
    d.text((34, 143), "Fusionist bridge exploit · Nov. 22, 2026", font=font(FONT_R, 13), fill=(221, 214, 254))
    fl, fv = font(FONT_R, 13), font(FONT_B, 14)
    # before: a sliver; after: full width
    d.text((30, 180), "Supply before", font=fl, fill=(221, 214, 254))
    d.rectangle([150, 182, 153, 198], fill=(52, 211, 153))
    d.text((162, 181), "≈ 53.7 million", font=fv, fill=(167, 243, 208))
    d.text((30, 214), "Supply after", font=fl, fill=(221, 214, 254))
    d.rectangle([150, 210, 610, 232], fill=(248, 113, 113))
    d.text((160, 213), "≈ 10,020,000,000,000,000,000", font=fv, fill=WHITE)
    # bridge reserve chip
    d.rounded_rectangle([30, 262, 610, 330], radius=14, fill=(20, 12, 40), outline=(247, 147, 26), width=2)
    d.text((48, 274), "Bridge reserve of real ACE", font=font(FONT_R, 13), fill=(203, 213, 225))
    d.text((48, 296), "53.7 million  →  0.08", font=font(FONT_B, 20), fill=(253, 230, 138))
    d.text((360, 296), "about $3.7M drained", font=font(FONT_B, 15), fill=(254, 202, 202))
    label_chip(base, "Security · bridge exploit")
    return base, {"kind": "diagram", "sources": [
        {"file": "BNB Chain ACE token 0xc27a719105a987b4c34116223cae8bd8f4b5def4 totalSupply()", "license": "Public blockchain data", "url": "https://bscscan.com/token/0xc27a719105a987b4c34116223cae8bd8f4b5def4", "credit": "Total supply about 10.02 quintillion ACE, read Nov. 22, 2026"},
        {"file": "The Block, Nov. 22, 2026", "license": "Figures cited", "url": "https://www.theblock.co/news/defi/2026-11-22-a-2-million-exploit-leads-to-a-3-7-million-free-for-all-as-traders-empty-fusionists-ace-bridge-444838", "credit": "53.7M ACE bridge reserve, 0.08 ACE left, about $3.7M"}
    ]}


def thumb_trump_dinner():
    """Gold-on-stone area chart: Kraken TRUMPUSD daily closes Jan 2025 - Nov 22, 2026 (frozen in chart-data.json), log scale,
    highest close $46.59 (Jan 19, 2025), first-dinner close $14.72 (May 22, 2025), latest about $0.88."""
    rows = json.loads((I18N / "trump-memecoin-second-dinner-token-down-99-percent-nov-2026" / "chart-data.json").read_text(encoding="utf-8"))
    xs = [datetime.fromtimestamp(r[0], tz=timezone.utc) for r in rows]; ys = [r[1] for r in rows]
    bg, ink, gold = "#1c1917", "#fafaf9", "#fbbf24"
    fig = plt.figure(figsize=(6.4, 3.6), dpi=100 * S); fig.patch.set_facecolor(bg)
    ax = fig.add_axes([0.08, 0.12, 0.88, 0.50]); ax.set_facecolor(bg)
    for sp in ("top", "right", "left"): ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color("#57534e")
    ax.tick_params(colors="#d6d3d1", labelsize=7, length=0)
    ax.set_yscale("log")
    ax.grid(True, axis="y", color="#2e2a27", linewidth=0.6)
    ax.plot(xs, ys, color=gold, linewidth=1.8)
    ax.fill_between(xs, ys, 0.6, color=gold, alpha=0.16); ax.set_ylim(0.6, 60)
    d1 = datetime(2025, 5, 22, tzinfo=timezone.utc)
    ax.scatter([d1], [14.717], s=36, color="#fde68a", zorder=5, edgecolors="white", linewidths=1.1)
    ax.annotate("1st dinner · $14.72", (d1, 14.717), xytext=(8, 6), textcoords="offset points", color="#fde68a", fontsize=7.5, fontweight="bold")
    ax.scatter([xs[-1]], [ys[-1]], s=36, color="#f87171", zorder=5, edgecolors="white", linewidths=1.1)
    ax.annotate(f"Nov. 22 · ${ys[-1]:.2f}", (xs[-1], ys[-1]), xytext=(-12, -1), textcoords="offset points", color="#fca5a5", fontsize=7.5, fontweight="bold", ha="right", va="center")
    ax.set_yticks([1, 3, 10, 30]); ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"${v:g}"))
    ax.yaxis.set_minor_formatter(plt.NullFormatter())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %y"))
    fig.text(0.95, 0.85, "−99%", color="#f87171", fontsize=34, fontweight="bold", va="center", ha="right")
    fig.text(0.07, 0.90, "TRUMP memecoin from its peak", color=ink, fontsize=12, fontweight="bold", va="center")
    fig.text(0.07, 0.82, "as top holders gather for a second dinner", color="#fcd34d", fontsize=10, va="center")
    fig.text(0.07, 0.70, "Daily close on Kraken, log scale, Jan. 2025 - Nov. 22, 2026", color="#a8a29e", fontsize=7.5, va="center")
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100 * S, facecolor=bg); plt.close(fig); buf.seek(0)
    im = Image.open(buf).convert("RGB")
    return im, {"kind": "chart", "sources": [
        {"file": "Kraken OHLC TRUMPUSD interval=1440", "license": "Kraken public API", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "TRUMP/USD daily closes Jan 2025 - Nov 22, 2026, from Kraken"},
        {"file": "The Block, Nov. 22, 2026", "license": "Figure cited", "url": "https://www.theblock.co/news/ecosystems/2026-11-22-trump-to-host-second-memecoin-dinner-tonight-with-trump-down-99-from-peak-444828", "credit": "All-time high $73.43; down about 99%"}
    ]}

def thumb_etf_weekly_179():
    """Cream 'newspaper' chart: U.S. spot bitcoin ETF daily net flows for the week of Nov. 16-20, 2026
    (Farside Investors, read Nov. 23, 2026) with the week's total of -$1.79B."""
    days = ["Mon\nNov 16", "Tue\nNov 17", "Wed\nNov 18", "Thu\nNov 19", "Fri\nNov 20"]
    flows = [7.9, -239.9, -306.5, -582.3, -669.2]
    bg, ink, red, green = "#f4efe6", "#1c1917", "#b91c1c", "#15803d"
    fig = plt.figure(figsize=(6.4, 3.6), dpi=100 * S); fig.patch.set_facecolor(bg)
    ax = fig.add_axes([0.47, 0.17, 0.50, 0.70]); ax.set_facecolor(bg)
    cols = [green if v > 0 else red for v in flows]
    ax.bar(range(5), flows, color=cols, width=0.62)
    ax.axhline(0, color=ink, linewidth=0.9)
    for i, v in enumerate(flows):
        ax.text(i, v - 18 if v < 0 else v + 12, (f"+{v:,.1f}" if v > 0 else f"{v:,.0f}"), ha="center",
                va="top" if v < 0 else "bottom", color=ink, fontsize=7.5, fontweight="bold")
    ax.set_ylim(-760, 60)
    ax.set_xticks(range(5)); ax.set_xticklabels(days)
    for sp in ("top", "right", "left", "bottom"): ax.spines[sp].set_visible(False)
    ax.tick_params(axis="x", colors="#44403c", labelsize=7, length=0, pad=4)
    ax.tick_params(axis="y", left=False, labelleft=False)
    ax.xaxis.set_ticks_position("top")
    fig.text(0.05, 0.80, "WEEKLY OUTFLOW", color=red, fontsize=9, fontweight="bold", va="center")
    fig.text(0.05, 0.64, "-$1.79B", color=ink, fontsize=40, fontweight="bold", va="center")
    fig.text(0.05, 0.47, "U.S. spot bitcoin ETFs", color=ink, fontsize=11, fontweight="bold", va="center")
    fig.text(0.05, 0.39, "Nov. 16-20, 2026", color="#57534e", fontsize=10, va="center")
    fig.text(0.05, 0.25, "4th losing week in a row", color=red, fontsize=10, fontweight="bold", va="center")
    fig.text(0.05, 0.10, "Daily net flows, US$ millions (Farside Investors)", color="#78716c", fontsize=6.8, va="center")
    fig.add_artist(plt.Line2D([0.43, 0.43], [0.10, 0.90], color="#d6cfc2", linewidth=1))
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100 * S, facecolor=bg); plt.close(fig); buf.seek(0)
    im = Image.open(buf).convert("RGB")
    return im, {"kind": "chart", "sources": [
        {"file": "Farside Investors Bitcoin ETF Flow - All Data", "license": "Public data, cited", "url": "https://farside.co.uk/bitcoin-etf-flow-all-data/", "credit": "Daily U.S. spot bitcoin ETF net flows, Nov. 16-20, 2026 (read Nov. 23, 2026)"}
    ]}


def thumb_strategy_457_btc():
    """Light 'money flow' diagram from Strategy's Nov. 23, 2026 Form 8-K: $176.7M raised from MSTR sales ->
    $29.6M bitcoin (457 BTC) vs $147.0M STRC buybacks (+$64.8M from USD Cash = $211.8M). Strategy logo (public domain, Wikimedia)."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/3/3e/Strategy_logo_%282025%29.svg", CACHE/"strategy-logo-2025.svg")).convert("RGBA")
    base = gradient_bg(top=(255, 250, 243), bottom=(250, 236, 218))
    d = Draw(base)
    ink, mute, orange, blue = (28, 25, 23), (87, 83, 78), (234, 88, 12), (3, 105, 161)
    paste_contain(base, logo, (22, 18, 170, 52), pad=4)
    d.text((206, 30), "Form 8-K · week of Nov. 16-22, 2026", font=font(FONT_R, 13), fill=mute)
    # source box
    d.rounded_rectangle([24, 120, 214, 236], radius=14, fill=(255, 255, 255), outline=(214, 211, 209), width=2)
    d.text((40, 134), "MSTR stock sold", font=font(FONT_R, 13), fill=mute)
    d.text((40, 156), "$176.7M", font=font(FONT_B, 34), fill=ink)
    d.text((40, 204), "1,925,676 shares", font=font(FONT_R, 12), fill=mute)
    # arrows
    d.line([(214, 160), (300, 112)], fill=orange, width=4)
    d.line([(214, 200), (300, 262)], fill=blue, width=10)
    # targets
    d.rounded_rectangle([300, 70, 616, 156], radius=14, fill=(255, 237, 213), outline=orange, width=2)
    d.text((318, 80), "Bitcoin bought", font=font(FONT_R, 13), fill=mute)
    d.text((318, 100), "$29.6M", font=font(FONT_B, 30), fill=orange)
    d.text((462, 108), "= 457 BTC", font=font(FONT_B, 17), fill=ink)
    d.rounded_rectangle([300, 196, 616, 300], radius=14, fill=(224, 242, 254), outline=blue, width=2)
    d.text((318, 206), "STRC preferred bought back", font=font(FONT_R, 13), fill=mute)
    d.text((318, 226), "$147.0M", font=font(FONT_B, 30), fill=blue)
    d.text((318, 270), "+ $64.8M from cash = $211.8M total", font=font(FONT_B, 13), fill=ink)
    d.text((24, 322), "Now holds 851,305 BTC · average cost $75,446", font=font(FONT_B, 15), fill=ink)
    return base, {"kind": "diagram", "sources": [
        {"file": "Strategy_logo_(2025).svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Strategy_logo_(2025).svg", "credit": "Strategy logo"},
        {"file": "Strategy Form 8-K, Nov. 23, 2026", "license": "Figures cited", "url": "https://www.sec.gov/Archives/edgar/data/1050446/000119312526470961/mstr-20261123.htm", "credit": "Strategy Inc"}
    ], "note": "Editorial diagram; logo for identification; trademarks belong to their owners."}


def thumb_binance_security_review():
    """Black/yellow 'outside reviewers' diagram: Binance logo (Wikimedia) and the three firms it engaged on Nov. 23, 2026
    (Binance blog / PR Newswire). Mandiant logo is public domain on Wikimedia; SlowMist and Verichains as text."""
    binance = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/e/e8/Binance_Logo.svg", CACHE/"binance-logo.svg")).convert("RGBA")
    mandiant = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/d/d3/Mandiant_logo.svg", CACHE/"mandiant-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(24, 26, 32), bottom=(6, 7, 9))
    d = Draw(base)
    yellow, ink = (240, 185, 11), (30, 32, 38)
    # faint scan grid
    for x in range(0, W, 32): d.line([(x, 0), (x, H)], fill=(34, 37, 44), width=1)
    for y in range(0, H, 32): d.line([(0, y), (W, y)], fill=(34, 37, 44), width=1)
    # Binance tile on the left
    d.rounded_rectangle([28, 96, 228, 266], radius=18, fill=ink, outline=yellow, width=3)
    paste_contain(base, binance, (28, 96, 200, 170), pad=26)
    d = Draw(base)
    # magnifier over the tile
    d.ellipse([170, 58, 250, 138], outline=yellow, width=6)
    d.line([(240, 128), (270, 158)], fill=yellow, width=9)
    # three reviewer cards on the right
    rows = [("Incident response, threat intel", None), ("Blockchain security", "SlowMist"), ("Offensive research, Web3", "Verichains")]
    y0 = 52
    for i, (role, name) in enumerate(rows):
        y = y0 + i * 92
        d.rounded_rectangle([300, y, 612, y + 76], radius=14, fill=(245, 245, 244) if i == 0 else ink, outline=(70, 74, 84), width=2)
        if name is None:
            paste_contain(base, mandiant, (312, y + 4, 170, 46), pad=4)
            d = Draw(base)
            d.text((316, y + 50), role, font=font(FONT_R, 13), fill=(68, 64, 60))
        else:
            d.text((316, y + 10), name, font=font(FONT_B, 26), fill=WHITE)
            d.text((316, y + 50), role, font=font(FONT_R, 13), fill=(203, 213, 225))
        d.line([(270, 181), (300, y + 38)], fill=(120, 110, 60), width=2)
    d.text((28, 290), "3 outside firms", font=font(FONT_B, 24), fill=yellow)
    d.text((28, 322), "engaged Nov. 23, 2026 · findings not yet published", font=font(FONT_R, 13), fill=(203, 213, 225))
    label_chip(base, "Binance · security review")
    return base, {"kind": "composite", "sources": [
        {"file": "Binance_Logo.svg", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:Binance_Logo.svg", "credit": "Binance"},
        {"file": "Mandiant_logo.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Mandiant_logo.svg", "credit": "Mandiant"},
        {"file": "Binance announcement, Nov. 23, 2026", "license": "Facts cited", "url": "https://www.prnewswire.com/news-releases/binance-engages-mandiant-slowmist-and-verichains-for-independent-third-party-security-review-302948286.html", "credit": "Binance / PR Newswire"},
    ], "note": "Editorial diagram; logos for identification; trademarks belong to their owners."}


def thumb_ark_withdraws_cd20_etfs():
    """Light 'filing paper' diagram: ARK Invest logo and SEC seal (both public domain on Wikimedia) with the two Form RW
    withdrawal requests dated Nov. 20, 2026 (SEC EDGAR, File Nos. 333-292914 and 333-292915, S-1s filed Jan. 23, 2026)."""
    ark = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/9/90/Ark_Invest_logo.svg", CACHE/"ark-invest-logo.svg")).convert("RGBA")
    sec = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/1/1c/Seal_of_the_United_States_Securities_and_Exchange_Commission.svg", CACHE/"sec-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(236, 241, 247), bottom=(214, 223, 234))
    d = Draw(base)
    ink, mute, red = (15, 23, 42), (71, 85, 105), (190, 18, 60)
    paste_contain(base, ark, (24, 22, 150, 56), pad=4)
    paste_contain(base, sec, (540, 14, 80, 80), pad=2)
    d = Draw(base)
    d.text((24, 88), "Form RW · request for withdrawal · Nov. 20, 2026", font=font(FONT_B, 14), fill=mute)
    docs = [("ARK CoinDesk 20", "Crypto ETF", "File No. 333-292914"), ("ARK CoinDesk 20", "ex-Bitcoin Crypto ETF", "File No. 333-292915")]
    for i, (a, b, c) in enumerate(docs):
        x = 24 + i * 302
        # paper shadow + sheet
        d.rounded_rectangle([x + 5, 125, x + 290, 315], radius=8, fill=(180, 192, 207))
        d.rounded_rectangle([x, 120, x + 285, 310], radius=8, fill=WHITE, outline=(203, 213, 225), width=2)
        d.text((x + 16, 134), "FORM S-1 · filed Jan. 23, 2026", font=font(FONT_R, 11), fill=mute)
        d.text((x + 16, 156), a, font=font(FONT_B, 19), fill=ink)
        d.text((x + 16, 182), b, font=font(FONT_B, 17), fill=ink)
        for k in range(3):
            d.line([(x + 16, 214 + k * 12), (x + 260 - k * 40, 214 + k * 12)], fill=(226, 232, 240), width=4)
        d.text((x + 16, 284), c, font=font(FONT_R, 12), fill=mute)
        # stamp
        stamp = Image.new("RGBA", sz((176, 56)), (0, 0, 0, 0)); sd = Draw(stamp)
        sd.rounded_rectangle([2, 2, 173, 53], radius=6, outline=(*red, 230), width=4)
        sd.text((14, 7), "WITHDRAWAL", font=font(FONT_B, 19), fill=(*red, 235))
        sd.text((24, 30), "REQUESTED", font=font(FONT_B, 17), fill=(*red, 235))
        stamp = stamp.rotate(-12, expand=True, resample=Image.Resampling.BICUBIC)
        base.paste(stamp, sz((x + 86, 196)), stamp)
        d = Draw(base)
    d.text((24, 326), "Never effective · no shares ever sold · ARKB not affected", font=font(FONT_B, 14), fill=ink)
    label_chip(base, "ARK Invest · crypto index ETFs", xy=(200, 30))
    return base, {"kind": "diagram", "sources": [
        {"file": "Ark_Invest_logo.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Ark_Invest_logo.svg", "credit": "ARK Invest"},
        {"file": "Seal_of_the_United_States_Securities_and_Exchange_Commission.svg", "license": "Public domain (U.S. government)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Securities_and_Exchange_Commission.svg", "credit": "SEC"},
        {"file": "ARK Form RW filings, Nov. 20, 2026", "license": "Facts cited", "url": "https://www.sec.gov/Archives/edgar/data/2106116/000121390026122577/ea0313104-01_rw.htm", "credit": "SEC EDGAR"},
    ], "note": "Editorial diagram; logos for identification; trademarks belong to their owners."}


def thumb_huang_btc_fade():
    """Cream split card: Nvidia logo (Wikimedia, identification only) with the Nasdaq's +6.51% close (The Motley Fool) vs
    the Bitcoin logo (Wikimedia) with Kraken XBTUSD 15-minute closes for Nov 23, 2026 (frozen in chart-data.json):
    the $64,520 high after Huang's reinstatement and the fade back to about $61,200."""
    nv = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/2/21/Nvidia_logo.svg", CACHE/"nvidia-logo.svg")).convert("RGBA")
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-wiki.svg")).convert("RGBA")
    data = json.loads((I18N / "bitcoin-spikes-to-64500-on-huang-return-then-fades-nov-2026" / "chart-data.json").read_text(encoding="utf-8"))["rows"]
    base = gradient_bg(top=(250, 247, 240), bottom=(238, 232, 220))
    d = Draw(base)
    ink, mute, green, orange = (28, 25, 23), (87, 83, 78), (118, 185, 0), (247, 147, 26)
    # left panel: stocks
    d.rounded_rectangle([20, 52, 300, 336], radius=16, fill=(255, 255, 255), outline=(214, 211, 209), width=2)
    paste_contain(base, nv, (40, 70, 240, 90), pad=4)
    d = Draw(base)
    d.text((44, 176), "Nasdaq", font=font(FONT_B, 20), fill=mute)
    d.text((44, 204), "+6.51%", font=font(FONT_B, 54), fill=(77, 124, 15))
    # small rising bars
    for k, hgt in enumerate((18, 30, 44, 62)):
        d.rounded_rectangle([196 + k * 22, 318 - hgt, 212 + k * 22, 318], radius=3, fill=green)
    d.text((44, 290), "Huang back as CEO", font=font(FONT_R, 13), fill=mute)
    # right panel: bitcoin round trip
    d.rounded_rectangle([320, 52, 620, 336], radius=16, fill=(28, 25, 23))
    paste_contain(base, btc, (336, 64, 52, 52), pad=2)
    d = Draw(base)
    d.text((396, 70), "Bitcoin", font=font(FONT_B, 20), fill=(250, 250, 249))
    d.text((396, 94), "+0.08% on the day", font=font(FONT_R, 13), fill=(214, 211, 209))
    ys = [r[1] for r in data]; n = len(ys)
    lo, hi = 60400, 64800
    x0, x1, y0, y1 = 340, 600, 140, 300
    pts = [(x0 + (x1 - x0) * i / (n - 1), y1 - (y1 - y0) * (v - lo) / (hi - lo)) for i, v in enumerate(ys)]
    d.line(pts + [], fill=orange, width=3, joint="curve")
    hi_i = max(range(n), key=lambda i: data[i][2]); hx = x0 + (x1 - x0) * hi_i / (n - 1); hy = y1 - (y1 - y0) * (data[hi_i][2] - lo) / (hi - lo)
    d.ellipse([hx - 5, hy - 5, hx + 5, hy + 5], fill=(52, 211, 153))
    d.text((hx + 8, hy - 8), "$64,520", font=font(FONT_B, 16), fill=(110, 231, 183))
    d.text((x1 - 70, pts[-1][1] - 26), "$61,2xx".replace("xx", f"{int(ys[-1]) % 100:02d}"), font=font(FONT_B, 15), fill=(253, 186, 116))
    d.text((340, 310), "Kraken · Nov. 23 · Central time", font=font(FONT_R, 12), fill=(168, 162, 158))
    label_chip(base, "Nvidia rally vs. bitcoin")
    return base, {"kind": "composite", "sources": [
        {"file": "Nvidia_logo.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Nvidia_logo.svg", "credit": "NVIDIA"},
        {"file": "Bitcoin.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "Kraken OHLC XBTUSD interval=15, Nov 23, 2026", "license": "Kraken public API", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Kraken"},
        {"file": "Nasdaq +6.51%, bitcoin +0.08%", "license": "Facts cited", "url": "https://www.fool.com/coverage/stock-market-today/2026/11/23/crypto-market-today-nov-23-bitcoin-sits-out-wall-street-s-historic-rally-as-usd1-8-billion-etf-exodus-weighs-on-prices/", "credit": "The Motley Fool"},
    ], "note": "Editorial composite; logos for identification; trademarks belong to their owners."}


def thumb_cftc_crypto_reserves():
    """Light 'reserve ledger': CFTC seal (public domain, Wikimedia) with bitcoin, ether and a generic payment-stablecoin token,
    each tagged with the minimum haircut from CFTC Letter No. 26-31 (20%, 20%, 2%), over a 12-month reserve bar
    (6 months cash or liquid for DCMs/DCOs)."""
    cftc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/3/3e/Commodity_Futures_Trading_Commission_seal.svg", CACHE/"cftc-seal.svg")).convert("RGBA")
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-wiki.svg")).convert("RGBA")
    eth = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/0/05/Ethereum_logo_2014.svg", CACHE/"ethereum-logo-2014.svg")).convert("RGBA")
    base = gradient_bg(top=(232, 240, 248), bottom=(208, 222, 236))
    d = Draw(base)
    ink, mute, navy, red = (15, 23, 42), (71, 85, 105), (30, 58, 138), (185, 28, 28)
    paste_contain(base, cftc, (22, 40, 170, 170), pad=4)
    d = Draw(base)
    tiles = [(btc, "BTC", "-20%"), (eth, "ETH", "-20%"), (None, "Stablecoin", "-2%")]
    for i, (logo, name, cut) in enumerate(tiles):
        x = 214 + i * 136
        d.rounded_rectangle([x, 50, x + 120, 196], radius=14, fill=(255, 255, 255), outline=(148, 163, 184), width=2)
        if logo is not None:
            paste_contain(base, logo, (x + 22, 58, 76, 76), pad=4)
            d = Draw(base)
        else:
            d.ellipse([x + 26, 62, x + 94, 130], fill=(22, 163, 74))
            d.text((x + 46, 72), "$", font=font(FONT_B, 40), fill=(255, 255, 255))
        d.text((x + 60 - d.textlength(name, font=font(FONT_B, 14)) / 2, 140), name, font=font(FONT_B, 14), fill=ink)
        tag = font(FONT_B, 18); tw = d.textlength(cut, font=tag)
        d.rounded_rectangle([x + 60 - tw / 2 - 10, 164, x + 60 + tw / 2 + 10, 190], radius=8, fill=red)
        d.text((x + 60 - tw / 2, 166), cut, font=tag, fill=(255, 255, 255))
    # 12-month reserve bar
    d.text((24, 228), "A year of operating costs (futures exchanges and clearinghouses)", font=font(FONT_B, 14), fill=ink)
    bw = 592 / 12
    for m in range(12):
        x = 24 + m * bw
        d.rounded_rectangle([x + 2, 254, x + bw - 2, 292], radius=5, fill=(100, 116, 139) if m < 6 else (247, 147, 26))
    d.text((28, 300), "6 months: cash or liquid securities only", font=font(FONT_R, 13), fill=mute)
    d.text((330, 300), "6 months: may include crypto", font=font(FONT_R, 13), fill=(154, 52, 18))
    d.text((24, 326), "CFTC staff advisory · Nov. 23, 2026", font=font(FONT_R, 12), fill=mute)
    label_chip(base, "CFTC · crypto in reserves", xy=(380, 14))
    return base, {"kind": "composite", "sources": [
        {"file": "Commodity_Futures_Trading_Commission_seal.svg", "license": "Public domain (U.S. government)", "url": "https://commons.wikimedia.org/wiki/File:Commodity_Futures_Trading_Commission_seal.svg", "credit": "CFTC"},
        {"file": "Bitcoin.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "Ethereum_logo_2014.svg", "license": "CC BY 3.0 (logo)", "url": "https://commons.wikimedia.org/wiki/File:Ethereum_logo_2014.svg", "credit": "Ethereum Foundation"},
        {"file": "CFTC Letter No. 26-31, Nov. 23, 2026", "license": "Facts cited", "url": "https://www.cftc.gov/csl/26-31/download", "credit": "CFTC"},
    ], "note": "Editorial diagram; seal and logos for identification; no endorsement by the CFTC implied."}


def thumb_etf_nov_record_471():
    """Warm-paper 'November calendar': one tile per U.S. trading day Nov. 2-23, 2026, red for net outflow and green for
    inflow (Farside daily Total column, frozen in chart-data.json), the record -$4.71B month total and the Bitcoin logo (Wikimedia)."""
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-wiki.svg")).convert("RGBA")
    data = json.loads((I18N / "bitcoin-etfs-record-4-71-billion-november-outflows-nov-2026" / "chart-data.json").read_text(encoding="utf-8"))
    days = data["nov_days"]; assert len(days) == 16
    base = gradient_bg(top=(253, 246, 236), bottom=(244, 228, 214))
    d = Draw(base)
    ink, mute, red, green = (41, 22, 17), (120, 86, 72), (190, 30, 45), (21, 128, 61)
    paste_contain(base, btc, (24, 54, 64, 64), pad=2)
    d = Draw(base)
    d.text((100, 58), "U.S. spot bitcoin ETFs", font=font(FONT_B, 18), fill=ink)
    d.text((100, 84), "November 2026, day by day", font=font(FONT_R, 14), fill=mute)
    # weekday header and tiles (Mon-Fri columns, 4 weeks)
    cols = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    x0, y0, cw, ch, gap = 24, 138, 64, 38, 6
    for i, c in enumerate(cols):
        d.text((x0 + i * (cw + gap) + 16, y0 - 22), c, font=font(FONT_B, 12), fill=mute)
    import datetime as _dt
    for lab, v in days:
        dt_ = _dt.datetime.strptime(lab, "%d %b %Y"); wk = (dt_.day - 2) // 7; wd = dt_.weekday()
        x = x0 + wd * (cw + gap); y = y0 + wk * (ch + gap)
        d.rounded_rectangle([x, y, x + cw, y + ch], radius=7, fill=red if v < 0 else green)
        d.text((x + 6, y + 3), str(dt_.day), font=font(FONT_B, 11), fill=(255, 235, 230))
        txt = f"{v:+,.0f}"; f = font(FONT_B, 13)
        d.text((x + cw - 6 - d.textlength(txt, font=f), y + 21), txt, font=f, fill=(255, 255, 255))
    d.text((x0, y0 + 4 * (ch + gap) + 4), "Daily net flows, US$ millions · Farside Investors", font=font(FONT_R, 11), fill=mute)
    # right: record total
    rx = 392
    d.rounded_rectangle([rx, 54, 620, 336], radius=16, fill=(41, 22, 17))
    d.text((rx + 20, 74), "RECORD MONTH", font=font(FONT_B, 14), fill=(251, 146, 60))
    d.text((rx + 18, 100), "-$4.71B", font=font(FONT_B, 46), fill=(255, 255, 255))
    d.text((rx + 20, 160), "Nov. 1-23 net outflow", font=font(FONT_R, 14), fill=(231, 214, 205))
    # comparison bars vs prior worst months
    bars = [("Nov 2026", 4706.7, (239, 68, 68)), ("Jun 2026", 4509.7, (168, 120, 100)), ("Feb 2025", 3560.4, (168, 120, 100))]
    for k, (lab, v, colr) in enumerate(bars):
        y = 198 + k * 42
        d.text((rx + 20, y), lab, font=font(FONT_R, 12), fill=(231, 214, 205))
        wpx = 188 * v / 4706.7
        d.rounded_rectangle([rx + 20, y + 17, rx + 20 + wpx, y + 31], radius=4, fill=colr)
        d.text((rx + 20 + wpx - 50, y), f"-${v/1000:.2f}B", font=font(FONT_B, 12), fill=(255, 255, 255))
    label_chip(base, "ETF outflows · record month", xy=(392, 14))
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "Farside Investors Bitcoin ETF Flow - All Data", "license": "Public data, cited", "url": "https://farside.co.uk/bitcoin-etf-flow-all-data/", "credit": "Daily U.S. spot bitcoin ETF net flows, Nov. 2-23, 2026, and monthly totals (read Nov. 24, 2026)"},
    ]}


def thumb_korea_digital_asset_bill():
    """Light diagram: Flag of South Korea (public domain, Wikimedia) with a donut for the bank-majority stablecoin rule
    (>50% banks) and an ownership bar for the exchange cap (20%, up to 34% with approval), from the FSC's Nov. 24, 2026 press release."""
    flag = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/0/09/Flag_of_South_Korea.svg", CACHE/"flag-south-korea.svg")).convert("RGBA")
    base = gradient_bg(top=(246, 248, 252), bottom=(226, 232, 242))
    d = Draw(base)
    ink, mute, kred, kblue = (17, 24, 39), (75, 85, 99), (205, 46, 58), (0, 71, 160)
    d.rounded_rectangle([20, 50, 196, 170], radius=10, fill=(255, 255, 255), outline=(203, 213, 225), width=2)
    paste_contain(base, flag, (26, 56, 164, 108), pad=2)
    d = Draw(base)
    d.text((22, 184), "Draft digital", font=font(FONT_B, 18), fill=ink)
    d.text((22, 208), "asset law", font=font(FONT_B, 18), fill=ink)
    d.text((22, 236), "FSC · Nov. 24, 2026", font=font(FONT_R, 13), fill=mute)
    d.text((22, 300), "Still needs the", font=font(FONT_R, 13), fill=mute)
    d.text((22, 318), "National Assembly", font=font(FONT_R, 13), fill=mute)
    # donut: banks > 50%
    cx, cy, r = 300, 170, 78
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(203, 213, 225))
    d.pieslice([cx - r, cy - r, cx + r, cy + r], start=-90, end=-90 + 360 * 0.55, fill=kblue)
    d.ellipse([cx - 44, cy - 44, cx + 44, cy + 44], fill=(240, 243, 249))
    t1 = ">50%"; f1 = font(FONT_B, 24); d.text((cx - d.textlength(t1, font=f1) / 2, cy - 22), t1, font=f1, fill=kblue)
    t2 = "banks"; f2 = font(FONT_R, 13); d.text((cx - d.textlength(t2, font=f2) / 2, cy + 8), t2, font=f2, fill=mute)
    d.text((cx - 92, 264), "Won stablecoin issuers", font=font(FONT_B, 14), fill=ink)
    d.text((cx - 92, 284), "fintech may be top holder", font=font(FONT_R, 12), fill=mute)
    # exchange ownership cap bar
    bx = 420
    d.text((bx, 64), "Exchange owners", font=font(FONT_B, 16), fill=ink)
    d.text((bx, 88), "max stake per shareholder", font=font(FONT_R, 12), fill=mute)
    top, bot = 120, 300
    d.rounded_rectangle([bx + 40, top, bx + 120, bot], radius=8, fill=(255, 255, 255), outline=(148, 163, 184), width=2)
    h = bot - top
    y34 = bot - h * 0.34; y20 = bot - h * 0.20
    d.rectangle([bx + 42, y34, bx + 118, y20], fill=(252, 165, 165))
    d.rounded_rectangle([bx + 42, y20, bx + 118, bot - 2], radius=6, fill=kred)
    d.line([(bx + 34, y20), (bx + 126, y20)], fill=ink, width=2)
    d.line([(bx + 34, y34), (bx + 126, y34)], fill=ink, width=1)
    d.text((bx + 132, y20 - 10), "20%", font=font(FONT_B, 20), fill=kred)
    d.text((bx + 132, y34 - 16), "34%", font=font(FONT_B, 16), fill=(185, 28, 28))
    d.text((bx + 132, y34 + 4), "with OK", font=font(FONT_R, 11), fill=mute)
    d.text((bx + 132, top - 4), "100%", font=font(FONT_R, 11), fill=mute)
    d.text((bx, 312), "3-year grace period", font=font(FONT_R, 12), fill=mute)
    label_chip(base, "South Korea · crypto bill", xy=(420, 14))
    return base, {"kind": "composite", "sources": [
        {"file": "Flag_of_South_Korea.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Flag_of_South_Korea.svg", "credit": "Flag of South Korea"},
        {"file": "FSC press release, Nov. 24, 2026", "license": "Facts cited", "url": "https://www.fsc.go.kr/comm/getFile?fileNo=2&fileTy=ATTACH&srvcId=BBSTY1&upperNo=88199", "credit": "Financial Services Commission (Korea)"},
    ], "note": "Editorial diagram; flag for identification; no endorsement by the FSC implied."}


def thumb_krak_credit_cards():
    """Light lavender illustration: two drawn credit cards (generic editorial drawing, not the real card design)
    with the Kraken app icon (official press asset) and the Bitcoin logo (public domain), plus facts from
    Payward's Nov. 24, 2026 statement to The Block (up to 4% cashback, $350 to $5,000 USDC deposit, early 2027)."""
    icon = Image.open(fetch(KRAKEN_ICON, CACHE/"kraken-app-icon-purple.svg")).convert("RGBA")
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(245, 242, 255), bottom=(226, 219, 250))
    ink, mute, purple, deep = (30, 27, 75), (88, 80, 130), (112, 66, 255), (52, 30, 140)

    def card(box, top, bottom, title, sub, top_title=False):
        x0, y0, x1, y1 = box
        w, h = round((x1 - x0) * S), round((y1 - y0) * S)
        layer = gradient_bg(w, h, top=top, bottom=bottom).convert("RGBA")
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=round(14 * S), fill=255)
        shadow = Image.new("RGBA", base.size, (0, 0, 0, 0))
        Draw(shadow).rounded_rectangle([x0 + 4, y0 + 8, x1 + 4, y1 + 8], radius=14, fill=(40, 20, 90, 70))
        b = Image.alpha_composite(base.convert("RGBA"), shadow)
        b.paste(layer, sz((x0, y0)), mask)
        base.paste(b.convert("RGB"))
        d = Draw(base)
        d.rounded_rectangle([x0 + 22, y0 + 58, x0 + 62, y0 + 88], radius=6, fill=(236, 201, 120), outline=(190, 150, 70))
        d.line([(x0 + 22, y0 + 73), (x0 + 62, y0 + 73)], fill=(190, 150, 70), width=1)
        d.text((x0 + 22, y0 + 18), "krak", font=font(FONT_B, 22), fill=WHITE)
        if top_title:
            tw = d.textlength(title, font=font(FONT_B, 13))
            d.text((x1 - 18 - tw, y0 + 24), title, font=font(FONT_B, 13), fill=WHITE)
            sw = d.textlength(sub, font=font(FONT_R, 10))
            d.text((x1 - 18 - sw, y0 + 42), sub, font=font(FONT_R, 10), fill=(225, 215, 255))
        else:
            d.text((x0 + 22, y1 - 46), title, font=font(FONT_B, 15), fill=WHITE)
            d.text((x0 + 22, y1 - 26), sub, font=font(FONT_R, 11), fill=(225, 215, 255))

    card((40, 92, 300, 252), (150, 110, 255), (88, 40, 200), "CREDIT CARD", "for established credit", top_title=True)
    card((96, 150, 356, 310), (60, 40, 120), (24, 16, 60), "SECURED CARD", "backed by a USDC deposit")
    d = Draw(base)
    paste_contain(base, icon, (40, 26, 50, 50), pad=0)
    d = Draw(base)
    d.text((100, 30), "Krak by Kraken", font=font(FONT_B, 18), fill=ink)
    d.text((100, 54), "U.S. credit card waitlist · Nov. 24, 2026", font=font(FONT_R, 12), fill=mute)
    # facts column
    x = 392
    disc = Image.new("RGBA", sz((58, 58)), (0, 0, 0, 0)); ImageDraw.Draw(disc).ellipse([0, 0, disc.width - 1, disc.height - 1], fill=(255, 255, 255, 255))
    base.paste(disc.convert("RGB"), sz((x, 96)), disc)
    paste_contain(base, btc, (x, 96, 58, 58), pad=4)
    d = Draw(base)
    d.text((x + 70, 96), "Up to 4%", font=font(FONT_B, 30), fill=deep)
    d.text((x + 70, 134), "cashback in USD or BTC", font=font(FONT_R, 12), fill=mute)
    rows = [("$350 to $5,000", "USDC deposit backs the secured card"), ("$6.29 / month", "Krakpass, billed yearly"), ("Early 2027", "expected shipping; APR not yet set")]
    for i, (big, small) in enumerate(rows):
        y = 180 + i * 54
        d.rounded_rectangle([x, y, x + 6, y + 40], radius=3, fill=purple)
        d.text((x + 16, y), big, font=font(FONT_B, 18), fill=ink)
        d.text((x + 16, y + 24), small, font=font(FONT_R, 11), fill=mute)
    d.text((40, 330), "Illustration, not the actual card design", font=font(FONT_R, 10), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Kraken app icon (SVG)", "license": "Official press asset", "url": "https://www.kraken.com/press/kraken-images", "credit": "Kraken / Payward"},
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "Payward statement via The Block, Nov. 24, 2026", "license": "Facts cited", "url": "https://www.theblock.co/news/business/2026-11-24-kraken-krak-early-2027-launch-us-credit-cards-bitcoin-cashback-usdc-collateral-445498", "credit": "Payward / The Block"},
    ], "note": "Editorial illustration; cards are drawn by PlainBTC and are not the real card design; trademarks belong to their owners."}



def thumb_fidelity_defi_tokens():
    """Light green editorial board: official Aave (public domain), Chainlink (CC BY 4.0) and Uniswap (GPLv3)
    logos from Wikimedia Commons as the three new tokens, plus Fidelity Crypto's coin list and fee facts
    from Fidelity's help pages (Nov. 24, 2026). No Fidelity logo used."""
    aave = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/6/6a/Aave_logo_%282024%29.png", CACHE/"aave-logo-2024.png")).convert("RGBA")
    link = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/2/22/Chainlink_logo_-_Blue.svg", CACHE/"chainlink-logo-blue.svg")).convert("RGBA")
    uni = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/e/e7/Uniswap_Logo.svg", CACHE/"uniswap-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(240, 248, 241), bottom=(214, 236, 218))
    d = Draw(base)
    ink, mute, green, deep = (20, 40, 28), (70, 95, 80), (54, 135, 39), (25, 85, 30)
    d.text((28, 22), "Fidelity Crypto", font=font(FONT_B, 24), fill=deep)
    d.text((28, 54), "New on Nov. 24, 2026", font=font(FONT_R, 13), fill=mute)
    tiles = [(aave, "AAVE", "lending"), (link, "LINK", "price data"), (uni, "UNI", "token swaps")]
    for i, (logo, tick, what) in enumerate(tiles):
        x0 = 28 + i * 140; y0 = 88
        d.rounded_rectangle([x0, y0, x0 + 126, y0 + 150], radius=14, fill=(255, 255, 255), outline=(190, 215, 195), width=2)
        d.rounded_rectangle([x0 + 8, y0 - 10, x0 + 52, y0 + 10], radius=9, fill=green)
        d.text((x0 + 17, y0 - 8), "NEW", font=font(FONT_B, 11), fill=WHITE)
        paste_contain(base, logo, (x0 + 10, y0 + 22, 106, 72), pad=4)
        d = Draw(base)
        tw = d.textlength(tick, font=font(FONT_B, 20))
        d.text((x0 + 63 - tw / 2, y0 + 100), tick, font=font(FONT_B, 20), fill=ink)
        ww = d.textlength(what, font=font(FONT_R, 11))
        d.text((x0 + 63 - ww / 2, y0 + 126), what, font=font(FONT_R, 11), fill=mute)
    # full coin list chips
    d.text((28, 262), "Now tradable: 7 coins + FIDD stablecoin", font=font(FONT_B, 13), fill=ink)
    x = 28
    for c in ["BTC", "ETH", "SOL", "LTC", "AAVE", "LINK", "UNI", "FIDD"]:
        f = font(FONT_B, 12); w = d.textlength(c, font=f) + 18
        new = c in ("AAVE", "LINK", "UNI")
        d.rounded_rectangle([x, 286, x + w, 310], radius=11, fill=green if new else (255, 255, 255), outline=green, width=1)
        d.text((x + 9, 291), c, font=f, fill=WHITE if new else deep)
        x += w + 7
    # facts column
    fx = 462
    rows = [("1%", "fee per buy or sell"), ("$1", "smallest trade"), ("$1M", "max order per new token"), ("Not in OR", "Oregon: no new tokens")]
    for i, (big, small) in enumerate(rows):
        y = 40 + i * 70
        d.rounded_rectangle([fx, y, fx + 6, y + 48], radius=3, fill=green)
        d.text((fx + 16, y), big, font=font(FONT_B, 24), fill=deep)
        d.text((fx + 16, y + 30), small, font=font(FONT_R, 11), fill=mute)
    d.text((fx, 322), "Logos: Wikimedia Commons", font=font(FONT_R, 10), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Aave logo (2024).png", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Aave_logo_(2024).png", "credit": "Aave"},
        {"file": "Chainlink logo - Blue.svg", "license": "CC BY 4.0", "url": "https://commons.wikimedia.org/wiki/File:Chainlink_logo_-_Blue.svg", "credit": "Chainlink Foundation"},
        {"file": "Uniswap Logo.svg", "license": "GPLv3", "url": "https://commons.wikimedia.org/wiki/File:Uniswap_Logo.svg", "credit": "Uniswap Labs"},
        {"file": "Fidelity Crypto help pages, Nov. 24, 2026", "license": "Facts cited", "url": "https://www.fidelity.com/crypto/help/trading/trading-basics", "credit": "Fidelity Digital Assets"},
    ], "note": "Editorial composite; logos for identification only; no endorsement by Fidelity, Aave, Chainlink or Uniswap implied."}


def thumb_coldcard_weak_seeds():
    """Dark slate illustration: a generic hardware wallet drawn by PlainBTC (not the real Coldcard design),
    a die for private dice rolls, and entropy bars (40 / 72 / 128 bits) from Coinkite's Nov. 23, 2026 postmortem."""
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(30, 41, 59), bottom=(10, 14, 22))
    d = Draw(base)
    teal, red, amber, green, ink = (45, 212, 191), (248, 113, 113), (251, 146, 60), (52, 211, 153), (226, 232, 240)
    # device body
    d.rounded_rectangle([42, 70, 212, 320], radius=18, fill=(51, 65, 85), outline=(100, 116, 139), width=3)
    d.rounded_rectangle([60, 92, 194, 170], radius=6, fill=(15, 23, 42), outline=(71, 85, 105), width=2)
    words = ["1 ·····", "2 ·····", "3 ·····", "...", "24 ····"]
    for i, w in enumerate(words):
        d.text((70, 98 + i * 14), w, font=font(FONT_R, 10), fill=teal)
    for r in range(4):
        for c in range(3):
            x = 68 + c * 42; y = 186 + r * 31
            d.rounded_rectangle([x, y, x + 34, y + 24], radius=5, fill=(71, 85, 105))
            d.text((x + 13, y + 5), str((r * 3 + c + 1) % 10) if r < 3 else ["X", "0", "OK"][c][:2], font=font(FONT_B, 11), fill=ink)
    # die
    d.rounded_rectangle([170, 270, 230, 330], radius=10, fill=(248, 250, 252), outline=(148, 163, 184), width=2)
    for (px, py) in [(184, 284), (216, 284), (200, 300), (184, 316), (216, 316)]:
        d.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(15, 23, 42))
    # bitcoin badge
    disc = Image.new("RGBA", sz((46, 46)), (0, 0, 0, 0)); ImageDraw.Draw(disc).ellipse([0, 0, disc.width - 1, disc.height - 1], fill=(255, 255, 255, 255))
    base.paste(disc.convert("RGB"), sz((190, 46)), disc)
    paste_contain(base, btc, (190, 46, 46, 46), pad=3)
    d = Draw(base)
    # entropy bars
    x0 = 270
    d.text((x0, 40), "Seed randomness", font=font(FONT_B, 22), fill=WHITE)
    d.text((x0, 70), "Coinkite estimate, bits", font=font(FONT_R, 13), fill=(148, 163, 184))
    bars = [("Mk2 / Mk3 (affected)", 40, red), ("Mk4 / Mk5 / Q (affected)", 72, amber), ("Intended target", 128, green)]
    maxw = 300
    for i, (lab, v, col) in enumerate(bars):
        y = 110 + i * 64
        d.text((x0, y), lab, font=font(FONT_R, 12), fill=ink)
        d.rounded_rectangle([x0, y + 20, x0 + maxw, y + 42], radius=8, fill=(30, 41, 59))
        d.rounded_rectangle([x0, y + 20, x0 + maxw * v / 128, y + 42], radius=8, fill=col)
        d.text((x0 + maxw * v / 128 + 8 if v < 128 else x0 + maxw - 70, y + 22), f"{v} bits", font=font(FONT_B, 14), fill=WHITE if v == 128 else col)
    d.text((x0, 300), "Mar 2021 to Jul 2026 firmware", font=font(FONT_R, 12), fill=(148, 163, 184))
    d.text((270, 330), "Illustration, not the actual device", font=font(FONT_R, 10), fill=(100, 116, 139))
    label_chip(base, "Wallet security", xy=(42, 22))
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "Coinkite postmortem, Nov. 23, 2026", "license": "Facts cited", "url": "https://blog.coinkite.com/reports/coldcard-seed-generation-incident-postmortem-2026-11-23.pdf", "credit": "Coinkite"},
    ], "note": "Editorial illustration drawn by PlainBTC; not the real Coldcard design; trademarks belong to their owners."}


def thumb_btc_58k_pce_month():
    """Sand-colored 'scorecard': bitcoin's 2026 month-by-month change from Kraken daily closes (frozen Nov 25, 2026
    08:04 CST in chart-data.json), November (to date) highlighted as the worst month of the year, plus the October PCE figure."""
    data = json.loads((I18N / "bitcoin-58000-pce-inflation-3-8-percent-eighth-weekly-loss-nov-2026" / "chart-data.json").read_text(encoding="utf-8"))
    months = data["monthly_2026_pct"]
    labels = [m[0] for m in months]; vals = [m[1] for m in months]
    bg, ink = "#f5efe3", "#1f2937"
    fig = plt.figure(figsize=(6.4, 3.6), dpi=100 * S); fig.patch.set_facecolor(bg)
    ax = fig.add_axes([0.06, 0.10, 0.60, 0.58]); ax.set_facecolor(bg)
    for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#9ca3af")
    cols = ["#16a34a" if v > 0 else "#f87171" for v in vals]; cols[-1] = "#b91c1c"
    ax.bar(labels, vals, color=cols, width=0.68)
    ax.axhline(0, color="#6b7280", linewidth=0.8)
    ax.tick_params(colors="#4b5563", labelsize=6.5, length=0)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:+.0f}%"))
    ax.grid(True, axis="y", color="#e5dccb", linewidth=0.6); ax.set_axisbelow(True)
    ax.text(len(vals) - 1, vals[-1] - 1.5, f"{vals[-1]:.0f}%", ha="center", va="top", color="#7f1d1d", fontsize=8, fontweight="bold")
    ax.set_ylim(min(vals) - 7, max(vals) + 5)
    fig.text(0.06, 0.88, "Bitcoin, month by month in 2026", color=ink, fontsize=12.5, fontweight="bold", va="center")
    fig.text(0.06, 0.79, "Change in Kraken BTC/USD closes · Nov. through Nov. 25", color="#6b7280", fontsize=7.5, va="center")
    # right column: PCE + price facts
    fig.text(0.72, 0.66, "3.8%", color="#b45309", fontsize=30, fontweight="bold", va="center")
    fig.text(0.72, 0.53, "October PCE inflation", color=ink, fontsize=9, fontweight="bold", va="center")
    fig.text(0.72, 0.465, "core 3.3% (forecast 3.2%)", color="#6b7280", fontsize=7.5, va="center")
    fig.text(0.72, 0.33, "$58,000", color="#7f1d1d", fontsize=19, fontweight="bold", va="center")
    fig.text(0.72, 0.235, "BTC on Kraken, Nov. 25", color="#6b7280", fontsize=7.5, va="center")
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100 * S, facecolor=bg); plt.close(fig); buf.seek(0)
    im = Image.open(buf).convert("RGB")
    return im, {"kind": "chart", "sources": [
        {"file": "Kraken OHLC XBTUSD interval=1440 (frozen in chart-data.json)", "license": "Kraken public API", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Month-end BTC/USD closes Dec. 2025 to Oct. 2026 and the Nov. 25, 2026 08:04 CST price, from Kraken"},
        {"file": "October 2026 PCE price index", "license": "Facts cited", "url": "https://www.cnbc.com/2026/11/25/pce-inflation-report-october-2026.html", "credit": "U.S. Commerce Department via CNBC"},
    ]}


def thumb_bullpen_takeover():
    """Plum diagram drawn by PlainBTC: a pasted private key -> an app account -> the imported wallet -> $2.57M moved
    to Arbitrum (Lookonchain via The Block), with Bullpen's own figures (19 beta accounts, 99.8% from one account). No logos."""
    base = gradient_bg(top=(59, 7, 100), bottom=(17, 6, 33))
    d = Draw(base)
    ink, mute, pink, amber, red = (250, 245, 255), (216, 180, 254), (244, 114, 182), (251, 191, 36), (248, 113, 113)
    d.text((30, 26), "Imported key = shared risk", font=font(FONT_B, 24), fill=ink)
    d.text((30, 60), "How 19 old Bullpen beta accounts were drained", font=font(FONT_R, 13), fill=mute)
    # nodes
    boxes = [(30, "Private key", "pasted into app"), (190, "App account", "taken over"), (350, "Wallet", "emptied")]
    for i, (x, t1, t2) in enumerate(boxes):
        d.rounded_rectangle([x, 104, x + 130, 196], radius=14, fill=(46, 16, 72), outline=pink if i == 1 else (126, 87, 194), width=2)
        tw = d.textlength(t1, font=font(FONT_B, 15)); d.text((x + 65 - tw / 2, 160), t1, font=font(FONT_B, 15), fill=ink)
        tw = d.textlength(t2, font=font(FONT_R, 11)); d.text((x + 65 - tw / 2, 180), t2, font=font(FONT_R, 11), fill=mute)
        if i < 2:
            ax0 = x + 134; ax1 = x + 158
            d.line([(ax0, 150), (ax1 - 8, 150)], fill=amber, width=3)
            d.polygon([(ax1 - 10, 143), (ax1, 150), (ax1 - 10, 157)], fill=amber)
    # icons: key
    d.ellipse([70, 116, 92, 138], outline=amber, width=4)
    d.line([(92, 127), (122, 127)], fill=amber, width=4); d.line([(114, 127), (114, 137)], fill=amber, width=3); d.line([(121, 127), (121, 135)], fill=amber, width=3)
    # person with broken lock
    d.ellipse([244, 112, 264, 132], fill=(196, 181, 253)); d.pieslice([236, 132, 272, 168], 180, 360, fill=(196, 181, 253))
    d.rounded_rectangle([270, 128, 290, 146], radius=3, fill=red); d.arc([272, 114, 288, 134], 200, 330, fill=red, width=3)
    # wallet
    d.rounded_rectangle([392, 116, 438, 146], radius=6, fill=(126, 87, 194)); d.rounded_rectangle([420, 124, 442, 138], radius=4, fill=(167, 139, 250)); d.ellipse([426, 128, 432, 134], fill=(46, 16, 72))
    # arrow to amount
    d.line([(486, 150), (512, 150)], fill=red, width=3); d.polygon([(510, 143), (520, 150), (510, 157)], fill=red)
    d.text((526, 118), "$2.57M", font=font(FONT_B, 22), fill=red)
    d.text((526, 148), "to Arbitrum", font=font(FONT_R, 12), fill=mute)
    d.text((526, 166), "in USDC", font=font(FONT_R, 12), fill=mute)
    # stats chips
    px = 30; f = font(FONT_B, 13)
    for t in ("19 beta accounts (2024)", "99.8% from one account", "ANSEM about \u221255%"):
        w = d.textlength(t, font=f) + 24
        d.rounded_rectangle([px, 230, px + w, 260], radius=14, fill=(40, 10, 60), outline=pink, width=2)
        d.text((px + 12, 237), t, font=f, fill=ink); px += w + 10
    d.text((30, 290), "Bullpen: \u201cany wallet imported into those accounts was exposed too\u201d", font=font(FONT_R, 13), fill=(233, 213, 255))
    d.text((30, 330), "Diagram by PlainBTC · figures: Bullpen on X, Lookonchain via The Block", font=font(FONT_R, 10), fill=(167, 139, 250))
    return base, {"kind": "diagram", "sources": [
        {"file": "Bullpen posts on X, Nov. 24-25, 2026", "license": "Facts cited", "url": "https://x.com/BullpenFi/status/2125314569136463949", "credit": "Bullpen"},
        {"file": "The Block, Nov. 24, 2026", "license": "Facts cited", "url": "https://www.theblock.co/news/defi/2026-11-24-ansem-denies-involvement-2-57-million-wallet-drain-black-bull-creator-coin-plummets-55-445705", "credit": "Lookonchain via The Block"},
    ], "note": "Editorial diagram drawn by PlainBTC; no company logos used."}


def thumb_doj_scam_surge():
    """Deep-teal 'case board': DOJ seal (public domain) beside the anti-scam surge figures from the DOJ's Nov. 24, 2026
    release (800+ defendants, 400+ cases, 85 districts, 30 extradited, $1B+ stolen crypto frozen in Southeast Asia),
    plus a drawn phone showing a fake 'trading app' with a withdraw-fee trap. No outlet photos."""
    doj = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/5/54/Seal_of_the_United_States_Department_of_Justice.svg", CACHE/"doj-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(6, 78, 89), bottom=(4, 30, 38))
    d = Draw(base)
    ink, mute, mint, amber, red = (240, 253, 250), (153, 205, 200), (94, 234, 212), (252, 211, 77), (248, 113, 113)
    # seal on a white disc
    disc = Image.new("RGBA", sz((150, 150)), (0, 0, 0, 0)); ImageDraw.Draw(disc).ellipse([0, 0, disc.width - 1, disc.height - 1], fill=(255, 255, 255, 255))
    base.paste(disc.convert("RGB"), sz((30, 46)), disc)
    paste_contain(base, doj, (30, 46, 150, 150), pad=6)
    d = Draw(base)
    # drawn phone with fake trading app
    px, py = 62, 214
    d.rounded_rectangle([px, py, px + 86, py + 132], radius=12, fill=(15, 23, 42), outline=(94, 234, 212), width=2)
    d.rounded_rectangle([px + 7, py + 12, px + 79, py + 118], radius=6, fill=(30, 41, 59))
    chart = [(px + 12, py + 70), (px + 24, py + 62), (px + 36, py + 66), (px + 48, py + 46), (px + 60, py + 40), (px + 72, py + 24)]
    d.line(chart, fill=(52, 211, 153), width=2)
    d.text((px + 12, py + 16), "\"Profits\"", font=font(FONT_B, 11), fill=(52, 211, 153))
    d.rounded_rectangle([px + 12, py + 84, px + 74, py + 108], radius=6, fill=red)
    d.text((px + 17, py + 86), "Withdraw", font=font(FONT_B, 9), fill=WHITE)
    d.text((px + 17, py + 97), "fee: pay first", font=font(FONT_R, 7), fill=WHITE)
    # right column: figures
    x0 = 214
    d.text((x0, 34), "Largest-ever DOJ scam crackdown", font=font(FONT_B, 19), fill=ink)
    d.text((x0, 62), "Since March 6, 2026", font=font(FONT_R, 13), fill=mute)
    d.text((x0, 88), "800+", font=font(FONT_B, 58), fill=mint)
    bw = d.textlength("800+", font=font(FONT_B, 58)) + 14
    d.text((x0 + bw, 110), "defendants", font=font(FONT_B, 20), fill=ink)
    d.text((x0 + bw, 138), "in 400+ cases", font=font(FONT_R, 13), fill=mute)
    rows = [("$1B+", "stolen crypto frozen in Southeast Asia", amber),
            ("85", "federal districts took part", mint),
            ("30", "defendants extradited to the U.S.", mint)]
    for i, (big, small, col) in enumerate(rows):
        y = 184 + i * 46
        d.rounded_rectangle([x0, y, x0 + 5, y + 36], radius=2, fill=col)
        d.text((x0 + 14, y + 2), big, font=font(FONT_B, 22), fill=col)
        d.text((x0 + 92, y + 9), small, font=font(FONT_R, 12), fill=ink)
    d.text((x0, 326), "Source: U.S. Department of Justice, Nov. 24, 2026 · seal: public domain", font=font(FONT_R, 10), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_the_United_States_Department_of_Justice.svg", "license": "Public domain (U.S. government insignia)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Department_of_Justice.svg", "credit": "U.S. Department of Justice"},
        {"file": "DOJ release, Nov. 24, 2026", "license": "Facts cited", "url": "https://www.justice.gov/opa/pr/justice-department-announces-largest-ever-crackdown-scammers-targeting-over-800-defendants", "credit": "U.S. Department of Justice"},
        {"file": "phone illustration", "license": "PlainBTC original", "url": "", "credit": "PlainBTC"},
    ], "note": "Editorial composite; seal for identification only; no endorsement by DOJ implied. The phone is a generic illustration of a fake trading app."}


def thumb_nvidia_settlement():
    """Black and green: Nvidia logo (Wikimedia, identification only) on a white plate, a generic graphics card drawn by
    PlainBTC, the $290M settlement figure and a 2018 to 2026 case strip (The Block; Kessler Topaz, Nov. 25, 2026)."""
    nv = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/2/21/Nvidia_logo.svg", CACHE/"nvidia-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(24, 28, 22), bottom=(6, 8, 6))
    d = Draw(base)
    green, ink, mute = (118, 185, 0), (244, 247, 240), (163, 176, 150)
    d.rounded_rectangle([24, 26, 214, 84], radius=12, fill=(255, 255, 255))
    paste_contain(base, nv, (30, 30, 178, 50), pad=4)
    d = Draw(base)
    # generic GPU illustration
    gx, gy = 30, 118
    d.rounded_rectangle([gx, gy, gx + 280, gy + 118], radius=10, fill=(38, 44, 36), outline=(90, 100, 84), width=2)
    for k in range(2):
        cx = gx + 76 + k * 128; cy = gy + 59
        d.ellipse([cx - 46, cy - 46, cx + 46, cy + 46], fill=(18, 20, 17), outline=(110, 120, 104), width=2)
        for a in range(0, 360, 45):
            import math
            ex = cx + 38 * math.cos(math.radians(a)); ey = cy + 38 * math.sin(math.radians(a))
            d.line([(cx, cy), (ex, ey)], fill=(70, 78, 66), width=4)
        d.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], fill=green)
    d.rectangle([gx + 30, gy + 118, gx + 200, gy + 130], fill=(196, 160, 60))
    for k in range(18):
        d.line([(gx + 36 + k * 9, gy + 120), (gx + 36 + k * 9, gy + 129)], fill=(140, 110, 30), width=2)
    d.text((gx, gy + 142), "Gaming GPUs sold to crypto miners, 2017-18", font=font(FONT_R, 11), fill=mute)
    # right: figure
    x0 = 340
    d.text((x0, 34), "Proposed settlement", font=font(FONT_B, 17), fill=mute)
    d.text((x0, 58), "$290M", font=font(FONT_B, 62), fill=green)
    d.text((x0, 136), "Investor class action over", font=font(FONT_R, 14), fill=ink)
    d.text((x0, 156), "crypto mining sales", font=font(FONT_R, 14), fill=ink)
    d.text((x0, 184), "Needs court approval", font=font(FONT_B, 13), fill=(250, 204, 21))
    # case strip
    steps = [("2018", "stock -28.5%"), ("2021", "dismissed"), ("2023", "revived"), ("2026", "deal filed")]
    sx0, sx1, sy = 352, 604, 252
    d.line([(sx0, sy), (sx1, sy)], fill=(80, 90, 74), width=3)
    for i, (yr, t) in enumerate(steps):
        cx = sx0 + (sx1 - sx0) * i / (len(steps) - 1)
        d.ellipse([cx - 7, sy - 7, cx + 7, sy + 7], fill=green if i == len(steps) - 1 else (163, 176, 150))
        tw = d.textlength(yr, font=font(FONT_B, 13)); d.text((cx - tw / 2, sy - 30), yr, font=font(FONT_B, 13), fill=ink)
        tw = d.textlength(t, font=font(FONT_R, 10)); d.text((cx - tw / 2, sy + 14), t, font=font(FONT_R, 10), fill=mute)
    d.text((30, 326), "Sources: The Block; Kessler Topaz, Nov. 25, 2026 · logo: Wikimedia Commons · GPU: illustration", font=font(FONT_R, 10), fill=(120, 132, 110))
    return base, {"kind": "composite", "sources": [
        {"file": "Nvidia_logo.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Nvidia_logo.svg", "credit": "NVIDIA"},
        {"file": "Kessler Topaz, Nov. 25, 2026", "license": "Facts cited", "url": "https://www.ktmc.com/news/kessler-topaz-secures-290-million-settlement-for-nvidia-investors-following-victory-at-u-s-supreme-court", "credit": "Kessler Topaz"},
        {"file": "The Block, Nov. 25, 2026", "license": "Facts cited", "url": "https://www.theblock.co/news/regulation/2026-11-25-nvidia-290-million-settlement-crypto-mining-class-action-446709", "credit": "The Block"},
    ], "note": "Editorial composite; logo for identification only; the graphics card is a generic drawing, not an Nvidia product photo."}


def thumb_cbw_direct_deposit():
    """Deep-blue editorial illustration: a phone drawn by PlainBTC (not a Coinbase screenshot) showing the
    paycheck -> USDC on Base flow, with the official Coinbase icon and Circle USDC logo (Wikimedia Commons,
    identification only) and the limits from Coinbase Wallet's Nov. 25, 2026 launch post and help page."""
    cb = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/5/5c/Coinbase_Icon.png", CACHE/"coinbase-icon.png")).convert("RGBA")
    usdc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/4a/Circle_USDC_Logo.svg", CACHE/"circle-usdc-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(10, 40, 110), bottom=(6, 14, 38))
    d = Draw(base)
    ink, mute, cyan, blue = (235, 242, 255), (160, 180, 215), (34, 211, 238), (0, 82, 255)
    # phone
    px, py, pw, ph = 46, 22, 196, 318
    d.rounded_rectangle([px, py, px + pw, py + ph], radius=28, fill=(14, 20, 34), outline=(70, 90, 130), width=3)
    d.rounded_rectangle([px + 74, py + 10, px + 122, py + 18], radius=4, fill=(40, 50, 70))
    d.text((px + 20, py + 34), "Direct Deposit", font=font(FONT_B, 16), fill=ink)
    # paycheck card
    d.rounded_rectangle([px + 16, py + 66, px + pw - 16, py + 122], radius=12, fill=(30, 41, 59))
    d.ellipse([px + 26, py + 76, px + 62, py + 112], fill=(34, 197, 94))
    tw = d.textlength("$", font=font(FONT_B, 22)); d.text((px + 44 - tw / 2, py + 79), "$", font=font(FONT_B, 22), fill=WHITE)
    d.text((px + 72, py + 78), "Paycheck", font=font(FONT_B, 13), fill=ink)
    d.text((px + 72, py + 98), "U.S. dollars", font=font(FONT_R, 11), fill=mute)
    # arrow
    ax = px + pw / 2
    d.line([(ax, py + 130), (ax, py + 160)], fill=cyan, width=4)
    d.polygon([(ax - 9, py + 156), (ax + 9, py + 156), (ax, py + 170)], fill=cyan)
    d.text((ax + 14, py + 140), "1 to 1", font=font(FONT_B, 11), fill=cyan)
    # usdc card
    d.rounded_rectangle([px + 16, py + 176, px + pw - 16, py + 232], radius=12, fill=(30, 41, 59))
    paste_contain(base, usdc, (px + 22, py + 180, 46, 48), pad=2)
    d = Draw(base)
    d.text((px + 72, py + 188), "USDC", font=font(FONT_B, 13), fill=ink)
    d.text((px + 72, py + 208), "on Base", font=font(FONT_R, 11), fill=mute)
    d.rounded_rectangle([px + 16, py + 252, px + pw - 16, py + 284], radius=16, fill=cyan)
    tw = d.textlength("1 to 3 business days", font=font(FONT_B, 11))
    d.text((px + pw / 2 - tw / 2, py + 261), "1 to 3 business days", font=font(FONT_B, 11), fill=(8, 20, 40))
    # right column
    x0 = 286
    d.rounded_rectangle([x0, 28, x0 + 54, 82], radius=12, fill=WHITE)
    paste_contain(base, cb, (x0 + 4, 32, 46, 46), pad=2)
    d = Draw(base)
    d.text((x0 + 68, 32), "Coinbase Wallet", font=font(FONT_B, 22), fill=ink)
    d.text((x0 + 68, 62), "Direct deposit, Nov. 25, 2026", font=font(FONT_R, 12), fill=mute)
    rows = [("$3,000", "per deposit"), ("$10,000", "daily limit"), ("1", "virtual account per user")]
    for i, (big, small) in enumerate(rows):
        y = 110 + i * 66
        d.rounded_rectangle([x0, y, x0 + 6, y + 48], radius=3, fill=cyan)
        d.text((x0 + 18, y - 2), big, font=font(FONT_B, 30), fill=WHITE)
        bw = d.textlength(big, font=font(FONT_B, 30))
        d.text((x0 + 30 + bw, y + 14), small, font=font(FONT_R, 14), fill=mute)
    d.text((x0, 316), "Logos: Wikimedia Commons · phone: illustration", font=font(FONT_R, 10), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Coinbase_Icon.png", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:Coinbase_Icon.png", "credit": "Coinbase"},
        {"file": "Circle_USDC_Logo.svg", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:Circle_USDC_Logo.svg", "credit": "Circle/USDC"},
        {"file": "Coinbase Wallet on X, Nov. 25, 2026", "license": "Facts cited", "url": "https://x.com/CoinbaseWallet/status/2125605435097198999", "credit": "Coinbase Wallet"},
        {"file": "Coinbase Help: Direct deposit in Coinbase Wallet", "license": "Facts cited", "url": "https://help.coinbase.com/en/wallet/managing-account/receive-usd-wallet", "credit": "Coinbase"},
    ], "note": "Editorial composite; logos for identification only; the phone is a PlainBTC drawing, not a Coinbase app screenshot."}


def thumb_ezpz_hype():
    """Mint Hyperliquid board: official Hyperliquid wordmark (Wikimedia Commons, CC BY-SA 4.0), Kraken HYPEUSD
    daily closes Jan 28 - Nov 25, 2026, and the eight EZPZ coins from Dec. 1, 2026 (SEC prospectus supplement)."""
    hl = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/8/8f/Hyperliquid_Logo.png", CACHE/"hyperliquid-logo.png")).convert("RGBA")
    url = "https://api.kraken.com/0/public/OHLC?pair=HYPEUSD&interval=1440"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60, context=CTX) as r:
        rows = next(v for k, v in json.load(r)["result"].items() if k != "last")
    end = datetime(2026, 11, 26, tzinfo=timezone.utc)
    pts = [(datetime.fromtimestamp(r[0], tz=timezone.utc), float(r[4])) for r in rows]
    pts = [p for p in pts if p[0] < end]
    xs, closes = [p[0] for p in pts], [p[1] for p in pts]
    bg, deep, teal = "#dbfbf6", "#0b3b33", "#0f9f86"
    fig = plt.figure(figsize=(6.4, 3.6), dpi=100 * S); fig.patch.set_facecolor(bg)
    ax = fig.add_axes([0.07, 0.10, 0.50, 0.50]); ax.set_facecolor(bg)
    for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#7fbfb2")
    ax.tick_params(colors="#2f6b60", labelsize=6.5, length=0)
    ax.grid(True, axis="y", color="#b8eadf", linewidth=0.6)
    ax.plot(xs, closes, color=teal, linewidth=1.6)
    ax.fill_between(xs, closes, min(closes) * 0.9, color=teal, alpha=0.12)
    ax.set_ylim(min(closes) * 0.9, max(closes) * 1.08)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"${v:.0f}"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[3, 6, 9]))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    fig.text(0.07, 0.66, "HYPE/USD daily close on Kraken, 2026", color="#2f6b60", fontsize=7.5, va="center")
    fig.text(0.62, 0.84, "Joins Franklin's", color=deep, fontsize=12, fontweight="bold", va="center")
    fig.text(0.62, 0.77, "EZPZ crypto ETF", color=deep, fontsize=12, fontweight="bold", va="center")
    fig.text(0.62, 0.69, "on or about Dec. 1, 2026", color="#2f6b60", fontsize=9, va="center")
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100 * S, facecolor=bg); plt.close(fig); buf.seek(0)
    base = Image.open(buf).convert("RGB")
    paste_contain(base, hl, (30, 22, 300, 70), pad=2)
    d = Draw(base)
    coins = ["BTC", "ETH", "XRP", "SOL", "DOGE", "ADA", "XLM", "HYPE"]
    d.text((398, 152), "8 coins from Dec. 1", font=font(FONT_B, 13), fill=(11, 59, 51))
    for i, c in enumerate(coins):
        cx = 398 + (i % 2) * 104; cy = 178 + (i // 2) * 36
        new = c == "HYPE"
        d.rounded_rectangle([cx, cy, cx + 94, cy + 28], radius=13, fill=(15, 159, 134) if new else (255, 255, 255), outline=(15, 159, 134), width=1)
        t = c + (" new" if new else "")
        tw = d.textlength(t, font=font(FONT_B, 12))
        d.text((cx + 47 - tw / 2, cy + 7), t, font=font(FONT_B, 12), fill=WHITE if new else (11, 59, 51))
    d.text((398, 326), "Logo: Wikimedia Commons · data: Kraken, SEC", font=font(FONT_R, 9), fill=(47, 107, 96))
    return base, {"kind": "composite", "sources": [
        {"file": "Hyperliquid Logo.png", "license": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Hyperliquid_Logo.png", "credit": "Hyperliquid"},
        {"file": "Kraken OHLC HYPEUSD interval=1440", "license": "Kraken public API", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Daily HYPE/USD closes Jan 28 - Nov 25, 2026, from Kraken"},
        {"file": "Franklin Crypto Index ETF prospectus supplement, Nov. 25, 2026", "license": "Facts cited", "url": "https://www.sec.gov/Archives/edgar/data/2033807/000207184426001935/draftezpz424b3nov2026.htm", "credit": "Franklin Templeton / SEC EDGAR"},
    ], "note": "Editorial composite; logo for identification only; no endorsement by Hyperliquid or Franklin Templeton implied."}


def thumb_btc60_thanksgiving():
    """Warm autumn (Thanksgiving) board: Kraken BTC/USD hourly closes Nov 24-26, 2026 (frozen in chart-data.json)
    with the $60,000 line, the Nov. 25 intraday low and the 8 a.m. CT price, plus Farside's seven straight
    daily ETF outflows as mini bars. Bitcoin logo from Wikimedia Commons (public domain)."""
    data = json.loads((I18N / "bitcoin-back-above-60000-thanksgiving-etf-outflows-seventh-day-nov-2026" / "chart-data.json").read_text(encoding="utf-8"))
    hrs = data["hourly"]
    xs = [datetime.fromtimestamp(r[0], tz=timezone.utc) for r in hrs]
    closes = [r[1] for r in hrs]
    lo = min(hrs, key=lambda r: r[2])
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    bg, deep, rust, mute = "#fbf1e1", "#4a2511", "#c2410c", "#8a5a3c"
    fig = plt.figure(figsize=(6.4, 3.6), dpi=100 * S); fig.patch.set_facecolor(bg)
    ax = fig.add_axes([0.07, 0.12, 0.56, 0.56]); ax.set_facecolor(bg)
    for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#d6b48c")
    ax.tick_params(colors=mute, labelsize=6.5, length=0)
    ax.grid(True, axis="y", color="#efd9b8", linewidth=0.6)
    ax.plot(xs, closes, color=rust, linewidth=1.8)
    ax.fill_between(xs, closes, 56500, color="#f59e0b", alpha=0.16)
    ax.axhline(60000, color="#92400e", linestyle="--", linewidth=0.9)
    ax.text(xs[-14], 59700, "$60,000", color="#92400e", fontsize=6.5, fontweight="bold")
    lx = datetime.fromtimestamp(lo[0], tz=timezone.utc)
    ax.scatter([lx], [lo[2]], color="#7f1d1d", s=14 * S, zorder=3)
    ax.annotate(f"intraday low ${lo[2]:,.0f}", (lx, lo[2]), xytext=(6, -2), textcoords="offset points", color="#7f1d1d", fontsize=6.5, fontweight="bold", va="center")
    ax.set_ylim(56500, 62000)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"${v/1000:.0f}K"))
    ax.xaxis.set_major_locator(mdates.DayLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    fig.text(0.07, 0.85, "Back above $60K", color=deep, fontsize=15, fontweight="bold", va="center")
    fig.text(0.07, 0.765, "BTC/USD hourly closes on Kraken, Nov. 24 to 26", color=mute, fontsize=7.5, va="center")
    fig.text(0.70, 0.87, f"${closes[-1]:,.0f}", color=rust, fontsize=19, fontweight="bold", va="center")
    fig.text(0.70, 0.79, "Thanksgiving, 8 a.m. CT", color=mute, fontsize=7.5, va="center")
    # ETF outflow mini bars
    flows = data["etf_flows"][1:]
    bx = fig.add_axes([0.70, 0.17, 0.26, 0.40]); bx.set_facecolor(bg)
    bx.bar(range(len(flows)), [f[1] for f in flows], color=["#ef4444"] * (len(flows) - 1) + ["#991b1b"], width=0.7)
    bx.axhline(0, color=mute, linewidth=0.7)
    for s in ("top", "right", "left", "bottom"): bx.spines[s].set_visible(False)
    bx.set_xticks([]); bx.set_yticks([])
    fig.text(0.70, 0.63, "7 days of ETF outflows", color=deep, fontsize=8, fontweight="bold", va="center")
    fig.text(0.70, 0.12, "Nov. 25: -$453M (Farside)", color=mute, fontsize=7, va="center")
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100 * S, facecolor=bg); plt.close(fig); buf.seek(0)
    base = Image.open(buf).convert("RGB")
    paste_contain(base, btc, (566, 14, 58, 58), pad=2)
    return base, {"kind": "composite", "sources": [
        {"file": "Kraken OHLC XBTUSD interval=60 (frozen in chart-data.json)", "license": "Kraken public API", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Hourly BTC/USD closes Nov. 24 to Nov. 26, 2026, from Kraken"},
        {"file": "Farside Investors bitcoin ETF flows", "license": "Facts cited", "url": "https://farside.co.uk/btc/", "credit": "Daily net flows Nov. 17 to Nov. 25, 2026"},
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
    ]}


def thumb_flnk_filing():
    """Chainlink-blue board: official Chainlink logo (Wikimedia Commons, CC BY 4.0) on a white tile, a drawn
    'Form S-1' document with the FLNK ticker chip and key filing facts (SEC EDGAR, Nov. 25, 2026), and LINK/USD
    daily closes in 2026 from Kraken (frozen in chart-data.json). No Fidelity logo used."""
    link = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/2/22/Chainlink_logo_-_Blue.svg", CACHE/"chainlink-logo-blue.svg")).convert("RGBA")
    data = json.loads((I18N / "fidelity-files-spot-chainlink-etf-flnk-nov-2026" / "chart-data.json").read_text(encoding="utf-8"))
    xs = [datetime.fromtimestamp(r[0], tz=timezone.utc) for r in data["daily"]]
    ys = [r[1] for r in data["daily"]]
    bg = "#1a2b6b"
    fig = plt.figure(figsize=(6.4, 3.6), dpi=100 * S); fig.patch.set_facecolor(bg)
    ax = fig.add_axes([0.53, 0.19, 0.42, 0.29]); ax.set_facecolor(bg)
    for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#4f66b8")
    ax.tick_params(colors="#b9c6f2", labelsize=6, length=0)
    ax.plot(xs, ys, color="#7fa2ff", linewidth=1.4)
    ax.fill_between(xs, ys, min(ys) * 0.9, color="#7fa2ff", alpha=0.15)
    ax.set_ylim(min(ys) * 0.9, max(ys) * 1.05)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"${v:.0f}"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 4, 7, 10]))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    fig.text(0.53, 0.545, f"LINK ${ys[-1]:.2f} on Kraken, Nov. 26", color="#e6ecff", fontsize=8, fontweight="bold", va="center")
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100 * S, facecolor=bg); plt.close(fig); buf.seek(0)
    base = Image.open(buf).convert("RGB")
    d = Draw(base)
    # S-1 document illustration
    d.rounded_rectangle([30, 34, 300, 330], radius=10, fill=(250, 251, 255), outline=(200, 210, 240), width=2)
    d.polygon([(262, 34), (300, 72), (262, 72)], fill=(214, 222, 246))
    d.text((48, 52), "FORM S-1", font=font(FONT_B, 22), fill=(26, 43, 107))
    d.text((48, 82), "Filed with the SEC, Nov. 25, 2026", font=font(FONT_R, 11), fill=(90, 105, 150))
    d.text((48, 108), "Fidelity Chainlink Fund", font=font(FONT_B, 14), fill=(20, 30, 70))
    for i, w_ in enumerate([210, 180, 200, 150]):
        d.rounded_rectangle([48, 136 + i * 14, 48 + w_, 142 + i * 14], radius=3, fill=(222, 228, 245))
    d.rounded_rectangle([48, 200, 158, 236], radius=17, fill=(55, 91, 210))
    tw = d.textlength("FLNK", font=font(FONT_B, 20))
    d.text((103 - tw / 2, 206), "FLNK", font=font(FONT_B, 20), fill=(255, 255, 255))
    d.text((168, 210), "on Nasdaq", font=font(FONT_B, 14), fill=(26, 43, 107))
    facts = ["Holds LINK directly", "No staking", "Fee: not yet set"]
    for i, t in enumerate(facts):
        y = 250 + i * 24
        d.ellipse([50, y + 4, 60, y + 14], fill=(55, 91, 210))
        d.text((68, y), t, font=font(FONT_R, 13), fill=(30, 40, 80))
    # Chainlink logo tile
    d.rounded_rectangle([340, 34, 610, 150], radius=12, fill=(255, 255, 255))
    paste_contain(base, link, (350, 44, 250, 96), pad=6)
    d = Draw(base)
    d.text((340, 322), "Logo: Chainlink (Wikimedia Commons) · data: SEC, Kraken", font=font(FONT_R, 9), fill=(185, 198, 242))
    return base, {"kind": "composite", "sources": [
        {"file": "Chainlink logo - Blue.svg", "license": "CC BY 4.0", "url": "https://commons.wikimedia.org/wiki/File:Chainlink_logo_-_Blue.svg", "credit": "Chainlink Foundation"},
        {"file": "Fidelity Chainlink Fund Form S-1, Nov. 25, 2026", "license": "Facts cited", "url": "https://www.sec.gov/Archives/edgar/data/2166611/000119312526477751/d85304ds1.htm", "credit": "SEC EDGAR"},
        {"file": "Kraken OHLC LINKUSD interval=1440 (frozen in chart-data.json)", "license": "Kraken public API", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Daily LINK/USD closes Dec. 31, 2025 to Nov. 26, 2026, from Kraken"},
    ], "note": "Editorial composite; logo for identification only; no endorsement by Chainlink or Fidelity implied. S-1 drawing is a PlainBTC illustration, not a copy of the filing."}


def thumb_sbr_bill_house():
    """Capitol-style board: official seal of the U.S. House of Representatives (public domain, Wikimedia Commons)
    on a cream tile, a drawn legislative-path stepper for H.R. 8957 (Congress.gov actions, Nov. 24, 2026) and the
    20-year lock from the bill text. No price data."""
    seal = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/1/1a/Seal_of_the_United_States_House_of_Representatives.svg", CACHE/"us-house-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(18, 32, 74), bottom=(9, 16, 40))
    d = Draw(base)
    # faint stripes (flag-like) on the right
    for i in range(7):
        y = 20 + i * 22
        d.rectangle([380, y, 640, y + 10], fill=(24, 40, 88))
    # seal tile
    d.ellipse([28, 40, 208, 220], fill=(246, 241, 228))
    paste_contain(base, seal, (34, 46, 168, 168), pad=4)
    d = Draw(base)
    d.text((236, 52), "H.R. 8957", font=font(FONT_B, 34), fill=WHITE)
    d.text((238, 98), "Strategic Bitcoin Reserve bill", font=font(FONT_R, 16), fill=(203, 213, 225))
    d.rounded_rectangle([236, 132, 470, 196], radius=12, fill=(178, 34, 52))
    d.text((252, 140), "20-year lock", font=font(FONT_B, 26), fill=WHITE)
    d.text((253, 174), "no sales of reserve bitcoin", font=font(FONT_R, 12), fill=(255, 226, 230))
    # legislative path stepper
    steps = [("Introduced", "done"), ("Committee", "done"), ("House vote", "next"), ("Senate", "todo"), ("President", "todo")]
    x0, x1, y = 60, 580, 268
    d.line([(x0, y), (x1, y)], fill=(71, 85, 105), width=4)
    d.line([(x0, y), (x0 + (x1 - x0) * 0.5, y)], fill=ORANGE, width=4)
    for i, (lab, st) in enumerate(steps):
        cx = x0 + (x1 - x0) * i / (len(steps) - 1)
        if st == "done":
            d.ellipse([cx - 13, y - 13, cx + 13, y + 13], fill=ORANGE)
            d.line([(cx - 6, y), (cx - 1, y + 6), (cx + 7, y - 6)], fill=WHITE, width=3)
        elif st == "next":
            d.ellipse([cx - 14, y - 14, cx + 14, y + 14], fill=(18, 32, 74), outline=ORANGE, width=3)
            d.text((cx - 4, y - 10), "?", font=font(FONT_B, 16), fill=ORANGE)
        else:
            d.ellipse([cx - 11, y - 11, cx + 11, y + 11], fill=(51, 65, 85))
        tw = d.textlength(lab, font=font(FONT_B, 13))
        d.text((cx - tw / 2, y + 20), lab, font=font(FONT_B, 13), fill=WHITE if st != "todo" else (148, 163, 184))
    d.text((236, 210), "On the House calendar Nov. 24 · Congress ends Jan. 3", font=font(FONT_R, 11), fill=(203, 213, 225))
    d.text((28, 328), "Seal: U.S. House of Representatives (public domain) · data: Congress.gov", font=font(FONT_R, 9), fill=(148, 163, 184))
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_the_United_States_House_of_Representatives.svg", "license": "Public domain (U.S. government insignia)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_House_of_Representatives.svg", "credit": "U.S. House of Representatives"},
        {"file": "H.R. 8957 all actions, Congress.gov", "license": "Facts cited", "url": "https://www.congress.gov/bill/119th-congress/house-bill/8957/all-actions", "credit": "Congress.gov"},
    ], "note": "Editorial composite; seal for identification only; no endorsement implied. Stepper is a PlainBTC illustration of the bill's status."}


def thumb_braiins_hijack():
    """Braiins-purple board: Braiins wordmark cropped from Braiins' official share image (identification only) and a
    drawn diagram of the attack (miner -> forged route -> impostor pool, real pool cut off), with figures from the
    Braiins security alert of Nov. 25, 2026."""
    src = fetch("https://cdn.prod.website-files.com/5e5ee6f9b325a6509259421f/6a880fa23b9035b28d2b738c_og-image_braiins.jpg", CACHE/"braiins-og.jpg")
    mark = Image.open(src).convert("RGB").crop((300, 200, 900, 305))
    base = gradient_bg(top=(30, 16, 70), bottom=(8, 6, 20))
    d = Draw(base)
    d.rounded_rectangle([20, 22, 232, 70], radius=10, fill=(10, 8, 24))
    paste_contain(base, mark, (24, 24, 204, 44), pad=3)
    d = Draw(base)
    d.text((252, 30), "Up to 1.9 EH/s", font=font(FONT_B, 30), fill=ORANGE)
    d.text((254, 70), "hijacked in one episode, Nov. 20", font=font(FONT_R, 14), fill=(221, 214, 254))
    # diagram
    def box(x, y, w, h, title, sub, fill, outline, tcol=WHITE):
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, fill=fill, outline=outline, width=2)
        tw = d.textlength(title, font=font(FONT_B, 15))
        d.text((x + w / 2 - tw / 2, y + 12), title, font=font(FONT_B, 15), fill=tcol)
        sw = d.textlength(sub, font=font(FONT_R, 11))
        d.text((x + w / 2 - sw / 2, y + 34), sub, font=font(FONT_R, 11), fill=(196, 181, 253))
    box(28, 150, 150, 60, "1,000+ sites", "miners on Stratum V1", (40, 28, 90), (139, 92, 246))
    box(452, 112, 160, 60, "Real pool", "connection cut", (24, 24, 40), (100, 116, 139), (148, 163, 184))
    box(452, 222, 160, 60, "Impostor pool", "takes the rewards", (90, 20, 36), (248, 113, 113))
    # cut path to real pool (dashed gray with X)
    for i in range(10):
        xa = 182 + i * 27
        d.line([(xa, 168 - i * 2.4), (xa + 14, 168 - (i + 0.5) * 2.4)], fill=(100, 116, 139), width=3)
    d.line([(300, 128), (322, 150)], fill=(248, 113, 113), width=4); d.line([(322, 128), (300, 150)], fill=(248, 113, 113), width=4)
    # forged route to impostor
    d.line([(182, 194), (446, 250)], fill=(248, 113, 113), width=5)
    d.polygon([(446, 250), (430, 238), (426, 256)], fill=(248, 113, 113))
    d.rounded_rectangle([238, 230, 384, 256], radius=8, fill=(15, 10, 30), outline=(248, 113, 113), width=1)
    d.text((248, 236), "forged BGP route", font=font(FONT_B, 12), fill=(254, 202, 202))
    d.text((28, 300), "Fix: Stratum V2 or TLS that checks the pool's certificate", font=font(FONT_B, 13), fill=(134, 239, 172))
    d.text((28, 328), "Logo: Braiins · data: Braiins security alert, Nov. 25, 2026", font=font(FONT_R, 9), fill=(167, 139, 250))
    return base, {"kind": "composite", "sources": [
        {"file": "og-image_braiins.jpg (wordmark crop)", "license": "Logo", "url": "https://braiins.com/", "credit": "Braiins"},
        {"file": "Braiins security alert, Nov. 25, 2026", "license": "Facts cited", "url": "https://braiins.com/blog/bitcoin-hashrate-hijacking-unencrypted-stratum-v1", "credit": "Braiins"},
    ], "note": "Editorial composite; logo for identification only; no endorsement by Braiins implied. Diagram is a PlainBTC illustration."}


def thumb_novatech_judgment():
    """Courtroom-navy board: Great Seal of the State of New York (public domain, Wikimedia Commons) beside the figures
    from the New York Supreme Court order and judgment filed Nov. 24, 2026 and the Attorney General's Nov. 25 release,
    plus a drawn group-chat bubble illustrating how affinity scams spread. No outlet photos."""
    seal = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/c/ca/Seal_of_New_York.svg", CACHE/"ny-state-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(17, 24, 64), bottom=(6, 9, 26))
    d = Draw(base)
    ink, mute, gold, mint, red = (241, 245, 249), (165, 180, 252), (252, 211, 77), (94, 234, 212), (248, 113, 113)
    paste_contain(base, seal, (24, 30, 160, 160), pad=2)
    d = Draw(base)
    # drawn group-chat bubble
    bx, by = 30, 214
    d.rounded_rectangle([bx, by, bx + 150, by + 92], radius=14, fill=(30, 41, 59), outline=(100, 116, 139), width=2)
    d.polygon([(bx + 20, by + 92), (bx + 36, by + 92), (bx + 18, by + 108)], fill=(30, 41, 59))
    d.text((bx + 12, by + 10), "Group chat", font=font(FONT_B, 11), fill=mute)
    d.text((bx + 12, by + 30), "\"Steady high", font=font(FONT_B, 13), fill=ink)
    d.text((bx + 12, by + 48), "returns, invite", font=font(FONT_B, 13), fill=ink)
    d.text((bx + 12, by + 66), "your family!\"", font=font(FONT_B, 13), fill=ink)
    d.line([(bx + 118, by + 40), (bx + 142, by + 64)], fill=red, width=4); d.line([(bx + 142, by + 40), (bx + 118, by + 64)], fill=red, width=4)
    x0 = 206
    d.text((x0, 32), "NovaTech crypto Ponzi judgment", font=font(FONT_B, 18), fill=ink)
    d.text((x0, 58), "New York Supreme Court, filed Nov. 24, 2026", font=font(FONT_R, 12), fill=mute)
    d.text((x0, 80), "$1.37B", font=font(FONT_B, 60), fill=gold)
    bw = d.textlength("$1.37B", font=font(FONT_B, 60)) + 12
    d.text((x0 + bw, 98), "ordered", font=font(FONT_B, 20), fill=ink)
    d.text((x0 + bw, 126), "from the founders", font=font(FONT_R, 13), fill=mute)
    rows = [("$1.13B", "disgorgement", gold), ("$232M", "interest at 9% a year", gold), ("~$6M", "secured so far from 4 promoters", mint)]
    for i, (big, small, col) in enumerate(rows):
        y = 172 + i * 46
        d.rounded_rectangle([x0, y, x0 + 5, y + 36], radius=2, fill=col)
        d.text((x0 + 14, y + 4), big, font=font(FONT_B, 22), fill=col)
        d.text((x0 + 112, y + 11), small, font=font(FONT_R, 13), fill=ink)
    d.text((x0, 324), "Sources: NY court judgment; NY Attorney General · seal: public domain", font=font(FONT_R, 10), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_New_York.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_New_York.svg", "credit": "State of New York"},
        {"file": "Order and judgment, People v. Nova Tech Ltd et al., Nov. 24, 2026", "license": "Facts cited", "url": "https://ag.ny.gov/sites/default/files/decisions/new-york-v-nova-tech-ltd-et-al-order-and-judgement-2026.pdf", "credit": "New York Supreme Court"},
        {"file": "NY Attorney General release, Nov. 25, 2026", "license": "Facts cited", "url": "https://ag.ny.gov/press-release/2026/attorney-general-james-wins-13-billion-judgment-against-crypto-scammers-who", "credit": "Office of the New York Attorney General"},
        {"file": "group chat illustration", "license": "PlainBTC original", "url": "", "credit": "PlainBTC"},
    ], "note": "Editorial composite; seal for identification only; no endorsement by the State of New York implied."}


def thumb_zodia_breach():
    """Zodia-green board: Zodia Custody white logo from zodia-custody.com (identification only) and three drawn
    incident cards (Zodia, Cryptio, Bithumb) with facts from Zodia's statement, crypto.news and CoinDesk, Nov. 25-26, 2026."""
    logo = Image.open(fetch("https://zodia-custody.com/wp-content/themes/zodia/images/logo-white.svg", CACHE/"zodia-logo-white.svg")).convert("RGBA")
    base = gradient_bg(top=(6, 52, 48), bottom=(4, 16, 22))
    d = Draw(base)
    ink, mute, mint, amber, red = (236, 253, 245), (153, 211, 196), (110, 231, 183), (252, 211, 77), (248, 113, 113)
    paste_contain(base, logo, (24, 20, 150, 68), pad=2)
    d = Draw(base)
    d.text((196, 28), "Client contact data accessed", font=font(FONT_B, 19), fill=ink)
    d.text((196, 56), "No unauthorized transactions, Zodia says", font=font(FONT_R, 13), fill=mint)
    cards = [
        ("Zodia Custody", ["Nov. 23: probing,", "B2B API offline", "Names + emails seen"], (96, 165, 250), "No funds moved"),
        ("Cryptio", ["AI-assisted break-in", "Tried to move crypto", "with stored keys"], amber, "Attempts failed"),
        ("Bithumb", ["October leak bigger:", "passport numbers,", "bank details"], red, "No crypto stolen"),
    ]
    for i, (name, lines, col, verdict) in enumerate(cards):
        x = 24 + i * 202
        d.rounded_rectangle([x, 104, x + 188, 262], radius=12, fill=(8, 30, 34), outline=col, width=2)
        d.text((x + 14, 116), name, font=font(FONT_B, 16), fill=col)
        for j, ln in enumerate(lines):
            d.text((x + 14, 146 + j * 22), ln, font=font(FONT_R, 13), fill=ink)
        d.text((x + 14, 230), verdict, font=font(FONT_B, 13), fill=mint)
    d.rounded_rectangle([24, 280, 616, 314], radius=10, fill=(69, 26, 3))
    d.text((38, 288), "Next risk: phishing. Never share passwords, 2FA codes or keys.", font=font(FONT_B, 13), fill=amber)
    d.text((24, 328), "Logo: Zodia Custody · facts: Zodia statement; crypto.news; CoinDesk, Nov. 25-26, 2026", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "logo-white.svg", "license": "Logo", "url": "https://zodia-custody.com/", "credit": "Zodia Custody"},
        {"file": "Zodia Custody statement, Nov. 26, 2026", "license": "Facts cited", "url": "https://zodia-custody.com/statement-on-recent-security-incident/", "credit": "Zodia Custody"},
        {"file": "crypto.news, Nov. 26, 2026", "license": "Facts cited", "url": "https://crypto.news/cryptio-ai-attack-attempted-crypto-transfers/", "credit": "crypto.news"},
        {"file": "CoinDesk, Nov. 25, 2026", "license": "Facts cited", "url": "https://www.coindesk.com/tech/2026/11/25/south-korean-crypto-exchange-bithumb-warns-of-phishing-after-deeper-october-breach-probe", "credit": "CoinDesk"},
    ], "note": "Editorial composite; logo for identification only; no endorsement by Zodia Custody implied. Cards are PlainBTC illustrations."}


def thumb_monero_kucoin():
    """Monero-orange board: Monero logo (Wikimedia Commons) and KuCoin logo (Wikimedia Commons), identification only,
    with a mini chart of Kraken XMR/USD daily closes Nov 1 to 26, 2026 and the KuCoin delisting date from KuCoin's notice."""
    monero = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/2/2d/Monero-Logo.svg", CACHE/"monero-logo.svg")).convert("RGBA")
    kucoin = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/3/39/KUCOIN.svg", CACHE/"kucoin-logo.svg")).convert("RGBA")
    url = "https://api.kraken.com/0/public/OHLC?pair=XMRUSD&interval=1440&since=1793404800"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60, context=CTX) as r:
        rows = next(v for k, v in json.load(r)["result"].items() if k != "last")
    start = datetime(2026, 11, 1, tzinfo=timezone.utc); end = datetime(2026, 11, 27, tzinfo=timezone.utc)
    pts = [(datetime.fromtimestamp(r[0], tz=timezone.utc), float(r[4])) for r in rows]
    pts = [p for p in pts if start <= p[0] < end]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    base = gradient_bg(top=(58, 24, 6), bottom=(18, 10, 6))
    d = Draw(base)
    xmr_or, ink, mute, kc = (255, 102, 0), (255, 247, 237), (253, 186, 116), (36, 174, 143)
    # logo tiles
    d.rounded_rectangle([22, 22, 222, 78], radius=12, fill=(255, 255, 255))
    paste_contain(base, monero, (22, 22, 200, 56), pad=8)
    d = Draw(base)
    d.rounded_rectangle([22, 90, 222, 140], radius=12, fill=(14, 22, 20), outline=kc, width=2)
    paste_contain(base, kucoin, (22, 90, 200, 50), pad=10)
    d = Draw(base)
    d.text((248, 24), "XMR trading ends on KuCoin", font=font(FONT_B, 21), fill=ink)
    d.text((248, 54), "Nov. 30, 08:00 UTC", font=font(FONT_B, 30), fill=xmr_or)
    d.text((248, 96), "Withdrawals open until Dec. 31, 08:00 UTC", font=font(FONT_R, 13), fill=mute)
    d.text((248, 116), "Deposits already closed", font=font(FONT_R, 13), fill=mute)
    # mini chart
    fig = plt.figure(figsize=(6.0, 1.6), dpi=100 * S); fig.patch.set_facecolor("#1a0e06")
    ax = fig.add_axes([0.08, 0.16, 0.9, 0.7]); ax.set_facecolor("#1a0e06")
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    for s in ("left", "bottom"): ax.spines[s].set_color("#7c4a20")
    ax.tick_params(colors="#fdba74", labelsize=6.5, length=0)
    ax.grid(True, axis="y", color="#4a2a12", linewidth=0.6)
    ax.plot(xs, ys, color="#ff6600", linewidth=2.2)
    ax.fill_between(xs, ys, min(ys) * 0.96, color="#ff6600", alpha=0.15)
    ax.scatter([xs[-1]], [ys[-1]], s=28, color="#f87171", zorder=5, edgecolors="white", linewidths=1)
    ax.set_ylim(min(ys) * 0.96, max(ys) * 1.04)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"${v:,.0f}"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.set_title("XMR daily close on Kraken, Nov. 1 to 26 (UTC)", color="#fed7aa", fontsize=7.5, loc="left", pad=4)
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100 * S, facecolor=fig.get_facecolor()); plt.close(fig); buf.seek(0)
    ch = Image.open(buf).convert("RGB")
    base.paste(ch, sz((20, 156)))
    d = Draw(base)
    d.text((24, 324), "Logos: Monero, KuCoin (Wikimedia Commons) · prices: Kraken · date: KuCoin notice, Nov. 26, 2026", font=font(FONT_R, 9), fill=(251, 146, 60))
    return base, {"kind": "composite", "sources": [
        {"file": "Monero-Logo.svg", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:Monero-Logo.svg", "credit": "The Monero Project"},
        {"file": "KUCOIN.svg", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:KUCOIN.svg", "credit": "KuCoin"},
        {"file": "Kraken OHLC XMRUSD interval=1440", "license": "Kraken public API", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Daily XMR/USD closes Nov 1 to 26, 2026, from Kraken"},
        {"file": "KuCoin Will Delist Monero (XMR) on 2026-11-30", "license": "Facts cited", "url": "https://www.kucoin.com/announcement/en-kucoin-will-delist-xmr-on-2026-11-30", "credit": "KuCoin"},
    ], "note": "Editorial composite; logos for identification only; no endorsement implied."}


def thumb_binance_restored():
    """Binance-black board: Binance logo (Wikimedia Commons, identification only) over a drawn four-step progress track
    (Oct. 29 hack to Nov. 26 full lift), dates and figures from Binance's Nov. 26 update, CoinDesk and Exchange.news."""
    binance = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/e/e8/Binance_Logo.svg", CACHE/"binance-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(30, 32, 38), bottom=(11, 14, 17))
    d = Draw(base)
    yel, ink, mute, green, red = (240, 185, 11), (234, 236, 239), (132, 142, 156), (14, 203, 129), (246, 70, 93)
    paste_contain(base, binance, (22, 20, 64, 56), pad=2)
    d = Draw(base)
    d.text((96, 34), "BINANCE", font=font(FONT_B, 24), fill=yel)
    d.text((26, 92), "Withdrawals fully restored", font=font(FONT_B, 32), fill=ink)
    d.text((28, 136), "Suspension from the October hack lifted, Binance says", font=font(FONT_R, 15), fill=mute)
    steps = [("Oct. 29", "Hack: ~$6.3B", red), ("Nov. 1", "Restart begins", yel), ("Nov. 14", "87 networks", yel), ("Nov. 26", "Fully lifted", green)]
    x0, x1, y = 70, 570, 222
    d.rounded_rectangle([x0, y - 5, x1, y + 5], radius=5, fill=(43, 49, 57))
    d.rounded_rectangle([x0, y - 5, x1, y + 5], radius=5, fill=yel)
    for i, (dt_, lab, col) in enumerate(steps):
        cx = x0 + i * (x1 - x0) / 3
        d.ellipse([cx - 14, y - 14, cx + 14, y + 14], fill=col, outline=(11, 14, 17), width=3)
        if i == 3:
            d.line([(cx - 7, y), (cx - 2, y + 6), (cx + 8, y - 6)], fill=(11, 14, 17), width=3)
        tw = d.textlength(dt_, font=font(FONT_B, 15))
        d.text((cx - tw / 2, y - 44), dt_, font=font(FONT_B, 15), fill=ink)
        lw = d.textlength(lab, font=font(FONT_R, 13))
        d.text((cx - lw / 2, y + 24), lab, font=font(FONT_R, 13), fill=col if i in (0, 3) else mute)
    d.rounded_rectangle([26, 276, 614, 312], radius=10, fill=(24, 26, 32), outline=(71, 77, 87), width=1)
    d.text((40, 286), "A few networks still paused for maintenance, which Binance says is unrelated", font=font(FONT_R, 12), fill=ink)
    d.text((26, 324), "Logo: Binance (Wikimedia Commons) · sources: Binance, CoinDesk, Exchange.news", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Binance_Logo.svg", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:Binance_Logo.svg", "credit": "Binance"},
        {"file": "Service Recovery Update: Withdrawals Recovery Work Complete (2026-11-26)", "license": "Facts cited", "url": "https://www.binance.com/en/support/announcement/detail/95c463396a034f1ab3994814225e6d69", "credit": "Binance"},
        {"file": "CoinDesk, Nov. 27, 2026", "license": "Facts cited", "url": "https://www.coindesk.com/markets/2026/11/27/binance-says-its-withdrawal-suspension-is-over-four-weeks-after-a-usd6-3-billion-hack", "credit": "CoinDesk"},
        {"file": "progress track illustration", "license": "PlainBTC original", "url": "", "credit": "PlainBTC"},
    ], "note": "Editorial composite; logo for identification only; no endorsement by Binance implied."}



def thumb_halogen_etf():
    """Malaysia board: flag of Malaysia (Wikimedia Commons, public domain) and Bursa Malaysia logo (Wikimedia Commons,
    identification only), the two trading counters from Halogen's website and a drawn five-step track to the Dec. 2 listing
    with dates from the Halogen Shariah Bitcoin ETF prospectus (Nov. 27, 2026)."""
    flag = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/6/66/Flag_of_Malaysia.svg", CACHE/"flag-malaysia.svg")).convert("RGBA")
    bursa = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/2/27/Bursa_Malaysia_logo.svg", CACHE/"bursa-malaysia-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(1, 33, 105), bottom=(4, 12, 40))
    d = Draw(base)
    yel, ink, mute, green, sky = (255, 204, 0), (241, 245, 249), (165, 180, 252), (52, 211, 153), (96, 165, 250)
    paste_contain(base, flag, (22, 22, 120, 62), pad=0)
    d = Draw(base)
    d.rounded_rectangle([22, 96, 142, 140], radius=10, fill=(255, 255, 255))
    paste_contain(base, bursa, (22, 96, 120, 44), pad=6)
    d = Draw(base)
    d.text((168, 22), "Halogen Shariah Bitcoin ETF", font=font(FONT_B, 22), fill=ink)
    d.text((168, 54), "Listing Dec. 2", font=font(FONT_B, 40), fill=yel)
    d.text((168, 106), "At least 95% in physical spot bitcoin", font=font(FONT_R, 14), fill=mute)
    d.text((168, 126), "Units from US$1.00 · fee up to 0.60% a year", font=font(FONT_R, 14), fill=mute)
    # two counters
    for i, (tk, cur) in enumerate((("BTCETF-MYR", "ringgit"), ("BTCETF-USD", "U.S. dollar"))):
        x = 26 + i * 298
        d.rounded_rectangle([x, 166, x + 286, 210], radius=10, fill=(10, 24, 70), outline=yel, width=2)
        d.text((x + 14, 176), tk, font=font(FONT_B, 20), fill=yel)
        tw = d.textlength(cur, font=font(FONT_R, 13))
        d.text((x + 272 - tw, 182), cur, font=font(FONT_R, 13), fill=mute)
    steps = [("Oct. 26", "SC approval", sky), ("Nov. 16", "Bursa approval", sky), ("Nov. 27", "Prospectus", yel), ("Nov. 30", "Subscription", yel), ("Dec. 2", "Listing", green)]
    x0, x1, y = 62, 578, 262
    d.rounded_rectangle([x0, y - 4, x1, y + 4], radius=4, fill=(51, 65, 120))
    for i, (dt_, lab, col) in enumerate(steps):
        cx = x0 + i * (x1 - x0) / 4
        d.ellipse([cx - 10, y - 10, cx + 10, y + 10], fill=col, outline=(4, 12, 40), width=3)
        tw = d.textlength(dt_, font=font(FONT_B, 13))
        d.text((cx - tw / 2, y - 34), dt_, font=font(FONT_B, 13), fill=ink)
        lw = d.textlength(lab, font=font(FONT_R, 12))
        d.text((cx - lw / 2, y + 18), lab, font=font(FONT_R, 12), fill=col if i == 4 else mute)
    d.text((24, 324), "Flag: Wikimedia Commons (public domain) · logo: Bursa Malaysia (Wikimedia Commons) · dates: prospectus, Nov. 27, 2026", font=font(FONT_R, 9), fill=(147, 160, 220))
    return base, {"kind": "composite", "sources": [
        {"file": "Flag_of_Malaysia.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Flag_of_Malaysia.svg", "credit": "Wikimedia Commons"},
        {"file": "Bursa_Malaysia_logo.svg", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:Bursa_Malaysia_logo.svg", "credit": "Bursa Malaysia"},
        {"file": "Halogen Shariah Bitcoin ETF prospectus (Nov. 27, 2026)", "license": "Facts cited", "url": "https://www.sc.com.my/api/documentms/download.ashx?id=30814a4c-8089-4105-b07b-1d36963c4017", "credit": "Halogen Capital / Securities Commission Malaysia"},
        {"file": "halogen.my (BTCETF-MYR, BTCETF-USD)", "license": "Facts cited", "url": "https://halogen.my/", "credit": "Halogen Capital"},
    ], "note": "Editorial composite; logo for identification only; no endorsement by Bursa Malaysia or Halogen implied."}


def thumb_bbit_six():
    """Swiss-red board: flag of Switzerland (Wikimedia Commons, public domain) and SIX Swiss Exchange logo (Wikimedia Commons,
    identification only), key fund facts from BIT/SIX (Nov. 26, 2026) and a mini chart of Kraken BTC/USD daily closes
    from FINMA approval (Oct. 20) to listing (Nov. 26), frozen in chart-data.json."""
    flag = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/f/f3/Flag_of_Switzerland.svg", CACHE/"flag-switzerland.svg")).convert("RGBA")
    six = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/0/01/SIX_Swiss_Exchange_logo.svg", CACHE/"six-swiss-exchange-logo.svg")).convert("RGBA")
    data = json.loads((I18N / "switzerland-first-spot-bitcoin-etf-bbit-six-350-btc-nov-2026" / "chart-data.json").read_text(encoding="utf-8"))
    xs = [datetime.fromtimestamp(r[0], tz=timezone.utc) for r in data["daily"]]
    ys = [r[1] for r in data["daily"]]
    base = gradient_bg(top=(120, 10, 18), bottom=(28, 6, 10))
    d = Draw(base)
    ink, mute, gold = (255, 245, 245), (252, 165, 165), (247, 147, 26)
    paste_contain(base, flag, (22, 22, 64, 64), pad=0)
    d = Draw(base)
    d.rounded_rectangle([98, 22, 238, 86], radius=10, fill=(255, 255, 255))
    paste_contain(base, six, (98, 22, 140, 64), pad=8)
    d = Draw(base)
    d.text((260, 22), "BBIT · Switzerland's first", font=font(FONT_B, 18), fill=ink)
    d.text((260, 44), "spot bitcoin ETF", font=font(FONT_B, 18), fill=ink)
    d.text((260, 70), "Trading on SIX since Nov. 26", font=font(FONT_R, 13), fill=mute)
    tiles = [("350 BTC", "at launch"), ("0.19%", "target fee a year"), ("CHF + USD", "trading lines")]
    for i, (big, small) in enumerate(tiles):
        x = 22 + i * 202
        d.rounded_rectangle([x, 102, x + 190, 160], radius=10, fill=(60, 8, 14), outline=(220, 38, 38), width=2)
        d.text((x + 12, 108), big, font=font(FONT_B, 24), fill=gold if i == 0 else ink)
        d.text((x + 12, 140), small, font=font(FONT_R, 12), fill=mute)
    fig = plt.figure(figsize=(6.0, 1.5), dpi=100 * S); fig.patch.set_facecolor("#1f070b")
    ax = fig.add_axes([0.1, 0.16, 0.88, 0.68]); ax.set_facecolor("#1f070b")
    for s_ in ("top", "right"): ax.spines[s_].set_visible(False)
    for s_ in ("left", "bottom"): ax.spines[s_].set_color("#7f1d1d")
    ax.tick_params(colors="#fca5a5", labelsize=6.5, length=0)
    ax.grid(True, axis="y", color="#4c0f16", linewidth=0.6)
    ax.plot(xs, ys, color="#f7931a", linewidth=2.2)
    ax.fill_between(xs, ys, min(ys) * 0.96, color="#f7931a", alpha=0.15)
    ax.scatter([xs[0], xs[-1]], [ys[0], ys[-1]], s=26, color=["#ffffff", "#f87171"], zorder=5, edgecolors="white", linewidths=1)
    ax.set_ylim(min(ys) * 0.96, max(ys) * 1.05)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"${v/1000:,.0f}k"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.set_title("BTC daily close on Kraken, FINMA approval (Oct. 20) to listing (Nov. 26), UTC", color="#fecaca", fontsize=7.5, loc="left", pad=4)
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100 * S, facecolor=fig.get_facecolor()); plt.close(fig); buf.seek(0)
    base.paste(Image.open(buf).convert("RGB"), sz((20, 172)))
    d = Draw(base)
    d.text((24, 324), "Flag: Wikimedia Commons (public domain) · logo: SIX (Wikimedia Commons) · facts: BIT, SIX · prices: Kraken", font=font(FONT_R, 9), fill=(252, 165, 165))
    return base, {"kind": "composite", "sources": [
        {"file": "Flag_of_Switzerland.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Flag_of_Switzerland.svg", "credit": "Wikimedia Commons"},
        {"file": "SIX_Swiss_Exchange_logo.svg", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:SIX_Swiss_Exchange_logo.svg", "credit": "SIX Group"},
        {"file": "BIT AM lists Switzerland's first spot Bitcoin ETF on SIX (Nov. 26, 2026)", "license": "Facts cited", "url": "https://www.bit.com/pressroom/six-listing", "credit": "BIT"},
        {"file": "Kraken OHLC XBTUSD interval=1440", "license": "Kraken public API", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Daily BTC/USD closes Oct 20 to Nov 26, 2026, from Kraken"},
    ], "note": "Editorial composite; logo for identification only; no endorsement by SIX or BIT implied."}


def thumb_btc_slip_stocks_rally():
    """Light 'market screen' board: Kraken BTC/USD hourly closes for Nov. 27, 2026 (UTC, frozen in chart-data.json)
    with the U.S. open (14:30 UTC) marked and the day's Kraken high/low, next to tiles with Bloomberg's S&P 500 gain,
    CoinGlass/CoinMarketCap liquidations and CoinDesk's November drop. Bitcoin logo from Wikimedia Commons (public domain)."""
    data = json.loads((I18N / "bitcoin-slips-below-60000-as-stocks-rally-november-down-20-percent-nov-2026" / "chart-data.json").read_text(encoding="utf-8"))
    day0 = datetime(2026, 11, 27, tzinfo=timezone.utc).timestamp()
    hrs = [r for r in data["hourly"] if r[0] >= day0]
    xs = [datetime.fromtimestamp(r[0], tz=timezone.utc) for r in hrs]
    closes = [r[1] for r in hrs]
    hi = max(hrs, key=lambda r: r[3]); lo = min(hrs, key=lambda r: r[2])
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    bg, ink, mute, red, green = "#eef2f7", "#0f172a", "#64748b", "#dc2626", "#059669"
    fig = plt.figure(figsize=(6.4, 3.6), dpi=100 * S); fig.patch.set_facecolor(bg)
    ax = fig.add_axes([0.08, 0.13, 0.55, 0.58]); ax.set_facecolor("#ffffff")
    for s_ in ("top", "right"): ax.spines[s_].set_visible(False)
    for s_ in ("left", "bottom"): ax.spines[s_].set_color("#cbd5e1")
    ax.tick_params(colors=mute, labelsize=6.5, length=0)
    ax.grid(True, axis="y", color="#e2e8f0", linewidth=0.6)
    opn = datetime(2026, 11, 27, 14, 30, tzinfo=timezone.utc)
    pre = [(x, c) for x, c in zip(xs, closes) if x <= opn]
    post = [(xs[len(pre) - 1], closes[len(pre) - 1])] + [(x, c) for x, c in zip(xs, closes) if x > opn]
    ax.plot([p[0] for p in pre], [p[1] for p in pre], color="#f7931a", linewidth=2.0)
    ax.plot([p[0] for p in post], [p[1] for p in post], color=red, linewidth=2.0)
    ax.axvline(opn, color=ink, linestyle=":", linewidth=0.9)
    ax.text(opn, 62250, " U.S. open", color=ink, fontsize=6.5, fontweight="bold", va="bottom")
    ax.axhline(60000, color="#94a3b8", linestyle="--", linewidth=0.8)
    ax.text(xs[0], 60060, "$60,000", color=mute, fontsize=6, va="bottom")
    hx = datetime.fromtimestamp(hi[0], tz=timezone.utc); lx = datetime.fromtimestamp(lo[0], tz=timezone.utc)
    ax.scatter([hx], [hi[3]], color=green, s=12 * S, zorder=3)
    ax.annotate(f"high ${hi[3]:,.0f}", (hx, hi[3]), xytext=(-4, 5), textcoords="offset points", color=green, fontsize=6.3, fontweight="bold", ha="right")
    ax.scatter([lx], [lo[2]], color=red, s=12 * S, zorder=3)
    ax.annotate(f"low ${lo[2]:,.0f}", (lx, lo[2]), xytext=(6, -1), textcoords="offset points", color=red, fontsize=6.3, fontweight="bold", va="center")
    ax.set_ylim(58300, 62700)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"${v/1000:.1f}K"))
    ax.xaxis.set_major_locator(mdates.HourLocator(byhour=[0, 6, 12, 18]))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    fig.text(0.18, 0.88, "Stocks up, bitcoin down", color=ink, fontsize=15, fontweight="bold", va="center")
    fig.text(0.18, 0.80, "BTC/USD hourly closes on Kraken, Nov. 27, 2026 (UTC)", color=mute, fontsize=7.5, va="center")
    tiles = [("S&P 500", "+1.6%", green, "Friday (Bloomberg)"),
             ("BTC longs liquidated", "$100M+", red, "morning (CoinGlass)"),
             ("BTC in November", "about -20%", red, "CoinDesk data")]
    for i, (lab, big, col, src) in enumerate(tiles):
        y = 0.72 - i * 0.215
        fig.patches.append(matplotlib.patches.FancyBboxPatch((0.68, y - 0.16), 0.29, 0.18, boxstyle="round,pad=0.004,rounding_size=0.015",
                           transform=fig.transFigure, facecolor="#ffffff", edgecolor="#cbd5e1", linewidth=0.8))
        fig.text(0.70, y - 0.005, lab, color=mute, fontsize=6.8, va="center")
        fig.text(0.70, y - 0.075, big, color=col, fontsize=13, fontweight="bold", va="center")
        fig.text(0.70, y - 0.135, src, color=mute, fontsize=5.8, va="center")
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100 * S, facecolor=bg); plt.close(fig); buf.seek(0)
    base = Image.open(buf).convert("RGB")
    paste_contain(base, btc, (46, 14, 60, 60), pad=2)
    return base, {"kind": "composite", "sources": [
        {"file": "Kraken OHLC XBTUSD interval=60 (frozen in chart-data.json)", "license": "Kraken public API", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Hourly BTC/USD closes, high and low, Nov. 27, 2026, from Kraken"},
        {"file": "Bloomberg: Bitcoin bucks Wall Street rally (S&P 500 +1.6%)", "license": "Facts cited", "url": "https://www.bloomberg.com/news/articles/2026-11-27/bitcoin-bounces-as-optimism-returns-to-markets-after-holiday", "credit": "Bloomberg"},
        {"file": "CoinMarketCap: Crypto news today, Nov. 27, 2026 (CoinGlass liquidations)", "license": "Facts cited", "url": "https://coinmarketcap.com/academy/article/crypto-news-today-nov-27-2026", "credit": "CoinMarketCap / CoinGlass"},
        {"file": "CoinDesk: bitcoin down around 20% in November", "license": "Facts cited", "url": "https://www.coindesk.com/markets/2026/11/27/bitcoin-on-course-to-end-seven-week-losing-streak-while-trailing-stock-rebound", "credit": "CoinDesk"},
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
    ]}


def thumb_open_brl():
    """Brazil green/gold board: flag of Brazil (Wikimedia Commons, public domain) and the B3 logo (Wikimedia Commons, CC0,
    identification only), a drawn 'R$1 -> 1 Open BRL' token diagram and the seven participants as text chips
    (no bank logos). Facts: B3 press release and Valor Econômico, Nov. 27, 2026."""
    flag = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/0/05/Flag_of_Brazil.svg", CACHE/"flag-brazil.svg")).convert("RGBA")
    b3 = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/2/25/B3_logo.svg", CACHE/"b3-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(0, 92, 52), bottom=(0, 38, 26))
    ink, mute, gold, blue = (255, 255, 255), (187, 247, 208), (254, 221, 0), (0, 39, 118)
    paste_contain(base, flag, (22, 22, 92, 64), pad=0)
    d = Draw(base)
    d.rounded_rectangle([126, 22, 236, 86], radius=10, fill=(255, 255, 255))
    paste_contain(base, b3, (126, 22, 110, 64), pad=10)
    d = Draw(base)
    d.text((256, 24), "Open BRL", font=font(FONT_B, 26), fill=gold)
    d.text((256, 58), "A shared stablecoin for Brazil's banks", font=font(FONT_R, 13), fill=mute)
    # token diagram: R$1 note -> coin
    d.rounded_rectangle([30, 112, 186, 196], radius=10, fill=(22, 101, 52), outline=(134, 239, 172), width=2)
    d.text((50, 124), "R$1", font=font(FONT_B, 34), fill=ink)
    d.text((50, 168), "deposited", font=font(FONT_R, 13), fill=mute)
    d.polygon([(204, 144), (240, 144), (240, 132), (262, 154), (240, 176), (240, 164), (204, 164)], fill=gold)
    d.ellipse([276, 104, 376, 204], fill=gold, outline=(255, 255, 255), width=3)
    d.ellipse([288, 116, 364, 192], outline=blue, width=3)
    for txt, yy, fs in (("1", 122, 30), ("Open BRL", 162, 11)):
        tw = d.textlength(txt, font=font(FONT_B, fs))
        d.text((326 - tw / 2, yy), txt, font=font(FONT_B, fs), fill=blue)
    d.text((396, 116), "Issued by Banco B3", font=font(FONT_B, 14), fill=ink)
    d.text((396, 138), "1 real held in reserve", font=font(FONT_R, 13), fill=mute)
    d.text((396, 156), "per token, redeemable", font=font(FONT_R, 13), fill=mute)
    d.rounded_rectangle([396, 178, 552, 204], radius=8, fill=gold)
    d.text((406, 182), "Planned: Q1 2027", font=font(FONT_B, 13), fill=blue)
    names = ["B3", "Bradesco", "BTG Pactual", "Itaú Unibanco", "Safra", "Santander", "XP"]
    x, y = 30, 232
    for n in names:
        tw = d.textlength(n, font=font(FONT_B, 13))
        if x + tw + 24 > 610: x, y = 30, y + 36
        d.rounded_rectangle([x, y, x + tw + 22, y + 28], radius=14, fill=(255, 255, 255) if n == "B3" else (6, 78, 45), outline=(134, 239, 172), width=1)
        d.text((x + 11, y + 6), n, font=font(FONT_B, 13), fill=blue if n == "B3" else ink)
        x += tw + 32
    d.text((24, 330), "Flag: Wikimedia Commons (public domain) · B3 logo: Wikimedia Commons (CC0) · facts: B3, Valor Econômico, Nov. 27, 2026", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Flag_of_Brazil.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Flag_of_Brazil.svg", "credit": "Wikimedia Commons"},
        {"file": "B3_logo.svg", "license": "CC0", "url": "https://commons.wikimedia.org/wiki/File:B3_logo.svg", "credit": "B3"},
        {"file": "B3 press release: Bolsa e seis instituições financeiras se unem para criar stablecoin em reais (Nov. 27, 2026)", "license": "Facts cited", "url": "https://www.b3.com.br/pt_br/noticias/bolsa-e-seis-instituicoes-financeiras-se-unem-para-criar-stablecoin-em-reais.htm", "credit": "B3"},
        {"file": "Valor International: B3 and banks team up to launch real-backed stablecoin", "license": "Facts cited", "url": "https://valorinternational.globo.com/markets/news/2026/11/27/b3-and-banks-team-up-to-launch-real-backed-stablecoin.ghtml", "credit": "Valor Econômico"},
    ], "note": "Editorial composite; logo for identification only; no endorsement by B3 or the participating banks implied."}


def thumb_binance_bhutan():
    """Maroon and saffron board: Binance logo (Wikimedia Commons, identification only) and the flag of Bhutan
    (Wikimedia Commons, public domain) above a drawn four-step licensing path: in-principle approval (done),
    conditions, full license, operations. Facts: Binance announcement, Nov. 28, 2026."""
    binance = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/e/e8/Binance_Logo.svg", CACHE/"binance-logo.svg")).convert("RGBA")
    flag = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/9/91/Flag_of_Bhutan.svg", CACHE/"flag-of-bhutan.svg")).convert("RGBA")
    base = gradient_bg(top=(92, 22, 30), bottom=(34, 8, 14))
    d = Draw(base)
    saf, ink, mute, green, grey = (255, 196, 37), (255, 244, 232), (242, 190, 170), (74, 222, 128), (150, 110, 110)
    paste_contain(base, binance, (24, 20, 44, 40), pad=2)
    d = Draw(base)
    d.text((78, 28), "BINANCE · BHUTAN", font=font(FONT_B, 20), fill=saf)
    d.text((26, 76), "Gelephu Central Bank gives", font=font(FONT_B, 22), fill=ink)
    d.text((26, 106), "in-principle approval for an Asia hub", font=font(FONT_B, 22), fill=ink)
    # flag with thin frame
    d.rounded_rectangle([498, 22, 616, 102], radius=6, fill=(255, 255, 255))
    paste_contain(base, flag, (500, 24, 114, 76), pad=0)
    d = Draw(base)
    # four-step path
    steps = [("In-principle", "approval", True), ("Meet the", "conditions", False), ("Full", "license", False), ("Operations", "start", False)]
    xs = [80, 240, 400, 560]
    y = 200
    d.line([(xs[0], y), (xs[-1], y)], fill=(110, 50, 58), width=6)
    d.line([(xs[0], y), (xs[0] + 80, y)], fill=green, width=6)
    for i, (a, b_, done) in enumerate(steps):
        x = xs[i]
        if done:
            d.ellipse([x - 22, y - 22, x + 22, y + 22], fill=green)
            d.line([(x - 10, y + 1), (x - 3, y + 9), (x + 11, y - 8)], fill=(20, 60, 30), width=5)
        else:
            d.ellipse([x - 20, y - 20, x + 20, y + 20], fill=(52, 14, 20), outline=grey, width=3)
            tw = d.textlength(str(i + 1), font=font(FONT_B, 18)); d.text((x - tw / 2, y - 11), str(i + 1), font=font(FONT_B, 18), fill=mute)
        col = green if done else mute
        for j, t in enumerate((a, b_)):
            tw = d.textlength(t, font=font(FONT_B if done else FONT_R, 15))
            d.text((x - tw / 2, y + 32 + j * 20), t, font=font(FONT_B if done else FONT_R, 15), fill=col)
    d.text((xs[0] - 40, y - 54), "DONE NOV. 28", font=font(FONT_B, 12), fill=green)
    d.text((xs[1] - 30, y - 54), "STILL AHEAD, NO DATES GIVEN", font=font(FONT_B, 12), fill=mute)
    d.rounded_rectangle([26, 292, 614, 320], radius=9, fill=(52, 14, 20), outline=(130, 60, 66), width=1)
    d.text((38, 299), "Not a full license yet · plus a non-binding USDT payments deal with DK Bank and Tether", font=font(FONT_R, 11), fill=ink)
    d.text((26, 332), "Logo: Binance (Wikimedia Commons) · flag of Bhutan (Wikimedia Commons, public domain) · source: Binance", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Binance_Logo.svg", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:Binance_Logo.svg", "credit": "Binance"},
        {"file": "Flag_of_Bhutan.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Flag_of_Bhutan.svg", "credit": "Wikimedia Commons"},
        {"file": "Binance Secures In-Principle Approval in Gelephu Mindfulness City (2026-11-28)", "license": "Facts cited", "url": "https://www.prnewswire.com/news-releases/binance-secures-in-principle-approval-in-gelephu-mindfulness-city-plans-asia-hub-in-bhutan-302952037.html", "credit": "Binance"},
    ], "note": "Editorial composite; logo for identification only; no endorsement by Binance or the Gelephu Central Bank implied."}


def thumb_safu_usdc_swap():
    """Binance-black board: Binance logo (Wikimedia Commons, identification only), Bitcoin logo and Circle USDC logo
    (Wikimedia Commons) in a drawn two-way swap diagram: 7,500 BTC out of SAFU, 500 million USDC in.
    Facts: Binance SAFU update, Nov. 28, 2026; on-chain transfer per mempool.space (block 977,920, 09:33 UTC)."""
    binance = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/e/e8/Binance_Logo.svg", CACHE/"binance-logo.svg")).convert("RGBA")
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    usdc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/4a/Circle_USDC_Logo.svg", CACHE/"circle-usdc-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(24, 26, 32), bottom=(8, 10, 14))
    d = Draw(base)
    yel, ink, mute, blue, btcor = (240, 185, 11), (234, 236, 239), (132, 142, 156), (39, 117, 202), (247, 147, 26)
    paste_contain(base, binance, (22, 18, 48, 44), pad=2)
    d = Draw(base)
    d.text((80, 26), "BINANCE · SAFU", font=font(FONT_B, 20), fill=yel)
    d.text((26, 74), "Emergency fund swaps bitcoin for stablecoins", font=font(FONT_B, 20), fill=ink)
    # central SAFU vault
    d.rounded_rectangle([250, 128, 390, 268], radius=18, fill=(30, 33, 40), outline=yel, width=3)
    d.ellipse([290, 150, 350, 210], outline=yel, width=4)
    d.line([(320, 160), (320, 200)], fill=yel, width=3); d.line([(300, 180), (340, 180)], fill=yel, width=3)
    tw = d.textlength("SAFU", font=font(FONT_B, 20)); d.text((320 - tw / 2, 226), "SAFU", font=font(FONT_B, 20), fill=ink)
    # left: BTC leaving (arrow from vault to left)
    paste_contain(base, btc, (36, 140, 84, 84), pad=0)
    d = Draw(base)
    d.polygon([(240, 176), (150, 176), (150, 164), (128, 184), (150, 204), (150, 192), (240, 192)], fill=btcor)
    d.text((30, 236), "7,500 BTC out", font=font(FONT_B, 20), fill=btcor)
    d.text((30, 262), "to Binance treasury", font=font(FONT_R, 12), fill=mute)
    # right: USDC arriving (arrow from right into vault)
    paste_contain(base, usdc, (520, 140, 84, 84), pad=0)
    d = Draw(base)
    d.polygon([(510, 176), (420, 176), (420, 164), (398, 184), (420, 204), (420, 192), (510, 192)], fill=blue)
    d.text((440, 236), "500M USDC in", font=font(FONT_B, 20), fill=(96, 165, 250))
    d.text((440, 262), "from Binance treasury", font=font(FONT_R, 12), fill=mute)
    d.rounded_rectangle([26, 290, 614, 318], radius=9, fill=(24, 26, 32), outline=(71, 77, 87), width=1)
    d.text((38, 297), "BTC sent on-chain Nov. 28, 09:33 UTC · Binance: \"not a sale\", meets a regulatory requirement", font=font(FONT_R, 11), fill=ink)
    d.text((26, 330), "Logos: Binance, Bitcoin, Circle USDC (Wikimedia Commons) · sources: Binance, mempool.space", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Binance_Logo.svg", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:Binance_Logo.svg", "credit": "Binance"},
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Wikimedia Commons"},
        {"file": "Circle_USDC_Logo.svg", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:Circle_USDC_Logo.svg", "credit": "Circle"},
        {"file": "SAFU Update: Adjusting Fund Holdings (2026-11-28)", "license": "Facts cited", "url": "https://www.binance.com/en/support/announcement/detail/33056fdf133147dd9bcae473ad6623cc", "credit": "Binance"},
        {"file": "tx bb88f23e...afb08, block 977,920", "license": "Facts cited", "url": "https://mempool.space/tx/bb88f23e8eeab3c5fefe8a2b069ef54628a979baffd65a2ae2d0006418bafb08", "credit": "mempool.space"},
    ], "note": "Editorial composite; logos for identification only; no endorsement by Binance or Circle implied."}


def thumb_wlfi_crash():
    """Red/black crash board: drawn WLFI hourly price line from Kraken WLFI/USD closes Nov. 26 to 28, 2026 (frozen in
    i18n/content/<slug>/chart-data.json), Ethereum logo (Wikimedia Commons) beside the ether-sale chip, and a USD1 chip.
    No WLFI logo (none on Commons); facts from CoinDesk, EmberCN and Kraken."""
    slug = "wlfi-token-plunges-50-percent-record-low-eth-sale-usd1-depeg-nov-2026"
    eth = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/0/05/Ethereum_logo_2014.svg", CACHE/"ethereum-logo-2014.svg")).convert("RGBA")
    data = json.loads((ROOT/"i18n"/"content"/slug/"chart-data.json").read_text(encoding="utf-8"))["hourly"]
    xs = [datetime.fromtimestamp(r[0], tz=timezone.utc) for r in data]; ys = [r[1] for r in data]
    base = gradient_bg(top=(46, 10, 14), bottom=(10, 6, 8))
    d = Draw(base)
    red, ink, mute, gold = (248, 113, 113), (254, 242, 242), (252, 165, 165), (212, 175, 55)
    d.text((24, 20), "WLFI", font=font(FONT_B, 40), fill=gold)
    d.text((140, 24), "World Liberty Financial token", font=font(FONT_R, 15), fill=mute)
    d.text((140, 46), "record low, about -50% in a day", font=font(FONT_B, 17), fill=ink)
    fig = plt.figure(figsize=(4.2, 2.3), dpi=100 * S); fig.patch.set_facecolor("#14080a")
    ax = fig.add_axes([0.16, 0.14, 0.81, 0.76]); ax.set_facecolor("#14080a")
    for s_ in ("top", "right"): ax.spines[s_].set_visible(False)
    for s_ in ("left", "bottom"): ax.spines[s_].set_color("#5b1d22")
    ax.tick_params(colors="#fca5a5", labelsize=6.5, length=0)
    ax.grid(True, axis="y", color="#3b1417", linewidth=0.6)
    ax.plot(xs, ys, color="#f87171", linewidth=2.2)
    ax.fill_between(xs, ys, min(ys) * 0.9, color="#f87171", alpha=0.15)
    ax.set_ylim(min(ys) * 0.9, max(ys) * 1.05)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"${v:.3f}"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.xaxis.set_major_locator(mdates.DayLocator())
    ax.set_title("WLFI hourly close on Kraken, Nov. 26 to 28 (UTC)", color="#fecaca", fontsize=7.5, loc="left", pad=4)
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=100 * S, facecolor=fig.get_facecolor()); plt.close(fig); buf.seek(0)
    base.paste(Image.open(buf).convert("RGB"), sz((14, 86)))
    d = Draw(base)
    # right column chips
    d.rounded_rectangle([440, 96, 618, 188], radius=12, fill=(36, 14, 18), outline=red, width=2)
    paste_contain(base, eth, (446, 104, 40, 40), pad=0)
    d = Draw(base)
    d.text((492, 106), "~12,000 ETH", font=font(FONT_B, 16), fill=ink)
    d.text((492, 128), "sold for ~$20M", font=font(FONT_R, 12), fill=mute)
    d.text((452, 156), "by a project-linked wallet", font=font(FONT_R, 11), fill=mute)
    d.rounded_rectangle([440, 200, 618, 292], radius=12, fill=(36, 14, 18), outline=gold, width=2)
    d.text((454, 210), "USD1 stablecoin", font=font(FONT_B, 14), fill=gold)
    d.text((454, 234), "$0.94", font=font(FONT_B, 28), fill=ink)
    d.text((454, 270), "brief low, then near $1", font=font(FONT_R, 11), fill=mute)
    d.text((24, 330), "Prices: Kraken WLFI/USD · ether sale: EmberCN, Lookonchain · USD1 low: TradingView via CoinDesk · logo: Ethereum (Wikimedia Commons)", font=font(FONT_R, 8), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Kraken OHLC WLFIUSD interval=60", "license": "Kraken public API", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Hourly WLFI/USD closes Nov 26 to 28, 2026, from Kraken (frozen in chart-data.json)"},
        {"file": "Ethereum_logo_2014.svg", "license": "CC BY 3.0", "url": "https://commons.wikimedia.org/wiki/File:Ethereum_logo_2014.svg", "credit": "Ethereum Foundation"},
        {"file": "CoinDesk, Nov. 28, 2026", "license": "Facts cited", "url": "https://www.coindesk.com/markets/2026/11/28/trump-linked-crypto-token-wlfi-plunges-over-50", "credit": "CoinDesk"},
    ], "note": "Editorial composite; no endorsement implied."}


def thumb_etf578_whales():
    """Deep-teal 'tug of war' board: left, U.S. spot bitcoin ETF net outflow Nov. 2-27, 2026 (-$5.78B, Farside daily
    Total column frozen in chart-data.json) with a strip of the 19 daily bars; right, CryptoQuant's whale cohort
    (1k-10k BTC addresses) adding 121,117 BTC Sept. 30 to Nov. 21. Bitcoin logo (Wikimedia, public domain)."""
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-wiki.svg")).convert("RGBA")
    data = json.loads((I18N / "bitcoin-etfs-record-5-78-billion-november-outflows-whales-add-121000-btc-nov-2026" / "chart-data.json").read_text(encoding="utf-8"))
    vals = [v for _, v in data["nov_days"]]; assert len(vals) == 19 and round(sum(vals), 1) == -5780.1
    base = gradient_bg(top=(7, 62, 70), bottom=(3, 22, 30))
    d = Draw(base)
    ink, mute, red, teal = (236, 253, 250), (153, 204, 200), (248, 113, 113), (45, 212, 191)
    paste_contain(base, btc, (22, 16, 40, 40), pad=1)
    d = Draw(base)
    d.text((70, 22), "Bitcoin in November 2026", font=font(FONT_B, 19), fill=ink)
    d.text((70, 46), "Two groups of big buyers, opposite moves", font=font(FONT_R, 12), fill=mute)
    # left card: ETFs
    d.rounded_rectangle([20, 76, 308, 300], radius=16, fill=(60, 16, 22))
    d.text((38, 92), "SPOT BITCOIN ETFs", font=font(FONT_B, 13), fill=(252, 165, 165))
    d.text((36, 114), "-$5.78B", font=font(FONT_B, 46), fill=(255, 255, 255))
    d.text((38, 170), "net outflow, Nov. 2-27 (record)", font=font(FONT_R, 12), fill=(254, 202, 202))
    # mini daily bars
    bx, by, bw, gap, scale = 38, 196, 11, 2.6, 80 / 669.2
    for i, v in enumerate(vals):
        x = bx + i * (bw + gap)
        if v >= 0:
            d.rectangle([x, by - max(2, v * scale), x + bw, by], fill=(74, 222, 128))
        else:
            d.rectangle([x, by, x + bw, by + max(2, -v * scale)], fill=red if i < 18 else (220, 38, 38))
    d.line([(bx - 4, by), (bx + 19 * (bw + gap), by)], fill=(254, 202, 202), width=1)
    d.text((38, 282), "Daily flows · Farside Investors", font=font(FONT_R, 10), fill=(254, 202, 202))
    # right card: whales
    d.rounded_rectangle([332, 76, 620, 300], radius=16, fill=(6, 78, 72))
    d.text((350, 92), "WHALE ADDRESSES", font=font(FONT_B, 13), fill=teal)
    d.text((348, 114), "+121,117", font=font(FONT_B, 42), fill=(255, 255, 255))
    d.text((350, 166), "BTC added, Sept. 30 to Nov. 21", font=font(FONT_R, 12), fill=(204, 251, 241))
    # balance bar: 2.83M -> 2.95M BTC
    d.text((350, 194), "Balance of 1,000-10,000 BTC addresses", font=font(FONT_R, 11), fill=(204, 251, 241))
    for k, (lab, v) in enumerate((("Sept. 30", 2825937), ("Nov. 21", 2947054))):
        y = 214 + k * 34
        wpx = 150 * v / 2947054
        d.rounded_rectangle([350, y, 350 + wpx, y + 14], radius=4, fill=(20, 184, 166) if k else (94, 160, 152))
        d.text((350, y + 16), lab, font=font(FONT_R, 10), fill=(204, 251, 241))
        d.text((350 + wpx + 8, y), f"{v/1e6:.2f}M", font=font(FONT_B, 12), fill=(255, 255, 255))
    d.text((350, 282), "CryptoQuant · price fell 29.5%", font=font(FONT_R, 10), fill=(204, 251, 241))
    # vs badge
    d.ellipse([302, 170, 338, 206], fill=(3, 22, 30), outline=(153, 204, 200), width=2)
    tw = d.textlength("vs", font=font(FONT_B, 13)); d.text((320 - tw / 2, 179), "vs", font=font(FONT_B, 13), fill=ink)
    d.text((22, 314), "Logo: Bitcoin (Wikimedia Commons) · data: Farside Investors, CryptoQuant via crypto.news", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "Farside Investors Bitcoin ETF Flow - All Data", "license": "Public data, cited", "url": "https://farside.co.uk/bitcoin-etf-flow-all-data/", "credit": "Daily U.S. spot bitcoin ETF net flows, Nov. 2-27, 2026 (read Nov. 28, 2026)"},
        {"file": "CryptoQuant Q4 whale report (2026-11-27)", "license": "Facts cited", "url": "https://crypto.news/bitcoin-whale-addresses-add-121117-btc-q4-2026/", "credit": "CryptoQuant via crypto.news"},
    ]}


def thumb_woori_bnb_pilot():
    """Indigo corridor map: flags of Brazil and Hong Kong (Wikimedia Commons, public domain) with BNB-yellow arrows to
    the flag of South Korea (public domain) and the Woori Bank logo (Wikimedia Commons, public domain), BNB logo
    (Wikimedia Commons, identification only) on the route. Facts: BNB Chain post on X, Nov. 28, 2026."""
    br = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/0/05/Flag_of_Brazil.svg", CACHE/"flag-of-brazil.svg")).convert("RGBA")
    hk = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/5/5b/Flag_of_Hong_Kong.svg", CACHE/"flag-of-hong-kong.svg")).convert("RGBA")
    kr = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/0/09/Flag_of_South_Korea.svg", CACHE/"flag-of-south-korea.svg")).convert("RGBA")
    woori = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/e/e7/Logo_of_Woori_Bank.svg", CACHE/"logo-woori-bank.svg")).convert("RGBA")
    bnb = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/1/1c/BNB%2C_native_cryptocurrency_for_the_Binance_Smart_Chain.svg", CACHE/"bnb-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(36, 30, 92), bottom=(14, 12, 44))
    d = Draw(base)
    ink, mute, yel = (238, 236, 255), (178, 172, 230), (240, 185, 11)
    d.text((24, 20), "PLANNED STABLECOIN PAYMENT PILOT", font=font(FONT_B, 14), fill=yel)
    d.text((24, 42), "Two corridors into South Korea", font=font(FONT_B, 21), fill=ink)
    # left flag cards
    cards = [(br, "Brazil", 92), (hk, "Hong Kong", 206)]
    for im, name, y in cards:
        d.rounded_rectangle([24, y, 164, y + 86], radius=10, fill=(255, 255, 255))
        paste_contain(base, im, (30, y + 6, 128, 56), pad=0)
        d = Draw(base)
        tw = d.textlength(name, font=font(FONT_B, 13)); d.text((94 - tw / 2, y + 64), name, font=font(FONT_B, 13), fill=(30, 27, 75))
    # Korea card
    d.rounded_rectangle([452, 112, 616, 300], radius=12, fill=(255, 255, 255))
    paste_contain(base, kr, (462, 120, 144, 96), pad=0)
    paste_contain(base, woori, (462, 222, 144, 40), pad=2)
    d = Draw(base)
    tw = d.textlength("South Korea", font=font(FONT_B, 13)); d.text((534 - tw / 2, 270), "South Korea", font=font(FONT_B, 13), fill=(30, 27, 75))
    # arrows from both flags into the BNB node, then to Korea
    nx, ny = 318, 206
    for y in (135, 249):
        d.line([(166, y), (nx - 26, ny)], fill=yel, width=5)
    d.line([(nx + 26, ny), (444, ny)], fill=yel, width=6)
    d.polygon([(450, ny), (434, ny - 11), (434, ny + 11)], fill=yel)
    d.ellipse([nx - 30, ny - 30, nx + 30, ny + 30], fill=(14, 12, 44), outline=yel, width=3)
    paste_contain(base, bnb, (nx - 26, ny - 26, 52, 52), pad=2)
    d = Draw(base)
    for t, yy, f in (("BNB Chain", ny + 36, font(FONT_B, 13)), ("+ BPN network", ny + 54, font(FONT_R, 11))):
        tw = d.textlength(t, font=f); d.text((nx - tw / 2, yy), t, font=f, fill=ink if f.size > 21 else mute)
    d.rounded_rectangle([196, 104, 420, 150], radius=9, fill=(24, 20, 66), outline=(90, 84, 160), width=1)
    d.text((208, 112), "No start date, token or", font=font(FONT_R, 12), fill=ink)
    d.text((208, 129), "approval announced yet", font=font(FONT_R, 12), fill=ink)
    d.text((24, 316), "Flags: Wikimedia Commons (public domain) · logos: Woori Bank, BNB (Wikimedia Commons) · source: BNB Chain, Nov. 28", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Flag_of_Brazil.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Flag_of_Brazil.svg", "credit": "Wikimedia Commons"},
        {"file": "Flag_of_Hong_Kong.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Flag_of_Hong_Kong.svg", "credit": "Wikimedia Commons"},
        {"file": "Flag_of_South_Korea.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Flag_of_South_Korea.svg", "credit": "Wikimedia Commons"},
        {"file": "Logo_of_Woori_Bank.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Logo_of_Woori_Bank.svg", "credit": "Woori Bank"},
        {"file": "BNB, native cryptocurrency for the Binance Smart Chain.svg", "license": "CC BY-SA 4.0 (logo)", "url": "https://commons.wikimedia.org/wiki/File:BNB,_native_cryptocurrency_for_the_Binance_Smart_Chain.svg", "credit": "Binance"},
        {"file": "BNB Chain post on X (2026-11-28)", "license": "Facts cited", "url": "https://x.com/BNBCHAIN/status/2126647329029537889", "credit": "BNB Chain"},
    ], "note": "Editorial composite; logos for identification only; no endorsement by BNB Chain, Woori Bank or BPN implied."}


def thumb_ios_update_warning():
    """Light 'Software Update' board: a drawn iPhone settings screen listing Apple's Nov. 9, 2026 releases
    (iOS 27.2.1, 26.7.3, 18.7.12, from Apple's security releases page) next to two warning chips: Telegram (logo from
    Wikimedia Commons, public domain) for Durov's Nov. 27 alert and BNB (Wikimedia Commons, identification only) for
    CZ's Nov. 28 iOS 18.4 to 18.7 warning; exploit kit ranges from Google Threat Intelligence Group. No Apple logo."""
    tg = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/8/82/Telegram_logo.svg", CACHE/"telegram-logo.svg")).convert("RGBA")
    bnb = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/1/1c/BNB%2C_native_cryptocurrency_for_the_Binance_Smart_Chain.svg", CACHE/"bnb-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(226, 236, 248), bottom=(200, 214, 232))
    d = Draw(base)
    ink, mute, blue, red, green = (15, 23, 42), (71, 85, 105), (37, 99, 235), (220, 38, 38), (22, 163, 74)
    # phone
    d.rounded_rectangle([34, 22, 244, 340], radius=30, fill=(17, 24, 39))
    d.rounded_rectangle([44, 32, 234, 330], radius=22, fill=(248, 250, 252))
    d.rounded_rectangle([112, 40, 166, 50], radius=5, fill=(17, 24, 39))
    d.text((58, 62), "Software Update", font=font(FONT_B, 15), fill=ink)
    d.text((58, 84), "Apple releases, Nov. 9, 2026", font=font(FONT_R, 9), fill=mute)
    rows = [("iOS 27.2.1", "iPhone 11 and later"), ("iOS 26.7.3", "iPhone 11 and later"), ("iOS 18.7.12", "iPhone XS, XS Max, XR")]
    for i, (v, dev) in enumerate(rows):
        y = 106 + i * 56
        d.rounded_rectangle([54, y, 224, y + 48], radius=9, fill=(255, 255, 255), outline=(203, 213, 225), width=1)
        d.ellipse([62, y + 15, 80, y + 33], fill=green)
        d.line([(66, y + 24), (70, y + 29), (77, y + 19)], fill=(255, 255, 255), width=2)
        d.text((88, y + 8), v, font=font(FONT_B, 14), fill=ink)
        d.text((88, y + 28), dev, font=font(FONT_R, 9), fill=mute)
    d.rounded_rectangle([60, 284, 218, 312], radius=14, fill=blue)
    tw = d.textlength("Update now", font=font(FONT_B, 12)); d.text((139 - tw / 2, 291), "Update now", font=font(FONT_B, 12), fill=(255, 255, 255))
    # headline
    d.text((272, 26), "OLD iOS + CRYPTO WALLETS", font=font(FONT_B, 13), fill=red)
    d.text((272, 46), "Update your iPhone", font=font(FONT_B, 24), fill=ink)
    # warning chips
    chips = [(tg, "Telegram warns users", "on older iOS (Durov, Nov. 27)"),
             (bnb, "Binance-linked apps warn", "iOS 18.4 to 18.7 (CZ, Nov. 28)")]
    for i, (logo, t1, t2) in enumerate(chips):
        y = 88 + i * 66
        d.rounded_rectangle([272, y, 616, y + 56], radius=12, fill=(255, 255, 255), outline=(203, 213, 225), width=1)
        paste_contain(base, logo, (282, y + 8, 40, 40), pad=0)
        d = Draw(base)
        d.text((334, y + 10), t1, font=font(FONT_B, 14), fill=ink)
        d.text((334, y + 31), t2, font=font(FONT_R, 11), fill=mute)
    # exploit kit ranges
    d.rounded_rectangle([272, 226, 616, 318], radius=12, fill=(254, 242, 242), outline=(252, 165, 165), width=1)
    d.text((286, 236), "Known exploit kits target old versions", font=font(FONT_B, 12), fill=red)
    d.text((286, 260), "Coruna: iOS 13.0 to 17.2.1", font=font(FONT_R, 12), fill=ink)
    d.text((286, 280), "DarkSword: iOS 18.4 to 18.7", font=font(FONT_R, 12), fill=ink)
    d.text((286, 300), "Source: Google Threat Intelligence Group", font=font(FONT_R, 9), fill=mute)
    d.text((272, 330), "Logos: Telegram, BNB (Wikimedia Commons), for identification only", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Telegram_logo.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Telegram_logo.svg", "credit": "Telegram"},
        {"file": "BNB, native cryptocurrency for the Binance Smart Chain.svg", "license": "CC BY-SA 4.0 (logo)", "url": "https://commons.wikimedia.org/wiki/File:BNB,_native_cryptocurrency_for_the_Binance_Smart_Chain.svg", "credit": "Binance"},
        {"file": "Apple security releases", "license": "Facts cited", "url": "https://support.apple.com/en-us/100100", "credit": "Apple"},
        {"file": "Google Threat Intelligence Group: Coruna and DarkSword", "license": "Facts cited", "url": "https://cloud.google.com/blog/topics/threat-intelligence/darksword-ios-exploit-chain/", "credit": "Google Threat Intelligence Group"},
        {"file": "Durov and CZ posts on X (Nov. 27 and 28, 2026)", "license": "Facts cited", "url": "https://x.com/cz_binance/status/2126567714625880064", "credit": "Pavel Durov, Changpeng Zhao"},
    ], "note": "Editorial composite; drawn phone screen, no Apple logo; logos for identification only; no endorsement implied."}


def thumb_btc_held_at_loss():
    """'Underwater' board: Kraken BTC/USD daily closes Sept. 30 to Nov. 29, 2026 (frozen in chart-data.json) above a
    waterline, and a split bar of bitcoin supply in profit (9M) vs at a loss (11.1M) per CryptoQuant contributor
    Darkfost (Nov. 28). Bitcoin logo from Wikimedia Commons (public domain)."""
    slug = "bitcoin-held-at-a-loss-record-11-1-million-btc-near-59000-nov-2026"
    data = json.loads((I18N / slug / "chart-data.json").read_text(encoding="utf-8"))
    rows = data["daily"]; assert rows[-1][1] == 59665.3
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(8, 47, 73), bottom=(3, 18, 33))
    d = Draw(base)
    ink, mute, red, green, orange, water = (236, 246, 255), (148, 190, 214), (248, 113, 113), (74, 222, 128), (247, 147, 26), (14, 116, 144)
    paste_contain(base, btc, (22, 16, 40, 40), pad=1)
    d = Draw(base)
    d.text((72, 18), "Record bitcoin held at a loss", font=font(FONT_B, 20), fill=ink)
    d.text((72, 44), "BTC/USD daily closes on Kraken, Sept. 30 to Nov. 29, 2026", font=font(FONT_R, 11), fill=mute)
    # sparkline
    x0, x1, yt, yb = 30, 610, 72, 196
    lo, hi = 55000, 88000
    pts = []
    for i, r in enumerate(rows):
        x = x0 + (x1 - x0) * i / (len(rows) - 1)
        y = yb - (r[1] - lo) / (hi - lo) * (yb - yt)
        pts.append((x, y))
    wl = yb - (60000 - lo) / (hi - lo) * (yb - yt)
    d.rectangle([x0, wl, x1, yb + 4], fill=(12, 74, 110))
    d.line([(x0, wl), (x1, wl)], fill=(56, 189, 248), width=2)
    d.text((x0 + 4, wl - 15), "$60,000", font=font(FONT_B, 10), fill=(125, 211, 252))
    d.line(pts, fill=orange, width=3)
    lx, ly = pts[-1]
    d.ellipse([lx - 4, ly - 4, lx + 4, ly + 4], fill=orange)
    d.text((lx - 92, ly + 8), "$59,665 Sun.", font=font(FONT_B, 11), fill=orange)
    d.text((pts[0][0] + 2, pts[0][1] + 6), "$83,565", font=font(FONT_B, 10), fill=ink)
    # split bar
    d.text((30, 214), "BITCOIN SUPPLY", font=font(FONT_B, 12), fill=mute)
    bx0, bx1, by0, by1 = 30, 610, 234, 282
    tot = 20.1; split = bx0 + (bx1 - bx0) * 9.0 / tot
    d.rounded_rectangle([bx0, by0, split, by1], radius=8, fill=(22, 101, 52))
    d.rounded_rectangle([split + 3, by0, bx1, by1], radius=8, fill=(153, 27, 27))
    d.text((bx0 + 12, by0 + 6), "9M BTC", font=font(FONT_B, 18), fill=(220, 252, 231))
    d.text((bx0 + 12, by0 + 30), "in profit", font=font(FONT_R, 10), fill=(187, 247, 208))
    d.text((split + 16, by0 + 6), "11.1M BTC", font=font(FONT_B, 18), fill=(254, 226, 226))
    d.text((split + 16, by0 + 30), "at a loss: more than any time in 2022", font=font(FONT_R, 10), fill=(254, 202, 202))
    d.text((30, 296), "Data: Darkfost (CryptoQuant contributor), Nov. 28, 2026; count includes dormant and lost coins", font=font(FONT_R, 9), fill=mute)
    d.text((30, 312), "Prices: Kraken public OHLC data · Bitcoin logo: Wikimedia Commons (public domain)", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Kraken OHLC XBTUSD interval=1440 (frozen in chart-data.json)", "license": "Kraken public API", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Daily BTC/USD closes, Sept. 30 to Nov. 29, 2026, from Kraken"},
        {"file": "Darkfost post on X (2026-11-28)", "license": "Facts cited", "url": "https://x.com/Darkfost_Coc/status/2126675379209318535", "credit": "Darkfost / CryptoQuant"},
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
    ]}


def thumb_tmtg_note_deadline():
    """Calendar page for the Nov. 30, 2026 put date beside horizontal bars of Trump Media's cash and short-term
    investments ($393M, Sept. 30; SEC Form 425 earnings-call transcript), notes that can be put for cash ($883.5M;
    Trump Media release, Nov. 17) and 15,649 BTC valued at $60,610 (Kraken ticker, Nov. 29, 2026 19:10 UTC).
    Bitcoin logo from Wikimedia Commons (public domain). No Trump Media or Truth Social logo."""
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(54, 20, 28), bottom=(18, 10, 16))
    d = Draw(base)
    ink, mute, red, blue, orange = (255, 241, 242), (214, 178, 186), (248, 113, 113), (96, 165, 250), (247, 147, 26)
    # calendar page
    d.rounded_rectangle([28, 40, 208, 262], radius=16, fill=(255, 255, 255))
    d.rounded_rectangle([28, 40, 208, 96], radius=16, fill=(220, 38, 38))
    d.rectangle([28, 80, 208, 96], fill=(220, 38, 38))
    for x in (70, 166):
        d.rounded_rectangle([x - 5, 30, x + 5, 54], radius=4, fill=(68, 64, 60))
    for t, y, f, c in (("NOV 2026", 58, font(FONT_B, 18), (255, 255, 255)),
                       ("30", 110, font(FONT_B, 84), (24, 24, 27)),
                       ("MONDAY", 214, font(FONT_B, 15), (82, 82, 91))):
        tw = d.textlength(t, font=f); d.text((118 - tw / 2, y), t, font=f, fill=c)
    d.text((28, 278), "Noteholders can demand", font=font(FONT_R, 12), fill=mute)
    d.text((28, 296), "cash at face value", font=font(FONT_R, 12), fill=mute)
    # header
    d.text((240, 26), "TRUMP MEDIA CONVERTIBLE NOTES", font=font(FONT_B, 13), fill=red)
    d.text((240, 46), "Cash vs. notes vs. bitcoin", font=font(FONT_B, 22), fill=ink)
    rows = [("Cash + short-term investments", "Sept. 30", 393.0, blue, None),
            ("Notes that can be put for cash", "Nov. 30", 883.5, red, None),
            ("15,649 BTC at $60,610", "Kraken, Nov. 29", round(15649 * 60610 / 1e6, 1), orange, btc)]
    x0, xmax = 240, 560
    for i, (lab, when, v, col, logo) in enumerate(rows):
        y = 96 + i * 72
        d.text((x0, y), lab, font=font(FONT_B, 13), fill=ink)
        d.text((x0 + d.textlength(lab, font=font(FONT_B, 13)) + 8, y + 2), when, font=font(FONT_R, 11), fill=mute)
        bw = (xmax - x0) * v / 1000
        d.rounded_rectangle([x0, y + 22, x0 + bw, y + 50], radius=7, fill=col)
        txt = f"${v:,.1f}M" if v % 1 else f"${v:,.0f}M"
        d.text((x0 + bw + 8, y + 26), txt, font=font(FONT_B, 15), fill=ink)
        if logo is not None:
            paste_contain(base, logo, (x0 + 4, y + 23, 26, 26), pad=0)
            d = Draw(base)
    d.text((240, 312), "Sources: Trump Media (SEC Form 425, Nov. 17 release); Kraken", font=font(FONT_R, 9), fill=mute)
    d.text((240, 328), "Logo: Bitcoin (Wikimedia Commons, public domain)", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "Trump Media Q3 2026 earnings call (Form 425)", "license": "Facts cited", "url": "https://www.sec.gov/Archives/edgar/data/1849635/000143774926036171/djt20261109c_425.htm", "credit": "Trump Media & Technology Group"},
        {"file": "Trump Media release, Nov. 17, 2026", "license": "Facts cited", "url": "https://www.globenewswire.com/news-release/2026/11/17/3404626/0/en/trump-media-repurchases-100-million-in-outstanding-convertible-notes.html", "credit": "Trump Media & Technology Group"},
        {"file": "Kraken XBT/USD ticker", "license": "Public data", "url": "https://docs.kraken.com/api/docs/rest-api/get-ticker-information", "credit": "Kraken, $60,610 at Nov. 29, 2026 19:10 UTC"},
    ], "note": "Editorial graphic; no company logo; bitcoin value assumes holdings unchanged since Sept. 30."}


def thumb_pots_pool_drain():
    """Drained-pool diagram: a liquidity tank that held 5,724,595 USDT emptied to ~76 USDT by two mints of 1 billion and
    ~100 billion IBS (on-chain reads via Bitcoin.com News, CryptoWatchDesk; The Defiant). BNB logo from Wikimedia
    Commons for identification only. IBS price ~$4.40 to ~$0.00000008 per Bitcoin.com News."""
    bnb = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/1/1c/BNB%2C_native_cryptocurrency_for_the_Binance_Smart_Chain.svg", CACHE/"bnb-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(6, 40, 38), bottom=(4, 14, 18))
    d = Draw(base)
    ink, mute, teal, red, yel = (236, 253, 245), (153, 204, 190), (45, 212, 191), (248, 113, 113), (240, 185, 11)
    # tank
    tx0, ty0, tx1, ty1 = 40, 70, 230, 318
    d.rounded_rectangle([tx0, ty0, tx1, ty1], radius=18, outline=(148, 190, 180), width=3)
    d.rounded_rectangle([tx0 + 4, ty1 - 10, tx1 - 4, ty1 - 4], radius=4, fill=teal)
    for k in range(1, 5):
        y = ty0 + (ty1 - ty0) * k / 5
        d.line([(tx0 + 6, y), (tx0 + 22, y)], fill=(90, 130, 124), width=1)
    # dashed former level
    for x in range(tx0 + 10, tx1 - 10, 14):
        d.line([(x, ty0 + 18), (x + 7, ty0 + 18)], fill=(94, 234, 212), width=2)
    d.text((tx0 + 30, ty0 + 26), "Before: ~5.72M USDT", font=font(FONT_B, 12), fill=(94, 234, 212))
    d.text((tx0 + 30, ty1 - 34), "After: ~76 USDT", font=font(FONT_B, 12), fill=ink)
    tw = d.textlength("IBS/USDT pool", font=font(FONT_B, 13)); d.text(((tx0 + tx1) / 2 - tw / 2, ty0 - 24), "IBS/USDT pool", font=font(FONT_B, 13), fill=ink)
    # outflow arrow
    d.line([(tx1, ty1 - 30), (300, ty1 - 30)], fill=red, width=6)
    d.polygon([(310, ty1 - 30), (294, ty1 - 41), (294, ty1 - 19)], fill=red)
    # right side
    d.text((330, 24), "BNB CHAIN EXPLOIT · NOV. 29", font=font(FONT_B, 13), fill=yel)
    paste_contain(base, bnb, (578, 14, 40, 40), pad=0)
    d = Draw(base)
    d.text((330, 46), "Pots Money (IBS)", font=font(FONT_B, 22), fill=ink)
    mints = [("04:47 UTC", "+1,000,000,000 IBS minted", "5,710,306 USDT out"),
             ("+62 seconds", "+100,000,000,000 IBS minted", "14,213 USDT out")]
    for i, (t, m, o) in enumerate(mints):
        y = 90 + i * 70
        d.rounded_rectangle([330, y, 616, y + 60], radius=10, fill=(10, 52, 50), outline=(45, 120, 110), width=1)
        d.text((342, y + 8), t, font=font(FONT_B, 11), fill=mute)
        d.text((342, y + 23), m, font=font(FONT_B, 13), fill=ink)
        d.text((342, y + 41), o, font=font(FONT_B, 12), fill=red)
    d.rounded_rectangle([330, 236, 616, 290], radius=10, fill=(69, 10, 10), outline=(153, 27, 27), width=1)
    d.text((342, 244), "IBS price", font=font(FONT_B, 11), fill=(254, 202, 202))
    d.text((342, 262), "~$4.40  >  ~$0.00000008", font=font(FONT_B, 15), fill=ink)
    d.text((330, 304), "Data: on-chain reads via Bitcoin.com News, CryptoWatchDesk", font=font(FONT_R, 9), fill=mute)
    d.text((330, 320), "Logo: BNB (Wikimedia Commons), identification only", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "BNB, native cryptocurrency for the Binance Smart Chain.svg", "license": "CC BY-SA 4.0 (logo)", "url": "https://commons.wikimedia.org/wiki/File:BNB,_native_cryptocurrency_for_the_Binance_Smart_Chain.svg", "credit": "BNB Chain"},
        {"file": "Bitcoin.com News, Nov. 29, 2026", "license": "Facts cited", "url": "https://news.bitcoin.com/security/ibs-token-crashes-to-zero-after-5-72m-pots-money-exploit/", "credit": "Bitcoin.com News"},
        {"file": "CryptoWatchDesk on-chain reads, Nov. 29, 2026", "license": "Facts cited", "url": "https://cryptowatchdesk.com/news/security-alert-pots-money-ibs-privileged-account-mints-1-billion-pancakeswap-pool-5-72-million-usdt", "credit": "CryptoWatchDesk"},
        {"file": "The Defiant, Nov. 29, 2026", "license": "Facts cited", "url": "https://thedefiant.io/news/hacks/pots-money-pool-loses-5-72-million-usdt-in-two-trades", "credit": "The Defiant"},
    ], "note": "Editorial diagram; pool level drawn schematically; logo for identification only."}

def thumb_cirg_review_group():
    """Editorial diagram: 21 dots for the 21 listed CIRG members (cirg.org, Nov. 29, 2026), a padlock with the
    group's still-unpublished statement, and an RSA vs. bitcoin signature panel (Coinbase blog Nov. 28; CoinDesk
    Nov. 29). Bitcoin logo from Wikimedia Commons (public domain). No AI-lab or CIRG logo used."""
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(38, 24, 74), bottom=(10, 8, 26))
    d = Draw(base)
    ink, mute, vio, orange, grn = (243, 240, 255), (190, 180, 225), (167, 139, 250), (247, 147, 26), (74, 222, 128)
    d.text((28, 22), "CRYPTOGRAPHY INCIDENT REVIEW GROUP", font=font(FONT_B, 13), fill=vio)
    d.text((28, 42), "21 cryptographers, one pending statement", font=font(FONT_B, 21), fill=ink)
    # 21 member dots (7 x 3)
    for i in range(21):
        cx, cy = 52 + (i % 7) * 36, 100 + (i // 7) * 36
        d.ellipse([cx - 13, cy - 13, cx + 13, cy + 13], fill=(76, 56, 140), outline=vio, width=2)
        d.ellipse([cx - 5, cy - 9, cx + 5, cy + 1], fill=ink)
        d.pieslice([cx - 9, cy + 1, cx + 9, cy + 17], 180, 360, fill=ink)
    d.text((32, 200), "Members serve in a personal capacity", font=font(FONT_R, 11), fill=mute)
    # padlock
    lx, ly = 420, 86
    d.arc([lx + 18, ly - 6, lx + 92, ly + 66], 180, 360, fill=(203, 213, 225), width=11)
    d.rectangle([lx + 18, ly + 28, lx + 29, ly + 44], fill=(203, 213, 225))
    d.rectangle([lx + 81, ly + 28, lx + 92, ly + 44], fill=(203, 213, 225))
    d.rounded_rectangle([lx, ly + 40, lx + 110, ly + 130], radius=12, fill=(250, 204, 21))
    d.ellipse([lx + 45, ly + 64, lx + 65, ly + 84], fill=(66, 32, 6))
    d.rectangle([lx + 51, ly + 78, lx + 59, ly + 106], fill=(66, 32, 6))
    d.rounded_rectangle([lx - 30, ly + 140, lx + 170, ly + 166], radius=8, fill=(30, 22, 60), outline=(120, 100, 190), width=1)
    tw = d.textlength("Statement: \"forthcoming\"", font=font(FONT_B, 12))
    d.text((lx + 70 - tw / 2, ly + 146), "Statement: \"forthcoming\"", font=font(FONT_B, 12), fill=ink)
    # RSA vs bitcoin strip
    y0 = 262
    d.rounded_rectangle([28, y0, 300, y0 + 50], radius=10, fill=(40, 30, 70), outline=(110, 90, 170), width=1)
    d.text((40, y0 + 8), "RSA", font=font(FONT_B, 14), fill=ink)
    d.text((40, y0 + 28), "factoring: target of the rumors", font=font(FONT_R, 11), fill=mute)
    d.rounded_rectangle([316, y0, 612, y0 + 50], radius=10, fill=(60, 36, 8), outline=(160, 100, 30), width=1)
    paste_contain(base, btc, (322, y0 + 9, 32, 32), pad=0)
    d = Draw(base)
    d.text((360, y0 + 8), "Bitcoin: ECDSA / Schnorr + SHA-256", font=font(FONT_B, 12), fill=ink)
    d.text((360, y0 + 28), "no practical break shown (Coinbase)", font=font(FONT_R, 11), fill=(253, 230, 190))
    d.text((28, 326), "Sources: cirg.org; Coinbase blog (Nov. 28); CoinDesk (Nov. 29, 2026) · Bitcoin logo: Wikimedia Commons (public domain)", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "cirg.org member list, Nov. 29, 2026", "license": "Facts cited", "url": "https://cirg.org/", "credit": "Cryptography Incident Review Group"},
        {"file": "Coinbase blog, Nov. 28, 2026", "license": "Facts cited", "url": "https://www.coinbase.com/blog/ai-and-cryptography-what-we-know-and-how-we-protect-client-assets", "credit": "Coinbase"},
        {"file": "CoinDesk, Nov. 29, 2026", "license": "Facts cited", "url": "https://www.coindesk.com/tech/2026/11/29/top-cryptographers-form-review-group-as-rumors-swirl-over-ai-breakthroughs-in-encryption", "credit": "CoinDesk"},
    ], "note": "Editorial diagram; member figures are generic icons; no organization logo."}


def thumb_ma_atm_deadline():
    """Drawn crypto kiosk beside a Jan. 5, 2027 calendar page (Boston Herald, Nov. 29, 2026) and FBI IC3 2025 kiosk
    figures (13,460 complaints, $388,981,267 losses; Massachusetts 296 complaints, $6,834,561). Bitcoin logo from
    Wikimedia Commons (public domain). No state seal or operator logo."""
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(64, 38, 10), bottom=(20, 12, 6))
    d = Draw(base)
    ink, mute, amber, red = (255, 247, 237), (230, 200, 160), (251, 191, 36), (248, 113, 113)
    # kiosk
    kx, ky = 36, 30
    d.rounded_rectangle([kx, ky, kx + 150, ky + 282], radius=16, fill=(30, 41, 59), outline=(100, 116, 139), width=2)
    d.rounded_rectangle([kx + 14, ky + 16, kx + 136, ky + 112], radius=8, fill=(14, 116, 144))
    paste_contain(base, btc, (kx + 51, ky + 30, 48, 48), pad=0)
    d = Draw(base)
    tw = d.textlength("BUY BITCOIN", font=font(FONT_B, 11)); d.text((kx + 75 - tw / 2, ky + 88), "BUY BITCOIN", font=font(FONT_B, 11), fill=ink)
    d.rounded_rectangle([kx + 30, ky + 128, kx + 120, ky + 140], radius=4, fill=(15, 23, 42))
    d.text((kx + 42, ky + 146), "INSERT CASH", font=font(FONT_B, 9), fill=(148, 163, 184))
    for i in range(3):
        for j in range(3):
            d.rounded_rectangle([kx + 40 + j * 26, ky + 172 + i * 22, kx + 60 + j * 26, ky + 188 + i * 22], radius=3, fill=(71, 85, 105))
    d.rounded_rectangle([kx + 20, ky + 250, kx + 130, ky + 270], radius=6, fill=(51, 65, 85))
    # X mark (proposed ban)
    d.line([(kx - 6, ky + 2), (kx + 156, ky + 284)], fill=red, width=7)
    # calendar
    cx0, cy0 = 230, 44
    d.rounded_rectangle([cx0, cy0, cx0 + 150, cy0 + 170], radius=14, fill=(255, 255, 255))
    d.rounded_rectangle([cx0, cy0, cx0 + 150, cy0 + 46], radius=14, fill=(220, 38, 38))
    d.rectangle([cx0, cy0 + 30, cx0 + 150, cy0 + 46], fill=(220, 38, 38))
    for x in (cx0 + 38, cx0 + 112):
        d.rounded_rectangle([x - 5, cy0 - 10, x + 5, cy0 + 12], radius=4, fill=(68, 64, 60))
    for t, y, f, c in (("JAN 2027", cy0 + 13, font(FONT_B, 16), (255, 255, 255)),
                       ("5", cy0 + 52, font(FONT_B, 80), (24, 24, 27)),
                       ("DEADLINE", cy0 + 144, font(FONT_B, 13), (82, 82, 91))):
        tw = d.textlength(t, font=f); d.text((cx0 + 75 - tw / 2, y), t, font=f, fill=c)
    d.text((230, 226), "Pass and sign the ban,", font=font(FONT_R, 12), fill=mute)
    d.text((230, 244), "or refile next session", font=font(FONT_R, 12), fill=mute)
    # FBI numbers
    d.text((404, 40), "FBI IC3 · 2025 KIOSK DATA", font=font(FONT_B, 12), fill=amber)
    rows = [("U.S. complaints", "13,460"), ("U.S. losses", "$389M"), ("Massachusetts", "296 / $6.8M")]
    for i, (lab, val) in enumerate(rows):
        y = 66 + i * 68
        d.rounded_rectangle([404, y, 612, y + 58], radius=10, fill=(54, 32, 12), outline=(146, 96, 40), width=1)
        d.text((416, y + 8), lab, font=font(FONT_R, 11), fill=mute)
        d.text((416, y + 26), val, font=font(FONT_B, 21), fill=ink)
    d.text((404, 280), "Losses up 58% vs. 2024", font=font(FONT_B, 12), fill=red)
    d.text((36, 324), "Sources: Boston Herald (Nov. 29, 2026); FBI IC3 kiosk data by state · Bitcoin logo: Wikimedia Commons (public domain)", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "Boston Herald via ArcaMax, Nov. 29, 2026", "license": "Facts cited", "url": "https://www.arcamax.com/currentnews/newsheadlines/s-4354368", "credit": "Boston Herald"},
        {"file": "FBI IC3 PSA I-051526-PSA", "license": "U.S. government data", "url": "https://www.ic3.gov/PSA/2026/PSA260515-2", "credit": "FBI Internet Crime Complaint Center"},
    ], "note": "Editorial illustration; kiosk drawn generically; no operator or state logo."}



def thumb_mstr_1195_msci():
    """Forest-green 'buying below cost' board from Strategy's Form 8-K filings (Oct. 19 to Nov. 30, 2026): weekly average
    purchase prices stepping down from $82,900 to $59,842 under the flat $75,424 average-cost line; +1,195 BTC,
    852,500 BTC total; MSCI exit after the Nov. 30 close (Crypto Briefing). Strategy logo (Wikimedia Commons)."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/3/3e/Strategy_logo_%282025%29.svg", CACHE/"strategy-logo-2025.svg")).convert("RGBA")
    base = gradient_bg(top=(10, 58, 42), bottom=(4, 26, 20))
    d = Draw(base)
    ink, mute, gold, mint = (236, 253, 245), (167, 214, 192), (250, 204, 21), (110, 231, 183)
    d.rounded_rectangle([18, 16, 200, 64], radius=10, fill=(255, 255, 255))
    paste_contain(base, logo, (24, 18, 170, 44), pad=3)
    d = Draw(base)
    d.text((214, 22), "Weekly average price paid per bitcoin", font=font(FONT_B, 14), fill=ink)
    d.text((214, 42), "Form 8-K filings, Oct. 12 to Nov. 29, 2026", font=font(FONT_R, 11), fill=mute)
    # chart area
    x0, x1, y0, y1 = 40, 400, 92, 300
    lo, hi = 55000, 86000
    yv = lambda v: y1 - (v - lo) / (hi - lo) * (y1 - y0)
    d.rounded_rectangle([20, 80, 420, 316], radius=14, fill=(6, 40, 30), outline=(34, 94, 70), width=1)
    ycost = yv(75424)
    for xx in range(x0, x1, 12):
        d.line([(xx, ycost), (xx + 6, ycost)], fill=gold, width=2)
    d.text((x0 + 2, ycost + 8), "Avg. cost of all coins: $75,424", font=font(FONT_B, 11), fill=gold)
    pts = [("Oct 12", 82900), ("Oct 26", 80846), ("Nov 2", 79012), ("Nov 9", 68887), ("Nov 16", 64898), ("Nov 23", 59842)]
    step = (x1 - x0 - 30) / (len(pts) - 1)
    prev = None
    for i, (lab, v) in enumerate(pts):
        x = x0 + 15 + i * step; y = yv(v)
        if prev: d.line([prev, (x, y)], fill=mint, width=3)
        prev = (x, y)
    for i, (lab, v) in enumerate(pts):
        x = x0 + 15 + i * step; y = yv(v)
        last = i == len(pts) - 1
        r = 7 if last else 5
        d.ellipse([x - r, y - r, x + r, y + r], fill=(247, 147, 26) if last else mint)
        t = f"${v/1000:.1f}k"
        tw = d.textlength(t, font=font(FONT_B, 11))
        d.text((x - tw / 2, y - 24) if i < 3 else ((x - tw - 12, y + 2) if i == len(pts) - 1 else (x + 8, y - 4)), t, font=font(FONT_B, 11), fill=ink)
        tw = d.textlength(lab, font=font(FONT_R, 10))
        d.text((x - tw / 2, 300), lab, font=font(FONT_R, 10), fill=mute)
    # right panel
    d.rounded_rectangle([436, 80, 622, 196], radius=14, fill=(247, 147, 26))
    d.text((452, 92), "BOUGHT NOV. 23-29", font=font(FONT_B, 11), fill=(67, 20, 7))
    d.text((450, 110), "+1,195", font=font(FONT_B, 40), fill=(255, 255, 255))
    d.text((452, 160), "BTC for $71.5M", font=font(FONT_B, 14), fill=(67, 20, 7))
    d.rounded_rectangle([436, 206, 622, 256], radius=12, fill=(6, 40, 30), outline=(34, 94, 70), width=1)
    d.text((450, 214), "Now holds", font=font(FONT_R, 11), fill=mute)
    d.text((450, 230), "852,500 BTC", font=font(FONT_B, 17), fill=ink)
    d.rounded_rectangle([436, 264, 622, 316], radius=12, fill=(6, 40, 30), outline=(34, 94, 70), width=1)
    d.text((450, 272), "MSCI index exit", font=font(FONT_R, 11), fill=mute)
    d.text((450, 288), "after Nov. 30 close", font=font(FONT_B, 15), fill=ink)
    d.text((20, 328), "Sources: Strategy Inc Form 8-K filings (SEC); Crypto Briefing (Nov. 30, 2026) · Logo: Strategy via Wikimedia Commons", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Strategy_logo_(2025).svg", "license": "Public domain (logo, text only)", "url": "https://commons.wikimedia.org/wiki/File:Strategy_logo_(2025).svg", "credit": "Strategy logo via Wikimedia Commons"},
        {"file": "Strategy Form 8-K, Nov. 30, 2026", "license": "U.S. SEC filing", "url": "https://www.sec.gov/Archives/edgar/data/1050446/000119312526480940/mstr-20261130.htm", "credit": "Strategy Inc"},
        {"file": "Crypto Briefing, Nov. 30, 2026", "license": "Facts cited", "url": "https://cryptobriefing.com/strategy-buys-1195-bitcoin-ahead-of-msci-index-exclusion/", "credit": "Crypto Briefing"},
    ], "note": "Editorial chart from company filings; logo for identification only, no endorsement implied."}


def thumb_dolomite_usd1_pool():
    """Light 'empty pool' gauge: Dolomite USD1 pool deposits $105.41M vs $0.60 withdrawable (Bitquery via Cointelegraph,
    Nov. 30, 2026 12:57 UTC), plus WLFI daily closes on Kraken Nov. 25 to Nov. 30, 2026 (public OHLC, frozen below).
    No logos."""
    base = gradient_bg(top=(239, 246, 255), bottom=(219, 234, 254))
    d = Draw(base)
    ink, mute, blue, red, green = (15, 23, 42), (71, 85, 105), (37, 99, 235), (220, 38, 38), (22, 163, 74)
    d.text((22, 18), "Dolomite's USD1 lending pool", font=font(FONT_B, 20), fill=ink)
    d.text((22, 46), "Lenders want out, but the cash is lent out", font=font(FONT_R, 13), fill=mute)
    # tank: deposits vs cash
    tx, ty, tw_, th = 40, 84, 150, 220
    d.rounded_rectangle([tx, ty, tx + tw_, ty + th], radius=14, fill=(255, 255, 255), outline=(148, 163, 184), width=3)
    # lent-out part (hatched)
    d.rounded_rectangle([tx + 6, ty + 6, tx + tw_ - 6, ty + th - 10], radius=10, fill=(191, 219, 254))
    for yy in range(ty + 16, ty + th - 14, 12):
        d.line([(tx + 12, yy), (tx + tw_ - 12, yy)], fill=(147, 197, 253), width=2)
    d.rectangle([tx + 6, ty + th - 10, tx + tw_ - 6, ty + th - 6], fill=red)
    d.rounded_rectangle([tx + 12, ty + 74, tx + tw_ - 12, ty + 122], radius=8, fill=(255, 255, 255))
    d.text((tx + 18, ty + 80), "LENT OUT", font=font(FONT_B, 15), fill=(30, 64, 175))
    d.text((tx + 18, ty + 100), "to borrowers", font=font(FONT_R, 12), fill=(30, 64, 175))
    # labels
    d.text((212, 88), "Deposits", font=font(FONT_R, 12), fill=mute)
    d.text((212, 104), "$105.41M", font=font(FONT_B, 28), fill=ink)
    d.text((212, 170), "Cash you can withdraw", font=font(FONT_R, 12), fill=mute)
    d.text((212, 186), "$0.60", font=font(FONT_B, 34), fill=red)
    d.text((tx + 8, ty + th + 6), "red line = cash left", font=font(FONT_R, 10), fill=red)
    d.text((212, 236), "Nov. 30, 12:57 UTC (Bitquery)", font=font(FONT_R, 11), fill=mute)
    # WLFI mini chart (Kraken daily closes)
    days = ["Nov 25", "Nov 26", "Nov 27", "Nov 28", "Nov 29", "Nov 30"]
    closes = [0.0425, 0.0423, 0.0358, 0.0170, 0.0155, 0.0128]
    cx0, cy0, cx1, cy1 = 420, 92, 610, 250
    d.rounded_rectangle([404, 76, 624, 304], radius=14, fill=(255, 255, 255), outline=(191, 219, 254), width=2)
    d.text((418, 84), "WLFI on Kraken (daily close)", font=font(FONT_B, 11), fill=ink)
    lo, hi = 0.010, 0.045
    yv = lambda v: cy1 - (v - lo) / (hi - lo) * (cy1 - cy0 - 18)
    stepx = (cx1 - cx0 - 10) / (len(closes) - 1)
    pts = [(cx0 + 5 + i * stepx, yv(v)) for i, v in enumerate(closes)]
    d.polygon(pts + [(pts[-1][0], cy1), (pts[0][0], cy1)], fill=(254, 226, 226))
    d.line(pts, fill=red, width=3)
    for (x, y), v in zip(pts, closes):
        d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=red)
    d.text((pts[0][0] - 4, pts[0][1] - 18), "$0.0425", font=font(FONT_B, 10), fill=ink)
    d.text((pts[-1][0] - 40, pts[-1][1] - 20), "$0.0128", font=font(FONT_B, 10), fill=red)
    for i, lab in enumerate(days):
        if i % 1 == 0:
            tw = d.textlength(lab[4:], font=font(FONT_R, 9)); d.text((pts[i][0] - tw / 2, cy1 + 4), lab[4:], font=font(FONT_R, 9), fill=mute)
    d.text((418, 270), "Record low on Kraken, about", font=font(FONT_R, 11), fill=mute)
    d.text((418, 284), "-70% since Nov. 26", font=font(FONT_B, 12), fill=red)
    d.text((22, 328), "Sources: Bitquery via Cointelegraph and CNBC (Nov. 30, 2026); Kraken WLFI/USD daily OHLC (Nov. 30 close as of 14:00 UTC)", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bitquery investigation", "license": "Facts cited", "url": "https://bitquery.io/investigations/usd1-dolomite-pool-stuck-lenders", "credit": "Bitquery"},
        {"file": "Cointelegraph, Nov. 30, 2026", "license": "Facts cited", "url": "https://cointelegraph.com/news/wlfi-crash-world-liberty-lending-dolomite", "credit": "Cointelegraph"},
        {"file": "Kraken public OHLC API WLFIUSD 1d", "license": "Public market data", "url": "https://api.kraken.com/0/public/OHLC?pair=WLFIUSD&interval=1440", "credit": "Kraken"},
    ], "note": "Editorial illustration; no project or exchange logo."}


def thumb_btc_worst_month_2022():
    """Dark-red 'November slide' board: BTC/USD daily closes on Kraken from the Oct. 31 close ($77,437) to Nov. 30,
    19:06 UTC ($58,316), frozen below (public OHLC); -24.7% month to date; Bloomberg: worst month since June 2022,
    $350B+ of value lost; record $5.78B ETF outflows (Farside). Bitcoin logo (Wikimedia Commons, public domain)."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(58, 12, 18), bottom=(20, 6, 10))
    d = Draw(base)
    ink, mute, red, soft = (254, 242, 242), (252, 165, 165), (248, 113, 113), (127, 29, 29)
    paste_contain(base, logo, (18, 14, 44, 44), pad=2)
    d = Draw(base)
    d.text((70, 18), "Bitcoin in November 2026", font=font(FONT_B, 20), fill=ink)
    d.text((70, 44), "Daily closes on Kraken, BTC/USD", font=font(FONT_R, 12), fill=mute)
    closes = [77437.0, 78239.2, 76675.8, 77331.7, 80440.8, 75979.9, 75741.6, 75753.9, 74737.9, 75253.1, 73700.3,
              73928.4, 71370.7, 68235.9, 64115.1, 65314.6, 64810.6, 64877.0, 62984.6, 61913.5, 58806.3, 60088.6,
              61170.1, 61214.3, 59741.2, 60368.6, 60499.2, 59863.7, 59323.2, 59953.9, 58315.7]
    x0, x1, y0, y1 = 36, 392, 96, 296
    lo, hi = 55000, 82000
    d.rounded_rectangle([20, 78, 408, 318], radius=14, fill=(40, 8, 14), outline=(110, 30, 40), width=1)
    yv = lambda v: y1 - (v - lo) / (hi - lo) * (y1 - y0)
    xs = [x0 + i * (x1 - x0) / (len(closes) - 1) for i in range(len(closes))]
    pts = list(zip(xs, [yv(v) for v in closes]))
    d.polygon(pts + [(x1, y1), (x0, y1)], fill=soft)
    d.line(pts, fill=red, width=3)
    d.ellipse([pts[0][0] - 5, pts[0][1] - 5, pts[0][0] + 5, pts[0][1] + 5], fill=ink)
    d.ellipse([pts[-1][0] - 6, pts[-1][1] - 6, pts[-1][0] + 6, pts[-1][1] + 6], fill=(247, 147, 26))
    d.text((pts[0][0] + 4, pts[0][1] + 62), "$77,437 (Oct. 31 close)", font=font(FONT_B, 11), fill=ink)
    d.text((pts[-1][0] - 66, pts[-1][1] + 10), "$58,316", font=font(FONT_B, 12), fill=(253, 186, 116))
    for lab, i in (("Nov 1", 1), ("Nov 15", 15), ("Nov 30", 30)):
        tw = d.textlength(lab, font=font(FONT_R, 10)); d.text((xs[i] - tw / 2, 300), lab, font=font(FONT_R, 10), fill=mute)
    # right column
    d.rounded_rectangle([424, 78, 622, 176], radius=14, fill=(220, 38, 38))
    d.text((440, 88), "NOVEMBER SO FAR", font=font(FONT_B, 11), fill=(254, 226, 226))
    d.text((438, 106), "-24.7%", font=font(FONT_B, 40), fill=(255, 255, 255))
    d.text((440, 154), "worst month since June 2022", font=font(FONT_B, 10), fill=(254, 226, 226))
    d.rounded_rectangle([424, 186, 622, 248], radius=12, fill=(40, 8, 14), outline=(110, 30, 40), width=1)
    d.text((438, 194), "Market value lost", font=font(FONT_R, 11), fill=mute)
    d.text((438, 212), "$350B+", font=font(FONT_B, 24), fill=ink)
    d.rounded_rectangle([424, 256, 622, 318], radius=12, fill=(40, 8, 14), outline=(110, 30, 40), width=1)
    d.text((438, 264), "Spot ETF outflows (record)", font=font(FONT_R, 11), fill=mute)
    d.text((438, 282), "$5.78B", font=font(FONT_B, 24), fill=ink)
    d.text((20, 326), "Data: Kraken XBT/USD daily OHLC (Nov. 30 to 19:06 UTC); Bloomberg; Farside Investors · Bitcoin logo: Wikimedia Commons", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "Kraken public OHLC API XBTUSD 1d", "license": "Public market data", "url": "https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1440", "credit": "Kraken"},
        {"file": "Bloomberg, Nov. 30, 2026", "license": "Facts cited", "url": "https://www.bloomberg.com/news/articles/2026-11-30/bitcoin-sheds-350-billion-in-worst-month-since-2022-crypto-rout", "credit": "Bloomberg"},
        {"file": "Farside Investors", "license": "Facts cited", "url": "https://farside.co.uk/btc/", "credit": "Farside Investors"},
    ], "note": "Editorial chart from public market data; Bitcoin logo for identification."}


def thumb_sky_galaxy_deal():
    """Cream 'where the $103M goes' flow: Galaxy-led group pays ~$103M USDC for ~3.227B SKY (~14% of supply);
    ~$69M repays Calteram's stUSDS borrowing (~75M USDS, ~47% of pool loans), ~$34M repays SFF's loan to Calteram;
    lock to Aug. 31, 2027 (Sky Frontier Foundation, Nov. 30, 2026). Galaxy logo (Wikimedia Commons, public domain)."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/7/7f/Galaxy-Digital.svg", CACHE/"galaxy-digital-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(250, 247, 240), bottom=(238, 232, 220))
    d = Draw(base)
    ink, mute, teal, amber, violet = (17, 24, 39), (87, 83, 78), (13, 148, 136), (217, 119, 6), (109, 40, 217)
    d.rounded_rectangle([20, 18, 196, 66], radius=10, fill=(255, 255, 255), outline=(214, 211, 209), width=1)
    paste_contain(base, logo, (26, 20, 164, 44), pad=4)
    d = Draw(base)
    d.text((212, 20), "Where the $103 million goes", font=font(FONT_B, 20), fill=ink)
    d.text((212, 46), "Galaxy-led group buys SKY to unfreeze stUSDS", font=font(FONT_R, 12), fill=mute)
    # source box
    d.rounded_rectangle([24, 94, 214, 250], radius=14, fill=(17, 24, 39))
    d.text((40, 106), "INVESTORS PAY", font=font(FONT_B, 11), fill=(203, 213, 225))
    d.text((38, 124), "$103M", font=font(FONT_B, 40), fill=(255, 255, 255))
    d.text((40, 176), "in USDC for about", font=font(FONT_R, 12), fill=(203, 213, 225))
    d.text((40, 194), "3.227B SKY", font=font(FONT_B, 20), fill=(250, 204, 21))
    d.text((40, 222), "about 14% of supply", font=font(FONT_R, 12), fill=(203, 213, 225))
    # arrows
    for yy in (138, 222):
        d.line([(218, 172), (262, 172), (262, yy), (298, yy)], fill=(120, 113, 108), width=3)
        d.polygon([(298, yy - 7), (298, yy + 7), (308, yy)], fill=(120, 113, 108))
    d.rounded_rectangle([312, 96, 622, 180], radius=14, fill=(255, 255, 255), outline=teal, width=3)
    d.text((328, 104), "$69M", font=font(FONT_B, 30), fill=teal)
    d.text((432, 112), "repays most of a", font=font(FONT_B, 13), fill=ink)
    d.text((432, 130), "75M USDS stUSDS loan", font=font(FONT_R, 12), fill=mute)
    d.text((328, 150), "Calteram: about 47% of the pool's loans", font=font(FONT_R, 12), fill=mute)
    d.rounded_rectangle([312, 188, 622, 256], radius=14, fill=(255, 255, 255), outline=amber, width=3)
    d.text((328, 198), "$34M", font=font(FONT_B, 30), fill=amber)
    d.text((432, 204), "repays foundation's", font=font(FONT_B, 13), fill=ink)
    d.text((432, 222), "loan to Calteram in full", font=font(FONT_R, 12), fill=mute)
    d.rounded_rectangle([24, 270, 622, 314], radius=12, fill=(237, 233, 254))
    d.text((40, 282), "Buyers' SKY locked until Aug. 31, 2027, then 6 monthly unlocks", font=font(FONT_B, 14), fill=violet)
    d.text((20, 326), "Source: Sky Frontier Foundation announcement, Nov. 30, 2026 · Galaxy logo: Wikimedia Commons (public domain)", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Galaxy-Digital.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Galaxy-Digital.svg", "credit": "Galaxy Digital logo via Wikimedia Commons"},
        {"file": "Sky Frontier Foundation, Nov. 30, 2026", "license": "Facts cited", "url": "https://insights.skyeco.com/insights/sky-frontier-foundation-announces-sky-token-sale-to-galaxy-digital", "credit": "Sky Frontier Foundation"},
    ], "note": "Editorial diagram; logo for identification only, no endorsement implied."}


def thumb_tmtg_paid_off():
    """Stacked bar of how Trump Media repaid its $883.5M of notes on Nov. 30, 2026: about $450M of new
    bitcoin-secured financing plus the rest (about $433.5M) from cash, incl. sales of bitcoin-related securities
    (Trump Media release / Form 8-K, Nov. 30, 2026), and a "notes outstanding: $0" tile. Bitcoin logo from
    Wikimedia Commons (public domain). No Trump Media or Truth Social logo."""
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(8, 52, 44), bottom=(6, 18, 18))
    d = Draw(base)
    ink, mute, grn, orange, blue = (236, 253, 245), (167, 214, 196), (52, 211, 153), (247, 147, 26), (96, 165, 250)
    d.text((28, 24), "TRUMP MEDIA CONVERTIBLE NOTES · NOV. 30, 2026", font=font(FONT_B, 13), fill=grn)
    d.text((28, 44), "$883.5 million repaid in full", font=font(FONT_B, 24), fill=ink)
    # stacked bar
    x0, x1, y0, y1 = 28, 612, 104, 170
    split = x0 + (x1 - x0) * 450 / 883.5
    d.rounded_rectangle([x0, y0, x1, y1], radius=14, fill=blue)
    d.rounded_rectangle([x0, y0, split + 14, y1], radius=14, fill=orange)
    d.rectangle([split, y0, split + 2, y1], fill=(6, 18, 18))
    paste_contain(base, btc, (x0 + 12, y0 + 13, 40, 40), pad=0)
    d = Draw(base)
    d.text((x0 + 62, y0 + 12), "~$450M", font=font(FONT_B, 22), fill=(40, 20, 0))
    d.text((x0 + 62, y0 + 40), "new bitcoin-secured loan", font=font(FONT_B, 11), fill=(60, 30, 0))
    d.text((split + 16, y0 + 12), "~$433.5M", font=font(FONT_B, 22), fill=(8, 24, 52))
    d.text((split + 16, y0 + 40), "cash on hand, incl. securities sales", font=font(FONT_B, 10), fill=(10, 30, 66))
    # tiles
    d.rounded_rectangle([28, 196, 300, 300], radius=14, fill=(255, 255, 255))
    d.text((44, 208), "NOTES OUTSTANDING", font=font(FONT_B, 12), fill=(20, 83, 45))
    d.text((44, 228), "$0", font=font(FONT_B, 50), fill=(21, 128, 61))
    d.rounded_rectangle([316, 196, 612, 300], radius=14, fill=(12, 40, 36), outline=grn, width=2)
    d.text((332, 208), "NEXT", font=font(FONT_B, 12), fill=grn)
    for i, line in enumerate(["Seek to convert unencumbered", "bitcoin to cash after the TAE", "Technologies merger closes", "(expected next month)"]):
        d.text((332, 228 + i * 17), line, font=font(FONT_R, 12), fill=ink)
    d.text((28, 318), "Source: Trump Media press release and Form 8-K, Nov. 30, 2026", font=font(FONT_R, 9), fill=mute)
    d.text((28, 333), "Logo: Bitcoin (Wikimedia Commons, public domain)", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "Trump Media release, Nov. 30, 2026", "license": "Facts cited", "url": "https://www.globenewswire.com/news-release/2026/11/30/3412470/0/en/trump-media-completes-repurchase-of-all-883-5-million-in-outstanding-convertible-notes.html", "credit": "Trump Media & Technology Group"},
        {"file": "Trump Media Form 8-K, Nov. 30, 2026", "license": "Facts cited", "url": "https://www.sec.gov/Archives/edgar/data/1849635/000143774926038459/djt20261130_8k.htm", "credit": "SEC EDGAR"},
    ], "note": "Editorial graphic; no company logo; the cash portion is the remainder of $883.5M after the approximately $450M loan."}


def thumb_anthropic_lattice():
    """Editorial diagram: a drawn lattice of points (structured lattices behind NIST ML-KEM / ML-DSA) tagged with the
    CIRG's "galactic" cost verdict (cirg.org, Nov. 30, 2026), next to a bitcoin panel listing ECDSA / Schnorr on
    secp256k1 and SHA-256 marked "not affected" (Bitcoin Magazine, CoinDesk, Nov. 30, 2026). Bitcoin logo from
    Wikimedia Commons (public domain). No Anthropic or CIRG logo."""
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(12, 44, 64), bottom=(6, 14, 24))
    d = Draw(base)
    ink, mute, cyan, amber, grn = (236, 248, 255), (160, 196, 214), (103, 232, 249), (251, 191, 36), (74, 222, 128)
    d.text((28, 22), "LATTICE CRYPTOGRAPHY · NOV. 30, 2026", font=font(FONT_B, 13), fill=cyan)
    d.text((28, 42), "A theoretical quantum attack", font=font(FONT_B, 21), fill=ink)
    # skewed lattice of points
    pts = {}
    for i in range(6):
        for j in range(5):
            pts[(i, j)] = (48 + i * 42 + j * 14, 96 + j * 30)
    for (i, j), (x, y) in pts.items():
        if (i + 1, j) in pts:
            d.line([x, y, *pts[(i + 1, j)]], fill=(40, 110, 140), width=2)
        if (i, j + 1) in pts:
            d.line([x, y, *pts[(i, j + 1)]], fill=(40, 110, 140), width=2)
    for (i, j), (x, y) in pts.items():
        d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=cyan)
    d.text((40, 236), "ML-KEM · ML-DSA (NIST post-quantum)", font=font(FONT_B, 12), fill=ink)
    d.rounded_rectangle([36, 258, 330, 300], radius=10, fill=(66, 46, 6), outline=amber, width=2)
    d.text((48, 264), "Cost: \"galactic\", far from practical", font=font(FONT_B, 12), fill=amber)
    d.text((48, 282), "Needs a large quantum computer", font=font(FONT_R, 11), fill=(253, 230, 170))
    # bitcoin panel
    px = 360
    d.rounded_rectangle([px, 90, 612, 300], radius=16, fill=(16, 32, 26), outline=grn, width=2)
    paste_contain(base, btc, (px + 96, 102, 60, 60), pad=0)
    d = Draw(base)
    for k, (t, f, c) in enumerate((("Bitcoin today", font(FONT_B, 16), ink),
                                   ("ECDSA + Schnorr (secp256k1)", font(FONT_R, 12), mute),
                                   ("SHA-256 for mining", font(FONT_R, 12), mute))):
        tw = d.textlength(t, font=f); d.text((px + 126 - tw / 2, 172 + k * 22), t, font=f, fill=c)
    d.rounded_rectangle([px + 46, 246, px + 206, 280], radius=17, fill=grn)
    tw = d.textlength("NOT AFFECTED", font=font(FONT_B, 15))
    d.text((px + 126 - tw / 2, 254), "NOT AFFECTED", font=font(FONT_B, 15), fill=(6, 40, 20))
    d.text((28, 314), "Sources: CIRG assessment (cirg.org); Bitcoin Magazine; CoinDesk (Nov. 30, 2026)", font=font(FONT_R, 9), fill=mute)
    d.text((28, 328), "Logo: Bitcoin (Wikimedia Commons, public domain)", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "CIRG statement, Nov. 30, 2026", "license": "Facts cited", "url": "https://cirg.org/statements/1/", "credit": "Cryptography Incident Review Group"},
        {"file": "Bitcoin Magazine, Nov. 30, 2026", "license": "Facts cited", "url": "https://bitcoinmagazine.com/news/cryptographer-says-anthropic-result", "credit": "Bitcoin Magazine"},
        {"file": "CoinDesk, Nov. 30, 2026", "license": "Facts cited", "url": "https://www.coindesk.com/tech/2026/11/30/anthropic-s-claude-discovers-major-cryptography-breakthrough-but-researchers-say-bitcoin-and-ethereum-are-safe", "credit": "CoinDesk"},
    ], "note": "Editorial diagram; lattice drawing is illustrative; no organization logo."}


def thumb_btc_rebound_etf_calendar():
    """Light 'paper' calendar of November 2026 spot bitcoin ETF flows: one tile per trading day, shaded by the Farside
    daily total (US$ million), month total -$6,203.6M (SoSoValue via The Block: ~$6.2B, record), plus the Dec. 1 bounce
    (Kraken XBT/USD hourly: low $57,756 Nov. 30, high $61,457 Dec. 1). Bitcoin logo (Wikimedia Commons, public domain)."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    paper, ink, mute = (250, 246, 238), (28, 25, 23), (120, 113, 108)
    base = Image.new("RGB", sz((W, H)), paper)
    d = Draw(base)
    d.rectangle([0, 0, W, 6], fill=(247, 147, 26))
    d.text((22, 20), "SPOT BITCOIN ETF FLOWS · NOVEMBER 2026", font=font(FONT_B, 13), fill=(194, 65, 12))
    d.text((22, 40), "Daily net flows, US$ million (Farside Investors)", font=font(FONT_R, 11), fill=mute)
    flows = {2: -398.6, 3: -115.6, 4: 74.6, 5: -430.2, 6: -411.9, 9: -201.0, 10: -95.0, 11: -299.8, 12: -284.1, 13: -185.4,
             16: 7.9, 17: -239.9, 18: -306.5, 19: -582.3, 20: -669.2, 23: -569.7, 24: -231.4, 25: -453.0, 26: None, 27: -389.0, 30: -423.5}
    weeks = [[2, 3, 4, 5, 6], [9, 10, 11, 12, 13], [16, 17, 18, 19, 20], [23, 24, 25, 26, 27], [30]]
    gx, gy, cw, ch, gap = 22, 82, 70, 40, 5
    for k, wd in enumerate(("Mon", "Tue", "Wed", "Thu", "Fri")):
        d.text((gx + k * (cw + gap) + 4, 64), wd, font=font(FONT_B, 10), fill=mute)
    for r, wk in enumerate(weeks):
        for c, day in enumerate(wk):
            x, y = gx + c * (cw + gap), gy + r * (ch + gap)
            v = flows[day]
            if v is None:
                d.rounded_rectangle([x, y, x + cw, y + ch], radius=7, fill=(231, 229, 228))
                d.text((x + 6, y + 4), f"{day}", font=font(FONT_B, 10), fill=mute)
                d.text((x + 6, y + 21), "closed", font=font(FONT_R, 10), fill=mute)
                continue
            if v >= 0:
                fill, txt = (22, 163, 74), (255, 255, 255)
            else:
                t = min(1.0, -v / 670)
                fill = (int(254 - t * (254 - 185)), int(226 - t * (226 - 28)), int(226 - t * (226 - 28)))
                txt = (255, 255, 255) if t > 0.45 else (127, 29, 29)
            d.rounded_rectangle([x, y, x + cw, y + ch], radius=7, fill=fill)
            d.text((x + 6, y + 4), f"{day}", font=font(FONT_B, 10), fill=txt)
            s = f"+{v:.1f}" if v >= 0 else f"{v:.1f}"
            d.text((x + 6, y + 19), s, font=font(FONT_B, 13), fill=txt)
    # right column
    rx = 418
    d.rounded_rectangle([rx, 20, 618, 150], radius=14, fill=(28, 25, 23))
    d.text((rx + 14, 30), "NOVEMBER TOTAL", font=font(FONT_B, 11), fill=(253, 186, 116))
    d.text((rx + 12, 50), "-$6.2B", font=font(FONT_B, 40), fill=(255, 255, 255))
    d.text((rx + 14, 100), "Record monthly outflow", font=font(FONT_B, 11), fill=(231, 229, 228))
    d.text((rx + 14, 118), "18 of 20 trading days red", font=font(FONT_R, 11), fill=(214, 211, 209))
    d.rounded_rectangle([rx, 162, 618, 300], radius=14, fill=(255, 255, 255), outline=(231, 222, 205), width=1)
    paste_contain(base, logo, (rx + 12, 172, 34, 34), pad=0)
    d = Draw(base)
    d.text((rx + 54, 176), "Dec. 1 bounce", font=font(FONT_B, 14), fill=ink)
    d.text((rx + 54, 194), "Kraken BTC/USD, hourly", font=font(FONT_R, 10), fill=mute)
    d.text((rx + 14, 218), "Low (Nov. 30)", font=font(FONT_R, 11), fill=mute)
    d.text((rx + 108, 214), "$57,756", font=font(FONT_B, 17), fill=(185, 28, 28))
    d.text((rx + 14, 252), "High (Dec. 1)", font=font(FONT_R, 11), fill=mute)
    d.text((rx + 108, 248), "$61,457", font=font(FONT_B, 17), fill=(21, 128, 61))
    d.text((22, 326), "Data: Farside Investors (Nov. 2026 daily totals); SoSoValue via The Block; Kraken OHLC · Bitcoin logo: Wikimedia Commons", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "Farside Investors bitcoin ETF daily flows, Nov. 2026", "license": "Facts cited", "url": "https://farside.co.uk/btc/", "credit": "Farside Investors"},
        {"file": "The Block, Dec. 1, 2026", "license": "Facts cited", "url": "https://www.theblock.co/news/markets/2026-12-01-spot-bitcoin-etfs-report-worst-month-on-record-november-447656", "credit": "The Block"},
        {"file": "Kraken public OHLC API XBTUSD 1h", "license": "Public market data", "url": "https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=60", "credit": "Kraken"},
    ], "note": "Editorial data graphic; numbers frozen Dec. 1, 2026, 14:06 UTC."}


def thumb_cftc_seats_senate_vote():
    """Light 'seat board' of the five-member CFTC: Chairman Selig (R) seated, nominees Anonick (R) and Rowland (D)
    advanced 23-0 each by the Senate Agriculture Committee on Nov. 30, 2026, two seats vacant. U.S. Senate seal
    (Wikimedia Commons, CC BY-SA 2.5, identification only)."""
    seal = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/f/f0/Seal_of_the_United_States_Senate.svg", CACHE/"us-senate-seal.svg")).convert("RGBA")
    bg, ink, mute = (241, 245, 249), (15, 23, 42), (100, 116, 139)
    base = Image.new("RGB", sz((W, H)), bg)
    d = Draw(base)
    d.rectangle([0, 0, W, 64], fill=(30, 41, 59))
    paste_contain(base, seal, (14, 6, 54, 54), pad=1)
    d = Draw(base)
    d.text((78, 14), "CFTC: 5 seats, 1 filled today", font=font(FONT_B, 19), fill=(255, 255, 255))
    d.text((78, 40), "Senate Agriculture Committee vote, Nov. 30, 2026", font=font(FONT_R, 11), fill=(203, 213, 225))
    red, blue, grey = (220, 38, 38), (37, 99, 235), (203, 213, 225)
    seats = [("Selig", "Chairman (R)", "seated", red), ("Anonick", "Nominee (R)", "23-0", red),
             ("Rowland", "Nominee (D)", "23-0", blue), ("Vacant", "", "", grey), ("Vacant", "", "", grey)]
    cx0, cy, step, r = 72, 158, 124, 42
    for i, (name, role, tag, col) in enumerate(seats):
        cx = cx0 + i * step
        if name == "Selig":
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
        elif name == "Vacant":
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(148, 163, 184), width=3, fill=(248, 250, 252))
        else:
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255), outline=col, width=6)
            d.ellipse([cx - r + 14, cy - r + 14, cx + r - 14, cy + r - 14], fill=col)
        f = font(FONT_B, 14); tw = d.textlength(name, font=f)
        d.text((cx - tw / 2, cy + r + 10), name, font=f, fill=ink if name != "Vacant" else mute)
        if role:
            f2 = font(FONT_R, 11); tw = d.textlength(role, font=f2)
            d.text((cx - tw / 2, cy + r + 30), role, font=f2, fill=mute)
        if tag == "23-0":
            d.rounded_rectangle([cx - 30, cy - r - 26, cx + 30, cy - r - 4], radius=11, fill=(22, 163, 74))
            f3 = font(FONT_B, 13); tw = d.textlength(tag, font=f3)
            d.text((cx - tw / 2, cy - r - 23), tag, font=f3, fill=(255, 255, 255))
    d.rounded_rectangle([22, 268, 618, 312], radius=12, fill=(255, 255, 255), outline=(203, 213, 225), width=1)
    d.text((36, 274), "Next step: full Senate vote", font=font(FONT_B, 14), fill=ink)
    d.text((36, 294), "Nominations generally must be resent if not confirmed before the new Congress in January", font=font(FONT_R, 10), fill=mute)
    d.text((22, 326), "Sources: Senate Agriculture Committee; The Block; CoinDesk · Seal: U.S. Senate (Wikimedia Commons, CC BY-SA 2.5)", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_the_United_States_Senate.svg", "license": "CC BY-SA 2.5", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Senate.svg", "credit": "U.S. Senate seal, Wikimedia Commons"},
        {"file": "Senate Agriculture Committee release, Nov. 30, 2026", "license": "Facts cited", "url": "https://www.agriculture.senate.gov/newsroom/rep/press/release/senate-ag-committee-advances-cftc-nominees", "credit": "Senate Agriculture Committee"},
        {"file": "The Block, Nov. 30, 2026", "license": "Facts cited", "url": "https://www.theblock.co/news/regulation/2026-11-30-cftc-nominees-clear-senate-committee-prediction-markets-staffing-take-center-stage-448148", "credit": "The Block"},
        {"file": "CoinDesk, Nov. 30, 2026", "license": "Facts cited", "url": "https://www.coindesk.com/policy/2026/11/30/u-s-senate-committee-advances-cftc-nominees-to-final-vote", "credit": "CoinDesk"},
    ], "note": "Editorial diagram; seal for identification only; no endorsement by the U.S. Senate or the CFTC implied."}


def thumb_hut8_ai_lease():
    """Hut 8 site swap diagram: about 200 MW site goes to an unnamed frontier AI tenant on an 18-year, $7.2B lease
    (Hut 8 release, Dec. 1, 2026), and American Bitcoin's ~14.9 EH/s of miners move out for up to ~$460M
    (American Bitcoin release / Form 8-K, Dec. 1, 2026). Hut 8 logo: Wikimedia Commons (CC BY 4.0, Hut 8 Mining Corp)."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/e/ea/Hut_8_Logo.png", CACHE/"hut8-logo.png")).convert("RGBA")
    base = gradient_bg(top=(240, 253, 250), bottom=(204, 251, 241))
    d = Draw(base)
    ink, mute, teal, orange, slate = (15, 23, 42), (71, 85, 105), (13, 148, 136), (234, 88, 12), (100, 116, 139)
    d.rounded_rectangle([20, 16, 196, 74], radius=12, fill=(255, 255, 255))
    paste_contain(base, logo, (28, 20, 160, 50), pad=0)
    d = Draw(base)
    d.text((214, 22), "Bitcoin mining power goes to AI", font=font(FONT_B, 20), fill=ink)
    d.text((214, 50), "Dec. 1, 2026 · one site, two deals", font=font(FONT_R, 12), fill=mute)
    # center site
    d.rounded_rectangle([238, 112, 402, 252], radius=16, fill=(15, 23, 42))
    d.text((256, 124), "HUT 8 SITES", font=font(FONT_B, 12), fill=(94, 234, 212))
    d.text((254, 148), "~200 MW", font=font(FONT_B, 25), fill=(255, 255, 255))
    d.text((256, 190), "of power already", font=font(FONT_R, 12), fill=(203, 213, 225))
    d.text((256, 208), "connected", font=font(FONT_R, 12), fill=(203, 213, 225))
    # left: miners out
    d.rounded_rectangle([20, 104, 210, 262], radius=14, fill=(255, 255, 255), outline=orange, width=3)
    d.text((34, 114), "AMERICAN BITCOIN", font=font(FONT_B, 12), fill=orange)
    d.text((34, 134), "~14.9 EH/s", font=font(FONT_B, 24), fill=ink)
    d.text((34, 166), "of miners move out", font=font(FONT_R, 12), fill=mute)
    d.text((34, 192), "gets up to", font=font(FONT_R, 12), fill=mute)
    d.text((34, 208), "~$460M", font=font(FONT_B, 28), fill=orange)
    d.line([(234, 182), (214, 182)], fill=slate, width=3)
    d.polygon([(214, 175), (214, 189), (204, 182)], fill=slate)
    # right: AI tenant in
    d.rounded_rectangle([430, 104, 620, 262], radius=14, fill=(255, 255, 255), outline=teal, width=3)
    d.text((444, 114), "AI MODEL DEVELOPER", font=font(FONT_B, 12), fill=teal)
    d.text((444, 134), "$7.2B", font=font(FONT_B, 30), fill=ink)
    d.text((444, 172), "18-year lease", font=font(FONT_B, 14), fill=ink)
    d.text((444, 194), "~$400M a year avg.", font=font(FONT_R, 12), fill=mute)
    d.text((444, 212), "net operating income", font=font(FONT_R, 12), fill=mute)
    d.text((444, 234), "build-out: Q2 2027", font=font(FONT_R, 12), fill=mute)
    d.line([(406, 182), (420, 182)], fill=slate, width=3)
    d.polygon([(420, 175), (420, 189), (430, 182)], fill=slate)
    d.rounded_rectangle([20, 276, 620, 312], radius=10, fill=(19, 78, 74))
    d.text((34, 285), "Tenant not named · ~$25M of American Bitcoin's payment is unconditional", font=font(FONT_B, 13), fill=(240, 253, 250))
    d.text((20, 326), "Sources: Hut 8 and American Bitcoin releases, Form 8-K (Dec. 1, 2026) · Hut 8 logo: Wikimedia Commons, CC BY 4.0", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Hut_8_Logo.png", "license": "CC BY 4.0", "url": "https://commons.wikimedia.org/wiki/File:Hut_8_Logo.png", "credit": "Hut 8 Mining Corp, via Wikimedia Commons (CC BY 4.0)"},
        {"file": "Hut 8 press release, Dec. 1, 2026", "license": "Facts cited", "url": "https://www.hut8.com/news-insights/press-releases/hut-8-signs-18-year-usd7-2-billion-lease-with-a-developer-of-frontier-ai-models-and-launches-its", "credit": "Hut 8"},
        {"file": "American Bitcoin EX-99.1, Dec. 1, 2026", "license": "Facts cited", "url": "https://www.sec.gov/Archives/edgar/data/1755953/000119312526482829/abtc-ex99_1.htm", "credit": "American Bitcoin"},
    ], "note": "Editorial diagram; logo for identification only, no endorsement implied."}


def thumb_wlfi_debt_repaid():
    """Purple 'debt down, pool still empty' board: World Liberty's Dolomite debt ~$31.3M (Nov. 29) to $7.4M (Dec. 1,
    15:53 UTC), ~4.99B WLFI collateral returned, ~$24M repaid in nine payments, ~$82M of USD1 still stuck (Bitquery,
    Dec. 1, 2026); WLFI Kraken record low $0.01229 (Nov. 30) and Dec. 1 high $0.01677 (public OHLC, read 19:05 UTC).
    No logos."""
    base = gradient_bg(top=(46, 16, 101), bottom=(17, 8, 38))
    d = Draw(base)
    ink, mute, lil, grn, red, amber = (250, 245, 255), (196, 181, 253), (167, 139, 250), (74, 222, 128), (248, 113, 113), (251, 191, 36)
    d.text((24, 20), "WORLD LIBERTY ON DOLOMITE · DEC. 1, 2026", font=font(FONT_B, 13), fill=lil)
    d.text((24, 42), "Its debt is down. The pool is still empty.", font=font(FONT_B, 21), fill=ink)
    # debt bars
    d.text((24, 88), "World Liberty's USD1 debt", font=font(FONT_R, 12), fill=mute)
    x0, maxw = 24, 330
    d.rounded_rectangle([x0, 108, x0 + maxw, 146], radius=10, fill=(91, 33, 182))
    d.text((x0 + 12, 116), "~$31.3M · Nov. 29", font=font(FONT_B, 16), fill=ink)
    w2 = maxw * 7.4 / 31.3
    d.rounded_rectangle([x0, 156, x0 + w2, 194], radius=10, fill=grn)
    d.text((x0 + w2 + 10, 164), "$7.4M · Dec. 1", font=font(FONT_B, 16), fill=grn)
    d.text((24, 206), "~$24M repaid in 9 payments · 4.99B WLFI collateral returned", font=font(FONT_R, 11), fill=mute)
    # stuck pool tile
    d.rounded_rectangle([382, 86, 620, 222], radius=14, fill=(30, 10, 60), outline=red, width=3)
    d.text((398, 98), "LENDERS' USD1 STILL STUCK", font=font(FONT_B, 11), fill=red)
    d.text((398, 120), "~$82M", font=font(FONT_B, 42), fill=ink)
    d.text((398, 176), "repaid coins left the pool", font=font(FONT_R, 12), fill=mute)
    d.text((398, 194), "within about a minute", font=font(FONT_R, 12), fill=mute)
    # WLFI price strip
    d.rounded_rectangle([24, 236, 620, 306], radius=12, fill=(30, 10, 60))
    d.text((40, 246), "WLFI on Kraken", font=font(FONT_B, 12), fill=lil)
    d.text((40, 268), "record low", font=font(FONT_R, 11), fill=mute)
    d.text((40, 282), "$0.01229 (Nov. 30)", font=font(FONT_B, 14), fill=red)
    d.text((236, 268), "after the news", font=font(FONT_R, 11), fill=mute)
    d.text((236, 282), "high $0.01677 (Dec. 1)", font=font(FONT_B, 14), fill=grn)
    d.text((452, 268), "before the crash", font=font(FONT_R, 11), fill=mute)
    d.text((452, 282), "~$0.042 (Nov. 27)", font=font(FONT_B, 14), fill=amber)
    d.text((24, 326), "Sources: Bitquery on-chain analysis; World Liberty via CoinDesk (Dec. 1, 2026); Kraken WLFI/USD hourly OHLC", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bitquery investigation, Dec. 1, 2026", "license": "Facts cited", "url": "https://bitquery.io/investigations/usd1-dolomite-pool-stuck-lenders", "credit": "Bitquery"},
        {"file": "CoinDesk, Dec. 1, 2026", "license": "Facts cited", "url": "https://www.coindesk.com/business/2026/12/01/wlfi-surges-as-trump-backed-world-liberty-financial-cuts-ties-with-dolomite-lending-pool", "credit": "CoinDesk"},
        {"file": "Kraken public OHLC API WLFIUSD 1h", "license": "Public market data", "url": "https://api.kraken.com/0/public/OHLC?pair=WLFIUSD&interval=60", "credit": "Kraken"},
    ], "note": "Editorial illustration; no project or exchange logo."}



def thumb_btc_etf_streak_board():
    """Charcoal/crimson 'streak counter': 10 straight days of U.S. spot bitcoin ETF net outflows (Farside daily totals,
    Nov. 17 to Dec. 1, 2026, read Dec. 2) as bars, with the running total reaching -$4,178.9M, against June's record
    run of about $4.4B in 13 days (SoSoValue via CoinDesk, Dec. 2). Bitcoin logo (Wikimedia Commons, public domain)."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(38, 12, 16), bottom=(14, 10, 12))
    d = Draw(base)
    ink, mute, red, pink, amber = (255, 241, 242), (214, 180, 184), (239, 68, 68), (252, 165, 165), (251, 191, 36)
    days = [("Nov 17", 239.9), ("18", 306.5), ("19", 582.3), ("20", 669.2), ("23", 569.7), ("24", 231.4),
            ("25", 453.0), ("27", 389.0), ("30", 423.5), ("Dec 1", 314.4)]
    d.text((24, 18), "SPOT BITCOIN ETF OUTFLOW STREAK", font=font(FONT_B, 13), fill=pink)
    d.text((24, 38), "10 straight days of net outflows", font=font(FONT_B, 22), fill=ink)
    paste_contain(base, logo, (566, 14, 56, 56), pad=2)
    # bars hang down from a zero line
    x0, y0, bw, gap, scale = 28, 96, 34, 9, 150 / 670
    d.line([(x0 - 6, y0), (x0 + 10 * (bw + gap), y0)], fill=(120, 90, 94), width=1)
    run = 0.0
    for i, (lab, v) in enumerate(days):
        x = x0 + i * (bw + gap); run += v
        d.rounded_rectangle([x, y0, x + bw, y0 + v * scale], radius=4, fill=red)
        d.text((x + bw / 2, y0 + v * scale + 4), f"{v:.0f}", font=font(FONT_B, 10), fill=pink, anchor="ma")
        d.text((x + bw / 2, 284), lab, font=font(FONT_R, 9), fill=mute, anchor="ma")
    d.text((x0, 300), "daily net outflow, US$ million (Farside Investors)", font=font(FONT_R, 10), fill=mute)
    # running total tile
    d.rounded_rectangle([462, 92, 616, 222], radius=14, fill=(24, 8, 10), outline=red, width=3)
    d.text((476, 104), "10-DAY TOTAL", font=font(FONT_B, 11), fill=pink)
    d.text((476, 126), "-$4.18B", font=font(FONT_B, 29), fill=ink)
    d.text((476, 170), "incl. -$314.4M", font=font(FONT_R, 12), fill=mute)
    d.text((476, 188), "on Dec. 1", font=font(FONT_R, 12), fill=mute)
    d.rounded_rectangle([462, 232, 616, 300], radius=12, fill=(40, 26, 8))
    d.text((476, 242), "JUNE RECORD RUN", font=font(FONT_B, 10), fill=amber)
    d.text((476, 260), "~$4.4B", font=font(FONT_B, 20), fill=amber)
    d.text((476, 284), "in 13 days", font=font(FONT_R, 11), fill=mute)
    d.text((24, 326), "Sources: Farside Investors daily totals (read Dec. 2, 2026); SoSoValue via CoinDesk", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Farside Investors Bitcoin ETF flow table", "license": "Facts cited", "url": "https://farside.co.uk/btc/", "credit": "Farside Investors"},
        {"file": "CoinDesk, Dec. 2, 2026", "license": "Facts cited", "url": "https://www.coindesk.com/markets/2026/12/02/spot-bitcoin-etf-outflow-streak-hits-10-days-as-price-rebound-fades", "credit": "CoinDesk (SoSoValue data)"},
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Wikimedia Commons"},
    ]}


def thumb_occ_fdic_stablecoin_hearing():
    """Cream 'hearing board': OCC seal + FDIC seal (Wikimedia Commons, U.S. government works, public domain) with what
    each regulator said at the House Financial Services hearing on Dec. 1, 2026 (The Block, Cointelegraph; Hill's
    written testimony). USD1 low about $0.94 as cited by Rep. Liccardo."""
    occ = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/a/a0/Seal_of_the_Office_of_the_Comptroller_of_the_Currency.svg", CACHE/"occ-seal.svg")).convert("RGBA")
    fdic = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/b/bd/Seal_of_the_United_States_Federal_Deposit_Insurance_Corporation.svg", CACHE/"fdic-seal.svg")).convert("RGBA")
    paper, ink, mute, navy, green = (247, 244, 236), (24, 24, 27), (100, 96, 90), (30, 58, 138), (185, 28, 28)
    base = Image.new("RGB", sz((W, H)), paper)
    d = Draw(base)
    d.rectangle([0, 10, W, 14], fill=navy)
    d.text((24, 24), "HOUSE FINANCIAL SERVICES HEARING · DEC. 1, 2026", font=font(FONT_B, 13), fill=navy)
    d.text((24, 44), "Two bank regulators on stablecoins", font=font(FONT_B, 21), fill=ink)
    for i, (seal, who, l1, l2, l3) in enumerate([
            (occ, "OCC", "plans to look into USD1's", "weekend loss of its $1 peg", "(low about $0.94)"),
            (fdic, "FDIC", "deposit insurance fund should", "not pay for a failed", "stablecoin-issuing bank")]):
        x = 24 + i * 304
        d.rounded_rectangle([x, 84, x + 288, 300], radius=16, fill=(255, 255, 255), outline=(214, 208, 196), width=2)
        paste_contain(base, seal, (x + 84, 92, 120, 120), pad=2)
        d.text((x + 144, 216), who, font=font(FONT_B, 18), fill=navy, anchor="ma")
        for j, ln in enumerate((l1, l2, l3)):
            d.text((x + 144, 242 + j * 17), ln, font=font(FONT_R if j < 2 or i == 1 else FONT_B, 13), fill=ink if j < 2 or i == 1 else green, anchor="ma")
    d.text((24, 316), "Sources: The Block, Cointelegraph (Dec. 2, 2026); FDIC Chairman Travis Hill written testimony. Seals: public domain", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_the_Office_of_the_Comptroller_of_the_Currency.svg", "license": "Public domain (U.S. government)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_Office_of_the_Comptroller_of_the_Currency.svg", "credit": "OCC"},
        {"file": "Seal_of_the_United_States_Federal_Deposit_Insurance_Corporation.svg", "license": "Public domain (U.S. government)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Federal_Deposit_Insurance_Corporation.svg", "credit": "FDIC"},
        {"file": "The Block, Dec. 2, 2026", "license": "Facts cited", "url": "https://www.theblock.co/news/regulation/2026-12-02-us-occ-world-liberty-usd1-stablecoin-depegging-dolomite-448986", "credit": "The Block"},
        {"file": "FDIC Chairman Travis Hill written testimony, Dec. 1, 2026", "license": "Public record", "url": "https://financialservices.house.gov/uploadedfiles/hhrg-119-ba00-wstate-hillt-20261201.pdf", "credit": "House Financial Services Committee"},
    ], "note": "Official seals used for identification only."}



def thumb_binance_dust_notices():
    """On-chain court notice diagram: dust transactions with an OP_RETURN "Please see" link to the ADGM freezing order
    went to 23,444 hack-linked addresses holding 21,543 BTC, ~85% in 19 FBI-flagged addresses (Galaxy Research via
    CryptoSlate; Onchain Beat, Dec. 1, 2026). Binance logo: Wikimedia Commons (identification only)."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/e/e8/Binance_Logo.svg", CACHE/"binance-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(252, 248, 238), bottom=(238, 228, 206))
    d = Draw(base)
    ink, mute, red, gold, slate = (28, 25, 23), (87, 83, 78), (185, 28, 28), (202, 138, 4), (120, 113, 108)
    d.rounded_rectangle([20, 16, 190, 70], radius=12, fill=(24, 26, 32))
    paste_contain(base, logo, (28, 20, 154, 46), pad=2)
    d = Draw(base)
    d.text((208, 20), "A court notice, sent on the blockchain", font=font(FONT_B, 19), fill=ink)
    d.text((208, 48), "Dec. 1, 2026 · Abu Dhabi (ADGM) freezing order, up to $6.5B", font=font(FONT_R, 12), fill=mute)
    # transaction card
    d.rounded_rectangle([20, 92, 250, 290], radius=14, fill=(28, 25, 23))
    d.text((36, 104), "BITCOIN TRANSACTION", font=font(FONT_B, 12), fill=(250, 204, 21))
    d.text((36, 128), "OP_RETURN note:", font=font(FONT_R, 12), fill=(214, 211, 209))
    d.rounded_rectangle([34, 148, 236, 184], radius=8, fill=(68, 64, 60))
    d.text((44, 156), "\"Please see\" + link", font=font(FONT_B, 15), fill=(255, 255, 255))
    d.text((36, 196), "English · Chinese · Korean", font=font(FONT_R, 12), fill=(214, 211, 209))
    d.text((36, 222), "294 to 546 sats", font=font(FONT_B, 15), fill=(250, 204, 21))
    d.text((36, 244), "per address (dust)", font=font(FONT_R, 12), fill=(214, 211, 209))
    d.text((36, 264), "batch cost ~0.095 BTC", font=font(FONT_R, 12), fill=(214, 211, 209))
    # address grid: fan of lines then dots
    gx0, gy0, cols, rows, step = 352, 100, 12, 8, 22
    for r in range(rows):
        d.line([(250, 190), (gx0 - 4, gy0 + r * step + 5)], fill=(214, 200, 170), width=1)
    k = 0
    for r in range(rows):
        for c in range(cols):
            x, y = gx0 + c * step, gy0 + r * step
            funded = (k % 17 == 3)
            big = k in (5, 30, 61)
            col = red if big else (gold if funded else (190, 180, 160))
            rad = 7 if big else 5
            d.ellipse([x - rad + 5, y - rad + 5, x + rad + 5, y + rad + 5], fill=col)
            k += 1
    d.rounded_rectangle([352, 282, 620, 312], radius=8, fill=(255, 255, 255))
    d.ellipse([362, 291, 374, 303], fill=red); d.text((378, 289), "FBI-flagged", font=font(FONT_R, 11), fill=ink)
    d.ellipse([456, 291, 468, 303], fill=gold); d.text((472, 289), "funded", font=font(FONT_R, 11), fill=ink)
    d.ellipse([528, 291, 540, 303], fill=(190, 180, 160)); d.text((544, 289), "empty", font=font(FONT_R, 11), fill=ink)
    d.text((262, 92), "23,444", font=font(FONT_B, 13), fill=ink)
    d.text((262, 108), "addresses", font=font(FONT_R, 10), fill=mute)
    d.text((262, 232), "21,543 BTC", font=font(FONT_B, 11), fill=red)
    d.text((262, 246), "held; ~85% in", font=font(FONT_R, 10), fill=mute)
    d.text((262, 258), "19 wallets", font=font(FONT_R, 10), fill=mute)
    d.text((20, 326), "Sources: Galaxy Research via CryptoSlate; Onchain Beat (Dec. 1, 2026). Dots are illustrative. Binance logo: Wikimedia Commons", font=font(FONT_R, 9), fill=slate)
    return base, {"kind": "composite", "sources": [
        {"file": "Binance_Logo.svg", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:Binance_Logo.svg", "credit": "Binance, via Wikimedia Commons"},
        {"file": "CryptoSlate, Dec. 1, 2026", "license": "Facts cited", "url": "https://cryptoslate.com/binance-uses-bitcoin-itself-to-serve-north-korean-hackers-with-a-6-5-billion-court-order/", "credit": "CryptoSlate / Galaxy Research"},
        {"file": "Onchain Beat, Dec. 1, 2026", "license": "Facts cited", "url": "https://onchainbeat.com/news/2026/12/binance-served-a-court-order-on-23-444-bitcoin-addresses/", "credit": "Onchain Beat"},
    ], "note": "Editorial diagram; logo for identification only, no endorsement implied."}


def thumb_fireblocks_pqb():
    """Hash-lock table diagram for Fireblocks' Post-Quantum Bitcoin: a table of hashed one-time secrets, some revealed
    per spend; ~$3 GPU cost per spend vs ~$59 (QSB); 4,696 vs 9,923-byte lock; no soft fork; via MARA Slipstream
    (Fireblocks blog, Dec. 1, 2026). Fireblocks logo: Wikimedia Commons, CC BY-SA 4.0."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/5/54/Fireblocks.png", CACHE/"fireblocks-logo.png")).convert("RGBA")
    bb = logo.getbbox(); logo = logo.crop(bb) if bb else logo
    base = gradient_bg(top=(248, 250, 252), bottom=(226, 232, 240))
    d = Draw(base)
    ink, mute, orange, slate, blue = (15, 23, 42), (71, 85, 105), (234, 88, 12), (100, 116, 139), (30, 64, 175)
    d.rounded_rectangle([20, 16, 200, 70], radius=12, fill=(255, 255, 255), outline=(203, 213, 225), width=1)
    paste_contain(base, logo, (30, 22, 160, 42), pad=2)
    d = Draw(base)
    d.text((218, 20), "Post-Quantum Bitcoin (PQB)", font=font(FONT_B, 20), fill=ink)
    d.text((218, 48), "Dec. 1, 2026 · open source · no soft fork", font=font(FONT_R, 12), fill=mute)
    # hash table
    d.rounded_rectangle([20, 88, 330, 300], radius=14, fill=(15, 23, 42))
    d.text((36, 98), "LOCK: TABLE OF HASHED SECRETS", font=font(FONT_B, 11), fill=(148, 163, 184))
    lit = {(0, 2), (1, 5), (2, 1), (3, 6), (4, 3), (5, 0), (1, 8), (4, 9), (2, 7)}
    for r in range(6):
        for c in range(10):
            x, y = 36 + c * 28, 120 + r * 28
            on = (r, c) in lit
            d.rounded_rectangle([x, y, x + 22, y + 22], radius=4, fill=(249, 115, 22) if on else (51, 65, 85))
    d.text((36, 290 - 6), "lit = secrets revealed by one spend", font=font(FONT_R, 10), fill=(203, 213, 225))
    # right stats
    d.rounded_rectangle([346, 88, 620, 176], radius=14, fill=(255, 255, 255), outline=orange, width=2)
    d.text((360, 96), "GPU COST PER SPEND", font=font(FONT_B, 11), fill=orange)
    d.text((360, 114), "~$3", font=font(FONT_B, 36), fill=ink)
    d.text((452, 122), "vs ~$59 for", font=font(FONT_R, 12), fill=mute)
    d.text((452, 140), "the earlier QSB", font=font(FONT_R, 12), fill=mute)
    d.rounded_rectangle([346, 186, 620, 240], radius=14, fill=(255, 255, 255), outline=blue, width=2)
    d.text((360, 194), "LOCKING SCRIPT", font=font(FONT_B, 11), fill=blue)
    d.text((360, 212), "4,696 bytes vs 9,923", font=font(FONT_B, 16), fill=ink)
    d.rounded_rectangle([346, 250, 620, 300], radius=14, fill=(15, 23, 42))
    d.text((360, 258), "Nodes won't relay it:", font=font(FONT_B, 12), fill=(255, 255, 255))
    d.text((360, 278), "sent straight to miners (MARA)", font=font(FONT_R, 12), fill=(203, 213, 225))
    d.text((20, 326), "Source: Fireblocks blog (Dec. 1, 2026); unaudited research code. Fireblocks logo: Wikimedia Commons, CC BY-SA 4.0", font=font(FONT_R, 9), fill=slate)
    return base, {"kind": "composite", "sources": [
        {"file": "Fireblocks.png", "license": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Fireblocks.png", "credit": "Fireblocks, via Wikimedia Commons (CC BY-SA 4.0)"},
        {"file": "Fireblocks blog, Dec. 1, 2026", "license": "Facts cited", "url": "https://www.fireblocks.com/blog/post-quantum-bitcoin-pqb-launch", "credit": "Fireblocks"},
    ], "note": "Editorial diagram; logo for identification only, no endorsement implied."}




def thumb_fbi_fake_vc_collateral():
    """Dark 'inbox to drained wallet' diagram: FBI seal (Wikimedia Commons, public domain U.S. government insignia), a
    fake investor email, the Amsterdam / Barcelona meeting and the request to prove crypto worth 10%+ of the deal
    (FBI IC3 PSA I-120126-PSA, Dec. 1, 2026)."""
    seal = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/d/da/Seal_of_the_Federal_Bureau_of_Investigation.svg", CACHE/"fbi-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(40, 10, 14), bottom=(14, 10, 20))
    d = Draw(base)
    red, amber, white, mute, card = (239, 68, 68), (251, 191, 36), (255, 255, 255), (203, 190, 190), (255, 251, 245)
    paste_contain(base, seal, (16, 14, 96, 96), pad=2)
    d = Draw(base)
    d.text((120, 26), "FBI WARNING · DEC. 1, 2026", font=font(FONT_B, 13), fill=amber)
    d.text((120, 46), "Fake European \"investors\"", font=font(FONT_B, 24), fill=white)
    d.text((120, 78), "target U.S. startups for their crypto", font=font(FONT_R, 15), fill=mute)
    # email card
    d.rounded_rectangle([20, 124, 236, 300], radius=12, fill=card)
    d.rectangle([20, 124, 236, 150], fill=(226, 232, 240))
    d.text((32, 130), "INBOX", font=font(FONT_B, 12), fill=(71, 85, 105))
    d.text((32, 160), "From: \"European VC\"", font=font(FONT_B, 12), fill=(30, 41, 59))
    d.text((32, 180), "Re: investment terms", font=font(FONT_R, 12), fill=(30, 41, 59))
    for i, w_ in enumerate((180, 160, 172, 120)):
        d.rounded_rectangle([32, 204 + i * 14, 32 + w_, 212 + i * 14], radius=3, fill=(203, 213, 225))
    d.text((32, 266), "months of talks, NDAs", font=font(FONT_R, 11), fill=(100, 116, 139))
    d.text((32, 281), "letters of intent", font=font(FONT_R, 11), fill=(100, 116, 139))
    # arrow 1
    d.line([(242, 212), (270, 212)], fill=amber, width=3)
    d.polygon([(270, 205), (280, 212), (270, 219)], fill=amber)
    # meeting pin + request
    d.rounded_rectangle([286, 124, 452, 300], radius=12, fill=(60, 18, 24), outline=amber, width=2)
    d.ellipse([351, 136, 387, 172], fill=amber)
    d.ellipse([363, 148, 375, 160], fill=(60, 18, 24))
    d.polygon([(355, 164), (383, 164), (369, 186)], fill=amber)
    d.text((369, 194), "Amsterdam", font=font(FONT_B, 13), fill=white, anchor="ma")
    d.text((369, 212), "or Barcelona", font=font(FONT_B, 13), fill=white, anchor="ma")
    d.text((369, 240), "\"Prove crypto", font=font(FONT_R, 13), fill=mute, anchor="ma")
    d.text((369, 258), "collateral of", font=font(FONT_R, 13), fill=mute, anchor="ma")
    d.text((369, 274), "10% or more\"", font=font(FONT_B, 15), fill=amber, anchor="ma")
    # arrow 2
    d.line([(458, 212), (486, 212)], fill=red, width=3)
    d.polygon([(486, 205), (496, 212), (486, 219)], fill=red)
    # drained wallet
    d.rounded_rectangle([502, 150, 620, 250], radius=14, fill=(30, 20, 26), outline=red, width=3)
    d.rounded_rectangle([580, 184, 620, 216], radius=6, fill=red)
    d.ellipse([590, 194, 602, 206], fill=(30, 20, 26))
    d.text((540, 166), "0.00", font=font(FONT_B, 20), fill=red, anchor="ma")
    d.text((540, 196), "wallet", font=font(FONT_R, 12), fill=mute, anchor="ma")
    d.text((540, 212), "drained", font=font(FONT_B, 12), fill=red, anchor="ma")
    d.text((561, 262), "keys, transfer", font=font(FONT_R, 11), fill=mute, anchor="ma")
    d.text((561, 278), "or wallet link", font=font(FONT_R, 11), fill=mute, anchor="ma")
    d.text((20, 322), "Source: FBI IC3 alert I-120126-PSA (Dec. 1, 2026). FBI seal: Wikimedia Commons, public domain", font=font(FONT_R, 9), fill=(150, 130, 130))
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_the_Federal_Bureau_of_Investigation.svg", "license": "Public domain (U.S. government insignia)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_Federal_Bureau_of_Investigation.svg", "credit": "FBI"},
        {"file": "FBI IC3 PSA I-120126-PSA, Dec. 1, 2026", "license": "U.S. government publication", "url": "https://www.ic3.gov/PSA/2026/PSA261201", "credit": "FBI Internet Crime Complaint Center"},
    ], "note": "Editorial diagram; seal used for identification only, no endorsement by the FBI implied."}


def thumb_alpaca_finra_tokenized():
    """Light 'one roof' diagram: FINRA logo (Wikimedia Commons, public domain) over an Alpaca Clearing box holding both
    the real share and the token, fed by 300+ broker partners (Alpaca blog; CoinDesk, Dec. 2, 2026)."""
    finra = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/9/95/FINRA_logo.svg", CACHE/"finra-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(236, 253, 245), bottom=(209, 250, 229))
    d = Draw(base)
    ink, mute, green, teal, gold = (6, 40, 32), (55, 90, 80), (5, 150, 105), (15, 118, 110), (202, 138, 4)
    d.rounded_rectangle([20, 18, 176, 70], radius=10, fill=(255, 255, 255))
    paste_contain(base, finra, (28, 22, 140, 44), pad=2)
    d = Draw(base)
    d.text((194, 20), "APPROVAL ANNOUNCED DEC. 2, 2026", font=font(FONT_B, 13), fill=green)
    d.text((194, 40), "Tokenized stocks under one roof", font=font(FONT_B, 21), fill=ink)
    # brokers column
    for i in range(5):
        y = 102 + i * 40
        d.rounded_rectangle([24, y, 50, y + 32], radius=5, fill=(255, 255, 255), outline=teal, width=2)
        d.rectangle([29, y + 6, 45, y + 22], fill=(204, 251, 241))
        d.line([(52, y + 16), (150, 196)], fill=(110, 170, 150), width=1)
    d.text((22, 306), "300+ broker", font=font(FONT_B, 12), fill=ink)
    d.text((22, 322), "partners", font=font(FONT_B, 12), fill=ink)
    # roof + box
    d.polygon([(150, 128), (390, 88), (630, 128)], fill=green)
    d.text((390, 106), "ALPACA CLEARING", font=font(FONT_B, 13), fill=(255, 255, 255), anchor="ma")
    d.rounded_rectangle([160, 132, 620, 300], radius=14, fill=(255, 255, 255), outline=green, width=3)
    # share certificate
    d.rounded_rectangle([186, 154, 336, 260], radius=8, fill=(254, 249, 231), outline=gold, width=2)
    d.rectangle([196, 164, 326, 250], outline=(234, 179, 8), width=1)
    d.text((261, 174), "REAL SHARE", font=font(FONT_B, 13), fill=(120, 80, 5), anchor="ma")
    for i, w_ in enumerate((96, 80, 88)):
        d.rounded_rectangle([261 - w_ // 2, 200 + i * 12, 261 + w_ // 2, 205 + i * 12], radius=2, fill=(234, 210, 150))
    d.ellipse([247, 234, 275, 248], fill=(234, 179, 8))
    # swap arrows
    d.line([(350, 196), (430, 196)], fill=teal, width=3)
    d.polygon([(430, 189), (440, 196), (430, 203)], fill=teal)
    d.line([(360, 220), (440, 220)], fill=teal, width=3)
    d.polygon([(360, 213), (350, 220), (360, 227)], fill=teal)
    d.text((395, 232), "mint / redeem", font=font(FONT_R, 11), fill=mute, anchor="ma")
    # token hexagon
    cx, cy, r = 530, 206, 54
    import math
    pts = [(cx + r * math.cos(math.radians(60 * k - 30)), cy + r * math.sin(math.radians(60 * k - 30))) for k in range(6)]
    d.polygon(pts, fill=teal)
    d.text((cx, cy - 16), "TOKEN", font=font(FONT_B, 15), fill=(255, 255, 255), anchor="ma")
    d.text((cx, cy + 6), "on-chain", font=font(FONT_R, 12), fill=(204, 251, 241), anchor="ma")
    d.text((390, 272), "Shares behind 90%+ of tokenized stocks · $4B+ in custody", font=font(FONT_B, 12), fill=ink, anchor="ma")
    d.text((160, 322), "Sources: Alpaca blog; CoinDesk (Dec. 2, 2026). FINRA logo: Wikimedia Commons, public domain", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "FINRA_logo.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:FINRA_logo.svg", "credit": "Financial Industry Regulatory Authority"},
        {"file": "Alpaca blog, Dec. 2, 2026", "license": "Facts cited", "url": "https://alpaca.markets/blog/alpaca-secures-finra-custody-approval-for-digital-asset-securities/", "credit": "Alpaca"},
        {"file": "CoinDesk, Dec. 2, 2026", "license": "Facts cited", "url": "https://www.coindesk.com/business/2026/12/02/alpaca-s-finra-approval-could-bring-tokenized-stocks-to-hundreds-of-brokers-and-fintechs", "credit": "CoinDesk"},
    ], "note": "Editorial diagram; logo used for identification only, no endorsement by FINRA implied."}


def thumb_california_v_kalshi():
    """Cream 'court filing' caption page: Seal of California (Wikimedia Commons, public domain) v. Kalshi logo
    (Wikimedia Commons, public domain) with the remedies the complaint seeks ($2,500 per violation, restitution,
    injunction) and the AG's figure of nearly $800 million bet daily on Kalshi (California AG, Dec. 2, 2026)."""
    seal = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/thumb/0/0f/Seal_of_California.svg/960px-Seal_of_California.svg.png", CACHE/"california-seal.png")).convert("RGBA")
    kal = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/e/ee/Kalshi_logo.svg", CACHE/"kalshi-logo.svg")).convert("RGBA")
    paper, ink, mute, rule, navy, gold, red = (250, 248, 240), (24, 24, 27), (100, 96, 90), (220, 38, 38), (30, 58, 138), (180, 130, 20), (185, 28, 28)
    base = Image.new("RGB", sz((W, H)), paper)
    d = Draw(base)
    # pleading paper: line numbers + double red margin rule
    for i in range(1, 15):
        d.text((14, 6 + i * 23), str(i), font=font(FONT_R, 9), fill=(170, 165, 155))
    d.line([(36, 0), (36, H)], fill=rule, width=1)
    d.line([(39, 0), (39, H)], fill=rule, width=1)
    d.text((340, 18), "SUPERIOR COURT OF THE STATE OF CALIFORNIA", font=font(FONT_B, 13), fill=ink, anchor="ma")
    d.text((340, 36), "COUNTY OF SACRAMENTO · FILED DEC. 2, 2026", font=font(FONT_R, 11), fill=mute, anchor="ma")
    # seal  v.  logo
    d.rounded_rectangle([60, 62, 260, 214], radius=14, fill=(255, 255, 255), outline=(214, 208, 196), width=2)
    paste_contain(base, seal, (110, 68, 100, 100), pad=2)
    d = Draw(base)
    d.text((160, 174), "PEOPLE OF THE STATE", font=font(FONT_B, 11), fill=navy, anchor="ma")
    d.text((160, 190), "OF CALIFORNIA", font=font(FONT_B, 11), fill=navy, anchor="ma")
    d.text((320, 124), "v.", font=font(FONT_B, 30), fill=ink, anchor="ma")
    d.rounded_rectangle([380, 62, 600, 214], radius=14, fill=(255, 255, 255), outline=(214, 208, 196), width=2)
    paste_contain(base, kal, (400, 96, 180, 56), pad=2)
    d = Draw(base)
    d.text((490, 174), "KALSHIEX LLC", font=font(FONT_B, 11), fill=ink, anchor="ma")
    d.text((490, 190), "and KALSHI, INC.", font=font(FONT_B, 11), fill=ink, anchor="ma")
    # remedies chips
    chips = [("$2,500", "civil penalty per violation", red),
             ("Injunction", "stop sports contracts in CA", navy),
             ("~$800M", "bet daily on Kalshi (AG)", gold)]
    for i, (big, small, col) in enumerate(chips):
        x = 60 + i * 184
        d.rounded_rectangle([x, 226, x + 172, 290], radius=10, fill=(255, 255, 255), outline=col, width=2)
        d.text((x + 86, 234), big, font=font(FONT_B, 20), fill=col, anchor="ma")
        d.text((x + 86, 266), small, font=font(FONT_R, 11), fill=ink, anchor="ma")
    d.text((60, 300), "Illegal sports betting and bookmaking, the complaint says. Kalshi: \"not a sportsbook\"", font=font(FONT_R, 11), fill=ink)
    d.text((60, 318), "Sources: California Attorney General (Dec. 2, 2026); CoinDesk. Seal and logo: Wikimedia Commons", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_California.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_California.svg", "credit": "State of California"},
        {"file": "Kalshi_logo.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Kalshi_logo.svg", "credit": "Kalshi, via Wikimedia Commons"},
        {"file": "California AG press release, Dec. 2, 2026", "license": "Facts cited", "url": "https://oag.ca.gov/news/press-releases/attorney-general-bonta-files-lawsuit-against-kalshi-operating-illegal-sports", "credit": "California Attorney General"},
        {"file": "CoinDesk, Dec. 2, 2026", "license": "Facts cited", "url": "https://www.coindesk.com/policy/2026/12/02/california-calls-out-kalshi-as-illegal-gambling-operation-in-latest-state-lawsuit", "credit": "CoinDesk"},
    ], "note": "Editorial composite; seal and logo for identification only, no endorsement implied."}


def thumb_binance_usd1_thaw():
    """Icy 'thaw' diagram: a frozen block of 27,824,039.94 USD1 moved by the token's administrator from a hack-linked
    wallet to a Binance deposit address (CoinDesk, Dec. 2, 2026), plus SAFU at $500M of its $1B target (CoinDesk).
    Binance logo: Wikimedia Commons (identification only)."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/e/e8/Binance_Logo.svg", CACHE/"binance-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(224, 242, 254), bottom=(186, 214, 240))
    d = Draw(base)
    ink, mute, ice, deep, gold, white = (15, 23, 42), (51, 65, 85), (125, 211, 252), (12, 74, 110), (202, 138, 4), (255, 255, 255)
    d.text((24, 18), "BINANCE HACK RECOVERY · DEC. 1-2, 2026", font=font(FONT_B, 13), fill=deep)
    d.text((24, 38), "The first frozen funds come back", font=font(FONT_B, 22), fill=ink)
    # frozen wallet (ice block)
    d.rounded_rectangle([24, 92, 232, 262], radius=16, fill=(240, 249, 255), outline=ice, width=4)
    for k in range(6):
        d.line([(40 + k * 32, 100), (28 + k * 32, 124)], fill=(186, 230, 253), width=2)
    d.text((128, 128), "HACK-LINKED", font=font(FONT_B, 12), fill=mute, anchor="ma")
    d.text((128, 144), "WALLET (FROZEN)", font=font(FONT_B, 12), fill=mute, anchor="ma")
    d.ellipse([98, 170, 158, 230], fill=(22, 163, 74) if False else (250, 204, 21), outline=gold, width=3)
    d.text((128, 189), "USD1", font=font(FONT_B, 15), fill=ink, anchor="ma")
    d.text((128, 238), "\u2744 frozen since Oct.", font=font(FONT_R, 11), fill=deep, anchor="ma")
    # arrow with amount
    d.line([(240, 178), (392, 178)], fill=deep, width=4)
    d.polygon([(392, 168), (408, 178), (392, 188)], fill=deep)
    d.text((324, 140), "27,824,039.94", font=font(FONT_B, 16), fill=ink, anchor="ma")
    d.text((324, 160), "USD1", font=font(FONT_B, 13), fill=deep, anchor="ma")
    d.text((324, 192), "moved by the token's", font=font(FONT_R, 11), fill=mute, anchor="ma")
    d.text((324, 207), "administrator, no hacker key", font=font(FONT_R, 11), fill=mute, anchor="ma")
    # Binance box
    d.rounded_rectangle([414, 92, 616, 262], radius=16, fill=(24, 26, 32))
    paste_contain(base, logo, (430, 118, 170, 44), pad=2)
    d = Draw(base)
    d.text((515, 182), "deposit address", font=font(FONT_R, 12), fill=(214, 211, 209), anchor="ma")
    d.text((515, 204), "\"We have received", font=font(FONT_R, 11), fill=(250, 204, 21), anchor="ma")
    d.text((515, 220), "funds from @BitGo\"", font=font(FONT_R, 11), fill=(250, 204, 21), anchor="ma")
    # SAFU bar
    d.text((24, 278), "SAFU fund", font=font(FONT_B, 13), fill=ink)
    d.rounded_rectangle([110, 278, 616, 298], radius=8, fill=(255, 255, 255), outline=deep, width=1)
    d.rounded_rectangle([110, 278, 363, 298], radius=8, fill=gold)
    d.text((236, 281), "$500M in USDC", font=font(FONT_B, 11), fill=ink, anchor="ma")
    d.text((490, 281), "target $1B, no timeline", font=font(FONT_R, 11), fill=mute, anchor="ma")
    d.text((24, 316), "Sources: Binance on X; CoinDesk (Dec. 2, 2026). Binance logo: Wikimedia Commons", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Binance_Logo.svg", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:Binance_Logo.svg", "credit": "Binance, via Wikimedia Commons"},
        {"file": "Binance on X, Dec. 2, 2026", "license": "Facts cited", "url": "https://x.com/binance/status/2128121537773576601", "credit": "Binance"},
        {"file": "CoinDesk, Dec. 2, 2026", "license": "Facts cited", "url": "https://www.coindesk.com/markets/2026/12/02/trump-linked-usd1-s-administrator-moves-usd28-million-out-of-binance-hacker-s-wallet", "credit": "CoinDesk"},
        {"file": "CoinDesk, Dec. 2, 2026 (Teng interview)", "license": "Facts cited", "url": "https://www.coindesk.com/business/2026/12/02/binance-ceo-teng-apologizes-for-usd6-3-billion-north-korea-hack-leaves-safety-fund-timeline-open", "credit": "CoinDesk"},
    ], "note": "Editorial diagram; logo for identification only, no endorsement by Binance implied."}


def thumb_btc_nsa_quantum_drop():
    """Violet-black 'security alert' card: NSA seal (Wikimedia Commons, public domain U.S. government insignia) over a
    red line of Kraken BTC/USD hourly closes Dec. 2 00:00 UTC to Dec. 3 14:00 UTC (read Dec. 3, 14:02 UTC), the
    ~$58,870 Wednesday 7 p.m. ET level vs the ~$50,730 hourly low, and $2.2B+ liquidations (CoinGlass via CNBC)."""
    seal = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/8/8d/Seal_of_the_U.S._National_Security_Agency.svg", CACHE/"nsa-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(36, 20, 64), bottom=(10, 8, 20))
    d = Draw(base)
    ink, mute, red, violet, amber = (245, 243, 255), (196, 181, 253), (248, 113, 113), (167, 139, 250), (251, 191, 36)
    paste_contain(base, seal, (16, 12, 84, 84), pad=2)
    d = Draw(base)
    d.text((108, 20), "NSA POST-QUANTUM WARNING · DEC. 2-3, 2026", font=font(FONT_B, 12), fill=amber)
    d.text((108, 40), "Bitcoin falls to about $50,730", font=font(FONT_B, 22), fill=ink)
    d.text((108, 70), "lowest since August 2024", font=font(FONT_R, 14), fill=mute)
    vals = [59802.6, 59643.7, 59725.6, 59787.3, 60073.8, 59850.5, 59815.7, 60120.4, 60010.7, 59636.5, 59573.0,
            59960.1, 59962.1, 59775.6, 59535.7, 59643.4, 59682.5, 59494.0, 59340.0, 59728.9, 59584.4, 59115.9,
            59137.8, 58865.8, 59188.5, 59450.7, 59236.6, 59303.0, 58629.9, 56750.0, 56901.1, 56058.4, 55805.2,
            52993.5, 52819.6, 52413.3, 51323.1, 52406.0, 52662.3]
    x0, x1, y0, y1, lo, hi = 24, 420, 112, 296, 50000, 61000
    d.rounded_rectangle([16, 104, 430, 304], radius=12, fill=(20, 14, 36), outline=(76, 52, 120), width=1)
    for lvl in (52000, 56000, 60000):
        y = y1 - (lvl - lo) / (hi - lo) * (y1 - y0)
        d.line([(x0, y), (x1, y)], fill=(60, 44, 96), width=1)
        d.text((x0 + 2, y - 14), f"${lvl:,}", font=font(FONT_R, 9), fill=(150, 130, 200))
    pts = [(x0 + i * (x1 - x0) / (len(vals) - 1), y1 - (v - lo) / (hi - lo) * (y1 - y0)) for i, v in enumerate(vals)]
    d.line(pts, fill=red, width=3, joint="curve")
    lx, ly = pts[36]
    d.ellipse([lx - 5, ly - 5, lx + 5, ly + 5], fill=red, outline=ink, width=1)
    d.text((24, 308), "Kraken BTC/USD, hourly closes, Dec. 2 to Dec. 3 (UTC)", font=font(FONT_R, 9), fill=mute)
    # right tiles
    d.rounded_rectangle([444, 104, 620, 200], radius=14, fill=(40, 12, 24), outline=red, width=3)
    d.text((458, 114), "WED. 7 P.M. ET \u2192 LOW", font=font(FONT_B, 10), fill=(252, 165, 165))
    d.text((458, 134), "-14%", font=font(FONT_B, 30), fill=ink)
    d.text((458, 174), "$58,870 \u2192 $50,730", font=font(FONT_R, 12), fill=mute)
    d.rounded_rectangle([444, 210, 620, 304], radius=14, fill=(28, 22, 52), outline=violet, width=2)
    d.text((458, 220), "LIQUIDATED IN 24 H", font=font(FONT_B, 10), fill=violet)
    d.text((458, 240), "$2.2B+", font=font(FONT_B, 26), fill=ink)
    d.text((458, 278), "mostly bullish bets", font=font(FONT_R, 11), fill=mute)
    d.text((24, 326), "Sources: NSA; Kraken (read Dec. 3, 2026, 14:02 UTC); CoinGlass via CNBC. NSA seal: Wikimedia Commons, public domain", font=font(FONT_R, 8), fill=(150, 130, 200))
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_the_U.S._National_Security_Agency.svg", "license": "Public domain (U.S. government insignia)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_U.S._National_Security_Agency.svg", "credit": "National Security Agency"},
        {"file": "Kraken XBT/USD hourly OHLC, read Dec. 3, 2026, 14:02 UTC", "license": "Market data", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Kraken"},
        {"file": "CNBC, Dec. 3, 2026", "license": "Facts cited", "url": "https://www.cnbc.com/2026/12/03/bitcoin-btc-crypto-quantum-security-risks.html", "credit": "CNBC (CoinGlass data)"},
    ], "note": "Editorial chart; seal shown for identification only, no endorsement implied."}


def thumb_apechain_doubling_stairs():
    """Blue 'doubling staircase': 28 doublings from 1 APE to 268,435,456 (2^28) in one transaction (Quit on X,
    Unchained math), and the split of the ~268M fake APE: 138M bridged to Ethereum and sold vs ~130M frozen on ApeChain
    (Quit on X, Dec. 2, 2026). No logo; editorial diagram."""
    base = gradient_bg(top=(219, 234, 254), bottom=(191, 219, 254))
    d = Draw(base)
    ink, mute, blue, deep, red, ice = (15, 23, 42), (51, 65, 85), (0, 84, 250), (30, 58, 138), (220, 38, 38), (14, 165, 233)
    d.text((24, 18), "APECHAIN EXPLOIT · DEC. 2, 2026", font=font(FONT_B, 13), fill=deep)
    d.text((24, 38), "1 APE, doubled 28 times", font=font(FONT_B, 22), fill=ink)
    d.text((24, 66), "all inside one transaction", font=font(FONT_R, 14), fill=mute)
    # staircase: bar heights proportional to the exponent (log scale)
    x0, base_y, bw, gap = 26, 292, 10, 3
    d.line([(x0 - 4, base_y), (x0 + 29 * (bw + gap), base_y)], fill=deep, width=1)
    for k in range(29):
        x = x0 + k * (bw + gap); hgt = 8 + k * 6.6
        d.rounded_rectangle([x, base_y - hgt, x + bw, base_y], radius=2, fill=blue if k < 28 else red)
    d.text((x0, base_y + 6), "1 APE", font=font(FONT_B, 11), fill=ink)
    d.text((x0 + 28 * (bw + gap) + bw, base_y + 6), "268,435,456", font=font(FONT_B, 11), fill=red, anchor="ra")
    d.text((x0, 104), "x2", font=font(FONT_B, 16), fill=blue)
    d.text((x0 + 26, 108), "each step (log scale)", font=font(FONT_R, 11), fill=mute)
    # split tiles
    d.rounded_rectangle([420, 92, 616, 186], radius=14, fill=(255, 255, 255), outline=red, width=3)
    d.text((434, 102), "BRIDGED TO ETHEREUM", font=font(FONT_B, 10), fill=red)
    d.text((434, 120), "138M APE", font=font(FONT_B, 24), fill=ink)
    d.text((434, 154), "~$9.87M when flagged,", font=font(FONT_R, 11), fill=mute)
    d.text((434, 168), "then sold", font=font(FONT_R, 11), fill=mute)
    d.rounded_rectangle([420, 196, 616, 290], radius=14, fill=(240, 249, 255), outline=ice, width=3)
    d.text((434, 206), "FROZEN ON APECHAIN", font=font(FONT_B, 10), fill=(3, 105, 161))
    d.text((434, 224), "~130M APE", font=font(FONT_B, 24), fill=ink)
    d.text((434, 258), "chain paused;", font=font(FONT_R, 11), fill=mute)
    d.text((434, 272), "to be removed from supply", font=font(FONT_R, 11), fill=mute)
    d.text((24, 322), "Sources: Quit and Michael Figge (Yuga Labs) on X; Blockaid via Cointelegraph (Dec. 2, 2026)", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Quit on X, Dec. 2, 2026", "license": "Facts cited", "url": "https://x.com/0xQuit/status/2128222775961944275", "credit": "Quit (Yuga Labs)"},
        {"file": "Michael Figge on X, Dec. 2, 2026", "license": "Facts cited", "url": "https://x.com/mfigge/status/2128275785756901426", "credit": "Michael Figge (Yuga Labs)"},
        {"file": "Cointelegraph, Dec. 2, 2026", "license": "Facts cited", "url": "https://cointelegraph.com/news/apecoin-drops-18-after-exploiter-turns-1-ape-into-99m", "credit": "Cointelegraph (Blockaid valuation)"},
    ], "note": "Editorial diagram, no logos."}


def thumb_coinbase_code_red_pq():
    """Red-black 'Code Red' card: official Coinbase icon (Wikimedia Commons, logo for identification), a diagram of
    the two address types Armstrong refers to (old P2PK output with the public key on-chain vs hashed address that
    keeps it hidden until spent; Coinbase blog Nov. 28, 2026; CoinDesk Dec. 3, 2026), COIN -10.4% intraday (CoinDesk
    live blog, 1:52 p.m. ET Dec. 3) and the PQ-CoreKMS signing pipeline target (Coinbase blog, Jul. 23, 2026)."""
    cb = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/5/5c/Coinbase_Icon.png", CACHE/"coinbase-icon.png")).convert("RGBA")
    base = gradient_bg(top=(70, 10, 18), bottom=(14, 6, 10))
    d = Draw(base)
    ink, mute, red, green, amber, blue = (255, 245, 245), (254, 202, 202), (248, 72, 72), (74, 222, 128), (251, 191, 36), (0, 82, 255)
    paste_contain(base, cb, (20, 16, 64, 64), pad=2)
    d = Draw(base)
    d.text((98, 20), "COINBASE · DEC. 3, 2026", font=font(FONT_B, 12), fill=amber)
    d.text((98, 38), "\"Code Red\" on post-quantum", font=font(FONT_B, 22), fill=ink)
    d.text((98, 66), "top priority through year-end", font=font(FONT_R, 13), fill=mute)
    # two address types
    d.rounded_rectangle([20, 100, 300, 196], radius=14, fill=(48, 12, 16), outline=red, width=3)
    d.text((34, 110), "OLDEST BITCOIN OUTPUTS (P2PK)", font=font(FONT_B, 10), fill=(252, 165, 165))
    d.text((34, 130), "public key visible", font=font(FONT_B, 17), fill=ink)
    d.text((34, 154), "on-chain for good", font=font(FONT_B, 17), fill=ink)
    d.ellipse([254, 132, 284, 162], outline=red, width=3)
    d.line([(279, 156), (292, 170)], fill=red, width=4)
    d.rounded_rectangle([20, 208, 300, 304], radius=14, fill=(14, 40, 26), outline=green, width=3)
    d.text((34, 218), "HASHED ADDRESSES", font=font(FONT_B, 10), fill=(134, 239, 172))
    d.text((34, 238), "key hidden until", font=font(FONT_B, 17), fill=ink)
    d.text((34, 262), "the coins are spent", font=font(FONT_B, 17), fill=ink)
    d.rounded_rectangle([256, 246, 286, 272], radius=4, fill=green)
    d.arc([260, 228, 282, 254], start=180, end=360, fill=green, width=4)
    d.text((34, 284), "where most Coinbase-custodied BTC sits", font=font(FONT_R, 10), fill=(187, 247, 208))
    # right tiles
    d.rounded_rectangle([318, 100, 620, 196], radius=14, fill=(255, 255, 255))
    d.text((334, 110), "COINBASE STOCK (COIN), DEC. 3", font=font(FONT_B, 10), fill=(127, 29, 29))
    d.text((334, 128), "-10.4%", font=font(FONT_B, 32), fill=(185, 28, 28))
    d.text((334, 170), "intraday, with bitcoin near $51,900", font=font(FONT_R, 11), fill=(71, 85, 105))
    d.rounded_rectangle([318, 208, 620, 304], radius=14, fill=(10, 24, 64), outline=blue, width=3)
    d.text((334, 218), "PQ-COREKMS PLAN (JULY 2026)", font=font(FONT_B, 10), fill=(147, 197, 253))
    d.text((334, 236), "post-quantum signing", font=font(FONT_B, 16), fill=ink)
    d.text((334, 258), "pipeline within a year;", font=font(FONT_B, 16), fill=ink)
    d.text((334, 282), "full PQ multi-party computation in 2-3 years", font=font(FONT_R, 10), fill=(191, 219, 254))
    d.text((20, 318), "Sources: Coinbase blog (Jul. 23, Nov. 28, 2026); CoinDesk (Dec. 3, 2026). Coinbase icon: Wikimedia Commons", font=font(FONT_R, 9), fill=(252, 165, 165))
    return base, {"kind": "composite", "sources": [
        {"file": "Coinbase_Icon.png", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:Coinbase_Icon.png", "credit": "Coinbase, via Wikimedia Commons"},
        {"file": "CoinDesk live updates, Dec. 3, 2026", "license": "Facts cited", "url": "https://www.coindesk.com/markets/2026/12/03/live-updates-bitcoin-nosedives-below-usd53-000-as-quantum-fears-grip-crypto", "credit": "CoinDesk"},
        {"file": "Coinbase blog, Jul. 23, 2026", "license": "Facts cited", "url": "https://www.coinbase.com/blog/what-coinbase-is-doing-to-prepare-for-post-quantum-cryptography", "credit": "Coinbase"},
        {"file": "Coinbase blog, Nov. 28, 2026", "license": "Facts cited", "url": "https://www.coinbase.com/blog/ai-and-cryptography-what-we-know-and-how-we-protect-client-assets", "credit": "Coinbase"},
    ], "note": "Editorial diagram; logo for identification only, no endorsement by Coinbase implied."}


def thumb_sec_tokenized_rulemaking():
    """Light slate card: SEC seal (Wikimedia Commons, public domain) + the path from the Sept. 17, 2026 five-year
    innovation exemption (no notice-and-comment) to the notice-and-comment rulemaking Atkins expects 'in the coming
    months' (SEC, Dec. 3, 2026), plus the 30-day issuer opt-out window (The Block, Dec. 3, 2026)."""
    sec = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/1/1c/Seal_of_the_United_States_Securities_and_Exchange_Commission.svg", CACHE/"sec-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(240, 253, 250), bottom=(204, 236, 230))
    d = Draw(base)
    ink, mute, teal, deep, orange = (15, 23, 42), (51, 65, 85), (13, 148, 136), (17, 94, 89), (234, 88, 12)
    paste_contain(base, sec, (540, 14, 80, 80), pad=2)
    d = Draw(base)
    d.text((24, 20), "SEC · DEC. 3, 2026", font=font(FONT_B, 13), fill=deep)
    d.text((24, 40), "Tokenized stocks: beyond", font=font(FONT_B, 22), fill=ink)
    d.text((24, 68), "the innovation exemption", font=font(FONT_B, 22), fill=ink)
    # step 1 box
    d.rounded_rectangle([24, 116, 250, 236], radius=14, fill=(255, 255, 255), outline=teal, width=3)
    d.text((40, 128), "NOW · SINCE SEPT. 17", font=font(FONT_B, 10), fill=teal)
    d.text((40, 148), "Innovation", font=font(FONT_B, 18), fill=ink)
    d.text((40, 172), "exemption", font=font(FONT_B, 18), fill=ink)
    d.text((40, 200), "five-year order, no public", font=font(FONT_R, 11), fill=mute)
    d.text((40, 215), "comment period first", font=font(FONT_R, 11), fill=mute)
    # arrow
    d.line([(258, 176), (370, 176)], fill=deep, width=4)
    d.polygon([(370, 166), (386, 176), (370, 186)], fill=deep)
    d.text((322, 150), "next", font=font(FONT_B, 12), fill=deep, anchor="ma")
    # step 2 box
    d.rounded_rectangle([394, 116, 620, 236], radius=14, fill=(255, 247, 237), outline=orange, width=3)
    d.text((410, 128), "\"IN THE COMING MONTHS\"", font=font(FONT_B, 10), fill=orange)
    d.text((410, 148), "Notice-and-", font=font(FONT_B, 18), fill=ink)
    d.text((410, 172), "comment rules", font=font(FONT_B, 18), fill=ink)
    d.text((410, 200), "wider range of securities,", font=font(FONT_R, 11), fill=mute)
    d.text((410, 215), "more trading models", font=font(FONT_R, 11), fill=mute)
    # opt-out strip
    d.rounded_rectangle([24, 252, 620, 304], radius=12, fill=(17, 94, 89))
    d.text((40, 262), "30 DAYS", font=font(FONT_B, 22), fill=(255, 255, 255))
    d.text((160, 262), "a company has to opt its stock out after a venue's", font=font(FONT_R, 12), fill=(204, 251, 241))
    d.text((160, 280), "notice; dozens did so at OKXICE, incl. Netflix and Home Depot", font=font(FONT_R, 12), fill=(204, 251, 241))
    d.text((24, 318), "Sources: SEC Chairman Paul Atkins, Dec. 3, 2026; The Block. SEC seal: Wikimedia Commons, public domain", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_the_United_States_Securities_and_Exchange_Commission.svg", "license": "Public domain (U.S. government)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Securities_and_Exchange_Commission.svg", "credit": "SEC"},
        {"file": "SEC, Opening Remarks at the Investor Advisory Committee Meeting, Dec. 3, 2026", "license": "Facts cited", "url": "https://www.sec.gov/newsroom/speeches-statements/atkins-opening-remarks-investor-advisory-committee-meeting-120326", "credit": "SEC"},
        {"file": "The Block, Dec. 3, 2026", "license": "Facts cited", "url": "https://www.theblock.co/news/regulation/2026-12-03-sec-chair-atkins-signals-broader-tokenized-securities-rulemaking-in-coming-months-449709", "credit": "The Block"},
    ], "note": "Editorial diagram; seal shown for identification only, no endorsement implied."}


def thumb_btc_devs_pq_roadmap():
    """Forest-green 'roadmap' card: Bitcoin logo (Wikimedia Commons, public domain), the three parts of the draft
    proposals promised by nine developers (post-quantum signature scheme, Bitcoin Script integration, at least one new
    output type) and the end-of-January-2027 drafting target (Delving Bitcoin joint statement, Dec. 3, 2026)."""
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(6, 46, 34), bottom=(4, 16, 14))
    d = Draw(base)
    ink, mute, mint, gold = (240, 253, 244), (167, 243, 208), (52, 211, 153), (247, 147, 26)
    paste_contain(base, btc, (20, 16, 64, 64), pad=2)
    d = Draw(base)
    d.text((98, 20), "NINE BITCOIN DEVELOPERS · DEC. 3, 2026", font=font(FONT_B, 12), fill=mint)
    d.text((98, 38), "Post-quantum signatures:", font=font(FONT_B, 22), fill=ink)
    d.text((98, 66), "\"our top priority\"", font=font(FONT_B, 18), fill=gold)
    steps = [("1", "Post-quantum", "signature scheme"), ("2", "Integration into", "Bitcoin Script"), ("3", "At least one", "new output type")]
    for i, (n, a, b) in enumerate(steps):
        y = 104 + i * 66
        d.rounded_rectangle([20, y, 372, y + 56], radius=12, fill=(10, 60, 44), outline=mint, width=2)
        d.ellipse([32, y + 12, 64, y + 44], fill=mint)
        d.text((48, y + 28), n, font=font(FONT_B, 18), fill=(6, 46, 34), anchor="mm")
        d.text((80, y + 8), a, font=font(FONT_B, 16), fill=ink)
        d.text((80, y + 30), b, font=font(FONT_B, 16), fill=mute)
        if i < 2:
            d.line([(48, y + 56), (48, y + 66)], fill=mint, width=3)
    d.rounded_rectangle([388, 104, 620, 214], radius=14, fill=(255, 247, 237))
    d.text((404, 114), "DRAFT PROPOSALS BY", font=font(FONT_B, 11), fill=(154, 52, 18))
    d.text((404, 134), "end of Jan.", font=font(FONT_B, 28), fill=(124, 45, 18))
    d.text((404, 170), "2027", font=font(FONT_B, 28), fill=(234, 88, 12))
    d.rounded_rectangle([388, 224, 620, 296], radius=14, fill=(4, 30, 24), outline=(110, 231, 183), width=2)
    d.text((404, 232), "NO ACTIVATION DATE", font=font(FONT_B, 11), fill=(110, 231, 183))
    d.text((404, 252), "public review first;", font=font(FONT_R, 12), fill=ink)
    d.text((404, 270), "adoption is up to users", font=font(FONT_R, 12), fill=ink)
    d.text((20, 318), "Source: Delving Bitcoin joint statement, Dec. 3, 2026. Bitcoin logo: Wikimedia Commons, public domain", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "Delving Bitcoin, Joint statement on post-quantum signature prioritization, Dec. 3, 2026", "license": "Facts cited", "url": "https://delvingbitcoin.org/t/joint-statement-on-post-quantum-signature-prioritization/3166", "credit": "Delving Bitcoin"},
    ], "note": "Editorial diagram; logo for identification only."}


def thumb_cftc_retail_marketing_rules():
    """Violet card: CFTC seal (Wikimedia Commons, public domain) and four marketing practices the Dec. 3, 2026
    proposal would bar or treat as presumptively violating (CFTC NPRM, pre-publication text, 226 pages, 60-day comments)."""
    cftc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/3/3e/Commodity_Futures_Trading_Commission_seal.svg", CACHE/"cftc-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(46, 16, 101), bottom=(15, 8, 36))
    d = Draw(base)
    ink, mute, lilac, red = (250, 245, 255), (221, 214, 254), (196, 181, 253), (248, 113, 113)
    paste_contain(base, cftc, (548, 12, 76, 76), pad=2)
    d = Draw(base)
    d.text((24, 20), "CFTC PROPOSAL · DEC. 3, 2026", font=font(FONT_B, 12), fill=lilac)
    d.text((24, 40), "New marketing rules for", font=font(FONT_B, 22), fill=ink)
    d.text((24, 68), "prediction markets", font=font(FONT_B, 22), fill=ink)
    tiles = [("WOULD BE BARRED", "Marketing that", "targets minors"), ("WOULD BE BARRED", "High-pressure", "sales tactics"),
             ("PRESUMED MISLEADING", "Influencers hiding", "platform ties"), ("PRESUMED VIOLATION", "\"Spin-the-wheel\"", "bonus promotions")]
    for i, (tag, a, b) in enumerate(tiles):
        x = 24 + (i % 2) * 302; y = 110 + (i // 2) * 92
        d.rounded_rectangle([x, y, x + 290, y + 80], radius=12, fill=(30, 12, 64), outline=red, width=2)
        cx, cy = x + 250, y + 40
        d.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], outline=red, width=3)
        d.line([(cx - 12, cy + 12), (cx + 12, cy - 12)], fill=red, width=3)
        d.text((x + 14, y + 10), tag, font=font(FONT_B, 10), fill=(252, 165, 165))
        d.text((x + 14, y + 28), a, font=font(FONT_B, 15), fill=ink)
        d.text((x + 14, y + 50), b, font=font(FONT_B, 15), fill=mute)
    d.rounded_rectangle([24, 296, 616, 312], radius=6, fill=(76, 29, 149))
    d.text((32, 298), "226-page proposal · comments for 60 days after Federal Register publication", font=font(FONT_B, 10), fill=ink)
    d.text((24, 322), "Source: CFTC, Regulation Customer Protection & Identification, Dec. 3, 2026. CFTC seal: Wikimedia Commons, public domain", font=font(FONT_R, 8), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Commodity_Futures_Trading_Commission_seal.svg", "license": "Public domain (U.S. government)", "url": "https://commons.wikimedia.org/wiki/File:Commodity_Futures_Trading_Commission_seal.svg", "credit": "CFTC"},
        {"file": "CFTC NPRM, Regulation Customer Protection & Identification, Dec. 3, 2026", "license": "Facts cited", "url": "https://www.cftc.gov/media/15106/NPRM_CustomerProtectionIdentification120326/download", "credit": "CFTC"},
    ], "note": "Editorial diagram; seal shown for identification only, no endorsement by the CFTC implied."}




def thumb_btc_etf_fund_breakdown_dec3():
    """Deep-teal 'fund board': Dec. 3, 2026 net flows per U.S. spot bitcoin ETF (Farside Investors, read Dec. 4):
    IBIT -420.4, FBTC -203.6, GBTC -59.4, BITB -17.8, BTC -11.1, ARKB -4.8, EZBC -3.0, MSBT +4.5; total -715.6.
    Glassnode $4B realized losses (via The Block). Bitcoin logo (Wikimedia Commons, public domain)."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(6, 46, 52), bottom=(4, 18, 24))
    d = Draw(base)
    ink, mute, red, green, aqua = (236, 254, 255), (153, 199, 204), (248, 113, 113), (74, 222, 128), (103, 232, 249)
    funds = [("IBIT", "BlackRock", -420.4), ("FBTC", "Fidelity", -203.6), ("GBTC", "Grayscale", -59.4),
             ("BITB", "Bitwise", -17.8), ("BTC", "Grayscale Mini", -11.1), ("ARKB", "ARK 21Shares", -4.8),
             ("EZBC", "Franklin", -3.0), ("MSBT", "Morgan Stanley", 4.5)]
    paste_contain(base, logo, (22, 16, 44, 44), pad=2)
    d.text((74, 18), "SPOT BITCOIN ETF FLOWS · DEC. 3, 2026", font=font(FONT_B, 13), fill=aqua)
    d.text((74, 36), "Net flow by fund, US$ million", font=font(FONT_B, 19), fill=ink)
    y0, rh, xz, scale = 80, 29, 262, 110 / 420.4
    d.line([(xz, y0 - 6), (xz, y0 + 8 * rh)], fill=(90, 140, 146), width=1)
    for i, (tk, nm, v) in enumerate(funds):
        y = y0 + i * rh
        d.text((22, y + 3), tk, font=font(FONT_B, 13), fill=ink)
        d.text((72, y + 5), nm, font=font(FONT_R, 10), fill=mute)
        if v < 0:
            d.rounded_rectangle([xz - max(3, -v * scale), y + 3, xz, y + rh - 7], radius=3, fill=red)
            d.text((xz + 6, y + 4), f"{v:,.1f}", font=font(FONT_B, 11), fill=(254, 202, 202))
        else:
            d.rounded_rectangle([xz, y + 3, xz + max(3, v * scale), y + rh - 7], radius=3, fill=green)
            d.text((xz + v * scale + 6, y + 4), f"+{v:,.1f}", font=font(FONT_B, 11), fill=(187, 247, 208))
    # total tile
    d.rounded_rectangle([452, 78, 618, 196], radius=14, fill=(40, 10, 14), outline=red, width=3)
    d.text((466, 90), "TOTAL, ONE DAY", font=font(FONT_B, 11), fill=(254, 202, 202))
    d.text((466, 110), "-$715.6M", font=font(FONT_B, 27), fill=ink)
    d.text((466, 152), "largest since", font=font(FONT_R, 12), fill=mute)
    d.text((466, 170), "May 27, 2026", font=font(FONT_R, 12), fill=mute)
    d.rounded_rectangle([452, 206, 618, 304], radius=14, fill=(6, 60, 68))
    d.text((466, 218), "REALIZED LOSSES", font=font(FONT_B, 11), fill=aqua)
    d.text((466, 238), "$4B", font=font(FONT_B, 27), fill=ink)
    d.text((466, 278), "record (Glassnode)", font=font(FONT_R, 11), fill=mute)
    d.text((22, 326), "Sources: Farside Investors (read Dec. 4, 2026); Glassnode via The Block", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Farside Investors Bitcoin ETF flow table", "license": "Facts cited", "url": "https://farside.co.uk/bitcoin-etf-flow-all-data/", "credit": "Farside Investors"},
        {"file": "The Block, Dec. 4, 2026", "license": "Facts cited", "url": "https://www.theblock.co/news/markets/2026-12-04-bitcoin-etfs-shed-716-million-as-volume-spikes-amid-largest-capitulation-day-ever-450147", "credit": "The Block (Glassnode data)"},
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Wikimedia Commons"},
    ]}


def thumb_metaplanet_15pct_sale_policy():
    """Black/ember board with Metaplanet's official wordmark (metaplanet.jp, shown for identification): donut of
    holdings with the ~15% sale guideline highlighted, plus the four listed uses of proceeds and the withdrawn
    100,000 BTC end-2026 target (Metaplanet notice, Dec. 4, 2026)."""
    wm = Image.open(fetch("https://api.metaplanet.jp/storage/v1/object/public/core/logos/internal/v2/metaplanet-wordmark-dark.svg", CACHE/"metaplanet-wordmark-dark.svg")).convert("RGBA")
    base = gradient_bg(top=(28, 16, 10), bottom=(8, 8, 10))
    d = Draw(base)
    ink, mute, mp, ember = (255, 247, 237), (214, 196, 182), (255, 116, 0), (253, 186, 116)
    paste_contain(base, wm, (20, 16, 250, 34), pad=2)
    d.text((22, 58), "Revised capital policy · Dec. 4, 2026", font=font(FONT_B, 15), fill=ember)
    # donut: 85% kept vs ~15% may be sold
    cx, cy, r = 128, 196, 92
    d.pieslice([cx - r, cy - r, cx + r, cy + r], start=-90, end=-90 + 306, fill=(120, 72, 40))
    d.pieslice([cx - r, cy - r, cx + r, cy + r], start=-90 + 306, end=270, fill=mp)
    d.ellipse([cx - 56, cy - 56, cx + 56, cy + 56], fill=(16, 11, 10))
    d.text((cx, cy - 18), "~15%", font=font(FONT_B, 26), fill=ink, anchor="mm")
    d.text((cx, cy + 12), "may be sold", font=font(FONT_R, 11), fill=mute, anchor="mm")
    d.text((cx, cy + 27), "in stages", font=font(FONT_R, 11), fill=mute, anchor="mm")
    x = 262
    d.text((x, 92), "USES OF ANY PROCEEDS", font=font(FONT_B, 12), fill=mp)
    for i, t in enumerate(["Share buybacks (if mNAV < 1.0x)", "Redeem MERCURY Class B shares",
                           "Income assets, e.g. STRC", "Buy bitcoin back"]):
        y = 116 + i * 26
        d.ellipse([x, y + 4, x + 8, y + 12], fill=mp)
        d.text((x + 16, y), t, font=font(FONT_R, 13), fill=ink)
    d.rounded_rectangle([x, 230, 618, 296], radius=12, fill=(44, 26, 16), outline=(120, 72, 40), width=2)
    d.text((x + 14, 240), "100,000 BTC by end-2026: WITHDRAWN", font=font(FONT_B, 13), fill=ink)
    d.text((x + 14, 266), "210,000 BTC kept as long-term goal, no deadline", font=font(FONT_R, 11), fill=mute)
    d.text((22, 326), "Source: Metaplanet notice, Dec. 4, 2026. Logo for identification only. No sale decided yet.", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "metaplanet-wordmark-dark.svg", "license": "Trademark of Metaplanet Inc., shown for identification", "url": "https://metaplanet.jp/en", "credit": "Metaplanet"},
        {"file": "Metaplanet: Notice Regarding Partial Revision of Capital Allocation Policy, Dec. 4, 2026", "license": "Facts cited", "url": "https://metaplanet.jp/disclosure-pdf/140120261204591921.pdf", "credit": "Metaplanet"},
    ], "note": "Editorial graphic; logo shown for identification only, no endorsement by Metaplanet implied."}


def thumb_btc_below_50k_two_years():
    """Cream 'long view' card: weekly-sampled Binance daily closes Jan. 1, 2024 to Dec. 3, 2026 (assets/history/btc.json,
    frozen at Dec. 3), the $50,000 line, the Aug. 5, 2024 intraday low ($49,000), the Oct. 6, 2025 record high ($126,200)
    and Friday Dec. 4, 2026's Kraken low (~$48,836, read 19:01 UTC). Bitcoin logo (Wikimedia Commons, public domain)."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    hist = json.loads((ROOT / "assets" / "history" / "btc.json").read_text())["d"]
    t0 = datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp(); t1 = datetime(2026, 12, 3, tzinfo=timezone.utc).timestamp()
    rows = [r for r in hist if t0 <= r[0] <= t1]
    rows = rows[::7] + ([rows[-1]] if (len(rows) - 1) % 7 else [])
    base = gradient_bg(top=(255, 250, 240), bottom=(245, 236, 220))
    d = Draw(base)
    ink, mute, orange, red, grid = (28, 25, 23), (87, 83, 78), (234, 128, 12), (200, 30, 30), (226, 214, 196)
    paste_contain(base, logo, (20, 14, 44, 44), pad=2)
    d.text((72, 16), "BITCOIN · JAN. 2024 TO DEC. 4, 2026", font=font(FONT_B, 13), fill=orange)
    d.text((72, 34), "Back below $50,000", font=font(FONT_B, 22), fill=ink)
    x0, x1, y0, y1, lo, hi = 60, 452, 92, 300, 40000, 130000
    tmin, tmax = rows[0][0], datetime(2026, 12, 4, 19, tzinfo=timezone.utc).timestamp()
    X = lambda t: x0 + (t - tmin) / (tmax - tmin) * (x1 - x0)
    Y = lambda v: y1 - (v - lo) / (hi - lo) * (y1 - y0)
    for lvl in (50000, 75000, 100000, 125000):
        d.line([(x0, Y(lvl)), (x1, Y(lvl))], fill=grid if lvl != 50000 else (180, 60, 60), width=1 if lvl != 50000 else 2)
        d.text((14, Y(lvl) - 7), f"${lvl // 1000}K", font=font(FONT_B if lvl == 50000 else FONT_R, 10), fill=red if lvl == 50000 else mute)
    for yr in (2025, 2026):
        tx = X(datetime(yr, 1, 1, tzinfo=timezone.utc).timestamp())
        d.line([(tx, y0), (tx, y1)], fill=grid, width=1)
        d.text((tx + 3, y1 + 4), str(yr), font=font(FONT_R, 10), fill=mute)
    d.text((x0 + 3, y1 + 4), "2024", font=font(FONT_R, 10), fill=mute)
    pts = [(X(r[0]), Y(r[4])) for r in rows]
    d.line(pts, fill=orange, width=3, joint="curve")
    d.line([pts[-1], (X(tmax), Y(48836.2))], fill=red, width=3)
    for t, v, c in ((datetime(2024, 8, 5, tzinfo=timezone.utc).timestamp(), 49000, red),
                    (datetime(2025, 10, 6, tzinfo=timezone.utc).timestamp(), 126200, orange),
                    (tmax, 48836.2, red)):
        d.ellipse([X(t) - 5, Y(v) - 5, X(t) + 5, Y(v) + 5], fill=c, outline=ink, width=1)
    d.text((X(datetime(2024, 8, 5, tzinfo=timezone.utc).timestamp()) - 30, Y(49000) + 8), "Aug. 5, 2024: $49,000", font=font(FONT_B, 10), fill=red)
    d.text((X(datetime(2025, 10, 6, tzinfo=timezone.utc).timestamp()) - 128, Y(126200) - 6), "Record $126,200", font=font(FONT_B, 10), fill=ink)
    # right tiles
    d.rounded_rectangle([470, 92, 622, 196], radius=14, fill=(254, 226, 226), outline=red, width=3)
    d.text((484, 102), "FRIDAY'S LOW", font=font(FONT_B, 11), fill=red)
    d.text((484, 124), "$48,836", font=font(FONT_B, 25), fill=ink)
    d.text((484, 164), "on Kraken, Dec. 4", font=font(FONT_R, 11), fill=mute)
    d.rounded_rectangle([470, 206, 622, 300], radius=14, fill=(255, 237, 213), outline=orange, width=2)
    d.text((484, 216), "FROM THE RECORD", font=font(FONT_B, 11), fill=(180, 83, 9))
    d.text((484, 238), "-61%", font=font(FONT_B, 27), fill=ink)
    d.text((484, 276), "Oct. 2025 to now", font=font(FONT_R, 11), fill=mute)
    d.text((14, 330), "Data: Binance daily closes (PlainBTC price history), weekly points; Kraken XBT/USD for Dec. 4. Logo: Wikimedia Commons", font=font(FONT_R, 8), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "assets/history/btc.json (Binance daily candles)", "license": "Market data", "url": "https://plainbtc.com/prices/bitcoin", "credit": "Binance via PlainBTC price history"},
        {"file": "Kraken XBT/USD 15-minute OHLC, read Dec. 4, 2026, 19:01 UTC", "license": "Market data", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Kraken"},
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Wikimedia Commons"},
    ], "note": "Editorial chart from public market data."}


def thumb_satoshi_era_p2pk_sweep():
    """Black/green 'block explorer' card: the block 29,989 reward (mined Dec. 16, 2009, 50 BTC in a P2PK output) spent in
    block 978,592 on Dec. 3, 2026 07:58 UTC to one P2WSH output of 49.99999962 BTC (mempool.space, checked by PlainBTC),
    plus at least 2,900 BTC from 58 addresses (Whale Alert via Cointelegraph, Dec. 4, 2026). No logo; editorial diagram."""
    base = gradient_bg(top=(6, 20, 14), bottom=(2, 8, 6))
    d = Draw(base)
    ink, mute, green, lime, amber = (220, 252, 231), (134, 180, 150), (34, 197, 94), (190, 242, 100), (251, 191, 36)
    for y in range(0, 360, 12):
        d.line([(0, y), (640, y)], fill=(10, 30, 20), width=1)
    d.text((22, 16), "ON-CHAIN · SATOSHI-ERA COINS WAKE UP", font=font(FONT_B, 13), fill=green)
    d.text((22, 36), "17 years untouched, then moved", font=font(FONT_B, 21), fill=ink)
    # from box
    d.rounded_rectangle([22, 82, 262, 206], radius=12, fill=(14, 36, 24), outline=amber, width=2)
    d.text((36, 92), "BLOCK 29,989", font=font(FONT_B, 15), fill=amber)
    d.text((36, 116), "mined Dec. 16, 2009", font=font(FONT_R, 12), fill=mute)
    d.text((36, 140), "50 BTC", font=font(FONT_B, 24), fill=ink)
    d.text((36, 178), "P2PK: public key visible", font=font(FONT_R, 12), fill=amber)
    # arrow
    d.line([(272, 144), (352, 144)], fill=lime, width=4)
    d.polygon([(352, 134), (368, 144), (352, 154)], fill=lime)
    d.text((276, 120), "Dec. 3, 2026", font=font(FONT_R, 10), fill=mute)
    # to box
    d.rounded_rectangle([378, 82, 618, 206], radius=12, fill=(14, 36, 24), outline=green, width=2)
    d.text((392, 92), "BLOCK 978,592", font=font(FONT_B, 15), fill=green)
    d.text((392, 116), "bc1qhy3z...p8wkwj", font=font(FONT_R, 12), fill=mute)
    d.text((392, 140), "49.99999962", font=font(FONT_B, 22), fill=ink)
    d.text((392, 178), "P2WSH: only a hash", font=font(FONT_R, 12), fill=green)
    # bottom tiles
    d.rounded_rectangle([22, 222, 318, 306], radius=12, fill=(10, 28, 18), outline=(40, 90, 60), width=1)
    d.text((36, 232), "MOVED IN ABOUT A DAY", font=font(FONT_B, 11), fill=green)
    d.text((36, 252), "2,900+ BTC", font=font(FONT_B, 24), fill=ink)
    d.text((36, 284), "from 58 addresses (Whale Alert)", font=font(FONT_R, 11), fill=mute)
    d.rounded_rectangle([330, 222, 618, 306], radius=12, fill=(10, 28, 18), outline=(40, 90, 60), width=1)
    d.text((344, 232), "BLOCK REWARDS SWEPT", font=font(FONT_B, 11), fill=green)
    d.text((344, 252), "27 x 50 BTC", font=font(FONT_B, 24), fill=ink)
    d.text((344, 284), "mined Dec. 2009 to Jan. 2010", font=font(FONT_R, 11), fill=mute)
    d.text((22, 326), "Sources: mempool.space (checked by PlainBTC); Unchained; Whale Alert via Cointelegraph, Dec. 4, 2026", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "mempool.space tx bb008701...ad9fe7", "license": "Public blockchain data", "url": "https://mempool.space/tx/bb008701cb9c9f858e64b8c49b03c0f8c27e0201082fb23db42e260815ad9fe7", "credit": "mempool.space"},
        {"file": "Unchained, Dec. 3, 2026", "license": "Facts cited", "url": "https://unchainedcrypto.com/owners-of-satoshi-era-bitcoin-rewards-move-69-million-out-of-old-public-key-format/", "credit": "Unchained"},
        {"file": "Cointelegraph, Dec. 4, 2026", "license": "Facts cited", "url": "https://cointelegraph.com/news/satoshi-era-bitcoin-awakenings-hit-23k-btc-cryptographic-war-mode", "credit": "Cointelegraph (Whale Alert data)"},
    ], "note": "Editorial diagram from public blockchain data."}


def _kraken_frozen_rows(pair):
    data = json.loads((ROOT / "tools" / "data" / f"kraken-{pair}-1h-dec3-4-2026.json").read_text())
    rows = next(v for k, v in data["result"].items() if k != "last")
    return [(int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in rows]


def thumb_btc_crash_42500_candles():
    """Near-black 'liquidation tape' card: Kraken XBT/USD hourly candles Dec. 4, 2026 00:00 UTC to Dec. 5 00:00 UTC
    (frozen JSON read Dec. 5, 00:05 UTC), Friday's low $42,500 (23:09 UTC) and TokenPost's $3.62B liquidations / 86.9% longs.
    Bitcoin logo (Wikimedia Commons, public domain)."""
    logo = Image.open(ROOT / "assets" / "img" / "coins" / "btc.png").convert("RGBA")
    t0 = datetime(2026, 12, 4, 0, tzinfo=timezone.utc).timestamp()
    rows = [r for r in _kraken_frozen_rows("XBTUSD") if r[0] >= t0 and r[0] < t0 + 24 * 3600]
    base = gradient_bg(top=(24, 10, 12), bottom=(8, 6, 8))
    d = Draw(base)
    ink, mute, red, green, orange, grid = (245, 245, 245), (160, 150, 150), (239, 68, 68), (34, 197, 94), (247, 147, 26), (60, 40, 44)
    paste_contain(base, logo, (18, 14, 44, 44), pad=2)
    d.text((70, 16), "BITCOIN · KRAKEN HOURLY · DEC. 4, 2026 (UTC)", font=font(FONT_B, 12), fill=orange)
    d.text((70, 33), "Leverage flush", font=font(FONT_B, 23), fill=ink)
    x0, x1, y0, y1, lo, hi = 58, 440, 80, 306, 41500, 53500
    Y = lambda v: y1 - (v - lo) / (hi - lo) * (y1 - y0)
    for lvl in (42000, 45000, 48000, 51000):
        d.line([(x0, Y(lvl)), (x1, Y(lvl))], fill=grid, width=1)
        d.text((12, Y(lvl) - 7), f"${lvl // 1000}K", font=font(FONT_R, 10), fill=mute)
    d.line([(x0, Y(50000)), (x1, Y(50000))], fill=(120, 110, 110), width=1)
    d.text((x1 - 44, Y(50000) - 14), "$50K", font=font(FONT_B, 10), fill=(200, 190, 190))
    n = len(rows); step = (x1 - x0) / n; bw = step * 0.62
    for i, (_t, o, h, l, c) in enumerate(rows):
        cx = x0 + step * (i + 0.5); col = green if c >= o else red
        d.line([(cx, Y(h)), (cx, Y(l))], fill=col, width=1)
        top, bot = Y(max(o, c)), Y(min(o, c))
        d.rectangle([cx - bw / 2, top, cx + bw / 2, max(bot, top + 1)], fill=col)
    li = max(range(n), key=lambda i: -rows[i][3]); lx = x0 + step * (li + 0.5)
    d.line([(x0, Y(42500)), (x1, Y(42500))], fill=red, width=1)
    d.text((x0 + 4, Y(42500) + 3), "low $42,500 at 23:09 UTC", font=font(FONT_B, 10), fill=(254, 202, 202))
    for hh in (0, 6, 12, 18):
        tx = x0 + step * hh
        d.text((tx + 2, y1 + 4), f"{hh:02d}:00", font=font(FONT_R, 9), fill=mute)
    d.rounded_rectangle([458, 84, 626, 196], radius=12, fill=(60, 14, 18), outline=red, width=2)
    d.text((472, 94), "FRIDAY'S LOW", font=font(FONT_B, 11), fill=(252, 165, 165))
    d.text((472, 116), "$42,500", font=font(FONT_B, 28), fill=ink)
    d.text((472, 160), "Kraken, 6:09 p.m. ET", font=font(FONT_R, 11), fill=mute)
    d.rounded_rectangle([458, 206, 626, 314], radius=12, fill=(40, 24, 10), outline=orange, width=2)
    d.text((472, 218), "LIQUIDATED, 24H", font=font(FONT_B, 11), fill=orange)
    d.text((472, 240), "$3.62B", font=font(FONT_B, 28), fill=ink)
    d.text((472, 284), "86.9% were longs", font=font(FONT_R, 11), fill=mute)
    d.text((12, 332), "Data: Kraken XBT/USD hourly OHLC; liquidations: TokenPost, Dec. 4, 2026. Logo: Wikimedia Commons", font=font(FONT_R, 8), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "tools/data/kraken-XBTUSD-1h-dec3-4-2026.json (Kraken XBT/USD hourly OHLC, read Dec. 5, 2026, 00:05 UTC)", "license": "Market data", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Kraken"},
        {"file": "Liquidation totals", "license": "Cited figure", "url": "https://www.tokenpost.com/news/investing/68929", "credit": "TokenPost"},
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Wikimedia Commons"},
    ], "note": "Editorial chart from public market data."}


def thumb_eth_usdt_rank_swap():
    """Light 'leaderboard' card: No. 2 / No. 3 rank swap between Tether USDT ($172.48B) and ether ($168.28B), CoinMarketCap
    figures cited by CoinNess (Dec. 4, 2026), with horizontal bars and the Kraken ETH/USD low ($1,317). Logos: ether glyph
    (@web3icons/core, MIT) and Tether symbol (cryptocurrency-icons, CC0) from assets/img/coins, used only to identify the assets."""
    eth = Image.open(ROOT / "assets" / "img" / "coins" / "eth.png").convert("RGBA")
    usdt_png = CACHE / "usdt-cc.png"
    if not usdt_png.exists():
        cairosvg.svg2png(url=str(ROOT / "assets" / "img" / "coins" / "cc" / "usdt.svg"), write_to=str(usdt_png), output_width=600)
    usdt = Image.open(usdt_png).convert("RGBA")
    base = gradient_bg(top=(240, 244, 255), bottom=(226, 232, 248))
    d = Draw(base)
    ink, mute, teal, violet, grid = (17, 24, 39), (75, 85, 99), (38, 161, 123), (98, 104, 214), (203, 213, 225)
    d.text((22, 16), "MARKET VALUE RANKING · DEC. 4, 2026", font=font(FONT_B, 12), fill=violet)
    d.text((22, 34), "A stablecoin passes ether", font=font(FONT_B, 22), fill=ink)
    rows = [("#2", "Tether USDT", 172.48, teal, usdt), ("#3", "Ether", 168.28, violet, eth)]
    bx0, bx1, scale_max = 210, 600, 180.0
    for i, (rank, name, v, col, lg) in enumerate(rows):
        y = 96 + i * 104
        d.rounded_rectangle([18, y, 622, y + 88], radius=14, fill=(255, 255, 255), outline=grid, width=1)
        d.text((32, y + 26), rank, font=font(FONT_B, 28), fill=col)
        paste_contain(base, lg, (84, y + 14, 60, 60), pad=2)
        d.text((152, y + 14), name, font=font(FONT_B, 15), fill=ink)
        w = (bx1 - bx0) * v / scale_max
        d.rounded_rectangle([152, y + 44, 152 + w, y + 70], radius=8, fill=col)
        d.text((160, y + 49), f"${v:,.2f}B", font=font(FONT_B, 13), fill=(255, 255, 255))
    d.rounded_rectangle([18, 304, 330, 336], radius=10, fill=(237, 233, 254), outline=violet, width=1)
    d.text((30, 312), "Ether's low: $1,317 on Kraken", font=font(FONT_B, 12), fill=ink)
    d.text((340, 306), "CoinMarketCap figures via CoinNess; Kraken ETH/USD.", font=font(FONT_R, 8), fill=mute)
    d.text((340, 320), "Logos: @web3icons/core (MIT), cryptocurrency-icons (CC0)", font=font(FONT_R, 8), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Market values", "license": "Cited figures", "url": "https://coinness.com/en/news/1178119", "credit": "CoinNess, citing CoinMarketCap"},
        {"file": "Kraken ETH/USD 1-minute OHLC, read Dec. 5, 2026, 00:05 UTC", "license": "Market data", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Kraken"},
        {"file": "assets/img/coins/eth.png", "license": "MIT", "url": "https://github.com/0xa3k5/web3icons", "credit": "Ethereum glyph via @web3icons/core"},
        {"file": "assets/img/coins/cc/usdt.svg", "license": "CC0-1.0", "url": "https://github.com/spothq/cryptocurrency-icons", "credit": "Tether symbol via cryptocurrency-icons"},
    ], "note": "Editorial graphic; logos identify the assets only."}


def thumb_sc_forecast_cut_40700():
    """Teal/navy board with Standard Chartered's logo (Wikimedia Commons file, public domain as text logo; trademark of
    Standard Chartered, shown for identification): end-2026 target $100K -> $60K and 2030 $500K -> $250K as paired bars
    (Kendrick note, Dec. 4, 2026), plus Saturday's Kraken low $40,702 (Dec. 5, 13:09 UTC)."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/0/0c/Standard_Chartered_%282021%29.svg", CACHE/"standard-chartered-2021.svg")).convert("RGBA")
    base = gradient_bg(top=(6, 40, 66), bottom=(4, 14, 26))
    d = Draw(base)
    ink, mute, grn, blue, orange, grey = (240, 249, 255), (160, 190, 210), (56, 211, 120), (0, 114, 170), (247, 147, 26), (90, 110, 130)
    d.rounded_rectangle([18, 14, 236, 62], radius=10, fill=(255, 255, 255))
    paste_contain(base, logo, (22, 16, 210, 44), pad=3)
    d = Draw(base)
    d.text((252, 18), "BITCOIN FORECAST CUT · DEC. 4, 2026", font=font(FONT_B, 12), fill=grn)
    d.text((252, 36), "Targets halved on AI/quantum risk", font=font(FONT_B, 17), fill=ink)
    # paired bars, scale 500K -> 200 px
    y_base, scale = 300, 200 / 500000
    groups = [("End 2026", 100000, 60000, 40), ("End 2030", 500000, 250000, 200)]
    for label, old, new, gx in groups:
        h_old, h_new = old * scale, new * scale
        d.rounded_rectangle([gx, y_base - h_old, gx + 58, y_base], radius=6, fill=grey)
        d.rounded_rectangle([gx + 66, y_base - h_new, gx + 124, y_base], radius=6, fill=orange)
        d.text((gx + 29, y_base - h_old - 18), f"${old//1000}K", font=font(FONT_B, 14), fill=mute, anchor="mm")
        d.text((gx + 95, y_base - h_new - 18), f"${new//1000}K", font=font(FONT_B, 16), fill=ink, anchor="mm")
        d.text((gx + 62, y_base + 16), label, font=font(FONT_B, 13), fill=ink, anchor="mm")
    d.rectangle([28, y_base, 340, y_base + 2], fill=(60, 90, 110))
    d.rounded_rectangle([40, 82, 52, 94], radius=3, fill=grey); d.text((58, 80), "before", font=font(FONT_R, 12), fill=mute)
    d.rounded_rectangle([112, 82, 124, 94], radius=3, fill=orange); d.text((130, 80), "after", font=font(FONT_R, 12), fill=mute)
    # right tile: Kraken low
    d.rounded_rectangle([372, 96, 620, 214], radius=14, fill=(255, 255, 255))
    d.text((388, 108), "BITCOIN ON KRAKEN · SAT. DEC. 5", font=font(FONT_B, 11), fill=(12, 74, 110))
    d.text((388, 128), "$40,702", font=font(FONT_B, 44), fill=(185, 28, 28))
    d.text((388, 184), "low at 13:09 UTC, lowest since Jan. 2024", font=font(FONT_R, 11), fill=(30, 41, 59))
    d.rounded_rectangle([372, 228, 620, 300], radius=14, fill=(8, 34, 54), outline=blue, width=2)
    d.text((388, 240), "BANK'S VIEW", font=font(FONT_B, 11), fill=grn)
    d.text((388, 258), "Old wallets with exposed public", font=font(FONT_R, 12), fill=ink)
    d.text((388, 276), "keys at risk, not the blockchain", font=font(FONT_R, 12), fill=ink)
    d.text((22, 330), "Sources: Standard Chartered note (Dec. 4, 2026) via Bitcoin Magazine; Kraken XBT/USD. Logo for identification only.", font=font(FONT_R, 8.5), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Standard_Chartered_(2021).svg", "license": "Public domain (text logo, Wikimedia Commons); trademark of Standard Chartered, shown for identification", "url": "https://commons.wikimedia.org/wiki/File:Standard_Chartered_(2021).svg", "credit": "Standard Chartered"},
        {"file": "Standard Chartered targets (Kendrick note, Dec. 4, 2026)", "license": "Facts cited", "url": "https://bitcoinmagazine.com/news/standard-chartered-bitcoin-forecast-60000", "credit": "Bitcoin Magazine"},
        {"file": "Kraken XBT/USD 1-minute OHLC, read Dec. 5, 2026, 14:00 UTC", "license": "Market data", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Kraken"},
    ], "note": "Editorial graphic; logo shown for identification only, no endorsement by Standard Chartered implied."}


def thumb_tmtg_ltv_gauge():
    """Dark slate/red 'loan-to-value gauge' diagram for Trump Media's $200M Blockchain.com loan: 0-100% LTV bar with
    the 74% start and cure level, the redacted margin-call zone, the 87% level where the lender may sell, and the $25M
    margin call tile (Reuters, Dec. 4, 2026; terms per Form 8-K and Bitcoin Magazine). Bitcoin logo (Wikimedia
    Commons, public domain). No Trump Media or Blockchain.com logo."""
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(40, 14, 18), bottom=(10, 8, 12))
    d = Draw(base)
    ink, mute, red, amber, grn = (254, 242, 242), (210, 180, 180), (239, 68, 68), (251, 191, 36), (52, 211, 153)
    paste_contain(base, btc, (20, 16, 44, 44), pad=0)
    d = Draw(base)
    d.text((74, 18), "TRUMP MEDIA · BLOCKCHAIN.COM LOAN", font=font(FONT_B, 12), fill=amber)
    d.text((74, 36), "$200M bitcoin-backed loan, margin called", font=font(FONT_B, 19), fill=ink)
    x0, x1, y0, y1 = 30, 610, 120, 158
    X = lambda p: x0 + (x1 - x0) * p / 100
    d.rounded_rectangle([x0, y0, x1, y1], radius=10, fill=(55, 65, 81))
    d.rounded_rectangle([x0, y0, X(74), y1], radius=10, fill=grn)
    d.rectangle([X(74), y0, X(87), y1], fill=amber)
    d.rounded_rectangle([X(87), y0, x1, y1], radius=10, fill=red)
    d.rectangle([X(87), y0, X(87) + 10, y1], fill=red)
    for p, lab, col in ((74, "74%: start, and level to restore", grn), (87, "87%: lender may sell bitcoin", red)):
        d.rectangle([X(p) - 1, y0 - 10, X(p) + 1, y1 + 10], fill=ink)
    d.text((X(74) - 4, y0 - 26), "74%", font=font(FONT_B, 14), fill=grn, anchor="ra")
    d.text((X(87) + 4, y0 - 26), "87%", font=font(FONT_B, 14), fill=red)
    d.text((X(80.5), y1 + 14), "margin call zone", font=font(FONT_R, 11), fill=amber, anchor="ma")
    d.text((x0, y1 + 14), "0% LTV", font=font(FONT_R, 11), fill=mute)
    d.text((x1, y1 + 14), "100%", font=font(FONT_R, 11), fill=mute, anchor="ra")
    d.text((x0, 86), "LOAN-TO-VALUE (LOAN ÷ BITCOIN COLLATERAL)", font=font(FONT_B, 11), fill=mute)
    d.rounded_rectangle([30, 200, 300, 304], radius=14, fill=(255, 255, 255))
    d.text((46, 212), "MARGIN CALL MET · DEC. 4", font=font(FONT_B, 12), fill=(127, 29, 29))
    d.text((46, 232), "$25M", font=font(FONT_B, 48), fill=(185, 28, 28))
    d.text((46, 284), "sent to Blockchain.com (Reuters)", font=font(FONT_R, 11), fill=(60, 30, 30))
    d.rounded_rectangle([316, 200, 610, 304], radius=14, fill=(30, 12, 16), outline=amber, width=2)
    d.text((332, 212), "AFTER A MARGIN CALL", font=font(FONT_B, 12), fill=amber)
    for i, line in enumerate(["12 hours to add collateral or repay,", "back down to 74% LTV.", "Rate 8.15% a year, no price hedge", "when funded on Nov. 30, 2026."]):
        d.text((332, 234 + i * 17), line, font=font(FONT_R, 12), fill=ink)
    d.text((30, 314), "Sources: Reuters (Dec. 4, 2026); Trump Media Form 8-K; Bitcoin Magazine. Margin-call trigger is redacted in the filing.", font=font(FONT_R, 8.5), fill=mute)
    d.text((30, 327), "Logo: Bitcoin (Wikimedia Commons, public domain).", font=font(FONT_R, 8.5), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "Reuters via Investing.com, Dec. 4, 2026", "license": "Facts cited", "url": "https://www.investing.com/news/stock-market-news/trump-media-transfers-25-million-to-cover-blockchaincom-margin-call-source-says-5068307", "credit": "Reuters"},
        {"file": "Trump Media Form 8-K (loan agreements)", "license": "Facts cited", "url": "https://www.sec.gov/Archives/edgar/data/1849635/000143774926038691/djt20261201_8k.htm", "credit": "SEC EDGAR"},
        {"file": "Bitcoin Magazine, Dec. 4, 2026", "license": "Facts cited", "url": "https://bitcoinmagazine.com/news/trump-media-margin-call-bitcoin-loan", "credit": "Bitcoin Magazine"},
    ], "note": "Editorial diagram; no company logo; the margin-call trigger between 74% and 87% is redacted, so that zone is schematic."}


def thumb_oai_ant_crypto_statement():
    """Dark teal card: Kraken XBT/USD 1-minute closes Dec. 5, 2026 07:01-19:01 UTC (frozen JSON) as a sparkline with
    the 12:21 p.m. ET statement marker, plus a three-step strip: Dec. 2 NSA advice, Dec. 5 joint statement quote,
    H1 2027 labs' own migration. Text only from the OpenAI/Anthropic statement and Kraken. No company logos."""
    rows = json.loads((ROOT / "tools" / "data" / "kraken-XBTUSD-1m-dec5-2026-pm.json").read_text())["result"]["XXBTZUSD"]
    rows = [(int(r[0]), float(r[4])) for r in rows][::5]
    base = gradient_bg(top=(6, 48, 52), bottom=(4, 14, 20))
    d = Draw(base)
    ink, mute, teal, amber, red = (236, 254, 255), (165, 214, 214), (45, 212, 191), (251, 191, 36), (248, 113, 113)
    d.text((24, 18), "OPENAI + ANTHROPIC · JOINT STATEMENT · DEC. 5, 2026", font=font(FONT_B, 12), fill=teal)
    d.text((24, 38), "\"Not an immediate threat to the public\"", font=font(FONT_B, 21), fill=ink)
    x0, x1, y0, y1 = 24, 616, 84, 214
    lo, hi = 40500, 45200
    t0, t1 = rows[0][0], rows[-1][0]
    X = lambda t: x0 + (x1 - x0) * (t - t0) / (t1 - t0)
    Y = lambda v: y1 - (y1 - y0) * (v - lo) / (hi - lo)
    d.rounded_rectangle([x0 - 8, y0 - 8, x1 + 8, y1 + 8], radius=10, fill=(5, 30, 34))
    pts = [(X(t), Y(v)) for t, v in rows]
    d.line(pts, fill=amber, width=3)
    st = 1796491260  # 2026-12-05 17:21 UTC
    d.line([(X(st), y0 - 4), (X(st), y1 + 4)], fill=teal, width=2)
    d.text((X(st) - 6, y1 - 16), "12:21 p.m. ET statement", font=font(FONT_B, 11), fill=teal, anchor="ra")
    d.text((x0 + 4, y1 - 16), "BTC on Kraken, Dec. 5: low $40,702", font=font(FONT_R, 11), fill=(254, 202, 202))
    d.text((x1 - 4, y0 + 2), "high $44,999.90", font=font(FONT_B, 11), fill=(167, 243, 208), anchor="ra")
    tiles = [("DEC. 2", "NSA advises an immediate", "move to post-quantum", red),
             ("DEC. 5", "Flaws \"have always existed\";", "NIST PQC not affected", teal),
             ("FIRST HALF 2027", "Labs move their own", "systems to post-quantum", amber)]
    for i, (tag, a, b, col) in enumerate(tiles):
        x = 24 + i * 200
        d.rounded_rectangle([x, 236, x + 188, 314], radius=12, fill=(8, 36, 40), outline=col, width=2)
        d.text((x + 12, 246), tag, font=font(FONT_B, 11), fill=col)
        d.text((x + 12, 266), a, font=font(FONT_R, 11), fill=ink)
        d.text((x + 12, 284), b, font=font(FONT_R, 11), fill=mute)
    d.text((24, 328), "Sources: OpenAI and Anthropic joint statement (Dec. 5, 2026); Kraken XBT/USD 1-minute data; statement time per MLQ.ai.", font=font(FONT_R, 8.5), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Joint statement from OpenAI and Anthropic on recent advances in cryptography", "license": "Facts cited", "url": "https://openai.com/index/joint-statement-recent-advances-cryptography/", "credit": "OpenAI and Anthropic"},
        {"file": "Kraken XBT/USD 1-minute OHLC, read Dec. 5, 2026, 19:01 UTC (tools/data/kraken-XBTUSD-1m-dec5-2026-pm.json)", "license": "Market data", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Kraken"},
        {"file": "MLQ.ai, Dec. 5, 2026 (statement posted 12:21 p.m. ET)", "license": "Facts cited", "url": "https://mlq.ai/news/anthropic-and-openai-say-unreleased-ai-models-found-encryption-flaws/", "credit": "MLQ.ai"},
    ], "note": "Editorial chart and diagram; no company logos used."}


def thumb_cftc_public_interest_final_rule():
    """Turf-green card: CFTC seal (Wikimedia Commons, public domain) and the five activities named in CEA 5c(c)(5)(C)
    covered by the Dec. 4, 2026 final rule, with the review deadlines (10 days to start, 90-day review, effective 60 days
    after Federal Register publication), per the CFTC release 9334-26 and final rule text."""
    cftc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/3/3e/Commodity_Futures_Trading_Commission_seal.svg", CACHE/"cftc-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(10, 62, 36), bottom=(4, 20, 12))
    d = Draw(base)
    ink, mute, lime, gold = (240, 253, 244), (187, 230, 200), (134, 239, 172), (250, 204, 21)
    # pitch lines
    for x in (160, 320, 480):
        d.line([(x, 96), (x, 230)], fill=(22, 90, 54), width=2)
    d.ellipse([280, 123, 360, 203], outline=(22, 90, 54), width=2)
    paste_contain(base, cftc, (548, 10, 78, 78), pad=2)
    d = Draw(base)
    d.text((24, 20), "CFTC FINAL RULE · DEC. 4, 2026", font=font(FONT_B, 12), fill=gold)
    d.text((24, 40), "A public-interest test for", font=font(FONT_B, 22), fill=ink)
    d.text((24, 68), "prediction market contracts", font=font(FONT_B, 22), fill=ink)
    chips = ["Terrorism", "Assassination", "War", "Gaming (incl. sports)", "Unlawful conduct"]
    x, y = 24, 116
    for c in chips:
        w = d.textlength(c, font=font(FONT_B, 13)) + 24
        if x + w > 616: x, y = 24, y + 42
        d.rounded_rectangle([x, y, x + w, y + 32], radius=16, fill=(6, 40, 22), outline=lime, width=2)
        d.text((x + 12, y + 8), c, font=font(FONT_B, 13), fill=ink)
        x += w + 10
    d.text((24, 206), "Contracts involving these activities can be blocked if found contrary to the public interest.", font=font(FONT_R, 11), fill=mute)
    stats = [("10 days", "to start a review"), ("90 days", "review period"), ("60 days", "after Federal Register")]
    for i, (big, small) in enumerate(stats):
        x = 24 + i * 200
        d.rounded_rectangle([x, 232, x + 188, 308], radius=12, fill=(255, 255, 255))
        d.text((x + 14, 242), big, font=font(FONT_B, 28), fill=(21, 128, 61))
        d.text((x + 14, 282), small, font=font(FONT_R, 12), fill=(30, 50, 40))
    d.text((24, 324), "Sources: CFTC release 9334-26 and final rule text, Dec. 4, 2026. CFTC seal: Wikimedia Commons, public domain.", font=font(FONT_R, 8.5), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Commodity_Futures_Trading_Commission_seal.svg", "license": "Public domain (U.S. government)", "url": "https://commons.wikimedia.org/wiki/File:Commodity_Futures_Trading_Commission_seal.svg", "credit": "CFTC"},
        {"file": "CFTC release 9334-26, Dec. 4, 2026", "license": "Facts cited", "url": "https://www.cftc.gov/PressRoom/PressReleases/9334-26", "credit": "CFTC"},
        {"file": "CFTC final rule, Prediction Markets; Public Interest Determinations", "license": "Facts cited", "url": "https://www.cftc.gov/media/15111/FinalRule_EventContracts120426/download", "credit": "CFTC"},
    ], "note": "Editorial diagram; seal shown for identification only, no endorsement by the CFTC implied."}


def thumb_binance_pq_cold_wallets():
    """Binance-yellow on near-black: diagram of the precautionary cold-wallet move from addresses whose public key is
    already on-chain to new addresses whose public key has never appeared on-chain, then a Proof of Reserves update,
    plus the Post-Quantum Support Program (no less than $10 million). Facts only from Binance's Dec. 5, 2026
    announcement. Binance logo: Wikimedia Commons (identification only)."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/e/e8/Binance_Logo.svg", CACHE/"binance-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(30, 32, 38), bottom=(11, 14, 17))
    d = Draw(base)
    ink, mute, gold, red, green = (234, 236, 239), (148, 155, 166), (240, 185, 11), (246, 70, 93), (14, 203, 129)
    paste_contain(base, logo, (470, 14, 150, 40), pad=2)
    d = Draw(base)
    d.text((24, 20), "BINANCE · POST-QUANTUM PLAN · DEC. 5, 2026", font=font(FONT_B, 12), fill=gold)
    d.text((24, 40), "Cold wallets move to fresh addresses", font=font(FONT_B, 21), fill=ink)
    # old address box
    d.rounded_rectangle([24, 86, 236, 210], radius=14, fill=(43, 47, 54), outline=red, width=3)
    d.text((130, 98), "CURRENT COLD WALLETS", font=font(FONT_B, 12), fill=mute, anchor="ma")
    for k in range(3):
        y = 124 + k * 18
        d.rounded_rectangle([44, y, 216, y + 10], radius=5, fill=(70, 75, 84))
    d.text((130, 186), "public key already on-chain", font=font(FONT_R, 11), fill=(254, 202, 202), anchor="ma")
    # arrow
    d.line([(246, 148), (390, 148)], fill=gold, width=5)
    d.polygon([(390, 136), (410, 148), (390, 160)], fill=gold)
    d.text((326, 118), "moved in batches", font=font(FONT_B, 12), fill=gold, anchor="ma")
    d.text((326, 166), "large transfers visible", font=font(FONT_R, 11), fill=mute, anchor="ma")
    d.text((326, 181), "on-chain", font=font(FONT_R, 11), fill=mute, anchor="ma")
    # new address box
    d.rounded_rectangle([418, 86, 616, 210], radius=14, fill=(43, 47, 54), outline=green, width=3)
    d.text((517, 98), "NEW ADDRESSES", font=font(FONT_B, 12), fill=mute, anchor="ma")
    cx, cy = 517, 146
    d.rounded_rectangle([cx - 22, cy - 6, cx + 22, cy + 26], radius=6, fill=gold)
    d.arc([cx - 15, cy - 28, cx + 15, cy + 2], 180, 360, fill=gold, width=6)
    d.text((517, 186), "public key never on-chain", font=font(FONT_R, 11), fill=(167, 243, 208), anchor="ma")
    tiles = [("$10M+", "Post-Quantum Support", "Program, first commitment"),
             ("No action", "needed from users,", "Binance says"),
             ("Then", "Proof of Reserves", "is updated")]
    for i, (big, a, b) in enumerate(tiles):
        x = 24 + i * 200
        d.rounded_rectangle([x, 228, x + 188, 310], radius=12, fill=(24, 26, 32), outline=gold if i == 0 else (70, 75, 84), width=2)
        d.text((x + 12, 236), big, font=font(FONT_B, 24), fill=gold if i == 0 else ink)
        d.text((x + 12, 270), a, font=font(FONT_R, 12), fill=ink)
        d.text((x + 12, 287), b, font=font(FONT_R, 12), fill=mute)
    d.text((24, 324), "Source: Binance announcement, Dec. 5, 2026. Binance logo: Wikimedia Commons, for identification only.", font=font(FONT_R, 8.5), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Binance_Logo.svg", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:Binance_Logo.svg", "credit": "Binance, via Wikimedia Commons"},
        {"file": "Binance: Advancing Security Together, Initial Post-Quantum Actions and Industry Support Plan (Dec. 5, 2026)", "license": "Facts cited", "url": "https://www.binance.com/en/support/announcement/detail/b22b2ee7892c40daa7033f7c9298955a", "credit": "Binance"},
    ], "note": "Editorial diagram; logo for identification only, no endorsement by Binance implied."}


def thumb_payward_pntc_occ():
    """Deep-violet card: Kraken app icon (official press asset) above two 'pillars' for Payward's charters, Kraken
    Financial (Wyoming SPDI, Fed master account since March 2026) and Payward National Trust Company (OCC conditional
    approval, Dec. 4, 2026, no launch date), plus Q3 2026 averages ($43B assets on platform, 7.1M funded accounts)
    quoted in Payward's press release."""
    icon = Image.open(fetch(KRAKEN_ICON, CACHE/"kraken-app-icon-purple.svg")).convert("RGBA")
    base = gradient_bg(top=(46, 16, 101), bottom=(14, 6, 32))
    d = Draw(base)
    ink, mute, lav, mint, amber = (245, 243, 255), (196, 181, 253), (167, 139, 250), (110, 231, 183), (251, 191, 36)
    paste_contain(base, icon, (24, 18, 64, 64), pad=0)
    d = Draw(base)
    d.text((102, 22), "PAYWARD (KRAKEN) · OCC · DEC. 4, 2026", font=font(FONT_B, 12), fill=lav)
    d.text((102, 42), "Conditional approval for a national trust bank", font=font(FONT_B, 18), fill=ink)
    # roof
    d.polygon([(40, 128), (320, 92), (600, 128)], fill=(76, 29, 149))
    d.text((320, 108), "PAYWARD", font=font(FONT_B, 13), fill=ink, anchor="ma")
    cols = [(56, "Kraken Financial", "Wyoming SPDI bank", "Operating", "Fed master account since March", mint),
            (336, "PNTC", "National trust bank (OCC)", "Conditionally approved", "No launch date yet", amber)]
    for x, name, kind, status, note, col in cols:
        d.rounded_rectangle([x, 136, x + 248, 236], radius=12, fill=(30, 12, 64), outline=col, width=3)
        d.text((x + 14, 146), name, font=font(FONT_B, 18), fill=ink)
        d.text((x + 14, 172), kind, font=font(FONT_R, 12), fill=mute)
        d.text((x + 14, 194), status, font=font(FONT_B, 13), fill=col)
        d.text((x + 14, 213), note, font=font(FONT_R, 11), fill=mute)
    stats = [("$43B", "average assets on platform, Q3 2026"), ("7.1M", "funded accounts, Q3 2026")]
    for i, (big, small) in enumerate(stats):
        x = 56 + i * 280
        d.text((x, 248), big, font=font(FONT_B, 28), fill=ink)
        d.text((x, 284), small, font=font(FONT_R, 12), fill=mute)
    d.text((24, 324), "Sources: Payward press release (Dec. 4, 2026); Kraken blog. Kraken icon: official press asset.", font=font(FONT_R, 8.5), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Kraken app icon (SVG)", "license": "Official press asset", "url": "https://www.kraken.com/press/kraken-images", "credit": "Kraken / Payward"},
        {"file": "Payward receives conditional approval to charter Payward National Trust Company (Dec. 4, 2026)", "license": "Facts cited", "url": "https://www.payward.com/press-release/payward-conditional-approval-national-trust-charter", "credit": "Payward"},
        {"file": "Kraken blog: Kraken Prime to add federally chartered custody through PNTC", "license": "Facts cited", "url": "https://blog.kraken.com/product/kraken-prime/kraken-prime-to-add-federally-chartered-custody-through-payward-national-trust-company", "credit": "Kraken"},
    ], "note": "Editorial diagram; icon for identification only."}


def thumb_river_cold_migration():
    """Deep 'bunker' navy card: one River address sending 32,231.62 BTC in Bitcoin block 978,897 to nine new SegWit
    addresses (bars sized by amount: 20,000 / 10,000 / 3x500 / 3x200 / 131.62 BTC, from River's proof of reserves and
    BitsDay), plus CryptoQuant's weekly count of 38,955 BTC aged 7+ years moving (about 2% to exchanges)."""
    base = gradient_bg(top=(16, 32, 48), bottom=(6, 12, 20))
    d = Draw(base)
    ink, mute, teal, amber, slate = (236, 244, 250), (148, 170, 190), (45, 212, 191), (251, 191, 36), (30, 48, 66)
    d.text((24, 18), "RIVER · COLD WALLET MIGRATION · DEC. 5, 2026", font=font(FONT_B, 12), fill=teal)
    d.text((24, 38), "One transaction, nine new addresses", font=font(FONT_B, 21), fill=ink)
    # vault (source)
    d.rounded_rectangle([24, 84, 196, 262], radius=16, fill=slate, outline=amber, width=3)
    cx, cy = 110, 140
    d.ellipse([cx - 34, cy - 34, cx + 34, cy + 34], outline=amber, width=5)
    d.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=amber)
    for ang in range(0, 360, 60):
        import math
        x2, y2 = cx + 26 * math.cos(math.radians(ang)), cy + 26 * math.sin(math.radians(ang))
        d.line([(cx, cy), (x2, y2)], fill=amber, width=3)
    d.text((110, 188), "32,231.62 BTC", font=font(FONT_B, 17), fill=ink, anchor="ma")
    d.text((110, 212), "from 1 address", font=font(FONT_R, 12), fill=mute, anchor="ma")
    d.text((110, 230), "block 978,897", font=font(FONT_R, 12), fill=mute, anchor="ma")
    # outputs
    outs = [(20000, "20,000"), (10000, "10,000"), (500, "500"), (500, "500"), (500, "500"),
            (200, "200"), (200, "200"), (200, "200"), (131.62, "131.62")]
    x0, y0, rowh, maxw = 262, 84, 19.8, 250
    for i, (v, lab) in enumerate(outs):
        y = y0 + i * rowh
        d.line([(198, 173), (x0 - 6, y + 7)], fill=(60, 90, 110), width=1)
        bw = max(4, maxw * (v / 20000) ** 0.5)
        d.rounded_rectangle([x0, y, x0 + bw, y + 14], radius=4, fill=teal if i < 2 else (94, 234, 212))
        d.text((x0 + bw + 8, y), f"{lab} BTC", font=font(FONT_B if i < 2 else FONT_R, 12), fill=ink)
    d.text((x0, 266), "bar length scaled by square root of amount", font=font(FONT_R, 9), fill=mute)
    # strip
    d.rounded_rectangle([24, 284, 616, 316], radius=10, fill=(10, 22, 34), outline=(60, 90, 110), width=1)
    d.text((36, 292), "38,955 BTC", font=font(FONT_B, 15), fill=amber)
    d.text((136, 294), "aged 7+ years moved this week, about 2% to exchanges (CryptoQuant)", font=font(FONT_R, 11.5), fill=ink)
    d.text((24, 326), "Sources: River proof of reserves (Dec. 5, 2026, 3:29 p.m. UTC), BitsDay, Bitcoin.com News; Ki Young Ju (CryptoQuant) via crypto.news.", font=font(FONT_R, 8.5), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "River: Proof of Reserves, total assets", "license": "Facts cited", "url": "https://river.com/reserves/assets", "credit": "River"},
        {"file": "BitsDay: River moved 32,231 BTC (transaction outputs)", "license": "Facts cited", "url": "https://bitsday.com/en/river-bitcoin-custody-nine-addresses/", "credit": "BitsDay"},
        {"file": "crypto.news: 38,955 dormant BTC moved (Ki Young Ju, CryptoQuant)", "license": "Facts cited", "url": "https://crypto.news/bitcoin-wallet-migration-dormant-btc-quantum-security/", "credit": "crypto.news / CryptoQuant"},
    ], "note": "Editorial diagram drawn by PlainBTC; no logos used."}


def thumb_btc_46k_etf_paper_losses():
    """Kraken XBT/USD hourly closes Dec. 5 00:00 UTC to Dec. 6 14:00 UTC (frozen tools/data/kraken-XBTUSD-1h-dec5-6-2026.json,
    read Dec. 6, 2026, 14:07 UTC), Saturday's low $40,702.60 and Sunday's high $47,288.80 marked, next to Glassnode's
    estimate (via Bloomberg / crypto.news) of US spot bitcoin ETFs ex-GBTC: cost $87.5B vs value $52.5B."""
    data = json.loads((ROOT / "tools" / "data" / "kraken-XBTUSD-1h-dec5-6-2026.json").read_text())
    rows = next(v for k, v in data["result"].items() if k != "last")
    t0 = datetime(2026, 12, 5, 0, tzinfo=timezone.utc).timestamp()
    rows = [r for r in rows if r[0] >= t0]
    base = gradient_bg(top=(9, 30, 26), bottom=(4, 12, 12))
    d = Draw(base)
    ink, mute, green, red, orange = (236, 253, 245), (148, 184, 170), (52, 211, 153), (248, 113, 113), (247, 147, 26)
    d.text((24, 18), "BITCOIN · KRAKEN HOURLY · DEC. 5 TO DEC. 6, 2026", font=font(FONT_B, 12), fill=green)
    d.text((24, 38), "A 16% bounce, but ETFs are still deep in the red", font=font(FONT_B, 19), fill=ink)
    # chart area
    cx0, cy0, cx1, cy1 = 56, 80, 392, 300
    lo_p, hi_p = 40000, 48000
    for p in range(40000, 48001, 2000):
        y = cy1 - (p - lo_p) / (hi_p - lo_p) * (cy1 - cy0)
        d.line([(cx0, y), (cx1, y)], fill=(30, 60, 52), width=1)
        d.text((cx0 - 6, y - 6), f"${p//1000}k", font=font(FONT_R, 9.5), fill=mute, anchor="ra")
    n = len(rows)
    def px(i): return cx0 + i / (n - 1) * (cx1 - cx0)
    def py(p): return cy1 - (p - lo_p) / (hi_p - lo_p) * (cy1 - cy0)
    band = [(px(i), py(float(r[2]))) for i, r in enumerate(rows)] + [(px(i), py(float(r[3]))) for i, r in reversed(list(enumerate(rows)))]
    d.polygon(band, fill=(20, 83, 70))
    d.line([(px(i), py(float(r[4]))) for i, r in enumerate(rows)], fill=orange, width=3)
    i_lo = min(range(n), key=lambda i: float(rows[i][3])); i_hi = max(range(n), key=lambda i: float(rows[i][2]))
    lx, ly = px(i_lo), py(40702.6); hx, hy = px(i_hi), py(47288.8)
    d.ellipse([lx - 5, ly - 5, lx + 5, ly + 5], fill=red); d.text((lx + 8, ly - 16), "$40,702.60 Sat.", font=font(FONT_B, 11), fill=(254, 202, 202))
    d.ellipse([hx - 5, hy - 5, hx + 5, hy + 5], fill=green); d.text((hx - 6, hy - 22), "$47,288.80 Sun.", font=font(FONT_B, 11), fill=(167, 243, 208), anchor="ra")
    # ETF panel
    d.rounded_rectangle([412, 80, 616, 300], radius=14, fill=(8, 22, 20), outline=(40, 80, 70), width=2)
    d.text((514, 90), "US SPOT BITCOIN ETFs", font=font(FONT_B, 11), fill=mute, anchor="ma")
    d.text((514, 106), "excluding GBTC (Glassnode)", font=font(FONT_R, 10), fill=mute, anchor="ma")
    bx0, by1, bh = 444, 262, 108
    for j, (lab, v, col) in enumerate([("Cost", 87.5, (148, 163, 184)), ("Value", 52.5, red)]):
        x = bx0 + j * 78
        h = bh * v / 87.5
        d.rounded_rectangle([x, by1 - h, x + 56, by1], radius=6, fill=col)
        d.text((x + 28, by1 - h - 20), f"${v}B", font=font(FONT_B, 14), fill=ink, anchor="ma")
        d.text((x + 28, by1 + 6), lab, font=font(FONT_R, 11), fill=mute, anchor="ma")
    d.text((24, 326), "Data: Kraken XBT/USD hourly OHLC (read Dec. 6, 2026, 14:07 UTC); Glassnode via Bloomberg, as reported by crypto.news.", font=font(FONT_R, 8.5), fill=mute)
    return base, {"kind": "chart", "sources": [
        {"file": "Kraken OHLC XBTUSD interval=60 (frozen Dec. 6, 2026, 14:07 UTC)", "license": "Kraken public API", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Hourly BTC/USD from Kraken"},
        {"file": "crypto.news: Bitcoin ETFs face $35B in paper losses (Bloomberg, Glassnode)", "license": "Facts cited", "url": "https://crypto.news/bitcoin-etf-losses-35b-wall-street-quantum-fears/", "credit": "Glassnode via Bloomberg / crypto.news"},
    ], "note": "Editorial chart drawn by PlainBTC."}


def thumb_hashprice_lows():
    """Copper-on-graphite card: bitcoin hashprice cycle lows in USD per TH/s per day on a log scale (Dec. 2018 $0.16,
    late 2022 $0.055, after the 2024 halving under $0.05, early Dec. 2026 about $0.019 from $19.28 per PH/s), plus the
    Nov. 27 difficulty rise of 7.6% to about 145.09T. Figures: Bitcoin.com News / TokenPost (Hashrate Index), mempool.space."""
    import math
    base = gradient_bg(top=(38, 30, 24), bottom=(12, 10, 9))
    d = Draw(base)
    ink, mute, copper, red, steel = (245, 238, 230), (176, 160, 146), (232, 140, 64), (248, 113, 113), (60, 52, 46)
    d.text((24, 18), "BITCOIN HASHPRICE · USD PER TH/S PER DAY", font=font(FONT_B, 12), fill=copper)
    d.text((24, 38), "Mining revenue hits a record low", font=font(FONT_B, 21), fill=ink)
    bars = [("Dec. 2018", 0.16, "$0.16"), ("Late 2022", 0.055, "$0.055"), ("After 2024", 0.05, "under $0.05"), ("Dec. 2026", 0.0193, "$0.019")]
    x0, yb, top, bwid, gap = 36, 270, 104, 74, 22
    lo, hi = math.log10(0.01), math.log10(0.2)
    for i, (lab, v, txt) in enumerate(bars):
        x = x0 + i * (bwid + gap)
        h = (yb - top) * (math.log10(v) - lo) / (hi - lo)
        col = red if i == 3 else copper
        d.rounded_rectangle([x, yb - h, x + bwid, yb], radius=6, fill=col)
        d.text((x + bwid / 2, yb - h - 18), txt, font=font(FONT_B, 12 if i != 2 else 10.5), fill=ink, anchor="ma")
        d.text((x + bwid / 2, yb + 6), lab, font=font(FONT_R, 11), fill=mute, anchor="ma")
    d.line([(x0 - 6, yb), (x0 + 4 * (bwid + gap) - gap + 6, yb)], fill=steel, width=2)
    d.text((x0, yb + 24), "log scale", font=font(FONT_R, 9), fill=mute)
    # right tiles
    tiles = [("$19.28", "per PH/s per day,", "early December 2026", red), ("+7.6%", "difficulty, Nov. 27,", "to about 145.09T", copper)]
    for j, (big, a, b, col) in enumerate(tiles):
        y = 92 + j * 102
        d.rounded_rectangle([420, y, 616, y + 88], radius=12, fill=(28, 23, 20), outline=col, width=2)
        d.text((434, y + 8), big, font=font(FONT_B, 28), fill=col)
        d.text((434, y + 46), a, font=font(FONT_R, 12), fill=ink)
        d.text((434, y + 64), b, font=font(FONT_R, 12), fill=mute)
    d.text((24, 326), "Sources: Hashrate Index via Bitcoin.com News and TokenPost (Dec. 5, 2026); mempool.space difficulty data.", font=font(FONT_R, 8.5), fill=mute)
    return base, {"kind": "chart", "sources": [
        {"file": "Bitcoin.com News: Bitcoin miners face their bleakest revenue era in history (Hashrate Index data)", "license": "Facts cited", "url": "https://news.bitcoin.com/mining/bitcoin-miners-face-their-bleakest-revenue-era-in-history/", "credit": "Bitcoin.com News / Hashrate Index"},
        {"file": "TokenPost: Bitcoin mining hashprice falls below $0.02 per TH/s for first time", "license": "Facts cited", "url": "https://www.tokenpost.com/news/investing/69521", "credit": "TokenPost"},
        {"file": "mempool.space difficulty adjustments (frozen tools/data/mempool-difficulty-adjustments-1y-dec6-2026.json)", "license": "Public API", "url": "https://mempool.space/mining", "credit": "mempool.space"},
    ], "note": "Editorial chart drawn by PlainBTC; bar heights on a log scale from cited figures."}


def thumb_strk_ecdsa_tips():
    """Indigo card: rumored (unverified) AI attack on ECDSA would cut work from 2^128 to 2^85 operations (Eli Ben-Sasson,
    Dec. 6, 2026, via crypto.news / TokenPost), his three precautions as tiles, and a STRK/USD Kraken hourly sparkline
    Dec. 2 to Dec. 6 (frozen tools/data/kraken-STRKUSD-1h-dec2-6-2026.json)."""
    data = json.loads((ROOT / "tools" / "data" / "kraken-STRKUSD-1h-dec2-6-2026.json").read_text())
    rows = next(v for k, v in data["result"].items() if k != "last")
    ys = [float(r[4]) for r in rows]
    base = gradient_bg(top=(30, 22, 74), bottom=(9, 8, 28))
    d = Draw(base)
    ink, mute, lav, pink, mint, amber = (240, 238, 255), (170, 165, 210), (167, 139, 250), (244, 114, 182), (110, 231, 183), (251, 191, 36)
    d.text((24, 18), "RUMORED AI ATTACK ON WALLET KEYS · UNVERIFIED", font=font(FONT_B, 12), fill=pink)
    d.text((24, 38), "StarkWare CEO: 3 ways to stay safe", font=font(FONT_B, 21), fill=ink)
    d.rounded_rectangle([24, 80, 300, 176], radius=14, fill=(24, 18, 60), outline=lav, width=2)
    d.text((40, 88), "Work to crack one key (ECDSA)", font=font(FONT_R, 11.5), fill=mute)
    d.text((40, 110), "2\u00b9\u00b2\u2078  \u2192  2\u2078\u2075", font=font(FONT_B, 34), fill=ink)
    d.text((40, 154), "still millions of dollars per key, he says", font=font(FONT_R, 10.5), fill=mute)
    # sparkline
    sx0, sy0, sw, sh = 324, 92, 292, 74
    mn, mx = min(ys), max(ys)
    pts = [(sx0 + sw * i / (len(ys) - 1), sy0 + sh - sh * (v - mn) / (mx - mn)) for i, v in enumerate(ys)]
    d.rounded_rectangle([316, 80, 616, 176], radius=14, fill=(24, 18, 60), outline=(70, 60, 130), width=1)
    d.line(pts, fill=mint, width=3)
    d.text((328, 84), "STRK, Kraken hourly, Dec. 2 to 6", font=font(FONT_R, 10), fill=mute)
    d.text((606, 150), f"${ys[-1]:.3f}", font=font(FONT_B, 13), fill=mint, anchor="ra")
    tips = [("1", "Stay calm", "ignore fear-driven links", "and \"upgrades\"", pink),
            ("2", "Split funds", "across several", "addresses", amber),
            ("3", "Fresh addresses", "that never sent", "a transaction", mint)]
    for i, (n, a, b, c, col) in enumerate(tips):
        x = 24 + i * 200
        d.rounded_rectangle([x, 192, x + 188, 308], radius=12, fill=(20, 16, 50), outline=col, width=2)
        d.ellipse([x + 12, 202, x + 44, 234], fill=col)
        d.text((x + 28, 207), n, font=font(FONT_B, 17), fill=(20, 16, 50), anchor="ma")
        d.text((x + 54, 208), a, font=font(FONT_B, 14.5 if len(a) < 12 else 12.5), fill=ink)
        d.text((x + 14, 250), b, font=font(FONT_R, 12), fill=ink)
        d.text((x + 14, 270), c, font=font(FONT_R, 12), fill=mute)
    d.text((24, 326), "Sources: Eli Ben-Sasson on X (Dec. 6, 2026) via crypto.news and TokenPost; STRK/USD hourly closes from Kraken.", font=font(FONT_R, 8.5), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "crypto.news: 3 ways to protect your crypto from potential AI attacks, according to StarkWare CEO", "license": "Facts cited", "url": "https://crypto.news/starkware-ceo-crypto-wallet-security-ai-attack/", "credit": "crypto.news"},
        {"file": "TokenPost: StarkWare CEO urges crypto users to move funds to addresses that have never initiated transactions", "license": "Facts cited", "url": "https://www.tokenpost.com/news/technology/69822", "credit": "TokenPost"},
        {"file": "Kraken OHLC STRKUSD interval=60 (frozen Dec. 6, 2026, 19:05 UTC)", "license": "Kraken public API", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Hourly STRK/USD from Kraken"},
    ], "note": "Editorial diagram drawn by PlainBTC; no logos used."}



def thumb_bn254_tornado_warning():
    """Ink-violet card: 'BN254: treat as insecure' badge, Ethereum L1 / ordinary wallets 'not affected' vs
    privacy apps 'withdraw calmly', plus the summed Tornado Cash ETH-pool balance 14:00 vs 23:59 UTC Dec. 6
    (frozen tools/data/tornado-eth-pools-dec6-2026.json, read from Ethereum mainnet by PlainBTC)."""
    rows = json.loads((ROOT / "tools" / "data" / "tornado-eth-pools-dec6-2026.json").read_text())["rows"]
    tot = [r["0.1"] + r["1"] + r["10"] + r["100"] for r in rows]
    base = gradient_bg(top=(36, 16, 58), bottom=(10, 6, 22))
    d = Draw(base)
    ink, mute, vio, red, mint, amber = (245, 240, 255), (180, 168, 214), (196, 181, 253), (248, 113, 113), (110, 231, 183), (251, 191, 36)
    d.text((24, 18), "ETHEREUM FOUNDATION SECURITY WARNING · DEC. 6, 2026", font=font(FONT_B, 12), fill=amber)
    d.text((24, 38), "BN254 curve: \"treat as insecure\"", font=font(FONT_B, 22), fill=ink)
    d.rounded_rectangle([24, 84, 300, 186], radius=14, fill=(18, 40, 34), outline=mint, width=2)
    d.text((40, 94), "NOT AFFECTED", font=font(FONT_B, 12), fill=mint)
    d.text((40, 118), "Ethereum L1, ETH and tokens", font=font(FONT_R, 13), fill=ink)
    d.text((40, 138), "in ordinary wallets", font=font(FONT_R, 13), fill=ink)
    d.text((40, 162), "no action needed", font=font(FONT_R, 11), fill=mute)
    d.rounded_rectangle([24, 200, 300, 306], radius=14, fill=(50, 18, 28), outline=red, width=2)
    d.text((40, 210), "USES BN254", font=font(FONT_B, 12), fill=red)
    d.text((40, 234), "Tornado Cash, RAILGUN,", font=font(FONT_R, 13), fill=ink)
    d.text((40, 254), "Privacy Pools, some rollups", font=font(FONT_R, 13), fill=ink)
    d.text((40, 278), "Tornado: withdraw calmly", font=font(FONT_R, 11), fill=mute)
    d.rounded_rectangle([318, 84, 616, 306], radius=14, fill=(22, 14, 44), outline=(90, 70, 150), width=2)
    d.text((467, 94), "TORNADO CASH ETH POOLS", font=font(FONT_B, 11.5), fill=vio, anchor="ma")
    bx, by1, bh = 356, 262, 128
    for j, (lab, v, col) in enumerate([("14:00 UTC", tot[0], vio), ("23:59 UTC", tot[-1], red)]):
        x = bx + j * 130
        h = bh * (v - 280000) / (tot[0] - 280000)
        d.rounded_rectangle([x, by1 - h, x + 92, by1], radius=8, fill=col)
        d.text((x + 46, by1 - h - 20), f"{v:,.0f}", font=font(FONT_B, 13), fill=ink, anchor="ma")
        d.text((x + 46, by1 + 6), lab, font=font(FONT_R, 10.5), fill=mute, anchor="ma")
    d.text((467, 286), f"net -{tot[0] - tot[-1]:,.0f} ETH (axis starts at 280k)", font=font(FONT_R, 10), fill=mute, anchor="ma")
    d.text((24, 326), "Sources: Ethereum Foundation blog (Drake, Sanso), Dec. 6, 2026; pool balances read from Ethereum mainnet by PlainBTC.", font=font(FONT_R, 8.5), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Ethereum Foundation Blog: A security warning about the BN254 curve", "license": "Facts cited", "url": "https://blog.ethereum.org/2026/12/06/bn254-security-warning", "credit": "Ethereum Foundation"},
        {"file": "eth_getBalance of Tornado Cash 0.1/1/10/100 ETH pools, hourly Dec. 6, 2026 (frozen)", "license": "Public blockchain data", "url": "https://etherscan.io/address/0xA160cdAB225685dA1d56aa342Ad8841c3b53f291", "credit": "Ethereum mainnet via eth.drpc.org"},
    ], "note": "Editorial diagram drawn by PlainBTC; no logos used."}


def thumb_pqsb_four_pools():
    """Teal-on-slate card: a strip of the four Bitcoin blocks (978,971 Foundry USA x2, 978,975 F2Pool, 978,976 AntPool,
    978,979 ViaBTC) that carried Espresso PQSB spends on Dec. 6, 2026, and the four pools' 69.8% share of 957 blocks in the
    past week (frozen tools/data/mempool-mining-pools-1w-dec6-2026.json)."""
    data = json.loads((ROOT / "tools" / "data" / "mempool-mining-pools-1w-dec6-2026.json").read_text())
    tot = data["blockCount"]
    four = sum(p["blockCount"] for p in data["pools"] if p["name"] in ("Foundry USA", "F2Pool", "AntPool", "ViaBTC"))
    base = gradient_bg(top=(8, 36, 44), bottom=(4, 14, 20))
    d = Draw(base)
    ink, mute, teal, orange = (236, 254, 255), (148, 190, 200), (45, 212, 191), (247, 147, 26)
    d.text((24, 18), "BITCOIN MAINNET · DEC. 6, 2026 · NO SOFT FORK", font=font(FONT_B, 12), fill=teal)
    d.text((24, 38), "Quantum-safe test spends in 4 big pools", font=font(FONT_B, 21), fill=ink)
    blocks = [("978,971", "Foundry USA", "2 spends"), ("978,975", "F2Pool", "1 spend"), ("978,976", "AntPool", "1 spend"), ("978,979", "ViaBTC", "1 spend")]
    for i, (h, pool, n) in enumerate(blocks):
        x = 24 + i * 152
        d.rounded_rectangle([x, 86, x + 136, 206], radius=10, fill=(10, 52, 60), outline=teal, width=2)
        d.text((x + 68, 98), "BLOCK", font=font(FONT_R, 10), fill=mute, anchor="ma")
        d.text((x + 68, 114), h, font=font(FONT_B, 18), fill=ink, anchor="ma")
        d.text((x + 68, 148), pool, font=font(FONT_B, 13), fill=orange, anchor="ma")
        d.text((x + 68, 174), n, font=font(FONT_R, 11.5), fill=mute, anchor="ma")
        if i < 3:
            d.line([(x + 136, 146), (x + 152, 146)], fill=teal, width=3)
    d.rounded_rectangle([24, 222, 616, 306], radius=12, fill=(6, 26, 32), outline=(40, 90, 100), width=1)
    d.text((40, 232), "These 4 pools found", font=font(FONT_R, 12), fill=mute)
    d.text((40, 252), f"{100 * four / tot:.1f}%", font=font(FONT_B, 34), fill=orange)
    d.text((176, 262), f"of {tot} blocks in the past week", font=font(FONT_R, 13), fill=ink)
    d.text((176, 282), "7 PQSB spends in blocks 978,971 to 978,983", font=font(FONT_R, 11), fill=mute)
    d.text((24, 326), "Sources: crypto.news / Coindoo (PQSB Explorer via Solid Intel); mempool.space blocks and 1-week pool ranking.", font=font(FONT_R, 8.5), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "crypto.news: Four major Bitcoin mining pools include Espresso's quantum-resistant transactions", "license": "Facts cited", "url": "https://crypto.news/bitcoin-mining-pools-espresso-quantum-resistant-transactions/", "credit": "crypto.news"},
        {"file": "mempool.space mining pools 1w (frozen Dec. 6, 2026)", "license": "Public blockchain data", "url": "https://mempool.space/mining", "credit": "mempool.space"},
    ], "note": "Editorial diagram drawn by PlainBTC; no logos used."}




def thumb_mstr_500_strc_split():
    """Plum 'where the money went' board from Strategy's Form 8-K (Dec. 7, 2026): $319.7M net proceeds from MSTR
    sales split into $292.7M STRC buybacks, $24.1M bitcoin (500 BTC at $48,270) and $2.9M USD Cash; 853,000 BTC held.
    Strategy logo (Wikimedia Commons)."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/3/3e/Strategy_logo_%282025%29.svg", CACHE/"strategy-logo-2025.svg")).convert("RGBA")
    base = gradient_bg(top=(46, 16, 72), bottom=(18, 8, 32))
    d = Draw(base)
    ink, mute, gold, lilac = (250, 245, 255), (205, 190, 230), (250, 204, 21), (196, 181, 253)
    d.rounded_rectangle([18, 16, 200, 64], radius=10, fill=(255, 255, 255))
    paste_contain(base, logo, (24, 18, 170, 44), pad=3)
    d = Draw(base)
    d.text((214, 20), "Where last week's $319.7M went", font=font(FONT_B, 18), fill=ink)
    d.text((214, 46), "Raised by selling MSTR shares, Nov. 30 to Dec. 6, 2026", font=font(FONT_R, 11), fill=mute)
    # donut
    cx, cy, r = 150, 200, 104
    parts = [(292.7, (247, 147, 26)), (24.1, gold), (2.9, lilac)]
    tot = sum(p for p, _ in parts); a0 = -90
    for v, col in parts:
        a1 = a0 + 360 * v / tot
        d.pieslice([cx - r, cy - r, cx + r, cy + r], a0, a1, fill=col)
        a0 = a1
    d.ellipse([cx - 62, cy - 62, cx + 62, cy + 62], fill=(32, 12, 52))
    t = "$319.7M"; tw = d.textlength(t, font=font(FONT_B, 20))
    d.text((cx - tw / 2, cy - 18), t, font=font(FONT_B, 20), fill=ink)
    t = "net proceeds"; tw = d.textlength(t, font=font(FONT_R, 11))
    d.text((cx - tw / 2, cy + 8), t, font=font(FONT_R, 11), fill=mute)
    # legend rows
    rows = [((247, 147, 26), "$292.7M", "STRC preferred buybacks"), (gold, "$24.1M", "500 BTC at $48,270 each"), (lilac, "$2.9M", "added to USD Cash")]
    for i, (col, big, small) in enumerate(rows):
        y = 92 + i * 62
        d.rounded_rectangle([290, y, 622, y + 52], radius=12, fill=(32, 12, 52), outline=(88, 52, 120), width=1)
        d.rounded_rectangle([302, y + 14, 326, y + 38], radius=6, fill=col)
        d.text((338, y + 8), big, font=font(FONT_B, 20), fill=ink)
        d.text((338, y + 33), small, font=font(FONT_R, 11), fill=mute)
    d.rounded_rectangle([290, 280, 622, 316], radius=12, fill=(247, 147, 26))
    d.text((304, 289), "Now holds 853,000 BTC  ·  avg cost $75,409", font=font(FONT_B, 13), fill=(48, 14, 4))
    d.text((20, 330), "Source: Strategy Inc Form 8-K (SEC), Dec. 7, 2026 · Logo: Strategy via Wikimedia Commons", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Strategy_logo_(2025).svg", "license": "Public domain (logo, text only)", "url": "https://commons.wikimedia.org/wiki/File:Strategy_logo_(2025).svg", "credit": "Strategy logo via Wikimedia Commons"},
        {"file": "Strategy Form 8-K, Dec. 7, 2026", "license": "U.S. SEC filing", "url": "https://www.sec.gov/Archives/edgar/data/1050446/000119312526488929/mstr-20261207.htm", "credit": "Strategy Inc"},
    ], "note": "Editorial chart from a company filing; logo for identification only, no endorsement implied."}


def thumb_btc_nine_week_streak_fed():
    """Charcoal/crimson 'nine red weeks' strip: Kraken XBT/USD Monday-open to Sunday-close changes, Sept. 28 to
    Dec. 6, 2026 (frozen daily candles in tools/data), plus the Dec. 9 FOMC tile with CME FedWatch's 94.6% odds of a
    quarter-point hike (CME Group, Dec. 4, 2026). No logos."""
    import datetime as _dt
    rows = json.loads((ROOT / "tools" / "data" / "kraken-XBTUSD-1d-sep28-dec7-2026.json").read_text())["result"]["XXBTZUSD"]
    wk = {}
    for r in rows:
        t = _dt.datetime.fromtimestamp(r[0], _dt.UTC)
        wk.setdefault((t - _dt.timedelta(days=t.weekday())).date(), []).append(r)
    weeks = [(m, (float(rs[-1][4]) / float(rs[0][1]) - 1) * 100) for m, rs in sorted(wk.items()) if len(rs) == 7]
    base = gradient_bg(top=(38, 20, 24), bottom=(14, 10, 12))
    d = Draw(base)
    ink, mute, red, green = (254, 242, 242), (214, 180, 184), (239, 68, 68), (34, 197, 94)
    d.text((22, 16), "Nine losing weeks in a row", font=font(FONT_B, 22), fill=ink)
    d.text((22, 46), "Bitcoin's weekly change on Kraken, Monday open to Sunday close", font=font(FONT_R, 12), fill=mute)
    x0, x1, yz = 30, 410, 112
    lo = min(p for _, p in weeks)
    scale = 175 / abs(lo)
    bw = (x1 - x0) / len(weeks)
    d.line([(x0 - 6, yz), (x1 + 4, yz)], fill=(120, 90, 96), width=1)
    for i, (m, p) in enumerate(weeks):
        bx = x0 + i * bw + 5
        h = max(3, abs(p) * scale)
        last = i == len(weeks) - 1
        col = green if p >= 0 else ((247, 147, 26) if last else red)
        if p >= 0: d.rectangle([bx, yz - h, bx + bw - 10, yz], fill=col)
        else: d.rectangle([bx, yz, bx + bw - 10, yz + h], fill=col)
        t = f"{p:+.1f}%"
        f_ = font(FONT_B, 10 if not last else 12)
        tw = d.textlength(t, font=f_)
        ty = (yz - h - 16) if p >= 0 else (yz + h + 4)
        d.text((bx + (bw - 10) / 2 - tw / 2, ty), t, font=f_, fill=ink)
        lab = m.strftime("%b %d").replace(" 0", " ")
        tw = d.textlength(lab, font=font(FONT_R, 9))
        d.text((bx + (bw - 10) / 2 - tw / 2, yz - 14 if p < 0 else yz + 4), lab, font=font(FONT_R, 9), fill=mute)
    # right: Fed tile
    d.rounded_rectangle([432, 80, 622, 236], radius=14, fill=(247, 147, 26))
    d.text((448, 92), "FED DECISION · WED DEC. 9", font=font(FONT_B, 10), fill=(67, 20, 7))
    d.text((446, 110), "94.6%", font=font(FONT_B, 40), fill=(255, 255, 255))
    d.text((448, 160), "odds of a quarter-point", font=font(FONT_B, 12), fill=(67, 20, 7))
    d.text((448, 178), "hike to 4.00%-4.25%", font=font(FONT_B, 12), fill=(67, 20, 7))
    d.text((448, 206), "CME FedWatch, Dec. 4", font=font(FONT_R, 10), fill=(67, 20, 7))
    d.rounded_rectangle([432, 246, 622, 316], radius=12, fill=(30, 18, 20), outline=(100, 60, 66), width=1)
    d.text((446, 254), "Weekend low (Kraken)", font=font(FONT_R, 11), fill=mute)
    d.text((446, 272), "$40,702", font=font(FONT_B, 24), fill=ink)
    d.text((20, 330), "Sources: Kraken XBT/USD daily candles (UTC weeks); CME Group, Dec. 4, 2026; streak record: CoinDesk, Dec. 7, 2026", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Kraken XBT/USD daily OHLC, Sept. 28 to Dec. 6, 2026", "license": "Public market data", "url": "https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1440", "credit": "Kraken"},
        {"file": "CME Group: A 94.6% hike probability sets the stage for the Fed and CPI", "license": "Facts cited", "url": "https://www.cmegroup.com/videos/2026/12/04/a-94-6-hike-probability-sets-the-stage-for-the-fed-and-cpi-12-.html", "credit": "CME Group"},
    ], "note": "Editorial chart from public market data; no logos."}


def thumb_bsc_members_board():
    """Cream 'members board' card: Bitcoin logo (Wikimedia Commons, public domain), the nine Bitcoin Security
    Consortium members, the fund/review/test pledge (Dec. 7, 2026), developers' end-of-January-2027 drafting target
    and the $15M three-year pledge from the July 23, 2026 launch. No company logos."""
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(252, 248, 240), bottom=(236, 226, 206))
    d = Draw(base)
    ink, mute, brown, orange = (33, 28, 22), (110, 96, 78), (146, 64, 14), (234, 108, 10)
    paste_contain(base, btc, (20, 14, 50, 50), pad=1)
    d = Draw(base)
    d.text((84, 18), "BITCOIN SECURITY CONSORTIUM · DEC. 7, 2026", font=font(FONT_B, 11), fill=brown)
    d.text((84, 36), "Nine firms back the post-quantum plan", font=font(FONT_B, 20), fill=ink)
    names = [("Anchorage", "Digital"), ("ARK Invest", ""), ("BlackRock", ""), ("Block", ""), ("Blockstream", ""),
             ("Coinbase", ""), ("Fidelity", "Digital Assets"), ("Galaxy", ""), ("Strategy", "")]
    for i, (a, b) in enumerate(names):
        cx, cy = 20 + (i % 3) * 134, 80 + (i // 3) * 70
        d.rounded_rectangle([cx, cy, cx + 126, cy + 60], radius=10, fill=(255, 255, 255), outline=(214, 200, 176), width=1)
        f = font(FONT_B, 13)
        if b:
            for j, t in enumerate((a, b)):
                ff = f if j == 0 else font(FONT_R, 11)
                tw = d.textlength(t, font=ff)
                d.text((cx + 63 - tw / 2, cy + 14 + j * 19), t, font=ff, fill=ink)
        else:
            tw = d.textlength(a, font=f)
            d.text((cx + 63 - tw / 2, cy + 22), a, font=f, fill=ink)
    d.rounded_rectangle([428, 80, 620, 160], radius=12, fill=(33, 28, 22))
    d.text((442, 90), "THEIR PLEDGE", font=font(FONT_B, 10), fill=(253, 186, 116))
    d.text((442, 108), "Fund · review · test", font=font(FONT_B, 15), fill=(255, 250, 240))
    d.text((442, 132), "and ready own systems", font=font(FONT_R, 11), fill=(214, 200, 176))
    d.rounded_rectangle([428, 168, 620, 240], radius=12, fill=orange)
    d.text((442, 176), "DEVELOPER DRAFTS DUE", font=font(FONT_B, 10), fill=(67, 20, 7))
    d.text((442, 194), "end of Jan. 2027", font=font(FONT_B, 18), fill=(255, 255, 255))
    d.text((442, 220), "not an activation date", font=font(FONT_R, 10), fill=(67, 20, 7))
    d.rounded_rectangle([428, 248, 620, 290], radius=12, fill=(255, 255, 255), outline=orange, width=2)
    d.text((442, 254), "$15M", font=font(FONT_B, 16), fill=brown)
    d.text((500, 258), "pledged over 3 years", font=font(FONT_R, 10), fill=mute)
    d.text((442, 274), "at launch, July 2026", font=font(FONT_R, 10), fill=mute)
    d.text((20, 312), "Sources: Bitcoin Magazine, The Block (Dec. 7, 2026); consortium launch release (July 23, 2026)", font=font(FONT_R, 9), fill=mute)
    d.text((20, 328), "Bitcoin logo: Wikimedia Commons, public domain", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "Bitcoin Magazine, Dec. 7, 2026", "license": "Facts cited", "url": "https://bitcoinmagazine.com/news/blackrock-coinbase-strategy-back-quantum", "credit": "Bitcoin Magazine"},
        {"file": "Bitcoin Security Consortium launch release, July 23, 2026", "license": "Facts cited", "url": "https://www.strategy.com/press/leading-financial-institutions-bitcoin-companies-launch-the-bitcoin-security-consortium_07-23-2026", "credit": "Strategy press release"},
    ], "note": "Editorial diagram; logo for identification only, no endorsement implied."}


def thumb_nsa_ai_crypto_rules():
    """Amber/charcoal 'proposals under consideration' card: NSA seal (Wikimedia Commons, public domain U.S. government
    insignia), the three ideas Reuters reported (security clearances, limits on commercial AI users, NSA first look)
    and the labs that paused AI cryptography research at the NSA's request (Reuters, Dec. 6, 2026)."""
    seal = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/8/8d/Seal_of_the_U.S._National_Security_Agency.svg", CACHE/"nsa-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(54, 42, 18), bottom=(18, 14, 8))
    d = Draw(base)
    ink, mute, amber, dim = (255, 250, 235), (230, 210, 160), (251, 191, 36), (120, 96, 48)
    paste_contain(base, seal, (16, 12, 72, 72), pad=2)
    d = Draw(base)
    d.text((98, 16), "REUTERS, DEC. 6, 2026 · TWO SOURCES", font=font(FONT_B, 11), fill=amber)
    d.text((98, 34), "NSA weighs limits on", font=font(FONT_B, 20), fill=ink)
    d.text((98, 60), "AI cryptography research", font=font(FONT_B, 20), fill=ink)
    ideas = [("Security clearances", "for sensitive AI crypto work"), ("Limits on commercial", "AI users finding flaws"), ("NSA first look", "at major code-breaking finds")]
    for i, (a, b) in enumerate(ideas):
        y = 100 + i * 64
        d.rounded_rectangle([16, y, 394, y + 56], radius=10, fill=(36, 28, 12), outline=dim, width=1)
        d.rounded_rectangle([28, y + 12, 60, y + 44], radius=6, fill=amber)
        d.text((44, y + 28), str(i + 1), font=font(FONT_B, 18), fill=(36, 28, 12), anchor="mm")
        d.text((74, y + 9), a, font=font(FONT_B, 15), fill=ink)
        d.text((74, y + 31), b, font=font(FONT_R, 12), fill=mute)
    d.rounded_rectangle([408, 100, 624, 276], radius=12, fill=(255, 247, 220))
    d.text((422, 110), "PAUSED AT NSA REQUEST", font=font(FONT_B, 10), fill=(120, 53, 15))
    rows = [("Google", "since November"), ("Anthropic", "on hold since October"), ("OpenAI", "paused, per sources")]
    for i, (a, b) in enumerate(rows):
        y = 132 + i * 46
        d.text((422, y), a, font=font(FONT_B, 16), fill=(40, 30, 10))
        d.text((422, y + 21), b, font=font(FONT_R, 11), fill=(120, 96, 48))
    d.rounded_rectangle([16, 292, 624, 314], radius=6, fill=amber)
    d.text((28, 296), "PROPOSALS ONLY: NOT A FORMAL RULE YET, ENFORCEMENT UNCLEAR", font=font(FONT_B, 11), fill=(36, 28, 12))
    d.text((16, 326), "Source: Reuters, Dec. 6, 2026. NSA seal: Wikimedia Commons, public domain U.S. government insignia", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_the_U.S._National_Security_Agency.svg", "license": "Public domain (U.S. government insignia)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_U.S._National_Security_Agency.svg", "credit": "National Security Agency"},
        {"file": "Reuters, Dec. 6, 2026", "license": "Facts cited", "url": "https://www.investing.com/news/stock-market-news/exclusiveus-nsa-weighing-restrictions-on-aipowered-cryptography-work-5069735", "credit": "Reuters"},
    ], "note": "Editorial diagram; seal shown for identification only, no endorsement implied."}


def thumb_treasury_split_dec7():
    """Teal 'same week, opposite moves' board from company filings of Dec. 7, 2026: Strive +757.85 BTC (8-K, 44,210.2 BTC),
    Smarter Web -805 BTC (RNS, 2,100 BTC left, Coinbase loan repaid), Empery Digital sold all (8-K, $72M cash, no debt).
    No logos; text and numbers only from the filings."""
    base = gradient_bg(top=(8, 52, 56), bottom=(6, 18, 22))
    d = Draw(base)
    ink, mute = (236, 253, 250), (153, 204, 200)
    green, red = (52, 211, 153), (248, 113, 113)
    d.text((20, 16), "Same week, opposite moves", font=font(FONT_B, 22), fill=ink)
    d.text((20, 46), "Bitcoin treasury companies, filings and statements of Dec. 7, 2026", font=font(FONT_R, 11), fill=mute)
    tiles = [
        ("Strive", "+757.85 BTC", green, "\u25b2 bought", ["now 44,210.2 BTC", "No. 2 public holder", "after Strategy"]),
        ("Smarter Web", "\u2212805 BTC", red, "\u25bc sold", ["now 2,100 BTC", "repaid its Coinbase", "credit facility"]),
        ("Empery Digital", "all sold", red, "\u25bc sold", ["now 0 BTC", "$72M cash, no debt", "focus: AI data centers"]),
    ]
    for i, (name, big, col, tag, lines) in enumerate(tiles):
        x = 20 + i * 204
        d.rounded_rectangle([x, 76, x + 192, 272], radius=14, fill=(10, 40, 44), outline=(36, 96, 100), width=1)
        d.rounded_rectangle([x, 76, x + 192, 82], radius=3, fill=col)
        d.text((x + 14, 92), name, font=font(FONT_B, 15), fill=ink)
        d.text((x + 14, 116), tag, font=font(FONT_B, 11), fill=col)
        d.text((x + 14, 136), big, font=font(FONT_B, 22), fill=col)
        for j, ln in enumerate(lines):
            d.text((x + 14, 184 + j * 26), ln, font=font(FONT_R if j else FONT_B, 12), fill=ink if j == 0 else mute)
    d.rounded_rectangle([20, 286, 620, 320], radius=12, fill=(247, 147, 26))
    d.text((34, 294), "Strategy still leads with 853,000 BTC (Form 8-K, Dec. 7, 2026)", font=font(FONT_B, 13), fill=(40, 16, 2))
    d.text((20, 332), "Sources: Strive Form 8-K; Smarter Web RNS; Empery Digital Form 8-K; Strategy Form 8-K (all Dec. 7, 2026)", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "diagram", "sources": [
        {"file": "Strive, Inc. Form 8-K, Dec. 7, 2026", "license": "U.S. SEC filing", "url": "https://www.sec.gov/Archives/edgar/data/1920406/000162828026077537/asst-20261207.htm", "credit": "Strive, Inc."},
        {"file": "Smarter Web Company RNS, Dec. 7, 2026", "license": "Company statement", "url": "https://data.fca.org.uk/artefacts/NSM/RNS/867183a8-a646-4e19-a425-73d7262fae2c.html", "credit": "The Smarter Web Company PLC"},
        {"file": "Empery Digital Form 8-K, Dec. 7, 2026", "license": "U.S. SEC filing", "url": "https://www.sec.gov/Archives/edgar/data/1829794/000168316826009330/empery_8k.htm", "credit": "Empery Digital Inc."},
    ], "note": "Editorial diagram from company filings; no logos."}


def thumb_binance_fsra_hot_cold():
    """Black/amber regulator-review board: Binance logo (Wikimedia Commons), hot vs cold wallet schematic, the three
    areas Abu Dhabi's FSRA is reviewing (governance, outsourcing, hot/cold wallet ratio) and the $6.3B / $2.85B figures
    (Reuters, Dec. 7, 2026)."""
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/e/e8/Binance_Logo.svg", CACHE/"binance-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(30, 26, 12), bottom=(10, 10, 12))
    d = Draw(base)
    ink, mute, amber, red, blue = (254, 252, 232), (214, 204, 160), (240, 185, 11), (248, 113, 113), (96, 165, 250)
    d.rounded_rectangle([18, 16, 186, 62], radius=10, fill=(18, 18, 20), outline=(70, 60, 20), width=1)
    paste_contain(base, logo, (24, 19, 156, 40), pad=3)
    d = Draw(base)
    d.text((200, 18), "Regulator review after the hack", font=font(FONT_B, 19), fill=ink)
    d.text((200, 45), "Abu Dhabi FSRA, Binance's chief regulator (Reuters, Dec. 7, 2026)", font=font(FONT_R, 11), fill=mute)
    # hot vs cold schematic
    d.rounded_rectangle([20, 84, 300, 160], radius=12, fill=(48, 18, 18), outline=red, width=2)
    d.text((34, 94), "HOT WALLETS", font=font(FONT_B, 15), fill=red)
    d.text((34, 118), "connected to the internet", font=font(FONT_R, 11), fill=ink)
    d.text((34, 136), "all stolen funds came from here", font=font(FONT_B, 11), fill=red)
    d.rounded_rectangle([20, 174, 300, 250], radius=12, fill=(14, 28, 52), outline=blue, width=2)
    d.text((34, 184), "COLD WALLETS", font=font(FONT_B, 15), fill=blue)
    d.text((34, 208), "offline storage", font=font(FONT_R, 11), fill=ink)
    d.text((34, 226), "the regulator asks: is the ratio right?", font=font(FONT_B, 11), fill=blue)
    # review areas
    d.text((322, 86), "Under review", font=font(FONT_B, 14), fill=amber)
    for i, t in enumerate(["Governance", "Outsourcing and vendors", "Hot to cold wallet ratio"]):
        y = 112 + i * 46
        d.rounded_rectangle([322, y, 620, y + 36], radius=10, fill=(40, 34, 14), outline=(110, 90, 30), width=1)
        d.ellipse([334, y + 10, 350, y + 26], fill=amber)
        d.text((360, y + 9), t, font=font(FONT_B, 14), fill=ink)
    d.rounded_rectangle([20, 266, 620, 316], radius=12, fill=amber)
    d.text((34, 274), "$6.3B", font=font(FONT_B, 22), fill=(30, 22, 2))
    d.text((112, 280), "attempted theft in October", font=font(FONT_R, 12), fill=(30, 22, 2))
    d.text((340, 274), "$2.85B", font=font(FONT_B, 22), fill=(30, 22, 2))
    d.text((432, 280), "frozen by token issuers", font=font(FONT_R, 12), fill=(30, 22, 2))
    d.text((20, 330), "Source: Reuters, Dec. 7, 2026 \u00b7 Logo: Binance via Wikimedia Commons (identification only)", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Binance_Logo.svg", "license": "Logo", "url": "https://commons.wikimedia.org/wiki/File:Binance_Logo.svg", "credit": "Binance"},
        {"file": "Reuters, Dec. 7, 2026", "license": "Facts cited", "url": "https://www.investing.com/news/economy-news/binances-chief-regulator-says-it-is-reviewing-exchangesgovernance-and-outsourcing-after-hack-5071337", "credit": "Reuters"},
    ], "note": "Editorial diagram; logo shown for identification only, no endorsement implied."}


def thumb_shrincs_output_tree():
    """Indigo diagram of the proposed output type (Delving Bitcoin design post, Dec. 7, 2026): a Merkle root with a
    PQC leaf (SHRINCS or SHRINCS+P-521) and an ECC leaf (P-521 only) guarded by a tripwire; secp256k1 not included.
    Bitcoin logo from Wikimedia Commons (public domain). Numbers only from the post."""
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(30, 27, 75), bottom=(12, 10, 32))
    ink, mute, green, orange, red, lav = (238, 242, 255), (165, 180, 252), (52, 211, 153), (247, 147, 26), (248, 113, 113), (129, 140, 248)
    paste_contain(base, btc, (16, 12, 46, 46), pad=1)
    d = Draw(base)
    d.text((72, 14), "DELVING BITCOIN \u00b7 DEC. 7, 2026 \u00b7 DESIGN, NOT YET A BIP", font=font(FONT_B, 10), fill=lav)
    d.text((72, 30), "Proposed new Bitcoin output type", font=font(FONT_B, 20), fill=ink)
    # root
    d.rounded_rectangle([170, 70, 470, 110], radius=10, fill=(49, 46, 129), outline=lav, width=2)
    d.text((320, 90), "Merkle root of scripts (P2MR-style)", font=font(FONT_B, 13), fill=ink, anchor="mm")
    d.line([(250, 110), (150, 140)], fill=lav, width=2)
    d.line([(390, 110), (470, 140)], fill=lav, width=2)
    # PQC leaf
    d.rounded_rectangle([20, 140, 300, 262], radius=12, fill=(6, 46, 38), outline=green, width=2)
    d.text((34, 150), "PQC LEAF \u00b7 PERMANENT BASE", font=font(FONT_B, 11), fill=green)
    d.text((34, 170), "SHRINCS", font=font(FONT_B, 22), fill=ink)
    d.text((34, 198), "or hybrid SHRINCS + P-521", font=font(FONT_R, 12), fill=ink)
    d.text((34, 218), "hash-based, relies only on SHA-256", font=font(FONT_R, 11), fill=(167, 243, 208))
    d.text((34, 236), "signature up to 5,777 bytes", font=font(FONT_R, 11), fill=(167, 243, 208))
    # ECC leaf
    d.rounded_rectangle([340, 140, 620, 262], radius=12, fill=(60, 34, 8), outline=orange, width=2)
    d.text((354, 150), "ECC LEAF \u00b7 OPTIONAL", font=font(FONT_B, 11), fill=orange)
    d.text((354, 170), "P-521 only", font=font(FONT_B, 22), fill=ink)
    d.text((354, 198), "small signatures, xpubs", font=font(FONT_R, 12), fill=ink)
    # tripwire dashed line
    for x in range(354, 606, 14):
        d.line([(x, 226), (x + 8, 226)], fill=red, width=3)
    d.text((354, 236), "tripwire: can be switched off", font=font(FONT_B, 11), fill=(254, 202, 202))
    # bottom strip
    d.rounded_rectangle([20, 276, 300, 312], radius=10, fill=(69, 10, 10), outline=red, width=1)
    d.text((34, 286), "secp256k1 (used today): not included", font=font(FONT_B, 11), fill=(254, 202, 202))
    d.rounded_rectangle([340, 276, 620, 312], radius=10, fill=(49, 46, 129))
    d.text((354, 286), "Next: BIP drafts with code", font=font(FONT_B, 12), fill=ink)
    d.text((20, 326), "Source: Delving Bitcoin design post (Antoine Poinsot and nine co-authors), Dec. 7, 2026 \u00b7 Bitcoin logo: Wikimedia Commons, public domain", font=font(FONT_R, 8), fill=mute)
    return base, {"kind": "diagram", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "Delving Bitcoin design post, Dec. 7, 2026", "license": "Facts cited", "url": "https://delvingbitcoin.org/t/design-for-a-bitcoin-cryptography-upgrade/3338", "credit": "Antoine Poinsot and co-authors"},
    ], "note": "Editorial diagram redrawn by PlainBTC; logo for identification only."}


def thumb_etf214_inflow_board():
    """Dark green board: +$214.0M net inflow on Dec. 7 (Farside), mini bar chart of the 12 trading days Nov 19 to
    Dec 7, FBTC +$340.4M vs IBIT -$119.6M, and Ionic Digital's sale of 2,991 BTC for $175M (press release)."""
    base = gradient_bg(top=(6, 48, 34), bottom=(4, 16, 12))
    d = Draw(base)
    ink, mute, green, red = (236, 253, 245), (134, 199, 172), (52, 211, 153), (248, 113, 113)
    d.text((20, 14), "U.S. SPOT BITCOIN ETFs \u00b7 MONDAY, DEC. 7, 2026", font=font(FONT_B, 11), fill=green)
    d.text((20, 32), "+$214.0M", font=font(FONT_B, 44), fill=ink)
    d.text((20, 88), "net inflow, the first since Wed., Dec. 2", font=font(FONT_R, 13), fill=mute)
    # fund tiles
    d.rounded_rectangle([20, 116, 196, 176], radius=10, fill=(8, 62, 44), outline=green, width=1)
    d.text((32, 124), "Fidelity FBTC", font=font(FONT_B, 12), fill=ink)
    d.text((32, 144), "+$340.4M", font=font(FONT_B, 20), fill=green)
    d.rounded_rectangle([208, 116, 384, 176], radius=10, fill=(60, 16, 16), outline=red, width=1)
    d.text((220, 124), "BlackRock IBIT", font=font(FONT_B, 12), fill=ink)
    d.text((220, 144), "\u2212$119.6M", font=font(FONT_B, 20), fill=red)
    # mini chart
    flows = [-582.3, -669.2, -569.7, -231.4, -453.0, -389.0, -423.5, -314.4, 190.2, -715.6, -535.7, 214.0]
    x0, y0, bw, gap, scale = 404, 126, 14, 4, 0.115
    d.text((404, 18), "Daily net flows, $M", font=font(FONT_B, 11), fill=mute)
    d.text((404, 34), "Nov. 19 to Dec. 7", font=font(FONT_R, 10), fill=mute)
    d.line([(x0 - 4, y0), (x0 + 12 * (bw + gap), y0)], fill=(134, 199, 172), width=1)
    for i, v in enumerate(flows):
        x = x0 + i * (bw + gap); hpx = abs(v) * scale
        if v > 0: d.rectangle([x, y0 - hpx, x + bw, y0], fill=green)
        else: d.rectangle([x, y0, x + bw, y0 + hpx], fill=red)
    d.text((x0 + 9 * (bw + gap) - 6, y0 + 715.6 * scale + 4), "\u2212715.6", font=font(FONT_B, 9), fill=red)
    d.text((x0 + 11 * (bw + gap) - 10, y0 - 214 * scale - 14), "+214.0", font=font(FONT_B, 9), fill=green)
    # Ionic strip
    d.rounded_rectangle([20, 238, 620, 306], radius=12, fill=(247, 147, 26))
    d.text((34, 246), "MINER IONIC DIGITAL (IOND) SOLD ALL ITS BITCOIN", font=font(FONT_B, 11), fill=(60, 24, 2))
    d.text((34, 264), "2,991 BTC for $175M", font=font(FONT_B, 22), fill=(30, 12, 2))
    d.text((330, 270), "avg $58,446 per BTC, net of costs", font=font(FONT_R, 12), fill=(60, 24, 2))
    d.text((20, 326), "Sources: Farside Investors (Dec. 8, 2026); Ionic Digital press release (Dec. 7, 2026)", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "chart", "sources": [
        {"file": "Farside Investors Bitcoin ETF Flow", "license": "Facts cited", "url": "https://farside.co.uk/btc/", "credit": "Farside Investors"},
        {"file": "Ionic Digital press release, Dec. 7, 2026", "license": "Company statement", "url": "https://www.globenewswire.com/news-release/2026/12/07/3416867/0/en/ionic-digital-completes-sale-of-remaining-bitcoin-holdings.html", "credit": "Ionic Digital Inc."},
    ], "note": "Editorial chart from published figures; no logos."}



def thumb_dol_401k_six_factors():
    """Warm cream card: U.S. Department of Labor seal (Wikimedia Commons, public domain), the six factors of the
    final 401(k) investment selection rule (DOL / CNBC, Dec. 8, 2026) and the Feb. 13, 2027 effective date
    (401k Specialist). Numbers only from the article."""
    seal = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/c/c1/Seal_of_the_United_States_Department_of_Labor.svg", CACHE/"dol-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(254, 249, 238), bottom=(243, 228, 200))
    ink, mute, navy, green, orange = (28, 25, 23), (87, 83, 78), (30, 58, 138), (21, 128, 61), (194, 65, 12)
    paste_contain(base, seal, (532, 12, 92, 92), pad=2)
    d = Draw(base)
    d.text((24, 20), "U.S. LABOR DEPT \u00b7 FINAL RULE \u00b7 DEC. 8, 2026", font=font(FONT_B, 12), fill=navy)
    d.text((24, 40), "401(k) safe harbor:", font=font(FONT_B, 24), fill=ink)
    d.text((24, 72), "six factors to weigh", font=font(FONT_B, 24), fill=ink)
    factors = ["Performance", "Fees", "Liquidity", "Valuation", "Benchmarks", "Complexity"]
    for i, f_ in enumerate(factors):
        col, row = i % 3, i // 3
        x, y = 24 + col * 202, 120 + row * 62
        d.rounded_rectangle([x, y, x + 190, y + 50], radius=12, fill=(255, 255, 255), outline=navy, width=2)
        d.text((x + 14, y + 25), f"{i + 1}", font=font(FONT_B, 20), fill=orange, anchor="lm")
        d.text((x + 40, y + 25), f_, font=font(FONT_B, 16), fill=ink, anchor="lm")
    d.rounded_rectangle([24, 252, 616, 306], radius=12, fill=navy)
    d.text((40, 262), "90 MILLION+", font=font(FONT_B, 18), fill=(255, 255, 255))
    d.text((40, 284), "Americans, says the department", font=font(FONT_R, 11), fill=(219, 234, 254))
    d.text((300, 262), "IN EFFECT FEB. 13, 2027", font=font(FONT_B, 14), fill=(254, 215, 170))
    d.text((300, 284), "no standalone crypto allocation", font=font(FONT_R, 11), fill=(219, 234, 254))
    d.text((24, 320), "Sources: U.S. Department of Labor, Dec. 8, 2026; CNBC; 401k Specialist. DOL seal: Wikimedia Commons, public domain", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_the_United_States_Department_of_Labor.svg", "license": "Public domain (U.S. government)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Department_of_Labor.svg", "credit": "U.S. Department of Labor"},
        {"file": "DOL press release, Dec. 8, 2026", "license": "Facts cited", "url": "https://www.dol.gov/newsroom/releases/ebsa", "credit": "U.S. Department of Labor"},
        {"file": "CNBC, Dec. 8, 2026", "license": "Facts cited", "url": "https://www.cnbc.com/2026/12/08/401k-alts-rule-labor-department.html", "credit": "CNBC"},
    ], "note": "Editorial diagram; seal shown for identification only, no endorsement implied."}


def thumb_sec_haircut_bars():
    """Deep plum card: SEC seal (Wikimedia Commons, public domain) and two bars showing how much a $100 position
    counts toward broker-dealer net capital under the proposal: $80 (20% haircut, qualifying non-security crypto)
    vs $98 (2% haircut, GENIUS Act payment stablecoins). Atkins statement, Dec. 8, 2026; crypto.news example."""
    sec = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/1/1c/Seal_of_the_United_States_Securities_and_Exchange_Commission.svg", CACHE/"sec-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(59, 7, 100), bottom=(24, 4, 40))
    ink, mute, lav, gold, mint = (250, 245, 255), (216, 180, 254), (192, 132, 252), (251, 191, 36), (110, 231, 183)
    paste_contain(base, sec, (540, 12, 84, 84), pad=2)
    d = Draw(base)
    d.text((24, 20), "SEC PROPOSAL \u00b7 DEC. 8, 2026 \u00b7 BROKER-DEALER NET CAPITAL", font=font(FONT_B, 11), fill=lav)
    d.text((24, 40), "How much $100 of crypto", font=font(FONT_B, 22), fill=ink)
    d.text((24, 68), "would count toward capital", font=font(FONT_B, 22), fill=ink)
    x0, full = 24, 470
    for y, label, kept, pct, col in ((118, "Qualifying non-security crypto asset", 80, "20% haircut", gold),
                                     (196, "GENIUS Act payment stablecoin", 98, "2% haircut", mint)):
        d.text((x0, y), label, font=font(FONT_B, 13), fill=ink)
        d.rounded_rectangle([x0, y + 22, x0 + full, y + 56], radius=8, fill=(76, 29, 149))
        d.rounded_rectangle([x0, y + 22, x0 + int(full * kept / 100), y + 56], radius=8, fill=col)
        d.text((x0 + 12, y + 39), f"${kept}", font=font(FONT_B, 18), fill=(24, 4, 40), anchor="lm")
        d.text((x0 + full + 12, y + 39), pct, font=font(FONT_B, 14), fill=col, anchor="lm")
    d.rounded_rectangle([24, 272, 616, 306], radius=10, fill=(88, 28, 135))
    d.text((38, 289), "New Rule 15c3-6: custody + separate reserves  \u00b7  60-day comment period", font=font(FONT_B, 12), fill=ink, anchor="lm")
    d.text((24, 320), "Sources: SEC Chairman Paul Atkins statement, Dec. 8, 2026; crypto.news. SEC seal: Wikimedia Commons, public domain", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "chart", "sources": [
        {"file": "Seal_of_the_United_States_Securities_and_Exchange_Commission.svg", "license": "Public domain (U.S. government)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Securities_and_Exchange_Commission.svg", "credit": "SEC"},
        {"file": "SEC Chairman Atkins statement, Dec. 8, 2026", "license": "Facts cited", "url": "https://www.sec.gov/newsroom/speeches-statements/atkins-120826-statement-proposed-amendments-broker-dealer-financial-responsibility-rules-applied-crypto-assets", "credit": "SEC"},
        {"file": "crypto.news, Dec. 8, 2026", "license": "Facts cited", "url": "https://crypto.news/sec-broker-dealer-crypto-custody/", "credit": "crypto.news"},
    ], "note": "Editorial chart from published figures; seal for identification only."}




def thumb_fed_hike_dec9_btc_slide():
    """Pale mint 'Fed hike vs bitcoin' card: Federal Reserve System seal (Wikimedia Commons, public domain), rate step
    3.75%-4% -> 4%-4.25% (FOMC statement, Dec. 9, 2026, 12-0), and a mini line of Kraken XBT/USD hourly closes
    Dec. 9-10, 2026 (frozen JSON) from the $51,077.80 pre-decision high to the $46,646.40 Thursday low."""
    seal = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/1/1a/Seal_of_the_United_States_Federal_Reserve_System.svg", CACHE/"fed-system-seal.svg")).convert("RGBA")
    data = json.loads((ROOT / "tools" / "data" / "kraken-XBTUSD-1h-dec8-dec10-2026.json").read_text())
    rows = next(v for k, v in data["result"].items() if k != "last")
    t0 = datetime(2026, 12, 9, 0, 0, tzinfo=timezone.utc).timestamp()
    rows = [(int(r[0]), float(r[4])) for r in rows if int(r[0]) >= t0]
    base = gradient_bg(top=(236, 253, 245), bottom=(209, 237, 226))
    d = Draw(base)
    ink, mute, green, deep, red = (6, 32, 24), (55, 85, 72), (5, 150, 105), (6, 78, 59), (220, 38, 38)
    paste_contain(base, seal, (18, 16, 92, 92), pad=2)
    d = Draw(base)
    d.text((122, 22), "THE FED \u00b7 WED., DEC. 9, 2026", font=font(FONT_B, 11), fill=deep)
    d.text((122, 40), "Quarter-point hike", font=font(FONT_B, 21), fill=ink)
    d.text((122, 72), "unanimous 12-0 vote", font=font(FONT_R, 13), fill=mute)
    # rate steps
    d.rounded_rectangle([18, 122, 150, 196], radius=12, fill=(255, 255, 255), outline=(148, 190, 170), width=2)
    d.text((32, 130), "BEFORE", font=font(FONT_B, 10), fill=mute)
    d.text((32, 150), "3.75%-4%", font=font(FONT_B, 19), fill=ink)
    d.line([(156, 159), (186, 159)], fill=deep, width=4)
    d.polygon([(186, 150), (198, 159), (186, 168)], fill=deep)
    d.rounded_rectangle([204, 112, 352, 206], radius=12, fill=deep)
    d.text((218, 122), "NOW", font=font(FONT_B, 10), fill=(167, 243, 208))
    d.text((218, 142), "4%-4.25%", font=font(FONT_B, 22), fill=(255, 255, 255))
    d.text((218, 176), "fed funds target", font=font(FONT_R, 11), fill=(209, 250, 229))
    d.rounded_rectangle([18, 222, 352, 300], radius=12, fill=(255, 255, 255), outline=(148, 190, 170), width=2)
    d.text((32, 232), "MEDIAN PROJECTION, END OF 2027", font=font(FONT_B, 10), fill=mute)
    d.text((32, 252), "4.6%", font=font(FONT_B, 28), fill=ink)
    d.text((120, 262), "up from 4.1% in September", font=font(FONT_R, 12), fill=mute)
    # mini BTC line
    x0, x1, y0, y1 = 378, 622, 120, 290
    d.rounded_rectangle([366, 22, 626, 304], radius=14, fill=(255, 255, 255), outline=(148, 190, 170), width=2)
    d.text((380, 32), "BITCOIN ON KRAKEN, HOURLY", font=font(FONT_B, 10), fill=mute)
    d.text((380, 48), "\u22128.7%", font=font(FONT_B, 30), fill=red)
    d.text((380, 86), "$51,078 high to $46,646 low", font=font(FONT_R, 11), fill=mute)
    lo_v, hi_v = 46400, 51300
    pts = []
    for i, (_, c) in enumerate(rows):
        x = x0 + (x1 - x0) * i / (len(rows) - 1)
        y = y1 - (c - lo_v) / (hi_v - lo_v) * (y1 - y0)
        pts.append((x, y))
    fed_i = next(i for i, (t, _) in enumerate(rows) if t >= datetime(2026, 12, 9, 19, 0, tzinfo=timezone.utc).timestamp())
    fx = pts[fed_i][0]
    d.line([(fx, y0 - 4), (fx, y1 + 4)], fill=(234, 179, 8), width=2)
    d.text((fx + 4, y1 - 2), "Fed", font=font(FONT_B, 10), fill=(161, 98, 7))
    d.line(pts, fill=green, width=3)
    d.text((18, 330), "Sources: Federal Reserve, Dec. 9, 2026; Kraken XBT/USD hourly candles, Dec. 9-10. Seal: Wikimedia Commons, public domain", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_the_United_States_Federal_Reserve_System.svg", "license": "Public domain (U.S. government)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Federal_Reserve_System.svg", "credit": "Federal Reserve System"},
        {"file": "Federal Reserve issues FOMC statement, Dec. 9, 2026", "license": "Facts cited", "url": "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm", "credit": "Federal Reserve"},
        {"file": "Summary of Economic Projections, Dec. 9, 2026", "license": "Facts cited", "url": "https://www.federalreserve.gov/monetarypolicy/fomcprojtabl20261209.htm", "credit": "Federal Reserve"},
        {"file": "Kraken XBT/USD hourly OHLC, Dec. 9-10, 2026 (tools/data/kraken-XBTUSD-1h-dec8-dec10-2026.json)", "license": "Public market data", "url": "https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=60", "credit": "Kraken"},
    ], "note": "Editorial diagram; seal shown for identification only, no endorsement implied."}


def thumb_nasdaq_latitude_settlement():
    """White/indigo card: Nasdaq, BNY (Wikimedia Commons, public domain logos) and Kraken app icon (Kraken press assets)
    for Latitude ATS (Nasdaq, Dec. 10, 2026), with a settlement comparison: a stock trade 'still takes a day' (Payward
    co-CEO Arjun Sethi) vs same-day settlement planned for Nasdaq Equity Tokens; Q2 2027 target."""
    nd = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/8/87/NASDAQ_Logo.svg", CACHE/"nasdaq-logo-2019.svg")).convert("RGBA")
    bny = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/6/6e/BNY_logo_2024.svg", CACHE/"bny-logo-2024.svg")).convert("RGBA")
    kr = Image.open(fetch(KRAKEN_ICON, CACHE/"kraken-app-icon-purple.svg")).convert("RGBA")
    base = gradient_bg(top=(245, 243, 255), bottom=(224, 231, 255))
    d = Draw(base)
    ink, mute, indigo, teal = (17, 24, 39), (71, 85, 105), (67, 56, 202), (13, 148, 136)
    d.text((22, 18), "NASDAQ \u00b7 LATITUDE ATS \u00b7 TOKENIZED STOCKS", font=font(FONT_B, 11), fill=indigo)
    # logo row
    tiles = [(nd, "Venue", 22, 200), (bny, "Settlement", 234, 172), (kr, "Payward (Kraken)", 418, 200)]
    for logo, cap, x, w_ in tiles:
        d.rounded_rectangle([x, 42, x + w_, 132], radius=14, fill=(255, 255, 255), outline=(199, 210, 254), width=2)
        paste_contain(base, logo, (x + 6, 46, w_ - 12, 62), pad=6)
        d = Draw(base)
        tw = d.textlength(cap, font=font(FONT_B, 11))
        d.text((x + (w_ - tw) / 2, 110), cap, font=font(FONT_B, 11), fill=mute)
    # settlement bars
    d.text((22, 152), "How long settlement takes", font=font(FONT_B, 15), fill=ink)
    d.text((22, 178), "Stock trade today", font=font(FONT_R, 12), fill=mute)
    d.rounded_rectangle([170, 176, 600, 198], radius=8, fill=(203, 213, 225))
    d.text((180, 179), "about a day after the trade", font=font(FONT_B, 11), fill=ink)
    d.text((22, 214), "Planned for NETs", font=font(FONT_R, 12), fill=mute)
    d.rounded_rectangle([170, 212, 360, 234], radius=8, fill=teal)
    d.text((180, 215), "same day", font=font(FONT_B, 11), fill=(255, 255, 255))
    d.rounded_rectangle([22, 252, 618, 306], radius=12, fill=indigo)
    d.text((38, 260), "Q2 2027", font=font(FONT_B, 24), fill=(255, 255, 255))
    d.text((176, 262), "planned launch, subject to regulatory approval;", font=font(FONT_R, 12), fill=(224, 231, 255))
    d.text((176, 280), "trading 23 hours a day, 365 days a year", font=font(FONT_R, 12), fill=(224, 231, 255))
    d.text((22, 326), "Sources: Nasdaq, Dec. 10, 2026; CoinMarketCap. Logos: Wikimedia Commons (public domain), Kraken press assets", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "NASDAQ_Logo.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:NASDAQ_Logo.svg", "credit": "Nasdaq"},
        {"file": "BNY_logo_2024.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:BNY_logo_2024.svg", "credit": "BNY"},
        {"file": "Kraken app icon", "license": "Press asset (identification)", "url": KRAKEN_ICON, "credit": "Kraken"},
        {"file": "Nasdaq to Launch Issuer-Centric Venue for Tokenized Equities, Dec. 10, 2026", "license": "Facts cited", "url": "https://ir.nasdaq.com/news-releases/news-release-details/nasdaq-launch-issuer-centric-venue-tokenized-equities", "credit": "Nasdaq"},
    ], "note": "Editorial composite; trademarks belong to their owners, shown for identification only."}


def thumb_ledger_taproot_address_board():
    """Light rose/cream 'which addresses are affected' board: Ledger logo (Wikimedia Commons, CC BY-SA 4.0) with the
    address types from Ledger's Dec. 11, 2026 security update on X (bc1p accounts that sent with Bitcoin app < 2.6.0 at
    risk; bc1q, nested SegWit, legacy and receive-only Taproot not at risk) and Galaxy Research's ~1,211 BTC estimate."""
    lg = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/f/f0/Ledger-logo-long.svg", CACHE/"ledger-logo-long.svg")).convert("RGBA")
    base = gradient_bg(top=(255, 247, 237), bottom=(254, 226, 226))
    d = Draw(base)
    ink, mute, red, green, deep = (28, 25, 23), (87, 83, 78), (185, 28, 28), (21, 128, 61), (127, 29, 29)
    d.rounded_rectangle([18, 16, 196, 64], radius=12, fill=(255, 255, 255), outline=(254, 202, 202), width=2)
    paste_contain(base, lg, (24, 20, 166, 40), pad=4)
    d = Draw(base)
    d.text((212, 20), "SECURITY UPDATE \u00b7 FRI., DEC. 11, 2026", font=font(FONT_B, 11), fill=deep)
    d.text((212, 38), "Which bitcoin addresses are at risk?", font=font(FONT_B, 18), fill=ink)
    rows = [
        ("bc1p\u2026", "Taproot, sent with app below 2.6.0", "AT RISK", red),
        ("bc1p\u2026", "Taproot, only received bitcoin", "not at risk", green),
        ("bc1q\u2026", "Native SegWit", "not at risk", green),
        ("3\u2026", "Nested SegWit", "not at risk", green),
        ("1\u2026", "Legacy", "not at risk", green),
    ]
    y = 80
    for i, (pre, desc, verdict, col) in enumerate(rows):
        hot = i == 0
        d.rounded_rectangle([18, y, 418, y + 38], radius=10, fill=(254, 242, 242) if hot else (255, 255, 255),
                            outline=red if hot else (231, 229, 228), width=3 if hot else 1)
        d.text((30, y + 9), pre, font=font(FONT_B, 16), fill=ink)
        d.text((100, y + 11), desc, font=font(FONT_R, 11), fill=mute)
        vw = d.textlength(verdict, font=font(FONT_B, 11))
        d.rounded_rectangle([408 - vw - 16, y + 9, 408, y + 29], radius=8, fill=col)
        d.text((408 - vw - 8, y + 12), verdict, font=font(FONT_B, 11), fill=(255, 255, 255))
        y += 46
    # right column
    d.rounded_rectangle([434, 80, 622, 190], radius=14, fill=deep)
    d.text((448, 90), "POTENTIAL EXPOSURE", font=font(FONT_B, 10), fill=(254, 202, 202))
    d.text((448, 108), "~1,211 BTC", font=font(FONT_B, 26), fill=(255, 255, 255))
    d.text((448, 146), "0.006% of all bitcoin", font=font(FONT_R, 11), fill=(254, 226, 226))
    d.text((448, 164), "Galaxy Research estimate", font=font(FONT_R, 11), fill=(254, 226, 226))
    d.rounded_rectangle([434, 200, 622, 304], radius=14, fill=(255, 255, 255), outline=(254, 202, 202), width=2)
    d.text((448, 210), "WHAT LEDGER SAYS TO DO", font=font(FONT_B, 10), fill=mute)
    d.text((448, 230), "1. Update app to 2.6.0", font=font(FONT_B, 12), fill=ink)
    d.text((448, 252), "2. Move Taproot funds", font=font(FONT_B, 12), fill=ink)
    d.text((448, 274), "Recovery phrase: OK", font=font(FONT_B, 12), fill=green)
    d.text((18, 330), "Sources: Ledger on X, Dec. 11, 2026; Galaxy Research via Decrypt. Logo: Wikimedia Commons (CC BY-SA 4.0), identification only", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Ledger-logo-long.svg", "license": "CC BY-SA 4.0 (logo, identification only)", "url": "https://commons.wikimedia.org/wiki/File:Ledger-logo-long.svg", "credit": "Ledger / Wikimedia Commons"},
        {"file": "Ledger security update: Bitcoin Taproot, Dec. 11, 2026", "license": "Facts cited", "url": "https://x.com/Ledger/status/2131323321278943706", "credit": "Ledger"},
        {"file": "Galaxy Research estimate via Decrypt, Dec. 11, 2026", "license": "Facts cited", "url": "https://decrypt.co/384994/ledger-users-urged-to-move-taproot-bitcoin-after-researcher-flags-key-exposure-flaw", "credit": "Galaxy Research / Decrypt"},
    ], "note": "Editorial diagram; trademarks belong to their owners, shown for identification only."}


def thumb_bith_3x_debut():
    """Light teal 'leverage dial' card: Cboe Global Markets logo (Wikimedia Commons, public domain) with 1x/2x/3x daily
    leverage steps and BITH first-day fund data from the Volatility Shares fund page (close $41.55, NAV $41.56, 1.85%
    expense ratio, ~302% futures exposure, data as of Dec. 10-11, 2026)."""
    cb = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/8/8a/Cboe_Global_Markets_Logo.svg", CACHE/"cboe-global-markets-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(240, 253, 250), bottom=(204, 238, 233))
    d = Draw(base)
    ink, mute, teal, deep, red = (15, 23, 42), (71, 85, 105), (13, 148, 136), (17, 94, 89), (220, 38, 38)
    d.rounded_rectangle([18, 16, 168, 64], radius=12, fill=(255, 255, 255), outline=(153, 213, 204), width=2)
    paste_contain(base, cb, (24, 20, 138, 40), pad=4)
    d = Draw(base)
    d.text((184, 20), "CBOE BZX \u00b7 DEBUT THU., DEC. 10, 2026", font=font(FONT_B, 11), fill=deep)
    d.text((184, 38), "BITH: 3x bitcoin's daily move", font=font(FONT_B, 18), fill=ink)
    # leverage steps
    d.text((18, 84), "DAILY LEVERAGE TARGET", font=font(FONT_B, 10), fill=mute)
    steps = [("1x", "spot bitcoin ETF", 90, (148, 163, 184)), ("2x", "earlier leveraged funds", 180, (45, 212, 191)), ("3x", "BITH, new", 270, teal)]
    y = 102
    for lab, cap, wd, col in steps:
        d.rounded_rectangle([18, y, 18 + wd, y + 30], radius=8, fill=col)
        d.text((26, y + 6), lab, font=font(FONT_B, 15), fill=(255, 255, 255))
        d.text((26 + wd, y + 8), "  " + cap, font=font(FONT_R, 11), fill=ink)
        y += 40
    d.rounded_rectangle([18, 232, 410, 304], radius=12, fill=(255, 255, 255), outline=(153, 213, 204), width=2)
    d.text((30, 240), "THE CATCH", font=font(FONT_B, 10), fill=red)
    d.text((30, 258), "Leverage resets every day; investors can lose", font=font(FONT_R, 12), fill=ink)
    d.text((30, 278), "everything in a single day, the issuer warns", font=font(FONT_R, 12), fill=ink)
    # right data tiles
    tiles = [("FIRST-DAY CLOSE", "$41.55", "NAV $41.56"), ("EXPENSE RATIO", "1.85%", "per year"), ("HOLDS", "CME futures", "~302% of net assets")]
    y = 84
    for lab, big, sub in tiles:
        d.rounded_rectangle([426, y, 622, y + 68], radius=12, fill=deep if lab == "FIRST-DAY CLOSE" else (255, 255, 255),
                            outline=(153, 213, 204), width=2)
        hot = lab == "FIRST-DAY CLOSE"
        d.text((440, y + 8), lab, font=font(FONT_B, 10), fill=(153, 246, 228) if hot else mute)
        d.text((440, y + 24), big, font=font(FONT_B, 20), fill=(255, 255, 255) if hot else ink)
        d.text((440, y + 50), sub, font=font(FONT_R, 10), fill=(204, 251, 241) if hot else mute)
        y += 74
    d.text((18, 330), "Source: Volatility Shares BITH fund page, data as of Dec. 10-11, 2026. Logo: Wikimedia Commons (public domain), identification only", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Cboe_Global_Markets_Logo.svg", "license": "Public domain (logo)", "url": "https://commons.wikimedia.org/wiki/File:Cboe_Global_Markets_Logo.svg", "credit": "Cboe Global Markets"},
        {"file": "BITH 3x Bitcoin ETF fund page (fund data as of Dec. 10, 2026; holdings as of Dec. 11, 2026)", "license": "Facts cited", "url": "https://www.volatilityshares.com/bith", "credit": "Volatility Shares"},
    ], "note": "Editorial diagram; leverage bars show the daily targets (1x, 2x, 3x), not returns. Trademarks belong to their owners."}



def thumb_coinbase_quantum_roadmap():
    """Coinbase-blue 'roadmap' board: official Coinbase icon (Wikimedia Commons, identification only) with the dated
    targets from Coinbase's Dec. 10, 2026 blog post (100% of stored BTC by Jan. 19, 2027; 85% of all assets by end of
    Feb. 2027; goal ~100% by end of 2027) and a drawn reusable vs single-use wallet diagram."""
    cb = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/5/5c/Coinbase_Icon.png", CACHE/"coinbase-icon.png")).convert("RGBA")
    base = gradient_bg(top=(0, 70, 230), bottom=(4, 16, 60))
    d = Draw(base)
    ink, mute, pale, cyan, green, red = (255, 255, 255), (180, 200, 235), (214, 228, 255), (125, 211, 252), (74, 222, 128), (248, 113, 113)
    d.rounded_rectangle([18, 16, 70, 68], radius=14, fill=(255, 255, 255))
    paste_contain(base, cb, (20, 18, 48, 48), pad=3)
    d = Draw(base)
    d.text((84, 20), "QUANTUM ROADMAP \u00b7 THU., DEC. 10, 2026", font=font(FONT_B, 11), fill=cyan)
    d.text((84, 38), "Coinbase sets dated targets", font=font(FONT_B, 19), fill=ink)
    rows = [("Bitcoin stored on Coinbase", "100%", "by Jan. 19, 2027", 1.0, green),
            ("All assets on Coinbase", "85%", "by end of Feb. 2027", 0.85, cyan),
            ("All assets (goal)", "~100%", "by end of 2027", 1.0, (147, 197, 253))]
    y = 88
    for label, pct, when, frac, col in rows:
        d.text((18, y), label, font=font(FONT_B, 12), fill=pale)
        d.text((330, y), when, font=font(FONT_R, 11), fill=mute, anchor="ra")
        d.rounded_rectangle([18, y + 20, 330, y + 42], radius=10, fill=(20, 40, 95))
        d.rounded_rectangle([18, y + 20, 18 + int(312 * frac), y + 42], radius=10, fill=col)
        d.text((26, y + 24), pct, font=font(FONT_B, 13), fill=(4, 16, 60))
        y += 64
    # right: reusable vs single-use diagram
    d.rounded_rectangle([352, 84, 622, 300], radius=16, fill=(8, 28, 88), outline=(59, 91, 170), width=2)
    d.text((366, 94), "HOW: REUSABLE \u2192 SINGLE-USE", font=font(FONT_B, 10), fill=cyan)
    d.rounded_rectangle([366, 116, 470, 176], radius=10, fill=(30, 20, 40), outline=red, width=2)
    d.text((418, 124), "reused", font=font(FONT_B, 12), fill=red, anchor="ma")
    d.text((418, 142), "address", font=font(FONT_R, 11), fill=pale, anchor="ma")
    d.text((418, 158), "key revealed", font=font(FONT_R, 10), fill=red, anchor="ma")
    d.text((490, 136), "\u2192", font=font(FONT_B, 22), fill=ink)
    for i in range(3):
        bx = 524 + (i % 2) * 44
        by = 112 + i * 22
        d.rounded_rectangle([bx, by, bx + 40, by + 18], radius=5, fill=(16, 60, 50), outline=green, width=2)
        d.text((bx + 20, by + 3), "1x", font=font(FONT_B, 10), fill=green, anchor="ma")
    d.text((366, 192), "Each address is spent once,", font=font(FONT_R, 11), fill=pale)
    d.text((366, 208), "then dropped. The public key", font=font(FONT_R, 11), fill=pale)
    d.text((366, 224), "stays hidden behind a hash.", font=font(FONT_R, 11), fill=pale)
    d.text((366, 250), "Customer action needed:", font=font(FONT_B, 11), fill=mute)
    d.text((366, 268), "none, Coinbase says", font=font(FONT_B, 13), fill=green)
    d.text((18, 330), "Source: Coinbase blog, Dec. 10, 2026. Logo: Wikimedia Commons, identification only. Diagram by PlainBTC", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Coinbase_Icon.png", "license": "Logo (identification only)", "url": "https://commons.wikimedia.org/wiki/File:Coinbase_Icon.png", "credit": "Coinbase"},
        {"file": "Coinbase's product readiness for post quantum and other cryptography updates, Dec. 10, 2026", "license": "Facts cited", "url": "https://www.coinbase.com/blog/coinbases-product-readiness-for-post-quantum-and-other-cryptography-updates", "credit": "Coinbase"},
    ], "note": "Editorial diagram; bars show Coinbase's stated targets, not measured progress. Trademarks belong to their owners."}


def thumb_fdic_genius_insurance_board():
    """Mint 'is it insured?' board: FDIC seal (Wikimedia Commons, U.S. government work, public domain) with the two
    deposit-insurance points from the FDIC's Dec. 10, 2026 final GENIUS Act rule (payment stablecoins not insured, no
    pass-through on reserve deposits; tokenized deposits treated like other deposits) and its Jan. 18, 2027 effective date."""
    fdic = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/b/bd/Seal_of_the_United_States_Federal_Deposit_Insurance_Corporation.svg", CACHE/"fdic-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(240, 253, 244), bottom=(209, 250, 229))
    d = Draw(base)
    ink, mute, green, red, deep = (20, 32, 28), (71, 85, 80), (21, 128, 61), (185, 28, 28), (6, 78, 59)
    paste_contain(base, fdic, (16, 12, 64, 64), pad=2)
    d = Draw(base)
    d.text((90, 20), "FDIC FINAL RULE \u00b7 GENIUS ACT \u00b7 DEC. 10, 2026", font=font(FONT_B, 11), fill=deep)
    d.text((90, 38), "Is it FDIC insured?", font=font(FONT_B, 21), fill=ink)
    # left tile: stablecoin
    d.rounded_rectangle([18, 86, 314, 262], radius=16, fill=(255, 255, 255), outline=(254, 202, 202), width=2)
    d.ellipse([40, 112, 120, 192], fill=(254, 243, 199), outline=(217, 119, 6), width=4)
    d.text((80, 136), "$1", font=font(FONT_B, 24), fill=(146, 64, 14), anchor="ma")
    d.text((136, 112), "Payment", font=font(FONT_B, 15), fill=ink)
    d.text((136, 132), "stablecoin", font=font(FONT_B, 15), fill=ink)
    d.text((136, 158), "Bank cash behind it is", font=font(FONT_R, 10), fill=mute)
    d.text((136, 172), "the issuer's deposit,", font=font(FONT_R, 10), fill=mute)
    d.text((136, 186), "not passed through", font=font(FONT_R, 10), fill=mute)
    d.rounded_rectangle([40, 210, 292, 246], radius=10, fill=red)
    d.text((166, 219), "NOT FDIC INSURED", font=font(FONT_B, 15), fill=(255, 255, 255), anchor="ma")
    # right tile: tokenized deposit
    d.rounded_rectangle([326, 86, 622, 262], radius=16, fill=(255, 255, 255), outline=(167, 243, 208), width=2)
    d.polygon([(348, 136), (388, 112), (428, 136)], fill=(203, 213, 225))
    for i in range(4):
        d.rectangle([352 + i * 20, 140, 360 + i * 20, 180], fill=(203, 213, 225))
    d.rectangle([346, 182, 430, 190], fill=(148, 163, 184))
    d.text((444, 112), "Tokenized", font=font(FONT_B, 15), fill=ink)
    d.text((444, 132), "bank deposit", font=font(FONT_B, 15), fill=ink)
    d.text((444, 158), "A deposit on a ledger", font=font(FONT_R, 10), fill=mute)
    d.text((444, 172), "is still a deposit if it", font=font(FONT_R, 10), fill=mute)
    d.text((444, 186), "meets the legal definition", font=font(FONT_R, 10), fill=mute)
    d.rounded_rectangle([348, 210, 600, 246], radius=10, fill=green)
    d.text((474, 219), "INSURED LIKE A DEPOSIT", font=font(FONT_B, 14), fill=(255, 255, 255), anchor="ma")
    d.rounded_rectangle([18, 274, 622, 310], radius=10, fill=deep)
    d.text((320, 284), "Effective Jan. 18, 2027  \u00b7  Redeem within 2 business days", font=font(FONT_B, 13), fill=(236, 253, 245), anchor="ma")
    d.text((18, 330), "Source: FDIC press release and FIL, Dec. 10, 2026. Seal: Wikimedia Commons (public domain), identification only", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_the_United_States_Federal_Deposit_Insurance_Corporation.svg", "license": "Public domain (U.S. government)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Federal_Deposit_Insurance_Corporation.svg", "credit": "FDIC"},
        {"file": "FDIC Board Approves Final Rule Implementing the GENIUS Act, Dec. 10, 2026", "license": "Public record", "url": "https://www.fdic.gov/news/press-releases/2026/fdic-board-approves-final-rule-implementing-genius-act", "credit": "FDIC"},
    ], "note": "Editorial diagram drawn by PlainBTC. Official seal used for identification only."}


def thumb_coinbase_wa_staking_ruling():
    """Parchment 'court ruling' board in Washington evergreen: drawn gavel, official Coinbase icon (Wikimedia Commons,
    identification only), the $4 million fine set aside, and the Washington staking figures Coinbase gave in its
    Sept. 25, 2026 motion (158,549 users, ~$346M staked, ~$64.7M rewards), as reported by Unchained, Dec. 11, 2026."""
    cb = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/5/5c/Coinbase_Icon.png", CACHE/"coinbase-icon.png")).convert("RGBA")
    base = gradient_bg(top=(251, 247, 236), bottom=(236, 226, 200))
    d = Draw(base)
    ink, mute, ever, deep, red, wood = (28, 36, 30), (92, 98, 88), (21, 94, 62), (12, 60, 40), (176, 38, 38), (120, 72, 36)
    d.rounded_rectangle([18, 16, 70, 68], radius=14, fill=(255, 255, 255), outline=(214, 204, 176), width=2)
    paste_contain(base, cb, (20, 18, 48, 48), pad=3)
    d = Draw(base)
    d.text((84, 20), "WASHINGTON \u00b7 INITIAL ORDER \u00b7 DEC. 10, 2026", font=font(FONT_B, 11), fill=ever)
    d.text((84, 38), "Staking ruled not a security", font=font(FONT_B, 19), fill=ink)
    # gavel + sound block (drawn)
    d.rounded_rectangle([40, 236, 210, 256], radius=6, fill=wood)
    d.rounded_rectangle([60, 222, 190, 238], radius=5, fill=(150, 96, 52))
    hx, hy = 70, 110
    d.polygon([(hx + 40, hy + 52), (hx + 52, hy + 40), (hx + 150, hy + 128), (hx + 138, hy + 140)], fill=(150, 96, 52))
    d.polygon([(hx - 6, hy + 34), (hx + 34, hy - 6), (hx + 86, hy + 46), (hx + 46, hy + 86)], fill=wood)
    d.polygon([(hx + 4, hy + 34), (hx + 34, hy + 4), (hx + 40, hy + 10), (hx + 10, hy + 40)], fill=(170, 112, 62))
    # stamp
    d.rounded_rectangle([30, 276, 222, 316], radius=8, outline=ever, width=3)
    d.text((126, 282), "$4M FINE", font=font(FONT_B, 13), fill=ever, anchor="ma")
    d.text((126, 298), "SET ASIDE", font=font(FONT_B, 12), fill=ever, anchor="ma")
    # right: figures from Coinbase's motion
    d.rounded_rectangle([246, 84, 622, 262], radius=16, fill=(255, 253, 246), outline=(214, 204, 176), width=2)
    d.text((262, 96), "COINBASE STAKING IN WASHINGTON (PER ITS FILING)", font=font(FONT_B, 9), fill=mute)
    tiles = [("158,549", "users"), ("~$346M", "staked"), ("~$64.7M", "rewards")]
    for i, (big, small) in enumerate(tiles):
        x = 262 + i * 120
        d.rounded_rectangle([x, 118, x + 108, 190], radius=12, fill=(232, 244, 236))
        d.text((x + 54, 132), big, font=font(FONT_B, 17), fill=deep, anchor="ma")
        d.text((x + 54, 160), small, font=font(FONT_R, 12), fill=mute, anchor="ma")
    d.text((262, 206), "Judge: state law reads with federal rules;", font=font(FONT_R, 11), fill=ink)
    d.text((262, 222), "SEC guidance covers protocol staking.", font=font(FONT_R, 11), fill=ink)
    d.text((262, 240), "No user lost assets through the service.", font=font(FONT_R, 11), fill=mute)
    d.rounded_rectangle([246, 274, 622, 312], radius=10, fill=deep)
    d.text((434, 285), "Not final: 20 days to seek review", font=font(FONT_B, 14), fill=(236, 253, 245), anchor="ma")
    d.text((18, 330), "Source: The Block, Unchained, Dec. 11, 2026. Logo: Wikimedia Commons, identification only. Drawing by PlainBTC", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Coinbase_Icon.png", "license": "Logo (identification only)", "url": "https://commons.wikimedia.org/wiki/File:Coinbase_Icon.png", "credit": "Coinbase"},
        {"file": "Federal Staking Rule Sinks Washington's $4 Million Case Against Coinbase, Dec. 11, 2026", "license": "Facts cited", "url": "https://unchainedcrypto.com/federal-staking-rule-sinks-washingtons-4-million-case-against-coinbase/", "credit": "Unchained"},
    ], "note": "Editorial drawing by PlainBTC; figures are Coinbase's own, from its Sept. 25, 2026 motion. Trademarks belong to their owners."}


def thumb_baltimore_kiosk_lawsuit():
    """Warning-red board: drawn crypto kiosk (no brand marks) and a ring chart of the 45% figure from the City of
    Baltimore's Dec. 10, 2026 press release, plus the three safeguards the city says the firms could have used."""
    base = gradient_bg(top=(64, 14, 20), bottom=(20, 8, 12))
    d = Draw(base)
    ink, mute, amber, red, pale = (255, 255, 255), (230, 190, 190), (251, 191, 36), (239, 68, 68), (254, 226, 226)
    d.text((18, 20), "BALTIMORE CITY LAWSUIT \u00b7 DEC. 10, 2026", font=font(FONT_B, 11), fill=amber)
    d.text((18, 38), "Crypto kiosk cash and fraud", font=font(FONT_B, 19), fill=ink)
    # drawn kiosk
    d.rounded_rectangle([34, 84, 170, 312], radius=14, fill=(55, 65, 81), outline=(148, 163, 184), width=2)
    d.rounded_rectangle([48, 98, 156, 170], radius=8, fill=(14, 22, 38))
    d.text((102, 116), "BTC", font=font(FONT_B, 24), fill=(247, 147, 26), anchor="ma")
    d.text((102, 154), "SEND CRYPTO", font=font(FONT_B, 8), fill=(148, 163, 184), anchor="ma")
    d.rounded_rectangle([60, 188, 144, 200], radius=4, fill=(17, 24, 39))
    d.text((102, 206), "insert cash", font=font(FONT_R, 9), fill=(203, 213, 225), anchor="ma")
    for r in range(3):
        for c in range(3):
            d.rounded_rectangle([66 + c * 26, 226 + r * 20, 88 + c * 26, 240 + r * 20], radius=3, fill=(100, 116, 139))
    d.rounded_rectangle([34, 312, 170, 322], radius=3, fill=(30, 41, 59))
    # phone with scammer call
    d.rounded_rectangle([182, 96, 226, 170], radius=8, fill=(30, 41, 59), outline=amber, width=2)
    d.text((204, 112), "\u260e", font=font(FONT_B, 18), fill=amber, anchor="ma")
    d.text((204, 140), "stay on", font=font(FONT_R, 8), fill=pale, anchor="ma")
    d.text((204, 152), "the line", font=font(FONT_R, 8), fill=pale, anchor="ma")
    # ring chart 45%
    cx, cy, r0 = 330, 190, 74
    d.ellipse([cx - r0, cy - r0, cx + r0, cy + r0], fill=(90, 40, 46))
    d.pieslice([cx - r0, cy - r0, cx + r0, cy + r0], start=-90, end=-90 + 360 * 0.45, fill=red)
    d.ellipse([cx - 48, cy - 48, cx + 48, cy + 48], fill=(40, 10, 16))
    d.text((cx, cy - 22), "45%", font=font(FONT_B, 28), fill=ink, anchor="ma")
    d.text((cx, cy + 12), "at least", font=font(FONT_R, 10), fill=pale, anchor="ma")
    d.text((cx, 276), "of cash put into Bitstop-branded", font=font(FONT_R, 10), fill=pale, anchor="ma")
    d.text((cx, 290), "kiosks over 2 years, city alleges", font=font(FONT_R, 10), fill=pale, anchor="ma")
    # safeguards
    d.text((432, 92), "COULD HAVE, PER THE CITY:", font=font(FONT_B, 10), fill=amber)
    for i, txt in enumerate(["Delay transfers", "Human check first", "Block reused wallets"]):
        y = 116 + i * 52
        d.rounded_rectangle([432, y, 622, y + 40], radius=10, fill=(255, 255, 255))
        d.ellipse([444, y + 11, 462, y + 29], fill=(22, 163, 74))
        d.text((453, y + 12), "\u2713", font=font(FONT_B, 12), fill=(255, 255, 255), anchor="ma")
        d.text((468, y + 13), txt, font=font(FONT_B, 12), fill=(31, 41, 55))
    d.text((432, 276), "Seeks penalties, a court", font=font(FONT_R, 10), fill=pale)
    d.text((432, 290), "order and a jury trial", font=font(FONT_R, 10), fill=pale)
    d.text((18, 334), "Source: City of Baltimore press release, Dec. 10, 2026. Allegations not tested in court. Drawing by PlainBTC", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Baltimore City Sues Bitstop and Express BTM for Profiting from Cryptocurrency Kiosk Scams, Dec. 10, 2026", "license": "Public record", "url": "https://www.baltimorecity.gov/mayor/news-media/press-releases/2026-12-10-baltimore-city-sues-bitstop-and-express-btm-for-profiting-from-cryptocurrency-kiosk-scams", "credit": "City of Baltimore"},
    ], "note": "Editorial drawing by PlainBTC (generic kiosk, no brand marks). 45% is the city's allegation."}


def thumb_btc48_streak_rebound():
    """Deep teal 'can the streak end?' board: Kraken XBT/USD hourly closes Dec. 11 00:00 UTC to Dec. 12 14:00 UTC
    (frozen JSON tools/data/kraken-XBTUSD-1h-dec10-dec12-2026.json) with Friday's $45,623.80 low and the week's
    $46,385.80 open; nine red week blocks + an orange current-week block (Kraken daily candles, frozen); tile with
    CoinDesk's $46,492 green-week line (CoinDesk, Dec. 12, 2026). No logos."""
    rows = json.loads((ROOT / "tools" / "data" / "kraken-XBTUSD-1h-dec10-dec12-2026.json").read_text())["result"]["XXBTZUSD"]
    t0 = datetime(2026, 12, 11, 0, 0, tzinfo=timezone.utc).timestamp()
    rows = [(int(r[0]), float(r[2]), float(r[3]), float(r[4])) for r in rows if int(r[0]) >= t0]
    base = gradient_bg(top=(8, 47, 56), bottom=(5, 18, 24))
    d = Draw(base)
    ink, mute, teal, red, orange = (236, 254, 255), (153, 199, 205), (45, 212, 191), (239, 68, 68), (247, 147, 26)
    d.text((22, 18), "BITCOIN ON KRAKEN, HOURLY \u00b7 DEC. 11 TO 12, 2026", font=font(FONT_B, 11), fill=teal)
    d.text((22, 36), "Back near $48,000", font=font(FONT_B, 22), fill=ink)
    # chart panel
    x0, x1, y0, y1 = 34, 400, 92, 292
    d.rounded_rectangle([18, 74, 414, 306], radius=14, fill=(6, 30, 38), outline=(30, 90, 100), width=1)
    lo_v, hi_v = 45300, 48400
    def Y(v): return y1 - (v - lo_v) / (hi_v - lo_v) * (y1 - y0)
    pts = [(x0 + (x1 - x0) * i / (len(rows) - 1), Y(c)) for i, (_, _, _, c) in enumerate(rows)]
    wy = Y(46385.8)
    for xx in range(int(x0), int(x1), 10):
        d.line([(xx, wy), (xx + 5, wy)], fill=(148, 163, 184), width=1)
    d.text((x1 - 148, wy + 5), "this week's open $46,386", font=font(FONT_R, 10), fill=mute)
    d.line(pts, fill=teal, width=3)
    li = min(range(len(rows)), key=lambda i: rows[i][2])
    lx = pts[li][0]; ly = Y(rows[li][2])
    d.ellipse([lx - 5, ly - 5, lx + 5, ly + 5], fill=red)
    d.text((lx - 60, ly + 4), "Fri. low $45,624", font=font(FONT_B, 11), fill=(254, 202, 202))
    ex, ey = pts[-1]
    d.ellipse([ex - 5, ey - 5, ex + 5, ey + 5], fill=orange)
    d.text((ex - 70, ey - 22), "$47,925", font=font(FONT_B, 14), fill=ink)
    # right: week blocks
    d.text((432, 22), "WEEKLY RESULTS", font=font(FONT_B, 11), fill=teal)
    for i in range(10):
        cx = 432 + (i % 5) * 38; cy = 42 + (i // 5) * 40
        col = red if i < 9 else orange
        d.rounded_rectangle([cx, cy, cx + 30, cy + 32], radius=6, fill=col)
        d.text((cx + 15, cy + 16), "\u2212" if i < 9 else "+", font=font(FONT_B, 18), fill=(255, 255, 255), anchor="mm")
    d.text((432, 128), "9 down weeks, then this one", font=font(FONT_R, 11), fill=mute)
    d.rounded_rectangle([428, 152, 622, 232], radius=12, fill=(255, 255, 255))
    d.text((442, 162), "GREEN WEEK IF SUNDAY", font=font(FONT_B, 10), fill=(8, 47, 56))
    d.text((442, 176), "CLOSE IS ABOVE", font=font(FONT_B, 10), fill=(8, 47, 56))
    d.text((442, 194), "$46,492", font=font(FONT_B, 26), fill=(194, 65, 12))
    d.rounded_rectangle([428, 242, 622, 306], radius=12, fill=(6, 30, 38), outline=(127, 29, 29), width=2)
    d.text((442, 252), "SPOT ETFs, FRIDAY", font=font(FONT_B, 10), fill=(252, 165, 165))
    d.text((442, 268), "\u2212$197.2M", font=font(FONT_B, 22), fill=ink)
    d.text((20, 330), "Sources: Kraken XBT/USD hourly and daily candles (read Dec. 12, 2026, 14:06 UTC); CoinDesk, Dec. 12, 2026; Farside Investors", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Kraken XBT/USD hourly OHLC, Dec. 10-12, 2026 (tools/data/kraken-XBTUSD-1h-dec10-dec12-2026.json)", "license": "Public market data", "url": "https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=60", "credit": "Kraken"},
        {"file": "Kraken XBT/USD daily OHLC, Sept. 28 to Dec. 12, 2026", "license": "Public market data", "url": "https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1440", "credit": "Kraken"},
        {"file": "CoinDesk: Bitcoin rebounds toward $48,000 as it closes in on snapping nine-week slide", "license": "Facts cited", "url": "https://www.coindesk.com/markets/2026/12/12/bitcoin-rebounds-toward-usd48-000-as-it-closes-in-on-snapping-nine-week-slide", "credit": "CoinDesk"},
        {"file": "Farside Investors: Bitcoin ETF Flow", "license": "Facts cited", "url": "https://farside.co.uk/btc/", "credit": "Farside Investors"},
    ], "note": "Editorial chart from public market data; no logos."}


def thumb_td_cowen_forecast_cut():
    """Warm paper 'forecast cut' board: TD Cowen end-2027 bitcoin forecast $159,159 -> $104,038 (-34.6%), ether
    $3,163 -> $2,579 (-18.5%), Strategy 12-month target $260 -> $180 (The Block / Bitcoin Magazine, Dec. 11, 2026).
    No logos."""
    base = gradient_bg(top=(253, 246, 232), bottom=(243, 230, 204))
    d = Draw(base)
    ink, mute, green, red, orange, grey = (28, 25, 23), (87, 83, 78), (21, 128, 61), (185, 28, 28), (247, 147, 26), (168, 162, 158)
    d.rounded_rectangle([18, 16, 236, 46], radius=8, fill=(20, 83, 45))
    d.text((30, 23), "BANK FORECAST \u00b7 DEC. 11", font=font(FONT_B, 12), fill=(220, 252, 231))
    d.text((22, 58), "TD Cowen: bitcoin at the end of 2027", font=font(FONT_B, 17), fill=ink)
    # two big bars
    yb, sc = 300, 190 / 160000
    d.rounded_rectangle([40, yb - 159159 * sc, 140, yb], radius=8, fill=grey)
    d.rounded_rectangle([170, yb - 104038 * sc, 270, yb], radius=8, fill=orange)
    d.text((90, yb - 159159 * sc - 16), "$159,159", font=font(FONT_B, 15), fill=mute, anchor="mm")
    d.text((220, yb - 104038 * sc - 16), "$104,038", font=font(FONT_B, 17), fill=ink, anchor="mm")
    d.text((90, yb + 14), "before", font=font(FONT_B, 12), fill=mute, anchor="mm")
    d.text((220, yb + 14), "now", font=font(FONT_B, 12), fill=ink, anchor="mm")
    d.rectangle([28, yb, 290, yb + 2], fill=(120, 113, 108))
    # stamp
    d.ellipse([272, 96, 372, 196], outline=red, width=4)
    d.text((322, 138), "\u221234.6%", font=font(FONT_B, 19), fill=red, anchor="mm")
    d.text((322, 162), "cut", font=font(FONT_B, 12), fill=red, anchor="mm")
    # right tiles
    d.rounded_rectangle([392, 70, 622, 164], radius=12, fill=(255, 255, 255), outline=(214, 200, 170), width=2)
    d.text((406, 80), "ETHER, END OF 2027", font=font(FONT_B, 10), fill=mute)
    d.text((406, 98), "$3,163 \u2192 $2,579", font=font(FONT_B, 19), fill=ink)
    d.text((406, 132), "\u221218.5%", font=font(FONT_B, 16), fill=red)
    d.rounded_rectangle([392, 176, 622, 270], radius=12, fill=(255, 255, 255), outline=(214, 200, 170), width=2)
    d.text((406, 186), "STRATEGY (MSTR) TARGET", font=font(FONT_B, 10), fill=mute)
    d.text((406, 204), "$260 \u2192 $180", font=font(FONT_B, 19), fill=ink)
    d.text((406, 238), "Buy rating kept", font=font(FONT_R, 12), fill=green)
    d.text((392, 284), "Recovery tied to quantum-safe", font=font(FONT_R, 11), fill=mute)
    d.text((392, 300), "progress: fixes 2027, migration 2028", font=font(FONT_R, 11), fill=mute)
    d.text((20, 330), "Source: TD Cowen research note (Lance Vitanza), Dec. 11, 2026, via The Block and Bitcoin Magazine", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "The Block: TD Cowen cuts year-end 2027 bitcoin forecast to $104,000", "license": "Facts cited", "url": "https://www.theblock.co/news/markets/2026-12-11-td-cowen-cuts-year-end-2027-bitcoin-forecast-to-104000-lowers-crypto-treasury-stock-targets-after-quantum-selloff-454733", "credit": "The Block"},
        {"file": "Bitcoin Magazine: TD Cowen Cuts 2027 Bitcoin Target to $104,000", "license": "Facts cited", "url": "https://bitcoinmagazine.com/news/td-cowen-cuts-2027-bitcoin-target", "credit": "Bitcoin Magazine"},
    ], "note": "Editorial graphic with figures from the cited reports; no logos."}



def thumb_hylo_exploit_board():
    """Dark violet 'two prices, 12 seconds' board for the Hylo exploit (Dec. 11, 2026): hyloSOL live rate pushed from
    ~1.09 to ~1.23 SOL while the stored rate stayed (~13% gap), 11 flash loan txs in 12 s, 9.86M hyUSD burned,
    attacker net ~$5.19M, hyUSD lowest trade ~$0.31 (Hylo report via The Block; Bitquery). Solana logomark only to
    identify the chain (assets/img/coins/sol.png, @web3icons/core, MIT)."""
    base = gradient_bg(top=(40, 16, 72), bottom=(10, 6, 24))
    d = Draw(base)
    ink, mute, violet, red, orange, green = (245, 243, 255), (196, 181, 253), (167, 139, 250), (248, 113, 113), (247, 147, 26), (52, 211, 153)
    sol = Image.open(ROOT / "assets" / "img" / "coins" / "sol.png").convert("RGBA")
    paste_contain(base, sol, (16, 12, 44, 44), pad=4)
    d = Draw(base)
    d.text((64, 18), "SOLANA DEFI EXPLOIT \u00b7 DEC. 11, 2026", font=font(FONT_B, 11), fill=violet)
    d.text((64, 34), "Hylo drained in 12 seconds", font=font(FONT_B, 20), fill=ink)
    # stopwatch
    cx, cy, r = 104, 176, 64
    d.rounded_rectangle([cx - 10, cy - r - 18, cx + 10, cy - r - 4], radius=3, fill=mute)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(24, 12, 48), outline=violet, width=4)
    d.pieslice([cx - r + 8, cy - r + 8, cx + r - 8, cy + r - 8], start=-90, end=-90 + 72, fill=red)
    d.ellipse([cx - 40, cy - 40, cx + 40, cy + 40], fill=(24, 12, 48))
    d.text((cx, cy - 18), "12s", font=font(FONT_B, 28), fill=ink, anchor="ma")
    d.text((cx, cy + 62 + 12), "11 flash loan", font=font(FONT_B, 11), fill=mute, anchor="ma")
    d.text((cx, cy + 62 + 26), "transactions", font=font(FONT_B, 11), fill=mute, anchor="ma")
    # two rates
    d.text((206, 88), "hyloSOL PRICE, SOL PER TOKEN", font=font(FONT_B, 10), fill=violet)
    yb, sc = 290, 150 / 1.3
    for i, (lab, v, col) in enumerate([("stored rate", 1.09, (100, 116, 139)), ("live rate", 1.23, orange)]):
        x = 214 + i * 86
        d.rounded_rectangle([x, yb - v * sc, x + 62, yb], radius=6, fill=col)
        d.text((x + 31, yb - v * sc - 18), f"~{v:.2f}", font=font(FONT_B, 13), fill=ink, anchor="ma")
        d.text((x + 31, yb + 6), lab, font=font(FONT_R, 10), fill=mute, anchor="ma")
    d.rectangle([206, yb, 378, yb + 2], fill=(120, 100, 160))
    d.text((292, 116), "~13% gap", font=font(FONT_B, 13), fill=red, anchor="ma")
    # tiles
    tiles = [("BURNED FROM EARN POOL", "9.86M hyUSD", ink), ("ATTACKER KEPT (EST.)", "~$5.19M", red), ("hyUSD LOWEST TRADE", "~$0.31", orange)]
    for i, (k, v, col) in enumerate(tiles):
        y = 82 + i * 76
        d.rounded_rectangle([404, y, 622, y + 64], radius=12, fill=(24, 12, 48), outline=(91, 64, 150), width=2)
        d.text((418, y + 10), k, font=font(FONT_B, 10), fill=mute)
        d.text((418, y + 28), v, font=font(FONT_B, 22), fill=col)
    d.text((20, 330), "Sources: Hylo preliminary incident report via The Block, Dec. 12, 2026; Bitquery on-chain data. Solana mark: @web3icons/core (MIT)", font=font(FONT_R, 9), fill=(150, 140, 190))
    return base, {"kind": "composite", "sources": [
        {"file": "The Block: 'gg no re': Hacker nets $5.2 million from Solana protocol Hylo in 12 seconds", "license": "Facts cited", "url": "https://www.theblock.co/news/defi/2026-12-12-gg-no-re-hacker-nets-5-2-million-from-solana-protocol-hylo-in-12-seconds-455033", "credit": "The Block"},
        {"file": "Bitquery: Hylo's users lost 9.86 million hyUSD in 12 seconds", "license": "Facts cited", "url": "https://bitquery.io/investigations/hylo-exploit-solana-stablecoin", "credit": "Bitquery"},
        {"file": "Solana logomark (assets/img/coins/sol.png)", "license": "MIT (@web3icons/core); trademark of its project, used only to identify the chain", "url": "https://github.com/0xa3k5/web3icons", "credit": "@web3icons/core"},
    ], "note": "Editorial graphic with figures from the cited reports; Solana mark only identifies the chain."}


def thumb_goldman_btc_income_withdrawn():
    """Paper 'filing withdrawn' board: Goldman Sachs ETF Trust Form AW (Dec. 10, 2026) withdrawing the Bitcoin Premium
    Income ETF; effective date pushed Jun 28 -> Jul 10 -> Jul 24 -> Aug 21 -> Sep 18 -> Oct 16 -> Nov 13 -> Dec 11;
    no shares sold; NEOS BTCI $802.7M net assets Dec. 10 (Bitcoin Magazine, Dec. 11, 2026). No logos."""
    base = gradient_bg(top=(236, 240, 247), bottom=(214, 222, 235))
    d = Draw(base)
    ink, mute, navy, red, orange = (15, 23, 42), (71, 85, 105), (30, 58, 110), (190, 18, 60), (247, 147, 26)
    # document
    d.rounded_rectangle([26, 22, 262, 318], radius=8, fill=(255, 255, 255), outline=(180, 190, 205), width=2)
    d.text((44, 38), "FORM AW", font=font(FONT_B, 18), fill=navy)
    d.text((44, 62), "Goldman Sachs ETF Trust", font=font(FONT_B, 11), fill=ink)
    d.text((44, 78), "Dated Dec. 10, 2026", font=font(FONT_R, 10), fill=mute)
    for i in range(8):
        y = 104 + i * 15
        d.rounded_rectangle([44, y, 44 + (190 if i % 3 else 150), y + 6], radius=3, fill=(226, 232, 240))
    d.text((44, 232), "\u201cno plans to proceed", font=font(FONT_B, 12), fill=ink)
    d.text((44, 248), "with the offering\u201d", font=font(FONT_B, 12), fill=ink)
    d.text((44, 274), "Bitcoin Premium Income ETF", font=font(FONT_R, 10), fill=mute)
    # stamp
    stamp = Image.new("RGBA", sz((210, 60)), (0, 0, 0, 0))
    sd = Draw(stamp)
    sd.rounded_rectangle([3, 3, 207, 57], radius=8, outline=red + (230,), width=4)
    sd.text((105, 30), "WITHDRAWN", font=font(FONT_B, 26), fill=red + (230,), anchor="mm")
    stamp = stamp.rotate(14, expand=True, resample=Image.Resampling.BICUBIC)
    rgba = base.convert("RGBA"); rgba.paste(stamp, sz((50, 128)), stamp); base.paste(rgba.convert("RGB"))
    d = Draw(base)
    # date trail
    d.text((292, 26), "PLANNED START DATE, PUSHED 7 TIMES", font=font(FONT_B, 10), fill=navy)
    dates = ["Jun 28", "Jul 10", "Jul 24", "Aug 21", "Sep 18", "Oct 16", "Nov 13", "Dec 11"]
    for i, t in enumerate(dates):
        c, r = i % 4, i // 4
        x, y = 292 + c * 82, 46 + r * 50
        d.rounded_rectangle([x, y, x + 72, y + 38], radius=8, fill=(255, 255, 255), outline=(180, 190, 205), width=1)
        d.text((x + 36, y + 19), t, font=font(FONT_B, 13), fill=ink if i < 7 else red, anchor="mm")
        d.line([(x + 8, y + 30), (x + 64, y + 8)], fill=red, width=2)
    d.rounded_rectangle([292, 160, 452, 236], radius=12, fill=navy)
    d.text((306, 172), "SHARES SOLD", font=font(FONT_B, 10), fill=(191, 219, 254))
    d.text((306, 190), "0", font=font(FONT_B, 30), fill=(255, 255, 255))
    d.rounded_rectangle([462, 160, 622, 236], radius=12, fill=(255, 255, 255), outline=orange, width=2)
    d.text((476, 172), "NEOS BTCI, NOW", font=font(FONT_B, 10), fill=mute)
    d.text((476, 186), "GOLDMAN'S", font=font(FONT_B, 10), fill=mute)
    d.text((476, 202), "$802.7M", font=font(FONT_B, 22), fill=ink)
    d.text((292, 252), "Filed April 14; withdrawn one day", font=font(FONT_R, 12), fill=mute)
    d.text((292, 270), "before the Dec. 11 date", font=font(FONT_R, 12), fill=mute)
    d.text((292, 296), "BTCI net assets as of Dec. 10, 2026", font=font(FONT_R, 10), fill=mute)
    d.text((20, 328), "Source: SEC Form AW (Dec. 10, 2026) and NEOS fund data, via Bitcoin Magazine, Dec. 11, 2026. Drawing by PlainBTC", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bitcoin Magazine: Goldman Sachs Withdraws Planned Bitcoin Premium Income ETF Before Launch", "license": "Facts cited", "url": "https://bitcoinmagazine.com/news/goldman-sachs-gs-withdraws-planned-bitcoin", "credit": "Bitcoin Magazine"},
        {"file": "The Block: Goldman Sachs drops plans for Bitcoin Premium Income ETF after NEOS acquisition", "license": "Facts cited", "url": "https://www.theblock.co/news/markets/2026-12-11-goldman-sachs-drops-plans-bitcoin-premium-income-etf-after-neos-acquisition-454762", "credit": "The Block"},
    ], "note": "Editorial drawing by PlainBTC (generic document, no logos)."}


def thumb_ruffing_secp256k1_board():
    """Deep teal 'one machine, many locks' board for Tim Ruffing's Delving Bitcoin post (Dec. 12, 2026): a plot of
    secp256k1's equation y^2 = x^3 + 7 (drawn over the real numbers for illustration), one key-machine and a row of
    identical padlocks (his lock analogy), and the facts: Ruffing says leaving secp256k1 must be top priority; the
    Dec. 7 SHRINCS + P-521 design; BIP drafts targeted for 2027, activation 2028 at the earliest (Crypto Briefing)."""
    base = gradient_bg(top=(6, 48, 56), bottom=(4, 14, 22))
    d = Draw(base)
    ink, mute, teal, orange, red = (236, 254, 255), (153, 210, 220), (45, 212, 191), (247, 147, 26), (248, 113, 113)
    d.text((20, 16), "BITCOIN SECURITY \u00b7 DELVING BITCOIN \u00b7 DEC. 12, 2026", font=font(FONT_B, 11), fill=teal)
    d.text((20, 32), "\u201cMove off secp256k1 quickly\u201d", font=font(FONT_B, 22), fill=ink)
    # curve panel
    x0, y0, pw, ph = 20, 76, 250, 226
    d.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], radius=12, fill=(3, 24, 32), outline=(20, 90, 100), width=2)
    cx, cy = x0 + 92, y0 + ph / 2
    d.line([(x0 + 10, cy), (x0 + pw - 10, cy)], fill=(40, 90, 100), width=1)
    d.line([(cx, y0 + 26), (cx, y0 + ph - 10)], fill=(40, 90, 100), width=1)
    sx, sy = 30, 15
    xr = -(7 ** (1 / 3))
    xs = list(np.linspace(xr, 4.4, 220))
    up = [(cx + x * sx, cy - (max(x ** 3 + 7, 0) ** 0.5) * sy) for x in xs]
    lo = [(cx + x * sx, cy + (max(x ** 3 + 7, 0) ** 0.5) * sy) for x in xs]
    pts = [(a, b) for a, b in list(reversed(up)) + lo if y0 + 24 <= b <= y0 + ph - 6]
    d.line(pts, fill=orange, width=3)
    d.text((x0 + 12, y0 + 8), "secp256k1:  y\u00b2 = x\u00b3 + 7", font=font(FONT_B, 13), fill=ink)
    d.text((x0 + 12, y0 + ph - 20), "Bitcoin's curve (ECDSA + Schnorr)", font=font(FONT_R, 10), fill=mute)
    # one machine, many locks
    mx, my = 290, 82
    d.text((mx, my), "ONE COSTLY MACHINE, MANY SAME LOCKS", font=font(FONT_B, 10), fill=teal)
    d.rounded_rectangle([mx, my + 20, mx + 78, my + 82], radius=8, fill=(20, 70, 80), outline=teal, width=2)
    for i in range(3):
        d.ellipse([mx + 10 + i * 22, my + 32, mx + 26 + i * 22, my + 48], outline=ink, width=2)
    d.text((mx + 39, my + 58), "$$$ once", font=font(FONT_B, 11), fill=orange, anchor="ma")
    d.line([(mx + 84, my + 51), (mx + 112, my + 51)], fill=mute, width=3)
    d.polygon([(mx + 112, my + 45), (mx + 122, my + 51), (mx + 112, my + 57)], fill=mute)
    for i in range(6):
        lx = mx + 132 + i * 34
        d.arc([lx + 4, my + 26, lx + 22, my + 50], start=180, end=360, fill=ink if i else red, width=3)
        d.rounded_rectangle([lx, my + 38, lx + 26, my + 66], radius=4, fill=(236, 254, 255) if i else red)
        d.ellipse([lx + 10, my + 47, lx + 16, my + 53], fill=(4, 14, 22))
    d.text((mx + 132, my + 72), "each key cheap after that (worst case)", font=font(FONT_R, 10), fill=mute)
    # tiles
    tiles = [("USED TODAY", "secp256k1", ink), ("DEC. 7 DESIGN", "SHRINCS+P-521", teal), ("BIP DRAFTS", "2027", orange)]
    for i, (k, v, col) in enumerate(tiles):
        x = 290 + i * 114
        d.rounded_rectangle([x, 196, x + 106, 262], radius=10, fill=(3, 24, 32), outline=(20, 90, 100), width=2)
        d.text((x + 8, 206), k, font=font(FONT_B, 8), fill=mute)
        d.text((x + 8, 226), v, font=font(FONT_B, 13 if len(v) < 12 else 10), fill=col)
    d.text((290, 276), "No public break of secp256k1 has been shown.", font=font(FONT_R, 11), fill=mute)
    d.text((290, 292), "Nothing changes for holders today.", font=font(FONT_R, 11), fill=mute)
    d.text((20, 334), "Sources: Tim Ruffing, Delving Bitcoin, Dec. 12, 2026; The Block; Crypto Briefing. Curve drawn for illustration", font=font(FONT_R, 9), fill=(120, 170, 180))
    return base, {"kind": "composite", "sources": [
        {"file": "Delving Bitcoin: Why Bitcoin needs to move off secp256k1 quickly", "license": "Facts and quote cited", "url": "https://delvingbitcoin.org/t/why-bitcoin-needs-to-move-off-secp256k1-quickly/3588", "credit": "Tim Ruffing / Delving Bitcoin"},
        {"file": "Crypto Briefing: Bitcoin developer Tim Ruffing says moving off secp256k1 should be a priority", "license": "Facts cited", "url": "https://cryptobriefing.com/tim-ruffing-bitcoin-secp256k1-migration-priority/", "credit": "Crypto Briefing"},
    ], "note": "Editorial drawing by PlainBTC (curve plot of the public secp256k1 equation, generic locks; no logos)."}


def thumb_malformed_taproot_23btc():
    """Dark slate 'open lock' board for the 23.21721198 BTC lost to five version-1 outputs with 20-byte programs
    (sent Dec. 10, block 979,548; swept by a miner Dec. 12, block 979,794, zero fee), all from mempool.space.
    Real malformed address shown (public on-chain data); bitcoin mark assets/img/coins/btc.png identifies the coin."""
    base = gradient_bg(top=(30, 30, 46), bottom=(10, 10, 16))
    d = Draw(base)
    ink, mute, orange, red, green = (241, 245, 249), (161, 161, 190), (247, 147, 26), (248, 113, 113), (74, 222, 128)
    btc = Image.open(ROOT / "assets" / "img" / "coins" / "btc.png").convert("RGBA")
    paste_contain(base, btc, (16, 12, 44, 44), pad=4)
    d = Draw(base)
    d.text((64, 16), "ON-CHAIN \u00b7 DEC. 10-12, 2026", font=font(FONT_B, 11), fill=orange)
    d.text((64, 32), "A 20-byte mistake", font=font(FONT_B, 20), fill=ink)
    # open padlock
    lx, ly = 40, 120
    d.arc([lx + 18, ly - 46, lx + 82, ly + 18], start=180, end=320, fill=mute, width=9)
    d.rounded_rectangle([lx, ly, lx + 100, ly + 84], radius=10, fill=red)
    d.ellipse([lx + 42, ly + 28, lx + 58, ly + 44], fill=(30, 30, 46))
    d.rectangle([lx + 47, ly + 40, lx + 53, ly + 60], fill=(30, 30, 46))
    d.text((lx + 50, ly + 98), "NO LOCK", font=font(FONT_B, 14), fill=red, anchor="ma")
    d.text((lx + 50, ly + 118), "anyone could spend", font=font(FONT_R, 10), fill=mute, anchor="ma")
    # address bars
    ax = 170
    d.text((ax, 80), "REAL TAPROOT ADDRESS: 62 CHARACTERS, 32-BYTE PROGRAM", font=font(FONT_B, 9), fill=green)
    d.rounded_rectangle([ax, 94, ax + 450, 112], radius=5, fill=(22, 60, 40), outline=green, width=1)
    d.text((ax + 8, 97), "bc1p" + "\u00b7" * 58, font=font(FONT_R, 10), fill=(180, 240, 200))
    d.text((ax, 124), "USED HERE: 42 CHARACTERS, 20-BYTE PROGRAM", font=font(FONT_B, 9), fill=red)
    d.rounded_rectangle([ax, 138, ax + 305, 156], radius=5, fill=(70, 24, 30), outline=red, width=1)
    d.text((ax + 8, 141), "bc1prhrpyykhxswnn6dc3rjg7mk0t0gms0e7fknprp", font=font(FONT_R, 10), fill=(254, 202, 202))
    d.text((ax + 312, 141), "\u2190 1 of 5", font=font(FONT_B, 10), fill=mute)
    # tiles
    tiles = [("SENT DEC. 10", "23.2 BTC", ink), ("VALUE THEN", "~$1.1M", orange), ("MINER CLAIM", "+45 hours", red), ("CLAIM FEE", "0", green)]
    for i, (k, v, col) in enumerate(tiles):
        x = 170 + i * 114
        d.rounded_rectangle([x, 186, x + 106, 252], radius=10, fill=(20, 20, 32), outline=(70, 70, 100), width=2)
        d.text((x + 8, 196), k, font=font(FONT_B, 9), fill=mute)
        d.text((x + 8, 216), v, font=font(FONT_B, 18 if len(v) < 9 else 15), fill=col)
    d.text((170, 268), "Block 979,548 (send) \u2192 block 979,794 (claim, otherwise empty)", font=font(FONT_R, 11), fill=mute)
    d.text((170, 286), "Wallet software unknown; transactions are final", font=font(FONT_R, 11), fill=mute)
    d.text((20, 334), "Source: mempool.space records; BIP 341. Value at ~$48,200/BTC (Kraken). BTC mark: Wikimedia Commons", font=font(FONT_R, 9), fill=(130, 130, 160))
    return base, {"kind": "composite", "sources": [
        {"file": "mempool.space transaction 1d5a541c870218acf841b8d396036005d8822ae969786a82719f4197e94aa55e", "license": "Public blockchain data", "url": "https://mempool.space/tx/1d5a541c870218acf841b8d396036005d8822ae969786a82719f4197e94aa55e", "credit": "mempool.space"},
        {"file": "mempool.space transaction 2a4e094a33d22b053dfa26478923b8afe75ddb856fa0a187f8f093b77a6a24c2", "license": "Public blockchain data", "url": "https://mempool.space/tx/2a4e094a33d22b053dfa26478923b8afe75ddb856fa0a187f8f093b77a6a24c2", "credit": "mempool.space"},
        {"file": "Bitcoin.svg (assets/img/coins/btc.png)", "license": "Public domain / CC0; trademark of its project, used only to identify the coin", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Wikimedia Commons"},
    ], "note": "Editorial graphic with on-chain figures; bitcoin mark only identifies the coin."}


def thumb_kdac_otc_brokerage():
    """Deep green 'two vaults, one desk' board for South Korea's FIU accepting KDAC's OTC brokerage filing (Dec. 13,
    2026): two custody-client vaults linked through a KDAC desk/bulletin board that never takes a side; an exchange-style
    order book crossed out; facts from ChosunBiz and Financial News (filed July 15; accepted Dec. 13; up to 5 years or
    50 million won for unregistered brokerage). Drawing only, no logos."""
    base = gradient_bg(top=(6, 52, 40), bottom=(3, 16, 14))
    d = Draw(base)
    ink, mute, mint, orange, red = (236, 253, 245), (167, 216, 196), (52, 211, 153), (247, 147, 26), (248, 113, 113)
    d.text((20, 16), "SOUTH KOREA \u00b7 FIU \u00b7 DEC. 13, 2026", font=font(FONT_B, 11), fill=mint)
    d.text((20, 32), "First crypto OTC brokerage", font=font(FONT_B, 22), fill=ink)
    # vaults
    def vault(x, y, label):
        d.rounded_rectangle([x, y, x + 96, y + 92], radius=10, fill=(10, 40, 34), outline=mint, width=2)
        d.ellipse([x + 30, y + 18, x + 66, y + 54], outline=ink, width=3)
        for a in range(4):
            import math
            ang = math.radians(a * 90 + 45)
            d.line([(x + 48, y + 36), (x + 48 + 14 * math.cos(ang), y + 36 + 14 * math.sin(ang))], fill=ink, width=2)
        d.text((x + 48, y + 64), label, font=font(FONT_B, 10), fill=mute, anchor="ma")
    vault(20, 86, "CLIENT A")
    vault(250, 86, "CLIENT B")
    # desk in the middle
    d.rounded_rectangle([134, 104, 230, 160], radius=8, fill=(20, 70, 56), outline=orange, width=2)
    d.text((182, 112), "KDAC", font=font(FONT_B, 16), fill=orange, anchor="ma")
    d.text((182, 134), "desk + board", font=font(FONT_R, 10), fill=ink, anchor="ma")
    d.line([(118, 132), (134, 132)], fill=mint, width=3)
    d.line([(230, 132), (250, 132)], fill=mint, width=3)
    d.text((182, 168), "connects, never trades", font=font(FONT_R, 10), fill=mute, anchor="ma")
    # crossed-out order book
    ox, oy = 372, 84
    d.rounded_rectangle([ox, oy, ox + 104, oy + 96], radius=8, fill=(12, 28, 26), outline=(60, 90, 84), width=1)
    d.text((ox + 52, oy - 14), "EXCHANGE ORDER BOOK", font=font(FONT_B, 9), fill=mute, anchor="ma")
    for i in range(4):
        d.rectangle([ox + 10, oy + 24 + i * 16, ox + 10 + 30 + i * 9, oy + 34 + i * 16], fill=(34, 120, 90))
        d.rectangle([ox + 94 - (30 + (3 - i) * 9), oy + 24 + i * 16, ox + 94, oy + 34 + i * 16], fill=(150, 60, 60))
    d.line([(ox + 4, oy + 4), (ox + 100, oy + 92)], fill=red, width=4)
    d.line([(ox + 100, oy + 4), (ox + 4, oy + 92)], fill=red, width=4)
    d.text((ox + 52, oy + 102), "no exchange-style matching", font=font(FONT_R, 9), fill=mute, anchor="ma")
    # tiles
    tiles = [("FILED", "July 15", ink), ("ACCEPTED", "Dec. 13", orange), ("CLIENTS", "Custody only", mint), ("UNREGISTERED", "Up to 5 yrs", red)]
    for i, (k, v, col) in enumerate(tiles):
        x = 20 + i * 152
        d.rounded_rectangle([x, 222, x + 142, 286], radius=10, fill=(8, 34, 28), outline=(30, 90, 74), width=2)
        d.text((x + 10, 232), k, font=font(FONT_B, 9), fill=mute)
        d.text((x + 10, 252), v, font=font(FONT_B, 17 if len(v) < 10 else 14), fill=col)
    d.text((20, 300), "KDAC: registered custodian since Dec. 2021. Fines up to 50 million won for unregistered brokerage.", font=font(FONT_R, 10), fill=mute)
    d.text((20, 334), "Sources: ChosunBiz; Financial News; Crypto Briefing, Dec. 13, 2026. Drawing by PlainBTC", font=font(FONT_R, 9), fill=(120, 170, 150))
    return base, {"kind": "composite", "sources": [
        {"file": "ChosunBiz: KDAC to broker over-the-counter digital asset trades", "license": "Facts cited", "url": "https://biz.chosun.com/en/en-finance/2026/12/13/QX7C36EJWNAKHJ5LSRGLISIF5Y/", "credit": "ChosunBiz"},
        {"file": "Financial News: FIU clears KDAC to broker over-the-counter crypto trades", "license": "Facts cited", "url": "https://en.fnnews.com/news/202612111700368412", "credit": "Financial News"},
    ], "note": "Editorial drawing by PlainBTC (generic vaults and order book; no logos)."}


def thumb_efg_solana_tokenized():
    """Light 'settlement rail' board for EFG Bank's first live tokenized trades on Solana (announced Dec. 13, 2026):
    SBI Digital Markets box -> two token chips (structured note, money market fund) on a Solana rail -> EFG's own
    Fireblocks wallet; EFG International AuM CHF 206.1B (Nov. 24, 2026 release). Solana mark assets/img/coins/sol.png
    (@web3icons/core, MIT) identifies the chain only."""
    base = gradient_bg(top=(250, 246, 238), bottom=(232, 226, 214))
    sol = Image.open(ROOT / "assets" / "img" / "coins" / "sol.png").convert("RGBA")
    d = Draw(base)
    ink, mute, purple, green, orange = (24, 24, 40), (90, 90, 110), (120, 60, 230), (16, 150, 110), (210, 110, 10)
    d.text((20, 16), "TOKENIZATION \u00b7 SWITZERLAND \u00b7 DEC. 13, 2026", font=font(FONT_B, 11), fill=purple)
    d.text((20, 32), "A private bank settles on Solana", font=font(FONT_B, 22), fill=ink)
    # boxes
    d.rounded_rectangle([20, 96, 160, 176], radius=12, fill=(255, 255, 255), outline=(180, 170, 200), width=2)
    d.text((90, 112), "SBI Digital", font=font(FONT_B, 13), fill=ink, anchor="ma")
    d.text((90, 130), "Markets", font=font(FONT_B, 13), fill=ink, anchor="ma")
    d.text((90, 152), "mints + sells", font=font(FONT_R, 10), fill=mute, anchor="ma")
    d.rounded_rectangle([480, 96, 620, 176], radius=12, fill=(255, 255, 255), outline=green, width=2)
    d.text((550, 112), "EFG Bank", font=font(FONT_B, 13), fill=ink, anchor="ma")
    d.text((550, 130), "own wallet", font=font(FONT_B, 13), fill=ink, anchor="ma")
    d.text((550, 152), "via Fireblocks", font=font(FONT_R, 10), fill=mute, anchor="ma")
    # rail
    d.rounded_rectangle([170, 160, 470, 172], radius=6, fill=(225, 210, 250))
    d.polygon([(462, 152), (478, 166), (462, 180)], fill=purple)
    paste_contain(base, sol, (304, 178, 32, 32), pad=1)
    d = Draw(base)
    d.text((320, 214), "Solana", font=font(FONT_B, 10), fill=purple, anchor="ma")
    # token chips
    for i, (t1, t2, col) in enumerate([("Structured", "note", orange), ("Money market", "fund", green)]):
        x = 196 + i * 140
        d.ellipse([x, 92, x + 26, 118], fill=col)
        d.text((x + 13, 98), "T", font=font(FONT_B, 13), fill=(255, 255, 255), anchor="ma")
        d.text((x + 32, 94), t1, font=font(FONT_B, 11), fill=ink)
        d.text((x + 32, 108), t2, font=font(FONT_R, 11), fill=mute)
        d.line([(x + 13, 120), (x + 13, 158)], fill=(200, 190, 220), width=2)
    # tiles
    tiles = [("GROUP AUM (OCT.)", "CHF 206.1B", ink), ("LIVE TRADES", "2", purple), ("TRADE VALUE", "Not disclosed", mute)]
    for i, (k, v, col) in enumerate(tiles):
        x = 20 + i * 204
        d.rounded_rectangle([x, 240, x + 192, 300], radius=10, fill=(255, 255, 255), outline=(210, 200, 185), width=2)
        d.text((x + 10, 250), k, font=font(FONT_B, 9), fill=mute)
        d.text((x + 10, 268), v, font=font(FONT_B, 18 if len(v) < 11 else 15), fill=col)
    d.text((20, 334), "Sources: Solana and Fireblocks via crypto.news, Dec. 13; EFG International, Nov. 24, 2026. SOL mark: @web3icons (MIT)", font=font(FONT_R, 9), fill=(110, 105, 120))
    return base, {"kind": "composite", "sources": [
        {"file": "crypto.news: Swiss banking giant EFG completes first live tokenized trades on Solana with SBI and Fireblocks", "license": "Facts cited", "url": "https://crypto.news/efg-bank-first-tokenized-trades-solana-sbi-fireblocks/", "credit": "crypto.news"},
        {"file": "EFG International 10M26 release", "license": "Facts cited", "url": "https://www.efginternational.com/ch/media/2026/efg-international-10M26-net-profit-around-CHF-300-million-and-CHF-9.2-billion-nna.html", "credit": "EFG International"},
        {"file": "Solana logomark (assets/img/coins/sol.png)", "license": "MIT (@web3icons/core); trademark of its project, used only to identify the chain", "url": "https://github.com/0xa3k5/web3icons", "credit": "@web3icons/core"},
    ], "note": "Editorial drawing by PlainBTC; Solana mark only identifies the chain."}


def thumb_casascius_634_btc():
    """Gold 'opened collectibles' board for 29 Casascius pieces first spent from on Dec. 12, 2026 (634 BTC face value,
    26 within 03:37-05:34 UTC, three 100 BTC bars, ten 25 BTC coins) and the remaining sealed count (16,906 of 27,834,
    33,203 BTC) per LearnBitcoin's count at block 979,882. Drawing only: generic coin and bar, no photos or logos."""
    import math
    base = gradient_bg(top=(46, 30, 10), bottom=(14, 10, 6))
    d = Draw(base)
    ink, mute, gold, dgold, orange = (255, 247, 230), (214, 196, 160), (236, 190, 80), (150, 110, 30), (247, 147, 26)
    d.text((20, 16), "BITCOIN \u00b7 COLLECTIBLES \u00b7 DEC. 12, 2026", font=font(FONT_B, 11), fill=gold)
    d.text((20, 32), "29 physical bitcoins opened", font=font(FONT_B, 22), fill=ink)
    # coin
    cx, cy, r = 110, 150, 62
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=gold, outline=dgold, width=4)
    d.ellipse([cx - r + 10, cy - r + 10, cx + r - 10, cy + r - 10], outline=dgold, width=2)
    d.text((cx, cy - 30), "25", font=font(FONT_B, 28), fill=(90, 60, 10), anchor="ma")
    d.text((cx, cy + 4), "BITCOINS", font=font(FONT_B, 11), fill=(90, 60, 10), anchor="ma")
    # peeled hologram (on the coin's side)
    hx, hy = cx + 36, cy + 34
    for i, col in enumerate([(120, 200, 255), (180, 140, 255), (120, 240, 200)]):
        d.ellipse([hx - 14 + i * 2, hy - 14 + i * 2, hx + 14 - i * 2, hy + 14 - i * 2], outline=col, width=2)
    d.polygon([(hx + 6, hy - 12), (hx + 26, hy - 22), (hx + 16, hy - 2)], fill=(200, 220, 255))
    d.text((cx, cy + r + 4), "hologram seal broken", font=font(FONT_R, 10), fill=mute, anchor="ma")
    # bar
    bx, by = 222, 104
    d.polygon([(bx, by + 18), (bx + 18, by), (bx + 168, by), (bx + 150, by + 18)], fill=(250, 214, 120))
    d.rectangle([bx, by + 18, bx + 150, by + 74], fill=gold, outline=dgold, width=3)
    d.polygon([(bx + 150, by + 18), (bx + 168, by), (bx + 168, by + 56), (bx + 150, by + 74)], fill=dgold)
    d.text((bx + 75, by + 30), "100 BTC", font=font(FONT_B, 20), fill=(90, 60, 10), anchor="ma")
    d.text((bx + 84, by + 84), "x3 bars opened", font=font(FONT_B, 11), fill=ink, anchor="ma")
    # 2-hour window clock
    kx, ky = 470, 142
    d.ellipse([kx - 40, ky - 40, kx + 40, ky + 40], outline=gold, width=3)
    for h in range(12):
        a = math.radians(h * 30)
        d.line([(kx + 32 * math.sin(a), ky - 32 * math.cos(a)), (kx + 37 * math.sin(a), ky - 37 * math.cos(a))], fill=mute, width=2)
    d.pieslice([kx - 30, ky - 30, kx + 30, ky + 30], start=-90 + 3.6 * 30, end=-90 + 5.6 * 30, fill=(247, 147, 26))
    d.text((kx, ky + 48), "03:37-05:34 UTC", font=font(FONT_B, 10), fill=ink, anchor="ma")
    d.text((kx + 58, ky - 14), "26 of 29", font=font(FONT_B, 14), fill=orange)
    d.text((kx + 58, ky + 4), "in 2 hours", font=font(FONT_R, 10), fill=mute)
    tiles = [("FACE VALUE", "634 BTC", orange), ("ABOUT", "$31 million", ink), ("PIECES", "29", gold), ("STILL SEALED", "16,906", ink)]
    for i, (k, v, col) in enumerate(tiles):
        x = 20 + i * 152
        d.rounded_rectangle([x, 232, x + 142, 294], radius=10, fill=(40, 28, 12), outline=(110, 80, 30), width=2)
        d.text((x + 10, 242), k, font=font(FONT_B, 9), fill=mute)
        d.text((x + 10, 262), v, font=font(FONT_B, 18 if len(v) < 10 else 15), fill=col)
    d.text((20, 308), "Biggest day of 2026 by face value. Sealed pieces left: 16,906 of 27,834, holding 33,203 BTC.", font=font(FONT_R, 10), fill=mute)
    d.text((20, 334), "Sources: LearnBitcoin count at block 979,882 (Dec. 12, 2026); CoinDesk, Dec. 13. Drawing by PlainBTC", font=font(FONT_R, 9), fill=(170, 150, 110))
    return base, {"kind": "composite", "sources": [
        {"file": "LearnBitcoin: Casascius, a Bitcoin you can hold (data files)", "license": "CC BY-SA 4.0 (data)", "url": "https://www.learnbitcoin.com/rabbit-hole/casascius-physical-bitcoins", "credit": "LearnBitcoin"},
        {"file": "CoinDesk: Rare bitcoin collectibles linked to $30 million in transfers", "license": "Facts cited", "url": "https://www.coindesk.com/tech/2026/12/13/rare-bitcoin-collectibles-linked-to-usd30-million-in-transfers-amid-quantum-debate", "credit": "CoinDesk"},
    ], "note": "Editorial drawing by PlainBTC (generic coin and bar; no photos or logos)."}


def thumb_babylon_staking_exit():
    """Violet 'draining vault' board for Babylon's Bitcoin staking outflow (CoinDesk, Dec. 12, 2026): staked BTC line
    from DefiLlama daily snapshots (tools/data/defillama-babylon-nov10-dec13-2026.json), tiles with 41,605 BTC on
    Nov. 25, ~4,150 BTC on Dec. 13, Kraken's estimated ~33,000 BTC (Punkquidity via CoinDesk) and TVL $194M (Dec. 12)."""
    data = json.loads((ROOT / "tools" / "data" / "defillama-babylon-nov10-dec13-2026.json").read_text())
    rows = [r for r in data["rows"] if r["date"].endswith("T00:00Z")]
    xs = [datetime.strptime(r["date"], "%Y-%m-%dT%H:%MZ") for r in rows]
    ys = [r["btc"] for r in rows]
    base = gradient_bg(top=(40, 20, 70), bottom=(12, 8, 24))
    fig, ax = plt.subplots(figsize=(4.2, 2.1), dpi=100); fig.patch.set_facecolor("#1c1230")
    ax.set_facecolor("#1c1230"); ax.tick_params(colors="#c4b5fd", labelsize=7)
    for sp in ax.spines.values(): sp.set_color("#3b2a5c")
    ax.grid(True, color="#3b2a5c", alpha=0.5, linewidth=0.6)
    ax.plot(xs, ys, color="#f7931a", linewidth=2.2)
    ax.fill_between(xs, ys, 0, color="#f7931a", alpha=0.18)
    ax.set_ylim(0, 46000)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v/1000:.0f}K"))
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.MO))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    chart = chart_to_image(fig)
    paste_contain(base, chart, (14, 62, 400, 210), pad=2)
    d = Draw(base)
    ink, mute, violet, orange = (245, 240, 255), (196, 181, 253), (167, 139, 250), (247, 147, 26)
    d.text((20, 16), "BITCOIN STAKING \u00b7 BABYLON \u00b7 DEC. 2026", font=font(FONT_B, 11), fill=violet)
    d.text((20, 32), "Staked BTC drains as Kraken exits", font=font(FONT_B, 22), fill=ink)
    tiles = [("NOV. 25", "41,605 BTC", ink), ("DEC. 13", "~4,150 BTC", orange), ("KRAKEN (EST.)", "~33,000 BTC", violet), ("TVL, DEC. 12", "$194M", ink)]
    for i, (k, v, col) in enumerate(tiles):
        x, y = 428, 66 + i * 58
        d.rounded_rectangle([x, y, x + 196, y + 50], radius=10, fill=(30, 18, 52), outline=(80, 60, 130), width=2)
        d.text((x + 10, y + 8), k, font=font(FONT_B, 9), fill=mute)
        d.text((x + 10, y + 24), v, font=font(FONT_B, 17), fill=col)
    d.text((20, 302), "Kraken ended its Babylon-based BTC staking on Dec. 10. Co-founder proposes ending staking.", font=font(FONT_R, 10), fill=mute)
    d.text((20, 334), "Data: DefiLlama daily snapshots; Punkquidity via CoinDesk, Dec. 12, 2026. Chart by PlainBTC", font=font(FONT_R, 9), fill=(150, 130, 200))
    return base, {"kind": "composite", "sources": [
        {"file": "DefiLlama api.llama.fi/protocol/babylon-protocol", "license": "DefiLlama public API", "url": "https://defillama.com/protocol/babylon-protocol", "credit": "DefiLlama"},
        {"file": "CoinDesk: Bitcoin staking pioneer Babylon sees deposits plunge 92% in 17 days as Kraken exits", "license": "Facts cited", "url": "https://www.coindesk.com/business/2026/12/12/bitcoin-staking-pioneer-babylon-sees-deposits-plunge-92-in-17-days-as-kraken-exits", "credit": "CoinDesk"},
    ], "note": "Chart from DefiLlama data and editorial tiles by PlainBTC; no logos."}


def thumb_btc_weekly_streak_ends():
    """Cream 'paper' board for the end of bitcoin's nine-week losing streak: weekly closes on Coinbase (BTC-USD daily
    candles grouped into UTC weeks, Sept. 28 to Dec. 13, 2026; frozen JSON tools/data/coinbase-BTCUSD-1d-sep28-dec13-2026.json)
    as a falling step line with the green last step; tiles with the week's +2.65%, open $46,390.51, close $47,618.59 and
    the Fear & Greed reading of 6 on Dec. 14 (alternative.me). No logos."""
    rows = sorted(json.loads((ROOT / "tools" / "data" / "coinbase-BTCUSD-1d-sep28-dec13-2026.json").read_text()))
    rows = [r for r in rows if r[0] < 1797206400]
    wk = {}
    for r in rows:
        t = datetime.fromtimestamp(r[0], timezone.utc)
        from datetime import timedelta
        wk.setdefault((t - timedelta(days=t.weekday())).date(), []).append(r)
    weeks = [(m, rs[0][3], rs[-1][4]) for m, rs in sorted(wk.items())]
    base = gradient_bg(top=(251, 247, 238), bottom=(238, 229, 210))
    d = Draw(base)
    ink, mute, red, green, orange = (28, 25, 23), (120, 105, 85), (200, 45, 45), (22, 140, 70), (230, 120, 10)
    d.text((22, 16), "BITCOIN \u00b7 WEEKLY CLOSES ON COINBASE \u00b7 UTC", font=font(FONT_B, 11), fill=orange)
    d.text((22, 33), "First green week since September", font=font(FONT_B, 22), fill=ink)
    x0, x1, y0, y1 = 40, 396, 90, 282
    d.rounded_rectangle([18, 74, 414, 306], radius=14, fill=(255, 253, 248), outline=(220, 205, 180), width=1)
    lo_v, hi_v = 42000, 90000
    def Y(v): return y1 - (v - lo_v) / (hi_v - lo_v) * (y1 - y0)
    for gv in (50000, 60000, 70000, 80000):
        d.line([(x0, Y(gv)), (x1, Y(gv))], fill=(235, 225, 205), width=1)
        d.text((x0 + 2, Y(gv) - 13), f"${gv // 1000}K", font=font(FONT_R, 9), fill=mute)
    n = len(weeks)
    pts = [(x0 + (x1 - x0) * i / (n - 1), Y(c)) for i, (_, _, c) in enumerate(weeks)]
    for i in range(1, n):
        col = green if weeks[i][2] >= weeks[i][1] else red
        (xa, ya), (xb, yb) = pts[i - 1], pts[i]
        d.line([(xa, ya), (xb, ya), (xb, yb)], fill=col, width=4)
    for i, (x, y) in enumerate(pts):
        col = green if weeks[i][2] >= weeks[i][1] else red
        r = 6 if i == n - 1 else 4
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    d.text((pts[-1][0] - 64, pts[-1][1] - 30), "$47,619", font=font(FONT_B, 15), fill=green)
    d.text((x0 + 6, Y(57000)), "9 red weeks in a row", font=font(FONT_B, 13), fill=red)
    d.text((x0, 288), "Sept. 28", font=font(FONT_R, 9), fill=mute)
    d.text((x1 - 34, 288), "Dec. 7", font=font(FONT_R, 9), fill=mute)
    # tiles
    d.rounded_rectangle([428, 74, 622, 160], radius=12, fill=(22, 140, 70))
    d.text((442, 84), "WEEK OF DEC. 7", font=font(FONT_B, 10), fill=(220, 252, 231))
    d.text((442, 102), "+2.65%", font=font(FONT_B, 36), fill=(255, 255, 255))
    tiles = [("MONDAY OPEN", "$46,390.51", ink), ("SUNDAY CLOSE", "$47,618.59", green), ("FEAR & GREED, DEC. 14", "6 of 100", red)]
    for i, (k, v, col) in enumerate(tiles):
        y = 168 + i * 46
        d.rounded_rectangle([428, y, 622, y + 42], radius=10, fill=(255, 253, 248), outline=(220, 205, 180), width=1)
        d.text((440, y + 6), k, font=font(FONT_B, 9), fill=mute)
        d.text((440, y + 19), v, font=font(FONT_B, 16), fill=col)
    d.text((22, 313), "Streak of nine weekly losses ends; a tenth would have set a record (CoinDesk).", font=font(FONT_R, 10), fill=mute)
    d.text((22, 328), "Data: Coinbase Exchange BTC-USD daily candles (UTC weeks); alternative.me. Chart by PlainBTC", font=font(FONT_R, 9), fill=(150, 135, 110))
    return base, {"kind": "composite", "sources": [
        {"file": "Coinbase Exchange api.exchange.coinbase.com BTC-USD daily candles", "license": "Public market data", "url": "https://exchange.coinbase.com/trade/BTC-USD", "credit": "Coinbase Exchange"},
        {"file": "alternative.me Crypto Fear & Greed Index", "license": "Public index", "url": "https://alternative.me/crypto/fear-and-greed-index/", "credit": "alternative.me"},
    ], "note": "Step chart from Coinbase market data and editorial tiles by PlainBTC; no logos."}


def thumb_conflux_chain_stall():
    """Ice-blue 'stalled chain' board for the Conflux halt (Dec. 12 to 13, 2026): block diagram with a gap after the
    last block, bars comparing CFX on Upbit (high 196 won vs 36.0 won close before the halt, Upbit hourly candles) and
    on Kraken (max ~18% above $0.02643, Kraken hourly candles), tiles with the v3.2.0 fork height 162,236,200
    (GitHub release notes) and exchanges that paused transfers (Kraken status page; CoinNews). No logos."""
    base = gradient_bg(top=(10, 34, 56), bottom=(4, 12, 22))
    d = Draw(base)
    ink, mute, ice, red, orange = (235, 248, 255), (148, 190, 214), (125, 211, 252), (248, 113, 113), (251, 146, 60)
    d.text((22, 16), "CONFLUX (CFX) \u00b7 NETWORK STALL \u00b7 DEC. 12 TO 13, 2026", font=font(FONT_B, 11), fill=ice)
    d.text((22, 33), "A blockchain stops, a price breaks", font=font(FONT_B, 22), fill=ink)
    d.rounded_rectangle([18, 74, 414, 306], radius=14, fill=(6, 22, 38), outline=(30, 70, 100), width=1)
    # block chain
    for i in range(4):
        bx = 34 + i * 72
        d.rounded_rectangle([bx, 92, bx + 52, 140], radius=8, fill=(14, 60, 92), outline=ice, width=2)
        d.text((bx + 26, 116), "\u25a0", font=font(FONT_B, 14), fill=ice, anchor="mm")
        d.line([(bx + 52, 116), (bx + 72, 116)], fill=ice, width=3)
    gx = 34 + 4 * 72
    for k in range(0, 52, 8):
        d.line([(gx + k, 92), (gx + k + 4, 92)], fill=red, width=2); d.line([(gx + k, 140), (gx + k + 4, 140)], fill=red, width=2)
    for k in range(0, 48, 8):
        d.line([(gx, 92 + k), (gx, 92 + k + 4)], fill=red, width=2); d.line([(gx + 52, 92 + k), (gx + 52, 92 + k + 4)], fill=red, width=2)
    d.text((gx + 26, 116), "?", font=font(FONT_B, 22), fill=red, anchor="mm")
    d.text((34, 148), "Newest block 24.1 hours old at 22:04 UTC, Dec. 13", font=font(FONT_B, 11), fill=(254, 202, 202))
    # price bars (index, pre-halt close = 1x)
    d.text((34, 182), "CFX PRICE VS. LAST CLOSE BEFORE THE HALT", font=font(FONT_B, 10), fill=mute)
    bars = [("Upbit high", 196 / 36.0, "5.4x (196 won)", orange), ("Kraken high", 0.03127 / 0.02643, "1.18x", ice)]
    for i, (lab, v, txt, col) in enumerate(bars):
        y = 202 + i * 48
        d.text((34, y + 10), lab, font=font(FONT_B, 11), fill=ink)
        w = 230 * v / 5.6
        d.rounded_rectangle([118, y, 118 + w, y + 34], radius=6, fill=col)
        d.text((118 + w + 6 if w < 150 else 118 + w - 8, y + 17), txt, font=font(FONT_B, 13),
               fill=ink if w < 150 else (40, 20, 5), anchor="lm" if w < 150 else "rm")
    # tiles
    d.rounded_rectangle([428, 74, 622, 150], radius=12, fill=(235, 248, 255))
    d.text((442, 84), "EMERGENCY HARD FORK", font=font(FONT_B, 10), fill=(10, 34, 56))
    d.text((442, 100), "v3.2.0", font=font(FONT_B, 26), fill=(3, 105, 161))
    d.text((442, 132), "10:47 UTC, Dec. 13", font=font(FONT_R, 10), fill=(10, 34, 56))
    d.rounded_rectangle([428, 160, 622, 216], radius=12, fill=(6, 22, 38), outline=(30, 70, 100), width=2)
    d.text((442, 168), "FORK HEIGHT", font=font(FONT_B, 10), fill=mute)
    d.text((442, 184), "162,236,200", font=font(FONT_B, 18), fill=ink)
    d.rounded_rectangle([428, 222, 622, 306], radius=12, fill=(6, 22, 38), outline=(127, 29, 29), width=2)
    d.text((442, 230), "TRANSFERS PAUSED", font=font(FONT_B, 10), fill=(252, 165, 165))
    for i, ex in enumerate(["Upbit \u00b7 Bithumb", "Coinone \u00b7 Bitget", "Kraken (CFX, USDT0)"]):
        d.text((442, 247 + i * 18), ex, font=font(FONT_B, 12), fill=ink)
    d.text((22, 313), "No sign of an attack or abnormal CFX issuance, the Conflux team said.", font=font(FONT_R, 10), fill=mute)
    d.text((22, 328), "Data: Upbit and Kraken hourly candles; Conflux v3.2.0 notes; BlockchainReporter. Drawing by PlainBTC", font=font(FONT_R, 9), fill=(110, 150, 175))
    return base, {"kind": "composite", "sources": [
        {"file": "Upbit KRW-CFX 60-minute candles (api.upbit.com)", "license": "Public market data", "url": "https://upbit.com/exchange?code=CRIX.UPBIT.KRW-CFX", "credit": "Upbit"},
        {"file": "Kraken CFX/USD 60-minute OHLC (api.kraken.com)", "license": "Public market data", "url": "https://www.kraken.com/prices/conflux", "credit": "Kraken"},
        {"file": "Conflux-Chain/conflux-rust v3.2.0 release notes", "license": "Facts cited", "url": "https://github.com/Conflux-Chain/conflux-rust/releases/tag/v3.2.0", "credit": "Conflux"},
        {"file": "BlockchainReporter: Conflux's Emergency Fork Turns on a 64-Bit Nonce Rule and Warns of Reorgs", "license": "Facts cited", "url": "https://blockchainreporter.net/conflux-emergency-hard-fork-64-bit-nonce/", "credit": "BlockchainReporter"},
    ], "note": "Editorial diagram and bars by PlainBTC from exchange data; no logos or photos."}



def thumb_mstr_cost_vs_value_dec14():
    """Dark teal 'paid vs worth' board from Strategy's Form 8-K (Dec. 14, 2026): 853,500 BTC bought for $64.35B
    (avg $75,392) vs about $40.0B at Coinbase's BTC-USD hourly close of $46,857.78 at 14:00 UTC Dec. 14 (frozen JSON
    tools/data/coinbase-BTCUSD-1h-dec14-2026.json); tiles: 500 BTC at $47,590, $307.2M STRC buybacks, buyback limit
    $4.0B to $5.0B. Strategy logo (Wikimedia Commons)."""
    hr = sorted(json.loads((ROOT / "tools" / "data" / "coinbase-BTCUSD-1h-dec14-2026.json").read_text()))
    px = float(hr[-1][4])
    worth = 853500 * px / 1e9
    logo = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/3/3e/Strategy_logo_%282025%29.svg", CACHE/"strategy-logo-2025.svg")).convert("RGBA")
    base = gradient_bg(top=(8, 52, 56), bottom=(4, 20, 24))
    d = Draw(base)
    ink, mute, teal, orange, red = (236, 254, 255), (153, 206, 210), (94, 234, 212), (247, 147, 26), (252, 129, 129)
    d.rounded_rectangle([18, 18, 196, 62], radius=10, fill=(255, 255, 255))
    paste_contain(base, logo, (24, 20, 166, 42), pad=3)
    d = Draw(base)
    d.text((212, 18), "STRATEGY \u00b7 FORM 8-K \u00b7 DEC. 14, 2026", font=font(FONT_B, 11), fill=teal)
    d.text((212, 36), "853,500 BTC: paid vs. worth now", font=font(FONT_B, 19), fill=ink)
    d.rounded_rectangle([18, 76, 414, 304], radius=14, fill=(6, 34, 38), outline=(30, 90, 96), width=1)
    x0, xmax = 34, 396
    bars = [("PAID (avg $75,392 per BTC)", 64.35, "$64.35B", (148, 163, 184)),
            (f"WORTH at ${px:,.2f} (Coinbase)", worth, f"${worth:.1f}B", orange)]
    for i, (lab, v, txt, col) in enumerate(bars):
        y = 92 + i * 78
        d.text((x0, y), lab, font=font(FONT_B, 10), fill=mute)
        w = (xmax - x0) * v / 66
        d.rounded_rectangle([x0, y + 16, x0 + w, y + 54], radius=8, fill=col)
        d.text((x0 + w - 10, y + 35), txt, font=font(FONT_B, 18), fill=(10, 20, 24), anchor="rm")
    gap = 64.35 - worth
    d.text((x0, 252), f"About ${gap:.1f}B below cost (paper loss)", font=font(FONT_B, 14), fill=red)
    d.text((x0, 274), "BTC price: Coinbase hourly close, 14:00 UTC Dec. 14", font=font(FONT_R, 9), fill=mute)
    tiles = [("BOUGHT DEC. 7 TO 13", "500 BTC", "avg $47,590 each"), ("STRC BUYBACKS", "$307.2M", "3,341,810 shares"), ("BUYBACK LIMIT", "$4B \u2192 $5B", "$1.29B left")]
    for i, (k, v, s) in enumerate(tiles):
        y = 76 + i * 78
        hi = i == 1
        d.rounded_rectangle([428, y, 622, y + 70], radius=12, fill=orange if hi else (6, 34, 38), outline=None if hi else (30, 90, 96), width=1)
        c1, c2 = ((60, 24, 0), (40, 16, 0)) if hi else (mute, ink)
        d.text((442, y + 8), k, font=font(FONT_B, 9), fill=c1)
        d.text((442, y + 22), v, font=font(FONT_B, 20), fill=c2)
        d.text((442, y + 49), s, font=font(FONT_R, 10), fill=c1)
    d.text((22, 314), "Paid for with $364.9M raised by selling 5,548,373 MSTR shares.", font=font(FONT_R, 10), fill=mute)
    d.text((22, 329), "Source: Strategy Inc Form 8-K (SEC), Dec. 14, 2026; Coinbase Exchange. Logo: Wikimedia Commons", font=font(FONT_R, 9), fill=(110, 160, 165))
    return base, {"kind": "composite", "sources": [
        {"file": "Strategy_logo_(2025).svg", "license": "Public domain (logo, text only)", "url": "https://commons.wikimedia.org/wiki/File:Strategy_logo_(2025).svg", "credit": "Strategy logo via Wikimedia Commons"},
        {"file": "Strategy Form 8-K, Dec. 14, 2026", "license": "U.S. SEC filing", "url": "https://www.sec.gov/Archives/edgar/data/1050446/000119312526495265/mstr-20261214.htm", "credit": "Strategy Inc"},
        {"file": "Coinbase Exchange BTC-USD hourly candles", "license": "Public market data", "url": "https://exchange.coinbase.com/trade/BTC-USD", "credit": "Coinbase Exchange"},
    ], "note": "Editorial chart from a company filing and exchange data; logo for identification only, no endorsement implied."}


def thumb_btc_december_central_banks_dec14():
    """Midnight-indigo board: bitcoin's December 2026 on Coinbase (daily closes Nov. 30 to Dec. 13 + 14:00 UTC Dec. 14
    hourly close, frozen JSON in tools/data) as an area line with the -21.3% month-to-date tile, and the week's three
    central bank decisions (ECB and BoE Thu Dec. 17, BoJ Fri Dec. 18; hikes expected per Cointelegraph). No logos."""
    rows = sorted(json.loads((ROOT / "tools" / "data" / "coinbase-BTCUSD-1d-nov30-dec13-2026.json").read_text()))
    hr = sorted(json.loads((ROOT / "tools" / "data" / "coinbase-BTCUSD-1h-dec14-2026.json").read_text()))
    ys = [float(r[4]) for r in rows] + [float(hr[-1][4])]
    chg = (ys[-1] / ys[0] - 1) * 100
    base = gradient_bg(top=(30, 27, 75), bottom=(10, 9, 30))
    d = Draw(base)
    ink, mute, amber, red, lav = (238, 242, 255), (165, 180, 252), (251, 191, 36), (248, 113, 113), (199, 210, 254)
    d.text((22, 16), "BITCOIN \u00b7 DECEMBER 2026 \u00b7 COINBASE", font=font(FONT_B, 11), fill=amber)
    d.text((22, 33), "Worst December since 2013, so far", font=font(FONT_B, 21), fill=ink)
    d.rounded_rectangle([18, 72, 400, 306], radius=14, fill=(20, 18, 54), outline=(60, 56, 120), width=1)
    x0, x1, y0, y1 = 36, 384, 96, 270
    lo_v, hi_v = 40000, 62000
    def Y(v): return y1 - (v - lo_v) / (hi_v - lo_v) * (y1 - y0)
    n = len(ys)
    pts = [(x0 + (x1 - x0) * i / (n - 1), Y(v)) for i, v in enumerate(ys)]
    d.polygon(pts + [(x1, y1), (x0, y1)], fill=(67, 56, 202))
    for gv in (45000, 50000, 55000, 60000):
        d.line([(x0, Y(gv)), (x1, Y(gv))], fill=(90, 86, 170), width=1)
        d.text((x1 - 2, Y(gv) - 12), f"${gv // 1000}K", font=font(FONT_R, 9), fill=lav, anchor="ra")
    d.line(pts, fill=amber, width=4)
    for i in (0, n - 1):
        x, y = pts[i]; d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=amber)
    d.text((pts[0][0] + 8, pts[0][1] - 19), f"Nov. 30: ${ys[0]:,.0f}", font=font(FONT_B, 11), fill=ink)
    d.text((pts[-1][0] - 4, pts[-1][1] - 22), f"${ys[-1]:,.0f}", font=font(FONT_B, 12), fill=ink, anchor="ra")
    d.text((x0, 278), "Daily closes; last point Dec. 14, 14:00 UTC", font=font(FONT_R, 9), fill=mute)
    d.rounded_rectangle([414, 72, 622, 150], radius=12, fill=red)
    d.text((428, 80), "DECEMBER SO FAR", font=font(FONT_B, 10), fill=(60, 10, 10))
    d.text((428, 96), f"{chg:.1f}%", font=font(FONT_B, 34), fill=(255, 255, 255))
    d.text((414, 160), "RATE DECISIONS THIS WEEK", font=font(FONT_B, 10), fill=amber)
    banks = [("ECB", "Thu, Dec. 17"), ("Bank of England", "Thu, Dec. 17"), ("Bank of Japan", "Fri, Dec. 18")]
    for i, (b, dt) in enumerate(banks):
        y = 176 + i * 44
        d.rounded_rectangle([414, y, 622, y + 38], radius=10, fill=(20, 18, 54), outline=(60, 56, 120), width=1)
        d.text((426, y + 5), b, font=font(FONT_B, 13), fill=ink)
        d.text((426, y + 22), dt + " \u00b7 hike expected", font=font(FONT_R, 10), fill=lav)
    d.text((22, 314), "Sentiment: Fear & Greed Index at 6 of 100 on Dec. 14 (alternative.me).", font=font(FONT_R, 10), fill=mute)
    d.text((22, 329), "Data: Coinbase Exchange BTC-USD candles; CoinGlass via Cointelegraph. Chart by PlainBTC", font=font(FONT_R, 9), fill=(130, 140, 200))
    return base, {"kind": "composite", "sources": [
        {"file": "Coinbase Exchange api.exchange.coinbase.com BTC-USD daily and hourly candles", "license": "Public market data", "url": "https://exchange.coinbase.com/trade/BTC-USD", "credit": "Coinbase Exchange"},
        {"file": "Cointelegraph: Worst December in 13 years? Three things to know in Bitcoin this week", "license": "Facts cited", "url": "https://cointelegraph.com/markets/worst-december-13-years-three-things-know-bitcoin-this-week", "credit": "Cointelegraph"},
        {"file": "alternative.me Crypto Fear & Greed Index", "license": "Public index", "url": "https://alternative.me/crypto/fear-and-greed-index/", "credit": "alternative.me"},
    ], "note": "Area chart from Coinbase market data and editorial tiles by PlainBTC; no logos or photos."}




BAMBOO_ICON = "https://www.getbamboo.io/images/new-icons/bamboo-logo.svg"
BAMBOO_WORD = "https://www.getbamboo.io/images/new-icons/text_logo_small.svg"


def thumb_bamboo_administration():
    """Light 'frozen app' board for Bamboo 61 Pty Ltd's voluntary administration (FTI Consulting media release,
    Dec. 11, 2026): official Bamboo icon and wordmark from getbamboo.io (identification only), a phone mock-up with
    paused actions, tiles with 10,579 active customers, average A$2,677, unsecured creditors, creditors' meeting by
    Dec. 22."""
    icon = Image.open(fetch(BAMBOO_ICON, CACHE / "bamboo-icon.svg")).convert("RGBA")
    word = Image.open(fetch(BAMBOO_WORD, CACHE / "bamboo-wordmark.svg")).convert("RGBA")
    base = gradient_bg(top=(238, 243, 255), bottom=(214, 225, 250))
    d = Draw(base)
    blue, ink, mute, red = (0, 68, 255), (12, 22, 48), (70, 86, 120), (200, 30, 45)
    # logo card
    d.rounded_rectangle([18, 18, 204, 62], radius=10, fill=(255, 255, 255), outline=(190, 205, 240), width=1)
    paste_contain(base, icon, (26, 22, 36, 36), pad=2)
    paste_contain(base, word, (68, 29, 128, 22), pad=2)
    d = Draw(base)
    d.text((220, 18), "AUSTRALIA \u00b7 VOLUNTARY ADMINISTRATION", font=font(FONT_B, 11), fill=blue)
    d.text((220, 36), "Bamboo app freezes withdrawals", font=font(FONT_B, 20), fill=ink)
    # phone mock-up
    d.rounded_rectangle([36, 78, 196, 330], radius=22, fill=(16, 24, 48))
    d.rounded_rectangle([46, 92, 186, 316], radius=14, fill=(248, 250, 255))
    d.text((116, 104), "Bamboo", font=font(FONT_B, 13), fill=blue, anchor="mt")
    for i, lab in enumerate(["Withdraw", "Buy", "Sell", "Deposit"]):
        y = 132 + i * 40
        d.rounded_rectangle([58, y, 174, y + 30], radius=8, fill=(226, 232, 245))
        d.text((66, y + 15), lab, font=font(FONT_B, 10), fill=(140, 150, 170), anchor="lm")
        d.text((168, y + 15), "PAUSED", font=font(FONT_B, 7), fill=red, anchor="rm")
    d.text((116, 300), "Administrators in control", font=font(FONT_R, 8), fill=mute, anchor="mm")
    tiles = [("ACTIVE CUSTOMERS", "10,579", ink), ("AVERAGE INVESTMENT", "A$2,677", ink),
             ("CUSTOMERS NOW", "Unsecured creditors", red), ("FIRST CREDITORS' MEETING", "By Dec. 22", blue)]
    for i, (k, v, col) in enumerate(tiles):
        x, y = 222 + (i % 2) * 204, 84 + (i // 2) * 104
        d.rounded_rectangle([x, y, x + 192, y + 92], radius=12, fill=(255, 255, 255), outline=(190, 205, 240), width=1)
        d.text((x + 12, y + 12), k, font=font(FONT_B, 9), fill=mute)
        f = font(FONT_B, 22 if len(v) < 12 else 14)
        d.text((x + 12, y + 40), v, font=f, fill=col)
    d.text((222, 290), "Appointed Dec. 11: FTI Consulting (Hayden White, Antonetta Carroll)", font=font(FONT_R, 10), fill=mute)
    d.text((222, 307), "Source: FTI Consulting media release, Dec. 11, 2026.", font=font(FONT_R, 9), fill=mute)
    d.text((222, 321), "Logo: Bamboo (getbamboo.io), identification only", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "bamboo-logo.svg, text_logo_small.svg", "license": "Trademark of Bamboo 61 Pty Ltd, used for identification only", "url": "https://www.getbamboo.io/", "credit": "Bamboo logo (getbamboo.io)"},
        {"file": "APPOINTMENT OF ADMINISTRATORS: BAMBOO 61 PTY LTD (media release, Dec. 11, 2026)", "license": "Facts cited", "url": "https://www.getbamboo.io/assets/media-release-2026-12-11.pdf", "credit": "FTI Consulting"},
    ], "note": "Editorial board by PlainBTC from the administrators' release; logo for identification only, no endorsement implied."}


def thumb_kraken_onchain_borrow():
    """Purple 'how the loan flows' board for Kraken's Onchain Borrow (Kraken blog and support page, Dec. 14, 2026):
    Kraken app icon (Kraken CMS), flow BTC -> kBTC on Ink -> Tydro (Aave v3) -> USDC in Kraken Pro, tiles with the
    current 6.5% rate (incl. Kraken fee), up to 84% of BTC value, no origination or closing fee."""
    kr = Image.open(fetch(KRAKEN_ICON, CACHE / "kraken-app-icon-purple.svg")).convert("RGBA")
    base = gradient_bg(top=(52, 28, 120), bottom=(16, 10, 40))
    d = Draw(base)
    ink, mute, lav, orange, teal = (245, 242, 255), (196, 186, 240), (167, 139, 250), (247, 147, 26), (45, 212, 191)
    paste_contain(base, kr, (18, 14, 64, 60), pad=0)
    d = Draw(base)
    d.text((76, 16), "KRAKEN PRO \u00b7 ONCHAIN BORROW \u00b7 DEC. 14, 2026", font=font(FONT_B, 11), fill=lav)
    d.text((76, 34), "Borrow USDC against your bitcoin", font=font(FONT_B, 20), fill=ink)
    steps = [("BTC", "you lock it", orange), ("kBTC", "1:1 on Ink", lav), ("Tydro", "Aave v3 market", (129, 140, 248)), ("USDC", "to Kraken Pro", teal)]
    for i, (t, s, col) in enumerate(steps):
        x = 22 + i * 152
        d.rounded_rectangle([x, 84, x + 124, 170], radius=14, fill=(34, 20, 78), outline=col, width=2)
        d.text((x + 62, 108), t, font=font(FONT_B, 22), fill=col, anchor="mm")
        d.text((x + 62, 146), s, font=font(FONT_R, 10), fill=mute, anchor="mm")
        if i < 3:
            ax = x + 128
            d.line([(ax, 127), (ax + 18, 127)], fill=ink, width=3)
            d.polygon([(ax + 18, 120), (ax + 26, 127), (ax + 18, 134)], fill=ink)
    tiles = [("RATE NOW", "6.5%", "incl. Kraken's fee", orange), ("BORROW UP TO", "84%", "of your BTC value", ink),
             ("FEES TO OPEN / CLOSE", "None", "no payment schedule", teal)]
    for i, (k, v, s, col) in enumerate(tiles):
        x = 22 + i * 204
        d.rounded_rectangle([x, 188, x + 192, 276], radius=12, fill=(30, 18, 66), outline=(90, 70, 160), width=1)
        d.text((x + 12, 198), k, font=font(FONT_B, 9), fill=mute)
        d.text((x + 12, 214), v, font=font(FONT_B, 26), fill=col)
        d.text((x + 12, 252), s, font=font(FONT_R, 10), fill=mute)
    d.text((22, 286), "Risk: if bitcoin falls far enough, part or all of the collateral can be liquidated.", font=font(FONT_R, 10), fill=(252, 165, 165))
    d.text((22, 304), "Loans come from Tydro, not Kraken's balance sheet. Kraken's fee can change on open loans.", font=font(FONT_R, 10), fill=mute)
    d.text((22, 322), "Source: Kraken blog and Kraken Support, Dec. 14, 2026. Icon: Kraken (identification only)", font=font(FONT_R, 9), fill=(150, 135, 210))
    return base, {"kind": "composite", "sources": [
        {"file": "Kraken app icon (Kraken CMS)", "license": "Trademark of Payward, Inc., used for identification only", "url": KRAKEN_ICON, "credit": "Kraken"},
        {"file": "Introducing Onchain Borrow: borrow USDC against your BTC (Dec. 14, 2026)", "license": "Facts cited", "url": "https://blog.kraken.com/product/borrow/introducing-onchain-borrow", "credit": "Kraken blog"},
        {"file": "Onchain Borrow on Kraken Pro (support page, Dec. 14, 2026)", "license": "Facts cited", "url": "https://support.kraken.com/articles/onchain-borrow", "credit": "Kraken Support"},
    ], "note": "Editorial diagram by PlainBTC from Kraken's announcement; icon for identification only, no endorsement implied."}


OCC_SEAL_SVG = "https://upload.wikimedia.org/wikipedia/commons/a/a0/Seal_of_the_Office_of_the_Comptroller_of_the_Currency.svg"
USDC_LOGO_SVG = "https://upload.wikimedia.org/wikipedia/commons/4/4a/Circle_USDC_Logo.svg"


def thumb_occ_genius_applications_dec14():
    """Parchment 'license window open' board for the OCC's GENIUS Act application and waiver window (OCC NR 2026-115,
    Bulletin 2026-65, Dec. 14, 2026): OCC seal (Wikimedia Commons, U.S. government work, public domain), an 'OPEN'
    window stamp and tiles with Dec. 14 window, Jan. 18, 2027 effective date, waiver up to 12 months, 90 days after
    denial."""
    seal = Image.open(fetch(OCC_SEAL_SVG, CACHE / "occ-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(250, 245, 230), bottom=(232, 222, 196))
    d = Draw(base)
    green, ink, mute, red, gold = (20, 83, 45), (28, 25, 23), (87, 83, 78), (185, 28, 28), (161, 98, 7)
    paste_contain(base, seal, (20, 20, 112, 112), pad=0)
    d = Draw(base)
    d.text((146, 24), "OCC \u00b7 GENIUS ACT \u00b7 DEC. 14, 2026", font=font(FONT_B, 11), fill=green)
    d.text((146, 42), "Stablecoin license window", font=font(FONT_B, 22), fill=ink)
    d.text((146, 72), "is now open", font=font(FONT_B, 22), fill=ink)
    d.rounded_rectangle([146, 104, 290, 128], radius=6, outline=green, width=2)
    d.text((218, 116), "APPLICATIONS + WAIVERS", font=font(FONT_B, 8), fill=green, anchor="mm")
    tiles = [("WINDOW OPENED", "Dec. 14, 2026", green), ("LAW TAKES EFFECT", "Jan. 18, 2027", red),
             ("WAIVER FOR ISSUERS", "Up to 12 months", gold), ("IF APPLICATION DENIED", "Waiver ends in 90 days", ink)]
    for i, (k, v, col) in enumerate(tiles):
        x, y = 20 + (i % 2) * 304, 146 + (i // 2) * 76
        d.rounded_rectangle([x, y, x + 292, y + 66], radius=10, fill=(255, 252, 243), outline=(205, 190, 150), width=1)
        d.text((x + 12, y + 10), k, font=font(FONT_B, 9), fill=mute)
        d.text((x + 12, y + 28), v, font=font(FONT_B, 20 if len(v) < 16 else 16), fill=col)
    d.text((20, 306), "From Jan. 18, 2027, issuing a payment stablecoin in the U.S. without approval generally carries criminal penalties.", font=font(FONT_R, 9), fill=mute)
    d.text((20, 324), "Source: OCC News Release 2026-115, Bulletin 2026-65 (Dec. 14, 2026). Seal: Wikimedia Commons (public domain)", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_the_Office_of_the_Comptroller_of_the_Currency.svg", "license": "Public domain (U.S. government)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_Office_of_the_Comptroller_of_the_Currency.svg", "credit": "OCC seal via Wikimedia Commons"},
        {"file": "OCC News Release 2026-115 (Dec. 14, 2026)", "license": "Facts cited", "url": "https://www.occ.gov/news-issuances/news-releases/2026/nr-occ-2026-115.html", "credit": "OCC"},
        {"file": "OCC Bulletin 2026-65 (Dec. 14, 2026)", "license": "Facts cited", "url": "https://www.occ.gov/news-issuances/bulletins/2026/bulletin-2026-65.html", "credit": "OCC"},
    ], "note": "Editorial board by PlainBTC from OCC publications; seal shown for identification, no endorsement implied."}


def thumb_circle_pq_target_dec14():
    """Deep-teal 'quantum shield' board for Circle's post-quantum readiness targets (Circle blog, Dec. 14, 2026):
    Circle USDC logo (Wikimedia Commons, identification only), a shield over a key, the March 31, 2027 target, the
    eight products covered and the PQ Key Registry due this week."""
    usdc = Image.open(fetch(USDC_LOGO_SVG, CACHE / "circle-usdc-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(8, 47, 73), bottom=(3, 16, 30))
    d = Draw(base)
    ink, mute, cyan, blue, amber = (236, 254, 255), (148, 190, 210), (34, 211, 238), (59, 130, 246), (251, 191, 36)
    # quantum dots grid
    for gx in range(330, 630, 22):
        for gy in range(14, 150, 22):
            d.ellipse([gx - 1, gy - 1, gx + 1, gy + 1], fill=(30, 90, 120))
    paste_contain(base, usdc, (22, 18, 52, 52), pad=0)
    d = Draw(base)
    d.text((86, 20), "CIRCLE \u00b7 USDC \u00b7 POST-QUANTUM", font=font(FONT_B, 11), fill=cyan)
    d.text((86, 38), "Quantum-safe keys target", font=font(FONT_B, 20), fill=ink)
    # shield with key
    sx, sy = 70, 92
    d.polygon([(sx, sy), (sx + 50, sy + 14), (sx + 50, sy + 60), (sx, sy + 96), (sx - 50, sy + 60), (sx - 50, sy + 14)], fill=(14, 70, 100), outline=cyan)
    d.ellipse([sx - 14, sy + 26, sx + 6, sy + 46], outline=amber, width=4)
    d.line([(sx + 6, sy + 36), (sx + 30, sy + 36)], fill=amber, width=4)
    d.line([(sx + 22, sy + 36), (sx + 22, sy + 46)], fill=amber, width=3)
    d.rounded_rectangle([140, 86, 420, 186], radius=14, fill=(6, 30, 50), outline=cyan, width=2)
    d.text((156, 96), "TARGET FOR MOST SENSITIVE KEYS", font=font(FONT_B, 9), fill=mute)
    d.text((156, 114), "March 31, 2027", font=font(FONT_B, 30), fill=ink)
    d.text((156, 160), "minting \u00b7 custody \u00b7 high-value admin", font=font(FONT_R, 10), fill=cyan)
    d.rounded_rectangle([434, 86, 622, 186], radius=14, fill=(6, 30, 50), outline=(60, 110, 140), width=1)
    d.text((448, 96), "THIS WEEK", font=font(FONT_B, 9), fill=mute)
    d.text((448, 114), "PQ Key", font=font(FONT_B, 20), fill=amber)
    d.text((448, 138), "Registry", font=font(FONT_B, 20), fill=amber)
    d.text((448, 166), "proof of ownership", font=font(FONT_R, 10), fill=mute)
    prods = ["USDC", "EURC", "Arc", "CCTP", "Gateway", "Circle Mint", "cirBTC", "USYC"]
    x, y = 22, 214
    d.text((22, 198), "8 PRODUCTS COVERED", font=font(FONT_B, 9), fill=mute)
    for p in prods:
        w = int(d.textlength(p, font=font(FONT_B, 12))) + 22
        if x + w > 622:
            x, y = 22, y + 34
        d.rounded_rectangle([x, y, x + w, y + 26], radius=13, fill=(12, 56, 86), outline=blue, width=1)
        d.text((x + w / 2, y + 13), p, font=font(FONT_B, 12), fill=ink, anchor="mm")
        x += w + 8
    d.text((22, 296), "USDC and EURC holders: no action required today. Circle will never ask for your recovery phrase.", font=font(FONT_R, 10), fill=(165, 243, 252))
    d.text((22, 322), "Source: Circle blog (Nikhil Chandhok), Dec. 14, 2026. Logo: Circle USDC via Wikimedia Commons, identification only", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Circle_USDC_Logo.svg", "license": "Trademark of Circle Internet Group, used for identification only", "url": "https://commons.wikimedia.org/wiki/File:Circle_USDC_Logo.svg", "credit": "Circle USDC logo via Wikimedia Commons"},
        {"file": "Circle's Post-Quantum Readiness Targets (Dec. 14, 2026)", "license": "Facts cited", "url": "https://www.circle.com/blog/circles-post-quantum-readiness-targets", "credit": "Circle"},
    ], "note": "Editorial board by PlainBTC from Circle's announcement; logo for identification only, no endorsement implied."}


def thumb_btc_overnight_low_dec15():
    """Charcoal/crimson 'overnight plunge' board: bitcoin hourly closes on Coinbase Dec. 14 00:00 to Dec. 15 14:00 UTC
    (frozen JSON tools/data/coinbase-BTCUSD-1h-dec13-15-2026.json) as a red line with the $43,628.88 low marked,
    plus Farside ETF tiles (-$289.0M on Dec. 14, three outflow days) and Fear & Greed 5 (alternative.me). No logos."""
    rows = sorted(json.loads((ROOT / "tools" / "data" / "coinbase-BTCUSD-1h-dec13-15-2026.json").read_text()))
    t0 = datetime(2026, 12, 14, tzinfo=timezone.utc).timestamp(); t1 = datetime(2026, 12, 15, 13, tzinfo=timezone.utc).timestamp()
    rows = [r for r in rows if t0 <= r[0] <= t1]
    ys = [float(r[4]) for r in rows]
    lo_i = min(range(len(rows)), key=lambda i: rows[i][1]); lo_v = rows[lo_i][1]
    base = gradient_bg(top=(38, 12, 16), bottom=(12, 8, 10))
    d = Draw(base)
    ink, mute, red, amber, rose = (254, 242, 242), (214, 160, 160), (248, 113, 113), (251, 191, 36), (253, 164, 175)
    d.text((22, 16), "BITCOIN \u00b7 COINBASE \u00b7 DEC. 14 TO 15, 2026", font=font(FONT_B, 11), fill=amber)
    d.text((22, 33), "Overnight drop to a nine-day low", font=font(FONT_B, 21), fill=ink)
    d.rounded_rectangle([18, 72, 420, 306], radius=14, fill=(26, 10, 14), outline=(90, 40, 48), width=1)
    x0, x1, y0, y1 = 34, 404, 92, 268
    vmin, vmax = 43000, 48200
    def Y(v): return y1 - (v - vmin) / (vmax - vmin) * (y1 - y0)
    n = len(ys)
    pts = [(x0 + (x1 - x0) * i / (n - 1), Y(v)) for i, v in enumerate(ys)]
    d.polygon(pts + [(x1, y1), (x0, y1)], fill=(70, 20, 28))
    for gv in (44000, 45000, 46000, 47000, 48000):
        d.line([(x0, Y(gv)), (x1, Y(gv))], fill=(70, 34, 40), width=1)
        d.text((x0 + 2, Y(gv) - 12), f"${gv // 1000}K", font=font(FONT_R, 9), fill=mute)
    d.line(pts, fill=red, width=4)
    lx = x0 + (x1 - x0) * lo_i / (n - 1) + (x1 - x0) / (n - 1) * 0.9
    d.ellipse([lx - 6, Y(lo_v) - 6, lx + 6, Y(lo_v) + 6], fill=amber)
    d.text((lx - 10, Y(lo_v) + 4), f"low ${lo_v:,.2f}", font=font(FONT_B, 11), fill=amber, anchor="ra")
    d.text((pts[-1][0], pts[-1][1] - 22), f"${ys[-1]:,.0f}", font=font(FONT_B, 12), fill=ink, anchor="ra")
    d.text((x0, 278), "Hourly closes; last point Dec. 15, 14:00 UTC", font=font(FONT_R, 9), fill=mute)
    d.rounded_rectangle([434, 72, 622, 150], radius=12, fill=(185, 28, 28))
    d.text((448, 80), "OVERNIGHT LOW", font=font(FONT_B, 10), fill=(254, 202, 202))
    d.text((448, 98), "$43,629", font=font(FONT_B, 30), fill=(255, 255, 255))
    d.text((448, 134), "lowest since Dec. 5", font=font(FONT_R, 10), fill=(254, 226, 226))
    d.rounded_rectangle([434, 160, 622, 238], radius=12, fill=(26, 10, 14), outline=(90, 40, 48), width=1)
    d.text((448, 168), "SPOT BTC ETFs, MON DEC. 14", font=font(FONT_B, 9), fill=rose)
    d.text((448, 186), "-$289.0M", font=font(FONT_B, 26), fill=red)
    d.text((448, 220), "3rd outflow day in a row", font=font(FONT_R, 10), fill=mute)
    d.rounded_rectangle([434, 248, 622, 306], radius=12, fill=(26, 10, 14), outline=(90, 40, 48), width=1)
    d.text((448, 256), "FEAR & GREED INDEX", font=font(FONT_B, 9), fill=rose)
    d.text((448, 272), "5 / 100", font=font(FONT_B, 20), fill=ink)
    d.text((540, 279), "extreme fear", font=font(FONT_R, 10), fill=mute)
    d.text((22, 316), "Liquidations: $795M in 24 hours, mostly long bets (CoinGlass via Bitcoin Magazine).", font=font(FONT_R, 10), fill=mute)
    d.text((22, 331), "Data: Coinbase Exchange BTC-USD candles; Farside Investors; alternative.me. Chart by PlainBTC", font=font(FONT_R, 9), fill=(170, 120, 120))
    return base, {"kind": "composite", "sources": [
        {"file": "Coinbase Exchange api.exchange.coinbase.com BTC-USD hourly candles", "license": "Public market data", "url": "https://exchange.coinbase.com/trade/BTC-USD", "credit": "Coinbase Exchange"},
        {"file": "Farside Investors: Bitcoin ETF Flow", "license": "Facts cited", "url": "https://farside.co.uk/btc/", "credit": "Farside Investors"},
        {"file": "alternative.me Crypto Fear & Greed Index", "license": "Public index", "url": "https://alternative.me/crypto/fear-and-greed-index/", "credit": "alternative.me"},
        {"file": "Bitcoin Magazine: Bitcoin price drops to $43,629 overnight", "license": "Facts cited", "url": "https://bitcoinmagazine.com/news/bitcoin-price-drops-to-43629-overnight", "credit": "Bitcoin Magazine (CoinGlass data)"},
    ], "note": "Line chart from Coinbase market data and editorial tiles by PlainBTC; no logos or photos."}


def thumb_eth_160_bit_target_dec15():
    """Violet 'security dial' board for Buterin's 160-bit proposal (Ethereum Magicians, Dec. 14, 2026): Ethereum logo
    (Wikimedia Commons, identification only), 128 to 160 bits gauge, cost tiles (1.25x most parts, ~1.56x signatures
    and STARKs; STARKs ~70 kB to 87-110 kB) and 'proposal, not a decision'."""
    eth = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/0/05/Ethereum_logo_2014.svg", CACHE/"ethereum-logo-2014.svg")).convert("RGBA")
    base = gradient_bg(top=(46, 16, 101), bottom=(10, 6, 28))
    d = Draw(base)
    ink, mute, vio, mint, amber = (245, 243, 255), (196, 181, 253), (167, 139, 250), (110, 231, 183), (251, 191, 36)
    for gx in range(20, 640, 26):
        d.text((gx, 344), "01"[(gx // 26) % 2], font=font(FONT_R, 8), fill=(60, 40, 110))
    d.ellipse([22, 18, 74, 70], fill=(237, 233, 254))
    base_d = base
    paste_contain(base_d, eth, (26, 20, 44, 48), pad=2)
    d = Draw(base)
    d.text((88, 20), "ETHEREUM \u00b7 VITALIK BUTERIN \u00b7 DEC. 14", font=font(FONT_B, 11), fill=vio)
    d.text((88, 38), "Long-term security target", font=font(FONT_B, 21), fill=ink)
    # dial: bars from 128 to 160
    d.rounded_rectangle([18, 86, 400, 206], radius=14, fill=(24, 12, 54), outline=(88, 60, 160), width=1)
    d.text((34, 96), "BITS OF SECURITY", font=font(FONT_B, 9), fill=mute)
    d.text((34, 114), "128", font=font(FONT_B, 40), fill=(148, 130, 200))
    d.text((128, 124), "\u2192", font=font(FONT_B, 30), fill=amber)
    d.text((176, 114), "160", font=font(FONT_B, 40), fill=ink)
    for i in range(20):   # one block = 8 bits: 16 blocks for 128, 4 more for 160
        x = 34 + i * 18
        col = (110, 90, 170) if i < 16 else mint
        d.rounded_rectangle([x, 172, x + 14, 192], radius=3, fill=col)
    d.text((274, 120), "each bit doubles", font=font(FONT_R, 10), fill=mute)
    d.text((274, 136), "an attacker's work", font=font(FONT_R, 10), fill=mute)
    d.rounded_rectangle([414, 86, 622, 144], radius=12, fill=(24, 12, 54), outline=(88, 60, 160), width=1)
    d.text((428, 94), "MOST PARTS", font=font(FONT_B, 9), fill=mute)
    d.text((428, 110), "up to 1.25x", font=font(FONT_B, 20), fill=ink)
    d.rounded_rectangle([414, 150, 622, 206], radius=12, fill=(24, 12, 54), outline=(88, 60, 160), width=1)
    d.text((428, 158), "SIGNATURES, STARK PROOFS", font=font(FONT_B, 9), fill=mute)
    d.text((428, 174), "about 1.56x", font=font(FONT_B, 20), fill=amber)
    d.text((18, 222), "STARK PROOF SIZE (kB)", font=font(FONT_B, 9), fill=mute)
    bars = [("Today", 70, 70, (148, 130, 200)), ("At 160 bits", 87, 110, mint), ("Long-planned budget", 128, 128, (90, 80, 120))]
    for i, (lab, a, b_, col) in enumerate(bars):
        y = 238 + i * 22
        d.text((18, y + 2), lab, font=font(FONT_R, 10), fill=ink)
        w1 = 150 + a * 2.2; w2 = 150 + b_ * 2.2
        d.rounded_rectangle([150, y, w2, y + 14], radius=4, fill=(60, 44, 110))
        d.rounded_rectangle([150, y, w1, y + 14], radius=4, fill=col)
        d.text((w2 + 8, y + 1), f"{a}" if a == b_ else f"{a} to {b_}", font=font(FONT_B, 10), fill=ink)
    d.rounded_rectangle([510, 236, 622, 300], radius=12, fill=(76, 29, 149))
    d.text((566, 252), "PROPOSAL", font=font(FONT_B, 11), fill=ink, anchor="mm")
    d.text((566, 270), "not a decision", font=font(FONT_R, 10), fill=mute, anchor="mm")
    d.text((566, 285), "users: no action", font=font(FONT_R, 10), fill=mint, anchor="mm")
    d.text((18, 318), "Source: Vitalik Buterin, Ethereum Magicians, Dec. 14, 2026. Logo: Ethereum via Wikimedia Commons, identification only", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Ethereum_logo_2014.svg", "license": "CC BY 3.0 (Ethereum Foundation), used for identification", "url": "https://commons.wikimedia.org/wiki/File:Ethereum_logo_2014.svg", "credit": "Ethereum logo via Wikimedia Commons"},
        {"file": "Why 160 bits should be Ethereum's long-term security level", "license": "Facts cited", "url": "https://ethereum-magicians.org/t/why-160-bits-should-be-ethereums-long-term-security-level/30775", "credit": "Vitalik Buterin, Ethereum Magicians"},
    ], "note": "Editorial board by PlainBTC from Buterin's forum post; logo for identification only, no endorsement implied."}



def thumb_coinbase_stock_perps_dec15():
    """Coinbase-blue 'stock perps ticker board' for Coinbase's U.S. stock perps launch (Coinbase blog, Dec. 15, 2026;
    names per The Block and Reuters): Coinbase icon (Wikimedia Commons, identification only), chips with named
    underlyings, tiles with 57 listings, 24/5, no expiry, 0.01 contract size and 50 more filed Dec. 11."""
    cb = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/5/5c/Coinbase_Icon.png", CACHE / "coinbase-icon.png")).convert("RGBA")
    base = gradient_bg(top=(0, 52, 170), bottom=(2, 14, 52))
    d = Draw(base)
    ink, mute, sky, lime = (240, 246, 255), (170, 190, 230), (125, 211, 252), (190, 242, 100)
    # faint up/down candles in the background (decorative, no data)
    for i, x in enumerate(range(360, 630, 18)):
        h = 20 + (i * 37) % 60; y = 40 + (i * 23) % 70
        col = (40, 90, 200) if i % 3 else (30, 70, 170)
        d.rectangle([x, y, x + 8, y + h], fill=col)
        d.line([(x + 4, y - 8), (x + 4, y + h + 8)], fill=col, width=1)
    tile = Image.new("RGBA", sz((92, 92)), (255, 255, 255, 255))
    mask = Image.new("L", sz((92, 92)), 0); Draw(mask).rounded_rectangle([0, 0, 91, 91], radius=20, fill=255)
    base.paste(tile.convert("RGB"), sz((22, 22)), mask)
    paste_contain(base, cb, (22, 22, 92, 92), pad=12)
    d = Draw(base)
    d.text((130, 26), "COINBASE DERIVATIVES \u00b7 U.S. \u00b7 DEC. 15, 2026", font=font(FONT_B, 11), fill=sky)
    d.text((130, 44), "Stock perps go live", font=font(FONT_B, 26), fill=ink)
    d.text((130, 78), "for U.S. traders", font=font(FONT_B, 26), fill=ink)
    names = ["Apple", "Nvidia", "Tesla", "Microsoft", "JPMorgan", "Visa", "SpaceX", "SPY", "QQQ"]
    x, y = 22, 132
    for n in names:
        w = int(d.textlength(n, font=font(FONT_B, 13))) + 24
        if x + w > 620: x, y = 22, y + 34
        d.rounded_rectangle([x, y, x + w, y + 26], radius=13, fill=(8, 40, 120), outline=sky, width=1)
        d.text((x + w / 2, y + 13), n, font=font(FONT_B, 13), fill=ink, anchor="mm")
        x += w + 8
    tiles = [("LISTED TODAY", "57 perps", lime), ("TRADING", "24 h \u00d7 5 days", ink), ("EXPIRY", "None", ink), ("FILED DEC. 11", "+50 more", sky)]
    for i, (k, v, col) in enumerate(tiles):
        tx = 22 + i * 152
        d.rounded_rectangle([tx, 196, tx + 144, 266], radius=12, fill=(4, 24, 80), outline=(50, 90, 190), width=1)
        d.text((tx + 12, 206), k, font=font(FONT_B, 9), fill=mute)
        d.text((tx + 12, 226), v, font=font(FONT_B, 19 if len(v) < 10 else 16), fill=col)
    d.text((22, 282), "55 stocks + 2 ETFs \u00b7 cash-settled \u00b7 leveraged \u00b7 via futures brokers (FCMs)", font=font(FONT_R, 11), fill=(200, 220, 255))
    d.text((22, 304), "Sources: Coinbase blog; The Block; Reuters (Dec. 15, 2026). Coinbase icon: Wikimedia Commons, identification only", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Coinbase_Icon.png", "license": "Trademark of Coinbase, used for identification only", "url": "https://commons.wikimedia.org/wiki/File:Coinbase_Icon.png", "credit": "Coinbase icon via Wikimedia Commons"},
        {"file": "Stock Perps Are Now Live in the US (Dec. 15, 2026)", "license": "Facts cited", "url": "https://www.coinbase.com/blog/stock-perps-are-now-live-in-the-us", "credit": "Coinbase"},
        {"file": "The Block, Dec. 15, 2026", "license": "Facts cited", "url": "https://www.theblock.co/news/business/2026-12-15-coinbase-stock-perps-the-us-57-listings-jpmorgan-visa-tesla-455631", "credit": "The Block"},
    ], "note": "Editorial board by PlainBTC; background candles are decorative, not market data; logo for identification only, no endorsement implied."}


def thumb_wisdomtree_tokenized_etf_dec15():
    """Dark-emerald 'one fund, two formats' board for the SEC staff no-action letter to WisdomTree (Dec. 15, 2026):
    SEC seal (Wikimedia Commons, public domain), two share-format cards (DTC shares and tokenized shares on a
    blockchain) joined by a 1:1 conversion arrow, and chips with same NAV, votes and dividends."""
    sec = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/1/1c/Seal_of_the_United_States_Securities_and_Exchange_Commission.svg", CACHE / "sec-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(6, 64, 52), bottom=(2, 22, 20))
    d = Draw(base)
    ink, mute, mint, gold = (236, 253, 245), (150, 200, 180), (110, 231, 183), (250, 204, 21)
    paste_contain(base, sec, (20, 18, 96, 96), pad=0)
    d = Draw(base)
    d.text((130, 22), "SEC STAFF NO-ACTION LETTER \u00b7 DEC. 15, 2026", font=font(FONT_B, 11), fill=gold)
    d.text((130, 40), "One ETF, two formats", font=font(FONT_B, 26), fill=ink)
    d.text((130, 76), "WisdomTree 500 Digital ETF (planned)", font=font(FONT_R, 14), fill=mint)
    # left card: regular shares
    d.rounded_rectangle([22, 126, 262, 262], radius=16, fill=(10, 50, 42), outline=(80, 150, 125), width=2)
    for i in range(3):
        d.rounded_rectangle([42, 146 + i * 14, 142, 154 + i * 14], radius=3, fill=(90, 160, 135))
    d.text((42, 196), "Regular shares", font=font(FONT_B, 18), fill=ink)
    d.text((42, 222), "held through DTC,", font=font(FONT_R, 12), fill=mute)
    d.text((42, 238), "traded on an exchange", font=font(FONT_R, 12), fill=mute)
    # right card: tokenized shares (chain of blocks)
    d.rounded_rectangle([378, 126, 618, 262], radius=16, fill=(12, 60, 48), outline=gold, width=2)
    for i in range(4):
        bx = 398 + i * 34
        d.rounded_rectangle([bx, 146, bx + 24, 170], radius=4, fill=(34, 120, 90), outline=mint, width=1)
        if i: d.line([(bx - 10, 158), (bx, 158)], fill=mint, width=2)
    d.text((398, 196), "Tokenized shares", font=font(FONT_B, 18), fill=ink)
    d.text((398, 222), "on a blockchain, in a", font=font(FONT_R, 12), fill=mute)
    d.text((398, 238), "brokerage or approved wallet", font=font(FONT_R, 12), fill=mute)
    # 1:1 arrows
    d.line([(272, 180), (368, 180)], fill=gold, width=3)
    d.polygon([(368, 172), (378, 180), (368, 188)], fill=gold)
    d.polygon([(272, 172), (262, 180), (272, 188)], fill=gold)
    d.text((320, 160), "1 : 1", font=font(FONT_B, 18), fill=gold, anchor="mm")
    d.text((320, 204), "convert", font=font(FONT_R, 11), fill=mute, anchor="mm")
    chips = ["Same NAV", "Same votes", "Same dividends", "One share class"]
    x = 22
    for c in chips:
        w = int(d.textlength(c, font=font(FONT_B, 12))) + 24
        d.rounded_rectangle([x, 278, x + w, 302], radius=12, fill=(8, 44, 36), outline=mint, width=1)
        d.text((x + w / 2, 290), c, font=font(FONT_B, 12), fill=ink, anchor="mm")
        x += w + 8
    d.text((22, 316), "A staff position, not an SEC rule or approval. Sources: SEC staff letter; CoinDesk; The Defiant. Seal: Wikimedia Commons (public domain)", font=font(FONT_R, 8), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_the_United_States_Securities_and_Exchange_Commission.svg", "license": "Public domain (U.S. government)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Securities_and_Exchange_Commission.svg", "credit": "SEC seal via Wikimedia Commons"},
        {"file": "SEC staff no-action letter to WisdomTree (Dec. 15, 2026)", "license": "Facts cited", "url": "https://www.sec.gov/rules-regulations/no-action-interpretive-exemptive-letters/division-investment-management-staff-no-action-interpretive-letters/wt-tok-etf-response-121526", "credit": "SEC"},
    ], "note": "Editorial diagram by PlainBTC; seal shown for identification, no endorsement implied."}



BOE_BUILDING_JPG = "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d4/Bank_of_England_Building%2C_London%2C_UK_-_Diliff.jpg/1920px-Bank_of_England_Building%2C_London%2C_UK_-_Diliff.jpg"
SENATE_SEAL_SVG = "https://upload.wikimedia.org/wikipedia/commons/f/f0/Seal_of_the_United_States_Senate.svg"


def thumb_boe_stablecoin_rules_dec15():
    """Emerald/stone board for the Bank of England's final systemic stablecoin rules (final PS and Code of Practice,
    Dec. 15, 2026): Bank of England building photo by Diliff (Wikimedia Commons, CC BY-SA 3.0) across the top, then
    four tiles: £40bn issuance cap per coin, at least 30% at the Bank (no interest), redemption at par within 24 hours,
    no interest for holders."""
    photo = open_rgb(fetch(BOE_BUILDING_JPG, CACHE / "boe-building-diliff.jpg"))
    base = gradient_bg(top=(6, 46, 34), bottom=(4, 20, 16))
    band = cover_fit(photo, round(W * S), round(150 * S), cy=0.55)
    band = Image.alpha_composite(band.convert("RGBA"), Image.new("RGBA", band.size, (4, 30, 22, 90))).convert("RGB")
    base.paste(band, (0, 0))
    fade = Image.new("RGBA", base.size, (0, 0, 0, 0)); fd = Draw(fade)
    for i in range(40):
        fd.rectangle([0, 110 + i, W, 111 + i], fill=(6, 40, 30, int(255 * i / 40)))
    base = Image.alpha_composite(base.convert("RGBA"), fade).convert("RGB")
    d = Draw(base)
    ink, mute, mint, gold = (240, 253, 244), (167, 214, 190), (52, 211, 153), (250, 204, 21)
    d.rounded_rectangle([16, 16, 338, 40], radius=8, fill=(4, 30, 22))
    d.text((26, 22), "BANK OF ENGLAND \u00b7 FINAL RULES \u00b7 DEC. 15, 2026", font=font(FONT_B, 10), fill=mint)
    d.text((20, 120), "Sterling stablecoins: the final rulebook", font=font(FONT_B, 21), fill=ink)
    tiles = [("ISSUANCE CAP PER COIN", "\u00a340 billion", gold, "temporary; Bank expects to raise it"),
             ("HELD AT THE BANK", "at least 30%", mint, "deposits that pay no interest"),
             ("REDEMPTION AT PAR", "within 24 hours", ink, "after a full request"),
             ("FOR HOLDERS", "no interest", (251, 146, 60), "payment rewards allowed")]
    for i, (k, v, col, sub) in enumerate(tiles):
        x, y = 20 + (i % 2) * 304, 158 + (i // 2) * 78
        d.rounded_rectangle([x, y, x + 292, y + 68], radius=10, fill=(5, 34, 26), outline=(30, 90, 66), width=1)
        d.text((x + 12, y + 9), k, font=font(FONT_B, 9), fill=mute)
        d.text((x + 12, y + 24), v, font=font(FONT_B, 20), fill=col)
        d.text((x + 12, y + 51), sub, font=font(FONT_R, 9), fill=mute)
    d.text((20, 322), "Source: Bank of England final policy statement, Dec. 15, 2026. Photo: Diliff, Wikimedia Commons (CC BY-SA 3.0)", font=font(FONT_R, 8.5), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bank_of_England_Building,_London,_UK_-_Diliff.jpg", "license": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Bank_of_England_Building,_London,_UK_-_Diliff.jpg", "credit": "Diliff / Wikimedia Commons"},
        {"file": "Final sterling-denominated systemic stablecoins policy statement and Code of Practice (Dec. 15, 2026)", "license": "Facts cited", "url": "https://www.bankofengland.co.uk/paper/2026/ps/final-sterling-denominated-systemic-stablecoins-ps-and-code-of-practice", "credit": "Bank of England"},
    ], "note": "Editorial board by PlainBTC from the Bank of England's publication; building photo for identification, no endorsement implied."}


def thumb_wlf_senate_hearing_dec15():
    """Indigo/gold 'hearing room' board for the Senate Banking 'Oversight of Prudential Regulators' hearing (Dec. 15,
    2026): U.S. Senate seal (Wikimedia Commons, CC BY-SA 2.5) and OCC seal (public domain), the witness table of four
    regulators (Senate Banking hearing page), Gould's USD1 reserves quote and the August 2026 conditional charter
    (CoinDesk, The Block)."""
    senate = Image.open(fetch(SENATE_SEAL_SVG, CACHE / "senate-seal.svg")).convert("RGBA")
    occ = Image.open(fetch(OCC_SEAL_SVG, CACHE / "occ-seal.svg")).convert("RGBA")
    base = gradient_bg(top=(30, 27, 75), bottom=(9, 9, 28))
    d = Draw(base)
    ink, mute, gold, lav, red = (238, 242, 255), (165, 170, 220), (251, 191, 36), (199, 210, 254), (248, 113, 113)
    paste_contain(base, senate, (18, 16, 74, 74), pad=0)
    paste_contain(base, occ, (548, 16, 74, 74), pad=0)
    d = Draw(base)
    d.text((320, 26), "SENATE BANKING \u00b7 DEC. 15, 2026", font=font(FONT_B, 11), fill=gold, anchor="mm")
    d.text((320, 52), "World Liberty's bank charter", font=font(FONT_B, 21), fill=ink, anchor="mm")
    d.text((320, 78), "under questioning", font=font(FONT_B, 21), fill=ink, anchor="mm")
    # quote panel
    d.rounded_rectangle([18, 106, 622, 184], radius=14, fill=(20, 18, 56), outline=gold, width=2)
    d.text((34, 114), "COMPTROLLER JONATHAN GOULD ON USD1", font=font(FONT_B, 9), fill=mute)
    d.text((34, 132), "\u201cat all times\u201d had adequate reserves", font=font(FONT_B, 19), fill=gold)
    d.text((34, 160), "to redeem dollar for dollar, he told senators", font=font(FONT_R, 11), fill=lav)
    # witness table
    d.text((18, 196), "WITNESS TABLE", font=font(FONT_B, 9), fill=mute)
    wits = [("Bowman", "Fed"), ("Gould", "OCC"), ("Hill", "FDIC"), ("Crews", "NCUA")]
    for i, (n, a) in enumerate(wits):
        x = 18 + i * 152
        hl = n == "Gould"
        d.rounded_rectangle([x, 212, x + 142, 256], radius=10, fill=(60, 50, 10) if hl else (24, 22, 62), outline=gold if hl else (70, 70, 130), width=1)
        d.text((x + 71, 226), n, font=font(FONT_B, 14), fill=gold if hl else ink, anchor="mm")
        d.text((x + 71, 244), a, font=font(FONT_R, 10), fill=mute, anchor="mm")
    d.rounded_rectangle([18, 266, 312, 306], radius=10, fill=(24, 22, 62), outline=(70, 70, 130), width=1)
    d.text((30, 272), "CHARTER STATUS", font=font(FONT_B, 8), fill=mute)
    d.text((30, 286), "Conditional, granted Aug. 2026", font=font(FONT_B, 11), fill=ink)
    d.rounded_rectangle([328, 266, 622, 306], radius=10, fill=(24, 22, 62), outline=(70, 70, 130), width=1)
    d.text((340, 272), "LATE NOVEMBER", font=font(FONT_B, 8), fill=mute)
    d.text((340, 286), "WLFI -50%+, USD1 near $0.94", font=font(FONT_B, 11), fill=red)
    d.text((18, 320), "Sources: Senate Banking Committee, CoinDesk, The Block (Dec. 15, 2026). Seals: Wikimedia Commons", font=font(FONT_R, 8.5), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Seal_of_the_United_States_Senate.svg", "license": "CC BY-SA 2.5", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_United_States_Senate.svg", "credit": "Wikimedia Commons (vectorized U.S. Senate seal)"},
        {"file": "Seal_of_the_Office_of_the_Comptroller_of_the_Currency.svg", "license": "Public domain (U.S. government)", "url": "https://commons.wikimedia.org/wiki/File:Seal_of_the_Office_of_the_Comptroller_of_the_Currency.svg", "credit": "Wikimedia Commons"},
        {"file": "Oversight of Prudential Regulators (Dec. 15, 2026)", "license": "Facts cited", "url": "https://www.banking.senate.gov/hearings/oversight-of-prudential-regulators/", "credit": "U.S. Senate Banking Committee"},
        {"file": "CoinDesk, Dec. 15, 2026", "license": "Facts cited", "url": "https://www.coindesk.com/policy/2026/12/15/u-s-senator-warren-previews-next-year-grilling-trump-banking-chief-over-world-liberty", "credit": "CoinDesk"},
        {"file": "The Block, Dec. 15, 2026", "license": "Facts cited", "url": "https://www.theblock.co/news/regulation/2026-12-15-senators-press-occ-over-world-liberty-financial-bank-charter-after-wlfi-token-fall-455693", "credit": "The Block"},
    ], "note": "Editorial board by PlainBTC; seals shown for identification, no endorsement implied."}



def thumb_btc_underwater_supply_dec16():
    """Deep-teal 'underwater' board: K33 share of bitcoin supply held at a loss (60.7% now vs 64.2% Jan. 2015,
    60.6% Feb. 2019, 55.1% 2022) as a 100-cell grid (61 cells below the waterline), bitcoin hourly closes on
    Coinbase Dec. 15 14:00 to Dec. 16 14:00 UTC (frozen JSON tools/data/coinbase-BTCUSD-1h-dec15-16-2026.json)
    with the $43,359.64 low, and Farside ETF tile (-$250.8M on Dec. 15, 4th outflow day). No logos."""
    rows = sorted(json.loads((ROOT / "tools" / "data" / "coinbase-BTCUSD-1h-dec15-16-2026.json").read_text()))
    t0 = datetime(2026, 12, 15, 13, tzinfo=timezone.utc).timestamp(); t1 = datetime(2026, 12, 16, 13, tzinfo=timezone.utc).timestamp()
    rows = [r for r in rows if t0 <= r[0] <= t1]
    ys = [float(r[4]) for r in rows]
    lo_v = min(r[1] for r in rows)
    base = gradient_bg(top=(8, 52, 66), bottom=(3, 14, 24))
    d = Draw(base)
    ink, mute, cyan, aqua, coral, sand = (236, 254, 255), (125, 190, 205), (34, 211, 238), (103, 232, 249), (251, 113, 133), (253, 230, 138)
    d.text((22, 16), "K33 RESEARCH \u00b7 SHARE OF BITCOIN SUPPLY HELD AT A LOSS", font=font(FONT_B, 11), fill=aqua)
    d.text((22, 32), "60.7%", font=font(FONT_B, 46), fill=ink)
    d.text((196, 44), "underwater,", font=font(FONT_B, 15), fill=ink)
    d.text((196, 63), "most since January 2015", font=font(FONT_R, 13), fill=mute)
    # 100-cell grid: cells 0..60 underwater (coral), rest above water
    gx, gy, c, gap = 24, 104, 17, 3
    for i in range(100):
        r_, k = divmod(i, 10)
        x = gx + k * (c + gap); y = gy + (9 - r_) * (c + gap)
        col = (190, 60, 90) if i < 61 else (24, 98, 118)
        d.rounded_rectangle([x, y, x + c, y + c], radius=3, fill=col)
    d.text((gx, gy + 10 * (c + gap) + 4), "Each square = 1% of all bitcoin; red = held at a loss", font=font(FONT_R, 9), fill=mute)
    # past peaks
    px = 238
    d.text((px, 104), "PAST BEAR MARKET PEAKS", font=font(FONT_B, 9), fill=aqua)
    for j, (lab, v, col) in enumerate([("Jan. 2015", 64.2, (148, 163, 184)), ("Feb. 2019", 60.6, (148, 163, 184)), ("2022", 55.1, (148, 163, 184)), ("Now", 60.7, coral)]):
        y = 122 + j * 22
        d.text((px, y + 1), lab, font=font(FONT_B if lab == "Now" else FONT_R, 10), fill=ink)
        d.rounded_rectangle([px + 62, y, px + 62 + v * 1.25, y + 14], radius=4, fill=col)
        d.text((px + 68 + v * 1.25, y + 1), f"{v}%", font=font(FONT_B, 10), fill=ink)
    # price mini chart
    d.rounded_rectangle([436, 18, 622, 156], radius=12, fill=(5, 30, 42), outline=(30, 90, 110), width=1)
    d.text((448, 26), "BTC ON COINBASE, 24 HOURS", font=font(FONT_B, 9), fill=aqua)
    x0, x1, y0, y1 = 448, 610, 48, 128
    vmin, vmax = 43200, 46000
    def Y(v): return y1 - (v - vmin) / (vmax - vmin) * (y1 - y0)
    n = len(ys); pts = [(x0 + (x1 - x0) * i / (n - 1), Y(v)) for i, v in enumerate(ys)]
    d.polygon(pts + [(x1, y1), (x0, y1)], fill=(10, 60, 76))
    d.line(pts, fill=sand, width=3)
    d.line([(x0, Y(lo_v)), (x1, Y(lo_v))], fill=coral, width=1)
    d.text((448, 134), f"low ${lo_v:,.2f}", font=font(FONT_B, 11), fill=coral)
    d.text((610, 134), "Dec. 16", font=font(FONT_R, 9), fill=mute, anchor="ra")
    # tiles
    d.rounded_rectangle([436, 166, 622, 232], radius=12, fill=(5, 30, 42), outline=(30, 90, 110), width=1)
    d.text((448, 174), "SPOT BTC ETFs, TUE DEC. 15", font=font(FONT_B, 9), fill=aqua)
    d.text((448, 190), "-$250.8M", font=font(FONT_B, 24), fill=coral)
    d.text((448, 218), "4th outflow day in a row", font=font(FONT_R, 9), fill=mute)
    d.rounded_rectangle([436, 242, 622, 300], radius=12, fill=(5, 30, 42), outline=(30, 90, 110), width=1)
    d.text((448, 250), "LONG-TERM HOLDERS' SHARE", font=font(FONT_B, 9), fill=aqua)
    d.text((448, 266), "78.5% \u2192 73.7%", font=font(FONT_B, 17), fill=ink)
    d.text((448, 287), "in 10 days (K33)", font=font(FONT_R, 9), fill=mute)
    d.text((238, 216), "Paper losses: coins whose last", font=font(FONT_R, 10), fill=mute)
    d.text((238, 230), "on-chain move was at a higher", font=font(FONT_R, 10), fill=mute)
    d.text((238, 244), "price than today's.", font=font(FONT_R, 10), fill=mute)
    d.text((22, 326), "Data: K33 Research via The Block; Coinbase Exchange BTC-USD candles; Farside Investors. Graphic by PlainBTC", font=font(FONT_R, 9), fill=(110, 160, 175))
    return base, {"kind": "composite", "sources": [
        {"file": "K33 Research, Ahead of the Curve, Dec. 15, 2026", "license": "Facts cited", "url": "https://www.theblock.co/news/markets/2026-12-15-share-bitcoin-supply-held-at-loss-11-year-high-btc-erases-first-weekly-gain-since-october-455632", "credit": "K33 Research via The Block"},
        {"file": "Coinbase Exchange api.exchange.coinbase.com BTC-USD hourly candles", "license": "Public market data", "url": "https://exchange.coinbase.com/trade/BTC-USD", "credit": "Coinbase Exchange"},
        {"file": "Farside Investors: Bitcoin ETF Flow", "license": "Facts cited", "url": "https://farside.co.uk/btc/", "credit": "Farside Investors"},
    ], "note": "Grid, bars and line chart drawn by PlainBTC from the cited data; no logos or photos."}


def thumb_bip363_document_card():
    """Light 'paper' board styled as the BIP 363 header (SHRINCS.md: BIP 363, Status Draft, Assigned 2026-12-15,
    SHA-256, NIST category 1) with the size comparison from the spec (48-byte public key, stateful 548 to 4,615
    bytes, stateless 5,777 bytes, SLH-DSA-SHA2-128s 7,856 bytes) and today's 64-byte Schnorr signature (BIP-340).
    Bitcoin logo from Wikimedia Commons (public domain)."""
    btc = Image.open(fetch("https://upload.wikimedia.org/wikipedia/commons/4/46/Bitcoin.svg", CACHE/"bitcoin-logo.svg")).convert("RGBA")
    base = gradient_bg(top=(250, 246, 236), bottom=(236, 229, 212))
    d = Draw(base)
    ink, mute, green, orange, rule = (30, 32, 38), (100, 96, 88), (21, 128, 61), (194, 102, 10), (205, 196, 176)
    MONO_B = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"; MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
    d.rectangle([0, 0, 8, 360], fill=(247, 147, 26))
    paste_contain(base, btc, (566, 14, 56, 56), pad=1)
    d.text((24, 16), "BITCOIN IMPROVEMENT PROPOSAL \u00b7 bitcoin/bips #2407", font=font(FONT_B, 10), fill=orange)
    d.text((24, 32), "BIP 363: SHRINCS", font=font(FONT_B, 28), fill=ink)
    # header block like the spec
    d.rounded_rectangle([24, 76, 300, 236], radius=8, fill=(255, 253, 247), outline=rule, width=1)
    hdr = [("BIP:", "363"), ("Title:", "SHRINCS, hash-based"), ("", "post-quantum signatures"), ("Status:", "Draft"), ("Type:", "Specification"), ("Assigned:", "2026-12-15"), ("Hash:", "SHA-256 only"), ("Security:", "NIST category 1")]
    for i, (k, v) in enumerate(hdr):
        y = 86 + i * 18
        d.text((36, y), k, font=font(MONO_B, 11), fill=mute)
        d.text((118, y), v, font=font(MONO_B if k in ("BIP:", "Status:") else MONO, 11), fill=green if k == "Status:" else ink)
    # size bars
    d.text((320, 80), "SIGNATURE SIZE, BYTES (FROM THE SPEC)", font=font(FONT_B, 9), fill=orange)
    bars = [("Schnorr today", 64, 64, (120, 113, 108)), ("SHRINCS stateful", 548, 4615, green), ("SHRINCS stateless", 5777, 5777, (22, 101, 52)), ("SLH-DSA-128s", 7856, 7856, (168, 162, 150))]
    sc = 230 / 7856
    for i, (lab, a, b_, col) in enumerate(bars):
        y = 98 + i * 34
        d.text((320, y), lab, font=font(FONT_B, 10), fill=ink)
        if a != b_:
            d.rounded_rectangle([320, y + 14, 320 + b_ * sc, y + 26], radius=3, fill=(187, 222, 196))
        d.rounded_rectangle([320, y + 14, 320 + max(3, a * sc), y + 26], radius=3, fill=col)
        txt = f"{a:,}" if a == b_ else f"{a:,} to {b_:,}"
        d.text((326 + b_ * sc, y + 14), txt, font=font(FONT_B, 10), fill=ink)
    d.text((320, 236), "Public key: 48 bytes", font=font(FONT_R, 10), fill=mute)
    # bottom notes
    d.rounded_rectangle([24, 250, 300, 306], radius=10, fill=(254, 243, 199), outline=(217, 180, 90), width=1)
    d.text((36, 258), "A NUMBER, NOT APPROVAL", font=font(FONT_B, 10), fill=orange)
    d.text((36, 274), "No consensus change, no code in", font=font(FONT_R, 10), fill=ink)
    d.text((36, 288), "bitcoin's software, no activation date", font=font(FONT_R, 10), fill=ink)
    d.rounded_rectangle([320, 250, 620, 306], radius=10, fill=(220, 252, 231), outline=(134, 197, 150), width=1)
    d.text((332, 258), "STATEFUL PATH NEEDS A COUNTER", font=font(FONT_B, 10), fill=green)
    d.text((332, 274), "Reusing a one-time key permits forgeries;", font=font(FONT_R, 10), fill=ink)
    d.text((332, 288), "the stateless backup needs no counter", font=font(FONT_R, 10), fill=ink)
    d.text((24, 322), "Sources: SHRINCS BIP 363 spec; bitcoin/bips #2407; BIP-340 \u00b7 Bitcoin logo: Wikimedia Commons, public domain", font=font(FONT_R, 8), fill=mute)
    return base, {"kind": "diagram", "sources": [
        {"file": "Bitcoin.svg", "license": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Bitcoin.svg", "credit": "Bitcoin logo"},
        {"file": "SHRINCS BIP 363 specification", "license": "CC0-1.0 OR MIT (facts cited)", "url": "https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md", "credit": "conduition and co-authors"},
        {"file": "bitcoin/bips pull request #2407", "license": "Facts cited", "url": "https://github.com/bitcoin/bips/pull/2407", "credit": "bitcoin/bips"},
        {"file": "BIP-340", "license": "Facts cited", "url": "https://github.com/bitcoin/bips/blob/master/bip-0340.mediawiki", "credit": "BIP-340"},
    ], "note": "Editorial document-style diagram by PlainBTC; logo for identification only."}


def thumb_btc_rebound_etf_outflows_dec17():
    rows = sorted(json.loads((ROOT / "tools" / "data" / "coinbase-BTCUSD-1h-dec16-17-2026.json").read_text()))[-48:]
    ys = [float(r[4]) for r in rows]
    lo_v = min(float(r[1]) for r in rows)
    hi_v = max(float(r[2]) for r in rows)

    base = gradient_bg(top=(16, 26, 22), bottom=(10, 16, 15))
    d = Draw(base)
    ink, mute, green, bright, coral, amber = (241, 245, 249), (148, 163, 184), (34, 197, 94), (134, 239, 172), (248, 113, 113), (251, 191, 36)
    d.rectangle([0, 0, 640, 5], fill=green)
    d.text((22, 16), "BITCOIN REBOUND vs. ETF OUTFLOWS · DEC. 17, 2026", font=font(FONT_B, 10), fill=bright)
    d.text((22, 32), "$46,444 peak", font=font(FONT_B, 34), fill=ink)
    d.text((306, 46), "+9.4% off Dec. 16 low", font=font(FONT_B, 13), fill=green)

    d.rounded_rectangle([22, 82, 392, 312], radius=12, fill=(14, 34, 27), outline=(34, 88, 64), width=1)
    d.text((34, 92), "BTC-USD ON COINBASE (48 HOURS, HOURLY)", font=font(FONT_B, 9), fill=bright)
    x0, x1, y0, y1 = 38, 376, 122, 268
    vmin, vmax = 42000, 46800
    def Y(v): return y1 - (v - vmin) / (vmax - vmin) * (y1 - y0)
    n = len(ys)
    pts = [(x0 + (x1 - x0) * i / (n - 1), Y(v)) for i, v in enumerate(ys)]
    d.polygon(pts + [(x1, y1), (x0, y1)], fill=(19, 62, 45))
    d.line(pts, fill=green, width=3)
    d.line([(x0, Y(hi_v)), (x1, Y(hi_v))], fill=(74, 222, 128), width=1)
    d.line([(x0, Y(lo_v)), (x1, Y(lo_v))], fill=coral, width=1)
    d.text((38, 278), "Low $" + f"{lo_v:,.0f} (Dec. 16)", font=font(FONT_B, 11), fill=coral)
    d.text((376, 278), "Peak $" + f"{hi_v:,.2f}", font=font(FONT_B, 11), fill=bright, anchor="ra")

    d.rounded_rectangle([408, 82, 618, 190], radius=12, fill=(28, 25, 18), outline=(120, 90, 30), width=1)
    d.text((422, 92), "24H CRYPTO LIQUIDATIONS", font=font(FONT_B, 9), fill=amber)
    d.text((422, 108), ">$500M", font=font(FONT_B, 30), fill=ink)
    d.text((422, 146), "$374.3M shorts · $131.4M longs", font=font(FONT_B, 10), fill=amber)
    d.text((422, 164), "Nearly 95,000 traders (CoinGlass)", font=font(FONT_R, 10), fill=mute)

    d.rounded_rectangle([408, 202, 618, 312], radius=12, fill=(36, 18, 22), outline=(136, 48, 60), width=1)
    d.text((422, 212), "SPOT BTC ETFs · 5-DAY OUTFLOW", font=font(FONT_B, 9), fill=coral)
    d.text((422, 228), "-$1.064B", font=font(FONT_B, 30), fill=coral)
    d.text((422, 266), "Holdings: 1.20M BTC (19-mo low)", font=font(FONT_B, 10), fill=ink)
    d.text((422, 284), "Fidelity + BlackRock = 92% of exits", font=font(FONT_R, 10), fill=mute)

    d.text((22, 326), "Data: Coinbase Exchange BTC-USD candles; CoinGlass via The Block; SoSoValue & CryptoQuant. Graphic by PlainBTC", font=font(FONT_R, 9), fill=(120, 150, 138))
    return base, {"kind": "composite", "sources": [
        {"file": "Coinbase Exchange BTC-USD hourly candles", "license": "Public market data", "url": "https://exchange.coinbase.com/trade/BTC-USD", "credit": "Coinbase Exchange"},
        {"file": "CoinGlass liquidation data via The Block", "license": "Facts cited", "url": "https://www.theblock.co/news/markets/2026-12-17-bitcoin-rebounds-above-45000-24-hour-liquidations-top-500-million-455966", "credit": "The Block / CoinGlass"},
        {"file": "SoSoValue & CryptoQuant ETF flow data via Bitcoin.com News", "license": "Facts cited", "url": "https://news.bitcoin.com/bitcoin-etf/bitcoin-etf-outflows-hit-1-06b-holdings-sink-19-month-low/", "credit": "SoSoValue / CryptoQuant"},
    ], "note": "Chart and tiles drawn by PlainBTC from cited market data; no logos or photos."}


def thumb_coinbase_ishares_base_dec17():
    base = gradient_bg(top=(246, 249, 255), bottom=(228, 238, 255))
    d = Draw(base)
    blue, ink, mute, border = (0, 82, 255), (15, 23, 42), (71, 85, 105), (191, 211, 255)
    d.rectangle([0, 0, 640, 8], fill=blue)
    d.rounded_rectangle([24, 22, 168, 46], radius=12, fill=blue)
    d.text((96, 34), "COINBASE ON BASE", font=font(FONT_B, 10), fill=(255, 255, 255), anchor="mm")
    d.text((182, 28), "TOKENIZED ETFs · DEC. 2026", font=font(FONT_B, 10), fill=blue)

    d.text((24, 54), "11 BlackRock iShares ETF Tokens", font=font(FONT_B, 28), fill=ink)
    d.text((24, 90), "Backed 1:1 by ETF shares in trust · 24/7 Base DeFi · Eligible non-U.S. users", font=font(FONT_R, 12), fill=mute)

    cards = [
        ("IVVc", "S&P 500", "iShares Core S&P 500", (0, 82, 255)),
        ("IBITc", "Bitcoin", "iShares Bitcoin Trust", (247, 147, 26)),
        ("IAUc", "Gold", "iShares Gold Trust", (180, 130, 18)),
        ("TLTc", "Treasuries", "20+ Yr Treasury Bond", (15, 118, 110)),
    ]
    cw, gap = 140, 10
    for i, (tkr, cat, sub, col) in enumerate(cards):
        x = 24 + i * (cw + gap)
        d.rounded_rectangle([x, 120, x + cw, 236], radius=12, fill=(255, 255, 255), outline=border, width=1)
        d.rounded_rectangle([x, 120, x + cw, 128], radius=4, fill=col)
        d.text((x + 12, 140), tkr, font=font(FONT_B, 24), fill=ink)
        d.text((x + 12, 174), cat, font=font(FONT_B, 12), fill=col)
        d.text((x + 12, 194), sub, font=font(FONT_R, 9), fill=mute)
        d.text((x + 12, 212), "1:1 ETF-backed", font=font(FONT_B, 9), fill=(100, 116, 139))

    d.rounded_rectangle([24, 252, 336, 312], radius=10, fill=(255, 255, 255), outline=border, width=1)
    d.text((38, 260), "+7 MORE iSHARES FUNDS ON BASE", font=font(FONT_B, 10), fill=blue)
    d.text((38, 278), "Nasdaq 100, global stocks, AI/tech, chips, silver & T-bills", font=font(FONT_R, 10), fill=ink)
    d.text((38, 294), "Self-custody wallets · Aerodrome, 0x, LiFi, KyberSwap", font=font(FONT_R, 9), fill=mute)

    d.rounded_rectangle([348, 252, 616, 312], radius=10, fill=(15, 23, 42), outline=(30, 41, 59), width=1)
    d.text((362, 260), "BASE TOKENIZED STOCKS SO FAR", font=font(FONT_B, 9), fill=(147, 197, 253))
    d.text((362, 276), "$11B+ DEX volume", font=font(FONT_B, 18), fill=(255, 255, 255))
    d.text((362, 298), "200+ U.S. stocks since Aug. 2026", font=font(FONT_R, 9), fill=(148, 163, 184))

    d.text((24, 326), "Sources: Coinbase announcement via Unchained & The Inference, Dec. 17, 2026 · Graphic by PlainBTC", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "diagram", "sources": [
        {"file": "Coinbase Base iShares ETF tokens announcement via Unchained", "license": "Facts cited", "url": "https://unchainedcrypto.com/coinbase-puts-sp-500-gold-and-bitcoin-etf-exposure-on-base-with-tokens-tied-to-11-ishares-etfs/", "credit": "Unchained / Coinbase"},
        {"file": "The Inference coverage of Coinbase Base tokens", "license": "Facts cited", "url": "https://theinference.org/article/sec-proposes-first-customer-protection-rule-for-crypto-held-at-broker-dealers", "credit": "The Inference"},
    ], "note": "Editorial ticker and mechanics graphic by PlainBTC from cited facts; no logos or photos."}




def thumb_boj_rate_hike_btc_dec18():
    base = gradient_bg(top=(252, 247, 240), bottom=(242, 234, 224))
    d = Draw(base)
    crimson, navy, ink, mute, border = (196, 38, 45), (22, 34, 56), (20, 24, 34), (88, 96, 112), (218, 206, 192)
    d.rectangle([0, 0, 640, 8], fill=crimson)
    # Japanese editorial pill
    d.rounded_rectangle([24, 22, 212, 46], radius=12, fill=crimson)
    d.text((118, 34), "BANK OF JAPAN · 31-YR HIGH", font=font(FONT_B, 10), fill=(255, 255, 255), anchor="mm")
    d.text((226, 28), "DEC. 18, 2026 · 7-2 VOTE", font=font(FONT_B, 10), fill=navy)

    d.text((24, 56), "BOJ Hikes to 1.50%", font=font(FONT_B, 34), fill=ink)
    d.text((24, 98), "Third hike of 2026 (first 3-hike year since 1989) as BTC slips under $44K", font=font(FONT_R, 12), fill=mute)

    # Left panel: BOJ 2026 rate staircase
    d.rounded_rectangle([24, 126, 366, 310], radius=12, fill=(255, 255, 255), outline=border, width=1)
    d.text((38, 136), "BOJ POLICY RATE IN 2026 (3 HIKES, +75 BPS)", font=font(FONT_B, 9), fill=navy)
    steps = [("Start '26", 0.75, (148, 163, 184)), ("Jun", 1.00, (100, 116, 139)), ("Sep", 1.25, (30, 58, 138)), ("Dec 18", 1.50, crimson)]
    bx0, bw, gap = 46, 62, 16
    base_y = 278
    for i, (lbl, val, col) in enumerate(steps):
        x = bx0 + i * (bw + gap)
        bh = int((val / 1.65) * 112)
        d.rounded_rectangle([x, base_y - bh, x + bw, base_y], radius=6, fill=col)
        d.text((x + bw // 2, base_y - bh - 16), f"{val:.2f}%", font=font(FONT_B, 12), fill=col if i == 3 else ink, anchor="mm")
        d.text((x + bw // 2, base_y + 14), lbl, font=font(FONT_B, 10), fill=mute, anchor="mm")

    # Right top panel: BTC dip
    d.rounded_rectangle([382, 126, 616, 212], radius=12, fill=navy, outline=(40, 56, 86), width=1)
    d.text((396, 136), "BITCOIN ON COINBASE (DEC. 18)", font=font(FONT_B, 9), fill=(147, 197, 253))
    d.text((396, 152), "$43,774 low", font=font(FONT_B, 25), fill=(255, 255, 255))
    d.text((396, 186), "Down from $46,444 Thu. peak", font=font(FONT_R, 10), fill=(203, 213, 225))

    # Right bottom panel: 6-day ETF outflows
    d.rounded_rectangle([382, 224, 616, 310], radius=12, fill=(254, 242, 242), outline=(248, 180, 180), width=1)
    d.text((396, 234), "U.S. SPOT BTC ETFs · 6-DAY STREAK", font=font(FONT_B, 9), fill=crimson)
    d.text((396, 250), "-$1.153B", font=font(FONT_B, 25), fill=crimson)
    d.text((396, 284), "-$89.4M Dec. 17 · ETH ETFs +$49.2M", font=font(FONT_R, 10), fill=ink)

    d.text((24, 326), "Sources: Bank of Japan, Reuters, Coinbase Exchange, Farside Investors (Dec. 18, 2026) · Graphic by PlainBTC", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "composite", "sources": [
        {"file": "Bank of Japan Dec. 18, 2026 policy rate decision via Reuters & Kyodo", "license": "Facts cited", "url": "https://english.kyodonews.net/articles/-/94956", "credit": "Kyodo News / Reuters"},
        {"file": "Coinbase Exchange BTC-USD hourly candles", "license": "Public market data", "url": "https://exchange.coinbase.com/trade/BTC-USD", "credit": "Coinbase Exchange"},
        {"file": "Farside Investors US spot Bitcoin and Ethereum ETF flow tables", "license": "Facts cited", "url": "https://farside.co.uk/bitcoin-etf-flow-all-data/", "credit": "Farside Investors"},
    ], "note": "Editorial rate-step and market-data graphic by PlainBTC from cited sources; no logos or photos."}


def thumb_cleanspark_btc_texas_dec18():
    base = gradient_bg(top=(18, 21, 28), bottom=(11, 14, 20))
    d = Draw(base)
    amber, cyan, ink, mute = (245, 158, 11), (56, 189, 248), (248, 250, 252), (148, 163, 184)
    d.rectangle([0, 0, 640, 6], fill=amber)
    d.rounded_rectangle([24, 20, 198, 44], radius=12, fill=(48, 34, 12), outline=amber, width=1)
    d.text((111, 32), "CLEANSPARK (CLSK)", font=font(FONT_B, 10), fill=amber, anchor="mm")
    d.text((212, 26), "TREASURY SALE + TEXAS POWER · DEC. 2026", font=font(FONT_B, 10), fill=cyan)

    d.text((24, 54), "7,442 BTC Sold for $372M", font=font(FONT_B, 31), fill=ink)
    d.text((24, 92), "Miner funds Texas AI data center buildout after 585 MW ERCOT approval", font=font(FONT_R, 12), fill=mute)

    # Left card: Bitcoin treasury shift
    d.rounded_rectangle([24, 122, 314, 310], radius=12, fill=(28, 24, 18), outline=(130, 88, 24), width=1)
    d.text((40, 134), "BITCOIN TREASURY (SINCE SEPT. 30)", font=font(FONT_B, 9), fill=amber)
    d.text((40, 154), "7,442 BTC sold", font=font(FONT_B, 24), fill=ink)
    d.text((40, 186), "~$372M gross (~$49,990 / BTC avg.)", font=font(FONT_B, 11), fill=amber)
    d.line([(40, 212), (298, 212)], fill=(70, 54, 30), width=1)
    d.text((40, 224), "REMAINING AS OF DEC. 15", font=font(FONT_B, 9), fill=mute)
    d.text((40, 240), "7,543 BTC", font=font(FONT_B, 22), fill=ink)
    d.text((40, 270), "Down 44% from 13,530 BTC on Sept. 30", font=font(FONT_R, 10), fill=mute)
    d.text((40, 286), "Hedged with ~$45,000 put protection", font=font(FONT_B, 10), fill=(253, 224, 71))

    # Right card: ERCOT 585 MW power
    d.rounded_rectangle([330, 122, 616, 310], radius=12, fill=(14, 28, 40), outline=(34, 102, 148), width=1)
    d.text((346, 134), "ERCOT FINAL BASE LOAD APPROVAL", font=font(FONT_B, 9), fill=cyan)
    d.text((346, 154), "585 MW", font=font(FONT_B, 28), fill=ink)
    d.text((484, 166), "Texas campuses", font=font(FONT_B, 12), fill=cyan)
    # Two site rows
    d.rounded_rectangle([346, 198, 600, 240], radius=8, fill=(20, 40, 58), outline=(42, 110, 156), width=1)
    d.text((358, 206), "Sealy, TX", font=font(FONT_B, 11), fill=ink)
    d.text((588, 206), "285 MW", font=font(FONT_B, 12), fill=cyan, anchor="ra")
    d.text((358, 222), "Initial energization: mid-2027", font=font(FONT_R, 9), fill=mute)

    d.rounded_rectangle([346, 250, 600, 294], radius=8, fill=(20, 40, 58), outline=(42, 110, 156), width=1)
    d.text((358, 258), "Brazoria, TX", font=font(FONT_B, 11), fill=ink)
    d.text((588, 258), "300 MW", font=font(FONT_B, 12), fill=cyan, anchor="ra")
    d.text((358, 274), "Year-end 2027 (+300 MW studied mid-2028)", font=font(FONT_R, 9), fill=mute)

    d.text((24, 326), "Source: CleanSpark press release (PR Newswire) & Bitcoin Magazine, Dec. 17, 2026 · Graphic by PlainBTC", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "diagram", "sources": [
        {"file": "CleanSpark Dec. 17, 2026 press release (PR Newswire)", "license": "Facts cited", "url": "https://investors.cleanspark.com/news/news-details/2026/CleanSpark-Announces-Key-Texas-Power-Milestone-and-Strategic-Monetization-of-Bitcoin/", "credit": "CleanSpark, Inc."},
        {"file": "Bitcoin Magazine coverage of CleanSpark BTC sale", "license": "Facts cited", "url": "https://bitcoinmagazine.com/news/cleanspark-clsk-sells-7442-bitcoin", "credit": "Bitcoin Magazine"},
    ], "note": "Editorial treasury and Texas power capacity graphic by PlainBTC from cited company disclosures; no logos or photos."}



def thumb_btc_below_46k_etf_outflows_dec21():
    """Deep slate-teal editorial board: weekly US spot Bitcoin ETF outflows (-$902.4M),
    5-day bar chart (Dec. 14-18, Farside Investors), BTC dipping below $46,000, and Ether ETFs +$47.7M."""
    base = gradient_bg(top=(16, 25, 35), bottom=(10, 17, 26))
    d = Draw(base)
    coral = (248, 113, 113)
    emerald = (52, 211, 153)
    amber = (245, 158, 11)
    ink = (248, 250, 252)
    mute = (148, 163, 184)
    card_bg = (24, 36, 51)
    card_bd = (42, 62, 86)

    d.rectangle([0, 0, 640, 6], fill=coral)
    d.rounded_rectangle([24, 20, 186, 44], radius=12, fill=(56, 24, 28), outline=coral, width=1)
    d.text((105, 32), "MARKETS · DEC 21, 2026", font=font(FONT_B, 9), fill=(252, 165, 165), anchor="mm")
    d.text((200, 26), "US SPOT BITCOIN ETFs · WEEKLY FLOWS", font=font(FONT_B, 10), fill=amber)

    # Left column: Big headline stat + 2 mini cards
    d.text((24, 56), "-$902.4M", font=font(FONT_B, 42), fill=coral)
    d.text((24, 108), "Weekly US spot BTC ETF outflow", font=font(FONT_B, 13), fill=ink)
    d.text((24, 128), "BTC slips below $46,000 on Monday", font=font(FONT_R, 11), fill=mute)

    d.rounded_rectangle([24, 156, 288, 224], radius=10, fill=card_bg, outline=card_bd, width=1)
    d.text((38, 166), "TOP FUND REDEMPTIONS", font=font(FONT_B, 9), fill=mute)
    d.text((38, 182), "IBIT -$433.2M  ·  FBTC -$394.7M", font=font(FONT_B, 12), fill=ink)
    d.text((38, 202), "Nearly 92% of weekly net outflows", font=font(FONT_R, 10), fill=(252, 165, 165))

    d.rounded_rectangle([24, 236, 288, 304], radius=10, fill=(14, 38, 34), outline=(30, 110, 88), width=1)
    d.text((38, 246), "SPOT ETHER ETFs (DEC 14-18)", font=font(FONT_B, 9), fill=emerald)
    d.text((38, 262), "+$47.7M net inflow", font=font(FONT_B, 14), fill=ink)
    d.text((38, 282), "Ends an 11-week outflow streak", font=font(FONT_R, 10), fill=(167, 243, 208))

    # Right column: 5-day ETF flow bar chart panel
    d.rounded_rectangle([306, 56, 616, 304], radius=12, fill=card_bg, outline=card_bd, width=1)
    d.text((322, 68), "DAILY NET FLOWS (DEC 14 TO DEC 18)", font=font(FONT_B, 9), fill=mute)

    # Draw bars directly with Pillow for ultra-crisp scaling at both 1x and 1.875x
    days = [("Mon", -293.2), ("Tue", -250.8), ("Wed", -281.6), ("Thu", -89.4), ("Fri", 12.6)]
    zero_y = 114
    d.line([(322, zero_y), (600, zero_y)], fill=(100, 116, 139), width=1)
    scale = 152.0 / 300.0  # 300M -> 152px
    for i, (day_lbl, val) in enumerate(days):
        bx0 = 330 + i * 54
        bx1 = bx0 + 36
        if val < 0:
            bh = max(4, round(abs(val) * scale))
            d.rounded_rectangle([bx0, zero_y, bx1, zero_y + bh], radius=4, fill=(239, 68, 68))
            d.text(((bx0 + bx1) // 2, zero_y + bh + 6), "-%.0f" % abs(val), font=font(FONT_B, 9), fill=(252, 165, 165), anchor="ma")
        else:
            bh = max(6, round(val * scale))
            d.rounded_rectangle([bx0, zero_y - bh, bx1, zero_y], radius=4, fill=(16, 185, 129))
            d.text(((bx0 + bx1) // 2, zero_y - bh - 12), "+%.1f" % val, font=font(FONT_B, 9), fill=(110, 231, 183), anchor="ma")
        d.text(((bx0 + bx1) // 2, 282), day_lbl, font=font(FONT_B, 10), fill=ink, anchor="ma")

    d.text((24, 326), "Sources: Farside Investors, Cointelegraph, Kraken BTC/USD (Dec. 21, 2026) · Graphic by PlainBTC", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "diagram", "sources": [
        {"file": "Farside Investors US spot Bitcoin and Ether ETF flow tables", "license": "Facts cited", "url": "https://farside.co.uk/btc/", "credit": "Farside Investors"},
        {"file": "Kraken OHLC XBTUSD interval=60", "license": "Kraken public API", "url": "https://docs.kraken.com/api/docs/rest-api/get-ohlc-data", "credit": "Kraken"},
    ], "note": "Editorial ETF flow and market-data graphic by PlainBTC from cited sources; no logos or photos."}


def thumb_strategy_1500_btc_strc_dec21():
    """Crisp light corporate-filing financial board: Strategy SEC Form 8-K (Dec. 21, 2026),
    showing $629.5M MSTR stock-sale proceeds split across $328.3M STRC buybacks, $232.9M USD Cash,
    and $68.3M (1,500 BTC) purchase, plus 855,000 BTC treasury badge."""
    base = gradient_bg(top=(243, 246, 251), bottom=(233, 238, 247))
    d = Draw(base)
    navy = (15, 23, 42)
    slate = (71, 85, 105)
    mute = (100, 116, 139)
    orange = (247, 147, 26)
    teal = (13, 148, 136)
    blue = (59, 130, 246)
    border = (203, 213, 225)

    d.rectangle([0, 0, 640, 6], fill=orange)
    d.rounded_rectangle([24, 18, 212, 42], radius=12, fill=(15, 23, 42))
    d.text((118, 30), "SEC FORM 8-K · DEC 21, 2026", font=font(FONT_B, 9), fill=(253, 186, 116), anchor="mm")
    d.text((226, 24), "STRATEGY INC. (MSTR) · WEEKLY CAPITAL ALLOCATION", font=font(FONT_B, 10), fill=slate)

    d.text((24, 52), "$629.5M Raised via MSTR Sales", font=font(FONT_B, 28), fill=navy)
    d.text((24, 86), "10.93M Class A shares sold Dec. 14 to Dec. 20: STRC buybacks took 52%", font=font(FONT_R, 11), fill=slate)

    # Horizontal stacked allocation bar card
    d.rounded_rectangle([24, 112, 616, 200], radius=12, fill=(255, 255, 255), outline=border, width=1)
    bar_x0, bar_x1, bar_y0, bar_y1 = 40, 600, 128, 158
    total_w = bar_x1 - bar_x0
    w_strc = round(total_w * (328.3 / 629.5))
    w_cash = round(total_w * (232.9 / 629.5))
    w_btc = total_w - w_strc - w_cash
    d.rectangle([bar_x0, bar_y0, bar_x0 + w_strc, bar_y1], fill=teal)
    d.rectangle([bar_x0 + w_strc + 2, bar_y0, bar_x0 + w_strc + w_cash, bar_y1], fill=blue)
    d.rectangle([bar_x0 + w_strc + w_cash + 2, bar_y0, bar_x1, bar_y1], fill=orange)

    d.text((bar_x0 + w_strc // 2, 143), "STRC $328.3M (52%)", font=font(FONT_B, 10), fill=(255, 255, 255), anchor="mm")
    d.text((bar_x0 + w_strc + w_cash // 2, 143), "Cash $232.9M (37%)", font=font(FONT_B, 10), fill=(255, 255, 255), anchor="mm")
    d.text((bar_x0 + w_strc + w_cash + w_btc // 2, 143), "BTC", font=font(FONT_B, 10), fill=(255, 255, 255), anchor="mm")

    # Legend row inside white card
    d.rectangle([40, 172, 50, 182], fill=teal)
    d.text((56, 171), "3.53M STRC repurchased", font=font(FONT_R, 10), fill=navy)
    d.rectangle([232, 172, 242, 182], fill=blue)
    d.text((248, 171), "$232.9M added to USD Cash", font=font(FONT_R, 10), fill=navy)
    d.rectangle([442, 172, 452, 182], fill=orange)
    d.text((458, 171), "1,500 BTC ($68.3M)", font=font(FONT_B, 10), fill=navy)

    # Bottom 3 KPI tiles
    kpis = [
        ("TOTAL HOLDINGS", "855,000 BTC", "$64.42B cost ($75,340 avg)", orange),
        ("WEEKLY BTC BUY", "1,500 BTC", "$45,551 avg (3x prior 500)", navy),
        ("USD LIQUIDITY", "$4.74B", "$3.66B Reserve + $1.08B Cash", teal),
    ]
    for i, (lbl, val, sub, col) in enumerate(kpis):
        x0 = 24 + i * 200
        x1 = x0 + 190
        d.rounded_rectangle([x0, 214, x1, 310], radius=12, fill=(255, 255, 255), outline=border, width=1)
        d.text((x0 + 14, 224), lbl, font=font(FONT_B, 9), fill=mute)
        d.text((x0 + 14, 244), val, font=font(FONT_B, 21), fill=col)
        d.text((x0 + 14, 282), sub, font=font(FONT_R, 9), fill=slate)

    d.text((24, 326), "Source: Strategy Inc. SEC Form 8-K filed Dec. 21, 2026 · Graphic by PlainBTC", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "diagram", "sources": [
        {"file": "Strategy Inc. SEC Form 8-K (Dec. 21, 2026)", "license": "Facts cited", "url": "https://www.stocktitan.net/sec-filings/MSTR/8-k-strategy-inc-reports-material-event-fedf6d19a145.html", "credit": "Strategy Inc. / SEC EDGAR"},
    ], "note": "Editorial capital-allocation and treasury graphic by PlainBTC from cited SEC Form 8-K filing; no logos or photos."}



def thumb_bitmine_5pct_eth_dec21():
    """Deep indigo-violet Ethereum editorial board: Bitmine hits 5.00% of ETH supply
    (6,115,953 ETH), ends 76-week buying streak, ~$11B paper loss vs $20B cost, 5.23M ETH staked."""
    base = gradient_bg(top=(24, 19, 52), bottom=(12, 10, 30))
    d = Draw(base)
    violet = (139, 92, 246)
    lavender = (165, 180, 252)
    rose = (248, 113, 113)
    emerald = (52, 211, 153)
    ink = (248, 250, 252)
    mute = (148, 163, 184)
    card_bg = (34, 28, 70)
    card_bd = (68, 56, 128)

    d.rectangle([0, 0, 640, 6], fill=violet)
    d.rounded_rectangle([24, 18, 188, 42], radius=12, fill=(49, 36, 98), outline=violet, width=1)
    d.text((106, 30), "MARKETS · DEC 21, 2026", font=font(FONT_B, 9), fill=lavender, anchor="mm")
    d.text((202, 24), "BITMINE (BMNR) · ETHEREUM TREASURY MILESTONE", font=font(FONT_B, 10), fill=lavender)

    # Left column: 5.00% headline + 2 stat cards
    d.text((24, 54), "5.00%", font=font(FONT_B, 46), fill=lavender)
    d.text((196, 66), "of ETH", font=font(FONT_B, 18), fill=ink)
    d.text((196, 88), "supply", font=font(FONT_R, 14), fill=mute)
    d.text((24, 110), "6,115,953 ETH · 76-week buying streak ends", font=font(FONT_B, 12), fill=ink)

    d.rounded_rectangle([24, 140, 314, 214], radius=10, fill=(48, 22, 34), outline=(127, 45, 58), width=1)
    d.text((38, 150), "EST. UNREALIZED LOSS (DROPSTAB)", font=font(FONT_B, 9), fill=(252, 165, 165))
    d.text((38, 166), "~$11B paper loss", font=font(FONT_B, 18), fill=rose)
    d.text((38, 192), "$9.3B value vs ~$20B cost (no sales)", font=font(FONT_R, 10), fill=(254, 202, 202))

    d.rounded_rectangle([24, 226, 314, 300], radius=10, fill=(14, 42, 40), outline=(28, 115, 92), width=1)
    d.text((38, 236), "STAKED VIA MAVAN & PARTNERS", font=font(FONT_B, 9), fill=emerald)
    d.text((38, 252), "5.23M ETH (85%)", font=font(FONT_B, 18), fill=ink)
    d.text((38, 278), "$206M/yr now · up to $240M/yr full", font=font(FONT_R, 10), fill=(167, 243, 208))

    # Right column: Final 3 weekly buys bar panel
    d.rounded_rectangle([332, 56, 616, 300], radius=12, fill=card_bg, outline=card_bd, width=1)
    d.text((348, 70), "FINAL 3 WEEKLY ETH BUYS", font=font(FONT_B, 10), fill=lavender)
    d.text((348, 86), "Slowing into self-imposed 5% cap", font=font(FONT_R, 9), fill=mute)

    bars = [("Dec 6", 8623, (129, 140, 248)), ("Dec 13", 7578, (139, 92, 246)), ("Dec 20", 6548, (192, 132, 252))]
    by = 258
    d.line([(348, by), (600, by)], fill=(99, 102, 241), width=1)
    for i, (lbl, val, col) in enumerate(bars):
        bx0 = 362 + i * 82
        bx1 = bx0 + 50
        bh = round((val / 9500.0) * 130)
        d.rounded_rectangle([bx0, by - bh, bx1, by], radius=5, fill=col)
        d.text(((bx0 + bx1) // 2, by - bh - 14), f"{val:,}", font=font(FONT_B, 10), fill=ink, anchor="ma")
        d.text(((bx0 + bx1) // 2, by + 10), lbl, font=font(FONT_B, 10), fill=lavender if i == 2 else mute, anchor="ma")

    d.text((24, 326), "Sources: Bitmine statement, CoinDesk/DropsTab, The Block (Dec. 21, 2026) · Graphic by PlainBTC", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "diagram", "sources": [
        {"file": "Bitmine Immersion Technologies Dec. 21, 2026 treasury update", "license": "Facts cited", "url": "https://www.theblock.co/news/markets/2026-12-21-tom-lees-bitmine-reaches-5-of-ethereum-supply-goal-after-17-months-of-relentless-buying-456310", "credit": "Bitmine / The Block"},
        {"file": "DropsTab ETH cost-basis estimate via CoinDesk", "license": "Facts cited", "url": "https://www.coindesk.com/business/2026/12/21/bitmine-s-eth-buying-spree-is-done-tom-lee-says-leaving-firm-with-usd11-billion-in-paper-loss", "credit": "CoinDesk / DropsTab"},
    ], "note": "Editorial Ethereum treasury graphic by PlainBTC from cited disclosures; no logos or photos."}


def thumb_coinbase_kakao_pay_krw_dec21():
    """Warm cream, Kakao-gold, and Coinbase-cobalt editorial board: Kakao Pay (43M users)
    and Coinbase/Base partner on a Korean won (KRW) stablecoin for 24/7 global settlement."""
    base = gradient_bg(top=(254, 250, 238), bottom=(245, 239, 220))
    d = Draw(base)
    cblue = (0, 82, 255)
    kgold = (217, 155, 0)
    kbg = (254, 240, 138)
    navy = (15, 23, 42)
    slate = (71, 85, 105)
    mute = (100, 116, 139)

    d.rectangle([0, 0, 640, 7], fill=cblue)
    d.rounded_rectangle([24, 18, 198, 42], radius=12, fill=navy)
    d.text((111, 30), "ADOPTION · DEC 21, 2026", font=font(FONT_B, 9), fill=kbg, anchor="mm")
    d.text((212, 24), "SOUTH KOREA · CROSS-BORDER STABLECOIN DEAL", font=font(FONT_B, 10), fill=cblue)

    d.text((24, 52), "Coinbase + Kakao Pay", font=font(FONT_B, 30), fill=navy)
    d.text((24, 88), "Exploring a Korean Won (KRW) stablecoin for 24/7 global payments", font=font(FONT_R, 12), fill=slate)

    # Two-node bridge diagram
    d.rounded_rectangle([24, 118, 268, 218], radius=12, fill=(255, 255, 255), outline=kgold, width=2)
    d.rounded_rectangle([36, 128, 130, 148], radius=8, fill=kbg)
    d.text((83, 138), "KAKAO PAY", font=font(FONT_B, 9), fill=navy, anchor="mm")
    d.text((36, 156), "43M Users", font=font(FONT_B, 22), fill=navy)
    d.text((36, 186), "Korea superapp payments", font=font(FONT_R, 10), fill=slate)

    # Bridge arrow pill in center
    d.line([(268, 168), (372, 168)], fill=cblue, width=3)
    d.rounded_rectangle([286, 152, 354, 184], radius=14, fill=cblue)
    d.text((320, 168), "KRW", font=font(FONT_B, 13), fill=(255, 255, 255), anchor="mm")

    d.rounded_rectangle([372, 118, 616, 218], radius=12, fill=(239, 246, 255), outline=cblue, width=2)
    d.rounded_rectangle([384, 128, 514, 148], radius=8, fill=cblue)
    d.text((449, 138), "COINBASE · BASE", font=font(FONT_B, 9), fill=(255, 255, 255), anchor="mm")
    d.text((384, 156), "24/7 Onchain", font=font(FONT_B, 22), fill=cblue)
    d.text((384, 186), "Settles in seconds globally", font=font(FONT_R, 10), fill=slate)

    # Bottom 3 status cards
    tiles = [
        ("ISSUER & LAUNCH", "Not Named Yet", "Pending Korea law"),
        ("FSC DRAFT BILL", "Bank-Majority", "Fintech top single stake"),
        ("2026 PARTNERS", "Circle · Netmarble", "KB Financial · Fireblocks"),
    ]
    for i, (k, v, sub) in enumerate(tiles):
        x0 = 24 + i * 200
        d.rounded_rectangle([x0, 234, x0 + 190, 306], radius=10, fill=(255, 255, 255), outline=(218, 212, 194), width=1)
        d.text((x0 + 12, 244), k, font=font(FONT_B, 8), fill=mute)
        d.text((x0 + 12, 260), v, font=font(FONT_B, 14), fill=navy)
        d.text((x0 + 12, 282), sub, font=font(FONT_R, 10), fill=slate)

    d.text((24, 326), "Sources: The Block, CoinMarketCap, CoinReporter (Dec. 21, 2026) · Graphic by PlainBTC", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "diagram", "sources": [
        {"file": "Kakao Pay & Coinbase Dec. 21, 2026 announcement via The Block", "license": "Facts cited", "url": "https://www.theblock.co/news/business/2026-12-21-kakao-pay-coinbase-won-stablecoin-456255", "credit": "The Block"},
        {"file": "CoinReporter Dec. 21, 2026 report on Kakao Pay 43M users", "license": "Facts cited", "url": "https://www.coinreporter.io/2026/12/kakao-pay-coinbase-won-backed-stablecoin-payments/", "credit": "CoinReporter"},
    ], "note": "Editorial stablecoin partnership graphic by PlainBTC from cited sources; no logos or photos."}



def thumb_death_bets_act_dec21():
    """Warm ivory/parchment and deep burgundy U.S. legislative board:
    Congress passes DEATH BETS Act (S. 4035) banning CFTC prediction-market wagers
    on deaths, assassinations, terrorism, wars, and U.S. military operations."""
    base = gradient_bg(top=(250, 246, 238), bottom=(238, 231, 218))
    d = Draw(base)
    burgundy = (136, 28, 52)
    navy = (22, 38, 72)
    slate = (71, 85, 105)
    ink = (18, 24, 38)
    gold = (168, 122, 38)
    card_bg = (255, 253, 249)
    card_bd = (214, 204, 188)

    d.rectangle([0, 0, 640, 6], fill=burgundy)
    d.rounded_rectangle([24, 18, 204, 42], radius=12, fill=burgundy)
    d.text((114, 30), "REGULATION · DEC 21, 2026", font=font(FONT_B, 9), fill=(255, 250, 245), anchor="mm")
    d.text((218, 24), "U.S. CONGRESS · S. 4035 TO PRESIDENT'S DESK", font=font(FONT_B, 10), fill=navy)

    # Left column: Big bill title & passage path
    d.text((24, 56), "S. 4035", font=font(FONT_B, 34), fill=navy)
    d.text((178, 58), "DEATH BETS Act", font=font(FONT_B, 16), fill=burgundy)
    d.text((178, 80), "Passes Congress", font=font(FONT_B, 13), fill=ink)
    d.text((24, 108), "First standalone federal prediction-market bill", font=font(FONT_B, 12), fill=ink)

    # Legislative path cards
    d.rounded_rectangle([24, 136, 316, 210], radius=10, fill=card_bg, outline=card_bd, width=1)
    d.text((38, 146), "BIPARTISAN CONGRESSIONAL PATH", font=font(FONT_B, 9), fill=navy)
    d.text((38, 164), "Senate: Unanimous (Nov. 19)", font=font(FONT_B, 12), fill=ink)
    d.text((38, 184), "House: Voice vote (Dec. 21) -> President", font=font(FONT_R, 11), fill=slate)

    d.rounded_rectangle([24, 222, 316, 298], radius=10, fill=(252, 242, 244), outline=(226, 174, 184), width=1)
    d.text((38, 232), "AMENDS COMMODITY EXCHANGE ACT", font=font(FONT_B, 9), fill=burgundy)
    d.text((38, 250), "Statutory ban replaces", font=font(FONT_B, 13), fill=ink)
    d.text((38, 270), "CFTC public-interest discretion", font=font(FONT_R, 11), fill=burgundy)

    # Right column: 5 banned contract categories
    d.rounded_rectangle([336, 56, 616, 298], radius=12, fill=navy, outline=(45, 68, 112), width=1)
    d.text((352, 70), "BANNED ON CFTC PLATFORMS", font=font(FONT_B, 10), fill=(251, 191, 36))
    d.text((352, 86), "Explicitly prohibited event contracts", font=font(FONT_R, 9), fill=(191, 204, 224))

    items = [
        ("01", "Individual's death"),
        ("02", "Assassination"),
        ("03", "Terrorism"),
        ("04", "War"),
        ("05", "U.S. military operations"),
    ]
    for i, (num, label) in enumerate(items):
        y0 = 110 + i * 35
        d.rounded_rectangle([352, y0, 600, y0 + 28], radius=6, fill=(33, 53, 94), outline=(60, 86, 138), width=1)
        d.rounded_rectangle([358, y0 + 4, 384, y0 + 24], radius=4, fill=burgundy)
        d.text((371, y0 + 14), num, font=font(FONT_B, 9), fill=(255, 255, 255), anchor="mm")
        d.text((394, y0 + 14), label, font=font(FONT_B, 11), fill=(248, 250, 252), anchor="lm")

    d.text((24, 326), "Sources: Rep. Mike Levin release, AP/PBS NewsHour, NextPredict (Dec. 21, 2026) · Graphic by PlainBTC", font=font(FONT_R, 9), fill=slate)
    return base, {"kind": "diagram", "sources": [
        {"file": "Rep. Mike Levin Dec. 21, 2026 official press release on S. 4035", "license": "Facts cited", "url": "https://levin.house.gov/media/press-releases/rep-mike-levins-bipartisan-death-bets-act-heads-to-presidents-desk", "credit": "Office of Rep. Mike Levin"},
        {"file": "Associated Press / PBS NewsHour Dec. 21, 2026 report", "license": "Facts cited", "url": "https://www.pbs.org/newshour/nation/congress-passes-bill-to-ban-prediction-market-bets-on-deaths-assassinations-and-wars", "credit": "AP / PBS NewsHour"},
    ], "note": "Editorial legislative summary graphic by PlainBTC from cited congressional and news sources; no logos or photos."}


def thumb_synfutures_exploit_dec21():
    """Dark charcoal and crimson-amber DeFi security board:
    SynFutures V3 on Base drained of ~$610,000 USDC (28% of TVL) via ~116.5M USDC flash loan
    and 17 helper contracts."""
    base = gradient_bg(top=(24, 20, 22), bottom=(12, 11, 14))
    d = Draw(base)
    crimson = (239, 68, 68)
    amber = (245, 158, 11)
    blue = (59, 130, 246)
    ink = (248, 250, 252)
    mute = (161, 161, 170)
    card_bg = (34, 29, 32)
    card_bd = (82, 46, 50)

    d.rectangle([0, 0, 640, 6], fill=crimson)
    d.rounded_rectangle([24, 18, 190, 42], radius=12, fill=(76, 22, 26), outline=crimson, width=1)
    d.text((107, 30), "SECURITY · DEC 21, 2026", font=font(FONT_B, 9), fill=(254, 202, 202), anchor="mm")
    d.text((204, 24), "SYNFUTURES V3 ON BASE · BLOCKAID ALERT", font=font(FONT_B, 10), fill=amber)

    # Left column: Big loss figure + 2 metric cards
    d.text((24, 54), "$610K", font=font(FONT_B, 40), fill=crimson)
    d.text((196, 62), "USDC", font=font(FONT_B, 18), fill=ink)
    d.text((196, 84), "drained", font=font(FONT_R, 14), fill=mute)
    d.text((24, 110), "28% of pre-exploit TVL · 2 transactions", font=font(FONT_B, 12), fill=ink)

    d.rounded_rectangle([24, 138, 314, 212], radius=10, fill=(46, 32, 16), outline=(146, 94, 20), width=1)
    d.text((38, 148), "FLASH LOAN SIZE (BLOCKAID)", font=font(FONT_B, 9), fill=(253, 224, 71))
    d.text((38, 165), "~116.5M USDC", font=font(FONT_B, 18), fill=amber)
    d.text((38, 191), "Borrowed & repaid in one transaction", font=font(FONT_R, 10), fill=(254, 240, 138))

    d.rounded_rectangle([24, 224, 314, 298], radius=10, fill=(22, 34, 54), outline=(59, 130, 246), width=1)
    d.text((38, 234), "TARGET MARKET", font=font(FONT_B, 9), fill=(147, 197, 253))
    d.text((38, 251), "BTC Perps on Base", font=font(FONT_B, 17), fill=ink)
    d.text((38, 277), "Flagged at 17:08 UTC (12:08 PM ET)", font=font(FONT_R, 10), fill=(191, 219, 254))

    # Right column: 17 helper contracts loop visual
    d.rounded_rectangle([332, 56, 616, 298], radius=12, fill=card_bg, outline=card_bd, width=1)
    d.text((348, 70), "HOW THE DRAIN WORKED", font=font(FONT_B, 10), fill=(254, 202, 202))
    d.text((348, 86), "17 auxiliary contracts on SynFutures V3", font=font(FONT_R, 9), fill=mute)

    steps = [
        ("1. Flash Loan", "~116.5M USDC borrowed", amber),
        ("2. Price Move", "Shifted V3 perp prices", crimson),
        ("3. 17 Helpers", "25,000 in -> ~45,500 out", blue),
        ("4. Drain", "~$610K USDC to 1 wallet", crimson),
    ]
    for i, (t1, t2, col) in enumerate(steps):
        y0 = 110 + i * 44
        d.rounded_rectangle([348, y0, 600, y0 + 36], radius=7, fill=(44, 37, 42), outline=col, width=1)
        d.text((360, y0 + 10), t1, font=font(FONT_B, 10), fill=col)
        d.text((360, y0 + 23), t2, font=font(FONT_B, 11), fill=ink)

    d.text((24, 326), "Sources: Blockaid alert, TokenPost, The Defiant, EconoTimes (Dec. 21, 2026) · Graphic by PlainBTC", font=font(FONT_R, 9), fill=mute)
    return base, {"kind": "diagram", "sources": [
        {"file": "Blockaid Dec. 21, 2026 alert on SynFutures Base exploit", "license": "Facts cited", "url": "https://x.com/blockaid_/status/2135059557495832702", "credit": "Blockaid"},
        {"file": "TokenPost Dec. 21, 2026 reports on $610,000 loss and 28% TVL", "license": "Facts cited", "url": "https://www.tokenpost.com/news/technology/79980", "credit": "TokenPost"},
    ], "note": "Editorial DeFi security diagram by PlainBTC from cited security and news sources; no logos or photos."}



def thumb_bitmax_btc_exit_dec22():
    """Crisp ivory, deep navy, and coral-orange corporate treasury unwind board:
    Korea's Bitmax plans to sell all 551.5 BTC for ~25.77M USDT; stock jumps 29.98%."""
    base = gradient_bg(top=(252, 249, 243), bottom=(242, 236, 224))
    d = Draw(base)
    navy = (18, 34, 62)
    coral = (214, 76, 38)
    teal = (14, 118, 90)
    slate = (76, 90, 110)
    ink = (18, 24, 34)
    card_bg = (255, 255, 255)
    card_bd = (216, 206, 190)

    d.rectangle([0, 0, 640, 6], fill=coral)
    d.rounded_rectangle([24, 18, 196, 42], radius=12, fill=navy)
    d.text((110, 30), "MARKETS · DEC 22, 2026", font=font(FONT_B, 9), fill=(255, 255, 255), anchor="mm")
    d.text((210, 24), "BITMAX (KOSDAQ) · CORPORATE TREASURY EXIT", font=font(FONT_B, 10), fill=coral)

    # Left column: Stock surge & unwind headline
    d.text((24, 56), "+29.98%", font=font(FONT_B, 40), fill=teal)
    d.text((24, 104), "Bitmax hits 1,214 won daily limit", font=font(FONT_B, 13), fill=navy)
    d.text((24, 124), "Stock rallies on BTC exit + 46B won deal", font=font(FONT_R, 11), fill=slate)

    d.rounded_rectangle([24, 150, 326, 220], radius=10, fill=(255, 245, 241), outline=(238, 188, 172), width=1)
    d.text((38, 160), "PLANNED TREASURY DISPOSAL", font=font(FONT_B, 9), fill=coral)
    d.text((38, 178), "551.5 BTC -> ~25.77M USDT", font=font(FONT_B, 15), fill=ink)
    d.text((38, 199), "Installments via exchange, Dec. 21 to Dec. 31", font=font(FONT_R, 10), fill=slate)

    d.rounded_rectangle([24, 232, 326, 300], radius=10, fill=card_bg, outline=card_bd, width=1)
    d.text((38, 242), "BALANCE SHEET CONTEXT", font=font(FONT_B, 9), fill=navy)
    d.text((38, 260), "34.96B won (32.62% of 2025 assets)", font=font(FONT_B, 12), fill=ink)
    d.text((38, 280), "Filing cites BTC -51.8% YTD; stabilizing finances", font=font(FONT_R, 10), fill=slate)

    # Right column: Dark navy treasury exits comparison card
    d.rounded_rectangle([344, 56, 616, 300], radius=12, fill=navy, outline=(46, 70, 112), width=1)
    d.text((360, 72), "CORPORATE EXITS TO 0 BTC", font=font(FONT_B, 10), fill=(255, 164, 118))
    d.text((360, 89), "Q4 2026 treasury unwinds (CoinDesk)", font=font(FONT_R, 9), fill=(190, 206, 228))

    exits = [
        ("GameStop", "4,722 BTC", "3,858 sold ($328.7M) + 864 options", 1.00, (96, 165, 250)),
        ("Ionic Digital", "2,991 BTC", "Sold for $175M net; AI data centers", 0.63, (125, 211, 252)),
        ("Bitmax (plan)", "551.5 BTC", "Dec. 21-31 sale -> ~25.77M USDT", 0.22, coral),
    ]
    for i, (co, amt, sub, frac, col) in enumerate(exits):
        y0 = 114 + i * 60
        d.text((360, y0), co, font=font(FONT_B, 11), fill=(248, 250, 252))
        d.text((600, y0), amt, font=font(FONT_B, 11), fill=col, anchor="ra")
        d.rounded_rectangle([360, y0 + 18, 600, y0 + 30], radius=5, fill=(33, 53, 88))
        d.rounded_rectangle([360, y0 + 18, 360 + int(240 * frac), y0 + 30], radius=5, fill=col)
        d.text((360, y0 + 35), sub, font=font(FONT_R, 9), fill=(186, 202, 222))

    d.text((24, 326), "Source: Bitmax filing via CoinDesk, ChosunBiz (Dec. 22, 2026) · Graphic by PlainBTC", font=font(FONT_R, 9), fill=slate)
    return base, {"kind": "diagram", "sources": [
        {"file": "CoinDesk Dec. 22, 2026 report on Bitmax 551.5 BTC sale", "license": "Facts cited", "url": "https://www.coindesk.com/markets/2026/12/22/korea-s-bitmax-rode-the-bitcoin-buying-boom-now-its-stock-jumps-30-as-it-plans-to-sell-all-btc", "credit": "CoinDesk"},
    ], "note": "Editorial corporate treasury unwind graphic by PlainBTC from cited sources; no logos or photos."}


def thumb_eth_vs_btc_etf_flows_dec22():
    """Clean light-sage, emerald-green, and crimson-rose diverging ETF flow chart:
    US Spot Ether ETFs extend 3-day inflow streak to $118.9M as Bitcoin ETFs lose $216.7M."""
    base = gradient_bg(top=(240, 248, 243), bottom=(226, 239, 231))
    d = Draw(base)
    emerald = (13, 122, 95)
    dark_em = (10, 62, 48)
    rose = (194, 38, 70)
    slate = (68, 84, 96)
    ink = (18, 26, 32)

    d.rectangle([0, 0, 320, 6], fill=emerald)
    d.rectangle([320, 0, 640, 6], fill=rose)

    d.rounded_rectangle([24, 18, 198, 42], radius=12, fill=dark_em)
    d.text((111, 30), "ETF FLOWS · DEC 21, 2026", font=font(FONT_B, 9), fill=(255, 255, 255), anchor="mm")
    d.text((212, 24), "U.S. SPOT ETHER vs. BITCOIN ETFs (SOSOVALUE / FARSIDE)", font=font(FONT_B, 9), fill=slate)

    # Left panel: Spot Ether ETFs (Emerald)
    d.rounded_rectangle([24, 56, 310, 302], radius=12, fill=(255, 255, 255), outline=(156, 212, 188), width=1)
    d.rounded_rectangle([24, 56, 310, 88], radius=12, fill=emerald)
    d.rectangle([24, 74, 310, 88], fill=emerald)
    d.text((40, 72), "SPOT ETHER ETFs", font=font(FONT_B, 11), fill=(255, 255, 255), anchor="lm")
    d.text((294, 72), "3-DAY STREAK", font=font(FONT_B, 9), fill=(214, 248, 232), anchor="rm")

    d.text((40, 102), "+$118.9M", font=font(FONT_B, 30), fill=emerald)
    d.text((40, 138), "3-day net inflow streak (+$26.6M Mon)", font=font(FONT_B, 10), fill=ink)

    d.rounded_rectangle([40, 162, 294, 200], radius=8, fill=(238, 249, 244), outline=(182, 226, 206), width=1)
    d.text((52, 170), "Last week: +$47.8M", font=font(FONT_B, 10), fill=dark_em)
    d.text((52, 184), "Ended 11-week outflow streak (-$3.4B)", font=font(FONT_R, 9), fill=slate)

    d.text((40, 214), "Dec. MTD: -$181.2M  |  2026 YTD: -$1.7B", font=font(FONT_R, 9), fill=slate)
    d.text((40, 232), "Net assets: $7.38B (down 58% from Sept.)", font=font(FONT_R, 9), fill=slate)
    d.rounded_rectangle([40, 256, 294, 286], radius=8, fill=(244, 248, 246), outline=(204, 220, 212), width=1)
    d.text((52, 271), "7-day ETH spot price: +7.0% (reclaimed #2)", font=font(FONT_B, 9), fill=emerald, anchor="lm")

    # Right panel: Spot Bitcoin ETFs (Crimson-Rose)
    d.rounded_rectangle([330, 56, 616, 302], radius=12, fill=(255, 255, 255), outline=(232, 176, 188), width=1)
    d.rounded_rectangle([330, 56, 616, 88], radius=12, fill=rose)
    d.rectangle([330, 74, 616, 88], fill=rose)
    d.text((346, 72), "SPOT BITCOIN ETFs", font=font(FONT_B, 11), fill=(255, 255, 255), anchor="lm")
    d.text((600, 72), "7 OF 8 DAYS RED", font=font(FONT_B, 9), fill=(255, 220, 228), anchor="rm")

    d.text((346, 102), "-$216.7M", font=font(FONT_B, 30), fill=rose)
    d.text((346, 138), "Monday net outflows (SoSoValue)", font=font(FONT_B, 10), fill=ink)

    # Mini fund bars inside right card
    bars = [
        ("IBIT (BlackRock)", "-$102.0M", 1.00, rose),
        ("FBTC (Fidelity)", "-$100.8M", 0.99, rose),
        ("ARKB (ARK 21Sh.)", "-$23.5M", 0.23, rose),
        ("BTC (Grayscale)", "+$8.7M", 0.10, emerald),
    ]
    for i, (fn, fv, frac, col) in enumerate(bars):
        y0 = 162 + i * 26
        d.text((346, y0 + 6), fn, font=font(FONT_R, 9), fill=ink, anchor="lm")
        d.text((600, y0 + 6), fv, font=font(FONT_B, 9), fill=col, anchor="rm")
        d.rounded_rectangle([346, y0 + 15, 600, y0 + 21], radius=3, fill=(242, 236, 238))
        d.rounded_rectangle([346, y0 + 15, 346 + max(12, int(254 * frac)), y0 + 21], radius=3, fill=col)

    d.text((346, 274), "Dec. MTD: -$1.9B  |  2026 YTD: ~-$7.8B", font=font(FONT_B, 9), fill=rose)

    d.text((24, 326), "Sources: SoSoValue, Farside Investors via Cointelegraph & CoinPaper (Dec. 22, 2026) · Graphic by PlainBTC", font=font(FONT_R, 9), fill=slate)
    return base, {"kind": "diagram", "sources": [
        {"file": "Cointelegraph Dec. 22, 2026 report on Ether and Bitcoin ETF flows", "license": "Facts cited", "url": "https://cointelegraph.com/markets/ether-etf-three-day-inflow-bitcoin-outflows", "credit": "Cointelegraph"},
        {"file": "CoinPaper Dec. 22, 2026 report on Farside Investors Bitcoin ETF fund flows", "license": "Facts cited", "url": "https://coinpaper.com/41033/bitcoin-et-fs-suffer-216-m-exodus-black-rock-and-fidelity-investors-pull-majority", "credit": "CoinPaper"},
    ], "note": "Editorial ETF flow divergence graphic by PlainBTC from cited sources; no logos or photos."}




def thumb_bitmine_post_quantum_alliance_dec22():
    """Deep indigo, slate-violet, and electric-cyan cryptographic grid card:
    Bitmine forms 9-member Post-Quantum Institutional Alliance with BNY, Coinbase, Kraken."""
    base = gradient_bg(top=(16, 18, 40), bottom=(28, 22, 58))
    d = Draw(base)
    cyan = (56, 217, 245)
    lavender = (176, 148, 255)
    mint = (74, 222, 168)
    white = (248, 250, 255)
    muted = (178, 190, 218)
    panel = (28, 32, 66)
    border = (72, 84, 142)

    d.rectangle([0, 0, 640, 6], fill=cyan)
    d.rounded_rectangle([24, 18, 216, 42], radius=12, fill=(44, 52, 102), outline=cyan, width=1)
    d.text((120, 30), "ETHEREUM · DEC 22, 2026", font=font(FONT_B, 9), fill=cyan, anchor="mm")
    d.text((230, 24), "POST-QUANTUM INSTITUTIONAL ALLIANCE", font=font(FONT_B, 10), fill=lavender)

    # Left column: Big stat + key context
    d.text((24, 54), "9 Firms", font=font(FONT_B, 38), fill=white)
    d.text((24, 100), "Quantum-safe Ethereum validators", font=font(FONT_B, 13), fill=cyan)
    d.text((24, 119), "BNY, Coinbase, Kraken join Bitmine pact", font=font(FONT_R, 10), fill=muted)

    d.rounded_rectangle([24, 144, 306, 216], radius=10, fill=panel, outline=border, width=1)
    d.text((38, 154), "VALIDATOR READINESS LEAD", font=font(FONT_B, 9), fill=lavender)
    d.text((38, 171), "MAVAN: 5.23M ETH staked", font=font(FONT_B, 14), fill=white)
    d.text((38, 192), "Bitmine holds 5% of ETH supply (Dec. 20)", font=font(FONT_R, 10), fill=muted)

    d.rounded_rectangle([24, 228, 306, 300], radius=10, fill=panel, outline=border, width=1)
    d.text((38, 238), "ROADMAP TARGET & CAVEATS", font=font(FONT_B, 9), fill=mint)
    d.text((38, 255), "H1 2027 quantum-safe txs goal", font=font(FONT_B, 13), fill=white)
    d.text((38, 276), "No confirmed date, budget; non-binding", font=font(FONT_R, 10), fill=muted)

    # Right column: 3x3 Alliance Member Matrix
    d.rounded_rectangle([322, 56, 616, 300], radius=12, fill=(22, 26, 54), outline=(88, 102, 170), width=1)
    d.text((338, 70), "FOUNDING ALLIANCE MEMBERS", font=font(FONT_B, 10), fill=cyan)
    d.text((338, 86), "Custodians, exchanges & ETH infrastructure", font=font(FONT_R, 9), fill=muted)

    members = [
        ("Bitmine", "NYSE: BMNR"),
        ("BNY", "Custody bank"),
        ("Coinbase", "Exchange"),
        ("Kraken", "By Payward"),
        ("Anchorage", "Digital bank"),
        ("BitGo", "Custodian"),
        ("Fireblocks", "MPC / custody"),
        ("Ethlabs", "ETH infra"),
        ("ETH Inst.", "Institutional"),
    ]
    for idx, (m_name, m_role) in enumerate(members):
        row = idx // 3
        col = idx % 3
        x0 = 336 + col * 90
        y0 = 108 + row * 60
        d.rounded_rectangle([x0, y0, x0 + 82, y0 + 50], radius=8, fill=(36, 42, 82), outline=(84, 98, 162), width=1)
        d.text((x0 + 41, y0 + 18), m_name, font=font(FONT_B, 10), fill=white, anchor="mm")
        d.text((x0 + 41, y0 + 35), m_role, font=font(FONT_R, 8), fill=cyan if idx < 4 else muted, anchor="mm")

    d.text((24, 326), "Sources: Bitmine PR Newswire release, Unchained (Dec. 22, 2026) · Graphic by PlainBTC", font=font(FONT_R, 9), fill=muted)
    return base, {"kind": "diagram", "sources": [
        {"file": "Bitmine PR Newswire Dec. 22, 2026 Post-Quantum Institutional Alliance announcement", "license": "Facts cited", "url": "https://www.prnewswire.com/news-releases/bitmine-immersion-technologies-bmnr-announces-the-post-quantum-institutional-alliance-with-anchorage-digital-bitgo-bny-coinbase-ethereum-institutional-ethlabs-fireblocks-and-kraken-by-payward-to-secure-ethereums-future-302973278.html", "credit": "PR Newswire / Bitmine"},
        {"file": "Unchained Dec. 22, 2026 report on Bitmine alliance", "license": "Facts cited", "url": "https://unchainedcrypto.com/bny-coinbase-join-bitmine-alliance-to-ready-ethereum-validators-for-quantum-safe-keys/", "credit": "Unchained"},
    ], "note": "Editorial cryptographic alliance graphic by PlainBTC from cited sources; no logos or photos."}


def thumb_galaxy_bitgo_100m_ruling_dec22():
    """Warm sandstone, courtroom-gold, charcoal, and royal-burgundy legal verdict board:
    Delaware Court of Chancery orders Galaxy Digital to pay BitGo $100M plus interest."""
    base = gradient_bg(top=(247, 241, 230), bottom=(235, 226, 209))
    d = Draw(base)
    charcoal = (28, 30, 36)
    burgundy = (138, 28, 52)
    gold = (176, 126, 26)
    forest = (22, 114, 78)
    slate = (82, 86, 96)
    white = (255, 255, 255)

    d.rectangle([0, 0, 640, 6], fill=burgundy)
    d.rounded_rectangle([24, 18, 228, 42], radius=12, fill=burgundy)
    d.text((126, 30), "LEGAL RULING · DEC 22, 2026", font=font(FONT_B, 9), fill=white, anchor="mm")
    d.text((242, 24), "DELAWARE COURT OF CHANCERY · 79-PAGE OPINION", font=font(FONT_B, 9), fill=gold)

    # Top verdict banner
    d.rounded_rectangle([24, 54, 616, 138], radius=12, fill=charcoal, outline=(74, 78, 90), width=1)
    d.text((40, 74), "$100M + Interest", font=font(FONT_B, 27), fill=(246, 198, 96))
    d.text((336, 68), "Galaxy ordered to pay BitGo", font=font(FONT_B, 14), fill=white)
    d.text((336, 90), "Wrongful exit from $1.2B 2022 merger", font=font(FONT_R, 11), fill=(208, 212, 220))
    d.text((336, 110), "Compounded quarterly since Aug. 12, 2022", font=font(FONT_R, 10), fill=(246, 198, 96))

    # Bottom-left: Stock reaction & valuation impact
    d.rounded_rectangle([24, 152, 310, 302], radius=11, fill=white, outline=(212, 200, 180), width=1)
    d.text((40, 164), "MARKET & BALANCE SHEET IMPACT", font=font(FONT_B, 9), fill=burgundy)

    d.rounded_rectangle([40, 186, 162, 240], radius=8, fill=(238, 249, 243), outline=(170, 220, 194), width=1)
    d.text((50, 194), "BITGO STOCK", font=font(FONT_B, 8), fill=forest)
    d.text((50, 209), "+7.2% pre", font=font(FONT_B, 16), fill=forest)
    d.text((50, 227), "Mon close $3.48", font=font(FONT_R, 8), fill=slate)

    d.rounded_rectangle([172, 186, 294, 240], radius=8, fill=(252, 240, 242), outline=(230, 180, 190), width=1)
    d.text((182, 194), "GALAXY STOCK", font=font(FONT_B, 8), fill=burgundy)
    d.text((182, 209), "-3.8% pre", font=font(FONT_B, 16), fill=burgundy)
    d.text((182, 227), "Mon close $10.41", font=font(FONT_R, 8), fill=slate)

    d.text((40, 254), "Award = ~24% of BitGo's $419M market cap", font=font(FONT_B, 10), fill=charcoal)
    d.text((40, 274), "Court rejected BitGo's $176M synergy claim", font=font(FONT_R, 9), fill=slate)

    # Bottom-right: Legal findings & timeline
    d.rounded_rectangle([326, 152, 616, 302], radius=11, fill=white, outline=(212, 200, 180), width=1)
    d.text((342, 164), "KEY COURT FINDINGS", font=font(FONT_B, 9), fill=gold)

    items = [
        ("SAB 121", "BitGo not required to apply it in Apr. 2022"),
        ("SEC letter", "Galaxy hid Feb. 2022 letter & Terra subpoena"),
        ("Appeal path", "Dismissed Jun. 2023; revived May 2024"),
        ("Next step", "20 business days for orders; appeal planned"),
    ]
    for i, (k, v) in enumerate(items):
        y0 = 186 + i * 27
        d.text((340, y0), k + ":", font=font(FONT_B, 9), fill=charcoal)
        d.text((408, y0), v, font=font(FONT_R, 8), fill=slate)

    d.text((24, 326), "Sources: Delaware Court of Chancery opinion via Decrypt, Cointelegraph (Dec. 22, 2026) · Graphic by PlainBTC", font=font(FONT_R, 9), fill=slate)
    return base, {"kind": "diagram", "sources": [
        {"file": "Decrypt Dec. 22, 2026 report on Galaxy Digital $100M BitGo ruling", "license": "Facts cited", "url": "https://decrypt.co/385602/galaxy-must-pay-bitgo-100m-for-scrapping-1-2b-crypto-merger-judge-rules", "credit": "Decrypt"},
        {"file": "Cointelegraph Dec. 22, 2026 report on Delaware Court of Chancery opinion", "license": "Facts cited", "url": "https://cointelegraph.com/news/bitgo-wins-100m-ruling-against-galaxy-digital-over-failed-merger", "credit": "Cointelegraph"},
    ], "note": "Editorial legal ruling graphic by PlainBTC from cited sources; no logos or photos."}



def thumb_btc_48k_zcash_anthropic_dec22():
    """Deep forest-emerald & amber-gold dual-sparkline breakout card:
    Bitcoin clears $48K and Zcash surges over 25% after Anthropic Claude quantum notes."""
    base = gradient_bg(top=(10, 26, 22), bottom=(16, 40, 34))
    d = Draw(base)
    emerald = (34, 211, 153)
    amber = (251, 191, 36)
    white = (246, 250, 249)
    muted = (158, 186, 178)
    panel = (16, 36, 31)
    border = (42, 86, 74)

    d.rectangle([0, 0, 640, 6], fill=emerald)
    d.rounded_rectangle([24, 18, 226, 42], radius=12, fill=(20, 56, 46), outline=emerald, width=1)
    d.text((125, 30), "MARKET RALLY · DEC 22, 2026", font=font(FONT_B, 9), fill=emerald, anchor="mm")
    d.text((240, 24), "ANTHROPIC CLAUDE QUANTUM NOTES", font=font(FONT_B, 10), fill=amber)

    # Left column: Big stats
    d.text((24, 52), "$48,337", font=font(FONT_B, 36), fill=amber)
    d.text((24, 96), "Bitcoin clears $48K (+6.2% spike)", font=font(FONT_B, 12), fill=white)
    d.text((24, 114), "Zcash jumps 25%+ ($600 to $750-$843)", font=font(FONT_R, 10), fill=emerald)

    d.rounded_rectangle([24, 138, 286, 212], radius=10, fill=panel, outline=border, width=1)
    d.text((38, 148), "222 CLAUDE CRYPTO NOTES", font=font(FONT_B, 9), fill=emerald)
    d.text((38, 165), "GitHub crypto-notes repo", font=font(FONT_B, 13), fill=white)
    d.text((38, 186), "Reviews BTC Note 000011 & 12 ZEC ledgers", font=font(FONT_R, 10), fill=muted)

    d.rounded_rectangle([24, 224, 286, 298], radius=10, fill=panel, outline=border, width=1)
    d.text((38, 234), "IMPORTANT CAVEAT", font=font(FONT_B, 9), fill=amber)
    d.text((38, 251), "Working ideas, not a live fix", font=font(FONT_B, 13), fill=white)
    d.text((38, 272), "Devs already revised BTC draft on Dec. 17", font=font(FONT_R, 10), fill=muted)

    # Right column: Real Kraken 15m dual % sparkline
    d.rounded_rectangle([304, 54, 616, 298], radius=12, fill=(10, 22, 19), outline=(48, 96, 84), width=1)
    d.text((320, 68), "KRAKEN 15M RALLY (19:00-23:45 UTC)", font=font(FONT_B, 9), fill=emerald)
    d.text((320, 84), "Normalized % move from 19:00 UTC", font=font(FONT_R, 9), fill=muted)
    btc_c = [45163.5,45227.6,45259.5,45388.6,45389.2,46537.3,46687.4,47005.4,47410.3,47743.9,47682.9,47978.9,48590.1,48555.7,48359.9,48696.1,48464.9,48168.5,47889.5,47988]
    zec_c = [597.3,599.97,601.35,656.5,699.94,703.06,726.28,730.29,753.88,749,773.55,792.72,800.14,805.44,807.3,807,795.43,782.02,781.83,783.9]
    btc_p = [((v - btc_c[0]) / btc_c[0]) * 100.0 for v in btc_c]
    zec_p = [((v - zec_c[0]) / zec_c[0]) * 100.0 for v in zec_c]
    gx0, gy0, gx1, gy1 = 324, 112, 600, 266
    for yv in [0, 15, 30]:
        yy = gy1 - ((yv + 2.0) / 40.0) * (gy1 - gy0)
        d.line([(gx0, yy), (gx1, yy)], fill=(26, 54, 48), width=1)
    def sx(i): return gx0 + (i / (len(btc_p) - 1)) * (gx1 - gx0)
    def sy(v): return gy1 - ((v + 2.0) / 40.0) * (gy1 - gy0)
    zpts = [(sx(i), sy(v)) for i, v in enumerate(zec_p)]
    bpts = [(sx(i), sy(v)) for i, v in enumerate(btc_p)]
    d.line(zpts, fill=emerald, width=3)
    d.line(bpts, fill=amber, width=3)
    d.text((gx1 - 4, zpts[-1][1] + 18), "ZEC +31%", font=font(FONT_B, 10), fill=emerald, anchor="rm")
    d.text((gx1 - 4, bpts[-1][1] - 14), "BTC +6.3%", font=font(FONT_B, 10), fill=amber, anchor="rm")
    d.text((320, 276), "19:00 UTC", font=font(FONT_R, 9), fill=muted)
    d.text((600, 276), "23:45 UTC", font=font(FONT_R, 9), fill=muted, anchor="ra")

    d.text((24, 326), "Sources: Kraken OHLC API, CoinDesk, The Block, Bitcoin Magazine (Dec. 22, 2026) · PlainBTC", font=font(FONT_R, 9), fill=muted)
    return base, {"kind": "chart", "sources": [
        {"file": "Kraken public OHLC API XXBTZUSD & XZECZUSD 15m Dec 22 2026", "license": "Public market data", "url": "https://api.kraken.com/0/public/OHLC", "credit": "Kraken"},
        {"file": "CoinDesk, The Block, Bitcoin Magazine Dec 22 2026 reports", "license": "Facts cited", "url": "https://www.coindesk.com/markets/2026/12/22/bitcoin-jumps-to-usd48-000-as-anthropic-s-claude-has-good-things-to-say-on-cryptography-upgrades", "credit": "CoinDesk / The Block / Bitcoin Magazine"},
    ], "note": "Editorial dual-sparkline breakout graphic from Kraken 15m data and cited reports."}


def thumb_circle_300m_variational_arc_dec22():
    """Crisp sky-white, Circle-blue, teal, and coral fintech blueprint card:
    Circle commits $300M to Hyperliquid rival Variational as Omni moves to Arc."""
    base = gradient_bg(top=(244, 249, 255), bottom=(226, 238, 252))
    d = Draw(base)
    navy = (16, 34, 62)
    blue = (0, 114, 230)
    teal = (14, 148, 136)
    coral = (224, 90, 62)
    slate = (78, 94, 118)
    white = (255, 255, 255)

    d.rectangle([0, 0, 640, 6], fill=blue)
    d.rounded_rectangle([24, 18, 218, 42], radius=12, fill=(219, 235, 255), outline=blue, width=1)
    d.text((121, 30), "BUSINESS · DEC 22, 2026", font=font(FONT_B, 9), fill=blue, anchor="mm")
    d.text((232, 24), "CIRCLE (NYSE: CRCL) × VARIATIONAL", font=font(FONT_B, 10), fill=navy)

    d.text((24, 52), "$300M Deal", font=font(FONT_B, 36), fill=blue)
    d.text((24, 96), "Omni perp DEX migrates to Circle Arc", font=font(FONT_B, 13), fill=navy)
    d.text((24, 115), "$100M Series B cash + $200M institutional JV", font=font(FONT_R, 10), fill=slate)

    # Split bar
    d.rounded_rectangle([24, 140, 316, 174], radius=8, fill=white, outline=(190, 208, 230), width=1)
    d.rounded_rectangle([30, 146, 126, 168], radius=5, fill=blue)
    d.text((78, 157), "$100M Ser. B", font=font(FONT_B, 9), fill=white, anchor="mm")
    d.rounded_rectangle([132, 146, 310, 168], radius=5, fill=teal)
    d.text((221, 157), "$200M Vela Cayman JV", font=font(FONT_B, 9), fill=white, anchor="mm")

    d.rounded_rectangle([24, 186, 316, 298], radius=10, fill=white, outline=(190, 208, 230), width=1)
    d.text((38, 198), "PERPETUALS BOOM (DEFILLAMA)", font=font(FONT_B, 9), fill=coral)
    d.text((38, 216), "$7.3T DEX derivatives in 2026", font=font(FONT_B, 13), fill=navy)
    d.text((38, 237), "DEX market share jumped from <5% to 13%", font=font(FONT_R, 10), fill=slate)
    d.text((38, 256), "Stocks, gold & oil drive 24/7 on-chain volume", font=font(FONT_R, 10), fill=slate)
    d.text((38, 275), "Diversifies Circle beyond USDC yield", font=font(FONT_B, 10), fill=teal)

    # Right column: 3 stat cards
    stats = [
        ("$550B+", "Omni total volume", "Since 2025; >50% trad assets", blue),
        ("$200M+", "USDC moving to Arc", "Expected deposits & liquidity", teal),
        ("$1.5B", "Variational valuation", "#3 perp DEX · $110M Nov. raise", coral),
    ]
    for idx, (num, ttl, sub, col) in enumerate(stats):
        y0 = 56 + idx * 84
        d.rounded_rectangle([336, y0, 616, y0 + 74], radius=10, fill=white, outline=col, width=2)
        d.rectangle([336, y0, 344, y0 + 74], fill=col)
        d.text((354, y0 + 16), num, font=font(FONT_B, 20), fill=col)
        d.text((456, y0 + 16), ttl, font=font(FONT_B, 11), fill=navy)
        d.text((456, y0 + 36), sub, font=font(FONT_R, 9), fill=slate)

    d.text((24, 326), "Sources: CoinDesk, The Block, SEC filing, DeFiLlama (Dec. 22, 2026) · Graphic by PlainBTC", font=font(FONT_R, 9), fill=slate)
    return base, {"kind": "diagram", "sources": [
        {"file": "CoinDesk Dec 22 2026 Circle $300M Variational report", "license": "Facts cited", "url": "https://www.coindesk.com/business/2026/12/22/circle-bets-on-booming-crypto-style-trading-of-stocks-oil-with-usd300-million-variational-deal", "credit": "CoinDesk"},
        {"file": "The Block Dec 22 2026 Circle Variational Arc report", "license": "Facts cited", "url": "https://www.theblock.co/news/business/2026-12-22-circle-backs-variational-with-300-million-as-omni-moves-to-arc-456579", "credit": "The Block"},
    ], "note": "Editorial fintech deal blueprint graphic by PlainBTC from cited sources."}

def thumb_paribu_hot_wallet_dec23():
    """Warm cream and burgundy incident board with a 12-minute clock motif:
    Paribu says hackers stole about $13.6M from hot wallets in 12 minutes."""
    base = gradient_bg(top=(253, 247, 240), bottom=(244, 231, 222))
    d = Draw(base)
    ink = (38, 26, 30); mut = (112, 92, 96); burg = (150, 28, 52); red = (206, 52, 64)
    green = (22, 130, 92); amber = (196, 126, 20); white = (255, 252, 249)
    d.rectangle([0, 0, 640, 6], fill=burg)
    d.rounded_rectangle([24, 18, 236, 42], radius=12, fill=(250, 232, 226), outline=burg, width=1)
    d.text((130, 30), "EXCHANGE SECURITY · DEC 23, 2026", font=font(FONT_B, 9), fill=burg, anchor="mm")
    d.text((250, 24), "PARIBU HOT WALLETS · TURKEY", font=font(FONT_B, 10), fill=ink)

    d.text((24, 52), "~$13.6M", font=font(FONT_B, 40), fill=red)
    d.text((24, 102), "Stolen from Paribu hot wallets", font=font(FONT_B, 13), fill=ink)
    d.text((24, 121), "39 unauthorized transactions · CEO Yasin Oral", font=font(FONT_R, 10), fill=mut)

    rows = [
        ("~$9.9M", "Still unmoved in 17 Ethereum wallets", amber),
        ("Full cover", "Paribu says it will cover all losses", green),
        ("Dec 23", "Withdrawals reopening: BTC, APT, SUI first", burg),
    ]
    for i, (a, b, col) in enumerate(rows):
        y = 146 + i * 52
        d.rounded_rectangle([24, y, 330, y + 44], radius=8, fill=white, outline=(226, 208, 200), width=1)
        d.rectangle([24, y + 8, 29, y + 36], fill=col)
        d.text((38, y + 22), a, font=font(FONT_B, 14), fill=col, anchor="lm")
        d.text((124, y + 22), b, font=font(FONT_R, 10), fill=ink, anchor="lm")

    # Clock motif: 12 minutes
    cx, cy, r = 480, 172, 104
    d.ellipse([cx - r - 10, cy - r - 10, cx + r + 10, cy + r + 10], fill=white, outline=(226, 208, 200), width=1)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=burg, width=3)
    import math
    for k in range(60):
        ang = math.radians(k * 6 - 90)
        r1 = r - (12 if k % 5 == 0 else 7)
        d.line([(cx + r1 * math.cos(ang), cy + r1 * math.sin(ang)), (cx + (r - 3) * math.cos(ang), cy + (r - 3) * math.sin(ang))], fill=burg if k <= 12 else (214, 192, 184), width=2 if k % 5 == 0 else 1)
    # highlighted wedge from 12 to 12 minutes (72 degrees)
    d.pieslice([cx - r + 14, cy - r + 14, cx + r - 14, cy + r - 14], start=-90, end=-18, fill=(250, 214, 208))
    d.line([(cx, cy), (cx, cy - r + 20)], fill=ink, width=4)
    a2 = math.radians(-18)
    d.line([(cx, cy), (cx + (r - 24) * math.cos(a2), cy + (r - 24) * math.sin(a2))], fill=red, width=4)
    d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=burg)
    d.rounded_rectangle([cx - 62, cy + 30, cx + 62, cy + 62], radius=8, fill=burg)
    d.text((cx, cy + 46), "12 MINUTES", font=font(FONT_B, 14), fill=white, anchor="mm")
    d.text((cx, 300), "Then the security system blocked further requests", font=font(FONT_R, 9), fill=mut, anchor="mm")

    d.text((24, 326), "Sources: Paribu statements via Cointelegraph, crypto.ro, Stalkchain (Dec. 22 to 23, 2026) · PlainBTC", font=font(FONT_R, 9), fill=mut)
    return base, {"kind": "diagram", "sources": [
        {"file": "Cointelegraph Dec 23 2026 Paribu $13.6M report", "license": "Facts cited", "url": "https://cointelegraph.com/news/paribu-13-6-million-hot-wallet-theft-withdrawals", "credit": "Cointelegraph"},
        {"file": "crypto.ro Dec 23 2026 Paribu report", "license": "Facts cited", "url": "https://crypto.ro/en/news/paribu-hackers-stole-13-6m-hot-wallets-12-minutes/", "credit": "crypto.ro"},
    ], "note": "Editorial incident board with clock motif by PlainBTC from cited sources."}


def thumb_pq_orbit_izar_dec23():
    """Pale lavender orbital diagram: Ethereum developers pick PQ Orbit for the Izar upgrade."""
    import math
    base = gradient_bg(top=(246, 244, 255), bottom=(229, 225, 250))
    d = Draw(base)
    ink = (30, 27, 75); mut = (100, 98, 140); vio = (109, 70, 220); teal = (13, 148, 136); orng = (234, 120, 40)
    white = (255, 255, 255)
    d.rectangle([0, 0, 640, 6], fill=vio)
    d.rounded_rectangle([24, 18, 214, 42], radius=12, fill=(232, 226, 255), outline=vio, width=1)
    d.text((119, 30), "ETHEREUM · DEC 22, 2026 CALL", font=font(FONT_B, 9), fill=vio, anchor="mm")
    d.text((228, 24), "IZAR UPGRADE · CONSENSUS LAYER", font=font(FONT_B, 10), fill=ink)

    d.text((24, 52), "PQ Orbit", font=font(FONT_B, 38), fill=vio)
    d.text((24, 100), "Chosen as Izar headline feature", font=font(FONT_B, 13), fill=ink)
    d.text((24, 119), "BLS validator signatures to leanXMSS", font=font(FONT_R, 10), fill=mut)

    # signature size bars
    d.rounded_rectangle([24, 142, 330, 214], radius=8, fill=white, outline=(214, 208, 244), width=1)
    d.text((36, 150), "SIGNATURE SIZE", font=font(FONT_B, 8), fill=vio)
    d.text((36, 166), "BLS", font=font(FONT_B, 10), fill=ink)
    d.rounded_rectangle([70, 165, 80, 177], radius=2, fill=teal)
    d.text((86, 171), "1x", font=font(FONT_B, 9), fill=teal, anchor="lm")
    d.text((36, 190), "leanXMSS", font=font(FONT_B, 10), fill=ink)
    d.rounded_rectangle([92, 189, 92 + 10 * 17, 201], radius=2, fill=vio)
    d.text((92 + 10 * 17 + 6, 195), "about 23x", font=font(FONT_B, 9), fill=vio, anchor="lm")

    d.rounded_rectangle([24, 224, 330, 306], radius=8, fill=white, outline=(214, 208, 244), width=1)
    d.text((36, 232), "WHO VOTES", font=font(FONT_B, 8), fill=vio)
    d.text((36, 248), "About 8,192 attesters per epoch (cap)", font=font(FONT_B, 11), fill=ink)
    d.text((36, 266), "Core: largest validators, every epoch", font=font(FONT_R, 10), fill=vio)
    d.text((36, 284), "Orbit: smaller validators rotate in", font=font(FONT_R, 10), fill=orng)

    # orbital diagram
    cx, cy = 482, 176
    d.ellipse([cx - 128, cy - 128, cx + 128, cy + 128], outline=(196, 186, 240), width=1)
    d.ellipse([cx - 92, cy - 92, cx + 92, cy + 92], outline=orng, width=2)
    d.ellipse([cx - 50, cy - 50, cx + 50, cy + 50], fill=(232, 226, 255), outline=vio, width=2)
    d.text((cx, cy - 8), "CORE", font=font(FONT_B, 12), fill=vio, anchor="mm")
    d.text((cx, cy + 9), "finality votes", font=font(FONT_R, 8), fill=ink, anchor="mm")
    for k in range(14):
        ang = math.radians(k * (360 / 14) - 90)
        x = cx + 128 * math.cos(ang); y = cy + 128 * math.sin(ang)
        d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(206, 200, 236))
    for k in range(9):
        ang = math.radians(k * 40 - 70)
        x = cx + 92 * math.cos(ang); y = cy + 92 * math.sin(ang)
        d.ellipse([x - 7, y - 7, x + 7, y + 7], fill=orng if k % 2 == 0 else (248, 190, 140), outline=white, width=1)
    d.text((cx, 318), "Orbit ring: rotating sample of smaller validators", font=font(FONT_R, 8), fill=mut, anchor="mm")

    d.text((24, 330), "Sources: Cointelegraph, Crypto Briefing, CryptoSlate (December 2026) · Graphic by PlainBTC", font=font(FONT_R, 9), fill=mut)
    return base, {"kind": "diagram", "sources": [
        {"file": "Cointelegraph Dec 23 2026 PQ Orbit report", "license": "Facts cited", "url": "https://cointelegraph.com/news/ethereum-devs-pq-orbit-post-quantum-consensus-upgrade", "credit": "Cointelegraph"},
        {"file": "Crypto Briefing Dec 23 2026 PQ Orbit report", "license": "Facts cited", "url": "https://cryptobriefing.com/ethereum-pq-orbit-izar-upgrade/", "credit": "Crypto Briefing"},
    ], "note": "Editorial orbital diagram by PlainBTC from cited sources."}



def thumb_us_spot_btc_etfs_ibit_dec24():
    """Deep institutional slate-navy card: US spot Bitcoin ETFs +$19.8M net inflow led by BlackRock IBIT +$58.7M."""
    base = gradient_bg(top=(11, 25, 44), bottom=(17, 34, 64))
    d = Draw(base)
    white = (255, 255, 255); ice = (191, 207, 226); green = (16, 185, 129); red = (244, 63, 94)
    amber = (245, 158, 11); panel = (248, 250, 252); navy = (15, 23, 42); slate = (71, 85, 105)
    d.rectangle([0, 0, 640, 6], fill=green)
    d.rounded_rectangle([24, 18, 212, 40], radius=11, fill=(16, 56, 62), outline=green, width=1)
    d.text((118, 29), "US SPOT BITCOIN ETFs · DEC 23", font=font(FONT_B, 8), fill=green, anchor="mm")
    d.rounded_rectangle([506, 18, 616, 40], radius=11, fill=(30, 41, 59), outline=(71, 85, 105), width=1)
    d.text((561, 29), "DEC 24, 2026", font=font(FONT_B, 8), fill=white, anchor="mm")
    d.text((24, 52), "Bitcoin ETFs Return", font=font(FONT_B, 22), fill=white)
    d.text((24, 78), "to Net Inflows", font=font(FONT_B, 22), fill=green)
    d.text((24, 114), "DEC 23 NET FLOW (12 FUNDS)", font=font(FONT_B, 8), fill=ice)
    d.text((24, 126), "+$19.8M", font=font(FONT_B, 34), fill=green)
    d.text((24, 166), "Ends 2-day -$294M outflow streak", font=font(FONT_R, 9), fill=ice)
    d.rounded_rectangle([24, 190, 256, 240], radius=8, fill=(22, 43, 77), outline=(46, 75, 120), width=1)
    d.rectangle([32, 198, 36, 232], fill=green)
    d.text((44, 197), "BLACKROCK IBIT", font=font(FONT_B, 8), fill=ice)
    d.text((44, 211), "+$58.7M (biggest since Dec 9)", font=font(FONT_B, 11), fill=white)
    d.rounded_rectangle([24, 248, 256, 296], radius=8, fill=(22, 43, 77), outline=(46, 75, 120), width=1)
    d.rectangle([32, 256, 36, 288], fill=red)
    d.text((44, 255), "GRAYSCALE GBTC", font=font(FONT_B, 8), fill=ice)
    d.text((44, 269), "-$39.2M (other 11 funds -$38.9M)", font=font(FONT_B, 10), fill=white)
    d.rounded_rectangle([24, 304, 256, 336], radius=8, fill=(36, 32, 20), outline=amber, width=1)
    d.text((36, 320), "US Spot Ether ETFs: -$13.7M", font=font(FONT_B, 10), fill=amber, anchor="lm")
    d.rounded_rectangle([274, 54, 616, 336], radius=10, fill=panel, outline=(203, 213, 225), width=1)
    d.text((288, 66), "DEC 23 FLOWS BY ISSUER ($M)", font=font(FONT_B, 9), fill=navy)
    zero_x = 456; scale = 2.05
    d.line([(zero_x, 86), (zero_x, 316)], fill=navy, width=1)
    rows = [("IBIT", 58.7, green), ("Mini BTC", 5.2, green), ("FBTC", 5.1, green), ("BITB", 3.3, green), ("BTCO", -4.7, red), ("ARKB", -8.6, red), ("GBTC", -39.2, red), ("ETH ETFs", -13.7, amber)]
    for i, (lbl, val, col) in enumerate(rows):
        cy = 100 + i * 28
        if i == 7:
            d.line([(288, cy - 13), (602, cy - 13)], fill=(203, 213, 225), width=1)
            cy += 2
        d.text((288, cy), lbl, font=font(FONT_B if i in (0, 6, 7) else FONT_R, 9), fill=navy, anchor="lm")
        bw = max(4, int(abs(val) * scale))
        if val >= 0:
            d.rounded_rectangle([zero_x, cy - 7, zero_x + bw, cy + 7], radius=3, fill=col)
            d.text((zero_x + bw + 5, cy), "+%.1f" % val, font=font(FONT_B, 8), fill=col, anchor="lm")
        else:
            d.rounded_rectangle([zero_x - bw, cy - 7, zero_x, cy + 7], radius=3, fill=col)
            d.text((zero_x - bw - 5, cy), "%.1f" % val, font=font(FONT_B, 8), fill=col, anchor="rm")
    d.text((288, 323), "Sources: Farside Investors, The Block", font=font(FONT_R, 8), fill=slate)
    return base, {"sources": [
        {"file": "AltcoinBuzz Dec 24 2026 ETF flows report", "license": "Facts cited", "url": "https://www.altcoinbuzz.io/bitcoin-etf-inflows-blackrock-ibit", "credit": "AltcoinBuzz / Farside Investors"},
        {"file": "Crypto.news Dec 24 2026 ETF flows report", "license": "Facts cited", "url": "https://crypto.news/bitcoin-etfs-snap-two-day-outflow-streak-as-blackrock-draws-58-7m/", "credit": "Crypto.news / Farside Investors"},
    ], "note": "Editorial ETF flow card by PlainBTC from cited Farside Investors and The Block data."}

def thumb_spf_tether_recovery_dec24():
    """Bright mint-teal security card: Singapore Police Force & Tether recover $3.84M in stolen USDT in 6 hours."""
    base = gradient_bg(top=(236, 250, 246), bottom=(212, 240, 232))
    d = Draw(base)
    ink = (15, 23, 42); slate = (71, 85, 105); teal = (13, 148, 136); teal_dk = (15, 118, 110)
    red = (220, 38, 38); white = (255, 255, 255); bd = (153, 222, 212)
    d.rectangle([0, 0, 640, 6], fill=teal)
    d.rounded_rectangle([24, 18, 252, 40], radius=11, fill=(204, 242, 235), outline=teal, width=1)
    d.text((138, 29), "SINGAPORE POLICE · TETHER", font=font(FONT_B, 8), fill=teal_dk, anchor="mm")
    d.rounded_rectangle([488, 18, 616, 40], radius=11, fill=(254, 226, 226), outline=red, width=1)
    d.text((552, 29), "6-HOUR RECOVERY", font=font(FONT_B, 8), fill=red, anchor="mm")
    d.text((24, 50), "$3.84M in Stolen USDT Recovered", font=font(FONT_B, 24), fill=ink)
    d.text((24, 80), "Singapore Cyber Command & Tether safeguard ~96% of $4M theft", font=font(FONT_R, 11), fill=slate)
    metrics = [
        (24, 104, 212, 182, "RECOVERED", "$3.84M", "3,837,149 USDT", teal),
        (224, 104, 416, 182, "RESPONSE TIME", "6 Hours", "From Nov 25 report", red),
        (428, 104, 616, 182, "TETHER 2026 FROZEN", "$3.7B+", "Illicit assets frozen", teal_dk),
    ]
    for x0, y0, x1, y1, k, v, sub, col in metrics:
        d.rounded_rectangle([x0, y0, x1, y1], radius=9, fill=white, outline=bd, width=1)
        d.rectangle([x0, y0, x1, y0 + 5], fill=col)
        d.text((x0 + 12, y0 + 12), k, font=font(FONT_B, 8), fill=slate)
        d.text((x0 + 12, y0 + 26), v, font=font(FONT_B, 24), fill=col)
        d.text((x0 + 12, y0 + 58), sub, font=font(FONT_R, 9), fill=ink)
    d.rounded_rectangle([24, 196, 616, 326], radius=10, fill=white, outline=bd, width=1)
    d.text((38, 206), "RECOVERY SEQUENCE", font=font(FONT_B, 8), fill=teal_dk)
    d.line([(86, 242), (554, 242)], fill=teal, width=3)
    steps = [("1", "Report", "~$4M stolen", red), ("2", "Trace", "Cross-chain", teal_dk), ("3", "Locate", "1 USDT wallet", teal_dk), ("4", "Freeze", "96% saved", teal)]
    for i, (num, title, sub, col) in enumerate(steps):
        cx = 92 + i * 152
        d.ellipse([cx - 14, 228, cx + 14, 256], fill=col, outline=white, width=2)
        d.text((cx, 242), num, font=font(FONT_B, 11), fill=white, anchor="mm")
        d.text((cx, 272), title, font=font(FONT_B, 12), fill=ink, anchor="mm")
        d.text((cx, 290), sub, font=font(FONT_R, 9), fill=slate, anchor="mm")
    d.text((24, 333), "PLAINBTC.COM", font=font(FONT_B, 8), fill=slate)
    d.text((616, 333), "Sources: Singapore Police Force, Tether (Dec 24, 2026)", font=font(FONT_R, 8), fill=slate, anchor="ra")
    return base, {"sources": [
        {"file": "Singapore Police Force Dec 24 2026 release", "license": "Facts cited", "url": "https://www.police.gov.sg/media-hub/news/2026/12/20261224_police_recover_more_than_usd_3.8_million_in_stolen_cryptocurrency_within_six_hours_through_close_collaboration_with_industry_partner_tether", "credit": "Singapore Police Force"},
        {"file": "Tether Dec 24 2026 press release", "license": "Facts cited", "url": "https://tether.io/news/tether-assists-singapore-police-force-in-recovering-3-84-million-in-stolen-cryptocurrency-within-six-hours/", "credit": "Tether"},
    ], "note": "Editorial security timeline card by PlainBTC from cited SPF and Tether statements."}


def thumb_circle_drift_lawsuit_dec24():
    """Warm parchment & deep burgundy courtroom card: US judge refuses to dismiss Drift hack lawsuit against Circle."""
    base = gradient_bg(top=(250, 245, 235), bottom=(238, 229, 210))
    d = Draw(base)
    ink = (28, 25, 23); slate = (87, 83, 78); burg = (139, 30, 36); burg_dk = (105, 20, 26)
    gold = (161, 98, 7); white = (255, 253, 249); bd = (214, 198, 174)
    d.rectangle([0, 0, 640, 7], fill=burg)
    d.rounded_rectangle([24, 18, 258, 40], radius=11, fill=(246, 230, 230), outline=burg, width=1)
    d.text((141, 29), "U.S. DISTRICT COURT · BOSTON", font=font(FONT_B, 8), fill=burg_dk, anchor="mm")
    d.rounded_rectangle([462, 18, 616, 40], radius=11, fill=(254, 243, 199), outline=gold, width=1)
    d.text((539, 29), "USDC FREEZE LAWSUIT", font=font(FONT_B, 8), fill=gold, anchor="mm")
    d.text((24, 50), "Circle Must Face Drift Hack Suit", font=font(FONT_B, 24), fill=ink)
    d.text((24, 80), "Judge William G. Young certifies 3 state-law questions to Mass. top court", font=font(FONT_R, 11), fill=slate)
    metrics = [
        (24, 104, 212, 186, "DRIFT HACK TOTAL", "$285M+", "Drained April 1, 2026", burg),
        (224, 104, 416, 186, "USDC BRIDGED (CCTP)", "$230M+", "100+ txs in ~8 hours", burg_dk),
        (428, 104, 616, 186, "MASS. HIGH COURT", "3 Questions", "Trial ready by Jul 2027", gold),
    ]
    for x0, y0, x1, y1, k, v, sub, col in metrics:
        d.rounded_rectangle([x0, y0, x1, y1], radius=9, fill=white, outline=bd, width=1)
        d.rectangle([x0, y0, x1, y0 + 5], fill=col)
        d.text((x0 + 12, y0 + 12), k, font=font(FONT_B, 8), fill=slate)
        d.text((x0 + 12, y0 + 27), v, font=font(FONT_B, 23), fill=col)
        d.text((x0 + 12, y0 + 60), sub, font=font(FONT_R, 9), fill=ink)
    d.rounded_rectangle([24, 198, 616, 324], radius=10, fill=white, outline=bd, width=1)
    d.text((38, 208), "ALLEGED BRIDGE PATH & LEGAL TEST", font=font(FONT_B, 8), fill=burg_dk)
    boxes = [
        (38, 228, 168, 308, "Solana", "Drift Protocol\n$285M+ drained", (246, 230, 230), burg),
        (190, 228, 330, 308, "Circle CCTP", "$230M+ USDC\n100+ txs / ~8h", (254, 243, 199), gold),
        (352, 228, 466, 308, "Ethereum", "Minted on\ndestination chain", (241, 245, 249), slate),
        (488, 228, 602, 308, "Mass. SJC", "Duty of care?\n3 legal Qs", (246, 230, 230), burg_dk),
    ]
    for i, (x0, y0, x1, y1, title, sub, bgc, col) in enumerate(boxes):
        d.rounded_rectangle([x0, y0, x1, y1], radius=8, fill=bgc, outline=col, width=1)
        d.text(((x0 + x1) / 2, y0 + 18), title, font=font(FONT_B, 11), fill=col, anchor="mm")
        lines = sub.split("\n")
        d.text(((x0 + x1) / 2, y0 + 44), lines[0], font=font(FONT_R, 9), fill=ink, anchor="mm")
        d.text(((x0 + x1) / 2, y0 + 60), lines[1], font=font(FONT_R, 9), fill=slate, anchor="mm")
        if i < len(boxes) - 1:
            ax = x1 + 4
            bx = boxes[i + 1][0] - 4
            ay = (y0 + y1) / 2
            d.line([(ax, ay), (bx, ay)], fill=burg, width=2)
            d.polygon([(bx, ay), (bx - 5, ay - 4), (bx - 5, ay + 4)], fill=burg)
    d.text((24, 334), "PLAINBTC.COM", font=font(FONT_B, 8), fill=slate)
    d.text((616, 334), "Sources: U.S. District Court (D. Mass.), CryptoSlate, CoinMarketCap", font=font(FONT_R, 8), fill=slate, anchor="ra")
    return base, {"sources": [
        {"file": "CryptoSlate Dec 24 2026 report on Circle Drift lawsuit", "license": "Facts cited", "url": "https://cryptoslate.com/drift-hack-lawsuit-tests-whether-circle-had-a-legal-duty-to-freeze-stolen-funds/", "credit": "CryptoSlate"},
        {"file": "CoinMarketCap Dec 24 2026 report on Judge William Young ruling", "license": "Facts cited", "url": "https://coinmarketcap.com/academy/article/circle-drift-hack-lawsuit-motion-to-dismiss-denied", "credit": "CoinMarketCap"},
    ], "note": "Editorial courtroom summary card by PlainBTC from cited U.S. District Court ruling reports."}

def thumb_scotus_prediction_markets_dec24():
    """Charcoal & burnished gold Supreme Court card: SCOTUS Jan 8 conference on Kalshi, Crypto.com, Robinhood."""
    base = gradient_bg(top=(24, 24, 27), bottom=(39, 39, 42))
    d = Draw(base)
    gold = (245, 158, 11); gold_dk = (180, 83, 9); white = (248, 250, 252)
    muted = (161, 161, 170); card_bg = (34, 34, 40); bd = (82, 82, 91)
    green = (52, 211, 153); red = (248, 113, 113)
    d.rectangle([0, 0, 640, 7], fill=gold)
    d.rounded_rectangle([24, 18, 258, 40], radius=11, fill=(54, 40, 14), outline=gold, width=1)
    d.text((141, 29), "U.S. SUPREME COURT · DOCKET", font=font(FONT_B, 8), fill=gold, anchor="mm")
    d.rounded_rectangle([466, 18, 616, 40], radius=11, fill=(39, 39, 46), outline=bd, width=1)
    d.text((541, 29), "JAN. 8, 2027 CONFERENCE", font=font(FONT_B, 8), fill=white, anchor="mm")
    d.text((24, 50), "SCOTUS Weighs Prediction Markets", font=font(FONT_B, 24), fill=white)
    d.text((24, 80), "Three petitions test federal CFTC authority vs. state gambling laws", font=font(FONT_R, 11), fill=muted)
    dockets = [
        (24, 106, 210, 244, "NO. 26-299", "NJ vs. Kalshi", "3rd Circuit (Apr 6)", "Federal law prevailed", "39 states + DC, 145 tribes", green),
        (222, 106, 418, 244, "NO. 26-338", "Robinhood vs. NV", "9th Circuit (Aug 28)", "State law prevailed", "Appealing Nevada ruling", red),
        (430, 106, 616, 244, "NO. 26-344", "Crypto.com vs. NV", "9th Circuit (Aug 28)", "State law prevailed", "34 states + DC as amici", red),
    ]
    for x0, y0, x1, y1, num, title, circ, res, note, col in dockets:
        d.rounded_rectangle([x0, y0, x1, y1], radius=9, fill=card_bg, outline=bd, width=1)
        d.rectangle([x0, y0, x1, y0 + 5], fill=col)
        d.text((x0 + 12, y0 + 14), num, font=font(FONT_B, 9), fill=gold)
        d.text((x0 + 12, y0 + 32), title, font=font(FONT_B, 14), fill=white)
        d.text((x0 + 12, y0 + 56), circ, font=font(FONT_R, 9), fill=muted)
        d.rounded_rectangle([x0 + 10, y0 + 76, x1 - 10, y0 + 100], radius=5, fill=(24, 24, 27), outline=col, width=1)
        d.text(((x0 + x1) / 2, y0 + 88), res, font=font(FONT_B, 9), fill=col, anchor="mm")
        d.text((x0 + 12, y0 + 114), note, font=font(FONT_R, 8), fill=muted)
    d.rounded_rectangle([24, 256, 616, 322], radius=9, fill=(44, 35, 18), outline=gold_dk, width=1)
    stats = [
        (120, "$120B+", "Kalshi monthly vol. (NV brief)"),
        (320, ">85%", "Share tied to sports"),
        (518, "33 of 39", "Courts sided with states"),
    ]
    for cx, big, lbl in stats:
        d.text((cx, 277), big, font=font(FONT_B, 19), fill=gold, anchor="mm")
        d.text((cx, 304), lbl, font=font(FONT_R, 9), fill=white, anchor="mm")
    d.text((24, 334), "PLAINBTC.COM", font=font(FONT_B, 8), fill=muted)
    d.text((616, 334), "Sources: U.S. Supreme Court dockets, RG.org, BitcoinChaser (Dec 2026)", font=font(FONT_R, 8), fill=muted, anchor="ra")
    return base, {"sources": [
        {"file": "RG.org Dec 22-23 2026 SCOTUS docket coverage", "license": "Facts cited", "url": "https://rg.org/news/prediction-markets/supreme-court-jan-8-conference-kalshi-crypto-com-prediction-markets-le", "credit": "RG.org"},
        {"file": "BitcoinChaser Dec 24 2026 SCOTUS conference report", "license": "Facts cited", "url": "https://bitcoinchaser.com/supreme-court-jan-8-prediction-market-cases-kalshi-crypto-com/", "credit": "BitcoinChaser"},
    ], "note": "Editorial docket comparison card by PlainBTC from cited U.S. Supreme Court filings."}

def thumb_btc_50k_christmas_day_dec25():
    """Warm cranberry and cream Christmas card: Bitcoin tops $50,000 on Dec 25, Kraken high $50,937, shorts 74.2% of liquidations."""
    base = gradient_bg(top=(127, 29, 29), bottom=(69, 10, 10))
    d = Draw(base)
    cream = (255, 251, 235); gold = (252, 211, 77); white = (255, 255, 255); soft = (254, 226, 226)
    green = (22, 101, 52); ink = (69, 10, 10)
    d.rectangle([0, 0, 640, 6], fill=gold)
    d.rounded_rectangle([24, 18, 214, 40], radius=11, fill=(153, 27, 27), outline=gold, width=1)
    d.text((119, 29), "CHRISTMAS DAY MARKET  ·  DEC 25", font=font(FONT_B, 8), fill=gold, anchor="mm")
    d.text((24, 50), "Bitcoin tops", font=font(FONT_B, 24), fill=white)
    d.text((24, 78), "$50,000 again", font=font(FONT_B, 24), fill=gold)
    d.text((24, 106), "First time since Dec 10", font=font(FONT_R, 11), fill=soft)
    d.rounded_rectangle([24, 122, 262, 214], radius=10, fill=cream)
    d.text((38, 132), "KRAKEN BTC/USD DAY HIGH", font=font(FONT_B, 8), fill=green)
    d.text((38, 146), "$50,937", font=font(FONT_B, 36), fill=ink)
    d.text((38, 192), "10:00 UTC hour, then eased to ~$49,770", font=font(FONT_R, 8), fill=(120, 53, 15))
    d.rounded_rectangle([24, 226, 262, 322], radius=10, fill=(153, 27, 27), outline=(185, 28, 28), width=1)
    d.text((38, 236), "24H CRYPTO LIQUIDATIONS (COINGLASS)", font=font(FONT_B, 8), fill=gold)
    d.text((38, 250), "$462.29M", font=font(FONT_B, 24), fill=white)
    d.text((38, 284), "Shorts $342.82M  ·  74.2% of total", font=font(FONT_B, 10), fill=soft)
    d.text((38, 302), "Largest: $32.13M BTC short on Hyperliquid", font=font(FONT_R, 8), fill=soft)
    # mini chart panel from frozen Kraken hourly closes
    d.rounded_rectangle([282, 50, 616, 322], radius=10, fill=cream)
    d.text((296, 60), "KRAKEN BTC/USD, HOURLY CLOSES (UTC)", font=font(FONT_B, 8), fill=ink)
    rows = json.loads((ROOT / "tools/data/kraken-XBTUSD-1h-dec23-25-2026.json").read_text())["result"]["XXBTZUSD"]
    start = datetime(2026, 12, 24, 0, tzinfo=timezone.utc).timestamp()
    pts = [(x[0], float(x[4])) for x in rows if x[0] >= start]
    x0, x1, y0, y1 = 300, 602, 92, 292
    lo, hi = 47500, 51200
    def X(t): return x0 + (t - pts[0][0]) / (pts[-1][0] - pts[0][0]) * (x1 - x0)
    def Y(v): return y1 - (v - lo) / (hi - lo) * (y1 - y0)
    ylev = Y(50000)
    xx = x0
    while xx < x1:
        d.line([(xx, ylev), (min(xx + 6, x1), ylev)], fill=green, width=1)
        xx += 11
    d.text((x1, ylev - 9), "$50,000", font=font(FONT_B, 8), fill=green, anchor="ra")
    line = [(X(t), Y(v)) for t, v in pts]
    d.line(line, fill=(194, 65, 12), width=2)
    hx = X(datetime(2026, 12, 25, 10, 30, tzinfo=timezone.utc).timestamp()); hy = Y(50937.2)
    d.ellipse([hx - 4, hy - 4, hx + 4, hy + 4], fill=green)
    d.text((hx - 8, hy - 8), "$50,937", font=font(FONT_B, 9), fill=green, anchor="rb")
    d.text((x0, 300), "Dec 24", font=font(FONT_R, 8), fill=(120, 53, 15))
    d.text((x1, 300), "Dec 25", font=font(FONT_R, 8), fill=(120, 53, 15), anchor="ra")
    d.text((24, 334), "PLAINBTC.COM", font=font(FONT_B, 8), fill=soft)
    d.text((616, 334), "Sources: Kraken, CoinGlass via The Crypto Times, CoinDesk (Dec 25, 2026)", font=font(FONT_R, 8), fill=soft, anchor="ra")
    return base, {"sources": [
        {"file": "Kraken public OHLC BTC/USD hourly", "license": "Public market data", "url": "https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=60", "credit": "Kraken"},
        {"file": "The Crypto Times Dec 25 2026 BTC $50K report", "license": "Facts cited", "url": "https://www.cryptotimes.io/2026/12/25/bitcoin-price-today-btc-retakes-50k-on-christmas-day-wiping-out-343m-in-bearish-bets/", "credit": "The Crypto Times / CoinGlass"},
    ], "note": "Editorial Christmas Day price card by PlainBTC from Kraken hourly data and cited liquidation figures."}


def thumb_btc_etf_christmas_eve_dec25():
    """Light mint and pine card: US spot Bitcoin ETFs +$281.7M on Christmas Eve, week flips to +$7.6M."""
    base = gradient_bg(top=(236, 253, 245), bottom=(209, 250, 229))
    d = Draw(base)
    pine = (6, 78, 59); green = (21, 128, 61); red = (185, 28, 28); ink = (15, 23, 42); slate = (71, 85, 105)
    white = (255, 255, 255); bd = (167, 243, 208)
    d.rectangle([0, 0, 640, 6], fill=pine)
    d.rounded_rectangle([24, 18, 226, 40], radius=11, fill=pine)
    d.text((125, 29), "US SPOT BITCOIN ETFs  ·  DEC 24", font=font(FONT_B, 8), fill=white, anchor="mm")
    d.text((24, 52), "Christmas Eve inflow:", font=font(FONT_B, 20), fill=pine)
    d.text((24, 78), "+$281.7M", font=font(FONT_B, 40), fill=green)
    d.text((24, 128), "Largest daily inflow since Dec 8", font=font(FONT_R, 10), fill=slate)
    rows = [("Fidelity FBTC", "+$140.8M"), ("BlackRock IBIT", "+$135.7M"), ("Bitwise BITB", "+$5.2M")]
    for i, (n, v) in enumerate(rows):
        y = 152 + i * 40
        d.rounded_rectangle([24, y, 262, y + 32], radius=7, fill=white, outline=bd, width=1)
        d.text((36, y + 16), n, font=font(FONT_B, 10), fill=ink, anchor="lm")
        d.text((250, y + 16), v, font=font(FONT_B, 12), fill=green, anchor="rm")
    d.rounded_rectangle([24, 276, 262, 322], radius=7, fill=(255, 255, 255), outline=(199, 210, 254), width=1)
    d.text((36, 288), "ETHER ETFs: +$36.4M on Dec 24", font=font(FONT_B, 9), fill=(67, 56, 202))
    d.text((36, 304), "Week: +$16.8M, ahead of Bitcoin funds", font=font(FONT_R, 9), fill=ink)
    # weekly bars
    d.rounded_rectangle([282, 50, 616, 322], radius=10, fill=white, outline=bd, width=1)
    d.text((296, 60), "DAILY NET FLOWS, CHRISTMAS WEEK ($M)", font=font(FONT_B, 8), fill=pine)
    zero = 222; scale = 0.36
    d.line([(296, zero), (602, zero)], fill=(148, 163, 184), width=1)
    bars = [("Mon 21", -216.6), ("Tue 22", -77.3), ("Wed 23", 19.8), ("Thu 24", 281.7)]
    for i, (lbl, v) in enumerate(bars):
        cx = 330 + i * 72
        h = abs(v) * scale
        col = green if v > 0 else red
        if v >= 0:
            d.rectangle([cx - 22, zero - h, cx + 22, zero], fill=col)
            d.text((cx, zero - h - 10), "+%.1f" % v, font=font(FONT_B, 9), fill=col, anchor="mm")
        else:
            d.rectangle([cx - 22, zero, cx + 22, zero + h], fill=col)
            d.text((cx, zero + h - 11), "%.1f" % v, font=font(FONT_B, 9), fill=white, anchor="mm")
        d.text((cx, 306), lbl, font=font(FONT_R, 8), fill=slate, anchor="mm")
    d.rounded_rectangle([470, 76, 604, 104], radius=6, fill=(236, 253, 245), outline=green, width=1)
    d.text((537, 90), "Week total: +$7.6M", font=font(FONT_B, 9), fill=green, anchor="mm")
    d.text((24, 334), "PLAINBTC.COM", font=font(FONT_B, 8), fill=slate)
    d.text((616, 334), "Sources: Farside Investors via NewsBTC, Crypto Breaking News (Dec 25, 2026)", font=font(FONT_R, 8), fill=slate, anchor="ra")
    return base, {"sources": [
        {"file": "NewsBTC Dec 25 2026 Christmas Eve ETF flows", "license": "Facts cited", "url": "https://www.newsbtc.com/bitcoin-news/bitcoin-etfs-christmas-eve-inflows/", "credit": "NewsBTC / Farside Investors"},
        {"file": "Crypto Breaking News Dec 25 2026 ETF flows", "license": "Facts cited", "url": "https://www.cryptobreaking.com/bitcoin-etfs-reverse-weekly-outflows/", "credit": "Crypto Breaking News / Farside Investors"},
    ], "note": "Editorial ETF flow card by PlainBTC from cited Farside Investors data."}




def thumb_lido_launchnodes_exit_dec25():
    """Cool slate-teal & indigo validator migration schematic: Lido Launchnodes precautionary exit."""
    base = gradient_bg(top=(240, 249, 255), bottom=(224, 242, 254))
    d = Draw(base)
    teal = (15, 118, 110); indigo = (49, 46, 129); ink = (15, 23, 42); slate = (71, 85, 105)
    white = (255, 255, 255); bd = (186, 230, 253); amber = (180, 83, 9); green = (21, 128, 61)
    d.rectangle([0, 0, 640, 7], fill=teal)
    d.rounded_rectangle([24, 18, 280, 40], radius=11, fill=indigo)
    d.text((152, 29), "ETHEREUM STAKING  ·  DEC 25, 2026", font=font(FONT_B, 8), fill=white, anchor="mm")
    d.text((24, 50), "Launchnodes exits Lido", font=font(FONT_B, 22), fill=ink)
    d.text((24, 76), "validators after breach", font=font(FONT_B, 22), fill=teal)
    d.text((24, 106), "Orderly migration to Curated Module V2; no action for stETH holders", font=font(FONT_R, 10), fill=slate)

    # Schematic flow bar (3 nodes connected by arrows)
    d.rounded_rectangle([24, 128, 616, 204], radius=10, fill=white, outline=bd, width=1)
    # Node 1
    d.rounded_rectangle([38, 140, 198, 192], radius=8, fill=(254, 243, 199), outline=(252, 211, 77), width=1)
    d.text((118, 156), "LAUNCHNODES", font=font(FONT_B, 9), fill=amber, anchor="mm")
    d.text((118, 175), "Offline since Dec 23*", font=font(FONT_R, 9), fill=ink, anchor="mm")
    # Arrow 1
    d.line([(204, 166), (234, 166)], fill=teal, width=2)
    d.polygon([(234, 161), (242, 166), (234, 171)], fill=teal)
    # Node 2
    d.rounded_rectangle([248, 140, 396, 192], radius=8, fill=(224, 231, 255), outline=(165, 180, 252), width=1)
    d.text((322, 156), "CONSOLIDATION", font=font(FONT_B, 9), fill=indigo, anchor="mm")
    d.text((322, 175), "~20-day ETH queue", font=font(FONT_R, 9), fill=ink, anchor="mm")
    # Arrow 2
    d.line([(402, 166), (432, 166)], fill=teal, width=2)
    d.polygon([(432, 161), (440, 166), (432, 171)], fill=teal)
    # Node 3
    d.rounded_rectangle([446, 140, 602, 192], radius=8, fill=(209, 250, 229), outline=(110, 231, 183), width=1)
    d.text((524, 156), "LIDO CMv2 POOL", font=font(FONT_B, 9), fill=green, anchor="mm")
    d.text((524, 175), "Other node operators", font=font(FONT_R, 9), fill=ink, anchor="mm")

    # Bottom 3 metric tiles
    tiles = [
        ("1,164", "Offline validators*", "CMv1 #30 & CMv2 #27", indigo),
        ("185,305 ETH", "~$289M staked*", "~48 ETH missed by Dec 25*", teal),
        ("No key leak", "Lido statement", "No elevated slashing risk", green),
    ]
    for i, (big, sub, note, col) in enumerate(tiles):
        x0 = 24 + i * 202
        x1 = x0 + 188
        d.rounded_rectangle([x0, 218, x1, 318], radius=10, fill=white, outline=bd, width=1)
        d.rectangle([x0, 218, x1, 224], fill=col)
        d.text((x0 + 14, 234), big, font=font(FONT_B, 21), fill=col)
        d.text((x0 + 14, 266), sub, font=font(FONT_B, 10), fill=ink)
        d.text((x0 + 14, 286), note, font=font(FONT_R, 9), fill=slate)

    d.text((24, 326), "*BlockPinned onchain estimates on Lido forum; not confirmed by Lido.", font=font(FONT_R, 8), fill=slate)
    return base, {"sources": [
        {"title": "Lido Governance Forum security disclosure", "license": "public disclosure"},
        {"title": "BlockPinned onchain analysis via Lido forum & Cointelegraph", "license": "cited data"},
    ], "note": "Editorial validator-migration card by PlainBTC from Lido Finance and BlockPinned data."}


def thumb_crypto_dats_reckoning_dec25():
    """Warm charcoal-espresso & amber-gold financial ledger card: 2026 crypto treasury mNAV & holdings."""
    base = gradient_bg(top=(28, 25, 23), bottom=(41, 37, 36))
    d = Draw(base)
    gold = (245, 158, 11); amber = (217, 119, 6); cream = (250, 245, 238); muted = (168, 162, 158)
    panel = (52, 47, 44); bd = (87, 83, 78); red = (248, 113, 113); green = (74, 222, 128)
    d.rectangle([0, 0, 640, 7], fill=gold)
    d.rounded_rectangle([24, 18, 284, 40], radius=11, fill=amber)
    d.text((154, 29), "CORPORATE TREASURIES  ·  2026", font=font(FONT_B, 8), fill=(28, 25, 23), anchor="mm")
    d.text((24, 50), "Crypto treasury stocks", font=font(FONT_B, 22), fill=cream)
    d.text((24, 76), "trade below asset value", font=font(FONT_B, 22), fill=gold)
    d.text((24, 106), "Mid-December 2026 mNAV ratios vs. 1.0x parity (The Block)", font=font(FONT_R, 10), fill=muted)

    # Left panel: mNAV bar chart
    d.rounded_rectangle([24, 126, 396, 322], radius=10, fill=panel, outline=bd, width=1)
    d.text((38, 138), "MARKET CAP TO CRYPTO HOLDINGS (mNAV)", font=font(FONT_B, 8), fill=gold)
    bars = [
        ("Twenty One (XXI)", 1.27, green),
        ("Bitmine (BMNR)", 0.78, gold),
        ("Strategy (MSTR)", 0.61, amber),
        ("Metaplanet", 0.54, red),
        ("Strive", 0.44, red),
    ]
    bar_x0 = 166; bar_max_w = 175; max_val = 1.40
    # 1.0x parity dashed line
    px = int(bar_x0 + (1.0 / max_val) * bar_max_w)
    for yy in range(158, 304, 8):
        d.line([(px, yy), (px, min(yy + 4, 304))], fill=(214, 211, 209), width=1)
    d.text((px, 308), "1.0x parity", font=font(FONT_R, 8), fill=muted, anchor="mm")

    for i, (name, val, col) in enumerate(bars):
        y = 162 + i * 28
        d.text((38, y + 3), name, font=font(FONT_R, 10), fill=cream)
        d.rounded_rectangle([bar_x0, y, bar_x0 + bar_max_w, y + 16], radius=4, fill=(36, 33, 31))
        bw = max(12, int((val / max_val) * bar_max_w))
        d.rounded_rectangle([bar_x0, y, bar_x0 + bw, y + 16], radius=4, fill=col)
        d.text((384, y + 2), f"{val:.2f}x", font=font(FONT_B, 10), fill=col, anchor="ra")

    # Right panel: Public holdings summary
    d.rounded_rectangle([412, 126, 616, 322], radius=10, fill=panel, outline=bd, width=1)
    d.text((426, 138), "PUBLIC HOLDINGS (MID-DEC)", font=font(FONT_B, 8), fill=gold)
    holdings = [
        ("1.24M BTC", "~$55.7B across public firms", gold),
        ("7.92M ETH", "$11.5B across 29 entities", (129, 140, 248)),
        ("19.59M SOL", "7 firms, all below 1.0x mNAV", (45, 212, 191)),
    ]
    for i, (big, desc, col) in enumerate(holdings):
        y = 162 + i * 52
        d.text((426, y), big, font=font(FONT_B, 18), fill=col)
        d.text((426, y + 24), desc, font=font(FONT_R, 9), fill=muted)
        if i < 2:
            d.line([(426, y + 43), (602, y + 43)], fill=(68, 64, 60), width=1)

    d.text((24, 328), "Source: The Block Crypto DATs report & Bitcoin Treasuries (Dec 25, 2026).", font=font(FONT_R, 8), fill=muted)
    return base, {"sources": [
        {"title": "The Block Crypto DATs 2026 report & Bitcoin Treasuries", "license": "cited data"},
    ], "note": "Editorial corporate crypto treasury card by PlainBTC from cited The Block data."}


def thumb_coinbase_christmas_bug_dec25():
    """Warm ivory and crimson security card: Coinbase Christmas Day deposit-processing bug exploit."""
    base = gradient_bg(top=(255, 247, 245), bottom=(254, 232, 228))
    d = Draw(base)
    crimson = (153, 27, 27); rose = (190, 18, 60); ink = (17, 24, 39); slate = (75, 85, 99)
    white = (255, 255, 255); bd = (252, 165, 165); green = (21, 128, 61); navy = (30, 58, 138)
    d.rectangle([0, 0, 640, 7], fill=crimson)
    d.rounded_rectangle([24, 18, 252, 40], radius=11, fill=crimson)
    d.text((138, 29), "SECURITY ALERT  ·  DEC 25, 2026", font=font(FONT_B, 8), fill=white, anchor="mm")
    d.text((24, 52), "Coinbase deposit bug", font=font(FONT_B, 22), fill=ink)
    d.text((24, 78), "Corporate cash taken", font=font(FONT_B, 22), fill=crimson)
    d.text((24, 108), "Patched Friday morning; user accounts unaffected", font=font(FONT_R, 10), fill=slate)

    # Left panel: Coinbase confirmed
    d.rounded_rectangle([24, 132, 310, 320], radius=10, fill=white, outline=(229, 231, 235), width=1)
    d.rounded_rectangle([36, 144, 194, 164], radius=6, fill=(220, 252, 231))
    d.text((115, 154), "COINBASE CONFIRMED", font=font(FONT_B, 8), fill=green, anchor="mm")
    left_rows = [
        ("Cause", "Deposit-processing bug"),
        ("Status", "Patched Dec 25 AM"),
        ("Customer funds", "Safe & unaffected"),
        ("System access", "None detected"),
        ("Loss figure", "Undisclosed"),
    ]
    for i, (k, v) in enumerate(left_rows):
        y = 176 + i * 27
        d.text((38, y), k, font=font(FONT_R, 9), fill=slate)
        d.text((296, y), v, font=font(FONT_B, 9), fill=green if i in (1, 2) else ink, anchor="ra")
        if i < len(left_rows) - 1:
            d.line([(38, y + 18), (296, y + 18)], fill=(243, 244, 246), width=1)

    # Right panel: Onchain trackers
    d.rounded_rectangle([326, 52, 616, 320], radius=10, fill=white, outline=bd, width=1)
    d.rounded_rectangle([340, 66, 560, 86], radius=6, fill=(254, 226, 226))
    d.text((450, 76), "ONCHAIN TRACKERS (UNCONFIRMED)", font=font(FONT_B, 8), fill=crimson, anchor="mm")
    d.text((340, 98), "MLM estimate", font=font(FONT_R, 9), fill=slate)
    d.text((340, 112), "$80M", font=font(FONT_B, 30), fill=crimson)
    d.text((478, 98), "Lookonchain", font=font(FONT_R, 9), fill=slate)
    d.text((478, 112), "$86M", font=font(FONT_B, 30), fill=rose)

    d.line([(340, 156), (602, 156)], fill=(243, 244, 246), width=1)
    d.text((340, 166), "REPORTED SWAP BREAKDOWN (MLM)", font=font(FONT_B, 8), fill=navy)
    # Two horizontal bars
    d.text((340, 186), "38,000 ETH", font=font(FONT_B, 10), fill=ink)
    d.text((602, 186), "~$61.0M", font=font(FONT_B, 10), fill=navy, anchor="ra")
    d.rounded_rectangle([340, 202, 602, 220], radius=5, fill=(241, 245, 249))
    d.rounded_rectangle([340, 202, 535, 220], radius=5, fill=navy)

    d.text((340, 232), "DAI stablecoin", font=font(FONT_B, 10), fill=ink)
    d.text((602, 232), "$18.7M", font=font(FONT_B, 10), fill=crimson, anchor="ra")
    d.rounded_rectangle([340, 248, 602, 266], radius=5, fill=(241, 245, 249))
    d.rounded_rectangle([340, 248, 408, 266], radius=5, fill=crimson)

    d.text((340, 280), "Withdrawn mostly in USDC + cbBTC.", font=font(FONT_R, 9), fill=slate)
    d.text((340, 296), "Coinbase did not confirm analyst totals.", font=font(FONT_R, 9), fill=slate)

    d.text((24, 334), "PLAINBTC.COM", font=font(FONT_B, 8), fill=slate)
    d.text((616, 334), "Sources: Coinbase X, CoinDesk, Cointelegraph (Dec 25, 2026)", font=font(FONT_R, 8), fill=slate, anchor="ra")
    return base, {"sources": [
        {"file": "CoinDesk Dec 25 2026 Coinbase exploit report", "license": "Facts cited", "url": "https://www.coindesk.com/business/2026/12/25/coinbase-exploited-for-usd80-million", "credit": "CoinDesk"},
        {"file": "Cointelegraph Dec 25 2026 Coinbase exploit report", "license": "Facts cited", "url": "https://cointelegraph.com/news/coinbase-christmas-day-exploit-user-funds-safe", "credit": "Cointelegraph"},
    ], "note": "Editorial security card by PlainBTC contrasting Coinbase official statements with third-party analyst estimates."}


def thumb_deribit_christmas_options_dec25():
    """Warm parchment, deep indigo and amber card: Deribit ~$11B Christmas options expiry settles BTC at $49,697."""
    base = gradient_bg(top=(254, 249, 238), bottom=(245, 235, 214))
    d = Draw(base)
    indigo = (30, 27, 75); amber = (180, 83, 9); gold = (217, 119, 6); ink = (17, 24, 39)
    slate = (71, 85, 105); white = (255, 255, 255); bd = (226, 210, 178); red = (185, 28, 28)
    d.rectangle([0, 0, 640, 7], fill=indigo)
    d.rounded_rectangle([24, 18, 274, 40], radius=11, fill=indigo)
    d.text((149, 29), "DERIBIT OPTIONS EXPIRY  ·  DEC 25", font=font(FONT_B, 8), fill=(254, 243, 199), anchor="mm")
    d.text((24, 52), "BTC settles at", font=font(FONT_B, 18), fill=indigo)
    d.text((24, 74), "$49,697", font=font(FONT_B, 38), fill=amber)
    d.text((24, 120), "Official 08:00 UTC Deribit delivery price", font=font(FONT_R, 9), fill=slate)

    # Left stat boxes
    stats = [
        ("COMBINED EXPIRY", "$10.83B-$11.06B", "195K BTC + 869K ETH"),
        ("MAX PAIN GAP", "-17.2% below $60K", "Calls $50K+ worthless"),
        ("ETH DELIVERY", "$1,572.20", "Put/call: BTC 0.58 · ETH 0.41"),
    ]
    for i, (lbl, big, sub) in enumerate(stats):
        y = 142 + i * 58
        d.rounded_rectangle([24, y, 270, y + 50], radius=8, fill=white, outline=bd, width=1)
        d.text((36, y + 7), lbl, font=font(FONT_B, 7), fill=slate)
        d.text((36, y + 18), big, font=font(FONT_B, 13), fill=indigo if i != 1 else red)
        d.text((36, y + 36), sub, font=font(FONT_R, 8), fill=slate)

    # Right panel: Settlement vs major strikes bar chart
    d.rounded_rectangle([288, 52, 616, 316], radius=10, fill=white, outline=bd, width=1)
    d.text((304, 64), "SETTLEMENT VS. MAJOR BTC CALL STRIKES", font=font(FONT_B, 8), fill=indigo)
    bars = [
        ("Settlement", 49.7, "$49,697", gold),
        ("First OTM call", 50.0, "$50,000", slate),
        ("Max pain", 60.0, "$60,000", red),
        ("Top call OI", 80.0, "$80,000", indigo),
        ("Q2-Q3 block", 100.0, "$100,000", (100, 116, 139)),
        ("Top legacy", 120.0, "$120,000", (148, 163, 184)),
    ]
    max_v = 120.0
    x0 = 390; max_w = 160
    for i, (lbl, val, vtxt, col) in enumerate(bars):
        y = 92 + i * 34
        bw = int((val / max_v) * max_w)
        d.text((382, y + 10), lbl, font=font(FONT_B if i in (0, 2) else FONT_R, 9), fill=ink, anchor="rm")
        d.rounded_rectangle([x0, y + 2, x0 + bw, y + 20], radius=4, fill=col)
        d.text((x0 + bw + 6, y + 11), vtxt, font=font(FONT_B, 9), fill=col, anchor="lm")

    d.text((304, 296), "Cash-settled · No spot BTC moved between wallets", font=font(FONT_R, 8), fill=slate)
    d.text((24, 334), "PLAINBTC.COM", font=font(FONT_B, 8), fill=slate)
    d.text((616, 334), "Sources: Deribit via FinanceFeeds, CryptoBriefing (Dec 25, 2026)", font=font(FONT_R, 8), fill=slate, anchor="ra")
    return base, {"sources": [
        {"file": "FinanceFeeds Dec 25 2026 Deribit settlement report", "license": "Facts cited", "url": "https://financefeeds.com/bitcoin-christmas-options-expiry-settlement/", "credit": "FinanceFeeds / Deribit"},
        {"file": "CryptoBriefing Dec 25 2026 options expiry report", "license": "Facts cited", "url": "https://cryptobriefing.com/bitcoin-ethereum-options-10-83-billion-expiry/", "credit": "CryptoBriefing"},
    ], "note": "Editorial derivatives settlement card by PlainBTC from published Deribit Dec 25, 2026 delivery prices."}


def thumb_xrp_escrowburn_dec26():
    """Deep violet and mint escrow card: XRP community EscrowBurn proposal targeting 30.8B XRP."""
    base = gradient_bg(top=(46, 16, 101), bottom=(76, 29, 149))
    d = Draw(base)
    white = (255, 255, 255); lav = (221, 214, 254); mint = (94, 234, 212); amber = (253, 224, 71)
    panel = (91, 33, 182); bd = (167, 139, 250)
    d.rectangle([0, 0, 640, 7], fill=mint)
    d.rounded_rectangle([24, 18, 300, 40], radius=11, fill=mint)
    d.text((162, 29), "XRP LEDGER PROPOSAL  ·  DEC 24, 2026", font=font(FONT_B, 8), fill=(46, 16, 101), anchor="mm")
    d.text((24, 50), "EscrowBurn targets", font=font(FONT_B, 22), fill=white)
    d.text((24, 76), "30.8B XRP in escrow", font=font(FONT_B, 22), fill=mint)
    d.text((24, 106), "Proposal only: validators have not started voting", font=font(FONT_R, 10), fill=lav)

    # Left: escrow vault block
    d.rounded_rectangle([24, 130, 318, 318], radius=10, fill=white)
    d.text((40, 142), "XRP IN RIPPLE'S ESCROWS", font=font(FONT_B, 9), fill=(91, 33, 182))
    d.text((40, 158), "30.8 billion", font=font(FONT_B, 32), fill=(46, 16, 101))
    d.text((40, 200), "about $25.3 billion", font=font(FONT_B, 13), fill=(15, 118, 110))
    rows = [("Escrow contracts", "97"), ("Share of all XRP", "30.8%"), ("Schedule runs to", "July 2029")]
    for i, (k, v) in enumerate(rows):
        y = 230 + i * 28
        d.text((40, y), k, font=font(FONT_R, 10), fill=(75, 85, 99))
        d.text((302, y), v, font=font(FONT_B, 11), fill=(46, 16, 101), anchor="ra")
        if i < 2: d.line([(40, y + 20), (302, y + 20)], fill=(229, 231, 235), width=1)

    # Right: two outcome boxes
    d.rounded_rectangle([334, 130, 616, 218], radius=10, fill=panel, outline=bd, width=1)
    d.text((350, 140), "TODAY'S RULES", font=font(FONT_B, 9), fill=mint)
    d.text((350, 156), "Escrow unlocks, XRP", font=font(FONT_B, 13), fill=white)
    d.text((350, 174), "returns to Ripple", font=font(FONT_B, 13), fill=white)
    d.text((350, 196), "Up to 1B XRP each month", font=font(FONT_R, 9), fill=lav)

    d.rounded_rectangle([334, 230, 616, 318], radius=10, fill=panel, outline=amber, width=1)
    d.text((350, 240), "IF ESCROWBURN IS ENABLED", font=font(FONT_B, 9), fill=amber)
    d.text((350, 256), "Finishing a listed escrow", font=font(FONT_B, 13), fill=white)
    d.text((350, 274), "destroys the XRP", font=font(FONT_B, 13), fill=white)
    d.text((350, 296), "Needs over 80% of validators for 2 weeks", font=font(FONT_R, 9), fill=lav)

    d.text((24, 332), "PLAINBTC.COM", font=font(FONT_B, 8), fill=lav)
    d.text((616, 332), "Sources: XRPL-Standards proposal #817, CryptoSlate", font=font(FONT_R, 8), fill=lav, anchor="ra")
    return base, {"sources": [
        {"title": "XRPL-Standards GitHub discussion #817: EscrowBurn", "license": "public proposal", "url": "https://github.com/XRPLF/XRPL-Standards/discussions/817"},
        {"title": "CryptoSlate Dec 25 2026 XRP escrow proposal report", "license": "Facts cited", "url": "https://cryptoslate.com/xrps-brutal-year-ends-with-a-proposal-to-destroy-25-billion-of-ripples-holdings/"},
    ], "note": "Editorial escrow proposal card by PlainBTC from the EscrowBurn proposal and CryptoSlate."}


def thumb_bybit_freeze_dec26():
    """Light mint and deep teal freeze card: Bybit freezes 604,095 USDC linked to the Coinbase exploit."""
    base = gradient_bg(top=(240, 253, 250), bottom=(204, 251, 241))
    d = Draw(base)
    teal = (15, 118, 110); deep = (19, 78, 74); ink = (17, 24, 39); slate = (71, 85, 105)
    white = (255, 255, 255); bd = (153, 246, 228); red = (185, 28, 28)
    d.rectangle([0, 0, 640, 7], fill=teal)
    d.rounded_rectangle([24, 18, 292, 40], radius=11, fill=deep)
    d.text((158, 29), "EXPLOIT FOLLOW-UP  ·  DEC 26, 2026", font=font(FONT_B, 8), fill=(204, 251, 241), anchor="mm")
    d.text((24, 50), "Bybit freezes 604,095", font=font(FONT_B, 22), fill=ink)
    d.text((24, 76), "USDC tied to Coinbase", font=font(FONT_B, 22), fill=teal)
    d.text((24, 106), "Traced by on-chain investigator Darcy to six deposit addresses", font=font(FONT_R, 10), fill=slate)

    # horizontal bars by network
    d.rounded_rectangle([24, 128, 420, 318], radius=10, fill=white, outline=bd, width=1)
    d.text((38, 138), "FROZEN USDC BY NETWORK", font=font(FONT_B, 9), fill=teal)
    bars = [("Ethereum", 401992.28, "401,992"), ("Base", 154016.69, "154,017"), ("Arbitrum", 42956.70, "42,957"), ("ETH + Optimism", 5129.21, "5,129")]
    for i, (lbl, v, txt) in enumerate(bars):
        y = 162 + i * 37
        d.text((38, y + 8), lbl, font=font(FONT_B, 9), fill=ink, anchor="lm")
        bw = max(4, int(v / 401992.28 * 190))
        d.rounded_rectangle([128, y, 128 + bw, y + 17], radius=4, fill=teal if i == 0 else (45, 212, 191))
        d.text((128 + bw + 6, y + 8), txt, font=font(FONT_B, 9), fill=deep, anchor="lm")
    d.text((38, 302), "17 transactions, per Darcy via Blockonomi", font=font(FONT_R, 8), fill=slate)

    # right stat tiles
    tiles = [("SIX", "Bybit deposit addresses"), ("< 1%", "of estimated $80M-$86M"), ("SAFE", "Coinbase: customer funds")]
    for i, (big, sub) in enumerate(tiles):
        y = 128 + i * 65
        d.rounded_rectangle([434, y, 616, y + 57], radius=10, fill=deep)
        d.text((448, y + 8), big, font=font(FONT_B, 18), fill=(94, 234, 212) if i != 1 else (253, 224, 71))
        d.text((448, y + 36), sub, font=font(FONT_R, 9), fill=(204, 251, 241))

    d.text((24, 332), "PLAINBTC.COM", font=font(FONT_B, 8), fill=slate)
    d.text((616, 332), "Sources: Darcy via Crypto Briefing, CoinGape, Blockonomi", font=font(FONT_R, 8), fill=slate, anchor="ra")
    return base, {"sources": [
        {"title": "Crypto Briefing Dec 26 2026 Bybit freeze report", "license": "Facts cited", "url": "https://cryptobriefing.com/bybit-freezes-usdc-coinbase-exploit/"},
        {"title": "Blockonomi Dec 26 2026 Bybit freeze report", "license": "Facts cited", "url": "https://blockonomi.com/bybit-freezes-604k-in-usdc-linked-to-85-6m-coinbase-exploit/"},
    ], "note": "Editorial freeze card by PlainBTC from investigator Darcy's figures as reported Dec 26, 2026."}



def thumb_coinbase_86m_hack_dec26():
    """Warm cream editorial ledger & crimson/navy card: Coinbase Christmas Day hack (~$86M) exceeds $61.7M Q3 operating income."""
    base = gradient_bg(top=(253, 248, 243), bottom=(245, 235, 224))
    d = Draw(base)
    crimson = (153, 27, 27); navy = (30, 58, 138); ink = (17, 24, 39); slate = (71, 85, 105)
    white = (255, 255, 255); bd = (214, 211, 209); amber = (180, 83, 9)
    d.rectangle([0, 0, 640, 7], fill=crimson)
    d.rounded_rectangle([24, 18, 294, 40], radius=11, fill=crimson)
    d.text((159, 29), "ONCHAIN ANALYSIS  ·  DEC 26, 2026", font=font(FONT_B, 8), fill=white, anchor="mm")
    d.text((24, 50), "Coinbase hack hits ~$86M,", font=font(FONT_B, 22), fill=ink)
    d.text((24, 76), "exceeding Q3 operating income", font=font(FONT_B, 20), fill=crimson)
    d.text((24, 104), "Onchain trackers trace 43-44 wallets; Coinbase says customer funds are safe", font=font(FONT_R, 10), fill=slate)

    # Left comparison card
    d.rounded_rectangle([24, 128, 376, 318], radius=10, fill=white, outline=bd, width=1)
    d.text((38, 138), "ESTIMATED LOSS VS. Q3 OPERATING INCOME", font=font(FONT_B, 9), fill=navy)
    rows = [
        ("Bitquery (44 wallets)", 87.5, "$87.5M", crimson),
        ("The Block (43 wallets)", 86.4, "$86.4M", (185, 28, 28)),
        ("Q3 operating income", 61.7, "$61.7M", navy),
    ]
    for i, (lbl, val, txt, col) in enumerate(rows):
        y = 164 + i * 44
        d.text((38, y), lbl, font=font(FONT_B, 9), fill=ink)
        bw = int(val / 87.5 * 240)
        d.rounded_rectangle([38, y + 16, 38 + bw, y + 32], radius=4, fill=col)
        d.text((38 + bw + 8, y + 24), txt, font=font(FONT_B, 10), fill=col, anchor="lm")
    d.text((38, 300), "The Block: $81.4M USDC + $5M cbBTC across 4 chains", font=font(FONT_R, 8), fill=slate)

    # Right stat tiles
    tiles = [
        ("34 MIN", "for $85.6M (98%) to leave", crimson, (254, 226, 226)),
        ("-5%", "Hyperliquid COIN perp drop", navy, (219, 234, 254)),
        ("0 OUT", "43,435 ETH + 18.7M DAI idle", (15, 118, 110), (204, 251, 241)),
    ]
    for i, (big, sub, bg, fg) in enumerate(tiles):
        y = 128 + i * 65
        d.rounded_rectangle([392, y, 616, y + 57], radius=10, fill=bg)
        d.text((408, y + 8), big, font=font(FONT_B, 18), fill=white)
        d.text((408, y + 36), sub, font=font(FONT_R, 9), fill=fg)

    d.text((24, 332), "PLAINBTC.COM", font=font(FONT_B, 8), fill=slate)
    d.text((616, 332), "Sources: The Block, Bitquery, Coinbase Q3 report", font=font(FONT_R, 8), fill=slate, anchor="ra")
    return base, {"sources": [
        {"title": "The Block Dec 26 2026 Coinbase $86M hack report", "license": "Facts cited", "url": "https://www.theblock.co/news/business/2026-12-26-coinbase-loses-86-million-more-than-last-quarters-operating-income-to-christmas-day-hack-onchain-data-457852"},
        {"title": "Bitquery Dec 26 2026 Coinbase onchain investigation", "license": "Facts cited", "url": "https://bitquery.io/investigations/coinbase-hack"},
    ], "note": "Editorial financial-ledger card by PlainBTC from The Block, Bitquery and Coinbase Q3 figures."}


def thumb_btc_below_49k_dec26():
    """Dark charcoal and amber-orange chart card: Bitcoin slips below $49K as Christmas rally fades, Extreme Fear at 15."""
    base = gradient_bg(top=(24, 24, 27), bottom=(39, 39, 42))
    d = Draw(base)
    amber = (245, 158, 11); white = (250, 250, 250); muted = (161, 161, 170)
    red = (239, 68, 68); green = (74, 222, 128); card = (32, 32, 36); bd = (63, 63, 70)
    d.rectangle([0, 0, 640, 7], fill=amber)
    d.rounded_rectangle([24, 18, 254, 40], radius=11, fill=amber)
    d.text((139, 29), "BITCOIN MARKET  ·  DEC 26, 2026", font=font(FONT_B, 8), fill=(24, 24, 27), anchor="mm")
    d.text((24, 50), "Bitcoin slips below", font=font(FONT_B, 22), fill=white)
    d.text((24, 76), "$49,000 Saturday", font=font(FONT_B, 22), fill=amber)
    d.text((24, 105), "Christmas rally fades in thin trading", font=font(FONT_R, 10), fill=muted)

    # Left tiles
    d.rounded_rectangle([24, 128, 246, 214], radius=10, fill=card, outline=red, width=1)
    d.text((38, 138), "DEC 26 LOW (KRAKEN)", font=font(FONT_B, 8), fill=(248, 113, 113))
    d.text((38, 152), "$48,628", font=font(FONT_B, 30), fill=white)
    d.text((38, 192), "Down from $51,340 Dec 25 high", font=font(FONT_R, 9), fill=muted)

    d.rounded_rectangle([24, 226, 130, 318], radius=10, fill=(127, 29, 29))
    d.text((36, 236), "FEAR & GREED", font=font(FONT_B, 8), fill=(254, 202, 202))
    d.text((36, 252), "15", font=font(FONT_B, 34), fill=white)
    d.text((36, 296), "Extreme Fear", font=font(FONT_R, 9), fill=(254, 226, 226))

    d.rounded_rectangle([140, 226, 246, 318], radius=10, fill=card, outline=bd, width=1)
    d.text((152, 236), "LONGS LIQ.", font=font(FONT_B, 8), fill=amber)
    d.text((152, 256), "$44.6M", font=font(FONT_B, 20), fill=white)
    d.text((152, 286), "of $51.3M BTC", font=font(FONT_R, 8), fill=muted)
    d.text((152, 299), "00:00-10:10 UTC", font=font(FONT_R, 8), fill=muted)

    # Right live Kraken chart panel
    d.rounded_rectangle([262, 50, 616, 318], radius=10, fill=card, outline=bd, width=1)
    d.text((276, 62), "KRAKEN BTC/USD 1H CLOSES (DEC 24-26 UTC)", font=font(FONT_B, 8), fill=muted)
    rows = json.loads((ROOT / "tools/data/kraken-XBTUSD-1h-dec24-26-2026.json").read_text())["candles"]
    pts = [(int(r[0]), float(r[4]), float(r[2]), float(r[3])) for r in rows]
    x0, x1, y0, y1 = 278, 600, 92, 288
    lo_p, hi_p = 46500.0, 51800.0
    t0, t1 = pts[0][0], pts[-1][0]
    def X(t): return x0 + (t - t0) / (t1 - t0) * (x1 - x0)
    def Y(v): return y1 - (v - lo_p) / (hi_p - lo_p) * (y1 - y0)
    for lvl, col, lbl in [(50000, green, "$50K"), (49000, red, "$49K")]:
        yl = Y(lvl)
        xx = x0
        while xx < x1:
            d.line([(xx, yl), (min(xx + 6, x1), yl)], fill=col, width=1)
            xx += 11
        d.text((x1, yl - 9), lbl, font=font(FONT_B, 8), fill=col, anchor="ra")
    d.line([(X(t), Y(cl)) for t, cl, h, l in pts], fill=amber, width=2)
    hi_r = max(pts, key=lambda r: r[2])
    hx, hy = X(hi_r[0]), Y(hi_r[2])
    d.ellipse([hx - 4, hy - 4, hx + 4, hy + 4], fill=green)
    d.text((hx - 6, hy - 4), "$51,340", font=font(FONT_B, 8), fill=green, anchor="rb")
    dec26_ts = int(datetime(2026, 12, 26, 0, 0, tzinfo=timezone.utc).timestamp())
    lo_r = min([r for r in pts if r[0] >= dec26_ts], key=lambda r: r[3])
    lx, ly = X(lo_r[0]), Y(lo_r[3])
    d.ellipse([lx - 4, ly - 4, lx + 4, ly + 4], fill=red)
    d.text((lx, ly + 10), "$48,628", font=font(FONT_B, 8), fill=(248, 113, 113), anchor="mt")
    d.text((x0, 298), "Dec 24", font=font(FONT_R, 8), fill=muted)
    d.text((x1, 298), "Dec 26", font=font(FONT_R, 8), fill=muted, anchor="ra")

    d.text((24, 332), "PLAINBTC.COM", font=font(FONT_B, 8), fill=muted)
    d.text((616, 332), "Sources: Kraken, Alternative.me, Blockmetric", font=font(FONT_R, 8), fill=muted, anchor="ra")
    return base, {"sources": [
        {"title": "Kraken public XBTUSD 1h OHLC", "license": "Public market data", "url": "https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=60"},
        {"title": "Alternative.me Crypto Fear & Greed Index", "license": "Public API", "url": "https://api.alternative.me/fng/"},
    ], "note": "Editorial Bitcoin pullback chart card by PlainBTC from Kraken 1h data, Alternative.me and Blockmetric."}



def thumb_nk_binance_ai_dec26():
    """Deep midnight-teal & slate cybersecurity telemetry card: AI chatbot days visited by North Korean hackers (WSJ)."""
    base = gradient_bg(top=(6, 38, 46), bottom=(15, 23, 32))
    d = Draw(base)
    teal = (45, 212, 191); mint = (94, 234, 212); slate = (148, 163, 184); white = (241, 245, 249)
    panel = (10, 30, 38); line = (30, 64, 72); amber = (251, 191, 36)
    # telemetry grid
    for x in range(0, 641, 32):
        d.line([(x, 0), (x, 360)], fill=(9, 44, 52), width=1)
    for y in range(0, 361, 32):
        d.line([(0, y), (640, y)], fill=(9, 44, 52), width=1)
    d.rectangle([0, 0, 640, 6], fill=teal)
    d.rounded_rectangle([24, 18, 250, 40], radius=11, outline=teal, width=1)
    d.ellipse([34, 25, 42, 33], fill=teal)
    d.text((50, 29), "CYBERSECURITY  ·  DEC 26, 2026", font=font(FONT_B, 8), fill=mint, anchor="lm")
    d.text((24, 52), "AI chatbot use by North Korean hackers", font=font(FONT_B, 19), fill=white)
    d.text((24, 80), "Separate days visited over one year, per WSJ browsing-history review", font=font(FONT_R, 10), fill=slate)

    # Left: horizontal bars
    d.rounded_rectangle([24, 104, 420, 318], radius=10, fill=panel, outline=line, width=1)
    d.text((38, 114), "AI CHATBOT  ·  DAYS VISITED", font=font(FONT_B, 8), fill=teal)
    rows = [("Google Gemini", 121, teal), ("ChatGPT", 107, (20, 184, 166)), ("Claude", 49, (13, 148, 136)), ("Grok", 39, (71, 110, 120))]
    x0, maxw = 128, 220
    for i, (name, val, col) in enumerate(rows):
        y = 140 + i * 42
        d.text((38, y + 11), name, font=font(FONT_B, 10), fill=white, anchor="lm")
        d.rounded_rectangle([x0, y, x0 + maxw, y + 22], radius=4, fill=(16, 44, 52))
        bw = int(val / 121 * maxw)
        d.rounded_rectangle([x0, y, x0 + bw, y + 22], radius=4, fill=col)
        d.text((x0 + bw + 8, y + 11), str(val), font=font(FONT_B, 12), fill=mint if i == 0 else white, anchor="lm")
    d.text((38, 304), "Gemini was their most visited site after Google Search", font=font(FONT_R, 8), fill=slate)

    # Right: telemetry tiles
    tiles = [("1,400+", "victims' stolen files reviewed", teal),
             ("5+", "Binance staff compromised, incl. 2 executives", amber),
             (">$400M", "crypto netted in 18 months (DOJ)", (248, 113, 113))]
    for i, (big, sub, col) in enumerate(tiles):
        y = 104 + i * 73
        d.rounded_rectangle([434, y, 616, y + 65], radius=10, fill=panel, outline=line, width=1)
        d.rectangle([434, y + 12, 438, y + 53], fill=col)
        d.text((450, y + 8), big, font=font(FONT_B, 24), fill=col)
        words = sub.split(" ")
        l1, l2 = "", ""
        for w in words:
            if d.textlength((l1 + " " + w).strip(), font=font(FONT_R, 8)) < 150 and not l2:
                l1 = (l1 + " " + w).strip()
            else:
                l2 = (l2 + " " + w).strip()
        d.text((450, y + 38), l1, font=font(FONT_R, 8), fill=slate)
        if l2:
            d.text((450, y + 49), l2, font=font(FONT_R, 8), fill=slate)

    d.text((24, 334), "PLAINBTC.COM", font=font(FONT_B, 8), fill=slate)
    d.text((616, 334), "Sources: WSJ via The Block, Symantec, U.S. DOJ", font=font(FONT_R, 8), fill=slate, anchor="ra")
    return base, {"sources": [
        {"title": "The Block Dec 26 2026: North Korean hackers breached Binance executives' computers (WSJ)", "license": "Facts cited", "url": "https://www.theblock.co/news/regulation/2026-12-26-north-korean-hackers-breached-two-binance-executives-computers-before-separate-group-stole-6-3-billion-wsj-457856"},
    ], "note": "Editorial midnight-teal cybersecurity telemetry card by PlainBTC from WSJ figures reported by The Block."}


def thumb_uae_wlf_exit_dec26():
    """Clean light-ivory, navy & gold institutional governance diagram: UAE-backed firm exits 49% stakes in World Liberty Financial and proposed bank."""
    base = gradient_bg(top=(252, 250, 244), bottom=(244, 239, 226))
    d = Draw(base)
    navy = (23, 37, 84); gold = (184, 142, 47); goldl = (212, 175, 85); ink = (30, 41, 59)
    slate = (100, 116, 139); white = (255, 255, 255); bd = (222, 212, 188)
    d.rectangle([0, 0, 640, 6], fill=navy)
    d.rectangle([0, 6, 640, 9], fill=gold)
    d.rounded_rectangle([24, 20, 236, 42], radius=11, fill=navy)
    d.text((130, 31), "GOVERNANCE  ·  DEC 2026", font=font(FONT_B, 8), fill=(250, 240, 210), anchor="mm")
    d.text((24, 52), "UAE-backed firm exits 49% stakes", font=font(FONT_B, 20), fill=navy)
    d.text((24, 80), "World Liberty Financial and its proposed national trust bank", font=font(FONT_R, 10), fill=slate)

    # Flow: left node -> arrow -> right node
    d.rounded_rectangle([24, 108, 214, 226], radius=10, fill=navy)
    d.text((38, 118), "ARYAM INVESTMENT 1", font=font(FONT_B, 8), fill=goldl)
    d.text((38, 134), "49%", font=font(FONT_B, 40), fill=white)
    d.text((38, 184), "stake bought for $500M", font=font(FONT_R, 9), fill=(226, 232, 240))
    d.text((38, 198), "Jan 2025, 4 days before", font=font(FONT_R, 9), fill=(226, 232, 240))
    d.text((38, 210), "Trump's second inauguration", font=font(FONT_R, 9), fill=(226, 232, 240))

    d.line([(220, 166), (262, 166)], fill=gold, width=3)
    d.polygon([(262, 158), (274, 166), (262, 174)], fill=gold)
    d.text((247, 146), "donated", font=font(FONT_B, 8), fill=gold, anchor="mm")

    d.rounded_rectangle([280, 108, 616, 226], radius=10, fill=white, outline=gold, width=2)
    d.text((294, 118), "U.S. HEALTH AND EDUCATION TRUST", font=font(FONT_B, 9), fill=gold)
    d.text((294, 134), "Overseen by former Sen. Tom Harkin (unpaid)", font=font(FONT_R, 9), fill=ink)
    bens = ["Beacon College (FL)", "Buck Institute (CA)", "Drake University (IA)", "USS Iowa museum, L.A."]
    for i, b in enumerate(bens):
        cx = 294 + (i % 2) * 160
        cy = 156 + (i // 2) * 32
        d.rounded_rectangle([cx, cy, cx + 150, cy + 26], radius=6, fill=(250, 245, 230), outline=bd, width=1)
        d.ellipse([cx + 8, cy + 10, cx + 14, cy + 16], fill=gold)
        d.text((cx + 20, cy + 13), b, font=font(FONT_B, 8), fill=navy, anchor="lm")

    # Bottom strip: bank exit + OCC
    d.rounded_rectangle([24, 240, 314, 318], radius=10, fill=white, outline=bd, width=1)
    d.text((38, 250), "PROPOSED BANK PARENT", font=font(FONT_B, 8), fill=gold)
    d.text((38, 264), "49% stake also exited", font=font(FONT_B, 15), fill=navy)
    d.text((38, 288), "\"The UAE investors are fully exited,", font=font(FONT_R, 9), fill=slate)
    d.text((38, 300), "bank included\" (CNBC source)", font=font(FONT_R, 9), fill=slate)

    d.rounded_rectangle([326, 240, 616, 318], radius=10, fill=white, outline=bd, width=1)
    d.text((340, 250), "WORLD LIBERTY TRUST COMPANY", font=font(FONT_B, 8), fill=gold)
    d.text((340, 264), "OCC conditional approval", font=font(FONT_B, 15), fill=navy)
    d.text((340, 288), "August 2026, for the trust company", font=font(FONT_R, 9), fill=slate)
    d.text((340, 300), "planned to issue and redeem USD1", font=font(FONT_R, 9), fill=slate)

    d.text((24, 334), "PLAINBTC.COM", font=font(FONT_B, 8), fill=slate)
    d.text((616, 334), "Sources: WSJ via The Block, CNBC, Decrypt", font=font(FONT_R, 8), fill=slate, anchor="ra")
    return base, {"sources": [
        {"title": "The Block Dec 26 2026: UAE-backed firm gives up 49% stakes in World Liberty Financial and proposed bank", "license": "Facts cited", "url": "https://www.theblock.co/news/business/2026-12-26-uae-spy-sheikh-gives-up-49-stakes-in-trump-backed-world-liberty-financial-and-its-proposed-bank-reports-457863"},
        {"title": "CNBC Dec 24 2026: UAE investors give up 49% stake in proposed crypto bank", "license": "Facts cited", "url": "https://www.cnbc.com/2026/12/24/uae-spy-sheikh-trump-world-liberty-crypto-bank.html"},
    ], "note": "Editorial ivory, navy and gold governance diagram by PlainBTC from WSJ, CNBC and Decrypt reporting."}





def _dec27_logo(width_units):
    import io as _io
    png = cairosvg.svg2png(url=str(ROOT / "tools" / "data" / "paribu-logo.svg"), output_width=int(round(width_units * S * 2)))
    return Image.open(_io.BytesIO(png)).convert("RGBA")

def _dec27_paste(base, overlay, xy_units, size_units):
    o = overlay.resize(sz(size_units), Image.Resampling.LANCZOS)
    base.paste(o, sz(xy_units), o)

def thumb_btc_difficulty_dec27():
    """Warm cream & copper step chart of Bitcoin mining difficulty across 2026 (mempool.space data frozen Dec 27)."""
    import datetime as _dt
    base = gradient_bg(top=(252, 249, 243), bottom=(242, 234, 220))
    d = Draw(base)
    ink = (41, 33, 24); copper = (184, 92, 32); muted = (120, 106, 90); grid = (226, 216, 200)
    red = (185, 28, 28); green = (21, 128, 61)
    d.rectangle([0, 0, 640, 6], fill=copper)
    d.rounded_rectangle([24, 16, 214, 36], radius=10, fill=(245, 232, 214), outline=copper, width=1)
    d.text((119, 26), "BITCOIN MINING  ·  DEC 27, 2026", font=font(FONT_B, 9), fill=copper, anchor="mm")
    d.text((24, 44), "Mining difficulty, 2026", font=font(FONT_B, 20), fill=ink)
    d.text((24, 72), "Step chart of each adjustment, trillions (T)", font=font(FONT_R, 10), fill=muted)

    A = sorted(json.loads((ROOT / "tools" / "data" / "mempool-difficulty-adjustments-dec27-2026.json").read_text()))
    A = [(_dt.datetime.fromtimestamp(a[0], _dt.timezone.utc), a[1], a[2], a[3]) for a in A]
    start = [a for a in A if a[0].year == 2025][-1]
    pts = [start] + [a for a in A if a[0].year == 2026]
    x0, x1, y0, y1 = 62, 452, 100, 300
    t0 = _dt.datetime(2025, 12, 25, tzinfo=_dt.timezone.utc).timestamp()
    t1 = _dt.datetime(2027, 1, 12, tzinfo=_dt.timezone.utc).timestamp()
    X = lambda t: x0 + (t - t0) / (t1 - t0) * (x1 - x0)
    Y = lambda v: y1 - (v / 1e12 - 120) / 35 * (y1 - y0)
    for v in range(120, 156, 10):
        d.line([(x0, Y(v * 1e12)), (x1, Y(v * 1e12))], fill=grid, width=1)
        d.text((x0 - 6, Y(v * 1e12)), f"{v}T", font=font(FONT_R, 9), fill=muted, anchor="rm")
    for m in (1, 3, 5, 7, 9, 11):
        t = _dt.datetime(2026, m, 1, tzinfo=_dt.timezone.utc).timestamp()
        d.text((X(t), y1 + 6), _dt.date(2026, m, 1).strftime("%b"), font=font(FONT_R, 9), fill=muted, anchor="mt")
    ys = Y(start[2])
    for xx in range(int(x0), int(x1), 10):
        d.line([(xx, ys), (xx + 5, ys)], fill=(150, 130, 105), width=1)
    d.text((x0 + 4, ys - 4), "Start of 2026: 148.26T", font=font(FONT_B, 8), fill=(120, 100, 80), anchor="lb")
    coords = []
    for i, a in enumerate(pts):
        t = t0 if i == 0 else a[0].timestamp()
        if i: coords.append((X(t), Y(pts[i - 1][2])))
        coords.append((X(t), Y(a[2])))
    coords.append((X(_dt.datetime(2026, 12, 27, 14, tzinfo=_dt.timezone.utc).timestamp()), Y(pts[-1][2])))
    d.line(coords, fill=copper, width=3, joint="curve")
    for a in pts[1:]:
        cx, cy = X(a[0].timestamp()), Y(a[2])
        col = red if a[3] < 1 else green
        d.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=col)
    lx, ly = X(pts[-1][0].timestamp()), Y(pts[-1][2])
    d.text((lx - 8, ly + 2), "126.67T", font=font(FONT_B, 10), fill=red, anchor="rm")

    # right panel
    d.rounded_rectangle([470, 44, 616, 318], radius=10, fill=(46, 36, 26))
    d.text((484, 56), "DEC 27 CUT", font=font(FONT_B, 9), fill=(245, 176, 65))
    d.text((484, 72), "-5.94%", font=font(FONT_B, 30), fill=(245, 176, 65))
    d.text((484, 112), "134.68T to 126.67T", font=font(FONT_R, 9), fill=(220, 206, 188))
    d.line([(484, 132), (602, 132)], fill=(92, 74, 54), width=1)
    d.text((484, 140), "VS START OF 2026", font=font(FONT_B, 9), fill=(245, 176, 65))
    d.text((484, 156), "-14.6%", font=font(FONT_B, 30), fill=(248, 113, 113))
    d.text((484, 196), "from 148.26T", font=font(FONT_R, 9), fill=(220, 206, 188))
    d.line([(484, 216), (602, 216)], fill=(92, 74, 54), width=1)
    d.text((484, 224), "2nd straight cut", font=font(FONT_B, 11), fill=(250, 246, 238))
    d.text((484, 242), "after -7.18% on Dec 12", font=font(FONT_R, 9), fill=(220, 206, 188))
    d.text((484, 266), "Next: ~Jan 10, 2027", font=font(FONT_B, 10), fill=(250, 246, 238))
    d.text((484, 282), "block 983,808", font=font(FONT_R, 9), fill=(220, 206, 188))

    d.text((24, 334), "PLAINBTC.COM", font=font(FONT_B, 8), fill=muted)
    d.text((616, 334), "Source: mempool.space difficulty adjustments", font=font(FONT_R, 8), fill=muted, anchor="ra")
    return base, {"kind": "chart", "sources": [
        {"title": "mempool.space difficulty adjustments", "license": "Public blockchain data", "url": "https://mempool.space/api/v1/mining/difficulty-adjustments/17y"},
    ], "note": "Editorial cream and copper difficulty step chart by PlainBTC from mempool.space data frozen Dec 27, 2026."}


def thumb_paribu_report_dec27():
    """Black & lime incident card with the official Paribu logo and the attack chain from Paribu's preliminary report."""
    base = gradient_bg(top=(20, 20, 20), bottom=(10, 10, 10))
    d = Draw(base)
    lime = (155, 186, 60); limel = (190, 214, 110); white = (245, 245, 245); mut = (160, 160, 160)
    panel = (28, 28, 28); line = (58, 58, 58); red = (239, 83, 80)
    d.rectangle([0, 0, 640, 6], fill=lime)
    logo = _dec27_logo(118)
    _dec27_paste(base, logo, (24, 18), (118, 22))
    d.rounded_rectangle([420, 16, 616, 38], radius=11, outline=lime, width=1)
    d.text((518, 27), "PRELIMINARY REPORT · DEC 26", font=font(FONT_B, 9), fill=limel, anchor="mm")
    d.text((24, 50), "Attack chain in the Dec 22 hot wallet theft", font=font(FONT_B, 17), fill=white)

    steps = [("1", "Third-party security product", "SQL injection flaw used for initial access"),
             ("2", "Employee GitHub session cookie", "Found in the product's request logs"),
             ("3", "Code repositories", "Web-interface changes bypassed GPG signing rule"),
             ("4", "Deployment keys, live environment", "Attacker ran its own code"),
             ("5", "Hot wallet withdrawals", "39 sent, 214 records left unsigned")]
    for i, (n, t, s) in enumerate(steps):
        y = 82 + i * 48
        last = i == 4
        d.rounded_rectangle([24, y, 404, y + 42], radius=8, fill=(42, 22, 22) if last else panel, outline=red if last else line, width=1)
        d.ellipse([32, y + 10, 54, y + 32], fill=red if last else lime)
        d.text((43, y + 21), n, font=font(FONT_B, 11), fill=(15, 15, 15), anchor="mm")
        d.text((64, y + 6), t, font=font(FONT_B, 11), fill=white)
        d.text((64, y + 23), s, font=font(FONT_R, 9), fill=mut)
        if i < 4:
            d.line([(43, y + 42), (43, y + 48)], fill=lime, width=2)

    tiles = [("$13.58M", "taken in 39 withdrawals"), ("~37 min", "to full containment"),
             ("~6,718 ETH", "unmoved in 17 wallets"), (">50%", "of shortfall replaced")]
    for i, (big, sub) in enumerate(tiles):
        y = 82 + i * 60
        d.rounded_rectangle([420, y, 616, y + 52], radius=8, fill=panel, outline=line, width=1)
        d.rectangle([420, y + 10, 424, y + 42], fill=lime)
        d.text((434, y + 5), big, font=font(FONT_B, 20), fill=limel if i in (0, 2) else white)
        d.text((434, y + 33), sub, font=font(FONT_R, 9), fill=mut)

    d.text((24, 334), "PLAINBTC.COM", font=font(FONT_B, 8), fill=mut)
    d.text((616, 334), "Source: Paribu preliminary report · Logo: Paribu", font=font(FONT_R, 8), fill=mut, anchor="ra")
    return base, {"kind": "diagram", "sources": [
        {"title": "Paribu preliminary report, Dec 26 2026", "license": "Facts cited", "url": "https://www.paribu.com/22-aralik-2026-on-bulgu-raporu"},
        {"file": "https://www.paribu.com/icon/paribu-color.svg", "license": "Official logo, used for identification", "url": "https://www.paribu.com/", "credit": "Paribu"},
    ], "note": "Editorial black and lime attack-chain card by PlainBTC with the official Paribu logo."}



def thumb_antarctic_wallet_dec27():
    """Glacier ice-blue timeline of the Antarctic Wallet hack (Dec 26 to 27, 2026) with loss estimates from on-chain investigators."""
    base = gradient_bg(top=(236, 246, 250), bottom=(206, 228, 238))
    d = Draw(base)
    ink = (15, 42, 61); deep = (11, 58, 84); ice = (31, 122, 156); muted = (78, 106, 124)
    coral = (214, 84, 62); white = (255, 255, 255); line = (150, 190, 208); panel = (11, 46, 68)
    # faint ice ridges
    d.polygon([(0, 300), (90, 250), (170, 292), (260, 236), (350, 296), (440, 258), (530, 300), (640, 262), (640, 360), (0, 360)], fill=(196, 221, 233))
    d.polygon([(0, 326), (120, 292), (230, 330), (340, 300), (470, 334), (560, 306), (640, 322), (640, 360), (0, 360)], fill=(186, 214, 228))
    d.rectangle([0, 0, 640, 6], fill=ice)
    d.rounded_rectangle([24, 16, 236, 36], radius=10, fill=white, outline=ice, width=1)
    d.text((130, 26), "CUSTODIAL WALLET  ·  DEC 26 TO 27", font=font(FONT_B, 9), fill=ice, anchor="mm")
    d.text((24, 44), "Antarctic Wallet hack: a timeline", font=font(FONT_B, 20), fill=ink)
    d.text((24, 72), "Company statements and on-chain findings, times in UTC", font=font(FONT_R, 10), fill=muted)

    # timeline
    ty = 128
    d.line([(40, ty), (600, ty)], fill=line, width=3)
    events = [
        (52, "DEC 26", "04:59", ["First unauthorized", "transfers on TRON"], ice, False),
        (166, "DEC 26", "07:26", ["\"Technical failure\",", "\"funds completely safe\""], coral, True),
        (280, "DEC 26", "08:05", ["Second wave empties", "4,032 TON addresses"], coral, True),
        (394, "DEC 26", "11:12", ["CEO confirms hack,", "promises full refund"], deep, False),
        (508, "DEC 27", "16:11", ["Reopen within 24 h,", "balances restored"], (22, 128, 96), False),
    ]
    for x, day, t, txt, col, warn in events:
        cx = x + 40
        d.ellipse([cx - 8, ty - 8, cx + 8, ty + 8], fill=col, outline=white, width=2)
        d.text((cx, ty - 16), day, font=font(FONT_B, 8), fill=muted, anchor="mb")
        d.rounded_rectangle([x, ty + 16, x + 80, ty + 92], radius=8, fill=white, outline=(176, 206, 220), width=1)
        d.rectangle([x, ty + 24, x + 4, ty + 84], fill=col)
        d.text((x + 12, ty + 22), t, font=font(FONT_B, 14), fill=col)
        for j, ln in enumerate(txt):
            d.text((x + 12, ty + 46 + j * 14), ln, font=font(FONT_R, 8), fill=ink)

    # bottom estimate tiles
    tiles = [("~1,565 ETH", "to thief's main wallet, ~$2.5M (PublicAML)"),
             ("~$3.14M", "both waves, incl. 484,883 USDT on TON (Anceta)"),
             ("28.11 BTC", "out of Relay bridge for 884.7 ETH (PublicAML)")]
    for i, (big, sub) in enumerate(tiles):
        x = 24 + i * 200
        d.rounded_rectangle([x, 252, x + 192, 318], radius=9, fill=panel)
        d.text((x + 12, 258), big, font=font(FONT_B, 20), fill=(140, 214, 236))
        # wrap sub
        words = sub.split(); l1 = ""; l2 = ""
        for w in words:
            if d.textlength((l1 + " " + w).strip(), font=font(FONT_R, 8)) <= 170 and not l2: l1 = (l1 + " " + w).strip()
            else: l2 = (l2 + " " + w).strip()
        d.text((x + 12, 288), l1, font=font(FONT_R, 8), fill=(214, 230, 238))
        d.text((x + 12, 300), l2, font=font(FONT_R, 8), fill=(214, 230, 238))

    d.text((24, 334), "PLAINBTC.COM", font=font(FONT_B, 8), fill=muted)
    d.text((616, 334), "Sources: PublicAML, Anceta Research, 99Bitcoins", font=font(FONT_R, 8), fill=muted, anchor="ra")
    return base, {"kind": "timeline", "sources": [
        {"title": "PublicAML: Antarctic Wallet hack", "license": "Facts cited", "url": "https://publicaml.org/antarctic-wallet-hack/"},
        {"title": "Stalkchain: Antarctic Wallet hack (Anceta Research findings)", "license": "Facts cited", "url": "https://stalkchain.com/news/antarctic-wallet-hack-2m-multi-chain-custodial-drain"},
        {"title": "99Bitcoins: Antarctic Wallet plans reopening within 24 hours", "license": "Facts cited", "url": "https://99bitcoins.com/news/scams-theft/antarctic-wallet-hack-reopening-balances/"},
    ], "note": "Editorial glacier ice-blue timeline card by PlainBTC from cited on-chain findings and company statements; no logos or photos."}


def thumb_mt_gox_dec28():
    """Warm cream and plum flow diagram: two Arkham-labeled Mt. Gox wallets (24,051.76 + 10,306.35 BTC)
    emptied on Dec. 28, 2026 and split into six round lots plus two leftovers."""
    base = gradient_bg(top=(253, 248, 240), bottom=(244, 232, 222))
    d = Draw(base)
    plum = (58, 20, 62); rose = (190, 60, 110); gold = (214, 160, 40); ink = (40, 26, 44); mut = (120, 100, 110)
    d.rectangle([0, 0, 640, 6], fill=plum)
    d.rounded_rectangle([24, 16, 214, 36], radius=10, fill=plum)
    d.text((119, 26), "ON-CHAIN MOVE  ·  DEC 28, 2026", font=font(FONT_B, 9), fill=(255, 214, 120), anchor="mm")
    d.text((24, 44), "Mt. Gox wallets emptied, coins split into round lots", font=font(FONT_B, 19), fill=plum)
    d.text((24, 72), "34,358 BTC, about $1.66 billion, 04:27 to 05:57 UTC, after about six months", font=font(FONT_R, 10), fill=mut)

    for name, amt, since, y in [("Wallet 1N7jw...", "24,051.76 BTC", "held since Dec. 5, 2024", 104),
                               ("Wallet 14FEE...", "10,306.35 BTC", "held since Jun. 2, 2026", 196)]:
        d.rounded_rectangle([24, y, 190, y + 78], radius=9, fill=plum)
        d.text((36, y + 9), name, font=font(FONT_R, 9), fill=(230, 200, 220))
        d.text((36, y + 26), amt, font=font(FONT_B, 17), fill=(255, 214, 120))
        d.text((36, y + 56), since, font=font(FONT_R, 8), fill=(220, 200, 214))
    d.rounded_rectangle([232, 140, 336, 206], radius=30, fill=(255, 255, 255), outline=rose, width=2)
    d.text((284, 160), "12 transactions", font=font(FONT_B, 9), fill=rose, anchor="mm")
    d.text((284, 174), "split into", font=font(FONT_R, 9), fill=ink, anchor="mm")
    d.text((284, 186), "round lots", font=font(FONT_R, 9), fill=ink, anchor="mm")
    d.line([(190, 143), (234, 160)], fill=rose, width=2)
    d.line([(190, 235), (234, 188)], fill=rose, width=2)
    d.line([(336, 173), (366, 173)], fill=gold, width=3)

    lots = ["6,000.1", "6,000.1", "6,000.1", "4,250.1", "6,000.1", "6,000.1"]
    for i, amt in enumerate(lots):
        x = 372 + (i % 2) * 124; y = 100 + (i // 2) * 58
        d.rounded_rectangle([x, y, x + 116, y + 50], radius=7, fill=(255, 255, 255), outline=(222, 200, 206), width=1)
        d.rectangle([x, y + 8, x + 4, y + 42], fill=gold)
        d.text((x + 12, y + 6), "New address", font=font(FONT_R, 8), fill=mut)
        d.text((x + 12, y + 20), amt + " BTC", font=font(FONT_B, 14), fill=plum)
    d.rounded_rectangle([232, 278, 616, 318], radius=7, fill=(244, 232, 214), outline=(222, 200, 170), width=1)
    d.text((244, 284), "Leftovers: 56.15 BTC and 51.36 BTC in two more new addresses", font=font(FONT_B, 9), fill=ink)
    d.text((244, 300), "No receiving address had spent coins by 14:12 UTC (mempool.space)", font=font(FONT_R, 8), fill=mut)
    d.rounded_rectangle([24, 278, 222, 318], radius=7, fill=(255, 255, 255), outline=(222, 200, 206), width=1)
    d.text((34, 284), "Trustee: no comment yet", font=font(FONT_B, 9), fill=rose)
    d.text((34, 300), "Moved is not the same as sold", font=font(FONT_R, 8), fill=mut)

    d.text((24, 334), "PLAINBTC.COM", font=font(FONT_B, 8), fill=mut)
    d.text((616, 334), "Sources: Stalkchain, 99Bitcoins, The Block (Arkham data)", font=font(FONT_R, 8), fill=mut, anchor="ra")
    return base, {"kind": "diagram", "sources": [
        {"title": "Stalkchain: Mt. Gox moves 34,358 BTC after six months", "license": "Facts cited", "url": "https://stalkchain.com/news/mt-gox-moves-34358-btc-1-66b-after-six-months"},
        {"title": "99Bitcoins: Mt. Gox moves 34,358 BTC, what creditors should know", "license": "Facts cited", "url": "https://99bitcoins.com/news/bitcoin-btc/mt-gox-34358-btc-moved-creditors/"},
        {"title": "The Block: Mt. Gox moves $1.66 billion worth of bitcoin to fresh wallets", "license": "Facts cited", "url": "https://www.theblock.co/news/business/2026-12-28-mt-gox-moves-bitcoin-to-fresh-wallets-457896"},
    ], "note": "Editorial cream and plum flow diagram by PlainBTC from cited on-chain data; no logos or photos."}


def thumb_strategy_pause_dec28():
    """Deep forest green card: Strategy's Dec. 28, 2026 Form 8-K, $300.0M of MSTR sale proceeds split
    into $242.6M STRC buybacks and $57.4M USD Cash, with 0 BTC bought and holdings at 855,000 BTC."""
    base = gradient_bg(top=(16, 62, 50), bottom=(8, 36, 30))
    d = Draw(base)
    mint = (140, 220, 176); amber = (240, 168, 60); white = (240, 246, 242); mut = (160, 190, 176); panel = (22, 76, 62)
    d.rectangle([0, 0, 640, 6], fill=amber)
    d.rounded_rectangle([24, 16, 214, 36], radius=10, fill=amber)
    d.text((119, 26), "SEC FORM 8-K  ·  DEC 28, 2026", font=font(FONT_B, 9), fill=(20, 40, 32), anchor="mm")
    d.text((226, 19), "STRATEGY (MSTR)  ·  WEEK OF DEC 21 TO 27", font=font(FONT_B, 10), fill=mut)
    d.text((24, 48), "Bitcoin bought this week", font=font(FONT_R, 12), fill=mut)
    d.text((24, 64), "0 BTC", font=font(FONT_B, 46), fill=amber)
    d.text((236, 70), "Holdings unchanged", font=font(FONT_R, 11), fill=mut)
    d.text((236, 86), "855,000 BTC", font=font(FONT_B, 24), fill=mint)
    d.text((420, 70), "Bought for $64.42B", font=font(FONT_R, 11), fill=mut)
    d.text((420, 86), "avg $75,340 per BTC", font=font(FONT_B, 14), fill=white)

    d.text((24, 136), "$300.0M raised by selling 4,870,765 MSTR shares", font=font(FONT_B, 13), fill=white)
    bx0, bx1, by0, by1 = 24, 616, 160, 206
    ws = round((bx1 - bx0) * 242.6 / 300.0)
    d.rounded_rectangle([bx0, by0, bx0 + ws, by1], radius=6, fill=mint)
    d.rounded_rectangle([bx0 + ws + 3, by0, bx1, by1], radius=6, fill=(90, 140, 200))
    d.text((bx0 + 14, (by0 + by1) // 2), "$242.6M STRC buybacks (about 81%)", font=font(FONT_B, 14), fill=(10, 40, 30), anchor="lm")
    d.text((bx1 - 10, (by0 + by1) // 2), "$57.4M", font=font(FONT_B, 12), fill=white, anchor="rm")
    d.text((bx0, by1 + 8), "Blue: added to USD Cash.  2,477,886 STRC shares repurchased, about $97.91 each.", font=font(FONT_R, 9), fill=mut)

    tiles = [("STRC BUYBACKS, 4 WEEKS", "$1.17B", "292.7 + 307.2 + 328.3 + 242.6"),
             ("BITCOIN BOUGHT, 4 WEEKS", "$116.2M", "500 + 500 + 1,500 + 0 BTC"),
             ("BUYBACK ROOM LEFT", "$722.5M", "preferred repurchase program")]
    for i, (lbl, val, sub) in enumerate(tiles):
        x = 24 + i * 200
        d.rounded_rectangle([x, 240, x + 192, 318], radius=9, fill=panel)
        d.text((x + 12, 248), lbl, font=font(FONT_B, 8), fill=mut)
        d.text((x + 12, 264), val, font=font(FONT_B, 22), fill=amber if i == 1 else mint)
        d.text((x + 12, 298), sub, font=font(FONT_R, 8), fill=white)
    d.text((24, 334), "PLAINBTC.COM", font=font(FONT_B, 8), fill=mut)
    d.text((616, 334), "Source: Strategy Inc. Form 8-K, Dec. 28, 2026 (SEC)", font=font(FONT_R, 8), fill=mut, anchor="ra")
    return base, {"kind": "diagram", "sources": [
        {"file": "Strategy Inc. SEC Form 8-K (Dec. 28, 2026)", "license": "Facts cited", "url": "https://www.sec.gov/Archives/edgar/data/1050446/000119312526509243/mstr-20261228.htm", "credit": "Strategy Inc. / SEC EDGAR"},
        {"title": "Bitcoin Magazine: Strategy pauses bitcoin purchases, spends $242.6M on STRC", "license": "Facts cited", "url": "https://bitcoinmagazine.com/news/strategy-mstr-pauses-bitcoin-purchases"},
    ], "note": "Editorial deep forest green allocation card by PlainBTC from the cited SEC filing; no logos or photos."}



def thumb_bitmine_buyback_dec28():
    """Pale lilac and indigo card: BitMine's Dec. 28, 2026 update, about 2 million BMNR shares bought
    back for $26,960,700, ETH holdings 6,117,059 (up 1,106), cash down to $185 million."""
    base = gradient_bg(top=(246, 245, 253), bottom=(228, 225, 246))
    d = Draw(base)
    indigo = (46, 42, 120); violet = (118, 104, 220); coral = (226, 96, 84); ink = (50, 46, 90); mut = (104, 100, 146)
    d.rectangle([0, 0, 640, 6], fill=indigo)
    d.rounded_rectangle([24, 16, 236, 36], radius=10, fill=indigo)
    d.text((130, 26), "BITMINE (BMNR)  \u00b7  DEC 28, 2026", font=font(FONT_B, 9), fill=(255, 255, 255), anchor="mm")
    d.text((250, 19), "WEEKLY HOLDINGS UPDATE, AS OF DEC 27", font=font(FONT_B, 10), fill=mut)
    # left: buyback
    d.rounded_rectangle([24, 50, 316, 214], radius=12, fill=indigo)
    d.text((40, 60), "COMMON STOCK BOUGHT BACK LAST WEEK", font=font(FONT_B, 9), fill=(190, 184, 240))
    d.text((40, 76), "$26,960,700", font=font(FONT_B, 34), fill=(255, 206, 120))
    d.text((40, 124), "about 2 million BMNR shares", font=font(FONT_R, 12), fill=(240, 238, 255))
    d.text((40, 142), "average $13.48 per share", font=font(FONT_R, 12), fill=(240, 238, 255))
    d.line([(40, 166), (300, 166)], fill=(90, 84, 170), width=1)
    d.text((40, 174), "2026 total: 35.1M shares, $547.3M", font=font(FONT_B, 11), fill=(255, 255, 255))
    d.text((40, 192), "Preferred BMNP: 2,266 shares, $218,387", font=font(FONT_R, 10), fill=(210, 206, 244))
    # right: ETH
    d.rounded_rectangle([330, 50, 616, 214], radius=12, fill=(255, 255, 255), outline=(206, 202, 236), width=2)
    d.text((346, 60), "ETH HELD", font=font(FONT_B, 9), fill=mut)
    d.text((346, 74), "6,117,059", font=font(FONT_B, 32), fill=indigo)
    d.text((346, 118), "5.00% of the 122.3M ETH supply", font=font(FONT_R, 11), fill=ink)
    d.text((346, 136), "Up 1,106 ETH from 6,115,953 a week earlier", font=font(FONT_R, 10), fill=ink)
    d.rounded_rectangle([346, 160, 600, 202], radius=8, fill=(238, 236, 250))
    d.text((358, 166), "No ETH purchase figure in this update", font=font(FONT_B, 10), fill=coral)
    d.text((358, 182), "Dec. 21: Tom Lee confirmed final purchase", font=font(FONT_R, 9), fill=ink)
    # bottom tiles
    tiles = [("CASH + SECURITIES", "$185M", "down from $211M"),
             ("STAKED ETH", "5,227,037", "85% of holdings"),
             ("TOTAL HOLDINGS", "$10.1B", "crypto, cash, stakes"),
             ("ETH PRICE USED", "$1,570", "Coinbase, Dec. 27")]
    for i, (lbl, val, sub) in enumerate(tiles):
        x = 24 + i * 150
        d.rounded_rectangle([x, 228, x + 142, 318], radius=9, fill=(255, 255, 255), outline=(206, 202, 236), width=1)
        d.rectangle([x, 228, x + 142, 233], fill=violet if i != 0 else coral)
        d.text((x + 12, 242), lbl, font=font(FONT_B, 8), fill=mut)
        d.text((x + 12, 258), val, font=font(FONT_B, 21), fill=indigo)
        d.text((x + 12, 294), sub, font=font(FONT_R, 9), fill=ink)
    d.text((24, 334), "PLAINBTC.COM", font=font(FONT_B, 8), fill=mut)
    d.text((616, 334), "Sources: BitMine press release (SEC Exhibit 99.1), Unchained", font=font(FONT_R, 8), fill=mut, anchor="ra")
    return base, {"kind": "diagram", "sources": [
        {"file": "BitMine Immersion Technologies press release, Exhibit 99.1 to Form 8-K (Dec. 28, 2026)", "license": "Facts cited", "url": "https://www.sec.gov/Archives/edgar/data/1829311/000149315226058342/ex99-1.htm", "credit": "BitMine / SEC EDGAR"},
        {"title": "Unchained: Bitmine buys back $27 million of its stock", "license": "Facts cited", "url": "https://unchainedcrypto.com/bitmine-buys-back-27-million-of-its-stock-after-tom-lee-calls-an-end-to-eth-purchases/"},
    ], "note": "Editorial pale lilac and indigo card by PlainBTC from the cited company release; no logos or photos."}


def thumb_vietnam_scex_dec28():
    """Ivory license certificate with red and gold frame: Vietnam's License No. 01/GP-BTC to SCEX,
    signed Dec. 24, 2026, with the six-month grace period for offshore trading."""
    base = gradient_bg(top=(255, 251, 240), bottom=(250, 242, 224))
    d = Draw(base)
    red = (150, 22, 30); gold = (200, 150, 36); teal = (20, 110, 110); ink = (50, 40, 40); mut = (124, 96, 84)
    d.rectangle([12, 12, 628, 348], outline=red, width=3)
    d.rectangle([19, 19, 621, 341], outline=gold, width=1)
    d.text((320, 30), "LICENSE No. 01/GP-BTC", font=font(FONT_B, 24), fill=red, anchor="ma")
    d.text((320, 62), "Vietnam's first license to organize a crypto asset trading market", font=font(FONT_R, 11), fill=mut, anchor="ma")
    d.line([(200, 82), (440, 82)], fill=gold, width=2)
    rows = [("Holder", "Sacom Crypto Asset Exchange (SCEX)"),
            ("Signed", "Dec. 24, 2026, State Securities Commission chair"),
            ("Capital", "VND 10 trillion (about $385 million)")]
    y = 92
    for k, v in rows:
        d.text((40, y), k, font=font(FONT_B, 11), fill=red)
        d.text((120, y), v, font=font(FONT_R, 11), fill=ink)
        y += 22
    acts = ["Organizing\ncrypto trading", "Proprietary\ntrading", "Custody\nservices", "Crypto issuance\nplatforms"]
    for i, a in enumerate(acts):
        x = 40 + i * 142
        d.rounded_rectangle([x, 162, x + 134, 206], radius=7, fill=(255, 255, 255), outline=teal, width=1)
        l1, l2 = a.split("\n")
        d.text((x + 67, 169), l1, font=font(FONT_B, 10), fill=teal, anchor="ma")
        d.text((x + 67, 185), l2, font=font(FONT_B, 10), fill=teal, anchor="ma")
    # grace period strip
    d.rounded_rectangle([40, 218, 600, 282], radius=8, fill=(18, 70, 74))
    d.text((54, 226), "SIX-MONTH GRACE PERIOD (RESOLUTION 05)", font=font(FONT_B, 9), fill=(255, 214, 120))
    d.line([(110, 262), (530, 262)], fill=gold, width=2)
    d.ellipse([104, 256, 116, 268], fill=gold)
    d.ellipse([524, 256, 536, 268], fill=(240, 110, 90))
    d.text((110, 271), "Dec. 24, 2026: first license", font=font(FONT_R, 8), fill=(220, 236, 232), anchor="ma")
    d.text((530, 271), "about Jun. 24, 2027 (our count)", font=font(FONT_R, 8), fill=(220, 236, 232), anchor="ma")
    d.text((320, 239), "Offshore trading by domestic investors may then bring penalties", font=font(FONT_R, 9), fill=(255, 255, 255), anchor="ma")
    d.text((40, 292), "Trading on SCEX is not live yet: launch date and coin list to be announced separately", font=font(FONT_R, 9), fill=ink)
    d.text((40, 322), "PLAINBTC.COM", font=font(FONT_B, 8), fill=mut)
    d.text((600, 322), "Sources: VietnamPlus (VNA), Cointelegraph, Stalkchain", font=font(FONT_R, 8), fill=mut, anchor="ra")
    return base, {"kind": "diagram", "sources": [
        {"title": "VietnamPlus: Vietnam grants first licence for crypto asset trading platform", "license": "Facts cited", "url": "https://en.vietnamplus.vn/vietnam-grants-first-licence-for-crypto-asset-trading-platform-post357999.vnp"},
        {"title": "Cointelegraph: Vietnam grants first crypto exchange license to SCEX", "license": "Facts cited", "url": "https://cointelegraph.com/news/vietnam-first-crypto-exchange-license-scex"},
        {"title": "Stalkchain: Vietnam licenses its first crypto exchange", "license": "Facts cited", "url": "https://stalkchain.com/news/vietnam-first-licensed-crypto-exchange-scex-01-gp-btc"},
    ], "note": "Editorial ivory license-certificate card by PlainBTC from cited reports; no logos or photos."}



def thumb_nomura_laser_digital_dec28():
    """Warm coral and brown transfer diagram; the smaller homepage card uses a simplified composition."""
    brown = (74, 30, 28); coral = (224, 100, 72); peach = (255, 236, 218); yellow = (255, 207, 112)
    ink = (70, 42, 36); mut = (124, 82, 68)
    base = gradient_bg(top=(255, 241, 226), bottom=(255, 222, 197))
    d = Draw(base)
    d.ellipse([500, -110, 740, 130], fill=(255, 211, 174))
    d.ellipse([-100, 270, 110, 480], fill=(252, 207, 177))
    credits = {"kind": "diagram", "sources": [
        {"title": "Nomura Holdings: Regarding the transfer of Laser Digital to Marex", "license": "Facts cited", "url": "https://www.nomuraholdings.com/en/news/nr/nhi20261228.html"},
        {"title": "Marex Group: Marex agrees to acquire Laser Digital", "license": "Facts cited", "url": "https://www.globenewswire.com/news-release/2026/12/28/3427587/0/en/marex-agrees-to-acquire-institutional-digital-asset-platform-laser-digital-to-expand-its-prime-services-offering.html"},
    ], "note": "Editorial coral and brown ownership diagram by PlainBTC; text wordmarks only, no logos or photos."}
    if S == 1.0:
        d.rounded_rectangle([22, 22, 618, 338], radius=22, fill=brown)
        d.text((48, 45), "NOMURA", font=font(FONT_B, 25), fill=peach)
        d.text((592, 45), "MAREX", font=font(FONT_B, 25), fill=yellow, anchor="ra")
        d.text((320, 100), "100%", font=font(FONT_B, 112), fill=(255, 245, 232), anchor="ma")
        d.text((320, 226), "LASER DIGITAL", font=font(FONT_B, 30), fill=yellow, anchor="ma")
        d.line([(52, 285), (570, 285)], fill=coral, width=6)
        d.polygon([(590, 285), (560, 269), (560, 301)], fill=coral)
        return base, credits

    d.text((26, 22), "NOMURA  /  LASER DIGITAL  /  MAREX", font=font(FONT_B, 12), fill=brown)
    d.text((614, 22), "DEC. 28, 2026", font=font(FONT_B, 11), fill=mut, anchor="ra")
    d.text((26, 48), "A full change of ownership", font=font(FONT_B, 30), fill=brown)

    d.rounded_rectangle([26, 112, 192, 260], radius=16, fill=(255, 250, 243), outline=brown, width=2)
    d.text((109, 130), "SELLER", font=font(FONT_B, 10), fill=mut, anchor="ma")
    d.text((109, 158), "Nomura", font=font(FONT_B, 30), fill=brown, anchor="ma")
    d.text((109, 204), "Launched Laser Digital", font=font(FONT_R, 11), fill=ink, anchor="ma")
    d.text((109, 220), "in 2022", font=font(FONT_R, 11), fill=ink, anchor="ma")

    d.rounded_rectangle([224, 98, 416, 274], radius=76, fill=brown)
    d.text((320, 126), "100%", font=font(FONT_B, 52), fill=yellow, anchor="ma")
    d.text((320, 190), "Laser Digital", font=font(FONT_B, 21), fill=(255, 250, 243), anchor="ma")
    d.text((320, 222), "More than 100 clients", font=font(FONT_R, 11), fill=peach, anchor="ma")

    d.rounded_rectangle([448, 112, 614, 260], radius=16, fill=coral)
    d.text((531, 130), "BUYER", font=font(FONT_B, 10), fill=(255, 240, 225), anchor="ma")
    d.text((531, 158), "Marex", font=font(FONT_B, 30), fill=(255, 255, 255), anchor="ma")
    d.text((531, 204), "Nasdaq: MRX", font=font(FONT_R, 11), fill=(255, 245, 235), anchor="ma")
    d.text((531, 220), "Prime services", font=font(FONT_R, 11), fill=(255, 245, 235), anchor="ma")
    for a, b in [(196, 220), (420, 444)]:
        d.line([(a, 186), (b - 7, 186)], fill=brown, width=3)
        d.polygon([(b, 186), (b - 10, 179), (b - 10, 193)], fill=brown)

    d.rounded_rectangle([26, 290, 614, 318], radius=8, fill=(255, 249, 240))
    d.text((320, 304), "Pending regulatory approval   |   Expected close: first half of 2027   |   Price not disclosed", font=font(FONT_B, 10), fill=brown, anchor="mm")
    d.text((26, 331), "PLAINBTC.COM", font=font(FONT_B, 8), fill=mut)
    d.text((614, 331), "Sources: Nomura Holdings, Marex Group", font=font(FONT_R, 8), fill=mut, anchor="ra")
    return base, credits


def thumb_aave_kelp_dec28():
    """Burgundy and lime bar chart of BlockPinned's estimate of Aave DAO wallets before and after payment."""
    bg = (91, 24, 61); dark = (65, 15, 44); lime = (218, 242, 111); pink = (255, 183, 194); white = (255, 246, 242)
    base = gradient_bg(top=bg, bottom=dark)
    d = Draw(base)
    credits = {"kind": "chart", "sources": [
        {"title": "Aave Governance Forum: Closing the WETH Deficit on Aave V3 Ethereum Core", "license": "Facts cited", "url": "https://governance.aave.com/t/direct-to-aip-closing-the-weth-deficit-on-aave-v3-ethereum-core/26798"},
        {"title": "Cointelegraph: Aave approves up to $63M to settle Kelp exploit debt on Ethereum", "license": "Facts cited", "url": "https://cointelegraph.com/news/aave-approves-up-to-63m-settle-kelp-exploit-debt-ethereum"},
    ], "note": "Editorial burgundy and lime chart by PlainBTC using BlockPinned's Dec. 26, 2026 estimate; no logos or photos."}
    if S == 1.0:
        d.rectangle([0, 0, 330, 360], fill=lime)
        d.text((28, 34), "AAVE DAO", font=font(FONT_B, 22), fill=dark)
        d.text((28, 115), "99.18%", font=font(FONT_B, 66), fill=dark)
        d.text((30, 200), "of votes in favor", font=font(FONT_B, 22), fill=dark)
        d.text((30, 296), "Vote on Dec. 26, 2026", font=font(FONT_R, 15), fill=bg)
        d.text((485, 60), "UP TO", font=font(FONT_B, 18), fill=pink, anchor="ma")
        d.text((485, 112), "39,639", font=font(FONT_B, 55), fill=white, anchor="ma")
        d.text((485, 178), "ETH", font=font(FONT_B, 55), fill=lime, anchor="ma")
        for i in range(3):
            y = 265 + i * 17
            d.ellipse([420, y, 550, y + 30], fill=pink if i == 2 else bg, outline=pink, width=3)
        return base, credits

    d.text((26, 22), "AAVE DAO  /  APPROVED DEC. 26, 2026", font=font(FONT_B, 12), fill=lime)
    d.text((26, 47), "Up to 39,639 ETH for the Kelp recovery", font=font(FONT_B, 24), fill=white)
    d.rounded_rectangle([26, 99, 222, 296], radius=14, fill=lime)
    d.text((124, 124), "CONTRIBUTION", font=font(FONT_B, 11), fill=dark, anchor="ma")
    d.text((124, 151), "$63M", font=font(FONT_B, 52), fill=dark, anchor="ma")
    d.text((124, 216), "maximum, approximate", font=font(FONT_R, 11), fill=dark, anchor="ma")
    d.line([(46, 241), (202, 241)], fill=(160, 184, 65), width=1)
    d.text((124, 256), "99.18% voted in favor", font=font(FONT_B, 12), fill=dark, anchor="ma")

    d.text((246, 101), "DAO wallets excluding AAVE tokens (estimate)", font=font(FONT_B, 12), fill=white)
    rows = [("Before the contribution", "$94M", 94, pink), ("After the contribution", "$31M", 31, lime)]
    for i, (lab, val, n, col) in enumerate(rows):
        y = 133 + i * 74
        d.text((246, y), lab, font=font(FONT_R, 12), fill=white)
        w = 278 * n / 94
        d.rounded_rectangle([246, y + 21, 246 + w, y + 53], radius=5, fill=col)
        d.text((258 + w, y + 37), val, font=font(FONT_B, 20), fill=white, anchor="lm")
    d.text((246, 285), "Some assets excluded; prices as of Dec. 26, 2026", font=font(FONT_R, 9), fill=pink)
    d.text((26, 312), "Separate technical proposal still needed to clear the 52,964 WETH deficit on Ethereum Core", font=font(FONT_B, 10), fill=white)
    d.text((26, 332), "PLAINBTC.COM", font=font(FONT_B, 8), fill=pink)
    d.text((614, 332), "Sources: Aave Governance Forum (TokenLogic, BlockPinned), Cointelegraph", font=font(FONT_R, 8), fill=pink, anchor="ra")
    return base, credits


def thumb_etf_dec29():
    """Lemon and magenta donut preview; homepage card shows three session tickets."""
    lemon=(255,235,107); ink=(48,24,57); mag=(224,50,119); purple=(112,48,160); teal=(0,145,135); white=(255,253,239)
    credits={"kind":"chart","sources":[{"title":"Farside Investors: Bitcoin ETF flow data","license":"Facts cited","url":"https://farside.co.uk/btc/"}],
             "note":"Editorial chart by PlainBTC from Farside Investors data."}
    base=gradient_bg(top=lemon,bottom=(255,218,77)); d=Draw(base)
    def t(x,y,s,size,c=ink,b=True,a=None,width=None):
        size0=size
        while width and d.textlength(s,font=font(FONT_B if b else FONT_R,size))>width and size>7: size-=0.5
        d.text((x,y),s,font=font(FONT_B if b else FONT_R,size),fill=c,anchor=a)
    if S==1.0:
        d.rectangle([0,0,640,360],fill=ink)
        for i in range(3):
            x=24+i*202; y=[65,38,78][i]
            col=[teal,lemon,mag][i]; fg=white if i!=1 else ink
            d.rounded_rectangle([x+5,y+7,x+193,y+243],radius=15,fill=(25,12,32))
            d.rounded_rectangle([x,y,x+188,y+237],radius=15,fill=col)
            t(x+94,y+27,["DEC 23","DEC 24","DEC 28"][i],23,fg,a="mm")
            d.line([(x+20,y+54),(x+168,y+54)],fill=fg,width=2)
            # upward arrow
            cx=x+94
            d.polygon([(cx,y+76),(cx+39,y+119),(cx+15,y+119),(cx+15,y+153),(cx-15,y+153),(cx-15,y+119),(cx-39,y+119)],fill=fg)
            t(x+94,y+194,["+$19.8M","+$281.7M","+$147.8M"][i],34,fg,a="mm",width=170)
        t(320,341,"US SPOT BITCOIN ETFS  /  FARSIDE INVESTORS",12,lemon,a="mm")
        return base,credits

    d.ellipse([345,40,625,320],fill=ink)
    vals=[78.1,67.6,2.1]; cols=[mag,purple,teal]; start=-90
    for v,c in zip(vals,cols):
        end=start+360*v/sum(vals)
        d.pieslice([358,53,612,307],start=start,end=end,fill=c)
        start=end
    d.ellipse([424,119,546,241],fill=lemon)
    t(485,168,"DEC 28",20,ink,a="mm")
    t(485,193,"2026",16,ink,b=False,a="mm")
    t(30,29,"US SPOT BITCOIN ETFS",15)
    t(30,61,"+$147.8M",65,ink,width=305)
    t(30,139,"Net inflow",25,ink,b=False)
    for i,(lab,c) in enumerate([("BlackRock IBIT   $78.1M",mag),("Fidelity FBTC   $67.6M",purple),("Grayscale Mini   $2.1M",teal)]):
        y=202+i*36
        d.rounded_rectangle([31,y,51,y+20],radius=4,fill=c)
        t(62,y+10,lab,17,ink,a="lm",width=270)
    t(30,327,"Source: Farside Investors",11,ink,b=False)
    t(610,327,"PLAINBTC.COM",11,ink,a="ra")
    return base,credits


def thumb_korea_dec29():
    """Bright aqua calendar and bank-to-blockchain preview; distinct midnight teal card."""
    aqua=(111,226,221); ink=(8,64,72); white=(246,255,252); orange=(255,137,83); deep=(5,43,53)
    credits={"kind":"diagram","sources":[{"title":"Financial Services Commission: Regulatory Exemption from Network Separation Available for Use of Blockchain in Innovative Financial Services","license":"Facts cited","url":"https://www.fsc.go.kr/eng/pr010101/88483"}],
             "note":"Editorial diagram by PlainBTC; no logos or photos."}
    base=gradient_bg(top=(134,237,228),bottom=(65,199,204)); d=Draw(base)
    def t(x,y,s,size,c=ink,b=True,a=None,width=None):
        while width and d.textlength(s,font=font(FONT_B if b else FONT_R,size))>width and size>7: size-=.5
        d.text((x,y),s,font=font(FONT_B if b else FONT_R,size),fill=c,anchor=a)
    def bank(cx,y,w,c,bg):
        d.polygon([(cx,y),(cx-w/2,y+w*.32),(cx+w/2,y+w*.32)],fill=c)
        for j in range(4):
            x=cx-w*.4+j*w*.23
            d.rectangle([x,y+w*.39,x+w*.11,y+w*.78],fill=c)
        d.rectangle([cx-w/2,y+w*.83,cx+w/2,y+w*.94],fill=c)
    if S==1.0:
        d.rectangle([0,0,640,360],fill=deep)
        for x in range(0,640,32):
            d.line([(x,0),(x,360)],fill=(12,59,68),width=1)
        for y in range(0,360,32):
            d.line([(0,y),(640,y)],fill=(12,59,68),width=1)
        d.ellipse([28,75,218,265],outline=aqua,width=3)
        bank(123,105,130,white,deep)
        t(123,292,"FINANCIAL FIRMS",17,white,a="mm",width=200)
        d.line([(229,170),(275,170)],fill=orange,width=5)
        d.polygon([(320,105),(375,128),(368,190),(320,232),(272,190),(265,128)],fill=orange)
        d.rounded_rectangle([305,157,335,190],radius=4,fill=deep)
        d.arc([309,139,331,169],start=180,end=360,fill=deep,width=5)
        t(320,292,"SECURE GATEWAY",17,orange,a="mm",width=190)
        d.line([(385,170),(425,170)],fill=aqua,width=5)
        for j,(x,y) in enumerate([(430,100),(508,100),(469,181)]):
            d.rounded_rectangle([x,y,x+64,y+64],radius=10,fill=aqua)
            d.rectangle([x+22,y+22,x+42,y+42],fill=deep)
        d.line([(494,132),(508,132)],fill=aqua,width=5)
        d.line([(462,164),(485,181),(540,164),(520,181)],fill=aqua,width=5)
        t(501,292,"BLOCKCHAIN",17,white,a="mm")
        t(320,34,"SOUTH KOREA  /  JANUARY 2027",18,aqua,a="mm")
        t(320,337,"Source: Financial Services Commission",11,aqua,b=False,a="mm")
        return base,credits

    for r in [80,135,190,245]:
        d.ellipse([500-r,180-r,500+r,180+r],outline=(160,241,230),width=2)
    t(30,24,"SOUTH KOREA  /  FINANCIAL SERVICES COMMISSION",13,ink,width=580)
    # calendar
    d.rounded_rectangle([36,76,272,306],radius=16,fill=white)
    d.rounded_rectangle([36,76,272,133],radius=16,fill=orange)
    d.rectangle([36,110,272,133],fill=orange)
    for x in [77,225]:
        d.rounded_rectangle([x,64,x+13,94],radius=5,fill=ink)
    t(154,106,"APPLICATIONS",20,ink,a="mm")
    t(154,181,"JANUARY",43,ink,a="mm",width=210)
    t(154,239,"2027",51,ink,a="mm",width=210)
    # bank and chain
    bank(345,113,82,ink,aqua)
    d.line([(398,151),(444,151)],fill=ink,width=5)
    d.polygon([(454,151),(439,141),(439,161)],fill=ink)
    pts=[(490,205),(565,205),(528,130)]
    d.line([pts[0],pts[1],pts[2],pts[0]],fill=ink,width=4)
    for x,y in pts:
        d.rounded_rectangle([x-24,y-24,x+24,y+24],radius=7,fill=ink)
        d.rounded_rectangle([x-10,y-10,x+10,y+10],radius=3,fill=aqua)
    d.rounded_rectangle([306,267,608,310],radius=12,fill=ink)
    t(457,288,"Stablecoins excluded",19,white,a="mm",width=280)
    t(30,328,"Source: FSC, Dec. 29, 2026",11,ink,b=False)
    t(610,328,"PLAINBTC.COM",11,ink,a="ra")
    return base,credits



def thumb_cftc_perps_dec29_pm():
    """Coral court order with courthouse; separate olive scales-of-justice thumbnail."""
    coral=(255,153,126); ink=(73,30,39); paper=(255,249,235); red=(190,42,48); white=(255,255,255)
    credits={"kind":"illustration","sources":[{"title":"S.D.N.Y.: Capital Markets Alliance Association v. CFTC, Opinion and Order","license":"Facts cited","url":"https://storage.courtlistener.com/recap/gov.uscourts.nysd.676387/gov.uscourts.nysd.676387.110.0.pdf"}],
             "note":"Editorial illustration by PlainBTC; no logos or photos."}
    base=gradient_bg(top=(255,177,143),bottom=coral); d=Draw(base)
    def t(x,y,s,size,c=ink,b=True,a=None,width=None):
        while width and d.textlength(s,font=font(FONT_B if b else FONT_R,size))>width and size>7: size-=.5
        d.text((x,y),s,font=font(FONT_B if b else FONT_R,size),fill=c,anchor=a)
    if S==1.0:
        bg=(77,83,38); light=(239,235,207); gold=(248,202,104)
        d.rectangle([0,0,640,360],fill=bg)
        d.ellipse([180,35,460,315],fill=(91,98,46))
        d.line([(320,55),(320,270)],fill=light,width=9)
        d.line([(145,108),(495,80)],fill=light,width=8)
        d.ellipse([308,43,332,67],fill=gold)
        d.polygon([(292,264),(348,264),(365,278),(275,278)],fill=light)
        for cx,top,bottom in [(160,107,211),(480,82,187)]:
            d.line([(cx,top),(cx-65,bottom),(cx+65,bottom),(cx,top)],fill=light,width=3)
            d.chord([cx-76,bottom-35,cx+76,bottom+35],start=0,end=180,fill=gold)
        t(160,290,"CFTC",32,light,a="mm")
        t(480,290,"SEC",32,light,a="mm")
        t(320,335,"Source: U.S. District Court, S.D.N.Y.",11,light,b=False,a="mm")
        return base,credits

    # courthouse on the right
    cx=486
    d.polygon([(cx,54),(365,119),(607,119)],fill=ink)
    d.rectangle([365,124,607,139],fill=ink)
    for j in range(5):
        x=382+j*47
        d.rectangle([x,145,x+22,260],fill=paper)
        d.rectangle([x-5,141,x+27,150],fill=paper)
        d.rectangle([x-5,255,x+27,264],fill=paper)
    d.rectangle([365,265,607,279],fill=ink)
    d.rectangle([352,280,620,294],fill=ink)
    # order paper
    d.rounded_rectangle([37,37,379,307],radius=5,fill=(222,112,91))
    d.rectangle([29,29,370,299],fill=paper)
    t(49,46,"S.D.N.Y.  /  DEC. 29, 2026",13,ink)
    t(49,75,"Stock perpetuals",32,ink,width=303)
    t(49,114,"CFTC approvals",32,ink,width=303)
    d.rounded_rectangle([49,165,229,218],radius=5,outline=red,width=4)
    t(139,191,"STAYED",35,red,a="mm")
    for j,s in enumerate(["Kalshi","Coinbase","Bitnomial"]):
        x=49+j*103
        d.rounded_rectangle([x,243,x+94,273],radius=15,fill=(255,226,211))
        t(x+47,258,s,15,ink,a="mm",width=87)
    t(30,326,"Source: U.S. District Court, S.D.N.Y.",11,ink,b=False)
    t(610,326,"PLAINBTC.COM",11,ink,a="ra")
    return base,credits


def thumb_brasil_dec29_pm():
    """Bright yellow and Brazilian-green fund flow; separate charcoal wallet-network thumbnail."""
    yellow=(255,211,69); green=(0,124,86); dark=(0,69,55); white=(255,253,240); pink=(239,83,91)
    credits={"kind":"chart","sources":[{"title":"Bitquery: Brasil Bitcoin hack investigation","license":"Facts cited","url":"https://bitquery.io/investigations/brasil-bitcoin-hack"}],
             "note":"Editorial chart by PlainBTC from Bitquery data."}
    base=gradient_bg(top=(255,221,99),bottom=yellow); d=Draw(base)
    def t(x,y,s,size,c=dark,b=True,a=None,width=None):
        while width and d.textlength(s,font=font(FONT_B if b else FONT_R,size))>width and size>7: size-=.5
        d.text((x,y),s,font=font(FONT_B if b else FONT_R,size),fill=c,anchor=a)

    def wallet(x,y,w,h,body,detail):
        d.rounded_rectangle([x,y,x+w,y+h],radius=w*.12,fill=body)
        d.rounded_rectangle([x+w*.62,y+h*.34,x+w*1.04,y+h*.68],radius=w*.06,fill=detail)
        rr=w*.035
        d.ellipse([x+w*.76-rr,y+h*.51-rr,x+w*.76+rr,y+h*.51+rr],fill=body)

    if S==1.0:
        bg=(46,39,43); cream=(255,240,211); orange=(255,128,85)
        d.rectangle([0,0,640,360],fill=bg)
        for rr in [70,115,160,205]:
            d.ellipse([175-rr,174-rr,175+rr,174+rr],outline=(66,55,57),width=2)
        chains=[("Ethereum",440,49),("Bitcoin",535,125),("Tron",440,216),("Solana",535,291)]
        for name,x,y in chains:
            d.line([(255,174),(x-85,y)],fill=orange,width=3)
        wallet(91,111,174,126,cream,orange)
        for name,x,y in chains:
            d.rounded_rectangle([x-85,y-22,x+85,y+22],radius=22,fill=(78,60,61),outline=orange,width=2)
            t(x,y,name,19,cream,a="mm",width=155)
        t(320,338,"Affected networks (selection)  /  Bitquery",11,cream,b=False,a="mm")
        return base,credits

    # Green diamond inspired by Brazilian colors
    d.polygon([(478,25),(650,171),(478,315),(306,171)],fill=green)
    wallet(385,111,170,120,white,pink)
    d.line([(535,97),(580,66)],fill=white,width=6)
    d.polygon([(588,59),(558,65),(579,88)],fill=white)
    d.rounded_rectangle([395,250,561,283],radius=16,fill=dark)
    t(478,266,"PLATFORM PAUSED",15,white,a="mm",width=154)

    t(30,28,"BRASIL BITCOIN  /  DEC. 29, 2026",14,dark)
    t(28,62,"~$6.6M",67,dark,width=320)
    t(30,137,"Estimated theft",24,dark,b=False)
    d.rounded_rectangle([30,192,347,274],radius=12,fill=white)
    t(45,203,"~$3.9M",28,green)
    t(45,239,"arrived after the theft began",14,dark,b=False,width=290)
    t(30,326,"Source: Bitquery, Dec. 29, 2026",11,dark,b=False)
    t(610,326,"PLAINBTC.COM",11,dark,a="ra")
    return base,credits
def thumb_eth_slashing_dec29_pm():
    """Mint shield with Ethereum logo; separate lavender validator-network thumbnail."""
    import math
    ink=(18,67,62); mint=(190,241,220); teal=(0,119,103); white=(255,255,250); coral=(244,112,94)
    credits={"kind":"illustration","sources":[
      {"title":"Ethereum Foundation: Consensus Layer upgrade for January 7, 2027","license":"Facts cited","url":"https://blog.ethereum.org/2026/12/29/cl-upgrade-jan727"},
      {"title":"Ethereum glyph via @web3icons/core","license":"MIT","url":"https://github.com/0xa3k5/web3icons"}],
      "note":"Editorial illustration by PlainBTC with Ethereum logo for identification."}
    base=gradient_bg(top=(211,249,234),bottom=(157,229,207)); d=Draw(base)
    def t(x,y,s,size,c=ink,b=True,a=None,width=None):
        while width and d.textlength(s,font=font(FONT_B if b else FONT_R,size))>width and size>7: size-=.5
        d.text((x,y),s,font=font(FONT_B if b else FONT_R,size),fill=c,anchor=a)
    if S==1.0:
        bg=(92,65,143); light=(239,229,255); mid=(132,101,181); yellow=(255,220,121)
        d.rectangle([0,0,640,360],fill=bg)
        for row in range(5):
            for col in range(10):
                x=32+col*64+(32 if row%2 else 0); y=25+row*70
                d.line([(x,y),(x+64,y)],fill=(111,82,160),width=2)
                if row<4: d.line([(x,y),(x+(32 if row%2==0 else -32),y+70)],fill=(111,82,160),width=2)
        for row in range(5):
            for col in range(10):
                x=32+col*64+(32 if row%2 else 0); y=25+row*70
                d.ellipse([x-7,y-7,x+7,y+7],fill=mid)
        d.ellipse([190,40,450,300],fill=(76,51,122))
        d.ellipse([211,61,429,279],fill=light)
        d.rounded_rectangle([270,104,306,236],radius=8,fill=bg)
        d.rounded_rectangle([334,104,370,236],radius=8,fill=bg)
        for cx,cy in [(125,95),(515,95),(125,245),(515,245)]:
            d.ellipse([cx-34,cy-34,cx+34,cy+34],fill=yellow)
            # small vote marks
            d.line([(cx-14,cy),(cx-4,cy+11),(cx+16,cy-12)],fill=bg,width=6)
        t(624,337,"Illustration: PlainBTC",11,light,b=False,a="ra")
        return base,credits

    # shield
    cx=479
    d.ellipse([cx-145,31,cx+145,321],fill=(174,235,213))
    d.polygon([(cx,40),(cx+113,83),(cx+105,190),(cx+73,251),(cx,303),(cx-73,251),(cx-105,190),(cx-113,83)],fill=ink)
    d.polygon([(cx,55),(cx+97,92),(cx+90,186),(cx+62,239),(cx,283),(cx-62,239),(cx-90,186),(cx-97,92)],fill=white)
    logo=Image.open(IMG/"coins"/"eth.png")
    paste_contain(base,logo,(cx-66,91,132,143),pad=0)
    d=Draw(base)
    d.ellipse([cx+64,218,cx+130,284],fill=coral)
    d.rectangle([cx+85,234,cx+94,268],fill=white)
    d.rectangle([cx+101,234,cx+110,268],fill=white)

    t(30,30,"ETHEREUM  /  EIP-8560",15,ink)
    t(28,65,"JAN 7",75,ink,width=320)
    t(31,151,"2027",31,teal)
    d.rounded_rectangle([30,207,337,290],radius=13,fill=white)
    t(46,219,"Attester slashing",23,ink,width=275)
    t(46,254,"Temporary pause",20,teal,b=False,width=275)
    t(30,325,"Source: Ethereum Foundation. Logo: ethereum.org",11,ink,b=False)
    t(610,325,"PLAINBTC.COM",11,ink,a="ra")
    return base,credits


def thumb_bitmart_dec29_pm():
    """Peach illustration of a disputed key; separate turquoise locked-account thumbnail."""
    ink=(91,31,61); peach=(255,190,164); white=(255,249,238); wine=(139,39,82); gold=(255,215,112)
    credits={"kind":"illustration","sources":[{"title":"BitMart provisional liquidators: Notice to creditors and users","license":"Facts cited","url":"https://www.bitmart-liquidation.com/documents/2026-12-27-notice-to-users-and-creditors.pdf"}],
             "note":"Editorial illustration by PlainBTC; no logos or photos."}
    base=gradient_bg(top=(255,211,187),bottom=peach); d=Draw(base)
    def t(x,y,s,size,c=ink,b=True,a=None,width=None):
        while width and d.textlength(s,font=font(FONT_B if b else FONT_R,size))>width and size>7: size-=.5
        d.text((x,y),s,font=font(FONT_B if b else FONT_R,size),fill=c,anchor=a)

    def key(x,y,col,bg,k=1):
        d.ellipse([x,y,x+90*k,y+90*k],fill=col)
        d.ellipse([x+27*k,y+27*k,x+63*k,y+63*k],fill=bg)
        d.rectangle([x+80*k,y+32*k,x+220*k,y+57*k],fill=col)
        d.rectangle([x+160*k,y+50*k,x+181*k,y+85*k],fill=col)
        d.rectangle([x+197*k,y+50*k,x+220*k,y+76*k],fill=col)

    if S==1.0:
        bg=(22,119,121); light=(224,249,241); deep=(13,83,87); orange=(255,169,112)
        d.rectangle([0,0,640,360],fill=bg)
        for i in range(-2,12):
            d.line([(i*80,0),(i*80+360,360)],fill=(28,132,132),width=22)
        # account card
        d.rounded_rectangle([74,65,395,290],radius=18,fill=deep)
        d.rounded_rectangle([65,55,386,280],radius=18,fill=light)
        d.rounded_rectangle([65,55,386,105],radius=18,fill=(194,232,222))
        d.rectangle([65,85,386,105],fill=(194,232,222))
        t(88,80,"BitMart",23,deep,a="lm")
        d.ellipse([91,130,147,186],fill=(155,209,199))
        d.ellipse([108,140,130,162],fill=light)
        d.pieslice([101,159,137,185],180,360,fill=light)
        d.rounded_rectangle([164,139,350,153],radius=7,fill=(155,209,199))
        d.rounded_rectangle([164,168,310,182],radius=7,fill=(189,225,215))
        d.rounded_rectangle([91,216,300,249],radius=8,fill=(255,218,183))
        t(195,232,"Withdrawals paused",15,wine,a="mm",width=190)
        # padlock
        d.arc([414,64,544,211],180,360,fill=light,width=25)
        d.rectangle([414,137,439,190],fill=light)
        d.rectangle([519,137,544,190],fill=light)
        d.rounded_rectangle([383,174,576,309],radius=20,fill=orange)
        d.ellipse([463,211,496,244],fill=deep)
        d.polygon([(470,233),(489,233),(494,270),(465,270)],fill=deep)
        t(30,335,"Source: BitMart provisional liquidators",11,light,b=False)
        return base,credits

    t(30,27,"BITMART",18,ink)
    t(29,57,"Who holds the keys?",43,ink,width=580)
    # two opposing cards
    d.rounded_rectangle([30,126,235,296],radius=16,fill=white)
    d.rounded_rectangle([405,126,610,296],radius=16,fill=white)
    # court icon left
    d.polygon([(132,143),(65,177),(200,177)],fill=wine)
    for j in range(4):
        x=78+j*33
        d.rectangle([x,183,x+13,230],fill=wine)
    d.rectangle([65,234,200,244],fill=wine)
    t(132,270,"Liquidators",22,ink,a="mm",width=180)
    # person icon right
    d.ellipse([482,143,532,193],fill=wine)
    d.pieslice([461,198,553,288],180,360,fill=wine)
    t(507,270,"Founder",22,ink,a="mm",width=180)

    # vertical-ish central key drawn on separate layer and rotated
    layer=Image.new("RGBA",base.size,(0,0,0,0))
    from PIL import ImageDraw
    ld=ImageDraw.Draw(layer)
    def P(box): return tuple(int(round(v*S)) for v in box)
    ld.ellipse(P((224,164,304,244)),fill=ink)
    ld.ellipse(P((247,187,281,221)),fill=peach)
    ld.rectangle(P((294,193,408,215)),fill=ink)
    ld.rectangle(P((363,210,380,239)),fill=ink)
    ld.rectangle(P((391,210,408,232)),fill=ink)
    layer=layer.rotate(90,center=(320*S,207*S),resample=Image.Resampling.BICUBIC)
    merged=Image.alpha_composite(base.convert("RGBA"),layer).convert("RGB")
    base.paste(merged); d=Draw(base)
    t(30,325,"Source: BitMart provisional liquidators, Dec. 27, 2026",11,ink,b=False)
    t(610,325,"PLAINBTC.COM",11,ink,a="ra")
    return base,credits

def thumb_bittensor_dec30_am():
    """Mustard bridge illustration; separate raspberry and cream neural-network thumbnail."""
    import math
    credits={"kind":"illustration","sources":[
      {"title":"Unchained: Bittensor Hit for About 230,000 TAO","license":"Facts cited","url":"https://unchainedcrypto.com/suspected-exploit-prompts-bittensor-to-halt-its-blockchain/"},
      {"title":"Ethereum glyph via @web3icons/core","license":"MIT","url":"https://github.com/0xa3k5/web3icons"}],
      "note":"Editorial illustration by PlainBTC; Ethereum logo for identification."}
    brown=(80,35,24); cream=(255,247,222); red=(204,54,43); yellow=(255,205,65)
    base=gradient_bg(top=(255,226,228),bottom=(255,190,190)); d=Draw(base)
    def t(x,y,s,size,c=brown,b=True,a=None,width=None):
        while width and d.textlength(s,font=font(FONT_B if b else FONT_R,size))>width and size>7: size-=.5
        d.text((x,y),s,font=font(FONT_B if b else FONT_R,size),fill=c,anchor=a)

    if S==1.0:
        bg=(153,35,62); dark=(112,23,49); pink=(219,92,111); light=(255,239,211)
        d.rectangle([0,0,640,360],fill=bg)
        left=[[(55,90),(55,180),(55,270)],[(145,55),(145,137),(145,222),(145,305)],[(240,95),(240,180),(240,265)]]
        right=[[(400+(640-x-400),y) for x,y in []]] 
        right=[[(640-x,y) for x,y in layer] for layer in reversed(left)]
        for net,col in ((left,pink),(right,(190,65,91))):
            for i in range(len(net)-1):
                for p in net[i]:
                    for q in net[i+1]:
                        d.line([p,q],fill=col,width=2)
            for i,layer in enumerate(net):
                for x,y in layer:
                    rr=13 if i==2 else 10
                    d.ellipse([x-rr,y-rr,x+rr,y+rr],fill=light if net is left else dark,outline=light,width=3)
        for x in (268,366):
            d.rounded_rectangle([x-19,147,x+19,213],radius=6,fill=yellow)
        d.polygon([(326,112),(294,184),(316,184),(303,246),(349,165),(325,165),(344,112)],fill=cream,outline=dark)
        t(624,335,"Illustration: PlainBTC",11,light,b=False,a="ra")
        return base,credits

    t(28,25,"BITTENSOR  /  TAO",15,brown)
    t(27,49,"About 230,000 TAO",51,brown,width=580)
    t(29,108,"moved without authorization",21,brown,b=False)

    # river
    d.rounded_rectangle([0,218,640,309],radius=0,fill=(135,190,181))
    for row in range(3):
        for col in range(9):
            x=col*78+(row%2)*25-15; y=234+row*26
            d.arc([x,y,x+36,y+14],start=190,end=350,fill=(179,220,211),width=3)
    # banks
    d.polygon([(0,220),(190,220),(218,310),(0,310)],fill=brown)
    d.polygon([(450,220),(640,220),(640,310),(422,310)],fill=brown)
    # bridge decks
    d.polygon([(45,207),(287,207),(300,222),(45,229)],fill=cream)
    d.polygon([(354,225),(595,207),(595,229),(350,242)],fill=cream)
    for x in (105,270):
        d.rectangle([x,158,x+10,222],fill=brown)
    for x in (363,526):
        d.rectangle([x,158,x+10,224],fill=brown)
    d.line([(45,190),(110,160),(275,160),(294,207)],fill=brown,width=4)
    d.line([(348,222),(368,160),(531,160),(595,190)],fill=brown,width=4)
    for x in (145,185,225):
        d.line([(x,160),(x,207)],fill=brown,width=2)
    for x in (407,447,487):
        d.line([(x,160),(x,int(216-(x-368)*.07))],fill=brown,width=2)
    # pause badge in gap
    d.ellipse([294,137,350,193],fill=red,outline=cream,width=4)
    d.rounded_rectangle([311,151,318,179],radius=2,fill=cream)
    d.rounded_rectangle([327,151,334,179],radius=2,fill=cream)
    d.rounded_rectangle([28,244,200,299],radius=12,fill=cream)
    t(114,271,"Bittensor",23,brown,a="mm")
    d.rounded_rectangle([440,244,612,299],radius=12,fill=cream)
    logo=Image.open(IMG/"coins"/"eth.png")
    paste_contain(base,logo,(449,249,38,44),pad=0); d=Draw(base)
    t(548,271,"wrapped TAO",16,brown,a="mm",width=116)
    t(28,325,"Source: Unchained, Dec. 30, 2026. Illustration: PlainBTC",11,brown,b=False)
    t(612,325,"PLAINBTC.COM",11,brown,a="ra")
    return base,credits


def thumb_upbit_naver_dec30_am():
    """Sky-blue blocked merger; separate olive and cream market-share thumbnail."""
    import math
    ink=(19,66,89); white=(255,255,250); blue=(63,151,187); green=(0,153,91); red=(217,64,58)
    credits={"kind":"diagram","sources":[
      {"title":"Yonhap News Agency: Watchdog rejects Naver Financial-Dunamu merger","license":"Facts cited","url":"https://en.yna.co.kr/view/AEN20261230003500320"}],
      "note":"Editorial diagram by PlainBTC; company names used for identification."}
    base=gradient_bg(top=(211,241,250),bottom=(170,222,239)); d=Draw(base)
    def t(x,y,s,size,c=ink,b=True,a=None,width=None):
        while width and d.textlength(s,font=font(FONT_B if b else FONT_R,size))>width and size>7: size-=.5
        d.text((x,y),s,font=font(FONT_B if b else FONT_R,size),fill=c,anchor=a)

    if S==1.0:
        bg=(235,239,190); olive=(65,78,28); orange=(232,119,52)
        d.rectangle([0,0,640,360],fill=bg)
        for x in range(0,640,40):
            d.line([(x,0),(x,360)],fill=(224,229,176),width=1)
        cx,cy=218,177
        d.ellipse([cx-135,cy-135,cx+135,cy+135],fill=white)
        d.pieslice([cx-128,cy-128,cx+128,cy+128],start=-90,end=162,fill=(24,128,105))
        d.pieslice([cx-128,cy-128,cx+128,cy+128],start=162,end=270,fill=orange)
        d.ellipse([cx-78,cy-78,cx+78,cy+78],fill=bg)
        t(cx,cy-5,"70%",48,olive,a="mm")
        t(cx,cy+32,"Upbit",16,olive,a="mm")
        # two separate buildings
        d.ellipse([450,83,522,155],outline=olive,width=12)
        d.line([(510,143),(546,181)],fill=olive,width=15)
        d.rounded_rectangle([426,209,574,292],radius=13,fill=olive)
        for i,h in enumerate([25,43,32,57]):
            x=446+i*31
            d.rounded_rectangle([x,280-h,x+17,280],radius=3,fill=bg if i%2==0 else orange)
        t(624,337,"Illustration: PlainBTC. Source: Yonhap",11,olive,b=False,a="ra")
        return base,credits

    t(320,25,"SOUTH KOREA  /  FAIR TRADE COMMISSION",15,ink,a="ma")
    t(320,51,"Merger blocked",49,ink,a="ma")
    # left search card
    d.rounded_rectangle([34,124,265,302],radius=20,fill=white)
    d.rounded_rectangle([375,124,606,302],radius=20,fill=white)
    d.rounded_rectangle([64,144,234,186],radius=21,fill=(226,246,235))
    d.ellipse([78,154,98,174],outline=green,width=4)
    d.line([(96,172),(105,180)],fill=green,width=4)
    d.line([(116,165),(216,165)],fill=(125,191,157),width=5)
    t(149,218,"NAVER",30,green,a="mm")
    t(149,252,"Financial",21,ink,b=False,a="mm")
    t(149,280,"Search and payments",13,ink,b=False,a="mm")

    for i,h in enumerate([20,36,27,44,40]):
        x=438+i*25
        d.rounded_rectangle([x,187-h,x+14,187],radius=3,fill=blue if i%2==0 else ink)
    t(490,218,"DUNAMU",30,ink,a="mm")
    t(490,252,"Upbit",21,ink,b=False,a="mm")
    t(490,280,"70% of crypto trading",13,ink,b=False,a="mm")
    # arrows and stop sign
    d.line([(274,213),(287,213)],fill=ink,width=5)
    d.line([(353,213),(366,213)],fill=ink,width=5)
    pts=[]
    for i in range(8):
        ang=math.pi/8+i*math.pi/4
        pts.append((320+57*math.cos(ang),213+57*math.sin(ang)))
    d.polygon(pts,fill=red)
    d.rounded_rectangle([289,202,351,224],radius=4,fill=white)
    t(28,325,"Source: Yonhap News Agency, Dec. 30, 2026",11,ink,b=False)
    t(612,325,"PLAINBTC.COM",11,ink,a="ra")
    return base,credits


def thumb_ny_stablecoin_dec30_pm():
    """Lavender paired regulations; separate green distributed-reserves thumbnail."""
    ink=(65,31,83); purple=(123,65,153); cream=(255,249,240); orange=(238,139,91)
    credits={"kind":"illustration","sources":[{"title":"New York DFS adopts stablecoin regulations","license":"Facts cited","url":"https://www.dfs.ny.gov/reports_and_publications/press_releases/pr20261230"}],"note":"Editorial illustration by PlainBTC."}
    base=gradient_bg(top=(238,220,248),bottom=(211,180,233)); d=Draw(base)
    def t(x,y,s,size,c=ink,b=True,a=None,width=None):
        while width and d.textlength(s,font=font(FONT_B if b else FONT_R,size))>width and size>7: size-=.5
        d.text((x,y),s,font=font(FONT_B if b else FONT_R,size),fill=c,anchor=a)
    if S==1.0:
        bg=(30,91,73); light=(239,245,220); gold=(244,199,92); mid=(65,133,105)
        d.rectangle([0,0,640,360],fill=bg)
        for yy in range(0,360,24):
            for xx in range(0,640,24):
                d.ellipse([xx,yy,xx+3,yy+3],fill=mid)
        d.ellipse([263,24,377,138],fill=gold,outline=light,width=4)
        d.ellipse([277,38,363,124],outline=bg,width=3)
        t(320,81,"$",62,bg,a="mm")
        for cx in (130,320,510):
            d.line([(320,138),(320,166),(cx,166),(cx,193)],fill=light,width=4)
            d.rounded_rectangle([cx-73,193,cx+73,315],radius=15,fill=light)
            d.ellipse([cx-43,205,cx+43,291],fill=mid)
            d.ellipse([cx-29,219,cx+29,277],outline=light,width=5)
            d.line([(cx-22,248),(cx+22,248)],fill=light,width=5)
            d.line([(cx,226),(cx,270)],fill=light,width=5)
            d.ellipse([cx-8,240,cx+8,256],fill=gold)
        t(624,337,"Illustration: PlainBTC",11,light,b=False,a="ra")
        return base,credits

    t(28,22,"NEW YORK  /  DEPARTMENT OF FINANCIAL SERVICES",14,ink)
    t(28,46,"State and federal stablecoin rules",36,ink,width=584)
    for x,top,title,sub,col in [
        (28,"STATE","New York","DFS regulation",cream),
        (231,"FEDERAL","GENIUS Act","U.S. framework",cream)]:
        d.rounded_rectangle([x+5,116,x+184,303],radius=13,fill=(183,148,207))
        d.rounded_rectangle([x,109,x+179,296],radius=13,fill=col)
        t(x+18,126,top,13,purple)
        t(x+18,153,title,25,ink,width=145)
        t(x+18,188,sub,14,ink,b=False,width=145)
        for j,ww in enumerate((139,120,132,94)):
            d.rounded_rectangle([x+18,220+j*15,x+18+ww,225+j*15],radius=2,fill=(220,204,228))
    d.ellipse([198,247,240,289],fill=orange,outline=cream,width=3)
    d.line([(211,263),(227,263)],fill=cream,width=4)
    d.line([(211,272),(227,272)],fill=cream,width=4)
    d.rounded_rectangle([438,109,612,296],radius=15,fill=ink)
    d.rounded_rectangle([438,109,612,153],radius=15,fill=purple)
    d.rectangle([438,137,612,153],fill=purple)
    t(525,132,"JANUARY 2027",15,cream,a="mm")
    t(525,202,"18",76,cream,a="mm")
    t(525,269,"Effective date",16,cream,b=False,a="mm")
    t(28,325,"Source: New York DFS, Dec. 30, 2026. Illustration: PlainBTC",11,ink,b=False)
    t(612,325,"PLAINBTC.COM",11,ink,a="ra")
    return base,credits


def thumb_coinbase_report_dec30_pm():
    """Terracotta loss and safeguard diagram; separate mint account-check thumbnail."""
    ink=(92,34,36); cream=(255,247,232); red=(187,65,53); teal=(20,116,111); peach=(255,177,139)
    credits={"kind":"diagram","sources":[{"title":"Coinbase: Update on our December 25 2026 incident","license":"Facts cited","url":"https://www.coinbase.com/blog/update-on-our-december-25-2026-incident"}],"note":"Editorial diagram by PlainBTC; company names used for identification."}
    base=gradient_bg(top=(255,192,158),bottom=(250,157,126)); d=Draw(base)
    def t(x,y,s,size,c=ink,b=True,a=None,width=None):
        while width and d.textlength(s,font=font(FONT_B if b else FONT_R,size))>width and size>7: size-=.5
        d.text((x,y),s,font=font(FONT_B if b else FONT_R,size),fill=c,anchor=a)

    if S==1.0:
        bg=(218,243,231); dark=(18,83,79); mint=(132,204,184); pink=(239,116,116); white=(255,254,244)
        d.rectangle([0,0,640,360],fill=bg)
        for rr in (70,115,160,205):
            d.ellipse([320-rr,172-rr,320+rr,172+rr],outline=(190,229,213),width=2)
        # token document, then shield
        d.rounded_rectangle([70,65,284,288],radius=20,fill=white,outline=dark,width=3)
        d.rounded_rectangle([96,91,258,145],radius=12,fill=dark)
        t(177,118,"Solana",24,white,a="mm")
        for j in range(3):
            yy=174+j*35
            d.ellipse([98,yy-6,110,yy+6],fill=pink if j==1 else mint)
            d.rounded_rectangle([124,yy-5,252-(j%2)*25,yy+5],radius=4,fill=(212,222,213))
        for xx in range(298,382,20):
            d.line([(xx,177),(xx+10,177)],fill=dark,width=4)
        d.polygon([(480,48),(565,82),(558,196),(536,247),(480,300),(424,247),(402,196),(395,82)],fill=dark)
        d.polygon([(480,70),(544,96),(538,190),(520,232),(480,274),(440,232),(422,190),(416,96)],outline=mint,width=4)
        d.line([(443,173),(469,200),(519,139)],fill=white,width=13)
        t(624,337,"Illustration: PlainBTC",11,dark,b=False,a="ra")
        return base,credits

    t(28,23,"COINBASE  /  INCIDENT REPORT",14,ink)
    t(27,47,"$87.5 million",67,ink)
    t(30,125,"Estimated loss of Coinbase's corporate funds on Dec. 25",19,ink,b=False,width=580)
    d.rounded_rectangle([28,169,392,303],radius=17,fill=cream)
    t(47,185,"Automatic safeguard added",20,ink,width=326)
    # waveform stopped at shield
    pts=[(48,253),(91,253),(108,230),(127,278),(148,218),(169,270),(187,244),(215,244),(232,226),(250,266),(273,244),(305,244)]
    d.line(pts,fill=red,width=4)
    d.ellipse([308,218,372,282],fill=red)
    d.rounded_rectangle([328,233,336,267],radius=2,fill=cream)
    d.rounded_rectangle([345,233,353,267],radius=2,fill=cream)

    d.rounded_rectangle([410,169,612,303],radius=17,fill=teal)
    d.ellipse([489,181,533,225],fill=cream)
    d.line([(500,203),(508,212),(523,194)],fill=teal,width=5)
    t(511,246,"Customer funds",17,cream,a="mm",width=184)
    t(511,273,"Coinbase: unaffected",14,cream,b=False,a="mm",width=184)
    t(28,325,"Source: Coinbase, Dec. 29, 2026. Diagram: PlainBTC",11,ink,b=False)
    t(612,325,"PLAINBTC.COM",11,ink,a="ra")
    return base,credits


def thumb_btc_rally_dec30_eve():
    """Yellow candlestick preview; separate burgundy closing-price thumbnail."""
    ink=(70,30,45); cream=(255,247,220); yellow=(255,211,77); red=(139,42,65); green=(15,116,94)
    credits={"kind":"chart","sources":[{"title":"Kraken BTC/USD price data","license":"Public market data","url":"https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=5"}],"note":"Chart by PlainBTC from frozen Kraken data."}
    data=json.loads((ROOT/"tools/data/kraken-BTCUSD-dec30-2026-evening.json").read_text())
    base=gradient_bg(top=yellow,bottom=(255,190,73)); d=Draw(base)
    def t(x,y,s,size,c=ink,b=True,a=None,width=None):
        while width and d.textlength(s,font=font(FONT_B if b else FONT_R,size))>width and size>7: size-=.5
        d.text((x,y),s,font=font(FONT_B if b else FONT_R,size),fill=c,anchor=a)
    def dashed(x0,x1,y,c):
        x=x0
        while x<x1:
            d.line([(x,y),(min(x+7,x1),y)],fill=c,width=1.5); x+=13
    if S==1.0:
        bg=(117,35,66); light=(255,239,218); peach=(255,190,126)
        d.rectangle([0,0,640,360],fill=bg)
        for r in range(150,0,-30):
            d.ellipse([470-r,125-r,470+r,125+r],fill=(117+(150-r)//4,35+(150-r)//5,66))
        pts=data["points"]; x0,x1=42,598; top,bot=65,285
        lo,hi=47900,50300
        X=lambda tm:x0+(tm-pts[0][0])/(pts[-1][0]-pts[0][0])*(x1-x0)
        Y=lambda v:bot-(v-lo)/(hi-lo)*(bot-top)
        y50=Y(50000)
        dashed(x0,x1,y50,light)
        t(x0,y50-12,"$50,000",23,light,a="ls")
        line=[(X(a),Y(b)) for a,b in pts]
        d.line(line,fill=peach,width=5,joint="curve")
        hx=X(data["high_time"]+150); hy=Y(data["high"])
        d.ellipse([hx-8,hy-8,hx+8,hy+8],fill=light)
        d.line([(x0,300),(x1,300)],fill=(190,111,137),width=1)
        t(x0,320,"12 p.m. ET",16,light,b=False,a="lm")
        t(x1,320,"7 p.m. ET",16,light,b=False,a="rm")
        t(320,343,"Kraken data, Dec. 30, 2026",11,light,b=False,a="mm")
        return base,credits

    t(28,19,"KRAKEN BTC/USD",14,ink)
    t(27,51,"$50,146.10",44,ink,width=214)
    t(30,122,"High on Dec. 30, 2026",17,ink,b=False,width=212)
    t(30,151,"6:35 to 6:40 p.m. ET",16,ink,b=False,width=212)
    d.rounded_rectangle([28,190,238,294],radius=12,fill=ink)
    t(45,202,"+4.0%",43,yellow)
    t(46,257,"from the 4 p.m. ET price",13,cream,b=False,width=180)

    x0,x1,top,bot=264,614,48,291
    d.rounded_rectangle([252,35,616,309],radius=12,fill=cream)
    cs=data["candles"]; lo,hi=48000,50250
    Y=lambda v:bot-(v-lo)/(hi-lo)*(bot-top)
    y50=Y(50000)
    dashed(x0,x1-2,y50,red)
    t(x0+8,y50-5,"$50,000",13,red,a="ls")
    step=(x1-x0-12)/len(cs)
    for i,(tm,o,h,l,c) in enumerate(cs):
        x=x0+8+step*(i+.5); col=green if c>=o else red
        d.line([(x,Y(h)),(x,Y(l))],fill=col,width=1.5)
        a,b=sorted([Y(o),Y(c)])
        d.rectangle([x-step*.32,a,x+step*.32,max(b,a+1)],fill=col)
    t(28,328,"Source: Kraken, Dec. 30, 2026. Chart: PlainBTC",11,ink,b=False)
    t(612,328,"PLAINBTC.COM",11,ink,a="ra")
    return base,credits


def thumb_us_crypto_agencies_dec30_eve():
    """Coral migration priorities preview; separate teal cryptography illustration thumbnail."""
    import math
    ink=(65,32,47); cream=(255,247,231); teal=(12,111,115)
    credits={"kind":"diagram","sources":[{"title":"NIST: USG Follow-Up Joint Statement on Post Quantum Cryptography","license":"Facts cited","url":"https://www.nist.gov/news-events/news/2026/12/usg-follow-joint-statement-post-quantum-cryptography"}],"note":"Editorial illustration by PlainBTC."}
    base=gradient_bg(top=(255,157,132),bottom=(250,119,108));d=Draw(base)
    def t(x,y,s,size,c=ink,b=True,a=None,width=None):
        while width and d.textlength(s,font=font(FONT_B if b else FONT_R,size))>width and size>7: size-=.5
        d.text((x,y),s,font=font(FONT_B if b else FONT_R,size),fill=c,anchor=a)
    if S==1.0:
        bg=(12,105,110); light=(239,250,238); pale=(118,190,181); yellow=(255,222,103)
        d.rectangle([0,0,640,360],fill=bg)
        d.rounded_rectangle([55,62,285,292],radius=24,outline=light,width=4)
        upper=[];lower=[]
        for i in range(81):
            xx=-1.0+2.5*i/80
            yy=math.sqrt(max(xx**3+1,0))
            upper.append((157+xx*65,177-yy*38))
            lower.append((157+xx*65,177+yy*38))
        d.line(upper,fill=light,width=5,joint="curve")
        d.line(lower,fill=light,width=5,joint="curve")
        d.polygon([(310,157),(344,157),(344,135),(382,177),(344,219),(344,197),(310,197)],fill=yellow)
        for row in range(4):
            for col in range(4):
                x=414+col*43;y=93+row*43
                fill=yellow if (row,col) in [(0,1),(1,1),(1,2),(2,3),(3,0),(3,2)] else pale
                d.rounded_rectangle([x,y,x+32,y+32],radius=6,fill=fill)
        d.rounded_rectangle([400,62,598,292],radius=24,outline=light,width=4)
        t(624,337,"Illustration: PlainBTC",11,light,b=False,a="ra")
        return base,credits

    t(28,19,"ODNI  /  ONCD  /  NSA  /  CISA  /  NIST",14,ink)
    t(28,43,"US agencies urge faster migration",33,ink,width=584)
    rows=[
      ("DSA", "Immediate", True),
      ("Deprecated Diffie-Hellman groups","Immediate",True),
      ("Pairing-based cryptography","Immediate",True),
      ("Other prime-field elliptic curves","Quick transition",False),
    ]
    for i,(name,action,urgent) in enumerate(rows):
        y=99+i*53
        d.rounded_rectangle([28,y,612,y+45],radius=9,fill=cream)
        cx=54;cy=y+22
        col=ink if urgent else teal
        d.ellipse([cx-12,cy-12,cx+12,cy+12],fill=col)
        t(cx,cy,"!" if urgent else ">",15,cream,a="mm")
        t(78,cy,name,17.5,ink,a="lm",width=350)
        d.rounded_rectangle([447,y+8,601,y+37],radius=14,fill=col)
        t(524,cy,action,13,cream,a="mm",width=142)
    t(28,328,"Source: Joint statement published by NIST, Dec. 30, 2026",11,ink,b=False)
    t(612,328,"PLAINBTC.COM",11,ink,a="ra")
    return base,credits




def _dec31_canvas(top, bottom=None):
    base=gradient_bg(top=top,bottom=bottom or top);d=Draw(base)
    def t(x,y,s,size,c,b=True,a=None,width=None):
        while width and d.textlength(s,font=font(FONT_B if b else FONT_R,size))>width and size>7:size-=.5
        d.text((x,y),s,font=font(FONT_B if b else FONT_R,size),fill=c,anchor=a)
    return base,d,t

def thumb_etf_annual_dec31():
    """Olive and cream annual ledger preview; separate pink three-day flow thumbnail."""
    data=json.loads((ROOT/"tools/data/farside-btc-etf-dec31-2026.json").read_text())
    credits={"kind":"chart","sources":[{"title":"Farside Investors Bitcoin ETF flow data","license":"Facts cited","url":"https://farside.co.uk/bitcoin-etf-flow-all-data/"}],"note":"Chart by PlainBTC from Farside Investors data through Dec. 30, 2026."}
    if S==1.0:
        bg=(244,190,190);ink=(83,35,48);white=(255,244,235);green=(37,110,88);red=(166,47,65)
        base,d,t=_dec31_canvas(bg)
        for x in range(0,640,32):
            d.line([(x,0),(x,360)],fill=(238,178,180),width=1)
        d.rectangle([65,30,575,330],fill=white)
        t(549,48,"US$ million",14,ink,b=False,a="ra")
        vals=[("Dec 28",147.8),("Dec 29",-12.7),("Dec 30",53.2)]
        zero=211;scale=0.85
        for i,(lab,v) in enumerate(vals):
            cx=155+i*165;y=zero-v*scale
            d.rectangle([cx-43,min(y,zero),cx+43,max(y,zero)],fill=green if v>0 else red)
            text=("%+.1f"%v)
            if v>0:t(cx,y-8,text,23,green,a="ms")
            else:t(cx,y+8,text,23,red,a="mt")
            t(cx,276,lab,17,ink,a="mm")
        d.line([(91,zero),(549,zero)],fill=ink,width=2)
        t(320,310,"Farside Investors, 2026",12,ink,b=False,a="mm")
        return base,credits

    olive=(63,77,39);cream=(248,244,218);ink=(45,52,30);green=(111,137,66);red=(190,78,58)
    base,d,t=_dec31_canvas(olive)
    d.rectangle([18,18,622,342],fill=cream)
    t(40,33,"US SPOT BITCOIN ETFS",13,ink)
    t(40,52,"Annual net flows",32,ink)
    t(600,65,"Inflows slowed, then reversed",16,ink,b=False,a="rm",width=270)
    zero=255
    scale=132/35.2459
    for i,(yr,v) in enumerate(sorted(data["annual"].items())):
        cx=135+i*185
        h=abs(v)/1000*scale
        if v>0:
            d.rectangle([cx-48,zero-h,cx+48,zero],fill=green)
            t(cx,zero-h-6,"+$%.2f billion"%(v/1000),18,ink,a="ms")
        else:
            d.rectangle([cx-48,zero,cx+48,zero+h],fill=red)
            t(cx,zero+h+5,"-$%.2f billion"%(abs(v)/1000),18,red,a="mt")
        if v>0:t(cx,zero+9,yr,17,ink,a="mt")
    d.line([(45,zero),(595,zero)],fill=ink,width=1)
    t(505,zero-12,"2026",17,ink,a="ms")
    t(40,315,"Source: Farside Investors, through Dec. 30, 2026",11,ink,b=False)
    t(600,315,"PLAINBTC.COM",11,ink,a="ra")
    return base,credits


def thumb_cryptocom_dec31():
    """Terracotta email and database illustration preview; separate lavender database thumbnail."""
    credits={"kind":"diagram","sources":[{"title":"Crypto.com notice on X","license":"Facts cited","url":"https://x.com/cryptocom/status/2138505495875063824"},{"title":"ScyllaDB security incident letter","license":"Facts cited","url":"https://www.scylladb.com/2026/12/19/scylla-cloud-security-incident/"}],"note":"Editorial illustration by PlainBTC."}
    def db(d,cx,y,w,h,fill,edge):
        eh=w*.30
        d.rectangle([cx-w/2,y,cx+w/2,y+h],fill=fill)
        d.ellipse([cx-w/2,y+h-eh/2,cx+w/2,y+h+eh/2],fill=fill,outline=edge,width=2)
        d.rectangle([cx-w/2+2,y,cx+w/2-2,y+h],fill=fill)
        d.line([(cx-w/2,y),(cx-w/2,y+h)],fill=edge,width=2)
        d.line([(cx+w/2,y),(cx+w/2,y+h)],fill=edge,width=2)
        for k in (1/3,2/3,1):
            yy=y+h*k
            d.arc([cx-w/2,yy-eh/2,cx+w/2,yy+eh/2],0,180,fill=edge,width=2)
        d.ellipse([cx-w/2,y-eh/2,cx+w/2,y+eh/2],fill=fill,outline=edge,width=2)

    if S==1.0:
        bg=(91,72,139);light=(249,243,255);lil=(177,157,218);peach=(255,190,145)
        base,d,t=_dec31_canvas(bg)
        for r in [225,175,125]:
            d.ellipse([320-r,175-r,320+r,175+r],outline=(111,91,158),width=2)
        db(d,320,90,190,155,lil,light)
        d.polygon([(325,102),(300,157),(329,157),(307,226),(363,143),(333,143),(352,103)],fill=peach)
        for j,yy in enumerate([92,163,234]):
            d.rounded_rectangle([70,yy,205,yy+43],radius=8,fill=light)
            d.line([(88,yy+15),(180,yy+15)],fill=bg,width=4)
            d.line([(88,yy+28),(150,yy+28)],fill=lil,width=4)
        d.rounded_rectangle([447,112,570,241],radius=15,fill=light)
        d.rounded_rectangle([483,164,535,211],radius=6,fill=bg)
        d.arc([491,139,527,183],180,360,fill=bg,width=6)
        d.line([(491,161),(491,166)],fill=bg,width=6)
        d.line([(527,161),(527,166)],fill=bg,width=6)
        t(620,337,"Illustration: PlainBTC",11,light,b=False,a="ra")
        return base,credits

    bg=(181,83,61);ink=(83,43,37);paper=(255,246,231);line=(221,193,172);green=(53,111,91)
    base,d,t=_dec31_canvas(bg)
    for i in range(-3,12):
        d.line([(i*70,360),(i*70+360,0)],fill=(190,94,70),width=18)
    d.rounded_rectangle([28,30,340,309],radius=5,fill=paper)
    t(49,49,"CRYPTO.COM",14,bg)
    d.line([(49,76),(319,76)],fill=line,width=1)
    t(49,93,"Customer data",29,ink,width=270)
    t(49,128,"warning",29,ink,width=270)
    d.rounded_rectangle([49,179,319,235],radius=5,fill=(247,225,211))
    t(61,188,"Transaction data",17,ink)
    t(61,212,"May have been affected",14,ink,b=False)
    t(49,257,"Funds: never at risk,",16,green)
    t(49,279,"according to Crypto.com",14,green,b=False)

    d.rounded_rectangle([375,62,607,286],radius=10,fill=(255,228,207))
    d.rectangle([395,170,588,267],fill=(151,65,49))
    d.polygon([(395,170),(491,112),(588,170)],fill=(129,53,43))
    d.polygon([(395,170),(491,224),(588,170),(588,267),(395,267)],fill=(240,204,178))
    d.line([(395,267),(470,211)],fill=(151,65,49),width=2)
    d.line([(588,267),(513,211)],fill=(151,65,49),width=2)
    d.line([(395,170),(491,224),(588,170)],fill=(151,65,49),width=2)
    d.rounded_rectangle([414,42,611,139],radius=8,fill=paper)
    db(d,453,67,43,46,(211,163,139),ink)
    t(488,65,"ScyllaDB",22,ink,width=112)
    t(488,96,"Dec 16 to 19",14,ink,b=False,width=112)
    t(28,328,"Sources: Crypto.com, ScyllaDB, Blockrora. Dec. 31, 2026",11,paper,b=False)
    t(612,328,"PLAINBTC.COM",11,paper,a="ra")
    return base,credits



def thumb_privacy_drake_dec31():
    """Lime privacy-pool warning preview; separate turquoise outflow thumbnail."""
    credits={"kind":"diagram","sources":[
      {"title":"Justin Drake on X","license":"Facts cited","url":"https://x.com/drakefjustin/status/2138571461627420929"},
      {"title":"crypto.news report on privacy pools","license":"Facts cited","url":"https://crypto.news/ethereum-privacy-pools-500m-cryptographic-risk/"}],
      "note":"Editorial illustration by PlainBTC."}
    white=(255,253,239)
    if S==1.0:
        bg=(19,116,111);light=(218,247,231);gold=(255,220,92);ink=(14,67,65)
        base,d,t=_dec31_canvas(bg)
        t(320,38,"Privacy pool withdrawals",32,white,a="mm")
        d.ellipse([45,265,335,316],fill=(12,87,85))
        d.polygon([(45,155),(335,155),(313,287),(67,287)],fill=light)
        d.ellipse([45,122,335,188],fill=white)
        d.ellipse([65,132,315,178],fill=(42,145,137))
        t(190,236,"BN254",39,ink,a="mm")
        for x,y in [(283,91),(358,85),(433,107)]:
            d.ellipse([x,y,x+49,y+49],fill=gold,outline=white,width=2)
            t(x+24.5,y+25,"$",25,ink,a="mm")
        d.rounded_rectangle([391,190,595,304],radius=18,fill=white)
        d.rounded_rectangle([515,222,606,273],radius=9,fill=gold)
        d.ellipse([534,241,548,255],fill=ink)
        t(620,337,"Illustration: PlainBTC",11,light,b=False,a="ra")
        return base,credits

    bg=(211,232,105);ink=(47,37,70);pur=(94,62,143);pink=(244,153,139)
    base,d,t=_dec31_canvas(bg)
    for x in range(15,640,30):
        for y in range(15,360,30):
            d.ellipse([x-1.5,y-1.5,x+1.5,y+1.5],fill=(190,213,86))
    t(36,34,"PRIVACY PROTOCOLS",14,ink)
    t(34,76,"~$500M",55,ink,width=305)
    t(38,158,"could be at risk,",29,ink)
    t(38,195,"researcher warns",29,ink)
    t(38,251,"Personal assessment",17,pur)
    t(38,274,"No public proof provided",17,pur,b=False)

    # Shield with a visible crack, representing the researcher's concern.
    d.polygon([(474,39),(590,82),(580,207),(548,263),(474,312),(400,263),(368,207),(358,82)],fill=pur)
    d.polygon([(474,61),(568,95),(559,200),(532,247),(474,288),(416,247),(389,200),(380,95)],fill=white)
    d.arc([435,99,513,181],180,360,fill=ink,width=13)
    d.line([(441,140),(441,165)],fill=ink,width=13)
    d.line([(507,140),(507,165)],fill=ink,width=13)
    d.rounded_rectangle([420,158,528,237],radius=12,fill=pur)
    d.ellipse([465,181,483,199],fill=bg)
    d.polygon([(470,194),(478,194),(482,218),(466,218)],fill=bg)
    d.line([(565,69),(536,112),(558,137),(529,158)],fill=ink,width=6)
    d.rounded_rectangle([417,267,531,307],radius=20,fill=pink,outline=ink,width=2)
    t(474,287,"BN254",21,ink,a="mm")
    t(36,329,"Source: Justin Drake, Dec. 31, 2026",11,ink,b=False)
    t(604,329,"PLAINBTC.COM",11,ink,a="ra")
    return base,credits


def thumb_iran_seizure_dec31():
    """Ice-blue courthouse and frozen stablecoin preview; separate peach distribution thumbnail."""
    credits={"kind":"diagram","sources":[
      {"title":"US Central Command statement, Dec. 31, 2026","license":"Facts cited","url":"https://www.centcom.mil/MEDIA/PUBLIC-RELEASES/Article/4687921/centcom-interagency-partners-seize-475-million-in-iranian-cryptocurrency-for-te/"},
      {"title":"Tether freeze announcement","license":"Facts cited","url":"https://tether.io/news/tether-supports-freeze-of-more-than-344-million-in-usdt-in-coordination-with-ofac-and-u-s-law-enforcement/"}],
      "note":"Editorial illustration by PlainBTC."}
    white=(255,255,250)
    if S==1.0:
        bg=(255,211,139);ink=(95,44,38);red=(181,73,58);green=(40,116,99)
        base,d,t=_dec31_canvas(bg)
        d.ellipse([39,93,243,297],fill=green,outline=white,width=6)
        d.ellipse([55,109,227,281],outline=(183,226,199),width=3)
        t(141,173,"USDT",46,white,a="mm")
        t(141,220,"Stablecoin",20,white,b=False,a="mm")
        for j,y in enumerate([91,180,269]):
            d.line([(235,195),(303,195),(303,y),(358,y)],fill=ink,width=4)
            d.polygon([(357,y-9),(373,y),(357,y+9)],fill=ink)
            cx=421
            d.ellipse([cx-21,y-34,cx+21,y+8],fill=red if j!=1 else ink)
            d.pieslice([cx-38,y+2,cx+38,y+75],180,360,fill=red if j!=1 else ink)
            d.rounded_rectangle([475,y-23,599,y+24],radius=10,fill=white)
            d.line([(492,y-7),(580,y-7)],fill=(218,177,128),width=5)
            d.line([(492,y+8),(552,y+8)],fill=(218,177,128),width=5)
        t(620,337,"Illustration: PlainBTC",11,ink,b=False,a="ra")
        return base,credits

    bg=(190,228,240);ink=(35,65,91);mid=(66,119,149);ice=(232,248,252);gold=(239,177,66)
    base,d,t=_dec31_canvas(bg)
    d.ellipse([330,-60,720,390],fill=(164,211,229))
    # Courthouse
    d.polygon([(30,116),(171,43),(312,116)],fill=ink)
    d.polygon([(64,108),(171,57),(278,108)],fill=ice)
    d.rectangle([35,119,307,137],fill=ink)
    for x in [52,112,172,232,277]:
        d.rectangle([x,145,x+20,267],fill=white)
        d.rectangle([x-6,139,x+26,147],fill=mid)
        d.rectangle([x-6,265,x+26,273],fill=mid)
    d.rectangle([35,275,307,287],fill=ink)
    d.rectangle([23,290,319,303],fill=mid)

    # Frozen stablecoin token overlapping the courthouse.
    cx,cy,rr=235,224,78
    d.rounded_rectangle([cx-91,cy-91,cx+91,cy+91],radius=22,fill=(226,246,250),outline=white,width=4)
    d.ellipse([cx-rr+14,cy-rr+14,cx+rr-14,cy+rr-14],fill=(30,129,119),outline=white,width=3)
    t(cx,cy-8,"USDT",29,white,a="mm")
    t(cx,cy+25,"Frozen",17,white,b=False,a="mm")

    t(355,53,"US SEIZURE IN 2026",14,ink)
    t(357,78,"Nearly",24,ink,b=False)
    t(353,107,"$475M",62,ink,width=255)
    t(357,181,"Crypto linked to Iran",22,ink,b=False,width=248)
    d.rounded_rectangle([355,241,611,306],radius=12,fill=white)
    t(371,251,"1,300+ Americans",23,ink,width=225)
    t(371,281,"receiving compensation",15,ink,b=False,width=225)
    t(30,329,"Source: US Central Command, Dec. 31, 2026",11,ink,b=False)
    t(610,329,"PLAINBTC.COM",11,ink,a="ra")
    return base,credits


def thumb_btc_reversal_evening_dec31():
    """Burgundy year-end Bitcoin candlestick preview; separate apricot market dashboard thumbnail."""
    from make_evening_figures_dec31 import load_btc
    credits={"kind":"chart","sources":[
      {"title":"Coinbase Exchange Bitcoin hourly price data","license":"Facts cited","url":"https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=3600&start=2026-12-31T00:00:00Z&end=2026-12-31T22:00:00Z"},
      {"title":"Associated Press market close report","license":"Facts cited","url":"https://triblive.com/news/wire-stories/markets-slide-oil-prices-soar-and-treasury-yields-tick-higher-to-close-out-a-turbulent-2026/"}],
      "note":"Chart and illustration by PlainBTC."}
    white=(255,246,226)
    if S==1.0:
        bg=(255,190,105);ink=(100,40,43);dark=(133,48,67);copper=(184,91,55)
        base,d,t=_dec31_canvas(bg)
        # Oil barrel
        d.rounded_rectangle([53,72,244,286],radius=22,fill=dark)
        for yy in [96,171,257]:
            d.rectangle([46,yy,251,yy+14],fill=ink)
        d.ellipse([53,55,244,89],fill=(192,91,85),outline=ink,width=3)
        d.polygon([(149,192),(129,222),(128,234),(138,246),(160,246),(171,234),(170,222)],fill=bg)
        d.ellipse([128,216,171,249],fill=bg)
        t(149,128,"OIL",34,white,a="mm")
        # Copper bars
        for x,yy in [(285,225),(397,225),(341,174)]:
            d.polygon([(x+15,yy),(x+91,yy),(x+108,yy+45),(x,yy+45)],fill=copper,outline=ink)
            d.line([(x+15,yy+8),(x+91,yy+8)],fill=(231,151,103),width=4)
        t(448,99,"5.21%",61,ink,a="mm")
        t(448,141,"10 year Treasury yield",18,ink,b=False,a="mm",width=265)
        t(320,323,"Data: Associated Press, Dec. 31, 2026",12,ink,b=False,a="mm")
        return base,credits

    bg=(119,35,64);ink=(119,35,64);light=(255,238,211);gold=(255,199,107);pink=(255,151,151)
    base,d,t=_dec31_canvas(bg)
    # Year-end calendar
    d.rounded_rectangle([29,50,211,275],radius=12,fill=light)
    d.rounded_rectangle([29,50,211,119],radius=12,fill=gold)
    d.rectangle([29,100,211,119],fill=gold)
    t(120,88,"DEC 2026",25,ink,a="mm",width=165)
    for x in [66,174]:
        d.rounded_rectangle([x-5,38,x+5,66],radius=5,fill=(66,25,46))
    t(120,183,"31",104,ink,a="mm")
    t(120,251,"BITCOIN",18,ink,a="mm")
    t(120,301,"High $51,657",18,white,a="mm",width=190)

    rows=load_btc();x0,x1=244,610
    def y(v):return 278-(v-48500)/4000*202
    t(244,30,"BTC/USD",14,gold)
    for val in [49000,50000,51000,52000]:
        yy=y(val)
        if val==50000:
            for xx in range(x0,x1,16):
                d.line([(xx,yy),(min(xx+9,x1),yy)],fill=gold,width=2)
        else:
            d.line([(x0,yy),(x1,yy)],fill=(143,54,83),width=1)
    step=(x1-x0)/len(rows)
    for i,r in enumerate(rows):
        _,lo,hi,op,cl,_=r
        cx=x0+step*(i+.5);c=(177,233,196) if cl>=op else pink
        d.line([(cx,y(hi)),(cx,y(lo))],fill=c,width=2)
        a,b=sorted([y(op),y(cl)])
        d.rectangle([cx-5,a,cx+5,max(b,a+1)],fill=c)
    d.rounded_rectangle([255,y(50000)+12,365,y(50000)+37],radius=5,fill=gold)
    t(310,y(50000)+25,"$50,000",15,ink,a="mm")
    t(244,300,"00:00",12,white,b=False)
    t(610,300,"23:00 UTC",12,white,b=False,a="ra")
    t(29,327,"Source: Coinbase Exchange",11,light,b=False)
    t(610,327,"PLAINBTC.COM",11,light,a="ra")
    return base,credits


def thumb_vc_evening_dec31():
    """Cobalt venture funding vault preview; separate pink prediction market thumbnail."""
    credits={"kind":"diagram","sources":[
      {"title":"The Block: Crypto VC funding fell 40% in 2026","license":"Facts cited","url":"https://www.theblock.co/news/deals/2026-12-31-crypto-vc-funding-fell-40-in-2026-with-fewer-but-larger-deals-458118"}],
      "note":"Diagram by PlainBTC from The Block data."}
    white=(255,252,239)
    if S==1.0:
        bg=(246,181,211);ink=(83,32,102);pur=(132,65,157);gold=(255,232,145)
        base,d,t=_dec31_canvas(bg)
        # Prediction market board
        d.rounded_rectangle([38,40,602,316],radius=22,fill=ink)
        t(65,62,"PREDICTION MARKETS",18,gold)
        t(62,101,"27%",100,white)
        t(350,126,"of crypto venture",22,white,width=225)
        t(350,159,"funding through",22,white,width=225)
        t(350,192,"Nov. 30, 2026",22,white,width=225)
        d.rounded_rectangle([65,241,575,264],radius=11,fill=(137,92,151))
        d.rounded_rectangle([65,241,65+510*.27,264],radius=11,fill=gold)
        t(65,283,"Data: The Block",13,white,b=False)
        t(575,283,"PLAINBTC.COM",12,white,a="ra")
        return base,credits

    bg=(41,91,177);ink=(29,54,119);sky=(220,235,255);sun=(255,218,88);green=(132,225,190)
    base,d,t=_dec31_canvas(bg)
    for cx in range(20,640,40):
        d.line([(cx,0),(cx,360)],fill=(48,99,185),width=1)
    t(32,29,"CRYPTO VENTURE FUNDING",16,white)
    # Two stacks of funding blocks, proportional in height.
    bottom=287
    for cx,yr,h1,label,col in [(105,"2025",180,"About $20B",sky),(265,"2026",108,"Over $12B",sun)]:
        n=round(h1/20)
        for j in range(n):
            yy=bottom-(j+1)*h1/n
            d.rounded_rectangle([cx-65,yy+2,cx+65,yy+h1/n-1],radius=5,fill=col)
        t(cx,bottom-h1-20,label,23,white,a="mm",width=155)
        t(cx,bottom+18,yr,20,white,a="mm")
    d.ellipse([366,68,609,286],fill=sun)
    t(487,139,"40%",91,ink,a="mm",width=210)
    t(487,200,"decline",32,ink,a="mm")
    t(487,234,"approximately",15,ink,b=False,a="mm")
    t(32,327,"Source: The Block, Dec. 31, 2026",11,white,b=False)
    t(610,327,"PLAINBTC.COM",11,white,a="ra")
    return base,credits

def thumb_relay_jan1():
    """Coral paused bridge preview; separate mint wallet approval thumbnail."""
    credits={"kind":"diagram","sources":[
      {"title":"Relay Status: Relay service paused across all supported chains","license":"Facts cited","url":"https://status.relay.link/incidents/01MB841C0G61KF82DE936YAMB6"},
      {"title":"Cointelegraph: Relay halts services amid suspected exploit","license":"Facts cited","url":"https://cointelegraph.com/news/relay-protocol-halts-services-zachxbt-11m-exploit"}],
      "note":"Illustration by PlainBTC."}
    cream=(255,246,222)
    if S==1.0:
        bg=(207,239,222);ink=(24,76,70);dark=(24,76,70);yel=(249,201,83);pink=(237,113,91)
        base,d,t=_dec31_canvas(bg)
        for i in range(6):
            d.ellipse([440+i*9,-100+i*9,760-i*9,220-i*9],outline=(190,229,210),width=2)
        # Wallet
        d.rounded_rectangle([55,90,330,270],radius=25,fill=dark)
        d.rounded_rectangle([76,57,302,155],radius=15,fill=yel)
        d.rounded_rectangle([55,111,330,270],radius=22,fill=(36,105,94))
        d.rounded_rectangle([245,157,350,220],radius=13,fill=cream)
        d.ellipse([267,180,285,198],fill=dark)
        t(75,143,"WALLET",23,cream)
        t(75,231,"PERMISSIONS",23,cream,width=235)
        # Two speech cards
        d.rounded_rectangle([375,57,605,166],radius=16,fill=cream)
        t(394,72,"RELAY",15,ink)
        t(394,101,"No action",27,ink,width=195)
        t(394,133,"needed",20,ink,b=False)
        d.rounded_rectangle([375,182,605,291],radius=16,fill=pink)
        t(394,197,"BINANCE WALLET",15,(64,31,28),width=195)
        t(394,226,"Revoke",29,(64,31,28),width=195)
        t(394,259,"as a precaution",17,(64,31,28),b=False,width=195)
        t(30,325,"Sources: Relay Status, TokenPost",11,ink,b=False)
        t(610,325,"PLAINBTC.COM",11,ink,a="ra")
        return base,credits

    bg=(241,119,91);ink=(72,30,38);dark=(87,38,48);sun=(255,218,143);teal=(31,94,91)
    base,d,t=_dec31_canvas(bg)
    d.ellipse([425,-65,710,220],fill=(247,143,111))
    d.ellipse([465,-25,670,180],fill=(250,165,130))
    t(32,27,"RELAY  /  JAN. 1, 2027",16,ink)
    t(30,57,"$10.9 million",66,cream)
    t(33,139,"Estimated loss in a suspected exploit",21,ink,b=False)
    # Suspended bridge with a gap
    for x in (65,500):
        d.rectangle([x,180,x+22,290],fill=dark)
        d.rectangle([x-9,175,x+31,187],fill=dark)
    for side in (0,1):
        if side==0:
            d.line([(0,224),(76,183),(150,225),(270,240)],fill=dark,width=4)
            d.polygon([(0,243),(273,243),(289,257),(273,265),(0,265)],fill=dark)
            for x in range(100,265,32):
                yy=225+(x-100)/164*14 if x>150 else 183+(x-76)/74*42
                d.line([(x,min(yy,240)),(x,243)],fill=dark,width=3)
        else:
            d.line([(640,224),(511,183),(440,225),(367,240)],fill=dark,width=4)
            d.polygon([(367,243),(640,243),(640,265),(367,265),(352,253)],fill=dark)
            for x in range(388,500,32):
                yy=240-(x-367)/144*57
                d.line([(x,min(yy,240)),(x,243)],fill=dark,width=3)
    d.ellipse([282,187,358,263],fill=sun,outline=dark,width=3)
    d.rounded_rectangle([305,207,315,243],radius=2,fill=dark)
    d.rounded_rectangle([326,207,336,243],radius=2,fill=dark)
    d.rectangle([0,288,640,360],fill=dark)
    t(32,296,"ALL SUPPORTED CHAINS PAUSED",15,cream)
    t(32,321,"Sources: Cointelegraph, Relay Status",11,sun,b=False)
    t(610,321,"PLAINBTC.COM",11,cream,a="ra")
    return base,credits


def thumb_bithumb_jan1():
    """Mustard case file preview; separate teal liquidation donut thumbnail."""
    credits={"kind":"diagram","sources":[
      {"title":"Hankook Ilbo: Police investigate Bithumb crypto lending service","license":"Facts cited","url":"https://www.hankookilbo.com/news/article/A2027010110210002351"},
      {"title":"Seoul Shinmun: Police investigate Bithumb over alleged illegal crypto lending","license":"Facts cited","url":"https://www.seoul.co.kr/news/society/accident/2027/01/01/20270101500031"},
      {"title":"GNcrypto: South Korean Police Investigate Bithumb Over Crypto Lending","license":"Facts cited","url":"https://www.gncrypto.news/news/south-korean-police-investigate-bithumb-over-crypto-lending/"}],
      "note":"Illustration and chart by PlainBTC."}
    if S==1.0:
        bg=(31,106,111);cream=(255,247,224);pink=(255,181,144);orange=(244,120,82)
        base,d,t=_dec31_canvas(bg)
        d.ellipse([40,57,278,295],fill=cream)
        d.pieslice([40,57,278,295],start=-90,end=-90+360*9709/21301,fill=orange)
        d.ellipse([91,108,227,244],fill=bg)
        t(159,163,"45.6%",34,cream,a="mm")
        t(159,195,"age 30",14,cream,b=False,a="mm")
        t(159,212,"or younger",14,cream,b=False,a="mm")
        t(310,64,"BITHUMB LENDING",16,pink)
        t(308,99,"21,301",62,cream,width=300)
        t(311,177,"forced liquidations",24,cream,width=295)
        t(311,212,"through September 2025",18,cream,b=False,width=295)
        d.rectangle([312,260,326,274],fill=orange)
        t(335,258,"9,709 cases: age 30 or younger",14,cream,b=False,width=275)
        t(30,327,"Data: GNcrypto",11,cream,b=False)
        t(610,327,"PLAINBTC.COM",11,cream,a="ra")
        return base,credits

    bg=(239,190,66);ink=(48,42,43);paper=(255,250,233);red=(184,61,47);brown=(125,85,35)
    base,d,t=_dec31_canvas(bg)
    for yy in range(12,315,22):
        for xx in range(12,640,22):
            d.ellipse([xx,yy,xx+2,yy+2],fill=(225,176,57))
    t(32,35,"SOUTH KOREA",16,ink)
    t(30,72,"Bithumb",57,ink)
    t(32,143,"Who controlled",26,ink)
    t(32,177,"the crypto loans?",26,ink)
    d.rounded_rectangle([32,232,265,296],radius=8,fill=ink)
    t(148,250,"500 million won",25,bg,a="mm",width=215)
    t(148,279,"original maximum loan",13,paper,b=False,a="mm")
    # Folder and documents
    d.rounded_rectangle([310,56,430,100],radius=8,fill=(112,75,40))
    d.rounded_rectangle([310,75,604,307],radius=9,fill=(112,75,40))
    d.polygon([(340,40),(565,51),(554,291),(329,280)],fill=paper)
    t(360,66,"LENDING",25,ink)
    d.line([(359,105),(537,113)],fill=ink,width=2)
    t(357,126,"Bithumb and Block2Real",19,ink,b=False,width=190)
    for i in range(4):
        d.line([(352,201+i*17),(435-i*7,205+i*17)],fill=(190,175,151),width=4)
    # Magnifying glass
    d.line([(533,241),(590,302)],fill=ink,width=18)
    d.ellipse([449,158,549,258],fill=ink)
    d.ellipse([459,168,539,248],fill=(255,229,165))
    t(499,207,"?",54,red,a="mm")
    t(32,319,"Sources: Seoul Shinmun, Hankook Ilbo, GNcrypto",11,ink,b=False,width=420)
    t(610,319,"PLAINBTC.COM",11,ink,a="ra")
    return base,credits



def thumb_nc_kiosk_jan1():
    """Lavender shopfront crypto kiosk preview; separate plum receipt thumbnail."""
    credits={"kind":"diagram","sources":[
      {"title":"North Carolina General Statutes: G.S. 53-457","license":"Facts cited","url":"https://www.ncleg.gov/EnactedLegislation/Statutes/HTML/BySection/Chapter_53/GS_53-457.html"},
      {"title":"WFAE: New NC law restricts cryptocurrency ATMs to cut down on scams","license":"Facts cited","url":"https://www.wfae.org/business/2026-12-28/new-nc-law-restricts-cryptocurrency-atms-to-cut-down-on-scams"}],
      "note":"Illustration by PlainBTC."}
    white=(255,250,242)
    if S==1.0:
        bg=(91,42,112);ink=(70,32,87);lime=(211,239,157);pink=(255,181,197)
        base,d,t=_dec31_canvas(bg)
        for i in range(5):
            d.ellipse([340-i*22,-120-i*22,760+i*22,300+i*22],outline=(108,55,129),width=2)
        # Receipt
        pts=[(62,35),(302,35),(302,292)]
        for i in range(12):
            pts.append((292-i*20,303 if i%2==0 else 292))
        pts.append((62,303))
        d.polygon(pts,fill=white)
        t(182,63,"KIOSK FEES",18,ink,a="mm")
        t(182,139,"12%",85,bg,a="mm")
        t(182,204,"maximum, including",17,ink,b=False,a="mm")
        t(182,227,"the spread",17,ink,b=False,a="mm")
        d.line([(88,263),(276,263)],fill=pink,width=3)
        # Timer
        d.rounded_rectangle([454,45,484,64],radius=4,fill=lime)
        d.ellipse([382,66,554,238],fill=lime)
        d.ellipse([395,79,541,225],fill=white)
        d.pieslice([405,89,531,215],start=-90,end=-10,fill=pink)
        d.line([(468,152),(468,105)],fill=ink,width=5)
        d.line([(468,152),(501,170)],fill=ink,width=5)
        d.ellipse([462,146,474,158],fill=ink)
        t(468,259,"48-hour hold",25,white,a="mm")
        t(468,288,"First week of use",16,lime,b=False,a="mm")
        t(30,328,"Sources: NC General Statutes, WFAE",11,white,b=False)
        t(610,328,"PLAINBTC.COM",11,white,a="ra")
        return base,credits

    bg=(229,216,250);ink=(65,31,91);plum=(103,49,126);lime=(206,235,143);pink=(244,139,161)
    base,d,t=_dec31_canvas(bg)
    d.rectangle([345,0,640,315],fill=(211,244,185))
    # Shop awning
    for i in range(6):
        x=345+i*50
        c=plum if i%2==0 else white
        d.rectangle([x,0,min(x+50,640),43],fill=c)
        d.pieslice([x,25,x+50,62],start=0,end=180,fill=c)
    d.rectangle([345,285,640,315],fill=(166,201,132))
    # Kiosk
    d.ellipse([391,286,574,302],fill=(133,170,108))
    d.rounded_rectangle([408,76,554,289],radius=13,fill=plum,outline=ink,width=3)
    d.rounded_rectangle([425,92,537,177],radius=6,fill=white)
    t(481,111,"Crypto ATM",16,ink,a="mm",width=102)
    d.polygon([(481,124),(498,131),(495,151),(481,164),(467,151),(464,131)],fill=(112,158,75))
    d.line([(473,143),(479,150),(490,136)],fill=white,width=3)
    d.rounded_rectangle([426,190,489,231],radius=5,fill=ink)
    for row in range(2):
        for col in range(3):
            x=432+col*18;y=195+row*17
            d.rounded_rectangle([x,y,x+12,y+11],radius=2,fill=(194,161,211))
    d.rounded_rectangle([501,190,537,231],radius=5,fill=pink)
    d.line([(509,201),(529,201)],fill=ink,width=3)
    d.rounded_rectangle([426,246,537,261],radius=4,fill=ink)
    d.rectangle([410,278,552,293],fill=ink)
    # Small warning sign beside kiosk
    d.ellipse([535,214,619,298],fill=pink,outline=white,width=4)
    t(577,245,"12%",23,ink,a="mm")
    t(577,271,"fee cap",12,ink,a="mm")
    t(30,31,"NORTH CAROLINA  /  JAN. 1, 2027",14,ink,width=300)
    t(28,79,"$2,000",82,ink,width=300)
    t(31,178,"daily limit for",29,ink,width=295)
    t(31,214,"new crypto ATM",29,ink,width=295)
    t(31,250,"customers",29,ink,width=295)
    d.rectangle([0,309,640,360],fill=ink)
    t(30,327,"Sources: NC General Statutes, WFAE",11,white,b=False,a="lm")
    t(610,327,"PLAINBTC.COM",11,white,a="rm")
    return base,credits


def thumb_carf_jan1():
    """Burgundy postal tax-data preview; separate turquoise calendar thumbnail."""
    credits={"kind":"diagram","sources":[
      {"title":"The Defiant via Crypto News: Crypto Tax Reporting Rules Take Effect in Hong Kong, Canada and Singapore","license":"Facts cited","url":"https://cryptonews.net/news/legal/33973454/"},
      {"title":"Canada Revenue Agency: What is the Crypto-Asset Reporting Framework","license":"Facts cited","url":"https://www.canada.ca/en/revenue-agency/programs/about-canada-revenue-agency-cra/compliance/crypto-asset-reporting-framework/what-is-crypto-asset-reporting-framework.html"}],
      "note":"Illustration by PlainBTC."}
    white=(255,248,235)
    if S==1.0:
        bg=(139,220,216);ink=(29,79,80);red=(130,39,68);yel=(255,235,164)
        base,d,t=_dec31_canvas(bg)
        for i,(yr,sub,c) in enumerate([("2027","Collect data",ink),("2028","First reports",red)]):
            x=45+i*320
            d.rounded_rectangle([x+7,57,x+237,291],radius=15,fill=(113,198,194))
            d.rounded_rectangle([x,49,x+230,283],radius=15,fill=white)
            d.rounded_rectangle([x,49,x+230,113],radius=15,fill=c)
            d.rectangle([x,90,x+230,113],fill=c)
            for k in (50,180):
                d.rounded_rectangle([x+k-5,34,x+k+5,70],radius=5,fill=ink)
            t(x+115,151,yr,54,c,a="mm")
            for row in range(2):
                for col in range(7):
                    xx=x+25+col*27;yy=190+row*19
                    d.rounded_rectangle([xx,yy,xx+17,yy+10],radius=2,fill=(231,222,208))
            t(x+115,253,sub,22,ink,a="mm")
        d.line([(289,166),(347,166)],fill=ink,width=5)
        d.polygon([(354,166),(337,153),(337,179)],fill=ink)
        t(30,328,"Source: The Defiant",11,ink,b=False)
        t(610,328,"PLAINBTC.COM",11,ink,a="ra")
        return base,credits

    bg=(119,35,66);cream=(255,242,218);gold=(255,207,123);pink=(239,151,159);dark=(83,24,49)
    base,d,t=_dec31_canvas(bg)
    # Airmail border
    for x in range(-20,660,40):
        d.polygon([(x,0),(x+20,0),(x+34,12),(x+14,12)],fill=gold)
    t(32,38,"CRYPTO TAX REPORTING",15,gold)
    t(30,70,"Data collection",34,cream,width=320)
    t(30,116,"starts in 2027",34,cream,width=320)
    for i,name in enumerate(["Hong Kong","Canada","Singapore"]):
        y=181+i*39
        d.ellipse([34,y+4,46,y+16],fill=gold)
        t(57,y-3,name,23,cream,b=False)
    # Government / tax office
    d.polygon([(493,48),(613,102),(373,102)],fill=gold)
    d.rectangle([377,105,609,115],fill=cream)
    for x in (397,455,513,571):
        d.rectangle([x,120,x+18,179],fill=cream)
    d.rectangle([373,181,613,193],fill=gold)
    # Flow arrows
    d.polygon([(485,207),(501,207),(493,196)],fill=pink)
    # Document and envelope
    d.rounded_rectangle([405,210,565,305],radius=5,fill=cream)
    t(485,229,"TAX DATA",17,bg,a="mm")
    for y in (246,259):
        d.line([(427,y),(542,y)],fill=pink,width=4)
    d.rounded_rectangle([371,239,607,309],radius=8,fill=gold)
    d.line([(373,243),(489,287),(605,243)],fill=dark,width=3)
    d.line([(374,305),(440,270)],fill=dark,width=2)
    d.line([(604,305),(538,270)],fill=dark,width=2)
    d.rectangle([0,309,640,360],fill=dark)
    t(30,327,"Sources: The Defiant, Canada Revenue Agency",11,cream,b=False,a="lm")
    t(610,327,"PLAINBTC.COM",11,cream,a="rm")
    return base,credits


def thumb_btc_jan1_evening():
    """Mint hot-air balloon descending preview; separate plum three-asset dial thumbnail."""
    credits={"kind":"chart","sources":[{"title":"Coinbase Exchange Bitcoin price data","license":"Facts cited","url":"https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=3600&start=2027-01-01T00:00:00Z&end=2027-01-01T23:59:00Z"}],"note":"Illustration by PlainBTC from Coinbase Exchange data for Jan. 1, 2027."}
    import math
    white=(255,250,235)
    if S==1.0:
        bg=(106,48,103);cream=(255,244,224);mint=(177,239,210);pink=(255,186,170)
        base,d,t=_dec31_canvas(bg)
        t(320,42,"Jan. 1, 2027",22,cream,a="mm")
        items=[("Bitcoin","4%",4.0,mint),("Ether","3.1%",3.1,pink),("Solana","1.9%",1.9,(255,224,139))]
        for i,(n,v,num,c) in enumerate(items):
            cx=112+i*208;cy=177
            d.ellipse([cx-88,cy-88,cx+88,cy+88],fill=(87,35,85))
            d.arc([cx-88,cy-88,cx+88,cy+88],start=90,end=90+num/4*359,fill=c,width=13)
            d.polygon([(cx-10,cy-45),(cx+10,cy-45),(cx+10,cy-29),(cx+21,cy-29),(cx,cy-10),(cx-21,cy-29),(cx-10,cy-29)],fill=c)
            t(cx,cy+23,v,40,c,a="mm",width=135)
            t(cx,293,n,25,cream,a="mm")
        t(30,337,"Source: Coinbase Exchange",11,cream,b=False,a="lm")
        t(610,337,"PLAINBTC.COM",11,cream,a="rm")
        return base,credits

    bg=(190,242,222);ink=(17,70,59);coral=(239,103,91);pink=(255,151,130);gold=(255,218,120);dark=(17,83,70);water=(43,139,119)
    base,d,t=_dec31_canvas(bg)
    # Sun and confetti
    d.ellipse([365,22,595,252],fill=(255,231,153))
    confetti=[(350,40,coral),(600,65,ink),(365,255,coral),(610,200,ink),(335,110,water),(590,28,coral),(420,25,ink),(600,270,coral),(320,90,water)]
    for i,(x,y,_c) in enumerate(confetti):
        if i%2:d.ellipse([x-4,y-4,x+4,y+4],fill=confetti[i][2])
        else:d.line([(x-5,y+4),(x+5,y-4)],fill=confetti[i][2],width=4)
    # Descending balloon
    cx=478
    d.line([(437,198),(461,266)],fill=ink,width=2)
    d.line([(519,198),(496,266)],fill=ink,width=2)
    d.ellipse([397,40,559,202],fill=coral)
    d.polygon([(409,155),(547,155),(506,223),(450,223)],fill=coral)
    d.ellipse([437,40,519,202],fill=white)
    d.polygon([(447,174),(509,174),(493,223),(463,223)],fill=white)
    d.ellipse([465,40,491,202],fill=gold)
    d.polygon([(470,175),(486,175),(483,223),(473,223)],fill=gold)
    d.line([(453,222),(503,222)],fill=ink,width=4)
    d.line([(463,224),(465,252)],fill=ink,width=2)
    d.line([(493,224),(491,252)],fill=ink,width=2)
    d.rounded_rectangle([457,250,499,278],radius=4,fill=ink)
    # Down arrow beside balloon
    d.line([(582,105),(582,177)],fill=ink,width=9)
    d.polygon([(565,171),(599,171),(582,195)],fill=ink)
    # Water waves
    d.rectangle([0,280,640,312],fill=water)
    for row,y in enumerate([282,297]):
        pts=[(x,y+4*math.sin(x/19+row)) for x in range(0,641,4)]
        d.line(pts,fill=(132,211,187) if row==0 else (29,115,99),width=3)
    t(32,40,"JAN. 1, 2027",16,ink)
    t(30,83,"Bitcoin",49,ink,width=320)
    t(30,143,"$46,974.85",48,ink,width=330)
    t(32,207,"Intraday low",25,ink,b=False)
    d.rounded_rectangle([32,239,165,269],radius=15,fill=ink)
    t(98,254,"Day: down 4%",15,white,a="mm",width=125)
    d.rectangle([0,309,640,360],fill=ink)
    t(30,327,"Source: Coinbase Exchange",11,white,b=False,a="lm")
    t(610,327,"PLAINBTC.COM",11,white,a="rm")
    return base,credits

def thumb_china_gambling_jan1():
    """Orange gambling payment checkpoint preview; separate blue dice and bank card thumbnail."""
    credits={"kind":"diagram","sources":[{"title":"Chinese government: Regulations on cross-border gambling","license":"Facts cited","url":"https://www.gov.cn/zhengce/content/202611/content_7087643.htm"}],"note":"Illustration by PlainBTC."}
    white=(255,248,232)
    def die(d,x,y,s,face,dot,pip=5):
        d.rounded_rectangle([x+5,y+6,x+s+5,y+s+6],radius=int(s*.14),fill=(80,45,65))
        d.rounded_rectangle([x,y,x+s,y+s],radius=int(s*.14),fill=face)
        positions={1:[(.5,.5)],5:[(.27,.27),(.73,.27),(.5,.5),(.27,.73),(.73,.73)],3:[(.27,.27),(.5,.5),(.73,.73)]}[pip]
        r=s*.075
        for px,py in positions:
            cx,cy=x+s*px,y+s*py
            d.ellipse([cx-r,cy-r,cx+r,cy+r],fill=dot)
    if S==1.0:
        bg=(151,211,239);ink=(35,65,99);pink=(231,91,123);white2=(255,249,235)
        base,d,t=_dec31_canvas(bg)
        for x in range(20,640,40):
            for y in range(20,320,40):
                d.ellipse([x-1,y-1,x+1,y+1],fill=(127,192,224))
        d.rounded_rectangle([65,65,390,265],radius=18,fill=(111,174,204))
        d.rounded_rectangle([55,53,380,253],radius=18,fill=ink)
        d.rounded_rectangle([80,83,125,116],radius=6,fill=(255,216,126))
        d.line([(80,99),(125,99)],fill=ink,width=1)
        t(350,86,"PAYMENT",15,white2,a="ra")
        d.rounded_rectangle([80,142,355,205],radius=10,fill=white2)
        t(217,173,"Under review",27,ink,a="mm",width=255)
        t(81,228,"Jan. 1, 2027",16,white2,a="lm")
        die(d,405,45,142,white2,(195,53,103),5)
        die(d,421,195,108,pink,white2,3)
        t(30,337,"Source: Chinese government",11,ink,b=False,a="lm")
        t(610,337,"PLAINBTC.COM",11,ink,a="rm")
        return base,credits

    bg=(255,177,105);ink=(99,36,70);red=(190,55,91);gold=(255,226,157);teal=(27,110,105)
    base,d,t=_dec31_canvas(bg)
    # Road
    d.polygon([(405,155),(525,155),(640,309),(330,309)],fill=(235,137,91))
    for y,h,w in [(174,24,5),(218,30,7),(270,30,9)]:
        cx=465+(y-155)*0.35
        d.polygon([(cx-w/2,y),(cx+w/2,y),(cx+w,y+h),(cx-w,y+h)],fill=white)
    # Guard booth
    d.rectangle([515,112,600,302],fill=white)
    d.polygon([(503,115),(557,73),(611,115)],fill=ink)
    d.rectangle([528,135,588,190],fill=teal)
    d.line([(558,135),(558,190)],fill=white,width=3)
    d.rectangle([538,213,580,302],fill=red)
    # Barrier
    d.rounded_rectangle([351,183,378,302],radius=5,fill=ink)
    d.rectangle([344,294,388,309],fill=ink)
    d.rounded_rectangle([348,166,526,191],radius=8,fill=white,outline=ink,width=2)
    for x in [375,425,475]:
        d.polygon([(x,168),(x+17,168),(x+31,189),(x+14,189)],fill=red)
    d.ellipse([353,168,376,191],fill=gold,outline=ink,width=2)
    # Chips and die
    for j in range(3):
        y=282-j*13
        d.ellipse([397,y,459,y+25],fill=red,outline=ink,width=2)
    d.ellipse([411,256,445,273],outline=gold,width=3)
    die(d,402,207,64,white,ink,5)
    die(d,457,244,52,gold,ink,3)
    t(32,40,"JAN. 1, 2027",16,ink)
    t(30,83,"China",51,ink,width=300)
    t(30,145,"Crypto transfers",34,ink,width=310)
    t(30,187,"monitored",34,ink,width=300)
    d.rounded_rectangle([32,245,280,278],radius=16,fill=ink)
    t(156,261,"Cross-border gambling rules",14,white,a="mm",width=230)
    d.rectangle([0,309,640,360],fill=ink)
    t(30,327,"Source: Chinese government",11,white,b=False,a="lm")
    t(610,327,"PLAINBTC.COM",11,white,a="rm")
    return base,credits

def thumb_alby_jan2():
    """Unplugged cloud wallet preview; separate teal power switch thumbnail."""
    credits={"kind":"diagram","sources":[{"title":"The Hacker News: Alby confirms Bitcoin theft from cloud wallets","license":"Facts cited","url":"https://thehackernews.com/2027/01/alby-confirms-bitcoin-theft-from-cloud.html"}],"note":"Illustration by PlainBTC."}
    def cloud(d,x,y,s,c):
        d.ellipse([x,y+35*s,x+100*s,y+125*s],fill=c)
        d.ellipse([x+50*s,y,x+165*s,y+120*s],fill=c)
        d.ellipse([x+125*s,y+30*s,x+220*s,y+125*s],fill=c)
        d.rounded_rectangle([x+25*s,y+70*s,x+195*s,y+125*s],radius=int(25*s),fill=c)
    white=(255,249,231)
    if S==1.0:
        bg=(35,111,113);dark=(23,78,83);cream=(255,240,204);red=(244,123,99);gold=(255,207,112)
        base,d,t=_dec31_canvas(bg)
        for r in [75,120,165,210]:
            d.ellipse([320-r,151-r,320+r,151+r],outline=(43,126,126),width=2)
        cloud(d,70,78,1.1,cream)
        d.rounded_rectangle([355,65,535,245],radius=30,fill=dark)
        d.rounded_rectangle([405,88,485,222],radius=40,fill=(18,57,62))
        d.ellipse([411,145,479,213],fill=red)
        d.line([(455,72),(455,50)],fill=gold,width=4)
        d.rounded_rectangle([190,255,450,303],radius=12,fill=gold)
        t(320,279,"Alby: service offline",25,dark,a="mm",width=245)
        t(30,337,"Source: The Hacker News",11,white,b=False,a="lm")
        t(610,337,"PLAINBTC.COM",11,white,a="rm")
        return base,credits

    bg=(255,214,119);ink=(111,46,51);red=(218,91,70);cream=(255,249,230);dark=(74,43,48)
    base,d,t=_dec31_canvas(bg)
    d.ellipse([345,25,625,305],fill=(255,230,163))
    cloud(d,350,55,1.2,cream)
    # Open wallet hanging below the cloud
    d.polygon([(420,185),(555,165),(565,207),(425,222)],fill=red)
    d.rounded_rectangle([405,183,555,275],radius=15,fill=ink)
    d.rounded_rectangle([507,213,568,246],radius=8,fill=red)
    d.ellipse([522,224,534,236],fill=cream)
    # Disconnected plug and cable
    d.line([(405,232),(363,232),(348,270),(365,292),(420,292)],fill=dark,width=6,joint="curve")
    d.rounded_rectangle([420,281,443,300],radius=4,fill=dark)
    d.line([(443,285),(455,285)],fill=dark,width=3)
    d.line([(443,296),(455,296)],fill=dark,width=3)
    d.rounded_rectangle([475,281,502,301],radius=4,fill=dark)
    d.line([(502,291),(590,291)],fill=dark,width=6)
    # Warning sign
    d.polygon([(575,183),(537,248),(613,248)],fill=red)
    t(575,224,"!",37,cream,a="mm")
    t(32,40,"JAN. 2, 2027",16,ink)
    t(30,83,"Alby",62,ink,width=300)
    t(30,160,"Cloud wallets",32,ink,width=305)
    t(30,199,"taken offline",32,ink,width=300)
    d.rounded_rectangle([32,249,279,280],radius=15,fill=ink)
    t(155,264,"Bitcoin theft confirmed",15,white,a="mm",width=230)
    d.rectangle([0,309,640,360],fill=ink)
    t(30,327,"Source: The Hacker News",11,white,b=False,a="lm")
    t(610,327,"PLAINBTC.COM",11,white,a="rm")
    return base,credits

def thumb_peckshield_jan2():
    """December calendar preview; separate lilac category donut thumbnail."""
    credits={"kind":"chart","sources":[{"title":"Crypto Briefing: PeckShield tallies 86 crypto hacks in December","license":"Facts cited","url":"https://cryptobriefing.com/peckshield-86-crypto-hacks-december-coinbase/"},{"title":"Cointelegraph: December crypto hack losses fall","license":"Facts cited","url":"https://cointelegraph.com/news/december-crypto-hack-losses-fall-25-to-206m-peckshield-says"}],"note":"Illustration by PlainBTC."}
    white=(255,248,234)
    if S==1.0:
        bg=(220,205,244);ink=(65,40,103);pur=(117,73,166);orange=(234,139,77);cream=(255,248,234)
        base,d,t=_dec31_canvas(bg)
        t(30,25,"December 2026 hack losses",27,ink,width=580)
        d.ellipse([42,78,282,318],fill=(239,230,218))
        d.pieslice([42,78,282,318],start=-90,end=-90+360*.665,fill=pur)
        end=-90+360*.665
        d.pieslice([42,78,282,318],start=end,end=end+360*.17,fill=orange)
        d.ellipse([94,130,230,266],fill=bg)
        t(162,188,"$206.1M",31,ink,a="mm",width=126)
        t(162,216,"total",16,ink,b=False,a="mm")
        for i,(c,n,v) in enumerate([
          (pur,"Institutions and exchanges","66.5%"),
          (orange,"Bridges","17%"),
          ((239,230,218),"Rest of the total","Other types")]):
            y=91+i*73
            d.rounded_rectangle([313,y+4,331,y+22],radius=4,fill=c)
            t(343,y,n,18,ink,b=False,width=270)
            t(343,y+25,v,27,ink,width=260)
        t(30,337,"Sources: PeckShield via Crypto Briefing",11,ink,b=False,a="lm")
        t(610,337,"PLAINBTC.COM",11,ink,a="rm")
        return base,credits

    bg=(139,53,57);ink=(83,37,55);cream=(255,244,218);orange=(248,177,99);red=(207,85,69)
    base,d,t=_dec31_canvas(bg)
    for i in range(-360,700,36):
        d.line([(i,0),(i+360,360)],fill=(151,59,62),width=12)
    d.rounded_rectangle([354,48,608,298],radius=14,fill=ink)
    d.rounded_rectangle([344,38,598,288],radius=14,fill=cream)
    d.rounded_rectangle([344,38,598,99],radius=14,fill=orange)
    d.rectangle([344,78,598,99],fill=orange)
    t(471,70,"DECEMBER 2026",21,ink,a="mm",width=220)
    for x in [382,552]:
        d.rounded_rectangle([x,27,x+12,51],radius=5,fill=ink)
    for i in range(31):
        col=i%7;row=i//7
        x=365+col*31;y=116+row*32
        d.rounded_rectangle([x,y,x+22,y+22],radius=4,fill=red if i==24 else (238,218,190))
        t(x+11,y+11,str(i+1),10,cream if i==24 else ink,b=i==24,a="mm")
    t(32,40,"PECKSHIELD REPORT",16,cream)
    t(30,78,"86",80,orange,width=125)
    t(165,99,"crypto",30,cream,width=160)
    t(165,135,"hacks",30,cream,width=160)
    t(32,185,"$206.1M in losses",32,cream,width=300)
    d.rounded_rectangle([32,245,290,277],radius=15,fill=cream)
    t(161,261,"Losses down 25% from November",14,ink,a="mm",width=245)
    d.rectangle([0,309,640,360],fill=ink)
    t(30,327,"Source: PeckShield via Cointelegraph",11,white,b=False,a="lm")
    t(610,327,"PLAINBTC.COM",11,white,a="rm")
    return base,credits


BUILDERS = {
    "alby-confirms-bitcoin-theft-cloud-wallets-shutdown-jan-2027": thumb_alby_jan2,
    "peckshield-december-2026-crypto-hacks-206-million-86-incidents": thumb_peckshield_jan2,
    "bitcoin-falls-below-48000-briefly-under-47000-jan-1-2027": thumb_btc_jan1_evening,
    "china-cross-border-gambling-rules-crypto-transfers-jan-2027": thumb_china_gambling_jan1,
    "north-carolina-crypto-atm-limits-refunds-scam-warnings-jan-2027": thumb_nc_kiosk_jan1,
    "hong-kong-canada-singapore-start-crypto-tax-reporting-carf-jan-2027": thumb_carf_jan1,
    "relay-pauses-cross-chain-transfers-10-9-million-exploit-jan-2027": thumb_relay_jan1,
    "bithumb-police-investigation-unregistered-crypto-lending-jan-2027": thumb_bithumb_jan1,
    "bitcoin-falls-below-50000-bond-yields-copper-tariffs-dec-31-2026": thumb_btc_reversal_evening_dec31,
    "crypto-venture-funding-falls-40-percent-2026-prediction-markets-dec-2026": thumb_vc_evening_dec31,
    "justin-drake-urges-privacy-protocol-withdrawals-500-million-bn254-risk-dec-31-2026": thumb_privacy_drake_dec31,
    "us-seizes-nearly-475-million-iranian-crypto-compensation-victims-dec-31-2026": thumb_iran_seizure_dec31,
    "bitcoin-etfs-first-year-net-outflows-2026-53-2-million-inflow-dec-31-2026": thumb_etf_annual_dec31,
    "crypto-com-warns-exchange-transaction-data-scylladb-breach-dec-2026": thumb_cryptocom_dec31,
    "bitcoin-briefly-tops-50000-kraken-coinbase-evening-rally-dec-30-2026": thumb_btc_rally_dec30_eve,
    "five-us-agencies-name-cryptography-at-risk-ai-advances-dec-30-2026": thumb_us_crypto_agencies_dec30_eve,
    "new-york-dfs-adopts-stablecoin-rules-genius-act-jan-18-2027-dec-2026": thumb_ny_stablecoin_dec30_pm,
    "coinbase-report-confirms-87-5-million-christmas-loss-new-solana-safeguards-dec-2026": thumb_coinbase_report_dec30_pm,
    "bittensor-halts-230000-tao-attack-recovered-repayment-dec-2026": thumb_bittensor_dec30_am,
    "south-korea-ftc-blocks-naver-financial-dunamu-upbit-merger-dec-2026": thumb_upbit_naver_dec30_am,
    "ethereum-pauses-automatic-attester-slashings-jan-7-2027-dec-2026": thumb_eth_slashing_dec29_pm,
    "bitmart-liquidators-founder-dispute-unauthorized-transfers-dec-2026": thumb_bitmart_dec29_pm,
    "judge-stays-cftc-single-stock-perpetuals-kalshi-coinbase-bitnomial-dec-2026": thumb_cftc_perps_dec29_pm,
    "brasil-bitcoin-suspends-platform-estimated-6-6-million-theft-dec-2026": thumb_brasil_dec29_pm,
    "bitcoin-etfs-147-8-million-inflow-dec-28-third-straight-day-dec-2026": thumb_etf_dec29,
    "south-korea-fsc-blockchain-network-separation-exemptions-january-2027-dec-2026": thumb_korea_dec29,
    "nomura-sells-laser-digital-marex-institutional-crypto-dec-2026": thumb_nomura_laser_digital_dec28,
    "aave-approves-up-to-63-million-kelp-exploit-debt-dec-2026": thumb_aave_kelp_dec28,
    "bitmine-buys-back-27-million-stock-eth-holdings-6-117-million-dec-2026": thumb_bitmine_buyback_dec28,
    "vietnam-grants-first-crypto-exchange-license-scex-dec-2026": thumb_vietnam_scex_dec28,
    "mt-gox-moves-34358-bitcoin-1-66-billion-fresh-wallets-six-month-pause-dec-2026": thumb_mt_gox_dec28,
    "strategy-pauses-bitcoin-purchases-242-6-million-strc-buyback-dec-2026": thumb_strategy_pause_dec28,
    "bitcoin-climbs-above-50000-christmas-day-short-liquidations-dec-2026": thumb_btc_50k_christmas_day_dec25,
    "us-spot-bitcoin-etfs-281-million-christmas-eve-weekly-inflow-dec-2026": thumb_btc_etf_christmas_eve_dec25,
    "us-judge-denies-circle-motion-to-dismiss-drift-hack-usdc-lawsuit-dec-2026": thumb_circle_drift_lawsuit_dec24,
    "supreme-court-jan-8-conference-kalshi-cryptocom-robinhood-prediction-markets-dec-2026": thumb_scotus_prediction_markets_dec24,

    "us-spot-bitcoin-etfs-return-to-inflows-blackrock-ibit-dec-2026": thumb_us_spot_btc_etfs_ibit_dec24,
    "singapore-police-tether-recover-3-84-million-stolen-usdt-six-hours-dec-2026": thumb_spf_tether_recovery_dec24,
    "paribu-13-6-million-hot-wallet-theft-withdrawals-resume-dec-2026": thumb_paribu_hot_wallet_dec23,
    "ethereum-developers-pick-pq-orbit-izar-post-quantum-consensus-dec-2026": thumb_pq_orbit_izar_dec23,
    "bitcoin-jumps-above-48000-zcash-surges-anthropic-claude-quantum-notes-dec-2026": thumb_btc_48k_zcash_anthropic_dec22,
    "circle-commits-300-million-variational-perpetual-futures-arc-dec-2026": thumb_circle_300m_variational_arc_dec22,

    "bitmine-bny-coinbase-kraken-form-ethereum-post-quantum-alliance-dec-2026": thumb_bitmine_post_quantum_alliance_dec22,
    "delaware-court-orders-galaxy-digital-pay-bitgo-100-million-failed-merger-dec-2026": thumb_galaxy_bitgo_100m_ruling_dec22,
    "korea-bitmax-plans-sell-all-551-btc-stock-jumps-30-percent-dec-2026": thumb_bitmax_btc_exit_dec22,
    "ether-etfs-119-million-inflow-streak-bitcoin-etfs-lose-216-million-dec-2026": thumb_eth_vs_btc_etf_flows_dec22,
    "congress-passes-death-bets-act-banning-prediction-market-wagers-deaths-wars-dec-2026": thumb_death_bets_act_dec21,
    "synfutures-base-exploit-drains-610000-usdc-116-million-flash-loan-dec-2026": thumb_synfutures_exploit_dec21,
    "bitcoin-slips-below-46000-after-902-million-weekly-etf-outflows-dec-2026": thumb_btc_below_46k_etf_outflows_dec21,
    "strategy-buys-1500-btc-328-million-strc-buyback-629-million-mstr-sales-dec-2026": thumb_strategy_1500_btc_strc_dec21,
    "bitmine-reaches-5-percent-ethereum-supply-ends-buying-11b-paper-loss-dec-2026": thumb_bitmine_5pct_eth_dec21,
    "coinbase-kakao-pay-partner-korean-won-stablecoin-dec-2026": thumb_coinbase_kakao_pay_krw_dec21,
    "bank-of-japan-hikes-rate-to-1-5-percent-bitcoin-slips-below-44000-etf-outflows-1-15b-dec-2026": thumb_boj_rate_hike_btc_dec18,
    "cleanspark-sells-7442-bitcoin-372-million-secures-585-mw-texas-ercot-data-centers-dec-2026": thumb_cleanspark_btc_texas_dec18,
    "bitcoin-rebounds-above-46400-500m-liquidations-etf-outflows-1-06b-dec-2026": thumb_btc_rebound_etf_outflows_dec17,
    "coinbase-launches-11-blackrock-ishares-etf-tokens-on-base-dec-2026": thumb_coinbase_ishares_base_dec17,
    "bitcoin-falls-to-43360-60-7-percent-supply-at-loss-most-since-2015-dec-2026": thumb_btc_underwater_supply_dec16,
    "bitcoin-shrincs-post-quantum-signature-scheme-assigned-bip-363-dec-2026": thumb_bip363_document_card,
    "bank-of-england-final-stablecoin-rules-40-billion-cap-30-percent-reserves-dec-2026": thumb_boe_stablecoin_rules_dec15,
    "senators-press-occ-gould-world-liberty-trust-charter-usd1-hearing-dec-2026": thumb_wlf_senate_hearing_dec15,
    "coinbase-launches-57-stock-perpetual-futures-us-24-5-trading-dec-2026": thumb_coinbase_stock_perps_dec15,
    "sec-no-action-letter-wisdomtree-tokenized-etf-shares-500-digital-dec-2026": thumb_wisdomtree_tokenized_etf_dec15,
    "bitcoin-drops-to-43629-lowest-since-dec-5-etf-outflows-289-million-dec-2026": thumb_btc_overnight_low_dec15,
    "vitalik-buterin-proposes-160-bit-security-target-ethereum-ai-cryptanalysis-dec-2026": thumb_eth_160_bit_target_dec15,
    "occ-opens-genius-act-stablecoin-applications-waivers-before-jan-18-dec-2026": thumb_occ_genius_applications_dec14,
    "circle-targets-march-31-2027-post-quantum-usdc-keys-pq-key-registry-dec-2026": thumb_circle_pq_target_dec14,
    "bamboo-crypto-app-enters-administration-10579-customers-unsecured-creditors-dec-2026": thumb_bamboo_administration,
    "kraken-launches-onchain-borrow-usdc-loans-against-bitcoin-6-5-percent-dec-2026": thumb_kraken_onchain_borrow,
    "bitcoin-ends-nine-week-losing-streak-first-weekly-gain-since-september-dec-2026": thumb_btc_weekly_streak_ends,
    "conflux-blockchain-stalls-emergency-hard-fork-exchanges-freeze-cfx-dec-2026": thumb_conflux_chain_stall,
    "strategy-buys-500-bitcoin-47590-raises-preferred-buyback-limit-to-5-billion-dec-2026": thumb_mstr_cost_vs_value_dec14,
    "bitcoin-slips-below-47000-worst-december-since-2013-ecb-boe-boj-rate-hikes-dec-2026": thumb_btc_december_central_banks_dec14,
    "casascius-physical-bitcoins-634-btc-opened-in-one-day-three-100-btc-bars-dec-2026": thumb_casascius_634_btc,
    "babylon-bitcoin-staking-deposits-plunge-92-percent-as-kraken-exits-dec-2026": thumb_babylon_staking_exit,
    "south-korea-approves-kdac-first-crypto-otc-brokerage-custody-clients-dec-2026": thumb_kdac_otc_brokerage,
    "efg-bank-first-live-tokenized-trades-solana-sbi-fireblocks-dec-2026": thumb_efg_solana_tokenized,
    "tim-ruffing-says-moving-bitcoin-off-secp256k1-must-be-top-priority-dec-2026": thumb_ruffing_secp256k1_board,
    "bitcoin-holder-loses-23-2-btc-malformed-taproot-address-miner-claims-dec-2026": thumb_malformed_taproot_23btc,
    "hylo-flash-loan-exploit-solana-attacker-nets-5-19-million-hyusd-depegs-dec-2026": thumb_hylo_exploit_board,
    "goldman-sachs-withdraws-bitcoin-premium-income-etf-after-neos-deal-dec-2026": thumb_goldman_btc_income_withdrawn,
    "bitcoin-rebounds-near-48000-could-snap-nine-week-losing-streak-dec-2026": thumb_btc48_streak_rebound,
    "td-cowen-cuts-2027-bitcoin-forecast-to-104000-quantum-selloff-dec-2026": thumb_td_cowen_forecast_cut,
    "coinbase-wins-washington-staking-case-4-million-fine-set-aside-dec-2026": thumb_coinbase_wa_staking_ruling,
    "baltimore-sues-bitstop-express-btm-45-percent-kiosk-cash-fraud-dec-2026": thumb_baltimore_kiosk_lawsuit,
    "coinbase-quantum-roadmap-all-stored-bitcoin-resistant-by-jan-19-dec-2026": thumb_coinbase_quantum_roadmap,
    "fdic-final-genius-act-rule-stablecoins-not-fdic-insured-effective-jan-18-dec-2026": thumb_fdic_genius_insurance_board,
    "ledger-taproot-flaw-older-bitcoin-app-move-funds-1211-btc-dec-2026": thumb_ledger_taproot_address_board,
    "first-3x-leveraged-bitcoin-etf-bith-drops-16-percent-in-debut-dec-2026": thumb_bith_3x_debut,
    "bitcoin-falls-below-47000-after-fed-raises-rates-to-4-25-percent-dec-2026": thumb_fed_hike_dec9_btc_slide,
    "nasdaq-latitude-ats-tokenized-stocks-q2-2027-bny-kraken-parent-payward-dec-2026": thumb_nasdaq_latitude_settlement,
    "labor-department-401k-rule-safe-harbor-private-assets-crypto-funds-dec-2026": thumb_dol_401k_six_factors,
    "sec-proposes-broker-dealer-crypto-custody-rules-2-percent-stablecoin-haircut-dec-2026": thumb_sec_haircut_bars,
    "bitcoin-developers-shrincs-p-521-cryptography-upgrade-design-tripwire-dec-2026": thumb_shrincs_output_tree,
    "bitcoin-etfs-214-million-inflows-ionic-digital-sells-all-bitcoin-dec-2026": thumb_etf214_inflow_board,
    "bitcoin-treasury-firms-split-strive-buys-758-btc-smarter-web-sells-805-empery-exits-dec-2026": thumb_treasury_split_dec7,
    "binance-abu-dhabi-regulator-reviews-governance-hot-wallets-after-6-3-billion-hack-dec-2026": thumb_binance_fsra_hot_cold,
    "bitcoin-security-consortium-blackrock-coinbase-fidelity-back-post-quantum-plan-dec-2026": thumb_bsc_members_board,
    "nsa-weighs-security-clearances-limits-ai-cryptography-research-dec-2026": thumb_nsa_ai_crypto_rules,
    "strategy-buys-500-bitcoin-48270-repurchases-293-million-strc-dec-2026": thumb_mstr_500_strc_split,
    "bitcoin-ninth-straight-weekly-loss-ties-record-fed-rate-hike-week-dec-2026": thumb_btc_nine_week_streak_fed,
    "ethereum-foundation-bn254-insecure-tornado-cash-12900-eth-withdrawn-dec-2026": thumb_bn254_tornado_warning,
    "espresso-quantum-safe-bitcoin-transactions-four-mining-pools-dec-2026": thumb_pqsb_four_pools,
    "bitcoin-hashprice-below-2-cents-per-terahash-first-time-dec-2026": thumb_hashprice_lows,
    "starkware-ceo-3-wallet-tips-rumored-ai-attack-strk-jumps-dec-2026": thumb_strk_ecdsa_tips,
    "river-moves-32231-bitcoin-new-cold-storage-38955-dormant-btc-move-dec-2026": thumb_river_cold_migration,
    "bitcoin-rebounds-above-46000-us-bitcoin-etfs-30-billion-paper-losses-dec-2026": thumb_btc_46k_etf_paper_losses,
    "binance-post-quantum-cold-wallet-migration-10-million-support-program-dec-2026": thumb_binance_pq_cold_wallets,
    "kraken-payward-occ-conditional-approval-national-trust-bank-dec-2026": thumb_payward_pntc_occ,
    "openai-anthropic-ai-found-encryption-weaknesses-bitcoin-rebounds-near-45000-dec-2026": thumb_oai_ant_crypto_statement,
    "cftc-final-rule-prediction-markets-public-interest-test-sports-contracts-dec-2026": thumb_cftc_public_interest_final_rule,
    "bitcoin-falls-to-40700-standard-chartered-halves-price-forecasts-dec-2026": thumb_sc_forecast_cut_40700,
    "trump-media-25-million-margin-call-blockchain-com-bitcoin-loan-dec-2026": thumb_tmtg_ltv_gauge,
    "bitcoin-crashes-to-42500-3-6-billion-liquidations-lowest-since-february-2024-dec-2026": thumb_btc_crash_42500_candles,
    "ether-falls-to-1317-tether-usdt-passes-ether-market-value-dec-2026": thumb_eth_usdt_rank_swap,
    "bitcoin-falls-below-50000-first-time-since-august-2024-dec-2026": thumb_btc_below_50k_two_years,
    "satoshi-era-bitcoin-2900-btc-moved-out-of-exposed-public-keys-dec-2026": thumb_satoshi_era_p2pk_sweep,
    "bitcoin-etfs-715-million-outflows-record-4-billion-realized-losses-dec-2026": thumb_btc_etf_fund_breakdown_dec3,
    "metaplanet-may-sell-15-percent-of-bitcoin-drops-100000-btc-target-dec-2026": thumb_metaplanet_15pct_sale_policy,
    "bitcoin-core-developers-post-quantum-proposals-by-january-2027-dec-2026": thumb_btc_devs_pq_roadmap,
    "cftc-proposes-prediction-market-marketing-rules-minors-influencers-bonuses-dec-2026": thumb_cftc_retail_marketing_rules,
    "coinbase-code-red-post-quantum-protections-coin-falls-10-percent-dec-2026": thumb_coinbase_code_red_pq,
    "sec-atkins-tokenized-stocks-rulemaking-beyond-innovation-exemption-dec-2026": thumb_sec_tokenized_rulemaking,
    "bitcoin-plunges-near-50700-lowest-since-2024-nsa-post-quantum-warning-dec-2026": thumb_btc_nsa_quantum_drop,
    "apechain-exploit-1-ape-to-268-million-138-million-bridged-ape-falls-dec-2026": thumb_apechain_doubling_stairs,
    "california-sues-kalshi-illegal-sports-gambling-2500-per-violation-dec-2026": thumb_california_v_kalshi,
    "binance-recovers-27-8-million-usd1-frozen-hack-funds-teng-apologizes-dec-2026": thumb_binance_usd1_thaw,
    "fbi-warns-fake-european-vc-investors-steal-crypto-collateral-startups-dec-2026": thumb_fbi_fake_vc_collateral,
    "alpaca-finra-approval-custody-clear-tokenized-stocks-300-brokers-dec-2026": thumb_alpaca_finra_tokenized,
    "bitcoin-slips-below-60000-etf-outflow-streak-10-days-4-2-billion-dec-2026": thumb_btc_etf_streak_board,
    "occ-to-look-into-usd1-depeg-fdic-stablecoin-failures-deposit-insurance-dec-2026": thumb_occ_fdic_stablecoin_hearing,
    "binance-serves-hack-freezing-order-on-chain-23444-bitcoin-addresses-dec-2026": thumb_binance_dust_notices,
    "fireblocks-post-quantum-bitcoin-pqb-3-dollar-spend-no-soft-fork-dec-2026": thumb_fireblocks_pqb,
    "hut-8-7-2-billion-ai-lease-american-bitcoin-up-to-460-million-dec-2026": thumb_hut8_ai_lease,
    "world-liberty-repays-wlfi-backed-dolomite-debt-wlfi-rebounds-dec-2026": thumb_wlfi_debt_repaid,
    "bitcoin-rebounds-above-61000-after-record-6-2-billion-etf-outflows-dec-2026": thumb_btc_rebound_etf_calendar,
    "cftc-nominees-anonick-rowland-clear-senate-committee-23-0-dec-2026": thumb_cftc_seats_senate_vote,
    "trump-media-pays-off-883-million-notes-450-million-bitcoin-loan-nov-2026": thumb_tmtg_paid_off,
    "anthropic-lattice-cryptography-papers-bitcoin-not-affected-nov-2026": thumb_anthropic_lattice,
    "bitcoin-worst-month-since-2022-november-down-24-percent-nov-2026": thumb_btc_worst_month_2022,
    "galaxy-led-group-buys-103-million-sky-to-unfreeze-stusds-pool-nov-2026": thumb_sky_galaxy_deal,
    "strategy-buys-1195-bitcoin-71-5-million-msci-exit-nov-2026": thumb_mstr_1195_msci,
    "dolomite-usd1-pool-runs-dry-105-million-lenders-stuck-wlfi-nov-2026": thumb_dolomite_usd1_pool,
    "cryptographers-launch-cirg-review-group-amid-ai-encryption-rumors-nov-2026": thumb_cirg_review_group,
    "massachusetts-crypto-atm-ban-faces-jan-5-deadline-fbi-389-million-nov-2026": thumb_ma_atm_deadline,
    "trump-media-883-million-convertible-notes-cash-deadline-bitcoin-nov-2026": thumb_tmtg_note_deadline,
    "pots-money-ibs-exploit-5-7-million-governance-mint-bnb-chain-nov-2026": thumb_pots_pool_drain,
    "telegram-binance-apps-warn-outdated-iphones-update-ios-crypto-wallets-nov-2026": thumb_ios_update_warning,
    "bitcoin-held-at-a-loss-record-11-1-million-btc-near-59000-nov-2026": thumb_btc_held_at_loss,
    "bitcoin-etfs-record-5-78-billion-november-outflows-whales-add-121000-btc-nov-2026": thumb_etf578_whales,
    "bnb-chain-woori-bank-bpn-stablecoin-payment-pilot-korea-nov-2026": thumb_woori_bnb_pilot,
    "binance-bhutan-gelephu-in-principle-approval-asia-hub-nov-2026": thumb_binance_bhutan,
    "binance-safu-swaps-7500-bitcoin-for-500-million-usdc-nov-2026": thumb_safu_usdc_swap,
    "wlfi-token-plunges-50-percent-record-low-eth-sale-usd1-depeg-nov-2026": thumb_wlfi_crash,
    "bitcoin-slips-below-60000-as-stocks-rally-november-down-20-percent-nov-2026": thumb_btc_slip_stocks_rally,
    "brazil-b3-six-banks-open-brl-real-stablecoin-nov-2026": thumb_open_brl,
    "malaysia-halogen-shariah-bitcoin-etf-bursa-listing-dec-2-nov-2026": thumb_halogen_etf,
    "switzerland-first-spot-bitcoin-etf-bbit-six-350-btc-nov-2026": thumb_bbit_six,
    "monero-falls-11-percent-kucoin-delists-xmr-nov-2026": thumb_monero_kucoin,
    "binance-withdrawals-fully-restored-after-6-3-billion-hack-nov-2026": thumb_binance_restored,
    "novatech-founders-ordered-to-pay-1-37-billion-new-york-crypto-ponzi-nov-2026": thumb_novatech_judgment,
    "zodia-custody-data-breach-cryptio-bithumb-phishing-nov-2026": thumb_zodia_breach,
    "house-strategic-bitcoin-reserve-bill-20-year-lock-floor-vote-nov-2026": thumb_sbr_bill_house,
    "braiins-hashrate-hijacking-stratum-v1-1000-mining-sites-nov-2026": thumb_braiins_hijack,
    "bitcoin-back-above-60000-thanksgiving-etf-outflows-seventh-day-nov-2026": thumb_btc60_thanksgiving,
    "fidelity-files-spot-chainlink-etf-flnk-nov-2026": thumb_flnk_filing,
    "coinbase-wallet-direct-deposit-paycheck-usdc-base-nov-2026": thumb_cbw_direct_deposit,
    "franklin-templeton-ezpz-etf-adds-hyperliquid-hype-nov-2026": thumb_ezpz_hype,
    "doj-scam-crackdown-800-defendants-1-billion-crypto-frozen-nov-2026": thumb_doj_scam_surge,
    "nvidia-290-million-settlement-crypto-mining-lawsuit-nov-2026": thumb_nvidia_settlement,
    "bitcoin-58000-pce-inflation-3-8-percent-eighth-weekly-loss-nov-2026": thumb_btc_58k_pce_month,
    "bullpen-hack-ansem-wallet-2-57-million-imported-keys-nov-2026": thumb_bullpen_takeover,
    "fidelity-crypto-adds-aave-link-uni-nov-2026": thumb_fidelity_defi_tokens,
    "coldcard-postmortem-weak-seeds-bitcoin-thefts-nov-2026": thumb_coldcard_weak_seeds,
    "kraken-krak-credit-cards-4-percent-bitcoin-cashback-usdc-secured-nov-2026": thumb_krak_credit_cards,
    "bitcoin-etfs-record-4-71-billion-november-outflows-nov-2026": thumb_etf_nov_record_471,
    "south-korea-crypto-bill-bank-led-stablecoins-ico-20-percent-exchange-cap-nov-2026": thumb_korea_digital_asset_bill,
    "bitcoin-spikes-to-64500-on-huang-return-then-fades-nov-2026": thumb_huang_btc_fade,
    "cftc-staff-bitcoin-ether-stablecoins-count-toward-exchange-reserves-nov-2026": thumb_cftc_crypto_reserves,
    "binance-hires-mandiant-slowmist-verichains-security-review-nov-2026": thumb_binance_security_review,
    "ark-invest-withdraws-coindesk-20-crypto-etfs-nov-2026": thumb_ark_withdraws_cd20_etfs,
    "bitcoin-etfs-1-79-billion-weekly-outflow-fourth-week-nov-2026": thumb_etf_weekly_179,
    "strategy-buys-457-bitcoin-212-million-strc-buyback-nov-2026": thumb_strategy_457_btc,
    "bitcoin-61500-abraxas-capital-1-billion-btc-off-exchanges-nov-2026": thumb_abraxas_withdrawals,
    "fusionist-ace-bridge-exploit-10-quintillion-tokens-nov-2026": thumb_fusionist_ace,
    "trump-memecoin-second-dinner-token-down-99-percent-nov-2026": thumb_trump_dinner,
    "chainflip-loss-12-million-bitcoin-10-percent-bounty-nov-2026": thumb_chainflip_bounty,
    "bitcoin-core-node-stall-bug-ai-found-fix-nov-2026": thumb_core_node_stall,
    "kraken-bitcoin-cad-flash-crash-24250-trades-stand-nov-2026": thumb_kraken_cad_crash,
    "bitcoin-crashes-to-55100-rebounds-above-60000-nov-2026": thumb_btc_55100_rebound,
    "bitcoin-new-2026-low-57661-strategy-shares-sink-nov-2026": thumb_btc_new_2026_low,
    "bitcoin-below-59000-near-2026-low-liquidations-nov-2026": thumb_btc_below_59k_2026_low,
    "senate-passes-death-bets-act-prediction-markets-nov-2026": thumb_death_bets_act,
    "blackrock-ibit-record-541-million-outflow-nov-2026": thumb_ibit_record_outflow,
    "sec-fake-crypto-platforms-37-million-whatsapp-nov-2026": thumb_sec_fake_platforms,
    "bitcoin-below-62000-lowest-since-july-etf-outflows-nov-2026": thumb_btc_below_62k_july,
    "coinbase-crypto-options-non-us-users-deribit-nov-2026": thumb_coinbase_options_intl,
    "threat-disruption-center-crypto-scams-trm-labs-nov-2026": thumb_threat_disruption_center,
    "sky-stablecoin-psm-north-korea-518-million-inca-nov-2026": thumb_sky_psm_illicit,
    "ledger-tampered-wallets-berlin-dubai-nov-2026": thumb_ledger_berlin_dubai,
    "senators-genius-act-state-stablecoin-safe-harbor-nov-2026": thumb_genius_state_safe_harbor,
    "fed-minutes-more-rate-hikes-bitcoin-below-63000-nov-2026": thumb_fed_minutes_btc_63k,
    "binance-abu-dhabi-court-order-frozen-hack-funds-nov-2026": thumb_binance_adgm_order,
    "russia-retail-investors-bitcoin-ether-usdt-300000-ruble-cap-nov-2026": thumb_russia_retail_crypto,
    "mev-brothers-acquitted-25-million-ethereum-bots-nov-2026": thumb_mev_acquittal,
    "cftc-approves-backpack-blockchain-derivatives-exchange-nov-2026": thumb_cftc_backpack,
    "goldman-wells-fargo-double-bitcoin-etf-holdings-13f-nov-2026": thumb_banks_btc_etf_13f,
    "trezor-skladon-shipping-breach-27000-orders-nov-2026": thumb_trezor_skladon,
    "coinbase-borrow-new-york-all-50-states-nov-2026": thumb_coinbase_borrow_ny,
    "optimizely-hack-crypto-address-swap-178-sites-nov-2026": thumb_optimizely_clipper,
    "solana-foundation-coingecko-majority-stake-nov-2026": thumb_coingecko_solana,
    "supreme-court-rejects-custodia-fed-master-account-nov-2026": thumb_custodia_scotus,
    "solana-drops-mainnet-beta-solana-1-0-nov-2026": thumb_solana_1_0,
    "lighter-dex-10-4-million-leaked-api-key-nov-2026": thumb_lighter_api_key,
    "is-coinbase-safe-for-beginners": thumb_coinbase_safe,
    "how-much-bitcoin-should-a-beginner-buy-dca": thumb_dca,
    "what-is-a-crypto-wallet-custodial-vs-self-custody": thumb_wallet,
    "coinbase-occ-national-trust-charter-nov-2026": thumb_occ,
    "fincen-fed-withdraw-250-travel-rule-nov-2026": thumb_fincen,
    "bitcoin-loses-50-week-moving-average-nov-2026": thumb_btc_50w,
    "bitcoin-volatility-liquidations-nov-2026": thumb_liquidations,
    "pnc-coinbase-usdc-payments-pilot-nov-2026": thumb_pnc_usdc,
    "us-midterms-crypto-regulation-etf-outflows": thumb_midterms,
    "how-to-buy-first-bitcoin-coinbase": thumb_howto,
    "binance-hack-north-korea-memecoin-laundering-nov-2026": thumb_binance_hack,
    "bitcoin-hot-cpi-etf-outflows-nov-2026": thumb_hot_cpi,
    "binance-blocks-mexc-fincen-order-nov-2026": thumb_mexc,
    "banks-270-million-stablecoin-project-faro-nov-2026": thumb_faro,
    "bitcoin-below-73000-lowest-since-august-nov-2026": thumb_btc_below_73k,
    "binance-warns-iphone-ios-flaw-wallet-keys-nov-2026": thumb_ios_flaw,
    "across-protocol-domain-hijack-phishing-nov-2026": thumb_across,
    "okxice-tokenized-stocks-launch-nov-23-2026": thumb_okxice,
    "stablecoin-supply-shrinks-usdt-tether-nov-2026": thumb_stablecoin_supply,
    "sec-backs-cftc-stock-perps-crypto-etf-options-nov-2026": thumb_sec_perps,
    "msci-drops-strategy-bitcoin-falls-nvidia-nov-2026": thumb_msci_strategy,
    "doj-seizes-1-2-billion-binance-hack-north-korea-nov-2026": thumb_doj_binance_seizure,
    "bitcoin-below-70000-200-week-average-nov-2026": thumb_btc_etf_outflows_nov,
    "trump-nominates-sec-cftc-commissioners-peirce-nov-2026": thumb_sec_cftc_nominees,
    "illinois-crypto-tax-doj-defi-challenge-nov-2026": thumb_illinois_tax,
    "dtcc-tokenized-stocks-solana-2027-nov-2026": thumb_dtcc_solana,
    "kraken-payward-q3-2026-results-nov-2026": thumb_payward_q3,
    "crypto-treasury-firms-loans-nakamoto-btcs-nov-2026": thumb_treasury_loans,
    "bitcoin-below-67000-sixth-weekly-loss-nov-2026": thumb_btc_below_67k,
    "unocoin-hack-bitgo-backup-keys-nov-2026": thumb_unocoin_keys,
    "ether-solana-xrp-lead-selloff-bitcoin-65000-nov-2026": thumb_alt_selloff,
    "binance-reopens-withdrawals-87-networks-nov-2026": thumb_binance_reopen,
    "bitcoin-falls-below-64000-three-month-low-nov-2026": thumb_btc_below_64k,
    "kava-lend-hack-3-8-million-kava-falls-nov-2026": thumb_kava_hack,
    "chainflip-vault-drained-4-86-million-flip-falls-nov-2026": thumb_chainflip_vault_drain,
    "bitcoin-four-month-low-62000-liquidations-nov-2026": thumb_btc_62k_low,
    "coinone-data-breach-support-contractor-passwords-nov-2026": thumb_coinone_breach,
    "stusdt-wind-down-redeem-by-may-2027-nov-2026": thumb_stusdt_wind_down,
    "luxor-commander-hack-bitcoin-miners-hashrate-ocean-nov-2026": thumb_luxor_hashrate_hijack,
    "germany-customs-crypto-seizure-100000-euros-bundestag-nov-2026": thumb_germany_customs_crypto,
    "strategy-buys-485-bitcoin-strive-251-nov-2026": thumb_strategy_485_btc,
    "coinbase-christmas-day-deposit-bug-exploit-corporate-cash-dec-2026": thumb_coinbase_christmas_bug_dec25,
    "deribit-christmas-day-bitcoin-options-expiry-settles-49697-dec-2026": thumb_deribit_christmas_options_dec25,
    "lido-operator-launchnodes-exits-ethereum-validators-security-breach-dec-2026": thumb_lido_launchnodes_exit_dec25,
    "public-crypto-treasury-companies-2026-reckoning-below-asset-value-dec-2026": thumb_crypto_dats_reckoning_dec25,
    "crypto-fear-greed-index-10-extreme-fear-nov-2026": thumb_fear_greed_10,
    "xrp-escrowburn-proposal-destroy-30-8-billion-ripple-escrow-dec-2026": thumb_xrp_escrowburn_dec26,
    "bybit-freezes-604095-usdc-linked-coinbase-christmas-exploit-dec-2026": thumb_bybit_freeze_dec26,
    "coinbase-christmas-hack-86-million-exceeds-q3-operating-income-dec-2026": thumb_coinbase_86m_hack_dec26,
    "bitcoin-slips-below-49000-christmas-rally-fades-extreme-fear-dec-2026": thumb_btc_below_49k_dec26,
    "north-korean-hackers-breached-binance-executives-ai-video-scams-dec-2026": thumb_nk_binance_ai_dec26,
    "uae-firm-exits-49-percent-world-liberty-financial-proposed-bank-dec-2026": thumb_uae_wlf_exit_dec26,
    "bitcoin-mining-difficulty-falls-5-94-percent-second-straight-cut-annual-decline-dec-2026": thumb_btc_difficulty_dec27,
    "paribu-preliminary-report-ai-assisted-attack-third-party-security-tool-dec-2026": thumb_paribu_report_dec27,
    "antarctic-wallet-hack-plans-reopen-24-hours-restore-balances-dec-2026": thumb_antarctic_wallet_dec27,
}

def first_figure_source(slug: str) -> Path | None:
    figs = I18N / slug / "figures.json"
    if figs.exists():
        data = json.loads(figs.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else data.get("figures", [])
        ordered = sorted(items, key=lambda f: 0 if f.get("kind")=="chart" or str(f.get("id","")).startswith("chart") else 1)
        for f in ordered:
            name = f.get("file") or f.get("src")
            if not name: continue
            p = IMG / slug / Path(name).name
            if p.exists() and not p.name.startswith("thumb"): return p
    d = IMG / slug
    if d.is_dir():
        for p in sorted(d.glob("*")):
            if p.suffix.lower() in {".webp",".png",".jpg",".jpeg"} and not p.name.startswith("thumb"):
                return p
    return None

def fallback_from_figure(slug: str):
    src = first_figure_source(slug)
    if not src: return None, None
    im = open_rgb(src)
    if S == 1 and im.width / im.height > W / H + 0.02:
        # wider than 16:9 (1200x630 figure): letterbox instead of cutting off axis labels
        fit = im.resize((W, round(im.height * W / im.width)), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (W, H), im.getpixel((2, 2))); canvas.paste(fit, (0, (H - fit.height) // 2))
        im = canvas
    return cover_fit(im), {"kind":"figure-fallback","sources":[{"file":str(src.relative_to(ROOT)),"license":"See article figures","url":"","credit":"Derived from mid-article figure"}]}

def build_one(slug: str) -> bool:
    print(f"· {slug}")
    try:
        if slug in BUILDERS: im, credits = BUILDERS[slug]()
        else:
            im, credits = fallback_from_figure(slug)
            if im is None: print("  skip"); return False
        save_thumb(im, slug, credits); return True
    except Exception as e:
        print(f"  ERROR {e}")
        try:
            im, credits = fallback_from_figure(slug)
            if im is None: return False
            credits["error"]=str(e); save_thumb(im, slug, credits); return True
        except Exception as e2:
            print(f"  FALLBACK ERROR {e2}"); return False

def og_figure_source(slug: str) -> Path | None:
    """No builder: prefer the article's fact card / timeline / comparison (readable at
    preview size) over its bar charts."""
    d = IMG / slug
    if d.is_dir():
        for pref in ("fact-", "timeline-", "compare-", "chart-"):
            for p in sorted(d.glob(pref + "*")):
                if p.suffix.lower() in {".webp", ".png", ".jpg", ".jpeg"}: return p
    return first_figure_source(slug)

def og_path(slug: str) -> Path:
    return OG_DIR / f"{slug}{OG_SUFFIX}.jpg"

def build_og(slug: str) -> bool:
    """Render the article's card-thumb design natively at 1200x630 (no upscaling).

    Same builder as the 640x360 homepage thumb, drawn at S=1.875 (1200x675), then
    trimmed to 630 px tall (15 px top, 30 px bottom). Articles without a builder use
    their first in-article figure (already 1200 px wide).
    """
    global S, DATA_END
    print(f"· og {slug}")
    cred = IMG / slug / "thumb.credits.json"
    DATA_END = None
    if cred.exists():
        g = json.loads(cred.read_text(encoding="utf-8")).get("generated")
        if g: DATA_END = datetime.strptime(g, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
    S = OG_W / W
    try:
        im = None
        if slug in BUILDERS:
            try: im, _ = BUILDERS[slug]()
            except Exception as e: print(f"  builder ERROR {e}; using article figure")
        if im is None:
            src = og_figure_source(slug)
            if not src: print("  skip (no visual)"); return False
            out = cover_fit(open_rgb(src), OG_W, OG_H, cy=0.5)
        elif abs(im.width - OG_W) <= 2 and abs(im.height - round(H * S)) <= 2:
            full = cover_fit(im, OG_W, round(H * S))          # 1200x675 design canvas
            out = full.crop((0, 15, OG_W, 15 + OG_H))
        else:
            # matplotlib chart (free aspect): fit whole chart, never crop its title/axes
            out = Image.new("RGB", (OG_W, OG_H), im.convert("RGB").getpixel((2, im.height - 3)))
            paste_contain(out, im, (0, 0, OG_W / S, OG_H / S), pad=6)
        OG_DIR.mkdir(parents=True, exist_ok=True)
        dest = og_path(slug)
        out.convert("RGB").save(dest, "JPEG", quality=86, optimize=True, progressive=True)
        print(f"  wrote {dest.relative_to(ROOT)} ({dest.stat().st_size // 1024} KB)")
        return True
    finally:
        S, DATA_END = 1.0, None

def published_slugs():
    idx = (ROOT/"index.html").read_text(encoding="utf-8"); seen=[]
    for m in re.finditer(r'href="(?:/articles/|articles/)([a-z0-9-]+)(?:\.html)?"', idx):
        s=m.group(1)
        if s not in seen: seen.append(s)
    return seen

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("slugs", nargs="*"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--og", action="store_true", help="write 1200x630 link previews assets/og/<slug>-v2.jpg instead of thumbs")
    args = ap.parse_args()
    slugs = published_slugs() if args.all or not args.slugs else args.slugs
    ok = sum(1 for s in slugs if (build_og(s) if args.og else build_one(s)))
    print(f"done: {ok}/{len(slugs)}"); return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
