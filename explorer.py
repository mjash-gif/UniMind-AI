"""Explore recorded SQL results without executing additional queries."""
from collections.abc import Mapping
import pandas as pd
import plotly.express as px
import streamlit as st
from components import page_header
from workspace import TURNS_KEY, result_frame
from activity import duration_text


def reported_queries(result):
    raw = result.get('queries')
    queries = [q for q in raw if isinstance(q, Mapping)] if isinstance(raw, (list, tuple)) else []
    # The top-level result may be a distinct final aggregate.
    if result.get('sql') or result.get('columns'):
        if not any(all(q.get(k) == result.get(k) for k in ('sql', 'columns', 'rows')) for q in queries):
            queries.append(result)
    return queries


def chart_columns(df):
    numeric = [c for c in df if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c]) and not c.lower().endswith('_id') and c.lower() != 'id']
    categories = [c for c in df if c not in numeric and not c.lower().endswith('_id') and c.lower() not in ('id', 'email', 'full_name', 'student_name') and df[c].nunique(dropna=True) <= 30]
    return numeric, categories


def csv_bytes(df):
    # Prevent spreadsheet formula interpretation of untrusted text cells.
    def safe(v):
        return "'" + v if isinstance(v, str) and v.lstrip().startswith(('=', '+', '-', '@')) else v
    clean = df.map(safe)
    clean.columns = [safe(c) for c in clean.columns]
    return clean.to_csv(index=False).encode('utf-8-sig')


def render_explorer():
    page_header('Query Explorer', 'Inspect SQL and explore the records returned by the agent.', eyebrow='UNIMIND / EXPLORER')
    turns = st.session_state.get(TURNS_KEY, [])
    if not turns:
        st.info('No requests yet. Submit a question in AI Workspace first.')
        return
    idx = st.selectbox('Select a request', list(range(len(turns)-1, -1, -1)), format_func=lambda i: f'#{i+1} · {turns[i]["question"][:100]}', key='explorer_request')
    result = turns[idx]['result']
    st.text(turns[idx]['question'])
    if not result.get('success'):
        st.warning(result.get('ui_error', 'The request did not complete.'))
    queries = reported_queries(result)
    if not queries:
        st.info('No SQL or query results were reported for this request.')
        return
    j = st.selectbox('Select a reported query/result', list(range(len(queries))), format_func=lambda i: f'Result {i+1}', key=f'explorer_query_{idx}')
    q = queries[j]
    key = f'{idx}_{j}'
    with st.container(border=True):
        st.subheader('SQL inspection')
        if isinstance(q.get('sql'), str) and q['sql'].strip():
            st.code(q['sql'], language='sql')
        else:
            st.caption('No SQL text reported.')
        st.caption('Backend-reported duration: ' + duration_text(q.get('execution_time_ms')))
        if q.get('success') is False or q.get('status') == 'failed' or q.get('error'):
            st.warning('The backend reported an error for this operation.')
        try:
            df = result_frame(q)
        except ValueError:
            st.warning('Result format does not match the agreed columns/rows contract.')
            return
    if df is None:
        st.info('No structured rows were reported.')
        return
    with st.container(border=True):
        st.subheader('Returned records')
        a,b = st.columns(2)
        a.metric('Returned rows', len(df))
        b.metric('Columns', len(df.columns))
        if q.get('truncated') is True:
            st.warning('The backend limited these results; they may not represent the full population.')
        st.dataframe(df, hide_index=True, width='stretch')
        if df.empty:
            st.info('No rows to visualise.')
            return
        st.download_button('Download returned rows (CSV)', csv_bytes(df), file_name=f'query_{idx+1}_{j+1}.csv', mime='text/csv', key=f'csv_{key}')
    numeric, categories = chart_columns(df)
    with st.container(border=True):
        st.subheader('Visual exploration')
        if not numeric:
            st.info('No suitable numeric columns for a chart. Use the results table.')
            return
        options = []
        if categories: options.append('Bar')
        if len(numeric) >= 2: options.append('Scatter')
        options.append('Histogram')
        kind = st.selectbox('Chart type', options, key=f'chart_{key}')
        if kind == 'Bar':
            x = st.selectbox('Category', categories, key=f'cat_{key}')
            y = st.selectbox('Measure', numeric, key=f'bar_y_{key}')
            fig = px.bar(df, x=x, y=y, barmode='group')
            st.caption('One bar per returned record; no additional aggregation is applied.')
        elif kind == 'Scatter':
            x = st.selectbox('X axis', numeric, key=f'scatter_x_{key}')
            y = st.selectbox('Y axis', [c for c in numeric if c != x], key=f'scatter_y_{key}')
            fig = px.scatter(df, x=x, y=y)
        else:
            x = st.selectbox('Measure', numeric, key=f'hist_x_{key}')
            fig = px.histogram(df, x=x)
        fig.update_layout(margin=dict(l=20,r=20,t=20,b=20), showlegend=False)
        st.plotly_chart(fig, width='stretch')
        st.caption('Charts use returned rows only; they do not run new SQL.')
