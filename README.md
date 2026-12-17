# Steam Download Overlay

Ein Overlay für OBS (Browserquelle), das deinen laufenden **Steam-Download live im Stream** zeigt.

> **Hinweis zur Entstehung:** Dieses Projekt wurde mit Hilfe von KI (Claude von Anthropic) geschrieben und
> anschließend vom Autor in der Praxis getestet. Der Code ist vollständig einsehbar. Bitte prüfe ihn, bevor du
> ihn ausführst, wie bei jedem Programm aus dem Internet.
>
> *This project was written with the help of AI (Claude by Anthropic) and then tested by the author.
> Please review the code before running it.*

<!-- Eigene Bilder hier einfügen, z. B. in den Ordner docs/ legen und so einbinden: -->
<!-- ![Overlay](docs/overlay.png) -->
<!-- ![Abschluss mit Konfetti](docs/konfetti.png) -->

## Was es kann

- Spielname mit dem **Steam-Banner als verblasstem Hintergrund**
- Fortschrittsbalken passend zu Steams **„Patching files“**-Prozent (live berechnet)
- **Graph** für Netzwerk (blau) und Festplatte (grün), ähnlich wie auf Steams Download-Seite
- Geschätzte **Restzeit**, Zustand **„Pausiert“**
- **Abschluss-Banner mit Konfetti-Emojis**, auch wenn das nächste Spiel der Warteschlange schon läuft
- Erscheint von selbst, wenn ein Download startet, und verschwindet danach wieder

## So funktioniert es

Ein kleiner lokaler Python-Server (`server.py`) liest Steams eigene Dateien auf deinem PC (Manifest-Dateien und
`content_log.txt`) und misst den Netzwerkverkehr sowie die Schreibzugriffe von `steam.exe`. OBS zeigt das Ergebnis
als normale **Browserquelle** unter `http://localhost:8765/`.

- Alles läuft **lokal**. Es wird nichts hochgeladen. Der Server lauscht nur auf `127.0.0.1`.
- Aus dem Internet geladen wird nur das Spielbild von Steams CDN.
- Der Server liest nur. Steam und OBS werden nicht verändert.

## Voraussetzungen

- Windows 10 oder 11 (Festplatten- und Netzwerkmessung nutzen Windows-Funktionen)
- Python 3.12 oder neuer, installiert mit dem Haken **„Add python.exe to PATH“**
- Steam-Desktop-Client (der Steam-Ordner wird automatisch gefunden)
- OBS Studio

## Installation

Eine ausführliche Schritt-für-Schritt-Anleitung für Einsteiger steht in [`LIESMICH.txt`](LIESMICH.txt).
Kurzfassung:

1. Python installieren (mit PATH-Haken).
2. Dieses Repository als ZIP herunterladen (**Code → Download ZIP**) und in einen festen Ordner entpacken.
3. Starten, auf einem von zwei Wegen:
   - **Einfach:** Doppelklick auf `Overlay-starten.bat` und das Fenster während des Streams offen lassen.
   - **Automatisch mit OBS:** In OBS unter *Werkzeuge → Skripte → Python-Einstellungen* den Python-Ordner setzen,
     OBS neu starten, dann unter *Skripte → +* die Datei `obs_launcher.py` hinzufügen.
4. In OBS eine **Browserquelle** anlegen: URL `http://localhost:8765/`, Breite **800**, Höhe **330**, **60 FPS**.

Die Anzeige ist unsichtbar, solange nichts heruntergeladen wird. Vorschau ohne Download:
`http://localhost:8765/?demo` (zeigt den Abschluss mit Konfetti alle 25 Sekunden).

## Anpassen

Farben, Größen und Schrift stehen im `<style>`-Block oben in `overlay.html`. Nach Änderungen in OBS bei der
Quelle auf *Cache der aktuellen Seite aktualisieren* klicken. Eigener Steam-Ordner: in `Overlay-starten.bat` die
Zeile `set "STEAM="` ausfüllen, oder beim Start `python server.py --steam "D:\Games\Steam"` nutzen.

## Fehlersuche

| Problem | Lösung |
| --- | --- |
| Browserquelle bleibt leer | `http://localhost:8765/api/status` im normalen Browser öffnen. Kommt dort kein Text, läuft der Server nicht. |
| „Port 8765 ist belegt“ | Das Overlay läuft schon (z. B. per Skript **und** `.bat`). Eines davon beenden. |
| Nichts erscheint trotz Download | Steam-Ordner wird nicht gefunden: siehe „Anpassen“. |
| Python nicht gefunden | Python neu installieren, Haken bei „Add python.exe to PATH“ setzen, PC neu starten. |
| Prozent weichen leicht von Steam ab | Steam schreibt seinen Fortschritt nur ruckweise in Dateien. Der Wert wird live aus den Schreibzugriffen berechnet und kann leicht abweichen. |

Beim Laufen schreibt der Server Rohdaten in `samples.log` (nur lokal, nicht im Repository). Wenn du einen Fehler
meldest, hilft ein Auszug daraus.

## Einschränkungen

- Nur Windows.
- Der Fortschrittswert ist eine Berechnung aus Steams Festplattenzugriffen und kein offiziell von Steam
  geliefertes Live-Signal.
- Inoffizielles Projekt, **nicht verbunden mit Valve, Steam oder dem OBS Project**.

## Lizenz

[MIT](LICENSE)

---

## English summary

An OBS browser-source overlay that shows your running **Steam download live on stream**: game banner as faded
background, progress bar following Steam's "Patching files" percentage, network/disk graph, time remaining and a
finish banner with confetti.

A small local Python server reads Steam's own files and measures network traffic and Steam's disk writes; OBS
displays it at `http://localhost:8765/`. Windows only. Requires Python 3.12+ (with "Add python.exe to PATH").
Start with `Overlay-starten.bat`, or add `obs_launcher.py` in OBS under *Tools → Scripts*. Browser source: width 800,
height 330, 60 FPS. A German step-by-step guide is in [`LIESMICH.txt`](LIESMICH.txt).

Unofficial, not affiliated with Valve, Steam or the OBS Project. Written with the help of AI (Claude by Anthropic)
and tested by the author.
