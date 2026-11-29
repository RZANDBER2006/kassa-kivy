from __future__ import annotations

import os
import sys
from pathlib import Path

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from kivy.app import App
from kivy.clock import Clock
from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.gridlayout import GridLayout
from kivy.uix.screenmanager import Screen

from app_config import KASSASYNC_DIR, SYNC_ARCHIVE_DIR, clear_path_cache
from appcore.database import Database
from appcore.models import Product
from appcore.widgets import AdminRow

@dataclass(slots=True)
class ProductFormValues:
    name: str
    sku: str
    category: str
    description: str
    barcode: str
    image_path: str
    price_text: str
    cost_text: str
    deposit_text: str
    track_stock: bool
    tax_enabled: bool
    available_for_sale: bool

class AdminProductsSubScreen(Screen):
    # rebind=True: anders werken labels als "root.owner.detail_title" niet mee
    # wanneer owner na het opbouwen van het scherm wordt ingevuld.
    owner = ObjectProperty(None, rebind=True)


class ProductsScreen(Screen):
    status_text = StringProperty("Gereed.")
    detail_title = StringProperty("Details")
    detail_text = StringProperty("Selecteer een artikel.")
    purchase_history_text = StringProperty("Nog geen inkopen.")
    selected_product_id = NumericProperty(0)
    show_only_unavailable = BooleanProperty(False)
    show_only_low_stock = BooleanProperty(False)
    pending_sales_text = StringProperty("0")
    last_sales_export_text = StringProperty("-")
    last_catalog_import_text = StringProperty("-")
    admin_view = StringProperty("products")
    
    def _read_product_form_values(self) -> ProductFormValues:
        product_ids = self._products_ids()

        return ProductFormValues(
            name=product_ids.product_name_input.text.strip(),
            sku=product_ids.product_sku_input.text.strip(),
            category=product_ids.product_category_input.text.strip(),
            description=product_ids.product_description_input.text.strip(),
            barcode=product_ids.product_barcode_input.text.strip(),
            image_path=product_ids.product_image_path_input.text.strip(),
            price_text=product_ids.product_price_input.text,
            cost_text=product_ids.product_cost_input.text,
            deposit_text=product_ids.product_deposit_input.text,
            track_stock=product_ids.product_track_stock.state == "down",
            tax_enabled=product_ids.product_tax_enabled.state == "down",
            available_for_sale=product_ids.product_available_for_sale.state == "down",
        )

    def _build_product_payload_from_form_values(
        self,
        form_values: ProductFormValues,
    ) -> dict[str, Any]:
        if not form_values.name:
            raise ValueError("Naam is verplicht.")

        return {
            "name": form_values.name,
            "sku": form_values.sku,
            "category": form_values.category,
            "description": form_values.description,
            "price": self._parse_product_price(form_values.price_text, "Verkoopprijs"),
            "cost": self._parse_product_price(form_values.cost_text, "Kostprijs"),
            "deposit": self._parse_product_price(form_values.deposit_text, "Statiegeld"),
            "barcode": form_values.barcode,
            "image_path": form_values.image_path,
            "track_stock": form_values.track_stock,
            "tax_enabled": form_values.tax_enabled,
            "available_for_sale": form_values.available_for_sale,
        }
    
    def _product_form_payload(self) -> dict[str, Any]:
        form_values = self._read_product_form_values()
        return self._build_product_payload_from_form_values(form_values)
    
    def export_sales_and_share(self) -> None:
        app = App.get_running_app()
        if app is None:
            self.status_text = "App niet beschikbaar."
            return

        try:
            path = app.export_sales_sync()
        except ValueError as exc:
            self.status_text = str(exc)
            return
        except Exception as exc:
            self.status_text = f"Export mislukt: {exc}"
            return

        self.refresh_sync_status()

        if not sys.platform.startswith("android"):
            self.status_text = f"Verkopen geëxporteerd: {path}"
            return

        try:
            self._pending_export_path = str(path)
            self._open_android_export_picker(Path(path).name)
        except Exception as exc:
            self._pending_export_path = None
            self.status_text = f"Bestandskiezer starten mislukt: {exc}"
        
    def _open_android_export_picker(self, suggested_name: str) -> None:
        try:
            from android import activity
            from jnius import autoclass

            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Intent = autoclass("android.content.Intent")

            current_activity = PythonActivity.mActivity

            intent = Intent(Intent.ACTION_CREATE_DOCUMENT)
            intent.addCategory(Intent.CATEGORY_OPENABLE)
            intent.setType("application/json")
            intent.putExtra(Intent.EXTRA_TITLE, suggested_name)

            activity.unbind(on_activity_result=self._on_android_export_result)
            activity.bind(on_activity_result=self._on_android_export_result)

            current_activity.startActivityForResult(intent, self._android_export_request_code)
            self.status_text = "Kies waar je het exportbestand wilt opslaan."
        except Exception as exc:
            self._pending_export_path = None
            self.status_text = f"Bestandskiezer openen mislukt: {exc}"

    def _on_android_export_result(self, request_code: int, result_code: int, intent) -> None:
        if request_code != self._android_export_request_code:
            return

        try:
            from android import activity
            from jnius import autoclass

            activity.unbind(on_activity_result=self._on_android_export_result)

            Activity = autoclass("android.app.Activity")

            if result_code != Activity.RESULT_OK or intent is None:
                self._pending_export_path = None
                self.status_text = "Export opslaan geannuleerd."
                return

            uri = intent.getData()
            if uri is None:
                self._pending_export_path = None
                self.status_text = "Geen opslaglocatie ontvangen."
                return

            if not self._pending_export_path:
                self.status_text = "Tijdelijk exportbestand ontbreekt."
                return

            self._write_export_file_to_uri(self._pending_export_path, uri)
            self.status_text = "Verkopen opgeslagen."
        except Exception as exc:
            self.status_text = f"Export opslaan mislukt: {exc}"
        finally:
            self._pending_export_path = None

    def _write_export_file_to_uri(self, source_path: str, uri) -> None:
        from jnius import autoclass

        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        current_activity = PythonActivity.mActivity
        resolver = current_activity.getContentResolver()
        output_stream = resolver.openOutputStream(uri)

        if output_stream is None:
            raise ValueError("Kan gekozen opslaglocatie niet openen.")

        try:
            data = Path(source_path).read_bytes()
            output_stream.write(data)
            output_stream.flush()
        finally:
            output_stream.close()

    def __init__(self, db: Database, on_products_changed, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.db = db
        self.on_products_changed = on_products_changed
        self.search_text = ""
        self._android_export_request_code = 9911
        self._android_catalog_import_request_code = 9912
        self._pending_export_path: str | None = None
        self._pending_catalog_import_path: str | None = None
        Clock.schedule_once(lambda _dt: self.refresh_products(), 0)
        Clock.schedule_once(lambda _dt: self.refresh_sync_status(), 0)

    def on_kv_post(self, base_widget) -> None:
        self.ids.admin_content.get_screen("products").owner = self
        self.ids.admin_content.get_screen("inventory").owner = self
        self.ids.admin_content.get_screen("sync").owner = self

    def _products_ids(self):
        return self.ids.admin_content.get_screen("products").ids

    def _inventory_ids(self):
        return self.ids.admin_content.get_screen("inventory").ids

    def _sync_ids(self):
        return self.ids.admin_content.get_screen("sync").ids

    def _parse_purchase_datetime(self, raw: str) -> str:
        value = raw.strip()
        if not value:
            return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                parsed = datetime.strptime(value, fmt)
                if fmt == "%Y-%m-%d":
                    parsed = parsed.replace(hour=12, minute=0, second=0)
                return parsed.strftime("%Y-%m-%d %H:%M:%S")
            except ValueError:
                continue

        raise ValueError("Gebruik datumformaat YYYY-MM-DD of YYYY-MM-DD HH:MM.")

    def _parse_history_date_from(self, raw: str) -> str:
        value = raw.strip()
        if not value:
            return ""

        for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
            try:
                parsed = datetime.strptime(value, fmt)
                if fmt == "%Y-%m-%d":
                    parsed = parsed.replace(hour=0, minute=0, second=0)
                return parsed.strftime("%Y-%m-%d %H:%M:%S")
            except ValueError:
                continue

        raise ValueError("Gebruik voor 'Van datum' YYYY-MM-DD of YYYY-MM-DD HH:MM.")

    def _get_filtered_products(self) -> list[Product]:
        products = self.db.get_products(
            search=self.search_text,
            category="Alle",
            only_available_for_sale=False,
        )

        if self.show_only_unavailable:
            products = [product for product in products if not product.available_for_sale]

        if self.show_only_low_stock:
            products = [product for product in products if product.track_stock and product.stock <= 5]

        return products

    # bestand: appcore/screens/products_screen.py

    def _pick_windows_catalog_export_file(self) -> Path | None:
        from tkinter import Tk, filedialog

        initial_dir = self._get_last_windows_export_dir()
        default_name = datetime.now().strftime("updates_%Y%m%d_%H%M%S.json")

        picker_root = Tk()
        picker_root.withdraw()
        picker_root.attributes("-topmost", True)

        try:
            selected_file = filedialog.asksaveasfilename(
                title="Kies waar je updates wilt opslaan",
                initialdir=str(initial_dir),
                initialfile=default_name,
                defaultextension=".json",
                filetypes=[("JSON bestanden", "*.json"), ("Alle bestanden", "*.*")],
            )
        finally:
            picker_root.destroy()

        if not selected_file:
            return None

        selected_path = Path(selected_file)
        self.db.set_setting("last_windows_export_dir", str(selected_path.parent))
        return selected_path
    
    def _render_inventory_rows(self, products: list[Product]) -> None:
        inventory_ids = self._inventory_ids()
        inventory_grid: GridLayout = inventory_ids.admin_grid_inventory
        inventory_grid.clear_widgets()

        for product in products:
            row = self._build_admin_row(product)
            row.bind(on_release=lambda _widget, pid=product.id: self.select_product(pid))
            inventory_grid.add_widget(row)

    def _build_detail_text(self, product: Product) -> str:
        return (
            f"Categorie: {product.category or '-'}\n"
            f"SKU: {product.sku or '-'}\n"
            f"Prijs: € {product.price:.2f}\n"
            f"Kostprijs: € {product.cost:.2f}\n"
            f"Statiegeld: € {product.deposit:.2f}\n"
            f"Voorraad: {product.stock}\n"
            f"Beschikbaar: {'Ja' if product.available_for_sale else 'Nee'}\n"
            f"Voorraad bijhouden: {'Ja' if product.track_stock else 'Nee'}\n"
            f"Afbeelding: {product.image_path or '-'}"
        )

    def _update_inventory_selection_fields(self, product: Product) -> None:
        app = App.get_running_app()
        if not app or not app.is_windows_mode():
            return

        inventory_ids = self._inventory_ids()
        inventory_ids.purchase_cost.text = f"{product.cost:.2f}"
        inventory_ids.purchase_deposit.text = f"{product.deposit:.2f}"
        if not inventory_ids.purchase_date.text.strip():
            inventory_ids.purchase_date.text = datetime.now().strftime("%Y-%m-%d %H:%M")

    def _parse_history_date_to(self, raw: str) -> str:
        value = raw.strip()
        if not value:
            return ""

        for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
            try:
                parsed = datetime.strptime(value, fmt)
                if fmt == "%Y-%m-%d":
                    parsed = parsed.replace(hour=23, minute=59, second=59)
                return parsed.strftime("%Y-%m-%d %H:%M:%S")
            except ValueError:
                continue

        raise ValueError("Gebruik voor 'Tot datum' YYYY-MM-DD of YYYY-MM-DD HH:MM.")

    def refresh_purchase_history_from_filters(self, *args: Any) -> None:
        try:
            self._refresh_purchase_history()
            self.status_text = "Inkoophistorie ververst."
        except ValueError as exc:
            self.status_text = str(exc)

    def refresh_sync_status(self, *, show_message: bool = False) -> None:
        self.pending_sales_text = str(self.db.count_pending_sales_for_sync())
        self.last_sales_export_text = self.db.get_setting("last_sales_export_at", "-")
        self.last_catalog_import_text = self.db.get_setting("last_catalog_import_at", "-")

        if show_message:
            self.status_text = "Sync-status ververst."

    def _open_android_catalog_import_picker(self) -> None:
        try:
            from android import activity
            from jnius import autoclass

            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Intent = autoclass("android.content.Intent")

            current_activity = PythonActivity.mActivity
            intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
            intent.addCategory(Intent.CATEGORY_OPENABLE)
            intent.setType("application/json")

            activity.unbind(on_activity_result=self._on_android_catalog_import_result)
            activity.bind(on_activity_result=self._on_android_catalog_import_result)

            current_activity.startActivityForResult(intent, self._android_catalog_import_request_code)
            self.status_text = "Kies een updatebestand om te importeren."
        except Exception as exc:
            self.status_text = f"Bestandskiezer openen mislukt: {exc}"


    def _on_android_catalog_import_result(self, request_code: int, result_code: int, intent) -> None:
        if request_code != self._android_catalog_import_request_code:
            return

        try:
            from android import activity
            from jnius import autoclass

            activity.unbind(on_activity_result=self._on_android_catalog_import_result)

            Activity = autoclass("android.app.Activity")

            if result_code != Activity.RESULT_OK or intent is None:
                self.status_text = "Import geannuleerd."
                return

            uri = intent.getData()
            if uri is None:
                self.status_text = "Geen updatebestand ontvangen."
                return

            temp_path = self._copy_android_uri_to_temp_file(uri, "catalog_import.json")
            self._pending_catalog_import_path = str(temp_path)
            self.status_text = "Updatebestand gekozen, import wordt gestart..."

            Clock.schedule_once(self._perform_pending_catalog_import, 0)
        except Exception as exc:
            self.status_text = f"Import mislukt: {exc}"
    
    def _perform_pending_catalog_import(self, _dt: float) -> None:
        try:
            if not self._pending_catalog_import_path:
                self.status_text = "Tijdelijk updatebestand ontbreekt."
                return

            app = App.get_running_app()
            if app is None:
                self.status_text = "App niet beschikbaar."
                return

            _path, count = app.import_catalog_sync(
                file_path=Path(self._pending_catalog_import_path),
                move_to_archive=False,
            )
            self.refresh_products()
            self.on_products_changed()
            self.refresh_sync_status()
            self.status_text = f"Updates opgehaald: {count} artikelen en voorraad bijgewerkt."
        except ValueError as exc:
            self.status_text = str(exc)
        except Exception as exc:
            self.status_text = f"Import mislukt: {exc}"
        finally:
            if self._pending_catalog_import_path:
                try:
                    Path(self._pending_catalog_import_path).unlink(missing_ok=True)
                except Exception:
                    pass
            self._pending_catalog_import_path = None
        
    def _copy_android_uri_to_temp_file(self, uri, file_name: str) -> Path:
        from jnius import autoclass

        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        current_activity = PythonActivity.mActivity
        resolver = current_activity.getContentResolver()
        input_stream = resolver.openInputStream(uri)

        if input_stream is None:
            raise ValueError("Kan gekozen bestand niet openen.")

        temp_path = Path(current_activity.getCacheDir().getAbsolutePath()) / file_name

        try:
            data = bytearray()
            while True:
                value = input_stream.read()
                if value == -1:
                    break
                data.append(value)
            temp_path.write_bytes(bytes(data))
        finally:
            input_stream.close()

        return temp_path
    
    def refresh_sync_status_button(self) -> None:
        self.refresh_sync_status(show_message=True)

    def _open_windows_folder(
        self,
        folder_path,
        success_message: str,
        unsupported_message: str,
        error_prefix: str,
    ) -> None:
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(folder_path))
                self.status_text = success_message
                return
            self.status_text = unsupported_message
        except Exception as exc:
            self.status_text = f"{error_prefix}: {exc}"

    def open_sync_archive(self) -> None:
        archive_dir = self.db.get_setting("last_sales_import_dir", "").strip()
        if not archive_dir:
            archive_dir = self.db.get_setting("last_windows_export_dir", "").strip()

        target_dir = Path(archive_dir) / "archief" if archive_dir else SYNC_ARCHIVE_DIR

        self._open_windows_folder(
            target_dir,
            "Archive geopend.",
            "Archive openen is alleen beschikbaar op Windows.",
            "Archive openen mislukt",
        )

    def open_kassasync_folder(self) -> None:
        base_dir = self.db.get_setting("last_windows_export_dir", "").strip()
        if not base_dir:
            base_dir = self.db.get_setting("last_sales_import_dir", "").strip()

        target_dir = Path(base_dir) if base_dir else KASSASYNC_DIR

        self._open_windows_folder(
            target_dir,
            "KassaSync map geopend.",
            "KassaSync map openen is alleen beschikbaar op Windows.",
            "KassaSync map openen mislukt",
        )
            
    def _get_selected_product(self) -> Product | None:
        if not self.selected_product_id:
            self.status_text = "Selecteer eerst een artikel."
            return None

        product = self.db.get_product_by_id(int(self.selected_product_id))
        if product is None:
            self.status_text = "Artikel niet gevonden."
            return None
        return product

    def _parse_product_price(self, raw: str, field_name: str) -> float:
        value = raw.strip().replace(",", ".")
        if not value:
            return 0.0
        try:
            parsed = float(value)
        except ValueError as exc:
            raise ValueError(f"{field_name} is ongeldig.") from exc
        if parsed < 0:
            raise ValueError(f"{field_name} mag niet negatief zijn.")
        return parsed

    def _parse_product_stock(self, raw: str) -> int:
        value = raw.strip()
        if not value:
            return 0
        try:
            parsed = int(value)
        except ValueError as exc:
            raise ValueError("Voorraad is ongeldig.") from exc
        if parsed < 0:
            raise ValueError("Voorraad mag niet negatief zijn.")
        return parsed

    def _save_product(self, *, is_update: bool) -> None:
        product = self._get_selected_product() if is_update else None

        if is_update and product is None:
            self.status_text = "Selecteer eerst een artikel om bij te werken."
            return

        try:
            payload = self._product_form_payload()
            
            image_path = str(payload.get("image_path", "")).strip()
            if image_path:
                image_candidate = Path(image_path)
                if image_candidate.is_absolute() and image_candidate.exists():
                    self.db.set_setting("last_images_dir", str(image_candidate.parent))
                    clear_path_cache()

            if is_update:
                self.db.update_product_basic(
                    int(self.selected_product_id),
                    stock=product.stock,
                    **payload,
                )
                saved_product_id = int(self.selected_product_id)
                status_message = "Artikel bijgewerkt."
            else:
                saved_product_id = self.db.create_product(
                    stock=0,
                    **payload,
                )
                self.selected_product_id = saved_product_id
                status_message = "Nieuw artikel opgeslagen."

        except ValueError as exc:
            self.status_text = str(exc)
            return

        self.refresh_products()
        self.select_product(saved_product_id)
        self.on_products_changed()
        self.status_text = status_message

    def create_product_from_form(self) -> None:
        self._save_product(is_update=False)

    def update_selected_product_from_form(self) -> None:
        self._save_product(is_update=True)
        
    def toggle_sale_selected(self) -> None:
        product = self._get_selected_product()
        if product is None:
            return

        self.db.update_product_sale_status(product.id, not product.available_for_sale)
        self.select_product(product.id)
        self.on_products_changed()
        self.status_text = "Beschikbaarheid aangepast."
        
    def clear_purchase_history_filters(self) -> None:
        inventory_ids = self._inventory_ids()
        inventory_ids.purchase_filter_from.text = ""
        inventory_ids.purchase_filter_to.text = ""
        inventory_ids.purchase_filter_text.text = ""
        inventory_ids.purchase_only_selected.state = "normal"
        self._refresh_purchase_history()
        self.status_text = "Filters gewist."

    def _run_sync_action(self, action: str) -> None:
        app = App.get_running_app()
        if app is None:
            self.status_text = "App niet beschikbaar."
            return

        try:
            if action == "export_sales":
                export_file: Path | None = None

                if sys.platform.startswith("win"):
                    try:
                        export_file = self._pick_windows_sales_export_file()
                    except Exception as exc:
                        self.status_text = f"Bestandskiezer openen mislukt: {exc}"
                        return

                    if export_file is None:
                        self.status_text = "Export geannuleerd."
                        return

                path = app.export_sales_sync(file_path=export_file)
                self.refresh_sync_status()
                self.status_text = f"Verkopen geëxporteerd: {path}"
                return

            if action == "import_catalog":
                if sys.platform.startswith("android"):
                    self._open_android_catalog_import_picker()
                    return

                path, count = app.import_catalog_sync()
                self.refresh_products()
                self.on_products_changed()
                self.refresh_sync_status()
                self.status_text = f"Update geïmporteerd: {path.name} ({count} producten)"
                return

            if action == "export_catalog":
                export_file: Path | None = None

                if sys.platform.startswith("win"):
                    try:
                        export_file = self._pick_windows_catalog_export_file()
                    except Exception as exc:
                        self.status_text = f"Bestandskiezer openen mislukt: {exc}"
                        return

                    if export_file is None:
                        self.status_text = "Export geannuleerd."
                        return

                path = app.export_catalog_sync(file_path=export_file)
                self.refresh_sync_status()
                self.status_text = f"Updates geëxporteerd: {path}"
                return
            
            if action == "import_sales_from_tablet":
                selected_file: Path | None = None

                if sys.platform.startswith("win"):
                    try:
                        selected_file = self._pick_windows_sales_import_file()
                    except Exception as exc:
                        self.status_text = f"Bestandskiezer openen mislukt: {exc}"
                        return

                    if selected_file is None:
                        self.status_text = "Import geannuleerd."
                        return

                result = app.import_sales_from_tablet_sync(file_path=selected_file)
                path, count = result
                self.refresh_products()
                self.on_products_changed()
                self.refresh_sync_status()
                message = (
                    f"Verkopen geïmporteerd: {path.name} ({count} nieuw, "
                    f"{getattr(result, 'duplicates', 0)} al bekend, voorraad bijgewerkt)"
                )
                conflicts = getattr(result, "conflicts", 0)
                if conflicts:
                    message += f" - LET OP: {conflicts} met dubbel verkoopnummer, apart opgeslagen"
                self.status_text = message
                return

            self.status_text = "Onbekende sync-actie."
        except ValueError as exc:
            self.status_text = str(exc)
        except Exception as exc:
            action_label = {
                "export_sales": "Export",
                "export_catalog": "Update-export",
                "import_catalog": "Import",
                "import_sales_from_tablet": "Verkoopimport",
            }.get(action, "Sync")
            self.status_text = f"{action_label} mislukt: {exc}"

    def export_catalog_sync(self) -> None:
        self._run_sync_action("export_catalog")    
    
    def _get_last_sales_import_dir(self) -> Path:
        saved_dir = self.db.get_setting("last_sales_import_dir", "").strip()
        if saved_dir:
            saved_path = Path(saved_dir)
            if saved_path.exists() and saved_path.is_dir():
                return saved_path
        return Path.home()

    def _get_last_images_dir(self) -> Path:
        saved_dir = self.db.get_setting("last_images_dir", "").strip()
        if saved_dir:
            saved_path = Path(saved_dir)
            if saved_path.exists() and saved_path.is_dir():
                return saved_path
        return Path.home()

    def _pick_windows_product_image_file(self) -> None:
        if not sys.platform.startswith("win"):
            self.status_text = "Afbeelding kiezen is alleen beschikbaar op Windows."
            return

        from tkinter import Tk, filedialog

        initial_dir = self._get_last_images_dir()

        picker_root = Tk()
        picker_root.withdraw()
        picker_root.attributes("-topmost", True)

        try:
            selected_file = filedialog.askopenfilename(
                title="Kies artikelafbeelding",
                initialdir=str(initial_dir),
                filetypes=[
                    ("Afbeeldingen", "*.png;*.jpg;*.jpeg;*.webp;*.bmp"),
                    ("PNG", "*.png"),
                    ("JPEG", "*.jpg;*.jpeg"),
                    ("Alle bestanden", "*.*"),
                ],
            )
        finally:
            picker_root.destroy()

        if not selected_file:
            self.status_text = "Afbeelding kiezen geannuleerd."
            return

        selected_path = Path(selected_file)
        self.db.set_setting("last_images_dir", str(selected_path.parent))
        clear_path_cache()

        image_path_value = f"images/{selected_path.name}"

        product_ids = self._products_ids()
        product_ids.product_image_path_input.text = image_path_value
        self.status_text = f"Afbeelding gekozen: {selected_path.name}"
        
    def pick_product_image(self) -> None:
        try:
            self._pick_windows_product_image_file()
        except Exception as exc:
            self.status_text = f"Afbeelding kiezen mislukt: {exc}"
    
    def _pick_windows_sales_import_file(self) -> Path | None:
        from tkinter import Tk, filedialog

        initial_dir = self._get_last_sales_import_dir()

        picker_root = Tk()
        picker_root.withdraw()
        picker_root.attributes("-topmost", True)

        try:
            selected_file = filedialog.askopenfilename(
                title="Kies verkoopbestand van tablet",
                initialdir=str(initial_dir),
                filetypes=[("JSON bestanden", "*.json"), ("Alle bestanden", "*.*")],
            )
        finally:
            picker_root.destroy()

        if not selected_file:
            return None

        selected_path = Path(selected_file)
        self.db.set_setting("last_sales_import_dir", str(selected_path.parent))
        return selected_path
    
    def _get_last_windows_export_dir(self) -> Path:
        saved_dir = self.db.get_setting("last_windows_export_dir", "").strip()
        if saved_dir:
            saved_path = Path(saved_dir)
            if saved_path.exists() and saved_path.is_dir():
                return saved_path
        return Path.home()


    def _pick_windows_sales_export_file(self) -> Path | None:
        from tkinter import Tk, filedialog

        initial_dir = self._get_last_windows_export_dir()
        default_name = datetime.now().strftime("verkopen_%Y%m%d_%H%M%S.json")

        picker_root = Tk()
        picker_root.withdraw()
        picker_root.attributes("-topmost", True)

        try:
            selected_file = filedialog.asksaveasfilename(
                title="Kies waar je verkopen wilt opslaan",
                initialdir=str(initial_dir),
                initialfile=default_name,
                defaultextension=".json",
                filetypes=[("JSON bestanden", "*.json"), ("Alle bestanden", "*.*")],
            )
        finally:
            picker_root.destroy()

        if not selected_file:
            return None

        selected_path = Path(selected_file)
        self.db.set_setting("last_windows_export_dir", str(selected_path.parent))
        return selected_path
            
    def import_sales_from_tablet_sync(self) -> None:
        self._run_sync_action("import_sales_from_tablet")
    
    def export_sales_sync(self) -> None:
        self._run_sync_action("export_sales")

    def import_catalog_sync(self) -> None:
        self._run_sync_action("import_catalog")
        
    def _refresh_purchase_history(self) -> None:
        inventory_ids = self._inventory_ids()

        date_from = self._parse_history_date_from(inventory_ids.purchase_filter_from.text)
        date_to = self._parse_history_date_to(inventory_ids.purchase_filter_to.text)
        search_text = inventory_ids.purchase_filter_text.text.strip()
        only_selected = inventory_ids.purchase_only_selected.state == "down"
        product_id = int(self.selected_product_id) if only_selected and self.selected_product_id else None

        rows = self.db.get_stock_movements(
            limit=100,
            search_text=search_text,
            date_from=date_from,
            date_to=date_to,
            product_id=product_id,
        )

        if not rows:
            self.purchase_history_text = "Geen inkopen gevonden."
            return

        lines: list[str] = []
        total_qty = 0
        total_value = 0.0
        total_deposit = 0.0

        for row in rows:
            qty = int(row["quantity"])
            unit_cost = float(row["unit_cost"])
            deposit_per_unit = float(row["deposit_per_unit"] or 0)
            line_total = qty * unit_cost
            total_qty += qty
            total_value += line_total
            total_deposit += qty * deposit_per_unit

            deposit_text = (
                f" | statiegeld € {qty * deposit_per_unit:.2f}" if deposit_per_unit else ""
            )
            lines.append(
                f"{row['created_at']} | {row['product_name']} | +{qty} | € {unit_cost:.2f} | totaal € {line_total:.2f}{deposit_text}"
            )
            if str(row["note"] or "").strip():
                lines.append(f"  {row['note']}")

        lines.append("")
        lines.append(f"Totaal aantal: {total_qty}")
        lines.append(f"Totaal inkoopwaarde: € {total_value:.2f}")
        if total_deposit:
            lines.append(f"Totaal statiegeld betaald: € {total_deposit:.2f}")

        returns = self.db.get_deposit_returns(limit=10)
        if returns:
            lines.append("")
            lines.append("Laatste statiegeld retour:")
            for row in returns:
                note = f" | {row['note']}" if str(row["note"] or "").strip() else ""
                lines.append(f"{row['created_at']} | € {float(row['amount']):.2f}{note}")

        self.purchase_history_text = "\n".join(lines)

    def _show_admin_tab(self, tab_name: str) -> None:
        app = App.get_running_app()

        # Op de tablet is Admin alleen voor syncen (vrijwilligers mogen geen
        # artikelen wijzigen). Elk ander tabblad wordt daar Sync.
        if app and app.is_tablet_mode():
            tab_name = "sync"

        if tab_name == "inventory" and app and not app.is_windows_mode():
            return

        self.admin_view = tab_name
        self.ids.admin_content.current = tab_name
            
    def show_products_tab(self) -> None:
        self._show_admin_tab("products")

    def show_inventory_tab(self) -> None:
        self._show_admin_tab("inventory")

    def show_sync_tab(self) -> None:
        self._show_admin_tab("sync")
            
    def _set_filter_state(self, *, unavailable: bool | None = None, low_stock: bool | None = None) -> None:
        if unavailable is not None:
            self.show_only_unavailable = unavailable
        if low_stock is not None:
            self.show_only_low_stock = low_stock
        self.refresh_products()

    def toggle_unavailable_filter(self, state: str) -> None:
        self._set_filter_state(unavailable=state == "down")

    def toggle_low_stock_filter(self, state: str) -> None:
        self._set_filter_state(low_stock=state == "down")

    def on_search_text(self, value: str) -> None:
        self.search_text = value.strip()
        self.refresh_products()

    def refresh_products(self) -> None:
        self._render_product_rows()
        self.refresh_sync_status()

        app = App.get_running_app()
        is_windows = bool(app and app.is_windows_mode())

        if is_windows:
            inventory_ids = self._inventory_ids()
            inventory_grid: GridLayout = inventory_ids.admin_grid_inventory
            inventory_grid.clear_widgets()

            products = self.db.get_products(
                search=self.search_text,
                category="Alle",
                only_available_for_sale=False,
            )

            if self.show_only_unavailable:
                products = [product for product in products if not product.available_for_sale]

            if self.show_only_low_stock:
                products = [product for product in products if product.track_stock and product.stock <= 5]

            for product in products:
                row = self._build_admin_row(product)
                row.bind(on_release=lambda _widget, pid=product.id: self.select_product(pid))
                inventory_grid.add_widget(row)

            if "purchase_filter_from" in inventory_ids:
                self._refresh_purchase_history()

        product_ids = self._products_ids()
        self.status_text = f"{len(product_ids.admin_grid.children)} artikelen geladen."
    
    def _render_product_rows(self) -> None:
        product_ids = self._products_ids()
        grid: GridLayout = product_ids.admin_grid
        grid.clear_widgets()

        products = self.db.get_products(
            search=self.search_text,
            category="Alle",
            only_available_for_sale=False,
        )

        if self.show_only_unavailable:
            products = [product for product in products if not product.available_for_sale]

        if self.show_only_low_stock:
            products = [product for product in products if product.track_stock and product.stock <= 5]

        for product in products:
            row = self._build_admin_row(product)
            row.bind(on_release=lambda _widget, pid=product.id: self.select_product(pid))
            grid.add_widget(row)

    def _build_admin_row(self, product: Product):
        return AdminRow(
            product_id=product.id,
            name=product.name if product.available_for_sale else f"[UIT] {product.name}",
            sku_text=product.sku or "-",
            category=product.category or "-",
            stock_text=str(product.stock),
            price_text=f"€ {product.price:.2f}",
            sale_text="Ja" if product.available_for_sale else "Nee",
            selected=self.selected_product_id == product.id,
            is_available=product.available_for_sale,
            is_low_stock=product.track_stock and product.stock <= 5,
        )

    def _set_empty_product_details(self) -> None:
        self.detail_title = "Details"
        self.detail_text = "Artikel niet gevonden."

    def _apply_product_details(self, product: Product) -> None:
        self.detail_title = product.name
        self.detail_text = self._build_detail_text(product)

    def _fill_product_selection_fields(self, product: Product) -> None:
        product_ids = self._products_ids()
        product_ids.product_image_path_input.text = product.image_path or ""
        self.load_product_into_form(product)
        self._update_inventory_selection_fields(product)

    def _after_product_selected(self) -> None:
        self.refresh_products()

        app = App.get_running_app()
        if app and app.is_windows_mode():
            self.refresh_purchase_history_from_filters()

    def select_product(self, product_id: int) -> None:
        self.selected_product_id = product_id
        product = self.db.get_product_by_id(product_id)

        if product is None:
            self._set_empty_product_details()
            return

        self._apply_product_details(product)
        self._fill_product_selection_fields(product)
        self._after_product_selected()
    def register_deposit_return_from_input(self) -> None:
        inventory_ids = self._inventory_ids()
        amount_raw = inventory_ids.deposit_return_amount.text.strip().replace(",", ".")
        if not amount_raw:
            self.status_text = "Voer het teruggekregen statiegeldbedrag in."
            return
        try:
            amount = float(amount_raw)
        except ValueError:
            self.status_text = "Bedrag statiegeld is ongeldig."
            return

        try:
            created_at = self._parse_purchase_datetime(inventory_ids.purchase_date.text)
            self.db.register_deposit_return(
                amount=amount,
                created_at=created_at,
                note=inventory_ids.purchase_note.text.strip(),
            )
        except ValueError as exc:
            self.status_text = str(exc)
            return

        inventory_ids.deposit_return_amount.text = ""
        inventory_ids.purchase_note.text = ""
        self._refresh_purchase_history()
        self.status_text = f"Statiegeld retour geboekt: € {amount:.2f}"

    def adjust_stock_from_input(self) -> None:
        product = self._get_selected_product()
        if product is None:
            return

        inventory_ids = self._inventory_ids()
        raw = inventory_ids.stock_delta.text.strip()
        if not raw:
            self.status_text = "Voer een voorraadwijziging in."
            return

        try:
            delta = int(raw)
        except ValueError:
            self.status_text = "Ongeldige voorraadwijziging."
            return

        self.db.adjust_stock(product.id, delta)
        inventory_ids.stock_delta.text = ""
        self.select_product(product.id)
        self.on_products_changed()
        self.status_text = "Voorraad aangepast."

    def register_purchase_from_input(self) -> None:
        product = self._get_selected_product()
        if product is None:
            return

        inventory_ids = self._inventory_ids()
        quantity_raw = inventory_ids.purchase_quantity.text.strip()
        cost_raw = inventory_ids.purchase_cost.text.strip().replace(",", ".")
        deposit_raw = inventory_ids.purchase_deposit.text.strip().replace(",", ".")
        date_raw = inventory_ids.purchase_date.text.strip()
        note = inventory_ids.purchase_note.text.strip()

        if not quantity_raw:
            self.status_text = "Voer een inkoopaantal in."
            return
        if not cost_raw:
            self.status_text = "Voer een kostprijs in."
            return

        try:
            quantity = int(quantity_raw)
        except ValueError:
            self.status_text = "Aantal is ongeldig."
            return

        try:
            unit_cost = float(cost_raw)
        except ValueError:
            self.status_text = "Kostprijs is ongeldig."
            return

        if quantity <= 0:
            self.status_text = "Aantal moet groter zijn dan 0."
            return

        if unit_cost < 0:
            self.status_text = "Kostprijs mag niet negatief zijn."
            return

        try:
            deposit_per_unit = float(deposit_raw) if deposit_raw else 0.0
        except ValueError:
            self.status_text = "Statiegeld is ongeldig."
            return
        if deposit_per_unit < 0:
            self.status_text = "Statiegeld mag niet negatief zijn."
            return

        try:
            created_at = self._parse_purchase_datetime(date_raw)
        except ValueError as exc:
            self.status_text = str(exc)
            return

        try:
            self.db.register_purchase(
                product_id=product.id,
                quantity=quantity,
                unit_cost=unit_cost,
                note=note,
                created_at=created_at,
                deposit_per_unit=deposit_per_unit,
            )
        except ValueError as exc:
            self.status_text = str(exc)
            return

        inventory_ids.purchase_quantity.text = ""
        inventory_ids.purchase_note.text = ""
        self.select_product(product.id)
        self._refresh_purchase_history()
        self.on_products_changed()
        self.status_text = "Inkoop geboekt."

    def _set_toggle_states(
        self,
        *,
        track_stock: bool,
        tax_enabled: bool,
        available_for_sale: bool,
    ) -> None:
        product_ids = self._products_ids()
        product_ids.product_track_stock.state = "down" if track_stock else "normal"
        product_ids.product_tax_enabled.state = "down" if tax_enabled else "normal"
        product_ids.product_available_for_sale.state = "down" if available_for_sale else "normal"

    def clear_product_form(self) -> None:
        product_ids = self._products_ids()

        product_ids.product_name_input.text = ""
        product_ids.product_sku_input.text = ""
        product_ids.product_category_input.text = ""
        product_ids.product_description_input.text = ""
        product_ids.product_price_input.text = ""
        product_ids.product_cost_input.text = ""
        product_ids.product_barcode_input.text = ""
        product_ids.product_deposit_input.text = ""
        product_ids.product_image_path_input.text = ""

        self._set_toggle_states(
            track_stock=True,
            tax_enabled=True,
            available_for_sale=True,
        )
        self.status_text = "Formulier leeggemaakt."

    def load_product_into_form(self, product: Product) -> None:
        product_ids = self._products_ids()

        product_ids.product_name_input.text = product.name
        product_ids.product_sku_input.text = product.sku or ""
        product_ids.product_category_input.text = product.category or ""
        product_ids.product_description_input.text = product.description or ""
        product_ids.product_price_input.text = f"{product.price:.2f}"
        product_ids.product_cost_input.text = f"{product.cost:.2f}"
        product_ids.product_barcode_input.text = product.barcode or ""
        product_ids.product_deposit_input.text = f"{product.deposit:.2f}" if product.deposit else ""
        product_ids.product_image_path_input.text = product.image_path or ""

        self._set_toggle_states(
            track_stock=product.track_stock,
            tax_enabled=product.tax_enabled,
            available_for_sale=product.available_for_sale,
        )