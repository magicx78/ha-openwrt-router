# SSH Setup für ha-openwrt-router

> Historische Notiz vom 23. März 2026 zu einem einzelnen Router. Sie beschreibt nicht den heutigen Stand. Die SSH-Vorlage unten schaltet die
> Prüfung des Host-Schlüssels ab, bitte nicht übernehmen. Aktuell ist [Anmeldung per SSH](docs/setup-guide.md#anmeldung-per-ssh).

## Schnell-Verbindung

Nach der SSH-Key-Installation:

```bash
ssh openwrt
```

Das ist alles! Kein Passwort nötig.

---

## Was wurde eingerichtet

1. **SSH Key generiert**: `~/.ssh/openwrt_ed25519`
   - ED25519 Schlüssel (modern, sicher, schnell)
   - Öffentlicher Key: `~/.ssh/openwrt_ed25519.pub`

2. **Public Key zum Router kopiert**: `~/.ssh/authorized_keys`
   - Router akzeptiert SSH-Anmeldung mit Schlüssel
   - Kein Passwort bei Anmeldung nötig

3. **SSH Config aufgesetzt**: `~/.ssh/config`
   ```
   Host openwrt
       HostName 192.168.1.1
       User root
       IdentityFile ~/.ssh/openwrt_ed25519
       StrictHostKeyChecking no
       UserKnownHostsFile /dev/null
   ```

---

## Warum SSH Key Auth besser ist

| Aspekt | Passwort | SSH Key |
|--------|----------|---------|
| Sicherheit | ⚠️ Text-basiert | ✅ Kryptografisch |
| Automation | ✅ via asyncssh | ✅ Direkt |
| Passwort speichern | ⚠️ im HA-Config-Entry | ✅ Nicht nötig |
| Mehrere Geräte | ⚠️ Copy-Paste | ✅ Verbreitung einfach |

---

## Weitere SSH Kommandos

```bash
# Direkt Kommando ausführen
ssh openwrt "uptime"
ssh openwrt "ls -la /root"

# Interactive Shell
ssh openwrt

# Mit Port-Weiterleitung (falls nötig)
ssh -L 8080:localhost:80 openwrt

# SCP (Datei kopieren)
scp openwrt:/root/ha-wifi-control.sh ./
scp ./config.yml openwrt:/tmp/
```

---

## Falls SSH Key verloren geht

Wiederherstellen mit Passwort:

```bash
ssh root@192.168.1.1   # Router-Passwort eingeben, wenn PasswordAuth aktiv ist
```

Oder: Neuen Key generieren und wieder kopieren.

---

## Integration mit ha-openwrt-router

Die HA Integration nutzt **SSH Fallback** für:
- WiFi-Kontrolle (enable/disable SSID)
- System-Metriken (CPU, Memory, Uptime)
- WAN Status (RX/TX Bytes)
- Disk/tmpfs Statistiken

**Aktuell (ab v1.22.0):** Integration nutzt **pure-Python asyncssh** — kein `sshpass`
oder `ssh`-Binary auf dem HA-Host nötig. Auth automatisch: Passwort (aus dem Config-Entry)
zuerst, bei Ablehnung Fallback auf einen hinterlegten SSH-Key. Voraussetzung auf dem Router:
`dropbear` mit aktivem `PasswordAuth` (bei manchen Geräten zusätzlich `RootPasswordAuth`).

---

**Eingerichtet:** 2026-03-23
**Router:** 192.168.1.1 (Cudy WR3000 v1)
**Status:** ✅ SSH-Zugriff funktioniert
