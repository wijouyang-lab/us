import numpy as np,pandas as pd
import x6_aaa_minvar_engine as x

def test_no_lookahead_price_truncation():
    df=pd.DataFrame({'Date':pd.date_range('2024-01-01',periods=3).tolist()*2,'Ticker':['AAA']*3+['BBB']*3,'Close':[1,2,3,1,2,999]})
    p=x._px(df,['AAA','BBB'],'2024-01-02'); assert p.loc['2024-01-02','BBB']==2

def test_leverage_hard_cap():
    rows,cash,pos=x.rebalance_orders({'AAA':.98,'SHY':.02},{'AAA':100,'SHY':100},1000,1000); assert cash>=-1e-9; assert sum(v*({'AAA':100,'SHY':100}[t]) for t,v in pos.items())<=1000+1e-6

def test_minvar_singular():
    w=x.min_variance_weights(np.ones((30,3))); assert abs(sum(w.values())-1)<1e-6

def test_bear_defense():
    w=x.prune_tail_weights({'AAA':.2,'SHY':.8}); assert w['SHY']>.7

def test_rank_buffer():
    scores={f'T{i}':100-i for i in range(60)}; out=x.rank_buffer(scores,current=['T45'],top=40,hold=60,n=10); assert 'T45' in out

def test_deadband_vix():
    out=x.apply_deadband({'AAA':.10},{'AAA':.09},band=.03,vix=35); assert out['AAA']==.09

def test_prune_tail():
    w=x.prune_tail_weights({'AAA':.02,'BBB':.3,'SHY':.2}); assert 'AAA' not in w and abs(sum(w.values())-.98)<1e-9

def test_vol_cap():
    w=x.apply_port_vol_cap({'AAA':.9,'SHY':.08},.20); assert sum(w.values())<=1.0001 and w['SHY']>.08

def test_smart_cash():
    w=x.route_smart_cash({'SHY':.2},{'GLD':.1,'IEF':.1},{'GLD':True,'IEF':True},{'GLD':.02,'IEF':.01}); assert w['SHY']>=.11 and w['GLD']>0

def test_sell_before_buy_and_integer():
    rows,cash,pos=x.rebalance_orders({'BBB':.5},{'AAA':100,'BBB':50},1000,1000,{'AAA':5}); acts=[r['action'] for r in rows]; assert acts.index('SELL')<acts.index('BUY'); assert all(isinstance(r.get('shares',0),int) for r in rows if r['action']!='CHECK')

def test_smoke_targets_valid():
    dates=pd.bdate_range('2024-01-01',periods=300); rows=[]
    for t in x.MACRO10+['AAA','BBB']:
        for i,d in enumerate(dates): rows.append({'Date':d,'Ticker':t,'Close':100+i*.05+(1 if t=='SPY' else 0)})
    df=pd.DataFrame(rows); p=x._px(df,x.MACRO10,'2024-12-01'); assert not p.empty and p.index.max()<=pd.Timestamp('2024-12-01')
