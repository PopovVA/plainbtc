#!/usr/bin/env python3
"""The /prices section: live crypto prices from Binance, Coinbase, Kraken, OKX and Bybit, in all 10 languages.

Called by tools/build_i18n.py (do not run it on its own). It writes static, fully indexable pages:

  /prices/                 hub: every coin, plus each coin on each exchange
  /prices/<coin>           one page per coin (bitcoin, ethereum, ...), with FAQ and related news
  /<lang>/prices/...       the same in every other language

The static HTML carries placeholders ("—") marked with data-p="BTC.price" etc. On Cloudflare,
functions/_middleware.js fills them with live numbers before the page leaves the server, so crawlers
and link previews see real prices; assets/site.js refreshes them every 30 seconds in the browser.

Sources: i18n/prices/coins.json (coins, exchanges) and i18n/prices/<lang>.json (all text).
Preview images: assets/og/prices/<coin>.jpg and index.jpg (tools/make_price_card.py --defaults).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "i18n/prices/coins.json").read_text(encoding="utf-8"))
COINS = CFG["coins"]
EXCHANGES = CFG["exchanges"]
BY_SYM = {c["sym"]: c for c in COINS}


def load_strings(langs: list[str]) -> dict[str, dict]:
    out = {}
    for code in langs:
        f = ROOT / "i18n/prices" / f"{code}.json"
        if f.exists():
            out[code] = json.loads(f.read_text(encoding="utf-8"))
    return out


class Section:
    """Builds the price pages with the shared helpers of build_i18n (passed in as B)."""

    def __init__(self, B):
        self.B = B
        self.langs = [l["code"] for l in B.LANGS if l["code"] in B.STR]
        self.S = load_strings(self.langs)
        self.langs = [l for l in self.langs if l in self.S]

    # ------------------------------------------------------------------ paths
    def path(self, lang: str, slug: str = "") -> str:
        return f"{self.B.pre(lang)}/prices/{slug}"

    def file(self, lang: str, slug: str = "") -> Path:
        base = ROOT if lang == self.B.DEFAULT else ROOT / lang
        return base / "prices" / (f"{slug}.html" if slug else "index.html")

    def url(self, lang: str, slug: str = "") -> str:
        return self.B.abs_url(self.path(lang, slug))

    def og_image(self, slug: str = "") -> str:
        return f"{self.B.SITE}/assets/og/prices/{slug or 'index'}.jpg"

    def alternates(self, slug: str = "") -> list[tuple[str, str]]:
        return [(self.B.LANG[l]["hreflang"], self.url(l, slug)) for l in self.langs]

    # ------------------------------------------------------------------ validation
    def validate(self) -> list[str]:
        errs = []
        js = (ROOT / "functions/_lib/prices.js").read_text(encoding="utf-8")
        js_syms = re.findall(r'\{ sym: "([A-Z]+)"', js)
        if js_syms != [c["sym"] for c in COINS]:
            errs.append(f"[prices] coins.json order {[c['sym'] for c in COINS]} differs from functions/_lib/prices.js {js_syms}")
        base = self.S.get(self.B.DEFAULT, {})
        for code, s in self.S.items():
            miss = sorted(set(base) - set(s) - {"h2_guides"})  # h2_guides is optional (no guides block without it)
            if miss:
                errs.append(f"[prices/{code}] missing keys: {miss}")
            for c in COINS:
                if c["sym"] not in s.get("coins", {}):
                    errs.append(f"[prices/{code}] missing coin {c['sym']}")
            if len(s.get("faq", [])) != len(base.get("faq", [])):
                errs.append(f"[prices/{code}] faq must have {len(base.get('faq', []))} entries")
        for l in self.B.LANGS:
            if l["code"] in self.B.STR and l["code"] not in self.S:
                errs.append(f"[prices] no i18n/prices/{l['code']}.json")
        for c in COINS:
            if not (ROOT / c["logo"].lstrip("/")).exists():
                errs.append(f"[prices] missing logo {c['logo']} (see tools/make_coin_logos.py)")
        for slug in [""] + [c["slug"] for c in COINS]:
            if not (ROOT / "assets/og/prices" / f"{slug or 'index'}.jpg").exists():
                errs.append(f"[prices] missing preview assets/og/prices/{slug or 'index'}.jpg (run tools/make_price_card.py --defaults)")
        return errs

    # ------------------------------------------------------------------ text helpers
    def t(self, lang: str, key: str, coin: dict | None = None, **kw) -> str:
        s = self.S[lang]
        v = s[key]
        if coin:
            kw.setdefault("name", s["coins"][coin["sym"]]["name"])
            kw.setdefault("sym", coin["sym"])
            for k, val in s["coins"][coin["sym"]].items():
                if k not in ("name", "about"):
                    kw.setdefault(k, val)
        return fill(v, kw) if isinstance(v, str) else v

    def name(self, lang: str, coin: dict) -> str:
        return self.S[lang]["coins"][coin["sym"]]["name"]

    # ------------------------------------------------------------------ head
    def head(self, lang: str, slug: str, title: str, desc: str, og_title: str, live_desc: str, ld: str) -> str:
        B = self.B
        esc, esc_attr = B.esc, B.esc_attr
        a = B.LANG[lang]
        url = self.url(lang, slug)
        image = self.og_image(slug)
        alts = "\n".join(f'  <link rel="alternate" hreflang="{h}" href="{u}">' for h, u in self.alternates(slug))
        alts += f'\n  <link rel="alternate" hreflang="x-default" href="{self.url(B.DEFAULT, slug)}">'
        alts += "".join(f'\n  <meta property="og:locale:alternate" content="{B.LANG[l]["locale"]}">' for l in self.langs if l != lang)
        live = esc_attr(live_desc)
        return f'''<!DOCTYPE html>
<html lang="{a['hreflang']}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="{B.ROBOTS}">
{B.assets_block(lang)}
  <link rel="alternate" type="application/rss+xml" title="PlainBTC RSS ({esc_attr(a['name'])})" href="{B.pre(lang)}/feed.xml">
  <link rel="preconnect" href="/api/prices">
  <title>{esc(title)} | PlainBTC</title>
  <meta name="description" content="{esc_attr(desc)}">
  <link rel="canonical" href="{url}">
{alts}
  <meta property="og:type" content="website">
  <meta property="og:title" content="{esc_attr(og_title)}">
  <meta property="og:description" content="{esc_attr(desc)}" data-live="{live}">
  <meta property="og:url" content="{url}">
  <meta property="og:site_name" content="PlainBTC">
  <meta property="og:locale" content="{a['locale']}">
  <meta property="og:image" content="{image}">
  <meta property="og:image:type" content="image/jpeg">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="{esc_attr(og_title)}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:site" content="{B.TWITTER_SITE}">
  <meta name="twitter:image" content="{image}">
  <meta name="twitter:title" content="{esc_attr(og_title)}">
  <meta name="twitter:description" content="{esc_attr(desc)}" data-live="{live}">
{ld}
</head>'''

    # ------------------------------------------------------------------ pieces
    def crumbs(self, lang: str, coin: dict | None) -> str:
        B = self.B
        trail = [("PlainBTC", B.pre(lang) + "/")]
        if coin:
            trail.append((self.S[lang]["nav"], self.path(lang)))
            return B.crumbs_html(lang, trail, self.name(lang, coin))
        return B.crumbs_html(lang, trail, self.S[lang]["nav"])

    def breadcrumb_ld(self, lang: str, coin: dict | None) -> dict:
        items = [("PlainBTC", self.B.abs_url(self.B.pre(lang) + "/")), (self.S[lang]["nav"], self.url(lang))]
        if coin:
            items.append((self.name(lang, coin), self.url(lang, coin["slug"])))
        return {"@context": "https://schema.org", "@type": "BreadcrumbList",
                "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": u}
                                    for i, (n, u) in enumerate(items)]}

    @staticmethod
    def spark_svg(sym: str, w: int, h: int, cls: str, label: str = "") -> str:
        aria = f' role="img" aria-label="{label}"' if label else ' aria-hidden="true"'
        return (f'<svg class="spark {cls}" data-spark="{sym}" viewBox="0 0 {w} {h}" preserveAspectRatio="none"{aria}>'
                f'<path class="spark-area" data-spark-area="{sym}" data-w="{w}" data-h="{h}" d=""/>'
                f'<path class="spark-line" data-spark-line="{sym}" data-w="{w}" data-h="{h}" d=""/></svg>')

    def coin_badge(self, coin: dict, size: int = 32) -> str:
        """Official coin logo (assets/img/coins/<sym>.svg, see tools/make_coin_logos.py)."""
        return (f'<img class="coin-logo" src="{coin["logo"]}" width="{size}" height="{size}" alt="" '
                f'loading="lazy" decoding="async">')

    def updated_html(self, lang: str) -> str:
        s = self.S[lang]
        return (f'<p class="price-updated"><span class="live-dot" aria-hidden="true"></span>'
                f'<span class="live-word" data-live-word="{self.B.esc_attr(s["live"])}" data-stale-word="{self.B.esc_attr(s["stale"])}">{self.B.esc(s["live"])}</span>'
                f' · {self.B.esc(s["updated"])} <time data-p="ts">—</time></p>')

    def notes_html(self, lang: str) -> str:
        s = self.S[lang]
        e = self.B.esc
        return (f'      <p class="price-note">{e(s["usdt_note"])}</p>\n'
                f'      <p class="price-note">{e(s["method"])}</p>\n')

    # Beginner guides linked from every coin page ("New to crypto?"). A language shows the block only when
    # i18n/prices/<lang>.json has "h2_guides"; each guide is listed only if the article exists in that language.
    GUIDES = {
        "en": ["how-to-buy-first-bitcoin-coinbase", "gemini-referral-bonus", "river-referral-bonus",
               "how-to-cash-out-bitcoin-coinbase-to-bank"],
        "*": ["how-to-buy-first-bitcoin-coinbase", "how-much-bitcoin-should-a-beginner-buy-dca",
              "is-coinbase-safe-for-beginners"],
    }

    def guides_html(self, lang: str) -> str:
        B = self.B
        h2 = self.S[lang].get("h2_guides")
        if not h2:
            return ""
        slugs = [x for x in self.GUIDES.get(lang, self.GUIDES["*"]) if B.has_page(lang, "article", x)]
        if not slugs:
            return ""
        items = []
        for x in slugs:
            href, title = B.related_href_title(lang, x)
            items.append(f'          <li><a href="{B.esc_attr(href)}">{B.esc(title)}</a></li>')
        return (f'      <section class="related price-guides" aria-labelledby="guides-h">\n'
                f'        <h2 id="guides-h">{B.esc(h2)}</h2>\n'
                f'        <ul>\n' + "\n".join(items) + '\n        </ul>\n      </section>\n\n')

    NEWS_VISIBLE = 6
    NEWS_MAX = 30

    def coins_in_article(self, slug: str) -> list[dict]:
        """Coins an article is about: its slug or English headline names them (same rule as the news on coin pages)."""
        c = self.B.CONTENT.get(slug, {})
        en_title = c["en"][0].get("title", "") if "en" in c else ""
        toks = set(slug.split("-")) | set(re.findall(r"[a-z0-9]+", en_title.lower()))
        return [coin for coin in COINS if toks & (set(coin["match"]) | {coin["slug"]})]

    def article_coin_links(self, lang: str, slug: str, limit: int = 3) -> str:
        """Links from an article to the price pages of the coins it covers, with the price filled in by site.js."""
        if lang not in self.S:
            return ""
        coins = self.coins_in_article(slug)[:limit]
        if not coins:
            return ""
        e, ea = self.B.esc, self.B.esc_attr
        links = "".join(
            f'<a class="coin-chip" href="{self.path(lang, c["slug"])}" data-chip="{c["sym"]}">{self.coin_badge(c, 20)}'
            f'<span class="chip-text">{e(self.t(lang, "coin_h1", c))}</span>'
            f'<span class="chip-price num" data-chip-price></span><span class="chip-chg num" data-chip-chg></span>'
            f'<span class="chip-arrow" aria-hidden="true">→</span></a>'
            for c in coins)
        return f'        <nav class="coin-chips" aria-label="{ea(self.S[lang]["nav"])}">{links}</nav>\n'

    def related_news(self, lang: str, coin: dict, limit: int | None = None) -> list[str]:
        """Articles about a coin in this language, newest first: slug or English headline names the coin."""
        B = self.B
        words = set(coin["match"]) | {coin["slug"]}
        hits = []
        for i, slug in enumerate(B.SLUGS):
            c = B.CONTENT.get(slug, {})
            if lang not in c or not B.has_page(lang, "article", slug):
                continue
            en_title = c.get("en", [{}])[0].get("title", "") if "en" in c else ""
            toks = set(slug.split("-")) | set(re.findall(r"[a-z0-9]+", en_title.lower()))
            if toks & words:
                hits.append((B.pub_iso(slug) or c.get("meta", {}).get("date", ""), -i, slug))
        hits.sort(reverse=True)  # newest first; same time keeps the site order
        out = [h[2] for h in hits]
        return out[: limit or self.NEWS_MAX]

    def news_html(self, lang: str, coin: dict) -> str:
        """Articles about the coin, newest first; topped up with the latest market news when there are few."""
        B = self.B
        e = B.esc
        slugs = self.related_news(lang, coin)
        out = ""
        if slugs:
            cards = [B.card_html(lang, x) for x in slugs]
            grid = "\n\n".join(cards[: self.NEWS_VISIBLE])
            if cards[self.NEWS_VISIBLE:]:
                grid += (f'\n\n      <details class="older">\n        <summary>{e(B.STR[lang]["older_articles"])}</summary>\n'
                         '        <div class="article-grid">\n' + "\n\n".join(cards[self.NEWS_VISIBLE:]) + "\n        </div>\n      </details>")
            out += f'''      <section class="price-section price-news-section" aria-labelledby="news-h">
        <h2 id="news-h">{e(self.t(lang, "h2_news", coin))}</h2>
        <div class="article-grid">
{grid}
        </div>
      </section>
'''
        if len(slugs) < self.NEWS_VISIBLE:
            fill = [x for x in B.visible_slugs(lang) if x not in slugs][: self.NEWS_VISIBLE - len(slugs) if slugs else self.NEWS_VISIBLE]
            if fill:
                out += f'''      <section class="price-section price-news-section" aria-labelledby="latest-h">
        <h2 id="latest-h">{e(B.STR[lang]["section_latest"])}</h2>
        <div class="article-grid">
{"\n\n".join(B.card_html(lang, x) for x in fill)}
        </div>
      </section>
'''
        return out

    def exchange_table(self, lang: str, coin: dict) -> str:
        s = self.S[lang]
        e = self.B.esc
        sym = coin["sym"]
        rows = []
        for ex in EXCHANGES:
            k = f"{sym}.{ex['id']}"
            rows.append(f'''          <tr data-row="{k}">
            <th scope="row">{e(ex["name"])}</th>
            <td class="pair hide-sm">{sym}/{ex["quote"]}</td>
            <td class="num price-cell" data-p="{k}.price">—</td>
            <td class="num" data-p="{k}.diff">—</td>
            <td class="num hide-sm" data-p="{k}.vol">—</td>
          </tr>''')
        return f'''      <div class="table-scroll">
        <table class="price-table">
          <thead><tr><th scope="col">{e(s["col_exchange"])}</th><th scope="col" class="hide-sm">{e(s["col_pair"])}</th><th scope="col" class="num">{e(s["col_price"])}</th><th scope="col" class="num">{e(s["col_vs_avg"])}</th><th scope="col" class="num hide-sm">{e(s["col_volume"])}</th></tr></thead>
          <tbody>
{chr(10).join(rows)}
          </tbody>
        </table>
      </div>
'''

    # ------------------------------------------------------------------ coin page
    def coin_page(self, lang: str, coin: dict) -> str:
        B = self.B
        s = self.S[lang]
        e, ea = B.esc, B.esc_attr
        sym, slug = coin["sym"], coin["slug"]
        name = self.name(lang, coin)
        title = self.t(lang, "coin_title", coin)
        desc = self.t(lang, "coin_desc", coin)
        og_title = self.t(lang, "coin_og_title", coin)
        live = self.t(lang, "coin_live", coin).replace("{P.", "{" + sym + ".")
        url = self.url(lang, slug)
        faq = [(self.t_str(lang, q, coin), self.t_str(lang, a, coin)) for q, a in s["faq"]]
        ld = [
            {"@context": "https://schema.org", "@type": "WebPage", "name": og_title, "headline": self.t(lang, "coin_h1", coin),
             "description": desc, "url": url, "inLanguage": B.LANG[lang]["hreflang"],
             "primaryImageOfPage": {"@type": "ImageObject", "url": self.og_image(slug), "width": 1200, "height": 630},
             "about": {"@type": "Thing", "name": name, "alternateName": sym},
             "isPartOf": {"@type": "WebSite", "name": "PlainBTC", "url": B.SITE + "/"},
             "publisher": B.org_publisher()},
            self.breadcrumb_ld(lang, coin),
            {"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": B.LANG[lang]["hreflang"],
             "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]},
        ]
        head = self.head(lang, slug, title, desc, og_title, live, "\n".join(B.jsonld(x) for x in ld))
        others = "\n".join(
            f'          <li><a href="{self.path(lang, c["slug"])}">{self.coin_badge(c)}<span class="oc-name">{e(self.name(lang, c))}</span>'
            f'<span class="oc-sym">{c["sym"]}</span><span class="num oc-price" data-p="{c["sym"]}.price">—</span>'
            f'<span class="num oc-chg" data-p="{c["sym"]}.change">—</span></a></li>'
            for c in COINS if c is not coin)
        faq_html = "\n".join(f'''        <details class="faq-item">
          <summary>{e(q)}</summary>
          <p>{e(a)}</p>
        </details>''' for q, a in faq)
        body = f'''  <main class="prices-page" id="main">
    <div class="wrap">
{self.crumbs(lang, coin)}
      <section class="price-hero" data-prices data-coin="{sym}" aria-labelledby="price-h1">
        <div class="price-hero-main">
          <div class="price-id">{self.coin_badge(coin, 40)}<span class="price-sym">{sym}</span></div>
          <h1 id="price-h1">{e(self.t(lang, "coin_h1", coin))}</h1>
          <p class="price-lead">{e(self.t(lang, "coin_lead", coin))}</p>
          <div class="price-now">
            <span class="price-val" data-p="{sym}.price">—</span>
            <span class="price-chg" data-p="{sym}.change">—</span>
          </div>
          <p class="price-cap">{e(s["avg_label"])} · {e(s["change_label"])}</p>
          {self.updated_html(lang)}
        </div>
        <figure class="price-chart" data-chart="{sym}" data-first="{coin["since"]}">
{self.period_tabs(lang, ["24h", "7d", "30d", "90d", "1y", "all"])}
          <div class="chart-box">
            {self.spark_svg(sym, 600, 160, "spark-lg", ea(self.t(lang, "chart_alt", coin)))}
            <span class="chart-hi num" aria-hidden="true"></span><span class="chart-lo num" aria-hidden="true"></span>
            <div class="chart-tip" hidden></div>
          </div>
          <figcaption class="chart-sum" aria-live="polite">{e(s["col_chart"])}</figcaption>
        </figure>
        <dl class="price-stats">
          <div><dt>{e(s["high"])}</dt><dd class="num" data-p="{sym}.high">—</dd></div>
          <div><dt>{e(s["low"])}</dt><dd class="num" data-p="{sym}.low">—</dd></div>
          <div><dt>{e(s["volume"])}</dt><dd class="num" data-p="{sym}.vol">—</dd></div>
          <div><dt>{e(s["spread"])}</dt><dd class="num" data-p="{sym}.spread">—</dd></div>
        </dl>
{B.share_html(lang, url, og_title)}      </section>

{self.tools_html(lang, coin)}
      <section class="price-section" aria-labelledby="ex-h">
        <h2 id="ex-h">{e(self.t(lang, "h2_exchanges", coin))}</h2>
{self.exchange_table(lang, coin)}{self.notes_html(lang)}      </section>

{self.guides_html(lang)}{self.news_html(lang, coin)}
      <div class="price-prose">
        <h2>{e(self.t(lang, "h2_about", coin))}</h2>
        <p>{e(s["coins"][sym]["about"])}</p>
        <h2>{e(s["h2_why"])}</h2>
        <p>{e(s["why"])}</p>
        <h2>{e(s["h2_faq"])}</h2>
{faq_html}
      </div>

      <section class="price-section" aria-labelledby="other-h">
        <h2 id="other-h">{e(s["h2_other"])}</h2>
        <ul class="other-coins" data-prices>
{others}
        </ul>
        <p class="price-more"><a href="{self.path(lang)}">{e(s["all_prices"])}</a></p>
      </section>

      <aside class="disclosure price-disclosure">{B.Page(lang).inline(s["not_advice"])}</aside>

{B.newsletter_box_html(lang, self.path(lang, slug))}
    </div>
  </main>
'''
        return "\n".join([head, B.header_html(lang, "prices", slug), body, B.footer_html(lang, "prices", slug)])

    def t_str(self, lang: str, text: str, coin: dict) -> str:
        s = self.S[lang]
        kw = {"name": s["coins"][coin["sym"]]["name"], "sym": coin["sym"]}
        for k, val in s["coins"][coin["sym"]].items():
            if k not in ("name", "about"):
                kw.setdefault(k, val)
        return fill(text, kw)

    # ------------------------------------------------------------------ hub page
    def hub_page(self, lang: str) -> str:
        B = self.B
        s = self.S[lang]
        e = B.esc
        url = self.url(lang)
        rows = []
        for c in COINS:
            sym = c["sym"]
            rows.append(f'''          <tr class="row-link" data-href="{self.path(lang, c["slug"])}" data-coin="{e(self.search_terms(lang, c))}">
            <th scope="row"><a class="coin-link" href="{self.path(lang, c["slug"])}">{self.coin_badge(c)}<span class="cl-name">{e(self.name(lang, c))}</span><span class="cl-sym">{sym}</span></a></th>
            <td class="num price-cell" data-p="{sym}.price">—</td>
            <td class="num" data-p="{sym}.change" data-pchg="{sym}">—</td>
            <td class="num hide-sm range"><span data-p="{sym}.low">—</span> – <span data-p="{sym}.high">—</span></td>
            <td class="num hide-md" data-p="{sym}.vol">—</td>
            <td class="chart-cell hide-sm">{self.spark_svg(sym, 120, 32, "spark-sm")}</td>
          </tr>''')
        mrows = []
        for c in COINS:
            sym = c["sym"]
            cells = "".join(f'<td class="num" data-row="{sym}.{x["id"]}" data-p="{sym}.{x["id"]}.price">—</td>' for x in EXCHANGES)
            mrows.append(f'          <tr class="row-link" data-href="{self.path(lang, c["slug"])}"><th scope="row"><a href="{self.path(lang, c["slug"])}">{sym}</a></th>{cells}</tr>')
        ex_head = "".join(f'<th scope="col" class="num">{e(x["name"])}</th>' for x in EXCHANGES)
        ld = [
            {"@context": "https://schema.org", "@type": "CollectionPage", "name": s["hub_og_title"], "headline": s["hub_h1"],
             "description": s["hub_desc"], "url": url, "inLanguage": B.LANG[lang]["hreflang"],
             "isPartOf": {"@type": "WebSite", "name": "PlainBTC", "url": B.SITE + "/"}, "publisher": B.org_publisher(),
             "mainEntity": {"@type": "ItemList", "itemListElement": [
                 {"@type": "ListItem", "position": i + 1, "name": self.t(lang, "coin_og_title", c), "url": self.url(lang, c["slug"])}
                 for i, c in enumerate(COINS)]}},
            self.breadcrumb_ld(lang, None),
        ]
        head = self.head(lang, "", s["hub_title"], s["hub_desc"], s["hub_og_title"], s["hub_live"], "\n".join(B.jsonld(x) for x in ld))
        body = f'''  <main class="prices-page" id="main">
    <div class="wrap">
{self.crumbs(lang, None)}
      <section class="price-hero price-hero-hub" data-prices aria-labelledby="price-h1">
        <div class="price-hero-main">
          <h1 id="price-h1">{e(s["hub_h1"])}</h1>
          <p class="price-lead">{e(s["hub_lead"])}</p>
          {self.updated_html(lang)}
        </div>
{B.share_html(lang, url, s["hub_og_title"])}      </section>

      <section class="price-section" aria-labelledby="coins-h" data-prices>
        <div class="coins-head">
          <h2 id="coins-h">{e(s["hub_h2_coins"])}</h2>
{self.period_tabs(lang, ["24h", "7d", "30d", "1y"], hub=True)}
          <label class="coin-filter" hidden>
            <svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
            <input type="search" placeholder="{B.esc_attr(s["filter_placeholder"])}" aria-label="{B.esc_attr(s["filter_placeholder"])}" autocomplete="off" spellcheck="false" data-filter="coins">
          </label>
        </div>
        <p class="filter-empty" hidden>{e(s["filter_empty"])}</p>
        <div class="table-scroll">
          <table class="price-table price-table-hub">
            <thead><tr><th scope="col">{e(s["col_coin"])}</th><th scope="col" class="num">{e(s["col_price"])}</th><th scope="col" class="num" data-col="change">{e(s["col_change"])}</th><th scope="col" class="num hide-sm">{e(s["col_range"])}</th><th scope="col" class="num hide-md">{e(s["col_volume"])}</th><th scope="col" class="hide-sm" data-col="chart">{e(s["col_chart"])}</th></tr></thead>
            <tbody>
{chr(10).join(rows)}
            </tbody>
          </table>
        </div>
      </section>

      <section class="price-section" aria-labelledby="matrix-h" data-prices>
        <h2 id="matrix-h">{e(s["hub_h2_matrix"])}</h2>
        <div class="table-scroll">
          <table class="price-table price-matrix">
            <thead><tr><th scope="col">{e(s["col_coin"])}</th>{ex_head}</tr></thead>
            <tbody>
{chr(10).join(mrows)}
            </tbody>
          </table>
        </div>
{self.notes_html(lang)}      </section>

      <div class="price-prose">
        <h2>{e(s["h2_why"])}</h2>
        <p>{e(s["why"])}</p>
      </div>

      <aside class="disclosure price-disclosure">{B.Page(lang).inline(s["not_advice"])}</aside>

{B.newsletter_box_html(lang, self.path(lang))}
    </div>
  </main>
'''
        return "\n".join([head, B.header_html(lang, "prices", ""), body, B.footer_html(lang, "prices", "")])

    # ------------------------------------------------------------------ price history (charts, compare, one day)
    def history_attrs(self, lang: str) -> str:
        """Localized words the history script needs, as data attributes on the element it drives."""
        s = self.S[lang]
        ea = self.B.esc_attr
        keys = ["per_24h", "per_7d", "per_30d", "per_90d", "per_1y", "per_all", "sum_tpl", "min_label", "max_label",
                "loading", "load_error", "out_change", "out_open", "out_close", "out_high", "out_low", "out_note",
                "out_today", "bad_dates"]
        return " ".join(f'data-t-{k.replace("_", "-")}="{ea(s[k])}"' for k in keys)

    def period_tabs(self, lang: str, ranges: list[str], hub: bool = False) -> str:
        s = self.S[lang]
        e, ea = self.B.esc, self.B.esc_attr
        btns = "".join(f'<button type="button" role="tab" data-range="{r}" aria-selected="{str(r == "24h").lower()}">{e(s["p_" + r])}</button>'
                       for r in ranges)
        cls = "period-tabs period-tabs-hub" if hub else "period-tabs"
        return f'          <div class="{cls}" role="tablist" aria-label="{ea(s["period_label"])}" {self.history_attrs(lang)}>{btns}</div>'

    def tools_html(self, lang: str, coin: dict) -> str:
        s = self.S[lang]
        e, ea = self.B.esc, self.B.esc_attr
        sym = coin["sym"]
        first = coin["since"]
        today = self.B.date.today().isoformat()
        lead = self.t(lang, "compare_lead", coin, first=self.B.fmt_date(lang, first))
        return f'''      <section class="price-section price-tools" aria-labelledby="cmp-h" data-tools="{sym}" data-first="{first}" {self.history_attrs(lang)}>
        <h2 id="cmp-h">{e(self.t(lang, "h2_compare", coin))}</h2>
        <p class="price-note tools-lead">{e(lead)}</p>
        <div class="tools-grid">
          <form class="tool-card" data-tool="compare">
            <h3>{e(s["compare_title"])}</h3>
            <div class="tool-fields">
              <label><span>{e(s["from_label"])}</span><input type="date" name="from" min="{first}" max="{today}" required></label>
              <label><span>{e(s["to_label"])}</span><input type="date" name="to" min="{first}" max="{today}" required></label>
            </div>
            <button type="submit" class="btn btn-primary">{e(s["compare_btn"])}</button>
            <div class="tool-out" aria-live="polite"></div>
          </form>
          <form class="tool-card" data-tool="day">
            <h3>{e(self.t(lang, "day_title", coin))}</h3>
            <div class="tool-fields">
              <label><span>{e(s["day_label"])}</span><input type="date" name="day" min="{first}" max="{today}" required></label>
            </div>
            <button type="submit" class="btn btn-primary">{e(s["day_btn"])}</button>
            <div class="tool-out" aria-live="polite"></div>
          </form>
        </div>
      </section>
'''

    # ------------------------------------------------------------------ search + home strip
    def search_terms(self, lang: str, coin: dict) -> str:
        """Everything a reader may type for a coin: ticker, names in all languages, aliases."""
        terms = [coin["sym"], coin["slug"]] + coin.get("aliases", []) + coin["match"]
        terms += [self.S[l]["coins"][coin["sym"]]["name"] for l in self.langs]
        seen, out = set(), []
        for t in terms:
            k = t.lower()
            if k not in seen:
                seen.add(k)
                out.append(k)
        return " ".join(out)

    def search_coins(self, lang: str) -> list[dict]:
        return [{"s": c["sym"], "n": self.name(lang, c), "u": self.path(lang, c["slug"]), "l": c["logo"],
                 "a": self.search_terms(lang, c), "m": c["match"]} for c in COINS]

    def home_strip(self, lang: str) -> str:
        if lang not in self.S:
            return ""
        s = self.S[lang]
        e, ea = self.B.esc, self.B.esc_attr
        items = "".join(
            f'<li><a href="{self.path(lang, c["slug"])}" title="{ea(self.t(lang, "coin_og_title", c))}">{self.coin_badge(c, 20)}'
            f'<span class="ps-sym">{c["sym"]}</span><span class="ps-price" data-p="{c["sym"]}.price">—</span>'
            f'<span class="ps-chg" data-p="{c["sym"]}.change">—</span></a></li>'
            for c in COINS)
        return (f'    <section class="price-strip" data-prices aria-label="{ea(s["hub_og_title"])}">\n'
                f'      <div class="wrap price-strip-inner">\n'
                f'        <a class="price-strip-label" href="{self.path(lang)}"><span class="live-dot" aria-hidden="true"></span>{e(s["strip_label"])}</a>\n'
                f'        <ul class="price-strip-list">{items}</ul>\n'
                f'        <a class="price-strip-all" href="{self.path(lang)}">{e(s["all_prices"])}</a>\n'
                f'      </div>\n'
                f'    </section>')

    # ------------------------------------------------------------------ outputs
    def pages(self) -> list[tuple[str, str]]:
        return [(l, slug) for l in self.langs for slug in [""] + [c["slug"] for c in COINS]]

    def build(self) -> int:
        n = 0
        for lang, slug in self.pages():
            html = self.coin_page(lang, BY_SLUG[slug]) if slug else self.hub_page(lang)
            self.B.write(self.file(lang, slug), html)
            n += 1
        return n

    def sitemap_urls(self, lastmod: str) -> list[str]:
        out = []
        for slug in [""] + [c["slug"] for c in COINS]:
            alts = "".join(f'\n    <xhtml:link rel="alternate" hreflang="{h}" href="{u}"/>' for h, u in self.alternates(slug))
            alts += f'\n    <xhtml:link rel="alternate" hreflang="x-default" href="{self.url(self.B.DEFAULT, slug)}"/>'
            alts += f"\n    <image:image>\n      <image:loc>{self.og_image(slug)}</image:loc>\n    </image:image>"
            for lang in self.langs:
                out.append(f"  <url>\n    <loc>{self.url(lang, slug)}</loc>\n    <lastmod>{lastmod}</lastmod>\n"
                           f"    <changefreq>always</changefreq>\n    <priority>{'0.9' if not slug else '0.8'}</priority>{alts}\n  </url>")
        return out

    def llms_lines(self, lang: str, item) -> list[str]:
        if lang not in self.S:
            return []
        s = self.S[lang]
        lines = [item(s["hub_h1"], self.url(lang), s["hub_desc"])]
        lines += [item(self.t(lang, "coin_h1", c), self.url(lang, c["slug"]), self.t(lang, "coin_desc", c)) for c in COINS]
        return lines


BY_SLUG = {c["slug"]: c for c in COINS}


def fill(text: str, kw: dict) -> str:
    """Replace {name}-style placeholders; dotted ones like {BTC.price} are left for the live rewriter."""
    return re.sub(r"\{(\w+)\}", lambda m: str(kw.get(m.group(1), m.group(0))), text)
