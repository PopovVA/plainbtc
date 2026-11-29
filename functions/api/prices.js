/**
 * GET /api/prices  ->  live prices for the /prices pages (see functions/_lib/prices.js).
 * Public, read-only, cached ~30 s per Cloudflare location.
 */
import { getPrices } from "../_lib/prices.js";

const headers = {
  "Content-Type": "application/json; charset=utf-8",
  "Cache-Control": "public, max-age=15, s-maxage=15",
  "Access-Control-Allow-Origin": "*",
  "X-Robots-Tag": "noindex",
};

export async function onRequestGet(context) {
  const data = await getPrices(context);
  if (!data) {
    return new Response(JSON.stringify({ error: "unavailable" }), { status: 503, headers: { ...headers, "Cache-Control": "no-store" } });
  }
  return new Response(JSON.stringify(data), { headers });
}
