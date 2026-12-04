import re

import plotly.graph_objects as go
import streamlit as st

import theme as th
import ui

ui.page_header('Quem e com o quê', 'Perfil das vítimas, veículos envolvidos e combinações de causa e tipo de acidente.')
fonte, f = ui.sidebar('causa')

NI = 'Não informado'


def hbar(rotulos, valores, textos, cores, altura, hover, margem_dir=60):
    fig = go.Figure(go.Bar(x=valores, y=rotulos, orientation='h', marker=dict(color=cores, cornerradius=4), text=textos, textposition='outside',
                           textfont=dict(color=th.TEXTO_2, family=th.MONO, size=11), hovertemplate=hover + '<extra></extra>', cliponaxis=False))
    fig.update_layout(showlegend=False, xaxis=dict(visible=False), yaxis=dict(autorange='reversed', type='category', tickfont=dict(color=th.TEXTO, size=12, family=th.SANS), title=None),
                      margin=dict(r=margem_dir, t=8), bargap=0.35)
    return fig


# ---------------------------------------------------------------- vítimas
pir, t_pir = ui.consulta(fonte, 'piramide', f)
env, t_env = ui.consulta(fonte, 'tipo_envolvido', f)
if pir.empty and env.empty:
    st.info('Sem dados para os filtros')
    st.stop()

sexo_ok = pir[pir.sexo.isin(['Masculino', 'Feminino'])]
ins = ''
if sexo_ok.mortos.sum() > 0:
    h = sexo_ok[sexo_ok.sexo == 'Masculino'].mortos.sum()
    ins = f'Homens são {th.fmt_dec(100 * h / sexo_ok.mortos.sum(), 0)}% dos mortos com sexo informado.'
ui.section('Vítimas', ins)
c1, c2 = st.columns([8, 4])
with c1:
    with ui.card('Pirâmide etária dos mortos', 'por sexo e faixa etária'):
        d = sexo_ok[sexo_ok.faixa_etaria != NI]
        if d.empty:
            st.info('Sem dados para os filtros')
        else:
            faixas = sorted(d.faixa_etaria.unique(), key=lambda x: int(re.match(r'\d+', x).group()))
            m = d[d.sexo == 'Masculino'].set_index('faixa_etaria').mortos.reindex(faixas).fillna(0)
            fem = d[d.sexo == 'Feminino'].set_index('faixa_etaria').mortos.reindex(faixas).fillna(0)
            lim = max(m.max(), fem.max())
            bruto = max(lim, 1) / 3
            base = 10 ** (len(str(int(bruto))) - 1)
            passo = next(k * base for k in (1, 2, 5, 10) if k * base >= bruto)
            n = int(lim // passo) + 1
            marcas = [k * passo for k in range(-n, n + 1)]
            fig = go.Figure()
            fig.add_bar(y=faixas, x=-m, orientation='h', name='Masculino', marker=dict(color=th.MORTOS, cornerradius=4), customdata=m,
                        hovertemplate='Masculino, %{y}: %{customdata:,.0f} mortos<extra></extra>')
            fig.add_bar(y=faixas, x=fem, orientation='h', name='Feminino', marker=dict(color=th.ÂMBAR, cornerradius=4),
                        hovertemplate='Feminino, %{y}: %{x:,.0f} mortos<extra></extra>')
            fig.update_layout(barmode='overlay', bargap=0.25, yaxis=dict(type='category', title='Faixa etária (anos)', tickfont=dict(color=th.TEXTO, size=11)),
                              xaxis=dict(title='Mortos', range=[-lim * 1.08, lim * 1.08], tickvals=marcas, ticktext=[th.fmt_int(abs(x)) for x in marcas], showgrid=True, zeroline=True), margin=dict(t=24))
            ui.grafico(fig, 340)
            ni = pir[(pir.sexo == NI) | (pir.faixa_etaria == NI)].mortos.sum()
            ui.rodape(fonte, t_pir, f'{th.fmt_int(ni)} mortos sem sexo ou idade informados ficam de fora' if ni else None)
with c2:
    with ui.card('Tipo de envolvido'):
        medida = ui.seletor(['Pessoas', 'Mortos'], 'quem_envolvido')
        col = medida.lower()
        d = env[env[col] > 0].sort_values(col, ascending=False)
        if d.empty:
            st.info('Sem dados para os filtros')
        else:
            top = d.head(5)
            outros = d[col].iloc[5:].sum()
            rot = top.tipo_envolvido.tolist() + (['Outros'] if outros else [])
            val = top[col].tolist() + ([outros] if outros else [])
            tot = sum(val)
            cores = [th.MORTOS if col == 'mortos' else th.MULTAS_CLARO] * len(top) + ([th.NEUTRO] if outros else [])
            ui.grafico(hbar(rot, val, [f'{th.fmt_dec(100 * v / tot, 1)}%' for v in val], cores, 290, '%{y}: %{x:,.0f} ' + col), 290)
            ui.rodape(fonte, t_env)

# ---------------------------------------------------------------- veículos
vei, t_vei = ui.consulta(fonte, 'veiculos', f)
vei = vei[(vei.veiculo_grupo != NI) & (vei.pessoas > 0)]
ins = ''
if {'Motocicleta', 'Automóvel'} <= set(vei.veiculo_grupo) and vei.set_index('veiculo_grupo').letalidade['Automóvel'] > 0:
    lt = vei.set_index('veiculo_grupo').letalidade
    ins = f'Motocicleta: {th.fmt_dec(lt["Motocicleta"], 1)} mortos por 100 pessoas, {th.fmt_dec(lt["Motocicleta"] / lt["Automóvel"], 1)}× a do automóvel.'
ui.section('Veículos', ins)
with ui.card('Veículos envolvidos'):
    modo = ui.seletor(['Mortos', 'Letalidade'], 'quem_veiculo')
    if vei.empty:
        st.info('Sem dados para os filtros')
    else:
        col = 'mortos' if modo == 'Mortos' else 'letalidade'
        d = vei.sort_values(col, ascending=False)
        cores = [th.MORTOS if v == 'Motocicleta' else th.NEUTRO for v in d.veiculo_grupo]
        if col == 'mortos':
            textos, hover = [th.fmt_int(v) for v in d.mortos], '%{y}: %{x:,.0f} mortos'
        else:
            textos, hover = [th.fmt_dec(v, 1) for v in d.letalidade], '%{y}: %{x:,.1f} mortos por 100 pessoas'
        ui.grafico(hbar(d.veiculo_grupo, d[col], textos, cores, 320, hover), 320)
        ui.rodape(fonte, t_vei, 'letalidade = mortos por 100 pessoas envolvidas; "Não informado" fica de fora' if col == 'letalidade' else '"Não informado" fica de fora')

# ---------------------------------------------------------------- causa -> tipo
ct, t_ct = ui.consulta(fonte, 'causa_tipo', f)
ct = ct[ct.mortos > 0]
if not ct.empty:
    # legibilidade: 6 causas com mais mortos (o resto vira "Demais causas") e, dentro de cada uma, os 5 tipos com mais mortos no total (o resto "Outros tipos")
    top_c = ct.groupby('causa_grupo').mortos.sum().nlargest(6).index
    top_t = ct.groupby('tipo_acidente_grupo').mortos.sum().nlargest(5).index
    ct_g = ct.assign(causa_grupo=ct.causa_grupo.where(ct.causa_grupo.isin(top_c), 'Demais causas'),
                     tipo_acidente_grupo=ct.tipo_acidente_grupo.where(ct.tipo_acidente_grupo.isin(top_t), 'Outros tipos'))
    ct_g = ct_g.groupby(['causa_grupo', 'tipo_acidente_grupo'], as_index=False).mortos.sum()
else:
    ct_g = ct
inf = ct[ct.causa_grupo != 'Outras']  # "Outras" não diz nada como causa; fica fora do ranking
ins = ''
if not inf.empty:
    p = inf.sort_values('mortos', ascending=False).iloc[0]
    ins = f'Combinação mais letal: {p.causa_grupo} → {p.tipo_acidente_grupo} ({th.fmt_dec(100 * p.mortos / ct.mortos.sum(), 0)}% dos mortos).'
ui.section('Causas e tipos de acidente', ins)
c1, c2 = st.columns([8, 4])
with c1:
    with ui.card('Causa (grupo) → tipo de acidente', 'mortos'):
        forma = ui.seletor(['Sunburst', 'Treemap'], 'quem_forma')
        if ct.empty:
            st.info('Sem dados para os filtros')
        else:
            causas = ct_g.groupby('causa_grupo').mortos.sum().sort_values(ascending=False)
            paleta = th.CORES[:4] + ['#a78bfa', '#b8611a', th.PARANA]
            cor_causa = {c: (paleta[i] if i < 6 and c != 'Demais causas' else th.NEUTRO) for i, c in enumerate(causas.index)}
            ids = causas.index.tolist() + [f'{r.causa_grupo}|{r.tipo_acidente_grupo}' for r in ct_g.itertuples()]
            labels = causas.index.tolist() + ct_g.tipo_acidente_grupo.tolist()
            parents = [''] * len(causas) + ct_g.causa_grupo.tolist()
            values = causas.tolist() + ct_g.mortos.tolist()
            cores = [cor_causa[c] for c in causas.index] + [cor_causa[c] for c in ct_g.causa_grupo]
            kw = dict(ids=ids, labels=labels, parents=parents, values=values, branchvalues='total', marker=dict(colors=cores, line=dict(color=th.CARD, width=1.5)),
                      hovertemplate='%{label}<br>%{value:,.0f} mortos (%{percentRoot:.1%} do total)<extra></extra>', textfont=dict(family=th.SANS, size=11, color=th.TEXTO))
            if forma == 'Sunburst':
                fig = go.Figure(go.Sunburst(insidetextorientation='radial', **kw))
            else:
                fig = go.Figure(go.Treemap(pathbar=dict(visible=False), tiling=dict(pad=2), **kw))
            fig.update_layout(margin=dict(l=0, r=0, t=8, b=0))
            ui.grafico(fig, 460)
            ui.rodape(fonte, t_ct, '6 causas e 5 tipos com mais mortos, o resto agrupado; clique para ampliar')
with c2:
    with ui.card('Top 5 combinações letais'):
        if inf.empty:
            st.info('Sem dados para os filtros')
        else:
            top = inf.sort_values('mortos', ascending=False).head(5)
            tot = ct.mortos.sum()
            linhas = ''.join(
                f'<div style="display:flex;justify-content:space-between;align-items:flex-start;padding:12px 0;border-bottom:1px solid {th.BORDA}">'
                f'<div><div style="font-size:14px;color:{th.TEXTO}">{ui._esc(r.causa_grupo)}</div>'
                f'<div style="font-size:11px;color:{th.TEXTO_2};margin-top:2px">↳ {ui._esc(r.tipo_acidente_grupo)}</div></div>'
                f'<div style="text-align:right;font-family:var(--mono)"><div style="font-size:14px;color:{th.MORTOS if i == 0 else th.TEXTO}">{th.fmt_dec(100 * r.mortos / tot, 1)}%</div>'
                f'<div style="font-size:11px;color:{th.TEXTO_3}">{th.fmt_int(r.mortos)}</div></div></div>' for i, r in enumerate(top.itertuples()))
            st.html(f'<div style="margin-top:4px">{linhas}</div>')
            ui.rodape(fonte, t_ct, 'participação no total de mortos; exclui a causa "Outras"')
