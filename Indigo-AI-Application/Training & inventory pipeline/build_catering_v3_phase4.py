"""Two-sector rotation sensitivity study; never infer real aircraft identity.
Uses Phase 2 demand and Phase 3 fixed targets. No dashboard/source writes.
"""
from pathlib import Path
import argparse, json, re, tempfile, shutil, heapq
import numpy as np
import pandas as pd
from catering_inventory_v3 import ECONOMICS, stats
from build_catering_v3_phase3 import blocks, unpack, SKU
ROOT=Path(__file__).resolve().parent
KEY=['Flight_Date','Flight_Number','Origin_IATA','Destination_IATA']
TEST=pd.Timestamp('2026-08-02')

WEEKDAYS={name:i for i,full in enumerate(('monday','tuesday','wednesday','thursday','friday','saturday','sunday')) for name in (full,full[:3])}

def clock_minutes(v,day):
    # Select only the explicitly scheduled weekday. Multiple distinct times
    # on that weekday are ambiguous and are not resolved by guessing.
    if isinstance(v,str) and re.match(r'^\s*[A-Za-z]+\s*:',v):
        try: weekday=pd.Timestamp(day).weekday()
        except (ValueError,TypeError): return np.nan
        selected=[]
        for part in v.split(';'):
            m=re.fullmatch(r'\s*([A-Za-z]+)\s*:\s*(.*?)\s*',part)
            if not m or m[1].lower() not in WEEKDAYS or not m[2]:return np.nan
            if WEEKDAYS[m[1].lower()]==weekday:
                for value in m[2].split('/'):
                    if not re.match(r'^\s*\d',value):return np.nan
                    selected.append(clock_minutes(value.strip(),day))
        return selected[0] if selected and all(np.isfinite(x) and x==selected[0] for x in selected) else np.nan

    # Only unambiguous local clock or matching-date timestamp; no timezone guess.
    if pd.isna(v):return np.nan
    s=str(v).strip()
    # Explicit 12-hour clock parsing, independent of Windows locale/Pandas inference.
    m=re.fullmatch(r'(\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?\s*([AP]M)',s,re.IGNORECASE)
    if m:
        h,mi,sec=int(m[1]),int(m[2]),int(m[3] or 0)
        if not (1<=h<=12 and mi<60 and sec<60):return np.nan
        return (h%12+12*(m[4].upper()=='PM'))*60+mi+sec/60
    m=re.fullmatch(r'(\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?',s)
    if m:
        h,mi,sec=int(m[1]),int(m[2]),int(m[3] or 0)
        return h*60+mi+sec/60 if h<24 and mi<60 and sec<60 else np.nan
    if not re.match(r'^\d{4}-\d{2}-\d{2}[ T]\d{1,2}:\d{2}',s):return np.nan
    try:
        t=pd.Timestamp(s)
        if t.tzinfo is not None or t.normalize()!=day:return np.nan
        return t.hour*60+t.minute+t.second/60
    except (ValueError,TypeError):return np.nan

def normal_keys(x):
    x=x.copy();x['Flight_Date']=pd.to_datetime(x.Flight_Date,errors='coerce').dt.normalize()
    for k in KEY[1:]+['Aircraft_Model']:
        x[k]=x[k].astype('string').str.strip().str.upper()
    x.Flight_Number=x.Flight_Number.str.replace(r'\s+','',regex=True)
    return x

def match_ops(m,ops):
    a=normal_keys(ops.rename(columns={k.upper():k for k in KEY+['Aircraft_Model']})); b=normal_keys(m[['source_row_id']+KEY+['Aircraft_Model']])
    a=a.loc[a[KEY].notna().all(axis=1)&~a.duplicated(KEY,keep=False)].copy()
    b=b.loc[b[KEY].notna().all(axis=1)&~b.duplicated(KEY,keep=False)]
    a=a.rename(columns={'Aircraft_Model':'ops_model'})
    j=b.merge(a,on=KEY,how='inner',validate='one_to_one');j=j.loc[j.Aircraft_Model.eq(j.ops_model).fillna(False)].copy()
    if 'IS_CANCELLED' in j:
        # Only explicit non-cancellation indicators are accepted.
        j=j.loc[j.IS_CANCELLED.astype(str).str.strip().str.lower().isin(['0','0.0','false','no','n'])].copy()
    j['dep_min']=[clock_minutes(v,d) for v,d in zip(j.SCHEDULED_DEPARTURE_TIME,j.Flight_Date)]
    return j

def pair_scenarios(f,min_turn=30,max_turn=120,max_age=360):
    """Disjoint synthetic two-leg pairs, not actual tail links. Both flights domestic,
    same model, same calendar day, continuous airport and non-overlap.
    Inputs departure and estimated arrival in local minutes, unique source ids.
    """
    pairs=[];used=set()
    for _,group in f.groupby(['Flight_Date','Aircraft_Model'],sort=True):
        rows=list(group.sort_values(['dep_min','source_row_id']).itertuples(index=False))
        # Per destination airport, max arrival heap; latest eligible arrival preferred.
        pending=sorted(rows,key=lambda r:(r.arr_min,r.source_row_id));k=0;queues={}
        for r in rows:
            while k<len(pending) and pending[k].arr_min<=r.dep_min-min_turn:
                p=pending[k];heapq.heappush(queues.setdefault(p.Destination_IATA,[]),(-p.arr_min,p.source_row_id,p));k+=1
            if r.source_row_id in used:continue
            h=queues.get(r.Origin_IATA,[]);deferred=[]
            while h:
                _,pid,p=heapq.heappop(h)
                if r.dep_min-p.arr_min>max_turn:break # older arrivals also outside window
                if pid in used or pid==r.source_row_id:continue
                if r.arr_min-p.dep_min>max_age:
                    deferred.append((-p.arr_min,pid,p));continue
                used.update([pid,r.source_row_id]);pairs.append((pid,r.source_row_id,r.dep_min-p.arr_min,r.arr_min-p.dep_min));break
            for v in deferred:heapq.heappush(h,v)
    return pairs

def transfer_pair(d1,q1,d2,q2,eligible):
    """Only permitted scenario SKUs, remaining stock not more than next target.
    No transfer creates extra sales: second sector target unchanged.
    """
    closing=q1-np.minimum(d1,q1)
    return np.where(eligible,np.minimum(closing,q2),0).astype(np.int64)

def summarize(d,q,econ,trans):
    # On same flight targets, baseline fulfilled and shortage are unchanged.
    # Transfer credits: avoid new procurement and remove first-leg terminal
    # recovery/disposal assumption for these exact transferred units.
    ss=stats(d,q,econ); base={k:float(v.sum()) for k,v in ss.items()}
    cost=np.array([e['cost'] for e in econ]);r=np.array([e['recovery'] for e in econ]);disp=np.array([e['disposal'] for e in econ]);t=trans.sum(axis=0)
    avoided=float(t@cost);removed_rec=float(t@(cost*r));removed_disp=float(t@((1-r)*disp));gain=avoided-removed_rec+removed_disp
    n=int(t.sum());rot=dict(base);rot.update(fresh_uplift=base['stock']-n,terminal_closing=base['closing']-n,procurement=base['procurement']-avoided,scenario_recovery=base['scenario_recovery']-removed_rec,scenario_disposal_cost=base['scenario_disposal_cost']-removed_disp,scenario_unrecovered_units=base['scenario_unrecovered_units']-float(t@(1-r)),contribution_proxy=base['contribution_proxy']+gain,objective=base['objective']+gain)
    base.update(fresh_uplift=base['stock'],terminal_closing=base['closing']);return base,rot,{'transferred_units':n,'avoided_procurement':avoided,'net_contribution_gain':gain,'removed_first_sector_recovery':removed_rec,'removed_first_sector_disposal':removed_disp}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,default=ROOT/'catering_v3_phase4');p.add_argument('--batch-size',type=int,default=84000);p.add_argument('--max-age-minutes',type=int,default=360);p.add_argument('--carryover',choices=['none','munchies'],default='munchies');args=p.parse_args()
    if args.batch_size<21 or not 1<=args.max_age_minutes<=720:p.error('Invalid batch/age limit')
    run(ROOT,args.output,args.batch_size,args.max_age_minutes,args.carryover)

def run(root,dest,batch,age,carryover):
    import pyarrow.parquet as pq
    if dest.exists():raise FileExistsError(f'{dest} exists; use --output with a new directory')
    src=root/'catering_v3_phase2'; ph3=root/'catering_v3_phase3'; opspath=root/'copilot15_cache'/'FACT_FLIGHT_OPERATIONS.parquet'
    report3=json.loads((ph3/'phase3_report.json').read_text(encoding='utf-8'));
    if report3['economics']!=ECONOMICS:raise ValueError('Phase 3 economics differ from current module')
    cat=pd.read_csv(src/'historical_menu_catalogue.csv').set_index('sku').loc[SKU].reset_index();econ=[ECONOMICS[c] for c in cat.category];hc=cat.hot_service_required.astype(str).str.lower().map({'true':True,'false':False}).to_numpy(bool)
    cols=['source_row_id','Catering_Fact_Key']+KEY+['Aircraft_Model','Route_Group','Meal_Window_Type','Flight_Duration_Minutes','hot_allowed','scenario_status','allocated_food_units']
    print('[1/4] Audit schedule and aircraft identifiers',flush=True)
    m=pd.read_parquet(src/'flight_manifest.parquet',columns=cols).sort_values('source_row_id').reset_index(drop=True)
    if not np.array_equal(m.source_row_id.to_numpy(),np.arange(len(m))):raise ValueError('Invalid manifest ids')
    m.Flight_Date=pd.to_datetime(m.Flight_Date).dt.normalize();support=m.scenario_status.eq('SIMULATED_FOOD_AND_BUNDLED_DRINK').to_numpy();hot=m.hot_allowed.to_numpy(bool);test=support&m.Flight_Date.ge(TEST).to_numpy()
    pf=pq.ParquetFile(opspath);names=pf.schema_arrow.names;required=[k.upper() for k in KEY+['Aircraft_Model']]+['SCHEDULED_DEPARTURE_TIME'];extra=[k for k in ['IS_CANCELLED','AIRCRAFT_CODE','REGISTRATION','AIRCRAFT_REGISTRATION','TAIL_NUMBER','AIRCRAFT_ID'] if k in names];ops=pd.read_parquet(opspath,columns=required+extra)
    audit={'operations_rows':len(ops),'identity_columns_present':extra,'identity_distinct_nonnull':{k:int(ops[k].nunique()) for k in extra if k!='IS_CANCELLED'},'actual_tail_links_verified':0,'cancel_filter_available':'IS_CANCELLED' in extra,'schedule_examples':[str(v) for v in ops.SCHEDULED_DEPARTURE_TIME.dropna().head(5)]}
    # Audit double catering and uplift station against immutable source row order.
    original=root/'Fact_Catering_Enhanced_IndiGo_Realistic.parquet'
    source=pd.read_parquet(original,columns=['Catering_Fact_Key','Is_Double_Catered_Return_Flight','Catering_Loading_Airport_IATA'])
    if len(source)!=len(m) or not np.array_equal(source.Catering_Fact_Key.astype(str).to_numpy(),m.Catering_Fact_Key.astype(str).to_numpy()):raise ValueError('Original source order differs from Phase 2 manifest; rebuild alignment before rotation study')
    flags=source.Is_Double_Catered_Return_Flight.astype(str).str.strip().str.lower();single=flags.isin(['0','0.0','false','no','n']).to_numpy();double=flags.isin(['1','1.0','true','yes','y']).to_numpy()
    local=source.Catering_Loading_Airport_IATA.astype(str).str.strip().str.upper().eq(m.Origin_IATA.astype(str).str.strip().str.upper()).to_numpy()
    audit.update(double_catered_source_rows=int(double.sum()),unknown_double_flag_source_rows=int((~(single|double)).sum()),origin_uplift_source_rows=int(local.sum()))
    del source
    unique_source=~normal_keys(m[KEY+['Aircraft_Model']]).duplicated(KEY,keep=False).to_numpy()
    f=m.loc[test&single&local&unique_source&m.Route_Group.astype(str).str.startswith('DOMESTIC').to_numpy()].copy();j=match_ops(f,ops);del ops
    audit['unique_matching_domestic_test_rows']=len(j);audit['parseable_departures']=int(j.dep_min.notna().sum())
    audit['unparseable_departures']=len(j)-audit['parseable_departures']
    audit['unparseable_schedule_examples']=[str(v) for v in j.loc[j.dep_min.isna(),'SCHEDULED_DEPARTURE_TIME'].drop_duplicates().head(10)]
    audit['departure_parse_pct']=round(100*audit['parseable_departures']/len(j),4) if len(j) else None
    print(f"[TIME] Parsed {audit['parseable_departures']:,}/{len(j):,} matching departures; unparsed {audit['unparseable_departures']:,}",flush=True)
    if len(j) and not audit['parseable_departures']:
        raise ValueError(f"No matching departure times could be parsed. Examples: {audit['unparseable_schedule_examples']}")
    j=j[['source_row_id','dep_min']].merge(f,on='source_row_id',validate='one_to_one');j['Aircraft_Model']=j.Aircraft_Model.astype(str).str.upper();j['arr_min']=j.dep_min+pd.to_numeric(j.Flight_Duration_Minutes,errors='coerce');j=j.loc[j.dep_min.notna()&j.arr_min.lt(1440)&j.arr_min.gt(j.dep_min)&j.Flight_Duration_Minutes.between(20,360)]
    print('[2/4] Construct hypothetical disjoint same-day two-sector pairs',flush=True);pairs=pair_scenarios(j,max_age=age);audit['eligible_schedule_rows']=len(j);audit['hypothetical_pairs']=len(pairs)
    # Retrieve Phase 3 fixed targets, preserving its exact group key encoding.
    pol=pd.read_csv(ph3/'optimized_group_stock_policy.csv');wide=pol.pivot(index='group',columns='sku',values='target_stock').reindex(columns=SKU)
    if wide.isna().any().any():raise ValueError('Incomplete Phase 3 targets')
    keys=['Aircraft_Model','Route_Group','Meal_Window_Type','hot_allowed'];group=m[keys].fillna('UNSPECIFIED').astype(str).agg('|'.join,axis=1);ids=np.flatnonzero(test);loc=np.full(len(m),-1,dtype=np.int64);loc[ids]=np.arange(len(ids));q=wide.loc[group.iloc[ids].to_numpy()].to_numpy(np.int64);d=np.zeros_like(q);seen=np.zeros(len(ids),bool)
    print('[3/4] Read held-out SKU requests and reconcile Phase 3 targets',flush=True)
    ledger=pq.ParquetFile(src/'sku_scenario_ledger.parquet')
    for b in blocks(ledger,batch):
        ix,dd,_=unpack(b,hot,support,hc);ok=loc[ix]>=0;k=loc[ix[ok]]
        if seen[k].any() or len(np.unique(k))!=len(k):raise ValueError('Duplicate test ledger flight')
        d[k]=dd[ok];seen[k]=True
    if not seen.all():raise ValueError('Missing test ledger rows')
    if (q<0).any() or (q[~(hot[ids,None]|~hc[None,:])]!=0).any():raise ValueError('Invalid target eligibility')
    caps=report3['capacities'];assert (q[:,:10].sum(1)<=caps['food_units']).all() and (q[:,10:].sum(1)<=caps['beverage_units']).all()
    # Munchies only, simulated sealed/unexpired verification assumption; no actual safety decision.
    permitted=cat.category.eq('Munchies').to_numpy() if carryover=='munchies' else np.zeros(21,bool)
    trans=np.zeros_like(q);out=[]
    print('[4/4] Compare independent targets with conditional inventory carryover',flush=True)
    for a,b,turn,hold in pairs:
        ia,ib=loc[a],loc[b];t=transfer_pair(d[ia],q[ia],d[ib],q[ib],permitted);trans[ib]=t
        out.append(dict(previous_source_row_id=a,next_source_row_id=b,turn_minutes=round(turn,2),assumed_hold_minutes=round(hold,2),transferred_units=int(t.sum()),scenario_only=True))
    base,rot,delta=summarize(d,q,econ,trans);old=report3['results']['test']['phase3_optimized']['combined']
    for k in ['requests','stock','fulfilled','shortfall','contribution_proxy']:
        if not np.isclose(base[k],old[k],rtol=0,atol=.02):raise ValueError(f'Phase 3 reconciliation mismatch: {k}: {base[k]} vs {old[k]}')
    assert rot['fresh_uplift']+delta['transferred_units']==base['stock'];assert rot['fresh_uplift']==rot['fulfilled']+rot['terminal_closing']
    report=dict(synthetic=True,scope='held-out supported test flights; disjoint hypothetical domestic two-sector pairs only',audit=audit,test_flights=len(ids),carryover_policy=carryover,assumed_max_hold_minutes=age,turnaround_window_minutes=[30,120],baseline=base,rotation_scenario=rot,delta=delta,limitations=['No actual aircraft registration linkage verified. Pairs are hypothetical and do not establish actual rotations.','Scheduled local departure plus historical duration estimates arrival; no actual arrival or future schedule verification. Same-day domestic only; no overnight or international links.','Carryover assumes eligible unopened packaged Munchies and a scenario hold-time limit; actual expiry, storage, seal, batch and airline permission are NOT verified. No operational recommendation.','Explicit double-catered and unknown-flag records excluded from pairing; origin uplift station must match both sectors. No double-catering planning, supplier availability verification or multi-sector tail chain.','Targets and simulated fulfilled requests stay unchanged; only procurement and terminal stock accounting change. No real savings or joint meal+drink coverage claim.','No extra handling or transport costs modeled. Same synthetic test period reused.'])
    dest.parent.mkdir(parents=True,exist_ok=True);tmp=Path(tempfile.mkdtemp(prefix=dest.name+'_tmp_',dir=dest.parent))
    try:
        pd.DataFrame(out,columns=['previous_source_row_id','next_source_row_id','turn_minutes','assumed_hold_minutes','transferred_units','scenario_only']).to_csv(tmp/'hypothetical_rotation_pairs.csv',index=False)
        pd.DataFrame({'sku':SKU,'transferred_units':trans.sum(0)}).to_csv(tmp/'sku_carryover_summary.csv',index=False);(tmp/'phase4_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8');tmp.rename(dest)
    except BaseException:shutil.rmtree(tmp,ignore_errors=True);raise
    print('[OK]',dest,flush=True);print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':main()
