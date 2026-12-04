import argparse
from pathlib import Path

import pandas as pd
import polars as pl

from cleaning import STEPS, build_municipality_lookup, build_population, clean_year
from config import DATA_DIR, DATA_QUALITY_DIR, PRF_DATASETS, PRF_DIR
from load import load_municipalities, load_population


SILVER_DIR = DATA_DIR / 'silver'
GOLD_DIR = DATA_DIR / 'gold'
LOG_PATH = DATA_QUALITY_DIR / 'cleaning_log.csv'


def write_partition(df, table, year):

    path = SILVER_DIR / table / f'ano={year}' / 'part-0.parquet'
    path.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(path, compression='zstd')


# soma as linhas de log de todos os anos e junta o texto de cada decisão
def consolidate_log(log_rows):

    df = pd.DataFrame(log_rows).groupby('etapa', sort=False)[['linhas_antes', 'linhas_depois', 'linhas_afetadas']].sum()
    df = df.reindex([key for key in STEPS if key in df.index])

    df.insert(0, 'problema', [STEPS[key][0] for key in df.index])
    df.insert(1, 'decisao', [STEPS[key][1] for key in df.index])
    df.insert(2, 'justificativa', [STEPS[key][2] for key in df.index])
    df['pct_afetado'] = (df['linhas_afetadas'] / df['linhas_antes'] * 100).round(2)

    return df.reset_index()


# junta as linhas novas ao log existente sem apagar as do outro job: cada job é dono só das suas (multa_* = multas, o resto = acidentes)
def merge_cleaning_log(df_new, path, fines):

    path = Path(path)
    is_fines = lambda etapa: etapa.astype(str).str.startswith('multa_')
    if path.exists():
        old = pd.read_csv(path)
        # as linhas antigas mantidas são as do outro job
        keep = old[~is_fines(old['etapa'])] if fines else old[is_fines(old['etapa'])]
        own = df_new[is_fines(df_new['etapa'])] if fines else df_new[~is_fines(df_new['etapa'])]
        df_new = pd.concat([keep, own] if fines else [own, keep], ignore_index=True)
    df_new.to_csv(path, index=False)

    return df_new


# taxas por uf e por município a partir da tabela de acidentes (lida em modo lazy)
def build_gold(df_population):

    lf_accidents = pl.scan_parquet(SILVER_DIR / 'accidents' / '*' / '*.parquet', hive_partitioning=True)
    totals = [
        pl.len().alias('acidentes'),
        pl.col('pessoas').sum().alias('pessoas'),
        pl.col('mortos').sum().alias('mortos'),
        (pl.col('feridos_graves') + pl.col('feridos_leves')).sum().alias('feridos')
    ]

    for level, key in [('uf', 'uf'), ('municipio', 'codigo_ibge')]:
        df_pop = df_population.filter(pl.col('nivel') == level).select(
            pl.col('uf' if level == 'uf' else 'codigo_ibge').alias(key),
            pl.col('ano').cast(pl.Int64),
            'populacao'
        )
        df = (
            lf_accidents.filter(pl.col(key).is_not_null())
            .group_by(pl.col(key).cast(pl.String), 'ano')
            .agg(totals)
            .collect()
            .join(df_pop, on=[key, 'ano'], how='left')
            .with_columns(
                taxa_mortos_100k=pl.col('mortos') / pl.col('populacao') * 100_000,
                taxa_acidentes_100k=pl.col('acidentes') / pl.col('populacao') * 100_000
            )
            .sort(key, 'ano')
        )

        GOLD_DIR.mkdir(parents=True, exist_ok=True)
        df.write_parquet(GOLD_DIR / f'{level}_year.parquet', compression='zstd')
        print(f"gold {level}_year: {df.height} linhas, {df['populacao'].null_count()} sem população")


def main():

    parser = argparse.ArgumentParser(description='Gera a camada silver (e as agregações gold) a partir da bronze.')
    parser.add_argument('--years', type=int, nargs='+', help='restringe a esses anos (o log fica só com eles)')
    args = parser.parse_args()

    df_municipalities = load_municipalities()
    df_lookup = build_municipality_lookup(df_municipalities)

    log_rows = []
    for dataset, config in PRF_DATASETS.items():
        years = [year for year in config['years'] if args.years is None or year in args.years]

        # um ano por vez pra não carregar a bronze inteira na memória
        for year in years:
            df_raw = pl.read_parquet(PRF_DIR / f'accidents_{dataset}' / f'ano={year}' / 'part-0.parquet')
            df_people, df_accidents, df_causes, log = clean_year(df_raw, dataset, year, df_lookup)

            write_partition(df_people, 'people', year)
            write_partition(df_accidents, 'accidents', year)
            if df_causes is not None:
                write_partition(df_causes, 'accident_causes', year)

            log_rows.extend(log)
            print(f"{dataset} {year}: {df_raw.height} -> {df_people.height} pessoas, {df_accidents.height} acidentes")

    # população com 2023 interpolado
    df_population, population_log = build_population(load_population(), df_municipalities)
    SILVER_DIR.mkdir(parents=True, exist_ok=True)
    df_population.write_parquet(SILVER_DIR / 'population.parquet', compression='zstd')
    log_rows.append(population_log)

    build_gold(df_population)

    df_log = consolidate_log(log_rows)
    df_log.to_csv(LOG_PATH, index=False)
    print(f"\nLog de limpeza salvo em {LOG_PATH} ({len(df_log)} decisões)")


if __name__ == '__main__':

    main()
