# experimentos E1 a E6 (anexa em benchmarks/resultados.csv; nunca reescreve linhas antigas). A repetição 0 é o aquecimento (observacao=aquecimento).
# uso: python benchmarks/run_benchmarks.py --experiment E1 [--reps 6] [--only spark|polars|...]   e   python benchmarks/run_benchmarks.py --check
# fases (a RAM de 14 GB não comporta tudo junto): cluster ligado (E1 spark, E2, E3, E4 spark, E5 arquivos, E6 spark) e depois só serving
# (E1 polars, E4 postgres/mongo, E5 bancos, E6 polars/pandas)
import argparse
import csv
import fcntl
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
for folder in ('src', 'supabase', 'mongodb'):
    sys.path.insert(0, str(ROOT_DIR / folder))

RESULTS = ROOT_DIR / 'benchmarks' / 'resultados.csv'
SIZES = ROOT_DIR / 'warehouse' / 'sizes.csv'
LOGS = ROOT_DIR / 'logs'
COLUMNS = ['experimento', 'tecnologia', 'formato', 'fracao_dados', 'executores', 'repeticao', 'tempo_s', 'consulta', 'memoria_mb', 'shuffle_mb',
           'linhas_resultado', 'tempo_servidor_ms', 'observacao']
PYTHON = sys.executable
LOCAL_JOBS = ROOT_DIR / 'benchmarks' / 'local_jobs.py'

# fração dos dados do E1 = conjunto de anos (da bronze, os dois conjuntos juntos) cujas linhas brutas somam essa parte do total de 7,4 milhões
E1_FRACTIONS = {'0.1': [2025], '0.5': [2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025], '1.0': None}
E2_EXECUTORS = [1, 2, 4]
E3_QUERIES = ['q02_taxa_mortos_uf_2025', 'q06_top10_trechos_pr_mortos', 'q08_fiscalizacao_quartis_trecho']
PY_FILES = ('src/mappings.py,src/config.py,src/cleaning.py,src/build_silver.py,src/queries_io.py,spark/common.py,spark/cleaning_spark.py,'
            'spark/silver_accidents.py')
SPARK_BASE = ['docker', 'compose', 'exec', '-T', 'spark-client', '/opt/spark/bin/spark-submit', '--master', 'yarn', '--driver-memory', '1g',
              '--conf', 'spark.sql.shuffle.partitions=64', '--conf', 'spark.executor.heartbeatInterval=2s', '--py-files', PY_FILES]
# 2 executores de 2 núcleos e 1536m (mesmo perfil dos jobs de silver e gold)
SPARK_STD = ['--num-executors', '2', '--executor-memory', '1536m', '--executor-cores', '2']


def append_rows(rows):

    with open(RESULTS, 'a', newline='', encoding='utf-8') as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        if RESULTS.stat().st_size == 0:
            writer.writeheader()
        writer.writerows([{c: r.get(c, '') for c in COLUMNS} for r in rows])
        file.flush()
        fcntl.flock(file, fcntl.LOCK_UN)


# quantas linhas já existem para a configuração (retoma de onde parou, sem duplicar)
def already_done(experiment, tecnologia, formato, fracao, executores, consulta):

    if not RESULTS.exists():
        return 0
    df = pd.read_csv(RESULTS, dtype=str, keep_default_na=False)
    mask = ((df.experimento == experiment) & (df.tecnologia == tecnologia) & (df.formato == formato) & (df.fracao_dados == str(fracao))
            & (df.executores == str(executores)) & (df.consulta == consulta))

    return int(mask.sum())


def row(experiment, tecnologia, formato, fracao, executores, rep, consulta, tempo, linhas, memoria='', shuffle='', servidor='', obs=''):

    return {'experimento': experiment, 'tecnologia': tecnologia, 'formato': formato, 'fracao_dados': fracao, 'executores': executores,
            'repeticao': rep, 'tempo_s': '' if tempo is None else round(tempo, 3), 'consulta': consulta, 'memoria_mb': memoria,
            'shuffle_mb': shuffle, 'linhas_resultado': '' if linhas is None else linhas, 'tempo_servidor_ms': servidor,
            'observacao': 'aquecimento' if rep == 0 and not obs else ('aquecimento; ' + obs if rep == 0 else obs)}


def parse_json(text):

    for line in reversed(text.splitlines()):
        if line.startswith('BENCH_JSON '):
            return json.loads(line[len('BENCH_JSON '):])
    raise RuntimeError('o job não imprimiu BENCH_JSON:\n' + text[-3000:])


def run_spark(job_args, conf=None, executors=SPARK_STD):

    cmd = SPARK_BASE[:-2] + (conf or []) + SPARK_BASE[-2:] + executors + ['spark/bench_jobs.py'] + job_args
    start = time.perf_counter()
    proc = subprocess.run(cmd, cwd=ROOT_DIR, capture_output=True, text=True)
    total = time.perf_counter() - start
    if proc.returncode != 0:
        raise RuntimeError(f'spark-submit falhou ({proc.returncode}):\n' + proc.stdout[-2000:] + proc.stderr[-3000:])
    payload = parse_json(proc.stdout)
    payload['total_submit_s'] = round(total, 1)

    return payload


def run_local(job, extra=None):

    proc = subprocess.run([PYTHON, str(LOCAL_JOBS), job] + (extra or []), cwd=ROOT_DIR, capture_output=True, text=True)
    if proc.returncode != 0 and 'BENCH_JSON' not in proc.stdout:
        # o Python caiu sozinho (por exemplo MemoryError): conta como falha de memória se a mensagem disser isso
        text = proc.stderr
        falha = 'falha_memoria' if ('MemoryError' in text or 'Killed' in text or proc.returncode in (-9, 137)) else 'erro'
        return {'tempo_s': None, 'linhas': None, 'memoria_mb': '', 'falha': falha, 'detalhe': text[-500:]}

    return parse_json(proc.stdout)


def config_loop(experiment, tecnologia, formato, fracao, executores, consulta, reps, action, extra_obs=''):

    done = already_done(experiment, tecnologia, formato, fracao, executores, consulta)
    if done >= reps:
        print(f'{experiment} {tecnologia} {fracao} {executores} {consulta}: já feito ({done} linhas), pulando', flush=True)
        return
    for rep in range(reps):
        result = action(rep)
        obs = '; '.join(x for x in (extra_obs, result.get('obs', ''), result.get('falha') or '') if x)
        append_rows([row(experiment, tecnologia, formato, fracao, executores, rep, consulta, result.get('tempo_s'), result.get('linhas'),
                         result.get('memoria_mb', ''), result.get('shuffle_mb', ''), result.get('servidor', ''), obs)])
        print(f'{experiment} {tecnologia} {fracao} {executores} {consulta} rep {rep}: {result.get("tempo_s")} s {result.get("falha") or ""}', flush=True)


def raw_rows(years):

    manifest = json.loads((ROOT_DIR / 'data' / 'bronze' / 'prf' / '_manifest.json').read_text(encoding='utf-8'))
    total = sum(v['rows'] for d in ('all_causes', 'by_person') for v in manifest[d].values())
    part = sum(v['rows'] for d in ('all_causes', 'by_person') for y, v in manifest[d].items() if years is None or int(y) in years)

    return part, total


def e1_years(fraction):

    return E1_FRACTIONS[fraction] or list(range(2007, 2026))


def e1(reps, only):

    for fraction in E1_FRACTIONS:
        years = e1_years(fraction)
        part, total = raw_rows(years)
        obs = f'anos {years[0]}-{years[-1]}; {part} de {total} linhas brutas ({part / total:.1%}); grava parquet em scratch'
        if only in (None, 'spark'):
            def action(rep):
                payload = run_spark(['e1', '--years'] + [str(y) for y in years])
                payload['obs'] = obs + f'; tempo dentro do app (sem subida, submit total {payload["total_submit_s"]} s)'
                return payload
            config_loop('E1', 'PySpark-YARN', 'CSV (HDFS)', fraction, 2, 'limpeza dos acidentes (Parte 1)', reps, action)
        if only in (None, 'polars'):
            def action(rep):
                payload = run_local('e1_polars', ['--years'] + [str(y) for y in years])
                payload['obs'] = obs
                return payload
            config_loop('E1', 'polars', 'Parquet (local)', fraction, '-', 'limpeza dos acidentes (Parte 1)', reps, action)


def e2(reps, only):

    conf_base = ['--conf', 'spark.executor.memoryOverhead=256m', '--conf', 'spark.yarn.am.memory=512m', '--conf', 'spark.yarn.am.memoryOverhead=256m']
    for n in E2_EXECUTORS:
        executors = ['--num-executors', str(n), '--executor-memory', '768m', '--executor-cores', '1']

        def action(rep, executors=executors):
            payload = run_spark(['e2'], conf_base, executors)
            payload['obs'] = f'tempo dentro do app (submit total {payload["total_submit_s"]} s)'
            return payload
        config_loop('E2', 'PySpark-YARN', 'Parquet silver (HDFS)', '1.0', n, 'agregação das multas por ano, UF e grupo', reps, action,
                    'executores de 1 núcleo, 768m + 256m de overhead (4 cabem nos 2 workers)')


def e3(reps, only):

    for query in E3_QUERIES:
        for camada in ('silver', 'gold'):
            def action(rep, query=query, camada=camada):
                payload = run_spark(['e3', '--query', query, '--camada', camada])
                payload['obs'] = f'tempo dentro do app (submit total {payload["total_submit_s"]} s)'
                return payload
            config_loop('E3', 'Spark SQL', f'Parquet {camada} (HDFS)', '1.0', 2, query, reps, action)


def e4_spark(reps):

    names = list(queries_names())
    if all(already_done('E4', 'Spark SQL', 'Parquet gold (HDFS)', '1.0', 2, n) >= reps for n in names):
        print('E4 Spark: já feito, pulando')
        return
    for rep in range(reps):
        payload = run_spark(['e4'])
        for name in names:
            r = payload[name]
            append_rows([row('E4', 'Spark SQL', 'Parquet gold (HDFS)', '1.0', 2, rep, name, r['tempo_s'], r['linhas'], r['memoria_mb'], r['shuffle_mb'],
                             '', f'tempo dentro do app, um app por repetição com as 10 consultas em sequência; tarefas={r["tarefas"]}')])
        print(f'E4 Spark rep {rep}: ' + ', '.join(f'{n[:3]}={payload[n]["tempo_s"]}' for n in names), flush=True)


def queries_names():

    from queries_io import load_queries

    return load_queries(ROOT_DIR / 'supabase' / 'consultas.sql').keys()


def e4_postgres(reps):

    import psutil

    from load_postgres import connect
    from queries_io import load_queries

    queries = load_queries(ROOT_DIR / 'supabase' / 'consultas.sql')
    proc = psutil.Process()
    for rep in range(reps):
        conn = connect(user_key='PG_READER_USER', password_key='PG_READER_PASSWORD', autocommit=True)
        conn.execute('DISCARD ALL')
        for name, sql in queries.items():
            if already_done('E4', 'PostgreSQL', 'gold relacional (dw)', '1.0', '-', name) >= reps:
                continue
            start = time.perf_counter()
            rows = conn.execute(sql).fetchall()
            seconds = time.perf_counter() - start
            plan = conn.execute('EXPLAIN (ANALYZE, FORMAT JSON) ' + sql).fetchone()[0][0]
            append_rows([row('E4', 'PostgreSQL', 'gold relacional (dw)', '1.0', '-', rep, name, seconds, len(rows), round(proc.memory_info().rss / 1024 ** 2, 1), '',
                             round(plan['Execution Time'], 1), 'DISCARD ALL antes de cada repetição; cache do SO não limpo; tempo do cliente = execução + fetchall')])
        conn.close()
        print(f'E4 PostgreSQL rep {rep} ok', flush=True)


def mongo_server_ms(db, collection, pipeline):

    r = db.command('explain', {'aggregate': collection, 'pipeline': pipeline, 'cursor': {}, 'allowDiskUse': True}, verbosity='executionStats')
    if 'executionStats' in r:
        return r['executionStats']['executionTimeMillis']
    if 'stages' in r:
        return r['stages'][0]['$cursor']['executionStats']['executionTimeMillis']

    return None


def e4_mongo(reps):

    import psutil

    from load_mongo import conectar
    from pipelines import COLUNAS, PIPELINES

    proc = psutil.Process()
    heavy = ('q01_mortos_por_ano', 'q07_multas_por_grupo_ano')
    db = conectar('READER')
    for rep in range(reps):
        for name in PIPELINES:
            if already_done('E4', 'MongoDB', 'documentos (dw_acidentes_prf)', '1.0', '-', name) >= reps:
                continue
            collection, pipeline = PIPELINES[name]()
            start = time.perf_counter()
            rows = list(db[collection].aggregate(pipeline, allowDiskUse=True))
            seconds = time.perf_counter() - start
            # o explain reexecuta a consulta; nas duas sem filtro (1 min cada) só nas repetições 1 e 2 para caber no tempo
            server = '' if (name in heavy and rep not in (1, 2)) else mongo_server_ms(db, collection, pipeline)
            obs = 'sem planCacheClear (o usuário leitor não tem permissão e o root não foi usado); cache do SO e do WiredTiger não limpos; aquecimento descartado'
            if name in heavy:
                obs += '; tempo do servidor (explain) só nas repetições 1 e 2'
            append_rows([row('E4', 'MongoDB', 'documentos (dw_acidentes_prf)', '1.0', '-', rep, name, seconds, len(rows),
                             round(proc.memory_info().rss / 1024 ** 2, 1), '', server, obs)])
        print(f'E4 MongoDB rep {rep} ok', flush=True)


def e4(reps, only):

    if only in (None, 'spark'):
        e4_spark(reps)
    if only in (None, 'postgres'):
        e4_postgres(reps)
    if only in (None, 'mongo'):
        e4_mongo(reps)


def du_bytes(path):

    return sum(f.stat().st_size for f in Path(path).rglob('*') if f.is_file())


def hdfs_bytes(path):

    out = subprocess.run(['docker', 'compose', 'exec', '-T', 'spark-client', 'hdfs', 'dfs', '-du', '-s', path], cwd=ROOT_DIR, capture_output=True, text=True, check=True)

    return int(out.stdout.split()[0])


def csv_raw_mb():

    meta = pd.read_csv(ROOT_DIR / 'reports' / 'data_quality' / 'collection_metadata.csv')
    meta = meta[meta.fonte == 'PRF']

    return float(meta.tamanho_csv_mb.sum())


def e5(only):

    mb = lambda n: round(n / 1024 ** 2, 1)
    items = []
    if only in (None, 'arquivos'):
        data = ROOT_DIR / 'data'
        items += [
            ('CSV', 'CSV bruto original (acidentes + multas, metadados da coleta)', csv_raw_mb()),
            ('CSV (HDFS)', 'bronze no HDFS (CSV copiado, 1 réplica)', mb(hdfs_bytes('/datalake/bronze/prf'))),
            ('Parquet', 'bronze local da Parte 1 (só acidentes, texto)', mb(du_bytes(data / 'bronze' / 'prf' / 'accidents_all_causes') + du_bytes(data / 'bronze' / 'prf' / 'accidents_by_person'))),
            ('Parquet (HDFS)', 'silver no HDFS (acidentes + multas, snappy, 1 réplica)', mb(hdfs_bytes('/datalake/silver'))),
            ('Parquet (HDFS)', 'gold no HDFS (1 réplica)', mb(hdfs_bytes('/datalake/gold'))),
            ('Parquet', 'gold local (export para as cargas)', mb(du_bytes(data / 'gold' / 'part2'))),
        ]
    if only in (None, 'bancos'):
        from load_mongo import conectar
        from load_postgres import connect

        conn = connect(user_key='PG_READER_USER', password_key='PG_READER_PASSWORD', autocommit=True)
        pg = conn.execute('SELECT pg_database_size(current_database())').fetchone()[0]
        conn.close()
        stats = conectar('READER').command('dbstats', scale=1024 * 1024)
        items += [('PostgreSQL', 'banco prf (tabelas + índices + views materializadas)', mb(pg)),
                  ('MongoDB', 'banco dw_acidentes_prf (dados em disco + índices)', round(stats['storageSize'] + stats['indexSize'], 1))]
    rows, sizes = [], []
    for fmt, label, size in items:
        rows.append(row('E5', fmt.split(' ')[0], fmt, '1.0', '-', 1, label, None, None, obs=f'tamanho_mb={size}'))
        sizes.append(['formatos', label, size])
    append_rows(rows)
    with open(SIZES, 'a', newline='', encoding='utf-8') as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        csv.writer(file).writerows(sizes)
        fcntl.flock(file, fcntl.LOCK_UN)
    for r in rows:
        print('E5', r['consulta'], r['observacao'], flush=True)


def e6(reps, only):

    if only in (None, 'spark'):
        def action(rep):
            payload = run_spark(['e6'])
            payload['obs'] = f'tempo dentro do app (submit total {payload["total_submit_s"]} s)'
            return payload
        config_loop('E6', 'PySpark-YARN', 'Parquet silver (HDFS)', '1.0', 2, 'leitura + groupby das multas', reps, action)
    for engine in ('polars', 'pandas'):
        if only in (None, engine):
            def action(rep, engine=engine):
                payload = run_local(f'fines_{engine}')
                payload['obs'] = 'vigia: processo interrompido se o RSS passar de 8 GB' if engine == 'pandas' else ''
                return payload
            config_loop('E6', engine, 'Parquet silver (local)', '1.0', '-', 'leitura + groupby das multas', reps, action)


# confere que cada configuração tem pelo menos 5 repetições medidas além do aquecimento
def check():

    df = pd.read_csv(RESULTS, dtype=str, keep_default_na=False)
    df = df[df.experimento.str.match(r'^E[0-6]$') & (df.experimento != 'E5')]
    measured = df[~df.observacao.str.startswith('aquecimento')]
    keys = ['experimento', 'tecnologia', 'formato', 'fracao_dados', 'executores', 'consulta']
    counts = measured.groupby(keys).size().rename('medidas').reset_index()
    bad = counts[counts.medidas < 5]
    print(counts.to_string(index=False))
    print('\nconfigurações com menos de 5 repetições medidas:', 'nenhuma' if bad.empty else '')
    if not bad.empty:
        print(bad.to_string(index=False))

    return bad.empty


def main():

    parser = argparse.ArgumentParser(description='Experimentos E1 a E6.')
    parser.add_argument('--experiment', choices=['E1', 'E2', 'E3', 'E4', 'E5', 'E6'])
    parser.add_argument('--reps', type=int, default=6, help='repetições por configuração, contando o aquecimento (a primeira)')
    parser.add_argument('--only', help='restringe a uma tecnologia/parte: spark, polars, pandas, postgres, mongo, arquivos, bancos')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()

    LOGS.mkdir(exist_ok=True)
    if args.check:
        sys.exit(0 if check() else 1)
    {'E1': e1, 'E2': e2, 'E3': e3, 'E4': e4, 'E6': e6}.get(args.experiment, lambda reps, only: e5(only))(args.reps, args.only)
    check()


if __name__ == '__main__':

    main()
