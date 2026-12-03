import json

import pytest

import mappings as mp
from config import PRF_DIR
from fines_rules import (
    canonical_column,
    clean_missing,
    infracao_grupo,
    km_band,
    parse_abordagem,
    parse_br,
    parse_hora,
    parse_km,
    parse_veiculo_estrangeiro,
    veiculo_grupo
)

MANIFEST = PRF_DIR / '_manifest.json'


@pytest.mark.skipif(not MANIFEST.exists(), reason='manifesto de coleta não disponível')
def test_fines_column_map_covers_all_years():

    headers = set()
    for year in json.loads(MANIFEST.read_text())['fines'].values():
        for file in year['files']:
            headers.update(file['columns'])

    assert headers
    # cada cabeçalho (inclusive o de 2019 com BOM) mapeia para um nome canônico ou para a lista de ignoradas
    unknown = [h for h in headers if h.lstrip('﻿').strip() not in mp.FINES_COLUMN_MAP]
    assert unknown == []
    assert canonical_column('﻿Número do Auto') == 'numero_auto'
    assert canonical_column('dat_infracao') == canonical_column('Data da Infração (DD/MM/AAAA)') == 'data'
    assert canonical_column('Qtd Infrações') is None


def test_infracao_grupo_examples():

    cases = {
        '218 I': 'Velocidade', 'art. 218, II': 'Velocidade', '218 III': 'Velocidade',
        '165': 'Alcoolemia', 'art, 165': 'Alcoolemia', 'art. 165-A': 'Alcoolemia', '165-A': 'Alcoolemia',
        '165 B': 'Demais', 'art. 165-B, caput': 'Demais',
        '203 V': 'Ultrapassagem', 'art. 202, I': 'Ultrapassagem', 'art. 191': 'Ultrapassagem', '199': 'Ultrapassagem', 'art. 211': 'Ultrapassagem',
        '244 I': 'Capacete', 'art. 244, II': 'Capacete', 'art. 244, X': 'Capacete', '244 XI': 'Capacete',
        'art. 244, VII': 'Demais', '244 III': 'Demais',
        '167': 'Cinto', 'art. 167': 'Cinto',
        '230 * V': 'Demais', 'art. 230, XIV': 'Demais', '250 I b': 'Demais',
        'NA': 'Demais', None: 'Demais', '': 'Demais'
    }
    for value, expected in cases.items():
        assert infracao_grupo(value) == expected, value


def test_veiculo_grupo_both_sources():

    # multas (2022+, caixa alta sem acento) e acidentes (vocabulário BAT)
    assert veiculo_grupo('AUTOMOVEL') == veiculo_grupo('Automóvel') == 'Automóvel'
    assert veiculo_grupo('MOTOCICLETA') == veiculo_grupo('Motocicleta') == 'Motocicleta'
    assert veiculo_grupo('MOTONETA') == veiculo_grupo('Motoneta') == 'Motocicleta'
    assert veiculo_grupo('CAMINHAO TRATOR') == veiculo_grupo('Caminhão-trator') == 'Caminhão'
    assert veiculo_grupo('MICROONIBUS') == veiculo_grupo('Micro-ônibus') == 'Ônibus'
    assert veiculo_grupo('CAMIONETA') == veiculo_grupo('Caminhonete') == 'Utilitário'
    assert veiculo_grupo('SEMI-REBOQUE') == veiculo_grupo('Semireboque') == 'Caminhão'
    assert veiculo_grupo('BICICLETA') == 'Bicicleta'
    assert veiculo_grupo('TRICICLO') == 'Outros'
    assert veiculo_grupo('NAO INFORMADO') is None and veiculo_grupo('Não informado') is None and veiculo_grupo('NA') is None


def test_especie_never_maps_to_vehicle_group():

    # especie é a categoria do CTB, não o tipo do veículo: nunca vira Automóvel/Motocicleta/etc.
    for especie in ['PASSAGEIRO', 'CARGA', 'MISTO', 'TRAÇÃO', 'TRACAO', 'ESPECIAL', 'COLEÇÃO', 'COLECAO', 'COMPETIÇÃO', 'CORRIDA']:
        assert veiculo_grupo(especie) in (None, 'Outros')
        assert veiculo_grupo(especie) != 'Automóvel'
    assert not {'PASSAGEIRO', 'CARGA', 'MISTO', 'TRACAO', 'ESPECIAL'} & set(mp.VEICULO_GRUPO)


def test_km_band():

    assert km_band(0) == 0
    assert km_band(9.9) == 0
    assert km_band(10) == 10
    assert km_band(187) == 180
    assert km_band(None) is None


def test_hora_abordagem_estrangeiro_br_km():

    assert parse_hora('18:30:00') == 18 and parse_hora('9') == 9 and parse_hora('00:00:00') == 0
    assert parse_hora('NA') is None and parse_hora('24') is None and parse_hora(None) is None
    assert parse_abordagem('C') is True and parse_abordagem('S') is False and parse_abordagem('N/I') is None
    assert parse_veiculo_estrangeiro('S') is True and parse_veiculo_estrangeiro('PY') is True
    assert parse_veiculo_estrangeiro('N') is False and parse_veiculo_estrangeiro('BR') is False and parse_veiculo_estrangeiro('99') is False
    assert parse_br('116') == 116 and parse_br('610') is None and parse_br('0') is None and parse_br('NA') is None
    assert parse_km('187') == 187 and parse_km('1600') is None and parse_km('-1') is None and parse_km('12,5') == 12.5
    assert clean_missing(' N/I ') is None and clean_missing(' PR ') == 'PR'


def test_new_municipality_fixes_exist_in_ibge():

    import polars as pl
    from cleaning import build_municipality_lookup
    from config import IBGE_DIR

    path = IBGE_DIR / 'municipalities.parquet'
    if not path.exists():
        pytest.skip('municípios do IBGE não disponíveis')
    lookup = build_municipality_lookup(pl.read_parquet(path))

    # build_municipality_lookup levanta erro se algum nome oficial não existir
    assert lookup.filter((pl.col('uf') == 'RJ') & (pl.col('chave') == 'CAMPOS DOS GOITACAZES')).height == 1


def test_multa_steps_exist():

    from cleaning import STEPS

    assert [k for k in STEPS if k.startswith('multa_')]
    assert all(len(v) == 3 for v in STEPS.values())
