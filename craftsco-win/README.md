# CraftsCo 4777 — Windows-11-Druckertreiber

Drucker: CRAFTS&CO|4777 (Modell D1N-4777, 48-mm-Thermodrucker,
Bluetooth Classic SPP Kanal 1). Dieser Drucker kann **keinen Text**, er
versteht nur Rasterbilder — deshalb funktioniert kein klassischer
ESC/POS-Treiber. Dieses Paket ist der Treiber-Ersatz:

```
 beliebiges Programm (Word, Browser, Fotos, ...)
        |  Drucken auf "Microsoft Print to PDF" (Papier 47,77 mm breit)
        v
   PDF landet im Watch-Ordner
        v
   craftsco-win.py rechnet jede Seite pixelgenau auf 384 px (47,77 mm @ 203 dpi)
        v
   Raster wird in 80-Zeilen-Blöcken an den Drucker gestreamt (GS v 0)
```

## 1) Vorbereitung (einmalig)

1. `setup.cmd` ausführen (installiert Python-Pakete in ein venv).
2. Drucker koppeln: Einstellungen → Bluetooth & Geräte → Gerät hinzufügen →
   **CRAFTS&CO|4777**.
3. `craftsco-win.ini.example` nach `craftsco-win.ini` kopieren und anpassen:
   - `transport = bt`    → Windows druckt direkt per Bluetooth
     (braucht Python ≥ 3.9; `test.cmd` prüft die Verbindung)
   - `transport = net`   → Drucker hängt weiter am Linux-Rechner
     (dort muss `craftsco-serve.py` laufen, siehe 4)
4. Papierform anlegen: Breite **47,77 mm** (in Windows-Formularen in
   1/100 mm: **4777**), Höhe nach Bedarf (z. B. 200 mm für Belege).
   Manuell im Druckdialog anlegen ist am sichersten; `craftspaper.reg` ist
   nur ein Versuch.
5. "Microsoft Print to PDF" → Eigenschaften → **Ausgabedatei**: Ausgaberegister
   auf einen Ordner stellen (z. B. `Documents\PrintToPDF`) — derselbe Pfad wie
   `watch_dir` in der ini.

## 2) Drucken

Watcher laufen lassen (nach dem Login automatisch, wenn `start-tray.cmd`
einmal ausgeführt wurde):

```
start-tray.cmd        # Aufgabe "CraftsCoPrint" einrichten + starten
```

Dann in jedem beliebigen Programm auf "Microsoft Print to PDF" drucken,
Papierform "47,77 mm" wählen — der Beleg kommt nach wenigen Sekunden aus dem
Drucker. Ohne Umweg geht es auch direkt:

```
venv\Scripts\python.exe craftsco-win.py --pdf rechnung.pdf
venv\Scripts\python.exe craftsco-win.py --image foto.jpg
venv\Scripts\python.exe craftsco-win.py --text "Hallo Welt äöü ß €"
```

## 3) Wichtige Eigenschaften (real am Gerät verifiziert)

- Druckbreite exakt 47,77 mm = 384 Pixel; 203 dpi.
- Seiten werden in Portionen ≤ 400 Zeilen gesendet (langer dichter Druck
  überhitzt den Kopf und wirft sonst den Bluetooth-Link), dazwischen 2,5 s
  Abkühlpause.
- Nach Abbrüchen wird der Druckerpuffer geleert, bevor neu gedruckt wird
  (verhindert Geisterzeilen).
- `delete_after_print = true`: gedruckte PDFs werden aus dem Watch-Ordner
  gelöscht.
- Akkukonnektoren: Drucker hat keinen Ein/Aus-Schalter — er geht nach Inaktivität
  in den Schlaf; die Software verbindet sich bei Bedarf neu.

## 4) Linux-Seite (nur für transport = net)

`craftsco-serve.py` auf asti-KODI starten, z. B. per Autostart-Skript oder:

```
python3 craftsco-serve.py     # lauscht auf 0.0.0.0:9100
```

Der Watcher rendert PDFs lokal und schickt fertige Raster per TCP; der
Linux-Rechner übernimmt die Bluetooth-Sessions.

## 5. Vollständige Dokumentation

Die ausführliche Fassung (Technik, Kalibrierung, Befehle, Fehlerbehandlung)
liegt als `DOKUMENTATION.md` und `DOKUMENTATION.pdf` im Paket.

## 6) Problembehandlung

| Problem | Maßnahme |
|---|---|
| `test.cmd` schlägt fehl | Drucker neu koppeln; Drucker 10 s stromlos machen (Akku-Taste hinten) |
| `socket.AF_BLUETOOTH` fehlt | Python ≥ 3.9 installieren, ggf. `transport = net` nutzen |
| 3 mm Streifen alle 10 mm | Vorschub zwischen Druckblöcken | behoben: lückenlose Blockkette (diese Paketversion) |
| Geisterzeilen / halbe Blöcke | Reste im Druckerpuffer | Software leert jetzt den Puffer selbst |
| Linkabbrüche bei langen Seiten | Schon behoben: Portionen-Codes; ggf. `density = 1` |
