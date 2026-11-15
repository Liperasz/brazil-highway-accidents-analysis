import polars as pl

from config import IBGE_DIR, PRF_DIR, PRF_DATASETS


def scan_dataset(dataset):

    return (
        pl.scan_parquet(PRF_DIR / f'accidents_{dataset}' / '*' / '*.parquet', hive_partitioning=True)
        .with_columns(pl.lit(dataset).alias('conjunto'))
    )


# lê a bronze da prf (um conjunto ou os dois juntos, com as colunas que faltam em um deles como nulas)
def load_prf(dataset=None, lazy=False):

    datasets = [dataset] if dataset else list(PRF_DATASETS)
    lf = pl.concat([scan_dataset(name) for name in datasets], how='diagonal_relaxed')

    return lf if lazy else lf.collect()


# visão por pessoa do conjunto 2017+ (mesmo critério da prf no arquivo "por pessoa":
# só a causa principal e o primeiro tipo de acidente)
def person_view(df_all_causes):

    return df_all_causes.filter(
        (pl.col('causa_principal') == 'Sim') & (pl.col('ordem_tipo_acidente') == '1')
    )


def load_population():

    return pl.read_parquet(IBGE_DIR / 'population.parquet')


def load_municipalities():

    return pl.read_parquet(IBGE_DIR / 'municipalities.parquet')
