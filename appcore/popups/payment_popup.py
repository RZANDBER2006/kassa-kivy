# bestand: appcore/popups/payment_popup.py
from __future__ import annotations

from typing import Any

from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.popup import Popup


class PaymentPopup(Popup):
    total = NumericProperty(0.0)
    payment_method = StringProperty("Pin")
    received_text = StringProperty("")
    change_amount = NumericProperty(0.0)
    error_text = StringProperty("")
    on_confirm_callback = ObjectProperty(None)
    # Alleen True als er een artikel "Fooi" is; dan kan het wisselgeld fooi worden.
    tip_available = BooleanProperty(False)

    def select_pin(self) -> None:
        self.payment_method = "Pin"
        self.error_text = ""
        self.received_text = ""
        self.change_amount = 0.0
        self.confirm()

    def select_cash(self) -> None:
        self.payment_method = "Contant"
        self.error_text = ""

    def on_received_text_changed(self, value: str) -> None:
        self.received_text = value
        amount = self._parse_amount(value)
        if amount is None:
            self.change_amount = 0.0
            return
        self.change_amount = max(amount - self.total, 0.0)

    def set_received_quick(self, amount: float) -> None:
        self.received_text = f"{amount:.2f}"
        self.on_received_text_changed(self.received_text)

    def confirm(self) -> None:
        if self.payment_method == "Pin":
            payload = {
                "payment_method": "Pin",
                "received_amount": float(self.total),
                "change_amount": 0.0,
            }
            if self.on_confirm_callback:
                self.on_confirm_callback(payload)
            self.dismiss()
            return

        received = self._parse_amount(self.received_text)

        # Contant zonder bedrag: aannemen dat er gepast betaald is
        if received is None and not self.received_text.strip():
            received = float(self.total)

        if received is None:
            self.error_text = "Voer een geldig contant bedrag in of laat het veld leeg."
            return

        if received < self.total:
            self.error_text = f"Te weinig ontvangen. Nog € {self.total - received:.2f} tekort."
            return

        payload = {
            "payment_method": "Contant",
            "received_amount": float(received),
            "change_amount": float(received - self.total),
        }
        if self.on_confirm_callback:
            self.on_confirm_callback(payload)
        self.dismiss()

    def change_as_tip(self) -> None:
        """Contant: de klant laat het wisselgeld zitten, dat wordt fooi."""
        if self.payment_method != "Contant" or not self.tip_available:
            return

        received = self._parse_amount(self.received_text)
        if received is None or received <= self.total + 0.004:
            self.error_text = "Vul eerst het ontvangen bedrag in (meer dan het totaal)."
            return

        payload = {
            "payment_method": "Contant",
            "received_amount": float(received),
            "change_amount": 0.0,
            "tip_amount": round(float(received - self.total), 2),
        }
        if self.on_confirm_callback:
            self.on_confirm_callback(payload)
        self.dismiss()

    @staticmethod
    def _parse_amount(value: str) -> float | None:
        raw = value.strip().replace(",", ".")
        if not raw:
            return None
        try:
            amount = float(raw)
        except ValueError:
            return None
        return amount if amount >= 0 else None
