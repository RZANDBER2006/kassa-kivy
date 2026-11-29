# bestand: appcore/popups/tip_popup.py
from __future__ import annotations

from kivy.properties import ObjectProperty, StringProperty
from kivy.uix.popup import Popup


class TipPopup(Popup):
    """Fooibedrag kiezen: snelknop (direct klaar) of een eigen bedrag."""

    amount_text = StringProperty("")
    error_text = StringProperty("")
    on_amount = ObjectProperty(None)

    def choose(self, amount: float) -> None:
        if self.on_amount:
            self.on_amount(float(amount))
        self.dismiss()

    def confirm(self) -> None:
        raw = self.amount_text.strip().replace(",", ".")
        try:
            amount = round(float(raw), 2)
        except ValueError:
            self.error_text = "Voer een geldig bedrag in, bijvoorbeeld 1,50."
            return

        if amount <= 0:
            self.error_text = "Het fooibedrag moet groter dan 0 zijn."
            return
        if amount > 100:
            self.error_text = "Dat is wel erg veel fooi. Controleer het bedrag (max. € 100)."
            return

        self.choose(amount)
