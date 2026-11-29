import { getPrices, fmtUsd, fmtPct, fmtVol, sparkPath } from "./_lib/prices.js";

// /prices pages and the home pages (their price strip)
const PRICE_PAGE = /^\/(?:(?:es|pt|fr|de|ru|tr|id|ja|ko)\/)?(?:prices\/([a-z-]+)?)?$/;
const CARD_ID = /^\d{8}-\d{4}$/;

// Send visitors on the bare Pages host (plainbtc.pages.dev) to the real domain,
// so links shared with the old host consolidate onto plainbtc.com.
// Preview hosts like <hash>.plainbtc.pages.dev are left alone.
// On the /prices pages, write live exchange prices into the static HTML (see renderPrices).
export async function onRequest(context) {
  const url = new URL(context.request.url);
  if (url.hostname === "plainbtc.pages.dev" && !url.pathname.startsWith("/api/")) {
    url.hostname = "plainbtc.com";
    return Response.redirect(url.toString(), 301);
  }
  const m = context.request.method === "GET" || context.request.method === "HEAD" ? url.pathname.match(PRICE_PAGE) : null;
  if (!m) return context.next();
  const res = await context.next();
  if (res.status !== 200 || !(res.headers.get("Content-Type") || "").includes("text/html")) return res;
  try {
    return await renderPrices(context, res, url, m[1] || "");
  } catch (_) {
    return res; // the static page still works: site.js fills the numbers in the browser
  }
}

function valueOf(data, key) {
  // key: SYM.field or SYM.exchange.field
  const [sym, a, b] = key.split(".");
  const c = data.coins[sym];
  if (!c) return { raw: null, kind: "usd" };
  if (b) {
    const ex = c.ex[a];
    const raw = ex ? ex[b] : null;
    return { raw, kind: b === "diff" ? "pct" : b === "vol" ? "vol" : b === "pair" ? "text" : "usd" };
  }
  const kind = a === "change" ? "pct" : a === "spread" ? "pct0" : a === "vol" ? "vol" : "usd";
  return { raw: c[a], kind };
}

function format(locale, { raw, kind }) {
  if (kind === "text") return raw || "—";
  if (kind === "pct") return fmtPct(locale, raw);
  if (kind === "pct0") return fmtPct(locale, raw, false);
  if (kind === "vol") return fmtVol(locale, raw);
  return fmtUsd(locale, raw);
}

async function renderPrices(context, res, url, coinSlug) {
  const data = await Promise.race([
    getPrices(context),
    new Promise((r) => setTimeout(() => r(null), 3000)),
  ]);
  if (!data) return res;
  let locale = "en-US";
  const fill = (tpl) => tpl.replace(/\{([A-Z]+(?:\.[a-z_]+){1,2})\}/g, (_, k) => format(locale, valueOf(data, k)));

  // Alert share cards: /prices/bitcoin?card=20261129-1830 uses /assets/og/prices/bitcoin-20261129-1830.jpg
  let cardUrl = "";
  const card = url.searchParams.get("card") || "";
  if (coinSlug && CARD_ID.test(card) && context.env && context.env.ASSETS) {
    const path = `/assets/og/prices/${coinSlug}-${card}.jpg`;
    try {
      const r = await context.env.ASSETS.fetch(new Request(new URL(path, url.origin), { method: "HEAD" }));
      if (r.ok && (r.headers.get("Content-Type") || "").startsWith("image/")) cardUrl = "https://plainbtc.com" + path;
    } catch (_) { /* keep the default card */ }
  }

  const when = new Date(data.ts * 1000);
  const rw = new HTMLRewriter()
    .on("html", { element(e) { locale = e.getAttribute("lang") || "en-US"; if (locale === "en") locale = "en-US"; } })
    .on("meta[data-live]", { element(e) { e.setAttribute("content", fill(e.getAttribute("data-live"))); e.removeAttribute("data-live"); } })
    .on("[data-prices]", { element(e) { e.setAttribute("data-ts", String(data.ts)); e.setAttribute("data-state", data.stale ? "stale" : "live"); } })
    .on("[data-p]", {
      element(e) {
        const key = e.getAttribute("data-p");
        if (key === "ts") {
          e.setAttribute("datetime", when.toISOString());
          e.setInnerContent(new Intl.DateTimeFormat(locale, { hour: "2-digit", minute: "2-digit", timeZone: "UTC", timeZoneName: "short" }).format(when));
          return;
        }
        const v = valueOf(data, key);
        e.setInnerContent(format(locale, v));
        if ((v.kind === "pct") && Number.isFinite(v.raw)) e.setAttribute("data-dir", v.raw > 0.005 ? "up" : v.raw < -0.005 ? "down" : "flat");
      },
    })
    .on("[data-row]", {
      element(e) {
        const [sym, ex] = e.getAttribute("data-row").split(".");
        const ok = data.coins[sym] && data.coins[sym].ex[ex];
        e.setAttribute("data-state", ok ? "live" : "down");
      },
    })
    .on("path[data-spark-line], path[data-spark-area]", {
      element(e) {
        const line = e.hasAttribute("data-spark-line");
        const sym = e.getAttribute(line ? "data-spark-line" : "data-spark-area");
        const c = data.coins[sym];
        if (!c || !c.spark || c.spark.length < 2) return;
        const w = parseFloat(e.getAttribute("data-w") || "120"), h = parseFloat(e.getAttribute("data-h") || "32");
        const p = sparkPath(c.spark, w, h);
        e.setAttribute("d", line ? p.line : p.area);
      },
    })
    .on("[data-spark]", {
      element(e) {
        const c = data.coins[e.getAttribute("data-spark")];
        if (c && c.spark && c.spark.length > 1) e.setAttribute("data-dir", c.spark[c.spark.length - 1] >= c.spark[0] ? "up" : "down");
      },
    });
  if (cardUrl) {
    rw.on('meta[property="og:image"], meta[name="twitter:image"]', { element(e) { e.setAttribute("content", cardUrl); } });
    rw.on('meta[property="og:image:type"]', { element(e) { e.setAttribute("content", "image/jpeg"); } });
  }
  const out = rw.transform(res);
  const h = new Headers(out.headers);
  h.set("Cache-Control", "public, max-age=30");
  return new Response(out.body, { status: out.status, headers: h });
}
