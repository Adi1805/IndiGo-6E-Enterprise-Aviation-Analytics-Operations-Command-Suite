"""6E Copilot, 15-table local Power BI export edition."""
import os, time, html, json
import streamlit as st
import copilot15_engine as engine
import copilot15_conversation as conversation
from copilot15_indian_format import format_value, chart_figure, table_rows
BOOT_START=time.perf_counter()
st.set_page_config(page_title="6E AI Copilot — IndiGo",page_icon="✈️",layout="wide",initial_sidebar_state="collapsed")
def render_html(markup):
    if hasattr(st,'html'): st.html(markup)
    else: st.markdown(markup,unsafe_allow_html=True)

BRAND_CSS = r"""
<style>


    /* ============ GLOBAL ============ */

    /* Use local Segoe UI fallback instead of a network-blocking Google Fonts request. */



    .stApp {

        background: #F0F4FA;

        font-family: 'Inter', 'Segoe UI', sans-serif;

    }



    /* Hide default Streamlit header & footer */

    #MainMenu {visibility: hidden;}

    footer {visibility: hidden;}

    header {visibility: hidden;}



    /* ============ SIDEBAR ============ */

    section[data-testid="stSidebar"] {

        background: linear-gradient(180deg, #001F5B 0%, #001240 100%);

        border-right: 1px solid #0073E6;

    }

    section[data-testid="stSidebar"] .stMarkdown p,

    section[data-testid="stSidebar"] .stMarkdown li,

    section[data-testid="stSidebar"] .stMarkdown h1,

    section[data-testid="stSidebar"] .stMarkdown h2,

    section[data-testid="stSidebar"] .stMarkdown h3 {

        color: #FFFFFF !important;

    }

    section[data-testid="stSidebar"] hr {

        border-color: rgba(255,255,255,0.15);

    }



    /* ============ MAIN HEADER BANNER ============ */

    .indigo-hero {

        background: linear-gradient(135deg, #001F5B 0%, #003399 50%, #0073E6 100%);

        border-radius: 16px;

        padding: 20px 30px;

        margin-bottom: 12px;

        position: relative;

        overflow: hidden;

        box-shadow: 0 8px 32px rgba(0, 31, 91, 0.3);

    }

    .indigo-hero::before {

        content: '';

        position: absolute;

        top: -50%;

        right: -20%;

        width: 400px;

        height: 400px;

        border-radius: 50%;

        background: rgba(0, 115, 230, 0.15);

    }

    .indigo-hero::after {

        content: '✈';

        position: absolute;

        top: 15px;

        right: 30px;

        font-size: 72px;

        opacity: 0.08;

    }

    .indigo-hero h1 {

        color: #FFFFFF;

        font-size: 32px;

        font-weight: 800;

        margin: 0 0 4px 0;

        letter-spacing: -0.5px;

        position: relative;

        z-index: 1;

    }

    .indigo-hero h1 span {

        background: linear-gradient(90deg, #60A5FA, #93C5FD);

        -webkit-background-clip: text;

        -webkit-text-fill-color: transparent;

    }

    @keyframes pulse {

        0%, 100% { opacity: 1; }

        50% { opacity: 0.4; }

    }



    /* ============ CHAT CONTAINER ============ */

    .chat-container {

        background: #FFFFFF;

        border-radius: 16px;

        border: 1px solid #E2E8F0;

        padding: 0;

        box-shadow: 0 2px 8px rgba(0,0,0,0.06);

        overflow: hidden;

    }

    .chat-header {

        background: #FAFBFC;

        border-bottom: 1px solid #E2E8F0;

        padding: 14px 24px;

        display: flex;

        align-items: center;

        gap: 12px;

    }

    .chat-header .chat-status {

        width: 10px;

        height: 10px;

        background: #34D399;

        border-radius: 50%;

        animation: pulse 2s infinite;

    }

    .chat-header .chat-title {

        font-size: 14px;

        font-weight: 600;

        color: #1E293B;

        margin: 0;

    }

    .chat-header .chat-subtitle {

        font-size: 11px;

        color: #94A3B8;

        margin: 0;

    }

    .chat-body {

        padding: 20px 24px;

        min-height: 200px;

    }



    /* ============ CHAT MESSAGES ============ */

    .msg-row {

        display: flex;

        gap: 12px;

        margin-bottom: 20px;

        animation: fadeIn 0.3s ease-in;

    }

    @keyframes fadeIn {

        from { opacity: 0; transform: translateY(8px); }

        to { opacity: 1; transform: translateY(0); }

    }

    .msg-row.user {

        flex-direction: row-reverse;

    }

    .msg-avatar {

        width: 36px;

        height: 36px;

        border-radius: 10px;

        display: flex;

        align-items: center;

        justify-content: center;

        font-size: 16px;

        flex-shrink: 0;

    }

    .msg-avatar.bot {

        background: linear-gradient(135deg, #001F5B, #0073E6);

        color: white;

    }

    .msg-avatar.user {

        background: #E0F2FE;

        color: #0073E6;

    }

    .msg-bubble {

        max-width: 80%;

        padding: 14px 18px;

        border-radius: 14px;

        font-size: 14px;

        line-height: 1.6;

        color: #1E293B;

    }

    .msg-bubble.bot {

        background: #F8FAFC;

        border: 1px solid #E2E8F0;

        border-top-left-radius: 4px;

    }

    .msg-bubble.user {

        background: linear-gradient(135deg, #001F5B, #0052CC);

        color: #FFFFFF;

        border-top-right-radius: 4px;

    }

    .msg-time {

        font-size: 10px;

        color: #94A3B8;

        margin-top: 4px;

    }



    /* ============ QUICK ACTION CHIPS ============ */

    .chip-container {

        display: flex;

        flex-wrap: wrap;

        gap: 8px;

        margin: 16px 0 20px 0;

    }

    .chip {

        display: inline-flex;

        align-items: center;

        gap: 6px;

        background: #FFFFFF;

        border: 1px solid #CBD5E1;

        border-radius: 20px;

        padding: 7px 16px;

        font-size: 12px;

        font-weight: 500;

        color: #334155;

        cursor: pointer;

        transition: all 0.2s;

        text-decoration: none;

    }

    .chip:hover {

        background: #001F5B;

        color: #FFFFFF;

        border-color: #001F5B;

        transform: translateY(-1px);

        box-shadow: 0 2px 8px rgba(0,31,91,0.2);

    }



    /* ============ INPUT STYLING ============ */

    .stChatInput {

        border-top: 1px solid #E2E8F0;

    }

    .stChatInput > div {

        background: #FFFFFF;

        padding: 8px 16px;

    }



    /* ============ PLOTLY CHARTS ============ */

    .stPlotlyChart {

        border-radius: 12px;

        overflow: hidden;

        box-shadow: 0 1px 4px rgba(0,0,0,0.08);

        margin: 12px 0;

    }



    /* ============ SIDEBAR DATASET LIST ============ */

    .dataset-item {

        display: flex;

        align-items: center;

        gap: 8px;

        padding: 6px 0;

        font-size: 12px;

        color: #CBD5E1;

    }

    .dataset-dot {

        width: 6px;

        height: 6px;

        border-radius: 50%;

        background: #34D399;

        flex-shrink: 0;

    }

    .dataset-dot.inactive {

        background: #475569;

    }

    .dataset-name {

        flex: 1;

        font-weight: 500;

    }

    .dataset-count {

        font-size: 10px;

        color: #64748B;

        background: rgba(255,255,255,0.08);

        padding: 2px 8px;

        border-radius: 10px;

    }



    /* ============ TYPING INDICATOR ============ */

    .typing-indicator {

        display: flex;

        gap: 4px;

        padding: 10px 0;

    }

    .typing-dot {

        width: 8px;

        height: 8px;

        background: #0073E6;

        border-radius: 50%;

        animation: typing 1.4s infinite ease-in-out;

    }

    .typing-dot:nth-child(2) { animation-delay: 0.2s; }

    .typing-dot:nth-child(3) { animation-delay: 0.4s; }

    @keyframes typing {

        0%, 60%, 100% { transform: translateY(0); opacity: 0.4; }

        30% { transform: translateY(-8px); opacity: 1; }

    }



    /* ============ WELCOME SUGGESTIONS ============ */

    .suggestion-grid {

        display: grid;

        grid-template-columns: 1fr 1fr;

        gap: 10px;

        margin-top: 16px;

    }

    .suggestion-card {

        background: #FFFFFF;

        border: 1px solid #E2E8F0;

        border-radius: 12px;

        padding: 14px 16px;

        cursor: pointer;

        transition: all 0.2s;

    }

    .suggestion-card:hover {

        border-color: #0073E6;

        box-shadow: 0 2px 8px rgba(0,115,230,0.12);

        transform: translateY(-1px);

    }

    .suggestion-card .sg-icon {

        font-size: 20px;

        margin-bottom: 6px;

    }

    .suggestion-card .sg-title {

        font-size: 13px;

        font-weight: 600;

        color: #1E293B;

        margin: 0;

    }

    .suggestion-card .sg-desc {

        font-size: 11px;

        color: #64748B;

        margin: 4px 0 0 0;

    }

    /* ============ SUGGESTION BUTTONS & CHAT ============ */

    div[data-testid="stButton"] > button {

        background: #FFFFFF !important;

        border: 1px solid #E2E8F0 !important;

        border-radius: 12px !important;

        padding: 14px 18px !important;

        text-align: left !important;

        color: #1E293B !important;

        font-size: 13px !important;

        font-weight: 500 !important;

        transition: all 0.2s ease-in-out !important;

        box-shadow: 0 1px 3px rgba(0,0,0,0.03) !important;

        height: auto !important;

        white-space: pre-wrap !important;

        width: 100% !important;

        line-height: 1.4 !important;

    }

    div[data-testid="stButton"] > button:hover {

        border-color: #0073E6 !important;

        color: #0073E6 !important;

        box-shadow: 0 4px 12px rgba(0, 115, 230, 0.12) !important;

        transform: translateY(-2px) !important;

    }

    [data-testid="stChatMessage"] {

        background: #FFFFFF !important;

        border: 1px solid #E2E8F0 !important;

        border-radius: 14px !important;

        margin-bottom: 4px !important;

        box-shadow: 0 1px 3px rgba(0,0,0,0.02) !important;

        padding: 14px 18px !important;

    }


</style>
"""

render_html(BRAND_CSS)

# CrewSafe embedded presentation
render_html(r"""
<style>
section[data-testid="stSidebar"] {
    display: none !important;
}
[data-testid="collapsedControl"],
[data-testid="stSidebarCollapsedControl"] {
    display: none !important;
}
[data-testid="stAppViewContainer"] {
    background: #f4f7fc;
}
.block-container {
    max-width: 100% !important;
    padding: .4rem .75rem 1rem !important;
}
</style>
""")



# Retain live readiness checks for the chat without rendering dataset KPIs.
s=engine.status()
ready=sum(e['ready'] for e in s.values())
if ready<15:
    st.warning('Some exports have not been indexed or have changed. Stop the Copilot and run `python copilot15_engine.py --build` in the agents folder. Missing or stale tables are excluded from analysis.')

if 'copilot_nlp_messages' not in st.session_state: st.session_state.copilot_nlp_messages=[]
if 'copilot_nlp_context' not in st.session_state: st.session_state.copilot_nlp_context=[]
messages=st.session_state.copilot_nlp_messages
context=st.session_state.copilot_nlp_context
key_ready=bool(os.getenv('GEMINI_API_KEY'))
# Show a configuration warning only if the API key is missing.
# Gemini still receives the question, allowed schema and recent query plans;
# local data and calculated results remain on this computer.
if not key_ready:
    st.warning('Set GEMINI_API_KEY in PowerShell and restart this app to enable natural-language chat. The 15 local datasets remain connected.')
if st.button('Clear conversation',key='clear_nlp'):
    messages.clear(); context.clear(); st.rerun()


def show_analysis(response,key):
    if response.get('text'): st.text(response['text'])
    for i,a in enumerate(response['analyses']):
        result=a['result']; data=result['rows']; groups=result['groups']; kind=result['chart']
        if len(response['analyses'])>1: st.text(a['label'])
        st.text(a['text'])
        if not data: continue
        if groups and kind in ('bar','line','pie'):
            fig=chart_figure(result,conversation.pretty)
            st.plotly_chart(fig,use_container_width=True,key=f'{key}_{i}')
        if groups and kind!='none':
            if kind=='table':
                st.dataframe(table_rows(result,conversation.pretty),use_container_width=True,hide_index=True)
            with st.expander('View exact data (Indian number grouping)'):
                st.dataframe(table_rows(result,conversation.pretty,exact=True),use_container_width=True,hide_index=True)
        with st.expander('Source and calculation details'):
            st.text(result['summary'].split(' · Result: ')[0] if not groups else result['summary']); st.json(a['plan'])
            if not groups and data:
                st.caption('Exact value: '+format_value(data[0].get('Value'),result['metric'],result['aggregation'],compact=False))
            st.caption('Calculated from the local historical project exports; some records may be synthetic or modeled. These are not live airline figures.')

if not messages:
    with st.chat_message('assistant',avatar='✈️'):
        st.markdown('**Welcome aboard!** Ask me a question in your own words. I will choose the relevant datasets, calculate the answer, and display a suitable chart when useful. You can also ask follow-up questions.')
        st.caption('For example: How much cargo revenue did we generate? Which five routes earned the most? Compare domestic and international flights. What about September 2026?')

for i,m in enumerate(messages):
    with st.chat_message(m['role'],avatar='👤' if m['role']=='user' else '✈️'):
        if m.get('response'): show_analysis(m['response'],f'history_nlp_{i}')
        else: st.text(m.get('text',''))

# Inline composer follows the welcome card or latest answer.
with st.container():
    question=st.chat_input('Ask anything about your IndiGo datasets...',disabled=not (ready and key_ready),max_chars=2000, key='copilot_inline_input')
if question:
    messages.append({'role':'user','text':question})
    with st.chat_message('user',avatar='👤'): st.text(question)
    with st.chat_message('assistant',avatar='✈️'):
        start=time.perf_counter()
        try:
            with st.spinner('Understanding your question and analyzing local data...'):
                response=conversation.answer(question,context)
            show_analysis(response,'new_nlp_'+str(len(messages)))
            st.caption(f'{time.perf_counter()-start:.1f}s · Local calculations')
            messages.append({'role':'assistant','response':response})
            # Retain previous query scope, but do not transmit returned data or result numbers.
            context.append({'question':question,'plan':response['bundle'],'clarification_or_limitation':response['text'] if response['bundle'] is None else None})
        except Exception as exc:
            error='Analysis could not be completed: '+str(exc)[:700]
            secret=os.getenv('GEMINI_API_KEY')
            if secret: error=error.replace(secret,'[redacted]')
            st.error(error); messages.append({'role':'assistant','text':error})
    st.session_state.copilot_nlp_messages=messages[-24:]
    st.session_state.copilot_nlp_context=context[-4:]
    # Re-render history above the inline composer, including the new answer.
    st.rerun()
