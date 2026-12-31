# Wochenbericht über das Netz

Der Bericht sagt, was in einer Woche los war und was neu ist. Eine Woche geht von Montag 00:00 bis
Sonntag 24:00 in der Zeitzone von Home Assistant. Gespeichert werden die letzten 12 Berichte, dazu
kommt die laufende Woche. Ein fertiger Bericht ändert sich nicht mehr.

- **Einfach:** Karte „Wochenbericht“ in Alltagssprache, ohne MAC-Adressen.
- **Experte:** „Enterprise“ → „Wochenbericht“ mit Vorfällen, neuen Geräten, Routern und Tagen.

## Woher die Daten kommen

Einmal je Minute liest die Integration, was schon im Speicher liegt. **Der Bericht fragt keinen Router
ab, und nichts verlässt Home Assistant.**

| Im Bericht | Quelle |
|---|---|
| Router erreichbar / ohne Antwort | Ergebnis der letzten Abfrage je Router |
| Probleme | Vorfälle der Network Intelligence, ohne ignorierte und ohne reine Folgefehler |
| Internet-Ausfälle | Internet-Protokoll, wenn vorhanden; sonst WAN-Vorfälle der Network Intelligence, nie beide |
| Neue WLAN-Geräte | Ereignis `openwrt_router_new_device_event` |
| Datenmenge | Byte-Zähler der WAN-Schnittstelle |
| Geräte gleichzeitig | verschiedene WLAN-Geräte über alle Router |

## Vorfälle über Mitternacht

Ein Vorfall steht in jeder Woche, in der er andauerte. Endet er genau am Montag um 00:00, gehört er nur zur alten Woche.
Beginnt er genau dann, nur zur neuen.

## Lücken

Fehlende Daten sind nie „alles gut“:

- Zeit zählt nur als beobachtet, wenn Home Assistant lief und die Integration nachgesehen hat.
- Fehlen Tage oder Teile davon, nennt der Bericht sie. Die Überschrift behauptet dann nicht, dass es
  keine Probleme gab.
- Lief die Network Intelligence nicht, ist die Zahl der Probleme „unbekannt“ und nicht 0.
- Der erste Bericht beginnt mit dem Einspielen und sagt, seit wann aufgezeichnet wird.

## Benachrichtigung

Ab Werk aus. Administratoren schalten sie im Bericht ein. Sie erscheint in Home Assistant, montags ab
8 Uhr, mit Zahlen und einem Link, ohne Geräte- oder Routernamen. War Home Assistant länger als sieben
Tage nach dem Wochenende aus, entfällt sie.

Im [Urlaubsmodus](vacation-mode.md) kommt keine Benachrichtigung.

Das Ereignis `openwrt_router_weekly_report_event` kommt immer, auch ohne Benachrichtigung. Felder:
`start`, `end`, `problems` (Zahl oder leer = unbekannt), `new_devices`, `coverage` (0 bis 1).
Beispiel für eine Meldung aufs Handy (der Gerätename ist ein Platzhalter):

```yaml
triggers:
  - trigger: event
    event_type: openwrt_router_weekly_report_event
actions:
  - action: notify.mobile_app_mein_handy
    data:
      title: Wochenbericht
      message: >-
        Probleme: {{ trigger.event.data.problems
        if trigger.event.data.problems is not none else 'unbekannt' }},
        neue Geräte: {{ trigger.event.data.new_devices }}
```

Diese Meldung läuft über den Push-Dienst der Companion-App und verlässt damit das eigene Netz.

## Rechte und Speicherung

- Lesen darf jeder, der das Panel sehen darf. Die Benachrichtigung ändern nur Administratoren; das
  Backend prüft das.
- Routen: `GET /api/openwrt_router/weekly`, `POST /api/openwrt_router/weekly/settings`
  mit `{"notify": true}`.
- Datei: `.storage/openwrt_router.weekly_report`. Sie enthält MAC-Adressen und Namen neuer Geräte. Wird
  ein Router aus der Integration entfernt, verschwinden seine Daten auch aus alten Berichten.
- Der Diagnose-Download enthält nur Zahlen zum Bericht, keine Geräte.

## Grenzen

- Neue Geräte ohne Namen erscheinen mit Hersteller („Gerät von Sonos“), wenn ihre Adresse ihn verrät.
- „Neu“ sind nur Geräte im WLAN. Kabelgeräte fehlen. Handys mit wechselnder privater MAC-Adresse
  können mehrmals als neu erscheinen.
- Datenmengen sind Mindestwerte: Nach einem Router-Neustart oder langer Lücke wird neu angesetzt, und
  mit Hardware-Offloading zählt der Router nicht alles.
- Der Bericht ist mit Tests und Beispieldaten geprüft, noch nicht über eine volle Woche an einer
  echten Installation.

## Entwicklung

`npm run dev`, dann `/?weeklymock` (Administrator) oder `/?weeklymock&nonadmin`. Beispieldaten:
`src/weekly/weeklyMock.ts`. Code: `weekly_model.py`, `weekly_engine.py`, `weekly_views.py`.
