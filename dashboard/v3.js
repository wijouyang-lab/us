(() => {
  'use strict';
  const $ = (s, r=document) => r.querySelector(s);
  const $$ = (s, r=document) => [...r.querySelectorAll(s)];
  const state = { data:{}, errors:{}, tab:'overview' };
  const FILES = {
    core: 'dashboard/data/dashboard_data.json',
    health: 'dashboard/data/system_health.json',
    news: 'dashboard/data/news_data.json',
    mi: 'dashboard/data/market_indicators.json',
    macro: 'dashboard/data/macro_indicators.json',
    ai: 'dashboard/data/market_ai_commentary.json',
    dividend: 'dashboard/data/dividend_quality.json',
    oversold: 'dashboard/data/oversold_candidates.json'
  };
  const TABS = ['overview','markets','portfolio','opportunities','research'];
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const num = v => v==null || v==='' || Number.isNaN(Number(v)) ? null : Number(v);
  const money = v => num(v)==null ? '—' : '$'+num(v).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});
  const pct = v => num(v)==null ? '—' : (num(v)>=0?'+':'')+num(v).toFixed(2)+'%';
  const clsNum = v => num(v)==null ? '' : (num(v)>0?'pos':num(v)<0?'neg':'');
  const dt = v => {
    if(!v) return '—';
    const d = new Date(v); if(isNaN(d.getTime())) return esc(v);
    return d.toLocaleString('en-GB',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'})+' CST';
  };
  const badge = s => { const t=String(s||'UNKNOWN').toUpperCase(); return `<span class="status s-${esc(t)}">${esc(t)}</span>`; };
  const empty = msg => `<div class="empty">${esc(msg)}</div>`;
  const errorBox = key => state.errors[key] ? `<div class="errbox">${esc(key)} 数据不可用：${esc(state.errors[key])}</div>` : '';

  async function load(key,path,optional=true){
    try{
      const r=await fetch(path,{cache:'no-store'});
      if(!r.ok) throw new Error('HTTP '+r.status);
      const j=await r.json();
      if(j==null) throw new Error('empty JSON');
      state.data[key]=j;
    }catch(e){
      state.errors[key]=e.message||String(e);
      if(!optional) state.errors[key]+=' (required)';
    }
  }
  async function boot(){
    await Promise.all(Object.entries(FILES).map(([k,p])=>load(k,p)));
    bindNav();
    routeFromHash();
    render();
    window.addEventListener('hashchange',routeFromHash);
  }
  function bindNav(){
    $$('nav button').forEach(b=>b.addEventListener('click',()=>go(b.dataset.tab)));
  }
  function go(tab){
    if(!TABS.includes(tab)) tab='overview';
    state.tab=tab;
    $$('nav button').forEach(b=>b.classList.toggle('active',b.dataset.tab===tab));
    TABS.forEach(t=>$('#'+t)?.classList.toggle('active',t===tab));
    if(location.hash!=='#'+tab) history.replaceState(null,'','#'+tab);
    render();
    window.scrollTo({top:0,behavior:'instant'});
  }
  function routeFromHash(){
    const t=location.hash.replace('#','');
    go(TABS.includes(t)?t:'overview');
  }

  function health(k){
    const h=state.data.health||{};
    return h[k]||{status:'UNKNOWN'};
  }
  function core(){ return state.data.core||{}; }
  function indices(){
    const a=(core().market&&core().market.assets)||[];
    const wanted=['^GSPC','^IXIC','^DJI','^VIX'];
    return wanted.map(s=>a.find(x=>x.symbol===s)).filter(Boolean);
  }
  function assetPriceLabel(a){
    if(!a||a.available===false) return 'UNAVAILABLE';
    if(a.price_kind==='live'||a.price_kind==='realtime') return 'REALTIME';
    if(a.price_kind==='realtime_unverified') return 'REALTIME?';
    if(a.price_kind==='daily_close_frozen') return 'CLOSE/FROZEN';
    return 'LAST CLOSE';
  }
  function stockRows(){
    const s=(core().stocks||[]).map(x=>({
      ticker:x.ticker,name:x.name,source:'SCAN',status:x.status||'UNKNOWN',price:x.current_price??x.price,
      priceAt:x.current_price_updated_at||x.scan_date,score:x.final_score,quant:x.quant_score,
      rsi:x.rsi,ai:x.ai,recDate:x.recommendation_date,bucket:x.bucket,mode:'scan'
    }));
    const o=((state.data.oversold||{}).candidates||[]).map(x=>({
      ticker:x.ticker,name:x.name,source:'OVERSOLD',status:'OBSERVE',price:x.ref_price,
      priceAt:(state.data.oversold||{}).asof,score:x.score,quant:null,rsi:x.rsi,
      ai:x.ai,recDate:(state.data.oversold||{}).asof,bucket:'Observation',mode:'oversold',detail:x
    }));
    const m=new Map(); [...s,...o].forEach(x=>{ const k=String(x.ticker||'').toUpperCase(); if(!m.has(k)) m.set(k,x); });
    return [...m.values()];
  }
  function aiText(ai){
    if(!ai) return '';
    return ai.industry_logic||ai.news_cn||ai.premarket_conclusion||ai.catalysts||ai.risks||ai.invalidation||'';
  }
  function aiState(){
    const c=core(), h=health('deepseek'), m=c.meta||{};
    return String(m.ai_status||health('ai').status||h.status||'UNKNOWN').toUpperCase();
  }

  function renderOverview(){
    const c=core(), h=state.data.health||{}, p=c.portfolio||{}, rows=stockRows();
    const idx=indices(), primary=idx.find(x=>x.symbol==='^GSPC');
    const scan=health('scan'), review=health('review'), ai=health('ai'), deep=health('deepseek');
    return `
      <h1 class="page">Overview</h1>
      <div class="sub">投资终端全景 · 数据状态优先 · 研究结论不等于生产结论</div>
      ${errorBox('core')}${errorBox('health')}${['news','mi','macro','ai','dividend','oversold'].map(errorBox).join('')}
      <div class="grid g4">
        <div class="card kpi"><div class="l">S&amp;P 500</div><div class="v">${primary?num(primary.price)?.toLocaleString(undefined,{maximumFractionDigits:0})??'—':'—'}</div><div class="n ${primary?clsNum(primary.change_1d):''}">${primary?pct(primary.change_1d)+' · '+assetPriceLabel(primary):'unavailable'}</div></div>
        <div class="card kpi"><div class="l">Portfolio Equity</div><div class="v">${money(p.total_equity)}</div><div class="n ${clsNum(p.total_pnl)}">${pct(p.return_pct)} · ${p.open_positions??0} open</div></div>
        <div class="card kpi"><div class="l">Opportunities</div><div class="v">${rows.length}</div><div class="n">${rows.filter(x=>x.mode==='scan').length} scan · ${rows.filter(x=>x.mode==='oversold').length} oversold</div></div>
        <div class="card kpi"><div class="l">AI Status</div><div class="v">${badge(aiState())}</div><div class="n">DeepSeek-V4.1-Flash-1017 · deepseek-flash</div></div>
      </div>
      <div class="grid g2" style="margin-top:12px">
        <div class="card"><h2>System Status <span>真实产物状态</span></h2>
          <table><thead><tr><th>Module</th><th>Status</th><th>Updated</th><th>Source / Error</th></tr></thead><tbody>
          ${['scan','review','deepseek','market_data','news','quant','paper_trading'].map(k=>{const x=h[k]||{status:'UNKNOWN'};return `<tr><td>${esc(k)}</td><td>${badge(x.status)}</td><td class="small">${esc(dt(x.last_run||x.updated_at))}</td><td class="small muted">${esc(x.last_error||x.note||x.source||'—')}</td></tr>`}).join('')}
          </tbody></table>
        </div>
        <div class="card"><h2>Freshness <span>最近运行</span></h2>
          <div class="grid g2">
            <div class="kpi"><div class="l">Scan</div><div class="v small">${esc(dt(scan.last_success||scan.last_run))}</div></div>
            <div class="kpi"><div class="l">Review</div><div class="v small">${esc(dt(review.last_success||review.last_run))}</div></div>
            <div class="kpi"><div class="l">Market data</div><div class="v small">${esc(dt(health('market_data').updated_at||c.generated_at))}</div></div>
            <div class="kpi"><div class="l">AI effective</div><div class="v small">${esc(c.meta?.ai_generated_at||c.meta?.ai_cache_latest||'never')}</div></div>
          </div>
          <div class="small muted" style="margin-top:8px">AI 失败：${esc(c.meta?.ai_error||ai.last_error||'—')}</div>
        </div>
      </div>
      <div class="split" style="margin-top:12px">
        <div class="card"><h2>Portfolio Snapshot <span>production $50k</span></h2>
          ${p.positions&&p.positions.length?`<table><thead><tr><th>Ticker</th><th>Shares</th><th>Value</th><th>P&amp;L</th></tr></thead><tbody>${p.positions.map(x=>`<tr><td>${esc(x.ticker)}</td><td>${esc(x.shares)}</td><td>${money(x.market_value??x.value)}</td><td class="${clsNum(x.unrealized_pnl)}">${money(x.unrealized_pnl)}</td></tr>`).join('')}</tbody></table>`:empty('当前无持仓。历史交易与旧推荐不视为当前持仓。')}
          <div class="small muted" style="margin-top:6px">Cash ${money(p.cash)} · Equity ${money(p.total_equity)} · Realized ${money(p.realized_pnl)}</div>
        </div>
        <div class="card"><h2>Market Snapshot <span>收盘/冻结标注</span></h2>
          <table><thead><tr><th>Asset</th><th class="num">Price</th><th class="num">1D</th><th>Kind</th></tr></thead><tbody>
          ${idx.map(a=>`<tr><td>${esc(a.name)}</td><td class="num">${num(a.price)?.toLocaleString(undefined,{maximumFractionDigits:2})??'—'}</td><td class="num ${clsNum(a.change_1d)}">${pct(a.change_1d)}</td><td><span class="tag">${esc(assetPriceLabel(a))}</span></td></tr>`).join('')||`<tr><td colspan="4">${empty('market data unavailable')}</td></tr>`}
          </tbody></table>
        </div>
      </div>`;
  }

  function renderMarkets(){
    const c=core(), assets=(c.market&&c.market.assets)||[], mi=state.data.mi||{}, fg=mi.fear_greed||{}, fw=mi.fedwatch||{}, macro=state.data.macro||{}, news=state.data.news||{}, mai=state.data.ai||{};
    const tn=Array.isArray(news.ticker_news)?news.ticker_news:Object.values(news.ticker_news||{}).flat();
    const newsRows=[...(news.market_news||[]),...tn].filter(x=>x&&typeof x==='object').map(x=>({...x,headline:x.headline||x.title}));
    const seen=new Set(), unique=newsRows.filter(x=>{const k=x.headline; if(!k||seen.has(k))return false;seen.add(k);return true;}).sort((a,b)=>(b.datetime||0)-(a.datetime||0)).slice(0,18);
    return `
      <h1 class="page">Markets</h1><div class="sub">Global markets · macro · sentiment · news · market AI</div>
      ${errorBox('core')}${errorBox('mi')}${errorBox('macro')}${errorBox('news')}${errorBox('ai')}
      <div class="card"><h2>Major Market Indices <span>price kind 明确标注</span></h2><div class="scroll"><table><thead><tr><th>Asset</th><th class="num">Price</th><th class="num">1D</th><th class="num">5D</th><th class="num">20D</th><th>Data</th><th>Updated</th></tr></thead><tbody>
        ${assets.map(a=>`<tr><td>${esc(a.name)} <span class="small muted">${esc(a.symbol)}</span></td><td class="num">${num(a.price)?.toLocaleString(undefined,{maximumFractionDigits:2})??'—'}</td><td class="num ${clsNum(a.change_1d)}">${pct(a.change_1d)}</td><td class="num ${clsNum(a.change_5d)}">${pct(a.change_5d)}</td><td class="num ${clsNum(a.change_20d)}">${pct(a.change_20d)}</td><td><span class="tag ${assetPriceLabel(a).includes('UNAVAILABLE')?'warn':''}">${esc(assetPriceLabel(a))}</span><div class="small muted">${esc(a.last_bar_date||a.source||'')}</div></td><td class="small">${esc(dt(a.updated_at))}</td></tr>`).join('')||`<tr><td colspan="7">${empty('market data unavailable')}</td></tr>`}
      </tbody></table></div></div>
      <div class="grid g3" style="margin-top:12px">
        <div class="card"><h2>Fear &amp; Greed <span>${esc(dt(mi.generated_at))}</span></h2><div class="kpi"><div class="v">${num(fg.score)??'—'}</div><div class="l">${esc(fg.rating||'unavailable')}</div></div>${fg.subindicators?`<div class="small muted" style="margin-top:8px">${Object.entries(fg.subindicators).slice(0,4).map(([k,v])=>esc(k)+': '+esc(v.score)).join(' · ')}</div>`:''}</div>
        <div class="card"><h2>FedWatch <span>${esc(dt(fw.trade_date))}</span></h2>${fw.next_meeting?`<div class="small">Next: <b>${esc(fw.next_meeting)}</b><br>Target: ${esc(fw.current_target||'—')}<br>EFFR: ${esc(fw.effr??'—')}<br>Hold: ${esc(fw.probabilities?.hold??'—')}% · Hike25: ${esc(fw.probabilities?.hike_25bp??'—')}%</div>`:empty('FedWatch unavailable')}</div>
        <div class="card"><h2>Macro Data <span>${esc(dt(macro.generated_at))}</span></h2><div class="small">${(macro.items||[]).slice(0,4).map(x=>`${esc(x.name)}: <b>${esc(x.value)}${esc(x.unit||'')}</b> <span class="muted">${esc(x.date||'')}</span>`).join('<br>')||'unavailable'}</div><div class="small muted" style="margin-top:6px">Coverage ${esc(macro.ok??0)}/${esc(macro.count??0)}</div></div>
      </div>
      <div class="split" style="margin-top:12px">
        <div class="card"><h2>Market News <span>${esc(dt(news.generated_at))} · deduplicated</span></h2>
          ${unique.length?`<ul class="news">${unique.map(n=>`<li><a href="${esc(n.url||'#')}" target="_blank" rel="noopener">${esc(n.headline||n.title)}</a><div class="meta">${esc(n.source||'source?')} · ${esc(dt(n.datetime?new Date(n.datetime*1000):n.published_at))}</div></li>`).join('')}</ul>`:empty('News unavailable')}
        </div>
        <div class="card"><h2>Market AI Commentary <span>${esc(dt(mai.generated_at))} · ${esc(mai.model||'model UNKNOWN')}</span></h2>
          ${mai.summary?`<div class="small">${esc(mai.summary)}</div><details class="details"><summary>展开完整解读</summary>${(mai.sections||[]).map(s=>`<h3 class="small">${esc(s.title||'')}</h3><div class="small muted">${esc(s.text||'')}</div>`).join('')}</details>`:empty('No market AI commentary')}
        </div>
      </div>`;
  }

  function renderPortfolio(){
    const p=core().portfolio||{}, pos=p.positions||[], tx=p.transactions||[], opts=core().options||[];
    return `
      <h1 class="page">Portfolio</h1><div class="sub">$50,000 production paper account · current holdings vs historical transactions</div>
      ${errorBox('core')}
      <div class="grid g4">
        <div class="card kpi"><div class="l">Total Equity</div><div class="v">${money(p.total_equity)}</div><div class="n">Cash ${money(p.cash)}</div></div>
        <div class="card kpi"><div class="l">Return</div><div class="v ${clsNum(p.return_pct)}">${pct(p.return_pct)}</div><div class="n">Realized ${money(p.realized_pnl)}</div></div>
        <div class="card kpi"><div class="l">Open Positions</div><div class="v">${p.open_positions??pos.length}</div><div class="n">Max ${esc(p.max_open_positions??'—')}</div></div>
        <div class="card kpi"><div class="l">Unrealized P&amp;L</div><div class="v ${clsNum(p.unrealized_pnl)}">${money(p.unrealized_pnl)}</div><div class="n">Stock value ${money(p.stock_value)}</div></div>
      </div>
      <div class="card" style="margin-top:12px"><h2>Current Positions <span>${esc(p.asof||'—')}</span></h2>
        ${pos.length?`<table><thead><tr><th>Ticker</th><th class="num">Shares</th><th class="num">Avg Cost</th><th class="num">Price</th><th class="num">Value</th><th class="num">Unrealized</th><th class="num">Weight</th></tr></thead><tbody>${pos.map(x=>`<tr><td>${esc(x.ticker)}</td><td class="num">${esc(x.shares)}</td><td class="num">${money(x.avg_cost)}</td><td class="num">${money(x.price)}</td><td class="num">${money(x.market_value??x.value)}</td><td class="num ${clsNum(x.unrealized_pnl)}">${money(x.unrealized_pnl)}</td><td class="num">${pct(x.weight)}</td></tr>`).join('')}</tbody></table>`:empty('当前无持仓。历史平仓记录不等于当前持仓。')}
      </div>
      <div class="split" style="margin-top:12px">
        <div class="card"><h2>Transactions <span>executed ledger · latest ${Math.min(tx.length,30)}</span></h2><div class="scroll"><table><thead><tr><th>Date</th><th>Ticker</th><th>Action</th><th class="num">Shares</th><th class="num">Price</th><th class="num">P&amp;L</th><th>Reason</th></tr></thead><tbody>${tx.slice(-30).reverse().map(x=>`<tr><td class="small">${esc(x.date||x.execution_date||'')}</td><td>${esc(x.ticker)}</td><td>${esc(x.action)}</td><td class="num">${esc(x.shares)}</td><td class="num">${money(x.price)}</td><td class="num ${clsNum(x.realized_pnl)}">${money(x.realized_pnl)}</td><td class="small muted">${esc(x.reason||'')}</td></tr>`).join('')||`<tr><td colspan="7">${empty('No transactions')}</td></tr>`}</tbody></table></div></div>
        <div class="card"><h2>Exit Rules &amp; Options <span>production, not modified</span></h2><div class="small">${Object.entries(p.exit_rules||{}).map(([k,v])=>`${esc(k)}: <b>${esc(v)}</b>`).join('<br>')||'—'}</div><div class="small muted" style="margin-top:8px">Options records: ${opts.length}</div></div>
      </div>`;
  }

  function renderOpportunities(){
    const rows=stockRows(), c=core(), ai=aiState();
    const scanCount=(c.stocks||[]).length, osCount=((state.data.oversold||{}).candidates||[]).length;
    return `
      <h1 class="page">Opportunities</h1><div class="sub">Scan + oversold + watchlist unified by ticker · research candidates only, not trade instructions</div>
      ${errorBox('core')}${errorBox('oversold')}
      <div class="grid g3"><div class="card kpi"><div class="l">Scan candidates</div><div class="v">${scanCount}</div></div><div class="card kpi"><div class="l">Oversold observations</div><div class="v">${osCount}</div></div><div class="card kpi"><div class="l">AI Status</div><div class="v">${badge(ai)}</div><div class="n">${esc(c.meta?.ai_error||'see System Health')}</div></div></div>
      <div class="card" style="margin-top:12px"><h2>Unified Candidate Table <span>one row per ticker</span></h2><div class="scroll"><table><thead><tr><th>Ticker</th><th>Name</th><th>Source</th><th>Status</th><th class="num">Price</th><th class="num">Score</th><th class="num">RSI</th><th>Rec / As-of</th><th>AI</th></tr></thead><tbody>
        ${rows.map(x=>`<tr><td><b>${esc(x.ticker)}</b></td><td>${esc(x.name||'')}</td><td><span class="tag">${esc(x.source)}</span></td><td>${badge(x.status)}</td><td class="num">${money(x.price)}<div class="small muted">${esc(x.priceAt||'')}</div></td><td class="num">${num(x.score)?.toFixed(1)??'—'}</td><td class="num">${num(x.rsi)?.toFixed(1)??'—'}</td><td class="small">${esc(x.recDate||'—')}</td><td class="small">${x.ai&&aiText(x.ai)?`<details><summary>view</summary><div class="small muted">${esc(aiText(x.ai))}</div></details>`:`<span class="tag warn">AI_${esc(ai)}</span>`}</td></tr>`).join('')||`<tr><td colspan="9">${empty('没有合格候选。不降低门槛凑数量。')}</td></tr>`}
      </tbody></table></div></div>
      <div class="card" style="margin-top:12px"><h2>Oversold Observations <span>观察，不进入 $50k 账本</span></h2>
        ${osCount?`<table><thead><tr><th>Ticker</th><th>Tag</th><th class="num">Ref</th><th class="num">RSI</th><th class="num">Stop</th><th>Observe until</th><th>Reason</th></tr></thead><tbody>${(state.data.oversold.candidates||[]).map(x=>`<tr><td>${esc(x.ticker)}</td><td>${esc(x.tag||'')}</td><td class="num">${money(x.ref_price)}</td><td class="num">${esc(x.rsi??'—')}</td><td class="num">${money(x.stop_loss)}</td><td class="small">${esc(x.observe_until||'—')}</td><td class="small muted">${esc(x.reason||'')}</td></tr>`).join('')}</tbody></table>`:empty('No oversold observations')}
      </div>`;
  }

  function renderResearch(){
    const q=core().quant||{}, rev=core().review||{}, hist=core().history||[], div=state.data.dividend||{}, meta=div.metadata||{};
    const phases=Object.values(q).filter(v=>v&&typeof v==='object'&&v.phase);
    return `
      <h1 class="page">Research &amp; Audit</h1><div class="sub">Research ≠ Production · 结果必须标注覆盖率、样本和验证状态</div>
      ${errorBox('core')}${errorBox('dividend')}
      <div class="grid g4">
        <div class="card kpi"><div class="l">Quant Status</div><div class="v">${badge(q.status||'UNKNOWN')}</div><div class="n">${esc(q.data_availability||'')}</div></div>
        <div class="card kpi"><div class="l">Review Window</div><div class="v">${esc(rev.window_days??'—')}d</div><div class="n">active ${esc(rev.actual_active_count??0)}</div></div>
        <div class="card kpi"><div class="l">Dividend Scope</div><div class="v">${esc(meta.scope||'UNKNOWN')}</div><div class="n">${esc(meta.full_scan_status||'')}</div></div>
        <div class="card kpi"><div class="l">History Points</div><div class="v">${hist.length}</div><div class="n">review snapshots</div></div>
      </div>
      <div class="card" style="margin-top:12px"><h2>Quant Research <span>${esc(q.note||'')}</span></h2>
        <div class="scroll"><table><thead><tr><th>Phase</th><th>Status</th><th>Key metrics</th></tr></thead><tbody>
          ${phases.map(x=>`<tr><td>${esc(x.label||x.phase)}</td><td>${badge(x.status||'UNKNOWN')}</td><td class="small">${esc(JSON.stringify(Object.fromEntries(Object.entries(x).filter(([k])=>['factor_count','rows','samples','trade_count','cagr','sharpe','max_drawdown','window_count','oos_status'].includes(k)))))}</td></tr>`).join('')||`<tr><td colspan="3">${empty('Quant status unavailable')}</td></tr>`}
        </tbody></table></div>
        <div class="small muted" style="margin-top:7px">Walk Forward Window=0 或 DEGRADED 时，不显示“已验证”。</div>
      </div>
      <div class="split" style="margin-top:12px">
        <div class="card"><h2>Dividend Quality <span>${esc(meta.generated_at||'')}</span></h2>
          <div class="small">Scope: <b>${esc(meta.scope||'UNKNOWN')}</b> · Full scan: <b>${esc(meta.full_scan_status||'NOT_RUN')}</b><br>Verified events: ${esc(meta.verified_event_count??0)}<br>${esc(meta.coverage_note||'')}</div>
          <div class="small" style="margin-top:6px">${(div.events||[]).map(e=>`${esc(e.ticker)}: ${esc(e.event_type)} ${esc(e.declared_per_share??'')}`).join(' · ')||'no events'}</div>
        </div>
        <div class="card"><h2>Review History <span>${esc(rev.as_of_us||'')}</span></h2>
          <div class="small">Closed ${esc(rev.core_closed_count??0)} · Open ${esc(rev.core_open_count??0)} · Observation closed ${esc(rev.observation_closed_count??0)}</div>
          <div class="scroll" style="margin-top:6px"><table><thead><tr><th>Date</th><th class="num">Core</th><th class="num">Observation</th></tr></thead><tbody>${hist.slice(-12).reverse().map(h=>`<tr><td>${esc(h.date)}</td><td class="num">${esc(h.core_count??0)}</td><td class="num">${esc(h.observation_count??0)}</td></tr>`).join('')||`<tr><td colspan="3">${empty('No history')}</td></tr>`}</tbody></table></div>
        </div>
      </div>
      <div class="card" style="margin-top:12px"><h2>Research Entry Points <span>secondary pages</span></h2><div class="small"><a href="strategy-lab.html">Strategy Lab</a> · <a href="report.html">Legacy Report</a> · <a href="review_report.html">Review Report</a></div></div>`;
  }

  function renderHeader(){
    const h=state.data.health||{}, c=core(), p=c.portfolio||{};
    const chips=[['Scan',health('scan').status],['Review',health('review').status],['AI',aiState()],['Market',health('market_data').status],['Equity',money(p.total_equity)]];
    $('#fresh').innerHTML=chips.map(([k,v])=>v&&String(v).startsWith('$')?`<span class="chip">${esc(k)} <b>${esc(v)}</b></span>`:`<span class="chip">${esc(k)} ${badge(v)}</span>`).join('');
  }
  function render(){
    renderHeader();
    if(state.tab==='overview') $('#overview').innerHTML=renderOverview();
    if(state.tab==='markets') $('#markets').innerHTML=renderMarkets();
    if(state.tab==='portfolio') $('#portfolio').innerHTML=renderPortfolio();
    if(state.tab==='opportunities') $('#opportunities').innerHTML=renderOpportunities();
    if(state.tab==='research') $('#research').innerHTML=renderResearch();
  }
  boot();
})();
