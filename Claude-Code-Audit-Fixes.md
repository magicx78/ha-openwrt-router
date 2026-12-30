# Claude Code | Folgeaudit und Korrekturen für OpenWrt Router

Arbeite im bestehenden Repository https://github.com/magicx78/ha-openwrt-router.git. Antworte auf Deutsch. Prüfe die Befunde unten unabhängig am aktuellen Code. Behebe bestätigte Fehler lokal mit Regressionstests und dokumentiere die verbleibenden Entscheidungen. Der Maßstab ist ein Haushalt mit vier Cudy WR3000. Ein Einsteiger muss erkennen können, was tatsächlich gestört ist und was er als Nächstes tun kann. Ein Profi muss Messquelle, Zeitpunkt und Unsicherheit nachvollziehen können.

## Arbeitsweise

1. Lies die gültigen Projektanweisungen, CLAUDE.md, TODO.md, PROGRESS.md, CHANGELOG.md sowie die jeweils betroffenen Spezifikationen und Tests. Notiere Branch, Commit, Manifestversion, lokale Änderungen und Unterschiede zum Prüfstand 7c1f1ccfe348fe1fda56fc163c9ee5542b24e9eb mit Manifest 1.85.0. Arbeite auf dem aktuellen Stand. Bewahre fremde Änderungen. Bereits behobene Punkte mit Tests nachweisen und überspringen.
2. Falls OpenWrt-Code-Audit.md und test_openwrt_audit.py vorliegen, verwende sie als Prüfmaterial. Im Projektstamm mit der Testumgebung der CI ausführen, z. B. mit `python -m pytest -q ./test_openwrt_audit.py --tb=short`. Passe den Pfad an. Fehlen die Dateien, rekonstruiere die Fälle aus diesem Auftrag. Der Prüfstand hatte 13 neue Fälle, davon 3 positive Kontrollen und 10 Soll-Ist-Abweichungen. Eine davon ist eine offene Produktentscheidung. Die Zahlen sind keine Zielvorgabe für einen neuen Stand.
3. Pro Fehler zuerst einen aussagekräftigen Test im passenden bestehenden Testmodul ergänzen, den Fehlschlag nachweisen, klein korrigieren, danach gezielt und übergreifend testen. Bei geänderten Signaturen die Tests auf die echte Schnittstelle umstellen. Keine Produktionssonderfälle für Testdaten, keine abgeschwächten Assertions und keine pauschalen Testausnahmen. Gruppiere Änderungen nach Ursache. Setze die eindeutigen Korrekturen in dieser Sitzung um.
4. Nutze ausschließlich lokale, synthetische Daten und isolierte Tests. Kein Zugriff auf produktives Home Assistant, Router oder Switches. Keine Gerätebefehle, Neustarts, Deployments, Commits, Pushes oder Releases. Keine neuen Netzwerkabfragen. Erhalte bestehende Rechte, Freigabeschalter, Versuchsbeschränkungen, Entity-IDs, Speicherformate und API-Verträge. Bei einer offenen Produktentscheidung arbeite an den unabhängigen Punkten weiter.

## P1 · Vorhandenen Berechtigungstest und Testwarnungen prüfen

Führe zusätzlich `python -m pytest -q -rx tests/test_core_module_key_caller.py` aus. Am Referenzstand besteht eine Kontrolle und ein als striktes xfail eingetragener Test zur internen Trennung der Module bleibt offen. Prüfe den vorgesehenen Berechtigungsvertrag und das Registrierungsmodell in config_api.py. Plane die Bindung an die Registrierung des aufrufenden Moduls samt Migration der legitimen Aufrufer als separaten Patch. Behalte das bestehende Schlüsselverfahren und die Stabilität vorhandener Pseudonyme bei. Gib keine Schlüssel oder echten Daten aus. Erhalte die negative Prüfung. Entferne ihre xfail-Markierung erst mit belegter Korrektur. Trenne die interne Vertrauensgrenze klar von den Panelrechten. Bei unklarer Kompatibilität liefere den Migrationsplan und halte die Änderung aus den funktionalen Korrekturen heraus.

Im vollständigen Referenzlauf bestanden 17.185 Python-Tests, 20 wurden übersprungen, einer blieb auf xfail, 84 Warnungen wurden gemeldet. Untersuche insbesondere die AsyncMock-Warnungen um coordinator.py bei reset_ssh_fallback_flag und die Tests zum Beenden von Hintergrundaufgaben. Vergleiche synchrone und asynchrone Schnittstellen der Testdoubles mit den echten Methoden. Unterdrücke Warnungen nicht pauschal.

## A · P1 · Hauptrouter bei einem WAN-Ausfall

Verfolge in custom_components/openwrt_router den Weg von topology_diagnostic.router_node_id über topology_mesh._remember_gateways und _resolve_router_roles bis usage_views, port_openings_views, internet_help, dhcp_engine und fw_engine. Der Rollenspeicher verwendet Knoten-IDs. Die fünf Verbraucher übergeben HA-Eintrags-IDs. Prüfe zusätzlich alle weiteren Aufrufer und den Fallback über das Internetprotokoll, wenn keine Coordinator-Daten vorhanden sind.

Reproduktion mit zwei erreichbaren Routern und unterschiedlichen MACs. Der AP „a-ap“ hat ein konfiguriertes, unverbundenes DHCP-WAN. „z-gw“ hat ein verbundenes DHCP-WAN. Erstelle zuerst einen normalen Topologie-Snapshot. Trenne dann nur das WAN des Gateways in den Testdaten. Die Topologie erinnert sich an „z-gw“, die fünf Helfer wählen am Prüfstand „a-ap“. Prüfe auch den öffentlichen Datenfluss mit einem echten Snapshot-Builder im Test.

Ziel ist eine gemeinsame Rollenermittlung mit eindeutiger Übersetzung an der Grenze zwischen Knoten-ID und Eintrags-ID. Verwende für die Ausgabe jeweils den erwarteten Schlüssel. Erhalte die bestehende Auswahlregel für mehrere Gateways. Prüfe vertauschte Reihenfolge, fehlende MAC, geänderten Anzeigenamen, Neustart ohne Historie, fehlende Daten, SSH-Fallback, Wiederkehr der Verbindung und vier Router. Prüfe, ob die falsche Rollenzuordnung fachliche Entscheidungen beeinflusst. Behaupte keine falsche Schreibaktion ohne Beleg. Kein zusätzlicher SSH-Prozess und keine höhere Pollingrate.

## B · P1 · Veraltete WLAN-Daten

Prüfe internet_help.find_device und conclude. Ein Client mit −87 dBm kommt nur im alten Datenbestand eines AP vor. last_update_success ist False. Eine spätere separate Erreichbarkeitsprüfung des AP ist erfolgreich, HA erreicht das Internet und DNS funktioniert. Das allein aktualisiert den WLAN-Messwert nicht. Aktuell erscheint trotzdem die Ursache „weak“.

Nur ein gültiger, aktueller Wert darf die aktive Schwachsignaldiagnose auslösen. Erhalte historische Daten mit klarer Kennzeichnung. Prüfe einen frischen Messwert mit −87 dBm, nur einen veralteten Wert, einen frischen starken Wert nach AP-Wechsel in beiden Reihenfolgen, fehlendes Signal und die Rückkehr nach einer fehlgeschlagenen Abfrage. Erhalte unabhängige Hinweise etwa zu einem pausierten Gerät. Prüfe dieselbe Regel im Panel in useAlerts.ts, simple/simpleModel.ts und simple/SimpleView.tsx für aktive Geräte, Zähler und Warnungen. Fehlende Daten dürfen weder eine Entwarnung noch eine Störung vortäuschen.

## C · P1 · Bedeutung der Netz-Ampel klären

Vergleiche internet_log.py, lamp_entities.py, lamp_model.py, tests/test_network_light.py, docs/network-light.md, Übersetzungen und die zugehörigen Automationen. Gib InternetLog zu den Zeitpunkten 1000 und 1060 jeweils ein erreichbares Gateway mit WAN-Link und einen erfolglosen externen Test ohne früheren Erfolg. Das Protokoll meldet „unmeasured“, der interne Zustand ist „no_test“, assess liefert mit Hauptrouter „green/ok“. Der bestehende Test verlangt dieses Grün ausdrücklich. Die Dokumentation knüpft Grün an eine Messung.

Erkläre die zwei möglichen Bedeutungen von Grün und ihre Folgen für Automationen. Meine Empfehlung ist, eine bestätigte Internetverbindung nur bei ausreichender Evidenz anzuzeigen. Unterscheide „no_test“, „unclear“ mit möglichen Verkehrsdaten und belegten Ausfall. Fehlende Messung allein begründet keinen roten Alarm. Falls die aktuelle Spezifikation den Konflikt noch nicht auflöst, lasse das Sensorverhalten unverändert, dokumentiere den Ist-Zustand und lege eine kurze Entscheidungsvorlage vor. Halte den strittigen Soll-Test getrennt von der regulären Suite. Bei bereits eindeutiger Entscheidung gleiche Tests, Dokumentation und Anzeige ab. Prüfe die Zeitverzögerungen, Wiederherstellung nach Neustart und bestehende Blueprints.

## D · P2 · Wochenbericht

Prüfe weekly_model._incidents. Ein kritischer Vorfall von Sonntag 23:59 bis Montag exakt 00:00 erscheint in der neuen Woche mit null Sekunden. Verwende für Zeitintervalle die Regel [Beginn, Ende). Prüfe Ende direkt davor, genau auf der Grenze und eine Sekunde danach, Beginn am Wochenanfang, übergreifende und noch offene Vorfälle. Bewahre echte Punktereignisse, falls unterstützt. Vergleiche Zähler, Gruppierung, Einzelansicht und Dauer beider benachbarter Wochen.

## E · P2 · Tagesverbrauch und Sommerzeit

In usage_model.day_rows wird die 80-Prozent-Grenze mit 86.400 Sekunden berechnet. Verwende die konfigurierte HA-Zeitzone und die Zeitstempeldifferenz zweier aufeinanderfolgender lokaler Mitternächte. Prüfe die Wiederverwendung von weekly_model.day_begin und beide Aufrufe in usage_views.py. Halte das Modell unabhängig von der Zeitzone des Testrechners.

Für Europe/Berlin müssen 19 gemessene Stunden am 29.03.2026 bei 23 Stunden Tageslänge ausreichen. 19,5 Stunden am 25.10.2026 bei 25 Stunden Tageslänge reichen nicht. Ergänze einen normalen Tag, exakt 80 Prozent, eine Sekunde darunter, UTC, mehrere Gateways, fehlende Zähler und den laufenden Tag. Prüfe auch die Auswahl der Vergleichstage.

## F · Unabhängige Nachprüfung

Verfolge die fachlichen Zustände vom Coordinator bis zu Panel, Entitäten und Wochenbericht. Prüfe gezielt, ob ein fehlgeschlagener Abruf fälschlich als Internetausfall erscheint, ob 31 verbundene Geräte allein eine Überlastmeldung auslösen und ob Vermutungen zu neuen Geräten oder unbestätigte Internetsperren als sicher dargestellt werden. Gib in „Einfach“ eine kurze Erklärung und den nächsten sicheren Schritt. Zeige im Expertenmodus die Grundlage der Aussage. Korrigiere bestätigte Anzeigefehler mit Tests und konsistenten Übersetzungen.

Kontrolliere die vorhandenen Schutzmechanismen mit lokalen Regressionstests für Admin, angemeldeten Standardnutzer, Panel-Freigabe an einem von vier Routern und Entladen des letzten Eintrags. Prüfe die bestehende Maskierung von Zugangsdaten in Diagnoseausgaben mit erfundenen Testwerten. Erhalte insbesondere die Freigabegrenzen für DHCP, Pause, Routerersatz und automatische Reparaturen. Prüfe Ressourcenfreigabe nach Reload, begrenzte Ereignisspeicher und ausbleibende zusätzliche SSH-Aufrufe. Simuliere normales Roaming, mehrere ESP32-Neuanmeldungen innerhalb von fünf Sekunden, AP-Neustart und Uplink-Ausfall. Unterscheide beobachtete Symptome und vermutete Ursachen. Kennzeichne fehlende Messquellen und offene Hardwaretests.

## Abschluss

Führe die Tests und Formatprüfungen der Projekt-CI aus. Bei Paneländerungen zusätzlich TypeScript, Frontendtests, Browserprüfungen und den vorgesehenen Build ausführen. Keine echte Installation. Nenne Befehle, Umgebung, bestandene, fehlgeschlagene und übersprungene Tests sowie Gründe. Vergleiche mit dem unveränderten Stand. Kontrolliere den Diff. Aktualisiere die betroffenen Dokumente und die vorhandene TODO-Liste ohne doppelte Einträge. Markiere Hardwareaufgaben erst nach einem tatsächlichen Gerätetest als erledigt.

Liefere pro Punkt Status, Beleg mit Datei und Zeile, Nutzerwirkung, Korrektur und Test vor und nach der Änderung. Trenne bestätigte Fehler, Produktentscheidungen und offene Prüfungen. Schließe mit einer kurzen deutschen Zusammenfassung, den verbleibenden Risiken und dem wichtigsten nächsten Schritt.
