# Modelo de documentos do MongoDB (camada de serviço)

O MongoDB local (imagem `mongo:8`, banco `dw_acidentes_prf`) faz o papel do Atlas e serve o painel com consultas de leitura sobre o gold. A carga é feita por `mongodb/load_mongo.py` a partir dos Parquet em `data/gold/part2/`, sem Spark: as dimensões (pequenas) são lidas em memória e embutidas em cada documento de fato.

## Coleções

| Coleção | Documentos | Conteúdo |
|---|---|---|
| `acidentes_pessoas` | 4.878.875 | um documento por pessoa envolvida (linha de `fato_acidente_pessoa`) |
| `infracoes` | 92.215.555 | um documento por multa (linha de `fato_infracao`) |
| `agg_uf_mes`, `agg_trecho_ano`, `agg_municipio_ano` | 6.156 / 121.133 / 39.665 | agregados do gold, planos (uma linha do Parquet = um documento) |
| `agg_multas_uf_grupo_ano` | 3.037 | multas por UF, grupo de infração e ano (criada por `mongodb/agg_multas.py`; serve o painel sem varrer `infracoes`) |
| `dim_infracao` | 1.090 | descrição completa de cada enquadramento, referenciada por `infracao.sk` |
| `_carga` | uma por arquivo Parquet | estado da carga (retomada) |

Documento de `acidentes_pessoas` (campos nulos são omitidos):

```json
{"_id": "2024-2-10", "id_acidente": 123, "hora": 14,
 "tempo": {"data": ISODate("2024-01-05"), "ano": 2024, "mes": 1, "dia_semana": "sexta-feira", "fim_de_semana": false},
 "local": {"codigo_ibge": "4106902", "municipio": "Curitiba", "uf": "PR", "regiao": "Sul"},
 "trecho": {"br": 277, "km_inicio": 120}, "veiculo": {"grupo": "Motocicleta"},
 "causa": {"causa": "...", "grupo": "...", "tipo": "...", "tipo_grupo": "..."},
 "perfil": {"tipo": "Condutor", "faixa_etaria": "25-34", "sexo": "Masculino"},
 "medidas": {"morto": 1, "ferido_grave": 0, "ferido_leve": 0, "ileso": 0, "idade": 31}}
```

Em `infracoes` não há `causa` nem `perfil`; há `infracao: {sk, enquadramento, grupo}`, `abordagem`, `veiculo_estrangeiro` e `medidas: {qtd, excesso_verificado, medicao_considerada}`.

## Embutir ou referenciar

**Embutimos todas as dimensões nos fatos.** Justificativas:

- As dimensões são minúsculas (de 8 a 6.941 linhas; a maior, `dim_local`, tem 5.599) e somente leitura, então a duplicação não cria risco de inconsistência: o gold é recarregado inteiro, nunca atualizado parcialmente.
- Toda consulta do painel precisa de pelo menos uma dimensão (ano, UF, grupo de causa, grupo de infração). Sem embutir, cada consulta exigiria `$lookup` sobre dezenas de milhões de documentos, que o MongoDB executa como laço de consultas e não escala; embutidos, os filtros e agrupamentos usam índices diretamente.
- O custo é espaço: cada documento repete os atributos. A compressão do WiredTiger (snappy) e o fato de que os sub-documentos são repetitivos reduzem o impacto (tamanhos medidos em `warehouse/sizes.csv`).
- Membros "não informado" (chave substituta negativa, sem atributos) não geram sub-documento; ausência do campo equivale a "Não informado" nas consultas (`$ifNull`). Exceção: `tempo` sempre existe e leva ao menos `ano` (a partição do fato), para que as contagens por ano coincidam com as do SQL. O sufixo " - UF" do nome do município é removido, mantendo `codigo_ibge`.

**Referenciamos apenas a descrição da infração.** `dim_infracao.descricao` tem em média 67 caracteres; repeti-la em 92 milhões de documentos aumentaria muito o armazenamento e o tráfego sem ser usada em nenhuma agregação. Ela fica na coleção `dim_infracao` (`_id` = `sk_infracao`) e os documentos guardam `infracao.sk`, `enquadramento` e `grupo` (os campos que filtros e agrupamentos usam).

**Agregados planos.** `agg_uf_mes`, `agg_trecho_ano` e `agg_municipio_ano` já trazem a população e as taxas; são lidos inteiros ou com filtro por `uf`/`ano` e não precisam de aninhamento.

## Identificador e idempotência

`_id` = `"<ano>-<parte>-<n>"`, em que `parte` é o número do arquivo Parquet da partição e `n` a posição da linha nele. O gold não tem chave natural nas multas (há linhas idênticas), então a posição é o que torna o identificador único e determinístico: recarregar o mesmo arquivo gera os mesmos `_id`, e as duplicatas (erro 11000) são ignoradas em `insert_many(ordered=False)`. A coleção `_carga` guarda, por arquivo, o estado (`parcial`/`ok`) e a quantidade de linhas gravadas; uma carga interrompida retoma do último ponto de controle (a cada 50 lotes de 10 mil) e arquivos concluídos são pulados. Se o gold for reexportado com outra ordem de linhas, a coleção deve ser recriada.

## Índices (criados após a carga)

| Coleção | Índice | Atende |
|---|---|---|
| fatos | `{tempo.ano, local.uf}` | filtros por período e UF do painel |
| fatos | `{local.uf, tempo.ano, tempo.mes}` | séries mensais por UF |
| fatos | `{trecho.br, trecho.km_inicio, local.uf}` | consultas por trecho |
| `infracoes` | `{infracao.grupo, tempo.ano}` | q07 (multas por grupo e ano), coberto pelo índice |
| `infracoes` | `{infracao.grupo, tempo.ano, local.uf, tempo.mes}` | q10 (multas de velocidade por UF e mês), coberto pelo índice |
| agregados | `{ano, uf}` / `{uf, ano}` | filtros dos agregados |

O uso dos índices é verificado com `explain("executionStats")`; os resumos ficam em `mongodb/explain/`.

## Limites do modelo

O MongoDB não tem `NTILE`; a q08 calcula os quartis com `$setWindowFields` (`$documentNumber` e contagem total) e a fórmula do NTILE. A q10 busca as multas por UF/mês com `$lookup` correlacionado de cerca de 54 consultas indexadas e contagem coberta pelo índice (pequeno, ao contrário de um `$lookup` por documento). Letalidade e taxas são calculadas em tempo de consulta e arredondadas com `$round` a 4 casas.

## Resultados do explain (`mongodb/explain/`)

Consultas com filtro do painel usam índice: q01 com `ufs=PR` e anos 2020-2025 e q05 com `ufs=PR` fazem `IXSCAN` em `{local.uf, tempo.ano, tempo.mes}`; q07 filtrada por `Velocidade` e `PR` faz `IXSCAN` coberto (3,8 milhões de chaves, 0 documentos lidos, cerca de 5 s) e a busca interna da q10 faz `COUNT_SCAN` em 34 mil chaves. As consultas sem filtro (q01, q04 e q07 completas) leem a coleção inteira (`COLLSCAN`, de 3 s a 70 s): agrupar todos os documentos não tem seletividade, e forçar o índice na q07 (`hint`) não foi mais rápido (81 s contra 66 s).
