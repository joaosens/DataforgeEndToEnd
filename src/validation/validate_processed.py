"""Silver-layer (post-transformation) data quality and referential integrity validation."""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd

from src.logging_utils import get_logger

logger = get_logger("dataforge.validation.silver")


def _assert_unique(df: pd.DataFrame, cols: List[str], dataset_name: str) -> int:
    dup_count = int(df.duplicated(subset=cols).sum())
    if dup_count > 0:
        raise ValueError(
            f"Silver validation failed for '{dataset_name}': found {dup_count} duplicate rows on {cols}."
        )
    return dup_count


def _assert_not_null(df: pd.DataFrame, cols: List[str], dataset_name: str) -> Dict[str, int]:
    nulls: Dict[str, int] = {}
    for col in cols:
        if col not in df.columns:
            raise ValueError(f"Silver validation failed for '{dataset_name}': missing column '{col}'.")
        cnt = int(df[col].isna().sum())
        if cnt > 0:
            raise ValueError(
                f"Silver validation failed for '{dataset_name}': column '{col}' has {cnt} null values."
            )
        nulls[col] = cnt
    return nulls


def _assert_min_value(df: pd.DataFrame, col: str, min_val: float, dataset_name: str) -> None:
    series = df[col].dropna()
    bad = int((series < min_val).sum())
    if bad > 0:
        raise ValueError(
            f"Silver validation failed for '{dataset_name}': {bad} rows have '{col}' < {min_val}."
        )


def _assert_between(df: pd.DataFrame, col: str, min_val: float, max_val: float, dataset_name: str) -> None:
    series = df[col].dropna()
    bad = int(((series < min_val) | (series > max_val)).sum())
    if bad > 0:
        raise ValueError(
            f"Silver validation failed for '{dataset_name}': {bad} rows have '{col}' outside [{min_val}, {max_val}]."
        )


def _check_referential_integrity(
    child_df: pd.DataFrame,
    child_col: str,
    parent_df: pd.DataFrame,
    parent_col: str,
    relation_name: str,
    min_match_rate: float = 0.99,
) -> float:
    child_vals = child_df[child_col].dropna()
    if len(child_vals) == 0:
        return 1.0
    parent_set = set(parent_df[parent_col].dropna().unique())
    matched = int(child_vals.isin(parent_set).sum())
    match_rate = matched / len(child_vals)
    if match_rate < min_match_rate:
        raise ValueError(
            f"Referential integrity check '{relation_name}' failed: match rate {match_rate:.4f} < {min_match_rate:.4f}."
        )
    logger.info("Referential integrity '%s': %.2f%% matched", relation_name, match_rate * 100.0)
    return round(match_rate, 6)


def validate_silver_datasets(datasets: Dict[str, pd.DataFrame]) -> Dict[str, Any]:
    """Validate all transformed Silver datasets for uniqueness, nulls, domains, and referential integrity."""
    required = {
        "customers",
        "geolocation",
        "orders",
        "order_items",
        "payments",
        "reviews",
        "products",
        "sellers",
        "translation",
    }
    missing = required - set(datasets.keys())
    if missing:
        raise ValueError(f"Missing Silver datasets for validation: {sorted(missing)}")

    summary: Dict[str, Any] = {"datasets": {}, "referential_integrity": {}}

    # Primary key uniqueness
    _assert_unique(datasets["customers"], ["customer_id"], "customers")
    _assert_unique(datasets["orders"], ["order_id"], "orders")
    _assert_unique(datasets["products"], ["product_id"], "products")
    _assert_unique(datasets["sellers"], ["seller_id"], "sellers")
    _assert_unique(datasets["geolocation"], ["geolocation_zip_code_prefix"], "geolocation")
    _assert_unique(datasets["translation"], ["product_category_name"], "translation")
    _assert_unique(datasets["order_items"], ["order_id", "order_item_id"], "order_items")
    _assert_unique(datasets["reviews"], ["review_id", "order_id"], "reviews")

    # Non-null business metrics
    _assert_not_null(datasets["customers"], ["customer_id", "customer_unique_id", "customer_city", "customer_state"], "customers")
    _assert_not_null(datasets["orders"], ["order_id", "customer_id", "order_status"], "orders")
    _assert_not_null(datasets["order_items"], ["order_id", "order_item_id", "product_id", "seller_id", "price", "freight_value", "total_value"], "order_items")
    _assert_not_null(datasets["payments"], ["order_id", "payment_sequential", "payment_type", "payment_installments", "payment_value"], "payments")
    _assert_not_null(datasets["reviews"], ["review_id", "order_id", "review_score"], "reviews")
    _assert_not_null(datasets["products"], ["product_id", "product_category_name"], "products")
    _assert_not_null(datasets["sellers"], ["seller_id", "seller_city", "seller_state"], "sellers")

    # Domain/range checks
    _assert_min_value(datasets["order_items"], "price", 0.0, "order_items")
    _assert_min_value(datasets["order_items"], "freight_value", 0.0, "order_items")
    _assert_min_value(datasets["order_items"], "total_value", 0.0, "order_items")
    _assert_min_value(datasets["payments"], "payment_value", 0.0, "payments")
    _assert_min_value(datasets["payments"], "payment_installments", 1, "payments")
    _assert_between(datasets["reviews"], "review_score", 1, 5, "reviews")
    _assert_min_value(datasets["products"], "product_volume_cm3", 0.0, "products")

    # Referential integrity checks
    ri = summary["referential_integrity"]
    ri["orders_to_customers"] = _check_referential_integrity(
        datasets["orders"], "customer_id", datasets["customers"], "customer_id", "orders -> customers", 1.0
    )
    ri["order_items_to_orders"] = _check_referential_integrity(
        datasets["order_items"], "order_id", datasets["orders"], "order_id", "order_items -> orders", 1.0
    )
    ri["order_items_to_products"] = _check_referential_integrity(
        datasets["order_items"], "product_id", datasets["products"], "product_id", "order_items -> products", 1.0
    )
    ri["order_items_to_sellers"] = _check_referential_integrity(
        datasets["order_items"], "seller_id", datasets["sellers"], "seller_id", "order_items -> sellers", 1.0
    )
    ri["payments_to_orders"] = _check_referential_integrity(
        datasets["payments"], "order_id", datasets["orders"], "order_id", "payments -> orders", 1.0
    )
    ri["reviews_to_orders"] = _check_referential_integrity(
        datasets["reviews"], "order_id", datasets["orders"], "order_id", "reviews -> orders", 1.0
    )

    for name, df in datasets.items():
        summary["datasets"][name] = {"rows": int(len(df)), "columns": int(len(df.columns)), "valid": True}
        logger.info("Silver validation passed for '%s' (%d rows)", name, len(df))

    return summary
