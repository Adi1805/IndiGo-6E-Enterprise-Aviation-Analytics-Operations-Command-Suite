"""Train and validate all eligible rows, then refit and save locally."""
import argparse
import gc
import time
import json
import os
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestRegressor
import catering_optimizer_v5 as v5
import catering_model_store as store

MODEL_COLS = v5.MODEL_CATEGORIES + ['Flight_Date', 'Flight_Distance_KM', 'Onboard_Meals_Sold']

def log(message):
    print(message, flush=True)

def read_history():
    metadata = v5.available_schema()
    fields = list(dict.fromkeys([c for c in v5.FORECAST_COLUMNS if c not in ('service_type','possible_quantity_issue')] + ['Meals_Loaded','Meals_Sold','Complimentary_Meals_Served','Prebooked_Paid_Meals_Served']))
    selected = [c for c in fields if c in metadata['columns']]
    df = pd.read_parquet(v5.SOURCE, columns=selected)
    for c in fields:
        if c in v5.TEXT_FIELDS:
            df[c] = v5.compact_text(df[c]) if c in df else pd.Categorical(['UNSPECIFIED'] * len(df))
        elif c != 'Flight_Date':
            df[c] = pd.to_numeric(df[c], errors='coerce') if c in df else np.nan
    df['Flight_Date'] = pd.to_datetime(df['Flight_Date'], errors='coerce').dt.normalize()
    mask = (df['Flight_Date'].notna() & df['Meals_Loaded'].notna() & df['Meals_Sold'].notna() & (df['Meals_Loaded'] >= 0) & (df['Meals_Sold'] >= 0) & df['Onboard_Meals_Sold'].notna() & np.isfinite(df['Onboard_Meals_Sold']) & (df['Onboard_Meals_Sold'] >= 0))
    if not mask.all(): df = df.loc[mask].copy()
    o = df['Onboard_Meals_Sold'].fillna(0)
    df['service_type'] = pd.Categorical(np.select([(o==0)&(df['Complimentary_Meals_Served'].fillna(0)>0),(o==0)&(df['Prebooked_Paid_Meals_Served'].fillna(0)>0),o==0],['COMPLIMENTARY_SERVICE','PREBOOK_ONLY_SERVICE','NO_RECORDED_ONBOARD_SALES'],default='ONBOARD_SALES_RECORDED'))
    df['possible_quantity_issue'] = df['Meals_Sold'] > df['Meals_Loaded']
    df = df.loc[:,v5.FORECAST_COLUMNS].sort_values(['Flight_Date','Catering_Fact_Key'], ascending=[False,True],ignore_index=True)
    return metadata, df

def model(jobs):
    transformer = ColumnTransformer([('categorical',OneHotEncoder(handle_unknown='ignore',dtype=np.float32),v5.MODEL_CATEGORIES),('numerical','passthrough',['month','weekday','day_of_year','route_distance'])],sparse_threshold=1.0)
    return Pipeline([('transformer',transformer),('forest',RandomForestRegressor(n_estimators=60,max_depth=13,min_samples_leaf=6,random_state=42,n_jobs=jobs,verbose=1))])

def fit(df,jobs):
    estimator = model(jobs)
    estimator.fit(v5.features(df),df['Onboard_Meals_Sold'].to_numpy(dtype=np.float64))
    estimator.named_steps['forest'].verbose=0
    # Keep inference light even if training used more threads.
    estimator.named_steps['forest'].n_jobs=1
    return estimator

def predict(estimator,df):
    # Bound temporary encoded arrays for evaluation.
    return np.concatenate([np.maximum(0,estimator.predict(v5.features(df.iloc[i:i+25000]))) for i in range(0,len(df),25000)])

def train(metadata, df, jobs=2):
    dates = np.sort(df['Flight_Date'].unique())
    if len(dates)<60: raise ValueError('At least 60 distinct dates required.')
    cv, ct = dates[int(len(dates)*.70)], dates[int(len(dates)*.85)]
    train = df.loc[df['Flight_Date']<cv,MODEL_COLS].reset_index(drop=True)
    val = df.loc[(df['Flight_Date']>=cv)&(df['Flight_Date']<ct),v5.FORECAST_COLUMNS].reset_index(drop=True)
    test = df.loc[df['Flight_Date']>=ct,v5.FORECAST_COLUMNS].reset_index(drop=True)
    if min(len(train),len(val),len(test))<100: raise ValueError('Insufficient chronological partition rows.')
    assert len(train)+len(val)+len(test)==len(df)
    log(f'[SPLIT] Training {len(train):,}; validation {len(val):,}; untouched test {len(test):,}')
    log('[1/3] Training chronological Random Forest (all training-period rows)')
    start=time.perf_counter(); estimator=fit(train,jobs)
    log(f'[DONE] Evaluation forest fit: {time.perf_counter()-start:.1f}s')
    bv=v5.baseline(train,val); rv=predict(estimator,val)
    bm=v5.metrics(val['Onboard_Meals_Sold'],bv); rm=v5.metrics(val['Onboard_Meals_Sold'],rv)
    # Preserve the existing V5 selection criterion. Test is not used for selection.
    use_rf=rm['wape']<bm['wape']*.98
    selected='Random Forest' if use_rf else 'Hierarchical historical median'
    val['forecast']=rv if use_rf else bv
    test['forecast']=predict(estimator,test) if use_rf else v5.baseline(train,test)
    val['underforecast_ratio']=((val['Onboard_Meals_Sold']-val['forecast'])/val['forecast'].clip(lower=10)).clip(lower=0)
    evaluation={'metadata':metadata,'selected':selected,'model_status':'RF_SELECTED_ON_VALIDATION' if use_rf else 'BASELINE_OUTPERFORMED_RF','baseline_validation':bm,'rf_validation':rm,'test_metrics':v5.metrics(test['Onboard_Meals_Sold'],test['forecast']),'train_rows':len(train),'validation_rows':len(val),'test_rows':len(test),'validation':val[['Catering_Loading_Airport_IATA','Route_Group','Onboard_Meals_Sold','forecast','underforecast_ratio']].copy(),'test':test,'validation_start':str(pd.Timestamp(cv).date()),'test_start':str(pd.Timestamp(ct).date())}
    log(f'[2/3] Validation WAPE: baseline {bm["wape"]}% | RF {rm["wape"]}% | selected {selected}')
    log(f'[TEST] {evaluation["test_metrics"]}')
    del estimator, train, val, test, bv, rv
    gc.collect()
    log(f'[3/3] Final Random Forest refit on ALL {len(df):,} eligible records')
    start=time.perf_counter(); final=fit(df,jobs)
    log(f'[DONE] Final forest fit: {time.perf_counter()-start:.1f}s')
    # Baseline fallback remains available only if validation selected it.
    future={'estimator':final if use_rf else None,'selected':selected,'training':df[MODEL_COLS].copy() if not use_rf else None,'known_categories':{col:sorted(df[col].dropna().astype(str).unique().tolist()) for col in v5.MODEL_CATEGORIES},'test_wape':evaluation['test_metrics']['wape'],'last_date':df['Flight_Date'].max().date(),'training_rows':len(df)}
    # Retain final forest even if the validated baseline wins, for audit/comparison.
    return {'evaluation':evaluation,'future':future,'final_random_forest':final,'source_rows':metadata['source_rows'],'eligible_rows':len(df)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs',type=int,default=2,choices=range(1,5))
    parser.add_argument('--force',action='store_true')
    args=parser.parse_args()
    start=time.perf_counter()
    signature=store.fingerprint(v5.SOURCE)
    if not args.force and store.ARTIFACT.exists():
        try:
            old=store.load_bundle(v5.SOURCE)
        except Exception as exc:
            log(f'[REBUILD] Existing model cannot be reused: {exc}')
        else:
            log(f'[SKIP] Current trained model already exists: {old["eligible_rows"]:,} rows. Use --force to retrain.'); return
    log('[LOAD] Reading only required modelling columns from original catering Parquet')
    meta, df=read_history()
    log(f'[ROWS] Source {meta["source_rows"]:,}; eligible {len(df):,}; excluded {meta["source_rows"]-len(df):,}')
    bundle=train(meta,df,args.jobs)
    del df
    gc.collect()
    store.save_bundle(v5.SOURCE,bundle,signature)
    e=bundle['evaluation']
    report={'source_rows':bundle['source_rows'],'eligible_rows':bundle['eligible_rows'],'excluded_rows':bundle['source_rows']-bundle['eligible_rows'],'training_rows':e['train_rows'],'validation_rows':e['validation_rows'],'test_rows':e['test_rows'],'final_random_forest_training_rows':bundle['future']['training_rows'],'selected':e['selected'],'baseline_validation':e['baseline_validation'],'rf_validation':e['rf_validation'],'test_metrics':e['test_metrics'],'validation_start':e['validation_start'],'test_start':e['test_start'],'elapsed_seconds':round(time.perf_counter()-start,1)}
    report_path=store.ARTIFACT.with_suffix('.json'); report_path.write_text(json.dumps(report,indent=2),encoding='utf-8')
    log(f'[OK] Saved: {store.ARTIFACT}'); log(json.dumps(report,indent=2)); log('[COMPLETE] You may now launch your dashboard. No HTTP request retrains the model.')

if __name__=='__main__': main()
