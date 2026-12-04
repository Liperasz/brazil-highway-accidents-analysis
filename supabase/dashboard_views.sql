-- pré-agregações do painel redesenhado (views materializadas em dw), construídas a partir dos fatos já carregados
-- cada bloco "-- view: nome" é executado e cronometrado por build_dashboard_views.py (DROP + CREATE: idempotente)
-- os acidentes são contados por (ano, id_acidente): o id se repete entre anos e causa, local, data e hora são constantes por acidente,
-- então a contagem distinta dentro de cada célula é aditiva entre células
-- membros "não informado" viram o texto 'Não informado'; multas sem hora ou sem enquadramento ficam fora dos cubos que usam esses campos

-- view: mv_acid_hora
DROP MATERIALIZED VIEW IF EXISTS dw.mv_acid_hora;
CREATE MATERIALIZED VIEW dw.mv_acid_hora AS
SELECT l.uf, f.ano, t.dia_semana, f.hora, coalesce(c.causa_grupo, 'Não informado') AS causa_grupo,
       count(DISTINCT f.id_acidente) AS acidentes, count(*) AS pessoas, sum(f.morto) AS mortos
FROM dw.fato_acidente_pessoa f JOIN dw.dim_local l ON l.sk_local = f.sk_local JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo
     JOIN dw.dim_causa c ON c.sk_causa = f.sk_causa
WHERE l.uf IS NOT NULL AND t.dia_semana IS NOT NULL
GROUP BY l.uf, f.ano, t.dia_semana, f.hora, coalesce(c.causa_grupo, 'Não informado');
CREATE INDEX ix_mv_acid_hora ON dw.mv_acid_hora (uf, ano);

-- view: mv_acid_mes_tipo
DROP MATERIALIZED VIEW IF EXISTS dw.mv_acid_mes_tipo;
CREATE MATERIALIZED VIEW dw.mv_acid_mes_tipo AS
SELECT l.uf, f.ano, t.mes, coalesce(c.causa_grupo, 'Não informado') AS causa_grupo,
       coalesce(c.tipo_acidente_grupo, 'Não informado') AS tipo_acidente_grupo,
       count(DISTINCT f.id_acidente) AS acidentes, count(*) AS pessoas, sum(f.morto) AS mortos,
       sum(f.ferido_grave) AS feridos_graves, sum(f.ferido_leve) AS feridos_leves
FROM dw.fato_acidente_pessoa f JOIN dw.dim_local l ON l.sk_local = f.sk_local JOIN dw.dim_tempo t ON t.sk_tempo = f.sk_tempo
     JOIN dw.dim_causa c ON c.sk_causa = f.sk_causa
WHERE l.uf IS NOT NULL AND t.mes IS NOT NULL
GROUP BY l.uf, f.ano, t.mes, coalesce(c.causa_grupo, 'Não informado'), coalesce(c.tipo_acidente_grupo, 'Não informado');
CREATE INDEX ix_mv_acid_mes_tipo ON dw.mv_acid_mes_tipo (uf, ano);

-- view: mv_acid_perfil
DROP MATERIALIZED VIEW IF EXISTS dw.mv_acid_perfil;
CREATE MATERIALIZED VIEW dw.mv_acid_perfil AS
SELECT l.uf, f.ano, coalesce(c.causa_grupo, 'Não informado') AS causa_grupo,
       coalesce(p.tipo_envolvido, 'Não informado') AS tipo_envolvido, coalesce(p.faixa_etaria, 'Não informado') AS faixa_etaria,
       coalesce(p.sexo, 'Não informado') AS sexo, count(*) AS pessoas, sum(f.morto) AS mortos
FROM dw.fato_acidente_pessoa f JOIN dw.dim_local l ON l.sk_local = f.sk_local JOIN dw.dim_causa c ON c.sk_causa = f.sk_causa
     JOIN dw.dim_perfil p ON p.sk_perfil = f.sk_perfil
WHERE l.uf IS NOT NULL
GROUP BY l.uf, f.ano, coalesce(c.causa_grupo, 'Não informado'), coalesce(p.tipo_envolvido, 'Não informado'),
         coalesce(p.faixa_etaria, 'Não informado'), coalesce(p.sexo, 'Não informado');
CREATE INDEX ix_mv_acid_perfil ON dw.mv_acid_perfil (uf, ano);

-- view: mv_acid_veiculo
DROP MATERIALIZED VIEW IF EXISTS dw.mv_acid_veiculo;
CREATE MATERIALIZED VIEW dw.mv_acid_veiculo AS
SELECT l.uf, f.ano, coalesce(c.causa_grupo, 'Não informado') AS causa_grupo, coalesce(v.veiculo_grupo, 'Não informado') AS veiculo_grupo,
       count(*) AS pessoas, sum(f.morto) AS mortos
FROM dw.fato_acidente_pessoa f JOIN dw.dim_local l ON l.sk_local = f.sk_local JOIN dw.dim_causa c ON c.sk_causa = f.sk_causa
     JOIN dw.dim_veiculo v ON v.sk_veiculo = f.sk_veiculo
WHERE l.uf IS NOT NULL
GROUP BY l.uf, f.ano, coalesce(c.causa_grupo, 'Não informado'), coalesce(v.veiculo_grupo, 'Não informado');
CREATE INDEX ix_mv_acid_veiculo ON dw.mv_acid_veiculo (uf, ano);

-- view: mv_acid_municipio
DROP MATERIALIZED VIEW IF EXISTS dw.mv_acid_municipio;
CREATE MATERIALIZED VIEW dw.mv_acid_municipio AS
SELECT l.codigo_ibge, l.uf, f.ano, coalesce(c.causa_grupo, 'Não informado') AS causa_grupo,
       count(DISTINCT f.id_acidente) AS acidentes, sum(f.morto) AS mortos
FROM dw.fato_acidente_pessoa f JOIN dw.dim_local l ON l.sk_local = f.sk_local JOIN dw.dim_causa c ON c.sk_causa = f.sk_causa
WHERE l.uf IS NOT NULL AND l.codigo_ibge IS NOT NULL
GROUP BY l.codigo_ibge, l.uf, f.ano, coalesce(c.causa_grupo, 'Não informado');
CREATE INDEX ix_mv_acid_municipio ON dw.mv_acid_municipio (uf, ano);

-- view: mv_multas_uf_ano_hora
DROP MATERIALIZED VIEW IF EXISTS dw.mv_multas_uf_ano_hora;
CREATE MATERIALIZED VIEW dw.mv_multas_uf_ano_hora AS
SELECT l.uf, f.ano, f.hora, coalesce(i.infracao_grupo, 'Não informado') AS infracao_grupo, sum(f.qtd) AS multas
FROM dw.fato_infracao f JOIN dw.dim_local l ON l.sk_local = f.sk_local JOIN dw.dim_infracao i ON i.sk_infracao = f.sk_infracao
WHERE l.uf IS NOT NULL AND f.hora IS NOT NULL
GROUP BY l.uf, f.ano, f.hora, coalesce(i.infracao_grupo, 'Não informado');
CREATE INDEX ix_mv_multas_hora ON dw.mv_multas_uf_ano_hora (uf, ano);

-- view: mv_multas_uf_ano_enquadramento
DROP MATERIALIZED VIEW IF EXISTS dw.mv_multas_uf_ano_enquadramento;
CREATE MATERIALIZED VIEW dw.mv_multas_uf_ano_enquadramento AS
SELECT l.uf, f.ano, i.enquadramento, coalesce(i.infracao_grupo, 'Não informado') AS infracao_grupo, i.descricao, sum(f.qtd) AS multas
FROM dw.fato_infracao f JOIN dw.dim_local l ON l.sk_local = f.sk_local JOIN dw.dim_infracao i ON i.sk_infracao = f.sk_infracao
WHERE l.uf IS NOT NULL AND i.enquadramento IS NOT NULL
GROUP BY l.uf, f.ano, i.enquadramento, coalesce(i.infracao_grupo, 'Não informado'), i.descricao;
CREATE INDEX ix_mv_multas_enq ON dw.mv_multas_uf_ano_enquadramento (uf, ano);

-- view: mv_multas_excesso
-- faixas de 5 km/h de excesso verificado (0 = 0-5 ... 11 = 55-60; 12 = 60+); só multas de velocidade com excesso informado
DROP MATERIALIZED VIEW IF EXISTS dw.mv_multas_excesso;
CREATE MATERIALIZED VIEW dw.mv_multas_excesso AS
SELECT l.uf, f.ano, least(floor(f.excesso_verificado / 5), 12)::int AS faixa_ordem, sum(f.qtd) AS multas
FROM dw.fato_infracao f JOIN dw.dim_local l ON l.sk_local = f.sk_local JOIN dw.dim_infracao i ON i.sk_infracao = f.sk_infracao
WHERE l.uf IS NOT NULL AND i.infracao_grupo = 'Velocidade' AND f.excesso_verificado IS NOT NULL AND f.excesso_verificado >= 0
GROUP BY l.uf, f.ano, least(floor(f.excesso_verificado / 5), 12)::int;
CREATE INDEX ix_mv_multas_excesso ON dw.mv_multas_excesso (uf, ano);

-- view: permissoes
GRANT SELECT ON ALL TABLES IN SCHEMA dw TO painel;
ANALYZE;
