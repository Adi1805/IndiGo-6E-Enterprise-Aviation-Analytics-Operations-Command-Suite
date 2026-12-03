"""Presentation-only Indian number formatting for the 6E Copilot."""
from decimal import Decimal, InvalidOperation
from numbers import Real
import re

SCALES = ((Decimal('10000000'), 'crore'), (Decimal('100000'), 'lakh'), (Decimal('1000'), 'thousand'))

def decimal_value(value):
    if isinstance(value, bool) or not isinstance(value, (Real, Decimal)):
        return None
    try:
        d = Decimal(str(value))
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError):
        return None

def metric_units(metric='', aggregation=''):
    if aggregation in ('count', 'count_distinct'):
        return '', Decimal(1), False
    tokens = str(metric or '').split('.')[-1].upper().split('_')
    if any(x in tokens for x in ('PCT','PERCENT','PERCENTAGE')):
        return '', Decimal(1), True
    currency = '₹' if 'INR' in tokens else 'US$' if 'USD' in tokens else ''
    multiplier = Decimal(1)
    if currency:
        if any(x in tokens for x in ('LAKH','LAKHS','LAC','LACS')): multiplier = Decimal(100000)
        elif any(x in tokens for x in ('CRORE','CRORES','CR')): multiplier = Decimal(10000000)
        elif tokens[-1] in ('M','MILLION','MILLIONS'): multiplier = Decimal(1000000)
        elif tokens[-1] in ('B','BILLION','BILLIONS'): multiplier = Decimal(1000000000)
    return currency, multiplier, False

def indian_digits(value, places=2, trim=False):
    d = decimal_value(value)
    if d is None: return '—'
    sign = '-' if d < 0 else ''
    whole, _, frac = format(abs(d), f'.{places}f').partition('.')
    if len(whole)>3:
        tail=whole[-3:]; head=whole[:-3]; pairs=[]
        while head:
            pairs.insert(0,head[-2:]); head=head[:-2]
        whole=','.join(pairs+[tail])
    if trim: frac=frac.rstrip('0')
    return sign+whole+('.'+frac if frac else '')

def choose_scale(magnitude, percent=False):
    if not percent:
        for divisor, label in SCALES:
            if magnitude>=divisor: return divisor,label
    return Decimal(1),''

def format_value(value, metric='', aggregation='', compact=True):
    if value is None: return 'not available'
    d=decimal_value(value)
    if d is None:
        return 'not available' if isinstance(value,(Real,Decimal)) else str(value)
    currency,multiplier,percent=metric_units(metric,aggregation)
    base=d*multiplier
    divisor,label=choose_scale(abs(base),percent) if compact else (Decimal(1),'')
    scaled=base/divisor
    # Retain small nonzero fractions; keep INR/US$ exact-table values in base currency.
    places=2 if label or currency or percent or scaled!=scaled.to_integral_value() else 0
    if scaled!=0 and abs(scaled)<Decimal('0.01'):
        places=max(places,min(12,2-scaled.adjusted()))
    if not compact and scaled!=scaled.to_integral_value():
        places=max(places,min(12,-scaled.normalize().as_tuple().exponent))
    sign='-' if scaled<0 else ''
    return sign+currency+indian_digits(abs(scaled),places,trim=not bool(label or currency or percent))+(' '+label if label else '')+('%' if percent else '')

def chart_scale(values,metric='',aggregation=''):
    currency,multiplier,percent=metric_units(metric,aggregation)
    finite=[abs(d*multiplier) for v in values if (d:=decimal_value(v)) is not None]
    divisor,label=choose_scale(max(finite,default=Decimal(0)),percent)
    unit=' '.join(x for x in (currency,label) if x) or ('%' if percent else '')
    return multiplier,divisor,label,unit,currency,percent

def chart_figure(result,pretty):
    import pandas as pd
    import plotly.express as px
    data=result['rows']; x=result['groups'][0]; kind=result['chart']; metric=result['metric']; agg=result['aggregation']
    df=pd.DataFrame(data)
    mult,divisor,scale,unit,currency,percent=chart_scale(df['Value'].tolist(),metric,agg)
    df['_indian_value']=[float(d*mult/divisor) if (d:=decimal_value(v)) is not None else None for v in df['Value']]
    df['_indian_hover']=[format_value(v,metric,agg) for v in df['Value']]
    df['_indian_exact']=[format_value(v,metric,agg,compact=False) for v in df['Value']]
    metric_label=pretty(metric)
    if agg in ('count','count_distinct'):
        metric_label=('Distinct count of ' if agg=='count_distinct' else 'Count of ')+metric_label if metric!='Rows' else 'Records'
    elif currency:
        metric_label=re.sub(r'\b(?:INR|USD|Lakhs|Lakh|Crores|Crore)\b','',metric_label,flags=re.I)
        if str(metric).upper().endswith('_USD_M'): metric_label=re.sub(r'\bM\s*$','',metric_label)
        metric_label=' '.join(metric_label.split())
    if percent: metric_label=metric_label.replace('%','').strip()
    axis_title=metric_label+(f' ({unit})' if unit else '')
    group_label=pretty(x)
    cd=['_indian_hover','_indian_exact']
    horizontal=kind=='bar' and (len(df)>5 or df[x].astype(str).str.len().max()>18)
    if kind=='line':
        fig=px.line(df,x=x,y='_indian_value',markers=True,custom_data=cd)
        fig.update_xaxes(type='category',categoryorder='array',categoryarray=df[x].astype(str).tolist())
    elif kind=='pie':
        fig=px.pie(df,names=x,values='_indian_value',custom_data=cd)
    elif horizontal:
        fig=px.bar(df,x='_indian_value',y=x,orientation='h',custom_data=cd,color_discrete_sequence=['#168EF5'])
        fig.update_yaxes(autorange='reversed')
    else:
        fig=px.bar(df,x=x,y='_indian_value',custom_data=cd,color_discrete_sequence=['#168EF5'])
    if kind=='pie':
        fig.update_traces(hovertemplate='%{label}<br>'+metric_label+': %{customdata[0]}<br>Exact: %{customdata[1]}<br>Share: %{percent}<extra></extra>')
    else:
        group_token='%{y}' if horizontal else '%{x}'
        fig.update_traces(hovertemplate=group_token+'<br>'+metric_label+': %{customdata[0]}<br>Exact: %{customdata[1]}<extra></extra>')
        axis=dict(title_text=axis_title,tickformat='.2~f',ticksuffix=(' '+('Cr' if scale=='crore' else 'L' if scale=='lakh' else 'K') if scale else '%' if percent else ''),showexponent='none',exponentformat='none')
        if horizontal: fig.update_xaxes(**axis); fig.update_yaxes(title_text=group_label)
        else: fig.update_yaxes(**axis); fig.update_xaxes(title_text=group_label)
    fig.update_layout(template='plotly_white',margin=dict(t=25,b=45,l=30,r=30),height=min(900,max(320,len(df)*23 if kind=='bar' else 350)),legend_title_text='')
    return fig

def table_rows(result,pretty,exact=False):
    out=[]
    for row in result['rows']:
        item={pretty(g):row.get(g) for g in result['groups']}
        item['Value']=format_value(row.get('Value'),result['metric'],result['aggregation'],compact=not exact)
        if 'Records' in row: item['Records']=format_value(row['Records'],compact=not exact)
        out.append(item)
    return out
