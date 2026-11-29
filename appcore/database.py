# bestand: appcore/database.py
from __future__ import annotations

import csv
import re
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from app_config import DEFAULT_PIN_FEE_PCT
from appcore.models import CartItem, Product


def _now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _tip_sql(alias: str = "si") -> str:
    from app_config import TIP_PRODUCT_NAME

    name = TIP_PRODUCT_NAME.lower().replace("'", "''")
    return f"LOWER(TRIM({alias}.product_name)) = '{name}'"


class Database:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()
        self._migrate_tables()

    def _create_tables(self) -> None:
        with self.conn:
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    handle TEXT DEFAULT '',
                    sku TEXT DEFAULT '',
                    name TEXT NOT NULL,
                    category TEXT DEFAULT '',
                    description TEXT DEFAULT '',
                    price REAL NOT NULL CHECK(price >= 0),
                    cost REAL NOT NULL DEFAULT 0 CHECK(cost >= 0),
                    barcode TEXT DEFAULT '',
                    stock INTEGER NOT NULL DEFAULT 0 CHECK(stock >= 0),
                    track_stock INTEGER NOT NULL DEFAULT 0 CHECK(track_stock IN (0, 1)),
                    tax_enabled INTEGER NOT NULL DEFAULT 1 CHECK(tax_enabled IN (0, 1)),
                    image_path TEXT DEFAULT '',
                    available_for_sale INTEGER NOT NULL DEFAULT 1 CHECK(available_for_sale IN (0, 1))
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sales (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    receipt_number TEXT DEFAULT '',
                    total REAL NOT NULL CHECK(total >= 0),
                    profit REAL NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    payment_method TEXT NOT NULL DEFAULT 'Pin',
                    received_amount REAL NOT NULL DEFAULT 0,
                    change_amount REAL NOT NULL DEFAULT 0
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sale_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sale_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    product_name TEXT NOT NULL,
                    unit_price REAL NOT NULL CHECK(unit_price >= 0),
                    unit_cost REAL NOT NULL DEFAULT 0 CHECK(unit_cost >= 0),
                    unit_tax_enabled INTEGER NOT NULL DEFAULT 0 CHECK(unit_tax_enabled IN (0, 1)),
                    unit_vat_rate REAL NOT NULL DEFAULT 0 CHECK(unit_vat_rate >= 0),
                    quantity INTEGER NOT NULL CHECK(quantity > 0),
                    line_total REAL NOT NULL CHECK(line_total >= 0),
                    line_profit REAL NOT NULL DEFAULT 0
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS receipt_counters (
                    period TEXT PRIMARY KEY,
                    last_number INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS stock_movements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    movement_type TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    unit_cost REAL NOT NULL DEFAULT 0 CHECK(unit_cost >= 0),
                    note TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (product_id) REFERENCES products(id)
                )
                """
            )

    def _migrate_tables(self) -> None:
        product_columns = {
            row["name"] for row in self.conn.execute("PRAGMA table_info(products)").fetchall()
        }
        sales_columns = {
            row["name"] for row in self.conn.execute("PRAGMA table_info(sales)").fetchall()
        }
        sale_item_columns = {
            row["name"] for row in self.conn.execute("PRAGMA table_info(sale_items)").fetchall()
        }
        stock_movement_columns = {
            row["name"] for row in self.conn.execute("PRAGMA table_info(stock_movements)").fetchall()
        }
        existing_tables = {
            row["name"]
            for row in self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }

        now_text = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with self.conn:
            if "image_path" not in product_columns:
                self.conn.execute("ALTER TABLE products ADD COLUMN image_path TEXT DEFAULT ''")
            if "available_for_sale" not in product_columns:
                self.conn.execute(
                    "ALTER TABLE products ADD COLUMN available_for_sale INTEGER NOT NULL DEFAULT 1"
                )

            if "payment_method" not in sales_columns:
                self.conn.execute(
                    "ALTER TABLE sales ADD COLUMN payment_method TEXT NOT NULL DEFAULT 'Pin'"
                )
            if "profit" not in sales_columns:
                self.conn.execute("ALTER TABLE sales ADD COLUMN profit REAL NOT NULL DEFAULT 0")
            if "received_amount" not in sales_columns:
                self.conn.execute(
                    "ALTER TABLE sales ADD COLUMN received_amount REAL NOT NULL DEFAULT 0"
                )
            if "change_amount" not in sales_columns:
                self.conn.execute(
                    "ALTER TABLE sales ADD COLUMN change_amount REAL NOT NULL DEFAULT 0"
                )
            if "receipt_number" not in sales_columns:
                self.conn.execute("ALTER TABLE sales ADD COLUMN receipt_number TEXT DEFAULT ''")

            if "unit_cost" not in sale_item_columns:
                self.conn.execute(
                    "ALTER TABLE sale_items ADD COLUMN unit_cost REAL NOT NULL DEFAULT 0"
                )
            if "unit_tax_enabled" not in sale_item_columns:
                self.conn.execute(
                    "ALTER TABLE sale_items ADD COLUMN unit_tax_enabled INTEGER NOT NULL DEFAULT 0"
                )
            if "unit_vat_rate" not in sale_item_columns:
                self.conn.execute(
                    "ALTER TABLE sale_items ADD COLUMN unit_vat_rate REAL NOT NULL DEFAULT 0"
                )
            if "line_profit" not in sale_item_columns:
                self.conn.execute(
                    "ALTER TABLE sale_items ADD COLUMN line_profit REAL NOT NULL DEFAULT 0"
                )

            if "stock_movements" not in existing_tables:
                self.conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS stock_movements (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        product_id INTEGER NOT NULL,
                        movement_type TEXT NOT NULL,
                        quantity INTEGER NOT NULL,
                        unit_cost REAL NOT NULL DEFAULT 0 CHECK(unit_cost >= 0),
                        note TEXT DEFAULT '',
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (product_id) REFERENCES products(id)
                    )
                    """
                )
                stock_movement_columns = {
                    row["name"]
                    for row in self.conn.execute("PRAGMA table_info(stock_movements)").fetchall()
                }

            if "uuid" not in sales_columns:
                self.conn.execute("ALTER TABLE sales ADD COLUMN uuid TEXT DEFAULT ''")
            if "device_id" not in sales_columns:
                self.conn.execute("ALTER TABLE sales ADD COLUMN device_id TEXT DEFAULT ''")
            if "updated_at" not in sales_columns:
                self.conn.execute("ALTER TABLE sales ADD COLUMN updated_at TEXT DEFAULT ''")
            if "sync_status" not in sales_columns:
                self.conn.execute("ALTER TABLE sales ADD COLUMN sync_status TEXT DEFAULT 'pending'")
            if "synced_at" not in sales_columns:
                self.conn.execute("ALTER TABLE sales ADD COLUMN synced_at TEXT DEFAULT ''")

            if "uuid" not in sale_item_columns:
                self.conn.execute("ALTER TABLE sale_items ADD COLUMN uuid TEXT DEFAULT ''")
            if "sale_uuid" not in sale_item_columns:
                self.conn.execute("ALTER TABLE sale_items ADD COLUMN sale_uuid TEXT DEFAULT ''")
            if "updated_at" not in sale_item_columns:
                self.conn.execute("ALTER TABLE sale_items ADD COLUMN updated_at TEXT DEFAULT ''")

            if "uuid" not in product_columns:
                self.conn.execute("ALTER TABLE products ADD COLUMN uuid TEXT DEFAULT ''")
            if "updated_at" not in product_columns:
                self.conn.execute("ALTER TABLE products ADD COLUMN updated_at TEXT DEFAULT ''")
            if "sync_status" not in product_columns:
                self.conn.execute("ALTER TABLE products ADD COLUMN sync_status TEXT DEFAULT 'synced'")
            if "last_synced_at" not in product_columns:
                self.conn.execute("ALTER TABLE products ADD COLUMN last_synced_at TEXT DEFAULT ''")
            if "deleted" not in product_columns:
                self.conn.execute("ALTER TABLE products ADD COLUMN deleted INTEGER NOT NULL DEFAULT 0")

            if "uuid" not in stock_movement_columns:
                self.conn.execute("ALTER TABLE stock_movements ADD COLUMN uuid TEXT DEFAULT ''")
            if "updated_at" not in stock_movement_columns:
                self.conn.execute("ALTER TABLE stock_movements ADD COLUMN updated_at TEXT DEFAULT ''")
            if "sync_status" not in stock_movement_columns:
                self.conn.execute(
                    "ALTER TABLE stock_movements ADD COLUMN sync_status TEXT DEFAULT 'pending'"
                )
            if "synced_at" not in stock_movement_columns:
                self.conn.execute("ALTER TABLE stock_movements ADD COLUMN synced_at TEXT DEFAULT ''")
            if "source" not in stock_movement_columns:
                self.conn.execute("ALTER TABLE stock_movements ADD COLUMN source TEXT DEFAULT 'tablet'")

            if "app_settings" not in existing_tables:
                self.conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS app_settings (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    )
                    """
                )

            if "sync_runs" not in existing_tables:
                self.conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS sync_runs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        direction TEXT NOT NULL,
                        status TEXT NOT NULL,
                        started_at TEXT NOT NULL,
                        finished_at TEXT DEFAULT '',
                        file_name TEXT DEFAULT '',
                        message TEXT DEFAULT '',
                        records_count INTEGER NOT NULL DEFAULT 0
                    )
                    """
                )

            if "imported_files" not in existing_tables:
                self.conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS imported_files (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        file_name TEXT NOT NULL,
                        file_hash TEXT DEFAULT '',
                        imported_at TEXT NOT NULL,
                        import_type TEXT NOT NULL
                    )
                    """
                )

            # v0.5.0: pinkosten, statiegeld en product-uuid in verkoopregels.
            pin_fee_added = "pin_fee" not in sales_columns
            if pin_fee_added:
                self.conn.execute("ALTER TABLE sales ADD COLUMN pin_fee REAL NOT NULL DEFAULT 0")
            if "product_uuid" not in sale_item_columns:
                self.conn.execute("ALTER TABLE sale_items ADD COLUMN product_uuid TEXT DEFAULT ''")
            if "deposit" not in product_columns:
                self.conn.execute("ALTER TABLE products ADD COLUMN deposit REAL NOT NULL DEFAULT 0")
            if "deposit_per_unit" not in stock_movement_columns:
                self.conn.execute(
                    "ALTER TABLE stock_movements ADD COLUMN deposit_per_unit REAL NOT NULL DEFAULT 0"
                )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS deposit_returns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    amount REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    note TEXT DEFAULT ''
                )
                """
            )

            device_row = self.conn.execute(
                "SELECT value FROM app_settings WHERE key = 'device_id'"
            ).fetchone()
            if device_row is None:
                default_device_id = f"tablet-{datetime.now().strftime('%Y%m%d%H%M%S')}"
                self.conn.execute(
                    "INSERT INTO app_settings (key, value) VALUES (?, ?)",
                    ("device_id", default_device_id),
                )

            device_row = self.conn.execute(
                "SELECT value FROM app_settings WHERE key = 'device_id'"
            ).fetchone()
            device_id = str(device_row["value"]) if device_row else "tablet-onbekend"

            self.conn.execute(
                """
                UPDATE sales
                SET updated_at = COALESCE(NULLIF(updated_at, ''), created_at, ?)
                WHERE COALESCE(updated_at, '') = ''
                """,
                (now_text,),
            )
            self.conn.execute(
                """
                UPDATE sales
                SET sync_status = 'pending'
                WHERE COALESCE(sync_status, '') = ''
                """
            )
            self.conn.execute(
                """
                UPDATE sales
                SET device_id = ?
                WHERE COALESCE(device_id, '') = ''
                """,
                (device_id,),
            )
            self.conn.execute(
                """
                UPDATE sales
                SET uuid = device_id || '-sale-' || id
                WHERE COALESCE(uuid, '') = ''
                """
            )
            self.conn.execute(
                """
                UPDATE sale_items
                SET updated_at = ?
                WHERE COALESCE(updated_at, '') = ''
                """,
                (now_text,),
            )
            self.conn.execute(
                """
                UPDATE sale_items
                SET sale_uuid = (
                    SELECT s.uuid
                    FROM sales s
                    WHERE s.id = sale_items.sale_id
                )
                WHERE COALESCE(sale_uuid, '') = ''
                """
            )
            self.conn.execute(
                """
                UPDATE sale_items
                SET uuid = (
                    SELECT s.device_id || '-sale-item-' || sale_items.id
                    FROM sales s
                    WHERE s.id = sale_items.sale_id
                )
                WHERE COALESCE(uuid, '') = ''
                """
            )

            self.conn.execute(
                """
                UPDATE products
                SET updated_at = ?
                WHERE COALESCE(updated_at, '') = ''
                """,
                (now_text,),
            )
            self.conn.execute(
                """
                UPDATE products
                SET sync_status = 'synced'
                WHERE COALESCE(sync_status, '') = ''
                """
            )
            self.conn.execute(
                """
                UPDATE products
                SET last_synced_at = updated_at
                WHERE COALESCE(last_synced_at, '') = ''
                """
            )
            self.conn.execute(
                """
                UPDATE products
                SET uuid = 'product-' || id
                WHERE COALESCE(uuid, '') = ''
                """
            )

            self.conn.execute(
                """
                UPDATE stock_movements
                SET updated_at = COALESCE(NULLIF(updated_at, ''), created_at, ?)
                WHERE COALESCE(updated_at, '') = ''
                """,
                (now_text,),
            )
            self.conn.execute(
                """
                UPDATE stock_movements
                SET sync_status = 'pending'
                WHERE COALESCE(sync_status, '') = ''
                """
            )
            self.conn.execute(
                """
                UPDATE stock_movements
                SET source = 'tablet'
                WHERE COALESCE(source, '') = ''
                """
            )
            self.conn.execute(
                """
                UPDATE stock_movements
                SET uuid = 'stock-movement-' || id
                WHERE COALESCE(uuid, '') = ''
                """
            )

            if pin_fee_added:
                # Bestaande pinbonnen krijgen met terugwerkende kracht het standaardtarief.
                self.conn.execute(
                    """
                    UPDATE sales
                    SET pin_fee = ROUND(total * ? / 100.0, 4)
                    WHERE payment_method = 'Pin'
                    """,
                    (self.get_pin_fee_pct(),),
                )

        self._drop_profit_checks()

    def _drop_profit_checks(self) -> None:
        """Verwijder CHECK(profit >= 0) uit oudere tabellen.

        Een verkoop onder de kostprijs (bijv. na een duurdere inkoop) moet gewoon
        kunnen; met deze CHECK liep het afrekenen vast op een IntegrityError.
        SQLite kan een CHECK niet los verwijderen, dus de tabel wordt herbouwd.
        """
        pattern = re.compile(r"\s*CHECK\s*\(\s*(?:line_)?profit\s*>=\s*0\s*\)", re.IGNORECASE)

        for table in ("sales", "sale_items"):
            row = self.conn.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
                (table,),
            ).fetchone()
            if row is None or not pattern.search(str(row["sql"])):
                continue

            new_sql = pattern.sub("", str(row["sql"]))
            new_sql = re.sub(
                rf"^\s*CREATE TABLE\s+{table}\b",
                f"CREATE TABLE {table}__new",
                new_sql,
                count=1,
                flags=re.IGNORECASE,
            )
            columns = [
                str(col["name"])
                for col in self.conn.execute(f"PRAGMA table_info({table})").fetchall()
            ]
            column_list = ", ".join(columns)

            with self.conn:
                self.conn.execute(new_sql)
                self.conn.execute(
                    f"INSERT INTO {table}__new ({column_list}) SELECT {column_list} FROM {table}"
                )
                self.conn.execute(f"DROP TABLE {table}")
                self.conn.execute(f"ALTER TABLE {table}__new RENAME TO {table}")

    # ------------------------------------------------------------------
    # Instellingen en apparaat
    # ------------------------------------------------------------------

    def get_pin_fee_pct(self) -> float:
        row = self.conn.execute(
            "SELECT value FROM app_settings WHERE key = 'pin_fee_pct'"
        ).fetchone()
        if row is None:
            return DEFAULT_PIN_FEE_PCT
        try:
            return float(str(row["value"]).replace(",", "."))
        except ValueError:
            return DEFAULT_PIN_FEE_PCT

    def set_pin_fee_pct(self, pct: float) -> None:
        if pct < 0 or pct > 20:
            raise ValueError("Pinkosten moeten tussen 0 en 20% liggen.")
        self.set_setting("pin_fee_pct", f"{pct:g}")

    def calculate_pin_fee(self, total: float, payment_method: str) -> float:
        if payment_method != "Pin":
            return 0.0
        return round(float(total) * self.get_pin_fee_pct() / 100.0, 4)

    # ------------------------------------------------------------------
    # Admin-PIN (staat als hash in de database, niet in de code)
    # ------------------------------------------------------------------

    _PIN_ITERATIONS = 120_000

    @staticmethod
    def validate_new_pin(pin: str) -> str:
        clean = (pin or "").strip()
        if not clean.isdigit() or not 4 <= len(clean) <= 8:
            raise ValueError("De PIN moet uit 4 tot 8 cijfers bestaan.")
        return clean

    @classmethod
    def hash_pin(cls, pin: str, salt: bytes | None = None) -> str:
        import hashlib
        import os

        salt = salt or os.urandom(16)
        digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, cls._PIN_ITERATIONS)
        # De lengte staat erbij zodat het invoerveld automatisch kan bevestigen.
        return f"pbkdf2_sha256${cls._PIN_ITERATIONS}${len(pin)}${salt.hex()}${digest.hex()}"

    def has_admin_pin(self) -> bool:
        return bool(self.get_setting("admin_pin_hash", "").strip())

    def get_admin_pin_hash(self) -> str:
        return self.get_setting("admin_pin_hash", "").strip()

    def get_admin_pin_length(self) -> int:
        parts = self.get_admin_pin_hash().split("$")
        try:
            return int(parts[2]) if len(parts) == 5 else 0
        except ValueError:
            return 0

    def set_admin_pin(self, pin: str) -> None:
        clean = self.validate_new_pin(pin)
        self.set_setting("admin_pin_hash", self.hash_pin(clean))

    def clear_admin_pin(self) -> None:
        """PIN vergeten: wis de PIN; bij de volgende keer Admin wordt een nieuwe gevraagd."""
        with self.conn:
            self.conn.execute("DELETE FROM app_settings WHERE key = 'admin_pin_hash'")

    def set_admin_pin_hash(self, pin_hash: str) -> None:
        """Gebruikt door de catalogus-sync: Windows bepaalt de PIN van de tablet."""
        parts = (pin_hash or "").split("$")
        if len(parts) != 5 or parts[0] != "pbkdf2_sha256":
            return
        self.set_setting("admin_pin_hash", pin_hash.strip())

    def verify_admin_pin(self, pin: str) -> bool:
        import hashlib
        import hmac

        parts = self.get_admin_pin_hash().split("$")
        if len(parts) != 5 or parts[0] != "pbkdf2_sha256":
            return False
        try:
            iterations = int(parts[1])
            salt = bytes.fromhex(parts[3])
            expected = bytes.fromhex(parts[4])
        except ValueError:
            return False
        digest = hashlib.pbkdf2_hmac("sha256", (pin or "").strip().encode("utf-8"), salt, iterations)
        return hmac.compare_digest(digest, expected)

    def get_device_id(self) -> str:
        return self.get_setting("device_id", "onbekend").strip() or "onbekend"

    def ensure_windows_device_id(self) -> None:
        """Geef de Windows-database een eigen device-id.

        In 2026 had Windows dezelfde id als de tablet (de database was ooit
        gekopieerd). Verkopen die op de pc werden aangeslagen konden daardoor
        hetzelfde nummer krijgen als een tabletverkoop.
        """
        device_id = self.get_device_id()
        if not device_id.startswith("windows-"):
            self.set_setting("device_id", f"windows-{datetime.now().strftime('%Y%m%d%H%M%S')}")

    def backup_to(self, target_file: Path) -> None:
        target_file = Path(target_file)
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target = sqlite3.connect(target_file)
        try:
            self.conn.backup(target)
        finally:
            target.close()

    def _next_receipt_number(self) -> str:
        period = datetime.now().strftime("%y%m")
        with self.conn:
            row = self.conn.execute(
                "SELECT last_number FROM receipt_counters WHERE period = ?",
                (period,),
            ).fetchone()

            if row is None:
                next_number = 1
                self.conn.execute(
                    "INSERT INTO receipt_counters (period, last_number) VALUES (?, ?)",
                    (period, next_number),
                )
            else:
                next_number = int(row["last_number"]) + 1
                self.conn.execute(
                    "UPDATE receipt_counters SET last_number = ? WHERE period = ?",
                    (next_number, period),
                )

        return f"{period}-{next_number:04d}"

    def get_products(
        self,
        search: str = "",
        category: str = "Alle",
        only_available_for_sale: bool = False,
    ) -> list[Product]:
        query = """
            SELECT
                id, handle, sku, name, category, description, price, cost,
                barcode, stock, track_stock, tax_enabled, image_path, available_for_sale,
                deposit
            FROM products
            WHERE COALESCE(deleted, 0) = 0
        """
        params: list[str] = []

        if search.strip():
            pattern = f"%{search.strip().lower()}%"
            query += """
                AND (
                    LOWER(name) LIKE ?
                    OR LOWER(category) LIKE ?
                    OR LOWER(sku) LIKE ?
                    OR LOWER(barcode) LIKE ?
                )
            """
            params.extend([pattern, pattern, pattern, pattern])

        if category != "Alle":
            query += " AND category = ?"
            params.append(category)

        if only_available_for_sale:
            query += " AND available_for_sale = 1"

        query += """
            ORDER BY
                CASE WHEN TRIM(COALESCE(category, '')) = '' THEN 1 ELSE 0 END,
                category COLLATE NOCASE,
                name COLLATE NOCASE
        """
        rows = self.conn.execute(query, tuple(params)).fetchall()
        return [self._row_to_product(row) for row in rows]

    def get_products_for_sync_export(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT
                id,
                uuid,
                handle,
                sku,
                name,
                category,
                description,
                price,
                cost,
                barcode,
                stock,
                track_stock,
                tax_enabled,
                image_path,
                available_for_sale,
                updated_at,
                sync_status,
                last_synced_at,
                deleted,
                deposit
            FROM products
            WHERE deleted = 0
            ORDER BY
                CASE WHEN TRIM(COALESCE(category, '')) = '' THEN 1 ELSE 0 END,
                category COLLATE NOCASE,
                name COLLATE NOCASE
            """
        ).fetchall()

        products: list[dict[str, Any]] = []
        for row in rows:
            products.append(
                {
                    "id": int(row["id"]),
                    "uuid": str(row["uuid"] or "").strip(),
                    "handle": str(row["handle"] or "").strip(),
                    "sku": str(row["sku"] or "").strip(),
                    "name": str(row["name"] or "").strip(),
                    "category": str(row["category"] or "").strip(),
                    "description": str(row["description"] or "").strip(),
                    "price": float(row["price"] or 0),
                    "cost": float(row["cost"] or 0),
                    "barcode": str(row["barcode"] or "").strip(),
                    "stock": int(row["stock"] or 0),
                    "track_stock": bool(int(row["track_stock"] or 0)),
                    "tax_enabled": bool(int(row["tax_enabled"] or 0)),
                    "image_path": str(row["image_path"] or "").strip(),
                    "available_for_sale": bool(int(row["available_for_sale"] or 0)),
                    "updated_at": str(row["updated_at"] or "").strip(),
                    "sync_status": str(row["sync_status"] or "").strip(),
                    "last_synced_at": str(row["last_synced_at"] or "").strip(),
                    "deleted": bool(int(row["deleted"] or 0)),
                    "deposit": float(row["deposit"] or 0),
                }
            )

        return products

    
    def get_categories(self, only_available_for_sale: bool = False) -> list[str]:
        query = """
            SELECT DISTINCT category
            FROM products
            WHERE TRIM(COALESCE(category, '')) != ''
              AND COALESCE(deleted, 0) = 0
        """
        if only_available_for_sale:
            query += " AND available_for_sale = 1"
        query += " ORDER BY category COLLATE NOCASE"
        rows = self.conn.execute(query).fetchall()
        return ["Alle", *[str(row["category"]) for row in rows]]

    def get_product_by_id(self, product_id: int) -> Product | None:
        row = self.conn.execute(
            """
            SELECT
                id, handle, sku, name, category, description, price, cost,
                barcode, stock, track_stock, tax_enabled, image_path, available_for_sale,
                deposit
            FROM products
            WHERE id = ?
            """,
            (product_id,),
        ).fetchone()
        return self._row_to_product(row) if row else None

    def count_products(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) AS count FROM products").fetchone()
        return int(row["count"])

    def import_products_from_csv(self, csv_path: Path) -> tuple[int, int]:
        imported = 0
        skipped = 0

        with csv_path.open("r", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            with self.conn:
                for row in reader:
                    handle = (row.get("Handle") or "").strip()
                    sku = (row.get("SKU") or "").strip()
                    name = (row.get("Name") or "").strip()
                    category = (row.get("Category") or "").strip()
                    description = (row.get("Description") or "").strip()
                    barcode = (row.get("Barcode") or "").strip()
                    price_text = (
                        row.get("Price [Balie de speelakker]") or row.get("Price") or "0"
                    ).strip()
                    cost_text = (row.get("Cost") or "0").strip()
                    stock_text = (
                        row.get("In stock [Balie de speelakker]") or row.get("In stock") or "0"
                    ).strip()
                    track_stock_text = (row.get("Track stock") or "").strip().upper()
                    tax_text = (row.get('Tax - "btw" (21%)') or "").strip().upper()

                    if not name:
                        skipped += 1
                        continue

                    try:
                        price = self._parse_float(price_text)
                        cost = self._parse_float(cost_text)
                        stock = int(self._parse_float(stock_text))
                    except ValueError:
                        skipped += 1
                        continue

                    exists = self.conn.execute(
                        "SELECT id FROM products WHERE name = ? AND COALESCE(sku, '') = ?",
                        (name, sku),
                    ).fetchone()
                    if exists:
                        skipped += 1
                        continue

                    self.conn.execute(
                        """
                        INSERT INTO products (
                            handle, sku, name, category, description, price,
                            cost, barcode, stock, track_stock, tax_enabled, image_path, available_for_sale
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            handle,
                            sku,
                            name,
                            category,
                            description,
                            price,
                            cost,
                            barcode,
                            stock,
                            int(track_stock_text == "Y"),
                            int(tax_text == "Y"),
                            "",
                            1,
                        ),
                    )
                    imported += 1

        return imported, skipped

    def has_sale_with_uuid(self, sale_uuid: str) -> bool:
        clean_uuid = sale_uuid.strip()
        if not clean_uuid:
            return False

        row = self.conn.execute(
            """
            SELECT id
            FROM sales
            WHERE uuid = ?
            """,
            (clean_uuid,),
        ).fetchone()
        return row is not None

    def get_payment_summary_range(
        self,
        date_from: str,
        date_to: str,
    ) -> dict[str, dict[str, float]]:
        rows = self.conn.execute(
            """
            SELECT
                payment_method,
                COUNT(*) AS transaction_count,
                COALESCE(SUM(total), 0) AS total_amount
            FROM sales
            WHERE date(created_at) BETWEEN ? AND ?
            GROUP BY payment_method
            """,
            (
                date_from,
                date_to,
            ),
        ).fetchall()

        summary = {
            "Pin": {
                "count": 0,
                "amount": 0.0,
            },
            "Contant": {
                "count": 0,
                "amount": 0.0,
            },
        }

        for row in rows:
            method = str(row["payment_method"])

            if method in summary:
                summary[method]["count"] = int(row["transaction_count"])
                summary[method]["amount"] = float(row["total_amount"])

        return summary

    def get_stock_movements(
        self,
        limit: int = 25,
        search_text: str = "",
        date_from: str = "",
        date_to: str = "",
        product_id: int | None = None,
    ) -> list[sqlite3.Row]:
        query = """
            SELECT
                sm.id,
                sm.product_id,
                p.name AS product_name,
                sm.quantity,
                sm.unit_cost,
                sm.deposit_per_unit,
                sm.note,
                sm.created_at
            FROM stock_movements sm
            JOIN products p ON p.id = sm.product_id
            WHERE sm.movement_type = 'inkoop'
        """
        params: list[object] = []

        if product_id is not None:
            query += " AND sm.product_id = ?"
            params.append(product_id)

        if search_text.strip():
            pattern = f"%{search_text.strip().lower()}%"
            query += """
                AND (
                    LOWER(p.name) LIKE ?
                    OR LOWER(COALESCE(sm.note, '')) LIKE ?
                )
            """
            params.extend([pattern, pattern])

        if date_from.strip():
            query += " AND sm.created_at >= ?"
            params.append(date_from.strip())

        if date_to.strip():
            query += " AND sm.created_at <= ?"
            params.append(date_to.strip())

        query += """
            ORDER BY sm.created_at DESC, sm.id DESC
            LIMIT ?
        """
        params.append(limit)

        return self.conn.execute(query, tuple(params)).fetchall()

    def get_sale(self, sale_id: int) -> sqlite3.Row | None:
        return self.conn.execute(
            """
            SELECT id, receipt_number, total, profit, created_at, payment_method, received_amount, change_amount
            FROM sales
            WHERE id = ?
            """,
            (sale_id,),
        ).fetchone()

    def get_sale_items(self, sale_id: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            """
            SELECT
                product_name,
                unit_price,
                quantity,
                line_total
            FROM sale_items
            WHERE sale_id = ?
            ORDER BY id
            """,
            (sale_id,),
        ).fetchall()

    def update_product_sale_status(self, product_id: int, available_for_sale: bool) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE products SET available_for_sale = ? WHERE id = ?",
                (int(available_for_sale), product_id),
            )

    def update_product_image_path(self, product_id: int, image_path: str) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE products SET image_path = ? WHERE id = ?",
                (image_path.strip(), product_id),
            )

    def _date_range_bounds(self, date_from: str, date_to: str) -> tuple[str, str]:
        start_at = f"{date_from.strip()} 00:00:00"
        end_at = f"{date_to.strip()} 23:59:59"
        return start_at, end_at
    
    def get_stock_report(self) -> list[dict]:
        rows = self.conn.execute(
            """
            SELECT
                name,
                category,
                stock,
                price,
                cost,
                available_for_sale
            FROM products
            ORDER BY category COLLATE NOCASE, name COLLATE NOCASE
            """
        ).fetchall()

        return [dict(row) for row in rows]
    
    def get_sales_report_per_product_range(
        self,
        date_from: str,
        date_to: str,
    ) -> list[sqlite3.Row]:
        start_at, end_at = self._date_range_bounds(date_from, date_to)

        return self.conn.execute(
            """
            SELECT
                p.name AS product_name,
                COALESCE(SUM(si.quantity), 0) AS quantity_sold,
                COALESCE(SUM(si.line_total), 0) AS revenue,
                COALESCE(SUM(si.line_profit), 0) AS profit
            FROM sale_items si
            JOIN sales s ON s.id = si.sale_id
            LEFT JOIN products p ON p.id = si.product_id
            WHERE s.created_at >= ? AND s.created_at <= ?
            GROUP BY p.id, p.name
            ORDER BY revenue DESC, product_name COLLATE NOCASE
            """,
            (start_at, end_at),
        ).fetchall()

    def get_total_purchase_booked_range(
        self,
        date_from: str,
        date_to: str,
    ) -> float:
        start_at, end_at = self._date_range_bounds(date_from, date_to)

        row = self.conn.execute(
            """
            SELECT
                COALESCE(SUM(quantity * unit_cost), 0) AS total_purchase
            FROM stock_movements
            WHERE movement_type = 'inkoop'
            AND created_at >= ?
            AND created_at <= ?
            """,
            (start_at, end_at),
        ).fetchone()

        return float(row["total_purchase"] or 0)

    def get_margin_report_range(
        self,
        date_from: str,
        date_to: str,
        
    ) -> list[sqlite3.Row]:
        start_at, end_at = self._date_range_bounds(date_from, date_to)

        return self.conn.execute(
            """
            SELECT
                p.name AS product_name,
                COALESCE(SUM(si.quantity), 0) AS quantity_sold,
                COALESCE(SUM(si.line_total), 0) AS revenue,
                COALESCE(SUM(si.unit_cost * si.quantity), 0) AS cost_total,
                COALESCE(SUM(si.line_profit), 0) AS profit
            FROM sale_items si
            JOIN sales s ON s.id = si.sale_id
            LEFT JOIN products p ON p.id = si.product_id
            WHERE s.created_at >= ? AND s.created_at <= ?
            GROUP BY p.id, p.name
            ORDER BY profit DESC, product_name COLLATE NOCASE
            """,
            (start_at, end_at),
        ).fetchall()
    
    def get_setting(self, key: str, default: str = "") -> str:
        row = self.conn.execute(
            "SELECT value FROM app_settings WHERE key = ?",
            (key,),
        ).fetchone()
        if row is None:
            return default
        return str(row["value"] or default)

    def set_setting(self, key: str, value: str) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO app_settings (key, value)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )

    def create_sync_run(
        self,
        direction: str,
        status: str,
        file_name: str = "",
        message: str = "",
        records_count: int = 0,
    ) -> int:
        started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO sync_runs (
                    direction,
                    status,
                    started_at,
                    finished_at,
                    file_name,
                    message,
                    records_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    direction,
                    status,
                    started_at,
                    "",
                    file_name.strip(),
                    message.strip(),
                    int(records_count),
                ),
            )
        return int(cursor.lastrowid)

    def finish_sync_run(
        self,
        sync_run_id: int,
        status: str,
        message: str = "",
        records_count: int | None = None,
    ) -> None:
        finished_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if records_count is None:
            with self.conn:
                self.conn.execute(
                    """
                    UPDATE sync_runs
                    SET status = ?, finished_at = ?, message = ?
                    WHERE id = ?
                    """,
                    (status, finished_at, message.strip(), sync_run_id),
                )
            return

        with self.conn:
            self.conn.execute(
                """
                UPDATE sync_runs
                SET status = ?, finished_at = ?, message = ?, records_count = ?
                WHERE id = ?
                """,
                (
                    status,
                    finished_at,
                    message.strip(),
                    int(records_count),
                    sync_run_id,
                ),
            )
            
    def get_pending_sales_for_sync(self) -> list[dict[str, Any]]:
        sales_rows = self.conn.execute(
            """
            SELECT
                id,
                uuid,
                device_id,
                receipt_number,
                total,
                profit,
                created_at,
                payment_method,
                received_amount,
                change_amount,
                updated_at,
                sync_status,
                synced_at
            FROM sales
            WHERE COALESCE(sync_status, 'pending') != 'synced'
            ORDER BY created_at ASC, id ASC
            """
        ).fetchall()

        pending_sales: list[dict[str, Any]] = []

        for sale_row in sales_rows:
            sale_items_rows = self.conn.execute(
                """
                SELECT
                    id,
                    uuid,
                    sale_id,
                    sale_uuid,
                    product_id,
                    product_uuid,
                    product_name,
                    unit_price,
                    unit_cost,
                    unit_tax_enabled,
                    unit_vat_rate,
                    quantity,
                    line_total,
                    line_profit,
                    updated_at
                FROM sale_items
                WHERE sale_id = ?
                ORDER BY id ASC
                """,
                (int(sale_row["id"]),),
            ).fetchall()

            items: list[dict[str, Any]] = []
            for item_row in sale_items_rows:
                items.append(
                    {
                        "id": int(item_row["id"]),
                        "uuid": str(item_row["uuid"] or ""),
                        "sale_id": int(item_row["sale_id"]),
                        "sale_uuid": str(item_row["sale_uuid"] or ""),
                        "product_id": int(item_row["product_id"]),
                        "product_uuid": str(item_row["product_uuid"] or ""),
                        "product_name": str(item_row["product_name"] or ""),
                        "unit_price": float(item_row["unit_price"]),
                        "unit_cost": float(item_row["unit_cost"]),
                        "unit_tax_enabled": bool(item_row["unit_tax_enabled"]),
                        "unit_vat_rate": float(item_row["unit_vat_rate"]),
                        "quantity": int(item_row["quantity"]),
                        "line_total": float(item_row["line_total"]),
                        "line_profit": float(item_row["line_profit"]),
                        "updated_at": str(item_row["updated_at"] or ""),
                    }
                )

            pending_sales.append(
                {
                    "id": int(sale_row["id"]),
                    "uuid": str(sale_row["uuid"] or ""),
                    "device_id": str(sale_row["device_id"] or ""),
                    "receipt_number": str(sale_row["receipt_number"] or ""),
                    "total": float(sale_row["total"]),
                    "profit": float(sale_row["profit"]),
                    "created_at": str(sale_row["created_at"] or ""),
                    "payment_method": str(sale_row["payment_method"] or ""),
                    "received_amount": float(sale_row["received_amount"]),
                    "change_amount": float(sale_row["change_amount"]),
                    "updated_at": str(sale_row["updated_at"] or ""),
                    "sync_status": str(sale_row["sync_status"] or "pending"),
                    "synced_at": str(sale_row["synced_at"] or ""),
                    "items": items,
                }
            )

        return pending_sales

    def mark_sales_as_synced(self, sale_uuids: list[str]) -> int:
        clean_uuids = sorted({value.strip() for value in sale_uuids if value and value.strip()})
        if not clean_uuids:
            return 0

        synced_at = _now_text()
        changed = 0
        with self.conn:
            for start in range(0, len(clean_uuids), 500):
                chunk = clean_uuids[start : start + 500]
                placeholders = ",".join("?" for _ in chunk)
                cursor = self.conn.execute(
                    f"""
                    UPDATE sales
                    SET sync_status = 'synced', synced_at = ?, updated_at = ?
                    WHERE uuid IN ({placeholders})
                      AND COALESCE(sync_status, 'pending') != 'synced'
                    """,
                    (synced_at, synced_at, *chunk),
                )
                changed += cursor.rowcount
        return changed

    def count_pending_sales_for_sync(self) -> int:
        row = self.conn.execute(
            """
            SELECT COUNT(*) AS count
            FROM sales
            WHERE COALESCE(sync_status, 'pending') != 'synced'
            """
        ).fetchone()
        return int(row["count"])
    
    def has_imported_file(self, file_name: str, file_hash: str) -> bool:
        row = self.conn.execute(
            """
            SELECT id
            FROM imported_files
            WHERE file_name = ? AND file_hash = ?
            """,
            (file_name, file_hash),
        ).fetchone()
        return row is not None

    def get_imported_file_date(self, file_name: str, file_hash: str) -> str:
        row = self.conn.execute(
            """
            SELECT imported_at
            FROM imported_files
            WHERE file_name = ? AND file_hash = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (file_name, file_hash),
        ).fetchone()
        return str(row["imported_at"]) if row else "onbekende datum"

    def register_imported_file(self, file_name: str, file_hash: str, import_type: str) -> None:
        imported_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO imported_files (file_name, file_hash, imported_at, import_type)
                VALUES (?, ?, ?, ?)
                """,
                (file_name, file_hash, imported_at, import_type),
            )

    def upsert_product_from_sync(self, product_data: dict[str, Any]) -> None:
        product_uuid = str(product_data.get("uuid", "")).strip()
        sku = str(product_data.get("sku", "")).strip()
        name = str(product_data.get("name", "")).strip()

        if not name:
            raise ValueError("Product zonder naam kan niet worden geïmporteerd.")

        updated_at = str(product_data.get("updated_at", "")).strip()
        if not updated_at:
            updated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        row = None
        if product_uuid:
            row = self.conn.execute(
                "SELECT id FROM products WHERE uuid = ?",
                (product_uuid,),
            ).fetchone()

        if row is None and sku:
            row = self.conn.execute(
                "SELECT id FROM products WHERE sku = ? AND name = ?",
                (sku, name),
            ).fetchone()

        values = {
            "handle": str(product_data.get("handle", "")).strip(),
            "sku": sku,
            "name": name,
            "category": str(product_data.get("category", "")).strip(),
            "description": str(product_data.get("description", "")).strip(),
            "price": float(product_data.get("price", 0) or 0),
            "cost": float(product_data.get("cost", 0) or 0),
            "barcode": str(product_data.get("barcode", "")).strip(),
            "stock": max(int(product_data.get("stock", 0) or 0), 0),
            "track_stock": int(bool(product_data.get("track_stock", False))),
            "tax_enabled": int(bool(product_data.get("tax_enabled", True))),
            "image_path": str(product_data.get("image_path", "")).strip(),
            "available_for_sale": int(bool(product_data.get("available_for_sale", True))),
            "uuid": product_uuid,
            "updated_at": updated_at,
            "sync_status": "synced",
            "last_synced_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "deleted": int(bool(product_data.get("deleted", False))),
            "deposit": float(product_data.get("deposit", 0) or 0),
        }

        # Nieuw artikel: probeer hetzelfde id te gebruiken als op het andere
        # apparaat, zodat id's op tablet en Windows gelijk blijven lopen.
        preferred_id: int | None = None
        if row is None:
            try:
                candidate_id = int(product_data.get("id", 0) or 0)
            except (TypeError, ValueError):
                candidate_id = 0
            if candidate_id > 0 and self.get_product_by_id(candidate_id) is None:
                preferred_id = candidate_id

        with self.conn:
            if row is None:
                self.conn.execute(
                    """
                    INSERT INTO products (
                        id,
                        handle,
                        sku,
                        name,
                        category,
                        description,
                        price,
                        cost,
                        barcode,
                        stock,
                        track_stock,
                        tax_enabled,
                        image_path,
                        available_for_sale,
                        uuid,
                        updated_at,
                        sync_status,
                        last_synced_at,
                        deleted,
                        deposit
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        preferred_id,
                        values["handle"],
                        values["sku"],
                        values["name"],
                        values["category"],
                        values["description"],
                        values["price"],
                        values["cost"],
                        values["barcode"],
                        values["stock"],
                        values["track_stock"],
                        values["tax_enabled"],
                        values["image_path"],
                        values["available_for_sale"],
                        values["uuid"],
                        values["updated_at"],
                        values["sync_status"],
                        values["last_synced_at"],
                        values["deleted"],
                        values["deposit"],
                    ),
                )
            else:
                self.conn.execute(
                    """
                    UPDATE products
                    SET
                        handle = ?,
                        sku = ?,
                        name = ?,
                        category = ?,
                        description = ?,
                        price = ?,
                        cost = ?,
                        barcode = ?,
                        stock = ?,
                        track_stock = ?,
                        tax_enabled = ?,
                        image_path = ?,
                        available_for_sale = ?,
                        uuid = ?,
                        updated_at = ?,
                        sync_status = ?,
                        last_synced_at = ?,
                        deleted = ?,
                        deposit = ?
                    WHERE id = ?
                    """,
                    (
                        values["handle"],
                        values["sku"],
                        values["name"],
                        values["category"],
                        values["description"],
                        values["price"],
                        values["cost"],
                        values["barcode"],
                        values["stock"],
                        values["track_stock"],
                        values["tax_enabled"],
                        values["image_path"],
                        values["available_for_sale"],
                        values["uuid"],
                        values["updated_at"],
                        values["sync_status"],
                        values["last_synced_at"],
                        values["deleted"],
                        values["deposit"],
                        int(row["id"]),
                    ),
                )
    
    def create_product(
        self,
        *,
        name: str,
        sku: str = "",
        category: str = "",
        description: str = "",
        price: float = 0.0,
        cost: float = 0.0,
        barcode: str = "",
        stock: int = 0,
        track_stock: bool = True,
        tax_enabled: bool = True,
        image_path: str = "",
        available_for_sale: bool = True,
        handle: str = "",
        deposit: float = 0.0,
    ) -> int:
        clean_name = name.strip()
        clean_sku = sku.strip()
        clean_category = category.strip()
        clean_description = description.strip()
        clean_barcode = barcode.strip()
        clean_image_path = image_path.strip()
        clean_handle = handle.strip() or clean_name.lower().replace(" ", "-")

        if not clean_name:
            raise ValueError("Naam is verplicht.")
        if not clean_sku:
            raise ValueError("Artikelnummer / SKU is verplicht.")
        if price < 0:
            raise ValueError("Prijs mag niet negatief zijn.")
        if cost < 0:
            raise ValueError("Kostprijs mag niet negatief zijn.")
        if stock < 0:
            raise ValueError("Voorraad mag niet negatief zijn.")
        if deposit < 0:
            raise ValueError("Statiegeld mag niet negatief zijn.")

        existing_sku = self.conn.execute(
            "SELECT id FROM products WHERE COALESCE(sku, '') = ?",
            (clean_sku,),
        ).fetchone()
        if existing_sku is not None:
            raise ValueError("Artikelnummer / SKU bestaat al.")

        now_text = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO products (
                    handle,
                    sku,
                    name,
                    category,
                    description,
                    price,
                    cost,
                    barcode,
                    stock,
                    track_stock,
                    tax_enabled,
                    image_path,
                    available_for_sale,
                    uuid,
                    updated_at,
                    sync_status,
                    last_synced_at,
                    deleted,
                    deposit
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_handle,
                    clean_sku,
                    clean_name,
                    clean_category,
                    clean_description,
                    float(price),
                    float(cost),
                    clean_barcode,
                    int(stock),
                    int(track_stock),
                    int(tax_enabled),
                    clean_image_path,
                    int(available_for_sale),
                    "",
                    now_text,
                    "pending",
                    "",
                    0,
                    float(deposit),
                ),
            )
            product_id = int(cursor.lastrowid)
            product_uuid = f"product-{uuid.uuid4().hex}"
            self.conn.execute(
                "UPDATE products SET uuid = ? WHERE id = ?",
                (product_uuid, product_id),
            )

        return product_id


    def update_product_basic(
        self,
        product_id: int,
        *,
        name: str,
        sku: str = "",
        category: str = "",
        description: str = "",
        price: float = 0.0,
        cost: float = 0.0,
        barcode: str = "",
        stock: int = 0,
        track_stock: bool = True,
        tax_enabled: bool = True,
        image_path: str = "",
        available_for_sale: bool = True,
        handle: str = "",
        deposit: float = 0.0,
    ) -> None:
        product = self.get_product_by_id(product_id)
        if product is None:
            raise ValueError("Artikel niet gevonden.")

        clean_name = name.strip()
        clean_sku = sku.strip()
        clean_category = category.strip()
        clean_description = description.strip()
        clean_barcode = barcode.strip()
        clean_image_path = image_path.strip()
        clean_handle = handle.strip() or clean_name.lower().replace(" ", "-")

        if not clean_name:
            raise ValueError("Naam is verplicht.")
        if not clean_sku:
            raise ValueError("Artikelnummer / SKU is verplicht.")
        if price < 0:
            raise ValueError("Prijs mag niet negatief zijn.")
        if cost < 0:
            raise ValueError("Kostprijs mag niet negatief zijn.")
        if stock < 0:
            raise ValueError("Voorraad mag niet negatief zijn.")
        if deposit < 0:
            raise ValueError("Statiegeld mag niet negatief zijn.")

        existing_sku = self.conn.execute(
            """
            SELECT id
            FROM products
            WHERE COALESCE(sku, '') = ? AND id != ?
            """,
            (clean_sku, product_id),
        ).fetchone()
        if existing_sku is not None:
            raise ValueError("Artikelnummer / SKU bestaat al.")

        now_text = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with self.conn:
            self.conn.execute(
                """
                UPDATE products
                SET
                    handle = ?,
                    sku = ?,
                    name = ?,
                    category = ?,
                    description = ?,
                    price = ?,
                    cost = ?,
                    barcode = ?,
                    stock = ?,
                    track_stock = ?,
                    tax_enabled = ?,
                    image_path = ?,
                    available_for_sale = ?,
                    deposit = ?,
                    updated_at = ?,
                    sync_status = 'pending'
                WHERE id = ?
                """,
                (
                    clean_handle,
                    clean_sku,
                    clean_name,
                    clean_category,
                    clean_description,
                    float(price),
                    float(cost),
                    clean_barcode,
                    int(stock),
                    int(track_stock),
                    int(tax_enabled),
                    clean_image_path,
                    int(available_for_sale),
                    float(deposit),
                    now_text,
                    product_id,
                ),
            )       
        
    def get_duplicate_skus(self) -> list[sqlite3.Row]:
        return self.conn.execute(
            """
            SELECT
                TRIM(COALESCE(sku, '')) AS sku,
                COUNT(*) AS item_count,
                GROUP_CONCAT(name, ' | ') AS product_names
            FROM products
            WHERE TRIM(COALESCE(sku, '')) != ''
            GROUP BY TRIM(COALESCE(sku, ''))
            HAVING COUNT(*) > 1
            ORDER BY sku COLLATE NOCASE
            """
        ).fetchall()
    
    def get_daily_sales_summary(self, date_value: datetime | None = None) -> dict[str, float | int]:
        target_date = (date_value or datetime.now()).strftime("%Y-%m-%d")

        sales_row = self.conn.execute(
            """
            SELECT
                COUNT(*) AS transactions_count,
                COALESCE(SUM(total), 0) AS total_revenue,
                COALESCE(AVG(total), 0) AS average_receipt,
                COALESCE(SUM(CASE WHEN payment_method = 'Pin' THEN total ELSE 0 END), 0) AS pin_revenue,
                COALESCE(SUM(CASE WHEN payment_method = 'Contant' THEN total ELSE 0 END), 0) AS cash_revenue
            FROM sales
            WHERE substr(created_at, 1, 10) = ?
            """,
            (target_date,),
        ).fetchone()

        items_row = self.conn.execute(
            f"""
            SELECT
                COALESCE(SUM(CASE WHEN {_tip_sql()} THEN 0 ELSE si.quantity END), 0) AS items_sold,
                COALESCE(SUM(CASE WHEN {_tip_sql()} THEN si.line_total ELSE 0 END), 0) AS tip_total
            FROM sale_items si
            JOIN sales s ON s.id = si.sale_id
            WHERE substr(s.created_at, 1, 10) = ?
            """,
            (target_date,),
        ).fetchone()

        return {
            "date": target_date,
            "transactions_count": int(sales_row["transactions_count"]),
            "total_revenue": float(sales_row["total_revenue"]),
            "average_receipt": float(sales_row["average_receipt"]),
            "pin_revenue": float(sales_row["pin_revenue"]),
            "cash_revenue": float(sales_row["cash_revenue"]),
            "items_sold": int(items_row["items_sold"]),
            "tip_total": float(items_row["tip_total"]),
        }
    
    # ------------------------------------------------------------------
    # Verkopen
    # ------------------------------------------------------------------

    def create_sale(
        self,
        cart_items: list[CartItem],
        total: float,
        payment_method: str,
        received_amount: float,
        change_amount: float,
    ) -> int:
        created_at = _now_text()
        profit = sum(item.line_profit for item in cart_items)
        receipt_number = self._next_receipt_number()
        device_id = self.get_device_id()
        # Willekeurige uuid: blijft uniek, ook als een database ooit gekopieerd
        # of opnieuw aangemaakt wordt (de oude 'device-sale-<id>' kon botsen).
        sale_uuid = f"{device_id}-{uuid.uuid4().hex}"
        pin_fee = self.calculate_pin_fee(total, payment_method)

        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO sales (
                    uuid, device_id, receipt_number, total, profit, created_at,
                    payment_method, received_amount, change_amount, pin_fee,
                    updated_at, sync_status, synced_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', '')
                """,
                (
                    sale_uuid,
                    device_id,
                    receipt_number,
                    total,
                    profit,
                    created_at,
                    payment_method,
                    received_amount,
                    change_amount,
                    pin_fee,
                    created_at,
                ),
            )
            sale_id = int(cursor.lastrowid)

            for item in cart_items:
                product_row = self.conn.execute(
                    "SELECT uuid, stock, track_stock FROM products WHERE id = ?",
                    (item.product_id,),
                ).fetchone()
                product_uuid = str(product_row["uuid"] or "") if product_row else ""

                self.conn.execute(
                    """
                    INSERT INTO sale_items (
                        sale_id, product_id, product_uuid, product_name, unit_price,
                        unit_cost, unit_tax_enabled, unit_vat_rate, quantity,
                        line_total, line_profit, uuid, sale_uuid, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sale_id,
                        item.product_id,
                        product_uuid,
                        item.name,
                        item.price,
                        item.cost,
                        int(item.tax_enabled),
                        float(item.vat_rate),
                        item.quantity,
                        item.line_total,
                        item.line_profit,
                        f"{device_id}-{uuid.uuid4().hex}",
                        sale_uuid,
                        created_at,
                    ),
                )

                if product_row and int(product_row["track_stock"]) == 1:
                    self.conn.execute(
                        "UPDATE products SET stock = MAX(stock - ?, 0) WHERE id = ?",
                        (item.quantity, item.product_id),
                    )

        return sale_id

    def _find_product_for_sync_item(self, item: dict[str, Any]) -> sqlite3.Row | None:
        """Zoek het artikel van een verkoopregel van een ander apparaat.

        Eerst op product-uuid (betrouwbaar), daarna op id + naam, en als laatste
        alleen op id. Artikel-id's op de tablet hoeven niet gelijk te zijn aan
        die op Windows.
        """
        product_uuid = str(item.get("product_uuid", "") or "").strip()
        if product_uuid:
            row = self.conn.execute(
                "SELECT id, track_stock FROM products WHERE uuid = ?",
                (product_uuid,),
            ).fetchone()
            if row is not None:
                return row

        product_id = int(item.get("product_id", 0) or 0)
        product_name = str(item.get("product_name", "") or "").strip()
        if product_id and product_name:
            row = self.conn.execute(
                "SELECT id, track_stock FROM products WHERE id = ? AND name = ?",
                (product_id, product_name),
            ).fetchone()
            if row is not None:
                return row

        if product_name:
            row = self.conn.execute(
                "SELECT id, track_stock FROM products WHERE name = ? AND COALESCE(deleted, 0) = 0",
                (product_name,),
            ).fetchone()
            if row is not None:
                return row

        if product_id:
            return self.conn.execute(
                "SELECT id, track_stock FROM products WHERE id = ?",
                (product_id,),
            ).fetchone()
        return None

    @staticmethod
    def _conflict_uuid(sale_uuid: str, created_at: str, total: float) -> str:
        import hashlib

        digest = hashlib.sha1(f"{sale_uuid}|{created_at}|{total:.2f}".encode("utf-8")).hexdigest()
        return f"{sale_uuid}~{digest[:10]}"

    def import_synced_sale(
        self,
        sale_data: dict[str, Any],
        *,
        deduct_stock: bool = True,
    ) -> str:
        """Importeer één verkoop van een ander apparaat, in één transactie.

        Geeft terug:
          - "imported": nieuw opgeslagen (en voorraad afgeboekt)
          - "duplicate": stond er al precies zo in
          - "conflict_imported": de uuid bestond al voor een ándere verkoop
            (ander bedrag of tijdstip). De verkoop is onder een afgeleide uuid
            alsnog opgeslagen in plaats van stil overgeslagen.
        """
        sale_uuid = str(sale_data.get("uuid", "") or "").strip()
        if not sale_uuid:
            raise ValueError("Verkoop mist uuid.")

        created_at = str(sale_data.get("created_at", "") or "").strip() or _now_text()
        total = float(sale_data.get("total", 0) or 0)
        status = "imported"

        existing = self.conn.execute(
            "SELECT total, created_at FROM sales WHERE uuid = ?",
            (sale_uuid,),
        ).fetchone()
        if existing is not None:
            same_sale = (
                abs(float(existing["total"]) - total) < 0.005
                and str(existing["created_at"]) == created_at
            )
            if same_sale:
                return "duplicate"

            sale_uuid = self._conflict_uuid(sale_uuid, created_at, total)
            if self.has_sale_with_uuid(sale_uuid):
                return "duplicate"
            status = "conflict_imported"

        payment_method = str(sale_data.get("payment_method", "Pin") or "Pin").strip() or "Pin"
        updated_at = str(sale_data.get("updated_at", "") or "").strip() or created_at
        device_id = str(sale_data.get("device_id", "") or "").strip()
        items = sale_data.get("items", [])
        if not isinstance(items, list):
            raise ValueError("Verkoopbestand bevat een ongeldige itemlijst.")

        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO sales (
                    uuid, device_id, receipt_number, total, profit, created_at,
                    payment_method, received_amount, change_amount, pin_fee,
                    updated_at, sync_status, synced_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'synced', ?)
                """,
                (
                    sale_uuid,
                    device_id,
                    str(sale_data.get("receipt_number", "") or "").strip(),
                    total,
                    float(sale_data.get("profit", 0) or 0),
                    created_at,
                    payment_method,
                    float(sale_data.get("received_amount", 0) or 0),
                    float(sale_data.get("change_amount", 0) or 0),
                    self.calculate_pin_fee(total, payment_method),
                    updated_at,
                    _now_text(),
                ),
            )
            sale_id = int(cursor.lastrowid)

            for index, item in enumerate(items, start=1):
                if not isinstance(item, dict):
                    continue

                quantity = int(item.get("quantity", 0) or 0)
                if quantity <= 0:
                    continue

                product_row = self._find_product_for_sync_item(item)
                local_product_id = (
                    int(product_row["id"]) if product_row else int(item.get("product_id", 0) or 0)
                )
                item_uuid = str(item.get("uuid", "") or "").strip()
                if not item_uuid or status == "conflict_imported":
                    item_uuid = f"{sale_uuid}-item-{index}"

                self.conn.execute(
                    """
                    INSERT INTO sale_items (
                        sale_id, product_id, product_uuid, product_name, unit_price,
                        unit_cost, unit_tax_enabled, unit_vat_rate, quantity,
                        line_total, line_profit, uuid, sale_uuid, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sale_id,
                        local_product_id,
                        str(item.get("product_uuid", "") or "").strip(),
                        str(item.get("product_name", "") or "").strip(),
                        float(item.get("unit_price", 0) or 0),
                        float(item.get("unit_cost", 0) or 0),
                        int(bool(item.get("unit_tax_enabled", False))),
                        float(item.get("unit_vat_rate", 0) or 0),
                        quantity,
                        float(item.get("line_total", 0) or 0),
                        float(item.get("line_profit", 0) or 0),
                        item_uuid,
                        sale_uuid,
                        str(item.get("updated_at", "") or "").strip() or updated_at,
                    ),
                )

                if deduct_stock and product_row is not None and int(product_row["track_stock"]) == 1:
                    self.conn.execute(
                        "UPDATE products SET stock = MAX(stock - ?, 0) WHERE id = ?",
                        (quantity, local_product_id),
                    )
                    self._insert_stock_movement(
                        product_id=local_product_id,
                        movement_type="verkoop",
                        quantity=-quantity,
                        note=f"Bon {sale_data.get('receipt_number', '')}".strip(),
                        created_at=created_at,
                        source=device_id or "sync",
                    )

        return status

    def get_all_sale_uuids(self) -> list[str]:
        rows = self.conn.execute(
            "SELECT uuid FROM sales WHERE COALESCE(uuid, '') != ''"
        ).fetchall()
        uuids: list[str] = []
        for row in rows:
            value = str(row["uuid"])
            uuids.append(value)
            # Een conflict-uuid ('origineel~hash') bevestigt ook de originele verkoop
            # van de tablet.
            if "~" in value:
                uuids.append(value.split("~", 1)[0])
        return uuids

    def subtract_pending_sales_from_stock(self) -> None:
        """Tablet: verkopen die Windows nog niet kent, opnieuw van de voorraad halen.

        Na een catalogusimport staat de voorraad gelijk aan die van Windows. Verkopen
        die na de laatste export op de tablet zijn gedaan, zitten daar nog niet in.
        """
        rows = self.conn.execute(
            """
            SELECT si.product_id, SUM(si.quantity) AS qty
            FROM sale_items si
            JOIN sales s ON s.id = si.sale_id
            WHERE COALESCE(s.sync_status, 'pending') != 'synced'
            GROUP BY si.product_id
            """
        ).fetchall()
        with self.conn:
            for row in rows:
                self.conn.execute(
                    """
                    UPDATE products
                    SET stock = MAX(stock - ?, 0)
                    WHERE id = ? AND track_stock = 1
                    """,
                    (int(row["qty"]), int(row["product_id"])),
                )

    # ------------------------------------------------------------------
    # Voorraad, inkoop en statiegeld
    # ------------------------------------------------------------------

    def _insert_stock_movement(
        self,
        *,
        product_id: int,
        movement_type: str,
        quantity: int,
        unit_cost: float = 0.0,
        deposit_per_unit: float = 0.0,
        note: str = "",
        created_at: str = "",
        source: str = "",
    ) -> None:
        now_text = _now_text()
        self.conn.execute(
            """
            INSERT INTO stock_movements (
                product_id, movement_type, quantity, unit_cost, deposit_per_unit,
                note, created_at, uuid, updated_at, sync_status, source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'synced', ?)
            """,
            (
                product_id,
                movement_type,
                int(quantity),
                float(unit_cost),
                float(deposit_per_unit),
                note.strip(),
                created_at or now_text,
                f"movement-{uuid.uuid4().hex}",
                now_text,
                source or self.get_device_id(),
            ),
        )

    def register_purchase(
        self,
        product_id: int,
        quantity: int,
        unit_cost: float,
        note: str,
        created_at: str,
        deposit_per_unit: float = 0.0,
    ) -> None:
        if quantity <= 0:
            raise ValueError("Aantal moet groter zijn dan 0.")
        if unit_cost < 0:
            raise ValueError("Kostprijs mag niet negatief zijn.")
        if deposit_per_unit < 0:
            raise ValueError("Statiegeld mag niet negatief zijn.")

        product = self.get_product_by_id(product_id)
        if product is None:
            raise ValueError("Artikel niet gevonden.")

        with self.conn:
            self.conn.execute(
                """
                UPDATE products
                SET stock = stock + ?, cost = ?, deposit = ?, updated_at = ?, sync_status = 'pending'
                WHERE id = ?
                """,
                (int(quantity), float(unit_cost), float(deposit_per_unit), _now_text(), product_id),
            )
            self._insert_stock_movement(
                product_id=product_id,
                movement_type="inkoop",
                quantity=int(quantity),
                unit_cost=float(unit_cost),
                deposit_per_unit=float(deposit_per_unit),
                note=note,
                created_at=created_at,
            )

    def adjust_stock(self, product_id: int, delta: int, note: str = "") -> None:
        product = self.get_product_by_id(product_id)
        if product is None:
            raise ValueError("Artikel niet gevonden.")

        new_stock = max(product.stock + delta, 0)
        with self.conn:
            self.conn.execute(
                "UPDATE products SET stock = ?, updated_at = ?, sync_status = 'pending' WHERE id = ?",
                (new_stock, _now_text(), product_id),
            )
            self._insert_stock_movement(
                product_id=product_id,
                movement_type="correctie",
                quantity=new_stock - product.stock,
                note=note or f"Handmatig: {product.stock} -> {new_stock}",
            )

    def register_deposit_return(self, amount: float, created_at: str, note: str = "") -> None:
        if amount <= 0:
            raise ValueError("Bedrag statiegeld retour moet groter zijn dan 0.")
        with self.conn:
            self.conn.execute(
                "INSERT INTO deposit_returns (amount, created_at, note) VALUES (?, ?, ?)",
                (float(amount), created_at or _now_text(), note.strip()),
            )

    def get_deposit_returns(self, limit: int = 25) -> list[sqlite3.Row]:
        return self.conn.execute(
            """
            SELECT id, amount, created_at, note
            FROM deposit_returns
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    # ------------------------------------------------------------------
    # Rapporten
    # ------------------------------------------------------------------

    def get_purchase_report_range(self, date_from: str, date_to: str) -> list[sqlite3.Row]:
        start_at, end_at = self._date_range_bounds(date_from, date_to)
        return self.conn.execute(
            """
            SELECT
                p.name AS product_name,
                COALESCE(SUM(sm.quantity), 0) AS quantity_bought,
                COALESCE(SUM(sm.quantity * sm.unit_cost), 0) AS purchase_total,
                COALESCE(SUM(sm.quantity * sm.deposit_per_unit), 0) AS deposit_total
            FROM stock_movements sm
            JOIN products p ON p.id = sm.product_id
            WHERE sm.movement_type = 'inkoop'
              AND sm.created_at >= ?
              AND sm.created_at <= ?
            GROUP BY p.id, p.name
            ORDER BY purchase_total DESC, product_name COLLATE NOCASE
            """,
            (start_at, end_at),
        ).fetchall()

    def get_period_costs(self, date_from: str, date_to: str) -> dict[str, float]:
        """Pinkosten en statiegeld binnen een periode."""
        start_at, end_at = self._date_range_bounds(date_from, date_to)
        pin_row = self.conn.execute(
            """
            SELECT COALESCE(SUM(pin_fee), 0) AS pin_fee
            FROM sales
            WHERE created_at >= ? AND created_at <= ?
            """,
            (start_at, end_at),
        ).fetchone()
        deposit_paid_row = self.conn.execute(
            """
            SELECT COALESCE(SUM(quantity * deposit_per_unit), 0) AS paid
            FROM stock_movements
            WHERE movement_type = 'inkoop' AND created_at >= ? AND created_at <= ?
            """,
            (start_at, end_at),
        ).fetchone()
        deposit_returned_row = self.conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS returned
            FROM deposit_returns
            WHERE created_at >= ? AND created_at <= ?
            """,
            (start_at, end_at),
        ).fetchone()
        return {
            "pin_fee": float(pin_row["pin_fee"]),
            "deposit_paid": float(deposit_paid_row["paid"]),
            "deposit_returned": float(deposit_returned_row["returned"]),
        }

    def get_tip_total(self, date_from: str, date_to: str) -> float:
        start_at, end_at = self._date_range_bounds(date_from, date_to)
        row = self.conn.execute(
            f"""
            SELECT COALESCE(SUM(si.line_total), 0) AS tip
            FROM sale_items si
            JOIN sales s ON s.id = si.sale_id
            WHERE s.created_at >= ? AND s.created_at <= ? AND {_tip_sql()}
            """,
            (start_at, end_at),
        ).fetchone()
        return float(row["tip"])

    def get_monthly_overview(self, date_from: str, date_to: str) -> list[dict[str, Any]]:
        """Eén regel per maand: bonnen, omzet, pin/contant, inkoop, winst, pinkosten."""
        start_at, end_at = self._date_range_bounds(date_from, date_to)
        sales_rows = self.conn.execute(
            """
            SELECT
                substr(created_at, 1, 7) AS month_key,
                COUNT(*) AS receipts,
                COALESCE(SUM(total), 0) AS revenue,
                COALESCE(SUM(CASE WHEN payment_method = 'Pin' THEN total ELSE 0 END), 0) AS pin_revenue,
                COALESCE(SUM(CASE WHEN payment_method = 'Contant' THEN total ELSE 0 END), 0) AS cash_revenue,
                COALESCE(SUM(CASE WHEN payment_method NOT IN ('Pin', 'Contant') THEN total ELSE 0 END), 0) AS other_revenue,
                COALESCE(SUM(CASE WHEN payment_method = 'Pin' THEN 1 ELSE 0 END), 0) AS pin_count,
                COALESCE(SUM(CASE WHEN payment_method = 'Contant' THEN 1 ELSE 0 END), 0) AS cash_count,
                COALESCE(SUM(pin_fee), 0) AS pin_fee
            FROM sales
            WHERE created_at >= ? AND created_at <= ?
            GROUP BY month_key
            ORDER BY month_key
            """,
            (start_at, end_at),
        ).fetchall()
        item_rows = self.conn.execute(
            f"""
            SELECT
                substr(s.created_at, 1, 7) AS month_key,
                COALESCE(SUM(CASE WHEN {_tip_sql()} THEN 0 ELSE si.unit_cost * si.quantity END), 0) AS cost_total,
                COALESCE(SUM(CASE WHEN {_tip_sql()} THEN 0 ELSE si.line_profit END), 0) AS profit,
                COALESCE(SUM(CASE WHEN {_tip_sql()} THEN si.line_total ELSE 0 END), 0) AS tip
            FROM sale_items si
            JOIN sales s ON s.id = si.sale_id
            WHERE s.created_at >= ? AND s.created_at <= ?
            GROUP BY month_key
            """,
            (start_at, end_at),
        ).fetchall()
        items_by_month = {str(row["month_key"]): row for row in item_rows}

        result: list[dict[str, Any]] = []
        for row in sales_rows:
            month_key = str(row["month_key"])
            item_row = items_by_month.get(month_key)
            cost_total = float(item_row["cost_total"]) if item_row else 0.0
            profit = float(item_row["profit"]) if item_row else 0.0
            tip = float(item_row["tip"]) if item_row else 0.0
            result.append(
                {
                    "month": month_key,
                    "receipts": int(row["receipts"]),
                    "revenue": float(row["revenue"]),
                    "pin_revenue": float(row["pin_revenue"]),
                    "cash_revenue": float(row["cash_revenue"]),
                    "other_revenue": float(row["other_revenue"]),
                    "pin_count": int(row["pin_count"]),
                    "cash_count": int(row["cash_count"]),
                    "cost_total": cost_total,
                    "profit": profit,
                    "tip": tip,
                    "pin_fee": float(row["pin_fee"]),
                }
            )
        return result

    def get_sales_grouped(
        self,
        date_from: str,
        date_to: str,
        *,
        group_by: str,
        interval: str | None = None,
    ) -> list[sqlite3.Row]:
        """Verkopen per artikel, categorie of totaal; optioneel per maand of jaar.

        group_by: "Artikel" | "Categorie" | "Totaal"
        interval: None | "Maand" | "Jaar"
        """
        start_at, end_at = self._date_range_bounds(date_from, date_to)

        if group_by == "Artikel":
            label_sql = "COALESCE(p.name, si.product_name)"
        elif group_by == "Categorie":
            label_sql = "COALESCE(NULLIF(TRIM(p.category), ''), 'Zonder categorie')"
        elif group_by == "Totaal":
            label_sql = "'Totaal'"
        else:
            raise ValueError("Onbekende indeling.")

        if interval is None:
            period_sql = "''"
        elif interval == "Maand":
            period_sql = "substr(s.created_at, 1, 7)"
        elif interval == "Jaar":
            period_sql = "substr(s.created_at, 1, 4)"
        else:
            raise ValueError("Onbekende periode-indeling.")

        return self.conn.execute(
            f"""
            SELECT
                {label_sql} AS label,
                {period_sql} AS period_key,
                COALESCE(SUM(si.quantity), 0) AS quantity,
                COALESCE(SUM(si.line_total), 0) AS revenue,
                COALESCE(SUM(si.line_profit), 0) AS profit
            FROM sale_items si
            JOIN sales s ON s.id = si.sale_id
            LEFT JOIN products p ON p.id = si.product_id
            WHERE s.created_at >= ? AND s.created_at <= ?
            GROUP BY label, period_key
            ORDER BY label COLLATE NOCASE, period_key
            """,
            (start_at, end_at),
        ).fetchall()

    def close(self) -> None:
        self.conn.close()

    @staticmethod
    def _parse_float(value: str) -> float:
        return float((value or "0").replace(",", "."))
    
    @staticmethod
    def _row_to_product(row: sqlite3.Row) -> Product:
        return Product(
            id=int(row["id"]),
            handle=str(row["handle"] or ""),
            sku=str(row["sku"] or ""),
            name=str(row["name"]),
            category=str(row["category"] or ""),
            description=str(row["description"] or ""),
            price=float(row["price"]),
            cost=float(row["cost"]),
            barcode=str(row["barcode"] or ""),
            stock=int(row["stock"]),
            track_stock=bool(row["track_stock"]),
            tax_enabled=bool(row["tax_enabled"]),
            image_path=str(row["image_path"] or ""),
            available_for_sale=bool(row["available_for_sale"]),
            deposit=float(row["deposit"] or 0),
        )
