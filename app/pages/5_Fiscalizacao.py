import numpy as np
import plotly.graph_objects as go
import streamlit as st

import theme as th
import ui
from backends import Filters

ui.page_header('Fiscalização × acidentes', 'Relação entre o volume de multas e as mortes nas rodovias federais.')
fonte, f = ui.sidebar('infracao')
# nesta página a categoria é o grupo de infração: ela só vale para as multas; mortes e trechos são calculados sem categoria
f_ac = Filters(f.ano_ini, f.ano_fim, f.ufs, None)

REGIOES = {'Norte': '#a78bfa', 'Nordeste': th.ÂMBAR, 'Centro-Oeste': '#b8611a', 'Sudeste': th.MULTAS_CLARO, 'Sul': '#8bd3a8'}


def vazio():
    st.info('Sem dados para os filtros')


# ---------------------------------------------------------------- dispersão animada
disp, t_disp = ui.consulta(fonte, 'dispersao_uf_ano', f_ac)
dd = disp[(disp.multas_por_hab > 0) & (disp.taxa_mortos_100k > 0)] if not disp.empty else disp
if dd.empty:
    vazio()
    st.stop()
anos = sorted(dd.ano.unique())
ult = dd[dd.ano == anos[-1]]
ins = ''
if len(ult) >= 5:
    r = ult.multas_por_hab.rank().corr(ult.taxa_mortos_100k.rank())
    forca = 'fraca' if abs(r) < .3 else 'moderada' if abs(r) < .6 else 'forte'
    ins = f'Em {int(anos[-1])}, correlação {forca} entre multas por habitante e mortes por 100 mil (postos, r = {th.fmt_dec(r, 2)}).'
ui.section('Fiscalização e mortes por UF', ins)
with ui.card('Multas por habitante × mortes por 100 mil', 'cada bolha é uma UF; tamanho = população; contorno aqua = Paraná'):
    regs = [r for r in REGIOES if r in set(dd.regiao)] + sorted(set(dd.regiao.dropna()) - set(REGIOES))
    sref = 2 * dd.populacao.max() / (46 ** 2)

    def tracos(ano):
        g = dd[dd.ano == ano]
        out = []
        for r in regs:
            x = g[g.regiao == r]
            out.append(go.Scatter(x=x.multas_por_hab, y=x.taxa_mortos_100k, mode='markers', name=r, text=x.uf, customdata=np.c_[x.populacao, x.multas, x.mortos],
                                  marker=dict(size=x.populacao, sizemode='area', sizeref=sref, sizemin=7, color=REGIOES.get(r, th.NEUTRO), opacity=.8, line=dict(width=0)),
                                  hovertemplate='<b>%{text}</b> · ' + r + '<br>%{x:,.2f} multas por hab.<br>%{y:,.1f} mortos por 100 mil<br>'
                                                'população %{customdata[0]:,.0f}<extra></extra>'))
        pr = g[g.uf == 'PR']
        out.append(go.Scatter(x=pr.multas_por_hab, y=pr.taxa_mortos_100k, mode='markers+text', text=['PR'] * len(pr), textposition='top center', showlegend=False,
                              textfont=dict(color=th.PARANA, size=11, family=th.MONO), hoverinfo='skip',
                              marker=dict(size=pr.populacao, sizemode='area', sizeref=sref, sizemin=7, color='rgba(0,0,0,0)', line=dict(color=th.PARANA, width=3))))
        return out

    fig = go.Figure(data=tracos(anos[-1]), frames=[go.Frame(data=tracos(a), name=str(int(a))) for a in anos])
    xmin, xmax = dd.multas_por_hab.min(), dd.multas_por_hab.max()
    ymax = dd.taxa_mortos_100k.max()
    tv = [v for v in (0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10) if xmin / 1.4 <= v <= xmax * 1.4]
    ctrl = dict(bgcolor=th.BORDA, bordercolor=th.BORDA_HOVER, font=dict(color=th.TEXTO, size=12))
    fig.update_layout(
        xaxis=dict(type='log', range=[np.log10(xmin) - .15, np.log10(xmax) + .15], title='Multas por habitante no ano (escala logarítmica)', showgrid=True, gridcolor=th.BORDA,
                   tickvals=tv, ticktext=[th.fmt_dec(v, 2 if v < 1 else 0) for v in tv]),
        yaxis=dict(range=[0, ymax * 1.12], title='Mortos por 100 mil habitantes', rangemode='tozero'),
        legend=dict(orientation='h', y=1.06, x=0, itemsizing='constant'), margin=dict(t=30, b=90),
        updatemenus=[dict(type='buttons', direction='left', x=0, y=-0.16, xanchor='left', yanchor='top', showactive=False, pad=dict(t=0, r=8), **ctrl,
                          buttons=[dict(label='▶ Reproduzir', method='animate', args=[None, dict(frame=dict(duration=800, redraw=True), transition=dict(duration=500, easing='cubic-in-out'),
                                                                                              fromcurrent=True)]),
                                   dict(label='❚❚ Pausar', method='animate', args=[[None], dict(frame=dict(duration=0, redraw=False), mode='immediate', transition=dict(duration=0))])])],
        sliders=[dict(active=len(anos) - 1, x=0.2, len=0.8, y=-0.16, yanchor='top', pad=dict(t=0, b=0), bgcolor=th.BORDA, bordercolor=th.BORDA_HOVER, tickcolor=th.TEXTO_3,
                      font=dict(color=th.TEXTO_2, size=10, family=th.MONO), currentvalue=dict(prefix='Ano: ', font=dict(color=th.TEXTO, size=14, family=th.MONO), xanchor='left'),
                      steps=[dict(label=str(int(a)), method='animate', args=[[str(int(a))], dict(mode='immediate', frame=dict(duration=0, redraw=True), transition=dict(duration=300))])
                             for a in anos])])
    ui.grafico(fig, 520)
    ui.rodape(fonte, t_disp, 'multas e população por UF; mortos sem filtro de grupo de infração')

# ---------------------------------------------------------------- trechos, infrações e excesso
q, t_q = ui.consulta(fonte, 'trechos_fiscalizacao', f_ac)
enq, t_enq = ui.consulta(fonte, 'top_enquadramentos', f, 25)
exc, t_exc = ui.consulta(fonte, 'excesso_velocidade', f)

ins = ''
if not enq.empty:
    d = enq.groupby('descricao', as_index=False).multas.sum().sort_values('multas', ascending=False)
    ins = f'Infração mais frequente: {d.descricao.iloc[0].lower()[:70]} ({th.fmt_compacto(d.multas.iloc[0])} multas).'
ui.section('Trechos e infrações', ins)
c1, c2, c3 = st.columns([3, 5, 4])
with c1:
    qm = q.set_index('quartil').mortos_medios if not q.empty else None
    razao = (qm.get(4, 0) / qm.get(1, 0)) if qm is not None and qm.get(1, 0) else None
    with ui.card('Mortes por quartil', 'média por trecho de 10 km e ano'):
        if q.empty:
            vazio()
        else:
            rot = {1: 'Q1 menos multados', 2: 'Q2', 3: 'Q3', 4: 'Q4 mais multados'}
            fig = go.Figure(go.Bar(y=[rot[int(k)] for k in q.quartil], x=q.mortos_medios, orientation='h', marker=dict(color=[th.MULTAS if k == 4 else th.NEUTRO for k in q.quartil], cornerradius=4),
                                   text=[th.fmt_dec(v, 2) for v in q.mortos_medios], textposition='outside', textfont=dict(color=th.TEXTO_2, family=th.MONO, size=11), cliponaxis=False,
                                   hovertemplate='%{y}: %{x:,.2f} mortos por trecho-ano<extra></extra>'))
            fig.update_layout(showlegend=False, xaxis=dict(visible=False), yaxis=dict(autorange='reversed', tickfont=dict(color=th.TEXTO, size=11, family=th.SANS), title=None),
                              margin=dict(r=40, t=8), bargap=.35)
            ui.grafico(fig, 280)
            if razao:
                st.html(f'<div style="font-size:12px;color:{th.TEXTO_2}">Q4 registra <b style="color:{th.TEXTO}">{th.fmt_dec(razao, 1)}×</b> as mortes médias de Q1; '
                        'trechos com mais tráfego tendem a ter mais multas e mais mortes.</div>')
            ui.rodape(fonte, t_q, 'quartis pelo total de multas')
with c2:
    with ui.card('O que é multado', 'infrações mais frequentes'):
        grupo = ui.seletor(['Total', 'Velocidade', 'Capacete', 'Ultrapassagem'], 'fisc_grupo')
        if grupo == 'Total':
            e, t_e = enq, t_enq
        else:
            e, t_e = ui.consulta(fonte, 'top_enquadramentos', Filters(f.ano_ini, f.ano_fim, f.ufs, grupo), 25)
        if e.empty:
            vazio()
        else:
            d = e.groupby('descricao', as_index=False).multas.sum().sort_values('multas', ascending=False).head(7)
            mx = d.multas.max()
            linhas = ''.join(
                f'<div style="margin:12px 0 0"><div style="display:flex;justify-content:space-between;gap:12px;font-size:12px;line-height:1.3"><span style="color:{th.TEXTO}">{ui._esc(r.descricao)}</span>'
                f'<b style="font-family:var(--mono);color:{th.TEXTO_2};white-space:nowrap">{th.fmt_compacto(r.multas)}</b></div>'
                f'<div style="height:8px;border-radius:4px;background:{th.BORDA};margin-top:5px"><div style="height:8px;border-radius:4px;background:{th.MULTAS};width:{100 * r.multas / mx:.1f}%"></div></div></div>'
                for r in d.itertuples())
            st.html(f'<div style="min-height:300px;padding-bottom:4px">{linhas}</div>')
            ui.rodape(fonte, t_e, 'segue o grupo da barra lateral' if f.categoria and grupo == 'Total' else 'variantes da mesma descrição somadas')
with c3:
    with ui.card('Excesso de velocidade e horário'):
        aba = ui.seletor(['Excesso medido', 'Multas por hora'], 'fisc_aba')
        if aba == 'Excesso medido':
            if exc.multas.sum() == 0:
                vazio()
            else:
                tot = exc.multas.sum()
                ate20 = exc[exc.faixa_ordem < 4].multas.sum()
                acima50 = exc[exc.faixa_ordem >= 10].multas.sum()
                cores = [th.MULTAS_CLARO if o < 4 else th.ÂMBAR if o < 10 else th.MORTOS for o in exc.faixa_ordem]
                fig = go.Figure(go.Bar(x=exc.faixa, y=exc.multas, marker=dict(color=cores, cornerradius=3),
                                       hovertemplate='%{x} km/h acima do limite: %{y:,.0f} multas<extra></extra>'))
                fig.update_layout(showlegend=False, bargap=.12, xaxis=dict(title='Km/h acima do limite', type='category', tickangle=-45, tickfont=dict(size=9)),
                                  yaxis=dict(title='Multas', tickformat='~s'), margin=dict(t=8))
                ui.grafico(fig, 262)
                st.html(f'<div style="font-size:12px;color:{th.TEXTO_2}"><span style="color:{th.MULTAS_CLARO}">■</span> até 20 km/h: <b style="color:{th.TEXTO}">{th.fmt_dec(100 * ate20 / tot, 0)}%</b> '
                        f'&nbsp; <span style="color:{th.MORTOS}">■</span> 50 km/h ou mais: <b style="color:{th.TEXTO}">{th.fmt_dec(100 * acima50 / tot, 1)}%</b></div>')
                ui.rodape(fonte, t_exc, 'velocidade medida')
        else:
            mh, t_mh = ui.consulta(fonte, 'multas_hora', f)
            if mh.empty:
                vazio()
            else:
                fig = go.Figure(go.Bar(x=mh.hora, y=mh.multas, marker=dict(color=th.MULTAS, cornerradius=3), hovertemplate='%{x}h: %{y:,.0f} multas<extra></extra>'))
                fig.update_layout(showlegend=False, bargap=.15, xaxis=dict(title='Hora do dia', dtick=3, ticksuffix='h'), yaxis=dict(title='Multas', tickformat='~s'), margin=dict(t=8))
                ui.grafico(fig, 300)
                ui.rodape(fonte, t_mh, 'multas sem hora ficam de fora')
