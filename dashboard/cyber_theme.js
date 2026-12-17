/* ⚡ Cyber Quant Command Center v3 (Next-Gen Wall Street Sci-Fi Cockpit)
 * Pure presentation layer — ZERO modifications to X16_THERM strategy or ledgers.
 * Features:
 *   1. Full-viewport 60fps interactive Neural Quant Constellation Canvas (mouse-reactive nodes & filaments)
 *   2. Cinematic Hedge-Fund Command Center Hero HUD:
 *      - 3-ring rotating orbital telemetry radar core (BEAR / BULL color-coded)
 *      - Animated roll-up portfolio NAV counter + live ECG heartbeat waveform
 *      - Real-time ticking dual Wall Street (NY ET) & Beijing (CST) digital clocks + NYSE session status
 *   3. Interactive mouse-tracking holographic spotlight & glowing Sci-Fi HUD corner brackets
 *   4. Universal dark-glass high-contrast overrides (zero white patches, zero dark-on-dark ink)
 *   5. Pulsing ● LIVE neon ticker tape (X16_THERM YTD + SPY + 10 Sectors + AR + HY OAS + VIX/3M)
 */
(function () {
  'use strict';
  const KEY = 'invest_terminal_cyber';
  const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const css = `
  /* === Base Deep Space Canvas + Animated Aurora & Horizon Grid === */
  html.cyber-theme, html.cyber-theme body {
    background: #030611 !important;
    color: #e2ecff !important;
  }
  #cyCanvas {
    position: fixed; inset: 0; width: 100vw; height: 100vh;
    z-index: -1; pointer-events: none; display: none; opacity: .78;
  }
  html.cyber-theme #cyCanvas { display: block; }
  html.cyber-theme body::before {
    content: ''; position: fixed; inset: -20%; z-index: -3; pointer-events: none;
    background:
      radial-gradient(45% 38% at 12% 16%, rgba(0,229,255,.18), transparent 70%),
      radial-gradient(38% 34% at 88% 12%, rgba(168,85,247,.22), transparent 70%),
      radial-gradient(46% 38% at 55% 94%, rgba(16,185,129,.14), transparent 70%);
    filter: blur(18px);
    animation: cyAurora 24s ease-in-out infinite alternate;
  }
  html.cyber-theme body::after {
    content: ''; position: fixed; left: -50%; right: -50%; bottom: -12%; height: 48%; z-index: -2; pointer-events: none;
    background-image:
      linear-gradient(rgba(0,229,255,.11) 1px, transparent 1px),
      linear-gradient(90deg, rgba(0,229,255,.11) 1px, transparent 1px);
    background-size: 52px 52px;
    transform: perspective(520px) rotateX(64deg);
    mask-image: linear-gradient(to top, rgba(0,0,0,.85), transparent);
    -webkit-mask-image: linear-gradient(to top, rgba(0,0,0,.85), transparent);
    animation: cyGrid 5.5s linear infinite;
  }
  @keyframes cyAurora { 0%{transform:translate(0,0) scale(1)} 50%{transform:translate(3%,-2%) scale(1.07)} 100%{transform:translate(-3%,2%) scale(1.02)} }
  @keyframes cyGrid { from{background-position:0 0} to{background-position:0 52px} }
  @keyframes cyPulse { 0%,100%{box-shadow:0 0 0 0 rgba(0,229,255,.10)} 50%{box-shadow:0 0 24px 2px rgba(0,229,255,.30)} }
  @keyframes cyScan { from{transform:translateX(-110%)} to{transform:translateX(110%)} }
  @keyframes cyTape { from{transform:translateX(0)} to{transform:translateX(-50%)} }
  @keyframes cyDot { 0%,100%{opacity:1;transform:scale(1)} 50%{opacity:.4;transform:scale(.8)} }
  @keyframes cySpinCW { from{transform:rotate(0deg)} to{transform:rotate(360deg)} }
  @keyframes cySpinCCW { from{transform:rotate(360deg)} to{transform:rotate(0deg)} }
  @keyframes cyEcg { from{stroke-dashoffset:260} to{stroke-dashoffset:0} }

  /* === Cinematic Command Center Hero HUD === */
  #cyCommandHud {
    display: none; position: relative; max-width: 1240px; margin: 12px auto 12px;
    padding: 16px 20px; border-radius: 16px; overflow: hidden;
    background: linear-gradient(135deg, rgba(9,16,36,.88) 0%, rgba(16,13,40,.84) 55%, rgba(7,22,36,.88) 100%);
    border: 1px solid rgba(0,229,255,.32);
    backdrop-filter: blur(16px) saturate(160%); -webkit-backdrop-filter: blur(16px) saturate(160%);
    box-shadow: 0 0 40px rgba(0,229,255,.10), 0 0 0 1px rgba(168,85,247,.14) inset, 0 16px 40px rgba(0,0,0,.55);
  }
  html.cyber-theme #cyCommandHud { display: block; }
  /* Sci-Fi HUD Corner Brackets */
  #cyCommandHud::before, #cyCommandHud::after {
    content: ''; position: absolute; width: 18px; height: 18px; pointer-events: none;
  }
  #cyCommandHud::before { top: 6px; left: 6px; border-top: 2px solid #00e5ff; border-left: 2px solid #00e5ff; }
  #cyCommandHud::after { bottom: 6px; right: 6px; border-bottom: 2px solid #a855f7; border-right: 2px solid #a855f7; }
  .cy-hud-grid {
    display: grid; grid-template-columns: auto 1fr auto; gap: 18px; align-items: center;
  }
  @media (max-width: 860px) { .cy-hud-grid { grid-template-columns: 1fr; text-align: left; } }
  .cy-radar-wrap { position: relative; width: 82px; height: 82px; flex: none; display: grid; place-items: center; }
  .cy-radar-svg { width: 82px; height: 82px; }
  .cy-ring-outer { transform-origin: 41px 41px; animation: cySpinCW 14s linear infinite; }
  .cy-ring-inner { transform-origin: 41px 41px; animation: cySpinCCW 9s linear infinite; }
  .cy-radar-lbl {
    position: absolute; font: 900 10px/1.1 "JetBrains Mono",Consolas,monospace;
    text-align: center; letter-spacing: .6px;
  }
  .cy-hud-kicker {
    font: 700 10.5px/1.2 "JetBrains Mono",Consolas,monospace;
    color: #38bdf8; letter-spacing: 1.4px; text-transform: uppercase;
    display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  }
  .cy-hud-nav-row {
    display: flex; align-items: baseline; gap: 14px; flex-wrap: wrap; margin-top: 5px;
  }
  .cy-hud-nav {
    font: 900 28px/1.1 "JetBrains Mono",Consolas,monospace;
    background: linear-gradient(90deg, #ffffff 0%, #67e8f9 60%, #a78bfa 100%);
    -webkit-background-clip: text; background-clip: text; color: transparent;
    text-shadow: 0 0 24px rgba(0,229,255,.28);
  }
  .cy-hud-metrics {
    display: flex; gap: 10px; flex-wrap: wrap; margin-top: 8px;
  }
  .cy-hud-chip {
    padding: 4px 10px; border-radius: 8px; font: 700 11.5px/1.3 "JetBrains Mono",Consolas,monospace;
    background: rgba(15,23,42,.72); border: 1px solid rgba(56,189,248,.24); color: #cbd5e1;
  }
  .cy-hud-chip b { color: #34d399; }
  .cy-hud-chip.warn b { color: #fbbf24; }
  .cy-hud-chip.bear b { color: #fb7185; }
  .cy-clocks {
    display: flex; flex-direction: column; gap: 6px; min-width: 195px;
    padding: 10px 12px; border-radius: 12px;
    background: rgba(5,10,24,.72); border: 1px solid rgba(168,85,247,.28);
    font-family: "JetBrains Mono",Consolas,monospace;
  }
  .cy-clk-row { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; font-size: 11px; color: #94a3b8; }
  .cy-clk-val { font-size: 13.5px; font-weight: 800; color: #f1f5f9; letter-spacing: .5px; }
  .cy-mkt-pill {
    margin-top: 2px; padding: 3px 8px; border-radius: 999px; font-size: 10.5px; font-weight: 800;
    text-align: center; letter-spacing: .5px;
  }
  .cy-mkt-pill.open { background: rgba(16,185,129,.20); color: #34d399; border: 1px solid rgba(52,211,153,.45); }
  .cy-mkt-pill.closed { background: rgba(148,163,184,.14); color: #94a3b8; border: 1px solid rgba(148,163,184,.28); }
  .cy-ecg { width: 120px; height: 24px; opacity: .9; }
  .cy-ecg path { stroke-dasharray: 260; animation: cyEcg 2.6s linear infinite; }

  /* === Frosted Glass Cards + Holographic Mouse Spotlight === */
  html.cyber-theme .card, html.cyber-theme .hero, html.cyber-theme .kpi, html.cyber-theme .gcard,
  html.cyber-theme .pulse-card, html.cyber-theme details, html.cyber-theme #runtimeStrip .rt-item {
    background:
      radial-gradient(360px circle at var(--mx, 50%) var(--my, -40%), rgba(0,229,255,.11), transparent 60%),
      linear-gradient(155deg, rgba(14,22,44,.76), rgba(6,11,24,.72)) !important;
    border: 1px solid rgba(0,229,255,.20) !important;
    backdrop-filter: blur(12px) saturate(145%);
    -webkit-backdrop-filter: blur(12px) saturate(145%);
    box-shadow: 0 0 0 1px rgba(168,85,247,.07) inset, 0 10px 30px rgba(0,0,0,.48) !important;
    transition: border-color .22s ease, box-shadow .22s ease, transform .22s ease;
  }
  html.cyber-theme .card:hover, html.cyber-theme .kpi:hover, html.cyber-theme .gcard:hover {
    border-color: rgba(0,229,255,.48) !important;
    box-shadow: 0 0 0 1px rgba(0,229,255,.20) inset, 0 0 28px rgba(0,229,255,.16), 0 14px 36px rgba(0,0,0,.55) !important;
  }
  html.cyber-theme .card { position: relative; }
  html.cyber-theme .card::before {
    content: ''; position: absolute; top: 0; left: 12px; right: 12px; height: 1.5px; pointer-events: none;
    background: linear-gradient(90deg, transparent, #00e5ff, #a855f7, transparent);
    opacity: .85;
  }

  /* === Universal Dark-Glass Override for ALL Nested Inline Light Boxes === */
  html.dark-theme [style*="background:#ffffff"],
  html.dark-theme [style*="background: #ffffff"],
  html.dark-theme [style*="background:#fff;"],
  html.dark-theme [style*="background:#fff\""],
  html.dark-theme [style*="background:#f8fafc"],
  html.dark-theme [style*="background:#f1f5f9"],
  html.dark-theme [style*="background:#f0f9ff"],
  html.dark-theme [style*="background:#eff6ff"],
  html.dark-theme [style*="background:#fff7ed"] {
    background: rgba(11, 19, 38, 0.84) !important;
    border-color: rgba(56, 189, 248, 0.22) !important;
    color: #e2ecff !important;
  }
  html.dark-theme [style*="background:#f0fdf4"],
  html.dark-theme [style*="background:#dcfce7"] {
    background: rgba(16, 185, 129, 0.16) !important;
    border-color: rgba(52, 211, 153, 0.36) !important;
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

  /* === Universal High-Contrast Ink Override === */
  html.dark-theme [style*="color:#0f172a"],
  html.dark-theme [style*="color: #0f172a"],
  html.dark-theme [style*="color:#171b24"],
  html.dark-theme [style*="color:#1e293b"] { color: #f1f5f9 !important; }
  html.dark-theme [style*="color:#334155"],
  html.dark-theme [style*="color: #334155"],
  html.dark-theme [style*="color:#475569"] { color: #cbd5e1 !important; }
  html.dark-theme [style*="color:#64748b"] { color: #94a3b8 !important; }
  html.dark-theme [style*="color:#166534"],
  html.dark-theme [style*="color:#15803d"],
  html.dark-theme [style*="color:#14532d"] { color: #34d399 !important; }
  html.dark-theme [style*="color:#b91c1c"],
  html.dark-theme [style*="color:#991b1b"],
  html.dark-theme [style*="color:#7f1d1d"] { color: #fb7185 !important; }
  html.dark-theme [style*="color:#92400e"],
  html.dark-theme [style*="color:#9a3412"],
  html.dark-theme [style*="color:#b45309"] { color: #fbbf24 !important; }
  html.dark-theme [style*="color:#1e40af"],
  html.dark-theme [style*="color:#1d4ed8"],
  html.dark-theme [style*="color:#0369a1"],
  html.dark-theme [style*="color:#075985"],
  html.dark-theme [style*="color:#1e3a8a"] { color: #38bdf8 !important; }
  html.dark-theme #sectorRotBody [style*="color:#ffffff"],
  html.dark-theme [style*="background:#0f172a"],
  html.dark-theme [style*="background:#2563eb"] { color: #ffffff !important; }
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
    background: rgba(4, 7, 18, .85) !important;
    border-bottom: 1px solid rgba(0,229,255,.30) !important;
    backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
    box-shadow: 0 8px 30px rgba(0,0,0,.60);
  }
  html.cyber-theme #tabbar button[data-tab] {
    border-color: rgba(0,229,255,.24) !important; color: #cbd5e1 !important; transition: all .2s ease;
  }
  html.cyber-theme #tabbar button[data-tab]:hover {
    border-color: rgba(0,229,255,.70) !important; box-shadow: 0 0 16px rgba(0,229,255,.35); color: #ffffff !important;
  }
  html.cyber-theme #tabbar button[data-tab][style*="#2563eb"],
  html.cyber-theme #tabbar button[data-tab][style*="rgb(37, 99, 235)"] {
    background: linear-gradient(90deg, #0891b2, #7c3aed) !important;
    border-color: transparent !important; color: #ffffff !important;
    box-shadow: 0 0 20px rgba(0,229,255,.48), 0 0 32px rgba(168,85,247,.30) !important;
  }
  html.cyber-theme #dailyActionBrief {
    border-left: 4px solid #00e5ff !important;
    animation: cyPulse 5s ease-in-out infinite;
    overflow: hidden;
  }
  html.cyber-theme #dailyActionBrief::after {
    content: ''; position: absolute; inset: 0; pointer-events: none;
    background: linear-gradient(90deg, transparent, rgba(0,229,255,.08), transparent);
    animation: cyScan 6s linear infinite;
  }
  html.cyber-theme table { background: transparent !important; }
  html.cyber-theme th {
    background: rgba(0,229,255,.08) !important; color: #7dd3fc !important; border-color: rgba(0,229,255,.16) !important;
  }
  html.cyber-theme td { border-color: rgba(148,163,184,.12) !important; }
  html.cyber-theme tbody tr:hover td { background: rgba(0,229,255,.08) !important; }
  html.cyber-theme .kpi .v, html.cyber-theme .kpi .k-val, html.cyber-theme .pc-v, html.cyber-theme .gc-v {
    font-family: "JetBrains Mono","SFMono-Regular",Consolas,monospace;
    text-shadow: 0 0 12px rgba(103,232,249,.30);
  }
  html.cyber-theme .lab-chip {
    background: rgba(15,23,42,.85) !important; border-color: rgba(0,229,255,.25) !important; color: #e2ecff !important;
  }
  html.cyber-theme .lab-chip.win {
    background: linear-gradient(135deg, rgba(8,145,178,.32), rgba(124,58,237,.28)) !important;
    border-color: rgba(0,229,255,.65) !important;
  }
  html.cyber-theme .mom-pill.bull { background: rgba(16,185,129,.22) !important; color: #34d399 !important; border: 1px solid rgba(52,211,153,.4); }
  html.cyber-theme .mom-pill.bear { background: rgba(244,63,94,.22) !important; color: #fb7185 !important; border: 1px solid rgba(251,113,133,.4); }
  html.cyber-theme .news-item, html.cyber-theme .macro-spk {
    background: rgba(13, 22, 42, .68) !important; border-color: rgba(56, 189, 248, .18) !important;
  }
  html.cyber-theme ::-webkit-scrollbar { width: 9px; height: 9px; }
  html.cyber-theme ::-webkit-scrollbar-thumb { background: linear-gradient(#0891b2,#7c3aed); border-radius: 9px; }
  html.cyber-theme ::-webkit-scrollbar-track { background: #050814; }
  html.cyber-theme ::selection { background: rgba(0,229,255,.35); color: #fff; }

  /* === Live Neon Ticker Tape === */
  #cyTape {
    position: relative; overflow: hidden; white-space: nowrap; height: 28px; line-height: 28px;
    font: 600 11.5px/28px "JetBrains Mono",Consolas,monospace;
    border-bottom: 1px solid rgba(0,229,255,.22);
    background: linear-gradient(90deg, rgba(3,6,17,.97), rgba(10,18,40,.94), rgba(3,6,17,.97));
    display: none;
  }
  html.cyber-theme #cyTape { display: block; }
  #cyTape .cy-live {
    position: absolute; left: 0; top: 0; bottom: 0; z-index: 3;
    padding: 0 12px 0 10px; background: linear-gradient(90deg, #030611 76%, transparent);
    color: #34d399; font-size: 10.5px; font-weight: 800; letter-spacing: .7px;
    display: inline-flex; align-items: center; gap: 5px;
  }
  #cyTape .cy-live-dot {
    width: 6px; height: 6px; border-radius: 50%; background: #34d399;
    box-shadow: 0 0 9px #34d399; animation: cyDot 1.6s ease-in-out infinite;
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
    box-shadow: 0 0 18px rgba(0,229,255,.45);
  }
  @media (prefers-reduced-motion: reduce) {
    html.cyber-theme body::before, html.cyber-theme body::after, #cyTape .cy-track,
    html.cyber-theme #dailyActionBrief, html.cyber-theme #dailyActionBrief::after,
    #cyTape .cy-live-dot, .cy-ring-outer, .cy-ring-inner, .cy-ecg path { animation: none !important; }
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

  // =========================================================================
  // 1. 60fps Interactive Neural Quant Constellation Canvas
  // =========================================================================
  function mountConstellationCanvas() {
    if (reduce || document.getElementById('cyCanvas')) return;
    const cv = document.createElement('canvas');
    cv.id = 'cyCanvas';
    document.body.insertBefore(cv, document.body.firstChild);
    const ctx = cv.getContext('2d');
    if (!ctx) return;

    let W = 0, H = 0, nodes = [];
    const mouse = { x: -9999, y: -9999 };
    function resize() {
      W = cv.width = window.innerWidth;
      H = cv.height = window.innerHeight;
      const targetN = Math.min(58, Math.max(26, Math.floor((W * H) / 28000)));
      if (nodes.length !== targetN) {
        nodes = Array.from({ length: targetN }, () => ({
          x: Math.random() * W,
          y: Math.random() * H,
          vx: (Math.random() - 0.5) * 0.36,
          vy: (Math.random() - 0.5) * 0.36,
          r: 1.2 + Math.random() * 1.6,
          hue: Math.random() > 0.35 ? '0,229,255' : '168,85,247',
        }));
      }
    }
    resize();
    window.addEventListener('resize', resize, { passive: true });
    window.addEventListener('mousemove', e => { mouse.x = e.clientX; mouse.y = e.clientY; }, { passive: true });
    window.addEventListener('mouseleave', () => { mouse.x = -9999; mouse.y = -9999; }, { passive: true });

    let rafId = null;
    function tick() {
      rafId = requestAnimationFrame(tick);
      if (!isOn() || document.hidden) return;
      ctx.clearRect(0, 0, W, H);
      for (let i = 0; i < nodes.length; i++) {
        const a = nodes[i];
        a.x += a.vx; a.y += a.vy;
        if (a.x < 0 || a.x > W) a.vx *= -1;
        if (a.y < 0 || a.y > H) a.vy *= -1;

        // Draw node glow
        ctx.beginPath();
        ctx.arc(a.x, a.y, a.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${a.hue},0.75)`;
        ctx.fill();

        // Connect nearby nodes
        for (let j = i + 1; j < nodes.length; j++) {
          const b = nodes[j];
          const dx = a.x - b.x, dy = a.y - b.y;
          const d2 = dx * dx + dy * dy;
          if (d2 < 17500) {
            const al = (1 - Math.sqrt(d2) / 132) * 0.24;
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.strokeStyle = `rgba(0,229,255,${al.toFixed(3)})`;
            ctx.lineWidth = 0.8;
            ctx.stroke();
          }
        }
        // Connect to mouse pointer for interactive sci-fi constellation feel
        const mx = a.x - mouse.x, my = a.y - mouse.y;
        const md2 = mx * mx + my * my;
        if (md2 < 29000) {
          const al = (1 - Math.sqrt(md2) / 170) * 0.48;
          ctx.beginPath();
          ctx.moveTo(a.x, a.y);
          ctx.lineTo(mouse.x, mouse.y);
          ctx.strokeStyle = `rgba(168,85,247,${al.toFixed(3)})`;
          ctx.lineWidth = 1.05;
          ctx.stroke();
        }
      }
    }
    tick();
  }

  // =========================================================================
  // 2. Interactive Holographic Mouse Spotlight on Cards
  // =========================================================================
  function bindCardSpotlights() {
    if (reduce) return;
    document.addEventListener('mousemove', e => {
      if (!isOn()) return;
      const card = e.target && e.target.closest ? e.target.closest('.card, .kpi, .gcard, .pulse-card') : null;
      if (!card) return;
      const r = card.getBoundingClientRect();
      card.style.setProperty('--mx', (e.clientX - r.left).toFixed(0) + 'px');
      card.style.setProperty('--my', (e.clientY - r.top).toFixed(0) + 'px');
    }, { passive: true });
  }

  // =========================================================================
  // 3. Cinematic Hedge-Fund Command Center Hero HUD (index.html)
  // =========================================================================
  function animateRollNumber(el, target, prefix, suffix, decimals) {
    if (!el || !Number.isFinite(target)) return;
    if (reduce) { el.textContent = prefix + target.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) + suffix; return; }
    const start = performance.now();
    const dur = 850;
    const from = target * 0.92;
    function step(now) {
      const t = Math.min(1, (now - start) / dur);
      const ease = 1 - Math.pow(1 - t, 3);
      const cur = from + (target - from) * ease;
      el.textContent = prefix + cur.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) + suffix;
      if (t < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  function mountCommandHud() {
    if (document.getElementById('cyCommandHud')) return;
    const isMain = Boolean(document.getElementById('tabbar'));
    if (!isMain) return;
    const anchor = document.getElementById('sysTelemetryDrawer') || document.getElementById('tabbar');
    if (!anchor || !anchor.parentNode) return;

    const hud = document.createElement('section');
    hud.id = 'cyCommandHud';
    hud.innerHTML =
      '<div class="cy-hud-grid">'
      + '<div class="cy-radar-wrap">'
      + '<svg class="cy-radar-svg" viewBox="0 0 82 82">'
      + '<circle cx="41" cy="41" r="37" fill="none" stroke="rgba(0,229,255,.18)" stroke-width="1"/>'
      + '<circle class="cy-ring-outer" cx="41" cy="41" r="34" fill="none" stroke="#00e5ff" stroke-width="2" stroke-dasharray="42 18 12 18" stroke-linecap="round"/>'
      + '<circle class="cy-ring-inner" cx="41" cy="41" r="25" fill="none" stroke="#a855f7" stroke-width="1.6" stroke-dasharray="28 14 8 14" stroke-linecap="round"/>'
      + '<circle cx="41" cy="41" r="18" fill="rgba(0,229,255,.07)" stroke="rgba(0,229,255,.3)" stroke-width="1"/>'
      + '</svg>'
      + '<div class="cy-radar-lbl" id="cyHudRadarLbl" style="color:#67e8f9">QUANT<br/>CORE</div>'
      + '</div>'
      + '<div>'
      + '<div class="cy-hud-kicker"><span>⚡ QUANT COMMAND TERMINAL // US-50000-001</span><span>ENGINE: X16_THERM (FROZEN 1.0x)</span>'
      + '<svg class="cy-ecg" viewBox="0 0 120 24"><path d="M0 12 L24 12 L32 12 L38 4 L44 21 L50 8 L56 12 L84 12 L90 5 L96 19 L102 12 L120 12" fill="none" stroke="#34d399" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
      + '</div>'
      + '<div class="cy-hud-nav-row">'
      + '<span class="cy-hud-nav" id="cyHudNav">$50,000.00</span>'
      + '<span id="cyHudYtdBadge" style="font:800 13px/1 JetBrains Mono,monospace;color:#34d399">SYNCING…</span>'
      + '</div>'
      + '<div class="cy-hud-metrics" id="cyHudMetrics">'
      + '<span class="cy-hud-chip">REGIME <b id="cyHudRegime">—</b></span>'
      + '<span class="cy-hud-chip">ALPHA vs SPY <b id="cyHudAlpha">—</b></span>'
      + '<span class="cy-hud-chip">2026 SHARPE <b id="cyHudSharpe">—</b></span>'
      + '<span class="cy-hud-chip">MAX DD <b id="cyHudMdd">—</b></span>'
      + '<span class="cy-hud-chip">KILL SWITCH <b id="cyHudKs">ARMED</b></span>'
      + '</div></div>'
      + '<div class="cy-clocks">'
      + '<div class="cy-clk-row"><span>🇺🇸 NEW YORK (ET)</span><span class="cy-clk-val" id="cyClkNy">--:--:--</span></div>'
      + '<div class="cy-clk-row"><span>🇨🇳 BEIJING (CST)</span><span class="cy-clk-val" id="cyClkBj">--:--:--</span></div>'
      + '<div class="cy-mkt-pill closed" id="cyMktPill">● CHECKING NYSE…</div>'
      + '</div></div>';
    anchor.parentNode.insertBefore(hud, anchor.nextSibling);

    // Live ticking dual clocks + NYSE market hours status
    function tickClocks() {
      const now = new Date();
      try {
        const nyTime = new Intl.DateTimeFormat('en-GB', { timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }).format(now);
        const bjTime = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Shanghai', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }).format(now);
        const nyEl = document.getElementById('cyClkNy'), bjEl = document.getElementById('cyClkBj');
        if (nyEl) nyEl.textContent = nyTime;
        if (bjEl) bjEl.textContent = bjTime;

        const nyParts = new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', weekday: 'short', hour: '2-digit', minute: '2-digit', hour12: false }).formatToParts(now);
        const wd = (nyParts.find(p => p.type === 'weekday') || {}).value || '';
        const hh = Number((nyParts.find(p => p.type === 'hour') || {}).value || 0);
        const mm = Number((nyParts.find(p => p.type === 'minute') || {}).value || 0);
        const mins = hh * 60 + mm;
        const isWeekday = !/Sat|Sun/i.test(wd);
        const isOpen = isWeekday && mins >= 570 && mins < 960;
        const isPre = isWeekday && mins >= 240 && mins < 570;
        const pill = document.getElementById('cyMktPill');
        if (pill) {
          pill.className = 'cy-mkt-pill ' + (isOpen ? 'open' : 'closed');
          pill.textContent = isOpen ? '● NYSE LIVE TRADING' : (isPre ? '◐ PRE-MARKET SESSION' : '● NYSE AFTER-HOURS');
        }
      } catch (e) {}
    }
    tickClocks();
    setInterval(tickClocks, 1000);

    // Hydrate Command HUD with live equity, regime, alpha, sharpe & kill switch
    Promise.all([
      fetch('./dashboard/data/broker_paper.json?t=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null),
      fetch('./dashboard/data/x11_shadow_race.json?t=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null),
      fetch('./dashboard/data/mom_stop12_5.json?t=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null),
    ]).then(([bp, race, mom]) => {
      const eq = (bp && bp.account && Number(bp.account.equity)) || (mom && Number(mom.equity)) || 50000;
      animateRollNumber(document.getElementById('cyHudNav'), eq, '$', '', 2);

      const x16 = race && Array.isArray(race.strategies) ? race.strategies.find(s => s.id === 'X16_THERM') : null;
      const spy = race && race.spy_benchmark;
      if (x16) {
        const ytd = Number(x16.ytd_return_pct || 0);
        const spyYtd = Number((spy && spy.ytd_return_pct) || 0);
        const alpha = ytd - spyYtd;
        const yEl = document.getElementById('cyHudYtdBadge');
        if (yEl) {
          yEl.textContent = `2026 YTD ${ytd >= 0 ? '+' : ''}${ytd.toFixed(2)}%`;
          yEl.style.color = ytd >= 0 ? '#34d399' : '#fb7185';
        }
        const aEl = document.getElementById('cyHudAlpha');
        if (aEl) aEl.textContent = `${alpha >= 0 ? '+' : ''}${alpha.toFixed(2)}%`;
        const sEl = document.getElementById('cyHudSharpe');
        if (sEl) sEl.textContent = Number(x16.ytd_sharpe || 0).toFixed(2);
        const mEl = document.getElementById('cyHudMdd');
        if (mEl) mEl.textContent = `${Number(x16.ytd_mdd_pct || 0).toFixed(2)}%`;
      }
      const reg = String((mom && mom.regime) || (x16 && x16.regime) || 'DEFENSIVE');
      const isBull = /BULL/i.test(reg);
      const rEl = document.getElementById('cyHudRegime');
      if (rEl) {
        rEl.textContent = reg;
        rEl.parentElement.classList.add(isBull ? 'ok' : 'bear');
      }
      const radLbl = document.getElementById('cyHudRadarLbl');
      if (radLbl) {
        radLbl.innerHTML = isBull ? 'BULL<br/>OFFENSE' : 'BEAR<br/>SHIELD';
        radLbl.style.color = isBull ? '#34d399' : '#fb7185';
      }
      const ksTrig = bp && bp.kill_switch && bp.kill_switch.triggered;
      const ksEl = document.getElementById('cyHudKs');
      if (ksEl) {
        ksEl.textContent = ksTrig ? 'TRIGGERED' : 'ARMED · OK';
        ksEl.style.color = ksTrig ? '#fb7185' : '#34d399';
      }
    });
  }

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
        return `<span class="cy-i"><b>${esc(t)}</b>${c != null ? '$' + Number(c).toFixed(2) + ' ' : ''}<span class="${cls}">${n >= 0 ? '▲' : '▼'} ${Math.abs(n).toFixed(2)}%</span></span>`;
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

  function init() {
    mountConstellationCanvas();
    bindCardSpotlights();
    mountToggle();
    mountTape();
    mountCommandHud();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => setTimeout(init, 0));
  else setTimeout(init, 0);
  if (reduce) document.documentElement.classList.add('cy-reduced');
})();
