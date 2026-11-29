from __future__ import annotations

from datetime import datetime
from typing import Any

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.properties import ListProperty, NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.screenmanager import Screen

from app_config import is_tip_name, resolve_product_image_path
from appcore.models import Product
from appcore.services import POSService
from appcore.widgets import CartRow, ProductTile


class POSScreen(Screen):
    category_values = ListProperty(["Alle"])
    selected_category = StringProperty("Alle")
    total = NumericProperty(0.0)
    status_text = StringProperty("Gereed.")

    def __init__(self, service: POSService, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.service = service
        self.selected_product_id: int | None = None
        self._products: list[Product] = []
        Clock.schedule_once(lambda _dt: self.refresh_products(), 0)

    def _get_product_image_source(self, product: Product) -> str:
        return resolve_product_image_path(product.image_path)

    def on_category_selected(self, value: str) -> None:
        self.selected_category = value or "Alle"
        self.refresh_products()

    def _build_category_buttons(self) -> None:
        self.category_values = self.service.list_categories()
        if self.selected_category not in self.category_values:
            self.selected_category = "Alle"

        bar: BoxLayout = self.ids.category_bar
        bar.clear_widgets()

        for category in self.category_values:
            is_selected = category == self.selected_category
            button = Button(
                text=category,
                size_hint=(None, None),
                width=max(dp(96), dp(13) * len(category)),
                height=dp(36),
                bold=is_selected,
            )
            button.bind(on_release=lambda _btn, c=category: self.on_category_selected(c))
            bar.add_widget(button)

    def refresh_products(self) -> None:
        self._build_category_buttons()
        self._products = self.service.list_products(category=self.selected_category)
        self._render_products()
        self._render_cart()
        self.status_text = f"{len(self._products)} artikelen geladen."

    def _render_products(self) -> None:
        grid: GridLayout = self.ids.product_grid
        grid.clear_widgets()

        for product in self._products:
            tile = ProductTile(
                product_name=product.name,
                image_source=resolve_product_image_path(product.image_path),
            )
            tile.bind(on_release=lambda _widget, p=product: self.add_product_to_cart(p))
            grid.add_widget(tile)
 
        self.total = self.service.total()

    def _render_cart(self) -> None:
        cart_grid: GridLayout = self.ids.cart_grid
        cart_grid.clear_widgets()

        for item in self.service.cart_items():
            row = CartRow(
                product_id=item.product_id,
                name=item.name,
                quantity=item.quantity,
                price_text=f"€ {item.price:.2f}",
                total_text=f"€ {item.line_total:.2f}",
                selected=self.selected_product_id == item.product_id,
            )
            row.bind(on_release=lambda _widget, pid=item.product_id: self._select_cart_item(pid))
            cart_grid.add_widget(row)

        self.total = self.service.total()

    def _select_cart_item(self, product_id: int) -> None:
        self.selected_product_id = product_id
        self._render_cart()

    def add_product_to_cart(self, product: Product) -> None:
        if is_tip_name(product.name):
            self._ask_tip_amount(product)
            return

        try:
            warning = self.service.add_to_cart(product)
        except ValueError as exc:
            self.status_text = str(exc)
            return

        self.selected_product_id = product.id
        self._render_cart()
        self.status_text = warning or f"{product.name} toegevoegd."

    def _ask_tip_amount(self, product: Product) -> None:
        from appcore.popups.tip_popup import TipPopup

        popup = TipPopup()
        popup.on_amount = lambda amount, p=product: self._add_tip(p, amount)
        popup.open()

    def _add_tip(self, product: Product, amount: float) -> None:
        try:
            self.service.add_tip(product, amount)
        except ValueError as exc:
            self.status_text = str(exc)
            return

        self.selected_product_id = product.id
        self._render_cart()
        self.status_text = f"Fooi € {amount:.2f} toegevoegd."

    def increase_selected_item(self) -> None:
        if self.selected_product_id is None:
            self.status_text = "Selecteer eerst een artikel in de winkelwagen."
            return

        try:
            warning = self.service.increase(self.selected_product_id)
        except ValueError as exc:
            self.status_text = str(exc)
            return

        self._render_cart()
        self.status_text = warning or "Aantal verhoogd."

    def decrease_selected_item(self) -> None:
        if self.selected_product_id is None:
            self.status_text = "Selecteer eerst een artikel in de winkelwagen."
            return

        try:
            self.service.decrease(self.selected_product_id)
        except ValueError as exc:
            self.status_text = str(exc)
            return

        if self.selected_product_id not in self.service.cart:
            self.selected_product_id = None
        self._render_cart()
        self.status_text = "Aantal verlaagd."

    def remove_selected_item(self) -> None:
        if self.selected_product_id is None:
            self.status_text = "Selecteer eerst een artikel in de winkelwagen."
            return

        try:
            self.service.remove(self.selected_product_id)
        except ValueError as exc:
            self.status_text = str(exc)
            return

        self.selected_product_id = None
        self._render_cart()
        self.status_text = "Artikel verwijderd."

    def clear_cart(self) -> None:
        self.service.clear()
        self.selected_product_id = None
        self._render_cart()
        self.status_text = "Winkelwagen geleegd."

    def checkout(self) -> None:
        if not self.service.cart_items():
            self.status_text = "Voeg eerst artikelen toe."
            return

        from appcore.popups.payment_popup import PaymentPopup

        popup = PaymentPopup(
            total=self.service.total(),
            tip_available=self.service.find_tip_product() is not None,
        )
        popup.on_confirm_callback = self._complete_checkout
        popup.open()

    def _complete_checkout(self, payment_data: dict[str, float | str]) -> None:
        try:
            sale_id, receipt_text = self.service.checkout(
                payment_method=str(payment_data["payment_method"]),
                received_amount=float(payment_data["received_amount"]),
                change_amount=float(payment_data["change_amount"]),
                tip_amount=float(payment_data.get("tip_amount", 0) or 0),
            )
        except ValueError as exc:
            self.status_text = str(exc)
            return
        except Exception as exc:
            # Nooit de kassa laten crashen tijdens afrekenen; winkelwagen blijft staan.
            self.status_text = f"Afrekenen mislukt: {exc}"
            return

        self.selected_product_id = None
        self.refresh_products()
        tip_amount = float(payment_data.get("tip_amount", 0) or 0)
        tip_text = f" Fooi € {tip_amount:.2f} geboekt." if tip_amount > 0 else ""
        self.status_text = f"Verkoop {sale_id} afgerond via {payment_data['payment_method']}.{tip_text}"
        self._show_receipt(receipt_text, sale_id)

    def _show_receipt(self, receipt_text: str, sale_id: int) -> None:
        from appcore.popups.receipt_popup import ReceiptPopup

        ReceiptPopup(title_text=f"Bon #{sale_id}", receipt_text=receipt_text).open()

    def show_last_receipt(self) -> None:
        if not self.service.last_receipt_text or self.service.last_sale_id is None:
            self.status_text = "Er is nog geen bon beschikbaar."
            return

        self._show_receipt(self.service.last_receipt_text, self.service.last_sale_id)

    def show_daily_summary(self) -> None:
        from appcore.popups.daily_summary_popup import DailySummaryPopup

        app = App.get_running_app()
        summary = app.db.get_daily_sales_summary()

        summary_text = (
            f"Datum: {summary['date']}\n\n"
            f"Dagomzet totaal: € {float(summary['total_revenue']):.2f}\n"
            f"Aantal transacties: {int(summary['transactions_count'])}\n"
            f"Gemiddeld bonbedrag: € {float(summary['average_receipt']):.2f}\n"
            f"PIN: € {float(summary['pin_revenue']):.2f}\n"
            f"Contant: € {float(summary['cash_revenue']):.2f}\n"
            f"Waarvan fooi: € {float(summary['tip_total']):.2f}\n"
            f"Verkochte artikelen: {int(summary['items_sold'])}"
        )

        DailySummaryPopup(summary_text=summary_text).open()