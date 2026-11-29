@echo off
rem Start de kassa in tabletweergave op een KOPIE van de database.
rem Verkopen en wijzigingen hier komen niet in de echte kassa terecht.
cd /d "%~dp0"
if not exist "data\test" mkdir "data\test"
copy /y "data\kassa.db" "data\test\kassa_tablet_test.db" >nul
set KASSA_MODE=tablet
set KASSA_TEST=1
set KASSA_DB=%~dp0data\test\kassa_tablet_test.db
call ".venv\Scripts\activate.bat"
python main.py
