"""Tests voor fooi: bedrag kiezen, wisselgeld als fooi en fooi apart in rapporten.

Draaien vanuit de projectmap:
    .venv\\Scripts\\python -m unittest discover tests
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from appcore.database import Database  # noqa: E402
from appcore.services import POSService  # noqa: E402
from appcore.sync_logic import (  # noqa: E402
    export_pending_sales_to_json,
    import_sales_from_tablet_json,
)


class FooiTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.db = Database(self.tmp / "kassa.db")
        self.db.ensure_windows_device_id()
        self.cola_id = self.db.create_product(name="Cola", sku="1", price=2.25, cost=0.8)
        self.db.create_product(name="Fooi", sku="99", price=0.0, cost=0.0)
        self.db.register_purchase(self.cola_id, 50, 0.8, "", "2026-07-01 10:00:00")
        self.service = POSService(self.db)
        self.cola = self.db.get_product_by_id(self.cola_id)
        self.today = datetime.now().strftime("%Y-%m-%d")

    def tearDown(self) -> None:
        self.db.close()
        self._tmp.cleanup()

    def test_fooi_bedragen_tellen_op_in_een_regel(self) -> None:
        tip = self.service.find_tip_product()
        self.assertIsNotNone(tip)
        self.service.add_tip(tip, 1.0)
        self.service.add_tip(tip, 0.5)
        items = [i for i in self.service.cart_items() if i.product_id == tip.id]
        self.assertEqual(len(items), 1)
        self.assertAlmostEqual(items[0].line_total, 1.5)
        with self.assertRaises(ValueError):
            self.service.add_tip(tip, 0)

    def test_wisselgeld_wordt_fooi(self) -> None:
        self.service.add_to_cart(self.cola)
        self.service.add_to_cart(self.cola)  # 4,50
        sale_id, receipt = self.service.checkout("Contant", 5.0, 0.0, tip_amount=0.5)

        sale = self.db.conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
        self.assertAlmostEqual(sale["total"], 5.0)
        self.assertAlmostEqual(sale["change_amount"], 0.0)
        self.assertIn("Fooi", receipt)

        summary = self.db.get_daily_sales_summary()
        self.assertAlmostEqual(summary["tip_total"], 0.5)
        self.assertEqual(summary["items_sold"], 2)  # fooi telt niet als verkocht artikel
        self.assertAlmostEqual(self.db.get_product_by_id(self.cola_id).stock, 48)

    def test_mislukte_afrekening_laat_winkelwagen_zonder_fooi(self) -> None:
        self.service.add_to_cart(self.cola)
        with self.assertRaises(ValueError):
            self.service.checkout("Contant", 1.0, 0.0, tip_amount=0.5)
        self.assertEqual([i.name for i in self.service.cart_items()], ["Cola"])

    def test_fooi_apart_in_maandoverzicht_en_pinkosten_erover(self) -> None:
        tip = self.service.find_tip_product()
        self.service.add_to_cart(self.cola)
        self.service.add_tip(tip, 2.0)
        self.service.checkout("Pin", 4.25, 0.0)

        month = self.db.get_monthly_overview(self.today, self.today)[0]
        self.assertAlmostEqual(month["revenue"], 4.25)
        self.assertAlmostEqual(month["tip"], 2.0)
        self.assertAlmostEqual(month["profit"], 2.25 - 0.8)  # alleen artikelen
        self.assertAlmostEqual(month["pin_fee"], round(4.25 * 0.0185, 2), places=2)
        self.assertAlmostEqual(self.db.get_tip_total(self.today, self.today), 2.0)

    def test_fooi_van_tablet_komt_goed_door_de_sync(self) -> None:
        tablet = Database(self.tmp / "tablet.db")
        try:
            tablet.create_product(name="Cola", sku="1", price=2.25, cost=0.8, stock=10)
            tablet.create_product(name="Fooi", sku="99", price=0.0, cost=0.0)
            service = POSService(tablet)
            service.add_to_cart(tablet.get_product_by_id(1))
            service.checkout("Contant", 3.0, 0.0, tip_amount=0.75)
            path = export_pending_sales_to_json(tablet, export_file=self.tmp / "sales.json")
        finally:
            tablet.close()

        import_sales_from_tablet_json(self.db, import_file=path)
        self.assertAlmostEqual(self.db.get_tip_total(self.today, self.today), 0.75)

    def test_pinnen_met_fooi(self) -> None:
        self.service.add_to_cart(self.cola)  # 2,25; klant pint 3,00
        sale_id, _ = self.service.checkout("Pin", 3.0, 0.0, tip_amount=0.75)
        sale = self.db.conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
        self.assertEqual(sale["payment_method"], "Pin")
        self.assertAlmostEqual(sale["total"], 3.0)
        self.assertAlmostEqual(sale["pin_fee"], round(3.0 * 0.0185, 2), places=2)
        self.assertAlmostEqual(self.db.get_tip_total(self.today, self.today), 0.75)

    def test_afronden_bij_pinnen(self) -> None:
        from appcore.popups.payment_popup import PaymentPopup

        self.assertEqual(PaymentPopup.round_up(1, 2.25), 3.0)
        self.assertEqual(PaymentPopup.round_up(5, 2.25), 5.0)
        self.assertEqual(PaymentPopup.round_up(1, 3.0), 4.0)  # al rond: volgende euro
        self.assertEqual(PaymentPopup.round_up(5, 5.0), 10.0)


if __name__ == "__main__":
    unittest.main()
