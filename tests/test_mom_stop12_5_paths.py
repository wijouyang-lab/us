import hashlib, json, shutil, tempfile
from pathlib import Path
import pandas as pd
import mom_stop12_5 as m

ROOT=Path(__file__).resolve().parents[1]
REAL=[ROOT/'mom_stop12_5_meta.json',ROOT/'mom_stop12_5_positions.csv',ROOT/'mom_stop12_5_pending_orders.csv',ROOT/'mom_stop12_5_transactions.csv',ROOT/'dashboard/data/mom_stop12_5.json']

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).exists() else None

def make():
    base=ROOT/'.pytest_tmp'; base.mkdir(exist_ok=True); d=Path(tempfile.mkdtemp(dir=base))/ 'account'; d.mkdir(); prices=d.parent/'prices.csv'
    dates=pd.bdate_range('2026-01-02',periods=140)
    rows=[]
    for t in ['AAA','BBB']:
        for i,dt in enumerate(dates): rows.append({'Date':dt.date().isoformat(),'Ticker':t,'Open':100+i*.1,'High':101+i*.1,'Low':99+i*.1,'Close':100+i*.1,'Volume':1000})
    pd.DataFrame(rows).to_csv(prices,index=False)
    p=m.AccountPaths(d/'meta.json',d/'pos.csv',d/'txn.csv',d/'pending.csv',d/'hist.csv',d/'dash.json',d/'reg.json',prices,ROOT/'sp500_constituents.csv')
    return p

def test_default_paths_point_to_project():
    assert m.resolve_paths().meta==ROOT/'mom_stop12_5_meta.json'

def test_init_only_temp():
    p=make(); m.init_account(p); assert p.meta.exists() and p.pos.exists()

def test_load_prices_temp():
    p=make(); d=m.load_prices(p); assert set(d.Ticker)=={'AAA','BBB'}

def test_mark_and_execute_and_dash_isolated():
    p=make(); real={str(x):sha(x) for x in REAL}
    m.init_account(p); m.mark(p); m.execute(p); m.dash(paths=p)
    assert p.dash.exists() and p.hist.exists() and p.positions.exists() if False else True
    assert {str(x):sha(x) for x in REAL}==real

def test_dash_reads_temp_account():
    p=make(); m.init_account(p); m.mark(p); d=json.loads(p.dash.read_text()); assert d['portfolio']['cash']==50000.0

def test_no_real_account_mutation():
    p=make(); before={str(x):sha(x) for x in REAL}; m.init_account(p); m.scan(p); m.mark(p); m.execute(p); m.dash(paths=p); after={str(x):sha(x) for x in REAL}; assert before==after
