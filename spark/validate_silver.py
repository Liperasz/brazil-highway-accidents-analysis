# validação: silver do Spark (HDFS) x silver da Parte 1 (data/silver), por ano e por tabela
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
for folder in ('src', 'spark'):
    sys.path.insert(0, str(ROOT_DIR / folder))

import pandas as pd
import polars as pl
from pyspark.sql import functions as F

from common import SILVER
from config import DATA_DIR

LOCAL_SILVER = DATA_DIR / 'silver'
TABLES = ['people', 'accidents', 'accident_causes']


# contagens do silver local (Parte 1): linhas, soma de mortos e nulos de cada coluna, por ano
def local_metrics(table):

    lf = pl.scan_parquet(LOCAL_SILVER / table / '*' / '*.parquet', hive_partitioning=True)
    columns = [c for c in lf.collect_schema().names() if c != 'ano']
    aggs = [pl.len().alias('linhas')] + [pl.col(c).null_count().alias(f'nulos_{c}') for c in columns]
    if 'mortos' in columns:
        aggs.append(pl.col('mortos').sum().alias('soma_mortos'))
    elif 'morto' in columns:
        aggs.append(pl.col('morto').sum().alias('soma_mortos'))

    return lf.group_by('ano').agg(aggs).sort('ano').collect().to_pandas().set_index('ano')


def spark_metrics(spark, table, columns, base):

    df = spark.read.parquet(f'{base}/{table}')
    aggs = [F.count(F.lit(1)).alias('linhas')] + [F.sum(F.col(c).isNull().cast('int')).alias(f'nulos_{c}') for c in columns]
    if 'mortos' in columns:
        aggs.append(F.sum(F.col('mortos').cast('long')).alias('soma_mortos'))
    elif 'morto' in columns:
        aggs.append(F.sum(F.col('morto').cast('int')).alias('soma_mortos'))
    rows = df.groupBy('ano').agg(*aggs).orderBy('ano').collect()

    return pd.DataFrame([r.asDict() for r in rows]).set_index('ano')


# devolve uma linha por (tabela, ano, métrica) com valor da Parte 1, do Spark e a diferença
def compare(spark, base=SILVER, years=None):

    out = []
    for table in TABLES:
        local = local_metrics(table)
        columns = [c[len('nulos_'):] for c in local.columns if c.startswith('nulos_')]
        remote = spark_metrics(spark, table, columns, base)
        if years:
            local = local[local.index.isin(years)]
        remote = remote.reindex(local.index)

        for year in local.index:
            for metric in local.columns:
                a, b = int(local.loc[year, metric]), int(remote.loc[year, metric]) if pd.notna(remote.loc[year, metric]) else None
                out.append({'tabela': table, 'ano': int(year), 'metrica': metric, 'parte1': a, 'spark': b, 'diferenca': None if b is None else b - a})

    return pd.DataFrame(out)


if __name__ == '__main__':

    from common import get_spark

    spark = get_spark('validacao_silver')
    years = [int(y) for y in sys.argv[2:]] or None
    df = compare(spark, sys.argv[1] if len(sys.argv) > 1 else SILVER, years)
    bad = df[(df['diferenca'] != 0)]
    print(f"{len(df)} comparações, {len(bad)} com diferença")
    print(bad.to_string())
    spark.stop()
