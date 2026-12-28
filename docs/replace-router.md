# Router ersetzen

Ein Router geht kaputt, du steckst einen neuen an, und er übernimmt die Aufgaben des alten. Es darf ein ganz
anderes Modell sein. Karte „Router ersetzen“ in „Einfach“, Tab „Router ersetzen“ unter Enterprise, Bereich „Router“, in
„Experte“, nur für Administratoren.

**Stand:** Die Vorschau geht, sie liest nur. Startdatei, Umstellen und Zurücknehmen sind gesperrt
(`replace_engine.REPLACE_RELEASED = False`), bis ein echter Router einmal ersetzt wurde. Geprüft ist alles mit
simulierten Routern und der ganze Weg mit echtem Home Assistant und OpenWrt in einer virtuellen Maschine
([Ergebnis](#in-der-virtuellen-maschine-geprüft)).

## Vorher: eine Sicherung

Ohne Sicherung geht es nicht, denn der kaputte Router antwortet nicht mehr. Die Karte zeigt je Router, ob er
vorbereitet ist. Nötig ist eine vollständige Sicherung (mit Archiv) aus dem
[Configuration Manager](configuration-manager.md). Ist sie verschlüsselt, musst du sie zuerst entsperren.

Seite und Sicherung sind auch da, wenn es nur diesen einen Router gibt, er kaputt ist und Home Assistant inzwischen
neu gestartet wurde.

## So geht es

1. In der Zeile des kaputten Routers auf „Ersetzen“ tippen.
2. Sagen, wo der neue Router ist:
   - **Er ist neu:** Du lädst eine kleine Startdatei herunter und spielst sie auf der Webseite des neuen Routers
     ein (`http://192.168.1.1`, „System“, „Backup / Flash Firmware“, „Upload archive...“). Danach steht er an
     der Adresse des alten. Alten Router ausstecken, neuen an seine Stelle.
   - **Er steht schon in Home Assistant:** Du wählst ihn aus. Seine jetzigen Einstellungen werden ersetzt.
3. Die Vorschau lesen: Was machst du selbst, was wird anders, was wird übernommen.
4. „Jetzt umstellen“. Der neue Router startet neu, das dauert etwa drei Minuten.
5. In Ruhe prüfen, dann „Alles gut“ oder „Zurücknehmen“.

Auf dem neuen Router muss OpenWrt ab 21.02 laufen. OpenWrt selbst installiert diese Funktion nicht.

## Was übernommen wird

Das Archiv des alten Routers wird **nicht zurückgespielt**. Auf einem anderen Modell heißen Buchsen und
Funkmodule anders, und der Router wäre danach nicht mehr erreichbar. Stattdessen liest Home Assistant aus der
Sicherung, was der alte Router *getan* hat, und schreibt es für den neuen passend auf.

| Übernommen | Wie |
|---|---|
| Name, Zeitzone | wie vorher |
| Netze, Adressen, Routen, Zugang zum Anbieter | auf die Buchsen des neuen Routers verteilt; das VLAN des Anbieters zieht mit |
| WLANs mit Namen und Passwörtern | nach Funkband zugeordnet, nicht nach Nummer; Breite und Leistung wählt der neue Router |
| Adressen verteilen, feste Adressen, eigene DNS-Namen | wie vorher |
| Firewall, Portfreigaben | wie vorher |
| WireGuard | mit Schlüsseln und Gegenstellen; läuft erst, wenn das Programm installiert ist |
| DynDNS, SQM, UPnP, usteer, mwan3 | nur, wenn das Programm auf dem neuen Router schon installiert ist |

**Buchsen:** Gleiche Namen bleiben gleich, die Internet-Buchse wird zur Internet-Buchse, alles andere bekommt die
nächste freie. Trägt eine Buchse ein eigenes Netz (VLAN), zeigt die Vorschau eine Tabelle, und du kannst anders
wählen. In „Experte“ steht die Tabelle immer da.

**MAC-Adressen** des alten Routers wandern nicht mit. Prüft dein Anbieter die Adresse, starte das Modem neu.

## Was nicht automatisch geht

Die Vorschau nennt nur, was dich betrifft:

- OpenWrt auf den neuen Router bringen und die Startdatei einspielen.
- Fehlende Programme installieren. Tu das **vor** dem Umstellen, dann werden ihre Einstellungen übernommen.
- Ein eingebautes DSL-Modem und Funkbänder oder Buchsen, die der neue Router nicht hat.
- Die Aufteilung der Buchsen alter Router mit „Switch“-Seite in LuCI. LAN und Internet gehen, weitere Netze
  gibt es danach nur per WLAN.
- Anmeldung, SSH-Schlüssel, Cron, eigene Skripte und Einstellungen anderer Programme.
- Alles, was du nach der letzten Sicherung geändert hast.
- Router, die ihre Adresse vom Hauptrouter bekommen: Für sie gibt es keine Startdatei. Füge den neuen zuerst in
  Home Assistant hinzu. War die Adresse im Hauptrouter fest eingetragen, trage dort den neuen Router ein.

## Warum sich niemand aussperrt

| Schritt | Was passiert | Geht etwas schief |
|---|---|---|
| Prüfen | alter Router ist wirklich weg, neuer antwortet | es ändert sich nichts |
| Vorbereiten | neue Dateien und eine Kopie der jetzigen liegen auf dem neuen Router, `uci` kann sie lesen | es ändert sich nichts |
| Umstellen | Dateien einsetzen, neu starten | der Router geht von selbst zurück |
| Nachsehen | Anmeldung und Webseite gehen, WLANs senden | der Router geht von selbst zurück |
| Behalten | Home Assistant bestätigt | siehe unten |

- **Der Rückweg läuft auf dem Router.** Kommt sieben Minuten nach dem Start keine Bestätigung, holt er seine früheren
  Einstellungen zurück und startet noch einmal, auch ohne Home Assistant und ohne Netz. Fällt dazwischen der Strom
  aus, beginnt die Zeit von vorn.
- **Hat sich der neue Router seit der Vorschau verändert,** lehnt er ab.
- **Der alte Router muss aus sein.** Antwortet er noch, geht es nicht los, sonst gäbe es eine Adresse zweimal.
- **Sendet ein WLAN nicht,** ist das ein Hinweis, kein Abbruch: Mit Radar-Prüfung kann ein Kanal zehn Minuten stumm sein.
- **Zurücknehmen** geht bis „Alles gut“. Erst dann löscht der Router die Kopie.
- **Immer nur eines:** Solange ein Router ersetzt wird, lassen sich keine Router-Updates und keine Änderung des
  WLAN-Passworts starten, und umgekehrt. Automatische Kanalwahl und WLAN-Nachtruhe warten.

## In Home Assistant

Der Eintrag des **alten** Routers bleibt und meint danach den neuen. Name, Verlauf, Automationen und Karten laufen
weiter. Hatte der neue Router einen eigenen Eintrag, wird der erst ausgeschaltet und mit „Alles gut“ entfernt.

War für den alten Router ein SSH-Schlüssel bestätigt, musst du den neuen selbst bestätigen. Das geschieht mit
Absicht nicht still.

## Umgang mit Passwörtern

- Die Startdatei enthält kein Passwort, nur Adresse und Hauptrouter.
- Hat der neue Router kein Passwort, bekommt er zuerst das, das Home Assistant für den Router kennt. Es bleibt auch,
  wenn der Rest zurückgenommen wird.
- WLAN- und Anbieter-Passwörter gehen per SSH über die Standardeingabe zum Router. Sie stehen in keinem Befehl, keiner
  Antwort des Panels, keinem Log und keiner Benachrichtigung und werden nicht zusätzlich gespeichert.
- Bis „Alles gut“ liegt die Kopie der früheren Einstellungen in `/etc/ha-router-replace`, lesbar nur für `root`.
- **Setze den alten Router zurück, bevor du ihn weggibst.** Auf ihm stehen deine Passwörter.

## Schnittstelle und Tests

Code: `replace_model.py` (was übernommen wird, reine Logik), `replace_shell.py` (Befehle auf dem Router),
`replace_engine.py` (Vorschau, Ablauf, Rückweg), `replace_views.py` (Routen), Frontend `src/replace/`.

| Route unter `/api/openwrt_router/replace` | Zweck |
|---|---|
| `GET` | Router mit Stand der Sicherung, laufender oder letzter Ersatz |
| `POST /preview` | `{old, target, ports?}`: Vorschau, liest nur |
| `POST /start_file` | `{old}`: Startdatei, Base64 |
| `POST /start` | `{preview_id}`: genau diese Vorschau ausführen (15 Minuten gültig) |
| `POST /undo`, `POST /close` | zurücknehmen; abschließen |

Alle Routen nur für Administratoren. Tests: `tests/test_replace_model.py`, `tests/test_replace_router.py`,
`scripts/openwrt_vm_replace_test.py` (echtes OpenWrt in QEMU: Startdatei, Umstellen, Internet über den neuen
Router, WLANs, Stromausfall, Rückweg, Zurücknehmen), `src/replace/replace.test.mjs`. Im Browser ansehen:
`npm run dev`, dann `?replacemock` (oder `=locked`, `=fail`, `=unclear`, `=ap`, `=none`).

## In der virtuellen Maschine geprüft

Am 28.12.2026 lief der ganze Weg mit Home Assistant 2026.2 und OpenWrt 25.12.7 in QEMU, mit geöffnetem Riegel nur in
der Kopie für den Test. Der „neue“ Router hatte seine Funkmodule vertauscht (5 GHz vor 2,4 GHz).

| Geprüft | Ergebnis |
|---|---|
| Alten Router einrichten, sichern, ausfallen lassen, Home Assistant neu starten | Karte und Sicherung sind da |
| Startdatei einspielen, umstellen | fertig nach 55 Sekunden: Name, Netze, WLANs auf dem richtigen Band, Internet; alle 55 Entitäten behalten |
| Zurücknehmen | der neue Router ist wieder wie vorher |
| Noch einmal umstellen, „Alles gut“ | die Kopie auf dem Router ist gelöscht |
| Neuer Router als eigener Eintrag | übernimmt die Adresse; sein Eintrag wird ausgeschaltet und mit „Alles gut“ entfernt |
| Home Assistant fällt mitten im Umstellen aus | der Router geht nach knapp 8 Minuten von selbst zurück, danach geht eine neue Vorschau |

Nicht prüfbar ohne Gerät: ein anderes Modell mit anderen Buchsen, echter Funk mit Radar-Prüfung, ein Anbieter mit PPPoE oder
VLAN und das Hochladen der Startdatei von Hand in LuCI.
