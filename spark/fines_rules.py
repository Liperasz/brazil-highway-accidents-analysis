# regras de limpeza das multas da PRF sem dependência de engine: funções puras em Python/regex
# (testáveis no host sem pyspark) e as expressões Spark equivalentes, importadas só quando usadas
import re
import unicodedata

import mappings as mp

# textos que significam "sem valor" nas multas
FINES_MISSING_TOKENS = ['', 'NA', '(null)', 'N/I', 'Não informado', 'NAO INFORMADO', 'Inválido', '-1', "'-1"]

# 2007-2021: "218 I", "165-A", "165 B"; 2022+: "art. 218, I", "art, 165"
ENQ_REGEX = r'(?i)^(?:art[.,]?\s*)?(\d+(?:-[A-Z])?)(?:[\s,*§]*([IVX]+|B)\b)?'
_ENQ = re.compile(r'^(?:art[.,]?\s*)?(\d+(?:-[A-Z])?)(?:[\s,*§]*([IVX]+|B)\b)?', re.IGNORECASE)


def clean_missing(value):

    if value is None:
        return None
    value = value.strip()

    return None if value in FINES_MISSING_TOKENS else value


def parse_enquadramento(value):

    # devolve (artigo, inciso) ou (None, None)
    value = clean_missing(value)
    match = _ENQ.match(value) if value else None
    if not match:
        return None, None

    article, inciso = match.group(1).upper(), match.group(2)

    return article, inciso.upper() if inciso else None


def infracao_grupo(enquadramento):

    article, inciso = parse_enquadramento(enquadramento)
    if article is None:
        return 'Demais'
    if inciso and f'{article} {inciso}' in mp.INFRACAO_GRUPO:
        return mp.INFRACAO_GRUPO[f'{article} {inciso}']

    return mp.INFRACAO_GRUPO.get(article, 'Demais')


def _vehicle_key(value):

    value = clean_missing(value)
    if value is None:
        return None
    value = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode()

    return ' '.join(value.upper().replace('-', ' ').replace('/', ' ').split())


# tipo do veículo (multas ou acidentes) -> grupo; nulo se ausente/não informado, "Outros" se desconhecido.
# Não aceitar especie aqui: PASSAGEIRO, CARGA etc. não são tipos de veículo
def veiculo_grupo(tipo_veiculo):

    key = _vehicle_key(tipo_veiculo)
    if key is None or key == 'NAO INFORMADO' or key == 'NAO IDENTIFICADO':
        return None

    return mp.VEICULO_GRUPO.get(key, 'Outros')


def parse_hora(value):

    # só a hora (0-23) de "HH:MM:SS" ou "H"/"HH"; minutos descartados
    value = clean_missing(value)
    match = re.match(r'^(\d{1,2})(?::\d{2}(?::\d{2})?)?$', value) if value else None
    if not match:
        return None
    hour = int(match.group(1))

    return hour if 0 <= hour <= 23 else None


def parse_abordagem(value):

    value = clean_missing(value)

    return None if value is None else value.upper() == 'C'


def parse_veiculo_estrangeiro(value):

    # S/N até 2021; de 2022 em diante vem o país da placa (BR, N e 99 = não estrangeiro/desconhecido)
    value = clean_missing(value)
    if value is None:
        return None

    return value.upper() not in ('N', 'BR', '99')


def parse_br(value):

    value = clean_missing(value)
    if value is None or not value.isdigit():
        return None
    number = int(value)

    return number if 1 <= number <= 500 else None


def parse_km(value):

    value = clean_missing(value)
    if value is None:
        return None
    try:
        number = float(value.replace(',', '.'))
    except ValueError:
        return None

    return number if 0 <= number <= 1500 else None


# faixa de 10 km (mesma regra dos acidentes): piso de km/10 vezes 10
def km_band(km):

    return None if km is None else int(km // 10) * 10


def canonical_column(header):

    # nome canônico do cabeçalho (tira o BOM do 2019); None = ignorada; KeyError = cabeçalho desconhecido
    return mp.FINES_COLUMN_MAP[header.lstrip('﻿').strip()]


# ---- expressões Spark equivalentes (pyspark só é importado aqui dentro) ----

def km_band_expr(column='km'):

    from pyspark.sql import functions as F

    return (F.floor(F.col(column) / 10) * 10).cast('int')


def infracao_grupo_expr(column='enquadramento'):

    from pyspark.sql import functions as F

    article = F.upper(F.regexp_extract(F.col(column), ENQ_REGEX, 1))
    inciso = F.upper(F.regexp_extract(F.col(column), ENQ_REGEX, 2))
    full = F.concat_ws(' ', article, inciso)
    by_full = F.create_map(*[x for k, v in mp.INFRACAO_GRUPO.items() for x in (F.lit(k), F.lit(v))])

    return F.coalesce(by_full[full], by_full[article], F.lit('Demais'))
