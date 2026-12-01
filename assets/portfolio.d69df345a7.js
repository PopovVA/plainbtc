/* PlainBTC portfolio tracker (/portfolio). Loaded only on that page; tools/build_i18n.py publishes it as
   assets/portfolio.<hash>.js. Server API: functions/api/{auth,portfolio,quotes,history}. Words come from the
   JSON in #pf-strings (i18n/portfolio/<lang>.json). No dependencies. */
(() => {
  "use strict";
  const app = document.getElementById("pf-app");
  if (!app) return;
  const T = JSON.parse(document.getElementById("pf-strings").textContent);
  const LOCALE = document.documentElement.lang || "en";
  const LANG = LOCALE.slice(0, 2);
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const STABLE = new Set(["USD", "USDC", "USDT", "DAI", "PYUSD", "USDS", "FDUSD", "GUSD", "TUSD", "USDP", "EURC"]);
  const FIAT = new Set(["USD", "EUR", "GBP", "CAD", "AUD", "JPY", "CHF", "SGD", "BRL", "MXN", "TRY", "RUB", "KRW", "IDR"]);

  /* ------------------------------------------------------------------ helpers */
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const tpl = (s, kw) => String(s).replace(/\{(\w+)\}/g, (m, k) => (k in kw ? kw[k] : m));
  const nf = {};
  const fmt = (k, o) => (nf[k] = nf[k] || new Intl.NumberFormat(LOCALE, o));
  const dec = (p) => (p >= 1000 ? 2 : p >= 10 ? 2 : p >= 1 ? 3 : p >= 0.1 ? 4 : p >= 0.001 ? 5 : 8);
  const usd = (v, d) => {
    if (!Number.isFinite(v)) return "—";
    const n = d == null ? (Math.abs(v) >= 1 || v === 0 ? 2 : dec(Math.abs(v))) : d;
    return fmt("u" + n, { style: "currency", currency: "USD", currencyDisplay: "narrowSymbol", minimumFractionDigits: n, maximumFractionDigits: n }).format(v);
  };
  const price = (v) => (Number.isFinite(v) ? usd(v, dec(Math.abs(v))) : "—");
  const signedUsd = (v) => (Number.isFinite(v) ? (v > 0 ? "+" : v < 0 ? "−" : "") + usd(Math.abs(v)) : "—");
  const pct = (v) => (Number.isFinite(v) ? fmt("p", { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "exceptZero" }).format(v / 100) : "—");
  const qtyFmt = (v) => (Number.isFinite(v) ? fmt("q", { maximumFractionDigits: 8 }).format(v) : "—");
  const dirOf = (v) => (v > 0.0001 ? "up" : v < -0.0001 ? "down" : "flat");
  const dateFmt = (ts, withTime) => new Intl.DateTimeFormat(LOCALE, withTime ? { dateStyle: "medium", timeStyle: "short" } : { dateStyle: "medium" }).format(new Date(ts * 1000));
  const toLocalInput = (ts) => { const d = new Date(ts * 1000); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 16); };
  const fromLocalInput = (v) => Math.floor(new Date(v).getTime() / 1000);
  const num = (v) => {
    if (v == null) return NaN;
    let s = String(v).trim().replace(/[\s $€£₽]|USD|EUR|USDT/gi, "");
    if (!s) return NaN;
    if (/^\(.*\)$/.test(s)) s = "-" + s.slice(1, -1);
    // 1.234,56 -> 1234.56 ; 1,234.56 -> 1234.56 ; 0,5 -> 0.5
    if (s.includes(",") && s.includes(".")) s = s.lastIndexOf(",") > s.lastIndexOf(".") ? s.replace(/\./g, "").replace(",", ".") : s.replace(/,/g, "");
    else if (s.includes(",")) s = /,\d{3}$/.test(s) && s.split(",").length > 2 ? s.replace(/,/g, "") : s.replace(",", ".");
    const n = parseFloat(s);
    return Number.isFinite(n) ? n : NaN;
  };

  async function api(path, opts = {}) {
    const r = await fetch(path, {
      method: opts.method || "GET",
      credentials: "same-origin",
      headers: opts.body !== undefined ? { "Content-Type": "application/json" } : {},
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    });
    let j = {};
    try { j = await r.json(); } catch (_) { /* empty */ }
    if (!r.ok) { const e = new Error(j.error || String(r.status)); e.status = r.status; e.data = j; throw e; }
    return j;
  }

  /* ------------------------------------------------------------------ data */
  let COINS = [];             // [[sym, name, logo]]
  const COIN = {};            // sym -> {sym, name, logo}
  let quotes = {};            // sym -> [last, open24h]
  let state = { user: null, portfolios: [], transactions: [] };
  let current = localStorage.getItem("pf-current") || "all";
  let chartRange = "30d";

  const coinsReady = fetch("/assets/portfolio/coins.json").then((r) => r.json()).then((rows) => {
    COINS = rows;
    rows.forEach(([s, n, l]) => { COIN[s] = { sym: s, name: n, logo: l }; });
  }).catch(() => {});

  async function loadQuotes() {
    try {
      const j = await api("/api/quotes");
      quotes = j.q || {};
      STABLE.forEach((s) => { if (!quotes[s] && s !== "EURC") quotes[s] = [1, 1]; });
    } catch (_) { /* keep old */ }
  }

  const logo = (sym, size = 28) => {
    const c = COIN[sym];
    if (c && c.logo) return `<img class="pf-logo" src="${esc(c.logo)}" width="${size}" height="${size}" alt="" loading="lazy">`;
    let h = 0;
    for (const ch of sym) h = (h * 31 + ch.charCodeAt(0)) % 360;
    return `<span class="pf-logo pf-logo-letter" style="--h:${h};width:${size}px;height:${size}px" aria-hidden="true">${esc(sym.slice(0, 1))}</span>`;
  };
  const coinName = (sym) => (COIN[sym] ? COIN[sym].name : sym);

  /* ------------------------------------------------------------------ portfolio maths (average cost, like CoinMarketCap) */
  function txFor(pid) {
    return state.transactions.filter((t) => pid === "all" || t.portfolio_id === pid);
  }

  function positions(pid) {
    const by = {};
    for (const t of txFor(pid).slice().sort((a, b) => a.ts - b.ts)) {
      const p = by[t.sym] || (by[t.sym] = { sym: t.sym, qty: 0, cost: 0, boughtQty: 0, boughtCost: 0, realized: 0, txs: 0 });
      p.txs++;
      const q = t.qty;
      if (t.type === "buy") {
        p.qty += q; p.cost += q * t.price + t.fee; p.boughtQty += q; p.boughtCost += q * t.price + t.fee;
      } else if (t.type === "transfer_in") {
        p.qty += q; p.cost += q * (t.price || 0) + t.fee;
        if (t.price > 0) { p.boughtQty += q; p.boughtCost += q * t.price + t.fee; }
      } else {
        const avg = p.qty > 0 ? p.cost / p.qty : 0;
        const take = Math.min(q, Math.max(p.qty, 0));
        if (t.type === "sell") p.realized += q * t.price - t.fee - take * avg;
        else p.realized -= t.fee;
        p.cost -= take * avg; p.qty -= q;
        if (p.qty < 1e-12) { p.qty = Math.max(p.qty, 0); if (p.qty === 0) p.cost = 0; }
      }
    }
    const list = Object.values(by).map((p) => {
      const qt = quotes[p.sym];
      const last = qt ? qt[0] : NaN, open = qt ? qt[1] : NaN;
      const value = p.qty * last;
      const unreal = value - p.cost;
      const total = (Number.isFinite(unreal) ? unreal : 0) + p.realized;
      return {
        ...p, last, change24: open > 0 ? ((last - open) / open) * 100 : NaN, value,
        value24: p.qty * (last - open), avgBuy: p.boughtQty > 0 ? p.boughtCost / p.boughtQty : NaN,
        pl: qt ? total : NaN, plPct: qt && p.boughtCost > 0 ? (total / p.boughtCost) * 100 : NaN, noPrice: !qt,
      };
    });
    return list.sort((a, b) => (b.value || 0) - (a.value || 0));
  }

  function totals(list) {
    const t = { value: 0, value24: 0, pl: 0, invested: 0, realized: 0 };
    list.forEach((p) => {
      if (Number.isFinite(p.value)) t.value += p.value;
      if (Number.isFinite(p.value24)) t.value24 += p.value24;
      if (Number.isFinite(p.pl)) t.pl += p.pl;
      t.invested += p.boughtCost; t.realized += p.realized;
    });
    t.change24 = t.value - t.value24 > 0 ? (t.value24 / (t.value - t.value24)) * 100 : NaN;
    t.plPct = t.invested > 0 ? (t.pl / t.invested) * 100 : NaN;
    const held = list.filter((p) => p.qty > 0 && Number.isFinite(p.change24) && !STABLE.has(p.sym));
    t.best = held.slice().sort((a, b) => b.change24 - a.change24)[0];
    t.worst = held.slice().sort((a, b) => a.change24 - b.change24)[0];
    return t;
  }

  /* ------------------------------------------------------------------ rendering: signed out */
  function renderSignedOut(msg) {
    app.innerHTML = `
      <div class="pf-login card-like">
        <h2>${esc(T.login_title)}</h2>
        <p class="pf-muted">${esc(T.login_text)}</p>
        <form class="pf-form" id="pf-email-form" novalidate>
          <label class="pf-field"><span>${esc(T.email)}</span><input type="email" name="email" required autocomplete="email" inputmode="email" placeholder="you@example.com"></label>
          <button class="btn btn-primary" type="submit">${esc(T.send_code)}</button>
        </form>
        <form class="pf-form" id="pf-code-form" hidden novalidate>
          <p class="pf-muted" id="pf-code-sent"></p>
          <label class="pf-field"><span>${esc(T.code)}</span><input name="code" required inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="[0-9]{6}" placeholder="123456"></label>
          <div class="pf-row"><button class="btn btn-primary" type="submit">${esc(T.sign_in)}</button><button class="pf-link" type="button" id="pf-back">${esc(T.other_email)}</button></div>
        </form>
        <p class="pf-msg" role="status" aria-live="polite">${msg ? esc(msg) : ""}</p>
        <p class="pf-note">${esc(T.login_note)}</p>
      </div>`;
    const ef = $("#pf-email-form"), cf = $("#pf-code-form"), m = $(".pf-msg", app);
    let email = "";
    ef.addEventListener("submit", async (e) => {
      e.preventDefault();
      email = ef.email.value.trim().toLowerCase();
      if (!ef.email.checkValidity()) { m.textContent = T.err_email; return; }
      const b = ef.querySelector("button"); b.disabled = true; m.textContent = T.sending;
      try {
        await api("/api/auth/start", { method: "POST", body: { email, lang: LANG } });
        ef.hidden = true; cf.hidden = false; m.textContent = "";
        $("#pf-code-sent").textContent = tpl(T.code_sent, { email });
        cf.code.focus();
      } catch (err) {
        m.textContent = T["err_" + err.message] || (err.status === 429 ? T.err_rate_limited : T.err_generic);
      } finally { b.disabled = false; }
    });
    $("#pf-back").addEventListener("click", () => { cf.hidden = true; ef.hidden = false; m.textContent = ""; });
    cf.addEventListener("submit", async (e) => {
      e.preventDefault();
      const code = cf.code.value.replace(/\D/g, "");
      if (code.length !== 6) { m.textContent = T.err_invalid_code; return; }
      const b = cf.querySelector("button"); b.disabled = true;
      try {
        await api("/api/auth/verify", { method: "POST", body: { email, code, lang: LANG, default_name: T.default_portfolio } });
        await boot();
      } catch (err) {
        m.textContent = T["err_" + err.message] || T.err_generic;
      } finally { b.disabled = false; }
    });
  }

  /* ------------------------------------------------------------------ rendering: signed in */
  function portfolioName(id) {
    if (id === "all") return T.all_portfolios;
    const p = state.portfolios.find((x) => x.id === id);
    return p ? p.name : "";
  }

  function render() {
    if (current !== "all" && !state.portfolios.some((p) => p.id === current)) current = "all";
    localStorage.setItem("pf-current", current);
    const list = positions(current);
    const tot = totals(list);
    const side = [{ id: "all", name: T.all_portfolios }].concat(state.portfolios).map((p) => {
      const v = totals(positions(p.id)).value;
      return `<button class="pf-side-item" data-pid="${esc(p.id)}" aria-current="${p.id === current}"><span class="pf-side-name">${esc(p.name)}</span><span class="pf-side-val">${usd(v)}</span></button>`;
    }).join("");
    const held = list.filter((p) => p.qty > 0 || p.realized !== 0);
    const rows = held.map((p) => `
      <tr data-sym="${esc(p.sym)}">
        <th scope="row"><button class="pf-coin" data-act="txs">${logo(p.sym)}<span><strong>${esc(coinName(p.sym))}</strong><small>${esc(p.sym)}</small></span></button></th>
        <td class="num">${p.noPrice ? `<span class="pf-muted" title="${esc(T.no_price)}">—</span>` : price(p.last)}</td>
        <td class="num" data-dir="${dirOf(p.change24)}">${pct(p.change24)}</td>
        <td class="num"><strong>${usd(p.value)}</strong><small>${qtyFmt(p.qty)} ${esc(p.sym)}</small></td>
        <td class="num hide-sm">${price(p.avgBuy)}</td>
        <td class="num" data-dir="${dirOf(p.pl)}"><strong>${signedUsd(p.pl)}</strong><small>${pct(p.plPct)}</small></td>
        <td class="pf-actions">
          <button class="pf-icon" data-act="add" title="${esc(T.add_transaction)}" aria-label="${esc(T.add_transaction)}">+</button>
          <button class="pf-icon" data-act="txs" title="${esc(T.view_transactions)}" aria-label="${esc(T.view_transactions)}">&#8942;</button>
        </td>
      </tr>`).join("");
    app.innerHTML = `
      <div class="pf-layout">
        <aside class="pf-side">
          <p class="pf-side-head">${esc(T.my_portfolios)}</p>
          <nav class="pf-side-list">${side}</nav>
          <button class="pf-link" data-act="new-portfolio">+ ${esc(T.create_portfolio)}</button>
          <div class="pf-account"><span class="pf-muted">${esc(state.user.email)}</span>
            <button class="pf-link" data-act="logout">${esc(T.sign_out)}</button>
            <button class="pf-link pf-danger" data-act="delete-account">${esc(T.delete_account)}</button></div>
        </aside>
        <section class="pf-main">
          <div class="pf-top">
            <div>
              <p class="pf-kicker">${esc(portfolioName(current))}</p>
              <p class="pf-balance">${usd(tot.value)}</p>
              <p class="pf-change" data-dir="${dirOf(tot.value24)}">${signedUsd(tot.value24)} <span>(${pct(tot.change24)})</span> <small>${esc(T.h24)}</small></p>
            </div>
            <div class="pf-buttons">
              <button class="btn btn-primary" data-act="add">+ ${esc(T.add_transaction)}</button>
              <button class="btn btn-ghost" data-act="import">${esc(T.import)}</button>
              <button class="btn btn-ghost" data-act="export">${esc(T.export)}</button>
              ${current !== "all" ? `<button class="btn btn-ghost" data-act="edit-portfolio">${esc(T.edit_portfolio)}</button>` : ""}
            </div>
          </div>
          <div class="pf-cards">
            <div class="pf-card"><span>${esc(T.total_pl)}</span><strong data-dir="${dirOf(tot.pl)}">${signedUsd(tot.pl)}</strong><small data-dir="${dirOf(tot.pl)}">${pct(tot.plPct)}</small></div>
            <div class="pf-card"><span>${esc(T.invested)}</span><strong>${usd(tot.invested)}</strong><small>${esc(T.realized)}: ${signedUsd(tot.realized)}</small></div>
            <div class="pf-card"><span>${esc(T.best)}</span>${tot.best ? `<strong>${logo(tot.best.sym, 20)} ${esc(tot.best.sym)}</strong><small data-dir="${dirOf(tot.best.change24)}">${pct(tot.best.change24)} · ${esc(T.h24)}</small>` : "<strong>—</strong>"}</div>
            <div class="pf-card"><span>${esc(T.worst)}</span>${tot.worst ? `<strong>${logo(tot.worst.sym, 20)} ${esc(tot.worst.sym)}</strong><small data-dir="${dirOf(tot.worst.change24)}">${pct(tot.worst.change24)} · ${esc(T.h24)}</small>` : "<strong>—</strong>"}</div>
          </div>
          <div class="pf-charts">
            <figure class="pf-chart card-like">
              <div class="pf-chart-head"><figcaption>${esc(T.history)}</figcaption>
                <div class="period-tabs" role="tablist">${["24h", "7d", "30d", "90d", "1y"].map((r) => `<button type="button" role="tab" data-range="${r}" aria-selected="${r === chartRange}">${esc(T["p_" + r])}</button>`).join("")}</div></div>
              <div class="pf-chart-box"><svg viewBox="0 0 600 180" preserveAspectRatio="none" aria-hidden="true"><path class="pf-area" d=""/><path class="pf-line" d=""/></svg><div class="chart-tip" hidden></div><p class="pf-chart-empty pf-muted" hidden></p></div>
            </figure>
            <figure class="pf-alloc card-like"><figcaption>${esc(T.allocation)}</figcaption><div class="pf-donut"></div></figure>
          </div>
          <div class="pf-table-head"><h2>${esc(T.assets)}</h2></div>
          ${held.length ? `<div class="table-scroll"><table class="price-table pf-table">
            <thead><tr><th scope="col">${esc(T.col_name)}</th><th scope="col" class="num">${esc(T.col_price)}</th><th scope="col" class="num">${esc(T.h24)}</th><th scope="col" class="num">${esc(T.col_holdings)}</th><th scope="col" class="num hide-sm">${esc(T.col_avg)}</th><th scope="col" class="num">${esc(T.col_pl)}</th><th scope="col"><span class="visually-hidden">${esc(T.col_actions)}</span></th></tr></thead>
            <tbody>${rows}</tbody></table></div>` : `<div class="pf-empty card-like"><p>${esc(T.empty)}</p><div class="pf-buttons"><button class="btn btn-primary" data-act="add">+ ${esc(T.add_transaction)}</button><button class="btn btn-ghost" data-act="import">${esc(T.import)}</button></div></div>`}
        </section>
      </div>`;
    drawAllocation(list.filter((p) => p.value > 0), tot.value);
    drawHistory();
  }

  /* ------------------------------------------------------------------ allocation donut */
  function drawAllocation(list, total) {
    const box = $(".pf-donut", app);
    if (!box) return;
    if (!(total > 0)) { box.innerHTML = `<p class="pf-muted">—</p>`; return; }
    const top = list.slice(0, 6);
    const rest = list.slice(6).reduce((a, p) => a + p.value, 0);
    const parts = top.map((p) => ({ label: p.sym, v: p.value })).concat(rest > 0 ? [{ label: T.other, v: rest }] : []);
    const colors = ["#f7931a", "#627eea", "#14b8a6", "#e11d48", "#8b5cf6", "#eab308", "#64748b"];
    let a0 = -Math.PI / 2;
    const R = 60, r = 38, cx = 70, cy = 70;
    const arcs = parts.map((p, i) => {
      const a1 = a0 + (p.v / total) * Math.PI * 2 - 0.0001;
      const large = a1 - a0 > Math.PI ? 1 : 0;
      const P = (ang, rad) => `${(cx + rad * Math.cos(ang)).toFixed(2)} ${(cy + rad * Math.sin(ang)).toFixed(2)}`;
      const d = `M${P(a0, R)}A${R} ${R} 0 ${large} 1 ${P(a1, R)}L${P(a1, r)}A${r} ${r} 0 ${large} 0 ${P(a0, r)}Z`;
      a0 = a1 + 0.0001;
      return `<path d="${d}" fill="${colors[i % colors.length]}"/>`;
    }).join("");
    const legend = parts.map((p, i) => `<li><i style="background:${colors[i % colors.length]}"></i><span>${esc(p.label)}</span><b>${fmt("pp", { style: "percent", maximumFractionDigits: 1 }).format(p.v / total)}</b></li>`).join("");
    box.innerHTML = `<svg viewBox="0 0 140 140" width="140" height="140" role="img" aria-label="${esc(T.allocation)}">${arcs}</svg><ul>${legend}</ul>`;
  }

  /* ------------------------------------------------------------------ value history chart */
  const histCache = {};
  const getHist = (sym, range) => (histCache[sym + range] = histCache[sym + range] ||
    fetch(`/api/history?sym=${encodeURIComponent(sym)}&range=${range}`).then((r) => (r.ok ? r.json() : null)).catch(() => null));

  async function drawHistory() {
    const fig = $(".pf-chart", app);
    if (!fig) return;
    const line = $(".pf-line", fig), area = $(".pf-area", fig), empty = $(".pf-chart-empty", fig), tip = $(".chart-tip", fig), box = $(".pf-chart-box", fig);
    const txs = txFor(current).slice().sort((a, b) => a.ts - b.ts);
    const syms = [...new Set(txs.map((t) => t.sym))].filter((s) => quotes[s] && (!FIAT.has(s) || s === "USD"));
    if (!txs.length) { empty.hidden = false; empty.textContent = T.chart_empty; return; }
    const my = (drawHistory.seq = (drawHistory.seq || 0) + 1);
    fig.setAttribute("aria-busy", "true");
    const series = {};
    await Promise.all(syms.map(async (s) => {
      if (STABLE.has(s)) return;
      const h = await getHist(s, chartRange);
      if (h && h.points && h.points.length > 1) series[s] = h.points;
    }));
    if (my !== drawHistory.seq) return;
    fig.removeAttribute("aria-busy");
    const grid = Object.values(series).sort((a, b) => b.length - a.length)[0];
    if (!grid) { empty.hidden = false; empty.textContent = T.chart_empty; line.setAttribute("d", ""); area.setAttribute("d", ""); return; }
    empty.hidden = true;
    const qtyAt = (sym, tsMs) => {
      let q = 0;
      for (const t of txs) {
        if (t.sym !== sym) continue;
        if (t.ts * 1000 > tsMs) break;
        q += t.type === "buy" || t.type === "transfer_in" ? t.qty : -t.qty;
      }
      return Math.max(q, 0);
    };
    const priceAt = (sym, tsMs) => {
      if (STABLE.has(sym)) return 1;
      const s = series[sym];
      if (!s) return quotes[sym] ? quotes[sym][0] : NaN; // no history: current price, so the line has no false jump
      let lo = 0, hi = s.length - 1;
      if (tsMs <= s[0][0]) return s[0][1];
      while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (s[mid][0] <= tsMs) lo = mid; else hi = mid - 1; }
      return s[lo][1];
    };
    const pts = grid.map(([ts]) => {
      let v = 0;
      syms.forEach((s) => { const q = qtyAt(s, ts); if (q > 0) { const p = priceAt(s, ts); if (Number.isFinite(p)) v += q * p; } });
      return [ts, v];
    });
    // the last point follows the live quotes
    const live = totals(positions(current)).value;
    if (Number.isFinite(live)) pts.push([Date.now(), live]);
    const ys = pts.map((p) => p[1]);
    const lo = Math.min(...ys), hi = Math.max(...ys), span = hi - lo || 1;
    const W = 600, H = 180;
    const xy = pts.map((p, i) => [(i / (pts.length - 1)) * W, H - 6 - ((p[1] - lo) / span) * (H - 12)]);
    const d = "M" + xy.map(([x, y]) => x.toFixed(1) + " " + y.toFixed(1)).join("L");
    line.setAttribute("d", d);
    area.setAttribute("d", d + `L${W} ${H}L0 ${H}Z`);
    box.dataset.dir = ys[ys.length - 1] >= ys[0] ? "up" : "down";
    const move = (clientX) => {
      const r = box.getBoundingClientRect();
      const i = Math.round(Math.min(Math.max((clientX - r.left) / r.width, 0), 1) * (pts.length - 1));
      tip.hidden = false;
      tip.innerHTML = `<strong>${usd(pts[i][1])}</strong><span>${esc(dateFmt(pts[i][0] / 1000, chartRange === "24h" || chartRange === "7d"))}</span>`;
      tip.style.left = Math.min(Math.max((i / (pts.length - 1)) * r.width, 70), r.width - 70) + "px";
      box.style.setProperty("--cx", (i / (pts.length - 1)) * r.width + "px");
      box.style.setProperty("--cy", (xy[i][1] / H) * r.height + "px");
      box.classList.add("hovering");
    };
    box.onpointermove = (e) => move(e.clientX);
    box.onpointerdown = (e) => move(e.clientX);
    box.onpointerleave = () => { tip.hidden = true; box.classList.remove("hovering"); };
  }

  /* ------------------------------------------------------------------ dialogs */
  function dialog(html, cls = "") {
    const d = document.createElement("dialog");
    d.className = "pf-dialog " + cls;
    d.innerHTML = `<button class="pf-close" type="button" aria-label="${esc(T.close)}">&times;</button>${html}`;
    document.body.appendChild(d);
    d.addEventListener("close", () => d.remove());
    d.addEventListener("click", (e) => { if (e.target === d) d.close(); });
    $(".pf-close", d).addEventListener("click", () => d.close());
    d.showModal();
    return d;
  }
  const portfolioOptions = (sel) => state.portfolios.map((p) => `<option value="${esc(p.id)}"${p.id === sel ? " selected" : ""}>${esc(p.name)}</option>`).join("");
  const targetPortfolio = () => (current !== "all" ? current : (state.portfolios[0] || {}).id);

  function coinPicker(input, list, onPick) {
    const show = () => {
      const q = input.value.trim().toUpperCase();
      const lq = input.value.trim().toLowerCase();
      const hits = COINS.filter(([s, n]) => !q || s.startsWith(q) || n.toLowerCase().includes(lq)).slice(0, 8);
      list.innerHTML = hits.map(([s, n]) => `<li><button type="button" data-sym="${esc(s)}">${logo(s, 22)}<span>${esc(n)}</span><small>${esc(s)}</small></button></li>`).join("");
      list.hidden = !hits.length;
    };
    input.addEventListener("input", show);
    input.addEventListener("focus", show);
    list.addEventListener("click", (e) => { const b = e.target.closest("button[data-sym]"); if (b) { list.hidden = true; onPick(b.dataset.sym); } });
  }

  function txDialog(opts = {}) {
    const tx = opts.tx;
    let sym = tx ? tx.sym : opts.sym || "";
    let type = tx ? tx.type : "buy";
    const d = dialog(`
      <h2>${esc(tx ? T.edit_transaction : T.add_transaction)}</h2>
      <div class="pf-tabs" role="tablist">
        ${["buy", "sell", "transfer"].map((k) => `<button type="button" data-type="${k}">${esc(T["type_" + k])}</button>`).join("")}
      </div>
      <form class="pf-form" novalidate>
        ${state.portfolios.length > 1 && !tx ? `<label class="pf-field"><span>${esc(T.portfolio)}</span><select name="portfolio">${portfolioOptions(targetPortfolio())}</select></label>` : ""}
        <div class="pf-field pf-coin-field"><span>${esc(T.coin)}</span>
          <input name="coin" autocomplete="off" placeholder="${esc(T.search_coin)}" value="${esc(sym ? coinName(sym) + " (" + sym + ")" : "")}">
          <ul class="pf-coin-list" hidden></ul></div>
        <label class="pf-field pf-transfer-only" hidden><span>${esc(T.direction)}</span><select name="dir"><option value="transfer_in">${esc(T.transfer_in)}</option><option value="transfer_out">${esc(T.transfer_out)}</option></select></label>
        <div class="pf-grid2">
          <label class="pf-field"><span>${esc(T.quantity)}</span><input name="qty" inputmode="decimal" required value="${tx ? tx.qty : ""}"></label>
          <label class="pf-field pf-price-field"><span>${esc(T.price_per_coin)}</span><input name="price" inputmode="decimal" value="${tx ? tx.price : ""}"></label>
        </div>
        <div class="pf-grid2">
          <label class="pf-field"><span>${esc(T.date)}</span><input name="date" type="datetime-local" required value="${toLocalInput(tx ? tx.ts : Math.floor(Date.now() / 1000))}"></label>
          <label class="pf-field"><span>${esc(T.fee)}</span><input name="fee" inputmode="decimal" value="${tx && tx.fee ? tx.fee : ""}" placeholder="0"></label>
        </div>
        <label class="pf-field"><span>${esc(T.note)}</span><input name="note" maxlength="300" value="${esc(tx && tx.note ? tx.note : "")}"></label>
        <p class="pf-total"><span>${esc(T.total)}</span> <strong>—</strong></p>
        <p class="pf-msg" role="status"></p>
        <div class="pf-row"><button class="btn btn-primary" type="submit">${esc(tx ? T.save : T.add_transaction)}</button>
          ${tx ? `<button class="pf-link pf-danger" type="button" data-act="delete">${esc(T.delete)}</button>` : ""}</div>
      </form>`);
    const f = $("form", d);
    const setType = (k) => {
      type = k === "transfer" ? f.dir.value : k;
      $$(".pf-tabs button", d).forEach((b) => b.setAttribute("aria-selected", String(b.dataset.type === (k.startsWith("transfer") ? "transfer" : k))));
      $(".pf-transfer-only", d).hidden = !k.startsWith("transfer");
      $(".pf-price-field span", d).textContent = k.startsWith("transfer") ? T.price_optional : T.price_per_coin;
      total();
    };
    const total = () => {
      const q = num(f.qty.value), p = num(f.price.value), fee = num(f.fee.value) || 0;
      $(".pf-total strong", d).textContent = q > 0 && p >= 0 ? usd(q * p + (type === "sell" ? -fee : fee)) : "—";
    };
    $$(".pf-tabs button", d).forEach((b) => b.addEventListener("click", () => setType(b.dataset.type)));
    f.dir.addEventListener("change", () => setType("transfer"));
    if (tx && tx.type.startsWith("transfer")) f.dir.value = tx.type;
    setType(tx && tx.type.startsWith("transfer") ? "transfer" : type);
    ["qty", "price", "fee"].forEach((n) => f[n].addEventListener("input", total));
    coinPicker(f.coin, $(".pf-coin-list", d), (s) => {
      sym = s;
      f.coin.value = `${coinName(s)} (${s})`;
      if (!tx && quotes[s]) { f.price.value = String(+quotes[s][0].toPrecision(8)); total(); }
      f.qty.focus();
    });
    if (!sym) setTimeout(() => f.coin.focus(), 30);
    f.addEventListener("submit", async (e) => {
      e.preventDefault();
      const m = $(".pf-msg", d);
      const q = num(f.qty.value), p = f.price.value.trim() ? num(f.price.value) : 0, fee = f.fee.value.trim() ? num(f.fee.value) : 0;
      if (!sym) { m.textContent = T.err_coin; return; }
      if (!(q > 0) || !(p >= 0) || !(fee >= 0)) { m.textContent = T.err_number; return; }
      if ((type === "buy" || type === "sell") && !(p > 0)) { m.textContent = T.err_price; return; }
      const item = { sym, type, qty: q, price: p, fee, ts: fromLocalInput(f.date.value), note: f.note.value.trim() || null };
      const btn = $("button[type=submit]", d); btn.disabled = true;
      try {
        if (tx) await api(`/api/portfolio/transactions/${tx.id}`, { method: "PATCH", body: item });
        else await api("/api/portfolio/transactions", { method: "POST", body: { portfolio_id: f.portfolio ? f.portfolio.value : targetPortfolio(), items: [item] } });
        d.close();
        await reload();
      } catch (err) { m.textContent = T.err_generic; btn.disabled = false; }
    });
    const del = $('[data-act="delete"]', d);
    if (del) del.addEventListener("click", async () => {
      if (!confirm(T.confirm_delete_tx)) return;
      await api(`/api/portfolio/transactions/${tx.id}`, { method: "DELETE" });
      d.close();
      await reload();
    });
  }

  function txListDialog(sym) {
    const txs = txFor(current).filter((t) => t.sym === sym).sort((a, b) => b.ts - a.ts);
    const typeName = (t) => T["type_" + t.type] || t.type;
    const d = dialog(`
      <h2 class="pf-dialog-coin">${logo(sym, 32)} ${esc(coinName(sym))} <small>${esc(sym)}</small></h2>
      <div class="table-scroll"><table class="price-table pf-tx-table">
        <thead><tr><th scope="col">${esc(T.col_type)}</th><th scope="col" class="num">${esc(T.col_price)}</th><th scope="col" class="num">${esc(T.quantity)}</th><th scope="col" class="num hide-sm">${esc(T.fee)}</th><th scope="col"><span class="visually-hidden">${esc(T.col_actions)}</span></th></tr></thead>
        <tbody>${txs.map((t) => `<tr data-id="${esc(t.id)}"><th scope="row"><strong>${esc(typeName(t))}</strong><small>${esc(dateFmt(t.ts, true))}${current === "all" ? " · " + esc(portfolioName(t.portfolio_id)) : ""}</small>${t.note ? `<small>${esc(t.note)}</small>` : ""}</th>
          <td class="num">${t.price ? price(t.price) : "—"}</td><td class="num" data-dir="${t.type === "buy" || t.type === "transfer_in" ? "up" : "down"}">${t.type === "buy" || t.type === "transfer_in" ? "+" : "−"}${qtyFmt(t.qty)}</td>
          <td class="num hide-sm">${t.fee ? usd(t.fee) : "—"}</td><td class="pf-actions"><button class="pf-icon" data-act="edit" aria-label="${esc(T.edit)}" title="${esc(T.edit)}">&#9998;</button></td></tr>`).join("")}</tbody></table></div>
      <div class="pf-row"><button class="btn btn-primary" data-act="add">+ ${esc(T.add_transaction)}</button>
        ${current !== "all" ? `<button class="pf-link pf-danger" data-act="remove-coin">${esc(T.remove_coin)}</button>` : ""}</div>`, "pf-wide");
    d.addEventListener("click", async (e) => {
      const b = e.target.closest("button[data-act]");
      if (!b) return;
      if (b.dataset.act === "edit") { const t = txs.find((x) => x.id === b.closest("tr").dataset.id); d.close(); txDialog({ tx: t }); }
      if (b.dataset.act === "add") { d.close(); txDialog({ sym }); }
      if (b.dataset.act === "remove-coin" && confirm(tpl(T.confirm_remove_coin, { coin: sym }))) {
        await api(`/api/portfolio/coin?portfolio_id=${encodeURIComponent(current)}&sym=${encodeURIComponent(sym)}`, { method: "DELETE" });
        d.close(); await reload();
      }
    });
  }

  function portfolioDialog(edit) {
    const p = edit ? state.portfolios.find((x) => x.id === current) : null;
    const d = dialog(`
      <h2>${esc(p ? T.edit_portfolio : T.create_portfolio)}</h2>
      <form class="pf-form" novalidate>
        <label class="pf-field"><span>${esc(T.portfolio_name)}</span><input name="name" maxlength="60" required value="${esc(p ? p.name : "")}"></label>
        <p class="pf-msg" role="status"></p>
        <div class="pf-row"><button class="btn btn-primary" type="submit">${esc(p ? T.save : T.create)}</button>
          ${p && state.portfolios.length > 1 ? `<button class="pf-link pf-danger" type="button" data-act="delete">${esc(T.delete_portfolio)}</button>` : ""}</div>
      </form>`);
    const f = $("form", d);
    f.name.focus();
    f.addEventListener("submit", async (e) => {
      e.preventDefault();
      const name = f.name.value.trim();
      if (!name) return;
      try {
        if (p) await api(`/api/portfolio/portfolios/${p.id}`, { method: "PATCH", body: { name } });
        else { const n = await api("/api/portfolio/portfolios", { method: "POST", body: { name } }); current = n.id; }
        d.close(); await reload();
      } catch (err) { $(".pf-msg", d).textContent = T["err_" + err.message] || T.err_generic; }
    });
    const del = $('[data-act="delete"]', d);
    if (del) del.addEventListener("click", async () => {
      if (!confirm(tpl(T.confirm_delete_portfolio, { name: p.name }))) return;
      await api(`/api/portfolio/portfolios/${p.id}`, { method: "DELETE" });
      current = "all"; d.close(); await reload();
    });
  }

  /* ------------------------------------------------------------------ CSV import */
  function parseCSV(text) {
    text = text.replace(/^﻿/, "");
    const firstLine = text.split(/\r?\n/).find((l) => l.trim()) || "";
    const delim = [",", ";", "\t"].map((c) => [c, firstLine.split(c).length]).sort((a, b) => b[1] - a[1])[0][0];
    const rows = [];
    let row = [], cell = "", q = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (q) {
        if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; }
        else cell += c;
      } else if (c === '"') q = true;
      else if (c === delim) { row.push(cell); cell = ""; }
      else if (c === "\n" || c === "\r") {
        if (c === "\r" && text[i + 1] === "\n") i++;
        row.push(cell); cell = "";
        if (row.some((x) => x.trim() !== "")) rows.push(row);
        row = [];
      } else cell += c;
    }
    row.push(cell);
    if (row.some((x) => x.trim() !== "")) rows.push(row);
    return rows;
  }

  const norm = (s) => String(s || "").trim().toLowerCase().replace(/\s+/g, " ");
  const FIELDS = ["sym", "type", "qty", "price", "total", "fee", "date", "note", "id"];
  const GUESS = {
    sym: /^(coin )?(symbol|ticker|asset|coin|currency|token|crypto|cryptocurrency|coin symbol|base asset)$/,
    type: /^(transaction )?(type|side|action|operation|transaction type|kind)$/,
    qty: /^(amount|quantity|qty|volume|quantity transacted|units|coins|amount \(coin\)|filled|size)$/,
    price: /^(price|price \(usd\)|price per coin|spot price at transaction|price at transaction|unit price|rate|price usd|buy price|execution price)$/,
    total: /^(total|total \(usd\)|total \(inclusive of fees and\/or spread\)|subtotal|cost|value|total value|total cost|amount \(usd\)|total spent|proceeds)$/,
    fee: /^(fee|fees|fee \(usd\)|fees and\/or spread|commission)$/,
    date: /^(date|time|timestamp|date \(utc\)|time \(utc\)|datetime|date time|created at|transaction date|trade date|date\/time)$/,
    note: /^(note|notes|memo|comment|comments|description)$/,
    id: /^(id|transaction id|tx id|txid|trade id|order id)$/,
  };

  function findHeader(rows) {
    let best = 0, bestScore = 0;
    rows.slice(0, 25).forEach((r, i) => {
      const score = r.filter((c) => Object.values(GUESS).some((re) => re.test(norm(c)))).length;
      if (score > bestScore) { bestScore = score; best = i; }
    });
    return bestScore >= 2 ? best : -1;
  }

  function parseDate(s) {
    s = String(s || "").trim();
    if (!s) return NaN;
    if (/^\d{10}(\.\d+)?$/.test(s)) return Math.floor(+s);
    if (/^\d{13}$/.test(s)) return Math.floor(+s / 1000);
    let m = s.match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?\s*(Z|UTC|[+-]\d{2}:?\d{2})?$/i);
    if (m) {
      const tz = !m[7] || /^(z|utc)$/i.test(m[7]) ? "Z" : m[7].replace(/^([+-]\d{2})(\d{2})$/, "$1:$2");
      return Math.floor(Date.parse(`${m[1]}-${m[2]}-${m[3]}T${m[4]}:${m[5]}:${m[6] || "00"}${tz}`) / 1000);
    }
    m = s.match(/^(\d{1,2})[./](\d{1,2})[./](\d{4})(?:[ ,]+(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(am|pm)?)?/i);
    if (m) {
      let [, a, b, y, hh = "0", mm = "0", ss = "0", ap] = m;
      let mon = +a, day = +b;
      if (s.includes(".") || +a > 12) { day = +a; mon = +b; } // 31.12.2024 or 31/12/2024
      let h = +hh;
      if (ap) { h = h % 12 + (/pm/i.test(ap) ? 12 : 0); }
      return Math.floor(Date.UTC(+y, mon - 1, day, h, +mm, +ss) / 1000);
    }
    const t = Date.parse(s.replace(/ UTC$/i, "Z"));
    return Number.isFinite(t) ? Math.floor(t / 1000) : NaN;
  }

  function symOf(v) {
    const s = String(v || "").trim();
    if (!s) return "";
    const up = s.toUpperCase().replace(/[^A-Z0-9]/g, "");
    if (COIN[up]) return up;
    const m = s.match(/\(([A-Za-z0-9]{2,12})\)/);
    if (m && COIN[m[1].toUpperCase()]) return m[1].toUpperCase();
    const byName = COINS.find(([, n]) => n.toLowerCase() === s.toLowerCase());
    if (byName) return byName[0];
    return up.slice(0, 12);
  }

  function typeOf(v, qty) {
    const s = norm(v);
    if (!s) return qty < 0 ? "sell" : "buy";
    if (/convert/.test(s)) return "convert";
    if (/(^|\b)(sell|sold|advanced trade sell|advance trade sell)/.test(s)) return "sell";
    if (/(^|\b)(buy|bought|purchase|advanced trade buy|advance trade buy)/.test(s)) return "buy";
    if (/(transfer out|withdraw|send|sent|outgoing|out$)/.test(s)) return "transfer_out";
    if (/(transfer in|deposit|receive|received|incoming|reward|staking|stake income|interest|airdrop|learning|earn|income|bonus|in$)/.test(s)) return "transfer_in";
    if (/transfer/.test(s)) return qty < 0 ? "transfer_out" : "transfer_in";
    return "";
  }

  function isCoinbase(head) {
    const h = head.map(norm);
    return h.includes("transaction type") && h.includes("asset") && h.includes("quantity transacted");
  }

  /* map rows to transactions. cols: field -> column index */
  function toItems(rows, cols, source) {
    const items = [], skipped = [];
    const get = (r, f) => (cols[f] >= 0 ? r[cols[f]] : "");
    rows.forEach((r, i) => {
      const rawQty = num(get(r, "qty"));
      let type = typeOf(get(r, "type"), rawQty);
      const sym = symOf(get(r, "sym"));
      const ts = parseDate(get(r, "date"));
      const qty = Math.abs(rawQty);
      let pr = num(get(r, "price"));
      const total = Math.abs(num(get(r, "total")));
      const fee = Math.abs(num(get(r, "fee"))) || 0;
      const note = String(get(r, "note") || "").trim();
      const id = String(get(r, "id") || "").trim() || `${source}-${sym}-${ts}-${rawQty}-${i}`;
      if (type === "convert") {
        // Coinbase: "Converted 0.0123 ETH to 30.5 USDC"
        const m = note.match(/convert(?:ed)?\s+([\d.,]+)\s+([A-Z0-9]+)\s+to\s+([\d.,]+)\s+([A-Z0-9]+)/i);
        const sub = Math.abs(num(r[cols.subtotal])) || total;
        if (m && Number.isFinite(ts)) {
          const q1 = num(m[1]), s1 = m[2].toUpperCase(), q2 = num(m[3]), s2 = m[4].toUpperCase();
          if (q1 > 0 && q2 > 0) {
            items.push({ sym: s1, type: "sell", qty: q1, price: sub > 0 ? sub / q1 : pr || 0, fee, ts, note: note.slice(0, 300), source, ext_id: id + "-out" });
            items.push({ sym: s2, type: "buy", qty: q2, price: sub > 0 ? sub / q2 : 0, fee: 0, ts, note: note.slice(0, 300), source, ext_id: id + "-in" });
            return;
          }
        }
        skipped.push({ row: i + 1, why: T.skip_convert });
        return;
      }
      if (!type) { skipped.push({ row: i + 1, why: tpl(T.skip_type, { type: get(r, "type") }) }); return; }
      if (!sym || FIAT.has(sym)) { skipped.push({ row: i + 1, why: tpl(T.skip_fiat, { coin: sym || "?" }) }); return; }
      if (!(qty > 0)) { skipped.push({ row: i + 1, why: T.skip_qty }); return; }
      if (!Number.isFinite(ts)) { skipped.push({ row: i + 1, why: T.skip_date }); return; }
      if (!(pr > 0) && total > 0) pr = Math.max(total - (type === "buy" ? fee : -fee), 0) / qty;
      if (!(pr >= 0)) pr = 0;
      if ((type === "buy" || type === "sell") && !(pr > 0)) type = type === "buy" ? "transfer_in" : "transfer_out";
      items.push({ sym, type, qty, price: pr, fee, ts, note: note.slice(0, 300) || null, source, ext_id: id.slice(0, 120) });
    });
    return { items, skipped };
  }

  function guessCols(head) {
    const cols = {};
    FIELDS.forEach((f) => { cols[f] = head.findIndex((h) => GUESS[f].test(norm(h))); });
    cols.subtotal = head.findIndex((h) => norm(h) === "subtotal");
    if (cols.total === cols.subtotal && cols.subtotal >= 0) {
      const t2 = head.findIndex((h, i) => i !== cols.subtotal && GUESS.total.test(norm(h)));
      if (t2 >= 0) cols.total = t2;
    }
    return cols;
  }

  function importDialog() {
    const d = dialog(`
      <h2>${esc(T.import_title)}</h2>
      <p class="pf-muted">${esc(T.import_text)}</p>
      <ul class="pf-howto">
        <li><strong>Coinbase:</strong> ${esc(T.howto_coinbase)}</li>
        <li><strong>CoinMarketCap:</strong> ${esc(T.howto_cmc)}</li>
        <li><strong>${esc(T.other_csv)}:</strong> ${esc(T.howto_other)}</li>
      </ul>
      <label class="pf-drop"><input type="file" accept=".csv,text/csv,text/plain" hidden><span>${esc(T.choose_file)}</span></label>
      <div class="pf-import-step"></div>`, "pf-wide");
    const input = $("input[type=file]", d), step = $(".pf-import-step", d), drop = $(".pf-drop", d);
    const handle = async (file) => {
      if (!file) return;
      await coinsReady;
      const text = await file.text();
      const rows = parseCSV(text);
      const hi = findHeader(rows);
      if (hi < 0) { step.innerHTML = `<p class="pf-msg">${esc(T.err_csv)}</p>`; return; }
      const head = rows[hi], data = rows.slice(hi + 1).filter((r) => r.length >= 2);
      const coinbase = isCoinbase(head);
      const cmc = !coinbase && /coinmarketcap/i.test(file.name + text.slice(0, 300));
      const source = coinbase ? "coinbase" : cmc ? "coinmarketcap" : "csv";
      const cols = guessCols(head);
      showMapping(head, data, cols, source, coinbase);
    };
    input.addEventListener("change", () => handle(input.files[0]));
    drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
    drop.addEventListener("dragleave", () => drop.classList.remove("over"));
    drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); handle(e.dataTransfer.files[0]); });

    function showMapping(head, data, cols, source, auto) {
      const need = ["sym", "qty", "date"];
      const ok = need.every((f) => cols[f] >= 0) && (cols.price >= 0 || cols.total >= 0 || cols.type >= 0);
      const opt = (f) => `<label class="pf-field"><span>${esc(T["map_" + f])}</span><select data-f="${f}"><option value="-1">—</option>${head.map((h, i) => `<option value="${i}"${cols[f] === i ? " selected" : ""}>${esc(h)}</option>`).join("")}</select></label>`;
      step.innerHTML = `
        <p class="pf-detected">${esc(tpl(T.detected, { source: source === "coinbase" ? "Coinbase" : source === "coinmarketcap" ? "CoinMarketCap" : T.other_csv, rows: data.length }))}</p>
        <details class="pf-mapping"${ok && auto ? "" : " open"}><summary>${esc(T.columns)}</summary><div class="pf-grid3">${["sym", "type", "qty", "price", "total", "fee", "date", "note"].map(opt).join("")}</div></details>
        <div class="pf-preview"></div>`;
      const refresh = () => {
        $$("select[data-f]", step).forEach((s) => { cols[s.dataset.f] = +s.value; });
        preview(data, cols, source);
      };
      $$("select[data-f]", step).forEach((s) => s.addEventListener("change", refresh));
      refresh();
    }

    function preview(data, cols, source) {
      const box = $(".pf-preview", step);
      if (cols.sym < 0 || cols.qty < 0 || cols.date < 0) { box.innerHTML = `<p class="pf-msg">${esc(T.err_mapping)}</p>`; return; }
      const { items, skipped } = toItems(data, cols, source);
      const coins = [...new Set(items.map((x) => x.sym))];
      const unknown = coins.filter((s) => !COIN[s] && !STABLE.has(s));
      const types = items.reduce((a, x) => ((a[x.type] = (a[x.type] || 0) + 1), a), {});
      box.innerHTML = `
        <ul class="pf-summary">
          <li><strong>${items.length}</strong> ${esc(T.will_import)}</li>
          <li>${Object.entries(types).map(([k, v]) => `${esc(T["type_" + k])}: ${v}`).join(" · ")}</li>
          <li>${esc(T.coins_found)}: ${coins.slice(0, 20).map(esc).join(", ")}${coins.length > 20 ? "…" : ""}</li>
          ${unknown.length ? `<li class="pf-warn">${esc(tpl(T.unknown_coins, { coins: unknown.join(", ") }))}</li>` : ""}
          ${skipped.length ? `<li class="pf-warn">${esc(tpl(T.skipped_rows, { n: skipped.length }))}<details><summary>${esc(T.details)}</summary><ul>${skipped.slice(0, 50).map((s) => `<li>${esc(T.row)} ${s.row}: ${esc(s.why)}</li>`).join("")}</ul></details></li>` : ""}
        </ul>
        <form class="pf-form pf-import-form">
          <label class="pf-field"><span>${esc(T.import_into)}</span><select name="target"><option value="new">${esc(T.new_portfolio)}</option>${portfolioOptions(targetPortfolio())}</select></label>
          <label class="pf-field pf-newname"><span>${esc(T.portfolio_name)}</span><input name="name" maxlength="60" value="${esc(source === "coinbase" ? "Coinbase" : source === "coinmarketcap" ? "CoinMarketCap" : T.imported)}"></label>
          <p class="pf-msg" role="status"></p>
          <button class="btn btn-primary" type="submit"${items.length ? "" : " disabled"}>${esc(tpl(T.import_n, { n: items.length }))}</button>
        </form>`;
      const f = $(".pf-import-form", box);
      const sync = () => { $(".pf-newname", box).hidden = f.target.value !== "new"; };
      f.target.addEventListener("change", sync); sync();
      f.addEventListener("submit", async (e) => {
        e.preventDefault();
        const btn = $("button[type=submit]", f); btn.disabled = true;
        const m = $(".pf-msg", f);
        try {
          let pid = f.target.value;
          if (pid === "new") pid = (await api("/api/portfolio/portfolios", { method: "POST", body: { name: f.name.value.trim() || T.imported } })).id;
          let added = 0, dup = 0;
          for (let i = 0; i < items.length; i += 1000) {
            m.textContent = tpl(T.importing, { done: i, n: items.length });
            const r = await api("/api/portfolio/transactions", { method: "POST", body: { portfolio_id: pid, items: items.slice(i, i + 1000) } });
            added += r.added; dup += r.skipped - (r.invalid || 0);
          }
          current = pid;
          d.close();
          await reload();
          toast(tpl(T.imported_n, { n: added }) + (dup > 0 ? " " + tpl(T.duplicates, { n: dup }) : ""));
        } catch (err) { m.textContent = T["err_" + err.message] || T.err_generic; btn.disabled = false; }
      });
    }
  }

  /* ------------------------------------------------------------------ export */
  function download(name, text, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type }));
    a.download = name;
    document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  }
  const csvCell = (v) => { const s = String(v == null ? "" : v); return /[",\n;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  function exportDialog() {
    const d = dialog(`
      <h2>${esc(T.export_title)}</h2>
      <p class="pf-muted">${esc(T.export_text)}</p>
      <div class="pf-row"><button class="btn btn-primary" data-act="csv">${esc(T.export_tx_csv)}</button><button class="btn btn-ghost" data-act="hold">${esc(T.export_holdings_csv)}</button></div>`);
    d.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-act]");
      if (!b) return;
      const day = new Date().toISOString().slice(0, 10);
      const slug = portfolioName(current).replace(/[^\p{L}\p{N}]+/gu, "-").toLowerCase() || "portfolio";
      if (b.dataset.act === "csv") {
        const head = ["Portfolio", "Date (UTC)", "Coin", "Type", "Quantity", "Price (USD)", "Fee (USD)", "Total (USD)", "Note", "ID"];
        const lines = txFor(current).slice().sort((a, b2) => a.ts - b2.ts).map((t) => [portfolioName(t.portfolio_id), new Date(t.ts * 1000).toISOString().replace(".000", ""), t.sym,
          { buy: "Buy", sell: "Sell", transfer_in: "Transfer In", transfer_out: "Transfer Out" }[t.type], t.qty, t.price, t.fee, +(t.qty * t.price).toFixed(8), t.note || "", t.id].map(csvCell).join(","));
        download(`plainbtc-${slug}-transactions-${day}.csv`, "﻿" + head.join(",") + "\n" + lines.join("\n") + "\n", "text/csv");
      } else {
        const head = ["Coin", "Name", "Holdings", "Price (USD)", "Value (USD)", "Avg buy price (USD)", "Profit/Loss (USD)", "Profit/Loss %"];
        const lines = positions(current).filter((p) => p.qty > 0).map((p) => [p.sym, coinName(p.sym), p.qty, p.last, +(p.value || 0).toFixed(2), Number.isFinite(p.avgBuy) ? +p.avgBuy.toFixed(8) : "", +p.pl.toFixed(2), Number.isFinite(p.plPct) ? +p.plPct.toFixed(2) : ""].map(csvCell).join(","));
        download(`plainbtc-${slug}-holdings-${day}.csv`, "﻿" + head.join(",") + "\n" + lines.join("\n") + "\n", "text/csv");
      }
      d.close();
    });
  }

  function toast(msg) {
    const t = document.createElement("div");
    t.className = "pf-toast"; t.setAttribute("role", "status"); t.textContent = msg;
    document.body.appendChild(t);
    setTimeout(() => t.remove(), 5000);
  }

  /* ------------------------------------------------------------------ events */
  app.addEventListener("click", async (e) => {
    const side = e.target.closest(".pf-side-item");
    if (side) { current = side.dataset.pid; render(); return; }
    const tab = e.target.closest(".pf-chart .period-tabs button");
    if (tab) { chartRange = tab.dataset.range; $$(".pf-chart .period-tabs button", app).forEach((b) => b.setAttribute("aria-selected", String(b === tab))); drawHistory(); return; }
    const b = e.target.closest("[data-act]");
    if (!b) return;
    const sym = b.closest("tr") && b.closest("tr").dataset.sym;
    switch (b.dataset.act) {
      case "add": txDialog({ sym }); break;
      case "txs": txListDialog(sym); break;
      case "import": importDialog(); break;
      case "export": exportDialog(); break;
      case "new-portfolio": portfolioDialog(false); break;
      case "edit-portfolio": portfolioDialog(true); break;
      case "logout": await api("/api/auth/logout", { method: "POST", body: {} }).catch(() => {}); state.user = null; renderSignedOut(); break;
      case "delete-account":
        if (prompt(tpl(T.confirm_delete_account, { word: T.delete_word })) === T.delete_word) {
          await api("/api/portfolio/account", { method: "DELETE" });
          state.user = null; renderSignedOut(T.account_deleted);
        }
        break;
      default: break;
    }
  });

  /* ------------------------------------------------------------------ boot */
  async function reload() {
    const j = await api("/api/portfolio");
    state = { user: j.user, portfolios: j.portfolios, transactions: j.transactions };
    render();
  }

  async function boot() {
    app.setAttribute("aria-busy", "true");
    await Promise.all([coinsReady, loadQuotes()]);
    try {
      await reload();
    } catch (err) {
      if (err.status === 401) renderSignedOut();
      else renderSignedOut(err.message === "storage_unavailable" ? T.err_storage : T.err_generic);
    }
    app.removeAttribute("aria-busy");
  }
  boot();
  // quotes every 30 s while the tab is visible; the numbers on the page follow
  setInterval(async () => {
    if (document.hidden || !state.user || document.querySelector("dialog[open]")) return;
    await loadQuotes();
    render();
  }, 30000);
})();
