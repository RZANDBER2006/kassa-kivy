# bestand: appcore/screens/sync_screen.py
from __future__ import annotations

from kivy.properties import ObjectProperty
from kivy.uix.screenmanager import Screen


class AdminSyncSubScreen(Screen):
    owner = ObjectProperty(None)