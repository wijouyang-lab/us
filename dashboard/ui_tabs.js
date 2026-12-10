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
