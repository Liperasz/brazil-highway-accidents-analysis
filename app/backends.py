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

CENTROIDES = ROOT / 'data' / 'bronze' / 'ibge' / 'geo' / 'municipios_centroides.csv'  # codigo_ibge, lat, lon (src/collect_ibge.py --centroides)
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


# tabela lógica -> (view materializada no PostgreSQL, coleção no MongoDB); as colunas têm os mesmos nomes nos dois bancos
TABELAS = {
    'uf_mes': ('agg_uf_mes', 'agg_uf_mes'),
    'trecho_ano': ('agg_trecho_ano', 'agg_trecho_ano'),
    'municipio_ano': ('agg_municipio_ano', 'agg_municipio_ano'),
    'acid_hora': ('mv_acid_hora', 'agg_acid_hora'),
    'acid_mes_tipo': ('mv_acid_mes_tipo', 'agg_acid_mes_tipo'),
    'acid_perfil': ('mv_acid_perfil', 'agg_acid_perfil'),
    'acid_veiculo': ('mv_acid_veiculo', 'agg_acid_veiculo'),
    'acid_municipio': ('mv_acid_municipio', 'agg_acid_municipio'),
    'multas_hora': ('mv_multas_uf_ano_hora', 'agg_multas_uf_ano_hora'),
    'multas_enq': ('mv_multas_uf_ano_enquadramento', 'agg_multas_uf_ano_enquadramento'),
    'multas_excesso': ('mv_multas_excesso', 'agg_multas_excesso'),
}
DIAS = {'segunda-feira': (1, 'seg'), 'terça-feira': (2, 'ter'), 'quarta-feira': (3, 'qua'), 'quinta-feira': (4, 'qui'),
        'sexta-feira': (5, 'sex'), 'sábado': (6, 'sáb'), 'domingo': (7, 'dom')}
FAIXAS_EXCESSO = 12  # faixas de 5 km/h (0-5 ... 55-60) e a faixa 12 = "60+"


def _razao(num, den, k=100000, casas=4):
    """k * num / den, vazio (NaN) quando o denominador é zero."""
    return (k * num / den.where(den > 0)).round(casas)


def _vazio(colunas):
    return pd.DataFrame(columns=colunas)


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
            return pd.DataFrame(columns=['uf', 'taxa_mortos_100k', 'taxa_infracoes_100k', 'mortos', 'multas', 'multas_por_hab'])
        if f.categoria:
            fa = self._fato_uf(f).set_index('uf')
            uf['mortos'] = uf.uf.map(fa.mortos).fillna(0)
        uf['taxa_mortos_100k'] = (100000 * uf.mortos / uf.populacao).round(4)
        uf['taxa_infracoes_100k'] = (100000 * uf.infracoes / uf.populacao).round(4)
        uf['mortos'], uf['multas'] = uf.mortos.astype(float), uf.infracoes.astype(float)
        uf['multas_por_hab'] = _razao(uf.infracoes, uf.populacao, 1, 6)
        return uf[['uf', 'taxa_mortos_100k', 'taxa_infracoes_100k', 'mortos', 'multas', 'multas_por_hab']].sort_values('uf').reset_index(drop=True)

    @_tempo
    def trechos_fiscalizacao(self, f):
        return self._quartis(f)

    @_tempo
    def municipios_pr(self, f):
        return self._municipios(f)

    @_tempo
    def multas_por_grupo(self, f):
        return self._multas(f)

    # ---- visão geral ----
    @_tempo
    def serie_anual(self, f):
        cols = ['ano', 'acidentes', 'pessoas', 'mortos', 'feridos_graves', 'multas', 'populacao', 'taxa_mortos_100k', 'letalidade']
        u = self._uf_mes(f, ['ano'])
        if u.empty:
            return _vazio(cols)
        a = self._resumo('acid_mes_tipo', f, ['ano'], ['acidentes', 'pessoas', 'mortos', 'feridos_graves'], cat='causa_grupo')
        d = u.merge(a, on='ano', how='left').fillna(0).sort_values('ano')
        d['taxa_mortos_100k'] = _razao(d.mortos, d.populacao)
        d['letalidade'] = _razao(d.mortos, d.acidentes, 100)
        return d[cols].reset_index(drop=True)

    @_tempo
    def pr_vs_brasil(self, f):
        base = {}
        for nome, ufs in (('taxa_pr', ('PR',)), ('taxa_brasil', ())):
            g = Filters(f.ano_ini, f.ano_fim, ufs, f.categoria)
            d = self._uf_mes(g, ['ano']).merge(self._resumo('acid_mes_tipo', g, ['ano'], ['mortos'], cat='causa_grupo'), on='ano', how='left').fillna(0)
            base[nome] = d.set_index('ano').pipe(lambda x: _razao(x.mortos, x.populacao))
        d = pd.DataFrame(base).rename_axis('ano').reset_index().sort_values('ano')
        return d if not d.empty else _vazio(['ano', 'taxa_pr', 'taxa_brasil'])

    @_tempo
    def tipos_acidente(self, f):
        d = self._resumo('acid_mes_tipo', f, ['tipo_acidente_grupo'], ['acidentes', 'mortos'], cat='causa_grupo')
        return d.sort_values(['acidentes', 'tipo_acidente_grupo'], ascending=[False, True]).reset_index(drop=True)

    # ---- quando acontece ----
    @_tempo
    def hora_dia(self, f):
        cols = ['dia_semana', 'dia_ordem', 'hora', 'acidentes', 'mortos', 'letalidade']
        d = self._resumo('acid_hora', f, ['dia_semana', 'hora'], ['acidentes', 'mortos'], cat='causa_grupo')
        if d.empty:
            return _vazio(cols)
        d['dia_ordem'] = d.dia_semana.map(lambda x: DIAS[x][0])
        d['dia_semana'] = d.dia_semana.map(lambda x: DIAS[x][1])
        d['letalidade'] = _razao(d.mortos, d.acidentes, 100)
        return d[cols].sort_values(['dia_ordem', 'hora']).reset_index(drop=True)

    @_tempo
    def mortos_por_dia(self, f, ano):
        d = self._dias(Filters(ano, ano, f.ufs, f.categoria))
        d['data'] = pd.to_datetime(d['data'])
        return d.sort_values('data').reset_index(drop=True)

    @_tempo
    def sazonalidade(self, f):
        d = self._resumo('acid_mes_tipo', f, ['mes'], ['mortos', 'acidentes'], cat='causa_grupo')
        n = len(self._resumo('uf_mes', f, ['ano'], ['acidentes']))  # anos com dados no período
        d = d.assign(mortos_medio=(d.mortos / n).round(4), acidentes_medio=(d.acidentes / n).round(4))
        return d[['mes', 'mortos_medio', 'acidentes_medio']].sort_values('mes').reset_index(drop=True)

    @_tempo
    def perfil_horario(self, f):
        # a categoria (causa) filtra só os acidentes; as multas entram sem filtro de categoria
        a = self._resumo('acid_hora', f, ['hora'], ['acidentes', 'mortos'], cat='causa_grupo')
        m = self._resumo('multas_hora', f, ['hora'], ['multas'])
        d = a.merge(m, on='hora', how='outer').fillna(0).sort_values('hora')
        for novo, col in (('pct_mortos', 'mortos'), ('pct_acidentes', 'acidentes'), ('pct_multas', 'multas')):
            d[novo] = _razao(d[col], pd.Series(d[col].sum(), index=d.index), 100)
        return d[['hora', 'pct_mortos', 'pct_acidentes', 'pct_multas']].reset_index(drop=True)

    # ---- quem e com o quê ----
    @_tempo
    def piramide(self, f):
        d = self._resumo('acid_perfil', f, ['faixa_etaria', 'sexo'], ['mortos'], cat='causa_grupo')
        return d.sort_values(['faixa_etaria', 'sexo']).reset_index(drop=True)

    @_tempo
    def tipo_envolvido(self, f):
        d = self._resumo('acid_perfil', f, ['tipo_envolvido'], ['pessoas', 'mortos'], cat='causa_grupo')
        return d.sort_values(['pessoas', 'tipo_envolvido'], ascending=[False, True]).reset_index(drop=True)

    @_tempo
    def veiculos(self, f):
        d = self._resumo('acid_veiculo', f, ['veiculo_grupo'], ['pessoas', 'mortos'], cat='causa_grupo')
        d['letalidade'] = _razao(d.mortos, d.pessoas, 100)
        return d.sort_values(['pessoas', 'veiculo_grupo'], ascending=[False, True]).reset_index(drop=True)

    @_tempo
    def causa_tipo(self, f):
        d = self._resumo('acid_mes_tipo', f, ['causa_grupo', 'tipo_acidente_grupo'], ['mortos'], cat='causa_grupo')
        return d.sort_values(['causa_grupo', 'tipo_acidente_grupo']).reset_index(drop=True)

    # ---- onde ----
    @_tempo
    def municipios_mortos(self, f):
        cols = ['codigo_ibge', 'municipio', 'uf', 'mortos', 'acidentes', 'populacao', 'lat', 'lon']
        a = self._resumo('acid_municipio', f, ['codigo_ibge', 'uf'], ['mortos', 'acidentes'], cat='causa_grupo')
        if a.empty:
            return _vazio(cols)
        d = a.merge(self._municipio_info(f), on='codigo_ibge', how='left')
        # centroides do IBGE (src/collect_ibge.py --centroides): a junção é só de formatação, o filtro já foi aplicado no banco
        c = pd.read_csv(CENTROIDES, dtype={'codigo_ibge': str}) if CENTROIDES.exists() else _vazio(['codigo_ibge', 'lat', 'lon'])
        d = d.merge(c, on='codigo_ibge', how='left')
        return d[cols].sort_values('codigo_ibge').reset_index(drop=True)

    @_tempo
    def ranking_uf_ano(self, f):
        g = Filters(f.ano_ini, f.ano_fim, (), f.categoria)  # o ranking compara todas as UFs; só o período e a categoria valem
        p = self._uf_mes(g, ['uf', 'ano'])
        d = p.merge(self._resumo('acid_mes_tipo', g, ['uf', 'ano'], ['mortos'], cat='causa_grupo'), on=['uf', 'ano'], how='left').fillna(0)
        if d.empty:
            return _vazio(['ano', 'uf', 'taxa_mortos_100k', 'posicao'])
        d['taxa_mortos_100k'] = _razao(d.mortos, d.populacao)
        d = d.sort_values(['ano', 'taxa_mortos_100k', 'uf'], ascending=[True, False, True])
        d['posicao'] = d.groupby('ano').cumcount() + 1
        return d[['ano', 'uf', 'taxa_mortos_100k', 'posicao']].reset_index(drop=True)

    @_tempo
    def brs(self, f):
        return self._resumo('trecho_ano', f, ['br'], ['mortos'], positivo=['mortos'], ordem=[('mortos', True), ('br', False)])

    @_tempo
    def perfil_br(self, f, br):
        d = self._resumo('trecho_ano', f, ['uf', 'km_inicio'], ['mortos', 'infracoes'], extra={'br': br}, ordem=[('uf', False), ('km_inicio', False)])
        return d.rename(columns={'infracoes': 'multas'})[['uf', 'km_inicio', 'mortos', 'multas']]

    @_tempo
    def trechos_criticos(self, f, n=10):
        d = self._resumo('trecho_ano', f, ['br', 'uf', 'km_inicio'], ['mortos', 'infracoes'], limite=n,
                         ordem=[('mortos', True), ('infracoes', True), ('br', False), ('uf', False), ('km_inicio', False)])
        return d.rename(columns={'infracoes': 'multas'})[['br', 'uf', 'km_inicio', 'mortos', 'multas']]

    # ---- fiscalização x acidentes ----
    @_tempo
    def dispersao_uf_ano(self, f):
        cols = ['uf', 'regiao', 'ano', 'populacao', 'multas', 'mortos', 'multas_por_hab', 'taxa_mortos_100k']
        p = self._uf_mes(f, ['uf', 'ano'])
        if p.empty:
            return _vazio(cols)
        d = p.merge(self._resumo('acid_mes_tipo', f, ['uf', 'ano'], ['mortos'], cat='causa_grupo'), on=['uf', 'ano'], how='left').fillna(0)
        d['multas_por_hab'] = _razao(d.multas, d.populacao, 1, 6)
        d['taxa_mortos_100k'] = _razao(d.mortos, d.populacao)
        return d[cols].sort_values(['uf', 'ano']).reset_index(drop=True)

    @_tempo
    def top_enquadramentos(self, f, n=10):
        d = self._resumo('multas_enq', f, ['enquadramento', 'infracao_grupo'], ['multas'], maximos=['descricao'], cat='infracao_grupo',
                         ordem=[('multas', True), ('enquadramento', False)], limite=n)
        return d[['enquadramento', 'descricao', 'infracao_grupo', 'multas']]

    @_tempo
    def excesso_velocidade(self, f):
        d = self._resumo('multas_excesso', f, ['faixa_ordem'], ['multas'])
        if d.empty:
            return _vazio(['faixa', 'faixa_ordem', 'multas'])
        d = d.set_index('faixa_ordem').reindex(range(FAIXAS_EXCESSO + 1), fill_value=0).rename_axis('faixa_ordem').reset_index()
        d['faixa'] = [f'{5 * i}–{5 * i + 5}' for i in range(FAIXAS_EXCESSO)] + [f'{5 * FAIXAS_EXCESSO}+']
        return d[['faixa', 'faixa_ordem', 'multas']]

    @_tempo
    def multas_hora(self, f):
        d = self._resumo('multas_hora', f, ['hora'], ['multas'], cat='infracao_grupo', ordem=[('hora', False)])
        return d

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
            SELECT l.uf, count(DISTINCT (f.ano, f.id_acidente)) AS acidentes, sum(f.morto) AS mortos,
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

    def _resumo(self, tabela, f, chaves, medidas, cat=None, extra=None, positivo=(), maximos=(), ordem=(), limite=None):
        """Soma `medidas` por `chaves` numa tabela de TABELAS; o filtro (período, UFs, categoria `cat`, igualdades `extra`) vai no WHERE."""
        w, p = build_where(f, cat=cat)
        for i, (col, v) in enumerate((extra or {}).items()):
            w += f' AND {col} = %(x{i})s'
            p[f'x{i}'] = v
        sel = ', '.join(list(chaves) + [f'sum({m}) AS {m}' for m in medidas] + [f'max({m} COLLATE "C") AS {m}' for m in maximos])
        sql = f'SELECT {sel} FROM dw.{TABELAS[tabela][0]} {w} GROUP BY {", ".join(chaves)}'
        if positivo:
            sql += ' HAVING ' + ' AND '.join(f'sum({c}) > 0' for c in positivo)
        if ordem:
            sql += ' ORDER BY ' + ', '.join(f'{c} DESC' if desc else c for c, desc in ordem)
        if limite:
            sql += f' LIMIT {int(limite)}'
        return self._sql(sql, p, list(chaves) + list(medidas) + list(maximos))

    def _uf_mes(self, f, chaves):
        """População (máximo do ano, somado entre UFs), multas e região por UF/ano de agg_uf_mes; chaves ⊂ {uf, ano}."""
        w, p = build_where(f)
        reg = ', max(regiao) AS regiao' if 'uf' in chaves else ''
        return self._sql(f'''
            SELECT {', '.join(chaves)}{reg}, sum(pop) AS populacao, sum(multas) AS multas
            FROM (SELECT uf, ano, max(regiao) AS regiao, max(populacao) AS pop, sum(infracoes) AS multas
                  FROM dw.agg_uf_mes {w} GROUP BY uf, ano) t GROUP BY {', '.join(chaves)}''', p,
                         list(chaves) + (['regiao'] if reg else []) + ['populacao', 'multas'])

    def _dias(self, f):
        w, p = build_where(f, 'f.ano', 'l.uf', 'c.causa_grupo')
        return self._sql(f'''
            SELECT t.data, sum(f.morto) AS mortos, count(DISTINCT f.id_acidente) AS acidentes
            FROM dw.fato_acidente_pessoa f JOIN dw.dim_local l ON l.sk_local = f.sk_local
                 JOIN dw.dim_causa c ON c.sk_causa = f.sk_causa JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo
            {w} AND f.sk_tempo <> -1 GROUP BY t.data''', p, ['data', 'mortos', 'acidentes'])

    def _municipio_info(self, f):
        w, p = build_where(f)
        return self._sql(f'''
            SELECT codigo_ibge, regexp_replace(max(municipio), ' - [A-Z]{{2}}$', '') AS municipio, max(populacao) AS populacao
            FROM dw.agg_municipio_ano {w} GROUP BY codigo_ibge''', p, ['codigo_ibge', 'municipio', 'populacao'])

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
        # duas etapas para contar acidentes distintos por (ano, id_acidente) (uma pessoa por documento); usa o índice {tempo.ano, local.uf}
        return self._agg('acidentes_pessoas', [
            {'$match': build_match(f, cat='causa.grupo')},
            {'$group': {'_id': {'uf': '$local.uf', 'ano': '$tempo.ano', 'ac': '$id_acidente'}, 'mortos': {'$sum': '$medidas.morto'},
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

    def _resumo(self, tabela, f, chaves, medidas, cat=None, extra=None, positivo=(), maximos=(), ordem=(), limite=None):
        filtro = build_match(f, 'ano', 'uf', cat)
        filtro.update(extra or {})
        pipeline = [{'$match': filtro},
                    {'$group': {'_id': {c: f'${c}' for c in chaves}, **{m: {'$sum': f'${m}'} for m in medidas}, **{m: {'$max': f'${m}'} for m in maximos}}}]
        if positivo:
            pipeline.append({'$match': {c: {'$gt': 0} for c in positivo}})
        if ordem:
            pipeline.append({'$sort': {(f'_id.{c}' if c in chaves else c): -1 if desc else 1 for c, desc in ordem}})
        if limite:
            pipeline.append({'$limit': int(limite)})
        pipeline.append({'$project': {'_id': 0, **{c: f'$_id.{c}' for c in chaves}, **{m: 1 for m in list(medidas) + list(maximos)}}})
        return self._agg(TABELAS[tabela][1], pipeline, list(chaves) + list(medidas) + list(maximos))

    def _uf_mes(self, f, chaves):
        reg = 'uf' in chaves
        pipeline = [
            {'$match': build_match(f, 'ano', 'uf')},
            {'$group': {'_id': {'uf': '$uf', 'ano': '$ano'}, 'regiao': {'$max': '$regiao'}, 'pop': {'$max': '$populacao'}, 'multas': {'$sum': '$infracoes'}}},
            {'$group': {'_id': {c: f'$_id.{c}' for c in chaves}, **({'regiao': {'$max': '$regiao'}} if reg else {}), 'populacao': {'$sum': '$pop'},
                        'multas': {'$sum': '$multas'}}},
            {'$project': {'_id': 0, **{c: f'$_id.{c}' for c in chaves}, **({'regiao': 1} if reg else {}), 'populacao': 1, 'multas': 1}},
        ]
        return self._agg('agg_uf_mes', pipeline, list(chaves) + (['regiao'] if reg else []) + ['populacao', 'multas'])

    def _dias(self, f):
        filtro = build_match(f, cat='causa.grupo')
        filtro['tempo.data'] = {'$exists': True}
        return self._agg('acidentes_pessoas', [
            {'$match': filtro},
            {'$group': {'_id': {'data': '$tempo.data', 'ac': '$id_acidente'}, 'mortos': {'$sum': '$medidas.morto'}}},
            {'$group': {'_id': '$_id.data', 'mortos': {'$sum': '$mortos'}, 'acidentes': {'$sum': 1}}},
            {'$project': {'_id': 0, 'data': '$_id', 'mortos': 1, 'acidentes': 1}},
        ], ['data', 'mortos', 'acidentes'])

    def _municipio_info(self, f):
        return self._agg('agg_municipio_ano', [
            {'$match': build_match(f, 'ano', 'uf')},
            {'$group': {'_id': '$codigo_ibge', 'municipio': {'$max': '$municipio'}, 'populacao': {'$max': '$populacao'}}},
            {'$project': {'_id': 0, 'codigo_ibge': '$_id', 'municipio': 1, 'populacao': 1}},
        ], ['codigo_ibge', 'municipio', 'populacao'])

    def _opcoes(self):
        ufs = self._agg('agg_uf_mes', [{'$group': {'_id': '$uf', 'regiao': {'$max': '$regiao'}, 'ini': {'$min': '$ano'}, 'fim': {'$max': '$ano'}}},
                                       {'$sort': {'_id': 1}}], ['_id', 'regiao', 'ini', 'fim'])
        causas = self.db['acidentes_pessoas'].distinct('causa.grupo')
        infr = self.db['agg_multas_uf_grupo_ano'].distinct('infracao_grupo')
        return {'ufs': ufs.rename(columns={'_id': 'uf'})[['uf', 'regiao']], 'ano_ini': int(ufs.ini.min()), 'ano_fim': int(ufs.fim.max()),
                'causas': sorted(c for c in causas if c), 'infracoes': sorted(i for i in infr if i)}
