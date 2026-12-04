# carga do gold (Parquet local de data/gold/part2) no PostgreSQL via COPY ... FROM STDIN, retomável por (tabela, partição)
# uso: python supabase/load_postgres.py [--tables dim_tempo fato_infracao ...] [--skip-post]
# ordem: dimensões -> fatos -> agregados -> índices/FKs/views materializadas/ANALYZE (supabase/post_load.sql)
import argparse
import csv
import fcntl
import os
import sys
import time
from pathlib import Path

import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

ROOT_DIR = Path(__file__).resolve().parent.parent
GOLD_DIR = ROOT_DIR / 'data' / 'gold' / 'part2'
SCHEMA_SQL = ROOT_DIR / 'supabase' / 'schema.sql'
POST_LOAD_SQL = ROOT_DIR / 'supabase' / 'post_load.sql'
BENCHMARKS = ROOT_DIR / 'benchmarks' / 'resultados.csv'
BENCH_HEADER = ['experimento', 'tecnologia', 'formato', 'fracao_dados', 'executores', 'repeticao', 'tempo_s', 'consulta',
                'memoria_mb', 'shuffle_mb', 'linhas_resultado', 'tempo_servidor_ms', 'observacao']

DIMENSIONS = ['dim_tempo', 'dim_local', 'dim_trecho', 'dim_veiculo', 'dim_causa', 'dim_perfil', 'dim_infracao']
FACTS = ['fato_acidente_pessoa', 'fato_infracao']
AGGREGATES = ['agg_uf_mes', 'agg_trecho_ano', 'agg_municipio_ano']
PARTITIONED = set(FACTS)
BATCH_ROWS = 500_000


# lê o .env da raiz (sem python-dotenv); variáveis já exportadas têm prioridade
def load_env():

    env = {}
    path = ROOT_DIR / '.env'
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                env[key.strip()] = value.strip()
    env.update({k: v for k, v in os.environ.items() if k.startswith('PG_')})

    return env


def connect(user_key='PG_ADMIN_USER', password_key='PG_ADMIN_PASSWORD', **kwargs):

    import psycopg

    env = load_env()

    return psycopg.connect(host=env.get('PG_HOST', 'localhost'), port=env.get('PG_PORT', '5432'), dbname=env.get('PG_DB', 'prf'),
                           user=env[user_key], password=env[password_key], **kwargs)


# partições que ainda faltam carregar, na ordem original
def pending_partitions(all_partitions, done):

    return [p for p in all_partitions if p not in done]


# controle de carga em <schema>._carga: o registro entra na mesma transação do COPY, então partição pela metade nunca conta como feita
class LoadState:

    def __init__(self, conn, schema='dw'):

        self.conn = conn
        self.schema = schema

    def done(self, table):

        rows = self.conn.execute(f'SELECT particao FROM {self.schema}._carga WHERE tabela = %s', (table,)).fetchall()

        return {row[0] for row in rows}

    def mark(self, table, partition, rows, seconds):

        self.conn.execute(f'INSERT INTO {self.schema}._carga (tabela, particao, linhas, segundos) VALUES (%s, %s, %s, %s) '
                          'ON CONFLICT (tabela, particao) DO UPDATE SET linhas = EXCLUDED.linhas, segundos = EXCLUDED.segundos, '
                          'concluido_em = now()', (table, partition, rows, round(seconds, 2)))


# {partição: [arquivos Parquet]}; tabelas não particionadas têm a partição única "tudo"
def list_partitions(parquet_dir, table):

    base = Path(parquet_dir)
    if table in PARTITIONED:
        folders = sorted(p for p in base.glob('ano=*') if p.is_dir())

        return {p.name: sorted(p.glob('*.parquet')) for p in folders}

    return {'tudo': sorted(base.glob('*.parquet'))}


# lotes do Parquet serializados como CSV pelo pyarrow (C++); valores quoted ("") x nulos vazios mantêm NULL distinto de string vazia
def csv_chunks(files, year):

    options = pacsv.WriteOptions(include_header=False, quoting_style='all_valid')
    for file in files:
        for batch in pq.ParquetFile(file).iter_batches(batch_size=BATCH_ROWS):
            table = pa.Table.from_batches([batch])
            if year is not None:
                table = table.append_column('ano', pa.array([year] * table.num_rows, pa.int16()))
            sink = pa.BufferOutputStream()
            pacsv.write_csv(table, sink, options)
            yield table.num_rows, sink.getvalue().to_pybytes()


def load_table(conn, table, parquet_dir, state, schema='dw'):

    partitions = list_partitions(parquet_dir, table)
    todo = pending_partitions(list(partitions), state.done(table))
    total = 0
    for name in todo:
        files = partitions[name]
        if not files:
            continue
        year = int(name.split('=')[1]) if table in PARTITIONED else None
        columns = list(pq.read_schema(files[0]).names) + (['ano'] if year is not None else [])
        start = time.time()
        rows = 0
        with conn.transaction():
            with conn.cursor() as cur:
                with cur.copy(f"COPY {schema}.{table} ({', '.join(columns)}) FROM STDIN WITH (FORMAT csv)") as copy:
                    for n, data in csv_chunks(files, year):
                        copy.write(data)
                        rows += n
            state.mark(table, name, rows, time.time() - start)
        total += rows
        print(f'  {table} {name}: {rows:,} linhas em {time.time() - start:.1f} s', flush=True)

    return total


# acrescenta uma linha em benchmarks/resultados.csv (append com trava; nunca reescreve o arquivo)
def append_benchmark(table, seconds, rows, note):

    row = ['L1', 'postgres', 'postgres', 1.0, '-', 0, round(seconds, 2), table, '', '', rows, '', note]
    with open(BENCHMARKS, 'a+', newline='', encoding='utf-8') as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        file.seek(0, os.SEEK_END)
        if file.tell() == 0:
            csv.writer(file).writerow(BENCH_HEADER)
        csv.writer(file).writerow(row)
        file.flush()
        fcntl.flock(file, fcntl.LOCK_UN)


def main():

    parser = argparse.ArgumentParser(description='Carrega o gold no PostgreSQL.')
    parser.add_argument('--tables', nargs='+', default=DIMENSIONS + FACTS + AGGREGATES)
    parser.add_argument('--skip-post', action='store_true', help='não cria índices/FKs/views')
    args = parser.parse_args()

    conn = connect(autocommit=True)
    # durante a carga o commit não espera o fsync do WAL (seguro: a carga é retomável)
    conn.execute('SET synchronous_commit = off')
    conn.execute(SCHEMA_SQL.read_text(encoding='utf-8'))
    state = LoadState(conn)
    t0 = time.time()
    for table in args.tables:
        start = time.time()
        rows = load_table(conn, table, GOLD_DIR / table, state)
        seconds = time.time() - start
        print(f'{table}: {rows:,} linhas novas em {seconds:.1f} s', flush=True)
        if rows:
            append_benchmark(table, seconds, rows, 'COPY csv via pyarrow, sem índices, synchronous_commit=off')
    print(f'carga total: {time.time() - t0:.1f} s', flush=True)

    if not args.skip_post:
        start = time.time()
        conn.execute(POST_LOAD_SQL.read_text(encoding='utf-8'))
        seconds = time.time() - start
        print(f'índices, FKs, views e ANALYZE: {seconds:.1f} s', flush=True)
        append_benchmark('pos_carga', seconds, '', 'PKs + índices + FKs (NOT VALID/VALIDATE) + views materializadas + ANALYZE')
    conn.close()


if __name__ == '__main__':
    sys.exit(main())
