# Startassistent für neue Router

Der Startassistent ist der empfohlene Weg im Dialog **Einstellungen → Geräte & Dienste → Integration
hinzufügen → OpenWrt Router**. Er fragt nur, was Home Assistant nicht selbst herausfinden kann:
die Adresse und das Passwort.

## Die Schritte

1. **Adresse.** IP-Adresse oder Name, auch direkt aus dem Browser kopiert
   (`http://192.168.1.1/cgi-bin/luci/`). Home Assistant probiert HTTPS (443) und HTTP (80) ohne
   Passwort. Eine Adresse mit eigenem Port (`192.168.1.1:8080`) öffnet das volle Formular mit den
   schon bekannten Angaben.
2. **Anmelden.** Benutzername (meist `root`) und Passwort der Router-Oberfläche.
3. **Rechte.** Eine Liste zeigt, was funktioniert. Danach entscheidest du:
   - **Rechte einrichten:** schreibt die Datei `/usr/share/rpcd/acl.d/ha-openwrt-router.json` auf den
     Router und startet dort `rpcd` neu (über ubus, sonst über SSH mit denselben Zugangsdaten).
   - **Hinzufügen, ohne am Router etwas zu ändern:** Die Datei wird nie geschrieben, auch später
     beim Start nicht.
   - **Befehle anzeigen:** dieselbe Änderung zum Selbstausführen. Nicht angeboten, wenn schon
     alles funktioniert.

Der Weg **„alle Angaben selbst eintragen“** und die Karte **„Entdeckt“** enden im selben dritten
Schritt.

## Wenn etwas nicht klappt

| Meldung | Bedeutung | Hilfe im Dialog |
| :--- | :--- | :--- |
| … antwortet nicht | Gerät aus, falsche Adresse oder anderes Netz | Prüfliste, erneut versuchen |
| Dein Netz kennt den Namen nicht | Tippfehler oder kein DNS-Eintrag | IP-Adresse eingeben |
| Kein Webzugang | Gerät da, aber Port 443 und 80 nicht nutzbar | Port angeben oder Weboberfläche installieren |
| Dem Router fehlt ein Baustein | OpenWrt ohne ubus über HTTP | Paketbefehle für `apk` und `opkg` |
| Wohl kein OpenWrt-Router | andere Weboberfläche | Adresse prüfen |
| Benutzername oder Passwort stimmt nicht | Anmeldung abgelehnt | Hinweis, welches Passwort gemeint ist |
| Anmeldedienst arbeitet nicht richtig | `rpcd` antwortet mit Fehlern | Router neu starten |
| Rechte konnten nicht eingerichtet werden | ubus und SSH abgelehnt | erneut, Befehle oder ohne Rechte weiter |
| Rechte sind da, etwas fehlt trotzdem | Paket fehlt oder Gerät hat die Funktion nicht | Liste, Befehle, trotzdem hinzufügen |

## Was der Assistent am Router ändert

Nichts, bis du „Rechte einrichten“ wählst. Bis dahin gibt es nur die Prüfung ohne Passwort, die
Anmeldung und lesende Abfragen.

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
- Bei HTTPS wird das Zertifikat nicht geprüft (OpenWrt nutzt ab Werk ein selbst signiertes). Wer
  ein gültiges Zertifikat prüfen lassen will, wählt „alle Angaben selbst eintragen“.
- Die Dialoge folgen der Sprache des Nutzers, die Namen in der Funktionsliste der Sprache des
  Home-Assistant-Servers (Deutsch, sonst Englisch).
- Geprüft mit simulierten Routern und einem Test-Home-Assistant 2026.2.3, noch nicht an echten
  Routern.

## Für Entwickler

- Ablauf: `config_flow.py` (`guide_*`, `checklist`, `rights_*`, `finish*`); reine Logik:
  `setup_guide.py`; Adressprüfung: `api.async_check_address`.
- `rights_setup` ist der einzige Schritt, der schreibt. `tests/test_setup_guide.py` spielt die Wege
  gegen `tests/setup_guide_kit.py` durch und prüft, dass ohne diese Wahl kein schreibender Aufruf
  beim Router ankommt.
