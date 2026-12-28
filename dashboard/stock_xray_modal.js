(function () {
  'use strict';

  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[c]));
  const fmtPct = v => (v === null || v === undefined || !Number.isFinite(Number(v)))
    ? '—' : ((Number(v) >= 0 ? '+' : '') + Number(v).toFixed(2) + '%');
  const fmtUsd = v => (v === null || v === undefined || !Number.isFinite(Number(v)))
    ? '—' : ('$' + Number(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }));

  function injectStyle() {
    if (document.getElementById('stockXrayCss')) return;
    const st = document.createElement('style');
    st.id = 'stockXrayCss';
    st.textContent = `
      .xray-backdrop{position:fixed;inset:0;z-index:10050;background:rgba(2,6,23,0.72);backdrop-filter:blur(6px);display:flex;align-items:center;justify-content:center;padding:16px}
      .xray-card{width:min(780px,96vw);max-height:90vh;overflow-y:auto;border-radius:16px;background:#ffffff;color:#0f172a;border:1px solid #cbd5e1;box-shadow:0 24px 60px rgba(2,6,23,0.45);padding:18px 20px;font-family:inherit}
      html.dark-theme .xray-card, body.cyber-mode .xray-card{background:rgba(10,16,30,0.96)!important;color:#f1f5f9!important;border-color:rgba(34,211,238,0.45)!important;box-shadow:0 0 40px rgba(34,211,238,0.18)!important}
      .xray-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;padding-bottom:12px;border-bottom:1px solid rgba(148,163,184,0.25)}
      .xray-close{border:1px solid rgba(148,163,184,0.35);background:transparent;color:inherit;border-radius:10px;padding:5px 11px;font-weight:800;cursor:pointer;font-size:13px}
      .xray-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px;margin:14px 0}
      .xray-kpi{padding:10px 12px;border-radius:11px;border:1px solid rgba(148,163,184,0.24);background:rgba(148,163,184,0.08)}
      .xray-kpi .xl{font-size:11px;opacity:.75;font-weight:700}
      .xray-kpi .xv{font-size:16px;font-weight:900;margin-top:3px;font-variant-numeric:tabular-nums}
      .xray-kpi .xs{font-size:10.5px;opacity:.72;margin-top:2px}
      .xray-btn-link{display:inline-flex;align-items:center;gap:5px;padding:6px 12px;border-radius:9px;border:1px solid rgba(148,163,184,0.35);text-decoration:none;font-size:12px;font-weight:700;color:inherit}
      .xray-btn-link:hover{opacity:.85}
      .xray-trigger{cursor:pointer;text-decoration:underline;text-decoration-style:dotted;text-underline-offset:3px}
      .xray-trigger:hover{color:#0284c7!important}
    `;
    document.head.appendChild(st);
  }

  function closeModal() {
    const el = document.getElementById('stockXrayOverlay');
    if (el) el.remove();
  }

  function buildMiniSvg(pts, stopPx) {
    if (!pts || pts.length < 2) return '<div style="font-size:12px;opacity:.7;padding:12px 0">暂无 30 日 K 线序列。</div>';
    const vals = pts.map(p => Number(p[1])).filter(Number.isFinite);
    let minV = Math.min.apply(null, vals);
    let maxV = Math.max.apply(null, vals);
    if (stopPx && Number.isFinite(stopPx)) {
      minV = Math.min(minV, stopPx * 0.99);
      maxV = Math.max(maxV, stopPx * 1.01);
    }
    const span = Math.max(maxV - minV, 1e-4);
    const W = 700, H = 160, pl = 48, pr = 14, pt = 14, pb = 22, pw = W - pl - pr, ph = H - pt - pb;
    const xOf = i => pl + (i / (pts.length - 1)) * pw;
    const yOf = v => pt + ((maxV - v) / span) * ph;
    const dPath = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${yOf(Number(p[1])).toFixed(1)}`).join(' ');
    const up = Number(pts[pts.length - 1][1]) >= Number(pts[0][1]);
    const col = up ? '#ef4444' : '#10b981';
    let stopLine = '';
    if (stopPx && Number.isFinite(stopPx)) {
      const sy = yOf(stopPx);
      stopLine = `<line x1="${pl}" y1="${sy.toFixed(1)}" x2="${W - pr}" y2="${sy.toFixed(1)}" stroke="#f59e0b" stroke-width="1.5" stroke-dasharray="5 4"/>`
        + `<text x="${W - pr - 4}" y="${(sy - 4).toFixed(1)}" text-anchor="end" font-size="10.5" fill="#f59e0b" font-weight="700">20日理论止损 $${stopPx.toFixed(2)}</text>`;
    }
    return `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;max-height:165px;display:block">`
      + `<line x1="${pl}" y1="${pt}" x2="${W - pr}" y2="${pt}" stroke="rgba(148,163,184,0.2)"/>`
      + `<line x1="${pl}" y1="${H - pb}" x2="${W - pr}" y2="${H - pb}" stroke="rgba(148,163,184,0.2)"/>`
      + `<text x="${pl - 6}" y="${pt + 4}" text-anchor="end" font-size="10" fill="#94a3b8">$${maxV.toFixed(1)}</text>`
      + `<text x="${pl - 6}" y="${H - pb + 3}" text-anchor="end" font-size="10" fill="#94a3b8">$${minV.toFixed(1)}</text>`
      + stopLine
      + `<path d="${dPath}" fill="none" stroke="${col}" stroke-width="2.4"/>`
      + `<text x="${pl}" y="${H - 5}" font-size="10" fill="#94a3b8">${esc(pts[0][0])}</text>`
      + `<text x="${W - pr}" y="${H - 5}" text-anchor="end" font-size="10" fill="#94a3b8">${esc(pts[pts.length - 1][0])}</text>`
      + `</svg>`;
  }

  function openStockXray(ticker) {
    const tk = String(ticker || '').trim().toUpperCase();
    if (!tk) return;
    injectStyle();
    closeModal();

    const ldrMap = window.__SP500_LEADERS_MAP || {};
    const smData = window.__SEC_SM_DATA || {};
    const catMap = window.__CATALYST_EARNINGS_MAP || {};
    const aiResData = window.__AI_RESEARCH_DATA || {};
    const optIntelData = window.__OPTIONS_INTEL_DATA || {};
    const stRes = (aiResData.stocks_by_ticker || {})[tk] || null;
    const optObj = (stRes && stRes.options_snapshot) || (optIntelData.tickers || {})[tk] || null;
    const info = ldrMap[tk] || {};
    const f4List = (smData.form4_insiders || []).filter(x => String(x.ticker || '').toUpperCase() === tk);
    const inst13f = [];
    (smData.institutions_13f || []).forEach(fund => {
      (fund.top_holdings || []).forEach(h => {
        const iss = String(h.issuer || '').toUpperCase();
        if (iss.includes(tk)) inst13f.push({ fund: fund.name_zh || fund.name, weight_pct: h.weight_pct, value_m: h.value_m, issuer: h.issuer });
      });
    });

    const eEv = catMap[tk] || (info.earnings_date ? { date: info.earnings_date, days_until: info.earnings_days_until } : null);
    const isMinefield = !!(eEv && eEv.days_until !== null && eEv.days_until !== undefined && Number(eEv.days_until) >= 0 && Number(eEv.days_until) <= 14);
    const mineBadge = isMinefield
      ? `<span style="padding:3px 9px;border-radius:999px;font-size:11.5px;font-weight:800;background:#fef3c7;color:#92400e;border:1px solid #f59e0b">⚠️ 财报地雷预警：${esc(eEv.date)} (T-${esc(eEv.days_until)}天)</span>`
      : (eEv
        ? `<span style="padding:3px 9px;border-radius:999px;font-size:11px;font-weight:700;background:#e0f2fe;color:#0369a1">📅 下次财报：${esc(eEv.date)} (T-${esc(eEv.days_until)}天)</span>`
        : `<span style="padding:3px 9px;border-radius:999px;font-size:11px;font-weight:700;background:#dcfce7;color:#166534">✅ 未来 14 天暂无财报雷区</span>`);

    const px = Number(info.close || (f4List[0] && f4List[0].price) || 0);
    const hardStop15 = px > 0 ? px * 0.85 : null;
    const tStop = info.theoretical_stop_price ? Number(info.theoretical_stop_price) : null;
    const spark = Array.isArray(info.spark_30d) ? info.spark_30d : [];

    const f4Html = f4List.length
      ? f4List.slice(0, 6).map(x => {
          const isBuy = x.action === 'BUY';
          return `<div style="display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-bottom:1px solid rgba(148,163,184,0.18);font-size:12px">`
            + `<span>${isBuy ? '🔴 增持' : '🟢 减持'} <strong>${esc(x.insider)}</strong> <span style="opacity:.7">(${esc(x.role || '')})</span></span>`
            + `<span style="font-variant-numeric:tabular-nums"><strong>$${Number(x.value_usd || 0).toLocaleString()}</strong> · ${esc(x.filing_date)}</span></div>`;
        }).join('')
      : '<div style="font-size:12px;opacity:.7">近 120 天扫描无公开市场大额 SEC Form 4 高管交易记录。</div>';

    const f13Html = inst13f.length
      ? inst13f.map(x => `<span style="display:inline-block;margin:2px 6px 2px 0;padding:3px 8px;border-radius:8px;background:rgba(37,99,235,0.14);font-size:11.5px;font-weight:700">🐋 ${esc(x.fund)} · ${Number(x.weight_pct || 0).toFixed(1)}%</span>`).join('')
      : '<span style="font-size:12px;opacity:.7">未进入 5 家追踪机构 13F 前 6 重仓。</span>';

    const optHtml = optObj
      ? `<div style="margin-bottom:12px;padding:10px 12px;border-radius:10px;border:1px solid rgba(56,189,248,0.35);background:rgba(56,189,248,0.08)">`
        + `<div style="font-size:12px;font-weight:800;margin-bottom:6px">🎯 实时期权结构与筹码墙（到期 ${esc(optObj.expiry || '—')} · T-${esc(optObj.dte ?? '—')}天）</div>`
        + `<div class="xray-kpis" style="margin:6px 0 6px">`
        + `<div class="xray-kpi"><div class="xl">ATM 隐含波动率</div><div class="xv">${optObj.atm_iv_pct != null ? optObj.atm_iv_pct + '%' : '—'}</div><div class="xs">预期双向波动 ±${optObj.implied_move_pct ?? '—'}%</div></div>`
        + `<div class="xray-kpi"><div class="xl">Put/Call (OI)</div><div class="xv">${optObj.pcr_oi ?? '—'}</div><div class="xs">25D Skew ${optObj.iv_skew_pct != null ? (optObj.iv_skew_pct >= 0 ? '+' : '') + optObj.iv_skew_pct + '%' : '—'}</div></div>`
        + `<div class="xray-kpi"><div class="xl">Put Wall / Max Pain</div><div class="xv">${optObj.put_wall ? '$' + optObj.put_wall : '—'} / ${optObj.max_pain ? '$' + optObj.max_pain : '—'}</div><div class="xs">Call Wall 阻力 ${optObj.call_wall ? '$' + optObj.call_wall : '—'}</div></div>`
        + `</div><div style="font-size:11.5px;opacity:.9">📌 ${esc(optObj.signal_zh || '')}</div></div>`
      : '';

    const aiStockHtml = stRes
      ? `<div style="margin-bottom:12px;padding:10px 12px;border-radius:10px;border:1px solid rgba(99,102,241,0.35);background:rgba(99,102,241,0.08)">`
        + `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:6px">`
        + `<span style="font-size:12px;font-weight:800">🤖 AI 机构深度个股研报（综合 ${stRes.composite_score} 分 · ${esc(stRes.rating_zh)}）</span>`
        + `<span style="padding:2px 8px;border-radius:999px;font-size:10.5px;font-weight:800;background:rgba(37,99,235,0.18)">${esc(stRes.resonance_tag)}</span>`
        + `</div>`
        + `<div style="font-size:11.5px;margin-bottom:4px">🔴 <strong>多头与行业逻辑：</strong>${esc(stRes.bull_thesis_zh)}</div>`
        + `<div style="font-size:11.5px;margin-bottom:4px">🟢 <strong>期权与事件风险：</strong>${esc(stRes.bear_options_risk_zh)}</div>`
        + `<div style="font-size:11.5px;opacity:.85">🛡️ <strong>防守与证伪底线：</strong>${esc(stRes.trigger_and_invalidation_zh)}</div>`
        + `</div>`
      : '';

    const overlay = document.createElement('div');
    overlay.id = 'stockXrayOverlay';
    overlay.className = 'xray-backdrop';
    overlay.innerHTML = `<div class="xray-card" role="dialog" aria-modal="true">`
      + `<div class="xray-head">`
      + `<div>`
      + `<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">`
      + `<span style="font-size:21px;font-weight:900;letter-spacing:.02em">🔎 ${esc(tk)}</span>`
      + (info.sector ? `<span style="padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;background:rgba(148,163,184,0.2)">${esc(info.sector)}</span>` : '')
      + (info.passes_x16_filter ? `<span style="padding:2px 8px;border-radius:999px;font-size:11px;font-weight:800;background:#dcfce7;color:#166534">✅ 符合 X16 动量门槛</span>` : '')
      + mineBadge
      + `</div>`
      + `<div style="font-size:12px;opacity:.75;margin-top:4px">机构深度只读体检卡 · 绝不触发交易 · 严格遵循 X16_THERM 冻结纪律</div>`
      + `</div>`
      + `<button type="button" class="xray-close" id="xrayCloseBtn">✕ 关闭</button>`
      + `</div>`
      + `<div class="xray-kpis">`
      + `<div class="xray-kpi"><div class="xl">最新收盘价</div><div class="xv">${px > 0 ? fmtUsd(px) : '—'}</div><div class="xs">20日高点 ${fmtUsd(info.high_20d)}</div></div>`
      + `<div class="xray-kpi"><div class="xl">20日 / 63日动量</div><div class="xv">${fmtPct(info.ret_20d_pct)} / ${fmtPct(info.ret_63d_pct)}</div><div class="xs">126日 ${fmtPct(info.ret_126d_pct)}</div></div>`
      + `<div class="xray-kpi"><div class="xl">相对标普超额 (63日)</div><div class="xv">${fmtPct(info.rel_spy_63d_pct)}</div><div class="xs">距 200 日年线 ${fmtPct(info.vs_sma200_pct)}</div></div>`
      + `<div class="xray-kpi"><div class="xl">60 日年化波动</div><div class="xv">${info.vol60_pct != null ? info.vol60_pct + '%' : '—'}</div><div class="xs">X16 复合分 ${info.x16_score != null ? info.x16_score : '—'}</div></div>`
      + `<div class="xray-kpi"><div class="xl">理论 20 日自适应止损</div><div class="xv" style="color:#f59e0b">${fmtUsd(tStop)}</div><div class="xs">安全垫 ${fmtPct(info.stop_cushion_pct)}</div></div>`
      + `<div class="xray-kpi"><div class="xl">券商 -15% 硬止损参考</div><div class="xv" style="color:#ef4444">${fmtUsd(hardStop15)}</div><div class="xs">GTC 盘中防爆雷底线</div></div>`
      + `</div>`
      + `<div style="margin:10px 0 14px"><div style="font-size:12px;font-weight:800;margin-bottom:6px">📈 近 30 交易日走势与理论止损线</div><div id="xrayChartHost" style="border:1px solid rgba(148,163,184,0.22);border-radius:10px;padding:8px">${buildMiniSvg(spark, tStop)}</div></div>`
      + optHtml
      + aiStockHtml
      + `<div style="margin-bottom:12px"><div style="font-size:12px;font-weight:800;margin-bottom:5px">👔 SEC Form 4 高管公开市场增减持</div>${f4Html}</div>`
      + `<div style="margin-bottom:14px"><div style="font-size:12px;font-weight:800;margin-bottom:5px">🐋 顶级机构 13F 重仓交叉验证</div><div>${f13Html}</div></div>`
      + `<div style="display:flex;gap:8px;flex-wrap:wrap;padding-top:10px;border-top:1px solid rgba(148,163,184,0.2)">`
      + `<a class="xray-btn-link" href="https://finance.yahoo.com/quote/${encodeURIComponent(tk)}" target="_blank" rel="noopener noreferrer">Yahoo Finance ↗</a>`
      + `<a class="xray-btn-link" href="https://www.tradingview.com/symbols/${encodeURIComponent(tk)}/" target="_blank" rel="noopener noreferrer">TradingView K线 ↗</a>`
      + `<a class="xray-btn-link" href="https://www.sec.gov/edgar/browse/?CIK=${encodeURIComponent(tk)}" target="_blank" rel="noopener noreferrer">SEC EDGAR 财报 ↗</a>`
      + `</div></div>`;

    document.body.appendChild(overlay);
    overlay.addEventListener('click', e => { if (e.target === overlay) closeModal(); });
    const closeBtn = document.getElementById('xrayCloseBtn');
    if (closeBtn) closeBtn.onclick = closeModal;

    // Upgrade to interactive TradingView lightweight-charts if available & >= 5 points
    const chHost = document.getElementById('xrayChartHost');
    if (chHost && spark.length >= 5 && window.LWBridge && window.LWBridge.isReady()) {
      const seriesData = spark.map(p => ({ time: p[0], value: Number(p[1]) }));
      const up = seriesData[seriesData.length - 1].value >= seriesData[0].value;
      window.LWBridge.renderAreaSeries(chHost, {
        height: 175,
        lineColor: up ? '#ef4444' : '#10b981',
        topColor: up ? 'rgba(239,68,68,0.22)' : 'rgba(16,185,129,0.22)',
        bottomColor: up ? 'rgba(239,68,68,0.01)' : 'rgba(16,185,129,0.01)',
        hint: `${tk} 30日收盘走势` + (tStop ? ` · 理论止损 $${tStop.toFixed(2)}` : ''),
        valueFormatter: v => '$' + Number(v).toFixed(2),
        data: seriesData,
      });
    }
  }

  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeModal(); });
  document.addEventListener('click', e => {
    const trg = e.target && e.target.closest ? e.target.closest('[data-xray]') : null;
    if (trg) {
      e.preventDefault();
      openStockXray(trg.getAttribute('data-xray'));
    }
  });

  window.openStockXray = openStockXray;
})();
