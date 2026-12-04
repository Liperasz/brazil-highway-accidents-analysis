-- depois da carga: chaves primárias, índices, chaves estrangeiras (NOT VALID + VALIDATE), views materializadas, ANALYZE
-- idempotente: pode rodar de novo sem erro
SET search_path = dw;
SET maintenance_work_mem = '512MB';

DO $$
DECLARE d text;
BEGIN
    FOREACH d IN ARRAY ARRAY['tempo','local','trecho','veiculo','causa','perfil','infracao'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'pk_dim_' || d AND connamespace = 'dw'::regnamespace) THEN
            EXECUTE format('ALTER TABLE dw.dim_%1$s ADD CONSTRAINT pk_dim_%1$s PRIMARY KEY (sk_%1$s)', d);
        END IF;
    END LOOP;
END $$;

-- índices dos fatos: BRIN pequenos (as linhas entram ordenadas por ano); B-tree em sk_tempo/sk_local foi descartado (o planejador escolhia nested loop com I/O aleatório, 10x mais lento que varredura + hash join)
CREATE INDEX IF NOT EXISTS ix_fap_ano ON fato_acidente_pessoa USING brin (ano);
CREATE INDEX IF NOT EXISTS ix_fi_ano ON fato_infracao USING brin (ano);
CREATE INDEX IF NOT EXISTS ix_fi_infracao ON fato_infracao (sk_infracao);
CREATE INDEX IF NOT EXISTS ix_agg_uf_mes ON agg_uf_mes (uf, ano, mes);
CREATE INDEX IF NOT EXISTS ix_agg_trecho ON agg_trecho_ano (uf, ano, br, km_inicio);
CREATE INDEX IF NOT EXISTS ix_agg_mun ON agg_municipio_ano (uf, ano);

-- chaves estrangeiras: NOT VALID (não varre) e depois VALIDATE (varre sem bloquear escritas)
DO $$
DECLARE r record;
BEGIN
    FOR r IN
        SELECT * FROM (VALUES
            ('fato_acidente_pessoa','sk_tempo','dim_tempo'), ('fato_acidente_pessoa','sk_local','dim_local'),
            ('fato_acidente_pessoa','sk_trecho','dim_trecho'), ('fato_acidente_pessoa','sk_veiculo','dim_veiculo'),
            ('fato_acidente_pessoa','sk_causa','dim_causa'), ('fato_acidente_pessoa','sk_perfil','dim_perfil'),
            ('fato_infracao','sk_tempo','dim_tempo'), ('fato_infracao','sk_local','dim_local'),
            ('fato_infracao','sk_trecho','dim_trecho'), ('fato_infracao','sk_veiculo','dim_veiculo'),
            ('fato_infracao','sk_infracao','dim_infracao')
        ) AS t(fato, coluna, dim)
    LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_' || r.fato || '_' || r.coluna AND connamespace = 'dw'::regnamespace) THEN
            EXECUTE format('ALTER TABLE dw.%I ADD CONSTRAINT %I FOREIGN KEY (%I) REFERENCES dw.%I (%I) NOT VALID',
                           r.fato, 'fk_' || r.fato || '_' || r.coluna, r.coluna, r.dim, r.coluna);
        END IF;
        EXECUTE format('ALTER TABLE dw.%I VALIDATE CONSTRAINT %I', r.fato, 'fk_' || r.fato || '_' || r.coluna);
    END LOOP;
END $$;

-- views materializadas para o painel (resumos dos fatos; os agregados do gold ficam nas tabelas agg_*)
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_agg_causa_ano AS
SELECT f.ano, coalesce(c.causa_grupo, 'Não informado') AS causa_grupo,
       count(*) AS pessoas, sum(f.morto) AS mortos
FROM fato_acidente_pessoa f JOIN dim_causa c ON c.sk_causa = f.sk_causa
GROUP BY f.ano, coalesce(c.causa_grupo, 'Não informado');

CREATE MATERIALIZED VIEW IF NOT EXISTS mv_agg_multas_grupo_ano AS
SELECT f.ano, coalesce(i.infracao_grupo, 'Não informado') AS infracao_grupo, sum(f.qtd) AS multas
FROM fato_infracao f JOIN dim_infracao i ON i.sk_infracao = f.sk_infracao
GROUP BY f.ano, coalesce(i.infracao_grupo, 'Não informado');

CREATE MATERIALIZED VIEW IF NOT EXISTS mv_agg_uf_ano AS
SELECT uf, max(regiao) AS regiao, ano, sum(acidentes) AS acidentes, sum(mortos) AS mortos, sum(infracoes) AS infracoes,
       max(populacao) AS populacao,
       round(100000.0 * sum(mortos) / nullif(max(populacao), 0), 4) AS taxa_mortos_100k
FROM agg_uf_mes GROUP BY uf, ano;

-- multas por UF, grupo de infração e ano (painel: gráfico de multas por grupo com filtro de UF, sem varrer 92 milhões de linhas)
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_agg_multas_uf_grupo_ano AS
SELECT l.uf, f.ano, coalesce(i.infracao_grupo, 'Não informado') AS infracao_grupo, sum(f.qtd) AS multas
FROM fato_infracao f JOIN dim_local l ON l.sk_local = f.sk_local JOIN dim_infracao i ON i.sk_infracao = f.sk_infracao
GROUP BY l.uf, f.ano, coalesce(i.infracao_grupo, 'Não informado');

GRANT SELECT ON ALL TABLES IN SCHEMA dw TO painel;
ANALYZE;
