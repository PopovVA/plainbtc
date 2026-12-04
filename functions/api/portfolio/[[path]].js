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
 *   POST   /api/portfolio/connections        {kind:"coinbase", key_json | name+private_key, portfolio_id | new_name, replace_csv}
 *                                            {kind:"wallet", chain, address, label, portfolio_id | new_name}
 *   POST   /api/portfolio/connections/:id/sync          one sync step -> {added, done, status}; call again until done
 *   DELETE /api/portfolio/connections/:id[?purge=1]     disconnect (and delete what it imported)
 */
import { json, sameOrigin, currentUser, randomHex, now, noDb, sessionCookie } from "../../_lib/auth.js";
import { CHAINS, cleanAddress, parseCoinbaseKey, checkCoinbaseKey, seal, syncStep, SyncError } from "../../_lib/sync.js";

const TYPES = new Set(["buy", "sell", "transfer_in", "transfer_out"]);
const MAX_PORTFOLIOS = 20, MAX_TX = 20000, MAX_BATCH = 2000, MAX_CONNECTIONS = 10;
const CONN_COLS = "id, portfolio_id, kind, chain, address, label, status, last_sync_at, created_at";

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
    const [p, tx, cn] = await db.batch([
      db.prepare("SELECT id, name, sort, created_at FROM portfolios WHERE user_id = ? ORDER BY sort, created_at").bind(user.id),
      db.prepare("SELECT id, portfolio_id, sym, type, qty, price, fee, ts, note, source FROM transactions WHERE user_id = ? ORDER BY ts DESC LIMIT ?").bind(user.id, MAX_TX),
      db.prepare(`SELECT ${CONN_COLS} FROM connections WHERE user_id = ? ORDER BY created_at`).bind(user.id),
    ]);
    return json({ user: { email: user.email }, portfolios: p.results, transactions: tx.results, connections: cn.results });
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
        db.prepare("DELETE FROM connections WHERE portfolio_id = ?").bind(id),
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

  if (kind === "connections") {
    if (m === "POST" && !id) {
      const b = await body(request);
      const n = await db.prepare("SELECT COUNT(*) AS n FROM connections WHERE user_id = ?").bind(user.id).first();
      if (n.n >= MAX_CONNECTIONS) return json({ error: "too_many_connections" }, 400);
      const cid = randomHex(12);
      let row;
      if (b.kind === "coinbase") {
        if (!env.PORTFOLIO_SECRET) return json({ error: "sync_not_configured" }, 503);
        const cred = parseCoinbaseKey(b);
        if (!cred) return json({ error: "key_format" }, 400);
        try { await checkCoinbaseKey(cred); } catch (e) {
          return json({ error: e instanceof SyncError ? e.code : "upstream" }, e.code === "upstream" || e.code === "rate_limited" ? 502 : 400);
        }
        row = { kind: "coinbase", chain: null, address: null, label: String(b.label || "Coinbase").trim().slice(0, 60) || "Coinbase", secret: await seal(env, cid, cred) };
      } else if (b.kind === "wallet") {
        const chain = String(b.chain || "");
        const address = cleanAddress(chain, b.address);
        if (!address) return json({ error: "bad_address" }, 400);
        const label = String(b.label || "").trim().slice(0, 60) || `${CHAINS[chain].sym} ${address.slice(0, 6)}…${address.slice(-4)}`;
        row = { kind: "wallet", chain, address, label, secret: null };
      } else return json({ error: "invalid" }, 400);
      let pid = String(b.portfolio_id || "");
      if (pid === "new" || !pid) {
        const name = String(b.new_name || row.label).trim().slice(0, 60) || row.label;
        const c = await db.prepare("SELECT COUNT(*) AS n, COALESCE(MAX(sort), 0) AS s FROM portfolios WHERE user_id = ?").bind(user.id).first();
        if (c.n >= MAX_PORTFOLIOS) return json({ error: "too_many_portfolios" }, 400);
        pid = randomHex(12);
        await db.prepare("INSERT INTO portfolios (id, user_id, name, sort, created_at) VALUES (?, ?, ?, ?, ?)").bind(pid, user.id, name, c.s + 1, t).run();
      } else if (!(await ownPortfolio(db, user, pid))) return json({ error: "not_found" }, 404);
      if (row.kind === "wallet") {
        const dup = await db.prepare("SELECT id FROM connections WHERE portfolio_id = ? AND chain = ? AND address = ?").bind(pid, row.chain, row.address).first();
        if (dup) return json({ error: "exists" }, 400);
      }
      const stmts = [db.prepare("INSERT INTO connections (id, user_id, portfolio_id, kind, chain, address, label, secret, state, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, '{}', 'new', ?)")
        .bind(cid, user.id, pid, row.kind, row.chain, row.address, row.label, row.secret, t)];
      if (row.kind === "coinbase" && b.replace_csv) stmts.push(db.prepare("DELETE FROM transactions WHERE portfolio_id = ? AND source = 'coinbase'").bind(pid));
      await db.batch(stmts);
      return json(await db.prepare(`SELECT ${CONN_COLS} FROM connections WHERE id = ?`).bind(cid).first());
    }
    const conn = await db.prepare("SELECT * FROM connections WHERE id = ? AND user_id = ?").bind(String(id || ""), user.id).first();
    if (!conn) return json({ error: "not_found" }, 404);
    if (m === "POST" && path.endsWith("/sync")) return json(await syncStep(env, db, conn, new URL(request.url).origin));
    if (m === "DELETE") {
      const stmts = [db.prepare("DELETE FROM connections WHERE id = ?").bind(conn.id)];
      if (new URL(request.url).searchParams.get("purge") === "1") {
        stmts.push(db.prepare("DELETE FROM transactions WHERE portfolio_id = ? AND source IN ('cb_api', 'wallet') AND ext_id LIKE ?").bind(conn.portfolio_id, conn.id + ":%"));
      }
      await db.batch(stmts);
      return json({ status: "ok" });
    }
  }

  if (kind === "account" && m === "DELETE") {
    await db.batch([
      db.prepare("DELETE FROM transactions WHERE user_id = ?").bind(user.id),
      db.prepare("DELETE FROM connections WHERE user_id = ?").bind(user.id),
      db.prepare("DELETE FROM portfolios WHERE user_id = ?").bind(user.id),
      db.prepare("DELETE FROM sessions WHERE user_id = ?").bind(user.id),
      db.prepare("DELETE FROM users WHERE id = ?").bind(user.id),
    ]);
    return json({ status: "ok" }, 200, { "Set-Cookie": sessionCookie("", 0) });
  }

  return json({ error: "not_found" }, 404);
}
