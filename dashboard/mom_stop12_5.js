(function(){
'use strict';
function txt(id,v){var e=document.getElementById(id); if(e) e.textContent=(v===null||v===undefined||v==='')?'-':v;}
function esc(s){return String(s===null||s===undefined?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
function money(v){return (v===null||v===undefined||!isFinite(v))?'-':'$'+Number(v).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});}
function pct(v){return (v===null||v===undefined||!isFinite(v))?'-':(Number(v)*100).toFixed(2)+'%';}
function sideBadge(side){
  var s=String(side||'').toUpperCase();
  var bg=s==='BUY'?'#e5f7ed':(s==='SELL'?'#fee2e2':'#eef2f6');
  var fg=s==='BUY'?'#087443':(s==='SELL'?'#b91c1c':'#475569');
  return '<span style="display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;background:'+bg+';color:'+fg+'">'+esc(s||'-')+'</span>';
}
function tblShell(title,sub,headers,rowsHtml){
  return '<div style="border:1px solid var(--border,#e4e7ee);border-radius:10px;overflow:hidden;background:var(--surface,#fff)">'
    +'<div style="padding:9px 12px;border-bottom:1px solid var(--border,#eef1f6);display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">'
    +'<strong style="font-size:13px">'+esc(title)+'</strong>'
    +'<span style="font-size:12px;color:var(--text-2,#64748b)">'+esc(sub)+'</span></div>'
    +'<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px">'
    +'<thead><tr>'+headers.map(function(h){return '<th style="text-align:left;padding:7px 10px;border-bottom:1px solid var(--border,#eef1f6);color:var(--text-2,#64748b);font-weight:600;white-space:nowrap">'+esc(h)+'</th>';}).join('')+'</tr></thead>'
    +'<tbody>'+rowsHtml+'</tbody></table></div></div>';
}
fetch('./dashboard/data/mom_stop12_5.json?t='+Date.now(),{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error('HTTP '+r.status);return r.text();}).then(function(t){return JSON.parse(t.replace(/\bNaN\b/g,'null'));}).then(function(d){
  var s=d.strategy||{},p=d.portfolio||{},rt=d.runtime||{};
  var eq=Number(p.equity||50000);
  txt('momStrategyName',s.name||'X15_APEX'); txt('momStrategyStatus',s.status); txt('momStrategyEffective',s.effective_date);
  txt('momStrategyReturn',pct(s.backtest_return)); txt('momStrategyMaxDD',pct(s.backtest_max_drawdown)); txt('momStrategyTarget',pct(s.max_drawdown_target));
  txt('momLastSignal',s.last_signal_at); txt('momEquity',money(p.equity)); txt('momCash',money(p.cash)); txt('momPositions',p.positions_count); txt('momRealized',money(p.realized_pnl));
  txt('momReturn',(p.return_pct===undefined||p.return_pct===null)?'-':Number(p.return_pct).toFixed(2)+'%'); txt('momLastTrade',p.last_trade_date); txt('momLastUpdate',p.last_update);
  var age=rt.generated_at?(Date.now()-Date.parse(rt.generated_at))/3600000:999; txt('momRuntime',rt.generated_at); var warn=document.getElementById('momStaleWarn'); if(warn){warn.style.display=(age>48)?'block':'none';}
  var activePending=(p.pending_orders||[]).filter(function(o){return o.status==='PENDING_NEXT_OPEN';});
  txt('momPending',activePending.length);
  var ex=document.getElementById('momStrategyStatus'); if(ex) ex.textContent=(s.status||'')+(d.regime?' · '+d.regime:'')+(d.stock_weight_pct!==undefined?' · Stocks '+d.stock_weight_pct+'% / ETF '+d.etf_weight_pct+'% / Cash '+d.cash_weight_pct+'%':'');

  var ordEl=document.getElementById('momOrdersWrap');
  if(ordEl){
    if(activePending.length){
      var ordRows=activePending.map(function(o){
        var w=Number(o.target_weight||0), estAmt=isFinite(w)&&w>0?money(eq*w):'-';
        var refPx=o.reference_price!==null&&o.reference_price!==undefined&&isFinite(o.reference_price)?('$'+Number(o.reference_price).toFixed(2)):'-';
        return '<tr>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+sideBadge(o.side)+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9);font-weight:700">'+esc(o.ticker)+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+(w>0?(w*100).toFixed(1)+'%':'清仓')+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+estAmt+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+refPx+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+esc(o.signal_date||'-')+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9);font-weight:600">'+esc(o.eligible_execution_date||'-')+' 开盘</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9);color:var(--text-2,#64748b)">'+esc(o.reason||'-')+'</td>'
          +'</tr>';
      }).join('');
      ordEl.innerHTML=tblShell(
        '待成交买卖挂单 ('+activePending.length+')',
        '美股收盘后（美东 16:30 / 北京次日 05:30）按执行日官方开盘价自动模拟成交',
        ['方向','代码','目标仓位','预计金额','参考价','信号日','执行日','策略依据'],
        ordRows
      );
    } else {
      ordEl.innerHTML='<div style="font-size:12px;color:var(--text-2,#64748b);padding:6px 2px">当前无待成交挂单（月末收盘或触发止损/熊市清仓时自动生成）。</div>';
    }
  }

  var posEl=document.getElementById('momPositionsWrap');
  if(posEl){
    var openPos=(p.positions||[]).filter(function(x){return String(x.status||'OPEN').toUpperCase()==='OPEN';});
    if(openPos.length){
      var posRows=openPos.map(function(x){
        var upnl=Number(x.unrealized_pnl||0);
        var ucol=upnl>=0?'#087443':'#b91c1c';
        return '<tr>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9);font-weight:700">'+esc(x.ticker)+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+Number(x.shares||0).toFixed(2)+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+money(x.entry_price)+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+money(x.last_price)+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+money(x.market_value)+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+Number(x.weight_pct||0).toFixed(1)+'%</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9);color:'+ucol+';font-weight:600">'+(upnl>=0?'+':'')+money(upnl)+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+(Number(x.stop_price||0)>0?money(x.stop_price):'ETF免止损')+'</td>'
          +'</tr>';
      }).join('');
      posEl.innerHTML=tblShell(
        '当前持仓明细 ('+openPos.length+')',
        'US-50000-001 · '+esc(s.name||'X15_APEX'),
        ['代码','股数','均价','现价','市值','占比','浮盈亏','移动止损线'],
        posRows
      );
    } else {
      posEl.innerHTML='';
    }
  }

  var txnEl=document.getElementById('momTxnsWrap');
  if(txnEl){
    var txns=(p.transactions||[]).slice().reverse().slice(0,20);
    if(txns.length){
      var txnRows=txns.map(function(x){
        return '<tr>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+esc(x.execution_date||'-')+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+sideBadge(x.action)+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9);font-weight:700">'+esc(x.ticker)+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+Number(x.shares||0).toFixed(2)+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+money(x.price)+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9)">'+money(x.amount)+'</td>'
          +'<td style="padding:7px 10px;border-bottom:1px solid var(--border,#f1f5f9);color:var(--text-2,#64748b)">'+esc(x.reason||'-')+'</td>'
          +'</tr>';
      }).join('');
      txnEl.innerHTML=tblShell(
        '最近买卖成交记录 ('+txns.length+')',
        '仅展示 US-50000-001 实际已成交模拟单（下方旧 $50,000 板块为已停买存档）',
        ['成交日','方向','代码','股数','成交价','金额','原因'],
        txnRows
      );
    } else {
      txnEl.innerHTML='';
    }
  }
}).catch(function(e){var w=document.getElementById('momStaleWarn'); if(w){w.textContent='STALE_DATA: mom_stop12_5.json unavailable'; w.style.display='block';} console.error('[MOM]',e);});
})();
