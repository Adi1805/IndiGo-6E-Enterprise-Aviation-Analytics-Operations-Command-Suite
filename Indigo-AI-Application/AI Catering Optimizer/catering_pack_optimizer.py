"""V3.3 simulated pack-aware stock planning. Assumptions, not certified limits."""
import numpy as np
from catering_beverage_supplies import load_recipes


def optimize_packs(d, econ, eligible, floors, caps, cfg, family, duration, obligations, percentile, strategy):
    """Feasible discrete greedy search across quantities, including pack-boundary jumps.
    Not a proof of global optimality. All strategies see the same baskets.
    Limits apply to the modeled scope only; not actual aircraft galley capacity.
    """
    p=cfg['physical'][family]; r=load_recipes(); n=21
    # capacity available to this incremental plan; separate reserved food not stocked here.
    service=max(0.,duration-p['nonservice_minutes'])*60*p['parallel_service_staff']-obligations*p['reserved_meal_seconds']
    limits=np.array([caps[0],caps[1],p['weight_kg'],p['volume_l'],max(0,service)],float)
    if not np.isfinite(limits).all() or (limits<0).any():raise ValueError('Invalid assumed resources.')
    opts=[]; qs=[]; missfactor=cfg['strategies'][strategy]
    # Use an incremental service-time allowance for handling each additional item.
    for j in range(n):
        cap=caps[0 if j<10 else 1]; q=np.arange(cap+1 if eligible[j] else 1); qs.append(q)
        e=econ[j]; hist=np.bincount(d[:,j],minlength=len(q)); survival=1-np.cumsum(hist,dtype=float)/len(d); sold=np.r_[0.,np.cumsum(survival[:len(q)-1])]; miss=np.maximum(0,d[:,j].mean()-sold)
        if j<10:
            k='bowls' if j<5 else 'snacks'; z=cfg['item_resources'][k]
            cost=q*e['cost']; recovery=(q-sold)*e['cost']*e['recovery']; disposal=(q-sold)*(1-e['recovery'])*e['disposal']
            kg=q*z['kg']; vol=q*z['litres']; sec=q*z['seconds']
        else:
            key=f'BEV_{j-9:02}'; rec=r[key]; z=cfg['beverage_pack_resources'][key]
            packs=np.ceil(q*float(rec['per_serving'])/float(rec['pack_size'])); hot=j<17
            cost=packs*z['pack_cost_inr']+q*(cfg['cup_cost_inr']+(cfg['stirrer_cost_inr'] if hot else 0))
            # No automatic credit for opened beverage packs or surplus ingredients.
            recovery=np.zeros(len(q)); disposal=np.zeros(len(q))
            kg=packs*z['pack_kg']+q*(cfg['cup_kg']+(float(rec['water_ml'])/1000 if hot else 0))
            vol=packs*z['pack_l']+q*cfg['cup_l']; sec=q*cfg['item_resources']['hot_drinks' if hot else 'cold_drinks']['seconds']
        # Drink-only revenue excluded: no verified standalone menu pricing.
        contribution=sold*e['price']-cost+recovery-disposal
        obj=contribution-miss*e['shortage']*missfactor
        resource=np.stack([q if j<10 else q*0,q if j>=10 else q*0,kg,vol,sec],axis=1)
        opts.append(dict(cost=cost,contribution=contribution,obj=obj,resource=resource))
    q=np.zeros(n,dtype=int); used=np.zeros(5); floor_reduced=False
    # Optional assortment floors, never force an infeasible load. Deterministic fair rounds.
    for level in range(1,int(max(floors,default=0))+1):
        for j in range(n):
            if floors[j]<level or q[j]!=level-1:continue
            if level>=len(qs[j]):floor_reduced=True;continue
            delta=opts[j]['resource'][level]-opts[j]['resource'][q[j]]
            if np.all(used+delta<=limits+1e-9):q[j]=level;used+=delta
            else:floor_reduced=True
    totalq=[int(np.quantile(d[:,:10].sum(1),percentile,method='higher')),int(np.quantile(d[:,10:].sum(1),percentile,method='higher'))]
    # Stock protection is a soft aggregate goal. Not an SKU fill guarantee.
    # Add a configured value for meeting aggregate protection; report any unmet goal.
    bonus=cfg['protection_value_inr']*missfactor
    for _ in range(int(sum(caps))):
        best=None
        for j,o in enumerate(opts):
            old=q[j]; cand=qs[j][old+1:]
            if not len(cand):continue
            res=o['resource'][cand]-o['resource'][old]
            feasible=np.all(res+used<=limits+1e-9,axis=1)
            gap=max(0,totalq[j>=10]-used[int(j>=10)])
            value=o['obj'][cand]-o['obj'][old]+bonus*np.minimum(cand-old,gap)
            # Prefer value per added planned serving, but allow profitable pack jumps.
            scores=np.where(feasible,value/(cand-old),-np.inf); k=int(np.argmax(scores))
            if scores[k]>1e-8 and (best is None or scores[k]>best[0]):best=(float(scores[k]),j,int(cand[k]),res[k])
        if best is None:break
        _,j,new,delta=best;q[j]=new;used+=delta
    def metrics(stock):
        stock=np.asarray(stock,int); miss=np.maximum(d-stock,0);close=np.maximum(stock-d,0)
        # Can evaluate previous policy even when infeasible, if within per-category option lengths.
        costs=sum(o['cost'][v] for o,v in zip(opts,stock)); contrib=sum(o['contribution'][v] for o,v in zip(opts,stock)); resources=sum((o['resource'][v] for o,v in zip(opts,stock)),np.zeros(5))
        return dict(food_stock=int(stock[:10].sum()),drink_stock=int(stock[10:].sum()),mean_food_unmet=round(float(miss[:,:10].sum(1).mean()),3),mean_drink_unmet=round(float(miss[:,10:].sum(1).mean()),3),mean_closing_units=round(float(close.sum(1).mean()),3),assumed_full_pack_purchase_cost_inr=round(float(costs),2),contribution_proxy_inr=round(float(contrib),2),food_fill=round(float(np.minimum(d[:,:10],stock[:10]).sum()/max(1,d[:,:10].sum())),4),drink_fill=round(float(np.minimum(d[:,10:],stock[10:]).sum()/max(1,d[:,10:].sum())),4),resources=dict(zip(('food_units','drink_servings','weight_kg','volume_l','service_seconds'),map(lambda x:round(float(x),5),resources))))
    m=metrics(q); m['limits']=dict(zip(('food_units','drink_servings','weight_kg','volume_l','service_seconds'),map(float,limits)))
    assert np.all(used<=limits+1e-7)
    return q,m,totalq,floor_reduced
