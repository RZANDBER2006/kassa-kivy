@echo off
rem Admin-PIN vergeten? Wist de PIN; bij de volgende keer Admin kies je een nieuwe.
cd /d "%~dp0"
call ".venv\Scripts\activate.bat"
python reset_admin_pin.py
echo.
pause
