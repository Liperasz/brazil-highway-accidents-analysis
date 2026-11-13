# Proposta do Projeto - Acidentes em Rodovias Federais

Felipe Fonseca

## 1. Introdução

Esse documento apresenta a proposta do projeto da Etapa 1 da disciplina de Big Data, que trata dos acidentes de trânsito nas rodovias federais do Brasil. São descritos o tema escolhido, as fontes de dados, o recorte, as perguntas de pesquisa, o volume coletado e as dificuldades encontradas durante a coleta.

## 2. Tema

O tema escolhido foram os acidentes de trânsito nas rodovias federais do Brasil, registrados pela Polícia Rodoviária Federal (PRF). A escolha se deu por ser um problema que afeta muitas pessoas todos os anos e pelo fato de a base ser grande, pública e bem detalhada, possuindo informações do local, da via, do clima, dos veículos e de cada pessoa envolvida, o que permite responder perguntas bem diferentes com o mesmo conjunto de dados.

O foco das análises será o Paraná, em comparação com as regiões Sul e Sudeste, porém a base coletada cobre o país inteiro, justamente para permitir essas comparações e o cálculo de taxas nacionais.

## 3. Fontes

A fonte principal é o portal de Dados Abertos da PRF, que disponibiliza os acidentes em arquivos CSV compactados em ZIP e hospedados no Google Drive, com um arquivo por ano. Foram utilizados dois conjuntos desse portal. O primeiro é o de acidentes agrupados por pessoa com todas as causas e tipos de acidentes, de 2017 a 2025, que é o conjunto mais completo, porém só existe a partir de 2017, quando a PRF substituiu o sistema BR-Brasil pelo sistema BAT. O segundo é o de acidentes agrupados por pessoa do sistema antigo, de 2007 a 2016, utilizado para completar a série histórica.

Em relação à licença, a própria página da PRF define os dados abertos como dados disponibilizados sem restrição de licenças, que qualquer pessoa pode utilizar livremente, bastando citar a fonte. Já o conteúdo textual do site está sob a licença Creative Commons Atribuição-SemDerivações 3.0.

A documentação é composta pelos dicionários de variáveis oficiais em PDF, um para cada sistema. A partir deles, e do domínio observado nos próprios dados, foi elaborado o dicionário de dados do projeto, com o tipo, a descrição e o domínio de cada variável.

A segunda fonte é o Instituto Brasileiro de Geografia e Estatística (IBGE), através da API do Sistema IBGE de Recuperação Automática (SIDRA), para a população residente por UF e município, e da API de localidades, para a tabela de municípios com UF e região. A população será utilizada para calcular taxas por 100 mil habitantes, e a tabela de municípios para fazer a ligação com os nomes de município da PRF e para os mapas.

## 4. Recorte

O período escolhido vai de 2007 a 2025, ou seja, 19 anos, sendo que 2026 ficou de fora por ainda estar incompleto. O plano inicial era utilizar apenas o período de 2017 a 2025, porém esse período possui 4,07 milhões de linhas, abaixo do mínimo de 5 milhões exigido, e por isso foram adicionados os anos de 2007 a 2016 do conjunto antigo.

Em relação às UFs, foram mantidas todas as 27. O volume em disco é pequeno (134 MB em Parquet), então não houve motivo para cortar UFs, e o Paraná, o Sul e o Sudeste ficam como recorte das análises.

## 5. Perguntas de Pesquisa

As perguntas de pesquisa que guiam o projeto são:

- Como evoluiu a taxa de mortes por 100 mil habitantes nas BRs de cada UF entre 2017 e 2025, e onde o Paraná se posiciona frente ao Sul e Sudeste?
- Quais trechos (BR e faixa de km) e municípios do Paraná concentram mais acidentes graves e mortes?
- Há padrão temporal (mês, dia da semana, hora, fase do dia)? Fins de semana e noites são mais letais? Qual foi o efeito de 2020 (pandemia)?
- Quais tipos e causas de acidente possuem maior letalidade (mortos por acidente)?
- Qual o perfil das vítimas fatais (idade, sexo, tipo de veículo) e como as condições de via e clima alteram a gravidade?

As perguntas 1 e 3 podem utilizar a série desde 2007 para mostrar a tendência de longo prazo, enquanto as perguntas que dependem de variáveis que só existem no sistema BAT (causa principal, latitude e longitude, contagem de feridos e mortos por pessoa) ficam restritas ao período de 2017 a 2025.

## 6. Volume Coletado

A coleta foi feita pelos scripts collect_prf.py e collect_ibge.py, que baixam os arquivos, convertem para Parquet e registram os metadados de cada arquivo em collection_metadata.csv. A Tabela 1 mostra o volume final de cada conjunto.

| Conjunto | Anos | Linhas | CSV | Parquet |
|---|---|---|---|---|
| Todas as causas e tipos (2017 a 2025) | 9 | 4.070.595 | 1,44 GB | 68 MB |
| Por pessoa (2007 a 2016) | 10 | 3.369.428 | 1,04 GB | 66 MB |
| Total PRF | 19 | 7.440.023 | 2,48 GB | 134 MB |
| IBGE população (UF e município) | 18 | 100.750 | - | 0,5 MB |
| IBGE municípios | - | 5.571 | - | 0,05 MB |

Tabela 1 - Volume coletado por conjunto

O Parquet, com compressão zstd e particionado por ano, ocupa cerca de 19 vezes menos espaço que o CSV, ou seja, uma redução de 94,7%. Na leitura com o pandas, o arquivo de 2024 levou 4,65 s em CSV contra 0,11 s em Parquet, e lendo apenas 3 colunas a diferença fica ainda maior (1,19 s contra 0,01 s), justamente porque o Parquet é um formato colunar e lê somente as colunas pedidas. Esse benchmark está no notebook 01_collection.ipynb.

## 7. Dificuldades da Fonte

Durante a coleta, foram encontradas as seguintes dificuldades:

- Links: a página da PRF possui, em várias linhas, um segundo link (apenas com ícone) que aponta para o arquivo de outro ano, por isso o script utiliza somente o link com texto e confere se o CSV de dentro do ZIP é do ano esperado, além disso o título de 2022 utiliza um espaço não separável, o que impedia a busca até ser tratado;
- Mudança de layout entre os sistemas: os anos de 2007 a 2016 possuem 28 colunas e os de 2017 em diante 37, com causas e tipos escritos de forma diferente, sem latitude e longitude e sem a contagem de feridos e mortos por pessoa, e a granularidade também muda, já que no conjunto novo a mesma pessoa se repete para cada causa e tipo do acidente;
- Formatos dentro do mesmo conjunto: o separador é vírgula até 2015 e ponto e vírgula a partir de 2016, a data aparece como dd/mm/aaaa, dd/mm/aa (2016) e aaaa-mm-dd (2017 em diante), e o km utiliza ponto ou vírgula como separador decimal dependendo do ano, enquanto o encoding é latin-1 em todos;
- Valores ausentes escritos como texto: NA, (null), Não Informado, Ignorado, -1 e texto vazio aparecem para representar a mesma coisa, além de categorias com espaços sobrando no fim;
- População: a estimativa anual do IBGE não existe nos anos de contagem ou censo (2007, 2010 e 2022), que foram obtidos de outras tabelas, e 2023 não possui nem estimativa nem censo, então precisará ser interpolado na limpeza.

## 8. Conclusão

Nesse documento foram apresentados o tema, as fontes, o recorte e as perguntas do projeto, junto com o resultado da coleta. O ponto de maior destaque foi a necessidade de juntar os dois sistemas de registro da PRF para atingir o volume mínimo exigido, o que trouxe uma série histórica mais longa, porém também diferenças de layout e de granularidade entre os períodos. Essas diferenças, junto com os problemas de formato identificados durante a coleta, servem de base para a análise exploratória e para as decisões da etapa de limpeza.

## 9. Referências

INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA (IBGE). **API de localidades**. Rio de Janeiro: IBGE, [s.d.]. Disponível em: https://servicodados.ibge.gov.br/api/docs/localidades. Acesso em: 12 nov. 2026.

INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA (IBGE). **Sistema IBGE de Recuperação Automática (SIDRA)**: tabelas 793, 1378, 4709 e 6579. Rio de Janeiro: IBGE, [s.d.]. Disponível em: https://apisidra.ibge.gov.br. Acesso em: 12 nov. 2026.

POLÍCIA RODOVIÁRIA FEDERAL (Brasil). **Dados abertos da PRF**. Brasília: PRF, [s.d.]. Disponível em: https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dados-abertos-da-prf. Acesso em: 12 nov. 2026.

POLÍCIA RODOVIÁRIA FEDERAL (Brasil). **Dicionário de dados: acidentes**. Brasília: PRF, [s.d.]. Disponível em: https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dicionario-acidentes. Acesso em: 12 nov. 2026.
