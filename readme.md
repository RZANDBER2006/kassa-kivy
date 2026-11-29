# Speelakker Kassa

Kassa-app voor De Speelakker, gemaakt met Kivy. Dezelfde app draait op twee plekken:

- **Tablet (Android)**: de kassa voor de vrijwilligers. Admin bevat alleen Sync.
- **Windows**: beheer van artikelen, voorraad en inkoop, en de rapporten.

De tablet heeft geen internet. Gegevens gaan via JSON-bestanden op Google Drive
(`KassaSync`) heen en weer, ongeveer 1 à 2 keer per maand.

Huidige versie: **v0.5.2**. Zie [changelog.md](changelog.md).

## Functies

**Kassa (tablet en Windows)**
- Artikelen per categorie, winkelwagen, afrekenen met PIN of contant (met wisselgeld)
- Laatste bon en dagomzet (met het fooibedrag van vandaag)
- **Fooi**: tik op het artikel *Fooi* en kies € 0,50, € 1, € 2, € 5 of een ander bedrag.
  Laat een klant bij contant betalen het wisselgeld zitten, vul dan het ontvangen bedrag
  in en tik op **Rest is fooi**. Pint de klant meer, kies dan **PIN + fooi** en vul in
  hoeveel er gepind wordt (of tik een afgerond bedrag aan). Fooi gaat nooit van de voorraad af.
- Verkopen kan altijd, ook als de voorraad volgens de kassa op 0 staat; dan verschijnt
  alleen een melding.

**Beheer (Windows)**
- Artikelen beheren: prijs, kostprijs, statiegeld per stuk, afbeelding, verkoopbaar aan/uit
- Inkoop boeken (aantal, kostprijs, statiegeld), voorraad corrigeren na een telling
- Statiegeld terugontvangen boeken (totaalbedrag)

**Rapporten (Windows)**, met export naar PDF en CSV
- Verkoop per artikel
- Inkoop (inclusief statiegeld)
- Winst/marge: brutowinst, fooi, pinkosten, statiegeld, nettowinst, en per maand de verdeling pin/contant
- Maandoverzicht: per maand bonnen, omzet, pin, contant, inkoop, winst, fooi, pinkosten en marge
- Vergelijking perioden: twee perioden naast elkaar, per artikel, categorie of totaal
- Overzicht per maand/jaar: maanden of jaren als kolommen, voor omzet, aantal of winst
- Voorraad

Het percentage pinkosten (standaard 1,85%) stel je in rechtsonder in Rapporten.

Fooi telt mee in de omzet en in pin/contant (dat is wat er in de kas zit), maar staat in
Winst/marge en het Maandoverzicht op een eigen regel. Brutowinst en marge gaan alleen over
de artikelen; de nettowinst is inclusief fooi. Fooi wordt herkend aan de artikelnaam *Fooi*.

**Admin-PIN**: staat versleuteld in de database, niet in de code. Wijzigen op Windows via
Admin → Sync → **Admin-PIN wijzigen**. De tablet neemt de PIN over bij **Updates ophalen**.

**PIN vergeten?**
1. Windows: dubbelklik op `PIN resetten.bat` en typ `ja`.
2. Start de kassa, klik op Admin en kies een nieuwe PIN.
3. Admin → Sync → **Updates exporteren**.
4. Tablet: tik op Admin → **PIN vergeten? Updates van Windows ophalen** → kies het nieuwe updatebestand.
   Daarna geldt de nieuwe PIN ook op de tablet.

## Synchronisatie

| Stap | Waar | Knop |
|---|---|---|
| 1. Verkopen naar Windows | Tablet | Admin → Sync → **Verkopen exporteren** (opslaan op de Drive) |
| 2. Verkopen inlezen | Windows | Admin → Sync → **Verkopen importeren**. De voorraad wordt afgeboekt. |
| 3. Artikelen en voorraad naar de tablet | Windows | Admin → Sync → **Updates exporteren** |
| 4. Updates inlezen | Tablet | Admin → Sync → **Updates ophalen** |

Dubbel importeren kan geen kwaad: verkopen die al bekend zijn, worden overgeslagen.
Na stap 4 weet de tablet welke verkopen Windows al heeft. Die worden daarna niet meer opnieuw geëxporteerd.

## Nieuwe versie op de tablet installeren

1. **Eerst** op de tablet de verkopen exporteren en op Windows importeren.
   Bij het installeren van v0.5.0 vanaf v0.4.x begint de tablet met een lege database.
2. APK installeren.
3. Op Windows **Updates exporteren** en op de tablet **Updates ophalen**.
4. Controleren: rechtsonder op het kassascherm staat de nieuwe versie, en Sync toont "Openstaand: 0".

## Starten op Windows

- `start kassa.bat`: de gewone kassa- en beheeromgeving.
- `PIN resetten.bat`: admin-PIN wissen als je hem vergeten bent.
- `start tablet-weergave (test).bat`: bekijk de tabletweergave op de pc, op een kopie
  van de database. Wat je hier doet, komt niet in de echte kassa terecht.

**Testmodus**: iets uitproberen zonder dat het in de echte kassa komt? Ga naar
Admin → Sync en kies **Testmodus: kassa op de pc** of **Testmodus: tabletweergave**.
De kassa herstart op een verse kopie van de database (`data/test/kassa_test.db`); een rode
balk bovenin laat zien dat je in de testmodus zit. Verkopen, inkoop, exports en backups
blijven in `data/test`. Terug met **Testmodus stoppen** in Admin → Sync, of sluit de kassa:
de volgende keer start hij gewoon op de echte database. Elke nieuwe testmodus begint weer
met een verse kopie.

## Waar staan de gegevens?

| Wat | Locatie |
|---|---|
| Database Windows | `data\kassa.db` (in deze map) |
| Database tablet | app-map op de tablet die bij updates bewaard blijft |
| Dagelijkse backups (14 dagen) | Windows: `KassaSync\backups` op de Drive. Tablet: naast de database |
| Sync-bestanden | `KassaSync\From_tablet` en `KassaSync\to_tablet` op de Drive |
| Artikelafbeeldingen | Windows: `KassaSync\images` op de Drive. Tablet: `data\images` in de APK |

De tablet kan de Drive-map `images` niet zelf lezen (Android geeft de app alleen het
gekozen updatebestand). Afbeeldingen voor de tablet zitten daarom in de APK. Bij een
nieuw artikel met een nieuwe afbeelding: zet de afbeelding ook in `data\images` (zelfde
bestandsnaam), commit en push, en bouw een nieuwe APK.

## Ontwikkeling

- Python 3.13 met Kivy 2.3 in `.venv`. Reportlab is nodig voor PDF-rapporten op Windows.
- **APK bouwen** gebeurt op GitHub (er is geen eigen Linux-VM meer nodig):
  GitHub → Actions → **APK bouwen** → *Run workflow*, of push een versietag (`git tag v0.5.2`,
  `git push origin v0.5.2`). Na 15-30 minuten staat de APK bij de run onder *Artifacts*.
  De ondertekensleutel staat als secret `ANDROID_DEBUG_KEYSTORE_B64` in GitHub; het origineel
  staat in `OneDrive\kassa-signing` (niet weggooien: zonder die sleutel kan de tablet niet updaten).
- `buildozer.spec` bepaalt wat er in de APK komt; `.db`-bestanden en `tests/` gaan niet mee.
  python-for-android staat vast op release `v2024.01.21` (`p4a.branch`), zodat een nieuwe
  versie de build niet ongemerkt breekt.
- Tests draaien: `.venv\Scripts\python -m unittest discover tests`
