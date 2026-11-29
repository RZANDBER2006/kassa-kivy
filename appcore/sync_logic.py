# bestand: code/sync_logic.py
from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from app_config import (
    APP_MODE,
    APP_MODE_TABLET,
    get_sync_archive_dir,
    get_sync_export_dir,
    get_sync_import_dir,
)
from appcore.database import Database


class SalesImportResult(tuple):
    """(archived_path, imported_count) met extra tellers.

    Blijft een tuple van twee, zodat bestaande aanroepen `path, count = ...`
    gewoon blijven werken.
    """

    duplicates: int = 0
    conflicts: int = 0

    def __new__(cls, path: Path, imported: int, duplicates: int, conflicts: int):
        obj = super().__new__(cls, (path, imported))
        obj.duplicates = duplicates
        obj.conflicts = conflicts
        return obj


def export_pending_sales_to_json(
    db: Database,
    export_dir: Path | None = None,
    export_file: Path | None = None,
) -> Path:
    
    pending_sales = db.get_pending_sales_for_sync()
    if not pending_sales:
        raise ValueError("Er zijn geen openstaande verkopen om te exporteren.")

    device_id = db.get_setting("device_id", "tablet-onbekend")
    exported_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    default_file_name = f"sales_export_{device_id}_{timestamp}.json"

    if export_file is not None:
        file_path = Path(export_file)
        file_path.parent.mkdir(parents=True, exist_ok=True)
    else:
        target_dir = Path(export_dir) if export_dir else get_sync_export_dir()
        target_dir.mkdir(parents=True, exist_ok=True)
        file_path = target_dir / default_file_name

    payload: dict[str, Any] = {
        "export_type": "sales_sync",
        "schema_version": 1,
        "device_id": device_id,
        "exported_at": exported_at,
        "sales_count": len(pending_sales),
        "sales": pending_sales,
    }

    sync_run_id = db.create_sync_run(
        direction="export_sales",
        status="started",
        file_name=file_path.name,
        records_count=len(pending_sales),
    )

    try:
        with file_path.open("w", encoding="utf-8") as file:
            json.dump(payload, file, ensure_ascii=False, indent=2)

        db.set_setting("last_sales_export_at", exported_at)
        db.finish_sync_run(
            sync_run_id,
            status="success",
            message=f"Verkopen geëxporteerd naar {file_path.name}",
            records_count=len(pending_sales),
        )
    except Exception as exc:
        db.finish_sync_run(
            sync_run_id,
            status="error",
            message=str(exc),
            records_count=len(pending_sales),
        )
        raise

    return file_path


# bestand: code/sync_logic.py

def export_catalog_updates_to_json(
    db: Database,
    export_dir: Path | None = None,
    export_file: Path | None = None,
) -> Path:
    products = db.get_products_for_sync_export()
    if not products:
        raise ValueError("Er zijn geen producten om te exporteren.")

    exported_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    default_file_name = f"catalog_updates_{timestamp}.json"

    if export_file is not None:
        file_path = Path(export_file)
        file_path.parent.mkdir(parents=True, exist_ok=True)
    else:
        target_dir = Path(export_dir) if export_dir else get_sync_import_dir()
        target_dir.mkdir(parents=True, exist_ok=True)
        file_path = target_dir / default_file_name

    payload: dict[str, Any] = {
        "export_type": "catalog_sync",
        "schema_version": 2,
        "exported_at": exported_at,
        "products_count": len(products),
        "products": products,
        # Bevestiging voor de tablet: deze verkopen zijn op Windows binnen.
        # De tablet markeert ze als gesynchroniseerd en exporteert ze niet opnieuw.
        "synced_sale_uuids": db.get_all_sale_uuids(),
        # Hash van de admin-PIN (niet de PIN zelf); de tablet neemt deze over.
        "admin_pin_hash": db.get_admin_pin_hash(),
    }

    sync_run_id = db.create_sync_run(
        direction="export_catalog",
        status="started",
        file_name=file_path.name,
        records_count=len(products),
    )

    try:
        with file_path.open("w", encoding="utf-8") as file:
            json.dump(payload, file, ensure_ascii=False, indent=2)

        db.finish_sync_run(
            sync_run_id,
            status="success",
            message=f"Catalogus geëxporteerd naar {file_path.name}",
            records_count=len(products),
        )
    except Exception as exc:
        db.finish_sync_run(
            sync_run_id,
            status="error",
            message=str(exc),
            records_count=len(products),
        )
        raise

    return file_path


def _sha256_file(file_path: Path) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as file:
        for chunk in iter(lambda: file.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def import_sales_from_tablet_json(
    db: Database,
    import_dir: Path | None = None,
    archive_dir: Path | None = None,
    import_file: Path | None = None,
    deduct_stock: bool = True,
) -> SalesImportResult:
    if import_file is not None:
        file_path = Path(import_file)
        if not file_path.exists() or not file_path.is_file():
            raise ValueError("Gekozen verkoopbestand bestaat niet.")
        target_archive_dir = Path(archive_dir) if archive_dir else file_path.parent / "archief"
    else:
        source_dir = Path(import_dir) if import_dir else get_sync_export_dir()
        source_dir.mkdir(parents=True, exist_ok=True)

        json_files = sorted(source_dir.glob("*.json"))
        if not json_files:
            raise ValueError("Geen verkoopbestand gevonden in from_tablet.")
        file_path = json_files[0]
        target_archive_dir = Path(archive_dir) if archive_dir else get_sync_archive_dir()

    # Images-map onthouden.
    # Bij een gekozen bestand uit KassaSync/to_tablet wordt dit KassaSync/images.
    images_dir = file_path.parent.parent / "images"
    if images_dir.exists() and images_dir.is_dir():
        db.set_setting("last_images_dir", str(images_dir))

    target_archive_dir.mkdir(parents=True, exist_ok=True)

    file_hash = _sha256_file(file_path)

    if db.has_imported_file(file_path.name, file_hash):
        archived_path = target_archive_dir / file_path.name
        if archived_path.exists():
            archived_path = (
                target_archive_dir
                / f"{file_path.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}{file_path.suffix}"
            )
        shutil.move(str(file_path), str(archived_path))
        raise ValueError(
            f"Bestand was al geïmporteerd en is verplaatst naar archive: {archived_path.name}"
        )

    sync_run_id = db.create_sync_run(
        direction="import_sales_from_tablet",
        status="started",
        file_name=file_path.name,
    )

    try:
        with file_path.open("r", encoding="utf-8") as file:
            payload = json.load(file)

        if not isinstance(payload, dict):
            raise ValueError("Verkoopbestand heeft geen geldig JSON-object.")

        sales = payload.get("sales", [])
        if not isinstance(sales, list):
            raise ValueError("Verkoopbestand bevat geen geldige verkooplijst.")

        imported_count = 0
        duplicate_count = 0
        conflict_count = 0

        for sale_data in sales:
            if not isinstance(sale_data, dict):
                continue
            if not str(sale_data.get("uuid", "")).strip():
                continue

            result = db.import_synced_sale(sale_data, deduct_stock=deduct_stock)
            if result == "imported":
                imported_count += 1
            elif result == "conflict_imported":
                imported_count += 1
                conflict_count += 1
            else:
                duplicate_count += 1

        db.register_imported_file(file_path.name, file_hash, "sales_from_tablet")
        db.set_setting(
            "last_sales_import_at",
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )

        archived_path = target_archive_dir / file_path.name
        if archived_path.exists():
            archived_path = (
                target_archive_dir
                / f"{file_path.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}{file_path.suffix}"
            )
        shutil.move(str(file_path), str(archived_path))

        message = (
            f"Verkopen geïmporteerd uit {archived_path.name}: {imported_count} nieuw, "
            f"{duplicate_count} al bekend"
        )
        if conflict_count:
            message += (
                f", {conflict_count} met een dubbel verkoopnummer "
                "(wel geïmporteerd onder een eigen nummer)"
            )
        db.finish_sync_run(
            sync_run_id,
            status="success",
            message=message,
            records_count=imported_count,
        )
        return SalesImportResult(archived_path, imported_count, duplicate_count, conflict_count)

    except Exception as exc:
        db.finish_sync_run(
            sync_run_id,
            status="error",
            message=str(exc),
            records_count=0,
        )
        raise


def import_catalog_updates_from_json(
    db: Database,
    import_dir: Path | None = None,
    archive_dir: Path | None = None,
    import_file: Path | None = None,
    reconcile_pending_sales: bool | None = None,
    move_to_archive: bool = True,
) -> tuple[Path, int]:
    """Importeer een catalogus-update.

    move_to_archive=False gebruikt de tablet: die leest een tijdelijke kopie van
    het bestand op de Drive. Het origineel kan de app niet verplaatsen, dus het
    verplaatsen van de kopie zou alleen een misleidende melding opleveren.
    """
    if reconcile_pending_sales is None:
        reconcile_pending_sales = APP_MODE == APP_MODE_TABLET

    if import_file is not None:
        file_path = Path(import_file)
        if not file_path.exists() or not file_path.is_file():
            raise ValueError("Gekozen updatebestand bestaat niet.")
        target_archive_dir = Path(archive_dir) if archive_dir else file_path.parent / "archief"
    else:
        source_dir = Path(import_dir) if import_dir else get_sync_import_dir()
        source_dir.mkdir(parents=True, exist_ok=True)

        json_files = sorted(source_dir.glob("*.json"))
        if not json_files:
            raise ValueError("Geen updatebestand gevonden in to_tablet.")
        file_path = json_files[0]
        target_archive_dir = Path(archive_dir) if archive_dir else get_sync_archive_dir()

    if move_to_archive:
        target_archive_dir.mkdir(parents=True, exist_ok=True)

    file_hash = _sha256_file(file_path)

    if db.has_imported_file(file_path.name, file_hash):
        if not move_to_archive:
            imported_at = db.get_imported_file_date(file_path.name, file_hash)
            raise ValueError(
                f"Dit updatebestand is al ingelezen op {imported_at}. Er is niets veranderd. "
                "Wil je de nieuwste voorraad? Exporteer dan op Windows een nieuw updatebestand."
            )
        archived_path = target_archive_dir / file_path.name
        if archived_path.exists():
            archived_path = (
                target_archive_dir
                / f"{file_path.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}{file_path.suffix}"
            )
        shutil.move(str(file_path), str(archived_path))
        raise ValueError(
            f"Bestand was al geïmporteerd en is verplaatst naar archive: {archived_path.name}"
        )

    sync_run_id = db.create_sync_run(
        direction="import_catalog",
        status="started",
        file_name=file_path.name,
    )

    try:
        with file_path.open("r", encoding="utf-8") as file:
            payload = json.load(file)

        if not isinstance(payload, dict):
            raise ValueError("Updatebestand heeft geen geldig JSON-object.")

        products = payload.get("products", [])
        if not isinstance(products, list):
            raise ValueError("Updatebestand bevat geen geldige productlijst.")

        imported_count = 0
        for product_data in products:
            if not isinstance(product_data, dict):
                continue
            db.upsert_product_from_sync(product_data)
            imported_count += 1

        synced_sale_uuids = payload.get("synced_sale_uuids")
        if reconcile_pending_sales and isinstance(synced_sale_uuids, list):
            db.mark_sales_as_synced([str(value) for value in synced_sale_uuids])
            # De voorraad uit de catalogus kent alleen de verkopen die Windows al
            # heeft. Wat daarna op de tablet verkocht is, gaat er weer af.
            db.subtract_pending_sales_from_stock()

        admin_pin_hash = payload.get("admin_pin_hash")
        if reconcile_pending_sales and isinstance(admin_pin_hash, str) and admin_pin_hash:
            db.set_admin_pin_hash(admin_pin_hash)

        db.register_imported_file(file_path.name, file_hash, "catalog")
        db.set_setting(
            "last_catalog_import_at",
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )

        if move_to_archive:
            archived_path = target_archive_dir / file_path.name
            if archived_path.exists():
                archived_path = (
                    target_archive_dir
                    / f"{file_path.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}{file_path.suffix}"
                )
            shutil.move(str(file_path), str(archived_path))
        else:
            archived_path = file_path

        db.finish_sync_run(
            sync_run_id,
            status="success",
            message=f"Catalogus geïmporteerd uit {archived_path.name}",
            records_count=imported_count,
        )
        return archived_path, imported_count

    except Exception as exc:
        db.finish_sync_run(
            sync_run_id,
            status="error",
            message=str(exc),
            records_count=0,
        )
        raise