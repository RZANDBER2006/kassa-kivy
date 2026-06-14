# bestand: appcore/screens/inventory_screen.py
from __future__ import annotations

from kivy.properties import ObjectProperty
from kivy.uix.screenmanager import Screen


class AdminInventorySubScreen(Screen):
    owner = ObjectProperty(None)