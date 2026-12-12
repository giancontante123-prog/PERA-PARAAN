import ipaddress
import json
import math
import os
import re
import secrets
import socket
import sqlite3
import tempfile
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, current_app, g, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException


ROOT = Path(__file__).resolve().parent
ALLOWED_SITE_SUFFIXES = {".css", ".html", ".js", ".jpg", ".jpeg", ".png", ".svg"}


def create_app(test_config=None):
    app = Flask(__name__, static_folder=None)
    app.config.from_mapping(
        DATABASE=ROOT / "instance" / "peraparaan.sqlite3",
        PRODUCTS_FILE=ROOT / "products.json",
        ORDERS_FILE=ROOT / "instance" / "orders.json",
    )
    if test_config:
        app.config.update(test_config)

    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    Path(app.config["ORDERS_FILE"]).parent.mkdir(parents=True, exist_ok=True)
    initialize_database(app)

    @app.before_request
    def restrict_dashboard_to_localhost():
        is_dashboard_request = (
            request.path
            in {
                "/dashboard",
                "/dashboard/",
                "/dashboar",
                "/dashboard.html",
                "/dashboard.css",
                "/dashboard.js",
            }
            or request.path.startswith("/api/admin/")
        )
        if is_dashboard_request and not is_loopback_address(request.remote_addr):
            return jsonify(error="The product dashboard is only available on this computer."), 403

    @app.errorhandler(HTTPException)
    def handle_api_http_error(error):
        if request.path.startswith("/api/"):
            return jsonify(error=error.description), error.code or 500
        return error

    @app.errorhandler(500)
    def handle_api_server_error(error):
        if request.path.startswith("/api/"):
            return jsonify(error="The server could not complete this request. Please try again."), 500
        return error

    @app.teardown_appcontext
    def close_database(_error=None):
        connection = g.pop("database", None)
        if connection is not None:
            if _error is not None:
                connection.rollback()
            connection.close()

    @app.get("/")
    def home():
        return send_from_directory(ROOT, "index.html")

    @app.get("/dashboard")
    @app.get("/dashboard/")
    @app.get("/dashboar")
    def product_dashboard():
        return send_from_directory(ROOT, "dashboard.html")

    @app.get("/api/products")
    def list_products():
        connection = get_database()
        rows = connection.execute(
            """SELECT product_id, name, image, alt, collection, price, stock,
                      available, original_price, discount, bestseller, label, coming_soon
               FROM products ORDER BY rowid"""
        ).fetchall()
        return jsonify([serialize_product(row) for row in rows])

    @app.get("/api/admin/products")
    def admin_list_products():
        rows = get_database().execute(
            """SELECT product_id, name, image, alt, collection, price, stock,
                      available, original_price, discount, bestseller, label, coming_soon
               FROM products ORDER BY rowid"""
        ).fetchall()
        return jsonify([serialize_product(row) for row in rows])

    @app.get("/api/admin/orders")
    def admin_list_orders():
        connection = get_database()
        orders = connection.execute(
            """SELECT order_id, customer_name, contact, fulfillment, pickup_campus,
                      pickup_date, pickup_time, notes, total, status, created_at,
                      terms_accepted
               FROM orders ORDER BY julianday(created_at) DESC, rowid DESC"""
        ).fetchall()
        return jsonify(
            [
                {
                    "id": order["order_id"],
                    "customer": {
                        "name": order["customer_name"],
                        "contact": order["contact"],
                    },
                    "fulfillment": {
                        "method": order["fulfillment"],
                        "pickupCampus": order["pickup_campus"],
                        "pickupDate": order["pickup_date"],
                        "pickupTime": order["pickup_time"],
                    },
                    "notes": order["notes"],
                    "total": order["total"],
                    "status": order["status"],
                    "createdAt": order["created_at"],
                    "termsAccepted": bool(order["terms_accepted"]),
                    "items": [
                        {
                            "productId": item["product_id"],
                            "productName": item["product_name"],
                            "unitPrice": item["unit_price"],
                            "quantity": item["quantity"],
                            "lineTotal": item["line_total"],
                        }
                        for item in connection.execute(
                            """SELECT product_id, product_name, unit_price, quantity,
                                      line_total
                               FROM order_items WHERE order_id = ? ORDER BY item_id""",
                            (order["order_id"],),
                        ).fetchall()
                    ],
                }
                for order in orders
            ]
        )

    @app.patch("/api/admin/orders/<order_id>")
    def admin_update_order_status(order_id):
        data = request.get_json()
        if not isinstance(data, dict):
            return jsonify(error="Order status must be sent as a JSON object."), 400
        status = data.get("status")
        if not isinstance(status, str) or status not in {"Pending", "Cancelled", "Completed"}:
            return jsonify(error="Choose Pending, Cancelled, or Completed."), 400

        connection = get_database()
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            order = connection.execute(
                "SELECT status FROM orders WHERE order_id = ?", (order_id,)
            ).fetchone()
            if order is None:
                return jsonify(error="Order not found."), 404

            previous_status = order["status"]
            stock_delta = 0
            if previous_status != "Cancelled" and status == "Cancelled":
                stock_delta = 1
            elif previous_status == "Cancelled" and status != "Cancelled":
                stock_delta = -1

            if stock_delta:
                items = connection.execute(
                    """SELECT product_id, quantity FROM order_items
                       WHERE order_id = ?""",
                    (order_id,),
                ).fetchall()
                inventory_error = update_inventory(
                    connection,
                    items,
                    stock_delta,
                )
                if inventory_error:
                    return jsonify(error=inventory_error), 409

            connection.execute(
                "UPDATE orders SET status = ? WHERE order_id = ?",
                (status, order_id),
            )
        sync_inventory_files(connection, app.config)
        return jsonify(id=order_id, status=status)

    @app.post("/api/admin/products")
    def admin_add_product():
        data = request.get_json()
        product, error = validate_product(data)
        if error:
            return jsonify(error=error), 400

        product["id"] = make_product_id(product["name"])
        connection = get_database()
        if connection.execute(
            "SELECT 1 FROM products WHERE product_id = ?", (product["id"],)
        ).fetchone():
            return jsonify(error="A product with this name already exists."), 409

        products_file = Path(app.config["PRODUCTS_FILE"])
        products = read_products_file(products_file)
        products.append(product)
        try:
            with connection:
                upsert_product(connection, product)
                write_products_file(products_file, products)
        except OSError:
            current_app.logger.exception("Unable to save product catalog.")
            return jsonify(error="The product changes could not be saved to products.json."), 500
        except sqlite3.IntegrityError:
            return jsonify(error="A product with this name already exists."), 409
        return jsonify(product=product), 201

    @app.patch("/api/admin/products/<product_id>")
    def admin_update_product(product_id):
        data = request.get_json()
        connection = get_database()
        products_file = Path(app.config["PRODUCTS_FILE"])
        try:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                if isinstance(data, dict) and "stock" not in data:
                    existing_product = connection.execute(
                        "SELECT stock FROM products WHERE product_id = ?",
                        (product_id,),
                    ).fetchone()
                    if existing_product is None:
                        return jsonify(error="Product not found."), 404
                    data = {**data, "stock": existing_product["stock"]}

                product, error = validate_product(data)
                if error:
                    return jsonify(error=error), 400

                if connection.execute(
                    "SELECT 1 FROM products WHERE product_id = ?", (product_id,)
                ).fetchone() is None:
                    return jsonify(error="Product not found."), 404
                product["id"] = product_id
                products = read_products_file(products_file)
                for index, current in enumerate(products):
                    if current.get("id") == product_id:
                        products[index] = product
                        break
                else:
                    return jsonify(error="Product not found in products.json."), 404

                upsert_product(connection, product)
                write_products_file(products_file, products)
        except OSError:
            current_app.logger.exception("Unable to save product catalog.")
            return jsonify(error="The product changes could not be saved to products.json."), 500
        return jsonify(product=product)

    @app.delete("/api/admin/products/<product_id>")
    def admin_remove_product(product_id):
        connection = get_database()
        if connection.execute(
            "SELECT 1 FROM products WHERE product_id = ?", (product_id,)
        ).fetchone() is None:
            return jsonify(error="Product not found."), 404

        products_file = Path(app.config["PRODUCTS_FILE"])
        products = read_products_file(products_file)
        remaining_products = [product for product in products if product.get("id") != product_id]
        if len(remaining_products) == len(products):
            return jsonify(error="Product not found in products.json."), 404
        if not remaining_products:
            return jsonify(error="Keep at least one product in the catalog."), 409

        try:
            with connection:
                connection.execute("DELETE FROM products WHERE product_id = ?", (product_id,))
                write_products_file(products_file, remaining_products)
        except OSError:
            current_app.logger.exception("Unable to save product catalog.")
            return jsonify(error="The product changes could not be saved to products.json."), 500
        return jsonify(removed=product_id)

    @app.post("/api/orders")
    def create_order():
        data = request.get_json()
        if not isinstance(data, dict):
            return jsonify(error="The order must be a JSON object."), 400

        customer_name = required_text(data.get("name"))
        contact = required_text(data.get("contact"))
        if customer_name is None or contact is None:
            return jsonify(error="Name and contact are required."), 400

        fulfillment = data.get("fulfillment")
        if not isinstance(fulfillment, str) or fulfillment != "pickup":
            return jsonify(error="Checkout is pickup only."), 400
        terms_accepted = data.get("termsAccepted") is True
        if not terms_accepted:
            return jsonify(error="Accept the terms before placing the order."), 400

        pickup_campus = required_text(data.get("pickupCampus"))
        pickup_date = required_text(data.get("pickupDate"))
        pickup_time = required_text(data.get("pickupTime"))
        if not pickup_campus or not pickup_date or not pickup_time:
            return jsonify(error="Pickup campus, date, and time are required."), 400
        if pickup_campus not in {"PUP Main", "PUP Sto. Tomas"}:
            return jsonify(error="Choose a valid pickup campus."), 400
        try:
            pickup_day = date.fromisoformat(pickup_date)
            selected_time = time.fromisoformat(pickup_time)
        except ValueError:
            return jsonify(error="Enter a valid pickup date and time."), 400
        today = date.today()
        if pickup_day < today or pickup_day > today + timedelta(days=15):
            return jsonify(error="Pickup date must be within the next 15 days."), 400
        if not time(12, 0) <= selected_time <= time(18, 0):
            return jsonify(error="Pickup time must be between 12:00 and 18:00."), 400

        items = data.get("items")
        if not isinstance(items, list) or not items:
            return jsonify(error="Add at least one product to your order."), 400

        notes = data.get("notes", "")
        if not isinstance(notes, str):
            return jsonify(error="Order notes must be text."), 400

        clean_items = []
        seen_product_ids = set()
        connection = get_database()
        try:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                for item in items:
                    if not isinstance(item, dict):
                        return jsonify(error="Each order item must be an object."), 400
                    product_id = item.get("productId")
                    quantity = item.get("quantity")
                    if (
                        not isinstance(product_id, str)
                        or not isinstance(quantity, int)
                        or isinstance(quantity, bool)
                        or quantity < 1
                    ):
                        return jsonify(
                            error="Each item needs a product ID and a positive whole-number quantity."
                        ), 400
                    if product_id in seen_product_ids:
                        return jsonify(
                            error="Each product can only appear once in the order."
                        ), 400
                    seen_product_ids.add(product_id)
                    product = connection.execute(
                        """SELECT product_id, name, price, stock, available
                           FROM products WHERE product_id = ?""",
                        (product_id,),
                    ).fetchone()
                    if product is None or not product["available"]:
                        return jsonify(
                            error=(
                                "One or more selected products are unavailable. "
                                "Refresh the shop and try again."
                            )
                        ), 400
                    if quantity > product["stock"]:
                        return jsonify(
                            error=(
                                f"Only {product['stock']} of {product['name']} "
                                "are currently in stock."
                            )
                        ), 400
                    clean_items.append(
                        {
                            "productId": product["product_id"],
                            "productName": product["name"],
                            "unitPrice": product["price"],
                            "quantity": quantity,
                            "stockRemaining": product["stock"] - quantity,
                            "lineTotal": round(product["price"] * quantity, 2),
                        }
                    )

                inventory_error = update_inventory(
                    connection,
                    clean_items,
                    -1,
                )
                if inventory_error:
                    return jsonify(error=inventory_error), 409

                total = round(sum(item["lineTotal"] for item in clean_items), 2)
                order_id = f"PP-{secrets.token_hex(4).upper()}"
                created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
                connection.execute(
                    """INSERT INTO orders (
                           order_id, customer_name, contact, fulfillment, pickup_campus,
                           pickup_date, pickup_time, notes, total, status, created_at,
                           terms_accepted
                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        order_id,
                        customer_name,
                        contact,
                        fulfillment,
                        pickup_campus,
                        pickup_date,
                        pickup_time,
                        notes.strip(),
                        total,
                        "Pending",
                        created_at,
                        1,
                    ),
                )
                connection.executemany(
                    """INSERT INTO order_items (
                           order_id, product_id, product_name, unit_price, quantity, line_total
                       ) VALUES (?, ?, ?, ?, ?, ?)""",
                    [
                        (
                            order_id,
                            item["productId"],
                            item["productName"],
                            item["unitPrice"],
                            item["quantity"],
                            item["lineTotal"],
                        )
                        for item in clean_items
                    ],
                )
            sync_inventory_files(connection, app.config)
        except sqlite3.IntegrityError:
            return jsonify(error="This order could not be saved. Please try again."), 409

        return jsonify(
            order={
                "id": order_id,
                "createdAt": created_at,
                "customerName": customer_name,
                "items": [
                    {
                        "name": item["productName"],
                        "price": item["unitPrice"],
                        "quantity": item["quantity"],
                        "stockRemaining": item["stockRemaining"],
                    }
                    for item in clean_items
                ],
                "total": total,
            }
        ), 201

    @app.get("/<path:filename>")
    def site_files(filename):
        if Path(filename).suffix.lower() not in ALLOWED_SITE_SUFFIXES:
            return jsonify(error="Not found."), 404
        return send_from_directory(ROOT, filename)

    return app


def required_text(value):
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()


def is_loopback_address(address):
    if not address:
        return False
    try:
        return ipaddress.ip_address(address).is_loopback
    except ValueError:
        return False


def serialize_product(row):
    return {
        "id": row["product_id"],
        "name": row["name"],
        "image": row["image"],
        "alt": row["alt"],
        "collection": row["collection"],
        "price": row["price"],
        "stock": row["stock"],
        "available": bool(row["available"]),
        "originalPrice": row["original_price"],
        "discount": row["discount"],
        "bestseller": bool(row["bestseller"]),
        "label": row["label"],
        "comingSoon": bool(row["coming_soon"]),
    }


def validate_product(data):
    if not isinstance(data, dict):
        return None, "Product details must be sent as a JSON object."

    name = required_text(data.get("name"))
    collection = data.get("collection")
    if not name or len(name) > 120:
        return None, "Product name is required and must be 120 characters or fewer."
    if not isinstance(collection, str) or collection not in {"stickers", "special"}:
        return None, "Choose a valid product category."

    price = data.get("price")
    stock = data.get("stock")
    original_price = data.get("originalPrice")
    discount = data.get("discount", 0)
    if not is_finite_number(price) or price < 0:
        return None, "Enter a valid product price."
    if (
        not isinstance(stock, int)
        or isinstance(stock, bool)
        or not 0 <= stock <= 1_000_000
    ):
        return None, "Stock must be a whole number of zero or more."
    if original_price is not None and (
        not is_finite_number(original_price) or original_price < 0
    ):
        return None, "Enter a valid original price or leave it blank."
    if not is_finite_number(discount) or not 0 <= discount <= 100:
        return None, "Discount must be between 0 and 100."

    image = data.get("image", "")
    alt = data.get("alt", "")
    label = data.get("label", "")
    if not all(isinstance(value, str) for value in (image, alt, label)):
        return None, "Image path, image description, and product label must be text."
    if len(image) > 500 or len(alt) > 250 or len(label) > 80:
        return None, "Image path, description, or label is too long."
    try:
        parsed_image = urlsplit(image.strip())
    except ValueError:
        return None, "Enter a valid image path or HTTP(S) image URL."
    if parsed_image.scheme and parsed_image.scheme not in {"http", "https"}:
        return None, "Image links must use HTTP or HTTPS."
    if not parsed_image.scheme and (
        image.strip().startswith("//")
        or ".." in image.replace("\\", "/").split("/")
    ):
        return None, "Use a safe site-relative image path or an HTTP(S) image URL."

    flags = {}
    for field in ("available", "bestseller", "comingSoon"):
        value = data.get(field, False)
        if not isinstance(value, bool):
            return None, f"{field} must be true or false."
        flags[field] = value

    return (
        {
            "name": name,
            "image": image.strip(),
            "alt": alt.strip(),
            "collection": collection,
            "price": float(price),
            "stock": stock,
            "available": flags["available"],
            "originalPrice": (
                float(original_price) if original_price is not None else None
            ),
            "discount": float(discount),
            "bestseller": flags["bestseller"],
            "label": label.strip(),
            "comingSoon": flags["comingSoon"],
        },
        None,
    )


def is_finite_number(value):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


def make_product_id(name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")
    return slug or f"product-{secrets.token_hex(4)}"


def read_products_file(products_file):
    with products_file.open(encoding="utf-8") as file:
        products = json.load(file)
    if not isinstance(products, list) or any(
        not isinstance(product, dict) for product in products
    ):
        raise ValueError("products.json must contain a JSON array of products.")
    return products


def write_products_file(products_file, products):
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=products_file.parent, delete=False
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump(products, temporary_file, ensure_ascii=False, indent=2)
            temporary_file.write("\n")
        os.replace(temporary_path, products_file)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def update_inventory(connection, items, stock_delta):
    quantities = {}
    for item in items:
        item_keys = item.keys()
        product_id = (
            item["productId"] if "productId" in item_keys else item["product_id"]
        )
        if product_id is not None:
            quantities[product_id] = quantities.get(product_id, 0) + item["quantity"]

    updates = []
    for product_id, quantity in quantities.items():
        product = connection.execute(
            """SELECT stock, available, name FROM products
               WHERE product_id = ?""",
            (product_id,),
        ).fetchone()
        if product is None:
            if stock_delta < 0:
                return "One or more products in this order are no longer available."
            continue
        if stock_delta < 0 and not product["available"]:
            return f"{product['name']} is no longer available to order."
        new_stock = product["stock"] + stock_delta * quantity
        if new_stock < 0:
            return (
                f"Only {product['stock']} of {product['name']} remain in stock; "
                f"this order needs {quantity}."
            )
        if new_stock > 1_000_000:
            return f"The stock for {product['name']} exceeds the supported limit."
        updates.append((product_id, new_stock))

    for product_id, new_stock in updates:
        connection.execute(
            "UPDATE products SET stock = ? WHERE product_id = ?",
            (new_stock, product_id),
        )
    return None


def sync_inventory_files(connection, config):
    """Refresh JSON mirrors after the authoritative SQLite transaction commits."""
    try:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            products_file = Path(config["PRODUCTS_FILE"])
            products = read_products_file(products_file)
            stocks = {
                row["product_id"]: row["stock"]
                for row in connection.execute("SELECT product_id, stock FROM products")
            }
            for product in products:
                product_id = product.get("id")
                if product_id in stocks:
                    product["stock"] = stocks[product_id]
            write_products_file(products_file, products)
    except OSError:
        current_app.logger.exception(
            "SQLite inventory was saved, but products.json could not be refreshed."
        )

    try:
        export_orders(connection, Path(config["ORDERS_FILE"]))
    except OSError:
        current_app.logger.exception(
            "SQLite order data was saved, but orders.json could not be refreshed."
        )


def upsert_product(connection, product):
    connection.execute(
        """INSERT INTO products (
               product_id, name, image, alt, collection, price, stock, available,
               original_price, discount, bestseller, label, coming_soon
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(product_id) DO UPDATE SET
               name = excluded.name,
               image = excluded.image,
               alt = excluded.alt,
               collection = excluded.collection,
               price = excluded.price,
               stock = excluded.stock,
               available = excluded.available,
               original_price = excluded.original_price,
               discount = excluded.discount,
               bestseller = excluded.bestseller,
               label = excluded.label,
               coming_soon = excluded.coming_soon""",
        (
            product["id"],
            product["name"],
            product["image"],
            product["alt"],
            product["collection"],
            product["price"],
            product["stock"],
            int(product["available"]),
            product["originalPrice"],
            product["discount"],
            int(product["bestseller"]),
            product["label"],
            int(product["comingSoon"]),
        ),
    )


def get_database():
    if "database" not in g:
        g.database = sqlite3.connect(current_app.config["DATABASE"])
        g.database.row_factory = sqlite3.Row
        g.database.execute("PRAGMA foreign_keys = ON")
    return g.database


def initialize_database(app):
    connection = sqlite3.connect(app.config["DATABASE"])
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                product_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                image TEXT NOT NULL DEFAULT '',
                alt TEXT NOT NULL DEFAULT '',
                collection TEXT NOT NULL,
                price REAL NOT NULL CHECK (price >= 0),
                stock INTEGER NOT NULL CHECK (stock >= 0),
                available INTEGER NOT NULL CHECK (available IN (0, 1)),
                original_price REAL,
                discount REAL NOT NULL DEFAULT 0,
                bestseller INTEGER NOT NULL DEFAULT 0,
                label TEXT NOT NULL DEFAULT '',
                coming_soon INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                customer_name TEXT NOT NULL,
                contact TEXT NOT NULL,
                fulfillment TEXT NOT NULL,
                pickup_campus TEXT NOT NULL DEFAULT '',
                pickup_date TEXT NOT NULL DEFAULT '',
                pickup_time TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                total REAL NOT NULL CHECK (total >= 0),
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                terms_accepted INTEGER NOT NULL CHECK (terms_accepted IN (0, 1))
            );
            CREATE TABLE IF NOT EXISTS order_items (
                item_id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
                product_id TEXT,
                product_name TEXT NOT NULL,
                unit_price REAL NOT NULL CHECK (unit_price >= 0),
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                line_total REAL NOT NULL CHECK (line_total >= 0)
            );
            """
        )
        with connection:
            seed_products(connection, Path(app.config["PRODUCTS_FILE"]))
            existing_orders = connection.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
            if existing_orders == 0:
                import_existing_orders(connection, Path(app.config["ORDERS_FILE"]))
    finally:
        connection.close()


def seed_products(connection, products_file):
    with products_file.open(encoding="utf-8") as file:
        products = json.load(file)
    if not isinstance(products, list):
        raise ValueError("products.json must contain a JSON array.")

    catalog_changed = False
    for product in products:
        if not isinstance(product, dict):
            raise ValueError("Every products.json entry must be an object.")
        required = ("id", "name", "collection", "price", "stock", "available")
        if any(key not in product for key in required):
            raise ValueError(f"Product is missing one of the required fields: {required}.")
        connection.execute(
            """INSERT INTO products (
                   product_id, name, image, alt, collection, price, stock, available,
                   original_price, discount, bestseller, label, coming_soon
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(product_id) DO UPDATE SET
                   name = excluded.name,
                   image = excluded.image,
                   alt = excluded.alt,
                   collection = excluded.collection,
                   price = excluded.price,
                   available = excluded.available,
                   original_price = excluded.original_price,
                   discount = excluded.discount,
                   bestseller = excluded.bestseller,
                   label = excluded.label,
                   coming_soon = excluded.coming_soon""",
            (
                product["id"],
                product["name"],
                product.get("image", ""),
                product.get("alt", ""),
                product["collection"],
                product["price"],
                product["stock"],
                int(product["available"]),
                product.get("originalPrice"),
                product.get("discount", 0),
                int(product.get("bestseller", False)),
                product.get("label", ""),
                int(product.get("comingSoon", False)),
            ),
        )
        stored_stock = connection.execute(
            "SELECT stock FROM products WHERE product_id = ?",
            (product["id"],),
        ).fetchone()["stock"]
        if product["stock"] != stored_stock:
            product["stock"] = stored_stock
            catalog_changed = True
    if catalog_changed:
        write_products_file(products_file, products)


def import_existing_orders(connection, orders_file):
    if not orders_file.exists():
        return
    with orders_file.open(encoding="utf-8") as file:
        payload = json.load(file)
    if not isinstance(payload, dict) or not isinstance(payload.get("orders"), list):
        raise ValueError("orders.json must contain an object with an orders array.")

    for old_order in payload["orders"]:
        customer = old_order.get("customer", {})
        fulfillment = old_order.get("fulfillment", {})
        if not isinstance(customer, dict) or not isinstance(fulfillment, dict):
            continue
        order_id = str(old_order.get("orderId", old_order.get("id", "")))
        customer_name = str(customer.get("name", old_order.get("customerName", "")))
        contact = str(customer.get("contact", old_order.get("contact", "")))
        if not order_id or not customer_name or not contact:
            continue
        method = fulfillment.get("method", old_order.get("fulfillment", "delivery"))
        if not isinstance(method, str):
            method = "delivery"
        order_items = old_order.get("items", [])
        if not isinstance(order_items, list):
            order_items = []
        normalized_items = []
        for item in order_items:
            if not isinstance(item, dict):
                continue
            quantity = item.get("quantity", 0)
            price = item.get("unitPrice", item.get("price", 0))
            try:
                quantity = int(quantity)
                price = float(price)
            except (TypeError, ValueError):
                continue
            if quantity < 1 or price < 0:
                continue
            name = str(item.get("productName", item.get("name", "")))
            if not name:
                continue
            normalized_items.append(
                (
                    order_id,
                    item.get("productId"),
                    name,
                    price,
                    quantity,
                    round(price * quantity, 2),
                )
            )
        connection.execute(
            """INSERT OR IGNORE INTO orders (
                   order_id, customer_name, contact, fulfillment, pickup_campus,
                   pickup_date, pickup_time, notes, total, status, created_at,
                   terms_accepted
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                order_id,
                customer_name,
                contact,
                method,
                str(fulfillment.get("pickupCampus", "")),
                str(fulfillment.get("pickupDate", "")),
                str(fulfillment.get("pickupTime", "")),
                str(old_order.get("notes", "")),
                float(old_order.get("total", 0)),
                str(old_order.get("status", "Pending")),
                str(old_order.get("createdAt", "")),
                int(old_order.get("termsAccepted") is True),
            ),
        )
        if connection.execute("SELECT changes()").fetchone()[0]:
            connection.executemany(
                """INSERT INTO order_items (
                       order_id, product_id, product_name, unit_price, quantity, line_total
                   ) VALUES (?, ?, ?, ?, ?, ?)""",
                normalized_items,
            )


def export_orders(connection, orders_file):
    orders = []
    for order in connection.execute(
        """SELECT order_id, customer_name, contact, fulfillment, pickup_campus,
                  pickup_date, pickup_time, notes, total, status, created_at,
                  terms_accepted
           FROM orders ORDER BY rowid DESC"""
    ):
        items = connection.execute(
            """SELECT product_id, product_name, unit_price, quantity, line_total
               FROM order_items WHERE order_id = ? ORDER BY item_id""",
            (order["order_id"],),
        ).fetchall()
        orders.append(
            {
                "orderId": order["order_id"],
                "customer": {"name": order["customer_name"], "contact": order["contact"]},
                "fulfillment": {
                    "method": order["fulfillment"],
                    "pickupCampus": order["pickup_campus"],
                    "pickupDate": order["pickup_date"],
                    "pickupTime": order["pickup_time"],
                },
                "notes": order["notes"],
                "total": order["total"],
                "status": order["status"],
                "createdAt": order["created_at"],
                "termsAccepted": bool(order["terms_accepted"]),
                "items": [
                    {
                        "productId": item["product_id"],
                        "productName": item["product_name"],
                        "unitPrice": item["unit_price"],
                        "quantity": item["quantity"],
                        "lineTotal": item["line_total"],
                    }
                    for item in items
                ],
            }
        )

    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=orders_file.parent, delete=False
    ) as temporary_file:
        json.dump({"orders": orders}, temporary_file, ensure_ascii=False, indent=2)
        temporary_path = Path(temporary_file.name)
    os.replace(temporary_path, orders_file)


def get_lan_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as connection:
        connection.connect(("192.0.2.1", 80))
        return connection.getsockname()[0]


app = create_app()


if __name__ == "__main__":
    lan_ip = get_lan_ip()
    print(f"Wireless LAN IP: {lan_ip}")
    print("Open on this computer: http://127.0.0.1:5000")
    print(f"Open on devices on the same network: http://{lan_ip}:5000")
    app.run(host="0.0.0.0", port=5000, debug=False)
