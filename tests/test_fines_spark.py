import pytest

pytest.importorskip('pyspark')

from fines_rules import infracao_grupo, km_band, veiculo_grupo
from silver_fines import (
    RAW_COLUMNS,
    SILVER_COLUMNS,
    clean_fines,
    infracao_grupo_expr,
    read_layout,
    veiculo_grupo_expr
)

# cabeçalhos reais de três grupos de layout (2019 com BOM, 2014 e 2025)
HEADER_2014 = 'dat_infracao,tip_abordagem,uf_infracao,num_br_infracao,num_km_infracao,nom_municipio,enquadramento,especie,ind_assinou_auto'
HEADER_2019 = '﻿Número do Auto;Data da Infração (DD/MM/AAAA);BR Infração;Km Infração;UF Infração;Município;Enquadramento da Infração;Código da Infração'
HEADER_2025 = 'Número do Auto;Data da Infração (DD/MM/AAAA);UF Infração;BR Infração;Km Infração;Município;Descrição Tipo Veículo;Enquadramento da Infração;Código da Infração;Hora Infração'


def lookup(spark):

    return spark.createDataFrame(
        [('PR', '4106902', 'Curitiba', 'CURITIBA', False)], 'uf string, codigo_ibge string, municipio_ibge string, chave string, corrigido boolean'
    )


def make_group(tmp_path, name, header, lines, sep, encoding):

    path = tmp_path / name
    path.write_bytes(('\n'.join([header] + lines) + '\n').encode(encoding))
    columns = header.split(sep)

    return {'ano': 2019, 'encoding': encoding, 'separator': sep, 'columns': columns, 'paths': [path.as_uri()]}


def rows(df):

    return [row.asDict() for row in df.collect()]


def test_layout_mapping_gives_canonical_columns(spark, tmp_path):

    g14 = make_group(tmp_path, 'a.csv', HEADER_2014, ['2010-05-01,S,PR,277,12,CURITIBA,218 I,PASSAGEIRO,1'], ',', 'utf-8')
    g19 = make_group(tmp_path, 'b.csv', HEADER_2019, ['abc;2019-03-02;116;10;PR;CURITIBA;165;51691'], ';', 'utf-8')
    g25 = make_group(tmp_path, 'c.csv', HEADER_2025, ['x1;2025-01-03;PR;376;100,5;São José dos Pinhais;MOTOCICLETA;art. 244, II;70301;14:30:00'], ';', 'latin-1')

    frames = [read_layout(spark, g) for g in (g14, g19, g25)]
    for df in frames:
        assert df.columns[:len(RAW_COLUMNS)] == RAW_COLUMNS

    r14, r19, r25 = (rows(f)[0] for f in frames)
    assert (r14['data'], r14['abordagem'], r14['br'], r14['especie'], r14['numero_auto']) == ('2010-05-01', 'S', '277', 'PASSAGEIRO', None)
    # BOM do 2019 não atrapalha o número do auto e a coluna sem equivalente fica nula
    assert (r19['numero_auto'], r19['codigo_infracao'], r19['hora'], r19['tipo_veiculo']) == ('abc', '51691', None, None)
    assert (r25['municipio'], r25['tipo_veiculo'], r25['hora'], r25['km']) == ('São José dos Pinhais', 'MOTOCICLETA', '14:30:00', '100,5')

    union = frames[0].unionByName(frames[1]).unionByName(frames[2])
    assert union.count() == 3


def test_malformed_quote_is_counted_and_row_kept(spark, tmp_path):

    lines = ['a1;2025-01-01;PR;376;1;CURITIBA;AUTOMOVEL;218;1;10', 'a2;2025-01-02;PR;376;"2;CURITIBA', 'a3;2025-01-03;PR;376;3;CURITIBA;AUTOMOVEL;218;1;10']
    group = make_group(tmp_path, 'd.csv', HEADER_2025, lines, ';', 'latin-1')
    df = read_layout(spark, group)

    assert df.count() == 3


def test_infracao_grupo_expr_matches_pure_function(spark):

    values = [
        '218 I', 'art. 218, II', '218 III', '165', 'art, 165', 'art. 165-A', '165-A', '165-a', '165 B', 'art. 165-B, caput',
        '203 V', 'art. 202, I', 'art. 191', '199', 'art. 211', '244 I', 'art. 244, II', 'art. 244, X', '244 XI',
        'art. 244, VII', '244 III', '167', 'art. 167', '230 * V', 'art. 230, XIV', '250 I b', 'ART. 218, I', 'Art 218 ii', 'NA', '', None
    ]
    df = spark.createDataFrame([(v,) for v in values], 'enquadramento string')
    got = [row[0] for row in df.select(infracao_grupo_expr('enquadramento')).collect()]

    # 'NA' e '' chegam aqui já como nulo na limpeza, mas o resultado é "Demais" nos dois casos
    assert got == [infracao_grupo(v) for v in values]


def test_veiculo_grupo_expr_matches_pure_function(spark):

    values = ['AUTOMOVEL', 'Automóvel', 'MOTOCICLETA', 'MOTONETA', 'CAMINHAO TRATOR', 'CAMINHÃO-TRATOR', 'SEMI-REBOQUE', 'ÔNIBUS',
              'CAMINHONETE', 'TRATOR DE RODAS', 'ALGO NOVO', 'NAO INFORMADO', 'NAO IDENTIFICADO', None]
    df = spark.createDataFrame([(v,) for v in values], 'tipo_veiculo string')
    got = [row[0] for row in df.select(veiculo_grupo_expr('tipo_veiculo')).collect()]

    assert got == [veiculo_grupo(v) for v in values]


def build_raw(spark, data):

    # linhas já no formato de saída de read_layout (texto + _row/_corrupta/ano/arquivo_origem)
    columns = RAW_COLUMNS
    schema = ', '.join(f'{c} string' for c in columns) + ', _corrupta boolean, _row bigint, ano int, arquivo_origem string'
    rows_ = []
    for i, item in enumerate(data):
        rows_.append(tuple(item.get(c) for c in columns) + (False, i, 2019, 'x.csv'))

    return spark.createDataFrame(rows_, schema)


def test_dedup_only_by_key_in_2019_plus_and_never_without_auto(spark):

    base = {'data': '2019-01-01', 'uf': 'PR', 'br': '376', 'km': '10', 'municipio': 'CURITIBA', 'enquadramento': '218 I', 'codigo_infracao': '74550'}
    data = [
        {**base, 'numero_auto': 'A1'},
        {**base, 'numero_auto': 'A1'},                                  # repetida: mesma chave
        {**base, 'numero_auto': 'A1', 'enquadramento': '165'},          # outro enquadramento: fica
        {**base, 'numero_auto': 'A1', 'codigo_infracao': '1'},          # outro código: fica
        {**base},                                                       # sem número do auto: fica
        {**base},                                                       # idêntica e sem número do auto: também fica
    ]
    df = clean_fines(build_raw(spark, data), lookup(spark), dedup=True)
    kept = df.where(~df._repetida)

    assert kept.count() == 5
    assert df.where(df._repetida).count() == 1
    # sem dedup (2007-2018) nada é marcado
    assert clean_fines(build_raw(spark, data), lookup(spark), dedup=False).where('_repetida').count() == 0


def test_rows_with_null_br_km_municipio_are_kept(spark):

    data = [
        {'data': '2019-01-01', 'uf': 'PR', 'br': '600', 'km': '2000', 'municipio': 'CURITIBA', 'numero_auto': 'A1'},
        {'data': '2019-01-01', 'uf': 'PR', 'br': 'NA', 'km': 'N/I', 'municipio': None, 'numero_auto': 'A2'},
        {'data': '2019-01-01', 'uf': 'PR', 'br': '116', 'km': '0', 'municipio': 'CIDADE QUE NAO EXISTE', 'numero_auto': 'A3'},
        {'data': '2019-01-01', 'uf': 'PR', 'br': '116', 'km': '12,5', 'municipio': 'Curitiba', 'numero_auto': 'A4', 'hora': '7:30:00', 'abordagem': 'C',
         'veiculo_estrangeiro': 'PY', 'tipo_veiculo': 'MOTOCICLETA', 'enquadramento': 'art. 244, II'},
    ]
    df = clean_fines(build_raw(spark, data), lookup(spark), dedup=True)
    result = {r['numero_auto']: r for r in rows(df)}

    assert df.columns[:len(SILVER_COLUMNS)] == SILVER_COLUMNS
    assert len(result) == 4
    # BR 600 e km 2000 viram nulo; o município continua
    assert (result['A1']['br'], result['A1']['km'], result['A1']['km_inicio'], result['A1']['codigo_ibge']) == (None, None, None, '4106902')
    assert result['A1']['_br_invalido'] and result['A1']['_km_invalido']
    assert (result['A2']['br'], result['A2']['km'], result['A2']['municipio'], result['A2']['codigo_ibge']) == (None, None, None, None)
    # km 0 é válido; município sem par fica sem código mas a linha fica
    assert (result['A3']['br'], result['A3']['km'], result['A3']['km_inicio'], result['A3']['codigo_ibge']) == (116, 0.0, 0, None)
    a4 = result['A4']
    assert (a4['km'], a4['km_inicio'], a4['hora'], a4['abordagem'], a4['veiculo_estrangeiro']) == (12.5, km_band(12.5), 7, True, True)
    assert (a4['veiculo_grupo'], a4['infracao_grupo'], a4['regiao'], a4['mes'], a4['codigo_ibge']) == ('Motocicleta', 'Capacete', 'Sul', 1, '4106902')
