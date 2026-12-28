@echo off
setlocal DisableDelayedExpansion
title Caboche - Installation / Setup
cd /d "%~dp0"
set "UV_CACHE_DIR=%~dp0outils\cache"
set "UV_PYTHON_INSTALL_DIR=%~dp0outils\python"
set "UV_LINK_MODE=copy"
set "PYTHONUTF8=1"
if not exist outils md outils
if not exist photos md photos
if exist outils\uv.exe goto python
echo Telechargement de l'outil d'installation... / Downloading the setup tool...
curl.exe -fL --retry 3 -o outils\uv.zip https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip
if %errorlevel% neq 0 goto echec
powershell -NoProfile -Command "if ((Get-FileHash 'outils\uv.zip' -Algorithm SHA256).Hash -ne '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f') { exit 1 }"
if %errorlevel% neq 0 echo Fichier abime. / Damaged file.& del outils\uv.zip& goto echec
powershell -NoProfile -Command "Expand-Archive -Force 'outils\uv.zip' 'outils'"
if %errorlevel% neq 0 goto echec
:python
echo.
echo === Python et ses modules / Python and its packages ===
if not exist outils\env\Scripts\python.exe outils\uv.exe venv --managed-python --python 3.12 outils\env
if %errorlevel% neq 0 goto echec
outils\uv.exe pip install --python outils\env\Scripts\python.exe -r moteur\requirements.txt
if %errorlevel% neq 0 goto echec
echo.
echo === Modeles de Google / Google models : 1.7 Go / GB ===
outils\env\Scripts\python.exe moteur\lance.py --preparer
if %errorlevel% neq 0 goto echec
rem Les paquets sont installes : leur copie de secours (700 Mo) ne sert plus.
outils\uv.exe cache clean >nul 2>nul
echo.
echo C'EST PRET. Lance "2 - Caboche.bat".
echo READY. Now run "2 - Caboche.bat".
goto fin
:echec
echo.
echo ECHEC. Relance ce fichier : ce qui est deja telecharge est garde.
echo Si ca recommence, ouvre un ticket sur GitHub avec la fin de journal.txt.
echo.
echo FAILED. Run this file again: what is already downloaded is kept.
echo If it fails again, open an issue on GitHub with the end of journal.txt.
:fin
echo.
pause
