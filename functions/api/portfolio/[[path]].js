/**
 * Portfolio API (signed-in users only; data in D1):
 *   GET    /api/portfolio                              -> { user, portfolios, transactions }
 *   POST   /api/portfolio/portfolios         {name}    -> new portfolio
 *   PATCH  /api/portfolio/portfolios/:id     {name}
 *   DELETE /api/portfolio/portfolios/:id               (and its transactions)
 *   POST   /api/portfolio/transactions       {portfolio_id, items:[...]}  -> {added, skipped}  (import or one entry)
 *   PATCH  /api/portfolio/transactions/:id   {...fields}
 *   DELETE /api/portfolio/transactions/:id
 *   DELETE /api/portfolio/coin?portfolio_id=&sym=      every transaction of one coin in one portfolio
 *   DELETE /api/portfolio/account                      the account and all its data
 */
import { json, sameOrigin, currentUser, randomHex, now, noDb, sessionCookie } from "../../_lib/auth.js";

const TYPES = new Set(["buy", "sell", "transfer_in", "transfer_out"]);
const MAX_PORTFOLIOS = 20, MAX_TX = 20000, MAX_BATCH = 2000;

function cleanTx(it) {
  const sym = String(it.sym || "").toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 12);
  const type = String(it.type || "");
  const qty = Number(it.qty), price = Number(it.price || 0), fee = Number(it.fee || 0);
  let ts = Number(it.ts);
  if (!sym || !TYPES.has(type) || !(qty > 0) || !(price >= 0) || !(fee >= 0) || !Number.isFinite(qty)) return null;
  if (!Number.isFinite(ts) || ts < 1230768000 || ts > now() + 86400) return null; // 2009 .. tomorrow
  ts = Math.floor(ts);
  return {
    sym, type, qty, price, fee, ts,
    note: it.note ? String(it.note).slice(0, 300) : null,
    source: it.source ? String(it.source).slice(0, 20) : "manual",
    ext_id: it.ext_id ? String(it.ext_id).slice(0, 120) : null,
  };
}

async function body(request) {
  try { return await request.json(); } catch (_) { return {}; }
}

async function ownPortfolio(db, user, id) {
  return db.prepare("SELECT id FROM portfolios WHERE id = ? AND user_id = ?").bind(String(id || ""), user.id).first();
}

export async function onRequest({ request, env, params }) {
  if (!env.DB) return noDb();
  const db = env.DB;
  const user = await currentUser(env, request);
  if (!user) return json({ error: "unauthorized" }, 401);
  const m = request.method;
  if (m !== "GET" && !sameOrigin(request)) return json({ error: "forbidden" }, 403);
  const path = (params.path || []).join("/");
  const [kind, id] = path.split("/");
  const t = now();

  if (m === "GET" && !kind) {
    const [p, tx] = await db.batch([
      db.prepare("SELECT id, name, sort, created_at FROM portfolios WHERE user_id = ? ORDER BY sort, created_at").bind(user.id),
      db.prepare("SELECT id, portfolio_id, sym, type, qty, price, fee, ts, note, source FROM transactions WHERE user_id = ? ORDER BY ts DESC LIMIT ?").bind(user.id, MAX_TX),
    ]);
    return json({ user: { email: user.email }, portfolios: p.results, transactions: tx.results });
  }

  if (kind === "portfolios") {
    if (m === "POST" && !id) {
      const name = String((await body(request)).name || "").trim().slice(0, 60);
      if (!name) return json({ error: "name_required" }, 400);
      const n = await db.prepare("SELECT COUNT(*) AS n, COALESCE(MAX(sort), 0) AS s FROM portfolios WHERE user_id = ?").bind(user.id).first();
      if (n.n >= MAX_PORTFOLIOS) return json({ error: "too_many_portfolios" }, 400);
      const pid = randomHex(12);
      await db.prepare("INSERT INTO portfolios (id, user_id, name, sort, created_at) VALUES (?, ?, ?, ?, ?)").bind(pid, user.id, name, n.s + 1, t).run();
      return json({ id: pid, name, sort: n.s + 1, created_at: t });
    }
    if (!(await ownPortfolio(db, user, id))) return json({ error: "not_found" }, 404);
    if (m === "PATCH") {
      const name = String((await body(request)).name || "").trim().slice(0, 60);
      if (!name) return json({ error: "name_required" }, 400);
      await db.prepare("UPDATE portfolios SET name = ? WHERE id = ?").bind(name, id).run();
      return json({ status: "ok" });
    }
    if (m === "DELETE") {
      await db.batch([
        db.prepare("DELETE FROM transactions WHERE portfolio_id = ?").bind(id),
        db.prepare("DELETE FROM portfolios WHERE id = ?").bind(id),
      ]);
      return json({ status: "ok" });
    }
  }

  if (kind === "transactions") {
    if (m === "POST" && !id) {
      const b = await body(request);
      if (!(await ownPortfolio(db, user, b.portfolio_id))) return json({ error: "not_found" }, 404);
      const items = (Array.isArray(b.items) ? b.items : []).slice(0, MAX_BATCH).map(cleanTx);
      const good = items.filter(Boolean);
      const count = await db.prepare("SELECT COUNT(*) AS n FROM transactions WHERE user_id = ?").bind(user.id).first();
      if (count.n + good.length > MAX_TX) return json({ error: "too_many_transactions" }, 400);
      let added = 0;
      const ids = [];
      for (let i = 0; i < good.length; i += 100) {
        const chunk = good.slice(i, i + 100).map((x) => {
          const tid = randomHex(12);
          ids.push(tid);
          return db.prepare("INSERT OR IGNORE INTO transactions (id, portfolio_id, user_id, sym, type, qty, price, fee, ts, note, source, ext_id, created_at) " +
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)")
            .bind(tid, b.portfolio_id, user.id, x.sym, x.type, x.qty, x.price, x.fee, x.ts, x.note, x.source, x.ext_id, t);
        });
        const res = await db.batch(chunk);
        added += res.reduce((a, r) => a + (r.meta.changes || 0), 0);
      }
      return json({ added, skipped: items.length - added, invalid: items.length - good.length, ids: good.length === 1 ? ids : undefined });
    }
    const own = await db.prepare("SELECT id FROM transactions WHERE id = ? AND user_id = ?").bind(String(id || ""), user.id).first();
    if (!own) return json({ error: "not_found" }, 404);
    if (m === "PATCH") {
      const x = cleanTx(await body(request));
      if (!x) return json({ error: "invalid" }, 400);
      await db.prepare("UPDATE transactions SET sym = ?, type = ?, qty = ?, price = ?, fee = ?, ts = ?, note = ? WHERE id = ?")
        .bind(x.sym, x.type, x.qty, x.price, x.fee, x.ts, x.note, id).run();
      return json({ status: "ok" });
    }
    if (m === "DELETE") {
      await db.prepare("DELETE FROM transactions WHERE id = ?").bind(id).run();
      return json({ status: "ok" });
    }
  }

  if (kind === "coin" && m === "DELETE") {
    const u = new URL(request.url);
    const pid = u.searchParams.get("portfolio_id");
    const sym = String(u.searchParams.get("sym") || "").toUpperCase();
    if (!(await ownPortfolio(db, user, pid))) return json({ error: "not_found" }, 404);
    const r = await db.prepare("DELETE FROM transactions WHERE portfolio_id = ? AND sym = ?").bind(pid, sym).run();
    return json({ status: "ok", removed: r.meta.changes || 0 });
  }

  if (kind === "account" && m === "DELETE") {
    await db.batch([
      db.prepare("DELETE FROM transactions WHERE user_id = ?").bind(user.id),
      db.prepare("DELETE FROM portfolios WHERE user_id = ?").bind(user.id),
      db.prepare("DELETE FROM sessions WHERE user_id = ?").bind(user.id),
      db.prepare("DELETE FROM users WHERE id = ?").bind(user.id),
    ]);
    return json({ status: "ok" }, 200, { "Set-Cookie": sessionCookie("", 0) });
  }

  return json({ error: "not_found" }, 404);
}
