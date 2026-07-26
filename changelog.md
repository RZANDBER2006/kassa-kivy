# v0.4.5

- Nieuw winst/marge rapport
- Maandoverzicht toegevoegd
- PDF-export verbeterd
- Betalingssamenvatting toegevoegd
- Diverse bugfixes

## v0.4.4 - 14-06-2026

### Nieuw

- Artikelafbeeldingen staan in build map kassa_kivy/data/images

### Nieuw

- Onderzoek/debug toegevoegd voor artikelafbeeldingen op Android/tablet.

### Verbeterd

- Images-map wordt nu ook op Android/tablet gelezen via `last_images_dir`.
- Catalogusimport onthoudt de bijbehorende `KassaSync/images` map.
- KassaSync-mapstructuur vereenvoudigd:
  - `KassaSync/to_tablet`
  - `KassaSync/from_tablet`
  - `KassaSync/images`

### Opgeloste problemen

- Voorbereiding gemaakt om nieuwe artikelafbeeldingen op de tablet correct te laden.

### Bekende punten

- Rocket en Coca Cola Zero worden nog getest op de tablet.
- Debugcode voor image-paden is tijdelijk en kan later weer verwijderd worden.

Changelog
v0.4.2 - 14-06-2026
Nieuw
Rapportages werken nu met een vrije datumperiode.
Van datum en tot datum toegevoegd aan rapporten.
Verkooprapport per artikel op basis van datumrange.
Inkooprapport op basis van datumrange.
Winst/Marge rapport op basis van datumrange.
PDF-export aangepast voor datumranges.
Verbeterd

Uitgebreide samenvatting toegevoegd aan Winst/Marge rapport:

Totaal omzet
Totaal inkoop verkochte artikelen
Totaal geboekte inkoop
Nog niet verkochte inkoop / voorraadverschil
Totale winst
Totale marge
Opgeloste problemen
PDF-export hersteld na omzetting van maand/jaar naar datumranges.
Voorraadrapport PDF-export hersteld.
Diverse fouten opgelost in rapportgeneratie.
Bekende punten
Nieuwe artikelafbeeldingen worden op Android/tablet nog niet altijd weergegeven.
Onderzoek loopt naar het gebruik van de Google Drive images-map op Android.

v0.4.1
Nieuw
Eerste productieversie gebruikt op De Speelakker.
Verkoopregistratie.
Voorraadbeheer.
Synchronisatie tussen tablet en Windows.
PDF- en CSV-rapportages.
Fooi-artikel toegevoegd.
Handleiding voor vrijwilligers gemaakt.