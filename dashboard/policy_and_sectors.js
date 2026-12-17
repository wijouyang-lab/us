/* Render dedicated US Sector Rotation Heatmap (🌍 宏观与行业) & US Policy / Fed Radar (🏛️ 政策与央行).
 * Strictly read-only dashboard panels; never alters trading logic.
 */
(function () {
  'use strict';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmtPct = v => (v === null || v === undefined || !Number.isFinite(Number(v)))
    ? '—'
    : ((Number(v) >= 0 ? '+' : '') + Number(v).toFixed(2) + '%');

  function heatColor(v) {
    if (v === null || v === undefined || !Number.isFinite(Number(v))) return { bg: '#f8fafc', fg: '#475569', bd: '#e2e8f0' };
    const n = Number(v);
    if (n >= 6) return { bg: '#bbf7d0', fg: '#14532d', bd: '#4ade80' };
    if (n >= 2) return { bg: '#dcfce7', fg: '#166534', bd: '#86efac' };
    if (n > 0) return { bg: '#f0fdf4', fg: '#15803d', bd: '#bbf7d0' };
    if (n <= -6) return { bg: '#fecaca', fg: '#7f1d1d', bd: '#f87171' };
    if (n <= -2) return { bg: '#fee2e2', fg: '#991b1b', bd: '#fca5a5' };
    return { bg: '#fef2f2', fg: '#b91c1c', bd: '#fecaca' };
  }

  // =========================================================================
  // 1. US 10-Sector Rotation Heatmap (dashboard/data/sector_rotation.json)
  // =========================================================================
  fetch('./dashboard/data/sector_rotation.json?t=' + Date.now(), { cache: 'no-store' })
    .then(r => (r.ok ? r.json() : null))
    .then(d => {
      const body = document.getElementById('sectorRotBody');
      const sub = document.getElementById('sectorRotSub');
      if (!body || !d || !Array.isArray(d.sectors) || !d.sectors.length) return;

      const sm = d.summary || {};
      const spy = d.spy_benchmark || {};
      const rotCol = sm.rotation_regime === 'defensive_rotation'
        ? { bg: '#fee2e2', fg: '#991b1b' }
        : (sm.rotation_regime === 'cyclical_offense' ? { bg: '#dcfce7', fg: '#166534' } : { bg: '#eff6ff', fg: '#1e40af' });

      if (sub) {
        sub.textContent = `截至 ${d.asof_date || '—'} · 站上200日年线 ${sm.above_sma200_count ?? '—'}/${sm.sectors_count || 10} 行业 · 基准 SPY 63日 ${fmtPct(spy.ret_63d_pct)}`;
      }

      let activeHorizon = 'ret_63d_pct';
      const horizonLabels = {
        ret_1d_pct: '1日',
        ret_5d_pct: '5日',
        ret_20d_pct: '20日',
        ret_63d_pct: '63日(一季)',
        ytd_pct: '年初至今 YTD',
      };

      function renderSector() {
        const list = d.sectors.slice().sort((a, b) => Number(b[activeHorizon] ?? -999) - Number(a[activeHorizon] ?? -999));
        const pillsHtml = Object.entries(horizonLabels).map(([k, lbl]) => {
          const on = k === activeHorizon;
          return `<button type="button" data-h="${k}" style="padding:4px 10px;border-radius:999px;border:1px solid ${on ? '#0f172a' : '#cbd5e1'};background:${on ? '#0f172a' : '#ffffff'};color:${on ? '#ffffff' : '#334155'};font-size:11.5px;font-weight:700;cursor:pointer">${lbl}</button>`;
        }).join('');

        const tilesHtml = list.map(s => {
          const val = s[activeHorizon];
          const hc = heatColor(val);
          const grpBadge = s.group === 'defensive' ? '防御' : '周期';
          const trIcon = s.above_sma200 ? '🟢 年线上' : '🔻 年线下';
          return `<div style="padding:10px 11px;border-radius:10px;border:1px solid ${hc.bd};background:${hc.bg};color:${hc.fg};min-width:0">`
            + `<div style="display:flex;justify-content:space-between;align-items:center;gap:4px;font-size:11px;opacity:.9"><strong>${esc(s.ticker)}</strong><span>${grpBadge}</span></div>`
            + `<div style="font-size:12px;font-weight:700;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(s.name_zh)}</div>`
            + `<div style="font-size:17px;font-weight:900;margin-top:4px;font-variant-numeric:tabular-nums">${fmtPct(val)}</div>`
            + `<div style="font-size:10.5px;margin-top:3px;display:flex;justify-content:space-between;opacity:.88"><span>$${Number(s.close || 0).toFixed(2)}</span><span>${trIcon}</span></div>`
            + `</div>`;
        }).join('');

        const rowsHtml = list.map(s => {
          const cStyle = v => Number(v) >= 0 ? 'color:#166534;font-weight:700' : 'color:#b91c1c;font-weight:700';
          return `<tr>`
            + `<td><strong>${esc(s.ticker)}</strong> <span style="color:#64748b;font-size:11px">${esc(s.name_zh)}</span></td>`
            + `<td><span style="padding:2px 7px;border-radius:999px;font-size:10.5px;font-weight:700;background:${s.group === 'defensive' ? '#e0f2fe' : '#fef3c7'};color:${s.group === 'defensive' ? '#075985' : '#92400e'}">${s.group === 'defensive' ? '防御' : '周期'}</span></td>`
            + `<td style="text-align:right;font-weight:600">$${Number(s.close || 0).toFixed(2)}</td>`
            + `<td style="text-align:right;${cStyle(s.ret_1d_pct)}">${fmtPct(s.ret_1d_pct)}</td>`
            + `<td style="text-align:right;${cStyle(s.ret_5d_pct)}">${fmtPct(s.ret_5d_pct)}</td>`
            + `<td style="text-align:right;${cStyle(s.ret_20d_pct)}">${fmtPct(s.ret_20d_pct)}</td>`
            + `<td style="text-align:right;${cStyle(s.ret_63d_pct)}">${fmtPct(s.ret_63d_pct)}</td>`
            + `<td style="text-align:right;${cStyle(s.rel_spy_63d_pct)}">${fmtPct(s.rel_spy_63d_pct)}</td>`
            + `<td style="text-align:right;${cStyle(s.ytd_pct)}">${fmtPct(s.ytd_pct)}</td>`
            + `<td style="text-align:right;font-size:11px;color:${s.above_sma200 ? '#166534' : '#b91c1c'};font-weight:700">${s.above_sma200 ? '🟢' : '🔴'} ${fmtPct(s.vs_sma200_pct)}</td>`
            + `</tr>`;
        }).join('');

        body.innerHTML =
          `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px">`
          + `<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">`
          + `<span style="padding:3px 10px;border-radius:999px;font-size:11.5px;font-weight:800;background:${rotCol.bg};color:${rotCol.fg}">${esc(sm.rotation_label_zh || '行业轮动')}</span>`
          + `<span style="font-size:12px;color:#334155">防御 vs 周期 63日差：<strong>${fmtPct(sm.def_vs_cyc_63d_pct)}</strong> · 领涨 <strong>${esc(sm.top_leader || '—')}</strong> / 领跌 <strong>${esc(sm.top_laggard || '—')}</strong></span>`
          + `</div>`
          + `<div id="secHorizonBar" style="display:flex;gap:5px;flex-wrap:wrap">${pillsHtml}</div>`
          + `</div>`
          + `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:8px;margin-bottom:12px">${tilesHtml}</div>`
          + `<details style="border:1px solid #e2e8f0;border-radius:10px;background:#ffffff;overflow:hidden">`
          + `<summary style="cursor:pointer;padding:8px 12px;background:#f8fafc;font-size:12px;font-weight:700;color:#0f172a;list-style:none">📋 展开 10 大行业多周期强弱明细表（vs 标普 SPY 相对收益）▾</summary>`
          + `<div style="overflow-x:auto;padding:8px 10px"><table class="mom-tbl" style="width:100%;font-size:12px"><thead><tr>`
          + `<th>行业 ETF</th><th>风格</th><th style="text-align:right">收盘价</th><th style="text-align:right">1日</th><th style="text-align:right">5日</th><th style="text-align:right">20日</th><th style="text-align:right">63日</th><th style="text-align:right">相对SPY(63日)</th><th style="text-align:right">YTD</th><th style="text-align:right">距200日年线</th>`
          + `</tr></thead><tbody>${rowsHtml}</tbody></table></div></details>`;

        body.querySelectorAll('#secHorizonBar button').forEach(btn => {
          btn.onclick = () => { activeHorizon = btn.getAttribute('data-h') || 'ret_63d_pct'; renderSector(); };
        });
      }

      renderSector();
    })
    .catch(() => {});

  // =========================================================================
  // 2. US Policy & Central Bank Radar (dashboard/data/policy_radar.json)
  // =========================================================================
  Promise.all([
    fetch('./dashboard/data/policy_radar.json?t=' + Date.now(), { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null),
    fetch('./dashboard/data/macro_indicators.json?t=' + Date.now(), { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null),
  ]).then(([pr, mi]) => {
    const body = document.getElementById('policyRadarBody');
    const sub = document.getElementById('policyRadarSub');
    if (!body || !pr) return;

    const items = Array.isArray(pr.items) ? pr.items : [];
    const fomc = pr.fomc || {};
    const fl = mi && mi.fed_net_liquidity && mi.fed_net_liquidity.latest ? mi.fed_net_liquidity : null;
    if (sub) {
      sub.textContent = `更新 ${(pr.generated_at || '').replace('T', ' ').slice(0, 16)} UTC · 共 ${items.length} 条官方与政策动态 · 只读监控`;
    }

    const catDefs = [
      { id: 'all', lbl: `全部 (${items.length})` },
      { id: 'fed_monetary', lbl: `🏦 美联储决议 (${items.filter(x => x.category === 'fed_monetary').length})` },
      { id: 'fed_speeches', lbl: `🎙️ 联储官员讲话 (${items.filter(x => x.category === 'fed_speeches').length})` },
      { id: 'whitehouse_tariff', lbl: `🏛️ 白宫/财政/关税 (${items.filter(x => x.category === 'whitehouse_tariff').length})` },
      { id: 'sec_regulatory', lbl: `⚖️ SEC 监管 (${items.filter(x => x.category === 'sec_regulatory').length})` },
    ];
    let activeCat = 'all';

    const kpiHtml = `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin-bottom:12px">`
      + `<div style="padding:10px 12px;border-radius:10px;border:1px solid #bfdbfe;background:#eff6ff">`
      + `<div style="font-size:11px;color:#1e40af;font-weight:700">📅 下次 FOMC 利率决议</div>`
      + `<div style="font-size:17px;font-weight:900;color:#0f172a;margin-top:2px">${esc(fomc.next_date || '—')} <span style="font-size:12px;color:#2563eb">(剩 ${fomc.days_until ?? '—'} 天)</span></div>`
      + `<div style="font-size:11px;color:#475569;margin-top:2px">${fomc.has_dot_plot_sep ? '⭐ 含季度点阵图 SEP 与经济预测' : '常规议息会议'} · 上次 ${esc(fomc.prev_date || '—')}</div>`
      + `</div>`
      + `<div style="padding:10px 12px;border-radius:10px;border:1px solid #bae6fd;background:#f0f9ff">`
      + `<div style="font-size:11px;color:#0369a1;font-weight:700">💧 美联储净流动性（WALCL−TGA−RRP）</div>`
      + `<div style="font-size:17px;font-weight:900;color:#0f172a;margin-top:2px">${fl ? ('$' + Number(fl.latest.net_liquidity_t).toFixed(3) + 'T') : '—'}</div>`
      + `<div style="font-size:11px;color:#475569;margin-top:2px">${fl ? ('4周 ' + (Number(fl.latest.chg_4w_b) >= 0 ? '+$' : '-$') + Math.abs(Number(fl.latest.chg_4w_b)).toFixed(0) + 'B · 截至 ' + esc(fl.asof_date)) : '等待 FRED 周频更新'}</div>`
      + `</div>`
      + `<div style="padding:10px 12px;border-radius:10px;border:1px solid #e2e8f0;background:#f8fafc">`
      + `<div style="font-size:11px;color:#475569;font-weight:700">📡 官方直连政策主题分布</div>`
      + `<div style="display:flex;gap:5px;flex-wrap:wrap;margin-top:5px">`
      + Object.entries(pr.tag_counts || {}).sort((a, b) => b[1] - a[1]).slice(0, 5).map(([k, v]) => `<span style="padding:2px 7px;border-radius:999px;font-size:10.5px;font-weight:700;background:#ffffff;border:1px solid #cbd5e1;color:#334155">${esc(k)} ${v}</span>`).join('')
      + `</div></div>`
      + `</div>`;

    function renderPolicy() {
      const filtered = activeCat === 'all' ? items : items.filter(x => x.category === activeCat);
      const filterBar = catDefs.map(c => {
        const on = c.id === activeCat;
        return `<button type="button" data-cat="${c.id}" style="padding:5px 11px;border-radius:999px;border:1px solid ${on ? '#2563eb' : '#cbd5e1'};background:${on ? '#2563eb' : '#ffffff'};color:${on ? '#ffffff' : '#334155'};font-size:11.5px;font-weight:700;cursor:pointer">${esc(c.lbl)}</button>`;
      }).join('');

      const listHtml = filtered.slice(0, 30).map(it => {
        const tagBadges = (it.tags || []).map(tg => `<span style="padding:1px 7px;border-radius:999px;font-size:10px;font-weight:700;background:#f1f5f9;color:#334155">${esc(tg)}</span>`).join(' ');
        const titleHtml = it.url
          ? `<a href="${esc(it.url)}" target="_blank" rel="noopener noreferrer" style="color:#0f172a;text-decoration:none;font-weight:700;font-size:13px">${esc(it.title)} ↗</a>`
          : `<strong style="color:#0f172a;font-size:13px">${esc(it.title)}</strong>`;
        return `<div style="padding:10px 12px;border-bottom:1px solid #eef2f6">`
          + `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:3px">`
          + `<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap"><span style="font-size:11px;font-weight:700;color:#2563eb">${esc(it.source_label)}</span> ${tagBadges}</div>`
          + `<span style="font-size:11px;color:#64748b">${esc(it.date || '')}${it.publisher && it.publisher !== it.source_label ? (' · ' + esc(it.publisher)) : ''}</span>`
          + `</div>`
          + `<div>${titleHtml}</div>`
          + (it.summary ? `<div style="font-size:11.5px;color:#64748b;margin-top:3px;line-height:1.45">${esc(it.summary)}</div>` : '')
          + `</div>`;
      }).join('');

      body.innerHTML = kpiHtml
        + `<div id="policyFilterBar" style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">${filterBar}</div>`
        + `<div style="border:1px solid #e2e8f0;border-radius:10px;background:#ffffff;overflow:hidden">${listHtml || '<div style="padding:14px;color:#64748b">当前分类暂无记录。</div>'}</div>`;

      body.querySelectorAll('#policyFilterBar button').forEach(btn => {
        btn.onclick = () => { activeCat = btn.getAttribute('data-cat') || 'all'; renderPolicy(); };
      });
    }

    renderPolicy();
  });
})();
