# Code-Audit | OpenWrt Router für Home Assistant

**30. Dezember 2026 · [magicx78/ha-openwrt-router · 7c1f1cc](https://github.com/magicx78/ha-openwrt-router/commit/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb) · Manifest 1.85.0**

**Zuerst die Gateway-Auswahl korrigieren.** Im simulierten WAN-Ausfall behalten beide Router ihre Erreichbarkeit für Home Assistant. Die Topologie zeigt weiter den richtigen Hauptrouter. Fünf andere Module wählen denselben falschen Access Point. Wer die Ursache des Ausfalls sucht, bekommt dadurch ausgerechnet während der Störung widersprüchliche Hinweise.

**Zusätzlich vor dem nächsten Release prüfen** · Die vorhandene Suite dokumentiert eine offene Berechtigungsfrage bei internen Modulschlüsseln. Der strikte Erwartungstest schlägt auch im isolierten Lauf weiterhin fehl. Details stehen im Abschnitt zu Berechtigungen.

## Was belegt ist

| Priorität | Befund | Neue Prüffälle | Konsequenz |
|---|---|---:|---|
| P1 | Hauptrouter wird bei WAN-Verlust verwechselt | 5 Abweichungen | Falsche Zuordnung in fünf Modulen |
| P1 | Alte WLAN-Messung löst aktuelle Diagnose aus | 1 Abweichung, 1 Kontrolle bestanden | Nutzer sucht am falschen Ort |
| P1 · Entscheidung | Netz-Ampel meldet Grün bei fehlender Internetbestätigung | 1 Abweichung, 1 Kontrolle bestanden | Tests und Anleitung versprechen unterschiedliche Dinge |
| P2 | Abgeschlossener Vorfall landet in neuer Woche | 1 Abweichung | Zusätzlicher kritischer Vorfall mit null Sekunden |
| P2 | Zeitumstellung verfälscht Tagesauswahl | 2 Abweichungen, 1 Kontrolle bestanden | Vergleichsbasis für Verbrauch verschiebt sich |

P1 bedeutet hier, dass eine Anzeige die Fehlersuche unmittelbar fehlleiten kann. P2 betrifft die Genauigkeit von Rückblicken. Die zehn Abweichungen verteilen sich auf vier reproduzierbare Fehler und eine offene Produktentscheidung. Die Prioritäten bewerten die Nutzerwirkung.

## 1 · Warum fünf Module den Hauptrouter verlieren

Die [Knoten-ID](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/topology_diagnostic.py#L283-L292) entsteht aus MAC-Adresse oder ersatzweise Hostname und Host-IP. Die [Topologie](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/topology_mesh.py#L2094-L2117) speichert die letzte eindeutige Gateway-Zuordnung unter dieser ID. [Die Rollenlogik](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/topology_mesh.py#L148-L213) soll bei Verlust der WAN-Verbindung auf diese Erinnerung zurückgreifen.

[Verbrauch](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/usage_views.py#L69-L76), [Portfreigaben](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/port_openings_views.py#L59-L63), [Internethilfe](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/internet_help.py#L315-L324), [DHCP](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/dhcp_engine.py#L237-L246) und [Firewall](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/fw_engine.py#L293-L302) suchen im selben Speicher mit der HA-Eintrags-ID. Ein passender gespeicherter Schlüssel fehlt. Wenn beide Geräte einen konfigurierten, unverbundenen DHCP-WAN-Anschluss melden, entscheidet die Reihenfolge der Kennungen.

**Nachweis.** Der Test speichert zuerst „z-gw“ mit verbundenem WAN. „a-ap“ hat ein ungenutztes WAN. Nach dem Ausfall bleiben die Routerdaten beider Geräte verfügbar. Das Ergebnis ist bei allen fünf Helfern `['a-ap']`, während die Topologie „z-gw“ als Gateway führt. Bei [Portfreigaben](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/port_openings_views.py#L141-L161) bestimmt diese Auswahl, welche Router abgefragt werden. Ein Schreibvorgang auf dem falschen Gerät wurde weder ausgeführt noch nachgewiesen.

**Gegenprobe mit vier Routern.** In einem separaten Python-Prozess habe ich mit [mesh_switch_kit](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/tests/mesh_switch_kit.py#L169-L175) drei vollständige Aufrufe von `build_mesh_snapshot` ausgeführt. Alle vier simulierten Geräte waren geladen und erreichbar. Jedes hatte ein DHCP-WAN, nur der Hauptrouter hatte anfangs und am Ende einen WAN-Link. Die Tabelle ordnet die MACs der Topologie zur besseren Lesbarkeit den Testnamen zu.

| Zustand | Topologie | Verbrauch, Portfreigaben, Internethilfe, DHCP und Firewall |
|---|---|---|
| WAN verbunden | entry_gw | alle fünf wählen entry_gw |
| WAN getrennt | entry_gw | alle fünf wählen entry_ap1 |
| WAN wieder verbunden | entry_gw | alle fünf wählen entry_gw |

Beim Übernehmen der Tests die Testisolierung beachten. [Die Projekt-Fixture](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/tests/conftest.py#L589-L595) ersetzt das Dictionary im Topologiemodul. Andere Module importieren teilweise einen direkten Verweis darauf. Ein gemeinsamer Zugriff über das Modul vermeidet, dass Tests versehentlich verschiedene Speicher prüfen. Die Gegenprobe lief unabhängig von pytest und bestätigt den Fehler auch mit gemeinsamem Speicher.

**Korrektur.** Eine gemeinsame Funktion soll die Rollen mit der Knoten-ID ermitteln und das Ergebnis für Verbraucher auf die HA-Eintrags-ID zurückführen. Bei fehlenden Daten den bisherigen Rückgriff auf das Internetprotokoll erhalten. Test mit umgekehrter Reihenfolge, zwei Gateways, fehlender MAC und Wiederanlauf ergänzen. Keine höheren Abfrageraten nötig.

## 2 · Ein alter Empfangswert wird zur aktuellen Ursache

In [find_device](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/internet_help.py#L438-L487) genügt bei der ersten WLAN-Zuordnung, dass bislang kein anderer Treffer vorliegt. So bleibt ein alter Wert von −87 dBm auch bei `last_update_success=False` erhalten. [Die Auswertung](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/internet_help.py#L154-L179) meldet anschließend `weak`, obwohl die separate Prüfung nur die Erreichbarkeit des Routers und den Internetzugang bestätigt hat. Mit frischem Wert ist die gleiche Warnung korrekt.

**Korrektur.** Aktive Warnungen an einen aktuellen Messwert koppeln. Die letzte bekannte Zuordnung darf in der Historie stehen. Für Einsteiger passt „Der Router antwortet wieder. Für die WLAN-Stärke fehlt noch eine aktuelle Messung.“ Experten sehen Quelle, Zeitpunkt und letzten Messwert. Im Panel verwirft [receptionOf](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/frontend/topology/src/simple/simpleModel.ts#L92-L98) veraltete Daten bereits. [Die Warnregel](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/frontend/topology/src/useAlerts.ts#L168-L181) und [der Gerätezähler](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/frontend/topology/src/simple/SimpleView.tsx#L300-L308) sollten dieselbe Unterscheidung verwenden.

## 3 · Welche Aussage darf Grün treffen?

Zwei Stichproben im Abstand von 60 Sekunden, WAN-Link aktiv, externer Test bisher ohne Erfolg. Das [Internetprotokoll](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/internet_log.py#L44-L53) berichtet `unmeasured`. Die [Entität](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/lamp_entities.py#L126-L137) gibt `no_test` an [assess](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/lamp_model.py#L90-L99) weiter. Das Ergebnis lautet `green/ok`, sobald ein Hauptrouter bekannt ist und keine höher priorisierte Warnung vorliegt.

Der [bestehende Test](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/tests/test_network_light.py#L53-L60) fordert dieses Verhalten explizit. Die [Anleitung](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/docs/network-light.md#L63-L75) verlangt eine Messung. Der neue Test prüft die strengere Lesart der Anleitung. Die Abweichung zeigt einen Widerspruch im Produktvertrag. Geprüft wurde die Entscheidung des Modells vor den Zeitverzögerungen der physischen Lampe.

**Empfehlung.** Wenn Grün die Internetverbindung bestätigt, muss ohne Beleg der Zustand unbekannt bleiben. Wenn Grün nur das Fehlen einer erkannten Störung ausdrückt, müssen Hilfetext und Oberfläche das deutlich sagen. Bei jeder Änderung `unclear` mit möglichem Datenverkehr gesondert bewerten und vorhandene Automationen, Neustarts und Verzögerungen absichern. Eine fehlende Messung allein rechtfertigt keinen roten Alarm.

## 4 · Wochenwechsel

Ein kritischer Vorfall endet am Montag, 28.12.2026, um exakt 00:00 UTC. [Der Wochenbericht](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/weekly_model.py#L339-L357) verwirft nur abgeschlossene Ereignisse mit `end < since`. In der neuen Woche erscheint dadurch ein kritischer Vorfall mit null Sekunden.

**Korrektur.** Für Zeitintervalle gilt [Beginn, Ende). Ein bereits am Wochenanfang beendetes Intervall hat keinen Anteil an der neuen Woche. Echte Punktereignisse separat behandeln. Gegenprobe mit einem um 00:00:01 Uhr endenden Vorfall, der genau eine Sekunde beitragen muss.

## 5 · Vergleichstage bei Zeitumstellung

Die [Verbrauchsdokumentation](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/docs/internet-usage.md#L27) verlangt mindestens 80 Prozent Messabdeckung. [day_rows](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/usage_model.py#L63-L93) rechnet mit einem festen 24-Stunden-Tag. Die folgenden Beispiele beziehen sich auf Europe/Berlin.

| Datum | Messzeit | Tageslänge | Abdeckung | Erwartet | Ergebnis |
|---|---:|---:|---:|---|---|
| 29.03.2026 | 19 h | 23 h | 82,6 % | aufnehmen | verworfen |
| 25.10.2026 | 19,5 h | 25 h | 78,0 % | verwerfen | aufgenommen |
| 29.12.2026 | 20 h | 24 h | 83,3 % | aufnehmen | aufgenommen |

**Korrektur.** Zeitstempel zweier lokaler Mitternächte in der HA-Zeitzone voneinander abziehen. Der [Wochenbericht](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/weekly_model.py#L405-L417) verwendet dieses Verfahren bereits. Beide [Verbrauchsaufrufe](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/usage_views.py#L218-L254) müssen dieselbe Zeitzone übergeben. Im mitgelieferten Test dient Berlin als Referenz für das erwartete Ergebnis. Die geprüfte Funktion hat bisher keinen Zeitzonenparameter.

## P1 · Berechtigungen für interne Modulschlüssel

Der bereits im Projekt enthaltene [strikte Erwartungstest](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/tests/test_core_module_key_caller.py#L54-L76) bleibt auch einzeln mit `python -m pytest -q -rx tests/test_core_module_key_caller.py` auf `xfail`. Der Kontrolltest besteht. An der [internen API](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/config_api.py#L1142-L1169) wird die Registrierung des genannten Moduls geprüft. Die Zuordnung zum tatsächlich anfragenden Modul ist im geprüften Stand unvollständig. Das betrifft die Trennung von Modulen, die sich eine interne API im selben Prozess teilen. Aus dem Test lässt sich kein Fernzugriff durch einen Nutzer des Panels ableiten.

**Empfehlung.** Die Berechtigung an die tatsächliche Registrierung des jeweiligen Moduls binden. Bestehende legitime Aufrufer gemeinsam umstellen und die Stabilität bisheriger Pseudonyme testen. Die vorhandene negative Prüfung nach nachgewiesener Korrektur als regulären Regressionstest weiterführen. Schlüsselmaterial gehört weder in Logs noch in den Prüfbericht. Dieser bereits bekannte Punkt ist getrennt von den vier neu reproduzierten funktionalen Fehlern zu bewerten.

## Bedienung und Berechtigungen

Drei weitere Punkte aus der vorherigen Panelprüfung desselben Stands sind unabhängig von den 13 Python-Fällen relevant.

- [Warnungen](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/frontend/topology/src/useAlerts.ts#L27-L43) melden bei einem unerreichbaren Hauptrouter einen Internetausfall. [Einfach](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/frontend/topology/src/simple/simpleModel.ts#L23-L35) meldet „Unbekannt“. Die zweite Aussage ist ohne weitere Messung belastbarer.
- [Die AP-Warnung](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/frontend/topology/src/useAlerts.ts#L143-L153) erklärt 31 Geräte bereits zur Überlastung. „Viele Geräte verbunden“ beschreibt den Messwert. Eine Überlastdiagnose braucht weitere Hinweise wie anhaltend hohe Funkkanalbelegung und schlechtere Antwortzeiten.
- [Neue Geräte](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/frontend/topology/src/newcomers/newModel.ts#L43-L77) kann bei vermuteter Identität „Kein fremdes Gerät“ anzeigen. Bei unbestätigter Sperre wäre „Sperre angefordert, Bestätigung steht aus“ präziser. Lokale Erreichbarkeit und Internetzugang getrennt benennen.

Die [Panel-Freigabe](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/topology_panel.py#L105-L125) gilt für die gesamte Installation, sobald ein aktiver Eintrag sie für alle öffnet. Bei vier Routern reicht ein Haken. Der [deutsche Hilfetext](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/translations/de.json#L113) beschreibt die Reichweite bereits. Die untersuchte [Zugriffsprüfung](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/topology_panel.py#L251-L279) verlangt für Schreibzugriffe weiterhin Adminrechte. Sinnvoll wäre eine sichtbare Anzeige, welcher Eintrag die gemeinsame Freigabe aktiviert. Das ist eine bewusste Berechtigungsentscheidung. Es gibt hier keinen Nachweis eines unbefugten Schreibzugriffs.

## Testprotokoll und Grenzen

Geprüft wurde eine lokale Kopie des angegebenen Commits mit Python 3.13.11 und Home Assistant 2026.2.3. Weder Projektquellcode noch laufende Systeme wurden geändert. Die eigenen Tests verwenden echte Projektfunktionen mit simulierten Eingabedaten. Es gab keinen Test an den vier Cudy WR3000, keinen produktiven HA-Zugriff und keinen Penetrationstest. Der gezielte Review deckt keine vollständige Sicherheitsfreigabe ab.

| Prüfung | Ergebnis |
|---|---|
| Vorhandene Python-Suite | 17.185 bestanden, 20 übersprungen, 1 erwarteter Fehlschlag (xfail), 0 unerwartete Fehlschläge |
| Gezielte Auswahl u. a. für Panelrechte, Diagnosen, Konfiguration und Schutzfunktionen | 502 bestanden, 16 übersprungen, Teilmenge der Python-Suite |
| Ruff und Formatprüfung | bestanden, 298 Dateien formatiert vorgefunden |
| Frühere Panelprüfung auf demselben Stand | TypeScript bestanden, 1.346 Frontendtests und 34 Browserfälle mit simulierten Daten und lokalem Chromium bestanden |
| Zusätzliches Prüfskript | 3 Kontrollen bestanden, 9 Abweichungen zu vier Fehlern und 1 strittige Erwartung zur Ampel |

Der ergänzende Lauf mit ausgewiesenen Gründen ergab 17 ausgelassene Tests für neuere HA-LLM-Klassen, zwei umgebungsabhängige Netzwerkfälle und einen Windows-spezifischen Test. Die vollständige Versionsmatrix einschließlich Python 3.14 sowie die in der [TODO-Liste](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/TODO.md) geforderten Geräte- und Mobiltests bleiben offen.

**Testqualität.** Der Lauf meldete 84 Warnungen. Davon entfallen 69 auf einen nicht abgewarteten AsyncMock bei [coordinator.py](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/coordinator.py#L968-L973). Die [reale API-Methode](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/custom_components/openwrt_router/api.py#L1894) ist synchron. Zuerst die Testdoubles auf passende synchrone Methoden prüfen. Weitere Warnungen zu nicht abgewarteten Hintergrundaufgaben separat mit aktivierter Aufrufverfolgung untersuchen. Die Meldungen allein belegen keinen Ressourcenverlust im Produktivbetrieb.

### Reproduktion

Im Projektstamm in einer isolierten Umgebung mit den [Testabhängigkeiten des Projekts](https://github.com/magicx78/ha-openwrt-router/blob/7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb/.github/workflows/tests.yaml) und zusätzlich pytest-xdist ausführen. Für den letzten Befehl die mitgelieferte Datei neben den Projektordner legen oder ihren Pfad anpassen.

```bash
ruff check custom_components/
ruff format --check custom_components/
python -m pytest -n 4 tests/ -q --tb=short
python -m pytest -q ../test_openwrt_audit.py --tb=short
```

Der letzte Befehl hat auf dem geprüften Stand absichtlich fehlschlagende Erwartungen. Nach einer Korrektur die Tests nach Ursache in die vorhandenen Projektmodule übernehmen. Die strittige Ampelerwartung bis zur Entscheidung separat führen.
