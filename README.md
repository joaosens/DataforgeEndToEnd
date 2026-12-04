# DataForge — End-to-End Data Infrastructure

Complete Medallion Data Engineering platform built around the **Olist Brazilian E-Commerce** dataset, featuring **Bronze -> Silver -> Gold Star Schema** data pipelines, **Great Expectations** quality gates, **Apache Airflow 3.x** orchestration, **PostgreSQL / SQLite** warehouse loading, and **SQL Analytics Marts**.

---

## Architecture Overview

```
Raw CSVs (data/raw/*.csv)
   │
   ▼  [1. Bronze Ingestion]  (src/ingestion/)
*_raw DB tables + data/staging/*_raw.parquet
   │
   ▼  [2. Bronze Validation] (src/validation/validate_raw.py)
Great Expectations Ephemeral Suites & Checkpoints
   │
   ▼  [3. Silver Transforms] (src/transform/)
City canonicalization (Unidecode + RapidFuzz), typing, feature engineering -> data/processed/*_clean.parquet
   │
   ▼  [4. Silver Validation] (src/validation/validate_processed.py)
PK/composite uniqueness, null & domain checks, referential integrity
   │
   ▼  [5. Gold Star Schema]  (src/load/loader.py)
stg_* tables + dim_customers, dim_products, dim_sellers, dim_geolocation, dim_date,
fact_orders, fact_order_items, fact_payments, fact_reviews (+ SQL indexes)
   │
   ▼  [6. Analytics Marts]   (src/analytics/*.sql + runner.py)
mart_delivery_time, mart_revenue_by_category, mart_top_customers, mart_seller_performance
(+ CSV exports in data/warehouse/analytics/)
```

---

## Project Structure

- `src/config.py`: Path resolution, `.env` loading, and dual database engine factory (`auto`, `postgres`, `sqlite`).
- `src/logging_utils.py`: Standardized pipeline logger.
- `src/ingestion/`: Shared CSV-to-Bronze loader (`base.py`) and 9 dataset modules.
- `src/profiling/profiles.py`: Exploratory data profiling helpers.
- `src/validation/`:
  - `validate_raw.py`: Great Expectations 1.x Bronze validation suites for all 9 datasets.
  - `validate_processed.py`: Silver-layer uniqueness, domain, and referential integrity assertions.
- `src/transform/`:
  - `utils.py`: Blocked fuzzy city name normalization (`unidecode` + `rapidfuzz`).
  - `treatment.py`: Silver cleaning & feature engineering (`delivery_days`, `delay_days`, `is_late`, `total_value`, `product_volume_cm3`, `response_hours`, etc.).
- `src/load/loader.py`: Silver staging loader + Gold Star Schema builder and SQL indexer.
- `src/analytics/`: ANSI SQL analytical marts (`delivery_time.sql`, `revenue_by_category.sql`, `top_customers.sql`, `seller_performance.sql`) and `runner.py`.
- `src/pipeline.py` & `src/main.py`: Orchestrator and CLI (`python -m src.main`).
- `dags/pipeline_run.py`: Airflow 3.x TaskFlow DAG (`dataforge_pipeline`) passing lightweight Parquet paths through XCom.
- `docker-compose.yml`: PostgreSQL 16 + containerized pipeline runner.
- `tests/`: Unit and end-to-end integration tests (`test_transforms.py`, `test_validation.py`, `test_warehouse_e2e.py`).

---

## Quick Start

### 1. Environment Setup

Copy `.env.example` to `.env` and adjust credentials if using PostgreSQL:

```bash
cp .env.example .env
```

In `DB_BACKEND=auto` (default), DataForge connects to PostgreSQL when reachable and falls back cleanly to SQLite (`data/warehouse/dataforge.db`) for zero-setup local execution.

### 2. Run the Full End-to-End Pipeline (CLI)

```bash
python -m src.main --stage all --backend sqlite
```

Run a specific stage:

```bash
python -m src.main --stage ingest
python -m src.main --stage validate-raw
python -m src.main --stage transform
python -m src.main --stage validate-silver
python -m src.main --stage load
python -m src.main --stage analytics
```

### 3. Run with Docker Compose (PostgreSQL + Pipeline)

```bash
docker compose up --build
```

### 4. Airflow Orchestration (Astronomer)

The Airflow 3.x DAG is defined in `dags/pipeline_run.py` (`dag_id="dataforge_pipeline"`). Start locally with:

```bash
astro dev start
```

### 5. Run Tests

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

---

## Analytics Marts Generated

| Mart Table / CSV | Description |
|---|---|
| `mart_delivery_time` | Delivered order volume, average delivery/delay days, late orders, and on-time rate (%) per state. |
| `mart_revenue_by_category` | Orders, items sold, GMV, freight, total revenue, avg price, and avg review score per English product category. |
| `mart_top_customers` | Top 100 customers by lifetime value (`customer_unique_id`), order count, AOV, and purchase window. |
| `mart_seller_performance` | Top 100 sellers by revenue with item count, avg review score, and late delivery rate (%). |
