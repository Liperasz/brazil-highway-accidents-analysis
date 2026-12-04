# grava em warehouse/sizes.csv (tecnologia,objeto,tamanho_mb) o tamanho do banco e de cada tabela/view do schema dw; append com trava
import csv
import fcntl
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / 'supabase'))

from load_postgres import connect

SIZES = ROOT_DIR / 'warehouse' / 'sizes.csv'


def main():

    conn = connect(autocommit=True)
    rows = [('postgres', 'banco', conn.execute('SELECT pg_database_size(current_database())').fetchone()[0])]
    for name, size in conn.execute("SELECT c.relname, pg_total_relation_size(c.oid) FROM pg_class c WHERE c.relnamespace = 'dw'::regnamespace "
                                   "AND c.relkind IN ('r', 'm') ORDER BY c.relname"):
        rows.append(('postgres', f'dw.{name}', size))
    with open(SIZES, 'a+', newline='', encoding='utf-8') as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        file.seek(0, os.SEEK_END)
        writer = csv.writer(file)
        if file.tell() == 0:
            writer.writerow(['tecnologia', 'objeto', 'tamanho_mb'])
        for tech, obj, size in rows:
            writer.writerow([tech, obj, round(size / 1024 / 1024, 1)])
        file.flush()
        fcntl.flock(file, fcntl.LOCK_UN)


if __name__ == '__main__':
    main()
