# job Spark (YARN): bronze da PRF no HDFS -> silver de acidentes (people, accidents, accident_causes, population)
# uso: spark-submit --master yarn --num-executors 2 --executor-memory 1536m --executor-cores 2 --driver-memory 1g \
#        --py-files src/mappings.py,src/config.py,src/cleaning.py,spark/common.py,spark/cleaning_spark.py spark/silver_accidents.py
import argparse
import csv
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
for folder in ('src', 'spark'):
    sys.path.insert(0, str(ROOT_DIR / folder))

import pandas as pd
from pyspark import StorageLevel
from pyspark.sql import functions as F

from build_silver import consolidate_log, merge_cleaning_log
from cleaning_spark import build_municipality_lookup, build_population, clean_dataset
from common import ACCIDENTS_ALL_CAUSES_SCHEMA, ACCIDENTS_BY_PERSON_SCHEMA, BRONZE, SILVER, get_spark
from config import METADATA_PATH, PRF_DATASETS

REPORTS_DIR = ROOT_DIR / 'reports'
SPARK_RUNS_DIR = REPORTS_DIR / 'spark_runs'  # métricas dos jobs (stages, tempos)
DATA_QUALITY_DIR = REPORTS_DIR / 'data_quality'  # log de limpeza
SCHEMAS = {'all_causes': ACCIDENTS_ALL_CAUSES_SCHEMA, 'by_person': ACCIDENTS_BY_PERSON_SCHEMA}


# separador de cada ano, da metadata da coleta (se faltar, vale a regra: até 2015 vírgula, depois ponto e vírgula)
def separators(dataset, years):

    found = {}
    if METADATA_PATH.exists():
        with open(METADATA_PATH, newline='', encoding='utf-8') as file:
            for row in csv.DictReader(file):
                if row.get('fonte') == 'PRF' and row.get('conjunto') == dataset and row.get('ano'):
                    found[int(row['ano'])] = row['separador']

    return {year: found.get(year) or (',' if dataset == 'by_person' and year <= 2015 else ';') for year in years}


# lê os CSVs originais (latin-1) como texto, um grupo por separador, e marca a ordem das linhas no arquivo
def load_raw(spark, dataset, years):

    groups = {}
    for year, sep in separators(dataset, years).items():
        groups.setdefault(sep, []).append(f'{BRONZE}/prf/accidents_{dataset}/ano={year}')

    frames = []
    for sep, paths in groups.items():
        df = spark.read.csv(
            paths, schema=SCHEMAS[dataset], sep=sep, header=True, encoding='ISO-8859-1',
            quote='"', escape='"', multiLine=False
        )
        # o polars da Parte 1 guarda campo vazio como '' (nunca nulo), então o Spark também (conta certo as ausentes do log)
        df = df.na.fill('')
        # o índice da linha vem logo após a leitura: dentro de cada arquivo ele segue a ordem do CSV
        df = df.withColumn('_row', F.monotonically_increasing_id()).withColumn(
            '_arquivo', F.input_file_name()
        ).withColumn('ano', F.regexp_extract('_arquivo', r'ano=(\d{4})', 1).cast('int')).withColumn(
            'arquivo_origem', F.regexp_extract('_arquivo', r'([^/]+)$', 1)
        ).drop('_arquivo')
        frames.append(df)

    df = frames[0]
    for other in frames[1:]:
        df = df.unionByName(other)

    return df


# o log de ingestão começa com "_" e o Spark/Hadoop ignoram esses arquivos nas leituras; por isso vai pela API do HDFS
def read_ingestion(spark):

    jvm = spark.sparkContext._jvm
    path = jvm.org.apache.hadoop.fs.Path(f'{BRONZE}/prf/_ingestao.csv')
    fs = path.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
    text = jvm.org.apache.commons.io.IOUtils.toString(fs.open(path), 'UTF-8')
    rows = list(csv.reader(text.splitlines()))

    return spark.createDataFrame(rows[1:], rows[0])


def save_stages(spark, path):

    sc = spark.sparkContext
    url = f'{sc.uiWebUrl}/api/v1/applications/{sc.applicationId}/stages'
    with urllib.request.urlopen(url, timeout=30) as response:
        stages = json.load(response)

    df = pd.DataFrame([{
        'stage_id': s['stageId'], 'descricao': s['name'][:80], 'status': s['status'], 'tarefas': s['numTasks'],
        'tempo_s': round((s.get('executorRunTime') or 0) / 1000, 1), 'entrada_mb': round(s['inputBytes'] / 1024 ** 2, 1),
        'saida_mb': round(s['outputBytes'] / 1024 ** 2, 1), 'shuffle_leitura_mb': round(s['shuffleReadBytes'] / 1024 ** 2, 1),
        'shuffle_escrita_mb': round(s['shuffleWriteBytes'] / 1024 ** 2, 1)
    } for s in sorted(stages, key=lambda s: s['stageId'])])
    df.to_csv(path, index=False)

    return len(df)


def main():

    parser = argparse.ArgumentParser(description='Silver de acidentes da PRF em Spark (bronze lida do HDFS).')
    parser.add_argument('--years', type=int, nargs='+', help='restringe a esses anos (para testes)')
    parser.add_argument('--out', default=SILVER, help='destino da silver (padrão: /datalake/silver no HDFS)')
    parser.add_argument('--log', default=str(DATA_QUALITY_DIR / 'cleaning_log_spark.csv'))
    args = parser.parse_args()

    spark = get_spark('silver_acidentes')
    spark.conf.set('spark.sql.sources.partitionOverwriteMode', 'dynamic')
    start = time.time()

    df_municipalities = spark.read.parquet(f'{BRONZE}/ibge/municipalities.parquet')
    df_population = spark.read.parquet(f'{BRONZE}/ibge/population.parquet')
    df_ingest = read_ingestion(spark)
    df_lookup = build_municipality_lookup(df_municipalities).persist()

    log_rows = []
    for dataset, config in PRF_DATASETS.items():
        years = [y for y in config['years'] if args.years is None or y in args.years]
        if not years:
            continue

        step = time.time()
        df_raw = load_raw(spark, dataset, years).persist(StorageLevel.MEMORY_AND_DISK)
        n_raw = df_raw.count()
        df_people, df_accidents, df_causes, log = clean_dataset(df_raw, dataset, df_lookup, df_ingest)

        df_people.write.mode('overwrite').partitionBy('ano').parquet(f'{args.out}/people')
        df_accidents.write.mode('overwrite').partitionBy('ano').parquet(f'{args.out}/accidents')
        if df_causes is not None:
            df_causes.write.mode('overwrite').partitionBy('ano').parquet(f'{args.out}/accident_causes')

        log_rows.extend(log)
        print(f"{dataset}: {n_raw} linhas brutas, {df_accidents.count()} acidentes ({time.time() - step:.0f} s)", flush=True)

        df_people.unpersist()
        df_accidents.unpersist()
        df_raw.unpersist()

    if args.years is None:
        df_pop, pop_log = build_population(df_population, df_municipalities)
        df_pop.write.mode('overwrite').partitionBy('ano').parquet(f'{args.out}/population')
        log_rows.append(pop_log)

    df_log = consolidate_log(log_rows)
    df_log = merge_cleaning_log(df_log, args.log, fines=False)

    elapsed = time.time() - start
    n_stages = save_stages(spark, SPARK_RUNS_DIR / 'spark_silver_stages.csv')
    (SPARK_RUNS_DIR / 'spark_silver_job.json').write_text(json.dumps({
        'aplicacao': spark.sparkContext.applicationId, 'tempo_total_s': round(elapsed, 1), 'estagios': n_stages
    }, indent=2))
    print(f"\nSilver em {args.out}; log em {args.log}; {elapsed:.0f} s em {n_stages} estágios", flush=True)
    spark.stop()


if __name__ == '__main__':

    main()
