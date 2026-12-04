import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'supabase'))

import load_postgres as lp


def test_load_state_skips_done_partitions():

    assert lp.pending_partitions(['ano=2007', 'ano=2008', 'ano=2009'], {'ano=2008'}) == ['ano=2007', 'ano=2009']
    assert lp.pending_partitions(['tudo'], {'tudo'}) == []
    assert lp.pending_partitions([], {'x'}) == []


@pytest.fixture
def conn():

    try:
        connection = lp.connect(autocommit=True, connect_timeout=3)
    except Exception:
        pytest.skip('PostgreSQL indisponível')
    connection.execute('DROP SCHEMA IF EXISTS dw_teste CASCADE')
    connection.execute('CREATE SCHEMA dw_teste')
    connection.execute('CREATE TABLE dw_teste._carga (tabela text, particao text, linhas bigint, segundos numeric, '
                       'concluido_em timestamptz DEFAULT now(), PRIMARY KEY (tabela, particao))')
    connection.execute('CREATE TABLE dw_teste.dim_veiculo (sk_veiculo integer, veiculo_grupo text)')
    yield connection
    connection.execute('DROP SCHEMA dw_teste CASCADE')
    connection.close()


@pytest.mark.db
def test_copy_rows_roundtrip(conn, tmp_path):

    table = pa.table({'sk_veiculo': pa.array([1, 2, 3], pa.int32()), 'veiculo_grupo': ['Automóvel', None, '']})
    pq.write_table(table, tmp_path / 'part.parquet')
    state = lp.LoadState(conn, schema='dw_teste')

    assert lp.load_table(conn, 'dim_veiculo', tmp_path, state, schema='dw_teste') == 3
    assert lp.load_table(conn, 'dim_veiculo', tmp_path, state, schema='dw_teste') == 0
    assert conn.execute('SELECT count(*) FROM dw_teste.dim_veiculo').fetchone()[0] == 3
    # NULL e string vazia continuam distintos
    assert conn.execute('SELECT count(*) FILTER (WHERE veiculo_grupo IS NULL), count(*) FILTER (WHERE veiculo_grupo = \'\') '
                        'FROM dw_teste.dim_veiculo').fetchone() == (1, 1)
