<!-- =============================================================================
NEXUSWAVE-TEST
Copyright (C) JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
GPL-3.0-or-later - see LICENSE
============================================================================= -->

<p align="center">
  <img src="images/NEXUSWAVE_BANNER.svg" alt="NEXUSWAVE-TEST banner" width="100%">
</p>

# NEXUSWAVE-TEST

<p align="center">
  <a href="README.md">English</a> |
  <a href="README_spa.md">Español</a> |
  <b>Deutsch</b> |
  <a href="README_fra.md">Français</a> |
  <a href="README_ita.md">Italiano</a> |
  <a href="README_jpn.md">日本語</a> |
  <a href="README_zho.md">简体中文</a> |
  <a href="README_por.md">Português</a>
</p>

### Simulatoren, Konformitätsvektoren und Prüfstände von NEXUSWAVE

<p align="center">
  <img src="https://img.shields.io/badge/License-GPL--3.0--or--later-0284c7.svg" alt="License">
  <img src="https://img.shields.io/badge/Version-0.0.2-1d4ed8.svg" alt="Version">
  <img src="https://img.shields.io/badge/Maturity-scaffolding-94a3b8.svg" alt="Maturity">
</p>

---

**Stand:** Version 0.0.2. Über das Grundgerüst hinaus gibt es erste funktionierende Teile, nur mit automatischen Tests am PC erprobt; die übrigen unten beschriebenen Funktionen sind geplant. Nichts wurde auf echter Hardware erprobt.

| | |
|---|---|
| Tests | 100 (`unittest`) |

## Überblick

NEXUSWAVE ist eine modulare Plattform aus Knoten, Teilsystemen und Werkzeugen, um analogen UKW-Rundfunk zu erzeugen, zu verarbeiten, zu verteilen, zu überwachen und zu steuern. Sie arbeitet mit MPX im Basisband; sie erzeugt und verstärkt kein HF-Signal.

Werkzeuge, die Nachweise liefern, bevor es Hardware gibt: ein Knotensimulator, der Vertragsnachrichten erzeugt, Testsignale und der Plan der Prüfstände. Heute gibt es einen Knotensimulator und eine simulierte Kette mit deterministischen Szenarien und eingespeisten Fehlern (Paketverlust, Jitter, Taktabweichung, Begrenzer). Es ist eine Simulation: Signalvektoren und Prüfstand gibt es noch nicht.

## Bildschirmfotos

<p align="center">
  <img src="docs/screenshots/test-simulator.png" alt="Echte Ausgabe des Simulators: jede ausgegebene Meldung ist simuliert." width="100%">
</p>

<p align="center"><em>Echte Ausgabe des Simulators: jede ausgegebene Meldung ist simuliert.</em></p>

## Projektstatus

🟢 Fertig und geprüft · 🟡 Funktioniert mit bekannten Grenzen · 🟠 Teilweise oder ungeprüft · 🔴 Nicht vorhanden

| Bereich | Stand | Bedeutung |
|---|---|---|
| Software | 🟠 | Teilweise geschrieben: die ersten Teile sind da; die übrigen geplanten Funktionen fehlen. |
| Tests | 🟠 | Automatische Tests am PC mit erfundenen Daten; keine echten Geräte. |
| Hardware | 🔴 | Nichts lief auf echter Hardware. |
| Dokumentation | 🟠 | Acht README und erste Notizen; wächst mit dem Code. |

## Geplanter Umfang

- Simulierter Knoten, der Vertragsnachrichten sendet
- Testtöne und Signalvektoren für MPX, RDS und Audio
- Prüfstandsabläufe zum Testen von Knoten

## Architektur

<p align="center">
  <img src="images/architecture.svg" alt="NEXUSWAVE-TEST - Architektur" width="100%">
</p>

Hauptbestandteile: Node simulator, Signal vectors, Command line.

## Aufbau des Repositorys

<p align="center">
  <img src="images/repository-structure.svg" alt="NEXUSWAVE-TEST - Aufbau des Repositorys" width="100%">
</p>

## Erste Schritte

Repository klonen, dann Prüfung und Tests ausführen (Python 3.11 oder neuer; die übrigen Werkzeuge hängen von der Sprache des Repositorys ab):

```bash
git clone https://github.com/JuanenRac/NEXUSWAVE-TEST.git
cd NEXUSWAVE-TEST
python tools/nexuswave_ci_validate.py
python tools/nexuswave_project_tool.py build-test .
```

## Grundregeln

- Nichts hier ist auf echter Hardware validiert; Ergebnisse stammen aus Dokumenten, Tests oder Simulatoren.
- Kritische Schutzfunktionen sind physisch oder in einer unabhängigen Steuerung; keine Rolle und kein Befehl setzt sie außer Kraft, und jeder Knoten bleibt eigenständig.
- Am Prüfstand mit Kunstlast oder ohne HF-Stufe arbeiten und die Gesetze des Landes einhalten.

## Verwandte Repositorys

**NEXUSWAVE** besteht aus unabhängigen Repositorys. Jedes hat seine eigene Version, eigene Tests und ein eigenes README; das ist die ganze Familie:

* **[NEXUSWAVE-DOCS](https://github.com/JuanenRac/NEXUSWAVE-DOCS)** - Dokumentation, Marke und README-Generator von NEXUSWAVE
* **[NEXUSWAVE-CORE](https://github.com/JuanenRac/NEXUSWAVE-CORE)** - Gemeinsame Verträge, Modelle und Schemata von NEXUSWAVE
* **[NEXUSWAVE-API](https://github.com/JuanenRac/NEXUSWAVE-API)** - Versionierter HTTP-, WebSocket- und MQTT-Vertrag von NEXUSWAVE
* **[NEXUSWAVE-SDK](https://github.com/JuanenRac/NEXUSWAVE-SDK)** - Client-Bibliotheken der NEXUSWAVE-API
* **NEXUSWAVE-TEST** (dieses Repository) - Simulatoren, Konformitätsvektoren und Prüfstände von NEXUSWAVE
* **[NEXUSWAVE-AUDIO-DSP](https://github.com/JuanenRac/NEXUSWAVE-AUDIO-DSP)** - Wiederverwendbare DSP-Algorithmen sowie MPX- und RDS-Engine
* **[NEXUSWAVE-FIRMWARE](https://github.com/JuanenRac/NEXUSWAVE-FIRMWARE)** - Gemeinsame Embedded-Software der NEXUSWAVE-Knoten
* **[NEXUSWAVE-NODE-IP-MPX](https://github.com/JuanenRac/NEXUSWAVE-NODE-IP-MPX)** - IP-Audio zu Stereo-MPX und RDS
* **[NEXUSWAVE-NODE-RDS](https://github.com/JuanenRac/NEXUSWAVE-NODE-RDS)** - Knoten für die RDS-Erzeugung
* **[NEXUSWAVE-NODE-AUDIO-PROCESSOR](https://github.com/JuanenRac/NEXUSWAVE-NODE-AUDIO-PROCESSOR)** - Knoten für Audioverarbeitung und Quellenredundanz
* **[NEXUSWAVE-NODE-MONITOR](https://github.com/JuanenRac/NEXUSWAVE-NODE-MONITOR)** - Monitor und Analysator für Audio, MPX und RDS
* **[NEXUSWAVE-NODE-TRANSMITTER-CONTROL](https://github.com/JuanenRac/NEXUSWAVE-NODE-TRANSMITTER-CONTROL)** - Telemetrie, Alarme und autorisierte Steuerung von Sendern
* **[NEXUSWAVE-SERVER](https://github.com/JuanenRac/NEXUSWAVE-SERVER)** - API-Server von NEXUSWAVE
* **[NEXUSWAVE-NETWORK](https://github.com/JuanenRac/NEXUSWAVE-NETWORK)** - Transport, Erkennung und sichere Kommunikation
* **[NEXUSWAVE-MONITORING](https://github.com/JuanenRac/NEXUSWAVE-MONITORING)** - Telemetrie- und Alarmdienst des Servers
* **[NEXUSWAVE-UI](https://github.com/JuanenRac/NEXUSWAVE-UI)** - Gemeinsame Web-Komponenten und Designregeln
* **[NEXUSWAVE-STUDIO](https://github.com/JuanenRac/NEXUSWAVE-STUDIO)** - Webkonsole von NEXUSWAVE
* **[NEXUSWAVE-HMI-LOCAL](https://github.com/JuanenRac/NEXUSWAVE-HMI-LOCAL)** - Lokaler Touchscreen zur Bedienung
* **[NEXUSWAVE-HARDWARE](https://github.com/JuanenRac/NEXUSWAVE-HARDWARE)** - Elektronik, Mechanik und analoge MPX-Kette
* **[NEXUSWAVE-TOOLS](https://github.com/JuanenRac/NEXUSWAVE-TOOLS)** - Werkzeuge für Test, Diagnose und Wartung
* **[NEXUSWAVE-UPDATER](https://github.com/JuanenRac/NEXUSWAVE-UPDATER)** - Installiert und aktualisiert NEXUSWAVE auf einem Rechner
* **[NEXUSWAVE-ANDROID](https://github.com/JuanenRac/NEXUSWAVE-ANDROID)** - Fernbedienung und Überwachung auf Android
* **[NEXUSWAVE-IOS](https://github.com/JuanenRac/NEXUSWAVE-IOS)** - Fernbedienung und Überwachung auf dem iPhone
* **[NEXUSWAVE-WATCH-ANDROID](https://github.com/JuanenRac/NEXUSWAVE-WATCH-ANDROID)** - Zustand und Alarme auf einer Wear-OS-Uhr

## 👤 Autor

**JuanenRac (Electro Hobby 3D)** · electrohobby3d@gmail.com

## Lizenz

GPL-3.0-or-later. Siehe [LICENSE](LICENSE). Lizenzen von Drittcode vor der Wiederverwendung prüfen.
