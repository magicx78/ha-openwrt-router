# Qualitätsphase Q8 bis Q14

Sieben Arbeitspakete mit 30 Teilaufträgen einschließlich Bestandsaufnahme. Ausgangspunkt ist [v1.86.2](https://github.com/magicx78/ha-openwrt-router/tree/04c6004d8838d3d234606238b6570e5e3e787521). Der aktuelle Arbeitsstand wird zu Beginn geprüft.

## Start in Claude Code

Kopiere den folgenden Auftrag in Claude Code, während das Projekt geöffnet ist.

```text
Arbeite in magicx78/ha-openwrt-router. Prüfe den aktuellen Branch und schütze lokale Änderungen.
Falls docs/plans/qualitaet-q8-q14 fehlt, hole aus dem GitHub-Branch docs/qualitaet-q8-q14
nur diesen Ordner in den Arbeitsbaum. Bleibe auf meinem aktuellen Branch und überschreibe nichts.
Lies CLAUDE.md und docs/plans/qualitaet-q8-q14/Startprompt.txt und führe den Auftrag aus.
Beginne mit S0 und Q8. Bearbeite danach alle lokal möglichen Schritte bis Q14 selbstständig.
Aktualisiere nach jedem Schritt Fortschritt.md im Planordner. Antworte auf Deutsch.
Keine Eingriffe an echten Geräten, keine Commits, Pushes oder Veröffentlichungen.
```

Wenn die Arbeit schon begonnen hat, verwende stattdessen [Weiterarbeiten.txt](Weiterarbeiten.txt). Eine bereits ausgefüllte Fortschrittsdatei aufbewahren.

## Unterlagen

| Datei | Zweck |
|---|---|
| [Abarbeitungsplan](Abarbeitungsplan.md) | Reihenfolge, Prüfungen, betroffene Dateien und Abnahmekriterien |
| [Startprompt](Startprompt.txt) | Vollständiger Auftrag für die erste Sitzung |
| [Fortschritt](Fortschritt.md) | Arbeitsstand und Übergabe je Teilauftrag |
| [Nachprüfung Q1 bis Q7](Pruefpaket/Diagnosebericht.md) | Befunde und Quellen zur Referenzversion |
| [Zusatzprüfungen](Pruefpaket/Liesmich.md) | Python- und Browserfälle sowie Hinweise zur Ausführung |
| [Messwerte](Pruefpaket/Messwerte.txt) | Frühere Ergebnisse mit synthetischen Testdaten |
| [Messvorlage für 24 Stunden](Praxis-24h.csv) | Leere Vorlage für eine später freigegebene Praxisprüfung |

Die Zusatzprüfungen laufen separat. Einige beschreiben ein Verhalten, das bei der Referenzversion fehlte, und können dort erwartungsgemäß fehlschlagen. Neue Ergebnisse gehören mit dem jeweiligen Prüfstand in die Fortschrittsdatei.
