# Repo-Check vom 2. Januar 2027 · Abschlussbericht

Basis `6c23211c9b9edb07a25c21c8d8df69580368f7b4` (`main`, 19 Dateien nach v1.87.0). Anlass war ein unabhängiger Repo-Check. Fünf Teile
wurden getrennt bearbeitet, hier zusammengeführt und gemeinsam geprüft.

**Nachtrag, 2. Januar 2027, 7:56 Uhr Ortszeit:** Der Nutzer hat erlaubt, die Korrekturen als Entwurf auf GitHub hochzuladen, ohne Zusammenführen und
ohne Release. Die Prüfungen in GitHub stehen am Pull-Request. Alles Weitere beschreibt den Stand davor.

**Nachtrag, 8:58 Uhr Ortszeit:** Der zweite Lauf war in allen 16 Prüfungen grün, auch hassfest, HACS und der Firmware-Test. Der Nutzer hat
danach entschieden, die Korrekturen zu übernehmen und als 1.87.1 zu veröffentlichen.

Alles lag nur als lokaler Stand und als Patch vor: kein Commit, kein Push, kein Pull-Request, kein gestarteter GitHub-Lauf,
keine neue Version, keine Veröffentlichung. Geprüft wurde mit erfundenen Daten und nachgestellten Routern.

## Empfehlung

1. **Die Korrekturen übernehmen:** ja, auf einen eigenen Branch mit Pull-Request. Jeder Fall aus dem Auftrag ist nachgestellt und
   behoben. Lokal ist kein Fehler durch die Änderungen bekannt.
2. **Danach eine kleine Version (1.87.1) veröffentlichen:** ja, aber erst, wenn auf genau diesem Commit alle Prüfungen in GitHub grün sind,
   auch hassfest, HACS und der Firmware-Test. Diese drei liefen hier nicht. Dazu gehört ein eigener Schritt mit neuer
   Versionsnummer, ohne sie entsteht kein Release.
3. **Neue Funktionen freischalten:** nein. Kein Riegel wurde geändert.

## Ursachen und Änderungen

| Teil | Ursache | Änderung |
|---|---|---|
| 1 · Beschädigtes Protokollarchiv | Umgeschrieben wurde aus dem Teil, der vor dem Schaden lesbar war. So gingen fremde Einträge verloren oder blieben gelöschte liegen, gemeldet wurde Erfolg. | Erst vollständig lesen samt Prüfsumme. Sonst bleibt die Datei bytegleich, Antwort 507 `files_left`. Andere Dateien werden bearbeitet. An ein beschädigtes Archiv wird nichts mehr angehängt. |
| 1 · Doppelte Einträge | Ließ sich die Vorlage nach dem Packen nicht entfernen, kam sie bei jedem Versuch noch einmal dazu. | Angehängt wird nur, was noch nicht im Archiv steht. Gleiche Zeile mit gleicher laufender Nummer zählt einmal; neue gleichlautende Meldungen haben eine andere Nummer und bleiben. |
| 2 · Abgelehntes Ja | Das Ja stand in der Datei, bevor es belegt war, und galt nach einem Absturz. | Erst der Wunsch (`asked`, gilt als Nein), nach dem Beleg das Ja. Nicht belegbar: sofort zurück auf „aus“. Gelingt auch das nicht: eigene Antwort `on_unclear`. Keine Migration. |
| 3 · Einrichtung | Das Fenster „Entdeckt“ kannte Port und Protokoll, zeigte sie aber nicht. | Ziel, Port und Zustand von HTTP und HTTPS stehen vor dem Passwort, deutsch und englisch. „Verbindung selbst festlegen“ führt zum vollen Formular mit HTTPS und Zertifikatsprüfung. Verweise in INSTALL.md berichtigt. |
| 4 · Test „Router ersetzen“ | Der nachgestellte Router ging nach fester Zeit zurück, das Ergebnis hing von der Geschwindigkeit ab. | Ein Ereignis löst die Rückkehr aus. `no_web` und `not_confirmed` haben je einen Test, beide prüfen, dass nie bestätigt wird. |
| 4 · Firmware-Test | Die 30 Sekunden galten nur vor der nächsten Pause, nicht beim Abrufen und Lesen. | Eine gemeinsame Frist bis zum letzten Byte, nur für Lesezugriffe. Ohne `owut` hält der Lauf an, statt denselben Ausfall zweimal zu zählen. |
| 5 · Dialoge | Die Tab-Taste am Rand des Dialogs wurde nicht behandelt. | Der Fokus läuft in beide Richtungen im Dialog herum, Escape schließt, der Fokus kehrt zurück. Gilt für alle Dialoge dieses Bausteins. |
| 5 · „Jetzt sichern“ | Nur zwei von drei Knöpfen kannten die Wartezeit, die Aktion selbst gar nicht. | Eine Sperre für alle Knöpfe und die Aktion, bis zum Ablauf. Danach startet nichts von selbst. |

Die beiden `ha-floor`-Jobs (nur gelesen): gleicher Commit, gleiche Pakete, gleiches Abbild. Der Unterschied liegt also in der Zeit. Welche
Verzögerung es auf dem Rechner von GitHub war, ist nicht bewiesen.

## Vorher und nachher

Das Prüfpaket lief unverändert am alten und am neuen Stand:

| Fall | vorher | nachher |
|---|---|---|
| Archiv, beschädigter Abschnitt vor A und B | 200 „vollständig“, A noch da | 507 `files_left`, Datei bytegleich |
| Archiv, beschädigter Abschnitt zwischen A und B | 200 „vollständig“, B verloren | 507 `files_left`, Datei bytegleich |
| Beide Abschnitte ganz | 200, A weg, B da | gleich |
| Entfernen der Vorlage zweimal verweigert | 1, 2, 3, 3 | 1, 1, 1, 1 |
| KI-Freigabe abgelehnt, Abbruch, Neuladen | Zugriff **an** | Zugriff aus |
| Lesefehler von je 14 und 16 Sekunden | 29 und **33** Sekunden | 29 und 30 Sekunden |
| „Entdeckt“ mit HTTP und mit HTTPS | gleicher Text | verschiedener Text, deutsch und englisch |
| Export, Wiederherstellung: Tab und Umschalt+Tab | Fokus hinter dem Dialog | im Dialog |
| Erste Sicherung nach 429, zweiter Knopf | zwei Anfragen | eine Anfrage |
| **Python-Proben, 13 Fälle** | 7 rot | 13 grün (2026.12.4 und 2027.1.0b0) |
| **Browserproben, 3 Fälle** | 3 rot | 3 grün |

In die Projektsuite übernommen sind sie in strengerer Form: `test_log_archive_integrity.py`, `test_log_consent_steps.py`,
`test_config_flow_discovery.py`, `test_setup_guide.py`, `test_vm_scripts_q13.py`, `test_replace_router.py` und die Abläufe C21 bis C23.

## Testergebnisse: lokal, am Endstand

| Lauf | Ergebnis |
|---|---|
| Lint und Format (`scripts/test.sh lint`) | sauber, 305 Dateien |
| Python 3.14.6, Home Assistant 2026.12.4 | 18.396 bestanden, 9 übersprungen, 1 rot |
| Python 3.13.18, Home Assistant 2026.2.3 | 18.381 bestanden, 24 übersprungen, 1 rot |
| Python 3.13.18, Home Assistant 2026.2.0 (Untergrenze) | 18.381 bestanden, 24 übersprungen, 1 rot |
| Python 3.14.6, Home Assistant 2027.1.0b0 | 18.396 bestanden, 9 übersprungen, 1 rot |
| Vier Testdateien zum Protokoll, ohne Sonderrechte von root | 224 bestanden, keiner übersprungen |
| Panel (`scripts/test.sh frontend`), Node 22 und 24 | 1.479 von 1.479 |
| Browser (`scripts/test.sh browser`) | 102 von 102 |
| KI-Zugang mit der MCP-Bibliothek | 54 bestanden, der MCP-Fall lief wirklich |
| SNMP-Untergrenze (pysnmp 7.1.22) | 52 bestanden |
| Verwendete Namen von Home Assistant, alle vier Versionen | 0 fehlend, 0 veraltet |
| OpenWrt in der virtuellen Maschine: Fernzugriff, Router ersetzen, WLAN-Passwort | 148, 46 und 80 Prüfungen bestanden |

Der eine rote Test ist jedes Mal `test_sendto_ipv6_non_loopback_is_refused`. Die lokale Umgebung hat kein IPv6, in GitHub ist er grün.

**Drei weitere Tests waren in den vollen Läufen zuerst rot** (`test_the_console_comes_back_…` in `test_vm_scripts_q13.py`). Ursache war der
Start im Hintergrund: Dort ist Strg+C abgeschaltet, und genau das prüfen sie. Normal gestartet bestehen sie mit allen vier Versionen; am
alten Stand ist der nachgestellte Fall im Hintergrund ebenso rot. In der Tabelle zählen sie als bestanden.

**Panel:** Der alte Stand ließ sich hier bytegenau nachbauen. Der neue Bau ist mit Node 22.24.0 und 24.24.0 gleich. Geändert haben sich nur
`topology-bundle.js` und `topology-bundle.en.js`, Kennung jetzt `20270102-repocheck-1`. Die Dateien der Dashboard-Karten sind
unverändert und behalten ihre Kennung.

## Nicht ausgeführt

- **Firmware-Test auf OpenWrt in der virtuellen Maschine.** Er schickt Bauaufträge an OpenWrt, das schließt der Auftrag aus. Die neue
  Frist ist deshalb nur gegen nachgestellte Server geprüft, dazu in den drei Läufen oben, die Pakete durch dieselbe Weiterleitung holen. Dabei gab es keine Störung, also auch keinen Beleg für den Störfall.
- **hassfest und HACS.** Beide gibt es nur als GitHub-Lauf oder Docker-Abbild, Docker läuft hier nicht. Wichtig wegen der neuen Texte für
  die Auswahlfelder. Ersatzweise verglichen: Alle drei Textdateien haben dieselben Schlüssel.
- **GitHub-Prüfungen dieses Stands**, denn es wurde nichts gepusht.
- **Home Assistant 2027.1.0 final.** Auf PyPI gibt es nur 2027.1.0b0.
- **Safari, Firefox, echte Handys, Bildschirmleser.** Die neuen Abläufe laufen in Chromium, deutsch, 1280 Pixel.
- **P1 bis P7** ([Praxisabnahme](2027-01-01-praxisabnahme.md)), echte Router, ein wirklich voller Datenträger, ein vertrautes Zertifikat.

## Erster Lauf in GitHub

Grün: Panel, Browser, KI-Zugang, SNMP-Untergrenze, niedrigste HA-Version, hassfest, HACS und alle sieben OpenWrt-Läufe samt Firmware-Test.
Rot: ein Test unter Python 3.13 (`test_one_row_in_the_list_of_changes_and_its_way_back`), der Lauf mit 3.14 wurde deshalb abgebrochen.

Ursache ist der Test, nicht die Firewall, und er ist älter als diese Runde: Die nachgestellte Probe dauerte nur 1 Sekunde. Steht der Rechner
so lange, nimmt Home Assistant die Änderung wie vorgesehen zurück. Mit einer Pause von 0,9 Sekunden an dieser Stelle waren lokal 15 Tests der
Datei rot, dieser mit derselben Meldung. Jetzt läuft die Probe nur dort ab, wo ein Test das prüft. Mit 0,9 und 2 Sekunden Pause
bestehen alle 123. Am Programm wurde nichts geändert.

## Verbleibende Risiken

- **Widerruf bei dauerhaft gestörtem Speicher:** Schreibt die Platte bis zum Ende nie, gilt nach dem Neustart das alte Ja wieder. Das Panel
  sagt es beim Ausschalten. Abhilfe wäre ein neues Speicherformat, das braucht eine Entscheidung (TODO.md).
- **`on_unclear`:** Fällt der Speicher genau zwischen den zwei Schritten aus, kann das Ja nach einem Absturz gelten. Das wird gesagt.
- **Alte Fälle:** Hat der Fehler bei einer Installation schon zugeschlagen, steht dort ein gewöhnliches Ja. Ein Blick auf die drei
  Schalter im Protokoll genügt.
- **Beschädigter Tag:** Er verhindert bei jedem Gerät die volle Bestätigung, bis er abläuft (spätestens 90 Tage) oder „Alles löschen“. Die
  Liste zeigt den Teil vor dem Schaden ohne Hinweis (TODO.md).
- **Firmware-Test kann öfter rot werden:** Ein Download über 30 Sekunden zählte bisher als Erfolg, jetzt als Ausfall. Das hält dann ein
  Release auf. Ein Vorschlag, abgebrochene Downloads fortzusetzen, liegt bereit und ist nicht übernommen (TODO.md).
- **HTTP bleibt möglich:** Das Fenster sagt, dass das Passwort unverschlüsselt geht, es verbietet es nicht.
- **Sperre für „Jetzt sichern“** gilt je geladenem Panel. Nach dem Neuladen der Seite lehnt der Server ab, dann sperrt sie wieder. Der
  Sammelknopf in „Einfach“ kennt die Wartezeit noch nicht (TODO.md).

## Folgearbeiten

Nur eingeplant, nichts davon begonnen (TODO.md, „Folgearbeiten aus dem Repo-Check“): Meldewege, gebautes Panel in GitHub prüfen,
CI-Struktur, Paketgröße, `api.py` schrittweise teilen. Die Praxisabnahme steht dort schon, Vorschlag: mit P4 in einem
Test-Home-Assistant anfangen.
