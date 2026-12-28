# Änderungen am Netz und der Rückgängig-Knopf

Das Panel listet auf, was über Home Assistant am Netz geändert wurde: was, wann, von wem und wie es vorher war.
In jeder Zeile steht ein Knopf „Rückgängig“, wenn es einen Rückweg gibt. Nur Administratoren sehen die Liste.

- **„Einfach“:** Zeile „Änderungen“ mit den letzten fünf, auf Wunsch allen Änderungen. Nächtliche Routine
  (Nachtruhe, automatische Kanalwahl) fehlt hier, damit die eigenen Handgriffe zu finden sind.
- **„Experte“:** Tab „Änderungen“ unter „Enterprise“, Bereich „Diagnose und Verlauf“. Dazu Routine, Filter nach Router und technische Angaben.

## Was sich zurücknehmen lässt

| Änderung | Zurück? |
|---|---|
| WLAN an oder aus (Schalter, Nachtruhe, Master-Router) | ja |
| Dienst gestartet oder gestoppt | ja |
| WireGuard, DuckDNS an oder aus, im Ganzen oder ein einzelner Zugang oder Eintrag | ja |
| Portfreigabe geöffnet oder geschlossen | ja |
| Portfreigabe angelegt, geändert oder gelöscht | ja, mit derselben Zeitgrenze; ist sie abgelaufen, kommt die Freigabe geschlossen zurück |
| Internet-Pause | ja |
| Firewall-Regel, auf allen Routern des Drucks zugleich | ja, solange die Firewall seitdem niemand geändert hat ([firewall.md](firewall.md)) |
| Kanal, Kanalbreite | ja |
| Feste Adresse eines Geräts, Adressvergabe eines Netzes ([DHCP](dhcp.md)) | ja, solange das Ändern dort erlaubt ist |
| Gerät ins VPN geholt | ja, es wird wieder entfernt |
| Gerät aus dem VPN entfernt | nein, sein Schlüssel ist nicht gespeichert |
| WLAN-Passwort | nein, Passwörter werden nie gespeichert |
| Router-Update, Zusatzprogramme | nein |
| Neustart eines Routers, WLAN neu laden | nein, es gibt nichts zurückzustellen |

Die Zeile sagt jeweils, warum es nicht geht.

## Regeln

- **Ein Druck, eine Zeile.** Hat ein Druck mehrere Router geändert, nimmt „Rückgängig“ alle zurück. Folgt ein Router
  dem [Master-Router](plans/2026-12-01-master-router.md), gibt der Master auch den Rückweg weiter.
- **Der Reihe nach.** Wurde dasselbe mehrmals geändert, geht zuerst die neueste Änderung zurück, dann die davor.
- **Nichts überschreiben.** Gilt am Router inzwischen etwas anderes als das, was die Zeile sagt, gibt es keinen
  Knopf, und es wird nichts geschrieben.
- **Zweimal fragen,** wenn der Rückweg etwas ausschaltet oder aus dem Internet erreichbar macht. Ist über den
  WireGuard-Tunnel oder den Zugang gerade jemand verbunden, warnt die Zeile noch einmal.
- **„Doch wieder so“** stellt eine zurückgenommene Änderung wieder her. Danach steht dort wieder „Rückgängig“. Die
  Knöpfe stehen immer an der ursprünglichen Änderung, nicht noch einmal am Rückweg.
- **Derselbe Weg wie sonst.** Der Rückweg benutzt den Schalter oder das Modul, das die Änderung gemacht hat. Alle
  Sperren und Prüfungen dort gelten auch hier, zum Beispiel der Wartungsmodus.
- **Passwörter und Schlüssel werden nie gespeichert.** Findet die Liste in einem Eintrag etwas, das danach aussieht,
  wirft sie den Wert weg, und die Zeile ist nicht mehr umkehrbar.

## Grenzen

- Nicht in der Liste: was jemand direkt am Router ändert (dafür [Router-Sicherungen](configuration-manager.md) mit
  Vergleich), Neustarts der [Selbstheilung](self-healing.md) (eigener Verlauf) und die Rechte-Datei der Integration.
- Die Liste beginnt mit dem Update auf diese Version. Ältere Änderungen kennt sie nicht.
- Höchstens 400 Einträge, davon 150 automatische, und höchstens 180 Tage.
- Wird ein Router aus der Integration entfernt, verschwinden seine Einträge.
- Ist ein Router nicht erreichbar, wartet die Zeile, bis er wieder da ist.
- Kennt Home Assistant den neuen Stand noch nicht und zeigt schon „aus“, ergibt ein weiteres „aus“ keine Zeile.
- Schaltet jemand direkt am Router um, während der letzte Abruf noch keine 90 Sekunden nach einer eigenen Änderung
  liegt, sieht die Liste das erst danach.

## Für neue Module

Wer auf einen Router schreibt, meldet die Änderung und den Rückweg:

```python
async with async_manual_action(hass, entry_id, ManualAction.…, ziel, context) as outcome:
    outcome.note(Change(kind="firewall.rule", ref="…", name="Drucker sperren", before=…, after=…))
    …schreiben…

async_register_undo(hass, "firewall.rule", state=lese_heute, undo=stelle_zurueck)
```

- `note` steht **vor** dem Schreiben. Gespeichert wird bei Erfolg und bei unklarem Ausgang.
- `ref` bleibt über Neustarts gleich. `name` versteht ein Laie.
- `before` und `after` sind Werte, die sich als JSON speichern lassen, ohne Geheimnisse. Ein Fingerabdruck beginnt mit
  `sha256:`, sonst hält ihn die Liste für einen Schlüssel.
- `state` liefert den heutigen Wert, `undo` schreibt `item.before` über den normalen Weg des Moduls und meldet das
  selbst wieder mit `note`.
- Eine Änderung auf mehreren Routern wird eine Zeile, wenn Name und neuer Wert gleich sind und sie zum selben Druck
  gehört. Unterscheiden sich die Werte je Router, gibt das Modul allen dieselbe `group`.
- `final=True`, wenn es keinen Rückweg gibt. Ohne `note` erscheint eine Zeile ohne Knopf.
- Der Satz zur Art steht in `frontend/topology/src/changes/changeText.ts`.

## Technik

`change_log.py` (Liste, Regeln, Speicher `openwrt_router.changes`), `change_views.py` (`GET
/api/openwrt_router/changes`, `POST …/changes/undo`), Meldung über `heal_guard.ManualOutcome.note`. Panel:
`frontend/topology/src/changes/`, Beispieldaten mit `?changesmock` (auch `=empty`, `=inuse`). Tests:
`tests/test_changes.py`, `changes.test.mjs`.

Geprüft am 2026-12-28 mit einem Test-Home-Assistant gegen OpenWrt 25.12.7 in einer virtuellen Maschine: WLAN,
WireGuard, einzelner VPN-Zugang, DynDNS im Ganzen und ein Eintrag, Portfreigabe, Dienst und neues VPN-Gerät geändert,
zurückgenommen und am Router nachgelesen. Kanal, Kanalbreite, Internet-Pause und Master-Router nur mit simulierten
Routern. Am echten Router am 2026-12-28 mit 1.76.0: Gäste-WLAN an einem Access Point aus und mit „Rückgängig“ wieder an,
und eine neue Portfreigabe zurückgenommen, beides am Router nachgelesen. Die übrigen Arten dort noch nicht.
