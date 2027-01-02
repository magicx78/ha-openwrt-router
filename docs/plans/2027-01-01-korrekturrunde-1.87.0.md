# Korrekturrunde 1.87.0 · Abschlussbericht

Stand 1. Januar 2027. Basis `7a8072135747c2705edd6746698f0c280d3c836f` (`main`, Manifest 1.87.0). Anlass war eine unabhängige
Abschlussprüfung der Qualitätsphase Q8 bis Q14, die von der Freigabe abriet.

**Nachtrag, 20:53 Uhr Ortszeit:** Der Nutzer hat erlaubt, die Korrekturen als Entwurf auf GitHub hochzuladen, ohne Zusammenführen und ohne
Release. Die Prüfungen in GitHub stehen am Pull-Request. Alles Weitere beschreibt den Stand davor.

Alles lag nur als lokaler Stand und als Patch vor: kein Commit, kein Push, kein Pull-Request, kein gestarteter GitHub-Lauf, keine
Veröffentlichung, kein Versionssprung. Geprüft wurde nur mit erfundenen Daten, nachgestellten Routern und OpenWrt in einer
virtuellen Maschine. 1.87.0 ist nicht veröffentlicht, das neueste Release ist 1.86.2.

## Empfehlung

1. **Die Korrekturen übernehmen:** ja, auf einen eigenen Branch mit Pull-Request. Alle beanstandeten Fälle sind nachgestellt
   und behoben, am Endstand ist lokal kein Fehler durch die Änderungen bekannt.
2. **1.87.0 in der alten Fassung (7a80721) veröffentlichen:** nein. Lauf 53147744138 nicht neu starten. Er prüft den alten Stand und
   veröffentlicht ihn, wenn er grün wird.
3. **Den korrigierten Stand veröffentlichen:** erst, wenn auf genau diesem Commit alle GitHub-Prüfungen grün sind. Achtung: Der Push auf `main`
   durch das Zusammenführen startet den Release-Ablauf und veröffentlicht bei Grün von selbst.
4. **WLAN-Passwort an echten Routern (P6):** erst mit dem korrigierten Stand.
5. **Qualitätsphase abgeschlossen:** nein. Es fehlen Home Assistant 2027.1.0 final, ein grüner Release-Lauf und P1 bis P7.

## Ursachen und Änderungen

| Punkt | Ursache | Änderung |
|---|---|---|
| 1 · Befristeter Zugang (Q8) | Die längere Zeit stand schon in der Datei, bevor sie bestätigt war. Nach einem Absturz galt sie, obwohl sie abgelehnt worden war. | Das neue Ende steht zuerst neben dem alten (`asked`), erst nach dem Beleg an seiner Stelle. Neue Meldung `end_not_proven`, wenn die Zeit gilt, aber noch nicht sicher gespeichert ist. |
| 2 · Widerruf im Protokoll (Q9) | „Kein Zugriff auf die Datei“ galt als „keine Datei“, also als gespeichert. | Nur „Datei nicht gefunden“ zählt als leer. Alles andere: Antwort 507, der Schalter wird genannt, neuer Versuch nach einer Minute. |
| 3 · Löschen und Zählen (Q9) | Fehler beim Löschen wurden verschluckt. Der Lesestand wurde nicht mitgeschrieben. Eine Zeile zählte beim Speichern doppelt. | Nach dem Löschen wird nachgesehen: `files_left` oder `may_return` statt „gelöscht“. Lesestand wird sofort mitgeschrieben. Zeilen werden abgeglichen. Reste eines entfernten Routers werden angezeigt (`router_gone`), nie von selbst gelöscht. |
| 4 · WLAN-Passwort (Q10) | „Der Router sagt es nicht“ und „absichtlich aus“ waren derselbe Wert. Ein sendendes WLAN blieb unbeobachtet und konnte nach dem Rückweg stumm bleiben, auch auf echtem OpenWrt. | „Aus“ nur mit Beleg. Fehlt eine Angabe, wird höchstens zwölf Sekunden gewartet und dann vor jeder Änderung abgelehnt (`wifi_unclear`). Beobachtete und ausgelassene WLANs müssen zusammen alle ergeben. P6 im Praxisplan berichtigt. |
| 5 · Panel (Q11, PR 367) | Eine Antwort von vor dem Tipp galt als neu. Ein Ersatzwert galt als belegte Verbindung. Die Tarifwarnung kam bei getrennter Leitung und erst über 90 %. | Reihenfolge der Abrufe in rund 20 Karten. Marke `uplinkGuess`, damit „hängt an ihm“ nur mit Beleg erscheint. Warnung ab genau 90 %, nie bei getrennter Leitung. |
| 6 · Alte Rückrufe (Q12) | Nach dem Neuladen hat ein Router dieselbe ID. Die späte Antwort der alten Anmeldung wurde angenommen. | Verglichen wird die Anmeldung selbst. Beim Entladen wird die alte abgehängt (`detach`). |
| 7 · Firmware-Test (Q13) | HTTP 500 kommt von den Servern von OpenWrt, nicht von der Integration. | Das Testskript fragt höchstens dreimal nach, nur beim Lesen. Hält der Fehler an, bleibt der Lauf rot. Aufträge und Installationen werden nie wiederholt. |

Zu Punkt 7 gehören drei weitere Befunde. Der Test „beschädigter Download“ war auch bei HTTP 500 grün, jetzt muss die Prüfsumme der Grund
sein. „no shell on the serial console“ ließ sich mit einem verlorenen Anführungszeichen nachstellen; dass es in GitHub genau das war,
ist sehr wahrscheinlich, aber nicht bewiesen. `KeyError: 'confirm'` entsteht durch das `mkdir` der Rust-coreutils, echte Router sind nicht
betroffen, PR 367 hatte es schon behoben.

**Beim Zusammenführen gefunden und behoben:**

- Die Schalter des Protokolls hatten dieselbe Lücke wie die Nachtruhe. Neuer Browser-Ablauf C17, ohne den Schutz rot.
- Die OpenWrt-Tests zu WLAN-Passwort und „Router ersetzen“ liefen weiter, wenn ein Paket für den Test selbst nicht ankam, und meldeten
  Folgefehler. `/etc/apk/world` nennt ein Paket auch nach einem gescheiterten Download. Jetzt brechen sie mit dem Grund ab, weiter rot.

Kein Test wurde gelockert. Eine Erwartung wurde bewusst umgekehrt: Ein Funkmodul, das aufgegeben hat, steht jetzt bei den abgelehnten
Fällen (siehe unten). Angepasst sind außerdem nur Hilfen der Tests, mit denselben Erwartungen: `test_gateway_choice.py` meldet den Router über
`engine.attach` an, der nachgestellte Router in `test_wifi_password.py` nennt die Zahl der beobachteten WLANs, und `shApi.test.mjs` kennt die zwei
neuen gemeinsamen Dateien ohne Netzaufruf.
Es gibt keinen neuen Freigabeschalter.

## Zwei Änderungen im Verhalten

Beide betreffen das Ändern des WLAN-Passworts und lehnen jetzt ab, was vorher unbemerkt unbeobachtet blieb:

- **Funkmodul, das nach mehreren Versuchen aufgegeben hat.** Die Änderung würde es neu starten, und niemand hätte es beobachtet.
- **WLAN über mehrere Funkmodule (Wi-Fi 7 MLO) oder ohne vorhandenes Funkmodul.** Im zweiten Fall hilft es, dieses WLAN in LuCI
  auszuschalten oder zu löschen.

## Testergebnisse: lokal

Volle Läufe am Endstand mit allen fünf Teilen und neu gebautem Panel:

| Lauf | Ergebnis |
|---|---|
| Lint und Format (`scripts/test.sh lint`) | sauber |
| Python 3.14.6, Home Assistant 2026.12.4 | 18.237 bestanden, 9 übersprungen, 1 rot |
| Python 3.13.18, Home Assistant 2026.2.3 | 18.222 bestanden, 24 übersprungen, 1 rot |
| Python 3.14.6, Home Assistant 2027.1.0b0 | 18.237 bestanden, 9 übersprungen, 1 rot |
| Panel (`scripts/test.sh frontend`) | 1.471 von 1.471 |
| Browser (`scripts/test.sh browser`) | 94 von 94 |
| Zehn bisherige Zusatzfälle und neue Python-Gegenproben, je Version | 21 bestanden, 1 übersprungen |
| Der übersprungene Fall und die Löschtests, ohne Sonderrechte von root, je Version | 43 bestanden |
| `panel-diagnose.cjs`, `status-367.cjs`, `nachtruhe-spaete-antwort.cjs` mit Node 22 und 24 | alle richtig, Exit 0 |
| Verwendete Namen von Home Assistant (`check_ha_api.py`), alle drei Versionen | 0 fehlend, 0 veraltet |

Der eine rote Test ist jedes Mal `test_sendto_ipv6_non_loopback_is_refused`. Die lokale Umgebung hat kein IPv6. Er war schon vorher rot
und ist in GitHub grün.

OpenWrt 25.12.7 in der virtuellen Maschine, ohne Hardware-Beschleunigung:

| Test | Ergebnis |
|---|---|
| Firmware-Update, Internet-Pause, Fernzugriff, DHCP, Firewall | bestanden |
| Router ersetzen | erster Lauf rot, weil der Paketserver zweimal HTTP 502 gab; danach bestanden, auch mit dem endgültigen Skript (46 Prüfungen) |
| WLAN-Passwort | **erster Lauf rot** (19 Prüfungen), danach bestanden, auch mit dem endgültigen Ablauf (80 Prüfungen) |
| Paketserver dauerhaft gestört (nachgestellt) | bricht sofort mit klarem Grund ab und bleibt rot, wie gewollt |

Zum roten WLAN-Lauf: Das erste simulierte Funkmodul startete von Beginn an nicht. Unsere Befehle lehnten ab und änderten nichts. In zehn weiteren
Kaltstarts trat es nicht wieder auf. **Die Ursache ist nicht geklärt.** Der Test schreibt jetzt bei einem Fehler mit, was das Funkmodul meldet;
dieser Zusatz ist selbst noch nicht in einer virtuellen Maschine gelaufen. Zwei weitere Läufe waren zwischendurch rot, weil
die neue Paketprüfung zunächst über die Fortschrittsanzeige von `apk` stolperte; das ist behoben.

**Rundgang durch „Experte“ (Abtippen), vor dem Zusammenführen:** Deutsch bei 1.280 und Englisch bei 360 Pixeln, je 31 von 31 Bereichen. Die
offenen Fälle (55 und 56) und Befunde wurden nachgeholt und angesehen, keiner ist ein Fehler des Produkts. Nicht gelaufen: Englisch bei
1.280 und Deutsch bei 360 Pixeln. „Fertig“ hieß früher nur „durchgetippt“; das Skript nennt Offenes jetzt selbst und endet dann mit Code 1.

## Testergebnisse: GitHub (nur gelesen)

**Für den korrigierten Stand gibt es keinen GitHub-Lauf,** denn es wurde nichts gepusht. Vorhanden ist nur der Ausgangsstand 7a80721:

| Lauf | Ergebnis |
|---|---|
| Tests 53147744139 (3.13, 3.14, Untergrenzen, Panel, Browser, MCP) | grün |
| HACS 53147744134 und hassfest 53147744111 | grün |
| Auto Release 53147744138, zwei Versuche | rot nur beim Firmware-Test (Server von OpenWrt); Tor geschlossen, Release übersprungen |
| Auto Release 53131450365 und 53142182789 (ältere Stände) | rot, Tor geschlossen, Release übersprungen |

Das Freigabetor hat also in jedem roten Lauf gehalten. Ein vollständig grüner Release-Lauf ist noch nie belegt.

## Praxisfälle P1 bis P7

Keiner wurde ausgeführt. Alle brauchen echte Geräte und eine eigene Freigabe. Ablauf: [Praxisabnahme](2027-01-01-praxisabnahme.md).

| Fall | Stand |
|---|---|
| P1 · Router-Dienst `rpcd` über 24 Stunden | offen |
| P2, P3 · Protokoll nach einem Tag und nach sieben Tagen | offen |
| P4 · Neuinstallation und Updates über HACS | offen |
| P5 · Bedienung an echten Handys, mit Tastatur und Bildschirmleser | offen |
| P6 · Firewall und WLAN-Passwort an einem Test-Access-Point | offen, Anleitung berichtigt: Das Panel zu schließen verhindert die Bestätigung nicht |
| P7 · Ausfall und Wiederkehr | offen |

## Blockiert

- **Home Assistant 2027.1.0 final:** am 1. Januar 2027 auf PyPI nicht vorhanden, nur 2027.1.0b0. Geprüft ist die Beta.
- **GitHub-Prüfung der Korrekturen:** braucht eine Freigabe für Commit, Push und Pull-Request.
- **P1 bis P7:** brauchen echte Geräte.

## Verbleibende Risiken

- **Widerruf bei dauerhaft gestörter Platte:** Stürzt Home Assistant ab, bevor der Widerruf gespeichert ist, gilt danach die alte Erlaubnis wieder. Das Panel sagt
  vorher, dass noch nicht gespeichert ist. Ein eigenes Speicherformat dafür ist eine offene Entscheidung (TODO.md).
- **Befristeter Zugang:** Eine abgelehnte kürzere Zeit kann nach einem Absturz binnen einer Minute doch gelten; sie schließt dann früher. Ist die
  ganze Datei zerstört, sind alle Enden verloren, und Offenes bleibt offen. Das war vorher schon so.
- **WLAN-Passwort:** „Zurückgesetzt“ heißt, dass das alte Passwort wieder gilt, nicht, dass das WLAN schon wieder sendet. An echten
  Geräten ist der Rückweg noch nie gelaufen.
- **„Experte“, Verkabelung und Topologie** zeichnen einen Router ohne belegte Verbindung weiter am Hauptrouter, das Notfallblatt ordnet ihn
  ebenso ein. Berichtigt sind nur die Sätze in „Einfach“ und auf den Dashboard-Karten.
- **Drei kleine Mängel der Bedienung,** nicht Teil des Auftrags und nicht geändert: In zwei Dialogen der Konfiguration verliert der Fokus den
  Dialog, Escape schließt dann nicht. Zwei schnelle Tipps auf einen Router starten bei 360 Pixeln eine Sicherung. Zwei schnelle einzelne
  Tipps auf „Anderes Gerät, erlauben“ überspringen die Namensfrage.
- **Server von OpenWrt:** Eine längere Störung hält ein Release weiter auf. Das ist gewollt. Die Zeitgrenze der OpenWrt-Tests in GitHub
  steht jetzt auf 30 statt 20 Minuten, weil der WLAN-Test länger dauert.

Alle offenen Punkte stehen in [TODO.md](../../TODO.md).

## Veröffentlichung

Am 1. Januar 2027, 21:05 Uhr Ortszeit, hat der Nutzer das Veröffentlichen erlaubt. Weil 1.87.0 nie erschienen ist, erscheinen die
Korrekturen unter dieser Nummer, und ihre Einträge stehen im CHANGELOG im Abschnitt 1.87.0. Voraussetzung bleibt, dass alle Prüfungen
in GitHub grün sind. Das Einspielen in ein echtes Home Assistant gehört nicht dazu.

**Ergebnis am selben Tag:** PR 368 ist übernommen, 16 von 16 Prüfungen waren grün. Der Release-Lauf 53195595092 auf `main` war als
erster vollständig grün (20 von 20 Jobs, dabei OpenWrt-VM und Home-Assistant-Beta), danach erschien v1.87.0. Der erste GitHub-Lauf
hatte sieben rote Tests der nachgestellten Router-Konsole: Sie setzten root voraus. Das ist im Test behoben, das Produkt war nicht betroffen.

**Danach, noch in keinem Release:** Die drei kleinen Mängel der Bedienung aus „Offen“ sind behoben (Abläufe C18 bis C20). Zum einmal
roten WLAN-Test ist belegt, dass er die Funkmodule lud, bevor der Router fertig gestartet war. In 24 weiteren Starts ohne und mit Last trat
der Fehler selbst nicht wieder auf; der Test wartet jetzt das Ende des Starts ab.
