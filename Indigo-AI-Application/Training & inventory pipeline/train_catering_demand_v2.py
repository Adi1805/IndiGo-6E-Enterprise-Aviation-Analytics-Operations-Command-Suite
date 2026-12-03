"""Train V2 offline; never overwrite the original V1 model."""
import argparse, gc, json, time
import numpy as np
import pandas as pd
import catering_demand_v2 as v2

def train(df,source_n,v1,jobs):
    dates=np.sort(df[v2.DATE].unique())
    if len(dates)<60:raise ValueError('At least 60 historical dates required.')
    cv,ct=dates[int(len(dates)*.7)],dates[int(len(dates)*.85)]
    train=df.loc[df[v2.DATE]<cv].reset_index(drop=True)
    val=df.loc[(df[v2.DATE]>=cv)&(df[v2.DATE]<ct)].reset_index(drop=True)
    test=df.loc[df[v2.DATE]>=ct].reset_index(drop=True)
    e=v1['evaluation']
    if (len(train),len(val),len(test))!=(e['train_rows'],e['validation_rows'],e['test_rows']) or str(pd.Timestamp(cv).date())!=e['validation_start'] or str(pd.Timestamp(ct).date())!=e['test_start']:
        raise ValueError('V1 and V2 chronological split mismatch. Cannot compare fairly.')
    print(f'[SPLIT] {len(train):,} / {len(val):,} / {len(test):,}',flush=True)
    levels=v2.category_levels(train); hist=v2.profiles(train)
    print('[1/3] Training V2 chronological model with prior-day flight profiles',flush=True)
    model=v2.fit(train,levels,jobs)
    pv=v2.profile_values(val,hist)
    vt=v2.predict(model,v2.matrix(val,pv,levels),jobs)
    # Selection uses only validation, before the test is evaluated.
    vm=v2.metrics(val[v2.TARGET],vt)
    v1val=v2.metrics(e['validation'][v2.TARGET],e['validation']['forecast'])
    default='V2' if vm['wape']<v1val['wape'] else 'V1'
    print(f'[VALIDATION] V1 {v1val["wape"]}% | V2 {vm["wape"]}% | selected {default}',flush=True)
    vs=v2.predict(model,v2.matrix(val,pv,levels,val[v2.PAX].fillna(pv['pax_estimate'])),jobs)
    residual=v2.validation_residuals(val,vt); scenario_residual=v2.validation_residuals(val,vs)
    pt=v2.profile_values(test,hist)
    pred=v2.predict(model,v2.matrix(test,pt,levels),jobs)
    conditional=v2.predict(model,v2.matrix(test,pt,levels,test[v2.PAX].fillna(pt['pax_estimate'])),jobs)
    report={'source_rows':source_n,'eligible_rows':len(df),'excluded_rows':source_n-len(df),'training_rows':len(train),'validation_rows':len(val),'test_rows':len(test),'final_training_rows':len(df),'validation_start':str(pd.Timestamp(cv).date()),'test_start':str(pd.Timestamp(ct).date()),'selected_default':default,'v1_validation':v1val,'v2_validation':vm,'v1_test':v2.metrics(e['test'][v2.TARGET],e['test']['forecast']),'v2_test':v2.metrics(test[v2.TARGET],pred),'v2_conditional_actual_pax_test':v2.metrics(test[v2.TARGET],conditional),'conditional_note':'Actual historical passenger counts are a retrospective proxy for user-provided expected passengers; not a validated booking forecast. Default test uses passenger estimates from training-period profiles only.'}
    print('[2/3] Test comparison:',json.dumps(report,indent=2),flush=True)
    del model,train,val,test,pv,pt,hist,vt,vs,pred,conditional
    gc.collect()
    print(f'[3/3] Refit V2 on all {len(df):,} eligible rows',flush=True)
    levels=v2.category_levels(df); model=v2.fit(df,levels,jobs)
    return {'estimator':model,'levels':levels,'profiles':v2.profiles(df),'menu':v2.build_menu(df),'validation':residual,'scenario_validation':scenario_residual,'report':report,'last_date':df[v2.DATE].max().date()}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--jobs',type=int,choices=[1,2,3,4],default=2);p.add_argument('--force',action='store_true');args=p.parse_args()
    if v2.ARTIFACT.exists() and not args.force:
        try: b=v2.load_bundle()
        except Exception: pass
        else: print('[SKIP] V2 already saved. Use --force to retrain.');return
    import catering_model_store as v1store
    start=time.perf_counter(); signature=v2.fingerprint(); old=v1store.load_bundle(v2.SOURCE)
    print('[LOAD] Reading selected columns only; keeping V1 unchanged',flush=True)
    n,df=v2.read_history();print(f'[ROWS] Source {n:,}; eligible {len(df):,}',flush=True)
    bundle=train(df,n,old,args.jobs);del df;gc.collect()
    bundle['report']['elapsed_seconds']=round(time.perf_counter()-start,1)
    v2.save_bundle(bundle,signature)
    v2.ARTIFACT.with_suffix('.json').write_text(json.dumps(bundle['report'],indent=2),encoding='utf-8')
    print('[OK]',v2.ARTIFACT,flush=True);print(json.dumps(bundle['report'],indent=2),flush=True);print('[COMPLETE] No HTTP retraining. Restart dashboard.',flush=True)
if __name__=='__main__':main()
