(function(){
  const $=id=>document.getElementById(id);
  fetch('dashboard/data/system_health.json',{cache:'no-store'}).then(r=>r.json()).then(d=>{
    const rows=[['Scan',d.scan],['Review',d.review],['DeepSeek',d.deepseek],['Market Data',d.market_data],['News',d.news],['Quant',d.quant],['Paper Trading',d.paper_trading]];
    $('healthBody').innerHTML='<table><thead><tr><th>Module</th><th>Status</th><th>Last run</th><th>Last success</th><th>Error</th></tr></thead><tbody>'+
      rows.map(([n,x])=>`<tr><td>${n}</td><td><b>${x.status||'UNKNOWN'}</b></td><td>${x.last_run||x.updated_at||'—'}</td><td>${x.last_success||x.last_success||'—'}</td><td>${x.last_error||x.note||''}</td></tr>`).join('')+'</tbody></table>';
    $('healthMeta').textContent='generated '+d.generated_at+' · DeepSeek: '+(d.deepseek.model_version||d.deepseek.model);
  }).catch(()=>{ $('healthMeta').textContent='system health unavailable'; });
})();
