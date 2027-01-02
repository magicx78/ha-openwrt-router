# Installation — OpenWrt Router Integration

## Voraussetzungen

**Home Assistant:** Version **2026.2.0** oder neuer.

**OpenWrt-Router** (19.07+, getestet bis 25.x) mit laufendem `rpcd` und `uhttpd`:

Eine normale OpenWrt-Installation mit Weboberfläche (LuCI) bringt alles Nötige mit. Dann kannst du
direkt mit der [Installation](#installation-über-den-marketplace-home-assistant-202611-und-neuer) weitermachen; der Startassistent
prüft den Router und zeigt die passenden Befehle, falls etwas fehlt. Von Hand geht es so:

**OpenWrt 24.10 und älter:**

```sh
opkg update && opkg install uhttpd uhttpd-mod-ubus rpcd rpcd-mod-file rpcd-mod-iwinfo rpcd-mod-luci rpcd-mod-rpcsys
```

**OpenWrt 25.12 und neuer:**

```sh
apk update && apk add uhttpd uhttpd-mod-ubus rpcd rpcd-mod-file rpcd-mod-iwinfo rpcd-mod-luci rpcd-mod-rpcsys
```

Anschließend für beide Versionen:

```sh
uci set rpcd.@rpcd[0].socket='/var/run/ubus/ubus.sock'
uci set rpcd.@rpcd[0].timeout=30
uci commit rpcd && service rpcd restart && service uhttpd restart
```

Die benötigte rpcd-ACL (`/usr/share/rpcd/acl.d/ha-openwrt-router.json`) kann die
Integration auf deinen Wunsch **selbst einrichten** (Auswahl „Rechte einrichten“ im
Startassistenten, meist ohne SSH) — Details zum Fallback in der [technischen Referenz](docs/REFERENZ.md#acl-fallback-support).

> Lieber mit Begleitung? In der README stehen [fertige Prompts](README.md#-mit-ki-hilfe-installieren),
> mit denen dich eine KI Schritt für Schritt durch die Installation führt.

## Installation über den Marketplace (Home Assistant 2026.11 und neuer)

HACS ist ab Home Assistant 2026.11 als Marketplace fest eingebaut. Du brauchst ein GitHub-Konto.

1. **Einstellungen → Marketplace** → oben rechts **„Add from link“**
2. `https://github.com/magicx78/ha-openwrt-router` eintragen → **„Add“**; fragt Home Assistant nach
   GitHub, der Anmeldung folgen
3. „OpenWrt Router" öffnen → **„Install“**
4. Neu starten, falls Home Assistant dazu auffordert

## Installation über HACS (Home Assistant 2026.10 und älter)

Die Integration ist (noch) nicht im HACS Default Store — Installation als Custom Repository:

1. HACS → rechts oben ⋮ → **Custom repositories**
2. Repository: `https://github.com/magicx78/ha-openwrt-router` · Typ: **Integration** → Add
3. HACS → „OpenWrt Router" suchen → **Download**
4. Home Assistant neu starten

Updates erscheinen danach im Marketplace oder in HACS, sobald ein neues Release getaggt ist. Das kann
dauern, weil beide in eigenen Abständen prüfen. Sofort geht es beim Eintrag „OpenWrt Router“ über ⋮ →
**Informationen aktualisieren**.

## Manuelle Installation

1. Aktuelles Release laden: https://github.com/magicx78/ha-openwrt-router/releases/latest
2. Ordner `custom_components/openwrt_router/` nach `<ha-config>/custom_components/` kopieren
3. Home Assistant neu starten

## Einrichtung

**Einstellungen → Geräte & Dienste → Integration hinzufügen → „OpenWrt Router"**

1. **„OpenWrt-Router mit Startassistent (empfohlen)“** wählen und die Adresse des Routers
   eingeben, zum Beispiel `192.168.1.1`. Port und Protokoll findet der Assistent selbst.
2. Mit Benutzer (üblicherweise `root`) und Passwort der Router-Oberfläche anmelden.
3. Ansehen, was funktioniert, und entscheiden: **Rechte einrichten** (empfohlen) oder
   **hinzufügen, ohne am Router etwas zu ändern**.

Alle Schritte und Meldungen erklärt der [Startassistent](docs/setup-guide.md). Wer Port, Protokoll
oder Zertifikatsprüfung selbst festlegen will, wählt „alle Angaben selbst eintragen“.

Steht der Router schon unter „Entdeckt“, geht es auch von dort. Das Fenster zeigt vor dem Passwort Ziel, Port und
[Art der Verbindung](docs/discovery.md#was-vor-dem-passwort-zu-sehen-ist).

Mehrere Router/APs: einfach weitere Einträge derselben Integration anlegen —
das Topology-Panel (Seitenleiste „Netzwerk") aggregiert alle automatisch.

## Fehlersuche

- **Debug-Logging:**
  ```yaml
  logger:
    logs:
      custom_components.openwrt_router: debug
  ```
- Meldungen beim Einrichten und was hilft: [Startassistent, „Wenn etwas nicht klappt“](docs/setup-guide.md#wenn-etwas-nicht-klappt)
- Anmeldung per SSH und was ohne sie fehlt: [Startassistent, „Anmeldung per SSH“](docs/setup-guide.md#anmeldung-per-ssh)
- Host-Schlüssel des Routers vergleichen und bestätigen: [Startassistent, „Host-Schlüssel bestätigen“](docs/setup-guide.md#host-schlüssel-bestätigen)
- Bekannte Einschränkungen: [PROGRESS.md](PROGRESS.md) § Bekannte Einschränkungen

---

*Hinweis: Die frühere Version dieser Datei beschrieb das Claude-Code-Entwicklungssetup —
jetzt unter [docs/CLAUDE_CODE_SETUP.md](docs/CLAUDE_CODE_SETUP.md).*
