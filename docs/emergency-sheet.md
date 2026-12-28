# Notfallblatt

Eine Seite zum Ausdrucken, die auch ohne Internet hilft, auch jemandem ohne Technikwissen: was zuerst zu
prüfen ist, was in welcher Reihenfolge aus- und einzustecken ist, wo jedes Gerät steht und wen man anruft.
Zeile „Notfallblatt“ in der Ansicht „Einfach“, für alle, die das Panel sehen dürfen.

Auf den Routern wird nichts gelesen, was das Panel nicht schon hat, und nichts geändert.

Code: `emergency_sheet.py` (Speicher und Route), `frontend/topology/src/emergency/`
(`sheetModel.ts` Reihenfolge, `SheetPaper.tsx` das Blatt, `SheetCard.tsx` Karte und Formular,
`sheetPrint.ts` Drucken und Speichern).

## Was auf dem Blatt steht

| Abschnitt | Woher |
|---|---|
| 1. Kurz nachsehen: ein Gerät, ein Raum oder alles? | fester Text |
| 2. Neu starten: Hauptrouter und Modem aus, 30 Sekunden warten, erst Modem, dann Hauptrouter ein | fester Text, Namen und Orte |
| 3. Wo steht was? Alle Router in der Reihenfolge, in der sie laufen müssen | Topologie |
| 4. Anrufen: Helfer und Anbieter | Eingabe eines Administrators |
| 5. WLAN-Name und WLAN-Passwort | leere Felder für den Stift |
| Fußzeile: Name, Modell und Adresse jedes Routers, Datum | Topologie |

- **Reihenfolge:** Der Hauptrouter zuerst, danach jedes Gerät nach dem, an dem es hängt. Ein Switch steht nur
  dabei, wenn er als [Managed Switch](managed-switch.md) eingerichtet ist. Ein nur vermuteter Switch fehlt.
- **Ort:** Es gilt der eingetragene Ort, sonst der Raum des Geräts in Home Assistant, sonst bleibt das Feld leer.
- **Ohne Modem:** Ein Haken nimmt das Modem aus allen Schritten heraus. Ist nichts eingetragen, steht dort
  „falls es eines gibt“.
- **Nichts eingetragen?** Das Blatt lässt sich trotzdem drucken. Leere Felder füllt man von Hand aus.

## Keine Passwörter

Es gibt kein Eingabefeld für Passwörter, Schlüssel oder Kundennummer, und die Karte liest keine aus. Dafür
sind auf dem Papier leere Felder. Die Eingaben (Orte, Namen, Telefonnummern) liegen nur in Home Assistant
(`.storage/openwrt_router.emergency_sheet`). Ändern dürfen sie nur Administratoren, lesen darf sie jeder, der
das Panel sehen darf.

## Drucken und speichern

- **Browser** (Computer, iPad, Handy): „Drucken“ öffnet den Druckdialog des Geräts. Dort geht auch „Als PDF
  sichern“.
- **Home-Assistant-App:** Sie kann Seiten nicht selbst drucken, deshalb fehlt der Knopf dort. „Als Datei
  speichern“ öffnet das Teilen-Menü oder legt die Datei bei den Downloads ab. Drucken geht dann aus der
  geöffneten Datei.
- **Datei:** eine HTML-Datei, die nichts nachlädt und ohne Internet aufgeht.
- Das Blatt passt mit zehn Geräten auf eine Seite A4. Mit mehr Geräten oder im US-Format Letter kann eine
  zweite Seite dazukommen.

## Grenzen

- Das Blatt ist eine Momentaufnahme. Nach einem neuen oder umgestellten Router neu drucken; das Datum steht unten.
- Die Reihenfolge ist so gut wie die Topologie. Hat ein Router keine erkannte Verbindung, steht er hinter dem
  Hauptrouter.
- Geprüft in Chromium mit der Druckansicht für Computer, iPad und Handy, auch in einem Test-Home-Assistant mit
  simuliertem Router. Safari auf einem echten iPad und die App sind noch nicht geprüft.

## Schnittstelle

`GET /api/openwrt_router/emergency_sheet`: `notes`, `areas` (Raum je Router), `can_edit`.
`POST` (nur Administratoren) mit allen Feldern: `places`, `no_modem`, `modem_place`, `provider`,
`provider_phone`, `helper`, `helper_phone`; je Text höchstens 60 Zeichen.

Ansehen beim Entwickeln: `/?sheetmock` (auch `=empty`, `=nomodem`, mit `&nonadmin` ohne Rechte).
