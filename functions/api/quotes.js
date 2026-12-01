/**
 * GET /api/quotes -> { ts, q: { BTC: [last, open24h], ... } } for every coin Coinbase trades against USD
 * (about 400). One Coinbase request (/products/stats), cached ~30 s per Cloudflare location. Used by the portfolio.
 */
const KEY = "https://plainbtc.com/__cache/quotes-v1";
const STABLE = { USD: 1 };

export async function onRequestGet(context) {
  const cache = caches.default;
  const hit = await cache.match(KEY).catch(() => null);
  if (hit) return new Response(hit.body, { headers: hit.headers });
  let data;
  try {
    const r = await fetch("https://api.exchange.coinbase.com/products/stats", {
      headers: { Accept: "application/json", "User-Agent": "PlainBTC-prices/1.0 (+https://plainbtc.com/prices/)" },
      signal: AbortSignal.timeout(6000),
    });
    if (!r.ok) throw new Error("coinbase " + r.status);
    data = await r.json();
  } catch (e) {
    return new Response(JSON.stringify({ error: "unavailable", detail: String(e.message || e).slice(0, 80) }), {
      status: 503, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    });
  }
  const q = {};
  for (const [pair, s] of Object.entries(data)) {
    if (!pair.endsWith("-USD")) continue;
    const st = s && s.stats_24hour;
    const last = st && parseFloat(st.last), open = st && parseFloat(st.open);
    if (last > 0) q[pair.slice(0, -4)] = [last, open > 0 ? open : last];
  }
  for (const [k, v] of Object.entries(STABLE)) if (!q[k]) q[k] = [v, v];
  if (!q.USDC) q.USDC = [1, 1];
  const res = new Response(JSON.stringify({ ts: Math.floor(Date.now() / 1000), q }), {
    headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "public, max-age=20", "X-Robots-Tag": "noindex" },
  });
  context.waitUntil(cache.put(KEY, new Response(res.clone().body, {
    headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "public, max-age=30" },
  })).catch(() => {}));
  return res;
}
