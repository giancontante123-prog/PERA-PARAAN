import ipaddress
import hmac
import os
import secrets
import sqlite3
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, send_from_directory
from werkzeug.exceptions import BadRequest

from database import connect_db, init_db


BASE_DIR = Path(__file__).resolve().parent
ORDER_STATUSES = ("Pending", "Confirmed", "Preparing", "Completed", "Cancelled")
PICKUP_CAMPUSES = ("PUP Main", "PUP Sto. Tomas")


class CheckoutError(ValueError):
    pass


def _clean_text(value, label, maximum):
    if not isinstance(value, str):
        raise CheckoutError(f"{label} is required.")
    value = value.strip()
    if not value:
        raise CheckoutError(f"{label} is required.")
    if len(value) > maximum:
        raise CheckoutError(f"{label} must be {maximum} characters or fewer.")
    return value


def _validate_checkout(data):
    if not isinstance(data, dict):
        raise CheckoutError("Checkout details must be sent as JSON.")

    customer_name = _clean_text(data.get("name"), "Name", 120)
    contact = _clean_text(data.get("contact"), "Contact information", 160)
    fulfillment = data.get("fulfillment")
    if fulfillment not in ("pickup", "delivery"):
        raise CheckoutError("Choose pickup or delivery.")
    if data.get("termsAccepted") is not True:
        raise CheckoutError("Accept the terms before placing an order.")

    notes = data.get("notes", "")
    if not isinstance(notes, str) or len(notes) > 1000:
        raise CheckoutError("Additional details must be 1000 characters or fewer.")
    notes = notes.strip()

    pickup_campus = ""
    pickup_date = ""
    pickup_time = ""
    if fulfillment == "pickup":
        pickup_campus = data.get("pickupCampus")
        pickup_date = data.get("pickupDate")
        pickup_time = data.get("pickupTime")
        if pickup_campus not in PICKUP_CAMPUSES:
            raise CheckoutError("Choose a valid pickup campus.")
        try:
            selected_date = date.fromisoformat(pickup_date)
        except (TypeError, ValueError):
            raise CheckoutError("Choose a valid pickup date.") from None
        if not date.today() <= selected_date <= date.today() + timedelta(days=15):
            raise CheckoutError("Pickup must be scheduled within the next 15 days.")
        try:
            selected_time = time.fromisoformat(pickup_time)
        except (TypeError, ValueError):
            raise CheckoutError("Choose a valid pickup time.") from None
        if not time(12, 0) <= selected_time <= time(18, 0):
            raise CheckoutError("Pickup time must be between 12:00 PM and 6:00 PM.")

    raw_items = data.get("items")
    if not isinstance(raw_items, list) or not raw_items or len(raw_items) > 30:
        raise CheckoutError("Add at least one product to your order.")

    quantities = {}
    for item in raw_items:
        if not isinstance(item, dict):
            raise CheckoutError("Each order item must include a product and quantity.")
        product_id = item.get("productId")
        quantity = item.get("quantity")
        if not isinstance(product_id, str) or not product_id:
            raise CheckoutError("Each order item must include a valid product.")
        if type(quantity) is not int or not 1 <= quantity <= 100:
            raise CheckoutError("Product quantities must be whole numbers from 1 to 100.")
        quantities[product_id] = quantities.get(product_id, 0) + quantity
        if quantities[product_id] > 100:
            raise CheckoutError("A product quantity cannot exceed 100.")

    return {
        "customer_name": customer_name,
        "contact": contact,
        "fulfillment": fulfillment,
        "pickup_campus": pickup_campus,
        "pickup_date": pickup_date,
        "pickup_time": pickup_time,
        "notes": notes,
        "quantities": quantities,
    }


def _local_request_only():
    try:
        remote_address = ipaddress.ip_address(request.remote_addr or "")
    except ValueError:
        abort(404)
    if not remote_address.is_loopback:
        abort(404)


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=str(BASE_DIR / "instance" / "pera_paraan.sqlite3"),
        PRODUCTS_JSON=str(BASE_DIR / "products.json"),
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    if test_config:
        app.config.update(test_config)
    app.config["DASHBOARD_CSRF_TOKEN"] = secrets.token_urlsafe(32)
    init_db(app.config["DATABASE"], app.config["PRODUCTS_JSON"])

    @app.cli.command("init-db")
    def initialize_database():
        init_db(app.config["DATABASE"], app.config["PRODUCTS_JSON"])
        print("Database initialized.")

    @app.get("/")
    def home():
        return send_from_directory(BASE_DIR, "index.html")

    @app.get("/<path:filename>")
    def website_file(filename):
        allowed_extensions = {".html", ".css", ".js", ".jpg", ".jpeg", ".png", ".svg"}
        path_parts = Path(filename).parts
        private_directories = {"instance", "templates", "tests", "__pycache__", ".venv"}
        if (
            Path(filename).suffix.lower() not in allowed_extensions
            or not path_parts
            or path_parts[0] in private_directories
            or any(part.startswith(".") for part in path_parts)
        ):
            abort(404)
        return send_from_directory(BASE_DIR, filename)

    @app.get("/api/products")
    def list_products():
        connection = connect_db(app.config["DATABASE"])
        try:
            rows = connection.execute(
                """
                SELECT id, name, category, price, original_price, discount,
                       stock, available, image_path, bestseller
                FROM products
                ORDER BY CASE category WHEN 'stickers' THEN 0 ELSE 1 END,
                         bestseller DESC, name COLLATE NOCASE
                """
            ).fetchall()
        finally:
            connection.close()

        return jsonify(
            products=[
                {
                    "id": row["id"],
                    "name": row["name"],
                    "category": row["category"],
                    "price": row["price"],
                    "originalPrice": row["original_price"],
                    "discount": row["discount"],
                    "stock": row["stock"],
                    "available": bool(row["available"]),
                    "image": row["image_path"],
                    "bestSeller": bool(row["bestseller"]),
                }
                for row in rows
            ]
        )

    @app.post("/api/orders")
    def create_order():
        if not request.is_json:
            return jsonify(error="Checkout details must be sent as JSON."), 415
        try:
            checkout = _validate_checkout(request.get_json())
        except BadRequest:
            return jsonify(error="Checkout details contain invalid JSON."), 400
        except CheckoutError as error:
            return jsonify(error=str(error)), 400

        connection = connect_db(app.config["DATABASE"])
        try:
            connection.execute("BEGIN IMMEDIATE")
            products = {}
            for product_id, quantity in checkout["quantities"].items():
                product = connection.execute(
                    "SELECT id, name, price, stock, available FROM products WHERE id = ?",
                    (product_id,),
                ).fetchone()
                if product is None or not product["available"]:
                    raise CheckoutError("One or more selected products are unavailable.")
                if product["stock"] < quantity:
                    raise CheckoutError(
                        f"Only {product['stock']} of {product['name']} remain in stock."
                    )
                products[product_id] = product

            total_cents = 0
            line_items = []
            for product_id, quantity in checkout["quantities"].items():
                product = products[product_id]
                unit_cents = int(
                    (Decimal(str(product["price"])) * 100).quantize(
                        Decimal("1"), rounding=ROUND_HALF_UP
                    )
                )
                total_cents += unit_cents * quantity
                line_items.append((product, quantity, unit_cents))

            created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            cursor = connection.execute(
                """
                INSERT INTO orders
                    (customer_name, contact, fulfillment, pickup_campus,
                     pickup_date, pickup_time, notes, total, status, created_at,
                     terms_accepted)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?, 1)
                """,
                (
                    checkout["customer_name"],
                    checkout["contact"],
                    checkout["fulfillment"],
                    checkout["pickup_campus"],
                    checkout["pickup_date"],
                    checkout["pickup_time"],
                    checkout["notes"],
                    total_cents / 100,
                    created_at,
                ),
            )
            order_id = cursor.lastrowid

            for product, quantity, unit_cents in line_items:
                updated = connection.execute(
                    """
                    UPDATE products SET stock = stock - ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ? AND available = 1 AND stock >= ?
                    """,
                    (quantity, product["id"], quantity),
                )
                if updated.rowcount != 1:
                    raise CheckoutError(
                        f"Stock changed while placing the order for {product['name']}."
                    )
                connection.execute(
                    """
                    INSERT INTO order_items
                        (order_id, product_id, product_name, unit_price, quantity, line_total)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        order_id,
                        product["id"],
                        product["name"],
                        unit_cents / 100,
                        quantity,
                        unit_cents * quantity / 100,
                    ),
                )

            connection.commit()
        except CheckoutError as error:
            connection.rollback()
            return jsonify(error=str(error)), 400
        except sqlite3.Error:
            connection.rollback()
            app.logger.exception("Could not save an order.")
            return jsonify(error="The order could not be saved. Please try again."), 500
        finally:
            connection.close()

        return jsonify(
            orderId=order_id,
            createdAt=created_at,
            total=total_cents / 100,
            status="Pending",
        ), 201

    @app.get("/dashboard")
    def dashboard():
        _local_request_only()
        connection = connect_db(app.config["DATABASE"])
        try:
            orders = [
                dict(row)
                for row in connection.execute(
                    "SELECT * FROM orders ORDER BY created_at DESC, id DESC"
                ).fetchall()
            ]
            for order in orders:
                order["items"] = [
                    dict(item)
                    for item in connection.execute(
                        """
                        SELECT product_name, unit_price, quantity, line_total
                        FROM order_items WHERE order_id = ? ORDER BY id
                        """,
                        (order["id"],),
                    ).fetchall()
                ]
            products = [
                dict(row)
                for row in connection.execute(
                    """
                    SELECT name, category, price, stock, available
                    FROM products
                    ORDER BY CASE category WHEN 'stickers' THEN 0 ELSE 1 END,
                             name COLLATE NOCASE
                    """
                ).fetchall()
            ]
        finally:
            connection.close()
        return render_template(
            "admin_dashboard.html",
            orders=orders,
            products=products,
            order_statuses=ORDER_STATUSES,
            csrf_token=app.config["DASHBOARD_CSRF_TOKEN"],
        )

    @app.post("/dashboard/orders/<int:order_id>/status")
    def update_order_status(order_id):
        _local_request_only()
        submitted_token = request.form.get("csrf_token", "")
        if not hmac.compare_digest(
            submitted_token, app.config["DASHBOARD_CSRF_TOKEN"]
        ):
            abort(400)
        new_status = request.form.get("status", "")
        if new_status not in ORDER_STATUSES:
            abort(400)

        connection = connect_db(app.config["DATABASE"])
        try:
            connection.execute("BEGIN IMMEDIATE")
            order = connection.execute(
                "SELECT status FROM orders WHERE id = ?", (order_id,)
            ).fetchone()
            if order is None:
                abort(404)
            old_status = order["status"]
            if old_status != new_status:
                items = connection.execute(
                    "SELECT product_id, quantity FROM order_items WHERE order_id = ?",
                    (order_id,),
                ).fetchall()
                if old_status != "Cancelled" and new_status == "Cancelled":
                    for item in items:
                        connection.execute(
                            """
                            UPDATE products SET stock = stock + ?, updated_at = CURRENT_TIMESTAMP
                            WHERE id = ?
                            """,
                            (item["quantity"], item["product_id"]),
                        )
                elif old_status == "Cancelled" and new_status != "Cancelled":
                    for item in items:
                        updated = connection.execute(
                            """
                            UPDATE products SET stock = stock - ?, updated_at = CURRENT_TIMESTAMP
                            WHERE id = ? AND available = 1 AND stock >= ?
                            """,
                            (item["quantity"], item["product_id"], item["quantity"]),
                        )
                        if updated.rowcount != 1:
                            raise CheckoutError(
                                "There is not enough stock to reopen this cancelled order."
                            )
                connection.execute(
                    "UPDATE orders SET status = ? WHERE id = ?", (new_status, order_id)
                )
            connection.commit()
        except CheckoutError as error:
            connection.rollback()
            return str(error), 409
        except sqlite3.Error:
            connection.rollback()
            app.logger.exception("Could not update order status.")
            return "The order status could not be updated.", 500
        finally:
            connection.close()
        return "", 303, {"Location": "/dashboard"}

    return app


app = create_app()


if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG") == "1"
    host = "127.0.0.1" if debug_mode else "0.0.0.0"
    app.run(host=host, port=5000, debug=debug_mode)