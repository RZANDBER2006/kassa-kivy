from __future__ import annotations

import sys
from pathlib import Path

APP_MODE_TABLET = "tablet"
APP_MODE_WINDOWS = "windows"

APP_VERSION = "v0.4.2"

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_FILE = DATA_DIR / "kassa.db"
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
ADMIN_PIN = "543200"


def get_app_mode() -> str:
    if sys.platform.startswith("win"):
        return APP_MODE_WINDOWS
    return APP_MODE_TABLET


APP_MODE = get_app_mode()


def get_kassasync_dir() -> Path:
    if sys.platform.startswith("win"):
        try:
            from appcore.database import Database

            db_path = DB_FILE
            if db_path.exists():
                db = Database(db_path)
                try:
                    last_dir = db.get_setting("last_windows_export_dir", "").strip()
                    if last_dir:
                        candidate = Path(last_dir)
                        if candidate.exists() and candidate.is_dir():
                            return candidate
                finally:
                    db.close()
        except Exception:
            pass

        return KASSASYNC_DIR

    try:
        from kivy.app import App

        app = App.get_running_app()
        if app is not None and app.user_data_dir:
            return Path(app.user_data_dir) / "KassaSync"
    except Exception:
        pass

    return BASE_DIR / "KassaSync"

def get_sync_export_dir() -> Path:
    return get_kassasync_dir() / "from_tablet"


def get_sync_import_dir() -> Path:
    return get_kassasync_dir() / "to_tablet"


def get_sync_archive_dir() -> Path:
    return get_kassasync_dir() / "archive"


def get_sync_backup_dir() -> Path:
    return get_kassasync_dir() / "backups"


def get_images_dir() -> Path:
    try:
        from appcore.database import Database

        if DB_FILE.exists():
            db = Database(DB_FILE)
            try:
                saved_dir = db.get_setting("last_images_dir", "").strip()
                if saved_dir:
                    candidate = Path(saved_dir)
                    if candidate.exists() and candidate.is_dir():
                        return candidate
            finally:
                db.close()
    except Exception:
        pass

    image_dir = get_kassasync_dir() / "images"
    image_dir.mkdir(parents=True, exist_ok=True)
    return image_dir

def resolve_product_image_path(image_path: str) -> str:
    raw_path = image_path.strip()
    if not raw_path:
        print("IMAGE DEBUG: empty image_path")
        return ""

    print(f"IMAGE DEBUG raw_path = {raw_path}")

    candidate = Path(raw_path)

    if candidate.is_absolute():
        print(f"IMAGE DEBUG absolute candidate = {candidate}")
        if candidate.exists():
            print(f"IMAGE DEBUG FOUND absolute = {candidate}")
            return str(candidate)

    images_dir = get_images_dir()
    print(f"IMAGE DEBUG images_dir = {images_dir}")

    direct_in_images_dir = images_dir / candidate.name
    print(f"IMAGE DEBUG direct = {direct_in_images_dir}")
    if direct_in_images_dir.exists():
        print(f"IMAGE DEBUG FOUND direct = {direct_in_images_dir}")
        return str(direct_in_images_dir)

    relative_from_images_dir = images_dir / raw_path
    print(f"IMAGE DEBUG relative = {relative_from_images_dir}")
    if relative_from_images_dir.exists():
        print(f"IMAGE DEBUG FOUND relative = {relative_from_images_dir}")
        return str(relative_from_images_dir)

    kassasync_candidate = get_kassasync_dir() / candidate
    print(f"IMAGE DEBUG kassasync = {kassasync_candidate}")
    if kassasync_candidate.exists():
        print(f"IMAGE DEBUG FOUND kassasync = {kassasync_candidate}")
        return str(kassasync_candidate)

    base_candidate = BASE_DIR / candidate
    print(f"IMAGE DEBUG base = {base_candidate}")
    if base_candidate.exists():
        print(f"IMAGE DEBUG FOUND base = {base_candidate}")
        return str(base_candidate)

    data_candidate = DATA_DIR / candidate
    print(f"IMAGE DEBUG data = {data_candidate}")
    if data_candidate.exists():
        print(f"IMAGE DEBUG FOUND data = {data_candidate}")
        return str(data_candidate)

    print(f"IMAGE DEBUG NOT FOUND = {raw_path}")
    return ""