# Neue Geräte: „Neues Gerät klopft an“

Kommt ein unbekanntes Gerät in dein Netz, fragt dich dein Handy: **Erlauben**, **Gäste-WLAN** oder
**Sperren**? Ab Werk ist das aus. Nur Administratoren sehen die Karte und werden gefragt.

## So geht es

1. Auf dem Handy die App „Home Assistant“ installieren, als Administrator anmelden, Mitteilungen erlauben.
2. Im Panel „Einfach“ die Zeile „Neue Geräte“ öffnen (in „Experte“ der Tab „Neue Geräte“ unter „Enterprise“).
3. „Einrichten“, Handy ankreuzen, „Einschalten“. „Testnachricht senden“ zeigt, ob es klappt.

Alles, was beim Einschalten schon da ist, gilt als bekannt. In den ersten 10 Minuten lernt Home Assistant noch,
auch bei einem Router, der später dazukommt. Ohne Handy steht die Frage in Home Assistant unter „Benachrichtigungen“.

## Die drei Antworten

| Antwort | Was passiert | Was nicht passiert |
|---|---|---|
| **Erlauben** | Das Gerät gehört dazu. Auf Wunsch bekommt es einen Namen ([Geräteakte](device-records.md)); läuft das [Security Center](security-center.md), gilt es dort als bestätigt. Geht direkt aus der Nachricht. | – |
| **Gäste-WLAN** | Das Panel zeigt den QR-Code des Gäste-WLANs ([guest-wifi.md](guest-wifi.md)) und merkt sich „Gast“. | Kein Router kann ein Gerät in ein anderes WLAN schieben. Der Gast muss selbst wechseln und kennt das alte Passwort weiter. |
| **Sperren** | Das Gerät hat kein Internet mehr, über die [Internet-Pause](internet-pause.md). | Es bleibt im Heimnetz. Ist Home Assistant länger als 30 Minuten aus, endet die Sperre. |

Ist die Internet-Pause nicht freigeschaltet oder nicht eingerichtet, heißt die dritte Antwort **„Nur
vermerken“**: Das Gerät wird nur vermerkt, bleibt verbunden, und du bekommst Bescheid, wenn es wiederkommt.
In der Liste steht dann „Nur vermerkt, nicht gesperrt“. „Internet gesperrt, vom Router bestätigt“ steht erst da, wenn
der Router die Sperre zurückgemeldet hat; bis dahin heißt es „Sperre angefordert, Bestätigung des Routers fehlt“.
Sicher aussperren kann immer nur ein neues [WLAN-Passwort](wifi-password.md), am Kabel das Ziehen des Steckers.

„Gäste-WLAN“ und „Sperren“ öffnen das Panel und fragen dort noch einmal. **Jede Antwort lässt sich
zurücknehmen:** „Schon entschieden“, „Zurücknehmen“. „Ausschalten“ beendet nur das Fragen; Sperren bleiben, bis du
sie zurücknimmst.

## Handys mit wechselnder Adresse

Viele Handys nutzen eine private Adresse und wechseln sie manchmal. Damit dasselbe Handy nicht immer neu gemeldet wird:

- Trägt das neue Gerät denselben **eigenen Namen** („Annas-Handy“) wie ein bekanntes, das gerade weg ist, kommt keine
  Nachricht. Es steht still in der Liste, mit dem Knopf „Ja, das ist es“. Dieser übernimmt den Namen. Darüber steht
  „Möglicherweise ein bekanntes Gerät: bitte prüfen“, nicht „kein fremdes Gerät“: Der Name ist eine Vermutung.
- Heißt es nur „iPhone“ oder „Galaxy-…“ oder gar nicht, ist das kein Beweis. Dann wirst du gefragt, höchstens
  einmal am Tag je solchem Namen.
- Ein Name lässt sich fälschen. Wer jeden Wechsel sehen will, schaltet unter „Für Experten“ „Auch fragen, wenn …“ ein.

Höchstens 10 Nachrichten am Tag. Kommen mehr als drei Geräte gleichzeitig, ist es eine Sammelnachricht.

## Was nie gesperrt wird

- Home Assistant, die Router und der Switch,
- das Gerät, mit dem du das Panel gerade offen hast,
- jedes Gerät, das nicht in der Liste der neuen steht. Dafür gibt es die Internet-Pause.

Kommt die Anfrage von außen (VPN, Internet-Zugang), ist nicht erkennbar, welches Gerät deines ist. Dann verlangt das Panel
vor dem Sperren eine zusätzliche Bestätigung.

## Grenzen

- Geprüft wird einmal je Minute, was die Router ohnehin melden; ein Gerät ohne Namen wartet 2 Minuten auf einen.
  Wer nur Sekunden im WLAN ist, kann fehlen.
- Geräte im Gäste-WLAN werden nicht gemeldet, dort sind neue Geräte normal.
- Kabelgeräte zählen nur, solange alle Router antworten; sonst sähe ein WLAN-Gerät wie ein Kabelgerät aus.
- Der [Blueprint „Neues Gerät im WLAN“](../blueprints/automation/openwrt_new_device_notify.yaml) meldet unabhängig
  davon. Beides zusammen meldet doppelt.
- Wechselt ein gesperrtes Handy seine Adresse, gilt die Sperre nicht mehr. Es erscheint dann als neues Gerät, bei
  gleichem Namen mit dem Hinweis „heißt wie ein Gerät, das du nicht erlaubt hast“.
- Die Einträge bleiben 30 Tage.

## Datenschutz

Die Nachricht geht über den Nachrichtendienst der App (Google oder Apple). Sie enthält den Namen des Geräts und des
Routers, nie MAC, IP-Adresse oder WLAN-Namen. Gespeichert wird nur in Home Assistant.

## Technik

| Datei | Aufgabe |
|---|---|
| `newcomer_model.py` | Regeln: was ist neu, was ist wahrscheinlich bekannt, wann wird gemeldet (reine Logik) |
| `newcomer_engine.py` | Speicher, Minutentakt aus den Daten der letzten Polls (kein Router-Aufruf), Handys, Entscheidungen |
| `newcomer_text.py` | Nachrichten, deutsch und englisch |
| `newcomer_views.py` | Routen, nur Administratoren |
| `frontend/…/newcomers/` | Karte |

Routen unter `/api/openwrt_router/new_devices`: `GET` (Liste und Einstellungen), `POST …/settings`
(`enabled`, `strict`, `phones`), `POST …/decide` (`id`, `decision` = `allow`, `guest`, `block` oder `open`, dazu
`name`, `same`, `not_mine`), `POST …/test`.

Die Nachricht führt nach `/openwrt-topology?new=<Kennung>&do=guest|block`. Das Panel öffnet die Karte an der richtigen
Stelle; ausgeführt wird erst nach dem Tippen dort. „Erlauben“ kommt als Ereignis
`mobile_app_notification_action` und zählt nur vom Handy eines Administrators.

## Geprüft

2026-12-28: simulierte Router (Tests), Test-Home-Assistant mit simuliertem Router und angemeldetem Test-Handy im
Browser (Rechner, iPad- und Handy-Breite): neues Gerät, Nachricht, „Erlauben“ vom Handy, „Nur vermerken“, Zurücknehmen,
Handy mit gewechselter Adresse. Der Router-Teil der Sperre lief auf OpenWrt in einer virtuellen Maschine. Offen:
ein echtes Handy und die echte Anlage.
