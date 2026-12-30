# WLAN-Nachtruhe

Gewählte WLANs gehen nachts aus und morgens von selbst wieder an, zum Beispiel das Gäste-WLAN. Ab Werk
ist die Nachtruhe aus. Die Integration schaltet nur WLANs, die auf den Routern schon eingerichtet sind.

Nicht zu verwechseln mit der Vorlage „Nachtruhe“ der [Internet-Pause](internet-pause.md): Die sperrt
einzelne Geräte, das WLAN bleibt dabei an.

## So geht es

1. Als Administrator im Panel „Einfach“ wählen, Karte „WLAN-Nachtruhe“ (in „Experte“ der Tab
   „WLAN-Nachtruhe“ unter „Enterprise“).
2. „Einrichten“ antippen und WLANs auswählen. Erkannte Gäste-WLANs sind schon angehakt.
3. Uhrzeiten und Tage wählen. Vorgabe ist 23:00 bis 06:00 Uhr, jede Nacht. Es zählt der Tag, an dem die
   Nacht beginnt: „Fr“ meint die Nacht von Freitag auf Samstag.
4. „Nachtruhe einschalten“.

Ein WLAN wird immer auf **allen** Routern geschaltet, die es ausstrahlen, auf 2,4, 5 und 6 GHz. Es gilt die
Uhrzeit von Home Assistant.

**Einmal länger wach?** Während der Nachtruhe gibt es den Knopf „WLAN jetzt einschalten, nur für diese
Nacht“. Die nächste Nacht läuft wieder wie gewohnt.

Andere Benutzer des Panels sehen, wann die Nachtruhe gilt, und können nichts ändern.

## Warnung vor dem Speichern

Hängen in einem gewählten WLAN Kameras, Melder oder andere Smart-Home-Geräte, nennt die Karte sie und
speichert erst, wenn du es bestätigst. Dasselbe gilt, wenn das Gerät, mit dem du gerade im Panel bist, dieses
WLAN nutzt. Erkannt werden Geräte an ihrer Art in der [Geräteakte](device-records.md), an einem Eintrag in
Home Assistant oder am Hersteller.

Geprüft werden nur Geräte, die **gerade verbunden** sind. Batterie-Melder, die nur kurz senden, können fehlen.

## Was nie ausgeschaltet wird

- WLANs, über die ein Router mit deinem Netz verbunden ist (Repeater, WDS), und Mesh-Verbindungen,
- ein WLAN, mit dem einer deiner Router als Gerät verbunden ist,
- ein WLAN, mit dem Home Assistant selbst verbunden ist.

Solche WLANs sind in der Auswahl gesperrt. Geprüft wird vor jedem Ausschalten neu.

## Morgens wieder an

- Vor jedem Ausschalten merkt sich Home Assistant das WLAN auf der Festplatte. Der Merker verschwindet erst,
  wenn der Router meldet, dass es wieder an ist.
- War Home Assistant oder ein Router am Morgen aus oder nicht erreichbar, geht das WLAN an, sobald beide
  wieder laufen. Die Versuche hören nicht auf; der Abstand wächst bis auf 15 Minuten.
- Ist ein WLAN 15 Minuten nach dem ersten Versuch noch aus, erscheint ein Hinweis unter „Reparaturen“ und in der Karte.
- „Nachtruhe ausschalten“ und das Abwählen eines WLANs schalten es sofort wieder ein.

## Von Hand geschaltet

- Ein WLAN, das schon vor der Nacht aus war, bleibt morgens aus.
- Schaltest du nachts eines ein, bleibt es in dieser Nacht an.
- Schaltest du eines nachts selbst aus, geht es morgens nicht an.

Das gilt für die Schalter in Home Assistant und, soweit der nächste Abruf es zeigt, auch für Änderungen
direkt am Router.

## Zusammen mit anderen Funktionen

- **Master-Router:** Die Nachtruhe schaltet jeden Router selbst. Die Änderung wird nicht noch einmal an
  die folgenden Router weitergegeben.
- **[WLAN-Passwort ändern](wifi-password.md):** Solange eine Änderung läuft, schaltet die Nachtruhe nicht. Sie holt es danach nach.
- **Automatische Kanalwahl:** Legt die Nachtruhe ein Funkmodul ganz still, lässt der nächtliche Lauf um
  03:30 Uhr in dieser Nacht alles, wie es ist („nichts geändert“ im Verlauf). Siehe [wifi-tuning.md](wifi-tuning.md).
- **[Urlaubsmodus](vacation-mode.md):** Seine WLANs bleiben den ganzen Urlaub aus, auch am Tag. Die Nachtruhe läuft daneben normal weiter.

## Grenzen

- Den Zeitplan führt Home Assistant aus, nicht der Router. Bleibt Home Assistant nachts dauerhaft aus oder
  wird die Integration deinstalliert, bleibt das WLAN aus, bis du es selbst einschaltest (LuCI, oder
  `uci set wireless.<name>.disabled=0`, `uci commit wireless`, `wifi reload`). Entfernst du nur einen Router aus der
  Integration, schaltet sie dessen WLANs vorher wieder ein, wenn er erreichbar ist.
- Beim Schalten lädt der Router sein WLAN neu. Geräte in anderen WLANs desselben Routers können dabei kurz
  getrennt werden, abends und morgens je einmal.
- Läuft auf demselben Funkmodul ein Mesh zu einem anderen Router, kann ein WLAN nach dem Einschalten stumm bleiben, obwohl
  der Schalter „an“ zeigt. Der Router merkt das selbst und startet das Funkmodul neu; dessen WLANs und das Mesh sind dabei
  ein paar Sekunden weg. Dafür braucht Home Assistant SSH-Zugang zu diesem Router. Ohne SSH hilft auf dem Router
  `wifi up radio0` (Name des Funkmoduls) oder ein Neustart. Dasselbe gilt für die WLAN-Schalter und den Master-Router.
- Automationen, die Handys im WLAN als „zu Hause“ erkennen, sehen sie nachts als abwesend.
- Eine Router-Sicherung von nachts enthält die WLANs als ausgeschaltet.
- Erlaubt ein Router das Schalten nicht (keine WLAN-Schalter in Home Assistant), bleibt das WLAN dort an.
  Die Karte nennt ihn.
- Ist das ganze Funkmodul am Router ausgeschaltet, stellt die Nachtruhe das Netz dort trotzdem mit um. Der Funk bleibt aus; wird er
  später am Router eingeschaltet, stimmt das Netz dann schon.

## Technik

Code: `night_model.py` (Regeln, ohne Home Assistant), `night_engine.py` (eine Instanz je Home Assistant,
Speicher `openwrt_router.night_rest`), `night_views.py` (drei Routen; Ändern nur für Administratoren).
Geschaltet wird über `api.set_wifi_state`, denselben Weg wie die WLAN-Schalter. Panel:
`frontend/topology/src/nightrest/`. Tests: `tests/test_night_rest.py`.
