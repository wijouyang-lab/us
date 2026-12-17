/* ⚡ Cyber Terminal Ambience (pure presentation layer; never touches trading logic)
 * - Animated aurora gradient + perspective grid background
 * - Glassmorphism cards with neon edges & hover glow
 * - Live sector ticker tape (from sector_rotation.json)
 * - Respects prefers-reduced-motion; toggle persisted in localStorage (default ON)
 */
(function () {
  'use strict';
  const KEY = 'invest_terminal_cyber';
  const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const css = `
  html.cyber-theme, html.cyber-theme body { background:#05070f !important; color:#dbe7ff !important; }
  html.cyber-theme body::before {
    content:''; position:fixed; inset:-20%; z-index:-2; pointer-events:none;
    background:
      radial-gradient(40% 35% at 15% 20%, rgba(0,229,255,.16), transparent 70%),
      radial-gradient(35% 30% at 85% 15%, rgba(168,85,247,.18), transparent 70%),
      radial-gradient(45% 40% at 60% 90%, rgba(16,185,129,.12), transparent 70%);
    filter: blur(10px); animation: cyAurora 26s ease-in-out infinite alternate;
  }
  html.cyber-theme body::after {
    content:''; position:fixed; left:-50%; right:-50%; bottom:-10%; height:55%; z-index:-1; pointer-events:none;
    background-image:
      linear-gradient(rgba(0,229,255,.10) 1px, transparent 1px),
      linear-gradient(90deg, rgba(0,229,255,.10) 1px, transparent 1px);
    background-size: 48px 48px; transform: perspective(520px) rotateX(62deg);
    mask-image: linear-gradient(to top, rgba(0,0,0,.85), transparent);
    -webkit-mask-image: linear-gradient(to top, rgba(0,0,0,.85), transparent);
    animation: cyGrid 6s linear infinite;
  }
  @keyframes cyAurora { 0%{transform:translate(0,0) scale(1)} 50%{transform:translate(3%,-2%) scale(1.06)} 100%{transform:translate(-3%,2%) scale(1.02)} }
  @keyframes cyGrid { from{background-position:0 0} to{background-position:0 48px} }
  @keyframes cyPulse { 0%,100%{box-shadow:0 0 0 0 rgba(0,229,255,.0)} 50%{box-shadow:0 0 18px 1px rgba(0,229,255,.25)} }
  @keyframes cyScan { from{transform:translateX(-100%)} to{transform:translateX(100%)} }
  @keyframes cyTape { from{transform:translateX(0)} to{transform:translateX(-50%)} }

  html.cyber-theme .card, html.cyber-theme .hero, html.cyber-theme .kpi, html.cyber-theme .gcard,
  html.cyber-theme .pulse-card, html.cyber-theme details, html.cyber-theme #runtimeStrip .rt-item {
    background: linear-gradient(160deg, rgba(17,25,45,.72), rgba(8,12,24,.62)) !important;
    border: 1px solid rgba(0,229,255,.18) !important;
    backdrop-filter: blur(10px) saturate(140%); -webkit-backdrop-filter: blur(10px) saturate(140%);
    box-shadow: 0 0 0 1px rgba(168,85,247,.06) inset, 0 10px 30px rgba(0,0,0,.45) !important;
    transition: border-color .25s, box-shadow .25s, transform .25s;
  }
  html.cyber-theme .card:hover, html.cyber-theme .kpi:hover, html.cyber-theme .gcard:hover {
    border-color: rgba(0,229,255,.45) !important;
    box-shadow: 0 0 0 1px rgba(0,229,255,.18) inset, 0 0 26px rgba(0,229,255,.16), 0 12px 34px rgba(0,0,0,.5) !important;
  }
  html.cyber-theme .card { position:relative; overflow:hidden; }
  html.cyber-theme .card::before {
    content:''; position:absolute; top:0; left:0; right:0; height:1px; pointer-events:none;
    background: linear-gradient(90deg, transparent, #00e5ff, #a855f7, transparent);
    opacity:.75;
  }
  html.cyber-theme h1, html.cyber-theme h2 {
    background: linear-gradient(90deg, #e0f7ff, #67e8f9 45%, #c084fc);
    -webkit-background-clip:text; background-clip:text; color:transparent !important;
    letter-spacing:.2px;
  }
  html.cyber-theme .sec-h h2 { text-shadow:none; }
  html.cyber-theme #tabbar {
    background: rgba(5,8,18,.78) !important; border-bottom:1px solid rgba(0,229,255,.25) !important;
    backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
    box-shadow: 0 6px 24px rgba(0,0,0,.45);
  }
  html.cyber-theme #tabbar button[data-tab] { border-color: rgba(0,229,255,.25) !important; transition: all .2s; }
  html.cyber-theme #tabbar button[data-tab]:hover { box-shadow: 0 0 14px rgba(0,229,255,.35); color:#fff !important; }
  html.cyber-theme #tabbar button[data-tab][style*="#2563eb"] {
    background: linear-gradient(90deg,#0891b2,#7c3aed) !important; border-color: transparent !important;
    box-shadow: 0 0 18px rgba(0,229,255,.45), 0 0 30px rgba(168,85,247,.25) !important;
  }
  html.cyber-theme #dailyActionBrief { border-left:4px solid #00e5ff !important; animation: cyPulse 4.5s ease-in-out infinite; }
  html.cyber-theme #dailyActionBrief::after {
    content:''; position:absolute; inset:0; pointer-events:none;
    background: linear-gradient(90deg, transparent, rgba(0,229,255,.08), transparent);
    animation: cyScan 5s linear infinite;
  }
  html.cyber-theme th { background: rgba(0,229,255,.06) !important; color:#7dd3fc !important; border-color: rgba(0,229,255,.15) !important; }
  html.cyber-theme td { border-color: rgba(148,163,184,.10) !important; }
  html.cyber-theme tbody tr:hover td { background: rgba(0,229,255,.06) !important; }
  html.cyber-theme .kpi .v, html.cyber-theme .kpi .k-val, html.cyber-theme .pc-v, html.cyber-theme .gc-v {
    font-family: "JetBrains Mono","SFMono-Regular",Consolas,monospace; text-shadow: 0 0 10px rgba(103,232,249,.25);
  }
  html.cyber-theme ::-webkit-scrollbar { width:9px; height:9px; }
  html.cyber-theme ::-webkit-scrollbar-thumb { background: linear-gradient(#0891b2,#7c3aed); border-radius:9px; }
  html.cyber-theme ::-webkit-scrollbar-track { background: #070b16; }
  html.cyber-theme ::selection { background: rgba(0,229,255,.35); color:#fff; }

  #cyTape { position:relative; overflow:hidden; white-space:nowrap; height:26px; line-height:26px;
    font: 600 11.5px/26px "JetBrains Mono",Consolas,monospace; border-bottom:1px solid rgba(0,229,255,.18);
    background: linear-gradient(90deg, rgba(5,8,18,.95), rgba(10,16,32,.9), rgba(5,8,18,.95)); display:none; }
  html.cyber-theme #cyTape { display:block; }
  #cyTape .cy-track { display:inline-block; padding-left:100%; animation: cyTape 60s linear infinite; }
  #cyTape:hover .cy-track { animation-play-state: paused; }
  #cyTape .cy-i { margin:0 18px; color:#94a3b8; }
  #cyTape .cy-i b { color:#e2e8f0; margin-right:6px; }
  #cyTape .up { color:#34d399; text-shadow:0 0 8px rgba(52,211,153,.5); }
  #cyTape .dn { color:#f87171; text-shadow:0 0 8px rgba(248,113,113,.5); }

  #cyberToggleBtn { display:inline-flex; align-items:center; gap:5px; padding:6px 12px; border-radius:999px;
    border:1px solid rgba(0,229,255,.45); background:#05070f; color:#67e8f9; font-size:12px; font-weight:800;
    cursor:pointer; white-space:nowrap; margin-left:6px; box-shadow:0 0 12px rgba(0,229,255,.25); }
  html.cyber-theme #cyberToggleBtn { background: linear-gradient(90deg,#0891b2,#7c3aed); color:#fff; border-color:transparent; }
  @media (prefers-reduced-motion: reduce) {
    html.cyber-theme body::before, html.cyber-theme body::after, #cyTape .cy-track,
    html.cyber-theme #dailyActionBrief, html.cyber-theme #dailyActionBrief::after { animation:none !important; }
  }`;
  const st = document.createElement('style');
  st.id = 'cyberThemeCss';
  st.textContent = css;
  document.head.appendChild(st);

  function isOn() { return document.documentElement.classList.contains('cyber-theme'); }
  function apply(on, persist) {
    const root = document.documentElement;
    root.classList.toggle('cyber-theme', on);
    if (on) root.classList.add('dark-theme');
    else {
      let dark = false;
      try { dark = localStorage.getItem('invest_terminal_theme') === 'dark'; } catch (e) {}
      root.classList.toggle('dark-theme', dark);
    }
    if (persist) { try { localStorage.setItem(KEY, on ? '1' : '0'); } catch (e) {} }
    const b = document.getElementById('cyberToggleBtn');
    if (b) b.textContent = on ? '⚡ 赛博终端 ON' : '⚡ 赛博终端';
    window.dispatchEvent(new CustomEvent('terminal-theme-changed', { detail: { dark: root.classList.contains('dark-theme') } }));
  }

  let saved = null;
  try { saved = localStorage.getItem(KEY); } catch (e) {}
  if (saved !== '0') apply(true, false); // default ON for first visit

  function mountToggle() {
    if (document.getElementById('cyberToggleBtn')) return;
    const b = document.createElement('button');
    b.type = 'button';
    b.id = 'cyberToggleBtn';
    b.textContent = isOn() ? '⚡ 赛博终端 ON' : '⚡ 赛博终端';
    b.onclick = () => apply(!isOn(), true);
    const themeBtn = document.getElementById('themeToggleBtn');
    if (themeBtn && themeBtn.parentNode) themeBtn.parentNode.insertBefore(b, themeBtn.nextSibling);
    else {
      const slot = document.querySelector('.nav-links') || document.querySelector('header.top > div:last-child') || document.getElementById('tabbar');
      if (slot) slot.appendChild(b);
      else { b.style.cssText += ';position:fixed;right:14px;bottom:56px;z-index:999'; document.body.appendChild(b); }
    }
  }

  function mountTape() {
    if (document.getElementById('cyTape')) return;
    const anchor = document.getElementById('tabbar') || document.querySelector('header.top') || document.querySelector('.top');
    if (!anchor || !anchor.parentNode) return;
    const tape = document.createElement('div');
    tape.id = 'cyTape';
    tape.innerHTML = '<div class="cy-track"><span class="cy-i">⚡ INVEST TERMINAL · X16_THERM · PAPER US-50000-001 · LOADING MARKET TAPE…</span></div>';
    anchor.parentNode.insertBefore(tape, anchor);
    Promise.all([
      fetch('./dashboard/data/sector_rotation.json?t=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null),
      fetch('./dashboard/data/macro_risk_radar.json?t=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null),
    ]).then(([sec, risk]) => {
      const items = [];
      const spy = sec && sec.spy_benchmark;
      if (spy && spy.ret_1d_pct != null) items.push(['SPY', spy.close, spy.ret_1d_pct]);
      ((sec && sec.sectors) || []).forEach(s => items.push([s.ticker, s.close, s.ret_1d_pct]));
      const fmt = (t, c, r) => {
        const n = Number(r);
        const cls = n >= 0 ? 'up' : 'dn';
        return `<span class="cy-i"><b>${t}</b>${c != null ? Number(c).toFixed(2) + ' ' : ''}<span class="${cls}">${n >= 0 ? '▲' : '▼'} ${Math.abs(n).toFixed(2)}%</span></span>`;
      };
      let html = items.filter(x => Number.isFinite(Number(x[2]))).map(x => fmt(x[0], x[1], x[2])).join('');
      if (risk) {
        const hy = risk.hy_oas && risk.hy_oas.latest, vt = risk.vix_term_structure && risk.vix_term_structure.latest;
        if (hy != null) html += `<span class="cy-i"><b>HY OAS</b><span class="${hy >= 3.8 ? 'dn' : 'up'}">${Number(hy).toFixed(2)}%</span></span>`;
        if (vt != null) html += `<span class="cy-i"><b>VIX/3M</b><span class="${vt >= 0.9 ? 'dn' : 'up'}">${Number(vt).toFixed(2)}x</span></span>`;
      }
      if (!html) return;
      tape.querySelector('.cy-track').innerHTML = html + html; // duplicated for seamless loop
      tape.querySelector('.cy-track').style.paddingLeft = '0';
    });
  }

  function init() { mountToggle(); mountTape(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => setTimeout(init, 0));
  else setTimeout(init, 0);
  if (reduce) document.documentElement.classList.add('cy-reduced');
})();
