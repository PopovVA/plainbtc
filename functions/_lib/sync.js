/**
 * Automatic import for the portfolio tracker (table `connections`, d1/0002_connections.sql).
 *
 *  - Coinbase: a CDP "Secret API key" (ECDSA, View permission only) for the Coinbase App API v2
 *    (https://docs.cdp.coinbase.com/coinbase-app/). Requests are signed with a short ES256 JWT per call.
 *    The key is stored AES-GCM encrypted with the Pages secret PORTFOLIO_SECRET (base64, 32 bytes).
 *  - Wallets by public address: Bitcoin and Litecoin through the mempool.space / litecoinspace.org APIs,
 *    Ethereum, Base, Arbitrum, Optimism and Polygon through Blockscout (native coin, internal transfers
 *    and ERC-20 tokens that have a market price, which keeps spam tokens out).
 *
 * A sync is done in small steps: each POST /api/portfolio/connections/:id/sync makes at most MAX_CALLS
 * upstream requests (Cloudflare allows 50 per invocation) and stores its cursor in connections.state; the
 * page calls again until `done`. Every source is read newest first, page by page; once a source has been
 * read to the end, later syncs stop at the first page that brings nothing new. Transactions are written
 * with INSERT OR IGNORE on (portfolio_id, source, ext_id), ext_id = "<connection id>:<upstream id>".
 */
import { now, randomHex } from "./auth.js";

export const MAX_TX = 20000;
const MAX_CALLS = 12;
const TIME_BUDGET = 20000; // ms of wall time per step
const TIMEOUT = 12000;
const FIAT = new Set(["USD", "EUR", "GBP", "CAD", "AUD", "JPY", "CHF", "SGD", "BRL", "MXN", "TRY", "RUB", "KRW", "IDR",
  "NZD", "SEK", "NOK", "DKK", "PLN", "CZK", "HUF", "RON", "BGN", "ILS", "INR", "ZAR", "AED", "HKD", "TWD", "PHP", "THB",
  "MYR", "VND", "ARS", "CLP", "COP", "PEN", "UAH", "KZT", "NGN", "KES", "EGP", "SAR", "QAR", "KWD", "BHD", "OMR", "CNY"]);
const STABLE = new Set(["USDC", "USDT", "DAI", "PYUSD", "USDS", "FDUSD", "GUSD", "TUSD", "USDP"]);

export const CHAINS = {
  btc: { sym: "BTC", kind: "utxo", api: "https://mempool.space/api", re: /^(bc1[02-9ac-hj-np-z]{8,87}|[13][1-9A-HJ-NP-Za-km-z]{25,34})$/ },
  ltc: { sym: "LTC", kind: "utxo", api: "https://litecoinspace.org/api", re: /^(ltc1[02-9ac-hj-np-z]{8,87}|[LM3][1-9A-HJ-NP-Za-km-z]{25,34})$/ },
  eth: { sym: "ETH", kind: "evm", api: "https://eth.blockscout.com/api/v2" },
  base: { sym: "ETH", kind: "evm", api: "https://base.blockscout.com/api/v2" },
  arbitrum: { sym: "ETH", kind: "evm", api: "https://arbitrum.blockscout.com/api/v2" },
  optimism: { sym: "ETH", kind: "evm", api: "https://optimism.blockscout.com/api/v2" },
  polygon: { sym: "POL", kind: "evm", api: "https://polygon.blockscout.com/api/v2" },
};

export function cleanAddress(chain, a) {
  const c = CHAINS[chain];
  let s = String(a || "").trim();
  if (!c) return null;
  if (c.kind === "evm") return /^0x[0-9a-fA-F]{40}$/.test(s) ? s.toLowerCase() : null;
  if (/^(bc1|ltc1)/i.test(s)) s = s.toLowerCase();
  return c.re.test(s) ? s : null;
}

export class SyncError extends Error {
  constructor(code, retry = false) { super(code); this.code = code; this.retry = retry; }
}

/* ------------------------------------------------------------------ base64 / encryption */
const b64 = (u8) => btoa(String.fromCharCode(...u8));
const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const b64u = (u8) => b64(u8).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const b64uStr = (s) => b64u(new TextEncoder().encode(s));

async function aesKey(env) {
  if (!env.PORTFOLIO_SECRET) throw new SyncError("sync_not_configured");
  return crypto.subtle.importKey("raw", unb64(env.PORTFOLIO_SECRET), "AES-GCM", false, ["encrypt", "decrypt"]);
}
export async function seal(env, id, obj) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: new TextEncoder().encode(id) }, await aesKey(env),
    new TextEncoder().encode(JSON.stringify(obj)));
  return `v1:${b64(iv)}:${b64(new Uint8Array(ct))}`;
}
async function unseal(env, id, s) {
  const [v, iv, ct] = String(s || "").split(":");
  if (v !== "v1") throw new SyncError("auth_failed");
  const pt = await crypto.subtle.decrypt({ name: "AES-GCM", iv: unb64(iv), additionalData: new TextEncoder().encode(id) }, await aesKey(env), unb64(ct));
  return JSON.parse(new TextDecoder().decode(pt));
}

/* ------------------------------------------------------------------ Coinbase key + JWT */
/* Accepts what the CDP portal shows ("API Key ID" + "API Key Secret": a PEM EC key for ECDSA keys, base64 for
   Ed25519 keys) or the cdp_api_key.json it offers for download ({"name"|"id", "privateKey"}). */
export function parseCoinbaseKey(b) {
  let name = String(b.key_id || b.name || "").trim(), pem = String(b.key_secret || b.private_key || "");
  const raw = String(b.key_json || "").trim();
  if (raw) {
    try { const j = JSON.parse(raw); name = String(j.name || j.id || name).trim(); pem = String(j.privateKey || j.private_key || pem); } catch (_) { /* not JSON */ }
  }
  pem = pem.replace(/\\n/g, "\n").trim();
  if (!name || name.length > 200 || !/^[\w/.-]+$/.test(name)) return null;
  if (pem.length > 3000) return null;
  if (/-----BEGIN (EC )?PRIVATE KEY-----/.test(pem)) return { name, pem };
  const b64key = pem.replace(/\s+/g, "");
  if (/^[A-Za-z0-9+/]{86}={0,2}$/.test(b64key) || /^[A-Za-z0-9+/]{43}=?$/.test(b64key)) return { name, pem: b64key }; // Ed25519
  return null;
}

function tlv(buf, i) {
  const tag = buf[i];
  let len = buf[i + 1], off = i + 2;
  if (len & 0x80) { const n = len & 0x7f; len = 0; for (let k = 0; k < n; k++) len = len * 256 + buf[off + k]; off += n; }
  return { tag, start: off, end: off + len };
}

async function signingKey(pem) {
  if (!pem.includes("-----")) {
    // Ed25519 secret: base64 of seed (32 bytes) + public key (32 bytes); PKCS#8 = fixed prefix + seed
    const raw = unb64(pem);
    if (raw.length !== 64 && raw.length !== 32) throw new SyncError("key_format");
    const der = new Uint8Array(48);
    der.set([0x30, 0x2e, 0x02, 0x01, 0x00, 0x30, 0x05, 0x06, 0x03, 0x2b, 0x65, 0x70, 0x04, 0x22, 0x04, 0x20]);
    der.set(raw.slice(0, 32), 16);
    return { ed: true, key: await crypto.subtle.importKey("pkcs8", der, { name: "Ed25519" }, false, ["sign"]) };
  }
  const der = unb64(pem.replace(/-----[^-]+-----/g, "").replace(/\s+/g, ""));
  const alg = { name: "ECDSA", namedCurve: "P-256" };
  if (/BEGIN PRIVATE KEY/.test(pem)) return { key: await crypto.subtle.importKey("pkcs8", der, alg, false, ["sign"]) };
  // SEC1 ECPrivateKey: SEQUENCE { INTEGER 1, OCTET STRING d, [0] curve, [1] BIT STRING public key }
  const seq = tlv(der, 0);
  let i = tlv(der, seq.start).end;
  const d = tlv(der, i);
  let pub = null;
  for (i = d.end; i < seq.end;) {
    const t = tlv(der, i);
    if (t.tag === 0xa1) { const bs = tlv(der, t.start); pub = der.slice(bs.start + 1, bs.end); }
    i = t.end;
  }
  if (!pub || pub.length !== 65 || pub[0] !== 4) throw new SyncError("key_format");
  let dd = der.slice(d.start, d.end);
  if (dd.length < 32) { const p = new Uint8Array(32); p.set(dd, 32 - dd.length); dd = p; }
  const jwk = { kty: "EC", crv: "P-256", d: b64u(dd.slice(-32)), x: b64u(pub.slice(1, 33)), y: b64u(pub.slice(33)), ext: true };
  return { key: await crypto.subtle.importKey("jwk", jwk, alg, false, ["sign"]) };
}

export async function coinbaseKey(cred) {
  try { return await signingKey(cred.pem); } catch (e) { throw e instanceof SyncError ? e : new SyncError("key_format"); }
}

async function jwt(k, name, method, path) {
  const t = now();
  const head = b64uStr(JSON.stringify({ alg: k.ed ? "EdDSA" : "ES256", kid: name, nonce: randomHex(16), typ: "JWT" }));
  const body = b64uStr(JSON.stringify({ sub: name, iss: "cdp", nbf: t, exp: t + 120, uri: `${method} api.coinbase.com${path}` }));
  const sig = await crypto.subtle.sign(k.ed ? { name: "Ed25519" } : { name: "ECDSA", hash: "SHA-256" }, k.key, new TextEncoder().encode(`${head}.${body}`));
  return `${head}.${body}.${b64u(new Uint8Array(sig))}`;
}

async function getJSON(ctx, url, headers = {}) {
  if (ctx.calls >= MAX_CALLS || Date.now() - ctx.t0 > TIME_BUDGET) throw new SyncError("budget", true);
  ctx.calls++;
  let r;
  try {
    r = await fetch(url, { headers: { Accept: "application/json", "User-Agent": "PlainBTC-portfolio/1.0 (+https://plainbtc.com/portfolio/)", ...headers }, signal: AbortSignal.timeout(TIMEOUT) });
  } catch (_) { throw new SyncError("upstream", true); }
  if (r.status === 401 || r.status === 403) throw new SyncError("auth_failed");
  if (r.status === 429) throw new SyncError("rate_limited", true);
  if (!r.ok) throw new SyncError("upstream", true);
  return r.json();
}

export async function coinbaseGet(ctx, pathAndQuery) {
  const path = pathAndQuery.split("?")[0];
  return getJSON(ctx, "https://api.coinbase.com" + pathAndQuery, { Authorization: "Bearer " + (await jwt(ctx.key, ctx.name, "GET", path)) });
}

/* Checks a new key: it must work and must not be able to trade or move funds. */
export async function checkCoinbaseKey(cred) {
  const ctx = { calls: 0, t0: Date.now(), key: await coinbaseKey(cred), name: cred.name };
  let p;
  try { p = await coinbaseGet(ctx, "/api/v3/brokerage/key_permissions"); } catch (e) {
    throw new SyncError(e.code === "auth_failed" ? (ctx.key.ed ? "key_ed25519" : "key_rejected") : e.code === "budget" ? "upstream" : e.code);
  }
  // Coinbase App (v2) endpoints the sync reads must answer too
  try { await coinbaseGet(ctx, "/v2/accounts?limit=1"); } catch (e) {
    throw new SyncError(e.code === "auth_failed" ? (ctx.key.ed ? "key_ed25519" : "key_rejected") : "upstream");
  }
  if (p.can_trade || p.can_transfer) throw new SyncError("key_not_readonly");
  if (p.can_view === false) throw new SyncError("key_rejected");
}

/* ------------------------------------------------------------------ prices for wallet transfers */
async function dailyClose(ctx, sym, ts) {
  if (!ctx.hist) ctx.hist = {};
  if (!(sym in ctx.hist)) {
    ctx.hist[sym] = null;
    try {
      const r = await ctx.env.ASSETS.fetch(new URL(`/assets/history/${sym.toLowerCase()}.json`, ctx.origin));
      if (r.ok) ctx.hist[sym] = (await r.json()).d;
    } catch (_) { /* no history: price 0 */ }
  }
  const d = ctx.hist[sym];
  if (!d || !d.length) return 0;
  let lo = 0, hi = d.length - 1;
  if (ts <= d[0][0]) return d[0][4];
  while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (d[mid][0] <= ts) lo = mid; else hi = mid - 1; }
  return d[lo][4];
}

/* Coins the tracker knows (assets/portfolio/coins.json: every asset Coinbase trades against USD). */
async function knownCoins(ctx) {
  if (!ctx.coins) {
    ctx.coins = new Set();
    try {
      const r = await ctx.env.ASSETS.fetch(new URL("/assets/portfolio/coins.json", ctx.origin));
      if (r.ok) for (const [s] of await r.json()) ctx.coins.add(s);
    } catch (_) { /* empty set: no tokens */ }
  }
  return ctx.coins;
}

/* ------------------------------------------------------------------ writing */
export async function insertTx(db, userId, pid, items, t = now()) {
  if (!items.length) return 0;
  let added = 0;
  for (let i = 0; i < items.length; i += 50) {
    const res = await db.batch(items.slice(i, i + 50).map((x) =>
      db.prepare("INSERT OR IGNORE INTO transactions (id, portfolio_id, user_id, sym, type, qty, price, fee, ts, note, source, ext_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)")
        .bind(randomHex(12), pid, userId, x.sym, x.type, x.qty, x.price || 0, x.fee || 0, x.ts, x.note || null, x.source, x.ext_id, t)));
    added += res.reduce((a, r) => a + (r.meta.changes || 0), 0);
  }
  return added;
}

const ok = (x) => x && /^[A-Z0-9]{1,12}$/.test(x.sym) && x.qty > 0 && Number.isFinite(x.qty) && Number.isFinite(x.ts) && x.ts > 1230768000 && Number.isFinite(x.price) && x.price >= 0;

/* ------------------------------------------------------------------ Coinbase transactions -> ours */
const TRADE_LIKE = new Set(["trade", "wrap_asset", "unwrap_asset", "retail_simple_dust", "retail_eth2_deprecation", "swap"]);

function usdOf(ctx, money) {
  const v = Math.abs(parseFloat(money && money.amount));
  if (!Number.isFinite(v)) return NaN;
  const cur = money.currency;
  if (cur === "USD" || STABLE.has(cur)) return v;
  const rate = ctx.fx && parseFloat(ctx.fx[cur]); // units of `cur` per 1 USD (today's rate)
  return rate > 0 ? v / rate : NaN;
}

function mapCoinbase(ctx, conn, tx) {
  if (tx.status && tx.status !== "completed") return null;
  const sym = String(tx.amount && tx.amount.currency || "").toUpperCase();
  const amt = parseFloat(tx.amount && tx.amount.amount);
  if (!sym || FIAT.has(sym) || !Number.isFinite(amt) || amt === 0) return null;
  const qty = Math.abs(amt), into = amt > 0;
  const usd = usdOf(ctx, tx.native_amount);
  let price = Number.isFinite(usd) ? usd / qty : 0, fee = 0, type;
  const t = String(tx.type || "");
  const fill = tx.advanced_trade_fill;
  if (t === "buy" || t === "sell") type = t;
  else if (t === "advanced_trade_fill" && fill) {
    type = fill.order_side === "sell" || (!fill.order_side && !into) ? "sell" : "buy";
    const quote = String(fill.product_id || "").split("-")[1];
    if (quote === "USD" || STABLE.has(quote)) {
      const fp = parseFloat(fill.fill_price);
      if (fp > 0) price = fp;
      const c = parseFloat(fill.commission);
      if (c > 0) fee = c;
    }
  } else if (TRADE_LIKE.has(t)) type = into ? "buy" : "sell";
  else type = into ? "transfer_in" : "transfer_out";
  if ((type === "buy" || type === "sell") && !(price > 0)) type = into ? "transfer_in" : "transfer_out";
  const title = tx.details && (tx.details.title || tx.details.header);
  return {
    sym, type, qty, price, fee, ts: Math.floor(Date.parse(tx.created_at) / 1000),
    note: `Coinbase: ${title || t.replace(/_/g, " ")}`.slice(0, 300), source: "cb_api", ext_id: `${conn.id}:${tx.id}`,
  };
}

async function syncCoinbase(ctx, conn, st) {
  const cred = await unseal(ctx.env, conn.id, conn.secret);
  ctx.key = await coinbaseKey(cred);
  ctx.name = cred.name;
  if (!st.run) st.run = { phase: "accounts", next: "/v2/accounts?limit=250", queue: [] };
  const run = st.run;
  st.streams = st.streams || {};
  if (!st.fx || now() - (st.fx_at || 0) > 86400) {
    const j = await getJSON(ctx, "https://api.coinbase.com/v2/exchange-rates?currency=USD");
    st.fx = Object.fromEntries(Object.entries((j.data && j.data.rates) || {}).filter(([k]) => FIAT.has(k)));
    st.fx_at = now();
  }
  ctx.fx = st.fx;
  while (run.phase === "accounts") {
    const j = await coinbaseGet(ctx, run.next);
    for (const a of j.data || []) {
      const code = String(a.currency && (a.currency.code || a.currency) || "").toUpperCase();
      if (!code || a.type === "fiat" || FIAT.has(code)) continue;
      const s = st.streams[a.id];
      const bal = parseFloat(a.balance && a.balance.amount);
      const changed = Date.parse(a.updated_at || 0) / 1000 > (conn.last_sync_at || 0) - 3600;
      if (!s || !s.complete || bal > 0 || changed) run.queue.push(a.id);
    }
    run.next = j.pagination && j.pagination.next_uri;
    if (!run.next) run.phase = "tx";
  }
  while (run.queue.length) {
    const id = run.queue[0];
    const s = st.streams[id] || (st.streams[id] = { next: null, complete: false });
    const j = await coinbaseGet(ctx, s.next || `/v2/accounts/${id}/transactions?limit=100`);
    const items = (j.data || []).map((tx) => mapCoinbase(ctx, conn, tx)).filter(ok);
    const added = await insertTx(ctx.db, conn.user_id, conn.portfolio_id, items);
    ctx.added += added;
    const next = j.pagination && j.pagination.next_uri;
    if (!next) { s.complete = true; s.next = null; run.queue.shift(); }
    else if (s.complete && added === 0) { s.next = null; run.queue.shift(); }
    else s.next = next;
  }
  st.run = null;
}

/* ------------------------------------------------------------------ wallets */
async function mapUtxo(ctx, conn, chain, tx) {
  if (!tx.status || !tx.status.confirmed) return null;
  const a = conn.address;
  let net = 0;
  for (const o of tx.vout || []) if (o.scriptpubkey_address === a) net += o.value;
  for (const i of tx.vin || []) if (i.prevout && i.prevout.scriptpubkey_address === a) net -= i.prevout.value;
  if (!net) return null;
  const ts = tx.status.block_time;
  return {
    sym: chain.sym, type: net > 0 ? "transfer_in" : "transfer_out", qty: Math.abs(net) / 1e8,
    price: await dailyClose(ctx, chain.sym, ts), ts, note: `${chain.sym} ${tx.txid.slice(0, 10)}…`, source: "wallet", ext_id: `${conn.id}:${tx.txid}`,
  };
}

const lower = (o) => String((o && o.hash) || "").toLowerCase();
const units = (v, dec) => { try { const b = BigInt(v || "0"); const s = 10n ** BigInt(dec); return Number(b / s) + Number(b % s) / Number(s); } catch (_) { return 0; } };

async function mapEvm(ctx, conn, chain, kind, it) {
  const a = conn.address;
  const from = lower(it.from), to = lower(it.to);
  const ts = Math.floor(Date.parse(it.timestamp) / 1000);
  if (kind === "transactions") {
    const good = it.status === "ok" || it.result === "success";
    let value = 0n, fee = 0n;
    try { value = BigInt(it.value || "0"); fee = BigInt((it.fee && it.fee.value) || "0"); } catch (_) { return null; }
    let net = 0n;
    if (from === a) net -= (good ? value : 0n) + fee;
    if (to === a && good) net += value;
    if (net === 0n) return null;
    const qty = units((net < 0n ? -net : net).toString(), 18);
    return { sym: chain.sym, type: net > 0n ? "transfer_in" : "transfer_out", qty, price: await dailyClose(ctx, chain.sym, ts), ts,
      note: `${chain.sym} ${it.hash.slice(0, 10)}…`, source: "wallet", ext_id: `${conn.id}:${it.hash}` };
  }
  if (kind === "internal-transactions") {
    if (it.success === false || from === to) return null;
    const qty = units(it.value, 18);
    if (!(qty > 0) || (from !== a && to !== a)) return null;
    return { sym: chain.sym, type: to === a ? "transfer_in" : "transfer_out", qty, price: await dailyClose(ctx, chain.sym, ts), ts,
      note: `${chain.sym} ${String(it.transaction_hash).slice(0, 10)}…`, source: "wallet", ext_id: `${conn.id}:i:${it.transaction_hash}:${it.index}` };
  }
  // ERC-20: only tokens with a market price on Blockscout (spam and fake tokens have none) whose symbol is
  // one of our coins
  const tok = it.token || {};
  if (tok.type !== "ERC-20" || tok.exchange_rate == null || tok.reputation === "scam" || tok.is_scam || from === to) return null;
  const sym = String(tok.symbol || "").toUpperCase();
  if (!(await knownCoins(ctx)).has(sym)) return null;
  const qty = units(it.total && it.total.value, parseInt((it.total && it.total.decimals) || tok.decimals || "18", 10));
  if (!(qty > 0) || (from !== a && to !== a)) return null;
  return { sym, type: to === a ? "transfer_in" : "transfer_out", qty, price: STABLE.has(sym) ? 1 : 0, ts,
    note: `${sym} ${String(it.transaction_hash).slice(0, 10)}…`, source: "wallet", ext_id: `${conn.id}:t:${it.transaction_hash}:${it.log_index}` };
}

async function syncWallet(ctx, conn, st) {
  const chain = CHAINS[conn.chain];
  if (!chain) throw new SyncError("error");
  const kinds = chain.kind === "utxo" ? ["chain"] : ["transactions", "token-transfers", "internal-transactions"];
  if (!st.run) st.run = { queue: kinds.slice() };
  st.streams = st.streams || {};
  while (st.run.queue.length) {
    const kind = st.run.queue[0];
    const s = st.streams[kind] || (st.streams[kind] = { next: null, complete: false });
    let list, next;
    try {
      if (chain.kind === "utxo") {
        list = await getJSON(ctx, `${chain.api}/address/${conn.address}/txs/chain${s.next ? "/" + s.next : ""}`);
        next = list.length >= 25 ? list[list.length - 1].txid : null;
      } else {
        const q = new URLSearchParams(kind === "token-transfers" ? { type: "ERC-20" } : {});
        if (s.next) for (const [k, v] of Object.entries(s.next)) if (v != null) q.set(k, String(v));
        const j = await getJSON(ctx, `${chain.api}/addresses/${conn.address}/${kind}${q.toString() ? "?" + q : ""}`);
        list = j.items || [];
        next = j.next_page_params || null;
      }
    } catch (e) {
      // a slow or failing side list (internal transfers on very busy addresses) does not block the rest
      if (kind === "internal-transactions" && e.code === "upstream") { st.run.queue.shift(); continue; }
      throw e;
    }
    const items = [];
    for (const it of list) {
      const x = chain.kind === "utxo" ? await mapUtxo(ctx, conn, chain, it) : await mapEvm(ctx, conn, chain, kind, it);
      if (ok(x)) items.push(x);
    }
    const added = await insertTx(ctx.db, conn.user_id, conn.portfolio_id, items);
    ctx.added += added;
    if (!next) { s.complete = true; s.next = null; st.run.queue.shift(); }
    else if (s.complete && added === 0) { s.next = null; st.run.queue.shift(); }
    else s.next = next;
  }
  st.run = null;
}

/* ------------------------------------------------------------------ one sync step */
export async function syncStep(env, db, conn, origin) {
  const ctx = { env, db, origin, calls: 0, t0: Date.now(), added: 0 };
  let st = {};
  try { st = JSON.parse(conn.state || "{}") || {}; } catch (_) { st = {}; }
  const count = await db.prepare("SELECT COUNT(*) AS n FROM transactions WHERE user_id = ?").bind(conn.user_id).first();
  let status = "ok", done = true;
  if (count.n >= MAX_TX) status = "too_many_transactions";
  else {
    try {
      if (conn.kind === "coinbase") await syncCoinbase(ctx, conn, st);
      else await syncWallet(ctx, conn, st);
    } catch (e) {
      const code = e instanceof SyncError ? e.code : "error";
      if (code === "budget") done = false;
      else if (code === "auth_failed" || code === "key_format" || code === "sync_not_configured") { status = "auth_failed"; st.run = null; }
      else { status = code === "rate_limited" || code === "upstream" ? "error" : "error"; st.run = null; }
      if (!(e instanceof SyncError)) console.error("sync", conn.kind, e && e.stack);
    }
  }
  const t = now();
  await db.prepare("UPDATE connections SET state = ?, status = ?, last_sync_at = ? WHERE id = ?")
    .bind(JSON.stringify(st), status, done ? t : conn.last_sync_at, conn.id).run();
  return { added: ctx.added, done, status, last_sync_at: done ? t : conn.last_sync_at };
}
