from __future__ import annotations

from datetime import datetime
from pathlib import Path

from app_config import (
    APP_MODE,
    APP_MODE_TABLET,
    APP_MODE_WINDOWS,
    APP_VERSION,
    BASE_DIR,
    IS_TEST_MODE,
    TEST_DB_FILE,
    DEFAULT_CSV_FILE,
    EXPORT_DIR,
    IS_ANDROID,
    REPORT_DIR,
    get_backup_dir,
    get_db_file,
    migrate_legacy_db_location,
    set_settings_db,
)
from appcore.database import Database
from appcore.popups.admin_pin_popup import AdminPinPopup, PinSetupPopup
from appcore.popups.daily_summary_popup import DailySummaryPopup
from appcore.popups.payment_popup import PaymentPopup
from appcore.popups.receipt_popup import ReceiptPopup
from appcore.screens.inventory_screen import AdminInventorySubScreen
from appcore.screens.pos_screen import POSScreen
from appcore.screens.products_screen import AdminProductsSubScreen, ProductsScreen
from appcore.screens.report_screen import ReportScreen
from appcore.screens.sync_screen import AdminSyncSubScreen
from appcore.services import POSService
from kivy.properties import BooleanProperty, StringProperty
from appcore.sync_logic import (
    export_catalog_updates_to_json,
    export_pending_sales_to_json,
    import_catalog_updates_from_json,
    import_sales_from_tablet_json,
)
from appcore.widgets import AdminRow, CartRow, ProductTile

from kivy.app import App
from kivy.lang import Builder
from kivy.uix.screenmanager import ScreenManager

KV = """
#:import dp kivy.metrics.dp

<ProductTile>:
    orientation: "vertical"
    size_hint_y: None
    height: self.width
    padding: dp(4)
    spacing: dp(3)

    canvas.before:
        Color:
            rgba: (0.34, 0.34, 0.34, 1)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [8]

    BoxLayout:
        size_hint_y: 0.78
        padding: dp(3)
        opacity: 1 if root.image_source else 0

        canvas.before:
            Color:
                rgba: (0.20, 0.20, 0.20, 1)
            RoundedRectangle:
                pos: self.pos
                size: self.size
                radius: [6]

        AnchorLayout:
            anchor_x: "center"
            anchor_y: "center"

            Image:
                source: root.image_source
                size_hint: 0.95, 0.95
                fit_mode: "contain"

    Label:
        text: root.product_name
        size_hint_y: 0.22
        font_size: "15sp"
        bold: True
        halign: "center"
        valign: "middle"
        text_size: self.width - dp(8), self.height
        shorten: True
        shorten_from: "right"
        
<CartRow>:
    size_hint_y: None
    height: dp(52)
    spacing: dp(8)
    padding: dp(10), dp(8)

    canvas.before:
        Color:
            rgba: (0.22, 0.22, 0.22, 1) if self.selected else (0.14, 0.14, 0.14, 1)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [10]

    Label:
        text: root.name
        halign: "left"
        valign: "middle"
        text_size: self.size
        size_hint_x: 0.50
        shorten: True
        shorten_from: "right"

    Label:
        text: str(root.quantity)
        halign: "center"
        valign: "middle"
        text_size: self.size
        size_hint_x: 0.10

    Label:
        text: root.price_text
        halign: "right"
        valign: "middle"
        text_size: self.size
        size_hint_x: 0.16

    Label:
        text: root.total_text
        halign: "right"
        valign: "middle"
        text_size: self.size
        size_hint_x: 0.24


<AdminRow>:
    size_hint_y: None
    height: dp(58)
    spacing: dp(8)
    padding: dp(8), dp(8)

    canvas.before:
        Color:
            rgba: (0.22, 0.22, 0.22, 1) if self.selected else ((0.14, 0.14, 0.14, 1) if root.is_available else (0.08, 0.08, 0.08, 1))
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [10]

    Label:
        text: root.name
        halign: "left"
        valign: "middle"
        text_size: self.size
        shorten: True
        shorten_from: "right"
        size_hint_x: 0.30
        color: (1, 1, 1, 1) if root.is_available else (0.65, 0.65, 0.65, 1)

    Label:
        text: root.sku_text
        halign: "left"
        valign: "middle"
        text_size: self.size
        shorten: True
        shorten_from: "right"
        size_hint_x: 0.18
        color: (1, 1, 1, 1) if root.is_available else (0.65, 0.65, 0.65, 1)

    Label:
        text: root.category
        halign: "left"
        valign: "middle"
        text_size: self.size
        shorten: True
        shorten_from: "right"
        size_hint_x: 0.18
        color: (1, 1, 1, 1) if root.is_available else (0.65, 0.65, 0.65, 1)

    Label:
        text: root.stock_text
        halign: "center"
        valign: "middle"
        text_size: self.size
        size_hint_x: 0.10
        color: (1, 0.45, 0.45, 1) if root.is_low_stock else ((1, 1, 1, 1) if root.is_available else (0.65, 0.65, 0.65, 1))

    Label:
        text: root.price_text
        halign: "right"
        valign: "middle"
        text_size: self.size
        size_hint_x: 0.12
        color: (1, 1, 1, 1) if root.is_available else (0.65, 0.65, 0.65, 1)

    Label:
        text: root.sale_text
        halign: "center"
        valign: "middle"
        text_size: self.size
        size_hint_x: 0.12
        color: (0.6, 1, 0.6, 1) if root.is_available else (1, 0.55, 0.55, 1)
        
<PaymentPopup>:
    title: "Afrekenen"
    size_hint: 0.78, 0.72
    auto_dismiss: False

    BoxLayout:
        orientation: "vertical"
        spacing: dp(12)
        padding: dp(14)

        Label:
            text: "Totaal: € {:.2f}".format(root.total)
            font_size: "24sp"
            bold: True
            size_hint_y: None
            height: dp(42)

        BoxLayout:
            size_hint_y: None
            height: dp(48)
            spacing: dp(8)

            Button:
                text: "PIN"
                bold: True
                on_release: root.select_pin()

            Button:
                text: "PIN + fooi"
                bold: True
                size_hint_x: 1 if root.tip_available else 0
                width: 0
                opacity: 1 if root.tip_available else 0
                disabled: not root.tip_available
                on_release: root.select_pin_with_tip()

            Button:
                text: "Contant"
                bold: True
                on_release: root.select_cash()

        Label:
            text: "Betaalmethode: " + ("Pin met fooi - vul in hoeveel de klant pint" if root.pin_tip_mode else root.payment_method)
            size_hint_y: None
            height: dp(28)

        BoxLayout:
            opacity: 1 if root.payment_method == "Contant" or root.pin_tip_mode else 0
            disabled: not (root.payment_method == "Contant" or root.pin_tip_mode)
            size_hint_y: None
            height: dp(52)
            spacing: dp(8)

            Label:
                text: "Klant pint" if root.pin_tip_mode else "Ontvangen"
                size_hint_x: 0.35

            TextInput:
                text: root.received_text
                multiline: False
                input_filter: "float"
                on_text: root.on_received_text_changed(self.text)

        BoxLayout:
            size_hint_y: None
            height: dp(44)
            spacing: dp(8)

            Label:
                text: ("Fooi: € {:.2f}" if root.pin_tip_mode else "Wisselgeld: € {:.2f}").format(root.change_amount)

            Button:
                text: "Rest is fooi (€ {:.2f})".format(root.change_amount)
                size_hint_x: 0.6
                opacity: 1 if root.tip_available and root.payment_method == "Contant" else 0
                disabled: not root.tip_available or root.payment_method != "Contant" or root.change_amount <= 0
                on_release: root.change_as_tip()

        BoxLayout:
            # Contant: briefjes. PIN + fooi: afronden naar boven of totaal + € 1 / € 2.
            amounts: root.quick_amounts() if (root.pin_tip_mode or not root.pin_tip_mode) and root.total >= 0 else []
            opacity: 1 if root.payment_method == "Contant" or root.pin_tip_mode else 0
            disabled: not (root.payment_method == "Contant" or root.pin_tip_mode)
            size_hint_y: None
            height: dp(52)
            spacing: dp(8)

            Button:
                text: "€ {:.2f}".format(self.parent.amounts[0]) if self.parent.amounts else ""
                on_release: root.set_received_quick(self.parent.amounts[0])

            Button:
                text: "€ {:.2f}".format(self.parent.amounts[1]) if self.parent.amounts else ""
                on_release: root.set_received_quick(self.parent.amounts[1])

            Button:
                text: "€ {:.2f}".format(self.parent.amounts[2]) if self.parent.amounts else ""
                on_release: root.set_received_quick(self.parent.amounts[2])

            Button:
                text: "€ {:.2f}".format(self.parent.amounts[3]) if self.parent.amounts else ""
                on_release: root.set_received_quick(self.parent.amounts[3])

        Label:
            text: root.error_text
            color: 1, 0, 0, 1
            size_hint_y: None
            height: dp(26)

        BoxLayout:
            size_hint_y: None
            height: dp(54)
            spacing: dp(10)

            Button:
                text: "Annuleren"
                on_release: root.dismiss()

            Button:
                text: "Bevestigen"
                bold: True
                on_release: root.confirm()


<TipPopup>:
    title: "Fooi"
    size_hint: 0.6, 0.55
    auto_dismiss: False

    BoxLayout:
        orientation: "vertical"
        spacing: dp(12)
        padding: dp(14)

        Label:
            text: "Hoeveel fooi?"
            font_size: "20sp"
            bold: True
            size_hint_y: None
            height: dp(36)

        BoxLayout:
            size_hint_y: None
            height: dp(64)
            spacing: dp(8)

            Button:
                text: "€ 0,50"
                font_size: "20sp"
                on_release: root.choose(0.5)

            Button:
                text: "€ 1"
                font_size: "20sp"
                on_release: root.choose(1)

            Button:
                text: "€ 2"
                font_size: "20sp"
                on_release: root.choose(2)

            Button:
                text: "€ 5"
                font_size: "20sp"
                on_release: root.choose(5)

        BoxLayout:
            size_hint_y: None
            height: dp(48)
            spacing: dp(8)

            Label:
                text: "Ander bedrag"
                size_hint_x: 0.4

            TextInput:
                text: root.amount_text
                multiline: False
                input_filter: "float"
                on_text: root.amount_text = self.text; root.error_text = ""
                on_text_validate: root.confirm()

        Label:
            text: root.error_text
            color: 1, 0, 0, 1
            size_hint_y: None
            height: dp(26)

        BoxLayout:
            size_hint_y: None
            height: dp(54)
            spacing: dp(10)

            Button:
                text: "Annuleren"
                on_release: root.dismiss()

            Button:
                text: "Toevoegen"
                bold: True
                on_release: root.confirm()


<ReceiptPopup>:
    title: root.title_text
    size_hint: 0.86, 0.86

    BoxLayout:
        orientation: "vertical"
        spacing: dp(10)
        padding: dp(12)

        ScrollView:
            do_scroll_x: False

            Label:
                text: root.receipt_text
                text_size: self.width, None
                size_hint_y: None
                height: self.texture_size[1] + dp(20)
                halign: "left"
                valign: "top"

        Button:
            size_hint_y: None
            height: dp(52)
            text: "Sluiten"
            on_release: root.dismiss()

<DailySummaryPopup>:
    title: "Dagomzet"
    size_hint: 0.62, 0.58

    BoxLayout:
        orientation: "vertical"
        spacing: dp(10)
        padding: dp(12)

        Label:
            text: root.summary_text
            halign: "left"
            valign: "top"
            text_size: self.size

        Button:
            size_hint_y: None
            height: dp(48)
            text: "Sluiten"
            on_release: root.dismiss()

<AdminPinPopup>:
    title: "Admin toegang"
    size_hint: 0.52, (0.46 if app.is_tablet_mode() else 0.38)
    auto_dismiss: False

    BoxLayout:
        orientation: "vertical"
        spacing: dp(10)
        padding: dp(12)

        Label:
            text: "Voer admin PIN in"
            size_hint_y: None
            height: dp(28)

        TextInput:
            text: root.pin_text
            password: True
            multiline: False
            write_tab: False
            size_hint_y: None
            height: dp(42)
            on_text: root.on_pin_text_changed(self.text)
            on_text_validate: root.confirm()

        Label:
            text: root.error_text
            color: 1, 0, 0, 1
            size_hint_y: None
            height: dp(24)

        BoxLayout:
            size_hint_y: None
            height: dp(46)
            spacing: dp(8)

            Button:
                text: "Annuleren"
                on_release: root.dismiss()

            Button:
                text: "Open admin"
                bold: True
                on_release: root.confirm()

        Button:
            text: "PIN vergeten? Updates van Windows ophalen"
            size_hint_y: None
            height: dp(42) if app.is_tablet_mode() else 0
            opacity: 1 if app.is_tablet_mode() else 0
            disabled: not app.is_tablet_mode()
            on_release: root.forgot_pin()

<PinSetupPopup>:
    title: root.title_text
    size_hint: 0.6, 0.62
    auto_dismiss: False

    BoxLayout:
        orientation: "vertical"
        spacing: dp(10)
        padding: dp(12)

        Label:
            text: root.info_text
            halign: "left"
            valign: "top"
            text_size: self.width, None
            size_hint_y: None
            height: self.texture_size[1] + dp(6)

        TextInput:
            hint_text: "Nieuwe PIN (4 tot 8 cijfers)"
            text: root.pin_text
            password: True
            multiline: False
            input_filter: "int"
            write_tab: False
            size_hint_y: None
            height: dp(42)
            on_text: root.pin_text = self.text

        TextInput:
            hint_text: "Herhaal nieuwe PIN"
            text: root.repeat_text
            password: True
            multiline: False
            input_filter: "int"
            write_tab: False
            size_hint_y: None
            height: dp(42)
            on_text: root.repeat_text = self.text
            on_text_validate: root.confirm()

        Label:
            text: root.error_text
            color: 1, 0, 0, 1
            size_hint_y: None
            height: dp(24)

        Widget:

        BoxLayout:
            size_hint_y: None
            height: dp(46)
            spacing: dp(8)

            Button:
                text: "Annuleren"
                on_release: root.dismiss()

            Button:
                text: "PIN opslaan"
                bold: True
                on_release: root.confirm()


<POSScreen>:
    name: "pos"

    BoxLayout:
        orientation: "vertical"
        spacing: dp(8)
        padding: dp(8)

        BoxLayout:
            size_hint_y: None
            height: dp(44)
            spacing: dp(8)

            Button:
                text: "TESTMODUS - kopie van de database, niets komt in de echte kassa" if app.test_mode else "Kassa"
                bold: True
                background_normal: "" if app.test_mode else "atlas://data/images/defaulttheme/button"
                background_color: (0.85, 0.15, 0.15, 1) if app.test_mode else (1, 1, 1, 1)

            Button:
                text: "Admin"
                size_hint_x: None
                width: dp(120)
                on_release: app.request_admin_access()

            Button:
                text: "Vernieuwen"
                size_hint_x: None
                width: dp(140)
                on_release: root.refresh_products()

        BoxLayout:
            size_hint_y: None
            height: dp(44)
            spacing: dp(8)

            ScrollView:
                do_scroll_x: True
                do_scroll_y: False
                bar_width: dp(6)

                BoxLayout:
                    id: category_bar
                    orientation: "horizontal"
                    spacing: dp(6)
                    padding: dp(4), dp(2)
                    size_hint_x: None
                    width: self.minimum_width

        BoxLayout:
            size_hint_y: 1
            spacing: dp(10)

            BoxLayout:
                orientation: "vertical"
                size_hint_x: 0.74
                spacing: dp(6)

                Label:
                    text: "Artikelen"
                    size_hint_y: None
                    height: dp(24)
                    bold: True
                    halign: "left"
                    valign: "middle"
                    text_size: self.size

                ScrollView:
                    do_scroll_x: False
                    do_scroll_y: True
                    bar_width: dp(8)

                    GridLayout:
                        id: product_grid
                        cols: 4
                        spacing: dp(8)
                        padding: dp(4)
                        size_hint_y: None
                        height: self.minimum_height

            BoxLayout:
                orientation: "vertical"
                size_hint_x: 0.26
                spacing: dp(8)

                Label:
                    text: "Winkelwagen"
                    size_hint_y: None
                    height: dp(24)
                    bold: True
                    halign: "left"
                    valign: "middle"
                    text_size: self.size

                ScrollView:
                    do_scroll_x: False
                    do_scroll_y: True
                    bar_width: dp(8)

                    GridLayout:
                        id: cart_grid
                        cols: 1
                        spacing: dp(8)
                        padding: dp(4)
                        size_hint_y: None
                        height: self.minimum_height

                GridLayout:
                    cols: 3
                    size_hint_y: None
                    height: dp(46)
                    spacing: dp(6)

                    Button:
                        text: "+"
                        on_release: root.increase_selected_item()

                    Button:
                        text: " -"
                        on_release: root.decrease_selected_item()

                    Button:
                        text: "X"
                        on_release: root.remove_selected_item()

                GridLayout:
                    cols: 3
                    size_hint_y: None
                    height: dp(46)
                    spacing: dp(6)

                    Button:
                        text: "Leegmaken"
                        on_release: root.clear_cart()

                    Button:
                        text: "Laatste bon"
                        on_release: root.show_last_receipt()

                    Button:
                        text: "Dagomzet"
                        on_release: root.show_daily_summary()

                Label:
                    text: "Totaal: € {:.2f}".format(root.total)
                    size_hint_y: None
                    height: dp(40)
                    font_size: "24sp"
                    bold: True
                    halign: "left"
                    valign: "middle"
                    text_size: self.size

                Button:
                    text: "Afrekenen"
                    size_hint_y: None
                    height: dp(60)
                    bold: True
                    font_size: "18sp"
                    on_release: root.checkout()

                BoxLayout:
                    orientation: "vertical"
                    size_hint_y: None
                    height: dp(44)
                    spacing: dp(2)

                    Label:
                        text: root.status_text
                        halign: "left"
                        valign: "top"
                        text_size: self.size

                    Label:
                        text: ("TESTMODUS  |  " if app.test_mode else "") + "Versie: " + app.app_version
                        color: (1, 0.4, 0.4, 1) if app.test_mode else (1, 1, 1, 1)
                        size_hint_y: None
                        height: dp(18)
                        font_size: "11sp"
                        halign: "right"
                        valign: "middle"
                        text_size: self.size

<ProductsScreen>:
    name: "admin"

    BoxLayout:
        orientation: "vertical"
        spacing: dp(8)
        padding: dp(8)

        BoxLayout:
            size_hint_y: None
            height: dp(44)
            spacing: dp(8)

            Button:
                text: "Kassa"
                size_hint_x: None
                width: dp(120)
                on_release: app.show_pos()

            Button:
                text: "Admin"
                bold: True

            Button:
                text: "Rapporten"
                size_hint_x: None
                width: dp(120)
                opacity: 1 if app.is_windows_mode() else 0
                disabled: not app.is_windows_mode()
                on_release: app.show_reports()

            Button:
                text: "Vernieuwen"
                size_hint_x: None
                width: dp(140)
                on_release: root.refresh_products()

        BoxLayout:
            size_hint_y: None
            height: dp(44)
            spacing: dp(8)

            Button:
                text: "Artikelen"
                bold: root.admin_view == "products"
                size_hint_x: None
                width: dp(0) if app.is_tablet_mode() else dp(140)
                opacity: 0 if app.is_tablet_mode() else 1
                disabled: app.is_tablet_mode()
                on_release: root.show_products_tab()

            Button:
                text: "Voorraad / Inkoop"
                bold: root.admin_view == "inventory"
                size_hint_x: None
                width: dp(0) if not app.is_windows_mode() else dp(180)
                opacity: 1 if app.is_windows_mode() else 0
                disabled: not app.is_windows_mode()
                on_release: root.show_inventory_tab()

            Button:
                text: "Sync"
                bold: root.admin_view == "sync"
                on_release: root.show_sync_tab()

        BoxLayout:
            size_hint_y: None
            height: dp(44) if root.admin_view == "products" else dp(0)
            opacity: 1 if root.admin_view == "products" else 0
            disabled: root.admin_view != "products"
            spacing: dp(8)

            TextInput:
                id: admin_search
                hint_text: "Zoek artikel"
                multiline: False
                on_text: root.on_search_text(self.text)

            ToggleButton:
                text: "Alleen niet-verkoopbaar"
                size_hint_x: None
                width: dp(220)
                on_state: root.toggle_unavailable_filter(self.state)

            ToggleButton:
                text: "Alleen lage voorraad"
                size_hint_x: None
                width: dp(200)
                on_state: root.toggle_low_stock_filter(self.state)

        ScreenManager:
            id: admin_content

            AdminProductsSubScreen:
                name: "products"

            AdminInventorySubScreen:
                name: "inventory"

            AdminSyncSubScreen:
                name: "sync"

        Label:
            text: root.status_text
            size_hint_y: None
            height: dp(24)
            halign: "left"
            valign: "middle"
            text_size: self.size


<AdminProductsSubScreen>:
    GridLayout:
        cols: 2
        spacing: dp(10)
        padding: dp(4)

        BoxLayout:
            orientation: "vertical"
            spacing: dp(6)

            ScrollView:
                do_scroll_x: False
                do_scroll_y: True
                bar_width: dp(8)

                GridLayout:
                    id: admin_grid
                    cols: 1
                    spacing: dp(8)
                    padding: dp(4)
                    size_hint_y: None
                    height: self.minimum_height

        BoxLayout:
            orientation: "vertical"
            size_hint_x: None
            width: dp(420)
            spacing: dp(8)

            Label:
                text: root.owner.detail_title if root.owner else ""
                size_hint_y: None
                height: dp(24)
                bold: True
                halign: "left"
                valign: "middle"
                text_size: self.size

            Label:
                text: root.owner.detail_text if root.owner else ""
                halign: "left"
                valign: "top"
                text_size: self.width, None
                size_hint_y: None
                height: self.texture_size[1]

            Label:
                text: "Artikel beheren"
                size_hint_y: None
                height: dp(24)
                bold: True
                halign: "left"
                valign: "middle"
                text_size: self.size

            TextInput:
                id: product_name_input
                hint_text: "Naam"
                multiline: False
                size_hint_y: None
                height: dp(42)

            TextInput:
                id: product_sku_input
                hint_text: "SKU / Artikelnummer"
                multiline: False
                size_hint_y: None
                height: dp(42)

            TextInput:
                id: product_category_input
                hint_text: "Categorie"
                multiline: False
                size_hint_y: None
                height: dp(42)

            TextInput:
                id: product_description_input
                hint_text: "Omschrijving"
                multiline: False
                size_hint_y: None
                height: dp(42)

            BoxLayout:
                size_hint_y: None
                height: dp(42)
                spacing: dp(6)

                TextInput:
                    id: product_price_input
                    hint_text: "Verkoopprijs"
                    multiline: False
                    input_filter: "float"

                TextInput:
                    id: product_cost_input
                    hint_text: "Kostprijs"
                    multiline: False
                    input_filter: "float"

            BoxLayout:
                size_hint_y: None
                height: dp(42)
                spacing: dp(6)

                TextInput:
                    id: product_barcode_input
                    hint_text: "Barcode"
                    multiline: False

                TextInput:
                    id: product_deposit_input
                    hint_text: "Statiegeld per stuk"
                    multiline: False
                    input_filter: "float"

            BoxLayout:
                size_hint_y: None
                height: dp(42)
                spacing: dp(6)

                TextInput:
                    id: product_image_path_input
                    hint_text: "Afbeeldingspad, bijv. images/chips.png"
                    multiline: False

                Button:
                    text: "Kies"
                    size_hint_x: None
                    width: dp(90)
                    on_release: root.owner.pick_product_image() if root.owner else None

            BoxLayout:
                size_hint_y: None
                height: dp(42)
                spacing: dp(6)

                ToggleButton:
                    id: product_track_stock
                    text: "Voorraad bijhouden"
                    state: "down"

                ToggleButton:
                    id: product_tax_enabled
                    text: "BTW aan"
                    state: "down"

                ToggleButton:
                    id: product_available_for_sale
                    text: "Verkoopbaar"
                    state: "down"

            Button:
                text: "Nieuw artikel opslaan"
                size_hint_y: None
                height: dp(42)
                on_release: root.owner.create_product_from_form() if root.owner else None

            Button:
                text: "Geselecteerd artikel bijwerken"
                size_hint_y: None
                height: dp(42)
                on_release: root.owner.update_selected_product_from_form() if root.owner else None

            Button:
                text: "Formulier leegmaken"
                size_hint_y: None
                height: dp(42)
                on_release: root.owner.clear_product_form() if root.owner else None

            Button:
                text: "Beschikbaar voor verkoop aan/uit"
                size_hint_y: None
                height: dp(46)
                on_release: root.owner.toggle_sale_selected() if root.owner else None


<AdminInventorySubScreen>:
    GridLayout:
        cols: 2
        spacing: dp(10)
        padding: dp(4)

        BoxLayout:
            orientation: "vertical"
            spacing: dp(6)

            ScrollView:
                size_hint_y: 0.55
                do_scroll_x: False
                do_scroll_y: True
                bar_width: dp(8)

                GridLayout:
                    id: admin_grid_inventory
                    cols: 1
                    spacing: dp(8)
                    padding: dp(4)
                    size_hint_y: None
                    height: self.minimum_height

            BoxLayout:
                size_hint_y: None
                height: dp(42)
                spacing: dp(6)

                TextInput:
                    id: purchase_filter_from
                    hint_text: "Van datum: 2026-05-01"
                    multiline: False
                    on_text: root.owner.refresh_purchase_history_from_filters() if root.owner else None

                TextInput:
                    id: purchase_filter_to
                    hint_text: "Tot datum: 2026-05-31"
                    multiline: False
                    on_text: root.owner.refresh_purchase_history_from_filters() if root.owner else None

                TextInput:
                    id: purchase_filter_text
                    hint_text: "Zoek in product of notitie"
                    multiline: False
                    on_text: root.owner.refresh_purchase_history_from_filters() if root.owner else None

                ToggleButton:
                    id: purchase_only_selected
                    text: "Alleen selectie"
                    size_hint_x: None
                    width: dp(130)
                    on_state: root.owner.refresh_purchase_history_from_filters() if root.owner else None

                Button:
                    text: "Filters wissen"
                    size_hint_x: None
                    width: dp(130)
                    on_release: root.owner.clear_purchase_history_filters() if root.owner else None

            ScrollView:
                size_hint_y: 0.45
                do_scroll_x: False
                do_scroll_y: True
                bar_width: dp(8)

                Label:
                    id: purchase_history_label
                    text: root.owner.purchase_history_text if root.owner else ""
                    halign: "left"
                    valign: "top"
                    text_size: self.width, None
                    size_hint_y: None
                    height: self.texture_size[1] + dp(12)

        ScrollView:
            size_hint_x: None
            width: dp(460)
            do_scroll_x: False
            do_scroll_y: True
            bar_width: dp(8)

            BoxLayout:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(8)
                padding: 0, 0, dp(10), 0

                Label:
                    text: root.owner.detail_title if root.owner else ""
                    size_hint_y: None
                    height: dp(24)
                    bold: True
                    halign: "left"
                    valign: "middle"
                    text_size: self.size

                Label:
                    text: root.owner.detail_text if root.owner else ""
                    halign: "left"
                    valign: "top"
                    text_size: self.width, None
                    size_hint_y: None
                    height: self.texture_size[1]

                Label:
                    text: "Voorraad aanpassen (na telling)"
                    size_hint_y: None
                    height: dp(24)
                    bold: True

                BoxLayout:
                    size_hint_y: None
                    height: dp(42)
                    spacing: dp(6)

                    TextInput:
                        id: stock_delta
                        hint_text: "Bijv. 5 of -3"
                        multiline: False
                        input_filter: "int"

                    Button:
                        text: "Pas voorraad aan"
                        on_release: root.owner.adjust_stock_from_input() if root.owner else None

                Label:
                    text: "Inkoop boeken"
                    size_hint_y: None
                    height: dp(24)
                    bold: True

                BoxLayout:
                    size_hint_y: None
                    height: dp(18)
                    spacing: dp(6)

                    Label:
                        text: "Aantal"
                        font_size: "12sp"
                        halign: "left"
                        text_size: self.size

                    Label:
                        text: "Kostprijs p/st"
                        font_size: "12sp"
                        halign: "left"
                        text_size: self.size

                    Label:
                        text: "Statiegeld p/st"
                        font_size: "12sp"
                        halign: "left"
                        text_size: self.size

                BoxLayout:
                    size_hint_y: None
                    height: dp(42)
                    spacing: dp(6)

                    TextInput:
                        id: purchase_quantity
                        hint_text: "Aantal"
                        multiline: False
                        input_filter: "int"

                    TextInput:
                        id: purchase_cost
                        hint_text: "Kostprijs per stuk"
                        multiline: False
                        input_filter: "float"

                    TextInput:
                        id: purchase_deposit
                        hint_text: "Statiegeld p/st"
                        multiline: False
                        input_filter: "float"

                TextInput:
                    id: purchase_date
                    hint_text: "Datum/tijd"
                    multiline: False
                    size_hint_y: None
                    height: dp(42)

                TextInput:
                    id: purchase_note
                    hint_text: "Notitie"
                    multiline: False
                    size_hint_y: None
                    height: dp(42)

                Button:
                    text: "Boek inkoop"
                    size_hint_y: None
                    height: dp(46)
                    bold: True
                    on_release: root.owner.register_purchase_from_input() if root.owner else None

                Label:
                    text: "Statiegeld terugontvangen (lege flessen/blikjes ingeleverd)"
                    size_hint_y: None
                    height: dp(24)
                    bold: True
                    halign: "left"
                    valign: "middle"
                    text_size: self.size

                BoxLayout:
                    size_hint_y: None
                    height: dp(42)
                    spacing: dp(6)

                    TextInput:
                        id: deposit_return_amount
                        hint_text: "Bedrag terug, bijv. 12,40"
                        multiline: False
                        input_filter: "float"

                    Button:
                        text: "Boek retour"
                        on_release: root.owner.register_deposit_return_from_input() if root.owner else None

                Label:
                    text: "Totaalbedrag van alle artikelen samen, los van het geselecteerde artikel. Datum en notitie hierboven gelden ook voor de retourboeking."
                    size_hint_y: None
                    height: dp(34)
                    font_size: "12sp"
                    color: 0.7, 0.7, 0.7, 1
                    halign: "left"
                    valign: "middle"
                    text_size: self.size


<AdminSyncSubScreen>:
    BoxLayout:
        orientation: "vertical"
        spacing: dp(10)
        padding: dp(12)

        Label:
            text: "Sync"
            bold: True
            size_hint_y: None
            height: dp(30)
            halign: "left"
            valign: "middle"
            text_size: self.size

        Label:
            text: "Openstaand: " + (root.owner.pending_sales_text if root.owner else "0") if app.is_tablet_mode() else "Openstaande verkopen: " + (root.owner.pending_sales_text if root.owner else "0")
            size_hint_y: None
            height: dp(26)
            halign: "left"
            valign: "middle"
            text_size: self.size

        Label:
            text: "Laatste export: " + (root.owner.last_sales_export_text if root.owner else "-") if app.is_tablet_mode() else "Laatste verkoopexport: " + (root.owner.last_sales_export_text if root.owner else "-")
            size_hint_y: None
            height: dp(26)
            halign: "left"
            valign: "middle"
            text_size: self.size

        Label:
            text: "Laatste update: " + (root.owner.last_catalog_import_text if root.owner else "-") if app.is_tablet_mode() else "Laatste update-import: " + (root.owner.last_catalog_import_text if root.owner else "-")
            size_hint_y: None
            height: dp(26)
            halign: "left"
            valign: "middle"
            text_size: self.size

        Button:
            text: "Verkopen exporteren"
            size_hint_y: None
            height: dp(46)
            on_release: root.owner.export_sales_and_share() if app.is_tablet_mode() and root.owner else (root.owner.export_sales_sync() if root.owner else None)
        
        Button:
            text: "Updates exporteren"
            size_hint_y: None
            opacity: 1 if app.is_windows_mode() else 0
            disabled: not app.is_windows_mode()
            height: dp(46) if app.is_windows_mode() else 0
            on_release: root.owner.export_catalog_sync() if root.owner else None

        Button:
            text: "Verkopen importeren"
            size_hint_y: None
            opacity: 1 if app.is_windows_mode() else 0
            disabled: not app.is_windows_mode()
            height: dp(46) if app.is_windows_mode() else 0
            on_release: root.owner.import_sales_from_tablet_sync() if root.owner else None

        Button:
            text: "Updates ophalen" if app.is_tablet_mode() else "Updates importeren"
            size_hint_y: None
            height: dp(46)
            on_release: root.owner.import_catalog_sync() if root.owner else None

        Button:
            text: "Sync-status verversen"
            size_hint_y: None
            height: dp(46)
            on_release: root.owner.refresh_sync_status_button() if root.owner else None

        Button:
            text: "Archive openen"
            size_hint_y: None
            opacity: 1 if app.is_windows_mode() else 0
            disabled: not app.is_windows_mode()
            height: dp(46) if app.is_windows_mode() else 0
            on_release: root.owner.open_sync_archive() if root.owner else None

        Button:
            text: "KassaSync map openen"
            size_hint_y: None
            opacity: 1 if app.is_windows_mode() else 0
            disabled: not app.is_windows_mode()
            height: dp(46) if app.is_windows_mode() else 0
            on_release: root.owner.open_kassasync_folder() if root.owner else None

        Button:
            text: "Admin-PIN wijzigen"
            size_hint_y: None
            opacity: 1 if app.is_windows_mode() else 0
            disabled: not app.is_windows_mode()
            height: dp(46) if app.is_windows_mode() else 0
            on_release: app.change_admin_pin()

        BoxLayout:
            size_hint_y: None
            spacing: dp(8)
            opacity: 1 if app.is_windows_mode() and not app.test_mode else 0
            disabled: not app.is_windows_mode() or app.test_mode
            height: dp(46) if app.is_windows_mode() and not app.test_mode else 0

            Button:
                text: "Testmodus: kassa op de pc"
                on_release: app.start_test_mode("windows")

            Button:
                text: "Testmodus: tabletweergave"
                on_release: app.start_test_mode("tablet")

        Button:
            text: "Testmodus stoppen (terug naar de echte kassa)"
            size_hint_y: None
            background_normal: ""
            background_color: 0.85, 0.15, 0.15, 1
            opacity: 1 if app.test_mode else 0
            disabled: not app.test_mode
            height: dp(46) if app.test_mode else 0
            on_release: app.stop_test_mode()

        Widget:

<ReportScreen>:
    name: "reports"

    BoxLayout:
        orientation: "vertical"
        spacing: dp(8)
        padding: dp(8)

        BoxLayout:
            size_hint_y: None
            height: dp(44)
            spacing: dp(8)

            Button:
                text: "Kassa"
                size_hint_x: None
                width: dp(120)
                on_release: app.show_pos()

            Button:
                text: "Admin"
                size_hint_x: None
                width: dp(120)
                on_release: app.show_admin()

            Button:
                text: "Rapporten"
                bold: True

            Button:
                text: "Vernieuwen"
                size_hint_x: None
                width: dp(140)
                on_release: root.generate_report()

        BoxLayout:
            size_hint_y: None
            height: dp(44)
            spacing: dp(8)

            Spinner:
                text: root.report_type
                values: root.report_types
                on_text: root.report_type = self.text
            
            TextInput:
                text: root.report_date_from
                hint_text: "Van datum: 2026-06-07"
                multiline: False
                on_text: root.report_date_from = self.text

            TextInput:
                text: root.report_date_to
                hint_text: "Tot datum: 2026-06-14"
                multiline: False
                on_text: root.report_date_to = self.text

            Button:
                text: "Genereer"
                size_hint_x: None
                width: dp(120)
                on_release: root.generate_report()

        BoxLayout:
            size_hint_y: None
            height: dp(44) if root.report_type in ("Vergelijking perioden", "Overzicht per maand/jaar") else 0
            opacity: 1 if root.report_type in ("Vergelijking perioden", "Overzicht per maand/jaar") else 0
            disabled: root.report_type not in ("Vergelijking perioden", "Overzicht per maand/jaar")
            spacing: dp(8)

            Label:
                text: "Indeling"
                size_hint_x: None
                width: dp(70)

            Spinner:
                text: root.group_by
                values: ["Artikel", "Categorie", "Totaal"]
                size_hint_x: None
                width: dp(130)
                on_text: root.group_by = self.text

            Label:
                text: "Waarde"
                size_hint_x: None
                width: dp(60) if root.report_type == "Overzicht per maand/jaar" else 0
                opacity: 1 if root.report_type == "Overzicht per maand/jaar" else 0

            Spinner:
                text: root.metric
                values: ["Omzet", "Aantal", "Winst"]
                size_hint_x: None
                width: dp(110) if root.report_type == "Overzicht per maand/jaar" else 0
                opacity: 1 if root.report_type == "Overzicht per maand/jaar" else 0
                disabled: root.report_type != "Overzicht per maand/jaar"
                on_text: root.metric = self.text

            Label:
                text: "Per"
                size_hint_x: None
                width: dp(36) if root.report_type == "Overzicht per maand/jaar" else 0
                opacity: 1 if root.report_type == "Overzicht per maand/jaar" else 0

            Spinner:
                text: root.interval
                values: ["Maand", "Jaar"]
                size_hint_x: None
                width: dp(100) if root.report_type == "Overzicht per maand/jaar" else 0
                opacity: 1 if root.report_type == "Overzicht per maand/jaar" else 0
                disabled: root.report_type != "Overzicht per maand/jaar"
                on_text: root.interval = self.text

            Label:
                text: "Periode B"
                size_hint_x: None
                width: dp(80) if root.report_type == "Vergelijking perioden" else 0
                opacity: 1 if root.report_type == "Vergelijking perioden" else 0

            TextInput:
                text: root.compare_date_from
                hint_text: "B van: 2025-07-01"
                multiline: False
                opacity: 1 if root.report_type == "Vergelijking perioden" else 0
                disabled: root.report_type != "Vergelijking perioden"
                on_text: root.compare_date_from = self.text

            TextInput:
                text: root.compare_date_to
                hint_text: "B tot: 2025-07-31"
                multiline: False
                opacity: 1 if root.report_type == "Vergelijking perioden" else 0
                disabled: root.report_type != "Vergelijking perioden"
                on_text: root.compare_date_to = self.text

            Widget:

        BoxLayout:
            size_hint_y: None
            height: dp(44)
            spacing: dp(8)

            Button:
                text: "Export CSV"
                size_hint_x: None
                width: dp(140)
                on_release: root.export_csv()

            Button:
                text: "Export PDF"
                size_hint_x: None
                width: dp(140)
                on_release: root.export_pdf()

            Widget:

            Label:
                text: "Pinkosten %"
                size_hint_x: None
                width: dp(100)
                halign: "right"
                valign: "middle"
                text_size: self.size

            TextInput:
                text: root.pin_fee_text
                multiline: False
                input_filter: "float"
                size_hint_x: None
                width: dp(80)
                on_text: root.pin_fee_text = self.text
                on_text_validate: root.save_pin_fee_pct(self.text)

        Label:
            text: root.status_text
            size_hint_y: None
            height: dp(24)
            halign: "left"
            valign: "middle"
            text_size: self.size

        Label:
            text: root.report_title_text
            size_hint_y: None
            height: dp(28)
            bold: True
            halign: "left"
            valign: "middle"
            text_size: self.size

        ScrollView:
            do_scroll_x: True
            do_scroll_y: True
            bar_width: dp(8)

            GridLayout:
                id: report_table
                cols: 1
                spacing: dp(2)
                padding: dp(2)
                size_hint: None, None
                width: max(self.minimum_width, dp(900))
                height: self.minimum_height

        Label:
            text: root.report_totals_text
            size_hint_y: None
            height: dp(72)
            halign: "left"
            valign: "top"
            text_size: self.size
"""

class POSRoot(ScreenManager):
    pass


class POSKivyApp(App):
    
    app_version = StringProperty(APP_VERSION)
    test_mode = BooleanProperty(IS_TEST_MODE)

    def build(self) -> ScreenManager:
        self.title = "Speelakker Kassa - TESTMODUS" if self.test_mode else "Speelakker Kassa"

        if not IS_ANDROID:
            REPORT_DIR.mkdir(parents=True, exist_ok=True)
            EXPORT_DIR.mkdir(parents=True, exist_ok=True)

        migrate_legacy_db_location()
        self.db = Database(get_db_file())
        set_settings_db(self.db)
        if self.is_windows_mode():
            self.db.ensure_windows_device_id()
        self._make_daily_backup()
        self._import_default_csv_if_needed()
        self.service = POSService(self.db)

        Builder.load_string(KV)

        manager = POSRoot()
        self.pos_screen = POSScreen(service=self.service)
        manager.add_widget(self.pos_screen)

        self.admin_screen = ProductsScreen(
            db=self.db,
            on_products_changed=self.pos_screen.refresh_products,
        )
        manager.add_widget(self.admin_screen)
        # Meldingen van admin-acties die vanaf het kassascherm starten (bijv. 'PIN
        # vergeten?' op de tablet) ook op het kassascherm tonen.
        self.admin_screen.bind(status_text=self._mirror_admin_status)

        if self.is_windows_mode():
            self.report_screen = ReportScreen(db=self.db)
            manager.add_widget(self.report_screen)

        self.root_manager = manager
        self.root_manager.current = "pos"
        return manager
    
    def is_windows_mode(self) -> bool:
        return APP_MODE == APP_MODE_WINDOWS

    def is_tablet_mode(self) -> bool:
        return APP_MODE == APP_MODE_TABLET
    
    def request_admin_access(self) -> None:
        if not self.db.has_admin_pin():
            info = (
                "Er is nog geen admin-PIN ingesteld. Kies een PIN van 4 tot 8 cijfers."
                if self.is_windows_mode()
                else "Er is nog geen admin-PIN op deze tablet. Kies een tijdelijke PIN. "
                "Na 'Updates ophalen' geldt automatisch de PIN van de Windows-computer."
            )
            popup = PinSetupPopup(title_text="Admin-PIN instellen", info_text=info)
            popup.on_success = self._open_admin_after_login
            popup.open()
            return

        popup = AdminPinPopup()
        popup.on_success = self._open_admin_after_login
        popup.open()

    def _mirror_admin_status(self, _screen, value: str) -> None:
        if getattr(self, "root_manager", None) is not None and self.root_manager.current == "pos":
            self.pos_screen.status_text = value

    def start_test_mode(self, view: str) -> None:
        """Herstart op een verse kopie van de echte database (Windows)."""
        if not self.is_windows_mode() or self.test_mode:
            return
        try:
            TEST_DB_FILE.parent.mkdir(parents=True, exist_ok=True)
            self.db.backup_to(TEST_DB_FILE)
        except Exception as exc:
            self.admin_screen.status_text = f"Testmodus starten mislukt: {exc}"
            return

        self._restart(
            {"KASSA_TEST": "1", "KASSA_DB": str(TEST_DB_FILE), "KASSA_MODE": view},
        )

    def stop_test_mode(self) -> None:
        if self.test_mode:
            self._restart({})

    def _restart(self, extra_env: dict[str, str]) -> None:
        import os
        import subprocess
        import sys

        env = {
            key: value
            for key, value in os.environ.items()
            if key not in ("KASSA_TEST", "KASSA_DB", "KASSA_MODE")
        }
        env.update(extra_env)
        try:
            subprocess.Popen([sys.executable, str(BASE_DIR / "main.py")], env=env, cwd=str(BASE_DIR))
        except Exception as exc:
            self.admin_screen.status_text = f"Herstarten mislukt: {exc}"
            return
        self.stop()

    def change_admin_pin(self) -> None:
        popup = PinSetupPopup(
            title_text="Admin-PIN wijzigen",
            info_text=(
                "Kies een nieuwe PIN van 4 tot 8 cijfers. De tablet krijgt deze PIN "
                "bij de volgende keer 'Updates exporteren' / 'Updates ophalen'."
            ),
        )
        popup.on_success = lambda: setattr(
            self.admin_screen, "status_text", "Admin-PIN gewijzigd. Exporteer updates voor de tablet."
        )
        popup.open()

    def _open_admin_after_login(self) -> None:
        self.admin_screen.show_products_tab()
        self.root_manager.current = "admin"
        
    def show_pos(self) -> None:
        self.root_manager.current = "pos"
        if hasattr(self, "pos_screen"):
            self.pos_screen.refresh_products()

    def import_sales_from_tablet_sync(
        self,
        file_path: Path | None = None,
    ) -> tuple[Path, int]:
        return import_sales_from_tablet_json(self.db, import_file=file_path)

    def show_admin(self) -> None:
        if self.is_tablet_mode():
            self.admin_screen.show_sync_tab()
        else:
            self.admin_screen.show_products_tab()
        self.root_manager.current = "admin"

    def show_reports(self) -> None:
        if not self.is_windows_mode():
            return
        self.report_screen.generate_report()
        self.root_manager.current = "reports"

    def export_catalog_sync(
        self,
        file_path: Path | None = None,
    ) -> Path:
        return export_catalog_updates_to_json(self.db, export_file=file_path)
    
    def export_sales_sync(
        self,
        file_path: Path | None = None,
    ) -> Path:
        return export_pending_sales_to_json(self.db, export_file=file_path)
    
    def import_catalog_sync(
        self,
        file_path: Path | None = None,
        move_to_archive: bool = True,
    ) -> tuple[Path, int]:
        return import_catalog_updates_from_json(
            self.db, import_file=file_path, move_to_archive=move_to_archive
        )

    def _import_default_csv_if_needed(self) -> None:
        if self.db.count_products() > 0 or not DEFAULT_CSV_FILE.exists():
            return
        self.db.import_products_from_csv(DEFAULT_CSV_FILE)

    def _make_daily_backup(self, keep: int = 14) -> None:
        """Eén reservekopie per dag; de oudste worden opgeruimd."""
        try:
            backup_dir = get_backup_dir()
            target = backup_dir / f"kassa_{datetime.now().strftime('%Y%m%d')}.db"
            if not target.exists():
                self.db.backup_to(target)

            backups = sorted(backup_dir.glob("kassa_????????.db"))
            for old_backup in backups[:-keep]:
                old_backup.unlink(missing_ok=True)
        except Exception as exc:
            # Een mislukte backup mag het opstarten van de kassa niet blokkeren.
            print(f"[backup] Mislukt: {exc}")

    def on_stop(self) -> None:
        self.db.close()


def main() -> None:
    POSKivyApp().run()


if __name__ == "__main__":
    main()