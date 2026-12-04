# job Spark (YARN): exporta o gold do HDFS para o disco local (Parquet zstd; fatos particionados por ano),
# para os carregadores do Postgres e do Mongo rodarem com o cluster desligado
# uso: spark-submit --master yarn --num-executors 2 --executor-memory 1536m --executor-cores 2 --driver-memory 1g \
#        --conf spark.sql.shuffle.partitions=64 spark/export_gold.py [--out /workspace/data/gold/part2]
import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
for folder in ('src', 'spark'):
    sys.path.insert(0, str(ROOT_DIR / folder))

from common import GOLD, get_spark
from gold import AGGREGATES, DIMENSIONS, FACTS, PARTITIONED

DEFAULT_OUT = ROOT_DIR / 'data' / 'gold' / 'part2'
STAGING = 'hdfs://namenode:9000/datalake/export_gold'
HADOOP = '/opt/hadoop/bin/hadoop'


def folder_size(path):

    return sum(f.stat().st_size for f in Path(path).rglob('*') if f.is_file())


def main():

    parser = argparse.ArgumentParser(description='Exporta as tabelas do gold para Parquet local.')
    parser.add_argument('--out', default=str(DEFAULT_OUT))
    args = parser.parse_args()
    out = Path(args.out)

    spark = get_spark('export_gold')
    spark.conf.set('spark.sql.parquet.compression.codec', 'zstd')
    total = 0
    for name in DIMENSIONS + FACTS + AGGREGATES:
        start = time.time()
        target = out / name
        if target.exists():
            shutil.rmtree(target)
        # os executores gravam no HDFS (em zstd); o driver copia para o disco local e limpa o staging
        df = spark.read.parquet(f'{GOLD}/{name}')
        if name in PARTITIONED:
            df.write.mode('overwrite').partitionBy('ano').parquet(f'{STAGING}/{name}')
        else:
            df.coalesce(1).write.mode('overwrite').parquet(f'{STAGING}/{name}')
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([HADOOP, 'fs', '-get', f'{STAGING}/{name}', str(target)], check=True)
        subprocess.run([HADOOP, 'fs', '-rm', '-r', '-skipTrash', f'{STAGING}/{name}'], check=True, capture_output=True)
        for junk in list(target.rglob('_SUCCESS')) + list(target.rglob('*.crc')):
            junk.unlink()
        size = folder_size(target)
        total += size
        print(f'{name:24s} {size / 1e6:9.1f} MB {time.time() - start:6.1f} s', flush=True)
    subprocess.run([HADOOP, 'fs', '-rm', '-r', '-skipTrash', STAGING], capture_output=True)
    print(f'total: {total / 1e6:.1f} MB em {out}', flush=True)
    spark.stop()


if __name__ == '__main__':

    main()
