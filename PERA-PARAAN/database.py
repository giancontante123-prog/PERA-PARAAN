import json
import sqlite3
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATABASE = BASE_DIR / "instance" / "pera_paraan.sqlite3"
DEFAULT_PRODUCTS_JSON = BASE_DIR / "products.json"


def connect_db(database_path=DEFAULT_DATABASE):
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _read_seed_products(products_json_path):
    with Path(products_json_path).open(encoding="utf-8") as seed_file:
        products = json.load(seed_file)
    if not isinstance(products, list):
        raise ValueError("products.json must contain a list of products.")
    required_fields = {
        "id", "name", "category", "price", "original_price", "discount",
        "stock", "available", "image_path", "bestseller",
    }
    for product in products:
        if not isinstance(product, dict) or not required_fields.issubset(product):
            raise ValueError("Every product in products.json must include all product fields.")
    return products


def init_db(database_path=DEFAULT_DATABASE, products_json_path=DEFAULT_PRODUCTS_JSON):
    seed_products = _read_seed_products(products_json_path)
    connection = connect_db(database_path)
    try:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price REAL NOT NULL CHECK (price >= 0),
                original_price REAL NOT NULL CHECK (original_price >= 0),
                discount REAL NOT NULL DEFAULT 0 CHECK (discount >= 0),
                stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),
                available INTEGER NOT NULL DEFAULT 1 CHECK (available IN (0, 1)),
                image_path TEXT NOT NULL,
                bestseller INTEGER NOT NULL DEFAULT 0 CHECK (bestseller IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_name TEXT NOT NULL,
                contact TEXT NOT NULL,
                fulfillment TEXT NOT NULL,
                pickup_campus TEXT NOT NULL DEFAULT '',
                pickup_date TEXT NOT NULL DEFAULT '',
                pickup_time TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                total REAL NOT NULL CHECK (total >= 0),
                status TEXT NOT NULL DEFAULT 'Pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                terms_accepted INTEGER NOT NULL DEFAULT 0 CHECK (terms_accepted IN (0, 1))
            );
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
                product_id TEXT NOT NULL REFERENCES products(id),
                product_name TEXT NOT NULL,
                unit_price REAL NOT NULL CHECK (unit_price >= 0),
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                line_total REAL NOT NULL CHECK (line_total >= 0)
            );
            CREATE INDEX IF NOT EXISTS idx_orders_created_at ON orders(created_at);
            CREATE INDEX IF NOT EXISTS idx_order_items_order_id ON order_items(order_id);
            """
        )

        order_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(orders)")
        }
        if "terms_accepted" not in order_columns:
            connection.execute(
                "ALTER TABLE orders ADD COLUMN terms_accepted INTEGER NOT NULL DEFAULT 0"
            )

        for product in seed_products:
            connection.execute(
                """
                INSERT OR IGNORE INTO products
                    (id, name, category, price, original_price, discount, stock,
                     available, image_path, bestseller)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    product["id"],
                    product["name"],
                    product["category"],
                    product["price"],
                    product["original_price"],
                    product["discount"],
                    product["stock"],
                    int(product["available"]),
                    product["image_path"],
                    int(product["bestseller"]),
                ),
            )
        connection.commit()
    finally:
        connection.close()
