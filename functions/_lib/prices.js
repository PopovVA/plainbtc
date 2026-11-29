/**
 * Live crypto prices from five big exchanges (public market-data endpoints, no API keys).
 *
 * Used by GET /api/prices (JSON for the browser) and by _middleware.js, which writes the numbers
 * straight into the /prices pages so search engines and link previews see real values.
 *
 * Keep COINS in sync with i18n/prices/coins.json (tools/build_prices.py checks it).
 * Results are cached per Cloudflare location for TTL seconds; if every exchange fails, the last good
 * snapshot (up to STALE_TTL old) is served with stale: true.
 */

export const COINS = [
  { sym: "BTC", kraken: "XBTUSD" },
  { sym: "ETH", kraken: "ETHUSD" },
  { sym: "SOL", kraken: "SOLUSD" },
  { sym: "XRP", kraken: "XRPUSD" },
  { sym: "BNB", kraken: "BNBUSD" },
  { sym: "DOGE", kraken: "XDGUSD" },
  { sym: "ADA", kraken: "ADAUSD" },
  { sym: "LTC", kraken: "LTCUSD" },
];

export const EXCHANGES = ["binance", "coinbase", "kraken", "okx", "bybit"];

const TTL = 30;           // seconds a snapshot is fresh
const STALE_TTL = 3600;   // seconds a snapshot may be served when every exchange fails
const TIMEOUT = 3500;     // ms per exchange request
const CACHE_KEY = "https://plainbtc.com/__cache/prices-v1";
const STALE_KEY = "https://plainbtc.com/__cache/prices-v1-stale";

const num = (v) => {
  const n = typeof v === "number" ? v : parseFloat(v);
  return Number.isFinite(n) && n > 0 ? n : null;
};
const pct = (last, open) => (last && open ? ((last - open) / open) * 100 : null);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function getJSON(url, timeout = TIMEOUT, retries = 0) {
  for (let i = 0; ; i++) {
    const r = await fetch(url, {
      headers: { Accept: "application/json", "User-Agent": "PlainBTC-prices/1.0 (+https://plainbtc.com/prices/)" },
      signal: AbortSignal.timeout(timeout),
      cf: { cacheTtl: 10, cacheEverything: true },
    });
    if (r.status === 429 && i < retries) { await sleep(600); continue; }
    if (!r.ok) throw new Error(`${new URL(url).hostname} ${r.status}`);
    return r.json();
  }
}

// Binance blocks some regions, including Cloudflare locations that serve US readers: after a failure,
// skip it for 10 minutes instead of waiting on it in every snapshot.
let binanceDownUntil = 0;
async function binanceJSON(url) {
  if (Date.now() < binanceDownUntil) throw new Error("binance skipped");
  try {
    return await getJSON(url, 2500);
  } catch (e) {
    binanceDownUntil = Date.now() + 600000;
    throw e;
  }
}

/* Each fetcher returns { SYM: { price, change, high, low, vol, pair } } for the coins it has.
   change is the rolling 24 h change in percent (null where the exchange has no rolling figure),
   vol is the 24 h volume in the quote currency (USD or USDT). */

async function binance() {
  const syms = COINS.map((c) => `"${c.sym}USDT"`).join(",");
  const rows = await binanceJSON(`https://data-api.binance.vision/api/v3/ticker/24hr?symbols=[${encodeURIComponent(syms)}]`);
  const out = {};
  for (const r of rows) {
    const sym = r.symbol.replace(/USDT$/, "");
    const price = num(r.lastPrice);
    if (!price) continue;
    out[sym] = { price, change: parseFloat(r.priceChangePercent), high: num(r.highPrice), low: num(r.lowPrice),
                 vol: num(r.quoteVolume), pair: `${sym}/USDT` };
  }
  return out;
}

async function coinbase() {
  const out = {};
  await Promise.all(COINS.map(async (c) => {
    try {
      const s = await getJSON(`https://api.exchange.coinbase.com/products/${c.sym}-USD/stats`);
      const price = num(s.last);
      if (!price) return;
      out[c.sym] = { price, change: pct(price, num(s.open)), high: num(s.high), low: num(s.low),
                     vol: num(s.volume) ? num(s.volume) * price : null, pair: `${c.sym}/USD` };
    } catch (_) { /* coin missing on this exchange */ }
  }));
  return out;
}

async function kraken() {
  const pairs = COINS.map((c) => c.kraken).join(",");
  const j = await getJSON(`https://api.kraken.com/0/public/Ticker?pair=${pairs}`);
  if (j.error && j.error.length) throw new Error("kraken " + j.error.join(","));
  const out = {};
  const keys = Object.keys(j.result || {});
  for (const c of COINS) {
    // Kraken answers with its own pair names (XXBTZUSD for XBTUSD, XETHZUSD for ETHUSD, ...).
    const base = c.kraken.replace(/USD$/, "");
    const k = keys.find((x) => x === c.kraken || x === `X${base}ZUSD` || (x.startsWith(`X${base}`) && x.endsWith("USD")));
    if (!k) continue;
    const t = j.result[k];
    const price = num(t.c && t.c[0]);
    if (!price) continue;
    // Kraken's ticker has no rolling 24 h open (its "o" is today's 00:00 UTC open), so change stays null.
    out[c.sym] = { price, change: null, high: num(t.h && t.h[1]), low: num(t.l && t.l[1]),
                   vol: num(t.v && t.v[1]) ? num(t.v[1]) * price : null, pair: `${c.sym}/USD` };
  }
  return out;
}

async function okx() {
  const out = {};
  await Promise.all(COINS.map(async (c) => {
    try {
      const j = await getJSON(`https://www.okx.com/api/v5/market/ticker?instId=${c.sym}-USDT`);
      const t = j.data && j.data[0];
      const price = num(t && t.last);
      if (!price) return;
      out[c.sym] = { price, change: pct(price, num(t.open24h)), high: num(t.high24h), low: num(t.low24h),
                     vol: num(t.volCcy24h), pair: `${c.sym}/USDT` };
    } catch (_) { /* skip */ }
  }));
  return out;
}

async function bybit() {
  // one request for all spot tickers: Bybit refuses some regions (Cloudflare's US locations among them),
  // and eight refused requests would only eat into the 50-subrequest budget of a Cloudflare invocation
  const j = await getJSON("https://api.bybit.com/v5/market/tickers?category=spot");
  const list = (j.result && j.result.list) || [];
  const want = new Set(COINS.map((c) => c.sym + "USDT"));
  const out = {};
  for (const t of list) {
    if (!want.has(t.symbol)) continue;
    const sym = t.symbol.replace(/USDT$/, "");
    const price = num(t.lastPrice);
    if (!price) continue;
    const ch = parseFloat(t.price24hPcnt);
    out[sym] = { price, change: Number.isFinite(ch) ? ch * 100 : null, high: num(t.highPrice24h),
                 low: num(t.lowPrice24h), vol: num(t.turnover24h), pair: `${sym}/USDT` };
  }
  return out;
}

/* Hourly closes for the last 24 hours for the sparklines: Binance, else Coinbase, else Kraken.
   They change once an hour, so they are kept for 5 minutes apart from the 30-second price snapshot. */
const SPARK_TTL = 300;
const SPARK_KEY = "https://plainbtc.com/__cache/sparks-v2";
let sparkMemo = null;
let sparkError = ""; // last reason a sparkline failed, shown in the snapshot to diagnose from outside

async function sparkFor(c) {
  // Binance, else OKX, else Coinbase, else Kraken; no retries (every request counts against Cloudflare's
  // 50 subrequests per invocation, and the whole snapshot shares that budget)
  const errs = [];
  try {
    const k = await binanceJSON(`https://data-api.binance.vision/api/v3/klines?symbol=${c.sym}USDT&interval=1h&limit=25`);
    return k.map((r) => parseFloat(r[4])).filter(Number.isFinite);
  } catch (e) { errs.push(String(e.message || e)); }
  try {
    const j = await getJSON(`https://www.okx.com/api/v5/market/candles?instId=${c.sym}-USDT&bar=1H&limit=25`);
    const rows = (j && j.data) || [];
    if (rows.length > 1) return rows.map((r) => parseFloat(r[4])).filter(Number.isFinite).reverse();
    errs.push("okx empty");
  } catch (e) { errs.push(String(e.message || e)); }
  try {
    const end = Date.now(), start = end - 25 * 3600000;
    const rows = await getJSON(`https://api.exchange.coinbase.com/products/${c.sym}-USD/candles?granularity=3600&start=${new Date(start).toISOString()}&end=${new Date(end).toISOString()}`);
    if (Array.isArray(rows) && rows.length > 1) return rows.map((r) => r[4]).reverse();
    errs.push("coinbase " + JSON.stringify(rows).slice(0, 60));
  } catch (e) { errs.push(String(e.message || e)); }
  try {
    const since = Math.floor(Date.now() / 1000) - 25 * 3600;
    const j = await getJSON(`https://api.kraken.com/0/public/OHLC?pair=${c.kraken}&interval=60&since=${since}`);
    const key = Object.keys(j.result || {}).find((x) => x !== "last");
    if (key) return j.result[key].map((r) => parseFloat(r[4])).filter(Number.isFinite).slice(-25);
    errs.push("kraken " + JSON.stringify(j.error || j).slice(0, 60));
  } catch (e) { errs.push(String(e.message || e)); }
  throw new Error(c.sym + ": " + errs.join(" | "));
}

async function sparks() {
  const now = Math.floor(Date.now() / 1000);
  if (sparkMemo && now - sparkMemo.ts < SPARK_TTL) return sparkMemo.data;
  const cache = typeof caches !== "undefined" ? caches.default : null;
  if (cache) {
    try {
      const hit = await cache.match(SPARK_KEY);
      if (hit) { const d = await hit.json(); if (now - d.ts < SPARK_TTL) { sparkMemo = d; return d.data; } }
    } catch (_) { /* refetch */ }
  }
  const out = {};
  // three coins at a time: shared Cloudflare IPs run into the exchanges' rate limits with eight at once
  for (let i = 0; i < COINS.length; i += 3) {
    await Promise.all(COINS.slice(i, i + 3).map(async (c) => {
      try { const s = await sparkFor(c); if (s.length > 1) out[c.sym] = s; } catch (e) { sparkError = String((e && e.message) || e).slice(0, 120); }
    }));
  }
  if (Object.keys(out).length) {
    // a partial set is kept for a minute only, so the missing coins are retried soon
    const ttl = Object.keys(out).length === COINS.length ? SPARK_TTL : 60;
    sparkMemo = { ts: now - (SPARK_TTL - ttl), data: out };
    if (cache) cache.put(SPARK_KEY, new Response(JSON.stringify(sparkMemo), { headers: { "Cache-Control": `max-age=${ttl}` } })).catch(() => {});
  }
  return out;
}

const FETCHERS = { binance, coinbase, kraken, okx, bybit };

const median = (xs) => {
  const v = xs.filter((x) => Number.isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return null;
  const m = Math.floor(v.length / 2);
  return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
};

export async function fetchSnapshot() {
  const ids = Object.keys(FETCHERS);
  const [results, spark] = await Promise.all([
    Promise.allSettled(ids.map((id) => FETCHERS[id]())),
    sparks().catch(() => ({})),
  ]);
  const per = {};
  const down = [];
  results.forEach((r, i) => {
    if (r.status === "fulfilled" && Object.keys(r.value).length) per[ids[i]] = r.value;
    else down.push(ids[i]);
  });
  const coins = {};
  for (const c of COINS) {
    const ex = {};
    for (const id of EXCHANGES) if (per[id] && per[id][c.sym]) ex[id] = per[id][c.sym];
    const rows = Object.values(ex);
    if (!rows.length) continue;
    const prices = rows.map((r) => r.price);
    const price = prices.reduce((a, b) => a + b, 0) / prices.length;
    const max = Math.max(...prices), min = Math.min(...prices);
    for (const r of rows) r.diff = ((r.price - price) / price) * 100;
    const vols = rows.map((r) => r.vol).filter(Number.isFinite);
    coins[c.sym] = {
      price,
      change: median(rows.map((r) => r.change)),
      high: median(rows.map((r) => r.high)),
      low: median(rows.map((r) => r.low)),
      vol: vols.length ? vols.reduce((a, b) => a + b, 0) : null,
      spread: ((max - min) / price) * 100,
      spread_abs: max - min,
      n: rows.length,
      spark: spark[c.sym] || [],
      ex,
    };
  }
  const out = { ts: Math.floor(Date.now() / 1000), coins, down, stale: false };
  if (Object.values(coins).some((c) => !c.spark.length) && sparkError) out.spark_error = sparkError;
  return out;
}

let memo = null; // per-isolate copy, saves a cache round trip on warm requests

export async function getPrices(ctx) {
  const now = Math.floor(Date.now() / 1000);
  if (memo && now - memo.ts < TTL) return memo;
  const cache = typeof caches !== "undefined" ? caches.default : null;
  if (cache) {
    try {
      const hit = await cache.match(CACHE_KEY);
      if (hit) {
        const data = await hit.json();
        if (now - data.ts < TTL + 5) return (memo = data);
      }
    } catch (_) { /* fall through */ }
  }
  let data = null;
  try {
    data = await fetchSnapshot();
  } catch (_) { /* handled below */ }
  if (data && Object.keys(data.coins).length) {
    memo = data;
    if (cache) {
      const body = JSON.stringify(data);
      const put = Promise.all([
        cache.put(CACHE_KEY, new Response(body, { headers: { "Content-Type": "application/json", "Cache-Control": `max-age=${TTL}` } })),
        cache.put(STALE_KEY, new Response(body, { headers: { "Content-Type": "application/json", "Cache-Control": `max-age=${STALE_TTL}` } })),
      ]).catch(() => {});
      if (ctx && ctx.waitUntil) ctx.waitUntil(put); else await put;
    }
    return data;
  }
  if (memo) return { ...memo, stale: true };
  if (cache) {
    try {
      const old = await cache.match(STALE_KEY);
      if (old) return { ...(await old.json()), stale: true };
    } catch (_) { /* none */ }
  }
  return null;
}

/* ---- formatting shared with the HTML rewriter (assets/site.js has the same rules) */

export function decimals(p) {
  return p >= 10 ? 2 : p >= 1 ? 3 : p >= 0.1 ? 4 : 5;
}

export function fmtUsd(locale, p) {
  if (!Number.isFinite(p)) return "—";
  const d = decimals(p);
  return new Intl.NumberFormat(locale, { style: "currency", currency: "USD", currencyDisplay: "narrowSymbol", minimumFractionDigits: d, maximumFractionDigits: d }).format(p);
}

export function fmtPct(locale, v, signed = true) {
  if (!Number.isFinite(v)) return "—";
  return new Intl.NumberFormat(locale, { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2,
                                         signDisplay: signed ? "exceptZero" : "auto" }).format(v / 100);
}

export function fmtVol(locale, v) {
  if (!Number.isFinite(v)) return "—";
  return new Intl.NumberFormat(locale, { style: "currency", currency: "USD", currencyDisplay: "narrowSymbol", notation: "compact", maximumFractionDigits: 2 }).format(v);
}

export function sparkPath(series, w = 120, h = 32) {
  if (!series || series.length < 2) return { line: "", area: "" };
  const lo = Math.min(...series), hi = Math.max(...series);
  const span = hi - lo || 1;
  const pts = series.map((v, i) => [(i / (series.length - 1)) * w, h - 2 - ((v - lo) / span) * (h - 4)]);
  const line = "M" + pts.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join("L");
  return { line, area: `${line}L${w} ${h}L0 ${h}Z` };
}
