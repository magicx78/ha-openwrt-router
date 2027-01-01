# Prüfung vor einem Update von Home Assistant

Ziel: Probleme mit einer neuen Home-Assistant-Version finden, bevor sie eingespielt wird.
Die Prüfung aktualisiert Home Assistant nie selbst.

## Automatischer Lauf in GitHub

`.github/workflows/ha-compat.yaml` läuft montags und donnerstags, auf Knopfdruck
(Actions → „HA Compatibility Check“ → „Run workflow“) und bei Änderungen an der Prüfung selbst.

| Schritt | Was geprüft wird |
|---|---|
| Versionen (`scripts/ha_versions.py`) | neueste stabile Version auf PyPI und die Beta, solange sie neuer ist |
| Tests | die volle Testsuite gegen genau diese Versionen |
| Namen (`scripts/check_ha_api.py`) | ob es jeden Namen, den die Integration aus Home Assistant importiert, dort noch gibt |
| Veraltetes | Warnungen „deprecated“ und „will stop working in Home Assistant …“ aus Import und Tests; nur ein Hinweis, kein Fehler |

Schlägt etwas fehl, auch schon die Installation, ist der Lauf rot und es entsteht ein Issue mit dem
Label `ha-compat`: eines je stabiler Version und eines je Beta-Reihe. Das Ergebnis der Namensprüfung
steht in der Zusammenfassung des Laufs.

Lässt sich die Liste der Versionen nicht abfragen, endet der Lauf rot (`ha_versions.py` endet mit 2).
„Nicht ermittelt“ gilt nie als „es gibt keine Beta“.

Die Schritte „genau diese Version installieren, die installierte Version belegen, testen, Namen prüfen“
stehen einmal in `.github/actions/ha-tests`. Dieselben Schritte prüfen in `tests.yaml` die niedrigste
unterstützte Version aus `hacs.json` und vor einem Release die Beta ([release-ablauf.md](release-ablauf.md)).
Der normale Lauf mit Python 3.14 in `tests.yaml` prüft zusätzlich, dass pip wirklich die neueste stabile
Version installiert hat (`ha_versions.py --installed-is-stable`), und liest die Namen und Warnungen aus.

Monatsversionen erscheinen am ersten Mittwoch des Monats, die Beta meist eine Woche davor. Geplante
Läufe startet GitHub mitunter Stunden später.

## Von Hand

```bash
HA_OPENWRT_TEST_PY=3.14 scripts/test-env.sh rebuild     # neueste stabile Version holen
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh
"$(HA_OPENWRT_TEST_PY=3.14 scripts/test-env.sh python)" scripts/check_ha_api.py
```

## Direkt vor dem Neustart: läuft ein Druck?

Ein Update startet Home Assistant neu. Hängt an derselben Maschine ein 3D-Drucker, darf dann kein Druck laufen.

| Zustand des Druckers | Bedeutung | Neustart |
|---|---|---|
| bereit, fertig, abgebrochen | kein Druck | ja |
| druckt, pausiert, heizt | Druck läuft | nein, warten |
| „nicht verfügbar“ oder „unbekannt“, auch wenn die Entität fehlt | **nicht bekannt**, nicht „kein Druck“ | nein |

Im dritten Fall kann ein Druck laufen, während nur die Verbindung zum Drucker fehlt. Dann nachsehen: am
Drucker selbst, auf seiner Webseite oder über die Kamera. Erst wenn ein Mensch bestätigt hat, dass nichts
druckt, geht es weiter, und diese Bestätigung gilt nur für diesen einen Neustart. Die Integration prüft den
Drucker nicht selbst; die Regel gilt für jeden, der ein Update einspielt, auch für einen KI-Assistenten.

## Grenzen

- Die Tests arbeiten mit nachgebauten Routern und weitgehend mit einem nachgebauten Home Assistant.
  Ein grüner Lauf ist kein Beweis für jede echte Anlage.
- Geprüft wird nur diese Integration, nicht andere Integrationen, Karten oder Apps.
- Vor jedem Update ein Backup anlegen und die Änderungshinweise der Version lesen.
