/** POST /api/auth/verify {email, code, lang} -> creates the account on first sign-in, sets the session cookie. */
import { json, lang, validEmail, sameOrigin, sha256, randomHex, now, noDb, sessionCookie, SESSION_DAYS } from "../../_lib/auth.js";

export async function onRequestPost({ request, env }) {
  if (!sameOrigin(request)) return json({ error: "forbidden" }, 403);
  if (!env.DB) return noDb();
  let body = {};
  try { body = await request.json(); } catch (_) { /* empty */ }
  const email = String(body.email || "").trim().toLowerCase();
  const code = String(body.code || "").replace(/\D/g, "");
  if (!validEmail(email) || code.length !== 6) return json({ error: "invalid_code" }, 400);
  const db = env.DB;
  const t = now();
  const row = await db.prepare("SELECT code_hash, expires_at, attempts FROM login_codes WHERE email = ?").bind(email).first();
  if (!row || row.expires_at < t) return json({ error: "expired" }, 400);
  if (row.attempts >= 5) return json({ error: "too_many_attempts" }, 429);
  if ((await sha256(code + "|" + email)) !== row.code_hash) {
    await db.prepare("UPDATE login_codes SET attempts = attempts + 1 WHERE email = ?").bind(email).run();
    return json({ error: "invalid_code", left: 4 - row.attempts }, 400);
  }
  let user = await db.prepare("SELECT id FROM users WHERE email = ?").bind(email).first();
  const stmts = [db.prepare("DELETE FROM login_codes WHERE email = ?").bind(email)];
  let created = false;
  if (!user) {
    user = { id: randomHex(16) };
    created = true;
    stmts.push(db.prepare("INSERT INTO users (id, email, lang, created_at, last_login_at) VALUES (?, ?, ?, ?, ?)").bind(user.id, email, lang(body.lang), t, t));
    stmts.push(db.prepare("INSERT INTO portfolios (id, user_id, name, sort, created_at) VALUES (?, ?, ?, 0, ?)")
      .bind(randomHex(12), user.id, String(body.default_name || "My portfolio").slice(0, 60), t));
  } else {
    stmts.push(db.prepare("UPDATE users SET last_login_at = ? WHERE id = ?").bind(t, user.id));
  }
  const token = randomHex(32);
  stmts.push(db.prepare("INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)")
    .bind(await sha256(token), user.id, t, t + SESSION_DAYS * 86400));
  stmts.push(db.prepare("DELETE FROM sessions WHERE expires_at < ?").bind(t));
  await db.batch(stmts);
  return json({ status: "ok", created }, 200, { "Set-Cookie": sessionCookie(token, SESSION_DAYS * 86400) });
}
