"""Tests voor sync, voorraad, pinkosten en statiegeld.

Draaien vanuit de projectmap:
    .venv\\Scripts\\python -m unittest discover tests
"""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from appcore.database import Database  # noqa: E402
from appcore.models import CartItem  # noqa: E402
from appcore.sync_logic import (  # noqa: E402
    export_catalog_updates_to_json,
    export_pending_sales_to_json,
    import_catalog_updates_from_json,
    import_sales_from_tablet_json,
)


def cart_item(product, quantity: int) -> CartItem:
    return CartItem(
        product_id=product.id,
        name=product.name,
        price=product.price,
        cost=product.cost,
        tax_enabled=product.tax_enabled,
        vat_rate=0.21,
        quantity=quantity,
    )


class SyncTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.windows = Database(self.tmp / "windows.db")
        self.windows.ensure_windows_device_id()
        self.tablet = Database(self.tmp / "tablet.db")

        # Windows: twee artikelen met voorraad.
        self.cola_id = self.windows.create_product(name="Cola", sku="1", price=2.0, cost=0.8)
        self.ijs_id = self.windows.create_product(name="Ijsje", sku="2", price=1.5, cost=0.5)
        self.windows.register_purchase(self.cola_id, 50, 0.8, "", "2026-07-01 10:00:00")
        self.windows.register_purchase(self.ijs_id, 40, 0.5, "", "2026-07-01 10:00:00")

    def tearDown(self) -> None:
        self.windows.close()
        self.tablet.close()
        self._tmp.cleanup()

    def _catalog_to_tablet(self) -> None:
        catalog = export_catalog_updates_to_json(self.windows, export_file=self.tmp / "out" / "catalog.json")
        import_catalog_updates_from_json(
            self.tablet,
            import_file=catalog,
            archive_dir=self.tmp / "archive",
            reconcile_pending_sales=True,
        )

    def _tablet_product(self, name: str):
        return next(p for p in self.tablet.get_products() if p.name == name)

    def _sell_on_tablet(self, name: str, quantity: int, method: str = "Pin") -> None:
        product = self._tablet_product(name)
        total = product.price * quantity
        self.tablet.create_sale([cart_item(product, quantity)], total, method, total, 0.0)

    def _sales_to_windows(self, deduct_stock: bool = True):
        self._export_counter = getattr(self, "_export_counter", 0) + 1
        export = export_pending_sales_to_json(
            self.tablet, export_file=self.tmp / "out" / f"sales_{self._export_counter}.json"
        )
        return import_sales_from_tablet_json(
            self.windows,
            import_file=export,
            archive_dir=self.tmp / "archive",
            deduct_stock=deduct_stock,
        )

    # ------------------------------------------------------------------

    def test_verkoop_op_tablet_verlaagt_voorraad_op_windows(self) -> None:
        self._catalog_to_tablet()
        self._sell_on_tablet("Cola", 3)
        self._sell_on_tablet("Ijsje", 2, "Contant")

        path, count = self._sales_to_windows()

        self.assertEqual(count, 2)
        self.assertEqual(self.windows.get_product_by_id(self.cola_id).stock, 47)
        self.assertEqual(self.windows.get_product_by_id(self.ijs_id).stock, 38)
        movements = self.windows.conn.execute(
            "SELECT movement_type, quantity FROM stock_movements WHERE movement_type = 'verkoop' ORDER BY quantity"
        ).fetchall()
        self.assertEqual([tuple(row) for row in movements], [("verkoop", -3), ("verkoop", -2)])

    def test_artikel_wordt_gevonden_via_uuid_ook_als_ids_verschillen(self) -> None:
        # Tablet heeft al een ander artikel op id 1, dus Cola krijgt daar een ander id.
        self.tablet.create_product(name="Iets anders", sku="99", price=1.0)
        self._catalog_to_tablet()
        self.assertNotEqual(self._tablet_product("Cola").id, self.cola_id)

        self._sell_on_tablet("Cola", 4)
        self._sales_to_windows()

        self.assertEqual(self.windows.get_product_by_id(self.cola_id).stock, 46)
        item = self.windows.conn.execute("SELECT product_id FROM sale_items").fetchone()
        self.assertEqual(int(item["product_id"]), self.cola_id)

    def test_nieuwe_tablet_neemt_artikel_ids_van_windows_over(self) -> None:
        self._catalog_to_tablet()
        self.assertEqual(self._tablet_product("Cola").id, self.cola_id)
        self.assertEqual(self._tablet_product("Ijsje").id, self.ijs_id)

    def test_dubbele_import_boekt_niet_twee_keer_af(self) -> None:
        self._catalog_to_tablet()
        self._sell_on_tablet("Cola", 5)
        self._sales_to_windows()
        # Tablet exporteert dezelfde verkoop opnieuw (nog niet bevestigd).
        result = self._sales_to_windows()

        self.assertEqual(result[1], 0)
        self.assertEqual(result.duplicates, 1)
        self.assertEqual(self.windows.get_product_by_id(self.cola_id).stock, 45)

    def test_zelfde_uuid_andere_verkoop_wordt_niet_stil_overgeslagen(self) -> None:
        sale = {
            "uuid": "tablet-x-sale-186",
            "created_at": "2026-06-07 14:07:55",
            "total": 2.0,
            "payment_method": "Pin",
            "items": [{"product_name": "Cola", "product_id": self.cola_id, "quantity": 1,
                       "unit_price": 2.0, "line_total": 2.0}],
        }
        self.assertEqual(self.windows.import_synced_sale(sale), "imported")

        other = dict(sale, created_at="2026-06-06 22:31:36", total=0.0)
        other["items"] = []
        self.assertEqual(self.windows.import_synced_sale(other), "conflict_imported")
        # Opnieuw dezelfde conflicterende verkoop: nu wel herkend als dubbel.
        self.assertEqual(self.windows.import_synced_sale(other), "duplicate")
        self.assertEqual(self.windows.conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 2)

    def test_catalogus_bevestigt_verkopen_en_houdt_latere_tabletverkopen_af(self) -> None:
        self._catalog_to_tablet()
        self._sell_on_tablet("Cola", 3)
        self._sales_to_windows()           # Windows: 47
        self._sell_on_tablet("Cola", 2)    # nog niet bij Windows; tablet: 45

        self._catalog_to_tablet()

        self.assertEqual(self._tablet_product("Cola").stock, 45)
        self.assertEqual(self.tablet.count_pending_sales_for_sync(), 1)

    def test_tablet_haalt_zelfde_update_twee_keer_op_zonder_te_verplaatsen(self) -> None:
        catalog = export_catalog_updates_to_json(self.windows, export_file=self.tmp / "out" / "update.json")
        for attempt in (1, 2):
            # Zoals op Android: de app leest een tijdelijke kopie met een vaste naam.
            temp_copy = self.tmp / "cache" / "catalog_import.json"
            temp_copy.parent.mkdir(exist_ok=True)
            temp_copy.write_bytes(catalog.read_bytes())

            if attempt == 1:
                _path, count = import_catalog_updates_from_json(
                    self.tablet, import_file=temp_copy, move_to_archive=False,
                    reconcile_pending_sales=True,
                )
                self.assertEqual(count, 2)
            else:
                with self.assertRaisesRegex(ValueError, "al ingelezen op"):
                    import_catalog_updates_from_json(
                        self.tablet, import_file=temp_copy, move_to_archive=False,
                        reconcile_pending_sales=True,
                    )
            # Niets verplaatst: de kopie staat er nog en er is geen archiefmap.
            self.assertTrue(temp_copy.exists())
            self.assertFalse((temp_copy.parent / "archief").exists())

    def test_admin_pin_als_hash_en_via_update_naar_tablet(self) -> None:
        self.assertFalse(self.windows.has_admin_pin())
        with self.assertRaises(ValueError):
            self.windows.set_admin_pin("12a4")
        with self.assertRaises(ValueError):
            self.windows.set_admin_pin("123")

        self.windows.set_admin_pin("2468")
        stored = self.windows.get_admin_pin_hash()
        self.assertNotIn("2468", stored.split("$")[-1])
        self.assertTrue(self.windows.verify_admin_pin("2468"))
        self.assertFalse(self.windows.verify_admin_pin("1357"))
        self.assertEqual(self.windows.get_admin_pin_length(), 4)

        # Tablet had een tijdelijke PIN; na 'Updates ophalen' geldt die van Windows.
        self.tablet.set_admin_pin("0000")
        self._catalog_to_tablet()
        self.assertTrue(self.tablet.verify_admin_pin("2468"))
        self.assertFalse(self.tablet.verify_admin_pin("0000"))

    def test_verkoop_onder_kostprijs_crasht_niet(self) -> None:
        product_id = self.windows.create_product(name="Actie", sku="3", price=0.5, cost=1.0)
        product = self.windows.get_product_by_id(product_id)
        sale_id = self.windows.create_sale([cart_item(product, 1)], 0.5, "Contant", 0.5, 0.0)
        profit = self.windows.conn.execute("SELECT profit FROM sales WHERE id = ?", (sale_id,)).fetchone()[0]
        self.assertAlmostEqual(profit, -0.5)

    def test_oude_tabel_met_profit_check_wordt_herbouwd(self) -> None:
        path = self.tmp / "oud.db"
        conn = sqlite3.connect(path)
        conn.execute(
            """CREATE TABLE sales (id INTEGER PRIMARY KEY AUTOINCREMENT, receipt_number TEXT DEFAULT '',
            total REAL NOT NULL CHECK(total >= 0), profit REAL NOT NULL DEFAULT 0 CHECK(profit >= 0),
            created_at TEXT NOT NULL, payment_method TEXT NOT NULL DEFAULT 'Pin',
            received_amount REAL NOT NULL DEFAULT 0, change_amount REAL NOT NULL DEFAULT 0)"""
        )
        conn.execute("INSERT INTO sales (total, profit, created_at) VALUES (10, 4, '2026-07-01 12:00:00')")
        conn.commit()
        conn.close()

        db = Database(path)
        try:
            sql = db.conn.execute("SELECT sql FROM sqlite_master WHERE name = 'sales'").fetchone()[0]
            self.assertNotIn("profit >= 0", sql)
            self.assertIn("total >= 0", sql)
            row = db.conn.execute("SELECT total, profit, pin_fee FROM sales").fetchone()
            self.assertEqual((row["total"], row["profit"]), (10, 4))
            self.assertAlmostEqual(row["pin_fee"], 0.185)
        finally:
            db.close()

    def test_pinkosten_en_statiegeld_in_periode(self) -> None:
        cola = self.windows.get_product_by_id(self.cola_id)
        self.windows.create_sale([cart_item(cola, 10)], 20.0, "Pin", 20.0, 0.0)
        self.windows.create_sale([cart_item(cola, 5)], 10.0, "Contant", 10.0, 0.0)
        self.windows.register_purchase(self.cola_id, 24, 0.8, "krat", "2026-07-02 10:00:00", deposit_per_unit=0.15)
        self.windows.register_deposit_return(2.40, "2026-07-20 10:00:00")

        costs = self.windows.get_period_costs("2000-01-01", "2100-12-31")
        self.assertAlmostEqual(costs["pin_fee"], 20.0 * 0.0185)
        self.assertAlmostEqual(costs["deposit_paid"], 3.60)
        self.assertAlmostEqual(costs["deposit_returned"], 2.40)
        self.assertAlmostEqual(self.windows.get_product_by_id(self.cola_id).deposit, 0.15)

    def test_overzicht_per_maand_en_vergelijking(self) -> None:
        for created_at, total, method in (
            ("2026-06-10 12:00:00", 10.0, "Pin"),
            ("2026-07-10 12:00:00", 6.0, "Contant"),
        ):
            self.windows.import_synced_sale(
                {
                    "uuid": f"t-{created_at}",
                    "created_at": created_at,
                    "total": total,
                    "payment_method": method,
                    "items": [{"product_name": "Cola", "product_id": self.cola_id,
                               "quantity": int(total // 2), "unit_price": 2.0, "unit_cost": 0.8,
                               "line_total": total, "line_profit": total - 0.8 * (total // 2)}],
                },
                deduct_stock=False,
            )

        months = self.windows.get_monthly_overview("2026-06-01", "2026-07-31")
        self.assertEqual([m["month"] for m in months], ["2026-06", "2026-07"])
        self.assertAlmostEqual(months[0]["pin_revenue"], 10.0)
        self.assertAlmostEqual(months[1]["cash_revenue"], 6.0)

        grouped = self.windows.get_sales_grouped(
            "2026-06-01", "2026-07-31", group_by="Categorie", interval="Maand"
        )
        self.assertEqual([(r["label"], r["period_key"]) for r in grouped],
                         [("Zonder categorie", "2026-06"), ("Zonder categorie", "2026-07")])


if __name__ == "__main__":
    unittest.main()
