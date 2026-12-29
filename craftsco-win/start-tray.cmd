@echo off
rem CraftsCo-Watcher als Aufgabe einrichten (startet nach Anmeldung automatisch)
setlocal
if exist venv\Scripts\python.exe (set PY=%CD%\venv\Scripts\python.exe) else (set PY=py)
schtasks /Create /TN "CraftsCoPrint" /TR "\"%PY%\" \"%CD%\craftsco-win.py\"" /SC ONLOGON /RL LIMITED /F
schtasks /Run /TN "CraftsCoPrint"
echo Aufgabe 'CraftsCoPrint' angelegt und gestartet.
pause
