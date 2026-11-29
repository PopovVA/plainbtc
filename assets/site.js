(()=>{const menus=document.querySelectorAll("details.lang-menu");if(menus.length){const closeAll=e=>{menus.forEach(m=>{if(m!==e)m.open=false})};document.addEventListener("click",e=>{menus.forEach(m=>{if(m.open&&!m.contains(e.target))m.open=false})});document.addEventListener("keydown",e=>{if(e.key==="Escape")closeAll()});menus.forEach(m=>{m.addEventListener("toggle",()=>{if(m.open)closeAll(m)})})}try{if(navigator.webdriver)return;const ua=navigator.userAgent||"";if(/bot|crawl|spider|slurp|bingpreview|facebookexternalhit|embedly|quora|pinterest|redditbot|whatsapp|telegram|discordbot|preview|headless|lighthouse|pagespeed/i.test(ua))return;const u=new URL(location.href);let rh="";try{if(document.referrer)rh=new URL(document.referrer).hostname}catch(_){}const w=window.innerWidth||0;const body=JSON.stringify({path:u.pathname||"/",lang:(document.documentElement.lang||"en").slice(0,16),referrer_host:rh.slice(0,253),utm_source:(u.searchParams.get("utm_source")||"").slice(0,64),utm_medium:(u.searchParams.get("utm_medium")||"").slice(0,64),utm_campaign:(u.searchParams.get("utm_campaign")||"").slice(0,128),device:w<768?"mobile":w<1024?"tablet":"desktop"});if(navigator.sendBeacon)navigator.sendBeacon("/api/hit",new Blob([body],{type:"application/json"}));else fetch("/api/hit",{method:"POST",body,headers:{"content-type":"application/json"},keepalive:true}).catch(()=>{})}catch(_){}})();
(()=>{const f=document.querySelector("form.newsletter-form");if(!f)return;const st=f.parentElement.querySelector(".nl-status");const btn=f.querySelector("button");const src=f.querySelector('input[name="source"]');if(src&&!src.value)src.value=location.pathname;const show=(t,ok)=>{st.textContent=t;st.className="nl-status "+(ok?"ok":"err")};f.addEventListener("submit",async e=>{e.preventDefault();const em=f.elements.email;if(!em.value||!em.checkValidity()){show(f.dataset.invalid,false);em.focus();return}const label=btn.textContent;btn.disabled=true;btn.textContent=f.dataset.sending;try{const r=await fetch(f.action,{method:"POST",headers:{Accept:"application/json"},body:new FormData(f)});let j={};try{j=await r.json()}catch(_){}if(r.ok&&j.status==="ok"){show(f.dataset.ok,true);em.value=""}else if(r.status===429)show(f.dataset.rate,false);else if(r.status===400)show(f.dataset.invalid,false);else show(f.dataset.error,false)}catch(_){show(f.dataset.error,false)}finally{btn.disabled=false;btn.textContent=label}})})();
(()=>{try{const partnerOf=a=>{const d=a.getAttribute("data-partner");if(d)return d.slice(0,32);const h=a.href||"";if(/coinbase\.com\/join/i.test(h))return"coinbase";if(/gemini\.com/i.test(h))return"gemini";if(/river\.com/i.test(h))return"river";if(/uphold\.com/i.test(h))return"uphold";return""};const send=a=>{const partner=partnerOf(a);if(!partner)return;const u=new URL(location.href);let rh="";try{if(document.referrer)rh=new URL(document.referrer).hostname}catch(_){}const body=JSON.stringify({partner,path:u.pathname||"/",lang:(document.documentElement.lang||"en").slice(0,16),referrer_host:rh.slice(0,253),utm_source:(u.searchParams.get("utm_source")||"").slice(0,64)});if(navigator.sendBeacon)navigator.sendBeacon("/api/click",new Blob([body],{type:"application/json"}));else fetch("/api/click",{method:"POST",body,headers:{"content-type":"application/json"},keepalive:true}).catch(()=>{})};document.addEventListener("click",e=>{const t=e.target;if(!t||!t.closest)return;const a=t.closest("a[data-partner], a[rel~='sponsored']");if(a)send(a)},true)}catch(_){}})();

/* ---------------------------------------------------------------------------------------------
   Interface: theme switch, scroll motion and reading aids. No dependencies.
   Everything here is an enhancement: pages read and navigate the same without it, and
   prefers-reduced-motion turns the animated parts off. Source of truth is assets/site.js;
   tools/build_i18n.py publishes it as assets/site.<hash>.js.
   --------------------------------------------------------------------------------------------- */
(() => {
  const root = document.documentElement;
  const mq = (q) => window.matchMedia(q);
  const reduce = mq("(prefers-reduced-motion: reduce)").matches;
  const fine = mq("(hover: hover) and (pointer: fine)").matches;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
  const header = $(".site-header");
  const scrollJobs = [];

  /* ---- light / dark theme (saved choice is applied before first paint by the inline head script) */
  const themeBtn = $(".theme-toggle");
  if (themeBtn) {
    const current = () => root.dataset.theme || (mq("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    const paint = (t) => {
      themeBtn.setAttribute("aria-pressed", String(t === "dark"));
      $$('meta[name="theme-color"]').forEach((m) => { m.content = t === "dark" ? "#080e1d" : "#f4efe4"; });
    };
    const apply = (t) => {
      root.dataset.theme = t;
      try { localStorage.setItem("plainbtc-theme", t); } catch (_) {}
      paint(t);
    };
    themeBtn.hidden = false;
    if (root.dataset.theme) paint(root.dataset.theme);
    themeBtn.addEventListener("click", () => {
      const next = current() === "dark" ? "light" : "dark";
      if (reduce || !document.startViewTransition) return apply(next);
      const r = themeBtn.getBoundingClientRect();
      root.style.setProperty("--vt-x", `${r.left + r.width / 2}px`);
      root.style.setProperty("--vt-y", `${r.top + r.height / 2}px`);
      root.classList.add("theme-vt");
      const vt = document.startViewTransition(() => apply(next));
      vt.ready.catch(() => {});   // a second click skips the running transition; that is not an error
      vt.finished.catch(() => {}).finally(() => root.classList.remove("theme-vt"));
    });
  }

  /* ---- mobile menu: close on Escape or after picking a link */
  const navToggle = $("#nav-toggle");
  if (navToggle) {
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") navToggle.checked = false; });
    $$(".nav a").forEach((a) => a.addEventListener("click", () => { navToggle.checked = false; }));
  }

  /* ---- headline ticker: loop it (it is a plain scrollable list otherwise) */
  const ticker = $(".ticker");
  if (ticker && !reduce) {
    const track = $(".ticker-track", ticker);
    if (track && track.children.length > 2) {
      const copy = track.cloneNode(true);
      copy.setAttribute("aria-hidden", "true");
      $$("a", copy).forEach((a) => { a.tabIndex = -1; });
      track.after(copy);
      // Calm reading pace: about 12px per second, so a headline can be read before it leaves.
      ticker.style.setProperty("--ticker-time", `${Math.max(90, Math.round(track.scrollWidth / 12))}s`);
      ticker.classList.add("is-live");
    }
  }

  /* ---- hero: noise on the left resolves into one plain line; the divider follows scroll and pointer */
  const art = $(".hero-art");
  if (art) {
    const svg = $(".wave", art), noise = $(".wave-noise", art), plain = $(".wave-plain", art);
    let w = 0, h = 0, lens = reduce ? 0.6 : 1, base = 0.6, target = 0.6, t = 0, raf = 0, seen = true, hovering = false;
    const rnd = (i) => { const x = Math.sin(i * 127.1) * 43758.5453; return x - Math.floor(x); };
    const vnoise = (x) => { const i = Math.floor(x), f = x - i, u = f * f * (3 - 2 * f); return (rnd(i) * (1 - u) + rnd(i + 1) * u) * 2 - 1; };
    const size = () => {
      const r = art.getBoundingClientRect();
      w = Math.max(1, r.width); h = Math.max(1, r.height);
      svg.setAttribute("viewBox", `0 0 ${w.toFixed(0)} ${h.toFixed(0)}`);
    };
    const draw = () => {
      lens += (target - lens) * 0.135;
      const lx = lens * w, mid = h / 2, step = 7, reach = Math.max(180, w * 0.3);
      let d = "";
      for (let x = 0; x < lx; x += step) {
        const amp = h * 0.42 * Math.pow(clamp((lx - x) / reach), 1.35);
        const n = vnoise(x * 0.11 + t * 2.1) * 0.62 + vnoise(x * 0.37 - t * 3.3) * 0.38;
        d += `${x ? "L" : "M"}${x.toFixed(1)} ${(mid + n * amp).toFixed(1)}`;
      }
      d += `${d ? "L" : "M"}${lx.toFixed(1)} ${mid.toFixed(1)}`;
      noise.setAttribute("d", d);
      plain.setAttribute("d", `M${lx.toFixed(1)} ${mid.toFixed(1)}H${w.toFixed(1)}`);
      const lv = (lens * 100).toFixed(1);
      if (lv !== lastLens) { lastLens = lv; art.style.setProperty("--lens", lv + "%"); }
    };
    // 30 frames a second is plenty for a slow wave and halves the main-thread work
    // It also rests when nobody interacts: moving for 6 s after load, scroll or pointer, then still.
    let lastLens = "", lastFrame = 0, awakeUntil = performance.now() + 6000;
    const tick = (now) => {
      if (now - lastFrame >= 32) { lastFrame = now; t += 0.022; draw(); }
      const settled = Math.abs(target - lens) < 0.002;
      raf = seen && !document.hidden && (now < awakeUntil || !settled) ? requestAnimationFrame(tick) : 0;
    };
    const wake = () => {
      awakeUntil = performance.now() + 6000;
      if (!raf && !reduce && seen && !document.hidden) raf = requestAnimationFrame(tick);
    };
    size(); draw();
    window.addEventListener("resize", () => { size(); draw(); }, { passive: true });
    if (!reduce) {
      if ("IntersectionObserver" in window) new IntersectionObserver((es) => { seen = es[0].isIntersecting; wake(); }).observe(art);
      document.addEventListener("visibilitychange", wake);
      scrollJobs.push((y) => { base = 0.6 - clamp(y / (window.innerHeight * 0.75)) * 0.4; if (!hovering) target = base; wake(); });
      if (fine) {
        art.addEventListener("pointermove", (e) => { hovering = true; target = clamp((e.clientX - art.getBoundingClientRect().left) / w, 0.06, 0.94); wake(); });
        art.addEventListener("pointerleave", () => { hovering = false; target = base; });
      }
      wake();
    } else { lens = target; draw(); }
  }

  /* ---- reveal on scroll (only elements that start below the fold) */
  if (!reduce && "IntersectionObserver" in window) {
    const sel = ".card, .guide-list li, .section-head, .loop > *, .about-box .disclosure, .article-figure, .takeaways, .mid-cta, .cta, .soft-guide, .content > .community-box, .content > .newsletter-box, .related, .sources";
    const vh = window.innerHeight;
    const items = $$(sel).filter((el) => el.getBoundingClientRect().top > vh * 0.92);
    if (items.length) {
      const io = new IntersectionObserver((entries) => {
        entries.forEach((en) => {
          if (!en.isIntersecting) return;
          const el = en.target;
          io.unobserve(el);
          el.classList.add("in");
          setTimeout(() => { el.classList.remove("reveal", "in"); el.style.removeProperty("--d"); }, 1500);
        });
      }, { rootMargin: "0px 0px -7% 0px", threshold: 0.05 });
      items.forEach((el) => {
        const sibs = el.parentElement ? Array.from(el.parentElement.children) : [];
        el.style.setProperty("--d", String(el.matches(".card, .guide-list li") ? sibs.indexOf(el) % 3 : 0));
        el.classList.add("reveal");
        io.observe(el);
      });
      root.classList.add("anim");
    }
  }

  /* ---- stats count up when they come into view */
  const counters = $$(".stat dd[data-count]");
  if (counters.length && !reduce && "IntersectionObserver" in window) {
    const run = (el) => {
      const end = Number(el.dataset.count) || 0, t0 = performance.now(), dur = 1200;
      const step = (now) => {
        const k = clamp((now - t0) / dur), e = 1 - Math.pow(1 - k, 4);
        el.textContent = String(Math.round(end * e));
        if (k < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    };
    const io = new IntersectionObserver((es) => es.forEach((en) => { if (en.isIntersecting) { io.unobserve(en.target); run(en.target); } }), { threshold: 0.6 });
    counters.forEach((el) => io.observe(el));
  }

  /* ---- pointer extras: spotlight that follows the cursor, slightly magnetic buttons */
  if (fine && !reduce) {
    document.addEventListener("pointermove", (e) => {
      const el = e.target.closest && e.target.closest(".card, .newsletter-box, .mid-cta, .cta");
      if (!el) return;
      const r = el.getBoundingClientRect();
      el.style.setProperty("--mx", `${e.clientX - r.left}px`);
      el.style.setProperty("--my", `${e.clientY - r.top}px`);
    }, { passive: true });
    $$(".btn, .cta-button, .newsletter-form button").forEach((b) => {
      b.addEventListener("pointermove", (e) => {
        const r = b.getBoundingClientRect();
        b.style.transform = `translate(${((e.clientX - r.left) / r.width - 0.5) * 10}px, ${((e.clientY - r.top) / r.height - 0.5) * 8}px)`;
      });
      b.addEventListener("pointerleave", () => { b.style.transform = ""; });
    });
  }

  /* ---- article pages: reading progress, table of contents, copy link, mobile newsletter bar */
  const main = $("main.article-page");
  const article = main && $("article.content", main);
  if (article) {
    let progress = 0;
    if (header) {
      const bar = document.createElement("span");
      bar.className = "progress";
      bar.setAttribute("aria-hidden", "true");
      bar.appendChild(document.createElement("i"));
      header.appendChild(bar);
      scrollJobs.push((y) => {
        const top = article.offsetTop, span = article.offsetHeight - window.innerHeight * 0.6;
        progress = clamp((y - top + 80) / Math.max(1, span));
        bar.style.setProperty("--p", progress.toFixed(4));
      });
    }

    const heads = $$(":scope > h2", article);
    if (heads.length >= 3) {
      const nav = document.createElement("nav");
      nav.className = "toc";
      nav.setAttribute("aria-label", main.dataset.toc || "On this page");
      const title = document.createElement("p");
      title.className = "toc-title";
      title.textContent = main.dataset.toc || "On this page";
      const ol = document.createElement("ol");
      const links = heads.map((hd, i) => {
        if (!hd.id) hd.id = `s-${i + 1}`;
        const a = document.createElement("a");
        a.href = `#${hd.id}`;
        a.textContent = hd.textContent;
        ol.appendChild(document.createElement("li")).appendChild(a);
        return a;
      });
      nav.append(title, ol);
      main.appendChild(nav);
      scrollJobs.push((y) => {
        const line = y + window.innerHeight * 0.3;
        let on = -1;
        heads.forEach((hd, i) => { if (hd.getBoundingClientRect().top + y <= line) on = i; });
        links.forEach((a, i) => a.classList.toggle("on", i === on));
        nav.classList.toggle("show", y > article.offsetTop + 260 && progress < 0.995);
      });
    }

    $$(".share-copy").forEach((b) => {
      if (!navigator.clipboard) return;
      b.hidden = false;
      const status = $(".share-status", b.parentElement);
      b.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(b.dataset.url || location.href);
          if (status) { status.textContent = b.dataset.copied || ""; setTimeout(() => { status.textContent = ""; }, 2400); }
        } catch (_) {}
      });
    });

    const box = $(".newsletter-box", article);
    let dismissed = false;
    try { dismissed = sessionStorage.getItem("plainbtc-nl-bar") === "1"; } catch (_) {}
    if (box && main.dataset.nl && !dismissed) {
      const bar = document.createElement("div");
      bar.className = "nl-bar";
      const text = document.createElement("span");
      text.textContent = main.dataset.nl;
      const go = document.createElement("a");
      go.href = "#nl-title";
      go.textContent = main.dataset.nlCta || "";
      const close = document.createElement("button");
      close.type = "button";
      close.setAttribute("aria-label", main.dataset.close || "Close");
      close.textContent = "×";
      bar.append(text, go, close);
      document.body.appendChild(bar);
      let boxSeen = false, closed = false;
      if ("IntersectionObserver" in window) new IntersectionObserver((es) => { boxSeen = es[0].isIntersecting; }).observe(box);
      const hide = () => { closed = true; bar.classList.remove("show"); try { sessionStorage.setItem("plainbtc-nl-bar", "1"); } catch (_) {} };
      close.addEventListener("click", hide);
      go.addEventListener("click", () => { hide(); setTimeout(() => { const em = $("#nl-email"); if (em) em.focus({ preventScroll: true }); }, 700); });
      scrollJobs.push(() => bar.classList.toggle("show", !closed && !boxSeen && progress > 0.28 && progress < 0.97));
    }
  }

  /* ---- one scroll listener for everything above */
  if (header) scrollJobs.push((y) => header.classList.toggle("is-stuck", y > 8));
  let queued = false;
  const onScroll = () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; const y = window.scrollY; scrollJobs.forEach((f) => f(y)); });
  };
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onScroll, { passive: true });
  onScroll();
})();

/* ---------------------------------------------------------------------------------------------
   /prices and the home price strip.
   * Live prices every second: the browser listens to the public WebSocket ticker feeds of
     Binance, Coinbase, Kraken, OKX and Bybit (no keys) and redraws once a second. /api/prices
     (server snapshot, refreshed every 30 s) is the base and the fallback for any feed that is down.
   * Whole table rows are links (tr[data-href]).
   * Coin pages: chart with periods (24h ... all), hover read-out, compare two dates, price on a day
     (/api/history). The hub: change column and sparklines for 24h / 7d / 30d / 1y.
   Formatting rules match functions/_lib/prices.js.
   --------------------------------------------------------------------------------------------- */
(() => {
  const roots = document.querySelectorAll("[data-prices]");
  const rowLinks = document.querySelectorAll("tr[data-href]");

  /* ---- whole row clickable (the coin name stays the real link for keyboards and crawlers) */
  rowLinks.forEach((tr) => {
    tr.addEventListener("click", (e) => {
      if (e.target.closest("a, button, input")) return;
      if (String(window.getSelection ? window.getSelection() : "").length) return;
      const href = tr.getAttribute("data-href");
      if (e.ctrlKey || e.metaKey || e.button === 1) window.open(href, "_blank", "noopener");
      else location.href = href;
    });
    tr.addEventListener("auxclick", (e) => { if (e.button === 1 && !e.target.closest("a")) window.open(tr.getAttribute("data-href"), "_blank", "noopener"); });
  });

  if (!roots.length || !window.fetch) return;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const locale = document.documentElement.lang || "en";
  const nf = {};
  const fmt = (key, opts) => (nf[key] = nf[key] || new Intl.NumberFormat(locale, opts));
  const dec = (p) => (p >= 10 ? 2 : p >= 1 ? 3 : p >= 0.1 ? 4 : 5);
  const usd = (p) => Number.isFinite(p) ? fmt("u" + dec(p), { style: "currency", currency: "USD", currencyDisplay: "narrowSymbol", minimumFractionDigits: dec(p), maximumFractionDigits: dec(p) }).format(p) : "—";
  const usdSigned = (p) => Number.isFinite(p) ? (p > 0 ? "+" : p < 0 ? "−" : "") + usd(Math.abs(p)) : "—";
  const pct = (v, signed) => Number.isFinite(v) ? fmt("p" + signed, { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: signed ? "exceptZero" : "auto" }).format(v / 100) : "—";
  const vol = (v) => Number.isFinite(v) ? fmt("v", { style: "currency", currency: "USD", currencyDisplay: "narrowSymbol", notation: "compact", maximumFractionDigits: 2 }).format(v) : "—";
  let clockFmt = null;
  const clock = (d) => (clockFmt = clockFmt || new Intl.DateTimeFormat(locale, { hour: "2-digit", minute: "2-digit", second: "2-digit" })).format(d);
  const dfmt = {};
  const dateFmt = (ms, withTime) => (dfmt[withTime] = dfmt[withTime] || new Intl.DateTimeFormat(locale, withTime
    ? { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "UTC", timeZoneName: "short" }
    : { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })).format(new Date(ms));
  const median = (xs) => {
    const v = xs.filter(Number.isFinite).sort((a, b) => a - b);
    if (!v.length) return null;
    const m = v.length >> 1;
    return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
  };
  const dirOf = (v) => (v > 0.005 ? "up" : v < -0.005 ? "down" : "flat");

  /* ---------------------------------------------------------------- state: snapshot + live feeds */
  const SYMS = ["BTC", "ETH", "SOL", "XRP", "BNB", "DOGE", "ADA", "LTC"];
  const EXS = ["binance", "coinbase", "kraken", "okx", "bybit"];
  const QUOTE = { binance: "USDT", coinbase: "USD", kraken: "USD", okx: "USDT", bybit: "USDT" };
  const FRESH = 120000; // an exchange quote older than this is left out of the average
  const book = {};      // book[sym][ex] = { price, change, high, low, vol, ts, live }
  let spark = {};       // hourly closes from the snapshot
  let snapTs = 0, liveAt = 0, dirty = false, stale = false;
  SYMS.forEach((s) => { book[s] = {}; });

  const take = (sym, ex, q, live) => {
    const b = book[sym];
    if (!b) return;
    const cur = b[ex] || (b[ex] = {});
    if (!live && cur.live && Date.now() - cur.ts < 15000) return; // a live feed beats the snapshot
    if (!(q.price > 0)) return;
    Object.assign(cur, q, { ts: live ? Date.now() : q.ts || Date.now(), live: !!live });
    if (!Number.isFinite(cur.change) && q.open > 0) cur.change = ((q.price - q.open) / q.open) * 100;
    if (live) liveAt = Date.now();
    dirty = true;
  };

  const compute = () => {
    const now = Date.now();
    const coins = {};
    SYMS.forEach((sym) => {
      const ex = {};
      Object.entries(book[sym]).forEach(([id, q]) => { if (q.price > 0 && now - q.ts < FRESH) ex[id] = { ...q, pair: sym + "/" + QUOTE[id] }; });
      const rows = Object.values(ex);
      if (!rows.length) return;
      const price = rows.reduce((a, r) => a + r.price, 0) / rows.length;
      rows.forEach((r) => { r.diff = ((r.price - price) / price) * 100; });
      const ps = rows.map((r) => r.price);
      const vols = rows.map((r) => r.vol).filter(Number.isFinite);
      coins[sym] = {
        price, ex, n: rows.length,
        change: median(rows.map((r) => r.change)),
        high: median(rows.map((r) => r.high)),
        low: median(rows.map((r) => r.low)),
        vol: vols.length ? vols.reduce((a, b) => a + b, 0) : null,
        spread: ((Math.max(...ps) - Math.min(...ps)) / price) * 100,
        spark: spark[sym] || [],
      };
    });
    return { ts: now / 1000, coins, stale: stale && now - liveAt > 30000 };
  };

  const loadSnapshot = async () => {
    try {
      const r = await fetch("/api/prices", { headers: { Accept: "application/json" } });
      if (!r.ok) return;
      const d = await r.json();
      snapTs = d.ts * 1000;
      stale = !!d.stale;
      Object.entries(d.coins || {}).forEach(([sym, c]) => {
        if (c.spark && c.spark.length) spark[sym] = c.spark;
        Object.entries(c.ex || {}).forEach(([id, q]) => take(sym, id, { ...q, ts: snapTs }, false));
      });
    } catch (_) { /* keep what we have */ }
  };

  /* ---------------------------------------------------------------- exchange WebSocket feeds */
  const lower = (s) => s.toLowerCase();
  const FEEDS = {
    binance: {
      url: "wss://data-stream.binance.vision/stream?streams=" + SYMS.map((s) => lower(s) + "usdt@miniTicker").join("/"),
      msg: (m) => { const d = m.data; if (d && d.s) take(d.s.replace(/USDT$/, ""), "binance", { price: +d.c, open: +d.o, high: +d.h, low: +d.l, vol: +d.q, change: ((+d.c - +d.o) / +d.o) * 100 }, true); },
    },
    coinbase: {
      url: "wss://ws-feed.exchange.coinbase.com",
      sub: { type: "subscribe", product_ids: SYMS.map((s) => s + "-USD"), channels: ["ticker"] },
      msg: (m) => { if (m.type === "ticker" && m.product_id) { const p = +m.price; take(m.product_id.split("-")[0], "coinbase", { price: p, change: ((p - +m.open_24h) / +m.open_24h) * 100, high: +m.high_24h, low: +m.low_24h, vol: +m.volume_24h * p }, true); } },
    },
    kraken: {
      url: "wss://ws.kraken.com/v2",
      sub: { method: "subscribe", params: { channel: "ticker", symbol: SYMS.map((s) => s + "/USD") } },
      msg: (m) => { if (m.channel === "ticker" && Array.isArray(m.data)) m.data.forEach((t) => take(t.symbol.split("/")[0], "kraken", { price: +t.last, change: +t.change_pct, high: +t.high, low: +t.low, vol: +t.volume * +t.last }, true)); },
    },
    okx: {
      url: "wss://ws.okx.com:8443/ws/v5/public",
      sub: { op: "subscribe", args: SYMS.map((s) => ({ channel: "tickers", instId: s + "-USDT" })) },
      ping: "ping",
      msg: (m) => { if (m.arg && Array.isArray(m.data)) m.data.forEach((t) => take(t.instId.split("-")[0], "okx", { price: +t.last, open: +t.open24h, change: ((+t.last - +t.open24h) / +t.open24h) * 100, high: +t.high24h, low: +t.low24h, vol: +t.volCcy24h }, true)); },
    },
    bybit: {
      url: "wss://stream.bybit.com/v5/public/spot",
      sub: { op: "subscribe", args: SYMS.map((s) => "tickers." + s + "USDT") },
      ping: '{"op":"ping"}',
      msg: (m) => { const t = m.data; if (m.topic && t && t.symbol) take(t.symbol.replace(/USDT$/, ""), "bybit", { price: +t.lastPrice, change: +t.price24hPcnt * 100, high: +t.highPrice24h, low: +t.lowPrice24h, vol: +t.turnover24h }, true); },
    },
  };
  const socks = {};
  const connect = (id) => {
    const f = FEEDS[id];
    const st = socks[id] || (socks[id] = { tries: 0 });
    if (st.ws || document.hidden || !window.WebSocket) return;
    let ws;
    try { ws = new WebSocket(f.url); } catch (_) { return; }
    st.ws = ws;
    ws.onopen = () => {
      st.tries = 0;
      if (f.sub) ws.send(JSON.stringify(f.sub));
      if (f.ping) st.ping = setInterval(() => { try { ws.send(f.ping); } catch (_) {} }, 20000);
    };
    ws.onmessage = (ev) => {
      if (typeof ev.data !== "string" || ev.data === "pong") return;
      try { f.msg(JSON.parse(ev.data)); } catch (_) { /* ignore odd frames */ }
    };
    ws.onclose = () => {
      clearInterval(st.ping);
      st.ws = null;
      if (st.stop) return;
      st.tries++;
      // blocked in this region or offline: back off up to 2 minutes, the snapshot covers the gap
      st.timer = setTimeout(() => connect(id), Math.min(120000, 1500 * 2 ** Math.min(st.tries, 7)));
    };
    ws.onerror = () => { try { ws.close(); } catch (_) {} };
  };
  const startFeeds = () => EXS.forEach((id) => { const st = socks[id]; if (st) { st.stop = false; clearTimeout(st.timer); } connect(id); });
  const stopFeeds = () => Object.values(socks).forEach((st) => { st.stop = true; clearTimeout(st.timer); if (st.ws) try { st.ws.close(); } catch (_) {} });

  /* ---------------------------------------------------------------- painting the page */
  const sparkPath = (s, w, h) => {
    if (!s || s.length < 2) return null;
    let lo = Infinity, hi = -Infinity;
    s.forEach((v) => { if (v < lo) lo = v; if (v > hi) hi = v; });
    const span = hi - lo || 1;
    const pts = s.map((v, i) => [(i / (s.length - 1)) * w, h - 2 - ((v - lo) / span) * (h - 4)]);
    const line = "M" + pts.map(([x, y]) => x.toFixed(1) + " " + y.toFixed(1)).join("L");
    return { line, area: line + "L" + w + " " + h + "L0 " + h + "Z", lo, hi };
  };
  const value = (data, key) => {
    const [sym, a, b] = key.split(".");
    const c = data.coins[sym];
    if (!c) return { raw: null, kind: "usd" };
    if (b) {
      const ex = c.ex[a];
      return { raw: ex ? ex[b] : null, kind: b === "diff" ? "pct" : b === "vol" ? "vol" : "usd" };
    }
    return { raw: c[a], kind: a === "change" ? "pct" : a === "spread" ? "pct0" : a === "vol" ? "vol" : "usd" };
  };
  const show = (v) => v.kind === "pct" ? pct(v.raw, true) : v.kind === "pct0" ? pct(v.raw, false) : v.kind === "vol" ? vol(v.raw) : usd(v.raw);
  const last = {};
  const apply = (data) => {
    document.querySelectorAll("[data-p]").forEach((el) => {
      const key = el.getAttribute("data-p");
      if (key === "ts") {
        const d = new Date(data.ts * 1000);
        el.setAttribute("datetime", d.toISOString());
        el.textContent = clock(d);
        return;
      }
      const v = value(data, key);
      if (!Number.isFinite(v.raw) && el.textContent !== "—" && data.coins[key.split(".")[0]]) {
        // keep the last good number for a coin we still have; only a whole missing exchange shows a dash
        if (key.split(".").length < 3) return;
      }
      const txt = show(v);
      if (el.textContent !== txt) {
        el.textContent = txt;
        if (!reduce && /\.price$/.test(key) && Number.isFinite(v.raw) && Number.isFinite(last[key]) && v.raw !== last[key]) {
          el.classList.remove("flash-up", "flash-down");
          el.classList.add(v.raw > last[key] ? "flash-up" : "flash-down");
          clearTimeout(el._flash);
          el._flash = setTimeout(() => el.classList.remove("flash-up", "flash-down"), 700);
        }
      }
      if (Number.isFinite(v.raw)) last[key] = v.raw;
      if (v.kind === "pct") {
        if (Number.isFinite(v.raw)) el.setAttribute("data-dir", dirOf(v.raw));
        else el.removeAttribute("data-dir");
      }
    });
    document.querySelectorAll("[data-row]").forEach((el) => {
      const [sym, ex] = el.getAttribute("data-row").split(".");
      el.setAttribute("data-state", data.coins[sym] && data.coins[sym].ex[ex] ? "live" : "down");
    });
    document.querySelectorAll("svg[data-spark]:not([data-frozen])").forEach((svg) => {
      const c = data.coins[svg.getAttribute("data-spark")];
      if (!c || !c.spark || c.spark.length < 2) return;
      const s = c.spark.slice(0, -1).concat([c.price]); // last point follows the live price
      svg.setAttribute("data-dir", s[s.length - 1] >= s[0] ? "up" : "down");
      svg.querySelectorAll("path").forEach((p) => {
        const sp = sparkPath(s, +p.getAttribute("data-w") || 120, +p.getAttribute("data-h") || 32);
        if (sp) p.setAttribute("d", p.hasAttribute("data-spark-line") ? sp.line : sp.area);
      });
    });
    const isLive = Date.now() - liveAt < 10000;
    roots.forEach((r) => {
      r.setAttribute("data-ts", String(Math.floor(data.ts)));
      r.setAttribute("data-state", isLive ? "live" : data.stale ? "stale" : "live");
      const w = r.querySelector(".live-word");
      if (w) w.textContent = w.getAttribute(data.stale && !isLive ? "data-stale-word" : "data-live-word");
    });
    charts.forEach((ch) => ch.live(data));
  };

  /* ---------------------------------------------------------------- history (charts, compare, one day) */
  const words = (el) => {
    const t = {};
    Array.from(el.attributes).forEach((a) => { if (a.name.startsWith("data-t-")) t[a.name.slice(7).replace(/-/g, "_")] = a.value; });
    return t;
  };
  const tpl = (s, kw) => s.replace(/\{(\w+)\}/g, (m, k) => (k in kw ? kw[k] : m));
  const histCache = {};
  const getHistory = (qs) => (histCache[qs] = histCache[qs] || fetch("/api/history?" + qs).then((r) => {
    if (!r.ok) { delete histCache[qs]; throw new Error(String(r.status)); }
    return r.json();
  }).catch((e) => { delete histCache[qs]; throw e; }));
  const todayIso = () => new Date().toISOString().slice(0, 10);

  const charts = [];
  document.querySelectorAll("figure[data-chart]").forEach((fig) => {
    const sym = fig.getAttribute("data-chart");
    const tabs = fig.querySelector(".period-tabs");
    const t = words(tabs);
    const svg = fig.querySelector("svg");
    const line = svg.querySelector("[data-spark-line]"), area = svg.querySelector("[data-spark-area]");
    const box = fig.querySelector(".chart-box");
    const tip = fig.querySelector(".chart-tip");
    const hiEl = fig.querySelector(".chart-hi"), loEl = fig.querySelector(".chart-lo");
    const sum = fig.querySelector(".chart-sum");
    const W = +line.getAttribute("data-w"), H = +line.getAttribute("data-h");
    let cur = null, pts = [], scale = null, req = 0;
    svg.setAttribute("data-frozen", "");

    const draw = () => {
      if (pts.length < 2) return;
      const ys = pts.map((p) => p[1]);
      const sp = sparkPath(ys, W, H);
      line.setAttribute("d", sp.line);
      area.setAttribute("d", sp.area);
      scale = sp;
      const first = ys[0], lastV = ys[ys.length - 1];
      svg.setAttribute("data-dir", lastV >= first ? "up" : "down");
      box.setAttribute("data-dir", lastV >= first ? "up" : "down");
      hiEl.textContent = t.max_label + " " + usd(sp.hi);
      loEl.textContent = t.min_label + " " + usd(sp.lo);
      const ch = ((lastV - first) / first) * 100;
      const day = (iso) => dateFmt(Date.parse(iso + "T00:00:00Z"));
      const period = cur.custom ? day(cur.from) + " – " + day(cur.to) : t["per_" + cur.range];
      sum.innerHTML = "";
      const span = document.createElement("span");
      span.textContent = tpl(t.sum_tpl, { period, change: pct(ch, true), abs: usdSigned(lastV - first) });
      span.setAttribute("data-dir", dirOf(ch));
      sum.appendChild(span);
    };
    const load = async (q) => {
      cur = q;
      const my = ++req;
      fig.setAttribute("aria-busy", "true");
      tabs.querySelectorAll("button").forEach((b) => b.setAttribute("aria-selected", String(!q.custom && b.dataset.range === q.range)));
      const qs = q.custom ? `sym=${sym}&from=${q.from}&to=${q.to}` : `sym=${sym}&range=${q.range}`;
      try {
        const d = await getHistory(qs);
        if (my !== req) return;
        pts = d.points.slice();
        // a period that ends today follows the live price
        q.liveEnd = !q.custom || q.to >= todayIso();
        draw();
      } catch (_) {
        if (my === req) sum.textContent = t.load_error;
      } finally {
        if (my === req) fig.removeAttribute("aria-busy");
      }
    };
    tabs.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-range]");
      if (b) load({ range: b.dataset.range });
    });
    // hover / touch read-out
    const point = (clientX) => {
      if (pts.length < 2 || !scale) return;
      const r = box.getBoundingClientRect();
      const x = Math.min(Math.max(clientX - r.left, 0), r.width);
      const i = Math.round((x / r.width) * (pts.length - 1));
      const [ts, v] = pts[i];
      const px = (i / (pts.length - 1)) * r.width;
      const py = (1 - (v - scale.lo) / (scale.hi - scale.lo || 1)) * (r.height - 4 * r.height / H) + 2 * r.height / H;
      box.style.setProperty("--cx", px + "px");
      box.style.setProperty("--cy", py + "px");
      box.classList.add("hovering");
      const intraday = pts[pts.length - 1][0] - pts[0][0] < 40 * 86400000;
      tip.textContent = "";
      const b = document.createElement("strong"); b.textContent = usd(v);
      const s = document.createElement("span"); s.textContent = dateFmt(ts, intraday);
      tip.append(b, s);
      tip.hidden = false;
      tip.style.left = Math.min(Math.max(px, 70), r.width - 70) + "px";
    };
    const leave = () => { box.classList.remove("hovering"); tip.hidden = true; };
    box.addEventListener("pointermove", (e) => point(e.clientX));
    box.addEventListener("pointerdown", (e) => point(e.clientX));
    box.addEventListener("pointerleave", leave);
    charts.push({
      sym,
      load,
      live(data) {
        const c = data.coins[sym];
        if (!cur || !cur.liveEnd || !c || pts.length < 2 || box.classList.contains("hovering")) return;
        pts[pts.length - 1] = [pts[pts.length - 1][0], c.price];
        draw();
      },
    });
    load({ range: "24h" });
  });

  /* compare two dates / price on one day */
  document.querySelectorAll("[data-tools]").forEach((sec) => {
    const sym = sec.getAttribute("data-tools");
    const first = sec.getAttribute("data-first");
    const t = words(sec);
    const chart = charts.find((c) => c.sym === sym);
    const today = todayIso();
    sec.querySelectorAll('input[type="date"]').forEach((i) => { i.max = today; });
    const row = (label, val, dir) => {
      const d = document.createElement("div");
      d.className = "tool-row";
      const a = document.createElement("span"); a.textContent = label;
      const b = document.createElement("strong"); b.textContent = val;
      if (dir) b.setAttribute("data-dir", dir);
      d.append(a, b);
      return d;
    };
    const out = (form, nodes) => { const o = form.querySelector(".tool-out"); o.textContent = ""; nodes.forEach((n) => o.append(n)); };
    const valid = (d) => d && d >= first && d <= today;
    const badDates = (form) => out(form, [Object.assign(document.createElement("p"), { className: "tool-err", textContent: tpl(t.bad_dates, { first: dateFmt(Date.parse(first + "T00:00:00Z")) }) })]);
    const liveNow = () => { const d = compute(); return d.coins[sym] ? d.coins[sym].price : null; };
    const closeOn = async (day) => {
      if (day === today) { const p = liveNow(); if (p) return { price: p, today: true }; }
      const d = await getHistory(`sym=${sym}&day=${day}`);
      return { price: d.close, today: day === today };
    };
    sec.querySelector('[data-tool="compare"]').addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = e.currentTarget;
      let a = f.from.value, b = f.to.value;
      if (!valid(a) || !valid(b)) return badDates(f);
      if (a > b) [a, b] = [b, a];
      out(f, [Object.assign(document.createElement("p"), { className: "tool-wait", textContent: t.loading })]);
      try {
        const [x, y] = await Promise.all([closeOn(a), closeOn(b)]);
        const ch = ((y.price - x.price) / x.price) * 100;
        const lab = (d, v) => dateFmt(Date.parse(d + "T00:00:00Z")) + (v.today ? " (" + t.out_today + ")" : "");
        out(f, [row(lab(a, x), usd(x.price)), row(lab(b, y), usd(y.price)),
                row(t.out_change, pct(ch, true) + " (" + usdSigned(y.price - x.price) + ")", dirOf(ch)),
                Object.assign(document.createElement("p"), { className: "tool-note", textContent: t.out_note })]);
        if (chart) {
          chart.load({ custom: true, from: a, to: b });
          const fig = document.querySelector(`figure[data-chart="${sym}"]`);
          const r = fig.getBoundingClientRect();
          if (r.bottom < 0 || r.top > innerHeight) fig.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "center" });
        }
      } catch (_) {
        out(f, [Object.assign(document.createElement("p"), { className: "tool-err", textContent: t.load_error })]);
      }
    });
    sec.querySelector('[data-tool="day"]').addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = e.currentTarget;
      const day = f.day.value;
      if (!valid(day)) return badDates(f);
      out(f, [Object.assign(document.createElement("p"), { className: "tool-wait", textContent: t.loading })]);
      try {
        const d = await getHistory(`sym=${sym}&day=${day}`);
        const close = day === today && liveNow() ? liveNow() : d.close;
        const ch = ((close - d.open) / d.open) * 100;
        out(f, [row(t.out_open, usd(d.open)), row(t.out_high, usd(d.high)), row(t.out_low, usd(d.low)),
                row(t.out_close + (day === today ? " (" + t.out_today + ")" : ""), usd(close)),
                row(t.out_change, pct(ch, true), dirOf(ch))]);
      } catch (_) {
        out(f, [Object.assign(document.createElement("p"), { className: "tool-err", textContent: t.load_error })]);
      }
    });
  });

  /* hub: change column and sparklines for another period */
  const hubTabs = document.querySelector(".period-tabs-hub");
  if (hubTabs) {
    const t = words(hubTabs);
    const colChange = document.querySelector('th[data-col="change"]'), colChart = document.querySelector('th[data-col="chart"]');
    const orig = { change: colChange && colChange.textContent, chart: colChart && colChart.textContent };
    let req = 0;
    hubTabs.addEventListener("click", async (e) => {
      const b = e.target.closest("button[data-range]");
      if (!b) return;
      const range = b.dataset.range, my = ++req;
      hubTabs.querySelectorAll("button").forEach((x) => x.setAttribute("aria-selected", String(x === b)));
      const cells = document.querySelectorAll("[data-pchg]");
      if (range === "24h") {
        cells.forEach((c) => { c.setAttribute("data-p", c.getAttribute("data-pchg") + ".change"); });
        document.querySelectorAll(".price-table-hub svg[data-spark]").forEach((s) => s.removeAttribute("data-frozen"));
        if (colChange) colChange.textContent = orig.change;
        if (colChart) colChart.textContent = orig.chart;
        apply(compute());
        return;
      }
      if (colChange) colChange.textContent = b.textContent;
      if (colChart) colChart.textContent = t["per_" + range];
      cells.forEach((c) => { c.removeAttribute("data-p"); c.classList.add("loading"); });
      await Promise.all(Array.from(cells).map(async (c) => {
        const sym = c.getAttribute("data-pchg");
        const svg = document.querySelector(`.price-table-hub svg[data-spark="${sym}"]`);
        if (svg) svg.setAttribute("data-frozen", "");
        try {
          const d = await getHistory(`sym=${sym}&range=${range}`);
          if (my !== req) return;
          c.textContent = pct(d.change, true);
          c.setAttribute("data-dir", dirOf(d.change));
          if (svg) {
            const sp = sparkPath(d.points.map((p) => p[1]), 120, 32);
            svg.setAttribute("data-dir", d.change >= 0 ? "up" : "down");
            svg.querySelectorAll("path").forEach((p) => p.setAttribute("d", p.hasAttribute("data-spark-line") ? sp.line : sp.area));
          }
        } catch (_) {
          if (my === req) { c.textContent = "—"; c.removeAttribute("data-dir"); }
        } finally {
          c.classList.remove("loading");
        }
      }));
    });
  }

  /* ---------------------------------------------------------------- run */
  const ssr = +roots[0].getAttribute("data-ts") || 0;
  loadSnapshot().then(() => { if (dirty || Date.now() / 1000 - ssr > 20) apply(compute()); dirty = false; });
  startFeeds();
  setInterval(() => {
    if (document.hidden) return;
    if (dirty) { dirty = false; apply(compute()); }
    else if (Date.now() - liveAt < 10000) { // keep the clock ticking every second
      document.querySelectorAll('time[data-p="ts"]').forEach((el) => { el.textContent = clock(new Date()); });
    }
  }, 1000);
  setInterval(() => { if (!document.hidden) loadSnapshot(); }, 30000);
  let hiddenAt = 0;
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      hiddenAt = Date.now();
      setTimeout(() => { if (document.hidden && Date.now() - hiddenAt >= 30000) stopFeeds(); }, 30500);
    } else {
      startFeeds();
      if (Date.now() - snapTs > 30000) loadSnapshot();
    }
  });
})();

/* ---------------------------------------------------------------------------------------------
   Site search (header button, "/" or Ctrl/Cmd+K): coins by ticker, name in any language or alias
   (BTC, xbt, биткоин, ビットコイン ...) and articles by words. A ticker also finds that coin's news.
   The index is /search-index/<lang>.json, built by tools/build_i18n.py. Also the coin filter on /prices/.
   --------------------------------------------------------------------------------------------- */
(() => {
  const norm = (s) => (s || "").toLowerCase().normalize("NFKD").replace(/[̀-ͯ]/g, "").replace(/ё/g, "е");
  const tokens = (s) => norm(s).split(/[\s,.;:!?()"'«»“”/]+/).filter(Boolean);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  /* coin filter on the /prices hub */
  const filter = document.querySelector('input[data-filter="coins"]');
  if (filter) {
    const label = filter.closest(".coin-filter");
    const rows = Array.from(document.querySelectorAll("tr[data-coin]"));
    const empty = document.querySelector(".filter-empty");
    if (label) label.hidden = false;
    filter.addEventListener("input", () => {
      const q = tokens(filter.value);
      let shown = 0;
      rows.forEach((r) => {
        const hay = norm(r.getAttribute("data-coin")).split(" ");
        const ok = q.every((t) => hay.some((h) => h.startsWith(t)));
        r.hidden = !ok;
        if (ok) shown++;
      });
      if (empty) empty.hidden = shown > 0;
    });
  }

  const dlg = document.querySelector(".search-dialog");
  const btn = document.querySelector(".search-toggle");
  if (!dlg || !btn || typeof dlg.showModal !== "function") return;
  btn.hidden = false;
  const input = dlg.querySelector("input");
  const box = dlg.querySelector(".search-results");
  const locale = document.documentElement.lang || "en";
  let index = null, prices = null, sel = -1;

  const load = () => {
    if (!index) {
      index = fetch(dlg.dataset.index).then((r) => r.json()).then((d) => {
        d.coins.forEach((c) => { c._a = norm(c.a).split(" "); c._s = norm(c.s); });
        d.articles.forEach((a) => { a._t = norm(a.t); a._h = norm(a.t + " " + a.s + " " + a.k + " " + a.g); });
        return d;
      }).catch(() => ({ coins: [], articles: [] }));
    }
    if (!prices) prices = fetch("/api/prices").then((r) => (r.ok ? r.json() : null)).catch(() => null);
    return index;
  };
  const fmtUsd = (p) => {
    const d = p >= 10 ? 2 : p >= 1 ? 3 : p >= 0.1 ? 4 : 5;
    return new Intl.NumberFormat(locale, { style: "currency", currency: "USD", currencyDisplay: "narrowSymbol", minimumFractionDigits: d, maximumFractionDigits: d }).format(p);
  };
  const fmtPct = (v) => new Intl.NumberFormat(locale, { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "exceptZero" }).format(v / 100);
  const mark = (text, qs) => {
    let out = esc(text);
    qs.filter((q) => q.length > 1).forEach((q) => {
      const re = new RegExp("(" + q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "gi");
      out = out.replace(/(^|>)([^<]*)/g, (m, a, b) => a + b.replace(re, "<mark>$1</mark>"));
    });
    return out;
  };

  const search = (d, raw) => {
    const qs = tokens(raw);
    if (!qs.length) return { coins: [], articles: [] };
    const coins = [];
    d.coins.forEach((c) => {
      let best = 0;
      qs.forEach((q) => {
        let sc = 0;
        if (c._s === q) sc = 100;
        else if (c._a.includes(q)) sc = 90;
        else if (q.length >= 2 && c._a.some((a) => a.startsWith(q))) sc = 70;
        else if (q.length >= 3 && c._a.some((a) => a.includes(q))) sc = 40;
        best = Math.max(best, sc);
      });
      if (best) coins.push({ c, sc: best });
    });
    coins.sort((a, b) => b.sc - a.sc);
    // a ticker or coin name also means "articles about this coin"
    const expand = qs.map((q) => {
      const hit = d.coins.find((c) => c._s === q || c._a.includes(q));
      return hit ? [q].concat(hit.m.map(norm)) : [q];
    });
    const words = (h) => " " + h.replace(/[^\p{L}\p{N}]+/gu, " ") + " ";
    const arts = [];
    d.articles.forEach((a) => {
      const hw = words(a._h), tw = words(a._t);
      let sc = 0;
      const all = expand.every((alts) => {
        let hit = 0;
        alts.forEach((t) => {
          const whole = t.length <= 3 ? hw.includes(" " + t + " ") : a._h.includes(t);
          if (whole) hit = Math.max(hit, (t.length <= 3 ? tw.includes(" " + t + " ") : a._t.includes(t)) ? 3 : 1);
        });
        sc += hit;
        return hit > 0;
      });
      if (all) arts.push({ a, sc });
    });
    arts.sort((x, y) => y.sc - x.sc); // stable: newest first among equals (index is newest first)
    return { coins: coins.slice(0, 4).map((x) => x.c), articles: arts.slice(0, 8).map((x) => x.a), qs };
  };

  const render = async () => {
    const raw = input.value.trim();
    const d = await load();
    if (raw !== input.value.trim()) return;
    sel = -1;
    if (!raw) { box.innerHTML = ""; return; }
    const r = search(d, raw);
    const p = await Promise.race([prices, new Promise((res) => setTimeout(() => res(null), 400))]);
    let html = "";
    if (r.coins.length) {
      html += `<p class="sr-head">${esc(dlg.dataset.coins)}</p>`;
      html += r.coins.map((c) => {
        const live = p && p.coins && p.coins[c.s];
        const price = live ? `<span class="sr-price">${esc(fmtUsd(live.price))}<small data-dir="${live.change >= 0 ? "up" : "down"}">${esc(Number.isFinite(live.change) ? fmtPct(live.change) : "")}</small></span>` : "";
        return `<a class="sr-item" role="option" href="${esc(c.u)}"><img class="coin-logo" src="${esc(c.l)}" width="30" height="30" alt=""><span class="sr-main"><span class="sr-title">${mark(c.n, r.qs)}</span><span class="sr-sub">${esc(c.s)}</span></span>${price}</a>`;
      }).join("");
    }
    if (r.articles.length) {
      html += `<p class="sr-head">${esc(dlg.dataset.articles)}</p>`;
      html += r.articles.map((a) => `<a class="sr-item" role="option" href="${esc(a.u)}"><span class="sr-main"><span class="sr-title">${mark(a.t, r.qs)}</span><span class="sr-sub">${esc(a.k)} · ${esc(a.d)}</span></span></a>`).join("");
    }
    box.innerHTML = html || `<p class="sr-empty">${esc(dlg.dataset.empty)}</p>`;
  };

  const open = () => {
    if (dlg.open) return;
    load();
    dlg.showModal();
    input.focus();
    input.select();
  };
  btn.addEventListener("click", open);
  dlg.querySelector(".search-close").addEventListener("click", () => dlg.close());
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
  let timer = 0;
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(render, 80); });
  input.addEventListener("keydown", (e) => {
    const items = Array.from(box.querySelectorAll(".sr-item"));
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!items.length) return;
      sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      items.forEach((it, i) => it.setAttribute("aria-selected", String(i === sel)));
      items[sel].scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter") {
      e.preventDefault();
      const target = items[sel >= 0 ? sel : 0];
      if (target) location.href = target.href;
    }
  });
  document.addEventListener("keydown", (e) => {
    const t = e.target;
    const typing = t && (t.isContentEditable || /^(input|textarea|select)$/i.test(t.tagName));
    if ((e.key === "/" && !typing) || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k")) {
      e.preventDefault();
      open();
    }
  });
})();

/* ---------------------------------------------------------------------------------------------
   Article -> coin price links: one snapshot from /api/prices fills in the price and 24 h change.
   (No live exchange feeds on article pages; those only run on /prices and the home strip.)
   --------------------------------------------------------------------------------------------- */
(() => {
  const chips = document.querySelectorAll("a[data-chip]");
  if (!chips.length || !window.fetch) return;
  const locale = document.documentElement.lang || "en";
  const dec = (p) => (p >= 10 ? 2 : p >= 1 ? 3 : p >= 0.1 ? 4 : 5);
  const fill = (d) => chips.forEach((a) => {
    const c = d && d.coins && d.coins[a.getAttribute("data-chip")];
    if (!c) return;
    const n = dec(c.price);
    a.querySelector("[data-chip-price]").textContent = new Intl.NumberFormat(locale, { style: "currency", currency: "USD", currencyDisplay: "narrowSymbol", minimumFractionDigits: n, maximumFractionDigits: n }).format(c.price);
    const ch = a.querySelector("[data-chip-chg]");
    if (Number.isFinite(c.change)) {
      ch.textContent = new Intl.NumberFormat(locale, { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "exceptZero" }).format(c.change / 100);
      ch.setAttribute("data-dir", c.change > 0.005 ? "up" : c.change < -0.005 ? "down" : "flat");
    }
  });
  const load = () => fetch("/api/prices").then((r) => (r.ok ? r.json() : null)).then(fill).catch(() => {});
  if ("IntersectionObserver" in window) {
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { io.disconnect(); load(); } });
    chips.forEach((c) => io.observe(c));
  } else load();
})();
