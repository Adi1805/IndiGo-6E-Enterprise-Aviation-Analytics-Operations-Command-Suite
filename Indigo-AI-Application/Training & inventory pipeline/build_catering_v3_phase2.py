"""Offline, explicitly synthetic SKU scenarios. Never changes source or trained models.
Requires pandas, numpy, pyarrow. No HTTP training or live operations.
"""
from pathlib import Path
import argparse, json, shutil, tempfile, os
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parent
START=pd.Timestamp('2025-09-01'); END=pd.Timestamp('2026-09-30'); CUTOFF=pd.Timestamp('2026-06-04')
# Historical labels in the user's audit, not verified per-product transactions.
FOOD=['Poha','Rava Upma','Chicken Noodles','Dal Chawal','Veg Noodles','Smoked Almonds','Salted Cashew Nuts','Blueberry Cookies','Sugar-free Multigrain Cookies','Snack of the Day']
DRINK=['Masala Tea (Low sugar)','Hot Chocolate','Masala Tea','Black Tea (Darjeeling)','Black Coffee (Without sugar)','Calming Blue (Masala)','Cappuccino','Aerated Soft Drink (Zero Sugar)','Aerated Soft Drink','Spiced Buttermilk','Beverage of the Day (Mixed Fruit Juice / Coco Litchi)']
NAMES=FOOD+DRINK; CATS=['Super Bowls']*5+['Munchies']*5+['Hot beverages']*7+['Cold beverages']*4
SKU=[f'FOOD_{i+1:02}' for i in range(10)]+[f'BEV_{i+1:02}' for i in range(11)]
HOT=np.array([1]*5+[0]*5+[1]*7+[0]*4,dtype=bool)
COLS=['Catering_Fact_Key','Operation_Key','Flight_Date','Flight_Number','Origin_IATA','Destination_IATA','Aircraft_Model','Route_Group','Meal_Window_Type','Flight_Duration_Minutes','Passenger_Count','Onboard_Meals_Sold','Primary_Meal_Item','Primary_Beverage_Name','Hot_Food_And_Hot_Beverage_Permitted_Flag']
# Scenario policy, not an IndiGo standard. No monetary or shelf-life evidence assumed.
MIN=np.array([3]*5+[5,5,5,3,5]+[2]*7+[3]*4)

def normalize(a):
    a=a.copy(); a['Flight_Date']=pd.to_datetime(a.Flight_Date,errors='coerce').dt.normalize()
    for c in ['Aircraft_Model','Meal_Window_Type','Route_Group']:
        a[c]=a[c].astype('string').fillna('UNSPECIFIED').str.strip()
    a['food_index']=-1
    for i,name in enumerate(FOOD):
        a.loc[a.Primary_Meal_Item.astype('string').str.startswith(name+' (',na=False),'food_index']=i
    a['drink_index']=a.Primary_Beverage_Name.map({s:i for i,s in enumerate(DRINK)}).fillna(-1).astype(int)
    sales=pd.to_numeric(a.Onboard_Meals_Sold,errors='coerce')
    valid=sales.notna() & np.isfinite(sales) & sales.ge(0) & sales.le(10000) & sales.eq(np.floor(sales))
    a['source_sales']=sales.where(valid).astype('Int64')
    a['valid']=valid & a.Flight_Date.between(START,END)
    flag=a.Hot_Food_And_Hot_Beverage_Permitted_Flag.astype('string').str.strip().str.lower()
    allow=flag.isin(['true','1','1.0','yes','y','permitted','allowed'])
    a['flag_unknown']=~flag.isin(['true','1','1.0','yes','y','permitted','allowed','false','0','0.0','no','n','not permitted','not allowed'])
    dur=pd.to_numeric(a.Flight_Duration_Minutes,errors='coerce')
    air=a.Aircraft_Model.str.fullmatch(r'Airbus A32[01].*',case=False,na=False)
    a['hot_allowed']=allow & air & dur.gt(60)
    a['supported']=a.valid & a.food_index.ge(0) & (air | a.Aircraft_Model.str.contains('ATR',case=False,na=False))
    return a

def profiles(batches):
    # Freeze simulation priors before the historical validation boundary.
    sums={}; counts={}; labels={}; drinks={}
    for a in batches:
        a=normalize(a); a=a.loc[a.supported & a.Flight_Date.lt(CUTOFF)]
        for keys,g in a.groupby(['Aircraft_Model','Route_Group','Meal_Window_Type'],sort=False):
            for k in [tuple(keys), (keys[0],), ()]:
                sums[k]=sums.get(k,0)+int(g.source_sales.sum());counts[k]=counts.get(k,0)+len(g)
                labels[k]=labels.get(k,np.zeros(10,dtype=np.int64))+np.bincount(g.food_index,minlength=10)
                b=g.drink_index.to_numpy();drinks[k]=drinks.get(k,np.zeros(11,dtype=np.int64))+np.bincount(b[b>=0],minlength=11)
    if not counts.get((),0):raise ValueError('No supported pre-validation training records; check source schema and catalogue')
    return sums,counts,labels,drinks

def allocate(n,p,rng=None):
    """Integer apportionment, or multinomial simulation; row totals exact."""
    n=np.asarray(n,dtype=np.int64);p=np.asarray(p,dtype=float);p=p/p.sum(axis=1,keepdims=True)
    if rng is None:
        raw=n[:,None]*p; out=np.floor(raw).astype(np.int64);left=n-out.sum(axis=1)
        order=np.argsort(-(raw-out),axis=1,kind='stable'); rank=np.argsort(order,axis=1);return out+(rank<left[:,None])
    out=np.zeros_like(p,dtype=np.int64); remaining=n.copy()
    for j in range(p.shape[1]-1):
        denom=p[:,j:].sum(axis=1);prob=np.divide(p[:,j],denom,out=np.zeros(len(n)),where=denom>0)
        out[:,j]=rng.binomial(remaining,np.clip(prob,0,1));remaining-=out[:,j]
    out[:,-1]=remaining
    return out

def scenario(a,prof,rng):
    a=a.reset_index(drop=True); n=len(a); sums,counts,labels,drinks=prof
    f=np.empty((n,10));b=np.empty((n,11));mean=np.empty(n)
    for key,idx in a.groupby(['Aircraft_Model','Route_Group','Meal_Window_Type'],sort=False).indices.items():
        k=next(k for k in [tuple(key),(key[0],),()] if counts.get(k,0)>=20 or k==())
        f[idx]=labels[k]+1.;b[idx]=drinks[k]+1.;mean[idx]=sums[k]/counts[k]
    allowed=~HOT[None,:] | a.hot_allowed.to_numpy(dtype=bool)[:,None]
    f*=allowed[:,:10];b*=allowed[:,10:]
    actual=a.source_sales.to_numpy(dtype=np.int64)
    food=allocate(actual,f,rng)
    # One illustrative bundled drink request per allocated food purchase. NOT extra paid sales.
    beverage=allocate(actual,b,rng)
    anchor=np.column_stack([food,beverage]);
    # Fixed pre-validation profile policy, independent of current sales. Stock floors are explicit assumptions.
    base=np.ceil(mean*1.2).astype(int)
    stock=np.column_stack([allocate(base,f),allocate(base,b)])
    stock=np.maximum(stock,MIN[None,:])*allowed
    # All scenarios independent: no invented tail or carryover, no unobserved demand estimates.
    sold=np.minimum(stock,anchor); missed=anchor-sold; closing=stock-sold
    assert (anchor[:,:10].sum(axis=1)==actual).all()
    assert (anchor[:,10:].sum(axis=1)==actual).all()
    assert not (anchor[~allowed] != 0).any()
    assert not (stock[~allowed] != 0).any()
    assert (stock==sold+closing).all() and (anchor==sold+missed).all()
    return allowed,anchor,stock,sold,missed,closing

def run(source,dest,seed,batch_size,limit=None):
    import pyarrow as pa
    import pyarrow.parquet as pq
    if dest.exists():raise FileExistsError(f'Output exists: {dest}. Choose a new --output directory; nothing overwritten.')
    pf=pq.ParquetFile(source); missing=set(COLS)-set(pf.schema_arrow.names)
    if missing:raise ValueError(f'Missing columns: {sorted(missing)}')
    def batches():
        left=limit
        for batch in pf.iter_batches(batch_size=batch_size,columns=COLS):
            a=batch.to_pandas()
            if left is not None:
                a=a.iloc[:left];left-=len(a)
            if len(a):yield a
            if left is not None and left<=0:break
    print('[1/3] Build frozen pre-validation scenario profiles',flush=True); prof=profiles(batches())
    dest.parent.mkdir(parents=True,exist_ok=True); temp=Path(tempfile.mkdtemp(prefix=dest.name+'_tmp_',dir=dest.parent));writers={};rng=np.random.default_rng(seed)
    report=dict(source=str(source),source_rows=0,supported_rows=0,unsupported_rows=0,invalid_rows=0,ledger_rows=0,source_onboard_sales_known=0,allocated_food_units=0,unallocated_source_sales=0,simulated_bundled_drink_requests=0,hot_allowed_supported_rows=0,unknown_hot_flag_rows=0,hot_label_conflicts=0,food_scenario_stock=0,food_scenario_fulfilled=0,food_scenario_shortfall=0,beverage_scenario_stock=0,beverage_scenario_fulfilled=0,beverage_scenario_shortfall=0,seed=seed,batch_size=batch_size,limit=limit,prior_cutoff=str(CUTOFF.date()),prior_supported_rows=prof[1][()],synthetic=True)
    def write(name,frame):
        table=pa.Table.from_pandas(frame,preserve_index=False)
        if name not in writers:writers[name]=pq.ParquetWriter(temp/(name+'.parquet'),table.schema,compression='snappy')
        writers[name].write_table(table.cast(writers[name].schema))
    try:
        catalog=pd.DataFrame(dict(sku=SKU,product=NAMES,category=CATS,hot_service_required=HOT,scenario_minimum_stock=MIN,catalogue_from=str(START.date()),catalogue_through=str(END.date()),evidence='historical project menu label; simulated stock policy'))
        catalog.to_csv(temp/'historical_menu_catalogue.csv',index=False)
        print('[2/3] Generate independent flight SKU scenarios',flush=True)
        for raw in batches():
            a=normalize(raw); first=report['source_rows']; a['source_row_id']=np.arange(first,first+len(a),dtype='int64'); report['source_rows']+=len(a)
            supported=a.supported; s=a.loc[supported].reset_index(drop=True)
            manifest=a[['source_row_id','Catering_Fact_Key','Operation_Key','Flight_Date','Flight_Number','Origin_IATA','Destination_IATA','Aircraft_Model','Route_Group','Meal_Window_Type','Flight_Duration_Minutes','Passenger_Count','source_sales','hot_allowed','flag_unknown']].copy()
            # Force identifiers/text to a stable Arrow string type even if a whole batch is null.
            for c in ['Catering_Fact_Key','Operation_Key','Flight_Number','Origin_IATA','Destination_IATA','Aircraft_Model','Route_Group','Meal_Window_Type']:manifest[c]=manifest[c].astype('string')
            for c in ['Flight_Duration_Minutes','Passenger_Count']:manifest[c]=pd.to_numeric(manifest[c],errors='coerce').astype('float64')
            manifest['scenario_status']=pd.Series(np.where(supported,'SIMULATED_FOOD_AND_BUNDLED_DRINK',np.where(a.valid,'UNSUPPORTED_MENU_OR_AIRCRAFT','INVALID_OR_OUTSIDE_CATALOGUE')),index=a.index,dtype='string')
            manifest['allocated_food_units']=a.source_sales.where(supported,0); manifest['unallocated_source_sales']=a.source_sales.where(~supported,0)
            write('flight_manifest',manifest)
            report['supported_rows']+=len(s);report['unsupported_rows']+=int((a.valid&~supported).sum());report['invalid_rows']+=int((~a.valid).sum());report['source_onboard_sales_known']+=int(a.source_sales.sum());report['unallocated_source_sales']+=int(a.source_sales.where(~supported,0).sum());report['unknown_hot_flag_rows']+=int(a.flag_unknown.sum());report['hot_allowed_supported_rows']+=int(s.hot_allowed.sum());report['hot_label_conflicts']+=int((s.food_index.lt(5)&~s.hot_allowed).sum())
            if len(s):
                eligible,anchor,stock,sold,missed,closing=scenario(s,prof,rng); n=len(s); k=len(SKU)
                ledger=pd.DataFrame(dict(source_row_id=np.repeat(s.source_row_id.to_numpy(),k),sku=pd.Series(np.tile(SKU,n),dtype='string'),eligible=eligible.ravel(),synthetic=True,opening_stock=np.zeros(n*k,dtype='int32'),fresh_uplift=stock.ravel().astype('int32'),allocated_request_units=anchor.ravel().astype('int32'),scenario_fulfilled_units=sold.ravel().astype('int32'),scenario_unfulfilled_units=missed.ravel().astype('int32'),discarded_units=np.zeros(n*k,dtype='int32'),closing_stock_unassessed=closing.ravel().astype('int32')))
                write('sku_scenario_ledger',ledger);report['ledger_rows']+=len(ledger);report['allocated_food_units']+=int(anchor[:,:10].sum());report['simulated_bundled_drink_requests']+=int(anchor[:,10:].sum())
                for label,sl in [('food',slice(None,10)),('beverage',slice(10,None))]:
                    for metric,mat in [('stock',stock),('fulfilled',sold),('shortfall',missed)]:report[f'{label}_scenario_{metric}']+=int(mat[:,sl].sum())
            if first//50000 != report['source_rows']//50000 or first==0:print(f'[ROWS] {report["source_rows"]:,} | SKU rows {report["ledger_rows"]:,}',flush=True)
        assert report['source_rows']==report['supported_rows']+report['unsupported_rows']+report['invalid_rows']
        assert report['source_onboard_sales_known']==report['allocated_food_units']+report['unallocated_source_sales']
        assert report['allocated_food_units']==report['simulated_bundled_drink_requests']
        assert report['ledger_rows']==report['supported_rows']*len(SKU)
        assert report['allocated_food_units']==report['food_scenario_fulfilled']+report['food_scenario_shortfall']
        for w in writers.values():w.close()
        writers.clear();report['limitations']=['Original source sales are synthetic aggregate observations, not item-level or unconstrained demand.','SKU requests are random allocations conditional on source totals and frozen label frequencies; not authentic SKU sales.','One bundled beverage per food request is assumed; separate paid drinks, water, bar, prebooked and complimentary inventory excluded. Food and beverage fulfillment simulated independently.','No rotation, expiry, actual waste, product cost, stock capacity or verified future availability. Closing stock is unassessed, not automatically reusable.','Fixed scenario stock policy uses pre-validation profiles; do not use training-period scenarios as independent performance evidence.','Zero recorded discard in this independent single-sector simulation is not an estimate of real waste.']
        (temp/'phase2_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        if dest.exists():raise FileExistsError(dest)
        temp.rename(dest);print('[3/3] Saved',dest,flush=True);print(json.dumps(report,indent=2),flush=True)
    except BaseException:
        for w in writers.values():w.close()
        shutil.rmtree(temp,ignore_errors=True);raise

def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,default=ROOT/'Fact_Catering_Enhanced_IndiGo_Realistic.parquet');p.add_argument('--output',type=Path,default=ROOT/'catering_v3_phase2');p.add_argument('--seed',type=int,default=42);p.add_argument('--batch-size',type=int,default=8192);p.add_argument('--limit',type=int);a=p.parse_args()
    if a.batch_size<1 or (a.limit is not None and a.limit<1):p.error('Positive batch size and limit required')
    run(a.source,a.output,a.seed,a.batch_size,a.limit)
if __name__=='__main__':main()
