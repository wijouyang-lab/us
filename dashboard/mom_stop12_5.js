(function(){
'use strict';
function txt(id,v){var e=document.getElementById(id); if(e) e.textContent=(v===null||v===undefined||v==='')?'-':v;}
function esc(s){return String(s===null||s===undefined?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
function money(v){return (v===null||v===undefined||!isFinite(v))?'-':'$'+Number(v).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});}
function pct(v){return (v===null||v===undefined||!isFinite(v))?'-':(Number(v)*100).toFixed(2)+'%';}
function sideBadge(side){
  var s=String(side||'').toUpperCase();
  var bg=s==='BUY'?'#fee2e2':(s==='SELL'?'#dcfce7':'#eef2f6');
  var fg=s==='BUY'?'#b91c1c':(s==='SELL'?'#166534':'#475569');
  return '<span style="display:inline-block;padding:3px 9px;border-radius:999px;font-size:11px;font-weight:700;background:'+bg+';color:'+fg+'">'+esc(s||'-')+'</span>';
}
function tblShell(title,sub,headers,rowsHtml,subIsHtml){
  return '<div style="border:1px solid rgba(15,23,42,.08);border-radius:12px;overflow:hidden;background:#fff">'
    +'<div style="padding:10px 14px;border-bottom:1px solid #eef1f6;background:#f8fafc;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">'
    +'<strong style="font-size:13px;color:#0f172a">'+esc(title)+'</strong>'
    +'<span style="font-size:12px;color:#64748b">'+(subIsHtml?sub:esc(sub))+'</span></div>'
    +'<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12.5px">'
    +'<thead><tr>'+headers.map(function(h){return '<th style="text-align:left;padding:8px 12px;border-bottom:1px solid #eef1f6;color:#64748b;font-weight:650;white-space:nowrap">'+esc(h)+'</th>';}).join('')+'</tr></thead>'
    +'<tbody>'+rowsHtml+'</tbody></table></div></div>';
}
function renderSparkline(hist,eq){
  var el=document.getElementById('momSparkChart');
  var metaEl=document.getElementById('momSparkMeta');
  if(!el) return;
  var pts=(hist||[]).filter(function(r){return r&&r.date&&isFinite(Number(r.equity));}).map(function(r){return {d:String(r.date),v:Number(r.equity)};});
  if(!pts.length) pts=[{d:'Start',v:50000},{d:'Now',v:eq||50000}];
  if(pts.length===1) pts=[{d:'起始',v:50000},pts[0]];
  var W=420,H=68,px=8,py=8,pw=W-px*2,ph=H-py*2;
  var vals=pts.map(function(p){return p.v;});
  var mn=Math.min.apply(null,vals.concat([50000])), mx=Math.max.apply(null,vals.concat([50000]));
  var pad=Math.max((mx-mn)*0.25,250);
  mn-=pad; mx+=pad;
  var xOf=function(i){return px+(pts.length>1?(i/(pts.length-1))*pw:pw);};
  var yOf=function(v){return py+ph-((v-mn)/(mx-mn))*ph;};
  var path=pts.map(function(p,i){return (i===0?'M':'L')+xOf(i).toFixed(1)+','+yOf(p.v).toFixed(1);}).join(' ');
  var area=path+' L'+xOf(pts.length-1).toFixed(1)+','+(H-py)+' L'+xOf(0).toFixed(1)+','+(H-py)+' Z';
  var baseY=yOf(50000);
  var up=pts[pts.length-1].v>=50000;
  var stroke=up?'#dc2626':'#16a34a';
  var fill=up?'rgba(220,38,38,0.12)':'rgba(22,163,74,0.10)';
  var lx=xOf(pts.length-1), ly=yOf(pts[pts.length-1].v);
  el.innerHTML='<svg viewBox="0 0 '+W+' '+H+'" style="width:100%;height:100%;display:block">'
    +'<line x1="'+px+'" y1="'+baseY.toFixed(1)+'" x2="'+(W-px)+'" y2="'+baseY.toFixed(1)+'" stroke="#cbd5e1" stroke-width="1" stroke-dasharray="4 3"/>'
    +'<path d="'+area+'" fill="'+fill+'"/>'
    +'<path d="'+path+'" fill="none" stroke="'+stroke+'" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
    +'<circle cx="'+lx.toFixed(1)+'" cy="'+ly.toFixed(1)+'" r="3.5" fill="'+stroke+'"/>'
    +'</svg>';
  if(metaEl){
    var ret=((pts[pts.length-1].v/50000-1)*100);
    metaEl.textContent=pts[0].d+' -> '+pts[pts.length-1].d+' ('+(ret>=0?'+':'')+ret.toFixed(2)+'%)';
  }
}

var __momRawData=null;
function renderX16TopPanel(d,rankIdx,totalAccts){
  if(!d) return;
  var s=d.strategy||{},p=d.portfolio||{},rt=d.runtime||{};
  var eq=Number(p.equity||50000);
  var badgeEl=document.getElementById('momLiveBadge');
  if(badgeEl){
    badgeEl.className='mom-pill bull';
    badgeEl.textContent=(rankIdx===0?'👑 #1 最高收益 · 🔒 1号主户 LIVE':'🔒 1号冻结基准 · LIVE PAPER'+(rankIdx>0?' (实时第'+(rankIdx+1)+'名)':''));
  }
  txt('momStrategyName',s.name||'X16_THERM');
  txt('momStrategyDesc','5-Factor Bidirectional Thermometer + Pollet-Wilson ImpliedCorr + Barra-SemiCov + CTA-MinVar · US-50000-001（1号冻结主户 · 1.0x 零杠杆）');
  txt('momKpiLbl1','模拟账户净值 · Equity');
  txt('momKpiLbl2','可用现金 · Cash & Orders');
  txt('momKpiLbl3','20 年严苛夏普 · Backtest');
  txt('momKpiLbl4','20 年最大回撤 · Risk Guard');
  var sub1=document.getElementById('momKpiSub1');
  if(sub1) sub1.innerHTML='收益率 <b id="momReturn">—</b> · 已实现 <b id="momRealized">—</b>';
  var sub2=document.getElementById('momKpiSub2');
  if(sub2) sub2.innerHTML='当前持仓 <b id="momPositions">—</b> 只 · 待成交挂单 <b id="momPending">—</b> 笔';
  var sub3=document.getElementById('momKpiSub3');
  if(sub3) sub3.innerHTML='20Y 收益 <b id="momStrategyReturn">—</b> · Clean PIT <b id="momPitSharpe">1.014</b>';
  var sub4=document.getElementById('momKpiSub4');
  if(sub4) sub4.innerHTML='风控上限 <b id="momStrategyTarget">—</b> · 1.0x 零杠杆';
  var ob=document.getElementById('momOtherAcctBanner'); if(ob) ob.style.display='none';
  ['momSignalsStrip','momThermometerBox','momRiskBudget'].forEach(function(id){var e=document.getElementById(id); if(e) e.style.display='';});
  txt('momSparkTitle','模拟账户净值走势（US-50000-001 · X16_THERM）');
  txt('momStrategyEffective',s.effective_date);
  txt('momStrategyReturn',pct(s.backtest_return));
  txt('momStrategyMaxDD',pct(s.backtest_max_drawdown));
  txt('momStrategyTarget',pct(s.max_drawdown_target));
  if(s.backtest_sharpe!==undefined&&s.backtest_sharpe!==null) txt('momBacktestSharpe',Number(s.backtest_sharpe).toFixed(3));
  if(s.clean_pit_sharpe!==undefined&&s.clean_pit_sharpe!==null) txt('momPitSharpe',Number(s.clean_pit_sharpe).toFixed(3));
  txt('momLastSignal',(s.last_signal_at||'').replace('T',' ').replace('+00:00',' UTC'));
  txt('momEquity',money(p.equity));
  txt('momCash',money(p.cash));
  txt('momPositions',p.positions_count);
  txt('momRealized',money(p.realized_pnl));
  var rpVal=(p.return_pct===undefined||p.return_pct===null)?null:Number(p.return_pct);
  txt('momReturn',rpVal===null?'-':(rpVal>=0?'+':'')+rpVal.toFixed(2)+'%');
  txt('momLastTrade',p.last_trade_date);
  txt('momLastUpdate',(p.last_update||'').replace('T',' ').slice(0,19));
  var age=rt.generated_at?(Date.now()-Date.parse(rt.generated_at))/3600000:999;
  txt('momRuntime',rt.generated_at);
  var warn=document.getElementById('momStaleWarn'); if(warn){warn.style.display=(age>48)?'block':'none';}

  var activePending=(p.pending_orders||[]).filter(function(o){return o.status==='PENDING_NEXT_OPEN';});
  txt('momPending',activePending.length);

  var stkP=Number(d.stock_weight_pct||0), etfP=Number(d.etf_weight_pct||0), cashP=Number(d.cash_weight_pct||0);
  var reg=String(d.regime||'UNKNOWN');
  var ex=document.getElementById('momStrategyStatus');
  if(ex) ex.textContent=reg+' · 股 '+stkP+'% / ETF '+etfP+'% / 现 '+cashP+'%';

  var regPill=document.getElementById('momRegimePill');
  if(regPill){
    var isBull=/BULL/i.test(reg), isHike=/HIKE/i.test(reg);
    regPill.className='mom-pill '+(isBull?(isHike?'hike':'bull'):'bear');
    regPill.textContent=isBull?(isHike?'🟠 加息牛市 · '+reg:'🟢 牛市进攻 · '+reg):'🛡️ 熊市避险防御 · '+reg;
  }
  var bStk=document.getElementById('momBarStk'), bEtf=document.getElementById('momBarEtf'), bCash=document.getElementById('momBarCash');
  if(bStk) bStk.style.width=stkP+'%';
  if(bEtf) bEtf.style.width=etfP+'%';
  if(bCash) bCash.style.width=cashP+'%';
  var leg=document.getElementById('momAllocLegend');
  if(leg){
    leg.innerHTML='<span><i class="mom-dot" style="background:#2563eb"></i>个股 '+stkP.toFixed(1)+'%</span>'
      +'<span><i class="mom-dot" style="background:#0ea5e9"></i>宏观/避险 ETF '+etfP.toFixed(1)+'%</span>'
      +'<span><i class="mom-dot" style="background:#10b981"></i>现金缓冲 '+cashP.toFixed(1)+'%</span>';
  }
  renderSparkline(p.history||[], eq);

  // 4-Light X15_APEX Strategy Trigger Dashboard
  var sig=d.signals||{};
  var sigEl=document.getElementById('momSignalsStrip');
  if(sigEl){
    var spyPct=sig.spy_vs_sma200_pct;
    var spyBull=!!sig.is_bull;
    var l1Cls=spyBull?'ok':'alert';
    var l1Val=(spyPct!==null&&spyPct!==undefined)?((spyPct>=0?'+':'')+Number(spyPct).toFixed(2)+'%'):(spyBull?'年线上方':'年线下方');
    var l1Sub=spyBull
      ?('SPY $'+(sig.spy_close||'-')+' > SMA200 $'+(sig.spy_sma200||'-')+'（跌破 -1.5% 切熊）')
      :('SPY $'+(sig.spy_close||'-')+' vs SMA200 $'+(sig.spy_sma200||'-')+'（需涨回 +1.5% 翻牛）');

    var hike=!!sig.is_rate_hike;
    var l2Cls=hike?'warn':'ok';
    var l2Val=hike?'触发加息禁债':'正常利率环境';
    var l2Sub='^IRX '+(sig.irx_pct!==null&&sig.irx_pct!==undefined?sig.irx_pct+'%':'-')+' · TLT 距 SMA150 '+(sig.tlt_vs_sma150_pct!==null&&sig.tlt_vs_sma150_pct!==undefined?((sig.tlt_vs_sma150_pct>=0?'+':'')+sig.tlt_vs_sma150_pct+'%'):'-');

    var cred=!!sig.credit_stress;
    var l3Cls=cred?'danger':'ok';
    var cr63=sig.lqd_ief_r63_pct;
    var l3Val=(cr63!==null&&cr63!==undefined)?((cr63>=0?'+':'')+Number(cr63).toFixed(2)+'%'):(cred?'利差预警':'信用正常');
    var l3Sub=cred?'⚠️ 信用利差恶化：已自动增配宏观避险 +25%':'LQD/IEF 63日走势（跌破 -1.5% 且 SPY<SMA50 触发预警）';

    var vx=sig.vix_latest;
    var calm=!!sig.vix_calm_ok;
    var l4Cls=calm?'ok':(vx!==null&&vx!==undefined&&vx>=25?'danger':'warn');
    var l4Val=(vx!==null&&vx!==undefined)?('VIX '+Number(vx).toFixed(2)):'VIX -';
    var l4Sub=calm?'低于 19.5 且非加息：闲置 SHY 自动回收至低波蓝筹':'高于 19.5 或加息期：保留 SHY 短债现金防波动';

    sigEl.innerHTML=''
      +'<div class="mom-light '+l1Cls+'"><div class="ml-top"><span>🚦 牛熊年线开关</span><span>'+(spyBull?'🟢 牛市':'🛡️ 熊市')+'</span></div><div class="ml-val">'+esc(l1Val)+'</div><div class="ml-sub">'+esc(l1Sub)+'</div></div>'
      +'<div class="mom-light '+l2Cls+'"><div class="ml-top"><span>🏦 加息禁债开关</span><span>'+(hike?'🟠 禁国债':'🟢 允许')+'</span></div><div class="ml-val">'+esc(l2Val)+'</div><div class="ml-sub">'+esc(l2Sub)+'</div></div>'
      +'<div class="mom-light '+l3Cls+'"><div class="ml-top"><span>📉 信用利差预警</span><span>'+(cred?'🔴 预警':'🟢 正常')+'</span></div><div class="ml-val">'+esc(l3Val)+'</div><div class="ml-sub">'+esc(l3Sub)+'</div></div>'
      +'<div class="mom-light '+l4Cls+'"><div class="ml-top"><span>🌡️ 市场恐慌 VIX</span><span>'+(calm?'🟢 低波':'🟡 防守')+'</span></div><div class="ml-val">'+esc(l4Val)+'</div><div class="ml-sub">'+esc(l4Sub)+'</div></div>';
  }

  // R82 + R85 5-Factor Bidirectional Regime Risk Thermometer & Pollet-Wilson Implied Correlation
  var th=sig.thermometer||null;
  var thEl=document.getElementById('momThermometerBox');
  if(thEl&&th&&th.score_100!==undefined&&th.score_100!==null){
    var sc=Math.max(0,Math.min(100,Number(th.score_100)));
    var gear=String(th.gear||'BALANCED_BULL');
    var gearMeta={
      CALM_BULL_OFFENSE:{lbl:'🟢 低波进攻档 (CTA 15-40%)',bg:'#dcfce7',fg:'#166534',bd:'#86efac'},
      BALANCED_BULL:{lbl:'🔵 均衡牛市档 (CTA 25-55%)',bg:'#dbeafe',fg:'#1e40af',bd:'#93c5fd'},
      TOP_WARNING:{lbl:'🟠 顶部预警档 (CTA 自动抬升防守)',bg:'#ffedd5',fg:'#9a3412',bd:'#fdba74'},
      BEAR_DEFENSIVE:{lbl:'🛡️ 熊市防御档 (100% 宏观避险)',bg:'#fee2e2',fg:'#991b1b',bd:'#fca5a5'}
    }[gear]||{lbl:gear,bg:'#f1f5f9',fg:'#334155',bd:'#cbd5e1'};
    var b50=(Number(th.breadth50||0)*100).toFixed(1)+'%';
    var nhnl=(Number(th.nh_nl_ema10||0)*100);
    var nhnlTxt=(nhnl>=0?'+':'')+nhnl.toFixed(2)+'%';
    var cr63t=(Number(th.cred_r63||0)*100);
    var cr63Txt=(cr63t>=0?'+':'')+cr63t.toFixed(2)+'%';
    var vxr=Number(th.vix_rel60||1).toFixed(2)+'x';
    var defR=(Number(th.def_rot63||0)*100);
    var defTxt=(defR>=0?'+':'')+defR.toFixed(2)+'%';
    var cgR=(Number(th.dbc_gld63||0)*100);
    var cgTxt=(cgR>=0?'+':'')+cgR.toFixed(2)+'%';
    var impC=Number(th.implied_corr_10d||0.25);
    var corrHot=!!th.corr_gate_active;
    var fCard=function(t,v,sub,alert){
      return '<div style="padding:7px 9px;border-radius:8px;border:1px solid '+(alert?'#fca5a5':'#e2e8f0')+';background:'+(alert?'#fef2f2':'#f8fafc')+';min-width:0">'
        +'<div style="font-size:10.5px;color:#64748b;display:flex;justify-content:space-between;gap:4px"><span>'+t+'</span>'+(alert?'<strong style="color:#dc2626">预警</strong>':'')+'</div>'
        +'<div style="font-size:13.5px;font-weight:800;color:'+(alert?'#b91c1c':'#0f172a')+';margin-top:2px">'+esc(v)+'</div>'
        +'<div style="font-size:10px;color:#64748b;margin-top:1px;overflow-wrap:anywhere">'+esc(sub)+'</div></div>';
    };
    thEl.innerHTML='<div style="border:1px solid #e2e8f0;border-radius:12px;padding:12px 14px;background:#ffffff">'
      +'<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">'
      +'<div><strong style="font-size:13px;color:#0f172a">🌡️ 5因子牛熊风险温度计 + 隐含相关性危机门控</strong> <span style="font-size:11px;color:#64748b">（X16_THERM 主策略实时驱动指标 · 0 极度健康 → 100 极端风险）</span></div>'
      +'<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">'
      +'<span style="font-size:18px;font-weight:900;color:'+(sc>=55?'#dc2626':(sc<30?'#16a34a':'#1d4ed8'))+'">'+sc.toFixed(1)+' <span style="font-size:11px;font-weight:600;color:#64748b">/ 100</span></span>'
      +'<span style="padding:2px 9px;border-radius:999px;font-size:11.5px;font-weight:700;background:'+gearMeta.bg+';color:'+gearMeta.fg+';border:1px solid '+gearMeta.bd+'">'+esc(gearMeta.lbl)+'</span>'
      +'</div></div>'
      +'<div style="position:relative;height:10px;border-radius:999px;background:linear-gradient(90deg,#10b981 0%,#38bdf8 30%,#f59e0b 60%,#ef4444 100%);margin:4px 0 10px">'
      +'<div title="当前风险分 '+sc.toFixed(1)+'" style="position:absolute;top:-3px;left:calc('+sc.toFixed(1)+'% - 7px);width:14px;height:16px;border-radius:4px;background:#0f172a;border:2px solid #ffffff;box-shadow:0 1px 4px rgba(0,0,0,.35)"></div>'
      +'</div>'
      +'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px">'
      +fCard('内部广度 Breadth50',b50,'新高-新低 '+nhnlTxt,Number(th.breadth50||0.5)<0.42)
      +fCard('信用利差 LQD/IEF',cr63Txt,'63日走势（<0 趋紧）',cr63t<-1.5)
      +fCard('波动率相对均线',vxr,'VIX / 60日均值',Number(th.vix_rel60||1)>1.15)
      +fCard('防御板块轮动',defTxt,'防御 (XLU/XLP/XLV) vs 周期',defR>3.0)
      +fCard('商品/黄金比率',cgTxt,'DBC/GLD 63日增长代理',cgR<-5.0)
      +fCard('隐含平均相关性',impC.toFixed(3),corrHot?'已触发 >0.45 危机增配':'Pollet-Wilson 阈值 0.45',corrHot)
      +'</div></div>';
  }

  // Risk Budget & GICS Sector Exposure Strip
  var riskEl=document.getElementById('momRiskBudget');
  if(riskEl){
    var maxStk=Number(sig.max_single_stock_pct||0), maxSec=Number(sig.max_sector_pct||0);
    var secObj=sig.sector_weights_pct||{};
    var secKeys=Object.keys(secObj);
    var itemsHtml=''
      +'<div class="mom-risk-item"><div style="display:flex;justify-content:space-between"><span>最大单股占比</span><strong>'+maxStk.toFixed(1)+'% / 10%</strong></div><div class="mom-risk-bar"><div class="mom-risk-fill" style="width:'+Math.min(100,maxStk*10).toFixed(1)+'%"></div></div></div>'
      +'<div class="mom-risk-item"><div style="display:flex;justify-content:space-between"><span>最大行业占比</span><strong>'+maxSec.toFixed(1)+'% / 25%</strong></div><div class="mom-risk-bar"><div class="mom-risk-fill" style="width:'+Math.min(100,maxSec*4).toFixed(1)+'%"></div></div></div>'
      +'<div class="mom-risk-item"><div style="display:flex;justify-content:space-between"><span>总投资敞口</span><strong>'+(stkP+etfP).toFixed(1)+'% / 98%</strong></div><div class="mom-risk-bar"><div class="mom-risk-fill" style="width:'+Math.min(100,(stkP+etfP)/0.98).toFixed(1)+'%;background:linear-gradient(90deg,#10b981,#0ea5e9)"></div></div></div>';
    secKeys.slice(0,5).forEach(function(sec){
      var sw=Number(secObj[sec]||0);
      itemsHtml+='<div class="mom-risk-item"><div style="display:flex;justify-content:space-between"><span>'+esc(sec)+'</span><strong>'+sw.toFixed(1)+'% / 25%</strong></div><div class="mom-risk-bar"><div class="mom-risk-fill" style="width:'+Math.min(100,sw*4).toFixed(1)+'%"></div></div></div>';
    });
    riskEl.innerHTML='<div class="mom-risk-box"><div class="mom-box-h" style="margin-bottom:4px"><strong>🛡️ 实时风控预算与行业敞口</strong><span style="font-size:12px;color:#64748b">'+(secKeys.length?('覆盖 '+secKeys.length+' 个 GICS 行业'):'当前 0% 个股 · 全仓避险 ETF 防御中')+'</span></div><div class="mom-risk-grid">'+itemsHtml+'</div></div>';
  }

  var ordEl=document.getElementById('momOrdersWrap');
  if(ordEl){
    if(activePending.length){
      var nextDate=activePending[0].eligible_execution_date||'下个交易日';
      var banner='<div class="mom-banner">⏱️ 待执行队列已就绪：将于 <strong>'+esc(nextDate)+' 美股开盘价</strong> 自动模拟成交（美东 16:30 / 北京次日 05:30 收盘对账入库）</div>';
      var ordRows=activePending.map(function(o){
        var w=Number(o.target_weight||0), wp=w*100, estAmt=isFinite(w)&&w>0?money(eq*w):'-';
        var refPx=o.reference_price!==null&&o.reference_price!==undefined&&isFinite(o.reference_price)?('$'+Number(o.reference_price).toFixed(2)):'-';
        var wCell=w>0
          ?'<div class="mom-wbar"><strong>'+wp.toFixed(1)+'%</strong><div class="mom-wbar-t"><div class="mom-wbar-f" style="width:'+Math.min(100,wp).toFixed(1)+'%"></div></div></div>'
          :'<strong>清仓</strong>';
        return '<tr>'
          +'<td>'+sideBadge(o.side)+'</td>'
          +'<td><span style="display:inline-block;padding:2px 8px;border-radius:6px;background:#f1f5f9;font-weight:800;color:#0f172a">'+esc(o.ticker)+'</span></td>'
          +'<td>'+wCell+'</td>'
          +'<td style="font-weight:700;color:#0f172a">'+estAmt+'</td>'
          +'<td>'+refPx+'</td>'
          +'<td>'+esc(o.signal_date||'-')+'</td>'
          +'<td style="font-weight:600;color:#1d4ed8">'+esc(o.eligible_execution_date||'-')+' 开盘</td>'
          +'<td style="color:#64748b">'+esc(o.reason||'-')+'</td>'
          +'</tr>';
      }).join('');
      ordEl.innerHTML=banner+tblShell(
        '待成交买卖挂单 ('+activePending.length+' 笔)',
        '100% 因果 T+1 次日开盘执行 · 无未来函数',
        ['方向','代码','目标仓位','预计金额','参考价','信号日','执行日','策略依据'],
        ordRows
      );
    } else {
      ordEl.innerHTML='<div style="font-size:12px;color:#64748b;padding:8px 12px;background:#f8fafc;border-radius:10px;border:1px solid rgba(15,23,42,.06)">当前无待成交挂单（月末收盘或触发移动止损 / 3日熊市清仓时自动生成）。</div>';
    }
  }

  var posEl=document.getElementById('momPositionsWrap');
  if(posEl){
    var openPos=(p.positions||[]).filter(function(x){return String(x.status||'OPEN').toUpperCase()==='OPEN';});
    if(openPos.length){
      var CASH_PROXY_ETFS={SHY:1,SGOV:1,BIL:1,SHV:1};
      var posRows=openPos.map(function(x){
        var upnl=Number(x.unrealized_pnl||0);
        var ucol=upnl>=0?'#b91c1c':'#166534';
        var tkU=String(x.ticker||'').toUpperCase();
        var stopCell='';
        if(Number(x.stop_price||0)>0){
          stopCell=money(x.stop_price);
        }else if(CASH_PROXY_ETFS[tkU]){
          stopCell='<span style="color:#64748b">现金短债(免止损)</span>';
        }else{
          var ep=Number(x.entry_price||x.last_price||0);
          var cStop=ep>0?money(ep*0.90):'-10%';
          stopCell='<span style="color:#d97706;font-weight:700" title="券商层自动挂出 -10% GTC 黑天鹅硬止损保命单（不干扰 X16_THERM 月末轮动）">🛡 黑天鹅 '+cStop+' (-10%)</span>';
        }
        return '<tr>'
          +'<td><span style="display:inline-block;padding:2px 8px;border-radius:6px;background:#f1f5f9;font-weight:800;color:#0f172a">'+esc(x.ticker)+'</span></td>'
          +'<td>'+Number(x.shares||0).toFixed(2)+'</td>'
          +'<td>'+money(x.entry_price)+'</td>'
          +'<td>'+money(x.last_price)+'</td>'
          +'<td style="font-weight:700">'+money(x.market_value)+'</td>'
          +'<td>'+Number(x.weight_pct||0).toFixed(1)+'%</td>'
          +'<td style="color:'+ucol+';font-weight:700">'+(upnl>=0?'+':'')+money(upnl)+'</td>'
          +'<td>'+stopCell+'</td>'
          +'</tr>';
      }).join('');
      posEl.innerHTML='<div id="momDivBannerSlot"></div>'+tblShell(
        '当前持仓明细 ('+openPos.length+' 只)',
        'US-50000-001 · '+esc(s.name||'X15_APEX')+' <button type="button" id="momExportCsvBtn" style="margin-left:8px;padding:3px 9px;border-radius:7px;border:1px solid #cbd5e1;background:#fff;color:#0f172a;font-size:11px;font-weight:700;cursor:pointer">📥 导出对账 CSV</button>',
        ['代码','股数','均价','现价','市值','占比','浮盈亏','移动止损线'],
        posRows,
        true
      );
      fetch('./dashboard/data/holding_dividends.json?t='+Date.now(),{cache:'no-store'})
        .then(function(r){return r.ok?r.json():null;})
        .then(function(dv){
          var slot=document.getElementById('momDivBannerSlot');
          if(!slot||!dv||!dv.has_active_notice) return;
          var evs=dv.events||[], sm=dv.summary||{};
          if(!evs.length) return;
          var itemsHtml=evs.map(function(e){
            var stLbl=e.status==='PENDING_PAYOUT'
              ?(e.paper_delay_notice?'⏳ Alpaca 模拟盘延迟未入账 (原派息日 '+esc(e.pay_date)+' · 已计入含息净值)':'在途待派息 ('+esc(e.pay_date)+' 到账)')
              :'近期已派息';
            return '<strong>'+esc(e.ticker)+'</strong>（'+esc(e.ex_date)+' 除息 $'+Number(e.dividend_per_share||0).toFixed(4)+'/股 × '+Number(e.shares_broker||0).toFixed(0)+'股 ≈ <strong style="color:#b91c1c">+$'+Number(e.cash_broker_usd||0).toFixed(2)+'</strong> · '+stLbl+'）';
          }).join(' &nbsp;|&nbsp; ');
          var eqReal=sm.broker_equity_with_pending_div;
          var retReal=sm.total_return_with_div_pct;
          var realTxt=(eqReal!==null&&eqReal!==undefined)?(' · 含在途分红真实总净值约 <strong style="color:'+(Number(retReal||0)>=0?'#b91c1c':'#166534')+'">$'+Number(eqReal).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2})+' ('+(Number(retReal||0)>=0?'+':'')+Number(retReal||0).toFixed(2)+'%)</strong>'):'';
          slot.innerHTML='<div style="margin-bottom:10px;padding:10px 14px;border-radius:10px;background:#fffbeb;border:1px solid #f59e0b;color:#78350f;font-size:12.5px;line-height:1.6">'
            +'<div style="font-weight:800;margin-bottom:3px">💰 持仓除息与在途现金分红提示（总计 +$'+Number(sm.total_recent_div_broker_usd||0).toFixed(2)+realTxt+'）</div>'
            +'<div>'+itemsHtml+'</div>'
            +'<div style="font-size:11.5px;opacity:.9;margin-top:3px">ℹ️ '+esc(dv.explanation_zh||'')+'</div>'
            +'</div>';
        }).catch(function(){});
      var expBtn=document.getElementById('momExportCsvBtn');
      if(expBtn){
        expBtn.onclick=function(){
          var csvRows=[['类型','日期/状态','代码','方向','股数','成交/均价','现价/金额','浮盈亏/备注']];
          openPos.forEach(function(x){
            csvRows.push(['持仓',x.status||'OPEN',x.ticker||'','HOLD',Number(x.shares||0).toFixed(2),Number(x.entry_price||0).toFixed(4),Number(x.last_price||0).toFixed(4),Number(x.unrealized_pnl||0).toFixed(2)]);
          });
          (p.transactions||[]).forEach(function(t){
            csvRows.push(['成交',t.execution_date||'',t.ticker||'',t.action||'',Number(t.shares||0).toFixed(2),Number(t.price||0).toFixed(4),Number(t.amount||0).toFixed(2),String(t.reason||'').replace(/,/g,' ')]);
          });
          var csv='\uFEFF'+csvRows.map(function(r){return r.map(function(v){return '"'+String(v).replace(/"/g,'""')+'"';}).join(',');}).join('\r\n');
          var blob=new Blob([csv],{type:'text/csv;charset=utf-8;'});
          var a=document.createElement('a');
          a.href=URL.createObjectURL(blob);
          a.download='X16_THERM_reconcile_'+(new Date().toISOString().slice(0,10))+'.csv';
          document.body.appendChild(a); a.click(); a.remove();
        };
      }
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
          +'<td>'+esc(x.execution_date||'-')+'</td>'
          +'<td>'+sideBadge(x.action)+'</td>'
          +'<td><strong>'+esc(x.ticker)+'</strong></td>'
          +'<td>'+Number(x.shares||0).toFixed(2)+'</td>'
          +'<td>'+money(x.price)+'</td>'
          +'<td style="font-weight:600">'+money(x.amount)+'</td>'
          +'<td style="color:#64748b">'+esc(x.reason||'-')+'</td>'
          +'</tr>';
      }).join('');
      txnEl.innerHTML=tblShell(
        '最近买卖成交记录 ('+txns.length+' 笔)',
        'US-50000-001 已成交模拟单',
        ['成交日','方向','代码','股数','成交价','金额','原因'],
        txnRows
      );
    } else {
      txnEl.innerHTML='';
    }
  }
}

function renderNonX16TopPanel(active,rankIdx,histStatic){
  if(!active) return;
  var eqVal=Number(active.equity_usd!==null&&active.equity_usd!==undefined?active.equity_usd:(active.initial_equity_usd||50000));
  var initVal=Number(active.initial_equity_usd||50000);
  var cashVal=Number(active.cash_usd!==null&&active.cash_usd!==undefined?active.cash_usd:eqVal);
  var bpVal=Number(active.buying_power_usd!==null&&active.buying_power_usd!==undefined?active.buying_power_usd:cashVal);
  var retVal=Number(active.return_pct||0);
  var pnlVal=eqVal-initVal;
  var pos=Array.isArray(active.positions)?active.positions:[];
  var openOrds=Array.isArray(active.open_orders)?active.open_orders:[];
  var recOrds=Array.isArray(active.recent_orders)?active.recent_orders:[];
  var tgtArr=Array.isArray(active.target_top5)?active.target_top5:[];

  var badgeEl=document.getElementById('momLiveBadge');
  if(badgeEl){
    badgeEl.className='mom-pill bull';
    badgeEl.textContent=(rankIdx===0?'👑 #1 最高收益 · LIVE PAPER':'● 实时第'+(rankIdx+1)+'名 · 账户 #'+active.slot_num);
  }
  txt('momStrategyName',active.name_zh||active.school_id||('账户 #'+active.slot_num));
  txt('momStrategyDesc',(active.role_zh||active.execution_note_zh||'')+' · 券商账号 '+(active.account_id||'—')+'（1.0x 零杠杆）');

  // Compute live Stock / ETF / Cash weights from positions
  var etfVal=0, stkVal=0;
  pos.forEach(function(p){
    var mv=Number(p.market_value||0);
    if(p.is_etf||p.is_cash_proxy) etfVal+=mv; else stkVal+=mv;
  });
  var stkP=eqVal>0?Math.max(0,Math.min(100,stkVal/eqVal*100)):0;
  var etfP=eqVal>0?Math.max(0,Math.min(100,etfVal/eqVal*100)):0;
  var cashP=Math.max(0,100-stkP-etfP);

  var ex=document.getElementById('momStrategyStatus');
  if(ex) ex.textContent='账户 #'+active.slot_num+' · 股 '+stkP.toFixed(0)+'% / ETF '+etfP.toFixed(0)+'% / 现 '+cashP.toFixed(0)+'%';

  // Hide X16-only stale warning and X16-only 5-factor thermometer panels
  var warn=document.getElementById('momStaleWarn'); if(warn) warn.style.display='none';
  ['momSignalsStrip','momThermometerBox','momRiskBudget'].forEach(function(id){var e=document.getElementById(id); if(e) e.style.display='none';});

  txt('momKpiLbl1','实时券商净值 · Equity (#'+active.slot_num+')');
  txt('momEquity',money(eqVal));
  var sub1=document.getElementById('momKpiSub1');
  if(sub1) sub1.innerHTML='实时收益 <b style="color:'+(retVal>=0?'#b91c1c':'#166534')+'">'+(retVal>=0?'+':'')+retVal.toFixed(2)+'%</b> · 累计盈亏 <b>'+(pnlVal>=0?'+':'')+money(pnlVal)+'</b>';

  txt('momKpiLbl2','可用现金 · Cash & Positions');
  txt('momCash',money(cashVal));
  var sub2=document.getElementById('momKpiSub2');
  if(sub2) sub2.innerHTML='当前持仓 <b>'+pos.length+'</b> 只 · 活跃委托 <b>'+openOrds.length+'</b> 笔 · BP '+money(bpVal);

  txt('momKpiLbl3','10 年严苛夏普 · Backtest');
  txt('momBacktestSharpe',active.hist_10y_sharpe!==undefined&&active.hist_10y_sharpe!==null?Number(active.hist_10y_sharpe).toFixed(3):'—');
  var sub3=document.getElementById('momKpiSub3');
  if(sub3) sub3.innerHTML='10Y 年化 <b>+'+Number(active.hist_10y_cagr_pct||0).toFixed(1)+'%</b> · 盲测夏普 <b>'+(active.hist_oos_sharpe!==undefined?Number(active.hist_oos_sharpe).toFixed(3):'—')+'</b>';

  txt('momKpiLbl4','调仓频率与止损 · Risk Guard');
  txt('momStrategyMaxDD',active.cadence_zh||'定期调仓');
  var sub4=document.getElementById('momKpiSub4');
  if(sub4) sub4.innerHTML='券商端 <b>-15% GTC</b> 硬止损 · <b>1.0x</b> 零杠杆';

  var ob=document.getElementById('momOtherAcctBanner');
  if(ob){
    ob.style.display='block';
    ob.innerHTML='<div style="padding:10px 14px;border-radius:10px;border:1px solid #bfdbfe;background:#eff6ff;color:#1e3a8a;font-size:12px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">'
      +'<div><strong>'+esc(active.status_zh||'🟢 Alpaca 独立模拟户')+'</strong> · 策略代码 <code>'+esc(active.school_id||'—')+'</code> · 目标前 5 标的：<strong>'+(tgtArr.length?tgtArr.map(esc).join(' · '):'—')+'</strong></div>'
      +'<span style="font-size:11px;color:#475569">起跑日 '+esc(active.inception_date||'—')+' · 同步 '+esc((active._synced_at||'').replace('T',' ').slice(0,19))+' UTC</span>'
      +'</div>';
  }

  var regPill=document.getElementById('momRegimePill');
  if(regPill){
    regPill.className='mom-pill '+(pos.length?'bull':'hike');
    regPill.textContent=pos.length?('🟢 已建仓 ('+pos.length+' 只)'):'💵 100% 现金待开盘建仓';
  }
  var bStk=document.getElementById('momBarStk'), bEtf=document.getElementById('momBarEtf'), bCash=document.getElementById('momBarCash');
  if(bStk) bStk.style.width=stkP.toFixed(1)+'%';
  if(bEtf) bEtf.style.width=etfP.toFixed(1)+'%';
  if(bCash) bCash.style.width=cashP.toFixed(1)+'%';
  var leg=document.getElementById('momAllocLegend');
  if(leg){
    leg.innerHTML='<span><i class="mom-dot" style="background:#2563eb"></i>个股 '+stkP.toFixed(1)+'%</span>'
      +'<span><i class="mom-dot" style="background:#0ea5e9"></i>ETF '+etfP.toFixed(1)+'%</span>'
      +'<span><i class="mom-dot" style="background:#10b981"></i>可用现金 '+cashP.toFixed(1)+'%</span>';
  }

  // Build real sparkline for this account from multi_school_broker_history.json
  txt('momSparkTitle','模拟账户净值走势（账户 #'+active.slot_num+' · '+esc(active.account_id||'Alpaca')+'）');
  var hPts=(histStatic||[]).filter(function(r){return r&&r.date&&isFinite(Number(r[active.slot]));}).map(function(r){return {date:r.date,equity:Number(r[active.slot])};});
  if(!hPts.length) hPts=[{date:active.inception_date||'起跑',equity:initVal},{date:'最新',equity:eqVal}];
  renderSparkline(hPts,eqVal);

  // Sync top Orders / Positions / Transactions wraps cleanly (avoid duplicating full broker table below)
  var ordEl=document.getElementById('momOrdersWrap');
  if(ordEl){
    ordEl.innerHTML='<div style="font-size:12px;color:#475569;padding:8px 12px;background:#f8fafc;border-radius:10px;border:1px solid rgba(15,23,42,.06)">📌 当前正在查看 <strong>账户 #'+esc(active.slot_num)+' ('+esc(active.name_zh)+')</strong> —— 完整券商实时持仓、GTC 硬止损与委托成交明细已同步展示在下方券商实况面板中。</div>';
  }
  var posEl=document.getElementById('momPositionsWrap'); if(posEl) posEl.innerHTML='';
  var txnEl=document.getElementById('momTxnsWrap'); if(txnEl) txnEl.innerHTML='';

  txt('momStrategyEffective',active.inception_date||'2026-12-28');
  txt('momLastSignal',active.target_asof||'—');
  txt('momLastUpdate',(active._synced_at||'').replace('T',' ').slice(0,19)||'—');
}

fetch('./dashboard/data/mom_stop12_5.json?t='+Date.now(),{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error('HTTP '+r.status);return r.text();}).then(function(t){return JSON.parse(t.replace(/\bNaN\b/g,'null'));}).then(function(d){
  __momRawData=d;
  var p=d.portfolio||{},rt=d.runtime||{};
  window.__momLiveSummary={
    equity:Number(p.equity||50000),
    cash:Number(p.cash||0),
    return_pct:(p.return_pct===undefined||p.return_pct===null)?0:Number(p.return_pct),
    positions:(p.positions||[]).slice(),
    pending_count:(p.pending_orders||[]).filter(function(o){return o.status==='PENDING_NEXT_OPEN';}).length,
    asof:p.last_update||rt.generated_at||''
  };
  if(typeof window.__syncTopControlPanel==='function'){
    window.__syncTopControlPanel();
  }else{
    renderX16TopPanel(d,0,1);
  }
  if(typeof window.__renderBrokerReconcile==='function') window.__renderBrokerReconcile();
}).catch(function(e){var w=document.getElementById('momStaleWarn'); if(w){w.textContent='STALE_DATA: mom_stop12_5.json unavailable'; w.style.display='block';} console.error('[MOM]',e);});

// Live shadow race preview chips inside Strategy Lab card
fetch('./dashboard/data/x11_shadow_race.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).then(function(r){
  var el=document.getElementById('labLivePreview');
  if(!el||!r||!r.strategies) return;
  var byId={};
  r.strategies.forEach(function(s){byId[s.id]=s;});
  var picks=['X16_THERM','X15_APEX','X16_THERM_IBIT5','X16_SHIELD','X15_LEV14'].filter(function(id){return byId[id];});
  var spy=r.spy_benchmark||{};
  var html=picks.map(function(id,idx){
    var s=byId[id], y=Number(s.ytd_return_pct||0), sh=Number(s.ytd_sharpe||0), md=Number(s.ytd_mdd_pct||0);
    var lbl=id==='X15_LEV14'?'🔬 X15_LEV14 (1.4x研究)':(id==='X16_THERM'?'🏆 X16_THERM (活跃主策略)':(id==='X16_THERM_IBIT5'?'₿ X16_THERM_IBIT5 (5%卫星)':(id==='X16_SHIELD'?'🛡 X16_SHIELD (R80盾)':esc(id))));
    return '<div class="lab-chip'+(idx===0?' win':'')+'"'+(id==='X15_LEV14'?' style="border-color:#fdba74;background:#fff7ed"':'')+'>'+lbl
      +'<strong>'+(y>=0?'+':'')+y.toFixed(2)+'%</strong>'
      +' <span style="color:#64748b">· 夏普 '+sh.toFixed(2)+' · 回撤 '+md.toFixed(1)+'%</span></div>';
  }).join('');
  if(spy.ytd_return_pct!==undefined){
    var sy=Number(spy.ytd_return_pct);
    html+='<div class="lab-chip">标普 SPY<strong>'+(sy>=0?'+':'')+sy.toFixed(2)+'%</strong> <span style="color:#64748b">· 回撤 '+Number(spy.ytd_mdd_pct||0).toFixed(1)+'%</span></div>';
  }
  el.innerHTML=html;
}).catch(function(){});

// Physically-isolated 6-Account Alpaca Paper Broker Live Card + Switcher + Live Cloudflare Worker Realtime Overlay
(function initSixAccountBrokerPanel(){
  var CF_LIVE_URL='https://us-alpaca-live.wijouyang.workers.dev/api/accounts';
  var el=document.getElementById('brokerPaperWrap');
  if(!el) return;

  var state={
    b1Static:null,
    arenaStatic:null,
    histStatic:[],
    cfLive:null,
    cfState:'loading', // loading | live | awaiting | offline
    activeSlotNum:null,
    userPinned:false,
    refreshTimer:null,
    reconcileAud:null,
    dualHist:null
  };

  function sortAccountsByReturn(accts){
    return accts.slice().sort(function(a,b){
      var ra=Number(a.return_pct!==null&&a.return_pct!==undefined?a.return_pct:-9999);
      var rb=Number(b.return_pct!==null&&b.return_pct!==undefined?b.return_pct:-9999);
      if(Math.abs(rb-ra)>1e-6) return rb-ra;
      var ca=Number(a.hist_10y_cagr_pct||0);
      var cb=Number(b.hist_10y_cagr_pct||0);
      if(Math.abs(cb-ca)>1e-6) return cb-ca;
      return Number(a.slot_num||99)-Number(b.slot_num||99);
    });
  }

  var SLOT_META={
    ACCT1_X16_THERM_LIVE:{lbl:'#1 X16_THERM',short:'1号 · X16主户',col:'#2563eb'},
    ACCT2_LYNCH_GARP:{lbl:'#2 林奇GARP',short:'2号 · 林奇GARP',col:'#e11d48'},
    ACCT3_MUNGER_CANNIBAL:{lbl:'#3 芒格食人族',short:'3号 · 芒格回购',col:'#d97706'},
    ACCT4_EW6_ALLWEATHER:{lbl:'#4 零参数全天候',short:'4号 · 1/6全天候',col:'#059669'},
    ACCT5_MIN_CORR_ALPHA:{lbl:'#5 最小相关15强',short:'5号 · 最小相关',col:'#7c3aed'},
    ACCT6_GREENBLATT_MAGIC:{lbl:'#6 格林布拉特',short:'6号 · 神奇公式',col:'#0891b2'}
  };

  function getMergedAccounts(){
    var baseList=(state.arenaStatic&&Array.isArray(state.arenaStatic.accounts))?state.arenaStatic.accounts.slice():[];
    // Fallback if arenaStatic hasn't loaded yet but b1Static has
    if(!baseList.length&&state.b1Static&&state.b1Static.account){
      var a1=state.b1Static.account;
      baseList=[{
        slot:'ACCT1_X16_THERM_LIVE',slot_num:1,school_id:'OURS_X16_THERM_LIVE',
        name_zh:'⚔️ 现役冻结量化 · X16_THERM',cadence_zh:'每日盘后 5 因子风控',
        status:'FROZEN_LIVE_BENCHMARK',status_zh:'🔒 1号主户冻结运行中',
        account_id:a1.account_id||'PA3FUT9ER',initial_equity_usd:50000,
        equity_usd:a1.equity,cash_usd:a1.cash,buying_power_usd:a1.buying_power,
        return_pct:a1.return_pct,positions_count:(state.b1Static.positions||[]).length,
        positions:state.b1Static.positions||[],recent_orders:state.b1Static.recent_orders||[],
        hist_10y_cagr_pct:13.6,hist_10y_sharpe:1.157
      }];
    }
    var cfMap={};
    if(state.cfLive&&Array.isArray(state.cfLive.accounts)){
      state.cfLive.accounts.forEach(function(ca){
        if(ca&&ca.slot_num) cfMap[Number(ca.slot_num)]=ca;
      });
    }
    return baseList.map(function(base){
      var merged=Object.assign({},base);
      // Enrich Account #1 from broker_paper.json for full positions/orders/stops even before CF secrets are added
      if(Number(merged.slot_num)===1&&state.b1Static&&state.b1Static.account){
        var b1a=state.b1Static.account;
        merged.account_id=b1a.account_id||merged.account_id;
        merged.equity_usd=b1a.equity!==undefined?b1a.equity:merged.equity_usd;
        merged.cash_usd=b1a.cash!==undefined?b1a.cash:merged.cash_usd;
        merged.buying_power_usd=b1a.buying_power!==undefined?b1a.buying_power:merged.buying_power_usd;
        merged.return_pct=b1a.return_pct!==undefined?b1a.return_pct:merged.return_pct;
        if(Array.isArray(state.b1Static.positions)&&state.b1Static.positions.length) merged.positions=state.b1Static.positions;
        if(Array.isArray(state.b1Static.recent_orders)&&state.b1Static.recent_orders.length) merged.recent_orders=state.b1Static.recent_orders;
        merged.positions_count=(merged.positions||[]).length;
        merged._data_source='github_static';
        merged._synced_at=state.b1Static.generated_at||'';
      }else{
        merged._data_source='github_static';
        merged._synced_at=(state.arenaStatic&&state.arenaStatic.generated_at)||'';
      }
      var ca=cfMap[Number(merged.slot_num)];
      if(ca&&(ca.status==='CONNECTED_LIVE'||ca.status==='FROZEN_LIVE_BENCHMARK')&&ca.equity_usd!==null&&ca.equity_usd!==undefined){
        merged.account_id=ca.account_id||merged.account_id;
        merged.equity_usd=ca.equity_usd;
        merged.cash_usd=ca.cash_usd;
        merged.buying_power_usd=ca.buying_power_usd;
        merged.cash_pct=ca.cash_pct;
        merged.return_pct=ca.return_pct;
        merged.positions=ca.positions||[];
        merged.positions_count=merged.positions.length;
        merged.open_orders=ca.open_orders||[];
        merged.recent_orders=ca.recent_orders||[];
        merged.status_zh=ca.status_zh||merged.status_zh;
        merged._data_source='cf_live';
        merged._synced_at=state.cfLive.generated_at||'';
      }
      return merged;
    });
  }

  function renderReconcileAndGates(){
    if(state.activeSlotNum!==1) return;
    // OOS Readiness Gates
    var gEl=document.getElementById('brokerOosGatesBar');
    var aud=state.reconcileAud;
    if(gEl&&aud){
      var rh=aud.rolling_health||{};
      var g=aud.live_readiness_gates||{};
      var sess=Number(rh.sessions_tracked||0);
      var maxD=rh.max_abs_equity_diff_pct!==null&&rh.max_abs_equity_diff_pct!==undefined?Number(rh.max_abs_equity_diff_pct):null;
      var avgS=rh.mean_slippage_bps!==null&&rh.mean_slippage_bps!==undefined?Number(rh.mean_slippage_bps):(aud.weighted_slippage_bps!==null&&aud.weighted_slippage_bps!==undefined?Number(aud.weighted_slippage_bps):null);
      var pill=function(ok,lbl){
        return '<span style="padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;background:'+(ok?'#dcfce7':'#fef3c7')+';color:'+(ok?'#166534':'#92400e')+'">'+(ok?'✅ ':'⏳ ')+esc(lbl)+'</span>';
      };
      var allOk=!!g.ready_for_real_money;
      gEl.innerHTML='<div style="padding:8px 14px;background:#ffffff;border-top:1px solid #eef2f6;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:11.5px;color:#334155">'
        +'<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap"><strong>🎯 样本外实盘放行门控（live_readiness_gates）</strong>'
        +pill(!!g.min_20_sessions_tracked,'OOS 追踪 '+sess+'/20 交易日')
        +pill(!!g.max_drift_under_1pct,'最大漂移 '+(maxD!==null?maxD.toFixed(2)+'%':'—')+' (<1.0%)')
        +pill(!!g.mean_slippage_under_30bps,'平均滑点 '+(avgS!==null?(avgS>=0?'+':'')+avgS.toFixed(1)+' bps':'—')+' (<30bps)')
        +'</div>'
        +'<span style="font-size:11px;font-weight:700;color:'+(allOk?'#166534':'#64748b')+'">'+(allOk?'✅ 全部门控通过（可评估小资金上线）':'🔒 X16_THERM 参数冻结验证中')+'</span>'
        +'</div>';
    }
    // Dual-Curve SVG
    var box=document.getElementById('brokerDualCurveBox');
    var h=state.dualHist;
    var pts=(h&&Array.isArray(h.points))?h.points.filter(function(p){return p&&p.date&&Number(p.broker_equity)>0&&Number(p.csv_equity)>0;}):[];
    if(box&&pts.length>=2){
      var vals=[];
      pts.forEach(function(p){vals.push(Number(p.csv_equity),Number(p.broker_equity));});
      var mn=Math.min.apply(null,vals), mx=Math.max.apply(null,vals);
      var pad=Math.max(50,(mx-mn)*0.20);
      mn-=pad; mx+=pad;
      var W=640, H=110, pl=56, pr=14, pt=12, pb=22, pw=W-pl-pr, ph=H-pt-pb;
      var xOf=function(i){return pl+(pts.length===1?pw/2:(i/(pts.length-1))*pw);};
      var yOf=function(v){return pt+ph-((v-mn)/(mx-mn))*ph;};
      var pathFor=function(key){return pts.map(function(p,i){return (i===0?'M':'L')+xOf(i).toFixed(1)+','+yOf(Number(p[key])).toFixed(1);}).join(' ');};
      var maxDrift=pts.reduce(function(a,p){return Math.max(a,Math.abs(Number(p.equity_diff_pct||0)));},0);
      var svg='<svg viewBox="0 0 '+W+' '+H+'" style="width:100%;height:110px;display:block">'
        +'<line x1="'+pl+'" y1="'+pt+'" x2="'+(W-pr)+'" y2="'+pt+'" stroke="#e2e8f0" stroke-dasharray="3,3"/>'
        +'<line x1="'+pl+'" y1="'+(pt+ph)+'" x2="'+(W-pr)+'" y2="'+(pt+ph)+'" stroke="#cbd5e1"/>'
        +'<text x="'+(pl-6)+'" y="'+(pt+4)+'" text-anchor="end" font-size="9.5" fill="#64748b">$'+mx.toFixed(0)+'</text>'
        +'<text x="'+(pl-6)+'" y="'+(pt+ph+3)+'" text-anchor="end" font-size="9.5" fill="#64748b">$'+mn.toFixed(0)+'</text>'
        +'<text x="'+pl+'" y="'+(H-5)+'" font-size="9.5" fill="#64748b">'+esc(pts[0].date)+'</text>'
        +'<text x="'+(W-pr)+'" y="'+(H-5)+'" text-anchor="end" font-size="9.5" fill="#64748b">'+esc(pts[pts.length-1].date)+'</text>'
        +'<path d="'+pathFor('csv_equity')+'" fill="none" stroke="#2563eb" stroke-width="2.2"/>'
        +'<path d="'+pathFor('broker_equity')+'" fill="none" stroke="#10b981" stroke-width="2.2" stroke-dasharray="5,3"/>'
        +pts.map(function(p,i){return '<circle cx="'+xOf(i).toFixed(1)+'" cy="'+yOf(Number(p.csv_equity)).toFixed(1)+'" r="2.6" fill="#2563eb"/><circle cx="'+xOf(i).toFixed(1)+'" cy="'+yOf(Number(p.broker_equity)).toFixed(1)+'" r="2.6" fill="#10b981"/>';}).join('')
        +'</svg>';
      box.innerHTML='<div style="padding:10px 14px 12px;border-top:1px solid #e2e8f0;background:#ffffff">'
        +'<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:11px;color:#475569;margin-bottom:4px">'
        +'<div><strong>📈 双账本历史净值追踪曲线</strong> <span style="margin-left:8px"><i style="display:inline-block;width:10px;height:3px;background:#2563eb;vertical-align:middle;margin-right:3px"></i>CSV 理论账本</span> <span style="margin-left:8px"><i style="display:inline-block;width:10px;height:3px;background:#10b981;vertical-align:middle;margin-right:3px"></i>Alpaca 真实模拟盘</span></div>'
        +'<div>已连续追踪 <strong>'+pts.length+'</strong> 个交易日 · 最大净值偏差 <strong>'+maxDrift.toFixed(2)+'%</strong>（上线门槛 &lt; 1.0%）</div>'
        +'</div>'+svg+'</div>';
    }
    if(typeof window.__renderBrokerReconcile==='function') window.__renderBrokerReconcile();
  }

  function renderAll(){
    var rawAccts=getMergedAccounts();
    if(!rawAccts.length) return;
    var ranked=sortAccountsByReturn(rawAccts);
    // Dynamically default to Rank #1 (highest real-time return account!) unless the user explicitly clicked another tab
    if(!state.userPinned||state.activeSlotNum===null){
      state.activeSlotNum=Number(ranked[0].slot_num||1);
    }
    var activeIdx=ranked.findIndex(function(a){return Number(a.slot_num)===Number(state.activeSlotNum);});
    if(activeIdx<0){activeIdx=0; state.activeSlotNum=Number(ranked[0].slot_num||1);}
    var active=ranked[activeIdx];

    // Sync TOP Active Strategy Control Panel & Top Dynamic 6-Account Switcher Bar!
    var medalsTop=['🥇','🥈','🥉'];
    var topBar=document.getElementById('momTopAcctBar');
    if(topBar){
      topBar.innerHTML='<div style="display:flex;gap:6px;flex-wrap:wrap;padding:8px 12px;border-radius:10px;background:#f8fafc;border:1px solid #e2e8f0;align-items:center">'
        +'<span style="font-size:11.5px;font-weight:800;color:#0f172a;margin-right:2px">🏆 6模拟户实时收益排行（动态第1置顶 · 点击切换）:</span>'
        +ranked.map(function(a,idx){
          var sn=Number(a.slot_num);
          var isSel=(sn===state.activeSlotNum);
          var sm=SLOT_META[a.slot]||{short:'#'+sn,col:'#334155'};
          var rv=Number(a.return_pct||0);
          var isCf=(a._data_source==='cf_live');
          var bg=isSel?sm.col:'#ffffff';
          var fg=isSel?'#ffffff':'#334155';
          var bd=isSel?sm.col:(idx===0?'#f59e0b':'#cbd5e1');
          return '<button type="button" data-top-acct-tab="'+sn+'" style="cursor:pointer;padding:4px 10px;border-radius:999px;border:'+(idx===0&&!isSel?'1.5px':'1px')+' solid '+bd+';background:'+bg+';color:'+fg+';font-size:11.5px;font-weight:700;display:inline-flex;align-items:center;gap:4px">'
            +'<span>'+(medalsTop[idx]||('#'+(idx+1)))+'</span>'
            +esc(sm.short)
            +' <span style="font-size:10.5px;opacity:'+(isSel?'0.95':'0.85')+'">('+(rv>=0?'+':'')+rv.toFixed(2)+'%)</span>'
            +(isCf?'<span title="Cloudflare 实时直连" style="font-size:9px">⚡</span>':'')
            +'</button>';
        }).join('')
        +(activeIdx>0?'<button type="button" id="momJumpTopWinnerBtn" style="cursor:pointer;margin-left:auto;padding:3px 9px;border-radius:999px;border:1px solid #f59e0b;background:#fffbeb;color:#92400e;font-size:11px;font-weight:700">👑 回到最高收益</button>':'')
        +'</div>';
      topBar.querySelectorAll('[data-top-acct-tab]').forEach(function(btn){
        btn.addEventListener('click',function(){
          state.activeSlotNum=Number(btn.getAttribute('data-top-acct-tab'))||1;
          state.userPinned=true;
          renderAll();
        });
      });
      var jBtn=document.getElementById('momJumpTopWinnerBtn');
      if(jBtn){
        jBtn.addEventListener('click',function(){
          state.userPinned=false;
          state.activeSlotNum=Number(ranked[0].slot_num||1);
          renderAll();
        });
      }
    }

    window.__syncTopControlPanel=function(){
      if(Number(active.slot_num)===1){
        if(__momRawData) renderX16TopPanel(__momRawData,activeIdx,ranked.length);
      }else{
        renderNonX16TopPanel(active,activeIdx,state.histStatic);
      }
    };
    window.__syncTopControlPanel();
    var accts=ranked;

    var b1=state.b1Static||{};
    var grd=b1.guardrails||{};
    var ks=b1.kill_switch||{};
    var ksTrig=!!ks.triggered&&(state.activeSlotNum===1);
    var execPol=b1.execution_policy||{};
    var marketOpen=(state.cfLive&&state.cfLive.market_open!==null&&state.cfLive.market_open!==undefined)?!!state.cfLive.market_open:!!b1.market_open;
    var mktBadge=marketOpen?'<span class="mom-pill" style="background:#dcfce7;color:#166534">● 美股开盘中</span>':'<span class="mom-pill" style="background:#f1f5f9;color:#475569">● 休市只读</span>';

    var cfLiveCnt=(state.cfLive&&Number(state.cfLive.live_count||0))||0;
    var cfBadge='';
    if(state.cfState==='live'&&cfLiveCnt>0){
      cfBadge='<span class="mom-pill" style="background:#dcfce7;color:#166534" title="通过 Cloudflare Worker 直连 Alpaca 只读 API，零 AI Token、零 Git 提交">⚡ CF 实时直连 ('+cfLiveCnt+'/6 户 · '+(marketOpen?'每60秒':'每15分')+')</span>';
    }else if(state.cfState==='awaiting'||(state.cfState==='live'&&cfLiveCnt===0)){
      cfBadge='<span class="mom-pill" style="background:#fef3c7;color:#92400e" title="Cloudflare Worker 已上线，在 Cloudflare 填入 PK 密钥即可自动切换为实时刷新">⏳ CF 待填密钥 · 当前用 GitHub 快照</span>';
    }else if(state.cfState==='loading'){
      cfBadge='<span class="mom-pill" style="background:#eff6ff;color:#1d4ed8">⏳ 正在连接 CF 实时接口…</span>';
    }else{
      cfBadge='<span class="mom-pill" style="background:#f1f5f9;color:#475569">📄 GitHub 静态快照</span>';
    }

    var ret=Number(active.return_pct||0);
    var rcol=ret>=0?'#b91c1c':'#166534';
    var eqVal=Number(active.equity_usd||active.initial_equity_usd||50000);
    var cashVal=Number(active.cash_usd!==null&&active.cash_usd!==undefined?active.cash_usd:0);
    var bpVal=Number(active.buying_power_usd!==null&&active.buying_power_usd!==undefined?active.buying_power_usd:cashVal);
    var isAcct1=(state.activeSlotNum===1);
    var spyTxt=grd.spy_change_pct!==null&&grd.spy_change_pct!==undefined?((grd.spy_change_pct>=0?'+':'')+Number(grd.spy_change_pct).toFixed(2)+'%'):'—';
    var vixTxt=grd.vix_level!==null&&grd.vix_level!==undefined?Number(grd.vix_level).toFixed(1):'—';
    var syncTxt=esc((active._synced_at||b1.generated_at||'').replace('T',' ').slice(0,19))+' UTC';

    // 6-Account Interactive Switcher Bar (dynamically ranked by highest live return FIRST!)
    var tabsHtml='<div style="display:flex;gap:6px;flex-wrap:wrap;padding:8px 14px;background:#f8fafc;border-bottom:1px solid #e2e8f0;align-items:center">'
      +'<span style="font-size:11px;font-weight:700;color:#64748b;margin-right:2px">按实时收益排行切换:</span>'
      +accts.map(function(a,idx){
        var sn=Number(a.slot_num);
        var isSel=(sn===state.activeSlotNum);
        var sm=SLOT_META[a.slot]||{short:'#'+sn,col:'#334155'};
        var rv=Number(a.return_pct||0);
        var isCf=(a._data_source==='cf_live');
        var bg=isSel?sm.col:'#ffffff';
        var fg=isSel?'#ffffff':'#334155';
        var bd=isSel?sm.col:(idx===0?'#f59e0b':'#cbd5e1');
        return '<button type="button" data-acct-tab="'+sn+'" style="cursor:pointer;padding:4px 10px;border-radius:999px;border:1px solid '+bd+';background:'+bg+';color:'+fg+';font-size:11.5px;font-weight:700;display:inline-flex;align-items:center;gap:5px">'
          +'<span>'+(medalsTop[idx]||('#'+(idx+1)))+'</span>'
          +esc(sm.short)
          +' <span style="font-size:10.5px;opacity:'+(isSel?'0.95':'0.8')+'">('+(rv>=0?'+':'')+rv.toFixed(2)+'%)</span>'
          +(isCf?'<span title="Cloudflare 实时直连" style="font-size:9px">⚡</span>':'')
          +'</button>';
      }).join('')
      +'</div>';

    var html='<div style="border:1px solid '+(ksTrig?'#fca5a5':'#cbd5e1')+';border-radius:12px;background:#ffffff;overflow:hidden">'
      +'<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:10px 14px;background:linear-gradient(90deg,'+(ksTrig?'#fef2f2,#fee2e2':'#f8fafc,#eff6ff')+');border-bottom:1px solid #e2e8f0">'
      +'<div><strong style="font-size:13.5px;color:#0f172a">🏦 真实券商模拟盘实况 · 账户 #'+esc(active.slot_num)+' '+esc(active.name_zh)+'</strong> '
      +'<span style="font-size:11px;color:#64748b">账号 '+esc(active.account_id||'—')+' · '+esc(active.cadence_zh||'物理隔离 · 仅整数股')+'</span></div>'
      +'<div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">'+mktBadge+cfBadge
      +'<button type="button" id="cfLiveRefreshBtn" style="cursor:pointer;padding:2px 9px;border-radius:999px;border:1px solid #93c5fd;background:#eff6ff;color:#1d4ed8;font-size:11px;font-weight:700">🔄 立即刷新</button>'
      +'<span style="font-size:11px;color:#64748b">同步 '+syncTxt+'</span></div>'
      +'</div>'
      +tabsHtml
      +(ksTrig?'<div style="padding:8px 14px;background:#fef2f2;border-bottom:1px solid #fecaca;color:#991b1b;font-size:12px;font-weight:700">🚨 Kill Switch 已中止全部新单：'+esc((ks.reasons||[]).join(' | '))+'</div>':'')
      +'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;padding:12px 14px;border-bottom:1px solid #f1f5f9;font-size:12px">'
      +'<div><div style="color:#64748b">券商净值</div><div style="font-size:16px;font-weight:800;color:#0f172a">'+money(eqVal)+'</div></div>'
      +'<div><div style="color:#64748b">累计收益率</div><div style="font-size:16px;font-weight:800;color:'+rcol+'">'+(ret>=0?'+':'')+ret.toFixed(2)+'%</div></div>'
      +'<div><div style="color:#64748b">可用现金 / 购买力</div><div style="font-size:15px;font-weight:800;color:#0f172a">'+money(cashVal)+'</div><div style="font-size:10.5px;color:#64748b">Buying Power '+money(bpVal)+'</div></div>'
      +'<div><div style="color:#64748b">券商端 GTC 硬止损与风控</div>'
      +(isAcct1
        ?'<div style="font-size:12px;font-weight:700;color:#334155">SPY '+spyTxt+' · VIX '+vixTxt+'</div><div style="font-size:11px;color:#64748b">避开前'+(execPol.open_avoid_minutes||5)+'分 · 个股 -15% / 非现金ETF -10% GTC</div>'
        :'<div style="font-size:12px;font-weight:700;color:#334155">独立纸盘 · 1.0x 整数股</div><div style="font-size:11px;color:#64748b">个股自动挂 Alpaca -15% GTC 硬止损 · SPY≤-3%暂停买</div>')
      +'</div></div>';

    var pos=Array.isArray(active.positions)?active.positions:[];
    if(pos.length){
      var CASH_EX={SHY:1,SGOV:1,BIL:1,SHV:1};
      html+='<div style="padding:10px 14px;overflow-x:auto"><table class="mom-tbl"><thead><tr><th>券商持仓 ('+pos.length+' 只)</th><th>股数</th><th>均价</th><th>现价</th><th>市值</th><th>占比</th><th>浮盈亏</th><th>券商 GTC 硬止损 / 安全垫</th></tr></thead><tbody>'
        +pos.map(function(p){
          var pl=Number(p.unrealized_pl||0);
          var plpc=Number(p.unrealized_plpc!==undefined?p.unrealized_plpc:(p.unrealized_plpc_pct||0));
          var pc=plpc>=0?'#b91c1c':'#166534';
          var curPx=Number(p.current_price!==undefined?p.current_price:(p.price||0));
          var avgPx=Number(p.avg_entry_price!==undefined?p.avg_entry_price:(p.avg_entry||curPx));
          var symU=String(p.symbol||'').toUpperCase();
          var stpHtml='';
          if(p.open_stop_price!==null&&p.open_stop_price!==undefined&&Number(p.open_stop_price)>0){
            var cush=p.stop_cushion_pct!==null&&p.stop_cushion_pct!==undefined?Number(p.stop_cushion_pct):null;
            var cCol=cush!==null&&cush<=3?'#dc2626':'#166534';
            stpHtml='<span style="color:'+cCol+';font-weight:700">🛡 '+money(p.open_stop_price)+'</span>'
              +(cush!==null?' <span style="font-size:10.5px;color:#64748b">(垫 '+(cush>=0?'+':'')+cush.toFixed(1)+'%)</span>':'');
          }else if(p.is_cash_proxy||CASH_EX[symU]){
            stpHtml='<span style="color:#64748b;font-size:11px">现金短债(免止损)</span>';
          }else{
            var pctLbl=(isAcct1&&p.is_etf)?'-10%':'-15%';
            var estPx=avgPx*((isAcct1&&p.is_etf)?0.90:0.85);
            stpHtml='<span style="color:#d97706;font-size:11px;font-weight:700" title="下次执行或同步时自动在 Alpaca 补挂 GTC 硬止损单">⏳ 待挂 '+(estPx>0?money(estPx):'')+' ('+pctLbl+')</span>';
          }
          var plTxt=(p.unrealized_pl!==undefined&&p.unrealized_pl!==null)?((pl>=0?'+':'')+money(pl)+' ('+(plpc>=0?'+':'')+plpc.toFixed(2)+'%)'):((plpc>=0?'+':'')+plpc.toFixed(2)+'%');
          return '<tr><td><strong>'+esc(p.symbol)+'</strong>'+(p.is_etf?' <span style="font-size:10px;color:#64748b">ETF</span>':'')+'</td><td>'+esc(p.qty)+'</td><td>'+(avgPx>0?money(avgPx):'—')+'</td><td>'+money(curPx)+'</td><td style="font-weight:700">'+money(p.market_value)+'</td><td>'+Number(p.weight_pct||0).toFixed(1)+'%</td><td style="color:'+pc+';font-weight:700">'+plTxt+'</td><td>'+stpHtml+'</td></tr>';
        }).join('')
        +'</tbody></table></div>';
    }else{
      var tgtArr=Array.isArray(active.target_top5)?active.target_top5:[];
      html+='<div style="padding:12px 14px;font-size:12px;color:#475569;border-bottom:1px solid #f1f5f9">💵 当前 100% 现金待建仓 · 目标前 5 标的：<strong>'+(tgtArr.length?tgtArr.map(esc).join(' · '):'等待开盘 09:40 ET 首次建仓')+'</strong></div>';
    }

    var ords=(Array.isArray(active.recent_orders)?active.recent_orders:[]).slice(0,12);
    if(ords.length){
      html+='<div style="padding:0 14px 12px;overflow-x:auto"><div style="font-size:11.5px;font-weight:700;color:#475569;margin:4px 0 6px">最近券商委托与成交记录 ('+ords.length+' 笔)</div><table class="mom-tbl"><thead><tr><th>时间 (UTC)</th><th>方向</th><th>代码</th><th>类型</th><th>成交/委托</th><th>限价/止损</th><th>成交均价</th><th>状态</th></tr></thead><tbody>'
        +ords.map(function(o){
          var pxTxt=o.limit_price?('限 '+money(o.limit_price)):(o.stop_price?('止 '+money(o.stop_price)):'—');
          return '<tr><td>'+esc((o.created_at||'').replace('T',' ').slice(0,16))+'</td><td>'+sideBadge(o.side)+'</td><td><strong>'+esc(o.symbol)+'</strong></td><td>'+esc(o.order_type)+'</td><td>'+esc(o.filled_qty)+'/'+esc(o.qty)+'</td><td>'+pxTxt+'</td><td>'+(o.filled_avg_price?money(o.filled_avg_price):'—')+'</td><td><span style="font-size:11px;font-weight:700;color:#334155">'+esc(o.status)+'</span></td></tr>';
        }).join('')
        +'</tbody></table></div>';
    }else{
      html+='<div style="padding:8px 14px 12px;font-size:11.5px;color:#64748b">📋 该账户暂无历史委托记录（首次 09:40 ET 建仓或接入 Cloudflare 实时密钥后将自动显示全部买卖与 GTC 止损委托）。</div>';
    }

    if(isAcct1){
      html+='<div id="brokerReconcileBar"></div><div id="brokerOosGatesBar"></div><div id="brokerDualCurveBox"></div>';
    }else{
      html+='<div style="padding:8px 14px;background:#f8fafc;border-top:1px solid #e2e8f0;font-size:11.5px;color:#475569">'
        +'ℹ️ <strong>'+esc(active.name_zh)+'</strong> · '+esc(active.role_zh||active.execution_note_zh||'')
        +'（10Y 历史年化 +'+Number(active.hist_10y_cagr_pct||0).toFixed(1)+'% · 夏普 '+Number(active.hist_10y_sharpe||0).toFixed(3)+'）</div>';
    }
    html+='</div><div id="brokerMultiAccountsBox" style="margin-top:12px"></div>';
    el.innerHTML=html;

    // Bind 6-Account Tab Switchers & Live Refresh Button
    el.querySelectorAll('[data-acct-tab]').forEach(function(btn){
      btn.addEventListener('click',function(){
        state.activeSlotNum=Number(btn.getAttribute('data-acct-tab'))||1;
        state.userPinned=true;
        renderAll();
      });
    });
    var refBtn=document.getElementById('cfLiveRefreshBtn');
    if(refBtn){
      refBtn.addEventListener('click',function(){
        refBtn.textContent='⏳ 刷新中…';
        fetchCfLive(true);
      });
    }

    if(isAcct1){
      window.__brokerLiveSummary={
        equity:eqVal,cash:cashVal,return_pct:ret,positions:pos
      };
      window.__renderBrokerReconcile=function(){
        var bar=document.getElementById('brokerReconcileBar');
        var m=window.__momLiveSummary, br=window.__brokerLiveSummary;
        if(!bar||!m||!br) return;
        var eqDiff=br.equity-m.equity;
        var eqDiffPct=m.equity>0?(eqDiff/m.equity*100):0;
        var csvPos=m.positions||[];
        var brPos=br.positions||[];
        var csvMap={};
        csvPos.forEach(function(x){if(x&&x.ticker) csvMap[String(x.ticker).toUpperCase()]=x;});
        var slipParts=[];
        brPos.forEach(function(bp){
          var sym=String(bp.symbol||'').toUpperCase();
          var cp=csvMap[sym];
          if(cp&&Number(cp.entry_price)>0&&Number(bp.avg_entry_price)>0){
            var bps=(Number(bp.avg_entry_price)/Number(cp.entry_price)-1)*10000;
            slipParts.push(sym+' '+(bps>=0?'+':'')+bps.toFixed(1)+' bps');
          }
        });
        var posSync=(csvPos.length===brPos.length);
        var slipTxt=slipParts.length?slipParts.join(' · '):(csvPos.length===0&&brPos.length>0?'CSV 待今晚收盘对账入库（Alpaca 已盘中先行成交）':'暂无重叠持仓可比对');
        var badge=posSync
          ?'<span style="padding:2px 8px;border-radius:999px;background:#dcfce7;color:#166534;font-weight:700;font-size:11px">✅ 持仓标的已对齐 ('+brPos.length+' 只)</span>'
          :'<span style="padding:2px 8px;border-radius:999px;background:#fef3c7;color:#92400e;font-weight:700;font-size:11px">⏳ 结算时差：CSV '+csvPos.length+' 只 vs Alpaca '+brPos.length+' 只</span>';
        bar.innerHTML='<div style="padding:9px 14px;background:#f8fafc;border-top:1px solid #e2e8f0;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;font-size:11.5px;color:#334155">'
          +'<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap"><strong>⚖️ CSV 理论账本 vs Alpaca 券商对账</strong>'+badge+'</div>'
          +'<div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">'
          +'<span>净值差：<strong style="color:'+(Math.abs(eqDiffPct)<=1?'#0f172a':'#b45309')+'">'+(eqDiff>=0?'+':'')+money(eqDiff)+' ('+(eqDiffPct>=0?'+':'')+eqDiffPct.toFixed(2)+'%)</strong></span>'
          +'<span>成交滑点：<strong>'+esc(slipTxt)+'</strong></span>'
          +'</div></div>';
      };
      renderReconcileAndGates();
    }

    // Render 6-Account Arena Leaderboard & Comparison Curve below (using live merged numbers!)
    renderMultiArena(accts);
  }

  function renderMultiArena(accts){
    var mBox=document.getElementById('brokerMultiAccountsBox');
    if(!mBox||!accts.length) return;
    var hist=Array.isArray(state.histStatic)?state.histStatic:[];
    var ma=state.arenaStatic||{};
    var liveCnt=accts.filter(function(a){return a.status==='CONNECTED_LIVE'||a.status==='FROZEN_LIVE_BENCHMARK';}).length;
    var a1=accts.find(function(x){return Number(x.slot_num)===1;})||accts[0];
    var a1Ret=Number(a1&&a1.return_pct||0);
    var ranked=sortAccountsByReturn(accts);
    var maxAbsRet=Math.max(1.5, ranked.reduce(function(m,a){return Math.max(m,Math.abs(Number(a.return_pct||0)));},0));
    var medals=['🥇','🥈','🥉'];
    var compRows=ranked.map(function(a,idx){
      var retV=Number(a.return_pct||0);
      var eqV=Number(a.equity_usd||a.initial_equity_usd||50000);
      var initV=Number(a.initial_equity_usd||50000);
      var pnlV=eqV-initV;
      var spread=retV-a1Ret;
      var retCol=retV>0?'#b91c1c':(retV<0?'#166534':'#475569');
      var barCol=retV>0?'#dc2626':(retV<0?'#16a34a':'#94a3b8');
      var barW=Math.max(retV===0?3:8, Math.min(100, Math.abs(retV)/maxAbsRet*100));
      var sm=SLOT_META[a.slot]||{col:'#334155'};
      var spreadTxt=(Number(a.slot_num)===1)?'基准 (0.00%)':((spread>=0?'+':'')+spread.toFixed(2)+'%');
      var spreadCol=(Number(a.slot_num)===1)?'#64748b':(spread>=0?'#b91c1c':'#166534');
      var isSel=(Number(a.slot_num)===state.activeSlotNum);
      return '<tr data-jump-acct="'+esc(a.slot_num)+'" style="cursor:pointer;'+(isSel?'background:#eff6ff;':'')+'" title="点击在上方查看该账户完整持仓、GTC 止损与买卖明细">'
        +'<td><span style="margin-right:4px">'+(medals[idx]||('#'+(idx+1)))+'</span><i style="display:inline-block;width:8px;height:8px;border-radius:999px;background:'+sm.col+';margin-right:5px;vertical-align:middle"></i><strong>'+esc(a.name_zh)+'</strong> <span style="font-size:10.5px;color:#64748b">('+esc(a.account_id||'—')+')</span>'+(a._data_source==='cf_live'?' <span style="font-size:10px;color:#166534;font-weight:700">⚡实时</span>':'')+'</td>'
        +'<td style="font-weight:700">'+money(eqV)+'</td>'
        +'<td style="min-width:155px"><div style="display:flex;align-items:center;gap:6px"><span style="font-weight:800;color:'+retCol+';min-width:54px">'+(retV>=0?'+':'')+retV.toFixed(2)+'%</span><div style="flex:1;height:7px;background:#e2e8f0;border-radius:999px;overflow:hidden"><div style="width:'+barW.toFixed(1)+'%;height:100%;background:'+barCol+';border-radius:999px"></div></div></div></td>'
        +'<td style="color:'+retCol+';font-weight:700">'+(pnlV>=0?'+':'')+money(pnlV)+'</td>'
        +'<td style="color:'+spreadCol+';font-weight:700">'+spreadTxt+'</td>'
        +'<td style="font-size:11px;color:#475569">+'+Number(a.hist_10y_cagr_pct||0).toFixed(1)+'% · SR '+Number(a.hist_10y_sharpe||0).toFixed(2)+'</td>'
        +'</tr>';
    }).join('');

    var pts=hist.filter(function(p){return p&&p.date;});
    if(!pts.length){
      var p0={date:ma.asof_date||'Today'};
      accts.forEach(function(a){p0[a.slot+'_ret_pct']=Number(a.return_pct||0);});
      pts=[p0];
    }
    var keys=accts.map(function(a){return a.slot;}).filter(function(k){return !!SLOT_META[k];});
    if(!keys.length) keys=['ACCT1_X16_THERM_LIVE','ACCT2_LYNCH_GARP','ACCT3_MUNGER_CANNIBAL'];
    var allVals=[0];
    pts.forEach(function(p){keys.forEach(function(k){var v=Number(p[k+'_ret_pct']); if(isFinite(v)) allVals.push(v);});});
    var mn=Math.min.apply(null,allVals), mx=Math.max.apply(null,allVals);
    var span=Math.max(1.6, mx-mn);
    var pad=span*0.25;
    mn=Math.min(mn-pad,-0.8); mx=Math.max(mx+pad,0.8);
    var W=680, H=122, pl=48, pr=20, pt=14, pb=22, pw=W-pl-pr, ph=H-pt-pb;
    var xOf=function(i){return pts.length===1?(pl+pw*0.5):(pl+(i/(pts.length-1))*pw);};
    var yOf=function(v){return pt+ph-((v-mn)/(mx-mn))*ph;};
    var y0=yOf(0);
    var seriesSvg=keys.map(function(k){
      var col=SLOT_META[k].col;
      var coords=[];
      pts.forEach(function(p,i){
        var v=Number(p[k+'_ret_pct']);
        if(isFinite(v)) coords.push({x:xOf(i),y:yOf(v),v:v});
      });
      if(!coords.length) return '';
      var path=coords.length>1?('<path d="'+coords.map(function(c,i){return (i===0?'M':'L')+c.x.toFixed(1)+','+c.y.toFixed(1);}).join(' ')+'" fill="none" stroke="'+col+'" stroke-width="2.4"/>'):'';
      var dots=coords.map(function(c){return '<circle cx="'+c.x.toFixed(1)+'" cy="'+c.y.toFixed(1)+'" r="3.6" fill="'+col+'" stroke="#ffffff" stroke-width="1.2"/>';}).join('');
      return path+dots;
    }).join('');
    var singleDayHint=pts.length===1
      ? ('<text x="'+(pl+pw*0.5).toFixed(1)+'" y="'+(pt+12)+'" text-anchor="middle" font-size="10" fill="#64748b">起跑基准日 '+esc(pts[0].date)+'（'+accts.length+' 户均以 $50,000 同口径起跑，次日 16:15 ET 起自动连线对比）</text>')
      : '';
    var curveSvg='<svg viewBox="0 0 '+W+' '+H+'" style="width:100%;height:122px;display:block">'
      +'<line x1="'+pl+'" y1="'+y0.toFixed(1)+'" x2="'+(W-pr)+'" y2="'+y0.toFixed(1)+'" stroke="#94a3b8" stroke-dasharray="4,3"/>'
      +'<line x1="'+pl+'" y1="'+(pt+ph)+'" x2="'+(W-pr)+'" y2="'+(pt+ph)+'" stroke="#cbd5e1"/>'
      +'<text x="'+(pl-6)+'" y="'+(pt+4)+'" text-anchor="end" font-size="9.5" fill="#64748b">'+(mx>=0?'+':'')+mx.toFixed(1)+'%</text>'
      +'<text x="'+(pl-6)+'" y="'+(y0+3).toFixed(1)+'" text-anchor="end" font-size="9.5" fill="#475569">0.0%</text>'
      +'<text x="'+(pl-6)+'" y="'+(pt+ph+3)+'" text-anchor="end" font-size="9.5" fill="#64748b">'+(mn>=0?'+':'')+mn.toFixed(1)+'%</text>'
      +'<text x="'+pl+'" y="'+(H-5)+'" font-size="9.5" fill="#64748b">'+esc(pts[0].date)+'</text>'
      +(pts.length>1?'<text x="'+(W-pr)+'" y="'+(H-5)+'" text-anchor="end" font-size="9.5" fill="#64748b">'+esc(pts[pts.length-1].date)+'</text>':'')
      +singleDayHint+seriesSvg+'</svg>';

    var cardsHtml=ranked.map(function(a,idx){
      var isLive=(a.status==='CONNECTED_LIVE'||a.status==='FROZEN_LIVE_BENCHMARK');
      var isFrozen=(a.status==='FROZEN_LIVE_BENCHMARK');
      var isSel=(Number(a.slot_num)===state.activeSlotNum);
      var retV=Number(a.return_pct||0);
      var retCol=retV>0?'#b91c1c':(retV<0?'#166534':'#475569');
      var badgeBg=isFrozen?'#fef3c7':(isLive?'#dcfce7':'#f1f5f9');
      var badgeCol=isFrozen?'#92400e':(isLive?'#166534':'#475569');
      var eqStr=(a.equity_usd!==null&&a.equity_usd!==undefined)?money(a.equity_usd):'待联机';
      var posArr=Array.isArray(a.positions)?a.positions:[];
      var tgtArr=Array.isArray(a.target_top5)?a.target_top5:[];
      var subLine=posArr.length
        ? ('当前持仓 ('+posArr.length+'只)：'+posArr.slice(0,4).map(function(p){return esc(p.symbol)+' '+esc(p.qty)+'股';}).join(' · '))
        : ('全现金待首次建仓 · 前5目标：'+(tgtArr.length?tgtArr.map(esc).join(' · '):'—'));
      return '<div data-jump-acct="'+esc(a.slot_num)+'" style="cursor:pointer;border:'+(isSel?'2px solid #2563eb':(idx===0?'1.5px solid #f59e0b':'1px solid '+(isLive?'#cbd5e1':'#e2e8f0')))+';border-radius:10px;padding:10px 12px;background:'+(isSel?'#eff6ff':'#f8fafc')+';display:flex;flex-direction:column;gap:5px">'
        +'<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap">'
        +'<strong style="font-size:12.5px;color:#0f172a">'+(medals[idx]||('#'+(idx+1)))+' 账户 #'+esc(a.slot_num)+' · '+esc(a.name_zh)+'</strong>'
        +'<span style="padding:2px 7px;border-radius:999px;font-size:10.5px;font-weight:700;background:'+badgeBg+';color:'+badgeCol+'">'+esc(a.status_zh||a.status)+'</span>'
        +'</div>'
        +'<div style="display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap">'
        +'<span style="font-size:16px;font-weight:800;color:#0f172a">'+eqStr+' <span style="font-size:12px;font-weight:700;color:'+retCol+'">('+(retV>=0?'+':'')+retV.toFixed(2)+'%)</span></span>'
        +'<span style="font-size:11px;color:#64748b">账号 '+esc(a.account_id||'待配置')+' · '+esc(a.cadence_zh||'')+'</span>'
        +'</div>'
        +'<div style="font-size:11px;color:#475569">'+subLine+'</div>'
        +'<div style="font-size:10.5px;color:#1d4ed8;font-weight:600">'+(isSel?'✓ 正在上方展开详情':'点击查看完整持仓、止损与成交记录 →')+'</div>'
        +'</div>';
    }).join('');

    var syncStamp=(state.cfLive&&state.cfLive.live_count>0)?state.cfLive.generated_at:(ma.generated_at||'');
    mBox.innerHTML='<div style="border:1px solid #cbd5e1;border-radius:12px;background:#ffffff;overflow:hidden">'
      +'<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:10px 14px;background:linear-gradient(90deg,#f8fafc,#eef2ff);border-bottom:1px solid #e2e8f0">'
      +'<div><strong style="font-size:13px;color:#0f172a">🏦 多流派 '+accts.length+' 模拟账户实时收益率对比（'+liveCnt+'/'+accts.length+' 户联机 · 点击任意行切换上方详情）</strong>'
      +' <span style="font-size:11px;color:#64748b">同步 '+esc((syncStamp||'').replace('T',' ').slice(0,19))+' UTC</span></div>'
      +'<a href="strategy_lab.html?sa=alpaca3" style="font-size:11.5px;font-weight:700;color:#1d4ed8;text-decoration:none;padding:3px 10px;border-radius:999px;border:1px solid #bfdbfe;background:#eff6ff">查看完整'+accts.length+'账户明细 &amp; 流派对比 →</a>'
      +'</div>'
      +'<div style="padding:10px 14px 6px;overflow-x:auto"><table class="mom-tbl"><thead><tr><th>实时排名 &amp; 模拟账户</th><th>实时净值</th><th>累计收益率对比（红涨绿跌）</th><th>盈亏美元</th><th>相对1号主户超额</th><th>10Y 历史基准</th></tr></thead><tbody>'+compRows+'</tbody></table></div>'
      +'<div style="padding:8px 14px 10px;border-top:1px solid #eef2f6;background:#ffffff">'
      +'<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:11px;color:#475569;margin-bottom:4px">'
      +'<div><strong>📈 '+accts.length+' 模拟账户累计收益率走势对比</strong>'
      +keys.map(function(k){var sm=SLOT_META[k]; return ' <span style="margin-left:8px"><i style="display:inline-block;width:10px;height:3px;background:'+sm.col+';vertical-align:middle;margin-right:3px"></i>'+esc(sm.lbl)+'</span>';}).join('')+'</div>'
      +'<div>已连续记录 <strong>'+pts.length+'</strong> 个实盘交易日 · 每日 16:15 ET 自动追加</div>'
      +'</div>'+curveSvg+'</div>'
      +'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px;padding:10px 14px 12px;border-top:1px solid #eef2f6">'+cardsHtml+'</div>'
      +'</div>';

    mBox.querySelectorAll('[data-jump-acct]').forEach(function(node){
      node.addEventListener('click',function(){
        state.activeSlotNum=Number(node.getAttribute('data-jump-acct'))||1;
        state.userPinned=true;
        renderAll();
        try{var sec=document.getElementById('momStrategySec'); if(sec) sec.scrollIntoView({behavior:'smooth',block:'start'});}catch(_){}
      });
    });
  }

  function scheduleNextRefresh(){
    if(state.refreshTimer) clearTimeout(state.refreshTimer);
    var mOpen=!!(state.cfLive&&state.cfLive.market_open);
    var ms=mOpen?60000:900000; // 60s when US market is open; 15 min when closed
    state.refreshTimer=setTimeout(function(){fetchCfLive(false);},ms);
  }

  function fetchCfLive(forceFresh){
    var url=CF_LIVE_URL+(forceFresh?('?fresh=1&t='+Date.now()):('?t='+Math.floor(Date.now()/15000)));
    var ctrl=(typeof AbortController!=='undefined')?new AbortController():null;
    var to=ctrl?setTimeout(function(){try{ctrl.abort();}catch(_){}},6000):null;
    fetch(url,{cache:'no-store',signal:ctrl?ctrl.signal:undefined}).then(function(r){
      if(to) clearTimeout(to);
      return r.ok?r.json():null;
    }).then(function(d){
      if(d&&Array.isArray(d.accounts)){
        state.cfLive=d;
        state.cfState=Number(d.live_count||0)>0?'live':'awaiting';
      }else{
        state.cfState='offline';
      }
      renderAll();
      scheduleNextRefresh();
    }).catch(function(){
      if(to) clearTimeout(to);
      state.cfState='offline';
      renderAll();
      scheduleNextRefresh();
    });
  }

  // Initial parallel load of GitHub static baseline + reconcile/dual-curve + Cloudflare Worker live feed
  Promise.all([
    fetch('./dashboard/data/broker_paper.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).catch(function(){return null;}),
    fetch('./dashboard/data/multi_school_broker_arena.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).catch(function(){return null;}),
    fetch('./dashboard/data/multi_school_broker_history.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.ok?r.json():[];}).catch(function(){return [];}),
    fetch('./dashboard/data/reconcile_audit.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).catch(function(){return null;}),
    fetch('./dashboard/data/broker_paper_history.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).catch(function(){return null;})
  ]).then(function(res){
    state.b1Static=res[0];
    state.arenaStatic=res[1];
    state.histStatic=Array.isArray(res[2])?res[2]:[];
    state.reconcileAud=res[3];
    state.dualHist=res[4];
    renderAll();
    fetchCfLive(false);
  }).catch(function(){});
})();

// Automated Weekly Quant Health & Promotion-Gate Digest Card
fetch('./dashboard/data/weekly_digest.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).then(function(w){
  var el=document.getElementById('momWeeklyDigestBox');
  if(!el||!w) return;
  var p=w.promotion_gate||{};
  var r=w.reconcile||{};
  var s=w.standings||{};
  var pctFmt=function(v){return (v===null||v===undefined||!isFinite(Number(v)))?'—':((Number(v)>=0?'+':'')+Number(v).toFixed(2)+'%');};
  el.innerHTML='<details style="margin-top:10px;border:1px solid #e2e8f0;border-radius:12px;background:#ffffff;overflow:hidden">'
    +'<summary style="cursor:pointer;padding:10px 14px;background:#f8fafc;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:12.5px;font-weight:700;color:#0f172a;list-style:none">'
    +'<span>📋 每周量化健康体检卡 · 截至 '+esc(w.asof_date||'—')+'</span>'
    +'<span style="font-weight:600;font-size:11.5px;color:#475569">'+esc(s.active_id||'X16_THERM')+' '+pctFmt(s.active_ytd_pct!==undefined?s.active_ytd_pct:s.x15_ytd_pct)+' vs SPY '+pctFmt(s.spy_ytd_pct)+' · 对账 '+esc(r.health_status||'—')+' · 展开详情 ▾</span>'
    +'</summary>'
    +'<div style="padding:12px 14px;font-size:12px;color:#334155;border-top:1px solid #eef2f6">'
    +'<div style="margin-bottom:8px;line-height:1.6">'+esc(w.headline_zh||'')+'</div>'
    +'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px">'
    +'<div style="padding:8px 10px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0"><div style="font-size:10.5px;color:#64748b">2026 YTD 超额收益</div><div style="font-size:14px;font-weight:800;color:#166534;margin-top:2px">'+pctFmt(s.alpha_vs_spy_pct)+'</div><div style="font-size:10.5px;color:#64748b">'+esc(s.active_id||'X16_THERM')+' '+pctFmt(s.active_ytd_pct!==undefined?s.active_ytd_pct:s.x15_ytd_pct)+' vs SPY '+pctFmt(s.spy_ytd_pct)+'</div></div>'
    +'<div style="padding:8px 10px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0"><div style="font-size:10.5px;color:#64748b">'+esc(p.candidate_id||'X16_THERM_IBIT5')+' 影子观察</div><div style="font-size:14px;font-weight:800;color:#1d4ed8;margin-top:2px">第 '+esc(p.days_observed||0)+' / 90 天</div><div style="font-size:10.5px;color:#64748b">相对主策略 '+pctFmt(p.ytd_edge_pct)+'（需满 90 天评估）</div></div>'
    +'<div style="padding:8px 10px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0"><div style="font-size:10.5px;color:#64748b">双账本实盘放行门控</div><div style="font-size:14px;font-weight:800;color:#0f172a;margin-top:2px">'+esc(r.sessions_tracked||0)+' / 20 交易日</div><div style="font-size:10.5px;color:#64748b">最大偏差 '+Number(r.max_abs_diff_pct||0).toFixed(2)+'% · 滑点 '+(r.weighted_slippage_bps!==null&&r.weighted_slippage_bps!==undefined?Number(r.weighted_slippage_bps).toFixed(1)+' bps':'—')+'</div></div>'
    +'</div></div></details>';
}).catch(function(){});
})();
