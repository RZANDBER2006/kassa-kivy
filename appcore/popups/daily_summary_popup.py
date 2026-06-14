# bestand: appcore/popups/daily_summary_popup.py
from __future__ import annotations

from kivy.properties import StringProperty
from kivy.uix.popup import Popup


class DailySummaryPopup(Popup):
    summary_text = StringProperty("")