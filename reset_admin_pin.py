"""Admin-PIN vergeten? Dit script wist de PIN uit de Windows-database.

Start via 'PIN resetten.bat'. Daarna vraagt de kassa bij de volgende keer Admin
om een nieuwe PIN. Zet die daarna ook op de tablet: Updates exporteren op Windows,
en op de tablet in het PIN-venster op 'PIN vergeten?' tikken.
"""
from __future__ import annotations

import sys

from app_config import get_db_file
from appcore.database import Database


def main() -> int:
    db_file = get_db_file()
    if not db_file.exists():
        print(f"Database niet gevonden: {db_file}")
        return 1

    print(f"Database: {db_file}")
    answer = input("Admin-PIN wissen? Typ 'ja' om door te gaan: ").strip().lower()
    if answer != "ja":
        print("Niets gewijzigd.")
        return 0

    db = Database(db_file)
    try:
        db.clear_admin_pin()
    finally:
        db.close()

    print()
    print("De admin-PIN is gewist.")
    print("1. Start de kassa en klik op Admin: kies een nieuwe PIN.")
    print("2. Admin > Sync > Updates exporteren.")
    print("3. Tablet: tik op Admin, dan 'PIN vergeten?' en kies het nieuwe updatebestand.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
