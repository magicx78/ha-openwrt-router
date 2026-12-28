# Urlaubsmodus

Ein Tipp vor der Reise: WLANs, die gerade keiner braucht, gehen aus, gewählte Portfreigaben sind zu, und du
bekommst nur noch Wichtiges gemeldet. Ein Tipp nach der Reise: Alles ist wieder wie vorher. Ab Werk ist
der Urlaubsmodus aus.

## So geht es

1. Als Administrator im Panel „Einfach“ wählen, Zeile „Urlaubsmodus“ (in „Experte“ der Tab „Urlaubsmodus“
   unter „Enterprise“).
2. „Urlaub vorbereiten“ antippen. Erkannte Gäste-WLANs sind schon angehakt, Portfreigaben nicht.
3. Handys auswählen, die Nachrichten bekommen, und „Probe-Nachricht senden“ antippen.
4. Rückkehr wählen: selbst beenden oder an einem Zeitpunkt von allein.
5. „Das ändert sich“ und „Das läuft weiter“ lesen, dann „Urlaub starten“.

Zurück zu Hause: „Wir sind wieder da“. Die Karte zeigt, was in der Zwischenzeit war. Beim nächsten Mal ist deine
Auswahl gemerkt; dann reichen „Urlaub vorbereiten“ und „Urlaub starten“.

Für Automationen gibt es nach dem ersten Urlaub den Schalter „Urlaubsmodus im Netzwerk“. Er nimmt die gemerkte
Auswahl und lässt weg, was inzwischen gebraucht wird.

## Was immer weiterläuft

Diese WLANs lassen sich nicht auswählen:

- mit Kameras, Meldern oder anderen Smart-Home-Geräten, die gerade verbunden sind,
- mit Home Assistant selbst oder mit dem Gerät, an dem du gerade sitzt,
- über die ein Router mit deinem Netz verbunden ist (Repeater, WDS, Mesh).

Ein WLAN muss mindestens an bleiben. Alles am Kabel läuft weiter, ebenso VPN und DynDNS: Der Urlaubsmodus schaltet
sie nie.

Diese Portfreigaben bleiben offen:

- die zu Home Assistant oder auf den Port seiner Adresse von außen. Kennt Home Assistant diese Adresse nicht,
  gelten 443 und 8123 als Weg nach Hause,
- die auf Port 80: Darüber erneuert sich oft das Zertifikat für diesen Zugang,
- Regeln, die zum Router selbst führen, zum Beispiel für das VPN,
- Freigaben für alle Ports.

Portfreigaben erscheinen nur, wenn die Option `port_switches` am Router an ist ([remote-access.md](remote-access.md)).

Die Karte sagt vor dem Start auch, ob sie einen Zugang von unterwegs kennt. Ob er wirklich geht, zeigt nur eine Probe:
am Handy kurz das WLAN aus und Home Assistant öffnen.

## Was gemeldet wird

| Meldung | Wann |
|---|---|
| Internet war weg | ab 5 Minuten, sobald es wieder da ist |
| Router antwortet nicht, Router wieder da | ab 15 Minuten; alle zusammen ergeben eine Meldung |
| Neues Gerät im WLAN | höchstens 10 Nachrichten am Tag, die übrigen stehen nur in der Liste |
| Ernster Sicherheitshinweis | nur Stufe „kritisch“, wenn das [Security Center](security-center.md) an ist |
| Portfreigabe nicht mehr zu | wenn jemand sie am Router verändert oder gelöscht hat |

Eine Nachricht, die nicht rausgeht, versucht Home Assistant zwei Tage lang erneut. Alles steht zusätzlich in Home Assistant
und in der Karte. Der [Wochenbericht](weekly-report.md) schickt im Urlaub keinen Hinweis.

## Sicher zurück

- Vor jedem Ausschalten merkt sich Home Assistant auf der Festplatte, was es schaltet. Der Merker verschwindet erst,
  wenn der Router den alten Zustand bestätigt.
- War Home Assistant oder ein Router bei der Rückkehr aus, wird alles nachgeholt, sobald beide laufen.
- Was schon vorher aus war, bleibt aus. Was du unterwegs von Hand einschaltest, bleibt an.
- Hängt etwas 15 Minuten nach der Rückkehr noch, erscheint ein Hinweis unter „Reparaturen“ und in der Karte.
- Ist der Speicher des Urlaubsmodus verloren, gilt der Urlaub als beendet.
- Entfernst du einen Router aus der Integration, gibt sie ihm vorher alles zurück, wenn er erreichbar ist.

## Zusammen mit anderen Funktionen

- **[WLAN-Nachtruhe](wifi-night-rest.md):** läuft normal weiter. Endet der Urlaub mitten in der Nacht, bleiben die
  WLANs der Nachtruhe bis zum Morgen aus.
- **[Automatische Kanalwahl](wifi-tuning.md):** wartet, bis der Urlaub vorbei ist.

## Grenzen

- Geprüft werden nur Geräte, die **gerade verbunden** sind. Hängt an einem WLAN ein Melder, der selten sendet,
  lass das WLAN an.
- Bleibt Home Assistant dauerhaft aus, bleiben die WLANs aus und die Freigaben zu, bis du sie selbst
  einschaltest (LuCI).
- Bei Stromausfall und solange das Internet weg ist, kommt keine Nachricht.
- Beim Schalten lädt der Router sein WLAN neu; Geräte in anderen WLANs können dabei kurz getrennt werden.
- Läuft auf demselben Funkmodul ein Mesh, kann ein WLAN nach dem Einschalten zuerst stumm bleiben. Der Router merkt das
  selbst und startet das Funkmodul neu; dafür braucht die Integration SSH ([wifi-night-rest.md](wifi-night-rest.md)).
- Eine Router-Sicherung aus dem Urlaub enthält die WLANs als ausgeschaltet und die Freigaben als geschlossen.

## Technik

Code: `vacation_model.py` (Regeln und Texte, ohne Home Assistant), `vacation_engine.py` (eine Instanz je Home
Assistant, Speicher `openwrt_router.vacation`), `vacation_views.py` (Routen; Ändern nur für Administratoren),
`vacation_entities.py` (Schalter). Die WLANs schaltet `night_engine.py`, damit Merken, Wiederholen und Rückweg nur einmal
existieren; der Urlaubsmodus gibt ihm nur die Liste (`set_away`). Freigaben laufen über `remote_ports`. Panel:
`frontend/topology/src/vacation/`, ansehen mit `npm run dev` und `?vacationmock=new`. Tests: `tests/test_vacation.py`.
