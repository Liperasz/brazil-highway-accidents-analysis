-- consultas analíticas do DW no PostgreSQL (schema dw): portadas de spark/queries.sql, mesmos nomes, colunas e arredondamento
-- definições: letalidade = mortos / pessoas envolvidas x 100 (uma linha de fato_acidente_pessoa = uma pessoa);
-- taxa por 100 mil = mortos / população x 100000, com a população dos agregados (agg_uf_mes, agg_municipio_ano);
-- nomes de município vêm do IBGE com sufixo " - UF" e saem sem ele; reais arredondados a 4 casas; toda ordenação cobre todas as chaves de saída

-- name: q01_mortos_por_ano
-- mortos por ano no Brasil (todas as UFs), com pessoas envolvidas, acidentes distintos e letalidade
select
    f.ano,
    count(*) as pessoas,
    count(distinct f.id_acidente) as acidentes,
    sum(f.morto) as mortos,
    round(100.0 * sum(f.morto) / count(*), 4) as letalidade_pct
from dw.fato_acidente_pessoa f
group by f.ano
order by f.ano;

-- name: q02_taxa_mortos_uf_2025
-- ranking das 27 UFs pela taxa de mortos por 100 mil habitantes em 2025 (mortos do ano / população anual da UF)
select
    rank() over (order by round(100000.0 * sum(a.mortos) / max(a.populacao), 4) desc) as posicao,
    a.uf,
    max(a.regiao) as regiao,
    sum(a.mortos) as mortos,
    max(a.populacao) as populacao,
    round(100000.0 * sum(a.mortos) / max(a.populacao), 4) as taxa_mortos_100k
from dw.agg_uf_mes a
where a.ano = 2025
group by a.uf
order by taxa_mortos_100k desc, a.uf;

-- name: q03_mortos_pr_regioes_mes
-- mortos por mês de 2007 a 2025: série "Paraná" e uma série por região do Brasil (as regiões não incluem o Paraná, para não contar duas vezes)
select
    a.ano,
    a.mes,
    case when a.uf = 'PR' then 'Paraná' else a.regiao end as serie,
    sum(a.mortos) as mortos
from dw.agg_uf_mes a
where a.ano between 2007 and 2025
group by a.ano, a.mes, case when a.uf = 'PR' then 'Paraná' else a.regiao end
order by a.ano, a.mes, serie;

-- name: q04_letalidade_por_causa_grupo
-- letalidade por grupo de causa do acidente (pessoas sem causa conhecida entram em "Não informado")
select
    coalesce(c.causa_grupo, 'Não informado') as causa_grupo,
    count(*) as pessoas,
    sum(f.morto) as mortos,
    round(100.0 * sum(f.morto) / count(*), 4) as letalidade_pct
from dw.fato_acidente_pessoa f
join dw.dim_causa c on c.sk_causa = f.sk_causa
group by coalesce(c.causa_grupo, 'Não informado')
order by letalidade_pct desc, causa_grupo;

-- name: q05_letalidade_hora_dia_semana
-- letalidade por hora do dia x dia da semana (descarta pessoas sem hora ou sem data); ordem_dia: 1 = domingo ... 7 = sábado
select
    f.hora,
    case t.dia_semana
        when 'domingo' then 1 when 'segunda-feira' then 2 when 'terça-feira' then 3 when 'quarta-feira' then 4
        when 'quinta-feira' then 5 when 'sexta-feira' then 6 when 'sábado' then 7
    end as ordem_dia,
    t.dia_semana,
    count(*) as pessoas,
    sum(f.morto) as mortos,
    round(100.0 * sum(f.morto) / count(*), 4) as letalidade_pct
from dw.fato_acidente_pessoa f
join dw.dim_tempo t on t.sk_tempo = f.sk_tempo
where f.hora is not null and f.sk_tempo <> -1
group by f.hora, t.dia_semana
order by f.hora, ordem_dia;

-- name: q06_top10_trechos_pr_mortos
-- 10 trechos de 10 km do Paraná com mais mortos entre 2017 e 2025 (desempate: BR e km menores)
select
    a.br,
    a.km_inicio,
    a.km_inicio + 10 as km_fim,
    sum(a.acidentes) as acidentes,
    sum(a.mortos) as mortos
from dw.agg_trecho_ano a
where a.uf = 'PR' and a.ano between 2017 and 2025
group by a.br, a.km_inicio
order by mortos desc, a.br, a.km_inicio
limit 10;

-- name: q07_multas_por_grupo_ano
-- multas por grupo de infração e ano
select
    f.ano,
    coalesce(i.infracao_grupo, 'Não informado') as infracao_grupo,
    sum(f.qtd) as multas
from dw.fato_infracao f
join dw.dim_infracao i on i.sk_infracao = f.sk_infracao
group by f.ano, coalesce(i.infracao_grupo, 'Não informado')
order by f.ano, infracao_grupo;

-- name: q08_fiscalizacao_quartis_trecho
-- fiscalização x acidentes: considera só os anos com multas registradas; os trechos (uf, br, km_inicio) com atividade nesses anos
-- são divididos em quartis (NTILE 4) pelo total de multas, em ordem crescente com desempate por uf, br, km_inicio (quartil 1 = menos multados);
-- media_mortos_trecho_ano = mortos / linhas trecho-ano do quartil
with anos_multa as (
    select ano from dw.agg_trecho_ano group by ano having sum(infracoes) > 0
),
trechos as (
    select
        a.uf, a.br, a.km_inicio,
        sum(a.infracoes) as infracoes,
        sum(a.mortos) as mortos,
        count(*) as trecho_anos
    from dw.agg_trecho_ano a
    join anos_multa m on m.ano = a.ano
    group by a.uf, a.br, a.km_inicio
),
quartis as (
    select t.*, ntile(4) over (order by t.infracoes, t.uf, t.br, t.km_inicio) as quartil
    from trechos t
)
select
    q.quartil,
    count(*) as trechos,
    min(q.infracoes) as min_multas_trecho,
    max(q.infracoes) as max_multas_trecho,
    sum(q.trecho_anos) as trecho_anos,
    sum(q.mortos) as mortos,
    round(1.0 * sum(q.mortos) / sum(q.trecho_anos), 4) as media_mortos_trecho_ano
from quartis q
group by q.quartil
order by q.quartil;

-- name: q09_top10_municipios_pr_taxa_2025
-- 10 municípios do Paraná com maior taxa de mortos por 100 mil habitantes em 2025 (só municípios com 10 mil habitantes ou mais, critério da Parte 1)
select
    replace(m.municipio, ' - ' || m.uf, '') as municipio,
    m.codigo_ibge,
    m.mortos,
    m.populacao,
    round(100000.0 * m.mortos / m.populacao, 4) as taxa_mortos_100k
from dw.agg_municipio_ano m
where m.uf = 'PR' and m.ano = 2025 and m.populacao >= 10000
order by taxa_mortos_100k desc, m.codigo_ibge
limit 10;

-- name: q10_multas_velocidade_x_acidentes_uf_mes
-- multas de velocidade (fato_infracao) x acidentes e mortos (agg_uf_mes) por UF e mês, 2024-2025
with velocidade as (
    select l.uf, t.ano, t.mes, sum(f.qtd) as multas_velocidade
    from dw.fato_infracao f
    join dw.dim_infracao i on i.sk_infracao = f.sk_infracao
    join dw.dim_tempo t on t.sk_tempo = f.sk_tempo
    join dw.dim_local l on l.sk_local = f.sk_local
    where i.infracao_grupo = 'Velocidade' and t.ano between 2024 and 2025
    group by l.uf, t.ano, t.mes
)
select
    a.uf,
    a.ano,
    a.mes,
    coalesce(v.multas_velocidade, 0) as multas_velocidade,
    a.acidentes,
    a.mortos
from dw.agg_uf_mes a
left join velocidade v on v.uf = a.uf and v.ano = a.ano and v.mes = a.mes
where a.ano between 2024 and 2025
order by a.uf, a.ano, a.mes;
