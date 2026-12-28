# Geräte am besten Router

Zeigt, welche WLAN-Geräte nicht gut verbunden sind, obwohl es besser ginge, und ob das am Router oder am
Gerät liegt. Nur Anzeige: Die Integration schickt kein Gerät weg und stellt nichts um.

## Wo es steht

| Ansicht | Ort | Inhalt |
|---|---|---|
| Einfach | Karte „Geräte am besten Router“ | je Gerät ein Satz und ein Rat, ohne Messwerte |
| Experte | Enterprise → „WLAN-Abstimmung“, Abschnitt „Geräte am besten Router“ | Router, Band, dBm, Anmeldungen, mögliche Ursache, Lücken an den Routern |

Beide lesen `GET /api/openwrt_router/enterprise/wifi/router_choice` (gleiche Rechte wie die WLAN-Abstimmung).
Mit nur einem WLAN-Router erscheint nichts.

## Was gemeldet wird

| Befund | Regel |
|---|---|
| Besserer Router da | Ein anderer Router hört das Gerät im selben Netz und Band mindestens 8 dB stärker, und das Gerät klebt oder ist schwach seit mindestens zehn Minuten |
| Meldet sich oft neu an | Mindestens 20 Anmeldungen in 24 Stunden, über alle Router gezählt (Startwert, nicht kalibriert) |
| Schwacher Empfang | −75 dBm oder schlechter seit zehn Minuten, und kein deutlich besserer Router gemessen |

Jedes Gerät steht höchstens einmal in der Liste, mit dem obersten zutreffenden Befund.

„Wer fliegt über eine Woche immer wieder raus?“ beantwortet [Sorgenkinder](trouble-devices.md).

## Woher die Daten kommen

Aus der normalen Abfrage, ohne neuen Router-Aufruf. usteer weiß auf jedem Router, welches Gerät sein eigener
Router und die anderen Router mit usteer wie stark hören. Die Antworten **aller** Router werden zusammengelegt.
So werden auch Geräte an einem Router ohne usteer verglichen.

## Mögliche Ursachen

| Ursache | Wer |
|---|---|
| usteer fehlt auf einem beteiligten Router, läuft aber auf anderen | Router |
| Dasselbe Netz läuft auf zwei Funkmodulen desselben Bands | Router |
| 802.11v (`bss_transition`) ist im Netz des Geräts aus, es bekommt keinen Wechselhinweis | Router |
| 802.11v ist an, das Gerät bleibt trotzdem | Gerät |
| Schwacher Empfang ohne besseren Router | Standort |
| Unklar | Einstellungen nicht lesbar oder nichts Auffälliges |

Es zählt nur `bss_transition`. `ieee80211v` kennt OpenWrt nicht, die Einstellung hat keine Wirkung.

Die Ursache folgt aus den Einstellungen. Sie ist ein Hinweis, kein Beweis.

## Grenzen

- **Ohne usteer keine Vergleichswerte.** Dann bleiben „meldet sich oft neu an“ und „schwacher Empfang“.
- **Viele ruhende Geräte hört nur ihr eigener Router.** Beide Ansichten nennen, für wie viele Geräte es einen
  Vergleich gibt. „Kein Gerät gefunden“ heißt nicht „alle richtig“.
- usteer nennt kein Alter der Messwerte.
- Ein Router, der in Home Assistant mit einem Namen statt einer IP-Adresse eingerichtet ist, wird in den
  Antworten der anderen Router nicht erkannt.
- Bandwechsel (2,4 gegen 5 GHz) werden nicht bewertet.
- Meldet ein Gerät sich an mehreren Routern zugleich, zählt der stärkere Eintrag. Der andere ist meist veraltet.

## Datenschutz

Die Antwort nennt Gerätenamen und die letzten zwei Stellen der MAC, nie die ganze Adresse, keine IP und
keinen WLAN-Namen.

## Code

`router_choice.py` (reine Logik), `fleet.router_choice_output` (sammelt die Router ein),
`rf_views.RfRouterChoiceView` (Route), `frontend/topology/src/choice/`. Beispieldaten beim Entwickeln:
`/?choicemock` (auch `=ok`, `=weak_only`, `=single`, `=unknown`). Tests: `tests/test_router_choice.py`, `choice.test.mjs`.
