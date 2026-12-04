import unittest

import pandas as pd

from src.transform.treatment import (
    t_customers,
    t_geolocation,
    t_order_items,
    t_order_payments,
    t_order_reviews,
    t_orders,
    t_products,
    t_sellers,
    t_translation,
)
from src.transform.utils import normalize_cities


class TestTransforms(unittest.TestCase):
    def test_normalize_cities_does_not_mutate_and_canonicalizes(self):
        df = pd.DataFrame(
            {
                "city": ["São Paulo", "Sao Paulo", "sao-paulo", "São Paulo", "Rio de Janeiro", None],
                "state": ["SP", "SP", "SP", "SP", "RJ", "SP"],
            }
        )
        original_cols = list(df.columns)
        result = normalize_cities(df, "city", "state")

        self.assertEqual(list(df.columns), original_cols)
        self.assertEqual(result.iloc[0], "sao paulo")
        self.assertEqual(result.iloc[1], "sao paulo")
        self.assertEqual(result.iloc[2], "sao paulo")
        self.assertEqual(result.iloc[4], "rio de janeiro")
        self.assertEqual(result.iloc[5], "")

    def test_t_customers_and_sellers_dedup(self):
        cust = pd.DataFrame(
            {
                "customer_id": ["c1", "c1", "c2"],
                "customer_unique_id": ["u1", "u1", "u2"],
                "customer_zip_code_prefix": [1000, 1000, 2000],
                "customer_city": ["São Paulo", "São Paulo", "Curitiba"],
                "customer_state": ["sp", "sp", "pr"],
            }
        )
        out_c = t_customers(cust)
        self.assertEqual(len(out_c), 2)
        self.assertEqual(out_c.loc[0, "customer_city"], "sao paulo")
        self.assertEqual(out_c.loc[0, "customer_state"], "SP")

        sellers = pd.DataFrame(
            {
                "seller_id": ["s1", "s1"],
                "seller_zip_code_prefix": [1000, 1000],
                "seller_city": ["Florianópolis"],
                "seller_state": ["sc"],
            }
            if False
            else {
                "seller_id": ["s1", "s1"],
                "seller_zip_code_prefix": [1000, 1000],
                "seller_city": ["Florianópolis", "Florianopolis"],
                "seller_state": ["sc", "sc"],
            }
        )
        out_s = t_sellers(sellers)
        self.assertEqual(len(out_s), 1)
        self.assertEqual(out_s.loc[0, "seller_city"], "florianopolis")

    def test_t_geolocation_aggregates_zip(self):
        geo = pd.DataFrame(
            {
                "geolocation_zip_code_prefix": [1000, 1000],
                "geolocation_lat": [-23.5, -23.7],
                "geolocation_lng": [-46.6, -46.8],
                "geolocation_city": ["São Paulo", "Sao Paulo"],
                "geolocation_state": ["sp", "sp"],
            }
        )
        out = t_geolocation(geo)
        self.assertEqual(len(out), 1)
        self.assertAlmostEqual(out.loc[0, "geolocation_lat"], -23.6)
        self.assertEqual(out.loc[0, "geolocation_city"], "sao paulo")
        self.assertEqual(out.loc[0, "geolocation_state"], "SP")

    def test_t_orders_items_payments_reviews_products_translation(self):
        orders = pd.DataFrame(
            {
                "order_id": ["o1"],
                "customer_id": ["c1"],
                "order_status": ["delivered"],
                "order_purchase_timestamp": ["2024-01-01 10:00:00"],
                "order_approved_at": ["2024-01-01 11:00:00"],
                "order_delivered_carrier_date": ["2024-01-02 10:00:00"],
                "order_delivered_customer_date": ["2024-01-06 10:00:00"],
                "order_estimated_delivery_date": ["2024-01-05 00:00:00"],
            }
        )
        out_o = t_orders(orders)
        self.assertEqual(out_o.loc[0, "delivery_days"], 5)
        self.assertEqual(out_o.loc[0, "delay_days"], 1)
        self.assertTrue(bool(out_o.loc[0, "is_late"]))

        items = pd.DataFrame(
            {
                "order_id": ["o1"],
                "order_item_id": [1],
                "product_id": ["p1"],
                "seller_id": ["s1"],
                "shipping_limit_date": ["2024-01-03 00:00:00"],
                "price": [100.0],
                "freight_value": [25.0],
            }
        )
        self.assertEqual(t_order_items(items).loc[0, "total_value"], 125.0)

        payments = pd.DataFrame(
            {
                "order_id": ["o1", "o2"],
                "payment_sequential": [1, 1],
                "payment_type": ["credit_card", "voucher"],
                "payment_installments": [0, 3],
                "payment_value": [125.0, 50.0],
            }
        )
        out_p = t_order_payments(payments)
        self.assertEqual(out_p.loc[0, "payment_installments"], 1)
        self.assertFalse(bool(out_p.loc[0, "is_installment"]))
        self.assertTrue(bool(out_p.loc[1, "is_installment"]))

        reviews = pd.DataFrame(
            {
                "review_id": ["r1", "r1"],
                "order_id": ["o1", "o1"],
                "review_score": [5, 4],
                "review_comment_title": ["ok", "ok"],
                "review_comment_message": ["good", "better"],
                "review_creation_date": ["2024-01-06 00:00:00", "2024-01-06 00:00:00"],
                "review_answer_timestamp": ["2024-01-06 12:00:00", "2024-01-07 00:00:00"],
            }
        )
        out_r = t_order_reviews(reviews)
        self.assertEqual(len(out_r), 1)
        self.assertEqual(out_r.loc[0, "response_hours"], 24.0)
        self.assertTrue(bool(out_r.loc[0, "is_positive"]))

        products = pd.DataFrame(
            {
                "product_id": ["p1"],
                "product_category_name": ["cama_mesa_banho"],
                "product_name_lenght": [20.0],
                "product_description_lenght": [100.0],
                "product_photos_qty": [2.0],
                "product_weight_g": [500.0],
                "product_length_cm": [10.0],
                "product_height_cm": [5.0],
                "product_width_cm": [4.0],
            }
        )
        out_pr = t_products(products)
        self.assertIn("product_name_length", out_pr.columns)
        self.assertEqual(out_pr.loc[0, "product_category_name"], "cama mesa banho")
        self.assertEqual(out_pr.loc[0, "product_volume_cm3"], 200.0)

        trans = pd.DataFrame(
            {
                "product_category_name": ["cama_mesa_banho"],
                "product_category_name_english": ["bed_bath_table"],
            }
        )
        out_tr = t_translation(trans)
        self.assertEqual(out_tr.loc[0, "product_category_name_english"], "bed bath table")


if __name__ == "__main__":
    unittest.main()
