"""Synthetic single-sector inventory optimizer. No real airline policy or costs."""
import numpy as np

# Unit economics in INR: food sale includes bundled drink; drinks have no separate revenue.
# Remaining stock value is a scenario assumption, not an expiry or reuse determination.
ECONOMICS={
 'Super Bowls': dict(price=300,cost=100,recovery=0.35,shortage=25,disposal=5),
 'Munchies': dict(price=200,cost=65,recovery=0.75,shortage=25,disposal=2),
 'Hot beverages': dict(price=0,cost=25,recovery=0.60,shortage=65,disposal=2),
 'Cold beverages': dict(price=0,cost=40,recovery=0.70,shortage=80,disposal=3),
}
MAX_DEMAND=10000

def marginal(hist, econ, limit):
    """Marginal expected objective of increasing stock from q-1 to q.
    E[price*sales-cost*q+recovery*cost*left-disposal*(1-recovery)*left-shortage*missed].
    Recovery fraction is a simplified value/disposal sensitivity assumption.
    """
    if hist.sum()<=0: raise ValueError('Empty demand histogram')
    survival=1-np.cumsum(hist,dtype=float)/hist.sum()
    p=np.zeros(limit); n=min(len(survival),limit); p[:n]=survival[:n]
    leftover=econ['cost']*econ['recovery']-econ['disposal']*(1-econ['recovery'])
    return (econ['price']+econ['shortage'])*p+leftover*(1-p)-econ['cost']

def optimize(histograms, economics, floors, eligible, capacities=(60,50)):
    """Exact discrete optimum for separable concave objective and unit caps by food/drink.
    Floors are hard policy requirements. No weight/cart volume or bundle matching assumed.
    """
    h=np.asarray(histograms); eligible=np.asarray(eligible,bool); floors=np.asarray(floors,int)
    if h.ndim!=2 or len(h)!=21 or len(economics)!=21 or len(floors)!=21 or len(eligible)!=21: raise ValueError('Expected 21 catalogue SKUs')
    if (h<0).any() or (floors<0).any(): raise ValueError('Invalid histogram/floors')
    q=np.where(eligible,floors,0).copy()
    for inds,cap in [(range(10),capacities[0]),(range(10,21),capacities[1])]:
        if cap<0 or q[list(inds)].sum()>cap: raise ValueError('Assortment floors exceed scenario capacity')
        gains={j:marginal(h[j],economics[j],cap) for j in inds if eligible[j]}
        remaining=cap-int(q[list(inds)].sum())
        for _ in range(remaining):
            candidates=[(g[q[j]],-j) for j,g in gains.items() if q[j]<len(g)]
            if not candidates:break
            gain,negj=max(candidates)
            if gain<=1e-9:break
            q[-negj]+=1
    return q

def quantile(hist,p):
    return int(np.searchsorted(np.cumsum(hist),p*hist.sum(),side='left'))

def stats(d,q,econ):
    d=np.asarray(d,dtype=np.int64);q=np.asarray(q,dtype=np.int64)
    sold=np.minimum(d,q);miss=d-sold;left=q-sold
    price=np.array([e['price'] for e in econ]);cost=np.array([e['cost'] for e in econ]);r=np.array([e['recovery'] for e in econ]);pen=np.array([e['shortage'] for e in econ]);disp=np.array([e['disposal'] for e in econ]);
    # Independent stock flows: no paired food+drink service claim.
    revenue=sold*price;proc=q*cost;recovery=left*cost*r;disposal=left*(1-r)*disp;shortage=miss*pen
    return dict(requests=d,stock=q,fulfilled=sold,shortfall=miss,closing=left,scenario_revenue=revenue,procurement=proc,scenario_recovery=recovery,scenario_disposal_cost=disposal,scenario_unrecovered_units=left*(1-r),contribution_proxy=revenue-proc+recovery-disposal,objective=revenue-proc+recovery-disposal-shortage)
