import streamlit as st

import ui

st.set_page_config(page_title='Observatório das BRs', page_icon=':material/route:', layout='wide')

# menu próprio (st.page_link) abaixo da marca, na ordem dos rascunhos; a navegação nativa fica oculta
paginas = [
    st.Page('pages/1_Visao_geral.py', title='Visão geral', icon=':material/dashboard:', default=True),
    st.Page('pages/2_Quando.py', title='Quando acontece', icon=':material/schedule:'),
    st.Page('pages/3_Quem.py', title='Quem e com o quê', icon=':material/groups:'),
    st.Page('pages/4_Onde.py', title='Onde', icon=':material/map:'),
    st.Page('pages/5_Fiscalizacao.py', title='Fiscalização × acidentes', icon=':material/speed:'),
    st.Page('pages/6_Desempenho.py', title='Desempenho', icon=':material/memory:'),
]
pg = st.navigation(paginas, position='hidden')
ui.shell(paginas)
pg.run()
