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

„Ein Gerät aus dem Protokoll löschen“ entfernt alle Einträge zu einer MAC-Adresse, „Alles löschen“ alle gespeicherten
Meldungen. Beides lässt sich nicht zurückholen. Beim Löschen eines Geräts verwirft Home Assistant auch die über UDP empfangenen
Zeilen, die noch keine Lücke gefüllt haben; fehlt danach etwas, steht es als „Lücke“ in der Liste. Ausschalten löscht nichts, das Alte läuft nach seiner Zeit ab. Wird ein Router
aus Home Assistant entfernt, verschwinden seine Meldungen mit.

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
zehn Minuten werden ein Eintrag mit Anzahl.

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

## Lücken

Ein sehr gesprächiger Router überschreibt Meldungen, bevor Home Assistant sie liest. Das steht dann als „Lücke“ mit der Anzahl
in der Liste. Gegen Lücken hilft, wenn der Router sein Log zusätzlich an Home Assistant schickt (UDP, Port 5514; Anleitung:
[security-center.md](security-center.md), Abschnitt 6). Bei eingeschalteter Aufzeichnung hört Home Assistant dort zu, auch ohne
Security Center. Angenommen wird nur, was von der Adresse eines eingerichteten Routers kommt. Diese Zeilen füllen nur Lücken und
sind als „empfangen“ markiert, weil sich ein Absender im Heimnetz fälschen lässt; es werden nie mehr, als wirklich fehlen (nach
einem Neustart höchstens 500). Gefälschte Zeilen können aber den Platz verlorener einnehmen. Ohne den UDP-Weg fehlt nach einem Absturz des
Routers bis zu eine Minute.

Meldungen werden alle zehn Minuten und beim Stoppen von Home Assistant geschrieben. Stürzt Home Assistant ab, liest es nach dem
Start nach, was die Router noch im Speicher haben.

## Zugang für eine KI

Mit **„KI darf mitlesen“** und dem [LLM-Konnektor](llm-connector.md) kann ein Sprachmodell zwei weitere Werkzeuge nutzen:

- `log_summary`: Anzahl je Router und Stufe, häufigste Meldungen, verlorene Zeilen
- `log_search`: Einträge nach Zeit, Router, Art, Stufe und Wort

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
  unter `_integration`. Zeiger, Schalter und Tageszahlen: `.storage/openwrt_router.router_log`.
- Router-Aufrufe: keine. Quelle ist das `log read`, das jeder Poll ohnehin macht.
- Neue Codes brauchen eine Zeile in `LOG_TITLE` (`tests/test_log_panel_texts.py`) und einen englischen Text.
- Die Sätze der Seite kennt nur das Panel. Es schickt deshalb zu jedem Suchwort die passenden Codes mit (`match`).

Geprüft: Tests, Browser-Abläufe A11 und B12, Test-Home-Assistant mit zwei nachgestellten Routern (Aufzeichnen, Suche, Neustart,
Löschen, beide KI-Adressen; am 2026-12-30). Am 2026-12-31 mit gestellter Uhr und erfundenen Daten nachgeprüft: Rechte, Inhalt
der Dateien, Löschen über einen Neustart, Fristen, die echten 50 MB, CSV (`tests/test_log_privacy_q5.py`). Nicht geprüft: echte
Router über mehrere Tage.
Plan: [plans/2026-12-30-protokoll.md](plans/2026-12-30-protokoll.md).
