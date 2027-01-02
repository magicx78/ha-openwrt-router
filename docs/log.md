# Protokoll: was im Netz passiert ist

Eine Seite für alles, was Router und Integration gemeldet haben, mit Suche und Filter. Neu daran: Home Assistant kann die
Meldungen der Router aufheben. Bisher waren sie nach einem Neustart des Routers weg.

Nur Administratoren sehen das Protokoll. Es fragt keinen Router zusätzlich ab und ändert dort nichts.

## Wo du es findest

- **„Einfach“, Zeile „Was ist passiert?“:** Sätze in Alltagssprache nach Tagen, für heute, 7 oder 30 Tage, mit Suche und „Nur
  Probleme“. Rohe Meldungen der Router stehen hier nie.
- **„Experte“ → Enterprise → Diagnose und Verlauf → „Protokoll“**, Bereich „Meldungen“: Suche, Filter nach Zeitraum, Router, Art
  und Stufe, Anzahl je Art, Einzelheiten zum Aufklappen und CSV. Der Bereich „Zeitreise“ daneben ist der bisherige Tab
  „Zeitreise“ ([time-machine.md](time-machine.md)). Wer kein Administrator ist, sieht unter „Protokoll“ nur die Zeitreise.

Die Suche findet Wörter aus den Sätzen der Seite, Programme, Router und Text. Mehrere Wörter müssen alle vorkommen:
„passwort keller“ findet falsche WLAN-Passwörter am Router im Keller.

## Was darin steht

| Art | Inhalt | Braucht |
| :--- | :--- | :--- |
| Router-Meldungen | das Log der Router: Anmeldungen, Firewall, WLAN, Anschlüsse, Neustarts, unbekannte Zeilen im Wortlaut | Schalter „Router-Meldungen aufheben“ |
| Meldungen der Integration | eigene Warnungen und Fehler | denselben Schalter |
| Änderungen | was über Home Assistant geändert wurde, mit vorher und nachher ([changes.md](changes.md)) | – |
| Internet-Ausfälle | Grund und Dauer ([internet-log.md](internet-log.md)) | – |
| Störungen und Ereignisse, Sicherheit, Verwaltung, Sicherungen, eigener Verlauf | wie in der Zeitreise | das jeweilige Modul |

Fehlt eine Art, steht der Grund über der Liste („Fehlt in der Liste: Sicherheit (ausgeschaltet)“).

## Die drei Schalter

Sie stehen unten auf der Seite „Meldungen“, gelten für alle Router und sind ab Werk **aus**.

- **Router-Meldungen aufheben:** Ab dann hebt Home Assistant auf, was die Router melden. Älteres holt es nicht nach. Ausnahme:
  Schaltest du gleich nach einem Neustart von Home Assistant ein, kommt mit, was der Router noch im Speicher hat.
- **Auch Kommen und Gehen der Geräte:** wann welches Gerät ins WLAN kam und ging und eine Adresse bekam. Daraus lässt sich
  ablesen, wer wann zu Hause war. Ohne den Schalter werden diese Zeilen nur gezählt.
- **KI darf mitlesen:** siehe unten.

**Ausschalten gilt sofort, Einschalten erst, wenn es gespeichert ist.** Home Assistant liest die Datei nach dem Schreiben noch
einmal und glaubt nur, was darin steht. Eingeschaltet wird in zwei Schritten: Erst steht in der Datei nur der Wunsch, der nach
einem Neustart als „aus“ gilt, und erst wenn der nachweislich darin steht, das Ja. Ein Speicher, der nicht mitmacht, fällt so
auf, bevor ein Ja in der Datei steht.

| Was passiert ist | Was die Seite zeigt | Nach einem Neustart |
| :--- | :--- | :--- |
| ausgeschaltet und gespeichert | Schalter aus | bleibt aus |
| ausgeschaltet, Speichern gescheitert oder die Datei ist gerade nicht erreichbar | Schalter aus, dazu „Jetzt ausgeschaltet, aber nicht gespeichert“ und ein Hinweis, der bleibt, bis es gespeichert ist | kann wieder an sein, siehe „Grenzen beim Speichern“ |
| einschalten, Speichern gescheitert oder nicht nachprüfbar | Schalter bleibt aus, „Nicht eingeschaltet“ | bleibt aus |
| einschalten, und der Speicher fällt genau zwischen Wunsch und Bestätigung aus, sodass sich das Ja auch nicht zurücknehmen lässt (selten) | Schalter bleibt aus, „Nicht eingeschaltet, aber unklar gespeichert“ und derselbe Hinweis, der bleibt | kann an sein, bis der Hinweis verschwunden ist |
| einschalten, und Home Assistant endet, bevor es antwortet | keine Antwort | an, wenn das Ja schon in der Datei stand, sonst aus; der Schalter zeigt es |
| Speicher geht wieder | der Hinweis verschwindet, sobald die Datei gelesen und richtig ist | wie gezeigt |

Home Assistant versucht es nach einer Minute noch einmal und danach alle zehn Minuten. Gespeichert wird immer der Stand, der
gerade gilt, nie ein älterer Wunsch. Die KI bekommt auch keine Antwort mehr, die gerade unterwegs war, als du ausgeschaltet hast.

Kann Home Assistant gar nicht nachsehen, was in der Datei steht (fehlende Rechte, Speicher kurz weg), gilt das als „nicht
gespeichert“, nie als „es gibt keine Datei“.

„Ein Gerät aus dem Protokoll löschen“ entfernt alle Einträge zu einer MAC-Adresse, „Alles löschen“ alle gespeicherten
Meldungen. Beides lässt sich nicht zurückholen. Beim Löschen eines Geräts verwirft Home Assistant auch die über UDP empfangenen
Zeilen, die noch keine Lücke gefüllt haben; fehlt danach etwas, steht es als „Lücke“ in der Liste. Ausschalten löscht nichts, das Alte läuft nach seiner Zeit ab. Wird ein Router
aus Home Assistant entfernt, verschwinden seine Meldungen mit.

**Gelöscht heißt: nachgesehen, und auch nach einem Absturz noch weg.** Sonst sagt die Seite, was los ist:

| Was die Seite zeigt | Was das heißt | Was hilft |
| :--- | :--- | :--- |
| „Nicht alles gelöscht: Ein Teil der Meldungen ließ sich nicht löschen und ist noch da“ | eine Datei ließ sich nicht entfernen, Home Assistant konnte nicht nachsehen, oder ein gepackter Tag ist beschädigt; der Rest ist gelöscht | noch einmal löschen, bei einer beschädigten Datei siehe unten; ein Hinweis bleibt stehen, bis es geklappt hat, die letzte Meldung abgelaufen ist oder Home Assistant neu startet |
| „Gelöscht, aber noch nicht gespeichert“ | alles ist weg, aber der Lesestand steht nicht in der Datei: Nach einem Absturz läse Home Assistant gelöschte Zeilen noch einmal vom Router | nichts tun, Home Assistant speichert von selbst nach; „Die letzten Meldungen ließen sich nicht speichern“ bleibt bis dahin stehen |

**Beschädigte Datei:** Vergangene Tage werden gepackt. Lässt sich so eine Datei nicht ganz lesen, zeigt die Liste nur, was vor
der beschädigten Stelle steht, und sagt es: „Nicht vollständig: Ein Teil der gespeicherten Meldungen lässt sich nicht lesen“, mit
den betroffenen Tagen in Weltzeit (UTC). In „Einfach“ heißt es „Hier kann etwas fehlen“. Dasselbe gilt für eine leere gepackte
Datei, für eine, die sich nicht öffnen lässt, und für einzelne unlesbare Zeilen. Der Hinweis nennt nur Tage, die für deine Auswahl
schon gelesen sind; mit „Ältere laden“ können weitere dazukommen. Die gespeicherte Tabelle (CSV) enthält ihn nicht. Beim Löschen eines Geräts bleibt sie genau so, wie sie ist: Niemand weiß, was noch darin steht, und
Umschreiben könnte Meldungen anderer Geräte vernichten. Deshalb heißt es dann bei jedem Gerät „Nicht alles gelöscht“, auch beim
zweiten Versuch. Weg geht die Datei nach ihrer Frist (spätestens nach 90 Tagen) oder sofort mit „Alles löschen“, das alle
Meldungen entfernt.

Bleibt beim Entfernen eines Routers etwas liegen, versucht Home Assistant es alle zehn Minuten wieder, bis es neu startet. Findet
es beim Start Meldungen eines Routers, der nicht mehr eingerichtet ist, löscht es nichts von selbst: Die Seite sagt es, die
Meldungen laufen nach ihrer Frist ab oder gehen mit „Alles löschen“.

## Wie lange etwas bleibt

| Was | Tage |
| :--- | ---: |
| Warnungen, Fehler, Neustarts | 90 |
| übrige Meldungen | 30 |
| WLAN- und Adress-Probleme eines Geräts | 14 |
| Kommen und Gehen, nur wenn eingeschaltet | 7 |

Zusammen höchstens 50 MB. Wird es mehr, fällt das Älteste zuerst weg, Warnungen zuletzt. Aufgeräumt wird einmal in der Stunde,
auch wenn die Aufzeichnung aus ist; dazwischen kann es kurz mehr sein. Die Tage laufen in Weltzeit (UTC), ein Eintrag bleibt
deshalb bis zu einen Tag länger als in der Tabelle. Je Router und Tag werden höchstens
10 000 gewöhnliche Einträge gespeichert, der Rest wird gezählt und als eigener Eintrag gemeldet. Gleiche Zeilen innerhalb von
zehn Minuten werden ein Eintrag mit Anzahl. Ein Eintrag zählt auch dann nur einmal, wenn ein gepackter Tag und seine Vorlage
eine Zeit lang nebeneinander liegen. Die Grenze gilt für den ganzen Tag, auch über Neustarts von Home Assistant.

## Was nie gespeichert wird

- Passwörter, Schlüssel und Tokens; der Text des DynDNS-Dienstes, weil darin Tokens stehen können
- der Name bei einer falschen Anmeldung: nur „root“ oder „anderer Name“, denn dort steht oft ein vertipptes Passwort
- welche Internet-Seiten aufgerufen wurden: DNS-Abfragen und alle Zeilen bekannter Namensdienste und Proxys werden nur gezählt
- MAC-Adressen, interne IP-Adressen und bekannte Gerätenamen. Ein Gerät steht als Kennung in der Datei, sein Name kommt erst
  beim Anzeigen dazu.

**Grenze:** Einen Gerätenamen, den Home Assistant nicht kennt, erkennt in einer unbekannten Zeile keine Regel sicher.
Das gilt auch in den ersten Sekunden nach einem Neustart, solange der Router mit der Geräteliste noch nicht verbunden ist.
Adressen aus dem Internet, die eine Anmeldung versucht haben oder von der Firewall abgewiesen wurden, sind für Administratoren
zu sehen. Von einer IPv6-Adresse bleibt nur das Netz (`2a01:db8:1:2::/64`): Die zweite Hälfte nennt ein einzelnes Gerät, und das
kann eines von deinen sein, dessen MAC-Adresse darin steckt.

## Grenzen beim Speichern

Fünf Meldungen auf der Seite haben nichts miteinander zu tun und stehen deshalb einzeln da:

- **„Die letzten Meldungen ließen sich nicht speichern“:** Zeilen der Router oder der Lesestand sind noch nicht in der Datei.
  Bis zu 10 000 Zeilen je Router warten im Arbeitsspeicher auf den nächsten Versuch.
- **„Jetzt aus, aber nicht sicher gespeichert“:** ein Schalter ist aus, in der Datei steht aber noch „an“, oder es lässt sich nicht
  nachsehen.
- **„Die Einstellungen des Protokolls sind verloren gegangen“:** siehe unten.
- **„Nicht alles, was gelöscht werden sollte, ließ sich löschen“:** siehe oben bei „Gelöscht heißt“.
- **„Im Protokoll liegen noch Meldungen von Routern, die nicht mehr eingerichtet sind“:** ebenso.

**Was sich nicht verhindern lässt:** Nimmt der Speicher bis zum Ende von Home Assistant gar nichts mehr an (voll, kaputt, nur
lesbar), steht in der Datei der alte Stand, und nach dem Neustart gilt er wieder. Ein zurückgenommenes Ja kann dann wieder ein Ja
sein. Die Seite hat das beim Ausschalten gesagt, nach dem Neustart weiß Home Assistant davon nichts mehr. Wer sichergehen will,
schaut nach einem solchen Hinweis nach dem nächsten Neustart auf die Schalter. Dasselbe gilt fürs Löschen: die Dateien sind
sofort weg, aber ein Router, dessen Lesestand nicht gespeichert wurde, liefert nach dem Neustart noch einmal, was er im eigenen
Speicher hat. Auch das sagt die Seite beim Löschen („Gelöscht, aber noch nicht gespeichert“).

**Verlorene Einstellungen.** Welche Einträge zu einem Gerät gehören, erkennt Home Assistant an einer Kennung, die es mit einem
eigenen Schlüssel aus der MAC-Adresse bildet. Geht die Datei mit den Einstellungen verloren oder ist sie beschädigt, gibt es einen
neuen Schlüssel, alle drei Schalter sind aus, und die älteren Einträge lassen sich keinem Gerät mehr zuordnen. Das steht dann auf
der Seite, mit dem Tag, bis zu dem es gilt. „Gerät löschen“ findet solche Einträge nicht und sagt das auch („Ob ältere Einträge zu
diesem Gerät gehören, lässt sich nicht mehr prüfen“). Home Assistant rät nicht und löscht nicht von sich aus alles. Die alten
Einträge verschwinden nach ihrer Frist, spätestens nach 90 Tagen, oder sofort mit „Alles löschen“. Neue Einträge lassen sich
weiter einzeln löschen.

**Nichts doppelt.** Neben den Zeilen eines Routers liegt eine kleine Datei mit dem Lesestand, die im selben Schritt geschrieben
wird. Geht danach das Speichern der Einstellungen verloren, liest Home Assistant nach einem Neustart trotzdem nicht noch einmal,
was schon in der Datei steht. Ein Lesestand wird nie weiter gespeichert, als Zeilen geschrieben sind. Was bleibt: Bricht das
Schreiben mitten in einem Router ab und endet Home Assistant, bevor der Rest geschrieben ist, kann der schon geschriebene Teil
nach dem Neustart doppelt dastehen.

## Lücken

Ein sehr gesprächiger Router überschreibt Meldungen, bevor Home Assistant sie liest. Das steht dann als „Lücke“ mit der Anzahl
in der Liste. Gegen Lücken hilft, wenn der Router sein Log zusätzlich an Home Assistant schickt (UDP, Port 5514; Anleitung:
[security-center.md](security-center.md), Abschnitt 6). Bei eingeschalteter Aufzeichnung hört Home Assistant dort zu, auch ohne
Security Center, solange mindestens ein Router geladen ist. Angenommen wird nur, was von der Adresse eines eingerichteten Routers kommt. Diese Zeilen füllen nur Lücken und
sind als „empfangen“ markiert, weil sich ein Absender im Heimnetz fälschen lässt; es werden nie mehr, als wirklich fehlen (nach
einem Neustart höchstens 500). Gefälschte Zeilen können aber den Platz verlorener einnehmen. Ohne den UDP-Weg fehlt nach einem Absturz des
Routers bis zu eine Minute.

Meldungen werden alle zehn Minuten und beim Stoppen von Home Assistant geschrieben. Stürzt Home Assistant ab, liest es nach dem
Start nach, was die Router noch im Speicher haben.

## Zugang für eine KI

Mit **„KI darf mitlesen“** und dem [LLM-Konnektor](llm-connector.md) kann ein Sprachmodell zwei weitere Werkzeuge nutzen:

- `log_summary`: Anzahl je Router und Stufe, häufigste Meldungen, verlorene Zeilen
- `log_search`: Einträge nach Zeit, Router, Art, Stufe und Wort

Fehlt etwas, steht der Grund unter `gaps`: `days_partly_unreadable:2026-12-30` nennt Tage (UTC), von denen sich ein Teil nicht lesen
lässt (höchstens sieben, danach `+4` für vier weitere), `older_days_not_read` heißt, dass für ältere Tage die Zeit nicht reichte.

Die KI sieht nie, wer kam und ging, und keine Gerätenamen. Den bereinigten Wortlaut unbekannter Zeilen bekommt sie nur an der
Adresse, die ausschließlich lesen kann, und dort unter `untrusted`. An der Adresse mit Aktionen gibt es nur Codes sowie
bekannte Namen von Programmen und Anschlüssen, alles andere heißt dort „other“: Text im Log kann von Fremden stammen und soll
nichts auslösen können.

## Was es nicht ist

- Kein Log-Server: nur OpenWrt-Router und diese Integration, keine anderen Geräte.
- Kein Schutz vor jemandem, der Home Assistant übernommen hat. Dagegen hilft nur eine Kopie außerhalb.
- Kein Alarm: Erkennen und Melden macht das [Security Center](security-center.md).
- Die Dateien liegen im Backup von Home Assistant.

## Für Entwickler

| Datei | Aufgabe |
| :--- | :--- |
| `router_log_model.py` | einordnen, bereinigen, zusammenfassen (reine Logik); `CODES`, `PRESENCE_CODES` |
| `router_log_store.py` | Tagesdateien, Suche, Aufräumen, 50 MB (nur im Executor) |
| `router_log_engine.py` | eine Instanz je Home Assistant: Zeiger je Router, Schalter, Schreiben, UDP-Lückenfüller |
| `log_query.py` | eine Liste aus allen Quellen, baut auf `tm_query.async_timeline` auf |
| `log_views.py` | Admin-Routen `GET …/log`, `GET/POST …/log/settings`, `POST …/log/delete` |
| `llm_log.py` | die beiden Werkzeuge |
| `frontend/topology/src/log/` | Seite, Einstellungen, „Was ist passiert?“, Texte (`logTexts.ts`) |

- Dateien: `.storage/openwrt_router_router_log/<Eintrags-ID>/<UTC-Tag>.<Klasse>.jsonl`, vergangene Tage gepackt; eigene Warnungen
  unter `_integration`. Zeiger, Schalter und Tageszahlen: `.storage/openwrt_router.router_log`. Daneben je Router
  `position.json` (Zeiger, Zeilen des Tages und Tageszahlen zum Zeitpunkt des letzten Schreibens); sie gilt nur, wenn sie weiter
  ist als der Speicher.
- Gespeichert wird nur der Zeiger, zu dem alle Zeilen geschrieben sind (`_Router.kept`), nie der laufende.
- Ein Speicher ohne ganzen Schlüssel gibt kein Ja: Schalter und Schlüssel werden immer zusammen geschrieben.
- Ein Ja geht in zwei Schritten in den Speicher (`RouterLog.async_set`, `_async_switch_on`): erst `asked` neben `settings`, nach
  dem Zurücklesen `settings` selbst. Beim Laden gilt nur `settings`; ein übrig gebliebenes `asked` ist ein Nein und wird
  entfernt. Lässt sich der zweite Schritt nicht belegen, schreibt Home Assistant sofort wieder „aus“, noch vor der Antwort.
  Ältere Versionen kennen `asked` nicht und lesen ebenfalls ein Nein. Fertig gespeichert steht das Feld nicht in der Datei.
- `POST …/log/settings` antwortet mit 507 und `code: not_stored`, wenn die Änderung nicht in der Datei steht:
  `details.reason` ist `off_not_stored` (aus, aber nicht gespeichert) oder `not_switched_on` (aus, auch nach einem Neustart),
  `state` ist der Stand, der gilt. `code` und `details.reason` `on_unclear` (ebenfalls 507): aus, aber in der Datei kann das Ja
  stehen.
  `GET …/log/settings` nennt `problems` (`write_failed`, `settings_not_stored`, `mapping_lost`, `not_deleted`, `router_gone`), `not_stored` (Schalter, die aus
  sind und in der Datei an sein können) und `unmapped_until`; `bytes` ist `null`, wenn niemand nachsehen kann. `POST …/log/delete` nennt `complete`.
- `POST …/log/delete` antwortet mit 507, wenn das Löschen nicht belegt ist: `code: files_left` (etwas ist noch da) oder
  `may_return` (weg, aber der Lesestand ist nicht gespeichert), dazu `deleted`, `complete: false` und `state`. Die Aktion
  `time_machine_forget_client` nennt dann `router_log` in `not_deleted_in`.
- Was nicht lesbar ist, ist von „es gibt noch mehr“ getrennt: `GET …/log` nennt je Quelle `damaged_days` (UTC-Tage, neueste zuerst,
  nur wenn es welche gibt) und dann `status: partial`; `next_cursor`, `truncated` und `cut` ändern sich dadurch nicht. Lässt sich
  der Ordner eines Routers nicht auflisten, ist die Quelle `unreadable`. In `Tally` heißt `cut` „Zeit war um“, `damaged` „nicht
  lesbar“, `complete` weder noch.
- Eine gepackte Datei ohne ein einziges Byte ist beschädigt; ein gzip-Archiv ohne Zeilen ist heil.
- Nur `FileNotFoundError` heißt „keine Datei“, und auch das nur, solange in dieser Laufzeit nie eine da war (`_file_seen`).
- Beim Löschen eines Geräts wird der Lesestand mitgeschrieben, sonst kämen Zeilen wieder, die nur im Arbeitsspeicher lagen.
- Suche und Summe zählen eine Zeile, die gerade geschrieben wird, einmal (`same_row`): erst den Arbeitsspeicher ansehen, dann die
  Dateien.
- Eine späte Antwort eines entfernten oder inzwischen neu geladenen Routers wird verworfen (`RouterLog.attach`).
- Ältere Speicher (bis 1.86.2) werden unverändert gelesen. Fehlt darin die Zahl der Zeilen des Tages, zählt Home Assistant beim
  Start einmal die Dateien von heute. Zurück auf eine ältere Version geht ohne Umbau: sie liest dieselbe Datei und übergeht
  `position.json`.
- Gelesen wird Zeile für Zeile. Was keine Zeile dieser Datei sein kann (`valid_row`: Typen, Anzahl ab 1, Zeiten und Klasse
  passend zu Tag und Datei), kostet nur sich selbst; die Datei bleibt, wie sie ist. `Found.damaged` und `Tally.damaged` nennen
  den Tag.
- Eine Datei, deren Name kein Tag im Kalender ist (`2026-02-31.m.jsonl`), legt Home Assistant nie an. Sie wird nicht gelesen,
  gepackt oder nach Alter gelöscht, zählt aber zum Platz. „Ein Gerät löschen“ und „Alles löschen“ gelten auch für sie.
- Router-Aufrufe: keine. Quelle ist das `log read`, das jeder Poll ohnehin macht.
- Neue Codes brauchen eine Zeile in `LOG_TITLE` (`tests/test_log_panel_texts.py`) und einen englischen Text.
- Die Sätze der Seite kennt nur das Panel. Es schickt deshalb zu jedem Suchwort die passenden Codes mit (`match`).

Geprüft: Tests, Browser-Abläufe A11 und B12, Test-Home-Assistant mit zwei nachgestellten Routern (Aufzeichnen, Suche, Neustart,
Löschen, beide KI-Adressen; am 2026-12-30). Am 2026-12-31 mit gestellter Uhr und erfundenen Daten nachgeprüft: Rechte, Inhalt
der Dateien, Löschen über einen Neustart, Fristen, die echten 50 MB, CSV (`tests/test_log_privacy_q5.py`). Ebenfalls am
2026-12-31 mit erfundenen Daten und nachgestellten Schreibfehlern: Widerruf und Einschalten bei stillem und lautem Fehler und
mit dem Speicher von Home Assistant selbst, gleichzeitige Änderungen, verlorene Einstellungen, Tagesgrenze über Neustarts,
kein doppeltes Einlesen (`tests/test_log_durable_q9.py`, Browser-Ablauf B12). Am 2027-01-01 nach der unabhängigen Prüfung von
1.87.0: nicht erreichbare Einstellungsdatei, Dateien, die sich nicht löschen lassen, Löschen vor dem ersten Schreiben mit
Absturz, Zählen während des Schreibens (`tests/test_log_proven_delete_q9.py`). Am 2027-01-02 mit dem Speicher von Home Assistant
selbst: Ende vor und nach jedem Zugriff auf die Datei, jede Mischung gescheiterter Zugriffe, für alle drei Schalter in beide
Richtungen (`tests/test_log_consent_steps.py`). Nach der Prüfung von 1.87.1 mit von Hand beschädigten Dateien: falsche Typen und
Zahlen in einer Zeile, unmögliche Tage im Dateinamen, abgeschnittene, leere und unlesbare Archive bis zur Seite und zur KI
(`tests/test_log_damage.py`, `tests/test_log_archive_integrity.py`, Browser-Abläufe A11 und B12). Nicht geprüft: echte Router über mehrere Tage, ein
wirklich voller Datenträger.
Plan: [plans/2026-12-30-protokoll.md](plans/2026-12-30-protokoll.md).
