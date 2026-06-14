from __future__ import annotations

from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout


class ProductTile(ButtonBehavior, BoxLayout):
    product_name = StringProperty("")
    image_source = StringProperty("")


class CartRow(ButtonBehavior, BoxLayout):
    product_id = NumericProperty(0)
    name = StringProperty("")
    quantity = NumericProperty(0)
    price_text = StringProperty("")
    total_text = StringProperty("")
    selected = BooleanProperty(False)


class AdminRow(ButtonBehavior, BoxLayout):
    product_id = NumericProperty(0)
    name = StringProperty("")
    sku_text = StringProperty("")
    category = StringProperty("")
    stock_text = StringProperty("")
    price_text = StringProperty("")
    sale_text = StringProperty("")
    selected = BooleanProperty(False)
    is_available = BooleanProperty(True)
    is_low_stock = BooleanProperty(False)
