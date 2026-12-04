# resumo de explain("executionStats") dos pipelines principais -> mongodb/explain/<nome>.txt
# uso: python mongodb/explain_pipelines.py
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from load_mongo import conectar  # noqa: E402
from pipelines import PIPELINES  # noqa: E402

SAIDA = Path(__file__).resolve().parent / 'explain'

# (rótulo, pipeline, filtros): consultas inteiras do SQL e variações com filtro do painel
CASOS = [
    ('q01_mortos_por_ano', 'q01_mortos_por_ano', {}),
    ('q01_filtro_pr_2020_2025', 'q01_mortos_por_ano', {'ufs': ['PR'], 'ano_ini': 2020, 'ano_fim': 2025}),
    ('q04_letalidade_por_causa_grupo', 'q04_letalidade_por_causa_grupo', {}),
    ('q05_letalidade_hora_dia_semana_pr', 'q05_letalidade_hora_dia_semana', {'ufs': ['PR']}),
    ('q07_multas_por_grupo_ano', 'q07_multas_por_grupo_ano', {}),
    ('q07_filtro_velocidade_pr', 'q07_multas_por_grupo_ano', {'categoria': 'Velocidade', 'ufs': ['PR']}),
]


def plano(no, saida):

    no = no.get('queryPlan', no)  # plano SBE (MongoDB 8) guarda a árvore em queryPlan
    saida.append(no['stage'] + (f" [{no['indexName']}]" if 'indexName' in no else ''))
    for filho in ([no['inputStage']] if 'inputStage' in no else []) + no.get('inputStages', []):
        plano(filho, saida)


def resumir(db, colecao, pipeline):

    r = db.command('explain', {'aggregate': colecao, 'pipeline': pipeline, 'cursor': {}, 'allowDiskUse': True}, verbosity='executionStats')
    cursor = r['stages'][0]['$cursor'] if 'stages' in r else r
    stats = cursor['executionStats']
    etapas = []
    plano(cursor['queryPlanner']['winningPlan'], etapas)
    return {'plano_vencedor': etapas, 'chaves_examinadas': stats['totalKeysExamined'], 'documentos_examinados': stats['totalDocsExamined'],
            'documentos_devolvidos_ao_agrupamento': stats['nReturned'], 'tempo_ms': stats['executionTimeMillis']}


def main():

    db = conectar('READER')
    SAIDA.mkdir(exist_ok=True)
    casos = list(CASOS)
    for rotulo, nome, filtros in casos:
        colecao, pipeline = PIPELINES[nome](**filtros)
        resumo = resumir(db, colecao, pipeline)
        resumo.update(coleção=colecao, filtros=filtros)
        (SAIDA / f'{rotulo}.json').write_text(json.dumps(resumo, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(rotulo, resumo['plano_vencedor'], resumo['chaves_examinadas'], resumo['documentos_examinados'], resumo['tempo_ms'], flush=True)
    # a q10 usa $lookup correlacionado; o explain do filtro interno (uma UF, um ano, um mês) mostra o índice coberto
    filtro = {'infracao.grupo': 'Velocidade', 'tempo.ano': 2025, 'local.uf': 'PR', 'tempo.mes': 6}
    resumo = resumir(db, 'infracoes', [{'$match': filtro}, {'$count': 'n'}])
    resumo.update(coleção='infracoes', filtros=filtro)
    (SAIDA / 'q10_lookup_interno.json').write_text(json.dumps(resumo, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('q10_lookup_interno', resumo['plano_vencedor'], resumo['chaves_examinadas'], resumo['documentos_examinados'], resumo['tempo_ms'])


if __name__ == '__main__':
    main()
