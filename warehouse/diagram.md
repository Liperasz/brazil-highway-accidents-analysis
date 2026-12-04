# Diagrama do data warehouse (gold)

Constelação de fatos: duas tabelas fato (acidentes por pessoa e multas) compartilham as dimensões de tempo, local, trecho e veículo. Causa e perfil são exclusivas dos acidentes; infração é exclusiva das multas. As chaves `-1` (e `-<código IBGE da UF>` em `dim_local`) são os membros "não informado".

```mermaid
erDiagram
    dim_tempo ||--o{ fato_acidente_pessoa : sk_tempo
    dim_local ||--o{ fato_acidente_pessoa : sk_local
    dim_trecho ||--o{ fato_acidente_pessoa : sk_trecho
    dim_veiculo ||--o{ fato_acidente_pessoa : sk_veiculo
    dim_causa ||--o{ fato_acidente_pessoa : sk_causa
    dim_perfil ||--o{ fato_acidente_pessoa : sk_perfil
    dim_tempo ||--o{ fato_infracao : sk_tempo
    dim_local ||--o{ fato_infracao : sk_local
    dim_trecho ||--o{ fato_infracao : sk_trecho
    dim_veiculo ||--o{ fato_infracao : sk_veiculo
    dim_infracao ||--o{ fato_infracao : sk_infracao

    fato_acidente_pessoa {
        long id_acidente "degenerada"
        long pesid "degenerada"
        int sk_tempo FK
        int sk_local FK
        int sk_trecho FK
        int sk_veiculo FK
        int sk_causa FK
        int sk_perfil FK
        int hora
        smallint morto
        smallint ferido_grave
        smallint ferido_leve
        smallint ileso
        smallint idade
        int ano "partição"
    }
    fato_infracao {
        int sk_tempo FK
        int sk_local FK
        int sk_trecho FK
        int sk_veiculo FK
        int sk_infracao FK
        int hora
        boolean abordagem
        boolean veiculo_estrangeiro
        smallint qtd
        double excesso_verificado
        double medicao_considerada
        int ano "partição"
    }
    dim_tempo {
        int sk_tempo PK "yyyymmdd"
        date data
        int ano
        int mes
        date ano_mes
        int trimestre
        string dia_semana
        boolean fim_de_semana
    }
    dim_local {
        int sk_local PK
        string codigo_ibge
        string municipio
        string uf
        string regiao
    }
    dim_trecho {
        int sk_trecho PK
        string uf
        short br
        int km_inicio
        int km_fim
    }
    dim_veiculo {
        int sk_veiculo PK
        string veiculo_grupo
    }
    dim_causa {
        int sk_causa PK
        string causa_acidente
        string causa_grupo
        string tipo_acidente
        string tipo_acidente_grupo
    }
    dim_perfil {
        int sk_perfil PK
        string tipo_envolvido
        string faixa_etaria
        string sexo
    }
    dim_infracao {
        int sk_infracao PK
        string enquadramento
        string descricao
        string infracao_grupo
    }
```

## Agregados

Tabelas pré-calculadas a partir da silver (não ligadas por chave substituta às dimensões, para consultas rápidas do painel):

- `agg_uf_mes`: uma linha por UF, ano e mês, com população anual da UF e taxas por 100 mil habitantes.
- `agg_trecho_ano`: uma linha por trecho de 10 km (`uf`, `br`, `km_inicio`) e ano, com acidentes, mortos e multas (inclusive de velocidade).
- `agg_municipio_ano`: uma linha por município e ano, com população e taxa de mortos por 100 mil habitantes.
