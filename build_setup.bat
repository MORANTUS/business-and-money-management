@echo off
echo Construction du setup Business Manager...
echo ========================================

REM 1. Nettoyer les anciens builds
if exist "Output" rmdir /s /q "Output"
if exist "BusinessManager_Setup.exe" del "BusinessManager_Setup.exe"

REM 2. Créer la structure
if not exist "dist" mkdir "dist"
if not exist "backups" mkdir "backups"
if not exist "restore" mkdir "restore"

REM 3. Copier l'exe PyInstaller (suppose qu'il est déjà construit)
echo Copie de l'executable...
copy "dist\main.exe" "dist\main.exe"

REM 4. Créer les fichiers de configuration
echo Creation des fichiers de configuration...

REM credentials_template.json
echo { > credentials_template.json
echo   "installed": { >> credentials_template.json
echo     "client_id": "1067434778387-f2prjb5g5u7m40keb4iufn17n1phgk1i.apps.googleusercontent.com", >> credentials_template.json
echo     "project_id": "business-manager", >> credentials_template.json
echo     "auth_uri": "https://accounts.google.com/o/oauth2/auth", >> credentials_template.json
echo     "token_uri": "https://oauth2.googleapis.com/token", >> credentials_template.json
echo     "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs", >> credentials_template.json
echo     "client_secret": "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", >> credentials_template.json
echo     "redirect_uris": ["http://localhost"] >> credentials_template.json
echo   } >> credentials_template.json
echo } >> credentials_template.json

REM 5. Compiler avec Inno Setup
echo Compilation avec Inno Setup...
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" setup.iss

if exist "Output\BusinessManager_Setup.exe" (
    echo.
    echo ✅ SETUP CREE AVEC SUCCES !
    echo Fichier : Output\BusinessManager_Setup.exe
    echo Taille : %~z0 octets
    echo.
    pause
) else (
    echo.
    echo ❌ ERREUR lors de la creation du setup
    echo.
    pause
    exit /b 1
)