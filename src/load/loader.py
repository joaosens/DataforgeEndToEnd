"""Silver and Gold Star Schema warehouse loader."""

from __future__ import annotations

import time
from typing import Dict, Optional

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from src.config import get_engine
from src.logging_utils import get_logger

logger = get_logger("dataforge.load")

SILVER_TABLE_MAP = {
    "customers": "stg_customers",
    "geolocation": "stg_geolocation",
    "orders": "stg_orders",
    "order_items": "stg_order_items",
    "payments": "stg_order_payments",
    "reviews": "stg_order_reviews",
    "products": "stg_products",
    "sellers": "stg_sellers",
    "translation": "stg_translation",
}


def load_silver_tables(
    datasets: Dict[str, pd.DataFrame],
    engine: Optional[Engine] = None,
) -> Dict[str, int]:
    """Persist cleaned Silver DataFrames to staging tables in the database."""
    target_engine = engine or get_engine()
    counts: Dict[str, int] = {}
    for key, table_name in SILVER_TABLE_MAP.items():
        if key not in datasets:
            raise KeyError(f"Dataset '{key}' missing from load_silver_tables input.")
        df = datasets[key]
        df.to_sql(table_name, target_engine, if_exists="replace", index=False, chunksize=10000)
        counts[table_name] = len(df)
        logger.info("Loaded Silver table '%s' (%d rows)", table_name, len(df))
    return counts


def _build_dim_customers(customers: pd.DataFrame, geolocation: pd.DataFrame) -> pd.DataFrame:
    geo_coords = geolocation[
        ["geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng"]
    ].rename(
        columns={
            "geolocation_zip_code_prefix": "customer_zip_code_prefix",
            "geolocation_lat": "customer_lat",
            "geolocation_lng": "customer_lng",
        }
    )
    dim = customers[
        [
            "customer_id",
            "customer_unique_id",
            "customer_zip_code_prefix",
            "customer_city",
            "customer_state",
        ]
    ].merge(geo_coords, on="customer_zip_code_prefix", how="left")
    return dim


def _build_dim_products(products: pd.DataFrame, translation: pd.DataFrame) -> pd.DataFrame:
    dim = products.merge(
        translation[["product_category_name", "product_category_name_english"]],
        on="product_category_name",
        how="left",
    )
    dim["product_category_name_english"] = dim["product_category_name_english"].fillna(
        dim["product_category_name"]
    )
    cols = [
        "product_id",
        "product_category_name",
        "product_category_name_english",
        "product_name_length",
        "product_description_length",
        "product_photos_qty",
        "product_weight_g",
        "product_length_cm",
        "product_height_cm",
        "product_width_cm",
        "product_volume_cm3",
    ]
    return dim[[c for c in cols if c in dim.columns]]


def _build_dim_sellers(sellers: pd.DataFrame, geolocation: pd.DataFrame) -> pd.DataFrame:
    geo_coords = geolocation[
        ["geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng"]
    ].rename(
        columns={
            "geolocation_zip_code_prefix": "seller_zip_code_prefix",
            "geolocation_lat": "seller_lat",
            "geolocation_lng": "seller_lng",
        }
    )
    dim = sellers[
        ["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"]
    ].merge(geo_coords, on="seller_zip_code_prefix", how="left")
    return dim


def _build_dim_date(orders: pd.DataFrame) -> pd.DataFrame:
    purchase_dates = pd.to_datetime(orders["order_purchase_timestamp"], errors="coerce").dropna()
    if purchase_dates.empty:
        return pd.DataFrame(
            columns=[
                "date_key",
                "full_date",
                "year",
                "quarter",
                "month",
                "month_name",
                "day",
                "day_of_week",
                "is_weekend",
            ]
        )
    date_range = pd.date_range(
        start=purchase_dates.min().normalize(),
        end=purchase_dates.max().normalize(),
        freq="D",
    )
    return pd.DataFrame(
        {
            "date_key": date_range.strftime("%Y%m%d").astype(int),
            "full_date": date_range.strftime("%Y-%m-%d"),
            "year": date_range.year,
            "quarter": date_range.quarter,
            "month": date_range.month,
            "month_name": date_range.month_name(),
            "day": date_range.day,
            "day_of_week": date_range.dayofweek,
            "is_weekend": date_range.dayofweek >= 5,
        }
    )


def _build_fact_orders(
    orders: pd.DataFrame,
    order_items: pd.DataFrame,
    payments: pd.DataFrame,
    reviews: pd.DataFrame,
) -> pd.DataFrame:
    items_agg = order_items.groupby("order_id", as_index=False).agg(
        order_total_value=("total_value", "sum"),
        order_freight_value=("freight_value", "sum"),
        item_count=("order_item_id", "count"),
    )
    pay_agg = payments.groupby("order_id", as_index=False).agg(
        payment_total_value=("payment_value", "sum")
    )
    rev_agg = reviews.groupby("order_id", as_index=False).agg(
        avg_review_score=("review_score", "mean")
    )

    fact = orders.copy()
    purchase_dt = pd.to_datetime(fact["order_purchase_timestamp"], errors="coerce")
    fact["purchase_date_key"] = purchase_dt.dt.strftime("%Y%m%d")
    fact["purchase_date_key"] = pd.to_numeric(fact["purchase_date_key"], errors="coerce").astype("Int64")

    fact = (
        fact.merge(items_agg, on="order_id", how="left")
        .merge(pay_agg, on="order_id", how="left")
        .merge(rev_agg, on="order_id", how="left")
    )
    fact["order_total_value"] = fact["order_total_value"].fillna(0.0)
    fact["order_freight_value"] = fact["order_freight_value"].fillna(0.0)
    fact["item_count"] = fact["item_count"].fillna(0).astype(int)
    fact["payment_total_value"] = fact["payment_total_value"].fillna(0.0)

    cols = [
        "order_id",
        "customer_id",
        "order_status",
        "purchase_date_key",
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
        "delivery_days",
        "delay_days",
        "is_late",
        "order_total_value",
        "order_freight_value",
        "item_count",
        "payment_total_value",
        "avg_review_score",
    ]
    return fact[cols]


def _create_warehouse_indexes(engine: Engine) -> None:
    index_ddls = [
        "CREATE INDEX IF NOT EXISTS idx_dim_customers_id ON dim_customers (customer_id)",
        "CREATE INDEX IF NOT EXISTS idx_dim_customers_unique ON dim_customers (customer_unique_id)",
        "CREATE INDEX IF NOT EXISTS idx_dim_products_id ON dim_products (product_id)",
        "CREATE INDEX IF NOT EXISTS idx_dim_sellers_id ON dim_sellers (seller_id)",
        "CREATE INDEX IF NOT EXISTS idx_dim_date_key ON dim_date (date_key)",
        "CREATE INDEX IF NOT EXISTS idx_fact_orders_id ON fact_orders (order_id)",
        "CREATE INDEX IF NOT EXISTS idx_fact_orders_cust ON fact_orders (customer_id)",
        "CREATE INDEX IF NOT EXISTS idx_fact_order_items_order ON fact_order_items (order_id)",
        "CREATE INDEX IF NOT EXISTS idx_fact_order_items_prod ON fact_order_items (product_id)",
        "CREATE INDEX IF NOT EXISTS idx_fact_order_items_seller ON fact_order_items (seller_id)",
        "CREATE INDEX IF NOT EXISTS idx_fact_payments_order ON fact_payments (order_id)",
        "CREATE INDEX IF NOT EXISTS idx_fact_reviews_order ON fact_reviews (order_id)",
    ]
    with engine.begin() as conn:
        for ddl in index_ddls:
            conn.execute(text(ddl))


def build_and_load_gold_warehouse(
    datasets: Dict[str, pd.DataFrame],
    engine: Optional[Engine] = None,
) -> Dict[str, int]:
    """Build Star Schema dimensions & facts from Silver datasets and load into warehouse DB."""
    target_engine = engine or get_engine()
    t0 = time.perf_counter()

    gold_tables: Dict[str, pd.DataFrame] = {
        "dim_customers": _build_dim_customers(datasets["customers"], datasets["geolocation"]),
        "dim_products": _build_dim_products(datasets["products"], datasets["translation"]),
        "dim_sellers": _build_dim_sellers(datasets["sellers"], datasets["geolocation"]),
        "dim_geolocation": datasets["geolocation"][
            [
                "geolocation_zip_code_prefix",
                "geolocation_lat",
                "geolocation_lng",
                "geolocation_city",
                "geolocation_state",
            ]
        ].copy(),
        "dim_date": _build_dim_date(datasets["orders"]),
        "fact_orders": _build_fact_orders(
            datasets["orders"],
            datasets["order_items"],
            datasets["payments"],
            datasets["reviews"],
        ),
        "fact_order_items": datasets["order_items"][
            [
                "order_id",
                "order_item_id",
                "product_id",
                "seller_id",
                "shipping_limit_date",
                "price",
                "freight_value",
                "total_value",
            ]
        ].copy(),
        "fact_payments": datasets["payments"][
            [
                "order_id",
                "payment_sequential",
                "payment_type",
                "payment_installments",
                "payment_value",
                "is_installment",
            ]
        ].copy(),
        "fact_reviews": datasets["reviews"][
            [
                "review_id",
                "order_id",
                "review_score",
                "review_creation_date",
                "review_answer_timestamp",
                "response_hours",
                "is_positive",
            ]
        ].copy(),
    }

    counts: Dict[str, int] = {}
    for table_name, df in gold_tables.items():
        df.to_sql(table_name, target_engine, if_exists="replace", index=False, chunksize=10000)
        counts[table_name] = len(df)
        logger.info("Loaded Gold table '%s' (%d rows)", table_name, len(df))

    _create_warehouse_indexes(target_engine)
    logger.info("Gold Star Schema loaded and indexed in %.2fs", time.perf_counter() - t0)
    return counts


def load_warehouse_all(
    datasets: Dict[str, pd.DataFrame],
    engine: Optional[Engine] = None,
) -> Dict[str, int]:
    """Load both Silver staging tables and Gold Star Schema tables."""
    target_engine = engine or get_engine()
    silver_counts = load_silver_tables(datasets, engine=target_engine)
    gold_counts = build_and_load_gold_warehouse(datasets, engine=target_engine)
    return {**silver_counts, **gold_counts}
