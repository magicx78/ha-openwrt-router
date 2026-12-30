# WLAN-Funkanalyse (WiFi Intelligence)

Wie voll und gestört ist das WLAN, wie viele Geräte haben Mühe, und hilft ein anderer Kanal? Die Funkanalyse misst das je
Funkmodul und schreibt Empfehlungen. **Sie ändert nie etwas am Router und startet keine Suche nach Nachbar-WLANs.**

- **Wo:** Panel, Ansicht „Experte“, Bereich Enterprise, Tab „WiFi Intelligence“. In „Einfach“ hat sie keine eigene Karte;
  dort gibt es [WLAN-Abstimmung](wifi-tuning.md), [Geräte am besten Router](router-choice.md) und
  [Sorgenkinder](trouble-devices.md).
- **Ab Werk aus,** je Router. Der Kanalplan im selben Tab geht auch ohne sie.

## Lohnt sie sich?

| Du willst … | Dann |
| :--- | :--- |
| wissen, warum das WLAN langsam ist oder abbricht | an, dazu „Auslastung des Kanals messen“ |
| sehen, wie oft je Funkmodul Daten erneut gesendet werden und wie viele Geräte Probleme haben | zusätzlich „Übertragungsfehler je Gerät“ |
| wissen, welches einzelne Gerät Probleme macht | aus lassen, das zeigen [Sorgenkinder](trouble-devices.md) und die [Client-Stabilität](client-stability.md) |
| Kanalvorschläge, die der Router wirklich darf | zusätzlich „erlaubte Kanäle lesen“ |
| nur Kanäle und Überschneidungen der eigenen Router sehen | aus lassen, der Kanalplan reicht |

## Einschalten

**Einstellungen → Geräte & Dienste → OpenWrt Router → Konfigurieren**, Abschnitt WLAN, bei jedem Router einzeln. Ein
Neustart ist nicht nötig. Jeder Schalter ist in den [Router-Optionen](router-options.md) erklärt:

| Schalter | Was der Router zusätzlich beantwortet | Wie oft |
| :--- | :--- | :--- |
| WLAN-Funkanalyse | nichts, sie nutzt die normale Abfrage | mit jeder Abfrage |
| Auslastung des Kanals messen | `hostapd get_status`, einmal je Funkmodul | alle N Abfragen, höchstens alle 5 Minuten |
| Übertragungsfehler je Gerät | `iwinfo assoclist`, einmal je WLAN-Schnittstelle | ebenso |
| Erlaubte Kanäle lesen | Kanalliste, einmal je Funkmodul; die Leistungsliste nur, wenn der Router das Recht dafür hat (die mitgelieferte Rechte-Datei gibt es nicht) | beim Start und nach einem Kanal- oder Länderwechsel |
| Kanal-Messung (vorbereitet) | nichts, das nötige Recht fehlt mit Absicht | – |

„Abstand der Messungen“ ist das N, ab Werk 5. Kleinere Werte bringen bei einer Abfrage je Minute nichts, weil dieselbe
Messung nie öfter als alle 5 Minuten läuft.

## Was im Tab steht

| Abschnitt | Inhalt |
| :--- | :--- |
| Übersicht | Gesamtwert, Zustand, wie viel wirklich gemessen ist |
| Radios | je Funkmodul Kanal, Breite, Auslastung, Rauschen, Wiederholungen, Geräte und was der Treiber liefern kann |
| Kanalkarte | welche Router auf welchem Kanal senden und wo sie sich stören |
| Kanalplan | Vorschlag für alle Router, getrennt nach vermeidbar und unvermeidbar; auch mit ausgeschalteter Funkanalyse |
| RF-Zeitverlauf | Verlauf über 1 Stunde, 24 Stunden, 7 oder 30 Tage |
| Roaming | Zahl der Wechsel; den Verlauf je Gerät sieht nur ein Administrator |
| Empfehlungen | Vorschläge mit Begründung, Risiko und Sicherheit |

Kanäle umstellen kann nur die [automatische Kanalwahl](wifi-tuning.md), und die ist ab Werk aus.

## So liest du die Werte

- **„—“ heißt nicht gemessen,** mit Grund daneben. Es ist nie eine Null und nie eine Entwarnung.
- **Kanalauslastung** ist der Anteil der Zeit, in der der Kanal belegt war, egal von wem. Hoch ist sie ab 70 %, und
  „dauerhaft“ erst, wenn vier von fünf Messungen so hoch sind.
- **Wiederholungen** sind erneut gesendete Pakete je gesendetem Paket. Auffällig ist ein Funkmodul ab 0,25. Zwischen
  verschiedenen Funk-Chips sind die Zahlen nicht vergleichbar.
- **Ein gemeinsamer Kanal allein ist keine Warnung.** „Möglich“ heißt nur, dass es nach dem Plan so sein kann, „gemessen“
  ist belegt, „laut Messung unkritisch“ heißt, beide Funkmodule sind nachweislich wenig belegt (unter 40 %). Dasselbe steht
  bei zwei Routern, die per Funk verbunden sind: Sie müssen denselben Kanal nutzen.
- **Viele Geräte allein** machen ein Funkmodul nicht „überlastet“; dafür braucht es eine gemessene Belastung und ein zweites Anzeichen.

### Der Gesamtwert (0 bis 100)

Ab 90 „sehr gut“, ab 75 „gut“, ab 50 „mäßig“, darunter „schlecht“. Er mischt, was gemessen wurde;
eine Überschneidung, die nur aus dem Kanalplan bekannt ist, kann ihn zusätzlich senken, aber nie heben:

| Teil | Gewicht |
| :--- | ---: |
| Auslastung | 20 % |
| Wiederholungen, Signalstärke | je 15 % |
| Belegte Sendezeit, Roaming, Qualität der Verbindungen, Überschneidungen, Stabilität | je 10 % |

Ist weniger als die Hälfte gemessen, gibt es keinen Wert. Unter 80 % gemessen bleibt er bei höchstens 80, damit „wenig
gemessen“ nie wie „sehr gut“ aussieht. Gewichte und Grenzen sind begründete Startwerte und noch nicht an vielen Anlagen geeicht.

## Sensoren

Nur bei eingeschalteter Funkanalyse; beim Ausschalten verschwinden sie wieder, die drei Sensoren für alle
Router erst, wenn sie bei jedem Router aus ist. Ohne frische Messung sind sie „unbekannt“.

- **Für alle Router:** WLAN-Gesundheit, aktive WLAN-Roaming-Probleme, WLAN-Kanalempfehlungen.
- **Je Router:** AP-Funkgesundheit.
- **Je Funkmodul** (höchstens vier je Router): Kanalauslastung, Grundrauschen, WLAN-Wiederholungsrate.

Es gibt nie einen Sensor je Gerät oder je fremdem WLAN.

## Was andere Teile damit machen

- **Kanalplan:** Ein nachweislich unbedenkliches Paar gilt nur noch als Hinweis. Der Vorschlag heißt nicht
  mehr „ungeprüft“, wenn von jedem beteiligten Funkmodul die erlaubten Kanäle bekannt sind.
- **Diagnose:** Gemessene Störungen, volle Kanäle und viele Wiederholungen erscheinen als Ereignisse, sie eröffnen aber nie
  allein einen Vorfall.
- **Client-Stabilität:** zeigt einen vollen Kanal neben der letzten Trennung als Hinweis; die Bewertung ändert er nicht.
- **Traffic Analytics** nennt bei Engpässen Auslastung und Wiederholungen, die **Zeitreise** zeigt die Ereignisse.

## Last für den Router

- Die Zusatzfragen laufen im Hintergrund, 20 Sekunden nach der normalen Abfrage, nacheinander und zusammen höchstens
  20 Sekunden lang. Sie gehen über die normale Verbindung, nie über SSH.
- Bei hohem Load (ab 70 % über 1 Minute oder 50 % über 5 Minuten) und solange Home Assistant auf SSH ausweicht, pausieren sie.
- Gemessen an einem Zugangspunkt über 24 Stunden mit Gegenprobe, mit Auslastung und Kanallisten im Abstand 10: keine
  messbare Belastung. „Übertragungsfehler je Gerät“ war dabei aus und ist die teuerste der Zusatzfragen, nicht gemessen
  ([Messung](plans/2026-12-21-wlan-funkanalyse-last.md), Abschnitt 6.1).

## Datenschutz und Speicher

- Der Verlauf enthält nur Zahlen je Funkmodul: keine Namen von WLANs, keine Geräte, keine Adressen. Er bleibt acht Tage
  stündlich und einen Monat täglich in Home Assistant, höchstens 8 MB.
- Geräte erscheinen nur unter einem Pseudonym.
- Den Tab sehen Administratoren, andere Benutzer nur, wenn das Panel für alle geöffnet ist.

## Grenzen

- Kein Spektrum-Analysator: Mikrowelle, Babyfon und andere Störer ohne WLAN zeigen sich nur als belegter Kanal oder Rauschen.
- Welche Werte ein Router liefert, hängt vom Treiber ab. Was fehlt, steht bei „Radios“.
- MediaTek-Funkmodule mit Hardware-Beschleunigung melden oft keine Wiederholungen. Eine 0 zählt dort nur, wenn ein anderes
  Gerät am selben Funkmodul in dieser Zeit welche hatte.
- Offene Prüfungen an echten Geräten stehen in [TODO.md](../TODO.md) unter „WiFi RF“.

Für Entwickler: Plan und Quellen in [plans/2026-11-17-wifi-rf.md](plans/2026-11-17-wifi-rf.md), Code in `rf_*.py` und
`wifi_rf_entities.py`, Routen unter `/api/openwrt_router/enterprise/wifi` (nur `GET` für die Funkanalyse).
