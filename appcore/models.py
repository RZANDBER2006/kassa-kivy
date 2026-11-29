# bestand: code/models.py
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    id: int
    handle: str
    sku: str
    name: str
    category: str
    description: str
    price: float
    cost: float
    barcode: str
    stock: int
    track_stock: bool
    tax_enabled: bool
    image_path: str
    available_for_sale: bool
    deposit: float = 0.0


@dataclass
class CartItem:
    product_id: int
    name: str
    price: float
    cost: float
    tax_enabled: bool
    vat_rate: float
    quantity: int = 1

    @property
    def line_total(self) -> float:
        return self.price * self.quantity

    @property
    def line_profit(self) -> float:
        return (self.price - self.cost) * self.quantity