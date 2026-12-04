# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Big Data course project (Etapa 1, brief in `docs/projeto-etapa-1.md`): PRF federal-highway accident records for all UFs, 2007–2025 (~7.4M rows), focus on Paraná, joined with IBGE population/municipalities/meshes. Medallion layout: `data/bronze` → `data/silver` → `data/gold`. Everything under `data/` is gitignored and must be recreatable by the scripts.

Part 2 (brief in `docs/projeto-etapa-2.md`, design in `docs/superpowers/specs/`): the same base plus PRF fines (92.2M rows) in a local Docker big-data stack: HDFS + Spark on YARN (Bronze/Silver/Gold), PostgreSQL and MongoDB (local, standing in for Supabase/Atlas), Streamlit dashboard, benchmarks. All Part 2 decisions are in `reports/part2/decisions_part2.md`; append new ones there.

Code comments, report text, CSV column names and log text are in Portuguese (pt-BR); keep that convention when editing `src/`, notebooks and `reports/source/*.json`.

## Commands

All run from the repo root in the conda env `big-data` (Python 3.12, pinned `requirements.txt`).

```bash
python src/collect_prf.py                 # bronze PRF; incremental via data/bronze/prf/_manifest.json hashes
python src/collect_prf.py --force         # redo everything; also --datasets all_causes / --years 2024 2025
python src/collect_ibge.py                # population, municipalities, geojson meshes
python src/build_silver.py                # silver + gold + reports/data_quality/cleaning_log.csv (--years to restrict)
pytest                                    # tests/test_cleaning.py (synthetic DataFrames, no data needed)
pytest tests/test_cleaning.py::test_parse_date_three_formats

# notebooks, in order, from notebooks/
jupyter nbconvert --to notebook --execute --inplace 0X_name.ipynb

# reports (needs LibreOffice for docx -> pdf); same for proposal.json / data_dictionary.json
python reports/source/gerar_relatorio.py reports/source/final_report.json reports/part1/final_report.docx --pdf
python reports/source/verificar_relatorio.py reports/part1/final_report.pdf
python reports/source/to_md.py reports/source/final_report.json reports/markdown/final_report.md
```

Part 2 (needs Docker; Compose profiles `cluster` / `serving` / `app`; never run `cluster` and `serving` together, the host has 14 GB):

```bash
docker compose --profile cluster up -d --build            # HDFS + YARN + spark-client
python src/collect_prf.py --datasets fines                # fines bronze (RAR 2007-2017 extracted via the prf-unar image)
python hdfs/ingest_bronze.py                              # local bronze -> /datalake/bronze in HDFS
# Spark jobs run inside spark-client; full command (--py-files) is in each script header
docker compose exec -T spark-client /opt/spark/bin/spark-submit --master yarn ... spark/silver_accidents.py   # also silver_fines.py, gold.py, run_queries.py, export_gold.py
docker compose --profile cluster down && docker compose --profile serving up -d
python supabase/load_postgres.py                          # COPY from data/gold/part2
python mongodb/load_mongo.py && python mongodb/agg_multas.py
python benchmarks/compare_results.py                      # Spark = PostgreSQL = MongoDB on the 10 queries
python benchmarks/run_benchmarks.py --experiment E1       # E0-E6, appends to benchmarks/resultados.csv
docker compose --profile serving --profile app up -d      # dashboard at http://localhost:8501
pytest -m db                                              # DB tests (serving up); plain `pytest` skips them; Spark tests run in spark-client
python warehouse/draw_diagram.py                          # star diagram figure
python reports/source/gerar_relatorio.py reports/source/integrated_report.json reports/part2/integrated_report.docx --pdf   # integrated report (Parts 1 + 2)
```

## Architecture

- **Imports**: `src/` modules import each other flat (`from config import ...`, `import mappings as mp`); there is no package. Scripts are run as `python src/x.py`; `tests/conftest.py` and each notebook do `sys.path.insert(0, ROOT/'src')`. All paths come from `src/config.py` (resolved from `__file__`, so cwd doesn't matter).
- **Two PRF datasets with different granularity** (`config.PRF_DATASETS`): `by_person` (2007–2016, old BR-Brasil system) and `all_causes` (2017–2025, BAT system, one row per person × cause × accident type). `load.person_view` / `cleaning.select_people` reduce 2017+ to the main cause + first type so both periods are comparable; full causes go to the `accident_causes` silver table. `mappings.py` harmonizes BR-Brasil vocabulary to BAT's.
- **Bronze**: Parquet partitioned by year, `data/bronze/prf/accidents_{dataset}/ano={year}/part-0.parquet`, all columns as raw strings. `load.load_prf(lazy=True)` scans with polars lazily (the EDA relies on this to stay under ~6 GB RAM).
- **Cleaning** (`cleaning.py`): `clean_year` is the per-year pipeline; each step function appends a `log_entry(key, before, after, affected)` whose `key` must exist in the `STEPS` dict (problem / decision / justification text). `build_silver.py` processes one year at a time, writes `silver/{people,accidents,accident_causes}/ano=YYYY/part-0.parquet` plus `silver/population.parquet` (2023 interpolated), then builds `gold/{uf,municipio}_year.parquet` (rates per 100k) and consolidates the log into `reports/data_quality/cleaning_log.csv`. New cleaning decisions = new step function + `STEPS` entry + test.
- **Notebooks**: 01 collection, 02 EDA (produces `reports/data_quality/quality_issues.csv`), 03 cleaning checks, 04 visualizations (figures to `reports/figures/part1/`, style from `plot_style.apply_style()`).
- **Reports layout**: `reports/part1/` and `reports/part2/` hold the deliverables (PDFs, slides, `decisions_part2.md`); figures go to `reports/figures/{part1,part2,performance,dashboard}/`; generated CSV logs to `reports/data_quality/` (`config.DATA_QUALITY_DIR`) and Spark job metrics to `reports/spark_runs/`.
- **Reports**: the source of truth is `reports/source/*.json` (block list: `secao`, `p`, `lista`, ...). PDFs and `reports/markdown/*.md` are generated from it — edit the JSON, then regenerate both; don't hand-edit the PDF or markdown. Intermediate `.docx` is gitignored.

### Part 2

- **Layout**: `docker/` (one image `prf-hadoop-spark` for all Hadoop nodes and the Spark client), `hdfs/` (ingestion), `spark/` (PySpark jobs, `queries.sql`), `warehouse/` (diagram, Gold dictionary, `sizes.csv`), `supabase/` (PostgreSQL schema, queries, loader), `mongodb/` (model, pipelines, loader), `app/` (Streamlit), `benchmarks/`. Spark code is run with `spark-submit` on YARN; notebooks 05-10 only call it and show results.
- **Data flow**: bronze = original CSVs in HDFS (`/datalake/bronze/prf/<set>/ano=YYYY/`, never altered, `_ingestao.csv` log); silver = Parquet partitioned by `ano` (rules re-implemented in `spark/cleaning_spark.py` and `spark/fines_rules.py`, validated against the Part 1 silver with zero differences); gold = constellation with `fato_acidente_pessoa` and `fato_infracao` sharing `dim_tempo/local/trecho/veiculo`, plus `dim_causa/perfil` (accidents) and `dim_infracao` (fines), 3 aggregates, registered in the `dw` catalog (embedded Derby: one Spark session at a time). Unknown members use negative surrogate keys; no fact row is dropped.
- **Serving**: `export_gold.py` writes `data/gold/part2` so the databases load with the cluster off. PostgreSQL schema `dw` (COPY, no B-tree on fact keys on purpose) and MongoDB `dw_acidentes_prf` (dimensions embedded, only `dim_infracao` referenced). The 10 analytical queries exist in three forms (`spark/queries.sql`, `supabase/consultas.sql`, `mongodb/pipelines.py`) and `compare_results.py` must report 10/10 equal.
- **Dashboard**: connection settings come from environment variables (Compose) before `.streamlit/secrets.toml` (host); every filter is applied in the database query; MongoDB queries without UF/year filters scan 92M documents (~1 min).
- **Benchmarks**: 5 repetitions plus a discarded warm-up; Spark times are measured inside an already started app (total spark-submit time is in `observacao`); failures (pandas out of memory in E6) are results, not errors. Known method limits are in `benchmarks/hardware.md` and the report (section 8.3).
- **Language**: Part 2 report, comments and logs are in Portuguese (pt-BR) like Part 1; `reports/source/integrated_report.json` is the source for `reports/part2/integrated_report.pdf` and its markdown.
