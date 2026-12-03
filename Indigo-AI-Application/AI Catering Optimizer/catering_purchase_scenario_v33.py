"""V3.3 passenger purchasing scenarios, not a fitted conversion-rate model.
Preserves historical forecast and report semantics. No source data writes.
"""
from pathlib import Path
from functools import lru_cache
import json, math
import numpy as np
import pandas as pd
from catering_unified_planner import inputs, norm, SKU, allocate
from catering_pack_optimizer import optimize_packs

@lru_cache(maxsize=1)
def config():
    return json.loads(Path(__file__).with_name('purchase_scenario_v33_config.json').read_text(encoding='utf-8-sig'))

def integer_mean(x):
    return int(math.floor(float(x)+.5))

def historical_meals(history,row,number):
    """Use matching route/aircraft/service history only; no future booking claims."""
    r=row.iloc[0]; number=''.join(str(number).upper().split())
    # Match flight first to avoid materializing strings on all columns.
    d=history.loc[history.Flight_Number.astype(str).str.upper().str.replace(r'\s+','',regex=True).eq(number)]
    for c in ('Origin_IATA','Destination_IATA','Aircraft_Model','Route_Group','Catering_Loading_Airport_IATA','Meal_Window_Type'):
        d=d.loc[d[c].astype(str).str.strip().str.casefold().eq(norm(r[c]))]
    dates=pd.to_datetime(d.Flight_Date,errors='coerce');d=d.loc[dates>=dates.max()-pd.Timedelta(days=90)]
    cols=['Passenger_Count','Prebooked_Paid_Meals_Served','Complimentary_Meals_Served']
    n=d[cols].apply(pd.to_numeric,errors='coerce'); n=n.loc[np.isfinite(n).all(axis=1)&(n>=0).all(axis=1)&(n.Passenger_Count<=600)]
    # Do not assume zero if an obligation count is unavailable.
    if len(n)<3: raise ValueError('Not enough matching passenger and meal history for the purchase scenario.')
    return dict(passengers=integer_mean(n.Passenger_Count.mean()),prebook=integer_mean(n.Prebooked_Paid_Meals_Served.mean()),included=integer_mean(n.Complimentary_Meals_Served.mean()),history_rows=len(n))

def prob(v):
    v=float(v)
    if not math.isfinite(v) or not 0<=v<=1: raise ValueError('Invalid purchase scenario probability.')
    return v

def plan(row,forecast,hot,duration,context,percentile=.9,prepared=None,settings=None,strategy=None,compare_strategies=False):
    cat,groups,_,econ=inputs() if prepared is None else prepared
    cfg=config() if settings is None else settings
    r=row.iloc[0]; a=norm(r['Aircraft_Model']); family='ATR' if 'atr' in a else 'A320' if a.startswith('airbus a320') else 'A321' if a.startswith('airbus a321') else None
    if family is None: raise ValueError('Unsupported aircraft for purchase scenario.')
    duration=float(duration)
    if not math.isfinite(duration) or not 0<duration<=1440: raise ValueError('Historical duration unavailable for purchase scenario.')
    hot=bool(hot and family!='ATR' and duration>60)
    key=tuple(norm(r[c]) for c in ('Aircraft_Model','Route_Group','Meal_Window_Type'))+(str(hot).lower(),)
    if key not in groups: raise ValueError('No matching historical product mix for this flight type.')
    g=groups[key]; elig=np.array([hot or z['hot_service_required'].lower()=='false' for z in cat]);
    # Conservative short-service scenario: no non-water drinks under 30 minutes.
    drinks_allowed=duration>=30
    if not drinks_allowed: elig[10:]=False
    caps=tuple(int(x) for x in cfg['scenario_capacity'][family]);
    if len(caps)!=2 or any(c<1 or c>1000 for c in caps):raise ValueError('Invalid assumed stock capacity.')
    if percentile not in (.85,.90,.95,.98):raise ValueError('Invalid stock protection level.')
    counts=[float(context[k]) for k in ('passengers','prebook','included')]
    if not all(math.isfinite(v) and 0<=v<=600 and v==int(v) for v in counts):raise ValueError('Invalid historical passenger/meal estimate.')
    pax,pre,inc=map(int,counts)
    if pax==0 and (pre or inc):raise ValueError('Meal estimates conflict with zero passengers.')
    # Single meal-service event per entitlement cohort assumed for this scenario.
    # True booking-level overlaps are unavailable. Apply a configurable overlap
    # assumption, prioritize prebooks, then cap combined obligations at pax.
    raw_pre,raw_inc=pre,inc
    pre=min(pre,pax)
    overlap=integer_mean(min(pre,inc)*prob(cfg['entitlement_overlap_share']))
    inc=min(max(0,inc-overlap),pax-pre)
    strategy=strategy or cfg['default_strategy']
    if strategy not in cfg['strategies']:raise ValueError('Unknown catering strategy.')
    # New purchases are separate transactions; entitled passengers can buy extra food.
    # Prebook/included food itself remains outside discretionary stock.
    b=next((x for x in cfg['duration_bands'] if duration<=float(x['max_minutes'])),None)
    if b is None:raise ValueError('No duration band configured.')
    lo,hi=map(prob,b['rate']); snack=prob(b['snack_share'])
    if lo>hi:raise ValueError('Invalid purchase rate range.')
    meal=norm(r['Meal_Window_Type'])
    # Meal-period adjustment affects preference, not observed conversion.
    if 'lunch' in meal or 'dinner' in meal:snack=max(.0,snack-.10)
    if not hot:snack=1.
    only=prob(cfg['drink_only_buyer_share']) if drinks_allowed else 0.
    extra=prob(cfg['extra_snack_probability']); bundle=prob(cfg['bundled_drink_probability']); extra_drink=prob(cfg['extra_snack_drink_probability']); pre_drink=prob(cfg['prebook_drink_probability']); inc_drink=prob(cfg['included_meal_drink_probability'])
    weights=np.array([float(g[s]['mean_requests']) for s in SKU]); weights[~elig]=0
    sw=np.array(cfg['snack_weights'],float)
    if len(sw)!=5 or not np.isfinite(sw).all() or (sw<0).any() or sw.sum()<=0:raise ValueError('Invalid snack mix.')
    sw/=sw.sum()
    # Blend snack-heavy scenario preference and historical simulated SKU mix.
    snackhist=weights[5:10]; sw=(.5*sw+.5*snackhist/snackhist.sum()) if snackhist.sum()>0 else sw
    bw=weights[:5]; dw=weights[10:];
    if hot and bw.sum()<=0:raise ValueError('No bowl mix.')
    if drinks_allowed and dw.sum()<=0:raise ValueError('No beverage mix.')
    fw=np.r_[bw/bw.sum()*(1-snack) if hot else np.zeros(5),sw*snack]
    # Configured preference priors, not observed SKU sales. Historical simulated mix
    # has limited weight because the previous audit showed almost uniform drinks.
    period=next((k for k in ('breakfast','lunch','dinner','snack') if k in meal),'other')
    month=pd.to_datetime(r.get('Flight_Date'),errors='coerce')
    month=int(month.month) if pd.notna(month) else None
    season_adjust=.08 if month in (12,1,2) else -.10 if month in (4,5,6) else 0.
    hot_base=prob(cfg['hot_share'][period])+season_adjust
    def mix(source):
        if not drinks_allowed:return np.zeros(11)
        hs=float(np.clip(hot_base+cfg['source_hot_adjustment'][source],0,1)) if hot else 0.
        hw=np.asarray(cfg['beverage_weights']['hot'],float);cw=np.asarray(cfg['beverage_weights']['cold'],float)
        if len(hw)!=7 or len(cw)!=4 or not np.isfinite(np.r_[hw,cw]).all() or min(hw.min(),cw.min())<0 or min(hw.sum(),cw.sum())<=0:raise ValueError('Invalid beverage weights.')
        w=np.r_[hs*hw/hw.sum(),(1-hs)*cw/cw.sum()];blend=prob(cfg['historical_mix_share'])
        return (1-blend)*w+blend*dw/dw.sum()
    mixes={source:mix(source) for source in ('onboard','prebook','included')}
    sample=int(cfg['samples']);
    if not 512<=sample<=20000:raise ValueError('Invalid simulation sample count.')
    rng=np.random.default_rng(int(cfg['seed']))
    buyers=rng.binomial(pax,rng.uniform(lo,hi,sample)); drink_only=rng.binomial(buyers,only); main=buyers-drink_only
    extras=rng.binomial(main,extra)
    # Exact per-scenario integer baskets. Additional snack may accompany a bowl or snack.
    food=rng.multinomial(main,fw);food[:,5:]+=rng.multinomial(extras,sw)
    if drinks_allowed:
        onboard=rng.binomial(main,bundle)+drink_only+rng.binomial(extras,extra_drink)
        pre_serv=rng.binomial(pre,pre_drink,sample); inc_serv=rng.binomial(inc,inc_drink,sample)
        drinks=sum((rng.multinomial(v,mixes[k]) for k,v in (("onboard",onboard),("prebook",pre_serv),("included",inc_serv))),np.zeros((sample,11),int))
    else:
        onboard=pre_serv=inc_serv=np.zeros(sample,int); drinks=np.zeros((sample,11),int)
    d=np.c_[food,drinks]; total_f=food.sum(axis=1); total_b=drinks.sum(axis=1)
    # Use exact rounded expected category totals, then largest remainder SKU allocation.
    nf=integer_mean(total_f.mean()); nb=integer_mean(total_b.mean()); means=d.mean(axis=0)
    expected=np.r_[allocate(nf,means[:10]),allocate(nb,means[10:])]
    # Dynamic assortment: modest minimum on low demand; no minimum for zero-request SKUs.
    floors=np.array([min(int(z['scenario_minimum_stock']),max(1,math.ceil(means[j]*.5))) if elig[j] and means[j]>0 else 0 for j,z in enumerate(cat)])
    # Pack-aware constrained strategy. The three policies are compared on identical
    # simulated requests; no historical report is overwritten.
    targets,m,quantiles,floors_reduced=optimize_packs(d,econ,elig,floors,caps,cfg,family,duration,pre+inc,percentile,strategy)
    comparison={strategy:m}
    if compare_strategies:
        for k in cfg['strategies']:
            if k!=strategy:
                _,other,_,_=optimize_packs(d,econ,elig,floors,caps,cfg,family,duration,pre+inc,percentile,k)
                comparison[k]=other
    # Include cold zero rows only for recipe schema compatibility; no non-water service.
    items=[dict(sku=SKU[j],name=z['product'],category=z['category'],estimated_requests=int(expected[j]),target_stock=int(targets[j]),carryover_allowed=z['category']=='Munchies') for j,z in enumerate(cat) if elig[j] or (j>=17 and not drinks_allowed)]
    return dict(items=items,expected_food=nf,expected_drinks=nb,food_target=int(targets[:10].sum()),drink_target=int(targets[10:].sum()),hot_service=hot,drinks_allowed=drinks_allowed,protection_capped=bool(targets[:10].sum()<quantiles[0] or targets[10:].sum()<quantiles[1]),assortment_reduced=floors_reduced,profile_source=g[SKU[0]]['profile_source'],capacity_food=caps[0],capacity_drinks=caps[1],synthetic=True,scenario=True,passengers=pax,buyers=integer_mean(buyers.mean()),purchase_rate_range=[lo,hi],prebook_estimate=pre,included_estimate=inc,drink_sources=dict(onboard=round(float(onboard.mean()),2),prebook=round(float(pre_serv.mean()),2),included=round(float(inc_serv.mean()),2)),expected_extra_snacks=round(float(extras.mean()),2),historical_reference_forecast=float(forecast),same_scenario_comparison=comparison,strategy=strategy,resources=m["resources"],resource_limits=m["limits"],estimated_pack_purchase_cost_inr=m["assumed_full_pack_purchase_cost_inr"],raw_prebook_estimate=raw_pre,raw_included_estimate=raw_inc,assumed_overlap=overlap,entitlement_adjustment=raw_pre+raw_inc-pre-inc,beverage_preferences={k:v.tolist() for k,v in mixes.items()},menu_catalogue=cfg["menu_catalogue"],historical_menu_only=True,historical_meal_rows=context.get('history_rows'),food_protection_quantile=quantiles[0],drink_protection_quantile=quantiles[1],expected_food_fulfillment=round(float(np.minimum(food,targets[:10]).sum()/max(1,food.sum())),4),expected_drink_fulfillment=round(float(np.minimum(drinks,targets[10:]).sum()/max(1,drinks.sum())),4))
