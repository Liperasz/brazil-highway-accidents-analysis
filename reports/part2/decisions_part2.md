# Registro de decisões da Parte 2

Todas as decisões tomadas na Parte 2, na ordem em que foram tomadas, para entrar no relatório final. Cada linha diz o que foi decidido, por quê e quem decidiu (usuário ou execução).

## Escopo e arquitetura

| # | Data | Decisão | Justificativa | Quem |
|---|---|---|---|---|
| 1 | 2026-12-03 | Chegar aos 50 milhões de linhas somando as **multas da PRF** (2007-2025) aos acidentes | Mesma fonte (dados abertos da PRF), mesma granularidade geográfica (UF, BR, km, município, data) e abre uma pergunta nova: fiscalização × acidentes | Usuário |
| 2 | 2026-12-03 | Multas como **segunda tabela fato** (constelação de fatos) com dimensões compartilhadas (tempo, local, trecho, veículo) | Não existe id que ligue multa a acidente; a ligação é por lugar e tempo | Usuário |
| 3 | 2026-12-03 | Tudo **local em Docker Compose**: PostgreSQL local no lugar do Supabase, MongoDB local no lugar do Atlas, Streamlit só local (sem Community Cloud nem ngrok) | Escolha do usuário; o relatório explica a substituição | Usuário |
| 4 | 2026-12-03 | **Carga completa** das duas fatos nos dois bancos (sem o recorte de ~400 MB) | Sem os limites dos planos gratuitos, os dois bancos recebem a base inteira; tempo de carga vira resultado | Usuário |
| 5 | 2026-12-03 | Cluster com **1 master + 2 workers** (HDFS replicação 2, Spark sobre YARN) | Permite variar executores (1, 2, 4) nos testes e mostrar blocos distribuídos | Usuário |
| 6 | 2026-12-03 | Foco **nacional com destaque para o Paraná** | Continuidade com a Parte 1 (foco PR) com a base nacional | Usuário |
| 7 | 2026-12-03 | Prazo de 1 dia com escopo completo, aceitando o risco; falhas entram como resultado | Escolha do usuário | Usuário |
| 8 | 2026-12-03 | Código Spark em `spark/*.py` rodado com `spark-submit` no YARN; notebooks só chamam e mostram resultados | Jobs longos reprodutíveis e retomáveis | Usuário |
| 9 | 2026-12-03 | Catálogo com `spark.catalog` + metastore Derby embutido (sem container Hive) | Menos RAM e configuração com 14 GB | Usuário |
| 10 | 2026-12-03 | Carga no MongoDB com `pymongo` em lotes, por partição e retomável | Não depende do cluster ligado junto com o Mongo (RAM) | Usuário |
| 11 | 2026-12-03 | Uma imagem única (python 3.11 + Java 17 + Hadoop 3.4.1 + Spark 3.5.6) para todos os nós e o cliente | As imagens oficiais têm Python 3.8; driver e executores precisam do mesmo Python | Execução |
| 12 | 2026-12-03 | Perfis do Compose (`cluster`, `serving`, `app`) nunca ligados juntos em jobs pesados | Os limites do cluster somam ~12 GB de 14 GB | Execução |

## Coleta e Bronze

| # | Data | Decisão | Justificativa | Quem |
|---|---|---|---|---|
| 13 | 2026-12-03 | Formato do arquivo baixado detectado pelos bytes iniciais (zip, RAR, CSV), não pela extensão | O Drive entrega RAR em 2007-2017 e zip a partir de 2018 | Execução |
| 14 | 2026-12-03 | RAR extraído com `unar` dentro de um container Docker (`prf-unar`) | O 7-Zip do sistema não suporta o método de compressão desses RAR; evita instalar pacote no host | Execução |
| 15 | 2026-12-03 | Falha em um ano não interrompe a coleta dos outros; reexecução refaz só o que falta | Instabilidade da rede/Drive durante o download | Execução |
| 16 | 2026-12-03 | Bronze no HDFS guarda os **CSVs originais** em `/datalake/bronze/prf/<conjunto>/ano=AAAA/`, com `_ingestao.csv` (data de ingestão, arquivo, tamanho, hash) | Regra da camada Bronze: nunca alterar, registrar origem e data | Execução |

## Multas: limpeza (Silver)

| # | Data | Decisão | Justificativa | Quem |
|---|---|---|---|---|
| 17 | 2026-12-03 | Cabeçalhos diferentes por ano (49 grafias para 26 colunas) mapeados para nomes canônicos; coluna ausente vira nula | O layout muda em 7 grupos de anos | Execução (aprovado) |
| 18 | 2026-12-03 | `veiculo_grupo` das multas vem de `tipo_veiculo` (só 2022-2025) e fica **nulo em 2007-2021**; `especie` mantida como coluna | `especie` é a categoria do CTB (passageiro, carga), não o tipo; inferir por marca/modelo erraria muito | Usuário |
| 19 | 2026-12-03 | Grupos de infração **amplos**: Capacete = art. 244 I, II, X, XI; Ultrapassagem = art. 191, 199, 202, 203, 211; Velocidade = 218; Alcoolemia = 165 e 165-A; Cinto = 167; resto = Demais | Todas as descrições desses artigos tratam do mesmo comportamento | Usuário |
| 20 | 2026-12-03 | Enquadramento lido nos dois formatos (`218 I` e `art. 218, I`) | A PRF mudou o formato a partir de ago/2024; sem isso ~40% iria para "Demais" | Execução (aprovado) |
| 21 | 2026-12-03 | Linhas idênticas sem número do auto (2007-2018) **mantidas e só registradas**; remoção só por (número do auto, código, enquadramento) em 2019+ | Sem chave não dá para separar repetição de duas multas iguais (radar) | Usuário |
| 22 | 2026-12-03 | **2024 sem junho** na fonte (-8,2% vs Anuário) mantido e documentado; 2023 +2,0% também documentado | Não há como recuperar o mês; excluir perderia o ano mais recente completo em outros meses | Usuário |
| 23 | 2026-12-03 | Ausentes escritos de vários jeitos (vazio, NA, N/I, Não informado, -1) viram nulo | Mesmo critério da Parte 1 | Execução (aprovado) |
| 24 | 2026-12-03 | `hora` nula até 2014 e só a hora inteira (0-23) | Hora só existe a partir de 2015 e sem minutos a partir de 2019 | Execução (aprovado) |
| 25 | 2026-12-03 | BR 0 ou > 500 e km > 1500 viram nulo; trecho = km arredondado para baixo a cada 10 km | Valores impossíveis; trecho compartilhado com acidentes | Execução (aprovado) |
| 26 | 2026-12-03 | `veiculo_estrangeiro` = S ou país diferente de BR; `abordagem` = indicador C | A coluna muda de significado em 2022 | Execução (aprovado) |
| 27 | 2026-12-03 | Municípios casados com o IBGE pela mesma regra dos acidentes, com novas correções de nome; sem par fica com código nulo | 98,8% a 99,99% casam | Execução (aprovado) |
| 28 | 2026-12-03 | Coluna `Medição Infração` ignorada; usadas `medicao_considerada` e `excesso_verificado` | Muda de significado em 2019 | Execução (aprovado) |
| 29 | 2026-12-03 | `Qtd Infrações` ignorada (sempre 1); contagem por linha | 3 linhas com 2 em 92 milhões | Execução (aprovado) |
| 30 | 2026-12-03 | Leitura tolerante (PERMISSIVE) no Spark para 1 linha com aspas sem fechar em 2024 | Não descartar o arquivo inteiro por uma linha | Execução (aprovado) |

## Limitações registradas

- Latência de rede não é medida (bancos locais); compara-se tempo do servidor e tempo total.
- Junho de 2024 ausente na fonte das multas; 2023 com 2% a mais que o Anuário.
- Tipo de veículo das multas só existe a partir de 2022.

## Acidentes: ajustes na Parte 2

| # | Data | Decisão | Justificativa | Quem |
|---|---|---|---|---|
| 31 | 2026-12-03 | As 17 novas correções de município (achadas na EDA das multas) também valem para os acidentes; a silver da Parte 1 é regerada e serve de referência para validar a silver do Spark | Mesma tabela de correção para as duas fontes; aumenta o casamento com o IBGE sem mudar nenhuma outra regra | Execução |
| 32 | 2026-12-03 | Silver do Spark particionada por `ano` (19 partições); UF como segunda chave rejeitada | Todas as consultas filtram ou agrupam por ano; ano × UF geraria 513 partições pequenas | Execução |
| 33 | 2026-12-03 | Leitura da Bronze com schema explícito (`StructType`, tudo texto) em vez de inferência | Mediana 3,53 s × 5,59 s com inferência (2024, 5 repetições); tipagem é decisão da limpeza, não do leitor | Execução |
| 34 | 2026-12-03 | "Manter a primeira ocorrência" reproduzido no Spark com índice de linha na leitura + `row_number` por (ano, id, pesid) | O Spark não garante ordem; sem o índice o resultado mudaria entre execuções e não bateria com a Parte 1 | Execução |
| 35 | 2026-12-03 | Campos vazios lidos como texto vazio, arredondamento half-even na interpolação da população e parser de datas CORRECTED | Ajustes para o Spark dar exatamente o mesmo resultado do polars (validação: 1.820 comparações, todas com diferença 0) | Execução |

## Multas: execução no Spark

| # | Data | Decisão | Justificativa | Quem |
|---|---|---|---|---|
| 41 | 2026-12-03 | `numero_auto` e `codigo_infracao` mantidos na Silver das multas | Servem para a deduplicação e para a dimensão de infração | Execução |
| 42 | 2026-12-03 | Remoção de repetidas só por (ano, número do auto, código, enquadramento), mantendo a primeira linha do arquivo: 33 linhas removidas (2020 e 2021) | Decisão nº 21; mesma regra de "manter a primeira" dos acidentes | Execução |
| 43 | 2026-12-03 | Linhas idênticas sem número do auto apenas contadas no log (`multa_duplicadas_sem_auto`, 16,8 mi nas colunas da Silver), nada removido | A Silver não guarda minuto nem placa, então multas diferentes do mesmo radar no mesmo dia e km ficam iguais; o número mostra o limite da base, não erro | Execução |
| 44 | 2026-12-03 | Grupos de layout lidos por arquivo (do manifesto), não por ano | 2020 mistura arquivos com 22 e 23 colunas | Execução |
| 45 | 2026-12-03 | Linha com aspas sem fechar (2024) fica na Silver com `enquadramento` nulo; o modo PERMISSIVE não a marca como corrompida | Uma linha em 92 milhões; corrigir exigiria reprocessar 36 min | Execução |
| 46 | 2026-12-03 | Falta de junho/2024 medida no log como Anuário − linhas da Silver | Deixa a lacuna da fonte explícita no log de limpeza | Execução |
| 47 | 2026-12-03 | `municipio` mantém o nome original da PRF; `codigo_ibge` vem da tabela de busca | Mesmo critério dos acidentes | Execução |

## Data warehouse (Gold)

| # | Data | Decisão | Justificativa | Quem |
|---|---|---|---|---|
| 36 | 2026-12-03 | Constelação com `fato_acidente_pessoa` (grão: pessoa em um acidente) e `fato_infracao` (grão: uma multa) | Dois processos de negócio (sinistro e fiscalização) que compartilham tempo e lugar | Usuário |
| 37 | 2026-12-03 | 7 dimensões: tempo, local, trecho (UF + BR + faixa de 10 km) e veículo compartilhadas; causa e perfil só de acidentes; infração só de multas | Dimensões conformadas permitem cruzar as duas fatos | Usuário |
| 38 | 2026-12-03 | Membro "Não informado" (chave negativa) em cada dimensão; nenhuma linha da fato é descartada por chave ausente | Mantém os totais iguais aos da Silver | Execução (aprovado) |
| 39 | 2026-12-03 | 3 agregados: `agg_uf_mes`, `agg_trecho_ano`, `agg_municipio_ano` (taxas por 100 mil hab.) | Indicadores principais do painel e das consultas | Usuário |
| 40 | 2026-12-03 | 10 consultas analíticas (mortos/ano, taxa por UF, PR × regiões, letalidade por causa, por hora × dia, trechos PR, multas por grupo, quartis de fiscalização × mortos, municípios PR, velocidade × acidentes) | Respondem às perguntas da Parte 1 e à pergunta nova fiscalização × acidentes | Usuário |
| 48 | 2026-12-03 | Agregados calculados a partir da Silver, não das fatos | Preserva a UF mesmo quando o município é desconhecido (chave -1 na fato) | Execução |
| 49 | 2026-12-03 | `dim_tempo` gerada como calendário fixo 2007-01-01 a 2025-12-31 (6.941 linhas com o membro -1) | Todas as datas existem na dimensão, mesmo sem ocorrência | Execução |
| 50 | 2026-12-03 | Trecho = [km_inicio, km_inicio + 10) por UF e BR | Faixa de 10 km igual para acidentes e multas | Execução |
| 51 | 2026-12-03 | Combinação parcialmente nula em causa, perfil e infração vira membro próprio; tudo nulo vira -1 | Nenhuma linha perdida e o nulo continua visível | Execução |
| 52 | 2026-12-03 | `fato_infracao` sem o número do auto (não há dimensão degenerada) | 92 milhões de textos sem uso analítico; a deduplicação já foi feita na Silver | Execução |
| 53 | 2026-12-03 | Taxas de `agg_uf_mes` = valor do mês / população anual × 100 mil (taxa mensal, não anualizada) | Somando os 12 meses chega-se à taxa anual | Execução |
| 54 | 2026-12-03 | Catálogo em Derby embutido aceita uma sessão por vez (job ou notebook) | Consequência da decisão nº 9; documentado no job e no notebook | Execução |

## Consultas analíticas

| # | Data | Decisão | Justificativa | Quem |
|---|---|---|---|---|
| 55 | 2026-12-03 | Taxas por 100 mil nas consultas = mortos / população × 100 mil (q02 soma os 12 meses de 2025), nunca soma de taxas | Somar taxas mensais distorce o resultado | Execução |
| 56 | 2026-12-03 | q03 compara "Paraná" com as 5 regiões sem o PR | Evita contar o Paraná duas vezes | Execução |
| 57 | 2026-12-03 | Letalidade = mortos / pessoas envolvidas × 100; q05 descarta pessoas sem hora | Definição usada na Parte 1 | Execução |
| 58 | 2026-12-03 | q08: trechos (UF, BR, faixa de 10 km) com qualquer atividade, divididos em quartis (NTILE 4) pelo total de multas; média de mortos por trecho-ano em cada quartil | Pergunta nova fiscalização × acidentes, de forma reproduzível nos três bancos | Execução |
| 59 | 2026-12-03 | q09 só considera municípios com 10 mil habitantes ou mais | Mesmo corte da Parte 1: taxas de cidades pequenas são instáveis (sem corte, Paula Freitas lidera com 122,7) | Execução |
| 60 | 2026-12-03 | Exportação da Gold para disco local via área temporária no HDFS + `hadoop fs -get` | Executores não escrevem no disco do driver; permite carregar os bancos com o cluster desligado | Execução |

## Camada de serviço: PostgreSQL

| # | Data | Decisão | Justificativa | Quem |
|---|---|---|---|---|
| 61 | 2026-12-03 | Tabelas `agg_*` carregadas prontas da Gold, não recalculadas no banco | População e agregação por acidente não saem das fatos; garante igualdade com o Spark | Execução |
| 62 | 2026-12-03 | Três views materializadas para o painel (`mv_agg_causa_ano`, `mv_agg_multas_grupo_ano`, `mv_agg_uf_ano`) | Resumos anuais usados nas telas, em vez de copiar os agregados | Execução |
| 63 | 2026-12-03 | Carga com `COPY` em CSV gerado pelo pyarrow (~600 mil linhas/s), retomável por partição (registro na mesma transação do COPY) | Rápido, distingue nulo de texto vazio, e uma partição pela metade nunca conta como feita | Execução |
| 64 | 2026-12-03 | Fatos sem índice B-tree em `sk_tempo`/`sk_local`; só BRIN em `ano` e índice em `sk_infracao` | Com os B-tree o planejador escolhia nested loop e a q10 levava mais de 7 min; sem eles, 15 s (seq scan + hash join) | Execução |
| 65 | 2026-12-03 | Postgres ajustado para carga em lote dentro de 2 GB (parâmetros no compose) | Limite de memória do container | Execução |

## Visualizações

| # | Data | Decisão | Justificativa | Quem |
|---|---|---|---|---|
| 66 | 2026-12-03 | Série mortos × multas em dois painéis com eixo próprio, em vez de eixo duplo | Eixo duplo induz leitura de correlação pela escala escolhida | Execução |
| 67 | 2026-12-03 | Gráficos de fiscalização × mortes trazem no rodapé que a fiscalização acompanha o tráfego e a relação não é causal | Trechos movimentados têm mais multas e mais acidentes ao mesmo tempo (fator de confusão: volume de tráfego) | Execução |

## Camada de serviço: MongoDB

| # | Data | Decisão | Justificativa | Quem |
|---|---|---|---|---|
| 68 | 2026-12-03 | Coleções de fatos com as dimensões embutidas (tempo, local, trecho, veículo, causa, perfil); só a descrição da infração fica referenciada em `dim_infracao` | As dimensões são pequenas e sempre lidas junto; a descrição (67 caracteres × 92 mi) não é usada em agregações e inflaria o banco | Execução |
| 69 | 2026-12-03 | `_id` determinístico = ano-arquivo-posição da linha | Há multas idênticas, então só a posição garante unicidade; permite retomar a carga sem duplicar | Execução |
| 70 | 2026-12-03 | Membro "não informado" não gera subdocumento (campo ausente) | Documentos menores; contagens por ano idênticas ao SQL | Execução |
| 71 | 2026-12-03 | Índices criados depois da carga, incluindo um quinto índice composto (grupo, ano, UF, mês) que cobre a q10 | Carga mais rápida; consulta coberta pelo índice | Execução |
| 72 | 2026-12-03 | q08 sem NTILE nativo: ordena, monta um array e aplica a fórmula do NTILE; q10 com `$unionWith` em vez de `$lookup` por linha | O MongoDB não tem NTILE; `$lookup` por linha em 92 mi documentos seria inviável | Execução |
| 73 | 2026-12-03 | O painel sempre filtra por ano e UF no MongoDB | Consultas sem filtro varrem as 92 mi multas (~1 min) | Execução |

## Painel Streamlit

| # | Data | Decisão | Justificativa | Quem |
|---|---|---|---|---|
| 74 | 2026-12-03 | Novo agregado de multas por UF, grupo e ano nos dois bancos (`agg_multas_uf_grupo_ano` no Mongo, `mv_agg_multas_uf_grupo_ano` no Postgres) | Filtrar multas por UF no painel sem varrer 92 milhões de linhas | Execução |
| 75 | 2026-12-03 | Indicadores sem categoria vêm de `agg_uf_mes`; com categoria de causa, vêm da fato filtrada no banco | Respostas rápidas e filtros sempre aplicados no WHERE/$match | Execução |
| 76 | 2026-12-03 | Taxa do período = mortos / soma das populações anuais × 100 mil (média anual) | Não somar a população repetida em cada mês | Execução |
| 77 | 2026-12-03 | Multas e população não dependem do filtro de causa (aviso na tela); a aba de multas tem seletor próprio de grupo de infração | Causa é atributo só dos acidentes | Execução |
| 78 | 2026-12-03 | Mapa municipal sempre do Paraná (≥ 10 mil hab.), respeitando só o período | Continuidade com a Parte 1 | Execução |
| 79 | 2026-12-03 | Mapas sem tiles externos (fundo branco) | O painel roda local, sem depender de internet | Execução |
| 80 | 2026-12-03 | Conexões configuradas por variáveis de ambiente (no container) com prioridade sobre `.streamlit/secrets.toml` (no host) | O mesmo código roda no container e no host | Execução |
| 90 | 2026-12-04 | Painel redesenhado com tema escuro ("sala de controle"), propostas geradas no Superdesign e traduzidas para Streamlit (CSS próprio e tema plotly único) | O painel anterior era simples demais para a demonstração ao vivo | Usuário |
| 91 | 2026-12-04 | Novas visualizações no painel em quatro grupos: quando acontece, quem e com o quê, onde (mapas e trechos) e fiscalização × acidentes, todas consultando os bancos já carregados | Explorar mais a base sem rodar o cluster de novo | Usuário |
| 92 | 2026-12-04 | Figuras estáticas da Parte 2 ampliadas para 12 a 15; as que não couberem nas 20 páginas vão para anexo | O conjunto de 6 figuras cobria pouco da base | Usuário |
| 93 | 2026-12-04 | Slides removidos para serem refeitos só depois do novo painel e das novas figuras, quando o usuário pedir | Os slides antigos ficariam desatualizados | Usuário |
| 94 | 2026-12-04 | Painel em 6 páginas (Visão geral, Quando acontece, Quem e com o quê, Onde, Fiscalização × acidentes, Desempenho), no máximo 4 a 5 cartões por página, organizados em seções com uma frase de conclusão; detalhes ficam em abas dentro do cartão | Pedido do usuário para não poluir a interface e deixar visível o que importa | Usuário |
| 95 | 2026-12-04 | Camada de dados do painel redesenhado com 8 pré-agregações equivalentes nos dois bancos (acidentes por hora/dia, por mês/tipo, por perfil, por veículo, por município; multas por hora, por enquadramento e por faixa de excesso), construídas a partir dos fatos já carregados (views `mv_*` no PostgreSQL, `agg_*` por `$out` no MongoDB) | As 92 milhões de multas e as 4,9 milhões de pessoas não podem ser varridas a cada filtro do painel (no MongoDB, a consulta sem filtro de UF leva cerca de 1 min); sem rodar o cluster | Execução |
| 96 | 2026-12-04 | Acidentes contados por (ano, `id_acidente`) nos cubos e em `kpis`/`taxa_por_uf` com categoria (antes só por `id_acidente`) | O identificador se repete entre anos (1,75 milhão de ids contra 2,20 milhões de acidentes) e causa, local, data e hora são constantes por acidente, então a contagem distinta por célula é aditiva e bate com `agg_uf_mes` | Execução |
| 97 | 2026-12-04 | Taxas, letalidade e percentuais calculados no pandas a partir de somas devolvidas pelo banco; a categoria (causa) filtra só as medidas de acidentes e a categoria de multas (grupo de infração) só as consultas de multas | Mesmo número nos dois bancos e filtros sempre no WHERE/`$match`; causa e infração são atributos de fatos diferentes | Execução |
| 98 | 2026-12-04 | Centroides dos municípios calculados da malha nacional do IBGE (qualidade mínima, média ponderada pela área) e lidos de um CSV na junção final em pandas | Mapa de pontos sem tiles externos e sem guardar latitude e longitude nos bancos | Execução |
| 99 | 2026-12-04 | Multas sem hora (22,7 milhões) ficam fora dos cubos por hora, e as sem enquadramento ou sem excesso verificado fora dos cubos de enquadramento e de excesso | Esses campos não existem nessas linhas; os totais por UF e ano continuam em `agg_uf_mes` | Execução |
| 100 | 2026-12-04 | Mapa 3D de municípios com `pydeck` (ColumnLayer: altura = mortos, cor = taxa por 100 mil) e fundo escuro próprio, passado como estilo `data:` JSON, mais o contorno das UFs (GeoJsonLayer) | O `st.pydeck_chart` sempre desenha tiles do CARTO (não existe opção sem mapa base); um estilo só com fundo evita depender de rede e deixa o mapa legível offline | Execução |
| 101 | 2026-12-04 | Na página Fiscalização o filtro de categoria é o grupo de infração e só vale para as multas (enquadramentos, horas); dispersão e quartis usam mortos sem categoria. Nas demais páginas a categoria é a causa (grupo) e vale só para acidentes | Um grupo de infração aplicado a mortos (ou o inverso) devolveria vazio; cada consulta recebe só uma categoria válida | Execução |
| 102 | 2026-12-04 | Frases de destaque de cada seção calculadas dos dados filtrados (pico, correlação de postos, razão Q4/Q1, letalidade da motocicleta etc.), nenhum número fixo no texto | Os números mudam com período, UF e causa; o texto não pode contradizer o gráfico | Execução |
| 103 | 2026-12-04 | Legibilidade dos gráficos: sunburst limitado a 6 causas e 5 tipos (resto agrupado), `Outras` fora do ranking de combinações, `Não informado` fora da pirâmide e dos veículos (informado no rodapé), infrações com a mesma descrição somadas | Evita dezenas de fatias ilegíveis e variantes duplicadas do mesmo enquadramento; os totais excluídos aparecem na nota do cartão | Execução |

## Testes de desempenho

| # | Data | Decisão | Justificativa | Quem |
|---|---|---|---|---|
| 81 | 2026-12-04 | Fração de dados do E1 = conjunto de anos pela participação nas linhas (0,1 = 2025; 0,5 = 2018-2025; 1,0 = tudo) | Mesma entrada nos dois motores, sem amostragem aleatória | Execução |
| 82 | 2026-12-04 | Um app Spark novo por repetição; no E4, um app por repetição com as 10 consultas em sequência (cache limpo entre elas) | Isola caches sem pagar 10 subidas por repetição; tempo de subida registrado à parte | Execução |
| 83 | 2026-12-04 | E2 com executores de 1 núcleo e 768 MB (+256 MB) para caber 1, 2 e 4 executores nos 2 workers | Limite de 3 GB por worker | Execução |
| 84 | 2026-12-04 | Jobs locais (pandas/polars) em processo próprio com limite de 8 GB de memória | O pandas falha de forma limpa (`falha_memoria`) sem travar a máquina | Execução |
| 85 | 2026-12-04 | E6 com as mesmas 4 colunas e a mesma agregação nos três motores, lendo o mesmo Parquet | Comparação justa entre pandas, polars e PySpark | Execução |
| 86 | 2026-12-04 | E1 mantido como está (Spark lê o CSV do HDFS, polars lê o Parquet local da Bronze da Parte 1); a comparação justa de motor é o E6 | Refazer o E1 com a mesma entrada não cabia no prazo; a diferença de entrada é descrita no relatório | Execução |
| 87 | 2026-12-04 | `planCacheClear` do Mongo não aplicado; a 1ª repetição (aquecimento) é descartada; cache do sistema operacional não é limpo | O usuário leitor não tem permissão e não se usou o usuário root | Execução |
| 88 | 2026-12-04 | Tempo do servidor medido depois da medida do cliente (EXPLAIN ANALYZE no PG, explain executionStats no Mongo) | Não distorcer o tempo do cliente | Execução |
| 89 | 2026-12-04 | Tempos de carga reportados em tempo de relógio (wall time) por fase; a soma por arquivo do MongoDB (3 processos) não é duração | Somar tempos de processos paralelos superestima a duração | Execução |
