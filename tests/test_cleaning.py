from datetime import date

import polars as pl

import mappings as mp
from cleaning import (
    build_municipality_lookup,
    clean_numbers,
    harmonize_categories,
    normalize_name,
    nullify_missing,
    parse_date
)


def test_parse_date_three_formats():

    df = pl.DataFrame({'data': ['2024-05-01', '01/05/2015', '01/01/16']})
    result = df.select(parse_date())['data'].to_list()

    # 01/01/16 tem que virar 2016, e não o ano 16
    assert result == [date(2024, 5, 1), date(2015, 5, 1), date(2016, 1, 1)]


def test_nullify_missing_tokens():

    df = pl.DataFrame({
        'uf': ['PR', '(null)', ' SC '],
        'idade': ['30', '-1', 'NA'],
        'sexo': ['M', 'I', 'Não Informado']
    })
    log = []
    result = nullify_missing(df, log)

    assert result['uf'].to_list() == ['PR', None, 'SC']
    assert result['idade'].to_list() == ['30', None, None]
    assert result['sexo'].to_list() == ['M', None, None]
    assert log[0]['linhas_afetadas'] == 2


def test_invalid_age_becomes_null():

    df = pl.DataFrame({
        'idade': ['30', '913', '2016'],
        'ano_fabricacao_veiculo': ['2010', '0', '2030'],
        'km': ['10,5', '-3', '9967.1'],
        'br': ['277', '376', '116']
    })
    log = []
    result = clean_numbers(df, 2016, log)

    assert result['idade'].to_list() == [30, None, None]
    assert result['ano_fabricacao_veiculo'].to_list() == [2010, None, None]
    assert result['km'].to_list() == [10.5, None, None]


def test_harmonize_old_vocabulary():

    df = pl.DataFrame({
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

    assert result['estado_fisico'].to_list() == ['Óbito', 'Óbito']
    assert result['sexo'].to_list() == ['Masculino', 'Feminino']
    assert result['uso_solo'].to_list() == ['Urbano', 'Rural']
    assert result['condicao_meteorologica'].to_list() == ['Céu Claro', 'Céu Claro']
    assert result['tipo_veiculo'].to_list() == ['Motocicleta', None]
    assert result['tipo_acidente'].to_list() == ['Saída de leito carroçável', 'Colisão lateral mesmo sentido']
    assert result['tipo_acidente_grupo'].to_list() == ['Saída de leito carroçável', 'Colisão lateral']
    assert result['causa_grupo'].to_list() == ['Falta de atenção e reação', 'Falta de atenção e reação']


def test_cause_groups_have_no_duplicates():

    causes = [cause for group in mp.CAUSA_GRUPO.values() for cause in group]

    assert len(causes) == len(set(causes))


def test_normalize_name():

    assert normalize_name("São Miguel D'Oeste") == 'SAO MIGUEL DOESTE'
    assert normalize_name('Goio-Erê') == 'GOIO ERE'


def test_municipality_lookup_uses_fixes():

    df_municipalities = pl.DataFrame({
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

    embu = df_lookup.filter((pl.col('uf') == 'SP') & (pl.col('chave') == 'EMBU'))
    assert embu['codigo_ibge'].to_list() == ['3515004']
    assert embu['corrigido'].to_list() == [True]


# o log do Spark é escrito por dois jobs; cada um preserva as linhas do outro
def test_merge_cleaning_log_preserves_other_job(tmp_path):

    import pandas as pd

    from build_silver import merge_cleaning_log

    path = tmp_path / 'log.csv'
    base = {'linhas_antes': 1, 'linhas_depois': 1, 'linhas_afetadas': 0}
    acc = pd.DataFrame([{'etapa': 'uf_nula', **base}])
    fin = pd.DataFrame([{'etapa': 'multa_x', **base}])

    merge_cleaning_log(acc, path, fines=False)
    merge_cleaning_log(fin, path, fines=True)
    assert list(pd.read_csv(path)['etapa']) == ['uf_nula', 'multa_x']

    # reexecutar acidentes não apaga as multas
    merge_cleaning_log(pd.DataFrame([{'etapa': 'granularidade', **base}]), path, fines=False)
    assert sorted(pd.read_csv(path)['etapa']) == ['granularidade', 'multa_x']

    # reexecutar multas não apaga os acidentes
    merge_cleaning_log(pd.DataFrame([{'etapa': 'multa_y', **base}]), path, fines=True)
    assert sorted(pd.read_csv(path)['etapa']) == ['granularidade', 'multa_y']
