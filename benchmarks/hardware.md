# Hardware e ambiente dos benchmarks

Todas as medidas desta pasta (`resultados.csv`) foram feitas no mesmo notebook, com os serviços Docker no mesmo host.

| Item | Valor |
|---|---|
| CPU | AMD Ryzen 5 7520U with Radeon Graphics (4 núcleos, 8 threads, até 4,39 GHz, L3 de 4 MiB) |
| RAM | 14 GiB (mais 7,4 GiB de swap em zram) |
| Disco | NVMe Kingston OM8PGP41024Q-AA de 954 GB (sistema de arquivos único, 435 GB livres) |
| Sistema | Void Linux, kernel 6.18, Docker 29.10 |
| Python do host (polars/pandas) | venv com polars, pandas, psycopg, pymongo e psutil |

## Como os serviços dividem a RAM

Os perfis do `docker-compose.yml` não cabem juntos durante as medidas, então cada fase roda com o outro perfil parado:

- Fase do cluster (perfil `cluster`, cerca de 12 GB de limites): HDFS (namenode, 2 datanodes nos workers), YARN com 2 workers de 3 GB e 3 vcores cada, cliente Spark 3.5.6 com driver de 1 GB. Serving e app parados.
- Fase de serving (perfil `serving`: PostgreSQL 17 com 2 GB, MongoDB 8 com 3 GB e cache do WiredTiger de 1,5 GB): cluster parado. Os jobs locais (polars/pandas) rodam nesta fase, com um vigia de memória de 8 GB.
- O painel (`app`) fica parado durante as duas fases e é religado só no fim.

## Limitações

- O cache do sistema operacional não é limpo entre repetições (só `catalog.clearCache()` e app novo no Spark, `DISCARD ALL` no PostgreSQL e `planCacheClear` no MongoDB); a repetição 0 de cada configuração é descartada como aquecimento.
- O disco é um só e é compartilhado entre HDFS, PostgreSQL, MongoDB e os arquivos locais; o cluster tem dois "workers" no mesmo host, então não há rede real entre nós.
