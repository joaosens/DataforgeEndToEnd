# DataForge: End-to-End E-Commerce Data Engineering Pipeline

## Overview
DataForge is an automated, production-oriented ELT pipeline engineered to ingest, validate, standardize, and model complex e-commerce transaction data. Utilizing the Brazilian Olist e-commerce dataset, the project automates multi-source ingestion into PostgreSQL, implements automated data quality enforcement via Great Expectations, and resolves high-entropy geospatial naming variations using fuzzy string matching and heuristic blocking algorithms.

## Architecture & Core Features

### 1. Orchestrated Ingestion & Modular Execution
- **Airflow TaskFlow Architecture:** Orchestrates multi-table extractions (`customers`, `orders`, `order_items`, `payments`, `reviews`, `products`, `sellers`, `geolocation`).
- **Dynamic Ingestion Modules:** Decoupled data extractors stream raw data to a relational staging schema (`*_raw`) using SQLAlchemy and Pandas.

### 2. Automated Data Quality Gate (Great Expectations)
- **Pre-load Validation:** Executes suite checkpoints across raw ingestion layers before triggering downstream processing.
- **Data Integrity Constraints:** Validates non-null constraints, primary/foreign key cardinalities, and geographic invariants (e.g., Brazilian UF states set validation).
- **Data Docs Generation:** Generates automated validation reports on pipeline execution.

### 3. Entity Resolution & Heuristic Normalization
- **Optimized Fuzzy Matching:** Addresses typographical variance and inconsistencies in municipal address data using `rapidfuzz` (Levenshtein distance) paired with `unidecode`.
- **First-Letter Blocking:** Reduces computational complexity from $O(N^2)$ to block-partitioned search spaces before applying fuzzy canonicalization based on regional frequency and state alignment.
- **Geospatial De-duplication:** Consolidates zip-code prefix records into unified centroid coordinates (mean latitude/longitude) and resolved modal geographic attributes.

### 4. Analytical Transformation
- Computes operational order metrics including fulfillment lead time (`delivery_days`) and delivery SLA variance (`delay_days`).
- Prepares normalized dimensional models for downstream analytics (revenue attribution, delivery performance, cohort behavior).

---

## Tech Stack

- **Orchestration:** Apache Airflow, Astro CLI
- **Data Processing & Entity Matching:** Python, Pandas, RapidFuzz, Unidecode
- **Data Quality & Contract Testing:** Great Expectations
- **Database & Storage:** PostgreSQL, SQLAlchemy, Psycopg2
- **Testing & Tooling:** Pytest, Python-dotenv

---

## Directory Structure

```text
dataforge-end-to-end/
├── dags/
│   ├── pipeline_run.py             # Primary Airflow DAG definition
│   └── exampledag.py               # Airflow sanity test DAG
├── src/
│   ├── analytics/                 # Downstream SQL analytical queries
│   ├── ingestion/                 # Table-specific raw ingestion modules
│   ├── profiling/                 # Exploratory data profiling utilities
│   ├── transform/                 # Cleaning, feature engineering, and fuzzy matching
│   ├── validation/                # Great Expectations validation suites & checkpoints
│   └── config.py                   # Centralized paths, DB connections, and engine init
├── tests/
│   └── dags/                      # Pytest suite for DAG integrity and syntax validation
└── airflow_settings.yaml          # Local environment configurations
```

---

## Quickstart

### Prerequisites
- Docker & Docker Compose
- Astro CLI
- Python 3.10+

### 1. Environment Configuration
Create a `.env` file in the project root:
```bash
DB_USER=postgres
DB_PASSWORD=postgres
DB_HOST=localhost
DB_PORT=5432
DB_NAME=dataforge
```

Place the raw Olist CSV datasets into `data/raw/`:
- `olist_customers_dataset.csv`
- `olist_geolocation_dataset.csv`
- `olist_order_items_dataset.csv`
- `olist_order_payments_dataset.csv`
- `olist_order_reviews_dataset.csv`
- `olist_orders_dataset.csv`
- `olist_products_dataset.csv`
- `olist_sellers_dataset.csv`
- `olist_category_name_translation_dataset.csv`

### 2. Launch Local Airflow Environment
```bash
astro dev start
```

### 3. Verify DAG Integrity
```bash
pytest tests/
```

### 4. Run the Pipeline
Access the Airflow UI at `http://localhost:8080`, unpause `dataforge_pipeline`, and trigger execution. The DAG will orchestrate raw data ingestion into PostgreSQL, enforce Great Expectations data quality gates, and generate normalized tables.