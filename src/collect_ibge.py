import argparse
import json
from datetime import datetime

import polars as pl
import requests

from config import IBGE_DIR, IBGE_LOCALITIES_URL, IBGE_MESH_MUNICIPIOS_BR, IBGE_MESH_URLS, SIDRA_URL, YEARS
from utils import update_metadata, with_retry


# a estimativa anual (6579) não cobre anos de contagem/censo, então esses vêm de outras tabelas
# (2023 não tem estimativa nem censo, fica de fora e é interpolado na limpeza)
CENSUS_QUERIES = {
    2007: 't/793/{level}/v/93/p/2007',
    2010: 't/1378/{level}/v/93/p/2010/c1/0/c2/0/c287/0/c455/0',
    2022: 't/4709/{level}/v/93/p/2022'
}
ESTIMATE_QUERY = 't/6579/{level}/v/9324/p/{year}'

# n3 = unidade da federação, n6 = município
LEVELS = {
    'n3/all': 'uf',
    'n6/all': 'municipio'
}


def get_json(url):

    response = requests.get(url, timeout=120)
    response.raise_for_status()

    return response.json()


# baixa a população de um ano e nível no formato longo (código, nome, ano, população)
def fetch_population(year, level, level_name):

    query = CENSUS_QUERIES.get(year, ESTIMATE_QUERY).format(level=level, year=year)
    url = f'{SIDRA_URL}/{query}'
    data = with_retry(get_json, url, description=f'população {level_name} {year}')

    # a primeira linha do sidra é o cabeçalho com a descrição das colunas
    rows = [
        {
            'nivel': level_name,
            'codigo_ibge': row['D1C'],
            'nome': row['D1N'],
            'ano': year,
            'populacao': row['V'],
            'tabela_sidra': query.split('/')[1]
        }
        for row in data[1:]
    ]

    return rows, url


def collect_population(force):

    population_path = IBGE_DIR / 'population.parquet'
    if population_path.exists() and not force:
        print("População já coletada, pulando")
        return None

    rows = []
    urls = []
    for year in YEARS:
        if year == 2023:
            print("2023: sem estimativa nem censo no IBGE, pulando")
            continue

        for level, level_name in LEVELS.items():
            year_rows, url = fetch_population(year, level, level_name)
            rows.extend(year_rows)
            urls.append(url)
            print(f"{year} {level_name}: {len(year_rows)} linhas")

    # população fica como texto na bronze ("-" ou "..." aparecem quando não há valor)
    df = pl.DataFrame(rows, schema_overrides={'populacao': pl.String})
    population_path.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(population_path, compression='zstd')

    return population_path, df, f'{SIDRA_URL} ({len(urls)} consultas)'


def collect_municipalities(force):

    municipalities_path = IBGE_DIR / 'municipalities.parquet'
    if municipalities_path.exists() and not force:
        print("Municípios já coletados, pulando")
        return None

    data = with_retry(get_json, IBGE_LOCALITIES_URL, description='tabela de municípios')

    # achatando a hierarquia até a uf (municípios novos vêm sem microrregião, só com a região imediata)
    rows = []
    for municipality in data:
        if municipality['microrregiao'] is not None:
            uf = municipality['microrregiao']['mesorregiao']['UF']
        else:
            uf = municipality['regiao-imediata']['regiao-intermediaria']['UF']
        rows.append({
            'codigo_ibge': str(municipality['id']),
            'municipio': municipality['nome'],
            'uf': uf['sigla'],
            'uf_nome': uf['nome'],
            'regiao': uf['regiao']['nome']
        })

    df = pl.DataFrame(rows)
    municipalities_path.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(municipalities_path, compression='zstd')
    print(f"Municípios: {df.height} linhas")

    return municipalities_path, df, IBGE_LOCALITIES_URL


def get_geojson(url):

    response = requests.get(url, timeout=120)
    response.raise_for_status()

    # confere se veio um geojson de verdade antes de salvar
    data = response.json()
    if data.get('type') != 'FeatureCollection':
        raise ValueError('resposta não é um GeoJSON')

    return data


# malhas das ufs e dos municípios do paraná pros mapas coropléticos
def collect_meshes(force):

    results = []
    for name, url in IBGE_MESH_URLS.items():
        mesh_path = IBGE_DIR / 'geo' / f'{name}.geojson'
        if mesh_path.exists() and not force:
            print(f"Malha {name} já coletada, pulando")
            results.append(None)
            continue

        data = with_retry(get_geojson, url, description=f'malha {name}')
        mesh_path.parent.mkdir(parents=True, exist_ok=True)
        mesh_path.write_text(json.dumps(data))

        # só os códigos das áreas, pra registrar linhas e colunas nos metadados
        df = pl.DataFrame([feature['properties'] for feature in data['features']])
        print(f"Malha {name}: {df.height} áreas")
        results.append((mesh_path, df, url))

    return results


# centroide (média ponderada pela área, anéis externos menos buracos) de um Polygon/MultiPolygon, em graus
def centroid(geometry):

    polygons = [geometry['coordinates']] if geometry['type'] == 'Polygon' else geometry['coordinates']
    area_total = cx = cy = 0.0
    for rings in polygons:
        for i, ring in enumerate(rings):
            sign = 1 if i == 0 else -1
            a = x = y = 0.0
            for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
                cross = x0 * y1 - x1 * y0
                a += cross
                x += (x0 + x1) * cross
                y += (y0 + y1) * cross
            if a == 0:
                continue
            area_total += sign * a / 2
            cx += sign * x / 6
            cy += sign * y / 6

    return cx / area_total, cy / area_total


# malha nacional por município e centroides (codigo_ibge, lat, lon) pro mapa de pontos do painel
def collect_centroids(force):

    mesh_path = IBGE_DIR / 'geo' / 'municipios_br.geojson'
    centroids_path = IBGE_DIR / 'geo' / 'municipios_centroides.csv'
    if mesh_path.exists() and centroids_path.exists() and not force:
        print("Centroides dos municípios já calculados, pulando")
        return None

    if mesh_path.exists() and not force:
        data = json.loads(mesh_path.read_text())
    else:
        data = with_retry(get_geojson, IBGE_MESH_MUNICIPIOS_BR, description='malha nacional de municípios')
        mesh_path.parent.mkdir(parents=True, exist_ok=True)
        mesh_path.write_text(json.dumps(data))

    rows = []
    for feature in data['features']:
        lon, lat = centroid(feature['geometry'])
        rows.append({'codigo_ibge': feature['properties']['codarea'], 'lat': round(lat, 5), 'lon': round(lon, 5)})

    df = pl.DataFrame(rows).sort('codigo_ibge')
    df.write_csv(centroids_path)
    print(f"Centroides: {df.height} municípios")

    return mesh_path, pl.DataFrame([feature['properties'] for feature in data['features']]), IBGE_MESH_MUNICIPIOS_BR


def main():

    parser = argparse.ArgumentParser(description='Coleta de população e municípios do IBGE.')
    parser.add_argument('--force', action='store_true', help='baixa de novo mesmo que já exista')
    parser.add_argument('--centroides', action='store_true', help='baixa a malha nacional por município e calcula os centroides (painel)')
    args = parser.parse_args()

    results = [collect_population(args.force), collect_municipalities(args.force)] + collect_meshes(args.force)
    if args.centroides:
        results.append(collect_centroids(args.force))

    # só atualiza os metadados quando algo foi baixado nesta execução
    if all(result is None for result in results):
        return

    rows = []
    for result in results:
        if result is None:
            continue

        path, df, url = result
        rows.append({
            'conjunto': path.stem,
            'data_download': datetime.now().isoformat(timespec='seconds'),
            'url': url,
            'arquivo': path.name,
            'linhas': df.height,
            'colunas': df.width,
            'tamanho_parquet_mb': round(path.stat().st_size / 1024 ** 2, 2)
        })

    update_metadata(rows, 'IBGE')


if __name__ == '__main__':

    main()
