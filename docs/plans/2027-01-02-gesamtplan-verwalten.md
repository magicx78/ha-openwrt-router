# Gesamtplan: Netz verwalten, nicht nur ansehen

**Stand:** 2027-01-02 · **Phase:** Plan, nichts davon ist gebaut. Der Nutzer hat am 2027-01-02 gewünscht, alle zehn Punkte unten erst zu
planen und danach umzusetzen. Jeder Schritt an echten Routern oder am Switch braucht weiter ein eigenes Ja.

Dieser Plan ergänzt [Router und WLAN einrichten](2027-01-02-router-und-wlan-einrichten.md) mit den Stufen 0 bis 7. Die neuen Stufen heißen 8 bis 17.
Zählung und Reihenfolge sind nicht dasselbe, die Reihenfolge steht unten.

## Kurz gesagt

- **Zuerst** wie gewählt: gemeinsame Sperre und Bindung. Danach das **Zurückspielen von Sicherungen**, weil es jede spätere Änderung sicherer macht.
- **Am meisten Aufwand und Risiko** haben Netze (VLANs) und das Schalten des Switches. Beides gehört zusammen und kommt erst, wenn WLANs und
  Zurückspielen sich bewährt haben.
- **Eine Funktion wartet auf Hardware:** Ersatz-Internet lässt sich ohne zweiten Anschluss nicht abnehmen.

## Die zehn neuen Stufen

| Stufe | Funktion | Heute | Größe | Risiko |
|---|---|---|---|---|
| 8 | Sicherung per Klick zurückspielen | Prüfung und Anleitung, kein Ausführen | mittel | mittel |
| 9 | Routen ansehen | keine Ansicht | klein | keins, nur lesend |
| 10 | Zugriffe von außen filtern (Länder, Sperrlisten) | nicht im Panel | mittel | mittel |
| 11 | Switch-Ports schalten | Switch nur lesbar | mittel | hoch |
| 12 | Netze (VLANs) anlegen, samt Switch | nur Anzeige | groß | hoch |
| 13 | Vorrang für Videoanrufe und Spiele | nicht da | mittel | gering |
| 14 | Ersatz-Internet | nicht da | mittel | mittel |
| 15 | Eigenes WLAN-Passwort je Gerät | wird erkannt und abgelehnt | mittel | mittel |
| 16 | Rollen, zum Beispiel „nur ansehen“ | Administrator oder nicht | mittel | gering am Router, hoch beim Datenschutz |
| 17 | Mehrere Standorte | alle Router in einer Liste | klein bis mittel | gering |

### 8. Sicherung zurückspielen

- **Nur auf denselben Router,** aus dem die Sicherung stammt. Für ein anderes Gerät gibt es „Router ersetzen“.
- **Kein `sysupgrade -r`:** Das hat keinen Rückweg. Stattdessen werden die Einstellungsdateien eingesetzt und der Router neu gestartet, mit demselben
  Rückweg wie bei „Router ersetzen“: Bestätigt Home Assistant nicht, holt der Router nach sieben Minuten den vorigen Stand zurück.
- Vorher sichert Home Assistant automatisch den jetzigen Stand. Die Vorschau zeigt den Unterschied und fragt: alles oder nur einen Bereich, etwa nur WLAN?
- **Nicht dabei:** Anmeldung, SSH-Schlüssel, Programme, eigene Skripte. Passt die OpenWrt-Hauptversion nicht, wird abgelehnt.
- Passwörter aus der Sicherung gehen nur über die SSH-Standardeingabe. Eine verschlüsselte Sicherung muss vorher entsperrt werden.
- **Frühere Vorgabe:** „Automatisches Zurückspielen wird nicht gebaut.“ Das bleibt so. Zurückgespielt wird nur, wenn ein Administrator es anklickt und bestätigt.

### 9. Routen ansehen

- Tabelle je Router: Ziel, Weg, Schnittstelle, Herkunft (fest eingetragen, vom Anbieter, VPN). Dazu der Satz: „Der Weg zum zweiten Standort geht über …“.
- Feld zum Nachfragen: „Wie kommt ein Gerät zu dieser Adresse?“. Hinweise bei überlappenden Netzen und Routen ins Leere.
- Nur lesend, nur bei offenem Panel. Ändern ist nicht geplant.

### 10. Zugriffe von außen filtern

- **Erst sehen:** Gibt es auf dem Router schon eine Länder- oder Sperrliste (`ipset` der Firewall oder das Programm `banip`)? Wie alt ist sie, und an welcher
  Portfreigabe hängt sie?
- **Dann schalten,** je Portfreigabe: „Nur aus diesen Ländern“. Umgesetzt mit einem `ipset` der eingebauten Firewall, dazu eine Ausnahmenliste. `banip` wird
  nur angezeigt und ein- oder ausgeschaltet, wenn es schon da ist. Auf Routern mit wenig Speicher passt es nicht.
- **Grenzen, die im Panel stehen müssen:** Länderlisten sind nie vollständig, auch echte Anschlüsse aus dem eigenen Land können fehlen. Wer im Ausland ist, kommt nur per VPN hinein. Port 80 bleibt
  offen, wenn darüber Zertifikate geholt werden.
- **Offen:** Woher kommt die Liste, und wer lädt sie? Vorschlag: Home Assistant lädt sie einmal je Woche, prüft Größe und Plausibilität und verteilt sie. Das wäre der dritte
  Zugriff nach außen und braucht ein eigenes Modul wie `release_api.py`.
- Auch eine falsche Liste darf nie das Heimnetz treffen: Der Filter hängt nur an Portfreigaben, nie am Weg von innen nach außen.

### 11. Switch-Ports schalten

- Port an und aus, je mit Namen dessen, was daran hängt.
- **Bricht mit einer festen Regel:** `snmp_api.py` kann heute absichtlich nur lesen. Schreiben kommt in ein eigenes kleines Modul mit einer festen Liste erlaubter Werte.
- **Nie schaltbar** sind der Anschluss zum Hauptrouter, der von Home Assistant und jeder, hinter dem ein Router hängt. Ist unklar, was an einem Port hängt, gilt er als
  gesperrt.
- **Der Switch hat keinen Wächter** wie ein OpenWrt-Router. Der Rückweg: Home Assistant schaltet nach 60 Sekunden ohne Bestätigung zurück.
  Fällt es dabei aus, bleibt die Änderung, bis jemand eingreift. Ob ein Neustart des Switches sie verwirft, ist zu prüfen.
- SNMP v2c überträgt das Kennwort unverschlüsselt. Ein Kennwort zum Schreiben ist darum heikler als eines zum Lesen. Ab Werk aus, mit deutlichem Hinweis.

### 12. Netze (VLANs) anlegen

- Ein Assistent: Zweck (Gäste, Smart Home, Firma), Adressbereich, welche Router. Er legt das Netz am Hauptrouter mit Adressvergabe und
  Firewall an und reicht es bis zu den Access Points durch. Ersetzt den VLAN-Teil von Stufe 6.
- **Reihenfolge beim Anlegen:** erst die Kabelwege, dann Hauptrouter, dann Access Points, zuletzt das WLAN. Vorhandene Netze werden nie angefasst.
- **Kabelwege:** Home Assistant zeigt jeden Anschluss zwischen Routern und Switch, der das neue Netz tragen muss. Am Switch gibt es in Stufe 12a eine Anleitung, in
  12b übernimmt es Home Assistant. TP-Link beschreibt das [Anlegen per SNMP](https://www.tp-link.com/us/support/faq/3282/); ob dieser Switch es kann, ist nicht geprüft.
- Neue Netze werden nur zusätzlich und getaggt übertragen. Das Heimnetz bleibt auf jedem Anschluss, wie es ist, damit niemand sich aussperrt.
- **Nur für Router mit DSA.** Ältere Modelle mit „Switch“-Seite in LuCI zeigen eine Anleitung.
- **Braucht vorher:** freigegebenes DHCP (Bereich anlegen), Firewall, WLAN einrichten (Stufe 3), Zurückspielen (Stufe 8).

### 13. Vorrang für Videoanrufe und Spiele

- Ein Schalter „Leitung fair teilen“ am Hauptrouter mit dem Programm `sqm-scripts`. Fehlt es, zeigt das Panel den Installationsbefehl.
- Home Assistant schlägt Werte vor: 90 % der Geschwindigkeit, die der Nutzer misst oder einträgt.
- **Preis:** Beschleunigung in Hardware und Vorrang vertragen sich meist nicht ([Bericht im Forum](https://forum.openwrt.org/t/sqm-doesnt-work-with-nat-offloading-anymore-v23-05-4/206005)).
  Bei schnellen Anschlüssen kann der Router zum Engpass werden. Darum misst das Panel vorher und nachher Tempo und Antwortzeit und rät ab, wenn es schlechter wird.

### 14. Ersatz-Internet

- Zweiter Anschluss (LTE-Stick, Handy, zweiter Router) übernimmt, wenn der erste ausfällt, und gibt zurück, wenn er wieder geht. Meldung aufs Handy, Ampel gelb statt rot.
- **Nicht mit `mwan3`:** Es braucht auch im Zweig 25.12 noch `iptables` ([Paketdatei](https://github.com/openwrt/packages/blob/openwrt-25.12/net/mwan3/Makefile)), die Firewall von
  OpenWrt nutzt `nftables`. Vorschlag: zwei Internet-Zugänge mit verschiedenem Rang und ein kleiner Prüfdienst auf dem Router, damit es ohne Home Assistant geht.
- Ist `mwan3` schon installiert, zeigt das Panel nur seinen Zustand.
- **Wartet auf Hardware.** Bauen und in der virtuellen Maschine prüfen geht, abnehmen nicht.

### 15. Eigenes WLAN-Passwort je Gerät

- Ein WLAN, mehrere Passwörter: je Person oder Gerät eines. Geht ein Handy verloren, sperrt man nur dieses. Später auch ein eigenes Netz je Passwort (braucht Stufe 12).
- **Nur mit WPA2 verlässlich.** Bei WPA3 verlangt OpenWrt zusätzlich die MAC-Adresse des Geräts ([Änderung in OpenWrt](https://lists.infradead.org/pipermail/lede-commits/2024-December/023601.html)),
  und Handys wechseln die. Darum zuerst für Smart-Home- und Gäste-WLAN.
- Die Karte „WLAN-Passwort“ lehnt solche Netze heute ab und muss sie danach kennen. Zu prüfen: Verträgt es sich mit schnellem Roaming (802.11r)?

### 16. Rollen

- Drei Stufen: **Ansehen** (ohne MAC-Adressen, Standorte und Protokolle), **Bedienen** (freigegebene Schalter), **Verwalten** (wie heute der Administrator).
- Home Assistant selbst kennt nur Administrator oder nicht. Die Integration führt deshalb eine eigene Zuordnung von Benutzern, und jede Route prüft sie an einer Stelle.
- **Heikel:** Sehr viele Stellen fragen heute einzeln „ist Administrator?“. Zuerst alle auf eine gemeinsame Prüfung umstellen, ohne etwas zu ändern, mit einem Test, der jede Route
  aufzählt. Erst danach gibt es Rollen. Wer nicht zugeordnet ist, behält genau die Rechte von heute.
- Ehrlich sagen: Wer in Home Assistant Entitäten schalten darf, kann das weiter, auch ohne Rolle hier.

### 17. Mehrere Standorte

- Jeder Router bekommt einen Standort. Topologie, Ampel, Wochenbericht und Listen lassen sich danach filtern und trennen, und jeder Standort hat seinen eigenen Hauptrouter.
- Gedacht für Router, die **dieses** Home Assistant über VPN erreicht. Mehrere Home-Assistant-Anlagen in einer Oberfläche sind nicht geplant.
- Fällt das VPN aus, heißt der Standort „nicht erreichbar“ und nicht „ausgefallen“.
- **Achtung:** Abläufe mit „alle Router“ (Update, WLAN-Passwort, Nachtruhe) gelten danach je Standort. Sonst geht eine Änderung am falschen Haus.

## Reihenfolge

| Welle | Stufen | Warum hier |
|---|---|---|
| 1 | 0 Sperre, 1 Bindung | vom Nutzer gewählt |
| 2 | 8 Zurückspielen, 9 Routen, 2 WLAN-Plan | Rückweg für alles Weitere; 9 und 2 lesen nur |
| 3 | 3 und 4 WLANs einrichten, 10 Filter von außen | 10 ist von den WLANs unabhängig |
| 4 | 11 Switch-Ports, 12 Netze | bauen auf 3, 8 und freigegebenem DHCP auf |
| 5 | 7 WireGuard, 5 neuer Router | 5 kann Netze dann gleich mitnehmen |
| 6 | 13 Vorrang, 15 Passwort je Gerät | unabhängig voneinander |
| 7 | 16 Rollen, 17 Standorte | betreffen jede Karte, darum wenn die Karten stehen |
| offen | 14 Ersatz-Internet, 6 Access Point per Funk | 14 wartet auf einen zweiten Anschluss |

**Gleichzeitig in eigenen Threads geht:** 9 mit 2 (nur lesend, sofort nach 1.87.2), 8 (sobald die Sperre auf `main` ist), 10 neben 3, 13 neben 15. Höchstens drei zugleich,
weil alle dieselben Dateien berühren: `api.py`, das gebaute Panel, CHANGELOG und TODO. Gebaut und zusammengeführt wird das Panel nacheinander.

**Engpass ist die Abnahme, nicht das Bauen.** Schon heute warten mehrere fertige Funktionen auf einen ersten echten Lauf. Vorschlag: nach jeder Welle erst abnehmen und
freigeben, dann weiterbauen.

## Gilt für jede Stufe

- Eigener Pull-Request, eigener Riegel (ab Werk zu), nur Administratoren, ab Werk aus.
- Nutzt die gemeinsame Sperre, schreibt in „Änderungen“ mit „Rückgängig“, speichert den Rückweg vor dem ersten Router-Aufruf.
- Geprüft in drei Schritten: simulierte Router, OpenWrt in der virtuellen Maschine, dann mit Ja ein unwichtiger Teil der echten Anlage.
- Karte nach den gemeinsamen Bausteinen, Texte deutsch und englisch, Browser-Ablauf, Beschreibung in `docs/`.

## Was der Nutzer später entscheidet

Nichts davon hält den Anfang auf. Gefragt wird, wenn die Stufe dran ist.

1. Stufe 10: welche Länder, und ob Home Assistant die Liste aus dem Internet laden darf.
2. Stufe 11: ob der Switch ein Kennwort zum Schreiben bekommt.
3. Stufe 14: ob ein zweiter Anschluss kommt.
4. Stufe 16: wer welche Rolle bekommt.
