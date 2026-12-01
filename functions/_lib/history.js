/**
 * Price history for the /prices pages: candles from Binance (USDT pairs) with Coinbase (USD) for the
 * years before a coin was listed on Binance, and as a fallback when Binance does not answer.
 *
 * Used by GET /api/history:
 *   ?sym=BTC&range=24h|7d|30d|90d|1y|all     preset period ending now
 *   ?sym=BTC&from=2024-01-01&to=2024-06-30   custom period (UTC days, both included)
 *   ?sym=BTC&day=2024-03-01                  one UTC day: open, high, low, close
 */

// First daily candle on each source (checked against the APIs). FIRST_DAY is the earliest date we offer.
const BINANCE_START = { BTC: "2017-08-17", ETH: "2017-08-17", SOL: "2020-08-11", XRP: "2018-05-04", BNB: "2017-11-06",
                        DOGE: "2019-07-05", ADA: "2018-04-17", LTC: "2017-12-13" };
const COINBASE_START = { BTC: "2015-07-20", ETH: "2016-05-18", LTC: "2016-08-17" };
export const FIRST_DAY = Object.fromEntries(Object.keys(BINANCE_START).map((s) => [s, COINBASE_START[s] || BINANCE_START[s]]));
// Any other coin (portfolio tracker): Binance, else OKX, else Coinbase, from Coinbase's first day; sources
// simply return what they have.
const ANY_FIRST = "2015-07-20";
const firstDay = (sym) => FIRST_DAY[sym] || ANY_FIRST;

const DAY = 86400000;
const PRESETS = { "24h": DAY, "7d": 7 * DAY, "30d": 30 * DAY, "90d": 90 * DAY, "1y": 365 * DAY };
const INTERVALS = [ // [max span, binance interval, ms per candle, coinbase granularity (s)]
  [1.5 * DAY, "5m", 300000, 300],
  [8 * DAY, "1h", 3600000, 3600],
  [35 * DAY, "4h", 14400000, 21600],
  [5000 * DAY, "1d", DAY, 86400], // daily closes even for "all", so a chart matches the compare tool
  [Infinity, "1w", 7 * DAY, 86400],
];
const TIMEOUT = 5000;

const dayMs = (iso) => Date.parse(iso + "T00:00:00Z");
const isoDay = (ms) => new Date(ms).toISOString().slice(0, 10);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function getJSON(url, timeout = TIMEOUT, retries = 1) {
  for (let i = 0; ; i++) {
    const r = await fetch(url, {
      headers: { Accept: "application/json", "User-Agent": "PlainBTC-prices/1.0 (+https://plainbtc.com/prices/)" },
      signal: AbortSignal.timeout(timeout),
    });
    if (r.status === 429 && i < retries) { await sleep(700); continue; } // shared Cloudflare IPs hit rate limits
    if (!r.ok) throw new Error(`${new URL(url).hostname} ${r.status}`);
    return r.json();
  }
}

// Binance blocks some regions, including Cloudflare locations that serve US readers. After a failure we skip it
// for 10 minutes instead of waiting for a timeout on every request.
let binanceDownUntil = 0;

/* candles: [openTimeMs, open, high, low, close] ascending */
async function binance(sym, interval, start, end) {
  if (Date.now() < binanceDownUntil) throw new Error("binance skipped");
  try {
    return await binancePages(sym, interval, start, end);
  } catch (e) {
    binanceDownUntil = Date.now() + 600000;
    throw e;
  }
}

async function binancePages(sym, interval, start, end) {
  const out = [];
  let from = start;
  for (let page = 0; page < 8 && from < end; page++) {
    const k = await getJSON(`https://data-api.binance.vision/api/v3/klines?symbol=${sym}USDT&interval=${interval}&startTime=${from}&endTime=${end}&limit=1000`, 2500, 0);
    if (!k.length) break;
    for (const r of k) out.push([r[0], +r[1], +r[2], +r[3], +r[4]]);
    from = k[k.length - 1][0] + 1;
    if (k.length < 1000) break;
  }
  return out;
}

/* OKX: reachable from Cloudflare and generous with rate limits. history-candles pages backwards, 100 per page. */
const OKX_BAR = { "5m": "5m", "1h": "1H", "4h": "4H", "1d": "1Dutc", "1w": "1Wutc" };
const OKX_MS = { "5m": 300000, "1h": 3600000, "4h": 14400000, "1d": DAY, "1w": 7 * DAY };
async function okx(sym, interval, start, end) {
  const out = [];
  // A period that ends now and fits in 300 candles: one request to /market/candles (the recent-data endpoint,
  // with a looser rate limit than history-candles, which matters on Cloudflare's shared IPs).
  if (Date.now() - end < 120000 && (end - start) / OKX_MS[interval] <= 299) {
    const j = await getJSON(`https://www.okx.com/api/v5/market/candles?instId=${sym}-USDT&bar=${OKX_BAR[interval]}&limit=300`, TIMEOUT, 1);
    if (j && j.code && j.code !== "0") throw new Error("okx " + j.code + " " + (j.msg || ""));
    for (const r of (j && j.data) || []) { const t = +r[0]; if (t >= start && t <= end) out.push([t, +r[1], +r[2], +r[3], +r[4]]); }
    out.sort((a, b) => a[0] - b[0]);
    return out;
  }
  let after = end + 1;
  for (let page = 0; page < 8; page++) {
    const j = await getJSON(`https://www.okx.com/api/v5/market/history-candles?instId=${sym}-USDT&bar=${OKX_BAR[interval]}&limit=100&after=${after}`, TIMEOUT, 1);
    if (j && j.code && j.code !== "0") throw new Error("okx " + j.code + " " + (j.msg || ""));
    const rows = (j && j.data) || [];
    if (!rows.length) break;
    for (const r of rows) { const t = +r[0]; if (t >= start && t <= end) out.push([t, +r[1], +r[2], +r[3], +r[4]]); }
    const oldest = +rows[rows.length - 1][0];
    if (oldest <= start || rows.length < 100) break;
    after = oldest;
  }
  out.sort((a, b) => a[0] - b[0]);
  return out;
}

async function coinbase(sym, gran, start, end) {
  const out = [];
  // At most 300 candles per request, and both ends count: ask for 299 intervals at a time.
  const step = gran * 1000 * 299;
  const urls = [];
  for (let a = start; a < end && urls.length < 16; a += step + gran * 1000) {
    const b = Math.min(end, a + step);
    urls.push(`https://api.exchange.coinbase.com/products/${sym}-USD/candles?granularity=${gran}&start=${new Date(a).toISOString()}&end=${new Date(b).toISOString()}`);
  }
  // three requests at a time keeps us under Coinbase's public rate limit
  for (let i = 0; i < urls.length; i += 3) {
    const pages = await Promise.all(urls.slice(i, i + 3).map((u) => getJSON(u, TIMEOUT, 1)));
    for (const rows of pages) {
      if (!Array.isArray(rows)) throw new Error("coinbase " + JSON.stringify(rows).slice(0, 80));
      for (const r of rows) out.push([r[0] * 1000, r[3], r[2], r[1], r[4]]);
    }
  }
  out.sort((x, y) => x[0] - y[0]);
  return out.filter((c, i) => i === 0 || c[0] !== out[i - 1][0]);
}

function weekly(daily) {
  // Coinbase has no weekly candles: fold daily ones into weeks starting on Monday (like Binance).
  const out = [];
  for (const c of daily) {
    const d = new Date(c[0]);
    const monday = c[0] - ((d.getUTCDay() + 6) % 7) * DAY;
    const w = out[out.length - 1];
    if (w && w[0] === monday) { w[2] = Math.max(w[2], c[2]); w[3] = Math.min(w[3], c[3]); w[4] = c[4]; }
    else out.push([monday, c[1], c[2], c[3], c[4]]);
  }
  return out;
}

/* Daily periods read the committed daily history (assets/history/<sym>.json, tools/update_history.py) and only
   ask an exchange for the days after the file ends: one request instead of ten or more for "all time". */
async function candles(sym, start, end, pick, loadDaily) {
  const [, interval] = pick;
  if ((interval === "1d" || interval === "1w") && loadDaily) {
    let st = null;
    try { st = await loadDaily(sym); } catch (_) { /* fall back to the exchanges */ }
    if (st && Array.isArray(st.d) && st.d.length) {
      const lastDay = st.d[st.d.length - 1][0] * 1000;
      let rows = [];
      for (const r of st.d) { const t = r[0] * 1000; if (t >= start && t <= end) rows.push([t, r[1], r[2], r[3], r[4]]); }
      const sources = rows.length ? st.src.slice() : [];
      const tailFrom = Math.max(start, lastDay + DAY);
      if (end >= tailFrom) {
        try {
          const tail = await liveCandles(sym, tailFrom, end, INTERVALS.find((i) => i[1] === "1d"));
          rows = rows.concat(tail.all.filter((c) => c[0] > lastDay));
          tail.sources.forEach((x) => { if (!sources.includes(x)) sources.push(x); });
        } catch (_) { /* the committed history is still a full answer, a day or two short */ }
      }
      if (rows.length) return { all: interval === "1w" ? weekly(rows) : rows, sources };
    }
  }
  return liveCandles(sym, start, end, pick);
}

async function liveCandles(sym, start, end, pick) {
  const [, interval, , gran] = pick;
  const bStart = BINANCE_START[sym] ? dayMs(BINANCE_START[sym]) : 0;
  const sources = [];
  let early = [], main = [];
  if (start < bStart && COINBASE_START[sym]) {
    const cb = await coinbase(sym, gran, Math.max(start, dayMs(COINBASE_START[sym])), Math.min(end, bStart));
    early = interval === "1w" ? weekly(cb) : cb;
    if (early.length) sources.push("Coinbase");
  }
  if (end > bStart) {
    const from = Math.max(start, bStart);
    // Binance, else OKX, else Coinbase (Binance is blocked and Coinbase rate-limited at some Cloudflare locations)
    const errs = [];
    try {
      main = await binance(sym, interval, from, end);
      if (main.length) sources.push("Binance");
    } catch (e) { errs.push(String(e.message || e)); }
    if (!main.length) {
      try {
        main = await okx(sym, interval, from, end);
        if (main.length) sources.push("OKX");
        else errs.push("okx empty");
      } catch (e) { errs.push(String(e.message || e)); }
    }
    if (!main.length) {
      try {
        const cb = await coinbase(sym, gran, from, end);
        main = interval === "1w" ? weekly(cb) : cb;
        if (main.length) sources.push("Coinbase");
      } catch (e) {
        errs.push(String(e.message || e));
        throw new Error(errs.join(" | ")); // every source failed: say why, for the 503 detail
      }
    }
  }
  const all = early.concat(main.filter((c) => !early.length || c[0] > early[early.length - 1][0]));
  return { all, sources };
}

function summary(sym, all, sources, extra) {
  if (!all.length) return null;
  // Intraday candles: real highs and lows. Daily/weekly candles: closing prices, because old exchange
  // data has a few broken wicks (a $0.06 bitcoin) that would make the period low meaningless.
  const wicks = extra.interval !== "1d" && extra.interval !== "1w";
  let high = -Infinity, low = Infinity;
  for (const c of all) {
    const h = wicks ? c[2] : c[4], l = wicks ? c[3] : c[4];
    if (h > high) high = h;
    if (l < low) low = l;
  }
  const open = all[0][1], close = all[all.length - 1][4];
  return {
    sym, ...extra, sources,
    open, close, high, low,
    change: ((close - open) / open) * 100,
    change_abs: close - open,
    points: all.map((c) => [c[0], c[4]]),
  };
}

export function parseQuery(params, now = Date.now()) {
  const sym = (params.get("sym") || "").toUpperCase();
  if (!/^[A-Z0-9]{1,12}$/.test(sym)) return { error: "unknown sym" };
  const first = dayMs(firstDay(sym));
  const re = /^\d{4}-\d{2}-\d{2}$/;
  const day = params.get("day");
  if (day) {
    if (!re.test(day)) return { error: "bad day" };
    const s = dayMs(day);
    if (!(s >= first) || s > now) return { error: "day out of range", first: firstDay(sym) };
    return { sym, kind: "day", start: s, end: Math.min(s + DAY - 1, now), key: `day=${day}`, closed: s + DAY < now };
  }
  const from = params.get("from"), to = params.get("to");
  if (from || to) {
    if (!re.test(from || "") || !re.test(to || "")) return { error: "bad from/to" };
    let s = dayMs(from), e = dayMs(to) + DAY - 1;
    if (s > e) [s, e] = [dayMs(to), dayMs(from) + DAY - 1];
    s = Math.max(s, first);
    e = Math.min(e, now);
    if (s >= e) return { error: "range out of range", first: firstDay(sym) };
    return { sym, kind: "range", start: s, end: e, key: `from=${isoDay(s)}&to=${isoDay(e)}`, closed: e + DAY < now };
  }
  const range = params.get("range") || "24h";
  if (range !== "all" && !PRESETS[range]) return { error: "bad range" };
  const span = range === "all" ? now - first : PRESETS[range];
  // round "now" to the interval so the edge cache can share one answer for a minute or so
  return { sym, kind: "range", range, start: now - span, end: now, key: `range=${range}`, closed: false };
}

export async function history(q, loadDaily) {
  if (q.kind === "day") {
    const pick = INTERVALS.find((i) => i[1] === "1d");
    const { all, sources } = await candles(q.sym, q.start, q.end, pick, loadDaily);
    const c = all.find((x) => x[0] >= q.start - 1 && x[0] <= q.end) || all[0];
    if (!c) return null;
    return { sym: q.sym, day: isoDay(q.start), open: c[1], high: c[2], low: c[3], close: c[4],
             change: ((c[4] - c[1]) / c[1]) * 100, complete: q.closed, sources, first: firstDay(q.sym) };
  }
  const pick = INTERVALS.find((i) => q.end - q.start <= i[0]);
  const { all, sources } = await candles(q.sym, q.start, q.end, pick, loadDaily);
  return summary(q.sym, all, sources, { interval: pick[1], from: isoDay(q.start), to: isoDay(q.end), range: q.range || null,
                                        first: firstDay(q.sym) });
}

export function ttl(q) {
  if (q.closed) return 7 * 86400;          // the past does not change
  if (q.kind === "day") return 120;
  const span = q.end - q.start;
  return span <= 1.5 * DAY ? 30 : span <= 8 * DAY ? 120 : 600;
}
