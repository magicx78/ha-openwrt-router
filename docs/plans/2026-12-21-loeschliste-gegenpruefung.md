# Gegenprüfung Gruppe A der Löschliste vom 2026-12-21

- **Stand:** 2026-12-21, unabhängige Nachprüfung mit eigenem Skript, nur lesend. **Es wurde nichts gelöscht, nichts committet, nichts gepusht.**
- **Geprüfte Liste:** `docs/plans/2026-12-21-loeschliste-worktrees-branches.md`, Abschnitt 2 (171 Zeilen) und Abschnitt 5 (Befehlsblock).
- **Bezug:** `git fetch origin` (ohne `--prune`) ausgeführt; danach `origin/main` = `683c380` (v1.59.10). HEAD dieses Worktrees = `683c380`.
- **Werkzeuge:** Skript in der Scratchpad-Ablage (`check.py`), liest die Tabelle und den Befehlsblock aus der Liste und prüft jeden Eintrag neu mit `git rev-parse`, `git merge-base --is-ancestor <ref> origin/main`, `git cherry origin/main <ref>`, `git status --porcelain --ignored`, `/proc/*/cwd`, `find` (jüngste Datei), `git worktree list --porcelain`, `git for-each-ref` (Upstream), `git ls-remote --heads origin` und einer PR-Liste (`gh pr list --state all --limit 1000 --json number,headRefName,headRefOid,mergedAt,state,baseRefName`, 155 PRs, davon 0 offen).
- **Entscheidung:** PRs einmal gesammelt abgefragt statt 230-mal `gh pr list --head <name>`; gleiche Daten (Head-Branch, Head-Hash, Zustand), nach Namen gefiltert.

Legende Regel: (a) Vorfahre von `origin/main`; (b) `git cherry` ohne „+“; (c) gemergter PR mit Head-Hash = heutigem Branch-Hash.

## 1. Ergebnis

| Art | Einträge | bestätigt | NICHT bestätigt | unklar |
|---|---:|---:|---:|---:|
| Worktrees | 6 | 6 | 0 | 0 |
| lokale Branches | 98 | 98 | 0 | 0 |
| entfernte Branches | 132 | 132 | 0 | 0 |

Verifiziert:

- Die Liste hat genau 6 Worktrees, 98 lokale und 132 entfernte Branches, ohne Doppelte. Der Befehlsblock enthält genau dieselben 6 + 98 + 132 Namen (Mengenvergleich leer).
- Alle Hashes der Liste stimmen mit dem heutigen Stand überein (lokal per `rev-parse`, entfernt zusätzlich gegen GitHub per `git ls-remote`, 0 Abweichungen).
- 226 Branch-Einträge über Regel (a), 3 über (b) (`docs/switch-port-assignment-plan`, `origin/claude/ha-nightly-device-restart-9osgwg`, `origin/fix/v1-2-improvements`), 1 über (c) (`origin/claude/fix-router-port-config-VWIGh`).
- Kein offener PR (`gh pr list --state open` leer), also ist kein Eintrag ein offener PR-Head.
- Kein Name der Schutzliste steht in Gruppe A oder im Befehlsblock (Mengenvergleich gegen main, dev, claude/nostalgic-chaum-facc3e, fix/switch-edge, claude/topology-router-card-49c625, test/self-healing-abnahme, …-1.59.9, …-1.59.10, auch mit `origin/`-Präfix; Worktrees nostalgic-chaum-facc3e, topology-router-card-49c625, sh-abnahme-15910, sh-abnahme-1594).
- Lokal ≠ entfernt nur bei Nr. 33 `feature/switch-4-entities`: lokal `84d64e1`, entfernt `69a99a5`; beide einzeln Vorfahren von origin/main, `84d64e1` ist Vorfahre von `69a99a5`; PR #97 gemergt mit Head `69a99a5`. Alle anderen 58 Paare haben gleiche Hashes.
- Worktree-Zahl während der Prüfung: 40 (`git worktree list`), die Liste nennt 39. Neu ist `sh-abnahme-15910` mit `test/self-healing-abnahme-1.59.10` (wie angekündigt). Lokale Branches heute 133 statt 132 aus demselben Grund. Kein Einfluss auf Gruppe A.

## 2. Befund zum Befehlsblock der Liste (Abschnitt 5)

- Kein `-D`, kein `--force`, kein `-f`; nur `git worktree remove`, `git branch -d`, `git push origin --delete`. Die einzige `-D`-Erwähnung steht im Kommentar zur Zeile `docs/switch-port-assignment-plan`.
- Simulation von `git branch -d` (nicht ausgeführt): Vergleichsstand ist der Upstream, wenn er auflösbar ist, sonst HEAD (`683c380`); geprüft mit `merge-base --is-ancestor`.
  - **Scheitert nur bei `docs/switch-port-assignment-plan`** (Upstream `origin/main`, `aaa55b6` kein Vorfahre, nur inhaltsgleich). Den Hinweis des Autors bestätigt; **keine weiteren solchen Fälle**.
  - Vergleichsstand je lokalem Branch (verifiziert mit `git for-each-ref … %(upstream)`): 58 prüfen gegen ihren gleichnamigen `origin/…`-Branch, 2 gegen `origin/main` (Nr. 33 `feature/switch-4-entities`, Nr. 81), 38 gegen HEAD (34 ohne Upstream, 4 mit verschwundenem Upstream: Nr. 82–85). Alle außer Nr. 81 sind im jeweiligen Vergleichsstand enthalten.
  - Die 58 mit eigenem Upstream gelingen sicher nur, solange die lokalen Branches **vor** den entfernten gelöscht werden (Reihenfolge der Liste stimmt). Andernfalls fiele `-d` auf HEAD zurück, was bei HEAD = origin/main ebenfalls ginge.
  - 6 lokale Branches (Nr. 1–6) sind heute in den Gruppe-A-Worktrees ausgecheckt. `-d` gelingt nur, wenn vorher die Worktrees entfernt sind (Reihenfolge der Liste stimmt). Kein anderer Gruppe-A-Branch ist irgendwo ausgecheckt.
  - **Annahme:** Der Block muss aus einem Worktree laufen, dessen HEAD noch `683c380` (oder neuer auf main) ist. Commitet jemand vorher in `claude/nostalgic-chaum-facc3e`, ändert sich nichts, solange er auf main aufbaut.
- `git worktree remove` ohne `--force`: alle 6 Worktrees haben außer ignorierten Cache-Ordnern nichts (siehe unten); ignorierte Dateien blockieren das Entfernen nicht (**Annahme** nach Git-Doku: „clean“ = keine unversionierten und keine geänderten Dateien).

## 3. Worktrees

| # | Worktree | Urteil | `status --porcelain --ignored` | Prozesse (cwd) | jüngste Datei | Branch |
|---:|---|---|---|---|---|---|
| 1 | `.claude/worktrees/agent-a9e857c60edecd860` | bestätigt | nur ignoriert: `.ruff_cache/` | keine | 2026-12-05 09:36 tests/test_switch_port_devices_v1572.py | `fix/syslog-start-race` |
| 2 | `.claude/worktrees/agent-a8bfbb157262e1967` | bestätigt | nur ignoriert: `.ruff_cache/` | keine | 2026-12-04 21:55 custom_components/openwrt_router/api.py | `fix/wifi-not-permitted` |
| 3 | `.claude/worktrees/agent-af689e48f202a8333` | bestätigt | nur ignoriert: `.ruff_cache/` | keine | 2026-12-04 23:49 CLAUDE.md | `release/1.57.0` |
| 4 | `.claude/worktrees/release-1-59-6` | bestätigt | nur ignoriert: `.pytest_cache/`, `.ruff_cache/` | keine | 2026-12-07 18:49 .pytest_cache/v/cache/nodeids | `release/1.59.6` |
| 5 | `.claude/worktrees/release-1-59-7` | bestätigt | nur ignoriert: `.pytest_cache/`, `.ruff_cache/` | keine | 2026-12-07 21:06 .pytest_cache/v/cache/nodeids | `release/1.59.7` |
| 6 | `.claude/worktrees/release-1-59-8` | bestätigt | nur ignoriert: `.pytest_cache/`, `.ruff_cache/` | keine | 2026-12-07 21:45 .pytest_cache/v/cache/nodeids | `release/1.59.8` |

Kein Worktree ist gesperrt oder „prunable“. Keine `.clawd-hq/`-Ordner, keine unversionierten Dateien. Die jüngste Datei liegt in drei Fällen in `.pytest_cache` (2–4 Minuten nach der Angabe der Liste, die Cache-Ordner offenbar nicht mitzählte); alles vor dem 2026-12-08.

## 4. Lokale Branches

| # | Branch | Urteil | Beleg | `-d` gegen | `-d` geht? |
|---:|---|---|---|---|---|
| 1 | `fix/syslog-start-race` | bestätigt | `018a58f` – (a) Vorfahre von origin/main; gemergte PRs: #115 (Head 018a58f) | `origin/fix/syslog-start-race` | ja (erst nach Worktree-Entfernung, ausgecheckt) |
| 2 | `fix/wifi-not-permitted` | bestätigt | `188c60c` – (a) Vorfahre von origin/main; gemergte PRs: #111 (Head 188c60c) | `origin/fix/wifi-not-permitted` | ja (erst nach Worktree-Entfernung, ausgecheckt) |
| 3 | `release/1.57.0` | bestätigt | `2f1e72e` – (a) Vorfahre von origin/main; gemergte PRs: #113 (Head 2f1e72e) | `origin/release/1.57.0` | ja (erst nach Worktree-Entfernung, ausgecheckt) |
| 4 | `release/1.59.6` | bestätigt | `d1ebea8` – (a) Vorfahre von origin/main; gemergte PRs: #151 (Head d1ebea8) | `origin/release/1.59.6` | ja (erst nach Worktree-Entfernung, ausgecheckt) |
| 5 | `release/1.59.7` | bestätigt | `a5b0a04` – (a) Vorfahre von origin/main; gemergte PRs: #153 (Head a5b0a04) | `origin/release/1.59.7` | ja (erst nach Worktree-Entfernung, ausgecheckt) |
| 6 | `release/1.59.8` | bestätigt | `d4605fc` – (a) Vorfahre von origin/main; gemergte PRs: #155 (Head d4605fc) | `origin/release/1.59.8` | ja (erst nach Worktree-Entfernung, ausgecheckt) |
| 7 | `feature/discovery` | bestätigt | `e84e2c7` – (a) Vorfahre von origin/main; gemergte PRs: #106 (Head e84e2c7) | `origin/feature/discovery` | ja |
| 8 | `feature/master-router` | bestätigt | `7bc3eaa` – (a) Vorfahre von origin/main; gemergte PRs: #103 (Head 7bc3eaa) | `origin/feature/master-router` | ja |
| 9 | `feature/owl-brand-panel` | bestätigt | `aa620ea` – (a) Vorfahre von origin/main; gemergte PRs: #94 (Head aa620ea) | `origin/feature/owl-brand-panel` | ja |
| 10 | `feature/self-healing-b` | bestätigt | `e33ae8a` – (a) Vorfahre von origin/main; gemergte PRs: #75 (Head e33ae8a) | `origin/feature/self-healing-b` | ja |
| 11 | `feature/self-healing-c1` | bestätigt | `2923658` – (a) Vorfahre von origin/main; gemergte PRs: #78 (Head 2923658) | `origin/feature/self-healing-c1` | ja |
| 12 | `feature/self-healing-c2-c` | bestätigt | `839942b` – (a) Vorfahre von origin/main; gemergte PRs: #125 (Head 839942b) | `origin/feature/self-healing-c2-c` | ja |
| 13 | `feature/self-healing-c2-d1` | bestätigt | `c9205d9` – (a) Vorfahre von origin/main; gemergte PRs: #131 (Head c9205d9) | `origin/feature/self-healing-c2-d1` | ja |
| 14 | `feature/self-healing-c2-d2` | bestätigt | `ed26af5` – (a) Vorfahre von origin/main; gemergte PRs: #133 (Head ed26af5) | `origin/feature/self-healing-c2-d2` | ja |
| 15 | `feature/self-healing-c2-e` | bestätigt | `9edeb52` – (a) Vorfahre von origin/main; gemergte PRs: #134 (Head 9edeb52) | `origin/feature/self-healing-c2-e` | ja |
| 16 | `feature/self-healing-c2-g` | bestätigt | `b697957` – (a) Vorfahre von origin/main; gemergte PRs: #138 (Head b697957) | `origin/feature/self-healing-c2-g` | ja |
| 17 | `feature/self-healing-c2-i` | bestätigt | `4026594` – (a) Vorfahre von origin/main; gemergte PRs: #143 (Head 4026594) | `origin/feature/self-healing-c2-i` | ja |
| 18 | `feature/self-healing-c2-release-gate` | bestätigt | `0dde883` – (a) Vorfahre von origin/main; gemergte PRs: #135 (Head 0dde883) | `origin/feature/self-healing-c2-release-gate` | ja |
| 19 | `feature/self-healing-d` | bestätigt | `6dae633` – (a) Vorfahre von origin/main; gemergte PRs: #77 (Head 6dae633) | `origin/feature/self-healing-d` | ja |
| 20 | `feature/self-healing-e` | bestätigt | `6beff6e` – (a) Vorfahre von origin/main; gemergte PRs: #80 (Head 6beff6e) | `origin/feature/self-healing-e` | ja |
| 21 | `feature/self-healing-f` | bestätigt | `efd25f7` – (a) Vorfahre von origin/main; gemergte PRs: #79 (Head efd25f7) | `origin/feature/self-healing-f` | ja |
| 22 | `feature/self-healing-g` | bestätigt | `2ffa0fa` – (a) Vorfahre von origin/main; gemergte PRs: #82 (Head 2ffa0fa) | `origin/feature/self-healing-g` | ja |
| 23 | `feature/self-healing-h` | bestätigt | `fa9bf2d` – (a) Vorfahre von origin/main; gemergte PRs: #83 (Head fa9bf2d) | `origin/feature/self-healing-h` | ja |
| 24 | `feature/self-healing-i` | bestätigt | `2399bdf` – (a) Vorfahre von origin/main; gemergte PRs: #91 (Head 2399bdf) | `origin/feature/self-healing-i` | ja |
| 25 | `feature/self-healing-j` | bestätigt | `baab767` – (a) Vorfahre von origin/main; gemergte PRs: #84 (Head baab767) | `origin/feature/self-healing-j` | ja |
| 26 | `feature/self-healing-k1` | bestätigt | `a6361b2` – (a) Vorfahre von origin/main; gemergte PRs: #86 (Head a6361b2) | `origin/feature/self-healing-k1` | ja |
| 27 | `feature/self-healing-k2` | bestätigt | `7de210e` – (a) Vorfahre von origin/main; gemergte PRs: #85 (Head 7de210e) | `origin/feature/self-healing-k2` | ja |
| 28 | `feature/self-healing-x` | bestätigt | `4eb8d3b` – (a) Vorfahre von origin/main; gemergte PRs: #81 (Head 4eb8d3b) | `origin/feature/self-healing-x` | ja |
| 29 | `feature/switch-0-contract` | bestätigt | `121afeb` – (a) Vorfahre von origin/main; gemergte PRs: #88 (Head 121afeb) | `origin/feature/switch-0-contract` | ja |
| 30 | `feature/switch-1-snmp-client` | bestätigt | `012f155` – (a) Vorfahre von origin/main; gemergte PRs: #90 (Head 012f155) | `origin/feature/switch-1-snmp-client` | ja |
| 31 | `feature/switch-2-model` | bestätigt | `7c5044f` – (a) Vorfahre von origin/main; gemergte PRs: #95 (Head 7c5044f) | `origin/feature/switch-2-model` | ja |
| 32 | `feature/switch-3-config-flow` | bestätigt | `c6d1c18` – (a) Vorfahre von origin/main; gemergte PRs: #96 (Head c6d1c18) | `origin/feature/switch-3-config-flow` | ja |
| 33 | `feature/switch-4-entities` | bestätigt | `84d64e1` – (a) Vorfahre von origin/main; gemergte PRs: #97 (Head 69a99a5) | `origin/main` | ja |
| 34 | `feature/switch-5a-topology` | bestätigt | `c88d628` – (a) Vorfahre von origin/main; gemergte PRs: #92 (Head c88d628) | `origin/feature/switch-5a-topology` | ja |
| 35 | `feature/switch-5b-topology-wiring` | bestätigt | `a929fff` – (a) Vorfahre von origin/main; gemergte PRs: #98 (Head a929fff) | `origin/feature/switch-5b-topology-wiring` | ja |
| 36 | `feature/switch-6-panel` | bestätigt | `69fed5e` – (a) Vorfahre von origin/main; gemergte PRs: #99 (Head 69fed5e) | `origin/feature/switch-6-panel` | ja |
| 37 | `feature/switch-port-assignment` | bestätigt | `e7e4f23` – (a) Vorfahre von origin/main; gemergte PRs: #112 (Head e7e4f23) | `origin/feature/switch-port-assignment` | ja |
| 38 | `feature/switch-warnings` | bestätigt | `f977dcc` – (a) Vorfahre von origin/main; gemergte PRs: #101 (Head f977dcc) | `origin/feature/switch-warnings` | ja |
| 39 | `feature/time-machine-d` | bestätigt | `bb3dea2` – (a) Vorfahre von origin/main; gemergte PRs: #71 (Head bb3dea2) | `origin/feature/time-machine-d` | ja |
| 40 | `feature/topology-router-card` | bestätigt | `998c462` – (a) Vorfahre von origin/main; gemergte PRs: #126 (Head 998c462) | `origin/feature/topology-router-card` | ja |
| 41 | `fix/fdb-unordered-walk` | bestätigt | `d2c2e38` – (a) Vorfahre von origin/main; gemergte PRs: #114 (Head d2c2e38) | `origin/fix/fdb-unordered-walk` | ja |
| 42 | `fix/heal-disabled-neighbour` | bestätigt | `00ff8b8` – (a) Vorfahre von origin/main; gemergte PRs: #146 (Head 00ff8b8) | `origin/fix/heal-disabled-neighbour` | ja |
| 43 | `fix/rf-store-followup` | bestätigt | `d75c4e6` – (a) Vorfahre von origin/main; gemergte PRs: #76 (Head d75c4e6) | `origin/fix/rf-store-followup` | ja |
| 44 | `fix/rf-store-over-size` | bestätigt | `ff1a780` – (a) Vorfahre von origin/main; gemergte PRs: #74 (Head ff1a780) | `origin/fix/rf-store-over-size` | ja |
| 45 | `fix/router-card-ports` | bestätigt | `202ff57` – (a) Vorfahre von origin/main; gemergte PRs: #130 (Head 202ff57) | `origin/fix/router-card-ports` | ja |
| 46 | `fix/security-dns-rules` | bestätigt | `2a705c1` – (a) Vorfahre von origin/main; gemergte PRs: #117 (Head 2a705c1) | `origin/fix/security-dns-rules` | ja |
| 47 | `fix/self-healing-l1-texts` | bestätigt | `92c63b7` – (a) Vorfahre von origin/main; gemergte PRs: #89 (Head 92c63b7) | `origin/fix/self-healing-l1-texts` | ja |
| 48 | `fix/self-healing-tab-p3` | bestätigt | `897f70c` – (a) Vorfahre von origin/main; gemergte PRs: #87 (Head 897f70c) | `origin/fix/self-healing-tab-p3` | ja |
| 49 | `fix/tm-clock-jump` | bestätigt | `27f4be2` – (a) Vorfahre von origin/main; gemergte PRs: #72 (Head 27f4be2) | `origin/fix/tm-clock-jump` | ja |
| 50 | `fix/tm-compare-display` | bestätigt | `b552d8d` – (a) Vorfahre von origin/main; gemergte PRs: #73 (Head b552d8d) | `origin/fix/tm-compare-display` | ja |
| 51 | `fix/topology-uplinks-ui-1592` | bestätigt | `c54296c` – (a) Vorfahre von origin/main; gemergte PRs: #136 (Head c54296c) | `origin/fix/topology-uplinks-ui-1592` | ja |
| 52 | `release/1.53.0` | bestätigt | `d9b7124` – (a) Vorfahre von origin/main; gemergte PRs: #93 (Head d9b7124) | `origin/release/1.53.0` | ja |
| 53 | `release/1.54.0` | bestätigt | `993dfc0` – (a) Vorfahre von origin/main; gemergte PRs: #100 (Head 993dfc0) | `origin/release/1.54.0` | ja |
| 54 | `release/1.58.2` | bestätigt | `307a5ad` – (a) Vorfahre von origin/main; gemergte PRs: #123 (Head 307a5ad) | `origin/release/1.58.2` | ja |
| 55 | `release/1.59.0` | bestätigt | `c72370c` – (a) Vorfahre von origin/main; gemergte PRs: #127 (Head c72370c) | `origin/release/1.59.0` | ja |
| 56 | `release/1.59.1` | bestätigt | `b5acfc7` – (a) Vorfahre von origin/main; gemergte PRs: #132 (Head b5acfc7) | `origin/release/1.59.1` | ja |
| 57 | `release/1.59.2` | bestätigt | `b848382` – (a) Vorfahre von origin/main; gemergte PRs: #137 (Head b848382) | `origin/release/1.59.2` | ja |
| 58 | `release/1.59.3` | bestätigt | `629c4d4` – (a) Vorfahre von origin/main; gemergte PRs: #142 (Head 629c4d4) | `origin/release/1.59.3` | ja |
| 59 | `release/1.59.4` | bestätigt | `616b34f` – (a) Vorfahre von origin/main; gemergte PRs: #145 (Head 616b34f) | `origin/release/1.59.4` | ja |
| 60 | `claude/abnahme-ap3-lauf2-4f60af` | bestätigt | `8d56fff` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 61 | `claude/busy-darwin-d5ca10` | bestätigt | `8d56fff` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 62 | `claude/feature-discovery-44e285` | bestätigt | `49c0ef4` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 63 | `claude/fix-panel-mobile-overflow-d2ecb8` | bestätigt | `16451f7` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 64 | `claude/fix-selfhealing-preflight-texts-6d4818` | bestätigt | `92bdf85` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 65 | `claude/fix-ui-mobile-switch-ports-2af8af` | bestätigt | `26739e3` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 66 | `claude/fix-wifi-mesh-switch-c3922e` | bestätigt | `16451f7` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 67 | `claude/llm-connector-v1-1b05c9` | bestätigt | `fac9af8` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 68 | `claude/ni-place-ap5-ap6-add862` | bestätigt | `8d56fff` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 69 | `claude/ni-topology-real-net-3a32ad` | bestätigt | `fac9af8` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 70 | `claude/office-setup-vergleich-zustand-a85474` | bestätigt | `69a99a5` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 71 | `claude/panel-device-svg-5283c9` | bestätigt | `810654e` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 72 | `claude/relaxed-saha-13c81c` | bestätigt | `543a51d` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 73 | `claude/release-1-58-2-8d971d` | bestätigt | `cc0904a` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 74 | `claude/self-healing-c2-a-api-3e74dd` | bestätigt | `cc0904a` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 75 | `claude/self-healing-c2-b-store-cbb74a` | bestätigt | `16451f7` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 76 | `claude/self-healing-c2-c-facts-37b453` | bestätigt | `16451f7` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 77 | `claude/self-healing-c2-f-audit-631d5e` | bestätigt | `4750af7` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 78 | `claude/shared-test-env-790c31` | bestätigt | `893abc0` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 79 | `claude/ui-browser-check-ee8814` | bestätigt | `16451f7` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 80 | `claude/vergleich-zustand-widerspruch-b2e2e0` | bestätigt | `06da693` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 81 | `docs/switch-port-assignment-plan` | bestätigt | `aaa55b6` – (b) git cherry ohne „+“ (1 „-“) | `origin/main` | **nein** |
| 82 | `fix/net-engine-device-registry` | bestätigt | `abb6198` – (a) Vorfahre von origin/main; gemergte PRs: #105 (Head 7f3c261) | `HEAD` | ja |
| 83 | `fix/test-ha-2026-12` | bestätigt | `0d7ce78` – (a) Vorfahre von origin/main; gemergte PRs: #110 (Head 0d7ce78) | `HEAD` | ja |
| 84 | `refactor/device-lookup-helper` | bestätigt | `ea73f63` – (a) Vorfahre von origin/main; gemergte PRs: #108 (Head ea73f63) | `HEAD` | ja |
| 85 | `release/1.56.0` | bestätigt | `ed4a238` – (a) Vorfahre von origin/main; gemergte PRs: #109 (Head ed4a238) | `HEAD` | ja |
| 86 | `worktree-agent-a4c166711f08551ee` | bestätigt | `d2cdc3d` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 87 | `worktree-agent-a8bfbb157262e1967` | bestätigt | `df865a5` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 88 | `worktree-agent-a8d8d0e8c2454bf79` | bestätigt | `49c0ef4` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 89 | `worktree-agent-a9e857c60edecd860` | bestätigt | `26739e3` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 90 | `worktree-agent-abb97ea4bdf8d2491` | bestätigt | `5a220ab` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 91 | `worktree-agent-acb0934b75d31969c` | bestätigt | `df865a5` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 92 | `worktree-agent-ad5723fe11600fdf4` | bestätigt | `810654e` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 93 | `worktree-agent-adf521c51cf04ee4c` | bestätigt | `df865a5` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 94 | `worktree-agent-adf59b20cef78f0ec` | bestätigt | `810654e` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 95 | `worktree-agent-ae50ffb6ca94a9a22` | bestätigt | `8dc7350` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 96 | `worktree-agent-af689e48f202a8333` | bestätigt | `168fe7e` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 97 | `worktree-agent-af689e8e3b250b8e2` | bestätigt | `c92d343` – (a) Vorfahre von origin/main | `HEAD` | ja |
| 98 | `worktree-agent-af8fb191c7213ce2b` | bestätigt | `2e72593` – (a) Vorfahre von origin/main | `HEAD` | ja |

## 5. Entfernte Branches

| # | Branch | Urteil | Beleg | GitHub-Hash (`ls-remote`) |
|---:|---|---|---|---|
| 1 | `origin/fix/syslog-start-race` | bestätigt | `018a58f` – (a) Vorfahre von origin/main; gemergte PRs: #115 (Head 018a58f) | `018a58f` |
| 2 | `origin/fix/wifi-not-permitted` | bestätigt | `188c60c` – (a) Vorfahre von origin/main; gemergte PRs: #111 (Head 188c60c) | `188c60c` |
| 3 | `origin/release/1.57.0` | bestätigt | `2f1e72e` – (a) Vorfahre von origin/main; gemergte PRs: #113 (Head 2f1e72e) | `2f1e72e` |
| 4 | `origin/release/1.59.6` | bestätigt | `d1ebea8` – (a) Vorfahre von origin/main; gemergte PRs: #151 (Head d1ebea8) | `d1ebea8` |
| 5 | `origin/release/1.59.7` | bestätigt | `a5b0a04` – (a) Vorfahre von origin/main; gemergte PRs: #153 (Head a5b0a04) | `a5b0a04` |
| 6 | `origin/release/1.59.8` | bestätigt | `d4605fc` – (a) Vorfahre von origin/main; gemergte PRs: #155 (Head d4605fc) | `d4605fc` |
| 7 | `origin/feature/discovery` | bestätigt | `e84e2c7` – (a) Vorfahre von origin/main; gemergte PRs: #106 (Head e84e2c7) | `e84e2c7` |
| 8 | `origin/feature/master-router` | bestätigt | `7bc3eaa` – (a) Vorfahre von origin/main; gemergte PRs: #103 (Head 7bc3eaa) | `7bc3eaa` |
| 9 | `origin/feature/owl-brand-panel` | bestätigt | `aa620ea` – (a) Vorfahre von origin/main; gemergte PRs: #94 (Head aa620ea) | `aa620ea` |
| 10 | `origin/feature/self-healing-b` | bestätigt | `e33ae8a` – (a) Vorfahre von origin/main; gemergte PRs: #75 (Head e33ae8a) | `e33ae8a` |
| 11 | `origin/feature/self-healing-c1` | bestätigt | `2923658` – (a) Vorfahre von origin/main; gemergte PRs: #78 (Head 2923658) | `2923658` |
| 12 | `origin/feature/self-healing-c2-c` | bestätigt | `839942b` – (a) Vorfahre von origin/main; gemergte PRs: #125 (Head 839942b) | `839942b` |
| 13 | `origin/feature/self-healing-c2-d1` | bestätigt | `c9205d9` – (a) Vorfahre von origin/main; gemergte PRs: #131 (Head c9205d9) | `c9205d9` |
| 14 | `origin/feature/self-healing-c2-d2` | bestätigt | `ed26af5` – (a) Vorfahre von origin/main; gemergte PRs: #133 (Head ed26af5) | `ed26af5` |
| 15 | `origin/feature/self-healing-c2-e` | bestätigt | `9edeb52` – (a) Vorfahre von origin/main; gemergte PRs: #134 (Head 9edeb52) | `9edeb52` |
| 16 | `origin/feature/self-healing-c2-g` | bestätigt | `b697957` – (a) Vorfahre von origin/main; gemergte PRs: #138 (Head b697957) | `b697957` |
| 17 | `origin/feature/self-healing-c2-i` | bestätigt | `4026594` – (a) Vorfahre von origin/main; gemergte PRs: #143 (Head 4026594) | `4026594` |
| 18 | `origin/feature/self-healing-c2-release-gate` | bestätigt | `0dde883` – (a) Vorfahre von origin/main; gemergte PRs: #135 (Head 0dde883) | `0dde883` |
| 19 | `origin/feature/self-healing-d` | bestätigt | `6dae633` – (a) Vorfahre von origin/main; gemergte PRs: #77 (Head 6dae633) | `6dae633` |
| 20 | `origin/feature/self-healing-e` | bestätigt | `6beff6e` – (a) Vorfahre von origin/main; gemergte PRs: #80 (Head 6beff6e) | `6beff6e` |
| 21 | `origin/feature/self-healing-f` | bestätigt | `efd25f7` – (a) Vorfahre von origin/main; gemergte PRs: #79 (Head efd25f7) | `efd25f7` |
| 22 | `origin/feature/self-healing-g` | bestätigt | `2ffa0fa` – (a) Vorfahre von origin/main; gemergte PRs: #82 (Head 2ffa0fa) | `2ffa0fa` |
| 23 | `origin/feature/self-healing-h` | bestätigt | `fa9bf2d` – (a) Vorfahre von origin/main; gemergte PRs: #83 (Head fa9bf2d) | `fa9bf2d` |
| 24 | `origin/feature/self-healing-i` | bestätigt | `2399bdf` – (a) Vorfahre von origin/main; gemergte PRs: #91 (Head 2399bdf) | `2399bdf` |
| 25 | `origin/feature/self-healing-j` | bestätigt | `baab767` – (a) Vorfahre von origin/main; gemergte PRs: #84 (Head baab767) | `baab767` |
| 26 | `origin/feature/self-healing-k1` | bestätigt | `a6361b2` – (a) Vorfahre von origin/main; gemergte PRs: #86 (Head a6361b2) | `a6361b2` |
| 27 | `origin/feature/self-healing-k2` | bestätigt | `7de210e` – (a) Vorfahre von origin/main; gemergte PRs: #85 (Head 7de210e) | `7de210e` |
| 28 | `origin/feature/self-healing-x` | bestätigt | `4eb8d3b` – (a) Vorfahre von origin/main; gemergte PRs: #81 (Head 4eb8d3b) | `4eb8d3b` |
| 29 | `origin/feature/switch-0-contract` | bestätigt | `121afeb` – (a) Vorfahre von origin/main; gemergte PRs: #88 (Head 121afeb) | `121afeb` |
| 30 | `origin/feature/switch-1-snmp-client` | bestätigt | `012f155` – (a) Vorfahre von origin/main; gemergte PRs: #90 (Head 012f155) | `012f155` |
| 31 | `origin/feature/switch-2-model` | bestätigt | `7c5044f` – (a) Vorfahre von origin/main; gemergte PRs: #95 (Head 7c5044f) | `7c5044f` |
| 32 | `origin/feature/switch-3-config-flow` | bestätigt | `c6d1c18` – (a) Vorfahre von origin/main; gemergte PRs: #96 (Head c6d1c18) | `c6d1c18` |
| 33 | `origin/feature/switch-4-entities` | bestätigt | `69a99a5` – (a) Vorfahre von origin/main; gemergte PRs: #97 (Head 69a99a5) | `69a99a5` |
| 34 | `origin/feature/switch-5a-topology` | bestätigt | `c88d628` – (a) Vorfahre von origin/main; gemergte PRs: #92 (Head c88d628) | `c88d628` |
| 35 | `origin/feature/switch-5b-topology-wiring` | bestätigt | `a929fff` – (a) Vorfahre von origin/main; gemergte PRs: #98 (Head a929fff) | `a929fff` |
| 36 | `origin/feature/switch-6-panel` | bestätigt | `69fed5e` – (a) Vorfahre von origin/main; gemergte PRs: #99 (Head 69fed5e) | `69fed5e` |
| 37 | `origin/feature/switch-port-assignment` | bestätigt | `e7e4f23` – (a) Vorfahre von origin/main; gemergte PRs: #112 (Head e7e4f23) | `e7e4f23` |
| 38 | `origin/feature/switch-warnings` | bestätigt | `f977dcc` – (a) Vorfahre von origin/main; gemergte PRs: #101 (Head f977dcc) | `f977dcc` |
| 39 | `origin/feature/time-machine-d` | bestätigt | `bb3dea2` – (a) Vorfahre von origin/main; gemergte PRs: #71 (Head bb3dea2) | `bb3dea2` |
| 40 | `origin/feature/topology-router-card` | bestätigt | `998c462` – (a) Vorfahre von origin/main; gemergte PRs: #126 (Head 998c462) | `998c462` |
| 41 | `origin/fix/fdb-unordered-walk` | bestätigt | `d2c2e38` – (a) Vorfahre von origin/main; gemergte PRs: #114 (Head d2c2e38) | `d2c2e38` |
| 42 | `origin/fix/heal-disabled-neighbour` | bestätigt | `00ff8b8` – (a) Vorfahre von origin/main; gemergte PRs: #146 (Head 00ff8b8) | `00ff8b8` |
| 43 | `origin/fix/rf-store-followup` | bestätigt | `d75c4e6` – (a) Vorfahre von origin/main; gemergte PRs: #76 (Head d75c4e6) | `d75c4e6` |
| 44 | `origin/fix/rf-store-over-size` | bestätigt | `ff1a780` – (a) Vorfahre von origin/main; gemergte PRs: #74 (Head ff1a780) | `ff1a780` |
| 45 | `origin/fix/router-card-ports` | bestätigt | `202ff57` – (a) Vorfahre von origin/main; gemergte PRs: #130 (Head 202ff57) | `202ff57` |
| 46 | `origin/fix/security-dns-rules` | bestätigt | `2a705c1` – (a) Vorfahre von origin/main; gemergte PRs: #117 (Head 2a705c1) | `2a705c1` |
| 47 | `origin/fix/self-healing-l1-texts` | bestätigt | `92c63b7` – (a) Vorfahre von origin/main; gemergte PRs: #89 (Head 92c63b7) | `92c63b7` |
| 48 | `origin/fix/self-healing-tab-p3` | bestätigt | `897f70c` – (a) Vorfahre von origin/main; gemergte PRs: #87 (Head 897f70c) | `897f70c` |
| 49 | `origin/fix/tm-clock-jump` | bestätigt | `27f4be2` – (a) Vorfahre von origin/main; gemergte PRs: #72 (Head 27f4be2) | `27f4be2` |
| 50 | `origin/fix/tm-compare-display` | bestätigt | `b552d8d` – (a) Vorfahre von origin/main; gemergte PRs: #73 (Head b552d8d) | `b552d8d` |
| 51 | `origin/fix/topology-uplinks-ui-1592` | bestätigt | `c54296c` – (a) Vorfahre von origin/main; gemergte PRs: #136 (Head c54296c) | `c54296c` |
| 52 | `origin/release/1.53.0` | bestätigt | `d9b7124` – (a) Vorfahre von origin/main; gemergte PRs: #93 (Head d9b7124) | `d9b7124` |
| 53 | `origin/release/1.54.0` | bestätigt | `993dfc0` – (a) Vorfahre von origin/main; gemergte PRs: #100 (Head 993dfc0) | `993dfc0` |
| 54 | `origin/release/1.58.2` | bestätigt | `307a5ad` – (a) Vorfahre von origin/main; gemergte PRs: #123 (Head 307a5ad) | `307a5ad` |
| 55 | `origin/release/1.59.0` | bestätigt | `c72370c` – (a) Vorfahre von origin/main; gemergte PRs: #127 (Head c72370c) | `c72370c` |
| 56 | `origin/release/1.59.1` | bestätigt | `b5acfc7` – (a) Vorfahre von origin/main; gemergte PRs: #132 (Head b5acfc7) | `b5acfc7` |
| 57 | `origin/release/1.59.2` | bestätigt | `b848382` – (a) Vorfahre von origin/main; gemergte PRs: #137 (Head b848382) | `b848382` |
| 58 | `origin/release/1.59.3` | bestätigt | `629c4d4` – (a) Vorfahre von origin/main; gemergte PRs: #142 (Head 629c4d4) | `629c4d4` |
| 59 | `origin/release/1.59.4` | bestätigt | `616b34f` – (a) Vorfahre von origin/main; gemergte PRs: #145 (Head 616b34f) | `616b34f` |
| 99 | `origin/claude/check-progress-r2pNv` | bestätigt | `67fe248` – (a) Vorfahre von origin/main | `67fe248` |
| 100 | `origin/claude/client-stability-f9a22b` | bestätigt | `70b57b9` – (a) Vorfahre von origin/main; gemergte PRs: #50 (Head 70b57b9) | `70b57b9` |
| 101 | `origin/claude/config-manager-d9fdac` | bestätigt | `6fe1adc` – (a) Vorfahre von origin/main; gemergte PRs: #57 (Head 6fe1adc) | `6fe1adc` |
| 102 | `origin/claude/enterprise-core-49ade2` | bestätigt | `fa6dd1a` – (a) Vorfahre von origin/main; gemergte PRs: #55 (Head fa6dd1a) | `fa6dd1a` |
| 103 | `origin/claude/fix-router-port-config-VWIGh` | bestätigt | `85429fb` – (c) gemergter PR #2 mit Head = Branch-Hash; gemergte PRs: #2 (Head 85429fb); `diff origin/main...` : 7 files changed, 435 insertions(+), 213 deletions(-) | `85429fb` |
| 104 | `origin/claude/ha-nightly-device-restart-9osgwg` | bestätigt | `30b6a52` – (b) git cherry ohne „+“ (1 „-“); gemergte PRs: #16 (Head 30b6a52) | `30b6a52` |
| 105 | `origin/claude/net-diagnostics-f989ed` | bestätigt | `0291622` – (a) Vorfahre von origin/main; gemergte PRs: #61 (Head 0291622) | `0291622` |
| 106 | `origin/claude/openwrt-rpcd-acl-perms-wweazq` | bestätigt | `412494e` – (a) Vorfahre von origin/main; gemergte PRs: #15 (Head 412494e) | `412494e` |
| 107 | `origin/claude/realtime-rca-50c39c` | bestätigt | `f7499a1` – (a) Vorfahre von origin/main; gemergte PRs: #49 (Head f7499a1) | `f7499a1` |
| 108 | `origin/claude/security-center-6fdcdd` | bestätigt | `983521e` – (a) Vorfahre von origin/main; gemergte PRs: #58 (Head 983521e) | `983521e` |
| 109 | `origin/claude/traffic-analytics-d7ae50` | bestätigt | `058ca7f` – (a) Vorfahre von origin/main; gemergte PRs: #64 (Head 058ca7f) | `058ca7f` |
| 110 | `origin/claude/wifi-rf-48d270` | bestätigt | `b752cb4` – (a) Vorfahre von origin/main; gemergte PRs: #63 (Head b752cb4) | `b752cb4` |
| 111 | `origin/docs/post-1.39.0-checks` | bestätigt | `b337180` – (a) Vorfahre von origin/main; gemergte PRs: #46 (Head b337180) | `b337180` |
| 112 | `origin/feature/asyncssh-transport` | bestätigt | `0790af2` – (a) Vorfahre von origin/main; gemergte PRs: #9 (Head 0790af2) | `0790af2` |
| 113 | `origin/feature/channel-plan` | bestätigt | `d1e1db5` – (a) Vorfahre von origin/main; gemergte PRs: #24 (Head d1e1db5) | `d1e1db5` |
| 114 | `origin/feature/client-stability` | bestätigt | `92d7ade` – (a) Vorfahre von origin/main; gemergte PRs: #28 (Head 92d7ade) | `92d7ade` |
| 115 | `origin/feature/client-stability-panel-1.43` | bestätigt | `863c70d` – (a) Vorfahre von origin/main; gemergte PRs: #51 (Head 863c70d) | `863c70d` |
| 116 | `origin/feature/dfs-events` | bestätigt | `281dad6` – (a) Vorfahre von origin/main; gemergte PRs: #26 (Head 281dad6) | `281dad6` |
| 117 | `origin/feature/dhcp-health` | bestätigt | `0b15f90` – (a) Vorfahre von origin/main; gemergte PRs: #27 (Head 0b15f90) | `0b15f90` |
| 118 | `origin/feature/extended-wifi-sensors-option` | bestätigt | `83533be` – (a) Vorfahre von origin/main; gemergte PRs: #22 (Head 83533be) | `83533be` |
| 119 | `origin/feature/fleet-outage-repairs` | bestätigt | `46759cf` – (a) Vorfahre von origin/main; gemergte PRs: #20 (Head 46759cf) | `46759cf` |
| 120 | `origin/feature/lldp-topology` | bestätigt | `d85aba5` – (a) Vorfahre von origin/main; gemergte PRs: #14 (Head d85aba5) | `d85aba5` |
| 121 | `origin/feature/log-ingest` | bestätigt | `d8369b3` – (a) Vorfahre von origin/main; gemergte PRs: #25 (Head d8369b3) | `d8369b3` |
| 122 | `origin/feature/mesh-topology-visualization` | bestätigt | `6a5294e` – (a) Vorfahre von origin/main | `6a5294e` |
| 123 | `origin/feature/network-intelligence` | bestätigt | `688ce5b` – (a) Vorfahre von origin/main; gemergte PRs: #48 (Head 688ce5b) | `688ce5b` |
| 124 | `origin/feature/ram-pressure-repairs` | bestätigt | `ae7e0a9` – (a) Vorfahre von origin/main; gemergte PRs: #23 (Head ae7e0a9) | `ae7e0a9` |
| 125 | `origin/feature/random-mac` | bestätigt | `57ac9a1` – (a) Vorfahre von origin/main; gemergte PRs: #29 (Head 57ac9a1) | `57ac9a1` |
| 126 | `origin/feature/remove-switch-fritzbox` | bestätigt | `6d6111d` – (a) Vorfahre von origin/main; gemergte PRs: #13 (Head 6d6111d) | `6d6111d` |
| 127 | `origin/feature/time-machine` | bestätigt | `72b87e7` – (a) Vorfahre von origin/main; gemergte PRs: #69 (Head 72b87e7) | `72b87e7` |
| 128 | `origin/feature/time-machine-b` | bestätigt | `045b02b` – (a) Vorfahre von origin/main; gemergte PRs: #70 (Head 045b02b) | `045b02b` |
| 129 | `origin/feature/topology-a12-followups` | bestätigt | `d6d789f` – (a) Vorfahre von origin/main; gemergte PRs: #47 (Head d6d789f) | `d6d789f` |
| 130 | `origin/feature/topology-card` | bestätigt | `9e9d605` – (a) Vorfahre von origin/main; gemergte PRs: #5 (Head 9e9d605) | `9e9d605` |
| 131 | `origin/feature/v1.14.0-port-footer` | bestätigt | `3cbd2d1` – (a) Vorfahre von origin/main | `3cbd2d1` |
| 132 | `origin/fix/acl-paths-and-wireless-cap` | bestätigt | `5a512e7` – (a) Vorfahre von origin/main; gemergte PRs: #10 (Head 5a512e7) | `5a512e7` |
| 133 | `origin/fix/acl-v7-cpu-per-core` | bestätigt | `6d9aa96` – (a) Vorfahre von origin/main; gemergte PRs: #34 (Head 6d9aa96) | `6d9aa96` |
| 134 | `origin/fix/acl-v8` | bestätigt | `8e3e40f` – (a) Vorfahre von origin/main; gemergte PRs: #41 (Head 8e3e40f) | `8e3e40f` |
| 135 | `origin/fix/audit-ring-quota` | bestätigt | `fc32b28` – (a) Vorfahre von origin/main | `fc32b28` |
| 136 | `origin/fix/auth-errors` | bestätigt | `e301aa8` – (a) Vorfahre von origin/main; gemergte PRs: #38 (Head e301aa8) | `e301aa8` |
| 137 | `origin/fix/band-detect-and-reload` | bestätigt | `7cd50c9` – (a) Vorfahre von origin/main; gemergte PRs: #30 (Head 7cd50c9) | `7cd50c9` |
| 138 | `origin/fix/checklist-acl-deploy-feedback` | bestätigt | `8fc5354` – (a) Vorfahre von origin/main; gemergte PRs: #7 (Head 8fc5354) | `8fc5354` |
| 139 | `origin/fix/client-stability-panel-1.43.1` | bestätigt | `ca631ac` – (a) Vorfahre von origin/main; gemergte PRs: #52 (Head ca631ac) | `ca631ac` |
| 140 | `origin/fix/code-review-2026-08-15` | bestätigt | `1405d86` – (a) Vorfahre von origin/main | `1405d86` |
| 141 | `origin/fix/config-manager-partial` | bestätigt | `b344a71` – (a) Vorfahre von origin/main; gemergte PRs: #59 (Head b344a71) | `b344a71` |
| 142 | `origin/fix/diag-dispatcher-thread` | bestätigt | `e93adc7` – (a) Vorfahre von origin/main; gemergte PRs: #62 (Head e93adc7) | `e93adc7` |
| 143 | `origin/fix/diagnostics-redaction` | bestätigt | `abc68a9` – (a) Vorfahre von origin/main; gemergte PRs: #44 (Head abc68a9) | `abc68a9` |
| 144 | `origin/fix/enterprise-core-followup` | bestätigt | `957f5a1` – (a) Vorfahre von origin/main; gemergte PRs: #56 (Head 957f5a1) | `957f5a1` |
| 145 | `origin/fix/enterprise-followups` | bestätigt | `a1961f3` – (a) Vorfahre von origin/main; gemergte PRs: #65 (Head a1961f3) | `a1961f3` |
| 146 | `origin/fix/fdb-port-map` | bestätigt | `0960c9a` – (a) Vorfahre von origin/main; gemergte PRs: #42 (Head 0960c9a) | `0960c9a` |
| 147 | `origin/fix/flaky-scale-budget` | bestätigt | `ac3d80a` – (a) Vorfahre von origin/main; gemergte PRs: #54 (Head ac3d80a) | `ac3d80a` |
| 148 | `origin/fix/ha-2026-8-modernization` | bestätigt | `d19cc97` – (a) Vorfahre von origin/main; gemergte PRs: #6 (Head d19cc97) | `d19cc97` |
| 149 | `origin/fix/hostapd-iface-cache` | bestätigt | `d8c021d` – (a) Vorfahre von origin/main; gemergte PRs: #39 (Head d8c021d) | `d8c021d` |
| 150 | `origin/fix/legacy-sensor-migration-once` | bestätigt | `992e86f` – (a) Vorfahre von origin/main; gemergte PRs: #19 (Head 992e86f) | `992e86f` |
| 151 | `origin/fix/lldp-chain-orientation` | bestätigt | `2b3bb9d` – (a) Vorfahre von origin/main; gemergte PRs: #17 (Head 2b3bb9d) | `2b3bb9d` |
| 152 | `origin/fix/panel-browser-check` | bestätigt | `3a3f27b` – (a) Vorfahre von origin/main; gemergte PRs: #67 (Head 3a3f27b) | `3a3f27b` |
| 153 | `origin/fix/panel-footer-traffic-names` | bestätigt | `c145f06` – (a) Vorfahre von origin/main; gemergte PRs: #32 (Head c145f06) | `c145f06` |
| 154 | `origin/fix/panel-phone-nav` | bestätigt | `922d638` – (a) Vorfahre von origin/main; gemergte PRs: #53 (Head 922d638) | `922d638` |
| 155 | `origin/fix/post-1.37-findings` | bestätigt | `0f8985f` – (a) Vorfahre von origin/main; gemergte PRs: #33 (Head 0f8985f) | `0f8985f` |
| 156 | `origin/fix/rpcd-rc-list-leak` | bestätigt | `699c989` – (a) Vorfahre von origin/main; gemergte PRs: #21 (Head 699c989) | `699c989` |
| 157 | `origin/fix/security-center-coverage` | bestätigt | `c8e2d5e` – (a) Vorfahre von origin/main; gemergte PRs: #60 (Head c8e2d5e) | `c8e2d5e` |
| 158 | `origin/fix/small-leftovers` | bestätigt | `cf56b75` – (a) Vorfahre von origin/main; gemergte PRs: #68 (Head cf56b75) | `cf56b75` |
| 159 | `origin/fix/ssh-polling` | bestätigt | `0e4f9c5` – (a) Vorfahre von origin/main; gemergte PRs: #37 (Head 0e4f9c5) | `0e4f9c5` |
| 160 | `origin/fix/ssh-wifi-band` | bestätigt | `86a6d17` – (a) Vorfahre von origin/main; gemergte PRs: #31 (Head 86a6d17) | `86a6d17` |
| 161 | `origin/fix/topology-lldp-chain` | bestätigt | `69d3ed9` – (a) Vorfahre von origin/main; gemergte PRs: #40 (Head 69d3ed9) | `69d3ed9` |
| 162 | `origin/fix/traffic-review` | bestätigt | `58fc247` – (a) Vorfahre von origin/main | `58fc247` |
| 163 | `origin/fix/traffic-wan-device` | bestätigt | `89bce7c` – (a) Vorfahre von origin/main | `89bce7c` |
| 164 | `origin/fix/v1-2-improvements` | bestätigt | `e01fe0f` – (b) git cherry ohne „+“ (1 „-“); gemergte PRs: #1 (Head 20f9723) | `e01fe0f` |
| 165 | `origin/fix/vlan-map-and-fleet-identity` | bestätigt | `56fbf13` – (a) Vorfahre von origin/main; gemergte PRs: #18 (Head 56fbf13) | `56fbf13` |
| 166 | `origin/fix/wan-detect` | bestätigt | `6a2c1d6` – (a) Vorfahre von origin/main; gemergte PRs: #43 (Head 6a2c1d6) | `6a2c1d6` |
| 167 | `origin/fix/wan-sensors-panel-release` | bestätigt | `8af85ee` – (a) Vorfahre von origin/main; gemergte PRs: #36 (Head 8af85ee) | `8af85ee` |
| 168 | `origin/fix/wifi-switch-ids` | bestätigt | `5c340b6` – (a) Vorfahre von origin/main; gemergte PRs: #66 (Head 5c340b6) | `5c340b6` |
| 169 | `origin/fix/wireless-channel-ssh-fallback` | bestätigt | `1e75914` – (a) Vorfahre von origin/main; gemergte PRs: #35 (Head 1e75914) | `1e75914` |
| 170 | `origin/gui` | bestätigt | `f1c278f` – (a) Vorfahre von origin/main | `f1c278f` |
| 171 | `origin/release/1.39.0` | bestätigt | `9d3b7f4` – (a) Vorfahre von origin/main; gemergte PRs: #45 (Head 9d3b7f4) | `9d3b7f4` |

Zum (c)-Fall Nr. 103 `origin/claude/fix-router-port-config-VWIGh`: PR #2 am 2026-04-28 per Squash gemergt (Merge-Commit `4023ccb` hat einen Elternteil und liegt in origin/main), Head `85429fb` = heutiger Branch-Hash. `git diff origin/main...<ref> --stat`: 7 Dateien, +435/−213 (CHANGELOG, config_flow.py, const.py, manifest.json, strings.json, translations/en.json, tests/test_config_flow.py) – das ist der Inhalt von v1.16.0, nichts nach dem Merge.

Zu Nr. 164 `origin/fix/v1-2-improvements`: PR #1 wurde mit älterem Head `20f9723` gemergt, Regel (c) greift also nicht; bestätigt wird über (b) (`git cherry` nur „-“).

## 6. Befehlsblock nur mit bestätigten Einträgen

> **Nicht ausgeführt. Erst nach Freigabe durch den Inhaber.** Aus einem Worktree mit HEAD auf `origin/main` ausführen (z. B. `.claude/worktrees/nostalgic-chaum-facc3e`). Reihenfolge einhalten: Worktrees, lokale, entfernte Branches.
> **Entscheidung:** `docs/switch-port-assignment-plan` ist inhaltlich bestätigt (Regel b), steht aber nicht im `-d`-Block, weil `-d` scheitert und `-D` eine eigene Freigabe braucht. Er steht unten auskommentiert.

```bash
# 1) Worktrees (6)
git worktree remove ~/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/agent-a9e857c60edecd860
git worktree remove ~/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/agent-a8bfbb157262e1967
git worktree remove ~/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/agent-af689e48f202a8333
git worktree remove ~/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/release-1-59-6
git worktree remove ~/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/release-1-59-7
git worktree remove ~/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/release-1-59-8

# 2) lokale Branches (97)
git branch -d claude/abnahme-ap3-lauf2-4f60af
git branch -d claude/busy-darwin-d5ca10
git branch -d claude/feature-discovery-44e285
git branch -d claude/fix-panel-mobile-overflow-d2ecb8
git branch -d claude/fix-selfhealing-preflight-texts-6d4818
git branch -d claude/fix-ui-mobile-switch-ports-2af8af
git branch -d claude/fix-wifi-mesh-switch-c3922e
git branch -d claude/llm-connector-v1-1b05c9
git branch -d claude/ni-place-ap5-ap6-add862
git branch -d claude/ni-topology-real-net-3a32ad
git branch -d claude/office-setup-vergleich-zustand-a85474
git branch -d claude/panel-device-svg-5283c9
git branch -d claude/relaxed-saha-13c81c
git branch -d claude/release-1-58-2-8d971d
git branch -d claude/self-healing-c2-a-api-3e74dd
git branch -d claude/self-healing-c2-b-store-cbb74a
git branch -d claude/self-healing-c2-c-facts-37b453
git branch -d claude/self-healing-c2-f-audit-631d5e
git branch -d claude/shared-test-env-790c31
git branch -d claude/ui-browser-check-ee8814
git branch -d claude/vergleich-zustand-widerspruch-b2e2e0
git branch -d feature/discovery
git branch -d feature/master-router
git branch -d feature/owl-brand-panel
git branch -d feature/self-healing-b
git branch -d feature/self-healing-c1
git branch -d feature/self-healing-c2-c
git branch -d feature/self-healing-c2-d1
git branch -d feature/self-healing-c2-d2
git branch -d feature/self-healing-c2-e
git branch -d feature/self-healing-c2-g
git branch -d feature/self-healing-c2-i
git branch -d feature/self-healing-c2-release-gate
git branch -d feature/self-healing-d
git branch -d feature/self-healing-e
git branch -d feature/self-healing-f
git branch -d feature/self-healing-g
git branch -d feature/self-healing-h
git branch -d feature/self-healing-i
git branch -d feature/self-healing-j
git branch -d feature/self-healing-k1
git branch -d feature/self-healing-k2
git branch -d feature/self-healing-x
git branch -d feature/switch-0-contract
git branch -d feature/switch-1-snmp-client
git branch -d feature/switch-2-model
git branch -d feature/switch-3-config-flow
git branch -d feature/switch-4-entities
git branch -d feature/switch-5a-topology
git branch -d feature/switch-5b-topology-wiring
git branch -d feature/switch-6-panel
git branch -d feature/switch-port-assignment
git branch -d feature/switch-warnings
git branch -d feature/time-machine-d
git branch -d feature/topology-router-card
git branch -d fix/fdb-unordered-walk
git branch -d fix/heal-disabled-neighbour
git branch -d fix/net-engine-device-registry
git branch -d fix/rf-store-followup
git branch -d fix/rf-store-over-size
git branch -d fix/router-card-ports
git branch -d fix/security-dns-rules
git branch -d fix/self-healing-l1-texts
git branch -d fix/self-healing-tab-p3
git branch -d fix/syslog-start-race
git branch -d fix/test-ha-2026-12
git branch -d fix/tm-clock-jump
git branch -d fix/tm-compare-display
git branch -d fix/topology-uplinks-ui-1592
git branch -d fix/wifi-not-permitted
git branch -d refactor/device-lookup-helper
git branch -d release/1.53.0
git branch -d release/1.54.0
git branch -d release/1.56.0
git branch -d release/1.57.0
git branch -d release/1.58.2
git branch -d release/1.59.0
git branch -d release/1.59.1
git branch -d release/1.59.2
git branch -d release/1.59.3
git branch -d release/1.59.4
git branch -d release/1.59.6
git branch -d release/1.59.7
git branch -d release/1.59.8
git branch -d worktree-agent-a4c166711f08551ee
git branch -d worktree-agent-a8bfbb157262e1967
git branch -d worktree-agent-a8d8d0e8c2454bf79
git branch -d worktree-agent-a9e857c60edecd860
git branch -d worktree-agent-abb97ea4bdf8d2491
git branch -d worktree-agent-acb0934b75d31969c
git branch -d worktree-agent-ad5723fe11600fdf4
git branch -d worktree-agent-adf521c51cf04ee4c
git branch -d worktree-agent-adf59b20cef78f0ec
git branch -d worktree-agent-ae50ffb6ca94a9a22
git branch -d worktree-agent-af689e48f202a8333
git branch -d worktree-agent-af689e8e3b250b8e2
git branch -d worktree-agent-af8fb191c7213ce2b
# gesondert freizugeben, inhaltsgleich in origin/main, -d scheitert:
# git branch -D docs/switch-port-assignment-plan

# 3) entfernte Branches auf GitHub (132)
git push origin --delete claude/check-progress-r2pNv
git push origin --delete claude/client-stability-f9a22b
git push origin --delete claude/config-manager-d9fdac
git push origin --delete claude/enterprise-core-49ade2
git push origin --delete claude/fix-router-port-config-VWIGh
git push origin --delete claude/ha-nightly-device-restart-9osgwg
git push origin --delete claude/net-diagnostics-f989ed
git push origin --delete claude/openwrt-rpcd-acl-perms-wweazq
git push origin --delete claude/realtime-rca-50c39c
git push origin --delete claude/security-center-6fdcdd
git push origin --delete claude/traffic-analytics-d7ae50
git push origin --delete claude/wifi-rf-48d270
git push origin --delete docs/post-1.39.0-checks
git push origin --delete feature/asyncssh-transport
git push origin --delete feature/channel-plan
git push origin --delete feature/client-stability
git push origin --delete feature/client-stability-panel-1.43
git push origin --delete feature/dfs-events
git push origin --delete feature/dhcp-health
git push origin --delete feature/discovery
git push origin --delete feature/extended-wifi-sensors-option
git push origin --delete feature/fleet-outage-repairs
git push origin --delete feature/lldp-topology
git push origin --delete feature/log-ingest
git push origin --delete feature/master-router
git push origin --delete feature/mesh-topology-visualization
git push origin --delete feature/network-intelligence
git push origin --delete feature/owl-brand-panel
git push origin --delete feature/ram-pressure-repairs
git push origin --delete feature/random-mac
git push origin --delete feature/remove-switch-fritzbox
git push origin --delete feature/self-healing-b
git push origin --delete feature/self-healing-c1
git push origin --delete feature/self-healing-c2-c
git push origin --delete feature/self-healing-c2-d1
git push origin --delete feature/self-healing-c2-d2
git push origin --delete feature/self-healing-c2-e
git push origin --delete feature/self-healing-c2-g
git push origin --delete feature/self-healing-c2-i
git push origin --delete feature/self-healing-c2-release-gate
git push origin --delete feature/self-healing-d
git push origin --delete feature/self-healing-e
git push origin --delete feature/self-healing-f
git push origin --delete feature/self-healing-g
git push origin --delete feature/self-healing-h
git push origin --delete feature/self-healing-i
git push origin --delete feature/self-healing-j
git push origin --delete feature/self-healing-k1
git push origin --delete feature/self-healing-k2
git push origin --delete feature/self-healing-x
git push origin --delete feature/switch-0-contract
git push origin --delete feature/switch-1-snmp-client
git push origin --delete feature/switch-2-model
git push origin --delete feature/switch-3-config-flow
git push origin --delete feature/switch-4-entities
git push origin --delete feature/switch-5a-topology
git push origin --delete feature/switch-5b-topology-wiring
git push origin --delete feature/switch-6-panel
git push origin --delete feature/switch-port-assignment
git push origin --delete feature/switch-warnings
git push origin --delete feature/time-machine
git push origin --delete feature/time-machine-b
git push origin --delete feature/time-machine-d
git push origin --delete feature/topology-a12-followups
git push origin --delete feature/topology-card
git push origin --delete feature/topology-router-card
git push origin --delete feature/v1.14.0-port-footer
git push origin --delete fix/acl-paths-and-wireless-cap
git push origin --delete fix/acl-v7-cpu-per-core
git push origin --delete fix/acl-v8
git push origin --delete fix/audit-ring-quota
git push origin --delete fix/auth-errors
git push origin --delete fix/band-detect-and-reload
git push origin --delete fix/checklist-acl-deploy-feedback
git push origin --delete fix/client-stability-panel-1.43.1
git push origin --delete fix/code-review-2026-08-15
git push origin --delete fix/config-manager-partial
git push origin --delete fix/diag-dispatcher-thread
git push origin --delete fix/diagnostics-redaction
git push origin --delete fix/enterprise-core-followup
git push origin --delete fix/enterprise-followups
git push origin --delete fix/fdb-port-map
git push origin --delete fix/fdb-unordered-walk
git push origin --delete fix/flaky-scale-budget
git push origin --delete fix/ha-2026-8-modernization
git push origin --delete fix/heal-disabled-neighbour
git push origin --delete fix/hostapd-iface-cache
git push origin --delete fix/legacy-sensor-migration-once
git push origin --delete fix/lldp-chain-orientation
git push origin --delete fix/panel-browser-check
git push origin --delete fix/panel-footer-traffic-names
git push origin --delete fix/panel-phone-nav
git push origin --delete fix/post-1.37-findings
git push origin --delete fix/rf-store-followup
git push origin --delete fix/rf-store-over-size
git push origin --delete fix/router-card-ports
git push origin --delete fix/rpcd-rc-list-leak
git push origin --delete fix/security-center-coverage
git push origin --delete fix/security-dns-rules
git push origin --delete fix/self-healing-l1-texts
git push origin --delete fix/self-healing-tab-p3
git push origin --delete fix/small-leftovers
git push origin --delete fix/ssh-polling
git push origin --delete fix/ssh-wifi-band
git push origin --delete fix/syslog-start-race
git push origin --delete fix/tm-clock-jump
git push origin --delete fix/tm-compare-display
git push origin --delete fix/topology-lldp-chain
git push origin --delete fix/topology-uplinks-ui-1592
git push origin --delete fix/traffic-review
git push origin --delete fix/traffic-wan-device
git push origin --delete fix/v1-2-improvements
git push origin --delete fix/vlan-map-and-fleet-identity
git push origin --delete fix/wan-detect
git push origin --delete fix/wan-sensors-panel-release
git push origin --delete fix/wifi-not-permitted
git push origin --delete fix/wifi-switch-ids
git push origin --delete fix/wireless-channel-ssh-fallback
git push origin --delete gui
git push origin --delete release/1.39.0
git push origin --delete release/1.53.0
git push origin --delete release/1.54.0
git push origin --delete release/1.57.0
git push origin --delete release/1.58.2
git push origin --delete release/1.59.0
git push origin --delete release/1.59.1
git push origin --delete release/1.59.2
git push origin --delete release/1.59.3
git push origin --delete release/1.59.4
git push origin --delete release/1.59.6
git push origin --delete release/1.59.7
git push origin --delete release/1.59.8
```

## 7. Nicht geprüft

- Offene Dateien (`lsof`) und Editor-Fenster in den Worktrees; nur `/proc/*/cwd`.
- Ob eine Clawd-HQ- oder Orca-Sitzung einen der 6 Worktrees noch kennt.
- Branch-Schutzregeln auf GitHub für die 132 entfernten Branches.
- Inhalt der gemergten PRs über die Hash-Gleichheit hinaus (außer `--stat` beim (c)-Fall).
- Kein Befehl wurde ausgeführt, auch nicht probeweise.

## 8. Ausgeführt am 2026-12-21

Freigabe des Inhabers (vom Master wörtlich weitergegeben): Antwort „Erst alle gegenprüfen“ – „Ein zweiter Prüfer kontrolliert alle 171 Einträge; gelöscht wird danach nur, was zweimal bestätigt ist.“ Ausgeführt wurde genau der Block aus Abschnitt 6, ohne `-D` und ohne `--force`.

- Vorher erneut geprüft (gleiches Skript, nach `git fetch origin`): alle 235 Einträge mit unverändertem Hash und weiter bestätigt, kein offener PR, HEAD = origin/main = `683c380`.
- Rückweg und Rohdaten: `~/archiv/ha-openwrt-router/branch-loeschung-2026-12-21/RUECKWEG.md` (dazu `for-each-ref-vorher.txt`, `ls-remote-heads-vorher.txt`, `ls-remote-tags-vorher.txt`, `worktree-list-vorher.txt`, `schutz-vorher.txt`).
- `git worktree remove`: 6 von 6 entfernt. `git branch -d`: 97 von 97 gelöscht. `git push origin --delete` in 7 Paketen (≤ 20): 132 von 132 gelöscht, kein Fehler.
- Zahlen vorher → nachher: Worktrees 17 → 11, lokale Branches 133 → 36, entfernte Branches auf GitHub 161 → 29, `git ls-remote --tags origin` 153 → 153 (Inhalt identisch).
- Schutzliste unverändert (Hash vorher = nachher): main, origin/main, origin/dev, claude/nostalgic-chaum-facc3e, fix/switch-edge (lokal + origin), claude/topology-router-card-49c625 (lokal + origin), test/self-healing-abnahme (lokal + origin), test/self-healing-abnahme-1.59.9, test/self-healing-abnahme-1.59.10. Worktree `sh-abnahme-15910` nicht angefasst.
- Stehen geblieben wie vorgesehen: `docs/switch-port-assignment-plan` (`aaa55b6`).

## 9. Nachtrag 2026-12-21 (2)

Freigaben des Inhabers (vom Master wörtlich weitergegeben): „Erst gegenprüfen, dann entfernen“ (Worktree `sh-abnahme-1594`, erzwungen, Branch bleibt) und „Löschen mit Rückweg“ (vier Alt-Branches).

**Worktree `sh-abnahme-1594` – Prüfung bestanden, entfernt (`git worktree remove --force`).**

- Index und Arbeitsdateien = `a324f88` (`diff --cached --quiet a324f88`, `diff --quiet a324f88`, `diff --quiet`: alle leer). Nicht versioniert nur `.pytest_cache/`, `.ruff_cache/` (Caches, nicht gesichert); kein `.clawd-hq/`, kein `.claude/`. Kein Prozess, nicht gesperrt, jüngste Datei 2026-12-06 19:47.
- `a324f88` liegt auf keinem Branch und Tag. Gleiche Patch-ID wie `2a9df3d` (`286388b8…`), aber **`2a9df3d` ist ebenfalls auf keinem Branch** – das wich von der Behauptung des ersten Prüfers ab. Nachgeprüft stattdessen: Die +/−-Zeilen von `a324f88` für seine 8 Dateien sind zeichengleich mit denen von `6645584` (auf `test/self-healing-abnahme`) für dieselben 8 Dateien; `6645584` ändert zusätzlich 2 Topologie-Tests. Basis von `a324f88` ist `e8a171f` = Tag `v1.59.4`. Nichts Eigenes ging verloren.
- Sicherungen: `~/archiv/ha-openwrt-router/clawd-hq-verlauf-2026-12-21/sh-abnahme-1594/` (`index-gegen-a324f88.patch` und `arbeitsdateien-gegen-index.patch`, beide leer; `a324f88-abnahme-patch.mbox` per `git format-patch`). `a324f88` mit vollem Hash in der Rückweg-Datei.
- Branch `test/self-healing-abnahme` unverändert `aeb2095` (lokal und GitHub).

**Vier Alt-Branches – gelöscht.** Kein offener PR, kein Worktree. Inhalt nur alter Plan-Status-Kopf bzw. Versionssprung:

| Branch | Hash | Art | Befund |
|---|---|---|---|
| `docs/master-router-plan` | `f458b5c` | nur lokal (`-D`) | Plan-Datei in main weiterentwickelt; Branch-Seite hat nur den alten Entwurfs-Kopf (5 Zeilen) |
| `docs/switch-port-assignment-plan` | `aaa55b6` | nur lokal (`-D`) | inhaltsgleich (`cherry` „-“); Branch-Seite hat nur den alten Entwurfs-Kopf |
| `claude/fix-ha-crash-sDHem` | `496311a` | nur GitHub | einziger Commit: `manifest.json` 1.15.0 → 1.15.1 (Tag `v1.15.1` hat dieselbe Version) |
| `feature/topology-ha-test` | `eb9098a` | nur GitHub | 3 von 4 Commits inhaltsgleich; `adee405` nur Versionssprung 1.10.0 (CHANGELOG, PROGRESS, manifest, je 1–2 Zeilen) |

Bundles (`origin/main..<ref>`, mit `git bundle verify` geprüft) und Wiederherstellungsbefehle: `~/archiv/ha-openwrt-router/branch-loeschung-2026-12-21/` und dortige `RUECKWEG.md`, Abschnitte „Nachtrag: Worktree sh-abnahme-1594“ und „Nachtrag: vier Alt-Branches“.

Zahlen vorher → nachher: Worktrees 11 → 10, lokale Branches 36 → 34, Branches auf GitHub 29 → 27, Tags auf origin 153 → 153 (Inhalt identisch). Schutzliste unverändert; Worktrees `sh-abnahme-15910`, `nostalgic-chaum-facc3e`, `topology-router-card-49c625` vorhanden.
