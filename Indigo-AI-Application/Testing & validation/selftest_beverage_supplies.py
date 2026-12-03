from copy import deepcopy
from catering_beverage_supplies import supply_plan, load_recipes
from selftest_unified_planner import fixture
from catering_unified_planner import plan
import pandas as pd
import numpy as np


def scenario(hot, targets=3):
    recipes=load_recipes()
    rows=[dict(sku=k,name=r['product'],category='Hot beverages' if int(k[-2:])<=7 else 'Cold beverages',estimated_requests=targets,target_stock=targets) for k,r in recipes.items() if hot or int(k[-2:])>7]
    return dict(items=rows,hot_service=hot,drink_target=targets*len(rows),expected_drinks=targets*len(rows))


def test():
    s=supply_plan(scenario(True));assert s['hot_servings']==21 and s['cold_servings']==12
    assert s['hot_preparation_water_ml']==3150 and s['cold_liquid_required_ml']==1800 and s['cold_liquid_loaded_ml']==3600
    assert s['hot_cups']==21 and s['cold_cups']==12 and s['stirrers']==21
    a=next(r for r in s['hot'] if r['sku']=='BEV_03'); assert (a['quantity_required'],a['packs_to_load'],a['pack_surplus'])==(42,1,58)
    b=supply_plan(scenario(True,12));a=next(r for r in b['hot'] if r['sku']=='BEV_03'); assert (a['quantity_required'],a['packs_to_load'],a['quantity_loaded'])==(168,2,200)
    c=supply_plan(scenario(False));assert not c['hot'] and c['hot_cups']==c['stirrers']==c['hot_preparation_water_ml']==0
    for hot in (True,False):
        for n in range(51):
            x=supply_plan(scenario(hot,n));assert x['hot_servings']+x['cold_servings']==scenario(hot,n)['drink_target']
            for r in x['hot']+x['cold']:
                assert r['quantity_loaded']>=r['quantity_required'] and 0<=r['pack_surplus']<r['pack_size']
                assert n or r['packs_to_load']==0
    for mode in ('negative','mismatch','ineligible','missing','fraction'):
        d=scenario(True)
        if mode=='negative':d['items'][0]['target_stock']=-1
        if mode=='mismatch':d['items'][0]['name']='Wrong item'
        if mode=='ineligible':d['hot_service']=False
        if mode=='missing':d['items'].pop()
        if mode=='fraction':d['items'][0]['target_stock']=1.5
        try:supply_plan(d)
        except ValueError:pass
        else:raise AssertionError(mode+' accepted')
    # End-to-end optimizer -> supplies, using real recipe SKU names in fixture.
    cat,groups,caps,econ=fixture()
    for z in cat:
        if z['sku'] in load_recipes():z['product']=load_recipes()[z['sku']]['product']
    row=pd.DataFrame([dict(Aircraft_Model='Airbus A321neo',Route_Group='DOMESTIC_INTERCITY',Meal_Window_Type='Breakfast',Catering_Loading_Airport_IATA='BOM')]);v=pd.DataFrame(dict(Route_Group=['DOMESTIC_INTERCITY']*100,Catering_Loading_Airport_IATA=['BOM']*100,Onboard_Meals_Sold=np.tile([12,16,20,24,28],20),forecast=[20]*100))
    for hot in (True,False):
        for f in (0,8.2,23,40):
            p=plan(row,f,v,hot,.9,(cat,groups,caps,econ));original=deepcopy(p);sup=supply_plan(p);assert p==original and sup['hot_servings']+sup['cold_servings']==p['drink_target']
    print('[OK] Beverage conversion, pack rounding, serving reconciliation, no hot supplies on ineligible flights, zero demand, invalid input rejection and optimizer integration')

if __name__=='__main__':test()
