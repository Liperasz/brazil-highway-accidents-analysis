# Acidentes em Rodovias Federais do Brasil

Projeto de Big Data (Etapa 1) que percorre o ciclo inicial de dados com os acidentes registrados pela PRF nas rodovias federais: coleta, análise exploratória, limpeza e visualização. A base cobre todas as UFs de 2007 a 2025 (7,4 milhões de linhas), com foco das análises no Paraná, e é integrada com a população e a tabela de municípios do IBGE.

Até agora estão prontas as três primeiras etapas, ou seja, a proposta, a coleta (base bruta em Parquet, metadados e dicionário de dados) e a análise exploratória, que termina com a lista priorizada de problemas de qualidade.

## Estrutura

```
data/
  bronze/          dados brutos em parquet (recriados pelos scripts, não vão pro repositório)
  silver/          base tratada (próxima etapa)
  gold/            agregações para as análises (próxima etapa)
notebooks/
  01_collection.ipynb   volume coletado e comparação CSV x Parquet
  02_eda.ipynb          análise exploratória e diagnóstico de qualidade
src/
  config.py             caminhos, anos e ids das fontes
  utils.py              retry, hash e metadados
  load.py               leitura da bronze (lazy) e visão por pessoa
  plot_style.py         paleta e estilo dos gráficos
  collect_prf.py        coleta dos acidentes da PRF
  collect_ibge.py       coleta da população e dos municípios do IBGE
reports/
  proposal.pdf              ficha da proposta (tema, fontes, recorte, perguntas, volume)
  data_dictionary.pdf       dicionário de dados em português
  collection_metadata.csv   metadados da coleta (gerado pelos scripts)
  quality_issues.csv        lista priorizada de problemas de qualidade (gerada pela EDA)
  markdown/                 versão em markdown dos PDFs, com o mesmo texto
docs/                   enunciado do trabalho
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

3. Rodar os notebooks, na ordem:

```bash
cd notebooks
jupyter nbconvert --to notebook --execute --inplace 01_collection.ipynb
jupyter nbconvert --to notebook --execute --inplace 02_eda.ipynb
```

A EDA lê a base em modo lazy do polars, ou seja, só os agregados vão para a memória. Ela leva por volta de 1 minuto e usa no máximo cerca de 6 GB de RAM.

Ou abrir no Jupyter/VS Code/PyCharm selecionando o kernel `big-data`.

## Fontes

- PRF, Dados Abertos: https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dados-abertos-da-prf
- PRF, Dicionário de variáveis: https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dicionario-acidentes
- IBGE, SIDRA (tabelas 6579, 793, 1378 e 4709): https://apisidra.ibge.gov.br
- IBGE, API de localidades: https://servicodados.ibge.gov.br/api/docs/localidades
