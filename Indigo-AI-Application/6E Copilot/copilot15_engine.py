"""Local, bounded analytics for the 15 exported Power BI tables.
No source CSV changes. Gemini returns a JSON plan, never executable SQL.
"""
from __future__ import annotations
import argparse, csv, json, os, re, tempfile, threading
from pathlib import Path
from contextlib import contextmanager
from collections import Counter

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get('COPILOT_DATA_DIR', r'D:\Indigo Power BI'))
CACHE = Path(os.environ.get('COPILOT_CACHE_DIR', str(HERE / 'copilot15_cache')))
EXPECTED = json.loads((HERE/'copilot_schema.json').read_text(encoding='utf-8'))
TABLES = list(EXPECTED)
MANIFEST = CACHE/'manifest.json'
LOCK = threading.Lock()
# Explicit, candidate many-to-one relationships. Checked against actual keys before use.
RELATIONS = {
 'flight_origin': ('FACT_FLIGHT_OPERATIONS','ORIGIN_IATA','DIM_DESTINATIONS','AIRPORT_CODE'),
 'flight_destination': ('FACT_FLIGHT_OPERATIONS','DESTINATION_IATA','DIM_DESTINATIONS','AIRPORT_CODE'),
 'cargo_origin': ('FACT_CARGO','ORIGIN_IATA','DIM_DESTINATIONS','AIRPORT_CODE'),
 'cargo_destination': ('FACT_CARGO','DESTINATION_IATA','DIM_DESTINATIONS','AIRPORT_CODE'),
 'catering_airport': ('FACT_CATERING','CATERING_LOADING_AIRPORT_IATA','DIM_DESTINATIONS','AIRPORT_CODE'),
 'duty_origin': ('FACT_CREW_DUTY','ORIGIN_IATA','DIM_DESTINATIONS','AIRPORT_CODE'),
 'duty_destination': ('FACT_CREW_DUTY','DESTINATION_IATA','DIM_DESTINATIONS','AIRPORT_CODE'),
 'payroll_cabin': ('FACT_CREW_MONTHLY_PAYROLL','CABIN_CREW_ID','DIM_CABIN_CREW','CABIN_CREW_ID'),
 'duty_captain': ('FACT_CREW_DUTY','CAPTAIN_IGA_CODE','DIM_PILOT','IGA_CODE'),
 'duty_first_officer': ('FACT_CREW_DUTY','FIRST_OFFICER_IGA_CODE','DIM_PILOT','IGA_CODE'),
 'ground_airport': ('FACT_GROUND_HANDLER','Airport_IATA','DIM_DESTINATIONS','AIRPORT_CODE'),
 'gsa_airport': ('DIM_GSA','AIRPORT_CODE','DIM_DESTINATIONS','AIRPORT_CODE'),
}
for t in ('FACT_FLIGHT_OPERATIONS','FACT_CARGO','FACT_CATERING','FACT_CREW_DUTY'):
 RELATIONS[t.lower()+'_date']=(t,'FLIGHT_DATE','DIM_DATE','Date')
RELATIONS['payroll_date']=('FACT_CREW_MONTHLY_PAYROLL','PAYROLL_DATE','DIM_DATE','Date')

# Do not expose direct personnel identifiers, sensitive medical/license/card fields,
# or shipment IDs in the planner or interactive groupings. Internal joins still work.
def public_column(table, col):
 u=col.upper()
 if table in ('DIM_PILOT','DIM_CABIN_CREW','FACT_CREW_DUTY','FACT_CREW_MONTHLY_PAYROLL'):
  if any(s in u for s in ('IGA_CODE','FULL_NAME','LICENSE_NUMBER','CARD_NUMBER','APPLICATION_ID','MEDICAL_STATUS','CABIN_CREW_ID','PILOT_ID','HEIGHT_CM','WEIGHT_KG','BMI')): return False
 if table=='FACT_CARGO' and u in ('AIR_WAYBILL_NUMBER',): return False
 return True

def ident(x): return '"'+x.replace('"','""')+'"'
def literal(x): return "'"+str(x).replace("'","''")+"'"
def fp(p):
 s=p.stat(); return {'size':s.st_size,'mtime_ns':s.st_mtime_ns}
def source(t): return DATA/(t+'.csv')
def parquet(t): return CACHE/(t+'.parquet')
def read_header(p):
 with p.open('r',encoding='utf-8-sig',newline='') as f: cols=next(csv.reader(f))
 if not cols or any(not c.strip() for c in cols) or len({c.casefold() for c in cols})!=len(cols): raise ValueError('Empty or duplicate CSV header')
 return cols

def manifest():
 try: return json.loads(MANIFEST.read_text(encoding='utf-8'))
 except (OSError,ValueError): return {}

def status():
 m=manifest(); out={}
 for t in TABLES:
  p=source(t); e=m.get(t,{})
  try:
   h=read_header(p); current=fp(p)
   ready=e.get('source')==current and e.get('columns')==h and e.get('format')==1 and parquet(t).is_file() and e.get('parquet')==fp(parquet(t))
   out[t]={'exists':True,'ready':ready,'columns':h,'rows':e.get('rows') if ready else None,'revenue':e.get('revenue') if ready else None,'error':None}
  except (OSError,ValueError,StopIteration) as exc: out[t]={'exists':p.is_file(),'ready':False,'columns':[],'rows':None,'revenue':None,'error':str(exc)}
 return out

@contextmanager
def connect():
 import duckdb
 CACHE.mkdir(parents=True,exist_ok=True)
 spill=CACHE/'spill'; spill.mkdir(exist_ok=True)
 c=duckdb.connect(':memory:',config={'memory_limit':'2GB','threads':'4','temp_directory':str(spill),'preserve_insertion_order':'false'})
 try: yield c
 finally: c.close()

def number(expr): return f'TRY_CAST(NULLIF(TRIM({expr}), \'\') AS DECIMAL(38,6))'

def save_manifest(m):
 tmp=MANIFEST.with_suffix('.tmp'); tmp.write_text(json.dumps(m,indent=2),encoding='utf8'); os.replace(tmp,MANIFEST)

def build():
 CACHE.mkdir(parents=True,exist_ok=True); m=manifest(); errors=[]
 for t in TABLES:
  try:
   p=source(t); h=read_header(p); before=fp(p)
   if status()[t]['ready']:
    print(f'[CACHED] {t}: {m[t]["rows"]:,} rows',flush=True); continue
   print(f'[BUILD] {t}: {before["size"]/1048576:.1f} MiB',flush=True)
   tmp=CACHE/(t+'.building.parquet'); tmp.unlink(missing_ok=True)
   # Explicit VARCHAR types preserve source values and IDs; numeric metrics are cast on demand.
   mapping='{'+', '.join(literal(k)+": 'VARCHAR'" for k in h)+'}'
   with connect() as c:
    c.execute(f"COPY (SELECT * FROM read_csv({literal(p)}, header=true, auto_detect=false, columns={mapping}, delim=',', quote='\"', escape='\"')) TO {literal(tmp)} (FORMAT PARQUET, COMPRESSION ZSTD)")
    rows=c.execute(f'SELECT count(*) FROM read_parquet({literal(tmp)})').fetchone()[0]
    rev=None
    if t=='FACT_CARGO' and 'REVENUE_INR' in h:
     x=ident('REVENUE_INR'); val=number(x)
     total,bad=c.execute(f"SELECT sum({val}), count(*) FILTER (WHERE NULLIF(TRIM({x}),'') IS NOT NULL AND {val} IS NULL) FROM read_parquet({literal(tmp)})").fetchone()
     if bad==0 and total is not None: rev=str(total)
   if before!=fp(p): raise RuntimeError('Source changed during conversion; retry')
   os.replace(tmp,parquet(t))
   m[t]={'source':before,'parquet':fp(parquet(t)),'columns':h,'rows':rows,'revenue':rev,'format':1}; save_manifest(m)
   print(f'[OK] {t}: {rows:,} rows',flush=True)
  except Exception as exc:
   errors.append(t); print(f'[ERROR] {t}: {exc}',flush=True)
 print(f'Indexed: {sum(x["ready"] for x in status().values())}/15',flush=True)
 return 1 if errors else 0

AGGS=('count','count_distinct','sum','avg','min','max')
CHARTS=('bar','line','pie','table')
def schema_for_planner(s):
 return {t:[k for k in e['columns'] if public_column(t,k)] for t,e in s.items() if e['ready']}

def resolve_ref(ref, allowed):
 if not isinstance(ref,str) or '.' not in ref: raise ValueError('Use TABLE.COLUMN references')
 t,col=ref.split('.',1)
 if t not in allowed or col not in allowed[t]: raise ValueError('Unknown or restricted field: '+ref)
 return ('b' if t==next(iter(allowed)) else 'd')+'.'+ident(col)

def key_expr(alias,col, date=False):
 x=f'NULLIF(TRIM({alias}.{ident(col)}),\'\')'
 if date: return f'TRY_CAST({x} AS DATE)'
 return f'UPPER({x})'

def relation_sql(rel):
 bt,bk,dt,dk=RELATIONS[rel]; date=dt=='DIM_DATE'
 return key_expr('b',bk,date),key_expr('d',dk,date)

def check_join(c, rel, s):
 bt,bk,dt,dk=RELATIONS[rel]
 if not s[dt]['ready'] or bk not in s[bt]['columns'] or dk not in s[dt]['columns']: raise ValueError('Join columns unavailable')
 b,d=relation_sql(rel)
 if c.execute(f'SELECT 1 FROM {ident(dt)} d WHERE {d} IS NOT NULL GROUP BY {d} HAVING count(*)>1 LIMIT 1').fetchone(): raise ValueError('Dimension key is not unique; join blocked to prevent duplicated totals')
 total,matched=c.execute(f'SELECT count(*),count({d}) FROM {ident(bt)} b LEFT JOIN {ident(dt)} d ON {b}={d}').fetchone()
 if total and not matched: raise ValueError('No matching relationship keys; join blocked')
 return total,matched

def compile_plan(plan,s):
 if not isinstance(plan,dict): raise ValueError('Plan must be a JSON object')
 t=plan.get('table'); available=schema_for_planner(s)
 if not isinstance(t,str) or t not in available: raise ValueError('Select an indexed dataset')
 allowed={t:available[t]}; join=plan.get('join') or None
 sqlfrom=f' FROM {ident(t)} b'
 if join:
  if not isinstance(join,str) or join not in RELATIONS or RELATIONS[join][0]!=t: raise ValueError('Unsupported relationship')
  dt=RELATIONS[join][2]
  if dt not in available: raise ValueError('Dimension is not indexed')
  allowed[dt]=available[dt]; b,d=relation_sql(join); sqlfrom+=f' LEFT JOIN {ident(dt)} d ON {b}={d}'
 groups=plan.get('groups',[])
 if not isinstance(groups,list) or len(groups)>2 or len(set(map(str,groups)))!=len(groups): raise ValueError('Choose up to two distinct grouping fields')
 gs=[resolve_ref(x,allowed) for x in groups]
 if plan.get('month_group',False):
  if plan['month_group'] is not True or len(groups)!=1 or groups[0]!=t+'.FLIGHT_DATE': raise ValueError('Month grouping requires the base FLIGHT_DATE field')
  gs=[f"strftime(TRY_CAST(NULLIF(TRIM({gs[0]}),'') AS DATE), '%Y-%m')"]
 agg=plan.get('aggregation','count'); metric=plan.get('metric')
 if agg not in AGGS: raise ValueError('Unsupported aggregation')
 x=resolve_ref(metric,allowed) if metric else None
 if agg!='count' and not x: raise ValueError('Choose a metric')
 if agg=='sum' and metric and any(part in metric.upper() for part in ('_PCT','PERCENT','_RATE','_RATIO','_FLAG')): raise ValueError('Summing rates, percentages, ratios or flags is disabled; choose an appropriate aggregation')
 if join and metric and not metric.startswith(t+'.') and agg in ('sum','avg'): raise ValueError('Aggregate dimension metrics from the dimension directly, not after joining repeated fact rows')
 bad='0'; valid='count(*)'
 if agg=='count': val='count(*)' if not x else f"count(NULLIF(TRIM({x}),''))"
 elif agg=='count_distinct': val=f"count(DISTINCT NULLIF(TRIM({x}),''))"
 else:
  n=number(x); val=f'{agg}({n})'; valid=f'count({n})'; bad=f"count(*) FILTER (WHERE NULLIF(TRIM({x}),'') IS NOT NULL AND {n} IS NULL)"
 filters=plan.get('filters',[]); conditions=[]; params=[]
 if not isinstance(filters,list) or len(filters)>5: raise ValueError('At most five filters')
 for f in filters:
  if not isinstance(f,dict): raise ValueError('Invalid filter')
  e=resolve_ref(f.get('column'),allowed); op=f.get('op'); v=f.get('value')
  if op in ('in','contains_any'):
   if not isinstance(v,list) or not 1<=len(v)<=20 or any(not isinstance(z,str) or not z.strip() or len(z)>200 for z in v): raise ValueError('Expected 1–20 nonempty alternatives')
   part=f'UPPER(TRIM({e}))=UPPER(?)' if op=='in' else f'contains(UPPER({e}),UPPER(?))'
   conditions.append('('+' OR '.join([part]*len(v))+')'); params.extend(v); continue
  if op in ('date_gte','date_lt'):
   from datetime import date
   if f['column']!=t+'.FLIGHT_DATE' or not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v): raise ValueError('Use ISO dates on the base FLIGHT_DATE field')
   date.fromisoformat(v)
   conditions.append(f"TRY_CAST(NULLIF(TRIM({e}),'') AS DATE) {'>=' if op=='date_gte' else '<'} CAST(? AS DATE)"); params.append(v); continue
  if op=='is_false':
   if f['column']!='FACT_FLIGHT_OPERATIONS.IS_CANCELLED' or v is not False: raise ValueError('Boolean filter only supports IS_CANCELLED=false')
   conditions.append(f'LOWER(TRIM({e})) IN (\'false\',\'0\',\'no\',\'n\',\'f\')'); continue
  if op not in ('eq','contains','gte','lte') or not isinstance(v,(str,int,float)) or len(str(v))>200: raise ValueError('Invalid filter operator or value')
  if op=='eq': conditions.append(f'UPPER(TRIM({e}))=UPPER(?)'); params.append(str(v))
  elif op=='contains': conditions.append(f'contains(UPPER({e}),UPPER(?))'); params.append(str(v))
  else:
   try: v=float(v)
   except (TypeError,ValueError): raise ValueError('Numeric filter requires a number')
   import math
   if not math.isfinite(v): raise ValueError('Numeric filter requires finite number')
   conditions.append(f'{number(e)} {">=" if op=="gte" else "<="} ?'); params.append(v)
 where=' WHERE '+' AND '.join(conditions) if conditions else ''
 select=', '.join([f'{e} AS g{i+1}' for i,e in enumerate(gs)]+[f'{val} AS value',f'{bad} AS invalid_values',f'{valid} AS valid_values','count(*) AS matched_rows'])
 aggregate='SELECT '+select+sqlfrom+where+(' GROUP BY '+','.join(str(i+1) for i in range(len(gs))) if gs else '')
 chart=plan.get('chart','bar')
 if chart not in CHARTS: raise ValueError('Invalid chart')
 limit=plan.get('limit',30)
 if type(limit)!=int or not 1<=limit<=100: raise ValueError('Limit must be 1 to 100')
 order=plan.get('order','value_desc')
 if order not in ('value_desc','value_asc','group_asc'): raise ValueError('Invalid order')
 ordering='value DESC NULLS LAST' if order=='value_desc' else ('value ASC NULLS LAST' if order=='value_asc' else ('g1 ASC NULLS LAST' if gs else 'value'))
 if gs and order!='group_asc': ordering+=', g1 ASC NULLS LAST'
 if len(gs)==2: ordering+=', g2 ASC NULLS LAST'
 sql=f'SELECT *, count(*) OVER() AS total_groups, sum(invalid_values) OVER() AS total_invalid, sum(matched_rows) OVER() AS total_matched FROM ({aggregate}) a ORDER BY {ordering} LIMIT {limit}'
 return sql,params,allowed,join,groups,agg,metric,chart

def run_plan(plan):
 s=status(); sql,params,allowed,join,groups,agg,metric,chart=compile_plan(plan,s)
 with LOCK,connect() as c:
  for t in allowed: c.execute(f'CREATE VIEW {ident(t)} AS SELECT * FROM read_parquet({literal(parquet(t))})')
  # All tables used by the plan are fixed local files; disable external access after binding views
  # DuckDB may require external access at view execution, so no untrusted SQL is accepted instead.
  # Guard against silently losing records when a date or cancellation flag is unreadable.
  base=plan['table']; filters=plan.get('filters',[])
  if plan.get('month_group') or any(f.get('op') in ('date_gte','date_lt') for f in filters):
   field=ident('FLIGHT_DATE')
   if c.execute(f"SELECT 1 FROM {ident(base)} WHERE TRY_CAST(NULLIF(TRIM({field}),'') AS DATE) IS NULL LIMIT 1").fetchone(): raise ValueError('Some flight dates cannot be parsed reliably; inspect the export date format before calculating monthly totals.')
  if any(f.get('op')=='is_false' for f in filters):
   field=ident('IS_CANCELLED')
   if c.execute(f"SELECT 1 FROM {ident(base)} WHERE {field} IS NULL OR LOWER(TRIM({field})) NOT IN ('false','0','no','n','f','true','1','yes','y','t') LIMIT 1").fetchone(): raise ValueError('Unrecognized cancellation flag; cannot reliably count non-cancelled flights.')
  coverage=check_join(c,join,s) if join else None
  data=c.execute(sql,params).fetchall()
 if not data: return {'rows':[],'groups':groups,'chart':chart,'summary':'No matching groups.','metric':metric or 'Rows','aggregation':agg}
 n=len(groups); total_groups,total_invalid,total_matched=data[0][-3:]
 if total_invalid: raise ValueError(f'{total_invalid:,} nonblank metric values are not valid numbers; no total reported. Select another metric or clean the export.')
 rows=[]
 for r in data:
  val=r[n]; rows.append({**{g:(r[i] if r[i] is not None else '(blank)') for i,g in enumerate(groups)},'Value':float(val) if val is not None and agg not in ('count','count_distinct') else val,'Records':r[n+3]})
 desc=f'{agg.upper()} of {metric or "records"} · {total_matched or 0:,} matching source records'
 if not groups:
  v=rows[0]['Value']; desc+=' · Result: '+(f'{v:,.2f}' if isinstance(v,float) else f'{v:,}' if v is not None else 'No nonblank numeric values')
 else: desc+=f' · Showing {len(rows)} of {total_groups} groups'
 if coverage: desc+=f' · Join matched {coverage[1]:,}/{coverage[0]:,} base records before filters (unmatched retained).'
 if agg in ('sum','avg','min','max'): desc+=' · Blank numeric values excluded.'
 return {'rows':rows,'groups':groups,'chart':chart,'summary':desc,'metric':metric or 'Rows','aggregation':agg,'truncated':len(rows)<total_groups}

# Offline examples use exact supplied header names, not guessed values.
QUICK={
 'Cargo revenue by aircraft': {'table':'FACT_CARGO','groups':['FACT_CARGO.AIRCRAFT_MODEL'],'metric':'FACT_CARGO.REVENUE_INR','aggregation':'sum','chart':'bar'},
 'Fleet composition': {'table':'DIM_FLEET','groups':['DIM_FLEET.AIRCRAFT_TYPE'],'aggregation':'count','chart':'bar'},
 'Monthly cargo revenue trend': {'table':'FACT_CARGO','groups':['FACT_CARGO.Cargo_Year_Month'],'metric':'FACT_CARGO.REVENUE_INR','aggregation':'sum','chart':'line','order':'group_asc'},
 'Codeshare partners': {'table':'FACT_CODESHARE_DESTINATIONS','groups':['FACT_CODESHARE_DESTINATIONS.PARTNER_AIRLINE'],'metric':'FACT_CODESHARE_DESTINATIONS.DESTINATION_KEY','aggregation':'count_distinct','chart':'bar'},
 'Pilot workforce by base': {'table':'DIM_PILOT','groups':['DIM_PILOT.PILOT_BASE_AIRPORT'],'aggregation':'count','chart':'bar'},
 'Cabin crew by base': {'table':'DIM_CABIN_CREW','groups':['DIM_CABIN_CREW.CREW_BASE_AIRPORT'],'aggregation':'count','chart':'bar'},
 'Flight revenue by route': {'table':'FACT_FLIGHT_OPERATIONS','groups':['FACT_FLIGHT_OPERATIONS.ROUTE'],'metric':'FACT_FLIGHT_OPERATIONS.TOTAL_FLIGHT_REVENUE_INR','aggregation':'sum','chart':'bar'},
 'Fleet pending orders': {'table':'DIM_FLEET_ORDER_BOOK','groups':['DIM_FLEET_ORDER_BOOK.AIRCRAFT_MODEL'],'metric':'DIM_FLEET_ORDER_BOOK.PENDING_DELIVERY_COUNT','aggregation':'sum','chart':'bar'},
 'Average turnaround by station': {'table':'DIM_TURNAROUND','groups':['DIM_TURNAROUND.STATION'],'metric':'DIM_TURNAROUND.TURNAROUND_MINS','aggregation':'avg','chart':'bar'},
 'Crew payroll by base': {'table':'FACT_CREW_MONTHLY_PAYROLL','groups':['FACT_CREW_MONTHLY_PAYROLL.CREW_BASE_AIRPORT'],'metric':'FACT_CREW_MONTHLY_PAYROLL.GROSS_MONTHLY_SALARY_INR','aggregation':'avg','chart':'bar'},
 'Meal wastage by airport': {'table':'FACT_CATERING','groups':['FACT_CATERING.AIRPORT_IATA'],'metric':'FACT_CATERING.MEALS_WASTED','aggregation':'sum','chart':'bar'},
 'Crew duty hours by aircraft': {'table':'FACT_CREW_DUTY','groups':['FACT_CREW_DUTY.AIRCRAFT_TYPE'],'metric':'FACT_CREW_DUTY.DUTY_HOURS','aggregation':'avg','chart':'bar'},
 'Ground handlers by airport': {'table':'FACT_GROUND_HANDLER','groups':['FACT_GROUND_HANDLER.Airport_IATA','FACT_GROUND_HANDLER.Ground_Handler'],'aggregation':'count','chart':'table'},
 'GSA sales by country': {'table':'DIM_GSA','groups':['DIM_GSA.COUNTRY'],'metric':'DIM_GSA.ACTUAL_ANNUAL_SALES_USD_M','aggregation':'sum','chart':'bar'},
 'Destinations by country': {'table':'DIM_DESTINATIONS','groups':['DIM_DESTINATIONS.COUNTRY'],'aggregation':'count','chart':'bar'},
 'Calendar dates by year': {'table':'DIM_DATE','groups':['DIM_DATE.Year'],'aggregation':'count','chart':'table'},
}

def ai_plan(question):
 key=os.environ.get('GEMINI_API_KEY','')
 if not key: raise ValueError('Gemini API key is not set. Use local quick prompts or the Query Builder below.')
 from google import genai
 from google.genai import types
 s=status(); schema=schema_for_planner(s)
 rel={k:[v[0],v[2]] for k,v in RELATIONS.items() if v[0] in schema and v[2] in schema}
 instructions='''You are a query planner for a historical airline project. Output JSON only. No SQL. Use exact case-sensitive TABLE.COLUMN references from the schema. Select ONE base table, optionally ONE listed many-to-one relationship with that base, at most two groups, one metric and at most five filters. Count means row count unless metric supplied; count_distinct counts nonblank unique values. Numeric aggregations sum,avg,min,max only for genuinely numeric fields. Never treat flight number alone as unique flight or sum percentages. Do not confuse target/annual values repeated per row with actual totals. Do not invent fields, facts, filters or join relationships. If unsupported (including multiple metrics, arbitrary fact joins, ratios, complex time logic or individual sensitive data), return {"unsupported":"reason"}. Otherwise return {"table":"TABLE","join":null,"groups":["TABLE.COLUMN"],"metric":null,"aggregation":"count","filters":[],"chart":"bar","order":"value_desc","limit":30}. Allowed filter object {"column":"TABLE.COLUMN","op":"eq|contains|gte|lte","value":"..."}. Allowed charts bar,line,pie,table; order value_desc,value_asc,group_asc; limit 1-100. Dates in equality filters must use exact exported format; do not guess. Do not claim operational compliance. Schema follows:'''
 client=genai.Client(api_key=key,http_options=types.HttpOptions(timeout=30000,retry_options=types.HttpRetryOptions(attempts=1)))
 model=os.environ.get('GEMINI_MODEL','gemini-2.5-flash-lite')
 res=client.models.generate_content(model=model,contents=instructions+'\n'+json.dumps(schema)+'\nRelationships:'+json.dumps(rel)+'\nQuestion:'+question[:1000],config=types.GenerateContentConfig(response_mime_type='application/json',temperature=0,max_output_tokens=1000))
 plan=json.loads(res.text)
 if not isinstance(plan,dict): raise ValueError('AI returned invalid plan')
 if plan.get('unsupported'): raise ValueError(str(plan['unsupported'])[:400])
 return plan

def selftest():
 global DATA,CACHE,MANIFEST
 old=(DATA,CACHE,MANIFEST)
 with tempfile.TemporaryDirectory() as tmp:
  DATA=Path(tmp)/'csv'; DATA.mkdir(); CACHE=Path(tmp)/'cache'; MANIFEST=CACHE/'manifest.json'
  for t,cols in EXPECTED.items():
   with source(t).open('w',encoding='utf8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=cols); w.writeheader(); row={c:'' for c in cols}
    for col in cols:
     if col in ('AIRPORT_CODE','ORIGIN_IATA','DESTINATION_IATA','Airport_IATA','CATERING_LOADING_AIRPORT_IATA'): row[col]='BOM'
    if t=='FACT_CARGO': row.update(REVENUE_INR='123.50',AIRCRAFT_MODEL='A320',Cargo_Year_Month='2026-01')
    if t=='DIM_DESTINATIONS': row.update(COUNTRY='India')
    w.writerow(row)
  s={t:{'ready':True,'columns':c} for t,c in EXPECTED.items()}
  for p in QUICK.values(): compile_plan(p,s)
  try: compile_plan({'table':'DIM_PILOT','groups':['DIM_PILOT.FULL_NAME']},s); raise AssertionError('Privacy guard failed')
  except ValueError: pass
  try: compile_plan({'table':'FACT_CARGO','groups':['FACT_CARGO.BAD; DROP TABLE']},s); raise AssertionError('SQL guard failed')
  except ValueError: pass
  print('[PASS] All 16 example plans and privacy / identifier guards',flush=True)
  import importlib.util
  if not importlib.util.find_spec('duckdb'):
   print('[SKIP] DuckDB unavailable; runtime tests require dependency',flush=True); DATA,CACHE,MANIFEST=old; return 2
  assert build()==0
  assert sum(x['ready'] for x in status().values())==15
  for t in TABLES: assert run_plan({'table':t,'aggregation':'count'})['rows'][0]['Value']==1
  assert run_plan(QUICK['Cargo revenue by aircraft'])['rows'][0]['Value']==123.5
  result=run_plan({'table':'FACT_CARGO','join':'cargo_origin','groups':['DIM_DESTINATIONS.COUNTRY'],'aggregation':'sum','metric':'FACT_CARGO.REVENUE_INR'})
  assert result['rows'][0]['Value']==123.5
  # A duplicate dimension key must be rejected after rebuild.
  with source('DIM_DESTINATIONS').open('a',encoding='utf8',newline='') as f: csv.writer(f).writerow(['Mumbai','Domestic','BOM','India'])
  assert build()==0
  try: run_plan({'table':'FACT_CARGO','join':'cargo_origin','aggregation':'count'}); raise AssertionError('Duplicate join guard failed')
  except ValueError as exc: assert 'not unique' in str(exc)
  print('[PASS] All 15 tables, cargo totals, joins and duplicate-key rejection',flush=True)
 DATA,CACHE,MANIFEST=old
 return 0

if __name__=='__main__':
 p=argparse.ArgumentParser(); p.add_argument('--build',action='store_true'); p.add_argument('--self-test',action='store_true'); a=p.parse_args()
 if a.self_test: raise SystemExit(selftest())
 if a.build: raise SystemExit(build())
 print(json.dumps(status(),indent=2))
