"""Regression test for V3.3 manual passenger input (fixture data only)."""
from copy import deepcopy
import pandas as pd
from catering_future_forecast import parse_total_passengers, passenger_meal_context, PAGE
from catering_purchase_scenario_v33 import plan, config
from catering_beverage_supplies import load_recipes, supply_plan
from selftest_unified_planner import fixture

def main():
    for value in (None, '', ' ', 'abc', -1, 0, 1.5, '181.5', 601, True, float('nan'), float('inf'), [], {}):
        try:
            parse_total_passengers(value)
        except ValueError:
            pass
        else:
            raise AssertionError(f'Invalid input accepted: {value!r}')
    for value in (1, '181', 600):
        assert parse_total_passengers(value)==int(value)
    history=dict(passengers=181,prebook=40,included=44,history_rows=73)
    assert passenger_meal_context(history,None)==history
    assert passenger_meal_context(history,181)==history
    assert passenger_meal_context(history,90)==dict(passengers=90,prebook=20,included=22,history_rows=73)
    assert passenger_meal_context(history,220)==dict(passengers=220,prebook=49,included=53,history_rows=73)
    assert history['passengers']==181
    cat,groups,caps,econ=fixture()
    for z in cat:
        if z['sku'] in load_recipes():z['product']=load_recipes()[z['sku']]['product']
    row=pd.DataFrame([dict(Aircraft_Model='Airbus A321neo',Route_Group='DOMESTIC_INTERCITY',Meal_Window_Type='Breakfast',Catering_Loading_Airport_IATA='BOM',Origin_IATA='BOM',Destination_IATA='DEL',Flight_Date=pd.Timestamp('2026-12-04'))])
    settings=deepcopy(config());settings['samples']=512
    results=[]
    for n in (90,181,220):
        context=passenger_meal_context(history,n)
        p=plan(row,23,True,98,context,.9,(cat,groups,caps,econ),settings)
        assert p['passengers']==n
        assert p['buyers']<=n and p['prebook_estimate']+p['included_estimate']<=n
        assert p['raw_prebook_estimate']==context['prebook'] and p['raw_included_estimate']==context['included']
        b=supply_plan(p);assert b['hot_servings']+b['cold_servings']==p['drink_target']
        results.append(p)
        print(f"[OK] {n} passengers -> {p['buyers']} estimated buyers; food {p['expected_food']}/{p['food_target']}; drinks {p['expected_drinks']}/{p['drink_target']}")
    for k in ('buyers','expected_food','expected_drinks'):
        assert results[0][k]<results[1][k]<results[2][k], k
    assert 'name="total_passengers"' in PAGE and 'id="totalPassengers"' in PAGE
    assert 'Total passengers: ' in PAGE and 'Estimated purchasing passengers: ' in PAGE
    print('[OK] Input validation, historical audit fallback, meal scaling, real V3.3 optimizer fixture, preparation totals and frontend labels.')

if __name__=='__main__':main()
