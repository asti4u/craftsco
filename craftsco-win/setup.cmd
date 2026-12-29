@echo off
rem CraftsCo Windows-Treiber einrichten (einmalig ausfuehren)
setlocal
where py >nul 2>nul || (echo Python 3.9+ wird benoetigt: https://www.python.org/downloads/ & exit /b 1)
py -3.12 -m venv venv 2>nul || py -m venv venv
call venv\Scripts\pip install --quiet pymupdf pillow pyserial
echo.
echo === Windows-Einstellungen ===
echo 1) Einstellungen -> Bluetooth und Geraete -> Geraet hinzufuegen ->
echo    CRAFTS^&CO^|4777 koppeln (Pairing).
echo 2) "Microsoft Print to PDF" -> Eigenschaften -> Ausgabedatei:
echo    Ordner wahlweise hier anlegen, z.B.%%USERPROFILE%%\Documents\PrintToPDF
echo    (passend in craftsco-win.ini unter watch_dir eintragen).
echo 3) Benutzerdefinierte Papierform anlegen:
echo    Einstellungen -> Bluetooth-Drucker/Papier oder Druckdialog:
echo    Breite 47,77 mm (Form-Werte in 1/100 mm: 4777), Hoehe nach Bedarf.
echo    Die .reg-Datei craftspaper.reg kann beim Anlegen helfen.
echo.
echo Test: test.cmd   Start: start-tray.cmd   Einzel: print-now.cmd
echo.
echo Ausfuehrliche Anleitung: DOKUMENTATION.pdf (oder DOKUMENTATION.md)
pause
