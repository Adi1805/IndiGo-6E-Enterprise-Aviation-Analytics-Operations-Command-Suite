"""Flight-conditioned synthetic inventory planning using the Phase 3 objective.
Read only; no training or inference of actual aircraft carryover.
"""
from pathlib import Path
from functools import lru_cache
import csv, json, math
import numpy as np
import pandas as pd
from catering_inventory_v3 import optimize, marginal
ROOT=Path(__file__).resolve().parent
SKU=[f'FOOD_{i+1:02}' for i in range(10)]+[f'BEV_{i+1:02}' for i in range(11)]
TRUE={'true','1','1.0','yes','y','permitted','allowed'}

def norm(x): return str(x).strip().casefold()
def read_csv(path):
    with path.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))

def load_inputs(root=ROOT):
    root=Path(root); cat=read_csv(root/'catering_v3_phase2'/'historical_menu_catalogue.csv')
    policy=read_csv(root/'catering_v3_phase3'/'optimized_group_stock_policy.csv')
    report=json.loads((root/'catering_v3_phase3'/'phase3_report.json').read_text(encoding='utf-8-sig'))
    return prepare(cat,policy,report)

def prepare(cat,policy,report):
    by={x['sku']:x for x in cat}
    if len(cat)!=21 or set(by)!=set(SKU) or report.get('synthetic') is not True: raise ValueError('Invalid historical SKU catalogue or policy report.')
    cat=[by[s] for s in SKU]; caps=tuple(int(report['capacities'][k]) for k in ('food_units','beverage_units'))
    if any(c<1 or c>1000 for c in caps): raise ValueError('Invalid simulation capacity.')
    if any(x['hot_service_required'].lower() not in ('true','false') or 'sabudana' in x['product'].lower() for x in cat): raise ValueError('Invalid historical menu.')
    if any(x['category']!=c for x,c in zip(cat,['Super Bowls']*5+['Munchies']*5+['Hot beverages']*7+['Cold beverages']*4)): raise ValueError('Unexpected SKU ordering.')
    groups={}
    for x in policy:
        k=tuple(norm(z) for z in x['group'].split('|'))
        if len(k)!=4 or k[3] not in ('true','false') or x['sku'] not in by or x['sku'] in groups.setdefault(k,{}): raise ValueError('Invalid stock policy group.')
        groups[k][x['sku']]=x
    for k,g in groups.items():
        if set(g)!=set(SKU): raise ValueError('Incomplete stock policy group.')
        for z in cat:
            x=g[z['sku']]; eligible=k[3]=='true' or z['hot_service_required'].lower()=='false'
            v=float(x['mean_requests']); q=int(x['target_stock'])
            if x['eligible'].lower()!=str(eligible).lower() or not math.isfinite(v) or v<0 or q<0 or (not eligible and (v>1e-8 or q)): raise ValueError('Inconsistent stock policy.')
    econ=[report['economics'][x['category']] for x in cat]
    for e in econ:
        if not all(math.isfinite(float(e[k])) and float(e[k])>=0 for k in ('price','cost','recovery','shortage','disposal')) or e['recovery']>1: raise ValueError('Invalid scenario economics.')
    return cat,groups,caps,econ

@lru_cache(maxsize=1)
def inputs(): return load_inputs()

def historical_context(history,row,flight_number):
    """Require exact historical aircraft and route, use conservative hot eligibility."""
    r=row.iloc[0]; ac=str(r['Aircraft_Model']); a=norm(ac)
    if not (a.startswith(('airbus a320','airbus a321')) or 'atr' in a): raise ValueError('This aircraft is outside the historical food and drink planning scope.')
    number=''.join(str(flight_number).upper().split())
    mask=history['Flight_Number'].astype(str).str.upper().str.replace(r'\s+','',regex=True).eq(number)
    history=history.loc[mask]
    mask=pd.Series(True,index=history.index)
    for c in ('Origin_IATA','Destination_IATA','Aircraft_Model','Route_Group','Catering_Loading_Airport_IATA','Meal_Window_Type'):
        mask &= history[c].astype(str).str.strip().str.casefold().eq(norm(r[c]))
    cols=['Flight_Date','Flight_Duration_Minutes','Hot_Food_And_Hot_Beverage_Permitted_Flag','Primary_Meal_Item']
    d=history.loc[mask,cols].copy(); dates=pd.to_datetime(d.Flight_Date,errors='coerce')
    if dates.notna().sum()<3: raise ValueError('Not enough matching flight and aircraft history. Choose the historical aircraft shown above.')
    d=d.loc[dates>=dates.max()-pd.Timedelta(days=90)]
    if len(d)<3: raise ValueError('Not enough recent matching flight history.')
    # Phase 2 supports these historical food labels, not bar or other menu-only records.
    names=[x['product'] for x in inputs()[0][:10]]
    supported=d.Primary_Meal_Item.astype(str).map(lambda x:any(x.startswith(n+' (') for n in names))
    if supported.mean()<.70: raise ValueError('Historical menu is outside the supported food and drink planning scope.')
    dur=pd.to_numeric(d.Flight_Duration_Minutes,errors='coerce')
    flag=d.Hot_Food_And_Hot_Beverage_Permitted_Flag.astype(str).str.strip().str.lower()
    hot=bool(a.startswith(('airbus a320','airbus a321')) and dur.notna().all() and (dur>60).all() and flag.isin(TRUE).all())
    return hot, int(len(d)), float(dur.median()) if dur.notna().any() else None

def residual_total_hist(forecast, validation, row):
    # Same model's validation errors; use station/route peers if >=30, else route, else global.
    # Center errors to avoid shifting the selected point forecast systematically.
    f=float(forecast)
    if not math.isfinite(f) or not 0<=f<=500: raise ValueError('Forecast outside supported planning range.')
    v=validation; r=row.iloc[0]
    errors=pd.to_numeric(v['Onboard_Meals_Sold'],errors='coerce')-pd.to_numeric(v['forecast'],errors='coerce')
    valid=np.isfinite(errors); route=v['Route_Group'].astype(str).str.casefold().eq(norm(r['Route_Group']))
    station=v['Catering_Loading_Airport_IATA'].astype(str).str.casefold().eq(norm(r['Catering_Loading_Airport_IATA']))
    for mask,level in [(valid&route&station,'station and route'),(valid&route,'route'),(valid,'all validation records')]:
        if mask.sum()>=30: break
    else: raise ValueError('Insufficient validation errors for stock planning.')
    e=errors[mask].to_numpy(float); totals=np.maximum(0,np.floor(f+e-e.mean()+.5)).astype(int)
    if totals.max()>1000: raise ValueError('Unexpected validation demand range.')
    if f==0: totals[:]=0
    hist=np.bincount(totals).astype(float); return hist/hist.sum(),level,int(len(e))

def marginal_mixture(total_hist,p):
    # Conditional binomial marginals from multinomial allocations; no independence
    # assumption is required for the separable expected-value objective.
    h=np.zeros(len(total_hist),float); p=float(p)
    if not 0<=p<=1: raise ValueError('Invalid product share.')
    if p==0: h[0]=1;return h
    if p==1: return total_hist.copy()
    for n,w in enumerate(total_hist):
        if w==0:continue
        for k in range(n+1):h[k]+=w*math.comb(n,k)*p**k*(1-p)**(n-k)
    return h/h.sum()

def allocate(n,weights):
    if n==0:return np.zeros(len(weights),int)
    raw=n*weights/weights.sum(); q=np.floor(raw).astype(int); order=np.argsort(-(raw-q),kind='stable'); q[order[:n-int(q.sum())]]+=1;return q

def plan(row,forecast,validation,hot,percentile=.90,prepared=None):
    cat,groups,caps,econ=prepared if prepared is not None else inputs(); r=row.iloc[0]
    key=tuple(norm(r[c]) for c in ('Aircraft_Model','Route_Group','Meal_Window_Type'))+(str(bool(hot)).lower(),)
    if key not in groups: raise ValueError('No matching historical food and drink stock policy for this flight type.')
    group=groups[key]; elig=np.array([hot or z['hot_service_required'].lower()=='false' for z in cat]); w=np.array([float(group[s]['mean_requests']) for s in SKU]); w[~elig]=0
    for sl in (slice(0,10),slice(10,21)):
        if w[sl].sum()<=0: raise ValueError('No historical product mix for this flight type.')
        w[sl]/=w[sl].sum()
    total_hist,level,n=residual_total_hist(forecast,validation,row)
    hist=np.array([marginal_mixture(total_hist,p) for p in w]); total=int(math.ceil(forecast)); expected=np.r_[allocate(total,w[:10]),allocate(total,w[10:])]
    floors=np.array([int(z['scenario_minimum_stock']) for z in cat]); floors=np.where(elig,floors,0)
    if total==0: floors[:]=0
    # Same Phase 3 optimizer, plus a requested aggregate stock-protection floor.
    # A total-stock quantile is not a joint SKU availability guarantee.
    targets=optimize(hist,econ,floors,elig,caps)
    if percentile not in (.85,.90,.95,.98):raise ValueError('Invalid stock protection level.')
    total_q=int(np.searchsorted(np.cumsum(total_hist),percentile,side='left'))
    for inds,cap in ((list(range(10)),caps[0]),(list(range(10,21)),caps[1])):
        gains={j:marginal(hist[j],econ[j],cap) for j in inds if elig[j]}
        while targets[inds].sum()<min(total_q,cap):
            cand=[(g[targets[j]],-j) for j,g in gains.items() if targets[j]<cap]
            if not cand:break
            targets[-max(cand)[1]]+=1
    items=[]
    for j,z in enumerate(cat):
        if not elig[j]:continue
        items.append(dict(sku=SKU[j],name=z['product'],category=z['category'],estimated_requests=int(expected[j]),target_stock=int(targets[j]),carryover_allowed=z['category']=='Munchies'))
    return dict(items=items,expected_food=total,expected_drinks=total,food_target=int(targets[:10].sum()),drink_target=int(targets[10:].sum()),hot_service=bool(hot),total_protection_quantile=total_q,protection_capped=bool(total_q>min(caps)),profile_source=group[SKU[0]]['profile_source'],residual_source=level,residual_rows=n,capacity_food=caps[0],capacity_drinks=caps[1],synthetic=True)
