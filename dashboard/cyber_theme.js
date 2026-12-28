/* ⚡ OMEGA QUANT COMMAND CENTER v4.1 (Cinematic Hedge-Fund Sci-Fi Motion Engine)
 * Pure presentation layer — ZERO modifications to X16_THERM strategy or production ledgers.
 * Dynamic Motion Suite (100% local Canvas + CSS, zero audio/SFX, zero external CDN deps):
 *   1. Fullscreen 60fps Canvas: Neural Constellation Network + Matrix Quant Telemetry Rain + Click Shockwaves
 *   2. Real-Time 3D Rotating Wireframe Financial Globe Canvas with Glowing Global Hubs & Capital-Flow Laser Arcs
 *   3. Live 60fps Quant Spectrum & Dual-Harmonic Oscilloscope Canvas inside the Command HUD
 *   4. Energized Flowing Conic-Gradient Laser Perimeter Border + 0.9s Holographic Scramble Boot Decode
 *   5. Subtle 3D Perspective Tilt + Specular Mouse Spotlight on KPI / Brief Cards + Tab Holographic Slide-In
 *   6. Silky 60fps rAF-driven ● LIVE Neon Ticker Tape (immune to OS reduced-motion freeze; pauses on hover)
 */
(function () {
  'use strict';
  const KEY = 'invest_terminal_cyber';
  const reduce = false; // Motion is explicitly controlled via the ⚡ 赛博终端 ON/OFF toggle button
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const css = `
  @property --cy-angle { syntax: '<angle>'; initial-value: 0deg; inherits: false; }

  html.cyber-theme, html.cyber-theme body {
    background: #020510 !important;
    color: #e2ecff !important;
    overflow-x: clip !important;
  }
  #cyCanvas {
    position: fixed; inset: 0; width: 100%; height: 100%;
    z-index: -1; pointer-events: none; display: none; opacity: .92;
  }
  html.cyber-theme #cyCanvas { display: block; }

  /* Full-screen periodic holographic laser scanline */
  #cyLaserBeam {
    position: fixed; left: 0; right: 0; top: -120px; height: 90px; z-index: 998; pointer-events: none; display: none;
    background: linear-gradient(180deg, transparent, rgba(0,229,255,.07) 65%, rgba(0,229,255,.22) 96%, transparent);
    animation: cyLaserSweep 9.5s cubic-bezier(.4,0,.2,1) infinite;
  }
  html.cyber-theme #cyLaserBeam { display: block; }

  html.cyber-theme body::before {
    content: ''; position: fixed; inset: -20%; z-index: -3; pointer-events: none;
    background:
      radial-gradient(46% 38% at 10% 14%, rgba(0,229,255,.20), transparent 70%),
      radial-gradient(40% 34% at 90% 12%, rgba(168,85,247,.24), transparent 70%),
      radial-gradient(46% 38% at 55% 95%, rgba(16,185,129,.15), transparent 70%);
    filter: blur(20px);
    animation: cyAurora 20s ease-in-out infinite alternate;
  }
  html.cyber-theme body::after {
    content: ''; position: fixed; left: -50%; right: -50%; bottom: -12%; height: 48%; z-index: -2; pointer-events: none;
    background-image:
      linear-gradient(rgba(0,229,255,.13) 1px, transparent 1px),
      linear-gradient(90deg, rgba(0,229,255,.13) 1px, transparent 1px);
    background-size: 48px 48px;
    transform: perspective(500px) rotateX(65deg);
    mask-image: linear-gradient(to top, rgba(0,0,0,.9), transparent);
    -webkit-mask-image: linear-gradient(to top, rgba(0,0,0,.9), transparent);
    animation: cyGrid 3.8s linear infinite;
  }

  @keyframes cyAurora { 0%{transform:translate(0,0) scale(1)} 50%{transform:translate(4%,-3%) scale(1.08)} 100%{transform:translate(-3%,2%) scale(1.02)} }
  @keyframes cyGrid { from{background-position:0 0} to{background-position:0 48px} }
  @keyframes cyBorderSpin { from{--cy-angle:0deg} to{--cy-angle:360deg} }
  @keyframes cyLaserSweep { 0%{transform:translateY(0);opacity:0} 8%{opacity:1} 42%{transform:translateY(115vh);opacity:.85} 48%{opacity:0} 100%{transform:translateY(115vh);opacity:0} }
  @keyframes cyPulse { 0%,100%{box-shadow:0 0 0 0 rgba(0,229,255,.12)} 50%{box-shadow:0 0 28px 3px rgba(0,229,255,.32)} }
  @keyframes cyScan { from{transform:translateX(-120%)} to{transform:translateX(120%)} }
  @keyframes cyTape { from{transform:translateX(0)} to{transform:translateX(-50%)} }
  @keyframes cyDot { 0%,100%{opacity:1;transform:scale(1)} 50%{opacity:.35;transform:scale(.75)} }
  @keyframes cyTabIn { from{opacity:0;transform:translateY(10px) scale(.992);filter:blur(3px)} to{opacity:1;transform:translateY(0) scale(1);filter:blur(0)} }
  @keyframes cyBootOut { 0%{opacity:1;transform:scale(1)} 100%{opacity:0;transform:scale(1.04);visibility:hidden} }

  html.cyber-theme .tab-panel { animation: cyTabIn .34s cubic-bezier(.16,1,.3,1); }

  /* === 1-Second Cinematic Quant Boot HUD Overlay === */
  #cyBootOverlay {
    position: fixed; inset: 0; z-index: 9999; display: flex; flex-direction: column;
    justify-content: center; align-items: center; gap: 10px;
    background: radial-gradient(circle at center, rgba(6,16,38,.92), rgba(2,5,16,.97));
    backdrop-filter: blur(12px); color: #67e8f9;
    font: 700 13px/1.6 "JetBrains Mono",Consolas,monospace; letter-spacing: 1px;
    cursor: pointer; transition: opacity .35s ease;
  }
  #cyBootOverlay.done { animation: cyBootOut .42s ease forwards; pointer-events: none; }
  .cy-boot-bar { width: 280px; height: 4px; border-radius: 999px; background: rgba(0,229,255,.16); overflow: hidden; }
  .cy-boot-fill { width: 0%; height: 100%; background: linear-gradient(90deg, #00e5ff, #a855f7, #34d399); box-shadow: 0 0 14px #00e5ff; transition: width .85s cubic-bezier(.22,1,.36,1); }

  /* === Energized Conic-Laser Command Center Hero HUD === */
  #cyCommandHud {
    display: none; position: relative; max-width: 1240px; margin: 12px auto 14px;
    padding: 18px 22px; border-radius: 18px; overflow: hidden;
    background: linear-gradient(135deg, rgba(7,14,34,.90) 0%, rgba(16,11,42,.86) 52%, rgba(5,22,38,.90) 100%);
    border: 1.5px solid transparent;
    background-clip: padding-box;
    backdrop-filter: blur(18px) saturate(165%); -webkit-backdrop-filter: blur(18px) saturate(165%);
    box-shadow: 0 0 46px rgba(0,229,255,.14), 0 18px 44px rgba(0,0,0,.62);
  }
  /* Rotating energized laser border ring */
  #cyCommandHud::before {
    content: ''; position: absolute; inset: -2px; z-index: -1; border-radius: 20px; pointer-events: none;
    background: conic-gradient(from var(--cy-angle), transparent 0deg, #00e5ff 42deg, #a855f7 95deg, transparent 150deg, #34d399 225deg, transparent 285deg);
    animation: cyBorderSpin 5.5s linear infinite;
    opacity: .82;
  }
  #cyCommandHud::after {
    content: ''; position: absolute; inset: 1.5px; z-index: -1; border-radius: 16.5px; pointer-events: none;
    background: linear-gradient(135deg, rgba(6,12,30,.95), rgba(13,10,36,.93), rgba(5,18,34,.95));
  }
  html.cyber-theme #cyCommandHud { display: block; }

  .cy-hud-corner { position: absolute; width: 16px; height: 16px; pointer-events: none; z-index: 2; }
  .cy-hud-corner.tl { top: 7px; left: 7px; border-top: 2px solid #00e5ff; border-left: 2px solid #00e5ff; }
  .cy-hud-corner.tr { top: 7px; right: 7px; border-top: 2px solid #a855f7; border-right: 2px solid #a855f7; }
  .cy-hud-corner.bl { bottom: 7px; left: 7px; border-bottom: 2px solid #34d399; border-left: 2px solid #34d399; }
  .cy-hud-corner.br { bottom: 7px; right: 7px; border-bottom: 2px solid #00e5ff; border-right: 2px solid #00e5ff; }

  .cy-hud-grid { display: grid; grid-template-columns: 118px 1fr 220px; gap: 18px; align-items: center; }
  @media (max-width: 900px) { .cy-hud-grid { grid-template-columns: 1fr; } }

  .cy-globe-wrap { position: relative; width: 116px; height: 116px; display: grid; place-items: center; margin: 0 auto; }
  #cyGlobeCanvas { width: 116px; height: 116px; display: block; filter: drop-shadow(0 0 12px rgba(0,229,255,.35)); }
  .cy-globe-tag {
    position: absolute; bottom: -2px; padding: 1px 7px; border-radius: 999px;
    background: rgba(3,8,22,.9); border: 1px solid rgba(0,229,255,.45);
    font: 900 9.5px/1.3 "JetBrains Mono",Consolas,monospace; letter-spacing: .8px; color: #67e8f9;
  }

  .cy-hud-kicker {
    font: 700 10.5px/1.2 "JetBrains Mono",Consolas,monospace;
    color: #38bdf8; letter-spacing: 1.5px; text-transform: uppercase;
    display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  }
  .cy-hud-nav-row { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; margin-top: 4px; }
  .cy-hud-nav {
    font: 900 32px/1.05 "JetBrains Mono",Consolas,monospace;
    background: linear-gradient(90deg, #ffffff 0%, #67e8f9 55%, #c084fc 100%);
    -webkit-background-clip: text; background-clip: text; color: transparent;
    filter: drop-shadow(0 0 16px rgba(0,229,255,.32));
  }
  #cyScopeCanvas { width: 210px; height: 38px; display: block; border-radius: 8px; background: rgba(2,6,18,.55); border: 1px solid rgba(0,229,255,.18); }

  .cy-hud-metrics { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 9px; }
  .cy-hud-chip {
    padding: 4px 10px; border-radius: 8px; font: 700 11.5px/1.3 "JetBrains Mono",Consolas,monospace;
    background: rgba(12,20,42,.78); border: 1px solid rgba(56,189,248,.26); color: #cbd5e1;
  }
  .cy-hud-chip b { color: #fb7185; }
  .cy-hud-chip.bear b { color: #34d399; text-shadow: 0 0 10px rgba(52,211,153,.5); }
  .cy-hud-chip.ok b { color: #fb7185; text-shadow: 0 0 10px rgba(251,113,133,.5); }

  .cy-clocks {
    display: flex; flex-direction: column; gap: 6px; padding: 11px 13px; border-radius: 12px;
    background: rgba(3,8,22,.78); border: 1px solid rgba(168,85,247,.34);
    box-shadow: 0 0 20px rgba(168,85,247,.12) inset;
    font-family: "JetBrains Mono",Consolas,monospace;
  }
  .cy-clk-row { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; font-size: 10.5px; color: #94a3b8; }
  .cy-clk-val { font-size: 14px; font-weight: 900; color: #f8fafc; letter-spacing: .8px; text-shadow: 0 0 10px rgba(103,232,249,.35); }
  .cy-mkt-pill {
    margin-top: 3px; padding: 4px 8px; border-radius: 999px; font-size: 10px; font-weight: 800;
    text-align: center; letter-spacing: .6px;
  }
  .cy-mkt-pill.open { background: rgba(16,185,129,.22); color: #34d399; border: 1px solid rgba(52,211,153,.5); box-shadow: 0 0 14px rgba(52,211,153,.28); }
  .cy-mkt-pill.closed { background: rgba(56,189,248,.12); color: #7dd3fc; border: 1px solid rgba(56,189,248,.3); }

  /* === Frosted Glass Cards + Holographic Spotlight + 3D Tilt === */
  html.cyber-theme .card, html.cyber-theme .hero, html.cyber-theme .kpi, html.cyber-theme .gcard,
  html.cyber-theme .pulse-card, html.cyber-theme details, html.cyber-theme #runtimeStrip .rt-item {
    background:
      radial-gradient(380px circle at var(--mx, 50%) var(--my, -40%), rgba(0,229,255,.14), transparent 58%),
      linear-gradient(155deg, rgba(13,22,45,.78), rgba(5,10,24,.74)) !important;
    border: 1px solid rgba(0,229,255,.22) !important;
    backdrop-filter: blur(13px) saturate(150%);
    -webkit-backdrop-filter: blur(13px) saturate(150%);
    box-shadow: 0 0 0 1px rgba(168,85,247,.08) inset, 0 12px 32px rgba(0,0,0,.52) !important;
    transition: border-color .22s ease, box-shadow .22s ease, transform .16s ease-out;
  }
  html.cyber-theme .card:hover, html.cyber-theme .kpi:hover, html.cyber-theme .gcard:hover, html.cyber-theme .pulse-card:hover {
    border-color: rgba(0,229,255,.55) !important;
    box-shadow: 0 0 0 1px rgba(0,229,255,.22) inset, 0 0 32px rgba(0,229,255,.18), 0 16px 40px rgba(0,0,0,.6) !important;
  }
  html.cyber-theme .card { position: relative; }
  html.cyber-theme .card::before {
    content: ''; position: absolute; top: 0; left: 12px; right: 12px; height: 1.5px; pointer-events: none;
    background: linear-gradient(90deg, transparent, #00e5ff, #a855f7, transparent);
    opacity: .88;
  }

  /* === Universal Dark-Glass Override for Nested Inline Light Boxes === */
  html.dark-theme [style*="background:#ffffff"],
  html.dark-theme [style*="background: #ffffff"],
  html.dark-theme [style*="background:#fff;"],
  html.dark-theme [style$="background:#fff"],
  html.dark-theme [style*="background: #fff"],
  html.dark-theme [style*="background:#f8fafc"],
  html.dark-theme [style*="background:#f1f5f9"],
  html.dark-theme [style*="background:#f0f9ff"],
  html.dark-theme [style*="background:#eff6ff"],
  html.dark-theme [style*="background:#fff7ed"] {
    background: rgba(10, 18, 38, 0.84) !important;
    border-color: rgba(56, 189, 248, 0.24) !important;
    color: #e2ecff !important;
  }
  html.dark-theme [style*="background:#f0fdf4"],
  html.dark-theme [style*="background:#dcfce7"] {
    background: rgba(16, 185, 129, 0.16) !important;
    border-color: rgba(52, 211, 153, 0.38) !important;
    color: #6ee7b7 !important;
  }
  html.dark-theme [style*="background:#fef2f2"],
  html.dark-theme [style*="background:#fee2e2"] {
    background: rgba(244, 63, 94, 0.16) !important;
    border-color: rgba(251, 113, 133, 0.40) !important;
    color: #fda4af !important;
  }
  html.dark-theme [style*="background:#fffbeb"],
  html.dark-theme [style*="background:#fef3c7"],
  html.dark-theme [style*="background:#ffedd5"] {
    background: rgba(245, 158, 11, 0.16) !important;
    border-color: rgba(251, 191, 36, 0.40) !important;
    color: #fcd34d !important;
  }
  html.dark-theme [style*="background:#e0f2fe"],
  html.dark-theme [style*="background:#dbeafe"] {
    background: rgba(56, 189, 248, 0.18) !important;
    border-color: rgba(56, 189, 248, 0.40) !important;
    color: #7dd3fc !important;
  }

  /* === Root CSS Variable Override for app.css (eliminates ALL var(--card)/var(--soft)/var(--bg-2) white boxes!) === */
  html.dark-theme {
    --bg: #050814;
    --bg-2: rgba(13, 22, 46, 0.88);
    --line: rgba(56, 189, 248, 0.22);
    --card: rgba(11, 19, 38, 0.88);
    --soft: rgba(15, 25, 50, 0.82);
    --border: rgba(56, 189, 248, 0.24);
    --border-2: rgba(56, 189, 248, 0.16);
    --text: #f8fafc;
    --text-2: #dbe7ff;
    --text-3: #cbd5e1;
    --accent: #38bdf8;
    --accent-2: #60a5fa;
    --accent-soft: rgba(56, 189, 248, 0.16);
    --track: rgba(148, 163, 184, 0.22);
    --warn: #fbbf24;
    --warn-soft: rgba(245, 158, 11, 0.16);
    --p5-bg: #050814;
    --p5-card: rgba(11, 19, 38, 0.88);
    --p5-line: rgba(56, 189, 248, 0.24);
    --p5-ink: #f8fafc;
    --p5-muted: #cbd5e1;
  }

  /* === Fix CNN Fear & Greed SVG Ring Black Text + 7 Subindicators + Alpaca Header Gradient === */
  html.dark-theme svg text[fill="#14171d"],
  html.dark-theme svg text[fill="#0f172a"],
  html.dark-theme svg text[fill="#171b24"] {
    fill: #ffffff !important;
  }
  html.dark-theme svg circle[stroke="#eaedf3"] {
    stroke: rgba(148, 163, 184, 0.26) !important;
  }
  html.dark-theme .mi-fg .rl { color: #e2ecff !important; font-weight: 700; }
  html.dark-theme .mi-sub-item {
    background: rgba(13, 22, 46, 0.88) !important;
    border-color: rgba(56, 189, 248, 0.26) !important;
    color: #dbe7ff !important;
  }
  html.dark-theme .mi-sub-item b { color: #ffffff !important; }
  html.dark-theme .mi-sub-item em {
    font-style: normal; padding: 1px 6px; border-radius: 999px; font-weight: 700; margin-left: 3px;
  }
  html.dark-theme .mi-fear-extreme { background: rgba(244,63,94,.24) !important; color: #fda4af !important; border: 1px solid rgba(251,113,133,.45); }
  html.dark-theme .mi-fear { background: rgba(245,158,11,.22) !important; color: #fcd34d !important; border: 1px solid rgba(251,191,36,.45); }
  html.dark-theme .mi-neutral { background: rgba(148,163,184,.22) !important; color: #e2e8f0 !important; border: 1px solid rgba(148,163,184,.4); }
  html.dark-theme .mi-greed { background: rgba(16,185,129,.22) !important; color: #6ee7b7 !important; border: 1px solid rgba(52,211,153,.45); }
  html.dark-theme .mi-greed-extreme { background: rgba(16,185,129,.32) !important; color: #34d399 !important; border: 1px solid rgba(52,211,153,.55); }
  html.dark-theme .mi-bar-track { background: rgba(148, 163, 184, 0.22) !important; }
  html.dark-theme [style*="linear-gradient(90deg,#f8fafc"],
  html.dark-theme [style*="linear-gradient(90deg, #f8fafc"] {
    background: linear-gradient(90deg, rgba(11,22,48,.92), rgba(20,30,62,.88)) !important;
    border-color: rgba(56, 189, 248, 0.28) !important;
    color: #f8fafc !important;
  }
  html.dark-theme [style*="linear-gradient(90deg,#fef2f2"] {
    background: linear-gradient(90deg, rgba(69,10,10,.78), rgba(127,29,29,.65)) !important;
    border-color: rgba(251, 113, 133, 0.45) !important;
    color: #fecdd3 !important;
  }
  /* Crisp CN-convention sentiment badges in dark/cyber mode: Bull = Red, Bear = Green */
  html.dark-theme .sent-badge.s-bull { color: #fb7185 !important; background: rgba(244,63,94,.20) !important; border-color: rgba(251,113,133,.48) !important; }
  html.dark-theme .sent-badge.s-bear { color: #34d399 !important; background: rgba(16,185,129,.20) !important; border-color: rgba(52,211,153,.48) !important; }
  html.dark-theme .sent-badge.s-neutral { color: #cbd5e1 !important; background: rgba(148,163,184,.18) !important; border-color: rgba(148,163,184,.38) !important; }
  html.dark-theme .news-item.sent-bull, html.dark-theme .macro-spk.sent-bull { border-left-color: #fb7185 !important; }
  html.dark-theme .news-item.sent-bear, html.dark-theme .macro-spk.sent-bear { border-left-color: #34d399 !important; }
  html.dark-theme .news-h { color: #f1f5f9 !important; }
  html.dark-theme .news-h:hover { color: #67e8f9 !important; }
  html.dark-theme .news-t, html.dark-theme .news-src { color: #cbd5e1 !important; }
  /* News sector impact pills & AI Sector/Options Deep Research box in light + dark (CN Red-Up / Green-Down) */
  .news-sec-pill { display: inline-flex; align-items: center; gap: 3px; padding: 1px 7px; border-radius: 999px; font-size: 10.5px; font-weight: 700; white-space: nowrap; }
  .news-sec-pill.nsp-bull { background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; }
  .news-sec-pill.nsp-bear { background: #dcfce7; color: #166534; border: 1px solid #86efac; }
  html.dark-theme .news-sec-pill.nsp-bull { background: rgba(244,63,94,.24) !important; color: #fda4af !important; border-color: rgba(251,113,133,.48) !important; }
  html.dark-theme .news-sec-pill.nsp-bear { background: rgba(16,185,129,.22) !important; color: #6ee7b7 !important; border-color: rgba(52,211,153,.48) !important; }
  html.dark-theme .news-sec-bar,
  html.dark-theme #aiSectorResearchBox,
  html.dark-theme #aiSectorResearchBox .ai-sec-card {
    background: rgba(11, 19, 38, 0.90) !important;
    border-color: rgba(56, 189, 248, 0.28) !important;
    color: #e2ecff !important;
  }
  html.dark-theme #aiSectorResearchBox .ai-opt-pulse {
    background: rgba(14, 34, 70, 0.92) !important;
    border-color: rgba(56, 189, 248, 0.42) !important;
    color: #e0f2fe !important;
  }
  html.dark-theme #aiSectorResearchBox [style*="background:#ffffff"] {
    background: rgba(15, 25, 50, 0.90) !important;
    color: #f1f5f9 !important;
  }
  html.dark-theme #aiSectorResearchBox [style*="color:#0f172a"],
  html.dark-theme .news-sec-bar strong { color: #f8fafc !important; }
  html.dark-theme #aiSectorResearchBox [style*="color:#166534"] { color: #6ee7b7 !important; }
  html.dark-theme #aiSectorResearchBox [style*="color:#991b1b"] { color: #fda4af !important; }
  html.dark-theme #aiSectorResearchBox [style*="color:#0369a1"] { color: #7dd3fc !important; }
  html.dark-theme #aiSectorResearchBox [style*="color:#4338ca"] { color: #c4b5fd !important; }
  html.dark-theme #aiSectorResearchBox [style*="color:#475569"],
  html.dark-theme #aiSectorResearchBox [style*="color:#64748b"] { color: #cbd5e1 !important; }

  /* === Phase 5-9 Performance.html & AI-PM Cards High-Contrast Cyber Dark Polish === */
  html.dark-theme #whatIfStressCard,
  html.dark-theme #weeklyReportCard,
  html.dark-theme #macroEulerArenaCard,
  html.dark-theme #aiShadowPmCard,
  html.dark-theme #chaosDrillCard,
  html.dark-theme #dualEquityCard {
    background: rgba(11, 19, 38, 0.90) !important;
    border-color: rgba(56, 189, 248, 0.28) !important;
    color: #f1f5f9 !important;
  }
  html.dark-theme #whatIfStressCard .kpi,
  html.dark-theme #weeklyReportCard .kpi,
  html.dark-theme #macroEulerArenaCard .kpi,
  html.dark-theme #aiShadowPmCard .kpi {
    background: rgba(15, 25, 50, 0.88) !important;
    border-color: rgba(56, 189, 248, 0.24) !important;
    color: #f8fafc !important;
  }
  html.dark-theme #whatIfStressCard input[type="range"] {
    accent-color: #38bdf8;
  }
  html.dark-theme #weeklyReportWrap [style*="color:#0f172a"],
  html.dark-theme #aiShadowPmWrap [style*="color:#0f172a"],
  html.dark-theme #chaosDrillWrap [style*="color:#0f172a"],
  html.dark-theme #whatIfStressCard [style*="color:#0f172a"] {
    color: #f8fafc !important;
  }
  html.dark-theme #weeklyReportWrap [style*="color:#475569"],
  html.dark-theme #aiShadowPmWrap [style*="color:#475569"],
  html.dark-theme #chaosDrillWrap [style*="color:#475569"],
  html.dark-theme #whatIfTriggers {
    color: #cbd5e1 !important;
  }
  html.dark-theme #momExportCsvBtn {
    background: rgba(15, 25, 50, 0.90) !important;
    border-color: rgba(56, 189, 248, 0.38) !important;
    color: #e0f2fe !important;
  }
  /* === Strategy Lab (strategy_lab.html) High-Contrast Cyber Dark Polish === */
  html.dark-theme .hero,
  html.dark-theme .w .card,
  html.dark-theme .w .kpi {
    background: rgba(11, 19, 38, 0.90) !important;
    border-color: rgba(56, 189, 248, 0.26) !important;
    color: #f1f5f9 !important;
  }
  html.dark-theme .w .back,
  html.dark-theme .w .ctrl-btn,
  html.dark-theme .w .pill {
    background: rgba(15, 25, 50, 0.88) !important;
    border-color: rgba(56, 189, 248, 0.30) !important;
    color: #e2ecff !important;
  }
  html.dark-theme .w .pill.on,
  html.dark-theme .w .ctrl-btn.on {
    background: rgba(56, 189, 248, 0.24) !important;
    border-color: #38bdf8 !important;
    color: #ffffff !important;
  }
  html.dark-theme .w table,
  html.dark-theme .w td {
    background: transparent !important;
    color: #e2e8f0 !important;
    border-color: rgba(56, 189, 248, 0.16) !important;
  }
  html.dark-theme .w th {
    background: rgba(15, 25, 50, 0.92) !important;
    color: #93c5fd !important;
    border-color: rgba(56, 189, 248, 0.24) !important;
  }
  html.dark-theme .w tr.active td {
    background: rgba(56, 189, 248, 0.14) !important;
    color: #ffffff !important;
  }
  html.dark-theme .w tbody tr:hover td {
    background: rgba(56, 189, 248, 0.10) !important;
  }
  html.dark-theme .w .badge.active { background: rgba(16,185,129,.24) !important; color: #6ee7b7 !important; }
  html.dark-theme .w .badge.challenger { background: rgba(245,158,11,.22) !important; color: #fcd34d !important; }
  html.dark-theme .w .badge.baseline,
  html.dark-theme .w .badge.archived { background: rgba(148,163,184,.22) !important; color: #cbd5e1 !important; }
  html.dark-theme .w .badge.margin { background: rgba(249,115,22,.22) !important; color: #fdba74 !important; border-color: rgba(251,146,60,.45) !important; }
  html.dark-theme .w .hist-select {
    background: rgba(10, 18, 38, 0.94) !important;
    border-color: rgba(56, 189, 248, 0.40) !important;
    color: #e2ecff !important;
  }
  html.dark-theme .w .attr-box {
    background: rgba(11, 19, 38, 0.92) !important;
    border-color: rgba(56, 189, 248, 0.28) !important;
  }
  html.dark-theme .w .attr-box h3 {
    background: rgba(15, 25, 50, 0.94) !important;
    border-bottom-color: rgba(56, 189, 248, 0.24) !important;
    color: #f8fafc !important;
  }
  html.dark-theme .w .hm-hi { background: rgba(244,63,94,.36) !important; color: #fecdd3 !important; }
  html.dark-theme .w .hm-pos { background: rgba(244,63,94,.20) !important; color: #fda4af !important; }
  html.dark-theme .w .hm-flat { background: rgba(148,163,184,.10) !important; color: #cbd5e1 !important; }
  html.dark-theme .w .hm-neg { background: rgba(16,185,129,.18) !important; color: #a7f3d0 !important; }
  html.dark-theme .w .hm-lo { background: rgba(16,185,129,.34) !important; color: #6ee7b7 !important; }
  html.dark-theme #histDetailCard [style*="color:#15803d"],
  html.dark-theme #histMatrixCard [style*="color:#15803d"],
  html.dark-theme .w td[style*="color:#15803d"],
  html.dark-theme .w tr.active td[style*="color:#15803d"] { color: #34d399 !important; }
  html.dark-theme #histDetailCard [style*="color:#b91c1c"],
  html.dark-theme #histMatrixCard [style*="color:#b91c1c"],
  html.dark-theme .w td[style*="color:#b91c1c"],
  html.dark-theme .w tr.active td[style*="color:#b91c1c"] { color: #fb7185 !important; }

  /* === AI Control Tower (ai_desk.html) High-Contrast Cyber Dark Polish === */
  html.dark-theme #aiDeskMain .card,
  html.dark-theme #aiDeskMain .kpi,
  html.dark-theme #aiDeskMain .memo-box {
    background: rgba(11, 19, 38, 0.90) !important;
    border-color: rgba(56, 189, 248, 0.28) !important;
    color: #f1f5f9 !important;
  }
  html.dark-theme #aiDeskMain .card-h {
    border-bottom-color: rgba(56, 189, 248, 0.22) !important;
  }
  html.dark-theme #aiDeskMain .memo-box ul { color: #cbd5e1 !important; }
  html.dark-theme #aiDeskMain .cio-box {
    background: rgba(14, 30, 62, 0.90) !important;
    border-color: rgba(56, 189, 248, 0.42) !important;
    color: #e2ecff !important;
  }
  html.dark-theme #aiDeskMain .halt-banner.ok {
    background: rgba(6, 78, 59, 0.36) !important;
    border-color: rgba(52, 211, 153, 0.48) !important;
    color: #a7f3d0 !important;
  }
  html.dark-theme #aiDeskMain .halt-banner.halted {
    background: rgba(127, 29, 29, 0.48) !important;
    border-color: rgba(251, 113, 133, 0.55) !important;
    color: #fecdd3 !important;
  }
  html.dark-theme #aiDeskMain .code-pill {
    background: rgba(15, 23, 42, 0.92) !important;
    border-color: rgba(56, 189, 248, 0.34) !important;
    color: #7dd3fc !important;
  }
  html.dark-theme #aiDeskMain .prompt-pre {
    background: rgba(5, 11, 24, 0.96) !important;
    border-color: rgba(56, 189, 248, 0.38) !important;
    color: #e0f2fe !important;
  }
  html.dark-theme #aiDeskMain .btn {
    background: rgba(15, 25, 50, 0.90) !important;
    border-color: rgba(56, 189, 248, 0.34) !important;
    color: #e2ecff !important;
  }
  html.dark-theme #aiDeskMain .btn.cyber-cta {
    background: linear-gradient(135deg, #0284c7, #2563eb) !important;
    border-color: #38bdf8 !important;
    color: #ffffff !important;
  }
  html.dark-theme #aiDeskMain .badge.ok { background: rgba(16,185,129,.22) !important; color: #6ee7b7 !important; border-color: rgba(52,211,153,.45) !important; }
  html.dark-theme #aiDeskMain .badge.warn { background: rgba(245,158,11,.22) !important; color: #fcd34d !important; border-color: rgba(251,191,36,.45) !important; }
  html.dark-theme #aiDeskMain .badge.danger { background: rgba(244,63,94,.24) !important; color: #fda4af !important; border-color: rgba(251,113,133,.48) !important; }
  html.dark-theme #aiDeskMain .badge.info { background: rgba(56,189,248,.22) !important; color: #7dd3fc !important; border-color: rgba(56,189,248,.45) !important; }
  html.dark-theme #aiDeskMain .badge.neutral { background: rgba(148,163,184,.22) !important; color: #e2e8f0 !important; border-color: rgba(148,163,184,.4) !important; }
  html.dark-theme #aiDeskMain table,
  html.dark-theme #aiDeskMain td {
    background: transparent !important;
    color: #e2e8f0 !important;
    border-color: rgba(56, 189, 248, 0.16) !important;
  }
  html.dark-theme #aiDeskMain th {
    background: rgba(15, 25, 50, 0.92) !important;
    color: #93c5fd !important;
    border-color: rgba(56, 189, 248, 0.24) !important;
  }
  html.dark-theme #aiDeskMain .bar-track { background: rgba(148, 163, 184, 0.24) !important; }
  html.dark-theme #aiDeskMain textarea,
  html.dark-theme #aiDeskMain select {
    background: rgba(5, 11, 24, 0.94) !important;
    border-color: rgba(56, 189, 248, 0.36) !important;
    color: #e2ecff !important;
  }

  /* === Override ALL ui_polish.css P7/P8 White-Box Components (Risk Budget, KPIs, Lights, Strategy Box) === */
  html.dark-theme #momStrategySec,
  html.dark-theme .mom-kpi,
  html.dark-theme .mom-box,
  html.dark-theme .mom-risk-box,
  html.dark-theme .mom-risk-item,
  html.dark-theme .mom-meta-strip,
  html.dark-theme .mom-light,
  html.dark-theme .chart-wrap,
  html.dark-theme .gm-cell.hero,
  html.dark-theme .note,
  html.dark-theme .tag,
  html.dark-theme .chip,
  html.dark-theme .btn-back,
  html.dark-theme .sentiment-pills button,
  html.dark-theme .macro-econ,
  html.dark-theme .mf-row,
  html.dark-theme .news-ticker,
  html.dark-theme .ai-obs,
  html.dark-theme .ai-block,
  html.dark-theme .ind {
    background: rgba(10, 18, 38, 0.86) !important;
    border-color: rgba(56, 189, 248, 0.24) !important;
    color: #e2ecff !important;
  }
  html.dark-theme .mom-light.ok { background: linear-gradient(135deg, rgba(10,24,42,.9), rgba(16,185,129,.20)) !important; border-left: 4px solid #10b981 !important; }
  html.dark-theme .mom-light.warn { background: linear-gradient(135deg, rgba(18,22,42,.9), rgba(245,158,11,.20)) !important; border-left: 4px solid #f59e0b !important; }
  html.dark-theme .mom-light.alert { background: linear-gradient(135deg, rgba(10,22,44,.9), rgba(56,189,248,.22)) !important; border-left: 4px solid #38bdf8 !important; }
  html.dark-theme .mom-light.danger { background: linear-gradient(135deg, rgba(24,14,34,.9), rgba(244,63,94,.22)) !important; border-left: 4px solid #fb7185 !important; }
  html.dark-theme .mom-banner {
    background: rgba(37, 99, 235, 0.20) !important;
    border-color: rgba(56, 189, 248, 0.40) !important;
    color: #bae6fd !important;
  }
  html.dark-theme #momStrategyStatus {
    background: rgba(56, 189, 248, 0.18) !important;
    border-color: rgba(56, 189, 248, 0.45) !important;
    color: #7dd3fc !important;
  }
  html.dark-theme .mom-alloc-bar,
  html.dark-theme .mom-risk-bar,
  html.dark-theme .mom-wbar-t { background: rgba(148, 163, 184, 0.24) !important; }
  html.dark-theme .mom-kpi .mk-val,
  html.dark-theme .mom-box-h strong,
  html.dark-theme .mom-risk-box strong,
  html.dark-theme .mom-risk-item strong,
  html.dark-theme .ml-val,
  html.dark-theme .mom-meta-strip span b,
  html.dark-theme .lab-chip strong,
  html.dark-theme .tag b { color: #ffffff !important; }
  html.dark-theme .mom-kpi .mk-lbl,
  html.dark-theme .mom-kpi .mk-sub,
  html.dark-theme .ml-top,
  html.dark-theme .ml-sub,
  html.dark-theme .mom-alloc-legend,
  html.dark-theme .mom-meta-strip,
  html.dark-theme .sec-sub,
  html.dark-theme .muted,
  html.dark-theme .brand-sub,
  html.dark-theme .small,
  html.dark-theme .kpi .k,
  html.dark-theme .kpi .k-lbl,
  html.dark-theme .kpi .k-sub { color: #cbd5e1 !important; }
  html.dark-theme .rt-name {
    background: rgba(56, 189, 248, 0.18) !important;
    border-color: rgba(56, 189, 248, 0.42) !important;
    color: #7dd3fc !important;
  }
  html.dark-theme .rt-status.rt-success { background: rgba(16,185,129,.22) !important; color: #34d399 !important; border-color: rgba(52,211,153,.45) !important; }
  html.dark-theme .rt-status.rt-failed { background: rgba(244,63,94,.24) !important; color: #fb7185 !important; border-color: rgba(251,113,133,.5) !important; }
  html.dark-theme .rt-status.rt-running, html.dark-theme .rt-status.rt-queued { background: rgba(245,158,11,.22) !important; color: #fbbf24 !important; border-color: rgba(251,191,36,.45) !important; }
  html.dark-theme .rt-status.rt-skipped, html.dark-theme .rt-status.rt-nodata { background: rgba(148,163,184,.18) !important; color: #cbd5e1 !important; border-color: rgba(148,163,184,.35) !important; }

  /* === Universal High-Contrast Ink Override (Crisp White & Bright Silver, Zero Pale/Dim Text!) === */
  html.dark-theme [style*="color:#0f172a"], html.dark-theme [style*="color: #0f172a"],
  html.dark-theme [style*="color:#171b24"], html.dark-theme [style*="color:#1e293b"] { color: #ffffff !important; }
  html.dark-theme [style*="color:#334155"], html.dark-theme [style*="color: #334155"],
  html.dark-theme [style*="color:#475569"] { color: #e2e8f0 !important; }
  html.dark-theme [style*="color:#64748b"] { color: #cbd5e1 !important; }
  html.dark-theme [style*="color:#166534"], html.dark-theme [style*="color:#15803d"],
  html.dark-theme [style*="color:#14532d"] { color: #34d399 !important; }
  html.dark-theme [style*="color:#b91c1c"], html.dark-theme [style*="color:#991b1b"],
  html.dark-theme [style*="color:#7f1d1d"] { color: #fb7185 !important; }
  html.dark-theme [style*="color:#92400e"], html.dark-theme [style*="color:#9a3412"],
  html.dark-theme [style*="color:#b45309"] { color: #fbbf24 !important; }
  html.dark-theme [style*="color:#1e40af"], html.dark-theme [style*="color:#1d4ed8"],
  html.dark-theme [style*="color:#0369a1"], html.dark-theme [style*="color:#075985"],
  html.dark-theme [style*="color:#1e3a8a"] { color: #38bdf8 !important; }
  html.dark-theme #sectorRotBody [style*="color:#ffffff"],
  html.dark-theme [style*="background:#0f172a"], html.dark-theme [style*="background:#2563eb"] { color: #ffffff !important; }
  html.dark-theme #sectorRotBody [style*="background:#15803d"] { background: #15803d !important; color: #ffffff !important; }
  html.dark-theme #sectorRotBody [style*="background:#16a34a"] { background: #16a34a !important; color: #ffffff !important; }
  html.dark-theme #sectorRotBody [style*="background:#22c55e"] { background: #22c55e !important; color: #ffffff !important; }
  html.dark-theme #sectorRotBody [style*="background:#991b1b"] { background: #991b1b !important; color: #ffffff !important; }
  html.dark-theme #sectorRotBody [style*="background:#dc2626"] { background: #dc2626 !important; color: #ffffff !important; }
  html.dark-theme #sectorRotBody [style*="background:#ef4444"] { background: #ef4444 !important; color: #ffffff !important; }

  html.cyber-theme h1, html.cyber-theme h2 {
    background: none !important;
    -webkit-background-clip: initial !important;
    background-clip: initial !important;
    -webkit-text-fill-color: initial !important;
    color: #e0f7ff !important;
    text-shadow: 0 0 14px rgba(56, 189, 248, 0.38);
    letter-spacing: .3px;
  }
  html.cyber-theme #tabbar {
    background: rgba(3, 6, 18, .86) !important;
    border-bottom: 1px solid rgba(0,229,255,.32) !important;
    backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
    box-shadow: 0 8px 34px rgba(0,0,0,.65);
  }
  html.cyber-theme #tabbar button[data-tab] {
    border-color: rgba(0,229,255,.26) !important; color: #cbd5e1 !important; transition: all .2s ease;
  }
  html.cyber-theme #tabbar button[data-tab]:hover {
    border-color: rgba(0,229,255,.78) !important; box-shadow: 0 0 18px rgba(0,229,255,.42); color: #ffffff !important; transform: translateY(-1px);
  }
  html.cyber-theme #tabbar button[data-tab][style*="#2563eb"],
  html.cyber-theme #tabbar button[data-tab][style*="rgb(37, 99, 235)"] {
    background: linear-gradient(90deg, #0891b2, #7c3aed) !important;
    border-color: transparent !important; color: #ffffff !important;
    box-shadow: 0 0 22px rgba(0,229,255,.52), 0 0 36px rgba(168,85,247,.34) !important;
  }
  html.cyber-theme #dailyActionBrief {
    border-left: 4px solid #00e5ff !important;
    animation: cyPulse 4.5s ease-in-out infinite;
    overflow: hidden;
  }
  html.cyber-theme #dailyActionBrief::after {
    content: ''; position: absolute; inset: 0; pointer-events: none;
    background: linear-gradient(90deg, transparent, rgba(0,229,255,.10), transparent);
    animation: cyScan 4.8s linear infinite;
  }
  html.cyber-theme table { background: transparent !important; }
  html.cyber-theme th { background: rgba(0,229,255,.09) !important; color: #7dd3fc !important; border-color: rgba(0,229,255,.18) !important; }
  html.cyber-theme td { border-color: rgba(148,163,184,.12) !important; }
  html.cyber-theme tbody tr:hover td { background: rgba(0,229,255,.09) !important; }
  html.cyber-theme .kpi .v, html.cyber-theme .kpi .k-val, html.cyber-theme .pc-v, html.cyber-theme .gc-v {
    font-family: "JetBrains Mono","SFMono-Regular",Consolas,monospace;
    text-shadow: 0 0 14px rgba(103,232,249,.35);
  }
  html.cyber-theme .lab-chip { background: rgba(15,23,42,.86) !important; border-color: rgba(0,229,255,.28) !important; color: #e2ecff !important; }
  html.cyber-theme .lab-chip.win { background: linear-gradient(135deg, rgba(8,145,178,.36), rgba(124,58,237,.32)) !important; border-color: rgba(0,229,255,.72) !important; }
  html.cyber-theme .mom-pill.bull { background: rgba(16,185,129,.22) !important; color: #34d399 !important; border: 1px solid rgba(52,211,153,.45); }
  html.cyber-theme .mom-pill.bear { background: rgba(244,63,94,.22) !important; color: #fb7185 !important; border: 1px solid rgba(251,113,133,.45); }
  html.cyber-theme .news-item, html.cyber-theme .macro-spk { background: rgba(11, 20, 40, .72) !important; border-color: rgba(56, 189, 248, .20) !important; }
  html.cyber-theme ::-webkit-scrollbar { width: 9px; height: 9px; }
  html.cyber-theme ::-webkit-scrollbar-thumb { background: linear-gradient(#0891b2,#7c3aed); border-radius: 9px; }
  html.cyber-theme ::-webkit-scrollbar-track { background: #030611; }
  html.cyber-theme ::selection { background: rgba(0,229,255,.35); color: #fff; }

  /* === Live Neon Ticker Tape === */
  #cyTape {
    position: relative; overflow: hidden; white-space: nowrap; height: 29px; line-height: 29px;
    font: 600 11.5px/29px "JetBrains Mono",Consolas,monospace;
    border-bottom: 1px solid rgba(0,229,255,.25);
    background: linear-gradient(90deg, rgba(2,5,16,.98), rgba(10,18,44,.94), rgba(2,5,16,.98));
    display: none;
  }
  html.cyber-theme #cyTape { display: block; }
  #cyTape .cy-live {
    position: absolute; left: 0; top: 0; bottom: 0; z-index: 3;
    padding: 0 12px 0 10px; background: linear-gradient(90deg, #020510 76%, transparent);
    color: #34d399; font-size: 10.5px; font-weight: 800; letter-spacing: .7px;
    display: inline-flex; align-items: center; gap: 5px;
  }
  #cyTape .cy-live-dot { width: 6px; height: 6px; border-radius: 50%; background: #34d399; box-shadow: 0 0 10px #34d399; animation: cyDot 1.4s ease-in-out infinite; }
  #cyTape .cy-track { display: inline-flex; align-items: center; width: max-content; will-change: transform; padding-left: 88px; }
  #cyTape .cy-i { margin: 0 16px; color: #94a3b8; }
  #cyTape .cy-i b { color: #f1f5f9; margin-right: 5px; }
  #cyTape .up { color: #fb7185; text-shadow: 0 0 9px rgba(251,113,133,.52); }
  #cyTape .dn { color: #34d399; text-shadow: 0 0 9px rgba(52,211,153,.52); }
  #cyTape .cy-tag { color: #38bdf8; text-shadow: 0 0 9px rgba(56,189,248,.52); }

  /* === Mobile 390px Portrait Optimization (smooth 60fps, clean single-row swipeable nav) === */
  @media (max-width: 640px) {
    html.cyber-theme #tabbar {
      flex-wrap: nowrap !important; overflow-x: auto !important; -webkit-overflow-scrolling: touch;
      scrollbar-width: none; padding: 6px 8px !important; gap: 5px !important;
    }
    html.cyber-theme #tabbar::-webkit-scrollbar { display: none; }
    html.cyber-theme #tabbar button[data-tab],
    #sysDockBtn, #themeToggleBtn, #cyberToggleBtn {
      padding: 5px 9px !important; font-size: 11.5px !important; flex: 0 0 auto;
    }
    #cyCommandHud { padding: 12px 13px !important; margin: 8px 6px 10px !important; border-radius: 14px !important; }
    .cy-hud-grid { gap: 10px !important; }
    .cy-globe-wrap, #cyGlobeCanvas { width: 78px !important; height: 78px !important; }
    .cy-hud-nav { font-size: 23px !important; }
    #cyScopeCanvas { display: none !important; }
    .cy-clocks { flex-direction: row !important; flex-wrap: wrap; align-items: center; justify-content: space-between; padding: 8px 10px !important; min-width: 0 !important; }
    .cy-clk-row { gap: 5px; font-size: 10px; }
    .cy-clk-val { font-size: 12px !important; }
    .cy-mkt-pill { flex: 1 1 100%; margin-top: 4px; }
    .cy-hud-chip { font-size: 10.5px; padding: 3px 7px; }
  }

  /* === Cyber Toggle Pill === */
  #cyberToggleBtn, html:not(.cyber-theme) #cyberToggleBtn {
    display: inline-flex; align-items: center; gap: 3px; padding: 4px 8px; border-radius: 999px;
    border: 1px solid rgba(0,229,255,.55) !important; background: #0f172a !important; color: #67e8f9 !important;
    -webkit-text-fill-color: #67e8f9 !important;
    font-size: 11px; font-weight: 800; cursor: pointer; white-space: nowrap; margin-left: 6px;
    box-shadow: 0 2px 10px rgba(15,23,42,.22); transition: transform .15s ease, box-shadow .15s ease !important;
  }
  html.cyber-theme select, html.cyber-theme input[type="number"], html.cyber-theme input[type="text"], html.cyber-theme textarea {
    background: #0b1426 !important; color: #e2f1ff !important; border-color: rgba(0,229,255,.35) !important;
  }
  html.cyber-theme #cyberToggleBtn { background: linear-gradient(90deg, #0891b2, #7c3aed) !important; color: #ffffff !important; -webkit-text-fill-color: #ffffff !important; border-color: transparent !important; box-shadow: 0 0 18px rgba(0,229,255,.48) !important; }`;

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
  // 1. Snappy 0.9s Cinematic Boot Lock-On Overlay (once per browser tab session)
  // =========================================================================
  function runBootOverlay() {
    if (reduce || !isOn() || !document.getElementById('tabbar')) return;
    try {
      if (sessionStorage.getItem('cy_booted_v4') === '1') return;
      sessionStorage.setItem('cy_booted_v4', '1');
    } catch (e) {}
    const ov = document.createElement('div');
    ov.id = 'cyBootOverlay';
    ov.innerHTML =
      '<div style="font-size:11px;color:#a855f7;letter-spacing:3px">QUANT COMMAND OS // v4.0</div>'
      + '<div id="cyBootLine" style="font-size:14px;color:#e0f7ff">INITIALIZING X16_THERM NEURAL TELEMETRY…</div>'
      + '<div class="cy-boot-bar"><div class="cy-boot-fill" id="cyBootFill"></div></div>'
      + '<div style="font-size:10px;color:#64748b">CLICK ANYWHERE TO SKIP</div>';
    document.body.appendChild(ov);
    const dismiss = () => {
      ov.classList.add('done');
      setTimeout(() => { if (ov.parentNode) ov.parentNode.removeChild(ov); }, 450);
    };
    ov.onclick = dismiss;
    setTimeout(() => { const f = document.getElementById('cyBootFill'); if (f) f.style.width = '58%'; }, 40);
    setTimeout(() => {
      const l = document.getElementById('cyBootLine'); if (l) l.textContent = 'ALPACA PAPER LINKED · 503 S&P FEED LOCKED [OK]';
      const f = document.getElementById('cyBootFill'); if (f) f.style.width = '100%';
    }, 360);
    setTimeout(dismiss, 920);
  }

  // =========================================================================
  // 2. Fullscreen 60fps Canvas: Neural Web + Matrix Telemetry Rain + Click Shockwaves
  // =========================================================================
  function mountConstellationCanvas() {
    if (reduce || document.getElementById('cyCanvas')) return;
    const cv = document.createElement('canvas');
    cv.id = 'cyCanvas';
    document.body.insertBefore(cv, document.body.firstChild);

    if (!document.getElementById('cyLaserBeam')) {
      const lb = document.createElement('div');
      lb.id = 'cyLaserBeam';
      document.body.appendChild(lb);
    }

    const ctx = cv.getContext('2d');
    if (!ctx) return;

    let W = 0, H = 0, nodes = [], drops = [], ripples = [];
    const tokens = ['SPY', 'X16', 'VIX', 'UUP', 'SHY', 'AR78', 'HY3.8', '0xA9', '0x4F', 'α+17%', 'SR1.2', 'T+1', 'NYSE', 'FOMC'];
    const mouse = { x: -9999, y: -9999 };

    function resize() {
      W = cv.width = window.innerWidth;
      H = cv.height = window.innerHeight;
      const targetN = W < 640 ? 20 : Math.min(64, Math.max(28, Math.floor((W * H) / 25000)));
      if (nodes.length !== targetN) {
        nodes = Array.from({ length: targetN }, () => ({
          x: Math.random() * W, y: Math.random() * H,
          vx: (Math.random() - 0.5) * 0.45, vy: (Math.random() - 0.5) * 0.45,
          r: 1.2 + Math.random() * 1.8,
          hue: Math.random() > 0.35 ? '0,229,255' : '168,85,247',
        }));
      }
      // Subtle flank data rain columns (desktop only; skipped on <760px phones for crisp readability & battery)
      const colCount = W < 760 ? 0 : Math.min(18, Math.max(8, Math.floor(W / 95)));
      drops = Array.from({ length: colCount }, (_, i) => ({
        x: (i < colCount / 2 ? (14 + i * 38) : (W - 22 - (i - Math.floor(colCount / 2)) * 38)),
        y: Math.random() * H,
        vy: 0.45 + Math.random() * 0.75,
        tok: tokens[Math.floor(Math.random() * tokens.length)],
        tick: Math.floor(Math.random() * 80),
      }));
    }
    resize();
    window.addEventListener('resize', resize, { passive: true });
    window.addEventListener('mousemove', e => { mouse.x = e.clientX; mouse.y = e.clientY; }, { passive: true });
    window.addEventListener('mouseleave', () => { mouse.x = -9999; mouse.y = -9999; }, { passive: true });
    window.addEventListener('click', e => {
      if (!isOn()) return;
      ripples.push({ x: e.clientX, y: e.clientY, r: 4, maxR: 135, alpha: 0.75 });
    }, { passive: true });

    function tick() {
      requestAnimationFrame(tick);
      if (!isOn() || document.hidden) return;
      ctx.clearRect(0, 0, W, H);

      // A) Subtle flank Matrix quant telemetry rain
      ctx.font = '600 10px "JetBrains Mono",Consolas,monospace';
      for (let i = 0; i < drops.length; i++) {
        const dr = drops[i];
        dr.y += dr.vy;
        dr.tick++;
        if (dr.tick % 95 === 0) dr.tok = tokens[Math.floor(Math.random() * tokens.length)];
        if (dr.y > H + 20) { dr.y = -16; dr.tok = tokens[Math.floor(Math.random() * tokens.length)]; }
        ctx.fillStyle = 'rgba(0,229,255,0.12)';
        ctx.fillText(dr.tok, dr.x, dr.y);
      }

      // B) Neural constellation nodes & cursor filaments
      for (let i = 0; i < nodes.length; i++) {
        const a = nodes[i];
        a.x += a.vx; a.y += a.vy;
        if (a.x < 0 || a.x > W) a.vx *= -1;
        if (a.y < 0 || a.y > H) a.vy *= -1;

        ctx.beginPath();
        ctx.arc(a.x, a.y, a.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${a.hue},0.82)`;
        ctx.fill();

        for (let j = i + 1; j < nodes.length; j++) {
          const b = nodes[j];
          const dx = a.x - b.x, dy = a.y - b.y;
          const d2 = dx * dx + dy * dy;
          if (d2 < 18500) {
            const al = (1 - Math.sqrt(d2) / 136) * 0.26;
            ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y);
            ctx.strokeStyle = `rgba(0,229,255,${al.toFixed(3)})`;
            ctx.lineWidth = 0.85; ctx.stroke();
          }
        }
        const mx = a.x - mouse.x, my = a.y - mouse.y;
        const md2 = mx * mx + my * my;
        if (md2 < 34000) {
          const al = (1 - Math.sqrt(md2) / 184) * 0.56;
          ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(mouse.x, mouse.y);
          ctx.strokeStyle = `rgba(168,85,247,${al.toFixed(3)})`;
          ctx.lineWidth = 1.15; ctx.stroke();
        }
      }

      // C) Interactive holographic click shockwave ripples
      for (let i = ripples.length - 1; i >= 0; i--) {
        const rp = ripples[i];
        rp.r += 4.2;
        rp.alpha *= 0.93;
        if (rp.r >= rp.maxR || rp.alpha < 0.02) { ripples.splice(i, 1); continue; }
        ctx.beginPath();
        ctx.arc(rp.x, rp.y, rp.r, 0, Math.PI * 2);
        ctx.strokeStyle = `rgba(0,229,255,${rp.alpha.toFixed(3)})`;
        ctx.lineWidth = 1.6;
        ctx.stroke();
      }
    }
    tick();
  }

  // =========================================================================
  // 3. 3D Holographic Rotating Wireframe Financial Globe + Capital-Flow Arcs
  // =========================================================================
  function startHolographicGlobe(canvas) {
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const S = 116;
    canvas.width = S * dpr; canvas.height = S * dpr;
    ctx.scale(dpr, dpr);
    const cx = S / 2, cy = S / 2, R = 44;

    // Major Global Financial Hubs (lat, lon in radians)
    const hubs = [
      { lat: 0.71, lon: -1.29, col: '#00e5ff' }, // New York
      { lat: 0.90, lon: -0.00, col: '#a855f7' }, // London
      { lat: 0.87, lon: 0.15, col: '#38bdf8' },  // Frankfurt
      { lat: 0.55, lon: 2.12, col: '#34d399' },  // Shanghai
      { lat: 0.62, lon: 2.44, col: '#fbbf24' },  // Tokyo
      { lat: 0.02, lon: 1.81, col: '#34d399' },  // Singapore
    ];
    let rot = 0;

    function proj(lat, lon, rMult) {
      const rr = R * (rMult || 1);
      const l = lon + rot;
      const x = rr * Math.cos(lat) * Math.sin(l);
      const y = -rr * Math.sin(lat);
      const z = rr * Math.cos(lat) * Math.cos(l);
      return { x: cx + x, y: cy + y, z };
    }

    function draw() {
      requestAnimationFrame(draw);
      if (!isOn() || document.hidden) return;
      rot += reduce ? 0 : 0.011;
      ctx.clearRect(0, 0, S, S);

      // Outer atmospheric halo
      const grad = ctx.createRadialGradient(cx, cy, R * 0.4, cx, cy, R + 9);
      grad.addColorStop(0, 'rgba(0,229,255,0.12)');
      grad.addColorStop(0.75, 'rgba(168,85,247,0.08)');
      grad.addColorStop(1, 'transparent');
      ctx.fillStyle = grad;
      ctx.beginPath(); ctx.arc(cx, cy, R + 9, 0, Math.PI * 2); ctx.fill();

      // Wireframe sphere rim
      ctx.strokeStyle = 'rgba(0,229,255,0.42)';
      ctx.lineWidth = 1.2;
      ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.stroke();

      // Latitude rings
      [-0.78, -0.39, 0, 0.39, 0.78].forEach(lat => {
        ctx.beginPath();
        let started = false;
        for (let i = 0; i <= 36; i++) {
          const p = proj(lat, (i / 36) * Math.PI * 2);
          if (p.z >= -4) {
            if (!started) { ctx.moveTo(p.x, p.y); started = true; } else ctx.lineTo(p.x, p.y);
          } else { started = false; }
        }
        ctx.strokeStyle = lat === 0 ? 'rgba(0,229,255,0.34)' : 'rgba(0,229,255,0.16)';
        ctx.lineWidth = lat === 0 ? 1 : 0.7;
        ctx.stroke();
      });

      // Longitude meridians
      for (let m = 0; m < 8; m++) {
        const lon = (m / 8) * Math.PI * 2;
        ctx.beginPath();
        let started = false;
        for (let i = -16; i <= 16; i++) {
          const p = proj((i / 16) * (Math.PI / 2), lon);
          if (p.z >= -4) {
            if (!started) { ctx.moveTo(p.x, p.y); started = true; } else ctx.lineTo(p.x, p.y);
          } else { started = false; }
        }
        ctx.strokeStyle = 'rgba(168,85,247,0.20)';
        ctx.lineWidth = 0.75;
        ctx.stroke();
      }

      // Glowing financial hub beacons + capital-flow laser arcs from NY
      const ny = proj(hubs[0].lat, hubs[0].lon);
      hubs.forEach((h, idx) => {
        const p = proj(h.lat, h.lon);
        if (idx > 0 && ny.z > -10 && p.z > -10) {
          const midX = (ny.x + p.x) / 2, midY = (ny.y + p.y) / 2 - 14;
          ctx.beginPath(); ctx.moveTo(ny.x, ny.y); ctx.quadraticCurveTo(midX, midY, p.x, p.y);
          ctx.strokeStyle = 'rgba(0,229,255,0.38)';
          ctx.lineWidth = 1; ctx.stroke();
          // Animated glowing data packet traveling along arc
          const t = ((rot * 1.8 + idx * 0.27) % 1);
          const px = (1 - t) * (1 - t) * ny.x + 2 * (1 - t) * t * midX + t * t * p.x;
          const py = (1 - t) * (1 - t) * ny.y + 2 * (1 - t) * t * midY + t * t * p.y;
          ctx.beginPath(); ctx.arc(px, py, 2, 0, Math.PI * 2);
          ctx.fillStyle = '#ffffff'; ctx.fill();
        }
        if (p.z > 0) {
          const pulse = 2.4 + Math.sin(rot * 5 + idx) * 1.1;
          ctx.beginPath(); ctx.arc(p.x, p.y, pulse, 0, Math.PI * 2);
          ctx.fillStyle = h.col; ctx.fill();
        }
      });
    }
    draw();
  }

  // =========================================================================
  // 4. Live 60fps Quant Spectrum & Dual-Harmonic Oscilloscope Canvas
  // =========================================================================
  function startOscilloscope(canvas) {
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const W = 210, H = 38;
    canvas.width = W * dpr; canvas.height = H * dpr;
    ctx.scale(dpr, dpr);
    let phase = 0;

    function draw() {
      requestAnimationFrame(draw);
      if (!isOn() || document.hidden) return;
      phase += reduce ? 0 : 0.085;
      ctx.clearRect(0, 0, W, H);

      // 24 reactive spectrum bars
      const bars = 24;
      for (let i = 0; i < bars; i++) {
        const amp = (Math.sin(phase * 1.1 + i * 0.55) * 0.5 + 0.5) * 0.55 + (Math.cos(phase * 0.7 - i * 0.3) * 0.5 + 0.5) * 0.35;
        const bh = Math.max(3, amp * (H - 8));
        ctx.fillStyle = i % 2 === 0 ? 'rgba(0,229,255,0.28)' : 'rgba(168,85,247,0.24)';
        ctx.fillRect(4 + i * 8.5, H - bh - 2, 4.5, bh);
      }

      // Dual harmonic neon waves
      const drawWave = (col, freq, amp, offset) => {
        ctx.beginPath();
        for (let x = 0; x <= W; x += 3) {
          const y = H / 2 + Math.sin(x * freq + phase + offset) * amp * Math.sin((x / W) * Math.PI);
          if (x === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        }
        ctx.strokeStyle = col;
        ctx.lineWidth = 1.6;
        ctx.stroke();
      };
      drawWave('#00e5ff', 0.065, 11, 0);
      drawWave('#34d399', 0.045, 7, 1.9);
    }
    draw();
  }

  // =========================================================================
  // 5. Interactive Holographic Spotlight + Subtle 3D Perspective Tilt
  // =========================================================================
  function bindCardInteractions() {
    if (reduce) return;
    let activeTilt = null;
    document.addEventListener('mousemove', e => {
      if (!isOn()) return;
      const card = e.target && e.target.closest ? e.target.closest('.card, .kpi, .gcard, .pulse-card') : null;
      if (card) {
        const r = card.getBoundingClientRect();
        const x = e.clientX - r.left, y = e.clientY - r.top;
        card.style.setProperty('--mx', x.toFixed(0) + 'px');
        card.style.setProperty('--my', y.toFixed(0) + 'px');
        // Apply crisp 3D tilt ONLY on compact KPI/pulse/brief cards (keeps big data tables 100% flat & readable)
        const isTiltable = card.classList.contains('kpi') || card.classList.contains('pulse-card') || card.classList.contains('gcard');
        if (isTiltable) {
          if (activeTilt && activeTilt !== card) activeTilt.style.transform = '';
          const rx = ((y / r.height) - 0.5) * -6.5;
          const ry = ((x / r.width) - 0.5) * 6.5;
          card.style.transform = `perspective(700px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) translateZ(4px)`;
          activeTilt = card;
        } else if (activeTilt) {
          activeTilt.style.transform = ''; activeTilt = null;
        }
      } else if (activeTilt) {
        activeTilt.style.transform = ''; activeTilt = null;
      }
    }, { passive: true });
  }

  // =========================================================================
  // 6. Cinematic Hedge-Fund Command Center Hero HUD
  // =========================================================================
  function scrambleDecode(el, finalText) {
    if (!el) return;
    if (reduce) { el.textContent = finalText; return; }
    const glyphs = '0123456789ABCDEF$%+-';
    let frame = 0;
    const total = 22;
    const timer = setInterval(() => {
      frame++;
      const locked = Math.floor((frame / total) * finalText.length);
      let out = '';
      for (let i = 0; i < finalText.length; i++) {
        if (i < locked || finalText[i] === ' ' || finalText[i] === ',' || finalText[i] === '.') out += finalText[i];
        else out += glyphs[Math.floor(Math.random() * glyphs.length)];
      }
      el.textContent = out;
      if (frame >= total) { clearInterval(timer); el.textContent = finalText; }
    }, 34);
  }

  function mountCommandHud() {
    if (document.getElementById('cyCommandHud')) return;
    if (!document.getElementById('tabbar')) return;
    const anchor = document.getElementById('sysTelemetryDrawer') || document.getElementById('tabbar');
    if (!anchor || !anchor.parentNode) return;

    const hud = document.createElement('section');
    hud.id = 'cyCommandHud';
    hud.innerHTML =
      '<span class="cy-hud-corner tl"></span><span class="cy-hud-corner tr"></span>'
      + '<span class="cy-hud-corner bl"></span><span class="cy-hud-corner br"></span>'
      + '<div class="cy-hud-grid">'
      + '<div class="cy-globe-wrap"><canvas id="cyGlobeCanvas"></canvas><span class="cy-globe-tag" id="cyHudRadarLbl">GLOBAL LIVE</span></div>'
      + '<div>'
      + '<div class="cy-hud-kicker"><span>⚡ OMEGA QUANT COMMAND // US-50000-001</span><span>CORE: X16_THERM [1.0x FROZEN]</span></div>'
      + '<div class="cy-hud-nav-row">'
      + '<span class="cy-hud-nav" id="cyHudNav">$50,000.00</span>'
      + '<span id="cyHudYtdBadge" style="font:800 13.5px/1 JetBrains Mono,monospace;color:#34d399">SYNCING…</span>'
      + '<canvas id="cyScopeCanvas"></canvas>'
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

    startHolographicGlobe(document.getElementById('cyGlobeCanvas'));
    startOscilloscope(document.getElementById('cyScopeCanvas'));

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

    Promise.all([
      fetch('./dashboard/data/broker_paper.json?t=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null),
      fetch('./dashboard/data/x11_shadow_race.json?t=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null),
      fetch('./dashboard/data/mom_stop12_5.json?t=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null),
    ]).then(([bp, race, mom]) => {
      const eq = (bp && bp.account && Number(bp.account.equity)) || (mom && Number(mom.equity)) || 50000;
      const eqStr = '$' + eq.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
      scrambleDecode(document.getElementById('cyHudNav'), eqStr);

      const x16 = race && Array.isArray(race.strategies) ? race.strategies.find(s => s.id === 'X16_THERM') : null;
      const spy = race && race.spy_benchmark;
      if (x16) {
        const ytd = Number(x16.ytd_return_pct || 0);
        const spyYtd = Number((spy && spy.ytd_return_pct) || 0);
        const alpha = ytd - spyYtd;
        const yEl = document.getElementById('cyHudYtdBadge');
        if (yEl) {
          yEl.style.color = ytd >= 0 ? '#fb7185' : '#34d399';
          scrambleDecode(yEl, `2026 YTD ${ytd >= 0 ? '+' : ''}${ytd.toFixed(2)}%`);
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
        radLbl.textContent = isBull ? 'BULL OFFENSE' : 'BEAR SHIELD';
        radLbl.style.color = isBull ? '#34d399' : '#fb7185';
        radLbl.style.borderColor = isBull ? 'rgba(52,211,153,.55)' : 'rgba(251,113,133,.55)';
      }
      const ksTrig = bp && bp.kill_switch && bp.kill_switch.triggered;
      const ksEl = document.getElementById('cyHudKs');
      if (ksEl) {
        ksEl.textContent = ksTrig ? 'TRIGGERED' : 'ARMED · OK';
        ksEl.style.color = ksTrig ? '#fb7185' : '#34d399';
      }
    });
  }

  function mountControls() {
    if (!document.getElementById('cyberToggleBtn')) {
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
      }
    }
  }

  function mountTape() {
    if (document.getElementById('cyTape')) return;
    const anchor = document.getElementById('tabbar') || document.querySelector('header.top') || document.querySelector('.top');
    if (!anchor || !anchor.parentNode) return;
    const tape = document.createElement('div');
    tape.id = 'cyTape';
    tape.innerHTML = '<span class="cy-live"><span class="cy-live-dot"></span>LIVE</span>'
      + '<div class="cy-track" id="cyTapeTrack"><span class="cy-i">⚡ OMEGA QUANT TERMINAL · X16_THERM · PAPER US-50000-001 · SYNCING MARKET TELEMETRY…</span></div>';
    anchor.parentNode.insertBefore(tape, anchor);

    let paused = false;
    tape.addEventListener('mouseenter', () => { paused = true; });
    tape.addEventListener('mouseleave', () => { paused = false; });

    let offsetX = 0;
    let halfWidth = 0;
    let lastT = performance.now();
    function spinTape(now) {
      requestAnimationFrame(spinTape);
      const dt = Math.min(0.05, (now - lastT) / 1000);
      lastT = now;
      if (!isOn() || paused || document.hidden || halfWidth <= 10) return;
      offsetX -= 52 * dt; // smooth 52px/sec constant glide
      if (Math.abs(offsetX) >= halfWidth) offsetX += halfWidth;
      const tr = document.getElementById('cyTapeTrack');
      if (tr) tr.style.transform = `translate3d(${offsetX.toFixed(1)}px,0,0)`;
    }
    requestAnimationFrame(spinTape);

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
      const track = document.getElementById('cyTapeTrack');
      if (!track) return;
      track.innerHTML = `<span class="cy-half" style="display:inline-flex;align-items:center">${html}</span>`
        + `<span class="cy-half" style="display:inline-flex;align-items:center">${html}</span>`;
      const firstHalf = track.querySelector('.cy-half');
      if (firstHalf) halfWidth = firstHalf.getBoundingClientRect().width || (track.scrollWidth / 2);
    });
  }

  function init() {
    runBootOverlay();
    mountConstellationCanvas();
    bindCardInteractions();
    mountControls();
    mountTape();
    mountCommandHud();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => setTimeout(init, 0));
  else setTimeout(init, 0);
  if (reduce) document.documentElement.classList.add('cy-reduced');
})();
