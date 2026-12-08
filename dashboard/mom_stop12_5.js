(function(){
'use strict';
function txt(id,v){var e=document.getElementById(id); if(e) e.textContent=(v===null||v===undefined||v==='')?'-':v;}
function money(v){return (v===null||v===undefined||!isFinite(v))?'-':'$'+Number(v).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});}
function pct(v){return (v===null||v===undefined||!isFinite(v))?'-':(Number(v)*100).toFixed(2)+'%';}
fetch('./dashboard/data/mom_stop12_5.json?t='+Date.now(),{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error('HTTP '+r.status);return r.text();}).then(function(t){return JSON.parse(t.replace(/\bNaN\b/g,'null'));}).then(function(d){
 var s=d.strategy||{},p=d.portfolio||{},rt=d.runtime||{};
 txt('momStrategyName',s.name||'MOM_STOP12.5'); txt('momStrategyStatus',s.status); txt('momStrategyEffective',s.effective_date);
 txt('momStrategyReturn',pct(s.backtest_return)); txt('momStrategyMaxDD',pct(s.backtest_max_drawdown)); txt('momStrategyTarget',pct(s.max_drawdown_target));
 txt('momLastSignal',s.last_signal_at); txt('momEquity',money(p.equity)); txt('momCash',money(p.cash)); txt('momPositions',p.positions_count); txt('momRealized',money(p.realized_pnl));
 txt('momReturn',(p.return_pct===undefined||p.return_pct===null)?'-':Number(p.return_pct).toFixed(2)+'%'); txt('momLastTrade',p.last_trade_date); txt('momLastUpdate',p.last_update);
 var age=rt.generated_at?(Date.now()-Date.parse(rt.generated_at))/3600000:999; txt('momRuntime',rt.generated_at); var warn=document.getElementById('momStaleWarn'); if(warn){warn.style.display=(age>48)?'block':'none';}
 var pending=(p.pending_orders||[]).filter(function(o){return o.status==='PENDING_NEXT_OPEN';}).length; txt('momPending',pending);
 var ex=document.getElementById('momStrategyStatus'); if(ex) ex.textContent=(s.status||'')+(d.regime?' · '+d.regime:'')+(d.stock_weight_pct!==undefined?' · Stocks '+d.stock_weight_pct+'% / ETF '+d.etf_weight_pct+'% / Cash '+d.cash_weight_pct+'%':'');
}).catch(function(e){var w=document.getElementById('momStaleWarn'); if(w){w.textContent='STALE_DATA: mom_stop12_5.json unavailable'; w.style.display='block';} console.error('[MOM]',e);});
})();
