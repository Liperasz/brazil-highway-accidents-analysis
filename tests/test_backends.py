# testes do painel: construção dos filtros (puros) e equivalência PostgreSQL x MongoDB (marcados db; pulados sem banco)
import os
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'app'))

from backends import Filters, MongoBackend, PostgresBackend, build_match, build_where  # noqa: E402


def test_filters_to_sql_where():
    f = Filters(2020, 2023, ['PR', 'SC'], 'Velocidade')
    assert build_where(f) == ('WHERE ano BETWEEN %(ano_ini)s AND %(ano_fim)s AND uf = ANY(%(ufs)s)',
                              {'ano_ini': 2020, 'ano_fim': 2023, 'ufs': ['PR', 'SC']})
    assert build_where(f, 'f.ano', 'l.uf', 'c.causa_grupo') == (
        'WHERE f.ano BETWEEN %(ano_ini)s AND %(ano_fim)s AND l.uf = ANY(%(ufs)s) AND c.causa_grupo = %(categoria)s',
        {'ano_ini': 2020, 'ano_fim': 2023, 'ufs': ['PR', 'SC'], 'categoria': 'Velocidade'})
    # sem UF e sem categoria só resta o período
    assert build_where(Filters(2007, 2025, [], None)) == ('WHERE ano BETWEEN %(ano_ini)s AND %(ano_fim)s', {'ano_ini': 2007, 'ano_fim': 2025})


def test_filters_to_match():
    f = Filters(2020, 2023, ['PR'], 'Falta de atenção e reação')
    assert build_match(f) == {'tempo.ano': {'$gte': 2020, '$lte': 2023}, 'local.uf': {'$in': ['PR']}}
    assert build_match(f, cat='causa.grupo') == {'tempo.ano': {'$gte': 2020, '$lte': 2023}, 'local.uf': {'$in': ['PR']},
                                                 'causa.grupo': 'Falta de atenção e reação'}
    assert build_match(Filters(2007, 2025, [], None), 'ano', 'uf') == {'ano': {'$gte': 2007, '$lte': 2025}}


@pytest.fixture(scope='module')
def backends():
    try:
        import psycopg
        import pymongo
        from urllib.parse import quote_plus
        s = tomllib.loads((ROOT / '.streamlit' / 'secrets.toml').read_text())
        p, m = s['postgres'], s['mongo']
        conn = psycopg.connect(host=p['host'], port=p['port'], dbname=p['dbname'], user=p['user'], password=p['password'],
                               autocommit=True, connect_timeout=3)
        client = pymongo.MongoClient(f"mongodb://{quote_plus(m['user'])}:{quote_plus(m['password'])}@{m['host']}:{m['port']}/{m['db']}",
                                     serverSelectionTimeoutMS=3000)
        client.admin.command('ping')
    except Exception as e:  # sem banco acessível o teste é pulado
        pytest.skip(f'bancos indisponíveis: {e}')
    return PostgresBackend(conn), MongoBackend(client[m['db']])


FILTROS = [Filters(2023, 2025, ['PR'], None), Filters(2018, 2025, ['PR', 'SC', 'RS'], None), Filters(2022, 2024, ['PR'], 'Falta de atenção e reação')]


def _arred(d):
    return {k: (round(v, 4) if v is not None else None) for k, v in d.items()}


@pytest.mark.db
@pytest.mark.parametrize('f', FILTROS)
def test_backends_same_kpis(backends, f):
    pg, mg = backends
    a, b = _arred(pg.kpis(f)[0]), _arred(mg.kpis(f)[0])
    assert a == b and a['acidentes'] > 0
    # a mesma taxa por UF e a mesma série mensal
    ta, tb = pg.taxa_por_uf(f)[0], mg.taxa_por_uf(f)[0]
    assert ta.round(4).sort_values('uf').reset_index(drop=True).equals(tb.round(4).sort_values('uf').reset_index(drop=True))
    sa, sb = pg.serie_mensal(f)[0], mg.serie_mensal(f)[0]
    assert sa.astype({'mortos': float, 'infracoes': float}).equals(sb.astype({'mortos': float, 'infracoes': float}))


@pytest.mark.db
def test_backends_same_secondary_queries(backends):
    pg, mg = backends
    f = Filters(2022, 2025, ['PR', 'SP'], None)
    a, b = pg.trechos_fiscalizacao(f)[0], mg.trechos_fiscalizacao(f)[0]
    assert a.round(4).equals(b.round(4)) and len(a) == 4
    a, b = pg.municipios_pr(f)[0], mg.municipios_pr(f)[0]
    assert a.astype({'mortos': float, 'populacao': float}).equals(b.astype({'mortos': float, 'populacao': float})) and len(a) > 0
    assert not a.municipio.str.contains(' - ').any()
    a, b = pg.multas_por_grupo(f)[0], mg.multas_por_grupo(f)[0]
    assert a.astype({'multas': float}).equals(b.astype({'multas': float})) and len(a) > 0


@pytest.mark.db
def test_backends_empty_filters(backends):
    f = Filters(2007, 2007, ['XX'], None)
    for be in backends:
        assert be.serie_mensal(f)[0].empty
        assert be.taxa_por_uf(f)[0].empty
        assert be.kpis(f)[0]['acidentes'] == 0
