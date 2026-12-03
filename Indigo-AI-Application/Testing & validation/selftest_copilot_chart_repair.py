"""Offline contract and rendering tests. Does not call Gemini or open local production data."""
import copilot15_engine as e
import copilot15_conversation as c
from copilot15_local_intents import local_bundle
from copilot15_indian_format import chart_figure
s={t:{'ready':True,'columns':cols} for t,cols in e.EXPECTED.items()}
questions=[
('How have monthly meal sales and food wastage changed from September 2025 to September 2026?', ['line','line']),
('What percentage of total flights is operated by each aircraft model?', ['pie']),
('Which crew bases have the highest number of pilots and cabin crew?', ['bar','bar']),
('How has monthly cargo revenue performed throughout 2026, and which month generated the highest revenue?', ['line']),
('Identify the top 10 domestic routes by total passenger revenue in September 2026.', ['bar'])]
for q,charts in questions:
    b=c.validate_bundle(local_bundle(q,s),s)
    assert len(b['analyses'])==len(charts)
    for a in b['analyses']:
        sql,params,*_=e.compile_plan(a['plan'],s)
        if a['plan'].get('month_group'):
            assert 'strftime' in sql and len(params)==2
        if 'September 2025' in q: assert params==['2025-09-01','2026-10-01']
        if 'domestic routes' in q: assert params==['2026-09-01','2026-10-01','Domestic']
        if 'percentage of total flights' in q: assert "'false'" in sql
assert local_bundle('Which crew bases have the highest number of pilots and cabin crew in Delhi?',s) is None
assert local_bundle('What about August?',s) is None
# Bound alternatives remain parameterized and OR-scoped.
p={'table':'FACT_CATERING','groups':['FACT_CATERING.CATERER_NAME'],'aggregation':'count','filters':[{'column':'FACT_CATERING.CATERER_NAME','op':'contains_any','value':['TAJ SATS','CAFS','Oberoi','Ambassador']}]}
sql,params,*_=e.compile_plan(p,s); assert ' OR ' in sql and params==['TAJ SATS','CAFS','Oberoi','Ambassador'] and 'CAFS' not in sql
# Verify end-to-end orchestration and Plotly chart construction with explicit mock results.
def fake_run(p):
    g=p['groups'][0]; labels=['2026-02','2026-01'] if p.get('month_group') else ['Group A','Group B']
    return {'groups':[g],'rows':[{g:labels[0],'Value':30,'Records':30},{g:labels[1],'Value':70,'Records':70}], 'metric':p.get('metric') or 'Rows','aggregation':p['aggregation'],'truncated':False,'summary':'test fixture'}
old=(e.status,e.run_plan,c.provider_plan)
try:
    e.status=lambda:s; e.run_plan=fake_run
    def no_provider(*args,**kwargs): raise AssertionError('Recognized local question unexpectedly sent to Gemini')
    c.provider_plan=no_provider
    for q,charts in questions:
        a=c.answer(q,[]); assert [x['result']['chart'] for x in a['analyses']]==charts
        for x in a['analyses']:
            fig=chart_figure(x['result'],c.pretty); assert fig.data
            if x['result']['chart']=='line': assert x['result']['rows'][0][x['result']['groups'][0]]=='2026-01'
        if charts==['pie']: assert '30.00%' in a['analyses'][0]['text'] and '70.00%' in a['analyses'][0]['text']
finally: e.status,e.run_plan,c.provider_plan=old
print('[OK] Five local question families, seven analysis plans, date bounds, OR filters and actual Plotly figure construction (mock records).')
print('[NOTE] Live DuckDB queries and Gemini requests were not run by this offline test.')
