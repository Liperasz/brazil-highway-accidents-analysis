# jobs locais (polars/pandas no venv do host) dos experimentos E1 e E6, cada um em um processo novo para o pico de memória ser só dele;
# um vigia derruba o processo se o RSS passar do limite e registra "falha_memoria" (o host de 14 GB não pode travar)
# uso: python benchmarks/local_jobs.py <job> [--years ...] [--limite-gb 8]; imprime uma linha "BENCH_JSON {...}"
import argparse
import json
import os
import resource
import shutil
import sys
import threading
import time
from pathlib import Path

import psutil

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / 'src'))

FINES_DIR = ROOT_DIR / 'data' / 'interim' / 'silver_fines'
SCRATCH = ROOT_DIR / 'data' / 'interim' / 'bench_e1_polars'
STATE = {'inicio': 0.0}


def pico_mb():

    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


def emit(payload):

    print('BENCH_JSON ' + json.dumps(payload, ensure_ascii=False), flush=True)


def vigia(limite_mb):

    proc = psutil.Process()
    while True:
        rss = proc.memory_info().rss / 1024 ** 2
        if rss > limite_mb:
            emit({'tempo_s': round(time.perf_counter() - STATE['inicio'], 3), 'linhas': None, 'memoria_mb': round(rss, 1), 'falha': 'falha_memoria',
                  'detalhe': f'RSS passou de {limite_mb:.0f} MB e o processo foi interrompido'})
            os._exit(0)
        time.sleep(0.1)


def job_e1_polars(years):

    import polars as pl

    from cleaning import build_municipality_lookup, clean_year
    from config import PRF_DATASETS, PRF_DIR
    from load import load_municipalities

    shutil.rmtree(SCRATCH, ignore_errors=True)
    start = time.perf_counter()
    df_lookup = build_municipality_lookup(load_municipalities())
    total = 0
    for dataset, config in PRF_DATASETS.items():
        for year in [y for y in config['years'] if y in years]:
            df_raw = pl.read_parquet(PRF_DIR / f'accidents_{dataset}' / f'ano={year}' / 'part-0.parquet')
            df_people, df_accidents, df_causes, _ = clean_year(df_raw, dataset, year, df_lookup)
            for table, df in (('people', df_people), ('accidents', df_accidents), ('accident_causes', df_causes)):
                if df is not None:
                    path = SCRATCH / table / f'ano={year}' / 'part-0.parquet'
                    path.parent.mkdir(parents=True, exist_ok=True)
                    df.write_parquet(path, compression='zstd')
            total += df_people.height
    seconds = time.perf_counter() - start
    shutil.rmtree(SCRATCH, ignore_errors=True)

    return seconds, total


COLUNAS = ['ano', 'uf', 'infracao_grupo', 'enquadramento']


# agregação das multas igual à do Spark (spark/bench_jobs.py): multas e enquadramentos distintos por ano, UF e grupo
def job_fines(engine):

    start = time.perf_counter()
    if engine == 'pandas':
        import pandas as pd

        df = pd.read_parquet(FINES_DIR, columns=COLUNAS)
        out = df.groupby(['ano', 'uf', 'infracao_grupo'], observed=True, dropna=False).agg(
            multas=('enquadramento', 'size'), enquadramentos=('enquadramento', 'nunique'))
        rows = len(out)
    else:
        import polars as pl

        out = (pl.scan_parquet(FINES_DIR / '*' / '*.parquet', hive_partitioning=True).select(COLUNAS)
               .group_by('ano', 'uf', 'infracao_grupo').agg(pl.len().alias('multas'), pl.col('enquadramento').n_unique().alias('enquadramentos'))
               .collect())
        rows = out.height

    return time.perf_counter() - start, rows


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument('job', choices=['e1_polars', 'fines_pandas', 'fines_polars'])
    parser.add_argument('--years', type=int, nargs='*', default=[])
    parser.add_argument('--limite-gb', type=float, default=8.0)
    args = parser.parse_args()

    STATE['inicio'] = time.perf_counter()
    threading.Thread(target=vigia, args=(args.limite_gb * 1024,), daemon=True).start()
    if args.job == 'e1_polars':
        seconds, rows = job_e1_polars(set(args.years))
    else:
        seconds, rows = job_fines(args.job.split('_')[1])
    emit({'tempo_s': round(seconds, 3), 'linhas': rows, 'memoria_mb': pico_mb(), 'falha': None})


if __name__ == '__main__':

    main()
