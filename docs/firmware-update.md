# Router-Updates per Klick (OpenWrt)

**Stand: frei seit 2026-12-28** (`firmware_engine.FIRMWARE_RELEASED = True`). Sechs echte Router von drei Modellen
(Cudy WR3000 v1, AVM FRITZ!Repeater 3000, AVM FRITZ!WLAN Repeater 1750E) sind damit aktualisiert, siehe
[am Ende](#vor-der-freigabe). Andere Modelle sind nicht erprobt: Dort zuerst einen Router nehmen, den man notfalls am
Gerät retten kann, und das Backup eingeschaltet lassen.

## Bedienung

- **Einfach:** Karte „Router-Updates“. **Experte:** Enterprise → „Updates“. Beides nur für Administratoren.
- Je Router gibt es „Aktualisieren“, darüber „Alle … Router aktualisieren“.
- „Vorher ein Backup machen“ ist eingeschaltet. Ohne Haken warnt das Panel, startet aber trotzdem.

1. **Prüfen.** Der Klick ändert noch nichts. Home Assistant fragt jeden gewählten Router, ob das Update geht.
2. **Bestätigen.** Das Panel zeigt Reihenfolge, Dauer, verlorene eigene Dateien, Backup ja oder nein und was
   der Router an OpenWrt schickt. Router, bei denen es nicht geht, stehen mit Grund dabei und bleiben außen vor.
   Die Bestätigung gilt 15 Minuten, einmal, für genau diese Router und Versionen und nur für die Person, die
   geprüft hat.
3. **Update.** Es läuft im Hintergrund weiter, auch wenn das Panel zu ist. Am Ende kommt eine Nachricht in
   Home Assistant. „Anhalten“ beendet den Lauf vor dem nächsten Einspielen; ein Router, der schon beschrieben
   wird, wird noch fertig.

## Welche Router

Nur ein Sprung **innerhalb derselben Reihe** (25.12.1 → 25.12.7), den die
[Versionsprüfung](openwrt-release-check.md) für genau dieses Gerät belegt hat, ab OpenWrt 25.12. Neue Reihen,
ältere Reihen, Vorabversionen (SNAPSHOT, RC) und nicht erreichbare Router bekommen keinen Knopf, sondern den
Grund.

## Reihenfolge bei „Alle“

Ein Router nach dem anderen. Zuerst die, die am weitesten vom Hauptrouter entfernt sind (hinter Mesh oder
Repeater), der Hauptrouter zuletzt. Hängt ein Access Point am Kabel hinter einem anderen, zeigen das die
Port-Tabellen der Router: Er kommt dann vor dem anderen dran, auch wenn der Hauptrouter beide am selben Port sieht. Router mit unbekanntem Platz kommen ganz am Anfang. Ist kein Hauptrouter
bekannt, geht nur einzeln. **Der erste Fehler beendet den Lauf**, die übrigen Router werden nicht begonnen.

Was bei einem einzelnen Router alles ausfällt, zeigt [„Was wäre, wenn“](router-outage.md) schon vorher.

## Was auf dem Router passiert

Das Update macht OpenWrt selbst mit [`owut`](https://openwrt.org/docs/guide-user/installation/sysupgrade.owut)
(seit 25.12 in den offiziellen Images, außer bei Geräten mit wenig Flash-Speicher, zum Beispiel Cudy WR3000 v1). Home Assistant ruft es über SSH mit bestätigtem Host-Schlüssel auf.

| Schritt | Was geschieht | Schutz |
|---|---|---|
| Prüfen | `owut check` | gleiche Version wie bei der Bestätigung, mindestens 32 MB freier Speicher, kein Paket fehlt oder würde älter |
| „owut“ installieren | nur auf Knopfdruck, wenn es fehlt: `apk add owut` aus den Paketquellen des Routers, danach wird neu geprüft | mindestens 1 MB freier Flash; abgelehnt, wenn dabei ein anderes Paket geändert oder entfernt würde |
| Backup | Backup des Konfigurationsmanagers (Grund „vor Firmware-Update“) | nur ein vollständiges Backup zählt |
| Bauen | `owut download`: der Bau-Server von OpenWrt baut ein Image mit genau den installierten Paketen | SHA-256 des Bau-Servers |
| Einspielen | `owut verify`, dann `sysupgrade` | Prüfsumme noch einmal, `sysupgrade --test` (passt das Image zum Gerät?), nie mit `--force` |
| Neustart | warten, höchstens 15 Minuten | der Router muss mit der neuen Version zurückkommen |
| Kontrolle | Pakete vergleichen, Abfrage durch Home Assistant | kein Paket fehlt; beim Router mit Internetzugang muss das Internet zurück sein |

Bis einschließlich „Bauen“ ändert ein Fehler nichts am Router; das geladene Image wird gelöscht.

- **Erhalten bleiben** alle Einstellungen, die OpenWrt bei einem Update behält, und die Dateien dieser
  Integration (Rechte-Datei, Plugin der Internet-Pause). Dafür steht für das eine Update eine Liste in
  `/lib/upgrade/keep.d/`.
- **Verloren gehen** eigene Dateien außerhalb der gesicherten Ordner und Änderungen an Dateien, die zu einem
  OpenWrt-Paket gehören. Die Prüfung nennt beides (höchstens 50). Steht ein eigener Dienst in `/etc/sysupgrade.conf`,
  bleibt er da, startet nach dem Update aber nicht mehr von selbst; die Prüfung nennt dann seinen Link in `/etc/rc.d`.
  Den Link dort mit eintragen oder den Dienst danach neu einschalten. Unveränderte Dateien nachinstallierter Pakete
  nennt sie nicht, die bringt das Update wieder mit.
- **An OpenWrt geht:** Gerätemodell, Version und Paketliste, vom Router selbst, also mit der Internetadresse
  des Anschlusses. Home Assistant schickt nichts.
- Startet Home Assistant während eines Laufs neu, geht der Lauf nicht von selbst weiter. Der Router in Arbeit
  steht dann als „bitte nachsehen“ da.
- Läuft auf dem Router gerade eine Selbstheilung, beginnt das Update nicht, und umgekehrt.

## Grenzen

- Ein Backup sichert die Einstellungen, nicht die Firmware. Einen Router, der nicht mehr startet, muss man am
  Gerät retten (Failsafe, TFTP). Es gibt keinen Weg zurück zur alten Version per Klick.
- Der Bau-Server von OpenWrt ist ein freiwilliger Dienst und kann eine Warteschlange haben oder ausfallen.
- Auf Routern ohne `apk` (bis OpenWrt 24.10) kann die Liste der verlorenen Dateien auch solche nachinstallierter
  Pakete nennen, und Änderungen an Paketdateien fehlen dort.
- Pakete aus fremden Quellen kennt er nicht; `owut` lehnt das Update dann ab.
- Das Image liegt vor dem Einspielen im Arbeitsspeicher. Unter 32 MB frei lehnt die Prüfung ab. Geräte mit 64 MB
  Arbeitsspeicher erreichen das nie; ist `/tmp` insgesamt kleiner als 32 MB, sagt die Karte das sofort (`no_memory`) und fragt den
  Router gar nicht erst. Ausnahme: `FIRMWARE_SMALL_MEMORY` nennt ein Gerät, dessen Besitzer den Versuch mit 16 MB frei trotz des
  Risikos möchte (2026-12-28). Das Image ist dort etwa 7 MB groß. Dort einmal gelungen.
- Auf Radarkanälen sendet 5 GHz nach dem Neustart erst nach der vorgeschriebenen Wartezeit, je nach Kanal bis zu
  10 Minuten. „Fertig“ kommt schon vorher. Danach kann der Kanal ein anderer sein als vor dem Neustart.
- Router ohne eigenen Weg ins Internet können das Update nicht laden.

## Geprüft

- `tests/test_firmware_update.py`: Reihenfolge, Zustimmung, jeder Fehler in jedem Schritt, Halt, Neustart von
  Home Assistant, Riegel, Rechte. Simulierte Router.
- `scripts/openwrt_vm_firmware_test.py`: echtes OpenWrt 25.12.6 in einer virtuellen Maschine wird mit genau
  diesen Befehlen auf 25.12.7 gebracht, mit einem Zusatzpaket, geänderten Einstellungen und absichtlich
  beschädigten Images. „owut“ wird dort vorher entfernt und wieder installiert (Workflow `openwrt-vm.yaml`).

## Vor der Freigabe

1. Ausdrückliches Ja des Nutzers für einen ersten echten Router, möglichst einen, an dem nichts hängt und den
   man am Gerät retten kann. Erteilt am 2026-12-27: `FIRMWARE_TRIAL` in
   `firmware_engine.py` öffnet den Riegel nur für die dort genannten Router und nur mit Backup. Dort steht der SHA-256
   ihrer zufälligen Eintrags-ID, kein Name. Alle anderen Router zeigt die Karte als „noch nicht freigegeben“, der Server lehnt sie
   ab, bevor er sie anspricht.
2. Dort prüfen: freier Speicher, Dauer, Rückkehr, Pakete, WLAN. Die virtuelle Maschine ist ein PC-System; der
   Flash-Vorgang der Router-Modelle ist damit **nicht** geprüft.
   **Erledigt am 2026-12-27** mit einem Cudy WR3000 v1 (Access Point am Kabel), 25.12.1 auf 25.12.7:

   | Punkt | Ergebnis |
   |---|---|
   | „owut“ | fehlte ab Werk, der Knopf hat es installiert |
   | Freier Arbeitsspeicher vorher | 117 MB |
   | Backup, Image bauen und laden | 1 min 6 s |
   | Einspielen, Neustart, Kontrolle | 1 min 32 s |
   | Pakete, WLAN-Schalter, Dienste | wie vorher |
   | „lldpd“ (nachinstalliertes Paket) | läuft |
   | WLAN-Geräte | vorher 16, nach 3 Minuten 2, nach 13 Minuten 7; der Rest war noch nicht zurück |

3. Danach ein anderes Modell am Kabel. **Erledigt am 2026-12-28 (Ortszeit)** mit einem AVM FRITZ!Repeater 3000,
   25.12.6 auf 25.12.7: „owut“ war da, Backup, Bauen und Laden 1 min 34 s, Einspielen, Neustart und Kontrolle
   2 min 9 s. Pakete, WLAN-Netze und Dienste in Ordnung; die 5-GHz-Module sendeten erst nach der Radar-Wartezeit
   (geprüft 12 Minuten nach dem Start). Andere Modelle sind nicht geprüft.
4. Dann einen Router, an dem ein anderer per Mesh hängt (der muss danach von selbst zurückkommen), danach einen, an dem
   weitere per Kabel hängen, und den Hauptrouter. Das Ja des Nutzers für alle drei kam am 2026-12-28, sie stehen in
   `FIRMWARE_TRIAL`. Immer nur einer; der nächste erst, wenn alle Geräte und Dienste zurück sind. **Erledigt am
   2026-12-28**, auf Wunsch des Nutzers der Hauptrouter zuerst, alle drei Cudy WR3000 v1, 25.12.1 auf 25.12.7:

   | Router | Vom Start bis zum Neustart | Danach geprüft |
   |---|---|---|
   | Hauptrouter | rund 2 min | Internet, WLAN, Dienste, WireGuard, DynDNS und Portfreigaben wie vorher |
   | mit Mesh-Nachbar | rund 2 min | WLAN und Dienste in Ordnung; der Nachbar kam ohne Neustart von selbst zurück |
   | mit drei weiteren am Kabel | rund 1 min 15 s | Dienste in Ordnung, alle drei weiter online |

   „owut“ fehlte auf allen dreien und kam per Knopf dazu.
5. Ein Gerät mit wenig Speicher, das nur per Mesh erreichbar ist. **Erledigt am 2026-12-28** mit einem AVM FRITZ!WLAN
   Repeater 1750E (64 MB, rund 20 MB frei), 25.12.2 auf 25.12.7: weniger als 5 Minuten bis zur Rückkehr. Mesh, WLAN,
   Geräte und ein eigener Dienst liefen danach wie vorher. Kommt so ein Gerät nicht zurück, hilft nur ein Kabel vor Ort.
6. Auf zwei Access Points war eine halbe Stunde nach dem Update kein Gerät im 5-GHz-WLAN. **Geklärt am 2026-12-28**, nur
   beobachtet: Im Lauf des Tages verbanden sich an beiden wieder Geräte mit 5 GHz, an einem über eine Stunde am Stück. Am
   anderen waren es wie vor dem Update nur wenige Minuten. An den zwei anderen Routern desselben Modells mit derselben
   Version hielten 5-GHz-Verbindungen viele Stunden.
7. `FIRMWARE_RELEASED = True`. **Erledigt am 2026-12-28.**

Code: `firmware_model.py` (Regeln), `firmware_shell.py` (Befehle), `firmware_engine.py` (Ablauf, Riegel),
`firmware_views.py` (Routen), `frontend/topology/src/firmware/` (Bedienung).
