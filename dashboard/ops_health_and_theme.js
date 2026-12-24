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
    html.dark-theme tr.active td { background: rgba(37,99,235,0.18) !important; }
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
    html.dark-theme .hm-pos { background: rgba(22,163,74,0.28) !important; color: #86efac !important; }
    html.dark-theme .hm-hi { background: rgba(22,163,74,0.45) !important; color: #bbf7d0 !important; }
    html.dark-theme .hm-neg { background: rgba(220,38,38,0.28) !important; color: #fca5a5 !important; }
    html.dark-theme .hm-lo { background: rgba(220,38,38,0.45) !important; color: #fecaca !important; }
    html.dark-theme .hm-flat { background: #1e293b !important; color: #94a3b8 !important; }

    #themeToggleBtn {
      display: inline-flex; align-items: center; gap: 5px; padding: 6px 12px;
      border-radius: 999px; border: 1px solid #334155; background: #0f172a; color: #f8fafc;
      font-size: 12px; font-weight: 700; cursor: pointer; white-space: nowrap;
      box-shadow: 0 2px 8px rgba(15,23,42,.18);
    }
    html.dark-theme #themeToggleBtn { background: #f8fafc !important; color: #0f172a !important; border-color: #cbd5e1 !important; }

    /* Collapsed System Telemetry Dock */
    #sysTelemetryWrap { position: relative; display: inline-flex; align-items: center; gap: 6px; margin-left: 6px; }
    #sysDockBtn {
      display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; border-radius: 999px;
      border: 1px solid rgba(148,163,184,.38); background: rgba(15,23,42,.86); color: #cbd5e1;
      font-size: 12px; font-weight: 700; cursor: pointer; white-space: nowrap; transition: all .2s;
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
  function fmtAge(tsStr) {
    if (!tsStr) return { txt: '未知', hours: 999 };
    const t = Date.parse(tsStr);
    if (!Number.isFinite(t)) return { txt: '未知', hours: 999 };
    const mins = Math.max(0, Math.round((Date.now() - t) / 60000));
    if (mins < 60) return { txt: mins + 'm前', hours: mins / 60 };
    const hrs = mins / 60;
    if (hrs < 48) return { txt: hrs.toFixed(1) + 'h前', hours: hrs };
    return { txt: (hrs / 24).toFixed(1) + '天前', hours: hrs };
  }

  function mountSystemTelemetryDock() {
    if (document.getElementById('sysTelemetryWrap')) return;

    // 1) Create collapsed trigger button + flashing red alarm beacon inside top nav bar
    const wrap = document.createElement('span');
    wrap.id = 'sysTelemetryWrap';
    wrap.innerHTML =
      '<button type="button" id="sysDockBtn" title="点击展开/收起全部自动化扫描与数据链路状态">🛰️ 系统状态 · 检测中 ▾</button>'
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
      + '<div id="sysRuntimeHost"></div>'
      + '<div id="sysProbesGrid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(168px,1fr));gap:8px"></div>';

    const anchor = document.getElementById('tabbar') || document.querySelector('header.top') || document.querySelector('.top');
    if (anchor && anchor.parentNode) {
      anchor.parentNode.insertBefore(drawer, anchor.nextSibling);
    } else {
      document.body.insertBefore(drawer, document.body.firstChild);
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

    // 3) Evaluate BOTH runtime workflows (SCAN / REVIEW) + 7 live JSON pipelines
    const probes = [
      { id: 'dash', name: '行情与看板', url: './dashboard/data/dashboard_data.json', warnH: 24, ts: d => d.generated_at || d.updated_at },
      { id: 'broker', name: 'Alpaca 模拟盘', url: './dashboard/data/broker_paper.json', warnH: 48, ts: d => d.generated_at,
        extraErr: d => (d.kill_switch && d.kill_switch.triggered) ? 'Kill Switch 触发' : '' },
      { id: 'race', name: '29 策略赛马', url: './dashboard/data/x11_shadow_race.json', warnH: 48, ts: d => d.generated_at },
      { id: 'sec', name: '行业与吸收率', url: './dashboard/data/sector_rotation.json', warnH: 48, ts: d => d.generated_at },
      { id: 'pol', name: '政策双语雷达', url: './dashboard/data/policy_radar.json', warnH: 24, ts: d => d.generated_at },
      { id: 'macro', name: '宏观与净流动性', url: './dashboard/data/macro_indicators.json', warnH: 48, ts: d => d.generated_at,
        note: d => (d.fed_net_liquidity && d.fed_net_liquidity.status === 'ok') ? 'FRED 正常' : '降级缓存' },
      { id: 'sm', name: 'SEC 13F/Form4', url: './dashboard/data/sec_smart_money.json', warnH: 72, ts: d => d.generated_at,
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

      const errN = probeResults.filter(r => r.state === 'err').length + rtFailed;
      const warnN = probeResults.filter(r => r.state === 'warn').length;
      const totalN = probeResults.length + rtTotal;
      const okN = Math.max(0, totalN - errN - warnN);
      const isOpen = drawer.classList.contains('open');
      const arrow = isOpen ? '▴' : '▾';

      if (dockBtn) {
        if (errN > 0) {
          dockBtn.classList.add('has-alert');
          dockBtn.textContent = `🛰️ 系统监控 ${okN}/${totalN} ${arrow}`;
        } else if (warnN > 0) {
          dockBtn.classList.remove('has-alert');
          dockBtn.textContent = `🟡 系统监控 ${okN}/${totalN} ${arrow}`;
        } else {
          dockBtn.classList.remove('has-alert');
          dockBtn.textContent = `🟢 系统监控 ${okN}/${totalN} ${arrow}`;
        }
      }
      if (beacon) {
        if (errN > 0) {
          beacon.textContent = `🚨 ${errN} 项失败警报`;
          beacon.classList.add('show');
        } else {
          beacon.classList.remove('show');
        }
      }
    }

    // Watch #scanStatus & #reviewStatus asynchronously hydrated by app.js
    if (typeof MutationObserver !== 'undefined') {
      ['scanStatus', 'reviewStatus'].forEach(id => {
        const el = document.getElementById(id);
        if (el) new MutationObserver(refreshDockBadge).observe(el, { childList: true, characterData: true, attributes: true, subtree: true });
      });
    }

    Promise.all(probes.map(p =>
      fetch(p.url + '?t=' + Date.now(), { cache: 'no-store' })
        .then(r => (r.ok ? r.json() : null))
        .then(d => {
          if (!d) return { id: p.id, name: p.name, ageTxt: '不可达', state: 'err', note: 'HTTP 失败' };
          const a = fmtAge(p.ts(d));
          const extra = p.extraErr ? p.extraErr(d) : '';
          const stale = a.hours > p.warnH;
          return {
            id: p.id,
            name: p.name,
            ageTxt: a.txt,
            state: extra ? 'err' : (stale ? 'warn' : 'ok'),
            note: extra || (p.note ? p.note(d) : (stale ? '超过刷新窗口' : '在线正常')),
          };
        })
        .catch(() => ({ id: p.id, name: p.name, ageTxt: '异常', state: 'err', note: '读取失败' }))
    )).then(results => {
      probeResults = results;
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

  function init() {
    mountThemeToggle();
    mountSystemTelemetryDock();
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
