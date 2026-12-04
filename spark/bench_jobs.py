# jobs Spark (YARN) dos experimentos de benchmarks/run_benchmarks.py; cada execução é um app novo e imprime uma linha "BENCH_JSON {...}"
# uso: spark-submit --master yarn ... --py-files src/mappings.py,src/config.py,src/cleaning.py,src/build_silver.py,src/queries_io.py,spark/common.py,spark/cleaning_spark.py,spark/silver_accidents.py \
#        spark/bench_jobs.py <job> [opções]
# jobs: e1 (limpeza dos acidentes, --years), e2 e e6 (agregação das multas na silver), e3 (silver x gold), e4 (as 10 consultas no gold)
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
for folder in ('src', 'spark'):
    sys.path.insert(0, str(ROOT_DIR / folder))

from pyspark.sql import functions as F

from common import BRONZE, HDFS, SILVER, get_spark
from queries_io import load_queries

SCRATCH = f'{HDFS}/tmp/bench_e1'


def api(spark, path):

    sc = spark.sparkContext
    with urllib.request.urlopen(f'{sc.uiWebUrl}/api/v1/applications/{sc.applicationId}/{path}', timeout=30) as response:
        return json.load(response)


# totais acumulados do app até agora (shuffle em MB, tarefas) e pico de heap dos executores (MB)
def snapshot(spark):

    stages = api(spark, 'stages')
    shuffle = sum(s['shuffleReadBytes'] + s['shuffleWriteBytes'] for s in stages) / 1024 ** 2
    tasks = sum(s['numCompleteTasks'] for s in stages)
    peak = 0.0
    try:
        peak = sum(e.get('peakMemoryMetrics', {}).get('JVMHeapMemory', 0) for e in api(spark, 'allexecutors') if e['id'] != 'driver') / 1024 ** 2
    except Exception:
        pass

    return {'shuffle_mb': shuffle, 'tarefas': tasks, 'memoria_mb': peak}


def delta(before, after):

    return {'shuffle_mb': round(after['shuffle_mb'] - before['shuffle_mb'], 1), 'tarefas': after['tarefas'] - before['tarefas'],
            'memoria_mb': round(after['memoria_mb'], 1)}


def emit(payload):

    print('BENCH_JSON ' + json.dumps(payload, ensure_ascii=False), flush=True)


def timed(spark, fn):

    before = snapshot(spark)
    start = time.perf_counter()
    rows = fn()
    seconds = time.perf_counter() - start
    time.sleep(3)  # o REST e as métricas dos executores (batimento de 2 s) atualizam com atraso; não entra no tempo medido

    return {'tempo_s': round(seconds, 3), 'linhas': rows, **delta(before, snapshot(spark))}


def job_e1(spark, args):

    from cleaning_spark import build_municipality_lookup, clean_dataset
    from config import PRF_DATASETS
    from silver_accidents import load_raw, read_ingestion

    def run():

        df_lookup = build_municipality_lookup(spark.read.parquet(f'{BRONZE}/ibge/municipalities.parquet')).persist()
        df_ingest = read_ingestion(spark)
        total = 0
        for dataset in PRF_DATASETS:
            years = [y for y in PRF_DATASETS[dataset]['years'] if y in args.years]
            if not years:
                continue
            df_people, df_accidents, df_causes, _ = clean_dataset(load_raw(spark, dataset, years), dataset, df_lookup, df_ingest)
            df_people.write.mode('overwrite').partitionBy('ano').parquet(f'{SCRATCH}/people')
            df_accidents.write.mode('overwrite').partitionBy('ano').parquet(f'{SCRATCH}/accidents')
            if df_causes is not None:
                df_causes.write.mode('overwrite').partitionBy('ano').parquet(f'{SCRATCH}/accident_causes')
            total += spark.read.parquet(f'{SCRATCH}/people').count()
            spark.catalog.clearCache()

        return total

    return timed(spark, run)


# agregação das multas (mesma do pandas/polars do E6): multas por ano, UF e grupo e enquadramentos distintos
def job_fines(spark, args):

    def run():

        df = spark.read.parquet(f'{SILVER}/fines')
        out = df.groupBy('ano', 'uf', 'infracao_grupo').agg(F.count(F.lit(1)).alias('multas'), F.countDistinct('enquadramento').alias('enquadramentos'))

        return len(out.collect())

    return timed(spark, run)


# consultas do gold sobre a silver (E3): mesmo resultado das consultas q02, q06 e q08 de queries.sql
SILVER_SQL = {
    'q02_taxa_mortos_uf_2025': """
        with pessoas as (
            select uf, max(regiao) as regiao, sum(mortos) as mortos from s_accidents where ano = 2025 and uf is not null group by uf
        ), pop as (
            select uf, max(populacao) as populacao from s_population where nivel = 'uf' and ano = 2025 group by uf
        )
        select rank() over (order by round(100000.0 * p.mortos / q.populacao, 4) desc) as posicao, p.uf, p.regiao, p.mortos, q.populacao,
               round(100000.0 * p.mortos / q.populacao, 4) as taxa_mortos_100k
        from pessoas p join pop q on q.uf = p.uf
        order by taxa_mortos_100k desc, p.uf""",
    'q06_top10_trechos_pr_mortos': """
        select cast(br as int) as br, cast(floor(km / 10) * 10 as int) as km_inicio, cast(floor(km / 10) * 10 as int) + 10 as km_fim,
               count(*) as acidentes, sum(mortos) as mortos
        from s_accidents
        where uf = 'PR' and ano between 2017 and 2025 and br is not null and km is not null
        group by cast(br as int), cast(floor(km / 10) * 10 as int)
        order by mortos desc, br, km_inicio
        limit 10""",
    'q08_fiscalizacao_quartis_trecho': """
        with acc as (
            select uf, cast(br as int) as br, cast(floor(km / 10) * 10 as int) as km_inicio, ano, count(*) as acidentes, sum(mortos) as mortos
            from s_accidents where uf is not null and br is not null and km is not null group by 1, 2, 3, 4
        ), fin as (
            select uf, cast(br as int) as br, km_inicio, ano, count(*) as infracoes
            from s_fines where uf is not null and br is not null and km_inicio is not null group by 1, 2, 3, 4
        ), agg as (
            select coalesce(a.uf, f.uf) as uf, coalesce(a.br, f.br) as br, coalesce(a.km_inicio, f.km_inicio) as km_inicio,
                   coalesce(a.ano, f.ano) as ano, coalesce(a.mortos, 0) as mortos, coalesce(f.infracoes, 0) as infracoes
            from acc a full join fin f on a.uf = f.uf and a.br = f.br and a.km_inicio = f.km_inicio and a.ano = f.ano
        ), anos_multa as (
            select ano from agg group by ano having sum(infracoes) > 0
        ), trechos as (
            select a.uf, a.br, a.km_inicio, sum(a.infracoes) as infracoes, sum(a.mortos) as mortos, count(*) as trecho_anos
            from agg a join anos_multa m on m.ano = a.ano group by a.uf, a.br, a.km_inicio
        ), quartis as (
            select t.*, ntile(4) over (order by t.infracoes, t.uf, t.br, t.km_inicio) as quartil from trechos t
        )
        select q.quartil, count(*) as trechos, min(q.infracoes) as min_multas_trecho, max(q.infracoes) as max_multas_trecho,
               sum(q.trecho_anos) as trecho_anos, sum(q.mortos) as mortos, round(1.0 * sum(q.mortos) / sum(q.trecho_anos), 4) as media_mortos_trecho_ano
        from quartis q group by q.quartil order by q.quartil""",
}


def job_e3(spark, args):

    queries = load_queries(ROOT_DIR / 'spark' / 'queries.sql')
    name = args.query
    if args.camada == 'silver':
        spark.read.parquet(f'{SILVER}/accidents').createOrReplaceTempView('s_accidents')
        spark.read.parquet(f'{SILVER}/population').createOrReplaceTempView('s_population')
        spark.read.parquet(f'{SILVER}/fines').createOrReplaceTempView('s_fines')
        sql = SILVER_SQL[name]
    else:
        spark.sql('USE dw')
        sql = queries[name]
    spark.catalog.clearCache()

    result = timed(spark, lambda: len(spark.sql(sql).collect()))
    if args.salvar:
        spark.sql(sql).toPandas().to_csv(args.salvar, index=False)

    return result


# E4: as 10 consultas no gold, uma depois da outra no mesmo app (cache limpo entre elas); devolve a medida de cada uma
def job_e4(spark, args):

    spark.sql('USE dw')
    queries = load_queries(ROOT_DIR / 'spark' / 'queries.sql')
    out = {}
    for name, sql in queries.items():
        spark.catalog.clearCache()
        out[name] = timed(spark, lambda: len(spark.sql(sql).collect()))
        print(name, out[name], flush=True)

    return out


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument('job', choices=['e1', 'e2', 'e3', 'e4', 'e6'])
    parser.add_argument('--years', type=int, nargs='*', default=[])
    parser.add_argument('--query')
    parser.add_argument('--camada', choices=['silver', 'gold'])
    parser.add_argument('--salvar')
    args = parser.parse_args()

    spark = get_spark(f'bench_{args.job}', hive=args.job in ('e3', 'e4'))
    job = {'e1': job_e1, 'e2': job_fines, 'e6': job_fines, 'e3': job_e3, 'e4': job_e4}[args.job]
    result = job(spark, args)
    result['aplicacao'] = spark.sparkContext.applicationId
    result['executores_pedidos'] = spark.conf.get('spark.executor.instances', '?')
    emit(result)
    spark.stop()


if __name__ == '__main__':

    main()
