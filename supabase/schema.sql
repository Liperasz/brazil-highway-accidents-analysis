-- esquema do DW no PostgreSQL (schema dw, criado em docker/postgres/01-init.sh); idempotente
-- chaves primárias, índices e chaves estrangeiras entram depois da carga (supabase/post_load.sql)
CREATE SCHEMA IF NOT EXISTS dw;

-- controle de carga: uma linha por (tabela, partição) concluída; permite retomar
CREATE TABLE IF NOT EXISTS dw._carga (
    tabela       text        NOT NULL,
    particao     text        NOT NULL,
    linhas       bigint      NOT NULL,
    segundos     numeric(10,2) NOT NULL,
    concluido_em timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tabela, particao)
);

CREATE TABLE IF NOT EXISTS dw.dim_tempo (
    sk_tempo      integer,
    data          date,
    ano           smallint,
    mes           smallint,
    ano_mes       date,
    trimestre     smallint,
    dia_semana    text,
    fim_de_semana boolean
);

CREATE TABLE IF NOT EXISTS dw.dim_local (
    sk_local    integer,
    codigo_ibge text,
    municipio   text,
    uf          text,
    regiao      text
);

CREATE TABLE IF NOT EXISTS dw.dim_trecho (
    sk_trecho  integer,
    uf         text,
    br         smallint,
    km_inicio  integer,
    km_fim     integer
);

CREATE TABLE IF NOT EXISTS dw.dim_veiculo (
    sk_veiculo    integer,
    veiculo_grupo text
);

CREATE TABLE IF NOT EXISTS dw.dim_causa (
    sk_causa            integer,
    causa_acidente      text,
    causa_grupo         text,
    tipo_acidente       text,
    tipo_acidente_grupo text
);

CREATE TABLE IF NOT EXISTS dw.dim_perfil (
    sk_perfil      integer,
    tipo_envolvido text,
    faixa_etaria   text,
    sexo           text
);

CREATE TABLE IF NOT EXISTS dw.dim_infracao (
    sk_infracao   integer,
    enquadramento text,
    descricao     text,
    infracao_grupo text
);

CREATE TABLE IF NOT EXISTS dw.fato_acidente_pessoa (
    id_acidente  bigint,
    pesid        bigint,
    sk_tempo     integer,
    sk_local     integer,
    sk_trecho    integer,
    sk_veiculo   integer,
    sk_causa     integer,
    sk_perfil    integer,
    hora         smallint,
    morto        smallint,
    ferido_grave smallint,
    ferido_leve  smallint,
    ileso        smallint,
    idade        smallint,
    ano          smallint
);

CREATE TABLE IF NOT EXISTS dw.fato_infracao (
    sk_tempo            integer,
    sk_local            integer,
    sk_trecho           integer,
    sk_veiculo          integer,
    sk_infracao         integer,
    hora                smallint,
    abordagem           boolean,
    veiculo_estrangeiro boolean,
    qtd                 smallint,
    excesso_verificado  double precision,
    medicao_considerada double precision,
    ano                 smallint
);

CREATE TABLE IF NOT EXISTS dw.agg_uf_mes (
    uf                  text,
    regiao              text,
    ano                 smallint,
    mes                 smallint,
    acidentes           bigint,
    pessoas             bigint,
    mortos              bigint,
    feridos             bigint,
    infracoes           bigint,
    populacao           bigint,
    taxa_mortos_100k    numeric(12,4),
    taxa_infracoes_100k numeric(12,4)
);

CREATE TABLE IF NOT EXISTS dw.agg_trecho_ano (
    uf                   text,
    br                   smallint,
    km_inicio            integer,
    ano                  smallint,
    acidentes            bigint,
    mortos               bigint,
    infracoes            bigint,
    infracoes_velocidade bigint
);

CREATE TABLE IF NOT EXISTS dw.agg_municipio_ano (
    codigo_ibge      text,
    municipio        text,
    uf               text,
    ano              smallint,
    acidentes        bigint,
    mortos           bigint,
    infracoes        bigint,
    populacao        bigint,
    taxa_mortos_100k numeric(12,4)
);
