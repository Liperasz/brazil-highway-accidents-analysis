# peças comuns do painel: conexões (cache_resource), consultas (cache_data), tema (CSS), casca (marca + menu), filtros da
# barra lateral, cartões, KPIs, cabeçalho de página com o tempo das consultas e rodapé de fonte/tempo
import html
import os
from contextlib import contextmanager
from urllib.parse import quote_plus
from pathlib import Path

import pymongo
import psycopg
import streamlit as st

import theme as th
from backends import Filters, MongoBackend, PostgresBackend

ROOT = Path(__file__).resolve().parent.parent
FONTES = ['PostgreSQL', 'MongoDB']
TODAS = 'Todas'


def _segredo(secao, chave, padrao=None):
    try:
        return st.secrets[secao][chave]
    except (KeyError, FileNotFoundError):
        return padrao


@st.cache_resource(validate=lambda c: not c.closed)
def _pg():
    # variáveis de ambiente (docker compose: host "postgres") têm prioridade sobre o secrets.toml (host local: localhost)
    return psycopg.connect(
        host=os.environ.get('PG_HOST') or _segredo('postgres', 'host', 'localhost'),
        port=int(os.environ.get('PG_PORT') or _segredo('postgres', 'port', 5432)),
        dbname=os.environ.get('PG_DB') or _segredo('postgres', 'dbname', 'prf'),
        user=os.environ.get('PG_READER_USER') or _segredo('postgres', 'user'),
        password=os.environ.get('PG_READER_PASSWORD') or _segredo('postgres', 'password'),
        autocommit=True, connect_timeout=10)


@st.cache_resource
def _mongo():
    uri = os.environ.get('MONGO_URI_READER')
    if not uri:
        m = st.secrets['mongo']
        uri = f"mongodb://{quote_plus(m['user'])}:{quote_plus(m['password'])}@{m.get('host', 'localhost')}:{m.get('port', 27017)}/{m.get('db', 'dw_acidentes_prf')}"
    return pymongo.MongoClient(uri, serverSelectionTimeoutMS=10000)['dw_acidentes_prf']


def backend(fonte):
    return PostgresBackend(_pg()) if fonte == 'PostgreSQL' else MongoBackend(_mongo())


@st.cache_data(ttl=600, show_spinner='Consultando...')
def consultar(fonte, metodo, ano_ini, ano_fim, ufs, categoria, extra=()):
    """Resultado e segundos de uma consulta; a chave do cache inclui fonte, filtros e argumentos extras do método (ano, br, n...)."""
    return getattr(backend(fonte), metodo)(Filters(ano_ini, ano_fim, ufs, categoria), *extra)


@st.cache_data(ttl=3600)
def opcoes(fonte):
    return backend(fonte).opcoes()[0]


# ------------------------------------------------------------------ CSS
# chaves dos filtros da barra lateral: mantidas vivas em todas as páginas (inclusive nas que não os desenham)
CHAVES_FILTROS = ['fonte', 'periodo', 'regioes', 'ufs', 'cat_causa', 'cat_infracao']

CSS = f"""
<style>
:root {{ --bg:{th.BG}; --card:{th.CARD}; --borda:{th.BORDA}; --borda2:{th.BORDA_HOVER}; --t1:{th.TEXTO}; --t2:{th.TEXTO_2}; --t3:{th.TEXTO_3};
        --mono:{th.MONO}; }}
/* cromo do Streamlit que destoa; o controle de recolher a barra lateral continua */
#MainMenu, footer, [data-testid="stDecoration"], [data-testid="stMainMenu"], .stAppDeployButton, [data-testid="stStatusWidget"] {{ display:none !important; }}
[data-testid="stHeader"] {{ background:transparent; }}
.block-container {{ max-width:1500px; padding:2rem 2.5rem 4rem; }}
@keyframes sobe {{ from {{ opacity:0; transform:translateY(6px); }} to {{ opacity:1; transform:none; }} }}

/* barra lateral */
[data-testid="stSidebar"] {{ border-right:1px solid var(--borda); }}
[data-testid="stSidebar"] [data-testid="stSidebarContent"] {{ padding-top:0; }}
[data-testid="stSidebarHeader"] {{ display:none; }}
[data-testid="stSidebar"] .block-container {{ padding:0; }}
.marca {{ padding:1.5rem 0.25rem 1rem; border-bottom:1px solid var(--borda); margin-bottom:0.75rem; }}
.marca .linha {{ display:flex; align-items:center; gap:12px; margin-bottom:8px; }}
.marca .icone {{ width:32px; height:32px; border-radius:8px; background:var(--borda); display:flex; align-items:center; justify-content:center; }}
.marca .icone span {{ font-family:'Material Symbols Rounded'; font-size:20px; color:var(--t1); }}
.marca .nome {{ font-size:18px; font-weight:700; letter-spacing:-0.01em; color:var(--t1); }}
.marca .sub {{ font-size:11px; letter-spacing:.1em; text-transform:uppercase; font-weight:500; color:var(--t2); }}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] {{ padding:0.5rem 0.75rem; border-radius:10px; color:var(--t2); }}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:hover {{ background:var(--card); color:var(--t1); }}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"][aria-current="page"] {{ background:var(--borda); color:var(--t1); font-weight:600; }}
.filtros-t {{ font-size:12px; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:var(--t2); margin:1.25rem 0 0.25rem; padding-top:1rem; border-top:1px solid var(--borda); }}
[data-testid="stSidebar"] label p, [data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {{ font-size:13px; color:var(--t2); }}
[data-testid="stSidebar"] [data-testid="stSlider"] [data-testid="stSliderThumbValue"], [data-testid="stSidebar"] [data-testid="stTickBarMin"],
[data-testid="stSidebar"] [data-testid="stTickBarMax"] {{ font-family:var(--mono); font-size:12px; }}

/* cartões = st.container(border=True) */
[class*="st-key-card_"] {{ background:var(--card); border:1px solid var(--borda) !important; border-radius:14px !important;
    box-shadow:inset 0 1px 2px rgba(0,0,0,.25); padding:0.5rem 0.75rem; transition:border-color .15s; animation:sobe .35s ease-out both; }}
[class*="st-key-card_"]:hover {{ border-color:var(--borda2) !important; }}
[class*="st-key-card_"] [class*="st-key-card_"] {{ box-shadow:none; animation:none; background:transparent; }}
.card-t {{ font-size:16px; font-weight:600; color:var(--t1); line-height:1.3; }}
.card-s {{ font-size:11px; letter-spacing:.08em; text-transform:uppercase; color:var(--t2); margin-top:2px; }}

/* cabeçalho da página */
.pg-cab {{ display:flex; justify-content:space-between; align-items:flex-end; gap:24px; margin-bottom:1.25rem; }}
.pg-cab h1 {{ font-size:28px; font-weight:700; color:var(--t1); line-height:1.2; margin:0; padding:0; }}
.pg-cab p {{ font-size:14px; color:var(--t2); margin:4px 0 0; }}
.pg-pill {{ display:inline-flex; align-items:center; gap:8px; padding:6px 12px; background:var(--card); border:1px solid var(--borda); border-radius:999px;
    font-family:var(--mono); font-size:12px; color:var(--t2); white-space:nowrap; }}
.pg-pill i {{ width:8px; height:8px; border-radius:50%; display:inline-block; }}
.pg-nota {{ font-size:10px; color:var(--t3); text-align:right; margin-top:4px; padding-right:8px; }}

/* seção: título em caixa alta + frase de destaque */
.sec {{ display:flex; justify-content:space-between; align-items:baseline; gap:24px; margin:1.75rem 0 0.5rem; flex-wrap:wrap; }}
.sec .t {{ font-size:14px; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:var(--t2); }}
.sec .i {{ font-size:13px; color:var(--t2); }}

/* KPI */
.kpi {{ container-type:inline-size; background:var(--card); border:1px solid var(--borda); border-radius:14px; padding:16px; height:136px; box-sizing:border-box;
    box-shadow:inset 0 1px 2px rgba(0,0,0,.25); transition:border-color .15s; animation:sobe .35s ease-out both; }}
.kpi:hover {{ border-color:var(--borda2); }}
.kpi .l {{ font-size:11px; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:var(--t2); margin-bottom:10px;
    white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.kpi .v {{ font-family:var(--mono); font-weight:700; font-size:clamp(18px, 13cqw, 32px); line-height:1.05; color:var(--t1); white-space:nowrap; }}
.kpi .v small {{ font-size:.5em; color:var(--t2); font-weight:400; margin-left:4px; }}
.kpi .ref {{ font-family:var(--mono); font-size:12px; color:var(--t3); margin-top:6px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.kpi .r {{ display:flex; justify-content:space-between; align-items:flex-end; margin-top:10px; gap:8px; min-height:22px; }}
.kpi .sp {{ display:flex; align-items:flex-end; gap:2px; height:22px; }}
.kpi .sp i {{ display:block; width:5px; border-radius:1px; }}
.kpi .b {{ font-family:var(--mono); font-size:10px; padding:2px 6px; border-radius:4px; border:1px solid transparent; white-space:nowrap; }}
.kpi svg {{ display:block; flex:0 0 auto; }}

/* rodapé de fonte */
.fonte {{ font-family:var(--mono); font-size:11px; color:var(--t3); text-align:right; border-top:1px solid var(--borda); padding-top:8px; margin-top:8px; }}
.fonte.sem-linha {{ border:0; padding-top:0; }}

/* controles segmentados e abas */
button[data-variant="segmented_control"] {{ font-size:12px; font-weight:500 !important; background:transparent !important; border-color:var(--borda) !important; color:var(--t2) !important; }}
button[data-variant="segmented_control"] * {{ color:inherit !important; }}
button[data-variant="segmented_control"][data-selected="true"] {{ background:var(--borda) !important; border-color:var(--borda2) !important; color:var(--t1) !important; }}
[data-testid="stTabs"] [data-baseweb="tab-list"] {{ gap:4px; background:var(--bg); border:1px solid var(--borda); border-radius:10px; padding:4px; width:fit-content; }}
[data-testid="stTabs"] [data-baseweb="tab"] {{ height:32px; padding:0 14px; border-radius:7px; font-size:13px; }}
[data-testid="stTabs"] [aria-selected="true"] {{ background:var(--borda); color:var(--t1); }}
[data-testid="stTabs"] [data-baseweb="tab-highlight"], [data-testid="stTabs"] [data-baseweb="tab-border"] {{ display:none; }}
[data-testid="stPlotlyChart"] {{ background:transparent; }}
</style>
"""


def css():
    st.html(CSS)


def _esc(x):
    return html.escape(str(x))


# ------------------------------------------------------------------ casca: marca, menu, filtros
def shell(paginas):
    """Chamada uma vez por execução pelo streamlit_app.py: CSS, mantém os filtros vivos, marca e menu (st.page_link) na barra lateral."""
    css()
    for k in CHAVES_FILTROS:
        if k in st.session_state:
            st.session_state[k] = st.session_state[k]  # widget não desenhado nesta página não perde o valor
    with st.sidebar:
        st.html('<div class="marca"><div class="linha"><div class="icone"><span>route</span></div><div class="nome">Observatório das BRs</div></div>'
                '<div class="sub">PRF · acidentes e multas 2007–2025</div></div>')
        for p in paginas:
            st.page_link(p)


def sem_filtros(msg='Os filtros não se aplicam a esta página.'):
    st.sidebar.html('<div class="filtros-t">Filtros</div>')
    st.sidebar.caption(msg)


def seletor(opcoes, key, padrao=None, rotulo='', largura='content'):
    """Controle segmentado de uma opção só; nunca devolve None (clicar na opção ativa não desmarca)."""
    padrao = padrao if padrao is not None else opcoes[0]
    if st.session_state.get(key) is None:
        st.session_state[key] = padrao
    v = st.segmented_control(rotulo or key, opcoes, key=key, selection_mode='single', label_visibility='collapsed' if not rotulo else 'visible',
                             width=largura)
    return v if v is not None else padrao


def sidebar(categoria=None):
    """Barra lateral: fonte, período, região, UF e categoria. categoria = 'causa' | 'infracao' | None."""
    st.sidebar.html('<div class="filtros-t">Filtros</div>')
    with st.sidebar:
        fonte = seletor(FONTES, 'fonte', rotulo='Fonte de dados', largura='stretch')
    op = opcoes(fonte)
    ano_ini, ano_fim = st.sidebar.slider('Período (anos)', op['ano_ini'], op['ano_fim'], (op['ano_ini'], op['ano_fim']), key='periodo')
    regioes = sorted(op['ufs'].regiao.dropna().unique())
    regs = st.sidebar.multiselect('Região', regioes, key='regioes', placeholder='Selecionar opções')
    candidatas = op['ufs'][op['ufs'].regiao.isin(regs)].uf.tolist() if regs else op['ufs'].uf.tolist()
    ufs = st.sidebar.multiselect('UF', candidatas, key='ufs', placeholder='Todas', help='Vazio = todas as UFs das regiões escolhidas')
    ufs = tuple(ufs) if ufs else (tuple(candidatas) if regs else ())
    cat = None
    if categoria:
        rotulo, lista = ('Causa (grupo)', op['causas']) if categoria == 'causa' else ('Grupo de infração', op['infracoes'])
        escolha = st.sidebar.selectbox(rotulo, [TODAS] + lista, key=f'cat_{categoria}')
        cat = None if escolha == TODAS else escolha
    return fonte, Filters(ano_ini, ano_fim, ufs, cat)


# ------------------------------------------------------------------ consultas com cronômetro da página
def _tempos():
    return st.session_state.setdefault('_consultas', [])


def consulta(fonte, metodo, f, *extra):
    """Executa (com cache) e registra o tempo da consulta para o selo do cabeçalho da página; extra = argumentos além dos filtros
    (ex.: ano em mortos_por_dia, br em perfil_br, n em top_enquadramentos)."""
    r, seg = consultar(fonte, metodo, f.ano_ini, f.ano_fim, f.ufs, f.categoria, extra)
    _tempos().append((metodo, seg))
    _desenhar_cabecalho(fonte)
    return r, seg


def _desenhar_cabecalho(fonte=None):
    h = st.session_state.get('_cab')
    if not h:
        return
    slot, titulo, sub, pill = h
    if pill is None:
        t = _tempos()
        n, total = len(t), sum(s for _, s in t)
        cor = th.TECNOLOGIA.get(fonte, th.MULTAS_CLARO)
        txt = f'{fonte} · {n} consulta{"s" if n != 1 else ""} · {th.fmt_seg(total)}' if n else ''
        pill = (cor, txt, None) if txt else None
    direita = ''
    if pill:
        cor, txt, nota = pill
        direita = f'<div><span class="pg-pill"><i style="background:{cor}"></i>{_esc(txt)}</span>' + (f'<div class="pg-nota">{_esc(nota)}</div>' if nota else '') + '</div>'
    slot.html(f'<div class="pg-cab"><div><h1>{_esc(titulo)}</h1><p>{_esc(sub)}</p></div>{direita}</div>')


def page_header(titulo, subtitulo, pill=None):
    """Título + subtítulo + selo à direita. pill=None: selo automático 'Fonte · N consultas · tempo total' (atualizado a cada ui.consulta);
    pill=(cor, texto, nota) fixa o selo (ex.: página que lê arquivos)."""
    st.session_state['_consultas'] = []
    st.session_state['_ncards'] = 0
    slot = st.empty()
    st.session_state['_cab'] = (slot, titulo, subtitulo, pill)
    _desenhar_cabecalho()


def section(titulo, insight=None):
    """Título de seção em caixa alta + frase de destaque (o que o gráfico mostra) à direita."""
    st.html(f'<div class="sec"><span class="t">{_esc(titulo)}</span>' + (f'<span class="i">{_esc(insight)}</span>' if insight else '') + '</div>')


@contextmanager
def card(titulo=None, sub=None):
    """Cartão (container com borda estilizado) com título opcional e subtítulo em caixa alta."""
    n = st.session_state['_ncards'] = st.session_state.get('_ncards', 0) + 1
    with st.container(border=True, key=f'card_{n}'):
        if titulo:
            st.html(f'<div class="card-t">{_esc(titulo)}</div>' + (f'<div class="card-s">{_esc(sub)}</div>' if sub else ''))
        yield


def rodape(fonte, segundos=None, extra=None):
    """Legenda mono do cartão: 'Fonte: PostgreSQL · consulta em 0,12 s'. Sem segundos, só a fonte (ex.: arquivo de resultados)."""
    txt = f'Fonte: {fonte}' + (f' · consulta em {th.fmt_seg(segundos)}' if segundos is not None else '') + (f' · {extra}' if extra else '')
    st.html(f'<div class="fonte">{_esc(txt)}</div>')


def grafico(fig, altura=320, key=None, **kw):
    """st.plotly_chart sem barra de ferramentas e com o template do painel (theme=None evita o tema claro do Streamlit)."""
    fig.update_layout(height=altura)
    return st.plotly_chart(fig, width='stretch', theme=None, key=key, config={'displayModeBar': False}, **kw)


def _sparkline(serie, cor):
    """Mini barras (divs; o st.html remove <svg>), a última em destaque, como nos rascunhos."""
    v = [x for x in serie if x is not None][-12:]
    if len(v) < 2:
        return ''
    lo, hi = min(v), max(v)
    barras = ''.join(f'<i style="height:{4 + 18 * ((x - lo) / (hi - lo) if hi > lo else 0.5):.0f}px;background:{cor if k == len(v) - 1 else th.NEUTRO}"></i>'
                     for k, x in enumerate(v))
    return f'<div class="sp">{barras}</div>'


def kpi(label, valor, delta=None, serie=None, cor=None, bom='baixo', unidade='', ref=None, selo=None):
    """Cartão KPI. valor já formatado (th.fmt_compacto etc.); delta = variação % contra o ano anterior (badge verde/vermelho conforme
    bom='baixo' (queda é boa, ex.: mortos) ou 'alto'); serie = lista para o mini gráfico; ref = texto 'vs 575,7 s'; selo = (texto, cor) no lugar do delta."""
    cor = cor or th.TEXTO
    badge = ''
    if delta is not None:
        bom_ = (delta <= 0) if bom == 'baixo' else (delta >= 0)
        c = th.POSITIVO if bom_ else th.NEGATIVO
        if abs(delta) < 0.05:
            c = th.TEXTO_2
        seta = '▲' if delta > 0 else '▼' if delta < 0 else '–'
        badge = f'<span class="b" style="color:{c};background:{c}1a;border-color:{c}33">{seta} {th.fmt_dec(abs(delta), 1)}%</span>'
    elif selo:
        badge = f'<span class="b" style="color:{selo[1]};background:{selo[1]}1a;border-color:{selo[1]}33">{_esc(selo[0])}</span>'
    st.html(f'<div class="kpi"><div class="l" title="{_esc(label)}">{_esc(label)}</div>'
            f'<div class="v" style="color:{cor}">{_esc(valor)}' + (f'<small>{_esc(unidade)}</small>' if unidade else '') + '</div>'
            + (f'<div class="ref">{_esc(ref)}</div>' if ref else '') +
            f'<div class="r">{badge}{_sparkline(serie, cor if cor != th.TEXTO else th.TEXTO_2) if serie else ""}</div></div>')
