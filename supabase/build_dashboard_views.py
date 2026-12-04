# cria (ou recria) as views materializadas do painel a partir de supabase/dashboard_views.sql, cronometrando cada uma
# uso: python supabase/build_dashboard_views.py  (usuário administrador do .env; leva alguns minutos por causa das 92 milhões de multas)
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from load_postgres import connect

SQL = Path(__file__).resolve().parent / 'dashboard_views.sql'


# separa o arquivo nos blocos "-- view: nome"
def blocos(texto):

    partes = re.split(r'^-- view: (\w+)\s*$', texto, flags=re.M)
    return list(zip(partes[1::2], partes[2::2]))


def main():

    conn = connect(autocommit=True)
    with conn.cursor() as cur:
        cur.execute("SET maintenance_work_mem = '512MB'")
        for nome, sql in blocos(SQL.read_text()):
            inicio = time.time()
            cur.execute(sql)
            segundos = time.time() - inicio
            if nome.startswith('mv_'):
                cur.execute('SELECT count(*), pg_total_relation_size(%s::regclass) / 1048576.0 FROM dw.' + nome, (f'dw.{nome}',))
                linhas, mb = cur.fetchone()
                print(f'{nome}: {linhas} linhas, {mb:.1f} MB, {segundos:.0f}s')
            else:
                print(f'{nome}: {segundos:.0f}s')
    conn.close()


if __name__ == '__main__':
    main()
