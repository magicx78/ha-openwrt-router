# OpenWrt Router · Nachprüfung der Qualitätsphase Q1–Q7

**Prüfstand 31.12.2026** · [v1.86.2](https://github.com/magicx78/ha-openwrt-router/releases/tag/v1.86.2) · [main, 04c6004d](https://github.com/magicx78/ha-openwrt-router/commit/04c6004d8838d3d234606238b6570e5e3e787521) · Vergleich mit [v1.86.0, c4ce652b](https://github.com/magicx78/ha-openwrt-router/compare/c4ce652b8bba186d1c748e66173d52b7bb4862fe...04c6004d8838d3d234606238b6570e5e3e787521)

## Entscheidung in Kürze

**Die Korrekturen sind weitgehend umgesetzt. Die Qualitätsphase bleibt offen.** Für weitere Funktionen mit Router-Schreibzugriff empfehle ich, die Entwicklungspause beizubehalten. Für eine gezielte Fehlerkorrektur ist der Stand eine gute Grundlage. Eine pauschale Rückkehr zu v1.86.0 empfehle ich nicht. Sie würde nachgewiesene Korrekturen an der Selbstheilung, der Firewall, dem Protokoll und den Zustandsanzeigen zurücknehmen.

| Was jetzt zählt | Entscheidung |
|---|---|
| Zeitlich begrenzter Fernzugriff | **Zuerst beheben.** Bei simuliertem Schreibfehler unter HA 2026.12.4 wurde ein Testzugang aktiv, dessen Abschaltzeit nach dem Neuladen fehlte. |
| Abschalten von Aufzeichnung und KI-Zugriff | **Im selben Korrekturzyklus beheben.** Die zuvor eingeschaltete Option war nach fehlgeschlagenem Speichern und Neuladen erneut aktiv. Stable und Beta betroffen. |
| WLAN-Passwort und Rücknahme | **Vor breiterer Nutzung klären.** Der im Projekt dokumentierte Sonderfall eines gerade startenden WLANs ist weiter offen. |
| Auslieferung | **Vor dem nächsten Versionssprung absichern.** Das Release v1.86.2 war bereits veröffentlicht, als die reguläre Testmatrix noch lief. |

**Für den laufenden Betrieb.** Bei Speicherwarnungen vorerst keine zeitlich begrenzten Freigaben neu anlegen oder verlängern. Bei schon genutzten Freigaben den Abschalttermin und den tatsächlichen Zustand kontrollieren. Nach einem Schreibfehler bei der Abschaltung von Protokoll oder KI die Einstellung nach Wiederherstellung des Speichers erneut prüfen, auch nach dem nächsten regulären Neustart. Die Fehler wurden in einer isolierten Testumgebung nachgestellt. Daraus lässt sich keine Aussage über eine bestimmte Anlage ableiten.

## 1. Was geprüft wurde

Ich habe die Änderungen von [PR 363](https://github.com/magicx78/ha-openwrt-router/pull/363) und [PR 364](https://github.com/magicx78/ha-openwrt-router/pull/364), den [Abschlussbericht](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/docs/plans/2026-12-31-qualitaetsphase-abschluss.md), die [offenen Aufgaben](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/TODO.md), den [Codevergleich](https://github.com/magicx78/ha-openwrt-router/compare/v1.86.0...v1.86.2), die Testquellen und die GitHub-Protokolle mit dem ursprünglichen Stabilisierungsplan abgeglichen. Der Vergleich umfasst 96 geänderte Dateien, darunter 29 Python-Dateien der Integration und 17 Dateien unter tests/. Die Freigabeschalter für Internet-Pause und Router-Ersatz bleiben geschlossen. Bei DHCP ist nur „host“ freigegeben. Die allgemeinen Schalter für schreibende und automatische Selbstheilung bleiben aus. Die Ausnahmen für bisherige Testgeräte wurden im Vergleich nicht erweitert.

**Umfang der eigenen Prüfung.** Getrennte lokale Kopie, synthetische Daten, temporäre Home-Assistant-Speicher, nachgestellte Router und Browser mit abgefangenen API-Antworten. Keine Änderungen am Projekt, an GitHub, einem echten Home Assistant oder einem Router. Keine vollständige unabhängige Wiederholung aller 17.000 Tests. Für die Vollmatrix dienen die GitHub-Protokolle als Nachweis. Die im Abschlussbericht genannte gesonderte Projektablage zu Q1–Q7 lag in der Prüfkopie nicht vor. VM-Zeitmessungen und ältere Anlagentests sind entsprechend als Projektangaben gekennzeichnet.

### GitHub Actions

| Lauf | Ergebnis | Einordnung |
|---|---|---|
| [Python 3.13 · HA 2026.2.3](https://github.com/magicx78/ha-openwrt-router/actions/runs/52993075420/job/164080321078) | 17.727 bestanden, 19 übersprungen, 1 Warnung | Deckt eine ältere HA-Reihe ab. Die in hacs.json genannte Mindestversion 2026.2.0 ist damit nicht exakt geprüft. |
| [Python 3.14 · HA 2026.12.4](https://github.com/magicx78/ha-openwrt-router/actions/runs/52993075420/job/164080320599) | 17.742 bestanden, 4 übersprungen, 8 Warnungen | Der frühere IPv6-Test besteht. Die Warnung „never awaited“ aus Q2 ist verschwunden. |
| [Frontend, Browser und SNMP](https://github.com/magicx78/ha-openwrt-router/actions/runs/52993075420) | 1.406 Frontend-Tests, 48 Browser-Tests, 52 SNMP-Tests bestanden | HACS und hassfest für denselben Hauptstand ebenfalls grün. |
| [Gesonderte HA-Prüfung](https://github.com/magicx78/ha-openwrt-router/actions/runs/52990669855) | 2026.12.4 und 2027.1.0b0 jeweils 17.742 bestanden und 4 übersprungen | Kein fehlender HA-Import. Eine Abkündigung zu DeviceInfo. Die finale HA-Version 2027.1.0 ist hier nicht geprüft. |

Der gesonderte Lauf verwendete `30bb8b46`, der Tag v1.86.2 zeigt auf `04c6004d`. Beide Git-Bäume haben die Kennung `85d08102a32aa35ccaf4169782579e9fbe59547a`. Damit stimmt der komplette versionierte Dateiinhalt überein. Das Schließen von [Issue 361](https://github.com/magicx78/ha-openwrt-router/issues/361) ist für den ursprünglichen Fehler nachvollziehbar.

### Eigene Gegenprüfungen

| Prüfung | Ergebnis |
|---|---|
| Ruff und Formatierung | Bestanden, 305 Python-Dateien bereits formatiert |
| Gezielte Auswahl aus 18 Testdateien, Python 3.14.10 und HA 2026.12.4 | 827 bestanden, ein umgebungsbedingter Skip zur Adressauflösung, sieben Warnungen |
| Zwei zusätzliche Q2-Läufe | Je 20 Zyklen für Neuladen und vollständiges Entladen bestanden. Im eingecheckten Test steht ROUNDS = 5. Für die eigene Gegenprobe habe ich den Wert ausschließlich zur Testlaufzeit erhöht. |
| Frontend | TypeScript und die 98 lokal gemeldeten Testdateien bestanden. Die Einzeltestzahl oben stammt aus GitHub. |
| Lokale Projekt-Browsertests | 48 von 48 bestanden. Der erste Start überschritt beim Laden das Zeitlimit. Der vollständige Wiederholungslauf bestand ohne Änderung am Code. |
| Ausgelieferte JavaScript-Dateien | Deutsch und Englisch, 360 und 1.280 px. Panel geladen, vier Kartentypen registriert, Sprachdateien und Versionsparameter korrekt geladen. Kein horizontales Überlaufen im geprüften Startbereich. Zwei zusätzliche Fehlerfälle im deutschen Mobilformat. |
| Eigene Python-Zusatztests | Acht Prüffälle je HA-Version. Auf 2026.12.4 acht Abweichungen, auf 2027.1.0b0 sieben Abweichungen und ein bestandener Fall. |

Die Zusatztests formulieren strengere Anforderungen für gezielt herbeigeführte Fehler. Mehrere Fälle betreffen dieselbe Ursache. Die Zahlen sind keine Fehlerquote und dürfen nicht zu den vorhandenen Projektprüfungen addiert werden.

## 2. Abgleich mit den sieben Arbeitspaketen

| Paket | Urteil | Nachweis und Restarbeit |
|---|---|---|
| **Q1 · Selbstheilung** | **Erfüllt für #361** | Der [Test mit echtem HA-Store](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/tests/test_heal_store_v1530.py#L761-L855) trennt Ausnahme und stillen Verlust. [Der Aufrufer](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/tests/test_heal_c2_executor.py#L1208-L1289) prüft null Routeraufrufe, Freigabe der Sperre und genau einen späteren Versuch. Die Korrektur ist substanziell. |
| **Q2 · Hintergrundaufgaben** | **Kernproblem behoben** | Zwei Test-Doubles wurden berichtigt. [Die neue Fixture](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/tests/conftest.py#L598-L632) erkennt ungestartete Coroutinen am Verursacher. Beim einzelnen Entladen läuft ein bereits gestarteter Leseaufruf noch bis zur Antwort oder zum Timeout. Vergleichbare Zählungen für weitere Module und den fehlgeschlagenen Start ergänzen. |
| **Q3 · Routeränderungen** | **Teilweise erfüllt** | [Firewall](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/tests/test_firewall.py#L1320-L1348) und [WLAN-Passwort](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/tests/test_wifi_password.py#L1213-L1237) behandeln unklare oder gemischte Ergebnisse besser. Zeitlich begrenzte Zugänge bei Speicherfehlern und das startende WLAN bleiben kritisch. Portfreigaben, VPN, DHCP und Firmware brauchen noch die komplette Abbruchmatrix. |
| **Q4 · Zustandsanzeigen** | **Weitgehend erfüllt** | [Vier-Router-Tests](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/tests/test_status_four_routers.py#L137-L243), getrenntes WAN, Alter der Messung, Wechsel des Zugangspunkts, ausgeschaltete WLANs und KI-Ausgabe sind abgedeckt. Im Browser bleibt ein gesonderter Fehler bei der zeitlichen Reihenfolge der Geräteliste. Ein echter Ausfall ist noch zu beobachten. |
| **Q5 · Protokoll und Datenschutz** | **Teilweise erfüllt** | [Schutztests](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/tests/test_log_privacy_q5.py) für IPv6, UDP, Löschung, Dateirechte, Fristen und reale Datenmenge sind vorhanden. Bei Ausfall der Einstellungsdatei oder des Speichers bestehen die nachfolgend nachgestellten Lücken. |
| **Q6 · Bedienung und Update** | **Teilweise erfüllt** | [Sechs neue Browserfälle](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/tests/browser/bedienung.test.mjs) prüfen Wartezeit, Doppeltipp und späte Antworten. Weitere Lesewege, Reihenfolge konkurrierender Antworten, Meldungen nach HTTP 504, echte Installation und Bedienhilfen bleiben offen. |
| **Q7 · Freigabe und Praxistest** | **Bericht vorhanden, Abnahme offen** | Der Projektbericht sagt ausdrücklich, dass Teil B nicht ausgeführt wurde. Die CI ist inzwischen belegt, die dortige Empfehlung für 1.86.1 ist historisch. Für die technische Freigabe fehlt außerdem die verbindliche Kopplung der Veröffentlichung an die Prüfergebnisse. |

## 3. Die wichtigsten Befunde im Detail

### A · Hohe Priorität · Ein zeitlich begrenzter Zugang kann seinen Abschalttermin verlieren

**Nachgestellt mit der echten Speicherklasse von HA und einem simulierten VPN-Schalter.** Der Zugang beginnt ausgeschaltet. Beim Speichern des Endzeitpunkts liefert der Dateischreiber einen simulierten Fehler „Datenträger voll“. Danach wird die Timer-Verwaltung neu angelegt und aus demselben Speicher geladen.

| Beobachtung | HA 2026.12.4 | HA 2027.1.0b0 |
|---|---|---|
| Testschalter eingeschaltet | Ja | Nein |
| Abschalttermin im Arbeitsspeicher | Ja | Nein |
| Abschalttermin neu aus Datei geladen | Nein | Nein, Öffnung abgelehnt |
| Sicherheitsziel erfüllt | **Nein** | **Ja** |

Bis einschließlich HA 2026.12 kann der HA-Store den Fehler nur protokollieren. [async_save_surely](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/store_guard.py#L79-L89) bemerkt nur weitergereichte Ausnahmen. [Der Schalter](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/remote_entities.py#L342-L348) vertraut anschließend auf den gespeicherten Termin. Die [Timer-Verwaltung](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/remote_timer.py#L109-L126) plant den Rückweg in Home Assistant. Der Router kennt das Ende selbst nicht.

Der Unterschied der HA-Versionen ist [bereits dokumentiert](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/docs/remote-access.md#L111-L125). Die Prüfung zeigt seine konkrete Folge nach dem Neuladen. Bei fehlender Speicherung und späterem Verlust des Arbeitsspeichers kann ein Zugang über die gewünschte Frist hinaus aktiv bleiben. Weder ein echter Zugang noch eine reale Ausfalldauer wurden gemessen.

**Korrektur und Abnahme** · Vor dem Öffnen die tatsächlich gespeicherte Frist für genau diesen Schalter bestätigen. Die Selbstheilung besitzt bereits ein [Vorbild zum Zurücklesen](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/heal_store.py#L1354-L1398). Eine Antwort aus einem Speicher-Cache allein genügt nicht. Bei fehlender Bestätigung den Schalter unverändert lassen. Erstes Öffnen, Verlängerung mit bestehendem Ende, konkurrierende Aufträge und Neustart separat testen. Dieselbe Annahme auch bei der Rückholkopie einer Portfreigabe und dem Eintrag eines neuen VPN-Geräts untersuchen. Für diese beiden Wege liegt hier nur der gemeinsame Codepfad als Hinweis vor.

### B · Hohe Priorität · Abschalten kann nach einem Neustart rückgängig sein

**Nachgestellt für „KI darf mitlesen“ und „Router-Meldungen aufheben“.** Die Option war zuvor bewusst aktiviert und gespeichert. Der Test schaltet sie aus und simuliert bis zum Entladen einen Schreibfehler. Nach erneutem Laden ist der vorherige Wert wieder aktiv.

| Rückmeldung | HA 2026.12.4 | HA 2027.1.0b0 |
|---|---|---|
| Anfrage zum Ausschalten | HTTP 200 | HTTP 200 |
| Feld für Speicherprobleme | leer | write_failed |
| Option nach dem Neuladen | wieder an | wieder an |

Die KI-Abfrage wurde im simulierten Admin-Kontext unmittelbar nach dem Widerruf abgewiesen. Nach dem erneuten Laden war sie wieder zugelassen. Voraussetzung ist die bereits bestehende Berechtigung und Konfiguration. Die Prüfung belegt keine Übertragung an einen KI-Anbieter und keinen Zugriff durch einen unberechtigten Benutzer.

[RouterLog.async_set](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/router_log_engine.py#L257-L271) ändert den laufenden Zustand vor dem Schreiben. [Die Speicherroutine](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/router_log_engine.py#L592-L616) kann einen Fehler vermerken, während [die HTTP-Antwort](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/log_views.py#L123-L133) den laufenden Zustand zurückgibt. [Das Panel](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/frontend/topology/src/log/LogSettingsPanel.tsx#L55-L68) spricht bei einem erkannten Fehler von nicht gespeicherten Meldungen. Dass eine Änderung der Zustimmung betroffen ist, bleibt unklar.

**Korrektur und Abnahme** · Widerruf sofort für die laufende Sitzung durchsetzen. Eine dauerhafte Bestätigung erst nach überprüfbarer Speicherung ausgeben. Bei Fehler den Status „Jetzt aus, nach Neustart möglicherweise wieder an“ sichtbar halten, kontrolliert erneut speichern und auf persistente Fehler hinweisen. Bei nicht vertrauenswürdigem Einstellungsstand sensible Funktionen ausgeschaltet lassen. Den Ausfall während der Deaktivierung und anschließende Erholung auf beiden HA-Reihen prüfen. Eine alte, unveränderte Datei kann nach einem Absturz allein keine zwischenzeitliche Änderung belegen. Genau deshalb darf die Oberfläche vorher keine dauerhafte Abschaltung bestätigen.

### C · Protokoll nach Datenverlust und Neustart

Die [drei offenen Vermutungen in TODO.md](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/TODO.md#L322-L327) lassen sich mit synthetischen Meldungen reproduzieren. Jede Zeile der Tabelle beschreibt einen eigenen Test.

| Störung | Gemessenes Verhalten | Nächste Änderung und Erfolgskriterium |
|---|---|---|
| Einstellungsdatei fehlt, Protokolldatei ist noch vorhanden | Die Gerätezuordnung ändert sich. Die Einzel-Löschung meldet 0 entfernte Einträge. Die alte pseudonyme Kennung bleibt gespeichert, der Problemstatus ist leer. | Verwaiste Bestände erkennen und die Grenze vor der Löschung erklären. Eine vollständige Löschung nur nach bewusster Entscheidung anbieten. Keine alten Gerätekennungen aus Rohdaten rekonstruieren. |
| Neustart am selben UTC-Tag | Zum Prüfen wurde die Grenze von 10.000 auf fünf normale Einträge reduziert. Vor dem Neustart waren es fünf, danach sieben. | Den [Tageszähler](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/router_log_engine.py#L356-L365) je Router und Tag laden oder aus dem Bestand bestimmen. Ein Neustart darf kein neues Tagesbudget erzeugen. |
| Zeile gespeichert, Leseposition ging verloren | Derselbe synthetische Eintrag erschien nach erneutem Einlesen zweimal auf der Platte und zweimal auf der Seite. | Die [Speicherreihenfolge](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/router_log_engine.py#L592-L616) mit einer wiederholbaren Übernahme absichern. Dieselbe Quellmeldung erscheint genau einmal. Zwei tatsächlich getrennte, gleichlautende Meldungen müssen unterscheidbar bleiben. |

Der erste Fall betrifft die Aussagekraft einer Löschung. Die beiden anderen beeinflussen Mengen und Auswertungen. Die Tests zeigen weder eine Überschreitung der 50-MB-Grenze noch eine Offenlegung von Klarnamen. Bei älteren Installationen beachten, dass die [IPv6-Korrektur](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/CHANGELOG.md#L28-L36) bereits gespeicherte Zeilen nicht nachträglich bereinigt.

### D · Browser mit ausgelieferten Dateien

**Veraltete Geräteliste.** Bei 360 px im deutschen Panel hielt der Test die erste Geräteantwort zurück. Nach dem nächsten Snapshot startete ein zweiter Abruf. Zunächst war „Neuer-Stand“ sichtbar. Nach Freigabe der alten Antwort zeigte dieselbe Liste ausschließlich „Alter-Stand“. Der [bestehende Test C2](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/tests/browser/bedienung.test.mjs#L49-L67) prüft den Hinweis nach einer langen Wartezeit. Er liefert denselben Snapshot und erzwingt diese Reihenfolge nicht.

[KnownDevices](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/frontend/topology/src/records/KnownDevices.tsx#L67-L92) prüft, ob die Komponente noch aktiv ist. Nach einem neuen [Zeitstempel](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/frontend/topology/src/simple/SimpleView.tsx#L364-L367) kann die ältere Anfrage weiterhin in den aktuellen Zustand schreiben. Pro Liste maximal einen laufenden Abruf erlauben oder alte Ergebnisse anhand einer Anfragenummer verwerfen. Ein sichtbarer Wiederholungsweg gehört zum Fehlerzustand.

**Auftrag mit HTTP 504.** Beim nachgestellten Aufwecken ging genau ein POST ab. Das Panel zeigte „Das Wecksignal ließ sich nicht senden. Versuche es in einer Minute noch einmal.“ und einen Wiederholungsknopf. Die Antwort belegt weder Erfolg noch Misserfolg. Es erfolgte keine automatische Zweitausführung. Der [spezifische Text für Aufwecken](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/frontend/topology/src/records/recordApi.ts#L72-L84) und der [Knopf](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/frontend/topology/src/records/WakeButton.tsx#L14-L24) brauchen eine eigene Behandlung. Das allgemeine Fehlerwörterbuch allein reicht dafür nicht.

**Vorgeschlagener Text** · „Home Assistant hat noch keine Bestätigung geliefert. Prüfe zuerst, ob das Gerät schon aufgewacht ist.“ Für andere Aktionen den jeweils passenden Zustand nennen. Der [Portassistent](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/frontend/topology/src/portassist/assistApi.ts#L93-L94) hat bereits einen entsprechenden Hinweis.

**Weitere offene Bedienpunkte.** Eigene Lesewege in Konfiguration, WLAN-Analyse, Zeitreise, Traffic, Diagnose, Security und Internet-Protokoll einzeln gegen ausbleibende Antworten testen. Dabei das Verhalten von „Lesen“ und „Ändern“ getrennt halten. Die [gemeinsame Grenze](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/frontend/topology/src/api.ts#L1055-L1058) betrifft GET. Aus dem Quelltext allein folgt kein Beleg für einen Hänger in jedem der sieben Module. Der Test aller Dialoge in „Experte“ brach laut Projektbericht nach 711 Eingaben ab. Für die Fortsetzung je Bereich einen Zwischenstand speichern.

### E · Rücknahme von WLAN-Änderungen

Der [offene VM-Befund](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/TODO.md#L300-L303) betrifft ein aktiviertes WLAN, das bei der Vorbereitung noch startet. Im [Vorbereitungscode](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/wifi_pass_shell.py#L193-L226) kommen nur bestimmte bereits beobachtete Zustände auf die Überwachungsliste. Ein noch startendes Netz kann fehlen. Laut Projekt blieb so ein Netz nach der Rücknahme neben einem Mesh stumm. Ich habe den Code überprüft, die OpenWrt-VM nicht selbst gestartet.

**Abnahme.** Vor dem Ändern auf den belastbaren Zustand aller betroffenen, aktivierten WLANs warten oder mit verständlichem Grund abbrechen. Bewusst abgeschaltete Netze und Funkverbindungen zwischen Routern separat behandeln. Nach Rücknahme sowohl den gespeicherten Stand als auch das tatsächliche Aussenden prüfen. Der [Firewall-Wächter](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/fw_shell.py#L36-L38) hat 180 Sekunden, der [WLAN-Wächter](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/custom_components/openwrt_router/wifi_pass_shell.py#L33-L35) 240 Sekunden. Der Bericht nennt 198 und 252 Sekunden bis zur beobachteten Rückkehr. Künftig getrennt protokollieren, wann der Wächter auslöst und wann der Dienst wieder nutzbar ist.

### F · Veröffentlichung und HA-Kompatibilität

| Ereignis am 31.12.2026 | UTC |
|---|---|
| [Release-Link für v1.86.2 ausgegeben](https://github.com/magicx78/ha-openwrt-router/actions/runs/52993075426/job/164086524841) | 15:57:04 |
| Reguläre Testmatrix, Python 3.14 abgeschlossen | 15:59:10 |
| Reguläre Testmatrix, Python 3.13 abgeschlossen | 16:02:53 |

Das Release hatte eine eigene bestandene Prüfung mit Python 3.14. Der [Workflow](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/.github/workflows/release.yaml#L57-L105) hängt nur von den eigenen Jobs test, hassfest und frontend ab. Damit ist das Rennen zwischen Veröffentlichung und Hauptmatrix real. Diesmal waren am Ende alle Prüfungen grün. Der Tag zeigt auf den richtigen Stand.

1. Vor dem Veröffentlichen dieselben Pflichtprüfungen für den zu veröffentlichenden Commit bündeln. Wiederverwendbare Workflows vermeiden doppelte, voneinander abweichende Testdefinitionen. Für den Release die konkrete Commit-ID anstelle des beweglichen Branch-Namens verwenden.
2. Python 3.13 für die noch unterstützte HA-Reihe beibehalten. Die exakte Mindestversion 2026.2.0 mit einem separaten, festgelegten Lauf belegen oder die veröffentlichte Supportaussage prüfen. Die neueste stabile HA-Version weiterhin getrennt testen.
3. Den Test [test_heal_entities_v1530.py, Zeile 517](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/tests/test_heal_entities_v1530.py#L513-L520) auf den bereits vorhandenen [info_dict-Helfer](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/tests/device_info_kit.py) umstellen. Ein isolierter Lauf dieses Tests erzeugte die Warnung zum ab HA 2027.12 entfallenden Vergleich. Der Test besteht heute. Ein Fehler im laufenden System ist dadurch nicht gezeigt.
4. Die HA-Prüfung mit der finalen Version 2027.1.0 nachholen, sobald verfügbar. Die [separate Kompatibilitätsprüfung](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/.github/workflows/ha-compat.yaml#L1-L14) läuft bei normalen Fix-PRs nicht automatisch. Für optionale KI-Funktionen einen Testlauf mit installierter MCP-Abhängigkeit ergänzen. Im regulären 3.14-Lauf war der Formatierungstest übersprungen.

## 4. Was vom alten Abschlussbericht übrig ist

| Punkt aus [F1–F10](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/docs/plans/2026-12-31-qualitaetsphase-abschluss.md#L85-L99) | Heutige Bewertung |
|---|---|
| F1 · CI | Erledigt. GitHub-Läufe und Dateiidentität geprüft. |
| F2 · Fehlerbehandlung beim Speichern | PR 364 behandelt die gemeldeten Ausnahmen. Die eigene Gegenprobe zeigt zusätzliche Anforderungen an dauerhafte Speicherung und Widerruf. |
| F3 · Python 3.13 | Sinnvoll für Altkompatibilität. Untergrenze noch präzisieren. |
| F4 · Experten-Dialoge | Offen. Mit wiederaufnehmbaren Teilprüfungen fortsetzen. |
| F5 · Geräte und HACS | Offen. Desktop-Chromium prüft weder Companion-App, Safari und Bildschirmleser noch den HACS-Updatepfad. |
| F6 · Echte Router | Offen. Kein 24-Stunden- oder Sieben-Tage-Nachweis für diesen Stand in den geprüften Unterlagen. |
| F7 · Andere Schreibpfade | Teilweise. Speicherausfälle besser abgedeckt. Fehlende Antwort nach dem Abschicken, gleichzeitige Aktionen und Neuladen je Funktion prüfen. |
| F8 · Weitere Module | Offen. Zuerst Protokoll und Selbstheilung, danach Kanalwahl und Nachtruhe auf verbliebene Tasks, Timer, Listener und Folgeaufrufe prüfen. |
| F9 · Technische Grenzen | Die drei Protokollfälle, eine überholte Geräteliste und die 504-Meldung sind jetzt nachgestellt. Die sieben individuellen Lesewege bleiben zu prüfen. |
| F10 · Finale HA-Version | Offen, die Beta allein genügt nicht. |

Zum Prüfzeitpunkt waren keine GitHub-Issues offen. Die 96 offenen Hauptpunkte in [TODO.md](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/TODO.md) verteilen sich auf 20 Nutzerentscheidungen oder persönliche Prüfungen, 63 Punkte für die echte Anlage, zwölf ohne echte Hardware und ein separates Vorhaben. Überschneidungen sind enthalten. Davon sind viele Wünsche oder Messungen. Für die nächste Freigabe haben die bestätigten Fehler Vorrang vor Tarifangabe, Gruppierung von Hinweisen oder neuen Funktionen.

## 5. Empfohlene nächste Runde

| Reihenfolge | Abgrenzung | Abschlusskriterium |
|---|---|---|
| 1 | Zeitlich begrenzte Zugänge | Auf beiden HA-Reihen ohne nachweisbar hinterlegtes Ende keine Öffnung. Vorherigen gültigen Termin bei fehlgeschlagener Verlängerung erhalten. |
| 2 | Zustimmungen und Protokoll | Kein unbemerkter Wiederbeginn. Fehlgeschlagene Einstellungsänderung sichtbar, erfolgreiche nach Neustart belegt. Danach Einzel-Löschung, Tagesgrenze und Doppelerfassung beheben. |
| 3 | WLAN-Vorbereitung und Rücknahme | Startendes WLAN, absichtlich ausgeschaltetes WLAN, Mesh und Funkwiederkehr in isolierter VM geprüft. Gemischter Endzustand wird je Router angezeigt. |
| 4 | Panel und Wartezeiten | Neueste Liste bleibt sichtbar. Keine Aufforderung zum blinden Wiederholen nach unbestätigtem Auftrag. Offene Lesewege und genaue Texte in DE/EN geprüft. |
| 5 | Release und Wiederholungstests | Freigabe an geprüften Commit gebunden. Pflichtprüfungen abgeschlossen, ausstehende Praxisfälle benannt. |

**Praxisabnahme getrennt planen.** Den [ursprünglichen Praxisplan](https://github.com/magicx78/ha-openwrt-router/blob/04c6004d8838d3d234606238b6570e5e3e787521/docs/plans/2026-12-31-qualitaetsphase-abschluss.md) korrigieren, bevor jemand danach arbeitet. Das Einschalten der Aufzeichnung ändert Einstellungen. Das Löschen von Testdaten und ein Neustart sind eigene Eingriffe. Die dortige Sammelbezeichnung „nur lesen“ trifft auf B2 und B3 nicht zu. Die Anweisung „Alles löschen“ eignet sich nicht als Standardreaktion auf einen Befund.

- **24 Stunden** · An freigegebenem Gateway und Access Point regelmäßig Prozess-ID, Speicher und offene Dateideskriptoren von rpcd, Poll-Dauer, Wiederholungen und Ausfälle erfassen. Gleiche Last vergleichen, Neustarts als Messunterbrechung markieren. Schwellen aus dem alten Plan sind Vorschläge, keine geräteübergreifenden Grenzwerte.
- **Tag 1 und Tag 7** · An einem Testbestand Größe, Bereinigung, Lücken und Löschung prüfen. Nur Summen und anonymisierte Ergebnisse dokumentieren. Eine Woche belegt keine 90-Tage-Frist.
- **Update** · In einer Testinstanz vom direkten Vorgänger und von einem älteren unterstützten Stand aktualisieren. Vorher und nachher Geräte, Entitätskennungen, Optionen, Beispielautomation und Browser-Cache vergleichen. Companion-App, Tastatur, Safari und Bildschirmleser getrennt abnehmen.
- **Schreibende Prüfungen** · Nur mit gerätebezogener Freigabe, lokaler Zugriffsmöglichkeit, Sicherung und Rückweg. Vor einem WLAN-Passwortwechsel alle tatsächlich betroffenen Router in der Vorschau prüfen. Eine gemeinsam genutzte SSID kann mehrere Geräte betreffen. Für Tests eines einzelnen Access Points ein isoliertes Testnetz verwenden.

**Freigabeempfehlung.** Zuerst die beiden Speicherrisiken und den offenen WLAN-Rückweg bearbeiten. Bis zur Gegenprobe keine Ausweitung schreibender Funktionen. Ein gezielter Patch zur Risikoreduktion kann vor Abschluss einer Messwoche ausgeliefert werden, wenn seine eigenen Abnahmekriterien erfüllt und verbleibende Grenzen klar benannt sind. Der Gesamtabschluss der Qualitätsphase setzt die ausstehenden Praxisnachweise voraus.
