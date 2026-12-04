import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'mongodb'))

pytest.importorskip('pymongo')
pytest.importorskip('pyarrow')
import load_mongo as lm  # noqa: E402

DIMS = {
    'tempo': {20240105: {'data': datetime(2024, 1, 5), 'ano': 2024, 'mes': 1, 'dia_semana': 'sexta-feira', 'fim_de_semana': False}},
    'local': {7: {'codigo_ibge': '4106902', 'municipio': 'Curitiba', 'uf': 'PR', 'regiao': 'Sul'}},
    'trecho': {3: {'br': 277, 'km_inicio': 120}},
    'veiculo': {2: {'grupo': 'Motocicleta'}},
    'causa': {5: {'causa': 'Velocidade', 'grupo': 'Condutor', 'tipo': 'Colisão frontal', 'tipo_grupo': 'Colisão'}},
    'perfil': {9: {'tipo': 'Condutor', 'faixa_etaria': '25-34', 'sexo': 'Masculino'}},
    'infracao': {4: {'sk': 4, 'enquadramento': '218 I', 'grupo': 'Velocidade'}},
}

LINHA_ACIDENTE = {'id_acidente': 123, 'pesid': None, 'sk_tempo': 20240105, 'sk_local': 7, 'sk_trecho': 3, 'sk_veiculo': 2,
                  'sk_causa': 5, 'sk_perfil': 9, 'hora': 14, 'morto': 1, 'ferido_grave': 0, 'ferido_leve': 0, 'ileso': 0,
                  'idade': None, 'ano': 2024, 'parte': 2, 'n': 10}


def test_fact_to_document_embeds_dims():
    doc = lm.fact_to_document(dict(LINHA_ACIDENTE), 'fato_acidente_pessoa', DIMS)
    assert doc == {
        '_id': '2024-2-10', 'id_acidente': 123, 'hora': 14,
        'tempo': {'data': datetime(2024, 1, 5), 'ano': 2024, 'mes': 1, 'dia_semana': 'sexta-feira', 'fim_de_semana': False},
        'local': {'codigo_ibge': '4106902', 'municipio': 'Curitiba', 'uf': 'PR', 'regiao': 'Sul'},
        'trecho': {'br': 277, 'km_inicio': 120}, 'veiculo': {'grupo': 'Motocicleta'},
        'causa': {'causa': 'Velocidade', 'grupo': 'Condutor', 'tipo': 'Colisão frontal', 'tipo_grupo': 'Colisão'},
        'perfil': {'tipo': 'Condutor', 'faixa_etaria': '25-34', 'sexo': 'Masculino'},
        'medidas': {'morto': 1, 'ferido_grave': 0, 'ferido_leve': 0, 'ileso': 0},
    }


def test_unknown_members_omitted_but_year_kept():
    linha = dict(LINHA_ACIDENTE, sk_tempo=-1, sk_trecho=-1, sk_veiculo=-1, hora=None)
    doc = lm.fact_to_document(linha, 'fato_acidente_pessoa', DIMS)
    assert doc['tempo'] == {'ano': 2024}
    assert 'trecho' not in doc and 'veiculo' not in doc and 'hora' not in doc


def test_fine_document():
    linha = {'sk_tempo': 20240105, 'sk_local': 7, 'sk_trecho': -1, 'sk_veiculo': -1, 'sk_infracao': 4, 'hora': 9, 'abordagem': True,
             'veiculo_estrangeiro': False, 'qtd': 1, 'excesso_verificado': 12.5, 'medicao_considerada': None, 'ano': 2024, 'parte': 0, 'n': 0}
    doc = lm.fact_to_document(linha, 'fato_infracao', DIMS)
    assert doc['infracao'] == {'sk': 4, 'enquadramento': '218 I', 'grupo': 'Velocidade'}
    assert doc['medidas'] == {'qtd': 1, 'excesso_verificado': 12.5}
    assert doc['abordagem'] is True and doc['veiculo_estrangeiro'] is False


def test_document_id_deterministic():
    a = lm.fact_to_document(dict(LINHA_ACIDENTE), 'fato_acidente_pessoa', DIMS)
    b = lm.fact_to_document(dict(LINHA_ACIDENTE), 'fato_acidente_pessoa', DIMS)
    c = lm.fact_to_document(dict(LINHA_ACIDENTE, n=11), 'fato_acidente_pessoa', DIMS)
    assert a['_id'] == b['_id'] and a['_id'] != c['_id']


@pytest.mark.db
def test_mongo_resume_no_duplicates(tmp_path):
    try:
        db = lm.conectar()
        db.command('ping')
        db['_carga'].count_documents({})
    except Exception as erro:
        pytest.skip(f'MongoDB indisponível: {erro}')
    import pyarrow as pa
    import pyarrow.parquet as pq

    pasta = tmp_path / 'fato_acidente_pessoa' / 'ano=1900'
    pasta.mkdir(parents=True)
    n = 25
    colunas = {k: [v] * n for k, v in LINHA_ACIDENTE.items() if k not in ('ano', 'parte', 'n')}
    pq.write_table(pa.table(colunas), pasta / 'part-00000-teste.parquet')
    arquivo = pasta / 'part-00000-teste.parquet'
    colecao = db['acidentes_pessoas']
    limpar = lambda: (colecao.delete_many({'_id': {'$regex': '^1900-'}}), db['_carga'].delete_many({'_id': {'$regex': '/ano=1900/'}}))
    limpar()
    try:
        assert lm.load_partition(db, 'fato_acidente_pessoa', arquivo, batch=10, dims=DIMS) == n
        assert colecao.count_documents({'_id': {'$regex': '^1900-'}}) == n
        # simula interrupção: apaga o estado e recarrega tudo; os _id repetidos são ignorados
        db['_carga'].delete_many({'_id': {'$regex': '/ano=1900/'}})
        assert lm.load_partition(db, 'fato_acidente_pessoa', arquivo, batch=10, dims=DIMS) == n
        assert colecao.count_documents({'_id': {'$regex': '^1900-'}}) == n
    finally:
        limpar()
