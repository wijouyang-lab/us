import json,tempfile
from pathlib import Path
import numpy as np,pandas as pd
import x2_dual_engine as x2
ROOT=Path(__file__).resolve().parents[1]
def make(regime='bull'):
    dates=pd.bdate_range('2023-01-02',periods=300); rows=[]
    for t in ['AAA','BBB','CCC','DDD']:
        for i,d in enumerate(dates):
            px=(100+i*.08) if (regime=='bull' or t in ['AAA','BBB']) else (120-i*.05)
            rows.append({'Date':d.date().isoformat(),'Ticker':t,'Open':px,'High':px*1.01,'Low':px*.99,'Close':px,'Volume':1000})
    macro={'SPY':(120,80) if regime=='bear' else (100,120),'QQQ':(100,130),'GLD':(100,110),'TLT':(100,90),'IEF':(100,95),'DBC':(100,105),'EFA':(100,102),'SHY':(100,101)}
    for t,(a,b) in macro.items():
        for i,d in enumerate(dates): rows.append({'Date':d.date().isoformat(),'Ticker':t,'Open':a+i*(b-a)/299,'High':a+i*(b-a)/299,'Low':a+i*(b-a)/299,'Close':a+i*(b-a)/299,'Volume':1000})
    return pd.DataFrame(rows)
def test_bull_caps():
    df=make('bull'); r=x2.combined_targets(df,{'AAA':'Tech','BBB':'Tech','CCC':'Health','DDD':'Health'},df.Date.max()); assert r['regime']=='BULL_OFFENSIVE'; assert r['total']<=.980001; assert sum(v for k,v in r['targets'].items() if k in ['AAA','BBB'])<=.300001
def test_bear_reduces_stocks():
    df=make('bear'); r=x2.combined_targets(df,{'AAA':'Tech','BBB':'Tech','CCC':'Health','DDD':'Health'},df.Date.max()); assert r['regime']=='BEAR_DEFENSIVE'; assert sum(v for k,v in r['targets'].items() if k in ['AAA','BBB','CCC','DDD'])<=.175001; assert 'GLD' in r['targets'] or 'IEF' in r['targets'] or 'SHY' in r['targets']
def test_registry_archive_7():
    d=json.loads((ROOT/'strategy_registry.json').read_text()); assert d['active_strategy_id']=='X2_DUAL_ENGINE_G3_X1'; assert len(d['strategy_archive'])==7
def test_lab_page(): assert 'strategy_archive' in (ROOT/'strategy_lab.html').read_text() and 'X2' in (ROOT/'strategy_registry.json').read_text()
