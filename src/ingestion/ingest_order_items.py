from typing import Optional

import pandas as pd
from sqlalchemy.engine import Engine

from src.ingestion.base import DATASET_REGISTRY, ingest_csv


def order_items(engine: Optional[Engine] = None) -> pd.DataFrame:
    filename, table_name = DATASET_REGISTRY["order_items"]
    return ingest_csv(filename, table_name, engine=engine)
