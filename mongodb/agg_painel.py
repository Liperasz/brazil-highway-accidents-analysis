# cria as coleções agregadas do painel redesenhado ($out em agg_*), equivalentes às views mv_* do PostgreSQL (supabase/dashboard_views.sql)
# idempotente ($out recria a coleção); uso: python mongodb/agg_painel.py [nome ...]  (usuário de carga do .env)
# acidentes por (ano, id_acidente): o id se repete entre anos; causa, local, data e hora são constantes por acidente, então a contagem é aditiva
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from load_mongo import conectar

ND = 'Não informado'


def nd(campo):
    return {'$ifNull': [f'${campo}', ND]}


# chaves das células: nome da coluna -> expressão sobre o documento de acidentes_pessoas
UF, ANO = '$local.uf', '$tempo.ano'
CAUSA, MORTOS = nd('causa.grupo'), '$medidas.morto'


def acidentes(chaves, medidas, distintos, filtro):
    """Cubo de acidentes_pessoas; distintos=True conta acidentes (duas etapas: por acidente e por célula)."""
    pipeline = [{'$match': filtro}]
    if distintos:
        pipeline += [
            {'$group': {'_id': {**chaves, 'ac': '$id_acidente'}, **{m: {'$sum': e} for m, e in medidas.items()}, 'pessoas': {'$sum': 1}}},
            {'$group': {'_id': {k: f'$_id.{k}' for k in chaves}, 'acidentes': {'$sum': 1}, 'pessoas': {'$sum': '$pessoas'},
                        **{m: {'$sum': f'${m}'} for m in medidas}}},
        ]
    else:
        pipeline.append({'$group': {'_id': chaves, 'pessoas': {'$sum': 1}, **{m: {'$sum': e} for m, e in medidas.items()}}})
    return pipeline


def projetar(chaves, colunas):
    return {'$project': {'_id': 0, **{k: f'$_id.{k}' for k in chaves}, **{c: 1 for c in colunas}}}


BASE = {'local.uf': {'$exists': True}}
FERIDOS = {'mortos': MORTOS, 'feridos_graves': '$medidas.ferido_grave', 'feridos_leves': '$medidas.ferido_leve'}

# nome da coleção -> (coleção de origem, pipeline)
AGREGADOS = {
    'agg_acid_hora': ('acidentes_pessoas', (lambda ch: acidentes(ch, {'mortos': MORTOS}, True, {**BASE, 'tempo.dia_semana': {'$exists': True}})
                                            + [projetar(ch, ['acidentes', 'pessoas', 'mortos']), {'$out': 'agg_acid_hora'}])(
        {'uf': UF, 'ano': ANO, 'dia_semana': '$tempo.dia_semana', 'hora': '$hora', 'causa_grupo': CAUSA})),
    'agg_acid_mes_tipo': ('acidentes_pessoas', (lambda ch: acidentes(ch, FERIDOS, True, {**BASE, 'tempo.mes': {'$exists': True}})
                                                + [projetar(ch, ['acidentes', 'pessoas', 'mortos', 'feridos_graves', 'feridos_leves']),
                                                   {'$out': 'agg_acid_mes_tipo'}])(
        {'uf': UF, 'ano': ANO, 'mes': '$tempo.mes', 'causa_grupo': CAUSA, 'tipo_acidente_grupo': nd('causa.tipo_grupo')})),
    'agg_acid_perfil': ('acidentes_pessoas', (lambda ch: acidentes(ch, {'mortos': MORTOS}, False, BASE)
                                              + [projetar(ch, ['pessoas', 'mortos']), {'$out': 'agg_acid_perfil'}])(
        {'uf': UF, 'ano': ANO, 'causa_grupo': CAUSA, 'tipo_envolvido': nd('perfil.tipo'), 'faixa_etaria': nd('perfil.faixa_etaria'),
         'sexo': nd('perfil.sexo')})),
    'agg_acid_veiculo': ('acidentes_pessoas', (lambda ch: acidentes(ch, {'mortos': MORTOS}, False, BASE)
                                               + [projetar(ch, ['pessoas', 'mortos']), {'$out': 'agg_acid_veiculo'}])(
        {'uf': UF, 'ano': ANO, 'causa_grupo': CAUSA, 'veiculo_grupo': nd('veiculo.grupo')})),
    'agg_acid_municipio': ('acidentes_pessoas', (lambda ch: acidentes(ch, {'mortos': MORTOS}, True, {**BASE, 'local.codigo_ibge': {'$exists': True}})
                                                 + [projetar(ch, ['acidentes', 'mortos']), {'$out': 'agg_acid_municipio'}])(
        {'codigo_ibge': '$local.codigo_ibge', 'uf': UF, 'ano': ANO, 'causa_grupo': CAUSA})),
    # as multas são lidas em varredura natural (hint $natural) e os filtros ficam depois do $group: com $match o planejador escolhia um índice
    # e buscava os 92 milhões de documentos ao acaso (mais de 35 min); a varredura leva poucos minutos
    'agg_multas_uf_ano_hora': ('infracoes', [
        {'$group': {'_id': {'uf': UF, 'ano': ANO, 'hora': '$hora', 'infracao_grupo': nd('infracao.grupo')}, 'multas': {'$sum': '$medidas.qtd'}}},
        {'$match': {'_id.uf': {'$ne': None}, '_id.hora': {'$ne': None}}},
        projetar(['uf', 'ano', 'hora', 'infracao_grupo'], ['multas']), {'$out': 'agg_multas_uf_ano_hora'}]),
    # a descrição vem de dim_infracao (referenciada por infracao.sk) e entra na chave do agregado, como no PostgreSQL
    'agg_multas_uf_ano_enquadramento': ('infracoes', [
        {'$group': {'_id': {'uf': UF, 'ano': ANO, 'sk': '$infracao.sk', 'enquadramento': '$infracao.enquadramento',
                            'infracao_grupo': nd('infracao.grupo')}, 'multas': {'$sum': '$medidas.qtd'}}},
        {'$match': {'_id.uf': {'$ne': None}, '_id.enquadramento': {'$ne': None}}},
        {'$lookup': {'from': 'dim_infracao', 'localField': '_id.sk', 'foreignField': '_id', 'as': 'd'}},
        {'$group': {'_id': {'uf': '$_id.uf', 'ano': '$_id.ano', 'enquadramento': '$_id.enquadramento', 'infracao_grupo': '$_id.infracao_grupo',
                            'descricao': {'$first': '$d.descricao'}}, 'multas': {'$sum': '$multas'}}},
        projetar(['uf', 'ano', 'enquadramento', 'infracao_grupo', 'descricao'], ['multas']), {'$out': 'agg_multas_uf_ano_enquadramento'}]),
    # faixas de 5 km/h de excesso verificado (0 = 0-5 ... 11 = 55-60; 12 = 60+); só velocidade com excesso informado
    'agg_multas_excesso': ('infracoes', [
        {'$group': {'_id': {'uf': UF, 'ano': ANO, 'grupo': '$infracao.grupo',
                            'faixa_ordem': {'$cond': [{'$gte': ['$medidas.excesso_verificado', 0]},
                                                      {'$toInt': {'$min': [12, {'$floor': {'$divide': ['$medidas.excesso_verificado', 5]}}]}}, None]}},
                    'multas': {'$sum': '$medidas.qtd'}}},
        {'$match': {'_id.grupo': 'Velocidade', '_id.uf': {'$ne': None}, '_id.faixa_ordem': {'$ne': None}}},
        {'$group': {'_id': {'uf': '$_id.uf', 'ano': '$_id.ano', 'faixa_ordem': '$_id.faixa_ordem'}, 'multas': {'$sum': '$multas'}}},
        projetar(['uf', 'ano', 'faixa_ordem'], ['multas']), {'$out': 'agg_multas_excesso'}]),
}


def main(nomes):

    db = conectar('WRITER')
    for nome in nomes or AGREGADOS:
        origem, pipeline = AGREGADOS[nome]
        inicio = time.time()
        db[origem].aggregate(pipeline, allowDiskUse=True, hint={'$natural': 1})
        db[nome].create_index([('uf', 1), ('ano', 1)])
        mb = db.command('collStats', nome)['storageSize'] / 1048576
        print(f'{nome}: {db[nome].count_documents({})} documentos, {mb:.1f} MB, {time.time() - inicio:.0f}s', flush=True)


if __name__ == '__main__':
    main(sys.argv[1:])
