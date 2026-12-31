# „Mein Internet geht nicht“

Ein Knopf in der Ansicht „Einfach“. Er prüft das Gerät, von dem aus gefragt wird, das WLAN, die Router
und das Internet und nennt in einem Satz, woran es liegt. Darunter steht, was man tun kann und was
geprüft wurde. Jeder, der das Panel sehen darf, darf den Knopf drücken.

Code: `internet_help.py` (Regeln und Sammeln), die Prüfungen in `api.py` (`async_help_*`),
`frontend/topology/src/helpcheck/` (Knopf und Sätze).

## Was geprüft wird

| Schritt | Wie | Woher |
|---|---|---|
| Dieses Gerät: kommt es ins Internet? | zwei kurze Anfragen, eine Antwort genügt | Browser des Geräts |
| Dieses Gerät: wo hängt es, wie ist der Empfang, ist es pausiert? | Adresse der Anfrage gegen die Geräteliste | letzter Abruf der Router |
| WLAN | Ist mindestens ein WLAN-Netz eingeschaltet? | letzter Abruf der Router |
| Router | Antwortet jeder Router? | jetzt, von Home Assistant aus |
| Internet | 8.8.8.8 und 1.1.1.1, je zwei Versuche | jetzt, von Home Assistant aus |
| Verbindung zum Anbieter | Zustand des WAN-Anschlusses am Hauptrouter | jetzt, nur ohne Antwort aus dem Internet |
| Internet vom Router aus | bis zu sechs Pings des Hauptrouters | jetzt, nur ohne Antwort aus dem Internet |
| Namensauflösung (DNS) | zwei Fragen an den Hauptrouter | jetzt, nur wenn das Internet da ist |

## Welcher Satz erscheint

Es gilt der erste passende Fall.

**Kein Internet zu Hause**

| Fall | Bedingung |
|---|---|
| Ein Router installiert ein Update (`update_running`) | ein Router, der nicht antwortet, schreibt gerade seine Firmware: warten, Strom dran lassen |
| Kein Router antwortet (`all_routers_down`) | mehrere Router, keiner antwortet |
| Der Hauptrouter antwortet nicht (`main_down`) | Hauptrouter ist bekannt und antwortet nicht |
| Keine Verbindung zum Anbieter (`line_down`) | der Hauptrouter meldet „getrennt“ |
| Wahrscheinlich der Anbieter (`provider`) | der Hauptrouter ist verbunden, aus dem Internet kommt nichts |
| Keine Antwort aus dem Internet (`no_answer`) | es ist nicht bekannt, ob der Hauptrouter verbunden ist |
| Nicht sicher zu sagen (`unclear`) | die Prüfung hat hier noch nie funktioniert, und der Router kann nicht selbst prüfen |

**Internet ist da**

| Fall | Bedingung |
|---|---|
| Gerät pausiert (`paused`) | Internet-Pause ist für dieses Gerät an |
| Nicht im Heimnetz (`outside`) | Zugriff über Home Assistant Cloud oder von einer fremden öffentlichen Adresse |
| Router findet keine Seiten (`dns`) | Der Router antwortet auf eigene Namen, aber nicht auf Namen im Internet, und das Gerät kommt nicht nachweislich hinaus |
| WLAN aus (`wifi_off`) | kein WLAN-Netz ist an, und das Gerät kommt nicht nachweislich hinaus |
| Ein anderer Router antwortet nicht (`router_down`) | mit Namen |
| Schlechter Empfang (`weak`) | schwächer als −75 dBm |
| Nur dieses Gerät (`device`) | der Browser kommt nicht hinaus |
| Nur Home Assistant (`ha_offline`) | der Router kommt hinaus, Home Assistant nicht |
| Hauptrouter schweigt (`main_silent`) | das Internet läuft, der Hauptrouter antwortet Home Assistant nicht |
| Langsam (`slow`) | Antwortzeit über 100 ms |
| Alles in Ordnung (`ok`) | nichts davon; dazu der Hinweis, wenn das Internet in den letzten zwei Stunden weg war |

**Home Assistant antwortet gar nicht.** Dann sagt der Browser, was er selbst weiß: kein Netz, Internet
ohne Home Assistant (mobile Daten, unterwegs) oder beides nicht erreichbar. Das geht nur, wenn die Seite
schon offen ist. Lässt sie sich nicht mehr laden, hilft auch der Knopf nicht.

## Grenzen

- WLAN, Empfang und der Router des Geräts stammen vom letzten Abruf, meist etwa eine Minute alt.
- Ist die letzte Abfrage eines Routers fehlgeschlagen, sind seine Angaben von vorher. Sie zählen dann nie als Ursache: Alter
  schlechter Empfang ergibt nicht `weak`, und „WLAN aus“ wird nur behauptet, wenn jeder Router gerade geantwortet hat.
  Im Schritt „Gerät“ steht der alte Ort noch da, aber ohne grünen Haken, solange der Browser nicht hinauskommt.
- Das Gerät wird an seiner IPv4-Adresse erkannt. Über IPv6, einen Proxy oder ein VPN heißt es „nicht
  erkannt“. Der Rest der Prüfung läuft trotzdem.
- „Wahrscheinlich der Anbieter“ kann auch ein Modem oder eine FRITZ!Box vor dem Router sein. Deshalb steht
  der Neustart des Modems vor dem Anruf.
- Erlaubt der Router keinen Ping (Recht fehlt), entscheidet allein die Prüfung von Home Assistant aus.
- Werbeblocker können den Test im Browser stören. Darum genügt eine von zwei Antworten.

## Router, Datenschutz

- Auf den Routern wird nur gelesen. Es wird nichts geändert, installiert oder gespeichert. Der Ping vom
  Router läuft auch bei ausgeschalteten „Tests vom Router aus“, weil jemand die Prüfung gerade verlangt hat.
- Ohne Druck auf den Knopf passiert nichts. Mehrere Anfragen innerhalb von fünf Sekunden kosten eine Prüfung.
- Nach außen gehen: Verbindungen zu 8.8.8.8 und 1.1.1.1, über den eigenen Router eine Frage nach einem
  zufälligen Namen unter `example.com`, und aus dem Browser je eine Anfrage an
  `brands.home-assistant.io` und `example.com`, ohne Cookies und ohne Herkunftsangabe. Keine davon enthält
  Angaben über Netz, Geräte oder Nutzer.

## Schnittstelle

`POST /api/openwrt_topology/internet_help` mit `{"device_online": true|false|null}`. Antwort: `cause`
(Fall), `names` (betroffene Router), `steps` (Gerät, WLAN, Router, Internet) und `outage` (Ausfall aus dem
[Internet-Protokoll](internet-log.md)). Im Schritt „Gerät“ heißt `stale`, dass Router und Ort von vor einer
fehlgeschlagenen Abfrage sind; der Empfang von damals steht in `last_signal` in dBm. Die Sätze stehen in `helpcheck/helpModel.ts`; ein Test prüft, dass
jeder Fall einen hat.

Ansehen beim Entwickeln: `/?nonadmin&helpmock=provider` (auch `main_down`, `router_down`, `weak`, `device`,
`offline`).
