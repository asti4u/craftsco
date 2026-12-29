@echo off
rem Testet die Bluetooth-Verbindung zum Drucker
setlocal
if exist venv\Scripts\python.exe (set PY=venv\Scripts\python.exe) else (set PY=py)
%PY% craftsco-win.py --test-bt
pause
