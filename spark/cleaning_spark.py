# limpeza da PRF em PySpark: uma função por passo, com os mesmos nomes e a mesma semântica de src/cleaning.py
from pyspark.sql import Window
from pyspark.sql import functions as F
from pyspark.sql.types import StringType

import mappings as mp
from cleaning import ACCIDENT_COLUMNS, AGE_GROUPS, WEEKDAYS, normalize_name
from common import log_entry
from config import BRAZIL_BOUNDS, MISSING_TOKENS, UF_REGIONS

# tipos finais da tabela people (os de data e hora viram date e string; o Spark não tem tipo time)
PEOPLE_TYPES = {
    'id': 'bigint', 'pesid': 'bigint', 'id_veiculo': 'bigint', 'sistema': 'string', 'data': 'date', 'horario': 'string',
    'hora': 'tinyint', 'mes': 'tinyint', 'ano_mes': 'date', 'dia_semana': 'string', 'fim_de_semana': 'boolean',
    'uf': 'string', 'regiao': 'string', 'br': 'smallint', 'km': 'float', 'municipio': 'string',
    'municipio_ibge': 'string', 'codigo_ibge': 'string', 'causa_acidente': 'string', 'causa_grupo': 'string',
    'tipo_acidente': 'string', 'tipo_acidente_grupo': 'string', 'classificacao_acidente': 'string', 'fase_dia': 'string',
    'sentido_via': 'string', 'condicao_meteorologica': 'string', 'tipo_pista': 'string', 'tracado_via': 'string',
    'uso_solo': 'string', 'latitude': 'double', 'longitude': 'double', 'regional': 'string', 'delegacia': 'string',
    'uop': 'string', 'tipo_veiculo': 'string', 'marca': 'string', 'ano_fabricacao_veiculo': 'smallint',
    'tipo_envolvido': 'string', 'estado_fisico': 'string', 'idade': 'smallint', 'faixa_etaria': 'string',
    'sexo': 'string', 'nacionalidade': 'string', 'naturalidade': 'string', 'morto': 'boolean',
    'ferido_grave': 'boolean', 'ferido_leve': 'boolean', 'ileso': 'boolean'
}

# colunas que o Spark acrescenta além das do Part 1 (linhagem e partição)
EXTRA_COLUMNS = ['ano', 'arquivo_origem', 'data_ingestao']


# tira os espaços do começo e do fim (inclui os unicode, como o strip do polars)
def strip(column):

    return F.regexp_replace(F.col(column) if isinstance(column, str) else column, r'(?U)^\s+|\s+$', '')


def to_num(column):

    return F.regexp_replace(F.col(column), ',', '.').cast('double')


# número de linhas e a soma de cada condição, numa passada só
def count_where(df, **conditions):

    aggs = [F.count(F.lit(1)).alias('_n')] + [
        F.sum(F.coalesce(cond, F.lit(False)).cast('int')).alias(name) for name, cond in conditions.items()
    ]
    row = df.agg(*aggs).first()

    return row['_n'], {name: int(row[name] or 0) for name in conditions}


# aplica um dicionário de troca; o que não está nele fica como está (valor mapeado para None vira nulo)
def apply_map(column, mapping):

    entries = []
    for key, value in mapping.items():
        entries += [F.lit(key), F.lit(value).cast('string')]

    return F.when(F.col(column).isin(list(mapping)), F.create_map(*entries)[F.col(column)]).otherwise(F.col(column))


def group_keys(df):

    return ['ano'] if 'ano' in df.columns else []


def add_row_index(df):

    return df if '_row' in df.columns else df.withColumn('_row', F.monotonically_increasing_id())


# tabela de busca (uf, nome normalizado) -> código e nome oficial do ibge, já com as correções manuais
def build_municipality_lookup(df_municipalities):

    spark = df_municipalities.sparkSession
    normalize = F.udf(normalize_name, StringType())

    base = df_municipalities.select(
        'uf', 'codigo_ibge', F.col('municipio').alias('municipio_ibge'), normalize('municipio').alias('chave')
    )

    fixes = [(uf, key, official) for (uf, key), official in mp.MUNICIPALITY_FIXES.items()]
    df_fixes = spark.createDataFrame(fixes, 'uf string, chave string, oficial string')
    joined = df_fixes.join(
        df_municipalities.select(F.col('uf').alias('_uf'), 'codigo_ibge', F.col('municipio').alias('municipio_ibge')),
        (df_fixes.uf == F.col('_uf')) & (df_fixes.oficial == F.col('municipio_ibge')),
        'left'
    )

    # cada correção aponta pro município oficial; se o nome não existir no ibge é erro na tabela de correção
    counts = joined.groupBy('uf', 'chave', 'oficial').agg(F.count('codigo_ibge').alias('n')).collect()
    for row in counts:
        if row['n'] != 1:
            raise ValueError(f"Correção de município sem par no IBGE: {row['uf']} {row['oficial']}")

    df_fix_lookup = joined.select('uf', 'codigo_ibge', 'municipio_ibge', 'chave')

    return base.withColumn('corrigido', F.lit(False)).unionByName(df_fix_lookup.withColumn('corrigido', F.lit(True)))


# linhas por pessoa: no 2017+ só a causa principal e o primeiro tipo (as linhas de veículo sem pessoa saem)
def select_people(df, dataset, log):

    df = add_row_index(df)
    before = df.count()

    if dataset == 'all_causes':
        df = df.filter((F.col('causa_principal') == 'Sim') & (F.col('ordem_tipo_acidente') == '1'))
        after = df.count()
        log.append(log_entry('granularidade', before, after, before - after))
        before = after

        df = df.filter(F.col('pesid') != 'NA')
        after = df.count()
        log.append(log_entry('veiculo_sem_pessoa', before, after, before - after))
        before = after

    df = df.filter(strip('uf') != '(null)')
    after = df.count()
    log.append(log_entry('uf_nula', before, after, before - after))
    before = after

    # mantém só a primeira ocorrência de cada pessoa, na ordem do arquivo
    window = Window.partitionBy(*group_keys(df), 'id', 'pesid').orderBy('_row')
    df = df.withColumn('_rn', F.row_number().over(window)).filter(F.col('_rn') == 1).drop('_rn')
    after = df.count()
    log.append(log_entry('pessoa_repetida', before, after, before - after))

    return df


# tira os espaços e troca todos os textos de ausente por nulo
def nullify_missing(df, log):

    tokens = [token for token in MISSING_TOKENS if token != 'I']
    string_columns = [f.name for f in df.schema.fields if isinstance(f.dataType, StringType)]

    def is_token(column):

        text = strip(column)
        token = text.isin(tokens)

        # -1 só significa ausente na idade, e I (inválido) só no sexo
        if column == 'idade':
            token = token | (text == '-1')
        if column == 'sexo':
            token = token | (text == 'I')

        return F.coalesce(token, F.lit(False))

    any_token = F.lit(False)
    for column in string_columns:
        any_token = any_token | is_token(column)

    n, stats = count_where(df, affected=any_token)
    df = df.select(*[
        F.when(is_token(c), F.lit(None).cast('string')).otherwise(strip(c)).alias(c) if c in string_columns else F.col(c)
        for c in df.columns
    ])
    log.append(log_entry('ausentes_texto', n, n, stats['affected']))

    return df


# ids redondos que vieram como 6e+05 voltam a ser inteiros (via double, que é exato pra esses valores)
def fix_ids(df, log):

    n, stats = count_where(df, affected=F.col('id').rlike('e[+-]'))
    df = df.withColumn('id', to_num('id').cast('bigint')).withColumn('pesid', to_num('pesid').cast('bigint'))
    log.append(log_entry('id_notacao_cientifica', n, n, stats['affected']))

    return df


def parse_dates(df, log):

    text = F.col('data')
    parsed = (
        F.when(text.contains('-'), F.to_date(text, 'yyyy-MM-dd'))
        .when(F.length(text) == 8, F.to_date(text, 'dd/MM/yy'))
        .otherwise(F.to_date(text, 'dd/MM/yyyy'))
    )
    n, stats = count_where(df, affected=~text.contains('-'))
    df = df.withColumn('data', parsed)

    nulls = df.filter(F.col('data').isNull()).count()
    if nulls > 0:
        raise ValueError(f"{nulls} datas não convertidas")

    # horário inválido vira nulo; o texto HH:mm:ss é mantido (o Spark não tem tipo time)
    weekday = F.expr('weekday(data)')
    df = df.withColumn(
        'horario', F.when(F.to_timestamp('horario', 'HH:mm:ss').isNotNull(), F.col('horario'))
    ).withColumn('dia_semana', F.element_at(F.array(*[F.lit(d) for d in WEEKDAYS]), weekday + 1))
    log.append(log_entry('data_formatos', n, n, stats['affected']))

    return df


# leva o vocabulário do br-brasil pro do bat e cria os grupos de causa e tipo
def harmonize_categories(df, log):

    column_maps = {
        'estado_fisico': mp.ESTADO_FISICO,
        'sexo': mp.SEXO,
        'uso_solo': mp.USO_SOLO,
        'condicao_meteorologica': mp.CONDICAO_METEOROLOGICA,
        'fase_dia': mp.FASE_DIA,
        'tipo_envolvido': mp.TIPO_ENVOLVIDO,
        'tipo_veiculo': mp.TIPO_VEICULO,
        'tipo_acidente': mp.TIPO_ACIDENTE
    }
    mapped = {c: apply_map(c, mapping) for c, mapping in column_maps.items()}

    changed = F.lit(False)
    for c, expr in mapped.items():
        changed = changed | ~F.col(c).eqNullSafe(expr)
    n, stats = count_where(df, affected=changed)

    df = df.withColumns(mapped)

    causa_entries = []
    for cause, group in mp.CAUSA_TO_GRUPO.items():
        causa_entries += [F.lit(cause), F.lit(group)]
    causa_map = F.create_map(*causa_entries)

    df = df.withColumn(
        'causa_grupo', F.when(F.col('causa_acidente').isin(list(mp.CAUSA_TO_GRUPO)), causa_map[F.col('causa_acidente')]).otherwise('Outras')
    ).withColumn('tipo_acidente_grupo', apply_map('tipo_acidente', mp.TIPO_ACIDENTE_GRUPO))
    log.append(log_entry('grafias', n, n, stats['affected']))

    return df


# regras numéricas: valores impossíveis viram nulo (o ano do acidente vem da coluna ano)
def clean_numbers(df, log):

    df = df.withColumns({
        'idade': to_num('idade'),
        'ano_fabricacao_veiculo': to_num('ano_fabricacao_veiculo'),
        'km': to_num('km'),
        'br': to_num('br')
    })

    invalid = {
        'idade_invalida': ('idade', (F.col('idade') > 110) | (F.col('idade') < 0)),
        'fabricacao_invalida': (
            'ano_fabricacao_veiculo',
            (F.col('ano_fabricacao_veiculo') < 1950) | (F.col('ano_fabricacao_veiculo') > F.col('ano'))
        ),
        'km_invalido': ('km', (F.col('km') < 0) | (F.col('km') > 1500))
    }
    conditions = {key: cond for key, (_, cond) in invalid.items()}

    # coordenadas só existem no 2017+
    has_coordinates = 'latitude' in df.columns
    if has_coordinates:
        B = BRAZIL_BOUNDS
        df = df.withColumns({'latitude': to_num('latitude'), 'longitude': to_num('longitude')})
        outside = F.coalesce(
            (F.col('latitude') < B['lat_min']) | (F.col('latitude') > B['lat_max'])
            | (F.col('longitude') < B['lon_min']) | (F.col('longitude') > B['lon_max']),
            F.lit(False)
        )
        conditions['coordenada_invalida'] = outside

    n, stats = count_where(df, **conditions)

    for key, (column, cond) in invalid.items():
        df = df.withColumn(column, F.when(F.coalesce(cond, F.lit(False)), F.lit(None)).otherwise(F.col(column)))
        log.append(log_entry(key, n, n, stats[key]))

    if has_coordinates:
        df = df.withColumns({
            'latitude': F.when(outside, F.lit(None)).otherwise(F.col('latitude')),
            'longitude': F.when(outside, F.lit(None)).otherwise(F.col('longitude'))
        })
        log.append(log_entry('coordenada_invalida', n, n, stats['coordenada_invalida']))

    return df


# junta o código ibge pelo nome normalizado do município + uf (a tabela de busca é pequena: broadcast)
def match_municipalities(df, df_lookup, log):

    normalize = F.udf(normalize_name, StringType())

    lookup = df_lookup.select(
        F.col('uf').alias('_luf'), F.col('chave').alias('_lchave'), 'codigo_ibge', 'municipio_ibge', 'corrigido'
    )
    df_names = df.select(F.col('uf').alias('_uf'), F.col('municipio').alias('_municipio')).distinct().withColumn(
        '_chave', normalize('_municipio')
    )
    df_names = df_names.join(
        F.broadcast(lookup), (df_names._uf == lookup._luf) & (df_names._chave == lookup._lchave), 'left'
    ).drop('_luf', '_lchave', '_chave')

    df = df.join(
        F.broadcast(df_names), (df.uf == df_names._uf) & df.municipio.eqNullSafe(df_names._municipio), 'left'
    ).drop('_uf', '_municipio')

    n, stats = count_where(df, corrigidos=F.col('corrigido'), sem_codigo=F.col('codigo_ibge').isNull())
    log.append(log_entry('municipio_corrigido', n, n, stats['corrigidos']))
    log.append(log_entry('municipio_sem_match', n, n, stats['sem_codigo']))

    return df.drop('corrigido')


# colunas derivadas e tipos finais da tabela people
def add_derived(df, dataset):

    idade = F.col('idade')
    faixa = (
        F.when(idade <= 17, AGE_GROUPS[0]).when(idade <= 24, AGE_GROUPS[1]).when(idade <= 34, AGE_GROUPS[2])
        .when(idade <= 44, AGE_GROUPS[3]).when(idade <= 59, AGE_GROUPS[4]).when(idade > 59, AGE_GROUPS[5])
    )
    region_map = F.create_map(*[F.lit(x) for pair in UF_REGIONS.items() for x in pair])

    df = df.withColumns({
        'sistema': F.lit('BAT' if dataset == 'all_causes' else 'BR-Brasil'),
        'regiao': region_map[F.col('uf')],
        'mes': F.month('data'),
        'ano_mes': F.trunc('data', 'month'),
        'hora': F.hour(F.to_timestamp('horario', 'HH:mm:ss')),
        'fim_de_semana': F.col('dia_semana').isin(['sábado', 'domingo']),
        'faixa_etaria': faixa,
        'morto': F.col('estado_fisico') == 'Óbito',
        'ferido_grave': F.col('estado_fisico') == 'Lesões Graves',
        'ferido_leve': F.col('estado_fisico') == 'Lesões Leves',
        'ileso': F.col('estado_fisico') == 'Ileso',
        'id_veiculo': to_num('id_veiculo')
    })

    # mesmo schema nos dois sistemas, pra todas as partições poderem ser lidas juntas
    columns = [
        (F.col(c) if c in df.columns else F.lit(None)).cast(dtype).alias(c) for c, dtype in PEOPLE_TYPES.items()
    ]
    extras = [c for c in EXTRA_COLUMNS + ['_row'] if c in df.columns]

    return df.select(*columns, *extras)


# uma linha por acidente: atributos do acidente + contagens das pessoas (agregação em Spark SQL)
def build_accidents(df_people, df_raw):

    spark = df_people.sparkSession
    keys = group_keys(df_people)
    key_sql = ', '.join(keys + ['id'])

    # veículos contados na bronze inteira do ano, incluindo as linhas de veículo sem pessoa
    valid = ~F.coalesce(strip('id_veiculo').isin(MISSING_TOKENS), F.lit(None).cast('boolean'))
    df_vehicles = df_raw.groupBy(*keys, to_num('id').cast('bigint').alias('id')).agg(
        F.countDistinct(F.when(valid, F.col('id_veiculo'))).cast('smallint').alias('veiculos')
    )

    columns = [c for c in ACCIDENT_COLUMNS + ['arquivo_origem', 'data_ingestao'] if c in df_people.columns]
    firsts = ',\n        '.join(f'min_by({c}, _row) AS {c}' for c in columns)

    df_people.createOrReplaceTempView('people_v')
    df = spark.sql(f"""
        SELECT {key_sql},
        {firsts},
        CAST(count(*) AS smallint) AS pessoas,
        CAST(coalesce(sum(CAST(morto AS int)), 0) AS smallint) AS mortos,
        CAST(coalesce(sum(CAST(ferido_grave AS int)), 0) AS smallint) AS feridos_graves,
        CAST(coalesce(sum(CAST(ferido_leve AS int)), 0) AS smallint) AS feridos_leves,
        CAST(coalesce(sum(CAST(ileso AS int)), 0) AS smallint) AS ilesos
        FROM people_v
        GROUP BY {key_sql}
    """)

    df_vehicles = df_vehicles.select(*[F.col(k).alias(f'_{k}') for k in keys + ['id']], 'veiculos')
    condition = F.lit(True)
    for k in keys + ['id']:
        condition = condition & (df[k] == df_vehicles[f'_{k}'])
    df = df.join(df_vehicles, condition, 'left').drop(*[f'_{k}' for k in keys + ['id']])

    return df.withColumns({
        'gravidade': F.when(F.col('mortos') > 0, 'Com mortos')
        .when((F.col('feridos_graves') + F.col('feridos_leves')) > 0, 'Com feridos')
        .otherwise('Sem vítimas'),
        'muitas_pessoas': F.col('pessoas') > 50
    })


# todas as combinações de causa e tipo de cada acidente do 2017+ (sem repetir por pessoa)
def build_accident_causes(df_raw):

    extras = [c for c in ['ano', 'arquivo_origem', 'data_ingestao'] if c in df_raw.columns]
    df = df_raw.select(
        to_num('id').cast('bigint').alias('id'),
        (strip('causa_principal') == 'Sim').alias('causa_principal'),
        strip('causa_acidente').alias('causa_acidente'),
        F.col('ordem_tipo_acidente').cast('tinyint').alias('ordem_tipo_acidente'),
        strip('tipo_acidente').alias('tipo_acidente'),
        *extras
    ).distinct()

    causa_entries = []
    for cause, group in mp.CAUSA_TO_GRUPO.items():
        causa_entries += [F.lit(cause), F.lit(group)]
    causa_map = F.create_map(*causa_entries)

    df = df.withColumns({
        'causa_grupo': F.when(F.col('causa_acidente').isin(list(mp.CAUSA_TO_GRUPO)), causa_map[F.col('causa_acidente')]).otherwise('Outras'),
        'tipo_acidente': F.when(F.col('tipo_acidente') == '', F.lit(None)).otherwise(F.col('tipo_acidente'))
    })

    return df.withColumn('tipo_acidente_grupo', apply_map('tipo_acidente', mp.TIPO_ACIDENTE_GRUPO))


# acrescenta a data de ingestão (do log de ingestão no HDFS) pelo ano e arquivo de origem
def add_ingestion(df, df_ingest):

    lookup = df_ingest.select(
        F.col('ano').cast('int').alias('_ano'), F.col('arquivo_origem').alias('_arquivo'), 'data_ingestao'
    )

    return df.join(
        F.broadcast(lookup), (df.ano == lookup._ano) & (df.arquivo_origem == lookup._arquivo), 'left'
    ).drop('_ano', '_arquivo')


# pipeline de um conjunto (todos os anos juntos): devolve as três tabelas e as linhas de log
def clean_dataset(df_raw, dataset, df_lookup, df_ingest=None):

    log = []
    df_raw = add_row_index(df_raw)
    if df_ingest is not None:
        df_raw = add_ingestion(df_raw, df_ingest)

    df = select_people(df_raw, dataset, log)
    df = df.withColumnsRenamed({'data_inversa': 'data', 'condicao_metereologica': 'condicao_meteorologica'})
    df = df.persist()
    df = nullify_missing(df, log)
    df = fix_ids(df, log)
    df = parse_dates(df, log)
    df = harmonize_categories(df, log)
    df = clean_numbers(df, log)
    df = match_municipalities(df, df_lookup, log)

    # colunas que deixam de ser necessárias: os binários do bat repetem o estado físico
    unused = ['causa_principal', 'ordem_tipo_acidente', 'ilesos', 'feridos_leves', 'feridos_graves', 'mortos', 'conjunto']
    df = df.drop(*[c for c in unused if c in df.columns])
    df = add_derived(df, dataset).persist()

    # o perfil ausente não é alterado, só contado (a decisão é manter como nulo)
    n, stats = count_where(df, perfil=F.col('idade').isNull() | F.col('sexo').isNull() | F.col('estado_fisico').isNull())
    log.append(log_entry('ausentes_perfil', n, n, stats['perfil']))

    df_accidents = build_accidents(df, df_raw).persist()
    n, stats = count_where(df_accidents, muitas=F.col('muitas_pessoas'))
    log.append(log_entry('muitas_pessoas', n, n, stats['muitas']))

    df_causes = build_accident_causes(df_raw) if dataset == 'all_causes' else None

    return df.drop('_row'), df_accidents, df_causes, log


# população com 2023 interpolado e "..." como nulo
def build_population(df_population, df_municipalities):

    df_uf_names = df_municipalities.select('uf', F.col('uf_nome').alias('_uf_nome')).distinct()
    df_mun_uf = df_municipalities.select(F.col('codigo_ibge').alias('_codigo'), F.col('uf').alias('_uf_mun'))

    df = (
        df_population.withColumn('populacao', F.col('populacao').cast('bigint'))
        .join(df_uf_names, df_population.nome == df_uf_names._uf_nome, 'left')
        .join(df_mun_uf, df_population.codigo_ibge == df_mun_uf._codigo, 'left')
        .withColumn('uf', F.coalesce('uf', '_uf_mun'))
        .drop('_uf_nome', '_codigo', '_uf_mun')
    )
    df = df.persist()
    dots = df.filter(F.col('populacao').isNull()).count()

    # grade completa de anos por localidade pra interpolar o 2023
    spark = df.sparkSession
    df_years = spark.range(2007, 2026).select(F.col('id').cast('long').alias('ano'))
    df_grid = df.select('nivel', 'codigo_ibge', 'nome', 'uf').distinct().crossJoin(df_years)
    df_values = df.select(
        F.col('nivel').alias('_nivel'), F.col('codigo_ibge').alias('_codigo'), F.col('ano').alias('_ano'), 'populacao', 'tabela_sidra'
    )
    df = df_grid.join(
        df_values, (df_grid.nivel == df_values._nivel) & (df_grid.codigo_ibge == df_values._codigo) & (df_grid.ano == df_values._ano), 'left'
    ).drop('_nivel', '_codigo', '_ano')

    # interpolação linear entre o valor anterior e o próximo não nulo (as pontas continuam nulas)
    past = Window.partitionBy('nivel', 'codigo_ibge').orderBy('ano').rowsBetween(Window.unboundedPreceding, Window.currentRow)
    future = Window.partitionBy('nivel', 'codigo_ibge').orderBy('ano').rowsBetween(Window.currentRow, Window.unboundedFollowing)
    known = F.col('populacao').isNotNull()
    prev_v = F.last(F.when(known, F.col('populacao')), True).over(past)
    prev_a = F.last(F.when(known, F.col('ano')), True).over(past)
    next_v = F.first(F.when(known, F.col('populacao')), True).over(future)
    next_a = F.first(F.when(known, F.col('ano')), True).over(future)
    line = prev_v + (next_v - prev_v) * (F.col('ano') - prev_a) / (next_a - prev_a)

    df = df.withColumn('interpolado', ~known & (F.col('ano') == 2023)).withColumn(
        'populacao', F.bround(F.when(known, F.col('populacao').cast('double')).otherwise(line), 0).cast('bigint')
    )
    n, stats = count_where(df, interpolados=F.col('interpolado'))
    log = log_entry('populacao_2023', n, n, stats['interpolados'] + dots)

    return df, log
