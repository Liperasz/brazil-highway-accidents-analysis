import plotly.graph_objects as go
import streamlit as st

import theme as th
import ui

ui.page_header('Visão geral', 'Panorama nacional de acidentes e fiscalização nas rodovias federais.')
fonte, f = ui.sidebar('causa')

anual, t_anual = ui.consulta(fonte, 'serie_anual', f)
if anual.empty or (anual.acidentes.sum() == 0 and anual.multas.sum() == 0):
    st.info('Sem dados para os filtros')
    st.stop()


def serie(col):
    return anual[anual[col] > 0][col].tolist()


def delta(v):
    return 100 * (v[-1] / v[-2] - 1) if len(v) >= 2 and v[-2] else None


ult = int(anual.ano.iloc[-1])
ui.section('Indicadores do período', f'Variação de {ult} contra o ano anterior; os mini gráficos mostram a série anual.')
kpis = [('Acidentes', 'acidentes', None, 'baixo'), ('Pessoas envolvidas', 'pessoas', None, 'baixo'), ('Mortos', 'mortos', th.MORTOS, 'baixo'),
        ('Feridos graves', 'feridos_graves', None, 'baixo'), ('Multas', 'multas', th.MULTAS, 'alto')]
cols = st.columns(6)
for c, (rot, col, cor, bom) in zip(cols[:5], kpis):
    v = serie(col)
    with c:
        ui.kpi(rot, th.fmt_compacto(anual[col].sum()), delta=delta(v), serie=v, cor=cor, bom=bom, ref=th.fmt_int(anual[col].sum()))
taxa_anual = anual[anual.populacao > 0]
taxa_media = 100000 * taxa_anual.mortos.sum() / taxa_anual.populacao.sum() if len(taxa_anual) else None
v = serie('taxa_mortos_100k')
with cols[5]:
    ui.kpi('Mortos por 100 mil', '-' if taxa_media is None else th.fmt_dec(taxa_media, 1), delta=delta(v), serie=v, ref='média anual no período')
if f.categoria:
    st.caption(f'Acidentes, pessoas, mortos e feridos filtrados pela causa "{f.categoria}"; multas e população não dependem da causa.')

# ---------------------------------------------------------------- mortos e multas + Paraná x Brasil
mm = anual[anual.mortos > 0]
if len(mm) >= 2:
    a, b = mm.iloc[0], mm.iloc[-1]
    var = 100 * (b.mortos / a.mortos - 1)
    ui.section('Mortos e multas ao longo do tempo',
               f'Mortos {"caíram" if var < 0 else "subiram"} {th.fmt_dec(abs(var), 0)}% entre {int(a.ano)} e {int(b.ano)}, enquanto as multas '
               f'{"cresceram" if anual.multas.iloc[-1] > anual.multas.iloc[0] else "caíram"}.')
else:
    ui.section('Mortos e multas ao longo do tempo')
c1, c2 = st.columns([8, 4])
with c1:
    with ui.card('Mortos e multas'):
        modo = ui.seletor(['Mensal', 'Anual'], 'visao_modo')
        if modo == 'Mensal':
            d, t = ui.consulta(fonte, 'serie_mensal', f)
            x, mortos, multas = d.ano_mes, d.mortos, d.infracoes
        else:
            d, t = anual, t_anual
            x, mortos, multas = d.ano, d.mortos, d.multas
        fig = go.Figure()
        fig.add_scatter(x=x, y=mortos, name='Mortos (eixo esq.)', line=dict(color=th.MORTOS, width=2), fill='tozeroy', fillcolor='rgba(229,72,77,.12)',
                        hovertemplate='%{y:,.0f} mortos<extra></extra>')
        pos = multas > 0
        fig.add_scatter(x=x[pos], y=multas[pos], name='Multas (eixo dir.)', yaxis='y2', line=dict(color=th.MULTAS, width=2),
                        hovertemplate='%{y:,.0f} multas<extra></extra>')
        fig.update_layout(yaxis=dict(rangemode='tozero', title='Mortos'),
                          yaxis2=dict(overlaying='y', side='right', showgrid=False, rangemode='tozero', tickformat=',d', title='Multas',
                                      tickfont=dict(color=th.MULTAS_CLARO, size=11, family=th.MONO)), hovermode='x unified')
        ui.grafico(fig, 340)
        ui.rodape(fonte, t)
with c2:
    with ui.card('Paraná × Brasil', 'mortos por 100 mil hab. · todas as UFs'):
        d, t = ui.consulta(fonte, 'pr_vs_brasil', f)
        d = d[(d.taxa_pr > 0) | (d.taxa_brasil > 0)]
        if d.empty:
            st.info('Sem dados para os filtros')
        else:
            u = d.iloc[-1]
            rel = 100 * (u.taxa_pr / u.taxa_brasil - 1) if u.taxa_brasil else 0
            cor_rel = th.NEGATIVO if rel > 0 else th.POSITIVO
            st.html(f'<div style="font-family:var(--mono);font-weight:700;font-size:34px;color:{th.PARANA};line-height:1.1">{th.fmt_dec(u.taxa_pr, 1)}'
                    f'<small style="font-size:13px;color:{th.TEXTO_2};font-weight:400;margin-left:8px">PR em {int(u.ano)}</small></div>'
                    f'<div style="font-size:12px;color:{cor_rel};margin-top:2px">{th.fmt_dec(abs(rel), 0)}% {"acima" if rel > 0 else "abaixo"} da média do Brasil '
                    f'({th.fmt_dec(u.taxa_brasil, 1)})</div>')
            fig = go.Figure()
            fig.add_scatter(x=d.ano, y=d.taxa_brasil, name='Brasil', line=dict(color=th.TEXTO_3, width=2), hovertemplate='Brasil %{y:,.1f}<extra></extra>')
            fig.add_scatter(x=d.ano, y=d.taxa_pr, name='Paraná', line=dict(color=th.PARANA, width=2.5), hovertemplate='Paraná %{y:,.1f}<extra></extra>')
            fig.update_layout(yaxis=dict(rangemode='tozero', title='por 100 mil'), hovermode='x unified', margin=dict(t=8))
            ui.grafico(fig, 230)
            ui.rodape(fonte, t)

# ---------------------------------------------------------------- letalidade, ranking, tipos
uf, t_uf = ui.consulta(fonte, 'taxa_por_uf', f)
tipos, t_tipo = ui.consulta(fonte, 'tipos_acidente', f)
let = anual[anual.letalidade > 0]
ins = []
if len(let) >= 2:
    p = let.loc[let.letalidade.idxmax()]
    ins.append(f'Letalidade máxima em {int(p.ano)} ({th.fmt_dec(p.letalidade, 1)} mortos por 100 acidentes).')
d_uf = uf[uf.taxa_mortos_100k > 0].sort_values('taxa_mortos_100k', ascending=False).reset_index(drop=True)
if 'PR' in d_uf.uf.values:
    ins.append(f'PR é o {d_uf.index[d_uf.uf == "PR"][0] + 1}º entre {len(d_uf)} UFs em mortes por 100 mil.')
ui.section('Gravidade, ranking e tipos', ' '.join(ins))
c1, c2, c3 = st.columns(3)
with c1:
    with ui.card('Letalidade', 'mortos por 100 acidentes'):
        if len(let) < 2:
            st.info('Sem dados para os filtros')
        else:
            p = let.loc[let.letalidade.idxmax()]
            fig = go.Figure()
            fig.add_scatter(x=let.ano, y=let.letalidade, line=dict(color=th.TEXTO, width=2), hovertemplate='%{x}: %{y:,.2f}<extra></extra>')
            fig.add_scatter(x=[p.ano], y=[p.letalidade], mode='markers', marker=dict(color=th.MORTOS, size=9), hoverinfo='skip')
            fig.add_annotation(x=p.ano, y=p.letalidade, text=f'Pico {th.fmt_dec(p.letalidade, 1)} ({int(p.ano)})', showarrow=False, yshift=16,
                               font=dict(color=th.TEXTO_2, size=11, family=th.MONO))
            fig.update_layout(showlegend=False, yaxis=dict(rangemode='tozero', title='mortos por 100 acidentes'))
            ui.grafico(fig, 280)
            ui.rodape(fonte, t_anual)
with c2:
    with ui.card('Top 10 UFs por taxa de mortes', 'média anual no período'):
        d = uf[uf.taxa_mortos_100k > 0].sort_values('taxa_mortos_100k', ascending=False)
        if d.empty:
            st.info('Sem dados para os filtros')
        else:
            top = d.head(10).iloc[::-1]
            cores = [th.PARANA if u == 'PR' else th.NEUTRO for u in top.uf]
            fig = go.Figure(go.Bar(x=top.taxa_mortos_100k, y=top.uf, orientation='h', marker=dict(color=cores, cornerradius=4),
                                   text=[th.fmt_dec(x, 1) for x in top.taxa_mortos_100k], textposition='outside', textfont=dict(color=th.TEXTO_2, family=th.MONO, size=11),
                                   hovertemplate='%{y}: %{x:,.1f} por 100 mil<extra></extra>', cliponaxis=False))
            fig.update_layout(showlegend=False, xaxis=dict(visible=False), yaxis=dict(type='category', tickfont=dict(color=th.TEXTO, size=11), title=None),
                              margin=dict(r=36))
            ui.grafico(fig, 280)
            ui.rodape(fonte, t_uf)
with c3:
    with ui.card('Acidentes por tipo', 'distribuição %'):
        d = tipos[tipos.acidentes > 0]
        if d.empty:
            st.info('Sem dados para os filtros')
        else:
            top = d.head(6)
            outros = d.acidentes.iloc[6:].sum()
            rot = top.tipo_acidente_grupo.tolist() + (['Outros'] if outros else [])
            val = top.acidentes.tolist() + ([outros] if outros else [])
            cores = th.CORES[:len(top)] + ([th.NEUTRO] if outros else [])
            fig = go.Figure(go.Pie(labels=rot, values=val, hole=.62, sort=False, marker=dict(colors=cores, line=dict(color=th.CARD, width=2)), textinfo='none',
                                   hovertemplate='%{label}<br>%{value:,.0f} acidentes (%{percent})<extra></extra>', direction='clockwise'))
            fig.update_layout(legend=dict(orientation='v', x=0.62, y=0.5, yanchor='middle', font=dict(size=10)), margin=dict(l=0, r=0, t=8, b=8))
            fig.update_traces(domain=dict(x=[0, 0.58]))
            ui.grafico(fig, 280)
            ui.rodape(fonte, t_tipo)
