# Dicionário de Dados

Felipe Fonseca

## 1. Introdução

Esse documento apresenta o dicionário de dados da base bruta (camada bronze) do projeto de acidentes em rodovias federais. São descritos o tipo, a descrição e o domínio de cada variável dos quatro conjuntos coletados, sendo dois da Polícia Rodoviária Federal (PRF) e dois do Instituto Brasileiro de Geografia e Estatística (IBGE).

## 2. Critérios

As descrições foram elaboradas a partir dos dicionários oficiais da PRF, um para o sistema BR-Brasil (2007 a 2016) e outro para o sistema BAT (a partir de 2017). Já o domínio foi levantado diretamente dos dados coletados, ou seja, mostra o que realmente aparece nos arquivos e não apenas o que a documentação descreve.

Na camada bronze todas as colunas estão armazenadas como texto, então o tipo esperado indica o tipo que cada coluna deve possuir depois da limpeza, na camada silver.

## 3. PRF: Acidentes por Pessoa com Todas as Causas e Tipos (2017 a 2025)

Conjunto armazenado em data/bronze/prf/accidents_all_causes, com 4.070.595 linhas e 37 colunas, além da coluna de partição ano. Cada linha é uma combinação de pessoa, veículo, causa e tipo de acidente, ou seja, a mesma pessoa aparece em várias linhas quando o acidente teve mais de uma causa ou mais de um tipo.

| Variável | Tipo esperado | Descrição | Domínio observado |
|---|---|---|---|
| id | inteiro | Identificador do acidente | 632.716 acidentes distintos |
| pesid | inteiro | Identificador da pessoa envolvida | numérico; NA em linhas sem pessoa (registro apenas de veículo) |
| data_inversa | data | Data da ocorrência | formato aaaa-mm-dd (o dicionário oficial indica dd/mm/aaaa), de 2017-01-01 a 2025-12-31 |
| dia_semana | categórica | Dia da semana | 7 valores em minúsculo, de segunda-feira a domingo |
| horario | hora | Horário da ocorrência | hh:mm:ss, de 00:00:00 a 23:59:00 |
| uf | categórica | Unidade da Federação | 27 siglas |
| br | inteiro | Número da BR | 134 valores; NA quando não informado |
| km | decimal | Quilômetro do acidente | decimal com vírgula (o dicionário oficial indica ponto); NA quando não informado |
| municipio | texto | Município do acidente | 2.156 nomes, em maiúsculo e sem acento |
| causa_principal | booleana | Se a causa foi marcada como principal pelo policial | Sim, Não |
| causa_acidente | categórica | Causa presumível do acidente | 92 causas |
| ordem_tipo_acidente | inteiro | Sequência dos eventos dentro do acidente | 1 a 15 |
| tipo_acidente | categórica | Tipo do acidente, como colisão frontal e saída de pista | 22 valores, incluindo texto vazio |
| classificacao_acidente | categórica | Gravidade do acidente | Sem Vítimas, Com Vítimas Feridas, Com Vítimas Fatais, NA |
| fase_dia | categórica | Fase do dia | Amanhecer, Pleno dia, Anoitecer, Plena Noite |
| sentido_via | categórica | Sentido da via no ponto da colisão | Crescente, Decrescente, Não Informado |
| condicao_metereologica | categórica | Condição do tempo (o nome da coluna vem com erro de digitação na fonte) | 10 valores: Céu Claro, Nublado, Chuva, Sol, Garoa/Chuvisco, Nevoeiro/Neblina, Vento, Granizo, Neve, Ignorado |
| tipo_pista | categórica | Quantidade de faixas | Simples, Dupla, Múltipla |
| tracado_via | multivalorada | Traçado da via | 1.328 combinações separadas por ponto e vírgula, como Reta;Declive |
| uso_solo | booleana | Se o local é urbano | Sim (urbano), Não (rural) |
| id_veiculo | inteiro | Identificador do veículo | numérico; NA para pedestres e testemunhas |
| tipo_veiculo | categórica | Tipo do veículo (Art. 96 do Código de Trânsito Brasileiro) | 26 valores |
| marca | texto | Marca e modelo do veículo | 21.498 valores, com Não Informado e aspas escapadas de forma irregular |
| ano_fabricacao_veiculo | inteiro | Ano de fabricação do veículo | 0 e NA aparecem como valores inválidos |
| tipo_envolvido | categórica | Papel da pessoa no acidente | Condutor, Passageiro, Pedestre, Testemunha, Cavaleiro, NA |
| estado_fisico | categórica | Gravidade das lesões | Ileso, Lesões Leves, Lesões Graves, Óbito, Não Informado, NA |
| idade | inteiro | Idade do envolvido | -1 e NA quando não coletada (NA em cerca de 18% das linhas) |
| sexo | categórica | Sexo do envolvido | Masculino, Feminino, Ignorado, Não Informado, NA |
| ilesos | binária | 1 se a pessoa saiu ilesa | 0, 1, NA |
| feridos_leves | binária | 1 se a pessoa teve ferimento leve | 0, 1, NA |
| feridos_graves | binária | 1 se a pessoa teve ferimento grave | 0, 1, NA |
| mortos | binária | 1 se a pessoa morreu | 0, 1, NA |
| latitude | decimal | Latitude do local | decimal com vírgula; 77 linhas fora da faixa de latitude do Brasil (acima de 5,3 ou abaixo de -34) |
| longitude | decimal | Longitude do local | decimal com vírgula; 181 linhas fora da faixa do Brasil, incluindo valores impossíveis como 717 |
| regional | categórica | Superintendência regional da PRF | 31 valores, como SPRF-PR; nem sempre coincide com a UF do acidente |
| delegacia | categórica | Delegacia da PRF responsável | 158 valores |
| uop | categórica | Unidade operacional da PRF | 442 valores |
| ano | inteiro | Ano do arquivo (partição criada na coleta) | 2017 a 2025 |

Tabela 1 - Variáveis do conjunto com todas as causas e tipos (2017 a 2025)

## 4. PRF: Acidentes por Pessoa (2007 a 2016)

Conjunto armazenado em data/bronze/prf/accidents_by_person, com 3.369.428 linhas e 28 colunas, além da coluna de partição ano. Nesse conjunto cada linha é uma pessoa, com uma única causa e um único tipo por acidente. As colunas com o mesmo nome do conjunto anterior possuem a mesma descrição, por isso a Tabela 2 mostra apenas o que muda.

| Variável | Tipo esperado | Diferença em relação ao conjunto de 2017 em diante | Domínio observado |
|---|---|---|---|
| data_inversa | data | Formato diferente | dd/mm/aaaa de 2007 a 2015 e dd/mm/aa em 2016 |
| dia_semana | categórica | Nomes curtos e com espaços sobrando | 12 valores, como Sexta com e sem espaços no fim |
| uf, br, km, municipio | iguais | Aparece (null) como texto | uf possui 27 siglas e (null) em 31 linhas; km com ponto de 2007 a 2015 e vírgula em 2016 |
| causa_acidente | categórica | Lista bem menor, sem a marcação de causa principal | 11 causas e (null) |
| tipo_acidente | categórica | Nomes diferentes dos utilizados a partir de 2017 | 16 tipos e (null) |
| classificacao_acidente, fase_dia, condicao_metereologica, tipo_pista, tracado_via, sentido_via | categóricas | Valores com espaços à direita e escrita diferente, como Ceu Claro e Plena noite | tracado_via possui apenas Reta, Curva e Cruzamento |
| uso_solo | categórica | Texto ao invés de Sim e Não | Urbano, Rural, (null) |
| tipo_envolvido | categórica | Categorias extras | Inclui Vítima, Autor, Ciclista, Proprietário de Carga, Proprietário da CNH |
| estado_fisico | categórica | Nomes diferentes | Ileso, Ferido Leve, Ferido Grave, Morto, Ignorado, com espaços sobrando |
| sexo | categórica | Mistura de códigos | Masculino, M, Feminino, F, Inválido, I, Não Informado, NA e texto vazio |
| nacionalidade | texto | Existe apenas nesse conjunto | 146 valores, com o mesmo país escrito de formas diferentes, como Brasil e BRASIL |
| naturalidade | texto | Existe apenas nesse conjunto | 9.524 valores |
| causa_principal, ordem_tipo_acidente, ilesos, feridos_leves, feridos_graves, mortos, latitude, longitude, regional, delegacia, uop | - | Não existem nesse conjunto | - |

Tabela 2 - Diferenças do conjunto por pessoa (2007 a 2016)

## 5. IBGE: População Residente

Conjunto armazenado em data/bronze/ibge/population.parquet, com 100.750 linhas no formato longo, ou seja, uma linha por localidade e ano.

| Variável | Tipo esperado | Descrição | Domínio observado |
|---|---|---|---|
| nivel | categórica | Nível territorial | uf, municipio |
| codigo_ibge | texto | Código IBGE da UF (2 dígitos) ou do município (7 dígitos) | 27 UFs e até 5.571 municípios |
| nome | texto | Nome da localidade (o município vem no formato Nome - UF) | - |
| ano | inteiro | Ano de referência | 2007 a 2025, sem 2023 |
| populacao | inteiro | População residente | três pontos (...) quando o município ainda não existia naquele ano |
| tabela_sidra | texto | Tabela do SIDRA de onde veio o valor | 6579 (estimativas), 793 (contagem de 2007), 1378 (censo de 2010), 4709 (censo de 2022) |

Tabela 3 - Variáveis da população residente

## 6. IBGE: Municípios

Conjunto armazenado em data/bronze/ibge/municipalities.parquet, com 5.571 linhas. Esse conjunto será a ligação entre o nome do município que vem na PRF e o código IBGE utilizado na população.

| Variável | Tipo esperado | Descrição | Domínio observado |
|---|---|---|---|
| codigo_ibge | texto | Código IBGE do município (7 dígitos) | 5.571 códigos |
| municipio | texto | Nome oficial do município, com acento | - |
| uf | categórica | Sigla da UF | 27 siglas |
| uf_nome | texto | Nome da UF | - |
| regiao | categórica | Região do Brasil | Norte, Nordeste, Centro-Oeste, Sudeste, Sul |

Tabela 4 - Variáveis da tabela de municípios

## 7. Conclusão

Nesse documento foram descritas as variáveis dos quatro conjuntos que formam a base bruta do projeto. O ponto de maior destaque é a diferença entre o que os dicionários oficiais descrevem e o que realmente aparece nos arquivos, como formatos de data e de decimal diferentes do documentado e valores ausentes escritos de várias formas, o que mostra a importância de levantar o domínio diretamente dos dados. Essas diferenças servem de base para a lista de problemas de qualidade da análise exploratória e para as decisões da etapa de limpeza.

## 8. Referências

INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA (IBGE). **API de localidades**. Rio de Janeiro: IBGE, [s.d.]. Disponível em: https://servicodados.ibge.gov.br/api/docs/localidades. Acesso em: 12 nov. 2026.

INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA (IBGE). **Sistema IBGE de Recuperação Automática (SIDRA)**: tabelas 793, 1378, 4709 e 6579. Rio de Janeiro: IBGE, [s.d.]. Disponível em: https://apisidra.ibge.gov.br. Acesso em: 12 nov. 2026.

POLÍCIA RODOVIÁRIA FEDERAL (Brasil). **Dicionário de variáveis: acidentes, dados agregados por pessoa, com todas as causas e tipos de acidentes, registros a partir de janeiro de 2017**. Brasília: PRF, 2017. Disponível em: https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dicionario-acidentes. Acesso em: 12 nov. 2026.

POLÍCIA RODOVIÁRIA FEDERAL (Brasil). **Dicionário de variáveis: acidentes, dados desagregados por pessoa**. Brasília: PRF, 2016. Disponível em: https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dicionario-acidentes. Acesso em: 12 nov. 2026.
