# roda supabase/consultas.sql no PostgreSQL: grava warehouse/results_pg/<nome>.csv, EXPLAIN (ANALYZE, BUFFERS) de q02/q06/q08
# em supabase/explain/<nome>.txt e imprime os tempos
# uso: python supabase/run_queries_pg.py [--only q01_mortos_por_ano ...]
import argparse
import csv
import sys
import time
from decimal import Decimal
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
for folder in ('src', 'supabase'):
    sys.path.insert(0, str(ROOT_DIR / folder))

from load_postgres import connect
from queries_io import load_queries

QUERIES_PATH = ROOT_DIR / 'supabase' / 'consultas.sql'
RESULTS_DIR = ROOT_DIR / 'warehouse' / 'results_pg'
EXPLAIN_DIR = ROOT_DIR / 'supabase' / 'explain'
EXPLAIN = ('q02_taxa_mortos_uf_2025', 'q06_top10_trechos_pr_mortos', 'q08_fiscalizacao_quartis_trecho')


# mesmo formato do Spark: reais com 4 casas, inteiros (inclusive numeric de escala 0) sem casas
def format_value(value):

    if isinstance(value, Decimal) and value == value.to_integral_value() and value.as_tuple().exponent >= 0:
        return int(value)
    if isinstance(value, (float, Decimal)):
        return f'{round(float(value), 4):.4f}'

    return '' if value is None else value


def main():

    parser = argparse.ArgumentParser(description='Executa as consultas analíticas no PostgreSQL.')
    parser.add_argument('--only', nargs='+')
    args = parser.parse_args()

    queries = load_queries(QUERIES_PATH)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPLAIN_DIR.mkdir(parents=True, exist_ok=True)
    conn = connect(user_key='PG_READER_USER', password_key='PG_READER_PASSWORD', autocommit=True)

    print(f'{"consulta":42s} {"linhas":>7s} {"segundos":>9s}', flush=True)
    for name in args.only or list(queries):
        start = time.time()
        cur = conn.execute(queries[name])
        rows = cur.fetchall()
        seconds = time.time() - start
        header = [column.name for column in cur.description]
        with open(RESULTS_DIR / f'{name}.csv', 'w', newline='', encoding='utf-8') as file:
            writer = csv.writer(file)
            writer.writerow(header)
            writer.writerows([[format_value(v) for v in row] for row in rows])
        print(f'{name:42s} {len(rows):7d} {seconds:9.1f}', flush=True)
        if name in EXPLAIN:
            plan = conn.execute('EXPLAIN (ANALYZE, BUFFERS) ' + queries[name]).fetchall()
            (EXPLAIN_DIR / f'{name[:3]}.txt').write_text('\n'.join(row[0] for row in plan) + '\n', encoding='utf-8')
    conn.close()


if __name__ == '__main__':
    main()
