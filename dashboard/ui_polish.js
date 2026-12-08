(function(){
'use strict';
function removeByText(sel,txt){document.querySelectorAll(sel).forEach(n=>{if((n.textContent||'').includes(txt)) n.remove();});}
removeByText('section','Options 策略');
removeByText('section','AI 目标持仓');
removeByText('section','预期 vs 实际');
removeByText('section','供应链研究优先级');
document.querySelectorAll('#reviewNotes .note,#reviewNotes div').forEach(n=>{if(/csv|python|traceback|error:/i.test(n.textContent||'')) n.remove();});
const footer=document.getElementById('footInfo'); if(footer) footer.textContent='Data Source: dashboard_data.json · 行情来自真实市场数据；组合为 $50,000 模拟账户';
document.querySelectorAll('*').forEach(n=>{if(n.children.length===0){const t=(n.textContent||'').trim(); if(/^(密歇根消费者信心|ISM制造业PMI)/.test(t)&&t.endsWith('%')) n.textContent=t.slice(0,-1);}});
// sentiment pills: best-effort text filter on news items
const news=document.getElementById('newsCard');
if(news && !document.querySelector('.sentiment-pills')){
 const box=document.createElement('div'); box.className='sentiment-pills';
 ['全部','利好','中性','利空'].forEach(label=>{const b=document.createElement('button'); b.textContent=label; b.onclick=()=>{box.querySelectorAll('button').forEach(x=>x.classList.remove('active')); b.classList.add('active'); const target={利好:'利好',中性:'中性',利空:'利空'}[label]; news.querySelectorAll('.news-item,.news-row,li').forEach(item=>{if(!target){item.style.display='';return;}item.style.display=(item.textContent||'').includes(target)?'':'none';});}; box.appendChild(b);});
 const head=news.querySelector('.sec-h'); if(head) head.after(box);
}
// legacy migration details: wrap Core_Dragon legacy transaction container if present
const portfolio=document.getElementById('portfolioSec');
if(portfolio){const legacy=document.getElementById('tradeCard'); if(legacy){const d=document.createElement('details'); d.innerHTML='<summary>历史迁移记录（Core_Dragon · 只读）</summary>'; legacy.parentNode.insertBefore(d,legacy); d.appendChild(legacy);}}
})();
