/* Lightweight Charts v5 Bridge (Apache 2.0 — Powered by TradingView Lightweight Charts)
 * Provides responsive, zoom/pan/crosshair interactive financial charts across:
 *   - index.html (Tab 2 20-Strategy Race, Tab 3 Kritzman AR & Fed Net Liquidity)
 *   - strategy_lab.html (20-Strategy Shadow Race multi-line comparison)
 *   - performance.html (Underwater Drawdown comparison)
 * Zero external network calls: uses locally vendored dashboard/vendor/lightweight-charts.standalone.production.js.
 */
(function () {
  'use strict';

  function hasLW() {
    return typeof window !== 'undefined' &&
      window.LightweightCharts &&
      typeof window.LightweightCharts.createChart === 'function' &&
      window.LightweightCharts.LineSeries;
  }

  function _dedupeSort(pts) {
    var byTime = {};
    (pts || []).forEach(function (p) {
      if (!p || !p.time) return;
      var v = Number(p.value);
      if (!isFinite(v)) return;
      byTime[String(p.time).slice(0, 10)] = v;
    });
    return Object.keys(byTime).sort().map(function (t) {
      return { time: t, value: byTime[t] };
    });
  }

  function _destroyOld(container) {
    if (!container) return;
    if (container._lwCleanup) {
      try { container._lwCleanup(); } catch (e) {}
      container._lwCleanup = null;
    }
  }

  var _activeCharts = [];

  function _isDark() {
    return typeof document !== 'undefined' && document.documentElement.classList.contains('dark-theme');
  }

  function _themeColors(dark) {
    return dark
      ? { bg: '#111827', text: '#cbd5e1', vGrid: '#1f2937', hGrid: '#1e293b', border: '#334155' }
      : { bg: '#ffffff', text: '#475569', vGrid: '#f1f5f9', hGrid: '#eef2f6', border: '#e2e8f0' };
  }

  function _baseChartOptions(width, height) {
    var tc = _themeColors(_isDark());
    return {
      width: Math.max(260, Math.floor(width || 600)),
      height: height || 300,
      layout: {
        background: { type: 'solid', color: tc.bg },
        textColor: tc.text,
        fontFamily: '-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"PingFang SC","Microsoft YaHei",sans-serif',
        fontSize: 11,
        attributionLogo: true,
      },
      grid: {
        vertLines: { color: tc.vGrid },
        horzLines: { color: tc.hGrid },
      },
      rightPriceScale: {
        borderColor: tc.border,
        scaleMargins: { top: 0.1, bottom: 0.1 },
      },
      timeScale: {
        borderColor: tc.border,
        timeVisible: false,
        rightOffset: 3,
      },
      crosshair: {
        mode: 0,
        vertLine: { color: '#94a3b8', width: 1, style: 2, labelBackgroundColor: '#0f172a' },
        horzLine: { color: '#94a3b8', width: 1, style: 2, labelBackgroundColor: '#0f172a' },
      },
      handleScroll: { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
      handleScale: { axisPressedMouseMove: true, mouseWheel: true, pinch: true },
    };
  }

  function _attachResize(container, chart) {
    var ro = null;
    var onWin = null;
    var hadVisibleWidth = (container.clientWidth || 0) > 120;
    if (typeof ResizeObserver === 'function') {
      ro = new ResizeObserver(function (entries) {
        for (var i = 0; i < entries.length; i++) {
          var w = entries[i].contentRect.width;
          if (w > 120) {
            chart.applyOptions({ width: Math.floor(w) });
            if (!hadVisibleWidth) {
              hadVisibleWidth = true;
              try { chart.timeScale().fitContent(); } catch (e) {}
            }
          }
        }
      });
      ro.observe(container);
    } else {
      onWin = function () {
        if (container.clientWidth > 120) chart.applyOptions({ width: Math.floor(container.clientWidth) });
      };
      window.addEventListener('resize', onWin);
    }
    _activeCharts.push(chart);
    return function () {
      _activeCharts = _activeCharts.filter(function (c) { return c !== chart; });
      if (ro) try { ro.disconnect(); } catch (e) {}
      if (onWin) window.removeEventListener('resize', onWin);
      try { chart.remove(); } catch (e) {}
    };
  }

  if (typeof window !== 'undefined') {
    window.addEventListener('terminal-theme-changed', function (ev) {
      var dark = ev && ev.detail ? Boolean(ev.detail.dark) : _isDark();
      var tc = _themeColors(dark);
      _activeCharts.forEach(function (ch) {
        try {
          ch.applyOptions({
            layout: { background: { type: 'solid', color: tc.bg }, textColor: tc.text },
            grid: { vertLines: { color: tc.vGrid }, horzLines: { color: tc.hGrid } },
            rightPriceScale: { borderColor: tc.border },
            timeScale: { borderColor: tc.border },
          });
        } catch (e) {}
      });
    });
  }

  function _makeToolbar(container, chart, extraHint) {
    var bar = document.createElement('div');
    bar.style.cssText = 'display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-top:4px;font-size:10.5px;color:#64748b';
    bar.innerHTML = '<span>🖱️ 滚轮缩放 · 拖拽平移 · 悬停十字光标读数' + (extraHint ? (' · ' + extraHint) : '') + '</span>'
      + '<span style="display:inline-flex;align-items:center;gap:8px">'
      + '<button type="button" class="lw-reset-btn" style="border:1px solid #cbd5e1;background:#f8fafc;color:#334155;border-radius:6px;padding:1px 7px;font-size:10.5px;cursor:pointer">重置缩放</button>'
      + '<a href="https://www.tradingview.com/" target="_blank" rel="noopener noreferrer" style="color:#94a3b8;text-decoration:none">Charts by TradingView</a>'
      + '</span>';
    container.appendChild(bar);
    var btn = bar.querySelector('.lw-reset-btn');
    if (btn) btn.onclick = function () { chart.timeScale().fitContent(); };
  }

  function renderMultiLine(container, opts) {
    if (!hasLW() || !container) return false;
    opts = opts || {};
    var seriesList = opts.series || [];
    if (!seriesList.length) return false;
    var mode = opts.mode || 'pct';
    var height = opts.height || 310;
    var valueFmt = opts.valueFormatter || function (v) {
      return mode === 'pct' ? ((v >= 0 ? '+' : '') + Number(v).toFixed(2) + '%') : ('$' + Math.round(Number(v)).toLocaleString());
    };

    _destroyOld(container);
    container.innerHTML = '';
    container.style.position = 'relative';

    var host = document.createElement('div');
    host.style.cssText = 'width:100%;height:' + height + 'px;position:relative;';
    container.appendChild(host);

    var tip = document.createElement('div');
    tip.style.cssText = 'position:absolute;top:8px;left:10px;z-index:8;pointer-events:none;display:none;background:rgba(15,23,42,.92);color:#fff;border-radius:8px;padding:7px 10px;font-size:11.5px;line-height:1.45;min-width:170px;max-width:260px;box-shadow:0 6px 18px rgba(15,23,42,.22);font-variant-numeric:tabular-nums';
    host.appendChild(tip);

    var LW = window.LightweightCharts;
    var chart = LW.createChart(host, _baseChartOptions(container.clientWidth || 720, height));
    chart.applyOptions({
      localization: { priceFormatter: valueFmt },
    });

    var handles = [];
    seriesList.forEach(function (s) {
      var data = _dedupeSort(s.data);
      if (data.length < 2) return;
      var lineStyle = s.dashed ? LW.LineStyle.Dashed : LW.LineStyle.Solid;
      var ser = chart.addSeries(LW.LineSeries, {
        color: s.color || '#2563eb',
        lineWidth: Math.max(1, Math.min(4, Math.round(s.width || 2))),
        lineStyle: lineStyle,
        priceLineVisible: false,
        lastValueVisible: Boolean(s.showLastValue),
        crosshairMarkerRadius: 3.5,
      });
      ser.setData(data);
      handles.push({ meta: s, series: ser });
    });

    if (opts.baseline !== undefined && opts.baseline !== null && handles.length) {
      handles[0].series.createPriceLine({
        price: Number(opts.baseline),
        color: '#94a3b8',
        lineWidth: 1,
        lineStyle: LW.LineStyle.Dashed,
        axisLabelVisible: false,
        title: opts.baselineTitle || '',
      });
    }

    chart.subscribeCrosshairMove(function (param) {
      if (!param || !param.time || !param.point || param.point.x < 0 || param.point.y < 0) {
        tip.style.display = 'none';
        return;
      }
      var rows = [];
      handles.forEach(function (h) {
        var pt = param.seriesData.get(h.series);
        if (pt && pt.value !== undefined && isFinite(pt.value)) {
          rows.push({ label: h.meta.label || h.meta.id, color: h.meta.color || '#2563eb', val: Number(pt.value) });
        }
      });
      if (!rows.length) {
        tip.style.display = 'none';
        return;
      }
      rows.sort(function (a, b) { return b.val - a.val; });
      var tStr = typeof param.time === 'string' ? param.time : (param.time.year + '-' + String(param.time.month).padStart(2, '0') + '-' + String(param.time.day).padStart(2, '0'));
      tip.innerHTML = '<div style="font-weight:700;color:#cbd5e1;border-bottom:1px solid rgba(255,255,255,.15);padding-bottom:3px;margin-bottom:4px">' + tStr + '</div>'
        + rows.slice(0, 12).map(function (r) {
          return '<div style="display:flex;justify-content:space-between;gap:10px">'
            + '<span><span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:' + r.color + ';margin-right:5px"></span>' + r.label + '</span>'
            + '<span style="font-weight:700">' + valueFmt(r.val) + '</span></div>';
        }).join('');
      tip.style.display = 'block';
      var w = host.clientWidth || 600;
      tip.style.left = (param.point.x > w * 0.55 ? 10 : Math.max(10, Math.min(w - 230, param.point.x + 16))) + 'px';
    });

    chart.timeScale().fitContent();
    _makeToolbar(container, chart, opts.hint || '');
    container._lwCleanup = _attachResize(host, chart);
    return true;
  }

  function renderAreaSeries(container, opts) {
    if (!hasLW() || !container) return false;
    opts = opts || {};
    var data = _dedupeSort(opts.data);
    if (data.length < 2) return false;
    var height = opts.height || 165;
    var valueFmt = opts.valueFormatter || function (v) { return Number(v).toFixed(2); };

    _destroyOld(container);
    container.innerHTML = '';
    var host = document.createElement('div');
    host.style.cssText = 'width:100%;height:' + height + 'px;position:relative;';
    container.appendChild(host);

    var LW = window.LightweightCharts;
    var chart = LW.createChart(host, _baseChartOptions(container.clientWidth || 600, height));
    chart.applyOptions({ localization: { priceFormatter: valueFmt } });

    var ser = chart.addSeries(LW.AreaSeries, {
      lineColor: opts.lineColor || '#0284c7',
      topColor: opts.topColor || 'rgba(14,165,233,0.22)',
      bottomColor: opts.bottomColor || 'rgba(14,165,233,0.01)',
      lineWidth: 2,
      priceLineVisible: false,
      lastValueVisible: true,
    });
    ser.setData(data);

    (opts.priceLines || []).forEach(function (pl) {
      ser.createPriceLine({
        price: Number(pl.price),
        color: pl.color || '#dc2626',
        lineWidth: 1,
        lineStyle: LW.LineStyle.Dashed,
        axisLabelVisible: true,
        title: pl.title || '',
      });
    });

    chart.timeScale().fitContent();
    _makeToolbar(container, chart, opts.hint || '');
    container._lwCleanup = _attachResize(host, chart);
    return true;
  }

  window.LWBridge = {
    isReady: hasLW,
    renderMultiLine: renderMultiLine,
    renderAreaSeries: renderAreaSeries,
  };
})();
