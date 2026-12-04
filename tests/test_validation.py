import unittest

import pandas as pd

from src.transform.treatment import transform_all
from src.validation.validate_processed import validate_silver_datasets
from src.validation.validate_raw import v_raw_customers, v_raw_translation


class TestValidation(unittest.TestCase):
    def test_raw_customers_passes_and_fails(self):
        valid_df = pd.DataFrame(
            {
                "customer_id": ["c1", "c2"],
                "customer_unique_id": ["u1", "u2"],
                "customer_zip_code_prefix": [1000, 2000],
                "customer_city": ["sao paulo", "rio de janeiro"],
                "customer_state": ["SP", "RJ"],
            }
        )
        res = v_raw_customers(valid_df)
        self.assertTrue(res.success)

        invalid_df = valid_df.copy()
        invalid_df.loc[0, "customer_state"] = "XX"
        with self.assertRaises(ValueError):
            v_raw_customers(invalid_df)

    def test_raw_translation_passes_and_fails_on_null(self):
        valid_df = pd.DataFrame(
            {
                "product_category_name": ["beleza_saude"],
                "product_category_name_english": ["health_beauty"],
            }
        )
        self.assertTrue(v_raw_translation(valid_df).success)

        bad_df = pd.DataFrame(
            {
                "product_category_name": ["beleza_saude", None],
                "product_category_name_english": ["health_beauty", "other"],
            }
        )
        with self.assertRaises(ValueError):
            v_raw_translation(bad_df)

    def test_silver_validation_passes_and_catches_broken_fk(self):
        raw = {
            "customers": pd.DataFrame(
                {
                    "customer_id": ["c1"],
                    "customer_unique_id": ["u1"],
                    "customer_zip_code_prefix": [1000],
                    "customer_city": ["São Paulo"],
                    "customer_state": ["SP"],
                }
            ),
            "geolocation": pd.DataFrame(
                {
                    "geolocation_zip_code_prefix": [1000],
                    "geolocation_lat": [-23.5],
                    "geolocation_lng": [-46.6],
                    "geolocation_city": ["São Paulo"],
                    "geolocation_state": ["SP"],
                }
            ),
            "orders": pd.DataFrame(
                {
                    "order_id": ["o1"],
                    "customer_id": ["c1"],
                    "order_status": ["delivered"],
                    "order_purchase_timestamp": ["2024-01-01 10:00:00"],
                    "order_approved_at": ["2024-01-01 11:00:00"],
                    "order_delivered_carrier_date": ["2024-01-02 10:00:00"],
                    "order_delivered_customer_date": ["2024-01-04 10:00:00"],
                    "order_estimated_delivery_date": ["2024-01-06 00:00:00"],
                }
            ),
            "order_items": pd.DataFrame(
                {
                    "order_id": ["o1"],
                    "order_item_id": [1],
                    "product_id": ["p1"],
                    "seller_id": ["s1"],
                    "shipping_limit_date": ["2024-01-03 00:00:00"],
                    "price": [100.0],
                    "freight_value": [15.0],
                }
            ),
            "payments": pd.DataFrame(
                {
                    "order_id": ["o1"],
                    "payment_sequential": [1],
                    "payment_type": ["credit_card"],
                    "payment_installments": [2],
                    "payment_value": [115.0],
                }
            ),
            "reviews": pd.DataFrame(
                {
                    "review_id": ["r1"],
                    "order_id": ["o1"],
                    "review_score": [5],
                    "review_comment_title": ["great"],
                    "review_comment_message": ["fast"],
                    "review_creation_date": ["2024-01-04 12:00:00"],
                    "review_answer_timestamp": ["2024-01-05 12:00:00"],
                }
            ),
            "products": pd.DataFrame(
                {
                    "product_id": ["p1"],
                    "product_category_name": ["cama_mesa_banho"],
                    "product_name_lenght": [10.0],
                    "product_description_lenght": [50.0],
                    "product_photos_qty": [1.0],
                    "product_weight_g": [300.0],
                    "product_length_cm": [10.0],
                    "product_height_cm": [10.0],
                    "product_width_cm": [10.0],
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
                    "product_category_name": ["cama_mesa_banho"],
                    "product_category_name_english": ["bed_bath_table"],
                }
            ),
        }

        silver = transform_all(raw, save_parquet=False)
        summary = validate_silver_datasets(silver)
        self.assertEqual(summary["referential_integrity"]["orders_to_customers"], 1.0)

        silver["orders"].loc[0, "customer_id"] = "missing_customer"
        with self.assertRaises(ValueError):
            validate_silver_datasets(silver)


if __name__ == "__main__":
    unittest.main()
