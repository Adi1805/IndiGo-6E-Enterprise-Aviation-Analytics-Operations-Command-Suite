from pathlib import Path
import csv, json, tempfile
import numpy as np
import pandas as pd
import catering_unified_planner as u
from catering_inventory_v3 import ECONOMICS

def fixture():
    cats=['Super Bowls']*5+['Munchies']*5+['Hot beverages']*7+['Cold beverages']*4
    names=['Poha','Rava Upma','Chicken Noodles','Dal Chawal','Veg Noodles','Smoked Almonds','Salted Cashew Nuts','Blueberry Cookies','Sugar-free Multigrain Cookies','Snack of the Day']+['Drink '+str(i) for i in range(11)]
    cat=[dict(sku=s,product=n,category=c,hot_service_required=str(c in ('Super Bowls','Hot beverages')),scenario_minimum_stock=str(3 if c!='Hot beverages' else 2)) for s,n,c in zip(u.SKU,names,cats)]
    policy=[]
    for ac in ('Airbus A321neo','ATR 72-600'):
        for hot in (True,False):
            for z in cat:
                eligible=hot or z['hot_service_required']=='False';policy.append(dict(group=f'{ac}|DOMESTIC_INTERCITY|Breakfast|{hot}',sku=z['sku'],eligible=str(eligible),mean_requests='2' if eligible else '0',target_stock='3' if eligible else '0',profile_source='exact_group'))
    return u.prepare(cat,policy,dict(synthetic=True,capacities=dict(food_units=60,beverage_units=50),economics=ECONOMICS))

def test():
    prep=fixture();row=pd.DataFrame([dict(Aircraft_Model='Airbus A321neo',Route_Group='DOMESTIC_INTERCITY',Meal_Window_Type='Breakfast',Catering_Loading_Airport_IATA='BOM',Origin_IATA='BOM',Destination_IATA='DEL')]);v=pd.DataFrame(dict(Route_Group=['DOMESTIC_INTERCITY']*100,Catering_Loading_Airport_IATA=['BOM']*100,Onboard_Meals_Sold=np.tile([12,16,20,24,28],20),forecast=[20]*100))
    cases=[]
    for hot in (True,False):
        for f in (0,8.2,19,24,40,80):
            for pct in (.85,.9,.95,.98):
                p=u.plan(row,f,v,hot,pct,prep); it=p['items']; assert sum(x['estimated_requests'] for x in it if x['sku'].startswith('FOOD'))==p['expected_food']==int(np.ceil(f));assert sum(x['estimated_requests'] for x in it if x['sku'].startswith('BEV'))==p['expected_drinks']; assert sum(x['target_stock'] for x in it if x['sku'].startswith('FOOD'))==p['food_target']<=60; assert sum(x['target_stock'] for x in it if x['sku'].startswith('BEV'))==p['drink_target']<=50; assert len(it)==(21 if hot else 9); assert all(x['carryover_allowed']==(x['category']=='Munchies') for x in it);assert f!=0 or p['food_target']==p['drink_target']==0;cases.append(p)
    assert u.plan(row,40,v,True,.9,prep)['food_target']>u.plan(row,8,v,True,.9,prep)['food_target']
    h=np.array([.25,.5,.25]); a=u.marginal_mixture(h,.3); assert abs(a.sum()-1)<1e-10 and abs(a@np.arange(3)-.3)<1e-10
    prior=u.inputs;u.inputs=lambda:prep
    try:
        hist=pd.concat([row]*4,ignore_index=True);hist['Flight_Number']='6E123';hist['Flight_Date']=pd.date_range('2026-09-01',periods=4);hist['Flight_Duration_Minutes']=90;hist['Hot_Food_And_Hot_Beverage_Permitted_Flag']='yes';hist['Primary_Meal_Item']='Poha (test)';assert u.historical_context(hist,row,'6E123')[0]
        hist.loc[0,'Flight_Duration_Minutes']=60;assert not u.historical_context(hist,row,'6E123')[0]
        try:u.historical_context(hist,row,'6E999');raise AssertionError('No-history input accepted')
        except ValueError:pass
    finally:u.inputs=prior
    print('[OK] 48 forecast/eligibility/protection scenarios, reconciled targets, dynamic stock, exact-flight checks and zero demand')
    root=Path(__file__).resolve().parent
    if (root/'catering_v3_phase3'/'optimized_group_stock_policy.csv').is_file():
        cat,groups,caps,econ=u.load_inputs(root);print('[OK] Real local Phase 2/3 files loaded:',len(groups),'groups;',len(cat),'products; capacities',caps)
    else:print('[NOTE] Local Phase 2/3 outputs not present; fixture tests only.')
if __name__=='__main__':test()
