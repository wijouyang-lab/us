/* Render US Sector Rotation Heatmap + Kritzman Absorption Ratio + S&P 500 Leaders Radar (🌍 宏观与行业)
 * and Bilingual US Policy & Central Bank Radar (🏛️ 政策与央行).
 * Strictly read-only dashboard panels; never alters X16_THERM trading logic.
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
  // 1. US 10/11-Sector Rotation Heatmap + AI Sector & Options Deep Research + Kritzman AR
  // =========================================================================
  Promise.all([
    fetch('./dashboard/data/sector_rotation.json?t=' + Date.now(), { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null),
    fetch('./dashboard/data/ai_sector_stock_research.json?t=' + Date.now(), { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null),
    fetch('./dashboard/data/options_intel.json?t=' + Date.now(), { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null),
  ]).then(([d, aiRes, optIntel]) => {
      if (aiRes) window.__AI_RESEARCH_DATA = aiRes;
      if (optIntel) window.__OPTIONS_INTEL_DATA = optIntel;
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
      let viewMode = 'cards'; // 'cards' | 'treemap'
      const sp500WeightMap = {
        XLK: 31.5, XLF: 13.8, XLV: 11.4, XLY: 10.5, XLI: 8.8,
        XLP: 5.9, XLE: 3.6, XLU: 2.5, XLB: 2.2, XLRE: 2.3, XLC: 8.5,
      };
      const horizonLabels = {
        ret_1d_pct: '1日',
        ret_5d_pct: '5日',
        ret_20d_pct: '20日',
        ret_63d_pct: '63日(一季)',
        ytd_pct: '年初至今 YTD',
      };

      function finvizColor(v) {
        if (v === null || v === undefined || !Number.isFinite(Number(v))) return { bg: '#64748b', fg: '#ffffff' };
        const n = Number(v);
        if (n >= 8) return { bg: '#15803d', fg: '#ffffff' };
        if (n >= 3) return { bg: '#16a34a', fg: '#ffffff' };
        if (n > 0) return { bg: '#22c55e', fg: '#ffffff' };
        if (n <= -8) return { bg: '#991b1b', fg: '#ffffff' };
        if (n <= -3) return { bg: '#dc2626', fg: '#ffffff' };
        return { bg: '#ef4444', fg: '#ffffff' };
      }

      function renderSector() {
        const list = d.sectors.slice().sort((a, b) => Number(b[activeHorizon] ?? -999) - Number(a[activeHorizon] ?? -999));
        const pillsHtml = Object.entries(horizonLabels).map(([k, lbl]) => {
          const on = k === activeHorizon;
          return `<button type="button" data-h="${k}" style="padding:4px 10px;border-radius:999px;border:1px solid ${on ? '#0f172a' : '#cbd5e1'};background:${on ? '#0f172a' : '#ffffff'};color:${on ? '#ffffff' : '#334155'};font-size:11.5px;font-weight:700;cursor:pointer">${lbl}</button>`;
        }).join('');
        const vmBtn = (m, lbl) => {
          const on = m === viewMode;
          return `<button type="button" data-vm="${m}" style="padding:4px 10px;border-radius:999px;border:1px solid ${on ? '#2563eb' : '#cbd5e1'};background:${on ? '#2563eb' : '#ffffff'};color:${on ? '#ffffff' : '#334155'};font-size:11.5px;font-weight:700;cursor:pointer">${lbl}</button>`;
        };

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

        // Finviz-style proportional market-cap Treemap (flex-wrap weighted blocks)
        const byWt = d.sectors.slice().sort((a, b) => (sp500WeightMap[b.ticker] || 4) - (sp500WeightMap[a.ticker] || 4));
        const treemapHtml = `<div style="display:flex;flex-wrap:wrap;gap:4px;background:#0f172a;padding:6px;border-radius:10px;margin-bottom:12px">`
          + byWt.map(s => {
            const wt = sp500WeightMap[s.ticker] || 4.0;
            const fc = finvizColor(s[activeHorizon]);
            const basis = Math.max(13, Math.min(44, wt * 1.45));
            const minH = wt >= 11 ? 104 : (wt >= 6 ? 86 : 74);
            return `<div title="${esc(s.name_zh)} (${esc(s.ticker)}) · 权重约 ${wt}% · 20日 ${fmtPct(s.ret_20d_pct)} · 63日 ${fmtPct(s.ret_63d_pct)}" `
              + `style="flex:${wt.toFixed(1)} 1 ${basis.toFixed(0)}%;min-height:${minH}px;padding:10px;border-radius:6px;background:${fc.bg};color:${fc.fg};display:flex;flex-direction:column;justify-content:space-between;box-sizing:border-box">`
              + `<div style="display:flex;justify-content:space-between;align-items:baseline;gap:4px"><strong style="font-size:${wt >= 11 ? '16px' : '13px'}">${esc(s.ticker)}</strong><span style="font-size:10px;opacity:.88">~${wt.toFixed(0)}%</span></div>`
              + `<div style="font-size:11.5px;font-weight:700;opacity:.95">${esc(s.name_zh)}</div>`
              + `<div style="font-size:${wt >= 11 ? '19px' : '15px'};font-weight:900;font-variant-numeric:tabular-nums">${fmtPct(s[activeHorizon])}</div>`
              + `</div>`;
          }).join('') + `</div>`;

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
          + `<div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">`
          + `<div id="secViewBar" style="display:flex;gap:4px">${vmBtn('cards', '🧱 热力卡片')}${vmBtn('treemap', '🗺️ Finviz 树图')}</div>`
          + `<div id="secHorizonBar" style="display:flex;gap:5px;flex-wrap:wrap">${pillsHtml}</div>`
          + `</div></div>`
          + (viewMode === 'treemap' ? treemapHtml : `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:8px;margin-bottom:12px">${tilesHtml}</div>`)
          + `<details style="border:1px solid #e2e8f0;border-radius:10px;background:#ffffff;overflow:hidden">`
          + `<summary style="cursor:pointer;padding:8px 12px;background:#f8fafc;font-size:12px;font-weight:700;color:#0f172a;list-style:none">📋 展开 10 大行业多周期强弱明细表（vs 标普 SPY 相对收益）▾</summary>`
          + `<div style="overflow-x:auto;padding:8px 10px"><table class="mom-tbl" style="width:100%;font-size:12px"><thead><tr>`
          + `<th>行业 ETF</th><th>风格</th><th style="text-align:right">收盘价</th><th style="text-align:right">1日</th><th style="text-align:right">5日</th><th style="text-align:right">20日</th><th style="text-align:right">63日</th><th style="text-align:right">相对SPY(63日)</th><th style="text-align:right">YTD</th><th style="text-align:right">距200日年线</th>`
          + `</tr></thead><tbody>${rowsHtml}</tbody></table></div></details>`
          + renderAiSectorOptionsResearch(aiRes, optIntel);

        body.querySelectorAll('#secHorizonBar button').forEach(btn => {
          btn.onclick = () => { activeHorizon = btn.getAttribute('data-h') || 'ret_63d_pct'; renderSector(); };
        });
        body.querySelectorAll('#secViewBar button').forEach(btn => {
          btn.onclick = () => { viewMode = btn.getAttribute('data-vm') || 'cards'; renderSector(); };
        });
      }

      function renderAiSectorOptionsResearch(res, opt) {
        if (!res || !Array.isArray(res.sectors) || !res.sectors.length) return '';
        const pulse = res.market_options_pulse || (opt && opt.summary) || {};
        const opex = res.opex || (opt && opt.opex) || {};
        const ratingBadge = (code, zh) => {
          const map = {
            OVERWEIGHT: 'background:#dcfce7;color:#166534;border:1px solid #86efac',
            NEUTRAL: 'background:#e0f2fe;color:#075985;border:1px solid #7dd3fc',
            UNDERWEIGHT: 'background:#fef3c7;color:#92400e;border:1px solid #fcd34d',
            AVOID: 'background:#fee2e2;color:#991b1b;border:1px solid #fca5a5',
          };
          return `<span class="ai-res-badge" style="padding:2px 8px;border-radius:999px;font-size:10.5px;font-weight:800;${map[code] || map.NEUTRAL}">${esc(zh)}</span>`;
        };
        const spyPulseHtml = pulse.spy_atm_iv_pct != null
          ? `<div class="ai-opt-pulse" style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding:8px 11px;border-radius:9px;background:#eff6ff;border:1px solid #bfdbfe;font-size:11.5px;margin-bottom:10px;color:#0f172a">`
            + `<strong>🎯 期权结构脉冲（只读）：</strong>`
            + `<span>SPY IV <strong>${pulse.spy_atm_iv_pct}%</strong> · PCR(OI) <strong>${pulse.spy_pcr_oi ?? '—'}</strong> · Skew <strong>${pulse.spy_iv_skew_pct != null ? (pulse.spy_iv_skew_pct >= 0 ? '+' : '') + pulse.spy_iv_skew_pct + '%' : '—'}</strong></span>`
            + `<span>Put Wall <strong>$${pulse.spy_put_wall ?? '—'}</strong> / Max Pain <strong>$${pulse.spy_max_pain ?? '—'}</strong> / Call Wall <strong>$${pulse.spy_call_wall ?? '—'}</strong></span>`
            + (opex.opex_note_zh ? `<span style="color:${opex.is_opex_week ? '#b91c1c' : '#475569'};font-weight:700">${esc(opex.opex_note_zh)}</span>` : '')
            + `</div>`
          : '';
        const secCards = res.sectors.map(s => {
          const nc = s.news_catalyst || {};
          const os = s.options_snapshot || null;
          const newsPill = (nc.bullish_count || nc.bearish_count)
            ? `<span style="font-size:11px;font-weight:700;color:${nc.net_score > 0 ? '#15803d' : (nc.net_score < 0 ? '#b91c1c' : '#64748b')}">📰 新闻 🟢${nc.bullish_count || 0} / 🔴${nc.bearish_count || 0}</span>`
            : '<span style="font-size:11px;color:#64748b">📰 新闻中性</span>';
          const optLine = os
            ? `IV ${os.atm_iv_pct ?? '—'}% (±${os.implied_move_pct ?? '—'}%) · PCR ${os.pcr_oi ?? '—'} · Skew ${os.iv_skew_pct != null ? (os.iv_skew_pct >= 0 ? '+' : '') + os.iv_skew_pct + '%' : '—'} · Wall $${os.put_wall ?? '—'}/$${os.call_wall ?? '—'}`
            : '期权数据待刷新';
          const pl = s.pillars || {};
          return `<div class="ai-sec-card" style="padding:10px 12px;border-radius:10px;border:1px solid #e2e8f0;background:#ffffff">`
            + `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:5px">`
            + `<div><strong style="font-size:13.5px">${esc(s.ticker)} · ${esc(s.name_zh)}</strong> <span style="font-size:11px;color:#64748b">综合 ${s.composite_score}分</span></div>`
            + `<div style="display:flex;gap:5px;align-items:center;flex-wrap:wrap">${ratingBadge(s.rating, s.rating_zh)}<span style="font-size:10.5px;padding:2px 7px;border-radius:999px;background:#f1f5f9;color:#334155;font-weight:700">${esc(s.resonance_tag)}</span></div>`
            + `</div>`
            + `<div style="display:flex;flex-wrap:wrap;gap:8px;font-size:11px;color:#475569;margin-bottom:5px">`
            + `<span>趋势 ${pl.trend} · 宏观 ${pl.macro} · 期权 ${pl.options} · 新闻 ${pl.news}</span>${newsPill}</div>`
            + `<div style="font-size:11.5px;color:#0369a1;font-weight:600;margin-bottom:4px">🎯 期权结构：${esc(optLine)}</div>`
            + `<div style="font-size:11.5px;color:#166534;margin-bottom:3px">🟢 <strong>多头逻辑：</strong>${esc(s.bull_thesis_zh)}</div>`
            + `<div style="font-size:11.5px;color:#991b1b">🔴 <strong>空头与期权风险：</strong>${esc(s.bear_risk_zh)}</div>`
            + (s.ai_analyst_note ? `<div style="font-size:11.5px;color:#4338ca;margin-top:4px;font-weight:600">🤖 首席策略师点评：${esc(s.ai_analyst_note)}</div>` : '')
            + `</div>`;
        }).join('');
        return `<div id="aiSectorResearchBox" style="margin-top:12px;border:1px solid #cbd5e1;border-radius:12px;background:#f8fafc;padding:12px 14px">`
          + `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">`
          + `<strong style="font-size:13.5px;color:#0f172a">🤖 AI 行业 ETF &amp; 期权结构深度研报（量价 × 桥水四象限 × 新闻催化 × 期权 Gamma/Skew）</strong>`
          + `<span style="font-size:11px;color:#64748b">引擎：${esc(res.analyst_engine || 'quant')} · 象限：${esc(res.macro_quadrant || '—')}</span>`
          + `</div>`
          + `<div style="font-size:12.5px;line-height:1.6;color:#1e293b;margin-bottom:10px;padding:9px 11px;border-radius:9px;background:#ffffff;border-left:3px solid #2563eb">${esc(res.executive_brief_zh || '')}</div>`
          + spyPulseHtml
          + `<details open><summary style="cursor:pointer;font-size:12px;font-weight:700;color:#0f172a;margin-bottom:8px">📊 展开 / 收起全部 ${res.sectors.length} 个行业 ETF 四维深度研报卡片（点击上方标普个股可查个股期权+AI研报）▾</summary>`
          + `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:10px">${secCards}</div>`
          + `</details></div>`;
      }

      renderSector();

      // Kritzman Cross-Asset Absorption Ratio SVG Telemetry Card
      const arBox = document.getElementById('kritzmanArBox');
      const ar = d.absorption_ratio;
      if (arBox && ar && ar.status === 'ok' && ar.latest && Array.isArray(ar.series) && ar.series.length >= 2) {
        const lt = ar.latest;
        const pts = ar.series;
        const vals = pts.map(p => Number(p.ar_pct)).filter(v => Number.isFinite(v));
        let mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals);
        const pad = Math.max(1.5, (mx - mn) * 0.18);
        mn -= pad; mx += pad;
        const W = 640, H = 96, pl = 44, pr = 12, pt = 10, pb = 20, pw = W - pl - pr, ph = H - pt - pb;
        const xOf = i => pl + (i / Math.max(1, pts.length - 1)) * pw;
        const yOf = v => pt + ph - ((v - mn) / Math.max(1e-6, mx - mn)) * ph;
        const lineD = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${yOf(Number(p.ar_pct)).toFixed(1)}`).join(' ');
        const sigCol = lt.throttle_active ? '#dc2626' : (Number(lt.shift_sigma) > 0.75 ? '#d97706' : '#16a34a');
        arBox.innerHTML =
          `<div style="border:1px solid ${lt.throttle_active ? '#fca5a5' : '#e2e8f0'};border-radius:10px;padding:10px 12px;background:${lt.throttle_active ? '#fef2f2' : '#f8fafc'}">`
          + `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px;font-size:12px">`
          + `<div><strong>📐 Kritzman 跨资产特征值吸收率（${ar.assets_count} 类全球资产系统性共振遥测）</strong></div>`
          + `<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">`
          + `<span>吸收率 <strong>${Number(lt.ar_pct).toFixed(1)}%</strong></span>`
          + `<span>标准跃升 <strong style="color:${sigCol}">${Number(lt.shift_sigma) >= 0 ? '+' : ''}${Number(lt.shift_sigma).toFixed(2)}σ</strong></span>`
          + `<span>谱熵 <strong>${Number(lt.spectral_entropy).toFixed(3)}</strong></span>`
          + `<span style="padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;background:#ffffff;border:1px solid #cbd5e1;color:${sigCol}">${esc(lt.regime_zh)}</span>`
          + `</div></div>`
          + `<div id="kritzmanArChart"><svg viewBox="0 0 ${W} ${H}" style="width:100%;height:96px;display:block">`
          + `<line x1="${pl}" y1="${pt}" x2="${W - pr}" y2="${pt}" stroke="#e2e8f0" stroke-dasharray="3,3"/>`
          + `<line x1="${pl}" y1="${pt + ph}" x2="${W - pr}" y2="${pt + ph}" stroke="#cbd5e1"/>`
          + `<text x="${pl - 5}" y="${pt + 4}" text-anchor="end" font-size="9.5" fill="#64748b">${mx.toFixed(0)}%</text>`
          + `<text x="${pl - 5}" y="${pt + ph + 3}" text-anchor="end" font-size="9.5" fill="#64748b">${mn.toFixed(0)}%</text>`
          + `<text x="${pl}" y="${H - 4}" font-size="9.5" fill="#64748b">${esc(pts[0].date)}</text>`
          + `<text x="${W - pr}" y="${H - 4}" text-anchor="end" font-size="9.5" fill="#64748b">${esc(pts[pts.length - 1].date)}</text>`
          + `<path d="${lineD}" fill="none" stroke="#7c3aed" stroke-width="2.1"/>`
          + `</svg></div>`
          + `<div style="font-size:10.5px;color:#64748b">纯线性代数前 3 大特征值方差占比（阶段 4 样本内与留出集全象限胜出数学公式；已在策略实验室作为只读影子 <code>X16_THERM_AR</code> 赛马，绝不改动主策略）</div>`
          + `</div>`;
        if (window.LWBridge && window.LWBridge.isReady()) {
          const arHost = document.getElementById('kritzmanArChart');
          if (arHost) {
            window.LWBridge.renderAreaSeries(arHost, {
              height: 145,
              lineColor: '#7c3aed',
              topColor: 'rgba(124,58,237,0.20)',
              bottomColor: 'rgba(124,58,237,0.01)',
              hint: '吸收率 (%)',
              valueFormatter: v => Number(v).toFixed(1) + '%',
              data: pts.map(p => ({ time: p.date, value: Number(p.ar_pct) })),
            });
          }
        }
      }
    })
    .catch(() => {});

  // =========================================================================
  // 2. S&P 500 Momentum Leaders & Bear-Resilient Strong Stocks Radar
  // =========================================================================
  fetch('./dashboard/data/sp500_leaders.json?t=' + Date.now(), { cache: 'no-store' })
    .then(r => (r.ok ? r.json() : null))
    .then(d => {
      const body = document.getElementById('sp500LdrBody');
      const sub = document.getElementById('sp500LdrSub');
      if (!body || !d || d.status !== 'ok') return;

      const sm = d.summary || {};
      window.__SP500_LEADERS_MAP = window.__SP500_LEADERS_MAP || {};
      (d.x16_candidates || []).concat(d.bear_resilient || []).forEach(it => {
        if (it && it.ticker) window.__SP500_LEADERS_MAP[String(it.ticker).toUpperCase()] = it;
      });
      if (sub) {
        sub.textContent = `截至 ${d.asof_date || '—'} · 标普 500 站上200日年线 ${sm.above_sma200_count}/${sm.universe_evaluated} 只 (${sm.above_sma200_pct}%) · 达标 X16 选股门槛 ${sm.passing_x16_filter_count} 只`;
      }

      let activeTab = 'resilient';
      function renderLeaders() {
        const list = activeTab === 'candidates' ? (d.x16_candidates || []) : (d.bear_resilient || []);
        const btn = (id, lbl) => {
          const on = id === activeTab;
          return `<button type="button" data-lt="${id}" style="padding:5px 12px;border-radius:999px;border:1px solid ${on ? '#0f172a' : '#cbd5e1'};background:${on ? '#0f172a' : '#ffffff'};color:${on ? '#ffffff' : '#334155'};font-size:11.5px;font-weight:700;cursor:pointer">${lbl}</button>`;
        };
        const rows = list.map((x, idx) => {
          const cStyle = v => Number(v) >= 0 ? 'color:#166534;font-weight:700' : 'color:#b91c1c;font-weight:700';
          const passBadge = x.passes_x16_filter
            ? '<span style="padding:2px 7px;border-radius:999px;font-size:10.5px;font-weight:700;background:#dcfce7;color:#166534">✅ 达标</span>'
            : '<span style="padding:2px 7px;border-radius:999px;font-size:10.5px;font-weight:700;background:#f1f5f9;color:#64748b">观察</span>';
          const earnWarn = x.earnings_minefield_14d
            ? ` <span style="padding:1px 6px;border-radius:999px;font-size:10px;font-weight:800;background:#fef3c7;color:#92400e" title="未来14天内发布财报：注意财报跳空风险">⚠️ 财报T-${esc(x.earnings_days_until)}d</span>`
            : '';
          return `<tr>`
            + `<td style="color:#64748b;font-weight:700">#${idx + 1}</td>`
            + `<td><button type="button" class="xray-trigger" data-xray="${esc(x.ticker)}" style="background:none;border:none;padding:0;font-size:13px;font-weight:800;color:#0f172a;cursor:pointer" title="点击打开机构深度体检卡">🔎 ${esc(x.ticker)}</button>${earnWarn}</td>`
            + `<td style="color:#475569;font-size:11.5px">${esc(x.sector)}</td>`
            + `<td style="text-align:right;font-weight:600">$${Number(x.close || 0).toFixed(2)}</td>`
            + `<td style="text-align:right;${cStyle(x.ret_20d_pct)}">${fmtPct(x.ret_20d_pct)}</td>`
            + `<td style="text-align:right;${cStyle(x.ret_63d_pct)}">${fmtPct(x.ret_63d_pct)}</td>`
            + `<td style="text-align:right;${cStyle(x.rel_spy_63d_pct)}">${fmtPct(x.rel_spy_63d_pct)}</td>`
            + `<td style="text-align:right;${cStyle(x.vs_sma200_pct)}">${fmtPct(x.vs_sma200_pct)}</td>`
            + `<td style="text-align:right;color:#475569">${x.vol60_pct !== null && x.vol60_pct !== undefined ? x.vol60_pct + '%' : '—'}</td>`
            + `<td>${passBadge}</td>`
            + `</tr>`;
        }).join('');

        body.innerHTML =
          `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px">`
          + `<div id="ldrTabBar" style="display:flex;gap:6px;flex-wrap:wrap">`
          + btn('resilient', `💪 逆势站稳年线强势股 Top ${(d.bear_resilient || []).length}`)
          + btn('candidates', `🏆 X16_THERM 牛市打分候选 Top ${(d.x16_candidates || []).length}`)
          + `</div>`
          + `<span style="font-size:11px;color:#64748b">仅作只读观察参考（熊市期间主策略严格保持 0% 个股纪律，不自动买入）</span>`
          + `</div>`
          + `<div style="overflow-x:auto"><table class="mom-tbl" style="width:100%;font-size:12px"><thead><tr>`
          + `<th>排名</th><th>代码</th><th>GICS 行业</th><th style="text-align:right">收盘价</th><th style="text-align:right">20日</th><th style="text-align:right">63日</th><th style="text-align:right">相对SPY(63日)</th><th style="text-align:right">距200日年线</th><th style="text-align:right">年化波动</th><th>X16 门槛</th>`
          + `</tr></thead><tbody>${rows}</tbody></table></div>`;

        body.querySelectorAll('#ldrTabBar button').forEach(b => {
          b.onclick = () => { activeTab = b.getAttribute('data-lt') || 'resilient'; renderLeaders(); };
        });
      }
      renderLeaders();
    })
    .catch(() => {});

  // =========================================================================
  // 3. Bilingual US Policy & Central Bank Radar (with Impact Rating)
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
      sub.textContent = `更新 ${(pr.generated_at || '').replace('T', ' ').slice(0, 16)} UTC · 共 ${items.length} 条（高影响 ${pr.high_impact_count || 0} 条 · 中英双语）`;
    }

    const catDefs = [
      { id: 'all', lbl: `全部 (${items.length})` },
      { id: 'high_only', lbl: `🔴 仅看高影响 (${items.filter(x => x.impact === 'high').length})` },
      { id: 'fed_monetary', lbl: `🏦 美联储决议 (${items.filter(x => x.category === 'fed_monetary').length})` },
      { id: 'fed_speeches', lbl: `🎙️ 联储讲话 (${items.filter(x => x.category === 'fed_speeches').length})` },
      { id: 'whitehouse_tariff', lbl: `🏛️ 白宫/财政/关税 (${items.filter(x => x.category === 'whitehouse_tariff').length})` },
      { id: 'sec_regulatory', lbl: `⚖️ SEC 监管 (${items.filter(x => x.category === 'sec_regulatory').length})` },
    ];
    let activeCat = 'all';

    // Streamlined 2-card KPI bar (FOMC countdown already featured in #catalystTimelineCard directly above)
    const kpiHtml = `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;margin-bottom:12px">`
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

    const impactBadge = imp => {
      if (imp === 'high') return '<span style="padding:1px 7px;border-radius:999px;font-size:10px;font-weight:800;background:#fee2e2;color:#991b1b">🔴 高影响</span>';
      if (imp === 'medium') return '<span style="padding:1px 7px;border-radius:999px;font-size:10px;font-weight:700;background:#ffedd5;color:#9a3412">🟠 中影响</span>';
      return '<span style="padding:1px 7px;border-radius:999px;font-size:10px;font-weight:600;background:#f1f5f9;color:#64748b">⚪ 常规</span>';
    };

    function renderPolicy() {
      const filtered = activeCat === 'all'
        ? items
        : (activeCat === 'high_only' ? items.filter(x => x.impact === 'high') : items.filter(x => x.category === activeCat));
      const filterBar = catDefs.map(c => {
        const on = c.id === activeCat;
        return `<button type="button" data-cat="${c.id}" style="padding:5px 11px;border-radius:999px;border:1px solid ${on ? '#2563eb' : '#cbd5e1'};background:${on ? '#2563eb' : '#ffffff'};color:${on ? '#ffffff' : '#334155'};font-size:11.5px;font-weight:700;cursor:pointer">${esc(c.lbl)}</button>`;
      }).join('');

      const listHtml = filtered.slice(0, 35).map(it => {
        const tagBadges = (it.tags || []).map(tg => `<span style="padding:1px 7px;border-radius:999px;font-size:10px;font-weight:700;background:#f1f5f9;color:#334155">${esc(tg)}</span>`).join(' ');
        const mainTitle = it.title_zh ? it.title_zh : it.title;
        const subEn = it.title_zh ? `<div style="font-size:11px;color:#64748b;margin-top:2px">${esc(it.title)}</div>` : '';
        const titleHtml = it.url
          ? `<a href="${esc(it.url)}" target="_blank" rel="noopener noreferrer" style="color:#0f172a;text-decoration:none;font-weight:800;font-size:13.5px">${esc(mainTitle)} ↗</a>`
          : `<strong style="color:#0f172a;font-size:13.5px">${esc(mainTitle)}</strong>`;
        return `<div style="padding:10px 12px;border-bottom:1px solid #eef2f6;border-left:3px solid ${it.impact === 'high' ? '#ef4444' : (it.impact === 'medium' ? '#f59e0b' : 'transparent')}">`
          + `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px">`
          + `<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">${impactBadge(it.impact)} <span style="font-size:11px;font-weight:700;color:#2563eb">${esc(it.source_label)}</span> ${tagBadges}</div>`
          + `<span style="font-size:11px;color:#64748b">${esc(it.date || '')}${it.publisher && it.publisher !== it.source_label ? (' · ' + esc(it.publisher)) : ''}</span>`
          + `</div>`
          + `<div>${titleHtml}</div>${subEn}`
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

  // =========================================================================
  // 4. SEC EDGAR $0 Smart Money Radar (Form 13F Super-Investors & Form 4 Insiders)
  // =========================================================================
  fetch('./dashboard/data/sec_smart_money.json?t=' + Date.now(), { cache: 'no-store' })
    .then(r => (r.ok ? r.json() : null))
    .then(d => {
      const body = document.getElementById('secSmBody');
      const sub = document.getElementById('secSmSub');
      if (!body || !d) return;
      const funds = Array.isArray(d.institutions_13f) ? d.institutions_13f : [];
      const f4 = Array.isArray(d.form4_insiders) ? d.form4_insiders : [];
      window.__SEC_SM_DATA = d;
      if (sub) {
        sub.textContent = `SEC EDGAR 官方免费直连 · ${funds.length} 家顶级机构 13F · 高管公开市场增持 ${d.form4_buy_count || 0} 笔 / 减持 ${d.form4_sell_count || 0} 笔`;
      }
      let tab = '13f';
      const fmtUsdShort = v => {
        const n = Number(v || 0);
        if (n >= 1e6) return '$' + (n / 1e6).toFixed(2) + 'M';
        if (n >= 1e3) return '$' + (n / 1e3).toFixed(0) + 'K';
        return '$' + n.toFixed(0);
      };
      function renderSM() {
        const btn = (id, lbl) => {
          const on = id === tab;
          return `<button type="button" data-smt="${id}" style="padding:5px 12px;border-radius:999px;border:1px solid ${on ? '#0f172a' : '#cbd5e1'};background:${on ? '#0f172a' : '#ffffff'};color:${on ? '#ffffff' : '#334155'};font-size:11.5px;font-weight:700;cursor:pointer">${lbl}</button>`;
        };
        let contentHtml = '';
        if (tab === '13f') {
          contentHtml = `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:10px">`
            + funds.map(f => {
              const rows = (f.top_holdings || []).slice(0, 6).map(h => {
                const w = Math.min(100, Number(h.weight_pct || 0) * 2.5);
                return `<div style="margin-top:6px">`
                  + `<div style="display:flex;justify-content:space-between;font-size:11.5px"><span style="color:#0f172a;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:66%">${esc(h.issuer)}</span><span style="font-variant-numeric:tabular-nums;color:#334155"><strong>${Number(h.weight_pct || 0).toFixed(1)}%</strong> · $${Number(h.value_m || 0).toLocaleString()}M</span></div>`
                  + `<div style="height:4px;background:#e2e8f0;border-radius:999px;overflow:hidden;margin-top:2px"><div style="width:${w.toFixed(0)}%;height:100%;background:#2563eb"></div></div>`
                  + `</div>`;
              }).join('');
              return `<div style="border:1px solid #e2e8f0;border-radius:10px;padding:11px 12px;background:#ffffff">`
                + `<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:6px">`
                + `<div><strong style="font-size:13px;color:#0f172a">${esc(f.name_zh)}</strong><div style="font-size:10.5px;color:#64748b">报告期 ${esc(f.report_date)} · 披露日 ${esc(f.filing_date)}</div></div>`
                + `<a href="${esc(f.sec_url)}" target="_blank" rel="noopener noreferrer" style="padding:2px 8px;border-radius:999px;background:#eff6ff;color:#1d4ed8;font-size:11px;font-weight:800;text-decoration:none;white-space:nowrap">$${Number(f.total_aum_b || 0).toFixed(1)}B ↗</a>`
                + `</div>${rows}</div>`;
            }).join('') + `</div>`;
        } else {
          contentHtml = f4.length
            ? `<div style="overflow-x:auto"><table class="mom-tbl" style="width:100%;font-size:12px"><thead><tr>`
              + `<th>代码</th><th>方向</th><th>高管/内部人</th><th>职务</th><th style="text-align:right">股数</th><th style="text-align:right">均价</th><th style="text-align:right">金额</th><th>披露日 (PIT)</th>`
              + `</tr></thead><tbody>`
              + f4.slice(0, 20).map(x => {
                const isBuy = x.action === 'BUY';
                const badge = isBuy
                  ? '<span style="padding:2px 8px;border-radius:999px;font-size:10.5px;font-weight:800;background:#dcfce7;color:#166534">🟢 高管增持</span>'
                  : '<span style="padding:2px 8px;border-radius:999px;font-size:10.5px;font-weight:700;background:#fee2e2;color:#991b1b">🔴 内部减持</span>';
                return `<tr style="${isBuy ? 'background:#f0fdf4' : ''}">`
                  + `<td><button type="button" class="xray-trigger" data-xray="${esc(x.ticker)}" style="background:none;border:none;padding:0;font-weight:800;color:#0f172a;cursor:pointer" title="点击查看个股深度体检卡">🔎 ${esc(x.ticker)}</button> <a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer" style="font-size:11px;color:#2563eb;text-decoration:none" title="打开 SEC 原件">↗</a></td>`
                  + `<td>${badge}</td>`
                  + `<td>${esc(x.insider)}</td>`
                  + `<td style="color:#64748b;font-size:11px">${esc(x.role)}</td>`
                  + `<td style="text-align:right">${Number(x.shares || 0).toLocaleString()}</td>`
                  + `<td style="text-align:right">$${Number(x.price || 0).toFixed(2)}</td>`
                  + `<td style="text-align:right;font-weight:800;color:${isBuy ? '#166534' : '#991b1b'}">${fmtUsdShort(x.value_usd)}</td>`
                  + `<td style="color:#475569">${esc(x.filing_date)}</td>`
                  + `</tr>`;
              }).join('') + `</tbody></table></div>`
            : `<div style="padding:12px;color:#64748b">近 120 天扫描标普强股池暂无公开市场大额 Form 4 记录。</div>`;
        }
        body.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px">`
          + `<div id="secSmTabs" style="display:flex;gap:6px;flex-wrap:wrap">`
          + btn('13f', `🐋 顶级机构 13F 季报 (${funds.length} 家)`)
          + btn('f4', `👔 高管真金白银增减持 Form 4 (${f4.length} 笔)`)
          + `</div><span style="font-size:11px;color:#64748b">严格按 SEC filing_date 披露 · 仅作只读研究参考</span></div>` + contentHtml;
        body.querySelectorAll('#secSmTabs button').forEach(b => {
          b.onclick = () => { tab = b.getAttribute('data-smt') || '13f'; renderSM(); };
        });
      }
      renderSM();
    })
    .catch(() => {});

  // =========================================================================
  // 5. Wall Street 3-in-1 Crisis Early-Warning Panel (HY OAS + 10Y-2Y + VIX/VIX3M)
  // =========================================================================
  fetch('./dashboard/data/macro_risk_radar.json?t=' + Date.now(), { cache: 'no-store' })
    .then(r => (r.ok ? r.json() : null))
    .then(d => {
      const body = document.getElementById('macroRiskRadarBody');
      const sub = document.getElementById('macroRiskRadarSub');
      if (!body || !d) return;
      const ov = d.overall || {};
      if (sub) {
        sub.textContent = `${ov.label_zh || ''} · 仅作宏观只读预警，不改动 X16_THERM 交易信号`;
      }

      const lvlStyle = lv => {
        if (lv === 'danger') return { bg: '#fef2f2', bd: '#fca5a5', fg: '#991b1b', stroke: '#dc2626' };
        if (lv === 'warn') return { bg: '#fffbeb', bd: '#fcd34d', fg: '#92400e', stroke: '#d97706' };
        return { bg: '#f0fdf4', bd: '#86efac', fg: '#166534', stroke: '#16a34a' };
      };

      function miniSpark(series, strokeCol, refLine) {
        const pts = Array.isArray(series) ? series : [];
        if (pts.length < 2) return '';
        const vals = pts.map(p => Number(p.value)).filter(Number.isFinite);
        let mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals);
        if (refLine !== null && refLine !== undefined) {
          mn = Math.min(mn, refLine);
          mx = Math.max(mx, refLine);
        }
        const pad = Math.max(0.05, (mx - mn) * 0.15);
        mn -= pad; mx += pad;
        const W = 240, H = 48;
        const xOf = i => (i / Math.max(1, pts.length - 1)) * W;
        const yOf = v => H - 4 - ((v - mn) / Math.max(1e-6, mx - mn)) * (H - 8);
        const path = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${yOf(Number(p.value)).toFixed(1)}`).join(' ');
        const refSvg = (refLine !== null && refLine !== undefined)
          ? `<line x1="0" y1="${yOf(refLine).toFixed(1)}" x2="${W}" y2="${yOf(refLine).toFixed(1)}" stroke="#dc2626" stroke-width="1" stroke-dasharray="3,3" opacity="0.65"/>`
          : '';
        return `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:48px;display:block;margin-top:6px">${refSvg}<path d="${path}" fill="none" stroke="${strokeCol}" stroke-width="2" stroke-linejoin="round"/></svg>`;
      }

      const hy = d.hy_oas || {};
      const yc = d.yield_curve_10y2y || {};
      const vt = d.vix_term_structure || {};
      const cards = [
        {
          title: '💳 高收益债信用利差 (HY OAS)',
          val: hy.latest != null ? Number(hy.latest).toFixed(2) + '%' : '—',
          chg: hy.chg_20d != null ? `20日 ${(hy.chg_20d >= 0 ? '+' : '')}${Number(hy.chg_20d).toFixed(2)}%` : '',
          meta: `FRED BAMLH0A0HYM2 · 截至 ${hy.asof_date || '—'} · 警戒线 ≥5.0%`,
          lvl: hy.level,
          badge: hy.label_zh,
          spark: miniSpark(hy.series, lvlStyle(hy.level).stroke, 5.0),
        },
        {
          title: '📐 美债收益率曲线 (10Y − 2Y)',
          val: yc.latest != null ? ((yc.latest >= 0 ? '+' : '') + Number(yc.latest).toFixed(2) + '%') : '—',
          chg: yc.chg_20d != null ? `20日 ${(yc.chg_20d >= 0 ? '+' : '')}${Number(yc.chg_20d).toFixed(2)}%` : '',
          meta: `FRED T10Y2Y · 截至 ${yc.asof_date || '—'} · 倒挂线 0.0%`,
          lvl: yc.level,
          badge: yc.label_zh,
          spark: miniSpark(yc.series, lvlStyle(yc.level).stroke, 0.0),
        },
        {
          title: '⚡ 波动率期限结构 (VIX / VIX3M)',
          val: vt.latest != null ? Number(vt.latest).toFixed(2) + 'x' : '—',
          chg: (vt.vix != null && vt.vix3m != null) ? `VIX ${vt.vix} / 3M ${vt.vix3m}` : '',
          meta: `截至 ${vt.asof_date || '—'} · 倒挂线 ≥1.00x (近月恐慌超过远月)`,
          lvl: vt.level,
          badge: vt.label_zh,
          spark: miniSpark(vt.series, lvlStyle(vt.level).stroke, 1.0),
        },
      ];

      body.innerHTML = `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px">`
        + cards.map(c => {
          const st = lvlStyle(c.lvl);
          return `<div style="border:1px solid ${st.bd};border-radius:10px;padding:11px 12px;background:#ffffff">`
            + `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px"><strong style="font-size:12px;color:#0f172a">${esc(c.title)}</strong><span style="font-size:10.5px;color:#64748b">${esc(c.chg)}</span></div>`
            + `<div style="display:flex;justify-content:space-between;align-items:baseline;gap:8px;margin-top:4px">`
            + `<span style="font-size:21px;font-weight:900;color:#0f172a;font-variant-numeric:tabular-nums">${esc(c.val)}</span>`
            + `<span style="padding:2px 8px;border-radius:999px;font-size:10.5px;font-weight:800;background:${st.bg};color:${st.fg}">${esc(c.badge || '—')}</span>`
            + `</div>${c.spark}`
            + `<div style="font-size:10.5px;color:#64748b;margin-top:3px">${esc(c.meta)}</div></div>`;
        }).join('') + `</div>`;
    })
    .catch(() => {});

  // =========================================================================
  // 6. Upcoming 45-Day Market Catalyst Timeline (FOMC + Macro + OpEx + Earnings)
  // =========================================================================
  fetch('./dashboard/data/catalyst_timeline.json?t=' + Date.now(), { cache: 'no-store' })
    .then(r => (r.ok ? r.json() : null))
    .then(d => {
      const body = document.getElementById('catalystBody');
      const sub = document.getElementById('catalystSub');
      if (!body || !d) return;
      const evs = Array.isArray(d.events) ? d.events : [];
      if (sub) {
        sub.textContent = `截至 ${d.asof_date || '—'} · 未来 ${d.horizon_days || 45} 天共 ${evs.length} 个关键催化事件`;
      }
      let fCat = 'all';
      const fDefs = [
        { id: 'all', lbl: `全部 (${evs.length})` },
        { id: 'high', lbl: `🔴 高影响 (${evs.filter(e => e.impact === 'high').length})` },
        { id: 'macro_fomc', lbl: `📊 宏观/FOMC (${evs.filter(e => e.category === 'macro' || e.category === 'fomc').length})` },
        { id: 'opex', lbl: `🧙 期权/四巫日 (${evs.filter(e => e.category === 'opex').length})` },
        { id: 'earnings', lbl: `💰 核心财报 (${evs.filter(e => e.category === 'earnings').length})` },
      ];
      function renderCat() {
        const list = evs.filter(e => {
          if (fCat === 'all') return true;
          if (fCat === 'high') return e.impact === 'high';
          if (fCat === 'macro_fomc') return e.category === 'macro' || e.category === 'fomc';
          return e.category === fCat;
        });
        const bar = fDefs.map(f => {
          const on = f.id === fCat;
          return `<button type="button" data-cf="${f.id}" style="padding:4px 10px;border-radius:999px;border:1px solid ${on ? '#0f172a' : '#cbd5e1'};background:${on ? '#0f172a' : '#ffffff'};color:${on ? '#ffffff' : '#334155'};font-size:11px;font-weight:700;cursor:pointer">${esc(f.lbl)}</button>`;
        }).join('');
        const cards = list.slice(0, 12).map(e => {
          const dLeft = Number(e.days_until ?? 0);
          const dTag = dLeft === 0 ? '🔥 今天' : (dLeft === 1 ? '⚡ 明天' : `T-${dLeft}天`);
          const isHi = e.impact === 'high';
          return `<div style="border:1px solid ${isHi ? '#fecaca' : '#e2e8f0'};border-left:3.5px solid ${isHi ? '#ef4444' : '#3b82f6'};border-radius:9px;padding:9px 11px;background:#ffffff">`
            + `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;font-size:11px">`
            + `<strong style="color:${isHi ? '#b91c1c' : '#1d4ed8'}">${esc(e.date)} · ${dTag}</strong>`
            + `<span style="color:#64748b">${esc(e.time_bj || '')}</span></div>`
            + `<div style="font-size:12.5px;font-weight:800;color:#0f172a;margin-top:3px">${esc(e.title)}</div>`
            + `<div style="font-size:11px;color:#64748b;margin-top:2px">${esc(e.detail || '')}</div>`
            + `</div>`;
        }).join('');
        body.innerHTML = `<div id="catFilterBar" style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;justify-content:space-between;margin-bottom:10px">`
          + `<div style="display:flex;gap:5px;flex-wrap:wrap">${bar}</div>`
          + `<a href="./dashboard/data/us_macro_calendar.ics" download="us_macro_calendar.ics" style="padding:4px 10px;border-radius:999px;background:#2563eb;color:#ffffff;font-size:11px;font-weight:700;text-decoration:none">📥 导出到手机日历 (.ics)</a>`
          + `</div>`
          + `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:8px">${cards || '<div style="color:#64748b;padding:8px">当前筛选窗口内无事件。</div>'}</div>`;
        body.querySelectorAll('#catFilterBar button').forEach(b => {
          b.onclick = () => { fCat = b.getAttribute('data-cf') || 'all'; renderCat(); };
        });
      }
      renderCat();
    })
    .catch(() => {});

  // =========================================================================
  // 7. 10-Second Daily Cockpit Action Brief (Top of Tab 1 ⚡ 策略与模拟盘)
  // =========================================================================
  Promise.all([
    fetch('./dashboard/data/mom_stop12_5.json?t=' + Date.now(), { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null),
    fetch('./dashboard/data/macro_risk_radar.json?t=' + Date.now(), { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null),
    fetch('./dashboard/data/sector_rotation.json?t=' + Date.now(), { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null),
    fetch('./dashboard/data/catalyst_timeline.json?t=' + Date.now(), { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null),
  ]).then(([mom, risk, sec, cat]) => {
    const grid = document.getElementById('dailyBriefGrid');
    const meta = document.getElementById('dailyBriefMeta');
    if (!grid) return;

    const sig = (mom && mom.signals) || {};
    const pos = Array.isArray(mom && mom.positions) ? mom.positions : [];
    const pend = Array.isArray(mom && mom.pending_orders) ? mom.pending_orders.filter(o => o && o.status === 'PENDING_NEXT_OPEN') : [];
    const regime = String((mom && mom.regime) || sig.regime || '—');
    const isBull = /BULL/i.test(regime);
    const holdTxt = pos.slice(0, 4).map(p => `${p.ticker} ${Number(p.weight_pct || 0).toFixed(0)}%`).join(' + ') || '空仓现金';
    const actTile = pend.length > 0
      ? { bg: '#fffbeb', bd: '#fcd34d', fg: '#92400e', lbl: '⚡ 今日待执行调仓', val: `${pend.length} 笔挂单待开盘成交`, sub: `当前持仓：${holdTxt}` }
      : { bg: '#f0fdf4', bd: '#86efac', fg: '#166534', lbl: '✅ 今日操作结论', val: '无新挂单 · 继续持有', sub: `实盘持仓：${holdTxt}` };

    const th = (mom && mom.thermometer) || sig.thermometer || {};
    const thScore = th.score !== undefined ? `${th.score}/5` : (sig.above_sma200_pct !== undefined ? `广度 ${sig.above_sma200_pct}%` : '5 因子温度计');
    const regTile = isBull
      ? { bg: '#eff6ff', bd: '#93c5fd', fg: '#1e40af', lbl: '🌡️ 主策略市场体制', val: `🟢 ${regime}`, sub: `X16_THERM 进攻模式 · ${thScore}` }
      : { bg: '#fef2f2', bd: '#fca5a5', fg: '#991b1b', lbl: '🌡️ 主策略市场体制', val: `🔴 ${regime}`, sub: `X16_THERM 避险防守 · 严守 0% 个股纪律` };

    const hyV = risk && risk.hy_oas && risk.hy_oas.latest != null ? `${Number(risk.hy_oas.latest).toFixed(2)}%` : '—';
    const vtV = risk && risk.vix_term_structure && risk.vix_term_structure.latest != null ? `${Number(risk.vix_term_structure.latest).toFixed(2)}x` : '—';
    const arV = sec && sec.absorption_ratio && sec.absorption_ratio.latest ? `${Number(sec.absorption_ratio.latest.ar_pct).toFixed(0)}%` : '—';
    const rLv = (risk && risk.overall && risk.overall.level) || 'ok';
    const riskTile = rLv === 'danger'
      ? { bg: '#fef2f2', bd: '#fca5a5', fg: '#991b1b', lbl: '🚨 宏观风险预警', val: '🔴 多项红灯共振', sub: `HY ${hyV} · VIX/3M ${vtV} · 吸收率 ${arV}` }
      : (rLv === 'warn'
        ? { bg: '#fffbeb', bd: '#fcd34d', fg: '#92400e', lbl: '🚨 宏观风险预警', val: '🟡 警戒观察状态', sub: `HY ${hyV} · VIX/3M ${vtV} · 吸收率 ${arV}` }
        : { bg: '#f0fdf4', bd: '#86efac', fg: '#166534', lbl: '🚨 宏观风险预警', val: '🟢 整体健康', sub: `HY ${hyV} · VIX/3M ${vtV} · 吸收率 ${arV}` });

    const evs = Array.isArray(cat && cat.events) ? cat.events : [];
    window.__CATALYST_EARNINGS_MAP = window.__CATALYST_EARNINGS_MAP || {};
    evs.forEach(e => {
      if (e && e.category === 'earnings' && e.ticker) {
        const tke = String(e.ticker).toUpperCase();
        if (!window.__CATALYST_EARNINGS_MAP[tke]) window.__CATALYST_EARNINGS_MAP[tke] = e;
      }
    });
    const nextHi = evs.find(e => e.impact === 'high') || evs[0] || null;
    const catTile = nextHi
      ? {
        bg: '#f8fafc', bd: '#cbd5e1', fg: '#0f172a',
        lbl: '📅 最近重大催化',
        val: `${nextHi.days_until === 0 ? '🔥 今天' : (nextHi.days_until === 1 ? '⚡ 明天' : 'T-' + nextHi.days_until + '天')} · ${nextHi.date.slice(5)}`,
        sub: String(nextHi.title || '').replace(/^[🏛️📊🧙📑💰\s]+/, ''),
      }
      : { bg: '#f8fafc', bd: '#cbd5e1', fg: '#475569', lbl: '📅 最近重大催化', val: '近期日程平稳', sub: '暂无高影响事件' };

    if (meta) {
      meta.textContent = `截至 ${sig.asof_date || (cat && cat.asof_date) || '—'} · 策略仅依据客观价量/国债利率运行，网页情报均为只读参考`;
    }
    grid.innerHTML = [actTile, regTile, riskTile, catTile].map(t =>
      `<div style="border:1px solid ${t.bd};background:${t.bg};border-radius:9px;padding:8px 10px">`
      + `<div style="font-size:10.5px;font-weight:700;color:${t.fg};opacity:.9">${esc(t.lbl)}</div>`
      + `<div style="font-size:13.5px;font-weight:900;color:${t.fg};margin-top:2px">${esc(t.val)}</div>`
      + `<div style="font-size:11px;color:#475569;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis" title="${esc(t.sub)}">${esc(t.sub)}</div>`
      + `</div>`
    ).join('');
  });
})();
