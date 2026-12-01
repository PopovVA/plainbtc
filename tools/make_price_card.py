#!/usr/bin/env python3
"""Share cards (1200x630) for the /prices section: link previews on X, Facebook, Telegram, Discord.

  python3 tools/make_price_card.py --defaults                 # assets/og/prices/<coin>.jpg + index.jpg (no numbers, never go stale)
  python3 tools/make_price_card.py bitcoin                    # live card for a post: assets/og/prices/bitcoin-<YYYYMMDD-HHMM>.jpg
  python3 tools/make_price_card.py bitcoin --lang ru          # labels and post text in Russian
  python3 tools/make_price_card.py --movers                   # every coin that moved >= 5 % in 24 h gets a card
  python3 tools/make_price_card.py --movers --threshold 3

A live card prints the link to post and a ready-made post text. The link carries ?card=<id>:
functions/_middleware.js then serves that card as og:image / twitter:image for this one URL, so
each post gets its own preview (X caches previews per URL) while the canonical page stays clean.
Commit and push the new .jpg first: the card must be deployed before the link is posted.

Numbers come live from the same five exchanges as the site (Binance, Coinbase, Kraken, OKX, Bybit).
Requires Pillow. Fonts: Source Serif 4 (assets/fonts) for Latin headlines, DejaVu Sans for labels,
WenQuanYi Zen Hei for Japanese and Korean.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets/og/prices"
CFG = json.loads((ROOT / "i18n/prices/coins.json").read_text(encoding="utf-8"))
COINS, EXCHANGES = CFG["coins"], CFG["exchanges"]
BY_SLUG = {c["slug"]: c for c in COINS}
LANGS = {l["code"]: l for l in json.loads((ROOT / "i18n/langs.json").read_text(encoding="utf-8"))["langs"]}
KRAKEN = {"BTC": "XBTUSD", "DOGE": "XDGUSD"}

W, H, S = 1200, 630, 2          # drawn at 2x, then downsampled for clean edges
NAVY, NAVY_2 = (11, 22, 48), (6, 12, 28)
CREAM, MUTED, LINE = (243, 238, 226), (170, 178, 197), (243, 238, 226, 40)
ORANGE = (247, 147, 26)
UP, UP_BG = (95, 208, 142), (22, 74, 49)
DOWN, DOWN_BG = (255, 128, 116), (96, 30, 30)

SERIF = str(ROOT / "assets/fonts/source-serif-4-latin.woff2")
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SANS_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONO_B = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
CJK = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"


def font(path: str, size: int, weight: int | None = None) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(path, size * S)
    if weight:
        try:
            f.set_variation_by_axes([weight])
        except OSError:
            pass
    return f


def label_font(lang: str, size: int, bold: bool = False):
    if lang in ("ja", "ko"):
        return font(CJK, size)
    return font(SANS_B if bold else SANS, size)


def strings(lang: str) -> dict:
    return json.loads((ROOT / "i18n/prices" / f"{lang}.json").read_text(encoding="utf-8"))


EN = strings("en")


# ---------------------------------------------------------------------- live data
def get(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "PlainBTC-prices/1.0 (+https://plainbtc.com/prices/)"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def fetch_coin(sym: str) -> dict:
    """{exchange: price}, rolling 24 h change (median), hourly closes for the chart."""
    kp = KRAKEN.get(sym, f"{sym}USD")

    def binance():
        t = get(f"https://data-api.binance.vision/api/v3/ticker/24hr?symbol={sym}USDT")
        return float(t["lastPrice"]), float(t["priceChangePercent"])

    def coinbase():
        t = get(f"https://api.exchange.coinbase.com/products/{sym}-USD/stats")
        last, op = float(t["last"]), float(t["open"])
        return last, (last - op) / op * 100

    def kraken():
        j = get(f"https://api.kraken.com/0/public/Ticker?pair={kp}")
        t = next(iter(j["result"].values()))
        return float(t["c"][0]), None

    def okx():
        t = get(f"https://www.okx.com/api/v5/market/ticker?instId={sym}-USDT")["data"][0]
        last, op = float(t["last"]), float(t["open24h"])
        return last, (last - op) / op * 100

    def bybit():
        t = get(f"https://api.bybit.com/v5/market/tickers?category=spot&symbol={sym}USDT")["result"]["list"][0]
        return float(t["lastPrice"]), float(t["price24hPcnt"]) * 100

    def spark():
        try:
            k = get(f"https://data-api.binance.vision/api/v3/klines?symbol={sym}USDT&interval=1h&limit=25")
            return [float(r[4]) for r in k]
        except Exception:
            j = get(f"https://api.kraken.com/0/public/OHLC?pair={kp}&interval=60")
            key = next(k for k in j["result"] if k != "last")
            return [float(r[4]) for r in j["result"][key][-25:]]

    fns = {"binance": binance, "coinbase": coinbase, "kraken": kraken, "okx": okx, "bybit": bybit, "spark": spark}
    res = {}
    with ThreadPoolExecutor(len(fns)) as pool:
        futs = {k: pool.submit(f) for k, f in fns.items()}
        for k, f in futs.items():
            try:
                res[k] = f.result()
            except Exception:
                res[k] = None
    ex = {k: v[0] for k, v in res.items() if k != "spark" and v}
    if not ex:
        raise SystemExit(f"no exchange answered for {sym}")
    changes = [v[1] for k, v in res.items() if k != "spark" and v and v[1] is not None]
    return {"sym": sym, "ex": ex, "price": sum(ex.values()) / len(ex),
            "change": statistics.median(changes) if changes else 0.0, "spark": res.get("spark") or [],
            "ts": datetime.now(timezone.utc)}


# ---------------------------------------------------------------------- formatting
def decimals(p: float) -> int:
    return 2 if p >= 10 else 3 if p >= 1 else 4 if p >= 0.1 else 5


def usd(p: float, lang: str = "en") -> str:
    d = decimals(p)
    s = f"{p:,.{d}f}"
    if lang in ("es", "pt", "de", "tr", "id"):
        s = s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    elif lang in ("fr", "ru"):
        s = s.replace(",", " ").replace(".", ",")
    return "$" + s


def pct(v: float, lang: str = "en") -> str:
    s = f"{v:+.2f}".replace("-", "−")
    if lang in ("es", "pt", "de", "tr", "id", "fr", "ru"):
        s = s.replace(".", ",")
    return ("%" + s) if lang == "tr" else (s + (" %" if lang in ("fr", "ru", "de", "es") else "%"))


# ---------------------------------------------------------------------- drawing
def canvas() -> Image.Image:
    im = Image.new("RGB", (W * S, H * S), NAVY)
    top, bot = NAVY, NAVY_2
    px = Image.linear_gradient("L").resize((W * S, H * S))
    im = Image.composite(Image.new("RGB", im.size, bot), Image.new("RGB", im.size, top), px)
    d = ImageDraw.Draw(im, "RGBA")
    for x in range(0, W * S, 60 * S):
        d.line([(x, 0), (x, H * S)], fill=(255, 255, 255, 9), width=S)
    for y in range(0, H * S, 60 * S):
        d.line([(0, y), (W * S, y)], fill=(255, 255, 255, 9), width=S)
    return im


def brand(d: ImageDraw.ImageDraw, x: int = 64, y: int = 52):
    """Logo mark (noise resolving into one plain line) + wordmark, like the site header."""
    pts = [(0, 10), (3, 4), (6, 16), (9, 2), (12, 14), (15, 7), (18, 12), (21, 9), (24, 10.5), (40, 10)]
    sc = 1.5
    d.line([((x + px * sc) * S, (y + py * sc) * S) for px, py in pts], fill=ORANGE, width=int(3.4 * S), joint="curve")
    f = font(SERIF, 30, 760)
    tx = x + 72
    d.text((tx * S, (y - 4) * S), "Plain", font=f, fill=CREAM)
    d.text((tx * S + d.textlength("Plain", font=f), (y - 4) * S), "BTC", font=f, fill=ORANGE)


def coin_mark(im: Image.Image, coin: dict, x: int, y: int, r: int):
    """Official coin logo (assets/img/coins/<sym>.png, made by tools/make_coin_logos.js), centred on (x, y)."""
    logo = Image.open(ROOT / "assets/img/coins" / f"{coin['sym'].lower()}.png").convert("RGBA")
    size = 2 * r * S
    logo = logo.resize((size, size), Image.LANCZOS)
    im.paste(logo, ((x - r) * S, (y - r) * S), logo)


def chip(d, xy, text, f, fg, bg, pad=(18, 10)):
    x, y = xy
    tw = d.textlength(text, font=f)
    asc, desc = f.getmetrics()
    h = asc + desc
    d.rounded_rectangle([x * S, y * S, x * S + tw + 2 * pad[0] * S, y * S + h + 2 * pad[1] * S], radius=(h + 2 * pad[1] * S) // 2, fill=bg)
    d.text((x * S + pad[0] * S, y * S + pad[1] * S), text, font=f, fill=fg)
    return (tw + 2 * pad[0] * S) / S


def chart(im: Image.Image, series: list[float], box, color):
    if len(series) < 2:
        return
    x0, y0, x1, y1 = [v * S for v in box]
    lo, hi = min(series), max(series)
    span = (hi - lo) or 1
    pts = [(x0 + (x1 - x0) * i / (len(series) - 1), y1 - (y1 - y0) * (v - lo) / span) for i, v in enumerate(series)]
    # gradient area
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).polygon(pts + [(x1, y1 + 40 * S), (x0, y1 + 40 * S)], fill=255)
    grad = Image.linear_gradient("L").resize((1, int(y1 - y0 + 40 * S))).point(lambda v: int((255 - v) * 0.42))
    alpha = Image.new("L", im.size, 0)
    alpha.paste(grad.resize((int(x1 - x0), grad.height)), (int(x0), int(y0)))
    alpha = Image.composite(alpha, Image.new("L", im.size, 0), mask)
    im.paste(Image.new("RGB", im.size, color), (0, 0), alpha)
    d = ImageDraw.Draw(im, "RGBA")
    glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).line(pts, fill=color + (150,), width=10 * S, joint="curve")
    im.paste(glow.filter(ImageFilter.GaussianBlur(8 * S)), (0, 0), glow.filter(ImageFilter.GaussianBlur(8 * S)))
    d.line(pts, fill=color, width=int(4.5 * S), joint="curve")
    ex, ey = pts[-1]
    d.ellipse([ex - 9 * S, ey - 9 * S, ex + 9 * S, ey + 9 * S], fill=color)
    d.ellipse([ex - 4 * S, ey - 4 * S, ex + 4 * S, ey + 4 * S], fill=CREAM)


def finish(im: Image.Image, path: Path):
    OUT.mkdir(parents=True, exist_ok=True)
    im.resize((W, H), Image.LANCZOS).save(path, "JPEG", quality=88, optimize=True, progressive=True)
    print(f"wrote {path.relative_to(ROOT)} ({path.stat().st_size // 1024} KB)")


def noise_line(d, box, color):
    """Brand motif for cards without data: jagged noise on the left resolving into one flat line."""
    import random
    rnd = random.Random(7)
    x0, y0, x1, y1 = box
    mid = (y0 + y1) / 2
    pts, n = [], 46
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n
        amp = max(0.0, 1 - i / (n * 0.62)) * (y1 - y0) / 2
        pts.append((x * S, (mid + rnd.uniform(-amp, amp)) * S))
    d.line(pts, fill=color, width=4 * S, joint="curve")


def default_card(coin: dict | None):
    im = canvas()
    d = ImageDraw.Draw(im, "RGBA")
    brand(d)
    f_lab = font(MONO_B, 17)
    d.text((W * S - 64 * S, 60 * S), "PLAINBTC.COM/PRICES", font=f_lab, fill=MUTED, anchor="ra")
    if coin:
        name = EN["coins"][coin["sym"]]["name"]
        coin_mark(im, coin, 112, 250, 48)
        d.text((184 * S, 196 * S), name, font=font(SERIF, 92, 800), fill=CREAM)
        d.text((188 * S, 312 * S), f"{coin['sym']} / USD", font=font(MONO_B, 26), fill=MUTED)
        sub = EN["card_default"]
    else:
        d.text((64 * S, 150 * S), EN["card_hub"], font=font(SERIF, 88, 800), fill=CREAM)
        x = 92
        for c in COINS:
            coin_mark(im, c, x, 318, 30)
            d.text((x * S, 368 * S), c["sym"], font=font(MONO_B, 18), fill=MUTED, anchor="ma")
            x += 96
        sub = EN["card_default"]
    d.text((64 * S, 420 * S), sub, font=font(SANS_B, 34), fill=ORANGE)
    noise_line(d, (64, 470, W - 64, 520), (243, 238, 226, 110))
    x = 64
    for e in EXCHANGES:
        x += chip(d, (x, 548), e["name"], font(SANS_B, 20), CREAM, (243, 238, 226, 26), pad=(16, 8)) + 12
    finish(im, OUT / f"{coin['slug'] if coin else 'index'}.jpg")


def portfolio_card():
    """Preview of /portfolio (assets/og/portfolio.jpg): no numbers, so it never goes stale."""
    im = canvas()
    d = ImageDraw.Draw(im, "RGBA")
    brand(d)
    d.text((W * S - 64 * S, 60 * S), "PLAINBTC.COM/PORTFOLIO", font=font(MONO_B, 17), fill=MUTED, anchor="ra")
    d.text((64 * S, 140 * S), "Crypto portfolio", font=font(SERIF, 84, 800), fill=CREAM)
    d.text((64 * S, 236 * S), "tracker", font=font(SERIF, 84, 800), fill=ORANGE)
    d.text((64 * S, 360 * S), "Profit & loss · 400 coins · live prices", font=font(SANS_B, 30), fill=CREAM)
    d.text((64 * S, 404 * S), "Import from Coinbase and CoinMarketCap", font=font(SANS, 26), fill=MUTED)
    x = 92
    for c in COINS:
        coin_mark(im, c, x, 520, 28)
        x += 80
    d = ImageDraw.Draw(im, "RGBA")
    # a rising line on the right, the brand motif resolving upward
    pts = [(760, 330), (800, 300), (840, 316), (880, 270), (920, 285), (960, 230), (1000, 245), (1040, 190), (1136, 150)]
    d.line([(x0 * S, y0 * S) for x0, y0 in pts], fill=UP, width=5 * S, joint="curve")
    finish(im, ROOT / "assets/og/portfolio.jpg")


def live_card(coin: dict, data: dict, lang: str) -> Path:
    s = strings(lang)
    im = canvas()
    d = ImageDraw.Draw(im, "RGBA")
    up = data["change"] >= 0
    col, col_bg = (UP, UP_BG) if up else (DOWN, DOWN_BG)
    brand(d)
    ts = data["ts"]
    d.text((W * S - 64 * S, 60 * S), ts.strftime("%d %b %Y · %H:%M UTC").upper(), font=font(MONO_B, 17), fill=MUTED, anchor="ra")
    # chart first, so text sits on top
    chart(im, data["spark"], (680, 150, W - 64, 440), col)
    d = ImageDraw.Draw(im, "RGBA")
    name = EN["coins"][coin["sym"]]["name"]
    coin_mark(im, coin, 96, 168, 32)
    d = ImageDraw.Draw(im, "RGBA")
    d.text((144 * S, 140 * S), name, font=font(SERIF, 52, 780), fill=CREAM)
    d.text((146 * S, 202 * S), f"{coin['sym']} / USD", font=font(MONO_B, 18), fill=MUTED)
    price = usd(data["price"], lang)
    size = 116
    while size > 60 and d.textlength(price, font=font(SANS_B, size)) > 580 * S:
        size -= 4
    d.text((60 * S, 250 * S), price, font=font(SANS_B, size), fill=CREAM)
    arrow = "▲" if up else "▼"
    chip(d, (64, 400), f"{arrow} {pct(data['change'], lang)} · {s['card_24h']}", label_font(lang, 30, True), col, col_bg, pad=(22, 12))
    d.text((64 * S, 470 * S), s["card_avg"], font=label_font(lang, 20), fill=MUTED)
    # exchange strip
    d.line([(64 * S, 516 * S), ((W - 64) * S, 516 * S)], fill=LINE, width=S)
    cw = (W - 128) / len(EXCHANGES)
    for i, e in enumerate(EXCHANGES):
        x = 64 + i * cw
        d.text((x * S, 534 * S), e["name"].upper(), font=font(MONO_B, 15), fill=MUTED)
        v = data["ex"].get(e["id"])
        d.text((x * S, 558 * S), usd(v, lang) if v else "—", font=font(SANS_B, 24), fill=CREAM if v else MUTED)
    path = OUT / f"{coin['slug']}-{ts.strftime('%Y%m%d-%H%M')}.jpg"
    finish(im, path)
    return path


def post_for(coin: dict, data: dict, lang: str, card_id: str) -> tuple[str, str]:
    s = strings(lang)
    name = s["coins"][coin["sym"]]["name"]
    pre = "" if lang == "en" else f"/{lang}"
    day = data["ts"].strftime("%Y-%m-%d")
    url = f"https://plainbtc.com{pre}/prices/{coin['slug']}?card={card_id}&utm_source=x&utm_medium=social&utm_campaign={day}"
    key = "post_up" if data["change"] >= 0 else "post_down"
    ch = pct(abs(data["change"]), lang).replace("+", "")
    text = s[key].replace("{name}", name).replace("{change}", ch).replace("{price}", usd(data["price"], lang))
    return url, f"{text} {s['post_tail']} {url}"


def live(slug: str, lang: str):
    coin = BY_SLUG.get(slug) or next((c for c in COINS if c["sym"].lower() == slug.lower()), None)
    if not coin:
        raise SystemExit(f"unknown coin {slug!r}; one of: {', '.join(BY_SLUG)}")
    data = fetch_coin(coin["sym"])
    path = live_card(coin, data, lang)
    card_id = path.stem[len(coin["slug"]) + 1:]
    url, post = post_for(coin, data, lang, card_id)
    print(f"\n{coin['sym']}: {usd(data['price'])}  {pct(data['change'])} 24h  ({', '.join(data['ex'])})")
    print(f"link: {url}")
    print(f"post: {post}")
    print(f"X:    https://x.com/intent/post?text={quote(post, safe='')}\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("coin", nargs="?", help="coin slug or symbol, e.g. bitcoin or btc")
    ap.add_argument("--lang", default="en", choices=sorted(LANGS))
    ap.add_argument("--defaults", action="store_true", help="render the evergreen preview of every price page")
    ap.add_argument("--portfolio", action="store_true", help="render the preview of /portfolio")
    ap.add_argument("--movers", action="store_true", help="cards for every coin that moved at least --threshold %% in 24 h")
    ap.add_argument("--threshold", type=float, default=5.0)
    a = ap.parse_args()
    if a.portfolio:
        portfolio_card()
    elif a.defaults:
        default_card(None)
        for c in COINS:
            default_card(c)
    elif a.movers:
        hits = 0
        for c in COINS:
            data = fetch_coin(c["sym"])
            print(f"{c['sym']:5} {usd(data['price']):>14}  {pct(data['change']):>8}")
            if abs(data["change"]) >= a.threshold:
                hits += 1
                path = live_card(c, data, a.lang)
                url, post = post_for(c, data, a.lang, path.stem[len(c["slug"]) + 1:])
                print(f"      post: {post}")
        if not hits:
            print(f"no coin moved {a.threshold}% or more in 24 hours")
    elif a.coin:
        live(a.coin, a.lang)
    else:
        ap.print_help()
        sys.exit(2)


if __name__ == "__main__":
    main()
