"""Tests voor de kassa zelf: verkopen gaat altijd door, ook als de voorraad op 0 staat.

Draaien vanuit de projectmap:
    .venv\\Scripts\\python -m unittest discover tests
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from appcore.database import Database  # noqa: E402
from appcore.services import POSService  # noqa: E402


class KassaTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self._tmp.name) / "kassa.db")
        self.cola_id = self.db.create_product(name="Cola", sku="1", price=2.0, cost=0.8, stock=1)
        self.service = POSService(self.db)

    def tearDown(self) -> None:
        self.db.close()
        self._tmp.cleanup()

    def test_verkopen_gaat_door_bij_voorraad_nul(self) -> None:
        cola = self.db.get_product_by_id(self.cola_id)
        self.assertEqual(self.service.add_to_cart(cola), "")  # 1 van 1: geen melding
        warning = self.service.add_to_cart(cola)  # 2 van 1
        self.assertIn("op", warning)
        warning = self.service.increase(self.cola_id)  # 3 van 1
        self.assertIn("Let op", warning)

        sale_id, _ = self.service.checkout("Pin", 6.0, 0.0)
        self.assertTrue(sale_id)
        self.assertEqual(self.db.get_product_by_id(self.cola_id).stock, 0)

        # Daarna, met voorraad 0, kan er nog steeds verkocht worden.
        cola = self.db.get_product_by_id(self.cola_id)
        self.assertIn("Let op", self.service.add_to_cart(cola))
        sale_id, _ = self.service.checkout("Contant", 2.0, 0.0)
        self.assertTrue(sale_id)


if __name__ == "__main__":
    unittest.main()
