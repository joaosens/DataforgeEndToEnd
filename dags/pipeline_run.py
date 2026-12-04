"""Airflow 3.x DAG orchestrating the DataForge Medallion E2E pipeline."""

from __future__ import annotations

from typing import Dict

import pandas as pd
from airflow.sdk import dag, task
from pendulum import datetime

from src.analytics.runner import run_analytics
from src.config import PROCESSED_DIR, STAGING_DIR, get_engine
from src.ingestion.base import DATASET_REGISTRY, ingest_all
from src.load.loader import load_warehouse_all
from src.transform.treatment import transform_all
from src.validation.validate_processed import validate_silver_datasets
from src.validation.validate_raw import validate_all_raw


@dag(
    dag_id="dataforge_pipeline",
    schedule="@daily",
    start_date=datetime(2025, 1, 1),
    catchup=False,
    default_args={"owner": "dataforge", "retries": 2},
    tags=["dataforge", "etl", "olist"],
    doc_md="DataForge Medallion E2E Pipeline (Bronze -> Silver -> Gold Star Schema -> Analytics).",
)
def dataforge_pipeline():
    @task
    def ingest_raw() -> Dict[str, str]:
        engine = get_engine()
        ingest_all(engine=engine, save_staging=True)
        return {
            key: str(STAGING_DIR / f"{table_name}.parquet")
            for key, (_, table_name) in DATASET_REGISTRY.items()
        }

    @task
    def validate_raw(staged_paths: Dict[str, str]) -> Dict[str, bool]:
        datasets = {key: pd.read_parquet(path) for key, path in staged_paths.items()}
        return validate_all_raw(datasets)

    @task
    def transform_silver(staged_paths: Dict[str, str]) -> Dict[str, str]:
        raw_datasets = {key: pd.read_parquet(path) for key, path in staged_paths.items()}
        transform_all(raw_datasets, save_parquet=True)
        return {
            key: str(PROCESSED_DIR / f"{key}_clean.parquet")
            for key in raw_datasets
        }

    @task
    def validate_silver(processed_paths: Dict[str, str]) -> Dict[str, object]:
        silver_datasets = {key: pd.read_parquet(path) for key, path in processed_paths.items()}
        return validate_silver_datasets(silver_datasets)

    @task
    def load_warehouse(processed_paths: Dict[str, str]) -> Dict[str, int]:
        engine = get_engine()
        silver_datasets = {key: pd.read_parquet(path) for key, path in processed_paths.items()}
        return load_warehouse_all(silver_datasets, engine=engine)

    @task
    def run_analytics_marts(warehouse_counts: Dict[str, int]) -> Dict[str, int]:
        engine = get_engine()
        return run_analytics(engine=engine, materialize_marts=True, export_csv=True)

    staged = ingest_raw()
    raw_ok = validate_raw(staged)
    processed = transform_silver(staged)
    raw_ok >> processed

    silver_ok = validate_silver(processed)
    loaded = load_warehouse(processed)
    silver_ok >> loaded

    run_analytics_marts(loaded)


dataforge_dag = dataforge_pipeline()
