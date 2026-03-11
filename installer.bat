@echo off
echo ===============================================
echo Installation - Offre Acceptee - Eta Consult
echo ===============================================
echo.

cd /d "%~dp0"

echo Installation des dependances Python...
pip install -r requirements.txt

echo.
echo ===============================================
echo Installation terminee!
echo.
echo Pour lancer l'application: double-clic sur lancer.bat
echo ===============================================
pause
