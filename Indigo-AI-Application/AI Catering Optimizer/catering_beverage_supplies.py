"""Convert existing simulated serving targets to illustrative physical supplies.
No changes to demand, costs, approved recipes, or aircraft water uplift.
"""
import json
from pathlib import Path
from decimal import Decimal, ROUND_CEILING
from functools import lru_cache

CONFIG=Path(__file__).with_name('beverage_supply_config.json')
SKU={f'BEV_{i:02}' for i in range(1,12)}
HOT={f'BEV_{i:02}' for i in range(1,8)}

def positive(v, label, allow_zero=False):
    try: d=Decimal(str(v))
    except Exception as e: raise ValueError(f'Invalid {label}') from e
    if not d.is_finite() or d<0 or (not allow_zero and d==0) or d>1000000: raise ValueError(f'Invalid {label}')
    return d

@lru_cache(maxsize=1)
def load_recipes():
    return json.loads(CONFIG.read_text(encoding='utf-8-sig'))['recipes']

def number(d):
    return int(d) if d==d.to_integral_value() else float(d)

def supply_plan(plan, recipes=None):
    recipes=load_recipes() if recipes is None else recipes
    if set(recipes)!=SKU: raise ValueError('Beverage recipe configuration must cover all 11 historical beverage codes.')
    hot=[]; cold=[]; seen=set(); water=Decimal(0)
    for item in plan['items']:
        sku=item['sku']
        if not sku.startswith('BEV_'): continue
        if sku not in SKU or sku in seen: raise ValueError('Unknown or duplicate beverage SKU.')
        seen.add(sku); r=recipes[sku]; ishot=sku in HOT
        if item['name']!=r['product'] or item['category']!=('Hot beverages' if ishot else 'Cold beverages'): raise ValueError('Recipe and historical menu do not match: '+sku)
        if ishot and not plan['hot_service']: raise ValueError('Ineligible hot beverage in stock plan.')
        unit=r['unit']; per=positive(r['per_serving'],sku+' portion'); pack=positive(r['pack_size'],sku+' pack'); w=positive(r['water_ml'],sku+' water',True)
        if ishot and (unit not in ('g','bags','portions') or w<=0) or not ishot and (unit!='ml' or w!=0): raise ValueError('Invalid recipe type: '+sku)
        if unit in ('bags','portions') and (per%1 or pack%1): raise ValueError('Discrete portions must be whole numbers.')
        q=positive(item['target_stock'],'stock',True); expected=positive(item['estimated_requests'],'requests',True)
        if q%1 or expected%1: raise ValueError('Serving counts must be whole numbers.')
        needed=q*per; packs=int((needed/pack).to_integral_value(rounding=ROUND_CEILING)); provided=pack*packs
        water+=q*w
        row=dict(sku=sku,name=item['name'],material=r['material'],expected_servings=int(expected),recommended_servings=int(q),unit=unit,quantity_required=number(needed),pack_size=number(pack),packs_to_load=packs,quantity_loaded=number(provided),pack_surplus=number(provided-needed),water_ml=number(q*w))
        (hot if ishot else cold).append(row)
    if seen!=(SKU if plan['hot_service'] else SKU-HOT): raise ValueError('Incomplete beverage plan.')
    hs=sum(x['recommended_servings'] for x in hot); cs=sum(x['recommended_servings'] for x in cold)
    if hs+cs!=plan['drink_target'] or sum(x['expected_servings'] for x in hot+cold)!=plan['expected_drinks']: raise ValueError('Beverage serving totals do not reconcile.')
    return dict(hot=hot,cold=cold,hot_servings=hs,cold_servings=cs,hot_cups=hs,cold_cups=cs,stirrers=hs,hot_preparation_water_ml=number(water),cold_liquid_required_ml=sum(x['quantity_required'] for x in cold),cold_liquid_loaded_ml=sum(x['quantity_loaded'] for x in cold),synthetic=True)
