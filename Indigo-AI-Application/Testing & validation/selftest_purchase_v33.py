from copy import deepcopy
import pandas as pd
from selftest_unified_planner import fixture
from catering_purchase_scenario_v33 import plan, config
from catering_beverage_supplies import supply_plan,load_recipes

def main():
    cat,groups,caps,econ=fixture();recipes=load_recipes()
    for z in cat:
        if z['sku'] in recipes:z['product']=recipes[z['sku']]['product']
    base=deepcopy(groups)
    for aircraft in ('airbus a320neo','airbus a321neo','atr 72-600'):
        for meal in ('breakfast','lunch','dinner','evening snack'):
            for hot in ('true','false'):
                groups[(aircraft,'domestic_intercity',meal,hot)]=deepcopy(base[('airbus a321neo','domestic_intercity','breakfast',hot)])
    prep=(cat,groups,caps,econ); cfg=deepcopy(config());cfg['samples']=512
    row=pd.DataFrame([dict(Aircraft_Model='Airbus A321neo',Route_Group='DOMESTIC_INTERCITY',Meal_Window_Type='Breakfast',Catering_Loading_Airport_IATA='BOM',Origin_IATA='BOM',Destination_IATA='DEL',Flight_Date=pd.Timestamp('2026-12-04'))])
    def run(pax,pre,inc,dur,pct=.9,**kw):
        return plan(row,23,True,dur,dict(passengers=pax,prebook=pre,included=inc),pct,prep,kw.pop('settings',cfg),**kw)
    cases=0
    for aircraft in ('ATR 72-600','Airbus A320neo','Airbus A321neo'):
        row.loc[0,'Aircraft_Model']=aircraft
        for dur in (25,30,60,61,90,180,289):
            for pax in (0,70 if aircraft.startswith('ATR') else 180):
                p=run(pax,min(40,pax),min(44,pax),dur,compare_strategies=True);cases+=1
                assert p['buyers']<=pax and p['prebook_estimate']+p['included_estimate']<=pax
                for prefix,kind in [('FOOD','food'),('BEV','drink')]:
                    items=[x for x in p['items'] if x['sku'].startswith(prefix)]
                    assert sum(x['estimated_requests'] for x in items)==p['expected_food' if kind=='food' else 'expected_drinks']
                    assert sum(x['target_stock'] for x in items)==p[kind+'_target']
                b=supply_plan(p);assert b['hot_servings']+b['cold_servings']==p['drink_target']
                assert p['hot_service']==(not aircraft.startswith('ATR') and dur>60)
                if dur<30:assert p['drink_target']==p['expected_drinks']==0
                if pax==0:assert p['food_target']==p['drink_target']==0
                for m in p['same_scenario_comparison'].values():
                    assert all(m['resources'][k]<=v+1e-4 for k,v in m['limits'].items())
                actual=sum(x['packs_to_load']*cfg['beverage_pack_resources'][x['sku']]['pack_cost_inr'] for x in b['hot']+b['cold'])+b['hot_cups']*(cfg['cup_cost_inr']+cfg['stirrer_cost_inr'])+b['cold_cups']*cfg['cup_cost_inr']+sum(x['target_stock']*econ[int(x['sku'][-2:])-1]['cost'] for x in p['items'] if x['sku'].startswith('FOOD'))
                assert abs(actual-p['estimated_pack_purchase_cost_inr'])<.01
    row.loc[0,'Aircraft_Model']='Airbus A321neo';p=run(181,40,44,98,settings=config(),compare_strategies=True)
    assert p==run(181,40,44,98,settings=config(),compare_strategies=True)
    assert p['entitlement_adjustment']==4 and p['raw_included_estimate']==44
    assert p['drink_sources']['onboard']<p['buyers'] and p['drink_sources']['prebook']<40
    breakfast=p['beverage_preferences']['onboard'];row.loc[0,'Meal_Window_Type']='Lunch';l=run(181,40,44,98);assert sum(breakfast[:7])>sum(l['beverage_preferences']['onboard'][:7]);assert max(breakfast)>min(breakfast)
    row.loc[0,'Meal_Window_Type']='Breakfast';row.loc[0,'Flight_Date']=pd.Timestamp('2027-05-01');summer=run(181,40,44,98);assert sum(breakfast[:7])>sum(summer['beverage_preferences']['onboard'][:7])
    constrained=deepcopy(cfg);constrained['scenario_capacity']['A321']=[2,2];z=run(181,40,44,98,settings=constrained);assert z['food_target']<=2 and z['drink_target']<=2 and z['protection_capped']
    print(f'[OK] {cases} aircraft/duration/pax cases x 3 strategies; entitlement caps, preference, season, deterministic scenarios, full-pack reconciliation, physical limits and BOM')
    import json
    print('[EXAMPLE] '+json.dumps({k:p[k] for k in ['passengers','buyers','expected_food','expected_drinks','food_target','drink_target','drink_sources','entitlement_adjustment','same_scenario_comparison']}))
if __name__=='__main__':main()
