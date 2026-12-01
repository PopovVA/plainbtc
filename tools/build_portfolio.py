#!/usr/bin/env python3
"""The /portfolio page (crypto portfolio tracker) in all 10 languages. Called by tools/build_i18n.py.

The page is static and indexable (title, description, features, how to import, FAQ, JSON-LD); the tracker
itself is assets/portfolio.js, which talks to functions/api/{auth,portfolio,quotes,history}.
Text: i18n/portfolio/<lang>.json ("app" holds the interface words, embedded as JSON for the script).
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Portfolio:
    def __init__(self, B):
        self.B = B
        self.S = {}
        for l in B.LANGS:
            f = ROOT / "i18n/portfolio" / f"{l['code']}.json"
            if f.exists() and l["code"] in B.STR:
                self.S[l["code"]] = json.loads(f.read_text(encoding="utf-8"))
        self.langs = [l["code"] for l in B.LANGS if l["code"] in self.S]

    def path(self, lang: str) -> str:
        return f"{self.B.pre(lang)}/portfolio/"

    def url(self, lang: str) -> str:
        return self.B.abs_url(self.path(lang))

    def file(self, lang: str) -> Path:
        return (ROOT if lang == self.B.DEFAULT else ROOT / lang) / "portfolio" / "index.html"

    def og_image(self) -> str:
        return f"{self.B.SITE}/assets/og/portfolio.jpg"

    def validate(self) -> list[str]:
        errs = []
        base = self.S.get(self.B.DEFAULT, {})
        for code, s in self.S.items():
            miss = sorted(set(base) - set(s)) + sorted("app." + k for k in set(base.get("app", {})) - set(s.get("app", {})))
            if miss:
                errs.append(f"[portfolio/{code}] missing keys: {miss}")
            for k in ("features", "how", "faq"):
                if len(s.get(k, [])) != len(base.get(k, [])):
                    errs.append(f"[portfolio/{code}] {k} must have {len(base.get(k, []))} entries")
        if not (ROOT / "assets/og/portfolio.jpg").exists():
            errs.append("[portfolio] missing preview assets/og/portfolio.jpg (python3 tools/make_price_card.py --portfolio)")
        return errs

    def page(self, lang: str) -> str:
        B = self.B
        s = self.S[lang]
        e, ea = B.esc, B.esc_attr
        url = self.url(lang)
        a = B.LANG[lang]
        alts = "\n".join(f'  <link rel="alternate" hreflang="{B.LANG[l]["hreflang"]}" href="{self.url(l)}">' for l in self.langs)
        alts += f'\n  <link rel="alternate" hreflang="x-default" href="{self.url(B.DEFAULT)}">'
        alts += "".join(f'\n  <meta property="og:locale:alternate" content="{B.LANG[l]["locale"]}">' for l in self.langs if l != lang)
        ld = [
            {"@context": "https://schema.org", "@type": "WebApplication", "name": s["og_title"], "url": url, "description": s["desc"],
             "applicationCategory": "FinanceApplication", "operatingSystem": "Any", "inLanguage": a["hreflang"],
             "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}, "publisher": B.org_publisher(),
             "isPartOf": {"@type": "WebSite", "name": "PlainBTC", "url": B.SITE + "/"}},
            {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "PlainBTC", "item": B.abs_url(B.pre(lang) + "/")},
                {"@type": "ListItem", "position": 2, "name": s["nav"], "item": url}]},
            {"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": a["hreflang"],
             "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": ans}} for q, ans in s["faq"]]},
        ]
        image = self.og_image()
        head = f'''<!DOCTYPE html>
<html lang="{a['hreflang']}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="{B.ROBOTS}">
{B.assets_block(lang)}
  <link rel="alternate" type="application/rss+xml" title="PlainBTC RSS ({ea(a['name'])})" href="{B.pre(lang)}/feed.xml">
  <title>{e(s["title"])} | PlainBTC</title>
  <meta name="description" content="{ea(s["desc"])}">
  <link rel="canonical" href="{url}">
{alts}
{B.og_tags(lang, s["og_title"], s["desc"], url, "website", image, s["og_title"])}
{chr(10).join(B.jsonld(x) for x in ld)}
</head>'''
        feats = "\n".join(f'          <li><strong>{e(t)}</strong><span>{e(d)}</span></li>' for t, d in s["features"])
        how = "\n".join(f'          <li>{e(x)}</li>' for x in s["how"])
        faq = "\n".join(f'''        <details class="faq-item">
          <summary>{e(q)}</summary>
          <p>{e(ans)}</p>
        </details>''' for q, ans in s["faq"])
        strings = json.dumps(s["app"], ensure_ascii=False).replace("</", "<\\/")
        body = f'''  <main class="prices-page portfolio-page" id="main">
    <div class="wrap">
{B.crumbs_html(lang, [("PlainBTC", B.pre(lang) + "/")], s["nav"])}
      <header class="pf-hero">
        <h1>{e(s["h1"])}</h1>
        <p class="price-lead">{e(s["lead"])}</p>
      </header>
      <div id="pf-app" class="pf-app" aria-live="polite"><p class="pf-muted pf-loading">…</p></div>
      <noscript><p class="disclosure">JavaScript is required for the portfolio tracker.</p></noscript>
      <script type="application/json" id="pf-strings">{strings}</script>
      <section class="price-section pf-features" aria-label="{ea(s["og_title"])}">
        <ul class="pf-feature-list">
{feats}
        </ul>
      </section>
      <div class="price-prose">
        <h2>{e(s["h2_how"])}</h2>
        <ol class="pf-how">
{how}
        </ol>
        <h2>{e(s["h2_faq"])}</h2>
{faq}
      </div>
      <aside class="disclosure price-disclosure">{B.Page(lang).inline(s["not_advice"])}</aside>
    </div>
  </main>
  <script src="{B.PORTFOLIO_JS}" defer></script>
'''
        return "\n".join([head, B.header_html(lang, "portfolio", ""), body, B.footer_html(lang, "portfolio", "")])

    def build(self) -> int:
        for lang in self.langs:
            self.B.write(self.file(lang), self.page(lang))
        return len(self.langs)

    def sitemap_urls(self, lastmod: str) -> list[str]:
        B = self.B
        alts = "".join(f'\n    <xhtml:link rel="alternate" hreflang="{B.LANG[l]["hreflang"]}" href="{self.url(l)}"/>' for l in self.langs)
        alts += f'\n    <xhtml:link rel="alternate" hreflang="x-default" href="{self.url(B.DEFAULT)}"/>'
        return [f"  <url>\n    <loc>{self.url(l)}</loc>\n    <lastmod>{lastmod}</lastmod>\n    <changefreq>weekly</changefreq>\n"
                f"    <priority>0.8</priority>{alts}\n  </url>" for l in self.langs]

    def llms_lines(self, lang: str, item) -> list[str]:
        if lang not in self.S:
            return []
        s = self.S[lang]
        return [item(s["h1"], self.url(lang), s["desc"])]
