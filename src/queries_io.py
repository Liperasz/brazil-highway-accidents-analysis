# leitura do arquivo de consultas (spark/queries.sql), compartilhada por Spark, Postgres e benchmarks (sem importar pyspark)
import re
from pathlib import Path

NAME_PATTERN = re.compile(r'^--\s*name:\s*(\w+)\s*$')


# blocos delimitados por "-- name: qNN_slug"; devolve {nome: sql sem o ';' final}, na ordem do arquivo
def load_queries(path):

    queries, name, lines = {}, None, []
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        match = NAME_PATTERN.match(line.strip())
        if match:
            if name:
                queries[name] = '\n'.join(lines)
            name, lines = match.group(1), []
        elif name:
            lines.append(line)
    if name:
        queries[name] = '\n'.join(lines)

    return {key: sql.strip().rstrip(';').strip() for key, sql in queries.items()}
