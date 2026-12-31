# Arbeitsstand für Claude Code · Q8 bis Q14

Diese Datei wird während der Umsetzung fortgeschrieben. Der leere Ausgangsstand enthält keine Testergebnisse. Anleitung und Kriterien stehen in [Abarbeitungsplan.md](Abarbeitungsplan.md). Historische Befunde sind im [Diagnosebericht](Pruefpaket/Diagnosebericht.md) festgehalten.

## Aktuelle Übergabe

| Angabe | Stand |
|---|---|
| Sitzung, Datum, Uhrzeit und Zeitzone | — |
| Branch, vollständiger SHA und Version | — |
| Bereits vorhandene lokale Änderungen | — |
| Eigene geänderte und neue Dateien | — |
| Python, HA, Node, Playwright und relevante Besonderheiten | — |
| Letzter abgeschlossener Schritt mit Nachweis | — |
| Letzter ausgeführter Test und Ergebnis | — |
| Offene Risiken und externe Voraussetzungen | — |
| Nächster Teilauftrag | S0.1 |
| Nächster konkreter Schritt | Projekt und Arbeitsbaum mit `git status --short --branch` und `git rev-parse HEAD` prüfen. |

Verwende **offen**, **in Arbeit**, **belegt**, **teilweise**, **blockiert** oder **entfällt**. Bei „belegt“ immer die Quelle und den Stand angeben. Bei „entfällt“ den fachlichen Grund nennen. „Blockiert“ braucht eine konkrete fehlende Voraussetzung. Auf dem aktuellen Stand bereits erfüllte Anforderungen ebenfalls mit Beleg kennzeichnen.

## Teilaufträge

| ID | Schritt | Status | Nachweis oder nächster Schritt |
|---|---|---|---|
| [S0.1](Abarbeitungsplan.md#s0) | Inventar und Arbeitsumgebung | offen | — |
| [S0.2](Abarbeitungsplan.md#s0) | Die Zusatzfälle einzeln nachstellen | offen | — |
| [Q8.1](Abarbeitungsplan.md#q8) | Einen aussagekräftigen Regressionstest schaffen | offen | — |
| [Q8.2](Abarbeitungsplan.md#q8) | Den tatsächlichen Speicherinhalt verifizieren | offen | — |
| [Q8.3](Abarbeitungsplan.md#q8) | Parallelität, Ablauf und Wiederanlauf prüfen | offen | — |
| [Q8.4](Abarbeitungsplan.md#q8) | Portfreigaben und VPN-Geräte untersuchen | offen | — |
| [Q9.1](Abarbeitungsplan.md#q9) | Widerruf und erneute Zustimmung | offen | — |
| [Q9.2](Abarbeitungsplan.md#q9) | API und Anzeige müssen dasselbe aussagen | offen | — |
| [Q9.3](Abarbeitungsplan.md#q9) | Verlust der Zuordnung vor einer Löschung | offen | — |
| [Q9.4](Abarbeitungsplan.md#q9) | Tagesgrenze über Neustarts erhalten | offen | — |
| [Q9.5](Abarbeitungsplan.md#q9) | Wiederholtes Einlesen nach Abbruch | offen | — |
| [Q9.6](Abarbeitungsplan.md#q9) | Bestehende Datenschutzregeln erneut prüfen | offen | — |
| [Q10.1](Abarbeitungsplan.md#q10) | Ausgangszustand der betroffenen WLANs bestimmen | offen | — |
| [Q10.2](Abarbeitungsplan.md#q10) | Abbruch und Rückweg messbar machen | offen | — |
| [Q10.3](Abarbeitungsplan.md#q10) | VM-Prüfung vorbereiten und getrennt ausweisen | offen | — |
| [Q10.4](Abarbeitungsplan.md#q10) | F7 für die übrigen Funktionen schließen | offen | — |
| [Q11.1](Abarbeitungsplan.md#q11) | Die neueste Geräteliste sichtbar halten | offen | — |
| [Q11.2](Abarbeitungsplan.md#q11) | Fehlende Bestätigung von eindeutiger Ablehnung unterscheiden | offen | — |
| [Q11.3](Abarbeitungsplan.md#q11) | Sieben Lesewege einzeln prüfen | offen | — |
| [Q11.4](Abarbeitungsplan.md#q11) | Tests der Expertenansicht abschließen | offen | — |
| [Q11.5](Abarbeitungsplan.md#q11) | Genau die ausgelieferten Dateien prüfen | offen | — |
| [Q12.1](Abarbeitungsplan.md#q12) | Einen einzelnen Router vollständig abmelden | offen | — |
| [Q12.2](Abarbeitungsplan.md#q12) | Zählungen auf weitere Module ausdehnen | offen | — |
| [Q13.1](Abarbeitungsplan.md#q13) | Versionsmatrix festlegen und belegen | offen | — |
| [Q13.2](Abarbeitungsplan.md#q13) | Alle erforderlichen Prüfungen an denselben Stand binden | offen | — |
| [Q13.3](Abarbeitungsplan.md#q13) | Veröffentlichung ohne echte Veröffentlichung testen | offen | — |
| [Q14.1](Abarbeitungsplan.md#q14) | Einen konsistenten Korrekturstand prüfen | offen | — |
| [Q14.2](Abarbeitungsplan.md#q14) | Praxisabnahme zur späteren Freigabe vorbereiten | offen | — |
| [Q14.3](Abarbeitungsplan.md#q14) | Offene Punkte aus Q1 bis Q7 nachführen | offen | — |
| [Q14.4](Abarbeitungsplan.md#q14) | Abschlussbericht und Freigabeempfehlung | offen | — |

## Nachweis je Teilauftrag

Kopiere den folgenden Abschnitt je Kennung. Verweise aus der Tabelle darauf. Bei einem Sitzungswechsel alte Nachweise aufbewahren und die aktuelle Übergabe oben erneuern.

### Kennung und Kurzbeschreibung

- Geprüfter Stand und Umgebung
- Erwartetes Verhalten und beobachtete Abweichung
- Reproduktion vor der Korrektur, Befehl und Ergebnis
- Ursache oder Grund für die Einstufung als bereits erfüllt
- Geänderte Dateien, Verhalten, Rückweg und verbleibende Grenze
- Gegenprobe mit demselben Befehl, Ergebnis und betroffene Folgeprüfungen
- Fehlende Nachweise und nächster ausführbarer Schritt

## Q10 · Ergebnisse der Routeränderungen

Für die Felder unten je Variante einen Beleg angeben. Bei ungewissem Ausgang Anzahl verändernder Befehle und zuletzt bestätigten Zustand festhalten.

| Vorgang | Rechte und Vorschau | Doppelauftrag | Abbruch vor Versand | Antwort verloren | Speicher und Reload | Endzustand und Rückweg |
|---|---|---|---|---|---|---|
| WLAN | — | — | — | — | — | — |
| Firewall | — | — | — | — | — | — |
| Portfreigabe | — | — | — | — | — | — |
| VPN und Fernzugriff | — | — | — | — | — | — |
| DHCP host | — | — | — | — | — | — |
| Firmware | — | — | — | — | — | — |

## Q11 · Wartezeiten

| Bereich | Route und Zeitgrenze | Keine Antwort | Späte Antwort | Erneuter Versuch | Karte verlassen |
|---|---|---|---|---|---|
| Konfiguration | — | — | — | — | — |
| WLAN-Analyse | — | — | — | — | — |
| Zeitreise | — | — | — | — | — |
| Traffic | — | — | — | — | — |
| Diagnose | — | — | — | — | — |
| Security | — | — | — | — | — |
| Internet-Protokoll | — | — | — | — | — |

## Q12 · Restzahlen je Modul

| Modul | Zyklen | Tasks | Timer | Listener oder Empfänger | Spätere Aufrufe | Zweiter Router |
|---|---|---|---|---|---|---|
| Configuration Manager | — | — | — | — | — | — |
| Router-Protokoll | — | — | — | — | — | — |
| Selbstheilung | — | — | — | — | — | — |
| WLAN-Automatik | — | — | — | — | — | — |
| Nachtruhe | — | — | — | — | — | — |

## Q13 und Q14 · Vergleichbare Nachweise

Die Tabelle je nach verfügbarer Version ergänzen. Fehlende Werte bleiben leer oder ausdrücklich offen. Keine Nullen für eine nicht ausgeführte Prüfung angeben.

| Prüfung | SHA und Versionen | Bestanden | Fehler | Skips | Warnungen | Beleg oder Hindernis |
|---|---|---|---|---|---|---|
| Python 3.13 · ältere HA-Reihe | — | — | — | — | — | offen |
| HA exakt an der Untergrenze | — | — | — | — | — | offen |
| Python 3.14 · Stable | — | — | — | — | — | offen |
| HA 2026.12.4 · Speicher | — | — | — | — | — | offen |
| HA 2027.1.0b0 · Speicher | — | — | — | — | — | offen |
| Aktuelle HA-Beta | — | — | — | — | — | offen |
| HA 2027.1.0 final | — | — | — | — | — | offen |
| Zusatzfälle aus der Diagnose | — | — | — | — | — | offen |
| Ruff und Formatierung | — | — | — | — | — | offen |
| HA-Importe und Abkündigungen | — | — | — | — | — | offen |
| TypeScript und Frontend | — | — | — | — | — | offen |
| Playwright und Dialoge | — | — | — | — | — | offen |
| Ausgelieferte Dateien DE/EN | — | — | — | — | — | offen |
| SNMP-Untergrenze | — | — | — | — | — | offen |
| MCP mit Abhängigkeit | — | — | — | — | — | offen |
| HACS | — | — | — | — | — | offen |
| hassfest | — | — | — | — | — | offen |
| OpenWrt-VM | — | — | — | — | — | offen |
| Release-Simulation | — | — | — | — | — | offen |
| GitHub-Läufe des Zielstands | — | — | — | — | — | offen |

## Praxisabnahme

Alle Praxisfälle sind für einen späteren freigegebenen Termin vorgesehen. Den schriftlichen Ablauf und die reale Durchführung getrennt markieren.

| Fall | Ablauf vorbereitet | Durchführung | Nachweis oder Hindernis |
|---|---|---|---|
| P1 · 24 Stunden rpcd | offen | ausstehend | [Messvorlage](Praxis-24h.csv) |
| P2 · Protokoll nach Tag 1 | offen | ausstehend | — |
| P3 · Protokoll nach Tag 7 | offen | ausstehend | — |
| P4 · Installation und Update | offen | ausstehend | — |
| P5 · Bedienung und Hilfsmittel | offen | ausstehend | — |
| P6 · Firewall und WLAN | offen | ausstehend | — |
| P7 · Ausfall und Wiederkehr | offen | ausstehend | — |

## Entscheidungen

| Entscheidung | Bewertung | Beleg, Vorbehalt und nächste Aktion |
|---|---|---|
| Lokal korrigiert je Paket | offen | — |
| Gezielter Patch vertretbar | offen | — |
| Qualitätsphase abgeschlossen | offen | — |
