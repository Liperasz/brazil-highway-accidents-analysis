import plotly.graph_objects as go
import streamlit as st

import theme as th
import ui

ui.page_header('Visão geral', 'Panorama nacional de acidentes e fiscalização nas rodovias federais.')
fonte, f = ui.sidebar('causa')

kp, t1 = ui.consulta(fonte, 'kpis', f)
serie, t2 = ui.consulta(fonte, 'serie_mensal', f)
if not kp['acidentes'] and not kp['infracoes']:
    st.info('Sem dados para os filtros')
    st.stop()

# série anual (soma dos meses) para a variação contra o ano anterior e para o mini gráfico de cada KPI
serie = serie.assign(ano=serie.ano_mes.astype(str).str.slice(0, 4).astype(int))
anual = serie.groupby('ano', as_index=False)[['mortos', 'infracoes']].sum()


def variacao(col):
    v = anual[anual[col] > 0][col].tolist()
    return (100 * (v[-1] / v[-2] - 1) if len(v) >= 2 and v[-2] else None), v


d_mortos, s_mortos = variacao('mortos')
d_multas, s_multas = variacao('infracoes')
taxa = kp['taxa_mortos_100k']

ui.section('Indicadores do período', 'Variação do último ano do período contra o anterior; mini gráficos mostram a série anual.')
c = st.columns(5)
with c[0]:
    ui.kpi('Acidentes', th.fmt_compacto(kp['acidentes']), ref=th.fmt_int(kp['acidentes']))
with c[1]:
    ui.kpi('Mortos', th.fmt_compacto(kp['mortos']), delta=d_mortos, serie=s_mortos, cor=th.MORTOS, ref=th.fmt_int(kp['mortos']))
with c[2]:
    ui.kpi('Feridos', th.fmt_compacto(kp['feridos']), ref=th.fmt_int(kp['feridos']))
with c[3]:
    ui.kpi('Multas', th.fmt_compacto(kp['infracoes']), delta=d_multas, serie=s_multas, cor=th.MULTAS, bom='alto', ref=th.fmt_int(kp['infracoes']))
with c[4]:
    ui.kpi('Mortos por 100 mil hab.', '-' if taxa is None else th.fmt_dec(taxa, 1), ref='média anual no período')
if f.categoria:
    st.caption(f'Acidentes, mortos e feridos filtrados pela causa "{f.categoria}"; multas e população não dependem da causa.')

if serie.empty:
    st.info('Sem dados para os filtros')
    st.stop()

if len(anual) >= 2 and anual.mortos.iloc[0]:
    ui.section('Mortos e multas ao longo do tempo', f'Mortos {"caíram" if anual.mortos.iloc[-1] < anual.mortos.iloc[0] else "subiram"} '
               f'{th.fmt_dec(abs(100 * (anual.mortos.iloc[-1] / anual.mortos.iloc[0] - 1)), 0)}% entre {anual.ano.iloc[0]} e {anual.ano.iloc[-1]}.')
else:
    ui.section('Mortos e multas ao longo do tempo')
with ui.card('Mortos e multas'):
    modo = ui.seletor(['Mensal', 'Anual'], 'visao_modo')
    d = serie if modo == 'Mensal' else anual
    x = d.ano_mes if modo == 'Mensal' else d.ano
    fig = go.Figure()
    fig.add_scatter(x=x, y=d.mortos, name='Mortos (eixo esq.)', line=dict(color=th.MORTOS, width=2), fill='tozeroy', fillcolor='rgba(229,72,77,.12)')
    m = d[d.infracoes > 0]
    fig.add_scatter(x=m.ano_mes if modo == 'Mensal' else m.ano, y=m.infracoes, name='Multas (eixo dir.)', yaxis='y2', line=dict(color=th.MULTAS, width=2))
    fig.update_layout(yaxis=dict(rangemode='tozero'), yaxis2=dict(overlaying='y', side='right', showgrid=False, rangemode='tozero', tickformat=',d', tickfont=dict(color=th.MULTAS_CLARO, size=11, family=th.MONO)),
                      hovermode='x unified')
    ui.grafico(fig, 340)
    ui.rodape(fonte, t2)
