# Prüfpaket zu v1.86.2

Der Diagnosebericht bewertet Stand 04c6004d vom 31.12.2026. Die Dateien in diesem Paket sind ergänzende Tests und keine Änderung der Integration. Für eine Wiederholung eine isolierte Kopie des Projekts am genannten Stand verwenden. Die Skripte benötigen dessen Testhilfen und Pakete. Keine produktive HA-Konfiguration, keine Router, keine Zugangsdaten.

## Wiederholung

1. Im Projekt die Regeln für die gemeinsame Testumgebung in CLAUDE.md lesen. Die drei Zusatzprüfungen liegen neben dieser Anleitung im Unterordner Pruefpaket. Starte die Befehle im Stamm des Repositories. Die reguläre Testsuite im Verzeichnis tests/ bleibt getrennt.
2. Python 3.14 mit der Projektumgebung für HA 2026.12.4 verwenden. Für einen exakten Vergleich immer die wirklich installierte Version festhalten. Die Projektumgebung installiert regulär die aktuell passende stabile Version.
3. Für HA 2027.1.0b0 eine eigene Testumgebung nach .github/workflows/ha-compat.yaml verwenden. Nicht die gemeinsame Umgebung auf die Beta umstellen.
4. Die Panelprüfung verwendet die gebauten Dateien unter frontend/dist der Integration. Playwright 1.63.0 muss unter Node 24 auflösbar und Chromium installiert sein. Bei einer separaten Playwright-Installation NODE_PATH auf deren node_modules setzen.

```bash
export PRUEFPAKET="$PWD/docs/plans/qualitaet-q8-q14/Pruefpaket"
export PYTHONPATH="$PWD/tests:$PWD"
export HA_OPENWRT_TEST_PY=3.14
scripts/test.sh info
scripts/test.sh -c pytest.ini -p conftest "$PRUEFPAKET/test_stabilitaet.py" -q -s --tb=short
scripts/test.sh -c pytest.ini -p conftest "$PRUEFPAKET/test_zwanzig.py" -q -s --tb=short
node "$PRUEFPAKET/panel-diagnose.cjs"
```

Für den zweiten Python-Stand im ersten Testbefehl nach der Versionskontrolle den Aufruf `scripts/test.sh` durch `/Pfad/zur/Beta/bin/python -m pytest` ersetzen. Die Befehle einzeln ausführen. Die Zusatzprüfungen in test_stabilitaet.py und panel-diagnose.cjs liefern am geprüften Stand absichtlich einen Fehlerstatus, sobald das beobachtete Verhalten vom formulierten Ziel abweicht. Sie sind unabhängig von der normalen CI. Übernimm geeignete Fälle gezielt in die Tests unter tests/ und führe diese anschließend mit dem normalen Projektskript ohne manuell geladenes conftest aus.

## Wie die Ergebnisse zu lesen sind

- test_stabilitaet.py prüft acht Fälle. Sie umfassen zwei bewusst nachgebildete Arten von Speicherfehlern und Gegenproben mit dem echten HA-Store und simuliertem Schreibfehler. Reproduziert wird das Neuladen der zuständigen Objekte aus dem Speicher. Die Tests starten weder einen realen Router noch einen vollständigen HA-Server neu.
- Die Widerrufstests setzen als überprüfbares Ziel eine wirksam bleibende Abschaltung oder eine eindeutige Fehlerantwort voraus. Bei Wahl eines anderen expliziten API-Vertrags die Erwartung fachlich überprüfen. Eine bloße Warnung zu nicht gespeicherten Meldungen erklärt den Zustand einer Zustimmung nicht.
- test_zwanzig.py führt die beiden vorhandenen Wiederholungsprüfungen zum Configuration Manager mit jeweils 20 Zyklen aus. Die normale Suite enthält dafür die Konstante ROUNDS = 5. Der frühere Projektbericht kann auf einem gesonderten Lauf beruhen.
- panel-diagnose.cjs stellt Seiten und API-Antworten in Playwright lokal bereit. Die beiden Fehlerfälle betreffen die deutsche 360-px-Ansicht. Die vier Kombinationen aus Sprache und Breite sind Startprüfungen mit Registrierung der Karten. Ein echter Browser-Cache nach einem HACS-Upgrade sowie die vollständige Bedienung aller Karten sind davon ausgenommen.
- Messwerte.txt enthält die gekürzten Testausgaben. Die Ausgabe der Fehlerszenarien und die Summen sind getrennt von den GitHub-Zahlen zu lesen. Weder echte Daten noch Logdateien einer Anlage sind enthalten.

## Auswahl aus den regulären Projekttests

```bash
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh lint
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh tests/test_heal_store_v1530.py tests/test_heal_c2_executor.py tests/test_background_leftovers_q2.py tests/test_store_write_fails.py tests/test_store_disk_full_housekeeping.py tests/test_store_disk_full_router_edits.py tests/test_firewall.py tests/test_wifi_password.py tests/test_status_four_routers.py tests/test_status_truth.py tests/test_llm_tools.py tests/test_log_privacy_q5.py tests/test_view_rights_contract.py tests/test_panel_brand_bundle.py tests/test_topology_card.py tests/test_unique_ids_snapshot_v1494.py tests/test_remote_access.py tests/test_conftest_udp_guard.py -q -rs --tb=short
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh tests/test_heal_entities_v1530.py::test_entities_read_the_engine_and_are_unavailable_without_it -q -o log_cli=true --log-cli-level WARNING
scripts/test.sh frontend
scripts/test.sh browser
```

Für die abschließende Bestätigung je Fehler zunächst den Ausgangszustand erfassen und anschließend genau denselben Test am Korrekturstand wiederholen. Danach die reguläre Testmatrix abwarten. Die Betriebsprüfungen aus dem Bericht brauchen eine getrennte Freigabe und eine geeignete Testanlage.
