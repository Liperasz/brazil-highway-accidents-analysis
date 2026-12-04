# Acidentes e Fiscalização em Rodovias Federais do Brasil em Ambiente de Big Data (2007 a 2025)

Felipe Fonseca

## 1. Resumo

O trabalho investiga se o processamento distribuído e os bancos de dados de serviço se justificam para uma base de acidentes e multas da Polícia Rodoviária Federal (PRF) nas rodovias federais, de 2007 a 2025, com destaque para o Paraná. A base reúne 7,44 milhões de linhas de acidentes e 92,2 milhões de multas, ou seja, 99,7 milhões de linhas brutas, além da população do Instituto Brasileiro de Geografia e Estatística (IBGE).

A arquitetura segue o modelo medalhão: os arquivos originais ficam em um HDFS com um nó mestre e dois workers em contêineres Docker, todos no mesmo computador, o Spark 3.5.6 sobre YARN gera as camadas Silver e Gold, e a Gold, uma constelação com duas tabelas fato e sete dimensões, é carregada em um PostgreSQL e em um MongoDB locais, que alimentam um painel Streamlit. As três principais conclusões são:

- Em um único computador o processamento distribuído não compensou: o polars limpou os acidentes em 18,7 s contra 575,7 s do PySpark, e dobrar os executores trouxe ganho de apenas 1,28 vez, de modo que o Spark só se justifica pelo volume que excede a memória do pandas e pela possibilidade de crescer para mais máquinas;
- O PostgreSQL atendeu melhor ao consumo analítico que o MongoDB: com resultados idênticos nas 10 consultas, foi até 21 vezes mais rápido nas varreduras completas e ocupou 8,2 GB contra 11,8 GB, enquanto os dois empataram nos agregados pré-calculados, que respondem em milissegundos;
- Os trechos mais fiscalizados registram 17 vezes mais mortes por ano que os menos fiscalizados, e as UFs com mais multas de velocidade por habitante não têm menos mortes, o que indica que a fiscalização acompanha o tráfego e que a base não permite inferir causalidade.

## 2. Contexto e Perguntas de Pesquisa

A Parte 1 percorreu a coleta, a análise exploratória, a limpeza e a visualização dos acidentes da PRF, uma base de 7,44 milhões de linhas que cabe na memória de um computador pessoal (134 MB em Parquet). A Parte 2 leva a mesma base para um ambiente de Big Data e responde à pergunta central: para essa base e essas consultas, quando vale a pena usar processamento distribuído, e qual modelo de armazenamento, relacional ou de documentos, serve melhor ao consumo analítico?

O enunciado exige no mínimo 50 milhões de linhas. Como os acidentes somam 7,44 milhões, foram adicionadas as multas aplicadas pela PRF de 2007 a 2025, da mesma fonte de dados abertos e com a mesma granularidade geográfica (UF, BR, km, município e data). As multas formam uma segunda tabela fato e permitem uma pergunta nova, a relação entre fiscalização e acidentes. O foco é nacional, com destaque para o Paraná, em continuidade com a Parte 1. Além das cinco perguntas da Parte 1, foram formuladas:

- Evolução conjunta: como mortes e multas evoluíram no Brasil de 2007 a 2025;
- Fiscalização e mortes: trechos com mais multas registram menos mortes, e UFs com mais multas de velocidade por habitante têm menos mortes;
- Processamento: a partir de que volume o PySpark supera o polars e o pandas, e quanto o aumento de executores ajuda;
- Armazenamento: Spark SQL, PostgreSQL e MongoDB devolvem o mesmo resultado nas 10 consultas, e qual é mais rápido e ocupa menos espaço.

## 3. Parte 1 Resumida

Foram usados dois conjuntos da PRF, por causa da troca de sistema em 2017: o BAT, de 2017 a 2025, com todas as causas e tipos (4,07 milhões de linhas), e o BR-Brasil, de 2007 a 2016, agrupado por pessoa (3,37 milhões). Com a população, os municípios e as malhas do IBGE, a coleta soma 7,44 milhões de linhas e 19 anos. O Parquet particionado por ano reduziu o tamanho em cerca de 95%, de 2,5 GB de CSV para 134 MB.

A análise exploratória levantou 14 problemas de qualidade, cada um com uma decisão registrada no log de limpeza. As principais foram reduzir o BAT, que repete cada pessoa por causa e tipo, à causa principal e ao primeiro tipo (2.416.398 linhas afetadas), mapear o vocabulário do sistema antigo para o do BAT em 13 grupos de causa, converter para nulo os ausentes escritos de várias formas, unificar datas em três formatos e remover pessoas repetidas. A silver resultante tem 4,88 milhões de pessoas e 2,20 milhões de acidentes, e serve de referência numérica para validar a silver do Spark.

Entre os achados, o Mato Grosso tem a maior taxa de mortes nas BRs de 2017 a 2025 (6,5 por 100 mil habitantes) e o Paraná ocupa a 6ª posição (4,8), acima do Sul, do Sudeste e do Brasil desde 2010. A colisão frontal é o tipo mais letal (37,9 mortos a cada 100 acidentes), a letalidade chega a 10,8 na madrugada do fim de semana, e as mortes caíram de 8,7 mil em 2011 para 5,3 mil em 2018, voltando a 6,0 mil em 2025. As limitações da Parte 1, como o sub-registro no início da série e a chave do acidente ser a combinação de sistema e id, continuam valendo na Parte 2.

## 4. Arquitetura da Parte 2

### 4.1 Substituições em Relação ao Enunciado

O fluxo é: fonte oficial, script de ingestão, HDFS Bronze, job Spark de limpeza, HDFS Silver, job Spark de modelagem, Gold, carga nos bancos e painel. Quatro pontos diferem do previsto no enunciado, todos decididos no início da execução e registrados no arquivo reports/part2/decisions_part2.md, que reúne as 89 decisões da Parte 2.

| Item | Previsto | Realizado | Consequência |
|---|---|---|---|
| Banco relacional | Supabase (PostgreSQL) | PostgreSQL 17 local em Docker, schema dw | Sem limite de 500 MB, sem pausa e sem latência de rede |
| Banco de documentos | MongoDB Atlas M0 | MongoDB 8 local em Docker | Sem limite de 512 MB e sem latência de rede |
| Painel | Streamlit publicado | Streamlit só local, em http://localhost:8501 | A demonstração depende da máquina local |
| Camada de serviço | Recorte da fato de cerca de 400 MB | Carga completa das duas fatos nos dois bancos | 8,2 GB e 11,8 GB; tempo de carga e de consulta sobre 97 milhões de linhas |
| Catálogo | Hive Metastore | spark.catalog com Derby embutido | Aceita uma sessão por vez, e economiza memória |

Tabela 1 - Substituições em relação ao enunciado

A carga completa foi escolhida porque, sem os limites dos planos gratuitos, não havia motivo para descartar dados, e porque o tempo de carga e o tamanho ocupado se tornam resultados do trabalho. O custo é a memória: a máquina tem 14 GiB, então os perfis do Docker Compose nunca sobem juntos. Outra consequência é que os bancos locais não têm latência de rede, de modo que a comparação usa o tempo do servidor e o tempo total do cliente, sem a parcela de rede que os serviços em nuvem acrescentariam.

### 4.2 Ambiente e Configuração do Cluster

Todos os experimentos rodaram em um notebook com AMD Ryzen 5 7520U (4 núcleos, 8 threads), 14 GiB de RAM, disco NVMe de 954 GB e Void Linux, com Docker 29. O cluster tem 1 master e 2 workers no mesmo host, HDFS com replicação 2 e Spark sobre YARN. Os containers Hadoop e o cliente Spark usam uma imagem única (Python 3.11, Java 17, Hadoop 3.4.1 e Spark 3.5.6), porque o driver e os executores precisam do mesmo Python. O código Spark fica em arquivos spark/*.py executados com spark-submit, e os notebooks apenas chamam os jobs e mostram os resultados.

| Serviço | Perfil | Versão | Memória |
|---|---|---|---|
| namenode (HDFS) | cluster | Hadoop 3.4.1 | 1,5 GB |
| resourcemanager (YARN) | cluster | Hadoop 3.4.1 | 1,5 GB |
| worker1 e worker2 (datanode e nodemanager, 3 GB e 3 vcores para o YARN) | cluster | Hadoop 3.4.1 | 3,5 GB cada |
| spark-client (driver, Derby no volume spark-metastore) | cluster | Spark 3.5.6 | 2 GB |
| postgres (banco prf, schema dw) | serving | PostgreSQL 17 | 2 GB |
| mongo (banco dw_acidentes_prf, cache WiredTiger de 1,5 GB) | serving | MongoDB 8 | 3 GB |
| app | app | Python 3.11 e Streamlit | 512 MB |

Tabela 2 - Serviços do Docker Compose e limites de memória

Os jobs do Spark usaram 2 executores com 1536 MB e 2 núcleos cada, e 64 partições de shuffle. O perfil cluster soma cerca de 12 GB de limites, por isso o perfil serving só sobe depois que o cluster é desligado, e o painel fica parado durante os testes.

### 4.3 Bronze

Os CSV originais foram baixados por src/collect_prf.py, que detecta o formato pelos bytes iniciais, já que a fonte entrega RAR de 2007 a 2017 e zip a partir de 2018. O RAR é extraído com unar em um container, porque o 7-Zip do sistema não suporta o método de compressão desses arquivos, e a falha em um ano não interrompe os demais. A coleta registrou 92.215.588 multas, e todos os anos ficaram dentro de 0,05% do Anuário da PRF, exceto 2023 (2,0% a mais) e 2024 (8,2% a menos), em que falta o mês de junho.

A ingestão (hdfs/ingest_bronze.py) copia os CSV sem alteração para /datalake/bronze/prf/<conjunto>/ano=AAAA/ e grava o arquivo _ingestao.csv com data, arquivo de origem, tamanho e hash. O comando hdfs fsck indica sistema HEALTHY, com 202 arquivos, 247 blocos e 23,4 GB, replicação média de 2,0 e nenhum bloco faltante, corrompido ou sub-replicado. Os arquivos com mais de 128 MB ocupam mais de um bloco, como os acidentes a partir de 2020, e os blocos ficam distribuídos entre os dois datanodes.

### 4.4 Silver

A silver é gravada em Parquet particionado por ano (19 partições). A chave ano foi preferida a ano e UF porque todas as consultas filtram ou agrupam por ano, enquanto a combinação geraria 513 partições pequenas. A leitura usa schema explícito (StructType, tudo texto), com mediana de 3,53 s contra 5,59 s da inferência automática (ano de 2024, 5 repetições), já que a tipagem é uma decisão da limpeza e não do leitor.

Todas as regras do log da Parte 1 foram reimplementadas em PySpark (spark/cleaning_spark.py), com junção por broadcast da tabela de municípios do IBGE, agregação por acidente em Spark SQL, função de janela para manter a primeira ocorrência (row_number por ano, id e pesid) e para interpolar a população de 2023. O índice de linha criado na leitura garante que o resultado não varie entre execuções. A validação contra a silver da Parte 1 fez 1.820 comparações (linhas, soma de mortos e nulos por coluna, ano e tabela), e todas tiveram diferença zero. O job de acidentes levou 579 s (276 estágios, 2.739 tarefas e cerca de 2,9 GB de shuffle) e o das multas 2.162 s, ou 36 minutos (334 estágios e 5,7 GB de shuffle). A silver das multas tem 92.215.555 linhas, 33 a menos que a bronze, todas removidas pela regra de duplicadas.

As multas exigiram decisões novas, registradas em reports/data_quality/cleaning_log_spark.csv e em reports/data_quality/quality_issues_fines.csv (13 problemas). A Tabela 3 resume as principais.

| Problema | Decisão | Linhas afetadas |
|---|---|---|
| 49 grafias de cabeçalho para 26 colunas, em 7 layouts | Mapa para nomes canônicos; coluna ausente vira nula; layout lido por arquivo | 92.215.588 |
| especie é a categoria do CTB, e o tipo do veículo só existe de 2022 em diante | veiculo_grupo vem do tipo e fica nulo de 2007 a 2021 | 63.219.086 |
| Enquadramento em dois formatos desde ago/2024 (218 I e art. 218, I) | Regex que aceita os dois; sem ela cerca de 40% iria para Demais | 9.695.903 |
| Hora ausente até 2014 e só inteira a partir de 2019 | hora de 0 a 23, nula quando ausente | 67.841.695 |
| Linhas repetidas com mesmo auto, código e enquadramento | Removida a repetição, mantida a primeira | 33 |
| Linhas idênticas sem número do auto (2007 a 2018) | Mantidas e só registradas, pois não é possível separar repetição de multas iguais de um radar | 16,8 milhões |
| BR acima de 500 ou 0 e km acima de 1500 | Viram nulo; trecho é o km arredondado a cada 10 km | 4.062 |
| Município sem par no IBGE | Correções de nome; sem par fica com código nulo | 231.066 (amostra) |
| Junho de 2024 ausente e 2023 com 2% a mais | Mantidos e medidos no log como diferença para o Anuário | 773.927 faltantes |

Tabela 3 - Principais decisões de limpeza das multas

### 4.5 Gold e Camada de Serviço

A Gold é gerada por spark/gold.py em 233 s (99 estágios, 18 MB de shuffle, pois as junções com as dimensões usam broadcast), ocupa 706 MB e é registrada no database dw do catálogo, o que permite consultar por SQL. As consultas rodam no Spark e são as mesmas portadas para o PostgreSQL e o MongoDB. O job spark/export_gold.py grava a Gold em Parquet local (608,6 MB em zstd), e as cargas dos bancos leem esse export, o que permite desligar o cluster durante elas.

## 5. Modelo Dimensional

### 5.1 Processos de Negócio e Granularidade

O modelo é uma constelação de fatos com dois processos de negócio que compartilham tempo e lugar: o sinistro (fato_acidente_pessoa, uma linha por pessoa envolvida em um acidente, 4.878.875 linhas) e a fiscalização (fato_infracao, uma linha por multa, 92.215.555 linhas). Não existe identificador que ligue uma multa a um acidente, então a relação entre as duas fatos é feita por dimensões conformadas, ou seja, por lugar e tempo.

![Figura 1 - Constelação de fatos do gold, com as dimensões compartilhadas e exclusivas](../figures/part2/p2_diagrama_estrela.png)

Figura 1 - Constelação de fatos do gold, com as dimensões compartilhadas e exclusivas

### 5.2 Dimensões e Medidas

| Dimensão | Granularidade | Usada por |
|---|---|---|
| dim_tempo | Um dia, de 2007-01-01 a 2025-12-31 (6.941 linhas com o membro -1) | As duas fatos |
| dim_local | Um município do IBGE, mais um membro por UF para município desconhecido | As duas fatos |
| dim_trecho | Faixa de 10 km de uma BR em uma UF | As duas fatos |
| dim_veiculo | Grupo do veículo (7 grupos) | As duas fatos |
| dim_causa | Combinação de causa e tipo de acidente | Acidentes |
| dim_perfil | Tipo de envolvido, faixa etária e sexo (dimensão lixo) | Acidentes |
| dim_infracao | Enquadramento do CTB, descrição e grupo (Velocidade, Capacete, Alcoolemia e outros) | Multas |

Tabela 4 - Dimensões do gold

As chaves substitutas são determinísticas (dense_rank sobre a chave natural) e cada dimensão tem um membro de chave negativa, “não informado”, de modo que nenhuma linha das fatos é descartada por chave ausente e os totais coincidem com os da Silver. As medidas aditivas são morto, ferido_grave, ferido_leve, ileso e qtd; as não aditivas são idade, hora, excesso_verificado e medicao_considerada. Taxas e letalidade são sempre calculadas como razão de somas na consulta, nunca somadas. Há ainda três agregados, calculados a partir da Silver para preservar a UF mesmo quando o município é desconhecido: agg_uf_mes (6.156 linhas), agg_trecho_ano (121.133) e agg_municipio_ano (39.665), com taxas por 100 mil habitantes.

### 5.3 Consultas Analíticas

| Consulta | Pergunta | Linhas |
|---|---|---|
| q01 | Mortos por ano no Brasil | 19 |
| q02 | Taxa de mortos por 100 mil habitantes por UF em 2025 | 27 |
| q03 | Mortos por mês no Paraná e nas cinco regiões sem o Paraná | 1.368 |
| q04 | Letalidade por grupo de causa | 13 |
| q05 | Letalidade por hora e dia da semana | 168 |
| q06 | Dez trechos do Paraná com mais mortos (2017 a 2025) | 10 |
| q07 | Multas por grupo de infração e ano | 114 |
| q08 | Média de mortos por trecho-ano em cada quartil de fiscalização (NTILE) | 4 |
| q09 | Dez municípios do Paraná com maior taxa em 2025 (10 mil habitantes ou mais) | 10 |
| q10 | Multas de velocidade e acidentes por UF e mês (2024 e 2025) | 648 |

Tabela 5 - As 10 consultas analíticas

A letalidade é calculada em mortos a cada 100 pessoas envolvidas, e a q05 descarta pessoas sem hora. A q09 considera só municípios com 10 mil habitantes ou mais, o mesmo corte da Parte 1, já que sem ele a pequena Paula Freitas lidera com 122,7. A q08 divide os trechos com qualquer atividade em quartis pelo total de multas.

## 6. Camada de Serviço

### 6.1 Carga Completa

As duas fatos foram carregadas por inteiro nos dois bancos, com as dimensões e os agregados. A decisão eliminou o recorte previsto para os planos gratuitos e fez a camada de serviço operar sobre 97,1 milhões de linhas, o que torna os testes de desempenho mais representativos. O custo foi de 8,2 GB no PostgreSQL e 11,8 GB no MongoDB, além do tempo de carga, descrito a seguir.

### 6.2 PostgreSQL

O schema dw (supabase/schema.sql) tem chave primária nas dimensões, 11 chaves estrangeiras validadas nas fatos, tipos smallint, integer, numeric e date, e um papel somente leitura (painel) usado pelo painel. A carga (supabase/load_postgres.py) usa COPY a partir de CSV gerado pelo pyarrow, em cerca de 600 mil linhas por segundo e retomável por partição: levou 161,5 s (153,4 s para as multas), mais 246 s de pós-carga com chaves, índices, views materializadas e ANALYZE. Os agregados foram carregados prontos da Gold, e quatro views materializadas resumem os dados para o painel.

Uma decisão de índice mudou o desempenho: com índices B-tree em sk_tempo e sk_local das fatos, o planejador escolhia nested loop e a q10 levava mais de 7 minutos. Mantidos só um índice BRIN em ano e um índice em sk_infracao, a q10 caiu para 15 s, com varredura sequencial e hash join. O EXPLAIN ANALYZE das consultas q02, q06 e q08 está em supabase/explain: a q08, por exemplo, executa em 100,6 ms, com varreduras da tabela agg_trecho_ano em memória, hash join e a função de janela NTILE.

### 6.3 MongoDB

As coleções acidentes_pessoas (4.878.875 documentos) e infracoes (92.215.555) trazem as dimensões embutidas (tempo, local, trecho, veículo, causa e perfil), e só a descrição da infração fica referenciada na coleção dim_infracao. Embutir foi justificado porque as dimensões são pequenas, somente leitura e sempre lidas junto com o fato, e um $lookup por documento seria inviável em 92 milhões de documentos. A descrição, com 67 caracteres em média, não entra em nenhuma agregação e inflaria o banco. Membros “não informado” não geram subdocumento, e o _id é a posição da linha no arquivo, pois há multas idênticas, o que permite retomar a carga sem duplicar.

A carga (mongodb/load_mongo.py) usa pymongo em lotes de 10 mil documentos e 3 processos, e levou 679 s de parede, mais cerca de 15 minutos para criar os cinco índices compostos depois da carga, incluindo um que cobre a q10. As 10 consultas existem como pipelines de agregação (mongodb/pipelines.py). Como o MongoDB não tem NTILE, a q08 ordena, monta um array e aplica a fórmula do NTILE, e a q10 usa $unionWith em vez de $lookup por linha. O explain mostra IXSCAN nas consultas com filtro de UF e ano, e COLLSCAN nas completas, de 3 s a 70 s; forçar o índice na q07 não ajudou (81 s contra 66 s).

### 6.4 Comparação dos Modelos

| Aspecto | Spark SQL (Gold no HDFS) | PostgreSQL | MongoDB |
|---|---|---|---|
| Modelagem | Esquema estrela em Parquet, fatos particionadas por ano | Esquema estrela normalizado, com chaves e FKs | Documentos com dimensões embutidas |
| Linguagem | SQL | SQL | Pipelines de agregação em Python |
| Escrita das 10 consultas | Direta | Direta, quase igual ao Spark | q08 sem NTILE e q10 com $unionWith exigem soluções |
| Tamanho | 706 MB (1 réplica) | 8,2 GB | 11,8 GB (7,8 GB em disco e 4,0 GB de índices) |
| Tempo de carga | 233 s (geração da Gold) | 161,5 s de COPY e 246 s de pós-carga | 679 s e 901 s (cerca de 15 min) de índices |
| Limitações | Derby aceita uma sessão por vez; 35 a 53 s por consulta no spark-submit | Índice B-tree prejudicou as junções grandes | Consultas sem filtro varrem a coleção inteira |

Tabela 6 - Comparação entre Spark SQL, PostgreSQL e MongoDB

O script benchmarks/compare_results.py confirmou que as 10 consultas devolvem o mesmo resultado nos três ambientes (resultado idêntico em todas, após a q09 receber o corte de população também no Spark).

## 7. Resultados Analíticos

As visualizações partem da Gold e seguem a convenção da Parte 1, com a conclusão no título. Em 2025, o Tocantins teve a maior taxa de mortes em rodovias federais, 6,4 por 100 mil habitantes, 13 vezes a de São Paulo (Figura 2).

![Figura 2 - Taxa de mortes por 100 mil habitantes por UF em 2025](../figures/part2/p2_01_uf_death_rate_2025.png)

Figura 2 - Taxa de mortes por 100 mil habitantes por UF em 2025

De 2007 a 2025, as multas subiram de 1,9 para 10,2 milhões por ano, enquanto as mortes caíram de 8.674 em 2011 para 6.043 em 2025 (Figura 3). As duas séries aparecem em painéis separados, porque um eixo duplo sugeriria correlação pela escala escolhida, e a lacuna de junho de 2024 está marcada. Entre os grupos, as multas por velocidade passaram de 1,3 milhão em 2022 para 7,2 milhões em 2025, 71% do total (Figura 4), com uma série irregular que sugere mudanças no registro.

![Figura 3 - Mortes e multas por ano no Brasil (2007 a 2025)](../figures/part2/p2_02_deaths_fines_series.png)

Figura 3 - Mortes e multas por ano no Brasil (2007 a 2025)

![Figura 4 - Multas por grupo de infração e ano](../figures/part2/p2_03_fines_by_group.png)

Figura 4 - Multas por grupo de infração e ano

Na relação entre fiscalização e mortes, os trechos do quartil mais fiscalizado registram 1,92 morte por trecho-ano, contra 0,11 no menos fiscalizado, 17 vezes mais (Figura 5). Entre as UFs, a correlação entre o logaritmo das multas de velocidade por habitante e a taxa de mortes é de 0,36, ou seja, positiva (Figura 6). Os dois gráficos trazem a ressalva de que a fiscalização acompanha o tráfego, já que trechos movimentados têm mais multas e mais acidentes ao mesmo tempo, e o volume de tráfego é um fator de confusão que a base não controla.

![Figura 5 - Mortes por trecho-ano por quartil de fiscalização](../figures/part2/p2_04_enforcement_quartile_deaths.png)

Figura 5 - Mortes por trecho-ano por quartil de fiscalização

![Figura 6 - Multas de velocidade por habitante e taxa de mortes por UF](../figures/part2/p2_07_speed_fines_vs_deaths_uf.png)

Figura 6 - Multas de velocidade por habitante e taxa de mortes por UF

No Paraná, Contenda lidera a taxa municipal de 2025 (60,0 por 100 mil habitantes), e as cinco maiores taxas são de municípios de 11 a 20 mil habitantes, o que mostra a instabilidade de taxas em cidades pequenas (Figura 7). Há ainda um gráfico interativo (reports/figures/part2/p2_interativo_monthly_uf.html), com seletor de UF, para mortes e multas mensais.

![Figura 7 - Taxa de mortes dos municípios do Paraná em 2025](../figures/part2/p2_05_pr_municipal_death_rate_2025.png)

Figura 7 - Taxa de mortes dos municípios do Paraná em 2025

### 7.1 Painel Streamlit

O painel (app/streamlit_app.py) tem seis páginas: visão geral, com indicadores anuais, a série de mortos e multas, a comparação entre o Paraná e o Brasil e o ranking das UFs; quando acontece, com o mapa de calor por hora e dia da semana, o calendário diário de mortes e a sazonalidade; quem e com o quê, com a pirâmide etária dos mortos, os veículos e as combinações de causa e tipo de acidente; onde, com o mapa coroplético das UFs, o mapa 3D de mortes por município e o perfil das rodovias por quilômetro; fiscalização e acidentes, com a dispersão animada por ano e as infrações mais frequentes; e desempenho, que lê benchmarks/resultados.csv. O visual, em tema escuro, foi desenhado na ferramenta Superdesign e implementado no Streamlit com folha de estilo e tema Plotly próprios. Um seletor escolhe a fonte, PostgreSQL ou MongoDB, e os filtros de período, região, UF e grupo de causa ou de infração são aplicados na consulta ao banco, não depois. Para que o MongoDB não percorra as 92 milhões de multas a cada interação, foram criadas oito visões materializadas no PostgreSQL e oito coleções equivalentes no MongoDB, calculadas a partir das fatos já carregadas. Cada consulta do painel responde em até 0,13 s no PostgreSQL e 0,5 s no MongoDB, e as páginas carregam entre 0,2 e 1,2 s após a primeira conexão. Os testes automatizados confirmaram resultados idênticos nas duas fontes em todas as consultas. As Figuras 8 e 9 são capturas de tela do painel.

![Figura 8 - Painel Streamlit, visão geral com a fonte PostgreSQL](../figures/dashboard/painel_relatorio_visao_geral.png)

Figura 8 - Painel Streamlit, visão geral com a fonte PostgreSQL

![Figura 9 - Painel Streamlit, página Onde com a fonte MongoDB](../figures/dashboard/painel_relatorio_onde.png)

Figura 9 - Painel Streamlit, página Onde com a fonte MongoDB

## 8. Testes de Desempenho

### 8.1 Plano e Protocolo

| Experimento | Comparação | Variação |
|---|---|---|
| E0 | Leitura da Bronze com schema explícito e com inferência | Método de leitura |
| E1 | Limpeza dos acidentes: polars x PySpark | Fração dos dados (0,1; 0,5; 1,0) |
| E2 | Agregação das multas no PySpark | 1, 2 e 4 executores |
| E3 | Consultas no Spark SQL: Silver x Gold | Camada (q02, q06, q08) |
| E4 | 10 consultas: Spark SQL x PostgreSQL x MongoDB | Tecnologia |
| E5 | Tamanho em disco por formato | Formato |
| E6 | Leitura e agregação das multas: pandas x polars x PySpark | Motor |
| L1 e L2 | Tempo de carga no PostgreSQL e no MongoDB | Tabela ou coleção |

Tabela 7 - Plano dos experimentos

Cada configuração teve 5 repetições medidas, mais uma de aquecimento descartada, e os resultados reportam mediana e desvio-padrão. O tempo foi medido com time.perf_counter e a execução foi forçada com uma ação (count ou escrita), já que as transformações do Spark são lazy. Cada repetição usou um app Spark novo e, no E4, um app por repetição com as 10 consultas em sequência e o cache do catálogo limpo entre elas. Os tempos do Spark em E1, E3, E4 e E6 são medidos dentro do app já iniciado; o tempo total do spark-submit, que é o custo de ponta a ponta de usar o Spark, fica registrado na observação de cada linha de benchmarks/resultados.csv. No PostgreSQL e no MongoDB, o tempo do servidor (EXPLAIN ANALYZE e explain executionStats) foi medido depois da medida do cliente, para não distorcê-la. O hardware é o descrito na seção 4.2 e está em benchmarks/hardware.md.

A fração de dados do E1 é um conjunto de anos pela participação nas linhas: 0,1 corresponde a 2025 (7,8% das linhas), 0,5 a 2018 a 2025 (50,1%) e 1,0 a todos os anos, o que mantém a mesma entrada nos dois motores sem amostragem aleatória. Os jobs locais rodam em processo próprio com limite de 8 GB de memória, o que faz o pandas falhar de forma limpa.

### 8.2 Resultados e Interpretação

No E0, o schema explícito teve mediana de 3,53 s contra 5,59 s da inferência. No E1 (Figura 10), o polars limpou os acidentes em 0,96 s, 6,7 s e 18,7 s nas três frações, contra 79,6 s, 244,9 s e 575,7 s do PySpark, 31 vezes mais na fração completa, sem ponto de cruzamento. O tempo total do spark-submit foi de 107 s, 277 s e 603 s. O PySpark também usou mais memória (pico de 2,7 GB de heap nos executores, contra 1,7 GB do polars) e fez 5,9 GB de shuffle na fração 1,0. Os 7,44 milhões de linhas, bem abaixo do volume em que a distribuição compensa, não justificam o custo de coordenação entre executores.

![Figura 10 - Tempo da limpeza dos acidentes: polars x PySpark por fração dos dados](../figures/performance/p2_perf_01_polars_vs_pyspark.png)

Figura 10 - Tempo da limpeza dos acidentes: polars x PySpark por fração dos dados

No E2 (Figura 11), a agregação das multas levou 27,7 s com 1 executor, 21,7 s com 2 e 23,6 s com 4, um speedup de 1,28 e 1,17 vez. O ganho é pequeno porque os dois workers dividem a mesma CPU de 8 threads e o mesmo disco, e a divisão em tarefas acrescenta custo, então o resultado mede a limitação do host único e não a escalabilidade do Spark em um cluster real.

![Figura 11 - Tempo e speedup por número de executores](../figures/performance/p2_perf_02_speedup_executors.png)

Figura 11 - Tempo e speedup por número de executores

No E3 (Figura 12), a Gold foi 2,1 vez mais rápida que a Silver só na q08 (10,6 s contra 21,8 s), a consulta que varre as multas; a q02 (6,5 s contra 6,6 s) e a q06 (6,4 s contra 5,8 s) empataram, dominadas por um custo fixo por job. O resultado da Silver foi conferido igual ao da Gold. O tempo total do spark-submit foi de 35 a 53 s por consulta.

![Figura 12 - Consultas no Spark SQL, Silver x Gold](../figures/performance/p2_perf_04_silver_vs_gold.png)

Figura 12 - Consultas no Spark SQL, Silver x Gold

O E4 compara as 10 consultas nos três ambientes (Tabela 8 e Figura 13). O PostgreSQL foi 21 vezes mais rápido que o MongoDB na q01 (3,2 s contra 68,5 s) e 8 vezes na q07 (8,5 s contra 67,3 s), e de 6 a 8 vezes nas q04 e q05, porque o MongoDB faz COLLSCAN nas consultas sem filtro. Na q07 e na q10, o Spark SQL, com a Gold em Parquet colunar, foi mais rápido que os dois bancos (5,2 s e 5,1 s), pois lê só as colunas necessárias, ao passo que o PostgreSQL lê a tabela de 7,8 GB. Nos agregados pré-calculados (q02, q03, q06 e q09), PostgreSQL e MongoDB respondem em milissegundos e o Spark em 0,3 a 2,0 s. O tempo do servidor confirma o quadro: 3,5 s no PostgreSQL e 74,6 s no MongoDB na q01, medido só nas repetições 1 e 2 desse caso.

| Consulta | Spark SQL (s) | PostgreSQL (s) | MongoDB (s) |
|---|---|---|---|
| q01 mortos por ano | 10,7 | 3,2 | 68,5 |
| q04 letalidade por causa | 2,5 | 0,5 | 3,3 |
| q05 letalidade por hora e dia | 2,3 | 0,5 | 4,1 |
| q07 multas por grupo e ano | 5,2 | 8,5 | 67,3 |
| q08 quartis de fiscalização | 1,5 | 0,08 | 0,33 |
| q10 multas de velocidade e acidentes | 5,1 | 12,1 | 16,4 |
| q02, q03, q06 e q09 (agregados) | 0,3 a 2,0 | cerca de 0 | 0,00 a 0,02 |

Tabela 8 - Mediana do tempo das consultas por tecnologia (5 repetições)

![Figura 13 - Tempo das 10 consultas: Spark SQL, PostgreSQL e MongoDB](../figures/performance/p2_perf_05_engines_per_query.png)

Figura 13 - Tempo das 10 consultas: Spark SQL, PostgreSQL e MongoDB

No E5 (Figura 14), os 22,3 GB de CSV bruto viram 2,1 GB de Parquet na Silver e 706 MB na Gold, 32 vezes menos que o CSV, contra 8,2 GB no PostgreSQL e 11,8 GB no MongoDB, que guarda 41 GB lógicos e usa compressão e índices de 4,0 GB. O Parquet é o formato mais compacto, enquanto os bancos pagam por índices e por linhas completas.

![Figura 14 - Tamanho em disco por formato](../figures/performance/p2_perf_03_disk_size_by_format.png)

Figura 14 - Tamanho em disco por formato

No E6 (Figura 15), com a mesma leitura de 4 colunas das multas e a mesma agregação sobre o mesmo Parquet, o polars levou 1,3 s e o PySpark 19,1 s (44 s no spark-submit completo), e o pandas falhou por falta de memória nas 6 repetições, interrompido pelo vigia de 8 GB depois de 10 a 21 s. Esse é o ponto em que o Spark se justifica: o pandas não processa a Silver completa das multas em 8 GB, embora o polars processe, por ser lazy e ler só as colunas necessárias.

![Figura 15 - Leitura e agregação das multas: pandas, polars e PySpark](../figures/performance/p2_perf_06_pandas_polars_pyspark.png)

Figura 15 - Leitura e agregação das multas: pandas, polars e PySpark

Nas cargas (Figura 16), o PostgreSQL gastou 161,5 s de COPY mais 246 s de pós-carga, e o MongoDB 679 s de parede para os documentos (3 processos) mais 901 s de índices, ou seja, 6,8 min contra 26,3 min no total, cerca de 3,9 vezes o tempo do PostgreSQL. Todos os tempos de carga são de relógio por fase, e a soma por arquivo do MongoDB (33,9 min) é tempo de processo somado em 3 workers, não duração.

![Figura 16 - Tempo de carga no PostgreSQL e no MongoDB](../figures/performance/p2_perf_07_load_time.png)

Figura 16 - Tempo de carga no PostgreSQL e no MongoDB

### 8.3 Falhas e Limitações do Método

- Falha do pandas: a falta de memória nas 6 repetições do E6 entra como resultado, e não foi repetida com mais memória;
- Entrada diferente no E1: o Spark lê o CSV do HDFS e o polars lê o Parquet local da Bronze da Parte 1, o que favorece o polars; a comparação justa de motor é o E6, e refazer o E1 com a mesma entrada não coube no prazo;
- Cache do sistema operacional: não foi limpo entre as repetições, e só o aquecimento é descartado, de modo que os tempos dos bancos favorecem execuções com dados em cache;
- Cache de planos do MongoDB: o planCacheClear não foi aplicado, porque o usuário de leitura não tem permissão e o usuário root não foi usado;
- Latência de rede: não é medida, pois os bancos são locais, e os serviços em nuvem teriam uma parcela adicional;
- Host único: os dois workers dividem CPU, memória e disco, então não há rede real entre máquinas e o E2 não mede a escalabilidade de um cluster verdadeiro;
- Número de medidas: as cargas foram medidas uma vez, e o tempo do servidor do MongoDB na q01 e na q07 só nas repetições 1 e 2.

## 9. Discussão

Processamento distribuído. Para os acidentes, 7,44 milhões de linhas, o polars e até o pandas resolvem em segundos e em menos de 2 GB, e o Spark foi 31 vezes mais lento. Para as multas, o pandas esgota 8 GB de memória, mas o polars processa em 1,3 s, de modo que mesmo esse volume cabe em uma máquina com um motor eficiente. O Spark se justifica quando o dado bruto excede a memória e o disco de uma máquina, quando há mais de uma máquina de verdade ou quando o volume vai crescer, e o custo é concreto: 12 GB de memória só do cluster, 36 minutos para limpar as multas, um catálogo Derby de uma sessão por vez e uma imagem Docker para manter.

Data warehouse. A Gold reduziu 22,3 GB de CSV para 706 MB e transformou perguntas complexas em SQL sobre chaves inteiras, com a q08 2,1 vezes mais rápida que sobre a Silver. O custo é o esforço de modelagem, de tratamento de chaves ausentes e de manter os agregados coerentes com as fatos, mas ele se paga porque as mesmas 10 consultas valem para os três ambientes.

PostgreSQL e MongoDB. Para o consumo analítico desta base, o PostgreSQL é a escolha mais adequada: os dados são tabulares e de esquema fixo, as consultas agrupam e juntam, e ele ocupa menos espaço, carrega em menos tempo e vence em todas as varreduras. O MongoDB empata nos agregados pré-calculados, mas embutir as dimensões multiplicou o tamanho (41 GB lógicos), exigiu cinco índices de 4,0 GB e obrigou a contornar o NTILE e o join. Ele faria mais sentido para documentos de forma variável ou para consultas de um acidente específico, que não é o caso aqui.

Recomendação. Para esta base, a combinação que melhor equilibra custo e benefício é limpar com polars ou Spark, conforme o volume, publicar a Gold em Parquet, servir o painel pelo PostgreSQL e manter pré-agregados para o que o painel mais usa. Esses resultados valem para o hardware e o recorte testados, e uma conclusão sobre a nuvem exigiria medir a latência de rede e os limites dos planos gratuitos.

## 10. Limitações e Trabalhos Futuros

- Planos gratuitos: o Supabase e o MongoDB Atlas não foram usados, então os limites de 500 MB e 512 MB, a pausa por inatividade e a latência de rede não foram testados;
- Painel local: o Streamlit não foi publicado, e a demonstração depende da máquina local;
- Lacunas das multas: junho de 2024 está ausente na fonte (8,2% a menos que o Anuário), 2023 tem 2,0% a mais, a hora só existe de 2015 em diante e o tipo do veículo só de 2022 em diante;
- Multas idênticas sem número do auto: 16,8 milhões de linhas iguais nas colunas da Silver foram mantidas, e o número mostra o limite da base e não necessariamente erro;
- Causalidade: fiscalização e mortes dependem do volume de tráfego, que a base não traz, então as relações são apenas descritivas;
- Método dos testes: as limitações do cache do sistema operacional, do planCacheClear, da entrada do E1 e do host único estão descritas na seção 8.3;
- Prazo: o escopo completo foi feito em um dia, aceitando o risco, e uma linha com aspas sem fechar em 2024 ficou com enquadramento nulo por não valer um reprocessamento de 36 minutos;
- Herdadas da Parte 1: sub-registro no início da série, registro desigual entre UFs e população de 2023 interpolada.

Como trabalhos futuros, destacam-se a repetição dos testes em um cluster com mais de uma máquina e nos serviços em nuvem, com medida de latência; o E1 com a mesma entrada nos dois motores; a inclusão do volume de tráfego ou da frota da Senatran para controlar o fator de confusão; a pré-agregação no MongoDB com $merge; e o modelo de classificação da gravidade, previsto na Parte 1.

## 11. Referências

APACHE SOFTWARE FOUNDATION. **Apache Hadoop 3.4.1 documentation**. 2024. Disponível em: https://hadoop.apache.org/docs/r3.4.1/. Acesso em: 4 dez. 2026.

APACHE SOFTWARE FOUNDATION. **Apache Spark 3.5.6 documentation**. 2025. Disponível em: https://spark.apache.org/docs/3.5.6/. Acesso em: 4 dez. 2026.

DOCKER INC. **Docker Compose**. [s.d.]. Disponível em: https://docs.docker.com/compose/. Acesso em: 4 dez. 2026.

INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA (IBGE). **API de localidades**. Rio de Janeiro: IBGE, [s.d.]. Disponível em: https://servicodados.ibge.gov.br/api/docs/localidades. Acesso em: 12 nov. 2026.

INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA (IBGE). **API de malhas geográficas**. Versão 3. Rio de Janeiro: IBGE, [s.d.]. Disponível em: https://servicodados.ibge.gov.br/api/docs/malhas?versao=3. Acesso em: 15 nov. 2026.

INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA (IBGE). **Sistema IBGE de Recuperação Automática (SIDRA)**: tabelas 793, 1378, 4709 e 6579. Rio de Janeiro: IBGE, [s.d.]. Disponível em: https://apisidra.ibge.gov.br. Acesso em: 12 nov. 2026.

MONGODB INC. **MongoDB Manual 8.0**. 2025. Disponível em: https://www.mongodb.com/docs/v8.0/. Acesso em: 4 dez. 2026.

POLÍCIA RODOVIÁRIA FEDERAL (Brasil). **Dados abertos da PRF: acidentes e multas**. Brasília: PRF, [s.d.]. Disponível em: https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dados-abertos-da-prf. Acesso em: 12 nov. 2026.

POLÍCIA RODOVIÁRIA FEDERAL (Brasil). **Dicionário de dados: acidentes**. Brasília: PRF, [s.d.]. Disponível em: https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dicionario-acidentes. Acesso em: 12 nov. 2026.

POSTGRESQL GLOBAL DEVELOPMENT GROUP. **PostgreSQL 17 documentation**. 2025. Disponível em: https://www.postgresql.org/docs/17/. Acesso em: 4 dez. 2026.

STREAMLIT INC. **Streamlit documentation**. [s.d.]. Disponível em: https://docs.streamlit.io. Acesso em: 4 dez. 2026.
