# experimento E0: leitura do CSV da bronze com schema explícito x inferSchema (anexa em benchmarks/resultados.csv)
# uso: spark-submit --master yarn --num-executors 2 --executor-memory 1536m --executor-cores 2 --driver-memory 1g \
#        --py-files spark/common.py spark/benchmark_e0.py
import csv
import statistics
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / 'spark'))

from pyspark.sql import functions as F

from common import ACCIDENTS_ALL_CAUSES_SCHEMA, BRONZE, get_spark

RESULTS = ROOT_DIR / 'benchmarks' / 'resultados.csv'
COLUMNS = [
    'experimento', 'tecnologia', 'formato', 'fracao_dados', 'executores', 'repeticao', 'tempo_s', 'consulta',
    'memoria_mb', 'shuffle_mb', 'linhas_resultado', 'tempo_servidor_ms', 'observacao'
]
YEAR = 2024
REPETITIONS = 5
PATH = f'{BRONZE}/prf/accidents_all_causes/ano={YEAR}'


def read(spark, infer):

    options = dict(sep=';', header=True, encoding='ISO-8859-1', quote='"', escape='"')
    if infer:
        return spark.read.csv(PATH, inferSchema=True, **options)

    return spark.read.csv(PATH, schema=ACCIDENTS_ALL_CAUSES_SCHEMA, **options)


def main():

    spark = get_spark('e0_schema_explicito_vs_infer')
    rows = []

    for label, infer in [('esquema explícito', False), ('inferSchema', True)]:
        # repetição 0 é o aquecimento (descartado das medianas)
        for repetition in range(REPETITIONS + 1):
            start = time.time()
            # a leitura inclui a inferência (que faz uma passada extra); o max(length) de todas as colunas força o parse completo (count(*) sozinho poda as colunas)
            df = read(spark, infer)
            count = df.agg(F.count(F.lit(1)), *[F.max(F.length(F.col(c))) for c in ACCIDENTS_ALL_CAUSES_SCHEMA.names]).first()[0]
            elapsed = time.time() - start
            rows.append({
                'experimento': 'E0', 'tecnologia': 'Spark', 'formato': 'CSV', 'fracao_dados': f'1/19 (ano {YEAR}, todas as causas)',
                'executores': 2, 'repeticao': repetition, 'tempo_s': round(elapsed, 2),
                'consulta': f'leitura + max(length) de todas as colunas com {label}', 'linhas_resultado': count,
                'observacao': 'aquecimento' if repetition == 0 else label
            })
            print(f"{label} rep {repetition}: {elapsed:.1f} s", flush=True)

    RESULTS.parent.mkdir(exist_ok=True)
    new_file = not RESULTS.exists() or RESULTS.stat().st_size == 0
    with open(RESULTS, 'a', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        if new_file:
            writer.writeheader()
        writer.writerows(rows)

    for label in ('esquema explícito', 'inferSchema'):
        times = [r['tempo_s'] for r in rows if r['observacao'] == label]
        print(f"mediana {label}: {statistics.median(times):.1f} s")
    spark.stop()


if __name__ == '__main__':

    main()
