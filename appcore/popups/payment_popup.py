# bestand: appcore/popups/payment_popup.py
from __future__ import annotations

import math

from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.popup import Popup


class PaymentPopup(Popup):
    total = NumericProperty(0.0)
    payment_method = StringProperty("Pin")
    received_text = StringProperty("")
    change_amount = NumericProperty(0.0)
    error_text = StringProperty("")
    on_confirm_callback = ObjectProperty(None)
    # Alleen True als er een artikel "Fooi" is; dan kan er fooi bij.
    tip_available = BooleanProperty(False)
    # "PIN + fooi": de klant pint een hoger bedrag, het verschil is fooi.
    pin_tip_mode = BooleanProperty(False)

    def select_pin(self) -> None:
        self.payment_method = "Pin"
        self.pin_tip_mode = False
        self.error_text = ""
        self.received_text = ""
        self.change_amount = 0.0
        self.confirm()

    def select_pin_with_tip(self) -> None:
        if not self.tip_available:
            return
        self.payment_method = "Pin"
        self.pin_tip_mode = True
        self.error_text = ""
        self.received_text = ""
        self.change_amount = 0.0

    def select_cash(self) -> None:
        self.payment_method = "Contant"
        self.pin_tip_mode = False
        self.error_text = ""

    def shows_amount_input(self) -> bool:
        return self.payment_method == "Contant" or self.pin_tip_mode

    @staticmethod
    def round_up(step: float, total: float) -> float:
        """Eerstvolgende veelvoud van step boven het totaal (voor afronden bij pinnen)."""
        rounded = math.ceil(round(total / step, 6)) * step
        if rounded <= total + 0.004:
            rounded += step
        return round(rounded, 2)

    def quick_amounts(self) -> list[float]:
        if self.pin_tip_mode:
            # Afronden naar boven op 0,50 / 1 / 5 / 10 euro, zonder dubbele knoppen.
            total = float(self.total)
            amounts = sorted({self.round_up(step, total) for step in (0.5, 1, 5, 10)})
            step = 20
            while len(amounts) < 4:
                candidate = self.round_up(step, total)
                if candidate not in amounts:
                    amounts.append(candidate)
                step *= 2
            return sorted(amounts)[:4]
        return [5.0, 10.0, 20.0, 50.0]

    def on_received_text_changed(self, value: str) -> None:
        self.received_text = value
        self.error_text = ""
        amount = self._parse_amount(value)
        if amount is None:
            self.change_amount = 0.0
            return
        self.change_amount = max(amount - self.total, 0.0)

    def set_received_quick(self, amount: float) -> None:
        self.received_text = f"{amount:.2f}"
        self.on_received_text_changed(self.received_text)

    def confirm(self) -> None:
        if self.payment_method == "Pin" and not self.pin_tip_mode:
            self._send(
                {
                    "payment_method": "Pin",
                    "received_amount": float(self.total),
                    "change_amount": 0.0,
                }
            )
            return

        received = self._parse_amount(self.received_text)

        # Zonder bedrag: aannemen dat er gepast betaald / precies het totaal gepind is.
        if received is None and not self.received_text.strip():
            received = float(self.total)

        if received is None:
            self.error_text = "Voer een geldig bedrag in of laat het veld leeg."
            return

        if received < self.total - 0.004:
            self.error_text = f"Te weinig. Nog € {self.total - received:.2f} tekort."
            return

        if self.pin_tip_mode:
            tip = round(float(received - self.total), 2)
            self._send(
                {
                    "payment_method": "Pin",
                    "received_amount": float(received),
                    "change_amount": 0.0,
                    "tip_amount": tip,
                }
            )
            return

        self._send(
            {
                "payment_method": "Contant",
                "received_amount": float(received),
                "change_amount": float(received - self.total),
            }
        )

    def change_as_tip(self) -> None:
        """Contant: de klant laat het wisselgeld zitten, dat wordt fooi."""
        if self.payment_method != "Contant" or not self.tip_available:
            return

        received = self._parse_amount(self.received_text)
        if received is None or received <= self.total + 0.004:
            self.error_text = "Vul eerst het ontvangen bedrag in (meer dan het totaal)."
            return

        self._send(
            {
                "payment_method": "Contant",
                "received_amount": float(received),
                "change_amount": 0.0,
                "tip_amount": round(float(received - self.total), 2),
            }
        )

    def _send(self, payload: dict) -> None:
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
