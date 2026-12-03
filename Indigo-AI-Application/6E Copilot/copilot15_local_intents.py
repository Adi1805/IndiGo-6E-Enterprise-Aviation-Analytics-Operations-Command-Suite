"""Conservative local analytical templates; only match complete recognized requests.
No data values are hard-coded; unrecognized scope goes to the existing LLM planner.
"""
import re
from datetime import date
from calendar import month_name, month_abbr

MONTHS={name.lower():i for i in range(1,13) for name in (month_name[i],month_abbr[i])}

def local_bundle(question,s):
    q=re.sub(r'\s+',' ',question.lower().strip().rstrip('?.!')).strip()
    f='FACT_FLIGHT_OPERATIONS'; c='FACT_CATERING'; cargo='FACT_CARGO'
    def plan(t,group,metric=None,filters=None,month=False,limit=100):
        return {'table':t,'join':None,'groups':[t+'.'+group], 'metric':t+'.'+metric if metric else None,'aggregation':'sum' if metric else 'count','filters':filters or [],'order':'group_asc' if month else 'value_desc','limit':limit,'chart':'table',**({'month_group':True} if month else {})}
    def bundle(entries,visual='auto'):
        return {'analyses':[{'label':label,'plan':p} for label,p in entries],'visual':visual,'combine':None}
    def ready(*tables): return all(s.get(t,{}).get('ready') for t in tables)
    def bounds(t,year1,month1,year2,month2):
        start=date(year1,month1,1); end=date(year2+(month2==12),month2%12+1,1)
        if end<=start: raise ValueError('End month must not precede start month')
        return [{'column':t+'.FLIGHT_DATE','op':'date_gte','value':start.isoformat()},{'column':t+'.FLIGHT_DATE','op':'date_lt','value':end.isoformat()}]
    m=re.fullmatch(r'how have monthly meal sales and food wastage changed from ([a-z]+) (\d{4}) to ([a-z]+) (\d{4})',q)
    if m and ready(c) and m[1] in MONTHS and m[3] in MONTHS:
        fs=bounds(c,int(m[2]),MONTHS[m[1]],int(m[4]),MONTHS[m[3]])
        return bundle([('Monthly meals sold',plan(c,'FLIGHT_DATE','MEALS_SOLD',fs,True)),('Monthly meals wasted',plan(c,'FLIGHT_DATE','MEALS_WASTED',fs,True))])
    if q in ('what percentage of total flights is operated by each aircraft model','what percentage of total flights are operated by each aircraft model','show the distribution of total flights operated by aircraft model','what is the share of flights operated by each aircraft model') and ready(f):
        return bundle([('Share of non-cancelled flight records by aircraft model',plan(f,'AIRCRAFT_MODEL',filters=[{'column':f+'.IS_CANCELLED','op':'is_false','value':False}]))],'pie')
    if q in ('which crew bases have the highest number of pilots and cabin crew','compare pilot and cabin crew counts by base','how many pilots and cabin crew are based at each airport') and ready('DIM_PILOT','DIM_CABIN_CREW'):
        return bundle([('Pilot records by base',plan('DIM_PILOT','PILOT_BASE_AIRPORT')),('Cabin crew records by base',plan('DIM_CABIN_CREW','CREW_BASE_AIRPORT'))])
    m=re.fullmatch(r'how has monthly cargo revenue performed throughout (\d{4}), and which month generated the highest revenue',q)
    if m and ready(cargo):
        y=int(m[1]); return bundle([('Monthly cargo revenue',plan(cargo,'FLIGHT_DATE','REVENUE_INR',bounds(cargo,y,1,y,12),True))])
    m=re.fullmatch(r'identify the top (\d+) domestic routes by total passenger revenue in ([a-z]+) (\d{4})',q)
    if m and ready(f) and m[2] in MONTHS and 1<=int(m[1])<=100:
        y=int(m[3]); mo=MONTHS[m[2]]; fs=bounds(f,y,mo,y,mo)+[{'column':f+'.DOMESTIC_INTERNATIONAL','op':'eq','value':'Domestic'}]
        return bundle([('Passenger ticket revenue by domestic route',plan(f,'ROUTE','TICKET_REVENUE_INR',fs,limit=int(m[1])))])
    return None
