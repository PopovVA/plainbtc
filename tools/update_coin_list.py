#!/usr/bin/env python3
"""Coin list for the portfolio tracker: every asset Coinbase trades against USD, with its name and a logo.

  python3 tools/update_coin_list.py

Writes assets/portfolio/coins.json  ([[symbol, name, logo_path_or_empty], ...], sorted by Coinbase 30-day volume)
and copies logos into assets/img/coins/cc/<sym>.svg from the npm packages cryptocurrency-icons (CC0-1.0,
https://github.com/spothq/cryptocurrency-icons) and, for coins it lacks, @web3icons/core (MIT). The 8 coins of /prices keep their official logos
(assets/img/coins/<sym>.svg). Coins without a logo get a lettered badge in the page.
Needs network access to api.exchange.coinbase.com and registry.npmjs.org (npm tarballs). Run it now and then (new listings).
"""
from __future__ import annotations

import io
import json
import re
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets/portfolio/coins.json"
LOGO_DIR = ROOT / "assets/img/coins/cc"
OFFICIAL = {c["sym"]: c["logo"] for c in json.loads((ROOT / "i18n/prices/coins.json").read_text(encoding="utf-8"))["coins"]}
UA = {"User-Agent": "PlainBTC-coins/1.0 (+https://plainbtc.com/portfolio)"}


def get(url: str, raw: bool = False):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        data = r.read()
    return data if raw else json.loads(data)


def main():
    products = get("https://api.exchange.coinbase.com/products")
    stats = get("https://api.exchange.coinbase.com/products/stats")
    names = {c["id"]: c["name"] for c in get("https://api.exchange.coinbase.com/currencies")}
    usd = {p["base_currency"] for p in products
           if p["quote_currency"] == "USD" and p.get("status") == "online" and not p.get("trading_disabled")}
    usd.add("USDC")  # Coinbase quotes in USDC rather than trading it against USD

    def vol(sym: str) -> float:
        s = stats.get(f"{sym}-USD", {})
        last = float((s.get("stats_24hour") or {}).get("last") or 0)
        return float((s.get("stats_30day") or {}).get("volume") or 0) * last

    # logos from the cryptocurrency-icons package (only the files we need)
    meta = get("https://registry.npmjs.org/cryptocurrency-icons/latest")
    tgz = get(meta["dist"]["tarball"], raw=True)
    LOGO_DIR.mkdir(parents=True, exist_ok=True)
    have = set()
    with tarfile.open(fileobj=io.BytesIO(tgz), mode="r:gz") as tar:
        for m in tar.getmembers():
            mm = re.fullmatch(r"package/svg/color/([a-z0-9]+)\.svg", m.name)
            if not mm or not m.isfile():
                continue
            sym = mm.group(1).upper()
            if sym not in usd or sym in OFFICIAL:
                continue
            svg = tar.extractfile(m).read().decode("utf-8")
            if re.search(r"<script|on\w+=|javascript:", svg, re.I):
                continue
            (LOGO_DIR / f"{sym.lower()}.svg").write_text(svg, encoding="utf-8")
            have.add(sym)
    # second source: @web3icons/core (MIT, https://github.com/0xa3k5/web3icons), "background" variant: the
    # project's mark on its brand colour. The package ships each SVG as a JS string; it is read as data
    # with a regular expression, never executed.
    meta = get("https://registry.npmjs.org/@web3icons/core/latest")
    tgz = get(meta["dist"]["tarball"], raw=True)
    with tarfile.open(fileobj=io.BytesIO(tgz), mode="r:gz") as tar:
        for m in tar.getmembers():
            mm = re.fullmatch(r"package/dist/svgs/tokens/background/([A-Za-z0-9]+)\.svg\.js", m.name)
            if not mm or not m.isfile():
                continue
            sym = mm.group(1).upper()
            if sym not in usd or sym in OFFICIAL or sym in have:
                continue
            src = tar.extractfile(m).read().decode("utf-8")
            sm = re.search(r"=\s*'((?:[^'\\]|\\.)*)'", src, re.S)
            if not sm:
                continue
            svg = sm.group(1).encode().decode("unicode_escape").encode("latin-1").decode("utf-8")
            if not svg.lstrip().startswith("<svg") or re.search(r"<script|on\w+=|javascript:", svg, re.I):
                continue
            (LOGO_DIR / f"{sym.lower()}.svg").write_text(svg, encoding="utf-8")
            have.add(sym)
    for stale in LOGO_DIR.glob("*.svg"):
        if stale.stem.upper() not in have:
            stale.unlink()

    rows = []
    for sym in sorted(usd, key=lambda s: -vol(s)):
        logo = OFFICIAL.get(sym) or (f"/assets/img/coins/cc/{sym.lower()}.svg" if sym in have else "")
        rows.append([sym, names.get(sym, sym), logo])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(rows)} coins, {sum(1 for r in rows if r[2])} with logos -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
