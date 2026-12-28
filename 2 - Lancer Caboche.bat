@echo off
setlocal DisableDelayedExpansion
title Caboche (fermer cette fenetre arrete tout)
set "PYTHONUTF8=1"
if not exist "%~dp0outils\env\Scripts\python.exe" echo Lance d'abord "1 - Installer.bat".& goto fin
"%~dp0outils\env\Scripts\python.exe" "%~dp0moteur\lance.py" --interface
if %errorlevel% neq 0 echo.& echo ECHEC. Ouvre un ticket sur GitHub avec la fin de journal.txt.
:fin
echo.
pause
