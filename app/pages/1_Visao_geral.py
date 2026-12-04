import pandas as pd
import plotly.express as px
import streamlit as st

import ui

st.set_page_config(page_title='Visão geral', layout='wide')
st.title('Visão geral')
fonte, f = ui.sidebar('causa')

kp, t1 = ui.consulta(fonte, 'kpis', f)
if not kp['acidentes'] and not kp['infracoes']:
    st.info('Sem dados para os filtros')
    st.stop()
c = st.columns(5)
c[0].metric('Acidentes', f"{kp['acidentes']:,}".replace(',', '.'))
c[1].metric('Mortos', f"{kp['mortos']:,}".replace(',', '.'))
c[2].metric('Feridos', f"{kp['feridos']:,}".replace(',', '.'))
c[3].metric('Multas', f"{kp['infracoes']:,}".replace(',', '.'))
c[4].metric('Mortos por 100 mil hab.', '-' if kp['taxa_mortos_100k'] is None else f"{kp['taxa_mortos_100k']:.2f}".replace('.', ','),
            help='Mortos / população anual somada no período x 100 mil (média anual)')
ui.rodape(fonte, t1)
if f.categoria:
    st.caption(f'Acidentes, mortos e feridos filtrados pela causa "{f.categoria}"; multas e população não dependem da causa.')

serie, t2 = ui.consulta(fonte, 'serie_mensal', f)
if serie.empty:
    st.info('Sem dados para os filtros')
else:
    st.subheader('Série mensal')
    a, b = st.columns(2)
    a.plotly_chart(px.line(serie, x='ano_mes', y='mortos', labels={'ano_mes': 'Mês', 'mortos': 'Mortos'}, title='Mortos por mês'),
                   width='stretch')
    b.plotly_chart(px.line(serie[serie.infracoes > 0], x='ano_mes', y='infracoes', labels={'ano_mes': 'Mês', 'infracoes': 'Multas'},
                           title='Multas por mês (somente meses com multas registradas)'), width='stretch')
    ui.rodape(fonte, t2)
