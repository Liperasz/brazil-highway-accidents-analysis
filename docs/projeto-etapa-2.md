# Descrição do Projeto - Parte 2

Levar a mesma base da Parte 1 para um ambiente de Big Data: armazenar no HDFS, processar com Spark, organizar em camadas Bronze, Silver e Gold, modelar como data warehouse, publicar a Gold no Supabase (PostgreSQL) e no MongoDB Atlas (documentos), consumir num painel Streamlit e comparar o desempenho das tecnologias com testes controlados.

**Pergunta central:** para esta base e estas consultas, quando vale a pena usar processamento distribuído, e qual modelo de armazenamento, relacional ou de documentos, serve melhor ao consumo analítico?

**Requisito de volume:** a base usada na Parte 2 deve ter **no mínimo 50 milhões de linhas** (somando anos, UFs ou fontes complementares).

---

## Arquitetura

**Fluxo:** fonte oficial → script de ingestão → HDFS Bronze → job Spark de limpeza → HDFS Silver → job Spark de modelagem → Gold (data warehouse) → carga no Supabase e no MongoDB Atlas → painel Streamlit.

| Camada | Conteúdo | Formato e local | Regras |
| :--- | :--- | :--- | :--- |
| **Bronze** | Dados brutos exatamente como vieram da fonte | Arquivos originais em `/datalake/bronze/<tema>/ano=AAAA/` | Nunca alterar; acrescentar data de ingestão e arquivo de origem |
| **Silver** | Dados limpos, tipados, padronizados e integrados | Parquet particionado (ex.: por ano e UF) em `/datalake/silver/` | Aplicar todas as decisões do log de limpeza da Parte 1 |
| **Gold** | Modelo dimensional e agregações prontas para consumo | Tabelas Parquet ou Hive/Spark SQL em `/datalake/gold/` | Esquema estrela documentado; métricas de negócio definidas |
| **Serviço (relacional)** | Esquema estrela da Gold e tabelas agregadas | Supabase (PostgreSQL), esquema `dw` | Chaves primárias e estrangeiras, índices, acesso somente leitura para o painel |
| **Serviço (documentos)** | Gold desnormalizada e coleções de agregados | MongoDB Atlas, banco `dw_<tema>` | Modelo de documentos justificado (embutir × referenciar), índices compostos |

* O data warehouse pode ficar na Gold (recomendado) ou ser montado sobre a Silver com tabelas externas no Hive Metastore/Spark SQL. Justificar a escolha no relatório.
* **Limites dos planos gratuitos:** Supabase Free tem 500 MB e pausa o projeto após 7 dias sem uso; MongoDB Atlas M0 tem 512 MB (dados + índices). Por isso a camada de serviço recebe as dimensões completas, as tabelas agregadas e **um recorte da tabela fato** (ex.: últimos anos, algumas UFs ou amostra estratificada). O recorte deve ser **o mesmo nos dois bancos** e justificado no relatório. Meta: no máximo ~400 MB em cada serviço.
* Pastas novas no repositório: `spark/`, `hdfs/`, `warehouse/`, `supabase/`, `mongodb/`, `app/`, `benchmarks/`.

---

## 1. Ambiente e ingestão (Bronze)

1. Montar Hadoop (HDFS + YARN) e Spark, em Docker Compose (sugestão) ou cluster gerenciado (Dataproc, EMR, HDInsight).
2. Documentar a configuração: número de nós, memória e núcleos por nó, versões de Hadoop, Spark e Java.
3. Adaptar o script de coleta da Parte 1 para gravar os dados brutos no HDFS, organizados por ano.
4. Verificar replicação e distribuição dos blocos com `hdfs fsck`; registrar tamanho total e número de blocos.
5. Ampliar o volume até atingir os 50 milhões de linhas, se necessário.
6. Criar as contas no Supabase e no MongoDB Atlas logo no início, para resolver cedo problemas de acesso e de rede.

## 2. Processamento Spark (Silver)

1. Ler a Bronze com schema explícito (`StructType`) e comparar o tempo com a inferência automática.
2. Reimplementar em PySpark todas as regras do log de limpeza da Parte 1 (tipagem, decodificação, ausentes, duplicados, outliers, variáveis derivadas).
3. Integrar a segunda fonte (população do IBGE) via join e avaliar o uso de broadcast join para tabelas pequenas.
4. Ter pelo menos uma transformação com Spark SQL, uma com a DataFrame API e uma função de janela (ex.: média móvel, ranking por UF).
5. Gravar a Silver em Parquet particionado e justificar a chave de partição (cardinalidade, consultas mais frequentes).
6. Validar a Silver: linhas por partição, nulos por coluna e totais comparados com a base tratada da Parte 1 (os números devem bater).
7. Analisar o plano de execução (`explain()`) e a Spark UI de pelo menos um job, identificando os estágios.

## 3. Data warehouse (Gold)

1. Definir o processo de negócio e a granularidade da tabela fato.
2. Esquema estrela com uma fato e **pelo menos 4 dimensões**, obrigatoriamente uma de tempo e uma geográfica (município/UF/região).
3. Chaves substitutas nas dimensões; medidas da fato definidas (aditivas e não aditivas).
4. Registrar as tabelas no catálogo (Hive Metastore ou `spark.catalog`) para consulta via SQL.
5. **Pelo menos 3** tabelas agregadas ou visões materializadas para os indicadores principais (ex.: taxa mensal por UF).
6. **10 consultas analíticas em SQL** sobre a Gold, respondendo às perguntas da Parte 1 e a novas perguntas. São as mesmas consultas usadas no Supabase, no MongoDB e nos testes de desempenho.
7. Diagrama do modelo dimensional (draw.io, dbdiagram.io ou similar) e dicionário da Gold.

## 4. Bancos em nuvem

### Supabase (PostgreSQL)

1. String de conexão (de preferência a do pooler) em `.env` ou `.streamlit/secrets.toml`.
2. DDL do esquema estrela em `supabase/schema.sql`, no esquema `dw`: chave substituta como PK nas dimensões, FKs na fato, tipos adequados (`smallint`, `integer`, `numeric`, `date`).
3. Índices nas FKs da fato e nas colunas mais filtradas (ex.: `ano`, `uf`).
4. Carregar dimensões primeiro, depois a fato, via Spark JDBC (`df.write.jdbc` com `batchsize` ajustado) ou `COPY` com `psycopg`. Registrar o tempo de carga.
5. Agregados equivalentes aos da Gold (`CREATE MATERIALIZED VIEW` ou tabelas).
6. As 10 consultas portadas em `supabase/consultas.sql`, com `EXPLAIN ANALYZE` em pelo menos 3.
7. Painel acessando com usuário somente leitura (ou RLS com política só de `SELECT`, se usar a API).
8. Tamanho ocupado (`pg_database_size`, `pg_total_relation_size`) registrado no relatório.

### MongoDB Atlas

1. Cluster M0, um usuário somente leitura (painel) e outro com escrita (carga), lista de IPs configurada.
2. Modelo de documentos: no mínimo uma coleção de fatos desnormalizada com as dimensões embutidas (ex.: `{tempo: {ano, mes}, local: {municipio, uf, regiao}, ...}`) e uma coleção de agregados. Justificar o que foi embutido e o que foi referenciado.
3. Carga com `pymongo` (`insert_many` em lotes) ou MongoDB Spark Connector, registrando o tempo.
4. Índices simples e compostos alinhados aos filtros (ex.: `{"tempo.ano": 1, "local.uf": 1}`), com uso verificado via `explain()`.
5. **Pelo menos 6 das 10 consultas** como pipelines de agregação (`$match`, `$group`, `$project`, `$sort`, `$lookup`) em `mongodb/pipelines.py`.
6. Resultados iguais aos do Supabase e do Spark SQL para o mesmo recorte.
7. Tamanho ocupado (`db.stats()`: dados + índices) registrado no relatório.

### Comparação dos modelos

Tabela comparando Spark SQL (Gold no HDFS), Supabase e MongoDB Atlas em: modelagem, linguagem de consulta, facilidade de escrever as 10 consultas, tamanho ocupado, tempo de carga e limitações. Os tempos de consulta ficam para os testes de desempenho.

## 5. Testes de desempenho

Comparar as tecnologias das duas partes (ex.: pandas/polars × PySpark, Silver × Gold, Spark SQL × Supabase × MongoDB) variando fração dos dados e número de executores.

**Protocolo:**

1. Pelo menos 5 execuções por configuração; reportar mediana e desvio-padrão. Descartar a primeira (aquecimento) ou analisá-la à parte como execução "fria".
2. Medir tempo total (`time.perf_counter`), memória máxima, CPU, tamanho em disco e, no Spark, número de tarefas e volume de shuffle (Spark UI ou event log).
3. No Spark, forçar a execução com uma ação (`count()`, `write`), já que as transformações são lazy.
4. Limpar caches entre execuções (quando o teste não for sobre cache) e registrar o hardware de cada teste.
5. No Supabase e no MongoDB, medir a latência de rede separadamente (`SELECT 1` e `ping`) e usar o tempo do servidor (`EXPLAIN ANALYZE`, `explain("executionStats")`) para comparar só o processamento.
6. Rodar os testes nos serviços gratuitos sempre no mesmo período do dia e registrar a região de cada um.
7. Falhas (falta de memória, limite de 30 min, cota excedida) entram como resultado.
8. Tudo em um único `benchmarks/resultados.csv`, uma linha por execução.

**Colunas mínimas de `resultados.csv`** (valores ilustrativos):

| Experimento | Tecnologia | Formato | Fração_dados | Executores | Repetição | Tempo_s |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| E1 | pyspark_cluster | parquet | 0.50 | 4 | 3 | 41.8 |
| E1 | pandas | parquet | 0.50 | 1 | 3 | falha_memoria |
| E9 | supabase | postgres | recorte | – | 2 | 0.37 |
| E9 | mongodb_atlas | documento | recorte | – | 2 | 0.52 |

Colunas adicionais recomendadas: `consulta`, `memoria_mb`, `shuffle_mb`, `linhas_resultado`, `latencia_rede_ms`, `tempo_servidor_ms`, `observacao`.

## 6. Visualizações e painel Streamlit

As visualizações partem da Gold e seguem as boas práticas da Parte 1 (título com a conclusão, eixos com unidade, fonte no rodapé, paleta acessível).

* **Analíticas (mínimo 6):** perguntas novas que só a base ampliada responde (séries mais longas, mais UFs, cruzamentos com a segunda fonte), incluindo **um mapa coroplético com taxas** e **uma visualização interativa**.
* **Desempenho (mínimo 4):** tempo por tecnologia e tamanho dos dados (escala log), speedup × número de executores, tamanho em disco por formato, consultas Silver × Gold e Spark SQL × Supabase × MongoDB Atlas.

**Painel** em `app/streamlit_app.py`, publicado (Streamlit Community Cloud ou Ngrok):

1. Seletor na barra lateral para escolher a fonte (Supabase ou MongoDB Atlas); os números devem ser iguais nas duas.
2. Pelo menos 3 filtros (ex.: período, UF/região, uma categoria do tema) aplicados **na consulta ao banco**, não depois de trazer os dados.
3. Pelo menos 3 páginas ou abas: visão geral com indicadores (`st.metric`), análises (com o mapa) e desempenho (gráficos de `benchmarks/resultados.csv`).
4. Tempo de resposta de cada consulta e fonte usada exibidos na tela.
5. `st.cache_data` (com `ttl`) e conexões reutilizadas com `st.cache_resource`.
6. Credenciais lidas de `st.secrets`; `.env` e `secrets.toml` no `.gitignore`.

---

## Entregáveis

| Item | Conteúdo exigido |
| :--- | :--- |
| **Notebooks** | Sequência numerada (ex.: `01_ingestao`, `02_silver`, `03_gold`, `04_supabase_mongodb`, `05_benchmarks`, `06_visualizacoes`) que roda do início ao fim sem erro, com markdown explicando cada passo. Incluir a Parte 1 revisada. |
| **Relatório** | Integrado das Partes 1 e 2, no máximo 20 páginas (sem anexos). |
| **Painel Streamlit** | Link do app publicado e código em `app/`, com `requirements.txt`. |
| **Apresentação** | Slides para 15 minutos cobrindo as Partes 1 e 2, com demonstração ao vivo do painel (abrir na véspera, pois o Supabase pausa após 7 dias sem uso, e ter capturas de tela de reserva). |
| **Repositório** | Scripts de ingestão, carga e benchmark; `docker-compose.yml` ou instruções do cluster; diagrama do modelo dimensional; `supabase/schema.sql`; `supabase/consultas.sql`; `mongodb/pipelines.py`; `.env.example` (sem credenciais reais); `benchmarks/resultados.csv`; README explicando como subir o ambiente e rodar tudo, do download à Gold, à carga nos bancos e ao painel. |

## Estrutura do relatório

1. Resumo (até meia página): problema, base, arquitetura e as três principais conclusões.
2. Contexto e perguntas de pesquisa.
3. Parte 1 resumida: fonte, volume, principais problemas de qualidade, decisões de limpeza e achados da EDA.
4. Arquitetura da Parte 2: ambiente, configuração do cluster, camadas Bronze, Silver, Gold e camada de serviço.
5. Modelo dimensional: diagrama, dimensões, medidas e consultas analíticas.
6. Camada de serviço: recorte carregado e justificativa, esquema no Supabase, modelo de documentos no MongoDB, comparação relacional × documentos.
7. Resultados analíticos com visualizações e capturas de tela do painel.
8. Testes de desempenho: plano, resultados, gráficos e interpretação de cada experimento.
9. Discussão: qual tecnologia usar para esta base e por quê; custo × benefício do processamento distribuído, do data warehouse e de cada banco em nuvem.
10. Limitações (incluindo as dos planos gratuitos) e trabalhos futuros.
11. Referências e fontes de dados.
