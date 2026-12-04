import json
import re

import plotly.express as px
import streamlit as st

import theme as th
import ui

ui.page_header('Onde', 'Mortes por 100 mil habitantes nas UFs e nos municípios do Paraná.')
fonte, f = ui.sidebar('causa')

GEO = ui.ROOT / 'data' / 'bronze' / 'ibge' / 'geo'
# estilo MapLibre só com fundo escuro (sem tiles externos, funciona offline)
FUNDO = {'version': 8, 'sources': {}, 'layers': [{'id': 'fundo', 'type': 'background', 'paint': {'background-color': th.CARD}}]}
# código IBGE de cada UF (o geojson identifica as UFs pelo código)
COD_UF = {'RO': '11', 'AC': '12', 'AM': '13', 'RR': '14', 'PA': '15', 'AP': '16', 'TO': '17', 'MA': '21', 'PI': '22', 'CE': '23',
          'RN': '24', 'PB': '25', 'PE': '26', 'AL': '27', 'SE': '28', 'BA': '29', 'MG': '31', 'ES': '32', 'RJ': '33', 'SP': '35',
          'PR': '41', 'SC': '42', 'RS': '43', 'MS': '50', 'MT': '51', 'GO': '52', 'DF': '53'}


@st.cache_data
def geojson(nome):
    return json.loads((GEO / nome).read_text(encoding='utf-8'))


def mapa(df, col, geo, rotulo, hover, centro, zoom):
    # mapa sobre fundo escuro (sem tiles externos); o choropleth do d3 inverte polígonos cujo sentido de enrolamento difere do GeoJSON
    fig = px.choropleth_map(df, geojson=geo, locations='cod', featureidkey='properties.codarea', color=col, hover_name=hover,
                            color_continuous_scale=th.SEQUENCIAL, labels={col: rotulo}, map_style=FUNDO, center=centro, zoom=zoom, opacity=0.95)
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0))
    fig.update_traces(marker_line_color=th.BG, marker_line_width=0.5)
    return fig


ui.section('Mapa por UF e por município', 'Em construção: novos mapas e rankings entram aqui.')
with ui.card():
    escolha = ui.seletor(['Mapa por UF', 'Paraná por município'], 'onde_mapa')
    if escolha == 'Mapa por UF':
        df, t = ui.consulta(fonte, 'taxa_por_uf', f)
        if df.empty:
            st.info('Sem dados para os filtros')
        else:
            df['cod'] = df.uf.map(COD_UF)
            ui.grafico(mapa(df, 'taxa_mortos_100k', geojson('uf.geojson'), 'Mortos por 100 mil', 'uf', {'lat': -14.5, 'lon': -52}, 2.9), 560)
            ui.rodape(fonte, t, 'mortos por 100 mil hab., média anual no período')
    else:
        df, t = ui.consulta(fonte, 'municipios_pr', f)
        if df.empty:
            st.info('Sem dados para os filtros')
        else:
            df['municipio'] = df.municipio.map(lambda m: re.sub(r' - [A-Z]{2}$', '', m))
            df = df.rename(columns={'codigo_ibge': 'cod'})
            ui.grafico(mapa(df, 'taxa_mortos_100k', geojson('municipios_pr.geojson'), 'Mortos por 100 mil', 'municipio', {'lat': -24.6, 'lon': -51.5}, 5.6), 560)
            ui.rodape(fonte, t, 'municípios com 10 mil habitantes ou mais; o filtro de UF não se aplica (sempre Paraná)')
