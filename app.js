/* =========================================================
   Invest Terminal · UI v3 —— 真实数据版（阶段 B）

   数据源：dashboard/data/dashboard_data.json
   由 dashboard_export.py 生成（读取 pending CSV / trade_history /
   option_strategies / strategy_params），前端只做 JSON → UI。

   铁律：
   - 不调用 GPT / 不生成评分 / 不生成行情
   - null 一律显示 — 或「暂无行情数据」，绝不显示 0 / NaN
   - 无 K 线序列时不画假 K 线
   ========================================================= */
(function () {
  'use strict';

  var DATA_URL = 'dashboard/data/dashboard_data.json';

  // iOS Safari / WKWebView 会忽略 cache:'no-store' 并沿用磁盘缓存，
  // 导致手机端一直显示旧数据。请求时追加一次性时间戳参数强制绕过缓存。
  function dataUrl() {
    return DATA_URL + (DATA_URL.indexOf('?') >= 0 ? '&' : '?') + 't=' + Date.now();
  }

  var NA = '—';
  var TECH_NA = '暂无行情数据';
  var MARKET_NA = '暂无行情';
  var INSUFF = '数据不足';
  var AI_PENDING = 'AI analysis pending';
  var AI_EMPTY = '暂无 AI 分析';

  /* ---------------- 全局状态 ---------------- */
  var DATA = null;
  var META = {}, MARKET = { assets: [], regime: {} }, REVIEW = {};
  var OPTIONS = [], HISTORY = [], STOCKS = [], OPT_BY_TK = {};
  var MACRO = null;
  var QUANT = {};                           /* dashboard_data.json 的 quant 键（Quant Phase 1–7 研究状态） */
  var REVIEWS = [];                         /* review.records[] —— 数据仍由 dashboard_data.json 提供；
                                            第 10C 已移除首页历史推荐列表，此处仅保留引用供后续 Evolution 使用，不渲染任何卡片 */
  var REV_MS = {};                          /* review.records[] → (Ticker|Rec_Date|Tag) 索引，供当前卡片挂 Review 里程碑 */
  var MAX_F = 35, MAX_T = 25, MAX_R = 20;   /* 来自 strategy_params.json 的评分权重 */
  var NET_DOWN = false;                      /* meta.network_status 是否 unavailable */
  var cur = null, curRange = 126;

  /* ---------------- utils ---------------- */
  var $ = function (s, r) { return (r || document).querySelector(s); };

  /* AI 六段：非字符串一律归一成空字符串，杜绝 null / undefined / NaN 出现在页面上 */
  function aiStr(v) { return (typeof v === 'string' && v.trim()) ? v.trim() : ''; }
  function normAi(ai) {
    ai = (ai && typeof ai === 'object') ? ai : {};
    return {
      chain: aiStr(ai.industry_logic),
      news: aiStr(ai.news_cn),
      conclusion: aiStr(ai.premarket_conclusion),
      catalysts: aiStr(ai.catalysts),
      risks: aiStr(ai.risks),
      invalidation: aiStr(ai.invalidation)
    };
  }

  function num(v) {
    if (v === null || v === undefined || v === '') return null;
    var n = Number(v);
    return (typeof n === 'number' && isFinite(n)) ? n : null;
  }

  /* 宽松数值：账本里 Stop_Loss 可能是 "$197.69" / "197.69" / 197.69 三种形态，
     只做字符清洗后转数字；仍不可解析则返回 null（绝不按 0 处理）。 */
  function numLoose(v) {
    if (v === null || v === undefined || v === '') return null;
    if (typeof v === 'number') return isFinite(v) ? v : null;
    var n = Number(String(v).replace(/[^0-9.\-]/g, ''));
    return isFinite(n) ? n : null;
  }

  /* Actionable Option 判定（与后端 MIN_REWARD_RISK = 2.0 同口径）：
     · Status 必须为 Active
     · reward_risk 必须可计算且 >= 2.0
     · reward_risk 缺失/NaN 时绝不默认 Active
     Rejected 数据仍保留在 CSV 底层，此处只做展示层过滤。 */
  var MIN_ACTIONABLE_REWARD_RISK = 2.0;
  function isActionableOption(o) {
    if (!o) return false;
    if (String(o.status || '').toLowerCase() !== 'active') return false;
    var rr = num(o.reward_risk);
    if (rr === null) return false;
    return rr >= MIN_ACTIONABLE_REWARD_RISK;
  }
  function fmt(n, d) {
    d = d == null ? 2 : d;
    return Number(n).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function signed(v, d) { return (v > 0 ? '+' : '') + fmt(v, d == null ? 2 : d); }
  function dirCls(v) { return v > 0 ? 'up' : (v < 0 ? 'down' : 'flat'); }
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;'); }

  /* 普通数值 → 文本（null 显示 —） */
  function nv(v, d) { var n = num(v); return n === null ? NA : fmt(n, d == null ? 2 : d); }
  // 期权 Wall 显示：无效/无有效 OI 时显式标 N/A，绝不显示捏造的默认数值（如 100.00）
  function wallVal(v, unavailable, d) {
    if (v === null || v === undefined) return unavailable ? 'N/A' : NA;
    return fmt(num(v), d == null ? 2 : d);
  }
  /* 技术类数值 → 文本（行情不可用时显示「暂无行情数据」） */
  function tnv(v, d) {
    var n = num(v);
    if (n !== null) return fmt(n, d == null ? 2 : d);
    return NET_DOWN ? TECH_NA : NA;
  }
  /* 比率 → 百分比文本（0.3811 → +38.1%） */
  function pctTxt(v, d) {
    var n = num(v);
    return n === null ? NA : signed(n * 100, d == null ? 1 : d) + '%';
  }
  function usdTxt(v, d) { var n = num(v); return n === null ? NA : '$' + fmt(n, d == null ? 2 : d); }
  function capTxt(v) {
    var n = num(v);
    if (n === null) return NA;
    if (Math.abs(n) >= 1e12) return fmt(n / 1e12, 2) + 'T';
    if (Math.abs(n) >= 1e9) return fmt(n / 1e9, 2) + 'B';
    if (Math.abs(n) >= 1e6) return fmt(n / 1e6, 1) + 'M';
    return fmt(n, 0);
  }
  function naIf(txt) { return txt === NA || txt === TECH_NA || txt === INSUFF; }
  function cell(k, txt, cls) {
    return '<div class="mx"><div class="k">' + k + '</div><div class="v ' +
      (naIf(txt) ? 'na' : '') + ' ' + (cls || '') + '">' + txt + '</div></div>';
  }
  function pctCls(v) { return v > 0 ? 'up' : (v < 0 ? 'down' : ''); }

  /* 评分配色（蓝色系，避免与涨跌红绿混淆） */
  function scoreColor(v) {
    if (v >= 85) return '#2b5cf0';
    if (v >= 75) return '#4a7bf0';
    if (v >= 65) return '#5b8def';
    if (v >= 55) return '#93a7c4';
    return '#b6bdc9';
  }
  function barCls(p) {
    if (p >= 85) return '';
    if (p >= 75) return 'lv2';
    if (p >= 65) return 'lv3';
    return 'warn';
  }

  /* Final Score 环形（null → 中心显示 —，不画进度） */
  function ring(score, size, label) {
    var v = num(score);
    var val = v === null ? 0 : Math.max(0, Math.min(100, v));
    var st = size >= 54 ? 5 : 4;
    var r = (size - st) / 2, c = 2 * Math.PI * r, off = c * (1 - val / 100);
    var fs = Math.round(size * (v === null ? 0.28 : (size >= 54 ? 0.30 : 0.33)));
    var txt = v === null ? NA : fmt(v, 1);
    return '<svg width="' + size + '" height="' + size + '" viewBox="0 0 ' + size + ' ' + size + '" style="display:block">' +
      '<circle cx="' + size / 2 + '" cy="' + size / 2 + '" r="' + r + '" fill="none" stroke="#eaedf3" stroke-width="' + st + '"/>' +
      (v === null ? '' :
        '<circle cx="' + size / 2 + '" cy="' + size / 2 + '" r="' + r + '" fill="none" stroke="' + scoreColor(v) + '" stroke-width="' + st + '" stroke-linecap="round" stroke-dasharray="' + c.toFixed(1) + '" stroke-dashoffset="' + off.toFixed(1) + '" transform="rotate(-90 ' + size / 2 + ' ' + size / 2 + ')"/>') +
      '<text x="50%" y="50%" text-anchor="middle" dy="0.34em" font-size="' + fs + '" font-weight="700" fill="' + (v === null ? '#b6bdc9' : '#14171d') + '" font-family="-apple-system,Segoe UI,Roboto,sans-serif">' + txt + '</text>' +
      '</svg>' + (label ? '<span class="rl">' + label + '</span>' : '');
  }
  /* 子项评分条（按各自满分归一化，如 Fundamental 满分 35） */
  function scoreRow(label, v, max) {
    var n = num(v);
    var p = (n === null || !max) ? 0 : Math.max(0, Math.min(100, n / max * 100));
    return '<div class="brow"><span class="bk">' + label + '</span>' +
      '<span class="bar"><i class="' + barCls(p) + '" style="width:' + p.toFixed(1) + '%"></i></span>' +
      '<span class="bv' + (n === null ? ' na' : '') + '">' + nv(n, 1) + '</span></div>';
  }

  /* =========================================================
     数据规范化：JSON → 内部视图模型
     ========================================================= */
  function normalize(data) {
    DATA = data;
    META = data.meta || {};
    MARKET = data.market || { assets: [], regime: {} };
    /* Actionable Options 口径：只有 Status=Active 且 Reward/Risk >= 2.0 才展示。
       Rejected 仍完整保留在 option_strategies.csv 底层数据中（审计/统计），
       此处仅在展示层过滤，绝不删除任何数据。 */
    OPTIONS = (data.options || []).filter(isActionableOption);
    REVIEW = data.review || {};
    HISTORY = data.history || [];
    QUANT = data.quant || {};
    MACRO = data.macro || null;
    REVIEWS = (REVIEW && Array.isArray(REVIEW.records)) ? REVIEW.records.slice() : [];

    /* Review 里程碑索引：严格按 Ticker + Rec_Date + Tag 关联 review.records[]（第 10D）。
       只建立索引、不重算任何里程碑值；同一事件若有多条 record，取 days_held 最大（最新一次 Review）。 */
    REV_MS = {};
    (REVIEWS || []).forEach(function (r) {
      if (!r) return;
      var k = msKey(r.ticker, r.rec_date, r.tag);
      var prev = REV_MS[k];
      if (!prev) { REV_MS[k] = r; return; }
      var dv = num(r.days_held), pv = num(prev.days_held);
      if (dv !== null && (pv === null || dv > pv)) REV_MS[k] = r;
    });

    var sc = (META.strategy_params && META.strategy_params.scoring) || {};
    MAX_F = num(sc.fundamental_weight) || 35;
    MAX_T = num(sc.technical_weight) || 25;
    MAX_R = num(sc.risk_weight) || 20;

    var ns = String(META.network_status || '').toLowerCase();
    NET_DOWN = ns.indexOf('unavailable') === 0 || ns.indexOf('error') >= 0;

    STOCKS = (data.stocks || []).map(function (s) {
      var tech = s.technical || {};
      var ohlcv = (s.ohlcv || []).map(function (b) {
        return {
          d: b.date || '', o: num(b.open), h: num(b.high),
          l: num(b.low), c: num(b.close), v: num(b.volume) || 0
        };
      }).filter(function (b) { return b.o !== null && b.h !== null && b.l !== null && b.c !== null; });

      return {
        raw: s,
        t: s.ticker || NA,
        n: s.name || s.ticker || NA,
        bucket: s.bucket === 'Core' ? 'core' : 'obs',
        bucketLabel: s.bucket || NA,
        status: s.status || '',
        /* 三个价格语义严格区分，互不替代：
           px        = 当前价（Current Price）
           recPrice  = 正式买入价（= 推荐日真实 Open，缺失为 null）
           prevClose = 前收（Prev Close） */
        px: num(s.price),
        recPrice: num(s.rec_price),
        pct: num(s.change_1d),
        prevClose: num(s.prev_close),
        s: {
          final: num(s.final_score), quant: num(s.quant_score), ai: num(s.ai_score),
          aiDisplay: s.ai_score_display || null,
          fund: num(s.fundamental_score), tech: num(s.technical_score), risk: num(s.risk_liquidity_score)
        },
        f: {
          peTTM: num(s.pe_ttm), peFwd: num(s.pe_forward), pb: num(s.pb), eps: num(s.eps_ttm),
          roe: num(s.roe), revGrowth: num(s.revenue_growth),
          earnGrowth: num(s.earnings_growth), margin: num(s.profit_margin),
          mcap: num(s.market_cap)
        },
        m: {
          rsi: num(tech.rsi), ma20: num(tech.ma20), ma50: num(tech.ma50),
          atr: num(tech.atr_abs), atrPct: num(s.atr_pct),
          k: num(tech.kdj_k), d: num(tech.kdj_d), j: num(tech.kdj_j),
          dif: num(tech.macd), dea: num(tech.macd_signal), hist: num(tech.macd_hist)
        },
        stop: num(s.stop_loss),
        stopMethod: s.stop_method || '',
        regime: s.market_regime || '',
        vix: num(s.vix),
        techStatus: tech.status || (ohlcv.length ? 'ok' : 'unavailable'),
        techReason: tech.reason || '',
        lastBar: tech.last_bar_date || null,
        ohlcv: ohlcv,
        ohlcvStatus: s.ohlcv_status || (ohlcv.length ? 'ok' : 'unavailable'),
        confCount: s.technical_confirmations || '',
        conf: s.technical_confirmation_signals || '',
        eventScore: num(s.event_score),
        bias: num(s.bias),
        adv: num(s.avg_dollar_volume_20d),
        rs: num(s.sector_rs_20d_pct),
        scanDate: s.scan_date || '',
        /* AI 六段：只透传 Scan 已落盘的原始文本，前端不生成、不补充任何文案 */
        ai: normAi(s.ai)
      };
    });

    OPT_BY_TK = {};
    OPTIONS.forEach(function (o) {
      var tk = o.ticker || NA;
      (OPT_BY_TK[tk] = OPT_BY_TK[tk] || []).push(o);
    });
  }

  /* =========================================================
     加载状态 / 错误处理（绝不白屏）
     ========================================================= */
  function setBoot(state, title, detail) {
    var el = $('#boot');
    if (!el) return;
    el.classList.remove('hidden');
    if (state === 'loading') {
      el.className = 'boot';
      el.innerHTML = '<div class="boot-row"><span class="spinner"></span><span>Loading market data…</span></div>';
      return;
    }
    el.className = 'boot err';
    el.innerHTML = '<div class="bt">' + title + '</div>' +
      '<div class="bd">' + detail + '</div>' +
      '<div class="bd" style="margin-top:6px">读取路径：<code>' + DATA_URL + '</code></div>' +
      '<div class="bmsg">详细错误已输出到浏览器 Console（console.error）。</div>';
  }
  function hideBoot() { var el = $('#boot'); if (el) el.classList.add('hidden'); }

  function fail(kind, title, detail, err) {
    console.error('[Dashboard] ' + kind + ' — ' + title, detail || '', err || '');
    setBoot('error', title, detail);
  }

  function boot() {
    setBoot('loading');
    if (typeof window.fetch !== 'function') {
      fail('unavailable', 'Dashboard data unavailable',
        '当前浏览器不支持 fetch，无法读取 JSON。请升级浏览器或改用本地 HTTP 服务打开。');
      return;
    }
    if (window.location && window.location.protocol === 'file:') {
      fail('unavailable', 'Dashboard data unavailable',
        '检测到通过 <code>file://</code> 直接打开，浏览器安全策略会拦截 fetch 读取本地 JSON。' +
        '请在项目根目录启动本地服务，例如 <code>python -m http.server 8000</code>，' +
        '然后访问 <code>http://127.0.0.1:8000/</code>。');
      return;
    }
    window.fetch(dataUrl(), { cache: 'no-store' })
      .then(function (res) {
        if (!res.ok) {
          var e1 = new Error('HTTP ' + res.status + ' ' + res.statusText);
          e1.kind = 'unavailable';
          throw e1;
        }
        return res.text();
      })
      .then(function (text) {
        var d;
        try { d = JSON.parse(text); }
        catch (err) {
          var e2 = new Error('JSON.parse 失败：' + err.message + '（响应长度 ' + text.length + ' 字节）');
          e2.kind = 'invalid';
          throw e2;
        }
        if (!d || typeof d !== 'object' || !Array.isArray(d.stocks)) {
          var e3 = new Error('顶层结构不正确，缺少 stocks 数组（实际 keys: ' + Object.keys(d || {}).join(', ') + '）');
          e3.kind = 'invalid';
          throw e3;
        }
        return d;
      })
      .then(function (d) {
        try {
          renderDashboard(d);
          /* 持仓 K 线单独文件（拆分 payload）：异步补载，失败就不画，不影响主数据 */
          fetch('dashboard/data/intraday.json?t=' + Date.now()).then(function (r) {
            return r.ok ? r.json() : null;
          }).then(function (x) {
            if (x && x.positions) {
              window.DATA = DATA;
              DATA.intraday = x.positions;
              try { renderPortfolio(); } catch (e) { /* 忽略 */ }
            }
          }).catch(function () { /* 拆分包缺失时静默降级 */ });
          /* 日线 K 线单独文件：补载后重绘 spark，并在详情打开时重画主图 */
          fetch('dashboard/data/ohlcv.json?t=' + Date.now()).then(function (r) {
            return r.ok ? r.json() : null;
          }).then(function (x) {
            if (!x || !x.positions) return;
            DATA.ohlcv = x.positions;
            STOCKS.forEach(function (s) {
              var raw = x.positions[String(s.t).toUpperCase()] || [];
              s.ohlcv = raw.map(function (b) {
                return {
                  d: b.date || '', o: num(b.open), h: num(b.high),
                  l: num(b.low), c: num(b.close), v: num(b.volume) || 0
                };
              }).filter(function (b) {
                return b.o !== null && b.h !== null && b.l !== null && b.c !== null;
              });
              if (s.ohlcv.length) s.ohlcvStatus = 'ok';
            });
            try { drawAllSparks(); } catch (e) { /* 忽略 */ }
            try { if (cur) drawDetailCharts(); } catch (e) { /* 忽略 */ }
          }).catch(function () { /* 拆分包缺失时静默降级 */ });
          /* 新闻单独文件：直接读 news_data.json（翻译后的 headline_cn 也在这里） */
          Promise.all([
            fetch('dashboard/data/news_data.json?t=' + Date.now()).then(function (r) { return r.ok ? r.json() : null; }),
            fetch('dashboard/data/news_translations.json?t=' + Date.now()).then(function (r) { return r.ok ? r.json() : null; })
          ]).then(function (pair) {
            var x = pair[0], tr = pair[1] || {};
            if (!x) return;
            var apply = function (it) {
              var h = (it && it.headline || '').trim();
              if (it && !it.headline_cn && h && tr[h]) it.headline_cn = tr[h];
            };
            (x.market_news || []).forEach(apply);
            Object.keys(x.ticker_news || {}).forEach(function (k) {
              (x.ticker_news[k] || []).forEach(apply);
            });
            DATA.news = x;
            DATA.translations = tr;
            try { renderNews(); } catch (e) { /* 忽略 */ }
            try { renderMacro(); } catch (e) { /* 忽略 */ }
          }).catch(function () { /* 新闻缺失时保持空态 */ });
        }
        catch (err) {
          console.error('[Dashboard] render failed:', err);
          var e4 = new Error((err && err.message) || String(err));
          e4.kind = 'invalid';
          throw e4;
        }
      })
      .catch(function (err) {
        var kind = err && err.kind || 'unavailable';
        if (kind === 'invalid') {
          fail('invalid', 'Invalid dashboard data',
            'JSON 已取回但无法解析为 Dashboard 数据结构：' + esc(String(err && err.message || err)), err);
        } else {
          fail('unavailable', 'Dashboard data unavailable',
            '无法读取 <code>' + DATA_URL + '</code>：' + esc(String(err && err.message || err)) +
            '。请先运行 <code>python dashboard_export.py</code> 生成该文件，并确认通过 HTTP 打开本页面。', err);
        }
      });
  }

  /* =========================================================
     渲染入口
     ========================================================= */
  /* ---------------- $50,000 Long-Term Portfolio ---------------- */
  /* 数据来源：portfolio_50000_*.csv（由 portfolio_50000.py 维护），
     经 dashboard_export.py 原样透传。前端只做展示与两位小数格式化，不重算盈亏。 */
  /* 持仓卡片：以 portfolio.positions[] 为主，按 ticker join STOCKS[] 取评分/技术面/AI/K线。 */
  function sparkHtml(s, small) {
    if (s && s.ohlcv && s.ohlcv.length > 1) {
      return '<canvas class="spark' + (small ? ' spark-sm' : '') + '" data-spark="' + esc(s.t) + '"></canvas>';
    }
    return '<div class="spark-na' + (small ? ' sm' : '') + '">K线数据暂不可用</div>';
  }

  function posTechFoot(s) {
    var m = s.m;
    var items = [
      ['MA20', tnv(m.ma20, 2)],
      ['MA50', tnv(m.ma50, 2)],
      ['RSI', nv(m.rsi, 1)],
      ['MACD', tnv(m.dif, 2)],
      ['KDJ', (m.k === null || m.d === null) ? NA : (fmt(m.k, 1) + '/' + fmt(m.d, 1))],
      ['ATR%', nv(m.atrPct, 2)]
    ];
    return '<div class="pos-foot">' + items.map(function (x) {
      return '<div><div class="fk">' + x[0] + '</div><div class="fv' + (naIf(x[1]) ? ' na' : '') + '">' + x[1] + '</div></div>';
    }).join('') + '</div>';
  }

  /* 扩展时段标签：盘前 / 盘后 / 盘中（按 ET 时点的小时判断）。 */
  function extLabel(t) {
    var m = /(\d{1,2}):(\d{2})/.exec(t || '');
    if (!m) return '盘后';
    var h = parseInt(m[1], 10), mi = parseInt(m[2], 10);
    var mins = h * 60 + mi;
    if (mins < 9 * 60 + 30) return '盘前';
    if (mins >= 16 * 60) return '盘后';
    return '盘中';
  }

  /* p: portfolio.positions[] 条目；s: STOCKS[] 里同 ticker 的详情（找不到则 null → 降级只显示持仓字段） */
  /* 持仓卡片：当日 5 分钟 K 线 + 止损价横线（内联 SVG，无第三方库） */
  function klineHtml(p) {
    var it = ((typeof DATA !== 'undefined' && DATA.intraday &&
      DATA.intraday[String(p.ticker || '').toUpperCase()])) || (p && p.intraday);
    var bars = it && it.bars;
    if (!bars || !bars.length) return '';
    var stop = num(p.stop_loss_price);
    if (stop === null) stop = numLoose(p.stop_loss);
    var entry = num(p.entry_price);
    var w = 168, h = 44, pad = 2;
    var hi = -Infinity, lo = Infinity;
    bars.forEach(function (b) {
      if (b[2] > hi) hi = b[2];
      if (b[3] < lo) lo = b[3];
    });
    /* 止损 / 成本都纳入纵轴，横线才不会被裁掉 */
    [stop, entry].forEach(function (v) {
      if (v === null) return;
      if (v > hi) hi = v;
      if (v < lo) lo = v;
    });
    var span = (hi - lo) || 1;
    var step = (w - pad * 2) / bars.length;
    var bw = Math.max(1, step * 0.55);
    var y = function (v) { return pad + (hi - v) / span * (h - pad * 2); };
    var parts = bars.map(function (b, i) {
      var x = pad + step * i + step / 2;
      var up = b[4] >= b[1];
      var col = up ? 'var(--up)' : 'var(--down)';
      var o = y(b[1]), c = y(b[4]);
      var tip = esc(b[0] + '  O ' + fmt(b[1], 2) + '  H ' + fmt(b[2], 2) +
        '  L ' + fmt(b[3], 2) + '  C ' + fmt(b[4], 2));
      return '<g><title>' + tip + '</title>' +
        '<line x1="' + x.toFixed(2) + '" y1="' + y(b[2]).toFixed(2) +
        '" x2="' + x.toFixed(2) + '" y2="' + y(b[3]).toFixed(2) +
        '" stroke="' + col + '" stroke-width="1"/>' +
        '<rect x="' + (x - bw / 2).toFixed(2) + '" y="' + Math.min(o, c).toFixed(2) +
        '" width="' + bw.toFixed(2) + '" height="' + Math.max(1, Math.abs(c - o)).toFixed(2) +
        '" fill="' + col + '"/></g>';
    }).join('');
    var stopLine = '';
    if (stop !== null) {
      var sy = y(stop).toFixed(2);
      stopLine = '<line x1="' + pad + '" y1="' + sy + '" x2="' + (w - pad) + '" y2="' + sy +
        '" stroke="var(--down)" stroke-width="1" stroke-dasharray="3 2" opacity="0.9"/>';
    }
    var entryLine = '';
    if (entry !== null) {
      var ey = y(entry).toFixed(2);
      entryLine = '<line x1="' + pad + '" y1="' + ey + '" x2="' + (w - pad) + '" y2="' + ey +
        '" stroke="#3b82f6" stroke-width="1" stroke-dasharray="4 2" opacity="0.85"/>';
    }
    var last = bars[bars.length - 1];
    var first = bars[0];
    var chg = first[1] ? (last[4] / first[1] - 1) * 100 : null;
    return '<div class="pos-kline">' +
      '<svg viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="none">' + parts + stopLine + entryLine + '</svg>' +
      '<div class="pk-axis"><span>' + esc(bars[0][0]) + '</span>' +
        '<span>' + esc(bars[Math.floor(bars.length / 2)][0]) + '</span>' +
        '<span>' + esc(bars[bars.length - 1][0]) + '</span></div>' +
      '<div class="pk-meta">今日 5m' +
        (bars.length ? ' · ' + esc(bars[0][0]) + '-' + esc(bars[bars.length - 1][0]) : '') +
        (it.date ? ' · ' + esc(it.date) : '') +
        (chg === null ? '' : ' · <b class="' + (chg >= 0 ? 'up' : 'down') + '">' +
          (chg >= 0 ? '+' : '') + fmt(chg, 2) + '%</b>') +
        (entry === null ? '' : ' · <b class="pk-entry">成本 $' + fmt(entry, 2) + '</b>') +
        (stop === null ? '' : ' · <b class="down">止损 $' + fmt(stop, 2) + '</b>') + '</div>' +
      '</div>';
  }

  function positionCard(p, s) {
    var tk = String(p.ticker || '').toUpperCase();
    var up = num(p.unrealized_pnl) || 0;
    var rt = num(p.unrealized_pnl_pct) || 0;
    var upCls = up > 0 ? 'up' : (up < 0 ? 'down' : 'flat');

    var extLine = (p.extended_price != null && p.extended_price !== '')
      ? '<div class="pos-ext">' + extLabel(p.extended_time) + ' $' + nv(p.extended_price, 2)
        + (p.extended_time ? ' (' + esc(p.extended_time) + ')' : '') + '</div>'
      : '';

    var head = '<div class="pos-top">' +
      '<div class="pos-id">' +
      '<div class="pos-tk">' + esc(tk) + '</div>' +
      '<div class="pos-nm">' + esc(s ? s.n : '') + '</div>' +
      '<div class="pos-px">$' + nv(p.current_price, 2) + '</div>' +
      extLine +
      '</div>' +
      (s ? '<div class="pos-ring">' + ring(s.s.final, 54, 'Final') + '</div>' : '') +
      '</div>' + (typeof klineHtml === 'function' ? klineHtml(p) : '');

    var quick = s
      ? '<div class="pos-quick">' +
        '<span class="qb">Quant ' + nv(s.s.quant, 1) + '</span>' +
        '<span class="qb">AI ' + nv(s.s.ai, 1) + '</span>' +
        '<span class="qb g">' + esc(s.bucketLabel || '') + '</span>' +
        '</div>'
      : '';

    var bars = s
      ? '<div class="bars">' +
        scoreRow('Quant', s.s.quant, 100) +
        scoreRow('AI', s.s.ai, 100) +
        scoreRow('Fundamental', s.s.fund, MAX_F) +
        scoreRow('Technical', s.s.tech, MAX_T) +
        scoreRow('Risk', s.s.risk, MAX_R) +
        '</div>'
      : '';

    var foot = s ? posTechFoot(s) : '';

    /* 风控两行：止损价 / 止盈价。
       策略真相（review.py）：
         · 每笔持仓都有一条 Stop_Loss（硬止损）；
         · 「止盈」不是独立目标价，而是移动止盈——浮盈 ≥ breakeven_trigger_pct 后把
           止损抬到保本，≥ profit_lock_1/2/3_pct 时按回撤锁利；
         · 因此止损线一旦抬到入场价上方，同一价格既是止损线也是止盈线。
       卡片把两者都写出来，未激活时明确显示"保本待激活"而不是编一个目标价。 */
    var stopP = (p.stop_loss_price != null) ? num(p.stop_loss_price) : numLoose(p.stop_loss);
    var entryP = num(p.entry_price);
    var curP = num(p.current_price);
    var sgn = function (v) { return v > 0 ? '+' : ''; };
    var pctTo = function (a, b) { return (a / b - 1) * 100; };   // a 相对 b 的百分比

    var stopTxt = p.stop_loss || NA;
    if (stopP != null) {
      stopTxt = '$' + fmt(stopP, 2);
      if (curP) stopTxt += '（距现价 ' + sgn(pctTo(stopP, curP)) + fmt(pctTo(stopP, curP), 1) + '%）';
    }
    var stopCell = '<div><span class="pmk">止损价</span><b class="down">' + esc(stopTxt) + '</b></div>';

    var takeInfo = takeProfitInfo(stopP, entryP, curP);
    var takeCell = '<div title="止盈＝移动止盈：浮盈达标后抬高止损线；未激活时显示的是下一档目标参考价，不是固定出场价">' +
      '<span class="pmk">止盈价</span><b class="' + takeInfo.cls + '">' + esc(takeInfo.txt) + '</b></div>';
    var riskBar = '';
    if (stopP != null && entryP && curP != null && curP > 0 && stopP > 0) {
      var lo = Math.min(stopP, entryP, curP), hi = Math.max(stopP, entryP, curP);
      if (hi > lo) {
        var pad = (hi - lo) * 0.12;
        lo -= pad; hi += pad;
        var pos = function (v) {
          return Math.max(0, Math.min(100, (v - lo) / (hi - lo) * 100)).toFixed(1);
        };
        // 色带：[a,b] 映射到轨道百分比；a/b 顺序不限
        var zone = function (a, b, cls) {
          var x1 = parseFloat(pos(Math.min(a, b)));
          var x2 = parseFloat(pos(Math.max(a, b)));
          if (x2 - x1 <= 0.1) return '';
          return '<span class="prb-zone ' + cls + '" style="left:' + x1.toFixed(1) +
            '%;width:' + (x2 - x1).toFixed(1) + '%"></span>';
        };
        var zones = '';
        if (stopP < entryP) zones += zone(stopP, entryP, 'down');   // 风险区：止损→入场
        // 盈利区：入场→max(现价, 移动止盈线)；现价低于入场（浮亏）时不画绿段
        var greenHi = Math.max(curP, stopP);
        if (greenHi > entryP) zones += zone(entryP, greenHi, 'up');
        var distStop = (stopP / curP - 1) * 100;      // 止损线在当前价下方多少
        var distEntry = (curP / entryP - 1) * 100;    // 现价相对入场价
        riskBar = '<div class="pos-risk">' +
          '<div class="prb-track">' + zones +
            '<i class="prb-stop" style="left:' + pos(stopP) + '%" title="止损 $' + fmt(stopP, 2) + '"></i>' +
            '<i class="prb-entry" style="left:' + pos(entryP) + '%" title="入场 $' + fmt(entryP, 2) + '"></i>' +
            '<i class="prb-cur" style="left:' + pos(curP) + '%" title="现价 $' + fmt(curP, 2) + '"></i>' +
          '</div>' +
          '<div class="prb-legend">' +
            '<span class="prb-s">止损 $' + fmt(stopP, 2) + '（距现价 ' +
              sgn(distStop) + fmt(distStop, 1) + '%）</span>' +
            '<span class="prb-e">入场 $' + fmt(entryP, 2) + '（' +
              sgn(distEntry) + fmt(distEntry, 1) + '%）</span>' +
            '<span class="prb-c">现价 $' + fmt(curP, 2) + '</span>' +
          '</div>' +
          '<div class="prb-keys">' +
            '<span class="prb-k up">▲ 盈利区（入场 → 现价/止盈线）</span>' +
            '<span class="prb-k down">▼ 风险区（止损 → 入场）</span>' +
          '</div>' +
        '</div>';
      }
    }

    var meta = '<div class="pos-meta">' +
      '<div><span class="pmk">股数</span><b>' + (p.shares == null ? NA : p.shares) + '</b></div>' +
      '<div><span class="pmk">Entry</span><b>$' + nv(p.entry_price, 2) + '</b></div>' +
      '<div><span class="pmk">市值</span><b>$' + nv(p.market_value, 2) + '</b></div>' +
      '<div><span class="pmk">浮盈</span><b class="' + upCls + '">' + (up > 0 ? '+' : '') + '$' + nv(up, 2) +
      ' (' + (rt > 0 ? '+' : '') + nv(rt, 2) + '%)</b></div>' +
      '<div><span class="pmk">权重</span><b>' + nv(p.weight_pct, 2) + '%</b></div>' +
      '<div><span class="pmk">持有</span><b>' + (p.holding_days == null ? NA : p.holding_days) + ' 天</b></div>' +
      stopCell + takeCell +
      '</div>';

    /* 单笔风险金额：(入场 − 止损) × 股数，再除以总权益。
       止损已抬到入场上方时本金风险为 0，改显「已锁定金额」。 */
    var riskAmtHtml = '';
    var shNum = num(p.shares);
    if (stopP != null && entryP && shNum) {
      var betRisk = (entryP - stopP) * shNum;
      var pfEq = num((DATA && DATA.portfolio) ? DATA.portfolio.total_equity : null);
      if (betRisk > 0) {
        var betPct = (pfEq && pfEq > 0) ? betRisk / pfEq * 100 : null;
        riskAmtHtml = '<div class="pos-riskamt">最大亏损 <b class="down">-$' + fmt(betRisk, 2) + '</b>' +
          (betPct != null ? '（' + fmt(betPct, 1) + '% 权益）' : '') + '</div>';
      } else {
        riskAmtHtml = '<div class="pos-riskamt">止损已高于入场 <b class="up">锁定 +$' +
          fmt((stopP - entryP) * shNum, 2) + '</b></div>';
      }
    }
    var noStopWarn = (stopP == null)
      ? '<div class="pos-warn">⚠️ 无有效止损：盘中止损不会保护这笔持仓</div>' : '';

    return '<article class="poscard' + (s ? '' : ' poscard-na') + '" data-tk="' + esc(tk) + '">' +
      head + quick + (s ? sparkHtml(s, false) : '') + bars + foot + meta +
      riskBar + riskAmtHtml + noStopWarn +
      '</article>';
  }

  /* 止盈价计算（展示口径，不改策略）。持仓卡片与个股详情共用同一套文案：
     · 止损线已抬到入场价上方 → 同一价格即移动止盈价（显示「锁定 +x%」）；
     · 未激活 → 下一档锁利「目标参考价」= 入场 × (1 + 阈值%)，并标注是目标参考，
       真实出场仍是止损线被触发；
     · 阈值来自 DATA.portfolio.exit_rules（strategy_params.exit），缺失则回退保本文案。 */
  function takeProfitInfo(stopP, entryP, curP) {
    var out = { txt: NA, cls: '' };
    var exitRules = (DATA && DATA.portfolio && DATA.portfolio.exit_rules) || {};
    var beTrig = num(exitRules.breakeven_trigger_pct);
    var tiers = [];
    if (beTrig != null) tiers.push({ pct: beTrig, act: '抬保本' });
    [1, 2, 3].forEach(function (i) {
      var t = num(exitRules['profit_lock_' + i + '_pct']);
      var dd = num(exitRules['profit_lock_' + i + '_drawdown_pct']);
      if (t != null) tiers.push({ pct: t, act: dd != null ? ('锁 ' + fmt(dd, 0) + '% 回撤') : '锁利' });
    });
    tiers.sort(function (a, b) { return a.pct - b.pct; });

    var pctTo = function (a, b) { return (a / b - 1) * 100; };
    if (stopP != null && entryP && stopP >= entryP) {
      out.txt = '$' + fmt(stopP, 2) + '（锁定 +' + fmt(pctTo(stopP, entryP), 1) + '%）';
      out.cls = 'up';
    } else if (entryP && curP) {
      var pnlPct = pctTo(curP, entryP);
      var next = null;
      for (var i = 0; i < tiers.length; i++) {
        if (pnlPct < tiers[i].pct) { next = tiers[i]; break; }
      }
      if (next) {
        out.txt = '$' + fmt(entryP * (1 + next.pct / 100), 2) +
          '（目标参考 +' + fmt(next.pct, 0) + '% · ' + next.act + '）';
        out.cls = 'flat';
      } else if (tiers.length) {
        out.txt = '已达最高锁利档' + (stopP != null ? ' · 现止盈价 $' + fmt(stopP, 2) : '');
        out.cls = 'flat';
      } else {
        out.txt = '$' + fmt(entryP, 2) + '（保本待激活，浮盈达标后抬保本）';
        out.cls = 'flat';
      }
    } else if (entryP) {
      out.txt = '$' + fmt(entryP, 2) + '（保本待激活，浮盈达标后抬保本）';
      out.cls = 'flat';
    }
    return out;
  }

  /* 盘中机械止损横幅：扫描 pf.transactions 中 Reason="Intraday Stop Loss" 的 SELL，
     在持仓区下方展示"🔴 盘中止损"徽章 + 触发价 + 原因（AI 回填后原因会变）。
     只展示「最新交易日」触发的盘中止损：标题此前写"今日触发"却列出全部历史，
     与事实不符；这里以流水最大日期为锚，历史止损请到「已止损记录」板块看。
     注：dashboard_export.build_portfolio 只保留 Status=OPEN 的持仓，CLOSED 仓位不进 positions[]，
     故盘中止损经由交易流水展示，而非 positionCard。 */
  function renderIntradayStops(pf) {
    var txEl = document.querySelector('#pfTxns');   // 自行获取，避免依赖外层局部变量作用域
    if (!txEl) return;
    var ts = pf.transactions || [];
    var maxDate = '';
    ts.forEach(function (t) {
      var d = String(t.date || '');
      if (d && d > maxDate) maxDate = d;
    });
    var stops = ts.filter(function (t) {
      if (String(t.action || '').toUpperCase() !== 'SELL') return false;
      if (String(t.reason || '') !== 'Intraday Stop Loss') return false;
      return !maxDate || String(t.date || '') === maxDate;
    });
    if (window.__intradayStopEl && window.__intradayStopEl.parentNode) {
      window.__intradayStopEl.parentNode.removeChild(window.__intradayStopEl);
      window.__intradayStopEl = null;
    }
    if (!stops.length) return;
    var rows = stops.map(function (t) {
      var reasonTxt = t.reason || 'Intraday Stop Loss';
      return '<div class="is-row">' +
        '<span class="is-tk">' + esc(t.ticker || NA) + '</span>' +
        '<span class="is-px">$' + nv(t.price, 2) + '</span>' +
        '<span class="is-tag">🔴 盘中止损</span>' +
        '<span class="is-reason">' + esc(reasonTxt) + '</span>' +
        '</div>';
    }).join('');
    var banner = document.createElement('div');
    banner.className = 'intraday-stop';
    banner.innerHTML = '<div class="is-hd">⚠️ 盘中机械止损（' +
      esc(maxDate || '最新交易日') + ' 触发）</div>' + rows;
    txEl.parentNode.insertBefore(banner, txEl);
    window.__intradayStopEl = banner;
  }

  /* AI 目标持仓板块：读 DATA.portfolio.target（dashboard_export 在 ENABLE_TARGET_FILE=1 时注入）。
     target 为 null/空 → 静默隐藏；否则渲染 Ticker + Action + 数量 + 参考价 + 理由（点击展开）。 */
  function renderTarget() {
    var el = $('#pfTarget');
    if (!el) return;
    var pf = DATA.portfolio;
    var target = pf && pf.target;
    if (!target || !target.length) {
      el.hidden = true;
      el.innerHTML = '';
      return;
    }
    el.hidden = false;
    var rows = target.map(function (t) {
      var act = (t.action || '').toUpperCase();
      var actCls = act === 'BUY' ? 'buy' : (act === 'SELL' ? 'sell' : 'hold');
      var price = (t.ref_price != null && t.ref_price !== '') ? '$' + nv(t.ref_price, 2) : NA;
      var shares = (t.target_shares == null) ? NA : t.target_shares;
      var reason = t.ai_reason || '';
      // 盘前目标必须带风控线：止损价来自 portfolio_50000_target.csv 的 Stop_Loss，
      // 同时给出相对参考价的跌幅，便于一眼判断这笔计划的单笔风险。
      var stopP = (t.stop_loss_price != null) ? num(t.stop_loss_price) : numLoose(t.stop_loss);
      var refP = num(t.ref_price);
      var stopTxt = '', stopPctTxt = '';
      if (stopP != null) {
        stopTxt = '$' + fmt(stopP, 2);
        if (refP) stopPctTxt = fmt((stopP / refP - 1) * 100, 1) + '%';
      } else if (t.stop_loss) {
        stopTxt = String(t.stop_loss);
      }
      var stopHtml = stopTxt
        ? '<span class="at-stop">止损 <b>' + esc(stopTxt) + '</b>' +
          (stopPctTxt ? '<i>' + esc(stopPctTxt) + '</i>' : '') + '</span>'
        : '<span class="at-stop na">止损 ' + NA + '</span>';

      /* 计划 vs 实际（后端 _augment_target_actuals 已算好，这里只渲染）：
         实际股数/入场价/日期来自 $50k 账本 positions；差异与状态一目了然。 */
      var fillHtml = '';
      if (t.fill_status) {
        var fmap = { pending: '待建仓', partial: '部分建仓', aligned: '已对齐',
                     over: '超配', exit_pending: '待清仓' };
        var fcls = { pending: 'flat', partial: 'warn', aligned: 'up',
                     over: 'warn', exit_pending: 'warn' }[t.fill_status] || 'flat';
        var bits = [];
        if (t.actual_shares != null) bits.push('实际 ' + t.actual_shares + ' 股');
        if (t.actual_entry_price != null) {
          bits.push('@ $' + fmt(t.actual_entry_price, 2) +
            (t.actual_entry_date ? '（' + t.actual_entry_date + '）' : ''));
        }
        if (t.shares_delta) bits.push('差 ' + (t.shares_delta > 0 ? '+' : '') + t.shares_delta + ' 股');
        if (t.entry_price_diff_pct != null) {
          bits.push('参考价差 ' + (t.entry_price_diff_pct > 0 ? '+' : '') +
            fmt(t.entry_price_diff_pct, 2) + '%');
        }
        if (t.stop_loss_price != null && t.actual_stop_loss_price != null &&
            t.stop_loss_price !== t.actual_stop_loss_price) {
          bits.push('止损 计划 $' + fmt(t.stop_loss_price, 2) +
            ' / 实际 $' + fmt(t.actual_stop_loss_price, 2));
        }
        fillHtml = '<div class="at-fill"><span class="at-fs ' + fcls + '">' +
          esc(fmap[t.fill_status] || t.fill_status) + '</span>' +
          '<span class="at-fd">' + esc(bits.join(' · ')) + '</span></div>';
      }

      return '<div class="at-row">' +
        '<div class="at-head">' +
          '<span class="at-tk">' + esc(t.ticker || NA) + '</span>' +
          '<span class="at-act ' + actCls + '">' + esc(act || NA) + '</span>' +
          '<span class="at-shares">×' + esc(String(shares)) + '</span>' +
          '<span class="at-price">' + price + '</span>' +
        '</div>' +
        '<div class="at-risk">' + stopHtml + '</div>' +
        fillHtml +
        (reason ? '<div class="at-reason" onclick="this.classList.toggle(\'open\')">' + esc(reason) + '</div>' : '') +
      '</div>';
    }).join('');
    var sub = (target[0] && target[0].scan_date) ? 'Scan ' + esc(target[0].scan_date) + ' · 点击理由展开' : '盘前目标 · 点击理由展开';
    el.innerHTML = '<div class="sec-h sub"><h3>AI 目标持仓</h3><span class="sec-sub">' + sub + '</span></div>' +
      '<div class="at-list">' + rows + '</div>';
  }

  /* 快照落后提示：权益快照日之后仍有成交时，汇总已按流水滚动，
     这里必须显式说明，避免用户把"滚动后的现在"误读成"快照当天的数据"。 */
  function txnFreshNote(pf) {
    var rolled = (pf && pf.rolled_txns) || 0;
    if (!rolled) return '';
    return '<div class="pf-note2">数据截至 ' + esc(pf.asof || NA) +
      '：其中 ' + rolled + ' 笔成交发生在权益快照（' + esc(pf.snapshot_asof || NA) +
      '）之后，已按交易流水滚动计入现金与盈亏。</div>';
  }

  function renderPortfolio() {
    var pf = DATA.portfolio;
    var sumEl = $('#pfSummary'), posEl = $('#pfPositions'),
        txEl = $('#pfTxns'), cv = $('#pfCurve');
    if (!sumEl) return;

    if (!pf) {
      sumEl.innerHTML = '<div class="mx"><div class="k">状态</div>' +
        '<div class="v na">尚未初始化（首次 Review 运行后自动建立）</div></div>';
      if (posEl) posEl.innerHTML = '';
      if (txEl) txEl.innerHTML = '';
      if (cv) cv.style.display = 'none';
      return;
    }
    if (cv) cv.style.display = '';

    // --- 概览 ---
    var tp = num(pf.total_pnl) || 0;
    var ret = num(pf.return_pct) || 0;
    var cells = '';
    cells += cell('Initial Capital', '$' + nv(pf.initial_capital, 2));
    cells += cell('Total Equity', '$' + nv(pf.total_equity, 2));
    cells += cell('Total PnL', (tp > 0 ? '+' : '') + '$' + nv(tp, 2), pctCls(tp));
    cells += cell('Return %', (ret > 0 ? '+' : '') + nv(ret, 2) + '%', pctCls(ret));
    cells += cell('Cash', '$' + nv(pf.cash, 2));
    cells += cell('Stock Value', '$' + nv(pf.stock_value, 2));
    cells += cell('Realized PnL', '$' + nv(pf.realized_pnl, 2), pctCls(num(pf.realized_pnl)));
    cells += cell('Unrealized PnL', '$' + nv(pf.unrealized_pnl, 2), pctCls(num(pf.unrealized_pnl)));
    cells += cell('持仓只数', (pf.open_positions == null ? NA : pf.open_positions) + ' 只' +
      (pf.open_pct == null ? '' : '（股票 ' + pf.open_pct + '%）'));

    /* 组合最大风险：Σ(入场 − 止损) × 股数（只统计止损在入场下方的持仓），
       再除以总权益。全部来自 positions 现有字段，不做任何策略推断。 */
    var ps = pf.positions || [];
    var riskAmt = 0, noStopN = 0;
    ps.forEach(function (p) {
      var sp = (p.stop_loss_price != null) ? num(p.stop_loss_price) : numLoose(p.stop_loss);
      var ep = num(p.entry_price), sh = num(p.shares);
      if (sp == null) { noStopN++; return; }
      if (ep != null && sh != null && sp < ep) riskAmt += (ep - sp) * sh;
    });
    var eqn = num(pf.total_equity);
    var riskPct = (eqn && eqn > 0) ? riskAmt / eqn * 100 : null;
    cells += cell('组合最大风险',
      riskPct == null ? NA : fmt(riskPct, 2) + '%（$' + fmt(riskAmt, 2) + '）',
      riskPct != null && riskPct > 10 ? 'down' : '');
    if (noStopN > 0) cells += cell('无止损持仓', noStopN + ' 只', 'down');
    cells += cell('Start Date', esc(pf.start_date || NA));
    sumEl.innerHTML = '<div class="matrix">' + cells + '</div>' +
      txnFreshNote(pf);

    // --- 持仓（卡片网格：positions[] 主表，按 ticker join STOCKS[]）---
    if (!ps.length) {
      posEl.innerHTML = '<div class="mx"><div class="k">当前持仓</div>' +
        '<div class="v na">空仓（等待新的 Core 推荐触发建仓）</div></div>';
    } else {
      var stockByTk = {};
      STOCKS.forEach(function (s) { if (s.t) stockByTk[String(s.t).toUpperCase()] = s; });
      posEl.innerHTML = ps.map(function (p) {
        var s = stockByTk[String(p.ticker || '').toUpperCase()] || null;
        return positionCard(p, s);
      }).join('');
    }

    // --- 盘中机械止损横幅（从交易流水展示）---
    renderIntradayStops(pf);

    // --- 最近交易 ---
    var ts = pf.transactions || [];
    if (!ts.length) {
      txEl.innerHTML = '';
    } else {
      var missingTime = false;
      ts.forEach(function (t) { if (!t.time) missingTime = true; });
      var th = '<div class="pf-hd">Recent Portfolio Transactions' +
        '<span class="pf-note">美东时间 ET' +
        (missingTime ? ' · 部分历史成交未记录时刻' : '') + '</span></div>' +
        '<div class="pf-wrap"><table class="pf-tbl"><thead><tr><th>Date</th><th>Action</th><th>Ticker</th>' +
        '<th>Shares</th><th>Price</th><th>Amount</th><th>Realized PnL</th><th>Holding</th><th>Reason</th>' +
        '</tr></thead><tbody>';
      ts.forEach(function (t) {
        var rp = num(t.realized_pnl);
        th += '<tr>' +
          '<td class="pf-date">' + esc(t.date || NA) + txnTimeHtml(t) + '</td>' +
          '<td class="' + (String(t.action).toUpperCase() === 'BUY' ? 'up' : 'down') + '">' +
          esc(t.action || NA) + '</td>' +
          '<td class="tk">' + esc(t.ticker || NA) + '</td>' +
          '<td>' + (t.shares == null ? NA : t.shares) + '</td>' +
          '<td>$' + nv(t.price, 2) + '</td>' +
          '<td>$' + nv(t.amount, 2) + '</td>' +
          '<td class="' + (rp ? pctCls(rp) : '') + '">' +
          (rp == null ? NA : (rp > 0 ? '+' : '') + '$' + nv(rp, 2)) + '</td>' +
          txnHoldingHtml(t) +
          '<td class="rsn">' + esc(t.reason || NA) + '</td>' +
          '</tr>';
      });
      th += '</tbody></table></div>';
      txEl.innerHTML = th;
    }

    drawPortfolioCurve(pf);
  }

  /* ---------------- 交易流水：成交时刻 / 持有时间 ----------------
     字段全部来自 dashboard_export.build_portfolio（后端单一数据源）：
       time          : 本笔成交时刻 HH:MM（美东）｜历史无侧车 → null
       entry_date/time : 买入日/时（SELL 行由后端按 Unit 配对回填）
       exit_date/time  : 卖出日/时（BUY 行已平仓时回填，未平仓为 null）
       holding_days   : 净持有天数（未平仓 BUY 以最新快照日为基准）
       holding_hours  : 首尾都有时刻时的持有总小时数（否则 null）
       holding_open   : BUY 未平仓 = true
     铁律：缺失显示 "—"，绝不按 0 / 当天 / 猜测时间填充。 */
  function txnTimeHtml(t) {
    return t.time ? '<span class="pf-time">' + esc(String(t.time)) + '</span>' : '';
  }

  function shortDT(d, tm) {
    var s = d ? String(d).slice(5) : '';          /* YYYY-MM-DD → MM-DD */
    if (!tm) return s;
    return s ? (s + ' ' + tm) : String(tm);
  }

  /* 持有时间文本：两端都有成交时刻 → 天+小时；否则退化为天数；未知 → '' */
  function holdText(t) {
    if (t.holding_hours != null) {
      return t.holding_hours >= 24
        ? (Math.floor(t.holding_hours / 24) + ' 天 ' + (t.holding_hours % 24) + ' 小时')
        : (t.holding_hours + ' 小时');
    }
    if (t.holding_days != null) return t.holding_days + ' 天';
    return '';
  }

  function txnHoldingHtml(t) {
    var entryD = t.entry_date || null, entryT = t.entry_time || null;
    var exitD = t.exit_date || null, exitT = t.exit_time || null;
    var main = NA, sub = '', tip = '';

    if (t.holding_open && entryD) {
      main = '持有中' + (t.holding_days == null ? '' : ' · ' + t.holding_days + ' 天');
      sub = '自 ' + shortDT(entryD, entryT);
    } else if (entryD && exitD) {
      if (t.holding_hours != null) {
        main = (t.holding_hours >= 24)
          ? (Math.floor(t.holding_hours / 24) + ' 天 ' + (t.holding_hours % 24) + ' 小时')
          : (t.holding_hours + ' 小时');
      } else if (t.holding_days != null) {
        main = t.holding_days + ' 天';
      }
      sub = shortDT(entryD, entryT) + ' → ' + shortDT(exitD, exitT);
    } else if (exitD) {
      sub = '卖出 ' + shortDT(exitD, exitT);
    } else if (entryD) {
      sub = '买入 ' + shortDT(entryD, entryT);
    }

    if (entryD) tip = '买入 ' + entryD + (entryT ? ' ' + entryT : '');
    if (exitD) tip += (tip ? ' → ' : '') + '卖出 ' + exitD + (exitT ? ' ' + exitT : '');
    return '<td class="pf-hold"' + (tip ? ' title="' + esc(tip) + '"' : '') + '>' +
      '<div class="pf-hold-main">' + main + '</div>' +
      (sub ? '<div class="pf-hold-sub">' + esc(sub) + '</div>' : '') +
      '</td>';
  }

  /* 月度汇总：优先用后端基于【全量流水】算好的 portfolio.closed_months
     （不受 transactions 20 条截断影响）；后端缺失时退回本板块已筛选记录聚合。
     kind: 'stop' | 'profit' */
  function monthSummaryHtml(kind, list, label) {
    var pf = DATA && DATA.portfolio;
    var months = (pf && pf.closed_months) || null;
    var chips = [];

    if (months && months.length) {
      chips = months.map(function (m) {
        var b = (kind === 'profit') ? m.profit : m.stop;
        if (!b || !b.n) return '';
        return '<span class="stp-mchip">' + esc(m.month || '') + ' · ' + b.n + ' 笔 · ' +
          ((b.pnl || 0) >= 0 ? '+$' : '-$') + fmt(Math.abs(b.pnl || 0), 2) + '</span>';
      }).filter(Boolean);
    } else if (list && list.length) {
      var by = {}, order = [];
      list.forEach(function (t) {
        var m = String(t.date || '').slice(0, 7);
        if (!m) return;
        if (!by[m]) { by[m] = { n: 0, pnl: 0 }; order.push(m); }
        by[m].n++;
        var rp = num(t.realized_pnl);
        if (rp !== null) by[m].pnl += rp;
      });
      order.sort().reverse();
      chips = order.map(function (m) {
        var x = by[m];
        return '<span class="stp-mchip">' + esc(m) + ' · ' + x.n + ' 笔 · ' +
          (x.pnl >= 0 ? '+$' : '-$') + fmt(Math.abs(x.pnl), 2) + '</span>';
      });
    }

    if (!chips.length) return '';
    return '<div class="stp-months">' + (label ? '<span class="stp-mlab">' + esc(label) + '</span>' : '') +
      chips.join('') + '</div>';
  }

  /* 已止损记录板块（近 30 天）：纯前端只读 portfolio.transactions，
     筛选 Action=SELL 且 Reason 含 "Stop Loss" 的记录，按日期降序展示。
     兼容两种真实写法：`Stop_Loss_Hit`（账本，Review exit）与 `Stop Loss`（盘中止损）。
     注意：止盈离场 `Trailing_Profit_Take` 不含 stop-loss 语义，按设计排除在本板块外。
     字段来源（dashboard_export.build_portfolio 透传）：
       date / time / ticker / action / shares / price(成交价=退出价) / amount /
       realized_pnl / reason / entry_price / entry_date / entry_time /
       holding_days / holding_hours
     说明：
       · transactions 后端只保留最近 20 条（不分 action，见 dashboard_export.py），
         故本板块可见范围受此上限约束；止损离场多为近期事件，实践中可见。
       · 入场价优先用配对出的 entry_price；老数据缺失时退回
         cost_basis = amount - realized_pnl 反推，绝不捏造。 */
  function renderStopped() {
    var subEl = $('#stoppedSub'), bodyEl = $('#stoppedBody');
    if (!subEl || !bodyEl) return;
    var pf = DATA && DATA.portfolio;
    var ts = (pf && pf.transactions) || [];

    if (!ts.length) {
      subEl.textContent = '—';
      bodyEl.innerHTML = '<div class="mx"><div class="k">已止损记录</div>' +
        '<div class="v na">暂无止损记录</div></div>';
      return;
    }

    // 锚点：以交易流水中最新日期为"今天"基准（不依赖本地时钟，避免时区漂移）
    var maxDate = '';
    ts.forEach(function (t) {
      var d = String(t.date || '');
      if (d && d > maxDate) maxDate = d;
    });
    var anchor = maxDate ? new Date(maxDate) : null;
    var threshold = anchor ? new Date(anchor.getTime() - 30 * 86400000) : null;

    // 筛选：SELL + Reason 含 "stop loss"（不含时兼容下划线 Stop_Loss_Hit）+ 落在近 30 天
    var stops = ts.filter(function (t) {
      if (String(t.action || '').toUpperCase() !== 'SELL') return false;
      if (!/stop[\s_-]*loss/i.test(String(t.reason || ''))) return false;
      if (threshold) {
        var d = new Date(String(t.date || ''));
        if (!isNaN(d.getTime()) && d < threshold) return false;
      }
      return true;
    }).sort(function (a, b) {
      var da = String(a.date || ''), db = String(b.date || '');
      return db > da ? 1 : (db < da ? -1 : 0);
    });

    if (!stops.length) {
      subEl.textContent = '—';
      bodyEl.innerHTML = '<div class="mx"><div class="k">已止损记录</div>' +
        '<div class="v na">暂无止损记录</div></div>' + monthSummaryHtml('stop', [], '按月');
      return;
    }

    // 统计：总计 / 胜率（样本<10 显 "—"）/ 平均收益率
    var n = stops.length, wins = 0, sumRet = 0, counted = 0;
    stops.forEach(function (t) {
      var rp = num(t.realized_pnl), amt = num(t.amount);
      if (rp !== null && rp > 0) wins++;
      var cost = (amt !== null && rp !== null) ? (amt - rp) : null;
      if (cost !== null && cost > 0) { sumRet += rp / cost * 100; counted++; }
    });
    var wr = n < 10 ? '—' : Math.round(wins / n * 100) + '%';
    var avg = counted ? (sumRet / counted >= 0 ? '+' : '') +
      fmt(sumRet / counted, 1) + '%' : '—';
    subEl.textContent = '总计: ' + n + ' 笔 | 胜率: ' + wr + ' | 平均: ' + avg;

    var rows = stops.map(function (t) {
      var tk = t.ticker || NA;
      var dt = String(t.date || '').slice(5);            // YYYY-MM-DD → MM-DD
      if (t.time) dt += ' ' + t.time;
      var px = num(t.price), sh = num(t.shares),
          amt = num(t.amount), rp = num(t.realized_pnl);
      var entryPx = num(t.entry_price), exitPx = num(t.exit_price);
      var cost = (entryPx !== null && sh !== null && sh > 0) ? entryPx * sh
        : ((amt !== null && rp !== null) ? (amt - rp) : null);
      var entryTxt, retTxt;
      if (entryPx !== null && exitPx !== null) {
        entryTxt = '$' + fmt(entryPx, 2) + ' → $' + fmt(exitPx, 2);
      } else if (cost !== null && cost > 0 && sh !== null && sh > 0) {
        entryTxt = '$' + fmt(cost / sh, 2) + ' → $' + nv(px, 2);
      } else {
        entryTxt = (px === null ? NA : '$' + fmt(px, 2));
      }
      if (cost !== null && cost > 0 && rp !== null) {
        var retPct = rp / cost * 100;
        retTxt = (retPct >= 0 ? '+' : '') + fmt(retPct, 1) + '%';
      } else {
        retTxt = '—';
      }
      var retCls = rp !== null ? pctCls(rp) : '';
      var holdTxt = holdText(t);
      var reason = t.reason || NA;
      // 止损机制离场也可能是盈利的（止损线被抬到入场价上方后触发）→ 明确标注结果
      var resTxt = (rp !== null && rp > 0) ? '保本以上离场' : '亏损离场';
      return '<div class="stp-row">' +
        '<div class="stp-line1">' +
          '<span class="stp-tk">' + esc(tk) + '</span>' +
          '<span class="stp-date">' + esc(dt || NA) + '</span>' +
          '<span class="stp-px">' + esc(entryTxt) + '</span>' +
          '<span class="stp-ret ' + retCls + '">' + esc(retTxt) + '</span>' +
        '</div>' +
        '<div class="stp-reason">原因: ' + esc(reason) +
          (holdTxt ? ' · 持有 ' + esc(holdTxt) : '') +
          ' · 结果: ' + esc(resTxt) + '</div>' +
      '</div>';
    }).join('');

    bodyEl.innerHTML = '<div class="stp-list">' + rows + '</div>' +
      monthSummaryHtml('stop', stops, '按月');
  }

  /* 已止盈记录板块（近 30 天）：只读 portfolio.transactions。
     后端的止盈是「移动止盈 + 保本线」：浮盈后只抬高止损线，触发离场时若
     卖出价 > 入场价记为 Trailing_Profit_Take（见 review._classify_exit_status）。
     筛选 Action=SELL 且 Reason 含 profit take / trailing_profit，按日期降序。
     与「已止损记录」并列，避免止盈离场只藏在流水行里。 */
  function renderProfitTaken() {
    var subEl = $('#profitSub'), bodyEl = $('#profitBody');
    if (!subEl || !bodyEl) return;
    var pf = DATA && DATA.portfolio;
    var ts = (pf && pf.transactions) || [];

    var empty = function (txt) {
      subEl.textContent = '—';
      bodyEl.innerHTML = '<div class="mx"><div class="k">已止盈记录</div>' +
        '<div class="v na">' + txt + '</div></div>' + monthSummaryHtml('profit', [], '按月');
    };
    if (!ts.length) { empty('暂无止盈记录'); return; }

    var maxDate = '';
    ts.forEach(function (t) {
      var d = String(t.date || '');
      if (d && d > maxDate) maxDate = d;
    });
    var anchor = maxDate ? new Date(maxDate) : null;
    var threshold = anchor ? new Date(anchor.getTime() - 30 * 86400000) : null;

    var takes = ts.filter(function (t) {
      if (String(t.action || '').toUpperCase() !== 'SELL') return false;
      if (!/profit[\s_]*take|trailing_profit/i.test(String(t.reason || ''))) return false;
      if (threshold) {
        var d = new Date(String(t.date || ''));
        if (!isNaN(d.getTime()) && d < threshold) return false;
      }
      return true;
    }).sort(function (a, b) {
      var da = String(a.date || ''), db = String(b.date || '');
      return db > da ? 1 : (db < da ? -1 : 0);
    });

    if (!takes.length) { empty('暂无止盈记录'); return; }

    var n = takes.length, sumPnl = 0, sumRet = 0, counted = 0;
    takes.forEach(function (t) {
      var rp = num(t.realized_pnl), amt = num(t.amount);
      if (rp !== null) sumPnl += rp;
      var cost = (amt !== null && rp !== null) ? (amt - rp) : null;
      if (cost !== null && cost > 0) { sumRet += rp / cost * 100; counted++; }
    });
    var avg = counted ? (sumRet / counted >= 0 ? '+' : '') + fmt(sumRet / counted, 1) + '%' : NA;
    var pnlTxt = (sumPnl >= 0 ? '+$' : '-$') + fmt(Math.abs(sumPnl), 2);
    subEl.textContent = '总计: ' + n + ' 笔 | 合计: ' + pnlTxt + ' | 平均: ' + avg;

    var rows = takes.map(function (t) {
      var tk = t.ticker || NA;
      var dt = String(t.date || '').slice(5);            // YYYY-MM-DD → MM-DD
      if (t.time) dt += ' ' + t.time;
      var rp = num(t.realized_pnl), amt = num(t.amount);
      var entryP = num(t.entry_price), exitP = num(t.exit_price);
      var cost = (amt !== null && rp !== null) ? (amt - rp) : (entryP !== null && num(t.shares) ? entryP * num(t.shares) : null);
      var retPct = (cost !== null && cost > 0 && rp !== null) ? rp / cost * 100 : null;
      var pxTxt;
      if (entryP !== null && exitP !== null) {
        pxTxt = '$' + fmt(entryP, 2) + ' → $' + fmt(exitP, 2);
      } else {
        pxTxt = (num(t.price) === null ? NA : '$' + fmt(num(t.price), 2));
      }
      var retTxt = retPct === null ? NA :
        (retPct >= 0 ? '+' : '') + fmt(retPct, 1) + '%';
      var holdTxt = holdText(t);
      var metaTxt = [];
      if (holdTxt) metaTxt.push('持有 ' + holdTxt);
      if (rp !== null) metaTxt.push((rp >= 0 ? '+' : '') + '$' + fmt(rp, 2));
      metaTxt.push(t.reason || NA);
      return '<div class="stp-row pt">' +
        '<div class="stp-line1">' +
          '<span class="stp-tk">' + esc(tk) + '</span>' +
          '<span class="stp-date">' + esc(dt || NA) + '</span>' +
          '<span class="stp-px">' + esc(pxTxt) + '</span>' +
          '<span class="stp-ret ' + pctCls(retPct) + '">' + esc(retTxt) + '</span>' +
        '</div>' +
        '<div class="stp-reason">' + esc(metaTxt.join(' · ')) + '</div>' +
      '</div>';
    }).join('');

    bodyEl.innerHTML = '<div class="stp-list">' + rows + '</div>' +
      monthSummaryHtml('profit', takes, '按月');
  }

  /* 超跌观察推荐：只读 DATA.oversold（外部研究写入的 JSON，见 docs/OVERSOLD_SIGNAL_CONTRACT.md）。
     本函数不计算任何超跌分/阈值/信号，只做渲染：
       · 键缺失（文件不存在）→ 整块隐藏；
       · candidates 为空 → 显示空态（等待研究信号写入）；
       · 字段缺失 → 显示 — / 直接省略，绝不补 0。 */
  function renderOversold() {
    var card = $('#oversoldCard'), body = $('#oversoldBody'), sub = $('#oversoldSub');
    if (!card || !body) return;
    var ov = DATA && DATA.oversold;
    if (!ov) {
      card.hidden = true;
      body.innerHTML = '';
      return;
    }
    card.hidden = false;
    if (sub) {
      var bits = [];
      if (ov.asof) bits.push('截至 ' + ov.asof);
      if (ov.source) bits.push(ov.source);
      bits.push('非生产信号 · 仅供观察');
      sub.textContent = bits.join(' · ');
    }

    var list = ov.candidates || [];
    var note = ov.note ? '<div class="os-note">' + esc(ov.note) + '</div>' : '';

    if (!list.length) {
      body.innerHTML = '<div class="mx"><div class="k">超跌候选</div>' +
        '<div class="v na">暂无超跌候选（等待研究信号写入）</div></div>' + note;
      return;
    }

    var rows = list.map(function (c) {
      var tk = String(c.ticker || NA).toUpperCase();
      var head = '<div class="os-head">' +
        '<span class="os-tk">' + esc(tk) + '</span>' +
        (c.name ? '<span class="os-name">' + esc(c.name) + '</span>' : '') +
        (c.tag ? '<span class="os-tag">' + esc(c.tag) + '</span>' : '') +
        (c.score == null ? '' : '<span class="os-score">' + esc(fmt(c.score, 1)) + '</span>') +
        '</div>';

      var mcell = function (label, val) {
        if (val == null || val === '') return '';
        return '<span class="os-m"><i>' + label + '</i>' + esc(String(val)) + '</span>';
      };
      var metrics = mcell('RSI', c.rsi) +
        mcell('Bias', c.bias_pct == null ? null : c.bias_pct + '%') +
        mcell('20日', c.drawdown_pct == null ? null : c.drawdown_pct + '%') +
        mcell('参考价', c.ref_price == null ? null : '$' + fmt(c.ref_price, 2)) +
        mcell('止损', c.stop_loss == null ? null : '$' + fmt(c.stop_loss, 2));

      var lines = '';
      if (c.confirm) lines += '<div class="os-line"><b>确认</b> ' + esc(c.confirm) + '</div>';
      if (c.invalid) lines += '<div class="os-line"><b>失效</b> ' + esc(c.invalid) + '</div>';
      /* AI 三维分析（技术/基本面/消息）：由 scripts/oversold_ai.py 预生成，
         页面不调用 AI；缺失时显示 pending，绝不补写内容。 */
      if (c.ai) {
        var a = c.ai;
        var vcls = { '关注': 'up', '观察': 'flat', '谨慎': 'warn', '回避': 'down' }[a.verdict] || 'flat';
        var arow = function (label, val) {
          return val ? '<div class="os-ai-row"><i>' + label + '</i>' + esc(val) + '</div>' : '';
        };
        lines += '<div class="os-ai">' +
          '<div class="os-ai-h">🤖 AI 综合 <span class="os-ai-v ' + vcls + '">' +
            esc(a.verdict || '观察') + '</span></div>' +
          arow('技术', a.technical) +
          arow('基本面', a.fundamental) +
          arow('消息', a.news) +
          arow('风险', a.risk) +
          '</div>';
      } else {
        lines += '<div class="os-ai-pending">🤖 AI 三维分析 pending（下次刷新生成）</div>';
      }
      if (c.reason) {
        lines += '<div class="os-why" onclick="this.classList.toggle(\'open\')" ' +
          'title="点击展开/收起">' + esc(c.reason) + '</div>';
      }
      var foot = '';
      if (c.observe_until) foot = '<div class="os-foot">观察至 ' + esc(c.observe_until) + '</div>';

      return '<div class="os-row">' + head +
        (metrics ? '<div class="os-metrics">' + metrics + '</div>' : '') +
        lines + foot + '</div>';
    }).join('');

    body.innerHTML = '<div class="os-list">' + rows + '</div>' + note;
  }

  /* 交易观测面板：只读 portfolio.trade_stats（dashboard_export 计算，前端绝不重算）。
     边界：
       · trade_stats 缺失 / null → 隐藏整块（不渲染、不报错）
       · 无交易（买+卖均 0）→ 显「暂无交易记录」
       · 平仓样本 < 10 → 胜率显「样本不足」（不显示数字）
       · 不依赖本地时钟（锚点取交易流水最新日期，由后端算好） */
  function renderTradeStats() {
    var subEl = $('#tradeSub'), bodyEl = $('#tradeBody');
    if (!subEl || !bodyEl) return;
    var pf = DATA && DATA.portfolio;
    var ts = pf && pf.trade_stats;

    // 缺失 / null → 隐藏整块
    if (!pf || !ts) {
      var card = (typeof subEl.closest === 'function') ? subEl.closest('.card') : null;
      if (card && card.style) card.style.display = 'none';
      return;
    }

    var total = (ts.total_buys || 0) + (ts.total_sells || 0);
    if (total === 0) {
      subEl.textContent = '频率 · 胜率 · 盈亏（观测）';
      bodyEl.innerHTML = '<div class="mx"><div class="k">交易观测</div>' +
        '<div class="v na">暂无交易记录</div></div>';
      return;
    }

    var b7 = ts.buys_last_7d || 0, b30 = ts.buys_last_30d || 0;
    var s7 = ts.sells_last_7d || 0, s30 = ts.sells_last_30d || 0;
    var tb = ts.total_buys || 0, tso = ts.total_sells || 0;
    var closed = ts.closed_count || 0, wins = ts.wins || 0;

    // 胜率：样本(<10 平仓) → 「样本不足」；否则整数百分比 + (wins/closed)
    var wr = closed < 10 ? '样本不足' : (ts.win_rate != null ? Math.round(ts.win_rate) + '%' : '—');
    var wrDetail = closed < 10 ? '' : ' (' + wins + '/' + closed + ')';
    var winPct = ts.avg_win_pct != null ? '+' + fmt(ts.avg_win_pct, 1) + '%' : '—';
    var lossPct = ts.avg_loss_pct != null ? fmt(ts.avg_loss_pct, 1) + '%' : '—';
    var hold = ts.avg_holding_days != null ? fmt(ts.avg_holding_days, 1) + ' 天' : '—';
    var rp = ts.total_realized_pnl;
    var rpTxt = rp != null ? (rp >= 0 ? '+$' : '-$') + fmt(Math.abs(rp), 0) : '—';
    var rpCls = rp != null ? (rp >= 0 ? 'up' : 'down') : '';

    subEl.textContent = '频率 · 胜率 · 盈亏（观测）';
    bodyEl.innerHTML =
      '<div class="ts-grid">' +
        '<div class="ts-row"><span class="ts-k">最近 7 天</span><span class="ts-v">买 ' + b7 + ' · 卖 ' + s7 + '</span></div>' +
        '<div class="ts-row"><span class="ts-k">最近 30 天</span><span class="ts-v">买 ' + b30 + ' · 卖 ' + s30 + '</span></div>' +
        '<div class="ts-row"><span class="ts-k">历史总计</span><span class="ts-v">买 ' + tb + ' · 卖 ' + tso + '</span></div>' +
      '</div>' +
      '<div class="ts-div"></div>' +
      '<div class="ts-grid">' +
        '<div class="ts-row"><span class="ts-k">胜率</span><span class="ts-v">' + wr + wrDetail + '</span></div>' +
        '<div class="ts-row"><span class="ts-k">平均盈利</span><span class="ts-v up">' + winPct + '</span></div>' +
        '<div class="ts-row"><span class="ts-k">平均亏损</span><span class="ts-v down">' + lossPct + '</span></div>' +
        '<div class="ts-row"><span class="ts-k">平均持仓</span><span class="ts-v">' + hold + '</span></div>' +
        '<div class="ts-row"><span class="ts-k">累计盈亏</span><span class="ts-v ' + rpCls + '">' + rpTxt + '</span></div>' +
      '</div>';
  }

  /* Equity Curve：横轴日期、纵轴 Total Equity，起点恒为 $50,000 */
  function drawPortfolioCurve(pf) {
    var cv = document.getElementById('pfCurve');
    if (!cv || typeof cv.getContext !== 'function') return;
    var curve = pf.equity_curve || [];
    var dpr = window.devicePixelRatio || 1;
    var w = cv.clientWidth || 600, h = 180;
    cv.width = w * dpr; cv.height = h * dpr;
    var g = cv.getContext('2d');
    if (!g) return;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);

    var pts = [];
    curve.forEach(function (c) { var v = num(c.total_equity); if (v != null) pts.push(v); });
    if (!pts.length) return;

    var pad = 26, base = num(pf.initial_capital) || 50000;
    var min = Math.min.apply(null, pts.concat([base]));
    var max = Math.max.apply(null, pts.concat([base]));
    if (max - min < 1) { max = min + 1; }
    var span = max - min;
    var X = function (i) { return pad + (pts.length === 1 ? (w - 2 * pad) / 2 : i * (w - 2 * pad) / (pts.length - 1)); };
    var Y = function (v) { return h - pad - (v - min) / span * (h - 2 * pad); };

    // 初始本金基准线 $50,000
    g.strokeStyle = 'rgba(148,163,184,.45)';
    g.setLineDash([4, 4]);
    g.beginPath(); g.moveTo(pad, Y(base)); g.lineTo(w - pad, Y(base)); g.stroke();
    g.setLineDash([]);
    g.fillStyle = 'rgba(148,163,184,.85)';
    g.font = '10px system-ui,sans-serif';
    g.fillText('$' + fmt(base, 0), 2, Y(base) - 3);

    // 净值折线
    var last = pts[pts.length - 1];
    var color = last >= base ? '#ef4444' : '#22c55e';   // 涨红跌绿（中国习惯）
    g.strokeStyle = color; g.lineWidth = 2;
    g.beginPath();
    pts.forEach(function (v, i) { var x = X(i), y = Y(v); i ? g.lineTo(x, y) : g.moveTo(x, y); });
    g.stroke();

    pts.forEach(function (v, i) {
      g.fillStyle = color; g.beginPath(); g.arc(X(i), Y(v), 2.2, 0, Math.PI * 2); g.fill();
    });

    g.fillStyle = color;
    g.font = '11px system-ui,sans-serif';
    g.fillText('$' + fmt(last, 2), Math.min(X(pts.length - 1) + 4, w - 58), Y(last) - 6);
    g.fillStyle = 'rgba(148,163,184,.9)';
    g.fillText(esc((curve[0] || {}).date || ''), pad, h - 8);
    g.fillText(esc((curve[curve.length - 1] || {}).date || ''), w - pad - 52, h - 8);
  }

  /* ---------------- Quant / 量化研究 ---------------- */
  /* 数据来源：dashboard_data.json 的 quant 键（由 dashboard_export.build_quant 输出）。
     前端只做研究状态展示：无真实数据时只显示 NOT_ENOUGH_DATA / DISABLED / NOT_READY 徽章，
     绝不渲染任何伪造的 IC / Sharpe / Return / Win Rate / 因子得分 / 权重等数字。 */

  /* 状态徽章：中性 / 语义化颜色，绝不使用涨跌红绿表达 Quant 状态 */
  function qBadgeCls(s) {
    switch (s) {
      case 'NOT_ENOUGH_DATA': return 'q-notenough';
      case 'DISABLED': return 'q-disabled';
      case 'SHADOW_DISABLED': return 'q-disabled';
      case 'NOT_READY': return 'q-notready';
      case 'V1_ACTIVE': return 'q-active';
      case 'PRODUCTION_ACTIVE': return 'q-active';
      case 'RESEARCH': return 'q-research';
      case 'PROMISING': return 'q-promising';
      case 'OK': return 'q-ok';
      case 'DATA_AVAILABLE': return 'q-ok';
      default: return 'q-disabled';
    }
  }
  function qBadge(s) {
    if (!s) return '';
    return '<span class="q-badge ' + qBadgeCls(s) + '">' + esc(s) + '</span>';
  }
  function qCell(k, inner) {
    return '<div class="mx"><div class="k">' + k + '</div><div class="v">' + inner + '</div></div>';
  }
  function qChips(items) {
    if (!items || !items.length) return '';
    return '<div class="q-chips">' + items.map(function (it) {
      return '<span class="q-chip">' + esc(it) + '</span>';
    }).join('') + '</div>';
  }

  function qPhaseCard(p) {
    if (!p) return '';
    var body = '';
    switch (p.phase) {
      case 1: // Factor Library
        body = qChips((p.factors || []).map(function (f) { return f.label; })) +
          '<div class="q-sub">' + (p.factor_count || 0) + ' 个扩展因子 · snapshot ' +
          (p.snapshot_rows > 0 ? (p.snapshot_rows + ' 行') : '无数据') + '</div>';
        break;
      case 2: // Backtest
        body = qChips((p.horizons || []).map(function (h) { return h.label; })) +
          '<div class="q-sub">' + (p.factors || NA) + ' 个因子 × 3 个持有期</div>';
        break;
      case 3: // Validation
        body = '<div class="q-sub">' + esc(p.combo_label || NA) +
          '（' + (p.combos == null ? NA : p.combos) + ' 行）</div>';
        break;
      case 4: // Quant Score 2.0
        body = qChips((p.models || []).map(function (m) { return m.label; })) +
          (p.note ? '<div class="q-note">' + esc(p.note) + '</div>' : '');
        break;
      case 5: // Walk-Forward / OOS
        body = qChips((p.models || []).map(function (m) { return m.label; }));
        break;
      case 6: // Shadow Mode
        body = (p.note ? '<div class="q-note">' + esc(p.note) + '</div>' : '');
        break;
      case 7: // Production Governance
        body = '<div class="q-prod">' +
          '<span class="q-prod-item">' + esc(p.active_version || NA) + ' ' + qBadge(p.status) + '</span>' +
          '<span class="q-prod-item">V2 ' + qBadge(p.v2_status) + '</span>' +
          '<span class="q-prod-item">Gate ' + qBadge(p.production_gate) + '</span>' +
          '</div>' + (p.note ? '<div class="q-note">' + esc(p.note) + '</div>' : '');
        break;
    }
    return '<div class="q-phase">' +
      '<div class="q-phase-h">' +
        '<span class="q-phase-t">Phase ' + p.phase + ' · ' + esc(p.label || '') + '</span>' +
        qBadge(p.status) +
      '</div>' + body + '</div>';
  }

  function renderQuant() {
    var q = QUANT || {};
    var sumEl = $('#quantSummary'), phEl = $('#quantPhases');
    if (!sumEl) return;

    if (!q || typeof q !== 'object' || !q.production) {
      sumEl.innerHTML = '<div class="mx"><div class="k">Quant 状态</div>' +
        '<div class="v na">尚未接入（dashboard_data.json 缺少 quant 键）</div></div>';
      if (phEl) phEl.innerHTML = '';
      return;
    }

    var prod = q.production || {};
    var shadow = q.shadow || {};

    // --- 概览：Quant Status ---
    var cells = '';
    cells += qCell('Current Production Model',
      '<b class="q-model">' + esc(prod.active_version || NA) + '</b> ' + qBadge(prod.status));
    cells += qCell('Quant V2', qBadge(prod.v2_enabled ? 'ENABLED' : 'DISABLED'));
    cells += qCell('Production Gate', qBadge(prod.production_gate || NA));
    cells += qCell('Shadow', qBadge(shadow.status || 'DISABLED'));
    cells += qCell('Data Availability', qBadge(q.data_availability || 'NOT_ENOUGH_DATA'));
    sumEl.innerHTML = '<div class="matrix">' + cells + '</div>' +
      (q.note ? '<div class="q-note">' + esc(q.note) + '</div>' : '');

    // --- Phase 1–7 列表 ---
    if (phEl) {
      var keys = ['factor_lab', 'backtest', 'validation', 'score_v2', 'walk_forward', 'shadow', 'production'];
      var html = '';
      keys.forEach(function (k) { if (q[k]) html += qPhaseCard(q[k]); });
      phEl.innerHTML = html;
    }
  }

  function renderDashboard(data) {
    normalize(data);
    hideBoot();

    renderHeader();
    renderRuntime();
    renderGmBar();
    renderGlobal();
    renderMarketIndicators();
    /* Review 复盘 KPI + History 跟踪趋势：重新联动 review.records[] / history[]，
       数据仍由 dashboard_export.py 从 review_history.csv 原样展开，前端不重算。 */
    renderReview();
    renderOptions(OPTIONS, $('#optHomeList'), true);
    renderHistory();
    renderTarget();
    renderPortfolio();
    renderStopped();
    renderProfitTaken();
    renderOversold();
    renderTradeStats();
    renderQuant();
    renderNews();
    renderMacro();
    renderSkillSerenity();
    renderDecisionInputs();
    drawAllSparks();

    console.info('[Dashboard] loaded ' + DATA_URL +
      ' · Options ' + OPTIONS.length + ' · Market ' + MARKET.assets.length +
      ' · History ' + HISTORY.length + ' · ReviewRecords ' + REVIEWS.length +
      ' · network=' + (META.network_status || 'n/a'));

    window.IT = {
      data: DATA, stocks: STOCKS, market: MARKET, options: OPTIONS,
      review: REVIEW, reviews: REVIEWS, history: HISTORY, reload: boot, open: openDetail
    };

    /* 每 60 秒自动刷新 Runtime 状态（只更新 runtimes，不整页 reload）*/
    if (!window.__runtimeTimer) {
      window.__runtimeTimer = setInterval(refreshRuntime, 60000);
    }
  }

  /* ---------------- 金融新闻板块（市场流 + 个股联动，Q6 混合方案）---------------- */
  /* 数据来源：DATA.news（dashboard_export.py 从 news_data.json 嵌入 dashboard_data.json）。
     不参与 60s runtime 刷新，仅整页加载时渲染一次。null / 空 → 显示「暂无新闻」不报错。 */
  /* 统一空态：na=无数据 / err=加载失败 / off=未启用 / pending=等待生成 */
  function emptyState(kind, msg) {
    var k = kind || 'na';
    var icon = { na: '—', err: '⚠️', off: '⏸', pending: '⏳' }[k] || '—';
    return '<div class="es es-' + k + '"><span class="es-i">' + icon + '</span>' +
      '<span class="es-t">' + esc(msg || '') + '</span></div>';
  }

  /* 决策输入总览：只读聚合快照，不做加权/买卖判断 */
  function renderDecisionInputs() {
    var di = DATA && DATA.decision_inputs;
    var card = $('#decisionInputsCard'), body = $('#decisionInputsBody'), sub = $('#decisionInputsSub');
    if (!card || !body) return;
    if (!di || !di.features || !di.features.length) {
      card.style.display = 'none';
      return;
    }
    card.style.display = 'block';
    if (sub) {
      sub.textContent = '只读快照' + (di.asof ? ' · ' + di.asof : '') +
        ' · 权重/规则由量化研究定义';
    }
    var groups = {};
    di.features.forEach(function (f) {
      var g = f.group || '其他';
      (groups[g] = groups[g] || []).push(f);
    });
    body.innerHTML = Object.keys(groups).map(function (g) {
      return '<div class="di-group"><div class="di-g">' + esc(g) + '</div><div class="di-grid">' +
        groups[g].map(function (f) {
          var cls = f.status === 'missing' ? 'na' : (f.status === 'partial' ? 'part' : 'ok');
          var v = f.value;
          var txt;
          if (v === null || v === undefined) txt = '—';
          else if (f.unit === 'pp') txt = (v > 0 ? '+' : '') + fmt(v, 2) + 'pp';
          else if (f.unit === '%') txt = fmt(v, 1) + '%';
          else txt = fmt(v, 0) + (f.unit || '');
          return '<div class="di-item ' + cls + '">' +
            '<div class="di-l">' + esc(f.label || f.key) + '</div>' +
            '<div class="di-v">' + esc(txt) + '</div></div>';
        }).join('') + '</div></div>';
    }).join('') + (di.note ? '<div class="di-note">' + esc(di.note) + '</div>' : '');
  }

  function renderNews() {
    var news = DATA && DATA.news;
    var mEl = $('#newsMarket'), tEl = $('#newsTickers'), uEl = $('#newsUpdated');
    if (!mEl || !tEl) return;

    if (!news) {
      mEl.innerHTML = emptyState('na', '暂无新闻（数据尚未生成）');
      tEl.innerHTML = '';
      return;
    }
    if (uEl) {
      var g = news.generated_at || '';
      var bjStr = '';
      if (g) {
        var ms = Date.parse(g);
        if (isFinite(ms)) bjStr = fmtBJ(Math.floor(ms / 1000)) + ' 北京时间';
      }
      uEl.textContent = bjStr ? ('更新 ' + bjStr) : (g ? ('更新 ' + g.replace('T', ' ').replace('Z', ' UTC')) : '');
    }
    var hasMarket = Array.isArray(news.market_news) && news.market_news.length > 0;
    var hasTicker = news.ticker_news && Object.keys(news.ticker_news).some(function (k) {
      return Array.isArray(news.ticker_news[k]) && news.ticker_news[k].length > 0;
    });
    if (news.error && !hasMarket && !hasTicker) {
      mEl.innerHTML = '<div class="na">新闻暂不可用：' + esc(news.error) + '</div>';
      tEl.innerHTML = '';
      return;
    }

    /* 市场流：top 10（过滤无市场影响的条目 + 砍掉中性情绪）+ 顶部行业催化汇总条 */
    var secSum = news.sector_impact_summary || null;
    var secBarHtml = '';
    if (secSum && ((secSum.top_bullish && secSum.top_bullish.length) || (secSum.top_bearish && secSum.top_bearish.length))) {
      var bullPills = (secSum.top_bullish || []).slice(0, 3).map(function (s) {
        return '<span class="news-sec-pill nsp-bull" title="利好 ' + s.bullish_count + ' 条 / 利空 ' + s.bearish_count + ' 条">🟢 利好 ' + esc(s.name_zh) + ' ' + esc(s.ticker) + ' (+' + s.net_score + ')</span>';
      }).join('');
      var bearPills = (secSum.top_bearish || []).slice(0, 3).map(function (s) {
        return '<span class="news-sec-pill nsp-bear" title="利好 ' + s.bullish_count + ' 条 / 利空 ' + s.bearish_count + ' 条">🔴 利空 ' + esc(s.name_zh) + ' ' + esc(s.ticker) + ' (' + s.net_score + ')</span>';
      }).join('');
      secBarHtml = '<div class="news-sec-bar" style="display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:8px 10px;margin-bottom:8px;border-radius:10px;background:#f8fafc;border:1px solid #e2e8f0;font-size:11.5px">' +
        '<strong style="color:#0f172a">🎯 今日新闻行业催化：</strong>' +
        (bullPills || '<span style="color:#64748b">暂无明显净利好板块</span>') +
        (bearPills ? '<span style="opacity:.35">|</span>' + bearPills : '') +
        '</div>';
    }
    var m = (news.market_news || []).filter(isNewsVisible);
    if (!m.length) {
      mEl.innerHTML = secBarHtml + emptyState('na', '暂无相关市场新闻');
    } else {
      mEl.innerHTML = secBarHtml + '<div class="news-sub">📡 市场动态</div>' +
        m.slice(0, 10).map(newsRow).join('');
    }

    /* 持仓联动：只显示当前真实持仓个股；熊市纯避险 ETF 期或无匹配个股时自动隐藏无关旧股 */
    var tk = news.ticker_news || {};
    var positions = (news.positions || []).filter(function (sym) {
      return Array.isArray(tk[sym]) && tk[sym].filter(isNewsVisible).length > 0;
    });
    if (!positions.length) {
      tEl.innerHTML = '';
      if (tEl.style) tEl.style.display = 'none';
      return;
    }
    if (tEl.style) tEl.style.display = '';
    var pool = {};
    STOCKS.forEach(function (s) { if (s.ticker) pool[String(s.ticker).toUpperCase()] = (s.bucket || ''); });
    tEl.innerHTML = '<div class="news-sub">🏷️ 持仓 / 推荐联动</div>' + positions.map(function (sym) {
      var list = (tk[sym] || []).filter(isNewsVisible);
      var on = pool[sym] ? ' news-ticker-on' : '';
      var body = list.length
        ? list.slice(0, 5).map(newsRow).join('')
        : '<div class="na">暂无</div>';
      var tag = pool[sym] ? ' <span class="news-tag">' + esc(pool[sym]) + '</span>' : '';
      return '<div class="news-ticker' + on + '"><div class="news-ticker-h">' +
        esc(sym) + tag + '</div>' + body + '</div>';
    }).join('');
  }

  /* ---------------- 美股宏观板块（经济数据 + 重要人物讲话）---------------- */
  /* 数据来源：DATA.macro（dashboard_export.py 从 macro_data.json 嵌入 dashboard_data.json）。
     由 scan.py 在 ENABLE_MACRO_PANEL=1 时生成；未开启 / 缺失 → 显示「尚未开启」，不报错。 */
  function renderMacro() {
    var m = MACRO;
    var wrap = $('#macroBody');
    var sub = $('#macroSub');
    if (!wrap) return;

    if (!m) {
      wrap.innerHTML = '<div class="na">宏观板块尚未开启（scan 未生成 macro_data.json）。' +
        '开启 ENABLE_MACRO_PANEL=1 后自动出现。</div>';
      return;
    }
    if (sub) {
      var g = m.generated_at || '';
      sub.textContent = g ? ('更新 ' + g.replace('T', ' ').replace('Z', ' UTC')) : '';
    }
    if (m.error) {
      wrap.innerHTML = '<div class="na">宏观数据暂不可用：' + esc(String(m.error)) + '</div>';
      return;
    }

    var econ = m.economic || [];
    var spk = m.speakers || [];

    var econHtml = '<div class="news-sub">📊 经济数据</div>';
    var ind = DATA && DATA.macro_indicators;
    if (ind && ind.items && ind.items.length) {
      /* 新的九项宏观指标（fetch_macro_indicators.py 生成）；旧 economic 仅作降级。 */
      econHtml += '<div class="macro-econ-grid">' + ind.items.map(macroIndicatorCard).join('') + '</div>';
    } else if (!econ.length) {
      econHtml += emptyState('na', '暂无经济数据');
    } else {
      econHtml += '<div class="macro-econ-grid">' + econ.map(macroEconCard).join('') + '</div>';
      var cpiItem = econ.find(function (e) { return e.indicator === 'CPI'; });
      if (cpiItem && num(cpiItem.value) !== null) {
        var cpiVal = num(cpiItem.value);
        var cpiConclusion = cpiVal >= 4 ? '通胀显著偏高 —— 利率环境承压，估值扩张受限'
          : cpiVal > 3 ? '通胀偏高 —— 宏观利率环境承压，限制估值扩张'
          : cpiVal >= 2 ? '通胀温和 —— 处于目标区间附近，对估值中性'
          : '通胀偏低 —— 利好久期资产，警惕需求走弱';
        econHtml += '<div class="mi-conclusion" style="font-size:12px;color:#d97706;margin-top:4px;">' + esc(cpiConclusion) + '</div>';
      }
    }

    /* 美联储净流动性曲线（只读参考：WALCL - WTREGEN - RRPONTSYD，绝不改动 X16_THERM 交易逻辑） */
    var fl = ind && ind.fed_net_liquidity;
    if (fl && fl.status === 'ok' && fl.latest && Array.isArray(fl.series) && fl.series.length >= 2) {
      var lt = fl.latest;
      var pts = fl.series;
      var vals = pts.map(function (p) { return Number(p.net_t); }).filter(function (v) { return isFinite(v); });
      var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals);
      var pad = Math.max(0.05, (mx - mn) * 0.16);
      mn -= pad; mx += pad;
      var W = 620, H = 115, pl = 48, pr = 12, pt = 12, pb = 22, pw = W - pl - pr, ph = H - pt - pb;
      var xOf = function (i) { return pl + (pts.length === 1 ? pw / 2 : (i / (pts.length - 1)) * pw); };
      var yOf = function (v) { return pt + ph - ((v - mn) / Math.max(1e-6, mx - mn)) * ph; };
      var lineD = pts.map(function (p, i) { return (i === 0 ? 'M' : 'L') + xOf(i).toFixed(1) + ',' + yOf(Number(p.net_t)).toFixed(1); }).join(' ');
      var areaD = lineD + ' L' + xOf(pts.length - 1).toFixed(1) + ',' + (pt + ph).toFixed(1) + ' L' + xOf(0).toFixed(1) + ',' + (pt + ph).toFixed(1) + ' Z';
      var dirMap = {
        expanding: { txt: '🟢 流动性扩张', bg: '#dcfce7', fg: '#166534' },
        contracting: { txt: '🔴 流动性收缩', bg: '#fee2e2', fg: '#991b1b' },
        neutral: { txt: '⚪ 流动性平稳', bg: '#f1f5f9', fg: '#334155' }
      };
      var dm = dirMap[lt.direction] || dirMap.neutral;
      var fmtB = function (v) { return (v === null || v === undefined || !isFinite(Number(v))) ? '—' : ((Number(v) >= 0 ? '+$' : '-$') + Math.abs(Number(v)).toFixed(0) + 'B'); };
      var fmtP = function (v) { return (v === null || v === undefined || !isFinite(Number(v))) ? '' : (' (' + (Number(v) >= 0 ? '+' : '') + Number(v).toFixed(2) + '%)'); };
      var svgLiq = '<svg viewBox="0 0 ' + W + ' ' + H + '" style="width:100%;height:115px;display:block">'
        + '<line x1="' + pl + '" y1="' + pt + '" x2="' + (W - pr) + '" y2="' + pt + '" stroke="#e2e8f0" stroke-dasharray="3,3"/>'
        + '<line x1="' + pl + '" y1="' + (pt + ph) + '" x2="' + (W - pr) + '" y2="' + (pt + ph) + '" stroke="#cbd5e1"/>'
        + '<text x="' + (pl - 6) + '" y="' + (pt + 4) + '" text-anchor="end" font-size="9.5" fill="#64748b">$' + mx.toFixed(2) + 'T</text>'
        + '<text x="' + (pl - 6) + '" y="' + (pt + ph + 3) + '" text-anchor="end" font-size="9.5" fill="#64748b">$' + mn.toFixed(2) + 'T</text>'
        + '<text x="' + pl + '" y="' + (H - 5) + '" font-size="9.5" fill="#64748b">' + esc(pts[0].date) + '</text>'
        + '<text x="' + (W - pr) + '" y="' + (H - 5) + '" text-anchor="end" font-size="9.5" fill="#64748b">' + esc(pts[pts.length - 1].date) + '</text>'
        + '<path d="' + areaD + '" fill="rgba(14,165,233,0.10)"/>'
        + '<path d="' + lineD + '" fill="none" stroke="#0284c7" stroke-width="2.2"/>'
        + '</svg>';
      econHtml += '<div class="news-sub" style="margin-top:12px">💧 美联储净流动性（WALCL − TGA − ON RRP · 只读宏观参考）</div>'
        + '<div id="fedNetLiquidityCard" style="border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;background:#ffffff">'
        + '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;font-size:12px">'
        + '<div><strong style="font-size:16px;color:#0f172a">$' + Number(lt.net_liquidity_t).toFixed(3) + 'T</strong>'
        + ' <span style="font-size:11px;color:#64748b">(' + esc(fl.asof_date || '') + ' · 资产 $' + Number(lt.walcl_b / 1000).toFixed(2) + 'T − TGA $' + Number(lt.tga_b).toFixed(0) + 'B − RRP $' + Number(lt.rrp_b).toFixed(0) + 'B)</span></div>'
        + '<div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">'
        + '<span style="padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;background:' + dm.bg + ';color:' + dm.fg + '">' + dm.txt + '</span>'
        + '<span style="font-size:11px;color:#334155">4周 <strong>' + fmtB(lt.chg_4w_b) + fmtP(lt.chg_4w_pct) + '</strong></span>'
        + '<span style="font-size:11px;color:#334155">13周 <strong>' + fmtB(lt.chg_13w_b) + fmtP(lt.chg_13w_pct) + '</strong></span>'
        + '</div></div>'
        + '<div id="fedNetLiquidityChart">' + svgLiq + '</div>'
        + '<div style="font-size:10.5px;color:#64748b;margin-top:2px">来源：FRED 周频 WALCL / WTREGEN / RRPONTSYD（每周四美东盘后更新 · 仅作宏观展示，不改动 X16_THERM 交易信号）</div>'
        + '</div>';
    }

    /* 预期 vs 实际：只读 DATA.macro_forecast（维护者按契约写入），
       surprise 由后端算好（actual - forecast），这里只负责展示与着色。 */
    var mf = DATA && DATA.macro_forecast;
    if (mf && mf.items && mf.items.length) {
      econHtml += '<div class="news-sub" style="margin-top:12px">🎯 预期 vs 实际</div>' +
        '<div class="mf-list">' + mf.items.map(macroForecastRow).join('') + '</div>' +
        (mf.source ? '<div class="mf-src">来源：' + esc(mf.source) +
          (mf.as_of ? ' · 截至 ' + esc(mf.as_of) : '') + '</div>' : '');
    }

    var spkHtml = '<div class="news-sub" style="margin-top:10px">🎙️ 重要人物讲话</div>';
    if (!spk.length) {      spkHtml += '<div class="na">暂无重要讲话</div>';
    } else {
      spkHtml += spk.map(macroSpeakerCard).join('');
    }

    wrap.innerHTML = econHtml + spkHtml;
    if (fl && fl.status === 'ok' && Array.isArray(fl.series) && fl.series.length >= 2 && window.LWBridge && window.LWBridge.isReady()) {
      var flHost = document.getElementById('fedNetLiquidityChart');
      if (flHost) {
        window.LWBridge.renderAreaSeries(flHost, {
          height: 155,
          lineColor: '#0284c7',
          topColor: 'rgba(14,165,233,0.22)',
          bottomColor: 'rgba(14,165,233,0.01)',
          hint: 'FRED 周频净流动性 ($T)',
          valueFormatter: function (v) { return '$' + Number(v).toFixed(3) + 'T'; },
          data: fl.series.map(function (p) { return { time: p.date, value: Number(p.net_t) }; })
        });
      }
    }
  }


  /* ---------------- 市场情绪指标板块（F&G + FedWatch；数据来自 DATA.market_indicators）---------------- */
  /* flag 关 / 文件缺失 → dashboard_export 不注入 market_indicators → 读不到 → 隐藏整块（与现在逐字节一致）。
     不调用任何 AI；纯展示从 market_indicators.json 透传的行情 / 概率数据。 */
  function miBandClass(score) {
    var v = num(score);
    if (v === null) return 'mi-neutral';
    if (v < 25) return 'mi-fear-extreme';
    if (v < 45) return 'mi-fear';
    if (v <= 55) return 'mi-neutral';
    if (v < 75) return 'mi-greed';
    return 'mi-greed-extreme';
  }

  /* 市场情绪指标：中文映射（**纯展示层** —— 后端 JSON 保持英文原值不动，避免改契约）
     注意：真实数据是小写（neutral / extreme fear / greed），测试 fake 用大写（Greed / Fear），
     因此查表前必须 toLowerCase()；未命中一律回退原值，绝不吞数据。
     另注：配色走 miBandClass() 的**数值**阈值，与语言无关 —— 切勿翻译 CSS 类名。 */
  var MI_RATING_CN = {
    'extreme fear': '极度恐惧',
    'fear': '恐惧',
    'neutral': '中性',
    'greed': '贪婪',
    'extreme greed': '极度贪婪'
  };
  var MI_SUB_CN = {
    'market_momentum_sp500': '标普动能',
    'stock_price_strength': '股价强度',
    'stock_price_breadth': '股价广度',
    'put_call_options': '看跌/看涨期权',
    'market_volatility_vix': '市场波动(VIX)',
    'junk_bond_demand': '垃圾债需求',
    'safe_haven_demand': '避险需求'
  };
  function miRatingCN(r) {
    if (r === null || r === undefined || r === '') return '';
    return MI_RATING_CN[String(r).trim().toLowerCase()] || String(r);
  }
  function miSubCN(k) {
    if (k === null || k === undefined || k === '') return '';
    return MI_SUB_CN[String(k).trim().toLowerCase()] || String(k);
  }
  /* 一组 FedWatch 概率条（key = hold / cut_Nbp / hike_Nbp）。抽出以便多会议复用。 */
  function miProbsBars(probs) {
    return '<div class="mi-bars">' + Object.keys(probs).map(function (k) {
      var val = num(probs[k]) || 0;
      var label = k.replace('cut_', '降息 ').replace('hike_', '加息 ').replace('bp', 'bp').replace('_', ' ');
      var cls = k.indexOf('cut') === 0 ? 'mi-cut' : (k.indexOf('hike') === 0 ? 'mi-hike' : 'mi-hold');
      return '<div class="mi-bar-row">' +
        '<span class="mi-bar-label">' + esc(label) + '</span>' +
        '<span class="mi-bar-track"><span class="mi-bar-fill ' + cls + '" style="width:' + val.toFixed(1) + '%"></span></span>' +
        '<span class="mi-bar-val">' + val.toFixed(1) + '%</span>' +
        '</div>';
    }).join('') + '</div>';
  }

  function renderMarketIndicators() {
    var mi = DATA && DATA.market_indicators;
    var card = $('#marketIndicatorsCard');
    var body = $('#marketIndicatorsBody');
    if (!card || !body) return;
    if (!mi) {
      card.style.display = 'none';
      return;
    }
    card.style.display = 'block';

    var html = '';
    var fg = mi.fear_greed;
    var fw = mi.fedwatch;

    // ---- F&G：环形图（复用 ring，按 score 自动配色）+ 5 档文字标签 ----
    html += '<div class="mi-block">';
    html += '<div class="mi-title">🌡️ CNN 恐惧贪婪指数</div>';
    if (fg && num(fg.score) !== null) {
      var v = num(fg.score);
      html += '<div class="mi-fg">';
      html += ring(v, 84, miRatingCN(fg.rating));
      html += '<div class="mi-fg-meta">';
      html += '<span class="mi-band ' + miBandClass(v) + '">' + esc(fg.rating ? miRatingCN(fg.rating) : NA) + '</span>';
      if (fg.timestamp) {
        html += '<span class="mi-ts">' + esc(String(fg.timestamp).replace('T', ' ').replace('Z', ' UTC')) + '</span>';
      }
      html += '</div>';
      if (fg.subindicators && Object.keys(fg.subindicators).length) {
        html += '<div class="mi-sub">';
        html += Object.keys(fg.subindicators).map(function (k) {
          var s = fg.subindicators[k] || {};
          return '<span class="mi-sub-item"><b>' + esc(miSubCN(k)) + '</b> ' +
            (num(s.score) === null ? NA : num(s.score).toFixed(1)) +
            ' <em class="' + miBandClass(s.score) + '">' + esc(s.rating ? miRatingCN(s.rating) : '') + '</em></span>';
        }).join('');
        html += '</div>';
      }
      html += '</div>';
    } else {
      html += '<div class="na">暂不可用</div>';
    }
    html += '</div>';

    // ---- FedWatch：FOMC 会议（最多 N 次）+ 概率条形图（hold / cut_Nbp / hike_Nbp）----
    // 新后端给 fw.meetings[]；旧后端只有 next_meeting + probabilities → 回退成单会议。
    html += '<div class="mi-block">';
    html += '<div class="mi-title">🏦 CME FedWatch</div>';
    var fwMeetings = [];
    if (fw) {
      if (fw.meetings && fw.meetings.length) {
        fwMeetings = fw.meetings;
      } else if (fw.next_meeting) {
        fwMeetings = [{ date: fw.next_meeting, probabilities: fw.probabilities }];
      }
    }
    fwMeetings = fwMeetings.filter(function (m) {
      return m && m.probabilities && Object.keys(m.probabilities).length;
    });
    if (fwMeetings.length) {
      var ct = fw.current_target ? ('当前目标区间 ' + esc(fw.current_target)) : '';
      html += fwMeetings.map(function (m, i) {
        return '<div class="mi-fw-meet' + (i ? ' mi-fw-meet-sep' : '') + '">' +
          '<div class="mi-fw-head">' + (i === 0 ? '下次 FOMC：' : '随后 FOMC：') +
          '<b>' + esc(m.date || NA) + '</b>' +
          (i === 0 && ct ? ' <span class="mi-ts">' + ct + '</span>' : '') + '</div>' +
          miProbsBars(m.probabilities) +
          '</div>';
      }).join('');
    } else {
      html += '<div class="na">暂不可用</div>';
    }
    html += '</div>';

    if (mi.error) {
      html += '<div class="mi-err">数据异常：' + esc(JSON.stringify(mi.error)) + '</div>';
    }

    // ---- AI 解读：只展示外部研究写入的文本（本页 0 次 AI 调用）----
    var mai = DATA && DATA.market_ai;
    var maiSections = (mai && mai.sections) || [];
    if (mai && (mai.summary || maiSections.length)) {
      var maiMeta = [mai.generated_at, mai.model].filter(Boolean).join(' · ');
      html += '<div class="mi-block mi-ai">';
      html += '<div class="mi-title">🤖 AI 解读' +
        (maiMeta ? ' <span class="mi-ts">' + esc(maiMeta) + '</span>' : '') + '</div>';
      if (mai.summary) html += '<div class="mi-ai-text">' + esc(mai.summary) + '</div>';
      maiSections.forEach(function (sec) {
        if (!sec || !sec.text) return;
        html += '<div class="mi-ai-sec">' +
          (sec.title ? '<div class="mi-ai-h">' + esc(sec.title) + '</div>' : '') +
          '<div class="mi-ai-text">' + esc(sec.text) + '</div></div>';
      });
      html += '<div class="mi-ai-foot">外部研究生成 · 本页不调用 AI</div>';
      html += '</div>';
    } else {
      html += '<div class="mi-ai-pending">🤖 AI 解读 pending · 等待外部研究写入 ' +
        '<code>market_ai_commentary.json</code>（本页不调用 AI）</div>';
    }

    body.innerHTML = html;
  }

  /* ---------------- serenity-skill 持仓供应链分析板块 ----------------
     数据来自 DATA.skill_serenity（dashboard_export 注入；flag 关 / 文件缺失 → 无该键 → 隐藏整块）。
     纯展示：不重算、不调 AI、不改写任何字段。 */
  function ssList(arr, cls) {
    if (!arr || !arr.length) return '';
    return '<ul class="ss-list ' + cls + '">' + arr.map(function (x) {
      return '<li>' + esc(String(x)) + '</li>';
    }).join('') + '</ul>';
  }
  function ssRow(label, val) {
    if (!val) return '';
    return '<div class="ss-row"><span class="ss-k">' + esc(label) + '</span>' +
      '<span class="ss-v">' + esc(String(val)) + '</span></div>';
  }
  /* v2：**研究优先级卡片**（priorities[]）。这是研究排序，不是买入建议。
     v1 的 evidence 折叠块 / business_position / valuation / gaps 等字段 v2 已不再产出。 */
  function renderSkillSerenity() {
    var sk = DATA && DATA.skill_serenity;
    var card = $('#skillSerenityCard');
    var body = $('#skillSerenityBody');
    if (!card || !body) return;
    var list = sk && sk.priorities;
    if (!list || !list.length) {
      card.style.display = 'none';
      return;
    }
    card.style.display = 'block';
    // v2 语义已从「持仓分析」变为「候选池筛选」—— 静态 h2 文案在这里就地纠正
    // （index.html 不在本次改动范围内；测试脚手架的 mock 元素没有 querySelector，故做能力判断）
    var h2 = (card.querySelector ? card.querySelector('h2') : null);
    if (h2) h2.textContent = '🔗 供应链研究优先级';
    var sub = $('#skillSerenitySub');
    if (sub) {
      sub.textContent = 'serenity-skill' + (sk.skill_version ? ' ' + sk.skill_version : '') +
        ' · TOP ' + list.length + ' 研究优先级（非买入建议）' +
        (sk.universe_size ? ' · 候选池 ' + sk.universe_size + ' 只' : '') +
        (sk.asof ? ' · ' + sk.asof : '');
    }
    var offline = String(sk.mode || '').indexOf('offline') === 0;
    var sv = DATA && DATA.serenity_verified;
    var verMap = {};
    if (sv && sv.items) {
      sv.items.forEach(function (v) { if (v.ticker) verMap[String(v.ticker).toUpperCase()] = v; });
    }
    var html = '';
    if (offline) {
      html += '<div class="ss-note">⚠️ 排名来自离线筛选（基于候选池字段 + serenity 方法论）。' +
        (sv ? '下方「核验」行由 <strong>SEC EDGAR / 财报 / 新闻</strong> 联网补齐，未找到的会标注；'
            : '<strong>未联网核验</strong>公告 / 财报 / 客户信息；') +
        '<strong>本板块只给研究优先级，不构成买入建议。</strong></div>';
    }
    html += '<div class="ss-grid">' + list.map(function (p) {
      var rank = num(p.priority_rank);
      var v = verMap[String(p.ticker || '').toUpperCase()];
      var vBits = [];
      if (v) {
        if (v.earnings_date) vBits.push('财报 ' + v.earnings_date);
        if (v.filings && v.filings.length) vBits.push(v.filings[0].form + ' ' + v.filings[0].date);
        if (v.news && v.news.length) vBits.push('新闻 ' + v.news.length + ' 条');
        if (v.missing && v.missing.length) vBits.push('未找到：' + v.missing.join('/'));
      }
      var vRow = v
        ? '<div class="ss-row"><i>核验</i>' + esc(vBits.join(' · ')) + '</div>'
        : '';
      return '<div class="ss-card">' +
        '<div class="ss-head"><span class="ss-rank">🎯 ' + (rank === null ? '-' : rank) + '</span>' +
        '<b>' + esc(p.ticker || '') + '</b></div>' +
        ssRow('为什么', p.why) +
        vRow +
        ssRow('待核验', p.what_to_verify) +
        '</div>';
    }).join('') + '</div>';
    html += '<div class="ss-foot">仅研究优先级排序，非买入建议' + (offline ? ' · 排名未联网' : '') + '</div>';
    if (sk.error) html += '<div class="ss-bad">数据异常：' + esc(String(sk.error)) + '</div>';
    body.innerHTML = html;
  }

  /* 美股关键宏观指标官方发布日历（客户端兜底 + 倒计时计算，确保每项数据永不缺日期与下次发布时间） */
  var MACRO_SCHED_RULES = {
    unrate:        { freq: 'monthly', kind: 'first_fri',  et: '08:30', bjW: '21:30', bjS: '20:30', rule: '每月首个周五 美东08:30 (BLS)' },
    nonfarm:       { freq: 'monthly', kind: 'first_fri',  et: '08:30', bjW: '21:30', bjS: '20:30', rule: '每月首个周五 美东08:30 (BLS)' },
    adp:           { freq: 'monthly', kind: 'first_wed',  et: '08:15', bjW: '21:15', bjS: '20:15', rule: '每月首个周三 美东08:15 (ADP)' },
    cpi_yoy:       { freq: 'monthly', kind: 'second_wed', et: '08:30', bjW: '21:30', bjS: '20:30', rule: '每月约12日/次周三 美东08:30 (BLS)' },
    core_cpi_yoy:  { freq: 'monthly', kind: 'second_wed', et: '08:30', bjW: '21:30', bjS: '20:30', rule: '每月约12日/次周三 美东08:30 (BLS)' },
    cpi_mom:       { freq: 'monthly', kind: 'second_wed', et: '08:30', bjW: '21:30', bjS: '20:30', rule: '每月约12日/次周三 美东08:30 (BLS)' },
    ism:           { freq: 'monthly', kind: 'first_bday', et: '10:00', bjW: '23:00', bjS: '22:00', rule: '每月首个工作日 美东10:00 (ISM)' },
    umich:         { freq: 'monthly', kind: 'last_fri',   et: '10:00', bjW: '23:00', bjS: '22:00', rule: '每月最后一个周五 美东10:00 (密歇根终值)' },
    eia_crude:     { freq: 'weekly',  kind: 'wed',        et: '10:30', bjW: '23:30', bjS: '22:30', rule: '每周三 美东10:30 (EIA)' },
    eia_crude_chg: { freq: 'weekly',  kind: 'wed',        et: '10:30', bjW: '23:30', bjS: '22:30', rule: '每周三 美东10:30 (EIA)' },
    claims:        { freq: 'weekly',  kind: 'thu',        et: '08:30', bjW: '21:30', bjS: '20:30', rule: '每周四 美东08:30 (DOL)' }
  };

  function _pad2(n) { return (n < 10 ? '0' : '') + n; }
  function _fmtYMD(dt) { return dt.getUTCFullYear() + '-' + _pad2(dt.getUTCMonth() + 1) + '-' + _pad2(dt.getUTCDate()); }
  function _isUsDstApprox(dt) {
    var m = dt.getUTCMonth() + 1;
    return m >= 4 && m <= 10;
  }
  function _nthWdUtc(y, m0, wd, n) {
    if (n > 0) {
      var f = new Date(Date.UTC(y, m0, 1)).getUTCDay();
      var d = 1 + ((wd - f + 7) % 7) + (n - 1) * 7;
      return new Date(Date.UTC(y, m0, d));
    }
    var last = new Date(Date.UTC(y, m0 + 1, 0));
    var ld = last.getUTCDay();
    var diff = (ld - wd + 7) % 7;
    return new Date(Date.UTC(y, m0, last.getUTCDate() - diff));
  }
  function _firstBdayUtc(y, m0) {
    var d = new Date(Date.UTC(y, m0, m0 === 0 ? 2 : 1));
    while (d.getUTCDay() === 0 || d.getUTCDay() === 6) d.setUTCDate(d.getUTCDate() + 1);
    return d;
  }
  function _inferKeyFromIndicator(name) {
    var s = String(name || '');
    if (/失业率/.test(s)) return 'unrate';
    if (/非农/.test(s)) return 'nonfarm';
    if (/核心CPI/.test(s)) return 'core_cpi_yoy';
    if (/CPI月率/.test(s)) return 'cpi_mom';
    if (/CPI/.test(s)) return 'cpi_yoy';
    if (/密歇根/.test(s)) return 'umich';
    if (/ISM|PMI/.test(s)) return 'ism';
    if (/ADP/.test(s)) return 'adp';
    if (/EIA|原油/.test(s)) return 'eia_crude';
    if (/初请/.test(s)) return 'claims';
    return '';
  }

  function macroScheduleInfo(key, it) {
    var k = key || (it && it.key) || _inferKeyFromIndicator(it && (it.name || it.indicator));
    var spec = MACRO_SCHED_RULES[k] || null;
    var now = new Date();
    var todayStr = now.getFullYear() + '-' + _pad2(now.getMonth() + 1) + '-' + _pad2(now.getDate());
    var nextDate = (it && it.next_release_date) ? String(it.next_release_date).slice(0, 10) : '';
    var nextBj = (it && it.next_release_bj) ? String(it.next_release_bj) : '';
    var nextEt = (it && it.next_release_et) ? String(it.next_release_et) : '';
    var rule = (it && it.release_rule) ? String(it.release_rule) : (spec ? spec.rule : '');
    var freq = (it && it.release_freq) ? String(it.release_freq) : (spec ? spec.freq : 'monthly');

    if ((!nextDate || nextDate < todayStr) && spec) {
      var ref = new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()));
      var cand = null;
      if (spec.freq === 'weekly') {
        var wd = spec.kind === 'wed' ? 3 : 4; // Sun=0..Sat=6
        var add = (wd - ref.getUTCDay() + 7) % 7;
        if (add === 0) add = 7;
        cand = new Date(ref.getTime() + add * 86400000);
      } else {
        var y = ref.getUTCFullYear(), m0 = ref.getUTCMonth();
        var prevY = m0 === 0 ? (y - 1) : y, prevM0 = m0 === 0 ? 11 : (m0 - 1);
        var rawD = (it && it.date) ? String(it.date).slice(0, 7) : '';
        if (rawD && /^\d{4}-\d{2}$/.test(rawD)) {
          var ly = Number(rawD.slice(0, 4)), lm0 = Number(rawD.slice(5, 7)) - 1;
          if (ly > prevY || (ly === prevY && lm0 >= prevM0)) {
            m0 += 1; if (m0 > 11) { m0 = 0; y += 1; }
          }
        }
        for (var step = 0; step < 3; step++) {
          if (spec.kind === 'first_fri') {
            cand = _nthWdUtc(y, m0, 5, 1);
            if (cand.getUTCMonth() === 0 && cand.getUTCDate() === 1) cand = new Date(cand.getTime() + 7 * 86400000);
          } else if (spec.kind === 'first_wed') {
            cand = _nthWdUtc(y, m0, 3, 1);
            if (cand.getUTCMonth() === 0 && cand.getUTCDate() === 1) cand = _firstBdayUtc(y, m0);
          } else if (spec.kind === 'second_wed') {
            cand = _nthWdUtc(y, m0, 3, 2);
            if (cand.getUTCDate() < 10) cand = _nthWdUtc(y, m0, 3, 3);
          } else if (spec.kind === 'first_bday') {
            cand = _firstBdayUtc(y, m0);
          } else {
            cand = _nthWdUtc(y, m0, 5, -1);
            if (cand.getUTCMonth() === 11 && cand.getUTCDate() === 25) cand = new Date(cand.getTime() - 86400000);
          }
          if (cand.getTime() > ref.getTime()) break;
          m0 += 1; if (m0 > 11) { m0 = 0; y += 1; }
        }
      }
      if (cand) {
        nextDate = _fmtYMD(cand);
        var bjT = _isUsDstApprox(cand) ? spec.bjS : spec.bjW;
        nextBj = nextDate + ' ' + bjT + ' 北京';
        nextEt = nextDate + ' ' + spec.et + ' ET';
      }
    }

    var countdown = '';
    if (nextDate) {
      var t0 = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
      var p = nextDate.split('-');
      if (p.length === 3) {
        var t1 = Date.UTC(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
        var days = Math.round((t1 - t0) / 86400000);
        if (days <= 0) countdown = '今日';
        else if (days === 1) countdown = '明日';
        else countdown = days + '天后';
      }
    }
    return { freq: freq, rule: rule, nextDate: nextDate, nextBj: nextBj, nextEt: nextEt, countdown: countdown };
  }

  function macroDateLabel(rawDate, freq) {
    if (!rawDate) return '';
    var s = String(rawDate).trim();
    if (freq === 'weekly' && s.length >= 10) return '截至 ' + s.slice(0, 10);
    if (s.length >= 7) return '数据期 ' + s.slice(0, 7);
    return s;
  }

  function macroForecastRow(it) {
    if (!it) return '';
    var d = num(it.surprise);
    var unit = it.unit || '%';
    var dir = '', cls = '';
    if (d !== null) {
      if (d > 0.05) { dir = '高于预期'; cls = 'up'; }
      else if (d < -0.05) { dir = '低于预期'; cls = 'down'; }
      else { dir = '符合预期'; cls = 'flat'; }
    }
    var matchedInd = (DATA && DATA.macro_indicators && DATA.macro_indicators.items)
      ? DATA.macro_indicators.items.find(function (x) { return x && x.key === it.key; })
      : null;
    var sched = macroScheduleInfo(it.key, matchedInd || it);
    var nextTag = sched.nextBj
      ? '<span class="mf-d" title="' + esc((sched.nextEt || '') + (sched.rule ? ' · ' + sched.rule : '')) + '" style="color:#1d4ed8;font-weight:600">⏰ 下次 ' + esc(sched.nextBj.slice(5)) + (sched.countdown ? ' (' + esc(sched.countdown) + ')' : '') + '</span>'
      : '';
    var nums = '<span>预期 <b>' + nv(it.forecast, 2) + unit + '</b></span>' +
      '<span>实际 <b class="' + cls + '">' + nv(it.actual, 2) + unit + '</b></span>' +
      '<span>差值 <b class="' + cls + '">' +
        (d === null ? NA : (d > 0 ? '+' : '') + fmt(d, 2) + 'pp') + '</b></span>' +
      '<span class="mf-dir ' + cls + '">' + dir + '</span>';
    return '<div class="mf-row">' +
      '<div class="mf-h"><b>' + esc(it.indicator || NA) + '</b>' +
        (it.period ? '<span class="mf-p">📅 ' + esc(it.period) + '</span>' : '') +
        (it.released_at ? '<span class="mf-d">' + esc(it.released_at) + '</span>' : '') +
        nextTag +
      '</div>' +
      '<div class="mf-nums">' + nums + '</div>' +
      (it.impact ? '<div class="mf-imp">' + esc(it.impact) + '</div>' : '') +
      '</div>';
  }

  function forecastFor(key) {
    var mf = DATA && DATA.macro_forecast;
    if (!mf || !mf.items) return null;
    var hit = mf.items.find(function (x) { return x.key === key; });
    if (hit) return hit;
    if (key === 'cpi_yoy') {
      return mf.items.find(function (x) {
        return /CPI/.test(x.indicator || '') && !/核心/.test(x.indicator || '');
      }) || null;
    }
    return null;
  }

  function macroIndicatorCard(it) {
    if (!it) return '';
    var v = num(it.value);
    var unit = it.unit || '';
    var valTxt = v === null ? NA
      : (unit === '%' ? fmt(v, 2) + '%'
        : unit === 'K' ? fmt(v, 0) + 'K'
          : unit === '千桶' ? fmt(v, 0)
            : unit === 'M' ? fmt(v, 2) + 'M'
              : fmt(v, 1));
    var chg = num(it.change);
    var chgCls = chg === null ? '' : (chg > 0 ? 'up' : (chg < 0 ? 'down' : 'flat'));
    var chgTxt = chg === null ? '' : ((chg > 0 ? '+' : '') + fmt(chg, unit === '%' ? 2 : 0) +
      (unit === '%' ? 'pp' : (unit === 'K' ? 'K' : '')));
    var matchedInd = (DATA && DATA.macro_indicators && DATA.macro_indicators.items)
      ? DATA.macro_indicators.items.find(function (x) { return x && x.key === it.key; })
      : null;
    var sched = macroScheduleInfo(it.key, matchedInd || it);
    var f = forecastFor(it.key);
    var dateTxt = macroDateLabel(it.date, sched.freq) || (f && f.period ? ('数据期 ' + String(f.period)) : '');
    var meta = [];
    if (it.prev != null) {
      meta.push('前值 ' + (unit === 'K' ? fmt(it.prev, 0) + 'K'
        : unit === '%' ? fmt(it.prev, 2) + '%' : fmt(it.prev, 1)));
    }
    if (it.source) meta.push(it.source);
    var schedHtml = '<div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-top:6px;padding-top:5px;border-top:1px dashed #e2e8f0;font-size:11px;line-height:1.35">' +
      (dateTxt ? '<span style="padding:1px 6px;border-radius:6px;background:#f1f5f9;color:#334155;font-weight:600">📅 ' + esc(dateTxt) + '</span>' : '') +
      (sched.nextBj
        ? '<span title="' + esc((sched.nextEt || '') + (sched.rule ? ' · ' + sched.rule : '')) + '" style="padding:1px 6px;border-radius:6px;background:#eff6ff;color:#1d4ed8;font-weight:600">⏰ 下次 ' + esc(sched.nextBj.slice(5)) + (sched.countdown ? ' · ' + esc(sched.countdown) : '') + '</span>'
        : '') +
      '</div>';
    var fHtml = '';
    if (f) {
      /* 实际值以当前指标为准（不同页面可能修订），避免卡片数值与「实际」打架 */
      var act = v !== null ? v : num(f.actual);
      var d = (act !== null && num(f.forecast) !== null) ? act - num(f.forecast) : null;
      var cls = d === null ? 'flat' : (d > 0.05 ? 'up' : (d < -0.05 ? 'down' : 'flat'));
      var dir = d === null ? '' : (d > 0.05 ? '高于预期' : (d < -0.05 ? '低于预期' : '符合预期'));
      var u = it.unit === '%' ? '%' : '';
      fHtml = '<div class="macro-fc">' +
        '<span>预期 <b>' + fmt(f.forecast, 1) + u + '</b></span>' +
        '<span>实际 <b>' + (act === null ? NA : fmt(act, 1) + u) + '</b></span>' +
        '<span>差值 <b>' + (d === null ? NA : (d > 0 ? '+' : '') + fmt(d, 2) + 'pp') + '</b></span>' +
        '<span class="' + cls + '">' + dir + '</span></div>';
    } else {
      fHtml = '<div class="macro-fc na">一致预期：暂无</div>';
    }
    return '<div class="macro-econ">' +
      '<div class="macro-econ-h">' + esc(it.name || '') +
        (it.value === null ? ' <span class="macro-kind">数据缺失</span>'
          : (it.source_status === 'fallback' ? ' <span class="macro-kind">兜底源</span>' : '')) + '</div>' +
      '<div class="macro-econ-v">' + esc(valTxt) +
        (chgTxt ? ' <span class="macro-d ' + chgCls + '">' + (chg > 0 ? '▲' : (chg < 0 ? '▼' : '→')) + chgTxt.replace(/^[+-]/, '') + '</span>' : '') +
      '</div>' +
      (fHtml || '') +
      ((DATA && DATA.macro_cpi_ai && DATA.macro_cpi_ai.analyses && DATA.macro_cpi_ai.analyses[it.key])
        ? '<div class="macro-ai-b">🤖 ' + esc(DATA.macro_cpi_ai.analyses[it.key]) + '</div>'
        : '') +
      schedHtml +
      (meta.length ? '<div class="macro-econ-m" style="margin-top:4px">' + esc(meta.join(' · ')) + '</div>' : '') +
      '</div>';
  }

  function macroEconCard(e) {
    if (!e) return '';
    var delta = macroDelta(e.value, e.prev);
    var sent = e.sentiment ? sentIcon(e.sentiment) : '';
    var rationale = (e.sentiment && e.rationale)
      ? '<div class="news-rationale">' + esc(e.rationale) + '</div>' : '';
    var prevTxt = (e.prev != null && e.prev !== '') ? ('前值 ' + esc(String(e.prev))) : '';
    var src = e.source ? (' · ' + esc(e.source)) : '';
    /* 月度指标（CPI/核心CPI/失业率/PCE）的 date 是**数据期**（如 2026-09-01 = 9 月），
       不是"9 月 1 日抓的数"。直接显示原始日期会让人误以为数据很旧，这里转成
       「2026年9月」并标注「数据期」，同时对真正滞后的数据给出天数提示。 */
    var pinfo = macroPeriodInfo(e.date);
    var dateTxt = pinfo
      ? (pinfo.monthly ? (' · 数据期 ' + pinfo.label) : (' · ' + pinfo.label))
      : (e.date ? (' · ' + esc(String(e.date))) : '');
    var staleTxt = '';
    if (pinfo && pinfo.monthly) {
      var lag = macroLagDays(pinfo.end, MACRO && MACRO.generated_at);
      if (lag != null && lag > 60) {
        staleTxt = '<span class="macro-stale" title="该月度指标已超过 60 天未更新">⚠️ 滞后 ' + lag + ' 天</span>';
      }
    }
    var isYoy = e.indicator === 'CPI' || e.indicator === '核心CPI' || e.indicator === '核心PCE';
    var tip = pinfo && pinfo.monthly
      ? ' title="月度指标：显示的是数据所属月份（美国 CPI/失业率通常在每月中旬公布上月数据）"'
      : '';
    return '<div class="macro-econ"' + tip + '>' +
      '<div class="macro-econ-h">' + esc(e.indicator || '') + ' ' + sent +
        (pinfo && pinfo.monthly ? ' <span class="macro-kind">月度</span>' : '') +
        (isYoy ? ' <span class="macro-kind">同比</span>' : '') + '</div>' +
      '<div class="macro-econ-v">' + esc(e.value != null && e.value !== '' ? String(e.value) : '—') +
      (delta ? (' <span class="macro-d ' + delta.cls + '">' + delta.txt + '</span>') : '') + '</div>' +
      '<div class="macro-econ-m">' + prevTxt + src + dateTxt + staleTxt + '</div>' +
      rationale +
      '</div>';
  }

  var MONTHS_EN = {
    january: 1, february: 2, march: 3, april: 4, may: 5, june: 6,
    july: 7, august: 8, september: 9, october: 10, november: 11, december: 12,
    jan: 1, feb: 2, mar: 3, apr: 4, jun: 6, jul: 7, aug: 8, sep: 9, sept: 9,
    oct: 10, nov: 11, dec: 12
  };

  /* '2026-09-01' / 'August 2026' → {label:'2026年9月', end:'2026-09-30', monthly:true}
     '2026-10-24' → {label:'10-24', end:'2026-10-24', monthly:false}；无法解析 → null */
  function macroPeriodInfo(d) {
    if (d == null || d === '') return null;
    var s = String(d).trim();
    var m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
    if (m) {
      var y = +m[1], mo = +m[2], day = +m[3];
      if (day === 1) {
        var last = new Date(y, mo, 0).getDate();
        return { label: y + '年' + mo + '月', monthly: true,
                 end: y + '-' + (mo < 10 ? '0' : '') + mo + '-' + (last < 10 ? '0' : '') + last };
      }
      return { label: (mo < 10 ? '0' : '') + mo + '-' + (day < 10 ? '0' : '') + day,
               monthly: false, end: s };
    }
    var m2 = s.match(/^([A-Za-z]+)\.?\s+(\d{4})$/);
    if (m2) {
      var mo2 = MONTHS_EN[String(m2[1]).toLowerCase()];
      if (mo2) {
        var y2 = +m2[2], last2 = new Date(y2, mo2, 0).getDate();
        return { label: y2 + '年' + mo2 + '月', monthly: true,
                 end: y2 + '-' + (mo2 < 10 ? '0' : '') + mo2 + '-' + (last2 < 10 ? '0' : '') + last2 };
      }
    }
    return null;
  }

  /* 数据期结束日 → 抓取时间 的天数差；无法解析返回 null */
  function macroLagDays(endIso, generatedAt) {
    if (!endIso || !generatedAt) return null;
    var a = new Date(endIso + 'T00:00:00Z');
    var b = new Date(String(generatedAt));
    if (isNaN(a.getTime()) || isNaN(b.getTime())) return null;
    return Math.max(0, Math.round((b.getTime() - a.getTime()) / 86400000));
  }


  function macroSpeakerCard(s) {
    if (!s) return '';
    var person = s.person ? ('<b class="macro-spk-person">' + esc(s.person) + '</b> ') : '';
    var sent = s.sentiment ? sentIcon(s.sentiment) : '';
    var rationale = (s.sentiment && s.rationale)
      ? '<div class="news-rationale">' + esc(s.rationale) + '</div>' : '';
    var meta = [s.time, s.source, s.age_tag].filter(Boolean).map(esc).join(' · ');
    var sSent = e_sentiment(s.sentiment);
    if (sSent === 'neutral' && !s.sentiment) sSent = newsSentiment(s);
    return '<div class="macro-spk sent-' + sSent + '">' +
      '<span class="sent-badge s-' + sSent + '">' + sentLabel(sSent) + '</span>' +
      '<div class="macro-spk-h">' + person + sent + '</div>' +
      '<div class="macro-spk-c">' + esc(
        (s.content_cn) || (DATA && DATA.translations && DATA.translations[s.content]) ||
        s.content || '') + '</div>' +
      (meta ? ('<div class="macro-econ-m">' + meta + '</div>') : '') +
      rationale +
      '</div>';
  }

  /* 经济数据 value/prev 均为百分比字符串（如 "3.20%"）；计算方向（百分点），仅展示箭头不重算。
     通胀类 prev=None → 无 delta；利率类 prev 有值 → 显示 ▲/▼ 与差值。 */
  function macroDelta(v, prev) {
    var a = pctNum(v), b = pctNum(prev);
    if (a === null || b === null || b === 0) return null;
    var d = a - b;
    if (Math.abs(d) < 0.005) return { txt: '→', cls: 'na' };
    return { txt: (d > 0 ? '▲' : '▼') + Math.abs(d).toFixed(2) + 'pt', cls: d > 0 ? 'up' : 'down' };
  }

  function pctNum(s) {
    if (s == null || s === '') return null;
    var m = String(s).match(/-?\d+(\.\d+)?/);
    return m ? parseFloat(m[0]) : null;
  }

  /* 新闻/讲话情绪：宏观+央行鹰鸽关键词加权打分（纯展示，不改数据） */
  var SENT_BULL_STRONG = [
    'rate cut', 'rate cuts', 'cuts rates', 'cut interest rates', 'dovish', 'easing',
    'yields ease', 'yields fall', 'disinflation', 'soft landing', 'stimulus', 'pause hikes',
    'record high', 'raises guidance', 'beats expectations', 'buyback',
    '降息', '转鸽', '鸽派', '宽松', '扩表', '收益率回落', '软着陆', '刺激', '减税', '停火', '超预期', '创新高', '大涨', '回购'
  ];
  var SENT_BEAR_STRONG = [
    'rate hike', 'rate hikes', 'raises rates', 'raised interest rates', 'raises interest rates',
    'raising interest rates', 'lifts key interest rate', 'hikes rates', 'more hikes',
    'additional hikes', 'hawkish', 'higher for longer', 'tightening', 'inflation is too high',
    'sticky inflation', 'yields top', 'yields surge', 'sanctions', 'tariff', 'tariffs',
    'trade war', 'recession', 'shutdown', 'default', 'debt ceiling', 'hurting the us economy',
    '加息', '转鹰', '鹰派', '点阵图转鹰', '收紧', '紧缩', '缩表', '通胀过高', '通胀反弹',
    '制裁', '关税', '贸易战', '衰退', '停摆', '违约', '暴跌', '崩盘', '重挫', '冲击经济'
  ];
  var SENT_BULL = [
    'rally', 'rallies', 'surge', 'surges', 'soar', 'soars', 'beat', 'beats', 'upgrade',
    'strong', 'growth', 'profit', 'optimistic', 'gain', 'gains', 'rebound', 'rebounds',
    '利好', '上涨', '上调', '增长', '反弹', '盈利'
  ];
  var SENT_BEAR = [
    'plunge', 'slump', 'sink', 'sinks', 'fall', 'falls', 'drop', 'drops', 'miss', 'misses',
    'downgrade', 'layoff', 'layoffs', 'warning', 'warns', 'cuts forecast', 'cuts guidance',
    'cuts spending', 'job cuts', 'dividend cut', 'loss', 'losses', 'weak', 'selloff',
    'sell-off', 'crash', 'risk', 'inflation', 'reckoning',
    '利空', '下跌', '大跌', '低于预期', '下调', '裁员', '警告', '亏损', '通胀', '承压'
  ];
  function newsSentiment(x) {
    var trMap = (DATA && DATA.translations) || {};
    var parts = [];
    if (x) {
      if (x.headline) { parts.push(x.headline); if (trMap[x.headline]) parts.push(trMap[x.headline]); }
      if (x.headline_cn) parts.push(x.headline_cn);
      if (x.content) { parts.push(x.content); if (trMap[x.content]) parts.push(trMap[x.content]); }
      if (x.content_cn) parts.push(x.content_cn);
      if (x.summary) parts.push(x.summary);
    }
    var t = parts.join(' ').toLowerCase();
    if (!t) return 'neutral';
    // Guard: "despite ... call for a cut" is NOT a rate cut
    t = t.replace(/despite[^.,;]*call for a cut/g, '');
    var bull = 0, bear = 0;
    SENT_BULL_STRONG.forEach(function (w) { if (t.indexOf(w) >= 0) bull += 2; });
    SENT_BEAR_STRONG.forEach(function (w) { if (t.indexOf(w) >= 0) bear += 2; });
    SENT_BULL.forEach(function (w) { if (t.indexOf(w) >= 0) bull += 1; });
    SENT_BEAR.forEach(function (w) { if (t.indexOf(w) >= 0) bear += 1; });
    if (bull > bear) return 'bull';
    if (bear > bull) return 'bear';
    return 'neutral';
  }
  function sentLabel(k) { return k === 'bull' ? '利好' : (k === 'bear' ? '利空' : '中性'); }
  function e_sentiment(v) {
    var t = String(v || '').toLowerCase();
    if (t.indexOf('bull') >= 0 || t.indexOf('positive') >= 0) return 'bull';
    if (t.indexOf('bear') >= 0 || t.indexOf('negative') >= 0) return 'bear';
    return 'neutral';
  }

  function newsRow(x) {
    if (!x || !x.headline) return '';
    var t = fmtBJ(x.datetime);
    var src = x.source ? ' · ' + esc(x.source) : '';
    var url = x.url || '';
    var trMap = (DATA && DATA.translations) || {};
    var title = x.headline_cn || trMap[x.headline] || x.headline;
    var head = '<a class="news-h" href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">' +
      esc(title) + '</a>';
    var rawSent = (x.sentiment === 'bullish' || x.sentiment === 'bearish' || x.sentiment === 'neutral')
      ? (x.sentiment === 'bullish' ? 'bull' : (x.sentiment === 'bearish' ? 'bear' : 'neutral'))
      : 'neutral';
    var sent = rawSent !== 'neutral' ? rawSent : newsSentiment(x);
    var badge = '<span class="sent-badge s-' + sent + '">' + sentLabel(sent) + '</span>';
    /* 行业利好/利空映射标签（GICS 11 大行业 ETF） */
    var secTags = '';
    if (Array.isArray(x.sector_impacts) && x.sector_impacts.length) {
      secTags = '<span class="news-sec-tags" style="display:inline-flex;flex-wrap:wrap;gap:4px;margin-left:6px;vertical-align:middle">' +
        x.sector_impacts.slice(0, 3).map(function (si) {
          var isB = si.dir === 'bullish';
          var cls = isB ? 'nsp-bull' : 'nsp-bear';
          var icon = isB ? '▲利好' : '▼利空';
          return '<span class="news-sec-pill ' + cls + '" title="' + esc(si.reason || '') + '">' +
            icon + ' ' + esc(si.name_zh || si.ticker) + ' ' + esc(si.ticker) + '</span>';
        }).join('') + '</span>';
    }
    /* rationale：1 句中文简评（≤30字）；为空则不渲染该行 */
    var rationale = x.rationale
      ? '<div class="news-rationale">' + esc(x.rationale) + '</div>' : '';
    return '<div class="news-item sent-' + sent + '">' + badge +
      '<span class="news-t">' + esc(t) + '</span>' + head + secTags +
      '<span class="news-src">' + src + '</span>' + rationale + '</div>';
  }

  function isMarketRelevant(x) {
    // market_relevant === false → 过滤掉（AI 判定对美股市场无直接或间接影响）；
    // 缺失 / true / 其它值 → 显示（保守，不误删，且向后兼容旧数据）。
    return !x || x.market_relevant !== false;
  }

  function isNewsVisible(x) {
    // 统一可见性：市场相关 且 非中性情绪。砍掉所有 neutral 条目（中性不提供方向信息）。
    // · market_relevant === false → 隐藏；· sentiment === 'neutral' → 隐藏；
    // · 缺失 / true / bullish / bearish → 保留（向后兼容旧数据，缺失情绪不误删）。
    return isMarketRelevant(x) && !(x && x.sentiment === 'neutral');
  }

  function sentIcon(s) {
    if (s === 'bullish') return '<span class="news-sent" title="利好">🟢</span>';
    if (s === 'bearish') return '<span class="news-sent" title="利空">🔴</span>';
    if (s === 'neutral') return '<span class="news-sent" title="中性">⚪</span>';
    return '';
  }

  function fmtBJ(ts) {
    if (!ts) return '';
    try {
      /* 转北京时间 UTC+8：把 epoch 毫秒 +8h 后用 UTC getter 取，即北京本地时间 */
      var bj = new Date(ts * 1000 + 8 * 3600 * 1000);
      function p(n) { return (n < 10 ? '0' : '') + n; }
      return p(bj.getUTCMonth() + 1) + '-' + p(bj.getUTCDate()) + ' ' +
        p(bj.getUTCHours()) + ':' + p(bj.getUTCMinutes());
    } catch (e) { return ''; }
  }

  /* ---------------- 顶部：数据源与更新时间 ---------------- */
  function renderHeader() {
    var tag = $('#dataTag');
    if (tag) {
      tag.className = 'tag tag-real';
      tag.textContent = 'REAL · dashboard_data.json';
      tag.title = '数据源：' + (META.data_source || 'n/a');
    }
    var up = $('#updatedTag');
    if (up) {
      var g = DATA.generated_at || '';
      up.textContent = 'Data updated: ' + (g ? g.replace('T', ' ').replace('Z', ' UTC') : NA);
    }
    var se = $('#sessionTag');
    if (se) se.textContent = META.pending_scan_date ? 'Scan ' + META.pending_scan_date : '—';
    var fi = $('#footInfo');
    if (fi) {
      fi.textContent = 'Data Source: dashboard_data.json' +
        (META.pending_csv ? ' · 源 CSV ' + META.pending_csv : '') +
        ' · 本页不含任何模拟数据';
    }
    var df = $('#dFoot');
    if (df) df.textContent = 'Data Source: dashboard_data.json · 本页不含任何模拟数据';

    /* 陈旧告警：最新 AI 快照（stocks[].scan_date）距今超过 2 个交易日 -> 顶部横幅。
       复用现有 .notice.err 样式；数据缺失一律不显示，绝不猜测。 */
    (function () {
      var rows = (DATA && DATA.stocks) || [];
      var dates = [];
      for (var i = 0; i < rows.length; i++) {
        var ds = (rows[i] && rows[i].scan_date) ? String(rows[i].scan_date).slice(0, 10) : '';
        if (/^\d{4}-\d{2}-\d{2}$/.test(ds)) dates.push(ds);
      }
      if (!dates.length) return;
      dates.sort();
      var maxDate = dates[dates.length - 1];
      var base = (DATA && DATA.generated_at) ? String(DATA.generated_at).slice(0, 10) : maxDate;
      var md = new Date(maxDate + 'T00:00:00Z'), bd = new Date(base + 'T00:00:00Z');
      if (isNaN(md.getTime()) || isNaN(bd.getTime())) return;
      var days = Math.round((bd - md) / 86400000), biz = 0, cur = md;
      for (var k = 0; k < days; k++) {
        cur = new Date(cur.getTime() + 86400000);
        var wd = cur.getUTCDay();
        if (wd !== 0 && wd !== 6) biz++;
      }
      if (biz <= 2) return;
      var msg = '\u26a0\ufe0f AI \u5206\u6790\u5df2 ' + biz +
                ' \u4e2a\u4ea4\u6613\u65e5\u672a\u66f4\u65b0\uff08\u6700\u65b0\uff1a' +
                maxDate + '\uff09';
      if (META.ai_status === 'partial') {
        msg += '\uff08\u90e8\u5206\u6570\u636e\u6765\u81ea\u7f13\u5b58\u56de\u586b\uff09';
      }
      var box = document.getElementById('aiStaleBanner');
      if (!box) {
        box = document.createElement('div');
        box.id = 'aiStaleBanner';
        box.className = 'notice err';
        var host = document.getElementById('view') || document.body;
        host.insertBefore(box, host.firstChild);
      }
      box.textContent = msg;
    })();
  }

  /* ---------------- 顶部：Scan/Review/Evolve 运行状态（独立字段，绝不互相覆盖） ---------------- */
  function toBeijingTime(iso) {
    if (!iso) return NA;
    var d = new Date(iso);
    if (isNaN(d.getTime())) return NA;
    // 北京时间 = UTC+8，固定无夏令时，不依赖浏览器本地时区
    var bj = new Date(d.getTime() + 8 * 3600 * 1000);
    var p = function (n) { return (n < 10 ? '0' : '') + n; };
    return bj.getUTCFullYear() + '-' + p(bj.getUTCMonth() + 1) + '-' + p(bj.getUTCDate()) +
      ' ' + p(bj.getUTCHours()) + ':' + p(bj.getUTCMinutes()) + ':' + p(bj.getUTCSeconds());
  }

  function renderRuntime() {
    var RT = DATA.runtimes || {};
    function renderOne(key) {
      var entry = RT[key] || {};
      var latest = entry.latest || null;
      var lastSuccess = entry.last_success || null;
      var statusEl = $('#' + key + 'Status');
      var timeEl = $('#' + key + 'RunTime');
      var shaEl = $('#' + key + 'RunSha');

      var status = latest ? latest.status : null;
      var conclusion = latest ? latest.conclusion : null;

      var badge = '', cls = 'rt-nodata', timeText = NA;

      if (!latest) {
        badge = 'NO DATA';
        cls = 'rt-nodata';
      } else if (status === 'in_progress') {
        badge = 'RUNNING';
        cls = 'rt-running';
        timeText = 'Started ' + toBeijingTime(latest.started_at || latest.created_at);
      } else if (status === 'queued' || status === 'pending' || status === 'waiting' || status === 'requested') {
        badge = 'QUEUED';
        cls = 'rt-queued';
        timeText = 'Queued ' + toBeijingTime(latest.created_at);
      } else if (status === 'completed') {
        if (conclusion === 'success') { badge = 'SUCCESS'; cls = 'rt-success'; }
        else if (conclusion === 'failure') { badge = 'FAILED'; cls = 'rt-failed'; }
        else if (conclusion === 'cancelled') { badge = 'CANCELLED'; cls = 'rt-cancelled'; }
        else if (conclusion === 'skipped') { badge = 'SKIPPED'; cls = 'rt-skipped'; }
        else { badge = (conclusion || 'COMPLETED').toUpperCase(); cls = 'rt-skipped'; }
        timeText = 'Last run: ' + toBeijingTime(latest.updated_at);
      } else {
        badge = (status || 'UNKNOWN').toUpperCase();
        cls = 'rt-nodata';
        timeText = toBeijingTime(latest.created_at);
      }

      var sha = (latest && latest.head_sha) || (lastSuccess && lastSuccess.head_sha) || '';
      var runNum = (latest && latest.run_number) ? ('Run #' + latest.run_number) : '';

      if (statusEl) {
        statusEl.textContent = badge;
        statusEl.className = 'rt-status ' + cls;
      }
      if (timeEl) {
        timeEl.textContent = timeText;
        timeEl.title = 'Asia/Shanghai (UTC+8) · latest.status/conclusion 来自 GitHub Actions 原始值';
      }
      if (shaEl) {
        shaEl.textContent = sha ? (sha + (runNum ? '  ·  ' + runNum : '')) : '';
      }
      paintRuntimeModel(key, statusEl);
    }
    renderOne('scan');
    renderOne('review');
    renderOne('evolve');
  }

  /* ---------------------------------------------------------
     运行时模型：让用户一眼看出中转站是否偷换了模型。
     数据来自 dashboard_data.json 的 model_usage（由 clawsocket_compat.py
     在真实 POST 成功那一刻记录 upstream_model，不是我们请求的模型）。
     无记录 / model 为空 → 不渲染任何小字；fallback=true → warn 样式 + ⚠️。
     --------------------------------------------------------- */
  function runtimeModelHtml(kind, id) {
    var mu = (DATA && DATA.model_usage) || {};
    var rec = mu[kind];
    if (!rec || !rec.model) return '';
    var full = String(rec.model);
    var short = full.indexOf('claude-') === 0 ? full.slice(7) : full;   /* claude-fable-5-1 → fable-5-1 */
    return '<span id="' + id + '" class="runtime-model' + (rec.fallback ? ' warn' : '') + '"' +
      ' title="请求 ' + esc(rec.requested || '?') + ' · 实际 ' + esc(full) +
      (rec.fallback ? '（运行时降级）' : '') + '">' +
      (rec.fallback ? '⚠️ ' : '') + esc(short) + '</span>';
  }

  /* 幂等：先摘掉上一次渲染的同一个 id，再插到状态徽章之后（refreshRuntime 每 60 秒会重渲染） */
  function paintRuntimeModel(key, statusEl) {
    if (!statusEl) return;
    var id = 'rtModel' + key.charAt(0).toUpperCase() + key.slice(1);
    var prev = (document.getElementById ? document.getElementById(id) : null);
    if (prev && prev.parentNode) prev.parentNode.removeChild(prev);
    var html = runtimeModelHtml(key, id);
    if (!html || typeof statusEl.insertAdjacentHTML !== 'function') return;
    statusEl.insertAdjacentHTML('afterend', html);
  }

  /* 每 60 秒只刷新 runtime 数据，不整页 reload，不触碰其他页面状态 */
  function refreshRuntime() {
    window.fetch(dataUrl(), { cache: 'no-store' })
      .then(function (res) { return res.ok ? res.json() : Promise.reject(new Error('HTTP ' + res.status)); })
      .then(function (d) {
        if (d && d.runtimes) {
          DATA.runtimes = d.runtimes;
          renderRuntime();
        }
      })
      .catch(function (err) {
        console.warn('[Dashboard] runtime refresh failed:', err && err.message);
      });
  }

  /* ---------------- 1. Global Market 状态栏 ---------------- */
  var TOP_KEYS = ['S&P 500', 'Nasdaq', 'Dow Jones', 'VIX', 'US10Y', 'DXY', 'Gold', 'WTI'];
  function assetByName(name) {
    var list = MARKET.assets || [], i;
    for (i = 0; i < list.length; i++) if (list[i].name === name) return list[i];
    return null;
  }
  function assetPriceTxt(a) {
    if (!a) return NA;
    var p = num(a.price);
    if (p === null) return MARKET_NA;
    var d = (a.unit === 'percent yield') ? 3 : 2;
    return fmt(p, d);
  }
  function assetChgTxt(a, key) {
    if (!a) return NA;
    var v = num(a[key]);
    return v === null ? NA : signed(v, 2) + '%';
  }

  /* 状态（市场状态 / 行情状态）：只用 dashboard_data.json 的真实字段，不硬编码、不推测。
     1) market.regime.market —— 真实 Market Regime（来自 pending CSV 的 Market_Regime 列）
     2) 该字段为 null 时（meta.missing_fields 会标记 regime.market），用真实行情状态兜底：
        meta.network_status / market.live_quote_count / market.frozen_outside_session_count / market.total_count */
  function regimeTxt(rg) {
    var src = (rg && rg.source) ? String(rg.source) : 'Market Regime 未提供';
    if (rg && rg.market) {
      return { txt: String(rg.market), title: 'Market Regime · market.regime.market' };
    }
    var live = num(MARKET.live_quote_count), total = num(MARKET.total_count),
        frozen = num(MARKET.frozen_outside_session_count);
    var net = META.network_status ? String(META.network_status) : '';
    var txt = NA;
    if (net && net.toLowerCase() !== 'ok') {
      txt = '网络 ' + net;                                  /* 真实 network_status */
    } else if (total !== null && total > 0 && (live !== null || frozen !== null)) {
      txt = '实时 ' + (live === null ? NA : live) + '/' + total +
        (frozen ? ' · 冻结 ' + frozen : '');                 /* 真实实时 / 冻结计数 */
    }
    return { txt: txt, title: 'Market Regime 为 null（' + src + '）· 此处显示真实行情状态' };
  }

  function renderGmBar() {
    var rg = MARKET.regime || {};
    var date = META.pending_scan_date || (DATA && DATA.generated_at ? DATA.generated_at.slice(0, 10) : NA);
    var rs = regimeTxt(rg);

    var html = '<div class="gm-grid"><div class="gm-cell hero">' +
      '<div class="gm-date">' + date + ' <small>Scan 日期 · 真实数据（非模拟）</small></div>' +
      '<span class="regime" title="' + esc(rs.title) + '"><i></i>' + esc(rs.txt) + '</span>' +
      '<div class="regime-meta">VIX <b>' + nv(rg.vix, 2) + '</b> · Options <b>' + OPTIONS.length + '</b></div>' +
      '</div>';

    TOP_KEYS.forEach(function (k) {
      var a = assetByName(k);
      var pTxt = assetPriceTxt(a);
      var cTxt = assetChgTxt(a, 'change_1d');
      var cVal = num(a && a.change_1d);
      html += '<div class="gm-cell" title="' + esc((a && a.symbol) || k) + '">' +
        '<div class="gm-k">' + k + '</div>' +
        '<div class="gm-v' + (naIf(pTxt) ? ' na' : '') + '">' + pTxt + '</div>' +
        '<div class="gm-c ' + (cVal === null ? 'na' : dirCls(cVal)) + '">' + cTxt + '</div></div>';
    });
    html += '</div>';
    var gmEl = $('#gmBar');
    if (gmEl) gmEl.innerHTML = html;
  }

  /* Review 里程碑索引 key（normalize 里用 msKey 建 REV_MS 索引，供其它模块复用） */
  function msKey(ticker, recDate, tag) {
    return String(ticker || '') + '|' + String(recDate || '') + '|' + String(tag || '');
  }

  /* ---------------- 4. Global Markets ---------------- */
  var GM_GROUPS = [
    { name: '股指与波动', keys: ['index', 'volatility'] },
    { name: '利率与汇率', keys: ['rate', 'fx'] },
    { name: '商品与能源', keys: ['commodity', 'energy'] }
  ];
  function nmKey(s) {
    return String(s || '').replace(/[\s·（）()\-_]/g, '').toLowerCase();
  }

  function renderGlobal() {
    var assets = MARKET.assets || [];
    var avail = num(MARKET.available_count) || assets.filter(function (a) { return a.available; }).length;

    var notice = $('#gmNotice');
    if (notice) {
      if (NET_DOWN) {
        notice.innerHTML = '<div class="notice"><b>Market data temporarily unavailable</b> · ' +
          'meta.network_status = <b>' + esc(String(META.network_status)) + '</b>' +
          '（' + avail + '/' + assets.length + ' 项有价）。行情恢复后由 dashboard_export.py 重新导出即可自动显示，本页不会用任何数字占位。</div>';
      } else {
        notice.innerHTML = '';
      }
    }
    var sub = $('#gmSub');
    if (sub) sub.textContent = '全球市场 · ' + assets.length + ' 项 · 有价 ' + avail;

    var mount = $('#macroGlobal') || $('#globalWrap');
    if (!mount) return;
    /* 与宏观九项指标去重：同名（去掉空格/符号后）不再重复展示 */
    var dup = {};
    if (DATA && DATA.macro_indicators && DATA.macro_indicators.items) {
      DATA.macro_indicators.items.forEach(function (i) {
        if (i && i.name) dup[nmKey(i.name)] = 1;
      });
    }
    mount.innerHTML = GM_GROUPS.map(function (g) {
      var items = assets.filter(function (a) {
        return g.keys.indexOf(a.group) >= 0 && !dup[nmKey(a.name)];
      });
      if (!items.length) return '';
      return '<div class="ggroup"><div class="gg-h">' + g.name + '</div><div class="gg-grid">' +
        items.map(function (a) {
          var pTxt = assetPriceTxt(a);
          var c1 = num(a.change_1d), c5 = num(a.change_5d), c20 = num(a.change_20d);
          var x5 = c5 === null ? '—' : signed(c5, 2) + '%';
          var x20 = c20 === null ? '—' : signed(c20, 2) + '%';
          var upd = a.updated_at ? 'updated ' + a.updated_at : '';
          return '<div class="gcard" title="' + esc(a.symbol + (upd ? ' · ' + upd : '')) + '">' +
            '<div class="gc-top"><span class="gc-k">' + esc(a.name) + '</span>' +
            '<span class="gc-c ' + (c1 === null ? 'na' : dirCls(c1)) + '">' + assetChgTxt(a, 'change_1d') + '</span></div>' +
            '<div class="gc-v' + (naIf(pTxt) ? ' na' : '') + '">' + pTxt + '</div>' +
            '<div class="gc-x">5D ' + x5 + ' · 20D ' + x20 + '</div>' +
            '</div>';
        }).join('') + '</div></div>';
    }).join('');
  }

  /* ---------------- 12. Review ---------------- */
  function reviewTile(label, v, status, unresolved) {
    var st = status || 'unavailable';
    var cls = st === 'complete' ? 'ok' : (st === 'partial' ? 'partial' : 'unavailable');
    var val = num(v);
    return '<div class="rcard">' +
      '<div class="rv' + (val === null ? ' na' : '') + '">' + (val === null ? INSUFF : fmt(val, 0)) + '</div>' +
      '<div class="rk">' + label + '</div>' +
      '<span class="rst ' + cls + '">' + st + '</span>' +
      (unresolved ? '<div class="rk" style="color:var(--warn)">' + unresolved + ' 条未计入</div>' : '') +
      '</div>';
  }
  function renderReview() {
    var r = REVIEW || {};
    $('#revSubHome').textContent = '近 ' + (r.window_days || 30) + ' 天 · as of ' + (r.as_of_us || NA);
    // Core 胜率：仅当样本（core_closed_count）≥ 10 时显示真实值；样本不足时显示「—」（不改数值逻辑）。
    var coreWinRate = (r.core_closed_win_rate !== null && (r.core_closed_count || 0) >= 10)
      ? r.core_closed_win_rate : null;
    var rtEl = $('#reviewTiles');
    if (rtEl) rtEl.innerHTML =
      reviewTile('Core Closed', r.core_closed_count, r.core_closed_count_status, r.core_closed_unresolved) +
      reviewTile('Core Open', r.core_open_count, r.core_open_count_status, r.core_open_unresolved) +
      reviewTile('Actual Active', r.actual_active_count, r.actual_active_count_status, r.actual_active_unresolved) +
      reviewTile('Stop Loss 触发', r.stop_loss_hit_count, 'complete', 0) +
      reviewTile('Core 胜率', coreWinRate, coreWinRate === null ? 'unavailable' : 'complete', 0);

    var notes = [];
    (r.notes || []).forEach(function (n) { if (notes.indexOf(n) < 0) notes.push(n); });
    (META.notes || []).forEach(function (n) { if (notes.indexOf(n) < 0) notes.push(n); });
    var miss = [];
    (r.missing_fields || []).forEach(function (n) { if (miss.indexOf(n) < 0) miss.push(n); });
    (META.missing_fields || []).forEach(function (n) { if (miss.indexOf(n) < 0) miss.push(n); });

    var html = notes.map(function (n) { return '<div class="note">' + esc(n) + '</div>'; }).join('');
    if (miss.length) {
      html += '<div class="note warn"><b>标记为 partial / unavailable 的字段：</b>' + miss.map(esc).join('；') +
        '。partial 表示统计不完整，不等同于完整口径。</div>';
    }
    html += '<div class="note">统计口径与 review.py 保持一致（近 ' + (r.window_days || 30) +
      ' 天，Closed 需命中 CLOSED_STOCK_STATUSES 且能取到 PnL）。价格来源：' + esc(r.price_source || NA) + '</div>';
    var rnEl = $('#reviewNotes');
    if (rnEl) rnEl.innerHTML = html;
  }


  /* ---------------- Options ---------------- */
  var STRAT_TXT = {
    'CALL_DEBIT_SPREAD': 'CALL Debit Spread',
    'LONG_CALL': 'LONG CALL',
    'SHORT_PUT': 'SHORT PUT'
  };
  function dirTxt(d) {
    if (!d) return NA;
    return String(d).charAt(0).toUpperCase() + String(d).slice(1).toLowerCase();
  }
  function optCard(o) {
    var strat = STRAT_TXT[o.strategy] || o.strategy || NA;
    var longK = num(o.long_strike), shortK = num(o.short_strike), k = num(o.strike);
    var strikeTxt = (longK !== null && shortK !== null && longK !== shortK)
      ? fmt(longK, 0) + ' / ' + fmt(shortK, 0)
      : nv(k, 0);

    var trueOi = o.wall_is_true_oi === true;
    var wallBadge = trueOi
      ? '<span class="wb true">真实 OI Wall</span>'
      : ((o.call_wall_unavailable || o.put_wall_unavailable)
          ? '<span class="wb false">N/A · 期权链无有效 OI</span>'
          : '<span class="wb false">Proxy / Invalid Wall</span>');

    return '<div class="opt">' +
      '<div class="opt-h"><span class="opt-type">' + esc((o.ticker || NA) + ' · ' + strat) + '</span>' +
      '<span class="opt-dir ' + (String(o.direction || '').toLowerCase() === 'bullish' ? '' : 'neutral') + '">' +
      dirTxt(o.direction) + '</span></div>' +
      '<div class="opt-m">' +
      cell('Strike', strikeTxt) +
      cell('Expiry', o.expiry || NA) +
      cell('DTE', nv(o.dte, 0)) +
      cell('Premium', usdTxt(o.premium)) +
      cell('Delta', nv(o.delta, 3)) +
      cell('IV', pctTxt(o.iv, 1)) +
      cell('Break Even', usdTxt(o.break_even)) +
      cell('Max Loss', usdTxt(o.max_loss), 'down') +
      cell('Max Profit', usdTxt(o.max_profit), 'up') +
      '</div>' +
      '<div class="opt-wall">' +
      '<div class="wl">' + wallBadge +
      '<span class="wnote">wall_source: <b>' + esc(o.wall_source || NA) + '</b></span></div>' +
      '<div class="wl"><span class="wnote">Call Wall <b>' + wallVal(o.call_wall, o.call_wall_unavailable) + '</b> · Put Wall <b>' + wallVal(o.put_wall, o.put_wall_unavailable) + '</b>' +
      ' · OI <b>' + wallVal(o.call_wall_oi, o.call_wall_unavailable, 0) + ' / ' + wallVal(o.put_wall_oi, o.put_wall_unavailable, 0) + '</b></span></div>' +
      (o.wall_note ? '<div class="wnote">' + esc(o.wall_note) + '</div>' : '') +
      '</div>' +
      '<div class="opt-wall">' +
      '<div class="wl"><span class="wnote">Status <b>' + esc(o.status || NA) + '</b> · Qty <b>' + nv(o.quantity, 0) +
      '</b> · 标的价 <b>' + usdTxt(o.underlying_price) + '</b> · Entry <b>' + esc(o.entry_date || NA) + '</b></span></div>' +
      (o.iv_regime ? '<div class="wnote">IV 分位：<b>' + esc(o.iv_regime) + '</b></div>' : '') +
      (o.reason ? '<div class="wnote">' + esc(o.reason) + '</div>' : '') +
      '</div></div>';
  }
  function renderOptions(list, el, isHome) {
    if (!el) return;
    if (!list || !list.length) {
      el.innerHTML = '<div class="chart-na">' +
        (isHome ? 'option_strategies.csv 中暂无期权策略记录' : '该标的当前无 option_strategies.csv 记录') + '</div>';
      return;
    }
    el.innerHTML = list.map(optCard).join('');
    if (isHome) {
      $('#optSubHome').textContent = '来自 option_strategies.csv · ' + list.length + ' 条';
    }
  }

  /* ---------------- History ---------------- */
  function renderHistory() {
    var el = $('#histList');
    if (!el) return;
    if (!HISTORY.length) {
      el.innerHTML = '<div class="chart-na">history 为空：现有 CSV 不足以生成历史序列（不伪造）</div>';
      return;
    }
    var rows = HISTORY.slice().sort(function (a, b) { return String(a.date) < String(b.date) ? 1 : -1; });
    var show = rows.slice(0, 12);
    var maxC = 1;
    rows.forEach(function (h) { maxC = Math.max(maxC, num(h.core_count) || 0); });

    var html = '<div class="hist"><div class="hrow head"><span class="hd">Date</span>' +
      '<span class="hn">Core</span><span class="hn">Obs</span></div>' +
      show.map(function (h) {
        var c = num(h.core_count), o = num(h.observation_count);
        var w = (c === null ? 0 : Math.max(2, c / maxC * 100));
        return '<div class="hrow"><span class="hd">' + esc(h.date) + '</span>' +
          '<span class="hn' + (c === null ? ' na' : '') + '">' + nv(c, 0) + '</span>' +
          '<span class="hn' + (o === null ? ' na' : '') + '">' + nv(o, 0) + '</span>' +
          '<span class="hbar"><i style="width:' + w.toFixed(1) + '%"></i></span></div>';
      }).join('') + '</div>';
    html += '<div class="wnote" style="margin-top:7px">共 ' + rows.length + ' 条 · 显示最近 ' + show.length +
      ' 条 · 口径：当日仍在跟踪的去重推荐事件数（Ticker + Rec_Date），非当日新增数。</div>';
    el.innerHTML = html;
    $('#histSub').textContent = 'review_history.csv · ' + rows.length + ' 个交易日快照';
  }

  /* =========================================================
     详情页
     ========================================================= */
  var RANGES = [{ k: '1M', n: 21 }, { k: '3M', n: 63 }, { k: '6M', n: 126 }, { k: '1Y', n: 252 }];
  function slice(a, n) { return a.slice(Math.max(0, a.length - n)); }
  function mx(k, v, cls) { return cell(k, v, cls); }

  function indTile(id, title, value, status, statusCls, hasSeries) {
    return '<div class="ind"><div class="ind-h">' +
      '<span class="ind-t">' + title + '</span>' +
      '<span class="ind-r"><span class="ind-v' + (naIf(value) ? ' na' : '') + '">' + value + '</span>' +
      '<span class="ind-s ' + (statusCls || '') + '">' + status + '</span></span></div>' +
      (hasSeries ? '<canvas id="' + id + '" style="height:62px"></canvas>' : '') +
      '</div>';
  }

  function openDetail(tk) {
    var s = null, i;
    for (i = 0; i < STOCKS.length; i++) if (STOCKS[i].t === tk) s = STOCKS[i];
    if (!s) return;
    cur = s;
    var m = s.m;

    /* 头部 */
    $('#dTicker').textContent = s.t;
    $('#dName').textContent = s.n;
    $('#dPrice').textContent = nv(s.px, 2);
    var ce = $('#dChange');
    ce.textContent = s.pct === null ? NA : signed(s.pct) + '%';
    ce.className = 'db-ch ' + (s.pct === null ? 'na' : dirCls(s.pct));
    $('#dRing').innerHTML = ring(s.s.final, 44, 'Final');
    $('#dBadges').innerHTML =
      '<span class="qb">Quant ' + nv(s.s.quant, 1) + '</span>' +
      '<span class="qb">AI ' + nv(s.s.ai, 1) + '</span>' +
      '<span class="qb g">' + esc(s.bucketLabel) + '</span>' +
      '<span class="qb ' + (s.status === 'pending' ? 'dim' : 'ok') + '">' + esc(s.status || NA) + '</span>' +
      '<span class="qb g">' + esc(s.regime || NA) + '</span>';

    /* K 线区：无 ohlcv 一律不画假图 */
    var hasBars = s.ohlcv.length > 1;
    $('#rangeChips').innerHTML = hasBars ? RANGES.map(function (r) {
      return '<button class="chip' + (r.n === curRange ? ' on' : '') + '" data-n="' + r.n + '">' + r.k + '</button>';
    }).join('') : '';
    $('#chartPriceWrap').innerHTML = hasBars
      ? '<canvas id="chartPrice" style="height:320px"></canvas>'
      : '<div class="chart-na">K线数据暂不可用<br><span style="font-size:11px">ohlcv_status = ' +
      esc(s.ohlcvStatus) + (s.techReason ? ' · ' + esc(s.techReason) : '') + '</span></div>';
    var volWrap = $('#chartVolWrap');
    if (volWrap) volWrap.classList.toggle('hidden', !hasBars);
    $('#legendPrice').innerHTML =
      '<span><i style="background:#f0a020"></i>MA20 ' + tnv(m.ma20, 2) + '</span>' +
      '<span><i style="background:#7b5cf0"></i>MA50 ' + tnv(m.ma50, 2) + '</span>' +
      (hasBars ? '<span><i style="background:#d6372c"></i>涨</span><span><i style="background:#0f9d58"></i>跌</span>' : '');

    /* 8. 指标矩阵（值全部来自 JSON，不自行计算） */
    function cmpStatus(a, b, upTxt, downTxt) {
      if (a === null || b === null) return { t: NET_DOWN ? TECH_NA : NA, c: '' };
      return a >= b ? { t: upTxt, c: 'up' } : { t: downTxt, c: 'down' };
    }
    var stMa20 = cmpStatus(s.px, m.ma20, '价格在上方', '价格在下方');
    var stMa50 = cmpStatus(s.px, m.ma50, '价格在上方', '价格在下方');
    var stMacd = cmpStatus(m.dif, m.dea, '金叉 · 多头', '死叉 · 空头');
    var stKdj = cmpStatus(m.k, m.d, 'K 在 D 上方', 'K 在 D 下方');
    var rsiSt = m.rsi === null ? { t: NA, c: '' } :
      (m.rsi >= 70 ? { t: '超买', c: 'up' } : (m.rsi <= 30 ? { t: '超卖', c: 'down' } : { t: '中性', c: '' }));

    $('#indGrid').innerHTML =
      indTile('cMa20', 'MA20', tnv(m.ma20, 2), stMa20.t, stMa20.c, false) +
      indTile('cMa50', 'MA50', tnv(m.ma50, 2), stMa50.t, stMa50.c, false) +
      indTile('cRsi', 'RSI (14)', nv(m.rsi, 1), rsiSt.t, rsiSt.c, false) +
      indTile('cMacd', 'MACD', tnv(m.dif, 2), stMacd.t, stMacd.c, false) +
      indTile('cKdj', 'KDJ', (m.k === null || m.d === null) ? tnv(null, 1) : (fmt(m.k, 1) + ' / ' + fmt(m.d, 1)),
        stKdj.t, stKdj.c, false) +
      indTile('cAtr', 'ATR (14)', tnv(m.atr, 2), m.atrPct === null ? (NET_DOWN ? TECH_NA : NA) : nv(m.atrPct, 2) + '% 波动', '', false);
    if (NET_DOWN) {
      $('#indGrid').innerHTML += '<div class="notice" style="grid-column:1 / -1;margin:0">' +
        '技术指标（MA20 / MA50 / KDJ / MACD / ATR）因行情网络不可用未写入 JSON，本页不做任何本地计算或补值。</div>';
    }

    /* 评分 */
    $('#scoreRing').innerHTML = ring(s.s.final, 74, 'Final');
    $('#scoreSub').textContent = 'Final / Quant / AI 满分 100 · F ' + MAX_F + ' / T ' + MAX_T + ' / R ' + MAX_R;
    $('#scoreBars').innerHTML =
      scoreRow('Final Score', s.s.final, 100) +
      scoreRow('Quant Score', s.s.quant, 100) +
      scoreRow('AI Score', s.s.ai, 100) +
      scoreRow('Fundamental', s.s.fund, MAX_F) +
      scoreRow('Technical', s.s.tech, MAX_T) +
      scoreRow('Risk', s.s.risk, MAX_R);

    /* 9. 基本面矩阵（全部来自 pending CSV） */
    $('#fundSub').textContent = 'Mkt Cap ' + capTxt(s.f.mcap) + ' · ' + s.n;
    $('#fundMatrix').innerHTML =
      mx('PE TTM', nv(s.f.peTTM, 2)) +
      mx('PE Forward', nv(s.f.peFwd, 2)) +
      mx('PB', nv(s.f.pb, 2)) +
      mx('EPS', nv(s.f.eps, 2)) +
      mx('Revenue Growth', pctTxt(s.f.revGrowth), pctCls(num(s.f.revGrowth) || 0)) +
      mx('Earnings Growth', pctTxt(s.f.earnGrowth), pctCls(num(s.f.earnGrowth) || 0)) +
      mx('ROE', pctTxt(s.f.roe)) +
      mx('Profit Margin', pctTxt(s.f.margin)) +
      mx('Market Cap', capTxt(s.f.mcap)) +
      mx('Status', esc(s.status || NA)) +
      mx('Market Regime', esc(s.regime || NA)) +
      mx('VIX', nv(s.vix, 2)) +
      mx('RSI', nv(m.rsi, 1)) +
      mx('ATR %', nv(m.atrPct, 2)) +
      mx('MA20', tnv(m.ma20, 2)) +
      mx('MA50', tnv(m.ma50, 2)) +
      mx('技术确认', (s.confCount === '' || s.confCount === null) ? NA : String(s.confCount)) +
      mx('Event Score', nv(s.eventScore, 1)) +
      mx('Bias', nv(s.bias, 2)) +
      mx('20D 成交额', s.adv === null ? NA : capTxt(s.adv)) +
      mx('Sector RS 20D', nv(s.rs, 2)) +
      mx('Scan Date', esc(s.scanDate || NA));

    /* 10. AI：只渲染 Scan 已落盘的六段文本；未落盘一律 pending，前端不调用 GPT、不生成替代文案 */
    $('#aiScoreTxt').textContent = s.s.aiDisplay != null ? s.s.aiDisplay : nv(s.s.ai, 1);

    var ai = s.ai || {};
    var aiAny = !!(ai.chain || ai.news || ai.conclusion || ai.catalysts || ai.risks || ai.invalidation);
    var pendList = (META.ai_fields_pending || []).slice();

    function aiPara(v) {
      return v ? esc(v) : '<span class="na">' + AI_EMPTY + '</span>';
    }
    function aiList(v) {
      if (!v) return '<li class="na">' + AI_EMPTY + '</li>';
      var parts = v.split(/；|;|\|/).map(function (x) { return x.trim(); }).filter(Boolean);
      if (!parts.length) parts = [v];
      return parts.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('');
    }

    if (!aiAny) {
      $('#aiPendingNotice').innerHTML = '<div class="notice"><b>' + AI_PENDING + '</b> · ' +
        '本页不调用 GPT，也不生成任何替代文案；AI 六段文本在 Scan 落盘后会自动显示。' +
        (pendList.length ? '待补字段：' + pendList.map(esc).join('、') + '。' : '') + '</div>';
      ['#aiChain', '#aiNews', '#aiConclusion', '#aiInvalid'].forEach(function (id) {
        var e = $(id); if (e) e.innerHTML = '<span class="na">' + AI_PENDING + '</span>';
      });
      $('#aiCatalysts').innerHTML = '<li class="na">' + AI_PENDING + '</li>';
      $('#aiRisks').innerHTML = '<li class="na">' + AI_PENDING + '</li>';
      if ($('#aiGrid')) $('#aiGrid').style.display = '';
      if ($('#aiObsSummary')) $('#aiObsSummary').style.display = 'none';
    } else if (s.bucket === 'obs') {
      /* Observation 观察池：极简模式——隐藏六段网格，只保留一句话总结
         （优先取盘前结论，其次产业链逻辑），不渲染其余字段 */
      var oneLiner = ai.conclusion || ai.chain || ai.news || '';
      $('#aiPendingNotice').innerHTML = '<div class="notice ok"><b>AI 分析已就绪</b> · ' +
        '观察池极简模式 · 来源：Scan ' + esc(META.ai_generated_at || s.scanDate || NA) +
        ' 已落盘文本 · 本页 0 次 GPT 调用</div>';
      $('#aiGrid').style.display = 'none';
      $('#aiObsSummary').style.display = '';
      $('#aiObsSummary').innerHTML = oneLiner
        ? esc(oneLiner)
        : '<span class="na">' + AI_EMPTY + '</span>';
    } else {
      /* Core：完整渲染六段 */
      if ($('#aiObsSummary')) $('#aiObsSummary').style.display = 'none';
      $('#aiGrid').style.display = '';
      $('#aiPendingNotice').innerHTML = '<div class="notice ok"><b>AI 分析已就绪</b> · ' +
        '来源：Scan ' + esc(META.ai_generated_at || s.scanDate || NA) + ' 已落盘的六段文本 · 本页 0 次 GPT 调用</div>';
      $('#aiChain').innerHTML = aiPara(ai.chain);
      $('#aiNews').innerHTML = aiPara(ai.news);
      $('#aiConclusion').innerHTML = aiPara(ai.conclusion);
      $('#aiCatalysts').innerHTML = aiList(ai.catalysts);
      $('#aiRisks').innerHTML = aiList(ai.risks);
      $('#aiInvalid').innerHTML = aiPara(ai.invalidation);
    }

    /* 11. Options（该标的自己的策略） */
    var mine = OPT_BY_TK[s.t] || [];
    $('#optSub').textContent = mine.length ? mine.length + ' 条 · option_strategies.csv' : '无记录';
    renderOptions(mine, $('#optList'), false);

    /* 12. Review（真实字段） */
    $('#revSub').textContent = s.bucketLabel + ' · ' + (s.status || NA);
    var stopPct = (s.stop !== null && s.px) ? (s.stop / s.px - 1) * 100 : null;
    /* 个股详情也显示止盈价（与持仓卡片同一套口径与文案）：
       入场价用 s.recPrice（正式买入价），现价 s.px，止损 s.stop。 */
    var dTake = takeProfitInfo(numLoose(s.stop), num(s.recPrice), num(s.px));
    $('#posMatrix').innerHTML =
      mx('Bucket', esc(s.bucketLabel)) +
      mx('Status', esc(s.status || NA)) +
      /* 买入价 = 正式买入价（推荐日真实 Open）；缺失时 nv() 返回 —，不会 NaN/undefined */
      mx('买入价', nv(s.recPrice, 2)) +
      mx('Price', nv(s.px, 2)) +
      mx('Prev Close', nv(s.prevClose, 2)) +
      mx('Change 1D', s.pct === null ? NA : signed(s.pct) + '%', s.pct === null ? '' : dirCls(s.pct)) +
      mx('止损价', nv(s.stop, 2)) +
      mx('止盈价', esc(dTake.txt), dTake.cls) +
      mx('距止损', stopPct === null ? NA : fmt(stopPct, 1) + '%', 'down') +
      mx('止损方式', esc(s.stopMethod || NA)) +
      mx('RSI', nv(m.rsi, 1)) +
      mx('ATR %', nv(m.atrPct, 2)) +
      mx('Market Regime', esc(s.regime || NA)) +
      mx('VIX', nv(s.vix, 2)) +
      mx('Event Score', nv(s.eventScore, 1)) +
      mx('Bias', nv(s.bias, 2)) +
      mx('20D 成交额', s.adv === null ? NA : capTxt(s.adv)) +
      mx('Sector RS 20D', nv(s.rs, 2)) +
      mx('MA20', tnv(m.ma20, 2)) +
      mx('MA50', tnv(m.ma50, 2)) +
      mx('ATR (14)', tnv(m.atr, 2)) +
      mx('Scan Date', esc(s.scanDate || NA));

    var notes = (REVIEW.notes || []).slice(0, 2).map(function (n) {
      return '<div class="note">' + esc(n) + '</div>';
    }).join('');
    notes += '<div class="note">技术确认信号：<b>' + esc(s.conf || NA) + '</b>（' +
      ((s.confCount === '' || s.confCount === null) ? NA : String(s.confCount)) + '）</div>';
    $('#dReviewNotes').innerHTML = notes;

    $('#detail').classList.remove('hidden');
    document.body.style.overflow = 'hidden';
    $('#detail').scrollTop = 0;
    if (hasBars) window.requestAnimationFrame(function () { drawDetailCharts(); });
  }

  /* ---------------- 图表（真实 ohlcv 才画） ---------------- */
  var CLS_UP = '#d6372c', CLS_DOWN = '#0f9d58';
  function setup(cv) {
    var dpr = window.devicePixelRatio || 1;
    var w = cv.clientWidth || 300, h = cv.clientHeight || 120;
    cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
    var ctx = cv.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    ctx.font = '10px -apple-system,Segoe UI,Roboto,sans-serif';
    return { ctx: ctx, w: w, h: h };
  }
  var AXIS = '#8b93a3', GRID = '#eef0f4';
  function xOf(i, n, w, p) { return p.l + (i + 0.5) * (w - p.l - p.r) / n; }
  function drawFrame(ctx, w, h, p, vals, fmtFn) {
    var min = Math.min.apply(null, vals), max = Math.max.apply(null, vals);
    if (max - min < 1e-9) max = min + 1;
    var padv = (max - min) * 0.08;
    min -= padv; max += padv;
    var ph = h - p.t - p.b;
    var yOf = function (v) { return p.t + (max - v) / (max - min) * ph; };
    ctx.strokeStyle = GRID; ctx.lineWidth = 1;
    ctx.fillStyle = AXIS; ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
    var rows = h < 90 ? 2 : 3;
    for (var i = 0; i <= rows; i++) {
      var v = min + (max - min) * i / rows, y = Math.round(yOf(v)) + 0.5;
      ctx.beginPath(); ctx.moveTo(p.l, y); ctx.lineTo(w - p.r, y); ctx.stroke();
      ctx.fillText(fmtFn ? fmtFn(v) : fmt(v, 1), w - p.r + 5, y);
    }
    return { yOf: yOf };
  }
  function drawXLabels(ctx, w, h, p, n, dates) {
    if (!dates) return;
    var cnt = w < 360 ? 3 : 5;
    ctx.fillStyle = AXIS; ctx.textBaseline = 'bottom';
    for (var i = 0; i < cnt; i++) {
      var idx = Math.round((n - 1) * i / (cnt - 1));
      var x = xOf(idx, n, w, p), d = dates[idx];
      if (!d) continue;
      ctx.textAlign = i === 0 ? 'left' : (i === cnt - 1 ? 'right' : 'center');
      ctx.fillText(String(d).slice(5).replace('-', '/'), x, h - 2);
    }
  }

  function drawCandles(cv, bars, ma20, ma50, dates) {
    var s = setup(cv), ctx = s.ctx, w = s.w, h = s.h;
    var p = { l: 6, r: 54, t: 8, b: 16 };
    var n = bars.length, vals = [];
    bars.forEach(function (b) { vals.push(b.h, b.l); });
    (ma20 || []).forEach(function (v) { if (v != null) vals.push(v); });
    (ma50 || []).forEach(function (v) { if (v != null) vals.push(v); });
    var f = drawFrame(ctx, w, h, p, vals, function (v) { return fmt(v, 0); });
    var bw = Math.max(1.4, Math.min(9, (w - p.l - p.r) / n * 0.64));
    for (var i = 0; i < n; i++) {
      var b = bars[i], x = xOf(i, n, w, p), up = b.c >= b.o;
      ctx.strokeStyle = up ? CLS_UP : CLS_DOWN; ctx.fillStyle = up ? CLS_UP : CLS_DOWN; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(Math.round(x) + 0.5, f.yOf(b.h)); ctx.lineTo(Math.round(x) + 0.5, f.yOf(b.l)); ctx.stroke();
      var y1 = f.yOf(Math.max(b.o, b.c)), y2 = f.yOf(Math.min(b.o, b.c));
      ctx.fillRect(x - bw / 2, y1, bw, Math.max(1, y2 - y1));
    }
    function mline(arr, color) {
      if (!arr) return;
      ctx.strokeStyle = color; ctx.lineWidth = 1.3; ctx.beginPath();
      var st = false;
      for (var i = 0; i < n; i++) {
        var v = arr[i]; if (v == null) continue;
        var x = xOf(i, n, w, p), y = f.yOf(v);
        if (!st) { ctx.moveTo(x, y); st = true; } else ctx.lineTo(x, y);
      }
      ctx.stroke();
    }
    mline(ma50, '#7b5cf0');
    mline(ma20, '#f0a020');
    var lastC = bars[n - 1].c, yl = f.yOf(lastC);
    ctx.fillStyle = lastC >= bars[n - 1].o ? CLS_UP : CLS_DOWN;
    ctx.fillRect(w - p.r + 3, yl - 7, p.r - 6, 14);
    ctx.fillStyle = '#fff'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(fmt(lastC, 2), w - p.r + 3 + (p.r - 6) / 2, yl);
    drawXLabels(ctx, w, h, p, n, dates);
  }

  function drawVolume(cv, bars, dates) {
    var s = setup(cv), ctx = s.ctx, w = s.w, h = s.h;
    var p = { l: 6, r: 54, t: 6, b: 14 };
    var n = bars.length, max = 0;
    bars.forEach(function (b) { max = Math.max(max, b.v); });
    if (max <= 0) max = 1;
    var ph = h - p.t - p.b, bw = Math.max(1.4, Math.min(9, (w - p.l - p.r) / n * 0.64));
    for (var i = 0; i < n; i++) {
      var b = bars[i], x = xOf(i, n, w, p), bh = b.v / max * ph;
      ctx.fillStyle = b.c >= b.o ? 'rgba(214,55,44,.55)' : 'rgba(15,157,88,.55)';
      ctx.fillRect(x - bw / 2, p.t + ph - bh, bw, bh);
    }
    ctx.strokeStyle = GRID; ctx.beginPath();
    ctx.moveTo(p.l, h - p.b + 0.5); ctx.lineTo(w - p.r, h - p.b + 0.5); ctx.stroke();
    ctx.fillStyle = AXIS; ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
    ctx.fillText('Vol ' + (max / 1e6).toFixed(1) + 'M', w - p.r + 5, p.t + 6);
    drawXLabels(ctx, w, h, p, n, dates);
  }

  function drawSpark(cv, closes) {
    var s = setup(cv), ctx = s.ctx, w = s.w, h = s.h;
    var n = Math.min(closes.length, 90);
    var arr = closes.slice(closes.length - n);
    var min = Math.min.apply(null, arr), max = Math.max.apply(null, arr);
    if (max - min < 1e-9) max = min + 1;
    var y = function (v) { return 3 + (max - v) / (max - min) * (h - 6); };
    var up = arr[arr.length - 1] >= arr[0];
    ctx.beginPath();
    for (var i = 0; i < n; i++) {
      var x = i / (n - 1) * w, yy = y(arr[i]);
      if (i === 0) ctx.moveTo(x, yy); else ctx.lineTo(x, yy);
    }
    ctx.lineTo(w, h); ctx.lineTo(0, h); ctx.closePath();
    ctx.fillStyle = up ? 'rgba(214,55,44,.10)' : 'rgba(15,157,88,.10)'; ctx.fill();
    ctx.beginPath();
    for (var j = 0; j < n; j++) {
      var x2 = j / (n - 1) * w, y2 = y(arr[j]);
      if (j === 0) ctx.moveTo(x2, y2); else ctx.lineTo(x2, y2);
    }
    ctx.strokeStyle = up ? CLS_UP : CLS_DOWN; ctx.lineWidth = 1.3; ctx.stroke();
  }

  function drawDetailCharts() {
    if (!cur || !cur.ohlcv.length) return;
    var n = Math.min(curRange, cur.ohlcv.length);
    var bars = slice(cur.ohlcv, n);
    var dates = bars.map(function (b) { return b.d; });
    var cvP = $('#chartPrice'), cvV = $('#chartVol');
    if (cvP) drawCandles(cvP, bars, null, null, dates);   /* MA 线仅在 JSON 提供序列时叠加 */
    if (cvV) drawVolume(cvV, bars, dates);
  }

  function closeDetail() {
    $('#detail').classList.add('hidden');
    document.body.style.overflow = '';
    cur = null;
  }

  function drawAllSparks() {
    [].forEach.call(document.querySelectorAll('[data-spark]'), function (cv) {
      var tk = cv.getAttribute('data-spark'), s = null;
      for (var i = 0; i < STOCKS.length; i++) if (STOCKS[i].t === tk) s = STOCKS[i];
      if (!s || s.ohlcv.length < 2) return;
      drawSpark(cv, s.ohlcv.map(function (b) { return b.c; }));
    });
  }

  /* ---------------- 事件 ---------------- */
  document.addEventListener('click', function (e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var card = t.closest('.poscard');
    if (card) { openDetail(card.getAttribute('data-tk')); return; }
    if (t.closest('#btnBack')) { closeDetail(); return; }
    var chip = t.closest('.chip');
    if (chip) {
      curRange = parseInt(chip.getAttribute('data-n'), 10);
      [].forEach.call(document.querySelectorAll('.chip'), function (c) { c.classList.remove('on'); });
      chip.classList.add('on');
      drawDetailCharts();
    }
  });
  var rt;
  window.addEventListener('resize', function () {
    clearTimeout(rt);
    rt = setTimeout(function () { drawDetailCharts(); drawAllSparks(); }, 120);
  });

  /* ---------------- 启动 ---------------- */
  boot();
})();
