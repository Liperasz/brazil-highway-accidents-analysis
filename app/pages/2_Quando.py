import numpy as np
import plotly.graph_objects as go
import streamlit as st

import theme as th
import ui

ui.page_header('Quando acontece', 'Padrões temporais de acidentalidade, letalidade e fiscalização.')
fonte, f = ui.sidebar('causa')

MESES = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez']
DIAS_LONGO = {'seg': 'segunda', 'ter': 'terça', 'qua': 'quarta', 'qui': 'quinta', 'sex': 'sexta', 'sáb': 'sábado', 'dom': 'domingo'}
ESCALA = [[i / (len(th.SEQUENCIAL) - 1), c] for i, c in enumerate(th.SEQUENCIAL)]

hd, t_hd = ui.consulta(fonte, 'hora_dia', f)
if hd.empty:
    st.info('Sem dados para os filtros')
    st.stop()

# ---------------------------------------------------------------- hora x dia
pico = hd.loc[hd.mortos.idxmax()]
ui.section('Hora e dia da semana', f'Mais mortes às {int(pico.hora)}h de {DIAS_LONGO[pico.dia_semana]} ({th.fmt_int(pico.mortos)} no período).')
with ui.card('Distribuição por dia e hora'):
    modo = ui.seletor(['Mortos', 'Letalidade'], 'quando_modo')
    col = 'mortos' if modo == 'Mortos' else 'letalidade'
    mat = hd.pivot(index='dia_ordem', columns='hora', values=col).reindex(columns=range(24))
    dias = hd.drop_duplicates('dia_ordem').sort_values('dia_ordem').dia_semana.str.upper().tolist()
    unid = 'mortos' if col == 'mortos' else 'mortos por 100 acidentes'
    fig = go.Figure(go.Heatmap(z=mat.values, x=[f'{h}h' for h in range(24)], y=dias, colorscale=ESCALA, xgap=3, ygap=3,
                               hovertemplate='%{y} às %{x}<br>%{z:,.1f} ' + unid + '<extra></extra>' if col == 'letalidade' else
                               '%{y} às %{x}<br>%{z:,.0f} ' + unid + '<extra></extra>',
                               colorbar=dict(title=dict(text=unid, side='right'), thickness=10, len=0.9, outlinewidth=0)))
    fig.update_layout(yaxis=dict(autorange='reversed', showgrid=False, tickfont=dict(size=11, color=th.TEXTO_2), title=None),
                      xaxis=dict(showgrid=False, side='bottom', title='Hora do dia', dtick=1, tickangle=0), margin=dict(t=8))
    ui.grafico(fig, 320)
    ui.rodape(fonte, t_hd, 'letalidade = mortos por 100 acidentes' if col == 'letalidade' else None)

# ---------------------------------------------------------------- ao longo do ano
saz, t_saz = ui.consulta(fonte, 'sazonalidade', f)
ins = ''
if not saz.empty and saz.mortos_medio.sum() > 0:
    top = saz.sort_values('mortos_medio', ascending=False).head(2).mes.astype(int).tolist()
    ins = f'Meses com mais mortes em média: {MESES[top[0] - 1]} e {MESES[top[1] - 1]}.'
ui.section('Ao longo do ano', ins)
c1, c2 = st.columns([8, 4])
with c1:
    with ui.card('Mortos por dia', 'calendário do ano escolhido'):
        anos = list(range(f.ano_fim, f.ano_ini - 1, -1))
        a, _ = st.columns([1, 5])
        ano = a.selectbox('Ano', anos, key='quando_ano', label_visibility='collapsed')
        dias_df, t_dias = ui.consulta(fonte, 'mortos_por_dia', f, int(ano))
        ini = np.datetime64(f'{ano}-01-01')
        fim = np.datetime64(f'{ano}-12-31')
        todas = np.arange(ini, fim + 1, dtype='datetime64[D]')
        s = dias_df.set_index(dias_df.data.dt.normalize()).mortos
        valores = s.reindex(todas, fill_value=0).to_numpy(dtype=float) if len(s) else np.zeros(len(todas))
        desloc = (todas[0].astype(object).weekday())  # 0 = segunda
        idx = np.arange(len(todas)) + desloc
        semana, dow = idx // 7, idx % 7
        z = np.full((7, semana.max() + 1), np.nan)
        txt = np.full(z.shape, '', dtype=object)
        z[dow, semana] = valores
        for d, w, k, v in zip(todas, semana, dow, valores):
            txt[k, w] = f'{d.astype(object):%d/%m/%Y}'
        primeiros = [(np.datetime64(f'{ano}-{m:02d}-01').astype(object), m) for m in range(1, 13)]
        marcas = [(((primeiros_d - todas[0].astype(object)).days + desloc) // 7, MESES[m - 1]) for primeiros_d, m in primeiros]
        fig = go.Figure(go.Heatmap(z=z, text=txt, x=np.arange(z.shape[1]), y=['SEG', 'TER', 'QUA', 'QUI', 'SEX', 'SÁB', 'DOM'], colorscale=ESCALA, xgap=3, ygap=3,
                                   hovertemplate='%{text}<br>%{z:,.0f} mortos<extra></extra>', showscale=False, zmin=0, hoverongaps=False))
        fig.update_layout(yaxis=dict(autorange='reversed', showgrid=False, tickfont=dict(size=10, color=th.TEXTO_2), title=None),
                          xaxis=dict(showgrid=False, tickmode='array', tickvals=[m[0] + 2 for m in marcas], ticktext=[m[1] for m in marcas], side='bottom'), margin=dict(t=8))
        fig.update_xaxes(tickfont=dict(size=10, color=th.TEXTO_2, family=th.SANS))
        ui.grafico(fig, 250)
        ui.rodape(fonte, t_dias, f'{th.fmt_int(valores.sum())} mortos em {ano}; mais escuro = mais mortes no dia')
with c2:
    with ui.card('Sazonalidade', 'média mensal de mortos no período'):
        if saz.empty:
            st.info('Sem dados para os filtros')
        else:
            maior = saz.mortos_medio.idxmax()
            cores = [th.MORTOS if i == maior else th.ÂMBAR for i in saz.index]
            fig = go.Figure(go.Barpolar(r=saz.mortos_medio, theta=[MESES[int(m) - 1] for m in saz.mes], marker=dict(color=cores, line=dict(color=th.CARD, width=1)),
                                        hovertemplate='%{theta}: %{r:,.0f} mortos por ano<extra></extra>'))
            fig.update_layout(polar=dict(bgcolor='rgba(0,0,0,0)', radialaxis=dict(gridcolor=th.BORDA, linecolor=th.BORDA, tickfont=dict(size=9, color=th.TEXTO_3, family=th.MONO),
                                                                                 angle=90, showline=False, showticklabels=False, rangemode='tozero'),
                                         angularaxis=dict(direction='clockwise', rotation=90, gridcolor=th.BORDA, linecolor=th.BORDA, tickfont=dict(size=10, color=th.TEXTO_2))),
                              margin=dict(l=24, r=24, t=16, b=16), showlegend=False)
            ui.grafico(fig, 305)
            ui.rodape(fonte, t_saz)

# ---------------------------------------------------------------- perfil horário
ph, t_ph = ui.consulta(fonte, 'perfil_horario', f)
ins = ''
if not ph.empty and ph.pct_mortos.sum() > 0 and ph.pct_multas.sum() > 0:
    noite = (ph.hora >= 18) | (ph.hora < 6)
    ins = f'Das 18h às 5h ocorrem {th.fmt_dec(ph[noite].pct_mortos.sum(), 0)}% das mortes e {th.fmt_dec(ph[noite].pct_multas.sum(), 0)}% das multas.'
ui.section('Acidentes × fiscalização por hora', ins)
with ui.card('Perfil horário (% do total do período)'):
    if ph.empty:
        st.info('Sem dados para os filtros')
    else:
        fig = go.Figure()
        for col, nome, cor, larg in (('pct_acidentes', 'Acidentes', th.TEXTO_3, 2), ('pct_mortos', 'Mortos', th.MORTOS, 2.5), ('pct_multas', 'Multas', th.MULTAS, 2.5)):
            fig.add_scatter(x=ph.hora, y=ph[col], name=nome, line=dict(color=cor, width=larg, shape='spline', smoothing=.6),
                            hovertemplate=nome + ': %{y:,.1f}%<extra></extra>')
        fig.update_layout(hovermode='x unified', yaxis=dict(ticksuffix='%', title='% do total', rangemode='tozero'),
                          xaxis=dict(title='Hora do dia', range=[-0.6, 23.3], tickmode='array', tickvals=list(range(0, 24, 2)), ticktext=[f'{h}h' for h in range(0, 24, 2)]))
        ui.grafico(fig, 330)
        ui.rodape(fonte, t_ph, 'multas sem hora registrada ficam de fora; a causa filtra só acidentes e mortos')
