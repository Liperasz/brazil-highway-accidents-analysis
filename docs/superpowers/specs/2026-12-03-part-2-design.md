# Part 2 (Big Data) — design


## Context / intent

Part 1 is done: PRF federal-highway accident records 2007–2025 (~7.4M person rows), cleaned with polars
(`src/cleaning.py`, one function per cleaning decision, `STEPS` dict, pytest), silver
(`people`, `accidents`, `accident_causes`, `population`) and gold (`uf_year`, `municipio_year`, rates per 100k),
report generated from `reports/source/*.json`.

Part 2 (`docs/projeto-etapa-2.md`) asks to move the same theme to a Big Data stack: HDFS + Spark, Bronze/Silver/Gold,
a dimensional DW, a relational and a document serving layer, a Streamlit dashboard and controlled benchmarks,
answering "when is distributed processing worth it, and which storage model serves analytics better".
Hard requirement: **≥ 50M rows**. The user will do it **in parts** and wants to be **asked before every important decision**.

## Decisions taken with the user

| Topic | Decision |
|---|---|
| Reaching 50M rows | Add **PRF fines (multas / autos de infração)**, same source page, annual CSVs on Google Drive, 2007–2025. Anuário PRF 2025 gives ~98M fines in 2007–2025 (1.9M in 2007 → 10.2M in 2025). Together with accidents: ~105M rows. |
| Role of fines in the model | **Second fact table** (fact constellation): `fact_accident_person` + `fact_infraction` sharing conformed dimensions (time, location, highway segment, vehicle). Link is by place/time only (no id links a fine to an accident). New research question: do segments with more enforcement have fewer accidents / deaths? |
| Infrastructure | **Everything local via Docker Compose.** No Supabase / Atlas / Streamlit Cloud / ngrok. **PostgreSQL container** plays the "Supabase" role (schema `dw`, read-only role for the dashboard), **MongoDB container** plays the "Atlas" role (db `dw_<theme>`, read-only + writer users). Streamlit runs locally. Report states this substitution. |
| Serving-layer load | **Everything complete**: all dimensions, aggregates and **both full fact tables** (~105M rows) into both Postgres and MongoDB (no 400 MB cut). |
| Cluster | **1 master + 2 workers**: namenode + resourcemanager on master; datanode + nodemanager on each worker; Spark on YARN; HDFS replication 2. |
| Work split | **Thin end-to-end slice first, then deepen** (parts below), but **executed in one continuous run**: deadline is **2026-12-04 (tomorrow)**, the user wants everything done at once, at **full scope** (fines 2007–2025, full loads), explicitly accepting the risk. |
| Analysis focus | **National with Paraná highlight**: DW and dashboard cover all UFs (UF choropleth with rates), Paraná municipal map/analyses kept as continuity with Part 1. |

## Execution strategy under the one-day deadline (my call)

- Long jobs start as early as possible and run in the background while other work proceeds:
  fines download starts right after the collector is extended; the MongoDB full load is started as soon as the gold exists (can run overnight); Postgres load in parallel only if RAM allows.
- The 2025 slice still goes end-to-end first (it validates the environment and the fines layout before committing hours of compute).
- Failures (Drive throttling, OOM, load not finished) are recorded as results, per the brief; any scope cut (e.g. loading a cut of `fact_infraction`) is **asked to the user first**, never applied silently.
- Benchmarks: ≥5 runs per configuration kept, but the configuration grid is kept small (e.g. fraction {0.1, 0.5, 1.0} × executors {1, 2, 4}) — my call, to fit the time.

## Risks noted

- The brief asks for a published dashboard link and names Supabase/Atlas; the user chose local-only. Worth confirming with the professor; report explains the substitution.
- Fines layout may change between 2007–2025 (official dictionary is from 2016 and lists `dat_infracao`, `uf_infracao`, `num_br_infracao`, `num_km_infracao`, `nom_municipio`, `enquadramento`, `descricao_abreviada`, `especie`, brand/model, measurements). The 2025 slice checks the layout first; if BR/km/municipality are missing in some years, the shared segment dimension and the enforcement × accidents question are re-discussed with the user.

## Consequences of those decisions (to be stated in the report)

- Free-tier limits no longer apply; the "same cut in both DBs" rule becomes "same full data in both DBs".
- Network-latency measurement (`SELECT 1` / `ping`) is near-zero locally; benchmarks use server time (`EXPLAIN ANALYZE`, `explain("executionStats")`) and total time; this is listed as a limitation.
- Full ~105M-row loads are the biggest time/disk risk (MongoDB especially: hours, tens of GB). Loads must be batched, resumable and timed; load time is a reported result. **Fallback (only after asking the user): load a cut of `fact_infraction`.**
- Machine: 14 GB RAM, 8 cores, 573 GB free disk, Docker 29, Java 17 on host, no Spark on host. Running the Hadoop cluster and both DBs at the same time is tight → compose **profiles** (`cluster`, `serving`, `app`) so each part brings up only what it needs; container memory limits documented.

## Approaches considered (work split)

- **A — layer by layer** (statement order). Simple, but integration problems (container networking, Mongo connector, dashboard on two DBs) surface late.
- **B — thin slice first, then deepen. CHOSEN.** One year (2025) flows end-to-end early, so environment problems appear in part 1, matching the brief's advice to set up services early.
- **C — by source** (accidents end-to-end, then fines). Shared dimensions/constellation would be reworked when fines arrive.

## Parts (each one ends runnable and committed; the user is asked before each part's big choices)

1. **Environment + thin slice (2025).** `docker-compose.yml` with profiles; Hadoop master + 2 workers, Spark on YARN, a Spark/Jupyter client container on the same network, Postgres, MongoDB. Document versions, nodes, RAM/cores. 2025 accidents + 2025 fines: raw → HDFS bronze → minimal silver → minimal gold → Postgres → Mongo → Streamlit page with one metric from each DB.
2. **Full Bronze.** Extend `src/collect_prf.py` for the fines dataset (layout changes across years expected, as with accidents); ingestion script puts original files in `/datalake/bronze/prf/<dataset>/ano=YYYY/` with ingestion date and source file; `hdfs fsck` (blocks, replication, size). Metadata table updated.
3. **Silver — accidents in PySpark.** Re-implement every `cleaning.py` step (same `STEPS` keys) in PySpark; explicit `StructType` vs inference timing; IBGE population via broadcast join; ≥1 Spark SQL, ≥1 DataFrame API, ≥1 window transform; partition key justified; validate row counts/nulls/totals against Part 1 silver (must match); `explain()` + Spark UI stages.
4. **Silver — fines.** Short EDA (the Part 1 cycle for a new source), new cleaning decisions with log entries (`problema | decisão | justificativa | linhas afetadas`), harmonize layouts across years, match municipalities with existing lookup (`build_municipality_lookup`, `normalize_name`), derive highway segment (BR + km band) shared with accidents.
5. **Gold / DW.** Constellation schema, grain of each fact, surrogate keys, additive and non-additive measures; ≥4 dims incl. time and geography; register in catalog; ≥3 aggregate tables (e.g. monthly rate per UF, fines × accidents per segment-year); **10 analytical SQL queries** (Part 1 questions + new ones, incl. enforcement × accidents); diagram + gold dictionary.
6. **Serving layer, full load.** `supabase/schema.sql` (kept folder name, targets local Postgres) with PK/FK/indexes, load dims then facts (Spark JDBC or `COPY`), aggregates as materialized views, `supabase/consultas.sql` with `EXPLAIN ANALYZE` on ≥3, sizes. MongoDB: denormalized fact collections with embedded dims + aggregate collections, justified embed vs reference, compound indexes checked with `explain()`, ≥6 of the 10 queries in `mongodb/pipelines.py`, results equal to Postgres and Spark SQL, `db.stats()`. Comparison table of the three.
7. **Benchmarks.** Protocol of the brief (≥5 runs, median/std, warm-up discarded, cache cleared, hardware logged, failures as results) into `benchmarks/resultados.csv`: polars/pandas vs PySpark, Silver vs Gold, Spark SQL vs Postgres vs Mongo, data fraction and executor count (1/2/4).
8. **Visualizations + dashboard.** ≥6 analytical (incl. choropleth with rates and one interactive) and ≥4 performance charts, using `plot_style.apply_style()`; `app/streamlit_app.py` with DB selector, ≥3 filters pushed into the query, ≥3 pages (overview with `st.metric`, analyses with map, performance), response time and source shown, `st.cache_data(ttl)` / `st.cache_resource`, credentials from `st.secrets` (gitignored).
9. **Report, slides, README.** Integrated report (≤20 pages) through the existing JSON → docx/pdf/md pipeline; slides for 15 min; README to bring up the environment and run everything.

## Constraints and conventions

- Keep repo conventions: pt-BR in code comments, report text, CSV columns and logs; flat imports from `src/`; paths from `src/config.py`; new cleaning decision = step function + `STEPS` entry + test.
- Large data never committed; scripts recreate it. `.env` / `secrets.toml` gitignored, `.env.example` committed.
- Commits without Claude co-author trailer (user's global rule).
- Folders from the brief: `spark/`, `hdfs/`, `warehouse/`, `supabase/`, `mongodb/`, `app/`, `benchmarks/`.

## Left to the builder (to be confirmed with the user at the start of each part)

- Exact images/versions (Hadoop 3.x, Spark 3.5/4.x, Postgres 16/17, Mongo 7/8), container memory limits.
- Hive Metastore container vs `spark.catalog` with persistent warehouse in HDFS.
- Where Spark code is written: notebooks in a Jupyter client container vs `spark-submit` scripts in `spark/` called by notebooks.
- Mongo load method (Spark connector vs `pymongo insert_many` batches).
- Exact dimensions list and the 10 queries (proposed in part 5, approved by the user).
- Whether Part 1 notebooks are renumbered into the new numbered sequence.

## Verification

- Part 1: `docker compose --profile cluster up`, `hdfs dfsadmin -report` shows 2 live datanodes, Spark job on YARN reads 2025 from HDFS; Streamlit shows the same metric from Postgres and Mongo.
- Part 3: Spark silver totals/null counts equal Part 1 silver per year (automated check).
- Parts 5–6: the 10 queries return identical results in Spark SQL, Postgres and MongoDB (automated comparison).
- Part 7: `benchmarks/resultados.csv` has ≥5 runs per configuration.
- Each part: notebooks run with `jupyter nbconvert --execute`; `pytest` green.
