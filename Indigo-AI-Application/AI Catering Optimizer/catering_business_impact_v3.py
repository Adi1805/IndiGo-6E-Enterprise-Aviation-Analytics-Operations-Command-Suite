"""Read-only V3 simulation review and offline policy browser. No live catering orders."""
from pathlib import Path
from functools import lru_cache
import csv, json, math
ROOT=Path(__file__).resolve().parent
METRICS=['requests','stock','fulfilled','shortfall','closing','scenario_revenue','procurement','scenario_recovery','scenario_disposal_cost','scenario_unrecovered_units','contribution_proxy','objective']

def read_json(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))
def read_csv(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def close(a,b,label):
    if not math.isclose(float(a),float(b),rel_tol=0,abs_tol=.05):raise ValueError('Reconciliation failed: '+label)
def verify(root=ROOT):
    p3=read_json(root/'catering_v3_phase3'/'phase3_report.json')
    rd=root/'catering_v3_phase4_weekdayfix'
    if not (rd/'phase4_report.json').is_file():rd=root/'catering_v3_phase4_timefix'
    p4=read_json(rd/'phase4_report.json')
    if p3.get('synthetic') is not True or p4.get('synthetic') is not True:raise ValueError('Expected simulated reports')
    n=p3['evaluation_flights']['test'];close(n,p4['test_flights'],'test cohort')
    a=p3['results']['test']['phase2_baseline']['combined']; b=p3['results']['test']['phase3_optimized']['combined']; c=p4['rotation_scenario']; d=p4['delta']
    for k in METRICS:close(b[k],p4['baseline'][k],k)
    for k in ('requests','fulfilled','shortfall','scenario_revenue','stock'):close(b[k],c[k],k+' rotation')
    close(a['requests'],b['requests'],'baseline requests')
    for v in (a,b,c):
        close(v['requests'],v['fulfilled']+v['shortfall'],'request balance')
        close(v['contribution_proxy'],v['scenario_revenue']-v['procurement']+v['scenario_recovery']-v['scenario_disposal_cost'],'contribution')
    close(c['fresh_uplift']+d['transferred_units'],b['stock'],'fresh stock')
    close(c['fresh_uplift'],c['fulfilled']+c['terminal_closing'],'terminal inventory')
    close(b['procurement']-c['procurement'],d['avoided_procurement'],'procurement')
    close(c['contribution_proxy']-b['contribution_proxy'],d['net_contribution_gain'],'gain')
    close(d['avoided_procurement']-d['removed_first_sector_recovery']+d['removed_first_sector_disposal'],d['net_contribution_gain'],'net gain')
    pairs=read_csv(rd/'hypothetical_rotation_pairs.csv'); skus=read_csv(rd/'sku_carryover_summary.csv'); cat=read_csv(root/'catering_v3_phase2'/'historical_menu_catalogue.csv')
    catalog={x['sku']:x for x in cat}
    if len(cat)!=21 or len(catalog)!=21:raise ValueError('Expected 21 unique catalogue entries')
    if len(skus)!=21 or {x['sku'] for x in skus}!=set(catalog):raise ValueError('Incomplete carryover catalogue')
    close(len(pairs),p4['audit']['hypothetical_pairs'],'pair count'); used=set(); nt=0
    for x in pairs:
        u,v=int(x['previous_source_row_id']),int(x['next_source_row_id']); t=int(x['transferred_units'])
        if u==v or u in used or v in used or t<0 or x['scenario_only'].lower()!='true' or not p4['turnaround_window_minutes'][0]<=float(x['turn_minutes'])<=p4['turnaround_window_minutes'][1] or not 0<=float(x['assumed_hold_minutes'])<=p4['assumed_max_hold_minutes']:raise ValueError('Invalid hypothetical pair')
        used.update((u,v));nt+=t
    close(nt,d['transferred_units'],'pair transfers')
    sku_rows=[]
    for x in skus:
        t=int(x['transferred_units']); z=catalog[x['sku']]
        if t<0 or (t and z['category']!='Munchies'):raise ValueError('Invalid carryover SKU')
        if t:sku_rows.append(dict(product=z['product'],units=t))
    close(sum(x['units'] for x in sku_rows),nt,'SKU transfers')
    rows=[]
    for label,v in [('Phase 2 baseline',a),('Phase 3 optimized',b),('Phase 4 rotation',c)]:
        rows.append(dict(label=label,fulfillment=100*v['fulfilled']/v['requests'],shortfall=v['shortfall'],fresh=v.get('fresh_uplift',v['stock']),closing=v.get('terminal_closing',v['closing']),procurement=v['procurement'],revenue=v['scenario_revenue'],contribution=v['contribution_proxy'],objective=v['objective']))
    return dict(test_flights=n,validation_flights=p3['evaluation_flights']['validation'],rows=rows,delta=d,audit=p4['audit'],sku_rows=sorted(sku_rows,key=lambda x:-x['units']),rotation_source=rd.name,capacities=p3['capacities'],shortage_reduction_pct=100*(a['shortfall']-c['shortfall'])/a['shortfall'] if a['shortfall'] else None,contribution_change=c['contribution_proxy']-a['contribution_proxy'],objective_change=c['objective']-a['objective'])

def policies(root=ROOT):
    cat={x['sku']:x for x in read_csv(root/'catering_v3_phase2'/'historical_menu_catalogue.csv')}
    groups={}
    for x in read_csv(root/'catering_v3_phase3'/'optimized_group_stock_policy.csv'):
        z=cat[x['sku']]; target=int(x['target_stock']); eligible=x['eligible'].lower()=='true'
        if target<0 or (not eligible and target):raise ValueError('Invalid SKU policy')
        groups.setdefault(x['group'],[]).append(dict(sku=x['sku'],product=z['product'],category=z['category'],eligible=eligible,target=target,mean=float(x['mean_requests']),p50=int(x['p50']),p90=int(x['p90']),evidence=int(x['profile_rows'])))
    for k,rows in groups.items():
        if len(rows)!=21 or {x['sku'] for x in rows}!=set(cat):raise ValueError('Incomplete group '+k)
    return groups

PAGE='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Inventory &amp; Business Impact</title><style>
*{box-sizing:border-box}body{margin:0;padding:10px;background:#f4f7fc;color:#172c4c;font:14px Segoe UI,Arial,sans-serif}h1{font-size:23px;margin:0 0 5px}h2{font-size:18px;margin:0 0 12px}.panel{background:#fff;border:1px solid #dce5f1;border-radius:13px;padding:18px;margin-bottom:12px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px}.kpi{background:#f2f6fc;border:1px solid #e2e9f3;padding:12px;border-radius:10px}.kpi b{display:block;font-size:23px;margin-top:5px;color:#2c3a9c}.kpi b.negative{color:#a13a37}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;text-align:right}th,td{padding:9px 10px;border-bottom:1px solid #e6ebf3}th{background:#f3f6fb;font-weight:600}th:first-child,td:first-child{text-align:left}th:not(:first-child),td:not(:first-child){white-space:nowrap}.products th:nth-child(2),.products td:nth-child(2){text-align:left;white-space:normal}.products tr:last-child td{font-weight:600;background:#f3f6fb}.note{font-size:12px;color:#62748b;line-height:1.5;margin:8px 0 0}.filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:10px;align-items:end;margin-bottom:10px}.filters[hidden],[hidden]{display:none!important}label{display:block;font-size:12px;font-weight:600;margin-bottom:5px}select,button{padding:9px;border-radius:7px;border:1px solid #cbd8eb;font:inherit;max-width:100%;background:#fff;color:#172c4c}select{width:100%}button{background:#2c3a9c;color:white;cursor:pointer;font-weight:600;margin:0 0 12px}.error{color:#9d2424}.summaryline{display:flex;gap:24px;flex-wrap:wrap;margin:2px 0 12px}.summaryline b{color:#2c3a9c}.fallback{max-width:100%;margin-bottom:10px}
</style></head><body><main id="impact-content">
<div class="panel"><h1>Inventory &amp; Business Impact</h1>{% if error %}<p class="error">Unable to load inventory results. {{error}}</p>{% else %}
<p class="note" style="margin-bottom:12px">Simulated results · {{n(report.test_flights)}} flight records · 2 Aug–30 Sep 2026</p>
<div class="grid"><div class="kpi">Fewer unmet requests<b>{{pct(report.shortage_reduction_pct)}}%</b></div><div class="kpi">Packaged snacks reused<b>{{n(report.delta.transferred_units)}}</b></div><div class="kpi">Purchase costs avoided by reuse<b>{{money(report.delta.avoided_procurement)}}</b></div></div>
{% endif %}</div>
{% if not error %}
<div class="panel"><h2>Business results</h2><div class="scroll"><table><thead><tr><th>Measure</th><th>Baseline</th><th>Optimized stock</th><th>With snack reuse</th></tr></thead><tbody>{% for k,label,typ in metric_rows %}<tr><td>{{label}}</td>{% for r in report.rows %}<td>{{money(r[k]) if typ=='money' else (pct(r[k])+'%' if typ=='pct' else n(r[k]))}}</td>{% endfor %}</tr>{% endfor %}</tbody></table></div>
<p class="note">Estimated contribution change vs baseline: <strong>{{money(report.contribution_change)}}</strong>. Reuse assumes suitable packaged stock and permitted handling on hypothetical flight links.</p></div>
<div class="panel"><h2>Food &amp; beverage stock plan</h2><form method="get" id="stock-form">
<div class="fallback" id="fallback"><label for="group">Choose flight type</label><select id="group" name="group">{% for g in group_options %}<option value="{{g.key}}" {% if g.key==selected %}selected{% endif %}>{{g.label}}</option>{% endfor %}</select></div>
<div class="filters" id="filters" hidden><div><label for="aircraft">Aircraft</label><select id="aircraft"></select></div><div><label for="route">Route type</label><select id="route"></select></div><div><label for="meal">Meal period</label><select id="meal"></select></div><div><label for="hot">Hot food service</label><select id="hot"></select></div></div>
<button type="submit">View recommended stock</button></form>
<div class="summaryline"><span>Food: <b>{{food}} units</b></span><span>Drinks with food: <b>{{drink}} units</b></span></div>
<div class="scroll"><table class="products"><thead><tr><th>Product</th><th>Category</th><th>Average requests</th><th>Recommended stock</th></tr></thead><tbody>{% for s in policy if s.eligible %}<tr><td>{{s.product}}</td><td>{{s.category}}</td><td>{{pct(s.mean)}}</td><td><b>{{s.target}}</b></td></tr>{% endfor %}<tr><td>Total recommended stock</td><td></td><td></td><td>{{food+drink}}</td></tr></tbody></table></div>
<p class="note">Historical estimates for this flight type, not a live flight order. Only eligible menu items are shown; drinks exclude water and separate purchases.</p></div>
<script>
(function(){
  const all={{group_options|tojson}}, group=document.getElementById('group');
  const ids=['aircraft','route','meal','hot'], controls=ids.map(id=>document.getElementById(id));
  if (!all.length || !group || !controls.every(Boolean)) return;
  function populate(index, preferred){
    let choices=all.filter(g=>ids.slice(0,index).every((key,i)=>g[key]===controls[i].value));
    const field=ids[index], el=controls[index], values=[...new Set(choices.map(g=>g[field]))];
    el.replaceChildren(); values.forEach(v=>{const opt=document.createElement('option');opt.value=v;opt.textContent=v;el.appendChild(opt);});
    if(values.includes(preferred))el.value=preferred;
    el.disabled=values.length===1;
  }
  function update(start, prefs){
    for(let i=start;i<ids.length;i++)populate(i,prefs[i]);
    const selected=all.find(g=>ids.every((key,i)=>g[key]===controls[i].value));
    if(selected)group.value=selected.key;
  }
  const current=all.find(g=>g.key===group.value)||all[0];
  update(0,ids.map(k=>current[k]));
  controls.forEach((el,i)=>el.addEventListener('change',()=>update(i+1,controls.map(c=>c.value))));
  document.getElementById('fallback').hidden=true;document.getElementById('filters').hidden=false;
})();
</script>{% endif %}
</main><script>
(function(){const content=document.getElementById('impact-content');function resize(){try{if(window.frameElement)window.frameElement.style.height=Math.ceil(content.getBoundingClientRect().height+24)+'px';}catch(e){}}resize();if(typeof ResizeObserver==='function')new ResizeObserver(resize).observe(content);})();
</script></body></html>
'''

def n(v):
    s=str(abs(int(round(v)))); head=s[:-3]; tail=s[-3:]; parts=[]
    while head:parts.insert(0,head[-2:]);head=head[:-2]
    return ('-' if v<0 else '')+','.join(parts+[tail])
def pct(v):return '—' if v is None else f'{v:.2f}'
def money(v):return ('−' if v<0 else '')+'₹'+(f'{abs(v)/1e7:.2f} Cr' if abs(v)>=1e7 else f'{abs(v)/1e5:.2f} L' if abs(v)>=1e5 else n(abs(v)))
METRIC_ROWS=[('fulfillment','Requests fulfilled','pct'),('shortfall','Unmet requests','int'),('fresh','New stock loaded','int'),('procurement','Purchase costs','money'),('contribution','Estimated contribution','money')]

def friendly_groups(groups):
    route_labels={'DOMESTIC_INTERCITY':'Domestic intercity','DOMESTIC_REGIONAL_UDAN':'Domestic regional / UDAN','DOMESTIC_METRO_TRUNK':'Domestic metro routes','INTERNATIONAL_GULF_MIDDLE_EAST':'International – Gulf / Middle East','INTERNATIONAL_SOUTHEAST_ASIA':'International – Southeast Asia'}
    result=[]
    for key in sorted(groups):
        aircraft,route,meal,hot=key.split('|')
        if hot.lower() not in ('true','false'):raise ValueError('Invalid hot-service group')
        route=route_labels.get(route,route.replace('_',' ').capitalize())
        hot='Available' if hot.lower()=='true' else 'Not available'
        result.append(dict(key=key,aircraft=aircraft,route=route,meal=meal,hot=hot,label=f'{aircraft} · {route} · {meal} · Hot food: {hot}'))
    if len({(g['aircraft'],g['route'],g['meal'],g['hot']) for g in result})!=len(result):raise ValueError('Duplicate display group')
    return result

def register_business_impact(app):
    from flask import request, render_template_string
    @app.get('/catering-business-impact-v3')
    def catering_business_impact_page():
        try:
            report=verify(); groups=policies(); selected=request.args.get('group',next(iter(groups)))
            if selected not in groups:raise ValueError('Unknown operating group')
            policy=groups[selected]; food=sum(x['target'] for x in policy if x['sku'].startswith('FOOD_')); drink=sum(x['target'] for x in policy if x['sku'].startswith('BEV_'))
            return render_template_string(PAGE,error=None,report=report,group_options=friendly_groups(groups),selected=selected,policy=policy,food=food,drink=drink,n=n,pct=pct,money=money,metric_rows=METRIC_ROWS)
        except (OSError,ValueError,KeyError,StopIteration) as exc:
            return render_template_string(PAGE,error=str(exc)),422

if __name__=='__main__':
    report=verify();groups=policies();print(json.dumps(report,indent=2));print('[OK] Verified reports, stock conservation and',len(groups),'historical operating groups')
