"""End-to-end pipeline orchestrator for DataForge (Bronze -> Silver -> Gold -> Analytics)."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from src.analytics.runner import run_analytics
from src.config import get_engine
from src.ingestion.base import ingest_all, load_staged_raw
from src.load.loader import load_warehouse_all
from src.logging_utils import get_logger
from src.profiling import profiles as prof_mod
from src.transform.treatment import load_processed_silver, transform_all
from src.validation.validate_processed import validate_silver_datasets
from src.validation.validate_raw import validate_all_raw

logger = get_logger("dataforge.pipeline")

DEFAULT_STAGES = [
    "ingest",
    "validate-raw",
    "transform",
    "validate-silver",
    "load",
    "analytics",
]


def _run_profiling(raw_datasets: Dict[str, Any]) -> Dict[str, int]:
    profile_map = {
        "customers": prof_mod.prof_customers,
        "geolocation": prof_mod.prof_geolocation,
        "order_items": prof_mod.prof_order_items,
        "orders": prof_mod.prof_orders,
        "payments": prof_mod.prof_order_payments,
        "reviews": prof_mod.prof_order_reviews,
        "products": prof_mod.prof_products,
        "sellers": prof_mod.prof_sellers,
        "translation": prof_mod.prof_translation,
    }
    counts: Dict[str, int] = {}
    for key, fn in profile_map.items():
        if key in raw_datasets:
            fn(raw_datasets[key])
            counts[key] = len(raw_datasets[key])
    return counts


def run_pipeline(
    stages: Optional[List[str]] = None,
    backend: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute selected DataForge pipeline stages and return a structured summary."""
    selected = stages or DEFAULT_STAGES
    engine = get_engine(backend=backend)
    logger.info("Starting DataForge pipeline (stages=%s, dialect=%s)", selected, engine.dialect.name)

    pipeline_t0 = time.perf_counter()
    summary: Dict[str, Any] = {
        "dialect": engine.dialect.name,
        "stages": {},
    }

    raw_datasets = None
    silver_datasets = None

    if "ingest" in selected:
        t0 = time.perf_counter()
        raw_datasets = ingest_all(engine=engine, save_staging=True)
        summary["stages"]["ingest"] = {
            "duration_s": round(time.perf_counter() - t0, 2),
            "rows": {k: len(v) for k, v in raw_datasets.items()},
        }

    if "profile" in selected:
        t0 = time.perf_counter()
        if raw_datasets is None:
            raw_datasets = load_staged_raw()
        profiled = _run_profiling(raw_datasets)
        summary["stages"]["profile"] = {
            "duration_s": round(time.perf_counter() - t0, 2),
            "rows": profiled,
        }

    if "validate-raw" in selected:
        t0 = time.perf_counter()
        if raw_datasets is None:
            raw_datasets = load_staged_raw()
        val_raw = validate_all_raw(raw_datasets)
        summary["stages"]["validate-raw"] = {
            "duration_s": round(time.perf_counter() - t0, 2),
            "results": val_raw,
        }

    if "transform" in selected:
        t0 = time.perf_counter()
        if raw_datasets is None:
            raw_datasets = load_staged_raw()
        silver_datasets = transform_all(raw_datasets, save_parquet=True)
        summary["stages"]["transform"] = {
            "duration_s": round(time.perf_counter() - t0, 2),
            "rows": {k: len(v) for k, v in silver_datasets.items()},
        }

    if "validate-silver" in selected:
        t0 = time.perf_counter()
        if silver_datasets is None:
            silver_datasets = load_processed_silver()
        val_silver = validate_silver_datasets(silver_datasets)
        summary["stages"]["validate-silver"] = {
            "duration_s": round(time.perf_counter() - t0, 2),
            "summary": val_silver,
        }

    if "load" in selected:
        t0 = time.perf_counter()
        if silver_datasets is None:
            silver_datasets = load_processed_silver()
        loaded = load_warehouse_all(silver_datasets, engine=engine)
        summary["stages"]["load"] = {
            "duration_s": round(time.perf_counter() - t0, 2),
            "tables": loaded,
        }

    if "analytics" in selected:
        t0 = time.perf_counter()
        marts = run_analytics(engine=engine, materialize_marts=True, export_csv=True)
        summary["stages"]["analytics"] = {
            "duration_s": round(time.perf_counter() - t0, 2),
            "marts": marts,
        }

    summary["total_duration_s"] = round(time.perf_counter() - pipeline_t0, 2)
    logger.info("DataForge pipeline completed in %.2fs", summary["total_duration_s"])
    return summary
