import plotly.express as px
import streamlit as st

import theme as th
import ui

ui.page_header('Fiscalização × acidentes', 'Multas e mortes por trecho de 10 km, e multas por grupo de infração.')
fonte, f = ui.sidebar('causa')

ui.section('Fiscalização e mortes', 'Em construção: novos gráficos entram aqui.')
a, b = st.columns(2)
with a:
    with ui.card('Mortes por quartil de fiscalização', 'média por trecho de 10 km e ano'):
        df, t = ui.consulta(fonte, 'trechos_fiscalizacao', f)
        if df.empty:
            st.info('Sem dados para os filtros')
        else:
            df['quartil'] = df.quartil.map(lambda q: f'Q{int(q)}' + (' (menos multados)' if q == 1 else ' (mais multados)' if q == 4 else ''))
            fig = px.bar(df, x='quartil', y='mortos_medios', labels={'quartil': '', 'mortos_medios': 'Mortos por trecho-ano'}, color_discrete_sequence=[th.MORTOS])
            fig.update_traces(marker_cornerradius=6)
            fig.update_xaxes(ticklabelstandoff=10)
            ui.grafico(fig, 320)
            ui.rodape(fonte, t, 'trechos divididos em quartis pelo total de multas; só anos com multas')
with b:
    with ui.card('Multas por grupo de infração', 'por ano'):
        op = ui.opcoes(fonte)
        grupo = st.selectbox('Grupo de infração', [ui.TODAS] + op['infracoes'], key='grupo_multas', label_visibility='collapsed')
        fm = f.__class__(f.ano_ini, f.ano_fim, f.ufs, None if grupo == ui.TODAS else grupo)
        df, t = ui.consulta(fonte, 'multas_por_grupo', fm)
        if df.empty:
            st.info('Sem dados para os filtros')
        else:
            fig = px.bar(df, x='ano', y='multas', color='infracao_grupo', labels={'ano': '', 'multas': 'Multas', 'infracao_grupo': 'Grupo'},
                         color_discrete_sequence=th.CORES)
            ui.grafico(fig, 320)
            ui.rodape(fonte, t)
