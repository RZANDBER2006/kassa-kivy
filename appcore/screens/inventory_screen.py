# bestand: appcore/screens/inventory_screen.py
from __future__ import annotations

from kivy.properties import ObjectProperty
from kivy.uix.screenmanager import Screen


class AdminInventorySubScreen(Screen):
    # rebind=True: anders werken labels als "root.owner.detail_title" niet mee
    # wanneer owner na het opbouwen van het scherm wordt ingevuld.
    owner = ObjectProperty(None, rebind=True)