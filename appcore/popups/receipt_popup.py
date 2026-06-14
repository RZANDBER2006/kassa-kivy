# bestand: appcore/popups/receipt_popup.py
from __future__ import annotations

from kivy.properties import StringProperty
from kivy.uix.popup import Popup


class ReceiptPopup(Popup):
    title_text = StringProperty("Bon")
    receipt_text = StringProperty("")