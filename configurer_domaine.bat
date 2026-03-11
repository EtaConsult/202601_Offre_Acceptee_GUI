@echo off
echo ===============================================
echo   Configuration du domaine local
echo   offre-acceptee-bexio.local
echo ===============================================
echo.

:: Verifier les droits admin
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo ERREUR: Ce script doit etre execute en tant qu'administrateur.
    echo Clic droit sur le fichier ^> Executer en tant qu'administrateur
    pause
    exit /b 1
)

:: Ajouter l'entree au fichier hosts
echo 127.0.0.1       offre-acceptee-bexio.local >> C:\Windows\System32\drivers\etc\hosts
echo.
echo OK! Le domaine offre-acceptee-bexio.local a ete configure.
echo Vous pouvez maintenant acceder a: http://offre-acceptee-bexio.local:5000
echo.
pause
