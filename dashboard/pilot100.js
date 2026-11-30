(function(){
  const $ = id => document.getElementById(id);
  const pct = v => (v==null?'—':(Number(v)*100).toFixed(2)+'%');
  const money = v => (v==null?'—':'$'+Number(v).toFixed(2));
  fetch('dashboard/data/pilot100.json',{cache:'no-store'}).then(r=>r.json()).then(d=>{
    $('pilotStatus').textContent = d.status + ' · FULL_UNIVERSE: ' + d.full_universe;
    $('pilotEquity').textContent = money(d.total_equity);
    $('pilotCash').textContent = money(d.cash);
    $('pilotMv').textContent = money(d.market_value);
    $('pilotReturn').textContent = pct(d.return_since_start);
    $('pilotSpy').textContent = pct(d.spy_return);
    $('pilotRel').textContent = pct(d.relative);
    $('pilotDd').textContent = pct(d.max_drawdown);
    $('pilotMeta').textContent = d.asof + ' · coverage ' + pct(d.coverage) + ' · points ' + d.equity_points;
    $('pilotWatch').innerHTML = '<table><thead><tr><th>#</th><th>Ticker</th><th>Price</th><th>Score</th></tr></thead><tbody>' +
      d.watchlist.map((x,i)=>`<tr><td>${i+1}</td><td>${x.ticker}</td><td>${money(x.entry_price)}</td><td>${Number(x.score).toFixed(1)}</td></tr>`).join('') + '</tbody></table>';
    $('pilotPositions').innerHTML = '<table><thead><tr><th>Ticker</th><th>Shares</th><th>Avg cost</th><th>Price</th><th>Value</th><th>Weight</th></tr></thead><tbody>' +
      d.positions.map(x=>`<tr><td>${x.ticker}</td><td>${x.shares}</td><td>${money(x.avg_cost)}</td><td>${money(x.price)}</td><td>${money(x.market_value)}</td><td>${pct(x.weight)}</td></tr>`).join('') + '</tbody></table>';
    $('pilotTrades').innerHTML = '<table><thead><tr><th>Date</th><th>Ticker</th><th>Side</th><th>Shares</th><th>Fill</th><th>Reason</th></tr></thead><tbody>' +
      d.trades.map(x=>`<tr><td>${x.asof||''}</td><td>${x.ticker}</td><td>${x.side}</td><td>${x.shares}</td><td>${money(x.fill_price)}</td><td>${x.reason||''}</td></tr>`).join('') + '</tbody></table>';
  }).catch(e=>{ const s=$('pilotStatus'); if(s) s.textContent='PILOT DATA UNAVAILABLE'; });
})();
