# Descrição da Etapa 1 do Projeto

Nesta Etapa 1, cada estudante escolhe uma base pública brasileira de grande volume e percorre o ciclo inicial de dados: coleta, análise exploratória, limpeza/tratamento e visualização[cite: 1].

O produto final é um notebook reprodutível, uma base tratada e um relatório com perguntas respondidas pelos dados[cite: 1]. A Parte 2 (modelagem/insights avançados) partirá dessa base[cite: 1].

---

## Organização

* **Regra geral:** Um tema por estudante (sem repetição na turma)[cite: 1].

| Semana | Etapa | Entregável |
| :--- | :--- | :--- |
| **1** | Escolha do tema e proposta | Ficha com tema, fonte, recorte (anos/UFs), 5 perguntas de pesquisa e estimativa de volume[cite: 1] |
| **2** | Coleta | Script de coleta + dicionário de dados + base bruta em Parquet[cite: 1] |
| **3** | Análise exploratória | Seção de EDA no notebook com diagnóstico de qualidade[cite: 1] |
| **4** | Limpeza e tratamento | Base tratada + log de decisões de limpeza[cite: 1] |
| **5** | Visualizações e relatório | Notebook final, relatório (máx. 10 páginas)[cite: 1] |

### Requisitos mínimos da base escolhida
* Pelo menos 5 milhões de linhas[cite: 1];
* Pelo menos 3 anos (ou 36 meses) de cobertura, para permitir análise temporal[cite: 1];
* Integração com pelo menos uma segunda fonte (ex.: população do IBGE para calcular taxas, tabela de municípios para mapas)[cite: 1].

### Estrutura do repositório
O repositório (GitHub ou drive) deve ter a estrutura `data/bronze`, `data/silver`, `data/gold`, `notebooks`, `src`, `reports` e um `README` explicando como reproduzir tudo[cite: 1]. Dados brutos grandes não vão para o repositório; o script de coleta deve recriá-los[cite: 1].

---

## Etapa 1 - Coleta de dados

A coleta deve ser automatizada e reprodutível: ninguém baixa arquivo "na mão" sem que o script consiga refazer o processo[cite: 1].

### Tarefas
1. Identificar a fonte oficial, a licença de uso e a documentação (dicionário de variáveis, layout dos arquivos)[cite: 1];
2. Escrever um script (`src/coleta.py` ou `.R`) que baixe todos os arquivos do recorte, com tratamento de falhas (repetição em caso de erro, verificação de arquivos já baixados)[cite: 1];
3. Lidar com os formatos de origem: CSV com `;`, encoding `latin-1`, ZIP, DBC (DATASUS), JSON de API, arquivos de largura fixa[cite: 2];
4. Converter os dados brutos para Parquet (particionado por ano e/ou UF) e comparar tamanho em disco e tempo de leitura CSV × Parquet[cite: 2];
5. Registrar metadados da coleta: data de download, URL, número de arquivos, linhas e colunas por arquivo, tamanho total[cite: 2].

* **Entregáveis:** script de coleta, tabela de metadados, dicionário de dados em português com tipo, descrição e domínio de cada variável usada[cite: 2].
* **Perguntas para o relatório:** Qual o volume total coletado? Quanto o Parquet reduziu? Quais dificuldades a fonte impôs (instabilidade, mudança de layout entre anos)?[cite: 2]

---

## Etapa 2 - Análise exploratória de dados

A EDA vem antes da limpeza: o objetivo é conhecer a base e encontrar os problemas que a Etapa 3 vai resolver[cite: 2].

### Tarefas
1. **Visão geral:** dimensões, tipos inferidos x tipos esperados, uso de memória por coluna[cite: 2];
2. **Qualidade:** percentual de ausentes por coluna e por ano, duplicados, valores fora do domínio do dicionário (códigos inválidos, datas impossíveis, idades negativas)[cite: 2];
3. **Univariada:** medidas de posição e dispersão para numéricas; frequências e cardinalidade para categóricas; identificação de outliers (IQR, z-score) com discussão se são erro ou fenômeno real[cite: 2];
4. **Bivariada e temporal:** evolução mensal/anual, comparação entre UFs ou regiões, correlações entre variáveis numéricas, tabelas cruzadas[cite: 2];
5. Responder preliminarmente às 5 perguntas de pesquisa da proposta[cite: 2].

* **Entregável:** seção de EDA no notebook, terminando com uma lista priorizada de problemas de qualidade encontrados[cite: 2].

---

## Etapa 3 - Limpeza e tratamento

Cada problema listado na EDA recebe uma decisão justificada, e o efeito de cada decisão é medido (linhas antes/depois)[cite: 2].

### Tarefas
1. Padronizar nomes de colunas (`snake_case`, sem acentos) e tipos (datas, categóricas, inteiros com tamanho adequado)[cite: 2];
2. Decodificar códigos usando o dicionário (ex.: CID-10, código IBGE de município, CNAE, código de curso)[cite: 2];
3. Tratar ausentes: remover, imputar ou manter como categoria própria, explicando o critério e o viés que cada escolha pode introduzir[cite: 2];
4. Remover ou marcar duplicados e registros inválidos; tratar outliers com regra explícita[cite: 2];
5. Harmonizar diferenças entre anos (colunas renomeadas, categorias que mudaram de código)[cite: 2];
6. Criar variáveis derivadas: faixas etárias, região, mês/ano, taxas por 100 mil habitantes (com população do IBGE)[cite: 3];
7. Integrar a segunda fonte por chave comum e verificar quantos registros não combinaram[cite: 3];
8. Salvar a base tratada em Parquet particionado em `data/silver`[cite: 3].

* **Entregáveis:** base tratada e um log de limpeza em tabela: `problema | decisão | justificativa | linhas afetadas`[cite: 3].

---

## Etapa 4 - Visualizações

Cada visualização responde a uma pergunta escrita no título do gráfico (ex.: *"Internações por dengue triplicaram no Sudeste entre 2022 e 2024"*), não apenas nomeia o tema[cite: 3].

**Mínimo de 8 visualizações, cobrindo:**
* Série temporal (linha) com sazonalidade ou tendência[cite: 3];
* Comparação entre categorias (barras ordenadas)[cite: 3];
* Distribuição (histograma, boxplot ou violino), incluindo comparação entre grupos[cite: 3];
* Relação entre duas variáveis (dispersão ou mapa de calor de correlação)[cite: 3];
* Mapa coroplético por UF ou município (`geobr`, `geopandas` ou `plotly`), usando taxas e não contagens absolutas[cite: 3];
* Um gráfico "antes x depois" mostrando o efeito da limpeza[cite: 3].

---

## Relatório e avaliação

O relatório (máx. 10 páginas) segue a ordem[cite: 3]:
1. Contexto e perguntas[cite: 3]
2. Fonte e volume[cite: 3]
3. Problemas de qualidade e decisões[cite: 3]
4. Resultados principais com visualizações[cite: 3]
5. Limitações[cite: 3]
6. Próximos passos para a Parte 2[cite: 3]