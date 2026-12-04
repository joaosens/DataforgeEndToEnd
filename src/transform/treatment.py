"""Silver-layer data cleaning and feature engineering transformations."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Callable, Dict, Optional

import pandas as pd

from src.config import PROCESSED_DIR
from src.logging_utils import get_logger
from src.transform.utils import normalize_cities, safe_mode

logger = get_logger("dataforge.transform")


def t_customers(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["customer_city"] = normalize_cities(out, "customer_city", "customer_state")
    out["customer_state"] = out["customer_state"].fillna("").astype(str).str.upper().str.strip()
    out = out.drop_duplicates(subset=["customer_id"]).reset_index(drop=True)
    return out


def t_geolocation(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["city_final"] = normalize_cities(out, "geolocation_city", "geolocation_state")
    out["geolocation_state"] = out["geolocation_state"].fillna("").astype(str).str.upper().str.strip()
    agg = out.groupby("geolocation_zip_code_prefix", as_index=False).agg(
        geolocation_lat=("geolocation_lat", "mean"),
        geolocation_lng=("geolocation_lng", "mean"),
        geolocation_city=("city_final", safe_mode),
        geolocation_state=("geolocation_state", safe_mode),
    )
    return agg


def t_orders(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    date_cols = [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]
    for col in date_cols:
        out[col] = pd.to_datetime(out[col], errors="coerce")

    out["delivery_days"] = (
        out["order_delivered_customer_date"] - out["order_purchase_timestamp"]
    ).dt.days

    out["delay_days"] = (
        out["order_delivered_customer_date"] - out["order_estimated_delivery_date"]
    ).dt.days

    out["is_late"] = out["delay_days"].fillna(0) > 0
    out = out.drop_duplicates(subset=["order_id"]).reset_index(drop=True)
    return out


def t_order_items(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["shipping_limit_date"] = pd.to_datetime(out["shipping_limit_date"], errors="coerce")
    out["total_value"] = out["price"] + out["freight_value"]
    out = out.drop_duplicates(subset=["order_id", "order_item_id"]).reset_index(drop=True)
    return out


def t_order_payments(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["payment_installments"] = out["payment_installments"].clip(lower=1)
    out["is_installment"] = out["payment_installments"] > 1
    return out


def t_order_reviews(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["review_creation_date"] = pd.to_datetime(out["review_creation_date"], errors="coerce")
    out["review_answer_timestamp"] = pd.to_datetime(out["review_answer_timestamp"], errors="coerce")

    out = out.sort_values("review_answer_timestamp", ascending=True, na_position="first")
    out = out.drop_duplicates(subset=["review_id", "order_id"], keep="last").reset_index(drop=True)

    out["response_hours"] = (
        out["review_answer_timestamp"] - out["review_creation_date"]
    ).dt.total_seconds() / 3600.0

    out["is_positive"] = out["review_score"] >= 4
    return out


def t_products(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    rename_map = {
        "product_name_lenght": "product_name_length",
        "product_description_lenght": "product_description_length",
    }
    out = out.rename(columns={k: v for k, v in rename_map.items() if k in out.columns})
    out["product_category_name"] = (
        out["product_category_name"]
        .fillna("unknown")
        .astype(str)
        .str.replace("_", " ", regex=False)
        .str.strip()
        .replace("", "unknown")
    )
    out["product_volume_cm3"] = (
        out["product_length_cm"] * out["product_height_cm"] * out["product_width_cm"]
    )
    out = out.drop_duplicates(subset=["product_id"]).reset_index(drop=True)
    return out


def t_sellers(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["seller_city"] = normalize_cities(out, "seller_city", "seller_state")
    out["seller_state"] = out["seller_state"].fillna("").astype(str).str.upper().str.strip()
    out = out.drop_duplicates(subset=["seller_id"]).reset_index(drop=True)
    return out


def t_translation(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["product_category_name"] = (
        out["product_category_name"].astype(str).str.replace("_", " ", regex=False).str.strip()
    )
    out["product_category_name_english"] = (
        out["product_category_name_english"].astype(str).str.replace("_", " ", regex=False).str.strip()
    )
    out = out.drop_duplicates(subset=["product_category_name"]).reset_index(drop=True)
    return out


TRANSFORM_REGISTRY: Dict[str, Callable[[pd.DataFrame], pd.DataFrame]] = {
    "customers": t_customers,
    "geolocation": t_geolocation,
    "orders": t_orders,
    "order_items": t_order_items,
    "payments": t_order_payments,
    "reviews": t_order_reviews,
    "products": t_products,
    "sellers": t_sellers,
    "translation": t_translation,
}


def transform_all(
    datasets: Dict[str, pd.DataFrame],
    save_parquet: bool = True,
    processed_dir: Optional[Path] = None,
) -> Dict[str, pd.DataFrame]:
    """Run all Silver transformations and optionally write clean Parquet files."""
    target_dir = processed_dir or PROCESSED_DIR
    if save_parquet:
        target_dir.mkdir(parents=True, exist_ok=True)

    transformed: Dict[str, pd.DataFrame] = {}
    for key, fn in TRANSFORM_REGISTRY.items():
        if key not in datasets:
            raise KeyError(f"Dataset '{key}' missing from transform_all input.")
        t0 = time.perf_counter()
        result = fn(datasets[key])
        transformed[key] = result
        if save_parquet:
            result.to_parquet(target_dir / f"{key}_clean.parquet", index=False)
        logger.info(
            "Transformed '%s' (%d -> %d rows) in %.2fs",
            key,
            len(datasets[key]),
            len(result),
            time.perf_counter() - t0,
        )
    return transformed


def load_processed_silver(processed_dir: Optional[Path] = None) -> Dict[str, pd.DataFrame]:
    """Load transformed Silver Parquet files from disk."""
    source_dir = processed_dir or PROCESSED_DIR
    datasets: Dict[str, pd.DataFrame] = {}
    for key in TRANSFORM_REGISTRY:
        parquet_path = source_dir / f"{key}_clean.parquet"
        if not parquet_path.exists():
            raise FileNotFoundError(f"Processed Silver file not found: {parquet_path}")
        datasets[key] = pd.read_parquet(parquet_path)
    return datasets
