(function(){
'use strict';
const groups={
  strategy:['momStrategySec','strategyLabLink'],
  race:[],
  stocks:[],
  macro:['marketIndicatorsCard','macroCard'],
  policy:[],
  news:['newsCard']
};
const legacyIds=['portfolioSec','oversoldCard','tradeCard'];
for(const id of ['dividendQualitySection','quantSec','stoppedCard','profitCard','skillSerenityCard','decisionInputsCard']){
  const n=document.getElementById(id); if(n) n.remove();
}
const gm=document.getElementById('gmBar'); if(gm) gm.style.display='none';
document.querySelectorAll('#runtimeStrip .rt-item').forEach(item=>{
  if(/EVOLVE/i.test(item.textContent||'')) item.remove();
});
const app=document.querySelector('.app'); if(!app) return;

// Compact top system runtime strip (replaces the sparse 4th System tab!)
const rtStrip=document.getElementById('runtimeStrip');
if(rtStrip){
  rtStrip.classList.add('compact-rt');
  app.parentNode.insertBefore(rtStrip,app);
}

const bar=document.createElement('nav');
bar.id='tabbar';
bar.style.cssText='position:sticky;top:0;z-index:999;display:flex;align-items:center;flex-wrap:wrap;gap:4px;padding:7px 10px;background:#0b1220;border-bottom:1px solid #243049;overflow-x:auto';
const labels={strategy:'⚡ 策略与模拟盘',race:'📈 33 策略赛马',stocks:'🔎 强股与聪明钱',macro:'🌍 宏观与行业',policy:'🏛️ 政策与央行',news:'📰 新闻与讲话'};
const panels={};
for(const k of Object.keys(groups)){
  const b=document.createElement('button');
  b.textContent=labels[k];
  b.dataset.tab=k;
  b.style.cssText='padding:5px 8px;border-radius:999px;border:1px solid #31415f;background:transparent;color:#cbd5e1;font-size:12px;font-weight:700;white-space:nowrap;cursor:pointer';
  b.onclick=()=>select(k);
  bar.appendChild(b);
  const panel=document.createElement('div');
  panel.id='tab-'+k;
  panel.className='tab-panel';
  panel.style.display='none';
  panels[k]=panel;
}
app.parentNode.insertBefore(bar,app);
for(const k of Object.keys(groups)) app.parentNode.insertBefore(panels[k],app.nextSibling);
function select(k){
  for(const [x,p] of Object.entries(panels)) p.style.display=x===k?'block':'none';
  bar.querySelectorAll('button').forEach(b=>{
    const on=b.dataset.tab===k;
    b.style.background=on?'#2563eb':'transparent';
    b.style.color=on?'#fff':'#cbd5e1';
  });
}
for(const [k,ids] of Object.entries(groups)){
  for(const id of ids){
    const n=document.getElementById(id);
    if(n){panels[k].appendChild(n); n.style.display='';}
  }
}

// 10-Second Daily Cockpit Action Brief right at the top of Tab 1 (⚡ 策略与模拟盘)
const briefSec=document.createElement('section');
briefSec.className='card sec';
briefSec.id='dailyActionBrief';
briefSec.style.cssText='padding:12px 14px;border-left:4px solid #2563eb';
briefSec.innerHTML='<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px"><strong style="font-size:13.5px;color:#0f172a">📌 今日 10 秒投资速览（Daily Cockpit Brief）</strong><span id="dailyBriefMeta" style="font-size:11px;color:#64748b">同步中…</span></div>'
  +'<div id="dailyBriefGrid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px;font-size:12px"><div style="color:#64748b">正在汇总今日策略动作、市场体制、宏观预警与近期催化…</div></div>';
if(panels.strategy){
  panels.strategy.insertBefore(briefSec,panels.strategy.firstChild);
}

// Streamline #strategyLabLink in Tab 1 into a sleek 1-row quick-action bar (avoiding overlap with Tab 2)
const labLinkEl=document.getElementById('strategyLabLink');
if(labLinkEl){
  const h2=labLinkEl.querySelector('.sec-h');
  const p=labLinkEl.querySelector('p');
  if(h2) h2.style.display='none';
  if(p) p.style.display='none';
  labLinkEl.style.padding='12px 14px';
}

// Mount Wall Street Crisis Radar + Sector Rotation + Kritzman AR inside 🌍 宏观与行业 (pure macro & sectors)
const riskRadarCard=document.createElement('section');
riskRadarCard.className='card sec';
riskRadarCard.id='macroRiskRadarCard';
riskRadarCard.innerHTML='<div class="sec-h"><h2>🚨 华尔街危机三合一预警仪（信用利差 · 收益率曲线 · VIX 期限结构）</h2><span class="sec-sub" id="macroRiskRadarSub">加载中…</span></div><div id="macroRiskRadarBody" style="font-size:12.5px;color:#64748b">加载危机领先指标…</div>';

const secRotCard=document.createElement('section');
secRotCard.className='card sec';
secRotCard.id='sectorRotationCard';
secRotCard.innerHTML='<div class="sec-h"><h2>📊 美股 10 大行业轮动热力图 &amp; Kritzman 吸收率</h2><span class="sec-sub" id="sectorRotSub">加载中…</span></div><div id="sectorRotBody" style="font-size:12.5px;color:#64748b">加载行业轮动数据…</div><div id="kritzmanArBox" style="margin-top:12px"></div>';

// Mount Evergreen Super-Theme Radar + S&P 500 Leaders + SEC Smart Money inside dedicated 🔎 强股与聪明钱 tab
const stCard=document.createElement('section');
stCard.className='card sec';
stCard.id='superthemeRadarCard';
stCard.innerHTML='<div class="sec-h"><h2>🔥 永恒超级主线雷达（零硬编码·自动发现各时代紧缺/景气周期 · 只读研究）</h2><span class="sec-sub" id="superthemeSub">加载中…</span></div><div id="superthemeBody" style="font-size:12.5px;color:#64748b">正在扫描全标普 500 行业集群广度 × 官方 SEC 财报加速…</div>';

const ldrCard=document.createElement('section');
ldrCard.className='card sec';
ldrCard.id='sp500LeadersCard';
ldrCard.innerHTML='<div class="sec-h"><h2>🔎 标普 500 龙头候选 &amp; 逆势强势股雷达（只读观察）</h2><span class="sec-sub" id="sp500LdrSub">加载中…</span></div><div id="sp500LdrBody" style="font-size:12.5px;color:#64748b">加载标普 500 成分股扫描…</div>';

const smCard=document.createElement('section');
smCard.className='card sec';
smCard.id='secSmartMoneyCard';
smCard.innerHTML='<div class="sec-h"><h2>🕵️ SEC 聪明钱雷达（顶级机构 13F 季报 &amp; 高管 Form 4 增减持）</h2><span class="sec-sub" id="secSmSub">加载中…</span></div><div id="secSmBody" style="font-size:12.5px;color:#64748b">加载 SEC EDGAR 官方公告…</div>';

if(panels.stocks){
  panels.stocks.insertBefore(stCard,panels.stocks.firstChild);
  panels.stocks.appendChild(ldrCard);
  panels.stocks.appendChild(smCard);
}

fetch('./dashboard/data/supertheme_radar.json?t='+Date.now(),{cache:'no-store'}).then(r=>r.ok?r.json():null).then(d=>{
  const sub=document.getElementById('superthemeSub'), body=document.getElementById('superthemeBody');
  if(!d||!body){ if(body) body.textContent='暂无超级主线雷达数据。'; return; }
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fPct=v=>(v===null||v===undefined||!isFinite(Number(v)))?'—':((Number(v)>0?'+':'')+Number(v).toFixed(1)+'%');
  const spy=d.spy_context||{};
  if(sub) sub.textContent=`截至 ${d.asof_date||'—'} · 零硬编码自动轮动 · SPY 63日 ${fPct(spy.r63_pct)} · 绝不干扰 X16_THERM 冻结实盘`;
  const secs=(d.leading_sectors||[]).slice(0,3).map((s,i)=>
    `<div style="flex:1;min-width:200px;padding:10px 12px;border-radius:10px;border:1px solid rgba(15,23,42,.10);background:#f8fafc">`
    +`<div style="font-size:11px;color:#64748b;font-weight:700">当前领涨主线 #${i+1}</div>`
    +`<div style="font-size:14px;font-weight:800;color:#0f172a;margin:3px 0">${esc(s.sector_zh)}</div>`
    +`<div style="font-size:12px;color:#334155">站上50日线广度 <strong>${s.breadth_sma50_pct}%</strong> · 63日跑赢SPY <strong style="color:${(s.median_rs63_vs_spy_pct||0)>=0?'#b91c1c':'#15803d'}">${fPct(s.median_rs63_vs_spy_pct)}</strong></div>`
    +`</div>`
  ).join('');
  const rows=(d.supertheme_leaders||[]).map(x=>
    `<tr>`
    +`<td><button type="button" class="xray-tk-btn" data-ticker="${esc(x.ticker)}" style="padding:2px 8px;border-radius:6px;border:1px solid #cbd5e1;background:#f1f5f9;color:#0f172a;font-weight:800;cursor:pointer" title="点击打开个股 X-Ray 研报">${esc(x.ticker)}</button></td>`
    +`<td>${esc(x.sector_zh)}</td>`
    +`<td style="text-align:right;font-weight:700">$${Number(x.price||0).toFixed(2)}</td>`
    +`<td style="text-align:right;font-weight:700;color:${(x.r63_pct||0)>=0?'#b91c1c':'#15803d'}">${fPct(x.r63_pct)}</td>`
    +`<td style="text-align:right;font-weight:700;color:${(x.rs63_vs_spy_pct||0)>=0?'#b91c1c':'#15803d'}">${fPct(x.rs63_vs_spy_pct)}</td>`
    +`<td style="text-align:right;font-weight:700;color:${(x.sec_sue_yoy_pct||0)>=0?'#b91c1c':'#64748b'}">${x.sec_sue_yoy_pct!==null&&x.sec_sue_yoy_pct!==undefined?fPct(x.sec_sue_yoy_pct):'GPA '+fPct(x.sec_gpa_pct)}</td>`
    +`<td style="text-align:right">${Number(x.vol_ratio_20_60||1).toFixed(2)}x</td>`
    +`<td><strong>${esc(x.stage_zh)}</strong> <span style="font-size:11px;color:#64748b">(距50线 ${fPct(x.dist_sma50_pct)})</span></td>`
    +`</tr>`
  ).join('');
  body.innerHTML=`<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:12px">${secs}</div>`
    +`<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12.5px"><thead><tr><th>代码(点开X-Ray)</th><th>自动识别主线行业</th><th style="text-align:right">现价</th><th style="text-align:right">63日涨幅</th><th style="text-align:right">相对SPY超额</th><th style="text-align:right">官方SEC财报增速</th><th style="text-align:right">量能比</th><th>当前位置提示（防追高）</th></tr></thead><tbody>`
    +(rows||'<tr><td colspan="8" style="padding:12px;color:#64748b">当前大盘防守期，暂无同时通过「领涨行业+SEC财报加速+站上50日线」的超级主线龙头。</td></tr>')
    +`</tbody></table></div>`
    +`<div style="margin-top:8px;font-size:11.5px;color:#64748b">💡 历史回溯实证（零硬编码）：该雷达 2017 自动捕获 MU/LRCX，2022 自动捕获能源紧缺 DVN/COP/OXY，2023 捕获 NVDA/SMCI/PLTR，2024 捕获 VRT/NRG，2025 捕获存储紧缺 STX/WDC。<strong>注意：纯机械追高回测回撤达 -34%，因此定位为「主观研究雷达」，建议只关注「🟢 均线附近蓄势」并结合产业供需逻辑，切勿盲目追高！</strong></div>`;
}).catch(()=>{});
if(panels.macro){
  panels.macro.insertBefore(secRotCard,panels.macro.firstChild);
  panels.macro.insertBefore(riskRadarCard,panels.macro.firstChild);
}

// Mount Catalyst Timeline + US Policy & Central Bank Radar inside 🏛️ 政策与央行 tab
const catCard=document.createElement('section');
catCard.className='card sec';
catCard.id='catalystTimelineCard';
catCard.innerHTML='<div class="sec-h"><h2>📅 未来 45 天市场催化时间轴（FOMC · 宏观 · 四巫日 OpEx · 核心财报）</h2><span class="sec-sub" id="catalystSub">加载中…</span></div><div id="catalystBody" style="font-size:12.5px;color:#64748b">加载近期催化日程…</div>';

const polCard=document.createElement('section');
polCard.className='card sec';
polCard.id='policyRadarCard';
polCard.innerHTML='<div class="sec-h"><h2>🏛️ 美国政策与央行雷达（美联储 · 白宫 · 财政 · 关税 · SEC）</h2><span class="sec-sub" id="policyRadarSub">加载中…</span></div><div id="policyRadarBody" style="font-size:12.5px;color:#64748b">加载官方政策动态…</div>';
if(panels.policy){
  panels.policy.appendChild(catCard);
  panels.policy.appendChild(polCard);
}

// =========================================================================
// TAB 2: Embedded Live 15-Strategy Shadow Race + Interactive SVG Equity Curve
// =========================================================================
const raceSec=document.createElement('section');
raceSec.className='card sec';
raceSec.id='embeddedRaceSec';
raceSec.innerHTML=''
  +'<div class="sec-h"><div><h2>📈 33 策略 2026 年内实时影子赛马</h2><div class="sec-sub" id="embRaceMeta" style="margin-top:3px">每日美股收盘自动追踪 · 含 X16_THERM（主策略）/ P38_M12_ELITE5_1X (新#1 1.684) / P38_M8_PURE_LONG_HRP (新#1纯多) / P29 / FUSION_D / P34 · 加载中…</div></div>'
  +'<div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">'
  +'<button type="button" class="emb-ctrl on" id="embModePct">收益率 %</button>'
  +'<button type="button" class="emb-ctrl" id="embModeNav">净值 $</button>'
  +'<button type="button" class="emb-ctrl" id="embCore">核心对比</button>'
  +'<button type="button" class="emb-ctrl" id="embAll">全选</button>'
  +'<a href="strategy_lab.html" class="emb-ctrl" style="text-decoration:none;background:#0f172a;color:#fff;border-color:#0f172a">20 年完整档案 →</a>'
  +'</div></div>'
  +'<div id="embPills" style="display:flex;flex-wrap:wrap;gap:6px;margin:10px 0"></div>'
  +'<div class="emb-chart-stage" id="embStage"><svg id="embSvg" viewBox="0 0 960 300" preserveAspectRatio="none"></svg><div class="emb-tip" id="embTip"></div></div>'
  +'<div style="overflow-x:auto;margin-top:14px"><table style="width:100%;border-collapse:collapse;font-size:12.5px">'
  +'<thead><tr><th>策略</th><th>定位</th><th>状态</th><th style="text-align:right">2026 YTD</th><th style="text-align:right">YTD 夏普</th><th style="text-align:right">最大回撤</th><th style="text-align:right">股 / ETF / 现金</th><th>当前前 5 持仓</th></tr></thead>'
  +'<tbody id="embRaceRows"><tr><td colspan="8">加载中…</td></tr></tbody></table></div>';
panels.race.appendChild(raceSec);

fetch('./dashboard/data/x11_shadow_race.json?t='+Date.now(),{cache:'no-store'}).then(r=>r.ok?r.json():null).then(r=>{
  if(!r||!r.strategies) return;
  const spy=r.spy_benchmark||{};
  const meta=document.getElementById('embRaceMeta');
  if(meta) meta.textContent=`截至 ${r.asof_date||'-'} · ${r.stock_universe_count||503} 只标普成分股 · 标普 SPY YTD ${spy.ytd_return_pct!==undefined?(spy.ytd_return_pct>=0?'+':'')+spy.ytd_return_pct+'%':'-'} (回撤 ${spy.ytd_mdd_pct??'-'}%)`;
  const rowsEl=document.getElementById('embRaceRows');
  if(rowsEl){
    rowsEl.innerHTML=r.strategies.map((s,idx)=>{
      const y=Number(s.ytd_return_pct||0), sh=Number(s.ytd_sharpe||0), md=Number(s.ytd_mdd_pct||0);
      const top=(s.top_holdings||[]).slice(0,4).map(h=>`${h.ticker} ${h.weight_pct}%`).join(', ');
      const mTag=s.is_margin_research?' <span style="display:inline-block;padding:1px 6px;border-radius:999px;font-size:10px;font-weight:700;background:#ffedd5;color:#9a3412;border:1px solid #fdba74;margin-left:4px">1.4x研究</span>':'';
      return `<tr class="${idx===0?'active':(s.is_margin_research?'margin-row':'')}"><td><strong>${idx===0?'🏆 ':''}${s.id}</strong>${mTag}</td><td style="color:#64748b">${s.role||''}</td><td><span class="mom-pill ${/BULL/i.test(s.regime)?'bull':'bear'}">${s.regime||''}</span></td><td style="text-align:right;font-weight:700;color:${y>=0?'#b91c1c':'#166534'}">${y>=0?'+':''}${y.toFixed(2)}%</td><td style="text-align:right;font-weight:700">${sh.toFixed(3)}</td><td style="text-align:right">${md.toFixed(2)}%</td><td style="text-align:right">${s.stock_weight_pct}% / ${s.etf_weight_pct}% / ${s.cash_weight_pct}%</td><td style="color:#475569">${top||'-'}</td></tr>`;
    }).join('');
  }
  const palette={X16_THERM:'#0284c7',P38_M12_ELITE5_1X:'#e11d48',P38_M8_PURE_LONG_HRP:'#059669',P29_REAL_IS_OPT:'#16a34a',FUSION_D_ELITE_4P:'#9333ea',L3_PORTSTACK_16X:'#dc2626',D2_P29_VOL3_SHIELD:'#0d9488',P32_BARBELL_CPPI:'#2563eb',P34_F11_CONVEX_LONG:'#f59e0b',P34_F4_CONVEX_LS:'#db2777',X16_CRYPTO_PEAD:'#f97316',X16_KALMAN20:'#0891b2',X16_ENTROPY20:'#7c3aed',X16_HMM20:'#15803d',X16_THERM_IBIT5:'#eab308',X16_THERM_AR:'#8b5cf6',X16_DEF_CTA20:'#059669',X15_APEX:'#3b82f6',X15_GROWTH:'#10b981',X15_LEV14:'#ea580c',X16_SHIELD:'#be123c',X14_APEX:'#6d28d9',X14_GROWTH:'#06b6d4',X14_PIT:'#14b8a6',X12_GROWTH:'#d97706',X12_APEX:'#b45309',X12_PIT:'#92400e',X11_APEX:'#ec4899',X11_R49_SORTINO:'#e11d48',X11_PIT:'#6366f1',X11_DEF:'#4f46e5',X11_ACT80:'#0f766e',X7_TRIN_ME:'#64748b',SPY:'#ef4444'};
  const coreSet=new Set(['X16_THERM','P38_M12_ELITE5_1X','P38_M8_PURE_LONG_HRP','P29_REAL_IS_OPT','FUSION_D_ELITE_4P','P32_BARBELL_CPPI','P34_F11_CONVEX_LONG','X16_ENTROPY20','X7_TRIN_ME','SPY']);
  const series=[];
  r.strategies.forEach(s=>{if(s.nav_points&&s.nav_points.length>1) series.push({id:s.id,label:s.id==='X15_LEV14'?'X15_LEV14 (1.4x研究)':s.id,color:palette[s.id]||'#475569',dashed:s.id==='X7_TRIN_ME'||s.id==='X15_LEV14',width:s.id==='X16_THERM'?3.0:(s.id==='P29_REAL_IS_OPT'||s.id==='FUSION_D_ELITE_4P'||s.id==='X15_LEV14'?2.2:1.7),ytd:s.ytd_return_pct,pts:s.nav_points});});
  if(spy.nav_points&&spy.nav_points.length>1) series.push({id:'SPY',label:'SPY (标普500)',color:palette.SPY,dashed:true,width:2.0,ytd:spy.ytd_return_pct,pts:spy.nav_points});
  if(!series.length) return;
  const allDates=[...new Set(series.flatMap(s=>s.pts.map(p=>p.date)))].sort();
  series.forEach(s=>{const m=new Map(s.pts.map(p=>[p.date,Number(p.nav)]));let last=50000;s.vals=allDates.map(d=>{if(m.has(d)&&Number.isFinite(m.get(d))){last=m.get(d);return last;}return last;});});
  let vis=new Set(series.filter(s=>coreSet.has(s.id)).map(s=>s.id)), mode='pct', geom=null;
  const pillsEl=document.getElementById('embPills'), svg=document.getElementById('embSvg'), stage=document.getElementById('embStage'), tip=document.getElementById('embTip');
  function drawPills(){
    pillsEl.innerHTML=series.map(s=>`<button type="button" class="emb-pill ${vis.has(s.id)?'on':''}" data-id="${s.id}"><span style="width:8px;height:8px;border-radius:50%;background:${s.color}"></span>${s.label} <span style="color:#64748b">${s.ytd>=0?'+':''}${Number(s.ytd||0).toFixed(1)}%</span></button>`).join('');
    pillsEl.querySelectorAll('.emb-pill').forEach(b=>{b.onclick=()=>{const id=b.getAttribute('data-id');if(vis.has(id)&&vis.size>1)vis.delete(id);else vis.add(id);drawPills();drawChart();};});
  }
  function drawChart(){
    const act=series.filter(s=>vis.has(s.id));
    const toY=nav=>mode==='pct'?((nav/50000-1)*100):nav;
    if(window.LWBridge&&window.LWBridge.isReady()&&stage){
      stage.style.height='auto';
      const ok=window.LWBridge.renderMultiLine(stage,{
        mode,
        height:300,
        baseline:mode==='pct'?0:50000,
        series:act.map(s=>({
          id:s.id,label:s.label,color:s.color,dashed:s.dashed,
          width:s.id==='X16_THERM'?3:Math.round(s.width||2),
          showLastValue:s.id==='X16_THERM'||s.id==='SPY',
          data:allDates.map((d,i)=>({time:d,value:Number(toY(s.vals[i]).toFixed(2))}))
        }))
      });
      if(ok){ geom=null; return; }
    }
    const W=960,H=300,pl=56,pr=18,pt=14,pb=28,pw=W-pl-pr,ph=H-pt-pb;
    let mn=Infinity,mx=-Infinity;
    act.forEach(s=>s.vals.forEach(v=>{const y=toY(v);if(y<mn)mn=y;if(y>mx)mx=y;}));
    const pad=Math.max((mx-mn)*0.12,mode==='pct'?1.5:500); mn-=pad; mx+=pad;
    const xOf=i=>pl+(allDates.length>1?(i/(allDates.length-1))*pw:0);
    const yOf=v=>pt+ph-((v-mn)/(mx-mn))*ph;
    let g='';
    for(let k=0;k<=5;k++){const v=mn+(mx-mn)*(k/5),y=yOf(v);g+=`<line x1="${pl}" y1="${y.toFixed(1)}" x2="${W-pr}" y2="${y.toFixed(1)}" stroke="#eef1f6"/><text x="${pl-8}" y="${(y+4).toFixed(1)}" text-anchor="end" fill="#64748b" font-size="11">${mode==='pct'?((v>=0?'+':'')+v.toFixed(1)+'%'):('$'+(v/1000).toFixed(1)+'k')}</text>`;}
    const bv=mode==='pct'?0:50000; if(bv>=mn&&bv<=mx){const by=yOf(bv);g+=`<line x1="${pl}" y1="${by.toFixed(1)}" x2="${W-pr}" y2="${by.toFixed(1)}" stroke="#cbd5e1" stroke-dasharray="4 4"/>`;}
    const xs=Math.max(1,Math.floor(allDates.length/6));
    for(let i=0;i<allDates.length;i+=xs) g+=`<text x="${xOf(i).toFixed(1)}" y="${H-7}" text-anchor="middle" fill="#64748b" font-size="11">${allDates[i].slice(5)}</text>`;
    act.forEach(s=>{const d=s.vals.map((v,i)=>`${i===0?'M':'L'}${xOf(i).toFixed(1)},${yOf(toY(v)).toFixed(1)}`).join(' ');g+=`<path d="${d}" fill="none" stroke="${s.color}" stroke-width="${s.width}" ${s.dashed?'stroke-dasharray="6 4"':''} stroke-linejoin="round" stroke-linecap="round"/><circle cx="${xOf(allDates.length-1).toFixed(1)}" cy="${yOf(toY(s.vals[s.vals.length-1])).toFixed(1)}" r="3.5" fill="${s.color}"/>`;});
    g+=`<line id="embRule" x1="0" y1="${pt}" x2="0" y2="${H-pb}" stroke="#94a3b8" stroke-dasharray="3 3" style="display:none"/>`;
    svg.innerHTML=g; geom={W,pl,pw,act,xOf};
  }
  stage.onmousemove=e=>{
    if(!geom||!allDates.length)return;
    const rect=stage.getBoundingClientRect();
    const rx=(e.clientX-rect.left)/rect.width*geom.W;
    const idx=Math.round(Math.max(0,Math.min(1,(rx-geom.pl)/geom.pw))*(allDates.length-1));
    const rule=document.getElementById('embRule'); if(rule){rule.setAttribute('x1',geom.xOf(idx).toFixed(1));rule.setAttribute('x2',geom.xOf(idx).toFixed(1));rule.style.display='block';}
    const items=geom.act.map(s=>({label:s.label,color:s.color,nav:s.vals[idx],p:(s.vals[idx]/50000-1)*100})).sort((a,b)=>b.p-a.p);
    tip.innerHTML=`<div style="font-weight:700;color:#cbd5e1;margin-bottom:4px;border-bottom:1px solid rgba(255,255,255,.12);padding-bottom:3px">${allDates[idx]}</div>`+items.map(it=>`<div style="display:flex;justify-content:space-between;gap:12px"><span><span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:${it.color};margin-right:6px"></span>${it.label}</span><span>${it.p>=0?'+':''}${it.p.toFixed(2)}% ($${Math.round(it.nav).toLocaleString()})</span></div>`).join('');
    tip.style.display='block';
    const lx=e.clientX-rect.left; tip.style.left=(lx>rect.width*0.6?Math.max(8,lx-tip.offsetWidth-14):Math.min(rect.width-tip.offsetWidth-8,lx+14))+'px'; tip.style.top='12px';
  };
  stage.onmouseleave=()=>{tip.style.display='none';const rule=document.getElementById('embRule');if(rule)rule.style.display='none';};
  document.getElementById('embModePct').onclick=()=>{mode='pct';document.getElementById('embModePct').classList.add('on');document.getElementById('embModeNav').classList.remove('on');drawChart();};
  document.getElementById('embModeNav').onclick=()=>{mode='nav';document.getElementById('embModeNav').classList.add('on');document.getElementById('embModePct').classList.remove('on');drawChart();};
  document.getElementById('embCore').onclick=()=>{vis=new Set(series.filter(s=>coreSet.has(s.id)).map(s=>s.id));drawPills();drawChart();};
  document.getElementById('embAll').onclick=()=>{vis=new Set(series.map(s=>s.id));drawPills();drawChart();};
  drawPills(); drawChart();
}).catch(()=>{});

// =========================================================================
// TAB 3: 6-Benchmark Key Macro Pulse Strip (SPY / QQQ / VIX / 10Y / DXY / Gold)
// =========================================================================
const pulseWrap=document.createElement('div');
pulseWrap.id='macroPulseStrip';
pulseWrap.className='pulse-grid';
panels.macro.insertBefore(pulseWrap,panels.macro.firstChild);

function populateMacroPulse(){
  const mg=document.getElementById('macroGlobal');
  if(!mg||!pulseWrap) return;
  const gcards=Array.from(mg.querySelectorAll('.gcard'));
  if(!gcards.length) return;
  const wanted=[
    {key:/标普|S&P|\^GSPC/i,label:'标普 500'},
    {key:/纳斯达克|NASDAQ|\^IXIC/i,label:'纳斯达克'},
    {key:/VIX|恐慌/i,label:'恐慌 VIX'},
    {key:/10Y|10年|美债|\^TNX/i,label:'10Y 美债'},
    {key:/美元|DXY|DX-Y/i,label:'美元指数'},
    {key:/黄金|Gold|GC=F/i,label:'黄金'}
  ];
  const picked=[];
  wanted.forEach(w=>{
    const hit=gcards.find(c=>w.key.test((c.getAttribute('title')||'')+' '+(c.textContent||'')));
    if(hit){
      const val=(hit.querySelector('.gc-v')||{}).textContent||'-';
      const chgEl=hit.querySelector('.gc-c');
      const chg=chgEl?chgEl.textContent:'-';
      const cls=chgEl?(chgEl.className||''):'';
      picked.push({label:w.label,val,chg,cls});
    }
  });
  if(picked.length){
    pulseWrap.innerHTML=picked.map(p=>`<div class="pulse-card"><div class="pc-k"><span>${p.label}</span></div><div class="pc-v">${p.val}</div><div class="pc-c ${p.cls}">${p.chg}</div></div>`).join('');
  }
}

// =========================================================================
// TAB 4: Dedicated Speeches Card + One-Click Sentiment / Fed Filters
// =========================================================================
const newsCardEl=document.getElementById('newsCard');
if(newsCardEl){
  const nFlt=document.createElement('div');
  nFlt.className='flt-bar';
  nFlt.id='newsFilterBar';
  nFlt.innerHTML='<button type="button" class="flt-btn on" data-f="all">全部新闻</button><button type="button" class="flt-btn" data-f="bull">🟢 偏利好</button><button type="button" class="flt-btn" data-f="bear">🔴 偏利空</button>';
  const secH=newsCardEl.querySelector('.sec-h');
  if(secH&&secH.nextSibling) newsCardEl.insertBefore(nFlt,secH.nextSibling);
  nFlt.querySelectorAll('.flt-btn').forEach(btn=>{
    btn.onclick=()=>{
      nFlt.querySelectorAll('.flt-btn').forEach(b=>b.classList.remove('on'));
      btn.classList.add('on');
      const f=btn.getAttribute('data-f');
      newsCardEl.querySelectorAll('#newsMarket a, #newsMarket .news-item, #newsMarket li, #newsTickers .news-item, #newsTickers li').forEach(row=>{
        const txt=row.textContent||'';
        const show=(f==='all')||(f==='bull'&&/利好|🟢|看多|bull/i.test(txt))||(f==='bear'&&/利空|🔴|看空|bear/i.test(txt));
        row.style.display=show?'':'none';
      });
    };
  });
}

const speechesCard=document.createElement('section');
speechesCard.className='card sec';
speechesCard.id='speechesCard';
speechesCard.innerHTML=''
  +'<div class="sec-h"><h2>🎙️ 重要人物讲话</h2><span class="sec-sub" id="speechesSub">美联储与重要官员表态</span></div>'
  +'<div class="flt-bar" id="spkFilterBar"><button type="button" class="flt-btn on" data-f="all">全部讲话</button><button type="button" class="flt-btn" data-f="fed">🏛️ 仅美联储/官员</button><button type="button" class="flt-btn" data-f="bull">🟢 偏利好</button><button type="button" class="flt-btn" data-f="bear">🔴 偏利空</button></div>'
  +'<div id="speechesBody" style="max-height:60vh;overflow:auto"><div class="na">加载中…</div></div>';
panels.news.appendChild(speechesCard);

let activeSpkFilter='all';
function applySpkFilter(){
  const sb=document.getElementById('speechesBody'); if(!sb) return;
  Array.from(sb.children).forEach(el=>{
    if(el.classList.contains('na')) return;
    const t=el.textContent||'';
    const show=(activeSpkFilter==='all')
      ||(activeSpkFilter==='fed'&&/Powell|Fed|美联储|鲍威尔|Yellen|耶伦|Bessent|特朗普|Trump|Waller|Williams|Bowman|财政|央行/i.test(t))
      ||(activeSpkFilter==='bull'&&/利好|🟢|鸽派|bull/i.test(t))
      ||(activeSpkFilter==='bear'&&/利空|🔴|鹰派|bear/i.test(t));
    el.style.display=show?'':'none';
  });
}
speechesCard.querySelectorAll('#spkFilterBar .flt-btn').forEach(btn=>{
  btn.onclick=()=>{
    speechesCard.querySelectorAll('#spkFilterBar .flt-btn').forEach(b=>b.classList.remove('on'));
    btn.classList.add('on');
    activeSpkFilter=btn.getAttribute('data-f')||'all';
    applySpkFilter();
  };
});

function syncMacroDateAndSpeeches(){
  const mb=document.getElementById('macroBody');
  const sb=document.getElementById('speechesBody');
  const ssub=document.getElementById('speechesSub');
  if(mb&&sb){
    let spkHead=null;
    mb.querySelectorAll('.news-sub').forEach(h=>{if((h.textContent||'').indexOf('重要人物讲话')>=0) spkHead=h;});
    if(spkHead){
      const moved=[];
      let cur=spkHead.nextSibling;
      while(cur){const nxt=cur.nextSibling;moved.push(cur);cur=nxt;}
      spkHead.remove();
      sb.innerHTML='';
      moved.forEach(node=>sb.appendChild(node));
      const cnt=sb.querySelectorAll(':scope > div:not(.na)').length;
      const msub=document.getElementById('macroSub');
      if(ssub) ssub.textContent=(cnt?('共 '+cnt+' 条 · '):'')+(msub?(msub.textContent||''):'美联储与重要官员表态');
      applySpkFilter();
    }
  }
  populateMacroPulse();
  const mg=document.getElementById('macroGlobal');
  const mgDate=document.getElementById('macroGlobalDate');
  const msub=document.getElementById('macroSub');
  let isoDate='', isoTime='';
  if(mg){
    for(const c of mg.querySelectorAll('.gcard[title]')){
      const m=(c.getAttribute('title')||'').match(/updated\s+(\d{4}-\d{2}-\d{2})(?:[T\s](\d{2}:\d{2}))?/i);
      if(m){isoDate=m[1]; isoTime=m[2]||''; break;}
    }
  }
  if(!isoDate&&msub){
    const m=(msub.textContent||'').match(/(\d{4}-\d{2}-\d{2})(?:[T\s](\d{2}:\d{2}))?/);
    if(m){isoDate=m[1]; isoTime=m[2]||'';}
  }
  if(!isoDate){
    const ut=document.getElementById('updatedTag');
    const m=(ut?(ut.textContent||''):'').match(/(\d{4}-\d{2}-\d{2})/);
    if(m) isoDate=m[1];
  }
  if(mgDate&&isoDate) mgDate.textContent='📅 行情日期：'+isoDate+(isoTime?(' · 更新 '+isoTime+' UTC'):'');
  if(msub&&isoDate&&(msub.textContent||'').indexOf('📅')===-1){
    const raw=(msub.textContent||'').trim();
    msub.textContent=raw?('📅 '+isoDate+' · '+raw):('📅 '+isoDate+' · 全球市场 · 经济数据');
  }
}

const macroBodyEl=document.getElementById('macroBody');
const macroGlobalEl=document.getElementById('macroGlobal');
let syncQueued=false;
function scheduleSync(){if(syncQueued)return;syncQueued=true;setTimeout(()=>{syncQueued=false;syncMacroDateAndSpeeches();},0);}
if(typeof MutationObserver!=='undefined'){
  if(macroBodyEl) new MutationObserver(scheduleSync).observe(macroBodyEl,{childList:true,subtree:false});
  if(macroGlobalEl) new MutationObserver(scheduleSync).observe(macroGlobalEl,{childList:true,subtree:false});
}
scheduleSync();

// Hide obsolete legacy Core_Dragon / Review / History sections cleanly (archived in git history;
// kept in a hidden off-screen sink so legacy app.js renderers never throw on missing DOM nodes).
const hiddenSink=document.createElement('div');
hiddenSink.id='hiddenLegacySink';
hiddenSink.style.display='none';
hiddenSink.setAttribute('aria-hidden','true');
for(const id of legacyIds){const n=document.getElementById(id);if(n)hiddenSink.appendChild(n);}
const gridBottom=document.querySelector('.grid-bottom');
if(gridBottom) hiddenSink.appendChild(gridBottom);
document.querySelectorAll('.app > section.card').forEach(n=>{
  if(!n.closest('[id^="tab-"]')&&n.id!=='runtimeStrip'&&n.id!=='gmBar') hiddenSink.appendChild(n);
});
if(hiddenSink.children.length>0) app.appendChild(hiddenSink);
select('strategy');
})();
