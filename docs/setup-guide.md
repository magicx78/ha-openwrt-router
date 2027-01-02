# Startassistent für neue Router

Der Startassistent ist der empfohlene Weg im Dialog **Einstellungen → Geräte & Dienste → Integration
hinzufügen → OpenWrt Router**. Er fragt nur, was Home Assistant nicht selbst herausfinden kann:
die Adresse und das Passwort.

## Die Schritte

1. **Adresse.** IP-Adresse oder Name, auch direkt aus dem Browser kopiert
   (`http://192.168.1.1/cgi-bin/luci/`). Home Assistant probiert HTTPS (443) und HTTP (80) ohne
   Passwort. Eine Adresse mit eigenem Port (`192.168.1.1:8080`) öffnet das volle Formular mit den
   schon bekannten Angaben.
2. **Anmelden.** Vor dem Passwort stehen Ziel, Port und Schutz der Verbindung: HTTP (nicht verschlüsselt) oder HTTPS ohne
   Zertifikatsprüfung. Mit „Verbindung selbst festlegen“ öffnet sich das volle Formular, voreingestellt auf HTTPS mit
   Zertifikatsprüfung ([was die Verbindungsarten bedeuten](discovery.md#was-vor-dem-passwort-zu-sehen-ist)).
   Dann folgen Benutzername (meist `root`) und Passwort der Router-Oberfläche. Mit denselben Zugangsdaten meldet
   sich Home Assistant auch per SSH an (siehe „Anmeldung per SSH“).
   Hat der Router noch kein Passwort, bleibt das Feld leer (siehe „Router ohne Passwort“).
3. **Rechte.** Eine Liste zeigt, was funktioniert. Danach entscheidest du:
   - **Rechte einrichten:** schreibt die Datei `/usr/share/rpcd/acl.d/ha-openwrt-router.json` auf den
     Router und startet dort `rpcd` neu (über ubus, sonst über SSH mit denselben Zugangsdaten).
   - **Hinzufügen, ohne am Router etwas zu ändern:** Die Datei wird nie geschrieben, auch später
     beim Start nicht.
   - **Befehle anzeigen:** dieselbe Änderung zum Selbstausführen. Nicht angeboten, wenn schon
     alles funktioniert.

4. **Einstellungen übernehmen (freiwillig).** Kommt nur, wenn ein schon eingerichteter Router Einstellungen hat, die sich
   übernehmen lassen (siehe unten). Vorgabe: nichts übernehmen.

Der Weg **„alle Angaben selbst eintragen“** und die Karte **„Entdeckt“** enden in denselben
letzten Schritten. Auch die Karte nennt vor dem Passwort Ziel, Port und Schutz der Verbindung.

## Router ohne Passwort

Ein frisch installiertes OpenWrt hat kein Passwort: Die Anmeldung klappt dann mit jeder Eingabe, und
jeder im Netz kann den Router umstellen. Der Assistent merkt das nach der Anmeldung (ein einziger
Anmeldeversuch mit einem zufälligen Passwort; nimmt der Router ihn an, gibt es keins) und zeigt
**„Dieser Router hat noch kein Passwort“** mit drei Wegen:

- **Jetzt ein Passwort vergeben (empfohlen):** Du tippst es zweimal ein. Home Assistant trägt es am
  Router ein (derselbe Aufruf wie auf der Weboberfläche unter „System“, „Administration“), prüft, dass
  der Router ein falsches Passwort jetzt ablehnt, und speichert es für diesen Router. Regeln:
  mindestens 10 Zeichen, keine Zahlen- oder Tastenreihe, nicht immer dasselbe Zeichen. Das Passwort
  gilt danach auch für die Weboberfläche und SSH des Routers.
- **Ich habe es im Browser selbst vergeben:** Du gibst das neue Passwort ein, Home Assistant prüft,
  ob der Router jetzt geschützt ist.
- **Ohne Passwort weiter (nicht empfohlen):** für Testaufbauten. Der Router bleibt offen.

Die Prüfung gibt es auf allen drei Wegen des Dialogs (Startassistent, „alle Angaben selbst eintragen“,
„Entdeckt“), aber nur beim Einrichten. Schon eingerichtete Router werden nicht geprüft.

## Anmeldung per SSH

Die Weboberfläche des Routers liefert nicht alles. Darum meldet sich Home Assistant mit denselben Zugangsdaten auch per SSH an:

- **bei jeder Prüfung der Rechte,** um die Verkabelung zwischen Routern zu lesen (LLDP). Dabei wird nichts geändert;
- **bei „Rechte einrichten“,** wenn die Weboberfläche das Schreiben der Datei nicht erlaubt;
- **danach im Betrieb,** für die Verkabelung, als Ersatzweg, wenn Rechte fehlen, und für Funktionen, die nur per SSH gehen,
  zum Beispiel WLAN-Passwort, Adressen im Netz (DHCP), Firewall und VPN-Geräte ändern.

Der Host-Schlüssel des Routers wird dabei erst geprüft, wenn ein Administrator ihn bestätigt hat. Ist SSH auf dem Router
ausgeschaltet, klappt „Rechte einrichten“ auf vielen Routern nicht, und die genannten Funktionen fehlen. Der Rest geht.

### Host-Schlüssel bestätigen

Am Host-Schlüssel erkennt Home Assistant, dass es mit deinem Router spricht und nicht mit einem anderen Gerät. Bestätige ihn nur nach einem Vergleich:

1. Lies ihn **am Router selbst** ab, am besten an seiner seriellen Konsole oder über ein Netzwerkkabel, das direkt von deinem Computer zum Router
   geht: `dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key`. Die Zeile „Fingerprint“ zählt.
2. Öffne als Administrator im Panel „Netzwerk“ die Ansicht „Experte“, dort „Konfiguration“ und den Router, Abschnitt **„Zugang“**. Er erscheint, wenn
   ein Schlüssel auf die Bestätigung wartet, zum Beispiel nach „Jetzt sichern“.
3. Sind beide gleich (`SHA256:…`), wähle „Host-Key bestätigen …“. Sind sie verschieden, vergleiche auch mit dem zweiten Schlüssel des Routers
   (`dropbear_rsa_host_key` statt `dropbear_ed25519_host_key`). Passt keiner, bestätige nicht.

Ab dann lehnt Home Assistant jeden anderen Schlüssel ab. Schalte die Prüfung auch in deinem eigenen SSH-Programm nicht ab
(`StrictHostKeyChecking no`). Mehr dazu: [Sicherheitshinweise des Konfigurations-Managers](configuration-manager.md#11-sicherheitshinweise-und-schutzgrenzen).

## Einstellungen von einem anderen Router übernehmen

Du wählst „Einstellungen wie bei …“ und siehst danach die genaue Liste. Gespeichert wird erst mit „Router mit diesen Einstellungen
hinzufügen“.

- **Übernommen werden** nur Einstellungen, die etwas lesen oder aufzeichnen: Sicherung der Router-Einstellungen mit Uhrzeit und
  Änderungsprüfung, Zeitreise, Funkanalyse, Datenverkehr, zusätzliche WLAN-Sensoren, Wartezeit für „abwesend“ und der Hinweis
  auf neue OpenWrt-Versionen. Was auf der Vorgabe steht, taucht nicht auf, außer Einzelheiten einer
  eingeschalteten Funktion (zum Beispiel die Uhrzeit der Sicherung).
- **Nie übernommen wird,** was etwas schaltet, ändert, öffnet oder einzelne Geräte nennt: WLAN, „Andere Router schalten ihr WLAN mit“,
  Portfreigaben, Mesh und Uplink, VPN, Internet-Pause, KI-Zugriff, Panel für alle, Anwesenheit am Kabel.
- Ob die Rechte-Datei aktuell gehalten wird, entscheidet allein deine Wahl im Schritt davor.
- Spätere Änderungen am anderen Router wirken hier nicht nach. Ausnahme: Die Zeitreise ist ein Schalter für alle Router.

## Anmeldung später ändern

Hast du das Passwort eines Routers geändert, trage es gleich in Home Assistant nach: **Einstellungen → Geräte & Dienste → OpenWrt Router**,
beim Router im Menü mit den drei Punkten **„Neu konfigurieren“**. Erst am Router ändern, dann hier eintragen. Home Assistant meldet sich mit den
neuen Angaben an und speichert sie nur, wenn das klappt; danach lädt es den Router neu. Einstellungen und Entitäten bleiben.

- Bleib bei `root`, wenn du kannst: Mit einem anderen Benutzer fehlen Funktionen, die nur per SSH gehen, auch die Sicherung.
- Hat der Router gar kein Passwort, nimmt er jede Eingabe an, auch einen Tippfehler. Dann sagt die Prüfung nichts aus.

Ohne diesen Schritt fragt Home Assistant nach einigen abgelehnten Abfragen selbst nach dem neuen Passwort. Die Adresse lässt sich hier
nicht ändern. Bei einem Switch steht die Verbindung in seinen Optionen („Verbindung ändern“).

## Wenn etwas nicht klappt

| Meldung | Bedeutung | Hilfe im Dialog |
| :--- | :--- | :--- |
| … antwortet nicht | Gerät aus, falsche Adresse oder anderes Netz | Prüfliste, erneut versuchen |
| Dein Netz kennt den Namen nicht | Tippfehler oder kein DNS-Eintrag | IP-Adresse eingeben |
| Kein Webzugang | Gerät da, aber Port 443 und 80 nicht nutzbar | Port angeben oder Weboberfläche installieren |
| Dem Router fehlt ein Baustein | OpenWrt ohne ubus über HTTP | Paketbefehle für `apk` und `opkg` |
| Wohl kein OpenWrt-Router | andere Weboberfläche | Adresse prüfen |
| Benutzername oder Passwort stimmt nicht | Anmeldung abgelehnt | Hinweis, welches Passwort gemeint ist |
| Home Assistant vertraut dem Zertifikat des Routers nicht | nur bei „HTTPS mit Zertifikatsprüfung“: selbst ausgestellt, abgelaufen oder für eine andere Adresse. Das Passwort wurde nicht gesendet | passendes Zertifikat hinterlegen oder selbst ein anderes Protokoll wählen; von allein wechselt Home Assistant nie |
| Anmeldedienst arbeitet nicht richtig | `rpcd` antwortet mit Fehlern | Router neu starten |
| Der Anmeldedienst von … antwortet nicht (schon eingerichteter Router) | dasselbe, oder seit einem Update fehlt ein Paket | Router neu starten, sonst Paketbefehle für `apk` und `opkg` |
| Dieser Router hat noch kein Passwort | Anmeldung klappt mit jeder Eingabe | Passwort im Dialog vergeben |
| Der Router hat das Passwort nicht übernommen | Aufruf abgelehnt oder Router lässt weiter jeden herein | erneut, oder im Browser vergeben |
| Rechte konnten nicht eingerichtet werden | ubus und SSH abgelehnt | erneut, Befehle oder ohne Rechte weiter |
| ℹ️ Verbundene WLAN-Geräte (das WLAN des Routers ist aus, oder er hat keins) | Kein Fehler: Es gibt gerade kein WLAN | nichts zu tun |
| Rechte sind da, etwas fehlt trotzdem | Paket fehlt oder Gerät hat die Funktion nicht | Liste, Befehle, trotzdem hinzufügen |

Ob das Passwort gilt, fragt der Dialog den Router selbst: Er meldet sich mit dem neuen Passwort an und prüft,
dass ein falsches abgelehnt wird. Das gilt auch, wenn die Antwort auf das Eintragen verloren ging. Dann zählt
das Passwort als gesetzt und wird gespeichert, und ein zweiter Versuch scheitert nicht am alten leeren Passwort.

## Was der Assistent am Router ändert

Nichts, bis du „Jetzt ein Passwort vergeben“ oder „Rechte einrichten“ wählst. Bis dahin gibt es nur
die Prüfung ohne Passwort, die Anmeldung, den einen Anmeldeversuch mit zufälligem Passwort und lesende
Abfragen.

Die Wahl gilt auch danach. Sie steht als Option **„Zugriffsrechte auf dem Router aktuell halten“**
(`acl_auto_deploy`) in den Optionen des Routers und wirkt ab dem nächsten Laden des Eintrags:

- **An** (Standard, auch für alle schon eingerichteten Router): Beim Start wird die Datei geprüft
  und bei Bedarf erneuert.
- **Aus:** Die Datei wird nur gelesen. Neue Funktionen, die mehr Rechte brauchen, können dann fehlen.

Fehlen die Rechte später (zum Beispiel nach einem Firmware-Update), liest die Integration ersatzweise
über SSH und zeigt unter „Einstellungen → Reparaturen“ den Hinweis „… wird über SSH abgefragt“. Der Knopf dort
schreibt die Rechte-Datei neu und lädt den Router-Eintrag neu, erst nach deiner Bestätigung.

Ein im Enterprise Core freigegebenes, gestuftes Rechte-Paket wird nie überschrieben.

## Grenzen

- Nur Adressen über IPv4 oder Namen, kein IPv6.
- Findet der Assistent den Router über HTTPS, prüft er das Zertifikat nicht (OpenWrt nutzt ab Werk ein selbst signiertes). Wer
  ein gültiges Zertifikat prüfen lassen will, wählt beim Anmelden „Verbindung selbst festlegen“.
- Die Dialoge folgen der Sprache des Nutzers, die Namen in der Funktionsliste der Sprache des
  Home-Assistant-Servers (Deutsch, sonst Englisch).
- An einem echten Router geprüft ist der Weg über „Entdeckt“ mit „Rechte einrichten“ (2026-12-30, Version 1.84.0). Das Vergeben
  eines Passworts und die anderen Wege sind nur mit simulierten Routern und einem Test-Home-Assistant geprüft.
- Das Passwort im Dialog ist das des Routers. Das WLAN-Passwort ändert der Assistent nicht.

## Für Entwickler

- Ablauf: `config_flow.py` (`guide_*`, `checklist`, `rights_*`, `finish*`, `settings_*`, `reconfigure`); reine Logik:
  `setup_guide.py`, erlaubte Einstellungen zum Übernehmen: `setup_inherit.py` (feste Liste, neue Optionen fehlen, bis sie jemand einträgt); Adressprüfung: `api.async_check_address`.
- Router ohne Passwort: `no_password`, `password_set`, `password_done`, `password_skip`; Regeln in
  `setup_guide.password_problem`; Router-Aufrufe `api.async_accepts_any_password` (ein Login, die
  Probesitzung wird wieder beendet) und `api.async_set_login_password` (`luci setPassword`), beide nur
  vom Dialog benutzt.
- `password_set` und `rights_setup` sind die einzigen Schritte, die schreiben. `tests/test_setup_guide.py` spielt die Wege
  gegen `tests/setup_guide_kit.py` durch und prüft, dass ohne diese Wahl kein schreibender Aufruf
  beim Router ankommt.
