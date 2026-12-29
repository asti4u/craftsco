@echo off
rem Watcher im Vordergrund starten (Konsole sichtbar)
setlocal
if exist venv\Scripts\python.exe (set PY=venv\Scripts\python.exe) else (set PY=py)
%PY% craftsco-win.py
pause
