# Roaming-Prüfung je WLAN

Prüft, ob die Einstellungen für den Wechsel zwischen den Routern zusammenpassen: 802.11r (schneller Wechsel),
802.11k (Nachbarliste) und 802.11v (Wechselvorschläge). Nur Anzeige. Die Integration ändert an diesen Einstellungen
nichts, auch die automatische Kanalwahl nicht.

## Wo es steht

| Ansicht | Ort | Inhalt |
|---|---|---|
| Einfach | Karte „WLAN-Abstimmung“, Zeile „Wechsel zwischen den Routern (Roaming)“ | ein Satz, ohne Fachbegriffe |
| Experte | Enterprise → „WLAN-Abstimmung“, Abschnitt „Roaming-Prüfung je WLAN“ | je WLAN die Router, jede Regel mit Ergebnis und betroffenen Routern |
| Selbstheilung | Ablauf „Client“ (G), Schritt „Roaming-Einstellungen“ | zusätzliche Empfehlung, siehe unten |

Beide Ansichten lesen `GET /api/openwrt_router/enterprise/wifi/tuning`, Feld `roaming`. Geprüft wird jedes WLAN, das zwei
oder mehr Router senden. Ausgeschaltete WLANs, Mesh- und Client-Verbindungen zählen nicht.

## Die Regeln

„Passt nicht“ heißt: Der Wechsel kann scheitern oder dauert lange. „Hinweis“ heißt: Es geht, aber es gibt etwas Besseres.

| Regel | Ergebnis | Wann |
|---|---|---|
| Schneller Wechsel überall an | passt nicht | 802.11r ist nur auf einem Teil der Stationen an |
| Mobility Domain | passt nicht | zwei verschiedene eingetragene Werte |
| Mobility Domain | Hinweis | auf einem Teil eingetragen, auf dem anderen leer (OpenWrt leitet sie dann aus dem WLAN-Namen ab) |
| Verschlüsselung | passt nicht | die Stationen nennen verschiedene Verschlüsselung |
| Schlüssel für den schnellen Wechsel | passt nicht | WPA3 (`sae`, `sae-mixed`) zusammen mit `ft_psk_generate_local '1'` |
| Weg des schnellen Wechsels | Hinweis | `ft_over_ds` ist auf den Stationen verschieden |
| Frist für die Neuanmeldung | Hinweis | `reassociation_deadline` ist verschieden eingetragen (ohne Eintrag gilt der Wert von OpenWrt und wird nicht verglichen) |
| Schutz der Verwaltungsdaten | Hinweis | `ieee80211w` ist verschieden eingetragen |
| Nachbarliste überall an | passt nicht | 802.11k ist nur auf einem Teil an |
| Wechselvorschläge überall an | passt nicht | `bss_transition` ist nur auf einem Teil an |
| Wechselvorschläge nur scheinbar an | Hinweis | gesetzt ist nur `ieee80211v`, das OpenWrt nicht kennt |
| Client-Steuerung | Hinweis | 802.11k oder v ist an, aber usteer antwortet auf einem Router des WLANs nicht |
| Das erste WPA | Hinweis | die Verschlüsselung lässt WPA von 2003 oder TKIP zu (`psk-mixed`, `psk`, `…+tkip`) |
| Schlüssel-Nachrichten | Hinweis | `wpa_disable_eapol_key_retries '1'`: bei schwachem Empfang scheitern Anmeldungen eher. Die Einstellung schützt Geräte, die seit 2017 kein Update gegen den KRACK-Angriff bekommen haben; wer sie ausschaltet, nimmt diesen Geräten den Schutz |
| Alte Schlüssellisten | Hinweis | von Hand eingetragene `r0kh`/`r1kh`, obwohl WPA2 die Schlüssel lokal erzeugt |

Sind 802.11r, k und v auf allen Stationen aus, steht dort „nicht eingerichtet“. Das ist kein Fehler: Für Netze mit fest
stehenden Geräten ist es oft die bessere Wahl. Ohne 802.11r werden die Regeln zu Schlüsseln nicht geprüft.

Meldet ein Router seine Einstellungen nicht (SSH-Weg), steht er unter „Einstellungen nicht lesbar“, und Regeln, die ihn
brauchen, sind „nicht lesbar“ statt „passt“.

## Woher die Daten kommen

Aus der WLAN-Konfiguration, die jede Abfrage ohnehin liest (`uci get wireless` oder `network.wireless status`). Es gibt
keinen zusätzlichen Aufruf. Gelesen werden nur Schalter und Wörter: an oder aus, die Verschlüsselungsart, die Mobility
Domain. Von den Schlüssellisten wird nur gemerkt, **dass** es sie gibt. Ihr Inhalt, das WLAN-Passwort und andere Schlüssel
werden nicht übernommen.

Der usteer-Stand ist der der Client-Stabilität.

## Selbstheilung

Der Ablauf „Client“ (G) hat den Schritt „Roaming-Einstellungen“. Passt bei dem Router des Vorfalls eine Regel nicht
(„passt nicht“ oder „Hinweis“, außer „Das erste WPA“, „Schlüssel-Nachrichten“ und „Alte Schlüssellisten“, die nichts zwischen
den Routern vergleichen), kommt zur bisherigen Empfehlung
„Roaming-Einstellungen dieses Routers an die der anderen angleichen“ dazu. Das gilt bei ständigem Wechsel, schwachem
Signal und unbekannter Ursache, nicht bei einer Ursache am Gerät oder einem ausgefallenen Access Point. Es bleibt eine
Empfehlung: Die Selbstheilung ändert keine WLAN-Einstellung.

## Grenzen

- Geprüft wird die **Konfiguration**, nicht, ob ein Gerät wirklich schnell wechselt. Das zeigt nur das Log des Routers
  während eines Wechsels.
- Die Mobility Domain ohne Eintrag wird nicht nachgerechnet, weil OpenWrt-Versionen sie verschieden ableiten.
- Ob jede Nachbarliste alle Stationen nennt, wird nicht gelesen.
- DAWN als Client-Steuerung wird nicht erkannt und zählt wie „keine“.
- Bandwechsel (2,4 gegen 5 GHz) am selben Router werden nicht bewertet.

## Datenschutz

Den WLAN-Namen sehen nur Administratoren. Andere Benutzer sehen „WLAN 1“, „WLAN 2“. Die Antwort nennt Router-Namen, keine
MAC, keine IP und keinen Schlüssel.

## Code

`roaming_check.py` (reine Logik), `api._roaming_settings` (was aus der Konfiguration gelesen wird),
`fleet.roaming_check_results` (sammelt die Router ein), `fleet.roaming_faults` (für die Selbstheilung),
`rf_views.RfTuningView` (Route), `frontend/topology/src/wifitune/` (`RoamingCheck` in `TuneView.tsx`, `roamLine` für
„Einfach“). Beispieldaten beim Entwickeln: `/?tune=auto`. Tests: `tests/test_roaming_check.py`, `tune.test.mjs`.
