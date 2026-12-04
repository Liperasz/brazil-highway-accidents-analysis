import json
from urllib.parse import quote

import numpy as np
import plotly.graph_objects as go
import pydeck as pdk
import streamlit as st

import theme as th
import ui

ui.page_header('Onde', 'Distribuição espacial de mortes e multas, ranking das UFs, municípios e trechos críticos das rodovias.')
fonte, f = ui.sidebar('causa')

GEO = ui.ROOT / 'data' / 'bronze' / 'ibge' / 'geo'
# estilo MapLibre só com fundo escuro (sem tiles externos, funciona offline)
FUNDO = {'version': 8, 'sources': {}, 'layers': [{'id': 'fundo', 'type': 'background', 'paint': {'background-color': th.CARD}}]}
# o mesmo fundo como data URI: o pydeck_chart sempre desenha tiles do CARTO, a não ser que o estilo seja outro
FUNDO_URI = 'data:application/json,' + quote(json.dumps(FUNDO))
# código IBGE de cada UF (o geojson identifica as UFs pelo código)
COD_UF = {'RO': '11', 'AC': '12', 'AM': '13', 'RR': '14', 'PA': '15', 'AP': '16', 'TO': '17', 'MA': '21', 'PI': '22', 'CE': '23',
          'RN': '24', 'PB': '25', 'PE': '26', 'AL': '27', 'SE': '28', 'BA': '29', 'MG': '31', 'ES': '32', 'RJ': '33', 'SP': '35',
          'PR': '41', 'SC': '42', 'RS': '43', 'MS': '50', 'MT': '51', 'GO': '52', 'DF': '53'}
METRICAS = {  # rótulo -> (coluna, unidade no hover, escala, formatador)
    'Taxa de mortes': ('taxa_mortos_100k', 'mortos por 100 mil hab.', th.SEQUENCIAL, lambda v: th.fmt_dec(v, 1)),
    'Multas por hab.': ('multas_por_hab', 'multas por habitante', th.SEQUENCIAL_AZUL, lambda v: th.fmt_dec(v, 2)),
    'Mortos': ('mortos', 'mortos', th.SEQUENCIAL, lambda v: th.fmt_int(v)),
}


@st.cache_data
def geojson(nome):
    return json.loads((GEO / nome).read_text(encoding='utf-8'))


def enquadrar(lats, lons, largura=1000, altura=520):
    """Centro e zoom (Web Mercator, 512 px por nível) para caber os pontos na área do mapa, com folga."""
    lat0, lat1, lon0, lon1 = min(lats), max(lats), min(lons), max(lons)
    span_lon = max(lon1 - lon0, 0.5) * 1.12
    y = lambda la: np.log(np.tan(np.pi / 4 + np.radians(la) / 2))
    span_lat = max(np.degrees(y(lat1) - y(lat0)), 0.5) * 1.12
    zoom = min(np.log2(360 * largura / (512 * span_lon)), np.log2(360 * altura / (512 * span_lat)))
    return dict(lat=(lat0 + lat1) / 2, lon=(lon0 + lon1) / 2), float(np.clip(zoom, 2.5, 8))


def pontos(geo, cods):
    """Todos os vértices (lon, lat) das UFs com os códigos pedidos."""
    def achatar(c):
        return [c] if isinstance(c[0], (int, float)) else [p for x in c for p in achatar(x)]
    return [p for ft in geo['features'] if ft['properties']['codarea'] in cods for p in achatar(ft['geometry']['coordinates'])]


def escala(cores):
    return [[i / (len(cores) - 1), c] for i, c in enumerate(cores)]


def mapa_uf(df, col, unidade, cores, centro, zoom):
    """Coropleto das UFs sem tiles (fundo escuro); o Paraná ganha contorno aqua."""
    geo = geojson('uf.geojson')
    fig = go.Figure(go.Choroplethmap(geojson=geo, locations=df.cod, z=df[col], featureidkey='properties.codarea', colorscale=escala(cores), text=df.uf,
                                     marker=dict(line=dict(color=th.BG, width=0.6)), hovertemplate='%{text}: %{z:,.2f} ' + unidade + '<extra></extra>',
                                     colorbar=dict(thickness=10, len=0.6, outlinewidth=0, x=0.01, xanchor='left', y=0.25, tickfont=dict(size=10, color=th.TEXTO_2, family=th.MONO))))
    fig.add_trace(go.Choroplethmap(geojson=geo, locations=['41'], z=[0], featureidkey='properties.codarea', colorscale=[[0, 'rgba(0,0,0,0)'], [1, 'rgba(0,0,0,0)']],
                                   showscale=False, marker=dict(line=dict(color=th.PARANA, width=2.5)), hoverinfo='skip'))
    fig.update_layout(map=dict(style=FUNDO, center=centro, zoom=zoom), margin=dict(l=0, r=0, t=0, b=0))
    return fig


# ---------------------------------------------------------------- mapa por UF + ranking
uf, t_uf = ui.consulta(fonte, 'taxa_por_uf', f)
if uf.empty:
    st.info('Sem dados para os filtros')
    st.stop()
uf['cod'] = uf.uf.map(COD_UF)
rank_ins = uf[uf.taxa_mortos_100k > 0].sort_values('taxa_mortos_100k', ascending=False)
ui.section('Mapa por UF', f'Maior taxa: {rank_ins.uf.iloc[0]} ({th.fmt_dec(rank_ins.taxa_mortos_100k.iloc[0], 1)} mortes por 100 mil).' if len(rank_ins) else None)
c1, c2 = st.columns([9, 3])
with c1:
    with ui.card('Distribuição por UF'):
        a, b = st.columns([1, 1])
        with a:
            vista = ui.seletor(['Mapa', 'Ranking ao longo dos anos'], 'onde_vista')
        if vista == 'Mapa':
            with b:
                metrica = ui.seletor(list(METRICAS), 'onde_metrica')
            col, unidade, cores, fmt = METRICAS[metrica]
            pts = pontos(geojson('uf.geojson'), set(uf.cod))
            centro, zoom = enquadrar([p[1] for p in pts], [p[0] for p in pts], 760, 470)
            ui.grafico(mapa_uf(uf, col, unidade, cores, centro, zoom), 520)
            ui.rodape(fonte, t_uf, 'média anual no período; contorno aqua = Paraná')
        else:
            rk, t_rk = ui.consulta(fonte, 'ranking_uf_ano', f)
            if rk.empty:
                st.info('Sem dados para os filtros')
            else:
                ult = rk[rk.ano == rk.ano.max()]
                destaque = set(ult[ult.posicao <= 10].uf) | {'PR'}
                fig = go.Figure()
                for u, g in rk.groupby('uf'):
                    if u in destaque:
                        continue
                    fig.add_scatter(x=g.ano, y=g.posicao, mode='lines', line=dict(color=th.NEUTRO, width=1), hoverinfo='skip', showlegend=False, opacity=.5)
                for u in sorted(destaque, key=lambda x: ult.set_index('uf').posicao.get(x, 99)):
                    g = rk[rk.uf == u]
                    pr = u == 'PR'
                    cor = th.PARANA if pr else th.ÂMBAR
                    fig.add_scatter(x=g.ano, y=g.posicao, mode='lines+markers', line=dict(color=cor, width=3.5 if pr else 1.6), marker=dict(size=7 if pr else 4, color=cor),
                                    opacity=1 if pr else .55, name=u, showlegend=False, customdata=g.taxa_mortos_100k,
                                    hovertemplate=u + ' em %{x}: %{y}º (%{customdata:,.1f} por 100 mil)<extra></extra>')
                    if len(g):
                        fig.add_annotation(x=g.ano.max(), y=g.posicao.iloc[-1], text=u, xanchor='left', xshift=8, showarrow=False,
                                           font=dict(size=11, color=cor, family=th.MONO))
                fig.update_layout(yaxis=dict(autorange='reversed', title='Posição (1 = maior taxa)', dtick=3, range=[rk.posicao.max() + .5, .5]),
                                  xaxis=dict(title=None, dtick=2), margin=dict(r=36, t=8))
                ui.grafico(fig, 520)
                ui.rodape(fonte, t_rk, 'taxa de mortes por 100 mil entre todas as UFs; destaque: PR e as 10 primeiras UFs do último ano')
with c2:
    with ui.card('Top 5 UFs'):
        met = st.session_state.get('onde_metrica') if st.session_state.get('onde_vista') == 'Mapa' else 'Taxa de mortes'
        col, unidade, cores, fmt = METRICAS.get(met, METRICAS['Taxa de mortes'])
        top = uf[uf[col] > 0].sort_values(col, ascending=False).head(5)
        linhas = ''.join(
            f'<div style="display:flex;justify-content:space-between;padding:8px 6px;border-radius:6px;{"background:" + th.BG + ";" if r.uf == "PR" else ""}'
            f'font-family:var(--mono);font-size:14px;color:{th.PARANA if r.uf == "PR" else th.TEXTO}">'
            f'<span><span style="color:{th.TEXTO_3};font-size:11px;margin-right:10px">{i}</span>{r.uf}</span><b>{fmt(getattr(r, col))}</b></div>'
            for i, r in enumerate(top.itertuples(), 1))
        st.html(f'<div style="margin-top:4px">{linhas}</div>')
        ui.rodape(fonte, t_uf, met.lower())

# ---------------------------------------------------------------- municípios em 3D
mun, t_mun = ui.consulta(fonte, 'municipios_mortos', f)
mun = mun.dropna(subset=['lat', 'lon'])
mun = mun[mun.mortos > 0]
ins = None
if not mun.empty:
    m0 = mun.sort_values('mortos', ascending=False).iloc[0]
    ins = f'Mais mortos: {m0.municipio} ({m0.uf}), com {th.fmt_int(m0.mortos)} no período.'
ui.section('Municípios em 3D', ins)
with ui.card('Mortos por município', 'altura = mortos; cor = mortes por 100 mil hab. (âmbar a vermelho)'):
    area = ui.seletor(['Brasil', 'Paraná'], 'onde_area')
    d = mun if area == 'Brasil' else mun[mun.uf == 'PR']
    if d.empty:
        st.info('Sem dados para os filtros')
    else:
        d = d.copy()
        d['taxa'] = np.where(d.populacao > 0, 100000 * d.mortos / d.populacao.where(d.populacao > 0), np.nan)
        lim = float(np.nanpercentile(d.taxa, 95)) if d.taxa.notna().any() else 1.0
        t = (d.taxa.fillna(0).clip(0, lim) / lim).to_numpy()
        a0, a1 = np.array([245, 165, 36]), np.array([229, 72, 77])
        rgb = (a0 + (a1 - a0) * t[:, None]).astype(int)
        d['cor'] = [list(map(int, c)) + [225] for c in rgb]
        d['taxa_txt'] = d.taxa.map(lambda v: 'sem população' if np.isnan(v) else th.fmt_dec(v, 1))
        d['mortos_txt'] = d.mortos.map(th.fmt_int)
        d = d[['municipio', 'uf', 'mortos', 'mortos_txt', 'taxa_txt', 'lat', 'lon', 'cor']]
        br = area == 'Brasil'
        centro, zoom = enquadrar(d.lat.tolist(), d.lon.tolist())
        mpp = 40075016 * np.cos(np.radians(centro['lat'])) / (512 * 2 ** zoom)  # metros por pixel nesse zoom
        colunas = pdk.Layer('ColumnLayer', d, get_position='[lon, lat]', get_elevation='mortos', elevation_scale=0.22 * 470 * mpp / d.mortos.max(),
                            radius=float(np.clip(4 * mpp, 1500, 24000)), get_fill_color='cor', pickable=True, auto_highlight=True, extruded=True, disk_resolution=8)
        uf_geo = geojson('uf.geojson')
        contorno = pdk.Layer('GeoJsonLayer', uf_geo, stroked=True, filled=False, get_line_color=[120, 136, 155, 160], get_line_width=1, line_width_min_pixels=1)
        vista = pdk.ViewState(latitude=centro['lat'], longitude=centro['lon'], zoom=zoom, pitch=55, bearing=-10 if br else 0)
        deck = pdk.Deck(layers=[contorno, colunas], initial_view_state=vista, map_style=FUNDO_URI,
                        tooltip={'html': '<b>{municipio} ({uf})</b><br/>Mortos: {mortos_txt}<br/>Por 100 mil hab.: {taxa_txt}',
                                 'style': {'backgroundColor': th.BG, 'color': th.TEXTO, 'fontFamily': 'JetBrains Mono, monospace', 'fontSize': '12px',
                                           'border': f'1px solid {th.BORDA_HOVER}'}})
        st.pydeck_chart(deck, height=520, width='stretch')
        ui.rodape(fonte, t_mun, f'{th.fmt_int(len(d))} municípios com mortos; cor saturada no percentil 95 da taxa; centroide do município')

# ---------------------------------------------------------------- rodovias
brs, t_brs = ui.consulta(fonte, 'brs', f)
crit, t_crit = ui.consulta(fonte, 'trechos_criticos', f, 10)
ins = None
if not crit.empty:
    c0 = crit.iloc[0]
    ins = f'Trecho mais letal: BR-{c0.br}/{c0.uf}, km {int(c0.km_inicio)} a {int(c0.km_inicio) + 10}, com {th.fmt_int(c0.mortos)} mortos.'
ui.section('Rodovias', ins)
c1, c2 = st.columns([7, 5])
with c1:
    with ui.card('Perfil da BR', 'mortos e multas por trecho de 10 km'):
        if brs.empty:
            st.info('Sem dados para os filtros')
        else:
            a, b, _ = st.columns([2, 2, 4])
            br = a.selectbox('BR', brs.br.tolist(), key='onde_br', format_func=lambda x: f'BR-{x}', label_visibility='collapsed')
            perfil, t_perfil = ui.consulta(fonte, 'perfil_br', f, br)
            ufs_br = perfil.groupby('uf').mortos.sum().sort_values(ascending=False).index.tolist()
            if st.session_state.get('onde_br_uf') not in ufs_br:
                st.session_state.pop('onde_br_uf', None)
            uf_sel = b.selectbox('UF', ufs_br, key='onde_br_uf', label_visibility='collapsed') if ufs_br else None
            d = perfil[perfil.uf == uf_sel].sort_values('km_inicio') if uf_sel else perfil
            if d.empty:
                st.info('Sem dados para os filtros')
            else:
                fig = go.Figure()
                fig.add_bar(x=d.km_inicio + 5, y=d.multas, name='Multas (eixo dir.)', yaxis='y2', marker=dict(color=th.MULTAS, cornerradius=2), opacity=.55, width=8,
                            hovertemplate='km %{customdata[0]} a %{customdata[1]}: %{y:,.0f} multas<extra></extra>', customdata=np.c_[d.km_inicio, d.km_inicio + 10])
                fig.add_scatter(x=d.km_inicio + 5, y=d.mortos, name='Mortos (eixo esq.)', line=dict(color=th.MORTOS, width=2), fill='tozeroy', fillcolor='rgba(229,72,77,.18)',
                                hovertemplate='km %{customdata[0]} a %{customdata[1]}: %{y:,.0f} mortos<extra></extra>', customdata=np.c_[d.km_inicio, d.km_inicio + 10])
                fig.update_layout(xaxis=dict(title='Quilômetro'), yaxis=dict(title='Mortos', rangemode='tozero', showgrid=True),
                                  yaxis2=dict(overlaying='y', side='right', showgrid=False, rangemode='tozero', title='Multas', tickformat=',d',
                                              tickfont=dict(color=th.MULTAS_CLARO, size=11, family=th.MONO)), hovermode='x unified')
                ui.grafico(fig, 360)
                ui.rodape(fonte, t_perfil, f'BR-{br}{"/" + uf_sel if uf_sel else ""}; o quilômetro da PRF recomeça em cada UF')
with c2:
    with ui.card('Trechos mais críticos', 'trechos de 10 km com mais mortos'):
        if crit.empty:
            st.info('Sem dados para os filtros')
        else:
            mx = crit.mortos.max()
            cab = (f'<div style="display:grid;grid-template-columns:1.1fr 1fr 1.5fr .8fr;gap:8px;font-size:10px;letter-spacing:.08em;text-transform:uppercase;'
                   f'color:{th.TEXTO_2};padding:6px 0;border-bottom:1px solid {th.BORDA}"><span>BR / UF</span><span>Km</span><span>Mortos</span><span style="text-align:right">Multas</span></div>')
            linhas = ''.join(
                f'<div style="display:grid;grid-template-columns:1.1fr 1fr 1.5fr .8fr;gap:8px;align-items:center;padding:9px 0;border-bottom:1px solid {th.BORDA};'
                f'font-family:var(--mono);font-size:13px"><span style="color:{th.TEXTO}">{r.br} <span style="color:{th.PARANA if r.uf == "PR" else th.TEXTO_2};font-size:11px">{r.uf}</span></span>'
                f'<span style="color:{th.TEXTO_2}">{int(r.km_inicio)}-{int(r.km_inicio) + 10}</span>'
                f'<span style="display:flex;align-items:center;gap:8px"><i style="display:block;height:5px;border-radius:3px;background:{th.MORTOS};width:{max(6, 55 * r.mortos / mx):.0f}%"></i>'
                f'<b style="color:{th.TEXTO}">{th.fmt_int(r.mortos)}</b></span>'
                f'<span style="text-align:right;color:{th.TEXTO_2}">{th.fmt_compacto(r.multas)}</span></div>' for r in crit.itertuples())
            st.html(cab + linhas)
            ui.rodape(fonte, t_crit)
