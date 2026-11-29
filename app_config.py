from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_MODE_TABLET = "tablet"
APP_MODE_WINDOWS = "windows"

APP_VERSION = "v0.5.2"

BASE_DIR = Path(__file__).resolve().parent
# DATA_DIR bevat de meegebouwde bestanden (logo, afbeeldingen, standaard-CSV).
# Op Android wordt deze map bij elke app-update gewist en opnieuw uitgepakt,
# dus de database staat daar NIET meer (zie get_db_file).
DATA_DIR = BASE_DIR / "data"
LEGACY_DB_FILE = DATA_DIR / "kassa.db"
DEFAULT_CSV_FILE = DATA_DIR / "articles.csv"
REPORT_DIR = DATA_DIR / "reports"
LOGO_FILE = DATA_DIR / "logo.png"
EXPORT_DIR = DATA_DIR / "exports"

KASSASYNC_DIR = BASE_DIR / "KassaSync"
SYNC_EXPORT_DIR = KASSASYNC_DIR / "from_tablet"
SYNC_IMPORT_DIR = KASSASYNC_DIR / "to_tablet"
SYNC_ARCHIVE_DIR = KASSASYNC_DIR / "archive"
SYNC_BACKUP_DIR = KASSASYNC_DIR / "backups"

VAT_RATE = 0.21
DEFAULT_PIN_FEE_PCT = 1.85

IS_ANDROID = "ANDROID_ARGUMENT" in os.environ

# Testmodus (Windows, via Admin > Sync): de app draait op een kopie van de database.
# KASSA_DB wijst dan naar die kopie, dus ook sync-mappen en backups blijven in data/test.
IS_TEST_MODE = os.environ.get("KASSA_TEST", "").strip() == "1"
TEST_DB_FILE = DATA_DIR / "test" / "kassa_test.db"

# Het artikel met deze naam is fooi: bedrag kiezen bij aantikken, apart in rapporten.
TIP_PRODUCT_NAME = "Fooi"
TIP_QUICK_AMOUNTS = (0.5, 1.0, 2.0, 5.0)


def is_tip_name(name: str) -> bool:
    return str(name or "").strip().lower() == TIP_PRODUCT_NAME.lower()


def get_app_mode() -> str:
    # Voor testen op de pc: KASSA_MODE=tablet toont de tabletweergave.
    forced_mode = os.environ.get("KASSA_MODE", "").strip().lower()
    if forced_mode in (APP_MODE_TABLET, APP_MODE_WINDOWS):
        return forced_mode
    if sys.platform.startswith("win"):
        return APP_MODE_WINDOWS
    return APP_MODE_TABLET


APP_MODE = get_app_mode()


def _android_files_dir() -> Path | None:
    """Persistente app-map op Android (blijft bewaard bij updates)."""
    try:
        from kivy.app import App

        app = App.get_running_app()
        if app is not None and app.user_data_dir:
            return Path(app.user_data_dir)
    except Exception:
        pass

    private_dir = os.environ.get("ANDROID_PRIVATE", "").strip()
    if private_dir:
        return Path(private_dir)
    return None


def get_db_file() -> Path:
    override = os.environ.get("KASSA_DB", "").strip()
    if override:
        return Path(override)

    if IS_ANDROID:
        files_dir = _android_files_dir()
        if files_dir is not None:
            return files_dir / "kassa.db"

    return LEGACY_DB_FILE


def migrate_legacy_db_location() -> None:
    """Kopieer een database van de oude plek (in de app-map) naar de nieuwe plek."""
    db_file = get_db_file()
    if db_file == LEGACY_DB_FILE or db_file.exists() or not LEGACY_DB_FILE.exists():
        return
    db_file.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(LEGACY_DB_FILE, db_file)


# Wordt gezet door de app na het openen van de database, zodat helpers
# hieronder geen eigen databaseverbinding hoeven te openen.
_settings_db = None
_images_dir_cache: Path | None = None


def set_settings_db(db) -> None:
    global _settings_db
    _settings_db = db
    clear_path_cache()


def clear_path_cache() -> None:
    global _images_dir_cache
    _images_dir_cache = None


def _get_setting(key: str) -> str:
    if _settings_db is None:
        return ""
    try:
        return str(_settings_db.get_setting(key, "") or "").strip()
    except Exception:
        return ""


def _test_dir() -> Path | None:
    """Bij een testdatabase (KASSA_DB) blijft alles naast die database."""
    override = os.environ.get("KASSA_DB", "").strip()
    return Path(override).parent if override else None


def get_kassasync_dir() -> Path:
    test_dir = _test_dir()
    if test_dir is not None:
        return test_dir / "KassaSync"

    if sys.platform.startswith("win"):
        last_dir = _get_setting("last_windows_export_dir")
        if last_dir:
            candidate = Path(last_dir)
            if candidate.exists() and candidate.is_dir():
                return candidate
        return KASSASYNC_DIR

    files_dir = _android_files_dir()
    if files_dir is not None:
        return files_dir / "KassaSync"

    return BASE_DIR / "KassaSync"


def get_sync_export_dir() -> Path:
    return get_kassasync_dir() / "from_tablet"


def get_sync_import_dir() -> Path:
    return get_kassasync_dir() / "to_tablet"


def get_sync_archive_dir() -> Path:
    return get_kassasync_dir() / "archive"


def get_sync_backup_dir() -> Path:
    return get_kassasync_dir() / "backups"


def get_backup_dir() -> Path:
    """Map voor automatische databasebackups.

    Windows: de map KassaSync/backups op de Drive (naast to_tablet), zodat er
    altijd een kopie buiten deze pc staat. Tablet: een map naast de database.
    """
    if _test_dir() is None and sys.platform.startswith("win"):
        export_dir = _get_setting("last_windows_export_dir")
        if export_dir:
            kassasync_dir = Path(export_dir).parent
            if kassasync_dir.exists() and kassasync_dir.is_dir():
                return kassasync_dir / "backups"

    return get_db_file().parent / "backups"


def get_images_dir() -> Path:
    global _images_dir_cache
    if _images_dir_cache is not None:
        return _images_dir_cache

    saved_dir = _get_setting("last_images_dir")
    if saved_dir:
        candidate = Path(saved_dir)
        if candidate.exists() and candidate.is_dir():
            _images_dir_cache = candidate
            return candidate

    image_dir = get_kassasync_dir() / "images"
    try:
        image_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    _images_dir_cache = image_dir
    return image_dir


def resolve_product_image_path(image_path: str) -> str:
    raw_path = image_path.strip()
    if not raw_path:
        return ""

    candidate = Path(raw_path)

    if candidate.is_absolute() and candidate.exists():
        return str(candidate)

    images_dir = get_images_dir()

    direct_in_images_dir = images_dir / candidate.name
    if direct_in_images_dir.exists():
        return str(direct_in_images_dir)

    relative_from_images_dir = images_dir / raw_path
    if relative_from_images_dir.exists():
        return str(relative_from_images_dir)

    kassasync_candidate = get_kassasync_dir() / candidate
    if kassasync_candidate.exists():
        return str(kassasync_candidate)

    base_candidate = BASE_DIR / candidate
    if base_candidate.exists():
        return str(base_candidate)

    data_candidate = DATA_DIR / candidate
    if data_candidate.exists():
        return str(data_candidate)

    return ""
