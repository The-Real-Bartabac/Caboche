@echo off
setlocal DisableDelayedExpansion
title Caboche - Carte graphique / Graphics card
set "PYTHONUTF8=1"
if not exist "%~dp0outils\env\Scripts\python.exe" echo Lance d'abord / First run: "1 - Install.bat".& goto fin
"%~dp0outils\env\Scripts\python.exe" "%~dp0moteur\lance.py" --carte
if %errorlevel% neq 0 echo.& echo ECHEC. Ouvre un ticket sur GitHub avec la fin de journal.txt.& echo FAILED. Open an issue on GitHub with the end of journal.txt.
:fin
echo.
pause
