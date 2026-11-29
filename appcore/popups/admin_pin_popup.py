# bestand: appcore/popups/admin_pin_popup.py
from __future__ import annotations

from kivy.app import App
from kivy.properties import ObjectProperty, StringProperty
from kivy.uix.popup import Popup


class AdminPinPopup(Popup):
    """Vraagt de admin-PIN. De PIN staat als hash in de database."""

    pin_text = StringProperty("")
    error_text = StringProperty("")
    on_success = ObjectProperty(None)

    def _db(self):
        app = App.get_running_app()
        return app.db if app is not None else None

    def on_pin_text_changed(self, value: str) -> None:
        self.pin_text = value
        self.error_text = ""

        db = self._db()
        pin_length = db.get_admin_pin_length() if db is not None else 0
        if pin_length and len(value.strip()) == pin_length:
            self.confirm()

    def confirm(self) -> None:
        db = self._db()
        if db is None or not db.verify_admin_pin(self.pin_text):
            self.error_text = "Onjuiste PIN."
            return

        if self.on_success:
            self.on_success()
        self.dismiss()


class PinSetupPopup(Popup):
    """Nieuwe admin-PIN instellen (eerste keer) of wijzigen (Windows)."""

    title_text = StringProperty("Admin-PIN instellen")
    info_text = StringProperty("")
    pin_text = StringProperty("")
    repeat_text = StringProperty("")
    error_text = StringProperty("")
    on_success = ObjectProperty(None)

    def confirm(self) -> None:
        app = App.get_running_app()
        if app is None:
            return

        if self.pin_text.strip() != self.repeat_text.strip():
            self.error_text = "De twee PIN-codes zijn niet gelijk."
            return

        try:
            app.db.set_admin_pin(self.pin_text)
        except ValueError as exc:
            self.error_text = str(exc)
            return

        if self.on_success:
            self.on_success()
        self.dismiss()
