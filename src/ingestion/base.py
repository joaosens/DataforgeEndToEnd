"""Shared Bronze-layer ingestion utilities and dataset registry."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, Optional, Tuple

import pandas as pd
from sqlalchemy.engine import Engine

from src.config import RAW_DIR, STAGING_DIR, get_engine
from src.logging_utils import get_logger

logger = get_logger("dataforge.ingestion")

# Logical dataset key -> (CSV filename in data/raw, Bronze raw table name)
DATASET_REGISTRY: Dict[str, Tuple[str, str]] = {
    "customers": ("olist_customers_dataset.csv", "customers_raw"),
    "geolocation": ("olist_geolocation_dataset.csv", "geolocation_raw"),
    "orders": ("olist_orders_dataset.csv", "orders_raw"),
    "order_items": ("olist_order_items_dataset.csv", "order_items_raw"),
    "payments": ("olist_order_payments_dataset.csv", "payments_raw"),
    "reviews": ("olist_order_reviews_dataset.csv", "reviews_raw"),
    "products": ("olist_products_dataset.csv", "products_raw"),
    "sellers": ("olist_sellers_dataset.csv", "sellers_raw"),
    "translation": ("product_category_name_translation.csv", "translation_raw"),
}


def ingest_csv(
    filename: str,
    table_name: str,
    engine: Optional[Engine] = None,
    save_staging: bool = True,
    raw_dir: Optional[Path] = None,
    staging_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """Read a raw CSV file, persist to Bronze DB table and optional staging Parquet."""
    t0 = time.perf_counter()
    source_path = (raw_dir or RAW_DIR) / filename
    if not source_path.exists():
        raise FileNotFoundError(f"Raw dataset file not found: {source_path}")

    df = pd.read_csv(source_path)

    target_engine = engine or get_engine()
    df.to_sql(table_name, target_engine, if_exists="replace", index=False, chunksize=10000)

    if save_staging:
        target_staging_dir = staging_dir or STAGING_DIR
        target_staging_dir.mkdir(parents=True, exist_ok=True)
        staging_file = target_staging_dir / f"{table_name}.parquet"
        df.to_parquet(staging_file, index=False)

    elapsed = time.perf_counter() - t0
    logger.info(
        "Ingested %s -> table '%s' (%d rows, %d cols) in %.2fs",
        filename,
        table_name,
        len(df),
        len(df.columns),
        elapsed,
    )
    return df


def ingest_all(
    engine: Optional[Engine] = None,
    save_staging: bool = True,
    raw_dir: Optional[Path] = None,
    staging_dir: Optional[Path] = None,
) -> Dict[str, pd.DataFrame]:
    """Ingest all Olist raw CSV datasets into the Bronze layer."""
    target_engine = engine or get_engine()
    datasets: Dict[str, pd.DataFrame] = {}
    for key, (filename, table_name) in DATASET_REGISTRY.items():
        datasets[key] = ingest_csv(
            filename=filename,
            table_name=table_name,
            engine=target_engine,
            save_staging=save_staging,
            raw_dir=raw_dir,
            staging_dir=staging_dir,
        )
    return datasets


def load_staged_raw(staging_dir: Optional[Path] = None) -> Dict[str, pd.DataFrame]:
    """Load previously staged Bronze Parquet files from disk."""
    source_dir = staging_dir or STAGING_DIR
    datasets: Dict[str, pd.DataFrame] = {}
    for key, (_, table_name) in DATASET_REGISTRY.items():
        parquet_path = source_dir / f"{table_name}.parquet"
        if not parquet_path.exists():
            raise FileNotFoundError(f"Staged Bronze file not found: {parquet_path}")
        datasets[key] = pd.read_parquet(parquet_path)
    return datasets
