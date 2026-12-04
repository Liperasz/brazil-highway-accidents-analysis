# Dicionário de dados do gold

Tabelas Parquet em `/datalake/gold/<tabela>/` (HDFS), registradas no database `dw` do catálogo. Fatos particionados por `ano`. Chaves substitutas determinísticas (`dense_rank` sobre a chave natural ordenada); `-1` é o membro "não informado" de cada dimensão e `dim_local` tem ainda um membro por UF (`-<código IBGE da UF>`, PR = `-41`). Colunas aditivas podem ser somadas em qualquer dimensão; as não aditivas não.

## dim_tempo

Granularidade: um dia do calendário (2007-01-01 a 2025-12-31) + membro -1.

| Coluna | Tipo | Descrição | Aditividade / papel |
|---|---|---|---|
| `sk_tempo` | int | Chave substituta no formato yyyymmdd (-1 = data ausente) | chave |
| `data` | date | Data | atributo |
| `ano` | int | Ano | atributo |
| `mes` | int | Mês (1-12) | atributo |
| `ano_mes` | date | Primeiro dia do mês | atributo |
| `trimestre` | int | Trimestre (1-4) | atributo |
| `dia_semana` | string | Dia da semana em português (ex.: sábado) | atributo |
| `fim_de_semana` | boolean | Sábado ou domingo | atributo |

## dim_local

Granularidade: um município do IBGE + uma linha "Município não informado" por UF (sk = -código IBGE da UF, PR = -41) + membro -1.

| Coluna | Tipo | Descrição | Aditividade / papel |
|---|---|---|---|
| `sk_local` | int | Chave substituta (dense_rank do código IBGE; negativa para os membros não informados) | chave |
| `codigo_ibge` | string | Código IBGE do município de 7 dígitos (nulo nos membros não informados) | atributo |
| `municipio` | string | Nome do município (população do IBGE; "Município não informado" / "Não informado" nos membros) | atributo |
| `uf` | string | Sigla da UF | atributo |
| `regiao` | string | Região do Brasil | atributo |

## dim_trecho

Granularidade: um trecho de 10 km de uma BR em uma UF + membro -1.

| Coluna | Tipo | Descrição | Aditividade / papel |
|---|---|---|---|
| `sk_trecho` | int | Chave substituta (dense_rank de uf, br, km_inicio) | chave |
| `uf` | string | Sigla da UF | atributo |
| `br` | short | Número da BR | atributo |
| `km_inicio` | int | Piso do km de 10 em 10 (ex.: km 123,4 -> 120) | atributo |
| `km_fim` | int | Limite superior exclusivo do trecho (km_inicio + 10) | atributo |

## dim_veiculo

Granularidade: um grupo de veículo + membro -1.

| Coluna | Tipo | Descrição | Aditividade / papel |
|---|---|---|---|
| `sk_veiculo` | int | Chave substituta | chave |
| `veiculo_grupo` | string | Grupo do veículo (Automóvel, Motocicleta, Caminhão, Ônibus, Utilitário, Bicicleta, Outros); nas multas só existe de 2022 em diante | atributo |

## dim_causa

Granularidade: uma combinação de causa e tipo de acidente (somente acidentes) + membro -1.

| Coluna | Tipo | Descrição | Aditividade / papel |
|---|---|---|---|
| `sk_causa` | int | Chave substituta | chave |
| `causa_acidente` | string | Causa principal do acidente | atributo |
| `causa_grupo` | string | Grupo da causa | atributo |
| `tipo_acidente` | string | Tipo do acidente | atributo |
| `tipo_acidente_grupo` | string | Grupo do tipo do acidente | atributo |

## dim_perfil

Granularidade: uma combinação de tipo de envolvido, faixa etária e sexo (dimensão lixo, somente acidentes) + membro -1.

| Coluna | Tipo | Descrição | Aditividade / papel |
|---|---|---|---|
| `sk_perfil` | int | Chave substituta | chave |
| `tipo_envolvido` | string | Condutor, passageiro, pedestre etc. | atributo |
| `faixa_etaria` | string | Faixa etária (0-17, 18-24, 25-34, 35-44, 45-59, 60+) | atributo |
| `sexo` | string | Sexo | atributo |

## dim_infracao

Granularidade: um enquadramento de infração (somente multas) + membro -1.

| Coluna | Tipo | Descrição | Aditividade / papel |
|---|---|---|---|
| `sk_infracao` | int | Chave substituta | chave |
| `enquadramento` | string | Enquadramento no CTB (ex.: 218-I) | atributo |
| `descricao` | string | Descrição da infração | atributo |
| `infracao_grupo` | string | Grupo da infração (ex.: Velocidade) | atributo |

## fato_acidente_pessoa

Granularidade: uma pessoa envolvida em um acidente (partição por ano).

| Coluna | Tipo | Descrição | Aditividade / papel |
|---|---|---|---|
| `id_acidente` | long | Identificador do acidente da PRF (dimensão degenerada) | degenerada |
| `pesid` | long | Identificador da pessoa no acidente (dimensão degenerada; nulo em parte de 2007-2016) | degenerada |
| `sk_tempo` | int | FK dim_tempo | chave |
| `sk_local` | int | FK dim_local | chave |
| `sk_trecho` | int | FK dim_trecho | chave |
| `sk_veiculo` | int | FK dim_veiculo | chave |
| `sk_causa` | int | FK dim_causa | chave |
| `sk_perfil` | int | FK dim_perfil | chave |
| `hora` | byte | Hora do acidente (0-23) | não aditiva |
| `morto` | smallint | 1 se a pessoa morreu | aditiva |
| `ferido_grave` | smallint | 1 se ferimento grave | aditiva |
| `ferido_leve` | smallint | 1 se ferimento leve | aditiva |
| `ileso` | smallint | 1 se ilesa | aditiva |
| `idade` | short | Idade em anos | não aditiva (usar média, mínimo, máximo) |
| `ano` | int | Ano (partição) | chave de partição |

## fato_infracao

Granularidade: uma multa (partição por ano).

| Coluna | Tipo | Descrição | Aditividade / papel |
|---|---|---|---|
| `sk_tempo` | int | FK dim_tempo | chave |
| `sk_local` | int | FK dim_local | chave |
| `sk_trecho` | int | FK dim_trecho | chave |
| `sk_veiculo` | int | FK dim_veiculo (-1 antes de 2022) | chave |
| `sk_infracao` | int | FK dim_infracao | chave |
| `hora` | byte | Hora da infração (0-23) | não aditiva |
| `abordagem` | boolean | Houve abordagem ao condutor | atributo da transação |
| `veiculo_estrangeiro` | boolean | Veículo estrangeiro | atributo da transação |
| `qtd` | smallint | Sempre 1 (conta multas) | aditiva |
| `excesso_verificado` | double | Excesso de velocidade verificado (km/h; só infrações de velocidade) | não aditiva |
| `medicao_considerada` | double | Velocidade medida considerada (km/h) | não aditiva |
| `ano` | int | Ano (partição) | chave de partição |

## agg_uf_mes

Granularidade: uma UF em um mês (agregado).

| Coluna | Tipo | Descrição | Aditividade / papel |
|---|---|---|---|
| `uf` | string | Sigla da UF | chave |
| `regiao` | string | Região | atributo |
| `ano` | int | Ano | chave |
| `mes` | int | Mês | chave |
| `acidentes` | long | Acidentes | aditiva |
| `pessoas` | long | Pessoas envolvidas | aditiva |
| `mortos` | long | Mortos | aditiva |
| `feridos` | long | Feridos (graves + leves) | aditiva |
| `infracoes` | long | Multas | aditiva |
| `populacao` | long | População anual da UF (IBGE; 2023 interpolada) | não aditiva (repete em cada mês) |
| `taxa_mortos_100k` | double | mortos / população x 100 mil (nesta granularidade mensal) | não aditiva |
| `taxa_infracoes_100k` | double | infrações / população x 100 mil | não aditiva |

## agg_trecho_ano

Granularidade: um trecho de 10 km em um ano (agregado; trechos presentes em acidentes ou multas).

| Coluna | Tipo | Descrição | Aditividade / papel |
|---|---|---|---|
| `uf` | string | Sigla da UF | chave |
| `br` | int | Número da BR | chave |
| `km_inicio` | int | Início do trecho (km) | chave |
| `ano` | int | Ano | chave |
| `acidentes` | long | Acidentes | aditiva |
| `mortos` | long | Mortos | aditiva |
| `infracoes` | long | Multas | aditiva |
| `infracoes_velocidade` | long | Multas do grupo Velocidade | aditiva |

## agg_municipio_ano

Granularidade: um município em um ano (agregado).

| Coluna | Tipo | Descrição | Aditividade / papel |
|---|---|---|---|
| `codigo_ibge` | string | Código IBGE do município | chave |
| `municipio` | string | Nome do município | atributo |
| `uf` | string | Sigla da UF | atributo |
| `ano` | int | Ano | chave |
| `acidentes` | long | Acidentes | aditiva |
| `mortos` | long | Mortos | aditiva |
| `infracoes` | long | Multas | aditiva |
| `populacao` | long | População do município no ano | não aditiva |
| `taxa_mortos_100k` | double | mortos / população x 100 mil | não aditiva |
