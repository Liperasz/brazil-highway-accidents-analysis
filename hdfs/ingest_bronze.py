import argparse
import csv
import io
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / 'src'))

from config import DATA_DIR, IBGE_DIR, PRF_CSV_DIR, PRF_MANIFEST_PATH
from utils import file_sha256


HDFS_PRF = '/datalake/bronze/prf'
HDFS_IBGE = '/datalake/bronze/ibge'
LOG_PATH = f'{HDFS_PRF}/_ingestao.csv'
LOG_COLUMNS = ['conjunto', 'ano', 'arquivo_origem', 'data_ingestao', 'tamanho_bytes', 'sha256']

# chave do manifesto -> pasta no HDFS
HDFS_DATASETS = {
    'all_causes': 'accidents_all_causes',
    'by_person': 'accidents_by_person',
    'fines': 'fines'
}

# o namenode enxerga a pasta data/ do repositório em /data (somente leitura)
CONTAINER_DATA = '/data'


# nomes dos arquivos de um ano: lista 'files' (multas) ou o nome do csv_path (acidentes)
def entry_file_names(entry):

    if entry.get('files'):
        return [file['name'] for file in entry['files']]

    return [Path(entry['csv_path']).name]


# monta o plano de ingestão (função pura): só anos completos (com contagem de linhas) e arquivos
# que ainda não estão no HDFS com o mesmo tamanho
# hdfs_listing: {caminho no hdfs: tamanho}; local_sizes: {(conjunto, ano, arquivo): tamanho local}
def build_ingest_plan(manifest, hdfs_listing, local_sizes=None, datasets=None, years=None):

    local_sizes = local_sizes or {}
    plan = []

    for key, folder in HDFS_DATASETS.items():
        if datasets and key not in datasets:
            continue

        for year, entry in sorted(manifest.get(key, {}).items()):
            if years and int(year) not in years:
                continue

            # ano ainda sendo baixado (sem contagem de linhas) fica pra próxima execução
            if entry.get('rows') is None:
                continue

            for name in entry_file_names(entry):
                hdfs_path = f'{HDFS_PRF}/{folder}/ano={year}/{name}'
                size = local_sizes.get((key, year, name))

                if size is not None and hdfs_listing.get(hdfs_path) == size:
                    continue

                plan.append({
                    'conjunto': folder,
                    'chave': key,
                    'ano': year,
                    'arquivo': name,
                    'hdfs_path': hdfs_path,
                    'tamanho': size
                })

    return plan


def hdfs(*args, stdin=None, check=True):

    command = ['docker', 'compose', 'exec', '-T', 'namenode', 'hdfs', 'dfs', *args]
    result = subprocess.run(command, input=stdin, capture_output=True, text=True, encoding='utf-8', cwd=ROOT_DIR)

    if check and result.returncode != 0:
        raise RuntimeError(f"Falha em hdfs dfs {' '.join(args)}: {result.stderr.strip()}")

    return result


# {caminho: tamanho} de todos os arquivos sob /datalake/bronze (vazio se ainda não existe)
def list_hdfs():

    result = hdfs('-ls', '-R', '/datalake/bronze', check=False)
    listing = {}

    for line in result.stdout.splitlines():
        if line.startswith('-'):
            parts = line.split(None, 7)
            listing[parts[7]] = int(parts[4])

    return listing


def read_log():

    result = hdfs('-cat', LOG_PATH, check=False)
    if result.returncode != 0:
        return {}

    rows = csv.DictReader(io.StringIO(result.stdout))

    return {(row['conjunto'], row['ano'], row['arquivo_origem']): row for row in rows}


def write_log(rows):

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=LOG_COLUMNS, lineterminator='\n')
    writer.writeheader()
    writer.writerows(sorted(rows.values(), key=lambda row: (row['conjunto'], row['ano'], row['arquivo_origem'])))

    hdfs('-put', '-f', '-', LOG_PATH, stdin=buffer.getvalue())


def local_file(key, year, name):

    return PRF_CSV_DIR / key / year / name


def ingest_prf(manifest, datasets, years):

    # tamanhos locais de todos os arquivos candidatos
    local_sizes = {}
    for key in HDFS_DATASETS:
        for year, entry in manifest.get(key, {}).items():
            if entry.get('rows') is None:
                continue
            for name in entry_file_names(entry):
                path = local_file(key, year, name)
                if path.exists():
                    local_sizes[(key, year, name)] = path.stat().st_size

    listing = list_hdfs()
    plan = build_ingest_plan(manifest, listing, local_sizes, datasets, years)
    print(f'{len(plan)} arquivo(s) PRF a enviar')

    log = read_log()
    for item in plan:
        if item['tamanho'] is None:
            print(f"Arquivo local ausente, pulando: {item['chave']}/{item['ano']}/{item['arquivo']}")
            continue

        source = f"{CONTAINER_DATA}/{local_file(item['chave'], item['ano'], item['arquivo']).relative_to(DATA_DIR)}"
        hdfs('-mkdir', '-p', item['hdfs_path'].rsplit('/', 1)[0])
        hdfs('-put', '-f', source, item['hdfs_path'])
        print(f"Enviado: {item['hdfs_path']} ({item['tamanho'] / 1e6:.1f} MB)")

        log[(item['conjunto'], item['ano'], item['arquivo'])] = {
            'conjunto': item['conjunto'],
            'ano': item['ano'],
            'arquivo_origem': item['arquivo'],
            'data_ingestao': datetime.now().isoformat(timespec='seconds'),
            'tamanho_bytes': item['tamanho'],
            'sha256': file_sha256(local_file(item['chave'], item['ano'], item['arquivo']))
        }

    # o log inteiro é regravado a cada execução, só com arquivos que realmente estão no HDFS
    listing = list_hdfs()
    log = {key: row for key, row in log.items() if f'{HDFS_PRF}/{key[0]}/ano={key[1]}/{key[2]}' in listing}
    write_log(log)
    print(f'_ingestao.csv regravado com {len(log)} arquivo(s)')


def ingest_ibge():

    listing = list_hdfs()
    hdfs('-mkdir', '-p', HDFS_IBGE)

    for name in ['population.parquet', 'municipalities.parquet']:
        path = IBGE_DIR / name
        target = f'{HDFS_IBGE}/{name}'

        if listing.get(target) == path.stat().st_size:
            continue

        hdfs('-put', '-f', f'{CONTAINER_DATA}/{path.relative_to(DATA_DIR)}', target)
        print(f'Enviado: {target}')


def main():

    parser = argparse.ArgumentParser(description='Envia o bronze (CSVs da PRF e parquets do IBGE) para o HDFS')
    parser.add_argument('--datasets', nargs='+', choices=list(HDFS_DATASETS), help='conjuntos da PRF (padrão: todos)')
    parser.add_argument('--years', nargs='+', type=int, help='anos da PRF (padrão: todos os completos)')
    parser.add_argument('--skip-ibge', action='store_true')
    args = parser.parse_args()

    # o manifesto é só lido aqui, quem grava é a coleta
    manifest = json.loads(PRF_MANIFEST_PATH.read_text(encoding='utf-8'))

    ingest_prf(manifest, args.datasets, args.years)
    if not args.skip_ibge:
        ingest_ibge()


if __name__ == '__main__':
    main()
