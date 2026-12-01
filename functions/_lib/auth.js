/**
 * Accounts for the portfolio tracker: e-mail + one-time code, sessions in an HttpOnly cookie.
 * Data lives in Cloudflare D1 (binding DB, schema in d1/0001_portfolio.sql). Only hashes of codes and
 * session tokens are stored. The sign-in mail goes out through Resend (secret RESEND_API_KEY).
 */
export const COOKIE = "pb_session";
export const SESSION_DAYS = 90;
const LANGS = new Set(["en", "es", "pt", "fr", "de", "ru", "tr", "id", "ja", "ko"]);
const ORIGINS = new Set(["https://plainbtc.com", "https://www.plainbtc.com"]);

export const now = () => Math.floor(Date.now() / 1000);

export async function sha256(s) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export function randomHex(bytes = 16) {
  const a = new Uint8Array(bytes);
  crypto.getRandomValues(a);
  return [...a].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export function randomCode() {
  const a = new Uint32Array(1);
  crypto.getRandomValues(a);
  return String(a[0] % 1000000).padStart(6, "0");
}

export function json(obj, status = 200, extra = {}) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store", "X-Robots-Tag": "noindex", ...extra },
  });
}

export function lang(v) {
  const l = String(v || "en").toLowerCase().slice(0, 2);
  return LANGS.has(l) ? l : "en";
}

export function validEmail(e) {
  return typeof e === "string" && e.length >= 6 && e.length <= 254 &&
    /^[a-z0-9._%+'-]+@[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*\.[a-z]{2,24}$/.test(e);
}

/* Writes must come from our own pages: same-origin fetch with a JSON body (blocks cross-site form posts). */
export function sameOrigin(request) {
  const url = new URL(request.url);
  const origin = request.headers.get("Origin");
  if (origin && origin !== url.origin && !ORIGINS.has(origin)) return false;
  if (request.method !== "GET" && !(request.headers.get("Content-Type") || "").includes("application/json")) return false;
  return true;
}

export async function ipHash(request) {
  const ip = request.headers.get("CF-Connecting-IP") || "";
  return (await sha256("plainbtc-portfolio|" + ip)).slice(0, 32);
}

export function cookieValue(request, name = COOKIE) {
  const c = request.headers.get("Cookie") || "";
  const m = c.match(new RegExp("(?:^|;\\s*)" + name + "=([a-f0-9]{64})"));
  return m ? m[1] : null;
}

export function sessionCookie(token, maxAge) {
  return `${COOKIE}=${token}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${maxAge}`;
}

/* The signed-in user for this request, or null. */
export async function currentUser(env, request) {
  const tok = cookieValue(request);
  if (!tok || !env.DB) return null;
  const row = await env.DB.prepare(
    "SELECT u.id, u.email, u.lang FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ? AND s.expires_at > ?"
  ).bind(await sha256(tok), now()).first();
  return row || null;
}

export function noDb() {
  return json({ error: "storage_unavailable" }, 503);
}
