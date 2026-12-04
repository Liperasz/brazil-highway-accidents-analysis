# peças comuns do painel: conexões (cache_resource), consultas (cache_data), barra lateral e rodapé de fonte/tempo
import os
from urllib.parse import quote_plus
from pathlib import Path

import pymongo
import psycopg
import streamlit as st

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
def consultar(fonte, metodo, ano_ini, ano_fim, ufs, categoria):
    """Resultado e segundos de uma consulta; a chave do cache inclui fonte e todos os filtros."""
    return getattr(backend(fonte), metodo)(Filters(ano_ini, ano_fim, ufs, categoria))


@st.cache_data(ttl=3600)
def opcoes(fonte):
    return backend(fonte).opcoes()[0]


def rodape(fonte, segundos):
    st.caption(f'Fonte: {fonte} | consulta em {segundos:.2f} s (resultados em cache por 10 min)')


def sidebar(categoria=None):
    """Barra lateral: fonte, período, região, UF e categoria. categoria = 'causa' | 'infracao' | None."""
    st.sidebar.header('Filtros')
    fonte = st.sidebar.radio('Fonte de dados', FONTES, key='fonte', help='Mesmas consultas sobre o PostgreSQL ou o MongoDB')
    op = opcoes(fonte)
    ano_ini, ano_fim = st.sidebar.slider('Período (anos)', op['ano_ini'], op['ano_fim'], (op['ano_ini'], op['ano_fim']), key='periodo')
    regioes = sorted(op['ufs'].regiao.dropna().unique())
    regs = st.sidebar.multiselect('Região', regioes, key='regioes')
    candidatas = op['ufs'][op['ufs'].regiao.isin(regs)].uf.tolist() if regs else op['ufs'].uf.tolist()
    ufs = st.sidebar.multiselect('UF', candidatas, key='ufs', help='Vazio = todas as UFs das regiões escolhidas')
    ufs = tuple(ufs) if ufs else (tuple(candidatas) if regs else ())
    cat = None
    if categoria:
        rotulo, lista = ('Causa do acidente (grupo)', op['causas']) if categoria == 'causa' else ('Grupo de infração', op['infracoes'])
        escolha = st.sidebar.selectbox(rotulo, [TODAS] + lista, key=f'cat_{categoria}')
        cat = None if escolha == TODAS else escolha
    return fonte, Filters(ano_ini, ano_fim, ufs, cat)


def consulta(fonte, metodo, f):
    return consultar(fonte, metodo, f.ano_ini, f.ano_fim, f.ufs, f.categoria)
