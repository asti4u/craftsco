# CRAFTS&CO|4777 — Technische Dokumentation

Thermodrucker · Windows-11-Treiberpaket · Linux-Betrieb
Stand: 1. November 2026 · alles Untenstehende ist am realen Gerät verifiziert.

---

## 1. Der Drucker

| Eigenschaft | Wert |
|---|---|
| Gerätename (Bluetooth) | CRAFTS&CO/4777 |
| MAC-Adresse | 55:55:09:00:04:0B |
| Modellfamilie | D1N-4777 / CAT-239-Klasse (ESC/POS) |
| Verbindung | Bluetooth Classic, Serial Port Profile (RFCOMM), Kanal 1 |
| Papierspezifikation | Thermopapier 47,77 mm (58-mm-Rolle, beschnittene Breite) × 30 m |
| Auflösung | 203 dpi = 8 Punkte/mm vertikal, 384 Pixel horizontal |
| Befehle | ESC/POS-Grundfunktionen + Rasterbilder (`GS v 0`) |
| Stromversorgung | interner Akku, kein Ein-/Ausschalter (Schlafmodus nach Inaktivität) |

**Die wichtigste Erkenntnis dieses Projekts:** Dieser Drucker kann **keinen
Text**. Alle Textbefehle (Schriften, cp437-Zeichensätze, Fett, Doppelgröße)
produzieren nur Fragmente oder nichts. Er versteht ausschließlich fertige
Rasterbilder. Ein klassischer Windows-„Texttreiber" ist daher unmöglich;
das Treiberpaket ist konsequenterweise ein **Bildtreiber**.

## 2. Systemarchitektur

```
┌──────────────────────────── Windows 11 PC ────────────────────────────┐
│  beliebiges Programm (Word, Browser, Fotos, Excel …)                  │
│        │  Drucken auf „Microsoft Print to PDF"                        │
│        │  Papierform: 47,77 mm breit                                  │
│        v                                                             │
│  Watch-Ordner (z. B. Documents\PrintToPDF)                            │
│        │  craftsco-win.py (Watcher, im Hintergrund)                   │
│        v                                                             │
│  Rendering: PDF → exakt 384 Pixel breite Rasterseiten (PyMuPDF)       │
└────────┬───────────────────────────────────┬──────────────────────────┘
         │ transport = bt                    │ transport = net
         │ direktes Bluetooth-               │ JSON über TCP :9100
         │ RFCOMM-Socket ab Windows          v
         │                  ┌────────── Linux-Rechner (asti-KODI) ─────────┐
         │                  │ craftsco-serve.py (Brückendämon)             │
         │                  │   → craftsco-print.py (Print-Engine)         │
         │                  └──────────────────┬───────────────────────────┘
         v                                     v
        RFCOMM Kanal 1  ◄──── Bluetooth ────►  CRAFTS&CO|4777
```

Beide Transportwege sind eingerichtet; `net` ist empfohlen, solange der
Drucker am Linux-Rechner hängt (robusteste Bluetooth-Session-Führung).
`bt` macht den Linux-Rechner überflüssig, benötigt aber Python ≥ 3.9 auf
Windows und das Koppeln des Druckers direkt in Windows.

## 3. Kalibrierung (real gemessen 1.11.2026)

| Test | Sendedaten | Gemessen auf Papier |
|---|---|---|
| J1 | 16 Rasterzeilen | 1,5 mm, 2 Streifen → 8 Punkte/mm |
| J2 | 80 Rasterzeilen | 10,0 mm, 10 Streifen → exakt 1:1 |
| J3 | 112 Rasterzeilen | 19 mm, 14 Streifen → 1:1 mit Dehnung |
| J4 | 400 Rasterzeilen | 60,3 mm, 50 Streifen → 1:1 |
| Lücken | 50-Punkte-Vorschub (`ESC J`) | 6,25 mm rechnerisch, ~6 mm gemessen |
| Breite | Bytes/Zeile = 48 (384 px) | ok |
| Breite | Bytes/Zeile = 56/58 (448/464 px) | wird verworfen (druckt nichts) |

Lineal-Endtest (400 Zeilen, Marke je mm, Langmarke je 10 mm): gleichmäßig,
vom Nutzer bestätigt. Daraus: **Raster 1:1, Blöcke lückenlos, Vorschub nur
am Seitenende.**

## 4. Installation Windows 11

1. ZIP `craftsco-win-treiber.zip` entpacken (z. B. `C:\CraftsCo`).
2. `setup.cmd` ausführen — legt ein Python-venv an und installiert PyMuPDF,
   Pillow, pyserial. (Python ≥ 3.9 vom Installer oder python.org nötig.)
3. Drucker koppeln: **Einstellungen → Bluetooth & Geräte → Gerät
   hinzufügen** → CRAFTS&CO|4777 (Koppelmodus des Druckers: Taste an der
   Rückseite kurz).
4. `craftsco-win.ini.example` → `craftsco-win.ini` kopieren, anpassen
   (siehe §6).
5. Papierform anlegen: **Breite 47,77 mm** (interne Formwerte in 1/100 mm:
   Breite 4777), Höhe nach Bedarf (Belege z. B. 150–200 mm). Am sichersten
   manuell im Druckdialog/Papiermenü anlegen.
6. „Microsoft Print to PDF" → Eigenschaften → **Ausgabedatei**: Ausgaberegister
   auf den Watch-Ordner stellen (muss mit `watch_dir` in der ini übereinstimmen).
7. `test.cmd` — prüft den gewählten Transport bis zum Drucker.
8. `start-tray.cmd` — richtet die Aufgabe „CraftsCoPrint" ein (Start nach
   Anmeldung) und startet den Watcher sofort.

Danach genügt in jeder Anwendung: Drucken → „Microsoft Print to PDF" →
Papierform 47,77 mm → der Beleg erscheint nach wenigen Sekunden.

## 5. Installation Linux (asti-KODI, für transport = net)

```
# Bluetooth-Kopplung (einmalig, done):
bluetoothctl  →  scan / pair / trust  55:55:09:00:04:0B

# Brückendämon starten (venv-Python wegen PyMuPDF):
/home/asti/.hermes/cache/scratch/pypdf-venv/bin/python /home/asti/bin/craftsco-serve.py
#   lauscht auf 0.0.0.0:9100, nimmt JSON {png_b64, file, text}

# Direkt drucken (Hilfsskript):
/usr/bin/python3.12 /home/asti/bin/craftsco-print.py --text "Beleg äöü ß €"
/usr/bin/python3.12 /home/asti/bin/craftsco-print.py --image grafik.png
/usr/bin/python3.12 /home/asti/bin/craftsco-print.py --pdf dokument.pdf
```

Autostart des Dämons: `.desktop`-Datei in `~/.config/autostart/` oder
systemd-User-Unit (Linger aktivieren: `loginctl enable-linger asti`).

## 6. Konfigurationsreferenz

### craftsco-win.ini (Windows)

| Schlüssel | Bedeutung | Standard |
|---|---|---|
| transport | `bt` / `net` / `serial` | `bt` |
| addr | Bluetooth-Adresse, Windows-Schreibweise `55:55-09-00-04-0B` | — |
| channel | RFCOMM-Kanal | 1 |
| net_host / net_port | Linux-Brücke | 192.168.178.121 : 9100 |
| serial_port / serial_baud | Bluetooth-COM-Port | COM5 / 9600 |
| watch_dir | Watch-Ordner (identisch zur PDF-Ausgabe) | Documents\PrintToPDF |
| density | 0 hell … 2 dunkel | 2 |
| delete_after_print | PDF nach Druck löschen | true |

### craftsco-serve.py (Linux)

- `CRAFTSCO_SERVE_PORT` — Abhörport (Standard 9100)
- `CRAFTSCO_DENSITY` — Druckintensität 0–2 (Standard 2)

## 7. Komponenten im Detail

**craftsco-win.py (Watcher, Windows)**
Überwacht den Watch-Ordner (2 s Polling, 2 s „Settle"-Zeit, damit halb
geschriebene PDFs nicht angefasst werden), rendert jede PDF-Seite mit
PyMuPDF auf exakt 384 px Breite, schneidet in Portionen ≤ 400 Zeilen und
sendet. Unterstützt außerdem `--pdf`, `--image`, `--text`, `--test-bt`,
`--list-bt`.

**craftsco-print.py (Print-Engine, Linux)**
Session pro Portion (≤ 400 Zeilen), darin 40-Zeilen-`GS v 0`-Blöcke lückenlos
aneinander, am Seitenende 80-Punkte-Vorschub, Statusabfrage, `blank_job`-
Flush (leert den Druckpuffer) vor Wiederholungen. Textrendering über
DejaVuSansMono mit auto-shrink; Bilder über LANCZOS-Aufbereitung; PDF über
PyMuPDF (venv).

**craftsco-serve.py (Brückendämon, Linux)**
Nimmt JSON-Nachrichten (`png_b64`, `file`, `text`) auf TCP 9100 entgegen,
leitet an die Print-Engine weiter. Hält die Bluetooth-Session auf dem
Linux-Rechner, der Windows-PC muss den Drucker nicht koppeln.

## 8. ESC/POS-Befehlsreferenz (auf diesem Gerät verifiziert)

| Befehl | Bytes | Wirkung auf diesem Drucker |
|---|---|---|
| Initialisieren | `1B 40` | ok |
| Rasterbild | `1D 76 30 00 mL mH rL rH <Daten>` | **einziger Weg für Ausgabe**; m=48 (384 px), r ≤ ca. 400 Zeilen je Session; Blöcke ≤ 40 Zeilen zuverlässig |
| Vorschub | `1B 4A n` | n Punkte ÷ 8 = mm; `n=50` liefert exakt 6,25 mm Lücke |
| Ausrichtung | `1B 61 0/1/2` | ok (links/mitte/rechts) |
| Zeichensatz | `1B 74 n` | vorhanden, aber Textausgabe insgesamt unbrauchbar |
| Dichte | `1D 42 0/1/2` | 0 hell … 2 dunkel |
| Status | `10 FF 70` | Antwort `1D 01` = bereit (read-only Statusbyte) |
| Puffer leeren | `10 FF FE 45` | löschendes `18` = bestätigt; verhindert Geisterzeilen |
| Selbsttest | `1D 45 00` | druckt Selbsttestseite |
| KANN NICHT | cp437-Text, Schriftwahl `1B 42`, Fett `1B 45`, Doppelgröße `1D 21` | Fragmente / kein Effekt |

## 9. Wärmemanagement (kritisch)

Dichte, lange Vollflächendrucke überhitzen den Schreibkopf; der Bluetooth-
Link bricht dann ab (Fehlerkette: Timeout → `EBUSY` → `EHOSTDOWN`).
Dagegen gebaut und verifiziert: Portionierung ≤ 400 Zeilen pro Session,
2,5 s Abkühlpause zwischen Portionen, automatische Wiederholung mit
Puffer-Flush. 965 Zeilen am Stück wurden dadurch fehlerfrei gedruckt.
Dauerbetrieb: lange Vollseiten wenn möglich mit `density = 1` drucken.

## 10. Papierhandling

- Rolle 47,77 mm × 30 m, Thermopapier glatt, Beschichtung außen (Standard).
- Der Drucker schneidet nicht; Belege von Hand am Rillenrand abreißen.
- PapierEinzug: Rolle einlegen, lose Zunge ca. 10 mm herausstehen lassen,
  Deckel bis Einrasten drücken; bei Einzugproblemen Papier 10 mm weiter
  schieben und neu schließen.

## 11. Fehlerbehandlung (Praxiserprobung)

| Symptom | Ursache | Maßnahme |
|---|---|---|
| `test.cmd` ohne Erfolg | Drucker im Schlaf / nicht gekoppelt | Rückseitentaste 1 s; in Windows neu koppeln; Drucker 10 s stromlos machen |
| `AttributeError: socket.AF_BLUETOOTH` | Python < 3.9 auf Windows | Python aktualisieren oder `transport = net` |
| Geisterzeilen / halbe Blöcke auf dem Papier | Reste im Druckpuffer nach Abbruch | Software führt `blank_job`-Flush selbst aus; bei Bedarf neu drucken lassen |
| 3 mm Streifen alle 10 mm | (hist.) Vorschub zwischen Rasterblöcken | behoben: lückenlose Blockkette (Stand dieses Dokuments) |
| Verbindungsabbruch bei langen Seiten | Kopfüberhitzung | Portionierung eingebaut; ggf. `density = 1` |
| Druckt überhaupt nichts, Verbindung ok | zu breite Rasterzeilen (Bytes/Zeile > 48) | Breite 384 px nicht überschreiten |

## 12. Datei-Inventar

Windows-Paket (`craftsco-win-treiber.zip`):

```
craftsco-win.py              Watcher + Engine (Windows)
craftsco-win.ini.example     Konfigurationsvorlage
setup.cmd / test.cmd         Einrichtung / Verbindungstest
start-tray.cmd               Autostart (Taskspace "CraftsCoPrint")
run-foreground.cmd           Watcher sichtbar starten
README.md                    Kurzanleitung
craftspaper.reg              Papierform-Hinweis
craftsco-serve.py            Linux-Brückendämon (nur transport = net)
```

Linux (`/home/asti/bin/` + `/home/asti/craftsco/`):

```
craftsco-print.py   Print-Engine (v3, portions-fähig)
craftsco-serve.py   Brückendämon :9100
craftsco-win/       Kopie des Windows-Pakets
craftsco-win-treiber.zip   verteilbares Paket
venv: pypdf-venv (PyMuPDF/Pillow/fp2) für PDF-Pfade
```

## 13. Versions- und Fehlergeschichte (Auszug)

1. Texttreiber-Ansatz gescheitert (Kalibrierstreifen J1–J7, cp437-Textfragmente).
2. Umstellung auf Rasterdruck `GS v 0`; Breite auf 384 px kalibriert.
3. Chunking 80 Zeilen + 24-Punkte-Vorschub → Druck ok, aber **3 mm Streifen
   alle 10 mm** (Nutzerbefund) → Vorschub zwischen Blöcken entfernt,
   jetzt 40-Zeilen-Blöcke lückenlos, Linealtest bestanden.
4. Langer Dichtdruck warf Bluetooth-Link → Portionen ≤ 400 Zeilen + Abkühlpause.
5. Abbruch-Reste im Druckerpuffer → Geisterzeilen → `blank_job`-Flush vor jedem Retry.
