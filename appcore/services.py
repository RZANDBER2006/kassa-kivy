# bestand: code/services.py
from __future__ import annotations

from app_config import VAT_RATE
from appcore.database import Database
from appcore.models import CartItem, Product
from appcore.receipt_logic import build_receipt_from_sale


class POSService:
    def __init__(self, db: Database) -> None:
        self.db = db
        self.cart: dict[int, CartItem] = {}
        self.last_sale_id: int | None = None
        self.last_receipt_text = ""

    def list_products(self, category: str = "Alle") -> list[Product]:
        return self.db.get_products(
            search="",
            category=category,
            only_available_for_sale=True,
        )

    def list_categories(self) -> list[str]:
        return self.db.get_categories(only_available_for_sale=True)

    def total(self) -> float:
        return sum(item.line_total for item in self.cart.values())

    def cart_items(self) -> list[CartItem]:
        return list(self.cart.values())

    def add_to_cart(self, product: Product) -> None:
        if not product.available_for_sale:
            raise ValueError(f"{product.name} is niet beschikbaar voor verkoop.")

        existing_qty = self.cart.get(
            product.id,
            CartItem(
                product_id=product.id,
                name=product.name,
                price=product.price,
                cost=product.cost,
                tax_enabled=product.tax_enabled,
                vat_rate=VAT_RATE if product.tax_enabled else 0.0,
                quantity=0,
            ),
        ).quantity

        if product.track_stock and existing_qty >= product.stock:
            raise ValueError(f"Er zijn maar {product.stock} stuks op voorraad van {product.name}.")

        if product.id not in self.cart:
            self.cart[product.id] = CartItem(
                product_id=product.id,
                name=product.name,
                price=product.price,
                cost=product.cost,
                tax_enabled=product.tax_enabled,
                vat_rate=VAT_RATE if product.tax_enabled else 0.0,
                quantity=1,
            )
        else:
            self.cart[product.id].quantity += 1

    def increase(self, product_id: int) -> None:
        item = self.cart.get(product_id)
        if item is None:
            raise ValueError("Artikel niet gevonden in winkelwagen.")

        product = self.db.get_product_by_id(product_id)
        if product is None:
            raise ValueError("Artikel bestaat niet meer.")

        if product.track_stock and item.quantity >= product.stock:
            raise ValueError(f"Er zijn maar {product.stock} stuks op voorraad van {product.name}.")

        item.quantity += 1

    def decrease(self, product_id: int) -> None:
        item = self.cart.get(product_id)
        if item is None:
            raise ValueError("Artikel niet gevonden in winkelwagen.")

        item.quantity -= 1
        if item.quantity <= 0:
            self.cart.pop(product_id, None)

    def remove(self, product_id: int) -> None:
        if product_id not in self.cart:
            raise ValueError("Artikel niet gevonden in winkelwagen.")
        self.cart.pop(product_id, None)

    def clear(self) -> None:
        self.cart.clear()

    def checkout(
        self,
        payment_method: str,
        received_amount: float,
        change_amount: float,
    ) -> tuple[int, str]:
        items = self.cart_items()
        if not items:
            raise ValueError("Winkelwagen is leeg.")

        for item in items:
            product = self.db.get_product_by_id(item.product_id)
            if product is None:
                raise ValueError(f"Artikel bestaat niet meer: {item.name}")
            if not product.available_for_sale:
                raise ValueError(f"{product.name} is niet beschikbaar voor verkoop.")
            if product.track_stock and item.quantity > product.stock:
                raise ValueError(f"{product.name} heeft nog maar {product.stock} op voorraad.")

        total = self.total()
        if payment_method == "Contant" and received_amount < total:
            raise ValueError("Ontvangen contant bedrag is te laag.")

        sale_id = self.db.create_sale(
            cart_items=items,
            total=total,
            payment_method=payment_method,
            received_amount=received_amount,
            change_amount=change_amount,
        )
        receipt_text = build_receipt_from_sale(self.db, sale_id)
        self.last_sale_id = sale_id
        self.last_receipt_text = receipt_text
        self.clear()
        return sale_id, receipt_text