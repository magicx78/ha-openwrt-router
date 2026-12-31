# Was das Panel behauptet, und worauf es sich stützt

Eine Zustandsmeldung darf nur sagen, was gemessen ist. Diese Seite hält fest, welche Stelle was behauptet, woher der Wert
kommt und wie alt er sein darf. Wer einen Text im Panel, in einer Karte oder in der Ampel ändert, prüft ihn gegen diese
Tabellen. Stand: 2026-12-31.

Code: `frontend/topology/src/useAlerts.ts` (Regeln), `simple/simpleModel.ts` (Sätze in „Einfach“), `cards/cardModel.ts`
(Dashboard-Karten), `api.ts` (was aus der Antwort übernommen wird), `topology_mesh.py` (Antwort), `internet_log.py` und
`lamp_model.py` (Protokoll und Ampel), `internet_help.py` (Knopf „Mein Internet geht nicht“).

## Drei Fragen, drei Messungen

| Frage | Messung | Wer misst | Wie alt |
|---|---|---|---|
| Antwortet der Router? | letzte Abfrage des Routers durch Home Assistant | Home Assistant | eine Abfrage, 60 bis 300 s |
| Ist der Anschluss verbunden (WAN)? | Zustand des WAN-Anschlusses, vom Router gemeldet | Router | wie die Abfrage; ohne Antwort des Routers **unbekannt** |
| Kommt man ins Internet? | Verbindung zu 8.8.8.8, Port 53 | Home Assistant | wie die Abfrage; beim ersten Abruf noch nicht geprüft |

Keine dieser Antworten ersetzt eine andere. Deshalb gilt:

| Lage | „Einfach“ | „Experte“ |
|---|---|---|
| Hauptrouter antwortet nicht, ein anderer Router hat eine Antwort aus dem Internet | „Internet läuft“, dazu der Hinweis auf den Router | Ping mit Quelle, Router „nicht erreichbar“ |
| Hauptrouter antwortet nicht, kein anderer Router | Home Assistant prüft selbst, einmal je fehlgeschlagener Abfrage; das Ergebnis gilt 330 s | Ping mit Quelle „Home Assistant“ |
| Hauptrouter antwortet nicht, keine aktuelle Prüfung | „Ungeprüft“ und der Satz „Home Assistant erreicht den Hauptrouter gerade nicht. Der Internetzugang ist ungeprüft.“ | „Ping zuletzt, vor dem Ausfall“ als alter Wert |
| Hauptrouter antwortet nicht, die eigene Prüfung bleibt ohne Antwort | „Antwortet nicht“ | Regel `gw-wan-offline`: „… Der Internet-Test von Home Assistant aus bekommt keine Antwort.“ Im Protokoll zählt das als „Router nicht erreichbar“, nicht als Ausfall |
| Router meldet „getrennt“, Prüfung ohne Antwort | „Kein Internet“ | Regel `gw-ping-null` als **kritisch**: „Kein Internet: Der Hauptrouter meldet keine Verbindung zum Anbieter (WAN getrennt)“. Zähler auf der getrennten Leitung gelten nicht als Lebenszeichen |
| Router meldet „getrennt“, Prüfung bekommt Antwort | „Internet läuft“ (die Antwort schlägt die Meldung des Routers) | keine Regel |
| Router meldet „verbunden“, Prüfung ohne Antwort, Daten fließen (ab 100 kbit/s) | „Test ohne Antwort“, abwarten statt eingreifen | Regel `gw-ping-null`: „Internet-Test ohne Antwort, aber Daten fließen“ mit Messpunkt und Ziel |
| Router meldet „verbunden“, Prüfung ohne Antwort, keine Daten | „Antwortet nicht“ | Regel `gw-ping-null`: „Internet nicht erreichbar (kein Ping)“ |
| Prüfung steht noch aus | „Wird geprüft“ | „–“ |

Die eigene Prüfung von Home Assistant fragt keinen Router. Sie läuft nur nach einer fehlgeschlagenen Abfrage eines
Hauptrouters, nie nebeneinander doppelt.

## Alte Daten

Antwortet ein Router nicht, liefert `topology_mesh` seine letzten Geräte und Verbindungen mit `stale: true`.

- Solche Geräte heißen „zuletzt gesehen“, nie „verbunden“. Die Kachel „Geräte“ zählt sie getrennt.
- Empfang, Last, Speicher, Laufzeit, WAN-Zustand, Durchsatz und die Zahl der Geräte eines Routers ohne Antwort sind
  **unbekannt**, nicht der letzte Wert.
- Alte Geräte lösen keine Hinweise zum Empfang aus und zählen nicht als Problem.
- „Mein Internet geht nicht“ sagt bei einer alten Angabe „zuletzt im WLAN von …, Empfang nicht neu gemessen“ (Felder `stale` und
  `last_signal` im Schritt „device“; ohne die Felder bleibt der Satz wie bisher).
- Sieht ein anderer Router dasselbe Gerät frisch, gewinnt die frische Beobachtung (Wechsel des Routers). Das Gerät steht
  dann nur dort.

## WLAN-Netze: aus, still oder unbekannt

Ein WLAN-Netz hat drei Zustände, die nie vermischt werden:

| Zustand | Woran erkannt | Was die Anzeige sagt |
|---|---|---|
| ausgeschaltet | der Router meldet es selbst (`enabled: false` aus seiner Konfiguration) | „aus“ oder „ausgeschaltet“; sein eingestellter Kanal gilt nicht als benutzter Kanal |
| an, ohne Verkehr | der Router meldet es als an, die Zähler stehen | wie jedes eingeschaltete Netz. Kein Verkehr ist kein „aus“ |
| unbekannt | der Router antwortet nicht | „antwortet nicht“; seine letzten Angaben zählen nicht als „sendet“ |

- Dashboard-Karte, Abschnitt „WLAN“ (`cards/cardModel.ts`, `wifiRows`): „3 Router · 1 antwortet nicht · 5 GHz“. Gezählt
  werden nur Router, die antworten und das Netz senden. Ist es überall aus, steht „ausgeschaltet“.
- Kachel „WLAN“ in „Einfach“ (`wifiInfo`): „An 3 von 4 Routern“, „Ausgeschaltet“ nur, wenn jeder antwortende Router das sagt.
- Router-Karte und Tooltip in der Topologie: „aus“ statt des Kanals. Die WLAN-Lampen des gezeichneten Routers leuchten nur
  für eingeschaltete Netze.
- KI-Zugang: `router_detail` nennt je Netz `enabled`; `radio_plan` lässt Namen und Sendeleistung ausgeschalteter Netze weg.
- Meldet ein Router dasselbe Netz zweimal im selben Band (eines an, eines aus), gilt das eingeschaltete mit seinem Kanal.
  Die Reihenfolge der Meldungen ändert nichts.

## Last und Auslastung

| Meldung | Stützt sich auf | Stufe |
|---|---|---|
| „Viele Geräte: N Geräte an diesem Router (kein Nachweis für Last)“ (`ap-overloaded-<Router>`) | Anzahl der Geräte, mehr als 30 | Hinweis, keine Aufforderung |
| „Der Anschluss des Hauptrouters ist fast voll ausgelastet“ (`gw-wan-traffic-high`) | Durchsatz gegen die ausgehandelte Geschwindigkeit der WAN-Buchse, ab 90 % | Warnung |

Die Zahl der Geräte beweist keine Überlastung. Belegung des Kanals und Wiederholungen stehen nur in der
[WLAN-Funkanalyse](wifi-rf.md). Ist die Geschwindigkeit der WAN-Buchse unbekannt, gibt es keine Warnung zur Auslastung;
eine feste Grenze wie 900 Mbit/s gibt es nicht mehr. Die Buchse sagt nichts über den Tarif des Anbieters: Bei einem
Anschluss mit 100 Mbit/s an einer Gigabit-Buchse meldet sich diese Regel nie.

Die Kennungen der Regeln sind unverändert, damit Automationen und gespeicherte Auswahlen weiter passen.

## Neue Geräte und Sperren

| Text | Bedeutung |
|---|---|
| „Möglicherweise ein bekanntes Gerät: bitte prüfen“ | Nur der Name passt. Das ist eine Vermutung, kein Beweis, und keine Entwarnung. |
| „Sperren“ | Die Internet-Pause ist eingerichtet und kann sperren. |
| „Nur vermerken“ | Es kann nicht gesperrt werden. Das Gerät bleibt verbunden. |
| „Internet gesperrt, vom Router bestätigt“ | Der Router hat die Sperre zurückgemeldet. Im Heimnetz bleibt das Gerät erreichbar. |
| „Sperre angefordert, Bestätigung des Routers fehlt“ | Der Auftrag ist gespeichert, der Router hat ihn noch nicht bestätigt. |
| „Gäste-WLAN gezeigt, der Wechsel ist nicht geprüft“ | Kein Router kann ein Gerät in ein anderes WLAN schieben. |

## Ratschläge

- Nie pauschal „Stecker ziehen“. Der Rat steht nur dort, wo ein Router nicht antwortet, und nur mit dem Zusatz, dass
  gerade kein Update läuft.
- Installiert ein Router gerade eine Firmware, sagt der Knopf „Mein Internet geht nicht“: warten, Strom dran lassen
  (`update_running`). Das gilt auch, wenn der Hauptrouter während des Updates noch antwortet und das Internet fehlt.
- Ohne Messung gibt es keine Aufforderung, höchstens „warten und noch einmal prüfen“.

## Rechte

`tests/test_view_rights_contract.py` ruft jede Route der Integration als normaler Benutzer auf.

- Jede schreibende Route lehnt einen normalen Benutzer ab, auch wenn das Panel für alle freigegeben ist. Vier Ausnahmen
  sind dort einzeln benannt und begründet: der Knopf „Mein Internet geht nicht“, das Anzeigen des Gäste-WLANs nach
  Freigabe, der Schalter der Internet-Pause für freigegebene Geräte und die Annahme von Messwerten des Traffic-Collectors
  mit eigenem Schlüssel.
- Ist das Panel nicht freigegeben, bekommt ein normaler Benutzer von keiner Route eine Antwort.
- Die Ansicht „Einfach“ oder „Experte“ ändert keine Rechte: Sie wird nur im Browser gewählt, der Server kennt sie nicht.
- Eine neue Route ohne Prüfung lässt den Test scheitern.

## Tests

| Was | Test |
|---|---|
| Router, WAN und Internet getrennt; alte Daten; Last | `frontend/topology/src/simple/status.test.mjs`, `tests/test_status_truth.py` |
| Vier Router: Ausfall eines Zugangspunkts, Hauptrouter ohne Antwort, Leitung getrennt, Wiederkehr; alle Ansichten sagen dasselbe | `tests/test_status_four_routers.py`, `frontend/topology/src/simple/status.test.mjs` („Q4“) |
| WLAN aus, still oder unbekannt, in beiden Reihenfolgen | `frontend/topology/src/cards/cards.test.mjs`, `simple/simple.test.mjs`, `devices/devices.test.mjs`, `tests/test_llm_tools.py` |
| Eigene Prüfung von Home Assistant, kein zusätzlicher Router-Aufruf bei vier Routern | `tests/test_internet_log_engine.py`, `tests/test_status_truth.py` |
| Neue Geräte | `frontend/topology/src/newcomers/newcomers.test.mjs`, `tests/test_new_devices.py` |
| Kein Stromziehen während eines Updates | `tests/test_internet_help.py`, `frontend/topology/src/helpcheck/help.test.mjs` |
| Rechte | `tests/test_view_rights_contract.py` |

## Grenzen

- Gemessen wird von Home Assistant aus. Ein Gerät im WLAN kann trotzdem kein Internet haben.
- Kurze Aussetzer zwischen zwei Abfragen fehlen. Zustände gelten für den Zeitpunkt der letzten Abfrage.
- Alles ist mit nachgestellten Routern geprüft, nichts an der echten Anlage.
