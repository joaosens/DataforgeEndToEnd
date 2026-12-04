"""SQL analytics runner: executes Gold SQL marts, materializes tables, and exports CSVs."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, Optional

import pandas as pd
from sqlalchemy.engine import Engine

from src.config import ANALYTICS_OUTPUT_DIR, get_engine
from src.logging_utils import get_logger

logger = get_logger("dataforge.analytics")

ANALYTICS_DIR = Path(__file__).resolve().parent


def run_analytics(
    engine: Optional[Engine] = None,
    materialize_marts: bool = True,
    export_csv: bool = True,
    output_dir: Optional[Path] = None,
) -> Dict[str, int]:
    """Execute all `.sql` analytics queries against the Gold Star Schema."""
    target_engine = engine or get_engine()
    target_output_dir = output_dir or ANALYTICS_OUTPUT_DIR
    if export_csv:
        target_output_dir.mkdir(parents=True, exist_ok=True)

    sql_files = sorted(ANALYTICS_DIR.glob("*.sql"))
    if not sql_files:
        raise FileNotFoundError(f"No SQL analytics files found in {ANALYTICS_DIR}")

    results: Dict[str, int] = {}
    for sql_file in sql_files:
        t0 = time.perf_counter()
        query = sql_file.read_text(encoding="utf-8").strip()
        if not query:
            continue

        df = pd.read_sql_query(query, target_engine)
        mart_name = f"mart_{sql_file.stem}"

        if materialize_marts:
            df.to_sql(mart_name, target_engine, if_exists="replace", index=False, chunksize=5000)

        if export_csv:
            csv_path = target_output_dir / f"{sql_file.stem}.csv"
            df.to_csv(csv_path, index=False)

        results[mart_name] = len(df)
        logger.info(
            "Executed analytics mart '%s' (%d rows) in %.2fs",
            mart_name,
            len(df),
            time.perf_counter() - t0,
        )

    return results
