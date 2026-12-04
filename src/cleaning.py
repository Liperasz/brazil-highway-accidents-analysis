import unicodedata

import polars as pl

import mappings as mp
from config import BRAZIL_BOUNDS, MISSING_TOKENS, UF_REGIONS


# texto de cada decisão do log de limpeza (problema, decisão, justificativa), na ordem em que são aplicadas
STEPS = {
    'granularidade': (
        'Granularidade diferente: no 2017+ cada pessoa se repete por causa e tipo de acidente',
        'Tabela people com só a causa principal e o primeiro tipo; causas e tipos vão para accident_causes',
        'É o mesmo critério do arquivo "por pessoa" da PRF, o que deixa 2007-2016 e 2017+ comparáveis sem perder as causas'
    ),
    'veiculo_sem_pessoa': (
        'Linhas de veículo sem pessoa (pesid NA) no 2017+',
        'Removidas de people (continuam contando no número de veículos do acidente)',
        'Não representam nenhuma pessoa envolvida, então inflariam as contagens de pessoas'
    ),
    'uf_nula': (
        'UF registrada como (null)',
        'Linha removida',
        'Sem UF não é possível localizar o acidente nem calcular taxa, e são só poucas linhas'
    ),
    'pessoa_repetida': (
        'Pessoa repetida (mesmo id e pesid) no 2007-2016',
        'Mantida só a primeira ocorrência',
        'As repetições têm o mesmo estado físico, veículo e idade (mudam só campos do acidente ou o tipo de envolvido), então contar as duas inflaria pessoas e mortos'
    ),
    'ausentes_texto': (
        'Ausentes escritos como texto (NA, (null), Não Informado, Ignorado, Inválido, I, -1, vazio)',
        'Todos convertidos para nulo, depois de tirar os espaços sobrando',
        'O mesmo significado escrito de vários jeitos impede contar ausentes e cria categorias falsas'
    ),
    'id_notacao_cientifica': (
        'Identificador do acidente em notação científica (1e+05, 6e+05) em alguns anos do BAT',
        'Convertido para número inteiro (100000, 600000)',
        'São só ids redondos exportados nesse formato, e nenhum outro acidente usa esses números, então a conversão é exata'
    ),
    'data_formatos': (
        'Data em 3 formatos, com 2016 em dd/mm/aa',
        'Conversão para Date escolhendo o formato pelo tamanho do texto; dia da semana recalculado a partir da data',
        'Com o formato errado o ano 2016 vira o ano 16; recalcular o dia da semana padroniza a grafia dos dois sistemas'
    ),
    'grafias': (
        'Categorias com grafias diferentes entre os sistemas (Morto x Óbito, Ceu Claro x Céu Claro, M x Masculino)',
        'Vocabulário do BR-Brasil mapeado para o do BAT; causas agrupadas em causa_grupo e tipos em tipo_acidente_grupo',
        'Sem harmonizar, a mesma categoria aparece duas vezes e a série 2007-2025 quebra em 2017'
    ),
    'idade_invalida': (
        'Idade impossível (acima de 110 ou negativa, ano digitado no lugar da idade)',
        'Convertida para nulo',
        'Não é possível saber a idade correta, e imputar um valor criaria pessoas que não existem'
    ),
    'ausentes_perfil': (
        'Aumento de ausentes em idade, sexo e estado físico a partir de 2017',
        'Mantidos como nulo, sem imputação (aparecem como "Não informado" nas análises)',
        'Imputar inventaria o perfil das vítimas; o viés é documentado: o BAT tem mais ausentes que o BR-Brasil'
    ),
    'fabricacao_invalida': (
        'Ano de fabricação inválido (0, antes de 1950 ou depois do ano do acidente)',
        'Convertido para nulo',
        'Valores impossíveis distorcem a idade da frota; antes de 1950 é raríssimo e quase sempre erro de digitação'
    ),
    'km_invalido': (
        'Km com ponto ou vírgula e valores negativos ou acima de 1500',
        'Decimal padronizado e valores impossíveis convertidos para nulo',
        'A quilometragem das BRs reinicia em cada UF e nenhuma passa de 1500 km dentro de um estado'
    ),
    'coordenada_invalida': (
        'Coordenadas fora do Brasil',
        'Latitude e longitude convertidas para nulo',
        'Um ponto fora do país não pode ser um acidente em BR federal'
    ),
    'municipio_corrigido': (
        'Municípios da PRF que não casam com o IBGE (nomes antigos e grafias)',
        'Nome normalizado (sem acento e apóstrofo) e tabela de correção para municípios renomeados',
        'O código IBGE é a chave para juntar a população e fazer os mapas'
    ),
    'municipio_sem_match': (
        'Municípios que continuam sem código IBGE depois da correção',
        'Mantidos com codigo_ibge nulo',
        'São nomes de outra UF ou sem município informado; ficam fora só das taxas por município'
    ),
    'muitas_pessoas': (
        'Acidentes com muitas pessoas (ex.: 248 pessoas em 6 veículos)',
        'Não removidos; marcados com muitas_pessoas = True quando passam de 50 pessoas',
        'Acidentes com ônibus e engavetamentos são reais, então a regra só sinaliza para quem quiser excluir'
    ),
    'populacao_2023': (
        'População sem 2023 e com "..." para municípios que não existiam',
        'Interpolação linear de 2023 por localidade; "..." convertido para nulo',
        'O IBGE não publicou estimativa nem censo para 2023, e a população varia de forma suave entre 2022 e 2024'
    ),
    'multa_colunas': (
        'Cabeçalhos das multas com 49 grafias para 26 colunas, ordem diferente e colunas que existem só em alguns anos',
        'Mapa FINES_COLUMN_MAP (cabeçalho original para nome canônico), leitura por nome e coluna ausente preenchida com nulo',
        'Sem o mapa o schema quebra a cada grupo de layout (2007-2014, 2015-2016, 2017-2018, 2019, 2020, 2021, 2022-2025)'
    ),
    'multa_especie_tipo': (
        'especie é a categoria do CTB (PASSAGEIRO, CARGA...) e não o tipo do veículo; o tipo real só existe a partir de 2022',
        'veiculo_grupo vem de tipo_veiculo (2022+) e fica nulo em 2007-2021; a espécie continua como coluna',
        'Inferir moto ou automóvel por marca ou modelo erraria muito (a mesma marca faz carro e moto)'
    ),
    'multa_enquadramento_formatos': (
        'Enquadramento em dois formatos ("218 I" e "art. 218, I", mais "art, 165") a partir de ago/2024',
        'Artigo e inciso extraídos com expressão que aceita os dois formatos antes de agrupar em infracao_grupo',
        'Sem isso cerca de 40% das multas de ago/2024 a 2025 cairiam em "Demais"'
    ),
    'multa_ausentes_texto': (
        'Ausentes escritos de vários jeitos (vazio, NA, N/I, Não informado, NAO INFORMADO, -1)',
        'Todos convertidos para nulo, depois de tirar os espaços sobrando',
        'O mesmo significado escrito de vários jeitos impede contar ausentes e cria categorias falsas'
    ),
    'multa_2024_sem_junho': (
        'Ano 2024 sem o mês de junho na fonte (-8,2% contra o Anuário) e 2023 com +2,0% sem explicação',
        'Mantidos como estão e documentados; nada é imputado',
        'Não há como recuperar o mês; comparações anuais de 2024 precisam de ressalva'
    ),
    'multa_hora': (
        'hora ausente em 2007-2014 e, de 2019 em diante, só a hora inteira (sem minutos)',
        'hora como inteiro de 0 a 23, nula quando ausente ou inválida; minutos descartados',
        'A distribuição por hora é plausível, então 0 h é hora real; análise por hora só de 2015 em diante'
    ),
    'multa_estrangeiro_abordagem': (
        'veiculo_estrangeiro muda de significado em 2022 (S/N vira país da placa) e abordagem usa S/C',
        'veiculo_estrangeiro verdadeiro se S ou país fora de BR, N e 99; abordagem verdadeira se C',
        'Mantém a série comparável; S = sem abordagem (fiscalização eletrônica, cerca de 98% das multas de velocidade)'
    ),
    'multa_municipio': (
        'Município das multas que não casa com o IBGE (Campos dos Goytacazes, Itaporanga d Ajuda, D Oeste...)',
        'Tabela de correção MUNICIPALITY_FIXES ampliada; o que sobrar fica com codigo_ibge nulo',
        'Reaproveita a regra dos acidentes; 98,8% a 99,99% das linhas já casam'
    ),
    'multa_duplicadas': (
        'Linhas repetidas por (numero_auto, codigo_infracao, enquadramento) em 2019+ e linhas idênticas nos anos sem número do auto',
        'Removida só a repetição por (numero_auto, codigo_infracao, enquadramento); linhas idênticas sem número do auto são mantidas e só contadas',
        'Sem chave não dá para saber se é repetição ou infração simultânea no mesmo ponto'
    ),
    'multa_duplicadas_sem_auto': (
        'Linhas totalmente idênticas nos anos sem número do auto (2007-2018), sem como saber se são repetição ou infração simultânea',
        'Mantidas; só contadas (linhas_afetadas = idênticas além da primeira)',
        'Sem chave não dá para distinguir repetição de infrações simultâneas no mesmo ponto'
    ),
    'multa_br_km': (
        'BR 0 ou acima de 500 e km acima de 1500',
        'Convertidos para nulo; km 0 é mantido; km_inicio = piso de km/10 vezes 10',
        'São valores impossíveis e raros; km 0 é o início da rodovia'
    ),
    'multa_medicao': (
        'Medição Infração muda de significado (velocidade medida até 2018, tipo de medição de 2019 em diante) e Qtd Infrações é sempre 1',
        'Colunas ignoradas; ficam medicao_considerada e excesso_verificado (não numéricos viram nulo)',
        'Não são comparáveis entre os grupos de layout; contar linhas equivale a contar infrações'
    ),
    'multa_aspas': (
        'Uma linha com aspas sem fechar em infraçoes2024_12b.csv',
        'Lida com leitor tolerante (PERMISSIVE) no Spark',
        'Um leitor estrito derruba o arquivo inteiro por causa de uma linha'
    )
}

WEEKDAYS = ['segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado', 'domingo']
AGE_GROUPS = ['0-17', '18-24', '25-34', '35-44', '45-59', '60+']

# colunas que são do acidente (iguais em todas as pessoas do mesmo acidente)
ACCIDENT_COLUMNS = [
    'sistema', 'data', 'horario', 'hora', 'mes', 'ano_mes', 'dia_semana', 'fim_de_semana', 'uf', 'regiao', 'br',
    'km', 'municipio', 'municipio_ibge', 'codigo_ibge', 'causa_acidente', 'causa_grupo', 'tipo_acidente', 'tipo_acidente_grupo',
    'classificacao_acidente', 'fase_dia', 'sentido_via', 'condicao_meteorologica', 'tipo_pista', 'tracado_via',
    'uso_solo', 'latitude', 'longitude', 'regional', 'delegacia', 'uop'
]

# colunas finais da tabela people, na ordem; as que um sistema não tem entram como nulas com esse tipo
PEOPLE_SCHEMA = {
    'id': pl.Int64, 'pesid': pl.Int64, 'id_veiculo': pl.Int64, 'sistema': pl.Categorical, 'data': pl.Date,
    'horario': pl.Time, 'hora': pl.Int8, 'mes': pl.Int8, 'ano_mes': pl.Date, 'dia_semana': pl.Categorical,
    'fim_de_semana': pl.Boolean, 'uf': pl.Categorical, 'regiao': pl.Categorical, 'br': pl.Int16, 'km': pl.Float32,
    'municipio': pl.String, 'municipio_ibge': pl.String, 'codigo_ibge': pl.String, 'causa_acidente': pl.Categorical,
    'causa_grupo': pl.Categorical, 'tipo_acidente': pl.Categorical, 'tipo_acidente_grupo': pl.Categorical,
    'classificacao_acidente': pl.Categorical, 'fase_dia': pl.Categorical, 'sentido_via': pl.Categorical,
    'condicao_meteorologica': pl.Categorical, 'tipo_pista': pl.Categorical, 'tracado_via': pl.String,
    'uso_solo': pl.Categorical, 'latitude': pl.Float64, 'longitude': pl.Float64, 'regional': pl.Categorical,
    'delegacia': pl.Categorical, 'uop': pl.Categorical, 'tipo_veiculo': pl.Categorical, 'marca': pl.String,
    'ano_fabricacao_veiculo': pl.Int16, 'tipo_envolvido': pl.Categorical, 'estado_fisico': pl.Categorical,
    'idade': pl.Int16, 'faixa_etaria': pl.Enum(['0-17', '18-24', '25-34', '35-44', '45-59', '60+']),
    'sexo': pl.Categorical, 'nacionalidade': pl.Categorical, 'naturalidade': pl.String, 'morto': pl.Boolean,
    'ferido_grave': pl.Boolean, 'ferido_leve': pl.Boolean, 'ileso': pl.Boolean
}

CATEGORICAL_COLUMNS = [
    'sistema', 'dia_semana', 'uf', 'regiao', 'causa_acidente', 'causa_grupo', 'tipo_acidente',
    'tipo_acidente_grupo', 'classificacao_acidente', 'fase_dia', 'sentido_via', 'condicao_meteorologica',
    'tipo_pista', 'uso_solo', 'tipo_veiculo', 'tipo_envolvido', 'estado_fisico', 'sexo', 'regional',
    'delegacia', 'uop', 'nacionalidade'
]


def to_num(column):

    return pl.col(column).str.replace(',', '.').cast(pl.Float64, strict=False)


# a data vem em 3 formatos; dd/mm/aa é escolhido pelo tamanho, senão o formato de 4 dígitos lê "16" como o ano 16
def parse_date(column='data'):

    text = pl.col(column)

    return (
        pl.when(text.str.contains('-')).then(text.str.to_date('%Y-%m-%d', strict=False))
        .when(text.str.len_chars() == 8).then(text.str.to_date('%d/%m/%y', strict=False))
        .otherwise(text.str.to_date('%d/%m/%Y', strict=False))
    )


# nome sem acento, maiúsculo e sem apóstrofo (a prf escreve DOESTE e o ibge D'Oeste)
def normalize_name(name):

    if name is None:
        return None

    name = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode()
    name = name.upper().replace("'", '').replace('-', ' ')

    return ' '.join(name.split())


def log_entry(key, before, after, affected):

    return {'etapa': key, 'linhas_antes': before, 'linhas_depois': after, 'linhas_afetadas': affected}


# tabela de busca (uf, nome normalizado) -> código e nome oficial do ibge, já com as correções manuais
def build_municipality_lookup(df_municipalities):

    df_lookup = df_municipalities.select(
        'uf',
        'codigo_ibge',
        pl.col('municipio').alias('municipio_ibge'),
        pl.col('municipio').map_elements(normalize_name, return_dtype=pl.String).alias('chave')
    )

    # cada correção aponta pro município oficial; se o nome não existir no ibge é erro na tabela de correção
    fixes = []
    for (uf, key), official_name in mp.MUNICIPALITY_FIXES.items():
        match = df_lookup.filter((pl.col('uf') == uf) & (pl.col('municipio_ibge') == official_name))
        if match.height != 1:
            raise ValueError(f"Correção de município sem par no IBGE: {uf} {official_name}")
        fixes.append(match.with_columns(chave=pl.lit(key)))

    return pl.concat([df_lookup.with_columns(corrigido=pl.lit(False)), pl.concat(fixes).with_columns(corrigido=pl.lit(True))])


# linhas por pessoa: no 2017+ só a causa principal e o primeiro tipo (as linhas de veículo sem pessoa saem)
def select_people(df, dataset, log):

    if dataset == 'all_causes':
        before = df.height
        df = df.filter((pl.col('causa_principal') == 'Sim') & (pl.col('ordem_tipo_acidente') == '1'))
        log.append(log_entry('granularidade', before, df.height, before - df.height))

        before = df.height
        df = df.filter(pl.col('pesid') != 'NA')
        log.append(log_entry('veiculo_sem_pessoa', before, df.height, before - df.height))

    before = df.height
    df = df.filter(pl.col('uf').str.strip_chars() != '(null)')
    log.append(log_entry('uf_nula', before, df.height, before - df.height))

    before = df.height
    df = df.unique(subset=['id', 'pesid'], keep='first', maintain_order=True)
    log.append(log_entry('pessoa_repetida', before, df.height, before - df.height))

    return df


# tira os espaços e troca todos os textos de ausente por nulo
def nullify_missing(df, log):

    tokens = [token for token in MISSING_TOKENS if token != 'I']
    string_columns = [c for c, dtype in df.schema.items() if dtype == pl.String]

    def is_token(column):

        text = pl.col(column).str.strip_chars()
        token = text.is_in(tokens)

        # -1 só significa ausente na idade, e I (inválido) só no sexo
        if column == 'idade':
            token = token | (text == '-1')
        if column == 'sexo':
            token = token | (text == 'I')

        return token

    affected = df.select(pl.any_horizontal([is_token(c) for c in string_columns]).sum()).item()
    df = df.with_columns([
        pl.when(is_token(c)).then(None).otherwise(pl.col(c).str.strip_chars()).alias(c)
        for c in string_columns
    ])
    log.append(log_entry('ausentes_texto', df.height, df.height, affected))

    return df


# ids redondos que vieram como 6e+05 voltam a ser inteiros (via float, que é exato pra esses valores)
def fix_ids(df, log):

    affected = df.select(pl.col('id').str.contains('e[+-]').sum()).item()
    df = df.with_columns(
        id=to_num('id').cast(pl.Int64),
        pesid=to_num('pesid').cast(pl.Int64)
    )
    log.append(log_entry('id_notacao_cientifica', df.height, df.height, affected))

    return df


def parse_dates(df, log):

    affected = df.select((~pl.col('data').str.contains('-')).sum()).item()
    df = df.with_columns(data=parse_date())

    if df['data'].null_count() > 0:
        raise ValueError(f"{df['data'].null_count()} datas não convertidas")

    df = df.with_columns(
        horario=pl.col('horario').str.to_time('%H:%M:%S', strict=False),
        dia_semana=pl.col('data').dt.weekday().replace_strict(dict(enumerate(WEEKDAYS, 1)), return_dtype=pl.String)
    )
    log.append(log_entry('data_formatos', df.height, df.height, affected))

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
    mapped = {c: pl.col(c).replace(mapping) for c, mapping in column_maps.items()}

    changed = pl.any_horizontal([(pl.col(c).ne_missing(expr)) for c, expr in mapped.items()])
    affected = df.select(changed.sum()).item()

    df = df.with_columns(**mapped).with_columns(
        causa_grupo=pl.col('causa_acidente').replace_strict(mp.CAUSA_TO_GRUPO, default='Outras', return_dtype=pl.String),
        tipo_acidente_grupo=pl.col('tipo_acidente').replace(mp.TIPO_ACIDENTE_GRUPO)
    )
    log.append(log_entry('grafias', df.height, df.height, affected))

    return df


# regras numéricas: valores impossíveis viram nulo
def clean_numbers(df, year, log):

    df = df.with_columns(
        idade=to_num('idade'),
        ano_fabricacao_veiculo=to_num('ano_fabricacao_veiculo'),
        km=to_num('km'),
        br=to_num('br')
    )

    rules = {
        'idade_invalida': ('idade', (pl.col('idade') > 110) | (pl.col('idade') < 0)),
        'fabricacao_invalida': (
            'ano_fabricacao_veiculo',
            (pl.col('ano_fabricacao_veiculo') < 1950) | (pl.col('ano_fabricacao_veiculo') > year)
        ),
        'km_invalido': ('km', (pl.col('km') < 0) | (pl.col('km') > 1500))
    }
    for key, (column, invalid) in rules.items():
        affected = df.select(invalid.fill_null(False).sum()).item()
        df = df.with_columns(pl.when(invalid.fill_null(False)).then(None).otherwise(pl.col(column)).alias(column))
        log.append(log_entry(key, df.height, df.height, affected))

    # coordenadas só existem no 2017+
    if 'latitude' in df.columns:
        B = BRAZIL_BOUNDS
        df = df.with_columns(latitude=to_num('latitude'), longitude=to_num('longitude'))
        outside = (
            (pl.col('latitude') < B['lat_min']) | (pl.col('latitude') > B['lat_max'])
            | (pl.col('longitude') < B['lon_min']) | (pl.col('longitude') > B['lon_max'])
        ).fill_null(False)
        affected = df.select(outside.sum()).item()
        df = df.with_columns(
            latitude=pl.when(outside).then(None).otherwise(pl.col('latitude')),
            longitude=pl.when(outside).then(None).otherwise(pl.col('longitude'))
        )
        log.append(log_entry('coordenada_invalida', df.height, df.height, affected))

    return df


# junta o código ibge pelo nome normalizado do município + uf
def match_municipalities(df, df_lookup, log):

    df_names = df.select('uf', 'municipio').unique().with_columns(
        chave=pl.col('municipio').map_elements(normalize_name, return_dtype=pl.String)
    )
    df_names = df_names.join(df_lookup, on=['uf', 'chave'], how='left').drop('chave')
    df = df.join(df_names, on=['uf', 'municipio'], how='left', nulls_equal=True)

    log.append(log_entry('municipio_corrigido', df.height, df.height, df.select(pl.col('corrigido').fill_null(False).sum()).item()))
    log.append(log_entry('municipio_sem_match', df.height, df.height, df['codigo_ibge'].null_count()))

    return df.drop('corrigido')


# colunas derivadas e tipos finais da tabela people
def add_derived(df, dataset):

    df = df.with_columns(
        sistema=pl.lit('BAT' if dataset == 'all_causes' else 'BR-Brasil'),
        regiao=pl.col('uf').replace_strict(UF_REGIONS, default=None),
        mes=pl.col('data').dt.month().cast(pl.Int8),
        ano_mes=pl.col('data').dt.truncate('1mo'),
        hora=pl.col('horario').dt.hour().cast(pl.Int8),
        fim_de_semana=pl.col('dia_semana').is_in(['sábado', 'domingo']),
        faixa_etaria=pl.col('idade').bin_intervals([17, 24, 34, 44, 59], labels=AGE_GROUPS, right_closed=True),
        morto=pl.col('estado_fisico') == 'Óbito',
        ferido_grave=pl.col('estado_fisico') == 'Lesões Graves',
        ferido_leve=pl.col('estado_fisico') == 'Lesões Leves',
        ileso=pl.col('estado_fisico') == 'Ileso'
    )

    df = df.with_columns(
        id_veiculo=to_num('id_veiculo').cast(pl.Int64),
        idade=pl.col('idade').cast(pl.Int16),
        ano_fabricacao_veiculo=pl.col('ano_fabricacao_veiculo').cast(pl.Int16),
        br=pl.col('br').cast(pl.Int16),
        km=pl.col('km').cast(pl.Float32)
    )

    df = df.with_columns([pl.col(c).cast(pl.Categorical) for c in CATEGORICAL_COLUMNS if c in df.columns])

    # mesmo schema nos dois sistemas, pra todas as partições poderem ser lidas juntas
    missing = [pl.lit(None, dtype=dtype).alias(c) for c, dtype in PEOPLE_SCHEMA.items() if c not in df.columns]

    return df.with_columns(missing).select([pl.col(c).cast(dtype) for c, dtype in PEOPLE_SCHEMA.items()])


# uma linha por acidente: atributos do acidente + contagens das pessoas
def build_accidents(df_people, df_raw):

    # veículos contados na bronze inteira do ano, incluindo as linhas de veículo sem pessoa
    df_vehicles = df_raw.group_by(to_num('id').cast(pl.Int64).alias('id')).agg(
        veiculos=pl.col('id_veiculo').filter(~pl.col('id_veiculo').str.strip_chars().is_in(MISSING_TOKENS)).n_unique().cast(pl.Int16)
    )
    columns = [c for c in ACCIDENT_COLUMNS if c in df_people.columns]

    df = df_people.group_by('id', maintain_order=True).agg(
        [pl.col(c).first() for c in columns]
        + [
            pl.len().cast(pl.Int16).alias('pessoas'),
            pl.col('morto').sum().cast(pl.Int16).alias('mortos'),
            pl.col('ferido_grave').sum().cast(pl.Int16).alias('feridos_graves'),
            pl.col('ferido_leve').sum().cast(pl.Int16).alias('feridos_leves'),
            pl.col('ileso').sum().cast(pl.Int16).alias('ilesos')
        ]
    )

    return df.join(df_vehicles, on='id', how='left').with_columns(
        gravidade=(
            pl.when(pl.col('mortos') > 0).then(pl.lit('Com mortos'))
            .when((pl.col('feridos_graves') + pl.col('feridos_leves')) > 0).then(pl.lit('Com feridos'))
            .otherwise(pl.lit('Sem vítimas'))
        ).cast(pl.Categorical),
        muitas_pessoas=pl.col('pessoas') > 50
    )


# todas as combinações de causa e tipo de cada acidente do 2017+ (sem repetir por pessoa)
def build_accident_causes(df_raw):

    df = df_raw.select(
        to_num('id').cast(pl.Int64).alias('id'),
        (pl.col('causa_principal').str.strip_chars() == 'Sim').alias('causa_principal'),
        pl.col('causa_acidente').str.strip_chars(),
        pl.col('ordem_tipo_acidente').cast(pl.Int8, strict=False),
        pl.col('tipo_acidente').str.strip_chars()
    ).unique(maintain_order=True)

    return df.with_columns(
        causa_grupo=pl.col('causa_acidente').replace_strict(mp.CAUSA_TO_GRUPO, default='Outras', return_dtype=pl.String),
        tipo_acidente=pl.when(pl.col('tipo_acidente') == '').then(None).otherwise(pl.col('tipo_acidente'))
    ).with_columns(
        tipo_acidente_grupo=pl.col('tipo_acidente').replace(mp.TIPO_ACIDENTE_GRUPO)
    ).with_columns([pl.col(c).cast(pl.Categorical) for c in ['causa_acidente', 'causa_grupo', 'tipo_acidente', 'tipo_acidente_grupo']])


# pipeline de um ano: devolve as três tabelas e as linhas de log
def clean_year(df_raw, dataset, year, df_lookup):

    log = []

    df = select_people(df_raw, dataset, log)
    df = df.rename({'data_inversa': 'data', 'condicao_metereologica': 'condicao_meteorologica'})
    df = nullify_missing(df, log)
    df = fix_ids(df, log)
    df = parse_dates(df, log)
    df = harmonize_categories(df, log)
    df = clean_numbers(df, year, log)
    df = match_municipalities(df, df_lookup, log)

    # colunas que deixam de ser necessárias: os binários do bat repetem o estado físico (a eda mostrou que batem 100%)
    df = df.drop([c for c in ['causa_principal', 'ordem_tipo_acidente', 'ilesos', 'feridos_leves', 'feridos_graves', 'mortos', 'ano', 'conjunto'] if c in df.columns])
    df = add_derived(df, dataset)

    # o perfil ausente não é alterado, só contado (a decisão é manter como nulo)
    profile_missing = df.select(pl.any_horizontal(pl.col('idade').is_null(), pl.col('sexo').is_null(), pl.col('estado_fisico').is_null()).sum()).item()
    log.append(log_entry('ausentes_perfil', df.height, df.height, profile_missing))

    df_accidents = build_accidents(df, df_raw)
    log.append(log_entry('muitas_pessoas', df_accidents.height, df_accidents.height, df_accidents['muitas_pessoas'].sum()))

    df_causes = build_accident_causes(df_raw) if dataset == 'all_causes' else None

    return df, df_accidents, df_causes, log


# população com 2023 interpolado e "..." como nulo
def build_population(df_population, df_municipalities):

    df_uf_names = df_municipalities.select('uf', 'uf_nome').unique()
    df_mun_uf = df_municipalities.select('codigo_ibge', 'uf')

    df = df_population.with_columns(
        populacao=pl.col('populacao').cast(pl.Int64, strict=False)
    ).join(df_uf_names, left_on='nome', right_on='uf_nome', how='left').join(
        df_mun_uf, on='codigo_ibge', how='left', suffix='_mun'
    ).with_columns(
        uf=pl.coalesce('uf', 'uf_mun')
    ).drop('uf_mun')

    dots = df['populacao'].null_count()

    # grade completa de anos por localidade pra interpolar o 2023
    df_grid = df.select('nivel', 'codigo_ibge', 'nome', 'uf').unique().join(
        pl.DataFrame({'ano': list(range(2007, 2026))}), how='cross'
    )
    df = df_grid.join(df.select('nivel', 'codigo_ibge', 'ano', 'populacao', 'tabela_sidra'), on=['nivel', 'codigo_ibge', 'ano'], how='left')
    df = df.sort('nivel', 'codigo_ibge', 'ano').with_columns(
        interpolado=pl.col('populacao').is_null() & (pl.col('ano') == 2023),
        populacao=pl.col('populacao').interpolate().over('nivel', 'codigo_ibge').round(0).cast(pl.Int64)
    )
    log = log_entry('populacao_2023', df.height, df.height, int(df['interpolado'].sum()) + dots)

    return df, log
