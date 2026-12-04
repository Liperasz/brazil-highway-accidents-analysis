import pandas as pd
import plotly.express as px
import streamlit as st

import ui

st.title('Desempenho')
st.caption('Medidas dos experimentos (benchmarks/resultados.csv) e tamanhos dos bancos (warehouse/sizes.csv); lidas dos arquivos, sem consultar os bancos.')

res = pd.read_csv(ui.ROOT / 'benchmarks' / 'resultados.csv')
if res.empty:
    st.info('Sem dados para os filtros')
else:
    # genérico: uma aba por experimento presente no arquivo; experimentos novos aparecem sozinhos
    exps = list(dict.fromkeys(res.experimento))
    for aba, exp in zip(st.tabs(exps), exps):
        with aba:
            d = res[res.experimento == exp]
            if 'observacao' in d:
                # a observação de aquecimento começa com "aquecimento; ..."; "contains" pegaria linhas do mongo que citam "aquecimento descartado"
                d = d[~d.observacao.fillna('').astype(str).str.startswith('aquecimento')]
            g = d.groupby(['tecnologia', 'formato', 'consulta'], as_index=False).agg(tempo_s=('tempo_s', 'mean'), execucoes=('tempo_s', 'size'),
                                                                                 linhas=('linhas_resultado', 'max'))
            g['rotulo'] = g.consulta.str.slice(0, 60)
            st.plotly_chart(px.bar(g, y='rotulo', x='tempo_s', color='tecnologia', orientation='h', log_x=True, hover_data=['formato', 'execucoes', 'linhas'],
                                   labels={'tempo_s': 'Tempo médio (s, escala log)', 'rotulo': ''}, title=f'Experimento {exp}: tempo médio por item'),
                            width='stretch')
            if exp == 'L2':
                st.caption('Atenção: as linhas de carga do MongoDB (acidentes_pessoas e infracoes) somam o tempo dos arquivos em 3 processos paralelos, ou seja, tempo de processo e não duração. O tempo de relógio da carga completa foi de 679 s, mais 901 s de índices.')
            st.dataframe(g.drop(columns='rotulo').round(2), width='stretch', hide_index=True)

st.subheader('Tamanho dos bancos')
tam = pd.read_csv(ui.ROOT / 'warehouse' / 'sizes.csv')
tam = tam[tam.tamanho_mb > 0]
st.plotly_chart(px.bar(tam, y='objeto', x='tamanho_mb', color='tecnologia', orientation='h', log_x=True, height=max(400, 22 * len(tam)),
                       labels={'tamanho_mb': 'Tamanho (MB, escala log)', 'objeto': ''}), width='stretch')
