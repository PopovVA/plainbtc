#!/usr/bin/env python3
"""Daily price history (UTC candles) for the /prices section: assets/history/<sym>.json.

  python3 tools/update_history.py            # refresh all coins (run it with the daily build)
  python3 tools/update_history.py BTC ETH    # only these

GET /api/history (functions/_lib/history.js) reads these files for daily periods (1y, all time,
long custom ranges, a single day) and asks the exchanges only for the days after the file ends.
That keeps long periods to one exchange request instead of ten or more, which Coinbase rate-limits
on Cloudflare's shared IPs (and Binance is blocked at some Cloudflare locations).

Sources match the live API: Coinbase (USD) for the years before a coin's Binance listing, then
Binance (USDT). Format: {"sym", "first", "updated", "src", "d": [[unix_day_start_s, open, high, low, close], ...]}
with only complete days (today is left out). Needs network access to the two exchanges.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets/history"
COINS = [c["sym"] for c in json.loads((ROOT / "i18n/prices/coins.json").read_text(encoding="utf-8"))["coins"]]
# keep in sync with functions/_lib/history.js
BINANCE_START = {"BTC": "2017-08-17", "ETH": "2017-08-17", "SOL": "2020-08-11", "XRP": "2018-05-04", "BNB": "2017-11-06",
                 "DOGE": "2019-07-05", "ADA": "2018-04-17", "LTC": "2017-12-13"}
COINBASE_START = {"BTC": "2015-07-20", "ETH": "2016-05-18", "LTC": "2016-08-17"}
DAY = 86400


def day_s(iso: str) -> int:
    return int(datetime.strptime(iso, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())


def get(url: str):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "PlainBTC-history/1.0 (+https://plainbtc.com/prices/)"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except Exception:
            if attempt == 3:
                raise
            time.sleep(1.5 * (attempt + 1))


def num(x: float) -> float:
    """Six significant digits are plenty for a chart and keep the files small."""
    return float(f"{float(x):.6g}")


def coinbase_daily(sym: str, start: int, end: int) -> list[list]:
    rows = []
    a = start
    while a < end:
        b = min(end, a + 299 * DAY)
        page = get(f"https://api.exchange.coinbase.com/products/{sym}-USD/candles?granularity=86400"
                   f"&start={datetime.fromtimestamp(a, timezone.utc).isoformat()}&end={datetime.fromtimestamp(b, timezone.utc).isoformat()}")
        rows += [[r[0], r[3], r[2], r[1], r[4]] for r in page if a <= r[0] < end]
        a = b + DAY
        time.sleep(0.25)
    return rows


def binance_daily(sym: str, start: int, end: int) -> list[list]:
    rows = []
    a = start * 1000
    while a < end * 1000:
        page = get(f"https://data-api.binance.vision/api/v3/klines?symbol={sym}USDT&interval=1d&startTime={a}&endTime={end * 1000 - 1}&limit=1000")
        if not page:
            break
        rows += [[r[0] // 1000, r[1], r[2], r[3], r[4]] for r in page]
        a = page[-1][0] + 1
        if len(page) < 1000:
            break
    return rows


def build(sym: str) -> dict:
    today = int(time.time()) // DAY * DAY  # only complete UTC days
    b0 = day_s(BINANCE_START[sym])
    rows, src = [], []
    if sym in COINBASE_START:
        rows += coinbase_daily(sym, day_s(COINBASE_START[sym]), b0)
        src.append("Coinbase")
    rows += binance_daily(sym, b0, today)
    src.append("Binance")
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: r[0]):
        if r[0] in seen or r[0] >= today:
            continue
        seen.add(r[0])
        out.append([int(r[0]), num(r[1]), num(r[2]), num(r[3]), num(r[4])])
    first = datetime.fromtimestamp(out[0][0], timezone.utc).strftime("%Y-%m-%d")
    return {"sym": sym, "first": first, "updated": datetime.fromtimestamp(today, timezone.utc).strftime("%Y-%m-%d"),
            "src": src, "d": out}


def main():
    syms = [s.upper() for s in sys.argv[1:]] or COINS
    OUT.mkdir(parents=True, exist_ok=True)
    for sym in syms:
        data = build(sym)
        path = OUT / f"{sym.lower()}.json"
        path.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"{sym}: {len(data['d'])} days {data['first']}..{data['updated']} ({path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
