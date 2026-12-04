import datetime

import pytest

from queries_io import load_queries

# sem pyspark (host) os testes Spark são pulados pela fixture spark; os testes de queries_io rodam em qualquer ambiente
try:
    from gold import (
        build_agg_uf_mes,
        build_dimensions,
        build_fact_acidente_pessoa,
        build_fact_infracao,
        UF_IBGE
    )
except ImportError:
    pass

D = datetime.date

PEOPLE_SCHEMA = (
    'id long, pesid long, data date, hora int, uf string, br int, km float, codigo_ibge string, municipio string, '
    'causa_acidente string, causa_grupo string, tipo_acidente string, tipo_acidente_grupo string, tipo_veiculo string, '
    'tipo_envolvido string, faixa_etaria string, sexo string, idade int, morto boolean, ferido_grave boolean, '
    'ferido_leve boolean, ileso boolean, ano int'
)
FINES_SCHEMA = (
    'data date, hora int, uf string, br int, km float, km_inicio int, codigo_ibge string, municipio string, '
    'enquadramento string, descricao string, infracao_grupo string, veiculo_grupo string, abordagem boolean, '
    'veiculo_estrangeiro boolean, medicao_considerada double, excesso_verificado double, ano int'
)
POP_SCHEMA = 'nivel string, codigo_ibge string, nome string, uf string, populacao long, ano int'


def people(spark, rows=None):

    rows = rows or [
        (1, 10, D(2020, 1, 5), 8, 'PR', 277, 123.4, '4106902', 'Curitiba', 'Falta de atenção', 'Humano', 'Colisão traseira', 'Colisão',
         'Automóvel', 'Condutor', '25-34', 'Masculino', 30, True, False, False, False, 2020),
        (2, 11, D(2020, 1, 6), 9, 'PR', None, None, None, None, None, None, None, None, None, None, None, None, None, False, False, False, True, 2020)
    ]

    return spark.createDataFrame(rows, PEOPLE_SCHEMA)


def fines(spark, rows=None):

    rows = rows or [
        (D(2020, 1, 5), 8, 'PR', 277, 123.4, 120, '4106902', 'Curitiba', '218-I', 'Velocidade', 'Velocidade', 'Automóvel', True, False, 60.0, 5.0, 2020),
        (D(2020, 1, 7), 9, 'PR', None, None, None, None, None, '500', 'Outra', 'Outros', None, False, False, None, None, 2020)
    ]

    return spark.createDataFrame(rows, FINES_SCHEMA)


def population(spark):

    return spark.createDataFrame([
        ('uf', '41', 'Paraná', 'PR', 1000000, 2020), ('municipio', '4106902', 'Curitiba', 'PR', 500000, 2020)
    ], POP_SCHEMA)


def test_null_location_goes_to_unknown_member(spark):

    df_fines = fines(spark)
    dims = build_dimensions(people(spark), df_fines, population(spark))
    fact = build_fact_infracao(df_fines, dims).collect()

    assert len(fact) == 2
    by_hour = {row['hora']: row for row in fact}
    assert by_hour[9]['sk_trecho'] == -1
    assert by_hour[9]['sk_local'] == -UF_IBGE['PR'] == -41
    assert by_hour[9]['sk_veiculo'] == -1
    assert by_hour[8]['sk_trecho'] > 0 and by_hour[8]['sk_local'] > 0
    assert by_hour[8]['sk_tempo'] == 20200105
    local = {row['sk_local']: row for row in dims['dim_local'].collect()}
    assert local[-41]['municipio'] == 'Município não informado' and local[-41]['uf'] == 'PR'


def test_surrogate_keys_stable(spark):

    first = build_dimensions(people(spark), fines(spark), population(spark))
    second = build_dimensions(people(spark).orderBy('id', ascending=False), fines(spark).orderBy('hora', ascending=False), population(spark))

    for name in ['dim_local', 'dim_trecho', 'dim_causa', 'dim_perfil', 'dim_veiculo', 'dim_infracao']:
        assert sorted(map(tuple, first[name].collect())) == sorted(map(tuple, second[name].collect())), name


def test_agg_uf_mes_rates(spark):

    rows = [(i, i, D(2020, 1, 5), 8, 'PR', 277, 1.0, None, None, None, None, None, None, None, None, None, None, None,
             i < 10, False, False, False, 2020) for i in range(12)]
    df_people = people(spark, rows)
    df_accidents = df_people.selectExpr(
        'id', 'uf', 'ano', 'month(data) as mes', 'cast(1 as int) as pessoas', 'cast(case when morto then 1 else 0 end as int) as mortos',
        'cast(0 as int) as feridos_graves', 'cast(0 as int) as feridos_leves'
    )
    agg = build_agg_uf_mes(df_accidents, fines(spark), population(spark)).collect()

    row = [r for r in agg if r['mes'] == 1][0]
    assert row['mortos'] == 10 and row['populacao'] == 1000000
    assert row['taxa_mortos_100k'] == pytest.approx(1.0)
    assert row['infracoes'] == 2 and row['taxa_infracoes_100k'] == pytest.approx(0.2)
    assert row['regiao'] == 'Sul'


def test_fact_counts_preserved(spark):

    df_people, df_fines = people(spark), fines(spark)
    dims = build_dimensions(df_people, df_fines, population(spark))

    assert build_fact_acidente_pessoa(df_people, dims).count() == df_people.count()
    assert build_fact_infracao(df_fines, dims).count() == df_fines.count()
    fact = build_fact_acidente_pessoa(df_people, dims)
    assert fact.where('sk_causa is null or sk_perfil is null or sk_trecho is null or sk_veiculo is null').count() == 0
    assert fact.agg({'morto': 'sum'}).collect()[0][0] == 1


def test_load_queries_parses_names(tmp_path):

    path = tmp_path / 'q.sql'
    path.write_text('-- cabeçalho solto\n-- name: q01_um\nselect 1 as a\nfrom t;\n\n-- name: q02_dois\n-- comentário\nselect 2;\n')
    queries = load_queries(path)

    assert list(queries) == ['q01_um', 'q02_dois']
    assert queries['q01_um'] == 'select 1 as a\nfrom t'
    assert queries['q02_dois'].endswith('select 2')
