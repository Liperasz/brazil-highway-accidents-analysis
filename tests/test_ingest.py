import sys
from pathlib import Path

# o script de ingestão fica em hdfs/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'hdfs'))

from ingest_bronze import build_ingest_plan


def make_manifest():

    return {
        'fines': {
            '2025': {'rows': 10, 'files': [{'name': 'x.csv'}, {'name': 'y.csv'}]},
            '2026': {'files': [{'name': 'incompleto.csv'}]}
        },
        'by_person': {
            '2010': {'rows': 5, 'csv_path': '/qualquer/lugar/acidentes2010.csv'}
        }
    }


def test_ingest_plan_skips_existing_same_size():

    sizes = {('fines', '2025', 'x.csv'): 100, ('fines', '2025', 'y.csv'): 200, ('by_person', '2010', 'acidentes2010.csv'): 50}
    listing = {
        '/datalake/bronze/prf/fines/ano=2025/x.csv': 100,
        '/datalake/bronze/prf/fines/ano=2025/y.csv': 999
    }

    plan = build_ingest_plan(make_manifest(), listing, sizes)
    paths = {item['hdfs_path'] for item in plan}

    assert '/datalake/bronze/prf/fines/ano=2025/x.csv' not in paths
    assert '/datalake/bronze/prf/fines/ano=2025/y.csv' in paths
    assert '/datalake/bronze/prf/accidents_by_person/ano=2010/acidentes2010.csv' in paths
    # ano sem contagem de linhas (ainda baixando) fica de fora
    assert not any('incompleto' in path for path in paths)


def test_ingest_plan_hdfs_path():

    plan = build_ingest_plan(make_manifest(), {}, {}, datasets=['fines'], years=[2025])

    assert plan[0]['hdfs_path'] == '/datalake/bronze/prf/fines/ano=2025/x.csv'
    assert [item['arquivo'] for item in plan] == ['x.csv', 'y.csv']
