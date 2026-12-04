import tempfile
import unittest
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, inspect

from src.analytics.runner import run_analytics
from src.ingestion.base import DATASET_REGISTRY, ingest_all
from src.load.loader import load_warehouse_all
from src.transform.treatment import transform_all
from src.validation.validate_processed import validate_silver_datasets
from src.validation.validate_raw import validate_all_raw


def _write_synthetic_raw_csvs(raw_dir: Path) -> None:
    fixtures = {
        "customers": pd.DataFrame(
            {
                "customer_id": ["c1", "c2"],
                "customer_unique_id": ["u1", "u2"],
                "customer_zip_code_prefix": [1000, 20000],
                "customer_city": ["São Paulo", "Rio de Janeiro"],
                "customer_state": ["SP", "RJ"],
            }
        ),
        "geolocation": pd.DataFrame(
            {
                "geolocation_zip_code_prefix": [1000, 20000],
                "geolocation_lat": [-23.55, -22.90],
                "geolocation_lng": [-46.63, -43.17],
                "geolocation_city": ["São Paulo", "Rio de Janeiro"],
                "geolocation_state": ["SP", "RJ"],
            }
        ),
        "orders": pd.DataFrame(
            {
                "order_id": ["o1", "o2"],
                "customer_id": ["c1", "c2"],
                "order_status": ["delivered", "delivered"],
                "order_purchase_timestamp": ["2024-01-01 10:00:00", "2024-01-02 12:00:00"],
                "order_approved_at": ["2024-01-01 11:00:00", "2024-01-02 13:00:00"],
                "order_delivered_carrier_date": ["2024-01-02 10:00:00", "2024-01-03 10:00:00"],
                "order_delivered_customer_date": ["2024-01-04 10:00:00", "2024-01-10 10:00:00"],
                "order_estimated_delivery_date": ["2024-01-06 00:00:00", "2024-01-08 00:00:00"],
            }
        ),
        "order_items": pd.DataFrame(
            {
                "order_id": ["o1", "o2"],
                "order_item_id": [1, 1],
                "product_id": ["p1", "p2"],
                "seller_id": ["s1", "s1"],
                "shipping_limit_date": ["2024-01-03 00:00:00", "2024-01-04 00:00:00"],
                "price": [150.0, 250.0],
                "freight_value": [20.0, 30.0],
            }
        ),
        "payments": pd.DataFrame(
            {
                "order_id": ["o1", "o2"],
                "payment_sequential": [1, 1],
                "payment_type": ["credit_card", "boleto"],
                "payment_installments": [3, 1],
                "payment_value": [170.0, 280.0],
            }
        ),
        "reviews": pd.DataFrame(
            {
                "review_id": ["r1", "r2"],
                "order_id": ["o1", "o2"],
                "review_score": [5, 3],
                "review_comment_title": ["Excelente", "Demorou"],
                "review_comment_message": ["Entrega rapida", "Atrasou"],
                "review_creation_date": ["2024-01-04 12:00:00", "2024-01-10 12:00:00"],
                "review_answer_timestamp": ["2024-01-05 12:00:00", "2024-01-11 12:00:00"],
            }
        ),
        "products": pd.DataFrame(
            {
                "product_id": ["p1", "p2"],
                "product_category_name": ["cama_mesa_banho", "informatica_acessorios"],
                "product_name_lenght": [20.0, 25.0],
                "product_description_lenght": [100.0, 200.0],
                "product_photos_qty": [2.0, 3.0],
                "product_weight_g": [500.0, 1200.0],
                "product_length_cm": [10.0, 20.0],
                "product_height_cm": [5.0, 10.0],
                "product_width_cm": [4.0, 15.0],
            }
        ),
        "sellers": pd.DataFrame(
            {
                "seller_id": ["s1"],
                "seller_zip_code_prefix": [1000],
                "seller_city": ["São Paulo"],
                "seller_state": ["SP"],
            }
        ),
        "translation": pd.DataFrame(
            {
                "product_category_name": ["cama_mesa_banho", "informatica_acessorios"],
                "product_category_name_english": ["bed_bath_table", "computers_accessories"],
            }
        ),
    }
    for key, (filename, _) in DATASET_REGISTRY.items():
        fixtures[key].to_csv(raw_dir / filename, index=False)


class TestWarehouseE2E(unittest.TestCase):
    def test_full_e2e_bronze_silver_gold_analytics(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            raw_dir = tmp / "raw"
            staging_dir = tmp / "staging"
            processed_dir = tmp / "processed"
            analytics_dir = tmp / "analytics"
            raw_dir.mkdir()

            _write_synthetic_raw_csvs(raw_dir)
            db_path = tmp / "test_warehouse.db"
            engine = create_engine(f"sqlite:///{db_path.as_posix()}", future=True)

            try:
                raw_datasets = ingest_all(
                    engine=engine,
                    save_staging=True,
                    raw_dir=raw_dir,
                    staging_dir=staging_dir,
                )
                raw_val = validate_all_raw(raw_datasets)
                self.assertTrue(all(raw_val.values()))

                silver_datasets = transform_all(
                    raw_datasets, save_parquet=True, processed_dir=processed_dir
                )
                silver_val = validate_silver_datasets(silver_datasets)
                self.assertEqual(len(silver_val["datasets"]), 9)

                loaded = load_warehouse_all(silver_datasets, engine=engine)
                self.assertEqual(loaded["dim_customers"], 2)
                self.assertEqual(loaded["dim_products"], 2)
                self.assertEqual(loaded["fact_orders"], 2)
                self.assertEqual(loaded["fact_order_items"], 2)

                marts = run_analytics(
                    engine=engine,
                    materialize_marts=True,
                    export_csv=True,
                    output_dir=analytics_dir,
                )
                self.assertEqual(set(marts.keys()), {
                    "mart_delivery_time",
                    "mart_revenue_by_category",
                    "mart_top_customers",
                    "mart_seller_performance",
                })
                for mart_name, row_count in marts.items():
                    self.assertGreater(row_count, 0, f"{mart_name} should be non-empty")

                tables = set(inspect(engine).get_table_names())
                for expected in [
                    "customers_raw",
                    "stg_customers",
                    "dim_customers",
                    "dim_products",
                    "dim_sellers",
                    "dim_date",
                    "fact_orders",
                    "fact_order_items",
                    "fact_payments",
                    "fact_reviews",
                    "mart_delivery_time",
                    "mart_revenue_by_category",
                    "mart_top_customers",
                    "mart_seller_performance",
                ]:
                    self.assertIn(expected, tables)

                rev_df = pd.read_csv(analytics_dir / "revenue_by_category.csv")
                self.assertEqual(rev_df.loc[0, "category"], "computers accessories")
                self.assertAlmostEqual(rev_df.loc[0, "total_revenue"], 280.0)
            finally:
                engine.dispose()


if __name__ == "__main__":
    unittest.main()
