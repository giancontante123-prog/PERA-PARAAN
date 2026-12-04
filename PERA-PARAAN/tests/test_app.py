import json
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path

from app import ROOT, create_app


class StoreApiTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        temporary_path = Path(self.temporary_directory.name)
        self.database_path = temporary_path / "test.sqlite3"
        self.orders_path = temporary_path / "orders.json"
        self.orders_path.write_text('{"orders": []}', encoding="utf-8")
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE": self.database_path,
                "PRODUCTS_FILE": ROOT / "products.json",
                "ORDERS_FILE": self.orders_path,
            }
        )
        self.client = self.app.test_client()

    def pickup_fields(self):
        return {
            "fulfillment": "pickup",
            "pickupCampus": "PUP Main",
            "pickupDate": date.today().isoformat(),
            "pickupTime": "12:30",
        }

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_product_catalog_is_loaded_from_json_into_database(self):
        response = self.client.get("/api/products")

        self.assertEqual(response.status_code, 200)
        products = response.get_json()
        self.assertEqual(len(products), 13)
        science = next(product for product in products if product["id"] == "college-of-science")
        self.assertEqual(science["price"], 50)
        self.assertTrue(science["available"])

    def test_checkout_saves_server_priced_order_to_sqlite_and_json(self):
        response = self.client.post(
            "/api/orders",
            json={
                "name": "Test Customer",
                "contact": "test@example.com",
                **self.pickup_fields(),
                "termsAccepted": True,
                "items": [
                    {"productId": "college-of-science", "quantity": 2, "price": 0.01}
                ],
            },
        )

        self.assertEqual(response.status_code, 201)
        order = response.get_json()["order"]
        self.assertEqual(order["total"], 100)
        self.assertEqual(order["items"][0]["price"], 50)

        connection = sqlite3.connect(self.database_path)
        try:
            saved_order = connection.execute(
                "SELECT customer_name, total FROM orders WHERE order_id = ?",
                (order["id"],),
            ).fetchone()
            saved_item = connection.execute(
                "SELECT product_name, quantity, line_total FROM order_items WHERE order_id = ?",
                (order["id"],),
            ).fetchone()
        finally:
            connection.close()
        self.assertEqual(saved_order, ("Test Customer", 100))
        self.assertEqual(saved_item, ("College Of Science", 2, 100))

        exported = json.loads(self.orders_path.read_text(encoding="utf-8"))
        self.assertEqual(exported["orders"][0]["orderId"], order["id"])
        self.assertEqual(exported["orders"][0]["items"][0]["lineTotal"], 100)

        dashboard_orders = self.client.get("/api/admin/orders")
        self.assertEqual(dashboard_orders.status_code, 200)
        saved_order = dashboard_orders.get_json()[0]
        self.assertEqual(saved_order["customer"]["name"], "Test Customer")
        self.assertEqual(saved_order["status"], "Pending")
        self.assertEqual(saved_order["items"][0]["quantity"], 2)

    def test_checkout_rejects_unknown_or_unavailable_products(self):
        response = self.client.post(
            "/api/orders",
            json={
                "name": "Test Customer",
                "contact": "test@example.com",
                **self.pickup_fields(),
                "termsAccepted": True,
                "items": [{"productId": "unknown-product", "quantity": 1}],
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("unavailable", response.get_json()["error"])
        self.assertEqual(json.loads(self.orders_path.read_text(encoding="utf-8")), {"orders": []})

    def test_checkout_rejects_delivery(self):
        response = self.client.post(
            "/api/orders",
            json={
                "name": "Test Customer",
                "contact": "test@example.com",
                "fulfillment": "delivery",
                "termsAccepted": True,
                "items": [{"productId": "college-of-science", "quantity": 1}],
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("pickup only", response.get_json()["error"])

    def test_dashboard_can_change_order_status_and_remove_order(self):
        response = self.client.post(
            "/api/orders",
            json={
                "name": "Order Admin Test",
                "contact": "order-test@example.com",
                **self.pickup_fields(),
                "termsAccepted": True,
                "items": [{"productId": "college-of-science", "quantity": 1}],
            },
        )
        self.assertEqual(response.status_code, 201)
        order_id = response.get_json()["order"]["id"]

        changed = self.client.patch(
            f"/api/admin/orders/{order_id}",
            json={"status": "Cancelled"},
        )
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(changed.get_json()["status"], "Cancelled")
        archived = json.loads(self.orders_path.read_text(encoding="utf-8"))
        self.assertEqual(archived["orders"][0]["status"], "Cancelled")

        completed = self.client.patch(
            f"/api/admin/orders/{order_id}",
            json={"status": "Completed"},
        )
        self.assertEqual(completed.status_code, 200)
        self.assertEqual(
            json.loads(self.orders_path.read_text(encoding="utf-8"))["orders"][0]["status"],
            "Completed",
        )

        removed = self.client.delete(f"/api/admin/orders/{order_id}")
        self.assertEqual(removed.status_code, 200)
        self.assertEqual(json.loads(self.orders_path.read_text(encoding="utf-8")), {"orders": []})
        self.assertEqual(self.client.get("/api/admin/orders").get_json(), [])
        connection = sqlite3.connect(self.database_path)
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM order_items WHERE order_id = ?", (order_id,)
                ).fetchone()[0],
                0,
            )
        finally:
            connection.close()

    def test_dashboard_rejects_invalid_order_status(self):
        response = self.client.patch(
            "/api/admin/orders/missing-order",
            json={"status": "Shipped"},
        )

        self.assertEqual(response.status_code, 400)

    def test_dashboard_can_add_edit_and_remove_products(self):
        original_orders = self.orders_path.read_text(encoding="utf-8")
        product = {
            "name": "Dashboard Test Product",
            "collection": "stickers",
            "price": 25.5,
            "originalPrice": 30,
            "discount": 15,
            "stock": 4,
            "label": "NEW",
            "image": "images/1.jpg",
            "alt": "Test product",
            "available": True,
            "bestseller": False,
            "comingSoon": False,
        }
        added = self.client.post("/api/admin/products", json=product)

        self.assertEqual(added.status_code, 201)
        product_id = added.get_json()["product"]["id"]
        self.assertEqual(product_id, "dashboard-test-product")

        product["name"] = "Updated Dashboard Test Product"
        product["price"] = 27.5
        product["stock"] = 8
        updated = self.client.patch(f"/api/admin/products/{product_id}", json=product)

        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.get_json()["product"]["price"], 27.5)
        shop_products = self.client.get("/api/products").get_json()
        stored_product = next(item for item in shop_products if item["id"] == product_id)
        self.assertEqual(stored_product["name"], "Updated Dashboard Test Product")
        self.assertEqual(stored_product["stock"], 8)

        removed = self.client.delete(f"/api/admin/products/{product_id}")

        self.assertEqual(removed.status_code, 200)
        self.assertEqual(self.orders_path.read_text(encoding="utf-8"), original_orders)
        self.assertNotIn(
            product_id,
            [item["id"] for item in json.loads((Path(self.app.config["PRODUCTS_FILE"])).read_text(encoding="utf-8"))],
        )
        self.assertNotIn(
            product_id,
            [item["id"] for item in self.client.get("/api/products").get_json()],
        )

    def test_dashboard_and_admin_api_are_local_only(self):
        dashboard = self.client.get(
            "/dashboard",
            environ_base={"REMOTE_ADDR": "192.0.2.10"},
        )
        products = self.client.get(
            "/api/admin/products",
            environ_base={"REMOTE_ADDR": "192.0.2.10"},
        )
        orders = self.client.get(
            "/api/admin/orders",
            environ_base={"REMOTE_ADDR": "192.0.2.10"},
        )
        dashboard_file = self.client.get(
            "/dashboard.html",
            environ_base={"REMOTE_ADDR": "192.0.2.10"},
        )

        self.assertEqual(dashboard.status_code, 403)
        self.assertEqual(products.status_code, 403)
        self.assertEqual(orders.status_code, 403)
        self.assertEqual(dashboard_file.status_code, 403)

    def test_api_http_errors_are_returned_as_json(self):
        response = self.client.post("/api/admin/orders")

        self.assertEqual(response.status_code, 405)
        self.assertTrue(response.is_json)
        self.assertIn("error", response.get_json())

    def test_unexpected_api_errors_are_returned_as_json(self):
        @self.app.get("/api/test-error")
        def fail_api_request():
            raise RuntimeError("test-only failure")

        self.app.testing = False
        response = self.client.get("/api/test-error")

        self.assertEqual(response.status_code, 500)
        self.assertTrue(response.is_json)
        self.assertIn("error", response.get_json())


if __name__ == "__main__":
    unittest.main()
