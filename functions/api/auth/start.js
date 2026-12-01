/** POST /api/auth/start {email, lang} -> mails a 6-digit sign-in code. Always "ok" for a valid address. */
import { json, lang, validEmail, sameOrigin, ipHash, sha256, randomCode, now, noDb } from "../../_lib/auth.js";
import { sendCode } from "../../_lib/portfolio_mail.js";

export async function onRequestPost({ request, env }) {
  if (!sameOrigin(request)) return json({ error: "forbidden" }, 403);
  if (!env.DB) return noDb();
  if (!env.RESEND_API_KEY) return json({ error: "mail_not_configured" }, 503);
  let body = {};
  try { body = await request.json(); } catch (_) { /* empty */ }
  const email = String(body.email || "").trim().toLowerCase();
  if (!validEmail(email)) return json({ error: "invalid_email" }, 400);
  const l = lang(body.lang);
  const t = now();
  const ip = await ipHash(request);
  const eh = (await sha256("e|" + email)).slice(0, 32);
  const db = env.DB;
  await db.prepare("DELETE FROM code_log WHERE ts < ?").bind(t - 86400).run();
  const counts = await db.prepare(
    "SELECT SUM(ip_hash = ?) AS ip, SUM(email_hash = ?) AS em, COUNT(*) AS all_n FROM code_log WHERE ts > ?"
  ).bind(ip, eh, t - 3600).first();
  if ((counts.ip || 0) >= 10 || (counts.em || 0) >= 5 || (counts.all_n || 0) >= 500) return json({ error: "rate_limited" }, 429);
  const prev = await db.prepare("SELECT sent_at FROM login_codes WHERE email = ?").bind(email).first();
  if (prev && t - prev.sent_at < 45) return json({ error: "too_soon", wait: 45 - (t - prev.sent_at) }, 429);
  const code = randomCode();
  await db.batch([
    db.prepare("INSERT INTO login_codes (email, code_hash, expires_at, attempts, sent_at) VALUES (?, ?, ?, 0, ?) " +
               "ON CONFLICT(email) DO UPDATE SET code_hash = excluded.code_hash, expires_at = excluded.expires_at, attempts = 0, sent_at = excluded.sent_at")
      .bind(email, await sha256(code + "|" + email), t + 600, t),
    db.prepare("INSERT INTO code_log (ip_hash, email_hash, ts) VALUES (?, ?, ?)").bind(ip, eh, t),
  ]);
  const ok = await sendCode(env, email, code, l).catch(() => false);
  if (!ok) return json({ error: "mail_failed" }, 502);
  return json({ status: "ok" });
}
