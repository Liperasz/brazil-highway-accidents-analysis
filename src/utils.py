import hashlib
import time

import pandas as pd

from config import MAX_RETRIES, METADATA_PATH


# repete a função com espera exponencial (2, 4, 8... segundos) até dar certo
def with_retry(func, *args, description='', **kwargs):

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return func(*args, **kwargs)
        except Exception as error:
            if attempt == MAX_RETRIES:
                raise

            wait = 2 ** attempt
            print(f"Falha em {description} (tentativa {attempt}/{MAX_RETRIES}): {error}. Tentando de novo em {wait}s")
            time.sleep(wait)


# sha-256 lido em blocos pra não carregar arquivos grandes inteiros na memória
def file_sha256(path):

    digest = hashlib.sha256()
    with open(path, 'rb') as file:
        for block in iter(lambda: file.read(1024 * 1024), b''):
            digest.update(block)

    return digest.hexdigest()


# substitui no csv de metadados só os conjuntos regravados da fonte, mantendo o resto
def update_metadata(rows, source):

    df_new = pd.DataFrame(rows)
    df_new.insert(0, 'fonte', source)

    if METADATA_PATH.exists():
        df_old = pd.read_csv(METADATA_PATH)
        replaced = (df_old['fonte'] == source) & df_old['conjunto'].isin(df_new['conjunto'])
        df_new = pd.concat([df_old[~replaced], df_new], ignore_index=True)

    # Int64 aceita vazio sem virar float (as linhas do ibge não têm ano)
    if 'ano' in df_new.columns:
        df_new['ano'] = df_new['ano'].astype('Int64')

    METADATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    df_new.to_csv(METADATA_PATH, index=False)
