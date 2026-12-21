# Löschliste: überholte Worktrees und Branches

- **Stand:** 2026-12-21, erstellt vom Spezialisten, nur lesend. **Es wurde nichts gelöscht.**
- **Bezug:** `origin/main` = `683c380` = Tag `v1.59.10` (nach `git fetch origin`, ohne `--prune`).
- **Freigabe:** steht aus. Der Inhaber gibt Gruppe A (ganz oder teilweise) frei.

Legende: **verifiziert** = mit Befehl geprüft. **Annahme** = nicht direkt prüfbar. **Entscheidung** = vom Spezialisten selbst getroffen.

## 1. Zusammenfassung in Zahlen

| | gesamt | A gefahrlos | B erst ansehen | C behalten |
|---|---:|---:|---:|---:|
| Worktrees | 39 | 6 | 29 | 4 |
| lokale Branches | 132 | 98 | 28 | 6 |
| entfernte Branches (`origin/*`, ohne `origin/HEAD`) | 161 | 132 | 24 | 5 |

Verifiziert:

- 208 Branch-Namen insgesamt: 85 lokal und entfernt, 47 nur lokal, 76 nur entfernt.
- Nur sechs Branch-Spitzen haben Commits mit „+“ in `git cherry origin/main`: die zwei Abnahme-Branches, `docs/master-router-plan`, `origin/claude/fix-ha-crash-sDHem`, `origin/claude/fix-router-port-config-VWIGh`, `origin/feature/topology-ha-test`.
- Alle anderen Branches sind Vorfahren von `origin/main` oder (vier Stück) inhaltsgleich (`git cherry` nur „-“).
- Es gibt keine offenen PRs (`gh pr list --state open` leer) und keine Stash-Einträge (`git stash list` leer).
- 32 Worktrees sind nicht sauber. 30 davon haben nur `?? .clawd-hq/` (Sitzungsverlauf von Clawd HQ). Dazu `sh-abnahme-1594` (75 vorgemerkte Dateien) und der Haupt-Checkout.
- Kein Prozess hat sein Arbeitsverzeichnis in einem der Worktrees, außer im aktuellen Worktree `nostalgic-chaum-facc3e` (diese Sitzung). Geprüft über `/proc/*/cwd`; offene Dateien (`lsof`) wurden nicht geprüft.

**Entscheidung:** `.clawd-hq/` zählt als ungespeicherte Änderung. Grund: `git worktree remove` ohne `--force` lehnt solche Worktrees ab, und die Verlaufsdateien gingen verloren. Diese Worktrees stehen deshalb in Gruppe B1, ihre Branches mit ihnen (ein ausgecheckter Branch lässt sich nicht löschen).

## 2. Gruppe A „gefahrlos löschbar“

Kriterium: `git cherry origin/main <branch>` ohne „+“ (oder Vorfahre von `origin/main`) bzw. „+“ mit gemergtem PR. Hängt ein Worktree daran, ist `git status --porcelain` leer und kein Prozess nutzt ihn. Kein Eintrag hat eine Dateiänderung in den letzten 7 Tagen.

| # | Worktree | lokaler Branch | entfernter Branch | Beleg |
|---:|---|---|---|---|
| 1 | `.claude/worktrees/agent-a9e857c60edecd860` – sauber, letzte Änderung 2026-12-05 09:36, kein Prozess | `fix/syslog-start-race` (018a58f) | `origin/fix/syslog-start-race` | Vorfahre von origin/main; PR #115 gemergt; Spitze 2026-12-05 |
| 2 | `.claude/worktrees/agent-a8bfbb157262e1967` – sauber, letzte Änderung 2026-12-04 21:55, kein Prozess | `fix/wifi-not-permitted` (188c60c) | `origin/fix/wifi-not-permitted` | Vorfahre von origin/main; PR #111 gemergt; Spitze 2026-12-04 |
| 3 | `.claude/worktrees/agent-af689e48f202a8333` – sauber, letzte Änderung 2026-12-04 23:49, kein Prozess | `release/1.57.0` (2f1e72e) | `origin/release/1.57.0` | Vorfahre von origin/main; PR #113 gemergt; Spitze 2026-12-04 |
| 4 | `.claude/worktrees/release-1-59-6` – sauber, letzte Änderung 2026-12-07 18:46, kein Prozess | `release/1.59.6` (d1ebea8) | `origin/release/1.59.6` | Vorfahre von origin/main; PR #151 gemergt; Spitze 2026-12-07 |
| 5 | `.claude/worktrees/release-1-59-7` – sauber, letzte Änderung 2026-12-07 21:02, kein Prozess | `release/1.59.7` (a5b0a04) | `origin/release/1.59.7` | Vorfahre von origin/main; PR #153 gemergt; Spitze 2026-12-07 |
| 6 | `.claude/worktrees/release-1-59-8` – sauber, letzte Änderung 2026-12-07 21:42, kein Prozess | `release/1.59.8` (d4605fc) | `origin/release/1.59.8` | Vorfahre von origin/main; PR #155 gemergt; Spitze 2026-12-08 |
| 7 | – | `feature/discovery` (e84e2c7) | `origin/feature/discovery` | Vorfahre von origin/main; PR #106 gemergt; Spitze 2026-12-02 |
| 8 | – | `feature/master-router` (7bc3eaa) | `origin/feature/master-router` | Vorfahre von origin/main; PR #103 gemergt; Spitze 2026-12-02 |
| 9 | – | `feature/owl-brand-panel` (aa620ea) | `origin/feature/owl-brand-panel` | Vorfahre von origin/main; PR #94 gemergt; Spitze 2026-11-30 |
| 10 | – | `feature/self-healing-b` (e33ae8a) | `origin/feature/self-healing-b` | Vorfahre von origin/main; PR #75 gemergt; Spitze 2026-11-27 |
| 11 | – | `feature/self-healing-c1` (2923658) | `origin/feature/self-healing-c1` | Vorfahre von origin/main; PR #78 gemergt; Spitze 2026-11-27 |
| 12 | – | `feature/self-healing-c2-c` (839942b) | `origin/feature/self-healing-c2-c` | Vorfahre von origin/main; PR #125 gemergt; Spitze 2026-12-06 |
| 13 | – | `feature/self-healing-c2-d1` (c9205d9) | `origin/feature/self-healing-c2-d1` | Vorfahre von origin/main; PR #131 gemergt; Spitze 2026-12-06 |
| 14 | – | `feature/self-healing-c2-d2` (ed26af5) | `origin/feature/self-healing-c2-d2` | Vorfahre von origin/main; PR #133 gemergt; Spitze 2026-12-06 |
| 15 | – | `feature/self-healing-c2-e` (9edeb52) | `origin/feature/self-healing-c2-e` | Vorfahre von origin/main; PR #134 gemergt; Spitze 2026-12-06 |
| 16 | – | `feature/self-healing-c2-g` (b697957) | `origin/feature/self-healing-c2-g` | Vorfahre von origin/main; PR #138 gemergt; Spitze 2026-12-06 |
| 17 | – | `feature/self-healing-c2-i` (4026594) | `origin/feature/self-healing-c2-i` | Vorfahre von origin/main; PR #143 gemergt; Spitze 2026-12-06 |
| 18 | – | `feature/self-healing-c2-release-gate` (0dde883) | `origin/feature/self-healing-c2-release-gate` | Vorfahre von origin/main; PR #135 gemergt; Spitze 2026-12-06 |
| 19 | – | `feature/self-healing-d` (6dae633) | `origin/feature/self-healing-d` | Vorfahre von origin/main; PR #77 gemergt; Spitze 2026-11-27 |
| 20 | – | `feature/self-healing-e` (6beff6e) | `origin/feature/self-healing-e` | Vorfahre von origin/main; PR #80 gemergt; Spitze 2026-11-27 |
| 21 | – | `feature/self-healing-f` (efd25f7) | `origin/feature/self-healing-f` | Vorfahre von origin/main; PR #79 gemergt; Spitze 2026-11-27 |
| 22 | – | `feature/self-healing-g` (2ffa0fa) | `origin/feature/self-healing-g` | Vorfahre von origin/main; PR #82 gemergt; Spitze 2026-11-27 |
| 23 | – | `feature/self-healing-h` (fa9bf2d) | `origin/feature/self-healing-h` | Vorfahre von origin/main; PR #83 gemergt; Spitze 2026-11-30 |
| 24 | – | `feature/self-healing-i` (2399bdf) | `origin/feature/self-healing-i` | Vorfahre von origin/main; PR #91 gemergt; Spitze 2026-11-30 |
| 25 | – | `feature/self-healing-j` (baab767) | `origin/feature/self-healing-j` | Vorfahre von origin/main; PR #84 gemergt; Spitze 2026-11-28 |
| 26 | – | `feature/self-healing-k1` (a6361b2) | `origin/feature/self-healing-k1` | Vorfahre von origin/main; PR #86 gemergt; Spitze 2026-11-30 |
| 27 | – | `feature/self-healing-k2` (7de210e) | `origin/feature/self-healing-k2` | Vorfahre von origin/main; PR #85 gemergt; Spitze 2026-11-30 |
| 28 | – | `feature/self-healing-x` (4eb8d3b) | `origin/feature/self-healing-x` | Vorfahre von origin/main; PR #81 gemergt; Spitze 2026-11-27 |
| 29 | – | `feature/switch-0-contract` (121afeb) | `origin/feature/switch-0-contract` | Vorfahre von origin/main; PR #88 gemergt; Spitze 2026-11-30 |
| 30 | – | `feature/switch-1-snmp-client` (012f155) | `origin/feature/switch-1-snmp-client` | Vorfahre von origin/main; PR #90 gemergt; Spitze 2026-11-30 |
| 31 | – | `feature/switch-2-model` (7c5044f) | `origin/feature/switch-2-model` | Vorfahre von origin/main; PR #95 gemergt; Spitze 2026-11-30 |
| 32 | – | `feature/switch-3-config-flow` (c6d1c18) | `origin/feature/switch-3-config-flow` | Vorfahre von origin/main; PR #96 gemergt; Spitze 2026-11-30 |
| 33 | – | `feature/switch-4-entities` (84d64e1) | `origin/feature/switch-4-entities` (69a99a5) | Vorfahre von origin/main; PR #97 gemergt; lokal 84d64e1 ≠ entfernt 69a99a5, beide Vorfahren; Spitze 2026-11-30 |
| 34 | – | `feature/switch-5a-topology` (c88d628) | `origin/feature/switch-5a-topology` | Vorfahre von origin/main; PR #92 gemergt; Spitze 2026-11-30 |
| 35 | – | `feature/switch-5b-topology-wiring` (a929fff) | `origin/feature/switch-5b-topology-wiring` | Vorfahre von origin/main; PR #98 gemergt; Spitze 2026-11-30 |
| 36 | – | `feature/switch-6-panel` (69fed5e) | `origin/feature/switch-6-panel` | Vorfahre von origin/main; PR #99 gemergt; Spitze 2026-11-30 |
| 37 | – | `feature/switch-port-assignment` (e7e4f23) | `origin/feature/switch-port-assignment` | Vorfahre von origin/main; PR #112 gemergt; Spitze 2026-12-04 |
| 38 | – | `feature/switch-warnings` (f977dcc) | `origin/feature/switch-warnings` | Vorfahre von origin/main; PR #101 gemergt; Spitze 2026-12-01 |
| 39 | – | `feature/time-machine-d` (bb3dea2) | `origin/feature/time-machine-d` | Vorfahre von origin/main; PR #71 gemergt; Spitze 2026-11-26 |
| 40 | – | `feature/topology-router-card` (998c462) | `origin/feature/topology-router-card` | Vorfahre von origin/main; PR #126 gemergt; Spitze 2026-12-06 |
| 41 | – | `fix/fdb-unordered-walk` (d2c2e38) | `origin/fix/fdb-unordered-walk` | Vorfahre von origin/main; PR #114 gemergt; Spitze 2026-12-05 |
| 42 | – | `fix/heal-disabled-neighbour` (00ff8b8) | `origin/fix/heal-disabled-neighbour` | Vorfahre von origin/main; PR #146 gemergt; Spitze 2026-12-06 |
| 43 | – | `fix/rf-store-followup` (d75c4e6) | `origin/fix/rf-store-followup` | Vorfahre von origin/main; PR #76 gemergt; Spitze 2026-11-27 |
| 44 | – | `fix/rf-store-over-size` (ff1a780) | `origin/fix/rf-store-over-size` | Vorfahre von origin/main; PR #74 gemergt; Spitze 2026-11-27 |
| 45 | – | `fix/router-card-ports` (202ff57) | `origin/fix/router-card-ports` | Vorfahre von origin/main; PR #130 gemergt; Spitze 2026-12-06 |
| 46 | – | `fix/security-dns-rules` (2a705c1) | `origin/fix/security-dns-rules` | Vorfahre von origin/main; PR #117 gemergt; Spitze 2026-12-05 |
| 47 | – | `fix/self-healing-l1-texts` (92c63b7) | `origin/fix/self-healing-l1-texts` | Vorfahre von origin/main; PR #89 gemergt; Spitze 2026-11-30 |
| 48 | – | `fix/self-healing-tab-p3` (897f70c) | `origin/fix/self-healing-tab-p3` | Vorfahre von origin/main; PR #87 gemergt; Spitze 2026-11-30 |
| 49 | – | `fix/tm-clock-jump` (27f4be2) | `origin/fix/tm-clock-jump` | Vorfahre von origin/main; PR #72 gemergt; Spitze 2026-11-26 |
| 50 | – | `fix/tm-compare-display` (b552d8d) | `origin/fix/tm-compare-display` | Vorfahre von origin/main; PR #73 gemergt; Spitze 2026-11-27 |
| 51 | – | `fix/topology-uplinks-ui-1592` (c54296c) | `origin/fix/topology-uplinks-ui-1592` | Vorfahre von origin/main; PR #136 gemergt; Spitze 2026-12-06 |
| 52 | – | `release/1.53.0` (d9b7124) | `origin/release/1.53.0` | Vorfahre von origin/main; PR #93 gemergt; Spitze 2026-11-30 |
| 53 | – | `release/1.54.0` (993dfc0) | `origin/release/1.54.0` | Vorfahre von origin/main; PR #100 gemergt; Spitze 2026-11-30 |
| 54 | – | `release/1.58.2` (307a5ad) | `origin/release/1.58.2` | Vorfahre von origin/main; PR #123 gemergt; Spitze 2026-12-06 |
| 55 | – | `release/1.59.0` (c72370c) | `origin/release/1.59.0` | Vorfahre von origin/main; PR #127 gemergt; Spitze 2026-12-06 |
| 56 | – | `release/1.59.1` (b5acfc7) | `origin/release/1.59.1` | Vorfahre von origin/main; PR #132 gemergt; Spitze 2026-12-06 |
| 57 | – | `release/1.59.2` (b848382) | `origin/release/1.59.2` | Vorfahre von origin/main; PR #137 gemergt; Spitze 2026-12-06 |
| 58 | – | `release/1.59.3` (629c4d4) | `origin/release/1.59.3` | Vorfahre von origin/main; PR #142 gemergt; Spitze 2026-12-06 |
| 59 | – | `release/1.59.4` (616b34f) | `origin/release/1.59.4` | Vorfahre von origin/main; PR #145 gemergt; Spitze 2026-12-06 |
| 60 | – | `claude/abnahme-ap3-lauf2-4f60af` (8d56fff) | – | Vorfahre von origin/main; Spitze 2026-12-07 |
| 61 | – | `claude/busy-darwin-d5ca10` (8d56fff) | – | Vorfahre von origin/main; Spitze 2026-12-07 |
| 62 | – | `claude/feature-discovery-44e285` (49c0ef4) | – | Vorfahre von origin/main; Spitze 2026-12-02 |
| 63 | – | `claude/fix-panel-mobile-overflow-d2ecb8` (16451f7) | – | Vorfahre von origin/main; Spitze 2026-12-05 |
| 64 | – | `claude/fix-selfhealing-preflight-texts-6d4818` (92bdf85) | – | Vorfahre von origin/main; Spitze 2026-12-06 |
| 65 | – | `claude/fix-ui-mobile-switch-ports-2af8af` (26739e3) | – | Vorfahre von origin/main; Spitze 2026-12-05 |
| 66 | – | `claude/fix-wifi-mesh-switch-c3922e` (16451f7) | – | Vorfahre von origin/main; Spitze 2026-12-05 |
| 67 | – | `claude/llm-connector-v1-1b05c9` (fac9af8) | – | Vorfahre von origin/main; Spitze 2026-12-07 |
| 68 | – | `claude/ni-place-ap5-ap6-add862` (8d56fff) | – | Vorfahre von origin/main; Spitze 2026-12-07 |
| 69 | – | `claude/ni-topology-real-net-3a32ad` (fac9af8) | – | Vorfahre von origin/main; Spitze 2026-12-07 |
| 70 | – | `claude/office-setup-vergleich-zustand-a85474` (69a99a5) | – | Vorfahre von origin/main; Spitze 2026-11-30 |
| 71 | – | `claude/panel-device-svg-5283c9` (810654e) | – | Vorfahre von origin/main; Spitze 2026-11-30 |
| 72 | – | `claude/relaxed-saha-13c81c` (543a51d) | – | Vorfahre von origin/main; Spitze 2026-12-06 |
| 73 | – | `claude/release-1-58-2-8d971d` (cc0904a) | – | Vorfahre von origin/main; Spitze 2026-12-06 |
| 74 | – | `claude/self-healing-c2-a-api-3e74dd` (cc0904a) | – | Vorfahre von origin/main; Spitze 2026-12-06 |
| 75 | – | `claude/self-healing-c2-b-store-cbb74a` (16451f7) | – | Vorfahre von origin/main; Spitze 2026-12-05 |
| 76 | – | `claude/self-healing-c2-c-facts-37b453` (16451f7) | – | Vorfahre von origin/main; Spitze 2026-12-05 |
| 77 | – | `claude/self-healing-c2-f-audit-631d5e` (4750af7) | – | Vorfahre von origin/main; Spitze 2026-12-06 |
| 78 | – | `claude/shared-test-env-790c31` (893abc0) | – | Vorfahre von origin/main; Spitze 2026-12-06 |
| 79 | – | `claude/ui-browser-check-ee8814` (16451f7) | – | Vorfahre von origin/main; Spitze 2026-12-05 |
| 80 | – | `claude/vergleich-zustand-widerspruch-b2e2e0` (06da693) | – | Vorfahre von origin/main; Spitze 2026-11-27 |
| 81 | – | `docs/switch-port-assignment-plan` (aaa55b6) | – | kein Vorfahre, aber `git cherry` ohne „+“ (inhaltsgleich in origin/main); Spitze 2026-12-04; **`git branch -d` scheitert** (Upstream `origin/main`, Commit nur inhaltsgleich, kein Vorfahre) |
| 82 | – | `fix/net-engine-device-registry` (abb6198) | – | Vorfahre von origin/main; PR #105 gemergt; Spitze 2026-12-02 |
| 83 | – | `fix/test-ha-2026-12` (0d7ce78) | – | Vorfahre von origin/main; PR #110 gemergt; Spitze 2026-12-02 |
| 84 | – | `refactor/device-lookup-helper` (ea73f63) | – | Vorfahre von origin/main; PR #108 gemergt; Spitze 2026-12-02 |
| 85 | – | `release/1.56.0` (ed4a238) | – | Vorfahre von origin/main; PR #109 gemergt; Spitze 2026-12-02 |
| 86 | – | `worktree-agent-a4c166711f08551ee` (d2cdc3d) | – | Vorfahre von origin/main; Spitze 2026-12-02 |
| 87 | – | `worktree-agent-a8bfbb157262e1967` (df865a5) | – | Vorfahre von origin/main; Spitze 2026-12-02 |
| 88 | – | `worktree-agent-a8d8d0e8c2454bf79` (49c0ef4) | – | Vorfahre von origin/main; Spitze 2026-12-02 |
| 89 | – | `worktree-agent-a9e857c60edecd860` (26739e3) | – | Vorfahre von origin/main; Spitze 2026-12-05 |
| 90 | – | `worktree-agent-abb97ea4bdf8d2491` (5a220ab) | – | Vorfahre von origin/main; Spitze 2026-12-02 |
| 91 | – | `worktree-agent-acb0934b75d31969c` (df865a5) | – | Vorfahre von origin/main; Spitze 2026-12-02 |
| 92 | – | `worktree-agent-ad5723fe11600fdf4` (810654e) | – | Vorfahre von origin/main; Spitze 2026-11-30 |
| 93 | – | `worktree-agent-adf521c51cf04ee4c` (df865a5) | – | Vorfahre von origin/main; Spitze 2026-12-02 |
| 94 | – | `worktree-agent-adf59b20cef78f0ec` (810654e) | – | Vorfahre von origin/main; Spitze 2026-11-30 |
| 95 | – | `worktree-agent-ae50ffb6ca94a9a22` (8dc7350) | – | Vorfahre von origin/main; Spitze 2026-12-05 |
| 96 | – | `worktree-agent-af689e48f202a8333` (168fe7e) | – | Vorfahre von origin/main; Spitze 2026-12-04 |
| 97 | – | `worktree-agent-af689e8e3b250b8e2` (c92d343) | – | Vorfahre von origin/main; Spitze 2026-12-05 |
| 98 | – | `worktree-agent-af8fb191c7213ce2b` (2e72593) | – | Vorfahre von origin/main; Spitze 2026-12-02 |
| 99 | – | – | `origin/claude/check-progress-r2pNv` (67fe248) | Vorfahre von origin/main; Spitze 2026-04-17 |
| 100 | – | – | `origin/claude/client-stability-f9a22b` (70b57b9) | Vorfahre von origin/main; PR #50 gemergt; Spitze 2026-11-17 |
| 101 | – | – | `origin/claude/config-manager-d9fdac` (6fe1adc) | Vorfahre von origin/main; PR #57 gemergt; Spitze 2026-11-20 |
| 102 | – | – | `origin/claude/enterprise-core-49ade2` (fa6dd1a) | Vorfahre von origin/main; PR #55 gemergt; Spitze 2026-11-18 |
| 103 | – | – | `origin/claude/fix-router-port-config-VWIGh` (85429fb) | cherry zeigt „+“, aber gemergt per PR #2; Spitze 2026-04-28 |
| 104 | – | – | `origin/claude/ha-nightly-device-restart-9osgwg` (30b6a52) | kein Vorfahre, aber `git cherry` ohne „+“ (inhaltsgleich in origin/main); PR #16 gemergt; Spitze 2026-09-06 |
| 105 | – | – | `origin/claude/net-diagnostics-f989ed` (0291622) | Vorfahre von origin/main; PR #61 gemergt; Spitze 2026-11-21 |
| 106 | – | – | `origin/claude/openwrt-rpcd-acl-perms-wweazq` (412494e) | Vorfahre von origin/main; PR #15 gemergt; Spitze 2026-08-16 |
| 107 | – | – | `origin/claude/realtime-rca-50c39c` (f7499a1) | Vorfahre von origin/main; PR #49 gemergt; Spitze 2026-11-17 |
| 108 | – | – | `origin/claude/security-center-6fdcdd` (983521e) | Vorfahre von origin/main; PR #58 gemergt; Spitze 2026-11-20 |
| 109 | – | – | `origin/claude/traffic-analytics-d7ae50` (058ca7f) | Vorfahre von origin/main; PR #64 gemergt; Spitze 2026-11-21 |
| 110 | – | – | `origin/claude/wifi-rf-48d270` (b752cb4) | Vorfahre von origin/main; PR #63 gemergt; Spitze 2026-11-21 |
| 111 | – | – | `origin/docs/post-1.39.0-checks` (b337180) | Vorfahre von origin/main; PR #46 gemergt; Spitze 2026-10-28 |
| 112 | – | – | `origin/feature/asyncssh-transport` (0790af2) | Vorfahre von origin/main; PR #9 gemergt; Spitze 2026-07-03 |
| 113 | – | – | `origin/feature/channel-plan` (d1e1db5) | Vorfahre von origin/main; PR #24 gemergt; Spitze 2026-10-27 |
| 114 | – | – | `origin/feature/client-stability` (92d7ade) | Vorfahre von origin/main; PR #28 gemergt; Spitze 2026-10-27 |
| 115 | – | – | `origin/feature/client-stability-panel-1.43` (863c70d) | Vorfahre von origin/main; PR #51 gemergt; Spitze 2026-11-17 |
| 116 | – | – | `origin/feature/dfs-events` (281dad6) | Vorfahre von origin/main; PR #26 gemergt; Spitze 2026-10-27 |
| 117 | – | – | `origin/feature/dhcp-health` (0b15f90) | Vorfahre von origin/main; PR #27 gemergt; Spitze 2026-10-27 |
| 118 | – | – | `origin/feature/extended-wifi-sensors-option` (83533be) | Vorfahre von origin/main; PR #22 gemergt; Spitze 2026-10-27 |
| 119 | – | – | `origin/feature/fleet-outage-repairs` (46759cf) | Vorfahre von origin/main; PR #20 gemergt; Spitze 2026-10-27 |
| 120 | – | – | `origin/feature/lldp-topology` (d85aba5) | Vorfahre von origin/main; PR #14 gemergt; Spitze 2026-09-09 |
| 121 | – | – | `origin/feature/log-ingest` (d8369b3) | Vorfahre von origin/main; PR #25 gemergt; Spitze 2026-10-27 |
| 122 | – | – | `origin/feature/mesh-topology-visualization` (6a5294e) | Vorfahre von origin/main; Spitze 2026-04-07 |
| 123 | – | – | `origin/feature/network-intelligence` (688ce5b) | Vorfahre von origin/main; PR #48 gemergt; Spitze 2026-11-16 |
| 124 | – | – | `origin/feature/ram-pressure-repairs` (ae7e0a9) | Vorfahre von origin/main; PR #23 gemergt; Spitze 2026-10-27 |
| 125 | – | – | `origin/feature/random-mac` (57ac9a1) | Vorfahre von origin/main; PR #29 gemergt; Spitze 2026-10-27 |
| 126 | – | – | `origin/feature/remove-switch-fritzbox` (6d6111d) | Vorfahre von origin/main; PR #13 gemergt; Spitze 2026-07-04 |
| 127 | – | – | `origin/feature/time-machine` (72b87e7) | Vorfahre von origin/main; PR #69 gemergt; Spitze 2026-11-21 |
| 128 | – | – | `origin/feature/time-machine-b` (045b02b) | Vorfahre von origin/main; PR #70 gemergt; Spitze 2026-11-21 |
| 129 | – | – | `origin/feature/topology-a12-followups` (d6d789f) | Vorfahre von origin/main; PR #47 gemergt; Spitze 2026-10-28 |
| 130 | – | – | `origin/feature/topology-card` (9e9d605) | Vorfahre von origin/main; PR #5 gemergt; Spitze 2026-05-28 |
| 131 | – | – | `origin/feature/v1.14.0-port-footer` (3cbd2d1) | Vorfahre von origin/main; Spitze 2026-04-19 |
| 132 | – | – | `origin/fix/acl-paths-and-wireless-cap` (5a512e7) | Vorfahre von origin/main; PR #10 gemergt; Spitze 2026-07-03 |
| 133 | – | – | `origin/fix/acl-v7-cpu-per-core` (6d9aa96) | Vorfahre von origin/main; PR #34 gemergt; Spitze 2026-10-27 |
| 134 | – | – | `origin/fix/acl-v8` (8e3e40f) | Vorfahre von origin/main; PR #41 gemergt; Spitze 2026-10-27 |
| 135 | – | – | `origin/fix/audit-ring-quota` (fc32b28) | Vorfahre von origin/main; Spitze 2026-11-21 |
| 136 | – | – | `origin/fix/auth-errors` (e301aa8) | Vorfahre von origin/main; PR #38 gemergt; Spitze 2026-10-27 |
| 137 | – | – | `origin/fix/band-detect-and-reload` (7cd50c9) | Vorfahre von origin/main; PR #30 gemergt; Spitze 2026-10-27 |
| 138 | – | – | `origin/fix/checklist-acl-deploy-feedback` (8fc5354) | Vorfahre von origin/main; PR #7 gemergt; Spitze 2026-07-03 |
| 139 | – | – | `origin/fix/client-stability-panel-1.43.1` (ca631ac) | Vorfahre von origin/main; PR #52 gemergt; Spitze 2026-11-18 |
| 140 | – | – | `origin/fix/code-review-2026-08-15` (1405d86) | Vorfahre von origin/main; Spitze 2026-08-15 |
| 141 | – | – | `origin/fix/config-manager-partial` (b344a71) | Vorfahre von origin/main; PR #59 gemergt; Spitze 2026-11-20 |
| 142 | – | – | `origin/fix/diag-dispatcher-thread` (e93adc7) | Vorfahre von origin/main; PR #62 gemergt; Spitze 2026-11-21 |
| 143 | – | – | `origin/fix/diagnostics-redaction` (abc68a9) | Vorfahre von origin/main; PR #44 gemergt; Spitze 2026-10-28 |
| 144 | – | – | `origin/fix/enterprise-core-followup` (957f5a1) | Vorfahre von origin/main; PR #56 gemergt; Spitze 2026-11-18 |
| 145 | – | – | `origin/fix/enterprise-followups` (a1961f3) | Vorfahre von origin/main; PR #65 gemergt; Spitze 2026-11-21 |
| 146 | – | – | `origin/fix/fdb-port-map` (0960c9a) | Vorfahre von origin/main; PR #42 gemergt; Spitze 2026-10-28 |
| 147 | – | – | `origin/fix/flaky-scale-budget` (ac3d80a) | Vorfahre von origin/main; PR #54 gemergt; Spitze 2026-11-18 |
| 148 | – | – | `origin/fix/ha-2026-8-modernization` (d19cc97) | Vorfahre von origin/main; PR #6 gemergt; Spitze 2026-07-03 |
| 149 | – | – | `origin/fix/hostapd-iface-cache` (d8c021d) | Vorfahre von origin/main; PR #39 gemergt; Spitze 2026-10-27 |
| 150 | – | – | `origin/fix/legacy-sensor-migration-once` (992e86f) | Vorfahre von origin/main; PR #19 gemergt; Spitze 2026-10-27 |
| 151 | – | – | `origin/fix/lldp-chain-orientation` (2b3bb9d) | Vorfahre von origin/main; PR #17 gemergt; Spitze 2026-09-09 |
| 152 | – | – | `origin/fix/panel-browser-check` (3a3f27b) | Vorfahre von origin/main; PR #67 gemergt; Spitze 2026-11-21 |
| 153 | – | – | `origin/fix/panel-footer-traffic-names` (c145f06) | Vorfahre von origin/main; PR #32 gemergt; Spitze 2026-10-27 |
| 154 | – | – | `origin/fix/panel-phone-nav` (922d638) | Vorfahre von origin/main; PR #53 gemergt; Spitze 2026-11-18 |
| 155 | – | – | `origin/fix/post-1.37-findings` (0f8985f) | Vorfahre von origin/main; PR #33 gemergt; Spitze 2026-10-27 |
| 156 | – | – | `origin/fix/rpcd-rc-list-leak` (699c989) | Vorfahre von origin/main; PR #21 gemergt; Spitze 2026-10-27 |
| 157 | – | – | `origin/fix/security-center-coverage` (c8e2d5e) | Vorfahre von origin/main; PR #60 gemergt; Spitze 2026-11-21 |
| 158 | – | – | `origin/fix/small-leftovers` (cf56b75) | Vorfahre von origin/main; PR #68 gemergt; Spitze 2026-11-21 |
| 159 | – | – | `origin/fix/ssh-polling` (0e4f9c5) | Vorfahre von origin/main; PR #37 gemergt; Spitze 2026-10-27 |
| 160 | – | – | `origin/fix/ssh-wifi-band` (86a6d17) | Vorfahre von origin/main; PR #31 gemergt; Spitze 2026-10-27 |
| 161 | – | – | `origin/fix/topology-lldp-chain` (69d3ed9) | Vorfahre von origin/main; PR #40 gemergt; Spitze 2026-10-27 |
| 162 | – | – | `origin/fix/traffic-review` (58fc247) | Vorfahre von origin/main; Spitze 2026-11-21 |
| 163 | – | – | `origin/fix/traffic-wan-device` (89bce7c) | Vorfahre von origin/main; Spitze 2026-11-21 |
| 164 | – | – | `origin/fix/v1-2-improvements` (e01fe0f) | kein Vorfahre, aber `git cherry` ohne „+“ (inhaltsgleich in origin/main); PR #1 gemergt; Spitze 2026-04-06 |
| 165 | – | – | `origin/fix/vlan-map-and-fleet-identity` (56fbf13) | Vorfahre von origin/main; PR #18 gemergt; Spitze 2026-09-09 |
| 166 | – | – | `origin/fix/wan-detect` (6a2c1d6) | Vorfahre von origin/main; PR #43 gemergt; Spitze 2026-10-28 |
| 167 | – | – | `origin/fix/wan-sensors-panel-release` (8af85ee) | Vorfahre von origin/main; PR #36 gemergt; Spitze 2026-10-27 |
| 168 | – | – | `origin/fix/wifi-switch-ids` (5c340b6) | Vorfahre von origin/main; PR #66 gemergt; Spitze 2026-11-21 |
| 169 | – | – | `origin/fix/wireless-channel-ssh-fallback` (1e75914) | Vorfahre von origin/main; PR #35 gemergt; Spitze 2026-10-27 |
| 170 | – | – | `origin/gui` (f1c278f) | Vorfahre von origin/main; Spitze 2026-04-15 |
| 171 | – | – | `origin/release/1.39.0` (9d3b7f4) | Vorfahre von origin/main; PR #45 gemergt; Spitze 2026-10-28 |

Summe Gruppe A: 6 Worktrees, 98 lokale, 132 entfernte Branches.

## 3. Gruppe B „erst ansehen“

### B1 – Branch gemergt, aber Worktree mit Sitzungsverlauf `.clawd-hq/`

In jedem dieser Worktrees zeigt `git status --porcelain` genau eine Zeile: `?? .clawd-hq/`. Darin liegen nur Clawd-HQ-Dateien (`history-*.jsonl`, Pläne). Der Branch selbst ist vollständig in `origin/main`. Verloren ginge beim Löschen nur dieser Sitzungsverlauf.

„aktiv?“ = jüngste Dateiänderung nach 2026-12-14 12:18 (letzte 7 Tage). Dort könnte noch eine Sitzung arbeiten.

| # | Worktree | lokaler Branch | entfernter Branch | `.clawd-hq` | letzte Änderung | aktiv? | Beleg Branch |
|---:|---|---|---|---|---|---|---|
| 1 | `.claude/worktrees/busy-darwin-d5ca10` | `fix/heal-info-incident-uplink` (2f537e6) | `origin/fix/heal-info-incident-uplink` | 124K | 2026-12-07 21:41 | nein | Vorfahre von origin/main; PR #154 gemergt; Spitze 2026-12-07 |
| 2 | `.claude/worktrees/eager-wozniak-133927` | `claude/eager-wozniak-133927` (fac9af8) | – | 9.9M | 2026-12-17 14:56 | **ja** | Vorfahre von origin/main; Spitze 2026-12-07 |
| 3 | `.claude/worktrees/feature-discovery-44e285` | `feature/discovery-scout` (b19fd93) | `origin/feature/discovery-scout` | 3.2M | 2026-12-05 21:07 | nein | Vorfahre von origin/main; PR #107 gemergt; Spitze 2026-12-02 |
| 4 | `.claude/worktrees/festive-pare-7eed22` | `claude/festive-pare-7eed22` (e8a171f) | – | 7.3M | 2026-12-14 16:34 | **ja** | Vorfahre von origin/main; Spitze 2026-12-06 |
| 5 | `.claude/worktrees/fix-compare-sleepy-gaps` | `fix/compare-sleepy-gaps` (2e91e30) | `origin/fix/compare-sleepy-gaps` | 624K | 2026-12-07 05:14 | nein | Vorfahre von origin/main; PR #144 gemergt; Spitze 2026-12-06 |
| 6 | `.claude/worktrees/fix-heal-plans-approve-button-eb2d5e` | `claude/fix-heal-plans-approve-button-eb2d5e` (ba40e88) | `origin/claude/fix-heal-plans-approve-button-eb2d5e` | 96K | 2026-12-08 08:43 | nein | Vorfahre von origin/main; PR #156 gemergt; Spitze 2026-12-08 |
| 7 | `.claude/worktrees/fix-panel-mobile-overflow-d2ecb8` | `fix/panel-mobile-overflow` (e16fdd5) | `origin/fix/panel-mobile-overflow` | 1.2M | 2026-12-07 05:14 | nein | Vorfahre von origin/main; PR #121 gemergt; Spitze 2026-12-06 |
| 8 | `.claude/worktrees/fix-selfhealing-preflight-texts-6d4818` | `fix/selfhealing-preflight-texts` (d941a7a) | `origin/fix/selfhealing-preflight-texts` | 1.1M | 2026-12-07 05:14 | nein | Vorfahre von origin/main; PR #128 gemergt; Spitze 2026-12-06 |
| 9 | `.claude/worktrees/fix-ui-mobile-switch-ports-2af8af` | `fix/ui-mobile-switch-ports` (9ec9714) | `origin/fix/ui-mobile-switch-ports` | 596K | 2026-12-05 21:07 | nein | Vorfahre von origin/main; PR #116 gemergt; Spitze 2026-12-05 |
| 10 | `.claude/worktrees/fix-wifi-mesh-switch-c3922e` | `fix/wifi-mesh-switch` (07ce520) | `origin/fix/wifi-mesh-switch` | 576K | 2026-12-06 13:56 | nein | Vorfahre von origin/main; PR #120 gemergt; Spitze 2026-12-06 |
| 11 | `.claude/worktrees/heuristic-noyce-f50d5f` | `claude/heuristic-noyce-f50d5f` (810654e) | – | 92K | 2026-12-01 19:58 | nein | Vorfahre von origin/main; Spitze 2026-11-30 |
| 12 | `.claude/worktrees/llm-connector-v1-1b05c9` | `feature/llm-connector-v1` (307f5f9) | `origin/feature/llm-connector-v1` | 420K | 2026-12-07 16:22 | nein | Vorfahre von origin/main; PR #149 gemergt; Spitze 2026-12-07 |
| 13 | `.claude/worktrees/ni-place-ap5-ap6-add862` | `fix/ni-place-ap5-ap6` (0f20722) | `origin/fix/ni-place-ap5-ap6` | 96K | 2026-12-07 21:03 | nein | Vorfahre von origin/main; PR #152 gemergt; Spitze 2026-12-07 |
| 14 | `.claude/worktrees/ni-topology-real-net-3a32ad` | `fix/ni-topology-real-net` (b099c2c) | `origin/fix/ni-topology-real-net` | 208K | 2026-12-07 18:45 | nein | Vorfahre von origin/main; PR #150 gemergt; Spitze 2026-12-07 |
| 15 | `.claude/worktrees/nostalgic-golick-705bc7` | `fix/heal-preflight-refusal-notice` (994ed15) | `origin/fix/heal-preflight-refusal-notice` | 232K | 2026-12-08 21:05 | nein | Vorfahre von origin/main; PR #157 gemergt; Spitze 2026-12-08 |
| 16 | `.claude/worktrees/office-setup-vergleich-zustand-a85474` | `fix/mobile-bottom-nav` (e5a78a3) | `origin/fix/mobile-bottom-nav` | 5.2M | 2026-12-07 12:43 | nein | Vorfahre von origin/main; PR #118 gemergt; Spitze 2026-12-05 |
| 17 | `.claude/worktrees/panel-device-svg-5283c9` | `feature/panel-device-pictures` (5df7c85) | `origin/feature/panel-device-pictures` | 92K | 2026-12-01 14:44 | nein | Vorfahre von origin/main; PR #102 gemergt; Spitze 2026-12-01 |
| 18 | `.claude/worktrees/projekt-koordination-opus-86b9ce` | `claude/projekt-koordination-opus-86b9ce` (16451f7) | – | 26M | 2026-12-14 16:55 | **ja** | Vorfahre von origin/main; Spitze 2026-12-05 |
| 19 | `.claude/worktrees/relaxed-saha-13c81c` | `fix/ni-topology-lldp-below-inferred` (fa5e232) | `origin/fix/ni-topology-lldp-below-inferred` | 1.6M | 2026-12-07 11:14 | nein | Vorfahre von origin/main; PR #147 gemergt; Spitze 2026-12-07 |
| 20 | `.claude/worktrees/release-1-58-2-8d971d` | `release/1.59.5` (d691029) | `origin/release/1.59.5` | 1.2M | 2026-12-07 05:14 | nein | Vorfahre von origin/main; PR #148 gemergt; Spitze 2026-12-07 |
| 21 | `.claude/worktrees/self-healing-c2-a-api-3e74dd` | `feature/self-healing-c2-a` (abcd71b) | `origin/feature/self-healing-c2-a` | 616K | 2026-12-06 16:09 | nein | Vorfahre von origin/main; PR #124 gemergt; Spitze 2026-12-06 |
| 22 | `.claude/worktrees/self-healing-c2-b-store-cbb74a` | `feature/self-healing-c2-b` (3e259d9) | `origin/feature/self-healing-c2-b` | 1.1M | 2026-12-07 02:05 | nein | Vorfahre von origin/main; PR #122 gemergt; Spitze 2026-12-06 |
| 23 | `.claude/worktrees/self-healing-c2-c-facts-37b453` | `feature/self-healing-c2-h` (89fa46f) | `origin/feature/self-healing-c2-h` | 2.0M | 2026-12-07 05:14 | nein | Vorfahre von origin/main; PR #141 gemergt; Spitze 2026-12-06 |
| 24 | `.claude/worktrees/self-healing-c2-f-audit-631d5e` | `feature/self-healing-c2-f` (62147be) | `origin/feature/self-healing-c2-f` | 1.1M | 2026-12-07 05:14 | nein | Vorfahre von origin/main; PR #129 gemergt; Spitze 2026-12-06 |
| 25 | `.claude/worktrees/self-healing-c2-plan-1d5ff5` | `claude/self-healing-c2-plan-1d5ff5` (5b09c48) | `origin/claude/self-healing-c2-plan-1d5ff5` | 1.3M | 2026-12-07 05:14 | nein | Vorfahre von origin/main; PR #119 gemergt; Spitze 2026-12-06 |
| 26 | `.claude/worktrees/shared-test-env-790c31` | `chore/shared-test-env` (23dedc0) | `origin/chore/shared-test-env` | 676K | 2026-12-07 05:14 | nein | Vorfahre von origin/main; PR #140 gemergt; Spitze 2026-12-06 |
| 27 | `.claude/worktrees/ui-browser-check-ee8814` | – (losgelöster HEAD 543a51d) | – | 8.3M | 2026-12-14 16:34 | **ja** | HEAD ist Vorfahre von origin/main |

Vorschlag: `.clawd-hq/` vorher sichern oder bewusst verwerfen. Danach sind diese Worktrees sauber und gehören zu Gruppe A. Die entfernten Branches dieser Zeilen könnten schon jetzt gelöscht werden, sie hängen nicht am Worktree. **Entscheidung:** Ich lasse sie trotzdem hier, damit jeder Eintrag als Ganzes freigegeben wird.

### B2 – Worktree `.claude/worktrees/sh-abnahme-1594` (75 vorgemerkte Dateien)

Verifiziert:

- Branch `test/self-healing-abnahme` steht heute auf `aeb2095` (Abnahme-Bau v1.59.8 + #154-Test, „DO NOT MERGE“). Die letzte eigene HEAD-Bewegung dieses Worktrees war am 2026-12-06 19:40 auf `a324f88` (`git reflog HEAD` im Worktree). Danach wurde der Branch von außen weitergesetzt (Branch-Reflog: Reset am 2026-12-07, Cherry-Pick `2a9df3d`, Amend `6645584`, Merge `6292eb4`, Commit `aeb2095`).
- Index und Arbeitsdateien sind **genau gleich `a324f88`**: `git diff --cached --stat a324f88` und `git diff --stat a324f88` sind leer. Die 75 vorgemerkten Dateien (gegenüber HEAD `aeb2095`: 51 geändert, 24 gelöscht, +304/−13 679 Zeilen) sind also nur der Abstand zwischen dem alten Stand und dem weitergesetzten Branch, keine neue Arbeit.
- `a324f88` = `v1.59.4` + Abnahme-Patch, 8 Dateien: `heal_engine.py` (`WRITE_PATH_RELEASED: Final = True` statt `False`) und 7 Testdateien (`test_heal_c2_release_gate.py`, `test_heal_c2g_read_fields.py`, `test_heal_c2h.py`, `test_heal_c2i_live_facts.py`, `test_heal_engine_v1530.py`, `test_heal_views_v1530.py`, `test_sh_panel_fixture_v1530.py`).
- Derselbe Patch steckt weiter im Repo: `git patch-id` von `a324f88` und `2a9df3d` ist gleich (`286388b8ba97`). `2a9df3d` wurde zu `6645584` umgeschrieben; `6645584` liegt auf dem Branch und ändert dieselben 8 Dateien plus 2 Topologie-Tests. Der Riegel ist auch in `aeb2095` offen (`heal_engine.py:190`). `a324f88` und `2a9df3d` selbst liegen auf keinem Branch, nur noch im Reflog.
- Keine unversionierten Dateien, keine Prozesse, letzte Änderung 2026-12-06.

Was verloren ginge: nichts Eigenes. Nur der Bauzustand „Abnahme auf v1.59.4“. Er lässt sich aus `v1.59.4` und dem Abnahme-Patch (Commit `6645584` auf dem Branch, solange das Reflog lebt auch `a324f88`) wiederherstellen.

Vorschlag: Worktree entfernen, Branch `test/self-healing-abnahme` behalten (Gruppe C). Das Entfernen geht wegen des Index nur mit `git worktree remove --force` und braucht daher eine eigene Freigabe. Es steht bewusst nicht im Block für Gruppe A. Achtung: das Verzeichnis heißt „1594“, der Branch ist aber längst auf 1.59.8. Wer den Ordner für die nächste Abnahme nutzen will, findet dort einen veralteten Stand.

### B3 – Branches mit „+“-Commits ohne gemergten PR

| Branch | Inhalt („+“-Commits) | Stand in origin/main | Was verloren ginge |
|---|---|---|---|
| lokal `docs/master-router-plan` (f458b5c, kein entfernter Branch, Upstream `origin/main`) | `f458b5c` 2026-12-01 „Master-Router-Plan sichern (Entwurf)“: legt `docs/plans/2026-12-01-master-router.md` an (443 Zeilen) | Datei liegt in origin/main, weiterentwickelt (PR #103, Release 1.55.0). `git diff f458b5c origin/main -- <datei>`: nur der Status-Kopf weicht ab (8+/5−) | Nur der alte Entwurfs-Status-Kopf. Löschen bräuchte `git branch -D`. |
| `origin/claude/fix-ha-crash-sDHem` (496311a, nur entfernt) | `496311a` 2026-04-20 „bump version to 1.15.1“, nur `manifest.json` | Tag `v1.15.1` existiert, 1.15.1 wurde über `7a47833` ausgeliefert | Nichts Inhaltliches, nur ein alternativer Versions-Bump. |
| `origin/feature/topology-ha-test` (eb9098a, nur entfernt) | `adee405` 2026-04-14 „bump version to 1.10.0“ (CHANGELOG, PROGRESS, manifest, je 1–2 Zeilen) | 1.10.0 kam über `17aa338`/`7418ddd`, Tag `v1.10.1` existiert | Nichts Inhaltliches. |

**Annahme:** Alle drei sind überholt. Für eine Löschung reicht hier `-d` bzw. `push --delete` nicht als Beleg, deshalb Gruppe B.

### B4 – Orca-Worktree `~/orca/workspaces/ha-openwrt-router/selkie`

Branch `magicx78/selkie` (d12e27b, nur lokal): Vorfahre von origin/main; Spitze 2026-12-08. Worktree sauber, kein Prozess, letzte Änderung 2026-12-08 15:20.

**Entscheidung:** nicht in A, weil Orca diesen Arbeitsbereich verwaltet. Ein `git worktree remove` an Orca vorbei könnte dessen Verwaltung durcheinanderbringen. Besser über Orca selbst entfernen.

## 4. Gruppe C „behalten“

| Worktree | lokaler Branch | entfernter Branch | Grund |
|---|---|---|---|
| `~/Entwicklungsprojekte/ha-openwrt-router` (Haupt-Checkout) | `main` (0510e24, hinter origin/main) | `origin/main` | Hauptzweig. Enthält 3 unversionierte Planentwürfe (siehe unten). |
| – | – | `origin/dev` (f3965e5) | Vorgabe des Auftrags. Verifiziert: Vorfahre von origin/main, wäre technisch löschbar. |
| `.claude/worktrees/nostalgic-chaum-facc3e` | `claude/nostalgic-chaum-facc3e` (683c380) | – | aktueller Worktree dieser Sitzung |
| `.claude/worktrees/topology-router-card-49c625` | `fix/switch-edge` (b6e6477) | `origin/fix/switch-edge` | Prototypen, Zusatz-Feature kommt noch |
| – | `claude/topology-router-card-49c625` (13539df) | `origin/claude/topology-router-card-49c625` | Prototypen, gehört zum Worktree oben |
| (`sh-abnahme-1594`, siehe B2) | `test/self-healing-abnahme` (aeb2095) | `origin/test/self-healing-abnahme` (aeb2095) | Abnahme-Bau mit offenem Riegel, „DO NOT MERGE“, 3 eigene Commits (cherry: 2 „+“). Für die anstehende Abnahme evtl. nötig. |
| `.claude/worktrees/abnahme-ap3-lauf2-4f60af` | `test/self-healing-abnahme-1.59.9` (ebed09c) | – | Abnahme-Bau 1.59.9, 2 „+“-Commits, nur lokal. Worktree aktiv (letzte Änderung 2026-12-14 16:34, `.clawd-hq/` 7 MB). |

Im Haupt-Checkout liegen drei unversionierte Planentwürfe. Sie werden nur erwähnt, nicht zur Löschung vorgeschlagen:

- `docs/plans/2026-10-27-wlan-diagnose-features.entwurf-zur-freigabe.md`
- `docs/plans/2026-11-21-master-uebergabe-vm103.md`
- `docs/plans/2026-11-21-network-time-machine.entwurf-zur-freigabe.md`

## 5. Befehle für Gruppe A

> **Nicht ausgeführt, erst nach Freigabe.** Kein `-D`, kein `--force`.
> Aus einem Worktree ausführen, dessen HEAD gleich `origin/main` ist (z. B. `.claude/worktrees/nostalgic-chaum-facc3e`). Grund, verifiziert: `git branch -d` prüft gegen den Upstream oder sonst gegen HEAD. Im Haupt-Checkout steht `main` noch auf `0510e24`; dort würden 39 der lokalen Branches aus Gruppe A mit „not fully merged“ abbrechen.
> Reihenfolge: erst Worktrees, dann lokale Branches, dann entfernte Branches.

```bash
# 1) Worktrees (alle sauber)
git worktree remove ~/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/agent-a9e857c60edecd860
git worktree remove ~/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/agent-a8bfbb157262e1967
git worktree remove ~/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/agent-af689e48f202a8333
git worktree remove ~/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/release-1-59-6
git worktree remove ~/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/release-1-59-7
git worktree remove ~/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/release-1-59-8

# 2) lokale Branches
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
git branch -d docs/switch-port-assignment-plan   # SCHEITERT: nur inhaltsgleich (cherry „-“), kein Vorfahre; bräuchte -D, gesondert freigeben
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

# 3) entfernte Branches auf GitHub
git push origin --delete claude/check-progress-r2pNv
git push origin --delete claude/client-stability-f9a22b
git push origin --delete claude/config-manager-d9fdac
git push origin --delete claude/enterprise-core-49ade2
git push origin --delete claude/fix-router-port-config-VWIGh   # Squash/Rebase: gemergt per PR #2, cherry zeigt „+“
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

Hinweis: Jeder `git push origin --delete` ändert GitHub und lässt sich nur durch erneutes Pushen der Spitze (Hash steht in der Tabelle) rückgängig machen. Lokal gelöschte Branches bleiben 30–90 Tage über das Reflog erreichbar (Annahme: Standardwerte von `gc.reflogExpire*`).

## 6. Stichprobenprüfung

Am 2026-12-21 nach dem Schreiben der Tabellen erneut und unabhängig geprüft, 14 Einträge der Gruppe A: 3 Worktrees zufällig, 5 Sonderfälle mit Absicht, 6 weitere zufällig (Zufallszahl fest: 20261221). Je Eintrag: Hash der Spitze, `git merge-base --is-ancestor <ref> origin/main`, Zahl der „+“ in `git cherry origin/main <ref>`, `gh pr view <n>` (Zustand, Head-Branch, Head-Hash), bei Worktrees `git status --porcelain`.

Ergebnis: **14 von 14 stimmen.**

| Eintrag | Befund der Nachprüfung |
|---|---|
| Worktree `agent-a9e857c60edecd860` / `fix/syslog-start-race` | lokal = entfernt = 018a58f, Vorfahre, 0 „+“, PR #115 MERGED mit Head 018a58f, Worktree sauber |
| Worktree `release-1-59-8` / `release/1.59.8` | d4605fc, Vorfahre, PR #155 MERGED mit Head d4605fc, Worktree sauber |
| Worktree `release-1-59-6` / `release/1.59.6` | d1ebea8, Vorfahre, PR #151 MERGED mit Head d1ebea8, Worktree sauber |
| `origin/claude/fix-router-port-config-VWIGh` | 85429fb, kein Vorfahre, 2 „+“, PR #2 MERGED mit genau diesem Head-Hash → gemergt per PR #2 |
| `origin/claude/ha-nightly-device-restart-9osgwg` | 30b6a52, kein Vorfahre, 0 „+“, PR #16 MERGED mit Head 30b6a52 |
| lokal `docs/switch-port-assignment-plan` | aaa55b6, kein Vorfahre, 0 „+“ (inhaltsgleich); `-d` scheitert, siehe Befehlsblock |
| `feature/switch-4-entities` | lokal 84d64e1 ≠ entfernt 69a99a5, beide Vorfahren, PR #97 MERGED mit Head 69a99a5 |
| `origin/fix/v1-2-improvements` | e01fe0f, kein Vorfahre, 0 „+“; PR #1 MERGED, aber mit älterem Head 20f9723 – der Rest ist laut cherry trotzdem inhaltsgleich in main |
| `release/1.59.1` | b5acfc7, Vorfahre, PR #132 MERGED mit Head b5acfc7 |
| lokal `claude/panel-device-svg-5283c9` | 810654e, Vorfahre, 0 „+“ |
| `feature/self-healing-d` | 6dae633, Vorfahre, PR #77 MERGED mit Head 6dae633 |
| `feature/self-healing-e` | 6beff6e, Vorfahre, PR #80 MERGED mit Head 6beff6e |
| `origin/feature/channel-plan` | d1e1db5, Vorfahre, PR #24 MERGED mit Head d1e1db5 |
| lokal `claude/ni-place-ap5-ap6-add862` | 8d56fff, Vorfahre, 0 „+“ |

Außerdem verifiziert: kein Worktree ist gesperrt oder als „prunable“ markiert (`git worktree list --porcelain`). Kein lokaler Branch aus Gruppe A ist in einem Worktree ausgecheckt.

Ausgelassen bzw. Validierungslücken:

- Die übrigen 157 Einträge der Gruppe A sind nur durch den ersten Durchlauf belegt, nicht durch eine zweite Prüfung.
- Offene Dateien in Worktrees (`lsof`) und Editor-Fenster wurden nicht geprüft, nur `/proc/*/cwd`.
- Ob eine Clawd-HQ- oder Orca-Sitzung einen Worktree noch kennt (Sitzungsliste), wurde nicht geprüft.
- Branch-Schutz oder Regeln auf GitHub für die zu löschenden entfernten Branches wurden nicht abgefragt.
- Die Befehle in Abschnitt 5 wurden nicht ausgeführt, auch nicht probeweise (`--dry-run` gibt es für `git branch -d` nicht).
