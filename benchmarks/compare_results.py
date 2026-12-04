# confere se as 10 consultas devolvem o mesmo resultado no Spark SQL (warehouse/results/*.csv), no PostgreSQL (SQL de supabase/consultas.sql,
# executado agora) e no MongoDB (pipeline de mongodb/pipelines.py, executado agora); exit code 1 se alguma divergir
# uso: python benchmarks/compare_results.py   (precisa do perfil serving no ar e do .env)
import sys
from pathlib import Path

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
for folder in ('src', 'supabase', 'mongodb'):
    sys.path.insert(0, str(ROOT_DIR / folder))

from queries_io import load_queries

SPARK_DIR = ROOT_DIR / 'warehouse' / 'results'


# ordem das colunas do Spark, números como float com 4 casas, nulos padronizados e linhas ordenadas por todas as colunas
def normalize(df, columns):

    df = df[columns].copy()
    for column in columns:
        numeric = pd.to_numeric(df[column], errors='coerce')
        if numeric.notna().sum() == df[column].notna().sum():
            df[column] = numeric.astype(float).round(4)
        else:
            df[column] = df[column].astype(str)
    df = df.fillna(-999999.0) if len(df) else df

    return df.sort_values(columns, kind='stable').reset_index(drop=True)


def same(left, right, columns):

    if len(left) != len(right):
        return False
    a, b = normalize(left, columns), normalize(right, columns)

    return bool(((a == b) | (a.isna() & b.isna())).all().all())


def run_postgres(queries):

    from load_postgres import connect

    conn = connect(user_key='PG_READER_USER', password_key='PG_READER_PASSWORD', autocommit=True)
    out = {}
    for name, sql in queries.items():
        cur = conn.execute(sql)
        out[name] = pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description]).astype(object)
    conn.close()

    return out


def run_mongo(names):

    from load_mongo import conectar
    from pipelines import COLUNAS, executar

    db = conectar('READER')
    out = {}
    for name in names:
        rows, _ = executar(db, name)
        out[name] = pd.DataFrame(rows, columns=COLUNAS[name])

    return out


def main():

    queries = load_queries(ROOT_DIR / 'supabase' / 'consultas.sql')
    postgres = run_postgres(queries)
    mongo = run_mongo(list(queries))

    print(f'{"consulta":42s} {"spark=pg":>9s} {"spark=mongo":>12s}')
    failed = False
    table = []
    for name in queries:
        spark = pd.read_csv(SPARK_DIR / f'{name}.csv', keep_default_na=False, na_values=[''], dtype=object)
        columns = list(spark.columns)
        ok_pg = same(spark, postgres[name], columns)
        ok_mongo = same(spark, mongo[name], columns)
        failed |= not (ok_pg and ok_mongo)
        table.append({'consulta': name, 'spark_igual_postgres': ok_pg, 'spark_igual_mongo': ok_mongo, 'linhas': len(spark)})
        print(f'{name:42s} {str(ok_pg):>9s} {str(ok_mongo):>12s}', flush=True)

    pd.DataFrame(table).to_csv(ROOT_DIR / 'benchmarks' / 'equivalencia.csv', index=False)  # lido pelo notebook 09 (sem consultar os bancos)
    sys.exit(1 if failed else 0)


if __name__ == '__main__':

    main()
