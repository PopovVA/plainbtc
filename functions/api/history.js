/**
 * GET /api/history  ->  price history for the /prices pages (see functions/_lib/history.js).
 *   ?sym=BTC&range=24h|7d|30d|90d|1y|all  |  ?sym=BTC&from=YYYY-MM-DD&to=YYYY-MM-DD  |  ?sym=BTC&day=YYYY-MM-DD
 * Answers are cached at the edge: past periods for a week, recent ones for 30 s to 10 min.
 */
import { history, parseQuery, ttl } from "../_lib/history.js";

const base = { "Content-Type": "application/json; charset=utf-8", "Access-Control-Allow-Origin": "*", "X-Robots-Tag": "noindex" };
const json = (obj, status, maxAge) =>
  new Response(JSON.stringify(obj), { status, headers: { ...base, "Cache-Control": maxAge ? `public, max-age=${maxAge}` : "no-store" } });

// committed daily history (assets/history/<sym>.json), kept per isolate for an hour
const daily = {};
function dailyLoader(context) {
  return async (sym) => {
    const hit = daily[sym];
    if (hit && Date.now() - hit.at < 3600000) return hit.data;
    const r = await context.env.ASSETS.fetch(new URL(`/assets/history/${sym.toLowerCase()}.json`, context.request.url));
    if (!r.ok) throw new Error("history file " + r.status);
    const data = await r.json();
    daily[sym] = { at: Date.now(), data };
    return data;
  };
}

export async function onRequestGet(context) {
  const url = new URL(context.request.url);
  const q = parseQuery(url.searchParams);
  if (q.error) return json(q, 400, 0);
  const key = new Request(`https://plainbtc.com/__cache/history-v1?sym=${q.sym}&${q.key}`);
  const cache = typeof caches !== "undefined" ? caches.default : null;
  if (cache) {
    const hit = await cache.match(key).catch(() => null);
    if (hit) return new Response(hit.body, { headers: { ...base, "Cache-Control": hit.headers.get("Cache-Control") || "public, max-age=60" } });
  }
  let data = null, why = "";
  try {
    data = await history(q, context.env && context.env.ASSETS ? dailyLoader(context) : null);
  } catch (e) {
    why = String((e && e.message) || e).slice(0, 120); // e.g. "api.exchange.coinbase.com 429", to diagnose from outside
  }
  if (!data) return json({ error: "unavailable", detail: why }, 503, 0);
  const res = json(data, 200, Math.min(ttl(q), 3600));
  if (cache) {
    const stored = new Response(JSON.stringify(data), { headers: { ...base, "Cache-Control": `public, max-age=${ttl(q)}` } });
    context.waitUntil(cache.put(key, stored).catch(() => {}));
  }
  return res;
}
