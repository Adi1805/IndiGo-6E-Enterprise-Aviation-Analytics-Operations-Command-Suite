"""All-history estimates using only strictly earlier dates. No model training."""
import numpy as np
import pandas as pd

DATE='Flight_Date'
TARGET='Onboard_Meals_Sold'
GROUPS=[['Flight_Number','Origin_IATA','Destination_IATA','Aircraft_Model','weekday'],['Flight_Number','Origin_IATA','Destination_IATA','Aircraft_Model'],['Origin_IATA','Destination_IATA','Aircraft_Model'],['Route_Group','Aircraft_Model'],['Aircraft_Model']]
KEEP=list(dict.fromkeys([DATE,TARGET,'Catering_Fact_Key','Caterer_Name','Primary_Meal_Item','Catering_Loading_Airport_IATA']+[k for g in GROUPS for k in g if k!='weekday']))

def build_history(df):
    # Only the required columns, never mutate the cached main frame.
    a=df[KEEP].copy().reset_index(drop=True)
    a['weekday']=a[DATE].dt.dayofweek.astype('int8')
    target=pd.to_numeric(a[TARGET],errors='coerce')
    a[TARGET]=target.where(np.isfinite(target)&(target>=0)).astype('float32')
    forecast=np.full(len(a),np.nan,dtype='float32')
    for keys in GROUPS:
        daily=(a.groupby(keys+[DATE],observed=True,sort=False)[TARGET].agg(sales_sum='sum',sales_n='count').reset_index().sort_values(keys+[DATE]))
        previous=(daily.groupby(keys,observed=True,sort=False).rolling('45D',on=DATE,closed='left')[['sales_sum','sales_n']].sum().reset_index())
        left=a[keys+[DATE]]
        joined=left.merge(previous,on=keys+[DATE],how='left',sort=False,validate='many_to_one')
        n=joined.sales_n.to_numpy(dtype=float); s=joined.sales_sum.to_numpy(dtype=float)
        ok=np.isnan(forecast)&(n>=3)
        forecast[ok]=(s[ok]/n[ok]).astype('float32')
        del daily,previous,joined,left,n,s,ok
    a['forecast']=forecast
    # Cumulative histogram of prior-day positive relative errors. Resolution
    # is 0.1 percentage point. Cap is applied before histogramming, equivalent
    # to capping the empirical quantile (up to bin rounding).
    dates,idx=np.unique(a[DATE].to_numpy(),return_inverse=True)
    y=a[TARGET].to_numpy(dtype=float); f=forecast.astype(float)
    valid=np.isfinite(y)&np.isfinite(f)
    ratio=np.maximum(0,(y[valid]-f[valid])/np.maximum(f[valid],10))
    bins=np.ceil(np.minimum(ratio,0.25)*1000-1e-10).astype(int).clip(0,250)
    hist=np.zeros((len(dates),251),dtype='int64')
    np.add.at(hist,(idx[valid],bins),1)
    prior=np.cumsum(hist,axis=0)-hist
    return a.drop(columns=['weekday']),dates,idx,prior

def scenario(history,percentile):
    a,dates,idx,prior=history
    counts=prior.sum(axis=1)
    # Nearest-rank empirical percentile of only earlier observed errors.
    threshold=np.ceil(counts*float(percentile)).astype('int64')
    daily_ratio=(np.cumsum(prior,axis=1)>=threshold[:,None]).argmax(axis=1)/1000
    daily_ratio[counts<30]=np.nan
    ratio=daily_ratio[idx]
    out=a.copy(deep=False)
    out['planning_buffer_pct']=ratio*100
    out['onboard_envelope']=np.ceil(out['forecast'].to_numpy(dtype=float)*(1+ratio))
    out['observed_sales_covered']=(out[TARGET]<=out['onboard_envelope']).where(out['onboard_envelope'].notna()&out[TARGET].notna())
    out['planning_status']='PRIOR_HISTORY_ESTIMATE'
    return out
