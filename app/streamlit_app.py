import streamlit as st

st.set_page_config(page_title='Acidentes em rodovias federais', layout='wide')
st.title('Acidentes em rodovias federais - Painel')
st.markdown(
    'Acidentes da PRF (2007-2025) e multas de fiscalização, servidos por dois bancos com as mesmas consultas: '
    '**PostgreSQL** (papel do Supabase) e **MongoDB** (papel do Atlas). Escolha a fonte e os filtros na barra lateral.\n\n'
    '- **Visão geral**: indicadores e série mensal\n'
    '- **Análises**: mapas por UF e município, fiscalização x mortes e multas por grupo\n'
    '- **Desempenho**: tempos de carga e tamanhos medidos nos experimentos')
