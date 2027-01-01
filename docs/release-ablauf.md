# Wie ein Release entsteht

Ein Release entsteht von selbst, wenn auf `main` ein Stand mit einer neuen Versionsnummer liegt und
**alle Prüfungen genau dieses Stands** bestanden sind. Vorher nicht.

Bis Version 1.86.2 wartete das Release nur auf drei eigene Prüfungen (Tests mit Python 3.14, hassfest,
Panel). Die übrigen liefen daneben. So war v1.86.2 schon veröffentlicht, als der Lauf mit Python 3.13 noch
sechs Minuten brauchte. Er wurde grün, aber das Release hätte auch ein roter Lauf nicht mehr aufgehalten.

## Der Ablauf

`.github/workflows/release.yaml` startet bei jedem Push auf `main` (und auf Knopfdruck).

| Schritt | Was er tut | Wann |
|---|---|---|
| `scope` | Vergleicht mit dem letzten Release und fragt die neuesten Home-Assistant-Versionen ab. Daraus folgt, ob `vm` und `beta` nötig sind. | immer |
| `checks` | Alle Läufe aus `tests.yaml`: Python 3.13 und 3.14 mit ruff, die niedrigste unterstützte Home-Assistant-Version, SNMP-Untergrenze, Panel, Browser-Abläufe, KI-Zugang mit MCP | immer |
| `hassfest`, `hacs` | Prüfungen von Home Assistant und HACS | immer |
| `vm` | Die sieben Läufe auf echtem OpenWrt in der virtuellen Maschine | wenn sich seit dem letzten Release etwas geändert hat, das auf dem Router läuft |
| `beta` | Volle Tests gegen die Beta der nächsten Home-Assistant-Version | wenn es eine Beta gibt und sich Speicher oder Einrichten und Entladen geändert haben |
| `gate` | Liest alle Ergebnisse. Rot, sobald eine nötige Prüfung nicht „bestanden“ ist, und sagt, welche. | immer, auch nach einem Fehler |
| `release` | Legt Tag und Release an. Der einzige Schritt mit Schreibrecht. | nur nach grünem `gate`, nur auf `main` dieses Repos |

Die Prüfungen sind dieselben Dateien, die auch jeder Pull-Request durchläuft. Es gibt keine zweite Fassung
davon im Release-Ablauf, die auseinanderlaufen könnte.

## Die Regeln

Sie stehen als Programm in `scripts/release_gate.py`. Im Zweifel gibt es kein Release.

- **Nur „bestanden“ zählt.** Rot, abgebrochen, übersprungen, noch am Laufen oder fehlend: kein Release.
  „Übersprungen“ gilt allein bei `vm` und `beta`, und nur, wenn `scope` gesagt hat, dass sie nicht nötig sind.
- **Nicht ermittelt ist nicht „nicht nötig“.** Scheitert die Abfrage der Versionen oder der Vergleich mit
  dem letzten Release, ist `scope` rot und damit auch das Release. Gibt es wirklich keine Beta, steht im
  Lauf „Beta: nicht anwendbar“. Ein Beta-Erfolg wird nie erfunden.
- **Verglichen wird mit dem letzten Release,** nicht mit dem letzten Commit. Ein Commit, der nur die
  Versionsnummer anhebt, blendet eine Router-Änderung davor nicht aus.
- **Der Tag zeigt auf den geprüften Commit.** Das Release wird mit der Commit-ID angelegt, nie mit dem Namen
  `main`. `main` kann in der Zwischenzeit weitergewandert sein.
- **Ein älterer Lauf tritt zurück.** Liegt auf `main` schon ein neuerer Stand, veröffentlicht der ältere
  Lauf nichts. Das entscheidet der Lauf des neueren Stands, nach dessen eigenen Prüfungen.
- **Ein vorhandener Tag wird nie verschoben.** Zeigt er auf einen fremden Stand, ist der Lauf rot
  („Konflikt“). Zeigt er auf einen älteren Stand von `main`, ist das der Normalfall: keine neue Version.
- **Tag da, Release fehlt:** Nur wenn der Tag auf genau diesen Stand zeigt, wird das Release nachgetragen.
  Sonst steht eine Warnung im Lauf.
- **Immer nur ein Veröffentlichungsschritt zugleich.** Ein zweiter Lauf für denselben Stand findet das
  Release vor und tut nichts.
- **Pull-Requests, Forks, andere Zweige** erreichen den Schritt `release` nicht.

## Was wann nötig ist

| Prüfung | Regel | Ausnahme |
|---|---|---|
| OpenWrt-VM | Eine der Dateien aus `openwrt-vm.yaml` (Liste `VM_PATHS`) hat sich seit dem letzten Release geändert. | keine |
| Beta | Es gibt eine Beta, und ein geändertes Modul der Integration speichert Daten oder richtet Einträge ein oder entlädt sie (`__init__.py`, `store_guard.py`, Module mit `Store` oder `async_setup_entry`). | Gibt es keine Beta: nicht anwendbar. |
| KI-Zugang (MCP) | Immer. Der Lauf ist kurz. Er installiert die MCP-Bibliothek, die das installierte Home Assistant selbst verlangt, und prüft, dass der Test wirklich gelaufen ist und nicht übersprungen wurde. | keine |
| Niedrigste Version | Immer. Die Zahl kommt aus `hacs.json`. Der Lauf installiert genau diese Version und belegt sie vor den Tests. | keine |

Die Integration selbst bekommt durch den MCP-Lauf keine neue Abhängigkeit.

## Welche Home-Assistant-Versionen geprüft werden

| Lauf | Python | Home Assistant |
|---|---|---|
| `test (3.13)` | 3.13 | die letzte Version, die pip für Python 3.13 findet (Reihe 2026.2) |
| `ha-floor` | 3.13 | genau die Version aus `hacs.json` |
| `test (3.14)` | 3.14 | die neueste stabile Version. Ein Schritt prüft, dass es wirklich die neueste ist. |
| `beta` und `ha-compat.yaml` | 3.14 | die Beta, solange es eine gibt |

Die gemeinsamen Schritte für „genau diese Version installieren, belegen, testen, Namen prüfen“ stehen in
`.github/actions/ha-tests`. `ha-compat.yaml` legt bei einem Fehler zusätzlich ein Issue an; der
Release-Ablauf tut das nicht.

## Ohne Veröffentlichung ausprobieren

```bash
# Was würde der Veröffentlichungsschritt für den ausgecheckten Stand tun? Legt nichts an.
GITHUB_EVENT_NAME=push GITHUB_REF=refs/heads/main GITHUB_REPOSITORY=magicx78/ha-openwrt-router \
GITHUB_SHA=$(git rev-parse HEAD) CHECKED_SHA=$(git rev-parse HEAD) \
python3 scripts/release_gate.py publish --dry-run --release-exists no

# Welche zusätzlichen Prüfungen bräuchte ein Release dieses Stands?
HA_VERSIONS=$(python3 scripts/ha_versions.py) python3 scripts/release_gate.py scope
```

Die Entscheidungen sind in `tests/test_release_gate_q13.py` durchgespielt: gegen ein Wegwerf-Repository mit
eigenem „origin“ und einem nachgestellten `gh`, ohne Token, ohne Netz und ohne echten Tag.

## Grenzen

- Die Tests belegen die Entscheidungen und den Aufbau der Dateien. Wie GitHub die Läufe wirklich startet,
  zeigt erst ein echter Lauf. Der erste Push auf `main` mit diesem Ablauf sollte deshalb **keine neue
  Versionsnummer** tragen: Dann laufen alle Schritte, und `release` meldet nur „Keine neue Version“.
- Bei einem Push auf `main` laufen `tests.yaml`, `hassfest.yaml` und `hacs.yaml` zweimal: einmal für sich
  (davon hängt das Abzeichen in der README ab) und einmal als Teil des Release-Ablaufs.
- Schutzregeln für `main` (Pflichtprüfungen vor dem Zusammenführen) sind eine Einstellung des Repos und
  werden hier nicht gesetzt.
