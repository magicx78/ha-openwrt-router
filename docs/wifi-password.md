# WLAN-Passwort auf allen Routern ändern

Einmal eingeben, alle Router übernehmen es, und das Panel zeigt, welche Geräte danach noch fehlen.
Karte „WLAN-Passwort ändern“ in „Einfach“, Tab „WLAN-Passwort“ unter Enterprise in „Experte“, nur für
Administratoren.

**Zuerst mit einem unwichtigen WLAN probieren,** am besten mit dem Gäste-WLAN. Die Funktion ist mit simulierten Routern
und auf OpenWrt in einer virtuellen Maschine geprüft, der erste Lauf an echten Routern steht noch aus. Der Riegel dafür ist
`wifi_pass_engine.WIFI_PASSWORD_RELEASED`.

## So geht es

1. WLAN auswählen und ein neues Passwort eingeben oder vorschlagen lassen (8 bis 63 Zeichen, ohne Umlaute).
   „Jetziges Passwort anzeigen“ liest auf Wunsch das bisherige. Tippst du aus Versehen dasselbe ein, sagt es die
   Karte sofort, auch ohne dass du es anzeigen lässt.
2. „Weiter“ zeigt, wie viele Geräte gerade verbunden sind, und das Passwort noch einmal, auf Wunsch als
   QR-Code. **Schreib es dir vorher auf:** Es wird nirgends gespeichert, nach dem Schließen der Seite zeigt
   das Panel es nicht mehr.
3. „Jetzt ändern“. Das dauert etwa eine Minute.
4. Danach steht unter „Geräte“, wer vorher verbunden war und noch fehlt. Die Liste wird von selbst kürzer.

Sitzt du selbst an diesem WLAN, verliert auch dein Gerät die Verbindung. Der Ablauf läuft in Home Assistant
weiter; verbinde dich mit dem neuen Passwort und öffne das Panel wieder.

## Warum sich niemand aussperrt

| Schritt | Was passiert | Geht etwas schief |
|---|---|---|
| Prüfen | alle Router antworten, das WLAN lässt sich ändern | es ändert sich nichts |
| Vorbereiten | jeder Router bekommt den neuen Wert und den Rückweg und merkt sich, welche WLANs gerade senden | es ändert sich nichts |
| Einstellen | alle Router stellen gleichzeitig um, **ohne zu speichern** | jeder Router geht von selbst zurück |
| Nachsehen | jeder Router antwortet und sendet mit dem neuen Passwort, zweimal nacheinander | alle gehen zurück |
| Speichern | alle Router speichern | siehe unten |

- **Der Rückweg läuft auf dem Router.** Kommt nach dem Einstellen vier Minuten lang keine Bestätigung, holt
  er das alte Passwort selbst zurück, auch wenn Home Assistant oder das Netz ausfällt. Ein Stromausfall in
  dieser Zeit verwirft die Änderung ebenfalls.
- **Auch Router ohne dieses WLAN werden gefragt.** Ist einer nach dem Umstellen nicht mehr zu erreichen,
  geht alles zurück.
- **Funkverbindungen zwischen Routern** (Mesh, WLAN-Uplink, WDS) behalten ihr Passwort. Läuft ein Mesh auf
  demselben Funkmodul, kann es ein paar Sekunden weg sein und kommt von selbst wieder: OpenWrt 25.12.7 lässt
  dort nach einem Passwortwechsel das WLAN stumm, obwohl es als aktiv gemeldet wird. Der Router merkt das und
  startet nur dieses Funkmodul neu, beim Umstellen und beim Rückweg.
- **Ein WLAN, das gerade erst startet,** wird abgewartet, bevor sich etwas ändert, höchstens zwölf Sekunden. Sendet es
  dann noch nicht, lehnt der Router ab („Dort startet ein WLAN gerade oder sendet nicht“), und es ändert sich auf keinem
  Router etwas. Der Grund: Nach dem Umstellen und nach dem Rückweg sieht der Router nur nach den WLANs, die beim
  Vorbereiten gesendet haben. Ein startendes WLAN wäre sonst unbeobachtet geblieben. Von selbst wiederholt Home Assistant
  nichts; versuche es nach einer Minute noch einmal.
- **Was der Router nicht sagt, gilt nie als „aus“.** Fehlt in seiner Auskunft ein WLAN oder kommt sie gar nicht, wird
  ebenfalls höchstens zwölf Sekunden gewartet. Danach lehnt er ab („Sagt gerade nicht vollständig, welche WLANs dort
  senden“), und es ändert sich nichts. Wie viele WLANs er beobachtet, sagt jeder Router beim Vorbereiten. Home Assistant
  speichert nur, wenn danach genau so viele mit dem neuen Passwort senden.
- **Was mit Absicht aus ist, bleibt aus** und hält nichts auf. Dafür braucht es einen Beleg: Das WLAN oder sein Funkmodul
  ist in den Einstellungen ausgeschaltet, das Funkmodul wurde von Hand angehalten (`wifi down`), oder alle Netze dieses
  WLANs wurden abgeschaltet (`ifdown`). Der Rückweg schaltet nichts davon ein. Ein Funkmodul, das nach mehreren
  Versuchen aufgegeben hat, zählt nicht dazu: Die Änderung würde es wieder starten.
- **Die WLAN-Nachtruhe wartet,** bis die Änderung vorbei ist. Ein WLAN, das gerade ausgeschaltet ist, bekommt das neue
  Passwort trotzdem und hat es nach dem Einschalten.
- **Verschwindet ein Router genau beim Speichern,** kann er das alte Passwort behalten, während die anderen das
  neue haben. Das Panel sagt es je Router, und in [„Änderungen“](changes.md) steht die Änderung nur bei den Routern als
  gelungen, die das neue Passwort haben. Ändere es dann noch einmal, mit demselben neuen Passwort. Von selbst wiederholt
  Home Assistant nichts.
- **Kann Home Assistant den Stand nicht auf seine Platte schreiben** (Speicher voll), läuft die Änderung trotzdem zu Ende,
  mit Bestätigung oder Rückweg. Es steht eine Warnung im Protokoll von Home Assistant.

## Das jetzige Passwort

- **Anzeigen:** erst nach dem Antippen, nach einer Minute wird es wieder verborgen. Gelesen wird es dafür frisch von den
  Routern, geändert wird nichts. Im Audit-Log steht, wer es wann angesehen hat, ohne WLAN-Name und Passwort.
- **Verschiedene Passwörter:** Haben die Router für dieses WLAN nicht dasselbe, stehen alle da, jeweils mit den Routern.
  Router, die nicht antworten, werden genannt. Ausgeschaltete WLANs zählen nur, wenn keines an ist.
- **Gleiches Passwort:** Haben es schon alle Router, geht es nicht weiter. Gilt es nur auf einem Teil oder antwortet ein
  Router nicht, kommt nur ein Hinweis: Nach einer unvollständigen Änderung ist dasselbe Passwort genau richtig.

## Was abgelehnt wird

- Ein Router ist über genau dieses WLAN mit einem anderen verbunden.
- Das WLAN hat kein Passwort, mehrere Passwörter (eigenes je Gerät) oder WEP oder WPA-Enterprise.
- Auf einem Router liegen WLAN-Änderungen, die noch nicht gespeichert sind.
- Home Assistant kann sich auf einem Router nicht als `root` per SSH anmelden. Ohne SSH lässt sich nicht
  speichern, die Rechte der Integration über ubus erlauben es nicht.
- Gerade arbeitet ein Router-Update, die automatische Kanalwahl oder die Selbstheilung.
- Auf einem Router ist ein WLAN dieses Namens eingeschaltet, sendet aber nach zwölf Sekunden Warten noch nicht (es startet
  gerade, hört auf einem Radarkanal noch zu, oder es hängt). Warte eine Minute. Bleibt es so, schalte dieses WLAN aus und
  wieder ein.
- Ein Router sagt nicht vollständig, welche WLANs senden. Warte eine Minute. Bleibt es so, sieh in LuCI unter „Netzwerk“,
  „WLAN“ nach: Oft gehört das WLAN zu einem Funkmodul, das es nicht mehr gibt. Auch ein WLAN, das über mehrere Funkmodule
  zugleich läuft (Wi-Fi 7 MLO), wird so abgelehnt.

Antwortet ein Router nicht, kannst du ihn ausdrücklich auslassen. Er behält das alte Passwort, bis du es noch
einmal änderst. Tu das nicht, wenn er nur per Funk an einem anderen hängt.

## Welche Geräte noch fehlen

Verglichen wird mit den Geräten, die direkt vor dem Umstellen verbunden waren. Wer ausgeschaltet oder
unterwegs war, steht nicht in der Liste. Ein Gerät zählt als wieder da, sobald es auf irgendeinem Router in
diesem WLAN angemeldet ist, und bleibt es dann auch. Wer mit dem alten Passwort nur anklopft, zählt nicht. Die
Liste kommt aus der normalen Abfrage, ohne weiteren Router-Aufruf, und endet nach sieben Tagen.

Hat ein anderes WLAN dasselbe alte Passwort, nennt das Panel dessen Namen. Geändert wird es dort nicht.

## Umgang mit dem Passwort

- Das neue Passwort geht vom Browser zu Home Assistant und von dort per SSH über die Standardeingabe zum Router, nie in
  einem Befehl. Es steht in keiner Antwort der Änderung, keinem Log, keiner Benachrichtigung, keinem Audit-Eintrag und
  keiner Diagnose und wird in Home Assistant nicht gespeichert.
- Auf dem Router liegen altes und neues Passwort bis zum Speichern in einem Ordner im Arbeitsspeicher, den
  nur `root` lesen kann. Danach werden sie dort gelöscht.
- Das jetzige Passwort steht nur in der Antwort auf „Jetziges Passwort anzeigen“. Zum Vergleichen beim Tippen merkt sich
  Home Assistant höchstens zwei Minuten lang Prüfwerte im Arbeitsspeicher, nicht das Passwort.
- Der KI-Zugang kann das Passwort weder lesen noch ändern.
- Wie jede Eingabe in Home Assistant ist sie nur mit HTTPS auf dem Weg vom Browser verschlüsselt.

## Zeiten beim Rückweg

Drei Zeitpunkte sind nicht dasselbe, und die Tests halten sie getrennt fest:

| Zeitpunkt | Wann | Woran man ihn sieht |
|---|---|---|
| Der Wächter löst aus | 2 Sekunden nach „Einstellen“ plus 240 Runden von je einer Sekunde | Der Router zählt Runden, keine Uhrzeit. Jede Runde dauert etwas länger als eine Sekunde, auf einem langsamen Router mehr. Früher als nach 242 Sekunden löst er nie aus. |
| Der Router meldet „zurück“ | sobald die alten Werte wieder gelten, zurückgelesen sind und das WLAN neu geladen ist | Antwort `state reverted`. Home Assistant fragt alle 6 Sekunden und wartet bis 285 Sekunden nach dem Einstellen. Danach heißt ein Router ohne Antwort „unklar“. |
| Das WLAN geht wieder | wenn die Funkmodule neu gestartet sind; neben einem Mesh muss der Router dafür oft ein Funkmodul ein zweites Mal starten | Ein Gerät kann sich mit dem alten Passwort anmelden. In der virtuellen Maschine lagen zwischen „zurück“ und der ersten Anmeldung an beiden Funkmodulen rund 35 Sekunden. |

In der virtuellen Maschine (ohne Hardware-Beschleunigung, also langsam) meldete der Router „zurück“ 252 Sekunden nach dem
Einstellen. Das sind 2 Sekunden Vorlauf, 240 Runden, die dort zusammen etwa 248 Sekunden dauern, und die Zeit bis zur
nächsten Abfrage. Bei der Firewall ist es dasselbe Bild: 180 Runden, gemessen 198 Sekunden.

Eine gespeicherte Einstellung und das Wort „ENABLED“ des Routers belegen noch kein sendendes WLAN. Deshalb prüft der Router
zusätzlich, ob das Funkmodul einen Kanal hat (sonst „silent“). Auf einem Radarkanal hört das WLAN nach
dem Start vorgeschrieben eine Minute zu, bevor es sendet. OpenWrt 25.12.7 gibt in dieser Minute gar keine Auskunft über
dieses WLAN. Beim Vorbereiten heißt das: abgelehnt, in einer Minute noch einmal. Nach dem Umstellen sieht Home Assistant
so lange weiter nach. Meldet ein Router stattdessen „DFS“, gilt das nicht als Fehler, ist aber auch kein Beleg, dass das
WLAN schon sendet.
Ob Geräte wirklich überall Empfang haben, zeigt nur die echte Anlage.

## Schnittstelle und Tests

Code: `wifi_pass_model.py` (welche Abschnitte, reine Logik), `wifi_pass_shell.py` (Befehle auf dem Router),
`wifi_pass_engine.py` (Ablauf), `wifi_pass_views.py`; Panel: `frontend/topology/src/wifipass/`.
Basis `/api/openwrt_router/wifi_password`, nur Administratoren:

| Route | Inhalt |
|---|---|
| `GET` | WLANs, laufende oder letzte Änderung; kein Router-Aufruf |
| `POST /change` `{ssid, password, skip?}` | startet im Hintergrund |
| `POST /dismiss` | Ergebnis schließen |
| `POST /current` `{ssid}` | jetziges Passwort: `passwords` (je Passwort die Router), `silent` (ohne Antwort) |
| `POST /compare` `{ssid, password}` | `same`: `all`, `some` oder `none` |

Eine Ablehnung ist ein 409 mit festem `code` (z. B. `not_released`, `busy`, `bad_password`).

- `tests/test_wifi_password.py`: Ablauf mit simulierten Routern, auch mit Ausfällen in jedem Schritt.
- `tests/test_wifi_pass_shell_q10.py`: die unveränderten Befehle in einer Shell gegen einen Router aus Dateien
  (`tests/wifi_shell_router.py`): welche WLANs überwacht werden, startendes und ausgeschaltetes WLAN, lückenhafte
  oder fehlende Auskunft, Radarkanal, Rückweg, Bestätigen und Zurücknehmen im selben Augenblick. `tests/test_wifi_password_q10.py`: dasselbe aus Sicht von
  Home Assistant, dazu verlorene Antworten.
- `scripts/openwrt_vm_wifi_password_test.py`: dieselben Befehle auf echtem OpenWrt in einer virtuellen Maschine
  mit simulierten Funkmodulen (Workflow `openwrt-vm.yaml`), auch das WLAN, das beim Vorbereiten gerade startet,
  und der Router, der nicht vollständig sagt, was sendet (`unobserved`).
- Beispieldaten im Dev-Modus: `npm run dev`, dann `?wifipassmock`, auch `=locked`, `=silent`, `=fail`, `=mixed`, `=differ`.
