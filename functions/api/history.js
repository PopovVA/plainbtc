/**
 * GET /api/history  ->  price history for the /prices pages (see functions/_lib/history.js).
 *   ?sym=BTC&range=24h|7d|30d|90d|1y|all  |  ?sym=BTC&from=YYYY-MM-DD&to=YYYY-MM-DD  |  ?sym=BTC&day=YYYY-MM-DD
 * Answers are cached at the edge: past periods for a week, recent ones for 30 s to 10 min.
 */
import { history, parseQuery, ttl } from "../_lib/history.js";

const base = { "Content-Type": "application/json; charset=utf-8", "Access-Control-Allow-Origin": "*", "X-Robots-Tag": "noindex" };
const json = (obj, status, maxAge) =>
  new Response(JSON.stringify(obj), { status, headers: { ...base, "Cache-Control": maxAge ? `public, max-age=${maxAge}` : "no-store" } });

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
  let data = null;
  try {
    data = await history(q);
  } catch (_) { /* below */ }
  if (!data) return json({ error: "unavailable" }, 503, 0);
  const res = json(data, 200, Math.min(ttl(q), 3600));
  if (cache) {
    const stored = new Response(JSON.stringify(data), { headers: { ...base, "Cache-Control": `public, max-age=${ttl(q)}` } });
    context.waitUntil(cache.put(key, stored).catch(() => {}));
  }
  return res;
}
