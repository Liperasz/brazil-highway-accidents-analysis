from datetime import date

import pytest

pytest.importorskip('pyspark')

import mappings as mp
from cleaning_spark import (
    build_municipality_lookup,
    clean_numbers,
    harmonize_categories,
    match_municipalities,
    nullify_missing,
    parse_dates,
    select_people
)


def make_df(spark, data):

    columns = list(data)

    return spark.createDataFrame(list(zip(*data.values())), schema=columns)


def column(df, name):

    return [row[name] for row in df.collect()]


def test_parse_date_three_formats_spark(spark):

    df = make_df(spark, {'data': ['2024-05-01', '01/05/2015', '01/01/16'], 'horario': ['10:00:00', '25:99:00', 'x']})
    result = parse_dates(df, [])

    # 01/01/16 tem que virar 2016, e não o ano 16
    assert column(result, 'data') == [date(2024, 5, 1), date(2015, 5, 1), date(2016, 1, 1)]
    assert column(result, 'dia_semana') == ['quarta-feira', 'sexta-feira', 'sexta-feira']
    assert column(result, 'horario') == ['10:00:00', None, None]


def test_nullify_missing_tokens_spark(spark):

    df = make_df(spark, {
        'uf': ['PR', '(null)', ' SC '],
        'idade': ['30', '-1', 'NA'],
        'sexo': ['M', 'I', 'Não Informado']
    })
    log = []
    result = nullify_missing(df, log)

    assert column(result, 'uf') == ['PR', None, 'SC']
    assert column(result, 'idade') == ['30', None, None]
    assert column(result, 'sexo') == ['M', None, None]
    assert log[0]['linhas_afetadas'] == 2


def test_clean_numbers_spark(spark):

    df = make_df(spark, {
        'ano': [2016, 2016, 2016],
        'idade': ['30', '913', '2016'],
        'ano_fabricacao_veiculo': ['2010', '0', '2030'],
        'km': ['10,5', '-3', '9967.1'],
        'br': ['277', '376', '116']
    })
    result = clean_numbers(df, [])

    assert column(result, 'idade') == [30, None, None]
    assert column(result, 'ano_fabricacao_veiculo') == [2010, None, None]
    assert column(result, 'km') == [10.5, None, None]


def test_harmonize_categories_spark(spark):

    df = make_df(spark, {
        'estado_fisico': ['Morto', 'Óbito'],
        'sexo': ['M', 'Feminino'],
        'uso_solo': ['Sim', 'Rural'],
        'condicao_meteorologica': ['Ceu Claro', 'Céu Claro'],
        'fase_dia': ['Plena noite', 'Plena Noite'],
        'tipo_envolvido': ['Condutor', 'Ciclista'],
        'tipo_veiculo': ['Motocicletas', 'Não identificado'],
        'tipo_acidente': ['Saída de Pista', 'Colisão lateral mesmo sentido'],
        'causa_acidente': ['Falta de atenção', 'Falta de Atenção à Condução']
    })
    result = harmonize_categories(df, [])

    assert column(result, 'estado_fisico') == ['Óbito', 'Óbito']
    assert column(result, 'sexo') == ['Masculino', 'Feminino']
    assert column(result, 'uso_solo') == ['Urbano', 'Rural']
    assert column(result, 'condicao_meteorologica') == ['Céu Claro', 'Céu Claro']
    assert column(result, 'tipo_veiculo') == ['Motocicleta', None]
    assert column(result, 'tipo_acidente') == ['Saída de leito carroçável', 'Colisão lateral mesmo sentido']
    assert column(result, 'tipo_acidente_grupo') == ['Saída de leito carroçável', 'Colisão lateral']
    assert column(result, 'causa_grupo') == ['Falta de atenção e reação', 'Falta de atenção e reação']


def test_municipality_lookup_spark(spark):

    df_municipalities = make_df(spark, {
        'codigo_ibge': ['3515004', '3303807'],
        'municipio': ['Embu das Artes', 'Paraty'],
        'uf': ['SP', 'RJ']
    })

    # só as correções desses dois municípios, pra não precisar do ibge inteiro
    original = mp.MUNICIPALITY_FIXES
    mp.MUNICIPALITY_FIXES = {('SP', 'EMBU'): 'Embu das Artes', ('RJ', 'PARATI'): 'Paraty'}
    try:
        df_lookup = build_municipality_lookup(df_municipalities)
    finally:
        mp.MUNICIPALITY_FIXES = original

    embu = df_lookup.filter("uf = 'SP' AND chave = 'EMBU'").collect()
    assert [row['codigo_ibge'] for row in embu] == ['3515004']
    assert [row['corrigido'] for row in embu] == [True]

    # o join traz o código pelo nome corrigido e conta as correções no log
    df = make_df(spark, {'uf': ['SP', 'RJ', 'SP'], 'municipio': ['Embu', 'Paraty', 'Nada']})
    log = []
    result = match_municipalities(df, df_lookup, log).orderBy('municipio')

    assert column(result, 'codigo_ibge') == ['3515004', None, '3303807']
    assert log[0]['linhas_afetadas'] == 1
    assert log[1]['linhas_afetadas'] == 1


def test_select_people_dedup_keeps_first_spark(spark):

    df = make_df(spark, {
        'id': ['1', '1', '2'],
        'pesid': ['5', '5', '6'],
        'uf': ['PR', 'SC', 'PR'],
        'municipio': ['A', 'B', 'C']
    })
    log = []
    result = select_people(df, 'by_person', log)

    assert sorted(column(result, 'municipio')) == ['A', 'C']
    assert [e for e in log if e['etapa'] == 'pessoa_repetida'][0]['linhas_afetadas'] == 1
