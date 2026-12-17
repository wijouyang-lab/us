/* Shared Ops Heartbeat Strip & Institutional Dark/Light Terminal Theme Toggle
 * Loaded across index.html, strategy_lab.html, and performance.html.
 * Purely read-only UI telemetry & presentation; never modifies trading logic.
 */
(function () {
  'use strict';

  const THEME_KEY = 'invest_terminal_theme';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  // =========================================================================
  // 1. Institutional Dark Mode CSS + Toggle (persisted in localStorage)
  // =========================================================================
  const darkCss = `
    html.dark-theme, html.dark-theme body { background: #0b1120 !important; color: #e2e8f0 !important; }
    html.dark-theme .card, html.dark-theme .hero, html.dark-theme .kpi, html.dark-theme .gcard,
    html.dark-theme .pulse-card, html.dark-theme .note, html.dark-theme .macro-card,
    html.dark-theme details, html.dark-theme #opsHealthBar {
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
    html.dark-theme #fedNetLiquidityCard, html.dark-theme #kritzmanArBox > div,
    html.dark-theme #secSmartMoneyCard [style*="background:#ffffff"],
    html.dark-theme #policyRadarBody [style*="background:#ffffff"],
    html.dark-theme #macroRiskRadarBody [style*="background:#ffffff"],
    html.dark-theme #catalystBody [style*="background:#ffffff"],
    html.dark-theme #dailyBriefGrid > div {
      background: #0f172a !important; border-color: #1f2937 !important; color: #e2e8f0 !important;
    }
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

    // Mount cleanly inside existing nav/top bar on each page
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
  // 2. Ops Heartbeat & Pipeline Freshness Strip (index.html & performance.html)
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

  function mountOpsHealthStrip() {
    const path = (window.location.pathname || '').toLowerCase();
    if (path.indexOf('strategy_lab') >= 0) return;

    const rtStrip = document.getElementById('runtimeStrip');
    const isIndexWithRuntime = Boolean(rtStrip);

    // On performance.html (no #runtimeStrip), render the standalone #opsHealthBar.
    // On index.html, unify directly into #runtimeStrip (eliminating duplicate top status bars!).
    let bar = null;
    if (!isIndexWithRuntime) {
      if (document.getElementById('opsHealthBar')) return;
      const anchor = document.getElementById('tabbar') || document.getElementById('topTabBar') || document.querySelector('.top');
      if (!anchor || !anchor.parentNode) return;
      bar = document.createElement('details');
      bar.id = 'opsHealthBar';
      bar.style.cssText = 'max-width:1240px;margin:8px auto 10px;border:1px solid #e2e8f0;border-radius:11px;background:#ffffff;padding:7px 12px;font-size:12px;color:#334155';
      bar.innerHTML = '<summary id="opsHealthSum" style="cursor:pointer;list-style:none;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-weight:700">'
        + '<span>📡 全链路系统心跳：检测中…</span><span style="font-size:11px;color:#64748b">点击展开 7 条自动化链路详情 ▾</span></summary>'
        + '<div id="opsHealthGrid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:7px;margin-top:8px"></div>';
      anchor.parentNode.insertBefore(bar, anchor.nextSibling);
    }

    const probes = [
      { id: 'dash', name: '行情与看板', url: './dashboard/data/dashboard_data.json', warnH: 24, ts: d => d.generated_at || d.updated_at },
      { id: 'broker', name: 'Alpaca 模拟盘', url: './dashboard/data/broker_paper.json', warnH: 48, ts: d => d.generated_at },
      { id: 'race', name: '20 策略赛马', url: './dashboard/data/x11_shadow_race.json', warnH: 48, ts: d => d.generated_at },
      { id: 'sec', name: '行业与吸收率', url: './dashboard/data/sector_rotation.json', warnH: 48, ts: d => d.generated_at },
      { id: 'pol', name: '政策双语雷达', url: './dashboard/data/policy_radar.json', warnH: 24, ts: d => d.generated_at },
      { id: 'macro', name: '宏观与净流动性', url: './dashboard/data/macro_indicators.json', warnH: 48, ts: d => d.generated_at, note: d => (d.fed_net_liquidity && d.fed_net_liquidity.status === 'ok') ? 'FRED 正常' : '降级缓存' },
      { id: 'sm', name: 'SEC 13F/Form4', url: './dashboard/data/sec_smart_money.json', warnH: 72, ts: d => d.generated_at, note: d => `${(d.institutions_13f || []).length}家13F · ${(d.form4_insiders || []).length}笔F4` },
    ];

    Promise.all(probes.map(p =>
      fetch(p.url + '?t=' + Date.now(), { cache: 'no-store' })
        .then(r => (r.ok ? r.json() : null))
        .then(d => {
          if (!d) return { id: p.id, name: p.name, ok: false, ageTxt: '不可达', state: 'err', note: 'HTTP 失败' };
          const a = fmtAge(p.ts(d));
          const stale = a.hours > p.warnH;
          return {
            id: p.id,
            name: p.name,
            ok: !stale,
            ageTxt: a.txt,
            state: stale ? 'warn' : 'ok',
            note: p.note ? p.note(d) : (stale ? '超过刷新窗口' : '在线正常'),
          };
        })
        .catch(() => ({ id: p.id, name: p.name, ok: false, ageTxt: '异常', state: 'err', note: '读取失败' }))
    )).then(results => {
      const okN = results.filter(r => r.state === 'ok').length;
      const warnN = results.filter(r => r.state === 'warn').length;
      const errN = results.filter(r => r.state === 'err').length;
      const dot = errN > 0 ? '🔴' : (warnN > 0 ? '🟡' : '🟢');

      if (rtStrip && !rtStrip.querySelector('[data-extra-rt]')) {
        const byId = Object.fromEntries(results.map(r => [r.id, r]));
        const extraSpecs = [
          { key: 'broker', label: 'ALPACA', r: byId.broker },
          { key: 'dash', label: '行情刷新', r: byId.dash },
          { key: 'race', label: '20 策略赛马', r: byId.race },
          { key: 'macro', label: '宏观/政策/SEC', r: byId.macro },
        ];
        extraSpecs.forEach(sp => {
          if (!sp.r) return;
          const ok = sp.r.state === 'ok';
          const warn = sp.r.state === 'warn';
          const stTxt = ok ? '成功' : (warn ? '偏旧' : '异常');
          const stCls = ok ? 'ok' : (warn ? 'warn' : 'err');
          const div = document.createElement('div');
          div.className = 'rt-item';
          div.setAttribute('data-extra-rt', sp.key);
          div.innerHTML = `<div class="rt-line"><span class="rt-name">${esc(sp.label)}</span>`
            + `<span class="rt-status ${stCls}">${stTxt}</span></div>`
            + `<div class="rt-line"><span class="rt-val">${esc(sp.r.ageTxt)} · ${esc(sp.r.note)}</span></div>`;
          rtStrip.appendChild(div);
        });
        // Add compact expandable full-7-pipeline drawer button inside #runtimeStrip
        const detailToggle = document.createElement('details');
        detailToggle.id = 'opsHealthDrawer';
        detailToggle.style.cssText = 'flex:1 1 100%;margin-top:4px;border-top:1px dashed rgba(148,163,184,0.35);padding-top:4px;font-size:11.5px';
        detailToggle.innerHTML = `<summary style="cursor:pointer;list-style:none;display:flex;justify-content:space-between;align-items:center;color:#64748b;font-weight:700">`
          + `<span>${dot} 全链路心跳：${okN}/${results.length} 正常</span><span style="color:#2563eb">展开 7 条链路明细 ▾</span></summary>`
          + `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:6px;margin-top:6px">`
          + results.map(r => {
            const col = r.state === 'ok' ? '#16a34a' : (r.state === 'warn' ? '#d97706' : '#dc2626');
            const bg = r.state === 'ok' ? 'rgba(22,163,74,0.08)' : (r.state === 'warn' ? 'rgba(217,119,6,0.10)' : 'rgba(220,38,38,0.10)');
            return `<div style="border:1px solid ${col}44;background:${bg};border-radius:7px;padding:5px 8px">`
              + `<div style="display:flex;justify-content:space-between;font-weight:700;font-size:11px"><span>${esc(r.name)}</span><span style="color:${col}">${esc(r.ageTxt)}</span></div>`
              + `<div style="font-size:10px;color:#64748b;margin-top:1px">${esc(r.note)}</div></div>`;
          }).join('') + `</div>`;
        rtStrip.appendChild(detailToggle);
      }

      const sumEl = document.getElementById('opsHealthSum');
      const gridEl = document.getElementById('opsHealthGrid');
      if (sumEl) {
        const inlinePills = results.map(r => {
          const ic = r.state === 'ok' ? '🟢' : (r.state === 'warn' ? '🟡' : '🔴');
          return `<span style="font-size:11px;font-weight:600;color:#64748b">${ic} ${esc(r.name)} ${esc(r.ageTxt)}</span>`;
        }).join(' · ');
        sumEl.innerHTML = `<span>${dot} 全链路系统心跳：<strong>${okN}/${results.length}</strong> 正常${warnN ? ` · ${warnN} 偏旧` : ''}${errN ? ` · ${errN} 异常` : ''}</span>`
          + `<span style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">${inlinePills} <span style="color:#2563eb;font-size:11px">详情 ▾</span></span>`;
      }
      if (gridEl) {
        gridEl.innerHTML = results.map(r => {
          const col = r.state === 'ok' ? '#16a34a' : (r.state === 'warn' ? '#d97706' : '#dc2626');
          const bg = r.state === 'ok' ? 'rgba(22,163,74,0.08)' : (r.state === 'warn' ? 'rgba(217,119,6,0.10)' : 'rgba(220,38,38,0.10)');
          return `<div style="border:1px solid ${col}44;background:${bg};border-radius:8px;padding:7px 9px">`
            + `<div style="display:flex;justify-content:space-between;font-weight:700;font-size:11.5px"><span>${esc(r.name)}</span><span style="color:${col}">${esc(r.ageTxt)}</span></div>`
            + `<div style="font-size:10.5px;color:#64748b;margin-top:2px">${esc(r.note)}</div></div>`;
        }).join('');
      }
    });
  }

  function init() {
    mountThemeToggle();
    mountOpsHealthStrip();
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
