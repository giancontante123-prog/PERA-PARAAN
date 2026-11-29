import re
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from app import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class ShopAppTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "shop.sqlite3"
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE": str(self.database_path),
                "PRODUCTS_JSON": str(PROJECT_ROOT / "products.json"),
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.temporary_directory.cleanup()

    def payload(self, product_id="college-of-science", quantity=1):
        return {
            "name": "Test Customer",
            "contact": "test@example.com",
            "fulfillment": "pickup",
            "pickupCampus": "PUP Main",
            "pickupDate": (date.today() + timedelta(days=1)).isoformat(),
            "pickupTime": "13:30",
            "notes": "",
            "termsAccepted": True,
            "items": [{"productId": product_id, "quantity": quantity}],
        }

    def database_rows(self, query, parameters=()):
        connection = sqlite3.connect(self.database_path)
        try:
            return connection.execute(query, parameters).fetchall()
        finally:
            connection.close()

    def test_products_are_seeded_from_json_and_returned(self):
        response = self.client.get("/api/products")
        self.assertEqual(response.status_code, 200)
        products = response.get_json()["products"]
        self.assertEqual(len(products), 14)
        science = next(product for product in products if product["id"] == "college-of-science")
        self.assertEqual(science["price"], 50)
        unavailable = next(product for product in products if product["id"] == "custom-designs")
        self.assertFalse(unavailable["available"])

    def test_checkout_saves_order_items_and_decrements_stock(self):
        response = self.client.post("/api/orders", json=self.payload(quantity=3))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["total"], 150)
        self.assertEqual(self.database_rows("SELECT COUNT(*) FROM orders")[0][0], 1)
        self.assertEqual(self.database_rows("SELECT COUNT(*) FROM order_items")[0][0], 1)
        self.assertEqual(
            self.database_rows(
                "SELECT stock FROM products WHERE id = ?",
                ("college-of-science",),
            )[0][0],
            17,
        )

    def test_invalid_or_unavailable_items_do_not_create_orders(self):
        invalid_quantity = self.client.post(
            "/api/orders", json=self.payload(quantity=True)
        )
        self.assertEqual(invalid_quantity.status_code, 400)

        unavailable = self.client.post(
            "/api/orders", json=self.payload(product_id="custom-designs")
        )
        self.assertEqual(unavailable.status_code, 400)
        self.assertEqual(self.database_rows("SELECT COUNT(*) FROM orders")[0][0], 0)
        self.assertEqual(
            self.database_rows(
                "SELECT stock FROM products WHERE id = ?",
                ("college-of-science",),
            )[0][0],
            20,
        )

    def test_insufficient_stock_rolls_back_order(self):
        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute(
                "UPDATE products SET stock = 1 WHERE id = ?",
                ("college-of-science",),
            )
            connection.commit()
        finally:
            connection.close()

        response = self.client.post("/api/orders", json=self.payload(quantity=2))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.database_rows("SELECT COUNT(*) FROM orders")[0][0], 0)
        self.assertEqual(
            self.database_rows(
                "SELECT stock FROM products WHERE id = ?",
                ("college-of-science",),
            )[0][0],
            1,
        )

    def test_dashboard_updates_status_and_restores_stock_only_once(self):
        order_response = self.client.post("/api/orders", json=self.payload(quantity=2))
        order_id = order_response.get_json()["orderId"]
        dashboard = self.client.get("/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        token = re.search(rb'name="csrf_token" value="([^"]+)"', dashboard.data)
        self.assertIsNotNone(token)

        for _ in range(2):
            response = self.client.post(
                f"/dashboard/orders/{order_id}/status",
                data={"status": "Cancelled", "csrf_token": token.group(1).decode()},
            )
            self.assertEqual(response.status_code, 303)

        self.assertEqual(
            self.database_rows(
                "SELECT stock FROM products WHERE id = ?",
                ("college-of-science",),
            )[0][0],
            20,
        )
        self.assertEqual(
            self.database_rows("SELECT status FROM orders WHERE id = ?", (order_id,))[0][0],
            "Cancelled",
        )

    def test_dashboard_is_local_only_and_database_files_are_not_served(self):
        remote_client = self.app.test_client()
        response = remote_client.get(
            "/dashboard", environ_overrides={"REMOTE_ADDR": "192.168.1.20"}
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.client.get("/instance/pera_paraan.sqlite3").status_code, 404)
        self.assertEqual(self.client.get("/database.py").status_code, 404)
        self.assertEqual(self.client.get("/products.json").status_code, 404)
        shop = self.client.get("/ITEMS.HTML")
        self.assertEqual(shop.status_code, 200)
        self.assertNotIn(b"/dashboard", shop.data)


if __name__ == "__main__":
    unittest.main()