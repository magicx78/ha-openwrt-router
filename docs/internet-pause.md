# Internet-Pause je Gerät

> **Noch nicht freigegeben.** Der Code ist enthalten, aber durch `pause_engine.PAUSE_RELEASED = False`
> gesperrt: keine Schalter, keine Karte im Panel, kein Aufruf am Router. Geprüft ist er nur mit
> simulierten Routern und OpenWrt in einer virtuellen Maschine.

Ein Schalter je ausgewähltem Gerät: aus heißt „kein Internet“. Das Heimnetz geht weiter, zum Beispiel
Drucker, Musikboxen und Home Assistant.

## Einrichten (nur Administratoren)

1. Im Panel die Karte „Internet-Pause“ öffnen: in „Einfach“ auf der Seite, in „Experte“ im Tab „Clients“.
2. „Einrichten“ antippen. Beim ersten Mal zeigt die Karte den SSH-Schlüssel des Routers. Vergleiche ihn
   und bestätige.
3. Die Karte zeigt die zwei Dateien, die auf den Router kommen. Mit „Ja, auf dem Router einrichten“
   stimmst du zu. Die Einstellungen des Routers bleiben unverändert.
4. „Geräte auswählen und verwalten“: Geräte ankreuzen, benennen, „Auswahl speichern“. Angeboten werden
   Geräte, die ihre Adresse vom Gateway haben, höchstens 32. Home Assistant und die Router fehlen in
   der Liste, sie lassen sich nicht pausieren.

Eingerichtet wird nur das Gateway, also der Router mit dem Internet-Anschluss.

## Schalten

- **Im Panel:** „Pausieren“ und „Freigeben“.
- **In Home Assistant:** je Gerät ein Schalter „Internet: Name“. **An** heißt Internet an, **aus** heißt
  pausiert, „unbekannt“ heißt: der Router hat es nicht bestätigt.
- **Nach Uhrzeit:** Vorlage „Nachtruhe“ (`blueprints/automation/openwrt_night_rest.yaml`) mit Geräten,
  Uhrzeiten und Wochentagen.

Schalten dürfen Administratoren und Automationen. Andere Benutzer nur mit „Auch andere Benutzer von Home
Assistant dürfen schalten“. Für die Karte im Panel muss das Panel außerdem für alle Benutzer offen sein.

„Sperren“ bei einem [neuen Gerät](new-devices.md) nutzt dieselbe Pause und nimmt das Gerät dazu in die Auswahl auf.
„Zurücknehmen“ dort beendet sie und nimmt es wieder heraus.

## Wenn etwas ausfällt

- **Home Assistant fällt aus:** Das Internet ist nach höchstens 30 Minuten wieder da. Home Assistant
  verlängert jede Pause regelmäßig; bleibt das aus, beendet der Router sie selbst.
- **Der Router startet neu:** Das Internet ist zuerst frei, danach setzt Home Assistant die Pause neu.
- **Neue Firmware auf dem Router:** Das Hilfsprogramm fehlt danach meist, das Internet ist frei. Die
  Karte sagt es; „Hilfsprogramm neu einrichten“ antippen.

## Entfernen

„Geräte auswählen und verwalten“ → „Internet-Pause vom Router entfernen“. Alle Pausen enden, beide
Dateien werden gelöscht. **Vor dem Löschen der Integration entfernen,** sonst bleiben die zwei Dateien
auf dem Router. Sie sperren dann nichts mehr.

Ohne Home Assistant, am Router selbst: `nft delete table inet ha_pause` beendet alle Pausen sofort.

Wird die Funktion in einer späteren Version wieder gesperrt, enden alle Pausen nach höchstens 30 Minuten,
und Administratoren können das Hilfsprogramm weiter im Panel entfernen.

## Grenzen

- Mobilfunk am Handy und fremde WLANs lassen sich nicht sperren.
- Wechselt ein Gerät seine private MAC-Adresse oder vom WLAN ans Kabel, gilt die Pause nicht mehr. Die
  Karte warnt bei privaten Adressen.
- Nur OpenWrt ab 22.03 (nftables), und nur, wenn der Router selbst ins Internet leitet.
- Nicht geprüft: OpenWrt 22.03 bis 24.10, Hardware-Offloading, PPPoE, VPN, echte Router.

## Technik

Ablauf, Rechte und Prüfungen stehen im [Plan](plans/2026-12-27-internet-pause.md). Code: `pause_*.py`,
Panel `frontend/topology/src/pause/`. Alle Wege unter `/api/openwrt_topology/internet_pause`:

| Route | Wer | Zweck |
|---|---|---|
| `GET` | Panel-Benutzer | Geräte und Zustand aus dem Speicher; MAC-Adressen nur für Administratoren |
| `POST /switch` `{gateway, device, paused}` | wer schalten darf | Pausieren oder freigeben |
| `POST /devices` `{gateway, devices, all_users}` | Administratoren | Auswahl speichern |
| `POST /setup` `{gateway, step, …}` | Administratoren | `request`, `confirm_key`, `run` |

Einrichtung und Auswahl liegen im Panel und nicht im Optionsdialog, weil Home Assistant dem
Optionsdialog nicht sagt, wer ihn bedient. Die Zustimmung muss aber einem Administrator gehören.

Beispieldaten: `npm run dev`, dann `/?pausemock` (`&nonadmin`, `&pausesetup`).
