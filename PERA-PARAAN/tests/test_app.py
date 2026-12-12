import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from app import ROOT, create_app


class StoreApiTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        temporary_path = Path(self.temporary_directory.name)
        self.database_path = temporary_path / "test.sqlite3"
        self.orders_path = temporary_path / "orders.json"
        self.products_path = temporary_path / "products.json"
        self.orders_path.write_text('{"orders": []}', encoding="utf-8")
        self.products_path.write_text(
            (ROOT / "products.json").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE": self.database_path,
                "PRODUCTS_FILE": self.products_path,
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
        self.assertEqual(order["items"][0]["stockRemaining"], 18)
        shop_product = next(
            product
            for product in self.client.get("/api/products").get_json()
            if product["id"] == "college-of-science"
        )
        dashboard_product = next(
            product
            for product in self.client.get("/api/admin/products").get_json()
            if product["id"] == "college-of-science"
        )
        self.assertEqual(shop_product["stock"], 18)
        self.assertEqual(dashboard_product["stock"], 18)
        saved_products = json.loads(self.products_path.read_text(encoding="utf-8"))
        saved_product = next(
            product
            for product in saved_products
            if product["id"] == "college-of-science"
        )
        self.assertEqual(saved_product["stock"], 18)
        saved_product["stock"] = 20
        self.products_path.write_text(
            json.dumps(saved_products, indent=2) + "\n",
            encoding="utf-8",
        )
        restarted_app = create_app(
            {
                "TESTING": True,
                "DATABASE": self.database_path,
                "PRODUCTS_FILE": self.products_path,
                "ORDERS_FILE": self.orders_path,
            }
        )
        restarted_product = next(
            product
            for product in restarted_app.test_client().get("/api/products").get_json()
            if product["id"] == "college-of-science"
        )
        self.assertEqual(restarted_product["stock"], 18)
        synced_product = next(
            product
            for product in json.loads(self.products_path.read_text(encoding="utf-8"))
            if product["id"] == "college-of-science"
        )
        self.assertEqual(synced_product["stock"], 18)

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
        product = next(
            product
            for product in self.client.get("/api/products").get_json()
            if product["id"] == "college-of-science"
        )
        self.assertEqual(product["stock"], 20)

    def test_checkout_rejects_quantity_above_stock_without_deducting_inventory(self):
        response = self.client.post(
            "/api/orders",
            json={
                "name": "Test Customer",
                "contact": "test@example.com",
                **self.pickup_fields(),
                "termsAccepted": True,
                "items": [
                    {"productId": "college-of-science", "quantity": 21}
                ],
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("Only 20", response.get_json()["error"])
        product = next(
            product
            for product in self.client.get("/api/admin/products").get_json()
            if product["id"] == "college-of-science"
        )
        self.assertEqual(product["stock"], 20)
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

    def test_dashboard_can_change_order_status(self):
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
        product = next(
            product
            for product in self.client.get("/api/products").get_json()
            if product["id"] == "college-of-science"
        )
        self.assertEqual(product["stock"], 19)

        changed = self.client.patch(
            f"/api/admin/orders/{order_id}",
            json={"status": "Cancelled"},
        )
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(changed.get_json()["status"], "Cancelled")
        product = next(
            product
            for product in self.client.get("/api/admin/products").get_json()
            if product["id"] == "college-of-science"
        )
        self.assertEqual(product["stock"], 20)
        repeated_cancel = self.client.patch(
            f"/api/admin/orders/{order_id}",
            json={"status": "Cancelled"},
        )
        self.assertEqual(repeated_cancel.status_code, 200)
        product = next(
            product
            for product in self.client.get("/api/products").get_json()
            if product["id"] == "college-of-science"
        )
        self.assertEqual(product["stock"], 20)
        archived = json.loads(self.orders_path.read_text(encoding="utf-8"))
        self.assertEqual(archived["orders"][0]["status"], "Cancelled")

        completed = self.client.patch(
            f"/api/admin/orders/{order_id}",
            json={"status": "Completed"},
        )
        self.assertEqual(completed.status_code, 200)
        product = next(
            product
            for product in self.client.get("/api/products").get_json()
            if product["id"] == "college-of-science"
        )
        self.assertEqual(product["stock"], 19)
        self.assertEqual(
            json.loads(self.orders_path.read_text(encoding="utf-8"))["orders"][0]["status"],
            "Completed",
        )

        removed = self.client.delete(f"/api/admin/orders/{order_id}")
        self.assertEqual(removed.status_code, 405)
        self.assertEqual(
            json.loads(self.orders_path.read_text(encoding="utf-8"))["orders"][0]["orderId"],
            order_id,
        )
        connection = sqlite3.connect(self.database_path)
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM order_items WHERE order_id = ?", (order_id,)
                ).fetchone()[0],
                1,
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

    def test_product_edit_without_stock_keeps_ordered_stock_reduction(self):
        order = self.client.post(
            "/api/orders",
            json={
                "name": "Stock Preservation Test",
                "contact": "stock-test@example.com",
                **self.pickup_fields(),
                "termsAccepted": True,
                "items": [
                    {"productId": "college-of-science", "quantity": 2}
                ],
            },
        )
        self.assertEqual(order.status_code, 201)

        product = next(
            item
            for item in self.client.get("/api/admin/products").get_json()
            if item["id"] == "college-of-science"
        )
        product_data = dict(product)
        product_data.pop("id")
        product_data.pop("stock")
        product_data["price"] = 51
        updated = self.client.patch(
            "/api/admin/products/college-of-science",
            json=product_data,
        )

        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.get_json()["product"]["stock"], 18)
        current_product = next(
            item
            for item in self.client.get("/api/products").get_json()
            if item["id"] == "college-of-science"
        )
        self.assertEqual(current_product["stock"], 18)

    def test_admin_stock_edit_is_reflected_by_both_product_apis_and_catalog(self):
        product = next(
            item
            for item in self.client.get("/api/admin/products").get_json()
            if item["id"] == "college-of-science"
        )
        product.pop("id")
        product["stock"] = 15

        updated = self.client.patch(
            "/api/admin/products/college-of-science",
            json=product,
        )

        self.assertEqual(updated.status_code, 200)
        for endpoint in ("/api/products", "/api/admin/products"):
            saved = next(
                item
                for item in self.client.get(endpoint).get_json()
                if item["id"] == "college-of-science"
            )
            self.assertEqual(saved["stock"], 15)
        catalog = json.loads(self.products_path.read_text(encoding="utf-8"))
        saved = next(item for item in catalog if item["id"] == "college-of-science")
        self.assertEqual(saved["stock"], 15)

    def test_concurrent_orders_never_reduce_stock_below_zero(self):
        product = next(
            item
            for item in self.client.get("/api/admin/products").get_json()
            if item["id"] == "college-of-science"
        )
        product.pop("id")
        product["stock"] = 1
        updated = self.client.patch(
            "/api/admin/products/college-of-science",
            json=product,
        )
        self.assertEqual(updated.status_code, 200)

        payload = {
            "name": "Concurrent Customer",
            "contact": "concurrent-test@example.com",
            **self.pickup_fields(),
            "termsAccepted": True,
            "items": [{"productId": "college-of-science", "quantity": 1}],
        }

        def place_order():
            with self.app.test_client() as client:
                return client.post("/api/orders", json=payload).status_code

        with ThreadPoolExecutor(max_workers=2) as executor:
            statuses = list(executor.map(lambda _index: place_order(), range(2)))

        self.assertEqual(sorted(statuses), [201, 400])
        final_product = next(
            item
            for item in self.client.get("/api/products").get_json()
            if item["id"] == "college-of-science"
        )
        self.assertEqual(final_product["stock"], 0)

    def test_zero_stock_product_is_rejected_at_checkout(self):
        product = next(
            item
            for item in self.client.get("/api/admin/products").get_json()
            if item["id"] == "college-of-science"
        )
        product.pop("id")
        product["stock"] = 0
        updated = self.client.patch(
            "/api/admin/products/college-of-science",
            json=product,
        )
        self.assertEqual(updated.status_code, 200)

        response = self.client.post(
            "/api/orders",
            json={
                "name": "Out Of Stock Customer",
                "contact": "out-of-stock-test@example.com",
                **self.pickup_fields(),
                "termsAccepted": True,
                "items": [{"productId": "college-of-science", "quantity": 1}],
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("Only 0", response.get_json()["error"])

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
