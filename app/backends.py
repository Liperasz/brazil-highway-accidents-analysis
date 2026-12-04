# camada de acesso a dados do painel: o mesmo contrato (Backend) sobre PostgreSQL e MongoDB
# todo filtro (período, UF, categoria) é aplicado dentro do WHERE / $match; o pandas só combina e formata os resultados
import sys
import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'mongodb'))  # importa os pipelines do MongoDB (mongodb/pipelines.py)

MIN_HABITANTES = 10000  # municípios menores deixam a taxa por 100 mil instável
SEM_DADOS = 'Sem dados para os filtros'


@dataclass(frozen=True)
class Filters:
    ano_ini: int
    ano_fim: int
    ufs: tuple = ()          # vazio = todas as UFs
    categoria: str | None = None  # causa_grupo (acidentes) ou infracao_grupo (multas)

    def __post_init__(self):
        object.__setattr__(self, 'ufs', tuple(self.ufs or ()))


def build_where(f, ano='ano', uf='uf', cat=None):
    """WHERE parametrizado (psycopg, %(nome)s); cat = coluna da categoria (None = a categoria não se aplica)."""
    cond = [f'{ano} BETWEEN %(ano_ini)s AND %(ano_fim)s']
    params = {'ano_ini': f.ano_ini, 'ano_fim': f.ano_fim}
    if f.ufs:
        cond.append(f'{uf} = ANY(%(ufs)s)')
        params['ufs'] = list(f.ufs)
    if cat and f.categoria:
        cond.append(f'{cat} = %(categoria)s')
        params['categoria'] = f.categoria
    return 'WHERE ' + ' AND '.join(cond), params


def build_match(f, ano='tempo.ano', uf='local.uf', cat=None):
    """Filtro do $match equivalente a build_where (padrão: documentos de acidentes_pessoas)."""
    filtro = {ano: {'$gte': f.ano_ini, '$lte': f.ano_fim}}
    if f.ufs:
        filtro[uf] = {'$in': list(f.ufs)}
    if cat and f.categoria:
        filtro[cat] = f.categoria
    return filtro


def _num(df):
    """Decimal (sum de bigint no PostgreSQL) vira float/int para os dois backends devolverem os mesmos tipos."""
    for c in df.columns:
        if df[c].dtype == object and len(df) and isinstance(df[c].iloc[0], Decimal):
            df[c] = pd.to_numeric(df[c].astype(float))
    return df


def _taxa(mortos, pop):
    return round(100000 * mortos / pop, 4) if pop else None


def _tempo(fn):
    """Devolve (resultado, segundos) em toda chamada pública."""
    def envolver(self, *a, **k):
        t = time.perf_counter()
        r = fn(self, *a, **k)
        return r, time.perf_counter() - t
    envolver.__name__ = fn.__name__
    return envolver


class Backend:
    """Contrato; as consultas primitivas (_*) são específicas de cada banco, a combinação é comum."""
    nome = ''

    @_tempo
    def kpis(self, f):
        uf = self._agg_uf(f)
        pop = float(uf.populacao.sum())
        infr = int(uf.infracoes.sum())
        if f.categoria:  # acidentes e mortos filtrados por causa_grupo vêm do fato
            fa = self._fato_uf(f)
            acid, mortos, feridos = (int(fa[c].sum()) for c in ('acidentes', 'mortos', 'feridos'))
        else:
            acid, mortos, feridos = (int(uf[c].sum()) for c in ('acidentes', 'mortos', 'feridos'))
        return {'acidentes': acid, 'mortos': mortos, 'feridos': feridos, 'infracoes': infr, 'taxa_mortos_100k': _taxa(mortos, pop)}

    @_tempo
    def serie_mensal(self, f):
        ag = self._agg_mes(f)
        if f.categoria:
            fa = self._fato_mes(f)
            ag = ag.drop(columns='mortos').merge(fa, on=['ano', 'mes'], how='outer').fillna(0)
        if ag.empty:
            return pd.DataFrame(columns=['ano_mes', 'mortos', 'infracoes'])
        ag['ano_mes'] = pd.to_datetime(dict(year=ag.ano.astype(int), month=ag.mes.astype(int), day=1))
        return ag.sort_values('ano_mes')[['ano_mes', 'mortos', 'infracoes']].reset_index(drop=True)

    @_tempo
    def taxa_por_uf(self, f):
        uf = self._agg_uf(f)
        if uf.empty:
            return pd.DataFrame(columns=['uf', 'taxa_mortos_100k', 'taxa_infracoes_100k'])
        if f.categoria:
            fa = self._fato_uf(f).set_index('uf')
            uf['mortos'] = uf.uf.map(fa.mortos).fillna(0)
        uf['taxa_mortos_100k'] = (100000 * uf.mortos / uf.populacao).round(4)
        uf['taxa_infracoes_100k'] = (100000 * uf.infracoes / uf.populacao).round(4)
        return uf[['uf', 'taxa_mortos_100k', 'taxa_infracoes_100k']].sort_values('uf').reset_index(drop=True)

    @_tempo
    def trechos_fiscalizacao(self, f):
        return self._quartis(f)

    @_tempo
    def municipios_pr(self, f):
        return self._municipios(f)

    @_tempo
    def multas_por_grupo(self, f):
        return self._multas(f)

    @_tempo
    def opcoes(self):
        return self._opcoes()


class PostgresBackend(Backend):
    nome = 'PostgreSQL'

    def __init__(self, conn):
        self.conn = conn

    def _sql(self, sql, params=None, cols=None):
        with self.conn.cursor() as cur:
            cur.execute(sql, params or {})
            linhas = cur.fetchall()
            cols = cols or [d.name for d in cur.description]
        return _num(pd.DataFrame(linhas, columns=cols))

    def _agg_uf(self, f):
        w, p = build_where(f)
        return self._sql(f'''
            SELECT uf, max(regiao) AS regiao, sum(acidentes) AS acidentes, sum(mortos) AS mortos, sum(feridos) AS feridos,
                   sum(infracoes) AS infracoes, sum(pop) AS populacao
            FROM (SELECT uf, max(regiao) AS regiao, ano, sum(acidentes) AS acidentes, sum(mortos) AS mortos, sum(feridos) AS feridos,
                         sum(infracoes) AS infracoes, max(populacao) AS pop
                  FROM dw.agg_uf_mes {w} GROUP BY uf, ano) t
            GROUP BY uf''', p)

    def _fato_uf(self, f):
        w, p = build_where(f, 'f.ano', 'l.uf', 'c.causa_grupo')
        return self._sql(f'''
            SELECT l.uf, count(DISTINCT f.id_acidente) AS acidentes, sum(f.morto) AS mortos,
                   sum(f.ferido_grave + f.ferido_leve) AS feridos
            FROM dw.fato_acidente_pessoa f JOIN dw.dim_local l ON l.sk_local = f.sk_local
                 JOIN dw.dim_causa c ON c.sk_causa = f.sk_causa {w} GROUP BY l.uf''', p)

    def _agg_mes(self, f):
        w, p = build_where(f)
        return self._sql(f'SELECT ano, mes, sum(mortos) AS mortos, sum(infracoes) AS infracoes FROM dw.agg_uf_mes {w} GROUP BY ano, mes', p)

    def _fato_mes(self, f):
        w, p = build_where(f, 'f.ano', 'l.uf', 'c.causa_grupo')
        return self._sql(f'''
            SELECT f.ano, t.mes, sum(f.morto) AS mortos
            FROM dw.fato_acidente_pessoa f JOIN dw.dim_local l ON l.sk_local = f.sk_local
                 JOIN dw.dim_causa c ON c.sk_causa = f.sk_causa JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo
            {w} AND f.sk_tempo <> -1 GROUP BY f.ano, t.mes''', p)

    def _quartis(self, f):
        w, p = build_where(f)
        return self._sql(f'''
            WITH anos_multa AS (SELECT ano FROM dw.agg_trecho_ano GROUP BY ano HAVING sum(infracoes) > 0),
            trechos AS (
                SELECT uf, br, km_inicio, sum(infracoes) AS infracoes, sum(mortos) AS mortos, count(*) AS trecho_anos
                FROM dw.agg_trecho_ano {w} AND ano IN (SELECT ano FROM anos_multa) GROUP BY uf, br, km_inicio),
            q AS (SELECT t.*, ntile(4) OVER (ORDER BY infracoes, uf, br, km_inicio) AS quartil FROM trechos t)
            SELECT quartil, round(1.0 * sum(mortos) / sum(trecho_anos), 4) AS mortos_medios
            FROM q GROUP BY quartil ORDER BY quartil''', p)

    def _municipios(self, f):
        w, p = build_where(Filters(f.ano_ini, f.ano_fim, ('PR',)))
        return self._sql(f'''
            SELECT codigo_ibge, regexp_replace(max(municipio), ' - [A-Z]{{2}}$', '') AS municipio, sum(mortos) AS mortos, sum(populacao) AS populacao,
                   round(100000.0 * sum(mortos) / sum(populacao), 4) AS taxa_mortos_100k
            FROM dw.agg_municipio_ano {w} GROUP BY codigo_ibge
            HAVING max(populacao) >= {MIN_HABITANTES} ORDER BY codigo_ibge''', p)

    def _multas(self, f):
        w, p = build_where(f, cat='infracao_grupo')
        return self._sql(f'SELECT ano, infracao_grupo, sum(multas) AS multas FROM dw.mv_agg_multas_uf_grupo_ano {w} '
                         'GROUP BY ano, infracao_grupo ORDER BY ano, infracao_grupo', p)

    def _opcoes(self):
        ufs = self._sql('SELECT DISTINCT uf, regiao FROM dw.agg_uf_mes ORDER BY uf')
        anos = self._sql('SELECT min(ano) AS ini, max(ano) AS fim FROM dw.agg_uf_mes').iloc[0]
        causas = sorted(self._sql('SELECT DISTINCT causa_grupo FROM dw.dim_causa WHERE causa_grupo IS NOT NULL ORDER BY 1').iloc[:, 0])
        infr = sorted(self._sql('SELECT DISTINCT infracao_grupo FROM dw.dim_infracao WHERE infracao_grupo IS NOT NULL ORDER BY 1').iloc[:, 0])
        return {'ufs': ufs, 'ano_ini': int(anos.ini), 'ano_fim': int(anos.fim), 'causas': causas, 'infracoes': infr}


class MongoBackend(Backend):
    nome = 'MongoDB'

    def __init__(self, db):
        self.db = db

    def _agg(self, colecao, pipeline, cols):
        linhas = list(self.db[colecao].aggregate(pipeline, allowDiskUse=True))
        return _num(pd.DataFrame(linhas, columns=cols))

    def _agg_uf(self, f):
        soma = lambda c: {'$sum': f'${c}'}
        return self._agg('agg_uf_mes', [
            {'$match': build_match(f, 'ano', 'uf')},
            {'$group': {'_id': {'uf': '$uf', 'ano': '$ano'}, 'regiao': {'$max': '$regiao'}, 'acidentes': soma('acidentes'),
                        'mortos': soma('mortos'), 'feridos': soma('feridos'), 'infracoes': soma('infracoes'), 'pop': {'$max': '$populacao'}}},
            {'$group': {'_id': '$_id.uf', 'regiao': {'$max': '$regiao'}, 'acidentes': soma('acidentes'), 'mortos': soma('mortos'),
                        'feridos': soma('feridos'), 'infracoes': soma('infracoes'), 'populacao': soma('pop')}},
            {'$project': {'_id': 0, 'uf': '$_id', 'regiao': 1, 'acidentes': 1, 'mortos': 1, 'feridos': 1, 'infracoes': 1, 'populacao': 1}},
        ], ['uf', 'regiao', 'acidentes', 'mortos', 'feridos', 'infracoes', 'populacao'])

    def _fato_uf(self, f):
        # duas etapas para contar acidentes distintos (uma pessoa por documento); usa o índice {tempo.ano, local.uf}
        return self._agg('acidentes_pessoas', [
            {'$match': build_match(f, cat='causa.grupo')},
            {'$group': {'_id': {'uf': '$local.uf', 'ac': '$id_acidente'}, 'mortos': {'$sum': '$medidas.morto'},
                        'feridos': {'$sum': {'$add': ['$medidas.ferido_grave', '$medidas.ferido_leve']}}}},
            {'$group': {'_id': '$_id.uf', 'acidentes': {'$sum': 1}, 'mortos': {'$sum': '$mortos'}, 'feridos': {'$sum': '$feridos'}}},
            {'$project': {'_id': 0, 'uf': '$_id', 'acidentes': 1, 'mortos': 1, 'feridos': 1}},
        ], ['uf', 'acidentes', 'mortos', 'feridos'])

    def _agg_mes(self, f):
        return self._agg('agg_uf_mes', [
            {'$match': build_match(f, 'ano', 'uf')},
            {'$group': {'_id': {'ano': '$ano', 'mes': '$mes'}, 'mortos': {'$sum': '$mortos'}, 'infracoes': {'$sum': '$infracoes'}}},
            {'$project': {'_id': 0, 'ano': '$_id.ano', 'mes': '$_id.mes', 'mortos': 1, 'infracoes': 1}},
        ], ['ano', 'mes', 'mortos', 'infracoes'])

    def _fato_mes(self, f):
        filtro = build_match(f, cat='causa.grupo')
        filtro['tempo.mes'] = {'$exists': True}
        return self._agg('acidentes_pessoas', [
            {'$match': filtro},
            {'$group': {'_id': {'ano': '$tempo.ano', 'mes': '$tempo.mes'}, 'mortos': {'$sum': '$medidas.morto'}}},
            {'$project': {'_id': 0, 'ano': '$_id.ano', 'mes': '$_id.mes', 'mortos': 1}},
        ], ['ano', 'mes', 'mortos'])

    def _quartis(self, f):
        from pipelines import PIPELINES  # reaproveita o pipeline q08 (filtros ano_ini, ano_fim, ufs)
        colecao, pipeline = PIPELINES['q08_fiscalizacao_quartis_trecho'](f.ano_ini, f.ano_fim, list(f.ufs) or None)
        df = self._agg(colecao, pipeline, ['quartil', 'media_mortos_trecho_ano'])
        return df.rename(columns={'media_mortos_trecho_ano': 'mortos_medios'})

    def _municipios(self, f):
        return self._agg('agg_municipio_ano', [
            {'$match': build_match(Filters(f.ano_ini, f.ano_fim, ('PR',)), 'ano', 'uf')},
            {'$group': {'_id': '$codigo_ibge', 'municipio': {'$max': '$municipio'}, 'mortos': {'$sum': '$mortos'},
                        'populacao': {'$sum': '$populacao'}, 'pop_max': {'$max': '$populacao'}}},
            {'$match': {'pop_max': {'$gte': MIN_HABITANTES}}},
            {'$addFields': {'taxa_mortos_100k': {'$round': [{'$multiply': [100000, {'$divide': ['$mortos', '$populacao']}]}, 4]}}},
            {'$sort': {'_id': 1}},
            {'$project': {'_id': 0, 'codigo_ibge': '$_id', 'municipio': 1, 'mortos': 1, 'populacao': 1, 'taxa_mortos_100k': 1}},
        ], ['codigo_ibge', 'municipio', 'mortos', 'populacao', 'taxa_mortos_100k'])

    def _multas(self, f):
        return self._agg('agg_multas_uf_grupo_ano', [
            {'$match': build_match(f, 'ano', 'uf', 'infracao_grupo')},
            {'$group': {'_id': {'ano': '$ano', 'g': '$infracao_grupo'}, 'multas': {'$sum': '$multas'}}},
            {'$sort': {'_id.ano': 1, '_id.g': 1}},
            {'$project': {'_id': 0, 'ano': '$_id.ano', 'infracao_grupo': '$_id.g', 'multas': 1}},
        ], ['ano', 'infracao_grupo', 'multas'])

    def _opcoes(self):
        ufs = self._agg('agg_uf_mes', [{'$group': {'_id': '$uf', 'regiao': {'$max': '$regiao'}, 'ini': {'$min': '$ano'}, 'fim': {'$max': '$ano'}}},
                                       {'$sort': {'_id': 1}}], ['_id', 'regiao', 'ini', 'fim'])
        causas = self.db['acidentes_pessoas'].distinct('causa.grupo')
        infr = self.db['agg_multas_uf_grupo_ano'].distinct('infracao_grupo')
        return {'ufs': ufs.rename(columns={'_id': 'uf'})[['uf', 'regiao']], 'ano_ini': int(ufs.ini.min()), 'ano_fim': int(ufs.fim.max()),
                'causas': sorted(c for c in causas if c), 'infracoes': sorted(i for i in infr if i)}
