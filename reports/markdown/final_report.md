# Acidentes em Rodovias Federais do Brasil (2007 a 2025)

Felipe Fonseca

## 1. Contexto e Perguntas

Esse relatório apresenta a Etapa 1 do projeto de Big Data, que percorre a coleta, a análise exploratória, a limpeza e a visualização dos acidentes registrados pela Polícia Rodoviária Federal (PRF) nas rodovias federais, de 2007 a 2025, com foco no Paraná. O trabalho foi guiado por cinco perguntas de pesquisa:

- Como evoluiu a taxa de mortes por 100 mil habitantes nas BRs de cada UF, e onde o Paraná se posiciona frente ao Sul e ao Sudeste?
- Quais trechos (BR e faixa de km) e municípios do Paraná concentram mais mortes?
- Há padrão temporal (mês, dia da semana, hora) e qual foi o efeito de 2020?
- Quais tipos e causas de acidente possuem maior letalidade?
- Qual o perfil das vítimas fatais e como as condições da via e do tempo alteram a gravidade?

## 2. Fonte e Volume

A fonte principal é o portal de Dados Abertos da PRF, com um arquivo CSV compactado por ano. Foram utilizados dois conjuntos, já que a PRF trocou de sistema em 2017: o de acidentes agrupados por pessoa com todas as causas e tipos (sistema BAT, 2017 a 2025) e o de acidentes agrupados por pessoa do sistema antigo (BR-Brasil, 2007 a 2016). O período mais recente sozinho possui 4,07 milhões de linhas, abaixo do mínimo de 5 milhões, por isso o sistema antigo foi adicionado, chegando a 7,44 milhões de linhas e 19 anos. A segunda fonte é o Instituto Brasileiro de Geografia e Estatística (IBGE), com a população por UF e município, a tabela de municípios e as malhas usadas nos mapas.

| Conjunto | Anos | Linhas | CSV | Parquet |
|---|---|---|---|---|
| Todas as causas e tipos (BAT) | 2017 a 2025 | 4.070.595 | 1,44 GB | 68 MB |
| Por pessoa (BR-Brasil) | 2007 a 2016 | 3.369.428 | 1,04 GB | 66 MB |
| Total PRF | 19 anos | 7.440.023 | 2,48 GB | 134 MB |

Tabela 1 - Volume coletado

A coleta é feita pelos scripts collect_prf.py e collect_ibge.py, que repetem o download em caso de erro e pulam os arquivos já baixados. O Parquet, particionado por ano, reduziu o tamanho em 94,7%, e a leitura de um ano caiu de 4,65 s em CSV para 0,11 s. As principais dificuldades da fonte foram links trocados na página da PRF, a mudança de layout entre os sistemas e formatos diferentes de data, separador e decimal dentro do mesmo conjunto.

## 3. Problemas de Qualidade e Decisões

A análise exploratória levantou 14 problemas de qualidade, e cada um recebeu uma decisão registrada no log de limpeza (cleaning_log.csv) com as linhas antes e depois. A limpeza é executada ano a ano pelo script build_silver.py e gera três tabelas na camada silver: people, com uma linha por pessoa (4,88 milhões), accidents, com uma linha por acidente (2,20 milhões), e accident_causes, com todas as causas e tipos do BAT. A Tabela 2 resume as decisões principais.

| Problema | Decisão | Linhas afetadas |
|---|---|---|
| No BAT, cada pessoa se repete por causa e tipo de acidente | Tabela por pessoa só com a causa principal e o primeiro tipo, mesmo critério do arquivo por pessoa da PRF | 2.416.398 |
| Mesma categoria escrita de formas diferentes entre os sistemas | Vocabulário antigo mapeado para o do BAT e causas agrupadas em 13 grupos comparáveis | 4.368.816 |
| Ausentes escritos como texto (NA, (null), Ignorado, -1) | Convertidos para nulo, sem imputação | 1.998.542 |
| Data em três formatos, com 2016 em dd/mm/aa | Formato escolhido pelo tamanho do texto | 3.369.306 |
| Idade, ano de fabricação, km e coordenadas impossíveis | Convertidos para nulo | 97.942 |
| Municípios com nome antigo (Embu, Parati) | Tabela de correção; restaram 15 pessoas sem código IBGE | 25.901 |
| Pessoas repetidas e UF nula no BR-Brasil | Repetição removida e linha sem UF descartada | 122 |
| População de 2023 inexistente no IBGE | Interpolação linear entre 2022 e 2024 | 5.627 |

Tabela 2 - Principais decisões de limpeza

A Figura 1 mostra o efeito da limpeza: as categorias diferentes caem quase pela metade, e os ausentes só aumentam nas colunas em que havia valores impossíveis, como idade acima de 110 anos, que viraram nulo. Também foram conferidos o número de mortos por ano, que se manteve igual ao da base bruta exceto pelas linhas removidas, e a ausência de qualquer texto de valor ausente na base tratada.

![Figura 1 - Categorias e ausentes antes e depois da limpeza](../figures/part1/09_antes_depois_limpeza.png)

Figura 1 - Categorias e ausentes antes e depois da limpeza

## 4. Resultados Principais

### 4.1 Taxa de Mortes por UF e o Paraná

Entre 2017 e 2025, o Mato Grosso possui a maior taxa de mortes nas BRs (6,5 por 100 mil habitantes), seguido por Tocantins e Rondônia, enquanto Amazonas e São Paulo ficam abaixo de 1. O Paraná aparece na 6ª posição, com 4,8 (Figura 2). As taxas mais altas ficam no Centro-Oeste, em Tocantins e Rondônia e em Santa Catarina e no Paraná, enquanto o Rio Grande do Sul, com 2,8, fica abaixo da média do Sul.

![Figura 2 - Mortes por 100 mil habitantes por UF (média de 2017 a 2025)](../figures/part1/03_mapa_taxa_uf.png)

Figura 2 - Mortes por 100 mil habitantes por UF (média de 2017 a 2025)

Desde 2010, a taxa do Paraná fica acima da do Sul, do Sudeste e do Brasil em todos os anos (Figura 3). Em 2025, por exemplo, o Paraná registrou 5,0 mortes por 100 mil habitantes, contra 4,3 no Sul, 1,7 no Sudeste e 2,8 no Brasil.

![Figura 3 - Taxa de mortes do Paraná, do Sul, do Sudeste e do Brasil](../figures/part1/04_parana_x_regioes.png)

Figura 3 - Taxa de mortes do Paraná, do Sul, do Sudeste e do Brasil

A Figura 4 relaciona a frequência e a letalidade dos acidentes em cada UF. A correlação de Spearman é de -0,46, ou seja, as UFs com menos acidentes registrados por habitante, como Maranhão e Pará, têm acidentes bem mais letais, enquanto Santa Catarina e Paraná registram muitos acidentes com letalidade menor. Isso pode indicar que acidentes leves são menos registrados em algumas UFs, o que deixa as comparações de letalidade entre estados com uma ressalva.

![Figura 4 - Acidentes por habitante e letalidade por UF (2017 a 2025)](../figures/part1/12_acidentes_x_letalidade_uf.png)

Figura 4 - Acidentes por habitante e letalidade por UF (2017 a 2025)

### 4.2 Trechos e Municípios do Paraná

Dividindo as BRs em trechos de 10 km, a BR-277 aparece em 5 dos 12 trechos com mais mortes de 2017 a 2025, e os dois trechos mais críticos são o km 660 a 670 da BR-376 e o início da BR-277, com 65 mortos cada (Figura 5). Em números absolutos, Curitiba (287 mortos), São José dos Pinhais (232) e Cascavel (200) lideram. Já por habitante, as maiores taxas ficam em municípios do interior, como Candói, Tibagi e Ortigueira, com 48 a 61 mortes por 100 mil habitantes por ano.

![Figura 5 - Trechos de 10 km do Paraná com mais mortes (2017 a 2025)](../figures/part1/05_trechos_parana.png)

Figura 5 - Trechos de 10 km do Paraná com mais mortes (2017 a 2025)

### 4.3 Padrão Temporal

As mortes caem de 8,7 mil em 2011 para 5,3 mil em 2018 e voltam a subir até 6,0 mil em 2025 (Figura 6). Em 2020, os acidentes caíram até 29% em abril em relação à média de 2018 e 2019, porém as mortes de outubro a dezembro ficaram de 16% a 20% acima, ou seja, a queda do movimento no início da pandemia não se manteve nas mortes do fim do ano.

![Figura 6 - Mortes por mês e média móvel de 12 meses](../figures/part1/01_mortos_por_mes.png)

Figura 6 - Mortes por mês e média móvel de 12 meses

A letalidade, medida em mortos a cada 100 acidentes, muda bastante com o horário: na madrugada do fim de semana chega a 10,8, contra 3,3 na manhã de dias úteis (Figura 7). Pelo critério da fase do dia, amanhecer e plena noite passam de 11 mortos a cada 100 acidentes no BAT, enquanto a média geral é de 8.

![Figura 7 - Letalidade por dia da semana e hora](../figures/part1/06_letalidade_dia_hora.png)

Figura 7 - Letalidade por dia da semana e hora

### 4.4 Tipos e Causas

A colisão frontal é o tipo mais letal, com 37,9 mortos a cada 100 acidentes, seguida pelo atropelamento de pedestre, com 28,8 (Figura 8). Entre as causas, os grupos ligados a pedestre (29,7) e a ultrapassagem e contramão (17,7) se destacam, o que mostra que os acidentes mais graves envolvem impacto de frente ou pessoas sem proteção.

![Figura 8 - Letalidade por tipo de acidente e por grupo de causa (2017 a 2025)](../figures/part1/07_letalidade_tipo_causa.png)

Figura 8 - Letalidade por tipo de acidente e por grupo de causa (2017 a 2025)

### 4.5 Perfil das Vítimas e Condições

Das 128 mil vítimas fatais, 81% são homens. Em todos os veículos analisados, a mediana de idade de quem morre é maior que a de quem sobrevive (Figura 9), e as pessoas com 60 anos ou mais são 7,7% dos envolvidos mas 12,9% dos mortos. Desde 2017, as motocicletas respondem por 27,6% das mortes, quase o mesmo que os automóveis (29,6%). Quanto às condições, nevoeiro e neblina (13,6 mortos a cada 100 acidentes) e pontes (12,3) são as situações mais letais.

![Figura 9 - Idade de mortos e sobreviventes por tipo de veículo](../figures/part1/08_idade_mortos_veiculo.png)

Figura 9 - Idade de mortos e sobreviventes por tipo de veículo

## 5. Limitações

- Troca de sistema em 2017: as categorias foram harmonizadas, porém o sistema antigo tem menos causas e não possui coordenadas, então algumas comparações ficam restritas ao período do BAT;
- Ausentes de perfil: idade, sexo e estado físico têm mais ausentes no BAT (cerca de 15%), o que pode subestimar o perfil das vítimas a partir de 2017;
- Sub-registro no início da série: o Paraná registra 7,1 mil acidentes em 2007, contra 22 mil em 2011, o que indica cobertura menor nos primeiros anos do sistema antigo;
- Registro desigual entre UFs: estados com poucos acidentes por habitante têm letalidade muito maior, o que sugere que acidentes leves são menos registrados em algumas regiões;
- Mortes no local: a contagem reflete o estado físico registrado pela PRF no atendimento, então óbitos que acontecem depois, no hospital, podem não entrar;
- População: o ano de 2023 foi interpolado, e as taxas por município são instáveis em cidades pequenas, que por isso ficaram fora do mapa municipal;
- Identificador do acidente: o mesmo número é reaproveitado pelos dois sistemas, então a chave correta é a combinação de sistema e id.

## 6. Próximos Passos para a Parte 2

- Modelo de classificação da gravidade do acidente a partir de hora, tipo de pista, traçado, clima e tipo de veículo;
- Detecção de trechos críticos com as coordenadas do BAT, por agrupamento espacial, em vez de faixas fixas de 10 km;
- Série temporal das mortes por UF para prever a tendência dos próximos anos;
- Integração com a frota de veículos da Secretaria Nacional de Trânsito (Senatran) para calcular taxas por veículo e não só por habitante.

## 7. Conclusão

Nesse relatório foi apresentado o ciclo completo da Etapa 1, desde a coleta automatizada até as visualizações que respondem às cinco perguntas. O ponto de maior destaque foi a necessidade de juntar dois sistemas de registro diferentes, o que exigiu decisões de harmonização bem documentadas para que a série de 19 anos fosse comparável. Os resultados mostram que o Paraná está entre os estados com mais mortes por habitante nas BRs e que a gravidade depende muito do horário, do tipo de colisão e da presença de pedestres e motociclistas. A base tratada, com as tabelas por pessoa e por acidente, serve de ponto de partida para a modelagem da Parte 2.

## 8. Referências

INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA (IBGE). **API de localidades**. Rio de Janeiro: IBGE, [s.d.]. Disponível em: https://servicodados.ibge.gov.br/api/docs/localidades. Acesso em: 12 nov. 2026.

INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA (IBGE). **API de malhas geográficas**. Versão 3. Rio de Janeiro: IBGE, [s.d.]. Disponível em: https://servicodados.ibge.gov.br/api/docs/malhas?versao=3. Acesso em: 15 nov. 2026.

INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA (IBGE). **Sistema IBGE de Recuperação Automática (SIDRA)**: tabelas 793, 1378, 4709 e 6579. Rio de Janeiro: IBGE, [s.d.]. Disponível em: https://apisidra.ibge.gov.br. Acesso em: 12 nov. 2026.

POLÍCIA RODOVIÁRIA FEDERAL (Brasil). **Dados abertos da PRF**. Brasília: PRF, [s.d.]. Disponível em: https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dados-abertos-da-prf. Acesso em: 12 nov. 2026.

POLÍCIA RODOVIÁRIA FEDERAL (Brasil). **Dicionário de dados: acidentes**. Brasília: PRF, [s.d.]. Disponível em: https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dicionario-acidentes. Acesso em: 12 nov. 2026.
