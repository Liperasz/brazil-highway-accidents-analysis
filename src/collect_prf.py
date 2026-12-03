import argparse
import json
import codecs
import hashlib
import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime

import gdown
import polars as pl
import pyarrow.parquet as pq
import requests
from bs4 import BeautifulSoup

from config import ROOT_DIR, PRF_CSV_DIR, PRF_DATASETS, PRF_DIR, PRF_FINES, PRF_MANIFEST_PATH, PRF_PAGE_URL, PRF_RAW_DIR
from utils import file_sha256, update_metadata, with_retry


MIN_ROWS = 5_000_000
UNAR_IMAGE = 'prf-unar'
UNAR_DOCKER_DIR = ROOT_DIR / 'docker' / 'unar'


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
        if match is not None:
            year, label = int(match.group(1)), match.group(2)
        else:
            # as multas não têm rótulo entre parênteses, o conjunto é sempre 'multas'
            match = re.search(r'multas\s+(\d{4})', title)
            if match is None:
                continue
            year, label = int(match.group(1)), PRF_FINES['label']

        # a primeira âncora com texto é o link certo (a segunda, só com ícone, às vezes aponta pra outro arquivo)
        for link in row.find_all('a', href=True):
            drive_match = re.search(r'drive\.google\.com/file/d/([\w-]+)', link['href'])
            if drive_match and link.get_text(strip=True):
                found.setdefault(label, {})[year] = drive_match.group(1)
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


# conta as linhas de dados (sem o cabeçalho) lendo em blocos, sem carregar o csv inteiro
def count_csv_rows(path):

    lines = 0
    last = b'\n'
    with open(path, 'rb') as file:
        for block in iter(lambda: file.read(16 * 1024 * 1024), b''):
            lines += block.count(b'\n')
            last = block[-1:]

    # arquivo sem quebra de linha no fim
    if last != b'\n':
        lines += 1

    return max(lines - 1, 0)


# detecta encoding e separador pelos primeiros 64 KB (mesma regra do convert_to_parquet) e devolve o cabeçalho
def sniff_csv(path):

    with open(path, 'rb') as file:
        head = file.read(64 * 1024)

    # decodificador incremental pra não falhar se o corte cair no meio de um caractere utf-8
    try:
        codecs.getincrementaldecoder('utf-8')().decode(head, final=False)
        encoding = 'utf-8'
    except UnicodeDecodeError:
        encoding = 'latin-1'

    text = head.decode(encoding, errors='replace').lstrip('\ufeff')
    header = text.split('\n', 1)[0].rstrip('\r')
    separator = ';' if header.count(';') > header.count(',') else ','

    # o cabeçalho das multas vem entre aspas
    return encoding, separator, [name.strip('"') for name in header.split(separator)]


# tipo do arquivo pelos primeiros bytes (a extensão não é confiável: o drive serve rar com qualquer nome)
def detect_archive_kind(path):

    with open(path, 'rb') as file:
        head = file.read(8)

    if head.startswith(b'PK\x03\x04'):
        return 'zip'
    if head.startswith(b'Rar!\x1a\x07'):
        return 'rar'
    if head.startswith((b'7z\xbc\xaf\x27\x1c', b'\x1f\x8b')):
        raise RuntimeError(f'formato de arquivo compactado não suportado: {path}')

    return 'csv'


# garante que o arquivo é texto de verdade (nunca trata um arquivo compactado como csv)
def assert_text_file(path):

    with open(path, 'rb') as file:
        head = file.read(64 * 1024)

    if b'\x00' in head or detect_archive_kind(path) != 'csv':
        raise RuntimeError(f'{path} não parece ser um csv de texto')


# baixa o arquivo anual de multas (zip, rar ou csv puro), pulando se o hash local bate com o manifest
def download_fines_year(year, drive_id, entry, force=False):

    raw_dir = PRF_RAW_DIR / 'fines' / str(year)
    url = f'https://drive.google.com/uc?id={drive_id}'

    if not force and entry.get('drive_id') == drive_id and entry.get('raw_name'):
        raw_path = raw_dir / entry['raw_name']
        if raw_path.exists() and entry.get('raw_sha256') == file_sha256(raw_path):
            print(f"fines {year}: arquivo já baixado, pulando")
            return raw_path

    raw_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = raw_dir / f'fines_{year}.part'

    def download():

        result = gdown.download(id=drive_id, output=str(tmp_path), quiet=True)
        if result is None or not tmp_path.exists() or tmp_path.stat().st_size == 0:
            raise RuntimeError('download vazio')

    print(f"fines {year}: baixando {url}")
    with_retry(download, description=f'baixar fines {year}')

    # o drive entrega zip, rar ou csv puro, decide pelo conteúdo
    raw_path = raw_dir / f'fines_{year}.{detect_archive_kind(tmp_path)}'
    tmp_path.replace(raw_path)

    entry.update({
        'drive_id': drive_id,
        'url': url,
        'downloaded_at': datetime.now().isoformat(timespec='seconds'),
        'raw_name': raw_path.name,
        'raw_sha256': file_sha256(raw_path)
    })

    return raw_path


# monta o comando docker do unar (constrói a imagem na primeira vez)
def unar_command(raw_path, out_dir):

    exists = subprocess.run(['docker', 'image', 'inspect', UNAR_IMAGE], capture_output=True).returncode == 0
    if not exists:
        subprocess.run(['docker', 'build', '-t', UNAR_IMAGE, str(UNAR_DOCKER_DIR)], check=True)

    return [
        'docker', 'run', '--rm', '-u', f'{os.getuid()}:{os.getgid()}',
        '-v', f'{raw_path.parent}:/in:ro', '-v', f'{out_dir}:/out',
        UNAR_IMAGE, 'unar', '-q', '-f', '-D', '-o', '/out', f'/in/{raw_path.name}'
    ]


# deixa os csvs do ano em csv/fines/<ano>/ (extrai o zip em streaming ou liga o csv puro) e devolve os caminhos
def extract_fines_csvs(year, raw_path):

    csv_dir = PRF_CSV_DIR / 'fines' / str(year)
    csv_dir.mkdir(parents=True, exist_ok=True)
    paths = []

    kind = detect_archive_kind(raw_path)

    if kind == 'zip':
        with zipfile.ZipFile(raw_path) as archive:
            infos = [info for info in archive.infolist() if info.filename.lower().endswith('.csv')]
            if not infos:
                raise RuntimeError(f"fines {year}: nenhum csv no zip: {archive.namelist()}")

            for info in infos:
                csv_path = csv_dir / info.filename.split('/')[-1]
                if not csv_path.exists() or csv_path.stat().st_size != info.file_size:
                    with archive.open(info) as source, open(csv_path, 'wb') as target:
                        shutil.copyfileobj(source, target, 16 * 1024 * 1024)
                paths.append(csv_path)
    elif kind == 'rar':
        # extrai com o unar dentro de um container (o 7z do sistema não lê o rar v4 das multas antigas)
        tmp_dir = csv_dir / '_extract'
        shutil.rmtree(tmp_dir, ignore_errors=True)
        tmp_dir.mkdir()
        command = unar_command(raw_path, tmp_dir)
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"fines {year}: unar falhou: {result.stdout[-500:]} {result.stderr[-500:]}")

        found = sorted(path for path in tmp_dir.rglob('*') if path.is_file() and path.suffix.lower() == '.csv')
        if not found:
            raise RuntimeError(f"fines {year}: nenhum csv dentro do rar")

        for path in found:
            if (csv_dir / path.name).exists():
                raise RuntimeError(f"fines {year}: nome de csv repetido no rar: {path.name}")
            path.replace(csv_dir / path.name)
            paths.append(csv_dir / path.name)
        shutil.rmtree(tmp_dir)
    else:
        csv_path = csv_dir / raw_path.name
        if not csv_path.exists() or csv_path.stat().st_size != raw_path.stat().st_size:
            csv_path.unlink(missing_ok=True)
            try:
                os.link(raw_path, csv_path)
            except OSError:
                shutil.copyfile(raw_path, csv_path)
        paths.append(csv_path)

    for csv_path in paths:
        assert_text_file(csv_path)

    return sorted(paths)


# baixa, extrai e descreve (sem carregar na memória) as multas de um ano, atualizando o manifest
def collect_fines_year(year, drive_id, entry, force):

    raw_path = download_fines_year(year, drive_id, entry, force)
    csv_paths = extract_fines_csvs(year, raw_path)

    files = []
    for csv_path in csv_paths:
        encoding, separator, columns = sniff_csv(csv_path)
        files.append({
            'name': csv_path.name,
            'path': str(csv_path),
            'encoding': encoding,
            'separator': separator,
            'columns': columns,
            'rows': count_csv_rows(csv_path),
            'csv_mb': size_mb(csv_path)
        })

    first = files[0]
    entry.update({
        'files': files,
        'csv_path': first['path'],
        'encoding': first['encoding'],
        'separator': first['separator'],
        'columns': first['columns'],
        'rows': sum(file['rows'] for file in files),
        'header_sha': hashlib.sha256(first['separator'].join(first['columns']).encode()).hexdigest(),
        'zip_mb': size_mb(raw_path),
        'csv_mb': round(sum(file['csv_mb'] for file in files), 2),
        'parquet_mb': None,
        'zip_sha256': entry['raw_sha256']
    })
    print(f"fines {year}: {entry['rows']:_} linhas em {len(files)} arquivo(s), {entry['csv_mb']} MB".replace('_', '.'))


# avisa as colunas que só aparecem em alguns anos de um conjunto (mudança de layout)
def report_column_changes(dataset, entries):

    column_sets = {year: set(entry['columns']) for year, entry in entries.items()}
    all_columns = set.union(*column_sets.values())

    for column in sorted(all_columns):
        missing = [year for year, columns in column_sets.items() if column not in columns]
        if missing:
            print(f"{dataset}: coluna '{column}' ausente em {', '.join(sorted(missing))}")


# percorre conjuntos e anos; um ano que falha é registrado e não derruba os demais
def run_collection(datasets, only_years, page_ids, manifest, force):

    failed = []
    for dataset in datasets:
        config = PRF_FINES if dataset == 'fines' else PRF_DATASETS[dataset]
        years = [year for year in config['years'] if only_years is None or year in only_years]

        for year in years:
            try:
                drive_id = page_ids.get(config['label'], {}).get(year)
                if drive_id is None:
                    print(f"{dataset} {year}: link não encontrado na página, usando id fixo")
                    drive_id = config['fallback_ids'][year]

                entry = manifest.setdefault(dataset, {}).setdefault(str(year), {})
                if dataset == 'fines':
                    collect_fines_year(year, drive_id, entry, force)
                else:
                    collect_year(dataset, year, drive_id, entry, force)
            except Exception as error:
                print(f"FALHA em {dataset} {year}: {error!r}")
                failed.append(f'{dataset} {year}')
            save_manifest(manifest)

    return failed


def main():

    parser = argparse.ArgumentParser(description='Coleta dos acidentes e das multas da PRF.')
    parser.add_argument('--datasets', nargs='+', choices=[*PRF_DATASETS, 'fines'], default=list(PRF_DATASETS))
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
    failed = run_collection(args.datasets, args.years, page_ids, manifest, args.force)

    # metadados de tudo que já foi coletado
    rows = []
    for dataset, entries in manifest.items():
        # ignora anos que falharam no meio (sem linhas contadas)
        entries = {year: entry for year, entry in entries.items() if 'rows' in entry}
        report_column_changes(dataset, entries)

        for year, entry in sorted(entries.items()):
            rows.append({
                'conjunto': dataset,
                'ano': int(year),
                'data_download': entry['downloaded_at'],
                'url': entry['url'],
                'arquivo': ', '.join(file['name'] for file in entry['files']) if 'files' in entry else entry['csv_path'].split('/')[-1],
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

    if failed:
        print(f"\nAnos com falha (rode de novo para tentar outra vez): {', '.join(failed)}")
        sys.exit(1)


if __name__ == '__main__':

    main()
