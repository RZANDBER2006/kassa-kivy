# bestand: appcore/popups/admin_pin_popup.py
from __future__ import annotations

from kivy.properties import ObjectProperty, StringProperty
from kivy.uix.popup import Popup

from app_config import ADMIN_PIN


class AdminPinPopup(Popup):
    pin_text = StringProperty("")
    error_text = StringProperty("")
    on_success = ObjectProperty(None)

    def on_pin_text_changed(self, value: str) -> None:
        self.pin_text = value
        self.error_text = ""

        clean_value = value.strip()
        if len(clean_value) == len(ADMIN_PIN):
            self.confirm()

    def confirm(self) -> None:
        if self.pin_text.strip() != ADMIN_PIN:
            self.error_text = "Onjuiste PIN."
            return

        if self.on_success:
            self.on_success()
        self.dismiss()