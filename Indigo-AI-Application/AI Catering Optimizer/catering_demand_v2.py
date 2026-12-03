"""Offline V2 demand model and explicitly proxy-based food allocation.
No HTTP training. V1 artifacts are read-only. All data is synthetic.
"""
from pathlib import Path
from functools import lru_cache
import math
import os
import tempfile
import numpy as np
import pandas as pd
import joblib
import sklearn
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'Fact_Catering_Enhanced_IndiGo_Realistic.parquet'
ARTIFACT = ROOT / 'catering_models' / 'demand_v2.joblib'
REVISION = 'flight-profiles-hgb-v2.1'
TARGET = 'Onboard_Meals_Sold'
PAX = 'Passenger_Count'
DURATION = 'Flight_Duration_Minutes'
DATE = 'Flight_Date'
FOOD = 'Primary_Meal_Item'
GROUPS = [
    ['Flight_Number','Origin_IATA','Destination_IATA','Aircraft_Model'],
    ['Origin_IATA','Destination_IATA','Aircraft_Model'],
    ['Route_Group','Aircraft_Model'],
    ['Aircraft_Model'],
]
CATS = ['Aircraft_Model','Route_Group','Meal_Window_Type','Catering_Loading_Airport_IATA']
TEXT = list(dict.fromkeys([c for g in GROUPS for c in g] + CATS + [FOOD]))
NUM = [TARGET,PAX,DURATION,'Flight_Distance_KM','Meals_Loaded','Meals_Sold']
ITEMS = [('Poha','Poha (','Super Bowls'),('Rava Upma','Rava Upma (','Super Bowls'),('Chicken Noodles','Chicken Noodles (','Super Bowls'),('Dal Chawal','Dal Chawal (','Super Bowls'),('Veg Noodles','Veg Noodles (','Super Bowls'),('Smoked Almonds','Smoked Almonds (','Munchies'),('Salted Cashew Nuts','Salted Cashew Nuts (','Munchies'),('Blueberry Cookies','Blueberry Cookies (','Munchies'),('Sugar-free Multigrain Cookies','Sugar-free Multigrain Cookies (','Munchies'),('Snack of the Day','Snack of the Day (','Munchies')]
MENU_GROUPS = [['Aircraft_Model','Route_Group','Meal_Window_Type'],['Aircraft_Model','Meal_Window_Type'],['Aircraft_Model'],[]]

def fingerprint():
    s=SOURCE.stat()
    return dict(size=s.st_size,mtime=s.st_mtime_ns,revision=REVISION,sklearn=sklearn.__version__,pandas=pd.__version__,numpy=np.__version__,joblib=joblib.__version__)

def read_history():
    df=pd.read_parquet(SOURCE, columns=[DATE]+TEXT+NUM)
    source_n=len(df)
    df[DATE]=pd.to_datetime(df[DATE],errors='coerce').dt.normalize()
    for c in TEXT:
        s=df[c].astype('string').fillna('UNSPECIFIED').str.strip().replace('', 'UNSPECIFIED')
        if c=='Flight_Number': s=s.str.upper().str.replace(r'\s+','',regex=True)
        df[c]=s.astype('category')
    for c in NUM:
        df[c]=pd.to_numeric(df[c],errors='coerce')
    ok=df[DATE].notna()
    for c in [TARGET,'Meals_Loaded','Meals_Sold']:
        ok &= df[c].notna() & np.isfinite(df[c]) & (df[c]>=0)
    df=df.loc[ok].drop(columns=['Meals_Loaded','Meals_Sold']).sort_values(DATE,kind='stable').reset_index(drop=True)
    for c in [PAX,DURATION,'Flight_Distance_KM']:
        df[c]=df[c].where(np.isfinite(df[c])&(df[c]>0)).astype('float32')
    df[TARGET]=df[TARGET].astype('float32')
    return source_n,df

# Group statistics use earlier DAYS only, never another flight row on the same date.
STAT_COLS=[TARGET,PAX,DURATION]
def stats_frame(df,keys,by_day=False):
    cols=keys+([DATE] if by_day else [])
    g=df.groupby(cols,observed=True,sort=True)
    out=g[STAT_COLS].agg(['sum','count'])
    out.columns=[f'{c}_{a}' for c,a in out.columns]
    return out.reset_index()

def profiles(df):
    return [stats_frame(df,k) for k in GROUPS]

def profile_values(df, saved=None):
    out=pd.DataFrame(index=df.index)
    for i,keys in enumerate(GROUPS):
        if saved is None:
            daily=stats_frame(df,keys,True).sort_values(keys+[DATE])
            cols=[c for c in daily if c not in keys+[DATE]]
            prior=daily.groupby(keys,observed=True,sort=False)[cols].cumsum()-daily[cols]
            daily[cols]=prior
            joined=df[keys+[DATE]].merge(daily,on=keys+[DATE],how='left',sort=False,validate='many_to_one')
        else:
            joined=df[keys].merge(saved[i],on=keys,how='left',sort=False,validate='many_to_one')
        count=joined[f'{TARGET}_count'].to_numpy(dtype=float)
        out[f'n{i}']=count.astype('float32')
        for c,short in [(TARGET,'sales'),(PAX,'pax'),(DURATION,'duration')]:
            n=joined[f'{c}_count'].to_numpy(dtype=float)
            s=joined[f'{c}_sum'].to_numpy(dtype=float)
            out[f'{short}{i}']=np.divide(s,n,out=np.full(len(df),np.nan),where=n>=3).astype('float32')
    for short in ['sales','pax','duration']:
        out[f'{short}_estimate']=out[[f'{short}{i}' for i in range(len(GROUPS))]].bfill(axis=1).iloc[:,0].astype('float32')
    return out

def category_levels(df):
    # Bound dimensionality. Airports are represented in historical profiles,
    # not as hundreds of dense one-hot columns in the tree model.
    return {c:sorted(df[c].astype('string').unique().tolist()) for c in CATS if c!='Catering_Loading_Airport_IATA'}

def matrix(df,p,levels,passengers=None):
    x=p.copy()
    # Historical actual passenger counts stand in for pre-departure estimates at
    # fit time. Validation below evaluates the default estimated-passenger mode.
    x['passenger_input']=p['pax_estimate'] if passengers is None else np.asarray(passengers,dtype='float32')
    x['route_distance']=df['Flight_Distance_KM'].to_numpy(dtype='float32')
    # Duration is inferred from past flight records, not actual same-flight duration.
    x['weekday']=df[DATE].dt.dayofweek.to_numpy(dtype='float32')
    x['month']=df[DATE].dt.month.to_numpy(dtype='float32')
    x['day_of_year']=df[DATE].dt.dayofyear.to_numpy(dtype='float32')
    for c,values in levels.items():
        raw=df[c].astype('string')
        for j,v in enumerate(values): x[f'{c}_{j}']=(raw==v).to_numpy(dtype='float32')
    return x.to_numpy(dtype='float32')

def predict(est,x,jobs=2):
    with threadpool_limits(limits=jobs):
        return np.maximum(0,est.predict(x))

def metrics(y,p):
    y=np.asarray(y,dtype=float);p=np.asarray(p,dtype=float)
    display=np.ceil(p)
    return {'wape':round(100*float(np.abs(y-p).sum())/max(1.,float(np.abs(y).sum())),4),'mae':round(float(np.abs(y-p).mean()),4),'bias':round(float((p-y).mean()),4),'raw_std':round(float(p.std()),4),'display_22_23_pct':round(float(np.isin(display,[22,23]).mean()*100),4),'display_8_18_22_pct':round(float(np.isin(display,[8,18,22]).mean()*100),4),'display_max':int(display.max())}

def fit(df,levels,jobs):
    from sklearn.ensemble import HistGradientBoostingRegressor
    p=profile_values(df)
    pax=df[PAX].fillna(p['pax_estimate'])
    x=matrix(df,p,levels,pax)
    model=HistGradientBoostingRegressor(max_iter=160,learning_rate=.08,max_leaf_nodes=31,min_samples_leaf=40,l2_regularization=2.,early_stopping=False,random_state=42,verbose=1)
    with threadpool_limits(limits=jobs): model.fit(x,df[TARGET].to_numpy())
    model.verbose=0
    return model

def validation_residuals(df,pred):
    a=df[['Catering_Loading_Airport_IATA','Route_Group',TARGET]].copy()
    a['forecast']=pred
    a['underforecast_ratio']=((a[TARGET]-a['forecast'])/a['forecast'].clip(lower=10)).clip(lower=0)
    return a

def build_menu(df):
    # Label counts are NOT item sales, and never multiplied by observed flight totals.
    raw=df[FOOD].astype('string')
    names=pd.Series(pd.NA,index=df.index,dtype='string')
    for name,prefix,_ in ITEMS:
        names.loc[raw.str.startswith(prefix,na=False)]=name
    tmp=df[CATS[:3]].copy()
    tmp['item']=names
    tmp=tmp.loc[tmp['item'].notna()]
    return [tmp.groupby(k+['item'],observed=True).size().rename('n').reset_index() for k in MENU_GROUPS]

def allocate(n,weights):
    n=int(n); w=np.asarray(weights,dtype=float)
    if n<0 or not np.isfinite(w).all() or (w<0).any() or (n and w.sum()<=0): raise ValueError('Invalid menu allocation inputs')
    if not n: return np.zeros(len(w),dtype=int)
    q=n*w/w.sum(); a=np.floor(q).astype(int)
    order=np.argsort(-(q-a),kind='stable'); a[order[:n-int(a.sum())]]+=1
    return a

def menu_plan(bundle,row,forecast_count,stock_count,duration,food_share=100,snack_reserve_pct=30):
    if not 0 <= snack_reserve_pct <= 100: raise ValueError("Snack reserve must be 0–100 percent.")
    ac=str(row.iloc[0]['Aircraft_Model'])
    # Conservative historical-menu eligibility: ATR or uncertain/short duration
    # excludes hot food. Never interprets a source flag as a current approval.
    hot=ac.upper().startswith(('AIRBUS A320','AIRBUS A321')) and np.isfinite(duration) and duration>=60
    allowed=[(n,c) for n,_,c in ITEMS if hot or c=='Munchies']
    chosen=None; evidence=''
    for keys,t in zip(MENU_GROUPS,bundle['menu']):
        mask=np.ones(len(t),dtype=bool)
        for k in keys: mask &= (t[k].astype('string')==str(row.iloc[0][k])).to_numpy()
        t=t.loc[mask & t['item'].isin([n for n,c in allowed]).to_numpy()]
        if t['n'].sum()>=30:
            chosen=t.groupby('item',observed=True)['n'].sum().to_dict(); evidence=' + '.join(keys) if keys else 'All historical food labels'; break
    if chosen is None: raise ValueError('Insufficient eligible menu-label history for a food allocation.')
    food_demand=int(math.ceil(int(forecast_count)*food_share/100))
    food_stock=int(math.ceil(int(stock_count)*food_share/100))
    weights=[chosen.get(n,0) for n,c in allowed]
    demand=allocate(food_demand,weights); extra=allocate(food_stock-food_demand,weights)
    base=demand+extra
    snack_weights=np.array([base[i] if c=='Munchies' else 0 for i,(n,c) in enumerate(allowed)],dtype=float)
    reserve_n=int(math.ceil(float(snack_weights.sum())*snack_reserve_pct/100))
    reserve=allocate(reserve_n,snack_weights)
    items=[{'name':n,'category':c,'estimated_purchases':int(demand[i]),'extra_units':int(extra[i]),'snack_reserve_units':int(reserve[i]),'suggested_units':int(base[i]+reserve[i])} for i,(n,c) in enumerate(allowed)]
    return {'items':items,'food_expected':food_demand,'base_food_stock':food_stock,'food_stock':food_stock+reserve_n,'snack_reserve_units':reserve_n,'snack_reserve_pct':snack_reserve_pct,'food_share':food_share,'hot_food_eligible':bool(hot),'evidence_rows':int(sum(weights)),'profile':evidence,'method':'Historical primary-menu label frequency proxy; not observed SKU sales. Snack reserve is an adjustable inventory assumption, not predicted sales. Carry forward only eligible sealed, unexpired stock under approved handling rules; deduct usable stock already onboard before fresh uplift. Excludes pre-booked, complimentary, separate beverages, bar stock and Sabudana Khichdi.'}

def save_bundle(bundle,signature):
    if fingerprint()!=signature: raise RuntimeError('Source/runtime changed; aborting save')
    ARTIFACT.parent.mkdir(parents=True,exist_ok=True)
    fd,path=tempfile.mkstemp(prefix='demand_v2_',suffix='.tmp',dir=ARTIFACT.parent);os.close(fd)
    try:
        joblib.dump({'fingerprint':signature,**bundle},path,compress=3);os.replace(path,ARTIFACT)
    finally:
        if os.path.exists(path):os.unlink(path)

@lru_cache(maxsize=1)
def _load(sig,size,mtime):
    # Only load locally created trusted joblib artifacts.
    b=joblib.load(ARTIFACT)
    if b.get('fingerprint')!=dict(sig): raise ValueError('V2 model does not match source/runtime; retrain offline.')
    return b

def load_bundle():
    if not ARTIFACT.is_file():raise ValueError('V2 model missing. Run train_catering_demand_v2.py offline first.')
    s=ARTIFACT.stat();return _load(tuple(sorted(fingerprint().items())),s.st_size,s.st_mtime_ns)

def future_inputs(bundle,row,flight_number,expected_passengers=None):
    r=row.copy().reset_index(drop=True)
    r['Flight_Number']=''.join(str(flight_number).upper().split())
    p=profile_values(r,bundle['profiles'])
    raw_pax=float(p['pax_estimate'].iloc[0]);duration=float(p['duration_estimate'].iloc[0]); exact=p['n0'].iloc[0]
    pax=raw_pax if expected_passengers is None else float(expected_passengers)
    if not np.isfinite(pax):raise ValueError('Historical passenger estimate unavailable; enter expected passengers.')
    if not 0<=pax<=600:raise ValueError('Expected passengers must be between 0 and 600.')
    x=matrix(r,p,bundle['levels'],[pax]); prediction=float(predict(bundle['estimator'],x,1)[0])
    # Zero expected passengers implies zero purchases in a scenario.
    if pax==0: prediction=0.
    return {'forecast':prediction,'passenger_estimate':round(pax,1),'historical_passenger_estimate':round(raw_pax,1) if np.isfinite(raw_pax) else None,'duration':duration if np.isfinite(duration) else None,'matching_flight_aircraft_records':int(exact) if np.isfinite(exact) else 0,'scenario':expected_passengers is not None}
