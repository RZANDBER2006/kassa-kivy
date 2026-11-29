# v0.5.2 - 29-11-2026

### Nieuw

- **Fooi met bedrag**: een tik op het artikel *Fooi* opent een venster met € 0,50, € 1, € 2,
  € 5 of een ander bedrag. Tot nu toe werd fooi voor € 0,00 geboekt, waardoor de kas niet
  klopte met de omzet. Meerdere keren fooi op één bon telt op tot één regel.
- **Rest is fooi**: bij contant betalen zet één tik het wisselgeld om in fooi. Het
  wisselgeld wordt dan € 0,00 en de fooi staat op de bon.
- **Fooi apart in de rapporten**: Winst/marge en het Maandoverzicht tonen fooi op een
  eigen regel of in een eigen kolom. Brutowinst en marge gaan alleen over artikelen, de
  nettowinst is inclusief fooi. Pinkosten tellen ook over gepinde fooi.
- **PIN + fooi**: bij afrekenen vul je in hoeveel de klant pint (of kies een afgerond
  bedrag met de snelknoppen); het verschil wordt fooi.
- Dagomzet toont hoeveel fooi er vandaag is ontvangen.
- **Testmodus** (Windows, Admin → Sync): de kassa herstart op een kopie van de database,
  als kassa op de pc of in tabletweergave. Een rode balk toont dat je in de testmodus zit;
  niets komt in de echte kassa of op de Drive. "Testmodus stoppen" gaat terug.

### Verbeterd

- **Verkopen gaat altijd door, ook als de voorraad op 0 staat.** De voorraad op de tablet
  loopt vaak achter tot de volgende sync; vrijwilligers konden dan een artikel niet meer
  verkopen. De kassa toont nu alleen een melding "Let op: volgens de kassa is ... op".
- Fooi heeft nooit voorraad, ook niet als bij het artikel *voorraad bijhouden* aanstaat.
- Mislukt het afrekenen, dan blijft de winkelwagen zoals hij was.
- Tests voor fooi in `tests/test_fooi.py`.

# v0.5.1 - 29-11-2026

### Opgeloste problemen

- Tablet: "Updates ophalen" meldde "Geen updatebestand gevonden in to_tablet" in plaats
  van de bestandskiezer te openen. De app herkende de tablet niet als Android, omdat de
  APK nu met Python 3.11 wordt gebouwd. Hetzelfde gold voor "Verkopen exporteren": het
  bestand kwam dan in de interne app-map in plaats van op de Drive.
- Installeren over v0.5.0 heen gaf "App niet geïnstalleerd". De bouw op GitHub ondertekent
  de APK nu zelf met de vaste sleutel en controleert dat. De run toont de vingerafdruk
  bij *Annotations* ("Ondertekening").

# v0.5.0 - 29-11-2026

### Let op bij installeren op de tablet

1. **Exporteer eerst alle verkopen** op de tablet en importeer ze op Windows.
   Bij het installeren van een nieuwe APK wist Android de oude app-map, en daar
   stond tot en met v0.4.5 de database van de tablet.
2. Installeer v0.5.0 op de tablet. De database staat voortaan in een map die
   bij updates bewaard blijft.
3. Exporteer op Windows de updates en importeer ze op de tablet. Daarmee krijgt
   de tablet de artikelen, met dezelfde artikelnummers als op Windows.
4. Eenmalig: de nieuwe APK is met een nieuwe sleutel ondertekend (de oude build-VM
   is verloren gegaan). Verwijder daarom eerst de oude app van de tablet.
   Kies op de tablet een tijdelijke PIN; na stap 3 geldt de PIN van Windows.

### Nieuw

- **Pinkosten**: 1,85% van elke pinbon wordt als kosten meegenomen (instelbaar in
  Rapporten). Winst/marge en Maandoverzicht tonen pinkosten en nettowinst.
  Bestaande pinverkopen hebben met terugwerkende kracht 1,85% gekregen.
- **Statiegeld**: statiegeld per stuk bij het artikel en bij het boeken van inkoop,
  plus een nieuwe boeking "Statiegeld terugontvangen". Rapporten tonen betaald,
  terugontvangen en het deel dat niet terugkomt (= kosten).
- **Maandoverzicht**: per maand bonnen, omzet, pin, contant, inkoop, brutowinst,
  pinkosten, nettowinst en marge.
- **Winst/marge per maand** toont nu ook pin/contant en pinkosten per maand.
- **Vergelijking perioden**: twee perioden naast elkaar (bijv. juli 2026 en juli 2027)
  per artikel, per categorie of totaal, met verschil in euro en procent.
- **Overzicht per maand/jaar**: maanden of jaren als kolommen, per artikel, per
  categorie of totaal, voor omzet, aantal of winst.
- **Admin-PIN** staat niet meer in de code maar versleuteld (als hash) in de database.
  Bij de eerste start van v0.5.0 kies je een nieuwe PIN. Wijzigen kan op Windows via
  Admin → Sync → "Admin-PIN wijzigen". De tablet neemt de PIN over bij "Updates ophalen".
  De oude PIN stond openbaar op GitHub en werkt niet meer.
- **PIN vergeten?** Op Windows wist `PIN resetten.bat` de PIN; bij de volgende keer Admin
  kies je een nieuwe. Op de tablet staat in het PIN-venster de knop "PIN vergeten?
  Updates van Windows ophalen": die haalt alleen de updates op (zonder het admin-menu
  te openen), waarna de PIN van Windows ook op de tablet geldt.
- Elke dag een automatische backup van de database (14 dagen bewaard). Op Windows
  in `KassaSync/backups` op de Drive, op de tablet naast de database.
- CSV-export bevat nu ook de samenvatting. Brede rapporten worden als liggende PDF opgeslagen.

### Verbeterd

- **Voorraad**: bij het importeren van verkopen van de tablet wordt de voorraad op
  Windows afgeboekt, en vastgelegd als voorraadmutatie "verkoop" met de tablet als bron.
  Handmatige voorraadcorrecties worden ook vastgelegd.
- De tablet krijgt bij een catalogus-update te horen welke verkopen Windows al heeft.
  Die worden als gesynchroniseerd gemarkeerd en niet steeds opnieuw geëxporteerd.
  Verkopen die Windows nog niet heeft, worden weer van de voorraad afgehaald, zodat
  de voorraad op de tablet klopt.
- Verkopen krijgen een uniek nummer (uuid) en Windows heeft een eigen apparaat-id,
  zodat verkoopnummers niet meer kunnen botsen.
- Verkopen worden op Windows aan het juiste artikel gekoppeld via de uuid van het
  artikel, ook als artikelnummers op tablet en Windows verschillen.
- Rapporten controleren de ingevoerde datums.
- Afbeeldingen laden sneller: er wordt niet meer per artikeltegel een databaseverbinding geopend.
- Verwijderde artikelen worden niet meer getoond.
- Tabblad Voorraad/Inkoop opnieuw ingedeeld: de historie staat onder de artikellijst,
  de formulieren rechts kunnen scrollen en de inkoopvelden hebben labels.
- Bij "Statiegeld terugontvangen" staat uitgelegd dat het om het totaalbedrag gaat,
  los van het geselecteerde artikel.

### Opgeloste problemen

- Een verkoop met dezelfde uuid maar een ander bedrag of tijdstip werd bij de import
  stil overgeslagen. Hij wordt nu onder een eigen nummer opgeslagen en gemeld.
  In 2026 zijn zo 5 verkopen (€ 12,50) gemist; die zijn alsnog geïmporteerd.
- Afrekenen kon vastlopen bij een verkoop onder de kostprijs (database-controle op winst ≥ 0).
- In Admin werden de artikeldetails, de inkoophistorie en de sync-status niet bijgewerkt
  na het selecteren van een artikel. Ze bleven op "Selecteer een artikel." en "Nog geen inkopen." staan.
- Tablet: "Updates ophalen" meldde bij een bestand dat al was ingelezen dat het
  "verplaatst naar archive" was, terwijl het op de Drive gewoon bleef staan. Alleen
  een tijdelijke kopie werd verplaatst. Nu wordt er niets verplaatst en meldt de tablet
  wanneer het bestand al is ingelezen.
- Tablet: Admin opende per ongeluk in Artikelen, en na een tik op Sync kon je daar
  niet meer terug. Admin op de tablet toont nu alleen Sync, zodat vrijwilligers
  geen artikelen kunnen wijzigen.
- De APK nam `kassa.db` en de lokale map `backups/` mee; dat gebeurt niet meer.

### Voor beheer en testen

- `start tablet-weergave (test).bat` start de app op de pc in tabletweergave, op een
  kopie van de database in `data\test`. Niets komt in de echte kassa of op de Drive terecht.
- Geautomatiseerde tests in `tests/` voor sync, voorraad, pinkosten, statiegeld en
  rapporten: `.venv\Scripts\python -m unittest discover tests`.
- **De APK wordt op GitHub gebouwd** (GitHub → Actions → "APK bouwen"), omdat de
  Linux-VM met de SSD verloren is gegaan. De APK is te downloaden onder *Artifacts*.
  Logo en artikelafbeeldingen staan daarvoor nu in git. python-for-android staat vast op
  release v2024.01.21, omdat de nieuwste versie (Python 3.14) de build liet mislukken.
- Nieuwe vaste ondertekensleutel, bewaard in `OneDrive\kassa-signing` en als GitHub-secret.
  Daardoor moet de oude app eenmalig van de tablet verwijderd worden; daarna kan de
  tablet weer gewoon updaten.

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