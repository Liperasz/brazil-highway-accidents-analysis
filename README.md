# Acidentes em Rodovias Federais do Brasil

Projeto de Big Data (Etapa 1) que percorre o ciclo inicial de dados com os acidentes registrados pela PRF nas rodovias federais: coleta, análise exploratória, limpeza e visualização. A base cobre todas as UFs de 2007 a 2025 (7,4 milhões de linhas), com foco das análises no Paraná, e é integrada com a população e a tabela de municípios do IBGE.

As cinco etapas estão prontas: a proposta, a coleta (base bruta em Parquet, metadados e dicionário de dados), a análise exploratória, que termina com a lista priorizada de problemas de qualidade, a limpeza, que gera a base tratada e o log de decisões, e as visualizações com o relatório final (`reports/final_report.pdf`).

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

## Fontes

- PRF, Dados Abertos: https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dados-abertos-da-prf
- PRF, Dicionário de variáveis: https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dicionario-acidentes
- IBGE, SIDRA (tabelas 6579, 793, 1378 e 4709): https://apisidra.ibge.gov.br
- IBGE, API de localidades: https://servicodados.ibge.gov.br/api/docs/localidades
- IBGE, API de malhas: https://servicodados.ibge.gov.br/api/docs/malhas?versao=3
