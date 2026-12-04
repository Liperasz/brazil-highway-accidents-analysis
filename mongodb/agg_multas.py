# cria a coleção agg_multas_uf_grupo_ano (multas por UF, grupo de infração e ano) para o painel; idempotente ($out recria a coleção)
# uso: python mongodb/agg_multas.py  (usa o usuário de carga do .env; leva alguns minutos: lê o índice de 92 milhões de multas)
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from load_mongo import conectar

PIPELINE = [
    {'$group': {'_id': {'uf': '$local.uf', 'ano': '$tempo.ano', 'infracao_grupo': {'$ifNull': ['$infracao.grupo', 'Não informado']}},
                'multas': {'$sum': 1}}},
    {'$project': {'_id': 0, 'uf': '$_id.uf', 'ano': '$_id.ano', 'infracao_grupo': '$_id.infracao_grupo', 'multas': 1}},
    {'$out': 'agg_multas_uf_grupo_ano'},
]

if __name__ == '__main__':
    db = conectar('WRITER')
    inicio = time.time()
    db['infracoes'].aggregate(PIPELINE, allowDiskUse=True)
    db['agg_multas_uf_grupo_ano'].create_index([('uf', 1), ('ano', 1)])
    print(f'agg_multas_uf_grupo_ano: {db["agg_multas_uf_grupo_ano"].count_documents({})} documentos em {time.time() - inicio:.0f}s')
