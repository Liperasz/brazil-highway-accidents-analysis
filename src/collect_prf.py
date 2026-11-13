import argparse
import json
import re
import zipfile
from datetime import datetime

import gdown
import polars as pl
import pyarrow.parquet as pq
import requests
from bs4 import BeautifulSoup

from config import PRF_CSV_DIR, PRF_DATASETS, PRF_DIR, PRF_MANIFEST_PATH, PRF_PAGE_URL, PRF_RAW_DIR
from utils import file_sha256, update_metadata, with_retry


MIN_ROWS = 5_000_000


def fetch_page():

    response = requests.get(PRF_PAGE_URL, timeout=60)
    response.raise_for_status()

    return response.text


# monta {rótulo do conjunto: {ano: id do google drive}} a partir da tabela de dados abertos da prf
def discover_drive_ids():

    html = with_retry(fetch_page, description='baixar a página da PRF')
    soup = BeautifulSoup(html, 'html.parser')

    found = {}
    for row in soup.find_all('tr'):

        # \s+ porque alguns títulos usam espaço não separável (\xa0) antes do parêntese
        title = row.get_text(' ', strip=True)
        match = re.search(r'Acidentes\s+(\d{4})\s+\((.+?)\)', title)
        if match is None:
            continue

        # a primeira âncora com texto é o link certo (a segunda, só com ícone, às vezes aponta pra outro arquivo)
        for link in row.find_all('a', href=True):
            drive_match = re.search(r'drive\.google\.com/file/d/([\w-]+)', link['href'])
            if drive_match and link.get_text(strip=True):
                found.setdefault(match.group(2), {})[int(match.group(1))] = drive_match.group(1)
                break

    return found


def load_manifest():

    if PRF_MANIFEST_PATH.exists():
        return json.loads(PRF_MANIFEST_PATH.read_text())

    return {}


def save_manifest(manifest):

    PRF_MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    PRF_MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))


def parquet_path_for(dataset, year):

    return PRF_DIR / f'accidents_{dataset}' / f'ano={year}' / 'part-0.parquet'


# baixa o zip do ano, pulando se o arquivo local bate com o hash do manifest
def download_year(dataset, year, drive_id, entry, force=False):

    zip_path = PRF_RAW_DIR / dataset / str(year) / f'{dataset}_{year}.zip'
    url = f'https://drive.google.com/uc?id={drive_id}'

    if not force and zip_path.exists() and entry.get('drive_id') == drive_id and entry.get('zip_sha256') == file_sha256(zip_path):
        print(f"{dataset} {year}: zip já baixado, pulando")
        return zip_path

    # baixa num arquivo temporário pra não deixar zip pela metade se cair no meio
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = zip_path.with_suffix('.part')

    def download():

        result = gdown.download(id=drive_id, output=str(tmp_path), quiet=True)
        if result is None or not zipfile.is_zipfile(tmp_path):
            raise RuntimeError('arquivo baixado não é um zip válido')

    print(f"{dataset} {year}: baixando {url}")
    with_retry(download, description=f'baixar {dataset} {year}')
    tmp_path.replace(zip_path)

    entry.update({
        'drive_id': drive_id,
        'url': url,
        'downloaded_at': datetime.now().isoformat(timespec='seconds'),
        'zip_sha256': file_sha256(zip_path)
    })

    return zip_path


# extrai o csv do zip e confere se é mesmo do ano esperado (a página já teve links trocados)
def extract_csv(dataset, year, zip_path):

    with zipfile.ZipFile(zip_path) as archive:
        csv_names = [name for name in archive.namelist() if name.lower().endswith('.csv')]
        if len(csv_names) != 1 or str(year) not in csv_names[0]:
            raise RuntimeError(f"{dataset} {year}: conteúdo inesperado no zip: {archive.namelist()}")

        csv_info = archive.getinfo(csv_names[0])
        csv_path = PRF_CSV_DIR / dataset / str(year) / csv_info.filename.split('/')[-1]

        if not csv_path.exists() or csv_path.stat().st_size != csv_info.file_size:
            csv_path.parent.mkdir(parents=True, exist_ok=True)
            csv_path.write_bytes(archive.read(csv_info))

    return csv_path


# lê o csv como texto puro e grava o parquet da partição ano=YYYY
def convert_to_parquet(dataset, year, csv_path):

    raw = csv_path.read_bytes()

    # a prf usa latin-1, mas alguns anos podem vir em utf-8
    try:
        text = raw.decode('utf-8')
        encoding = 'utf-8'
    except UnicodeDecodeError:
        text = raw.decode('latin-1')
        encoding = 'latin-1'

    # os anos antigos usam vírgula como separador e os novos ponto e vírgula, então decide pelo cabeçalho
    header = text.split('\n', 1)[0]
    separator = ';' if header.count(';') > header.count(',') else ','

    # tudo como string na bronze, a tipagem fica pra camada silver
    df = pl.read_csv(text.encode('utf-8'), separator=separator, infer_schema=False)

    parquet_path = parquet_path_for(dataset, year)
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(parquet_path, compression='zstd')

    # conferindo se nenhuma linha se perdeu na conversão
    parquet_rows = pq.read_metadata(parquet_path).num_rows
    if parquet_rows != df.height:
        raise RuntimeError(f"{dataset} {year}: csv tem {df.height} linhas e o parquet {parquet_rows}")

    return {
        'encoding': encoding,
        'separator': separator,
        'rows': df.height,
        'columns': df.columns
    }


def size_mb(path):

    return round(path.stat().st_size / 1024 ** 2, 2)


# baixa, extrai e converte um ano, atualizando a entrada do manifest
def collect_year(dataset, year, drive_id, entry, force):

    zip_path = download_year(dataset, year, drive_id, entry, force)
    csv_path = extract_csv(dataset, year, zip_path)

    # só converte de novo se o zip mudou desde a última conversão
    parquet_path = parquet_path_for(dataset, year)
    if force or not parquet_path.exists() or entry.get('parquet_from_sha256') != entry['zip_sha256']:
        print(f"{dataset} {year}: convertendo para parquet")
        entry.update(convert_to_parquet(dataset, year, csv_path))
        entry['parquet_from_sha256'] = entry['zip_sha256']
    else:
        print(f"{dataset} {year}: parquet já atualizado, pulando")

    entry.update({
        'csv_path': str(csv_path),
        'zip_mb': size_mb(zip_path),
        'csv_mb': size_mb(csv_path),
        'parquet_mb': size_mb(parquet_path)
    })


# avisa as colunas que só aparecem em alguns anos de um conjunto (mudança de layout)
def report_column_changes(dataset, entries):

    column_sets = {year: set(entry['columns']) for year, entry in entries.items()}
    all_columns = set.union(*column_sets.values())

    for column in sorted(all_columns):
        missing = [year for year, columns in column_sets.items() if column not in columns]
        if missing:
            print(f"{dataset}: coluna '{column}' ausente em {', '.join(sorted(missing))}")


def main():

    parser = argparse.ArgumentParser(description='Coleta dos acidentes da PRF.')
    parser.add_argument('--datasets', nargs='+', choices=list(PRF_DATASETS), default=list(PRF_DATASETS))
    parser.add_argument('--years', type=int, nargs='+', help='restringe a coleta a esses anos')
    parser.add_argument('--force', action='store_true', help='baixa e converte de novo mesmo que já exista')
    args = parser.parse_args()

    # ids da página, completando com os fixos caso algum ano não seja encontrado
    try:
        page_ids = discover_drive_ids()
    except Exception as error:
        print(f"Não consegui ler a página da PRF ({error}), usando os ids fixos")
        page_ids = {}

    manifest = load_manifest()

    for dataset in args.datasets:
        config = PRF_DATASETS[dataset]
        years = [year for year in config['years'] if args.years is None or year in args.years]

        for year in years:
            drive_id = page_ids.get(config['label'], {}).get(year)
            if drive_id is None:
                print(f"{dataset} {year}: link não encontrado na página, usando id fixo")
                drive_id = config['fallback_ids'][year]

            entry = manifest.setdefault(dataset, {}).setdefault(str(year), {})
            collect_year(dataset, year, drive_id, entry, args.force)
            save_manifest(manifest)

    # metadados de tudo que já foi coletado
    rows = []
    for dataset, entries in manifest.items():
        report_column_changes(dataset, entries)

        for year, entry in sorted(entries.items()):
            rows.append({
                'conjunto': dataset,
                'ano': int(year),
                'data_download': entry['downloaded_at'],
                'url': entry['url'],
                'arquivo': entry['csv_path'].split('/')[-1],
                'encoding': entry['encoding'],
                'separador': entry['separator'],
                'linhas': entry['rows'],
                'colunas': len(entry['columns']),
                'tamanho_zip_mb': entry['zip_mb'],
                'tamanho_csv_mb': entry['csv_mb'],
                'tamanho_parquet_mb': entry['parquet_mb'],
                'sha256_zip': entry['zip_sha256']
            })
    update_metadata(rows, 'PRF')

    total_rows = sum(row['linhas'] for row in rows)
    print(f"\nTotal: {len(rows)} arquivos, {total_rows:_} linhas".replace('_', '.'))
    if total_rows < MIN_ROWS:
        print(f"Atenção: abaixo do mínimo de {MIN_ROWS:_} linhas exigido pelo trabalho".replace('_', '.'))


if __name__ == '__main__':

    main()
