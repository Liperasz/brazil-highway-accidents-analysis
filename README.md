# Acidentes em Rodovias Federais do Brasil

Projeto de Big Data (Etapa 1) que percorre o ciclo inicial de dados com os acidentes registrados pela PRF nas rodovias federais: coleta, análise exploratória, limpeza e visualização. A base cobre todas as UFs de 2007 a 2025 (7,4 milhões de linhas), com foco das análises no Paraná, e é integrada com a população e a tabela de municípios do IBGE.

A Parte 2 leva a mesma base, ampliada com as multas da PRF (99,7 milhões de linhas brutas), para um ambiente de Big Data (HDFS, Spark, PostgreSQL, MongoDB e painel Streamlit); veja a seção "Parte 2" abaixo. As cinco etapas da Parte 1 estão prontas: a proposta, a coleta (base bruta em Parquet, metadados e dicionário de dados), a análise exploratória, que termina com a lista priorizada de problemas de qualidade, a limpeza, que gera a base tratada e o log de decisões, e as visualizações com o relatório final (`reports/final_report.pdf`).

## Estrutura

```
data/
  bronze/          dados brutos em parquet (recriados pelos scripts, não vão pro repositório)
  silver/          base tratada: people (1 linha por pessoa), accidents (1 linha por acidente),
                   accident_causes (causas e tipos do 2017+) e population (2023 interpolado)
  gold/            taxas por 100 mil hab. por UF e por município e ano
notebooks/
  01_collection.ipynb   volume coletado e comparação CSV x Parquet
  02_eda.ipynb          análise exploratória e diagnóstico de qualidade
  03_cleaning.ipynb     roda a limpeza, mostra o log e confere a silver
  04_visualizations.ipynb   visualizações finais (salvas em reports/figures)
src/
  config.py             caminhos, anos e ids das fontes
  utils.py              retry, hash e metadados
  load.py               leitura da bronze (lazy) e visão por pessoa
  plot_style.py         paleta e estilo dos gráficos
  collect_prf.py        coleta dos acidentes da PRF
  collect_ibge.py       coleta da população, dos municípios e das malhas do IBGE
  mappings.py           harmonização das categorias e correção de municípios
  cleaning.py           etapas de limpeza (uma função por decisão do log)
  build_silver.py       gera a silver e a gold a partir da bronze
tests/                  testes das regras de limpeza (pytest)
reports/
  final_report.pdf          relatório final (contexto, fonte, qualidade, resultados, limitações)
  proposal.pdf              ficha da proposta (tema, fontes, recorte, perguntas, volume)
  data_dictionary.pdf       dicionário de dados em português
  collection_metadata.csv   metadados da coleta (gerado pelos scripts)
  quality_issues.csv        lista priorizada de problemas de qualidade (gerada pela EDA)
  cleaning_log.csv          log de limpeza: problema, decisão, justificativa e linhas afetadas
  cleaning_before_after_*.csv   ausentes e categorias antes e depois da limpeza
  figures/                  figuras geradas pelo notebook 04
  markdown/                 versão em markdown dos PDFs, com o mesmo texto
  source/                   json de cada relatório e os scripts que geram o PDF e o markdown
docs/                   enunciados das duas partes, spec e plano da Parte 2
docker/                 imagens (Hadoop + Spark, app Streamlit, unar) e scripts de inicialização dos bancos
docker-compose.yml      perfis cluster, serving e app
hdfs/                   ingest_bronze.py (CSV originais -> HDFS) e fsck_report.txt
spark/                  jobs PySpark: silver de acidentes e de multas, gold, consultas (queries.sql), export da gold
warehouse/              diagram.md, gold_dictionary.md, draw_diagram.py e sizes.csv (resultados das consultas ficam ignorados pelo git)
supabase/               schema.sql, consultas.sql, load_postgres.py e EXPLAIN (PostgreSQL local no lugar do Supabase)
mongodb/                modelo (model.md), pipelines.py, load_mongo.py e explain (MongoDB local no lugar do Atlas)
app/                    painel Streamlit (3 páginas, fonte PostgreSQL ou MongoDB)
benchmarks/             run_benchmarks.py, compare_results.py, resultados.csv e hardware.md
reports/
  integrated_report.pdf     relatório integrado das Partes 1 e 2
  decisions_part2.md        as 88 decisões da Parte 2
  cleaning_log_spark.csv    log de limpeza do Spark (acidentes e multas)
  quality_issues_fines.csv  problemas de qualidade das multas
  figures/p2_*.png          figuras da Parte 2; painel_*.png são capturas do painel
```

## Como reproduzir

Todo o projeto roda no ambiente conda `big-data`, com as versões fixadas no `requirements.txt`.

1. Criar e ativar o ambiente:

```bash
conda create -n big-data python=3.12
conda activate big-data
pip install -r requirements.txt
python -m ipykernel install --user --name big-data --display-name big-data
```

2. Coletar os dados (a partir da raiz do projeto):

```bash
python src/collect_prf.py
python src/collect_ibge.py
```

O `collect_prf.py` lê a página de dados abertos da PRF, encontra o link do Google Drive de cada ano, baixa os ZIPs (com até 5 tentativas em caso de erro), extrai os CSVs e grava o Parquet particionado por ano em `data/bronze/prf/`. Rodando de novo, ele só baixa o que mudou, já que confere o hash de cada arquivo no `data/bronze/prf/_manifest.json`. Para refazer tudo do zero basta utilizar `--force`, e também é possível rodar só uma parte com `--datasets all_causes` ou `--years 2024 2025`.

A coleta completa leva por volta de 2 minutos e ocupa cerca de 2,9 GB em disco (ZIP, CSV e Parquet), sendo que o Parquet sozinho tem 134 MB.

3. Gerar a base tratada (silver e gold) e o log de limpeza:

```bash
python src/build_silver.py
pytest
```

A limpeza lê a bronze um ano por vez, então usa pouca memória, e leva por volta de 30 segundos.

4. Rodar os notebooks, na ordem:

```bash
cd notebooks
jupyter nbconvert --to notebook --execute --inplace 01_collection.ipynb
jupyter nbconvert --to notebook --execute --inplace 02_eda.ipynb
jupyter nbconvert --to notebook --execute --inplace 03_cleaning.ipynb
jupyter nbconvert --to notebook --execute --inplace 04_visualizations.ipynb
```

A EDA lê a base em modo lazy do polars, ou seja, só os agregados vão para a memória. Ela leva por volta de 1 minuto e usa no máximo cerca de 6 GB de RAM.

Ou abrir no Jupyter/VS Code/PyCharm selecionando o kernel `big-data`.

5. Regerar os relatórios (precisa do LibreOffice, usado para converter o docx em PDF), a partir da raiz do projeto:

```bash
python reports/source/gerar_relatorio.py reports/source/final_report.json reports/final_report.docx --pdf
python reports/source/verificar_relatorio.py reports/final_report.pdf
python reports/source/to_md.py reports/source/final_report.json reports/markdown/final_report.md
```

O mesmo vale para `proposal.json` e `data_dictionary.json`. O arquivo .docx intermediário pode ser apagado depois.

## Parte 2

Mesma base em ambiente de Big Data, com a Parte 1 ampliada pelas multas da PRF (2007 a 2025, 92,2 milhões de linhas, de modo que a base chega a 99,7 milhões de linhas brutas). O fluxo é: fontes oficiais, `collect_prf.py`, HDFS Bronze (CSV originais), jobs Spark no YARN (Silver e Gold), carga completa no PostgreSQL e no MongoDB e painel Streamlit. A Gold é uma constelação com duas fatos (`fato_acidente_pessoa` e `fato_infracao`) e sete dimensões. Tudo roda local em Docker: PostgreSQL no lugar do Supabase, MongoDB no lugar do Atlas e Streamlit sem publicação (o relatório explica a substituição). O relatório integrado está em `reports/integrated_report.pdf` e as decisões em `reports/decisions_part2.md`.

### Requisitos

- Docker com Compose v2 e cerca de 14 GB de RAM livre (os perfis nunca sobem juntos) e cerca de 130 GB de disco livres (medido: 38 GB em `data/` e cerca de 80 GB em volumes do Docker).
- O ambiente conda `big-data` da Parte 1 (Python 3.12, versões fixadas no `requirements.txt`), que precisa ser criado antes (veja "Como reproduzir"). Os scripts do host (coleta, ingestão, cargas, benchmarks e notebooks do host) rodam nele.
- Imagens Docker: `prf-hadoop-spark` (Hadoop 3.4.1, Spark 3.5.6, Python 3.11 e Java 17, construída pelo próprio Compose), `postgres:17`, `mongo:8`, a imagem do app (construída pelo Compose) e `prf-unar` (`docker/unar/Dockerfile`, construída pelo `collect_prf.py` quando precisa extrair os RAR de 2007 a 2017).
- Copiar `.env.example` para `.env` e `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml`, trocando as senhas (os dois ficam fora do git).

### Perfis do Compose

| Perfil | Sobe | Limites de RAM | Usado para |
|---|---|---|---|
| `cluster` | namenode, resourcemanager, 2 workers, spark-client | cerca de 12 GB | ingestão, jobs Spark, consultas Spark e export da Gold |
| `serving` | PostgreSQL 17 e MongoDB 8 | 5 GB | cargas, conferência das consultas e consultas dos bancos |
| `app` | Streamlit | 512 MB | painel em http://localhost:8501 |

Os perfis `cluster` e `serving` nunca devem rodar juntos, pois os limites somam mais que os 14 GB da máquina. Antes de trocar de perfil, rode `docker compose --profile cluster down` (ou `serving`); os volumes e os dados são mantidos.

### Ordem de execução

Os comandos partem da raiz do projeto, com o ambiente `big-data` ativo. Os tempos foram medidos no notebook do projeto (Ryzen 5 7520U, 14 GiB de RAM, disco NVMe).

1. Coletar as multas e a Bronze local (o download depende da rede; ocupa dezenas de GB em `data/`):

```bash
python src/collect_prf.py --datasets fines
```

2. Subir o cluster e ingerir a Bronze no HDFS (`/datalake/bronze`), conferindo a replicação:

```bash
docker compose --profile cluster up -d --build
python hdfs/ingest_bronze.py            # só envia o que falta; também aceita --datasets fines
docker compose exec -T namenode hdfs fsck /datalake/bronze -files -blocks -locations > hdfs/fsck_report.txt
```

3. Jobs Spark no YARN, dentro do `spark-client` (cada comando completo, com `--py-files`, está no cabeçalho do script; abaixo, a forma resumida). O Derby embutido aceita uma sessão por vez, então não deixe o notebook 08 aberto durante os jobs:

```bash
SUBMIT="docker compose exec -T spark-client /opt/spark/bin/spark-submit --master yarn --num-executors 2 --executor-memory 1536m --executor-cores 2 --driver-memory 1g --conf spark.sql.shuffle.partitions=64"
PYF=src/mappings.py,src/config.py,src/cleaning.py,src/build_silver.py,spark/common.py,spark/cleaning_spark.py,spark/fines_rules.py
$SUBMIT --py-files $PYF spark/silver_accidents.py                                  # 9,6 min
$SUBMIT --py-files $PYF spark/silver_fines.py                                      # 36 min
$SUBMIT --py-files $PYF,spark/silver_fines.py,spark/silver_accidents.py spark/gold.py   # 3,9 min
$SUBMIT spark/run_queries.py                                                       # 10 consultas em warehouse/results
$SUBMIT spark/export_gold.py                                                       # gold em data/gold/part2 (Parquet zstd)
```

Os jobs escrevem `reports/cleaning_log_spark.csv`, `reports/spark_*_job.json` e `reports/spark_*_stages.csv`. Rode o `silver_fines.py` depois do `silver_accidents.py`, porque cada um preserva só as linhas do log do outro job.

4. Desligar o cluster e subir os bancos, carregando a Gold por inteiro:

```bash
docker compose --profile cluster down
docker compose --profile serving up -d
python supabase/load_postgres.py        # 2,7 min de COPY (92 milhões de multas) + 4,1 min de índices, FKs e views
python mongodb/load_mongo.py            # 11 min de documentos (3 processos) + cerca de 15 min de índices
python mongodb/agg_multas.py            # agregado de multas por UF, grupo e ano para o painel (76 s)
python supabase/run_queries_pg.py       # consultas no PostgreSQL e EXPLAIN ANALYZE em supabase/explain
python benchmarks/compare_results.py    # confere se Spark, PostgreSQL e MongoDB dão o mesmo resultado (10/10)
```

5. Benchmarks (cada experimento acrescenta linhas em `benchmarks/resultados.csv`; os de Spark precisam do perfil `cluster` e os dos bancos e os locais, do `serving`, como diz o cabeçalho de `benchmarks/run_benchmarks.py`):

```bash
python benchmarks/run_benchmarks.py --experiment E1 --only polars    # e demais experimentos E0 a E6
python benchmarks/run_benchmarks.py --check
```

6. Painel (com o perfil `serving` no ar):

```bash
docker compose --profile serving --profile app up -d
```

O painel abre em http://localhost:8501, com seletor de fonte (PostgreSQL ou MongoDB), filtros aplicados na consulta e o tempo de cada resposta.

7. Notebooks 05 a 10, em ordem. Os notebooks 05, 07 e 08 usam o catálogo e o HDFS e rodam dentro do `spark-client` com o perfil `cluster`; o 06, o 09 e o 10 rodam no host:

```bash
docker compose exec -T spark-client bash -c "cd notebooks && jupyter nbconvert --to notebook --execute --inplace 05_ingestion_hdfs.ipynb"   # idem 07 e 08
cd notebooks
jupyter nbconvert --to notebook --execute --inplace 06_eda_fines.ipynb   # idem 09 e 10_visualizations_part2.ipynb
```

8. Testes e relatório:

```bash
pytest                 # testes sem banco
pytest -m db           # com o perfil serving no ar
python reports/source/gerar_relatorio.py reports/source/integrated_report.json reports/integrated_report.docx --pdf
python reports/source/verificar_relatorio.py reports/integrated_report.pdf
python reports/source/to_md.py reports/source/integrated_report.json reports/markdown/integrated_report.md
```

Os testes do Spark (`tests/test_cleaning_spark.py`, `test_fines_spark.py` e `test_gold.py`) precisam do pyspark e rodam com `docker compose exec spark-client pytest`; no host eles são pulados.

### Ambiente (detalhes)

A Parte 2 roda em Docker Compose (Docker 29, Compose v5), com três perfis. Todas as portas ficam presas em `127.0.0.1`. Copie `.env.example` para `.env` e troque as senhas antes de subir.

```bash
docker compose --profile cluster up -d --build     # HDFS + YARN + spark-client
docker compose --profile serving up -d             # PostgreSQL + MongoDB
docker compose --profile app up -d --build         # Streamlit em http://localhost:8501
```

| Serviço | Perfil | Versão | RAM | Porta |
|---|---|---|---|---|
| namenode (HDFS, `dfs.replication=2`) | cluster | Hadoop 3.4.1 | 1,5 GB | 9870 (UI) |
| resourcemanager (YARN) | cluster | Hadoop 3.4.1 | 1,5 GB | 8088 (UI) |
| worker1, worker2 (datanode + nodemanager, 3 GB e 3 vcores cada para o YARN) | cluster | Hadoop 3.4.1 | 3,5 GB cada | - |
| spark-client (repo em `/workspace`, Derby no volume `spark-metastore`) | cluster | Spark 3.5.6, Python 3.11, Java 17 | 2 GB | 4040 |
| postgres (banco `prf`, schema `dw`, papel somente leitura `painel`) | serving | PostgreSQL 17 | 2 GB | 5432 |
| mongo (banco `dw_acidentes_prf`, usuários `carga` e `painel`) | serving | MongoDB 8 (cache WiredTiger 1,5 GB) | 3 GB | 27017 |
| app | app | Python 3.11 + Streamlit | 512 MB | 8501 |

Os nós Hadoop e o spark-client usam a mesma imagem (`docker/spark-client/Dockerfile`), porque o Python do driver precisa existir também nos executores. O `data/` do repositório fica montado somente leitura em `/data` no namenode, para o `hdfs dfs -put`. A configuração do Hadoop está em `docker/hadoop/config`. Total do perfil cluster: cerca de 12 GB de limite de RAM, então o perfil serving só deve subir depois de `docker compose --profile cluster down`.

Teste rápido do cluster: `docker compose exec spark-client spark-submit --master yarn --num-executors 2 /opt/spark/examples/src/main/python/pi.py 20`.

## Fontes

- PRF, Dados Abertos: https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dados-abertos-da-prf
- PRF, Dicionário de variáveis: https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dicionario-acidentes
- IBGE, SIDRA (tabelas 6579, 793, 1378 e 4709): https://apisidra.ibge.gov.br
- IBGE, API de localidades: https://servicodados.ibge.gov.br/api/docs/localidades
- IBGE, API de malhas: https://servicodados.ibge.gov.br/api/docs/malhas?versao=3
