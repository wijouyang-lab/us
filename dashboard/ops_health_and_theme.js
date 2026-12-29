/* Shared Collapsed System Telemetry Dock (with Red Alert Beacon) & Dark/Light Theme Toggle
 * Loaded across index.html, strategy_lab.html, and performance.html.
 * Purely read-only UI telemetry & presentation; never modifies trading logic.
 */
(function () {
  'use strict';

  const THEME_KEY = 'invest_terminal_theme';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  // =========================================================================
  // 1. Institutional Dark Mode CSS + Collapsed Telemetry Dock Styles
  // =========================================================================
  const darkCss = `
    html.dark-theme, html.dark-theme body { background: #0b1120 !important; color: #e2e8f0 !important; }
    html.dark-theme .card, html.dark-theme .hero, html.dark-theme .kpi, html.dark-theme .gcard,
    html.dark-theme .pulse-card, html.dark-theme .note, html.dark-theme .macro-card,
    html.dark-theme details, html.dark-theme #sysTelemetryDock {
      background: #111827 !important; border-color: #1f2937 !important; color: #e2e8f0 !important;
      box-shadow: 0 2px 10px rgba(0,0,0,.35) !important;
    }
    html.dark-theme h1, html.dark-theme h2, html.dark-theme h3, html.dark-theme strong,
    html.dark-theme .kpi .v, html.dark-theme .kpi .k-val, html.dark-theme .pc-v { color: #f8fafc !important; }
    html.dark-theme .muted, html.dark-theme .sec-sub, html.dark-theme .kpi .k,
    html.dark-theme .kpi .k-lbl, html.dark-theme .kpi .k-sub, html.dark-theme .small { color: #94a3b8 !important; }
    html.dark-theme table { background: #111827 !important; color: #e2e8f0 !important; }
    html.dark-theme th { background: #1e293b !important; color: #cbd5e1 !important; border-color: #334155 !important; }
    html.dark-theme td { border-color: #1f2937 !important; color: #e2e8f0; }
    html.dark-theme tbody tr:hover td { background: #1e293b !important; }
    html.dark-theme tr.active td { background: rgba(37,99,235,0.22) !important; }
    html.dark-theme tr.margin-row td { background: rgba(234,88,12,0.16) !important; }
    html.dark-theme .memo-box, html.dark-theme .attr-box, html.dark-theme .sub-box {
      background: #131c31 !important; border-color: #26344d !important; color: #e2e8f0 !important;
    }
    html.dark-theme .attr-box h3, html.dark-theme .sub-h { background: #1e293b !important; color: #f8fafc !important; border-color: #334155 !important; }
    html.dark-theme .sub-h { background: transparent !important; }
    html.dark-theme .memo-box ul, html.dark-theme .memo-body, html.dark-theme .memo-rebuttal { color: #cbd5e1 !important; }
    html.dark-theme .memo-rebuttal { background: rgba(99,102,241,0.14) !important; }
    html.dark-theme .cio-box { background: rgba(30,58,138,0.28) !important; border-color: rgba(59,130,246,0.45) !important; color: #e2e8f0 !important; }
    html.dark-theme .code-pill { background: #1e293b !important; border-color: #334155 !important; color: #7dd3fc !important; }
    html.dark-theme .halt-banner.ok { background: rgba(6,95,70,0.28) !important; border-color: rgba(52,211,153,0.45) !important; color: #a7f3d0 !important; }
    html.dark-theme .halt-banner.halted { background: rgba(127,29,29,0.35) !important; border-color: rgba(248,113,113,0.5) !important; color: #fecaca !important; }
    html.dark-theme .chaos-item.ok { background: rgba(22,163,74,0.14) !important; border-color: rgba(74,222,128,0.35) !important; color: #e2e8f0 !important; }
    html.dark-theme .chaos-item.fail { background: rgba(220,38,38,0.18) !important; border-color: rgba(248,113,113,0.45) !important; color: #fecaca !important; }
    html.dark-theme .cm-diag { background: #334155 !important; color: #f8fafc !important; }
    html.dark-theme .cm-hi { background: rgba(220,38,38,0.34) !important; color: #fecaca !important; }
    html.dark-theme .cm-mid { background: rgba(234,88,12,0.30) !important; color: #fed7aa !important; }
    html.dark-theme .cm-lo { background: rgba(2,132,199,0.30) !important; color: #bae6fd !important; }
    html.dark-theme .cm-div { background: rgba(22,163,74,0.30) !important; color: #bbf7d0 !important; }
    html.dark-theme .cm-na { background: #1e293b !important; color: #94a3b8 !important; }
    html.dark-theme textarea { background: #0f172a !important; color: #f8fafc !important; border-color: #334155 !important; }
    html.dark-theme .btn, html.dark-theme .back, html.dark-theme .ctrl-btn,
    html.dark-theme .emb-ctrl, html.dark-theme .flt-btn, html.dark-theme .pill, html.dark-theme .emb-pill {
      background: #1e293b !important; color: #e2e8f0 !important; border-color: #334155 !important;
    }
    html.dark-theme .btn.primary, html.dark-theme .ctrl-btn.on, html.dark-theme .emb-ctrl.on,
    html.dark-theme .flt-btn.on, html.dark-theme .pill.on, html.dark-theme .emb-pill.on {
      background: #2563eb !important; color: #ffffff !important; border-color: #3b82f6 !important;
    }
    html.dark-theme input, html.dark-theme select {
      background: #0f172a !important; color: #f8fafc !important; border-color: #334155 !important;
    }
    html.dark-theme summary { background: #1e293b !important; color: #f1f5f9 !important; }
    html.dark-theme #execAuditStrip { background: #1e293b !important; color: #e2e8f0 !important; border-color: #334155 !important; }
    html.dark-theme a { color: #60a5fa; }
    html.dark-theme .hm-pos { background: rgba(239,68,68,0.28) !important; color: #fca5a5 !important; }
    html.dark-theme .hm-hi { background: rgba(239,68,68,0.45) !important; color: #fecaca !important; }
    html.dark-theme .hm-neg { background: rgba(22,163,74,0.28) !important; color: #86efac !important; }
    html.dark-theme .hm-lo { background: rgba(22,163,74,0.45) !important; color: #bbf7d0 !important; }
    html.dark-theme .hm-flat { background: #1e293b !important; color: #94a3b8 !important; }

    #themeToggleBtn {
      display: inline-flex; align-items: center; gap: 3px; padding: 4px 8px;
      border-radius: 999px; border: 1px solid #334155; background: #0f172a; color: #f8fafc;
      font-size: 11px; font-weight: 700; cursor: pointer; white-space: nowrap;
      box-shadow: 0 2px 8px rgba(15,23,42,.18);
    }
    html.dark-theme #themeToggleBtn { background: #f8fafc !important; color: #0f172a !important; border-color: #cbd5e1 !important; }

    /* Collapsed System Telemetry Dock */
    #sysTelemetryWrap { position: relative; display: inline-flex; align-items: center; gap: 4px; margin-left: 4px; }
    #sysDockBtn {
      display: inline-flex; align-items: center; gap: 3px; padding: 4px 8px; border-radius: 999px;
      border: 1px solid rgba(148,163,184,.38); background: rgba(15,23,42,.86); color: #cbd5e1;
      font-size: 11px; font-weight: 700; cursor: pointer; white-space: nowrap; transition: all .2s;
    }
    #sysDockBtn:hover { border-color: #38bdf8; color: #ffffff; }
    #sysDockBtn.has-alert {
      border-color: rgba(244,63,94,.85) !important;
      background: rgba(127,29,29,.65) !important;
      color: #fecdd3 !important;
      box-shadow: 0 0 16px rgba(244,63,94,.45);
    }
    @keyframes sysAlarmPulse {
      0%, 100% { opacity: 1; transform: scale(1); box-shadow: 0 0 0 0 rgba(244,63,94,.75); }
      50% { opacity: .78; transform: scale(1.05); box-shadow: 0 0 14px 4px rgba(244,63,94,.35); }
    }
    #sysAlertBeacon {
      display: none; align-items: center; gap: 4px; padding: 3px 9px; border-radius: 999px;
      background: linear-gradient(90deg, #dc2626, #f43f5e); color: #ffffff !important;
      font-size: 11px; font-weight: 900; letter-spacing: .3px;
      animation: sysAlarmPulse 1.3s ease-in-out infinite;
    }
    #sysAlertBeacon.show { display: inline-flex; }
    #sysTelemetryDrawer {
      display: none; max-width: 1240px; margin: 10px auto 12px; padding: 14px 16px;
      border-radius: 14px; border: 1px solid rgba(56,189,248,.30);
      background: rgba(15,23,42,.92); color: #e2e8f0;
      box-shadow: 0 14px 36px rgba(0,0,0,.45);
    }
    html:not(.dark-theme) #sysTelemetryDrawer {
      background: #ffffff; color: #0f172a; border-color: #cbd5e1;
      box-shadow: 0 10px 26px rgba(15,23,42,.10);
    }
    #sysTelemetryDrawer.open { display: block; }
    #sysTelemetryDrawer #runtimeStrip {
      display: grid !important; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)) !important;
      gap: 8px !important; margin: 0 0 10px 0 !important; padding: 0 !important;
      background: transparent !important; border: none !important; box-shadow: none !important;
    }

    /* 1-Click Daily Quant Battle Report Button & Modal */
    #dailyReportBtn {
      display: inline-flex; align-items: center; gap: 3px; padding: 4px 8px; border-radius: 999px;
      border: 1px solid rgba(56,189,248,.45); background: linear-gradient(135deg, #0284c7, #2563eb);
      color: #ffffff; font-size: 11px; font-weight: 800; cursor: pointer; white-space: nowrap;
      box-shadow: 0 2px 10px rgba(37,99,235,.25); transition: transform .15s, box-shadow .15s;
    }
    #dailyReportBtn:hover { transform: translateY(-1px); box-shadow: 0 4px 14px rgba(14,165,233,.4); }
    #dailyReportModal {
      display: none; position: fixed; inset: 0; z-index: 10000;
      background: rgba(2,6,23,.68); backdrop-filter: blur(6px);
      align-items: center; justify-content: center; padding: 16px;
    }
    #dailyReportModal.open { display: flex; }
    .dr-box {
      width: min(760px, 96vw); max-height: 88vh; display: flex; flex-direction: column;
      border-radius: 16px; border: 1px solid #cbd5e1; background: #ffffff; color: #0f172a;
      box-shadow: 0 24px 64px rgba(0,0,0,.35); overflow: hidden;
    }
    html.dark-theme .dr-box {
      background: #0b1326; color: #e2ecff; border-color: rgba(56,189,248,.38);
      box-shadow: 0 24px 64px rgba(0,0,0,.65), 0 0 32px rgba(0,229,255,.15);
    }
    .dr-head {
      padding: 14px 18px; border-bottom: 1px solid rgba(148,163,184,.25);
      display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap;
    }
    .dr-body { padding: 14px 18px; overflow-y: auto; flex: 1; display: flex; flex-direction: column; gap: 10px; }
    .dr-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; }
    .dr-kpi {
      border: 1px solid rgba(148,163,184,.28); border-radius: 10px; padding: 8px 10px;
      background: rgba(248,250,252,.85);
    }
    html.dark-theme .dr-kpi { background: rgba(15,23,42,.82); border-color: rgba(56,189,248,.25); }
    .dr-kpi .k { font-size: 11px; color: #64748b; }
    html.dark-theme .dr-kpi .k { color: #94a3b8; }
    .dr-kpi .v { font-size: 15px; font-weight: 900; margin-top: 2px; }
    #drTextarea {
      width: 100%; min-height: 290px; resize: vertical; padding: 12px; border-radius: 10px;
      border: 1px solid #cbd5e1; background: #f8fafc; color: #0f172a;
      font: 12.5px/1.55 "JetBrains Mono",Consolas,"Microsoft YaHei",monospace;
      box-sizing: border-box;
    }
    html.dark-theme #drTextarea {
      background: #060b18; color: #dbeafe; border-color: rgba(56,189,248,.32);
    }
    .dr-foot {
      padding: 12px 18px; border-top: 1px solid rgba(148,163,184,.25);
      display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;
    }
    .dr-act {
      padding: 7px 14px; border-radius: 999px; border: 1px solid #cbd5e1;
      background: #ffffff; color: #0f172a; font-size: 12.5px; font-weight: 800; cursor: pointer;
    }
    html.dark-theme .dr-act { background: #1e293b; color: #f8fafc; border-color: #334155; }
    .dr-act.primary {
      background: linear-gradient(135deg, #0284c7, #2563eb); color: #ffffff !important; border-color: #38bdf8;
    }
  `;
  const styleEl = document.createElement('style');
  styleEl.id = 'terminalDarkModeCss';
  styleEl.textContent = darkCss;
  document.head.appendChild(styleEl);

  function isDark() {
    return document.documentElement.classList.contains('dark-theme');
  }

  function applyTheme(dark, notify) {
    document.documentElement.classList.toggle('dark-theme', Boolean(dark));
    try { localStorage.setItem(THEME_KEY, dark ? 'dark' : 'light'); } catch (e) {}
    const btn = document.getElementById('themeToggleBtn');
    if (btn) btn.textContent = dark ? '☀️ 亮色模式' : '🌙 暗黑看盘';
    if (notify) {
      window.dispatchEvent(new CustomEvent('terminal-theme-changed', { detail: { dark: Boolean(dark) } }));
    }
  }

  try {
    const saved = localStorage.getItem(THEME_KEY);
    if (saved === 'dark') applyTheme(true, false);
  } catch (e) {}

  function mountThemeToggle() {
    if (document.getElementById('themeToggleBtn')) return;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.id = 'themeToggleBtn';
    btn.textContent = isDark() ? '☀️ 亮色模式' : '🌙 暗黑看盘';
    btn.onclick = () => applyTheme(!isDark(), true);

    const navSlot = document.querySelector('.nav-links') ||
      document.querySelector('header.top > div:last-child') ||
      document.getElementById('tabbar') ||
      document.getElementById('topTabBar');
    if (navSlot) {
      if (navSlot.id === 'tabbar' || navSlot.id === 'topTabBar') {
        btn.style.marginLeft = 'auto';
      }
      navSlot.appendChild(btn);
    } else {
      btn.style.cssText += ';position:fixed;right:14px;bottom:14px;z-index:999';
      document.body.appendChild(btn);
    }
  }

  // =========================================================================
  // 2. Collapsed System Telemetry Dock (SCAN + REVIEW + 7 Data Pipelines)
  //    Hidden by default; click to expand; flashing red alert badge on ANY failure!
  // =========================================================================
  function _nyDayInfo(ms) {
    try {
      const parts = new Intl.DateTimeFormat('en-US', {
        timeZone: 'America/New_York',
        weekday: 'short',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
      }).formatToParts(new Date(ms));
      const m = {};
      parts.forEach(p => { m[p.type] = p.value; });
      return { wd: m.weekday, y: Number(m.year), mo: Number(m.month), d: Number(m.day), md: `${m.month}-${m.day}` };
    } catch (_) {
      const dt = new Date(ms - 5 * 3600 * 1000);
      const wds = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
      const mo = String(dt.getUTCMonth() + 1).padStart(2, '0');
      const d = String(dt.getUTCDate()).padStart(2, '0');
      return { wd: wds[dt.getUTCDay()], y: dt.getUTCFullYear(), mo: dt.getUTCMonth() + 1, d: dt.getUTCDate(), md: `${mo}-${d}` };
    }
  }

  function _isNyMarketClosedDay(info) {
    if (info.wd === 'Sat' || info.wd === 'Sun') return true;
    // Major fixed/observed NYSE holidays (New Year's, Juneteenth, July 4th, Christmas)
    const fixed = new Set(['01-01', '01-02', '06-19', '07-03', '07-04', '07-05', '12-24', '12-25', '12-26']);
    if (fixed.has(info.md)) return true;
    // Floating NYSE Monday/Thursday holidays (MLK, Presidents, Memorial, Labor, Thanksgiving)
    if (info.wd === 'Mon') {
      if (info.mo === 1 && info.d >= 15 && info.d <= 21) return true;
      if (info.mo === 2 && info.d >= 15 && info.d <= 21) return true;
      if (info.mo === 5 && info.d >= 25) return true;
      if (info.mo === 9 && info.d <= 7) return true;
    }
    if (info.wd === 'Thu' && info.mo === 11 && info.d >= 22 && info.d <= 28) return true;
    return false;
  }

  function effMarketHours(tsMs, nowMs) {
    if (!Number.isFinite(tsMs) || nowMs <= tsMs) return 0;
    const step = 3600 * 1000;
    const totalH = (nowMs - tsMs) / step;
    if (totalH <= 24) return totalH;
    const scanH = Math.min(totalH, 720);
    let mktH = 0;
    const wholeH = Math.floor(scanH);
    for (let h = 0; h < wholeH; h++) {
      if (!_isNyMarketClosedDay(_nyDayInfo(tsMs + (h + 0.5) * step))) mktH += 1;
    }
    const rem = scanH - wholeH;
    if (rem > 0 && !_isNyMarketClosedDay(_nyDayInfo(nowMs - rem * step * 0.5))) mktH += rem;
    if (totalH > 720) mktH += (totalH - 720) * (5 / 7);
    return mktH;
  }

  function fmtAge(tsStr) {
    if (!tsStr) return { txt: '未知', hours: 999, marketHours: 999 };
    const t = Date.parse(tsStr);
    if (!Number.isFinite(t)) return { txt: '未知', hours: 999, marketHours: 999 };
    const now = Date.now();
    const mins = Math.max(0, Math.round((now - t) / 60000));
    const hrs = mins / 60;
    const marketHours = effMarketHours(t, now);
    if (mins < 60) return { txt: mins + 'm前', hours: hrs, marketHours };
    if (hrs < 48) return { txt: hrs.toFixed(1) + 'h前', hours: hrs, marketHours };
    return { txt: (hrs / 24).toFixed(1) + '天前', hours: hrs, marketHours };
  }

  function mountSystemTelemetryDock() {
    if (document.getElementById('sysTelemetryWrap')) return;

    // 1) Create collapsed trigger button + flashing red alarm beacon + Daily Report button inside top nav bar
    const wrap = document.createElement('span');
    wrap.id = 'sysTelemetryWrap';
    wrap.innerHTML =
      '<button type="button" id="dailyReportBtn" title="一键汇总实盘净值、在途分红、5因子温度计、30策略赛马与AI投委会决议，可直接复制到微信/飞书">📸 每日战报</button>'
      + '<button type="button" id="sysDockBtn" title="点击展开/收起全部自动化扫描与数据链路状态">🛰️ 系统状态 · 检测中 ▾</button>'
      + '<span id="sysAlertBeacon" title="检测到自动化链路异常，点击左侧展开排查">🚨 警报</span>';

    const navSlot = document.getElementById('tabbar') ||
      document.querySelector('.nav-links') ||
      document.querySelector('header.top > div:last-child');
    const themeBtn = document.getElementById('themeToggleBtn');
    if (themeBtn && themeBtn.parentNode) {
      themeBtn.parentNode.insertBefore(wrap, themeBtn);
      if (navSlot && navSlot.id === 'tabbar') {
        wrap.style.marginLeft = 'auto';
        themeBtn.style.marginLeft = '6px';
      }
    } else if (navSlot) {
      navSlot.appendChild(wrap);
    }

    // 2) Create collapsible drawer right beneath #tabbar / .top and MOVE #runtimeStrip inside it!
    const drawer = document.createElement('section');
    drawer.id = 'sysTelemetryDrawer';
    drawer.setAttribute('aria-label', '系统自动化状态面板');
    drawer.innerHTML =
      '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px">'
      + '<strong style="font-size:13px">🛰️ 自动化扫描 &amp; 数据链路诊断（Scan · Review · Alpaca · 宏观 · 政策 · SEC）</strong>'
      + '<button type="button" id="sysDrawerClose" style="border:1px solid rgba(148,163,184,.35);background:transparent;color:inherit;border-radius:999px;padding:3px 10px;font-size:11.5px;font-weight:700;cursor:pointer">收起 ▴</button>'
      + '</div>'
      + '<div id="sysWatchdogBar" style="margin-bottom:8px;padding:7px 10px;border-radius:8px;border:1px solid rgba(16,185,129,.35);background:rgba(16,185,129,.08);font-size:11.5px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap"><span>💓 外部触发心跳看门狗（Dead-Man\'s Switch）正在校时…</span></div>'
      + '<div id="sysRuntimeHost"></div>'
      + '<div id="sysProbesGrid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(168px,1fr));gap:8px"></div>';

    // 2b) Auto-visible Top Dead-Man's Switch Emergency Strip (hidden when 0 errors; pops at top if external cron breaks OR any scan fails!)
    const deadmanStrip = document.createElement('div');
    deadmanStrip.id = 'sysDeadmanStrip';
    deadmanStrip.setAttribute('role', 'alert');
    deadmanStrip.style.cssText = 'display:none;max-width:1360px;margin:8px auto 0;padding:10px 14px;border-radius:11px;border:1px solid #f43f5e;background:linear-gradient(90deg,rgba(244,63,94,.16),rgba(239,68,68,.10));color:inherit;font-size:12.5px;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;box-shadow:0 4px 16px rgba(244,63,94,.18)';
    deadmanStrip.innerHTML =
      '<div id="sysDeadmanMsg" style="font-weight:700;line-height:1.45"></div>'
      + '<div style="display:flex;gap:6px;flex-shrink:0">'
      + '<button type="button" id="sysDeadmanOpen" style="border:1px solid #f43f5e;background:#e11d48;color:#fff;border-radius:999px;padding:4px 11px;font-size:11.5px;font-weight:800;cursor:pointer">🔎 展开排查</button>'
      + '<button type="button" id="sysDeadmanHide" style="border:1px solid rgba(148,163,184,.45);background:transparent;color:inherit;border-radius:999px;padding:4px 9px;font-size:11px;font-weight:700;cursor:pointer">暂时收起</button>'
      + '</div>';

    const anchor = document.getElementById('tabbar') || document.querySelector('header.top') || document.querySelector('.top');
    if (anchor && anchor.parentNode) {
      anchor.parentNode.insertBefore(deadmanStrip, anchor.nextSibling);
      anchor.parentNode.insertBefore(drawer, deadmanStrip.nextSibling);
    } else {
      document.body.insertBefore(drawer, document.body.firstChild);
      document.body.insertBefore(deadmanStrip, drawer);
    }

    // Move existing #runtimeStrip (SCAN & REVIEW) into the collapsed drawer so it stays hidden until clicked,
    // while app.js renderRuntime() continues updating #scanStatus / #reviewStatus cleanly!
    const rtStrip = document.getElementById('runtimeStrip');
    const rtHost = document.getElementById('sysRuntimeHost');
    if (rtStrip && rtHost) {
      rtHost.appendChild(rtStrip);
    }

    const dockBtn = document.getElementById('sysDockBtn');
    const beacon = document.getElementById('sysAlertBeacon');
    const closeBtn = document.getElementById('sysDrawerClose');
    const toggleDrawer = () => {
      const open = drawer.classList.toggle('open');
      if (dockBtn) {
        dockBtn.textContent = dockBtn.textContent.replace(/[▾▴]$/, open ? '▴' : '▾');
      }
    };
    if (dockBtn) dockBtn.onclick = toggleDrawer;
    if (beacon) { beacon.style.cursor = 'pointer'; beacon.onclick = toggleDrawer; }
    if (closeBtn) closeBtn.onclick = () => { drawer.classList.remove('open'); if (dockBtn) dockBtn.textContent = dockBtn.textContent.replace(/[▾▴]$/, '▾'); };
    let deadmanDismissed = false;
    const dmOpen = document.getElementById('sysDeadmanOpen');
    const dmHide = document.getElementById('sysDeadmanHide');
    if (dmOpen) dmOpen.onclick = () => { if (!drawer.classList.contains('open')) toggleDrawer(); };
    if (dmHide) dmHide.onclick = () => { deadmanDismissed = true; deadmanStrip.style.display = 'none'; };

    // 3) Evaluate External-Cron Dead-Man's Switch (SCAN / REVIEW) + 7 live JSON pipelines (NYSE weekend/holiday-aware!)
    //    warnH = yellow caution (effective NYSE trading-day hours), critH = FLASHING RED TOP-BAR DEAD-MAN'S SWITCH!
    const _rtErr = (obj, label) => {
      const lat = obj && obj.latest;
      if (!lat) return label + '无运行记录';
      const st = String(lat.status || '').toLowerCase();
      const conc = String(lat.conclusion || '').toLowerCase();
      if (st !== 'in_progress' && st !== 'queued' && conc && conc !== 'success') {
        return `${label}失败 (${conc.toUpperCase()})`;
      }
      return '';
    };
    const _rtTs = obj => {
      const lat = obj && obj.latest;
      const suc = obj && obj.last_success;
      return (lat && (lat.updated_at || lat.completed_at || lat.created_at)) || (suc && suc.completed_at) || null;
    };
    const probes = [
      { id: 'scan_cron', name: 'SCAN 定时扫描', url: './dashboard/data/last_run.json', warnH: 26, critH: 32, marketAware: true, deadman: true,
        ts: d => _rtTs(d.runtimes && d.runtimes.scan),
        extraErr: d => _rtErr(d.runtimes && d.runtimes.scan, 'SCAN 扫描') },
      { id: 'review_cron', name: 'REVIEW 盘后复盘', url: './dashboard/data/last_run.json', warnH: 30, critH: 38, marketAware: true, deadman: true,
        ts: d => _rtTs(d.runtimes && d.runtimes.review),
        extraErr: d => _rtErr(d.runtimes && d.runtimes.review, 'REVIEW 复盘') },
      { id: 'dash', name: '行情与看板', url: './dashboard/data/dashboard_data.json', warnH: 6, critH: 18, marketAware: true, deadman: true,
        ts: d => d.generated_at || d.updated_at },
      { id: 'broker', name: 'Alpaca 模拟盘', url: './dashboard/data/broker_paper.json', warnH: 36, critH: 52, marketAware: true, deadman: true,
        ts: d => d.generated_at,
        extraErr: d => (d.kill_switch && d.kill_switch.triggered) ? 'Kill Switch 触发' : '' },
      { id: 'race', name: '30 策略赛马', url: './dashboard/data/x11_shadow_race.json', warnH: 48, critH: 72, marketAware: true, ts: d => d.generated_at },
      { id: 'sec', name: '行业与吸收率', url: './dashboard/data/sector_rotation.json', warnH: 48, critH: 72, marketAware: true, ts: d => d.generated_at },
      { id: 'pol', name: '政策双语雷达', url: './dashboard/data/policy_radar.json', warnH: 30, critH: 52, marketAware: true, ts: d => d.generated_at },
      { id: 'macro', name: '宏观与净流动性', url: './dashboard/data/macro_indicators.json', warnH: 48, critH: 72, marketAware: true, ts: d => d.generated_at,
        note: d => (d.fed_net_liquidity && d.fed_net_liquidity.status === 'ok') ? 'FRED 正常' : '降级缓存' },
      { id: 'sm', name: 'SEC 13F/Form4', url: './dashboard/data/sec_smart_money.json', warnH: 72, critH: 120, marketAware: true, ts: d => d.generated_at,
        note: d => `${(d.institutions_13f || []).length}家13F · ${(d.form4_insiders || []).length}笔F4` },
    ];

    let probeResults = [];
    function refreshDockBadge() {
      let rtFailed = 0;
      let rtTotal = 0;
      ['scanStatus', 'reviewStatus'].forEach(id => {
        const el = document.getElementById(id);
        if (!el) return;
        const txt = (el.textContent || '').trim();
        if (!txt) return;
        rtTotal++;
        if (/FAIL|ERR|失败|异常|CANCEL|TIMEOUT/i.test(txt) || el.classList.contains('err') || el.classList.contains('fail')) {
          rtFailed++;
        }
      });

      const errList = probeResults.filter(r => r.state === 'err');
      const silentErrs = errList.filter(r => r.reason === 'deadman_timeout');
      const errN = errList.length + rtFailed;
      const warnN = probeResults.filter(r => r.state === 'warn').length;
      const totalN = probeResults.length + rtTotal;
      const okN = Math.max(0, totalN - errN - warnN);
      const isOpen = drawer.classList.contains('open');
      const arrow = isOpen ? '▴' : '▾';

      if (dockBtn) {
        if (errN > 0) {
          dockBtn.classList.add('has-alert');
          dockBtn.textContent = `🚨 监控 ${okN}/${totalN} ${arrow}`;
        } else if (warnN > 0) {
          dockBtn.classList.remove('has-alert');
          dockBtn.textContent = `🟡 监控 ${okN}/${totalN} ${arrow}`;
        } else {
          dockBtn.classList.remove('has-alert');
          dockBtn.textContent = `🟢 监控 ${okN}/${totalN} ${arrow}`;
        }
      }
      if (beacon) {
        if (errN > 0) {
          beacon.textContent = silentErrs.length > 0
            ? `🚨 外部触发断连/超时 (${errN})`
            : `🚨 ${errN} 项失败警报`;
          beacon.classList.add('show');
        } else {
          beacon.classList.remove('show');
        }
      }

      // Auto-pop top-of-page Dead-Man's Switch Emergency Banner on ANY failure or stale-scan disconnect
      const dmMsg = document.getElementById('sysDeadmanMsg');
      if (errN > 0 && !deadmanDismissed) {
        const items = errList.map(r => `${r.name}（${r.ageTxt} · ${r.note}）`);
        if (rtFailed > 0 && !items.length) items.push('扫描/复盘工作流返回失败状态');
        if (dmMsg) {
          dmMsg.innerHTML =
            `<span style="color:#f43f5e">🚨 扫描警报器触发（${silentErrs.length > 0 ? '检测到外部定时触发断连 / 超时无新数据' : '检测到自动化链路失败'}）：</span>`
            + esc(items.join(' ｜ '))
            + '<div style="font-size:11.5px;font-weight:500;opacity:.85;margin-top:2px">请检查外部定时触发器（cron-job.org / GitHub PAT 令牌）或 GitHub Actions 运行日志。已自动排除美股周末与法定休市日，非休市误报。</div>';
        }
        deadmanStrip.style.display = 'flex';
      } else if (errN === 0) {
        deadmanDismissed = false;
        deadmanStrip.style.display = 'none';
      }
    }

    // Watch #scanStatus & #reviewStatus asynchronously hydrated by app.js
    if (typeof MutationObserver !== 'undefined') {
      ['scanStatus', 'reviewStatus'].forEach(id => {
        const el = document.getElementById(id);
        if (el) new MutationObserver(refreshDockBadge).observe(el, { childList: true, characterData: true, attributes: true, subtree: true });
      });
    }

    function runProbes() {
      const jsonCache = {};
      const fetchOnce = url => {
        if (!jsonCache[url]) {
          jsonCache[url] = fetch(url + '?t=' + Date.now(), { cache: 'no-store' })
            .then(r => (r.ok ? r.json() : null))
            .catch(() => null);
        }
        return jsonCache[url];
      };
      Promise.all(probes.map(p =>
        fetchOnce(p.url)
          .then(d => {
            if (!d) return { id: p.id, name: p.name, ageTxt: '不可达', state: 'err', reason: 'http_fail', note: 'HTTP 读取失败' };
            const a = fmtAge(p.ts(d));
            const extra = p.extraErr ? p.extraErr(d) : '';
            const effH = p.marketAware ? a.marketHours : a.hours;
            const critStale = p.critH != null && effH > p.critH;
            const warnStale = !critStale && effH > p.warnH;
            const holidayGrace = !critStale && !warnStale && p.marketAware && a.hours > p.warnH;
            const remH = p.critH != null ? Math.max(0, p.critH - effH) : null;
            let state = 'ok';
            let reason = 'ok';
            let note = p.note ? p.note(d) : (holidayGrace ? '美股休市顺延 · 正常' : '在线正常');
            if (extra) {
              state = 'err';
              reason = 'workflow_err';
              note = extra;
            } else if (critStale) {
              state = 'err';
              reason = 'deadman_timeout';
              note = `外部触发疑断连 · 已超 ${p.critH}h 交易日红线`;
            } else if (warnStale) {
              state = 'warn';
              reason = 'warn_stale';
              note = `接近断连红线 (剩余 ${remH != null ? remH.toFixed(1) : '—'}h)`;
            }
            return { id: p.id, name: p.name, ageTxt: a.txt, effH, critH: p.critH, remH, deadman: !!p.deadman, state, reason, note };
          })
          .catch(() => ({ id: p.id, name: p.name, ageTxt: '异常', state: 'err', reason: 'exception', note: '解析异常' }))
      )).then(results => {
        probeResults = results;
        const wdBar = document.getElementById('sysWatchdogBar');
        if (wdBar) {
          const dmList = results.filter(r => r.deadman);
          const anyErr = dmList.some(r => r.state === 'err');
          wdBar.style.borderColor = anyErr ? 'rgba(244,63,94,.55)' : 'rgba(16,185,129,.35)';
          wdBar.style.background = anyErr ? 'rgba(244,63,94,.12)' : 'rgba(16,185,129,.08)';
          const parts = dmList.map(r => {
            const stIco = r.state === 'ok' ? '🟢' : (r.state === 'warn' ? '🟡' : '🚨');
            const remTxt = r.remH != null ? (r.state === 'err' ? '已超时断连' : `余 ${r.remH.toFixed(0)}h 交易窗`) : '';
            return `${stIco} <strong>${esc(r.name)}</strong> ${esc(r.ageTxt)}${remTxt ? ' (' + esc(remTxt) + ')' : ''}`;
          }).join(' ｜ ');
          wdBar.innerHTML =
            `<span>${anyErr ? '🚨' : '💓'} <strong>心跳看门狗（断连自动顶栏红警）：</strong>${parts}</span>`
            + '<span style="opacity:.75;font-size:10.5px">每 5 分钟自动巡检 · 自动剔除美股周末/节假日</span>';
        }
        const grid = document.getElementById('sysProbesGrid');
        if (grid) {
          grid.innerHTML = results.map(r => {
            const col = r.state === 'ok' ? '#10b981' : (r.state === 'warn' ? '#f59e0b' : '#f43f5e');
            const bg = r.state === 'ok' ? 'rgba(16,185,129,0.10)' : (r.state === 'warn' ? 'rgba(245,158,11,0.12)' : 'rgba(244,63,94,0.18)');
            const icon = r.state === 'ok' ? '●' : (r.state === 'warn' ? '▲' : '🚨');
            return `<div style="border:1px solid ${col}55;background:${bg};border-radius:9px;padding:8px 10px">`
              + `<div style="display:flex;justify-content:space-between;align-items:center;font-weight:800;font-size:11.5px">`
              + `<span>${icon} ${esc(r.name)}</span><span style="color:${col}">${esc(r.ageTxt)}</span></div>`
              + `<div style="font-size:10.5px;opacity:.82;margin-top:2px">${esc(r.note)}</div></div>`;
          }).join('');
        }
        refreshDockBadge();
      });
    }
    runProbes();
    setInterval(runProbes, 300000);
  }

  // =========================================================================
  // 3. 1-Click Daily Quant Battle Report Modal (Live Alpaca + Divs + 29 Race + AI CIO)
  // =========================================================================
  function mountDailyReportModal() {
    if (document.getElementById('dailyReportModal')) return;
    const modal = document.createElement('div');
    modal.id = 'dailyReportModal';
    modal.setAttribute('role', 'dialog');
    modal.setAttribute('aria-modal', 'true');
    modal.setAttribute('aria-label', '美股量化每日战报卡片');
    modal.innerHTML =
      '<div class="dr-box">'
      + '<div class="dr-head">'
      + '<div><strong style="font-size:15px">📸 美股量化 · 每日实盘战报卡片</strong><div id="drSubtitle" style="font-size:11.5px;opacity:.75;margin-top:2px">正在拉取 Alpaca 实盘、在途分红、5因子温度计、30策略赛马与 AI 投委会最新数据…</div></div>'
      + '<button type="button" class="dr-act" id="drCloseTop">✕ 关闭</button>'
      + '</div>'
      + '<div class="dr-body">'
      + '<div class="dr-kpis" id="drKpis"></div>'
      + '<textarea id="drTextarea" readonly spellcheck="false">正在生成战报…</textarea>'
      + '</div>'
      + '<div class="dr-foot">'
      + '<span id="drCopyHint" style="font-size:12px;opacity:.82">可直接一键复制粘贴至微信 / 飞书 / Notion 复盘日志</span>'
      + '<div style="display:flex;gap:8px;flex-wrap:wrap">'
      + '<button type="button" class="dr-act" id="drRefreshBtn">🔄 重新汇总</button>'
      + '<button type="button" class="dr-act primary" id="drCopyBtn">📋 一键复制战报</button>'
      + '</div></div></div>';
    document.body.appendChild(modal);

    const closeModal = () => modal.classList.remove('open');
    modal.addEventListener('click', e => { if (e.target === modal) closeModal(); });
    document.getElementById('drCloseTop').onclick = closeModal;
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && modal.classList.contains('open')) closeModal(); });

    const fUsd = v => '$' + Number(v || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const fPct = (v, d = 2) => (v === null || v === undefined || !Number.isFinite(Number(v))) ? '—' : ((Number(v) >= 0 ? '+' : '') + Number(v).toFixed(d) + '%');

    async function loadBattleReport() {
      const sub = document.getElementById('drSubtitle');
      const kpis = document.getElementById('drKpis');
      const ta = document.getElementById('drTextarea');
      const hint = document.getElementById('drCopyHint');
      if (ta) ta.value = '⏳ 正在实时汇总 6 大生产数据管道…';
      const ts = '?t=' + Date.now();
      const get = u => fetch(u + ts, { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null);
      const [broker, divs, mom, race, ai, rec] = await Promise.all([
        get('./dashboard/data/broker_paper.json'),
        get('./dashboard/data/holding_dividends.json'),
        get('./dashboard/data/mom_stop12_5.json'),
        get('./dashboard/data/x11_shadow_race.json'),
        get('./dashboard/data/ai_committee_latest.json'),
        get('./dashboard/data/reconcile_audit.json'),
      ]);

      const asof = (broker && broker.session_date_ny) || (mom && mom.signals && mom.signals.asof_date) || '—';
      const acc = (broker && broker.account) || {};
      const ds = (divs && divs.summary) || {};
      const eqBroker = Number(acc.equity || ds.broker_equity_reported || 50000);
      const pendDiv = Number(ds.pending_payout_broker_usd || 0);
      const realEq = Number(ds.broker_equity_with_pending_div || (eqBroker + pendDiv));
      const realRet = ds.total_return_with_div_pct != null ? Number(ds.total_return_with_div_pct) : ((realEq / 50000 - 1) * 100);
      const sig = (mom && mom.signals) || {};
      const th = sig.thermometer || {};
      const regime = (mom && mom.regime) || th.gear || '—';
      const thScore = th.score_100 != null ? `${Number(th.score_100).toFixed(1)}/100` : '—';
      const posList = (broker && broker.positions) || [];
      const raceList = ((race && race.strategies) || []).slice().sort((a, b) => Number(b.ytd_sharpe || -99) - Number(a.ytd_sharpe || -99));
      const top3 = raceList.slice(0, 3);
      const x16Race = raceList.find(s => s.id === 'X16_THERM');
      const spyRace = (race && race.spy_benchmark) || {};
      const cio = (ai && ai.cio_proposal) || {};
      const rv = (ai && ai.risk_verdict) || {};
      const rh = (rec && rec.rolling_health) || {};

      if (sub) sub.textContent = `截面日期 ${asof} (纽约时间) · 现役冻结策略 X16_THERM (US-50000-001 · 1.0x 零杠杆)`;
      if (kpis) {
        kpis.innerHTML = [
          { k: '真实含息总净值', v: `${fUsd(realEq)} (${fPct(realRet, 2)})`, c: realRet >= 0 ? '#dc2626' : '#16a34a' },
          { k: 'Alpaca 券商 / 在途分红', v: `${fUsd(eqBroker)} / +${fUsd(pendDiv)}`, c: '' },
          { k: '5因子牛熊温度计', v: `${thScore} · ${regime}`, c: /BULL/i.test(regime) ? '#dc2626' : '#16a34a' },
          { k: '模拟→实盘验收门控', v: `${rh.sessions_tracked ?? '—'}/20 日 · ${(rec && rec.health_status) || '—'}`, c: '#0284c7' },
        ].map(x => `<div class="dr-kpi"><div class="k">${esc(x.k)}</div><div class="v" style="${x.c ? 'color:' + x.c : ''}">${esc(x.v)}</div></div>`).join('');
      }

      const posLines = posList.length
        ? posList.map(p => {
            const stopStr = p.open_stop_price ? `GTC止损 $${Number(p.open_stop_price).toFixed(2)} (安全垫 ${p.stop_cushion_pct}%)` : (p.stop_policy || '现金等价物免止损');
            return `  • ${p.symbol} ${p.qty}股 (${Number(p.weight_pct || 0).toFixed(1)}%) | 现价 $${Number(p.current_price || 0).toFixed(2)} | 浮盈 ${fPct(p.unrealized_plpc, 2)} | ${stopStr}`;
          }).join('\n')
        : '  • 当前 100% 现金空仓观望';

      const top3Lines = top3.length
        ? top3.map((s, idx) => `  ${idx + 1}. ${s.id}: YTD ${fPct(s.ytd_return_pct, 2)} | 夏普 ${Number(s.ytd_sharpe || 0).toFixed(2)} | 回撤 ${fPct(s.ytd_mdd_pct, 2)}`).join('\n')
        : '  • 暂无赛马数据';

      const text = [
        `📊 【美股量化每日战报 · ${asof}】`,
        `━━━━━━━━━━━━━━━━━━━━━━━━━━━━`,
        `💰 1. 账户真实净值（含在途分红）`,
        `  • Alpaca 券商账面：${fUsd(eqBroker)}（现金 ${fUsd(acc.cash)}）`,
        `  • 在途除息分红：+${fUsd(pendDiv)}`,
        `  • 真实含息总净值：${fUsd(realEq)}（累计 ${fPct(realRet, 2)}）`,
        `  • 纸面↔券商对账：${(rec && rec.health_status) || '—'}（已验证 ${rh.sessions_tracked ?? '—'}/20 交易日，均滑点 ${rh.mean_slippage_bps ?? '—'} bps）`,
        ``,
        `🛡️ 2. 现役实仓与黑天鹅止损（X16_THERM · 1.0x 零杠杆）`,
        posLines,
        ``,
        `🌡️ 3. 宏观体制与 5 因子牛熊温度计`,
        `  • 综合评分：${thScore} → 档位：【${regime}】`,
        `  • SPY $${sig.spy_close ?? '—'} vs SMA200 $${sig.spy_sma200 ?? '—'} (${fPct(sig.spy_vs_sma200_pct, 2)}) | VIX ${sig.vix_latest ?? '—'} | 3M美债 ${sig.irx_pct ?? '—'}%`,
        ``,
        `🏁 4. 30 策略每日影子赛马（2026 YTD 夏普前三）`,
        top3Lines,
        `  • 现役 X16_THERM：YTD ${x16Race ? fPct(x16Race.ytd_return_pct, 2) : '—'} (SR ${x16Race ? Number(x16Race.ytd_sharpe || 0).toFixed(2) : '—'}) vs 标普 SPY ${fPct(spyRace.ytd_return_pct, 2)}`,
        ``,
        `🤖 5. 四角色 AI 投委会终审结论（${(ai && ai.asof_date) || asof}）`,
        `  • 模式：${cio.mode || '—'} | 置信度：${cio.confidence != null ? Math.round(cio.confidence * 100) + '%' : '—'} | 风控笼：${rv.checks_passed ?? '—'}/${rv.checks_total ?? 10} (${rv.status || '—'})`,
        `  • 终审纪要：${cio.thesis || '—'}`,
        `━━━━━━━━━━━━━━━━━━━━━━━━━━━━`,
        `🔗 看板直达：https://wijouyang-lab.github.io/us/`,
      ].join('\n');

      if (ta) ta.value = text;
      if (hint) hint.textContent = '✅ 已同步最新 6 路实盘与研究数据，点击右侧按钮一键复制。';
    }

    const openBtn = document.getElementById('dailyReportBtn');
    if (openBtn) {
      openBtn.onclick = () => {
        modal.classList.add('open');
        loadBattleReport();
      };
    }
    const refBtn = document.getElementById('drRefreshBtn');
    if (refBtn) refBtn.onclick = loadBattleReport;
    const copyBtn = document.getElementById('drCopyBtn');
    if (copyBtn) {
      copyBtn.onclick = () => {
        const ta = document.getElementById('drTextarea');
        const hint = document.getElementById('drCopyHint');
        if (!ta) return;
        const txt = ta.value || '';
        const ok = () => {
          copyBtn.textContent = '✅ 已复制战报';
          if (hint) hint.textContent = '✅ 战报已复制到剪贴板，可直接粘贴发送！';
          setTimeout(() => { copyBtn.textContent = '📋 一键复制战报'; }, 2400);
        };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(txt).then(ok).catch(() => { ta.select(); document.execCommand('copy'); ok(); });
        } else {
          ta.select(); document.execCommand('copy'); ok();
        }
      };
    }
  }

  function init() {
    mountThemeToggle();
    mountSystemTelemetryDock();
    mountDailyReportModal();
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
