# job Spark (YARN): roda as consultas de spark/queries.sql no database dw e grava warehouse/results/<nome>.csv
# uso: spark-submit --master yarn --num-executors 2 --executor-memory 1536m --executor-cores 2 --driver-memory 1g \
#        --conf spark.sql.shuffle.partitions=64 spark/run_queries.py [--only q01_mortos_por_ano ...]
# o Derby embutido aceita uma sessão por vez: não deixe o notebook 08 aberto com o catálogo enquanto o job roda
import argparse
import csv
import sys
import time
from decimal import Decimal
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
for folder in ('src', 'spark'):
    sys.path.insert(0, str(ROOT_DIR / folder))

from common import get_spark
from queries_io import load_queries

QUERIES_PATH = ROOT_DIR / 'spark' / 'queries.sql'
RESULTS_DIR = ROOT_DIR / 'warehouse' / 'results'


# reais com 4 casas fixas (decimais do Spark e doubles saem iguais); o resto como veio
def format_value(value):

    if isinstance(value, (float, Decimal)):
        return f'{round(float(value), 4):.4f}'

    return '' if value is None else value


def main():

    parser = argparse.ArgumentParser(description='Executa as consultas analíticas no Spark SQL.')
    parser.add_argument('--only', nargs='+', help='nomes das consultas a rodar (padrão: todas)')
    parser.add_argument('--out', default=str(RESULTS_DIR))
    args = parser.parse_args()

    queries = load_queries(QUERIES_PATH)
    names = args.only or list(queries)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    spark = get_spark('queries', hive=True)
    spark.sql('USE dw')

    print(f'{"consulta":42s} {"linhas":>7s} {"segundos":>9s}', flush=True)
    for name in names:
        start = time.time()
        df = spark.sql(queries[name])
        rows = df.collect()
        seconds = time.time() - start
        with open(out / f'{name}.csv', 'w', newline='', encoding='utf-8') as file:
            writer = csv.writer(file)
            writer.writerow(df.columns)
            writer.writerows([[format_value(v) for v in row] for row in rows])
        print(f'{name:42s} {len(rows):7d} {seconds:9.1f}', flush=True)
        if not rows:
            print(f'ERRO: {name} retornou vazio', flush=True)
    spark.stop()


if __name__ == '__main__':

    main()
