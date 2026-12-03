"""Offline train-period inventory policy and same-scenario comparisons, batched Parquet reads."""
from pathlib import Path
import argparse,json,tempfile,shutil
import numpy as np
import pandas as pd
from catering_inventory_v3 import ECONOMICS,optimize,stats,quantile,MAX_DEMAND
ROOT=Path(__file__).resolve().parent
VAL=pd.Timestamp('2026-06-04'); TEST=pd.Timestamp('2026-08-02')
SKU=[f'FOOD_{i+1:02}' for i in range(10)]+[f'BEV_{i+1:02}' for i in range(11)]
COLS=['source_row_id','sku','eligible','synthetic','opening_stock','fresh_uplift','allocated_request_units','scenario_fulfilled_units','scenario_unfulfilled_units','discarded_units','closing_stock_unassessed']

def blocks(pf, batch_size):
    # Carry incomplete SKU groups across Arrow batches, never materialize entire ledger.
    carry=None
    for b in pf.iter_batches(batch_size=batch_size,columns=COLS):
        a=b.to_pandas()
        if carry is not None:a=pd.concat([carry,a],ignore_index=True)
        n=len(a)//21*21;carry=a.iloc[n:].copy()
        if n:yield a.iloc[:n]
    if carry is not None and len(carry):raise ValueError('Truncated SKU ledger')

def unpack(a,hot,manifest_ids,hot_catalog):
    if a[COLS].isna().any().any():raise ValueError('Missing ledger value')
    ids=a.source_row_id.to_numpy().reshape(-1,21)
    ix=ids[:,0].astype(np.int64)
    if (ix<0).any() or (ix>=len(hot)).any() or not (ids==ix[:,None]).all() or not manifest_ids[ix].all():raise ValueError('Invalid source row links')
    if not (a.sku.to_numpy().reshape(-1,21)==np.array(SKU)[None,:]).all():raise ValueError('Unexpected SKU order or missing item')
    el=a.eligible.to_numpy(dtype=bool).reshape(-1,21)
    if not (el==(hot[ix,None]|~hot_catalog[None,:])).all() or not a.synthetic.all():raise ValueError('Eligibility or synthetic flag mismatch')
    def arr(c):
        v=a[c].to_numpy().reshape(-1,21)
        if (v<0).any() or (v!=np.floor(v)).any():raise ValueError('Negative/nonintegral quantity')
        return v.astype(np.int64)
    d,q,op,s,m,z,l=[arr(c) for c in ['allocated_request_units','fresh_uplift','opening_stock','scenario_fulfilled_units','scenario_unfulfilled_units','discarded_units','closing_stock_unassessed']]
    if op.any() or z.any() or (d>MAX_DEMAND).any() or (d[~el]!=0).any() or (q[~el]!=0).any() or not (s==np.minimum(d,q)).all() or not (d==s+m).all() or not (q==s+l).all():raise ValueError('Scenario reconciliation failed')
    return ix,d,q

def main():
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,default=ROOT/'catering_v3_phase2');p.add_argument('--output',type=Path,default=ROOT/'catering_v3_phase3');p.add_argument('--batch-size',type=int,default=172032);p.add_argument('--food-capacity',type=int,default=60);p.add_argument('--drink-capacity',type=int,default=50);a=p.parse_args()
    if a.batch_size<21 or min(a.food_capacity,a.drink_capacity)<1 or max(a.food_capacity,a.drink_capacity)>1000:p.error('Invalid scenario capacities or batch size')
    run(a.input,a.output,a.batch_size,(a.food_capacity,a.drink_capacity))

def run(src,dest,batch_size,caps,*,parquet_file_factory=None,manifest_reader=None):
    # Dependency injection lets the self-test supply in-memory fixtures without
    # replacing PyArrow in sys.modules (Pandas 3 uses Arrow for strings).
    if parquet_file_factory is None:
        import pyarrow.parquet as pq
        parquet_file_factory=pq.ParquetFile
    if manifest_reader is None:
        manifest_reader=pd.read_parquet
    if dest.exists():raise FileExistsError(f'{dest} already exists; choose --output new directory')
    cat=pd.read_csv(src/'historical_menu_catalogue.csv'); cat=cat.set_index('sku').loc[SKU].reset_index()
    if len(cat)!=21 or cat.sku.duplicated().any() or cat['product'].str.contains('sabudana',case=False).any():raise ValueError('Unexpected catalogue')
    hc=cat.hot_service_required.astype(str).str.lower().map({'true':True,'false':False})
    if hc.isna().any():raise ValueError('Invalid hot flag')
    hc=hc.to_numpy(bool);floors=cat.scenario_minimum_stock.to_numpy(int);econ=[ECONOMICS[c] for c in cat.category]
    cols=['source_row_id','Flight_Date','Aircraft_Model','Route_Group','Meal_Window_Type','hot_allowed','scenario_status','allocated_food_units']
    m=manifest_reader(src/'flight_manifest.parquet',columns=cols).sort_values('source_row_id').reset_index(drop=True)
    if not np.array_equal(m.source_row_id.to_numpy(),np.arange(len(m))):raise ValueError('Manifest row IDs not unique contiguous')
    support=m.scenario_status.eq('SIMULATED_FOOD_AND_BUNDLED_DRINK').to_numpy();hot=m.hot_allowed.to_numpy(bool);dates=pd.to_datetime(m.Flight_Date);part=np.where(dates<VAL,0,np.where(dates<TEST,1,2));food=m.allocated_food_units.fillna(-1).to_numpy(np.int64)
    if dates[support].isna().any():raise ValueError('Invalid supported date')
    keys=['Aircraft_Model','Route_Group','Meal_Window_Type','hot_allowed'];g=m[keys].fillna('UNSPECIFIED').astype(str).agg('|'.join,axis=1);codes,groups=pd.factorize(g,sort=True);ng=len(groups)
    # Demand support is bounded in this ledger by manifest aggregate per flight; no hidden clipping.
    maxd=int(food[support].max());bins=maxd+1
    if maxd<0 or maxd>MAX_DEMAND:raise ValueError('Unexpected demand range')
    hist=np.zeros((ng,21,bins),np.int64); counts=np.zeros(ng,np.int64);seen=np.zeros(len(m),bool)
    pf=parquet_file_factory(src/'sku_scenario_ledger.parquet'); rows=0
    print('[1/3] Verify ledger and learn pre-validation demand distributions',flush=True)
    for b in blocks(pf,batch_size):
        ix,d,q=unpack(b,hot,support,hc)
        if seen[ix].any() or len(np.unique(ix))!=len(ix):raise ValueError('Duplicate ledger flight')
        seen[ix]=True;rows+=len(b)
        if not ((d[:,:10].sum(1)==food[ix])&(d[:,10:].sum(1)==food[ix])).all():raise ValueError('Food/beverage manifest mismatch')
        tr=part[ix]==0; c=codes[ix[tr]];dd=d[tr]
        counts+=np.bincount(c,minlength=ng)
        for j in range(21):np.add.at(hist[:,j,:],(c,dd[:,j]),1)
    if not np.array_equal(seen,support):raise ValueError('Manifest/ledger coverage mismatch')
    hot_by_group=np.array([str(x).split('|')[-1].lower()=='true' for x in groups]); global_hist={v:hist[hot_by_group==v].sum(axis=0) for v in [False,True]}
    policies=np.zeros((ng,21),np.int64); profiles=[]
    print('[2/3] Optimize discrete inventory under assumed category unit limits',flush=True)
    for k,key in enumerate(groups):
        if not (support & (codes==k)).any():continue
        eligible=hot_by_group[k]|~hc;h=hist[k] if counts[k]>=30 else global_hist[hot_by_group[k]];level='exact_group' if counts[k]>=30 else 'global_same_hot_eligibility'
        if not h.sum():raise ValueError('No training evidence for eligibility group '+str(key))
        q=optimize(h,econ,floors,eligible,caps);policies[k]=q
        for j,s in enumerate(SKU):
            profiles.append(dict(group=str(key),sku=s,eligible=bool(eligible[j]),training_group_rows=int(counts[k]),profile_source=level,profile_rows=int(h[j].sum()),mean_requests=float(np.dot(h[j],np.arange(bins))/h[j].sum()),p50=quantile(h[j],.5),p90=quantile(h[j],.9),target_stock=int(q[j])))
    print('[3/3] Compare fixed Phase 2 and optimized policies on validation/test',flush=True)
    totals={};flightcounts={'validation':0,'test':0};sku_totals={}
    for b in blocks(pf,batch_size):
        ix,d,q=unpack(b,hot,support,hc)
        for v,name in [(1,'validation'),(2,'test')]:
            mask=part[ix]==v
            if not mask.any():continue
            flightcounts[name]+=int(mask.sum());dd=d[mask]; old=q[mask];new=policies[codes[ix[mask]]]
            for label,stock in [('phase2_baseline',old),('phase3_optimized',new)]:
                ss=stats(dd,stock,econ)
                for metric,values in ss.items():
                    key=(name,label,metric);sku_totals[key]=sku_totals.get(key,np.zeros(21))+values.sum(axis=0)
    detail=[]
    for (period,policy,metric),v in sku_totals.items():
        for j,s in enumerate(SKU):detail.append(dict(period=period,policy=policy,metric=metric,sku=s,value=float(v[j])))
    for name in flightcounts:
        totals[name]={}
        for policy in ['phase2_baseline','phase3_optimized']:
            totals[name][policy]={}
            for category,sl in [('food',slice(0,10)),('bundled_beverage',slice(10,21)),('combined',slice(None))]:
                z={k[2]:round(float(v[sl].sum()),3) for k,v in sku_totals.items() if k[:2]==(name,policy)}
                if z:z['fulfillment_pct']=round(100*z['fulfilled']/z['requests'],3) if z['requests'] else None
                totals[name][policy][category]=z
    if not all(flightcounts.values()):raise ValueError('Missing validation or test cases')
    report=dict(source_rows=len(m),supported_rows=int(support.sum()),ledger_rows=rows,training_supported_rows=int(counts.sum()),evaluation_flights=flightcounts,validation_start=str(VAL.date()),test_start=str(TEST.date()),synthetic=True,capacities=dict(food_units=caps[0],beverage_units=caps[1]),economics=ECONOMICS,selection='Fixed objective and floors, fit distributions only on pre-validation requests; no test-based tuning.',results=totals,limitations=['All demand and costs simulated; not actual sales, margins, or actual waste.','Beverages assumed bundled; no separate beverage revenue. Food and drink fulfillment independent, not joint service coverage.','Recovery fractions and disposal costs are sensitivity assumptions; no shelf-life or safe reuse determination. Closing stock is not observed waste.','Unit limits are hypothetical, not cart/weight/aircraft capacity. No rotation or fresh uplift optimization.','Demand allocated from observed aggregate sales, not uncensored demand; results dependent on Phase 2 generator.','Prior historical evaluation dates reused; not independently prospective. No dashboard or forecast model changes.'])
    dest.parent.mkdir(parents=True,exist_ok=True);tmp=Path(tempfile.mkdtemp(prefix=dest.name+'_tmp_',dir=dest.parent))
    try:
        pd.DataFrame(profiles).to_csv(tmp/'optimized_group_stock_policy.csv',index=False);pd.DataFrame(detail).to_csv(tmp/'sku_comparison.csv',index=False);(tmp/'phase3_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8');tmp.rename(dest)
    except BaseException:shutil.rmtree(tmp,ignore_errors=True);raise
    print('[OK]',dest,flush=True);print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':main()
