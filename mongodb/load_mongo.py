# carga do gold (Parquet local) no MongoDB: um documento por linha de fato, com as dimensões embutidas
# uso: python mongodb/load_mongo.py [--so fatos|agregados|indices] [--processos 3]
import argparse
import csv
import os
import re
import sys
import time
from datetime import datetime, timezone
from multiprocessing import Pool
from pathlib import Path

import pyarrow.parquet as pq
from pymongo import ASCENDING, MongoClient
from pymongo.errors import BulkWriteError

ROOT = Path(__file__).resolve().parent.parent
GOLD = ROOT / 'data' / 'gold' / 'part2'
BANCO = 'dw_acidentes_prf'
LOTE = 10_000
PONTO_CONTROLE = 50  # lotes entre gravações do progresso em _carga

# tabela fato do gold -> coleção do MongoDB
COLECOES = {'fato_acidente_pessoa': 'acidentes_pessoas', 'fato_infracao': 'infracoes'}
AGREGADOS = {'agg_uf_mes': 'agg_uf_mes', 'agg_trecho_ano': 'agg_trecho_ano', 'agg_municipio_ano': 'agg_municipio_ano'}

INDICES = {
    'acidentes_pessoas': [
        [('tempo.ano', 1), ('local.uf', 1)],
        [('local.uf', 1), ('tempo.ano', 1), ('tempo.mes', 1)],
        [('trecho.br', 1), ('trecho.km_inicio', 1), ('local.uf', 1)],
    ],
    'infracoes': [
        [('tempo.ano', 1), ('local.uf', 1)],
        [('local.uf', 1), ('tempo.ano', 1), ('tempo.mes', 1)],
        [('trecho.br', 1), ('trecho.km_inicio', 1), ('local.uf', 1)],
        [('infracao.grupo', 1), ('tempo.ano', 1)],
        # cobre q10 (multas de velocidade por UF e mês) sem buscar os documentos
        [('infracao.grupo', 1), ('tempo.ano', 1), ('local.uf', 1), ('tempo.mes', 1)],
    ],
}


def ler_env(caminho=ROOT / '.env'):

    valores = {}
    if caminho.exists():
        for linha in caminho.read_text(encoding='utf-8').splitlines():
            if '=' in linha and not linha.lstrip().startswith('#'):
                chave, valor = linha.split('=', 1)
                valores[chave.strip()] = valor.strip()
    return valores


def conectar(papel='WRITER'):

    uri = os.environ.get(f'MONGO_URI_{papel}') or ler_env().get(f'MONGO_URI_{papel}')
    return MongoClient(uri)[BANCO]


# remove os nulos de um dicionário (documentos só levam campos conhecidos)
def sem_nulos(**campos):

    return {k: v for k, v in campos.items() if v is not None}


def _tabela(nome):

    return pq.read_table(GOLD / nome).to_pylist()


# sub-documentos prontos de cada dimensão, por chave substituta; membros "não informado" (sk < 0 sem atributos) ficam de fora
def carregar_dims():

    def sufixo(municipio, uf):
        return municipio[: -len(f' - {uf}')] if municipio and uf and municipio.endswith(f' - {uf}') else municipio

    dims = {
        'tempo': {}, 'local': {}, 'trecho': {}, 'veiculo': {}, 'causa': {}, 'perfil': {}, 'infracao': {},
    }
    for r in _tabela('dim_tempo'):
        if r['data'] is not None:
            data = datetime(r['data'].year, r['data'].month, r['data'].day)
            dims['tempo'][r['sk_tempo']] = sem_nulos(
                data=data, ano=r['ano'], mes=r['mes'], dia_semana=r['dia_semana'], fim_de_semana=r['fim_de_semana'])
    for r in _tabela('dim_local'):
        dims['local'][r['sk_local']] = sem_nulos(
            codigo_ibge=r['codigo_ibge'], municipio=sufixo(r['municipio'], r['uf']), uf=r['uf'], regiao=r['regiao'])
    for r in _tabela('dim_trecho'):
        if r['br'] is not None:
            dims['trecho'][r['sk_trecho']] = {'br': r['br'], 'km_inicio': r['km_inicio']}
    for r in _tabela('dim_veiculo'):
        if r['veiculo_grupo'] is not None:
            dims['veiculo'][r['sk_veiculo']] = {'grupo': r['veiculo_grupo']}
    for r in _tabela('dim_causa'):
        d = sem_nulos(causa=r['causa_acidente'], grupo=r['causa_grupo'], tipo=r['tipo_acidente'], tipo_grupo=r['tipo_acidente_grupo'])
        if d:
            dims['causa'][r['sk_causa']] = d
    for r in _tabela('dim_perfil'):
        d = sem_nulos(tipo=r['tipo_envolvido'], faixa_etaria=r['faixa_etaria'], sexo=r['sexo'])
        if d:
            dims['perfil'][r['sk_perfil']] = d
    for r in _tabela('dim_infracao'):
        if r['sk_infracao'] >= 0:
            # a descrição (longa) fica só na coleção dim_infracao, referenciada por sk
            dims['infracao'][r['sk_infracao']] = sem_nulos(sk=r['sk_infracao'], enquadramento=r['enquadramento'], grupo=r['infracao_grupo'])
    return dims


# linha de fato (colunas do Parquet + ano, parte e n = posição da linha no arquivo) -> documento com as dimensões embutidas
def fact_to_document(row, table, dims):

    doc = {'_id': f"{row['ano']}-{row['parte']}-{row['n']}"}
    if table == 'fato_acidente_pessoa':
        doc.update(sem_nulos(id_acidente=row['id_acidente'], pesid=row['pesid']))
    doc['tempo'] = dims['tempo'].get(row['sk_tempo']) or {'ano': row['ano']}
    if row['hora'] is not None:
        doc['hora'] = row['hora']
    for chave in ('local', 'trecho', 'veiculo'):
        sub = dims[chave].get(row[f'sk_{chave}'])
        if sub:
            doc[chave] = sub
    if table == 'fato_acidente_pessoa':
        for chave in ('causa', 'perfil'):
            sub = dims[chave].get(row[f'sk_{chave}'])
            if sub:
                doc[chave] = sub
        doc['medidas'] = sem_nulos(morto=row['morto'], ferido_grave=row['ferido_grave'], ferido_leve=row['ferido_leve'],
                                   ileso=row['ileso'], idade=row['idade'])
    else:
        sub = dims['infracao'].get(row['sk_infracao'])
        if sub:
            doc['infracao'] = sub
        doc.update(sem_nulos(abordagem=row['abordagem'], veiculo_estrangeiro=row['veiculo_estrangeiro']))
        doc['medidas'] = sem_nulos(qtd=row['qtd'], excesso_verificado=row['excesso_verificado'],
                                   medicao_considerada=row['medicao_considerada'])
    return doc


def _ano_parte(caminho):

    ano = int(re.search(r'ano=(\d+)', str(caminho)).group(1))
    parte = int(re.search(r'part-(\d+)', Path(caminho).name).group(1))
    return ano, parte


def _inserir(colecao, docs):

    try:
        colecao.insert_many(docs, ordered=False)
    except BulkWriteError as erro:
        # reinserção de documentos já carregados (_id determinístico) é esperada; qualquer outro erro é real
        if any(e['code'] != 11000 for e in erro.details['writeErrors']):
            raise


# carrega um arquivo Parquet de fato; retoma do último ponto de controle e é idempotente (duplicatas ignoradas)
def load_partition(db, table, parquet_path, batch=LOTE, dims=None):

    dims = dims or carregar_dims()
    parquet_path = Path(parquet_path)
    ano, parte = _ano_parte(parquet_path)
    chave = f'{table}/ano={ano}/part-{parte}'
    colecao = db[COLECOES[table]]
    estado = db['_carga'].find_one({'_id': chave}) or {}
    if estado.get('estado') == 'ok':
        return estado['linhas']
    pular = estado.get('linhas', 0) // batch  # lotes já gravados antes da interrupção
    inicio = time.time()
    n = 0
    arquivo = pq.ParquetFile(parquet_path)
    for i, lote in enumerate(arquivo.iter_batches(batch_size=batch)):
        tamanho = lote.num_rows
        if i < pular:
            n += tamanho
            continue
        cols = lote.to_pydict()
        nomes = list(cols)
        docs = []
        for valores in zip(*cols.values()):
            linha = dict(zip(nomes, valores))
            linha.update(ano=ano, parte=parte, n=n)
            docs.append(fact_to_document(linha, table, dims))
            n += 1
        _inserir(colecao, docs)
        if (i + 1) % PONTO_CONTROLE == 0:
            db['_carga'].update_one({'_id': chave}, {'$set': {'estado': 'parcial', 'linhas': n}}, upsert=True)
    db['_carga'].update_one({'_id': chave}, {'$set': {'estado': 'ok', 'linhas': n, 'tempo_s': round(time.time() - inicio, 2),
                                                      'colecao': COLECOES[table]}}, upsert=True)
    return n


_DB = None
_DIMS = None


def _iniciar():

    global _DB, _DIMS
    _DB, _DIMS = conectar(), carregar_dims()


def _tarefa(args):

    table, caminho = args
    inicio = time.time()
    linhas = load_partition(_DB, table, caminho, dims=_DIMS)
    print(f'  {table} {Path(caminho).parent.name}/{Path(caminho).name[:10]}: {linhas:,} linhas em {time.time() - inicio:.0f}s', flush=True)
    return table, linhas


def carregar_fatos(processos=3):

    tarefas = []
    for table in COLECOES:
        tarefas += [(table, p) for p in sorted((GOLD / table).glob('ano=*/*.parquet'))]
    tarefas.sort(key=lambda t: -t[1].stat().st_size)  # arquivos grandes primeiro, para equilibrar os processos
    inicio = time.time()
    totais = {t: 0 for t in COLECOES}
    with Pool(processos, initializer=_iniciar) as pool:
        for table, linhas in pool.imap_unordered(_tarefa, tarefas):
            totais[table] += linhas
    print(f'fatos carregados em {time.time() - inicio:.0f}s: {totais}', flush=True)
    return totais


def carregar_agregados(db):

    tempos = {}
    for nome, colecao in AGREGADOS.items():
        inicio = time.time()
        linhas = pq.read_table(GOLD / nome).to_pylist()
        docs = []
        for r in linhas:
            if 'municipio' in r:
                r['municipio'] = r['municipio'][: -len(f" - {r['uf']}")] if r['municipio'].endswith(f" - {r['uf']}") else r['municipio']
            docs.append(sem_nulos(**r))
        db[colecao].drop()
        for i in range(0, len(docs), LOTE):
            db[colecao].insert_many(docs[i:i + LOTE], ordered=False)
        tempos[colecao] = time.time() - inicio
        print(f'  {colecao}: {len(docs):,} documentos em {tempos[colecao]:.1f}s', flush=True)
    inicio = time.time()
    db['dim_infracao'].drop()
    db['dim_infracao'].insert_many([{'_id': r['sk_infracao'], **sem_nulos(enquadramento=r['enquadramento'], descricao=r['descricao'],
                                                                    grupo=r['infracao_grupo'])}
                                    for r in _tabela('dim_infracao') if r['sk_infracao'] >= 0])
    tempos['dim_infracao'] = time.time() - inicio
    return tempos


def criar_indices(db):

    tempos = {}
    for colecao, lista in INDICES.items():
        inicio = time.time()
        for chaves in lista:
            t0 = time.time()
            db[colecao].create_index(chaves)
            print(f'  índice {colecao} {chaves}: {time.time() - t0:.0f}s', flush=True)
        tempos[colecao] = time.time() - inicio
    for colecao, chaves in {'agg_uf_mes': [('ano', 1), ('uf', 1)], 'agg_trecho_ano': [('uf', 1), ('ano', 1)],
                            'agg_municipio_ano': [('uf', 1), ('ano', 1)]}.items():
        db[colecao].create_index(chaves)
    return tempos


def anotar_l2(colecao, tempo_s, linhas, observacao):

    caminho = ROOT / 'benchmarks' / 'resultados.csv'
    cabecalho = 'experimento,tecnologia,formato,fracao_dados,executores,repeticao,tempo_s,consulta,memoria_mb,shuffle_mb,linhas_resultado,tempo_servidor_ms,observacao'
    novo = not caminho.exists()
    with open(caminho, 'a', newline='', encoding='utf-8') as f:
        if novo:
            f.write(cabecalho + '\n')
        csv.writer(f).writerow(['L2', 'mongodb', 'documento', 1.0, '-', 1, round(tempo_s, 2), colecao, '', '', linhas, '', observacao])


def registrar_tamanhos(db):

    caminho = ROOT / 'warehouse' / 'sizes.csv'
    novo = not caminho.exists()
    stats = db.command('dbstats', scale=1024 * 1024)
    linhas = [('mongodb', 'banco (dados)', stats['dataSize']), ('mongodb', 'banco (armazenado em disco)', stats['storageSize']),
              ('mongodb', 'banco (índices)', stats['indexSize'])]
    for colecao in sorted(db.list_collection_names()):
        if colecao.startswith('_'):
            continue
        c = db.command('collstats', colecao, scale=1024 * 1024)
        linhas += [('mongodb', f'{colecao} (armazenado em disco)', c['storageSize']), ('mongodb', f'{colecao} (índices)', c['totalIndexSize'])]
    with open(caminho, 'a', newline='', encoding='utf-8') as f:
        if novo:
            f.write('tecnologia,objeto,tamanho_mb\n')
        for tec, objeto, mb in linhas:
            csv.writer(f).writerow([tec, objeto, round(mb, 1)])


def main():

    ap = argparse.ArgumentParser()
    ap.add_argument('--so', choices=['fatos', 'agregados', 'indices', 'tamanhos'])
    ap.add_argument('--processos', type=int, default=3)
    args = ap.parse_args()
    db = conectar()
    if args.so in (None, 'agregados'):
        print('agregados', flush=True)
        for colecao, t in carregar_agregados(db).items():
            anotar_l2(colecao, t, db[colecao].count_documents({}), 'carga em Python (pyarrow), lotes de 10 mil')
    if args.so in (None, 'fatos'):
        print('fatos', flush=True)
        inicio = time.time()
        totais = carregar_fatos(args.processos)
        total = time.time() - inicio
        for table, linhas in totais.items():
            tempo = sum(e.get('tempo_s', 0) for e in db['_carga'].find({'colecao': COLECOES[table]}))
            anotar_l2(COLECOES[table], tempo, linhas, f'soma do tempo dos arquivos ({args.processos} processos; parede total {total:.0f}s para as duas coleções)')
    if args.so in (None, 'indices'):
        print('índices', flush=True)
        for colecao, t in criar_indices(db).items():
            anotar_l2(f'{colecao}.indices', t, db[colecao].estimated_document_count(), 'criação dos índices após a carga')
    if args.so in (None, 'tamanhos'):
        registrar_tamanhos(db)


if __name__ == '__main__':
    sys.exit(main())
