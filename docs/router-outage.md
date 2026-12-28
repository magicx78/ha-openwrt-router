# Was wäre, wenn ein Router ausfällt?

Tippe auf einen Router und sieh, was ohne ihn passiert: Ist das Internet weg, welche Router und Geräte fallen
mit aus, welche wechseln vermutlich zu einem anderen Router? Nur eine Rechnung: Es wird nichts abgeschaltet, und
kein Router wird dafür gefragt.

## Wo es steht

| Ansicht | Ort | Inhalt |
|---|---|---|
| Einfach | Zeile „Router“, einen Router antippen | ein Satz, dann Router und Geräte in Gruppen, dazu die beste Reihenfolge für Neustart oder Update |
| Experte | Topologie, Router antippen, „Folgen zeigen“ | derselbe Inhalt im Seitenfenster |
| Experte | Enterprise → „Was wäre, wenn“ | alle Router nebeneinander, je Gerät Folge, Sicherheit und Grundlage (Port-Tabelle, dBm, Anmeldung) |

Alle lesen `GET /api/openwrt_topology/what_if` (gleiche Rechte wie die Topologie). Die Antwort enthält keine
vollständigen MAC-Adressen und keine IP-Adressen von Geräten.

## Die vier Folgen für ein Gerät

| Folge | Wann |
|---|---|
| ohne Verbindung | am Kabel dieses Routers, oder kein anderer Router sendet sein WLAN |
| ohne Internet | sein Router oder Switch läuft weiter, hat aber keinen Weg mehr zum Hauptrouter |
| vielleicht ohne Verbindung | ein anderer Router sendet dasselbe WLAN, aber es ist nicht gemessen, ob er das Gerät erreicht |
| wechselt vermutlich | ein anderer Router hört das Gerät jetzt mit mindestens −80 dBm im selben WLAN, oder es war dort in den letzten 24 Stunden angemeldet |

−80 dBm ist ein Startwert und nicht kalibriert.

## Sicher oder vermutlich

An jedem Eintrag steht eines der beiden Wörter (bei „vielleicht“: unklar).

- **sicher:** Der Router sieht den anderen Router oder das Gerät in seiner eigenen Port-Tabelle, oder jede
  Verbindung auf dem Weg ist gemessen (LLDP, verwalteter Switch) oder von Hand eingetragen.
- **vermutlich:** Die Verbindung ist abgeleitet oder läuft per Funk (ein Mesh findet vielleicht einen anderen
  Weg), oder der Router antwortet gerade nicht und sein letzter Stand wird benutzt. Ein Wechsel ist immer nur
  vermutlich, denn darüber entscheidet das Gerät.
- **nicht bekannt:** Lässt sich ein Router nicht einordnen, steht sein Name dabei, statt ihn wegzulassen.

Zwei Access Points an einem Port des Hauptrouters sehen in der Topologie wie Nachbarn an einem Switch aus, auch
wenn einer hinter dem anderen hängt. Hier entscheidet die Port-Tabelle des mittleren Routers.

## Beste Reihenfolge für Neustart oder Update

Grundlage ist die Reihenfolge der [Router-Updates](firmware-update.md): erst die Router am Rand, zuletzt der
Hauptrouter. Zusätzlich gilt: Ein Router kommt immer nach allen, die an ihm hängen. Ohne erkannten Hauptrouter
steht dabei, dass die Reihenfolge nur geraten ist.

## Was nicht zu sehen ist

- Kabelgeräte, die lange nichts gesendet haben, fehlen in der Port-Tabelle.
- Gleicher Netzname heißt nicht gleiches Passwort. Kennt das Gerät das Passwort nicht, wechselt es nicht.
- Ob ein Mesh wirklich einen neuen Weg findet, zeigt erst der Ausfall.
- Modem und Anschluss des Anbieters gehören nicht zur Rechnung.
- Router ohne Daten seit dem Start von Home Assistant werden mit Namen genannt, ihre Geräte fehlen.
- Empfang an anderen Routern ist nur bekannt, wo usteer läuft; sonst steht dort „vielleicht“.

## Dateien und Prüfung

- `whatif_model.py` (Regeln, reine Logik), `whatif_views.py` (Sammeln aus der letzten Abfrage, Route),
  Frontend in `frontend/topology/src/whatif/`.
- `tests/test_whatif.py` und `src/whatif/whatif.test.mjs`; beim Entwickeln zeigt `?whatifmock` (auch `=gaps`,
  `=single`) erfundene Router.
- 2026-12-28 in einem Test-Home-Assistant mit drei simulierten Routern in Reihe geprüft. An der echten Anlage
  noch nicht angesehen.
