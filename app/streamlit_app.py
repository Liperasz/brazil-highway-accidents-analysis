import streamlit as st

st.set_page_config(page_title='Acidentes em rodovias federais', layout='wide')

# menu da barra lateral: títulos com acento e sem a entrada do próprio script
paginas = [
    st.Page('pages/1_Visao_geral.py', title='Visão geral', icon=':material/dashboard:', default=True),
    st.Page('pages/2_Analises.py', title='Análises', icon=':material/analytics:'),
    st.Page('pages/3_Desempenho.py', title='Desempenho', icon=':material/speed:'),
]
st.navigation(paginas).run()
