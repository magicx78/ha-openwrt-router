# Adressen im Netz (DHCP)

Jedes Gerät braucht eine eigene Adresse, ein Router verteilt sie (DHCP). Diese Seite zeigt für alle Router zusammen, welches
Gerät welche Adresse hat, warnt vor Fehlern und ändert auf Wunsch die Einstellungen. Nur für Administratoren.

- **„Einfach“:** Zeile „Adressen im Netz“, dazu „Immer dieselbe Adresse“ beim aufgeklappten Gerät.
- **„Experte“:** Tab „Adressen (DHCP)“ unter Enterprise, Bereich „Router“, mit Bereich, Lease-Zeit, DNS, Gateway, freien Optionen, IPv6 und
  Reservierungen je Netz und Router.

**Stand:** Feste Adressen („Immer dieselbe Adresse“) lassen sich auf jedem Router ändern, der Adressen verteilt. Ein Administrator
schaltet dafür „Änderungen erlauben“ ein; ab Werk ist das aus. Bereich, Gültigkeit, Optionen, IPv6 und „dieser Router verteilt
Adressen“ sind noch gesperrt: Die Vorschau zeigt, was sie bewirken würden, geändert wird nichts. Welche Änderungen frei sind, steht in
`dhcp_engine.DHCP_RELEASED`. Geprüft mit simulierten Routern, auf OpenWrt 25.12.7 in einer virtuellen Maschine, im Browser und mit
einer festen Adresse an einem echten Hauptrouter.

## Was du tun kannst

| Wunsch | So geht es |
|---|---|
| Ein Gerät soll immer dieselbe Adresse haben | Schalter in der Zeile des Geräts. Es behält seine jetzige Adresse |
| Eine bestimmte Adresse vergeben | „Experte“: beim Gerät auf „Adresse und Namen festlegen“; gilt, sobald es sich neu verbindet |
| Zwei Router verteilen Adressen | Knopf an der Warnung: der Router, der nicht der Hauptrouter ist, hört auf |
| Die Adressen werden knapp | Knopf „Bereich vergrößern“. Von Hand vergebene Adressen bleiben draußen |
| Verteilt noch jemand Adressen? | Knopf „Nachsehen“: Die Router fragen ins Netz und nennen den fremden Verteiler |
| Etwas war falsch | „Rückgängig machen“ nimmt die letzte Änderung zurück |

Ein Tipp genügt, wenn nichts zu bedenken ist. Sonst zeigt eine Vorschau, was sich ändert und was es bedeutet, etwa:

- Das Gerät nutzt eine **private Adresse** (zufällige MAC, üblich bei Handys). Wechselt sie, passt der Eintrag nicht mehr.
- Geräte bekommen durch den neuen Bereich andere Adressen, oder er ist zu klein.
- Danach verteilt **niemand** mehr Adressen. Das muss man ausdrücklich bestätigen.

## Mehrere Router

Netze werden an der Adresse erkannt (gleiches Subnetz) und zusammengelegt. Gibt es dasselbe Subnetz an zwei Routern, die sich
gegenseitig nicht sehen, steht bei der Warnung „vielleicht“: Es können zwei getrennte Netze sein. Reservierungen landen immer
auf dem Router, der in diesem Netz verteilt.

## Warnungen

| Warnung | Stufe |
|---|---|
| Zwei Router verteilen im selben Netz | Problem (Achtung, wenn unsicher) |
| Ein fremdes Gerät verteilt auch (erst nach „Nachsehen“) | Problem |
| Der Dienst läuft nicht oder verteilt nicht, obwohl er soll | Problem |
| Ein Router hält sich zurück, weil beim Start schon jemand verteilte | Achtung |
| Bereich zu 85 % belegt / ganz belegt | Achtung / Problem |
| Eine Adresse ist für zwei Geräte reserviert | Problem |
| Eine reservierte Adresse benutzt ein anderes Gerät, oft dasselbe mit neuer Netzwerkkarte (Eintrag veraltet) | Achtung |
| Eine am Gerät selbst eingestellte Adresse liegt im Bereich | Hinweis |

Nach einem Neustart hat ein Router vergessen, wem er Adressen gegeben hat. Bis die Gültigkeit einmal abgelaufen ist (ab Werk 12
Stunden), steht bei solchen Geräten „Noch unklar“ statt eines Hinweises.

## Warum das Heimnetz nicht ausfällt

| Schritt | Was passiert | Geht etwas schief |
|---|---|---|
| Prüfen | Router neu lesen, Vorschau muss noch stimmen | es ändert sich nichts |
| Einstellen | neuer Wert, **ohne zu speichern**, Dienst neu laden | der Router geht selbst zurück |
| Nachsehen | Dienst läuft, richtiger Bereich, ein zweiter Router bekommt noch ein Angebot | wird zurückgenommen |
| Speichern | der Router speichert und behält die alte Datei als `/etc/dhcp.before-ha` | der Router geht selbst zurück |

- **Der Rückweg läuft auf dem Router.** Startet dnsmasq mit den neuen Werten nicht, geht er sofort zurück. Kommt zwei Minuten
  keine Bestätigung, ebenfalls, auch ohne Home Assistant oder Netz. Ein Stromausfall in dieser Zeit verwirft die Änderung.
- **Immer nur eine Änderung zur selben Zeit,** und nicht, solange eine andere Aktion auf dem Router läuft.
- Die Probe über einen zweiten Router entfällt, wenn keiner in diesem Netz steht oder er vorher schon keine Antwort bekam.
- Ein Gerät mit laufender Adresse merkt nichts. Namen auflösen (DNS) kann ein paar Sekunden haken.

## Was abgelehnt wird

- Adresse außerhalb des Netzes, schon reserviert, gerade benutzt oder die eines Routers.
- Adresse reservieren, solange zwei Router verteilen: Es wäre Zufall, wer antwortet.
- Verteilen einschalten, wenn schon jemand verteilt oder der Router selbst keine feste Adresse hat.
- Bereich, in dem der Router selbst liegt, Lease-Zeit unter zwei Minuten, Optionen in unbekannter Form.
- Auf dem Router liegen DHCP-Änderungen, die noch nicht gespeichert sind.
- Kein SSH-Zugang als `root`: Dann ist die Anzeige über ubus unvollständig und nichts änderbar.
- `odhcpd` verteilt auch IPv4 (`maindhcp`), oder der Eintrag steht in `/etc/ethers`.

## IPv6

Die Expertenansicht zeigt Präfixe, vergebene Adressen, Router-Ankündigung (RA) und DHCPv6 und stellt beide Betriebsarten um.
Für ein Gerät lässt sich der hintere Teil der IPv6-Adresse festlegen (`hostid`). Feste IPv6-Adressen gibt es in „Einfach“
nicht: Geräte geben sich dort meist selbst welche. Verteilen aus schaltet auf diesem Router in diesem Netz auch IPv6 ab, die
Vorschau sagt es.

## Grenzen

- Gelesen wird nur beim Ansehen, höchstens alle fünf Minuten neu, nie in der normalen Abfrage.
- „Rückgängig machen“ auf dieser Seite gilt für die letzte Änderung. Ältere nimmst du unter
  [„Änderungen“](changes.md) zurück.
- Netze anlegen, VLANs und die Adresse des Routers selbst gehören nicht hierher.
- „Nachsehen“ findet nur Verteiler, die gerade antworten, und braucht `udhcpc` auf dem Router (bei OpenWrt dabei).

## Schnittstelle und Tests

Code: `dhcp_model.py` (Netze, Warnungen, Prüfung, reine Logik), `dhcp_shell.py` (Befehle auf dem Router, ohne HA-Import),
`dhcp_engine.py` (Ablauf, Speicher, eine Instanz je Home Assistant), `dhcp_views.py` (Routen unter
`/api/openwrt_router/dhcp`). Andere Module fragen `dhcp_engine.async_fixed_address(hass, mac)`; im Panel zeigt
`src/dhcp/FixedAddress.tsx` den Schalter an jeder Stelle. Beispieldaten: `?dhcpmock`, auch `=locked`, `=off`, `=two`, `=full`,
`=fail`.

```bash
scripts/test.sh tests/test_dhcp_model.py tests/test_dhcp_engine.py
python3 scripts/openwrt_vm_dhcp_test.py     # OpenWrt in QEMU, mehrere Minuten, auch als Workflow openwrt-vm.yaml
```

### Freigabe

1. **Feste Adressen: frei seit dem 28.12.2026** mit Ja des Nutzers. Vorher am Hauptrouter die Adresse eines unwichtigen Geräts
   festgelegt und zurückgenommen: je 7 Sekunden, danach war alles wie vorher.
2. **Bereich, Optionen und Verteiler: gesperrt.** Sie liefen noch nie an einem echten Router. Zuerst die Anzeige mit LuCI
   vergleichen, dann mit Ja des Nutzers eine kleine Änderung an einem Router, zurücknehmen und erst danach `"dhcp"` in
   `DHCP_RELEASED` aufnehmen.
