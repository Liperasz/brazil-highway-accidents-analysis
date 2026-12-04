# job Spark (YARN): silver do HDFS -> gold (constelação de fatos: fato_acidente_pessoa e fato_infracao, 6 dimensões, 3 agregados)
# e registro das tabelas no catálogo (database dw, metastore Derby embutido)
# uso: spark-submit --master yarn --num-executors 2 --executor-memory 1536m --executor-cores 2 --driver-memory 1g \
#        --conf spark.sql.shuffle.partitions=64 \
#        --py-files src/mappings.py,src/config.py,src/cleaning.py,src/build_silver.py,spark/common.py,spark/cleaning_spark.py,spark/fines_rules.py,spark/silver_fines.py,spark/silver_accidents.py \
#        spark/gold.py [--tables dim_local fato_infracao ...]
# o Derby embutido aceita uma sessão por vez: não deixe o notebook 08 aberto com o catálogo enquanto o job roda (e vice-versa)
import argparse
import json
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
for folder in ('src', 'spark'):
    sys.path.insert(0, str(ROOT_DIR / folder))

from pyspark.sql import Window
from pyspark.sql import functions as F

from common import GOLD, SILVER, get_spark
from config import UF_REGIONS

REPORTS_DIR = ROOT_DIR / 'reports'
SPARK_RUNS_DIR = REPORTS_DIR / 'spark_runs'  # métricas dos jobs (stages, tempos)

# código IBGE de cada UF (a linha "Município não informado" da UF usa sk_local = -código; PR = -41)
UF_IBGE = {
    'RO': 11, 'AC': 12, 'AM': 13, 'RR': 14, 'PA': 15, 'AP': 16, 'TO': 17, 'MA': 21, 'PI': 22, 'CE': 23, 'RN': 24, 'PB': 25,
    'PE': 26, 'AL': 27, 'SE': 28, 'BA': 29, 'MG': 31, 'ES': 32, 'RJ': 33, 'SP': 35, 'PR': 41, 'SC': 42, 'RS': 43,
    'MS': 50, 'MT': 51, 'GO': 52, 'DF': 53
}

# período coberto pela dimensão de tempo (acidentes e multas, 2007-2025)
DATE_START, DATE_END = '2007-01-01', '2025-12-31'
WEEKDAYS_SUNDAY_FIRST = ['domingo', 'segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado']

DIMENSIONS = ['dim_tempo', 'dim_local', 'dim_trecho', 'dim_veiculo', 'dim_causa', 'dim_perfil', 'dim_infracao']
FACTS = ['fato_acidente_pessoa', 'fato_infracao']
AGGREGATES = ['agg_uf_mes', 'agg_trecho_ano', 'agg_municipio_ano']
PARTITIONED = ['fato_acidente_pessoa', 'fato_infracao']


def map_expr(mapping, column):

    entries = [x for k, v in mapping.items() for x in (F.lit(k), F.lit(v))]

    return F.create_map(*entries)[F.col(column)]


# acrescenta a chave substituta: dense_rank sobre a chave natural ordenada (estável entre execuções)
def add_sk(df, keys, sk):

    return df.withColumn(sk, F.dense_rank().over(Window.orderBy(*keys)).cast('int'))


# membro desconhecido (-1): colunas nulas, exceto as que vierem em overrides
def with_unknown(df, sk, overrides=None):

    overrides = overrides or {}
    columns = [F.lit(-1).cast('int').alias(sk)] + [
        (F.lit(overrides[f.name]) if f.name in overrides else F.lit(None)).cast(f.dataType).alias(f.name)
        for f in df.schema.fields if f.name != sk
    ]

    return df.unionByName(df.sparkSession.range(1).select(*columns))


# dimensão por combinação distinta das chaves naturais; linhas com todas as chaves nulas viram o membro -1
def simple_dim(df, keys, sk, overrides=None):

    not_all_null = F.coalesce(*[F.when(F.col(k).isNotNull(), F.lit(True)) for k in keys]) if len(keys) > 1 else F.col(keys[0]).isNotNull()
    distinct = df.select(*keys).distinct().where(F.coalesce(not_all_null, F.lit(False)))
    dim = add_sk(distinct, keys, sk).select(sk, *keys)

    return with_unknown(dim, sk, overrides)


# troca as colunas naturais pela chave da dimensão (junção com broadcast e igualdade que aceita nulo; sem par = -1)
def join_dim(df, dim, keys, sk):

    renamed = dim.where(F.col(sk) != -1).select(sk, *[F.col(k).alias(f'_d_{k}') for k in keys])
    cond = F.lit(True)
    for key in keys:
        cond = cond & df[key].eqNullSafe(renamed[f'_d_{key}'])
    joined = df.join(F.broadcast(renamed), cond, 'left')

    return joined.withColumn(sk, F.coalesce(F.col(sk), F.lit(-1))).drop(*[f'_d_{k}' for k in keys])


def trecho_start(km):

    return (F.floor(F.col(km) / 10) * 10).cast('int')


def build_dim_tempo(spark):

    df = spark.sql(f"select explode(sequence(to_date('{DATE_START}'), to_date('{DATE_END}'), interval 1 day)) as data")
    weekday = F.array(*[F.lit(x) for x in WEEKDAYS_SUNDAY_FIRST])[F.dayofweek('data') - 1]
    dim = df.select(
        F.date_format('data', 'yyyyMMdd').cast('int').alias('sk_tempo'), 'data', F.year('data').alias('ano'),
        F.month('data').alias('mes'), F.trunc('data', 'month').alias('ano_mes'), F.quarter('data').alias('trimestre'),
        weekday.alias('dia_semana'), F.dayofweek('data').isin(1, 7).alias('fim_de_semana')
    )

    return with_unknown(dim, 'sk_tempo')


def build_dim_local(df_people, df_fines, df_pop):

    # municípios da população do IBGE (nome oficial) e, para códigos fora dela, o nome visto nos fatos (prioridade menor)
    pop = df_pop.where(F.col('nivel') == 'municipio').select('codigo_ibge', F.col('nome').alias('municipio'), 'uf', F.lit(0).alias('_p'))
    seen = df_people.select('codigo_ibge', 'municipio', 'uf').unionByName(df_fines.select('codigo_ibge', 'municipio', 'uf')).where(
        F.col('codigo_ibge').isNotNull()
    ).withColumn('_p', F.lit(1))
    both = pop.unionByName(seen).groupBy('codigo_ibge').agg(F.min(F.struct('_p', 'municipio', 'uf')).alias('s'))
    dim = both.select('codigo_ibge', F.col('s.municipio').alias('municipio'), F.col('s.uf').alias('uf'))
    dim = dim.withColumn('regiao', map_expr(UF_REGIONS, 'uf'))
    dim = add_sk(dim, ['codigo_ibge'], 'sk_local').select('sk_local', 'codigo_ibge', 'municipio', 'uf', 'regiao')

    # uma linha "Município não informado" por UF (sk = -código IBGE da UF) e o desconhecido global
    spark = df_pop.sparkSession
    rows = [(-code, None, 'Município não informado', uf, UF_REGIONS[uf]) for uf, code in UF_IBGE.items()]
    unknown_uf = spark.createDataFrame(rows, dim.schema)
    dim = dim.unionByName(unknown_uf)

    return with_unknown(dim, 'sk_local', {'municipio': 'Não informado'})


def build_dim_trecho(df_people, df_fines):

    people = df_people.select('uf', 'br', trecho_start('km').alias('km_inicio'))
    fines = df_fines.select('uf', F.col('br').cast('short'), F.col('km_inicio'))
    keys = people.unionByName(fines).where(F.col('uf').isNotNull() & F.col('br').isNotNull() & F.col('km_inicio').isNotNull())
    dim = add_sk(keys.distinct(), ['uf', 'br', 'km_inicio'], 'sk_trecho')
    # km_fim é o limite superior exclusivo do trecho de 10 km
    dim = dim.select('sk_trecho', 'uf', 'br', 'km_inicio', (F.col('km_inicio') + 10).alias('km_fim'))

    return with_unknown(dim, 'sk_trecho')


def people_veiculo_grupo(df_people):

    from silver_fines import veiculo_grupo_expr

    return df_people.withColumn('veiculo_grupo', veiculo_grupo_expr('tipo_veiculo'))


def build_dimensions(df_people, df_fines, df_pop):

    people = people_veiculo_grupo(df_people)
    spark = df_pop.sparkSession
    veiculo = people.select('veiculo_grupo').unionByName(df_fines.select('veiculo_grupo'))

    return {
        'dim_tempo': build_dim_tempo(spark),
        'dim_local': build_dim_local(df_people, df_fines, df_pop),
        'dim_trecho': build_dim_trecho(df_people, df_fines),
        'dim_veiculo': simple_dim(veiculo, ['veiculo_grupo'], 'sk_veiculo'),
        'dim_causa': simple_dim(
            df_people, ['causa_acidente', 'causa_grupo', 'tipo_acidente', 'tipo_acidente_grupo'], 'sk_causa'
        ),
        'dim_perfil': simple_dim(df_people, ['tipo_envolvido', 'faixa_etaria', 'sexo'], 'sk_perfil'),
        'dim_infracao': simple_dim(df_fines, ['enquadramento', 'descricao', 'infracao_grupo'], 'sk_infracao')
    }


def attach_tempo(df):

    in_range = F.col('data').between(F.lit(DATE_START).cast('date'), F.lit(DATE_END).cast('date'))

    return df.withColumn('sk_tempo', F.when(in_range, F.date_format('data', 'yyyyMMdd').cast('int')).otherwise(F.lit(-1)))


# local: município conhecido, senão o "Município não informado" da UF, senão o desconhecido global
def attach_local(df, dim_local):

    known = dim_local.where(F.col('sk_local') > 0).select(F.col('sk_local').alias('_sk'), F.col('codigo_ibge').alias('_cod'))
    joined = df.join(F.broadcast(known), df['codigo_ibge'] == F.col('_cod'), 'left')
    uf_unknown = -map_expr(UF_IBGE, 'uf')

    return joined.withColumn('sk_local', F.coalesce(F.col('_sk'), uf_unknown, F.lit(-1)).cast('int')).drop('_sk', '_cod')


def build_fact_acidente_pessoa(df_people, dims):

    df = people_veiculo_grupo(df_people).withColumn('km_inicio', trecho_start('km'))
    df = attach_tempo(df)
    df = attach_local(df, dims['dim_local'])
    df = join_dim(df, dims['dim_trecho'], ['uf', 'br', 'km_inicio'], 'sk_trecho')
    df = join_dim(df, dims['dim_veiculo'], ['veiculo_grupo'], 'sk_veiculo')
    df = join_dim(df, dims['dim_causa'], ['causa_acidente', 'causa_grupo', 'tipo_acidente', 'tipo_acidente_grupo'], 'sk_causa')
    df = join_dim(df, dims['dim_perfil'], ['tipo_envolvido', 'faixa_etaria', 'sexo'], 'sk_perfil')

    flag = lambda name: F.coalesce(F.col(name).cast('smallint'), F.lit(0).cast('smallint')).alias(name)

    return df.select(
        F.col('id').alias('id_acidente'), 'pesid', 'sk_tempo', 'sk_local', 'sk_trecho', 'sk_veiculo', 'sk_causa', 'sk_perfil',
        'hora', flag('morto'), flag('ferido_grave'), flag('ferido_leve'), flag('ileso'), 'idade', 'ano'
    )


def build_fact_infracao(df_fines, dims):

    df = attach_tempo(df_fines)
    df = attach_local(df, dims['dim_local'])
    df = join_dim(df, dims['dim_trecho'], ['uf', 'br', 'km_inicio'], 'sk_trecho')
    df = join_dim(df, dims['dim_veiculo'], ['veiculo_grupo'], 'sk_veiculo')
    df = join_dim(df, dims['dim_infracao'], ['enquadramento', 'descricao', 'infracao_grupo'], 'sk_infracao')

    return df.select(
        'sk_tempo', 'sk_local', 'sk_trecho', 'sk_veiculo', 'sk_infracao', 'hora', 'abordagem', 'veiculo_estrangeiro',
        F.lit(1).cast('smallint').alias('qtd'), 'excesso_verificado', 'medicao_considerada', 'ano'
    )


def per_100k(count, population):

    return F.when(population > 0, F.round(count / population * 100000, 4))


def build_agg_uf_mes(df_accidents, df_fines, df_pop):

    keys = ['uf', 'ano', 'mes']
    acc = df_accidents.where(F.col('uf').isNotNull()).groupBy(*keys).agg(
        F.count('*').alias('acidentes'), F.sum('pessoas').alias('pessoas'), F.sum('mortos').alias('mortos'),
        F.sum(F.col('feridos_graves') + F.col('feridos_leves')).alias('feridos')
    )
    fin = df_fines.where(F.col('uf').isNotNull()).withColumn('mes', F.month('data')).groupBy(*keys).agg(F.count('*').alias('infracoes'))
    pop = df_pop.where(F.col('nivel') == 'uf').select('uf', 'ano', F.col('populacao'))
    df = acc.join(fin, keys, 'full').join(F.broadcast(pop), ['uf', 'ano'], 'left')
    zero = lambda name: F.coalesce(F.col(name), F.lit(0)).cast('long').alias(name)

    return df.select(
        'uf', map_expr(UF_REGIONS, 'uf').alias('regiao'), 'ano', F.col('mes').cast('int').alias('mes'), zero('acidentes'), zero('pessoas'),
        zero('mortos'), zero('feridos'), zero('infracoes'), 'populacao'
    ).withColumn('taxa_mortos_100k', per_100k(F.col('mortos'), F.col('populacao'))).withColumn(
        'taxa_infracoes_100k', per_100k(F.col('infracoes'), F.col('populacao'))
    ).select('uf', 'regiao', 'ano', 'mes', 'acidentes', 'pessoas', 'mortos', 'feridos', 'infracoes', 'populacao',
             'taxa_mortos_100k', 'taxa_infracoes_100k')


def build_agg_trecho_ano(df_accidents, df_fines):

    keys = ['uf', 'br', 'km_inicio', 'ano']
    acc = df_accidents.select('uf', F.col('br').cast('int').alias('br'), trecho_start('km').alias('km_inicio'), 'ano', 'mortos').where(
        F.col('uf').isNotNull() & F.col('br').isNotNull() & F.col('km_inicio').isNotNull()
    ).groupBy(*keys).agg(F.count('*').alias('acidentes'), F.sum('mortos').alias('mortos'))
    fin = df_fines.select('uf', F.col('br').cast('int').alias('br'), 'km_inicio', 'ano', 'infracao_grupo').where(
        F.col('uf').isNotNull() & F.col('br').isNotNull() & F.col('km_inicio').isNotNull()
    ).groupBy(*keys).agg(
        F.count('*').alias('infracoes'), F.sum((F.col('infracao_grupo') == 'Velocidade').cast('int')).alias('infracoes_velocidade')
    )
    df = acc.join(fin, keys, 'full')
    zero = lambda name: F.coalesce(F.col(name), F.lit(0)).cast('long').alias(name)

    return df.select(*keys, zero('acidentes'), zero('mortos'), zero('infracoes'), zero('infracoes_velocidade'))


def build_agg_municipio_ano(df_accidents, df_fines, df_pop):

    keys = ['codigo_ibge', 'ano']
    acc = df_accidents.where(F.col('codigo_ibge').isNotNull()).groupBy(*keys).agg(
        F.count('*').alias('acidentes'), F.sum('mortos').alias('mortos')
    )
    fin = df_fines.where(F.col('codigo_ibge').isNotNull()).groupBy(*keys).agg(F.count('*').alias('infracoes'))
    pop = df_pop.where(F.col('nivel') == 'municipio').select('codigo_ibge', 'ano', 'populacao', F.col('nome').alias('municipio'), 'uf')
    df = acc.join(fin, keys, 'full').join(F.broadcast(pop), keys, 'left')
    zero = lambda name: F.coalesce(F.col(name), F.lit(0)).cast('long').alias(name)

    return df.select('codigo_ibge', 'municipio', 'uf', 'ano', zero('acidentes'), zero('mortos'), zero('infracoes'), 'populacao').withColumn(
        'taxa_mortos_100k', per_100k(F.col('mortos'), F.col('populacao'))
    )


def register_catalog(spark, tables, out=GOLD):

    spark.sql('CREATE DATABASE IF NOT EXISTS dw')
    for name in tables:
        spark.sql(f'DROP TABLE IF EXISTS dw.{name}')
        spark.catalog.createTable(f'dw.{name}', path=f'{out}/{name}', source='parquet')
        if name in PARTITIONED:
            spark.catalog.recoverPartitions(f'dw.{name}')


def write_table(df, name, out):

    path = f'{out}/{name}'
    if name in PARTITIONED:
        df.write.mode('overwrite').partitionBy('ano').parquet(path)
    else:
        df.coalesce(1).write.mode('overwrite').parquet(path)

    return path


def main():

    parser = argparse.ArgumentParser(description='Gold (constelação de fatos, agregados e catálogo dw) em Spark.')
    parser.add_argument('--out', default=GOLD, help='destino do gold (padrão: /datalake/gold no HDFS)')
    parser.add_argument('--silver', default=SILVER)
    parser.add_argument('--years', type=int, nargs='+', help='restringe os fatos a esses anos (para testes)')
    parser.add_argument('--no-catalog', action='store_true', help='não registra as tabelas no database dw')
    args = parser.parse_args()

    spark = get_spark('gold', hive=not args.no_catalog)
    spark.conf.set('spark.sql.sources.partitionOverwriteMode', 'dynamic')
    start = time.time()

    read = lambda name: spark.read.parquet(f'{args.silver}/{name}')
    year_filter = (lambda df: df.where(F.col('ano').isin(args.years))) if args.years else (lambda df: df)
    df_people, df_accidents = year_filter(read('people')), year_filter(read('accidents'))
    df_fines, df_pop = year_filter(read('fines')), read('population')

    times = {}

    def step(name, df):
        t = time.time()
        write_table(df, name, args.out)
        times[name] = round(time.time() - t, 1)
        print(f'{name}: {times[name]:.0f} s', flush=True)

    dims = build_dimensions(df_people, df_fines, df_pop)
    for name in DIMENSIONS:
        step(name, dims[name])

    # as dimensões voltam do HDFS (pequenas) para as junções dos fatos não recalcularem a lineage
    dims = {name: spark.read.parquet(f'{args.out}/{name}').cache() for name in DIMENSIONS}
    step('fato_acidente_pessoa', build_fact_acidente_pessoa(df_people, dims))
    step('fato_infracao', build_fact_infracao(df_fines, dims))
    step('agg_uf_mes', build_agg_uf_mes(df_accidents, df_fines, df_pop))
    step('agg_trecho_ano', build_agg_trecho_ano(df_accidents, df_fines))
    step('agg_municipio_ano', build_agg_municipio_ano(df_accidents, df_fines, df_pop))

    if not args.no_catalog:
        register_catalog(spark, DIMENSIONS + FACTS + AGGREGATES, args.out)
        print('Tabelas registradas no database dw', flush=True)

    elapsed = time.time() - start
    from silver_accidents import save_stages

    suffix = '_teste' if args.years else ''
    n_stages = save_stages(spark, SPARK_RUNS_DIR / f'spark_gold_stages{suffix}.csv')
    (SPARK_RUNS_DIR / f'spark_gold_job{suffix}.json').write_text(json.dumps({
        'aplicacao': spark.sparkContext.applicationId, 'tempo_total_s': round(elapsed, 1), 'estagios': n_stages,
        'tempo_por_tabela_s': times
    }, indent=2))
    print(f'\nGold em {args.out}; {elapsed:.0f} s em {n_stages} estágios', flush=True)
    spark.stop()


if __name__ == '__main__':

    main()
