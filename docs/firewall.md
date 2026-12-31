# Firewall: Welches Netz darf wohin?

Ein Router mit OpenWrt trennt Netze voneinander: Gäste sollen ins Internet, aber nicht an deinen Computer. Diese
Ansicht zeigt für **alle Router zusammen**, was wirklich gilt, und ändert es auf Wunsch.

- **Einfach:** Karte „Netze trennen (Firewall)“. Je Netz eine Liste der Ziele mit einem Schalter in jeder Zeile,
  darunter Ausnahmen in Worten, oben Hinweise mit „Beheben“.
- **Experte:** Tab „Firewall“ unter „Enterprise“. Je Router eine Matrix „Wer darf wohin“, Regeln, Weiterleitungen,
  Zonen und Grundeinstellung, dazu die Unterschiede zwischen den Routern.

Beides sehen **nur Administratoren**. Freigaben aus dem Internet stehen unter [Portfreigaben](port-openings.md);
hier werden sie nur erwähnt und nie geändert.

## Ab Werk wird nur gelesen

Beim ersten Schalter fragt Home Assistant, ob es die Firewall ändern darf. „Wieder sperren“ am Ende der Karte nimmt
das zurück. Die Erlaubnis gilt für alle Router.

## So läuft eine Änderung

1. **Vorschau.** Home Assistant liest die betroffenen Router frisch und rechnet aus, was sich ändert: „Gäste dürfen nicht
   mehr ins Heimnetz.“ Am Router passiert noch nichts.
2. **Probe.** Alle betroffenen Router laden die neuen Regeln, ohne sie zu speichern. Ein Wächter auf dem Router selbst
   stellt nach drei Minuten die alten wieder her, auch wenn Home Assistant oder das Netz ausfällt.
3. **Prüfung.** Home Assistant baut zu allen Routern neue Verbindungen auf und vergleicht die geladenen Regeln mit dem
   Plan. Stimmt etwas nicht, geht sofort alles zurück.
4. **Behalten.** Du probierst aus, ob alles geht, und drückst „Alles gut, behalten“. Erst dann wird gespeichert. Wer sich
   selbst ausgesperrt hat, kann nicht drücken, und die alten Regeln kommen von selbst wieder.
5. **Rückgängig machen** geht nach dem Speichern, solange die Firewall seitdem niemand geändert hat. Auch das läuft erst
   auf Probe.

Jede gespeicherte Änderung steht auch in der Liste [„Änderungen“](changes.md). Dort geht „Rückgängig“ ebenso für ältere
Änderungen, der Reihe nach und auf allen Routern zugleich. Nach der Rückfrage bestätigt Home Assistant selbst: Es
speichert den alten Stand, wenn alle Router damit antworten, sonst bleibt der jetzige.

Verbindungen, die schon liefen, können weitergehen, bis sie neu aufgebaut werden.

**Wenn etwas dazwischenkommt,** steht am Ende je Router, wo er steht:

| Anzeige | Bedeutung |
|---|---|
| gespeichert | Der Router hat die neuen Regeln behalten. |
| alte Regeln | Der Router hat geantwortet: Es gelten wieder die alten. |
| unklar | Der Router hat bis 45 Sekunden nach den drei Minuten nicht geantwortet. Sein Wächter hat die Probe dann zurückgenommen, gesehen hat es aber niemand. |
| Fehler | Der Router hat die Änderung abgelehnt, bei ihm wurde nichts geladen. |

- Geht die Antwort auf die Probe verloren, fragt Home Assistant nach, statt die Änderung noch einmal zu schicken. Bleibt
  auch die Nachfrage ohne Antwort, gilt der Router nicht als unverändert: Er wird mit den anderen zurückgenommen und steht
  am Ende auf „alte Regeln“ oder „unklar“.
- Home Assistant wiederholt nach einem unklaren Ende nichts von selbst, auch nicht nach einem Neustart.
- Haben nur einige Router gespeichert, steht nur bei diesen ein Eintrag in „Änderungen“.
- Kann Home Assistant den Stand des Laufs nicht auf seine Platte schreiben (Speicher voll), läuft die Änderung trotzdem zu
  Ende. Es steht eine Warnung im Protokoll von Home Assistant; nach einem Neustart wüsste es von diesem Lauf nichts.

**Abgelehnt wird immer:**

- was Home Assistant vom Router aussperrt,
- was aus dem Internet etwas öffnet (dafür gibt es die Portfreigaben),
- eine Änderung, während auf dem Router ungespeicherte Änderungen liegen oder gerade ein Router-Update, eine
  Passwort-Änderung oder die Selbstheilung läuft,
- Regeln, die der Router nicht versteht. Er würde sie sonst stillschweigend weglassen.

**Gewarnt wird,** wenn ein Netz das Internet, Adressen (DHCP) oder Namen (DNS) verliert, wenn Gäste oder Smart Home ins
Heimnetz oder an die Einstellungen des Routers kommen und wenn eine Standardregel von OpenWrt ausgeschaltet wird.

## Hinweise

| Hinweis | Stufe | „Beheben“ |
|---|---|---|
| Firewall ausgeschaltet | Problem | nein, nur Anleitung |
| Router aus dem Internet erreichbar (Eingang der Internet-Zone „Erlauben“) | Problem | Eingang ablehnen |
| Netz aus dem Internet offen | Problem | Weiterleitung ausschalten |
| Alle Netze dürfen überallhin (Grundeinstellung „Erlauben“) | Problem | Grundeinstellung auf „Ablehnen“ |
| Gäste kommen ins Heimnetz | Problem | sperren |
| Smart Home oder ein getrenntes Netz kommt ins Heimnetz | Achtung | sperren |
| Ein getrenntes Netz öffnet die Einstellungen des Routers (Ports 22, 80, 443) | Achtung | sperren, DHCP und DNS bleiben |
| Ein getrenntes Netz bekommt keine Adresse oder keine Namen | Achtung | genau diese zwei Dienste erlauben |
| Ein getrenntes Netz erreicht ein privates Netz vor dem Router, zum Beispiel eine FRITZ!Box | Hinweis | dieses Netz sperren |
| Zweck eines Netzes unbekannt | Hinweis | Zweck auswählen |

Wofür ein Netz da ist, schließt Home Assistant aus dem Namen der Zone („guest“, „iot“, „lan“ …) und aus WireGuard. Stimmt
das nicht, wählst du es unter „Wofür ist welches Netz?“ aus. Am Router ändert sich dadurch nichts.

## Wie ausgewertet wird

Wie in der Firewall von OpenWrt (`fw4`): zuerst Regeln und Weiterleitungen für alle Netze, dann Regeln der Zone, dann ihre
Weiterleitungen, zuletzt die Grundeinstellung. Die erste passende entscheidet. Eine Regel mit einer Bedingung (Gerät,
Port, Uhrzeit …) entscheidet nur einen Teil und erscheint deshalb als Ausnahme, nicht als „erlaubt“ oder „gesperrt“.

Router ohne Adresse in einem Netz (reine WLAN-Router) entscheiden dort nichts und zählen in „Einfach“ nicht mit.

## Was gelesen und geschrieben wird

| Zweck | Weg |
|---|---|
| Ansehen | `network.interface dump` und `uci get firewall`, Ersatz SSH; nur beim Öffnen, zehn Minuten gemerkt |
| Vorschau und Ändern | nur SSH als `root` (`uci`, `fw4 check`, `/etc/init.d/firewall reload`) |

Zum Ansehen reicht das Leserecht „uci firewall“. Für „Rückgängig“ hebt Home Assistant je Router die letzten 20 Dateien
`/etc/config/firewall` auf, nur auf dem eigenen Rechner.

**Geprüft** ist der Weg auf OpenWrt 25.12.7 in einer virtuellen Maschine, mit echtem Verkehr zwischen Netzen
(`scripts/openwrt_vm_firewall_test.py`): Auswertung gegen Wirklichkeit, Behalten, Zurücknehmen, Aussperren, Neustart
während der Probe, Rückgängig. An einem echten Router ist noch nichts geändert worden.

## Grenzen

- Neue Zonen legst du in der Oberfläche des Routers an; hier entstehen nur Regeln und Weiterleitungen.
- Eigene Regeldateien (`include`) werden genannt, aber nicht ausgewertet. Ebenso `ipset`, Markierungen und DSCP: Die Regel
  steht in der Liste, ihre Bedingung heißt „mit weiteren Bedingungen“.
- Ändern geht ab OpenWrt 22.03 (`fw4`). Ältere Router werden nur angezeigt.
- Innerhalb eines Netzes entscheidet die Firewall nicht. Ob sich Geräte im selben WLAN sehen, regelt das WLAN.
- Eine Ausnahme für ein einzelnes Gerät gilt für seine Adresse. Gib ihm dafür im Router eine feste Adresse.
- Uhrzeiten in Regeln nimmt der Router nach seiner eigenen Uhr.

## Für Entwickler

`fw_model.py` (Auswertung, Hinweise, Änderungen, Prüfung), `fw_shell.py` (Befehle auf dem Router), `fw_engine.py` (Ablauf und
Speicher), `fw_views.py` (Routen unter `/api/openwrt_router/firewall`), Panel in `frontend/topology/src/firewall/`.
Ansehen ohne Home Assistant: `/?firewallmock` ([panel-views.md](panel-views.md)).
