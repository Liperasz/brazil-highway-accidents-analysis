# job Spark (YARN): bronze das multas da PRF no HDFS -> silver/fines (particionada por ano)
# uso: spark-submit --master yarn --num-executors 2 --executor-memory 1536m --executor-cores 2 --driver-memory 1g \
#        --conf spark.sql.shuffle.partitions=64 \
#        --py-files src/mappings.py,src/config.py,src/cleaning.py,src/build_silver.py,spark/common.py,spark/cleaning_spark.py,spark/fines_rules.py \
#        spark/silver_fines.py [--years 2025]
import argparse
import json
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
for folder in ('src', 'spark'):
    sys.path.insert(0, str(ROOT_DIR / folder))

from pyspark import StorageLevel
from pyspark.sql import Window
from pyspark.sql import functions as F
from pyspark.sql.types import StringType, StructField, StructType

import mappings as mp
from cleaning_spark import add_ingestion, strip
from common import BRONZE, SILVER, get_spark, log_entry
from config import PRF_DIR, UF_REGIONS
from fines_rules import ENQ_REGEX, FINES_MISSING_TOKENS, canonical_column, km_band_expr

REPORTS_DIR = ROOT_DIR / 'reports'
MANIFEST_PATH = PRF_DIR / '_manifest.json'

# colunas de texto que existem no silver depois do mapa de cabeçalhos (o resto das colunas originais é ignorado)
RAW_COLUMNS = [
    'data', 'hora', 'numero_auto', 'abordagem', 'veiculo_estrangeiro', 'uf', 'br', 'km', 'municipio', 'codigo_infracao',
    'descricao', 'enquadramento', 'medicao_considerada', 'excesso_verificado', 'especie', 'tipo_veiculo'
]

# total de multas de 2024 no Anuário da PRF (a fonte não tem o mês de junho; o log mostra quanto falta)
ANUARIO_2024 = 9483949

SILVER_COLUMNS = [
    'data', 'hora', 'ano', 'mes', 'uf', 'regiao', 'br', 'km', 'km_inicio', 'municipio', 'codigo_ibge', 'enquadramento',
    'descricao', 'infracao_grupo', 'especie', 'veiculo_grupo', 'abordagem', 'veiculo_estrangeiro', 'medicao_considerada',
    'excesso_verificado', 'arquivo_origem', 'data_ingestao', 'numero_auto', 'codigo_infracao'
]


# um grupo por (ano, codificação, separador, cabeçalho): é o que define como ler os arquivos; coluna que falta vira nula
def layout_groups(manifest, years):

    groups = {}
    for year in years:
        for file in manifest[str(year)]['files']:
            key = (year, file['encoding'], file['separator'], tuple(file['columns']))
            groups.setdefault(key, []).append(f"{BRONZE}/prf/fines/ano={year}/{file['name']}")

    return [
        {'ano': year, 'encoding': enc, 'separator': sep, 'columns': list(columns), 'paths': paths}
        for (year, enc, sep, columns), paths in groups.items()
    ]


# lê um grupo como texto (modo tolerante: linha com aspas sem fechar não derruba o arquivo) e renomeia pelo mapa de cabeçalhos
def read_layout(spark, group):

    n = len(group['columns'])
    schema = StructType([StructField(f'c{i}', StringType(), True) for i in range(n)] + [StructField('_corrupta', StringType(), True)])
    df = spark.read.csv(
        group['paths'], schema=schema, sep=group['separator'], header=True,
        encoding='UTF-8' if group['encoding'] == 'utf-8' else 'ISO-8859-1', quote='"', escape='"', multiLine=False,
        mode='PERMISSIVE', columnNameOfCorruptRecord='_corrupta'
    )

    # o cabeçalho de 2019 tem BOM; canonical_column tira. None = coluna ignorada
    present = {}
    for i, header in enumerate(group['columns']):
        name = canonical_column(header)
        if name is not None:
            present[name] = F.col(f'c{i}')

    columns = [present.get(name, F.lit(None).cast('string')).alias(name) for name in RAW_COLUMNS]
    df = df.select(*columns, F.col('_corrupta').isNotNull().alias('_corrupta'), F.input_file_name().alias('_arquivo'))

    return df.withColumns({
        '_row': F.monotonically_increasing_id(),
        'ano': F.regexp_extract('_arquivo', r'ano=(\d{4})', 1).cast('int'),
        'arquivo_origem': F.regexp_extract('_arquivo', r'([^/]+)$', 1)
    }).drop('_arquivo')


def read_year(spark, manifest, year):

    frames = [read_layout(spark, group) for group in layout_groups(manifest, [year])]
    df = frames[0]
    for other in frames[1:]:
        df = df.unionByName(other)

    return df


# normaliza o tipo do veículo como fines_rules._vehicle_key: sem acento, caixa alta, hífen e barra viram espaço
def vehicle_key(column):

    upper = F.translate(F.upper(F.col(column)), 'ÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ', 'AAAAAEEEEIIIIOOOOOUUUUC')

    return F.trim(F.regexp_replace(F.regexp_replace(upper, r'[-/]', ' '), r'\s+', ' '))


def veiculo_grupo_expr(column='tipo_veiculo'):

    key = vehicle_key(column)
    entries = [x for k, v in mp.VEICULO_GRUPO.items() for x in (F.lit(k), F.lit(v))]
    grouped = F.coalesce(F.create_map(*entries)[key], F.lit('Outros'))

    return F.when(F.col(column).isNull() | key.isin('NAO INFORMADO', 'NAO IDENTIFICADO'), F.lit(None)).otherwise(grouped)


def infracao_grupo_expr(column='enquadramento'):

    from fines_rules import infracao_grupo_expr as expr

    return expr(column)


def to_double(column):

    return F.regexp_replace(F.col(column), ',', '.').cast('double')


# tabela de busca de municípios por nome normalizado, anexada pelos nomes distintos (poucos) e depois pelo broadcast
def match_municipalities(df, df_lookup):

    from cleaning import normalize_name

    normalize = F.udf(normalize_name, StringType())
    lookup = df_lookup.select(
        F.col('uf').alias('_luf'), F.col('chave').alias('_lchave'), 'codigo_ibge', F.col('corrigido').alias('_corrigido')
    )
    names = df.select(F.col('uf').alias('_uf'), F.col('municipio').alias('_municipio')).distinct().withColumn(
        '_chave', normalize('_municipio')
    )
    names = names.join(F.broadcast(lookup), (names._uf == lookup._luf) & (names._chave == lookup._lchave), 'left').drop(
        '_luf', '_lchave', '_chave'
    )

    return df.join(F.broadcast(names), (df.uf == names._uf) & df.municipio.eqNullSafe(names._municipio), 'left').drop(
        '_uf', '_municipio'
    )


# limpeza das multas de um ano (todos os grupos de layout juntos); devolve as colunas do silver e as marcas _x usadas no log
def clean_fines(df, df_lookup, df_ingest=None, dedup=True):

    # 1. ausentes escritos de vários jeitos viram nulo (conta as células com texto de ausência, fora o vazio)
    tokens = [t for t in FINES_MISSING_TOKENS if t != '']
    trimmed = {c: strip(c) for c in RAW_COLUMNS}
    ausentes = sum(F.coalesce(trimmed[c].isin(tokens), F.lit(False)).cast('int') for c in RAW_COLUMNS)
    df = df.withColumn('_ausentes', ausentes)
    df = df.withColumns({c: F.when(~trimmed[c].isin(FINES_MISSING_TOKENS), trimmed[c]) for c in RAW_COLUMNS})

    # 2. tipos e derivadas
    br_text, km_text = F.col('br'), F.col('km')
    br = F.when(br_text.rlike('^[0-9]+$'), br_text.cast('int'))
    km = to_double('km')
    hora_text = F.regexp_extract('hora', r'^(\d{1,2})(?::\d{2}(?::\d{2})?)?$', 1)
    hora = F.when(F.col('hora').rlike(r'^\d{1,2}(:\d{2}(:\d{2})?)?$'), hora_text.cast('int'))
    date = F.coalesce(F.to_date('data', 'yyyy-MM-dd'), F.to_date('data', 'dd/MM/yyyy'))
    estrangeiro = F.col('veiculo_estrangeiro')

    df = df.withColumns({
        '_br_invalido': br_text.isNotNull() & ~F.coalesce(br.between(1, 500), F.lit(False)),
        '_km_invalido': km_text.isNotNull() & ~F.coalesce(km.between(0, 1500), F.lit(False)),
        '_med_invalida': (F.col('medicao_considerada').isNotNull() & to_double('medicao_considerada').isNull())
        | (F.col('excesso_verificado').isNotNull() & to_double('excesso_verificado').isNull()),
        '_enq_novo': F.lower(F.col('enquadramento')).rlike('^art'),
        '_pais_placa': estrangeiro.isNotNull() & ~estrangeiro.isin('S', 'N'),
        'br': F.when(br.between(1, 500), br).cast('smallint'),
        'km': F.when(km.between(0, 1500), km).cast('float'),
        'hora': F.when(hora.between(0, 23), hora).cast('tinyint'),
        'data': date,
        'abordagem': F.when(F.col('abordagem').isNotNull(), F.upper('abordagem') == 'C'),
        'veiculo_estrangeiro': F.when(estrangeiro.isNotNull(), ~F.upper(estrangeiro).isin('N', 'BR', '99')),
        'medicao_considerada': to_double('medicao_considerada'),
        'excesso_verificado': to_double('excesso_verificado'),
        'veiculo_grupo': veiculo_grupo_expr('tipo_veiculo'),
        'infracao_grupo': infracao_grupo_expr('enquadramento'),
        'uf': F.upper('uf')
    })
    regions = F.create_map(*[x for k, v in UF_REGIONS.items() for x in (F.lit(k), F.lit(v))])
    df = df.withColumns({
        'mes': F.month('data').cast('tinyint'),
        'km_inicio': km_band_expr('km'),
        'regiao': regions[F.col('uf')]
    })

    # 3. repetição por (ano, numero_auto, codigo_infracao, enquadramento); linha sem numero_auto nunca é removida
    if dedup:
        key = F.coalesce(F.col('numero_auto'), F.col('_row').cast('string'))
        window = Window.partitionBy('ano', key, 'codigo_infracao', 'enquadramento').orderBy('_row')
        df = df.withColumn('_repetida', F.row_number().over(window) > 1)
    else:
        df = df.withColumn('_repetida', F.lit(False))

    # 4. município com o código do IBGE (linha sem match fica com codigo_ibge nulo, nunca sai)
    df = match_municipalities(df, df_lookup).withColumn('_corrigido', F.coalesce(F.col('_corrigido'), F.lit(False)))

    if df_ingest is not None:
        df = add_ingestion(df, df_ingest)
    else:
        df = df.withColumn('data_ingestao', F.lit(None).cast('string'))

    flags = ['_ausentes', '_br_invalido', '_km_invalido', '_med_invalida', '_enq_novo', '_pais_placa', '_corrupta', '_repetida', '_corrigido']

    return df.select(*SILVER_COLUMNS, '_row', *flags)


# uma passada: contagens do log do ano, só sobre as linhas que ficam (as repetidas contam à parte)
def collect_stats(df):

    keep = ~F.col('_repetida')

    def count(cond):
        return F.sum(F.when(keep & cond, 1).otherwise(0))

    hashed = F.xxhash64(*[c for c in SILVER_COLUMNS if c not in ('arquivo_origem', 'data_ingestao')])
    row = df.agg(
        F.count(F.lit(1)).alias('antes'),
        F.sum(F.col('_repetida').cast('int')).alias('repetidas'),
        count(F.lit(True)).alias('depois'),
        F.sum(F.when(keep, F.col('_ausentes')).otherwise(0)).alias('ausentes_texto'),
        count(F.col('_br_invalido') | F.col('_km_invalido')).alias('br_km'),
        count(F.col('_med_invalida')).alias('medicao'),
        count(F.col('_enq_novo')).alias('enq_novo'),
        count(F.col('_pais_placa')).alias('pais_placa'),
        count(F.col('_corrupta')).alias('aspas'),
        count(F.col('_corrigido')).alias('municipio_corrigido'),
        count(F.col('municipio').isNotNull() & F.col('codigo_ibge').isNull()).alias('municipio_sem_match'),
        count(F.col('hora').isNull()).alias('sem_hora'),
        count(F.col('veiculo_grupo').isNull()).alias('sem_veiculo_grupo'),
        count(F.col('numero_auto').isNull()).alias('sem_auto'),
        F.countDistinct(F.when(keep & F.col('numero_auto').isNull(), hashed)).alias('sem_auto_distintas')
    ).first()

    return {k: int(row[k] or 0) for k in row.asDict()}


def log_rows(year, s):

    antes, depois = s['antes'], s['depois']
    rows = [
        log_entry('multa_colunas', antes, antes, antes),
        log_entry('multa_especie_tipo', depois, depois, s['sem_veiculo_grupo']),
        log_entry('multa_enquadramento_formatos', depois, depois, s['enq_novo']),
        log_entry('multa_ausentes_texto', depois, depois, s['ausentes_texto']),
        log_entry('multa_hora', depois, depois, s['sem_hora']),
        log_entry('multa_estrangeiro_abordagem', depois, depois, s['pais_placa']),
        log_entry('multa_municipio', depois, depois, s['municipio_corrigido']),
        log_entry('multa_duplicadas', antes, depois, s['repetidas']),
        log_entry('multa_duplicadas_sem_auto', s['sem_auto'], s['sem_auto'], s['sem_auto'] - s['sem_auto_distintas']),
        log_entry('multa_br_km', depois, depois, s['br_km']),
        log_entry('multa_medicao', depois, depois, s['medicao']),
        log_entry('multa_aspas', depois, depois, s['aspas'])
    ]
    if year == 2024:
        rows.append(log_entry('multa_2024_sem_junho', depois, depois, max(0, ANUARIO_2024 - depois)))

    return rows


def read_ingestion(spark):

    from silver_accidents import read_ingestion as read

    df = read(spark)

    return df.where(F.col('conjunto') == 'fines').select('ano', 'arquivo_origem', 'data_ingestao').dropDuplicates(['ano', 'arquivo_origem'])


def merge_log(new_rows, path):

    import pandas as pd

    from build_silver import consolidate_log

    df_new = consolidate_log(new_rows)
    path = Path(path)
    if path.exists():
        old = pd.read_csv(path)
        df_new = pd.concat([old[~old['etapa'].str.startswith('multa_')], df_new], ignore_index=True)
    df_new.to_csv(path, index=False)

    return df_new


def main():

    parser = argparse.ArgumentParser(description='Silver das multas da PRF em Spark (bronze lida do HDFS).')
    parser.add_argument('--years', type=int, nargs='+', help='restringe a esses anos (para testes)')
    parser.add_argument('--out', default=f'{SILVER}/fines', help='destino da silver (padrão: /datalake/silver/fines no HDFS)')
    parser.add_argument('--log', help='CSV do log (padrão: reports/cleaning_log_spark.csv, só em execução completa)')
    parser.add_argument('--manifest', default=str(MANIFEST_PATH))
    args = parser.parse_args()

    manifest = json.loads(Path(args.manifest).read_text())['fines']
    years = [y for y in sorted(int(k) for k in manifest) if args.years is None or y in args.years]

    spark = get_spark('silver_multas')
    spark.conf.set('spark.sql.sources.partitionOverwriteMode', 'dynamic')
    start = time.time()

    from cleaning_spark import build_municipality_lookup

    df_lookup = build_municipality_lookup(spark.read.parquet(f'{BRONZE}/ibge/municipalities.parquet')).persist()
    df_ingest = read_ingestion(spark)

    all_rows = []
    year_stats = []
    for year in years:
        step = time.time()
        df = clean_fines(read_year(spark, manifest, year), df_lookup, df_ingest, dedup=year >= 2019)
        df = df.persist(StorageLevel.MEMORY_AND_DISK)
        stats = collect_stats(df)
        df.where(~F.col('_repetida')).select(*SILVER_COLUMNS).write.mode('overwrite').partitionBy('ano').parquet(args.out)
        df.unpersist()
        all_rows.extend(log_rows(year, stats))
        year_stats.append({'ano': year, 'lidas': stats['antes'], 'repetidas': stats['repetidas'], 'silver': stats['depois'], 'aspas_sem_fechar': stats['aspas']})
        print(f"{year}: {stats['antes']} linhas lidas, {stats['depois']} no silver ({stats['repetidas']} repetidas, "
              f"{stats['aspas']} com aspas sem fechar) em {time.time() - step:.0f} s", flush=True)

    log_path = args.log or (None if args.years else str(REPORTS_DIR / 'cleaning_log_spark.csv'))
    if log_path:
        merge_log(all_rows, log_path)
        print(f'Log em {log_path}', flush=True)

    import pandas as pd

    suffix = '_teste' if args.years else ''
    pd.DataFrame(year_stats).to_csv(REPORTS_DIR / f'spark_silver_fines_years{suffix}.csv', index=False)

    elapsed = time.time() - start
    from silver_accidents import save_stages

    n_stages = save_stages(spark, REPORTS_DIR / f'spark_silver_fines_stages{suffix}.csv')
    sc = spark.sparkContext
    (REPORTS_DIR / f'spark_silver_fines_job{suffix}.json').write_text(json.dumps({
        'aplicacao': sc.applicationId, 'tempo_total_s': round(elapsed, 1), 'estagios': n_stages
    }, indent=2))
    print(f'\nSilver das multas em {args.out}; {elapsed:.0f} s em {n_stages} estágios', flush=True)
    spark.stop()


if __name__ == '__main__':

    main()
