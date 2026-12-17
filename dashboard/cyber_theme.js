/* ⚡ Cyber Terminal Ambience v2 (Pure presentation layer; never touches X16_THERM logic)
 * - Deep-space animated aurora + subtle perspective HUD grid
 * - True frosted glassmorphism across ALL cards & nested inline widgets (zero bright-white clashes)
 * - Guaranteed high-contrast light inks (fixes every inline dark-text-on-dark-card contrast trap)
 * - Corner HUD telemetry brackets, neon gradient headings, glowing financial numbers
 * - Seamless live ticker tape (X16_THERM YTD + SPY + 10 Sectors + HY OAS + VIX/3M + Kritzman AR)
 * - Clean 3-mode coordination with Light / Dark toggle; respects prefers-reduced-motion
 */
(function () {
  'use strict';
  const KEY = 'invest_terminal_cyber';
  const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const css = `
  /* === Base Deep Space Canvas + Animated Aurora & Horizon Grid === */
  html.cyber-theme, html.cyber-theme body {
    background: #050814 !important;
    color: #e2ecff !important;
  }
  html.cyber-theme body::before {
    content: ''; position: fixed; inset: -20%; z-index: -2; pointer-events: none;
    background:
      radial-gradient(42% 36% at 14% 18%, rgba(0,229,255,.17), transparent 70%),
      radial-gradient(36% 32% at 86% 14%, rgba(168,85,247,.19), transparent 70%),
      radial-gradient(44% 38% at 58% 92%, rgba(16,185,129,.13), transparent 70%);
    filter: blur(14px);
    animation: cyAurora 26s ease-in-out infinite alternate;
  }
  html.cyber-theme body::after {
    content: ''; position: fixed; left: -50%; right: -50%; bottom: -10%; height: 52%; z-index: -1; pointer-events: none;
    background-image:
      linear-gradient(rgba(0,229,255,.09) 1px, transparent 1px),
      linear-gradient(90deg, rgba(0,229,255,.09) 1px, transparent 1px);
    background-size: 48px 48px;
    transform: perspective(540px) rotateX(62deg);
    mask-image: linear-gradient(to top, rgba(0,0,0,.85), transparent);
    -webkit-mask-image: linear-gradient(to top, rgba(0,0,0,.85), transparent);
    animation: cyGrid 7s linear infinite;
  }
  @keyframes cyAurora { 0%{transform:translate(0,0) scale(1)} 50%{transform:translate(3%,-2%) scale(1.06)} 100%{transform:translate(-3%,2%) scale(1.02)} }
  @keyframes cyGrid { from{background-position:0 0} to{background-position:0 48px} }
  @keyframes cyPulse { 0%,100%{box-shadow:0 0 0 0 rgba(0,229,255,.08)} 50%{box-shadow:0 0 22px 2px rgba(0,229,255,.26)} }
  @keyframes cyScan { from{transform:translateX(-110%)} to{transform:translateX(110%)} }
  @keyframes cyTape { from{transform:translateX(0)} to{transform:translateX(-50%)} }
  @keyframes cyDot { 0%,100%{opacity:1;transform:scale(1)} 50%{opacity:.45;transform:scale(.82)} }

  /* === Frosted Glass Cards + Neon Top Rim === */
  html.cyber-theme .card, html.cyber-theme .hero, html.cyber-theme .kpi, html.cyber-theme .gcard,
  html.cyber-theme .pulse-card, html.cyber-theme details, html.cyber-theme #runtimeStrip .rt-item,
  html.cyber-theme #opsHealthBar {
    background: linear-gradient(155deg, rgba(16,25,48,.78), rgba(7,12,26,.72)) !important;
    border: 1px solid rgba(0,229,255,.20) !important;
    backdrop-filter: blur(12px) saturate(145%);
    -webkit-backdrop-filter: blur(12px) saturate(145%);
    box-shadow: 0 0 0 1px rgba(168,85,247,.07) inset, 0 10px 30px rgba(0,0,0,.48) !important;
    transition: border-color .22s ease, box-shadow .22s ease;
  }
  html.cyber-theme .card:hover, html.cyber-theme .kpi:hover, html.cyber-theme .gcard:hover {
    border-color: rgba(0,229,255,.46) !important;
    box-shadow: 0 0 0 1px rgba(0,229,255,.18) inset, 0 0 26px rgba(0,229,255,.15), 0 12px 34px rgba(0,0,0,.55) !important;
  }
  html.cyber-theme .card { position: relative; }
  html.cyber-theme .card::before {
    content: ''; position: absolute; top: 0; left: 12px; right: 12px; height: 1.5px; pointer-events: none;
    background: linear-gradient(90deg, transparent, #00e5ff, #a855f7, transparent);
    opacity: .80;
  }

  /* === Universal Dark-Glass Override for ALL Nested Inline Light Boxes (Zero White Patches!) === */
  html.dark-theme [style*="background:#ffffff"],
  html.dark-theme [style*="background: #ffffff"],
  html.dark-theme [style*="background:#fff;"],
  html.dark-theme [style*="background:#fff\""],
  html.dark-theme [style*="background:#f8fafc"],
  html.dark-theme [style*="background:#f1f5f9"],
  html.dark-theme [style*="background:#f0f9ff"],
  html.dark-theme [style*="background:#eff6ff"],
  html.dark-theme [style*="background:#fff7ed"] {
    background: rgba(13, 22, 42, 0.82) !important;
    border-color: rgba(56, 189, 248, 0.22) !important;
    color: #e2ecff !important;
  }
  html.dark-theme [style*="background:#f0fdf4"],
  html.dark-theme [style*="background:#dcfce7"] {
    background: rgba(16, 185, 129, 0.16) !important;
    border-color: rgba(52, 211, 153, 0.35) !important;
    color: #6ee7b7 !important;
  }
  html.dark-theme [style*="background:#fef2f2"],
  html.dark-theme [style*="background:#fee2e2"] {
    background: rgba(244, 63, 94, 0.16) !important;
    border-color: rgba(251, 113, 133, 0.38) !important;
    color: #fda4af !important;
  }
  html.dark-theme [style*="background:#fffbeb"],
  html.dark-theme [style*="background:#fef3c7"],
  html.dark-theme [style*="background:#ffedd5"] {
    background: rgba(245, 158, 11, 0.16) !important;
    border-color: rgba(251, 191, 36, 0.38) !important;
    color: #fcd34d !important;
  }
  html.dark-theme [style*="background:#e0f2fe"],
  html.dark-theme [style*="background:#dbeafe"] {
    background: rgba(56, 189, 248, 0.18) !important;
    border-color: rgba(56, 189, 248, 0.38) !important;
    color: #7dd3fc !important;
  }

  /* === Universal High-Contrast Ink Override (Zero Dark-on-Dark Invisible Text!) === */
  html.dark-theme [style*="color:#0f172a"],
  html.dark-theme [style*="color: #0f172a"],
  html.dark-theme [style*="color:#171b24"],
  html.dark-theme [style*="color:#1e293b"] {
    color: #f1f5f9 !important;
  }
  html.dark-theme [style*="color:#334155"],
  html.dark-theme [style*="color: #334155"],
  html.dark-theme [style*="color:#475569"] {
    color: #cbd5e1 !important;
  }
  html.dark-theme [style*="color:#64748b"] {
    color: #94a3b8 !important;
  }
  html.dark-theme [style*="color:#166534"],
  html.dark-theme [style*="color:#15803d"],
  html.dark-theme [style*="color:#14532d"] {
    color: #34d399 !important;
  }
  html.dark-theme [style*="color:#b91c1c"],
  html.dark-theme [style*="color:#991b1b"],
  html.dark-theme [style*="color:#7f1d1d"] {
    color: #fb7185 !important;
  }
  html.dark-theme [style*="color:#92400e"],
  html.dark-theme [style*="color:#9a3412"],
  html.dark-theme [style*="color:#b45309"] {
    color: #fbbf24 !important;
  }
  html.dark-theme [style*="color:#1e40af"],
  html.dark-theme [style*="color:#1d4ed8"],
  html.dark-theme [style*="color:#0369a1"],
  html.dark-theme [style*="color:#075985"],
  html.dark-theme [style*="color:#1e3a8a"] {
    color: #38bdf8 !important;
  }
  /* Preserve crisp white ink on solid Finviz treemap tiles & primary CTA buttons */
  html.dark-theme #sectorRotBody [style*="color:#ffffff"],
  html.dark-theme [style*="background:#0f172a"],
  html.dark-theme [style*="background:#2563eb"] {
    color: #ffffff !important;
  }
  html.dark-theme #sectorRotBody [style*="background:#15803d"] { background: #15803d !important; color: #ffffff !important; }
  html.dark-theme #sectorRotBody [style*="background:#16a34a"] { background: #16a34a !important; color: #ffffff !important; }
  html.dark-theme #sectorRotBody [style*="background:#22c55e"] { background: #22c55e !important; color: #ffffff !important; }
  html.dark-theme #sectorRotBody [style*="background:#991b1b"] { background: #991b1b !important; color: #ffffff !important; }
  html.dark-theme #sectorRotBody [style*="background:#dc2626"] { background: #dc2626 !important; color: #ffffff !important; }
  html.dark-theme #sectorRotBody [style*="background:#ef4444"] { background: #ef4444 !important; color: #ffffff !important; }

  /* === Neon Typography, Navigation, HUD Brief & Tables === */
  html.cyber-theme h1, html.cyber-theme h2 {
    background: linear-gradient(90deg, #e0f7ff 0%, #67e8f9 48%, #c084fc 100%);
    -webkit-background-clip: text; background-clip: text; color: transparent !important;
    letter-spacing: .25px;
  }
  html.cyber-theme #tabbar {
    background: rgba(5, 8, 20, .82) !important;
    border-bottom: 1px solid rgba(0,229,255,.28) !important;
    backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
    box-shadow: 0 8px 28px rgba(0,0,0,.55);
  }
  html.cyber-theme #tabbar button[data-tab] {
    border-color: rgba(0,229,255,.24) !important;
    color: #cbd5e1 !important;
    transition: all .2s ease;
  }
  html.cyber-theme #tabbar button[data-tab]:hover {
    border-color: rgba(0,229,255,.65) !important;
    box-shadow: 0 0 14px rgba(0,229,255,.32);
    color: #ffffff !important;
  }
  html.cyber-theme #tabbar button[data-tab][style*="#2563eb"],
  html.cyber-theme #tabbar button[data-tab][style*="rgb(37, 99, 235)"] {
    background: linear-gradient(90deg, #0891b2, #7c3aed) !important;
    border-color: transparent !important;
    color: #ffffff !important;
    box-shadow: 0 0 18px rgba(0,229,255,.45), 0 0 30px rgba(168,85,247,.28) !important;
  }
  html.cyber-theme #dailyActionBrief {
    border-left: 4px solid #00e5ff !important;
    animation: cyPulse 5s ease-in-out infinite;
    overflow: hidden;
  }
  html.cyber-theme #dailyActionBrief::after {
    content: ''; position: absolute; inset: 0; pointer-events: none;
    background: linear-gradient(90deg, transparent, rgba(0,229,255,.07), transparent);
    animation: cyScan 6s linear infinite;
  }
  html.cyber-theme table { background: transparent !important; }
  html.cyber-theme th {
    background: rgba(0,229,255,.08) !important;
    color: #7dd3fc !important;
    border-color: rgba(0,229,255,.16) !important;
  }
  html.cyber-theme td { border-color: rgba(148,163,184,.12) !important; }
  html.cyber-theme tbody tr:hover td { background: rgba(0,229,255,.07) !important; }
  html.cyber-theme .kpi .v, html.cyber-theme .kpi .k-val, html.cyber-theme .pc-v, html.cyber-theme .gc-v {
    font-family: "JetBrains Mono","SFMono-Regular",Consolas,monospace;
    text-shadow: 0 0 12px rgba(103,232,249,.28);
  }
  html.cyber-theme .lab-chip {
    background: rgba(15,23,42,.85) !important;
    border-color: rgba(0,229,255,.25) !important;
    color: #e2ecff !important;
  }
  html.cyber-theme .lab-chip.win {
    background: linear-gradient(135deg, rgba(8,145,178,.32), rgba(124,58,237,.28)) !important;
    border-color: rgba(0,229,255,.65) !important;
  }
  html.cyber-theme .mom-pill.bull { background: rgba(16,185,129,.22) !important; color: #34d399 !important; border: 1px solid rgba(52,211,153,.4); }
  html.cyber-theme .mom-pill.bear { background: rgba(244,63,94,.22) !important; color: #fb7185 !important; border: 1px solid rgba(251,113,133,.4); }
  html.cyber-theme .news-item, html.cyber-theme .macro-spk {
    background: rgba(13, 22, 42, .68) !important;
    border-color: rgba(56, 189, 248, .18) !important;
  }
  html.cyber-theme ::-webkit-scrollbar { width: 9px; height: 9px; }
  html.cyber-theme ::-webkit-scrollbar-thumb { background: linear-gradient(#0891b2,#7c3aed); border-radius: 9px; }
  html.cyber-theme ::-webkit-scrollbar-track { background: #070b16; }
  html.cyber-theme ::selection { background: rgba(0,229,255,.35); color: #fff; }

  /* === Live Neon Ticker Tape === */
  #cyTape {
    position: relative; overflow: hidden; white-space: nowrap; height: 28px; line-height: 28px;
    font: 600 11.5px/28px "JetBrains Mono",Consolas,monospace;
    border-bottom: 1px solid rgba(0,229,255,.22);
    background: linear-gradient(90deg, rgba(5,8,20,.96), rgba(12,20,42,.92), rgba(5,8,20,.96));
    display: none;
  }
  html.cyber-theme #cyTape { display: block; }
  #cyTape .cy-live {
    position: absolute; left: 0; top: 0; bottom: 0; z-index: 3;
    padding: 0 10px; background: linear-gradient(90deg, #050814 75%, transparent);
    color: #34d399; font-size: 10.5px; font-weight: 800; letter-spacing: .6px;
    display: inline-flex; align-items: center; gap: 5px;
  }
  #cyTape .cy-live-dot {
    width: 6px; height: 6px; border-radius: 50%; background: #34d399;
    box-shadow: 0 0 8px #34d399; animation: cyDot 1.8s ease-in-out infinite;
  }
  #cyTape .cy-track { display: inline-block; padding-left: 92px; animation: cyTape 65s linear infinite; }
  #cyTape:hover .cy-track { animation-play-state: paused; }
  #cyTape .cy-i { margin: 0 16px; color: #94a3b8; }
  #cyTape .cy-i b { color: #f1f5f9; margin-right: 5px; }
  #cyTape .up { color: #34d399; text-shadow: 0 0 8px rgba(52,211,153,.45); }
  #cyTape .dn { color: #fb7185; text-shadow: 0 0 8px rgba(251,113,133,.45); }
  #cyTape .cy-tag { color: #38bdf8; text-shadow: 0 0 8px rgba(56,189,248,.45); }

  /* === Cyber Toggle Pill === */
  #cyberToggleBtn {
    display: inline-flex; align-items: center; gap: 5px; padding: 6px 12px; border-radius: 999px;
    border: 1px solid rgba(0,229,255,.45); background: #050814; color: #67e8f9;
    font-size: 12px; font-weight: 800; cursor: pointer; white-space: nowrap; margin-left: 6px;
    box-shadow: 0 0 12px rgba(0,229,255,.22); transition: all .2s ease;
  }
  html.cyber-theme #cyberToggleBtn {
    background: linear-gradient(90deg, #0891b2, #7c3aed);
    color: #ffffff; border-color: transparent;
    box-shadow: 0 0 16px rgba(0,229,255,.4);
  }
  @media (prefers-reduced-motion: reduce) {
    html.cyber-theme body::before, html.cyber-theme body::after, #cyTape .cy-track,
    html.cyber-theme #dailyActionBrief, html.cyber-theme #dailyActionBrief::after,
    #cyTape .cy-live-dot { animation: none !important; }
  }`;

  const st = document.createElement('style');
  st.id = 'cyberThemeCss';
  st.textContent = css;
  document.head.appendChild(st);

  function isOn() { return document.documentElement.classList.contains('cyber-theme'); }
  function apply(on, persist) {
    const root = document.documentElement;
    root.classList.toggle('cyber-theme', on);
    if (on) {
      root.classList.add('dark-theme');
    } else {
      let dark = false;
      try { dark = localStorage.getItem('invest_terminal_theme') === 'dark'; } catch (e) {}
      root.classList.toggle('dark-theme', dark);
    }
    if (persist) { try { localStorage.setItem(KEY, on ? '1' : '0'); } catch (e) {} }
    const b = document.getElementById('cyberToggleBtn');
    if (b) b.textContent = on ? '⚡ 赛博终端 ON' : '⚡ 赛博终端';
    const tb = document.getElementById('themeToggleBtn');
    if (tb) tb.textContent = root.classList.contains('dark-theme') ? '☀️ 亮色模式' : '🌙 暗黑看盘';
    window.dispatchEvent(new CustomEvent('terminal-theme-changed', { detail: { dark: root.classList.contains('dark-theme') } }));
  }

  // If user switches to Light Mode via #themeToggleBtn, cleanly turn off Cyber Mode too
  window.addEventListener('terminal-theme-changed', function (ev) {
    if (ev && ev.detail && ev.detail.dark === false && isOn()) {
      document.documentElement.classList.remove('cyber-theme');
      try { localStorage.setItem(KEY, '0'); } catch (e) {}
      const b = document.getElementById('cyberToggleBtn');
      if (b) b.textContent = '⚡ 赛博终端';
    }
  });

  let saved = null;
  try { saved = localStorage.getItem(KEY); } catch (e) {}
  if (saved !== '0') apply(true, false);

  function mountToggle() {
    if (document.getElementById('cyberToggleBtn')) return;
    const b = document.createElement('button');
    b.type = 'button';
    b.id = 'cyberToggleBtn';
    b.textContent = isOn() ? '⚡ 赛博终端 ON' : '⚡ 赛博终端';
    b.onclick = () => apply(!isOn(), true);
    const themeBtn = document.getElementById('themeToggleBtn');
    if (themeBtn && themeBtn.parentNode) {
      themeBtn.parentNode.insertBefore(b, themeBtn.nextSibling);
    } else {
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
    tape.innerHTML = '<span class="cy-live"><span class="cy-live-dot"></span>LIVE</span>'
      + '<div class="cy-track"><span class="cy-i">⚡ INVEST TERMINAL · X16_THERM · PAPER US-50000-001 · LOADING MARKET TAPE…</span></div>';
    anchor.parentNode.insertBefore(tape, anchor);

    Promise.all([
      fetch('./dashboard/data/x11_shadow_race.json?t=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null),
      fetch('./dashboard/data/sector_rotation.json?t=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null),
      fetch('./dashboard/data/macro_risk_radar.json?t=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null),
    ]).then(([race, sec, risk]) => {
      let html = '';
      if (race && Array.isArray(race.strategies)) {
        const x16 = race.strategies.find(s => s.id === 'X16_THERM');
        if (x16 && x16.ytd_return_pct != null) {
          const y = Number(x16.ytd_return_pct);
          html += `<span class="cy-i"><b>⚡ X16_THERM YTD</b><span class="${y >= 0 ? 'up' : 'dn'}">${y >= 0 ? '▲ +' : '▼ '}${y.toFixed(2)}%</span></span>`;
        }
      }
      const items = [];
      const spy = sec && sec.spy_benchmark;
      if (spy && spy.ret_1d_pct != null) items.push(['SPY', spy.close, spy.ret_1d_pct]);
      ((sec && sec.sectors) || []).forEach(s => items.push([s.ticker, s.close, s.ret_1d_pct]));
      const fmt = (t, c, r) => {
        const n = Number(r);
        const cls = n >= 0 ? 'up' : 'dn';
        return `<span class="cy-i"><b>${t}</b>${c != null ? '$' + Number(c).toFixed(2) + ' ' : ''}<span class="${cls}">${n >= 0 ? '▲' : '▼'} ${Math.abs(n).toFixed(2)}%</span></span>`;
      };
      html += items.filter(x => Number.isFinite(Number(x[2]))).map(x => fmt(x[0], x[1], x[2])).join('');
      if (sec && sec.absorption_ratio && sec.absorption_ratio.latest) {
        html += `<span class="cy-i"><b>AR 吸收率</b><span class="cy-tag">${Number(sec.absorption_ratio.latest.ar_pct).toFixed(1)}%</span></span>`;
      }
      if (risk) {
        const hy = risk.hy_oas && risk.hy_oas.latest, vt = risk.vix_term_structure && risk.vix_term_structure.latest;
        if (hy != null) html += `<span class="cy-i"><b>HY OAS</b><span class="${hy >= 3.8 ? 'dn' : 'up'}">${Number(hy).toFixed(2)}%</span></span>`;
        if (vt != null) html += `<span class="cy-i"><b>VIX/3M</b><span class="${vt >= 0.9 ? 'dn' : 'up'}">${Number(vt).toFixed(2)}x</span></span>`;
      }
      if (!html) return;
      const track = tape.querySelector('.cy-track');
      track.innerHTML = html + html;
      track.style.paddingLeft = '92px';
    });
  }

  function init() { mountToggle(); mountTape(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => setTimeout(init, 0));
  else setTimeout(init, 0);
  if (reduce) document.documentElement.classList.add('cy-reduced');
})();
