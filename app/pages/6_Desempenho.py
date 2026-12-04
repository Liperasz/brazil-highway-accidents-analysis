import re

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import theme as th
import ui

RESULTADOS = ui.ROOT / 'benchmarks' / 'resultados.csv'
TAMANHOS = ui.ROOT / 'warehouse' / 'sizes.csv'
# tempos de carga em tempo de relógio, usados só se as linhas L1/L2 não permitirem recalcular (decisão 89, reports/part2/decisions_part2.md:
# a soma por arquivo do MongoDB, feita em 3 processos paralelos, não é duração)
CARGA_RELOGIO = {'PostgreSQL': {'carga (COPY)': 161.5, 'pós-carga (índices, FKs, views)': 246.0},
                 'MongoDB': {'inserção': 679.0, 'índices': 901.0}}
TEC_ROTULO = th.TECNOLOGIA_ROTULO

pg_rotulo = lambda t: TEC_ROTULO.get(t, t)


@st.cache_data
def carregar():
    r = pd.read_csv(RESULTADOS)
    obs = r.observacao.fillna('').astype(str)
    r['aquecimento'] = obs.str.startswith('aquecimento')  # "contains" pegaria linhas do mongo que citam "aquecimento descartado"
    r['falha'] = obs.str.contains('falha_memoria')
    return r, pd.read_csv(TAMANHOS)


def ticks_tempo(lo, hi):
    """marcas de eixo logarítmico em segundos, com unidade (ms, s, min)"""
    vals = [v for v in (0.001, 0.01, 0.1, 1, 10, 100, 1000, 10000) if lo / 3 <= v <= hi * 3]
    txt = [f'{th.fmt_dec(v * 1000, 0)} ms' if v < 0.1 else f'{th.fmt_dec(v, 1 if v < 1 else 0)} s' for v in vals]
    return dict(type='log', tickvals=vals, ticktext=txt)


def mediana(d, por):
    return d.groupby(por, as_index=False, dropna=False).agg(med=('tempo_s', 'median'), dp=('tempo_s', 'std'), n=('tempo_s', 'size')).fillna({'dp': 0})


def barras_erro(g):
    """erro = desvio padrão; o limite inferior é cortado para não cruzar zero no eixo logarítmico"""
    return dict(type='data', symmetric=False, array=g.dp, arrayminus=np.minimum(g.dp, g.med * 0.9), color=th.TEXTO_3, thickness=1, width=3)


res, tam = carregar()
ok = res[~res.aquecimento]
reps = int(ok.groupby(['experimento', 'tecnologia', 'formato', 'fracao_dados', 'executores', 'consulta']).size().mode().iloc[0])
ui.page_header('Desempenho', 'Resultados de benchmark da pilha Big Data e dos bancos analíticos.',
               pill=(th.MULTAS_CLARO, 'benchmarks/resultados.csv', f'{reps} repetições, aquecimento descartado'))
ui.sem_filtros('Esta página lê os arquivos de resultados; os filtros não se aplicam.')

# ---------------------------------------------------------------- números das experiências
e1 = mediana(ok[ok.experimento == 'E1'], ['tecnologia', 'fracao_dados'])
e2 = mediana(ok[ok.experimento == 'E2'], ['executores'])
e2['executores'] = e2.executores.astype(int)
e2 = e2.sort_values('executores')
e4 = mediana(ok[ok.experimento == 'E4'], ['consulta', 'tecnologia'])
e6 = mediana(ok[ok.experimento == 'E6'], ['tecnologia'])
e6 = e6.merge(ok[ok.experimento == 'E6'].groupby('tecnologia').agg(falha=('falha', 'any'), mem=('memoria_mb', 'median')).reset_index(), on='tecnologia')

cheio = e1[e1.fracao_dados.astype(float) == 1.0].set_index('tecnologia').med
polars, spark = cheio['polars'], cheio['PySpark-YARN']
t1 = e2.set_index('executores').med
speed2 = t1[1] / t1[2]
q01 = e4[e4.consulta.str.startswith('q01')].set_index('tecnologia').med
fmt_ = tam[tam.tecnologia == 'formatos'].set_index('objeto').tamanho_mb
gold = fmt_[fmt_.index.str.startswith('gold no HDFS')].iloc[0]
csv = fmt_[fmt_.index.str.startswith('CSV bruto')].iloc[0]

c = st.columns(4)
with c[0]:
    ui.kpi('polars × PySpark (limpeza)', th.fmt_dec(polars, 1), unidade='s', ref=f'vs {th.fmt_dec(spark, 1)} s', selo=(f'{th.fmt_dec(spark / polars, 0)}x mais rápido', th.TECNOLOGIA['polars']))
with c[1]:
    ui.kpi('Speedup com 2 executores', f'{th.fmt_dec(speed2, 2)}x', ref=f'{th.fmt_dec(t1[1], 1)} s → {th.fmt_dec(t1[2], 1)} s',
           selo=(f'eficiência {th.fmt_dec(100 * speed2 / 2, 0)}%', th.TEXTO_2))
with c[2]:
    ui.kpi('PostgreSQL × MongoDB (q01)', th.fmt_dec(q01['PostgreSQL'], 1), unidade='s', cor=th.TECNOLOGIA['PostgreSQL'], ref=f'vs {th.fmt_dec(q01["MongoDB"], 1)} s',
           selo=(f'{th.fmt_dec(q01["MongoDB"] / q01["PostgreSQL"], 0)}x mais rápido', th.TECNOLOGIA['PostgreSQL']))
with c[3]:
    ui.kpi('Gold × CSV bruto', th.fmt_dec(gold / 1024, 1), unidade='GB', ref=f'vs {th.fmt_dec(csv / 1024, 1)} GB', selo=(f'{th.fmt_dec(100 * (gold / csv - 1), 1)}% de espaço', th.POSITIVO))

# ---------------------------------------------------------------- motores
ui.section('Processamento de dados (motores)', f'polars faz a limpeza {th.fmt_dec(spark / polars, 0)}x mais rápido que o PySpark em um único nó; pandas não termina.')
with ui.card():
    aba = ui.seletor(['E1 · polars × PySpark por fração', 'E2 · speedup × executores', 'E6 · pandas, polars, PySpark'], 'desemp_motor')
    fig = go.Figure()
    if aba.startswith('E1'):
        for tec, g in e1.groupby('tecnologia'):
            g = g.assign(fr=g.fracao_dados.astype(float)).sort_values('fr')
            fig.add_scatter(x=[f'{int(v * 100)}%' for v in g.fr], y=g.med, name=pg_rotulo(tec), mode='lines+markers', line=dict(color=th.TECNOLOGIA[tec], width=3),
                            marker=dict(size=9, line=dict(color=th.CARD, width=2)), error_y=barras_erro(g), hovertemplate='%{x}: %{y:.2f} s<extra>' + pg_rotulo(tec) + '</extra>')
        fig.update_layout(yaxis=ticks_tempo(e1.med.min(), e1.med.max()), xaxis=dict(type='category', title='fração dos dados (acidentes 2007–2025)'), yaxis_title='tempo mediano (escala log)')
        nota = 'limpeza dos acidentes (Parte 1) em PySpark-YARN (2 executores) e em polars local'
    elif aba.startswith('E2'):
        fig.add_scatter(x=e2.executores, y=e2.executores, name='ideal', mode='lines', line=dict(color=th.TEXTO_3, dash='dash', width=2), hoverinfo='skip')
        fig.add_scatter(x=e2.executores, y=t1[1] / e2.med, name='PySpark', mode='lines+markers+text', line=dict(color=th.ÂMBAR, width=3),
                        marker=dict(size=9, line=dict(color=th.CARD, width=2)), text=[f'{th.fmt_dec(v, 2)}x' for v in t1[1] / e2.med], textposition='top center',
                        textfont=dict(family=th.MONO, color=th.TEXTO), hovertemplate='%{x} executores: %{y:.2f}x<extra></extra>')
        fig.update_layout(xaxis=dict(tickvals=e2.executores.tolist(), title='executores (1 núcleo cada)'), yaxis_title='speedup (tempo com 1 executor ÷ tempo)')
        nota = 'agregação das multas por ano, UF e grupo; com 4 executores os 2 workers saturam e o ganho some'
    else:
        e = e6.sort_values('med', ascending=False)
        cor = [th.TECNOLOGIA[t] for t in e.tecnologia]
        fig.add_bar(x=[pg_rotulo(t) for t in e.tecnologia], y=e.med, marker=dict(color=cor, pattern=dict(shape=['/' if f else '' for f in e.falha], fgcolor=th.CARD, size=8),
                    cornerradius=6), error_y=dict(type='data', array=e.dp, color=th.TEXTO_3, thickness=1, width=3), customdata=np.stack([e.mem, e.falha], axis=1),
                    text=[f'falha: memória ({th.fmt_dec(m / 1024, 1)} GB)' if f else th.fmt_seg(v) for v, m, f in zip(e.med, e.mem, e.falha)], textposition='outside',
                    textfont=dict(family=th.MONO, color=th.TEXTO), hovertemplate='%{x}: %{y:.2f} s · pico %{customdata[0]:.0f} MB<extra></extra>')
        fig.update_layout(yaxis=dict(ticksuffix=' s', rangemode='tozero'), yaxis_title='tempo mediano', showlegend=False)
        nota = 'leitura + groupby das multas (92,2 mi de linhas); o pandas foi interrompido ao passar de 8 GB (listrado = falha)'
    ui.grafico(fig, 360)
    ui.rodape('benchmarks/resultados.csv', extra=nota)

# ---------------------------------------------------------------- bancos
ui.section('Consultas analíticas (bancos)', f'PostgreSQL é o mais rápido em {int((e4.pivot(index="consulta", columns="tecnologia", values="med").idxmin(axis=1) == "PostgreSQL").sum())} das 10 consultas (escala logarítmica).')
a, b = st.columns([2, 1])
with a:
    with ui.card('Tempo de execução por consulta (q01–q10)', 'mediana, barras de erro = desvio padrão'):
        fig = go.Figure()
        for tec in ['Spark SQL', 'PostgreSQL', 'MongoDB']:
            g = e4[e4.tecnologia == tec].sort_values('consulta')
            fig.add_bar(y=g.consulta.str.slice(0, 3), x=g.med, name=tec, orientation='h', marker=dict(color=th.TECNOLOGIA[tec], cornerradius=3), error_x=barras_erro(g),
                        customdata=g.consulta, hovertemplate='%{customdata}<br>%{x:.3f} s<extra>' + tec + '</extra>')
        fig.update_layout(barmode='group', bargap=0.25, bargroupgap=0.05, xaxis=ticks_tempo(e4.med.min(), e4.med.max()), yaxis=dict(autorange='reversed', gridcolor='rgba(0,0,0,0)'))
        ui.grafico(fig, 640)
        ui.rodape('benchmarks/resultados.csv', extra='E4: Spark SQL medido dentro de um app já iniciado')
with b:
    with ui.card('Armazenamento', 'tamanho em MB'):
        itens = [('CSV bruto', csv, th.NEUTRO), ('MongoDB', tam[tam.objeto == 'banco dw_acidentes_prf (dados em disco + índices)'].tamanho_mb.iloc[0], th.TECNOLOGIA['MongoDB']),
                 ('PostgreSQL', tam[tam.objeto == 'banco prf (tabelas + índices + views materializadas)'].tamanho_mb.iloc[0], th.TECNOLOGIA['PostgreSQL']),
                 ('Silver (Parquet)', fmt_[fmt_.index.str.startswith('silver no HDFS')].iloc[0], th.TECNOLOGIA['polars']), ('Gold (Parquet)', gold, th.ÂMBAR)]
        fig = go.Figure(go.Bar(y=[i[0] for i in itens], x=[i[1] for i in itens], orientation='h', marker=dict(color=[i[2] for i in itens], cornerradius=4),
                               text=[th.fmt_int(i[1]) for i in itens], textposition='outside', textfont=dict(family=th.MONO, color=th.TEXTO),
                               hovertemplate='%{y}: %{x:,.0f} MB<extra></extra>', cliponaxis=False))
        fig.update_layout(yaxis=dict(autorange='reversed', gridcolor='rgba(0,0,0,0)'), xaxis=dict(visible=False, range=[0, csv * 1.25]), showlegend=False)
        ui.grafico(fig, 230)
        ui.rodape('warehouse/sizes.csv')
    with ui.card('Tempo de carga (DW)', 'carga + índices e pós-carga (claro)'):
        l1 = ok[ok.experimento == 'L1']
        l2 = ok[ok.experimento == 'L2']
        carga = {k: dict(v) for k, v in CARGA_RELOGIO.items()}
        if len(l1):
            carga['PostgreSQL'] = {'carga (COPY)': l1[l1.consulta != 'pos_carga'].tempo_s.sum(), 'pós-carga (índices, FKs, views)': l1[l1.consulta == 'pos_carga'].tempo_s.sum()}
        ind = l2[l2.consulta.str.endswith('.indices')].tempo_s.sum()
        m = l2.observacao.fillna('').str.extract(r'parede total (\d+)\s*s')[0].dropna()
        if ind:
            carga['MongoDB']['índices'] = ind
        if len(m):
            carga['MongoDB']['inserção'] = float(m.iloc[0])
        fig = go.Figure()
        fases = [('Carga', 'PostgreSQL', 'carga (COPY)'), ('Carga', 'MongoDB', 'inserção'), ('Índices e pós-carga', 'PostgreSQL', 'pós-carga (índices, FKs, views)'), ('Índices e pós-carga', 'MongoDB', 'índices')]
        for fase in ['Carga', 'Índices e pós-carga']:
            g = [(t, carga[t][k]) for f, t, k in fases if f == fase]
            fig.add_bar(name=fase, x=[t for t, _ in g], y=[v for _, v in g], marker=dict(color=[th.TECNOLOGIA[t] for t, _ in g], opacity=1 if fase == 'Carga' else 0.55, cornerradius=4),
                        text=[th.fmt_seg(v) for _, v in g], textposition='inside', textfont=dict(family=th.MONO, color=th.BG), hovertemplate='%{x} · ' + fase + ': %{y:.0f} s<extra></extra>')
        fig.update_layout(barmode='stack', showlegend=False, yaxis_title='segundos', xaxis=dict(gridcolor='rgba(0,0,0,0)'))
        tot = {t: sum(v.values()) for t, v in carga.items()}
        ui.grafico(fig, 250)
        ui.rodape('resultados.csv L1/L2', extra=f'total PostgreSQL {th.fmt_seg(tot["PostgreSQL"])}, MongoDB {th.fmt_seg(tot["MongoDB"])}')
