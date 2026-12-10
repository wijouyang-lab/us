(function(){
'use strict';
const groups={
  strategy:['momStrategySec','strategyLabLink'],
  macro:['marketIndicatorsCard','macroCard'],
  news:['newsCard'],
  system:['runtimeStrip']
};
const legacyIds=['portfolioSec','oversoldCard','tradeCard'];
for(const id of ['dividendQualitySection','quantSec','stoppedCard','profitCard','skillSerenityCard']){
  const n=document.getElementById(id); if(n) n.remove();
}
const gm=document.getElementById('gmBar'); if(gm) gm.style.display='none';
document.querySelectorAll('#runtimeStrip .rt-line').forEach(line=>{
  if(/EVOLVE/i.test(line.textContent||'')) line.remove();
});
const app=document.querySelector('.app'); if(!app) return;
const bar=document.createElement('nav');
bar.id='tabbar';
bar.style.cssText='position:sticky;top:0;z-index:999;display:flex;gap:8px;padding:10px 16px;background:#0b1220;border-bottom:1px solid #243049;overflow-x:auto';
const labels={strategy:'策略与模拟盘',macro:'宏观与情绪',news:'新闻与讲话',system:'系统运行状态'};
const panels={};
for(const k of Object.keys(groups)){
  const b=document.createElement('button');
  b.textContent=labels[k];
  b.dataset.tab=k;
  b.style.cssText='padding:9px 16px;border-radius:999px;border:1px solid #31415f;background:transparent;color:#cbd5e1;font-weight:700;white-space:nowrap;cursor:pointer';
  b.onclick=()=>select(k);
  bar.appendChild(b);
  const panel=document.createElement('div');
  panel.id='tab-'+k;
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

// Create dedicated Speeches card inside News & Speeches tab (relocated from Macro & Sentiment)
const speechesCard=document.createElement('section');
speechesCard.className='card sec';
speechesCard.id='speechesCard';
speechesCard.innerHTML=''
  +'<div class="sec-h"><h2>🎙️ 重要人物讲话</h2><span class="sec-sub" id="speechesSub">美联储与重要官员表态</span></div>'
  +'<div id="speechesBody" style="max-height:60vh;overflow:auto"><div class="na">加载中…</div></div>';
panels.news.appendChild(speechesCard);

function syncMacroDateAndSpeeches(){
  // 1. Move 🎙️ 重要人物讲话 nodes out of #macroBody into #speechesBody (News & Speeches tab)
  const mb=document.getElementById('macroBody');
  const sb=document.getElementById('speechesBody');
  const ssub=document.getElementById('speechesSub');
  if(mb&&sb){
    const heads=mb.querySelectorAll('.news-sub');
    let spkHead=null;
    heads.forEach(h=>{if((h.textContent||'').indexOf('重要人物讲话')>=0) spkHead=h;});
    if(spkHead){
      const moved=[];
      let cur=spkHead.nextSibling;
      while(cur){
        const nxt=cur.nextSibling;
        moved.push(cur);
        cur=nxt;
      }
      spkHead.remove();
      sb.innerHTML='';
      moved.forEach(node=>sb.appendChild(node));
      const cnt=sb.querySelectorAll('.macro-spk-card, .spk-card, .card, > div:not(.na)').length;
      const msub=document.getElementById('macroSub');
      const dtTxt=msub?(msub.textContent||''):'';
      if(ssub) ssub.textContent=(cnt?('共 '+cnt+' 条 · '):'')+(dtTxt||'美联储与重要官员表态');
    }
  }

  // 2. Display explicit date on Global Markets · 美股宏观 (#macroGlobalDate & #macroSub)
  const mg=document.getElementById('macroGlobal');
  const mgDate=document.getElementById('macroGlobalDate');
  const msub=document.getElementById('macroSub');
  let isoDate='';
  let isoTime='';
  if(mg){
    const cards=mg.querySelectorAll('.gcard[title]');
    for(const c of cards){
      const t=c.getAttribute('title')||'';
      const m=t.match(/updated\s+(\d{4}-\d{2}-\d{2})(?:[T\s](\d{2}:\d{2}))?/i);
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
  if(mgDate&&isoDate){
    mgDate.textContent='📅 行情日期：'+isoDate+(isoTime?(' · 更新 '+isoTime+' UTC'):'');
  }
  if(msub&&isoDate&&(msub.textContent||'').indexOf('日期')===-1){
    const raw=(msub.textContent||'').trim();
    msub.textContent=raw?(raw.indexOf(isoDate)>=0?('📅 '+isoDate+' · '+raw):('📅 '+isoDate+' · '+raw)):('📅 '+isoDate+' · 全球市场 · 经济数据');
  }
}

// Observe async renders from app.js cleanly without modifying app.js renderMacro contract
const macroBodyEl=document.getElementById('macroBody');
const macroGlobalEl=document.getElementById('macroGlobal');
let syncQueued=false;
function scheduleSync(){
  if(syncQueued) return;
  syncQueued=true;
  setTimeout(()=>{syncQueued=false; syncMacroDateAndSpeeches();},0);
}
if(typeof MutationObserver!=='undefined'){
  if(macroBodyEl) new MutationObserver(scheduleSync).observe(macroBodyEl,{childList:true,subtree:false});
  if(macroGlobalEl) new MutationObserver(scheduleSync).observe(macroGlobalEl,{childList:true,subtree:false});
}
scheduleSync();

// Collapse legacy Core_Dragon / Review / History / Options cards cleanly under an expandable archive toggle
const archiveDetails=document.createElement('details');
archiveDetails.id='legacyArchiveDetails';
archiveDetails.className='card sec';
archiveDetails.style.cssText='margin:14px auto;max-width:1280px';
const archiveSummary=document.createElement('summary');
archiveSummary.style.cssText='cursor:pointer;font-weight:700;font-size:14px;color:var(--text-2,#64748b);list-style:none;display:flex;justify-content:space-between;align-items:center;padding:4px 2px';
archiveSummary.innerHTML='<span>📂 历史归档 · 旧版 Core_Dragon / Review 复盘 / History 跟踪趋势（点击展开）</span><span style="font-size:12px;font-weight:500">已停买 · 仅供参考</span>';
archiveDetails.appendChild(archiveSummary);
const archiveBody=document.createElement('div');
archiveBody.style.marginTop='12px';
for(const id of legacyIds){
  const n=document.getElementById(id);
  if(n){archiveBody.appendChild(n);}
}
const gridBottom=document.querySelector('.grid-bottom');
if(gridBottom){archiveBody.appendChild(gridBottom);}
if(archiveBody.children.length>0){
  archiveDetails.appendChild(archiveBody);
  panels.strategy.appendChild(archiveDetails);
}

// Any remaining stray sections go to system tab
document.querySelectorAll('.app > section.card').forEach(n=>{
  if(!n.closest('[id^="tab-"]')) panels.system.appendChild(n);
});
select('strategy');
})();
