from pathlib import Path


# caminhos do projeto (resolvidos a partir deste arquivo, então funciona de qualquer pasta)
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / 'data'
BRONZE_DIR = DATA_DIR / 'bronze'
REPORTS_DIR = ROOT_DIR / 'reports'
# subpastas de reports/ (logs de qualidade, figuras por tipo, métricas dos jobs Spark)
DATA_QUALITY_DIR = REPORTS_DIR / 'data_quality'
FIGURES_DIR = REPORTS_DIR / 'figures'
SPARK_RUNS_DIR = REPORTS_DIR / 'spark_runs'

PRF_DIR = BRONZE_DIR / 'prf'
PRF_RAW_DIR = PRF_DIR / 'raw'
PRF_CSV_DIR = PRF_DIR / 'csv'
PRF_MANIFEST_PATH = PRF_DIR / '_manifest.json'

IBGE_DIR = BRONZE_DIR / 'ibge'

METADATA_PATH = DATA_QUALITY_DIR / 'collection_metadata.csv'

# fonte PRF
PRF_PAGE_URL = 'https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dados-abertos-da-prf'

# dois conjuntos: o "todas as causas" só existe a partir de 2017, então 2007–2016 vem do "por pessoa"
# (2026 ainda está incompleto, por isso fica de fora)
# os ids são usados caso a página mude e o parse falhe (conferidos em 12/11/2026)
PRF_DATASETS = {
    'all_causes': {
        'label': 'Agrupados por pessoa - Todas as causas e tipos de acidentes',
        'years': list(range(2017, 2026)),
        'fallback_ids': {
            2017: '1Kv5mNgZvxtl0xwqsmDrxcaLY2KELxR-3',
            2018: '1J-012nSnIafOASNFvIYY_vDKKpM51w5_',
            2019: '1DAJYKVfkTcPhQodSmHp9rsG1Q8XJW-m3',
            2020: '1yQtVOsAlupPHQVVTmbJo0NR3XMzgHANO',
            2021: '1Gk3U6cMOZIevsDZHLi6J503xoCRS_lnI',
            2022: '1wskEgRC3ame7rncSDQ7qWhKsoKw1lohY',
            2023: '1-caam_dahYOf2eorq4mez04Om6DD5d_3',
            2024: '14qBOhrE1gioVtuXgxkCJ9kCA8YtUGXKA',
            2025: '1-PJGRbfSe7PVjU37A3wTCls_NRXyVGRD'
        }
    },
    'by_person': {
        'label': 'Agrupados por pessoa',
        'years': list(range(2007, 2017)),
        'fallback_ids': {
            2007: '1v2tz5wJYFlPBb-8ZIf-pchbSO-JT4YZG',
            2008: '1gabSVTay5faBo4r9VNksgxhKXuuxu71U',
            2009: '1gysMdwpeT3h4CUOGDkQMvFJzPp1Fn-bg',
            2010: '1Zg9SdeQa72Gu49ZhJosBuM7TkJcEYiaI',
            2011: '1XTcOujBbP_8AEYYrOfjxGxzqHcQYLNy2',
            2012: '1FYqtz2_QMvk0eOMhs9TOQHrmF4uOvv_W',
            2013: '1-zd3x9aTHD5cQH7SWGMDOQ-4-DuxVV1T',
            2014: '1qmCExfnS3nTYIZhDdJblJnn0jlTLWR3K',
            2015: '1oisqFB_DD3jAChYxBmiyQVR9WrGOwvQt',
            2016: '1zaBGNLk50krRVOxZmB-kfJl6zSOTdmMP'
        }
    }
}

# multas da prf (parte 2): um arquivo anual por ano, de 2007 a 2025 (2026 incompleto fica de fora)
# o título na página é "Documento CSV de multas AAAA"; ids fixos conferidos na página em 03/12/2026
PRF_FINES = {
    'label': 'multas',
    'years': list(range(2007, 2026)),
    'fallback_ids': {
        2007: '1OIeexP-0cJpJQfAG6cWjPddXW0z4SXTU',
        2008: '1EK7WwXqcdauwIM2n8Aurat4E4yO1SVyv',
        2009: '1MODOWfGFIyFdDLWRFWVdjPYX6M5ZGgcO',
        2010: '1I8s6x8jHDJZZ0QqIv49DT49GhR90kklW',
        2011: '18cXQ3TNm4QMBCfLpFOI-ddShTPD6LRWq',
        2012: '1k-yqSlq80JNmpGR7-tmRsuVYwxyy6JTD',
        2013: '1GKNSZ2-7D-aqZM1bn5qUk6YKAQLjd-24',
        2014: '1133HkHiaS9R-xs2ZU1y2yP8ffWClG9nS',
        2015: '1WNiU50NvZVKkEbpE-xIM_NlNFiHpQKtB',
        2016: '1-MG0CS-1hNe_TtPKiT7xFgbt0yPNTjgA',
        2017: '1ZvDMNXox-R5xYvKKeT4wwCMro5Lz09VO',
        2018: '1eeGZv7CUzSYS1KTq4If0QLOmaoQ8J3zB',
        2019: '1R5LiAULtB22HP0EkG8GSwzTTSAvbp35L',
        2020: '1e9DfwTd4DlQ57Wl0zGx3pvBBTuq07sUW',
        2021: '1kgHHk0lurTuu4ZEn4Vhfo5W0ejOvDnZJ',
        2022: '1-oY2e1W4cjmbZCgdcGnmPCIod4MFCSpg',
        2023: '106pwbYv84gCtLhhcbi0B_4qyUQxfH2n3',
        2024: '156WEl9V3AiAbkcE1AJij6Sslqu_qLQs7',
        2025: '10nxiQR5tZcNp3Pg7f69ysv0dc87UGDHc'
    }
}

# anos cobertos somando os dois conjuntos (usado também na coleta do IBGE)
YEARS = sorted(year for dataset in PRF_DATASETS.values() for year in dataset['years'])

# fonte IBGE
SIDRA_URL = 'https://apisidra.ibge.gov.br/values'
IBGE_LOCALITIES_URL = 'https://servicodados.ibge.gov.br/api/v1/localidades/municipios'

# malhas (geojson) pros mapas: ufs do brasil e municípios do paraná
IBGE_MESH_URLS = {
    'uf': 'https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR?formato=application/vnd.geo+json&intrarregiao=UF&qualidade=minima',
    'municipios_pr': 'https://servicodados.ibge.gov.br/api/v3/malhas/estados/41?formato=application/vnd.geo+json&intrarregiao=municipio&qualidade=minima'
}

# malha nacional por município (qualidade mínima), usada só para calcular os centroides do painel
IBGE_MESH_MUNICIPIOS_BR = 'https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR?formato=application/vnd.geo+json&intrarregiao=municipio&qualidade=minima'

# tentativas de download antes de desistir
MAX_RETRIES = 5

# textos que a prf usa para dizer que o valor não existe (comparados depois de tirar os espaços)
MISSING_TOKENS = ['', 'NA', '(null)', 'Não Informado', 'Ignorado', 'Ignorada', 'Inválido', 'I']

# tipo que cada coluna deve ter depois da limpeza (vem do dicionário de dados)
EXPECTED_TYPES = {
    'id': 'Int64',
    'pesid': 'Int64',
    'data_inversa': 'Date',
    'dia_semana': 'Categorical',
    'horario': 'Time',
    'uf': 'Categorical',
    'br': 'Int16',
    'km': 'Float32',
    'municipio': 'String',
    'causa_principal': 'Boolean',
    'causa_acidente': 'Categorical',
    'ordem_tipo_acidente': 'Int8',
    'tipo_acidente': 'Categorical',
    'classificacao_acidente': 'Categorical',
    'fase_dia': 'Categorical',
    'sentido_via': 'Categorical',
    'condicao_metereologica': 'Categorical',
    'tipo_pista': 'Categorical',
    'tracado_via': 'String',
    'uso_solo': 'Categorical',
    'id_veiculo': 'Int64',
    'tipo_veiculo': 'Categorical',
    'marca': 'String',
    'ano_fabricacao_veiculo': 'Int16',
    'tipo_envolvido': 'Categorical',
    'estado_fisico': 'Categorical',
    'idade': 'Int16',
    'sexo': 'Categorical',
    'ilesos': 'Boolean',
    'feridos_leves': 'Boolean',
    'feridos_graves': 'Boolean',
    'mortos': 'Boolean',
    'latitude': 'Float64',
    'longitude': 'Float64',
    'regional': 'Categorical',
    'delegacia': 'Categorical',
    'uop': 'Categorical',
    'nacionalidade': 'Categorical',
    'naturalidade': 'String'
}

# caixa que contém o território brasileiro (usada pra achar coordenadas impossíveis)
BRAZIL_BOUNDS = {
    'lat_min': -33.8,
    'lat_max': 5.3,
    'lon_min': -74.0,
    'lon_max': -28.8
}

UF_REGIONS = {
    'AC': 'Norte', 'AP': 'Norte', 'AM': 'Norte', 'PA': 'Norte', 'RO': 'Norte', 'RR': 'Norte', 'TO': 'Norte',
    'AL': 'Nordeste', 'BA': 'Nordeste', 'CE': 'Nordeste', 'MA': 'Nordeste', 'PB': 'Nordeste',
    'PE': 'Nordeste', 'PI': 'Nordeste', 'RN': 'Nordeste', 'SE': 'Nordeste',
    'DF': 'Centro-Oeste', 'GO': 'Centro-Oeste', 'MT': 'Centro-Oeste', 'MS': 'Centro-Oeste',
    'ES': 'Sudeste', 'MG': 'Sudeste', 'RJ': 'Sudeste', 'SP': 'Sudeste',
    'PR': 'Sul', 'RS': 'Sul', 'SC': 'Sul'
}
