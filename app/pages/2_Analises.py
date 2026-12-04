import json
import re

import plotly.express as px
import streamlit as st

import ui

st.set_page_config(page_title='Análises', layout='wide')
st.title('Análises')
fonte, f = ui.sidebar('causa')

GEO = ui.ROOT / 'data' / 'bronze' / 'ibge' / 'geo'
# código IBGE de cada UF (o geojson identifica as UFs pelo código)
COD_UF = {'RO': '11', 'AC': '12', 'AM': '13', 'RR': '14', 'PA': '15', 'AP': '16', 'TO': '17', 'MA': '21', 'PI': '22', 'CE': '23',
          'RN': '24', 'PB': '25', 'PE': '26', 'AL': '27', 'SE': '28', 'BA': '29', 'MG': '31', 'ES': '32', 'RJ': '33', 'SP': '35',
          'PR': '41', 'SC': '42', 'RS': '43', 'MS': '50', 'MT': '51', 'GO': '52', 'DF': '53'}


@st.cache_data
def geojson(nome):
    return json.loads((GEO / nome).read_text(encoding='utf-8'))


def mapa(df, col, geo, titulo, rotulo, hover, centro, zoom):
    # mapa sobre fundo em branco (sem tiles externos); o choropleth do d3 inverte polígonos cujo sentido de enrolamento difere do GeoJSON
    fig = px.choropleth_map(df, geojson=geo, locations='cod', featureidkey='properties.codarea', color=col, hover_name=hover,
                            color_continuous_scale='YlOrRd', labels={col: rotulo}, title=titulo, map_style='white-bg',
                            center=centro, zoom=zoom, opacity=0.9)
    fig.update_layout(margin=dict(l=0, r=0, t=40, b=0), height=560)
    return fig


tab1, tab2, tab3, tab4 = st.tabs(['Mapa por UF', 'Paraná por município', 'Fiscalização x mortes', 'Multas por grupo'])

with tab1:
    df, t = ui.consulta(fonte, 'taxa_por_uf', f)
    if df.empty:
        st.info('Sem dados para os filtros')
    else:
        df['cod'] = df.uf.map(COD_UF)
        st.plotly_chart(mapa(df, 'taxa_mortos_100k', geojson('uf.geojson'), 'Mortos por 100 mil habitantes (média anual no período)',
                             'Mortos por 100 mil', 'uf', {'lat': -14.5, 'lon': -52}, 2.9), width='stretch')
        ui.rodape(fonte, t)

with tab2:
    df, t = ui.consulta(fonte, 'municipios_pr', f)
    if df.empty:
        st.info('Sem dados para os filtros')
    else:
        df['municipio'] = df.municipio.map(lambda m: re.sub(r' - [A-Z]{2}$', '', m))
        df = df.rename(columns={'codigo_ibge': 'cod'})
        st.plotly_chart(mapa(df, 'taxa_mortos_100k', geojson('municipios_pr.geojson'),
                             'Paraná: mortos por 100 mil habitantes (municípios com 10 mil habitantes ou mais)', 'Mortos por 100 mil', 'municipio', {'lat': -24.6, 'lon': -51.5}, 5.6),
                        width='stretch')
        st.caption('O filtro de UF não se aplica a este mapa (sempre Paraná); vale o período.')
        ui.rodape(fonte, t)

with tab3:
    df, t = ui.consulta(fonte, 'trechos_fiscalizacao', f)
    if df.empty:
        st.info('Sem dados para os filtros')
    else:
        df['quartil'] = df.quartil.map(lambda q: f'Q{int(q)}' + (' (menos multados)' if q == 1 else ' (mais multados)' if q == 4 else ''))
        st.plotly_chart(px.bar(df, x='quartil', y='mortos_medios', labels={'quartil': 'Quartil de multas do trecho', 'mortos_medios': 'Mortos por trecho-ano'},
                               title='Mortes médias por trecho de 10 km e ano, por quartil de fiscalização'), width='stretch')
        st.caption('Trechos de 10 km divididos em quartis pelo total de multas; só anos com multas registradas.')
        ui.rodape(fonte, t)

with tab4:
    op = ui.opcoes(fonte)
    grupo = st.selectbox('Grupo de infração', [ui.TODAS] + op['infracoes'], key='grupo_multas')
    fm = f.__class__(f.ano_ini, f.ano_fim, f.ufs, None if grupo == ui.TODAS else grupo)
    df, t = ui.consulta(fonte, 'multas_por_grupo', fm)
    if df.empty:
        st.info('Sem dados para os filtros')
    else:
        st.plotly_chart(px.bar(df, x='ano', y='multas', color='infracao_grupo', labels={'ano': 'Ano', 'multas': 'Multas', 'infracao_grupo': 'Grupo'},
                               title='Multas por grupo de infração e ano'), width='stretch')
        ui.rodape(fonte, t)
