# pipelines de agregação do MongoDB equivalentes às consultas de spark/queries.sql (mesmos nomes, colunas, ordem e arredondamento)
# cada função devolve (coleção, pipeline); os filtros (ano_ini, ano_fim, ufs, categoria) são opcionais e têm como padrão
# o recorte da consulta SQL original
# uso: python mongodb/pipelines.py  (executa todas e grava warehouse/results_mongo/qNN_<slug>.csv)
import csv
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

SEM_INFO = 'Não informado'
ORDEM_DIA = {'domingo': 1, 'segunda-feira': 2, 'terça-feira': 3, 'quarta-feira': 4, 'quinta-feira': 5, 'sexta-feira': 6, 'sábado': 7}


def _filtro(campo_ano=None, campo_uf=None, ano_ini=None, ano_fim=None, ufs=None, **extra):

    filtro = dict(extra)
    if campo_ano and (ano_ini is not None or ano_fim is not None):
        filtro[campo_ano] = {k: v for k, v in (('$gte', ano_ini), ('$lte', ano_fim)) if v is not None}
    if campo_uf and ufs:
        filtro[campo_uf] = {'$in': list(ufs)}
    return filtro


def _match(filtro):

    return [{'$match': filtro}] if filtro else []


def _arred(expr):

    return {'$round': [expr, 4]}


def _letalidade():

    return _arred({'$multiply': [100, {'$divide': ['$mortos', '$pessoas']}]})


def q01_mortos_por_ano(ano_ini=None, ano_fim=None, ufs=None, categoria=None):

    filtro = _filtro('tempo.ano', 'local.uf', ano_ini, ano_fim, ufs)
    if categoria:
        filtro['causa.grupo'] = categoria
    # duas etapas para contar acidentes distintos (uma pessoa por documento)
    return 'acidentes_pessoas', _match(filtro) + [
        {'$group': {'_id': {'ano': '$tempo.ano', 'acidente': '$id_acidente'}, 'pessoas': {'$sum': 1}, 'mortos': {'$sum': '$medidas.morto'}}},
        {'$group': {'_id': '$_id.ano', 'pessoas': {'$sum': '$pessoas'}, 'mortos': {'$sum': '$mortos'},
                    'acidentes': {'$sum': {'$cond': [{'$ifNull': ['$_id.acidente', False]}, 1, 0]}}}},
        {'$addFields': {'ano': '$_id', 'letalidade_pct': _letalidade()}},
        {'$sort': {'ano': 1}},
        {'$project': {'_id': 0, 'ano': 1, 'pessoas': 1, 'acidentes': 1, 'mortos': 1, 'letalidade_pct': 1}},
    ]


def q02_taxa_mortos_uf_2025(ano_ini=2025, ano_fim=2025, ufs=None, categoria=None):

    taxa = _arred({'$multiply': [100000, {'$divide': ['$mortos', '$populacao']}]})
    return 'agg_uf_mes', _match(_filtro('ano', 'uf', ano_ini, ano_fim, ufs)) + [
        {'$group': {'_id': '$uf', 'regiao': {'$max': '$regiao'}, 'mortos': {'$sum': '$mortos'}, 'populacao': {'$max': '$populacao'}}},
        {'$addFields': {'uf': '$_id', 'taxa_mortos_100k': taxa}},
        {'$setWindowFields': {'sortBy': {'taxa_mortos_100k': -1}, 'output': {'posicao': {'$rank': {}}}}},
        {'$sort': {'taxa_mortos_100k': -1, 'uf': 1}},
        {'$project': {'_id': 0, 'posicao': 1, 'uf': 1, 'regiao': 1, 'mortos': 1, 'populacao': 1, 'taxa_mortos_100k': 1}},
    ]


def q03_mortos_pr_regioes_mes(ano_ini=2007, ano_fim=2025, ufs=None, categoria=None):

    serie = {'$cond': [{'$eq': ['$uf', 'PR']}, 'Paraná', '$regiao']}
    return 'agg_uf_mes', _match(_filtro('ano', 'uf', ano_ini, ano_fim, ufs)) + [
        {'$group': {'_id': {'ano': '$ano', 'mes': '$mes', 'serie': serie}, 'mortos': {'$sum': '$mortos'}}},
        {'$project': {'_id': 0, 'ano': '$_id.ano', 'mes': '$_id.mes', 'serie': '$_id.serie', 'mortos': 1}},
        {'$sort': {'ano': 1, 'mes': 1, 'serie': 1}},
    ]


def q04_letalidade_por_causa_grupo(ano_ini=None, ano_fim=None, ufs=None, categoria=None):

    filtro = _filtro('tempo.ano', 'local.uf', ano_ini, ano_fim, ufs)
    if categoria:
        filtro['causa.grupo'] = categoria
    return 'acidentes_pessoas', _match(filtro) + [
        {'$group': {'_id': {'$ifNull': ['$causa.grupo', SEM_INFO]}, 'pessoas': {'$sum': 1}, 'mortos': {'$sum': '$medidas.morto'}}},
        {'$addFields': {'causa_grupo': '$_id', 'letalidade_pct': _letalidade()}},
        {'$sort': {'letalidade_pct': -1, 'causa_grupo': 1}},
        {'$project': {'_id': 0, 'causa_grupo': 1, 'pessoas': 1, 'mortos': 1, 'letalidade_pct': 1}},
    ]


def q05_letalidade_hora_dia_semana(ano_ini=None, ano_fim=None, ufs=None, categoria=None):

    filtro = _filtro('tempo.ano', 'local.uf', ano_ini, ano_fim, ufs, hora={'$ne': None}, **{'tempo.dia_semana': {'$exists': True}})
    if categoria:
        filtro['causa.grupo'] = categoria
    ordem = {'$switch': {'branches': [{'case': {'$eq': ['$_id.dia', d]}, 'then': i} for d, i in ORDEM_DIA.items()]}}
    return 'acidentes_pessoas', _match(filtro) + [
        {'$group': {'_id': {'hora': '$hora', 'dia': '$tempo.dia_semana'}, 'pessoas': {'$sum': 1}, 'mortos': {'$sum': '$medidas.morto'}}},
        {'$addFields': {'hora': '$_id.hora', 'dia_semana': '$_id.dia', 'ordem_dia': ordem, 'letalidade_pct': _letalidade()}},
        {'$sort': {'hora': 1, 'ordem_dia': 1}},
        {'$project': {'_id': 0, 'hora': 1, 'ordem_dia': 1, 'dia_semana': 1, 'pessoas': 1, 'mortos': 1, 'letalidade_pct': 1}},
    ]


def q06_top10_trechos_pr_mortos(ano_ini=2017, ano_fim=2025, ufs=('PR',), categoria=None):

    return 'agg_trecho_ano', _match(_filtro('ano', 'uf', ano_ini, ano_fim, ufs)) + [
        {'$group': {'_id': {'br': '$br', 'km_inicio': '$km_inicio'}, 'acidentes': {'$sum': '$acidentes'}, 'mortos': {'$sum': '$mortos'}}},
        {'$addFields': {'br': '$_id.br', 'km_inicio': '$_id.km_inicio', 'km_fim': {'$add': ['$_id.km_inicio', 10]}}},
        {'$sort': {'mortos': -1, 'br': 1, 'km_inicio': 1}},
        {'$limit': 10},
        {'$project': {'_id': 0, 'br': 1, 'km_inicio': 1, 'km_fim': 1, 'acidentes': 1, 'mortos': 1}},
    ]


def q07_multas_por_grupo_ano(ano_ini=None, ano_fim=None, ufs=None, categoria=None):

    filtro = _filtro('tempo.ano', 'local.uf', ano_ini, ano_fim, ufs)
    if categoria:
        filtro['infracao.grupo'] = categoria
    # qtd é sempre 1 (dicionário do gold): contar documentos mantém a consulta coberta pelo índice {infracao.grupo, tempo.ano}
    return 'infracoes', _match(filtro) + [
        {'$group': {'_id': {'ano': '$tempo.ano', 'grupo': {'$ifNull': ['$infracao.grupo', SEM_INFO]}}, 'multas': {'$sum': 1}}},
        {'$project': {'_id': 0, 'ano': '$_id.ano', 'infracao_grupo': '$_id.grupo', 'multas': 1}},
        {'$sort': {'ano': 1, 'infracao_grupo': 1}},
    ]


def q08_fiscalizacao_quartis_trecho(ano_ini=None, ano_fim=None, ufs=None, categoria=None):

    base = _filtro('ano', 'uf', ano_ini, ano_fim, ufs)
    # NTILE(4): os primeiros (n mod 4) quartis recebem uma linha a mais
    t = {'$divide': [{'$subtract': ['$total', {'$mod': ['$total', 4]}]}, 4]}
    quartil = {'$let': {
        'vars': {'b': t, 'r': {'$mod': ['$total', 4]}},
        'in': {'$cond': [
            {'$lte': ['$posicao', {'$multiply': ['$$r', {'$add': ['$$b', 1]}]}]},
            {'$ceil': {'$divide': ['$posicao', {'$add': ['$$b', 1]}]}},
            {'$add': ['$$r', {'$ceil': {'$divide': [{'$subtract': ['$posicao', {'$multiply': ['$$r', {'$add': ['$$b', 1]}]}]}, '$$b']}}]},
        ]}}}
    return 'agg_trecho_ano', [
        {'$group': {'_id': '$ano', 'multas': {'$sum': '$infracoes'}}},  # anos com multas registradas
        {'$match': {'multas': {'$gt': 0}}},
        {'$group': {'_id': None, 'anos': {'$push': '$_id'}}},
        {'$lookup': {'from': 'agg_trecho_ano', 'let': {'anos': '$anos'}, 'as': 'linhas', 'pipeline': _match(base) + [
            {'$match': {'$expr': {'$in': ['$ano', '$$anos']}}},
            {'$group': {'_id': {'uf': '$uf', 'br': '$br', 'km_inicio': '$km_inicio'}, 'infracoes': {'$sum': '$infracoes'},
                        'mortos': {'$sum': '$mortos'}, 'trecho_anos': {'$sum': 1}}},
        ]}},
        {'$unwind': '$linhas'},
        {'$replaceRoot': {'newRoot': '$linhas'}},
        {'$sort': {'infracoes': 1, '_id.uf': 1, '_id.br': 1, '_id.km_inicio': 1}},
        # $documentNumber exige sortBy de um só campo; a posição vem do índice do array (poucos milhares de trechos)
        {'$group': {'_id': None, 'trechos': {'$push': '$$ROOT'}}},
        {'$addFields': {'total': {'$size': '$trechos'}}},
        {'$unwind': {'path': '$trechos', 'includeArrayIndex': 'posicao0'}},
        {'$replaceRoot': {'newRoot': {'$mergeObjects': ['$trechos', {'total': '$total', 'posicao': {'$add': ['$posicao0', 1]}}]}}},
        {'$addFields': {'quartil': {'$toInt': quartil}}},
        {'$group': {'_id': '$quartil', 'trechos': {'$sum': 1}, 'min_multas_trecho': {'$min': '$infracoes'},
                    'max_multas_trecho': {'$max': '$infracoes'}, 'trecho_anos': {'$sum': '$trecho_anos'}, 'mortos': {'$sum': '$mortos'}}},
        {'$addFields': {'quartil': '$_id', 'media_mortos_trecho_ano': _arred({'$divide': ['$mortos', '$trecho_anos']})}},
        {'$sort': {'quartil': 1}},
        {'$project': {'_id': 0, 'quartil': 1, 'trechos': 1, 'min_multas_trecho': 1, 'max_multas_trecho': 1, 'trecho_anos': 1,
                      'mortos': 1, 'media_mortos_trecho_ano': 1}},
    ]


# população mínima de 10 mil habitantes: evita que municípios minúsculos dominem a taxa por 100 mil
def q09_top10_municipios_pr_taxa_2025(ano_ini=2025, ano_fim=2025, ufs=('PR',), categoria=None, pop_min=10000):

    filtro = _filtro('ano', 'uf', ano_ini, ano_fim, ufs, populacao={'$gte': pop_min})
    return 'agg_municipio_ano', _match(filtro) + [
        {'$addFields': {'taxa_mortos_100k': _arred({'$multiply': [100000, {'$divide': ['$mortos', '$populacao']}]})}},
        {'$sort': {'taxa_mortos_100k': -1, 'codigo_ibge': 1}},
        {'$limit': 10},
        {'$project': {'_id': 0, 'municipio': 1, 'codigo_ibge': 1, 'mortos': 1, 'populacao': 1, 'taxa_mortos_100k': 1}},
    ]


def q10_multas_velocidade_x_acidentes_uf_mes(ano_ini=2024, ano_fim=2025, ufs=None, categoria='Velocidade'):

    # uma passada coberta pelo índice em infracoes (multas por UF e mês) + união com agg_uf_mes; fica quem existe em agg_uf_mes (left join)
    filtro = _filtro('tempo.ano', 'local.uf', ano_ini, ano_fim, ufs, **{'infracao.grupo': categoria})
    return 'infracoes', _match(filtro) + [
        {'$group': {'_id': {'uf': '$local.uf', 'ano': '$tempo.ano', 'mes': '$tempo.mes'}, 'multas_velocidade': {'$sum': 1}}},
        {'$unionWith': {'coll': 'agg_uf_mes', 'pipeline': _match(_filtro('ano', 'uf', ano_ini, ano_fim, ufs)) + [
            {'$project': {'_id': {'uf': '$uf', 'ano': '$ano', 'mes': '$mes'}, 'acidentes': 1, 'mortos': 1, 'agg': {'$literal': 1}}}]}},
        {'$group': {'_id': '$_id', 'multas_velocidade': {'$sum': {'$ifNull': ['$multas_velocidade', 0]}}, 'acidentes': {'$max': '$acidentes'},
                    'mortos': {'$max': '$mortos'}, 'agg': {'$max': '$agg'}}},
        {'$match': {'agg': 1}},
        {'$project': {'_id': 0, 'uf': '$_id.uf', 'ano': '$_id.ano', 'mes': '$_id.mes', 'multas_velocidade': 1, 'acidentes': 1, 'mortos': 1}},
        {'$sort': {'uf': 1, 'ano': 1, 'mes': 1}},
    ]


PIPELINES = {f.__name__: f for f in (
    q01_mortos_por_ano, q02_taxa_mortos_uf_2025, q03_mortos_pr_regioes_mes, q04_letalidade_por_causa_grupo,
    q05_letalidade_hora_dia_semana, q06_top10_trechos_pr_mortos, q07_multas_por_grupo_ano, q08_fiscalizacao_quartis_trecho,
    q09_top10_municipios_pr_taxa_2025, q10_multas_velocidade_x_acidentes_uf_mes)}

# colunas de saída, na ordem da consulta SQL
COLUNAS = {
    'q01_mortos_por_ano': ['ano', 'pessoas', 'acidentes', 'mortos', 'letalidade_pct'],
    'q02_taxa_mortos_uf_2025': ['posicao', 'uf', 'regiao', 'mortos', 'populacao', 'taxa_mortos_100k'],
    'q03_mortos_pr_regioes_mes': ['ano', 'mes', 'serie', 'mortos'],
    'q04_letalidade_por_causa_grupo': ['causa_grupo', 'pessoas', 'mortos', 'letalidade_pct'],
    'q05_letalidade_hora_dia_semana': ['hora', 'ordem_dia', 'dia_semana', 'pessoas', 'mortos', 'letalidade_pct'],
    'q06_top10_trechos_pr_mortos': ['br', 'km_inicio', 'km_fim', 'acidentes', 'mortos'],
    'q07_multas_por_grupo_ano': ['ano', 'infracao_grupo', 'multas'],
    'q08_fiscalizacao_quartis_trecho': ['quartil', 'trechos', 'min_multas_trecho', 'max_multas_trecho', 'trecho_anos', 'mortos', 'media_mortos_trecho_ano'],
    'q09_top10_municipios_pr_taxa_2025': ['municipio', 'codigo_ibge', 'mortos', 'populacao', 'taxa_mortos_100k'],
    'q10_multas_velocidade_x_acidentes_uf_mes': ['uf', 'ano', 'mes', 'multas_velocidade', 'acidentes', 'mortos'],
}


def executar(db, nome, **filtros):

    colecao, pipeline = PIPELINES[nome](**filtros)
    inicio = time.time()
    linhas = list(db[colecao].aggregate(pipeline, allowDiskUse=True))
    return [[l.get(c) for c in COLUNAS[nome]] for l in linhas], time.time() - inicio


def main():

    from load_mongo import conectar

    db = conectar('READER')
    saida = ROOT / 'warehouse' / 'results_mongo'
    saida.mkdir(parents=True, exist_ok=True)
    for nome in PIPELINES:
        linhas, tempo = executar(db, nome)
        with open(saida / f'{nome}.csv', 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(COLUNAS[nome])
            w.writerows([[f'{v:.4f}' if isinstance(v, float) else v for v in l] for l in linhas])
        print(f'{nome}: {len(linhas)} linhas em {tempo:.1f}s', flush=True)


if __name__ == '__main__':
    main()
