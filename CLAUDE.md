# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Big Data course project (Etapa 1, brief in `docs/projeto-etapa-1.md`): PRF federal-highway accident records for all UFs, 2007–2025 (~7.4M rows), focus on Paraná, joined with IBGE population/municipalities/meshes. Medallion layout: `data/bronze` → `data/silver` → `data/gold`. Everything under `data/` is gitignored and must be recreatable by the scripts.

Code comments, report text, CSV column names and log text are in Portuguese (pt-BR); keep that convention when editing `src/`, notebooks and `reports/source/*.json`.

## Commands

All run from the repo root in the conda env `big-data` (Python 3.12, pinned `requirements.txt`).

```bash
python src/collect_prf.py                 # bronze PRF; incremental via data/bronze/prf/_manifest.json hashes
python src/collect_prf.py --force         # redo everything; also --datasets all_causes / --years 2024 2025
python src/collect_ibge.py                # population, municipalities, geojson meshes
python src/build_silver.py                # silver + gold + reports/cleaning_log.csv (--years to restrict)
pytest                                    # tests/test_cleaning.py (synthetic DataFrames, no data needed)
pytest tests/test_cleaning.py::test_parse_date_three_formats

# notebooks, in order, from notebooks/
jupyter nbconvert --to notebook --execute --inplace 0X_name.ipynb

# reports (needs LibreOffice for docx -> pdf); same for proposal.json / data_dictionary.json
python reports/source/gerar_relatorio.py reports/source/final_report.json reports/final_report.docx --pdf
python reports/source/verificar_relatorio.py reports/final_report.pdf
python reports/source/to_md.py reports/source/final_report.json reports/markdown/final_report.md
```

## Architecture

- **Imports**: `src/` modules import each other flat (`from config import ...`, `import mappings as mp`); there is no package. Scripts are run as `python src/x.py`; `tests/conftest.py` and each notebook do `sys.path.insert(0, ROOT/'src')`. All paths come from `src/config.py` (resolved from `__file__`, so cwd doesn't matter).
- **Two PRF datasets with different granularity** (`config.PRF_DATASETS`): `by_person` (2007–2016, old BR-Brasil system) and `all_causes` (2017–2025, BAT system, one row per person × cause × accident type). `load.person_view` / `cleaning.select_people` reduce 2017+ to the main cause + first type so both periods are comparable; full causes go to the `accident_causes` silver table. `mappings.py` harmonizes BR-Brasil vocabulary to BAT's.
- **Bronze**: Parquet partitioned by year, `data/bronze/prf/accidents_{dataset}/ano={year}/part-0.parquet`, all columns as raw strings. `load.load_prf(lazy=True)` scans with polars lazily (the EDA relies on this to stay under ~6 GB RAM).
- **Cleaning** (`cleaning.py`): `clean_year` is the per-year pipeline; each step function appends a `log_entry(key, before, after, affected)` whose `key` must exist in the `STEPS` dict (problem / decision / justification text). `build_silver.py` processes one year at a time, writes `silver/{people,accidents,accident_causes}/ano=YYYY/part-0.parquet` plus `silver/population.parquet` (2023 interpolated), then builds `gold/{uf,municipio}_year.parquet` (rates per 100k) and consolidates the log into `reports/cleaning_log.csv`. New cleaning decisions = new step function + `STEPS` entry + test.
- **Notebooks**: 01 collection, 02 EDA (produces `reports/quality_issues.csv`), 03 cleaning checks, 04 visualizations (figures to `reports/figures/`, style from `plot_style.apply_style()`).
- **Reports**: the source of truth is `reports/source/*.json` (block list: `secao`, `p`, `lista`, ...). PDFs and `reports/markdown/*.md` are generated from it — edit the JSON, then regenerate both; don't hand-edit the PDF or markdown. Intermediate `.docx` is gitignored.
