import sqlite3
from datetime import datetime
from config import DB_PATH


class Database:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS products (
                    id               INTEGER PRIMARY KEY AUTOINCREMENT,
                    brand            TEXT NOT NULL,
                    product_id       TEXT NOT NULL,
                    title            TEXT NOT NULL,
                    product_url      TEXT NOT NULL,
                    image_url        TEXT NOT NULL,
                    affiliate_url    TEXT,
                    generated_image  TEXT,
                    pinterest_pin_id TEXT,
                    status           TEXT DEFAULT 'scraped',
                    scraped_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    posted_at        TIMESTAMP,
                    UNIQUE(brand, product_id)
                )
            """)

    def product_exists(self, brand: str, product_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM products WHERE brand = ? AND product_id = ?",
                (brand, str(product_id)),
            ).fetchone()
            return row is not None

    def insert_product(self, brand: str, product_id: str, title: str,
                       product_url: str, image_url: str) -> int:
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO products (brand, product_id, title, product_url, image_url)
                VALUES (?, ?, ?, ?, ?)
                """,
                (brand, str(product_id), title, product_url, image_url),
            )
            return cursor.lastrowid

    def update_status(self, row_id: int, status: str,
                      image_path: str = None, pin_id: str = None,
                      affiliate_url: str = None):
        fields = ["status = ?"]
        values = [status]

        if image_path is not None:
            fields.append("generated_image = ?")
            values.append(image_path)
        if pin_id is not None:
            fields.append("pinterest_pin_id = ?")
            values.append(pin_id)
            fields.append("posted_at = ?")
            values.append(datetime.utcnow().isoformat())
        if affiliate_url is not None:
            fields.append("affiliate_url = ?")
            values.append(affiliate_url)

        values.append(row_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE products SET {', '.join(fields)} WHERE id = ?",
                values,
            )

    def get_product_by_id(self, row_id: int) -> dict:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM products WHERE id = ?", (row_id,)
            ).fetchone()
            return dict(row) if row else None
