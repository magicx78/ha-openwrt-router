# Changelog

All notable changes to the OpenWrt Router integration will be documented in this file.

## [Unreleased]

## [1.87.2] - 2027-01-02

### Fixed

- **„Der Router ist gesichert“ steht nur noch da, wenn es bestätigt ist.** Bisher zählte auch eine leere oder unbrauchbare Antwort als
  Erfolg. Jetzt heißt es dann „nicht bestätigt“, und ein Knopf führt zur Versionsliste. Von selbst sichert das Panel
  nicht noch einmal. Eine fehlgeschlagene Sicherung heißt auch so und nicht mehr „nur ein Teil“. „Experte“ nennt das Ergebnis jetzt
  ebenfalls. ([docs/configuration-manager.md](docs/configuration-manager.md))
- **Router-Sicherungen: Ein alter Stand ist als alt erkennbar.** Lässt sich die Übersicht nicht neu laden, steht da, von wann sie ist, und
  „Neu laden“ holt sie neu.
- **Die Wartezeit nach einer zu frühen Sicherung gilt in „Einfach“ und „Experte“.** Der betroffene Router wartet in beiden Ansichten,
  und dort steht, ab wann es wieder geht. Die anderen Router lassen sich weiter sichern.
- **Protokoll: Lässt sich ein Teil nicht lesen, steht es jetzt da** ([docs/log.md](docs/log.md), „Beschädigte Datei“). War die Datei
  eines Tages beschädigt, leer oder nicht zu öffnen, fehlten ihre Meldungen ohne Hinweis, und die Zahlen galten als vollständig.
  Jetzt nennen „Protokoll“ und „Was ist passiert?“ die betroffenen Tage, und die KI bekommt den Grund
  (`days_partly_unreadable`). Was sich lesen lässt, bleibt sichtbar.
- **Protokoll: Eine fehlerhafte Zeile kostet nur sich selbst.** Eine einzige beschädigte Zeile konnte Suche und Zahlen für den ganzen
  Zeitraum abbrechen oder eine Summe verkleinern. Eine Datei mit unmöglichem Datum im Namen hielt das Aufräumen an.
- **Startassistent: Ziel, Port und Schutz der Verbindung stehen vor dem Passwort.** Der Schritt „Anmelden“ sagt jetzt wie die Karte „Entdeckt“,
  ob die Verbindung unverschlüsselt (HTTP) ist oder das Zertifikat ungeprüft bleibt (HTTPS). Mit „Verbindung selbst festlegen“ geht es zum vollen
  Formular, voreingestellt auf HTTPS mit Zertifikatsprüfung. ([docs/setup-guide.md](docs/setup-guide.md))
- **Abgelehntes Zertifikat wird beim Namen genannt.** Bisher stand dort nur „Verbindung zum Router nicht möglich“. Die Meldung sagt auch, dass das
  Passwort nicht gesendet wurde. Home Assistant wechselt nie von selbst zu einer Verbindung ohne Prüfung. ([docs/discovery.md](docs/discovery.md))

## [1.87.1] - 2027-01-02

### Fixed

- **Protokoll: „Ein Gerät löschen“ rührt eine beschädigte Datei nicht mehr an.** Ließ sich ein gepackter Tag nicht ganz
  lesen, schrieb Home Assistant ihn aus dem lesbaren Teil neu und meldete Erfolg. Dabei konnten Meldungen anderer Geräte
  verloren gehen oder die des gelöschten Geräts liegen bleiben. Jetzt bleibt die Datei, wie sie ist, und die Seite sagt „Nicht
  alles gelöscht“. Neue Meldungen kommen auch nicht mehr hinter eine beschädigte Stelle, wo sie niemand mehr fände.
- **Protokoll: Ein Eintrag zählt nur noch einmal.** Ließ sich ein Tag packen, seine Vorlage aber nicht entfernen, kam jeder
  Eintrag bei jedem Versuch noch einmal dazu. Schon entstandene Doppelte zeigt und zählt Home Assistant jetzt auch nur einmal.
  Außerdem hält eine Datei, die sich nicht packen lässt, die übrigen nicht mehr auf.
- **Protokoll: „Nicht eingeschaltet“ gilt jetzt auch nach einem Absturz** ([docs/log.md](docs/log.md)). Ließ sich ein Schalter nicht
  nachweislich speichern, blieb er zwar aus, das Ja konnte aber schon in der Datei stehen. Endete Home Assistant, bevor es das
  zurücknehmen konnte, durfte die KI nach dem Neustart mitlesen. Jetzt steht zuerst nur der Wunsch in der Datei und erst nach dem
  Beleg das Ja. Das gilt für alle drei Schalter und auch, wenn du einschaltest, während Home Assistant gerade beendet wird.
- **Protokoll: Lässt sich nicht feststellen, was gespeichert ist, sagt das Panel genau das:** „Nicht eingeschaltet, aber unklar
  gespeichert“.
- **Gefundener Router: Ziel und Verbindungsart stehen vor dem Passwort.** Das Fenster unter „Entdeckt“ nennt Adresse, Port und ob die
  Verbindung unverschlüsselt (HTTP) oder ohne Zertifikatsprüfung (HTTPS) ist. Mit „Verbindung selbst festlegen“ geht es von dort zum
  vollen Formular, voreingestellt auf HTTPS mit Zertifikatsprüfung. ([docs/discovery.md](docs/discovery.md))
- **Protokollwahl beim Hinzufügen von Hand** erscheint in der Sprache des Nutzers, bisher immer auf Deutsch.
- **INSTALL.md** verweist bei SSH und Fehlersuche auf die aktuelle Anleitung. Neu dort: „Host-Schlüssel bestätigen“. ([docs/setup-guide.md](docs/setup-guide.md))
- **Mit der Tastatur bleibt man im Dialog.** Beim Exportieren und beim Vorbereiten einer Wiederherstellung führten Tab und
  Umschalt+Tab auf die Seite dahinter, und Escape schloss den Dialog nicht mehr. Jetzt läuft der Fokus im Dialog herum, Escape
  schließt ihn, und der Fokus ist wieder am Knopf. Das gilt für alle Dialoge in „Konfiguration“.
- **„Jetzt sichern“ wartet an jeder Stelle.** Kam eine Sicherung zu früh, war bei einem Router ohne Sicherungen nur der obere der beiden
  Knöpfe gesperrt. Jetzt sind beide bis zum Ende der Wartezeit gesperrt, auch wenn man den Router schließt und wieder öffnet.
  Von selbst startet danach nichts.
- **Zwei schnelle Tipps starten nichts mehr, was eben erst erschienen ist.** In „Konfiguration“ startete der zweite Tipp auf
  einen Router am Handy eine Sicherung, bei „Neue Geräte“ übersprang er die Frage nach dem Namen.
- **„Konfiguration“ mit der Tastatur:** Beim Exportieren und beim Vorbereiten einer Wiederherstellung bleibt der Fokus nach
  jedem Schritt im Dialog. Vorher ging er verloren, und Escape schloss den Dialog nicht mehr.

## [1.87.0] - 2027-01-01

### Added

- **„Einfach“ sagt, wie alt die Geräteliste ist.** Über der Liste steht, wann die Router zuletzt gefragt wurden. Mit dem
  Modul Client-Stabilität steht bei einem Gerät außerdem, wie oft es seit der vorigen vollen Stunde kurz weg war. Dafür
  wird kein Router zusätzlich gefragt. Beschreibung: [docs/status-claims.md](docs/status-claims.md).
- **Die Warnung „Anschluss fast voll“ rechnet mit deinem Tarif.** In den Optionen des Hauptrouters gibt es zwei neue
  Felder für Download und Upload in Mbit/s. Ohne Eintrag bleibt alles wie bisher: Dann zählt die Geschwindigkeit der
  WAN-Buchse. Beschreibung: [docs/router-options.md](docs/router-options.md).
- **Eine gemeinsame Störung ist eine Meldung.** Antworten mehrere Router nicht und hängen sie hintereinander oder an
  einem Switch, nennen „Einfach“ und die Dashboard-Karten die gemeinsame Stelle in einem Satz. Die einzelnen Meldungen
  stehen eingeklappt darunter. Das geht auch ohne Network Intelligence.

### Changed

- **WLAN-Passwort: „Aus“ braucht einen Beleg.** Ausgelassen wird nur, was in den Einstellungen ausgeschaltet, von Hand
  angehalten oder dessen Netz abgeschaltet ist. Ein Funkmodul, das nach mehreren Versuchen aufgegeben hat, ein WLAN ohne
  vorhandenes Funkmodul und ein WLAN über mehrere Funkmodule (Wi-Fi 7 MLO) verhindern die Änderung jetzt. Bisher blieben
  sie unbemerkt unbeobachtet.
- **Der Firmware-Test auf echtem OpenWrt fragt beim Lesen von Paketlisten und Paketen bis zu dreimal nach,** wenn ein
  Server von OpenWrt stolpert. Hält der Fehler an, bleibt der Lauf rot und das Release zu. Aufträge, Abbilder und
  Installationen werden nie wiederholt. Beschreibung: [docs/release-ablauf.md](docs/release-ablauf.md).
- **Ein Release wartet jetzt auf alle Prüfungen genau des Stands, der veröffentlicht wird** (Qualitätsphase Q13). Bisher
  wartete es nur auf drei eigene Läufe; v1.86.2 war schon veröffentlicht, als der Lauf mit Python 3.13 noch lief. Jetzt
  zählen beide Python-Läufe, die niedrigste unterstützte Home-Assistant-Version, SNMP-Untergrenze, Panel,
  Browser-Abläufe, KI-Zugang mit MCP, hassfest und HACS, dazu die OpenWrt-VM und die Home-Assistant-Beta, wenn die
  Änderungen seit dem letzten Release sie betreffen. Der Tag zeigt auf den geprüften Commit, nicht mehr auf den Namen
  `main`; ein vorhandener Tag wird nie verschoben. Für Nutzer ändert sich nichts an der Integration.
  Beschreibung: [docs/release-ablauf.md](docs/release-ablauf.md).
- **Die niedrigste unterstützte Home-Assistant-Version (2026.2.0 aus `hacs.json`) wird jetzt genau geprüft**, nicht nur
  die letzte Version derselben Reihe. Sie besteht die volle Testsuite.

- **WLAN-Passwort: Ein eingeschaltetes WLAN, das dauerhaft nicht sendet, verhindert die Änderung.** Früher lief sie
  durch und ließ dieses WLAN unbeobachtet. Abhilfe steht in der Meldung und in
  [docs/wifi-password.md](docs/wifi-password.md): das WLAN aus- und wieder einschalten.

### Fixed

- **Eine abgelehnte Verlängerung gilt auch nach einem Absturz nicht.** Konnte Home Assistant beim Verlängern eines
  befristeten Zugangs die gespeicherte Zeit nicht zurücklesen, lehnte es ab, die längere Zeit stand aber bis zu einer
  Minute in der Datei. Nach einem Absturz in dieser Minute blieb der Zugang länger offen. Jetzt zählt dann immer das
  bisherige Ende. Ist die längere Zeit angenommen, aber noch nicht sicher gespeichert, sagt der Schalter das.
  Beschreibung: [docs/remote-access.md](docs/remote-access.md).
- **WLAN-Passwort: Sagt ein Router nicht vollständig, welche WLANs senden, ändert sich nichts mehr.** Fehlte in seiner
  Auskunft ein WLAN oder kam sie gar nicht, galt dieses WLAN als ausgeschaltet und wurde nicht beobachtet. Neben einem
  Mesh konnte es nach dem Rückweg stumm bleiben, obwohl „zurückgesetzt“ gemeldet wurde. Jetzt wartet der Router bis zu
  zwölf Sekunden und lehnt dann ab. Home Assistant speichert nur, wenn nach dem Umstellen genau so viele WLANs senden,
  wie vorher beobachtet wurden. Beschreibung: [docs/wifi-password.md](docs/wifi-password.md).
- **Protokoll: Ausschalten wird nicht mehr bestätigt, solange Home Assistant die Einstellungsdatei nicht erreicht**
  ([docs/log.md](docs/log.md)). War der Speicher in diesem Moment nicht zugänglich, meldete das Panel Erfolg, und nach einem Neustart
  konnte „KI darf mitlesen“ wieder an sein. Jetzt ist der Schalter sofort aus, das Panel sagt, dass es noch nicht gespeichert ist, und
  Home Assistant holt es nach. Das gilt für alle drei Schalter.
- **Protokoll: „Gelöscht“ steht nur noch da, wenn es stimmt.** Ließ sich eine Datei nicht entfernen, sagt das Panel jetzt „Nicht alles
  gelöscht“. Bleibt etwas von einem entfernten Router liegen, versucht Home Assistant es weiter, bis es neu startet. Danach
  nennt das Panel den Rest, und „Alles löschen“ entfernt ihn.
- **Protokoll: Gelöschte Einträge kommen nach einem Absturz nicht wieder.** Ein Eintrag, der gelöscht wurde, bevor er gespeichert war,
  wurde nach einem Absturz noch einmal vom Router gelesen.
- **Protokoll: Die Zusammenfassung für die KI zählt nichts doppelt,** wenn gerade gespeichert wird.
- **Protokoll: keine doppelten Einträge nach dem Neuladen eines Routers,** wenn eine alte Abfrage erst danach fertig wurde.
- **Ausgeschaltet bleibt ausgeschaltet.** Kam nach dem Ausschalten der WLAN-Nachtruhe noch eine Antwort von vorher an, zeigte
  die Karte sie wieder als eingeschaltet, obwohl sie aus war. Solche Antworten zählen jetzt nicht mehr. Dasselbe gilt für alle
  Karten, die lesen und schalten, zum Beispiel Internet-Pause, Urlaubsmodus, Protokoll, Änderungen, Neue Geräte, Internet-Nutzung,
  Wochenbericht und Verbindung der Router.
- **„hängt an ihm“ steht nur noch da, wenn es belegt ist.** Antworteten Hauptrouter und ein weiterer Router nicht, nannte das
  Panel den Hauptrouter auch dann als gemeinsame Stelle, wenn niemand wusste, woran der andere hängt. Jetzt sind es zwei
  Meldungen. Die Dashboard-Karten sagen in dem Fall „Verbindungsweg unbekannt“.
- **Keine Warnung „Anschluss fast voll“ bei getrennter Leitung.** Der Wert stammte aus der Zeit davor. Außerdem warnt das Panel
  jetzt wie beschrieben ab genau 90 %, nicht erst darüber.
- **Ein neu geladener Router wird nicht mehr von der verspäteten Antwort seiner alten Anmeldung gestört.** Endete eine
  alte Abfrage erst nach dem Neuladen mit einem Fehler, startete das Internet-Protokoll eine überflüssige
  Internetprüfung, und ihr Ergebnis floss in das Protokoll ein. Auch ein Ausfall oder ein Reparaturhinweis konnte so
  noch im Namen des neuen Eintrags gemeldet werden. Jetzt zählt nur die aktuelle Anmeldung.
  Beschreibung: [docs/internet-log.md](docs/internet-log.md).
- **Internet-Protokoll: Ein gerade entladener Router zählt nicht mehr mit.** Endete eine Abfrage erst nach dem Entladen
  oder Neuladen eines Routers, galt er im Internet-Protokoll wieder als Hauptrouter, und Home Assistant startete für
  ihn einen eigenen Internet-Test. Solche späten Ergebnisse werden jetzt verworfen.
- **Protokoll: Ohne geladenen Router hört Home Assistant nicht mehr auf dem UDP-Port** ([docs/log.md](docs/log.md)).
  Bisher blieb der Empfänger offen, bis Home Assistant endete. Jetzt gibt er den Port mit dem letzten Router frei und
  öffnet ihn mit dem nächsten wieder.
- **Automatische Kanalwahl: Eine Nacht ohne geladenen Router schreibt keinen Eintrag mehr.** Bisher stand dann jede
  Nacht „unvollständig“ in der Liste. Antwortet ein geladener Router nicht, steht das weiter dort.
- **WLAN-Abstimmung: Eine abgelehnte Änderung wird jetzt auch vorgelesen.** Die Meldung stand schon da, ein
  Vorleseprogramm sagte sie aber nicht an.
- **WLAN-Nachtruhe fragt einen entladenen Router nicht mehr ab**, wenn ein Schaltbefehl erst nach dem Entladen fertig wird.
- **Fünf weitere Karten laden nicht mehr doppelt.** Internet-Pause, Änderungen, WLAN-Nachtruhe, Urlaubsmodus und Neue
  Geräte starten keinen Abruf neben einem, der noch offen ist. Eine späte, überholte Antwort ersetzt keine neuere mehr.
- **Keine Antwort heißt auch in diesen Karten nicht „gescheitert“.** Bricht die Verbindung bei einer Änderung ab oder
  meldet ein Proxy 502 oder 504, steht dort jetzt „noch keine Bestätigung“ mit dem Rat, zuerst nachzusehen. Das gilt für
  Änderungen, Portfreigaben, VPN-Geräte, WLAN-Nachtruhe, Urlaubsmodus, Neue Geräte, Internet-Pause, WLAN-Passwort, Firewall,
  DHCP und Router ersetzen. Bisher stand dort „versuche es noch einmal“, obwohl die Änderung angekommen sein konnte.
- **Fragen in der WLAN-Abstimmung mit der Tastatur.** Vor „Nachbar-WLANs suchen“ und „Automatische Kanalwahl einschalten“
  liegt der Fokus jetzt in der Frage, Escape bricht ab, und danach liegt er wieder auf dem Knopf. Der Dialog
  „Verschlüsselung einrichten“ schließt mit Escape, solange noch nichts getippt ist.
- **„Für eine Zeit öffnen“ öffnet nur noch, wenn das Ende wirklich gespeichert ist** ([docs/remote-access.md](docs/remote-access.md),
  [docs/port-openings.md](docs/port-openings.md), [docs/vpn-devices.md](docs/vpn-devices.md)). Bis Home Assistant 2026.12
  schreibt Home Assistant einen Schreibfehler (Speicher voll) nur ins Protokoll. Die Integration hielt das Ende dann für
  gespeichert und öffnete VPN oder Portfreigabe. Nach einem Neustart von Home Assistant war das Ende weg und der Zugang
  blieb offen. Jetzt liest Home Assistant die Datei nach dem Schreiben noch einmal. Steht das Ende nicht darin, wird nicht
  geöffnet, der Schalter meldet „Home Assistant kann gerade nicht speichern“, und ein Ende von vorher gilt weiter. Dasselbe
  gilt für die Kopie einer gelöschten Portfreigabe und den Eintrag eines neuen VPN-Geräts: ohne sie ändert sich am Router
  nichts. Geht der Speicher wieder, öffnet nichts von selbst.
- **Von Hand schalten und „für eine Zeit öffnen“ überholen sich nicht mehr.** Wer einen Zugang von Hand ausschaltete,
  während gerade ein Ende gespeichert wurde, konnte einen offenen Zugang ohne Ende bekommen. Aufträge für denselben
  Schalter laufen jetzt nacheinander, und ein altes Ende schließt keinen Zugang mehr, der gerade verlängert wurde.
- **Protokoll: Ein Nein gilt sofort, ein Ja erst, wenn es gespeichert ist** ([docs/log.md](docs/log.md)). Konnte Home
  Assistant nicht speichern, zum Beispiel bei voller Platte, meldete das Panel beim Ausschalten von „Router-Meldungen
  aufheben“, „Auch Kommen und Gehen der Geräte“ oder „KI darf mitlesen“ trotzdem Erfolg, und nach einem Neustart war die Funktion
  wieder an. Jetzt ist die Funktion sofort aus und bleibt es, solange Home Assistant läuft. Das Panel sagt: „Jetzt
  ausgeschaltet. Nach einem Neustart kann die Funktion wieder aktiv sein.“ Home Assistant versucht es nach einer Minute
  und danach mit jedem Schreiben des Protokolls erneut, der Hinweis verschwindet erst, wenn das Nein wirklich auf der
  Platte steht. Einschalten geht nur noch, wenn es gespeichert werden konnte; sonst bleibt alles aus und das Panel sagt
  es. Ein Aufruf der KI, der beim Ausschalten gerade läuft, bekommt nichts mehr. Die Grenze: Schreibt die Platte bis zum
  Ende von Home Assistant nie, kann die alte Datei die Funktion nach dem Neustart wieder einschalten.
- **Protokoll: „Ein Gerät löschen“ sagt, wenn es ältere Einträge nicht prüfen kann.** Geht die Einstellungsdatei des
  Protokolls verloren, kann Home Assistant ältere Einträge keinem Gerät mehr zuordnen. Bisher meldete das Löschen dann
  „0 Einträge“, als wäre alles weg. Jetzt steht ein Hinweis in den Einstellungen des Protokolls, und nach dem Löschen
  heißt es, dass ältere Einträge nicht geprüft werden konnten und „Alles löschen“ sie sicher entfernt. Der Hinweis endet
  von selbst nach 90 Tagen, dann sind die alten Einträge abgelaufen.
- **Protokoll: Die Grenze von 10 000 Einträgen je Router und Tag gilt auch über einen Neustart.** Bisher begann sie nach
  jedem Neustart von Home Assistant neu.
- **Protokoll: keine doppelten Einträge nach einem Abbruch.** Brach Home Assistant zwischen dem Schreiben der Einträge und
  dem Merken der Lesestelle ab, standen die letzten Meldungen danach doppelt im Protokoll. Die Lesestelle wird jetzt
  zusammen mit den Einträgen geschrieben. Eine Tagesdatei bekommt einen Teil ganz oder gar nicht.
- **Protokoll: „Schreiben fehlgeschlagen“ und „Einstellung nicht gespeichert“ sind getrennte Hinweise.** Die Antwort der
  Einstellungen nennt dafür `problems` als Liste; `problem` bleibt als erster Eintrag.
- **Router-Sicherungen: Beim Neuladen eines einzelnen Routers blieb seine Prüfung hängen.** Wurde einer von mehreren
  Routern entladen oder neu geladen, während Home Assistant gerade prüfte, was der Router für Sicherungen kann, lief
  dieser eine lesende Aufruf weiter, bis der Router antwortete oder 60 Sekunden um waren. Kam der Router vorher zurück,
  wartete seine neue Prüfung so lange. Jetzt endet die Prüfung mit dem Entladen, und der Router wird nach dem Neuladen
  sofort neu geprüft. Eine Antwort, die trotzdem noch spät eintrifft, wird verworfen (neuer Zähler `probes_void` in der
  Diagnose). Die anderen Router merken davon nichts.
- **WLAN-Passwort: Ein WLAN, das beim Vorbereiten gerade erst startet, wird nicht mehr übersehen.** Bisher merkte sich der
  Router nur die WLANs, die in diesem Augenblick schon sendeten. Ein startendes WLAN wurde danach weder geprüft noch neu
  angestoßen und konnte neben einem Mesh nach dem Rückweg stumm bleiben. Jetzt wartet der Router bis zu zwölf Sekunden.
  Sendet das WLAN dann noch nicht, lehnt er ab, bevor sich etwas ändert, mit dem Hinweis „Dort startet ein WLAN gerade
  oder sendet nicht“. Was mit Absicht aus ist (ausgeschaltetes WLAN, ausgeschaltetes oder von Hand angehaltenes
  Funkmodul), bleibt aus und hält nichts auf.
- **Portfreigaben: nur noch eine Kopie in „Gelöscht“.** Blieb die Antwort des Routers auf ein Löschen aus und die Freigabe
  war noch da, legte ein zweites Löschen eine zweite Kopie an; eine davon ließ sich nie zurückholen. Jetzt ersetzt das
  bestätigte Löschen die ältere Kopie derselben Freigabe.
- **Liste „Kabelgeräte und ausgeschaltete Geräte“ zeigt immer den neuesten Stand** ([docs/panel-look.md](docs/panel-look.md)).
  Antwortete Home Assistant langsam, startete die Liste bei jeder Aktualisierung des Panels einen weiteren Abruf. Kam die
  ältere Antwort zuletzt, stand wieder die alte Liste da. Jetzt läuft nur ein Abruf zur selben Zeit, eine überholte Antwort
  wird verworfen, und beim Schließen der Liste endet der offene Abruf. Kommt 90 Sekunden keine Antwort, steht dort ein Satz
  mit „Erneut versuchen“; eine schon gezeigte Liste bleibt dabei stehen.
- **Ein Auftrag ohne Antwort heißt nicht mehr „gescheitert“** ([docs/panel-look.md](docs/panel-look.md), „Zustand einer
  Aktion“). Antwortete Home Assistant auf „Aufwecken“ oder auf das Speichern eines Gerätenamens mit 502 oder 504, oder brach
  die Verbindung ab, riet das Panel „Versuche es in einer Minute noch einmal“ und bot „Erneut versuchen“ an, obwohl der Auftrag
  vielleicht schon ausgeführt war. Jetzt steht dort „Home Assistant hat noch keine Bestätigung geliefert. Prüfe zuerst, ob
  das Gerät schon aufgewacht ist.“ ohne Knopf zum Wiederholen. Eine klare Ablehnung (zum Beispiel 403 oder 500) behält ihren
  Grund und den Knopf. Das gilt für alle Karten mit dem gemeinsamen Zustand: „Aufwecken“, Notfallblatt und Aufzeichnung im
  Protokoll.
- **Enterprise-Reiter und Internet-Protokoll warten nicht mehr endlos** ([docs/panel-look.md](docs/panel-look.md)).
  Konfiguration, WiFi Intelligence, Zeitreise, Traffic Analytics, Netzwerkdiagnose, Security Center und das
  Internet-Protokoll geben eine lesende Anfrage nach 90 Sekunden auf und zeigen „Home Assistant braucht zu lange für die
  Antwort. Versuche es in einer Minute noch einmal.“ mit „Erneut versuchen“. Vorher stand dort „wird geladen“, solange keine
  Antwort kam. WiFi Intelligence, Traffic Analytics und die Zeitreise starteten dabei jede Minute einen weiteren Abruf neben
  dem offenen; das ist vorbei. Schreibende Aufträge haben weiter keine Zeitgrenze.

## [1.86.2] - 2026-12-31

### Fixed

- **Portfreigaben, VPN-Geräte und „für eine Zeit öffnen“: Bei voller Platte stimmt die Meldung** (Home Assistant ab 2027.1,
  [docs/port-openings.md](docs/port-openings.md), [docs/vpn-devices.md](docs/vpn-devices.md),
  [docs/remote-access.md](docs/remote-access.md)). Konnte Home Assistant nach einer Änderung nicht speichern, meldete das
  Panel „Auf dem Router läuft gerade etwas anderes“, obwohl der Router die Änderung schon hatte, zum Beispiel eine gelöschte
  Portfreigabe oder ein entferntes VPN-Gerät. Auch ein Schalter meldete einen Fehler, obwohl er geschaltet hatte. Jetzt zählt
  die Antwort des Routers, und Home Assistant schreibt eine Minute später noch einmal. Lässt sich dagegen schon vor der
  Änderung nicht speichern, was für den Rückweg nötig ist (das Ende der Zeit, die Kopie einer gelöschten Freigabe, der Eintrag
  eines neuen VPN-Geräts), wird der Router gar nicht angefasst, und das Panel sagt: „Home Assistant kann gerade nicht
  speichern, vielleicht ist der Speicher voll. Am Router wurde nichts geändert.“
- **Eine volle Platte stört auch die übrigen Speicher nicht mehr** (Home Assistant ab 2027.1). Beim Entladen und Entfernen
  eines Routers gibt es dafür nur noch eine Warnung im Protokoll von Home Assistant. Ein Gerätename oder eine Einstellung der
  Internet-Nutzung, die nicht gespeichert werden konnte, gilt danach auch nicht mehr bis zum Neustart. Die tägliche Frage
  nach neuen OpenWrt-Versionen wird wegen eines Schreibfehlers nicht schon nach sechs Stunden wiederholt. Kann das Protokoll
  seinen Stand nicht speichern, zeigt es seinen bekannten Hinweis „Schreiben fehlgeschlagen“; Gelöschtes bleibt gelöscht.

## [1.86.1] - 2026-12-31

### Fixed

- **Protokoll: keine Adresse eines eigenen Geräts mehr in der Datei** ([docs/log.md](docs/log.md)). Wies die Firewall ein Gerät
  mit öffentlicher IPv6-Adresse ab oder meldete es sich damit falsch am Router an, stand die ganze Adresse im Protokoll, in ihr
  kann die MAC-Adresse stecken. Jetzt bleibt von einer IPv6-Adresse nur das Netz. Bereits gespeicherte Zeilen ändern sich nicht,
  „Alles löschen“ entfernt sie.
- **Protokoll: „Ein Gerät löschen“ gilt auch für Zeilen, die gerade erst über UDP ankamen.** Bisher konnte aus einer solchen Zeile
  nach dem Löschen noch ein Eintrag zu dem Gerät werden.
- **Protokoll: Die Fristen und die 50 MB gelten auch bei voller Festplatte.** Ließ sich ein alter Tag nicht packen, wurde bisher
  auch nichts Altes gelöscht. Eine nach einem Absturz halb geschriebene Datei wird jetzt mitgezählt und entfernt.
- **Firewall: Ein Router, bei dem unklar ist, ob die Probe läuft, gilt nicht mehr als unverändert**
  ([docs/firewall.md](docs/firewall.md)). Gingen die Antwort auf die Probe und die Nachfrage danach beide verloren, stand der
  Router auf „Fehler“ und der Lauf auf „nichts geändert“, obwohl die neuen Regeln dort bis zu drei Minuten gelten konnten.
  Jetzt wird er mit den anderen zurückgenommen und steht am Ende auf „alte Regeln“ oder „unklar“.
- **WLAN-Passwort: Bei einem gemischten Ende stimmt die Liste „Änderungen“ je Router**
  ([docs/wifi-password.md](docs/wifi-password.md)). Hatte ein Router das neue Passwort gespeichert und ein anderer nicht,
  stand die Änderung bei beiden als misslungen.
- **Eine volle Platte in Home Assistant bringt keine Änderung am Router mehr durcheinander.** Ab Home Assistant 2027.1
  meldet das Speichern einen Schreibfehler, statt ihn nur zu protokollieren. Firewall, WLAN-Passwort, feste Adressen,
  Router-Updates und „Router ersetzen“ brachen dadurch mitten im Lauf ab: Eine Firewall-Änderung endete mit „Selbstheilung
  läuft“, ein Router-Update blieb zwischen zwei Schritten stehen. Jetzt läuft die Änderung mit Bestätigung oder Rückweg zu
  Ende, und im Protokoll von Home Assistant steht eine Warnung.
- **Selbstheilung mit Home Assistant 2027.1 geprüft** ([docs/self-healing.md](docs/self-healing.md)): Home Assistant meldet
  einen Schreibfehler beim Speichern ab 2027.1 selbst, vorher stand er nur im Log. Die Selbstheilung fasst den Router in
  beiden Fällen nicht an. Die Tests decken jetzt beide Wege ab (Issue 361).
- **Ausgeschaltete WLANs stehen nicht mehr wie laufende da** ([docs/status-claims.md](docs/status-claims.md), Abschnitt
  „WLAN-Netze: aus, still oder unbekannt“). Die Dashboard-Karte zählte ein ausgeschaltetes Netz als „4 Router“ und nannte
  seinen eingestellten Kanal; auch ein Router, der nicht antwortet, zählte als sendend. Jetzt steht dort zum Beispiel
  „3 Router · 1 antwortet nicht · 5 GHz“ oder „ausgeschaltet“. In der Topologie steht bei einem ausgeschalteten Netz „aus“
  statt des Kanals, und die WLAN-Lampen im Router-Bild leuchten nur für eingeschaltete Netze. Ein Netz ohne Verkehr gilt
  weiter als an.
- **Getrennte Leitung ist überall gleich schlimm.** Meldet der Hauptrouter „getrennt“ und der Internet-Test bekommt keine
  Antwort, sagte „Einfach“ schon „Kein Internet“, die Liste „Alarme“ und die Dashboard-Karte führten es aber nur als
  Warnung. Die Regel `gw-ping-null` ist in diesem Fall jetzt kritisch, mit dem Text „Kein Internet: Der Hauptrouter meldet
  keine Verbindung zum Anbieter (WAN getrennt)“. Die Kennung bleibt gleich.
- **KI-Zugang:** `router_detail` nennt je WLAN-Schnittstelle `enabled` und stellt eingeschaltete nach vorn, damit ein
  ausgeschaltetes Netz kein laufendes aus der Liste drängt. `radio_plan` nennt Namen und Sendeleistung ausgeschalteter
  Netze nicht mehr als die des Funkmoduls ([docs/llm-connector.md](docs/llm-connector.md)).
- **„Router richtig aufstellen“: Zwei schnelle Tipps auf „Löschen“ senden nur noch einen Auftrag.** Bisher gingen zwei
  gleiche Aufträge an Home Assistant, auch bei „Alle Räume löschen“. Verloren ging dabei nichts,
  der zweite Auftrag war nur überflüssig.
- **„Neue Geräte“: Ein Doppelklick auf „Anderes Gerät, erlauben“ erlaubt das Gerät nicht mehr sofort.** Die Zeile machte
  dem Formular Platz, und der zweite Klick traf dort „Erlauben“, bevor die Frage nach dem Namen zu lesen war. Jetzt bleibt
  die Frage stehen, bis du sie mit einem eigenen Klick beantwortest. Dasselbe gilt für „Gäste-WLAN“ und „Internet sperren“
  in dieser Zeile.

### Changed (nur für Entwickler)

- Browser-Abläufe: 29 statt 23 ([docs/browser-tests.md](docs/browser-tests.md)). Neu sind C1 bis C6: keine Antwort beim
  Laden, keine Antwort für eine Karte, zweiter Tipp, späte Antwort, „Raum löschen“ doppelt, Doppelklick auf „erlauben“.
  `tests/browser/kit.mjs` kann Antworten festhalten (`held()`), bis der Test sie freigibt.
- Die Warnung „coroutine 'ConfigurationManager._async_probe_loop' was never awaited“ in den Testläufen ist weg. Sie kam aus
  zwei Tests mit einem nachgebauten Home Assistant, nicht aus der Integration. Ein Wächter nennt künftig den verursachenden
  Test, und `tests/test_background_leftovers_q2.py` zählt, was nach dem Entladen übrig bleibt: nichts.
- Abschluss der Qualitätsphase mit Freigabeempfehlung und Praxisplan:
  [docs/plans/2026-12-31-qualitaetsphase-abschluss.md](docs/plans/2026-12-31-qualitaetsphase-abschluss.md).

## [1.86.0] - 2026-12-31

### Added

- **Gemeinsames Protokoll** ([docs/log.md](docs/log.md)): eine Seite für Router-Meldungen, Änderungen, Internet-Ausfälle und
  Störungen, mit Suche, Filter und CSV. In „Experte“ heißt der Tab „Zeitreise“ jetzt „Protokoll“, die Zeitreise ist darin ein
  Bereich. In „Einfach“ gibt es dazu „Was ist passiert?“ in Alltagssprache. Nur für Administratoren.
- **Router-Meldungen aufheben** (ab Werk aus): Home Assistant behält sie auch nach einem Neustart des Routers, Warnungen 90 Tage,
  höchstens 50 MB, ohne Passwörter, Adressen und Namen deiner Geräte. Wann Geräte kommen und gehen, nur mit eigenem Schalter.
- **Eine KI darf im Protokoll lesen**, wenn du es dort erlaubst (ab Werk aus): zwei neue Werkzeuge des
  [LLM-Konnektors](docs/llm-connector.md), `log_summary` und `log_search`.
- **Ansicht „Experte“: Listen sortieren.** „Clients“ und „Geräte“ lassen sich nach Name, Signal, Status und mehr ordnen, der Pfeil
  daneben dreht die Reihenfolge um. In „Stabilität“ genügt ein Klick auf die Spalte ([docs/panel-views.md](docs/panel-views.md)).
- **Clients, Geräte und Alarme als CSV speichern**, so wie sie gerade gefiltert und sortiert sind. Die Datei entsteht im Browser,
  ohne Abfrage der Router. Besitzer und Notizen stehen nicht darin.
- **„Einfach“ beantwortet zwei Fragen mehr** ([docs/panel-views.md](docs/panel-views.md)): „Geht mein WLAN?“ hat eine eigene
  Kachel, und unter dem Zustand steht „Du musst nichts tun.“ oder „Bitte sieh dir unten 2 Dinge an.“
- **„Was möchtest du tun?“ in „Einfach“:** sieben Aufgaben in Alltagssprache, zum Beispiel „Mein WLAN ist langsam“ oder „Besuch
  ins WLAN lassen“. Ein Tipp öffnet die passende Stelle auf der Seite.
- **„Alle Router jetzt sichern“ in „Einfach“** ([docs/configuration-manager.md](docs/configuration-manager.md)): Bisher ging das
  nur in „Experte“, je Router einzeln.
- **Von „Einfach“ direkt zur passenden Stelle in „Experte“** ([docs/panel-views.md](docs/panel-views.md)): In jeder geöffneten Zeile
  steht „In „Experte“ öffnen“, wenn es dort mehr gibt. Heißt der Tab dort anders, nennt er oben den Namen aus „Einfach“.
- **Fachwörter in „Einfach“ erklären sich** ([docs/panel-glossary.md](docs/panel-glossary.md)): Unter jeder geöffneten Karte steht
  „Begriffe:“ mit den Wörtern, die darin vorkommen. Neu erklärt sind Firewall, Port-Nummer, SSH, WireGuard, Backup, RSSI, LuCI,
  WPA2, WPA3 und die Rechte am Router (rpcd, ACL).
- **Eigene Seite zur WLAN-Funkanalyse:** wann sie sich lohnt, was die Werte bedeuten und was sie den Router kostet
  ([docs/wifi-rf.md](docs/wifi-rf.md)).

### Changed

- **Zustandsmeldungen sagen nur noch, was gemessen ist** ([docs/status-claims.md](docs/status-claims.md)). Vier Dinge sind
  jetzt getrennt: ob ein Router antwortet, ob sein Anschluss verbunden ist, ob das Internet antwortet, und wie alt die Angabe
  ist.
  - Antwortet der Hauptrouter Home Assistant nicht, steht nicht mehr „Kein Internet“ da. Sieht ein anderer Router das
    Internet, heißt es „Internet läuft“. Sonst prüft Home Assistant einmal selbst, ohne einen Router zu fragen. Gibt es keine
    aktuelle Prüfung, steht da „Ungeprüft“. Das gilt für „Einfach“, „Experte“, die Dashboard-Karten, das Internet-Protokoll
    und die Netz-Ampel.
  - Geräte an einem Router ohne Antwort heißen „zuletzt gesehen“ statt „verbunden“ und werden getrennt gezählt. Ihr letzter
    Empfang löst keinen Hinweis mehr aus. Last, Speicher und Durchsatz dieses Routers gelten als unbekannt.
  - „Router überlastet“ wegen vieler Geräte heißt jetzt „Viele Geräte … (kein Nachweis für Last)“ und ist ein Hinweis.
  - Die Warnung zur Auslastung des Internetanschlusses rechnet mit der Geschwindigkeit der WAN-Buchse statt mit festen
    900 Mbit/s. Ist sie unbekannt, gibt es keine Warnung.
  - Die Kennungen der Meldungen (`gw-wan-offline`, `gw-ping-null`, `gw-wan-traffic-high`, `ap-overloaded-…`) sind gleich
    geblieben.
- **Neue Geräte: eine Vermutung ist keine Entwarnung** ([docs/new-devices.md](docs/new-devices.md)). Passt nur der Name zu einem
  bekannten Gerät, steht da „Möglicherweise ein bekanntes Gerät: bitte prüfen“ statt „Kein fremdes Gerät“. Der Knopf heißt
  „Sperren“ nur, wenn wirklich gesperrt werden kann, sonst „Nur vermerken“. „Internet gesperrt, vom Router bestätigt“ steht erst
  nach der Rückmeldung des Routers da.
- **„Mein Internet geht nicht“ rät nie zum Stromziehen, während ein Router ein Update installiert**
  ([docs/internet-help.md](docs/internet-help.md)). Dann heißt es: warten, Strom dran lassen. Auch sonst steht der Rat nur noch
  mit dem Zusatz da, dass gerade kein Update laufen darf. Stammt der Ort des Geräts von vor einer fehlgeschlagenen Abfrage,
  heißt es „zuletzt im WLAN von …, Empfang nicht neu gemessen“.
- **Fehlermeldungen im Panel in Alltagssprache.** Lädt das Panel nicht, stand dort bisher „Topology load failed: HTTP 500“. Jetzt
  steht da, was los ist und was zu tun ist; die technische Angabe lässt sich darunter aufklappen. Der Hinweis „nicht aktuell“
  lässt sich schließen. „Diagnose“, „Stabilität“, „Adressen im Netz“, „WLAN-Passwort“ und „Router ersetzen“ nennen bei einem
  Fehler denselben Satz statt eines Codes ([docs/panel-look.md](docs/panel-look.md), „Fehlertexte“).
- **Panel, Ansicht „Experte“: alles geht jetzt auch ohne Maus.** Die Zeilen in „Geräte“, „Clients“, „Verkabelung“, „Alarme“,
  „Traffic“ und „Konfiguration“ sowie die Geräte-Punkte in der Topologie erreichst du mit der Tabulatortaste und öffnest sie mit
  Eingabe oder Leertaste. Escape schließt das Seitenfenster, danach geht es in derselben Zeile weiter (von „Traffic“ aus in der Topologie). Bildschirmleser nennen
  jede Zeile als Knopf und sagen „Online“, „Warnung“ oder „Offline“ dazu, das war bisher nur eine Farbe
  ([docs/panel-look.md](docs/panel-look.md)).
- **Panel am Handy, Ansicht „Experte“: mehr Platz für den Inhalt.** Die Fußleiste ist dort eine Zeile mit Zustand und Durchsatz,
  Antippen zeigt den Rest, und das Panel merkt sich die Wahl. Die Filter der Topologie und der Clients stecken bis 760 px Breite
  hinter „Filter“, mit der Zahl der aktiven Filter. Die Suche bleibt sichtbar.
- **Kleinste Schrift im Panel ist jetzt 11 px** (bisher zum Teil 8 bis 10), in den Listen am Handy 12. Ausgenommen sind Zeichnungen und die Linien der Karte. Fachbegriffe, die Einträge von
  „Top Talker“ und Ankreuzfelder sind leichter zu treffen.
- **Das Panel wartet beim Laden nicht mehr endlos.** Kommt beim Laden des Panels oder der meisten Karten 90 Sekunden lang
  keine Antwort, steht da „Home Assistant braucht zu lange für die Antwort“. Die Tabs unter „Experte“ mit eigenem Abruf
  folgen noch. „Aufwecken“ und das Notfallblatt sagen in denselben Worten, wie weit sie sind, und nach 8 Sekunden, dass es
  länger dauert ([docs/panel-look.md](docs/panel-look.md), „Zustand einer Aktion“).

### Fixed

- **Netz-Ampel: Grün nur noch mit Messung** ([docs/network-light.md](docs/network-light.md)). Ist der Internet-Test an einem
  Anschluss gesperrt und hat dort noch nie geklappt, war die Ampel grün, obwohl nur die Leitung belegt war. Jetzt ist der Sensor
  dann „unbekannt“ und die Lampe aus. Gelb und Rot kommen wie bisher. Eigene Automationen, die dort auf Grün warten, bitte anpassen.
- **Der Core gibt einen Modulschlüssel nicht mehr auf bloßen Namen heraus.** Aus diesem Schlüssel bildet ein Modul die Decknamen
  für Geräte. Bisher prüfte der Core nur, ob das genannte Modul angemeldet ist, nicht, wer fragt. Jetzt verlangt er den Nachweis
  der eigenen Anmeldung. Das ist ein Schutz gegen Verwechslungen zwischen den Modulen, es betraf nur Code innerhalb von Home
  Assistant und war von außen nie erreichbar. Für dich ändert sich nichts: Die Schlüssel sind dieselben, alle gespeicherten
  Daten und Decknamen bleiben gültig
  ([docs/dev/configuration-api-v1.md](docs/dev/configuration-api-v1.md), Abschnitt 11.5).
- **Fällt am Hauptrouter die Internet-Leitung aus, bleibt er der Hauptrouter.** „Internet-Nutzung“, „Portfreigaben“, „Adressen im
  Netz“, „Firewall“ und „Mein Internet geht nicht“ verloren ihn bisher in genau diesem Fall, weil sie ihn unter der falschen
  Kennung suchten. Sie benutzen jetzt dieselbe Regel wie die Topologie. Startet Home Assistant mitten in einem Ausfall, ist er
  weiterhin bekannt, wenn es nur einen Hauptrouter gibt.
- **„Mein Internet geht nicht“ gibt alten Werten keine Schuld mehr** ([docs/internet-help.md](docs/internet-help.md)). Schlug die
  letzte Abfrage eines Routers fehl, konnte ein früherer schlechter Empfang als Ursache erscheinen oder „WLAN aus“ dastehen.
- **Wochenbericht:** Ein Problem, das genau am Montag um 00:00 endete, stand auch noch in der neuen Woche.
- **Internet-Nutzung:** Am Tag mit 25 Stunden galt ein unvollständig gemessener Tag als vollständig, am Tag mit 23 Stunden
  umgekehrt. Gerechnet wird jetzt mit der echten Länge des Tages in der Zeitzone von Home Assistant.
- **Router-Updates am schmalen Handy:** Der Name des Routers bricht nicht mehr mitten im Wort, der Knopf steht jetzt darunter.
- **Handy quer:** „Top Talker“ in der Fußleiste ragt nicht mehr rechts aus dem Bild.
- **Einrichtung: Hinweis, wenn der Anmeldedienst des Routers nicht antwortet** ([docs/setup-guide.md](docs/setup-guide.md)). Er
  nannte nur einen Befehl, den es ab OpenWrt 25.12 nicht mehr gibt. Jetzt steht zuerst da, was los ist und dass meist ein
  Neustart reicht. Die Befehle folgen darunter, für neue und für ältere Versionen getrennt.
- **„Topology Status“ zählte ausgeschaltete WLANs als aktiv.** Ist der Funk eines Routers oder ein einzelnes WLAN in der
  Einstellung ausgeschaltet, steht es jetzt unter `inactive_interfaces`.

## [1.85.0] - 2026-12-30

### Added

- **Passwort eines Routers nachtragen, ohne auf eine Fehlermeldung zu warten:** im Menü des Routers unter „Neu konfigurieren“. Home
  Assistant prüft die Anmeldung und speichert sie nur, wenn sie klappt. Einstellungen und Entitäten bleiben
  ([docs/setup-guide.md](docs/setup-guide.md)).
- **Neuer Router mit den Einstellungen eines vorhandenen:** Beim Hinzufügen lassen sich Sicherung, Zeitreise, Funkanalyse und
  Ähnliches übernehmen. Vor dem Speichern siehst du die genaue Liste. Was etwas schaltet oder ändert, wird nie übernommen.

### Changed

- **Die Einrichtung sagt jetzt, dass sich Home Assistant auch per SSH anmeldet** und wofür ([docs/setup-guide.md](docs/setup-guide.md)).
  Am Ablauf ändert sich nichts.

### Fixed

- **WLAN-Schalter zeigten „an“, obwohl der Funk am Router ausgeschaltet war.** Gezählt hat nur die Einstellung des einzelnen
  Netzes, nicht die des Funkmoduls. Jetzt steht der Schalter auf „aus“ und nennt den Grund im Attribut `radio_off`. Beim
  Einschalten erscheint eine Meldung, wo sich der Funk am Router einschalten lässt; bisher geschah nichts, und Home Assistant
  meldete Erfolg. „Master folgen“ und die WLAN-Nachtruhe richten sich weiter nach der Einstellung des Netzes: Ein
  ausgeschaltetes Funkmodul schaltet auf keinem anderen Router etwas aus.
- **Einrichtung neuer Router:** „Verbundene WLAN-Geräte“ steht nicht mehr auf ❌, nur weil der Router seine WLAN-Schnittstellen
  anders nennt. Ist das WLAN aus, steht das jetzt da. Eine FRITZ!Box behält ihr Ausrufezeichen.
- **Karte „Entdeckt“:** Kennt Home Assistant den Namen des Routers noch nicht, steht dort der Hersteller statt zweimal die IP-Adresse.
- **Automatische Erkennung:** Ein eigener Router erscheint auch in drei seltenen Fällen nicht mehr als neu: mit zwei Adressen
  an einem Anschluss, wenn Home Assistant ihn über SSH abfragt, und mit einem Namen statt einer IP-Adresse eingetragen,
  solange seine Adresse unbekannt ist oder der Eintrag deaktiviert ist.
- **Geräte ohne Namen vom Router heißen jetzt überall gleich** ([docs/device-records.md](docs/device-records.md)).
  Client-Stabilität, „Geräte am besten Router“, das Security Center und die Belegung von Router- und Switch-Ports
  zeigten bei Cast-Geräten und bei Home Assistant selbst nur den Hersteller. Jetzt steht dort der Name, den das Gerät
  im Heimnetz selbst nennt, wie schon in der Übersicht. Ein vorhandener Name wird nie ersetzt.

## [1.84.0] - 2026-12-29

### Added

- **Automatische Erkennung findet auch umbenannte Router mit fester Adresse hinter einem Switch**
  ([docs/discovery.md](docs/discovery.md)). Bisher fehlte dort jedes Zeichen. Jetzt fragt Home Assistant auch Geräte von
  Router-Herstellern wie AVM, Cudy oder TP-Link ohne Passwort, ob sie OpenWrt sind: zweimal am Anfang, danach einmal am Tag.
  Wer das nicht will, schaltet „Neue OpenWrt-Router automatisch finden“ aus.

## [1.83.0] - 2026-12-29

### Added

- **Rundgang zum Aufstellen der Router mit Live-Werten** ([docs/router-placement.md](docs/router-placement.md)): Beim Laufen
  siehst du Durchsatz, Antwortzeit und Jitter mit Verlauf der letzten Minute, dazu das WLAN, den Router und mit wie viel
  Mbit/s dein Handy an ihm hängt. Abschalten geht mit „Tempo mitmessen“.
- **Vorher und nachher je Raum:** Miss einen Raum noch einmal, zum Beispiel nach dem Umstellen eines Routers. Darunter
  steht, ob der Empfang besser, schlechter oder etwa gleich ist, mit den Werten von vorher.
- **Handy von Hand eintragen,** wenn die Karte es nicht erkennt: mit der IP-Adresse aus den WLAN-Einstellungen.

### Changed

- **Security Center: genauerer Grund, wenn die Bewertung begrenzt ist.** Liefern alle Datenquellen und fehlte nur ein Teil ihrer
  Daten, etwa überschriebene Logzeilen, steht das jetzt da. Vorher hieß es, eine Datenquelle liefere nicht.

## [1.82.3] - 2026-12-29

### Fixed

- **Knöpfe, die etwas endgültig wegnehmen,** zum Beispiel „Ja, löschen“ und „Ja, aussperren“, haben wieder Rahmen und
  Schrift in Pink. Seit 1.80.0 sahen sie aus wie jeder andere Knopf.
- **Internet-Pause:** Das Kästchen „Auch andere Benutzer von Home Assistant dürfen schalten“ steht wieder neben seinem Text.
- **Selbstheilung wartete wegen eines einzelnen Handys.** Verband sich ein Gerät mit schwachem Empfang an einem Router
  auf dem Weg ständig neu, reparierte die Automatik auch an anderen Routern nichts. Hängt der Weg belegt am Kabel, zählt
  das nicht mehr.

## [1.82.2] - 2026-12-29

### Changed

- **Knöpfe und Schalter im Panel wieder kleiner:** Das neue Aussehen bleibt, die Größe passt jetzt zum Text daneben, wie vor
  1.80.0. Besonders auf dem iPad waren sie zu groß. Am Handy ist ein einzelner Knopf nur noch so breit wie sein Text.

## [1.82.1] - 2026-12-28

### Fixed

- **„CPU-Auslastung“ blieb auf Routern mit eigens freigegebener Rechte-Datei leer** (zum Beispiel mit freigegebenem Recht für
  Backups). Solche Dateien ändert die Integration nie von selbst. Der Reparaturhinweis dazu hat jetzt einen Knopf: Nach
  einem OK ergänzt er nur die fehlenden Leserechte, auf Wunsch auf allen betroffenen Routern zugleich. Alles Freigegebene
  bleibt, die alte Datei wird vorher auf dem Router gesichert. Vorher riet der Hinweis, die Datei zu löschen; dabei wäre das
  Recht für Backups verloren gegangen.

## [1.82.0] - 2026-12-28

### Added

- **Roaming-Prüfung je WLAN** ([docs/wifi-roaming.md](docs/wifi-roaming.md)): Für jedes WLAN, das zwei oder mehr Router
  senden, zeigt „Experte“ unter „WLAN-Abstimmung“, ob 802.11r, k und v zusammenpassen: gleiche Verschlüsselung, gleiche
  Mobility Domain, passende Schlüssel, Client-Steuerung auf allen Routern und mehr, mit den betroffenen Routern. „Einfach“
  nennt das Ergebnis in einem Satz. Nur Anzeige, ohne zusätzlichen Router-Aufruf. Den WLAN-Namen sehen nur Administratoren.
- **Selbstheilung:** Wechselt ein Gerät ständig den Router oder hat es schwachen Empfang, und passen die
  Roaming-Einstellungen dieses Routers nicht zu den anderen, empfiehlt der Befund, sie anzugleichen. Es bleibt eine
  Empfehlung.
- **Echte Prozessor-Auslastung je Router:** neuer Sensor „CPU-Auslastung“. Er zeigt, wie viel Rechenzeit der Router seit der
  letzten Abfrage wirklich gebraucht hat. Der bisherige Sensor „CPU-Last“ bleibt; er zählt wartende Aufgaben und kann
  ausschlagen, obwohl der Router kaum arbeitet.

### Changed

- **Panel, Karten und Hinweise nehmen die echte Auslastung:** die CPU-Anzeige samt Verlauf, der Hinweis auf hohe Last und das
  seltenere Abfragen eines überlasteten Routers. Fehlt der Wert, gilt wie bisher die CPU-Last.
- **Ein Leserecht mehr auf den Routern** (`/proc/stat`, nur lesen). Beim ersten Start nach dem Update schreibt die Integration
  die Rechte-Datei auf jedem Router einmal neu, wie bei früheren Änderungen. Wer das automatische Schreiben ausgeschaltet hat,
  behält die bisherige Anzeige.

### Fixed

- **KI-Zugang, Funkplan:** Zwei Funkmodule, die über eine Mesh-Verbindung denselben Kanal haben müssen, standen dort als
  Kanalkonflikt. Jetzt zählt der Funkplan wie das Panel und der Reparaturhinweis.

## [1.81.0] - 2026-12-28

### Added

- **OpenWrt-Updates per Klick sind freigegeben** ([docs/firmware-update.md](docs/firmware-update.md)): einen oder alle Router
  aktualisieren, mit oder ohne Backup vorher, in „Einfach“ auf der Karte „Router-Updates“ und in „Experte“ unter
  „Updates“. Nur für Administratoren und nur innerhalb derselben OpenWrt-Reihe. Erprobt an sechs echten Routern von drei
  Modellen. Bei einem anderen Modell zuerst einen Router nehmen, den man notfalls am Gerät retten kann.
- **Router-Update: Die Prüfung nennt jetzt auch eigene Dienste,** die nach dem Update nicht mehr von selbst starten.

## [1.80.1] - 2026-12-28

### Fixed

- **„Aus dem Internet erreichbar“ am Handy:** Der Knopf „Einschalten“ war nur halb so breit wie „Ausschalten“ bei den anderen
  Einträgen. Jetzt sind alle gleich breit.
- **VPN und DynDNS am Handy:** Beim Schalten einzelner Zugänge lief ein langer Internet-Name unter den Knopf, und das Schild
  „Eingeschaltet“ brach mitten im Wort um. Der Knopf steht am Handy jetzt unter dem Text.
- **Kleine Dashboard-Karte am Handy:** Vier Felder stehen jetzt zwei mal zwei statt drei oben und eines unten.

## [1.80.0] - 2026-12-28

### Changed

- **Das ganze Panel sieht jetzt einheitlich aus,** in „Einfach“ und „Experte“, auf Handy, iPad und Rechner: Das Wichtigste ist
  ein großer leuchtender Knopf, alle anderen Knöpfe sind gleich hoch. Schalter sind groß und sagen „An“ oder „Aus“, jeder
  Eintrag hat eine eigene Fläche statt dünner Linien. Tabellen mit Knöpfen passen jetzt auch auf Handy und iPad. An der
  Bedienung und an den Sperren ändert sich nichts.
- **Dashboard-Karten im selben Aussehen wie das Panel:** Jedes Gerät und jedes Problem hat eine eigene Fläche statt dünner
  Linien. Auswahl und „Alle anzeigen“ sind größer und teilen sich auf dem Handy die Breite.

## [1.79.0] - 2026-12-28

### Changed

- **Rundgang zum Aufstellen der Router:** Ein Ort ohne WLAN ist jetzt selbst ein Ergebnis. Kommt 45 Sekunden lang keine
  Messung zustande, steht dort „Kein stabiles WLAN“ mit einem Rat, wo ein weiterer Router hilft; ohne Verbindung wird es
  nachgetragen, und man kann schon weitergehen.

### Fixed

- **Rundgang brach ab,** wenn die Seite neu lud, zum Beispiel beim Wechsel des Netzes oder der App. Er geht jetzt weiter,
  auch mit dem Raum, der gerade gemessen wird.
- **„Adressen im Netz“, Adresse von einem anderen Gerät benutzt:** Der Hinweis riet, das Gerät vom Netz zu trennen. Oft ist es
  dasselbe Gerät, nur neu eingerichtet oder mit neuer Netzwerkkarte. Das sagt er jetzt und erklärt, wie du den Eintrag erneuerst.

## [1.78.0] - 2026-12-28

### Fixed

- **Einziger Router kaputt:** Nach einem Neustart von Home Assistant fehlten die OpenWrt-Seite in der Seitenleiste und die
  Sicherungen, also genau das, was man dann braucht. Beides ist jetzt da, auch wenn kein Router antwortet.
- **Antwortet kein Router,** sagt das Panel das auch. Bisher stand in „Experte“ „Alles in Ordnung“ und in „Einfach“ „Noch kein
  Router gefunden“.
- **Router ersetzen:** Die Vorschau nennt ausgeschaltete Zusatzprogramme nicht mehr als fehlend.

## [1.77.0] - 2026-12-28

### Changed

- **Feste Adressen für alle Router:** „Immer dieselbe Adresse“ geht jetzt auf jedem Router, der Adressen verteilt. Ein Administrator
  schaltet dafür in „Adressen im Netz“ einmal „Änderungen erlauben“ ein; ab Werk ist das aus. Jede Änderung wird geprüft und lässt
  sich zurücknehmen. Bereich, Optionen und welcher Router Adressen verteilt bleiben gesperrt, dort siehst du nur eine Vorschau
  ([docs/dhcp.md](docs/dhcp.md)).

### Fixed

- **„Adressen im Netz“ ohne zwei Fehlalarme:** Ein eigener Router auf seiner festen Adresse gilt nicht mehr als „anderes Gerät“.
  Und nach dem Neustart eines Routers heißt es nicht mehr, Geräte hätten sich ihre Adresse selbst gegeben, nur weil der Router
  seine Liste vergessen hat; dort steht so lange „Noch unklar“.
- **WLAN-Liste nach dem Schalten:** Wurde ein WLAN aus- oder eingeschaltet, fehlte in Home Assistant bis zu 10 Minuten lang ein
  anderes WLAN dieses Routers samt seiner Geräte, obwohl es sendete. Jetzt sieht die nächste Abfrage noch einmal nach.
- **Urlaubsmodus, Auswahl der Handys:** Jedes Handy steht nur noch einmal in der Liste. Zwei Geräte mit demselben Namen
  bekommen eine Nummer.
- **Urlaubsmodus, Start abgelehnt:** Der Grund steht jetzt direkt über dem Knopf. Bisher stand er ganz oben und war in der
  langen Auswahl nicht zu sehen.
- **Urlaubsmodus, Portfreigaben:** Freigaben auf Port 80 bleiben offen, weil sich darüber oft das Zertifikat für den Zugang
  von unterwegs erneuert.
- **Urlaubsmodus, gesperrte WLANs:** Viele Geräte mit demselben Namen stehen als „25 × Espressif“ da statt einzeln.

## [1.76.0] - 2026-12-28

### Added

- **WLAN-Passwort ändern: das jetzige Passwort anzeigen** ([docs/wifi-password.md](docs/wifi-password.md)). Verdeckt, bis ein
  Administrator es antippt. Haben die Router verschiedene Passwörter, stehen alle da. Tippst du aus Versehen dasselbe
  Passwort noch einmal ein, sagt es die Karte sofort.

### Changed

- **Rundgang zum Aufstellen der Router:** Die Karte sagt jetzt deutlich, ob schon ein Raum gespeichert ist, bestätigt jeden
  gemessenen Raum und meldet am Ende, wenn keiner gespeichert wurde. Der Knopf heißt „Raum messen und speichern“. Dauert
  eine Messung länger, steht dabei, woran es liegen kann.
- **Security Center nennt auch deine eigenen Router beim Namen,** wenn ein Hinweis zu DNS-Anfragen einen von ihnen
  betrifft, und sagt dazu, dass es kein fremdes Gerät ist.

### Fixed

- **„Einfach“: Die Zeile „Router-Updates“** zeigt den Zustand auch dann, wenn eine Prüfung auf die Bestätigung wartet oder ein
  Lauf fertig ist. Bisher stand dort nur die allgemeine Beschreibung.
- **Router-Updates, „Alle“:** Die Reihenfolge nutzt jetzt auch die Port-Tabellen der Router. Hängt ein Access Point am Kabel
  hinter einem anderen, kommt er zuerst dran, auch wenn der Hauptrouter beide am selben Port sieht.
- **VPN, Spalte „Erlaubte Netze“:** Bei einem Zugang, der sich noch nie verbunden hat, stand dort „—“, als hätte er keine
  Adresse. Jetzt steht dort die auf dem Router eingetragene.

## [1.75.0] - 2026-12-28

### Added

- **Änderungen am Netz zurücknehmen.** Das Panel zeigt Administratoren, was über Home Assistant geändert wurde: was, wann,
  von wem, wie es vorher war, mit einem Knopf „Rückgängig“ in der Zeile. Das gilt für WLAN, Dienste, WireGuard, DuckDNS,
  Portfreigaben, Internet-Pause, Kanal und neue VPN-Geräte. Was nicht zurückgeht oder sich inzwischen geändert hat, sagt
  die Zeile. Passwörter und Schlüssel werden nie gespeichert ([docs/changes.md](docs/changes.md)).
- **„Adressen im Netz“ (DHCP) für alle Router** (docs/dhcp.md, nur Administratoren): welches Gerät welche Adresse hat, mit
  Namen, und Warnungen, wenn zwei Router Adressen verteilen, der Bereich knapp wird oder eine Adresse doppelt vergeben ist.
  In „Experte“ dazu der Tab „Adressen (DHCP)“ mit Bereich, Gültigkeit, DNS, Optionen, IPv6 und festen Adressen.
- **Ändern mit Vorschau, Sicherung und Rückweg auf dem Router,** etwa „Immer dieselbe Adresse“ mit einem Tipp. Eingebaut, aber
  **noch gesperrt**, bis es an einem echten Router erprobt ist; danach ab Werk aus.
- **Portfreigaben mit Assistent anlegen, ohne etwas über Ports zu wissen:** Dienst wählen (Home Assistant, Webseite,
  Plex, PlayStation, Xbox, Minecraft und weitere), Gerät nach Namen wählen, Dauer wählen, fertig. Die Ports trägt das Panel
  ein. Bei riskanten Diensten zeigt es zuerst den sicheren Weg (VPN mit QR-Code) und öffnet sonst nur für 4 Stunden. Vor
  dem Öffnen prüft es, ob der Port frei ist, der Dienst antwortet und ob von außen überhaupt etwas ankommt; steht eine
  FRITZ!Box davor, sagt es, was dort einzutragen ist. „Experte“ kann Freigaben auch frei anlegen, ändern und jede löschen.
  Gelöschtes lässt sich zurückholen, und jede Änderung steht mit „Rückgängig“ in der Liste „Änderungen“. Die Option
  „Portfreigaben als Schalter“ heißt jetzt „Portfreigaben schalten, anlegen und löschen“; wer sie schon eingeschaltet hat, muss nichts tun ([docs/port-openings.md](docs/port-openings.md)).
- **Firewall für alle Router** ([docs/firewall.md](docs/firewall.md)), nur für Administratoren. „Einfach“ zeigt in der Karte
  „Netze trennen“, welches Netz wohin darf (Heimnetz, Gäste, Smart Home, VPN, Internet), sagt, ob das sicher ist, und
  bietet eine Lösung an. Ein Schalter steht direkt in jeder Zeile und wirkt auf alle betroffenen Router; ein einzelnes Gerät,
  zum Beispiel der Drucker, lässt sich mit Namen freigeben. „Experte“ hat den Tab „Firewall“ mit Zonen, Weiterleitungen und
  Regeln je Router: anlegen, ändern, schalten, verschieben, löschen, dazu die Unterschiede zwischen den Routern.
  Ab Werk wird nur gelesen. Jede Änderung zeigt vorher, was sie bewirkt, läuft drei Minuten auf Probe und geht ohne
  Bestätigung von selbst zurück. Was Home Assistant aussperrt oder etwas zum Internet öffnet, wird abgelehnt.
- **Urlaubsmodus:** Ein Tipp vor der Reise schaltet nicht gebrauchte WLANs aus, schließt gewählte Portfreigaben und meldet
  nur noch Wichtiges aufs Handy (Ausfälle, neue Geräte, ernste Sicherheitshinweise). WLANs mit Kameras oder
  Meldern, Home Assistant und der Fernzugriff bleiben an. Zurück mit einem Tipp oder von selbst, auch nach Neustart
  oder Stromausfall. Karte in „Einfach“, Tab in „Experte“, Schalter „Urlaubsmodus im Netzwerk“; ab Werk aus
  ([docs/vacation-mode.md](docs/vacation-mode.md)).
- **Router ersetzen (Umstellen noch gesperrt):** Geht ein Router kaputt, übernimmt ein neuer seine Aufgaben aus der
  Sicherung: Netze, WLANs mit Passwörtern, Adressen, feste Adressen, Firewall und Portfreigaben. Es darf ein anderes
  Modell sein. Karte in „Einfach“, Tab in „Experte“, nur für Administratoren. Die Vorschau zeigt vorher, was übernommen
  wird, was anders wird und was du selbst machst. Der neue Router geht von selbst zurück, wenn etwas nicht klappt; Name,
  Verlauf und Automationen in Home Assistant bleiben ([docs/replace-router.md](docs/replace-router.md)).

### Changed

- **Portfreigaben, Kacheln in „Experte“:** Die Internet-Adresse steht jetzt da, auch hinter einem weiteren Router (aus der
  DuckDNS-Prüfung, mit Uhrzeit). Bei IPv6 steht der Grund, warum es fehlt, bei UPnP, was der Wert bedeutet.
- **Beispieldaten:** In Beispielen, Tests und alten Unterlagen stehen nur noch erfundene Namen und Adressen.

### Fixed

- **WLAN blieb neben einem Mesh stumm:** Hängt an demselben Funkmodul ein anderer Router per Mesh, konnte ein WLAN nach dem
  Einschalten „an“ zeigen und trotzdem nicht senden. Der Router erkennt das jetzt selbst und startet das Funkmodul neu
  (braucht SSH). Betraf WLAN-Schalter, WLAN-Nachtruhe und Master-Router.

## [1.74.0] - 2026-12-28

### Added

- **Notfallblatt zum Ausdrucken** ([docs/emergency-sheet.md](docs/emergency-sheet.md)): eine Seite, die auch ohne
  Internet und ohne Technikwissen hilft. Darauf steht, was in welcher Reihenfolge neu zu starten ist, wo jeder Router
  steht und wen man anruft. Administratoren tragen Orte und Telefonnummern ein, für Passwörter gibt es nur leere Felder
  auf dem Papier. Zu finden in „Einfach“, druckbar im Browser oder als Datei.
- **Netz-Ampel** ([docs/network-light.md](docs/network-light.md)): neuer Sensor `sensor.openwrt_network_light` für das ganze
  Heimnetz, grün, gelb oder rot, mit dem Grund in einem Satz. Kurze Aussetzer ändern nichts. Mit dem Blueprint
  „Netz-Ampel“ zeigen es eine oder mehrere Lampen: nur auswählen, nachts dimmen sie, ohne Farbe geht es auch, und auf Wunsch
  melden sie sich nur bei Störungen und sind danach wieder wie vorher. Zeigt eine Lampe manchmal etwas anderes (zum Beispiel die
  Mülltonne von morgen), hält sich die Ampel per Bedingung zurück. Kein zusätzlicher Router-Aufruf.
- **Sorgenkinder** ([docs/trouble-devices.md](docs/trouble-devices.md)): eine Liste der WLAN-Geräte, die immer wieder
  rausfliegen, mit Grund oder Vermutung und einem Rat. In „Einfach“ als eigene Zeile, in „Experte“ oben unter Diagnose,
  „Stabilität“. Schlafende Geräte, Router-Wechsel, Ausschalten, Weggehen und Neustarts der Router zählen nicht. Gezählt
  wird ab dieser Version; ein Urteil gibt es nach drei Tagen. Kein neuer Router-Aufruf.
- **Neues Gerät klopft an:** Kommt ein unbekanntes Gerät ins Netz, fragt dich dein Handy: Erlauben, Gäste-WLAN oder
  Sperren? Karte „Neue Geräte“ in „Einfach“, Tab in „Experte“, nur für Administratoren, ab Werk aus
  ([docs/new-devices.md](docs/new-devices.md)). Handys mit wechselnder privater Adresse werden am eigenen Namen erkannt und
  melden sich nicht ständig neu. Das eigene Gerät, Home Assistant und Router lassen sich nicht sperren, jede Antwort
  lässt sich zurücknehmen. Ohne Internet-Pause wird ein nicht erlaubtes Gerät nur vermerkt.
- **Was wäre, wenn ein Router ausfällt?** In „Einfach“ unter „Router“ einen Router antippen: Das Panel zeigt, ob das
  Internet weg ist, welche Router und Geräte mit ausfallen, welche vermutlich zu einem anderen Router wechseln und ob Home
  Assistant selbst noch erreichbar ist. An jedem Eintrag steht „sicher“ oder „vermutlich“. Dazu die beste Reihenfolge für
  Neustart oder Update. In „Experte“ im Seitenfenster eines Routers und als Tab „Was wäre, wenn“. Es wird nichts
  abgeschaltet und kein Router gefragt ([docs/router-outage.md](docs/router-outage.md)).

### Changed

- **Änderungen am Router statt „Drift“:** In der Zeile steht, wie viele Einstellungen anders sind, und daneben „Übernehmen“
  und „Ansehen“. Was du selbst über Home Assistant geschaltet hast (WLAN, Kanalbreite, Portfreigabe, Router-Update), trägt
  „Von dir geändert“ und gilt nicht als Risiko. Kritische Änderungen siehst du dir vor dem Übernehmen erst an.

### Fixed

- **Configuration Manager: „0 kritisch“ und trotzdem Risiko „Hoch“.** Das Risiko ist jetzt das der gefundenen Änderungen.
- **„Unterschiede ansehen“ zeigte nur einen Fehler,** wenn am selben Tag gesichert wurde: Die Aufbewahrung hatte den
  alten Stand schon gelöscht. Er bleibt jetzt, solange damit verglichen wird.
- **Eine nicht bestätigte Änderung am Router galt beim nächsten Vergleich still als in Ordnung.** Jetzt bleibt sie offen,
  bis du sie übernimmst oder sie zurückgenommen ist.

## [1.73.0] - 2026-12-28

### Added

- **Automatische Kanalwahl ohne Eingriff in die Kanalbreite:** neuer Haken im Abschnitt „Automatische Kanalwahl“
  (ab Werk gesetzt wie bisher). Ohne ihn bleiben 160 MHz breite Kanäle breit ([docs/wifi-tuning.md](docs/wifi-tuning.md)).
- **Netzwerkdiagnose füllt ihre Kette selbst.** Bisher blieben die meisten Punkte grau, bis man Messziele von Hand anlegte.
  Jetzt sieht Home Assistant selbst nach, ob Hauptrouter, Gateway, WAN, Internet und Namensauflösung (DNS) antworten. Für
  Internet und DNS der Router gilt dieselbe Messung mit, wenn ihr Weg über den Hauptrouter belegt ist. Auf den Routern läuft
  dafür nichts Neues. Neue Einstellung `auto_checks`, an, sobald die Netzwerkdiagnose an ist
  ([docs/network-diagnostics.md](docs/network-diagnostics.md#17-automatische-prüfung)).
- **Einzeln ausschalten statt nur alles:** Jeder DuckDNS-Eintrag und jeder WireGuard-Zugang (Handy, Laptop, zweiter
  Standort) hat jetzt einen eigenen Schalter, im Panel und als Entität für Automationen. Die anderen laufen weiter. „Aus“
  bleibt hier auch nach einem Neustart des Routers. Ein Zugang, der gerade verbunden ist, wird nicht aus Versehen
  getrennt. Haben zwei Zugänge dieselbe Adresse, sagt das Panel das, und keiner nimmt sie dem anderen weg. VPN-Zugänge
  gehen auch nur für eine Zeit ([docs/remote-access.md](docs/remote-access.md)).

### Changed

- **Das Panel heißt in der Seitenleiste „Netzwerk“**, wenn Home Assistant auf Deutsch steht, sonst „Network“ (bisher
  „Network Topology“). Adresse und Ansichten bleiben gleich.
- **„Einfach“: Die Zeile „Router-Updates“** zeigt, ob alle Router aktuell sind oder wie viele ein Update haben.
- **„Enterprise“ ist in vier Bereiche geteilt:** Router, WLAN und Empfang, Sicherheit und Zugang, Diagnose und Verlauf. Darunter
  stehen nur noch die Tabs des gewählten Bereichs.
- **Verständlichere Texte im Panel:** überall „du“ statt „Sie“, der Wochenbericht nennt die gewählte Woche, der Balken unter
  „Geräte“ sagt, was er misst, die Kanalkarte sagt, dass sie nur Router mit Funkanalyse prüft. Die Kachel „Blockierte
  riskante Aktionen“ ohne Wert ist weg.
- **„WLAN-Abstimmung“ rückt in „Einfach“ nicht mehr als Warnung nach oben,** weil es dort nichts zu tun gibt.
- **Graue Punkte der Netzwerkdiagnose erklären sich:** Der Grund steht dabei, und wo ein Schalter hilft, ist er gleich da.
  „Mehr Messziele einrichten“ entfällt. IPv6 ist „nicht zutreffend“, wo es keines gibt.
- **Router-Updates per Klick** sind für die nächsten Router im beaufsichtigten Einsatz offen, weiter nur mit Backup.
- **Sicherheits-Bewertung erklärt sich selbst:** Unter der Zahl steht, was sie senkt und was du tun kannst.
- **Security Center in verständlichen Worten:** Der Hinweis sagt, was meist dahintersteckt, und nennt das Gerät beim
  Namen, auch wenn es der Router selbst oder Home Assistant ist.
- **Der Schalter sitzt direkt beim Eintrag:** In „Experte“ steht der Knopf bei Portfreigaben, VPN-Zugängen und
  DuckDNS-Einträgen vorn in der Tabellenzeile, in „Einfach“ bei der jeweiligen Portfreigabe. Ausgeschaltete Freigaben
  stehen jetzt mit in der Liste. Die großen Knöpfe heißen „Ganzes VPN ausschalten“ und „Alle ausschalten“.
- **Diese Tabellen passen auf iPad und Handy:** Text bricht um, seltene Spalten kommen mit „Alle Spalten zeigen“, auf dem
  Handy ist jeder Eintrag ein eigener Block. Bisher war „Absender“ abgeschnitten.
- Ein einzeln ausgeschalteter DuckDNS-Eintrag bleibt in Panel und Sensor als „ausgeschaltet“ sichtbar.

### Fixed

- **„Router richtig aufstellen“: Das eigene Handy war in der Liste nicht zu finden.** Statt einer langen Liste mit
  MAC-Adressen stehen jetzt Handys und Tablets oben, mit Name, Router und Empfang. „Mein Handy suchen“ findet es auch
  ohne Namen: WLAN am Handy aus- und einschalten, dann antippen. An Access Points wird das Handy nun ebenfalls über
  seine Adresse erkannt, dazu über die eigene Person in Home Assistant.
- **Geräte ohne Namen:** Kennt der Router gerade keinen Namen, gilt der zuletzt bekannte. Cast-Geräte heißen wie in der
  Google-Home-App, und Home Assistant erkennt sich selbst. Das gilt in Topologie, Clients, „Top Talker“, Portfreigaben,
  Internet-Nutzung, Geräteliste und Karten ([docs/device-records.md](docs/device-records.md)).
- **„10 Probleme“, obwohl alles läuft:** Schwacher oder mäßiger WLAN-Empfang einzelner Geräte ist jetzt ein Hinweis und
  zählt nicht mehr als Problem, in Panel und Karten. Unter „Alarme“ stehen die Geräte weiter.
- **Home Assistant stockte beim Öffnen der Ansicht „Einfach“.** Die Karte „WLAN-Nachtruhe“ las die Geräteliste über einen
  veralteten Weg, der bei jedem Gerät eine Warnung prüfte (800 Geräte: 0,6 s statt 0,001 s). Der alte Weg hätte ab
  Home Assistant 2027.9 nicht mehr funktioniert; die zwei Warnungen im Log entfallen.
- **WLAN-Geräte wurden als Kabelgeräte gezählt** und hatten kein Funkband, wenn ein Router seine WLAN-Schnittstellen
  `wl0-ap0` statt `phy0-ap0` nennt.
- **Router-Updates:** Kein Hinweis mehr auf einen Knopf „Aktualisieren“, den es gerade nicht gibt, und kein Haken in
  „Einfach“, nur weil ein früherer Lauf fertig ist.
- **Kanalplan und Reparaturhinweis** behaupteten, die Integration stelle nie einen Kanal um. Die automatische Kanalwahl
  tut das, wenn ein Administrator sie eingeschaltet hat.
- **Fehlende Texte** in Zeitreise und Diagnose (KI-Zugang, „wifi disassoc“ und andere Log-Einträge).
- **Router-Update, Liste der verlorenen Dateien:** Dateien nachinstallierter Pakete, die das Update wieder mitbringt,
  stehen nicht mehr darin. Dafür nennt sie Paketdateien, die jemand auf dem Router verändert hat.
- **Sensor „WAN gesamt“** springt nicht mehr, wenn der Router auf einen zweiten Internet-Anschluss wechselt und zurück.
  Home Assistant zählte den Sprung bisher als Verbrauch.
- **Tab „WLAN-Nachtruhe“** war für normale Benutzer leer, solange keine Nachtruhe eingerichtet ist. Jetzt steht dort, warum.
- **„In HA anzeigen“** bei einem Gerät öffnet jetzt das richtige Gerät in Home Assistant, auch für normale Benutzer. Bisher
  führte der Link auf eine Seite, die es nicht gibt.
- **Panel-Einstellungen:** Links, die nur Administratoren öffnen dürfen, sehen normale Benutzer nicht mehr.
- **Weniger Fehlalarme im Security Center.** „Ungewöhnlich viele DNS-Anfragen“ meldet sich erst, wenn ein Gerät mindestens
  zehn Minuten lang das Dreifache des Üblichen fragt, „Ungewöhnlich viele blockierte Verbindungen“ erst ab dem Dreifachen.
  Blockierte Verbindungen sind eine Info und erst ab dem Zehnfachen eine Warnung. Namensabfragen des Routers für seine
  eigenen Listen zählen nicht, und ein DNS-Server im Heimnetz wird auch kurz nach einem Neustart von Home Assistant erkannt.
- **Ein Handy, das zwischen zwei Funkmodulen oder Routern springt, gilt nicht mehr als verdächtig.** Der Hinweis auf die
  vielen Verbindungen bleibt.
- **Die Sicherheits-Bewertung fiel bei harmlosen Hinweisen viel zu tief** (45 von 100 ohne echten Befund). Reine Infos
  kosten zusammen nur noch wenige Punkte, bestätigte Hinweise zählen nicht mehr (kritische erst, wenn sie erledigt sind),
  und unbestätigte Geräte zählen wenig und nur, wenn sie in den letzten 24 Stunden im Netz waren.
- **Hinweise zeigten die Zahlen vom ersten Auftreten,** auch Wochen später. Jetzt stehen dort die vom letzten Mal.
- **Die Integration löste am Gateway jede Minute rund hundert DNS-Anfragen aus** (große Netze, `getHostHints`). Jetzt
  höchstens alle zehn Minuten. Eine neue feste IP-Adresse kann dadurch bis zu zehn Minuten später erscheinen.
- **WLAN-Schalter ohne Wirkung beim ersten Mal:** Lässt ein Router Home Assistant nicht direkt speichern, meldete der
  erste Schaltversuch nach einem Neustart von Home Assistant Erfolg, das WLAN blieb aber, wie es war. Betraf die
  WLAN-Schalter, die WLAN-Nachtruhe (dort holte es der nächste Versuch nach etwa fünf Minuten nach) und den Master-Router.
- **Router-Updates:** Ein Gerät mit zu wenig Arbeitsspeicher hieß „noch nicht freigegeben“. Jetzt steht dort, warum das
  Update nicht per Klick geht und auch mit einer späteren Version nicht kommt.
- **Selbstheilung griff in manchen Netzen nie von selbst ein.** War bei einem anderen Router nur vermutet, wo er
  angeschlossen ist, startete die Automatik einen stehen gebliebenen dnsmasq nie neu, sondern fragte immer. Für diesen
  Neustart ist der Anschluss egal. Ob jemand den Dienst braucht, wird weiter für jeden Router geprüft.

## [1.72.0] - 2026-12-28

### Added

- **Neues Handy per QR-Code ins VPN holen** und wieder entfernen, im Panel für Administratoren (Option
  `vpn_add_devices`, ab Werk aus, [docs/vpn-devices.md](docs/vpn-devices.md)). Der private Schlüssel erscheint nur im
  QR-Code und wird nirgends gespeichert. Der Tunnel läuft dabei weiter.

### Changed

- **WLAN-Passwort auf allen Routern ändern ist freigeschaltet.** Karte in „Einfach“, Tab „WLAN-Passwort“ in „Experte“, nur
  für Administratoren. Probiere es zuerst mit dem Gäste-WLAN ([docs/wifi-password.md](docs/wifi-password.md)). Die WLAN-Nachtruhe
  schaltet nicht, solange eine Änderung läuft.

## [1.71.0] - 2026-12-28

### Added

- **VPN oder Portfreigabe nur für eine Zeit öffnen:** im Panel „Nur 1 Stunde“, „Nur 4 Stunden“ oder „Nur 24 Stunden“, in
  Automationen die neue Aktion `openwrt_router.open_for`. Home Assistant schaltet danach von selbst wieder aus, auch nach
  einem Neustart, und meldet unter „Reparaturen“, wenn das nicht klappt.
- **Zeigt DuckDNS auf deinen Anschluss?** Home Assistant vergleicht den Namen alle 30 Minuten mit der wirklichen
  Internet-Adresse (Option `ddns_address_check`, ab Werk an). Neue Gründe am Sensor: `wrong_address`, `private_address`.
- **Nachricht, wenn sich jemand per VPN verbindet:** Option `vpn_events` (ab Werk aus), Ereignis-Entität je Tunnel und
  Blueprint „VPN-Verbindung melden“.
- **Geräte am besten Router** ([docs/router-choice.md](docs/router-choice.md)). Eine neue Karte in „Einfach“
  nennt Geräte, die an einem anderen Router besseren Empfang hätten, die sich ständig neu anmelden oder die
  schwach empfangen, mit einem Rat in einfachen Worten. „Experte“ zeigt dazu Messwerte, mögliche Ursache und was
  an den Routern fehlt (Enterprise, „WLAN-Abstimmung“). Verglichen werden jetzt auch Geräte an einem Router ohne
  usteer. Nur Anzeige, kein neuer Router-Aufruf.
- **Geräte in den Dashboard-Karten ordnen.** In der Karte „Netzwerk-Topologie“ zeigt der Reiter „Geräte“ jetzt wahlweise
  „Online“, „Offline“ oder „Alle“, sortiert nach Name, zuletzt verbunden oder gesehen, Router oder Empfang (schwächster
  zuerst). Der Browser merkt sich die Wahl. Die große Karte hat dieselbe Sortierung und den Filter „Offline“.
- **Zeitpunkt „zuletzt gesehen“ je Gerät.** Geräte-Tracker haben bei Abwesenheit das neue Attribut `last_seen`. Es
  übersteht einen Neustart von Home Assistant. Für Geräte, die beim Update schon weg sind, ist noch keine Zeit bekannt;
  sie kommt, sobald das Gerät wieder einmal da war.
- **Hilfe beim Aufstellen der Router** ([docs/router-placement.md](docs/router-placement.md)). Karte „Router richtig
  aufstellen“ in „Einfach“, für Administratoren: Mit dem Handy durchs Haus gehen, je Raum kurz stehen bleiben, und
  die Karte zeigt „gut“, „mittel“ oder „schwach“. Für schwache Räume nennt sie einen Platz für einen weiteren
  Router. Hing das Handy vermutlich nur am falschen Router, bittet sie zuerst um eine neue Messung. In „Experte“
  unter Enterprise, „Aufstellen“, mit dBm, Router und Band. Der Empfang kommt vom Router, der das Handy bedient
  (`iwinfo assoclist`, nur lesend und nur während des Rundgangs). Gespeichert werden Räume, kein Gerät.
- **Knopf „Mein Internet geht nicht“ in „Einfach“.** Er prüft dein Gerät, WLAN, Router und Internet und sagt in
  einem Satz, woran es liegt, dazu, was du tun kannst. Er unterscheidet auch, ob nur dieses Gerät, nur Home
  Assistant oder alle betroffen sind. Auf den Routern wird nur gelesen
  ([docs/internet-help.md](docs/internet-help.md)).
- **WLAN-Passwort auf allen Routern ändern (noch gesperrt).** Neue Karte in „Einfach“ und Tab „WLAN-Passwort“ in
  „Experte“, nur für Administratoren: einmal eingeben, alle Router übernehmen es, danach zeigt das Panel, welche
  Geräte noch fehlen. Gespeichert wird erst, wenn alle Router mit dem neuen Passwort senden; sonst holt jeder
  Router nach vier Minuten von selbst das alte zurück, auch ohne Home Assistant. Mesh und Funkstrecken behalten
  ihr Passwort. Das Passwort steht in keinem Log und wird nicht gespeichert. Bis zur Freigabe ändert die
  Funktion nichts ([docs/wifi-password.md](docs/wifi-password.md)).
- **Einrichtung: Router ohne Passwort wird erkannt.** Ein frisch installiertes OpenWrt lässt jeden herein. Der
  Dialog merkt das nach der Anmeldung und zeigt „Dieser Router hat noch kein Passwort“. Mit „Jetzt ein Passwort
  vergeben (empfohlen)“ tippst du es zweimal ein; Home Assistant trägt es am Router ein, prüft, dass der Router
  ein falsches Passwort danach ablehnt, und speichert es. Mindestens 10 Zeichen, keine Zahlen- oder Tastenreihe.
  Das Passwortfeld der Anmeldung darf dafür leer bleiben. Wer es lieber im Browser vergibt oder bewusst ohne
  Passwort weitermacht, hat dafür eigene Wege. Schon eingerichtete Router werden nicht geprüft
  ([docs/setup-guide.md](docs/setup-guide.md)). Geprüft mit simulierten Routern, noch nicht an einem echten.
- **Panel: einmalige Frage „Einfach oder Experte?“.** Ein Administrator, der das Panel zum ersten Mal öffnet, wählt
  seine Ansicht. Vorher landete er ungefragt in „Experte“, auch wenn er die Integration gerade erst eingerichtet
  hatte. Alle anderen Benutzer starten wie bisher mit „Einfach“.
- **WLAN-Nachtruhe** ([docs/wifi-night-rest.md](docs/wifi-night-rest.md)). Gewählte WLANs, zum Beispiel das
  Gäste-WLAN, gehen nachts aus und morgens von selbst wieder an. Ab Werk aus; ein Administrator richtet sie im
  Panel ein („Einfach“ und „Experte“): WLANs, Uhrzeiten, Tage, dazu ein Knopf „nur für diese Nacht“ einschalten.
  - Morgens kommt das WLAN auch dann zurück, wenn Home Assistant oder der Router in der Zwischenzeit aus war.
    Klappt es nach 15 Minuten nicht, erscheint ein Hinweis unter „Reparaturen“.
  - Hängen Kameras, Melder oder andere Smart-Home-Geräte in dem WLAN, warnt die Karte vorher und nennt sie.
  - WLANs, über die Router oder Home Assistant selbst verbunden sind, lassen sich nicht auswählen.
  - Von Hand ausgeschaltete WLANs bleiben morgens aus.
  - Die automatische Kanalwahl setzt aus, solange die Nachtruhe ein Funkmodul stilllegt.
- Panel und Karten neu gebaut, `_PANEL_VERSION` und `_CARDS_VERSION` `20261228-r171-1`.

### Changed

- **„Einfach“ ist aufgeräumt.** Statt 17 Karten untereinander stehen offen nur Zustand, Probleme und Geräte. Jedes
  weitere Thema ist eine Zeile mit Zeichen, Name und einem Satz; Antippen öffnet die Karte wie bisher. Will ein
  Thema etwas von dir (zum Beispiel „Sicherheit: 2 Dinge solltest du ansehen“), rückt seine Zeile nach oben unter
  „Was ist los?“. An „Experte“ ändert sich nichts ([docs/panel-views.md](docs/panel-views.md)).
- **Einrichtung: der letzte Schritt sagt zuerst, was zu tun ist.** Die Empfehlung „Rechte einrichten“ steht jetzt
  oben, die Liste der geprüften Funktionen darunter. Der Titel bei fehlenden Rechten heißt „Home Assistant den
  Zugriff erlauben“ statt „Dem Router fehlen Rechte“.

### Fixed

- **Der Sensor „Status der Portfreigaben“ blieb übrig,** wenn man die Option „Portfreigaben als Schalter“ ausschaltete.
  Jetzt verschwindet er mit den Schaltern.
- **802.11v wurde manchmal zu Unrecht als „an“ gemeldet:** Es zählte auch die Einstellung `ieee80211v`, die
  OpenWrt nicht kennt. Jetzt zählt nur `bss_transition`. Das betrifft die Hinweise zum Router-Wechsel.
- **Nicht verbundene Geräte in der Suche der Karten:** „vor 2 Std.“ meinte nach einem Neustart von Home Assistant den
  Neustart, nicht das Gerät. Jetzt steht dort die echte Zeit oder keine. Vor dem Namen steht auch nicht mehr der Name
  des Routers, und der Name aus der Geräteakte gilt auch hier.

## [1.70.0] - 2026-12-28

### Added

- **WireGuard, DuckDNS und Portfreigaben sehen und schalten** ([docs/remote-access.md](docs/remote-access.md)).
  - Je WireGuard-Tunnel und für DuckDNS (DynDNS) auf dem Router ein Sensor „… Status“ (läuft, Problem, aus, mit
    Grund) und ein Schalter. Sie erscheinen von selbst, wenn der Router den Dienst hat.
  - Neue Option „Portfreigaben als Schalter“ (`port_switches`, je Router, ab Werk aus): ein Schalter je vorhandener
    Freigabe und ein Sensor, der meldet, wenn der Dienst dahinter nicht mehr antwortet. Angelegt oder gelöscht wird
    nichts.
  - Im Panel Knöpfe mit Rückfrage auf den Karten „VPN“, „DynDNS“ (neu) und „Aus dem Internet erreichbar“ und in
    „Experte“. Der Tab „VPN“ heißt jetzt „VPN & DynDNS“ und zeigt jeden DuckDNS-Eintrag.
  - Schalten dürfen nur Administratoren und Automationen. Ist gerade jemand über das VPN verbunden, wird erst der zweite
    Druck angenommen, eine Automation nie. „Aus“ gilt bei VPN und DuckDNS nur bis zum Neustart des Routers.
  - Blueprint „Fernzugriff gestört“: Meldung bei einer Störung und wenn es wieder geht.

### Fixed

- **DuckDNS stand fälschlich auf „error“, wenn der Router `wget` benutzt.** `wget` schreibt auch Erfolge in die
  Fehlerdatei; das zählt nicht mehr als Fehler.
- **Aktionen über den KI-Zugang fehlten im Audit-Log des Routers.** Sie standen nur im allgemeinen Log, weil der
  Eintrag den Router nur in den Einzelheiten nannte. Jetzt gehören Einträge `llm_connector.action` zum Router und
  erscheinen auch in seiner Diagnose. Ältere Einträge bleiben, wie sie sind.
- **KI-Zugang: „neu abfragen“ fragte nicht immer neu ab.** Kam der Aufruf kurz nach einem anderen Abruf, meldete er
  sofort „done“ mit den alten Daten. Nach dem Schalten eines WLANs sah es dann so aus, als habe es nicht geklappt.
  Jetzt wartet `refresh_routers` auf einen echten Abruf (`new_data` sagt, ob der Router geantwortet hat), und
  `set_wifi_network` nennt mit `enabled` den Zustand, den der Router danach meldet.

## [1.69.2] - 2026-12-28

### Fixed

- **Automatische Kanalwahl plante einen Schritt, den sie selbst nicht schreiben darf.** Waren die erlaubten
  Kanäle eines Geräts bekannt, galt auch ein Ziel wie Kanal 149 als „sicher automatisch“. Geschrieben werden
  aber nur die Kanäle 1, 6, 11 und 36 bis 48. Der Lauf endete darum mit „vom Router abgelehnt“ und die
  Automatik pausierte; am Router änderte sich nichts (gesehen am 28.12.2026 nach der ersten Umstellung auf
  80 MHz). Solche Schritte haben jetzt die Klasse „Fachperson“ mit dem Grund „Kanal außerhalb der Automatik“.

## [1.69.1] - 2026-12-28

### Fixed

- **Automatische Kanalwahl schrieb an Routern mit den Rechten der Integration nichts.** Diese Rechte erlauben
  `uci set`, aber nicht `uci commit`. Der erste echte Lauf (ein Access Point, 160 auf 80 MHz) endete darum mit
  „vom Router abgelehnt“ und die Automatik pausierte; am Router änderte sich nichts. Jetzt fragt die Integration
  zuerst, ob sie speichern darf, ohne etwas vorzumerken. Darf sie es nicht, gehen dieselben drei Befehle über
  SSH (`uci set`, `uci commit wireless`, `wifi reload`), wie bei den WLAN-Schaltern. Ohne SSH bleibt es bei
  „abgelehnt“, und es steht nichts vorgemerkt im Router.

## [1.69.0] - 2026-12-27

### Added

- **Schmalere 5-GHz-Kanäle automatisch** ([docs/wifi-tuning.md](docs/wifi-tuning.md)). Die automatische
  Kanalwahl stellt ein 160 MHz breites 5-GHz-Funkmodul auf 80 MHz, wenn das eine Überschneidung mit einer
  eigenen Station wegnimmt. Der Kanal bleibt, der Standard (HE, VHT, EHT) auch. Nie an einem Funkmodul mit
  Mesh oder Repeater-Verbindung. Auf einem Radarkanal ist das Funkmodul danach eine bis zehn Minuten still;
  der Lauf wartet so lange, bevor er die alte Breite zurückstellt. Das kostet Spitzentempo direkt am Router.
  Es bleibt bei höchstens einer Änderung je Nacht. Wer 160 MHz behalten will, lässt die Automatik aus.
- Neuer Router-Aufruf nur für diesen Zweck: `uci set` und `uci commit` des Werts `htmode` eines Funkmoduls,
  nur zwischen 160 und 80 MHz. Ohne eingeschaltete Automatik wird er nie benutzt.

### Changed

- Karte „WLAN-Abstimmung“: „Was das System sicher selbst erledigen könnte“ zählt jetzt Änderungen statt
  Kanalwechsel, weil auch eine schmalere Kanalbreite dazugehört.
- **KI-Zugang:** Ein Router lässt sich mit dem letzten Wort seines Namens ansprechen, zum Beispiel „ap3“ für
  „Büro-AP3“. Haben mehrere Router dieses Wort, wählt der Zugang keinen aus und meldet `unknown_router`.
- Bundles neu gebaut, `_PANEL_VERSION` `20261227-autowidth-1`.

## [1.68.0] - 2026-12-27

### Added

- **Automatische Kanalwahl** ([docs/wifi-tuning.md](docs/wifi-tuning.md)). Ein Administrator schaltet sie in
  „Experte“ unter Enterprise → „WLAN-Abstimmung“ ein. Ab Werk ist sie aus. Eingeschaltet stellt die Integration
  nachts um 03:30 Uhr höchstens einen Kanal um, und nur einen Wechsel der Gruppe „sicher automatisch“: kein
  Radarkanal, kein Funkmodul mit Mesh oder Repeater-Verbindung, nie mehr Überschneidungen als vorher. Danach
  prüft sie, ob das Funkmodul auf dem neuen Kanal sendet, und stellt sonst den alten zurück. Klappt ein Wechsel
  nicht, pausiert sie, bis ein Administrator sie wieder einschaltet. Jede Änderung erscheint als
  Benachrichtigung und im Audit-Log. „Einfach“ sagt in einem Satz, ob sie an ist und was sie tut.
  An einem echten Router hat sie noch keinen Kanal umgestellt; geprüft ist sie mit simulierten Routern.
- Neuer Router-Aufruf nur für diesen Zweck: `uci set` und `uci commit` des Werts `channel` eines Funkmoduls.
  Ohne eingeschaltete Automatik wird er nie benutzt.
- **Selbstheilung, überwachter Test an einzelnen Routern** ([docs/self-healing.md](docs/self-healing.md),
  Abschnitt 19.2): Reparaturen lassen sich jetzt für einzelne Router freigeben. Für alle anderen bleibt es
  beim Zuschauen, und das Panel zeigt, für wen die Wahl gilt. Auch ein freigegebener Router ändert
  nichts, bis ein Administrator umstellt.
- Bundles neu gebaut, `_PANEL_VERSION` `20261227-bundle168-1`.

## [1.67.1] - 2026-12-27

### Changed

- **OpenWrt-Updates per Klick:** Nach dem ersten gelungenen Update eines echten Routers ist ein zweiter freigegeben,
  weiter nur mit Backup. Alle anderen bleiben gesperrt.

### Fixed

- **KI-Zugang, `router_controls` und `set_wifi_network`:** Die Zahl der verbundenen Geräte je WLAN-Netz stimmt jetzt auch auf
  Routern, die ihre Netze ohne Schnittstellen-Namen melden. Bisher stand dort immer 0, auch in der Rückfrage vor dem
  Ausschalten. Lässt sich die Zahl nicht sicher bestimmen, steht dort „unbekannt“ (`null`) statt 0.
- **KI-Zugang, Dienst „firewall“:** wird nicht mehr als gestoppt gemeldet, nur weil er keinen dauernden Prozess hat.
- **KI-Zugang, gekürzte Listen:** `truncated` ist auch dann `true`, wenn die gewählte Höchstzahl (`limit`) Einträge weglässt.
- **Netzwerkdiagnose, „Einzelheiten“:** Ein „nein“ sieht neutral aus, wo der Messpunkt nicht zutrifft, zum Beispiel bei
  einem Router ohne IPv6. Vorher stand es in Rosa wie ein Fehler.
- Bundles neu gebaut, `_PANEL_VERSION` `20261227-idle1`.

## [1.67.0] - 2026-12-27

### Added

- **OpenWrt-Updates per Klick:** Fehlt auf einem freigegebenen Router das OpenWrt-Programm „owut“ (bei Geräten mit
  wenig Flash-Speicher ab Werk so), installiert es ein eigener Knopf und prüft danach neu.
- **Panel und Dashboard-Karten auf Englisch** ([docs/panel-language.md](docs/panel-language.md)): Beide folgen der
  Sprache des Home-Assistant-Profils, mit Datum, Uhrzeit und Zahlen. Auf Deutsch bleibt alles wie bisher, jede
  andere Sprache sieht Englisch. Das Panel wechselt sofort, die Karten nach dem Neuladen der Seite. Ein Test
  verhindert, dass neue deutsche Texte ohne englische Fassung dazukommen.
- **KI-Zugang mit Aktionen, ab Werk aus** ([docs/llm-connector.md](docs/llm-connector.md#aktionen)): Neue Option
  „KI-Assistenten dürfen auch Aktionen ausführen“. Über die eigene Adresse `/api/mcp/openwrt_router_control` kann ein
  KI-Programm dann Router neu abfragen, die Netzwerkdiagnose starten, Sicherungen anlegen, nach Paket-Updates fragen,
  Geräte wecken und benennen, WLAN-Netze schalten, Dienste, WLAN und Router neu starten. Was Verbindungen trennt,
  nennt erst die Folge und braucht eine Bestätigung. `/api/mcp/openwrt_router` bleibt nur lesend.
- **Karte „OpenWrt Netzwerk-Panel“** (`custom:openwrt-panel-card`): das ganze Panel in einem Dashboard, mit
  festem Reiter und fester Höhe. Damit können KI-Werkzeuge, die nur Dashboards fotografieren, das Panel sehen.
- **Managed Switch:** Ist nur der Switch-Port eingetragen, ergänzt das Panel den Gateway-Port aus den MAC-Tabellen und
  kennzeichnet ihn als „abgeleitet“. Stehen zwei Switches gleichauf, steht „Reihenfolge unklar“ dabei.
- **Backups, Passphrase ändern:** Die Passphrase der Archiv-Verschlüsselung lässt sich in einem Durchgang ändern. Bis zum
  letzten Schritt gilt die alte weiter, danach stellt das Panel die älteren Archive von selbst um.
- **Backups:** „Ältere Archive verschlüsseln“ erfasst jetzt auch Archive entfernter Router und Dateien ohne Eintrag
  (`removed/`, `orphaned/`). Vorher blieben sie im Klartext.
- **Backups, „Zugang“:** Beim Archiv über SSH steht jetzt der Ausgang des letzten Laufs, zum Beispiel „SSH-Port nicht
  erreichbar“, statt dauerhaft „noch nicht geprüft“. Weitere Gründe stehen auf Deutsch statt als Kürzel.
- **Portfreigaben:** Per UPnP geöffnete IPv6-Zugänge erscheinen in der Liste, wenn der Router sie in einer eigenen Datei
  führt (Option `upnp_lease_file6`).
- **WLAN-Abstimmung:** Neuer Hinweis, wenn derselbe WLAN-Name auf zwei Routern verschiedene Einstellungen für den
  Wechsel hat (802.11r, k, v oder Mobility Domain). Kein zusätzlicher Router-Aufruf.
- **WLAN-Abstimmung:** Ein Router im Wartungsmodus gilt als „zurückgestellt“ und bekommt keine sicheren Schritte.
- **WLAN-Suche:** Eigene WLANs zählen auch dann nicht als fremd, wenn ein Router seine Adressen nicht meldet.
- **Netzwerkdiagnose, „Einzelheiten“:** Jeder Messpunkt zeigt auf Wunsch, was gemessen wurde, was nicht, und ob in
  derselben Zeit Einstellungen geändert wurden oder ein Sicherheitsvorfall auftrat.
- **Netzwerkdiagnose, Ziele:** Messziele, eigene Netze, lokale Domains, DNS-Name und HTTP-Pfad lassen sich jetzt im
  Panel einstellen (nur Administratoren). Die Adresse eines gespeicherten Ziels wird nicht wieder angezeigt.
- **Netzwerkdiagnose, „Verlauf“:** Neuer Hinweis, wenn Latenz, Jitter oder Verlust höher sind als für diese Verbindung
  üblich, auch für die Tests vom Router aus.
- **Backups, Export:** Neue Option „ein zweiter Admin muss zustimmen“ (ab Werk aus, gilt für alle Router): Wer eine
  Sicherung herunterladen will, kann das dann nicht mehr selbst freigeben.
- **Traffic Analytics:** „Verlauf zeigen“ an jeder Client-Karte öffnet Download und Upload dieses Geräts als Kurve.
- **WLAN-Schalter:** Senden zwei Funkmodule desselben Bands denselben Namen, zeigt jeder Schalter jetzt seine eigenen
  Geräte, sofern beide fest auf verschiedenen Kanälen stehen. Vorher blieb die Liste leer.

### Changed

- Bundles neu gebaut, `_PANEL_VERSION` `20261227-bundle167-1`, `_CARDS_VERSION` `20261227-cards167-1`.

### Security

- **SSH-Fallback:** Hat ein Administrator den SSH-Host-Key eines Routers bestätigt, akzeptiert auch die normale
  Abfrage nur noch diesen Key. Nach einer Neuinstallation des Routers den Key im Configuration Manager unter
  „Zugang“ zurücksetzen und neu bestätigen. Ohne bestätigten Key ändert sich nichts.

### Fixed

- **Topologie:** Zwei Router, die nur per Mesh verbunden sind und sich gegenseitig sehen, hängen wieder beide am Baum.
  Vorher hatte einer von ihnen keinen Weg zum Gateway.
- **Selbstheilung (weiter nur beobachtend):** Ein per SSH abgeschaltetes dnsmasq galt bis zu sechs Stunden als
  „eingeschaltet, läuft aber nicht“. Steht der Dienst, liest die Integration jetzt sofort neu nach.
- **KI-Zugang:** Nach einem Neustart von Home Assistant fehlte er bei einer Anlage mit nur einem Router, bis die
  Option neu gespeichert wurde.

## [1.66.0] - 2026-12-27

### Added

- **OpenWrt-Updates per Klick, erster Einsatz** ([docs/firmware-update.md](docs/firmware-update.md)): Für einen
  einzelnen, vom Besitzer benannten Router geöffnet, nur mit Backup. Für alle anderen bleibt die Funktion gesperrt.
- **Router-Karte:** Die Aktivitäts-LED blinkt ab dem ersten Blick, weil Home Assistant den Verkehr je Port jetzt
  selbst misst (Mittel zwischen zwei Abfragen). Die Port-Details zeigen ihn als „Verkehr“.
- **„Ich kenne dieses Gerät“** steht jetzt im Geräteformular („Name und Notiz ändern“), solange das Security Center
  an ist. Vorher ging das nur im Security Center.
- **Topologie:** Administratoren können die Anordnung der Router „Für alle speichern“. Wer in seinem Browser selbst
  etwas verschiebt, behält seine eigene Anordnung.
- **Zeitreise:** „Im Tab … öffnen“ führt jetzt zur Stelle selbst: im Configuration Manager zur genannten Version,
  sonst zum Zeitverlauf, zum Testverlauf oder zu den Anomalien statt zur Übersicht.
- **Kanalplan:** Der Vorschlag nutzt die Kanäle, die jedes Gerät bei seiner Kanalbreite nutzen darf, wenn die Option
  „Funkanalyse: erlaubte Kanäle lesen“ an ist. Ohne diese Liste steht weiter „ungeprüft“ dabei.
- **KI-Assistent verbinden:** Die Router-Option verlinkt den fertigen Text, mit dem eine KI beim Verbinden hilft.
- Bundles neu gebaut, `_PANEL_VERSION` `20261227-bundle166-1`, `_CARDS_VERSION` `20261227-cards13`.

### Fixed

- **Netzwerkdiagnose:** Antwortet die nächste Station nicht mehr, die früher geantwortet hat, steht dort genau das
  statt „Mögliche Firewall-Einschränkung“.
- **Stabilität und Zeitreise:** Geräte an einem Access Point zeigen jetzt Namen und IP-Adresse, die nur der Router mit
  dem DHCP-Dienst kennt. Vorher stand dort oft nur die MAC-Adresse.
- **Backups:** Nach einem Neustart von Home Assistant wird ein Router nicht mehr ein zweites Mal gesichert, wenn der
  Tageslauf keine Änderung gefunden hatte.
- **Diagnose:** Ein eigener Router am Mesh erscheint nicht mehr als „WLAN-Client ohne IP-Adresse“.
- **Topologie:** Lange Zeilen am Kabel brechen um, „Vertrauen“ steht auf Deutsch.

## [1.65.0] - 2026-12-27

### Added

- **Internet-Pause je Gerät, noch gesperrt** ([docs/internet-pause.md](docs/internet-pause.md)): Karte im Panel,
  Schalter je Gerät und Blueprint „Nachtruhe“ sind fertig, erscheinen aber erst nach einer Abnahme an einem
  echten Gateway.
- **OpenWrt-Updates per Klick, noch gesperrt** ([docs/firmware-update.md](docs/firmware-update.md)): Karte
  „Router-Updates“ in „Einfach“ und Tab „Updates“ in „Experte“, nur für Administratoren. Ein Router oder
  alle, mit Backup vorher (abwählbar mit Warnung). Erst prüfen, dann bestätigen, dann ein Router nach dem
  anderen, der Hauptrouter zuletzt, Halt beim ersten Fehler. Einstellungen und Zusatzpakete bleiben
  erhalten. **Es lässt sich noch nichts starten:** Vorher kommt eine Abnahme an einem echten Router.
- **Schutz für Mesh und Uplink:** WLAN-Schalter, die Router miteinander verbinden, lassen sich nicht mehr aus
  Versehen ausschalten. **Wichtig für Automationen:** Schaltet eine Automation so ein Netz aus, bricht sie jetzt
  mit einem Fehler ab, und unter „Reparaturen“ steht ein Hinweis mit einem Knopf zum Erlauben. Dasselbe erlaubt
  die Router-Option „Mesh und Uplink dürfen ausgeschaltet werden“. Einschalten geht immer.
- **Zeitreise aus der Topologie öffnen:** Rechtsklick auf einen Router → „Zeitreise“, schon auf ihn gefiltert.
- **Dashboard-Karte:** Download und Upload mit Verlauf und Höchstwert der letzten Stunde.
- **Selbstheilung:** Der Freigabe-Dialog sagt, wenn Geräte mit fest eingetragenem DNS-Server nicht zu sehen sind.
- Bundles neu gebaut, `_PANEL_VERSION` `20261227-bundle165-1`, `_CARDS_VERSION` `20261227-cards12`.

### Fixed

- **SSH mit bestätigtem Schlüssel:** Bricht die Verbindung mitten in einem Befehl ab, etwa weil der Router
  neu startet, gilt das jetzt als „nicht erreichbar“ und nicht mehr als unerwarteter Fehler.
- **Panel am Handy, Ansicht „Experte“:** In der Client-Liste stand vom Namen nur der Anfang („Goo…“), und die
  IP-Adresse lag unter der Signalanzeige. Name, Adresse und Signal haben jetzt eigene Zeilen. Die Verkabelung
  zeigt Quelle, Ziel, Ports und VLANs untereinander statt in einer Tabelle zum seitlichen Schieben.
- **Diagnose:** „0 kritisch“ ist nicht mehr rot hinterlegt.
- **Selbstheilung:** Eine Störung verschwindet nach einer abgelehnten Vorabprüfung nicht mehr für bis zu fünf
  Minuten, und der Grund der Ablehnung bleibt auch bei gefilterter Liste sichtbar.

## [1.64.0] - 2026-12-27

### Added

- **Tests vom Router aus** in der Netzwerkdiagnose ([Abschnitt 16](docs/network-diagnostics.md)). Jeder
  Router prüft auf Wunsch selbst den Weg zu seiner nächsten Station: ein Access Point zum Hauptrouter,
  der Hauptrouter zum Modem oder Anbieter. Damit bekommen Access Points Antwortzeit, Verlust, Jitter
  und eine echte Bewertung statt „unbekannt“, und der Binärsensor „Gateway erreichbar“ einen Wert. Ab
  Werk aus. Drei kleine Pakete, höchstens alle 15 Minuten (einstellbar ab 5 Minuten), nie zwei Router
  gleichzeitig, nicht bei hoher Last oder wenig Speicher.
- **Karte „Verbindung der Router“ in „Einfach“**: sagt je Router, ob es klemmt und was man tun kann. Ein
  Administrator schaltet die Prüfung dort ein und aus. „Experte“ zeigt die Messwerte und den Verlauf.
- Es sind keine neuen Router-Rechte nötig, wenn auf dem Router LuCI installiert ist und sich Home
  Assistant als `root` anmeldet. Fehlt das Recht, steht dort „nicht geprüft“ mit dem Grund. An echten
  Routern noch nicht geprüft.
- **Gerät aufwecken** ([docs/device-records.md](docs/device-records.md#gerät-aufwecken)). Administratoren wecken
  einen ausgeschalteten Computer oder Netzwerkspeicher in der Geräteliste mit einem Knopf (Wake-on-LAN). Das
  Wecksignal sendet Home Assistant, nicht der Router. Das Panel sagt dazu, wenn das Gerät in einem anderen
  Netz liegt und das Signal es wahrscheinlich nicht erreicht.
- **Router-Sicherungen verschlüsseln** ([docs/configuration-manager.md](docs/configuration-manager.md),
  Abschnitt 15). Freiwillig, ab Werk aus, mit Passphrase und Notfall-Code. Neue Archive werden danach
  ohne Eingabe verschlüsselt gespeichert; geöffnet werden sie nur mit einem der beiden Geheimnisse.
  Vorhandene Archive bleiben lesbar und werden erst auf Knopfdruck umgewandelt, das alte Archiv geht
  erst nach erfolgreicher Prüfung des neuen. **Sind Passphrase und Notfall-Code beide verloren, kann
  niemand die verschlüsselten Archive öffnen.** Ältere Versionen der Integration können sie nicht lesen.
- **Gespeicherte Versionen löschen und beschreiben.** Löschen fragt immer nach, nennt die Folgen und
  lässt geschützte Versionen aus. Am Router ändert sich nichts.
- **Zwei Router vergleichen.** Die neuesten Sicherungen nebeneinander, auffällige Unterschiede getrennt
  von üblichen wie Name, Adresse und Kanal. Geheimnisse bleiben verborgen, kein Router wird gefragt.
- **Karte „Router-Sicherungen“ in „Einfach“**, nur für Administratoren, mit denselben Funktionen in
  Alltagssprache. Mit simulierten Routern geprüft, an echten noch nicht.
- **Warnung bei hoher CPU- oder RAM-Last auch für Access Points,** bisher nur für das Gateway.
- **Meldung bei ungewöhnlich viel Internet-Nutzung:** Ereignis `openwrt_router_unusual_usage_event` und
  fertige Automation „Internet mehr genutzt als sonst“. Ohne Automation kommt keine Meldung.
- **Internet-Protokoll mit Antwortzeit** und Anteil der Prüfungen ohne Antwort, in „Experte“ auch je Tag. Ohne
  zusätzliche Abfrage.
- **Clients nach VLAN filtern** (Ansicht „Clients“, ab zwei VLANs).
- **Fachbegriffe in den Dashboard-Karten:** Ein Tipp auf „MAC-Adresse“, „VLAN“ oder „WAN-IP“ zeigt eine
  kurze Erklärung.
- **Security Center: Router mit Hostnamen** (statt IP) werden als Absender im Syslog-Empfang erkannt. Home
  Assistant löst den Namen alle 10 Minuten auf.
- **Karte „Sicherheit“ in „Einfach“:** sagt in Alltagssprache, ob etwas aufgefallen ist und was zu tun ist.
  Einschalten geht mit einem Knopf, am Router ist nichts einzurichten. „Das ist in Ordnung“ hakt einen
  Hinweis ab. Siehe `docs/security-center.md`.
- **Security Center wertet das Router-Protokoll selbst aus,** ohne Syslog und ohne weiteren Router-Aufruf.
  Das ist die neue Vorgabe; eine gespeicherte Wahl bleibt.
- **Neue Hinweise im Security Center:** mehrmals falsches Passwort am Router, Anmeldung aus dem Internet,
  neue Portfreigabe, unbekannter Sender mit dem eigenen WLAN-Namen (nur bei einer WLAN-Suche), dieselbe
  Geräteadresse an zwei Routern. Es wird weiterhin nur beobachtet, nichts gesperrt.
- **Schild in der Topologie** an Routern und Geräten mit offenen Sicherheitshinweisen.
- **Adresse des Syslog-Empfängers einstellbar.**
- Bundles neu gebaut, `_PANEL_VERSION` `20261227-bundle164-1`, `_CARDS_VERSION` `20261227-cards11`.

### Changed

- **Alle bekannten Geräte:** Bei Kabelgeräten steht jetzt auch, an welchem Router sie hängen.
- **Router-Namen statt Kürzel** im Security Center, in der Netzwerkdiagnose und in den anderen Tabs unter
  „Enterprise“.
- **Security Center: Belege in Worten,** zum Beispiel „Fehlgeschlagene Anmeldungen: 9“ statt
  „login_failures=9“. Der Hinweis auf blockierte Verwaltungszugriffe zählt nur noch Zugriffe auf einen Router.
- **Suche in der Topologie** dunkelt Karten ohne Treffer ab. Gleiche Belege einer Störung stehen in einer
  Zeile mit Anzahl.
- **Topologie:** Eine abgeleitete Verbindung zum Managed Switch hat eine eigene Linie mit „abgeleitet“ und
  sieht nicht mehr wie eine Vermutung aus.
- **Vorher/Nachher:** Ein Gerät, das nur den Router gewechselt hat, steht nicht mehr als „weg“ da.
- **Configuration Manager:** Die Wiederherstellungs-Prüfung startet erst mit dem Knopf „Version prüfen“,
  nicht schon beim Öffnen.
- **Protokoll:** Wird dieselbe Anfrage immer wieder abgelehnt, steht sie höchstens fünfmal je 10 Minuten im
  Protokoll. Weitere Ablehnungen werden gezählt.
- **Traffic Analytics:** Aufräumarbeiten stehen nicht mehr unter „Verworfen“, sondern in einer eigenen Zeile.
- **Client-Stabilität:** Geräte an der Grenze zur Schlaf-Erkennung wechseln die Klasse nicht mehr ständig.
  Kurze Gäste (zusammen unter 1 Stunde online) werden 7 Tage nach dem letzten Kontakt vergessen.

### Fixed

- **Karte „Netzwerk-Topologie“:** Lange Gerätenamen unter „Meiste Daten“ werden umgebrochen statt
  abgeschnitten, das Feld nutzt in schmalen Karten die ganze Breite. Ein Switch ohne bekannten
  Anschluss steht als „Anschluss unbekannt“ da, nicht als „Kabel (vermutet)“.
- **„Ansicht anpassen“** zeigt jetzt die ganze Topologie. Die Beschriftung „LAN1“ am Kabel zum Switch liegt
  nicht mehr hinter der Karte.
- **Beim Überfahren einer Karte** in der Topologie treten die unbeteiligten Karten jetzt wirklich zurück.
- **Zeitreise:** Was sich geändert hat, während sie ausgeschaltet war, steht nicht mehr mit dem Zeitpunkt
  des Einschaltens da.
- **RAM-Verlauf** zeigt bei fehlendem Messwert eine Lücke statt 0 %.
- **WiFi Intelligence:** MAC-Adressen mit Leerzeichen werden in Freitext jetzt auch unkenntlich gemacht.
- **Portfreigaben: Telefonie wird nicht mehr als „Webmin“ gedeutet.** Eine Freigabe nur für UDP wird
  jetzt nur noch mit Diensten verglichen, die UDP benutzen.

## [1.63.0] - 2026-12-27

### Added

- **Prompts für die Installation mit KI-Hilfe** in der [README](README.md#-mit-ki-hilfe-installieren),
  auf Deutsch und Englisch: einer für Installation und ersten Router, einer zum Verbinden einer KI mit
  dem nur lesenden LLM-Konnektor. Die KI fragt dabei nie nach Passwörtern oder Tokens.
- **Portfreigaben: Was ist aus dem Internet erreichbar?** In „Einfach“ sagt die Karte „Aus dem Internet
  erreichbar“ je Zugang, was dahinter steckt, ob es ein Risiko ist und was zu tun ist. In „Experte“ zeigt
  der Tab „Portfreigaben“ unter „Enterprise“ Ports, Ziel, Absender, UPnP und alles, was nicht ausgewertet
  wurde. Gelesen werden Portweiterleitungen, Firewall-Regeln und UPnP-Freigaben des Internet-Routers, nur
  beim Ansehen und höchstens alle zehn Minuten. Nur für Administratoren, am Router wird nichts geändert.
  Ist etwas nicht lesbar, steht dort „nicht bekannt“ statt „nichts offen“. Siehe `docs/port-openings.md`.
- **Panel: VPN-Status für WireGuard,** nur lesend. „Einfach“ sagt, ob das VPN läuft und wer verbunden ist;
  „Experte“ zeigt unter „Enterprise“ → „VPN“ je Gegenstelle den letzten Handshake und die Datenmengen, für
  Administratoren auch Endpunkt und erlaubte Netze. Private und geteilte Schlüssel werden nie gelesen.
  Gefragt wird nur bei offenem Panel und nur auf Routern mit WireGuard. Braucht `luci-proto-wireguard`
  auf dem Router; die Rechte-Datei der Integration bleibt unverändert. Siehe `docs/vpn-status.md`.
- **Geräteakte: eigener Name, Art, Besitzer und Notiz je Gerät** ([docs/device-records.md](docs/device-records.md)).
  Administratoren tragen sie in „Einfach“ und „Experte“ ein. Der Name erscheint im ganzen Panel und in den
  Dashboard-Karten, auch für Kabelgeräte. Gespeichert wird nur in Home Assistant, nicht auf den Routern;
  Besitzer und Notiz bekommen nur Administratoren. Namen aus dem Security Center gelten weiter.
- **Alle bekannten Geräte** im Panel: auch Geräte am Kabel und solche, die gerade nicht da sind.
- **Anwesenheit auch für Geräte am Netzwerkkabel.** In den Optionen eines Routers wählst du Geräte aus
  (`wired_presence_devices`); jedes gewählte bekommt wie ein WLAN-Gerät einen Geräte-Tracker mit
  „zu Hause“ oder „abwesend“, dazu Router und Buchse. Ab Werk ist keines gewählt: Ohne Auswahl entsteht
  keine neue Entität, bestehende Tracker bleiben unverändert. Wie schnell ein Gerät als abwesend gilt,
  stellt `wired_presence_away_minutes` ein (Vorgabe 10 Minuten). Kein zusätzlicher Router-Aufruf.
  Details: `docs/wired-presence.md`.
- **Reparatur statt Dauermeldung bei „… wird über SSH abgefragt“.** Der Hinweis steht jetzt unter
  „Einstellungen → Reparaturen“ und verschwindet von selbst. Sein Knopf richtet die Rechte-Datei auf dem
  Router ein, erst nach Bestätigung.
- **Wartezeit für „abwesend“ einstellbar** (Option am Router, 2 bis 60 Minuten, Standard wie bisher
  2 Minuten). Hilft bei Handys, die im Schlaf kurz aus dem WLAN gehen.
- Bundles neu gebaut, `_PANEL_VERSION` `20261227-bundle163-1`, `_CARDS_VERSION` `20261227-cards7`.

### Changed

- **Installationsanleitung für Home Assistant 2026.11 und neuer:** Dort ist HACS als Marketplace fest
  eingebaut. README und INSTALL.md beschreiben jetzt beide Wege.
- **Neue OpenWrt-Router werden vollautomatisch gefunden** ([docs/discovery.md](docs/discovery.md)).
  Du musst nichts mehr einschalten: Die Karte „Entdeckt“ führt direkt in den Startassistenten, nur
  Benutzername und Passwort fehlen noch. Der Schalter je Router „Weitere OpenWrt-Geräte im LAN
  vorschlagen“ (`discovery_suggest`) entfällt. **Ein dort gespeichertes „aus“ zählt nicht mehr.** Wer
  keine Vorschläge möchte, schaltet einmal „Neue OpenWrt-Router automatisch finden“
  (`discovery_auto`) aus; das gilt dann für alle Router und alle Erkennungswege.
- Antwortet ein neuer Router nicht gleich, etwa weil er noch startet, wird er später erneut geprüft
  statt erst nach einem Neustart von Home Assistant.
- **Router-Optionen in Alltagssprache.** Jedes Feld hat einen kurzen Text mit einer Empfehlung. Die Felder
  stehen in aufklappbaren Abschnitten, getrennt nach „nur dieser Router“ und „für alle Router“. Einzelheiten
  stehen in [docs/router-options.md](docs/router-options.md). Gespeicherte Einstellungen und Vorgaben
  bleiben gleich, einige Felder heißen neu.
- **Client-Stabilität:** Die Tabelle stockt nicht mehr beim ersten Abruf jeder Stunde, die Werte werden
  vorher in kleinen Schritten berechnet.

### Fixed

- **WLAN fehlte dauerhaft,** wenn der Router beim ersten Abruf auf keinem Weg geantwortet hat. Die
  Integration sucht jetzt mit wachsendem Abstand weiter.
- **Dienst-Schalter und -Knöpfe fehlten bis zum Neuladen,** wenn die Diensteliste beim Start nicht kam.
- **Raten je Schnittstelle** waren nach manuellem Aktualisieren ungenau.
- **Router ohne WLAN** meldeten fälschlich „SSH-Fallback aktiv“.
- **Configuration Manager:** Die Warnung „zu wenig Platz auf dem Router“ in der Restore-Prüfung konnte nie
  erscheinen. Das Größenlimit entfernt keine geplante Version mehr, wenn eine manuelle gereicht hat.
  Lesende Adressen lehnen eine mitgeschickte Signatur ab.
- Ein ignorierter Router taucht nicht mehr auf, wenn er sich mit einer anderen seiner MAC-Adressen
  meldet.
- Nach einem Neustart wird ein eigener Router, der noch nicht geladen oder gerade aus ist, nicht als
  neues Gerät angeboten, wenn ein anderer Router ihn unter einer weiteren Adresse sieht.

## [1.62.0] - 2026-12-27

### Added

- **WLAN-Abstimmung: alle Router als ein WLAN** ([docs/wifi-tuning.md](docs/wifi-tuning.md)). Aus dem
  Kanalplan wird eine Reihenfolge einzelner Kanalwechsel, nach denen es nie schlechter ist als vorher.
  Jeder Schritt hat eine Klasse: sicher automatisch, entscheidet eine Fachperson, nie automatisch
  (Mesh-Verbindung, Verbindung eines Repeaters), dazu Gründe und Rückweg. In „Einfach“ als Karte in
  Alltagssprache ohne Knopf, in „Experte“ als Tab „WLAN-Abstimmung“ unter „Enterprise“. Nur Anzeige:
  Die Integration stellt keinen Kanal um.
- **WLANs der Nachbarn.** Ein Administrator kann in „Experte“ nach fremden WLANs suchen lassen. Das
  Panel zeigt je Kanal, wie viele die Router hören und wie stark, und die Abstimmung bezieht das ein.
  Die Suche läuft nie von selbst, lässt Funkmodule mit Mesh, Repeater-Verbindung oder Radarkanal aus
  und kann ein Funkmodul für wenige Sekunden stocken lassen. Namen und Adressen fremder WLANs werden
  nicht gespeichert und nicht angezeigt. An echten Routern noch nicht geprüft.
- **Gemessene Überschneidungen.** Die Suche hört auch die eigenen Stationen. Je Überschneidung steht
  danach, ob sich die zwei Stationen stark, mittel, schwach oder gar nicht hören. Was sich kaum hört,
  zählt als harmlos; ohne Messung wird nichts harmlos genannt.
- **Hinweise zu Kanalbreite, Sendeleistung und Roaming** in der WLAN-Abstimmung: breite Kanäle auf
  2,4 GHz, weniger Überschneidungen mit 80 MHz samt den Wechseln je Funkmodul, sehr unterschiedliche
  Sendeleistung, zwei laute Stationen auf einem Kanal, Client-Steuerung (usteer) nur auf einem Teil der
  Router. Nur Hinweise für eine Fachperson, nichts wird geändert.
- **Automatische Kanalwahl, gesperrt.** Der Lauf (ein Schritt, Nachprüfung, sonst zurück auf den alten
  Kanal) ist gebaut und mit sieben simulierten Routern getestet. Er ist in dieser Version nicht
  erreichbar: Der gemeinsame Schreibweg ist nicht freigegeben, und es gibt keinen Router-Aufruf, der
  einen Kanal setzt.
- **Dritte Dashboard-Karte: Netzwerk-Topologie** (`custom:openwrt-topology-card`). Zeigt als Zeichnung,
  wer an wem hängt: Internet, Hauptrouter, Switch und alle Router, mit Kabel, WLAN und Empfang. Antippen
  zeigt die Geräte dahinter, dazu Gerätesuche und Problemliste. Auf breiten Seiten als Baum, am Handy als
  eingerückte Liste. Dieselben Daten wie im Panel. Siehe `docs/dashboard-cards.md`.
- **Sie löst die ältere, von Hand installierte Karte gleichen Namens ab.** Deren Einstellungen gelten
  weiter. Die alte Datei las Daten, die der Sensor nicht mehr liefert, und zeigte deshalb 0 Geräte und
  immer „Alles in Ordnung“. Nach dem Update erscheint auf vorhandenen Dashboards die neue Karte; der
  alte Eintrag unter „Ressourcen“ ist überflüssig und kann weg.
- **Hersteller statt nackter MAC-Adresse.** Geräte ohne Namen heißen im Panel zum Beispiel
  „Raspberry Pi …12:34“, jetzt auch Kabelgeräte an Router- und Switch-Ports. Der Hersteller steht
  außerdem im Wochenbericht („Gerät von Sonos“), in der Geräteliste des Security Centers (nur für
  Administratoren), bei nicht verbundenen Geräten in der Kartensuche, als Attribut `vendor` am Device
  Tracker und im Ereignis `openwrt_router_new_device_event`. Der Blueprint „Neues Gerät im WLAN“ nutzt
  ihn. Namen und IDs der Entitäten bleiben gleich.
- **Private Adressen werden erklärt.** Viele Handys nutzen eine zufällige Adresse, dazu gibt es keinen
  Hersteller. Dort steht jetzt „nicht erkennbar (Gerät nutzt eine private Adresse)“ statt „—“.
- **Selbstheilung: eine Wahl für alle, in „Einfach“ und „Experte“.** „Nur zuschauen“, „Vorher fragen“
  oder „Sicheres automatisch reparieren“. „Einfach“ zeigt Störungen in Alltagssprache, „Experte“
  dazu die Stufe je Router, die Grenzen und die Gründe. **Reparieren ist weiter gesperrt:** Beide
  neuen Stufen lassen sich noch nicht wählen, an den Routern ändert sich nichts.
- **Selbstheilung: Probelauf der Automatik.** Bei passenden Störungen hält die Integration fest, ob
  die Automatik repariert oder gefragt hätte und warum, ohne einen Router anzusprechen. Regeln und
  was vor einer Freigabe fehlt: `docs/self-healing.md`, Abschnitt 19.
- **Internet-Nutzung verständlich** ([docs/internet-usage.md](docs/internet-usage.md)): In „Einfach“ sagt
  eine Karte, ob heute mehr als sonst geladen oder gesendet wurde, wer das wahrscheinlich ist und ob
  etwas zu tun ist. In „Experte“ steht dieselbe Einschätzung oben in „Traffic Analytics“, mit
  Vergleichswerten, 14 Tagen und allen WLAN-Geräten. Die Einschätzung läuft von selbst, auch ohne
  Traffic Analytics. Keine zusätzliche Router-Abfrage.
- **„Verbrauch je Gerät messen“:** Administratoren schalten Traffic Analytics im Panel an allen Routern
  auf einmal ein. An den Routern wird nichts geändert.
- Bundles neu gebaut, `_PANEL_VERSION` `20261227-bundle162-1`, `_CARDS_VERSION` `20261227-cards5`.

### Changed

- **Vollständige Herstellerliste.** Statt 668 handgepflegter Einträge liefert die Integration die
  öffentliche IEEE-Liste mit rund 57 000 Einträgen mit (Stand Juni 2026, etwa 460 KB). Nachgeschlagen
  wird in Home Assistant, keine Adresse wird irgendwohin gesendet. Es ist der Hersteller des
  Netzwerkchips, nicht immer die Marke auf dem Gerät.
- **Verbrauch je Gerät mit Namen:** Die neue Einschätzung zeigt WLAN-Geräte mit Namen, für alle, die das
  Panel sehen dürfen. Die übrigen Abschnitte von Traffic Analytics bleiben bei Pseudonymen, gespeichert
  wird die Zuordnung nicht.

### Fixed

- **Falsche Hersteller.** 359 der 668 alten Einträge passten nicht zur IEEE-Liste (falscher Hersteller
  oder gar nicht vergeben). Die zweite, gleiche Tabelle im Panel ist entfernt.
- Der Hinweis „Möglicher Router/Repeater“ prüft nur noch echte Namen, nicht einen aus dem Hersteller
  gebildeten.
- **Traffic Analytics: Mengen je Client** für 1 h, 24 h, 7 Tage und 30 Tage standen immer auf „nicht
  verfügbar“, obwohl der Verlauf sie enthielt.
- **Wochenbericht: falsche Begründung für fehlende Tage.** Tage vor dem Beginn der Aufzeichnung standen
  als „Home Assistant lief da nicht“ im Bericht, auch direkt nach dem Update auf 1.61.0. Genannt werden
  jetzt nur noch Lücken, die der Beginn der Aufzeichnung nicht erklärt.
- **Wochenbericht: keine Dauer mehr bei Neustarts** in „Einfach“. „Ein Router wurde neu gestartet, 31
  Minuten“ meinte, wie lange der Vorfall offen war, nicht den Neustart.
- **Panel und Karten: kein erfundener Empfang mehr.** Geräte, für die ein Router keinen Messwert
  liefert, standen mit „0 dBm“ und vollem Balken oder mit „-65 dBm“ da. Jetzt steht dort „nicht
  gemessen“, und sie zählen nicht mehr im Durchschnitt.
- **Panel, „Vergleich“ ohne Snapshots:** Symbol wird überall angezeigt, Hinweis steht in der Mitte.
- **Dashboard-Karten:** Router standen in der Gerätesuche in einem zu großen Kasten.

## [1.61.0] - 2026-12-27

### Added

- **Panel: Gäste-WLAN mit QR-Code** in der Ansicht „Einfach“. Zeigt vorhandene Gäste-WLANs und ob sie
  an sind; nach Freigabe durch einen Administrator auf Antippen QR-Code und Passwort, auf Wunsch auch
  für andere Benutzer des Panels. Nie für WLANs, die ins Heimnetz (`lan`) führen oder ihr Passwort mit
  einem anderen WLAN teilen. Das Passwort steht in keiner Entität, Option, Diagnose und in keinem Log;
  der QR-Code entsteht im Browser. Am Router wird nichts geändert. Siehe `docs/guest-wifi.md`.
- **Wochenbericht über das Netz** ([docs/weekly-report.md](docs/weekly-report.md)): Probleme, neue
  WLAN-Geräte, geladene und gesendete Datenmenge und wie viele Geräte gleichzeitig im WLAN waren. In „Einfach“
  steht er als Karte in Alltagssprache, in „Experte“ als Tab „Wochenbericht“ unter „Enterprise“ mit
  allen Zahlen. Zeiten ohne Daten nennt der Bericht ausdrücklich. Er nutzt nur, was die Integration
  ohnehin abfragt, und bleibt in Home Assistant. Gespeichert werden die letzten 12 Wochen.
- **Benachrichtigung zum Wochenbericht,** montags ab 8 Uhr in Home Assistant. Sie ist aus und lässt
  sich von Administratoren im Panel einschalten. Unabhängig davon gibt es das Ereignis
  `openwrt_router_weekly_report_event` für eigene Automationen, zum Beispiel aufs Handy.
- **Internet-Protokoll: wie oft und wie lange war das Internet weg?** In „Einfach“ als Karte, in
  „Experte“ unter „Alarme“, für 7, 30, 90 Tage oder 1 Jahr. „Datei für den Anbieter speichern“ legt
  eine druckbare Datei an, „Experte“ zusätzlich eine Tabelle (CSV); beide ohne Namen, Adressen oder
  Geräte. „Router nicht erreichbar“ und „nicht gemessen“ (etwa während eines Neustarts von Home
  Assistant) stehen getrennt und zählen weder als Ausfall noch als „lief“. Keine zusätzliche
  Router-Abfrage; aufgezeichnet wird ab dieser Version, 400 Tage lang. Details:
  `docs/internet-log.md`.
- **Hinweis auf neue OpenWrt-Versionen.** Jeder Router bekommt die Update-Entität „OpenWrt-Version“ mit
  installierter und neuester Version und Link zu den Änderungen. Hinkt ein Router hinterher, steht das
  auch unter **Einstellungen → Reparaturen**, ein Hinweis je neuer Version. **Nur Anzeige:** Es gibt
  keinen Installieren-Knopf.
  - „Aktuell“ steht dort nur, wenn es belegt ist. Snapshot, Eigenbau, ein Gerät ohne passenden
    Eintrag in der offiziellen Liste oder eine nicht erreichbare Quelle ergeben „unbekannt“, das
    Attribut `reason` nennt den Grund.
  - Home Assistant fragt dafür höchstens einmal am Tag für alle Router zusammen
    `downloads.openwrt.org`. Gesucht wird lokal; Angaben über Router, Netz oder Nutzer werden nicht
    gesendet. **Folge:** Bisher ging nur der Verbindungstest (8.8.8.8) ins Internet, das kommt neu dazu.
    Abschaltbar je Router in den Optionen (`release_check_enabled`, standardmäßig an).
- **Startassistent für neue Router.** Er fragt nur Adresse und Passwort, findet Port und Protokoll
  selbst und erklärt bei Problemen, was zu tun ist (Gerät aus, falsche Adresse, Paket fehlt, kein
  OpenWrt, falsches Passwort). Der bisherige Weg mit allen Angaben bleibt wählbar. Details:
  `docs/setup-guide.md`.
- **Option „Rechte-Datei auf dem Router aktuell halten“** (`acl_auto_deploy`, standardmäßig an).
- **Panel: Fachbegriffe erklären sich beim Antippen.** Gepunktet unterstrichene Wörter wie dBm, Kanal,
  VLAN oder Roaming öffnen eine kurze Erklärung in Alltagssprache, am Handy per Tippen, am Computer
  auch mit der Tastatur. Alle Begriffe stehen in „Experte“ unter „Einst.“ und in „Einfach“ unter
  „Hilfe“. Deutsch oder Englisch, je nach Sprache des Home-Assistant-Profils. Siehe
  `docs/panel-glossary.md`.
- Bundle neu gebaut, `_PANEL_VERSION` `20261227-bundle161-1`, `_CARDS_VERSION` `20261227-cards2`.

### Changed

- **Die Prüfung der Rechte ist jetzt eine verständliche Auswahl** statt einer Checkliste mit
  Häkchen, auch bei entdeckten Routern. Die Befehle zum Selbstausführen stehen in einem eigenen
  Schritt.

### Fixed

- **Die Rechte-Datei (rpcd-ACL) landete auch ohne Zustimmung auf neuen Routern.** Blieb das Häkchen
  bei der Einrichtung leer, schrieb die Integration sie direkt danach beim ersten Start trotzdem.
  Wer jetzt „ohne am Router etwas zu ändern“ wählt, bekommt genau das. Für schon eingerichtete
  Router ändert sich nichts, die Datei wird dort weiter aktuell gehalten.

## [1.60.0] - 2026-12-27

### Added

- **Zwei Dashboard-Karten.** „OpenWrt Router (klein)“ zeigt auf einen Blick, ob alles läuft;
  „OpenWrt Router (groß)“ füllt eine ganze Dashboard-Seite. Oben steht eine Gerätesuche nach Name
  oder MAC-Adresse (auch IP, Hersteller, Router und nicht verbundene Geräte). Inhalt und Reihenfolge
  sind im Karten-Editor einstellbar, dazu Ansicht „Einfach“ oder „Experte“ und zwei Aussehen. Die
  Integration liefert die Karten selbst aus, ohne Eintrag unter „Ressourcen“. Sie zeigen nur an und
  folgen der Freigabe des Netzwerk-Panels. Siehe `docs/dashboard-cards.md`.
- **Panel: Ansicht „Einfach“ und „Experte“.** „Einfach“ ist eine Seite in Alltagssprache: ein Satz
  zum Zustand, Internet, Router, Geräte und Probleme, zu jedem Problem ein Rat, Gerätesuche nach
  Name, MAC- und IP-Adresse, Empfang „gut/mittel/schwach“ und eine kurze Hilfe. „Experte“ ist das
  bisherige Panel. Gewechselt wird oben im Panel oder unter „Einst.“, die Wahl merkt sich der Browser.
  Die Problemzahl ist in beiden Ansichten dieselbe.
  **Folge:** Ohne gespeicherte Wahl starten Administratoren wie bisher mit „Experte“, alle anderen
  Benutzer eines freigegebenen Panels mit „Einfach“. Der Schalter ändert nur die Anzeige; Rechte
  prüft weiter das Backend.
- Bundle neu gebaut, `_PANEL_VERSION` `20261227-simpleview-2`, neues Karten-Bundle
  `router-cards.js`, `_CARDS_VERSION` `20261227-cards1`.

### Fixed

- **Panel: falsches Problem „Internet nicht erreichbar“ direkt nach einem Neustart.** Solange noch
  keine Ping-Messung vorliegt, zählt das nicht mehr als Problem.

## [1.59.15] - 2026-12-27

### Added

- **Drei fertige Automationen (Blueprints) zum Importieren:** neues Gerät im WLAN, Router nicht
  erreichbar (eine Automation für alle Router) und Internet weg, je mit Dienst für die Meldung.
  Import-Links stehen in der README. Der bisherige Blueprint für einen einzelnen Router bleibt.
- **Ereignis `openwrt_router_new_device_event`** für ein WLAN-Gerät, das noch kein Router gemeldet
  hat (MAC, Name, IP, SSID, Router, private MAC ja/nein). Die erste Geräteliste eines neu
  eingerichteten Routers löst nichts aus.

### Changed

- Bundle neu gebaut, `_PANEL_VERSION` `20261227-panelcheck-1`. Self-Healing nur in der Anzeige
  geändert, `WRITE_PATH_RELEASED` bleibt `False`.

### Fixed

- **Geräte galten beim Wechsel des Access Points kurz als „abwesend“.** Die Router werden
  zeitversetzt abgefragt. Der alte AP kannte das Gerät schon nicht mehr, der neue war noch nicht
  wieder gefragt. Ein Gerät, das kein Router mehr meldet, bleibt jetzt noch 120 Sekunden
  anwesend. **Folge:** Wer wirklich geht, wird etwa zwei bis drei Minuten später als abwesend
  gemeldet (bei langsam abgefragten Routern später, weil erst die nächste Abfrage zählt).
- **Fehlgeschlagene Aktionen sahen wie Erfolge aus.** Neustart, WLAN neu laden, Dienste und
  WLAN-Schalter schrieben einen Fehler nur ins Protokoll. Jetzt zeigt Home Assistant ihn an.
  **Folge:** Eine Automation hält an diesem Schritt an, außer mit `continue_on_error: true`.
- **„Alles ausschalten“ konnte Firewall, DHCP oder Netzwerk eines Routers stoppen.**
  Dienst-Schalter und Dienst-Neustart-Buttons sind jetzt Konfigurations-Entitäten. Damit lässt
  Home Assistant sie bei Aktionen auf ganze Bereiche oder Geräte und in der Standardfreigabe für
  Assist aus. **Folge:** Einzeln angesprochen gehen sie wie bisher; Automationen, die sie über
  einen Bereich oder ein Gerät schalten, müssen die Entität nennen. Eine schon gespeicherte
  Freigabe für Assist bleibt bestehen.
- **Dienst „firewall“ stand immer auf „aus“.** Die Firewall lädt nur Regeln und beendet sich.
  Der Schalter gilt jetzt als an, solange procd den Dienst führt, und als „unbekannt“, wenn der
  Router diese Liste nicht liefert.
- **WLAN-Schalter fehlten bis zum Neuladen der Integration,** wenn eine SSID später dazukam oder
  die erste Abfrage des WLANs an der Verbindung scheiterte. Sie erscheinen jetzt von selbst. Ersetzt eine
  SSID eine andere, ist weiter ein Neuladen nötig (Schutz vor doppelten Schaltern).
- **Speicher-Sensoren zeigten „0,0 GB“** bei Routern mit wenigen MB Flash, und 0 statt
  „unbekannt“ bei fehlenden Daten. Die Einheit bleibt GB, jetzt mit mehr Nachkommastellen.
- **RAM-Fehlalarm im Panel und im Ereignisverlauf.** Beide zählten den Seiten-Cache als belegt.
  Sie rechnen jetzt wie der Reparaturhinweis. Der Sensor „Speichernutzung“ bleibt unverändert.
- **Panel, Tab „Geräte“:** Am Computer fehlten die Namen der Access Points, und Modell und IP lagen
  übereinander. Der Auslastungsbalken steht jetzt in einer eigenen Zeile.
- **Panel, Tab „Clients“:** Der Filter „Offline“ zeigte verbundene Geräte mit schwachem Signal,
  „Online“ blendete sie aus. Dafür gibt es jetzt den eigenen Filter „Schwaches Signal“.
- **Panel: Download und Upload der Clients waren vertauscht** (Tab „Traffic“ und Client-Detail). Die
  Zähler stammen vom Access Point: Was er sendet, ist der Download des Geräts.
- **„Lease bis: Abgelaufen“ bei verbundenen Geräten.** `luci-rpc` liefert die Restzeit in Sekunden,
  gelesen wurde sie als Zeitpunkt. Betraf Router, bei denen die Lease-Datei nicht lesbar ist, und auch
  `dhcp_expires` an den WLAN-Schaltern.
- **Configuration Manager: falsches Risiko „Mittel“ und veraltetes „Letztes Backup“.** Ein Lauf ohne
  Änderung legt keine neue Version an und zählte deshalb nicht. Übersicht und Detail nennen jetzt den
  letzten guten Lauf und seit wann der Stand gleich ist. Nach einem Fehler beendet auch ein Lauf ohne
  Änderung den Zustand „Fehlgeschlagen“. Der Sensor „Letztes Backup“ bleibt unverändert.
- **Panel: Problemanzeige oben war ab drei Problemen rot,** auch ohne kritisches. Rot heißt jetzt
  „mindestens ein kritisches Problem“, sonst gelb wie in der Fußzeile.
- **Panel, Texte:** „Alarme“ nennt das Signal als Grund und bildet die Mehrzahl richtig. „Diagnose“
  zeigt Ereignisse mit deutschem Titel, neueste zuerst, auffällige Clients mit Namen und
  WAN-Reconnects nur bei Routern mit WAN; „Ereignisse 24 h“ erklärt, was gezählt wird.
- **Security Center, „Erkennungen“:** Liefert nur ein Teil der Router ein Log, stand dort „noch keine
  Daten empfangen“, obwohl es schon Hinweise gab. Jetzt „Bei einigen Routern fehlt die Quelle“.
- **Self-Healing:** Das Ergebnis der Vorabprüfung hieß „? clear“, jetzt „nichts sperrt“ oder
  „gesperrt“. Nur Anzeige.

## [1.59.14] - 2026-12-27

### Added

- **Audit-Eintrag für die Wartung der ganzen Flotte.** Setzen, Verschieben und Beenden unter
  „Diagnose → Einstellungen“ stehen jetzt im Audit-Log des Enterprise-Core
  (`network_intelligence.maintenance_set` / `.maintenance_ended`): wer, wann, Flotte, Dauer
  bzw. Restzeit. Läuft die Wartung von selbst ab, gibt es keinen eigenen Eintrag; das
  geplante Ende steht im Eintrag vom Setzen. Die „Zeitreise“ zeigt beide mit deutschem Titel.
- **Diagnose-Download:** Der Block `intelligence` zeigt auch die Wartung der Flotte
  (`maintenance_fleet`, `maintenance_fleet_until`), bisher nur die des Routers.

### Changed

- **Self-Healing-Tab: „Was würde blockieren“** zeigt für Einträge außerhalb der Planung (etwa ein
  `service.restart` in „wartet auf Freigabe“) nur noch, was die Ausführung wirklich sperrt
  (`blocked_by`), ohne „Ausführbar: nein“. Die API ist unverändert.
- **Self-Healing-Tab: laufende Nachprüfung.** Statt „keine Nachprüfung“ steht dort „Nachprüfung
  läuft, Urteil frühestens …“ mit Beginn und „Vorher-Messung vorhanden: ja/nein“. Der Zeitpunkt
  zählt ab dem Verlaufseintrag; geht die Sicherheitsuhr (`verify.started_at`) nach, steht ihr Wert
  daneben. Fehlt die Vorher-Messung, nennt der Tab keinen Zeitpunkt.
- Bundle neu gebaut, `_PANEL_VERSION` `20261227-release-1`. Self-Healing nur in der Anzeige geändert:
  Freigabelogik und Richtlinien unverändert, `WRITE_PATH_RELEASED` bleibt `False`.

### Fixed

- **Panel: eine Problemzahl statt zweier.** Oben standen „4 Probleme“, im Tab „Alarme“
  „11 Probleme“. Oben zählten nur die Regel-Alarme (z. B. Signal unter −80 dBm), im Tab
  zusätzlich jedes Gerät mit Warnstatus (Signal unter −70 dBm), auch wenn es schon einen
  Alarm hatte: 4 + 7 = 11. Ebenso stand ein AP oder Gateway, der offline ist, doppelt im Tab.
  - Jetzt gilt überall dieselbe Zählung (Statusleiste, Filter „Warnungen“, Seitenleiste,
    Fußzeile, Tab „Alarme“): ein Problem = eine Zeile im Tab. Der Warnstatus eines Geräts
    zählt nur, wenn kein Alarm es schon nennt. Im Beispiel sind das 7 Probleme.
  - Folge: Clients mit −71 bis −80 dBm zählen jetzt auch oben. Die Statusleiste zeigt
    deshalb eher eine Zahl statt „OK“ und wird wie bisher ab drei Problemen rot.
  - Hinweise („Möglicher Router/Repeater“) zählen nicht als Problem. Sie zählten bisher in
    beiden Zahlen mit, waren im Tab aber nicht zu sehen; jetzt stehen sie dort in einem
    eigenen Abschnitt „Hinweise“.
  - Die Fußzeile nennt kritische Meldungen und Warnungen zusammen („1 kritisch, 2 Warnungen“).

## [1.59.13] - 2026-12-21

### Fixed

- **Kanalplan: widersprüchliche Zahlen in 1.59.12.** Auf der echten Flotte nannte die
  Reparaturmeldung „2 vermeidbare“ Konflikte, listete darunter aber 7 Zeilen (alle 5-GHz-
  Konflikte) und „9 bleiben“; die Sensoren nannten die 4 Paare auf 2,4 GHz
  `unavoidable: true` und alle 7 auf 5 GHz `false`; das Log schrieb „2 conflict(s)“.
  Ursache: „vermeidbar“ ist eine Zahl je Band (Konflikte minus bewiesenes Minimum), keine
  Eigenschaft eines einzelnen Paars. 1.59.12 hat sie trotzdem je Paar vergeben (wahr nur,
  wenn das ganze Band am Minimum ist) und die Meldung alle Paare solcher Bänder unter der
  Zahl 2 aufgelistet. Die bisherigen Tests prüften nur die Summen und die Sensor-Felder je
  für sich, nie Text, Liste, Sensor und Log gemeinsam.
  - Jetzt gilt an allen vier Stellen (Reparaturmeldung, Sensoren, Route `channel_plan`,
    Log) eine Aussage: je Band „n Konflikte, davon mindestens m mit der üblichen Kanalliste
    nicht vermeidbar, also bis zu n−m vermeidbar“. Für die Anlage: 11 Konflikte, bis zu 2
    vermeidbar, mindestens 9 bleiben (2,4 GHz 4/0/4 am Minimum, 5 GHz 7/2/5).
  - Die Meldung beginnt mit „Bis zu 2 von 11 Kanalkonflikt(en) … mindestens 9 bleiben …“,
    listet alle betroffenen Paare der Bänder mit vermeidbaren Konflikten (ausdrücklich nicht
    nur die vermeidbaren), dann den Vorschlag, die Paare, die damit entfallen (4), und die,
    die neu hinzukommen (2). 4 − 2 = 2.
  - Log: „Wi-Fi channel plan: 2 avoidable of 11 conflict(s) across OpenWrt routers (at
    least 9 remain with the usual channel list)“.
  - Kein Paar heißt mehr „unvermeidbar“, außer sein Band ist am Minimum.
- **Kanalplan: zwei Router mit demselben Namen** (OpenWrt heißt ab Werk „OpenWrt“, Review zu
  PR #161). Bisher fanden Meldung und Panel die Funkmodule nur über den Titel. Bei gleichen
  Titeln blieb ein Paar unbestimmt: Die Meldung sagte z. B. „Bis zu 3 von 3“, zeigte zweimal
  „OpenWrt phy0 1→6 / 1→11“, ohne den Router erkennbar zu machen, und „entfallen“/„neu
  hinzu“ ergaben nicht die Zahl (3 ≠ 2 − 0). Ein unbestimmtes Paar, das im Vorschlag weiter
  kollidiert, hätte auch als „neu“ gezählt.
  - Intern zählt jetzt die Kennung des Config-Eintrags, nicht der Titel.
  - In Meldung, Sensoren und Panel bekommt ein mehrfach vergebener Titel das Ende der
    Config-Eintrags-ID angehängt, z. B. „OpenWrt #0A1B“ (zufällige ID, keine MAC, keine
    Adresse). Eindeutige Titel bleiben, wie sie sind. Tipp: Router in HA umbenennen.
- **Kanalplan ohne bewiesenes Minimum** (Suchbudget erreicht, oder 6 GHz ohne Kanalsuche). Die
  Meldung sagte bisher „Bis zu 52 von 52 … mindestens 0 bleiben“, obwohl der gezeigte
  Vorschlag 37 übrig ließ, und das Panel zeigte „52 vermeidbar, 0 unvermeidbar“.
  - Die Meldung (gleiche `issue_id`, eigener Text `channel_plan_conflict_unproven`) sagt jetzt
    „Für 5 GHz (search_budget) ist das Minimum nicht berechnet … der beste gefundene Vorschlag
    lässt 37 davon übrig“; 6 GHz erscheint als „6 GHz (no_search)“, mit dem Hinweis, dass es
    dafür noch keinen Vorschlag gibt.
  - Log: „… minimum not computed for … the best suggestion found leaves …“.
  - Panel: Kacheln „—“ mit „Minimum nicht berechnet“, Band-Zeile mit dem Rest des Vorschlags.
  - Entscheidung: 6 GHz bleibt in der Meldung (ein echter Konflikt, ausblenden würde
    untertreiben), statt einer Mindestzahl steht dort der Grund.

### Changed

- **Sensor „Kanalplan-Befunde“ und Route `channel_plan`: Feldnamen geändert.** Das Feld
  `unavoidable` je Befund (1.59.12) entfällt. Neu je Konflikt-Befund `band_at_minimum`
  (das ganze Band ist am bewiesenen Minimum) und `in_suggestion` (`resolved` = im Vorschlag
  gelöst, `remains` = bleibt im Vorschlag). Neu im Sensor `fleet_bands` (je Band `band`,
  `conflicts`, `minimum`, `avoidable`, `unavoidable`, `exact`). Neu je Band der Route
  `exact`, `resolved` und `added` (Paare ohne Router-IDs). Wer in Automationen oder
  Vorlagen `unavoidable` je Befund gelesen hat, muss auf `band_at_minimum` umstellen. Keine
  neue Entität, keine unique_id geändert, `issue_id` `channel_plan_conflict` unverändert.
- **Neu je Band (Route und `fleet_bands`)**: `minimum_unknown` (`search_budget`, `no_search`
  oder `null`) und `left` (Konflikte, die der gezeigte Vorschlag übrig lässt). `fleet_bands`
  wird nicht im Recorder gespeichert (`_unrecorded_attributes`, wie bei den Client-Listen).
  Doku `docs/REFERENZ.md`: Jedes Paar steht in den Sensoren beider Router (die Summe über alle
  Sensoren zählt doppelt, Beispielflotte 26 statt 11); `fleet_bands` ist in jedem Sensor
  dieselbe Flottenzahl und wird nicht aufsummiert.
- **Reparaturmeldung: neue Platzhalter** `total`, `suggestion`, `resolved`, `added`
  (dazu wie bisher `count`, `unavoidable`, `findings`), gleich in `strings.json`, `en.json`
  und `de.json`.
- **Panel „Kanalplan“:** je Paar „im Vorschlag gelöst“ oder „bleibt im Vorschlag“, je Band
  „Entfällt im Vorschlag“ und „Neu im Vorschlag“. Der Vermerk „ungeprüft, erlaubte Kanäle des
  Geräts unbekannt“ steht einmal je Vorschlag statt unter jeder Funkmodul-Zeile, je Zeile nur
  noch, wenn er sich von Zeile zu Zeile unterscheidet (am Handy viel Höhe gespart).
- **Panel, Reste aus dem Review zu PR #158:**
  - Die Tab-Leiste merkt sich das Ziel eines laufenden Gleitens nur noch, solange die Leiste
    zwischen Start und Ziel steht, und vergisst es bei Mausrad, einer Wischgeste
    (`pointercancel`) und am Ende des Rollens (`scrollend`); Uhr `performance.now()`.
  - Eine Breitenänderung unter 20 px (eine erscheinende Bildlaufleiste) rollt die Leiste
    nicht mehr.
  - Der Status in WiFi Intelligence heißt „Aus“, „Bereit“, „Nicht bereit“, „Unbekannt“ wie
    in Traffic Analytics und Netzwerkdiagnose (bisher kleingeschrieben).
  - Bundle neu gebaut, `_PANEL_VERSION` `20261221-consistent-1`.

### CI

- **ha-compat:** Die neueste HA-Version kommt von PyPI statt von der GitHub-API. Der Lauf
  vom 2026-12-21 scheiterte an `homeassistant==null` (GitHub-API ohne `tag_name`, z. B.
  Ratenlimit), der vom 2026-12-07 daran, dass das GitHub-Release 2026.12.1 noch nicht auf
  PyPI lag. Eine leere Antwort bricht den Schritt jetzt mit klarer Fehlermeldung ab. Keine
  HA-Inkompatibilität.

## [1.59.12] - 2026-12-21

### Fixed

- **Kanalplan: Mesh-Fehlalarm.** Zwei Funkmodule, die per 802.11s-Mesh verbunden sind
  (auf der Anlage ap4 und ap6 auf 2,4-GHz-Kanal 11), müssen sich ihren Kanal teilen. Sie
  galten trotzdem als Konflikt, weil die Mesh-Schnittstelle (eigener Name wie
  `mesh-laden`) keinem Funkmodul zugeordnet wurde. Jetzt zählt ein Paar nicht mehr, wenn
  die Daten des normalen Polls die Verbindung belegen: Eine Seite führt die eigene
  Mesh-MAC der anderen als bestehenden Peer (`mesh_peers`), und auf beiden Seiten ist das
  Funkmodul eindeutig, das das Mesh trägt (`wifi_radios`: Mesh-Abschnitt auf einem Funk mit
  Access Point, genau ein Funk dieses Bands). Kein neuer Router-Aufruf. Fehlen die Daten
  oder sind sie unklar (MAC doppelt, Mesh auf einem Funk ohne AP, zwei Funks im Band),
  bleibt das Paar ein Konflikt wie bisher.

### Changed

- **Reparaturmeldung „WLAN-Kanalkonflikte“ zählt nur noch vermeidbare Konflikte.** Je Band
  wird errechnet, wie viele Konflikte sich bei den heutigen Kanalbreiten mit keinem Kanal
  der üblichen Kanalliste vermeiden lassen (2,4 GHz 1/6/11, 5 GHz 36–64 und 100–140, dazu
  die heutigen Kanäle jedes Funks; die erlaubten Kanäle der Geräte sind nicht angebunden),
  z. B. sieben Funkmodule auf den drei 2,4-GHz-Kanälen. Diese
  unvermeidbaren stehen als Information im Sensor „Kanalplan-Befunde“ (Feld `unavoidable`
  je Befund) und im Panel; die Meldung nennt ihre Zahl, zählt sie aber nicht mit. Ein Band,
  das schon am Minimum ist, erscheint nicht mehr in der Meldung.
  - Ein Paar, das die WLAN-Funkanalyse als harmlos gemessen hat, zählt weder in der Meldung
    noch im Minimum, solange beide Funks ihren heutigen Kanal und ihre Breite behalten.
    Zählung und Minimum nutzen damit dasselbe Maß; ein echter, vermeidbarer Konflikt wird
    nicht mehr als unvermeidbar abgestempelt (Review zu PR #160).
  - Als unvermeidbar gilt nur ein **bewiesenes** Minimum. Die Suche beweist zuerst die
    kleinste Konfliktzahl und sucht danach mit dem Rest des Budgets wenige Änderungen und
    wenig DFS; austauschbare Funks rechnet sie nur einmal. Reicht das Budget nicht, zählen
    alle Konflikte des Bands als vermeidbar. Eine Rechnung dauert so höchstens etwa 12 ms
    (Entwicklungsrechner), die Anlage braucht wenige ms, und das Ergebnis wird je Eingabe
    zwischengespeichert.
- **WLAN-Funkanalyse ruht früher und startet später.** Die Zusatzabfragen eines Routers
  ruhen ab 70 % Last (1-min-Wert je Kern) oder 50 % (5-min-Wert), nicht erst ab 100 %, und
  laufen erst unter 50 % bzw. 35 % wieder (Konstanten `RF_PAUSE_*`/`RF_RESUME_*` in
  `const.py`, Begründung dort). Eine Runde startet 20 s nach dem Poll statt sofort
  (`RF_ROUND_START_DELAY_S`). Mit ausgeschalteter Funkanalyse ändert sich nichts, die
  Aufrufliste des Polls bleibt gleich.
  - Die Runde läuft als Hintergrundaufgabe: Home Assistant wartet beim Start und Stopp
    nicht auf die 20 s und bricht sie beim Stopp ab; das Entladen eines Routers bricht sie
    ebenfalls ab.
  - Die Pause ist sichtbar: Die Übersicht der Funkanalyse zeigt je Router „pausiert wegen
    Router-Last seit …“ (Route-Feld `paused_load_since`, sonst `null`). Liegt die
    5-min-Last dauerhaft zwischen 35 und 50 %, bleibt die Pause nach einer Spitze bestehen;
    eine leere Funkanalyse ist dann kein Fehler.

### Added

- **Flotten-Kanalvorschlag (nur Anzeige).** Panel → Enterprise → WiFi Intelligence →
  „Kanalplan“, auch bei ausgeschalteter Funkanalyse (unter dem Hinweis „ist aus“). Je Band
  ein Vorschlag mit möglichst wenigen Konflikten und möglichst wenigen Änderungen,
  Mesh-Partner bleiben zusammen; dazu die Variante „80 statt 160 MHz“ mit der Zahl der
  verbleibenden Konflikte. Route `GET /api/openwrt_router/enterprise/wifi/channel_plan`
  (gleiche Zugriffsregeln wie die anderen WiFi-Routen, nur lesend).
  - **Ehrlich:** Der Vorschlag ist aus den eigenen Funkmodulen **errechnet, nicht
    gemessen**. Nachbarnetze sind nicht berücksichtigt (es gibt keinen Scan).
  - Die erlaubten Kanäle der Geräte sind in diesem Release nicht angebunden: Jeder
    Vorschlag ist als „ungeprüft, erlaubte Kanäle des Geräts unbekannt“ markiert und nutzt
    eine übliche Kanalliste (2,4 GHz 1/6/11, 5 GHz 36–64 und 100–140) plus die heutigen
    Kanäle des Funks.
  - DFS-Kanäle sind bei jeder Zuordnung als „kein sicherer Kanal“ markiert.
  - Die Integration stellt nie selbst einen Kanal um; es gibt keinen Knopf zum Übernehmen.
  - Anlage (Kanaldaten vom 2026-12-21): vorher 12 Konflikte; jetzt 0 Mesh-Fehlalarme,
    2 vermeidbare und 9 unvermeidbare. 2,4 GHz ist am Minimum (4). 5 GHz: 7 Konflikte,
    Minimum 5 bei den heutigen Breiten, mit 80 statt 160 MHz 2.

### Tests

- Neue Tests für Mesh-Paare und die Grenze „unklar bleibt Konflikt“, für die
  vermeidbar/unvermeidbar-Zählung, den Vorschlag (erlaubte Kanäle, DFS, Mesh, Breite), das
  frühere Ruhen und den späteren Start der Funkanalyse sowie ein Test mit den Kanaldaten der
  echten Flotte (ohne Adressen, MACs und SSIDs). Panel: Logik- und Render-Tests, Bundle neu,
  `_PANEL_VERSION` `20261221-channelplan-1`.

## [1.59.11] - 2026-12-21

### Fixed

- **Panel am Handy: Einträge der unteren Tab-Leiste lagen ohne Hinweis außerhalb des
  Bildschirms.** An der echten Instanz mit 1.59.10 bei 375 px gemessen: Die Leiste ist
  440 px breit, „Enterprise“ lag halb, „Einst.“ ganz außerhalb, und auch der gewählte
  Eintrag blieb dort, wo die Leiste gerade stand. Bei den Enterprise-Reitern lag
  „Self-Healing“ ebenso außerhalb, ohne dass etwas auf weitere Reiter hinwies.
  - **Klarstellung:** Die Leiste rollt unter 440 px Breite seitlich. Jeder Eintrag bleibt
    mindestens 44 px breit (Antippfläche, bewusst seit 1.59.2). Die Angabe „zehn Einträge
    ab 360 px“ aus 1.58.2 gilt seit 1.59.2 nicht mehr.
  - Der gewählte Eintrag wird jetzt in der unteren Leiste und in den Enterprise-Reitern in
    den sichtbaren Bereich geholt, beim Laden sofort, beim Wechsel weich gerollt; mit
    „Bewegung reduzieren“ (`prefers-reduced-motion`) ohne Animation. Gerollt wird nur die
    Leiste selbst, nie die Seite. Ein zweiter Wechsel während des Rollens zählt vom Ziel der
    laufenden Bewegung aus, damit der neue Eintrag nicht halb am Rand landet. Nach Drehen des
    Handys oder einer Größenänderung (auch beim Wechsel zwischen Seitenleiste und unterer
    Leiste) wird der gewählte Eintrag ohne Animation wieder ins Bild geholt; von Hand
    verschobene Leisten bleiben, wo sie sind.
  - Die Enterprise-Reiter zeigen bei jeder Breite, auf der ihre Zeile überläuft (am Handy und
    etwa zwischen 481 und 760 px), wie die untere Leiste einen Schatten auf der Seite, auf
    der weitere Reiter folgen (Farben der Marke, nur CSS).
  - Zeilen, die ganz passen (also auch ein breiter Desktop), sehen aus wie vorher und rollen
    nicht. Bundle neu gebaut, `_PANEL_VERSION` `20261221-mobile-tabbar-1`.
- **Vergleich:** Der leere Vergleich sagte „Snapshots werden automatisch alle 5 Minuten
  gespeichert“. Tatsächlich entsteht ein Snapshot alle 10 Abfragen, bei der üblichen
  60-Sekunden-Abfrage also etwa alle 10 Minuten (bei gedrosselter Abfrage seltener); der
  Text sagt das jetzt.
- **Geprüft:** Tests auf die Layout-Regeln (CSS und Bundle) und auf die Rollrechnung, dazu
  im Vite-Dev-Server mit Mock-Daten bei 360, 375, 700 und 1280 px nachgemessen. **Nicht
  geprüft:** auf einem echten Handy, in der Companion-App, an der echten HA-Instanz.

## [1.59.10] - 2026-12-08

### Fixed

- **Self-Healing: eine abgelehnte Vorabprüfung war am Panel stumm.** In der Abnahme „Lauf 5“
  (2026-12-08) wurde der erste Klick auf „Vorabprüfung starten“ etwa fünf Minuten nach dem
  Neustart von Home Assistant mit 409 `nothing_executable` abgelehnt, eine Minute später ging
  derselbe Klick durch. Am Panel war nichts zu sehen.
  - Ursache im Panel: Die Antwort jedes Schritts landete nur in der unsichtbaren
    Vorlese-Zeile (`.sh-live`). Jetzt zeigt der Tab bei jeder Ablehnung einen Hinweis direkt
    unter der Schaltfläche (oder oben, wenn der Eintrag nicht mehr angezeigt wird): was
    abgelehnt wurde, warum und was zu tun ist. Der Hinweis lässt sich schließen, die
    Schaltflächen bleiben bedienbar. Sprache: Deutsch, bei einem Home Assistant in einer
    anderen Sprache Englisch (nur dieser Hinweis; der übrige Tab bleibt deutsch).
  - Ursache im Backend: Die Netzwerkdiagnose misst das Internet erst eine Runde nach dem Start
    (300 s, `diag_runtime`: `first_delay=interval`). Bis dahin fehlt Playbook A die Stufe
    „Internet“, die Ursache bleibt unbekannt, und es gibt keinen Vorschlag. Die Ablehnung
    nennt das jetzt maschinenlesbar: `netdiag_not_measured` (Diagnose läuft, aber noch ohne
    aktuelle Messung) oder `netdiag_not_running` (Diagnose aus). Der Code steht nur dort,
    wo Playbook A mit gemessenem Internet tatsächlich einen Vorschlag hätte (Gegenprobe
    `heal_playbooks.dns_waits_for_internet`); ein absichtlich abgeschalteter Dienst oder ein
    anderes Playbook behalten den allgemeinen Code. Auch der Plan führt den Code unter den
    Blockern. Die Prüfung selbst ist unverändert: Ohne Messung bleibt es bei der Ablehnung.
  - Bleibt eine Antwort aus (Zeitüberschreitung, Netzfehler), heißt der Hinweis „Ergebnis
    unklar“ statt „nicht ausgeführt“.
  - Ein Klick auf „Freigeben und ausführen“, der nichts sendet, weil sich der Eintrag seit
    dem Öffnen des Dialogs geändert hat, meldet das jetzt ebenfalls (`not_sent_changed`).
    Ob das den stillen Klick vom 2026-12-07 erklärt, ist nicht belegt (TODO.md).
  - Unverändert: Der Riegel `heal_engine.WRITE_PATH_RELEASED` bleibt `False`; ausgeliefert
    beobachtet Self-Healing nur.

## [1.59.9] - 2026-12-08

### Fixed

- **Self-Healing: „Freigeben …“ fehlte bei einem Neustart, der auf Freigabe wartet.** Die Route
  `selfhealing/v1/plans` lieferte nur Pläne für Beobachtungs-Einträge (`observe.evaluate`). Für
  den daraus entstandenen `service.restart`-Eintrag kam `plans: []`, der Tab meldete „Der Plan
  dieses Eintrags ist noch nicht geladen“ und bot die Schaltfläche nie an. Eine Freigabe war nur
  über die API möglich (Abnahme am echten Netz, 2026-12-08).
  - Die Route plant jetzt die feste Liste `PLANNED_ACTION_TYPES` (`observe.evaluate`,
    `service.restart`). Der Plan nennt in `blocked_by` weiter alles, was die Ausführung stoppt
    (Schutzschalter, Sperre, Pause …); dann bleibt die Schaltfläche aus.
  - Unverändert: Freigabe nur für Administratoren mit Sitzung, nur bei offenem Riegel und im
    Modus „Freigabe“; der Riegel `heal_engine.WRITE_PATH_RELEASED` bleibt `False`. Das
    Panel-Bundle ist unverändert.

### Hinweis

- Die leere Nachprüfung während `verifying` (`before {}`, `after {}`, `checks []`) ist kein
  Messfehler: Die Vorher-Messung steht in `verify.before`, das Ergebnis erst nach dem Urteil in
  `verification`. Eine verständlichere Anzeige steht in TODO.md.

## [1.59.8] - 2026-12-07

### Fixed

- **Self-Healing: Ein Info-Vorfall an einem Router oberhalb sperrte jeden Reparaturvorschlag
  (#154).** Ging an einem Uplink-Router ein harmloser Vorfall wie „schwache WLAN-Clients“ (Schwere
  info) auf, brach die Vorabprüfung mit `no_critical_state:incident_on_uplink` ab.
  - Info-Vorfälle bestimmter Client-Arten (feste Positivliste) an Routern oberhalb des Ziels
    sperren nicht mehr. Warnungen und kritische Vorfälle sperren wie bisher. Vorfälle der
    Verwaltungsstrecke (z. B. WAN-, DNS-, Funkkanal-Änderungen) sperren unabhängig von der
    Schwere; eine unbekannte Art oder Schwere sperrt immer.
  - Für Router hinter dem Ziel (Vorab- und Nachprüfung) gilt dieselbe Regel mit einer engeren
    Liste; DHCP-Vorfälle wie „Client ohne IP“ zählen dort weiter.
  - Sichtbar in der Route `selfhealing/v1/facts` als `uplink_incidents_ignored` bzw.
    `degraded_dependants_ignored`; die Prüfung besteht dann mit Grund `uplink_info_ignored`.
- **Self-Healing: Der Grund einer gesperrten Vorabprüfung stand nirgends (#154).** Jetzt stehen
  die sperrenden Prüfungen im abgebrochenen Eintrag (Feld `preflight`), und der Tab zeigt einen
  roten Hinweis „Die Vorabprüfung hat blockiert …“. Ein Eintrag in der Vorabprüfung wird im Tab
  alle 2 s neu geladen (höchstens 2 min, nur bei sichtbarer Seite).

### Changed

- **Self-Healing beobachtet weiter nur.** Der Auslieferungs-Riegel
  `heal_engine.WRITE_PATH_RELEASED` bleibt `False`; jede schreibende Route lehnt mit 403 ab,
  jeder Router bleibt bei „Beobachten“. Die neue Regel wirkt erst bei offenem Riegel.

### Hinweise

- Bundle neu gebaut (#154), `_PANEL_VERSION` `20261207-heal-info-uplink-1`. Keine neuen
  ubus-, SSH- oder SNMP-Aufrufe; unique_ids unverändert, keine neue Entität.
- Details und Liste der Vorfall-Arten: `docs/self-healing.md` 18.13.
- **Nicht geprüft:** an der echten Instanz bis zum Update; echte Hardware, echter Browser.

## [1.59.7] - 2026-12-07

### Fixed

- **Network Intelligence: ap5 und ap6 hängen richtig im Router-Baum (#152).**
  - Die Trunk-Maps werden flottenweit ergänzt: Steht die MAC eines Routers in der Bridge-FDB
    eines anderen, kennt dessen Trunk-Map ihn jetzt auch ohne eigenen ARP-Eintrag. Welche MAC
    zu welchem Router gehört, kommt aus den ARP-Tabellen der ganzen Flotte und den eigenen MACs
    der Router; widersprüchliche Einträge ergänzen nichts.
  - Sieht ein Router den anderen nicht per LLDP, aber der andere sieht ihn per LLDP auf seinem
    Weg nach oben, zählt die eigene FDB als Richtungsbeleg. Damit hängt ein Router wie ap5 (ein
    FRITZ!Repeater mit OpenWrt) beobachtet hinter dem AP, an dem er wirklich steckt, statt eine
    Ebene zu hoch am Gateway.
  - 802.11s-Mesh-Peers sind eine eigene, beobachtete Kantenart. Ein per Mesh angebundener AP
    (ap6) bekommt so einen Platz unter seinem Mesh-Partner. Gelesen wird nur auf Routern mit
    Mesh-Interface, höchstens alle 10 Minuten (`iwinfo assoclist`, `network.device status`;
    Rechte schon in ACL v1). Router ohne Mesh machen keinen neuen Aufruf.
  - Self-Healing: Die Häkchen-Listen werden kürzer. Am Modell des echten Netzes fällt ap5 weg;
    ap6 bleibt, solange sein Mesh-Partner ap4 nur abgeleitet hängt. Die Zeilen des Baums
    (Diagnose, Route `facts`) haben das neue Feld `link` (`mesh` oder leer).

### Changed

- **Self-Healing beobachtet weiter nur.** Der Auslieferungs-Riegel
  `heal_engine.WRITE_PATH_RELEASED` bleibt `False`; jede schreibende Route lehnt mit 403 ab,
  jeder Router bleibt bei „Beobachten“.

### Hinweise

- **Neuer Router-Aufruf, nur auf Routern mit 802.11s-Mesh:** höchstens alle 10 Minuten
  `iwinfo assoclist` und `network.device status` je Mesh-Interface (einmal `iwinfo devices`,
  wenn die UCI-Sektion keinen `ifname` nennt). Die Rechte stehen schon in der ACL, **kein
  ACL-Deploy, kein rpcd-Neustart**. Router ohne Mesh machen keinen neuen Aufruf.
- Kein neues Bundle, `_PANEL_VERSION` bleibt `20261207-heal-placement-1`; unique_ids
  unverändert, keine neue Entität.
- **Nach dem Update:** Der Router-Baum ändert sich (ein AP eine Ebene tiefer, ein Mesh-AP neu
  eingehängt). Zuordnungen von Vorfällen entlang des Baums können sich dadurch verschieben.
- **Nicht geprüft:** an der echten Instanz bis zum Update; echte Hardware, echter Browser.

## [1.59.6] - 2026-12-07

### Fixed

- **Network Intelligence bekam nie die Adressen der Router (#150).** Die Daten eines
  Config-Eintrags liegen in Home Assistant schreibgeschützt vor (`MappingProxyType`), die
  Übernahme prüfte aber auf ein normales `dict`. Dadurch fehlte jede Router-Adresse, und alle
  Funktionen, die Router untereinander zuordnen, liefen ohne sie.
  - Jetzt kommt die Adresse an; der Router-Baum enthält die Access Points, auch die hinter
    einem anderen AP.
  - Damit wirkt auch der Fix aus 1.59.5 (LLDP ab jedem eingehängten Router) erst jetzt an
    einer echten Instanz.
- **Self-Healing: Zahl der Abhängigen ist bei unsicherer Lage ein Mindestwert (#150).** Hat ein
  Router keinen Platz im Baum oder hängt er nur abgeleitet auf dem Weg nach oben, war
  `dependants` des Elternteils und aller Router darüber zu niedrig statt „unsicher“.
  - `dependants` ist jetzt entweder eine gesicherte Zahl oder ein Mindestwert; neue Fakten
    `dependants_sure` und `dependants_unconfirmed` (Route `selfhealing/v1/facts`).
  - Bei einem Mindestwert ist das Risiko mindestens „mittel“; im Freigabe-Dialog muss der Admin
    jeden unsicher eingeordneten Router einzeln beim Namen abhaken (docs/self-healing.md 18.12).

### Added

- **LLM-Konnektor v1, nur lesend (#149).** Ein Sprachmodell kann über den MCP-Server von
  Home Assistant Fragen zum Netz beantworten (Doku `docs/llm-connector.md`).
  - Option `llm_connector_enabled` in den Router-Optionen, gilt für die ganze Flotte,
    **standardmäßig aus**. Braucht Home Assistant 2026.11 oder neuer; auf älteren Versionen
    erscheint der Schalter nicht und nichts wird registriert. Die Mindestversion der
    Integration bleibt unverändert.
  - Sieben Werkzeuge, alle nur lesend: Netzübersicht, Router-Details, Gerät suchen,
    Client-Liste, Funkplan, Vorfälle, Self-Healing-Status. Kein Werkzeug ruft einen Router auf
    oder ändert etwas.
  - Nur für Administratoren, geprüft beim Verbinden und bei jedem Aufruf; höchstens 30 Aufrufe
    pro Minute und Benutzer; Audit je Stunde, Werkzeug und Benutzer.
  - MAC-Adressen gehen nie im Klartext hinaus, sondern als Pseudonym `device_ref`; jede
    Antwort wird vor dem Senden noch einmal auf MAC-Muster geprüft. Antworten höchstens 6 KB.
  - Eigene Adresse `/api/mcp/openwrt_router`; Reparaturhinweis, falls der allgemeine
    MCP-Zugang auch schreibende Werkzeuge anbietet. Diagnose-Block `llm_connector`.

### Changed

- **Self-Healing beobachtet weiter nur; Reparaturen sind in diesem Release nicht
  freigeschaltet.** Der Auslieferungs-Riegel `heal_engine.WRITE_PATH_RELEASED` bleibt `False`
  (`tests/test_heal_c2_release_gate.py::test_the_latch_is_off_by_default`); jede schreibende
  Route lehnt mit 403 `write_path_not_released` ab, jeder Router bleibt bei „Beobachten“. Die
  Häkchen-Liste für unsicher eingeordnete Router ist gebaut, erscheint aber erst bei offenem
  Riegel.

### Hinweise

- **Nach dem Update:** Die Funktionen der Netzwerk-Analyse (Network Intelligence, darauf
  aufbauend Self-Healing) laufen zum ersten Mal mit den Router-Adressen. Es können deshalb
  **neue Meldungen und Vorfälle erscheinen**, die vorher mangels Zuordnung fehlten, zum
  Beispiel zu AP-Wechseln von Clients, Routern als LLDP-Nachbarn, Uplink-Ports oder
  zusammenhängenden Vorfällen entlang des Router-Baums. Auch Meldungen über eine geänderte
  Zuordnung (`binding_changed`) können häufiger werden. Das ist erwartet und kein neuer Fehler
  im Netz.
- Bundle neu gebaut (#150), `_PANEL_VERSION` `20261207-heal-placement-1`. Keine neuen ubus-,
  SSH- oder SNMP-Aufrufe; unique_ids unverändert, keine neue Entität. Neue Übersetzungen nur
  für den Options-Schalter und den Reparaturhinweis des LLM-Konnektors.
- **LLM-Konnektor, Datenschutz:** Jede Antwort geht an den Anbieter des verwendeten
  Sprachmodells. Hostnamen und IPv4-Adressen stehen darin im Klartext; das Pseudonym
  `device_ref` bleibt über alle Aufrufe gleich, ein Anbieter kann ein Gerät also
  wiedererkennen. Den Zugang nicht im selben Client mit schreibenden Werkzeugen kombinieren
  (Details in `docs/llm-connector.md`, „Datenschutz“ und „Restrisiko“).
- **Bekannte Grenzen** (Details in `TODO.md`):
  - Ein Router, der nur abgeleitet am Gateway hängt, obwohl er hinter einem AP sitzt, steht
    eine Ebene zu hoch; ein Router per 802.11s-Mesh hat noch keinen Platz im Baum. Beide
    stehen bis zur Lösung auf der Häkchen-Liste der Router darüber.
  - Portnamen in LLDP und FDB können verschieden sein (`eth0` gegen `eth0.1`).
- **Nicht geprüft:** der LLM-Konnektor mit einem echten MCP-Client an der echten Instanz; der
  neue Router-Baum an der echten Instanz bis zum Update; echte Hardware, echter Browser.

## [1.59.5] - 2026-12-07

### Fixed

- **Self-Healing: Ein abgeschalteter Router-Eintrag sperrte die ganze Flotte.** War irgendein
  Router-Eintrag in Home Assistant abgeschaltet, konnte Self-Healing für keinen Router mehr
  einen dnsmasq-Neustart vorschlagen, weil unklar blieb, ob der abgeschaltete Router den
  Ziel-Router als DNS nutzt.
  - Ein Nachbar ohne Daten (Eintrag abgeschaltet, nicht geladen oder im Fehlerzustand, oder
    geladen und seit 30 min stumm, ohne dass seine letzten Daten das Ziel als DNS nennen)
    sperrt nicht mehr hart. Er hebt das Risiko auf „mittel“
    (`service_neighbours_unconfirmed`); die Automatik bleibt damit gesperrt.
  - Im Freigabe-Dialog muss der Admin jeden dieser Router einzeln beim Namen abhaken. Die
    bestätigte Menge wird an der Freigabe gespeichert; ändert sie sich, bricht der Vorgang ab
    (`neighbours_changed`, direkt vor dem Router-Aufruf `call_not_sent_neighbours_changed`).
  - Weiter hart gesperrt: ein Router, der belegt dahinter hängt, ein geladener Router mit
    kurzer Datenlücke, Übergangszustände und jede nicht lesbare Lage. **Diese Sperren greifen
    jetzt auch direkt vor dem Router-Aufruf** (`call_not_sent_neighbour_blocks`); vorher
    prüfte die letzte Entscheidung vor dem Aufruf sie nicht erneut.
  - Eine zurückgestellte Uhr macht einen stummen Nachbarn nicht „frei“.
- **Network Intelligence: APs hinter einem AP fehlten im Router-Baum oder hingen falsch am
  Gateway.** Die LLDP-Suche lief nur ab den Gateways. Hing ein AP ohne LLDP am Gateway (etwa
  über den Managed Switch), wurden die LLDP-Kanten unter ihm nie benutzt. Self-Healing blieb
  für einen solchen Router bei „zu wenig Belege“ (`router_not_in_topology`).
  - Jetzt sucht der Baum LLDP ab jedem schon eingehängten Router, im Wechsel mit der
    Ableitung, bis sich nichts mehr ändert.
  - Eingehängt wird nur mit Richtungsbeleg; eine beobachtete Kante verschiebt einen Router nur
    tiefer in derselben Kette, nie seitwärts. Eine gemerkte LLDP-Kante hat 30 min Vorrang vor
    einer gröberen Ableitung, eine einzelne LLDP-Lesepanne schiebt also keinen Router nach
    oben.

### Changed

- **Self-Healing beobachtet weiter nur; Reparaturen sind in diesem Release nicht
  freigeschaltet.** Der Auslieferungs-Riegel `heal_engine.WRITE_PATH_RELEASED` bleibt `False`
  (`tests/test_heal_c2_release_gate.py::test_the_latch_is_off_by_default`); jede schreibende
  Route lehnt mit 403 `write_path_not_released` ab, jeder Router bleibt bei „Beobachten“, der
  Tab zeigt keine Bedienelemente. Die Häkchen-Liste je Nachbar-Router ist gebaut, erscheint
  aber erst bei offenem Riegel.
- **Neu, nur lesend:**
  - Diagnose-Block `intelligence.topology`: je Router Platz im Baum (Rolle, Elternteil, Kante,
    Tiefe, Zahl dahinter) und die Zahl der Router ohne Platz, ohne IDs, Namen oder Adressen.
  - Admin-Route `GET /api/openwrt_router/enterprise/selfhealing/v1/facts` (optional
    `?router_id=`): je Router der Platz im Baum und die abgeleiteten Self-Healing-Fakten, jeweils
    Wert oder „unbekannt“ mit Grund. Kein Router-Aufruf, keine Adressen.

### Hinweise

- Bundle neu gebaut (#146), `_PANEL_VERSION` `20261206-heal-neighbours-3`. Keine neuen
  ubus-, SSH- oder SNMP-Aufrufe; unique_ids unverändert, keine neue Entität.
- Ein Downgrade auf 1.59.4 oder älter hält gespeicherte Freigaben mit bestätigten Nachbarn
  für beschädigt (sichere Seite; betrifft nur Installationen mit offenem Riegel).
- **Bekannte Grenzen** (Details in `TODO.md`, `docs/network-intelligence.md` „Limits“,
  `docs/self-healing.md` 18.10 und 18.11):
  - Ein Router ohne Platz im Baum zählt bei keinem Elternteil; dessen Zahl der Abhängigen ist
    dann zu niedrig statt „unbekannt“.
  - Ein Router ohne LLDP hinter einem AP hängt per Ableitung weiter am Gateway.
  - Portnamen in LLDP und FDB können verschieden sein (`eth0` gegen `eth0.1`).
  - Für abgeschaltete Einträge und nach einem HA-Neustart gibt es keine gespeicherte letzte
    Topologie; das Häkchen fragt dann nach der DNS-Nutzung.
- **Nicht geprüft:** an der echten Instanz bis zum Update (Router-Baum, Diagnose-Block,
  Facts-Route, Häkchen-Liste nur mit offenem Riegel sichtbar), an echter Hardware, im echten
  Browser.

## [1.59.4] - 2026-12-06

### Fixed

- **Topologie, Vorher/Nachher: falsche „weg“-Einträge.** Beim Vergleich eines gespeicherten
  Snapshots mit „Jetzt“ erschien jeder gespeicherte Client mit rosa Minus als entfernt.
  - **Ursache:** Gespeicherte Snapshots enthielten die WLAN-Clients des Gateways, die
    Live-Seite die Access Points.
  - **Jetzt** vergleichen beide Seiten dieselbe Menge, die WLAN-Clients des Gateways. Neue
    Snapshots speichern sie unter `clients`; ältere Snapshots (Schlüssel `routers`) werden
    unverändert gelesen. Der WAN-Zustand kommt aus `wanConnected` statt aus der
    Erreichbarkeit.
- **Client-Stabilität: Ereignis-Sensoren galten als instabil.** Ein Batteriesensor, der je
  Ereignis nur Sekunden wach ist, bekam Abbruchraten in den Tausenden, auch wenn er von Hand
  als schlafend markiert war.
  - Ein Gerät gilt jetzt automatisch als schlafend, wenn alles zutrifft: mindestens 6 h
    beobachtet, höchstens 10 % der Zeit online, mindestens 3 kurze Sitzungen (Median höchstens
    10 min), kein Abbruch mit Fehler, im Router-Log mindestens so oft `inactivity`/`leave` wie
    `unknown`, gutes Signal (mindestens 10 Messwerte, Mittel mindestens −75 dBm). Ein Gerät am
    Rand der Reichweite wird damit nicht entschuldigt.
  - Bei schlafenden Geräten zählt `inactivity` nicht; übrige Abbrüche, Wiederverbindungen und
    AP-Wechsel zählen je beobachtete Stunde. Abbrüche mit Fehler und fehlgeschlagene
    Anmeldungen zählen weiter je Online-Stunde.
  - Die API liefert `score.sleep` und `sleepy_auto`; das Panel zeigt „· schläft“ in der
    Tabelle und einen Hinweis in der Detailansicht.
- **Client-Stabilität: Lücken in der Zeitleiste hießen „gap“.** Sie wurden schon vorher
  schraffiert gezeichnet und nicht als Abbruch gezählt; Tooltip, Legende und Kennzahlen sagen
  jetzt „nicht beobachtet“.

### Changed

- **Self-Healing: Belege aus dem laufenden Betrieb (C2-I). Self-Healing beobachtet weiter nur;
  Reparaturen sind in diesem Release nicht freigeschaltet.**
  - **Der Auslieferungs-Riegel `heal_engine.WRITE_PATH_RELEASED` bleibt `False`**
    (`tests/test_heal_c2_release_gate.py::test_the_latch_is_off_by_default`). Jede schreibende
    Route lehnt mit 403 `write_path_not_released` ab, jeder Router bleibt bei „Beobachten“,
    der Tab zeigt keine Bedienelemente.
  - Bisher entstand ein Vorschlag für Playbook A (dnsmasq neu starten) nur in Tests mit von Hand
    gesetzten Belegen. Jetzt füllt die Engine die Belege aus den vorhandenen Poll-Daten
    (Router-Befund der Netzwerkdiagnose, procd-Meldung „dnsmasq eingeschaltet, läuft aber
    nicht“, abhängige Router und Clients aus der schon gelesenen DHCP-Konfiguration).
  - **Ein dnsmasq-Neustart darf jetzt auch an einem Access Point ohne eigenen DHCP-Pool Ziel
    sein** (Entscheidung des Nutzers); 1.59.3 verlangte einen aktiven Pool. Ein solcher
    Vorschlag wartet auf Freigabe und ist wegen des Riegels nicht ausführbar. Am Gateway mit
    Pool bleibt er gesperrt, ebenso bei abgeschaltetem dnsmasq, bewusstem Stopp, einem
    Nachbar-Router, der die AP-Adresse als DNS nutzt oder verteilt, und bei jeder
    unvollständig gelesenen Konfiguration („unbekannt“ sperrt).
  - Bei der Freigabe ist das Häkchen „Die gespeicherte Konfiguration ist die laufende“
    Pflicht (`config_not_acknowledged`); eine belegt nicht angewendete Konfiguration sperrt.
  - Kein neuer ubus- oder SSH-Aufruf; gelesen wird dieselbe `uci get dhcp`-Antwort, die der
    Poll schon holt. Doku: `docs/self-healing.md` Abschnitte 8.4, 18.8 und 18.9.

### Hinweise

- Bundle seit #144 neu gebaut, `_PANEL_VERSION` `20261206-compare-sleep`. unique_ids
  unverändert, keine neue Entität.
- **Bekannte Grenzen:**
  - Ein Client, der die AP-Adresse fest als DNS eingetragen hat, ist für die Herleitung
    unsichtbar; ein Hinweis im Freigabe-Dialog fehlt noch.
  - Die procd-Ursache kann bis zu 6 h, die DHCP-Konfiguration bis etwa 1 h alt sein.
    Weiterleitungen nur in `confdir` oder `/etc/dnsmasq.conf` werden nicht gesehen.
  - Schlaf-Erkennung ohne Hysterese; ein Client, der vom Gateway zu einem AP roamt, steht im
    Vorher/Nachher als „weg“.
- **Nicht geprüft:** an der echten Instanz bis zum Update (Vorher/Nachher, schlafende Geräte,
  Self-Healing-Vorschlag am AP), an echten Routern (procd-Ausfall, odhcpd-Verhalten). Das neue
  Bundle wurde nur mit Tests geprüft, nicht im echten Panel.

## [1.59.3] - 2026-12-06

### Fixed

- **Topologie: Der Managed Switch hängt wieder am Gateway.** An der echten Instanz (1.59.2)
  war der Switch-Knoten online, hatte aber keine einzige Kante; der Switch-Kopf nannte nur
  „Gateway-Port unbekannt“.
  - **Ursache:** Die Kante Gateway → Switch entstand nur, wenn der Switch selbst in den
    Tabellen des Gateways steht (Bridge-FDB oder ARP). Ein Switch, der nie mit dem Gateway
    spricht, steht dort nicht. Den Uplink-Port auf Switch-Seite kannte die eigene MAC-Tabelle
    des Switches schon, es fehlte nur der Schritt, der beide Tabellen verbindet. Der Fehler ist
    alt (1.57.0 bis 1.59.2), keine Regression.
  - **Jetzt** wird der Gateway-Port aus beiden MAC-Tabellen abgeleitet: Stehen mindestens zwei
    Geräte, die der Switch hinter seinen anderen Ports lernt, am Gateway alle an einem Port,
    verbindet eine gestrichelte Linie „abgeleitet“ diesen Gateway-Port mit dem Uplink-Port des
    Switches (Methode `switch_fdb_devices`, nur die Anzahl der Geräte, keine MACs).
  - Rangfolge: gemessen (der Switch selbst in FDB/ARP des Gateways) vor der eingetragenen
    Port-Belegung vor der Ableitung. Widerspricht die Ableitung der Eintragung, bleibt die
    Eintragung stehen und die Kante wird als Widerspruch markiert.
  - Keine Kante, wenn ein Router oder ein anderer Switch davor steht; bei einer Kaskade behält
    der obere Switch die Kante, bei Gleichstand bekommt keiner eine. Geräte hinter dem Switch
    werden nicht umgehängt.
  - Ohne Beleg nennt die Switch-Karte den Grund (Gateway-Port unbekannt, mehrdeutig, nicht
    direkt) und den Weg über die Port-Belegung in den Switch-Optionen.
  - Kein neuer ubus-, SSH- oder SNMP-Aufruf; die Daten kommen aus der vorhandenen FDB des
    Gateways und der Switch-FDB-Runde.

### Changed

- **Self-Healing: Der Reparaturweg ist fertig gebaut, bleibt in diesem Release aber gesperrt.
  Self-Healing beobachtet nur und ändert nichts an einem Router.**
  - **Der Auslieferungs-Riegel `heal_engine.WRITE_PATH_RELEASED` bleibt `False`**
    (Code-Konstante, keine Option; `tests/test_heal_c2_release_gate.py::test_the_latch_is_off_by_default`
    hält den Standard fest). Jede schreibende Route, auch die neuen Admin-Schritte, lehnt mit
    403 `write_path_not_released` ab; jeder Router bleibt bei „Beobachten“.
  - **Tab Self-Healing (C2-G, C2-H):** Bei geschlossenem Riegel zeigt der Tab keine
    Bedienelemente, nur den Hinweis „Reparaturen sind in dieser Version noch nicht
    freigeschaltet; Self-Healing beobachtet nur.“ Er zeigt Router mit Namen (nur für Admins),
    den Modus je Router, die Sperrgründe der Vorabprüfung, Schutzschalter, Holds und
    Flottenpause, Verlauf und Nachprüfung. Unbekannt ist nie grün, Status nie nur über Farbe.
    Jeder Code hat einen deutschen Text; das alte Versionsversprechen ist entfernt.
  - Für einen späteren, freigegebenen Betrieb gebaut (heute durch den Riegel gesperrt):
    Freigabe und Ablehnung mit Bestätigungsdialog und Pflicht-Häkchen, Admin-Schritte
    (Schutzschalter bestätigen, Router- und Flotten-Hold lösen, hängenden Vorgang beenden),
    Vorabprüfung höchstens alle 30 s je Router (429 `preflight_rate_limited`).
  - Lesende Antworten melden jetzt `write_path_released` und `write_path` ehrlich (nur wahr,
    wenn der Schreibweg auch freigegeben ist), `plans` nennt `write_path_not_released` als
    Sperrgrund, neues Lesefeld `blocked_by` je wartendem Datensatz. Die Diagnose meldet den
    Riegel ebenso.
  - Aus der ersten Hardware-Abnahme: Ein dnsmasq-Neustart wird nur noch auf Routern mit
    aktivem DHCP-Pool vorgeschlagen (aus vorhandenen Poll-Daten, kein neuer Router-Aufruf);
    die geschätzte Unterbrechung sinkt von 5 s auf 2 s.
  - Doku: `docs/self-healing.md` Abschnitt 18 beschreibt den Schreibweg C2 im Überblick und
    die Schritte der noch ausstehenden Abnahme über das Panel.
- **Enterprise-Routen:** Ein JSON-Body mit doppeltem Schlüssel wird jetzt mit 400
  `duplicate_key` abgelehnt statt still den letzten Wert zu nehmen (gemeinsamer
  `read_body` für Config Manager, Diagnose, Self-Healing, Zeitreise, WiFi RF, Security
  Center, Traffic).

### Hinweise

- Bundle neu gebaut, `_PANEL_VERSION` `20261206-c2h-tab3`. Keine neuen ubus-, SSH- oder
  SNMP-Aufrufe im Poll; unique_ids unverändert, keine neue Entität.
- Entwicklung: gemeinsame Testumgebung für alle Worktrees (`scripts/test.sh`,
  `scripts/test-env.sh`); ohne Wirkung auf die Integration.
- **Bekannte Grenzen:**
  - Eine `inferred`-Linie hat nur die Darstellung „gestrichelt mit ?“, keine eigene Linienart
    für „abgeleitet“.
  - Ist nur der Switch-Port zum Gateway eingetragen und kein Gateway-Port, bleibt der
    Gateway-Port der Kante leer.
  - Bei Gleichstand zweier abgeleiteter Switches sagt der Hinweis auch dem oberen „hinter
    einem anderen Switch“.
  - Ein Gerät, das gerade vom Switch ins WLAN des Gateways wechselt, kann die Ableitung bis zu
    etwa 300 s auf „unklar“ setzen.
  - Ein gespeichertes APPROVAL lässt sich bei geschlossenem Riegel nicht zurücksetzen (nur
    Entwicklerinstallationen betroffen).
  - `VERIFY_CLEAR_HOLD_S` (300 s) deckt beim SSH-Fallback (Poll alle 300 s) nur einen Poll ab.
- **Nicht geprüft:** an der echten Instanz bis zum Update (Switch-Kante, Self-Healing-Tab),
  die Abnahme des Schreibwegs über das Panel und am Gateway, echte Router. Geprüft mit Tests
  und im Browser am Mock bei 1280, 976, 430 und 375 px.

## [1.59.2] - 2026-12-06

### Fixed

- **Topologie: falsche Uplinks, ein Kreis und ein erfundener WAN-Port.** An der echten
  Instanz (1.59.1) zeigte das Panel:
  - einen per Kabel am Gateway-Port LAN2 angeschlossenen AP (aP4) als „WiFi Mesh“ bzw.
    „WLAN Repeater“;
  - in der Verkabelung aP6 → aP4 und aP4 → aP6, also einen Kreis zwischen den beiden
    Mesh-Partnern;
  - einen FRITZ!Repeater 3000 (aP5, hat keinen WAN-Port) als „Gateway LAN1 → aP5 WAN“, obwohl
    LLDP ihn an LAN2 von aProuter2 meldet.

  **Ursachen:** lldpd auf aProuter2 sendet als Port-ID seine MAC und „lan2“ nur in der
  Port-Beschreibung; ohne belegte Richtung wurde das LLDP-Paar nach Router-ID sortiert, aP5
  galt nicht als angebunden, und die ARP-Kante des Gateways setzte fest „wan“ als AP-Port.
  Über das 802.11s-Mesh führt jeder Router den anderen als WLAN-Client, daraus entstanden
  Uplinks in beide Richtungen. Das Panel nahm bei mehreren Uplinks die zuletzt gelesene Kante.

  **Jetzt hat jeder Router genau einen Uplink**, in dieser Rangfolge: LLDP, Kabel per
  DHCP/ARP, vom Eltern-Router als WLAN-Client gesehen, aus der eigenen Mesh-/STA-Schnittstelle
  abgeleitet, Subnetz-Vermutung. Nur eine belegte Richtung (WAN-/Uplink-Port, Erreichbarkeit
  vom Gateway, Hop-Tiefe, Switch-FDB) macht einen Uplink; eine LLDP-Verbindung ohne Beleg
  steht in der Verkabelung als „↔ Richtung unbekannt“ und verdrängt keinen belegten Uplink.
  Eine Kante, die einen Kreis schließen würde, entfällt; eine Kante nennt nie einen Port, den
  das Gerät nicht hat; eine LLDP-Port-ID in MAC-Form wird durch die Port-Beschreibung ersetzt.
  Backend und Panel nutzen dieselbe Rangfolge.
- **Topologie: Leere Buchsen leuchteten grün („Link: Up“).** netifd hält eine leere DSA-Buchse
  „up“; die Anzeige folgt jetzt dem Carrier der Buchse aus derselben `network.device`-Abfrage
  (kein neuer Router-Aufruf). Leere Buchsen bleiben dunkel.
- **Topologie: AP-Karten zeigten bei der Uptime immer „—“.** Die Uptime der APs kommt jetzt
  auf der Karte an.
- **Geräte-Tab: „-60 dBm“ bei Kabel-APs.** Der Platzhalter für das Signal entfällt.

### Changed

- **Topologie, kleinere Korrekturen:**
  - Der Filter „Warnungen“ zeigt APs mit offenen Hinweisen.
  - Deutsche Texte auf der Router-Karte („Verbindung“, „Tempo“, „Topologie“), Signalqualität
    „sehr gut/gut/mäßig/schlecht“.
  - Der Topologie-Knopf zoomt nur so weit, wie die Karte in die Ansicht passt (am Handy lief
    sie über den Bildschirm hinaus).
  - Die Router-Karte ist per Tastatur fokussierbar und öffnet mit Enter die Details;
    `aria-pressed` an den Overlay- und Filter-Schaltern; Status im AP-Detail mit Text;
    Touch-Ziele der Tab-Leiste mindestens 44 px.
  - Zeitachse des CPU-Verlaufs nicht mehr abgeschnitten, Uhrzeit in der Zeitreise ohne
    Leerzeichen („08:27:30“).
  - Switch-Kopf nennt den erkannten Uplink-Port statt „Anschluss unbekannt“; „Richtung
    Gateway“ steht nicht mehr doppelt.
  - Traffic-Block ohne `lo` und WLAN-Schnittstellen.
  - Die Suche hebt Treffer in der Topologie hervor.
- **Self-Healing: Ausführungsweg vorbereitet, in diesem Release gesperrt. Self-Healing ändert
  weiter nichts an einem Router.**
  - Im Code vollständig gebaut ist der Weg für einen von einem Administrator freigegebenen
    Neustart von dnsmasq (nur dieser Dienst, nur ein Aufruf je Freigabe, nie SSH, nie eine
    Wiederholung): Ausführung über das neue Modul `heal_executor.py` (C2-D1), Nachprüfung
    nach dem Aufruf, bei der „unbekannt“ nie als Erfolg zählt (C2-D2), und schreibende
    Admin-Routen für Modus, Vorabprüfung, Freigabe, Ablehnen, Abbrechen, Eskalieren und
    Hold-Freigabe, nur für Administratoren in der Browser-Sitzung, nicht mit Long-Lived-Token
    (C2-E).
  - **Der Auslieferungs-Riegel `heal_engine.WRITE_PATH_RELEASED` ist in 1.59.2 aus**
    (Code-Konstante, keine Option; der Test
    `tests/test_heal_c2_release_gate.py::test_the_latch_is_off_by_default` hält den Standard
    fest). Damit lehnt jede schreibende Route jeden Aufruf mit 403 `write_path_not_released`
    ab, kein Router kann auf „Freigabe“ gestellt werden, und die Prüfung direkt vor einem
    Router-Aufruf sperrt ebenfalls. Lesende Routen, Beobachten, Entitäten und Speicher sind
    unverändert; jeder Router bleibt bei „Beobachten“.
  - Geöffnet wird der Riegel erst nach einer Abnahme an echter Hardware und nur mit
    ausdrücklicher Freigabe des Nutzers.
  - Deutsche Texte für die neuen Gründe im Self-Healing-Tab.

### Hinweise

- Bundle neu gebaut, `_PANEL_VERSION` `20261206-uplinks2`. Keine neuen ubus- oder
  SSH-Aufrufe im Poll; unique_ids unverändert.
- **Bekannte Grenzen:**
  - Lesende Self-Healing-Antworten melden weiter `write_path: true`, und `plans` nennt den
    Riegel nicht als Sperrgrund; der Tab zeigt dazu teils veraltete Texte (C2-G).
  - Zwei Mesh-Router, die nur übers Mesh angebunden sind und sich gegenseitig sehen: einer
    bekommt keinen Eltern-Router (kein Kreis, aber auch keine Vermutung).
  - swconfig-Geräte zeigen weiter nur `eth0` als Buchse.
- **Offen aus der UI-Prüfung** (siehe `TODO.md`): Der Restore-Dialog des Configuration
  Managers löst beim Öffnen einen Serverlauf aus; der Zeitplan „Täglich ab 03:30“ ist gegen
  die tatsächlichen Läufe zu prüfen; das Security Center zeigt rohe Indizien und die
  Router-Kennung statt des Namens; das Panel fragt den Snapshot beim Laden mehrfach ab
  (an der Instanz nicht nachgestellt); veraltete Self-Healing-Texte im Tab.
- **Nicht geprüft:** an der echten Instanz bis zum Update (Uplinks, leere Buchsen,
  AP-Uptime, Geräte-Tab), am echten Handy, an echten Routern. Der Self-Healing-Ausführungsweg
  ist nur mit Tests geprüft, mit geöffnetem Riegel ausschließlich in Testumgebungen. Geprüft
  mit Tests und im Vite-Dev-Server mit Mock-Daten bei 375, 430, 976 und 1280 px.

## [1.59.1] - 2026-12-06

### Fixed

- **Topologie: Die Router-Karte zeigte Schnittstellen, die keine Buchsen sind.** In 1.59.0
  zeigte die Gateway-Karte an der echten Instanz (Cudy WR3000, real vier Buchsen) zwölf Ports
  und zeichnete dafür Buchsen in einer zweiten Reihe: neben WAN und LAN1–LAN3 auch die
  WLAN-Schnittstellen (`phy0-ap0`, `phy1-ap0` …), den WireGuard-Tunnel `wg0` und die interne
  `eth0`.
  - **Ursache:** `get_port_stats` ließ jeden Eintrag von `network.device status` mit
    `devtype` „ethernet“, „dsa“ oder ganz ohne `devtype` durch. netifd liefert für
    WLAN-Schnittstellen und `wg0` kein `devtype`, und `eth0` ist `ethernet`, aber der
    CPU-Anschluss (DSA-Conduit) von wan/lan1–3. Die Karte zeichnete jeden Eintrag als Port;
    die Mock-Daten der Entwicklung hatten nur wan/lan1–3, deshalb fiel es dort nicht auf.
  - **Fix:** Jeder Port trägt jetzt das Kennzeichen `jack` aus derselben Antwort (kein neuer
    ubus- oder SSH-Aufruf): DSA-Ports sind Buchsen; `ethernet` ist eine Buchse, außer es ist
    der Conduit eines DSA-Ports oder ein virtuelles Gerät (tap, veth, ifb, dummy …); WLAN,
    Tunnel, Bridge, VLAN und Loopback nie. Liefert ein älteres netifd gar kein `devtype`,
    entscheidet im Panel eine Namensregel (ebenso für ältere Snapshots). Ein Cudy WR3000
    zeigt wieder WAN, LAN1, LAN2, LAN3, ein Repeater mit einer Buchse genau eine.
  - `port_stats`, die Port-Sensoren und ihre unique_ids bleiben unverändert.
- **Topologie: Die Aktivitäts-LED blieb an der echten Instanz immer aus.** Der Adapter des
  Panels übernahm die Byte-Zähler der Ports nicht. Jetzt blinkt die LED, wenn sich die Zähler
  zwischen zwei Abfragen ändern; bei eingefrorenen oder fehlenden Zählern wird sie nach
  2,5 Abfrage-Abständen ruhig (150–660 s).
- **Topologie: VLAN-Zeile der Port-Kachel war abgeschnitten.** Bei mehr als zwei VLANs steht
  jetzt „10 · 20 +2“; der Tooltip nennt alle.

### Changed

- **Self-Healing bleibt beim Beobachten: Es wird nichts an einem Router geändert.**
- **Self-Healing: eigener Audit-Modulname für Knopf- und Schalterdrücke (K1-7).** Drücke der
  vorhandenen Router-Knöpfe und -Schalter stehen im Audit als `self_healing_manual.action`
  unter dem Modul `self_healing_manual` (vorher `self_healing.manual.action` unter
  `self_healing`) und haben eine eigene Quote. Dafür wachsen die Audit-Ringe: allgemein 1100 →
  1200 Einträge, Modul-Einträge im Sicherheitsring 500 → 800 (Core-Einträge weiter 500). Ältere
  Einträge bleiben lesbar, zählen weiter für `self_healing` und erscheinen in der Zeitreise
  mit deutschem Titel.
- **Self-Healing: Security-Veto erst ab Schwere `warning` (K1-6).** Ein offener Fund des
  Security Centers sperrt eine Reparatur erst ab „Warnung“; reine Hinweise (`info`) sperren
  nicht mehr, eine fehlende oder unbekannte Schwere weiter. Engine und Vorabprüfung nutzen
  dieselbe Regel. Wirkt erst, wenn Self-Healing etwas ausführen darf.

### Hinweise

- Bundle neu gebaut, `_PANEL_VERSION` `20261206-routerports2`.
- **Downgrade:** Ein älterer Stand kürzt die Audit-Ringe beim Laden wieder auf 1100/500 (die
  ältesten Einträge fallen weg) und zeigt neue Drücke in der Zeitreise mit Ersatztitel.
- **Bekannte Grenze:** Geräte mit swconfig-Switch (ohne DSA) zeigen weiter nur `eth0` als
  Buchse, weil ihre Switch-Ports keine eigenen Netzwerkgeräte haben.
- **Nicht geprüft:** an der echten Instanz und am Handy bis zum Update (Buchsen je Router,
  LED bei Verkehr, Andocken der Kabel), an echten Routern. Geprüft mit Tests (darunter ein
  Abbild der `network.device`-Antwort des echten Gateways) und im Vite-Dev-Server mit
  Mock-Daten bei 375 und 1280 px.

## [1.59.0] - 2026-12-06

### Added

- **Topologie: eine Router-Karte für alle Router.** Gateway und jeder Access Point nutzen
  dieselbe Karte: Kopf mit Status, LAN | WAN | Uptime, CPU und RAM mit Verlauf, VLAN-Pillen,
  eine Kachel je Port (Link, Speed, VLAN; antippen öffnet die Port-Details) und eine
  gezeichnete Rückseite mit RJ45-Buchsen (Link-LED, Aktivitäts-LED), POWER und RESET.
  - Die Aktivitäts-LED blinkt nur, wenn zwischen zwei Abfragen Bytes geflossen sind.
  - Ein fehlender Wert erscheint als „—“. **Bei Access Points stehen WAN und Uptime immer
    als „—“**, weil der Snapshot diese Werte für APs nicht liefert; der RAM-Verlauf fehlt,
    wenn das Backend keinen liefert. Ports ohne Daten fehlen, Ports ohne Link bleiben dunkel.
  - Höchstens 5 Port-Kacheln je Zeile, am Handy (≤ 480 px) 2; die Karte wird mit der
    Portzahl breiter.
  - **Weggefallen** sind auf der Karte: SSID-Badge, Signalbalken, Uplink- und Health-Badge,
    die alte Port-Leiste und die Cudy-Front. Details bleiben über Port-Kachel, Kontextmenü,
    Detailansicht und Diagnose erreichbar.
  - Die Karte des Managed Switch bleibt unverändert.
- **Kabel von Buchse zu Buchse.** Verbindungen laufen als Kurven mit Leuchtspur von der
  Buchse des Ports, auch vom Switch-Port aus; ohne bekannten Port enden sie wie bisher an der
  Karte. Antippen hebt ein Kabel samt seinen Buchsen hervor, Esc oder ein Tipp ins Leere hebt
  das wieder auf.
- **Router verschieben.** Router lassen sich am Kopf ziehen (Maus, Finger, Pfeiltasten), die
  Kabel folgen. **Die Anordnung wird nur im jeweiligen Browser gespeichert** (nicht in Home
  Assistant, nicht für andere Geräte). „Anordnung zurücksetzen“ erscheint, sobald eine Karte
  verschoben wurde.
- **Bewegung abschaltbar.** Ein Schalter in der Statusleiste stoppt alle Animationen;
  `prefers-reduced-motion` wird beachtet.
- **Self-Healing: echte Sperrgründe.** Die Engine liest ihre Fakten jetzt aus dem Speicher
  (Vorabprüfungen, Configuration Manager, Playbooks). Die Route `plans` hat den neuen Block
  `preflight` mit Urteil (`clear`/`blocked`/`unknown`), sperrenden Prüfungen, Prüfliste und
  Fingerabdruck der Aktion, die laufen würde. Ohne Faktenquelle lautet das Urteil `unknown`;
  scheitert das Sammeln, gelten die Fakten als unbekannt und sperren – nie stillschweigend
  `clear`. Der Self-Healing-Tab zeigt den Block
  noch nicht an. Die Gründe `no_facts_source`, `source_error` und `facts_failed` haben im
  Tab bereits deutsche Texte.

### Changed

- **Self-Healing bleibt beim Beobachten: Es wird nichts an einem Router geändert.** Kein
  Router-Aufruf durch Self-Healing, keine Reparatur, keine Freigabe, keine neue Entität und
  keine neue unique_id.
- **Self-Healing: neues Speicherformat 1.3** (`openwrt_router.self_healing`, Minor 2 → 3).
  Die Migration läuft beim ersten Start automatisch, alte Datensätze laden ohne Verlust. Neu
  ist der Abschnitt `extensions` (Prüfdaten je Aktion, Zähler verdrängter Einträge, der jetzt
  einen Neustart übersteht). Vorbereitet, aber noch ohne Aufrufer: Endzustand und Eskalation
  gemeinsam in einem Schreibvorgang mit Rücklesen.
  - **Downgrade:** Eine Rückkehr auf 1.58.x lädt alle Datensätze weiter (geprüft gegen den
    Code von 1.58.1); der Abschnitt `extensions` wird dabei ignoriert und beim nächsten
    Schreiben verworfen. Nach einem erneuten Update steht der Zähler verdrängter Einträge
    wieder bei 0. Da Self-Healing noch nichts ausführt, enthält dieser Abschnitt heute keine
    Prüfdaten.
- Intern (Self-Healing C2-A): typisierter Router-Aufruf `restart_service_typed` (nur
  `dnsmasq`/`odhcpd`, genau ein Aufruf, Ergebnis ok/rejected/inconclusive) und lesende
  Rechteprüfung `async_session_access` in `api.py`. **Noch ohne Aufrufer**; keine Änderung an
  Poll, Entitäten oder rpcd-ACL (kein ACL-Deploy nötig).

### Fixed

- **Topologie: Kabel ließen sich mit der Maus nicht erreichen.** Die Kartenebene lag über
  ihnen, deshalb erschien der Hover-Tooltip der Kabel nie.

### Hinweise

- Bundle neu gebaut, `_PANEL_VERSION` `20261206-shtexts1`. Keine neuen ubus- oder
  SSH-Aufrufe im Poll.
- Entwicklung: Die GitHub-CI hat den neuen Job `frontend` (`npm ci`, `tsc`, `npm test`); er
  ist noch kein Gate für das Release. Der Abgleich-Test der Self-Healing-Texte liest jetzt
  auch die `PREFLIGHT_*`-Codes des Backends.
- **Nicht geprüft:** an der echten HA-Instanz (Speicher-Migration, Registry), mit Touch auf
  einem echten Handy und in der Companion-App, an echten Routern. Geprüft mit Tests und im
  Vite-Dev-Server mit Seed-Daten bei 375, 430, 976 und 1280 px.

## [1.58.2] - 2026-12-06

### Fixed

- **WLAN-Schalter: Mesh- und Uplink-Schnittstellen sahen aus wie normale WLANs.** Eine
  802.11s-Sektion ohne SSID (z. B. `mesh_laden`, UCI `mode mesh`) bekam einen Schalter mit
  dem Namen „ (2.4 GHz)“; der Modus wurde nie ausgewertet. Mesh-, Uplink- (STA), Ad-hoc- und
  Monitor-Schnittstellen heißen jetzt „Mesh <Mesh-ID> (Band)“ bzw. „Uplink <SSID> (Band)“,
  stehen unter **Konfiguration** (Entitätskategorie `config`), zeigen das Attribut `mode`
  (bei Mesh auch `mesh_id`) und werden nie vom Master-Router mitgeschaltet oder angeboten.
  - **Für Nutzer:** Name und Kategorie dieser Schalter ändern sich; Entitäts-ID und
    `unique_id` bleiben gleich, Automationen laufen weiter. Die neue Kategorie greift nach
    dem Neuladen der Integration bzw. dem HA-Neustart. Ein selbst vergebener Name bleibt.
  - Mesh-ID und Modus kommen aus denselben Antworten wie bisher (`uci get wireless`,
    `network.wireless status`, auf dem SSH-Weg `uci show`): **keine neuen ubus- oder
    SSH-Aufrufe.**
- **WLAN-Schalter: Client-Liste nur nach SSID.** Zwei Funkmodule mit gleicher SSID
  (z. B. `lan_5g` und `lan_5g_hi`, oder 2,4 und 5 GHz mit gleichem Namen) zeigten dieselben
  Clients. Jetzt gilt: bekannte Kernel-Schnittstelle → genau deren Clients; sonst SSID plus
  Band der Client-Schnittstelle aus demselben Poll.
  - **Für Nutzer:** Teilen sich zwei eingeschaltete Schnittstellen desselben Bands eine SSID
    und ist keine Kernel-Schnittstelle bekannt (UCI-Weg), zeigt der Schalter vorerst **keine
    Client-Liste** (`clients: []`) und `connected_clients` ist **leer (`None`)** statt einer
    doppelt gezählten Zahl. Vorlagen mit Zahlenvergleich auf `connected_clients` sollten
    `None` abfangen. Mesh- und Uplink-Schalter haben keine eigenen Clients.
- **Panel: am Handy und in schmalen Panels war nicht alles erreichbar.**
  - Die Statusleiste bricht um, statt Suche, Overlay-Schalter, Gruppierung und „Ansicht
    anpassen“ abzuschneiden (am Handy drei kompakte Zeilen; passt sie, bleibt sie eine
    48-px-Zeile). Die Heatmap-Legende hängt jetzt darunter und folgt dem Safe-Area-Rand.
  - Die Verkabelungstabelle scrollt innerhalb der Karte seitlich; alle Spalten sind
    erreichbar und bleiben ausgerichtet.
  - Geräteansicht am Handy: Zeilen brechen um, kein seitliches Scrollen mehr. Die untere
    Tab-Leiste fasst zehn (auch elf) Einträge ab 360 px.
  - Detailblatt: „Online“ bricht nicht mehr buchstabenweise um (auch am Desktop); fehlende
    Werte wie die Uptime zeigen „—“.
  - „1 Problem“ statt „1 Probleme“; in der Router-Ansicht des Configuration Managers nur
    noch ein „Aktualisieren“.
- **Zeitreise:** Einträge der Selbstheilung (`core_audit.self_healing.*`) haben deutsche
  Titel statt „Code core_audit.self_healing…“.
- Bundle neu gebaut, `_PANEL_VERSION` `20261206-mobilefix1`. Entwicklung: `?diagnosemock`
  im Vite-Dev-Server zeigt den Diagnose-Tab (nur Dev).
- **Nicht geprüft:** an echten Routern (Name, Kategorie und Client-Listen der Schalter zu
  `mesh_laden` und `lan_5g`/`lan_5g_hi`), auf einem echten Handy und in der Companion-App,
  an der echten HA-Instanz (Übernahme der Kategorie in die bestehende Registry). Geprüft mit
  Tests und im Vite-Dev-Server mit Mock-Daten bei 375, 430, 976 und 1280 px.

## [1.58.1] - 2026-12-05

### Fixed

- **Handy: das Menü unten fehlte.** Seit Home Assistant 2026.8 rückt HA den Inhalt eines
  eigenen Panels um die Sicherheitsränder des Geräts ein (Statusleiste, Notch,
  Home-Indikator; `--safe-area-inset-top`/`-bottom`). Das Panel war trotzdem genau
  `100dvh` hoch und lief deshalb um beide Ränder über den Bildschirm hinaus. Seit 1.57.2
  gilt die Handy-Ansicht bis 480 px, und ihre letzte Zeile ist die Tab-Leiste: Sie lag
  komplett unter dem Bildschirmrand (nachgestellt bei 430 × 932 px mit 59/34 px Rand:
  Leiste bei 943–991 px). Die Panelhöhe zieht jetzt beide Ränder ab; außerhalb von HA sind
  die Variablen leer (0 px), am Desktop ändert sich nichts.
- **Handy: „Übersicht“ ragte über die Karten.** Die 160 px breite Minikarte lag unten rechts
  über den fast bildschirmbreiten Karten. In der Handy-Ansicht (bis 480 px) ist sie jetzt
  ausgeblendet; am Desktop bleibt sie.
- Entwicklung: `?safearea=<oben>,<unten>` im Vite-Dev-Server stellt den Rand von HA nach
  (nur Dev, nicht im Bundle). Bundle neu gebaut, `_PANEL_VERSION` `20261205-safearea1`.
- **Nicht geprüft:** auf einem echten Handy und in der Companion-App; geprüft im Browser bei
  375, 430, 462 und 1280 px mit nachgebildetem Rand.

## [1.58.0] - 2026-12-05

### Fixed

- **Security Center: DNS-Erkennungen schlugen hinter einem eigenen Resolver falsch an.**
  Im Netz verteilt DHCP AdGuard Home als DNS-Server; AdGuard reicht nur `.lan`-Namen,
  private PTR-Abfragen und den Nabu-Casa-Namen an das dnsmasq des Gateways weiter. Live
  (2026-12-05) meldete `dns_nxdomain_cluster` 14 Hinweise (weitergereichtes `wpad.lan` einer
  Windows-Workstation, PTR-Abfragen einer CCU), `dns_many_domains` einen (die ~100
  PTR-Abfragen pro Minute des Routers selbst) und `dns_tunnel_hint` einen (190 Abfragen
  EINES Namens `<32 Zeichen>.ui.nabu.casa` samt `.lan`-Anhang von einem Echo Show).
  - Anfragen von Loopback (`127.0.0.0/8`, `::1`) zählen nicht mehr für
    `dns_nxdomain_cluster` und `dns_many_domains`; `dns_rate` und `dns_tunnel_hint`
    bewerten den Router selbst weiter.
  - Bekannte Resolver bewerten `dns_nxdomain_cluster` und `dns_many_domains` nicht mehr:
    automatisch jede Adresse, die ein Router per DHCP als DNS-Server verteilt
    (`dhcp_option` 6, aus dem ohnehin gelesenen `uci get dhcp`, kein neuer Router-Aufruf),
    dazu die neue Einstellung `dns_resolvers` (höchstens 16 IP-Adressen, nur per API).
  - `wpad.*`, Rückwärtsabfragen privater Bereiche und Namen der lokalen Domains (`lan`,
    `local`, `home.arpa` und die dnsmasq-`domain`) zählen weder für NXDOMAIN noch für
    „viele Domains“.
  - `dns_many_domains` zählt registrierbare Domains (eTLD+1, Faustregel: letzte zwei Labels)
    statt voller Namen.
  - `dns_tunnel_hint` zählt verschiedene auffällige Namen je Client und registrierbarer
    Domain; derselbe Name zählt einmal, eine angehängte lokale Suchdomain wird entfernt, und
    `nabu.casa`, `a2z.com`, `amazonaws.com` werden nicht bewertet. Ein zweites Limit je
    Client über alle Domains (`DNS_TUNNEL_SPREAD_FACTOR` = 3 × Schwelle je Domain, Vorgabe
    30) fängt einen Tunnel, der sich auf mehrere Domains verteilt. Leere Fenster werden bei
    jeder Auswertung verworfen; eine verdrängte leere Fensterzeile zählt in keiner Erkennung
    mehr als Verlust (`capacity`).
  - `dns_resolvers` lehnt IPv6-Adressen mit Zone (`fe80::53%br-lan`) ab; eingetragene
    Resolver haben Vorrang vor automatisch erkannten, wenn die Obergrenze von 64 greift.
- **DNS-Hinweise nannten keinen Client** (`has_client: true`, aber `client: null`, auch für
  Administratoren). Ursache: Der Hinweis speicherte den Client nur als MAC-Pseudonym
  `client_ref`; DNS-Befunde nennen aber eine IP, aus der `client_ref()` kein Pseudonym bildet,
  und die Admin-Sicht suchte die MAC über genau dieses Pseudonym. Hinweise und
  Zeitleisten-Einträge halten die IP jetzt in `client_ip`; Administratoren bekommen sie in
  `client`, alle anderen weiter nur die Maske. Die IP bleibt so lange wie die Zeitleiste
  (14 Tage nach dem letzten Sehen des Hinweises).

## [1.57.2] - 2026-12-05

### Fixed

- **Syslog-Empfänger: Startrennen beim HA-Start, eine Warnung statt mehrerer, keine
  5-Minuten-Lücke.** Alle Router-Einträge teilen ein Security Center, und jeder ruft beim
  Start `async_activate()` auf. Solange der Empfänger des ersten Eintrags noch band, galt er
  als „hört nicht zu“; der zweite Eintrag schloss ihn und band neu, bekam `port_in_use` und
  schrieb die Warnung „the syslog receiver cannot listen on UDP port 5514 (port_in_use)“
  (live auf 1.57.1: zwei Warnungen beim Start). Im ungünstigen Fall hörte danach niemand
  zu, bis der Wiederholversuch (mindestens 5 Minuten) lief. Jetzt läuft Start, Neustart und
  Stopp des Empfängers unter einem `asyncio.Lock` je Center: Wer wartet, findet danach den
  hörenden Empfänger. Ein Empfänger, dessen Bindung scheiterte, wird nicht mehr bei jedem
  Aufruf sofort neu gebunden, sondern nur bei Portwechsel, bei Änderung von „Syslog
  gewünscht“ oder durch den zeitgesteuerten Wiederholversuch; hält ein fremder Prozess den
  Port, gibt es eine Warnung statt sechs. Unverändert: Portwechsel, Syslog ausschalten und
  ein Empfänger, der nach erfolgreichem Betrieb sein Socket verlor, wirken sofort.
- **Panel wechselte auf großen Handys nicht in die Handy-Ansicht.** Die Tab-Leiste unten
  und das einspaltige Layout griffen erst bis 420 px Breite. Handys mit 428–430 px
  (iPhone Plus/Pro Max) bekamen die Desktop-Seitenleiste, die Seite lief seitlich über und
  die Switch-Karte war abgeschnitten. Alle Handy-Regeln gelten jetzt bis 480 px.
- **Switch-Karte zeigte keine Port-Belegung.** Die MAC-Tabelle war gültig, aber Geräte am
  Kabel werden nie Client-Knoten (Clients sind WLAN-Stationen), deshalb stand an jedem
  Endgeräte-Port nur eine Zahl im Tooltip. Ports tragen jetzt `devices`: Endgeräte hinter
  dem Port mit Name und IP aus DHCP-Leases und ARP-Tabellen der Flotte, nie mit MAC
  (höchstens 64 je Port, benannte zuerst). Die Karte zeigt darunter die Liste
  „Port-Belegung“ (Uplink, Router, Geräte, Anzahl unbenannter MACs). Ein Tipp auf die
  Port-Nummer wählt den Port wie auf der Frontplatte. Additiv zu Vertrag 7.12; ohne
  MAC-Tabelle fehlt das Feld.
- **Nicht geprüft:** auf einem echten Handy und in der Companion-App.

## [1.57.1] - 2026-12-05

### Fixed

- **Automatische Port-Belegung scheiterte am echten TL-SG3424 bei jeder Runde.** Der Block
  `fdb` der Diagnose stand dauerhaft auf `status: failed`, `polled_at: null`. Ursache: Der
  Switch gibt die Port-Spalte seiner MAC-Tabelle nicht in aufsteigender OID-Reihenfolge aus
  (78 Zeilen, rund 40 Rücksprünge, der erste schon zwischen Zeile 2 und 3); 1.57.0 wertete
  jeden Rücksprung als „kommt nicht voran“. Jetzt ist die Reihenfolge egal: Eine Zeile zählt,
  wenn ihre OID in dieser Runde noch nicht gelesen wurde (Menge der gelesenen OIDs je Runde
  über alle Seiten, nicht in `coordinator.data`, ohne repr). Eine schon gelesene OID
  (Wiederholung oder Schleife des Switches) beendet die Runde ohne Ergebnis: Status `failed`,
  Rückzug, kein Absturzverdacht, die letzte gültige Runde bleibt für ihre Haltezeit. Das
  Spaltenende ist die erste OID außerhalb der Spalte oder `endOfMibView`, unabhängig von der
  Reihenfolge. Der Cursor liegt immer in der Port-Spalte. Alle Grenzen bleiben: nur
  GET/GETBULK, eine Spalte, max-repetitions ≤ 10, ≤ 32 Objekte je Seite, 0,1 s Pause,
  ≤ 8 Seiten und ≤ 600 s je Runde.
- **Diagnose:** Der Block `fdb` hat das neue Feld `last_failure` mit dem Grund des letzten
  Fehlschlags als Text ohne MAC (`not_advancing`, `timeout`, `snmp_error`, `bad_page`,
  `unexpected`, `too_large`, `too_slow`; `null` bis zum ersten Fehlschlag). Additiv, Vertrag
  7.12 ergänzt.
- **Tests:** Simulator-Varianten `unordered` (die gemessene Tabelle in fester, nicht
  sortierter Reihenfolge, nur Ersatz-MACs `02:…`) und `unordered_loop` (eine OID kommt wieder).
- **Nicht geprüft:** am echten Switch in einer echten Home-Assistant-Instanz.

## [1.57.0] - 2026-12-04

### Added

**Automatische Port-Belegung des verwalteten Switches (TL-SG3424).** Plan:
`docs/plans/2026-12-04-switch-port-assignment.md`, Vertrag 7.12. Nur lesend, keine neue
Entität, keine neuen Router-Aufrufe.

- **Abfrage:** neue private Abfrageart `fdb` liest die Port-Spalte der privaten MAC-Tabelle in
  Seiten zu höchstens 32 Zeilen (eine Seite je Aktualisierung, eine Runde alle 300 s, höchstens
  8 Seiten und 600 s). Fehler, Rückzug und Absturzschutz wie bei den anderen privaten Abfragen;
  Reparaturhinweis R3 nennt auch die MAC-Tabelle.
- **Topologie:** Uplink-Port (eingetragen vor gemessen), Router „gemessen hinter Port n“
  (Methode `switch_fdb`), bekannte Geräte je Port als Liste, andere MACs als Anzahl. Die
  Eintragung hat Vorrang; Widersprüche `uplink_port_differs`, `fdb_port_differs`,
  `fdb_seen_at_uplink`; Hinweise `uplink_ambiguous`, `router_ambiguous`, `shared_port`. Ohne
  gültige Runde ist die Topologie unverändert.
- **Panel:** „gemessen, bestätigt Eintragung“, Uplink-Port markiert, Port-Details mit gemessenen
  Routern und Geräten, Hinweisliste; `_PANEL_VERSION` 20261204-fdb1.
- **Optionen:** „Ports automatisch zuordnen“ (`switch_fdb_enabled`, Standard an).
- **Diagnose:** Block `fdb` nur mit Anzahlen, keine MAC.
- **Nicht geprüft:** am echten Switch in einer echten Home-Assistant-Instanz (V1–V4 im Plan).

### Fixed

- **WLAN-Schalter zeigt „aus“, obwohl der Router sendet (ältere rpcd-ACL ohne uci-Schreibrecht).**
  Dort lehnt der Router `uci commit` mit „method not permitted“ ab. `set_wifi_state` erkannte
  nur „access denied“/„permission“, warf den Fehler und ließ das schon gesendete `uci set` in
  der rpcd-Sitzung vorgemerkt; `uci get` las danach den vorgemerkten Wert. Jetzt gilt „not
  permitted“ (auch „rpcd ACL blocks …“ aus dem ACL-Cache) wie „access denied“: `uci apply`,
  dann SSH. Nach jedem fehlgeschlagenen Commit nimmt `uci revert wireless` die Vormerkung
  zurück; scheitert das Zurücknehmen, wird es geloggt, nicht geworfen. Der Fehler erreicht den
  Aufrufer wie bisher (Master-Router-Folger: `failed`). Router-Aufrufe im Erfolgsfall
  unverändert.

## [1.56.0] - 2026-12-02

**Automatische Erkennung von OpenWrt-Routern.** Plan: `docs/plans/2026-12-01-discovery.md`.
Ein OpenWrt-Gerät ohne Eintrag erscheint unter „Entdeckt“; Benutzer und Passwort gibt der
Nutzer selbst ein. Bestehende Einträge, ihre unique_ids und die Router-Aufrufe beim Abruf
bleiben unverändert.

- **Weg 1, Home Assistant:** Manifest-Matcher `dhcp` (Hostname `openwrt*`) und `zeroconf`
  (`_ssh._tcp.local.` mit `daemon=dropbear`). Kein Hersteller-Matcher, kein SSDP.
- **Weg 2, eigene Router:** Nach jedem Abruf werden DHCP-Leases und LLDP-Nachbarn (die
  LLDP-Abfrage behält jetzt die Chassis-Beschreibung) nach Hostname `openwrt…` oder
  „OpenWrt“ in der LLDP-Beschreibung durchsucht. Neue Option je Router „Weitere
  OpenWrt-Geräte im LAN vorschlagen“ (`discovery_suggest`, an).
- **Prüfung:** ein anonymer `session access`-Aufruf an `/ubus` (HTTPS/443, dann HTTP/80),
  ohne Passwort und ohne rpcd-Sitzung, höchstens einmal pro Kandidat und HA-Lauf.
- **Keine Doppelten:** Host jedes Router- und Switch-Eintrags, Interface-IPs und eigene MACs
  geladener Router, Bridge-MAC des Switches. Der Discovery-Flow läuft unter der MAC
  („Ignorieren“ pro Gerät), der Eintrag behält `<host>_<port>`.
- **Nicht geprüft:** kein echtes, nicht eingerichtetes OpenWrt-Gerät im Test; bei einem
  IP-Wechsel passiert nichts automatisch.

**Fix: veralteter Registry-Aufruf.** Der Incident-Event und das Self-Healing-Journal suchen das
Router-Gerät mit `async_get_device_by_identifier` statt mit dem veralteten `async_get_device`
(fällt in HA 2027.8 weg). Ältere Kerne (ab 2026.2) nutzen weiter den alten Aufruf. Keine
Änderung an unique_ids oder Router-Aufrufen.

**Intern: `device_lookup`.** Die Geräteabfragen für Router-Geräte laufen jetzt über den
gemeinsamen Helfer `device_lookup.py`. Reiner Umbau, kein Verhaltenswechsel (PR #108).

## [1.55.0] - 2026-12-02

**Panel: Gerätebilder.** Das Topologie-Panel zeigt den TP-Link TL-SG3424 als Frontplatte mit
Port-LEDs aus denselben Port-Daten wie das Port-Raster und den Cudy WR3000 als Gerät mit seinen
LEDs (Status, WAN, WLAN-Bänder, LAN-Ports) und Verlaufslinien für CPU, RAM und Last. Andere
Modelle behalten die bisherige Darstellung. Die LED-Animation ist reines CSS und ruht bei
„Bewegung reduzieren“. Nach dem Update lädt der Browser das Panel einmal neu.

**Verwalteter Switch: Warnungen bei Broadcast-Sturm und Schleife (nur lesend).** Plan:
`docs/plans/2026-12-01-switch-warnungen.md`, Anleitung: `docs/managed-switch.md`
(Abschnitt „Warnungen“). An Routern ändert sich nichts; die 221 unique_ids des Switches aus
1.54.0 bleiben unverändert.

- **Broadcast-Sturm:** Die Zählerabfrage liest zusätzlich die eingehenden Broadcast- und
  Multicast-Paketzähler. Neuer Binärsensor „Broadcast-Sturm“ am Switch (an) und je Port
  (aus), je Port „Broadcast eingehend“ und „Multicast eingehend“ in Paketen/s (aus). Ein Sturm
  beginnt nach 60 s über 1000 Broadcasts/s, 5000 Multicasts/s oder dem 20-Fachen des
  gewohnten Werts und endet nach 180 s Ruhe. Beginn und Ende feuern das Ereignis
  `openwrt_router_switch_storm_event` (ohne MAC, Adresse oder Community); die Anleitung hat
  eine Beispiel-Automation.
- **Schleifenschutz (TL-SG3424):** Die Integration liest den privaten Bereich des Switches nur
  mit GET/GETBULK: alle 120 s den Schleifen-Zustand der Ports (sofort, wenn ein Sturm
  beginnt), alle 600 s Loopback Detection, Spanning Tree, Storm Control und DoS-Schutz. Neu:
  „Schleife erkannt“ und „Schleifenschutz“ (an), „Spanning Tree“ und
  „Spanning-Tree-Topologiewechsel“ (Diagnose, aus), je Port „Schleife“ (aus).
- **Reparaturhinweise:** „Switch … hat keinen Schleifenschutz“, „Switch … meldet eine
  Schleife“ (mit Ports und gesperrten Ports) und „Abfrage der Schutz-Einstellungen
  abgeschaltet“ (wenn der Switch direkt nach einer gescheiterten Schutz-Abfrage neu startet).
  Sie verschwinden von selbst und beim Entfernen des Eintrags.
- **Robust:** Eine gescheiterte Schutz-Abfrage macht den Switch nie „nicht erreichbar“, wird
  mit wachsendem Abstand bis 1 h wiederholt; beantwortet ein Switch die privaten
  Schutz-Objekte nicht, fragt die Integration sie bis zum Neuladen nicht mehr ab. Eine leere
  Schleifen-Tabelle heißt „keine Daten“ und schaltet nichts ab.
- **Entitäten:** beim TL-SG3424 101 neue (3 davon an), zusammen 322 (78 an).
- Geprüft gegen den Switch-Simulator nach Messwerten des echten TL-SG3424 und HA-Core im Test;
  die Abnahme am echten Switch steht aus.

**Master-Router: WLAN-Netze folgen einem Router.** Plan:
`docs/plans/2026-12-01-master-router.md`. Standardmäßig aus; ohne die neuen Optionen ändert
sich nichts: keine neue Entität, keine geänderte unique_id, keine zusätzlichen Router-Aufrufe
beim Abruf, der Master-Schalter macht dieselben Router-Aufrufe wie in 1.54.0.

- **Optionen:** neues Häkchen „Master für andere Router“ (`follow_master_enabled`). An, folgt
  ein zweiter Schritt: folgende Router (nur Router, die folgen dürfen: nicht er selbst, kein
  Switch, kein anderer Master und keiner seiner Folger, nur geladene), Netze (die SSIDs des
  Masters mit ihren Bändern, Gastnetze vorausgewählt), „Router nachziehen, die offline waren“
  (an) und „Folger jetzt einmal an den Master angleichen“ (aus, wird nicht gespeichert).
  Ein Netz, das ein Router der Flotte als Uplink nutzt, wird abgelehnt.
- **Weitergabe:** Ein erfolgreicher Schaltvorgang an einem gewählten Netz des Masters schaltet
  dasselbe Netz auf den Folgern, nacheinander mit 5 s Pause, über den vorhandenen
  `set_wifi_state` hinter der Self-Healing-Sperre (ein Audit-Eintrag je Router). Zuordnung per
  SSID, bandgenau, wo der Master das Band auch hat, sonst auf allen Bändern des Folgers; nur
  Access-Point-Netze, nie STA oder Mesh. Eine Änderung direkt am Master wird beim nächsten
  Abruf erkannt und weitergegeben; ein Abruf, der noch vor dem eigenen Schaltvorgang gelesen
  hat, wird bis 300 s lang nicht als Änderung gewertet. Der Schaltvorgang eines Folgers gibt
  nie weiter (keine Schleife).
- **Nachziehen:** Ein Folger, der offline, gesperrt (Reparatur läuft) oder fehlgeschlagen war,
  wird beim ersten erfolgreichen Abruf auf den letzten Zustand gesetzt, wenn dieser höchstens
  24 h alt ist; ein Fehlschlag wird einmal wiederholt. Ein Folger, den du von Hand schaltest,
  bleibt so.
- **Status:** Attribut `follow` an den WLAN-Schaltern des Masters (je Folger), `follows` an
  denen des Folgers; Reparaturhinweis „Router folgen … nicht“, der von selbst verschwindet.
  Neuer Abschnitt `follow` in der Diagnose (nur Rolle und Zahlen, keine SSID, kein Name).
- Geprüft mit Tests gegen rpcd-getreue Test-Router (Aufruflisten beim Abruf und Schalten,
  unique_ids auf UCI- und iwinfo-Weg); an echten Routern und in einer echten Instanz noch
  nicht geprüft.

## [1.54.0] - 2026-11-30

**Verwalteter Switch (SNMP v2c, nur lesend).** Neben OpenWrt-Routern lässt sich jetzt ein
verwalteter Switch einbinden, entwickelt am TP-Link TL-SG3424. Die Integration liest ihn nur
(SNMP GET/GETNEXT/GETBULK, nie SET) und zeigt ihn als Gerät mit Entitäten, als Knoten in der
Topologie und als Karte mit Frontplatte im Panel. **An Routern ändert sich nichts:** keine
Router-unique_id ändert sich, keine neuen Router-Aufrufe, der Router-Dialog ist derselbe.
Anleitung: `docs/managed-switch.md`.

Was dazukommt:

- **Einrichten:** Beim Hinzufügen fragt die Integration zuerst, ob ein OpenWrt-Router oder ein
  verwalteter Switch hinzukommt. Für den Switch: Adresse, UDP-Port (meist 161) und
  Lese-Community; danach zeigt der Dialog, was er gefunden hat (Name, Modell, Schnittstellen,
  64- oder 32-Bit-Zähler). Die Community wird wie ein Passwort gespeichert und in der Diagnose
  geschwärzt. Antwortet der Switch nicht, nennt der Dialog alle drei möglichen Ursachen
  (Adresse, SNMP aus, falsche Community), weil SNMP v2c sie nicht unterscheiden kann.
- **Optionen des Switches:** Abfrage-Intervall (15–300 s, Standard 30; bei nur 32-Bit-Zählern
  höchstens 25 s), „Verbindung ändern“ (Adresse, Port, Community; nur zum selben Gerät) und
  „Port-Belegung“ (je Router der Switch-Port, dazu der Gateway-Port des Switches; „unbekannt“
  heißt keine Angabe). Router bekommen keinen neuen Menüpunkt.
- **Entitäten:** ein Gerät je Switch (Hersteller und Modell aus `sysObjectID`) mit
  „Erreichbar“, „Betriebszeit“ und „Ports mit Link“; je Port „Link“, „Empfangsrate“ und
  „Senderate“ (bit/s, angezeigt in Mbit/s). Standardmäßig aus: je Port Geschwindigkeit,
  Empfangs-/Sendefehler, verworfene Pakete und Verwaltungsstatus, am Gerät Zählerbreite und
  Abfragedauer. Beim TL-SG3424 sind das 221 Entitäten, davon 75 an. Ein unbekannter Wert ist
  „unbekannt“, nie 0; ist der Switch nicht erreichbar, steht „Erreichbar“ auf aus und alles
  andere auf „nicht verfügbar“.
- **Reparaturhinweis „Switch …: Ports melden andere Namen“**, wenn eine Schnittstellennummer
  (ifIndex) einen anderen Portnamen meldet als beim ersten Mal (z. B. nach einem
  Firmware-Update). Die Entitäten dieser Ports sind dann nicht verfügbar, es werden keine Daten
  verschoben; der Hinweis verschwindet, sobald die Namen wieder passen.
- **Topologie:** Der Switch ist ein eigener Knoten mit Ports, Link-Status und Raten. Jede Linie
  trägt ihre Herkunft: „gemessen“ (die Adresstabelle des Gateways sieht den Switch an einem
  Port), „eingetragen“ (deine Port-Belegung) oder „vermutet“ (AP hinter dem Gateway-Port des
  Switches ohne eingetragenen Switch-Port). Ohne Beleg gibt es keine Linie. Widersprüche (Port
  aus, andere Geschwindigkeit, anderer Gateway-Port, anderer Uplink des Routers) bleiben
  markiert, deine Angabe wird nie verworfen. Hängt der Switch an einem Gateway-Port, ersetzt er
  dort den bisher nur vermuteten Switch; der Switch selbst erscheint nicht mehr als Client.
  Ohne Switch-Eintrag sind die Topologie-Daten Byte für Byte dieselben wie in 1.53.0.
- **Panel:** Der Switch ist eine eigene Karte mit Name, Modell, Adresse, „x/24 Link“ (oder
  „nicht erreichbar“) und der Zeile, wie er am Gateway hängt („hinter LAN2 · gemessen ·
  Switch-Port 1“ bzw. „Anschluss unbekannt“). Darunter die Frontplatte: je Port eine LED in zwei
  Reihen wie am Gerät. Die LED sagt den Zustand auch ohne Farbe (gefüllt = Link, hohl = kein
  Link, × = abgeschaltet, gestrichelt mit ? = unbekannt; ▲ Port zum Gateway, ▼ eingetragener
  Router, ! Widerspruch); Antippen eines Ports zeigt seine Details, auch auf dem Handy. Linien:
  durchgezogen = gemessen, durchgezogen mit „eingetragen“, gestrichelt mit „?“ = vermutet,
  „!“ = Widerspruch. Hat ein AP mehrere Uplinks, gewinnt die eingetragene Kante am Switch. Der
  bisher vermutete Switch heißt jetzt „vermutet · hinter LAN2“. Panel-Version
  `20261130-switch6`.
- **Panel im IoT-OWL-Design** (Abschnitt unten).

Unverändert: Version des Konfigurationseintrags (keine Migration), alle Router-unique_ids (Test:
Router-Schnappschuss mit geladenem Switch); die Switch-unique_ids hält der neue Test
`test_unique_ids_snapshot_switch_v1540.py` fest.

Bekannte Grenzen:

- **Nur lesend und nur SNMP v2c** (kein SNMP v3; die Community geht unverschlüsselt übers Netz).
- **Kein LLDP und keine MAC-Tabelle per SNMP** beim TL-SG3424: welcher Router an welchem Port
  steckt, kann der Switch nicht melden. Die **Port-Belegung trägst du in den Optionen ein**.
- Geprüft gegen einen simulierten TL-SG3424 nach den Messwerten des echten Switches; die
  Abnahme am echten Switch in einer echten Home-Assistant-Instanz steht noch aus.
- Im Szenario „Switch ohne Anschluss“ kann das Abzeichen der vermuteten Linie zu einem AP
  teilweise unter der Switch-Karte liegen.

Abhängigkeiten:

- Neue Abhängigkeit `pysnmp>=7.1.22,<8` (für den Switch; HA installiert sie beim Update).

### Panel: IoT OWL

**Neues Aussehen des Panels: IoT OWL.** Das Topologie-Panel und alle Enterprise-Tabs tragen
jetzt das IoT-OWL-Design (dieselbe Gestaltung wie das Add-on scanservjs): fast schwarzer
Hintergrund, Akzentfarbe Acid-Grün, Überschriften in Syncopate, Text in Barlow, Zahlen und
Adressen in JetBrains Mono. **Sonst ändert sich nichts:** gleiche Ansichten, gleiche Texte,
gleiche Knöpfe, keine neuen Router-Aufrufe, keine geänderten Entitäten.

- **Statusfarben behalten ihre Bedeutung:** OK Acid-Grün, Hinweis Türkis, Warnung Gelb, hohe
  Stufe (z. B. Health-Warnung, Risiko „Hoch“) Orangerot, Fehler Pink; „unbekannt“ ist ein
  neutrales Grau-Grün und sieht nie wie „OK“ aus. Pink steht nur für Fehler: Upload, 5 GHz,
  6 GHz, AP-Beschriftungen an Kanten, Vergleich B und die AP-Farben im Roaming-Streifen sind
  jetzt andere Farben.
- **Lesbar (WCAG AA), genau das ist geprüft:** jede Textfarbe in den Stylesheets des Panels
  (`color`, bei SVG-Text `fill`) hat mindestens 4,5:1 Kontrast auf jeder Panel-Fläche (`--bg`,
  `--bg2`, `--surface`, `--surface-raised`, `--surface-hover`), mit der eigenen getönten
  Hintergrundfarbe und Deckkraft der Regel; Symbole und Punkte mindestens 3:1. Deckkraft
  übergeordneter Regeln zählt der allgemeine Test nicht mit (der Pfeil der AP-Karten ist
  einzeln geprüft). Fehler-Chips
  sind schwarze Schrift auf vollem Pink (Pink-Tönungen erreichen 4,5:1 nicht auf jeder Fläche).
  Farben, die Komponenten im Code setzen (Diagrammlinien, Inline-Stile), prüft der Test nur auf
  Bedeutung, nicht auf Kontrast. Der Fokusrahmen ist immer sichtbar (auch bei den Top-Talkern
  im Footer, wo er bisher fehlte). Das Panel bleibt dunkel, auch im hellen Home-Assistant-Theme.
- **Fett ist Barlow 600:** owl-brand liefert Barlow nur bis 600; alle `700`/`800` des Panels
  sind jetzt `600`, der Browser erfindet keine fettere Schrift (`font-synthesis: none`).
  Syncopate-Überschriften bleiben 700.
- **Knöpfe und Auswahllisten** zeigen Barlow statt der Browser-Schrift (Arial), z. B. „Clients“
  in den AP-Karten und „Gruppe“.
- **Drei lokale Farben** zusätzlich zu owl-brand 1.0.0 (in `owl-theme.css` markiert):
  `--x-high` #ff6244, `--x-mint` #55ff55, `--x-lilac` #808099.
- **Schriften kommen von der Integration selbst** (`frontend/owl-brand/fonts/`, nur lateinische
  Zeichen, rund 122 KB, Lizenzen OFL 1.1 und Apache 2.0 daneben); das Panel lädt nichts aus dem
  Internet.
- **Weniger Bewegung:** ist im Betriebssystem „Bewegung reduzieren“ eingestellt, laufen keine
  Animationen und Übergänge.
- Einige Farben, die bisher im Panel fehlten (u. a. Hinweis-, Warn- und Kartenflächen in älteren
  Ansichten), sind jetzt gesetzt.
- Vorher/Nachher-Bilder: `docs/images/owl-brand/` (Nachher-Bilder aus dem gebauten Bundle).
  Panel-Version `20261130-owl3`.
- **Offen:** ein Symbol oder Text neben Statusfarben für farbenblinde Nutzer; `--x-high`,
  `--x-mint`, `--x-lilac` und die Flächenwerte als Vorschlag für owl-brand 1.1.

## [1.53.0] - 2026-11-30

**Self-Healing (Phase 7), nur beobachten.** Self-Healing wertet die Wurzelvorfälle von Network
Intelligence aus, ordnet die Ursache ein und zeigt, welche Reparatur passen würde. **An keinem
Router wird etwas geändert:** kein zusätzlicher Router-Aufruf (Test: gleiche Aufrufliste mit dem
Modul an und aus), keine Reparatur, keine Freigabe, nichts geschieht von selbst. Nach dem Update
ist das Modul an (Schalter „Self-Healing für alle Router“, `self_healing_enabled`, in den
Integrationsoptionen), jeder Router steht im Modus „Beobachten“. Entwicklerdoku:
`docs/self-healing.md`.

Was dazukommt:

- **Tab „Self-Healing“** im Panel unter Enterprise, nur lesend: Übersicht, Router und Modus,
  Datensätze mit Verlauf, Erklärung der Richtlinie und „Was würde blockieren“. Kein Knopf, der
  etwas ändert; fehlt ein Wert, steht „unbekannt“. Panel-Version `20261130-selfhealing2`.
- **13 nur lesende Entitäten bei sechs Routern:** 7 für die ganze Flotte (Modus, aktive,
  wartende, erfolgreiche und fehlgeschlagene Reparaturen, letztes Ergebnis, Binärsensor
  „Auto-Heal aktiv“) und je Router ein Diagnose-Sensor „Self-Healing-Modus“. Ausschalten des
  Moduls entfernt sie. Keine vorhandene unique_id ändert sich.
- **Bus-Ereignis** `openwrt_router_remediation_event` je neuem Vorschlag (in 1.53.0 nur
  `proposed`) und Audit-Einträge, höchstens zwei je Vorfall.
- **Audit jedes Drucks** auf die vorhandenen Knöpfe und Schalter für Neustart, Dienste und WLAN
  (`self_healing.manual.action`), auch mit ausgeschaltetem Self-Healing. Sie arbeiten wie
  bisher; abgelehnt würden sie nur, solange eine Aktion der Engine den Router sperrt, und die
  Engine führt in 1.53.0 nichts aus.
- **Audit-Log** hält 1100 statt 1000 Einträge (ein siebter Anteil von 100 für Self-Healing,
  kein Anteil wird kleiner). Ein vorhandenes Audit-Log wird unverändert gelesen.
- **WiFi RF:** Nacharbeiten am Speicher des Funkverlaufs aus dem Review von 1.52.3 (unten).

Unverändert: Version des Konfigurationseintrags (keine Migration), `manifest.json` bis auf die
Versionsnummer, die Speicherdateien der anderen Module. Neu ist nur die Datei
`.storage/openwrt_router.self_healing`; sie entsteht mit dem ersten Datensatz.

Bekannte Grenzen:

- Noch nicht an echten Routern und nicht in einer echten Home-Assistant-Instanz geprüft.
- **Kein automatischer Rollback** und keine Reparatur: Reparaturen mit Freigabe kommen
  frühestens mit 1.54.0.
- Der Tab zeigt den Block `escalation` der Übersicht (Schutzschalter, abgeleitete
  Flotten-Pause) noch nicht an, nur die Sperrgründe im Plan eines Datensatzes (geplant 1.54.0).
  Router heißen im Tab „Router xxxxxx“, die Routen liefern keine Anzeigenamen.
- Alle Drücke teilen sich im Sicherheitsring des Audit-Logs 100 Plätze; häufige Schaltungen
  (etwa Gast-WLAN per Automation) verdrängen ältere Einträge nach Wochen. 1.54.0 gibt den
  Drücken einen eigenen Modulnamen.
- Die 30-Tage-Zähler können nach einem Neustart zu klein sein, wenn der Speicher Datensätze im
  Fenster verdrängt hat (dann „unbekannt“, wo erkennbar).
- Ein Hold ohne Ende (nur nach einem Downgrade aus einer späteren, ausführenden Version) lässt
  sich in 1.53.0 nicht aufheben; er wirkt nur auf die Anzeige. Ausweg: Abschnitt „Paket L1“.

Die Abschnitte der einzelnen Pakete unten beschreiben den Stand nach dem jeweiligen Paket.

### WiFi RF: Nacharbeiten zu 1.52.3

Nacharbeiten aus dem Review von 1.52.3 am Speicher des WiFi-RF-Verlaufs (`rf_store.py`).
Kein Datenverlust im normalen Betrieb, kein zusätzlicher Router-Aufruf, keine neue Entität,
keine geänderte unique_id, Dateiformat unverändert.

#### Behoben

- **Vergessener Router sofort aus der Datei:** Vergisst WiFi RF einen Router (etwa nach dem
  Entfernen seines Eintrags), wird jetzt sofort geschrieben, nicht erst nach 15 Minuten. Lief
  gerade ein Schreiben, dessen Momentaufnahme den Router noch enthielt, wird danach sofort
  noch einmal geschrieben.
- **`drops.trimmed` doppelt gezählt:** Überschnitten sich das Schreiben beim Entladen und ein
  verzögertes Schreiben, zählten beide dieselben gekürzten Buckets. Gezählt wird jetzt nur,
  was tatsächlich aus dem Speicher entfernt wurde.
- **Atomares Schreiben:** Die Datei wird über eine temporäre Datei und Umbenennen geschrieben
  (wie Time Machine, Traffic und Configuration Manager). Ein Absturz während eines der bis zu
  96 Schreibvorgänge am Tag hinterlässt keine abgeschnittene Datei mehr. Kosten im Executor:
  3 MB etwa 26 ms, 7,6 MB etwa 69 ms (gemessen auf der Entwicklungs-VM).
- **Speicher:** Die beim Start gelesene Datei (13 Radios etwa 3 bis 4 MB im Speicher) wird
  nach dem ersten guten Schreiben freigegeben. Ließe sich ein späterer Verlauf nicht unter die
  Grenze kürzen (bei 8 MB und höchstens 32 Radios nicht erreichbar), wird er über der Grenze
  geschrieben, nie leer.

#### Korrigiert (Angaben von 1.52.3)

- **Größe je Radio:** 1.52.3 rechnete mit gerundeten Werten (etwa 224 KB je Radio, 32 Radios
  7,2 MB). Mit Werten, wie die Quellen sie liefern (Auslastung und Retry-Rate ungerundet, die
  übrigen Reihen ganze Zahlen), sind es etwa 238 KB: 13 Radios etwa 3,1 MB, 32 Radios etwa
  7,6 MB; die vollen 8 Tage passen weiter für alle 32 Radios. Im ungünstigsten Fall (jedes
  Gleitkommafeld mit voller Stellenzahl) sind es etwa 283 KB: 13 Radios etwa 3,7 MB, 32 Radios
  etwa 9,0 MB. Dann beginnt das Kürzen bei etwa 28 Radios, und 32 Radios behalten etwa
  6,5 Tage Stundenverlauf. Die Grenze bleibt 8 MB. Gerundetes Speichern steht als Option in
  TODO.md.

#### Bekannte Grenzen

- **Fehlgeschlagenes Schreiben:** Der `Store` von Home Assistant fängt einen Schreibfehler ab,
  protokolliert ihn und meldet nichts zurück. WiFi RF hält das Schreiben dann für erledigt
  (`dirty` gelöscht, `last_save_bytes` gesetzt), obwohl die Datei älter ist. Die nächste
  Abfrage schärft das nächste Schreiben, die Datei holt also eine Verzögerung später auf;
  nur ein Fehler beim letzten Schreiben vor Entladen oder Herunterfahren wird nicht
  wiederholt.

#### Tests

- `tests/test_rf_store_followup.py` (14 Tests): Übergabe zwischen Thread und Event-Loop
  (Ergebnis im Loop angewendet, Payload beim Entladen im Executor gebaut, `dirty` bleibt bei
  einer Abfrage nach der Momentaufnahme), Erholung nach einem fehlgeschlagenen Schreiben mit
  dem echten `Store`, vergessener Router während eines Schreibens, Zählung von `trimmed`,
  Kapazität mit gelieferten Werten und im ungünstigsten Fall (27 Radios passen, 29 nicht),
  atomares Schreiben, Freigabe der geladenen Datei.
- Jede Änderung einmal zurückgenommen: Ergebnis aus dem Schreib-Thread angewendet,
  Payload beim Entladen im Event-Loop gebaut, Prüfung des Änderungszählers entfernt,
  erneutes Schreiben nach einem Vergessen während eines Schreibens entfernt, Vergessen
  wartet wieder eine Verzögerung, jeder Schnitt gezählt, nicht atomar: je ein Test scheitert;
  geladene Datei behalten: drei Tests scheitern.

### Self-Healing in 1.53.0 (Überblick)

**1.53.0 als Ganzes:** Self-Healing beobachtet nur und ändert nie etwas an einem Router; dazu
kommen ein nur lesender Tab „Self-Healing“ im Panel, 13 nur lesende Entitäten bei sechs Routern
(7 für die Flotte, dazu je Router ein Modus-Sensor), ein Bus-Ereignis für Vorschläge
(`openwrt_router_remediation_event`, in 1.53.0 nur `proposed`) und ein Audit-Eintrag für jeden
Druck auf die vorhandenen Knöpfe und Schalter für Neustart, Dienste und WLAN. Wo die Abschnitte
der einzelnen Pakete unten „keine Entität“ oder „kein Bus-Ereignis“ sagen, beschreiben sie den
Stand nach diesem Paket; K1 und K2 haben das später geändert.
Paket I bringt dazu nur Anzeige: was ein Schutzschalter, eine Abklingzeit oder eine
Flotten-Pause sperren würde (Route `plans`, Übersicht für Administratoren); sein Modul
`heal_escalation.py` wird zur Laufzeit geladen, `heal_preflight.py` und `heal_verify.py` nicht.

### Self-Healing, Paket L1 (Texte, bekannte Grenzen, kleine Härtung vor 1.53.0)

Ergebnis des Sicherheits-Reviews vor 1.53.0. Kein neuer Router-Aufruf, keine neue Entität, keine
geänderte unique_id, Dateiformat unverändert.

- **Optionstext** `self_healing_enabled` (Englisch und Deutsch) sagt jetzt, was ausgeliefert
  wird: nur beobachten, nie eine Änderung am Router, nur lesender Tab und nur lesende
  Entitäten, Ereignis je neuer Empfehlung, Audit der Drücke auf vorhandene Knöpfe und Schalter.
  Weg sind „der Tab folgt in einer späteren Version“ und „kein Home-Assistant-Dienst und keine
  Entität“.
- **Vorabprüfung** (`heal_preflight.py`, in 1.53.0 nicht geladen): liefert die Versionsliste
  des Configuration Managers etwas anderes als eine Liste, ist der Fakt „Sicherungen“ unbekannt
  (`versions_unreadable`) statt eines `TypeError`.
- **Größe beim Lesen:** eine Datei `.storage/openwrt_router.self_healing` über 10 MB wird nicht
  gelesen, sondern wie eine unlesbare Datei behandelt (`.bak`-Kopie, leerer Start, Pause und
  Hold der Flotte für 24 h, Zähler `load_too_big`). Nur der Speicher von Self-Healing; der
  gemeinsame Lader des Core und die anderen Module bleiben unverändert.
- **README:** neuer Abschnitt „Self-Healing (1.53.0)“.

#### Bekannte Grenzen

- **Hold ohne Ende nicht aufhebbar:** 1.53.0 hat keinen Weg, einen Hold aufzuheben (keine
  schreibende Route). Ein Hold ohne Ende entsteht nur aus einer Datei einer späteren,
  ausführenden Version, etwa nach einem Downgrade. Die Wirkung ist nur Anzeige (Holds
  blockieren keinen Knopf und keinen Schalter). Ausweg: Home Assistant stoppen,
  `.storage/openwrt_router.self_healing` löschen, starten; verloren gehen die Datensätze von
  Self-Healing, seine Einstellungen je Router, Zähler und Wartungsfenster, nicht das Audit-Log
  und nicht der Modulschalter. Entwicklerdoku: `docs/self-healing.md`, Abschnitt 5.1.
- **Audit der Drücke:** alle Drücke teilen sich im Sicherheitsring 100 Plätze. Schaltet eine
  Automation das Gast-WLAN zweimal am Tag, ist der Eintrag, wer „Neustart“ gedrückt hat, nach
  etwa 50 Tagen verdrängt. 1.54.0 gibt den Drücken einen eigenen Modulnamen; Neustart und
  Dienste sollen dann von den WLAN-Schaltungen getrennt oder diese zusammengefasst werden
  (Abschnitt 10.3).

#### Tests

- `tests/test_heal_l1_v1530.py` (26 Tests): Optionstext in drei Dateien (Aussagen,
  keine überholten Versprechen, gleiche Schlüsselbäume, keine doppelten Schlüssel), keine
  Laufzeit-Einbindung von `heal_preflight`, Versionsliste ohne Liste, Lesegrenze des Speichers
  (über der Grenze nie gelesen, an der Grenze und bei unbekannter Größe gelesen, echte Datei).

### Self-Healing, Paket B (Grundlage, noch nicht verdrahtet)

Erster Baustein von Phase 7 „Self-Healing“: Datenmodell mit Zustandsmaschine und Speicher. Für
Benutzer ändert sich nichts: Nichts davon wird geladen, es gibt keinen Router-Aufruf, keine
Route, keine Entität, keine neue unique_id, keine Datei. Entwicklerdoku: `docs/self-healing.md`.

- `heal_model.py`: ein Datensatz je Reparaturversuch mit 17 Zuständen und **einer**
  Übergangstabelle (31 Übergänge, je Übergang die erlaubten Akteure Engine, Administrator,
  Wiederherstellung). Ein Übergang hält Zeitpunkt, Akteur und Grund im Verlauf fest; ein
  unerlaubter wirft einen typisierten Fehler und ändert nichts. Kein Weg führt zweimal in die
  Ausführung. Neustartregel: Eine unterbrochene Ausführung heißt „unbekannt, muss geprüft
  werden“ und wird nie wiederholt; Freigaben verfallen. Schleifenschutz, Router-Sperre,
  Schreibzugriffe von außerhalb der Engine, Einstellungen (Standard: an, jeder Router im
  Modus Observe, Auto-Heal aus, Allowlist leer und höchstens Risiko 1) und Wartungsfenster
  als geprüfte Daten.
- `heal_store.py`: Store `openwrt_router.self_healing` (Version 1.1, private Datei, atomares
  Schreiben). Schritte in die Ausführung werden **vor** dem Handeln geschrieben und
  zurückgelesen, weil HAs Store einen Schreibfehler selbst abfängt. Eine verlorene, neuere
  oder beschädigte Datei startet leer bzw. ohne den kaputten Teil, bleibt als `.bak` liegen
  und pausiert Auto-Heal 24 h für die ganze Flotte. Grenzen: 500 Datensätze, 20 offene je
  Router, 90 Tage für abgeschlossene, 1 MB Datei; verdrängt werden nur abgeschlossene
  Datensätze, nie eine laufende Aktion.
- Nach dem unabhängigen Review von PR #75:
  - Schreiben vor dem Handeln: Schließen und Flush warten auf den laufenden Schritt, und jedes
    Schreiben währenddessen enthält schon den neuen Zustand.
  - Die Felder der Doppelt-Prüfung (Aktion, Parameter, Vorfall, Bauteile, Idempotenz) sind
    nach dem Anlegen eingefroren. Weitere Felder ändern sich nur mit ihrem Übergang;
    „unterbrochen“ setzt nur die Neustartregel.
  - Doppelte: eine offene Aktion je Wurzelvorfall und je Router und Bauteil.
  - Eine Idempotenz-Kennung ohne Datensatz wird abgelehnt.
  - Jede Router-Sperre hat einen eigenen Halter mit eigener Kennung.
  - Ein unbekannter oder eskalierter Ausgang, ein unlesbarer Datensatz oder ein verlorener
    Speicher setzt den Router bzw. die Flotte in Observe (Hold), bis ein Administrator oder
    die Zeit es aufhebt.
  - Wartezeiten laufen auf einer Sicherheitsuhr: während HA läuft, verkürzt eine springende
    Wanduhr sie nie; ein Start von HA kann sie um höchstens 900 s je Start verkürzen
    (Stand nach dem dritten Review, siehe unten).
  - Beim Ausführen gelten Abklingzeit, Versuche in 24 h und offene Schutzschalter.
  - Abgeschlossene Datensätze fallen nur, wenn das die Datei wirklich unter die Grenze bringt.
- Nach dem zweiten Review von PR #75:
  - Sicherheitsuhr: Während HA läuft, zählt nur die monotone Uhr; keine Änderung der Wanduhr
    (vor, zurück, hin und her) verkürzt dann eine Wartezeit. Nach einem Start zählt die Wanduhr
    nur, soweit sie über der höchsten je gesehenen Wanduhrzeit liegt (in der Datei), und
    höchstens 900 s. Verkürzen kann eine Wartezeit damit nur ein Start mit einer Wanduhr über
    dieser Marke, um höchstens 900 s je Start. Vorher lief die Uhr bei einer hin und her
    springenden Wanduhr vielfach schneller als die echte Zeit (30 min Abklingzeit nach rund
    16 s vorbei).
  - Holds nach unbekanntem oder eskaliertem Ausgang setzt jedes Laden aus den Datensätzen neu,
    ohne Ende; ein kaputter Schleifenschutz-Abschnitt macht daraus keinen 24-h-Hold mehr. Hebt
    ein Administrator den Hold auf, wird das am Datensatz vermerkt, und der Hold kommt nicht
    wieder.
  - Ein kaputter Datensatz, dessen Zustand oder Verlauf noch eine Ausführung zeigt, sperrt
    seinen Router (unlesbare Router-Kennung: die Flotte) bis ein Administrator ihn freigibt.
  - Abgeschlossene Datensätze werden 90 Tage ab der Sicherheitszeit ihres Endes aufbewahrt,
    nicht mehr nach ihren Wanduhr-Zeiten; ein erster Start mit falsch vorgehender Wanduhr
    löscht keinen Verlauf mehr. Wartungsfenster fallen erst, wenn Wanduhr und Sicherheitsuhr
    90 Tage über ihrem Ende sind.
  - Der Speicher nimmt nur Datensätze an, wie `RemediationAction.new()` sie anlegt.
- Nach dem dritten Review von PR #75:
  - Sicherheitsuhr: Die Höchstmarke rückt während des Laufs um die gezählte Zeit mit. Echte
    Zeit zählt damit nie doppelt – vorher zählte die Laufzeit nach einem Zurückstellen der
    Wanduhr beim nächsten Start noch einmal (eine Abklingzeit von 30 min war nach rund 15 min
    vorbei). Garantie: während HA läuft, verkürzt keine Änderung der Wanduhr eine Wartezeit; ein
    Start von HA kann sie um höchstens 900 s je Start verkürzen (so viel zählt auch echte
    Ausfallzeit).
  - Der Datensatz hinter einem geltenden Hold wird nie verdrängt und nie nach 90 Tagen entfernt,
    damit der Hold nach einem kaputten Schleifenschutz-Abschnitt wieder entsteht.
  - Eine Sicherheitszeit nahe dem höchsten gültigen Wert führt beim Ausführen zur Ablehnung
    `clock_invalid` statt zu einem Fehler; Holds und Pausen beim Laden enden dort.
  - `release_hold()` ändert nur etwas, wenn wirklich ein Hold aufgehoben wurde.
- `core_models.py`: Kennungspräfix `rem_` für Reparaturdatensätze.

### Self-Healing, Paket C1

Die Engine von Self-Healing läuft, **nur im Modus Observe**: Sie erklärt Vorfälle und hält sie
als Datensatz fest, ändert aber nichts. Kein Router-Aufruf, kein Schreibweg, kein Dienst,
keine Entität, kein Bus-Ereignis, keine neue oder geänderte unique_id, kein zusätzlicher Poll
oder Refresh. Entwicklerdoku: `docs/self-healing.md` (Abschnitte 2.1 und 11).

- **Schalter „Self-Healing für alle Router“** in den Optionen (`self_healing_enabled`). Nach
  dem Update **an**, jeder Router im Modus Observe, Auto-Heal aus, Allowlist leer. Der
  Schalter gilt für die ganze Flotte und wird auf alle Router-Einträge geschrieben; aus heißt:
  keine Engine, kein Speicher, kein Listener, kein Zeitgeber, keine Route.
- `heal_engine.py`: eine Engine je HA-Instanz, gestartet mit dem ersten Router-Eintrag und
  gestoppt mit dem letzten. Sie lädt den Speicher (die Neustartregel zuerst), hört auf die
  Vorfall-Meldungen von Network Intelligence und liest alle 5 Minuten die Sicherheitsuhr.
  Die Meldung ist nur ein Auslöser: Zustand, Router, Art und Ursache liest die Engine aus
  Network Intelligence selbst; über die API gefeuerte Meldungen (`remote`) zählen nicht, eine
  gefälschte Meldung legt nichts an und schließt nichts. Ein von Network Intelligence
  gemeldeter Wurzelvorfall (nur Wurzeln, nach der Beruhigungszeit) auf genau einem geladenen
  (`LOADED`), aktiven Router mit Router-Kennung des Core wird ein Datensatz je Öffnung, der mit
  der Ursache von Network Intelligence (nichts erfunden) bis „vorgeschlagen“ läuft und dort
  stehen bleibt. Ein gelöster, ignorierter oder verschwundener Vorfall schließt ihn mit der
  Zeit der Engine. Gemeldete offene Vorfälle ohne Datensatz (etwa nach einem Neustart) holt
  der Abgleich beim Start und in jedem Takt nach, höchstens 20 je Lauf. Holds und
  Flotten-Pause werden beachtet und angezeigt. Ablehnungen werden gezählt, nie geworfen.
- **Schnittstelle für Paket D** (Entscheidung und Risiko): `HealDecider` mit
  `DecisionContext` und `Proposal`. Bis dahin schlägt der Standard nichts Ausführbares vor
  („zu wenig Hinweise“, Risiko unbewertet). Zeitliche Nähe oder ein einzelner Hinweis führt
  nie zu einer handelnden Empfehlung; ausführbar ist in dieser Version nichts.
- `heal_views.py`: fünf **lesende** Routen unter
  `/api/openwrt_router/enterprise/selfhealing/v1/`: `overview` (Administratoren; andere
  Benutzer nur bei für alle geöffnetem Panel und nur Zähler, die letzte Aktivität auf die
  Minute abgerundet), `actions` mit Filtern und
  Seiten, `actions/{id}` mit Verlauf, `settings`, `plans` (Vorschau, ändert nichts) – diese
  vier nur für Administratoren. Keine schreibende Route.
- Diagnose: neuer Block `self_healing` mit Zählern, Modi, Holds, Flotten-Pause,
  Sicherheitsuhr und Grenzen, ohne Kennungen, Namen oder Adressen.

#### Tests

- Neu: `tests/test_heal_engine_v1530.py` (33 Tests) und `tests/test_heal_views_v1530.py`
  (29 Tests): Auftragstests 1 (Observe, nie ein Schreiben), 31 (Rechte der Routen, keine
  schreibende Route) und 34 (Vorfallkorrelation, mit dem echten Network-Intelligence-Motor),
  null zusätzliche Router-Aufrufe (Aufrufliste zweier Polls gleich), Start und Stopp,
  Neustart mit Datensätzen auf der Platte, Hold und Flotten-Pause, Modul aus, Takt und
  Sicherheitsuhr.
- Neu: `tests/test_heal_c1_review_v1530.py` (52 Tests): die Punkte des Reviews von PR #78
  (gefälschte und kaputte Meldungen, nur `LOADED`-Einträge, Schalter in der Sperre, keine
  Engine ohne Konfigurationsverzeichnis, Optionsfluss ohne `heal_engine`, Nachholen offener
  Vorfälle, gerundete letzte Aktivität) und Tests für vorhandene Schutzmechanismen, die bisher
  keine Mutation entdeckte.
- Der Testlauf scheitert, wenn danach ein Verzeichnis `MagicMock` steht (Hook in
  `tests/conftest.py`); die Engine startet ohne echtes Konfigurationsverzeichnis nicht.
- Angepasst: erwartete Optionsschlüssel (`test_config_flow.py`,
  `test_extended_sensors.py`) und die Reihenfolge der Diagnose-Hüllen
  (`test_tm_diagnostics.py`, Test umbenannt in
  `test_self_healing_wraps_the_time_machine_block_of_the_download`).
- Unverändert grün: der unique_id-Snapshot (`test_unique_ids_snapshot_v1494.py`).

#### Bekannte Grenzen

- Je Router höchstens ein offener Observe-Datensatz; weitere Vorfälle warten in der Engine.
  Die Warteliste geht bei einem Neustart verloren; der Abgleich holt die Vorfälle nach.
- Scheitert das Entladen eines Router-Eintrags, bleibt er wie bei der Time Machine in der
  Engine, sie handelt für ihn aber nicht.
- Vorfälle der ganzen Flotte oder mehrerer Router, Vorfälle unter `notify_min_severity` und
  Vorfälle in der Wartung erzeugen keinen Datensatz.
- Nicht in einer laufenden HA-Instanz und nicht auf Routern geprüft.

### Self-Healing, Paket D (Katalog und Richtlinie, noch nicht verdrahtet)

Zweiter Baustein von Phase 7: der geschlossene Katalog der Aktionen und die Richtlinie, die
über jede Aktion entscheidet. Beides ist reine Logik ohne HA-Import, ohne Router-Aufruf und
ohne Ausführungsweg; nichts ruft sie bisher auf. Für Benutzer ändert sich nichts: keine Route,
keine Entität, keine neue unique_id, keine Datei, keine ACL-Änderung. Entwicklerdoku:
`docs/self-healing.md`, Abschnitte 7, 9 und 10.

- `heal_catalog.py`: acht Aktionen als unveränderliche Daten, je mit Parametern aus einer
  geschlossenen Menge, Router-Aufruf (nur als Name), nötigen Rechten, Grundrisiko, Fakten,
  Prüfungen danach und einer ehrlichen Rollback-Aussage. Bereit sind nur `observe.evaluate`,
  `diag.refresh`, `diag.ha_probes` (lesend) und `service.restart` für dnsmasq und odhcpd
  (Risiko 2, nur mit Freigabe, für das erste Schreib-Release vorgesehen). Funk-Neustart,
  Router-Neustart, Wiederherstellen und Schnittstelle ab/an sind modelliert und gesperrt.
  Aktionen an Clients, Firewall, VLAN, Management-Adresse, Routing, Firmware, `network reload`
  und ein Neustart von `wpad` kommen nie in den Katalog. Ausführbar in diesem Stand ist nur
  `observe.evaluate`, das keinen Router aufruft.
- `heal_policy.py`:
  - Risiko nach Kontext: Rolle, Identität, Security-Erkennung, Wartung, absichtlich
    abgeschalteter Dienst, Management-Weg, Funk-Uplink, Uplink anderer Router, Clients. Regeln
    heben nur an; ein unbekannter Fakt zählt als hohes Risiko.
  - Konfidenzwert 0–100 aus einer festen Regeltabelle (Ursache, Bestätigung, Konfidenz,
    Quellenfamilien, Zielzustand, frühere Versuche, Konfigurationsänderung, Schwere),
    Schwelle 60.
  - Genau eines der fünf Ergebnisse (Nicht unterstützt, Nicht sicher, Zu wenig Hinweise,
    Freigabe nötig, Empfohlen) mit jeder Regel, die gegriffen hat, und deutschem Text.
    Zeitliche Nähe allein führt nie zu einer schreibenden Aktion.
  - Modi und Prüfung vor dem Ausführen: Observe empfiehlt nur. Freigabe ab Risiko 1.
    Auto-Heal nur für Einträge der Allowlist bis Risiko 1, außerhalb der Wartung und mit grünen
    Vorabprüfungen. Risiko 3 erlaubt kein Modus und kein Schalter. Ein gesperrter Router und
    eine pausierte Flotte gelten ab Risiko 1 als Observe.
  - Prüfung einer Allowlist, bevor ein Administrator sie speichert.
  - Schleifenschutz als Entscheidung: Wartezeiten 30 min, dann 60 min, höchstens 24 h. Der
    Schutzschalter öffnet sofort nach jedem nicht gelösten, unbekannten, eskalierten oder
    zurückgerollten Versuch; nach einer sauberen Ablehnung erst ab 1 automatischen bzw.
    2 manuellen. Schließen kann ihn nur ein Administrator. Flotten-Pause 24 h ab 3
    Fehlschlägen in 24 h. Alle Zeiten laufen auf der Sicherheitsuhr.
- Am Speicher aus Paket B ändert sich nur das Zählen der Versuche (siehe unten); ein Test hält
  fest, dass Richtlinie und Speicher Versuche gleich zählen und die Richtlinie nie mehr erlaubt
  als der Speicher.
- Tests: `tests/test_heal_catalog_v1530.py` (86), `tests/test_heal_policy_v1530.py` (141) und
  `tests/test_heal_review_pr77_v1530.py` (108). Bei der Mutationsprüfung ließ jede der 32
  gezielten Lockerungen mindestens einen Test scheitern.

#### Nach dem Review von PR #77

- **Der Gate nimmt keine Entscheidung mehr an.** `gate()` bekommt den `DecisionInput`, prüft
  Aktion und Parameter selbst gegen den Katalog und trifft die Entscheidung selbst; eine
  gefälschte oder mit `dataclasses.replace` veränderte Entscheidung kann nichts freischalten.
  Eine `ValidatedAction` gibt es nur um den Katalogeintrag selbst; Parameter werden genau
  einmal gelesen und eingefroren. Wartung liest der Gate aus demselben Fakt wie `decide()`.
- **Unbekannt heißt nie harmlos:** unbekannter Verlauf der Versuche sperrt jede schreibende
  Aktion (`history_unknown`) und kostet 25 Punkte; unbekannte Schwere zählt wie `info`;
  `held`, `fleet_paused` und `module_enabled` müssen echte Wahrheitswerte sein.
- **Dienst-Neustart:** bleibt Risiko 2 auf dem Gateway, aber Rolle, abhängige Router und die
  Zahl der Router und Clients, die DNS/DHCP des Routers nutzen, sind nötige Fakten; die
  Freigabe zeigt diese Zahlen, und ein Router, dessen DNS/DHCP andere Router bedient, bekommt
  den Regelcode `service_serves_other_routers`. Eine gespeicherte, noch nicht geladene
  Konfiguration des Dienstes sperrt den Neustart (Not Safe), unbekannt heißt Insufficient
  Evidence. Neu ist der Fakt „Ursache außerhalb des Routers“ (Paket F füllt ihn): sicher
  außerhalb sperrt, unbekannt ebenfalls. Rollback-Aussage ehrlicher: lädt die gespeicherte
  Konfiguration, kein Zurücknehmen, manuelle Wiederherstellung, wenn der Dienst nicht
  wiederkommt.
- **Versuchsgrenze als gleitendes Fenster:** höchstens N Versuche in jeder Spanne von 24 h
  (vorher ein festes Fenster, das nach 24 h neu anfing). Eine laufende Abklingzeit wird nie
  verkürzt, ein Versuch ohne festgehaltenen Ausgang zählt nie als Erfolg, und Erfolge setzen
  die Fehlschläge eines Schutzschalters nicht mehr zurück. Speicher
  `openwrt_router.self_healing` jetzt Version 1.2: der Versuchsdatensatz bekommt nur das Feld
  `recent` dazu; eine Datei des bisherigen Stands lädt weiter (ihre Versuche gelten als zum
  letzten Versuch gemacht).
- Kleineres: `diag.refresh` höchstens einmal je 5 Minuten je Router; das Löschen von
  DHCP-Leases (`dhcp.*`) steht nie im Katalog; `PolicyLimits` meldet Fehler als
  `PolicyError`; `limits` muss genau `PolicyLimits` sein; Doppelte werden aus der Prüfung des
  Katalogs abgeleitet.
- Die Auswahl der Aktionen (Fragen Q5–Q7) ist als **vorläufige strenge Voreinstellung**
  beschrieben, nicht als Entscheidung des Eigentümers.
- Mutationsprüfung: die 32 Mutationen des Reviewers (darunter die zehn, die das Review
  überlebt hatten) und 44 eigene an den neuen Regeln lassen jede mindestens einen Test
  scheitern.

### Self-Healing, Paket E

Die Vorabprüfungen (Preflight Safety Engine): was vor jeder schreibenden Aktion geprüft wird
und woher die Fakten dafür kommen. In 1.53.0 läuft nichts davon schreibend; die Prüfungen
sind noch nicht angebunden und sollen später nur zeigen, „was sperren würde“. Für Benutzer
ändert sich nichts: kein Router-Aufruf, keine Route, keine Entität, keine neue unique_id,
keine Datei, keine ACL-Änderung. Entwicklerdoku: `docs/self-healing.md`, Abschnitt 7.1.

- `heal_preflight.py`, reiner Kern: dreizehn Prüfungen in fester Reihenfolge (Router
  erreichbar, Identität eindeutig, Aktion unterstützt, Rechte, keine gleichzeitige Reparatur,
  Wartung, kein gefährlicher Zustand, Management-Weg, Bauteile bekannt, Konfiguration
  erfasst, Sicherung vorhanden, Wiederherstellung geklärt, Freigabe gültig). Jede meldet
  bestanden, gescheitert, unbekannt oder nicht zutreffend, ob sie für die Aktion kritisch ist,
  einen Grund und die gelesenen Fakten. Eine gescheiterte **oder unbekannte** kritische
  Prüfung sperrt.
- Ein Ergebnis gilt nur für Router, Aktion und Parameter und nur 120 s Sicherheitszeit
  (einstellbar 10–300 s); ein Sprung der Wanduhr verlängert es nicht. Ein grünes Ergebnis lässt
  sich nicht von außen bauen oder nachträglich verändern: es nimmt nur Fakten, berechnet Urteil
  und Prüfungen selbst, prüft die Aktion erneut gegen den Katalog und erkennt geänderte Felder.
- Fingerabdruck des Zustands (sha256) über die Fakten, die zählen, ohne Adressen und
  Geheimnisse; eine Freigabe passt nur zum Fingerabdruck, mit dem sie erteilt wurde.
- Sammler: liest nur, was schon im Speicher liegt (letzter Poll, Router Registry,
  Versionsindex, Network Intelligence, Security Center, Diagnose, Self-Healing-Speicher). Jeder
  Fakt trägt Quelle und Alter; fehlende oder veraltete Daten sind „unbekannt“ mit Grund, nie
  geraten.
- Fakten für die Richtlinie (`RiskContext`, `IncidentFacts`) aus derselben Momentaufnahme,
  für das Paket, das Engine und Richtlinie verbindet.
- Heute besteht keine schreibende Aktion die Prüfungen: die Rechte für `rc/init` sind nicht
  geprüft (ohne Root-Anmeldung fehlen sie), `odhcpd` wird nicht gepollt, alles außer
  `service.restart` ist im Katalog gesperrt, eine Sicherung ist ohne Ausführer nicht
  wiederherstellbar, und ob die gespeicherte Konfiguration eines Dienstes schon läuft, ist
  noch nicht bekannt.
- Tests: `tests/test_heal_preflight_v1530.py` (238), darunter die Auftragstests 8, 9, 26 und 27
  und ein Test, dass der Sammler keinen Router-Aufruf macht (aufgezeichnete Aufrufliste von
  `full_router_kit`). Mutationsprüfung: siehe Entwicklerdoku, Abschnitt 17.

#### Nach dem Review von PR #80

- Eine Freigabe zählt nur noch auf einem Datensatz, der freigegeben ist und auf die Ausführung
  wartet; auf einem Vorschlag, einem abgebrochenen oder einem beendeten Datensatz nicht.
- Eine zurückgestellte Uhr (die Uhr steht hinter der höchsten je gesehenen Zeit) lässt keine
  abgelaufene Freigabe wieder gelten und keinen alten Poll frisch aussehen.
- Grenzen, die nachträglich verändert wurden (auch die gemeinsamen Standardwerte), und
  erzwungene Felder „jetzt ausführbar“ / „in diesem Release“ werden als Fälschung erkannt.
  Die Entwicklerdoku sagt jetzt offen, was diese Erkennung nicht kann (sie hat kein Geheimnis)
  und was das anbindende Paket deshalb selbst tun muss.
- Der Sammler bricht nie mehr wegen ungewöhnlicher Daten ab (Wartungsfenster mit Großbuchstaben
  oder Adressform, fehlende Methoden, ein fehlerhafter Topologie-Lauf, Prüfstatus mit
  Leerzeichen); was er nicht lesen kann, ist „unbekannt“ mit Grund.
- Ein Dienst-Neustart besteht Management-Weg und Wiederherstellung nicht mehr ohne Fakten; er
  braucht die Angabe, dass die gespeicherte Konfiguration schon läuft (heute unbekannt, sperrt).
- Nicht zutreffende Prüfungen werden nicht mehr als „bestanden“ gespeichert.
- Flottenweite Security-Vorfälle zählen für jeden Router; neue Router mit DHCP-Lease und ein
  geänderter Vorfall ändern den Fingerabdruck.

#### Nach dem zweiten Review von PR #80

- Ein kleiner Zeitabgleich der Uhr nach hinten (etwa 5 Sekunden per NTP) sperrt nicht mehr
  bis zum nächsten Neustart. Die Prüfung rechnet jetzt mit dem Rückstand der Uhr: ein Poll
  zählt um so viele Sekunden älter, eine Freigabe läuft so viel früher ab. Ein großer Abstand
  sperrt weiter, etwa wenn die Uhr einmal einen Tag vorging und dann korrigiert wurde. Das
  hält auch über einen Neustart an, bis die Zeit, in der Home Assistant aus war, den Abstand
  aufgebraucht hat. Die Entwicklerdoku erklärt das und warum (der Speicher kennt die Zeit des
  Sprungs nicht).
- Ist der Router nicht erreichbar, scheitert für einen Dienst-Neustart auch die
  Wiederherstellungs-Prüfung (vorher „unbekannt“).
- Ein Router-Neustart verlangt wie ein Dienst-Neustart, dass die gespeicherte Konfiguration
  schon läuft (heute unbekannt, sperrt; er bleibt ohnehin gesperrt).
- Die Entwicklerdoku nennt neue Pflichten für das anbindende Paket: Freigaben überleben keinen
  Neustart von Home Assistant; der Fingerabdruck beim Freigeben entsteht mit denselben Eingaben
  wie die letzte Prüfung; die nicht zutreffenden Prüfungen werden mit dem Datensatz gespeichert.

### Self-Healing, Paket F (Playbooks A–G als Daten, noch nicht verdrahtet)

Dritter Baustein der Logik von Phase 7: die sieben Reparatur-Playbooks als versionierte
Daten mit Matcher und Analyse (`heal_playbooks.py`). Reine Logik ohne HA-Import, ohne Uhr
und **ohne Router-Aufruf**; die Engine ruft sie noch nicht auf. Für Benutzer ändert sich
nichts, 1.53.0 bleibt nur Observe. Entwicklerdoku: `docs/self-healing.md`, Abschnitt 8.

- **Register A–G:** je Playbook Version, Rollen, Fähigkeiten, Rechte (aus dem Katalog),
  die echten Vorfallarten von Network Intelligence und ob die Erkennung heute da ist (A, B,
  C, D teilweise, E und G vorhanden, F nicht – mit der jeweils fehlenden Erkennung),
  Risikoklasse aus dem Katalog, Vorabprüfungen (nur die Kennungen aus Paket E), typisierte
  Leseschritte, Prüfproben, Abbruch, Rollback-Aussage des Katalogs, Eskalation, Nie-Regeln.
  Ein fehlerhaftes Register lädt nicht.
- **Matcher:** ein Wurzelvorfall ergibt höchstens ein Playbook, immer gleich; Folgevorfälle,
  unbekannte Wurzel, nur zeitliche Nähe und Flotten-Vorfälle ergeben keins. Eine durch einen
  Vergleich belegte Konfigurationsänderung im betroffenen Bereich führt zu Playbook F.
  Fehlt einem Router eine Fähigkeit (etwa einem Repeater eines anderen Herstellers), ist das
  Playbook „nicht unterstützt“ mit Grund.
- **Analyse:** eingeordnete Ursache, Schritte mit Ergebnis, Empfehlungen, was das System
  nicht tut, und `IncidentFacts` für die Richtlinie samt **„Ursache außerhalb des Routers“**
  (ja, nein oder unbekannt). Vorschlagen kann nur A (`service.restart dnsmasq`) und B
  (`dnsmasq`/`odhcpd`, nur der Dienst, der DHCP vergibt), und nur bei eingeschaltetem, aber
  ausgefallenem oder instabilem Dienst mit Ursache sicher am Router. Alles andere ist eine
  Empfehlung; durch die Richtlinie wird ein Vorschlag höchstens „Freigabe nötig“, ausführbar
  ist in 1.53.0 nichts.
- **Nie-Regeln:** kein Neustart bei Ursache außerhalb; keine Leases löschen, kein Neustart bei
  vollem Adressbereich oder unbekanntem Dienst; kein Funk-Neustart auf einem WLAN-Uplink;
  kein Ab- und Anschalten von Uplink- oder Management-Schnittstellen; kein pauschaler
  Router-Neustart; keine automatische Wiederherstellung und keine automatische Rücksetzung
  kritischer Konfiguration (F liefert nur einen Plan, der nie ausführt); keine
  Client-Aktion. Absichtlich abgeschaltete Dienste (`rc list`) sind keine Störung.
- Deutsche Texte als feste Tabelle im Modul; Texte vom Router landen nie in einem Vorschlag
  oder Text.
- Tests: 130 neue (Auftragstests 10–14 und 34, jede Nie-Regel, Flotte, feindliche Texte,
  3000 Zufallsfälle durch die Richtlinie). Mutationsprüfung: 38 Änderungen, jede lässt
  mindestens einen Test scheitern.
- **Review PR #79 (vor dem Merge, strengere Regeln):**
  - „Ursache auf dem Router“ (False) nur noch ohne genannte Ursache oder mit einer aus einer
    festen Liste je Playbook (`INSIDE_CAUSES`); jede andere von Network Intelligence genannte
    Ursache (von der Wurzel geerbt, am Client, in der Konfiguration) ergibt „außerhalb“ oder
    „unbekannt“. Ein verlorener Upstream (`uplink_down`, `lan_unreachable`,
    `router_unreachable`) zählt bei A und B als außerhalb.
  - A: „außen gesund“ verlangt einen gemessenen Upstream (vorgelagerter Resolver oder
    Internet-Stufe); ein WAN, das nur oben ist, genügt nicht; eine Stufe „degraded“ ist nicht
    gesund.
  - B: kein Neustart, wenn Network Intelligence den Adressbereich als voll nennt
    (`pool_exhausted`), gleich welche Belegung gemessen ist; bei „keine Adresse“ mit
    unbekannter Belegung nur Empfehlung. Der kleinste AP mit absichtlich abgeschalteten
    Diensten ergibt genau „nichts zu reparieren“, auch bei leerer oder unbekannter
    Dienstliste.
  - Ein Vorfall, bei dem außer der Verbindung zur Wurzel nichts beobachtet ist, gilt als
    reine Zeitnähe, gleich welcher Wert übergeben wird: kein Vorschlag.
  - Neustart-Zähler allein sind kein Fehler mehr (nur mit beobachteter Schleife oder
    stehendem Dienst); ein Vorschlag braucht die Fähigkeit `data.services` ausdrücklich.
  - Drift (F) ersetzt ein Playbook nur, wenn die Zeit der Änderung bekannt ist und vor dem
    Vorfall liegt und das ursprüngliche Playbook keinen Hinweis auf eine Ursache außerhalb
    gesehen hat (nicht nur kein gemessenes „außerhalb“); sonst bleibt es beim ursprünglichen
    Playbook, die Änderung ist ein Hinweis. „Ursache auf dem Router“ steht bei keinem
    Playbook neben einem solchen Hinweis. Die Hinweise sind einmal als gemeinsame Menge
    festgelegt (WAN-Leitung, -Schnittstelle, -Adresse, vorgelagerter Router, Uplink-Port,
    Diagnosestufen, vorgelagerter Resolver), die jedes Playbook prüft; dazu die
    dnsmasq-Zeilen „no servers“/„query limit“ bei A (unklar, kein Vorschlag).
  - Kein Neustart-Vorschlag, wenn ein Vergleich eine gespeicherte Änderung im Bereich des
    Dienstes belegt (der Neustart würde sie übernehmen). F sagt „auf dem Router“ nur, wenn
    die genannte Ursache auf einen geänderten Bereich zeigt, und nie bei WAN- oder
    Port-Vorfällen. `match` und `assess` geben bei Drift dasselbe Ergebnis, auch denselben
    Grund („außerhalb gemessen“ oder „nur Hinweis“). F übernimmt die Ausnahmen des
    Playbooks, das es ersetzt.
  - C: keine Empfehlung „Funk von Hand neu starten“, wenn der Management-Weg darüber läuft
    oder das unbekannt ist oder der Funk nicht benannt ist; Texte sagen Unbekanntes als
    unbekannt. D: WAN-Schnittstellen und unbekannte Rollen gelten als kritisch. E sagt nie
    „auf dem Router“ (Leitung oben, Schnittstelle unten kann auch der Anbieter sein).
  - Tests: 320 im Modul (Regressionstests aus den Proben des Reviews; Zufallstest um einen
    Generator nahe am Vorschlag mit den feindlichen Werten des Reviews erweitert, auch für
    WAN und Schnittstelle; die Kennungen der Vorabprüfungen gegen `heal_preflight.py`
    aus Paket E verglichen, kein Unterschied).
    Mutationsprüfung auf grünem Stand: 79 Änderungen, 77 lassen einen Test scheitern; zwei
    (zweite Prüfung beim Bauen des Vorschlags, Gegenprüfung in `assess`) sind Absicherung in
    der Tiefe, die kein Test erreicht.

### Self-Healing, Paket X (Policy an Engine)

Die Engine aus Paket C1 entscheidet jetzt mit der Richtlinie aus Paket D. Weiterhin nur
Observe: nichts geht über PROPOSED hinaus, nichts ist ausführbar, kein Router-Aufruf, kein
Ausführungsweg. Keine neue Entität, keine neue unique_id, keine ACL-Änderung. Entwicklerdoku:
`docs/self-healing.md`, Abschnitte 2.1, 9 und 10.

- **Entscheidung über `heal_policy.gate`:** der laufende Engine-Entscheider ist
  `PolicyDecider`. Er baut aus dem Kontext der Engine einen `DecisionInput` und fragt den Gate;
  der Datensatz trägt die Entscheidung des Gates über seine eigene Aktion `observe.evaluate`
  (Ergebnis, Risiko, Wert, Regeln). Scheitert die Richtlinie, bleibt es bei der
  Observe-Empfehlung, und der Fehler wird gezählt.
- **Fakten:** gefüllt wird nur, was die Engine selbst kennt (Router-Identität und Rolle,
  Sperre des Routers, Flotten-Pause, Wartung, ob der Vorfall Wurzel ist, Versuche, Schutzschalter,
  Allowlist, Sicherheitsuhr). Alles andere bleibt unbekannt und zählt damit als hohes Risiko
  bzw. zu wenig Hinweise. Für Paket E und F gibt es die Schnittstelle `HealFactsProvider`; die
  Voreinstellung liefert nichts, und Fakten der Engine gehen immer vor.
- **Modus:** Engine, Panel-Schnittstelle und Diagnose zeigen den Modus der Richtlinie; ein
  gehaltener Router und eine pausierte Flotte zeigen Observe.
- **Sperre aus C1:** schreibende Aktionen und Risiko 1 bleiben gesperrt; nur eine lesende
  Empfehlung mit Risiko 0 ohne geplante Änderung kommt durch.
- **Erklärung:** `plans` zeigt je Vorschlag Aktion, geplante Änderungen und die Erklärung der
  Entscheidung (Wertzeilen, Regeln, Codes, deutsche Texte, bekannte und unbekannte Fakten).
  Die Erklärung wird nicht gespeichert; `executable_now` ist darin immer falsch.
- **Speicher:** der Schritt nach EXECUTING lehnt während einer Flotten-Pause ab
  (`fleet_paused`), in derselben Reihenfolge wie `loop_verdict`.
- **Review-Punkte a–k:**
  - a: ein gelöster oder ignorierter Vorfall bekommt nie einen Datensatz.
  - b: wiederholte Ereignisse zu einem schon erfassten Vorfall zählen nicht als Doppelte;
    ein Doppeltes, das erst der Speicher erkennt, zählt höchstens einmal je Öffnung.
    Ereignisse mit einer Vorfall-Nummer, die Network Intelligence nicht kennt, zählen je Nummer
    nur einmal (`incidents_seen`, `skipped_unknown_incident`), solange die Nummer unter den
    letzten 1000 unbekannten ist; danach fällt sie heraus und zählt beim nächsten Mal wieder.
    Erfundene Nummern treiben die Zähler also um eins je Nummer und Fenster, nicht je
    Ereignis. Jedes Ereignis zu einem
    bekannten Vorfall zählt weiter in `incidents_seen`, jedes fehlerhafte in
    `skipped_bad_event`.
  - c: zurückgestellte Vorfälle werden nicht bei jedem Takt neu gebaut; der Merkzettel ist
    begrenzt.
  - d: eine nach einem Neustart von Network Intelligence wiederverwendete Vorfall-Nummer ist
    ein neuer Vorfall (späteres `first_seen`, andere Art oder anderer Router); der alte
    Datensatz wird als verschwunden geschlossen (`incident_gone`), der neue bekommt einen
    eigenen.
  - e: ein übrig gebliebener `MagicMock`-Ordner macht den Testlauf rot und steht in der
    Zusammenfassung.
  - f: der Optionstext sagt in einfachen Worten, was das Modul tut.
  - g: der Gate prüft seine eingefrorenen Eingaben neu und nimmt die Aktion aus seiner eigenen
    Entscheidung.
  - h: ein Versuch über der Grenze behält eine Abklingzeit mindestens so lang wie vorher.
  - i: eine unbekannte letzte Ausführung sperrt eine schreibende Aktion (`interval_unknown`).
  - j: Tests für die drei Mutationen, die das Review überlebt hatten.
  - k: `ATTEMPT_WINDOW_S` steht nur noch im Modell.
- Tests: `tests/test_heal_x_policy_v1530.py` (62), `tests/test_heal_x_engine_v1530.py`
  (113) und `tests/test_heal_x_misc_v1530.py` (2).

#### Nach dem Review von PR #81

- **Eine Faktenquelle kann keinen Datensatz mehr verändern.** Entscheider und Faktenquelle
  bekommen je eine tiefe Kopie des Kontexts (Datensatz, Ursache, Hold, Allowlist, Versuche und
  Schutzschalter neu aus ihrer JSON-Form gebaut). Vorher war die Kopie flach, und über
  `object.__setattr__` ließ sich ein gespeicherter Datensatz bis EXECUTING schieben. Dahinter
  prüft die Engine den Datensatz nach jeder Entscheidung: hat er sich geändert, wird nichts
  angewandt, er wird wiederhergestellt und der Fall gezählt (`decision_tampered`).
- **Unbekannte Wartung bleibt unbekannt:** scheitert die Abfrage bei Network Intelligence oder
  kommt kein echter Wahrheitswert zurück, gilt die Wartung als unbekannt, nicht als „nicht in
  Wartung“.
- **Der Datensatz trägt nur die Entscheidung über seine eigene Aktion.** Der Kandidat einer
  Faktenquelle (etwa `service.restart`) erscheint nur in der Erklärung von `plans`, als
  Kandidat gekennzeichnet, nie als Ergebnis, Risiko, Playbook oder geplante Änderung des
  Datensatzes. Ein späteres Paket muss einen Kandidaten zu einem eigenen Datensatz machen,
  damit eine Freigabe die wirklich laufende Aktion bindet.
- **Derselbe Vorfall** heißt jetzt auch gleiche Art und gleicher Router; ein späteres
  `first_seen` ist schon ab einer Sekunde ein anderer Vorfall (Network Intelligence verschiebt
  die Zeit nur zurück).
- **Schwere** kommt aus dem Vorfall von Network Intelligence, **gleichzeitige Reparatur** aus
  dem Speicher (Reparatursperre oder ein anderer Datensatz in Ausführung); beides kann eine
  Faktenquelle nicht mehr setzen. `diag_enabled` bleibt bei der Faktenquelle (kein
  Eintragsschalter).
- Unbekanntes der Engine schlägt jede Behauptung einer Faktenquelle (Rolle, Identität,
  Schutzschalter, Wurzel, Quellenfamilien, Ursachenstatus); Tests halten das jetzt fest, ebenso
  die Größen der Merklisten und der Erklärung als feste Zahlen.
- Mutationsprüfung auf grünem Stand: die 61 Mutationen des Reviewers (an den geänderten
  Stellen sinngleich übertragen, E24 durch E24b ersetzt) und 21 neue an den Änderungen dieses
  Reviews. Im ersten Lauf überlebten 6, darunter keine der vom Review geforderten. Vier
  bekamen eigene Tests. Einer bleibt, weil er nichts ändert: der Vorab-Check des Slots greift
  schon vorher. Die Ablehnung des Gates (P05) hielten wir für gleichwertig; das stimmte nicht
  (siehe unten).

#### Nach dem zweiten Review von PR #81

- **Hold und Allowlist sind vor einer Faktenquelle sicher.** Die tiefen Kopien von Hold und
  Allowlist hatten keinen Test; eine geteilte Kopie hätte einer Quelle erlaubt, einen Hold zu
  beenden oder die gespeicherte Allowlist auf `service.restart` mit Risiko 3 umzuschreiben.
  Jetzt prüft ein Test das, und die Engine vergleicht nach jeder Entscheidung außer dem
  Datensatz auch alle Holds und die Einstellungen; hat sich etwas geändert, wird nichts
  angewandt, alles wird zurückgesetzt und gezählt (`decision_tampered`). Der Datensatz kommt
  auch zurück, wenn er durch ein anderes Objekt ersetzt oder entfernt wurde, und ein Fehler
  beim Vergleich zählt als Änderung (drittes Review). Das gilt bewusst
  für jedes Schreiben in den Speicher während einer Entscheidung, auch ein rechtmäßiges:
  Entscheider und Faktenquellen schreiben nie in den Speicher.
- **Ablehnung des Gates:** ohne die Prüfung der Ablehnung bliebe die Erlaubnis gleich
  (`none`), aber der Grund wäre ein anderer (`param_missing` statt `param_unknown` oder
  `param_value_invalid`). Ein Test hält den Grund jetzt fest.
- **Kandidat:** die Erklärung zeigt nur noch die vom Katalog geprüften Parameter
  (`candidate.policy.params`), nicht mehr die rohen der Faktenquelle.
- **Bekannte Kosten:** die Route `plans` braucht mit der Richtlinie rund 1 ms je Plan (3- bis
  4-mal so lang wie vorher, linear); die Prüfung nach einer Entscheidung rund 0,4 ms bei 10
  Routern und 3 ms bei 100 (linear mit Einstellungen und Holds); keine Änderung.
- Mutationsprüfung auf grünem Stand: 93 Mutationen, 90 scheitern (darunter die geteilten
  Kopien von Hold, Ursache und Allowlist und die Ablehnung des Gates). Drei bleiben, weil sie
  nichts ändern (der Vorab-Check des Slots, ein Playbook, das die Entscheidung nicht liest,
  ein zusätzliches Speichern nach dem Zurücksetzen).

### Self-Healing, Paket G (Anbindung Configuration Manager, noch nicht verdrahtet)

Self-Healing liest jetzt, was der Configuration Manager über die Konfiguration weiß
(`heal_config_link.py`). Nur lesen: **kein Router-Aufruf**, kein Wiederherstellen, kein
Probelauf, kein Audit-Eintrag. Geschrieben wird nur in einem Fall, und das tut der Core selbst:
ist ein gespeichertes Artefakt beschädigt oder gelöscht, markiert sein Versionsspeicher die
Version beim Vergleich als `corrupt` bzw. `missing`, speichert den Index einmal und feuert ein Ereignis
`configuration.integrity_failed`, einmal je beschädigter Version und ohne Router-Aufruf (die
erste Fassung dieses Eintrags sagte „nichts wird geschrieben“; das war falsch). Die Engine ruft es noch nicht auf
(die Anbindung an die Faktenquelle `HealFactsProvider` beschreibt die Doku). Für Benutzer
ändert sich nichts, 1.53.0 bleibt nur Observe. Entwicklerdoku: `docs/self-healing.md`,
Abschnitt 7.2.

- **Quelle:** der Versionsindex des Core im Speicher und der Vergleich zweier
  **gespeicherter** Versionen (`async_compare` mit zwei Sicherungsverweisen, als Modul
  `self_healing`). Die Live-Drift-Prüfung und der Probelauf des Wiederherstellens lesen den
  Router und werden deshalb nicht benutzt.
- **Zeitfenster von 24 h** (feste Konstante `CONFIG_CHANGE_WINDOW_S = 86400`): aus den
  Zeitpunkten, an denen jede Version gesehen wurde (angelegt und bei einer Wiederholung wieder
  gesehen), wird die neueste Version **strikt vor** dem Beginn des Vorfalls mit der neuesten
  bei oder vor dem Beginn des Fensters verglichen. Der Vergleich zeigt so **alle** Änderungen im
  Fenster; eine frühere Änderung im Bereich des Vorfalls wird nicht mehr von einer späteren
  anderswo verdeckt. Eine Änderung, die älter ist als das Fenster, ist keine Drift dieses
  Vorfalls. **Ein bekanntes „keine Änderung“ gibt es nie:** der Speicher kann es nicht belegen
  (eine Änderung kann noch nicht gesichert sein, ein A→B→A ohne gespeichertes B, ein neuer
  Inhalt genau zum Beginn gesichert). `diff_proven` ist daher nur „ja“ oder unbekannt, nie
  „nein“; zeigt der Speicher keine Änderung, ist der Grund `no_change_seen`. Neue Gründe:
  `window_base_missing` (keine Version vor dem Fenster), `change_too_old`, `no_change_seen`,
  `changed_and_reverted` (im Fenster geändert und zurückgenommen, nur erkannt, wenn die
  Zwischenversion gespeichert ist), `change_may_predate_window` (die erste Änderung kann vor
  dem Fenster liegen).
- **Ehrlicher Hinweis:** mit einer Sicherung am Tag ist eine Änderung fast nie belegbar (das
  Review hat 0 von 24 Anfangsstunden gemessen). Playbook F ist damit nahezu wirkungslos, bis
  öfter gesichert wird oder bei erkannter Drift eine Sicherung entsteht; für 1.53.0 akzeptiert.
  Zwei verschiedene Inhalte mit derselben Zeit sind auch auf der Seite der Basis
  `ambiguous_order`. Bekannte Grenze: ein Bereich, der im Fenster geändert und vor dessen Ende
  zurückgesetzt wurde, während sich ein anderer dauerhaft änderte, ist nicht sichtbar.
- **Playbook F** bekommt echte Fakten: belegte Änderung, geänderte Bereiche, Risiko, Zeit der
  Änderung und die Sicherung, die ein Wiederherstellen benutzen würde (bevorzugt das neueste
  vollständige Archiv mit dem alten Inhalt). Der Plan nennt jetzt auch alle geänderten
  Bereiche (`changed_areas`) und sagt `restore_executable: false`; er wird bei jeder Änderung
  neu geprüft und führt nie aus (Auftragstests 14, 18, 19).
- **Unbekannt bleibt unbekannt, mit Grund:** ein abgeschnittener Vergleich, ein nicht
  vergleichbares Geheimnis, eine Konfiguration, die nur auf einer Seite vorliegt (eigener
  neutraler Grund `config_one_sided`), ein Bereich ohne Zuordnung, ein fehlgeschlagener
  Vergleich, ein nicht geladener Index. „Keine Sicherung im Speicher“ ist ein bekanntes Nein,
  ein nicht lesbarer Index ist unbekannt, ebenso Einträge, von denen keiner lesbar ist
  (`source_error`).
- **Vorabprüfungen:** die Sicherungsfakten stimmen auf einem sauberen Speicher mit denen des
  Sammlers aus Paket E überein. Auf einem seltsamen Speicher weichen sie mit Absicht ab
  (doppelte Kennung, Version eines anderen Routers, Zeit außerhalb des gültigen Bereichs,
  keiner der Einträge lesbar, ein Speicher, der `None` antwortet); ein Test hält jede
  Abweichung fest. `service_config_unapplied` bleibt immer unbekannt
  (`running_config_not_tracked`): der Configuration Manager kennt nur die gespeicherte
  Konfiguration, nicht die laufende. Ein Dienst-Neustart bleibt dadurch gesperrt.
- **Richtlinie:** `config_change_24h` ist nur „ja“, wenn ein Vergleich eine Änderung im
  Bereich in den letzten 24 h belegt (dieselbe Fensterlogik), sonst unbekannt, nie „nein“.
- **Für das Paket, das den Adapter verdrahtet:** zehn Pflichtregeln in der Doku (Abschnitt
  7.2), u. a. dasselbe `before` für das async Lesen und den synchronen Aufruf (bei
  `async_read_stored_diff` jetzt Pflicht), `before` = Beginn − 0,001 s bei einem auf
  Millisekunden gerundeten Wert, Zwischenspeichern je (Router, `base_id`, `other_id`) und je
  Änderung des Versionsindex (etwa 9 µs je Version), und: aus diesem Modul gibt es kein
  bekanntes Nein, `None` ist nie eine Erlaubnis.
- **Tests:** `tests/test_heal_config_link_v1530.py` (129 Tests), darunter ein Zufallstest
  mit 8000 Verläufen gegen die echten Änderungszeiten (auch „keine Änderung gesehen“: 442 von
  1548 solchen Läufen hatten in Wahrheit eine Änderung), ein Test, dass keine Eingabe
  `diff_proven = false` ergibt, ein Test mit dem echten Core, der **null Router-Aufrufe**
  nachweist, und einer über einem beschädigten und einem gelöschten Artefakt (genau ein
  Speichern des Index und ein Ereignis, beim zweiten Lesen nichts). Mutationsprüfung auf
  grünem Stand: 115 Mutationen (je eine für jede in den beiden Reviews geänderte Regel, auch
  die, die `no_change_seen` wieder zu „nein“ macht), alle scheitern.

### Self-Healing, Paket H

Die Prüfung nach einer Reparatur (`heal_verify.py`): Sie entscheidet aus gemessenen Fakten
vor und nach einer Aktion, ob es besser wurde. Reine Logik ohne HA-Import, ohne Uhr und
**ohne Router-Aufruf**; die Engine ruft sie noch nicht auf, Modell und Speicher sind
unverändert. Für Benutzer ändert sich nichts, 1.53.0 bleibt nur Observe. Entwicklerdoku:
`docs/self-healing.md`, Abschnitt 7.3.

- **Fünf Klassen** (die des Modells): behoben, teilweise, nicht behoben, unbekannt, neue
  Störung. **Unbekannt ist nie Erfolg:** fehlt ein Fakt oder ist er veraltet, ist das
  Ergebnis „unbekannt“. **Jede gemessene Verschlechterung gewinnt** („neue Störung“, zur
  Eskalation markiert): Verwaltungsweg verloren, mehr Clients weg als erlaubt (30 %,
  mindestens 2), ein Dienst oder eine Schnittstelle aus, WAN verloren, weniger
  AP-Schnittstellen, mehr abhängige Router gestört, ein neuer Vorfall, ein ungeplanter
  Neustart des Routers.
- **„Behoben“** nur, wenn Network Intelligence den Vorfall nach dem Start gemessen gelöst hat
  (`quiet` nur mit Log-Abdeckung), die Wirkung der Aktion gesehen ist (beim Dienst-Neustart
  eine neue PID; Funk-Neustart, Schnittstelle ab/an und Wiederherstellen sind nicht messbar
  und werden deshalb nie „behoben“) und nichts schlechter oder unbekannt ist.
- **„Von selbst behoben“:** ohne ausgeführtes Schreiben (lesende Aktion, kein Aufruf,
  abgelehnt) wird nie eine Aktion gutgeschrieben; in 1.53.0 ist das das einzige gute Ergebnis.
  Ein Aufruf mit unklarem Ausgang wird nie gutgeschrieben.
- **Zeit auf der Sicherheitsuhr:** Wartezeit 600 s, Höchstwartezeit 3600 s; Momentaufnahme
  davor höchstens 300 s, danach höchstens 180 s alt. Ein Sprung der Wanduhr ändert das nicht.
- **Bindung:** das Ergebnis ist an Aktion, Typ, Parameter und beide Momentaufnahmen gebunden;
  eine spätere Änderung wird erkannt. Eine in sich stimmige Fälschung aller Felder wird nicht
  erkannt (wie bei den Vorabprüfungen, dokumentiert).
- **Keine Namen im Ergebnis:** nur Kennungen, Codes und Zähler.
- **Sammler** für die Momentaufnahme nur aus dem Speicher (letzter Poll, Network
  Intelligence); wirft nie, nennt für jedes Unbekannte einen Grund.
- Tests: 253 neue (Auftragstests 15, 16, 17, 21, 23; jede Klasse; unbekannt bei jedem
  Kriterium; jeder Wächter; alle Zeitgrenzen; 10 000 Zufallsfälle gegen ein eigenes Orakel;
  null Router-Aufrufe mit dem echten api und Coordinator). Mutationsprüfung: 78 Lockerungen;
  77 lassen einen Test scheitern, eine ist gleichwertig.
- **Für ein späteres Paket (I/C2):** das Modell hat keine Felder für Zuordnung, Endgültigkeit,
  Eskalation, Bindung, die Sicherheitszeiten und die Momentaufnahme davor; der Ablauf der
  Anbindung steht in Abschnitt 7.3.
- **Nach dem Review von PR #83** (strenger, nichts davon kann einen Erfolg erzeugen):
  - **Alter jedes Fakts:** ein Fakt zählt nur mit bekanntem Alter und passender Messzeit (davor
    in den 300 s vor dem Start, danach erst nach der Wartezeit); eine frische Momentaufnahme
    alter Daten ist unbekannt. Dienste, die der Coordinator nach einem Lesefehler aus dem
    letzten Poll weiterreicht, gelten als unbekannt.
  - **Eine unlesbare Zeile macht den ganzen Fakt unbekannt**, nie wird sie übersprungen.
    Schnittstellennamen wie `IoT` oder `4g` werden gelesen.
  - **Haltezeit:** eine Lösung zählt erst, wenn sie 300 s gehalten hat.
  - **Wanduhrsprung** zwischen den Momentaufnahmen: das Lösungsalter zählt dann nicht.
  - **Clients:** von einer Zahl über 0 auf 0 ist immer schlechter, unter 7 Clients schon ein
    Verlust von mehr als 1; dieselbe Regel je Funkschnittstelle (neuer Wächter).
  - **Früher Verlust:** ein frisch gemessener Verlust des Verwaltungswegs oder des WAN ist
    sofort „neue Störung“, ohne die 600 s Wartezeit.
  - Ein Wächter, der vorher und nachher schlecht ist (Verwaltungsweg, WAN, abhängige Router,
    andere Vorfälle), verhindert „behoben“; quittierte Vorfälle zählen als offen.
  - Eine schreibende Aktion ohne Aufrufergebnis wird abgelehnt; abgeleitete Felder werden mit
    genauem Typ geprüft.
  - `planned_end` gibt den Zielzustand nach `verdict_key` (nur `repaired_by_action` wird
    RESOLVED), geprüft gegen die echte Übergangstabelle.
  - Tests: 424 (vorher 253); 32 000 Zufallsfälle gegen ein eigenes Orakel für jede der acht
    Aktionen. Mutationsprüfung: die acht Überlebenden des Reviewers und je eine neue Mutation
    pro geänderter Regel scheitern; zwei gleichwertige sind in Abschnitt 17 begründet.
- **Nach dem zweiten Review von PR #83** (Fehlalarme; ein Fehlalarm zählt nie als
  Fehlschlag, ein falscher Erfolg bleibt unmöglich, im Zweifel „nicht zu sagen“):
  - **Clients:** ohne ausgeführtes Schreiben sind beide Client-Wächter nur Auskunft (nie neue
    Störung, nie Eskalation, sie verhindern „von selbst behoben“ nicht). Nach einem Schreiben
    zählt der Funkwächter nur, wenn auch die Gesamtzahl über ihre Toleranz fiel (ein Wechsel
    von 2,4 auf 5 GHz oder eine umbenannte AP-Schnittstelle ist kein Verlust); eine fehlende
    Schnittstelle ist dann unbekannt. Auf 0 ist erst ab 3 Clients schlechter, 1 oder 2 auf 0
    ist „nicht zu sagen“.
  - **Früher Verlust:** zählt erst nach 120 s Dauer, belegt im Gedächtnis (ein einzelner
    fehlgeschlagener Poll ist unbekannt), und nicht im angekündigten Ausfall der ausgeführten
    Aktion (`est_outage_s` aus dem Katalog + 120 s). Neuer Fakt `wan_down_s`; der Sammler
    kennt ihn noch nicht (unbekannt), ein früher WAN-Verlust wird deshalb noch nicht erkannt.
  - **Andere Vorfälle und abhängige Router:** nur neue oder in der Stufe gestiegene Vorfälle
    und mehr gestörte Router zählen; gleich gebliebene sind gehalten, verschwundene besser.
    Eine richtige Reparatur neben einer fremden, offenen Störung ist „durch die Aktion
    behoben“.
  - **Lesende Aktionen** zählen nie für den Schutzschalter; sie enden RESOLVED ohne
    Gutschrift (der einzige Endzustand ohne Fehlschlag) oder ESCALATED mit Hold. Ein
    abgelehnter Aufruf einer schreibenden Aktion bleibt ein Fehlschlag.
  - **Speicherform:** `VerifySnapshot.to_storable()` / `from_storable()` ersetzt Namen
    außerhalb der festen Katalogmengen durch einen festen, schlüssellosen Hash; nur diese Form
    wird gespeichert, das wiederhergestellte Paar gibt dasselbe Ergebnis.
  - **Späte Lösung:** eine Lösung aus den letzten 300 s vor der Höchstwartezeit verlängert
    die Wartezeit einmal, höchstens um 480 s.
  - Doku der Anbindung: Prüfung in jedem Takt ab dem Aufrufende, Ergebnisse vor der
    Wartezeit nicht endgültig (außer einem frühen Verlust), Sicherheits- und Wandzeit aus
    derselben Beobachtung; die Grenze beim Lesefehler der AP-Schnittstellen.
  - **Gleiche Form im Vergleich:** die Prüfung vergleicht beide Momentaufnahmen gehasht; eine
    gespeicherte Momentaufnahme davor und eine frisch gebaute danach lasen sich sonst als
    verlorener Dienst (falscher Alarm, beim Test der Speicherform gefunden).
  - Tests: 465 (vorher 424); das Orakel ist aus den Regeln neu geschrieben, mit den 18
    Fehlalarmen des Reviews als feste Fälle, und hält „unbekannt oder veraltet ist nie
    behoben“ und „ohne ausgeführtes Schreiben ist nichts ein Fehlschlag der Reparatur,
    Client-Änderungen eskalieren nie“. Mutationsprüfung: 158 Mutationen, 155 scheitern; von
    den drei Überlebenden ist eine gleichwertig, die zwei anderen bekamen je einen Test.
- **Nach dem dritten Review von PR #83:** ein WAN-Ausfall, von dem das Gedächtnis weiß, dass
  er kürzer als 120 s ist, ist auch nach der Wartezeit „nicht zu sagen“ statt „neue Störung“
  (kein Fehlschlag, kein Hold); ohne bekanntes `wan_down_s` bleibt es wie bisher. Tests: 471
  (vorher 465).

### Self-Healing, Paket J (Tab „Self-Healing Center“, nur lesend)

Unter Enterprise gibt es den Tab **„Self-Healing“** (nach Netzwerkdiagnose). Er zeigt nur an,
was Self-Healing beobachtet, und hat **keinen Knopf, der etwas ändert**: kein Freigeben,
Ausführen, Aufheben, Pausieren, kein Moduswechsel. Er stellt nur GET-Anfragen an die fünf
lesenden Routen (`overview`, `actions`, `actions/{id}`, `plans`, `settings`). Kein
Router-Aufruf, keine neue Route, keine Entität, keine geänderte unique_id; im Backend ändert
sich nichts. Entwicklerdoku: `docs/self-healing.md`, Abschnitt 13.

- **Oben, in jedem Zustand:** „Nur beobachten – diese Version ändert nie etwas an einem
  Router.“
- **Übersicht** (Zahlen je Zustand, letzte Aktivität, wartende Vorfälle, „Automatischer
  Rollback: auf dieser Plattform nicht verfügbar“), **Router und Modus** (eingestellter und
  geltender Modus, Sperren und Flotten-Pause mit Grund), **Datensätze** mit Filter und je
  Datensatz Verlauf, Erklärung, Kandidat mit dem Etikett „Kandidat – nicht ausgeführt“, „Was
  würde blockieren“ und Zähler, **Einstellungen** nur zur Anzeige.
- **Wahr oder unbekannt:** Fehlt ein Wert, steht „unbekannt“ mit Grund, nie 0 oder grün. Die
  Kachel „Blockierte riskante Aktionen“ steht auf „unbekannt“, weil keine Route diese Zahl
  liefert. Ein fehlgeschlagener Abruf zeigt einen Fehler, „noch nichts beobachtet“ einen
  eigenen Zustand (nur bei 0 Datensätzen und leerer Liste), ein ausgeschaltetes Modul den
  Kasten „ausgeschaltet“.
- **Nie ein ruhiger Zustand aus einer kaputten, unvollständigen oder alten Antwort:** Eine
  Antwort ohne JSON oder in falscher Form ist ein Fehler („nicht lesbar“); unlesbare Zeilen
  werden gezählt, eine Gesamtzahl, die nicht zu den Zeilen passt, wird genannt. Nach einem
  gescheiterten Aktualisieren sind die alten Werte gestrichelt gerahmt und als „Veraltet“ mit
  ihrem Stand markiert. Ein fehlender Schlüssel heißt „unbekannt“, nur ein ausdrückliches
  `null` „keine“; ohne Plan steht „kein Plan in der Antwort“ statt „kein Kandidat“. Unbekannte
  Status- und Zustandscodes stehen roh mit Zahl da; jeder Modus außer Beobachten trägt „In
  dieser Version wird trotzdem nichts ausgeführt.“
- **Abruf mit Abbruch:** ein Ladevorgang zur Zeit, ein neuer bricht den alten ab, Verlassen des
  Tabs bricht ab; jede Anfrage endet nach 30 s.
- **Nicht-Administratoren** sehen nur die Zahlen (wie die Route sie liefert, solange das Panel
  für alle offen ist), sonst „Nur für Administratoren“.
- **Deutsch:** alle Gründe aus einer Tabelle im Frontend; ein unbekannter Code wird roh
  gezeigt. Router heißen wie in den anderen Tabs „Router xxxxxx“.
- **Abruf** beim Öffnen und danach höchstens alle 60 s, nur solange die Seite sichtbar und der
  Tab offen ist. Schmale Ansicht bis 360 px ohne seitliches Scrollen, Bedienelemente 40 px.
- `_PANEL_VERSION` `20261127-selfhealing1`; das Bundle ist neu gebaut.
- **Tests:** 84 Frontend-Tests in `src/enterprise/selfhealing/` (Logik, Client, Ladevorgang,
  Darstellung, schmale Ansicht, gebautes Bundle) auf echten Antworten der Routen; `tests/test_sh_panel_fixture_v1530.py`
  erzeugt diese Antworten aus den fünf Routen und vergleicht sie mit `shFixture.json`.
  `tests/test_tm_panel_texts_v1520.py` hält jetzt sieben Tabs fest; Self-Healing ist
  ausdrücklich kein Sprungziel der Time Machine. Darunter: jede Anfrage ist GET ohne Rumpf,
  keine Datei des Tabs nennt eine schreibende Methode oder einen schreibenden Pfad, keine
  Ansicht hat ein anderes anklickbares Element als Aktualisieren, Details, Erneut versuchen und
  die Filter, die mitgenutzten Module nennen keinen Netzaufruf, und das gebaute Bundle hat
  keine schreibende Methode mehr als `main`; die Grundtabelle stimmt Text für Text mit `heal_policy.REASON_TEXT_DE`, und jeder
  Blocker-, Verlaufs-, Hold- und Pausengrund aus `heal_engine.py`, `heal_model.py`,
  `heal_store.py` und `heal_policy.py` hat einen deutschen Text.

### Self-Healing, Paket K2 (Knöpfe und Schalter: Sperre und Audit)

Entscheidung des Eigentümers zu Q4: **„Sperre und Audit“**. Die vorhandenen Knöpfe und Schalter,
die einen Dienst neu starten, starten oder stoppen, das WLAN neu laden oder schalten oder den
Router neu starten, beachten jetzt die Router-Sperre von Self-Healing und schreiben je Druck
einen Audit-Eintrag. Sonst arbeiten sie genau wie vorher: **dieselben Router-Aufrufe in derselben
Reihenfolge**, kein zusätzlicher Aufruf, keine geänderte unique_id, kein geänderter Name, keine
geänderte Verfügbarkeit. Neu ist nur der Audit-Eintrag (auch bei ausgeschaltetem Self-Healing,
sobald der Core läuft). Neu: `heal_guard.py`; geändert: `button.py`, `switch.py`, die
Übersetzungen. Entwicklerdoku: `docs/self-healing.md`, Abschnitt 10.3.

- **Betroffen:** Knopf „WLAN neu laden“, Knopf „Neustart“, die Knöpfe „Restart: <Dienst>“, die
  Schalter „Service: <Dienst>“ (dnsmasq, dropbear, firewall, network, uhttpd, wpad, soweit auf
  dem Router vorhanden) und die WLAN-Schalter je SSID. Nicht betroffen: der Wartungsschalter
  und „Nach Updates suchen“; dieser lädt nur die Paketlisten neu, ändert keinen Dienst, keine
  Konfiguration und kein WLAN, hat schon eine eigene Sperre und darf bis 180 s laufen, so
  lange soll er Self-Healing nicht aussperren.
- **Abgelehnt, solange eine Reparatur läuft:** hält eine Aktion der Self-Healing-Engine die
  Sperre des Routers, wird der Druck mit einer übersetzten Fehlermeldung abgelehnt („Auf diesem
  Router läuft gerade eine Self-Healing-Reparatur …“); der Router wird nicht aufgerufen. **In
  1.53.0 führt die Engine nie aus, dieser Fall tritt im Betrieb also noch nicht ein.** Eine
  Reparatur, die ein HA-Neustart unterbrochen hat, sperrt nicht: der Druck läuft, auch der
  Neustart des Routers, und der Audit-Eintrag vermerkt `interrupted_repair`.
- **Hold blockiert nicht:** ein Router, der nach einem unklaren Ausgang auf einen Administrator
  wartet, bleibt bedienbar; der Audit-Eintrag vermerkt den Hold.
- **Sperre für die Dauer des Drucks:** sonst hält der Druck die Router-Sperre, solange er läuft
  (gleichzeitige Drücke teilen sich eine), damit Self-Healing nicht mittendrin beginnt; sie wird
  bei jedem Ausgang freigegeben, auch bei Fehler, Zeitüberschreitung und Abbruch. Scheitert die
  Freigabe zweimal, nimmt der Wächter seine eigene Sperre selbst weg.
- **Kein Warten vor dem Aufruf:** der Router wird sofort aufgerufen; der Core wird nur benutzt,
  wenn er schon geladen ist, und der Benutzer für den Audit-Eintrag wird erst danach gesucht
  (höchstens 2 s, ohne Sperre).
- **Audit:** ein Eintrag `self_healing.manual.action` im Audit des Core mit Benutzer (aus dem
  Dienstaufruf), Router-Kennung des Core, Aktion, Ziel (Dienstname, `wifi` oder `system`),
  Ergebnis (`ok`, `refused_busy`, `failed`), Hold und Art der Sperre. Keine Adressen,
  Hostnamen, SSIDs, UCI-Abschnitte, Client-Namen oder Geheimnisse.
- **Modul aus:** ohne laufendes Self-Healing keine Sperre und keine Ablehnung, dieselben
  Router-Aufrufe, dasselbe Ergebnis und dieselbe Entität wie vorher; der Audit-Eintrag wird
  trotzdem geschrieben, wenn der Core läuft (das ist der einzige Unterschied). Ein Fehler im
  Audit lässt einen Druck nie scheitern.
- **Für Paket K:** der Audit-Präfix `self_healing.manual.` (Modul `self_healing`) wird von
  `heal_guard.py` beim ersten Eintrag registriert; die Konstanten stehen dort und sind mit den
  Präfix-Konstanten in `core_models.py` abzugleichen.
- **Tests:** `tests/test_heal_guard_buttons_v1530.py` (104 Tests): die aufgezeichneten
  Router-Aufrufe jedes Knopfes und Schalters sind die von main (1.52.3), ohne `hass`, mit Core
  und mit Core und Engine; Ablehnung für jeden der 19 Drücke mit einem Stellvertreter-Halter;
  Hold, geteilte Sperre, Freigabe bei Fehler, Zeitüberschreitung und Abbruch; Felder des
  Eintrags; Modul aus; kaputtes oder langsames Audit; Quelltextprüfung. Mit den Knöpfen und Schaltern
  von main scheitern 55 davon (die übrigen 10 prüfen, was auch auf main gilt, oder den Wächter
  allein). `tests/test_unique_ids_snapshot_v1494.py` unverändert grün.
  Mutationsprüfung auf grünem Stand: 42 Lockerungen (je eine Regel entfernt oder gelockert,
  etwa keine Ablehnung, Hold blockiert, Sperre nie genommen oder nie freigegeben, keine Freigabe
  bei Ausnahme, Beitritt zu einer fremden Sperre, Ergebnis immer `ok`, offene Zielmenge,
  Benutzer oder Router-Kennung fehlt, unbegrenzte Suche nach dem Core, Audit-Fehler lässt den
  Druck scheitern, falsche Aktion oder fehlender Kontext in einem Knopf oder Schalter). Im
  ersten Lauf überlebten drei (Beitritt zu einer fremden Sperre, Löschen des Anteils eines
  anderen Drucks, Ziel außerhalb der Menge); drei neue Tests töten sie, im zweiten Lauf
  scheitern alle 42.
- **Review von PR #85:** ein Test fiel zufällig (er suchte „GW“ im ganzen Eintrag, zufällige
  Kennungen enthalten das manchmal; vorher 2 von 200 Läufen rot, jetzt 200 von 200 grün). Eine
  unterbrochene Reparatur sperrte nach einem Neustart jeden Druck; vor dem Aufruf wurde bis zu
  2 × 2 s gewartet und das Laden des Core konnte abgebrochen werden; eine scheiternde Freigabe
  ließ die Sperre bis zum Neustart stehen; ein Fehler im Wächter nach genommener Sperre gab sie
  nicht zurück. Alles behoben, je mit Test: 39 neue Tests (zwei alte ersetzt), 22 geänderte;
  mit dem Wächter vor dem Review scheitern 33 davon (11 an den behobenen Fehlern, 22 nur am neuen
  Feld `interrupted_repair`). Die Aufzeichnung des Reviewers (420 Drücke in sechs Umgebungen und
  fünf Router-Verhalten) ist auf main und hier gleich. Mutationsprüfung auf grünem Stand:
  82 Mutationen (die 42 angepasst, die neun Überlebenden des Reviewers neu ausgedrückt, seine
  übrigen und eine je neuer Regel), alle scheitern.
- **Review 2 von PR #85:** der Audit-Eintrag eines Drucks liegt jetzt im Sicherheitsring des
  Core (`security_relevant`). Im allgemeinen Ring hätten die Observe-Einträge von Self-Healing
  (Paket K1) ihn verdrängen können, zuerst den Eintrag, wer „Neustart“ gedrückt hat. Die Marke
  wählt nur den Ring: das Security Center und die anderen Module werten sie nicht aus, ein Druck
  erzeugt keinen Befund, keinen Alarm und keine Benachrichtigung. Eine Ablehnung („Reparatur
  läuft“) erreicht den Benutzer sofort; vorher wartete sie bis zu 2 s auf die Benutzersuche.
  Zwei neue Tests (voller Ring mit 5000 Einträgen; Ablehnung unter 50 ms), ein geänderter.

### Self-Healing, Paket K1

Self-Healing wird sichtbar und nachvollziehbar, weiter **nur Observe**: kein Router-Aufruf
dazu, kein Knopf, kein Schalter, kein Dienst, keine Freigabe, keine Ausführung. Das Modul ist
nach dem Update an (Schalter `self_healing_enabled`, Standard an), jeder Router im Modus
Observe. Entwicklerdoku: `docs/self-healing.md`, Abschnitte 11.1, 11.2 und 12.

- **Neue Entitäten, nur lesend** (`heal_entities.py`), nur solange das Modul an ist:
  - einmal je HA-Instanz, ohne Gerät: „Self-Healing-Modus (alle Router)“
    (`observe`/`approval`/`auto_heal`/`mixed`), „Aktive Reparaturvorgänge“,
    „Reparaturvorgänge mit offener Freigabe“, „Erfolgreiche Reparaturen, 30 Tage“,
    „Fehlgeschlagene Reparaturen, 30 Tage“, „Letztes Reparaturergebnis“ (jeweils mit dem
    Zusatz „(alle Router)“) und der Binärsensor „Auto-Heal aktiv (mindestens ein Router)“;
  - je Router am Gerät, als Diagnose: „Self-Healing-Modus“.
  - unique_ids: `openwrt_router_fleet_self_healing_mode`,
    `openwrt_router_fleet_remediation_active`, `…_remediation_pending`,
    `…_remediation_succeeded_30d`, `…_remediation_failed_30d`, `…_remediation_last_result`,
    `openwrt_router_fleet_auto_heal_enabled` und `<entry_id>_self_healing_mode`. Keine
    vorhandene unique_id ändert sich.
  - Die Werte kommen nur aus dem Speicher der Engine; unbekannt bleibt unbekannt (etwa die
    30-Tage-Zähler, wenn der Speicher einen Datensatz im Fenster verdrängt haben könnte).
  - Schaltet man das Modul aus, werden die Entitäten aus dem Entitätsregister entfernt; mit
    dem Modul aus entsteht keine.
  - Die Entitäten schreiben ihren Zustand nach jedem Zustandswechsel, sobald Router
    hinzukommen oder einer entladen wird, und bei jedem Takt (300 s); der Modus ist also gleich
    nach dem Start bekannt.
- **Ein Bus-Ereignis** `openwrt_router_remediation_event` je Zustandswechsel mit `state`
  `proposed`, `approval_required`, `started`, `succeeded`, `failed`, `rollback_started`,
  `rollback_failed`, `manual_recovery_required` oder `escalated` (in 1.53.0 kommt nur
  `proposed` vor). Nutzdaten nur Kennungen, Codes, Zustände, Risikoklasse, Router-Kennung des
  Core und `device_id`, nie Adressen, Namen, Geheimnisse oder Konfiguration; `incident_type`
  nur, wenn Network Intelligence den Typ kennt, sonst `unknown_type`. Höchstens 30
  Ereignisse in 60 s; nur von HA selbst, nie ein Ereignis von außen weiter.
- **Audit:** ein Eintrag im Audit des Core für den Wechsel nach PROPOSED, für jeden Schritt ab
  der Freigabe-Anfrage (Pflichttypen) und für jeden Endzustand, Typ
  `self_healing.action_<zustand>`, Präfix `self_healing.`. DETECTED, ANALYZED und PREFLIGHT
  stehen nur im eigenen Verlauf des Datensatzes (Time Machine und Routen lesen ihn dort). Ein
  Vorfall in Observe kostet damit **höchstens zwei Einträge** (Vorschlag und Ende). Kein Eintrag
  je Takt und keiner für eine Entscheidung ohne Änderung. **Jeder Audit-Eintrag erzeugt
  außerdem ein Ereignis `openwrt_router_core_event` und eine Zeile im Logbuch** (so macht es der
  Core für jedes Modul). Ab der Freigabe sind die Typen Pflicht, Ausführung und Rollback
  sicherheitsrelevant. Ohne Core warten bis zu 100 Einträge und werden später mit
  `delayed` geschrieben. Modulname `self_healing`; das engere Präfix `self_healing.manual.`
  (vorhandene Knöpfe und Schalter) gehört Paket K2, beide bestehen nebeneinander.
- **Audit-Log größer:** Self-Healing ist das siebte Modul im allgemeinen Ring. Damit jeder
  seinen garantierten Anteil behält (je Modul 100, Core 400), hält der Ring jetzt **1100
  statt 1000 Einträge** (`AUDIT_MAX_EVENTS`, `AUDIT_SHARED_MODULES` = 7). Kein Anteil wird
  kleiner; der Sicherheitsring bleibt unverändert.
- **Time Machine:** die Einträge erscheinen über die vorhandene Quelle „Audit“ mit ihrer
  echten Zeit (nur für Administratoren), auch `self_healing.manual.action` aus Paket K2;
  keine eigene Quelle, keine erfundenen Zeiten.
- **Security-Veto:** offene Erkennungen des Security Centers (offen oder bestätigt, jede
  Schwere, am Router oder für die ganze Flotte) sind ein Fakt der Engine und heißen **Not
  Safe**. Ist das Security Center aus oder nicht bereit, gilt der Fakt als unbekannt; das
  sperrt jedes Schreiben. Eine Faktenquelle kann den Fakt nicht überschreiben. Entschieden für
  1.54.0: dann sperren nur Erkennungen ab Schwere `warning`.
- **Bekannte Grenzen:** der Zähler verdrängter Datensätze wird nicht gespeichert, nach einem
  Neustart können die 30-Tage-Zähler deshalb zu klein sein. Die manuellen Einträge von Paket K2
  (`self_healing.manual.action`) teilen sich den Anteil des Moduls `self_healing` im
  allgemeinen Ring; K2 schreibt sie deshalb sicherheitsrelevant (Sicherheitsring), ein Test hält
  über K2s echten Weg fest, dass 5000 echte Einträge von K1 sie nicht verdrängen. Ab 1.54.0
  schreibt auch K1 sicherheitsrelevant (Ausführung, Rollback); entschieden: die Drücke bekommen
  in 1.54.0 einen eigenen Modulnamen im Audit.
- **Tests:** `tests/test_heal_events_audit_v1530.py` (103), `tests/test_heal_entities_v1530.py`
  (40), zwei neue Tests im unique_id-Snapshot (8 neue Kennungen, die 130 vorhandenen
  unverändert); ein Test mit `full_router_kit` belegt **null zusätzliche Router-Aufrufe** in
  zwei Polls mit dem Modul an gegenüber aus. Acht vorhandene Tests in
  `tests/test_heal_x_engine_v1530.py` bekommen ein ruhiges Security Center, weil ihre
  Faktenquelle „0 Erkennungen“ nicht mehr gilt; ebenso die Beispielantworten des Tabs aus Paket J
  (`tests/test_sh_panel_fixture_v1530.py`, der Kandidat bleibt „Freigabe nötig“;
  `shFixture.json` neu erzeugt: in 4 Plänen der Beispielantworten (`plans`, `plan_open`,
  `plan_closed`, `held_plan`) wandert `open_security_findings` von den unbekannten zu den
  bekannten Fakten; in `plan_candidate` war sie schon bekannt). Sechs Tests des Audit-Logs
  (`tests/test_core_audit.py`, `tests/test_core_audit_general_quota.py`) rechnen jetzt mit
  1100 Einträgen und sieben Modulen. Mutationsprüfung auf grünem Stand: 92 Mutationen an Journal, Entitäten, Engine, den zwei Plattformen, den Anteilen des Audit-Logs und der Time-Machine-Zuordnung; im ersten Lauf überlebten 13, für 12 kam ein Test dazu (Signal je Durchgang, abgelehnte Vorfall-Kennung, ein unbekannter Router im Flotten-Modus, Freigabe gilt nicht als offen, unlesbare Zähler, ladende Engine, Neuladen des Gastgebers ohne Engine, sofortiges Journal bei Start, hinzugekommenen Routern, Stopp und Takt, ausdrückliche Time-Machine-Zuordnung); jetzt scheitern 91. Eine bleibt, weil sie nichts ändert: das Modell lehnt einen Datensatz ab, dessen letzter Verlaufseintrag nicht sein Zustand ist.

### Self-Healing, Tab „Self-Healing Center“: Nacharbeiten (zweites Review von PR #84 und PR #86)

Nur Anzeige, weiterhin nur lesend (nur GET, kein neuer Knopf). Kein Absturz behoben, sondern
Stellen, an denen eine kaputte, unvollständige oder alte Antwort ruhig oder vollständig aussah.

- **Zahlen nach Zustand:** Eine Zahl in `counts.by_state`, die keine ganze Zahl ab 0 ist (etwa
  `"3"` als Text), wurde still weggelassen; `{"proposed": "3", "resolved": 0}` las sich als „in
  keinem Zustand ein Datensatz“. Jetzt steht „n Zahl(en) nach Zustand nicht lesbar“ da, „(alle
  anderen: 0)“ nur, wenn alle 17 Zustände gelesen wurden, sonst „(unbekannt: …)“ mit den
  Zuständen ohne lesbare Zahl.
- **Fehler eines anderen Datensatzes:** Nach einem 404 bei Datensatz A zeigte Datensatz B „Diesen
  Datensatz gibt es nicht mehr“, bis Bs Antwort kam. Fehler des Datensatzes und des Plans
  merken sich jetzt, zu welchem Datensatz sie gehören (wie der Plan selbst).
- **Ausgeschaltet und veraltet:** Scheiterte nach einer Antwort „ausgeschaltet“
  (`module_disabled`) ein Aktualisieren (etwa nach 30 s ohne Antwort), stand der Kasten
  „Self-Healing ist ausgeschaltet.“ ohne „Veraltet“ und die Fehlermeldung zweimal. Jetzt ist der
  Kasten als veraltet markiert (mit Stand und „Erneut versuchen“), der Grund steht einmal.
- **Fehlender Schlüssel ist „unbekannt“:** Fehlt `cause`/`cause_code`, heißt es „unbekannt“ statt
  „keine Ursache gemeldet“; fehlt `blockers`, „unbekannt – nicht in der Antwort“ statt „Der Server
  nennt nichts, das sperrt.“. „Keine“ nur bei ausdrücklichem `null` oder leerer Liste;
  unlesbare Blocker werden gezählt.
- **Zähler und Router-Zeilen:** Negative Zahlen (`counts.open`, `counts.total`, die übrigen
  Zähler der Übersicht, offene Datensätze je Router, `total` der Liste) gelten als unlesbar
  („unbekannt“). Fehlt `routers_held`, steht „davon gesperrt: unbekannt“. Router-Zeilen ohne
  gültige Kennung werden gezählt („n Router-Zeile(n) nicht lesbar“) statt still wegzufallen.
- **Security Center ohne Antwort (Review PR #86):** Fehlt der Richtlinie die Angabe
  `open_security_findings` (Security Center aus, nicht bereit oder Erkennungen nicht lesbar),
  stand nur „Fehlende Angaben: offene Sicherheitserkennungen“ unter „Zu wenig Belege“ und
  „Risiko 3 wird nie freigegeben“. Jetzt sagt eine Zeile, dass vom Security Center keine Antwort
  vorliegt (ohne zu behaupten, es sei aus), dass der Kandidat deshalb nicht bewertet werden kann
  und dass eine neue Netzwerkdiagnose daran nichts ändert. Den Vorschlag `next_step`
  (`diag.refresh`) zeigt der Tab weiterhin nicht an.
- **Prüfung der Bedienelemente:** Ein Quelltext-Test findet jeden DOM-Ereignis-Handler des Tabs
  und scheitert, wenn er nicht an einem Knopf, einem Filter-Chip oder der Router-Auswahl sitzt
  (die Prüfung der gerenderten Seite sieht einen Handler an `span`, `li` oder `div` nicht).
- Abgleich mit den seit PR #84 gemergten Paketen H, K2 und K1: die lesenden Routen
  (`heal_views.py`) sind unverändert; `shFixture.json` und
  `tests/test_sh_panel_fixture_v1530.py` passen zueinander.
- `_PANEL_VERSION` `20261130-selfhealing2`; das Bundle ist neu gebaut. Die in
  `shBundle.test.mjs` festgehaltenen Methodenzahlen (GET 31, POST 12, PUT/DELETE/PATCH 0) sind
  unverändert.
- **Tests:** 11 neue Frontend-Tests (zusammen 544), zwei bestehende Render-Tests geben ihrem
  Fehlerzustand jetzt den Datensatz mit.

### Self-Healing, Paket I (Eskalation, Schutzschalter, Flotten-Pause)

Self-Healing weiß jetzt, was nach einem Ausgang gesperrt wäre, weiter **nur Observe**: kein
Router-Aufruf, keine neue Route, keine neue Entität, keine geänderte unique_id, kein neues
Speicherformat, nichts wird ausgeführt oder gespeichert.

- **Neues reines Modul `heal_escalation.py`:** was das Ende eines Datensatzes für den
  Schleifenschutz zählt (nur schreibende Aktionen, die ausgeführt wurden; Fehlalarm, lesende
  Aktion, Ablehnung, Abbruch zählen nie), Schutzschalter je Schlüssel (offen, halb offen nach
  der Bestätigung eines Administrators, geschlossen), Abklingzeit, Versuche in 24 h,
  Flotten-Pause und was auf einen Administrator wartet. Abgeleitet aus Datensätzen und
  gespeichertem Schleifenschutz; das Strengere gilt. Ein Schutzschalter öffnet nach einer
  Unterbrechung, einem unbekannten Ausgang und nach ROLLED_BACK, auch wenn der Ausgang nie
  gebucht wurde; er schließt nie nach Zeit, nur durch einen Administrator.
- **Engine:** Kontext des Entscheiders und wirksamer Modus nehmen die strengeren
  Schutzschalter und die strengere Flotten-Pause. Die Route `plans` nennt `breaker_open`,
  `cooling_down`, `max_attempts` oder `fleet_paused` als Sperrgrund und erklärt ihn im Feld
  `loop` jedes Plans (neben `explanation`, das wie bisher `null` bleibt, wenn es keine
  Erklärung gibt); ist der Stand unlesbar, sperrt `history_unknown` (Zähler
  `escalation_failed`). Eine fehlende oder unmögliche Endzeit (nach „jetzt“) zeigt keine
  Restzeit und gilt als nur vom Administrator lösbar (`end_unknown`).
- **Übersicht:** für Administratoren der Block `escalation` (Zähler, Flotte, Router,
  Playbooks, Schlüssel, Einträge). Das Beispiel des Tabs (`shFixture.json`) ist neu erzeugt;
  das Bundle ist unverändert.
- **Bekannte Grenze:** ein Schutzschalter, den nur die Datensätze offen zeigen, endet, wenn
  sein Datensatz verdrängt wird oder nach 90 Tagen wegfällt; in 1.53.0 nur Anzeige und nur
  nach einem Downgrade möglich. Das Paket, das ausführt, speichert ihn deshalb im selben
  Schritt wie den Endzustand.
- **Tests:** `tests/test_heal_escalation_v1530.py` (99 Tests, Zufallsläufe gegen ein
  Bezugsmodell, Mutationsprüfung 40 von 42, zwei gleichwertig). Doku: Abschnitt 10.4 in
  `docs/self-healing.md`.

### Self-Healing, Paket L2 (Gesamtprüfung vor 1.53.0)

Kein neuer Router-Aufruf, keine neue Entität, keine geänderte unique_id, Bundle und
`_PANEL_VERSION` unverändert.

- **Test:** neuer Render-Test im Tab (`shRender.test.mjs`, „P3-b: a plan error of record A is
  never shown under record B whose details are there“): Der Plan von Datensatz A ist
  gescheitert, die Details von B sind da, sein Plan noch nicht – B zeigt „Plan wird geladen“,
  nie As Fehler. Der Test scheitert, wenn die Prüfung des Datensatzes (`planErrorFor`)
  entfernt wird; der bisherige Test öffnete B, solange seine Details noch luden, und sah den
  Plan-Teil gar nicht. Zusammen 545 Frontend-Tests.
- **Doku:** Pakettabelle und Kopf von `docs/self-healing.md` auf den Stand von 1.53.0 (jedes
  Paket „gebaut“ mit PR-Nummer); der Block `escalation` im Tab als offener Punkt für 1.54.0; ein
  verrutschter Satz zum Tab wieder an seiner Stelle. TODO.md mit einem Abschnitt Self-Healing.

## [1.52.3] - 2026-11-27

WiFi RF: Der Funkverlauf (Verlaufsdiagramme der Radios und die Funkdaten der Time Machine)
wird wieder laufend gespeichert und nie mehr wegen seiner Größe geleert. Den Fehler gab es in
jeder Version seit 1.48.0; auf einer echten Instanz war der ganze Verlauf nach einem
Herunterfahren weg. Kein zusätzlicher Router-Aufruf, keine neue Entität, keine geänderte
unique_id, Panel unverändert (`_PANEL_VERSION` bleibt). Speicherdatei
`openwrt_router.wifi_rf` weiter Version 1; hinzu kommt nur der Zähler `trimmed`.

### Behoben

- **Der Funkverlauf wurde seit 1.48.0 nur beim Herunterfahren geschrieben und konnte dabei
  ganz zurückgesetzt werden.** Drei Fehler wirkten zusammen:
  1. Jede Abfrage jedes Routers schob das verzögerte Schreiben (5 Minuten) wieder nach hinten.
     Solange Home Assistant lief, wurde darum nie geschrieben, nur beim Herunterfahren oder
     beim Entladen des letzten Eintrags. Ein Absturz oder Stromausfall verlor alles seit dem
     letzten sauberen Herunterfahren.
  2. Lag der Verlauf über der Grenze von 2 MB, wurde er nicht gekürzt, sondern nicht
     geschrieben. Die Grenze wird aber planmäßig erreicht: je Radio mit allen sieben Reihen
     etwa 224 KB, ab etwa zehn Radios nach etwa einer Woche über 2 MB (13 Radios etwa 2,9 MB).
  3. Statt des neuen Verlaufs sollte der letzte gute geschrieben werden. Ein Verlauf, der beim
     Start aus der Datei gelesen war, zählte aber nicht als „letzter guter“, und wegen 1. gab
     es vor dem Herunterfahren nie ein gutes Schreiben. Geschrieben wurde darum
     `{"radios": {}}`: Alle Stunden- und Tagesbuckets aller Radios waren weg. Die Diagnose
     zeigte danach `radios: 0`, `last_save_bytes: null` und `save_over_size: 1`.

  **Der Verlauf vor einem solchen Zurücksetzen ist verloren und lässt sich nicht
  wiederherstellen:** Die Diagramme und die Funkdaten der Time Machine („Zustand“,
  „Vergleich“) zeigen für diese Zeit „unbekannt“. Eine Sicherung `.bak` gibt es nur bei einer
  unlesbaren Datei, nicht bei diesem Fehler.

  Jetzt:
  - **Schreiben während des Betriebs:** Ein verzögertes Schreiben wird nur geschärft, wenn
    keines aussteht (wie in Network Intelligence, Client-Stabilität, Time Machine, Traffic und
    Audit). Solange sich etwas ändert, wird höchstens alle 15 Minuten geschrieben (vorher
    eingestellt: 5 Minuten; jetzt länger, weil jedes Schreiben die ganze Datei neu schreibt);
    ein Absturz verliert höchstens so viel. Beim Herunterfahren und beim Entladen des letzten
    Eintrags wird wie bisher sofort geschrieben.
  - **Kürzen statt Verweigern:** Liegt der Verlauf über der Grenze, fallen die ältesten
    Stundenbuckets aller Radios nach der Zeit (nicht Radio für Radio), danach erst die ältesten
    Tagesbuckets, bis die Datei 5 % unter der Grenze liegt. Der neueste Bucket jeder Reihe
    bleibt immer. Gekürzt wird auch im Speicher, Datei und Diagramme stimmen also überein.
    Gezählt in `drops.trimmed`; eine Warnung je Lauf, danach Debug.
  - **Nie leer wegen der Größe:** Die Datei, wie sie beim Start gelesen wurde, zählt als
    letzter guter Stand. Kommt das Kürzen nicht unter die Grenze (nur möglich, wenn schon jede
    Reihe nur noch ihren neuesten Bucket hat), bleibt der letzte gute Stand; gibt es keinen,
    wird der Verlauf über der Grenze geschrieben, nie ein leerer. Ein Router, den WiFi RF
    vergessen hat, kommt mit dem letzten guten Stand nicht zurück.
  - **Grenze 8 MB statt 2 MB:** Damit passen die vollen 8 Tage Stundenverlauf und 32 Tage
    Tagesverlauf für 13 Radios (etwa 2,9 MB) und auch für 32 Radios, das Höchstmaß (etwa
    7,2 MB). Das Kürzen ist nur noch das Sicherheitsnetz. Mit der alten Grenze hätten nach dem
    Kürzen 13 Radios etwa 4,8 Tage und 32 Radios etwa 1,1 Tage Stundenverlauf behalten.
  - **Nicht mehr im Event-Loop:** Aufbau, Größenmessung und JSON der Nutzlast liefen im
    Event-Loop (13 Radios etwa 14 ms, 32 Radios etwa 34 ms je Schreiben). Jetzt erledigt das
    der Executor von Home Assistant (`serialize_in_event_loop=False`); im Event-Loop bleibt
    nur das Kürzen im Speicher, wenn gekürzt wird (unter 3 ms bei 13 Radios und 2 MB Grenze).

### Geändert

- `WIFI_RF_MAX_STORE_BYTES` 2 000 000 → 8 000 000; neu `WIFI_RF_TRIM_HEADROOM` (0,05);
  `WIFI_RF_SAVE_DELAY_SECONDS` 300 → 900.
- Diagnose, Block `wifi_rf` → `store`: `max_bytes` (die Grenze), `last_save_bytes` (wird
  jetzt auch während des Betriebs gefüllt) und der neue Zähler `drops.trimmed` (gekürzte
  Buckets). `drops.save_over_size` zählt nur noch Schreibvorgänge, die trotz Kürzen über der
  Grenze lagen.
- Die Datei ist additiv: 1.52.2 liest eine Datei von 1.52.3 (der unbekannte Zähler `trimmed`
  wird übergangen), 1.52.3 liest eine Datei von 1.52.2 unverändert.

### Tests

- `tests/test_rf_store_over_size_v1523.py` (20 Tests): ein verzögertes Schreiben je Runde;
  mit dem echten `Store` von Home Assistant ein Schreiben, während alle 0,05 s abgefragt wird
  (Verzögerung auf 0,3 s verkürzt), und das letzte Schreiben beim Herunterfahren
  (`EVENT_HOMEASSISTANT_FINAL_WRITE`) nach dem Laden einer guten Datei; Kürzen unter die
  Grenze, neueste Buckets jedes Radios bleiben, Zähler, Warnung einmal, Laden ohne
  `load_invalid`; Kürzen nach der Zeit über alle Radios; Stunden vor Tagen; erstes Schreiben
  über der Grenze ohne und mit geladener Datei nie leer; nicht kürzbarer Verlauf behält die
  geladene Datei, ohne einen vergessenen Router; 13 und 32 Radios im eingeschwungenen Zustand
  unter einer niedrigen Grenze; die 8 MB fassen 32 Radios mit vollen Buckets ohne Kürzen;
  Dateien von 1.52.2 und 1.52.3 in beide Richtungen; gekürzte Stunden lesen in den Diagrammen
  als Lücke und in `window_at` (Time Machine) als `unknown`; Diagnose. Die Tests setzen ihre
  eigene Grenze und hängen nicht vom Wert der Konstante ab (außer dem Test der Kapazität).
- `tests/test_rf_store.py`: `test_payload_over_the_byte_limit_keeps_the_last_good_one` heißt
  jetzt `…_is_trimmed_not_refused` und prüft das Kürzen.
- Jeder der drei Fixes einmal zurückgenommen: ohne die Sperre gegen ein zweites verzögertes
  Schreiben scheitern 2 Tests, ohne das Kürzen 11, ohne „geladene Datei zählt als letzter
  guter Stand“ 1 Test.

### Bekannte Grenzen

- **Downgrade auf 1.52.2 oder älter:** Ab 1.52.3 darf die Datei größer als 2 MB werden. Eine
  ältere Version liest sie, schreibt sie aber beim nächsten Herunterfahren leer (der Fehler
  oben). Wer zurückgeht, verliert den Funkverlauf.
- Geschrieben wird jedes Mal die ganze Datei: bei 13 Radios etwa 2,9 MB je Schreiben, höchstens
  alle 15 Minuten (bis zu etwa 0,28 GB am Tag), bei 32 Radios bis zu etwa 0,7 GB am Tag.
- Der letzte gute Stand bleibt im Speicher (13 Radios etwa 3 MB, 32 Radios etwa 8 MB), wie
  schon nach jedem guten Schreiben seit 1.48.0.
- Die Größen stammen aus einer Simulation mit allen sieben Reihen und Abfragen alle 60 s;
  längere Zahlen in echten Werten machen die Datei etwas größer.
- Nicht in einer echten HA-Instanz geprüft (siehe PR).

## [1.52.2] - 2026-11-27

Network Time Machine, Tab „Zeitreise“: drei Anzeigefehler in „Vergleich“ und „Zustand“
behoben (alle drei gab es schon in 1.52.0). Grundsatz unverändert: „wahr oder unbekannt“. Das
Backend ändert nur additiv (zwei neue Felder, kein Feld entfällt, keine Bedeutung ändert sich);
kein zusätzlicher Router-Aufruf, keine neue Entität, keine geänderte unique_id, Speicher
unverändert (Version 1.2). Entwicklerdoku: `docs/time-machine.md`, Abschnitte 20.2, 21, 24,
25.2 und 25.3.

### Behoben

- **„Vergleich“ zeigt bekannte Werte nicht mehr als „unbekannt“.** War eine Seite eines
  Merkmals unbekannt, stand bisher auch die bekannte Seite als „unbekannt“ da: Ein bekannter
  Uplink „kein vorgeschalteter Router“ wurde zu „unbekannt“, und war der Funk zu einem der
  Zeitpunkte unbekannt, stand eine Zeile „Funk: unbekannt | unbekannt“. Dazu trugen beide
  Zellen denselben Grund, oft den der anderen Seite oder keinen. Gefunden nach dem Update von
  1.51.0: „Von“ in der Zeit von 1.51.0 (noch kein Router verfolgt), „Bis“ jetzt; „Zustand“
  zeigte für denselben Zeitpunkt die Werte, die Spalte „Nachher“ nicht. Jetzt ist jede Zelle
  der Wert ihrer Seite, in denselben Worten wie „Zustand“ (der Block `after` von `/compare`
  ist dieselbe Antwort wie `/state`), und jede unbekannte Zelle nennt den Grund ihrer eigenen
  Seite. Funk: eine Zeile je Funk der bekannten Seite (die andere Seite „unbekannt“ mit
  Grund); unveränderte Funks stehen hinter „Unverändertes zeigen“. Eine Zeile mit einer
  unbekannten Seite zählt nie als Änderung, und die Zahl in „Keine bekannte Änderung; n
  Merkmale sind zu einem der Zeitpunkte unbekannt.“ ist genau die Zahl dieser Zeilen (ein Funk
  ist ein Merkmal; in dem Fall oben also mehr als vorher, wo ein ganzer Funk-Block eine Zeile
  war). Auch jede unbekannte Funk-Zelle nennt einen Grund: „zu diesem Zeitpunkt nicht
  gesehen“, wenn die vollständige Liste dieser Seite den Funk nicht hat, und der Satz zu
  `not_observed`, wenn die Liste unvollständig und leer ist. „Erreichbar“: Sagen beide
  bekannten Zellen Verschiedenes („nicht erreichbar (LAN)“ und „nicht erreichbar“), ist die
  Zeile eine Änderung und wird gezählt, nie „unverändert“.
- **Ein geleertes Feld zeigt nicht mehr das alte Ergebnis.** Wurde „Von“, „Bis“ oder der
  Zeitpunkt von „Zustand“ nach einer Antwort geleert, blieb das alte Ergebnis stehen, als
  gehöre es zu den Feldern. Jetzt steht sofort der Hinweis („„Von“ und „Bis“ wählen.“ bzw.
  „Einen Zeitpunkt wählen.“), nach der Eingabepause wird das Ergebnis gelöscht, und eine
  Antwort, die noch unterwegs war, wird verworfen. Eine Uhrzeit, die es wegen der
  Zeitumstellung nicht gibt, zeigt weiter ihren Fehler am Feld; auch dort verschwindet das
  alte Ergebnis. Laden beim Öffnen, 400 ms Pause beim Tippen und Laden einer verborgenen Seite
  beim Sichtbarwerden bleiben wie in 1.52.1.
- **Ein deaktivierter Router heißt „deaktiviert“.** Ein Router, dessen Integrationseintrag in
  Home Assistant deaktiviert ist, erschien in „Zustand“ mit vier Zeilen „unbekannt · noch kein
  Wert beobachtet“ und in „Vergleich“ immer als „Router mit Unterschied“. Jetzt: In „Zustand“
  eine Zeile „deaktiviert · in Home Assistant ausgeschaltet, zu diesem Zeitpunkt nichts
  bekannt“. In „Vergleich“ steht ein deaktivierter Router, von dem zu beiden Zeitpunkten nichts
  bekannt ist, nicht unter den Unterschieden und zählt nicht in „n Merkmale … unbekannt“;
  darunter steht „1 Router ist deaktiviert und nicht aufgeführt; zu beiden Zeitpunkten ist von
  ihm nichts bekannt.“ War er zu einem der Zeitpunkte noch eingeschaltet, steht sein Verlauf wie
  sonst da, mit dem Abzeichen „derzeit deaktiviert“. „deaktiviert“ ersetzt die Werte nur, wenn
  jeder unbekannte Wert den Grund `not_observed` hat (das, was ein deaktivierter Eintrag
  hinterlässt); bei jedem anderen Grund (etwa Aufzeichnung verdrängt, nicht beobachtet, Uhr
  zurückgesprungen) stehen die Werte mit ihren echten Gründen da, mit „derzeit deaktiviert“,
  und der Router wird im Vergleich aufgeführt. Ist sonst nichts verschieden, sagt die
  Zusammenfassung nicht mehr „Zwischen diesen Zeitpunkten hat sich nichts geändert.“ über
  Router, von denen nichts bekannt ist, sondern „Über 2 deaktivierte Router ist nichts bekannt;
  sonst hat sich zwischen diesen Zeitpunkten nichts geändert.“ (mit Ereignissen dazwischen:
  „…; sonst sind die Zustände zu beiden Zeitpunkten gleich, und dazwischen gab es
  Ereignisse.“).
- **Doku:** `docs/time-machine.md` (Abschnitte 20.3 und 24) sagte, die Zeit vor Speicher 1.2
  sei `not_recorded`. Tatsächlich ist die Zeit, die 1.51.0 aufzeichnete, global bekannt, und
  jeder Router ist dort `not_observed` (außer was eine aufgezeichnete Marke ergibt, etwa ein
  laufender Ausfall); so prüft es `test_a_real_1510_file_loads_unchanged_and_saves_as_12`.

### Geändert

- `/state` und die Blöcke `before`/`after` von `/compare`: je Router das neue Feld `entry`
  (`"enabled"`, `"disabled"` oder null ohne Integrationseintrag), der Stand des Eintrags beim
  Abfragen (gelesen aus `disabled_by`), nicht der zum Zeitpunkt.
- `/compare`, `changes.routers[]`: `reachable`, `role` und `uplink` tragen zusätzlich
  `from_reason` und `to_reason` (Grund je Seite, null für eine bekannte Seite).
- Beide Felder sind additiv: Ein Panel von 1.52.1 zeigt die neue Antwort wie bisher (mit den
  alten Fehlern). Das neue Panel behebt die Zellen auch bei einer Antwort eines Servers von
  1.52.1, denn die trägt die Blöcke `before`/`after` schon; ohne `entry` zeigt es nur kein
  „deaktiviert“, und ohne `from_reason`/`to_reason` nennt eine Zelle ohne Block den Grund
  ihrer Seite wie bisher. `_PANEL_VERSION` `20261127-timemachine11`.

### Tests

- Python: `tests/test_tm_compare_display_v1522.py` (Update von einer echten 1.51.0-Datei,
  Polls, mit und ohne HA-Neustart: der Block `after` von `/compare` ist `/state` zum selben
  Zeitpunkt, alle Router und Werte; ein deaktivierter Eintrag unter dreien; ein später
  deaktivierter Router behält seinen Verlauf; schreibt `tmFixtureCompare.json`),
  `tests/test_tm_panel_texts_v1520.py` (Text je `entry`), `tmFixtureState.json` neu erzeugt
  (nur die zwei additiven Felder kamen hinzu).
- Panel: `tmState.test.mjs` und `tmRender.test.mjs` (vorher unbekannt / nachher bekannt und
  umgekehrt, Grund nur in der unbekannten Zelle, Zusammenfassung zählt die Zeilen der
  Tabellen; `clear` beider Reducer und eine späte Antwort danach; geleertes „Von“ und „Bis“
  nach einer Antwort; deaktivierter Router in „Zustand“ und „Vergleich“, Antwort ohne das
  Feld). Der Test von 1.52.1, der festhielt, dass ein geleertes Feld das alte Ergebnis behält,
  prüft jetzt das Gegenteil.
- Nach dem Review: Zusammenfassung mit nicht aufgeführten deaktivierten Routern; „deaktiviert“
  nur bei `not_observed`, sonst Karte und Tabelle mit den echten Gründen; „Erreichbar“ mit
  „(LAN)“ auf einer Seite; Gründe unbekannter Funk-Zellen; eine Zelle ohne Block mit
  `from_reason`/`to_reason`. Was ein Laden tut (leeren oder fragen), entscheiden die reinen
  Funktionen `stateLoadStep`/`compareLoadStep` (getestet); dass beide Container deren Aktion
  sofort und ohne Bedingung abschicken, hält ein Test am Quelltext fest (ohne DOM).

### Bekannte Grenzen

- `entry` ist der Stand beim Abfragen: Ein Router, der heute deaktiviert ist, trägt in jedem
  vergangenen Zeitpunkt „derzeit deaktiviert“; wann er deaktiviert wurde, weiß die Time Machine
  nicht (der Verlauf endet dort als „noch kein Wert beobachtet“).
- Ein Router, dessen Eintrag gelöscht wurde, hat `entry: null` und erscheint wie bisher.
- Ein Router mit einer bekannten, aber leeren Funkliste bekommt im Vergleich eine Zeile „Funk:
  unbekannt“, wie die Karte in „Zustand“ („keine Funkdaten“).
- `_radio_diff` trägt keine Gründe je Seite; ohne Block nennt eine Funk-Zelle den Grund des
  Servers für die ganze Zeile oder den ihrer Seite.
- Nicht in einer echten HA-Instanz geprüft (siehe PR).

## [1.52.1] - 2026-11-26

Network Time Machine: zwei Lücken nach einem **Rücksprung der Uhr** geschlossen, dazu
verwandte, die die Prüfung und die Reviews des PR fanden. Grundsatz unverändert: „wahr oder
unbekannt“, nie ein falscher bekannter Wert. **Wegen eines Uhrsprungs wird nichts gelöscht**
und keine Kopie `.bak` geschrieben (Entscheidung nach dem zweiten Review des PR, siehe unten). Bei ausgeschalteter Time Machine keine Wirkung
(die Datei wird weder gelesen noch geschrieben), kein zusätzlicher Router-Aufruf, keine neue
Entität, keine geänderte unique_id. Entwicklerdoku: `docs/time-machine.md`, Abschnitt 20.3
(„Uhrsprung zurück“), 24 und 25.2.

### Behoben

- **Ein Rücksprung um mehr als 14 Tage überlebt einen Neustart.** Bisher wurde die Wartezeit
  nach dem Sprung beim Start nur aus der Marke `clock_shift` gelesen, und diese Marke wurde
  14 Tage nach dem Sprung gelöscht. Ein Neustart danach vergaß die Wartezeit, und die Marken
  des ersten Durchlaufs (später datiert, länger behalten) kamen als bekannte Werte zurück,
  z. B. ein Kanal, den der Router in dieser Zeit nie hatte. Jetzt bleibt die Marke so lange,
  wie die doppelt belegte Zeit, die sie nennt, in den 14 Tagen liegt.
- **Ein Sprung vor beendet eine Wartezeit.** Startet HA z. B. mit einer Uhr 400 Tage zurück
  und NTP stellt sie eine Minute später richtig, lebte die Linie zurück nur diese Minute: Die
  doppelt belegte Zeit endet an der Uhrzeit kurz vor dem Sprung vor (Parameter `wait_s` der
  Marke), und der Verlauf vor dem Stopp ist wieder bekannt (wie in 1.52.0; der erste Stand
  dieses PR verbarg ihn 14 Tage), soweit er nicht im Abschnitt liegt, in den die Zeit zurück
  fiel (siehe „Bekannte Grenzen“). Stellt NTP die Uhr, während HA aus ist, gilt dasselbe
  beim nächsten Start (die Linie zurück schrieb nach ihrem letzten Speichern nichts), und die
  HA-Lücke beginnt am Stopp statt an der falschen Zeit. Die doppelt belegte Zeit endet nie
  mitten in einem Abschnitt der Linie davor: Dessen Rekonstruktion spielt jede Marke nach
  seiner Basis nach der Zeit ab, auch die der Linie zurück (vom Orakel gefunden; ohne diese
  Regel zeigte der Verlauf einen Kanal, den nur die Linie zurück sah). Liegt die Uhr nach dem
  Sprung vor noch vor der alten Zeit, ist der Rest bis dahin wieder doppelt belegt.
- **Wegen eines Uhrsprungs wird nichts gelöscht.** Ein früherer Stand dieses PR löschte nach
  einem Tag Warten, was ein aufgezeichneter Sprung vor „erklärte“ (die Uhr ging vor und wurde
  zurückgestellt), nach einer Kopie `.bak`. Das zweite Review fand drei Fälle, in denen das
  echten, richtig datierten Verlauf löschte (ein harmloser Sprung vor von zehn Minuten vor
  einem Start weit zurück; dasselbe in einem Lauf; ein Gerät ohne Uhrenbatterie, das zweimal
  400 Tage zurück startet). Ein Sprung vor und ein gleich großer Sprung zurück sehen gleich aus,
  ob die Linie dazwischen vor stand oder die Linien davor und danach zurück standen; keine
  Regel kann das unterscheiden. Darum gibt es dieses Löschen nicht mehr: kein `.bak`, kein
  Löschen von Marken, Abschnitten, Abdeckung oder Checkpoints wegen eines Uhrsprungs. Die
  Wartezeit läuft bis zur alten Uhrzeit, ohne Obergrenze (oder bis ein Sprung vor sie
  beendet, oder bis „Verlauf löschen“). Nach einem Tag Warten (`CLOCK_WAIT_LONG_S` = 86 400 s,
  gezählt ab dem Sprung, Uhrsprünge zählen nicht als gewartete Zeit, auch über Neustarts)
  steht eine Info im Log (nur Zahlen), und der Diagnose-Zähler `clock_waits_long` steigt,
  einmal je Wartezeit und Lauf; sonst hat dieser Wert keine Wirkung.
- **Eine doppelt belegte Zeit, in die eine Linie vor geschrieben haben kann, wird nur gekürzt,
  wenn der Sprung vor den Rücksprung genau aufhebt.** Ging die Uhr vor (aufgezeichnet), dann
  zurück, sind die Werte der Linie vor vielleicht falsch datiert; die doppelte Zeit bleibt
  dann unbekannt. Ausnahme: Der Sprung vor geht so weit vor, wie der Rücksprung zurück ging
  (auf 300 s genau; nach einem Rücksprung beim Start auch mehr, um die Zeit, die HA aus war).
  Dann läuft die Uhr wieder auf der Linie vor dem Rücksprung weiter, und die Linie dazwischen
  war die falsche: Die doppelte Zeit endet am Sprung vor, und der Verlauf davor ist bekannt
  (die Fälle des zweiten Reviews). Beim Start, nachdem NTP die Uhr bei ausgeschaltetem HA
  stellte, ist das nicht zu sehen; dort bleibt sie unbekannt (siehe „Bekannte Grenzen“).
- **„Verlauf löschen“ beendet eine laufende Wartezeit.** „Nur Client-Verläufe löschen“ lässt
  sie stehen.
- **Ein Rücksprung kurz vor dem Stopp wird beim Start erkannt** (gab es schon in 1.52.0):
  Sprang die Uhr zurück und HA hielt an, bevor ein Poll oder Tick es sah, war die Datei vor
  ihren eigenen Marken datiert, und die doppelte Zeit zeigte die Werte des ersten Durchlaufs.
  Liegt das Neueste der Infrastruktur mehr als 300 s nach `saved_at`, schreibt der Start jetzt
  eine `clock_shift`-Marke (`lead_s` 600) und wartet wie bei jedem Rücksprung; die doppelte
  Zeit reicht bis zur neuesten Marke jeder Quote.
- **Abschnitte und offene Intervalle enden am Uhrsprung** (vom Orakel gefunden): Ein
  Abschnitt über einen Sprung vor beanspruchte die übersprungene Zeit und spielte Marken einer
  anderen Linie ab; nach einem Rücksprung im Betrieb schloss die neue Linie eine offene Lücke
  der alten bei einer früheren Uhrzeit, und ein fehlschlagender Router galt als „erreichbar“.
  Jetzt endet beides bei der letzten Prüfung vor dem Sprung.
- **Ein Ausfallbeginn des Flotten-Trackers aus der doppelt belegten Zeit wird nicht mehr
  übernommen**: Der Tracker kann einen Beginn aus dem ersten Durchlauf behalten. Übernahm der
  Ausfall dann eine offene Lücke, begann er bei diesem Zeitpunkt, und der Router galt zwischen
  Lücke und diesem Zeitpunkt als „erreichbar“. Liegt der Beginn nach „jetzt“ oder in der
  doppelten Zeit einer `clock_shift`-Marke (der ganzen), beginnt der Ausfall bei der Lücke,
  die er übernimmt, sonst jetzt.
- **Panel, Tab „Zeitreise“: „Zustand“ und „Vergleich“ laden beim Öffnen.** Bisher stand unter
  den vorbelegten Feldern (jetzt; die letzten 24 Stunden) zuerst nur „Einen Zeitpunkt
  wählen.“ bzw. „„Von“ und „Bis“ wählen.“: Das erste Laden war die 400-ms-Pause nach einer
  Eingabe, und bis dahin zeigte die Ansicht den Hinweis; auf einer beim Öffnen verborgenen
  Seite blieb es dabei. Jetzt lädt das Öffnen sofort (eine Eingabe weiter nach 400 ms, eine
  verborgene Seite, sobald sie sichtbar ist), vor der ersten Antwort steht „… wird geladen …“,
  und der Hinweis erscheint nur, wenn ein Feld wirklich leer ist. Kein Backend- oder
  API-Wechsel; `_PANEL_VERSION` `20261127-timemachine10`.

### Geändert

- Speicher bleibt Version 1.2 (`minor_version` 2), kein neuer Schlüssel; neu ist nur der
  Marken-Parameter `wait_s` an einer `clock_shift`-Marke. Eine Datei aus 1.52.0 oder 1.51.0
  lädt ohne Verlust (Tests mit Dateien, die der unveränderte Code dieser Versionen geschrieben
  hat). Eine Kopie `.bak` schreibt die Time Machine weiterhin nur, wenn ihre Datei unlesbar
  ist (wie bisher).
- Zurück auf 1.52.0 oder 1.51.0 (geprüft mit deren Code und dem echten HA-Store): Die Datei
  lädt ohne Fehler und ohne verworfene Marke; beide nehmen jede Unterversion von Version 1 an
  und behalten den unbekannten Parameter. Sie kennen `wait_s` nicht und warten wieder bis zur
  alten Wanduhrzeit, zeichnen also bis dahin nichts auf; falsche Werte gibt es dabei nicht,
  weil die Marken einer Linie vor in der doppelten Zeit liegen.
  1.51.0 lässt beim eigenen Speichern die Schlüssel von 1.2 weg (wie schon bei 1.52.0).

### Bekannte Grenzen

- **Nichts wird wegen eines Uhrsprungs gelöscht, dafür kann das Warten lange dauern.** Stand
  die Uhr **zurück** und wird nicht vorgestellt (Start ohne RTC und ohne NTP), wird nichts
  aufgezeichnet, bis die Uhr die alte Zeit erreicht: ohne Obergrenze, schlimmstenfalls so
  lange, wie die Uhr zurück stand. Ein Sprung vor in dieser Zeit (auch ein kleiner, der die
  Uhr nicht bis zur alten Zeit bringt) beendet das Warten nicht, er verkürzt es nur um seine
  Größe. Bei einer Uhr 400 Tage zurück und keinem NTP sind das 400 Tage, bis „Verlauf
  löschen“ es beendet.
- Stand die Uhr **vor** und wurde zurückgestellt: Es wird so lange nichts aufgezeichnet, wie
  die Uhr vor stand (bei einer Minute 400 Tage vor also 400 Tage), und diese Zeit liest sich
  „unbekannt (Uhrsprung)“. Was die Linie vor aufzeichnete, bleibt in der Datei, liest sich
  aber ebenfalls „unbekannt (Uhrsprung)“, solange die Rücksprung-Marke bleibt (so lange, wie
  ihre doppelte Zeit in den 14 Tagen liegt); danach fällt es mit der Aufbewahrung weg. Der
  Verlauf vor dem Sprung vor bleibt bekannt. **Bewusste, dokumentierte Ausnahme vom Grundsatz
  „wahr oder unbekannt“** (`_undoes`), auf zwei Wegen: (1) Die Uhr wird danach genau um
  dieselbe Spanne wieder vorgestellt (eine falsche Zeitquelle zweimal). (2) Wurde die Uhr
  zurückgestellt, während HA aus war (der Start fand den Rücksprung), zählt in der restlichen
  Wartezeit jeder größere Sprung vor ebenso, z. B. ein Host, der länger angehalten war als die
  restliche Wartezeit. In beiden Fällen gilt die Uhr, mit der sie dann läuft, als richtig, und
  die Werte, die die frühere Linie vor aufzeichnete, lesen sich als bekannt, zu einem Datum,
  das um den alten Vorlauf zu spät ist. Es sind echte Messungen mit falschem Datum; 1.52.0
  zeigte dort „unbekannt“. Gelöscht wird nichts.
- Stellt NTP die Uhr, während HA aus ist, und liegt ein aufgezeichneter Sprung vor in der
  doppelten Zeit (z. B. zehn Minuten vor, zwei Tage vor einem Start 400 Tage zurück), bleibt
  die ganze doppelte Zeit unbekannt, solange sie in den 14 Tagen liegt: im Beispiel der ganze
  Verlauf vor dem Stopp. Gelöscht wird nichts; stellt NTP die Uhr im Betrieb, ist er bekannt.
- **Funk dauerhaft aus** (zweites Review, P2-2): Solange ein Funk fehlt oder aus ist, bekommt
  ein Abschnitt keine neue Basis, er kann also viele Tage lang sein. Fällt ein korrigierter
  Rücksprung in so einen Abschnitt, bleibt die Zeit bis zu dessen Ende unbekannt, also bis zur
  ganzen Spanne des Rücksprungs, für die ganze Aufbewahrung. Sonst ist es meist bis zu einem
  Tag (im letzten Abschnitt vor dem Stopp bis zum Stopp). Offen, siehe `TODO.md`.
- Ein Sprung vor, dessen Marke älter als 14 Tage ist, schützt die doppelte Zeit nicht mehr
  vor dem Kürzen.
- Einträge anderer Module (Audit-Protokoll, Konfigurations-Backups), die in der ersten
  Zeitlinie datiert sind, stehen weiter in der Liste der Zeitleiste.
- Steht die Uhr mehr als 14 Tage vor, löscht die normale Aufbewahrung (sie rechnet mit der
  Wanduhr) beim nächsten Takt den echten Verlauf davor (so schon vor 1.52.1; kein Löschen
  wegen des Sprungs selbst).
- Eine 1.52.0-Datei, in der die Uhr die Zeit des ersten Durchlaufs schon wieder erreicht hat,
  wird nicht repariert (die beiden Durchläufe sind nicht mehr zu trennen).
- Die übrigen Grenzen von 1.52.0 gelten weiter; offene Orakel-Befunde in `TODO.md`.

## [1.52.0] - 2026-11-26

Network Time Machine, Phasen D bis F: Der Tab „Zeitreise“ zeigt den **Zustand des Netzes zu
einem Zeitpunkt**, **vergleicht zwei Zeitpunkte**, **exportiert** die Marken eines Fensters
(nur Administratoren) und **springt in den Tab**, der einen Eintrag zeigt. Weiterhin ist die
ganze Time Machine **standardmäßig aus**; ausgeschaltet keine Wirkung und **kein
zusätzlicher Router-Aufruf** (Test vergleicht die Aufrufliste zweier Polls mit allem an und
allem aus). Alles stammt aus dem eigenen Verlauf und aus Lesefunktionen vorhandener Module;
Erschlossenes ist als „abgeleitet“ gekennzeichnet, Unsicheres heißt ausdrücklich „unbekannt“
mit Grund, nie geraten. **Wer die Time Machine eingeschaltet hat, bekommt mit dem Update eine
erweiterte Datei** `.storage/openwrt_router.time_machine` (Speicher 1.2: `minor_version`
1 → 2, nur die Schlüssel `seen`, `clients_cov`, `lost` und, wenn nötig, `lost_routers` kommen
hinzu, geschrieben beim nächsten Speichern); eine 1.51.0-Datei lädt unverändert. Zurück auf
1.51.0 (vom Review bestätigt): Die Datei lädt ohne Verlust, die zusätzlichen Schlüssel
bleiben stehen, bis 1.51.0 selbst speichert. Zustand und Vergleich sind darum
**erst für Zeiten ab dem Update bekannt, davor „nicht aufgezeichnet“**. Bei ausgeschalteter
Time Machine wird die Datei weder gelesen noch geschrieben. Entwicklerdoku:
`docs/time-machine.md`, Abschnitte 20 bis 25. Panel-Version `20261126-timemachine9`.

### Hinzugefügt

- **Route `GET …/timemachine/state?at=…`** (Zustand zum Zeitpunkt): je Router erreichbar,
  Rolle, Uplink, Kanal und Breite je Funk, dazu laufende Ausfälle und Lücken, offene
  NI-Vorfälle, Stundenwerte von Traffic (WAN) und WiFi RF (je Band), für Administratoren die
  neueste behaltene Konfigurationsversion und (bei eingeschalteten Client-Verläufen) die
  Clients je Access Point mit Cursor. Rekonstruiertes trägt `derived: true`, Unsicheres ist
  unbekannt mit festem Grund (Zufalls-Orakel-Test).
- **Route `GET …/timemachine/compare?t1=…&t2=…`**: nur die Unterschiede je Router, Marken
  dazwischen je Gruppe, geöffnete und behobene Vorfälle, Versionen dazwischen; höchstens
  14 Tage Abstand.
- **Route `GET …/timemachine/export`** (nur Administratoren): Marken eines Fensters als
  JSON-Datei, ohne Namen und ohne Client-Marken, höchstens 5000 je Seite mit Cursor; jeder
  Export steht im Audit (`time_machine.exported`), ohne Audit kein Export (503).
- **Ein Client über Module**: Audit-Einträge von Security Center, Traffic und WiFi RF werden
  dem TM-Client zugeordnet, über die prozessinterne Funktion „Pseudonym für MAC“ des jeweiligen
  Moduls, nie durch Vergleich der `cli_`-Werte.
- **Sprungziele**: dokumentierte Abbildung `ref.module`/`ref.type` (+ `kind`) → Tab und
  Objekt (`tm_sources.JUMP_TARGETS`); Test, dass jede erzeugte Kombination ein Ziel oder
  ausdrücklich keines hat. `/state` und `/compare` tragen an Vorfällen und Versionen `target`.
- **Tab „Zeitreise“, Umschalter „Zeitleiste | Zustand | Vergleich | Client-Sitzungen“**
  (Client-Sitzungen nur für Administratoren). Bei 360 px zwei Reihen mit je zwei 40 px hohen
  Chips, bei 768 und 1280 px eine Reihe mit 32 px (Test). Jede Ansicht lädt nur, solange sie
  sichtbar ist, behält ihren Zustand beim Umschalten und verwirft veraltete Antworten.
- **Ansicht „Zustand“**: Feld für Datum und Uhrzeit (Ortszeit, Vorgabe jetzt), „Jetzt“,
  „−1 h“, „−24 h“, Router-Auswahl; lädt kurz nach einer Eingabe und bei „Jetzt“ höchstens alle
  60 s, solange die Seite sichtbar ist. Je Router eine Karte mit Erreichbar, Rolle, Uplink und
  Funk; ein unbekannter Wert steht als „unbekannt“ mit seinem Grund (gedämpft, nie grün oder
  rot), „nicht erreichbar“ in Warnfarbe und als Wort, Erschlossenes mit „abgeleitet“ (Tooltip
  erklärt es). Abschnitte: laufende Ausfälle und Lücken, offene Vorfälle, Verkehr und
  Funkauslastung der Stunde, für Administratoren Konfigurationsversionen und verbundene
  Clients (Zahl je Router, „Weitere laden“). Ist für den Zeitpunkt nichts bekannt, steht nur
  ein Kasten mit dem Grund (nicht aufgezeichnet, außerhalb der 14 Tage, HA lief nicht, nicht
  beobachtet, verdrängt). Fehler in Worten am Feld (z. B. „Der Zeitpunkt liegt in der Zukunft.
  Bitte einen früheren wählen.“). „In der Zeitleiste zeigen“ öffnet die Zeitleiste mit einem
  eigenen Fenster ±30 min.
- **Ansicht „Vergleich“**: „Von“/„Bis“, Schnellwahl (letzte Stunde, 24 Stunden, 7 Tage),
  Router-Auswahl; je Router eine Tabelle „Merkmal | Vorher | Nachher“ (bei schmaler Breite
  Karten), Geändertes mit „geändert“ (bei Clients „von 2 auf 1 (−1)“), Unverändertes hinter
  „Unverändertes zeigen“, Unbekanntes ohne Farbe mit Grund. Ein Hinweisband, wenn zu einem der
  Zeitpunkte nichts bekannt ist; „Ereignisse dazwischen“ mit Zahl je Art und Sprung in die
  Zeitleiste, Vorfälle, für Administratoren Konfigurationsänderungen; Einträge anderer Module
  dazwischen als „Dazu n Einträge aus anderen Modulen.“ (bei gekürzter Zählung „mindestens n“).
  Der Satz „Zwischen diesen Zeitpunkten hat sich nichts geändert.“ steht nur, wenn beide
  Zeitpunkte bekannt sind, kein Merkmal unbekannt ist, dazwischen nichts geschah und alle
  anderen Module gelesen wurden und leer sind; ließ sich eine Quelle nicht lesen, steht „Ob
  dazwischen etwas geschah, ist unbekannt: Eine Quelle ließ sich nicht lesen.“ mit ihrem Namen.
  „Noch nicht verfügbar“ nennt wie im Zustand den Grund.
- **Zeitleiste**: fünfter Fensterzustand „Eigenes Fenster“ („Fenster: 21.11. 13:30 – 14:30“,
  „×“ zurück zu 24 Stunden, ohne automatisches Nachladen); für Administratoren ein Auswahlfeld
  „Client“ (sendet `client=tmc_…`), ein Klick auf ein Client-Kürzel setzt diesen Filter, und
  „Exportieren“ mit Bestätigung im Tab („Der Export enthält die Marken des gewählten
  Zeitfensters ohne Namen und ohne Client-Verläufe. Er wird im Audit-Protokoll vermerkt.“),
  Speichern als Datei (Blob, kein Token in einer URL), „Weitere Seite exportieren“ bei einem
  gekürzten Export, 503 als „Export nicht möglich: Das Audit-Protokoll ist nicht verfügbar.“
- **Sprünge „Im Tab … öffnen →“** an Marken, Vorfällen und Versionen: Security Center (wählt
  den Vorfall aus), Konfiguration (wählt den Router der Version), WiFi Intelligence,
  Netzwerkdiagnose und Traffic Analytics (öffnen den Tab). Eine Schaltfläche, per Tastatur
  erreichbar; keine für Einträge ohne Ziel, für die Zeitreise selbst oder für einen Tab, den
  der Benutzer nicht hat. Nach dem Sprung liegt der Fokus auf dem Reiter des Ziel-Tabs.

### Geändert

- Time-Machine-Speicher Version 1.2 (additiv: `seen`, `clients_cov`, `lost`, `lost_routers`);
  eine 1.51.0-Datei lädt unverändert, die Zeit davor gilt als nicht aufgezeichnet.
- Review vor dem Release (Backend, je ein Test über die echten Schreibwege, ohne die Korrektur
  rot; dazu das Zufalls-Orakel des Reviews mit festen Startwerten in der Suite):
  - Springt die Uhr um mehr als 300 s **zurück**, ist nur die doppelt belegte Zeit
    „unbekannt“ mit dem neuen Grund `clock_shift`; die Zeit davor bleibt bekannt. Erkannt
    wird der Sprung jetzt auch beim Poll; die Marke trägt `lead_s` (Sekunden seit der
    Prüfung davor, die Grenze der doppelten Zeit). Bis die Wanduhr die alte Zeit überholt
    hat, verfolgt die Engine nichts (auch nicht nach einem Neustart in dieser Zeit). Ein
    Sprung vor macht nichts unbekannt.
  - Uplink- und Rollenwechsel: die Unsicherheit zählt ab dem ersten Poll, der den neuen Wert
    sah (Marken-Parameter `since`), auch über fehlgeschlagene Polls hinweg; ein noch
    unbestätigter Wechsel macht Uplink und Rolle „jetzt“ unbekannt (`settling`).
  - „Verlauf löschen“, Neuladen eines Routers und Neustart setzen laufende Ausfälle
    (auch den LAN-Ausfall), Lücken und aus gebliebene Funks fort; vorher zeigte ein noch
    ausgefallener Router danach „erreichbar“.
  - Ein verdrängter laufender Ausfall macht die Zeit bis zu seinem Ende unbekannt (vorher
    „erreichbar“).
  - LAN-Ausfall der ganzen Flotte: die Marke beginnt, wenn der letzte Router ausfiel, nicht
    beim ersten einzelnen Ausfall; jeder Router ist erst ab seinem eigenen ersten
    fehlgeschlagenen Poll „nicht erreichbar“, auch bei einer zurückdatierten Marke aus
    1.51.0.
  - „Verlauf löschen“ vergisst einen aus gebliebenen Funk nicht mehr.
  - Nach einem Neustart ist ein Router erst ab seinem ersten erfolgreichen Poll
    „erreichbar“; eine kurze Lücke davor wird nicht mehr verworfen.
  - Der Funk-Block sagt nur noch `ok`, wenn er vollständig ist; ein über einen Neustart aus
    gebliebener Funk macht ihn `partial`.
  - Vergleich: Marken zählen im Fenster der Zeitleiste (`t1 ≤ ts < t2`); neues Feld
    `changes.other_sources` zählt die Einträge der anderen Quellen dazwischen.
  - Client-Liste bleibt `partial` (`flapping`), solange ein Client über der Tagesgrenze
    ohne Session verbunden sein kann, auch über Mitternacht. War seine letzte gedeckelte
    Marke ein Trennen (neuer Parameter `gone`, „zuletzt getrennt“), endet `partial` mit der
    Marke; auch ein späteres Trennen beendet es.
  - Zweites Review: das erweiterte Zufalls-Orakel des Reviewers (Uhrsprünge, Neustarts an
    beliebiger Stelle, Flottenausfälle, Löschen, Verdrängung, aus gebliebene Funks; 14 feste
    Startwerte) und ein Messtest für die Zeit vor einem Uhrsprung sind fester Teil der Suite.
  - Ein Fehler beim Lesen von Traffic oder WiFi RF macht nur diesen Teil `unreadable` und
    die Antwort `partial` (vorher Fehler 500).
  - Export: Client-Marken fallen schon in der Abfrage weg, eine Seite fasst bis zu 5000
    Marken ohne Client (vorher 1675 bei 64 Routern); die Schleife gibt alle 1000 Marken ab
    (längster Block 4 ms statt bis 24 ms).
  - „Router entfernen“ macht nur den Verlauf der Router unbekannt, deren Marken ihn nannten,
    nicht mehr den der ganzen Flotte.
- Review vor dem Merge (Panel, Browser-Prüfung), je mit Test:
  - Die Zeiten mit Datum (laufende Ausfälle im „Zustand“, Block „Läuft seit vor dem
    Zeitfenster“) haben die breite Zeitspalte und werden ab 920 px Listenbreite zu Karten;
    vorher brach das Jahr in der 5em-Spalte um. Ein Strukturtest prüft jede Marke mit Datum
    über die Kaskade und ist mit der alten Regel rot.
  - Export-Bestätigung: `aria-modal`, Beschreibung über den Text, Fokus beim Öffnen auf
    „Abbrechen“, Escape bricht ab, Tab bleibt im Dialog, danach Fokus zurück auf
    „Exportieren“. Tab und Umschalt+Tab laufen auch im Shadow DOM des Panels im Kreis (der
    fokussierte Knopf wird aus der Wurzel des Dialogs gelesen, nicht aus `document`). Nach dem Export „n Client-Einträge sind nicht enthalten.“
  - Client-Kürzel: Tooltip „Name · tmc_…“ (ohne Namen nur das Pseudonym); der Client-Filter
    ist am Handy mindestens 24 px hoch und hat den Fokusring des Tabs.
  - Ein Grund steht beim Funk eines ausgefallenen Routers nur einmal; ein über einen
    Neustart aus gebliebener Funk heißt „Nicht alle Funkmodule sind bekannt: Eines blieb über
    einen Neustart aus.“, ein nicht lesbarer Teil „Konnte nicht gelesen werden.“
  - Unter „Jetzt“ folgt das Feld der geladenen Zeit (vorher alte Zeit nach dem Zurückkehren).
  - Zeitumstellung: Eine Uhrzeit der übersprungenen Stunde ist ein Fehler am Feld („Diese
    Uhrzeit gibt es wegen der Zeitumstellung nicht.“), eine der doppelten Stunde gilt als die
    erste, mit Hinweis.
  - Uplink- und Rollenwechsel zeigen „zuerst gesehen HH:MM:SS“; der Grund `clock_shift`
    hat Satz und Kurztext; die Parameter `lead_s` und `gone` haben Texte.
- Zweite Browser-Prüfung vor dem Merge (Panel), je mit Test, in Chrome bei 360 und 1280 px
  nachgeprüft:
  - Export ohne Marke: Hat die Antwort weder Marken noch laufende Intervalle (Zeitreise läuft
    nicht oder ist aus, nichts im gewählten Fenster), speichert das Panel **keine Datei** mehr
    und sagt warum, z. B. „Nichts zu exportieren, es wurde keine Datei gespeichert. Die
    Zeitreise läuft gerade nicht.“ oder „… Im gewählten Zeitfenster gibt es mit den gewählten
    Filtern keine exportierbaren Marken.“ Vorher wurde eine leere Datei gespeichert und
    „Export gespeichert.“ gemeldet. Ein Export mit Marken bleibt unverändert.
  - Export-Bestätigung: Nach einem Klick oder Tippen auf ihren Text bleiben Tab und
    Umschalt+Tab im Dialog und Escape schließt ihn (Fokus zurück auf „Exportieren“); vorher
    fiel der Fokus auf die Seite, Umschalt+Tab verließ den Dialog und Escape wirkte nicht. Der
    Dialog nimmt den Fokus eines Klicks selbst an (nicht in der Tab-Reihenfolge); fällt er
    doch auf die Seite, gilt dieselbe Tastenregel, solange der Dialog offen ist.
- Traffic und WiFi RF: neue reine Lesefunktionen `window_at` und `client_ref_for_mac`,
  Security Center: `client_ref_for_mac` (Test: gleiche Ausgaben und Zustände mit und ohne
  Aufruf).
- Security Center und Konfiguration lesen beim Start einen Sprung aus der Zeitreise
  (Registry `openEnterpriseTab`); ohne Sprung starten sie unverändert (Test).
- Lange Namen ohne Leerzeichen brechen in schmalen Spalten zwischen Buchstaben um; in den
  Zeilen (Zeitleiste, Block, Sitzungen, Clients) stehen Router- und Client-Namen auf höchstens
  zwei Zeilen mit dem vollen Namen im Tooltip, in Karten ganz.
- Fehler in einer Time-Machine-Route werden nur noch mit Typ und Datei:Zeile geloggt, ohne
  Traceback (dessen Meldung könnte Daten tragen).
- Audit-Einträge der Art `security_event` führen in keinen Tab mehr (vorher Security).
- Behoben: Ein `min_severity`-Filter entfernt nicht mehr beide Einträge eines Ereignisses
  (eigene Marke und NI-Doppel); Test mit einem echten NI-Ereignis der Doppel-Regel.

### Bekannte Grenzen

- Zustand und Vergleich erst für Zeiten ab dem Update (davor „nicht aufgezeichnet“) und
  höchstens 14 Tage zurück.
- Kein WAN-Zustand zum Zeitpunkt (der eigene Verlauf hält ihn nicht); Traffic und
  Funkauslastung nur als Stundenwerte, soweit die Module sie halten.
- Die Versionen sind die neuesten *behaltenen*, nicht zwingend die zu dem Zeitpunkt laufende
  Konfiguration; die Zahl „neue Versionen“ im Vergleich zählt Versionen, nicht geänderte
  Einstellungen.
- Der Export enthält keine Client-Verläufe und berücksichtigt den Client-Filter nicht.
- Nach einem Rücksprung der Uhr zeichnet die Zeitreise nichts auf, bis die Uhr die alte
  Zeit überholt hat (bei einer Stunde Rücksprung rund eine Stunde „nicht aufgezeichnet“).
- Nach einem Absturz kann ein Uplink- oder Rollenwechsel fehlen, der kurz vor dem letzten
  Speichern begann; zwei Funks auf demselben Band können bei einem Kanaltausch verwechselt
  werden. Beides findet das Orakel nur bei einzelnen Startwerten; offen.
- „Client vergessen“ senkt die Client-Zahlen der Vergangenheit, ohne das zu markieren.
- Sprünge in WiFi Intelligence, Netzwerkdiagnose und Traffic Analytics öffnen nur den Tab;
  Einträge der Network Intelligence führen in keinen Tab.
- Kein Link aus der Topologie in die Zeitreise (die Topologie kennt die Router-Kennungen
  `rtr_…` nicht).
- **Nicht an einer echten Instanz und nicht auf Routern geprüft**; alle Aussagen stammen aus
  Tests mit Mocks.
- Der Tab wurde vor dem Merge headless in Firefox bei 360, 768 und 1280 px geprüft (Testserver mit nachgebildeten Antworten). Das Panel hat kein eigenes helles Design und bleibt auch im hellen HA-Thema dunkel. Nicht an einer echten Instanz geprüft.

## [1.51.0] - 2026-11-21

Network Time Machine, Phasen B und C: Die Zeitreise hat einen **eigenen Verlauf, der
HA-Neustarts übersteht**, und **Client-Verläufe hinter einem eigenen Schalter**, der
standardmäßig aus ist. Weiterhin ist die ganze Time Machine **standardmäßig aus**; wer
nichts einschaltet, bekommt keinen Store-Schreibvorgang, keinen Listener, keine Aufgabe, keinen
Router-Aufruf und keine Entität (Test). Sichtbar ändert sich trotzdem: zwei neue Aktionen
(„Client vergessen“, „Verlauf löschen“; bei ausgeschalteter Time Machine antworten sie mit
einem Fehler), ein Kästchen mehr im Optionen-Dialog („Client-Verläufe“), und beim Speichern
des Optionen-Dialogs bei ausgeschalteter Time Machine sowie beim Entfernen eines Routers wird
die Datei `.storage/openwrt_router.time_machine` einmal gelesen (geschrieben nur, wenn sie
Client- bzw. Router-Marken enthält; ohne Datei wird nichts geschrieben). **Wer die Time Machine
schon in 1.50.0 eingeschaltet hat, bekommt mit dem Update automatisch den dauerhaften Verlauf
auf der Festplatte:** Datei `.storage/openwrt_router.time_machine`, höchstens 2,5 MB, 14 Tage,
ohne Client-Verläufe (deren Schalter ist aus). **Kein zusätzlicher Router-Aufruf:** Der Verlauf entsteht
nur aus den Coordinator-Daten und den Ereignissen vorhandener Module (Test vergleicht die
Aufrufliste zweier Polls mit allem an und allem aus). Gespeichert werden feste Codes, Zahlen,
Router-Kennungen `rtr_…`, Zeitpunkte und bei Clients ein Pseudonym `tmc_…`; **nicht**
gespeichert werden MAC- und IP-Adressen, Hostnamen, SSIDs, Netdev-Namen und freie Texte.
Grenzen: 14 Tage Aufbewahrung, Kontingente Infrastruktur 3000 / Verweise 2000 / Clients
10000 Marken, die einander nie verdrängen, höchstens 200 Marken je Client und Tag, Datei
höchstens 2,5 MB (voller Speicher gemessen 1,63 MB). Entwicklerdoku: `docs/time-machine.md`,
Abschnitte 14.3 und 15–19. Panel-Version `20261121-timemachine5`.

### Hinzugefügt

- **Eigener Verlauf (Phase B).** Bei eingeschalteter Time Machine ein eigener Speicher
  `openwrt_router.time_machine` mit Router-Ausfällen und Flottenausfällen als Intervall mit
  Ende, Beobachtungslücken, HA-Lücken (sauber/unsauber), Kanal- und DFS-Wechseln, fehlenden
  Funkmodulen, Uplink- und Rollenwechseln, Änderungen des Konfigurations-Fingerabdrucks,
  Verweisen auf Audit-Einträge (bleiben sichtbar, wenn der Audit-Ring sie verdrängt hat),
  Uhrsprüngen und täglichen Checkpoints. Verzögertes, gebündeltes Schreiben (höchstens alle
  5 min, plus ein Lebenszeichen alle 15 min); eine kaputte oder neuere Datei bleibt als `.bak`,
  offene Intervalle enden nach einem Neustart als „Ende unbekannt“. Ein voller Speicher
  verdrängt zuerst abgeschlossene Marken, laufende Ausfälle und Sitzungen zuletzt.
- **Client-Verläufe (Phase C)** hinter dem eigenen Schalter `time_machine_clients`
  (Standard aus, einer für alle Router): Sitzungen je Client mit Router, Band, Wechseln und
  Trennungen aus der Client-Stabilität. Hostname nur für Administratoren und nur, solange die
  Client-Stabilität den Client kennt (nie gespeichert); über 200 Marken je Client und Tag
  wird zusammengefasst. **Ausschalten löscht alle gespeicherten Client-Verläufe sofort.**
- **Route `GET …/enterprise/timemachine/sessions`** (nur Administratoren): Sitzungen, die ein
  Fenster überlappen, Filter `client`, `router_id`, Blättern über `cursor`/`next_cursor`
  (`next_until` für ältere Clients).
- **Blättern mit Cursor** (Zeitleiste und Sitzungen, additiv): Parameter `cursor`, Feld
  `next_cursor` (`<ms>` oder `<ms>:<id>`, mit demselben Fenster zurückschicken). Damit geht
  auch dann nichts verloren, wenn eine Millisekunde mehr Marken als `limit` hält (z. B.
  Hunderte Sitzungen, die beim Einschalten zugleich beginnen; Test: 280 von 280 bei `limit`
  200). Ohne Cursor bleibt `next_until` wie in 1.50.0 und sagt dann ehrlich `truncated: true`.
- **Zeitleiste:** neue Quellen `tm_index`, `tm_refs` (nur Admins), `tm_clients` (nur Admins);
  additive Felder je Marke `code`, `end`, `end_state`, `client`, `client_name`, `peers`,
  `spans_in` und je Quelle `duplicates`; Grund `clients_off`. Intervalle, die vor dem Fenster
  begannen und hineinreichen, kommen nur mit dem neuen Parameter `spans=1` im eigenen Feld
  `spanning` (höchstens 200, `spanning_truncated`, nicht auf `limit` angerechnet), sonst nie.
  Doppelte werden entfernt: das Audit gewinnt über seinen Verweis; ein NI-Ereignis fällt nur
  weg, wenn der eigene Verlauf dieselbe Art am selben Router in zeitlicher Nähe (180 s, bei
  Ausfällen das ganze Intervall) hält; im Zweifel bleibt es. `v` bleibt 1.
- **Tab „Zeitreise“:** Quellen „Eigener Verlauf“, „Verweise“, „Client-Verläufe“ (die beiden
  letzten für Nicht-Admins gesperrt), Zusatz „· n doppelt“; Dauer von Intervallen („Dauer
  4 min 12 s“, „seit 14:03, noch offen“, „Ende unbekannt“). Die erste Seite fragt mit
  `spans=1`; was vor dem Fenster begann und noch hineinreicht (`spanning`), steht oben im
  eigenen Block **„Läuft seit vor dem Zeitfenster“** mit Datum und Uhrzeit des Beginns und
  der bisherigen Dauer („noch offen, bisher 2 Tage 3 Std.“, „Dauer …“, „Ende unbekannt“);
  bei `spanning_truncated` der Satz „Weitere laufen seit vor dem Zeitfenster; Zeitfenster
  oder Filter enger wählen.“ Der Block bleibt beim Nachladen stehen und wird nur von einer
  neuen ersten Seite ersetzt; bei schmaler Liste wird er wie die Liste zu Karten. **„Ältere laden“** blättert mit `cursor=<next_cursor>` im
  selben Fenster und mit denselben Filtern (ohne `spans`), bis `next_cursor` fehlt; nie mehr
  über `until=next_until`. Ein abgelehnter Cursor (400, Feld `cursor`) erscheint als „Die
  Stelle zum Weiterblättern liegt nicht mehr im Zeitfenster. Bitte „Aktualisieren“.“;
  „Ältere laden“ ist dann ausgeblendet, bis eine neue erste Seite geladen ist.
  Titel für alle Arten des eigenen Verlaufs (32 neue, Test); Clients als „Client <Name>“ oder
  „Client ·a1ce4d“, nie als MAC, das volle Pseudonym `tmc_…` steht im Tooltip (für „Client
  vergessen“ mit `client`); Wechsel „von Router 1 nach Router 2“; Art-Chip „Clients“. Neue
  Ansicht **„Client-Sitzungen“** nur für Administratoren (Umschalter „Zeitleiste |
  Client-Sitzungen“): Zeitfenster, Router und Client wählbar, nach Tagen gruppiert, Beginn,
  Dauer bzw. „noch verbunden“, Client, Router (lange Namen in der Zeile höchstens zwei Zeilen,
  voller Name im Tooltip, in Karten ganz), Band und Wechsel, Karten bei schmaler Breite,
  „Ältere laden“ (ebenfalls mit Cursor), alle Zustände (aus, Client-Verläufe aus, nicht
  verfügbar mit Grund „Die Aufzeichnung läuft gerade nicht.“ bzw. „Der gespeicherte Verlauf
  wird noch geladen.“, leer, Fehler). Hinweis „Viele neue Einträge: Die Liste beginnt neu.“,
  wenn eine Aktualisierung die geladenen älteren Seiten nicht erreicht, und „Quellen
  (neueste Seite)“ nach „Ältere laden“. Im Tab ein eigener, deutlich sichtbarer Fokusrahmen
  (7,3:1 auf dem Chip-Hintergrund, Test); die anderen Tabs bleiben unverändert.
- **Aktionen** `openwrt_router.time_machine_forget_client` (genau eines von `mac` oder dem
  Pseudonym `client`; mit dem Pseudonym landet keine MAC in HAs eigenem Protokoll oder
  Recorder) und `openwrt_router.time_machine_clear_history` (`clients_only`), nur für
  Administratoren; der Tab bietet sie nicht an. Ein gerade verbundener Client wird nach dem
  Vergessen ab seinem nächsten Verbinden oder Wechsel wieder aufgezeichnet. Nach jedem
  Löschen von Client-Daten werden auch die Kopien `.bak`/`.corrupt.*` der Datei gelöscht.
- **Router entfernen** löscht seine Marken aus dem eigenen Verlauf (wie bei der Network
  Intelligence); alte Kopien `.bak`/`.corrupt.*` der Datei bleiben dabei für eine
  Wiederherstellung liegen und können Marken des entfernten Routers enthalten.
- Diagnose: Schalter, Zähler und Grenzen des eigenen Verlaufs.

### Geändert

- **Ausschalten der Time Machine löscht die Client-Verläufe**, auch wenn der Schalter
  „Client-Verläufe“ an bleibt und auch, wenn gerade kein Verlauf läuft (vorher blieben sie dann
  in der Datei). Gelöscht werden alle Marken mit Client-Pseudonym; Ausfälle, Lücken,
  Änderungen, Verweise und Checkpoints bleiben. Der Optionen-Dialog sagt das (de/en).
- **Lesegrenze der NI-Vorfälle:** an die tatsächliche Zahl gespeicherter Vorfälle gebunden;
  sie werden ganz gelesen, auch wenn mehr aktive und bestätigte Vorfälle gespeichert sind als
  die Obergrenze für behobene (Test).
- Tab: der Hinweis zu ausgeblendeten Client-Ereignissen verspricht keine „spätere Version“
  mehr, sondern nennt bei ausgeschalteten Client-Verläufen den Weg in die Optionen.
- `client_engine.py` / `client_history.py`: Beobachter für Übergänge und Vergessen
  (`add_transition_listener`); ohne Beobachter unverändert, mit Beobachter gleiche Buchungen
  (Test), Fehler eines Beobachters erreichen die Historie nicht.
- `net_engine.py`: schreibgeschützte Eigenschaft `topology`.
- Die wirkungslose Konstante `SOURCE_MARK_CAP` und ihr Diagnosewert `source_mark_cap` sind
  entfernt.

### Bekannte Grenzen

- **Solange die Time Machine aus ist, wird nichts gekürzt:** Der Verlauf von Ausfällen und
  Änderungen bleibt in der Datei, bis sie wieder eingeschaltet wird (dann sofort auf 14 Tage
  gekürzt) oder „Verlauf löschen“ läuft.
- Offene Intervalle werden nicht nach 14 Tagen gekürzt.
- Mehr als 200 Intervalle, die ins Fenster reichen: der Rest fehlt (`spanning_truncated`).
- Waren beim HA-Start alle Router unerreichbar, endet die HA-Lücke beim Einrichten der
  Integration; die Zeit bis zum ersten geladenen Router ist eine Beobachtungslücke
  (`unloaded`), ein LAN-Ausfall darin wird nicht erkannt.
- Nicht rückwirkend: Was vor dem Einschalten geschah, steht nur in den Phase-A-Quellen.
- Client-Sitzungen nur, solange die Client-Stabilität läuft; Hostnamen nur aus ihr.
- „Client vergessen“ löscht nur im Verlauf der Time Machine, nicht in anderen Modulen oder im
  HA-Recorder.
- Nach einem Absturz ist der Beginn der HA-Lücke nur auf etwa 15–20 min genau.
- **Nicht an einer echten Instanz und nicht auf Routern geprüft**; alle Aussagen stammen aus
  Tests mit Mocks. Der Tab wurde vor dem Merge dreimal headless in Firefox bei 360, 768 und
  1280 px geprüft (dunkles Thema, Testserver mit nachgebildeten Antworten); das helle Thema
  und eine echte Instanz nicht.

## [1.50.0] - 2026-11-21

Network Time Machine, Phase A: eine Zeitleiste, die die Ereignisse vorhandener Module auf eine
Achse legt, als Lese-Schnittstelle und als Enterprise-Tab „Zeitreise“. **Standardmäßig aus,
ein Schalter für alle Router.** Kein eigener Speicher, kein zusätzlicher Router-Aufruf (Test
vergleicht die Aufrufe zweier Polls mit Time Machine an und aus), kein Listener, keine
Hintergrundaufgabe, keine Entitäten und keine Client-Marken. Entwicklerdoku:
`docs/time-machine.md`. Panel-Version `20261121-timemachine2`.

### Hinzugefügt

- **Route `GET /api/openwrt_router/enterprise/timemachine/timeline`.** Liest bei jeder Anfrage
  Audit-Log des Enterprise Core, Konfigurationsversionen, Ereignisse und Vorfälle von Network
  Intelligence und die Zeitleiste des Security Center über deren öffentliche Lesefunktionen,
  rechnet sie in Marken um und gibt sie neueste zuerst zurück. Abfrage `from`, `until`
  (halboffen, Standard 24 h, höchstens 14 Tage), `source`, `router_id`, `kind`,
  `min_severity`, `limit` (Standard 200, höchstens 500); jeder Schlüssel höchstens einmal,
  unbekannte werden abgelehnt (400 ohne Echo). Jede Quelle wird bis zur Kapazität ihres
  Speichers ganz gelesen (Ausnahme: Konfigurationsversionen, 500), Rechte, Filter und
  Seitengröße wendet die Zusammenführung an. Blättern über `next_until` auf einem
  Millisekunden-Raster, ohne Marken desselben Zeitstempels zu teilen, ohne Doppel und ohne
  Lücken; eine gekürzte Quelle hält die Seite an ihrer Kante an, ist nie `empty` und sagt
  `cut` (`next_page` / `unreachable`). Je Quelle Zustand (`ok`, `empty`, `off`,
  `unreadable`) mit festem Grund und Zeitbudget von 2 s (in den Schleifen des Adapters
  geprüft); eine fehlerhafte Quelle macht die Antwort `partial`, nie die ganze Anfrage
  kaputt. Administratoren sehen alles; andere
  Benutzer nur bei freigegebenem Topologie-Panel und dann nur Infrastruktur, Funk, Topologie
  und Störungen, ohne Audit-Log und Konfigurationsversionen; Zustand, Zahl und ältester
  Zeitpunkt je Quelle gelten nach den Rechten. Keine MAC- oder IP-Adressen,
  Hostnamen, SSIDs oder WLAN-Netdev-Namen in Antworten, Logs oder Diagnosedaten; Ereignisse
  eines einzelnen Clients werden weggelassen und nur für Administratoren gezählt
  (`omitted_client_marks`, für andere Benutzer 0).
- **Enterprise-Tab „Zeitreise“** (nach Traffic Analytics). Zeitfenster 1 Stunde, 24 Stunden,
  7 oder 14 Tage; Filter nach Quelle, Schwere und Router, dazu Art-Chips, die nur die
  geladenen Marken filtern („x von y Marken“). Je Quelle ein Zustand in Worten („12 Marken“,
  „leer“, „aus“ mit Grund, „Quelle nicht lesbar“ mit Grund, „gekürzt“, „Älteres nicht
  abrufbar“); Quellen, die nur
  Administratoren lesen dürfen, sind für andere Benutzer gesperrt. Marken neueste zuerst nach
  Kalendertagen in Ortszeit (Heute, Gestern, Wochentag mit Datum), mit Uhrzeit (UTC-Zeit im
  Tooltip), Schwere als Punkt und Wort, Art, deutschem Titel für jeden Code, den das Backend
  erzeugen kann (Test), Kennzahlen, Router und Quelle. „Ältere laden“ blättert über
  `next_until`; ein Abschnitt mit nur ausgeblendeten Einträgen sagt das und bietet „Ältere
  laden“ an. Aktualisiert sich nur bei sichtbarem Tab höchstens alle 60 s; eine
  Aktualisierung während „Ältere laden“ lässt keine geladenen Marken verschwinden. Unter der
  Breite einer Zeile werden Marken zu Karten, ohne seitliches Scrollen bis 360 px.
- **Option „Network Time Machine für alle Router“** (`time_machine_enabled`, aus) in den
  Router-Optionen; Speichern schreibt den Wert in alle Router-Einträge und lässt deren übrige
  Optionen unverändert. Aus antwortet die Route `status: off` und liest keine Quelle; der
  Tab zeigt dann nur den Hinweis mit dem Weg zum Schalter.
- **Diagnose-Block `time_machine`**: Schalter, Grenzen, Zustand und Markenzahl je Quelle der
  letzten 24 h und Zähler der Anfragen; nichts Persönliches. Aus nur `{"enabled": false}`.

### Behoben

- **Konfigurationsmanager:** Nach einem HA-Neustart zeigte die Drift-Zusammenfassung den
  ältesten statt den neuesten Audit-Eintrag.
- **Audit-Protokoll:** Ein gesprächiges Modul verdrängt auf dem allgemeinen Ring keine
  Einträge anderer mehr. Jeder Besitzer hat einen festen Anteil (Core 400, je Modul 100);
  verdrängt wird zuerst der älteste Eintrag eines Besitzers über seinem Anteil. Verdrängte
  Einträge werden gezählt (`evicted_general`, je Besitzer `general_evicted`).
- **Enterprise Core:** Die Beschreibung von `events` stimmt wieder: Einträge kommen vom
  ältesten zum neuesten, `limit` behält die neuesten.

### Bekannte Grenzen

- Die Zeitleiste liest nur, was die Module selbst behalten. Ausfälle und Kanalwechsel vor
  einem HA-Neustart fehlen deshalb, bis Phase B einen eigenen Verlauf bringt.
- Keine Client-Marken; Ereignisse einzelner Clients werden nur gezählt.
- Konfigurationsänderungen erscheinen nur als Anzahl und Referenz, ohne Inhalt.
- Mehr Marken mit demselben Zeitstempel (Millisekunde) als `limit` werden abgeschnitten
  (`truncated`).
- Konfigurationsversionen: höchstens 500 je Anfrage und ohne `until`; liegen mehr als 500
  zwischen `from` und jetzt, sind die älteren nicht erreichbar (`cut: unreachable`).
- Das Zeitbudget von 2 s unterbricht die synchronen Lesefunktionen der Quellmodule nicht;
  es greift erst in den Schleifen des Adapters.
- Modulschlüssel des Enterprise Core werden weiterhin nur nach Namen vergeben.
- Nur mit Tests und Mocks geprüft, nicht auf Routern und nicht in einer laufenden HA-Instanz.
  Den Tab hat die Prüfung vor dem Merge headless in Firefox mit Testantworten bei 360, 768 und
  1280 px angesehen, auch nach den Korrekturen (Kontrast gesperrter Chips, Kartenansicht ab
  860 px, Quellspalte).
- Network-Intelligence-Vorfälle: Bei mehr als 500 offenen Vorfällen liegt der Speicher über der
  Lesegrenze; die übrigen fehlen dann und die Quelle sagt `cut: unreachable`.
- Bringt eine Aktualisierung mehr neue Marken als eine Seite, beginnt die Liste im Tab neu;
  zuvor nachgeladene ältere Seiten müssen erneut geladen werden.

## [1.49.4] - 2026-11-21

Behebt die fehlenden Traffic-Sensoren am Gateway und kleine Restpunkte nach 1.49.3:
MAC-Adressen in freiem Text, fehlende deutsche Texte im Traffic-Tab, ein unbenutztes
Frontend-Paket und ein Test, der die unique_ids eines Gateways festhält. Keine neuen
Router-Rechte. Bei ausgeschaltetem Traffic-Modul macht ein Poll dieselben Router-Aufrufe wie
1.49.3; mit eingeschalteter Traffic-Option `traffic_sysfs_fallback` entfallen Lesezugriffe für
inaktive Schnittstellen (unter „Behoben“). Keine bestehende unique_id geändert (für die im
Test abgedeckten Entitäten mit 1.49.3 abgeglichen); mit eingeschaltetem Traffic entstehen am
Gateway die Router-Sensoren neu. Panel-Version `20261121-review2`.

### Geändertes Verhalten, das Nutzer bemerken

- **MAC-Adressen in Meldungen werden geschwärzt.** Freitext des Enterprise Core
  (Fehlermeldungen, Gründe, Hinweise, Beschreibungen), Texte des Configuration Managers und
  alle Ausgaben der Netzwerkdiagnose zeigen statt einer MAC `**REDACTED**`; im
  Diagnose-Download gilt das für die Blöcke Core, Configuration Manager und
  Netzwerkdiagnose. Diffs, Archive und Admin-Ansichten des Configuration Managers zeigen MACs
  weiter, weil sie dort der Inhalt sind (z. B. `@host{"mac":…}` in einem Diff).

### Behoben

- **Traffic Analytics: Das Gateway bekommt jetzt seine Router-Sensoren** (WAN Download, Upload,
  Summe und Spitze, Uplink-Auslastung und Uplink-Fehler). `wan_status` gab das WAN-Gerät von netifd
  (`l3_device`) nicht weiter, deshalb fehlte an echten Routern der WAN-Messpunkt; die Testdaten
  enthielten das Feld von Hand. Gefunden bei der ersten Prüfung an einer echten Installation. Kein
  zusätzlicher Router-Aufruf, keine bestehende unique_id geändert.
- **Traffic Analytics: Die sysfs-Ausweichabfrage liest nur noch Geräte von aktiven Schnittstellen.**
  Vorher las sie für eine inaktive Schnittstelle (z. B. `wan6`) acht nicht vorhandene Dateien und
  zählte das als `source_missing`.
- **MAC-Adressen in freiem Text blieben lesbar** in `redact_text`/`scrub_text` (Core),
  `config_redact_text` (Configuration Manager) und den Ausgaben der Netzwerkdiagnose
  (`log_safe`, Befunde, Ursachen, Ereignisse). Alle nutzen jetzt ein gemeinsames Muster,
  `core_masking.MAC_IN_TEXT_RE`: das geprüfte Muster des Security Centers aus 1.49.3
  (Doppelpunkt, Bindestrich, Punkt, ohne Trenner, mit Leerzeichen; ohne Trenner und mit
  Punkt nur mit mindestens einem Hex-Buchstaben; linear). Das Security Center nutzt es
  unverändert weiter. 12-stellige Zahlen, Zeitstempel, Telefonnummern, Hashes, Core-IDs und
  Pseudonyme (auch `usr_` + 12 Hex) bleiben lesbar. `mask_for_output` und
  `config_mask_for_output` schwärzen MACs in strukturierten Daten nur auf Wunsch
  (`macs=True`).
- **Traffic-Tab: „Verworfen“ zeigte „Code dropped_snapshots“ und „Code stations_dropped“.**
  Auch die übrigen Zähler derselben Zeile (`late_rates`, `dropped_points_*`,
  `store_trimmed_*` usw.) hatten keinen deutschen Text. Jetzt hat jeder Zähler, den die
  Übersicht liefern kann, einen Text; ein Test nimmt die Schlüssel von einer laufenden
  Engine und schlägt fehl, wenn künftig einer ohne Text dazukommt.

### Intern

- **`vite-plugin-css-injected-by-js` entfernt.** `vite.config.ts` lädt es nicht; das gebaute
  Bundle ist byte-gleich.
- **Test gegen wechselnde unique_ids** (`tests/test_unique_ids_snapshot_v1494.py`, Modell in
  `tests/full_router_kit.py`). Ein Gateway mit vollständigen Poll-Daten über ubus
  (Schnittstellen, Ports, DHCP-Pool, Dienste, ein WLAN-Client) und rpcd-getreuem WLAN wird
  zweimal ohne SSH-Ausweichweg abgefragt; danach legen alle Plattformen ihre Entitäten an.
  Festgehalten sind 130 unique_ids: 109 Entitäten bei ausgeschalteten Enterprise-Modulen
  (92 Sensoren, darunter 16 Schnittstellen-, 8 Port-, 32 AP- und 1 DHCP-Pool-Sensor, auch
  die deaktiviert angelegten; 7 Schalter, 1 Device Tracker, 6 Buttons, 3 Binärsensoren),
  12 WLAN-unique_ids des iwinfo-Wegs (Schalter nach Schnittstellenname, Rausch- und
  Signal-Sensoren) und 9 bei eingeschaltetem Traffic (7 Router-, 2 Flotten-Sensoren). Die
  Option „erweiterte WLAN-Sensoren“ ändert keine unique_id. Ohne den Traffic-Teil liefert
  der Stand 1.49.3 dieselben Listen; dort entstehen am Gateway mit Traffic nur die zwei
  Flotten-Sensoren. Je eine geänderte unique_id für Port-, Schnittstellen-, DHCP-Pool-,
  Radio- und AP-Sensor, WLAN-Schalter und Traffic-Sensor macht den Test rot. Nicht
  abgedeckt: WiFi RF, Netzwerkdiagnose, Security Center, Configuration Manager, Network
  Intelligence und Client-Stabilität, Traffic-Client-Sensoren und Traffic an Routern ohne
  WAN, `…_hwmode`-Sensoren, WLAN-Schalter über `network.wireless` und SSH.
- `CLAUDE.md` auf den Stand 1.49.4 gebracht.

### Bekannte Grenzen

- **WAN-Wechsel.** Der Traffic-WAN-Messpunkt hängt am WAN-Gerät des einzelnen Polls.
  Wechselt das WAN-Gerät (Failover mit mwan3, LTE-Ausweichweg, `wan` ↔ `wwan0`), beginnt die
  Summe „WAN gesamt“ neu und springt bei der Rückkehr zurück. Home Assistant kann den
  Rücksprung eines `TOTAL_INCREASING`-Sensors als Verbrauch zählen (aus dem Code abgeleitet,
  nicht in Home Assistant gemessen), und die Übersicht zeigt bis zu 24 Stunden zwei
  WAN-Zeilen. An Routern mit einem festen WAN-Gerät tritt das nicht auf.
- **Uplink-Erkennung.** `trunk_port_map` enthält jeden Host mit ARP- oder FDB-Eintrag, nicht
  nur Router. Traffic hält deshalb jeden LAN-Port mit einem bekannten Host für einen Uplink,
  überspringt kabelgebundene Client-Zuordnungen an diesen Ports, und Access Points bekommen
  meist „Uplink unbekannt“.
- **MAC-Schwärzung in Freitext** (Core, Configuration Manager, Netzwerkdiagnose) trifft selten
  auch anderes: Teile einer ULID, Zahlenfolgen in Bindestrich- oder Doppelpunkt-Form
  (`26-11-21-15-30-00`), `commit abcdef123456`, Teile eines SSH-Fingerprints. Eine MAC direkt
  hinter einem Bindestrich (`esp-a1b2c3d4e5f6`) wird nicht geschwärzt.
- **Nicht an echten Routern geprüft:** ob `network.device status` bei PPPoE oder LTE das
  WAN-Gerät (`pppoe-wan`, `wwan0`) auflistet.

## [1.49.3] - 2026-11-21

Korrekturen aus unabhängigen Prüfungen von WiFi RF, der Folgeliste 1.49.1, Netzwerkdiagnose,
Security Center, Traffic Analytics und Configuration Manager, dazu die Enterprise-Tabs zum ersten Mal in einem
echten Browser angesehen (Firefox, 360 / 768 / 1280 px, helles und dunkles
Home-Assistant-Design, Beispieldaten). Keine neuen Router-Rechte, kein zusätzlicher
Router-Aufruf bei ausgeschalteten Modulen; mit WiFi RF aus macht ein Poll weiter genau die
Router-Aufrufe von 1.47.1 (Hotfix 1.49.2 unverändert). Panel-Version
`20261121-review1`.

### Geändertes Verhalten, das Nutzer bemerken

- **Netzwerkdiagnose: Qualitätswert von Access Points ohne WAN-Messung jetzt „unbekannt“**
  statt 100 (siehe unten). Der Flottenwert stützt sich nur noch auf bewertete Router.
- **Sensor „Aktive Verbindungen“ zeigt „unbekannt“ statt 0**, wenn es keine Zahl gibt
  (Zeitüberschreitung, keine Quelle lesbar), und öfter „unbekannt“ bei Routern ohne
  `nf_conntrack_count`, weil abgeschnittene Tabellen jetzt erkannt werden.
- **Configuration Manager:** bei einer SSH-Zeitüberschreitung ein anderer nächster Schritt.
- **Traffic Analytics:** Bei Polls ohne neue Zählerabfrage bleibt der letzte gültige
  Traffic-Wert stehen, bis er regulär veraltet.

### Behoben

#### WiFi RF

- **Hängende Zusatzabfrage blockierte die übrigen dauerhaft.** Wurde eine Lesung vom
  20-s-Rundenlimit abgebrochen, bekam sie weder Erfolgszeit noch Wartezeit, und der
  Fehlerzähler stieg nicht: `freqlist`/`txpowerlist` wurden bei jedem Poll neu angefragt
  (weder „alle N Polls“ noch 300 s noch Backoff), und weil die Reihenfolge fest war, kam
  ein später Abruf wie `get_status` nie dran (in einer Prüfung 12 Polls lang). Ein Abbruch
  durch das Rundenlimit zählt jetzt als vorübergehender Fehler (Backoff 300 s, 600 s, …,
  höchstens 1 h), auch für die Einrichtungs-Abfragen, und jede Runde beginnt ein Ziel
  später. Betraf Router mit WiFi RF an, deren Antwort auf eine Zusatzabfrage hängt — gerade
  kleine Geräte, die durch die Wiederholung zusätzlich belastet wurden.
- **Start löschte RF-Entitäten eingeschalteter Router.** Die RF-Entitäten werden nach dem
  Setup jedes Eintrags abgeglichen; „an“ kannte dabei nur die bis dahin eingerichteten
  Einträge. War der erste ein Router mit RF aus, entfernte der Abgleich ALLE
  RF-Registry-Einträge, auch die eines danach eingerichteten Routers mit RF an (ebenso beim
  Neuladen eines Eintrags); Bereich, Name und Einstellungen dieser Entitäten gingen
  verloren. Jetzt zählt der Schalter jedes Eintrags der Integration: alles wird nur
  entfernt, wenn RF überall aus ist, sonst nur die Entitäten der Router mit eigenem
  Schalter aus. Netzwerkdiagnose und Security Center haben einen modulweiten Schalter und
  waren nicht betroffen.
- **Kanalauslastung ab `wifi_rf_every_n_polls` ≥ 10 dauerhaft „unbekannt“.** Der erlaubte
  Abstand zweier Messungen war fest 600 s, gelesen wird aber alle `max(300, N × 60 s)` plus
  Pollzeit. Der Abstand folgt jetzt dem tatsächlichen Leseintervall.
- **Retry-Rate je Radio systematisch zu hoch, falsches `rf.retry_high`.** Weil mt76 mit WED
  für alle Clients 0 Retries meldet, galt jede 0 als unbekannt; saubere Clients fielen aus
  dem paketgewichteten Mittel (9 saubere Clients und einer mit 30 % ergaben 30 % statt
  3 %). Hat ein Client desselben Radios im Fenster Retries > 0, zählt der Treiber
  nachweislich, und die 0 der anderen ist eine echte 0 (auch in der Lese-Schnittstelle
  `client_retry_rates`). Nur Nullen bleiben unbekannt. `rf.retry_high` braucht zusätzlich
  mindestens die Hälfte der Clients des Radios gemessen.
- **Lese-Schnittstelle `radio_utilization` stürzte bei `interfaces=None` ab** (TypeError)
  und prüfte bei vielen ungültigen oder doppelten Namen jeden einzelnen. None und
  Nicht-Listen gelten als keine Namen, höchstens 256 Einträge werden angesehen.

#### Netzwerkdiagnose

- **Router ohne WAN-Messung bekam den Qualitätswert 100.** Ohne WAN-Komponente und ohne
  Proben stützte sich der Wert nur auf „0 Neustarts“: 100,0 bei rund 7 % Abdeckung, nur als
  „geringe Aussagekraft“ markiert. Betraf vor allem Access Points (in einer typischen Flotte
  fünf von sechs Routern). Jetzt nach dem Muster des Security Centers: unter 25 %
  Abdeckung kein Wert („unbekannt“), darüber höchstens `50 + 50 × Abdeckung`, unter voller
  Abdeckung höchstens 99. Auch Router mit Teilabdeckung zeigen dadurch etwas niedrigere
  Werte (60 % Abdeckung: höchstens 80).
- **Abgelehnter manueller Lauf verbrauchte einen Platz im Ratenlimit.** Der Guard zählte den
  Lauf schon bei der Freigabe, der Scheduler wurde erst danach gefragt; lehnte er ab (Lauf
  schon in der Warteschlange, eigenes Limit), war der Platz trotzdem weg. Der Scheduler
  antwortet jetzt zuerst.
- **Signal-Empfänger der Entitäten blieb nach dem Ausschalten verbunden.** Er wird jetzt
  getrennt und beim Einschalten neu verbunden.

#### Security Center

- **Zwölfstellige Dezimalzahlen wurden als MAC geschwärzt** (`bytes=123456789012`,
  Telefonnummern, `202611211530`, `2026.1121.1530` wurden zu `<MAC>`). Die Form ohne
  Trennzeichen und die Punkt-Form werden nur noch mit mindestens einem Hex-Buchstaben a–f
  geschwärzt; die Schreibweise mit Leerzeichen (`AA BB CC DD EE FF`) wird jetzt auch
  geschwärzt, außer als Teil eines längeren Hex-Dumps. Folge: eine MAC aus lauter Ziffern
  ohne Trennzeichen (`001122334455`) bleibt in Freitext sichtbar.
- **Traffic-Hinweise konnten die Zeitleiste verdrängen.** Bis zu 20 je Stunde über 14 Tage
  sind 6720 Einträge bei einem Limit von 2000. Traffic-Notizen haben jetzt eine eigene
  Obergrenze von 500 (älteste weicht zuerst) und machen bei vollem Speicher zuerst Platz;
  ein echter Sicherheitseintrag wird nie von einer Traffic-Notiz verdrängt.
- **Erledigte WLAN-Hinweise gingen für nichts verloren.** Mit einem alten Speicherstand mit
  mehr als 50 offenen Nicht-WLAN-Hinweisen in der Klasse „andere“ löschte ein neuer
  WLAN-Hinweis erledigte WLAN-Hinweise, um dann selbst an der vollen Klasse zu scheitern
  (im Test nachgestellt). Alle drei Grenzen werden jetzt zuerst berechnet, gelöscht wird nur,
  wenn der neue Hinweis bleibt.

#### Folgeliste 1.49.1 (aktive Verbindungen)

- **Abgeschnittene conntrack-Tabelle galt oft als vollständig.** rpcd liest procfs mit einem
  `read()` von 4096 Byte, der Kernel liefert nur ganze Zeilen (190–340 Byte), die Antwort
  endet also auf einem Zeilenumbruch und ist oft kürzer als 4000 Byte; in einer Probe galt
  eine abgeschnittene Tabelle in 1170 von 2000 Fällen als vollständig. Jetzt gilt eine
  Antwort ab 3496 Byte (4096 minus angenommene längste Zeile von 600 Byte) als
  abgeschnitten. Betraf Router ohne `/proc/sys/net/netfilter/nf_conntrack_count`.
- **Nach der 5-s-Zeitüberschreitung zeigte der Sensor 0.** Auch wenn keiner der beiden Wege
  lesbar war. Nur eine vollständige Zahl ist jetzt ein Wert, sonst „unbekannt“ (Sensor und
  Network Intelligence).

#### Traffic Analytics

- **Ruft die Integration die Listener ohne neue Abfrage auf (z. B. nach der
  Paket-Update-Prüfung), bleiben die aktuellen Raten erhalten.** Bisher waren WAN-Sensoren
  und Topologie-Werte bis zur nächsten Abfrage leer, im 5-Minuten-Verlauf stand ein falsches
  Qualitätskennzeichen, und Zusatzabfragen liefen außerhalb des Abfragetakts.
- **Der Flow-Speicher vergisst stille Quellen nach der Aufbewahrungszeit und merkt sich
  höchstens 256 Quellen.** Ein Collector darf nur noch Router-IDs geladener Router mit
  eingeschalteter Analyse senden (sonst `unknown_router`). Ein fehlerhafter Collector kann
  den Speicher so nicht mehr unbegrenzt füllen.
- **Router mit mehr als 64 Netzwerkgeräten verlieren den WAN-Zähler nicht mehr.** WAN-Gerät
  und Uplink-Ports werden zuerst übernommen; weggelassene Geräte werden gezählt und als
  Abdeckungsgrund angezeigt.
- **Abgelehnte Collector-Zugriffe haben ein eigenes Meldebudget je Grund und Benutzer.** Ein
  angemeldeter Benutzer, der die Route wiederholt aufruft, kann echte Fehlversuche nicht
  mehr aus dem Security Center verdrängen.
- **Ein doppelt gesendeter Collector-Aufruf (z. B. nach einem Timeout) wird mit der ersten
  Antwort bestätigt und nicht doppelt gezählt.**
- **Nach einem harten Absturz werden Stunden- und Tageswerte nicht mehr doppelt gezählt (bis
  zu 30 Minuten).** Die Verdichtungsmarke steht jetzt auch im groben Speicher; vorhandene
  Dateien bleiben lesbar.
- **Ist der erste Schreibvorgang nach dem Start zu groß, bleibt der gespeicherte
  5-Minuten-Verlauf erhalten, statt geleert zu werden.**
- **Schreibvorgänge über einem Speicherbudget kürzen in einem Durchgang statt in bis zu
  acht.** Die Event-Loop ist dabei rund halb so lang blockiert.

#### Configuration Manager

- **Falscher nächster Schritt.** Eine SSH-Zeitüberschreitung (umfasst Verbindung,
  Archivbau und Übertragung) meldete „SSH (Port 22) nicht erreichbar“, obwohl der Port offen
  war; jetzt „SSH antwortet zu langsam oder das Archiv ist zu groß; später erneut
  versuchen“. Bei einem HTTP-Eintrag empfahl der Schritt „oder das Paket cgi-io
  installieren“, obwohl cgi-io dort ohnehin abgelehnt wird; der Hinweis entfällt dann.

#### Panel

- **Große Byte-Werte als „987.654,3 GB“.** Die Byte-Anzeigen kennen jetzt TB (die
  Archivgröße im Configuration Manager auch GB).
- **Netzwerkdiagnose zeigte die volle Router-ID** (`rtr_aaaa11112222`), die anderen Tabs das
  Kürzel; jetzt „Router aaaa11“ wie dort.
- **Verlauf der Netzwerkdiagnose scrollte bei schmaler Breite** in seinem Rahmen; unter
  560 px Breite wird jede Zeile zur Karte (Container-Query wie im Configuration Manager).
- **Traffic Analytics, Router: weggelassene Netzwerkgeräte waren nicht zu sehen.** Die
  Router-Zeile nennt jetzt „Mehr als 64 Netzwerkgeräte: N nicht gemessen“ (neues Feld
  `devices_omitted` der Übersicht), der Abdeckungsgrund `devices_omitted_over_cap` hat einen
  deutschen Text, und „Verworfen“ zählt auch verdrängte Flow-Quellen (`dropped_feeds`).

#### Darstellung (Browser-Prüfung)

- **Configuration Manager: Router- und Versionsliste liefen bei 768 und 1024 px aus dem
  Bild.** Die Tabellen brauchen 718 bzw. 824 px, wurden aber erst unter 600 px zu Karten;
  dazwischen waren die Schaltflächen „Prüfen“, „Export“, „Wiederherstellen …“ abgeschnitten
  und die Seite scrollte seitlich. Karten jetzt bis 840 px Listenbreite.
- **Helles Home-Assistant-Design: helle Auswahlfelder, Häkchen und Optionsfelder im dunklen
  Panel.** Das Panel ist immer dunkel und sagt das dem Browser jetzt (`color-scheme: dark`);
  betrifft die Einstellungen von Traffic Analytics, Netzwerkdiagnose und Security Center.
  Das Auswahlfeld „Benutzer des Collectors“ ist gestaltet wie die übrigen.
- **Traffic Analytics, Verlauf: Werte brachen mitten in der Zahl um** („40,0 / GB“) ab
  600 px Breite; der Wert bleibt jetzt ganz und rutscht bei Bedarf unter die Bezeichnung.
- **Traffic Analytics, Anomalien: beobachteter, üblicher Wert und Schwelle ohne Einheit**
  („90.000.000“). Jetzt in Mbit/s, bei Datenmengen-Kandidaten in Bytes; unbekannte Arten
  bleiben eine bloße Zahl.
- **Traffic Analytics, Kapazität: die Schwelle eines Befunds ohne Einheit** („Schwelle 80,0“
  neben „92,5 %“). Jetzt mit derselben Einheit wie der Wert.
- **Diagramme: die Skala reicht vom niedrigsten bis zum höchsten Wert, beschriftet war nur
  das obere Ende** (Traffic-Verlauf) bzw. stand „min.“ oben rechts neben dem höchsten Punkt
  (WiFi RF-Zeitverlauf). „niedrigster Wert“ / „min.“ steht jetzt unter der Linie.
- **Lesbarkeit: Bezeichnungen in den Enterprise-Tabs** (z. B. „Download jetzt“, Tabellenköpfe)
  hatten etwa 2,5:1 Kontrast; jetzt etwa 5:1.
- **Enterprise-Untertabs auf dem Handy 31 px hoch**; jetzt 40 px wie die übrigen Schaltflächen.

## [1.49.2] - 2026-11-21

Dringende Korrektur: Seit 1.48.0 hatten die WLAN-Schalter eine andere unique_id. Keine neuen
Router-Rechte.

### Behoben

- **WLAN-Schalter verdoppelt seit 1.48.0.** 1.48.0 fragte in `get_wifi_status` `iwinfo info`
  je Gerät (`iwinfo devices` und dann jedes Gerät) statt wie vorher `iwinfo info {}`. Den
  alten Aufruf lehnt rpcd ab („Invalid argument“), deshalb las die Integration die WLANs
  bis 1.47.1 aus der UCI-Konfiguration. Der neue Aufruf gelang, und die WLANs kamen ohne
  UCI-Sektion. Dadurch bekam jeder WLAN-Schalter statt `<entry_id>_wifi_ssid_<UCI-Sektion>`
  (z. B. `…_lan_5g`) die unique_id `<entry_id>_wifi_ssid_<Schnittstelle>` (z. B.
  `…_phy1-ap0`). Home Assistant legte beim ersten Start mit 1.48.0 neue Schalter neben die
  alten (z. B. `switch.…_5_ghz_2`, teils mit anderem Namen); die alten wurden
  „nicht verfügbar“. Außerdem zeigten die neuen Schalter immer „an“ (auch abgeschaltete
  WLANs fehlten), STA-Schnittstellen (Uplink) erschienen als Schalter, es entstanden neue
  Rauschen/Signal-Sensoren je Schnittstelle (`…_radio_<Schnittstelle>_noise|signal`), und
  jeder Poll machte 1 + N zusätzliche iwinfo-Aufrufe. Betroffen sind Router, deren WLANs bis
  1.47.1 aus der UCI-Konfiguration gelesen wurden (Schalter-unique_id mit UCI-Sektion);
  beobachtet auf OpenWrt 25.12.
  - 1.49.2 macht wieder den Aufruf von 1.47.1. Die Schalter haben wieder ihre alten
    unique_ids; die alten Einträge mit Bereich, Namen und Einstellungen werden wieder
    benutzt, Zustand und Schalten (welche UCI-Sektion) sind wie in 1.47.1.
  - Mit WiFi RF aus macht ein Poll wieder genau die Router-Aufrufe von 1.47.1 (Test
    vergleicht die vollständige Aufrufliste mit der von 1.47.1). Die Aussage im Abschnitt
    1.48.0, ohne den Schalter mache ein Poll „exakt dieselben Router-Aufrufe wie vorher“,
    stimmte nicht: der Test dort verglich nur RF an mit RF aus, nicht mit 1.47.1, und lief
    gegen ein Router-Modell, das `iwinfo info {}` beantwortet.
  - Mit WiFi RF an liest nur die Uplink-Erkennung (STA) iwinfo je Gerät wie in 1.48.0
    (Uplink mit eigener MAC); die Schalter sind auch dann die alten.
  - **Aufräumen:** Beim Start entfernt 1.49.2 einmalig die unter 1.48.0–1.49.1 neu
    angelegten Doppelten (Schalter und Rauschen/Signal-Sensoren mit Schnittstellennamen
    wie `phy1-ap0`, `wlan0` als Schlüssel). Nur Einträge dieses Routers und dieser
    Integration, nur wenn der WLAN-Abruf beim Start gelang und alle WLANs eine UCI-Sektion
    haben, nur wenn der Original-Schalter noch existiert, nie ein Eintrag, dessen Schlüssel
    eine UCI-Sektion oder Schnittstelle des Routers ist, und nur Einträge, die am oder nach
    dem 21.11.2026 angelegt wurden. Router, deren Schalter schon vor 1.48.0 einen
    Schnittstellennamen als Schlüssel hatten, bleiben unberührt. Im Log steht auf INFO,
    wie viele Einträge entfernt wurden.
  - **Bitte selbst prüfen:** Automationen, Skripte und Dashboards, die in der Zwischenzeit
    auf die neuen Schalter (meist mit `_2` am Ende) umgestellt wurden, zeigen nach dem
    Update ins Leere und müssen zurück auf die alten entity_ids. Wurde ein alter Schalter
    gelöscht, bleibt sein Doppelter stehen (nicht verfügbar) und kann von Hand gelöscht
    werden.

## [1.49.1] - 2026-11-21

Folgeaufträge zu den Enterprise-Paketen: Schnittstellen zwischen WiFi RF, Traffic Analytics
und Security Center, ein begrenzter conntrack-Ersatzweg, `npm ci` und MAC-Schwärzung.
Keine neuen Router-Aufrufe, keine neuen Router-Rechte.

### Hinzugefügt

- **WiFi RF: Leseschnittstelle für andere Module (Wunsch W6).**
  `RfCenter.radio_utilization(router_id, window_s, interfaces=())` und
  `RfCenter.client_retry_rates(router_id, window_s)` lesen nur die letzte Auswertung (kein
  Router-Aufruf). Radio-Kennung ist Router-ID + UCI-Radioname, Clients nur als
  `client_ref`; jeder Wert trägt `measured_at`, Unbekanntes ist `None` mit Grund. Wer
  AP-Schnittstellennamen schon kennt, bekommt je Radio nur die eigenen davon zurück.
  Traffic Analytics liest WiFi RF nur noch darüber und nennt im Engpass-Befund je Radio
  Airtime, Wiederholungen und die zugehörigen Stations-Messpunkte.
- **Security Center nimmt Traffic-Hinweise an (Wunsch W2).** `traffic_analytics.indicator`
  wird streng geprüft und als Zeitleisten-Eintrag mit `evidence_ref` gespeichert, höchstens
  20 je Stunde, jede Referenz einmal. Nie allein ein Vorfall, kein Vertrauensindikator
  (verschiedene Pseudonyme, W3). Traffic zeigt den Zustand der Anbindung jetzt ehrlich
  („bereit“, „aus“ oder „nicht geladen“) statt fest „nicht angebunden“.

### Behoben

- **conntrack-Ersatzweg begrenzt (Traffic F2, Risiko 3).** Ohne Zähldatei las
  `get_active_connections` die ganze Tabelle `/proc/net/nf_conntrack` ohne Grenze. Jetzt
  höchstens 5 s, 256 KiB und 2048 Einträge; ein abgeschnittenes Ergebnis ist als Untergrenze
  markiert. Der Sensor „Aktive Verbindungen“ und Network Intelligence werten einen solchen
  Wert als unbekannt statt als zu kleine Zahl.
- **Security Center: MAC-Adressen in Freitext** als 12 Hex-Ziffern oder in Punktform blieben
  lesbar, auch direkt an einem Unterstrich. Jetzt werden alle vier Schreibweisen geschwärzt
  (wie in WiFi RF, dort bestand die Lücke nicht).
- **Panel: `npm ci` läuft wieder.** `vite-plugin-css-injected-by-js` zurück auf 4.0.1 (5.0.0
  verlangt vite 8). Das gebaute Bundle ist unverändert.
- Tests: Das Testarchiv der Wiederherstellungsprüfung ist jetzt bytegleich über mehrere
  Aufrufe (fester gzip-Zeitstempel); ein CI-Lauf war daran einmal gescheitert.

## [1.49.0] - 2026-11-21

Traffic Analytics: Verkehr je Router über WAN, Ports, Schnittstellen, VLANs und WLAN-Clients,
mit Verlauf, Top Talkers, Auffälligkeiten, Kapazität und optionalen Flows eines externen
Collectors. Baut auf dem Enterprise Core von 1.44.0 auf. **Standardmäßig aus, je Router**;
ohne den Schalter macht ein Poll exakt dieselben Router-Aufrufe wie vorher (Test vergleicht
die ubus-Aufrufe ohne Modul, mit Modul aus und mit Modul an). **Keine Paketanalyse, keine
neuen Router-Rechte, Clients nur als Pseudonym.** Nutzerdoku: `docs/traffic-analytics.md`.

### Hinzugefügt

- **Traffic Analytics (Teile B–I: Backend).** Zählerverarbeitung mit Lücken-, Neustart-
  und 32-Bit-Überlauferkennung, Messbereiche mit Abdeckung je Messpunkt (`full`, `partial`,
  `estimated`, `unavailable`, `unknown`) und Schutz gegen Doppelzählung, Zuordnung der
  WLAN-Clients samt Roaming, VLAN-Sicht, Top Talkers, Flow-Speicher nur im Arbeitsspeicher
  (höchstens 2000), Auffälligkeiten mit robusten Baselines, Kapazität mit P95 und
  vorsichtigen Trends, Korrelation und Sicherheitshinweise als Kern-Ereignisse. Verlauf in
  zwei begrenzten Speicherdateien (`traffic_fine`, `traffic_coarse`, je höchstens 2 MiB).
  Drei optionale Zusatzabfragen mit eigenem Schalter, alle aus und begrenzt:
  `iwinfo assoclist` und sysfs-Zähler höchstens alle 5 Minuten, `uci get firewall`
  (Flow-Offloading) alle 6 Stunden. Alle nutzen vorhandene Rechte; fehlt eines, meldet
  die Analyse `permission_denied` und misst ohne diese Abfrage weiter.
- **Traffic Analytics (Teil J: Dashboard und Topologie).** Nur lesende Routen unter
  `/api/openwrt_topology/traffic/`: `overview`, `points`, `series?point_id=…&window=1h|24h|7d|30d|90d`
  (höchstens 500 Werte), `talkers`, `clients`, `vlans`, `capacity`, `anomalies`,
  `recommendations`, `evidence/{ref}` sowie für Administratoren `flows` und `settings`.
  Rechte und Fehler wie bei WiFi RF und der Netzwerkdiagnose (Anmeldung nötig;
  Administratoren, andere Benutzer nur bei freigegebenem Topologie-Panel). Ist das Modul
  aus, antwortet jede Route `status: off` ohne Router-Aufruf und ohne Zugriff auf den
  Verlauf. Nur Pseudonyme, keine MAC-Adressen und keine Gerätenamen.
- **Enterprise-Tab „Traffic Analytics“** mit Übersicht, Verlauf, Top Talkers,
  Clients & VLANs, Anomalien, Kapazität (mit möglichen Engpässen) und für Administratoren
  Flows. Lädt nur, solange der Tab sichtbar ist, höchstens alle 60 s. Unbekanntes steht als
  „—“ mit Grund da, nie als 0; Datenqualität und Gründe nicht liefernder Quellen
  (z. B. WiFi RF, Security Center) sind sichtbar. Tageswerte sind UTC-Tage und werden in
  Ortszeit beschriftet. Der Hinweis bei ausgeschaltetem Modul nennt jetzt den Schalter.
- **Topologie:** Läuft Traffic Analytics, tragen Router-Knoten WAN- und Port-Raten samt
  Auslastung und Abdeckung, Router-Uplinks die gemessene Port-Rate beider Seiten. Ist das
  Modul aus, bleibt der Topologie-Snapshot unverändert.
- **Traffic Analytics (Teil K): Schalter je Router.** In den Router-Optionen
  (Konfigurieren) `traffic_enabled`, standardmäßig aus, dazu die Zusatzabfragen
  `traffic_station_detail`, `traffic_sysfs_fallback`, `traffic_offload_probe` (je einzeln,
  aus) und das Verlaufsprofil `traffic_history_profile` (`compact` vorgegeben, `standard`
  wählbar; es gilt das tiefste Profil der eingeschalteten Router). Wirkt sofort, ohne
  Neuladen; die übrigen Optionen bleiben erhalten. Solange kein Router eingeschaltet ist,
  gibt es keinen Router-Aufruf, keinen Speicherzugriff und keine Entität.
- **Traffic-Sensoren (Teil K).** Je Gateway WAN-Download- und -Upload-Rate, WAN-Verkehr
  gesamt und WAN-Spitzenbandbreite (24 h, aus 5-Minuten-Werten); je Router am Uplink die
  Auslastung (nur mit bekannter Link-Geschwindigkeit) sowie Empfangs- und Sendefehler
  (Diagnose, standardmäßig deaktiviert); für die Flotte aktive Traffic-Auffälligkeiten und
  die Abdeckung der Messung. Optional bis zu 20 Client-Sensoren „WLAN-Verkehr am AP“, nur
  für ausgewählte Clients. Unbekanntes ist „unbekannt“, nie 0. Ausschalten entfernt die
  Traffic-Entitäten des Routers aus der Registry, der Verlauf bleibt.
- **Traffic-Einstellungen schreiben (Teil K):** `POST …/traffic/settings`, nur für
  Administratoren und nur bei laufendem Modul, für den Flow-Collector und die
  Client-Sensoren. Strenge Prüfung, ungültige Eingaben ändern nichts.
- **Optionale Collector-Schnittstelle (Teil K):** `POST …/traffic/collector/ingest`, Schema
  `traffic.collector.v1`, standardmäßig aus. Nur der eingetragene Home-Assistant-Benutzer
  ohne Administratorrechte mit Long-Lived-Token und nur über HTTPS; höchstens 256 KiB,
  500 Einträge und ein Aufruf je 10 s. Ein ungültiger oder zu großer Aufruf wird ganz
  abgelehnt und gezählt, nie teilweise übernommen. Der Flows-Bereich zeigt die
  Collector-Daten, sonst weiter den ehrlichen Hinweis.
- **Diagnose:** Block `traffic_analytics` mit Schalter, Zählern, Speichergrößen und
  Capability-Zuständen; keine MAC, IP, Client-Kennung oder Collector-Benutzer.
- **Einstellungen im Tab „Traffic Analytics“ (Teil L, nur Administratoren).** Zeigt je
  Router, ob die Analyse läuft und mit welchem Profil (geändert wird weiter in den
  Integrationsoptionen). Schaltet den Collector-Eingang, wählt seinen Benutzer und bis zu
  20 Clients für Client-Sensoren. Gesendet werden nur geänderte Werte; „Gespeichert.“
  erscheint erst nach der Antwort von Home Assistant, eine Ablehnung nennt den Grund.
- **Route `GET …/traffic/collector/users`** (nur Administratoren): wählbare Benutzer für den
  Collector (aktiv, kein Admin, nicht vom System angelegt) mit Anzeigename und einer
  Referenz `usr_…`, die bei jedem Start neu verschlüsselt ist. `POST …/traffic/settings`
  nimmt `collector.user_ref`; keine Route gibt eine Benutzer-ID heraus.
- **Leistungs- und Qualitätstests (Teil L):** Router-Aufrufe je Abfrage, Zeit je Abfrage und
  Flottenrunde, Spitzensensor, Flow-Speicher bei 2000 Einträgen, Collector-Aufruf mit 500
  Flows, Zeit und Größe jeder Leseroute, Speicherwachstum über 10 Stunden; kein Lambda am
  Dispatcher; keine MAC, IP, AP-Schnittstelle, Benutzer-ID oder Token im Log auf DEBUG-Stufe.
  Die gemessenen Zahlen stehen in der Nutzerdoku.

### Behoben

Betraf nur den unveröffentlichten Stand im Branch:

- Verlauf im Profil „standard“ hielt Stundenwerte der Infrastruktur nur 7 statt 14 Tage.
  Die Grenzen gelten jetzt je Profil und Speicherdatei; jede Datei bleibt unter 2 MiB.
- Der frühere flottenweite Schalter im Speicher wird nicht mehr gelesen; es zählt nur noch
  die Router-Option `traffic_enabled`.
- Die Route `series` überschrieb den Status und die Gründe des Moduls mit denen des
  Zeitfensters (z. B. zeigte `not_ready` Gründe des Verlaufs); die stehen jetzt in
  `window_reasons`.
- Die Anbindungen an WiFi RF und die Netzwerkdiagnose passen zu deren Schnittstellen in
  1.48.0.

### Bekannte Grenzen

- Nicht an echten Routern geprüft: Zähler bei Hardware-Offload, DSA-Port-Zähler und das
  Verhalten der hostapd-Stationszähler sind Annahmen; bis zur Messung steht die Abdeckung
  dort auf `partial`.
- Der Tab ist nicht in einem echten Browser und nicht bei 360 px Breite angesehen worden.
- Collector-Aggregate (`client_aggregate`, `interface_aggregate`) werden mit
  `kind_not_supported` abgelehnt; der Collector liefert nur Flows.
- Client-Zähler am Access Point sind kein Internetverbrauch.
- Auffälligkeiten werden keine Vorfälle in Network Intelligence, und das Security Center
  wertet die Traffic-Hinweise noch nicht aus (fehlende Schnittstellen dort).
- Dieselbe MAC ergibt in Traffic Analytics und Security Center verschiedene Pseudonyme.
- Funk-Messpunkte tragen noch den Schnittstellennamen als Kennung, nicht die Radio-ID von
  WiFi RF.
- Der conntrack-Ersatzweg von `get_active_connections` liest weiter ohne Obergrenze
  (unverändert, außerhalb dieses Moduls).

## [1.48.0] - 2026-11-21

WiFi RF Intelligence: Funkbild je Radio (Kanalauslastung, Grundrauschen, Retry-Rate, Signal je
Client, Kanalkonflikte, Roaming, Kanalempfehlungen) aus den vorhandenen Poll-Daten und
optionalen, begrenzten Zusatzabfragen. Baut auf dem Enterprise Core von 1.44.0 auf.
**Standardmäßig aus**; ohne den Schalter macht ein Poll exakt dieselben Router-Aufrufe wie
vorher. **Kein Scan, keine neuen Router-Rechte, nur lesende Routen.**

### Hinzugefügt

- **WiFi RF Intelligence (Teil 1: Backend).** Funkbild je Radio aus den
  vorhandenen Poll-Daten (Rauschen, Sendeleistung, Kanalbreite, Signal je Client,
  Airtime) und optionalen Zusatzabfragen. **Alles ist standardmäßig aus**: Ohne den Schalter
  `wifi_rf_enabled` (je Router in den Optionen) macht ein Poll exakt dieselben Router-Aufrufe
  wie vorher (Test zählt die ubus-Aufrufe mit RF an und aus).
  - Zusatzabfragen, je ein eigener Schalter, alle aus und alle begrenzt (alle N Polls,
    Standard 5, mindestens 300 s je Router und Radio, eine Abfrage je Art zur Zeit,
    Zeitlimit je Runde): `hostapd get_status` (Kanalauslastung aus der Differenz der
    Zähler `airtime.time`/`time_busy`, nicht aus dem Byte `utilization`), `iwinfo assoclist`
    (Retry-Rate aus der Zählerdifferenz), `iwinfo freqlist`/`txpowerlist` (nur bei Start und
    nach Kanal- oder Länderwechsel) und `iwinfo survey`; `txpowerlist` und `survey` nur mit
    der passenden Core-Fähigkeit. Last bei 5 Polls: etwa
    +11 % WLAN-Aufrufe (get_status und assoclist zusammen, rund 15 B/s je Router); Survey
    weitere +14 %. Auf dem FRITZ!WLAN Repeater 1750E (54 MB RAM) kann ein ath10k-Survey bis
    3 s dauern — dort Survey aus lassen.
  - Keine neuen ACL-Rechte: Ein fehlendes Recht heißt „nicht unterstützt“ mit Grund, nie ein
    Poll-Fehler. Kein Scan (bleibt „nicht unterstützt“).
  - Nur lesende Routen unter `/api/openwrt_router/enterprise/wifi/`: `overview`, `radios`,
    `channel_map`, `timeline?window=1h|24h|7d|30d`, `roaming`, `recommendations`. Anmeldung
    nötig; Administratoren (Nicht-Admins nur bei freigegebenem Topologie-Panel, ohne
    Roaming-Verlauf); der Roaming-Verlauf einmal je Panel-Sitzung über den Core-Guard.
    RF aus oder nicht bereit ergibt Status `off`/`not_ready`, nie einen Fehler.
  - Ohne Modulschlüssel, Router-ID oder Quelle: „nicht bereit“, keine Bewertung und kein
    „alles gut“. Unbekannte Werte bleiben unbekannt, nie 0. Ein voller Kanal ist nur ein
    Hinweis.
  - Ereignisse im allgemeinen Core-Ring nur bei Änderung (gemessene Kanalkonflikte, anhaltend
    hohe Auslastung, neue/erledigte Empfehlungen; die erste Auswertung nach dem Start ist
    die Basis). `router.forgotten` löscht alle RF-Daten des Routers; Entladen schreibt den
    Verlauf sofort.
  - Diagnose: neuer Block `wifi_rf` (nur Zähler, Zustände und Gründe, maskiert).
- **WiFi RF Intelligence (Teil 2: Anbindung).** Mit RF aus ändert sich nichts
  (Tests vergleichen Befunde, Reparaturhinweise, Vorfälle, Scores und Entitäten mit RF an
  und aus).
  - Kanalplan: Eine Überlappung zweier Router-Radios im selben Kanal bleibt ein Befund. Sie
    wird nur dann zum Hinweis herabgestuft (kein Reparaturhinweis), wenn RF auf beiden Radios
    eine niedrige Auslastung **gemessen** hat und keinen Konflikt sieht. Unbekannt,
    nicht bereit, nicht überwacht oder ausgelastet: der Befund bleibt, wie er war.
    Attribut `rf_status` mit Grund und Messwerten.
  - Network Intelligence: gemessene Kanalkonflikte, anhaltend hohe Auslastung und hohe
    Retry-Rate gehen als reine WLAN-Ereignisse (`rf.channel_conflict`, `rf.channel_busy`,
    `rf.retry_high`) über die vorhandene Befundquelle ein. Sie öffnen, unterdrücken oder
    entschuldigen keinen Vorfall und ändern keinen Score. Sie kommen nur bei einer Änderung,
    höchstens 6 je Poll, derselbe Befund erst nach einer Stunde wieder. Keine Änderung in `net_*`.
  - Client Stability: RF liest den vorhandenen Client-Verlauf (Disconnects, mittlere
    TX-Rate) für die RF-Client-Bewertung; die zusätzliche Quelle senkt nie eine Bewertung
    (Eigenschaftstest). Die Client-Ansicht
    bekommt einen reinen Hinweis `rf_hint` (Radio stark ausgelastet um den Zeitpunkt). Der
    Client-Stability-Score bleibt unverändert.
  - Entitäten (nur mit RF an und nur auf vorhandenen Router-Geräten, RF aus: nicht angelegt
    und aus der Registry entfernt): WLAN-Gesundheit, aktive Roaming-Probleme und
    Kanalempfehlungen (alle Router), AP-Funkgesundheit je Router, Kanalauslastung (%),
    Grundrauschen (dBm) und Retry-Rate (%) je Radio, höchstens 4 Radios je Router.
    Unbekannt bleibt „unbekannt“, nie 0. Attribute ohne MAC, SSID oder BSSID und nicht
    aufgezeichnet. Keine eigene Airtime-Entität (derselbe Zähler wie die Kanalauslastung).
    Ein Fehler darin lässt das Setup nie scheitern.
- **WiFi RF Intelligence (Teil 3: Panel).** Neuer Tab „WiFi Intelligence“ unter Enterprise
  (nach „Konfiguration“, „Security Center“ und „Netzwerkdiagnose“) mit sechs Ansichten:
  Übersicht, Radios, Kanalkarte, RF-Verlauf (einfaches SVG, Fenster 1 h / 24 h / 7 d / 30 d),
  Roaming und Empfehlungen. Der Tab liest nur über die Routen aus Teil 1 (nur GET, keine
  Schalt- oder Übernehmen-Knöpfe) und fragt höchstens alle 60 s ab, und nur solange er
  sichtbar ist. Unbekannte Werte erscheinen als „—“, nie als 0. Der Roaming-Verlauf je Client
  ist nur für Administratoren und erst nach einer Freigabe je Sitzung sichtbar. Das
  Frontend-Bundle ist neu gebaut (Panel-Version `20261121-wifi-rf1`).

### Behoben

- **WiFi RF: Entitäten von Routern, deren Gerät erst nach dem Setup erscheint, werden angelegt.**
  Der Empfänger des Signals `openwrt_router_wifi_rf_updated` war, wie in 1.47.1 bei der
  Netzwerkdiagnose, eine Lambda ohne `@callback` und lief deshalb in einem Worker-Thread, wo
  `hass.async_create_task` scheitert; der Merker „Abgleich läuft“ blieb dann gesetzt. Der
  Empfänger ist jetzt eine `@callback`-Funktion; kann die Aufgabe nicht starten, wird der
  Merker zurückgesetzt. Der Fehler betraf nur den unveröffentlichten Stand dieses Pakets.
- Tests: `tests/test_wifi_rf_dispatcher_thread.py` schickt das Signal durch den echten
  Dispatcher von Home Assistant und prüft Thread, angelegte Entitäten und Merker.

### Bekannte Grenzen

- **Kein Scan.** Nachbarnetze und fremde Kanäle bleiben „nicht unterstützt“; die
  Scan-Prüfungen S1–S5 des Plans (`docs/plans/2026-11-17-wifi-rf.md`, Abschnitt 7.2) sind
  nicht ausgeführt.
- **Nicht an echten Geräten geprüft.** Die Router-Antworten der Tests haben die Feldstruktur aus
  den lesenden Prüfungen vom 2026-11-18, aber erfundene Werte; die fertige Integration lief
  weder gegen echte Router noch in einer echten Home-Assistant-Instanz.
- **Der Tab ist nicht im Browser angesehen**, auch nicht bei 360 px Breite; geprüft sind nur
  Logik- und Render-Tests ohne Browser.
- **Schwellen sind begründete Annahmen**, nicht an echten Daten abgestimmt.

## [1.47.1] - 2026-11-21

### Behoben

- **Netzwerkdiagnose: Gateway-Sensoren von Routern, die ihre ID erst nach dem Setup bekommen,
  werden wieder angelegt.** Der Empfänger des Signals `openwrt_router_net_diagnostics_updated`
  war eine Lambda ohne `@callback`; Home Assistant führte ihn deshalb in einem Worker-Thread
  aus. Dort rief er `hass.async_create_task` auf, was nach einem HA-Neustart einmal als ERROR
  im Log stand („calls hass.async_create_task from a thread other than the event loop“). Der
  Sensor fehlte dann, und weil der Merker „Abgleich läuft“ gesetzt blieb, versuchte es auch
  kein späteres Signal mehr. Der Empfänger ist jetzt eine `@callback`-Funktion und läuft in der
  Ereignisschleife; kann die Aufgabe nicht starten, wird der Merker zurückgesetzt, sodass das
  nächste Signal es erneut versucht.
- Tests: `tests/test_diag_dispatcher_thread.py` schickt das Signal durch den echten Dispatcher
  von Home Assistant und prüft Thread, angelegten Sensor und Merker.

## [1.47.0] - 2026-11-21

Netzwerkdiagnose („Network Diagnostics“): prüft die Kette Router → Gateway → WAN → Internet →
DNS und sagt je Glied, ob es gesund, beeinträchtigt, ausgefallen oder **unbekannt** ist. Sie
baut auf dem Enterprise Core von 1.44.0 auf und nutzt Daten, die die Integration ohnehin liest,
dazu Messungen von Home Assistant aus gegen Ziele, die ein Administrator bestätigt hat.
**Standardmäßig aus**; ausgeschaltet gibt es keinen Beobachter, keine Messung, keinen Socket und
keine Schreibvorgänge. **Kein zusätzlicher Router-Aufruf je Poll** in dieser Version. Jede
aktive Diagnose läuft erst nach einer ausdrücklichen Handlung eines Administrators (manueller
Lauf oder eingeschaltete regelmäßige Messung mit bestätigten Zielen). **Keine neuen
Router-Rechte.** Nutzerdoku: `docs/network-diagnostics.md`.

### Hinzugefügt

- **Laufzeit (`diag_runtime.py`).** Ein Modul je HA-Instanz, angedockt wie das Security Center
  (nach dem Setup eines Eintrags, nach dem Entladen freigegeben; ein Fehler darin lässt weder
  Setup noch Entladen scheitern). Zustand `off` / `not_ready` / `ready`; `not_ready` und
  unbekannte Werte tragen immer einen Grund (zum Beispiel `module_key_missing`,
  `core_unavailable`, `interface_dump_missing`, `no_confirmed_target`), nie „gesund“. Der
  passive Teil wertet je Poll die Daten aus, die der Poll ohnehin lieferte: den WAN-Status und
  neue, nur gelesene Fakten aus dem schon vorhandenen `network.interface dump` (Standardroute,
  nächster Hop, DNS-Server, aktive Schnittstellen). Der Dump wird dafür **nicht** noch einmal
  geholt.
- **Messungen von Home Assistant (`api.py`, Block „Network Diagnostics“).** TCP-Verbindung,
  DNS-Abfrage (A) und HTTP-Abruf einer „no content“-URL, nur gegen **vom Administrator
  eingerichtete Ziele und nur per ID**: externe Ziele müssen bestätigt sein, interne müssen in
  einem konfigurierten internen Netz liegen, die regelmäßige Messung nimmt nur bestätigte Ziele.
  Es gibt keine Funktion, die einen freien Host annimmt. Schutz vor SSRF
  (`diag_targets.py`): nur IP-Literale und Hostnamen nach RFC 1123 (keine URLs, Ports, Zahlen-
  tricks), externe Ziele müssen global routbar und bestätigt sein, interne Ziele müssen in einem
  konfigurierten internen Netz liegen, Loopback nie, Link-Local und Metadaten-Adressen nur bei
  genau dafür konfiguriertem Netz; was ein Hostname auflöst, wird vor dem Verbinden erneut
  geprüft (Schutz vor DNS-Rebinding), interne Namen gehen nie an einen externen Namensserver;
  der HTTP-Abruf sendet keine Zugangsdaten, keine Cookies, keinen Body und folgt keiner
  Weiterleitung. Jede Messung hat eine feste Zeitgrenze und liefert ein normiertes Ergebnis mit
  Codes und Zahlen, nie mit Adresse oder Antworttext. Ein ICMP-Ziel wird auf der HA-Seite
  übersprungen (kein Ping ohne Rechte).
- **Kette und Zustände (`diag_chain.py`, `diag_model.py`).** Je Glied und Adressfamilie
  `Healthy` / `Degraded` / `Failed` / `Unknown` / `NotApplicable`. „Kein Fehler erkannt“ gibt es
  nur, wenn jedes anwendbare Glied direkt gemessen wurde; sonst „teilweise gemessen“ mit der
  Liste der unbekannten Glieder. Das Internet-Glied fällt nur aus, wenn mindestens zwei
  verschiedene Referenzziele in derselben Runde hart scheitern; ein einzelnes scheiterndes Ziel
  ist höchstens beeinträchtigt. Eine Messung von Home Assistant gilt nur dann als indirekter
  Beleg für einen Router, wenn sie ausdrücklich diesen Router nennt; sie bestätigt nie eine
  Ursache und zählt nie als Abdeckung.
- **Ursachenklassen (`diag_causes.py`).** `confirmed` / `probable` / `possible` / `unknown`.
  Bestätigt braucht eine direkte Messung am Ort der Ursache; dieselbe Auffälligkeit an mehreren
  Routern ergibt höchstens `probable`. Gemeinsame Ursachen (zentraler Internetzugang, Pfad eines
  Segments, gemeinsamer Namensserver) verknüpfen nur Router, die technisch davon abhängen, und
  nur Befunde desselben Glieds und derselben Adressfamilie. Verknüpfungen verbergen oder ändern
  keinen Befund.
- **Statistik, Baselines, Wert (`diag_stats.py`, `diag_baseline.py`, `diag_score.py`).**
  Mittel, Jitter, Verlust und Abdeckung je Reihe in den Fenstern 1 h, 24 h, 7 d und 30 d;
  Lücken (keine Messung, Neustart, WAN-Ausfall während ein Router anläuft) fließen nie als
  Verlust ein; eine Antwort (REFUSED, SERVFAIL, HTTP außer 204) ist kein Verlust. Baselines (EWMA mit
  Hysterese) lernen nur Werte unterhalb der Austrittsschwelle und frieren bei einer Störung
  ein; langsame Drift über mehrere Tage wird getrennt erkannt. Netzqualitätswert 0 bis 100 aus sieben
  gewichteten Komponenten **mit Abdeckung und „geringe Aussagekraft“**; Komponenten ohne Daten
  gelten als unbekannt und nie als perfekt, ein Netz ohne Daten hat keinen Wert.
- **Begrenzter Verlaufsspeicher (`diag_store.py`).** `.storage/openwrt_router.net_diagnostics`,
  verzögertes Schreiben, beim Entladen sofort. Eigene Quoten: höchstens 64 Router-Messpunkte,
  32 Reihen für Home Assistant, 8 Reihen je Router, 169 Stunden- und 31 Tages-Buckets je
  Reihe, 64 Neustart-Lücken. Jede Quote ist getrennt: ein voller Messpunkt verdrängt keinen
  anderen. **Jedes Verwerfen wird gezählt** und im Status gezeigt. Ein Neustart von Home
  Assistant oder eines Routers ist eine Lücke, kein Verlust. Reihen ohne Buckets und Reihen
  entfernter Ziele geben ihren Quotenplatz frei (gezählt). Beschädigte Teile starten leer,
  ein unlesbarer Speicher bleibt als `.bak`.
- **HTTP-Routen (`diag_views.py`)** unter `/api/openwrt_topology/diagnostics`: `overview`,
  `history`, `details`, `settings` (lesen und ändern) und `run`. Alle mit Anmeldung. Reihenfolge
  der Prüfungen: Benutzer und Administrator, dann Panel-Zugriff, dann geladene Integration,
  dann laufendes Modul, dann (nur `run`) eingeschaltetes Modul, **erst danach Query und Body**.
  Einstellungen ändern und `run` nur für Administratoren, `run` zusätzlich über den Guard des
  Cores (aktive Aktion, Rate-Limit, Audit). Body höchstens 8 KiB und höchstens Tiefe 3, nur
  bekannte Schlüssel; Ziele nur über ihre ID. Fehler tragen nur eine feste Meldung, einen Code
  und höchstens Feldname und Grund: 400 ungültig, 403 nicht erlaubt, 404 unbekanntes Ziel oder
  unbekannter Router, 409 aus / belegt / Konflikt, 410 Integration entladen, 413 Body zu groß,
  422 Ziel abgelehnt, 429 Rate-Limit (mit `Retry-After`), 503 Modul oder Core läuft nicht.
- **Entitäten (`diag_entities.py`).** Sechs Flotten-Sensoren (Netzqualität, Überwachungs-
  abdeckung, aktive Befunde, Home-Assistant-Internet-Latenz, -Verlust (24 h), DNS-Antwortzeit)
  und je Router, der schon ein Gerät hat, ein Binärsensor „Gateway erreichbar“; höchstens
  6 + N Entitäten, nie eine je Ziel. Es gibt sie nur bei eingeschaltetem Modul; Ausschalten
  entfernt sie aus der Entity-Registry. Ohne Daten ist der Wert `None` (unbekannt), nie 0.
- **Zwei Vorfallstypen der Netzwerk-Intelligenz (`net_rules.py`, `net_engine.py`).**
  `wan_gateway_changed` (nächster Hop eines Routers hat gewechselt) und `dns_server_changed`
  (die Menge seiner DNS-Server hat gewechselt), beide Schwere „info“, ohne Cooldown, nie
  Wurzel. Sie werden nur von Ursachen **desselben Routers** übernommen: `wan_down` dieses
  Routers sowie `router_unreachable` und `system_reboot` dieses Routers (nur wenn die
  Änderung nach Beginn des Ausfalls liegt); `lan_unreachable` übernimmt wie bisher alles in
  seinem Fenster. Eine Wurzel eines anderen Routers übernimmt sie nie, und `wan_down` eines
  anderen Routers nimmt ihre Ereignisse nicht mit. Die bestehende Korrelation, die Schwellen
  (`DEFAULT_SETTINGS`) und die Wurzelränge bleiben unverändert.
- **Kontext eines Befunds (`diag_context.py`).** Konfigurationsänderungen (Configuration
  Manager) und Vorfälle des Security Centers **desselben Routers** im Fenster von 30 min
  werden als Kontext verknüpft, höchstens `probable` und nie stärker als der Befund selbst;
  nur Bereiche, die die Klasse technisch erklären können (ein fehlender Standardweg ist ein
  Routing-Problem, keine VLAN-Änderung). Fehlt eine Quelle oder ist sie aus, steht
  `context_unavailable` mit Grund, nie „keine Änderung“.
- **Panel-Tab „Netzwerkdiagnose“** unter Enterprise (nach „Konfiguration“ und „Security
  Center“): Übersicht, Verlauf, für Administratoren manuelle Diagnose und Einstellungen. Der
  Tab liest nur über die Routen oben; ausgeschaltet erklärt er, was das Modul tut, ohne
  Wert. Das Frontend-Bundle ist neu gebaut.
- **Diagnose-Download:** neuer Block `network_diagnostics` (Zustände, Gründe, Router- und
  Ziel-IDs, Zähler; ohne Adresse, Host oder Domain). Die neuen Adressfelder des Polls
  (`wan_status.diag_facts`) werden zusätzlich geschwärzt; die gemeinsame Schlüsselliste
  `DIAGNOSTICS_TO_REDACT` bleibt unverändert.

### Bekannte Grenzen

- **Keine Tests auf dem Router.** Ping, `nslookup` und `traceroute` auf dem Router gibt es in
  dieser Version nicht. Vorhanden sind nur die Schnittstelle dafür und die Prüfung, ob ein
  Router es könnte; es gibt keinen Ausführer und **kein ACL-Recht**, das es erlauben würde.
  Der Status meldet `router_probes: not_available` (`no_executor`).
- **Kein externes Ziel ist voreingestellt.** Ohne bestätigte Ziele wird nichts Externes
  gemessen; Internet- und DNS-Glied bleiben dann unbekannt. Aus dem Poll allein kommen nur
  Router-, WAN- und Routenfakten. Das Gateway-Glied eines Routers ließe sich nur mit einer
  Messung am Router direkt messen; deshalb ist der Binärsensor „Gateway erreichbar“ in dieser
  Version unbekannt (Grund `not_measured`).
- **Die Detail-Route hat noch keine Ansicht im Panel** (`details` ist nur über HTTP lesbar).
- **Ziele und Bereichslisten sind im Panel nur lesbar.** Sie enthalten Rechnernamen und
  Adressen und werden über die Route `settings` geändert, nicht im Panel.
- **Schwellen sind begründete Annahmen, nicht an echten Daten abgestimmt:** Gewichte und
  Punktetabellen des Werts, Schwellen und Lernzeit der Baselines.
- **Die bestehende TCP-Messung des Coordinators bleibt unverändert:** je Poll und Router eine
  Verbindung von Home Assistant zu `8.8.8.8:53` (`ping_ms`). Ihre Bereinigung folgt in einem
  eigenen PR; sie gehört nicht zur Netzwerkdiagnose und ist in deren Last nicht enthalten.
- **Die Jitter-Basislinie** ist als Baustein vorhanden, wird von der Laufzeit aber noch nicht
  gespeist; Jitter steht nur in den Fenster-Zahlen und im Wert.
- **Nicht getestet** gegen echte Router, echte Ziele oder eine echte Home-Assistant-Instanz;
  die Tests laufen ohne Geräte und ohne Netz.

## [1.46.2] - 2026-11-21

### Behoben

- **Security Center: Die Abdeckung sinkt nicht mehr, wenn eine Quelle dazukommt.** Lieferte
  das Gateway Firewall-Zeilen, fiel die Abdeckung von 71 auf 65 % und der Deckel des
  Sicherheitswerts von 86 auf 82. Zwei Ursachen, beide behoben:
  - Firewall-Log und DNS-Log sind **Flotten-Quellen**: Sie gelten als verfügbar, sobald ein
    Router wirklich Zeilen geliefert hat (nicht bloß eingetragen). Bisher zählte der
    schlechteste Zustand aller Router, und Access Points liefern diese Zeilen nie. Übersicht
    und Log-Pfad-Ansicht sagen jetzt „von N von M Routern“ (`coverage.fleet`,
    `log_path.status[].routers_delivering/routers/rate_limited`) und zeigen dieselben Zahlen.
    Ein ratenbegrenzter Lieferant bleibt „eingeschränkt“ (`rate_limited`). Alle anderen Quellen
    behalten die Regel „schlechtester Zustand“.
  - Einschränkungen senken die Abdeckung **monoton**: Der Abzug eines Faktors entfällt, solange
    eine seiner erwarteten Quellen flottenweit fehlt (sie ist schon als fehlende Quelle
    gezählt), und alle Abzüge zusammen bleiben unter einem halben Quellenanteil
    (`LIMITATION_SHARE_CAP`). Im beobachteten Fall steigt die Abdeckung jetzt auf 79 %, der
    Deckel auf 90.
- **Security Center: `fw_inter_vlan` meldet nicht mehr dauerhaft `dest_zone_unknown`.**
  fw4-Zeilen nennen die Zielzone nie, und die ausgehende Schnittstelle (`OUT=`) wurde zwar
  gelesen, aber nicht genutzt. Die Zielzone kommt jetzt in dieser Reihenfolge aus: einer
  konfigurierten Zuordnung Schnittstelle → Zone (gebaut, heute ohne Lieferant: der
  Configuration Manager gibt Modulen keinen Lesezugriff auf gespeicherte Versionen), einer aus
  den Zeilen gelernten Zuordnung (in den Ketten `in`/`forward` ist die Präfix-Zone die Zone von
  `IN=`; begrenzt, nur im Speicher, nie über der konfigurierten, widersprüchliche Werte bleiben
  unbekannt) und zuletzt `subnet_zones`. Zeilen der Kette `in` mit leerem `OUT=` zählen nicht
  als Inter-VLAN. Kein zusätzlicher Router-Aufruf.
- **Security Center: Ein privates Ziel außerhalb von `subnet_zones` gilt nicht mehr als extern.**
  Es bleibt unbekannt (mit `dest_zone_unknown`); nur öffentliche Ziele zählen als extern.
- **Security Center: fw4-Format bestätigt.** Zwei echte Zeilenformen (`reject … forward:` mit
  UDP und zweitem `LEN=`, `reject … in:` mit leerem `OUT=` und ICMP) liest der Parser;
  `FORMAT_CONFIRMED["fw4_nflog"]` ist wahr, und die Firewall-Erkennungen tragen im Panel nicht
  mehr „Format unbestätigt“ (DNS weiterhin). Nicht belegt bleiben die Kette `out`, die Urteile
  `drop`/`accept`, TCP-Flags und die Feldreihenfolge bei IPv6 (Fixture
  `fw4_kernel_unbelegt.txt`).
- **Security Center: Nach Rückkehr des Modulschlüssels wird nichts sofort automatisch
  erledigt.** Die 24 ruhigen Stunden zählen ab dem ersten Poll mit Schlüssel (oder ab dem
  letzten Befund, wenn der später liegt); vorher war die blinde Zeit als Ruhe gezählt. Ein
  Start, bei dem der Schlüssel sofort da ist, ändert nichts.
- **Security Center: Fehlende Core-Anbindung wird aus dem Poll neu versucht.** Fehlt beim
  Start die Configuration API oder scheitert die Anmeldung der Ereignisse, versucht der Poll
  die Anbindung alle 5 Minuten erneut, solange ein Core läuft. Eine Warnung je Zustand „nicht
  gebunden“ (ohne Identitäten), kein Router-Aufruf, Fehler stören den Poll nie.
- **Security Center: Geräte, die ohne Schlüssel auffällig wurden, bekommen ihren Hinweis.**
  Beim ersten Poll mit Schlüssel holt das Center den Hinweis für jedes dann noch auffällige
  Gerät einmal nach (nur im Speicher, höchstens 256 Geräte). Bisher sammelte das
  Vertrauensbuch die Indikatoren weiter, der Hinweis ging aber verloren.
- **Security Center: Reserve für Konfiguration und Geräte.** Von den 50 Plätzen der Klasse
  „andere“ sind 10 nur für Nicht-WLAN-Quellen; WLAN-Hinweise belegen höchstens 40, eine
  WLAN-Flut blockiert keinen Drift- oder Geräte-Hinweis mehr. Keine Verdrängung: ein neuer
  WLAN-Hinweis bei voller Quote wird gezählt (`incidents_wifi_quota_dropped`) und einmal je
  Stunde in der Zeitleiste vermerkt. Die Zuordnung kommt aus der Datenquelle des Detektors
  (`from_wifi`); ältere Stände mit mehr als 40 WLAN-Hinweisen laden vollständig. Panel und
  Diagnose zeigen den WLAN-Anteil.
- Diagnose: `interface_zones` mit Zählern der Zuordnung (ohne Namen), `wifi_incidents`,
  `missed_device_hints`.
- Doku: Die Abdeckung ist der Anteil der erwarteten **Datenquellen**, nicht der Erkennungen.

## [1.46.1] - 2026-11-20

Configuration Manager: Router, die als „Unvollständig“ dastanden, obwohl sie mehr können.
Keine neue Vertragsangabe, keine Änderung am Core, Maskierung unverändert.

### Behoben

- **Das erste Backup klärt den Archivweg.** Lässt die Prüfung bei einem HTTPS-Eintrag den
  cgi- oder den SSH-Weg „ungeprüft“ (`not_probed`), fordert ein Lauf ohne festen Typ das
  Archiv an. Gelingt es nicht, bleibt der UCI-Snapshot: `uci_snapshot`/`ok`, wenn jeder Weg
  „nicht vorhanden“ oder „keine Rechte“ meldet, sonst `partial`. Vorher sicherte so ein Lauf
  still nur UCI.
- **cgi-Archiv trotz unlesbarer Paketliste.** Mit dem rpcd-Recht `cgi-io: backup`, aber
  unlesbarer Paketliste fragt der Lauf das Archiv an; die Fähigkeit `config.cgi_backup` zeigt
  dabei „noch nicht geprüft“, nicht „verfügbar“. Erst ein echter cgi-Archivlauf belegt sie
  (Archiv erhalten: verfügbar; abgelehnt: dessen Grund), sichtbar ab der nächsten Prüfung.
  Ein Archiv über SSH zählt dafür nicht. Eine gemerkte Ablehnung gilt nur für die Anzeige:
  Der Lauf fragt das Archiv weiter an, nach dem Installieren von `cgi-io` also ohne
  HA-Neustart; bestätigt rpcd das Recht, entfällt eine gemerkte Rechte-Ablehnung.
- **Fehlende optionale UCI-Configs** (`sqm`, `mwan3`, `upnpd`, `openvpn`, `ddns`, `usteer`,
  `firewall`, `dhcp`, `wireless` …) sind „nicht vorhanden“, nicht `uci_failed` und machen
  keine Version `partial`. Ursache: ubus meldet „nicht gefunden“, der SSH-Ersatzweg war wegen
  des noch nicht bestätigten Host-Keys gesperrt, und diese Sperre ersetzte die Antwort. Ein
  „nicht gefunden“ von ubus geht jetzt gar nicht mehr zu SSH; nur eine echte ACL-Sperre
  nimmt den Ersatzweg und bleibt ein Fehler, wenn er scheitert. `network` und `system` gibt
  es auf jedem OpenWrt-Router: Fehlen sie, ist der Lauf `partial` (`incomplete`).
- **Lauf ohne Archivversuch** nennt den Grund je Weg: `archive_not_attempted:cgi.<Ursache>`,
  `archive_not_attempted:ssh.<Ursache>` oder `archive_not_attempted:requested`.
- **Lauf mit gescheitertem Archiv** nennt den Grund je versuchtem Weg:
  `archive_unavailable:<Weg>.<Fehlerklasse>` (bei HTTP zusätzlich
  `archive_unavailable:cgi.insecure_transport`); läuft die Zeit für das Archiv als Ganzes ab,
  bekommt jeder Weg der Kette `<Weg>.timeout`. Das Panel zeigt sie in Klartext.
- **SSH-Port zu ist nicht „Router nicht erreichbar“.** Root auf HTTPS, `cgi-io` fehlt, SSH
  (Port 22) von Home Assistant aus nicht erreichbar: Der Lauf bleibt `partial`
  (`unreachable`/`timeout`), aber das Panel nennt den SSH-Weg statt „Der Router war nicht
  erreichbar“ und als nächsten Schritt, SSH freizugeben oder `cgi-io` zu installieren.
- **Host-Key-Grund sichtbar.** `ssh_host_key:<Grund>` erscheint als fester Code statt
  `**REDACTED**`; nur die festen Gründe des Cores kommen zurück, alles andere bleibt maskiert.
- **Panel „Unvollständig“** zeigt Fehlerart, Gründe in Klartext und den nächsten Schritt
  (zum Beispiel „SSH-Host-Key bestätigen“; bei einem ungeprüften Weg „Jetzt sichern“, weil
  dieser Lauf das Archiv anfordert).
- **Panel „Prüfsumme“** zeigt die Prüfsumme des gespeicherten Inhalts (Archiv, sonst
  UCI-Snapshot) oder „–“, nie mehr die des Inventars, die auf allen Routern gleich aussah.
- **Panel „Leserechte fehlen“** nur noch, wenn sie wirklich fehlen; läuft das Archiv (etwa
  als root per SSH), ist das ACL-Angebot als optional beschrieben.
- **Panel „Letztes Backup“** zeigt „letzter Versuch: unvollständig, <Zeit>“ statt „noch keins“,
  wenn es nur unvollständige Läufe gibt.

### Tests

- Neu: `tests/test_config_partial_v1461.py` (End-to-End Runtime → Core → echter Provider,
  nur die Router-API ist ein Fake), Panel-Tests `configPartial.test.mjs`; der Pin-Speicher für
  SSH-Host-Keys trennt Router strikt nach Router-ID (Test, keine Code-Änderung). Die festen
  Weg-Codes (`archive_not_attempted:…`, `archive_unavailable:…`) kommen unmaskiert durch
  (Test, keine Code-Änderung).

## [1.46.0] - 2026-11-20

Security Center: eine Beobachtungsschicht für das Netz auf dem Enterprise Core von 1.44.0 und
den Modulen Netzwerk-Intelligenz, Client-Stabilität und Configuration Manager. Es **beobachtet
nur**: keine Sperren, keine Quarantäne, keine Scans, keine Firewall-Änderung. **Standardmäßig
aus**; ausgeschaltet gibt es keinen Beobachter, keinen Listener, keinen Socket und keine
Schreibvorgänge. **Kein zusätzlicher Router-Aufruf je Poll.** Nutzerdoku: `docs/security-center.md`.

### Hinzugefügt

- **Security Center (`security_center.py`).** Ein Center je HA-Instanz verbindet die reinen
  Module `security_*` mit Daten, die die Integration schon hat: Netzwerk-Intelligenz (als
  Poll-Beobachter: WLAN-Zeilen, NI-Ereignisse, Uptime, Clients), Client-Stabilität
  (Live-Zustand für das Vertrauensbuch) und den Enterprise Core (Drift-Ereignisse,
  `router.forgotten`, Fähigkeiten, Modulschlüssel). Vergisst der Core einen Router, bevor das
  Center läuft, gleicht das Center beim Start mit der geladenen Router-Registry ab; eine
  unbekannte oder nicht geladene Registry löscht nichts. **Kein zusätzlicher Router-Aufruf je Poll** (Test zählt die ubus-POSTs mit und
  ohne Center).
- **Aus heißt aus:** ohne `enabled` liest das Center nur seinen Speicher; kein Beobachter,
  kein Listener, keine Schreibvorgänge, keine Ereignisse. NI-Vorfälle, NI-Zähler,
  Health-Score und Client-Stabilität sind mit inaktivem und aktivem Center identisch
  (Regressionstest mit drei Durchläufen).
- **Eigene `sec_*`-Hinweise** (offen / erledigt / bestätigt, höchstens 100, eigene Zähler,
  eigene Ereignisse über den Core im Security-Ring). NI-Vorfälle werden nur per ID verknüpft,
  nie geändert oder unterdrückt; deckt ein offener NI-Vorfall einen Befund schon ab, steht nur
  ein verknüpfter Eintrag in der Zeitleiste.
- **Obergrenze der Hinweise:** höchstens 100, aufgeteilt in **zwei feste Quoten ohne
  Verdrängung zwischen ihnen:** höchstens 50 Hinweise vom Syslog-Empfänger (Firewall, DNS;
  Absender per UDP im LAN fälschbar) und höchstens 50 aus allen anderen Quellen (WLAN,
  Konfigurationsänderung, Vertrauensbuch; WLAN-Befunde lassen sich über Funk auslösen). Die
  Klasse folgt aus der Datenquelle des Detektors, nie aus dem Zeileninhalt. In einer vollen
  Klasse macht der älteste erledigte Hinweis dieser Klasse Platz; offene und bestätigte werden
  nie entfernt, bestätigte zählen mit. Sonst wird nur der neue Hinweis dieser Klasse verworfen
  und gezählt (`limits.incidents_log_quota_dropped` bzw. `limits.incidents_other_quota_dropped`,
  je Klasse höchstens ein Zeitleisten-Eintrag je Stunde); die andere Klasse bleibt unberührt.
  Ältere Speicherstände mit mehr als 50 in einer Klasse laden vollständig und heilen sich, wenn
  Hinweise erledigt werden; bis dahin zählt `limits.incidents_cap_dropped`, was an der
  Gesamtgrenze scheitert. Die Herkunft (`from_logs`) übersteht einen Neustart. Ereignisse über
  den Core zu neuen oder wieder geöffneten Hinweisen: höchstens 20 je 10 min, der Rest wird
  gezählt (`limits.events_throttled`).
- **Erneut beobachtet:** Ein neuer Befund zu einem bestätigten Hinweis, der später als 24 h
  nach dem letzten kommt, steht als Eintrag in der Zeitleiste, höchstens einmal je Hinweis und
  24 h (Zeitpunkt am Hinweis, übersteht einen Neustart); steigt die Schwere, immer.
- **Geschlüsselte IDs:** Hinweis-, Ereignis- und Korrelations-IDs sowie Dedup-Marken, die
  gespeichert, gesendet oder ausgegeben werden, sind HMAC-Werte mit dem Modulschlüssel des
  Cores und lassen sich mit einer Liste möglicher MACs nicht zurückrechnen. **Ohne
  Modulschlüssel zeichnet das Center keine Hinweise auf** (Zustand „nicht bereit“, Grund
  `module_key_missing`; Befunde nur gezählt, Gerät bestätigen und benennen ergibt 409
  `not_ready`). Solange setzen Befunde keinen Indikator im Vertrauensbuch und offene Hinweise
  werden nicht automatisch erledigt. Der Poll fragt den gebundenen Core alle 5 Minuten erneut
  nach dem Schlüssel (kein Router-Aufruf), mit einer Warnung je „nicht bereit“-Zustand ohne
  Identitäten. Ältere Speicherstände laden ohne Fehler.
- **Drift → Segmentierung:** eine Konfigurationsänderung in VLAN/Firewall/Interface (Bereiche
  aus dem Vergleich zweier gespeicherter Versionen, kein Router-Kontakt) ergibt genau einen
  Hinweis mit Verweis auf die Drift-ID. Ein Befund kurz nach einer Konfigurationsänderung wird
  nur zeitlich verknüpft, ohne Ursachenbehauptung.
- **Speicher** (`.storage/openwrt_router.security_center`, höchstens 512 KB, verzögertes
  Schreiben, beim Entladen sofort; beschädigte Abschnitte starten leer, ein unlesbarer Speicher
  bleibt als `.bak`): Einstellungen, Vertrauensbuch, Baselines, maskierte Hinweise, Zeitleiste
  (2000 Einträge / 14 Tage), Dedup-Marken. Keine HA-Benutzer-IDs.
- **Manuelle Aktionen** (Gerät bestätigen, Namen setzen, Hinweis-Status, Einstellungen) nur für
  Administratoren über den Core-Guard, jede auditiert. Keine Quarantäne.
- **Übersicht:** Score mit Faktoren und Abdeckung (ohne Quelle `None`, nie „gesund“),
  Hinweise, Zeitleiste mit Filtern, Geräteliste, Verfügbarkeit je Erkennung (verfügbar /
  eingeschränkt / nicht verfügbar mit Grund, „Format unbestätigt“ für Firewall- und DNS-Logs).
  Klartext nur für Administratoren, sonst Pseudonyme. Der Collector-Weg meldet „nicht
  verfügbar“ mit Grund.
- **Syslog-Empfänger (`security_syslog.py`):** lokaler UDP-Listener (Standardport 5514) für
  das Remote-Log der Router (`logd` `log_ip`/`log_port`). Er bindet **nur**, wenn das Center
  an ist und der Log-Weg `syslog` gewählt ist; sonst gibt es keinen Socket. Absender nur aus
  der Router-Registry (IP-Literale der Verwaltungsadressen, keine DNS-Auflösung, mehrdeutige
  Adressen ausgeschlossen); fremde Absender werden verworfen und gezählt. Zeilen über 2048 Byte
  werden abgeschnitten, Token-Buckets je Absender und gesamt sowie ein Puffer mit höchstens
  4000 Einträgen begrenzen Speicher und CPU (alles gezählt). Zeilen erscheinen nie oberhalb
  von DEBUG im Log und werden nie ungefiltert gespeichert. Ein Bind-Fehler (Port belegt,
  keine Berechtigung) macht die Quelle „nicht verfügbar“ mit Grund, das Setup läuft weiter;
  ein neuer Versuch alle 5 min aus dem Poll. Verliert ein Router Zeilen an eine Rate oder den
  vollen Puffer, sind seine Firewall- und DNS-Erkennungen bis 5 min nach der letzten
  verworfenen Zeile „eingeschränkt“ (`rate_limited`), mit Einschränkung im Sicherheitswert und
  geringerer Abdeckung. Ein Wechsel des Log-Wegs schließt den Socket;
  erneut gesendete Zeilen filtert der gemeinsame Deduper. Grenze: UDP-Absender sind im LAN
  fälschbar, die Liste filtert Rauschen, sie authentifiziert keinen Router.
- **HTTP-Routen (`security_views.py`)** unter `/api/openwrt_topology/security`, alle mit
  Anmeldung: Übersicht (mit Filtern), Hinweis-Details, Verfügbarkeit der Erkennungen und
  Einstellungen lesen (Administratoren; andere Benutzer nur bei für alle geöffnetem Panel,
  dann mit Pseudonymen und der Subnetz-Zuordnung nur als Anzahl); Einstellungen ändern
  (hier wird das Center eingeschaltet), Gerät bestätigen oder benennen und Hinweis-Status
  setzen nur für Administratoren. Gerät bestätigen (`/devices/confirm`) und benennen
  (`/devices/name`) tragen die MAC im Body, nie im Pfad. Strenge Prüfung von Query und
  Body (bekannte Schlüssel,
  Typen, Bereiche, höchstens 4 KiB, zu tief verschachteltes JSON ist 400); Fehler tragen nur
  eine feste Meldung, einen Code und höchstens Feldname und Grund. Eine Ablehnung durch den
  Guard des Cores ist 403 `authorization_denied` ohne Angaben des Cores.
- **Flotten-Sensoren (`security_entities.py`):** Sicherheitswert, aktive und kritische
  Sicherheitshinweise, unbestätigte Geräte, Firewall-Protokolleinträge und WLAN-Anmeldefehler
  der letzten Stunde, Abdeckung der Erkennung. Werte nur aus dem Center (keine Router-Aufrufe,
  per Signal aktualisiert); ohne liefernde Quelle `None` (unbekannt), nie 0, auch für aktive
  und kritische Hinweise; ist das Center nicht bereit (kein Modulschlüssel), sind alle sieben
  Sensoren unbekannt. Wert und Abdeckung zählen nur geladene Router; die Hinweise und
  Grundlinien eines entladenen Routers bleiben gespeichert. Die Sensoren gibt es nur bei
  eingeschaltetem Center; Ausschalten entfernt sie aus der Entity-Registry.
- **Panel-Tab „Security Center“** unter Enterprise (neben „Konfiguration“) mit den Bereichen
  Übersicht, Zeitleiste, Geräte, Erkennungen und Einstellungen sowie dem Detail eines
  Hinweises. Der Tab liest nur über die Routen oben; Schreibknöpfe haben nur Administratoren.
  Bei ausgeschaltetem Center erklärt er, was das Center tut und nicht tut. Gerät bestätigen und
  Hinweis-Status setzen fragen vor dem Senden einmal nach; ohne Modulschlüssel zeigt der Tab
  „Nicht bereit“, nie „keine Befunde“.
- **Diagnose:** neuer Block `security_center` am Ende (nur Zähler, Zustände und Gründe;
  maskiert und geschwärzt, keine MAC, Adresse, Hostname, Benutzer-ID oder Schlüssel).

### Hinweise

- **Standardmäßig aus.** Einschalten im Panel unter Enterprise → Security Center (nur
  Administratoren). Es gibt keinen Optionsdialog und keinen Dienst dafür.
- **Keine neuen Router-Rechte.** Die ACL bleibt unverändert; das Security Center schreibt
  nichts auf einen Router. Den Log-Versand der Router (`log_ip`) richtet der Nutzer selbst ein
  (Befehle und Rückweg in `docs/security-center.md`).
- **Firewall- und DNS-Befunde markieren kein Gerät** im Vertrauensbuch: ihre Logzeilen nennen
  eine IP-Adresse, und es gibt kein Nachschlagen IP → MAC.
- **Keine DNS-Namen im Klartext** an DNS-Hinweisen; eine Einstellung dafür gibt es nicht (die
  frühere Option `keep_dns_names` ist entfernt, ein Speicherstand mit ihr lädt weiter).
- **Der Collector-Weg ist noch nicht verfügbar** (`log_path: collector` meldet „nicht
  verfügbar“). Firewall- und DNS-Erkennungen setzen den Syslog-Weg voraus; ihre Logformate sind
  an echten Geräten unbestätigt.
- **Nicht getestet** gegen echte Router oder eine echte Home-Assistant-Instanz; die Tests
  laufen ohne Geräte.

## [1.45.0] - 2026-11-19

Configuration Manager: Konfigurations-Backup für OpenWrt-Router in Home Assistant, auf dem
Enterprise Core von 1.44.0. **Standardmäßig aus** (Option `config_backup_enabled` je Router);
bei ausgeschaltetem Backup gibt es **0 zusätzliche Router-Aufrufe**, keine neue Datei auf der
Platte und keine geänderte `unique_id` oder Entity-ID. Nutzerdoku: `docs/configuration-manager.md`.

### Hinzugefügt

- **Backups mit Versionen:** je Router ein wiederherstellbares Archiv (`sysupgrade -b`-Format,
  über den LuCI-Endpunkt `cgi-backup`, sonst per SSH als root), ein normalisierter
  UCI-Snapshot für Vergleiche und ein Paket- und Systeminventar. Router ohne Archivweg
  bekommen nur den Snapshot. Dedup über den Inhalts-Hash, Aufbewahrung 7 täglich / 4
  wöchentlich / 6 monatlich, geschützte Versionen, Prüfsummen (Core).
- **Zeitplan:** täglicher Lauf zur eingestellten Uhrzeit mit festem Versatz je Router (bis
  59 min), ein Lauf zurzeit (Parallelität 1), Nachholen nach HA-Start, ein Nachversuch nach
  15 min; zusätzlich ein Backup 300 s nach einem erkannten Release-Wechsel.
- **Drift-Erkennung:** Vergleich des aktuellen UCI-Stands mit der Bezugsversion, Bereiche
  und Risikostufen, kritisch bei Management-IP, VLAN, Firewall, SSH-Zugriff, Uplink und
  Web-Verwaltung; bestätigen oder als bekannt markieren, nie automatisches Zurücksetzen;
  „nicht vergleichbar“ ist ein eigener Zustand. Automatische Prüfung nach 5 min Entprellung,
  höchstens einmal je Stunde, höchstens 4 Drift-Versionen je Router und Tag.
- **Diff-Ansicht:** hinzugefügt / entfernt / geändert, nach Bereich und Risiko, Geheimwerte nur
  als „geändert“.
- **Restore-Prüfung:** Kompatibilität (blockierend: anderes Board, anderes Switch-Modell,
  ungültiges Archiv, falsche Prüfsumme), Vorschau und Risiken, Anleitung für die manuelle
  Wiederherstellung und eine Prüfliste danach.
- **Panel:** Enterprise → Konfiguration (nur Administratoren): Übersicht, Router-Detail,
  Versionen, Drift, Vergleich, Export mit Freigabe, Zugang (SSH-Pin, ACL-Angebot).
- **Sensoren je Router:** `config_last_backup`, `config_backup_status`, `config_versions`
  (Diagnose) und der Binärsensor `config_drift`.
- **Dienst `openwrt_router.create_config_backup`** (`device_id`, optional `note`) mit
  Antwort je Router; als Schritt vor einem Firmware-Update gedacht (die Integration hat keinen
  eigenen Update-Pfad).
- **Optionen** `config_backup_schedule` (`daily` / `off`, Vorgabe `daily`),
  `config_backup_time` (Vorgabe `03:30:00`) und `config_drift_check` (Vorgabe an), nur sichtbar,
  wenn der Backup-Provider angemeldet ist oder das Backup an ist.
- **Diagnose:** Block `config_manager` ohne Snapshots, Diffs, Notizen und Benutzer-IDs.

### Sicherheit

- **Nur Administratoren:** alle Routen des Managers (403 für alle anderen, auch bei offenem
  Topologie-Panel), `Cache-Control: no-store`, Benutzer-IDs nur als Pseudonym.
- **Maskierung auf dem Server** für Antworten, Logs, Ereignisse und Diagnose; Geheimwerte
  stehen im Snapshot nur als gesalzene HMAC-Prüfwerte.
- **Archivprüfung ohne Entpacken:** Pfade, Symlinks, Größen- und Verhältnisgrenzen (höchstens
  16 MiB komprimiert, 64 MiB entpackt, 5000 Mitglieder).
- **Export nur mit Freigabe:** Antrag, Bestätigung, genau ein Download je Freigabe (15 min
  gültig), neu berechnete Prüfsumme vor der Auslieferung, Eintrag im Audit-Log.
- **Ablage** unter `<HA-Konfiguration>/openwrt_router/config_backups/` (Ordner `0700`,
  Dateien `0600`), nie unter `www`; nichts geht an externe Dienste.

### Hinweise

- **Standardmäßig aus.** Einschalten je Router in den Optionen (`config_backup_enabled`).
- **Neue Router-Rechte nur auf Angebot.** Die ACL-Stufe `config_backup_read` (`cgi-io: backup`,
  `uci`, `rpc-sys: packagelist`, alle lesend) wird nur bei eingeschaltetem Backup angeboten und
  erst nach ausdrücklicher Einzelfreigabe eines Admins auf den Router geschrieben. **Sie gibt
  Home Assistant Lesezugriff auf alle Geheimnisse des Routers.**
- **Keine automatische Wiederherstellung.** Die Integration spielt nichts auf einen Router
  zurück; die Wiederherstellung machen Sie von Hand (LuCI oder `sysupgrade -r`) und ist nicht
  automatisch umkehrbar.
- **Archive enthalten WLAN-Passwörter, Schlüssel und Passwort-Hashes im Klartext.** Keine eigene
  Verschlüsselung; HA-Backups verschlüsseln.
- Keine Migration nötig: bestehende `unique_id`s und Entity-IDs bleiben; der Manager hängt sich
  nicht in den Poll (`coordinator.py` ist unverändert).

### Sicherheit

- **Host-Key-Pinning für das SSH des Managers:** Archiv per `sysupgrade`, `uci show` und
  Paketliste laufen nur über den gepinnten SSH-Weg des Cores (erster Key ausstehend bis zur
  Bestätigung, abweichender Key abgelehnt); Fehlerklasse `denied` mit Grund `ssh_<grund>`.
- **Routen-Pseudonyme mit Modul-Schlüssel:** Benutzer-Pseudonyme in den Antworten der Routen
  sind mit dem abgeleiteten Modul-Schlüssel des Cores gesalzen.

### Bekannte Einschränkungen

Ausführlich in `docs/configuration-manager.md`, Abschnitt 13.

- SSH des Managers nur mit bestätigtem Host-Key: bis zur Bestätigung im Panel kein Archiv
  und keine UCI-Daten per SSH.
- Größenlimit der Aufbewahrung (Core): eine gute geplante Version kann früher fallen als nötig.
- Dedup verlangt neben dem Inhalts-Hash byte-gleiche Dateien (Core seit 1.44.0).
- Die Warnung „zu wenig Platz auf dem Router“ der Restore-Prüfung erscheint nicht (der freie
  Platz wird nicht gelesen).
- Kein Löschen im Panel, Beschreibung nur beim Anlegen, keine Vergleiche zwischen Routern,
  Freigaben gehen bei einem HA-Neustart verloren.
- Laufzeit und Größe eines echten `sysupgrade -b` wurden nicht an Geräten gemessen.

### Nachträge zum Enterprise Core (aus PR #56, jetzt in 1.45.0)

#### Added

- Enterprise Core: Module bekommen einen eigenen, abgeleiteten Schlüssel
  (`api.async_get_module_key(module, purpose)`, HKDF-SHA256 aus dem
  Installations-Schlüssel); nur für Module mit registriertem Event-Präfix, nie in Log,
  Diagnose oder Event. Er trennt Module gegen Versehen, nicht gegen feindlichen Code im
  selben Prozess.
- Enterprise Core: `pseudonymise_identifier` / `pseudonymise_fields` ersetzen MAC, IP,
  Hostname, SSID, BSSID und Client-Kennungen durch stabile Pseudonyme (`mac_…`, `ipa_…`,
  `hst_…`, `ssd_…`, `bss_…`, `cli_…`) unter einem Modul-Schlüssel.
- Enterprise Core: Module können eigene Events als sicherheitsrelevant markieren
  (Sicherheits-Audit) und eigene Event-Typen als audit-pflichtig registrieren (nie
  zusammengefasst); `register_event_prefix` gibt einen Entferner zurück.
- Enterprise Core: zwei neue Fehler für Module, `RateLimitedError` (`rate_limited`,
  mit `retry_after`, wiederholbar) und `SafetyRefusedError` (`safety_refused`, mit
  `reason`, nicht wiederholbar). Beide Fehlerklassen landen nie in gespeicherten
  Versionsdaten.
- Enterprise Core: neue Guard-Klasse `active` für Aktionen, die am Router oder im Netz
  etwas tun, ohne die Konfiguration zu ändern (Scan, Ping): Benutzer brauchen Admin,
  keine Freigabe, Audit im allgemeinen Ring, optional mit Ratenlimit je Router
  (`rate_limited` mit `retry_after`); das Limit gilt nur für bekannte Router, eine
  erfundene Router-ID wird abgelehnt (`unknown_router`) und kann das Limit eines echten
  Routers nicht mehr zurücksetzen. Module können ein sensibles Lesen als
  Admin-pflichtig für Benutzer registrieren (`sensitive_read=True`).
- Enterprise Core: Core-Events haben fünf optionale Felder für Module:
  `client_ref` (nur als Pseudonym `cli_…`), `confidence`, `classification`,
  `incident_ref`, `radio_id`.

#### Changed

- Enterprise Core, Maskierung: Nennt ein Record sein Feld in mehreren Namensfeldern
  (`key`, `name`, `field`, `param`, `parameter`, `setting`), werden alle geprüft; ein
  geheimer Name maskiert die Werte unabhängig von der Reihenfolge (Vertrag #114).
- Enterprise Core: Drift-Prüfung, Restore-Probelauf und Backup-Prüfung verlangen von
  einem Benutzer Admin-Rechte, wie schon Capture und Vergleich; die Ablehnung steht im
  Sicherheits-Audit. Die Backup-Prüfung braucht immer einen Akteur; ohne ihn wird sie
  abgelehnt (`actor_required`) statt ungeprüft ausgeführt (Sicherheitsprüfung von PR #56).
- Enterprise Core: Die Maskierung zeigt Kennungen unter wenigen Namen wie `rule_key` oder
  `translation_key`, aber nur in strenger Form (Core-ID oder kurzer Slug in
  Kleinbuchstaben); alles andere darunter, auch verschachtelte Daten, bleibt maskiert.
  `client_key`, `device_key`, `router_key`, `radio_key` und weitere Namen, die anderswo
  ein Schlüssel sind, werden wieder vollständig maskiert (Sicherheitsprüfung von PR #56).
  Zähler zeigen Zahlen nur, wenn ihr Name kein geheimes Wort enthält: `pin_total`,
  `otp_total` oder `auth_failures` bleiben maskiert wie bisher, `wan_failures` ist lesbar.
- Enterprise Core: Sicherheitsrelevante Modul-Events haben im Sicherheits-Audit eine
  eigene Quote (100 je Modul, 500 für alle Module) und verdrängen nie mehr Einträge des
  Core; ein flutendes Modul verliert seine eigenen ältesten Einträge (gezählt, einmal im
  Log), nicht die eines anderen Moduls.
- Enterprise Core: Das Benutzer-Pseudonym (`usr_…`) im Core-Event bleibt über Neustarts
  gleich, sobald der Installations-Schlüssel existiert. Ohne Schlüssel ist es je Lauf
  zufällig; das steht einmal im Log und im Zähler `bus_salt_ephemeral`.
- Enterprise Core: Der Entwicklervertrag beschreibt jetzt, was der Code tut (Lesen über
  den Guard, Modulnamen und Capability-Präfixe, alle reservierten Präfixe in einer
  Tabelle, Flotten-Kennung `-`). `registry.get("-")` sagt zusätzlich `fleet: true`.

## [1.44.0] - 2026-11-18

Enterprise Core: ein interner Unterbau für spätere Module (Konfigurations-Backup,
Security Center, Netzwerkdiagnose, WiFi RF). Keine neue Entität, keine geänderte
`unique_id`, keine geänderte Geräte- oder Entity-ID, keine neue Config-Entry-Version und
**0 zusätzliche Router-Aufrufe je Poll**. **Sichtbar wird:** Core-Ereignisse
(`openwrt_router_core_event`) erscheinen im Logbuch, beim ersten Start einmal
`router.registered` je Router, und im Recorder. Ein Fehler im neuen Code lässt weder einen Poll noch das
Setup eines Eintrags scheitern, er wird geloggt. Nutzerdoku: `docs/enterprise-core.md`.

### Added

- **Stabile Router-ID** (`rtr_…`) je Config-Entry, unabhängig von IP und Hostname, mit
  Flotten-Registry (Store `openwrt_router.router_registry`). Identität aus Daten, die der
  Poll ohnehin holt: IP-Wechsel, Hostname-Wechsel und Werksreset behalten die ID;
  gleiche Hardware in zwei Einträgen wird als *Duplikat vermutet* gemeldet, nie
  zusammengelegt; einen getauschten oder neu angelegten Router übernimmt nur ein Admin
  ausdrücklich (Adoption).
- **Capability-Erkennung** je Router (`transport.*`, `data.*`, `stream.*`, `pkg.*`) aus
  den Poll-Daten, neu bewertet nur bei Änderung. Neu in 1.44: `rf.txpowerlist`,
  `rf.survey`, `rf.scan` aus der verteilten rpcd-ACL (mit plain v8: `rf.scan`
  verfügbar, die anderen `permission_denied` mit den fehlenden Rechten; ACL unbekannt:
  `unknown` mit Grund). Module können eigene Capabilities unter ihrem Präfix melden
  (`security.`, `diag.`, `rf.`, `log.`).
- **Configuration API v1** (`async_get_configuration_api(hass, version=1)`) für Module.
  **Ohne Backup-Engine:** Es ist kein Provider eingebaut; alle `config.*`-Capabilities
  bleiben `unavailable`, bis ein Provider installiert ist, und der Core ruft dafür nie
  den Router.
- **Option `config_backup_enabled`** (Standard aus). Aus heißt: `config.*` ist
  `disabled`, der Provider wird nie aufgerufen, die ACL-Stufe `config_backup_read` wird
  abgelehnt. Der Schalter erscheint in den Optionen erst, wenn ein Provider installiert
  ist (oder solange er an ist).
- **Freigaben (Approval-Gate):** kritische Aktionen (Export, Löschen, ACL verteilen,
  SSH-Pin bestätigen/zurücksetzen, Schlüssel-Reset) nur für Admin-Benutzer, mit
  Antrag, Freigabe und einmaliger, an Router und Prüfsumme gebundener Ausführung.
- **Audit-Log** mit zwei Ringen (allgemein 1000, Sicherheit 500 Einträge, 90 Tage),
  HA-Bus-Event, Dedup mit Wiederholungszähler; Events tragen nur IDs, Zähler und
  Fingerprints.
- **Versionsspeicher** für spätere Konfigurations-Backups: GFS-Aufbewahrung (7/4/6),
  Größengrenzen, Prüfsummen, Sweep beim Start. Manuelle und `pre_*`-Versionen werden
  nie ausgedünnt; das Größenlimit nennt sie, falls es sie entfernen muss. Dedup nur bei
  byte-gleichen Artefakten (sha256 des Core). Beim Entfernen eines Eintrags werden
  seine Versionen nach `removed/<router_id>/` verschoben (auditiert).
- **Gestufte rpcd-ACL v9, nur als Angebot:** nichts wird automatisch geschrieben. Ein
  Admin beantragt die Stufen, sieht Unterschied und Risiken, gibt frei; dann sichert der
  Core die alte Datei, schreibt, startet rpcd neu, prüft die Capabilities neu und
  protokolliert Befehl und Rückweg auf dem Sicherheitsring. Eine verteilte gestufte ACL
  bleibt über HA-Neustarts erhalten (`ensure_acl_respecting_offer`, ohne zusätzlichen
  Router-Aufruf).
- **Gepinntes SSH** für den Config-Pfad und das ACL-Verteilen per SSH: eigener Store
  je Router (`openwrt_router.ssh_host_keys`, privat, atomar). Kein stilles TOFU: ein
  erstmals gesehener Host-Key wird *ausstehend*, bis ein Admin ihn bestätigt
  (`ssh_pin_confirm`); ein abweichender Key wird immer abgelehnt und auditiert;
  Zurücksetzen nur über `ssh_pin_reset`. Der bestehende SSH-Fallback des Polls bleibt
  unverändert.
- **Panel:** Navigationseintrag „Enterprise“ mit Untertab-Container; er bleibt
  verborgen, solange kein Modul einen Tab anmeldet.

### Migration

Nichts zu tun. Keine ID-Änderungen; bestehende Einträge bekommen ihre Router-ID beim
nächsten Start ohne Router-Kontakt. Neue Stores: `openwrt_router.router_registry`,
`openwrt_router.audit`, `openwrt_router.config_catalog`,
`openwrt_router.ssh_host_keys` (der Installations-Schlüssel
`openwrt_router.installation_key` erst, wenn ein Provider ihn braucht).

### Fixed

- **Handy: untere Leiste wieder bedienbar.** Unter 420 px lag der Kopf der
  geschlossenen, leeren Detailansicht („Details ×“) über der neuen
  Symbolleiste und fing jeden Tipp ab. Die geschlossene Detailansicht ist
  jetzt unsichtbar und nimmt keine Tipps mehr an; geöffnet sitzt sie über
  der Leiste. Am Desktop unverändert.
- **Speicheranzeige nach dem Start:** bis zum ersten Speichern (bis 5 min
  nach dem Start) steht in den Stabilitäts-Einstellungen „noch nicht
  gespeichert“ statt „–“.
- **Deutsche Zahlen auch in der Fußleiste** und überall, wo Datenraten und
  Datenmengen stehen (Traffic, Detailansicht, Verbindungs-Tooltip):
  „5,0 Mbit/s“, „8,9 GB“.
- **Screenreader:** die Symbole der Seitenleiste nennen wieder ihre Zahl,
  z. B. „Diagnose (3)“.
- **Detailansicht am Handy:** nimmt beim Zuklappen keine Tipps mehr an und
  bleibt bei wenig Bildschirmhöhe samt „×“ vollständig sichtbar.

### Security (Prüfung des Enterprise Core vor dem Release)

- **ACL-Stufen:** optionale Stufen dürfen nur noch exakt freigegebene Leserechte
  enthalten (Allowlist, keine Muster wie `*` oder `fil?`, Dateien nur lesen unter
  `/proc/net`, `/sys/class/net`, `/sys/class/ieee80211`); das Angebot zeigt dem Admin
  jedes Recht, nicht nur eine Prüfsumme.
- **Gepinntes SSH:** beim ersten Kontakt geht kein Passwort an den Router, bevor der
  Host-Key bestätigt ist; die Ausgabe ist begrenzt (Abbruch mit Meldung statt
  unbegrenztem Speicher).
- **Freigaben:** offene Anträge sind je Benutzer und insgesamt begrenzt; abgelaufene
  Anträge und Restore-Pläne geben ihre Daten frei.
- **Audit:** Daten werden vor dem Speichern maskiert (auch escaptes JSON, URL-kodierte
  und verschleierte Namen); Dedup-Fenster begrenzt; die Option „Konfigurations-Backup“
  wird beim Umschalten auditiert; die Diagnose zeigt Benutzer-IDs nur pseudonym.
- **Speicher:** der Startup-Sweep folgt keinen Links/Junctions; ein ersetzter
  Installations-Schlüssel meldet einen Reparaturhinweis; feindliches ACL-JSON vom
  Router (zu groß, zu tief) wird gezählt statt zu werfen; Backup-Namen kollidieren
  nicht mehr.

### Fixed (Enterprise Core)

- setup_retry fegt den Speicher nicht bei jedem Versuch neu; die Freigabe schreibt nur
  geänderte Stores.
- Ein defekter Store unter echtem HA (umbenannt zu `.corrupt.*`) gilt als
  fehlgeschlagenes Laden; Versionsdateien bleiben liegen, solange der Index
  wiederhergestellt wurde.
- `backup_recovered` auch nach einem deduplizierten Erfolg und nach einem Neustart.
- Capabilities: bekannt → unbekannt → anders bekannt meldet die Änderung.
- Einrichtung: wurde die ACL nicht geschrieben, nennt der Fehler den Grund (gestufte
  ACL behalten / ACL nicht lesbar / schon aktuell).

## [1.43.1] - 2026-11-17

Reine Panel-Korrekturen am Tab *Diagnose → Stabilität*; keine neuen
Router-Abfragen, Entitäten und Sensorwerte unverändert.

### Fixed

- **Deutsche Zahlen im ganzen Tab.** Alle Zahlen (Liste, Detail,
  AP-Vergleich, Einstellungen, Empfehlungen) laufen über eine Hilfsfunktion
  mit Dezimalkomma: aus „5.404 Abbrüche“ wird „5,4 Abbrüche/100 h“, aus
  „Speicher: 0.11 MB“ wird „0,11 MB“. Raten haben eine Nachkommastelle und
  die Einheit „/100 h“, Signal ganze dBm, Zähler ganze Zahlen.
- **AP-Vergleich in Rangfolge.** Die Liste kam nach interner AP-Kennung
  sortiert, die Rangnummer zählt aber nach den wenigsten Abbrüchen je
  100 Client-Stunden; die Liste folgt jetzt dem Rang. APs mit zu wenig Daten
  (unter 10 Client-Stunden) stehen danach, nach Namen sortiert, mit „–“.
- **Einstellungen:** Score-Gewichte und Klassengrenzen überlappen am Desktop
  nicht mehr; jedes Feld steht unter seiner Beschriftung in seiner Zelle.
- **Client-Liste:** Kopfzeile am Desktop (Name, Access Point, Zustand,
  Score, Verfügbarkeit 24 h / 7 Tage, Reconnects 24 h, letztes Problem,
  Datenabdeckung, Trend) und eine eigene Trend-Spalte aus denselben Werten
  wie die Trend-Sortierung, mit Text für Screenreader; „–“ heißt zu wenig
  Daten. Das letzte Problem wird bei Platzmangel mit „…“ gekürzt (voller
  Text im Tooltip) und überlappt die Nachbarspalte nicht mehr.
- **Schmale Liste:** die Client-Liste wechselt nach ihrer eigenen Breite
  (unter 820 px) zu Karten, auch bei offener HA-Seitenleiste oder halbem
  Browserfenster.
- **Reconnects ohne Abbrüche** sind kein Widerspruch: das Detail sagt jetzt
  neben der Zahl, dass Reconnects aus dem Router-Log stammen und kurze
  Neuanmeldungen keine Sitzung beenden.
- **Handy:** unter 760 px liegen die sechs Filter hinter einem
  „Filter“-Knopf (zeigt, wie viele gesetzt sind); unter 420 px wird die
  Seitennavigation zur Leiste unten, damit *Diagnose* erreichbar bleibt.

## [1.43.0] - 2026-11-17

### Added

- **Alle Kennzahlen im Client-Detail.** Je Zeitraum jetzt auch beobachtete
  Zeit und Messlücken, Abbrüche je Klasse, Signal Ø / Min / Max, mittlere
  TX-/RX-Rate, fehlgeschlagene Anmeldung, Assoziierung und DHCP getrennt,
  Grund des letzten Abbruchs, Roaming rein und raus, **mittlere
  Sitzungsdauer** und der *Anteil der Messpunkte mit bekannter IP*. Ein Satz
  unter den Zahlen sagt, dass Verfügbarkeit die beobachtete WLAN-Anmeldung
  ist, keine Ende-zu-Ende-Erreichbarkeit.
- **Auffällige Ereignisse:** eine Zahl je Zeitraum aus Abbrüchen mit Fehler
  oder ohne Grund, Flattern und fehlgeschlagener Anmeldung, Assoziierung und
  DHCP (Definition in `docs/client-stability.md`).
- **Echte letzte 60 Minuten.** Das 1-h-Fenster ist jetzt die tatsächliche
  letzte Stunde statt der angebrochenen Uhrstunde. Nach einem Neustart sagt
  das Panel *keine Daten seit Neustart* oder *Signal- und Log-Werte erst seit …*.
- **Grober Verlauf für 7 und 30 Tage:** je Stunde bzw. Tag die Anteile
  online, offline, Messlücke (schraffiert) und unbekannt, nie als offline
  dargestellt, mit Abbruch-Markern je Abschnitt; Hinweis *genaue Zeitpunkte
  nur für 24 h*.
- **Diagramm Abbrüche und Reconnects** als echte Balken (1 h je 5 min,
  sonst je Stunde bzw. Tag).
- **Diagramm „AP-Wechsel/Roaming“:** farbiger Streifen je Access Point und
  Band, Marker für Wechsel und Flattern, Legende mit AP-Namen.
- **Tabelle:** Sortierung nach Access Point, Verfügbarkeit 7 Tage, Trend und
  Verfügbarkeit absteigend; die Spalte *letztes Problem* zeigt auch
  fehlgeschlagene Anmeldung, Assoziierung und DHCP.
- **AP-Vergleich** zeigt zusätzlich Anmeldefehler und Roaming rein/raus je
  100 Client-Stunden, den Anteil schwachen Signals und die Clients mit
  Infrastruktur-Abbrüchen.
- **Score-Gewichte und Klassengrenzen im Panel** (*Einstellungen*, nur
  Admins): Gewichte 0–100, mindestens eines über 0, Grenzen streng
  absteigend, Knopf für die Standardwerte.
- Die letzte SSID je Client wird gespeichert (höchstens 32 Zeichen); der
  SSID-Filter funktioniert damit auch nach einem Neustart.

### Changed

- Die Empfehlung *WLAN-Abdeckung prüfen* kommt jetzt ab **4** statt 10
  Problem-Abbrüchen je 24 h (bei mindestens 30 % schwachem Signal).
- Das 24-h-Fenster bleibt an Stunden ausgerichtet (23 volle Stunden plus die
  laufende); die Antwort nennt den wirklichen Beginn (`stats.start`).
- In der 24-h-Zeitleiste wird die Zeit vor dem ersten gespeicherten
  Verbindungswechsel jetzt aus diesem Wechsel oder dem aktuellen Zustand
  abgeleitet, statt als unbekannt zu erscheinen. Eine Messlücke bleibt
  Messlücke, auch wenn ein Abbruch auf ihren Beginn zurückdatiert wird.
- Direkt nach einem Neustart zählen Reconnects, Anmeldung und Roaming im
  1-h-Score nur anteilig (das Ereignis-Gedächtnis beginnt beim Laden); in
  den ersten 18 Minuten fallen sie ganz heraus.
- Ein Client mit wechselnder privater MAC bleibt je MAC ein eigener Client;
  das ist jetzt getestet und dokumentiert.
- **Last** (Entwickler-PC): je Poll unverändert (1000 Clients, bester Lauf
  etwa 9 ms, wie 1.42.0). Die Speicherdatei wächst um etwa 30–35 Byte je
  Client für die SSID (1000 Clients: 735 kB → 770 kB). Sortieren nach
  7-Tage-Verfügbarkeit oder Trend kostet bei 150 Clients × 30 Tage
  0,33–0,37 s beim ersten Abruf je Stunde, danach etwa 0,05 s. Das
  Panel-Bundle wächst um 12,2 kB.
- Gespeicherte Daten von 1.42.0 werden ohne Verlust gelesen; 1.42.0 liest
  auch Dateien von 1.43.0 (Rückweg möglich). Entity-IDs bleiben gleich.

## [1.42.0] - 2026-11-17

### Added

- **Client-Stabilität (Beta).** Eine Langzeit-Historie je WLAN-Client: wie
  stabil ist das Gerät, seit wann, an welchem AP, und liegt es am Gerät oder
  am Netz? **Keine zusätzlichen Router-Aufrufe:** keine neue ubus-Abfrage,
  kein SSH, kein Datei-Lesen oder -Ausführen, **keine ACL-Änderung**. Die
  Daten kommen aus den Client-Listen und Logzeilen, die die Network
  Intelligence nach jedem Poll ohnehin auswertet. Ausführlich in
  `docs/client-stability.md`.
- **Zustand mit Toleranz.** Je MAC `online`, `grace`, `offline` oder
  `unknown`. Normales Roaming ist kein Abbruch, ein kurzes Fehlen auch nicht
  (offline erst nach 2 Polls und mindestens 150 s in keiner Liste). Ein
  AP-Ausfall oder eine Poll-Lücke ist Messlücke, nie offline. Jeder Abbruch
  bekommt eine Klasse aus dem Log-Grund (`error`, `inactivity`, `leave`,
  `unknown`, `infra`); Abbrüche während einer Network-Intelligence-Wurzel
  am Router des Clients zählen als `infra` und lösen **keinen eigenen
  Alarm** aus. Bei Port-Wurzeln (Uplink aus, Port-Flap) gilt das nur für die
  Router, deren Abbrüche die Network Intelligence damit verknüpft hat (hinter
  dem Port, oder der Besitzer bei Flap seines eigenen Uplink-Ports), nie für
  das Gateway bei einem flatternden WAN-Port. Ein Kanalwechsel markiert
  300 s lang den ganzen Router, nicht nur das betroffene Radio.
- **Stabilitäts-Score** 0–100 aus sieben Teilen (Abbrüche 30, Reconnects 15,
  Sitzungsdauer 15, Signal 20, Anmeldung 10, Roaming 5, wiederkehrende
  Muster 5) mit Klassen *sehr stabil* bis *kritisch*. Bei zu wenig Daten
  ist der Score unbekannt, nie 100. Clients können als *schlafend*
  markiert werden (Inaktivität kostet dann nichts).
- **Muster und Empfehlungen:** Abbrüche zur selben Tageszeit, schlechter
  werdendes Signal, Probleme nur an einem AP; Empfehlungen als
  Beobachtung, Hypothese oder bestätigt, immer mit den Messwerten. Nur Text,
  keine Aktion am Router.
- **AP-Vergleich** je Router und Band über 24 h / 7 d / 30 d, alle Werte je
  100 Client-Stunden.
- **Tab „Stabilität“** unter *Diagnose* im Topologie-Panel: Client-Tabelle mit
  Filtern, Detail mit Zeitleiste, Signal- und Verfügbarkeitsverlauf
  (1 h bis 30 d), AP-Vergleich und Einstellungen. Lädt nur bei offenem Tab,
  höchstens alle 60 s.
- **Sensoren nur für ausgewählte Clients** (höchstens 25, im Detail wählbar):
  Stabilitäts-Score und Verbindungsqualität (an), Reconnects 24 h,
  Verbindungsdauer und letzter Abbruch (aus). Ohne Auswahl entstehen keine
  Entities.
- API-Routen `/api/openwrt_topology/intelligence/clients`, `clients/{mac}`,
  `clients/aps` und `clients/settings` (gleiche Zugriffsregeln wie die
  Network-Intelligence-Routen, Ändern nur für Admins).
- Diagnose-Download: Abschnitt `client_stability` nur mit Zahlen (Clients je
  Zustand, Speichergröße, gekürzte Einträge), ohne MAC, IP oder Hostname.

### Changed

- **Zusätzliche Last in Home Assistant** (gemessen auf einem Entwickler-PC):
  je Poll und Router ein Durchlauf über Client-Liste und neue Logzeilen,
  bei 1000 Clients unter 20 ms (bester Lauf 9 ms). Eine neue Datei
  `.storage/openwrt_router.client_history`, Standardgrenze 3 MB (1–8 MB
  einstellbar), geschrieben höchstens alle 300 s; 150 Clients × 30 Tage, alle
  immer online, ergeben 2,5 MB, das Schreiben dauert dann etwa 22 ms. Das
  Panel kostet nur bei offenem Tab: bei 150 Clients die Tabelle 0,26 s beim
  ersten Abruf je Stunde, danach 0,11 s. An der Grenze von 1000 Clients
  blockiert der erste Tabellenabruf je Stunde den Event-Loop etwa 1,4 s,
  der AP-Vergleich 0,65–0,85 s, das erste Speichern mit Kürzen etwa 0,5 s.
  Das Panel-Bundle wächst um 28,9 kB.
- Die Reconnect-Zählung des v1.36-Sensors `unstable_clients` (Verbinden
  innerhalb von 300 s nach einer Trennung am selben Router) bleibt unverändert; die Stabilitätsansicht zählt nur
  Reconnect-Ereignisse aus dem Router-Log. Beide Zahlen können sich
  unterscheiden.

## [1.41.0] - 2026-11-17

### Added

- **WLAN-Ereignisse fast in Echtzeit (Weg D).** Das Router-Log wird jetzt bei
  jedem Poll gelesen statt bei jedem zweiten; WLAN-Ereignisse erreichen die
  Network Intelligence höchstens einen Poll später (Standard 60 s). Kein
  Push-Stream, keine neue Art von Router-Aufrufen, **keine ACL-Änderung**
  (`log read` aus ACL v6 genügt). Weil `log read` jetzt jeden Poll läuft statt
  jeden zweiten, kommt je Router etwa ein ubus-Aufruf alle zwei Polls dazu;
  auf ruhigen Routern verdoppelt sich die gelesene Log-Menge ungefähr.
  Ausführlich in `docs/realtime-rca.md`.
- **Trennungsgründe.** Jede WLAN-Logzeile trägt die Kategorie ihres
  802.11-Reason-Codes (`radio`, `security`, `ap`, `inactivity`, `client`,
  `unknown`) und den Code. Trennungen der Kategorien `radio` (zum Beispiel
  „missing ACKs“) und `security` werden mit möglichen Ursachen als Ereignis
  gespeichert; Reconnect-Stürme nennen die gesehenen Kategorien.
- **Ursachenstufe `cause_level`:** `confirmed`, `likely`, `possible` oder
  `unknown`. *Wahrscheinlich* nur mit Konfidenz ≥ 0,7 **und** mindestens zwei
  unabhängigen Quellen (Log, Poll, usteer, Topologie, Flotte, Nachbar-Clients,
  Wurzel-Verknüpfung); eine Quelle allein ist höchstens *möglich*. Die Stufe
  wird abgeleitet, nicht gespeichert. Neu im HA-Event
  `openwrt_router_incident_event` (Feld `cause_level`), in der Incident-API
  und im Diagnose-Download (`active_by_cause_level`).
- **Port-Flap als Wurzel.** Ein flatternder Uplink-Port (`lan_port_flap`)
  erklärt die Abbrüche der APs dahinter: Massen-Trennungen,
  Reconnect-Stürme, Clients ohne IP und DHCP-Fehler nach dem Verbinden.
  Anmeldefehler, Band- und Roaming-Flattern erklärt er nicht; sie bleiben
  eigene Incidents und melden sich weiter. Flattert der Port eines
  Nachbar-Routers, ist die Ursache nur über einen per LLDP gesehenen Pfad
  bestätigt, sonst Hypothese. Flattert der eigene Uplink-Port eines APs,
  gelten die Abbrüche an diesem AP immer als bestätigt, auch wenn sein Uplink
  nur abgeleitet ist (die Messung liegt am selben Router); für Router hinter
  ihm gilt wieder die LLDP-Regel. Ein Port, der lange flattert, erklärt nur
  Abbrüche nahe an einem seiner Flaps (je ±60 s). Ein Uplink-Ausfall darüber
  bleibt die Wurzel.
- **Vergleich mit den Nachbar-Clients.** Ein Client mit Reconnects wird mit
  den anderen Clients am selben Radio verglichen. Bleiben mindestens drei
  davon ruhig, steht `client_side` (das Gerät selbst) vorne und die
  Stromversorgung des APs fällt aus der Liste.
- **Empfehlung je Ursache.** Die Incident-API liefert `recommendation_key`
  (`rec_<ursache>`); das Panel zeigt den deutschen Text, die englischen Texte
  stehen in `docs/realtime-rca.md`. Nur Text, keine Aktion am Router.
- **Log-Alter im Diagnose-Tab.** Je Router „Log vor 40 s“, „Log: kein
  Leserecht“ oder der Fehler mit dem Zeitpunkt des letzten guten Lesens
  (`summary` liefert dafür `log` je Router).
- **Log-Lücke nach Lesefehlern.** Kann das Log nach Fehlern wieder gelesen
  werden und meldet der Router verlorene Zeilen, entsteht genau ein
  `system.log_gap`-Ereignis mit `gap_s` und `missed`.
- Szenario-Suite `tests/test_net_rt_scenarios.py` und
  `tests/test_net_rt_log.py`: alle zwölf Szenarien des Plans mit Testnamen
  belegt.

### Changed

- usteer wird in eigenem Rhythmus jeden zweiten Poll ab Poll 3 gelesen
  (`USTEER_READ_INTERVAL_CYCLES = 2`); vorher lief es nur in Polls ohne
  Log-Lesen und wäre mit dem Log bei jedem Poll still ausgefallen.
- „Wahrscheinlich“ verlangt jetzt zwei unabhängige Quellen; ein Incident, der
  bisher als *wahrscheinlich* galt, kann als *möglich* erscheinen.

## [1.40.0] - 2026-11-16

### Added

- **Network Intelligence (Beta).** Aus den Daten, die die Integration ohnehin
  abfragt, entstehen Ereignisse, Incidents mit Ursache und ein Health-Score je
  Router und für die ganze Flotte. **Keine zusätzlichen Router-Aufrufe:** keine
  neuen ubus-Abfragen, keine SSH-Kommandos, keine ACL-Änderung (ACL bleibt v8).
  Ausführlich in `docs/network-intelligence.md`, Überblick im README.
- **Ereignisse.** Neue Logzeilen (WLAN, DHCP, DFS, System) und Änderungen
  zwischen zwei Polls (Port-Link, WAN, Neustart, CPU …) werden zu Ereignissen
  mit Kategorie, Schweregrad und Herkunft (`observed` gemessen, `inferred`
  abgeleitet). Je Router merkt sich die Engine die Log-Position: Zeilen aus der
  Lücke nach einem Neustart werden nachgeholt, mögliche Verluste meldet ein
  `system.log_gap`-Ereignis.
- **Infrastruktur-Incidents:** `router_unreachable`, `lan_unreachable` (alle
  Router zugleich weg), `system_reboot`, `system_cpu_high`, `system_ram_high`,
  `system_service_restart` (dnsmasq, odhcpd, wpad, hostapd, network),
  `system_clock_skew`, `system_conntrack_jump`, `lan_port_flap`,
  `lan_port_speed_drop`, `lan_port_errors`, `lan_port_load`, `lan_uplink_down`,
  `lan_lldp_change`, `wan_down`, `wan_unstable`, `wan_ip_changed` (WAN nur am
  WAN-Gateway), `dhcp_pool_full`, `dhcp_conflict`.
- **WLAN-Incidents:** `wifi_reconnect_storm`, `wifi_auth_failures`,
  `wifi_auth_wave` (flottenweit, verschiedene Clients), `wifi_mass_disconnect`,
  `wifi_no_ip`, `wifi_dhcp_after_connect`, `wifi_band_flapping`,
  `wifi_roam_flapping`, `wifi_weak_clients`, `wifi_radio_change` (DFS, neuer
  Kanal, CAC-Fehler).
- **Alarmlogik je Incident-Typ:** Debounce, Hysterese, Cooldown mit
  Wiederöffnen (`reopen_count`), Auto-Resolve nach 1800 s ohne neue Belege,
  Status `active`, `resolved`, `acknowledged`, `ignored` (Standard 7 Tage).
- **Root-Cause und Korrelation.** Aus LLDP und der Trunk-Port-Zuordnung
  entsteht ein Router-Baum; Folgeprobleme werden ihrer Wurzel
  (`lan_unreachable`, `router_unreachable`, `system_reboot`, `wan_down`,
  `wifi_radio_change`, `lan_uplink_down`, `wifi_mass_disconnect`) als Kinder
  zugeordnet. Jede Ursache trägt `cause_status`: `confirmed` nur bei
  Messdaten, sonst `hypothesis`; eine Verknüpfung über eine abgeleitete
  Topologie-Kante hat höchstens Konfidenz 0,6.
- **Health-Score** 0–100 je Router über fünf Bereiche (WLAN 30, System 25,
  LAN 15, WAN 20, DHCP/DNS 10) mit Abdeckung; unter 50 % Abdeckung
  `unknown`, nie 100 bei fehlenden Daten. Flotten-Score nach Abdeckung
  gewichtet.
- **Neue Entities je Router:** *Network health* (`{entry_id}_net_health`),
  *Active incidents* (`_incidents_active`), *Wi-Fi reconnects (1 h)*
  (`_wifi_reconnects_1h`) und *Wi-Fi authentication errors (1 h)*
  (`_wifi_auth_errors_1h`, beide nur mit AP-Interfaces), *WAN reconnects
  (24 h)* (`_wan_stability`, ohne WAN standardmäßig aus), Binärsensor
  *Critical incident* (`_incident_critical`), Schalter *Maintenance mode*
  (`_maintenance_mode`). **Flotte** (ohne Gerät, einmal je HA-Instanz):
  `openwrt_router_fleet_net_health`, `openwrt_router_fleet_incidents_active`,
  `openwrt_router_fleet_incident_critical`.
- **HA-Event `openwrt_router_incident_event`** genau einmal je Wurzel-Incident
  und Zustand (`opened` nach 90 s Settle-Zeit, `reopened`, `resolved`), ab
  `warning` (einstellbar), nie für Kinder. Felder `state`, `incident_id`,
  `type`, `severity`, `confidence`, `cause`, `cause_status`, `scope`,
  `routers`, `entry_ids`, `device_id`, bei Client-Incidents `mac`. Logbook-Text
  für das Event.
- **Wartungsmodus** je Router (Schalter) und für die Flotte (1/4/24 h im
  Panel): Ereignisse werden markiert gespeichert, keine Incidents, keine
  HA-Events, kein Score-Abzug, keine Nachzügler-Alarme.
- **Tab „Diagnose“ im Topologie-Panel:** Übersicht, Incidents (mit
  Folgeproblemen, Belegen, Ursachenstufe und Empfehlung), Timeline mit Filtern
  (Router, Kategorie, Schweregrad, Zeitraum), WLAN, Infrastruktur,
  Einstellungen. Warnsymbole an den Router-Knoten der Topologie öffnen die
  Diagnose des Routers, auch am Handy. Bestätigen, Ignorieren und Reaktivieren
  nur als Admin.
- **API-Routen** unter `/api/openwrt_topology/intelligence/`: `summary`,
  `events`, `incidents`, `incidents/{incident_id}` (GET, POST Status) und
  `settings` (GET, POST). Lesen wie der Topologie-Snapshot, Schreiben nur
  Admin.
- **Einstellungen** (Schwellen, Gewichte, Strafpunkte, Ausnahmen für MACs,
  SSIDs, Router und Incident-Typen, Aufbewahrung, Ereignis-Limit,
  `notify_min_severity`): im Panel lesbar, ändern nur Admins; streng geprüft
  (Listen höchstens 200 Einträge zu 64 Zeichen).
- **Persistenz über HA-Neustarts:** eine Store-Datei für alle Router
  (`.storage/openwrt_router.intelligence`), Schreiben höchstens alle 300 s,
  Obergrenze 1,5 MB (älteste Ereignisse zuerst gekappt), Standard 30 Tage und
  3000 Ereignisse. Eine unlesbare Datei wird vorher nach
  `openwrt_router.intelligence.bak` kopiert. Beim Entfernen eines Routers
  werden seine Daten gelöscht.
- **Diagnose-Download** um einen Abschnitt `intelligence` ergänzt: nur
  Zähler, Typen, Zeiten, Score, Abdeckung und Wartungsmodus, keine MAC, IP,
  Hostnamen, SSIDs oder Routernamen.

### Changed

- **Topologie-Panel zeigt veraltete Daten an.** Clients und Verbindungen eines
  Routers, der beim letzten Abruf nicht erreichbar war, erscheinen ausgegraut
  mit dem Hinweis „Daten veraltet – Router nicht erreichbar“.
- **Parallele LLDP-Verbindungen sichtbar.** Sieht LLDP zwischen zwei Routern
  mehrere Links, zeigt die AP-Karte ein „N×“-Abzeichen; Detailansicht und
  Tooltip nennen die weiteren Ports.
- **Gateway-Wahl bei mehreren oder keinem Gateway.** Das Panel nimmt nicht mehr
  den ersten Router der Liste, sondern bevorzugt erreichbare Gateways mit
  verbundenem WAN, dann die kleinste Router-ID. Alle anderen Router bleiben als
  AP sichtbar.
- **Topologie-Snapshot:** Router-Knoten tragen `entry_id` und `incidents`
  (gezählte Wurzel-Incidents nach Schweregrad), `meta.intelligence` den
  Flotten-Score und die Abdeckung. Ohne laufende Engine bleibt der Snapshot
  wie bisher.
- **Entladen eines Router-Eintrags:** Die Flotten-Entities ziehen zu Beginn
  des Entladens zum nächsten Router-Eintrag um und behalten ihre Entity-IDs.
- Der Tab „Alarme“ bleibt vorerst neben „Diagnose“ bestehen.

### Fixed

Vor dem ersten Release in den Reviews der Network Intelligence gefunden und
behoben:

- Ein Router hinter einem ausgefallenen Router wird nur dann als dessen
  Folgeproblem geführt, wenn er zur selben Zeit selbst ausfällt; ein
  erreichbarer Router widerlegt die Verknüpfung.
- Ein Folgeproblem, das nach dem Ende seiner Wurzel offen bleibt, zählt nach
  deren Nachfenster wieder selbst (Score, Zähler, HA-Event) statt bis zu einer
  Stunde unsichtbar zu bleiben, aber nur mit eigenen neuen Belegen nach dem
  Nachfenster. Ohne neue Belege bleibt es still, bis es sich selbst auflöst;
  es meldet sich also nicht mehr als „neu“ mit der Ursache einer längst
  behobenen Wurzel. Nach einer weiteren Stunde wird es von der Wurzel gelöst.
- Wird ein ausgefallener Router neu geladen, bleiben die Router hinter ihm
  still, bis sie nach einer Stunde von ihm gelöst werden, statt wenige Minuten
  später als neue Probleme gemeldet zu werden.
- MAC-Ausnahmen mit Bindestrichen (`02-00-5e-10-00-01`) wirken jetzt; MACs
  werden einheitlich als `02:00:5E:10:00:01` gespeichert, auch bereits
  gespeicherte Einstellungen.
- Flotten-Incidents (`wifi_auth_wave`, `lan_unreachable`) senken jetzt den
  Flotten-Score; die Router-Scores bleiben unberührt.
- Ignorieren eines gemeldeten Incidents sendet `resolved` mit
  `reason: ignored`, damit Automationen, die auf das Ende warten, nicht hängen
  bleiben. Das Event hat dafür das neue Feld `reason`.
- Die Dauer eines ignorierten Incidents endet, sobald sein Zustand vorbei ist,
  statt weiterzuwachsen.
- Die Fehlermeldung der Ereignis-Abfrage bei einer unbekannten Kategorie nennt
  die erlaubten Werte wieder.
- Diagnose-Panel: Ein Folgeproblem, das wieder selbst zählt, steht nicht mehr
  eingerückt unter seiner früheren Wurzel.
- Entladen oder Neuladen eines Routers löst seinen offenen Ausfall still auf
  (kein `resolved`-Event, kein Logbook-Eintrag).
- Flotten-Incidents (`lan_unreachable`, `wifi_auth_wave`) zählen nur in den
  Flotten-Entities, nicht zusätzlich je Router.
- Kein Health-Score 100 mehr bei unlesbarem Router-Log: der WLAN-Bereich
  zählt nur mit lesbarem Log, eine leere Client-Liste oder leere
  Speicherwerte gelten nicht als Messung.
- Ein Router mit Anmeldefehler oder einem längst gemeldeten Ausfall hält
  HA-Events nicht mehr bis zu 900 s zurück.
- Der Wartungsschalter übernimmt nach einem Neustart nur `on`/`off`;
  `unavailable` schaltet den Wartungsmodus nicht mehr aus.
- `reopened` kommt nur nach einem vorherigen `opened`; sonst wird `opened`
  gemeldet.
- Eine eigene, gleichnamige Ursache eines Kindes geht beim Lösen von der
  Wurzel nicht mehr verloren (geerbte Ursache ist jetzt ausdrücklich
  markiert).
- WLAN-Erkennung: Reconnect nur bei Down → Up innerhalb 30 s, ein DHCPNAK mit
  folgendem ACK binnen 30 s ist kein Fehler, Massen-Disconnects nur aus einem
  engen Zeitfenster, Auth-Welle zählt verschiedene Clients, MAC-Ausnahmen
  gelten in allen WLAN-Detektoren.
- Korrelation: Ein Funkwechsel erklärt einen Massen-Disconnect nur auf
  demselben Radio als bestätigt (sonst Hypothese); vor einem Ausfall gelten nur
  Client- und WLAN-Probleme des Routers als Folge; gemerkte Topologie-Kanten
  verfallen nach 24 h; schnellere Berechnung bei vielen Incidents.

### Removed

- Dev-Skript `scripts/_add_topology_card.py` (las das in 1.39.0 entfernte
  Attribut `topology_snapshot`).

## [1.39.0] - 2026-10-28

### Security

- **Diagnostics redigieren persönliche und Netzwerkdaten nach HA-Konvention.**
  Bisher entfernte der Diagnose-Download nur Schlüssel, die nach Geheimnis
  klangen (`password`, `token`, `key` …). Host und Benutzername des Routers,
  sein Hostname und seine MAC, die WAN-IP, alle SSIDs und BSSIDs, die
  Interface-IPs, DDNS-Domains und -IPs sowie die komplette Client-Liste mit
  MAC, IP, Hostname und Web-URL jedes Geräts landeten im Klartext in einer
  Datei, die für Bug-Reports gedacht ist. Jetzt läuft zuerst
  `async_redact_data` über eine feste Liste exakter Schlüssel (`host`,
  `username`, `hostname`, `mac`, `bssid`, `ssid`, `ssids`, `ip`, `ipv4`,
  `ipv4_addr`, `ipv4_address`, `address`, `domain`, `web_url`, `chassis_id`,
  `management_ip`, `router`), danach wie bisher der Teilstring-Filter für
  Geheimnisse. Der Titel des Eintrags, standardmäßig der Router-Hostname
  oder der Host, wird ebenfalls redigiert, auch im letzten DFS-Ereignis.
  Bei LLDP-Nachbarn werden der Name und eine Port-ID, die eine MAC ist,
  redigiert. Die Client-Liste wird zu Anzahl, Anzahl je Verbindungsart und
  Minimum/Maximum/Mittel des Signals; die Listen `sticky`, `weak` und
  `unstable` der Client-Stabilität werden zu Zählern. Werte, die zur
  Fehlersuche gebraucht werden (Interface-Namen, Protokoll, Verbindungsstatus,
  Modell, Feature-Flags, Ports), bleiben lesbar.
- **Topologie-Panel und Snapshot-API standardmäßig nur für Administratoren.**
  Bisher sah jeder HA-Benutzer das Panel „Network Topology“, und die API
  `/api/openwrt_topology/snapshot` lieferte jedem angemeldeten Benutzer
  DHCP-Leases, ARP- und FDB-Tabellen pro Port, WAN-IP, DDNS-Angaben und
  Web-URLs der Geräte. Jetzt ist das Panel nur für Administratoren
  registriert, und die API antwortet Nicht-Administratoren mit HTTP 403. Die
  neue Option **„Topologie-Panel allen Benutzern anzeigen“** (Integration →
  Konfigurieren, Standard aus) gibt beides wieder für alle frei. Es gibt nur
  ein Panel für alle Router: Es ist für alle offen, sobald ein geladener
  Router-Eintrag die Option aktiviert hat. Die Freigabe wird beim Laden und
  Entladen eines Eintrags und bei jeder Options-Änderung neu bewertet, ohne
  Neustart; das Panel wird nur neu registriert, wenn sich der Kreis
  tatsächlich ändert. Die Einschränkung gilt nur für das Topologie-Panel und
  die Snapshot-API: Entitätszustände (z. B. Device Tracker mit IP und
  Hostname, Sensoren) bleiben wie in HA üblich für alle Benutzer sichtbar.

### Fixed

- **Fehler beim Aufbau des Topologie-Snapshots werden nicht mehr als leere
  Topologie getarnt.** Die API lieferte bei einem Fehler HTTP 200 mit einer
  leeren Topologie, die wie „alle Router weg“ aussah. Jetzt kommt HTTP 500
  mit einer kurzen Meldung in `meta.error` (nur der Fehlertyp, kein
  Stacktrace, keine Router-Daten). Das Panel meldet bei 0 Routern oder einem
  Fehler keinen kritischen Alarm „WAN offline“ mehr und zeigt statt „No
  routers online“ den Fehler an.
- **Panel lädt nach abgelaufener Sitzung nicht mehr in einer Schleife neu.**
  Nach einem 401 setzte jeder `hass`-Update die Sperre zurück und löste sofort
  die nächste Anfrage aus. Jetzt erneuert das Panel ein abgelaufenes Token
  vor der Anfrage und versucht es nach einem 401 genau einmal erneut (neues
  Token bzw. über `callApi`); erst danach ruht es, bis HA ein neues Token
  liefert oder der Tab wieder sichtbar wird. 401 und 403 werden auch im `callApi`-Fallback erkannt; bei 403
  erklärt das Panel, dass die Topologie Administratoren vorbehalten ist. Ein
  vorübergehender Fehler ersetzt nicht mehr die zuletzt geladene Ansicht —
  sie bleibt stehen, ein kleiner Hinweis oben rechts zeigt den Fehler.
- **Ein Fehler bei der Panel-Registrierung lässt den Eintrag nicht mehr im
  Zustand „Setup-Fehler“ mit geladenen Plattformen zurück.** Panel und
  Lovelace-Karten-Ressource werden nach den Plattformen eingerichtet; ein
  Fehler dort wird jetzt als Warnung geloggt, der Router-Eintrag lädt
  trotzdem. Entlädt sich ein solcher Eintrag, zählt er den Panel-Referenzzähler
  nicht mehr herunter (vorher konnte das das Panel der anderen Router
  entfernen).
- **Geräte-Tracker bleiben bei Ausfall eines einzelnen Routers und nach einem
  Neustart verlässlich.** Bisher wurden WLAN-Clients „nicht verfügbar“, sobald
  der Router, dem ihr Tracker gehört (etwa ein neu startender AP), nicht
  antwortete, auch wenn sie an einem anderen AP hingen; Personen standen dann
  auf „unbekannt“. Nach einem HA-Neustart blieben abwesende Clients „nicht
  verfügbar“ statt „abwesend“, und der Name sprang auf die MAC-Adresse. Jetzt
  bleibt ein Tracker verfügbar, solange irgendein Router antwortet. Ein
  einzelner Poll-Fehler ändert nichts; fällt ein Router länger aus (3 Polls
  oder 5 Minuten), zählen seine alten Client-Daten nicht mehr. Bekannte
  Clients werden beim Start aus der Entitäten-Registry angelegt und melden
  „abwesend“, deaktivierte Tracker ausgenommen; der letzte bekannte Hostname
  bleibt als Name erhalten. Einen veralteten Tracker entfernt man, indem man
  ihn erst deaktiviert und dann löscht.
- **Topologie bei WAN-Ausfall, Offline-Routern und gleichnamigen Routern
  richtig.** Bisher wurde das Gateway bei einem WAN-Ausfall zum AP: Das Panel
  zeigte keine Verbindungen und keine WAN-, Ping- oder DDNS-Daten, genau
  während der Störung. Jetzt behält das zuletzt verbundene Gateway seine Rolle
  während des Ausfalls; startet HA mitten im Ausfall, gewinnt genau ein Router
  mit eingerichtetem Uplink (ein von Hand gesetztes Protokoll wie PPPoE,
  statisch oder Mobilfunk vor dem OpenWrt-Standard `dhcp`). Ein Dumb-AP mit
  übrig gebliebenem WAN-Eintrag wird nicht zum Gateway, und ein Router im
  SSH-Fallback zählt nur, wenn kein anderer Router ein verbundenes WAN meldet.
  Clients und Kanten eines nicht erreichbaren Routers sind als veraltet
  (`stale`) markiert und landen nicht mehr wegen eines alten, besseren Signals
  bei ihm. Router mit gleichem Hostnamen (etwa dreimal „OpenWrt“) erkennt LLDP
  jetzt über die MAC; doppelte LLDP-Beobachtungen desselben Paars bleiben
  stabil und stehen in `lldp_duplicates`. Bei mehreren Gateways bekommt jedes
  seine WAN-Daten, und ein AP hängt nur noch an einem davon.
- **„Nach Updates suchen“ funktioniert jetzt, mit apk und opkg.** Bisher
  meldete der Button nur scheinbar Erfolg, und der Sensor „Update-Status“
  stand immer auf „aktuell“, weil nie eine Paketliste geholt wurde. Jetzt
  fragt der Button per SSH den Paketmanager des Routers ab (apk ab OpenWrt 25,
  sonst opkg), und zwar nur beim Drücken, nie im Poll. Der Sensor zeigt danach
  Anzahl, Paketliste mit installierter und verfügbarer Version und den
  Zeitpunkt der Prüfung; vor der ersten Prüfung steht er auf „unbekannt“.
  Zeitüberschreitung, verweigerter SSH-Login, fehlender Paketmanager oder eine
  noch laufende Prüfung erscheinen als Fehlermeldung in HA. Die rpcd-ACL
  bleibt unverändert.
- **Poll-Versatz und Intervall korrigiert.** Mehrere Router pollten trotz
  Versatz zur selben Zeit, weil jeder Eintrag denselben Versatz bekam; ein
  Schalter konnte kurz nach dem Start bis zu 45 s auf seine Aktualisierung
  warten; und nach einer ACL-Reparatur blieb das 5-Minuten-Intervall des
  SSH-Fallbacks bis zum Neuladen stehen. Jetzt hat jeder Router einen eigenen
  Zeitpunkt, angeforderte Aktualisierungen laufen sofort, und das Intervall
  (60 s, 120 s bei hoher CPU-Last, 300 s im SSH-Fallback) wird bei jedem Poll
  neu bestimmt. Unerwartete Fehler zählen jetzt für die Ausfallmeldung.
- **Schnittstellen-Traffic zeigt echte Werte.** RX/TX-Bytes und -Raten der
  Schnittstellen standen immer auf 0, weil die Abfrage keine Zähler liefert.
  Sie kommen jetzt aus `network.device status`, demselben Aufruf, den die
  Port-Sensoren schon nutzen, also ohne zusätzliche Router-Abfrage. Raten ohne
  gültigen Vorwert (erster Poll, Zähler-Reset, veraltete Daten) zeigen
  „unbekannt“ statt 0. Dazu: Statistik-Klasse für freien und temporären
  Speicher, Signal- und Rauschsensoren als Signalstärke, der CPU-Verlauf deckt
  unabhängig vom Intervall eine Stunde ab, und das Ereignis „WAN verbunden“
  zeigt wieder die IP-Adresse.
- **Keine Login-Versuche mehr während der Sperrzeit; vollständige
  ARP-Tabelle.** Bei falschem Passwort versuchte die Integration trotz Sperre
  in jedem Poll einen Login. Jetzt ruht sie bis zum Ablauf der Sperre, und
  gesperrte Polls zählen nicht als Anmeldefehler, öffnen also nicht vorschnell
  den Dialog zur erneuten Anmeldung. Auf Routern mit vielen Geräten fehlten Einträge, weil rpcd
  `/proc/net/arp` bei 4 KiB abschneidet; sie werden jetzt über die
  Host-Hinweise von LuCI (`luci-rpc getHostHints`) ergänzt, ohne
  ACL-Änderung und ohne SSH.

### Changed

- **Topologie-Sensoren schreiben ihren Zustand nicht mehr bei jedem Poll neu.**
  Bisher baute die Integration den Topologie-Snapshot bei jedem Attributzugriff
  neu, etwa viermal je Poll und Router, und legte ihn samt Zeitstempel
  komplett in die Attribute. Jeder Poll löste damit einen State-Write und
  einen Websocket-Push von bis zu ~80 KB je Router aus. Jetzt entsteht der
  Snapshot einmal je Update, und `sensor.*_network_topology` trägt nur noch
  kleine Zähler (`node_count`, `edge_count`, `interface_count`,
  `client_count`, `inference_used`, `source`, `schema_version`). **Entfernte
  Attribute:** `topology_snapshot`, `interfaces`, `clients` und
  `topology_debug` (mit `generated_at`). Templates, die diese Attribute
  lesen, müssen angepasst werden; die vollständige Topologie liefert
  weiterhin das Topologie-Panel.
- **Flüchtige Attribute landen nicht mehr in der Recorder-Datenbank.**
  Client-Listen, Signalwerte, Uptime- und Restlaufzeiten, `last_seen`, Last-
  und Speicherwerte, Log-Zähler, Paketzähler der Ports und die Paketliste der
  Update-Prüfung erzeugten bei fast jedem Poll einen neuen Datenbankeintrag,
  und die Recorder-Datenbank wuchs entsprechend. Die Attribute sind live
  weiterhin sichtbar, erscheinen aber nicht mehr im Verlauf.
- Die Snapshot-API liest die HA-Instanz über `KEY_HASS` aus
  `homeassistant.helpers.http` statt über `request.app["hass"]`.
- Nicht verwendete Panel-Komponente `MobileView.tsx` und die nie gelesene
  Panel-Konfiguration `apiBase` entfernt.

### Removed

- **Button „Updates installieren“.** Er rief nur opkg auf und meldete immer
  Erfolg; OpenWrt rät von pauschalen Paket-Upgrades ab (Flash,
  Abhängigkeiten). Eine vorhandene Entität bleibt als „nicht verfügbar“
  stehen und kann gelöscht werden.

## [1.38.9] - 2026-10-28

### Fixed

- **WAN-Erkennung: LTE-/Modem-Gateways erkannt, Dumb-APs ohne Schein-WAN.** Die
  Integration nahm bisher das erste Interface aus `network.interface dump`,
  dessen Name mit `wan`, `wwan` oder `pppoe-wan` beginnt, und sonst das erste
  aktive Interface. Auf einem Dumb-AP war das `lan` oder `guest`: Der AP
  meldete ein verbundenes WAN, zeigte den Gast-Verkehr als WAN-Download und
  -Upload und fragte in jedem Poll den DDNS-Status ab. Ein Gateway mit einem
  Mobilfunk-Interface namens `lte`, `modem` oder `umts` galt dagegen als Router
  ohne WAN, und die Topologie stufte es wegen des Protokolls als AP ein. Jetzt
  gilt ein Interface als WAN, wenn sein Name mit `wan` oder `wwan` beginnt
  oder `pppoe-wan` lautet, wenn sein Protokoll nur auf einem Uplink vorkommt
  (`pppoe`, `pppoa`, `qmi`, `mbim`, `ncm`, `modemmanager`, `3g`, `wwan`) oder
  wenn es einen Mobilfunk-Namen trägt (`lte*`, `modem*`, `umts*`, `3g`, `4g`,
  `5g`); `proto none` zählt nie. Da netifd die Interfaces alphabetisch
  auflistet, entscheidet bei mehreren Treffern eine Rangfolge statt der
  Reihenfolge: Ein Mobilfunk-Name ohne Uplink-Protokoll (etwa das statische
  `modem`-Alias aus dem OpenWrt-Wiki) kommt nur zum Zug, wenn es sonst keinen
  Treffer gibt; ansonsten gewinnt ein aktives Interface vor einem inaktiven
  (Reiserouter mit gezogenem WAN-Kabel und WLAN-Uplink `wwan`, mwan3 mit
  ausgefallenem `wan` und LTE-Failover), dann der Name vor dem Protokoll,
  dann die Reihenfolge des Dumps. Den Rückfall auf das erste aktive Interface
  gibt es nicht mehr: Ohne Treffer meldet der Router „kein WAN“ (`wan_found`
  False), die WAN-Sensoren werden auf solchen Routern deaktiviert angelegt,
  `wan_connected` ist False und DDNS wird nicht abgefragt. Ein leerer Dump
  und der SSH-Fallback gelten weiter als „unbekannt“, damit ein Lesefehler die
  WAN-Sensoren eines Gateways nicht versteckt. In der Topologie zählt ein
  Router mit verbundenem Mobilfunk-, IPv6-only- oder Tunnel-Uplink (`dhcpv6`,
  `dslite`, `map`, `6in4`, `6rd`, `6to4`) jetzt als Gateway. Bereits angelegte
  WAN-Entitäten eines APs bleiben bestehen und zeigen „disconnected“ bzw.
  keinen Wert. Nicht erkannt werden weiterhin Uplinks mit anderen Namen ohne
  Uplink-Protokoll (`tethering`, `sta`, `repeater`); siehe README.

## [1.38.8] - 2026-10-28

### Fixed

- **Port-Zuordnung im Topologie-Panel war seit 1.38.3 leer.** Die Bridge-FDB
  wird seit 1.38.3 per ubus gelesen; die Zuordnung Portnummer → Schnittstelle
  dafür kam aus `file list /sys/class/net`, nahm dort aber nur die
  `directory`-Einträge. rpcd (bestätigt mit 2025.12.03 und 2026.10.04) meldet
  jede Schnittstelle zweimal: als `symlink` mit ihrem Namen und als
  `directory` mit dem Linkziel (`../../devices/…/net/lan1`). Damit trug die
  Zuordnung die Linkziele als Namen, jeder FDB-Eintrag fiel durch den Filter
  für physische Ports, und das Panel zeigte an keinem Router Geräte an den
  Ports (Diagnose: `device_count` 0, alle Geräte „nicht zugeordnet“). Vor
  1.38.3 fiel die FDB immer auf SSH zurück, das seine Zuordnung selbst baute,
  deshalb blieb der Fehler unsichtbar. Jetzt zählt nur ein einfacher Name als
  Schnittstelle, unabhängig vom gemeldeten Typ. Die Zuordnung wird außerdem
  nicht mehr bei jedem Poll neu gelesen (ein `file list` plus ein
  `port_no`-Lesen je Schnittstelle), sondern höchstens alle 10 Minuten –
  sofort neu, wenn die FDB eine unbekannte Portnummer enthält (ein Port kam
  zur Bridge dazu) oder nach einem ACL-Deploy. Portnummern, die auch danach
  kein Mitglied auflöst, erzwingen keinen weiteren Neuaufbau je Poll, und
  ein Neuaufbau, der kein Mitglied auflöst (etwa bei Zeitüberschreitungen),
  behält die letzte gute Zuordnung und wird beim nächsten Poll wiederholt.

## [1.38.7] - 2026-10-27

### Fixed

- **rpcd-ACL v8: aufgelöste Pfade für neueres rpcd.** Neueres rpcd (bestätigt
  mit rpcd 2026.10.04 auf OpenWrt 25.12.1 mit aktualisierten Paketen; ältere
  2026er Builds nicht geprüft, rpcd 2025.12.03 nicht betroffen) prüft
  Datei-ACLs zusätzlich gegen das Ziel der Symlinks: `/proc/net/arp` zeigt auf
  `/proc/<pid>/net/arp`, `/sys/class/net/<if>/…` auf `/sys/devices/…/net/<if>/…`,
  `/var/run` auf `/tmp/run`. Diese Ziele fehlten in ACL v7, deshalb lehnte rpcd
  dort das Lesen der Bridge-FDB und der ARP-Tabelle ab, und die Integration
  holte beide weiter per SSH (eine Anmeldung je Poll). Ebenfalls verweigert
  waren der `file read`-Fallback für die WAN-Zähler, die Bridge-Portnummern,
  die `nf_conntrack`-Tabelle und der DDNS-Laufzeitstatus. ACL v8 ergänzt nur Lesepfade (`/proc/*/net/arp`,
  `/proc/*/net/nf_conntrack`, `/sys/devices/*/net/*`, `/tmp/run/ddns`), keine
  neuen Rechte, kein `exec`. Beim nächsten Start der Integration wird die ACL
  neu geschrieben und rpcd einmal je Router neu gestartet; die Datei
  `scripts/ha-openwrt-router.json` für den manuellen Weg ist aktualisiert.

## [1.38.6] - 2026-10-27

### Fixed

- **Topologie: eine LLDP-Kette bleibt eine Kette.** Hängt ein AP hinter einem
  anderen AP (Gateway → AP A → AP B, per LLDP belegt), fügte die
  DHCP-/ARP-Heuristik trotzdem eine zweite Kante Gateway → AP B hinzu, weil
  das Gateway auch für AP B der DHCP-Server ist und ihn in der Bridge-FDB
  hinter demselben Port sieht wie AP A. Die Switch-Erkennung fasste beide
  dann zu einem erfundenen Switch zusammen, die LLDP-Kante Gateway → AP A
  verschwand und AP B hing im Panel am Switch statt an AP A. Jetzt bekommt
  ein Router, dessen Uplink LLDP schon kennt, keine zweite Uplink-Kante von
  einem anderen Router mehr, und die Switch-Erkennung lässt APs aus, die
  hinter einem anderen Router hängen. Zwei APs, die beide direkt am selben
  Gateway-Port hängen, ergeben weiterhin einen Switch. Einschränkungen: Das
  gilt nur für Router mit belegter Richtung der LLDP-Kante (Gateway-Rolle,
  LLDP-Abstand zum Gateway oder ein WAN-Port auf genau einer Seite, der neu
  als Richtungshinweis zählt); ein Paar ohne solchen Beleg behält wie bisher
  seine Gateway-Kanten. Ein Gateway-Port mit einem LLDP-belegten und einem
  nur per DHCP/ARP gefundenen AP (etwa ohne lldpd) ergibt keinen Switch mehr,
  beide Kanten bleiben direkt. Die zweite Strecke einer Kette trägt keinen
  `gateway_port` mehr; das Panel zeigte dafür LED und Geschwindigkeit des
  gleichnamigen Gateway-Ports.

## [1.38.5] - 2026-10-27

### Fixed

- **Später eingeschaltete WLANs tauchen jetzt auf.** Die Liste der
  hostapd-Interfaces wurde beim ersten Poll ermittelt und bis zum Neuladen des
  Eintrags festgehalten, auch wenn sie leer war. Ein danach eingeschaltetes
  WLAN (etwa das Gast-WLAN über den Schalter) lieferte keine Clients, keine
  AP-Sensoren und fehlte im Kanalplan. Die Liste wird jetzt neu ermittelt,
  wenn ein Radio ein unbekanntes Interface meldet, nach jedem WLAN-Schalter
  oder Reload über die Integration und sonst alle 10 Minuten. Der Auslöser
  versteht die Modus-Bezeichnungen aller Quellen (netifd `ap`/`sta`/`mesh`,
  iwinfo `Master`/`Client`/`Mesh Point`); ein Interface, das sich nie
  ermitteln lässt, löst die Neuermittlung nur einmal aus. Eine Neuermittlung,
  die mit einem Fehler endet, behält die bisherige Liste; eine zu Recht leere
  (alle WLANs aus) ersetzt sie. Der SSH-WLAN-Pfad kennzeichnet seine
  UCI-Sektionsnamen jetzt als solche, und ein ACL-Deploy verwirft die Liste.

## [1.38.4] - 2026-10-27

### Fixed

- **Falsches Passwort führte in eine Reauth-Schleife.** Die Verbindungsprüfung
  der Einrichtung und der erneuten Anmeldung ignorierte einen abgelehnten
  Login („Weiter mit Standard-Session“) und machte aus der dann verweigerten
  Board-Abfrage Standardwerte. Ein falsches Passwort wurde deshalb angenommen,
  das Laden des Eintrags schlug mit „Authentifizierung fehlgeschlagen“ fehl
  und öffnete den nächsten Reauth-Dialog, ohne dass das neue Passwort je
  geprüft wurde. Jetzt gilt: Lehnt rpcd den Login ab, meldet die Einrichtung
  „Ungültige Anmeldedaten“ und der Reauth-Dialog fragt nach dem Passwort.
  Standardwerte für Modell und Hostname gibt es nur noch, wenn der Login
  gelingt, aber `system/board` nicht in der rpcd-ACL steht.
- **Kein Reauth-Dialog für einen kranken Router.** Antwortete der
  ubus-Endpunkt nicht als rpcd (HTTP 5xx, HTML statt JSON, rpcd nach
  OOM-Kill), wurde das wie ein falsches Passwort behandelt. Solche Fehler
  führen jetzt zu „Wiederholen“ (`ConfigEntryNotReady`) bzw. zur
  rpcd-Einrichtungshilfe des Reauth-Dialogs, nicht zur Passwortabfrage.
- **Verbindungsprüfung hinterlässt keine rpcd-Session mehr.** Jede Prüfung
  (Einrichtung, Reauth, jeder „Erneut versuchen“-Klick) ließ eine Session mit
  600 s Laufzeit auf dem Router zurück; sie wird jetzt sofort beendet.
- Dazu passend: Der Re-Login nach einem ACL-Deploy wiederholt auch bei einer
  HTTP-Fehlerantwort (rpcd startet gerade neu) statt die Einrichtung
  abzubrechen; im Reauth-Dialog führt eine solche Antwort beim neuen Passwort
  zu „Keine Verbindung“ bzw. zur rpcd-Einrichtungshilfe statt zu „Unbekannter
  Fehler“. Der Hinweis, dass `system/board` nicht lesbar ist, erscheint nur
  noch einmal je Router.

## [1.38.3] - 2026-10-27

### Fixed

- **Keine SSH-Anmeldungen mehr im normalen Poll.** Seit der Umstellung auf den
  SSH-Fallback meldete sich die Integration bei jedem Poll fünf- bis sechsmal
  per Passwort über SSH an jedem Router an, obwohl ubus und die rpcd-ACL alles
  liefern. Die dropbear-Zeilen füllten den Log-Puffer der Router und
  verdrängten das Router-Log, das der Sensor „Router-Log“ liest. Ursachen und
  Abhilfe:
  - **WAN-Download/-Upload:** Die Antwort von `file read` wurde falsch gelesen
    (Dict statt Text), deshalb fiel jeder Poll auf SSH zurück. Die Zähler kommen
    jetzt aus `network.device status` für das WAN-Gerät (`l3_device`, also z. B.
    `wan`, `pppoe-wan` oder `wwan0`; bisher der logische Name), ersatzweise aus
    `file read` mit richtig gelesener Antwort. SSH nur noch, wenn die ACL beide
    Wege sperrt. Bei PPPoE zählt damit das PPP-Gerät statt des physischen Ports;
    die Raten können sich dadurch geringfügig verschieben. Solange das
    WAN-Interface nicht aktiv ist (Zwangstrennung, Kabel gezogen), werden
    keine Zähler gelesen, damit kein Phantom-Peak aus dem Gerätewechsel
    entsteht; die Durchsatz-Sensoren sind dann „unbekannt“.
  - **Speicherplatz und Temporärer Speicher:** Beide Sensoren standen mit dem
    BusyBox-`df` (Standard auf OpenWrt) auf 0.0, weil der SSH-Pfad `df` mit
    einer GNU-Option aufrief, die BusyBox nicht kennt. Die Werte kommen jetzt
    aus `system info` (`root` und `tmp`, auf OpenWrt 24.10 und 25.x geprüft)
    ohne zusätzlichen Aufruf. Router ohne diese Felder nutzen `df -Pk` über
    SSH, höchstens alle 10 Minuten. Die Sensoren springen deshalb von 0.0 auf
    echte Werte; die Mount-Liste enthält auf neuen Routern nur `/` bzw. `/tmp`.
  - **Bridge-FDB (Port-Zuordnung der Topologie):** `file read` auf
    `brforward` fragte die Binärdatei ohne `base64` ab und bekam nichts zurück,
    danach folgten zwei SSH-Anmeldungen je Poll. Jetzt mit `base64`; eine leere,
    aber gültige ubus-Antwort löst keinen SSH-Versuch mehr aus (ebenso bei der
    ARP-Tabelle). SSH bleibt Fallback bei gesperrtem oder fehlgeschlagenem
    ubus-Zugriff.
  - **SSH-Verbindung je Poll:** Alle SSH-Kommandos eines Polls (Fallback, LLDP)
    teilen sich eine asyncssh-Verbindung, die am Ende des Polls und beim
    Entladen geschlossen wird; bisher baute jedes Kommando eine eigene auf. Im
    SSH-Fallback (ubus gesperrt) ist das eine Anmeldung je Poll statt fünf bis
    acht. LLDP bleibt der einzige regelmäßige SSH-Leser (alle 10 Minuten, nur
    mit lldpd).
  Keine ACL-Änderung, kein rpcd-Neustart: ACL v6 und v7 erlauben die
  genutzten ubus-Aufrufe bereits. Ein Test prüft jetzt, dass zwei komplette
  Polls mit funktionierendem ubus keine SSH-Verbindung öffnen.

## [1.38.2] - 2026-10-27

### Changed

- **WAN-Sensoren auf Routern ohne WAN standardmäßig deaktiviert.** Auf
  Dumb-APs standen „WAN-IP-Adresse“, „WAN-Download“ und „WAN-Upload“
  dauerhaft auf „unbekannt“, „WAN-Status“ und der Binärsensor
  „WAN-Verbindung“ zeigten den Zustand irgendeines LAN-Interfaces. Hat ein
  Router in `network.interface dump` kein Interface mit WAN-Namen (`wan`,
  `wan6`, `pppoe-wan`, `wwan` oder ein Name, der so beginnt), legt die
  Integration diese fünf Entities jetzt deaktiviert an. **Das gilt nur für
  neu angelegte Entities** (neuer Router, neue Installation). Bestehende
  Entities bleiben unverändert; wer sie auf einem AP nicht braucht,
  deaktiviert sie in den Entity-Einstellungen. Ein Gateway mit gezogenem
  WAN-Kabel behält seine WAN-Sensoren, das Interface `wan` gibt es dann
  trotzdem. Ebenso behält ein Dumb-AP, auf dem die Standard-Interfaces
  `wan`/`wan6` noch konfiguriert sind, seine WAN-Sensoren. Ist beim Einrichten unklar, ob es ein WAN gibt (WAN-Abfrage
  gesperrt, SSH-Fallback), bleiben sie aktiv. Ein Gateway, dessen WAN
  anders heißt (z. B. `lte`), bekommt sie ebenfalls deaktiviert; dort
  zeigten sie bisher das erste aktive Interface statt des WAN.
- **Release-Texte enthalten jetzt die Änderungen.** Der Release-Workflow
  übernimmt den Abschnitt der Version aus `CHANGELOG.md` als Text des
  GitHub-Release. Bisher stand dort nur „siehe CHANGELOG.md“. Fehlt der
  Abschnitt, bleibt es beim bisherigen Text.

### Fixed

- **Panel: kein OUI-Hersteller bei zufälligen MACs, auch nicht vom Server.**
  Seit 1.37.4 nimmt das Panel für private MACs keinen Hersteller aus seiner
  eigenen OUI-Tabelle. Einen OUI-Hersteller, den der Server mitliefert
  (`vendor`), zeigte es aber weiter an; es verließ sich darauf, dass der
  Server ihn für solche MACs leer lässt (so ist es seit 1.37.0). Jetzt
  verwirft das Panel ihn selbst, in Liste, Name und Detailansicht. Ein
  Hersteller aus dem HA-Geräteregister (Gerät einer anderen Integration mit
  derselben MAC) bleibt, weil er vom Gerät selbst stammt. Der Eintrag
  `d2:4e:4f` (lokal verwalteter Bereich) war seit 1.37.0 nur aus der
  OUI-Tabelle des Servers entfernt und fehlt jetzt auch in der des Panels.

## [1.38.1] - 2026-10-27

### Fixed

- **Kanal der WLAN-Radios war leer.** `network.wireless status` liefert den
  Kanal nur im `config`-Block des Radios (als Text, z. B. `"36"`), nicht auf
  oberster Ebene. Die Integration las die oberste Ebene und bekam immer
  nichts. Jetzt kommt der Kanal aus dem `config`-Block und ist eine Zahl wie
  bei iwinfo und UCI; `auto`, `0` (ebenfalls automatische Wahl) und fehlende
  Werte bleiben leer. Damit ist das Attribut `channel` der Radios gefüllt
  (Diagnose, Topologie und Panel, wenn iwinfo keinen Wert hat). Aus demselben
  Block kommen jetzt auch `htmode` (bisher immer leer) und das ältere
  `hwmode`. Hinweis: Der AP-Sensor „Channel“ von Routern, deren WLAN über UCI
  gelesen wird, zeigt bei `channel '0'` jetzt „unbekannt“ statt 0.
- **Router im SSH-Fallback fehlten im Kanalplan.** Ohne iwinfo über rpcd
  blieb die Liste der AP-Interfaces leer, sobald die Integration das WLAN per
  SSH (`uci show wireless`) las. Jetzt baut sie die AP-Interfaces aus dieser
  Ausgabe, genauso wie bei Routern, deren WLAN sie über UCI liest (Kanal,
  Band, htmode und Radio je SSID). Diese Router erscheinen damit im
  Kanalplan. Außerdem bekommen sie die AP-Sensoren je SSID („Channel“,
  „Mode“, „HT Mode“, „HW Mode“, „AP Clients“), wie überall standardmäßig
  deaktiviert, solange die erweiterten WLAN-Sensoren aus sind. Es gibt keine
  zusätzliche SSH-Verbindung, die Ausgabe der laufenden Abfrage wird
  wiederverwendet. Bis zur nächsten Abfrage behält die Integration davon nur
  die AP-Interfaces, keine WLAN-Schlüssel, SAE-Passwörter oder
  RADIUS-Secrets. Die Sticky-Prüfung ändert sich dadurch nicht: usteer nennt
  die Knoten anderer Router `<host>#hostapd.<Interface>`, die AP-Interfaces
  aus der UCI-Konfiguration heißen aber nach ihrer Sektion
  (`default_radio0`, `@wifi-iface[0]`), weil der Kernel-Name (`phy0-ap0`)
  dort nicht steht. Solche Knoten bleiben unbekannt und zählen wie bisher
  ohne Abgleich von Band und SSID als Alternative.
- **AP-Interfaces aus der UCI-Konfiguration** (WLAN über UCI per rpcd oder
  im SSH-Fallback):
  - Im SSH-Fallback heißt ein AP-Interface nach der Option `ifname` der
    `wifi-iface`, wenn sie gesetzt ist. Dann passen Clients, usteer-Knoten
    (die Sticky-Prüfung gleicht Band und SSID ab) und DFS-Ereignisse dazu,
    und „AP Clients“ zählt richtig. Bei Routern, deren WLAN über UCI per
    rpcd gelesen wird, bleibt der Sektionsname, damit bestehende
    AP-Sensoren ihre ID behalten.
  - Heißt das AP-Interface nach der Sektion, zeigt „AP Clients“ jetzt
    „unbekannt“ statt immer 0: Die
    Clients melden den Kernel-Namen, der Sektionsname passt nie dazu.
  - Abgeschaltete Radios und SSIDs (`disabled '1'` an `wifi-device` oder
    `wifi-iface`) zählen im Kanalplan nicht mehr mit. Ihre AP-Sensoren
    bleiben.
- **SSIDs mit Apostroph und anonyme UCI-Sektionen im SSH-Fallback.** Eine
  SSID wie `Peter's WLAN` wurde nach `Peter` abgeschnitten (`uci show`
  schreibt sie als `'Peter'\''s WLAN'`). WLANs in anonymen Sektionen
  (`wireless.@wifi-iface[0]`, z. B. nach manchen Erstinstallationen) wurden
  gar nicht erkannt. Beides wird jetzt richtig gelesen; anonyme Sektionen
  heißen wie in `uci show`, also `@wifi-iface[0]`. Der WLAN-Schalter
  übergibt den Optionspfad an `uci set` jetzt gequotet, sonst wäre `[0]` für
  die Shell des Routers ein Suchmuster. Hinweise:
  - Diese Namen hängen von der Reihenfolge in `/etc/config/wireless` ab. Wer
    dort eine anonyme Sektion davor einfügt, löscht oder umsortiert,
    verschiebt die Zuordnung der Entities (WLAN-Schalter und AP-Sensoren).
  - Wechselt ein solcher Router später vom SSH-Fallback zu ubus (z. B. wenn
    die ACL v7 ausgerollt ist), meldet rpcd anonyme Sektionen als
    `cfgXXXXXX`. HA legt die WLAN-Schalter dieser SSIDs (und die AP-Sensoren)
    dann unter neuer ID neu an; die alten bleiben als nicht verfügbar zurück.

## [1.38.0] - 2026-10-27

### Changed

- **CPU-Last jetzt pro Kern.** `system info` liefert das Lastmittel (Zahl
  der laufbereiten Prozesse), nicht die Auslastung. Bisher wurde es nur mit
  100 multipliziert: Ein Lastmittel von 1,22 zeigte auf einem 2-Kern-Router
  122 %, obwohl die Kerne zu 61 % belegt waren. Die drei Sensoren
  „CPU-Last“ (1, 5 und 15 Minuten) teilen jetzt durch die Kernzahl und
  zeigen den Anteil an der gesamten CPU-Leistung. **Auf 2-Kern-Routern
  halbieren sich die Werte, die Langzeitstatistik springt einmalig.** Das
  gilt auch für das Panel und dessen Ereignis „CPU-Last erhöht“ (ab 80 %).
  Die Kernzahl liest die Integration einmal je Setup aus `/proc/cpuinfo`.
  Der Sensor „CPU-Last“ hat die neuen Attribute `cpu_cores` sowie
  `load_average_1min`, `load_average_5min` und `load_average_15min` (die
  rohen Lastmittel). Ohne lesbares `/proc/cpuinfo` (ältere ACL) und im
  SSH-Fallback bleibt der bisherige Wert, `cpu_cores` ist dann leer; ein
  fehlgeschlagener Versuch wird höchstens stündlich wiederholt (nach einer
  Zeitüberschreitung oder Serverantwort-Fehler nach 5 Minuten, nach einem
  ACL-Deploy sofort). Auch das bisherige Attribut `load_1min` halbiert sich;
  Automationen mit festen Schwellen auf diese Sensoren bitte anpassen. Die
  alte Historie wird nicht umgerechnet.
- **rpcd-ACL Version 7:** zusätzlich lesend `/proc/cpuinfo` (Kernzahl) und
  schreibend `network reload`. Beim ersten Start nach dem Update schreibt die
  Integration die ACL neu und startet rpcd **einmal pro Router** neu
  (wenige Sekunden ohne Antwort). `scripts/ha-openwrt-router.json` ist
  angepasst.

### Fixed

- **Poll-Drosselung schon bei mäßiger Last.** Die Drosselung verdoppelt das
  Abfrageintervall ab über 100 % CPU-Last und nimmt es unter 80 % zurück.
  Sie rechnete mit dem ungeteilten Wert und griff deshalb auf 2-Kern-Routern
  schon bei einem Lastmittel über 1,0. Die Schwellen bleiben, gelten aber
  jetzt pro Kern: gedrosselt wird erst, wenn mehr Prozesse laufen wollen,
  als Kerne da sind. Die Logzeile nennt Kernzahl und Lastmittel.
- **Button „WLAN neu laden“ löst jetzt wirklich `network reload` aus.** Die
  ACL v6 erlaubte die Methode nicht, der Button meldete nur
  „network.reload not available“ und wendete nichts an. Mit ACL v7 lädt er
  die Netzwerk- und WLAN-Konfiguration neu. Auch nach einem WLAN-Schalter
  läuft `network reload` jetzt durch (bisher griff dort nur der
  Reload-Trigger von procd).

## [1.37.5] - 2026-10-27

### Fixed

- **Warnung „Using 'root' as rpcd user“ als Dauerrauschen.** Sie kam einmal
  pro API-Instanz und noch vor dem Login. Jeder Setup-Retry eines nicht
  erreichbaren Routers baut eine neue Instanz und warnte erneut (bis zu
  15 Meldungen in einer Minute, danach alle paar Minuten). Jetzt erscheint
  die Warnung höchstens einmal pro Router und HA-Start und erst nach einem
  erfolgreichen Login; nicht erreichbare Router und abgelehnte Logins
  erzeugen sie nicht mehr.
- **„network.reload not available“ bei jedem WLAN-Schalter.** Die rpcd-ACL
  erlaubt `network reload` nicht, die Änderung greift trotzdem: Nach
  `uci commit` meldet rpcd `config.change`, und procd lädt die
  WLAN-Konfiguration selbst neu. Nach einem erfolgreichen Commit steht die
  Meldung deshalb nur noch im Debug-Log. Der Button „WLAN neu laden“ warnt
  weiterhin, wenn `network reload` fehlt, weil dort sonst nichts angewendet
  wird. Scheitert `network reload` nach einem erfolgreichen Commit
  (Zeitüberschreitung, Verbindungsabbruch), meldet der Schalter keinen
  Fehler mehr: Die Änderung ist zu diesem Zeitpunkt schon angewendet.
- **HA-Deprecation `device_registry.async_get_device`.** Home Assistant 2026.10
  warnte bei WLAN-, DHCP- und DFS-Ereignissen (Geräte-ID des Routers) und
  beim Topologie-Snapshot (HA-Namen der Clients); die alte Methode entfällt
  mit HA 2027.8. Die Integration nutzt jetzt `async_get_device_by_identifier`
  bzw. `async_get_devices` und fällt auf älteren HA-Versionen (ab 2026.2)
  auf die bisherige Methode zurück. Haben mehrere Integrationen ein Gerät
  mit derselben MAC registriert, gewinnt im Panel das vom Nutzer
  umbenannte.

### Changed

- **Aufgeräumt, ohne Verhaltensänderung:** Die Band-Helfer (Frequenz,
  UCI-`band`, `hwmode`, Kanal → Band) liegen im neuen Modul `wifi_band.py`;
  Kanalplan und Client-Stabilität importieren keinen privaten Helfer aus
  `api.py` mehr. Die WLAN-Schalter kennen die nie gelieferten Bandcodes
  `2g`/`60g` nicht mehr.

## [1.37.4] - 2026-10-27

### Fixed

- **Footer des Topologie-Panels überdeckte die HA-Seitenleiste und die
  Karte.** Er war am Browserfenster fixiert und lag deshalb über der
  Seitenleiste von Home Assistant; seine Höhenvariable stand auf `:root`,
  das im Shadow-DOM von HA nicht greift, sodass Karten und Minimap hinter
  dem Footer verschwanden. Der Footer sitzt jetzt im Layout unter der
  Zeichenfläche, das Panel ist genau eine Fensterhöhe hoch (der
  Vergleich-Tab scrollt jetzt in sich). Die Umbrüche richten sich nach der
  Panel-Breite, nicht nach dem Fenster: unter 860 px entfällt das
  Client-Diagramm, unter 560 px auch die Top-Talker-Liste (bleibt im
  Traffic-Tab).
- **WAN-Traffic war 8× zu niedrig und teils falsch.** Das Backend lieferte
  Byte/s unter dem Namen `downstream_bps`, Footer, Traffic-Tab und
  Inspector zeigten das als Mbit/s an; nur der Kanten-Tooltip rechnete um.
  Außerdem wurde immer durch 60 s geteilt, auch bei 120-s-Poll (CPU-Last)
  oder 300-s-Poll (SSH-Fallback), und nach einem fehlgeschlagenen
  Zähler-Lesen entstand ein Ausreißer über den ganzen Zählerstand.
  `wan_traffic` enthält jetzt echte Bit/s über die gemessene Zeit zwischen
  zwei Zähler-Lesungen, dazu `interval_s` und `sampled_at`; ohne gültigen
  Vorwert, nach einem Zählerrücksprung, nach einem Wechsel des
  WAN-Interfaces oder nach mehr als 15 Minuten Lücke bleibt es leer. Der
  Footer zeigt Mittelungsdauer und Messzeitpunkt. Folge der richtigen
  Einheit: Die Panel-Warnung „Hoher WAN-Traffic“ (ab 900 Mbit/s) verglich
  bisher gegen Byte/s und löste praktisch nie aus – bei Gigabit-Last
  erscheint sie jetzt.
- **Top Talker „(letzte 24 h)“ war falsch beschriftet.** Die Zähler stammen
  vom WLAN-Treiber und laufen seit der letzten Anmeldung am AP; die
  Überschrift lautet jetzt „seit Verbindung“.

### Changed

- **Gerätenamen aus Home Assistant im Panel.** Der Topologie-Snapshot liest
  (nur lesend) Geräte- und Entity-Register: vom Nutzer vergebene Namen
  (Gerät oder Tracker umbenannt) und Gerätenamen anderer Integrationen mit
  derselben MAC (ESPHome, Shelly, …) samt Hersteller und Modell
  (`ha_name`, `ha_name_source`, `ha_manufacturer`, `ha_model`). Das Panel
  benennt Clients überall nach derselben Regel: HA-Name → DHCP-Hostname →
  Hersteller + MAC-Ende → „Privat-MAC …“ → MAC. Das Panel wertet dafür jetzt
  auch `random_mac` aus und nimmt für private MACs keinen Hersteller aus
  seiner eigenen OUI-Tabelle. Top Talker sind anklickbar und wählen den
  Client in der Karte aus.
- **Internet-Knoten in Latenz-Farbe mit Puls.** Kugel und Kante zum Gateway
  färben sich nach der Internet-Latenz, die Home Assistant misst
  (TCP-Verbindung zu 8.8.8.8:53: grün/amber/orange, rot ohne Antwort), zwei
  Pulsringe und ein Datenfluss auf der Kante zeigen eine aktive Verbindung;
  offline steht beides still. Bei „Bewegung reduzieren“ im Betriebssystem
  entfallen die Animationen. Nach einem Neustart zeigt der Knoten bis zur
  ersten Messung „noch keine Messung“ statt „offline“ (neues Snapshot-Feld
  `ping_pending`).

## [1.37.3] - 2026-10-27

### Fixed

- **Rohes UCI-Band beim SSH-Fallback.** Lief der WLAN-Status über den
  SSH-Fallback (`uci show wireless`, wenn weder `network.wireless`, iwinfo
  noch UCI über rpcd antworten), stand im Band der rohe UCI-Wert (`2g`) bzw.
  `unknown` ohne `band`-Option. Das Attribut `band` der SSID-Schalter und
  die Funkmodule im Topologie-Snapshot trugen deshalb `2g` statt `2.4g`
  (das Panel zeigte trotzdem 2.4 GHz). Das Band wird jetzt wie
  bei allen anderen Wegen bestimmt: `band`-Option, eindeutiger `hwmode`,
  Kanalnummer, Name. Funkmodule ohne `band`-Option bekommen dadurch oft ein
  Band und zeigen es im Namen der SSID-Schalter. `band='60g'` gilt wie
  überall als unbekannt, der Schaltername endet dann nicht mehr auf
  „(60 GHz)“. Entity-IDs bleiben gleich.
- **60 GHz im Kanalplan und bei klebenden Clients als 6 GHz gezählt.**
  Kanalplan und Client-Stabilität nutzen jetzt dieselbe Frequenzgrenze wie
  die Banderkennung: Frequenzen über 7125 MHz (802.11ad) zählen nicht als
  6 GHz. Eine als Text gemeldete Frequenz wird bei klebenden Clients jetzt
  ebenfalls ausgewertet.

## [1.37.2] - 2026-10-27

### Fixed

- **Untere 6-GHz-Kanäle als 5 GHz erkannt.** Die Bandgrenze lag bei
  6000 MHz statt bei 5925 MHz, deshalb galten 6-GHz-Funkmodule auf 5935 bis
  5995 MHz (Kanäle 1, 2, 5 und 9) als 5 GHz. Frequenzen über 7125 MHz
  (60 GHz) gelten nicht mehr als 6 GHz, sondern als unbekannt.
- **Band nach Funkmodul-Namen statt nach Konfiguration.** Ohne Frequenz
  (WLAN-Status über `network.wireless` oder UCI) wurde das Band aus dem
  Namen geraten (`radio0` = 2.4 GHz, `radio1` = 5 GHz). Jetzt zählt die
  UCI-Option `band` (ersetzt `hwmode` in neueren OpenWrt-Versionen), danach
  ein eindeutiger alter `hwmode` (11a/11b/11g/11ac), danach die
  Kanalnummer, und erst zuletzt der Name. 11n, 11ax, 11be und `auto` legen
  kein Band mehr fest, 11ad (60 GHz) gilt als unbekannt. Mehrdeutige
  Kanalnummern (1–13 und 149–177 gibt es auch bei 6 GHz) gelten als 2.4
  bzw. 5 GHz. Bei Routern, deren `radio0` ein 5-GHz-Modul ist, ändert sich
  dadurch das angezeigte Band: im Namen der SSID-Schalter, in Attributen,
  in der Topologie und im Kanalplan. Entity-IDs bleiben gleich.
- **`async_reload_entry` übersprang Aufräumschritte** (intern, wird derzeit
  nirgends aufgerufen). Die Funktion rief Unload und Setup direkt auf, sodass
  die `on_unload`-Rückrufe (Ausfall-Tracker, Kanalplan, RAM-Hinweis) nicht
  liefen. Sie lädt den Eintrag jetzt über Home Assistant neu.

## [1.37.1] - 2026-10-27

### Fixed

- **rpcd wuchs auf den Routern um rund 6 MB pro Tag (110 MB nach 17 Tagen).**
  Der Dienst-Status (`dnsmasq`, `firewall` …) wurde bei jedem Poll über rpcd
  `rc/list` geholt. rpcd vor dem 31.05.2026 gibt bei diesem Aufruf seinen
  Request-Kontext nie frei (Upstream-Fix `d06d2a8`, „rc: fix memory leak of
  list request context“). Betroffen ist u. a. OpenWrt 25.12.1 mit rpcd
  2025.12.03. Gemessen auf einem Cudy WR3000: 500 Aufrufe von `rc/list`
  ergaben +2320 kB RSS, also rund 4,7 KB pro Aufruf. Andere Poll-Aufrufe
  (`file/read`, `iwinfo`, `luci-rpc`, `uci`, `session`) kamen auf 0 kB. Ein
  frisch geflashtes Gateway mit rpcd 2026.10.04 leakt nicht.
  - Ob ein Dienst läuft, kommt jetzt bei jedem Poll aus procd
    `service/list`. Das Objekt gehört procd, nicht rpcd, und leakt nicht
    (300 Aufrufe: 0 kB bei rpcd und procd).
  - `rc/list` liefert nur noch das Attribut `enabled`. Es läuft höchstens alle
    6 Stunden (`RC_LIST_REFRESH_INTERVAL`) und nach `enable`/`disable`.
  - `rc/list` läuft jetzt mit `skip_running_check`. Bisher startete jeder
    Aufruf pro Init-Skript einen eigenen „running“-Check (~40 Prozesse,
    ~1,3 s pro Poll).
  - Fehlt `service/list` (ACL), wird wie bisher bei jedem Poll ein volles
    `rc/list` gemacht.

  Ein schon aufgeblähter rpcd gibt den Speicher erst bei einem Neustart frei
  (`/etc/init.d/rpcd restart`). Dauerhaft behebt den Leak ein rpcd-Update
  auf einen Stand ab 2026-05-31.

## [1.37.0] - 2026-10-27

### Added

- **Attribut `random_mac` an WLAN-Clients** (Device-Tracker und
  Client-Daten des Topologie-Snapshots): wahr bei einer lokal verwalteten,
  zufälligen MAC („private WLAN-Adresse“ von Handys, Tablets, Laptops).
  Das Topologie-Panel wertet das Attribut noch nicht aus.

### Fixed

- **Falsche Hersteller bei zufälligen MACs.** Eine lokal verwaltete MAC hat
  keinen Hersteller; der OUI-Abgleich wird für sie übersprungen (`vendor`
  bleibt leer), statt zufällig einen Hersteller zu treffen. Der Eintrag
  `d2:4e:4f` (lokal verwalteter Bereich, kann kein Hersteller sein) ist aus
  der OUI-Tabelle entfernt. Auch Clients aus dem SSH-Fallback bekommen jetzt
  `vendor`, `random_mac` und die übrigen Client-Metadaten.

## [1.36.0] - 2026-10-27

### Added

- **Binärsensor „Klebende WLAN-Clients“** (`sticky_clients`) pro Router:
  ein, solange Clients an diesem Router hängen, obwohl ein besserer AP da
  ist.
  - Mit usteer (pro Router erkannt; Abfrage `usteer get_clients` alle
    2 Polls, nie im selben Poll wie der Log-Abruf): ein anderer Router hört
    den Client seit mindestens 10 Minuten um mindestens 8 dB stärker, im
    selben Band und mit derselben SSID (soweit über die Router-Adresse
    zuordenbar). Andere Funkmodule desselben Routers zählen nicht.
  - Ohne usteer: Signal seit 10 Minuten bei −75 dBm oder schwächer, und ein
    anderer Router bietet ein Funkmodul im selben Band.
  - Attribute `method` (`usteer`/`signal`) und `clients` (MAC, Hostname,
    Signal, seit; mit usteer zusätzlich besserer Knoten und Abstand in dB,
    ohne usteer das Band).
- **Sensor „Instabile WLAN-Clients“** (`unstable_clients`) pro Router:
  Clients mit mindestens 3 Reconnects in 24 h (Anmeldung innerhalb von
  5 Minuten nach einer Abmeldung am selben Interface; Roaming und
  Band-Steering zählen nicht). Attribut `top` mit den 10 auffälligsten
  Clients. Unbekannt, solange das Router-Log nicht lesbar ist.
- **Tracker-Attribute `associations_24h` und `reconnects_24h`**, summiert
  über alle Router, aus dem Router-Log.

## [1.35.0] - 2026-10-27

### Added

- **Sensor „DHCP-Pool …“ pro aktivem DHCP-Pool** (z. B. `lan`, `guest`):
  Anteil des Adressbereichs (Netz + `start` … `start + limit − 1`), der
  durch Leases belegt ist, in %. Attribute `interface`, `leases`, `size`.
  Die Pools stammen aus `uci get dhcp` (beim zweiten Poll, danach alle
  10 Polls, nur solange der Router einen Pool bedient; Dumb-APs mit
  `ignore` werden einmal gefragt).
- **Attribut `dhcp_status` an WLAN-Clients** (Device-Tracker):
  - `ok`: Lease oder ARP-Eintrag bei irgendeinem Router,
  - `pending`: noch keine 180 s verbunden,
  - `dhcp_missing`: seit mindestens 180 s verbunden, aber bei keinem Router
    eine Lease und in keiner ARP-Tabelle (Client hängt z. B. in einer
    DHCP-DISCOVER-Schleife),
  - `static_no_lease`: als statischer Host eingetragen, hat aber keine Lease.
  Kennt kein Router eine Lease (kein DHCP-Server sichtbar) oder ist ein
  Router mit DHCP-Pool gerade nicht erreichbar, bleibt das Attribut leer.

Hinweise: DHCP-Probleme aus dem Router-Log (`nak`, `decline`, `no_address`)
kommen seit 1.33.0 als `openwrt_router_dhcp_event`. Pool-Sensoren und
statische Hosts brauchen Leserechte auf die uci-Config `dhcp`; der Login
`root` hat sie über die LuCI-ACLs, ohne LuCI gibt es keinen Pool-Sensor.
Ein gestoppter dnsmasq blendet die Pools aus, ein anonymer Pool-Abschnitt
heißt nach seinem Interface.

## [1.34.0] - 2026-10-27

### Added

- **DFS-Ereignisse und Kanalwechsel.** Event `openwrt_router_dfs_event`:
  - aus dem Router-Log (hostapd): `radar_detected`, `cac_start`,
    `cac_completed`, `cac_failed`, `nop_finished`, `new_channel`,
    `pre_cac_expired` mit `radio`, `interface`, `frequency`, `channel`;
  - `channel_change`, wenn sich Kanal oder Kanalbreite eines Funkmoduls
    zwischen zwei Abfragen ändert (`old_channel`/`new_channel`,
    `old_width_mhz`/`new_width_mhz`). Ein Kanalwechsel holt das Router-Log
    sofort, damit die passende DFS-Zeile schon bekannt ist.
  - `dfs_related` ist nur wahr, wenn eine passende DFS-Zeile
    (`radar_detected`, `new_channel`, `cac_failed`) desselben 5-GHz-Funkmoduls
    aus den letzten 15 Minuten vorliegt (`evidence` nennt sie). Ein
    Kanalwechsel ohne solche Zeile (manuell, ACS) ist `dfs_related: false`.
    `backhaul: true` kennzeichnet Funkmodule mit WLAN-Uplink, die dem Kanal
    des Partners folgen.
  - Radar-Meldungen haben im Event-Budget Vorrang; die Events stehen im
    Logbuch des Routers.
- **Diagnosesensor „DFS-Ereignisse (24 h)“** (`dfs_events_24h`): Anzahl
  dieser Ereignisse in den letzten 24 Stunden, Attribute `by_type` und
  `last_event`.

## [1.33.0] - 2026-10-27

### Added

- **Router-Log wird ausgewertet** (alle 2 Abfragen über `ubus call log read`).
  Neue Zeilen werden über ihre fortlaufende `id` erkannt. Was beim ersten
  Abruf (und nach einem Neustart von logd) schon im Puffer steht, wird nur
  gezählt. Die Zahl der abgerufenen Zeilen richtet sich nach dem Aufkommen
  (100–700, zuerst 250); fehlten beim letzten Mal Zeilen, holt der nächste
  Abruf den ganzen Puffer.
- **Events für eigene Automationen:**
  - `openwrt_router_wifi_event` mit `type` `psk_mismatch` (falsches
    WLAN-Passwort), `inactivity_timeout` (Client wegen Inaktivität getrennt)
    oder `handshake_failed`,
  - `openwrt_router_dhcp_event` mit `type` `nak`, `decline` oder
    `no_address` (Pool erschöpft).
  - Felder: `entry_id`, `router`, `type`, `mac`, `hostname`, `interface`,
    `time`, `message`, bei DHCP zusätzlich `ip`.
  - Höchstens 10 Events pro Abruf und eines je Typ und MAC in 5 Minuten.
    Falsches Passwort und DHCP-Probleme haben dabei Vorrang vor
    Inaktivitäts-Trennungen. Normale An-/Abmeldungen und DHCPACK werden nur
    gezählt.
  - Die Events erscheinen lesbar im Logbuch, auch auf der Geräteseite des
    Routers (`device_id`).
- **Diagnosesensor „Router-Log“** (`log_status`): `ok`, `pending`,
  `not_permitted` (rpcd-ACL erlaubt `log read` noch nicht oder kein logd)
  oder `error`.
  Attribute: Zähler der letzten 24 h je Art (`counts_24h`), verarbeitete,
  verpasste und Baseline-Zeilen, ausgelöste und unterdrückte Events. Ein
  fehlender Zugriff lässt die Abfrage nie scheitern.

### Changed

- **rpcd-ACL Version 6:** zusätzlich lesend `log read` und
  `usteer get_clients` (für die Client-Stabilität in einem späteren
  Release). Beim ersten Start nach dem Update schreibt die Integration die
  ACL neu und startet rpcd **einmal pro Router** neu (wenige Sekunden ohne
  Antwort). `scripts/ha-openwrt-router.json` ist angepasst.

## [1.32.0] - 2026-10-27

### Added

- **Diagnosesensor „Kanalplan-Befunde“** (`channel_plan`) pro Router. Er
  vergleicht die Funkmodule aller erreichbaren Router miteinander und zählt
  die Befunde, an denen ein Funkmodul dieses Routers beteiligt ist. Das
  Attribut `findings` listet sie auf, `radios` zeigt die eigenen Funkmodule
  (Kanal, Breite):
  - `same_channel`: zwei Funkmodule im selben Band auf demselben Hauptkanal,
  - `overlap`: belegte Kanalbreiten überlappen, z. B. 40 MHz auf 44 und 48
    oder 160 MHz auf 36 (belegt 36–64),
  - `non_standard_24`: 2,4 GHz außerhalb der Kanäle 1, 6 und 11,
  - `dfs`: 5-GHz-Funkmodul mit mindestens einem Teilkanal in 52–144.
  Mehrere SSIDs auf demselben Funkmodul zählen als ein Funkmodul. Router,
  deren letzte Abfrage fehlschlug, bleiben außen vor. Ein Funkmodul mit
  WLAN-Uplink (Repeater, Mesh) muss den Kanal seines Partners nutzen und
  ergibt deshalb nie `same_channel`/`overlap` (Attribut `backhaul`).
- **Reparatur-Hinweis „WLAN-Kanalkonflikte zwischen OpenWrt-Routern“**
  (`channel_plan_conflict`), sobald ein Router in zwei Abfragen in Folge an
  einem Konflikt beteiligt ist. DFS allein löst ihn nicht aus. Er
  verschwindet nach zwei konfliktfreien Auswertungen in Folge; ein
  fehlgeschlagener Poll ändert nichts. Anlass: Bei der
  Live-Diagnose waren ein DFS-Kanal doppelt belegt und überall 160 MHz
  eingestellt, ohne dass Home Assistant das zeigte.
- Kein zusätzlicher Router-Aufruf: `phy` und `center_chan1` kommen aus der
  schon abgefragten `iwinfo info`-Antwort.

## [1.31.0] - 2026-10-27

### Added

- **Reparatur-Hinweis bei Speicherdruck auf einem Router** (`ram_high_<entry_id>`).
  Speicherdruck = 1 − verfügbar/gesamt (`available` aus `system info`). Liegt er
  15 Minuten lang über 85 % oder sind weniger als 16 MB verfügbar, erscheint
  „Hohe RAM-Auslastung auf OpenWrt-Router …“. Er verschwindet von selbst, sobald
  der Druck unter 80 % fällt und wieder mindestens 16 MB frei sind, und beim
  Entladen des Eintrags. Ein einzelner normaler Messwert setzt die Haltezeit
  zurück, Abfragen ohne Speicherwerte ändern nichts. Anlass: Das rpcd-Leck auf
  einem Dumb-AP (110 MB, ca. 93 % Druck) blieb in Home Assistant unsichtbar.
  Fehlt `available` (ältere Firmware, SSH-Fallback), wird er aus
  frei + Puffer + Cache − Shared geschätzt.
- **Attribute `available_mb` und `pressure_pct`** am Sensor „Speichernutzung“
  (`memory_usage`). Der Zustand des Sensors rechnet unverändert
  (gesamt − frei)/gesamt, damit bestehende Verläufe und Automationen gleich
  bleiben.

## [1.30.0] - 2026-10-27

### Added

- **Schalter „Erweiterte WLAN-Sensoren (Funk, AP, Port)“** in den Optionen
  (Einstellungen → Geräte & Dienste → OpenWrt Router → Konfigurieren). Die
  Sensoren pro Funkmodul, pro SSID (AP) und pro Port sind standardmäßig aus,
  weil sie sich mit jedem Radio, jeder SSID und jedem Port vervielfachen.
  Statt rund 40 Einzelklicks schaltet der Schalter sie jetzt gesammelt:
  - **Ein:** aktiviert alle diese Sensoren, die von der Integration
    deaktiviert sind. Später neu hinzukommende Sensoren (neue SSID, neuer
    Port) sind dann ebenfalls aktiv.
  - **Aus:** deaktiviert nur, was der Schalter eingeschaltet hat. Sensoren,
    die vorher schon an waren, bleiben an.
  - Selbst deaktivierte Sensoren (`disabled_by: user`) werden nie angefasst.
  - Die Registry wird nur beim Umschalten geändert, nie beim Setup. Neue
    Sensoren erscheinen nach dem automatischen Neuladen (ca. 30 s).

### Fixed

- **Speichern der Optionen löschte andere Optionen.** Der Options-Flow
  ersetzte alle Optionen durch die Eingaben des Formulars. Jetzt werden sie
  zusammengeführt.

## [1.29.0] - 2026-10-27

### Added

- **Ausfälle als Reparatur-Hinweis, gleichzeitige Ausfälle gebündelt.** Ein
  Router gilt nach 3 fehlgeschlagenen Abfragen als ausgefallen. Statt einer
  `persistent_notification` pro Router gibt es jetzt Repairs-Issues:
  - Sind alle geladenen Router (mindestens zwei) gleichzeitig nicht erreichbar,
    erscheint **ein** Hinweis „Kein OpenWrt-Router erreichbar“
    (`lan_unreachable`). Die Ursache liegt dann fast immer zwischen Home
    Assistant und dem LAN, nicht in den Routern (Beispiel: 20.10., 10:05–10:31,
    alle Router gleichzeitig weg).
  - Sonst ein Hinweis pro Router (`router_unreachable_<entry_id>`).
  - Vor der Einordnung wartet die Integration das längste Poll-Intervall plus
    30 s ab, damit die versetzt pollenden Router alle melden können. Erholen
    sich die Router nach einem LAN-Ausfall versetzt, entstehen keine
    Einzel-Hinweise. Auth-Fehler werden nie gebündelt.
  - Hinweise verschwinden von selbst, sobald der Router wieder antwortet.
- **Event `openwrt_router_outage_event`** bei Beginn und Ende eines Ausfalls,
  mit `scope` (`fleet`/`router`), `state` (`down`/`up`), `entry_ids`,
  `routers`, `since`, `duration_s` und `error_type`. Für eigene
  Automationen, z. B. Push-Nachricht nur beim LAN-weiten Ausfall.

### Fixed

- **Die Ausfall-Meldung verschwand nach der Wiederherstellung nie.** Das Flag
  „Meldung gesendet“ lag auf `coordinator.data`, das jede erfolgreiche Abfrage
  durch ein neues Objekt ersetzt. Beim Erholen war es daher immer `False`. Der
  Fehlerzähler liegt jetzt am Coordinator selbst und zählt auch dann, wenn
  noch keine Daten vorliegen.

## [1.28.3] - 2026-10-27

### Fixed

- **Selbst aktivierte Funk-, AP-, Port- und Interface-Sensoren wurden bei
  jedem Laden wieder deaktiviert.** `_disable_legacy_dynamic_sensors()` war
  als einmalige Aufräumaktion für v1.17.4 gedacht, lief aber in jedem
  `async_setup_entry`. Jede aktive Entität mit `_ap_`/`_radio_`/`_iface_`/
  `_port_`/`_rate` in der Unique-ID stand nach Neustart oder Reload wieder
  auf `disabled_by: integration` (beobachtet: 41 Sensoren). Die Aufräumaktion
  ist jetzt eine einmalige Config-Entry-Migration (Minor-Version 1 → 2). Neue
  Einträge starten direkt bei Minor-Version 2. Ein Eintrag, der schon einmal
  mit ≥ v1.17.4 lief, erkennt man an mindestens einem von der Integration
  deaktivierten dynamischen Sensor. Für ihn wird bei der Migration nichts mehr
  deaktiviert, selbst eingeschaltete Sensoren bleiben also auch beim Update an.

## [1.28.2] - 2026-09-09

### Fixed

- **VLAN-Zuordnung pro Port war immer leer.** `get_port_vlan_map()` las die
  DSA-`bridge-vlan`-Sektionen falsch: `device` wurde als Portname
  interpretiert (es ist die Bridge) und die VLAN-IDs in einem Feld `vids`
  erwartet, das dieser Sektionstyp nicht hat. Die Map kam dadurch immer leer
  zurück und die VLAN-Spalte im Panel blieb dauerhaft `—`. Jetzt korrekt aus
  `vlan` + `ports` (`lan1:u*`, `lan3:t`) gelesen.
- **Kabelgeräte hinter einem AP hießen „Unbekannt".** Die Port-Zuordnung löste
  Namen und IPs nur aus den DHCP-Leases und der ARP-Tabelle *desselben*
  Routers auf. Nur das Gateway betreibt einen DHCP-Server, also blieb auf
  jedem Dumb-AP jedes Kabelgerät namenlos. `build_port_connections()` nimmt
  jetzt optional eine flottenweite Identitätsquelle
  (`identity_leases` / `identity_arp`), die der Mesh-Aggregator aus allen
  Config-Entries zusammenstellt. Ausdrücklich **nur** zur Namensauflösung für
  MACs, die der Router ohnehin in seiner eigenen FDB sieht — fremde Leases
  erzeugen keine Geräte und keine Unassigned-Einträge. Geliehene Identität
  ist als `fleet-dhcp` / `fleet-arp` in der Quelle erkennbar.

## [1.28.1] - 2026-09-09

### Fixed

- **Kanten-Orientierung in einer Kette.** Hängt ein AP hinter einem anderen AP
  (Gateway → AP1 → AP2), zeigte die LLDP-Kante zwischen den beiden APs in die
  falsche Richtung: ohne Gateway-Endpunkt entschied die alphabetische
  Router-ID. Konsumenten indizieren Uplinks über das Kanten-Ziel, dadurch
  überschrieb die verdrehte Kante den Uplink des oberen AP und der untere
  bekam gar keinen — im Panel „Kabel" ohne Ports und ohne Status. Die
  Orientierung folgt jetzt der Hop-Distanz zum Gateway
  (`_lldp_hop_depths`); nur bei echtem Gleichstand bleibt die stabile
  ID-Sortierung.
- **Verkabelungsansicht zeigte immer das Gateway als Quelle.** `WiringView`
  setzte `fromName` fest auf den Gateway-Namen und ignorierte `uplinkTo`. Eine
  Kette wurde dadurch grundsätzlich als Stern dargestellt, egal wie korrekt
  die LLDP-Daten waren. Frontend-Bundle neu gebaut.

## [1.28.0] - 2026-09-09

> **Bessere Geräte- & Topology-Erkennung via LLDP.** Router-zu-Router-Verkabelung
> wird jetzt bevorzugt über **LLDP** erkannt (echte Nachbarn + physische Ports),
> statt sie nur aus DHCP/ARP/FDB zu erraten. Optional — ohne lldpd funktioniert
> alles wie bisher, nur mit geringerer Sicherheit und klarer Kennzeichnung.

### Added

- **LLDP als bevorzugte Quelle für Router-/AP-Nachbarschaften.** Neue Erfassung via
  `lldpcli show neighbors -f json` über den bestehenden asyncssh-Transport (ubus wird
  zuerst best-effort geprüft). Liefert lokalen/entfernten physischen Port, Chassis-ID,
  Management-IP und Capabilities. Läuft als **Method 0** (höchste Priorität) im
  Topology-Merge und überschreibt heuristische Kanten für dasselbe Router-Paar.
- **Bidirektionale Erkennung & Konflikt-Handling.** Sehen sich zwei Router gegenseitig
  → `confidence: high`, beide Portseiten. Einseitig → als solches markiert. Weicht der
  LLDP-Port vom Bridge-FDB-Port ab, **gewinnt LLDP**; der Konflikt ist in Diagnostics
  sichtbar.
- **Dynamische Router-Erkennung aus ConfigEntries.** Bekannte Router werden aus den
  vorhandenen `openwrt_router`-Einträgen ermittelt (IP/MAC/Hostname/Chassis-ID). Ein
  bekannter Router wird nie mehr als normaler Client dargestellt. Keine Annahme über
  IP-Reihenfolge, keine feste Routerzahl (1/2/3/N).
- **Reicheres Geräte-Datenmodell.** Clients tragen jetzt `vendor` (server-seitiges OUI),
  `connection_type` (wired/wireless/router_uplink/unknown), `confidence`, `source`,
  `web_url` (`http://<ip>`) und `last_seen`.
- **Optionale Capability `lldp_neighbors`** im Config-Flow-Checklist (grün/gelb), inkl.
  Installations-Empfehlung für `lldpd`. **Kein** Abbruch des Add-Flows ohne LLDP.
- **Panel-Erweiterung.** Router-Uplinks werden als eigener, verifizierter LLDP-Link mit
  Port-Badges an beiden Enden dargestellt; Detail-/Hover-Ansichten zeigen Nachbar,
  Management-IP (Weblink), Ports, VLAN, Quelle, Confidence, RX/TX u. a.

### Fixed

- **Medium kommt aus LLDP, nicht aus der Heuristik.** LLDP-Kanten tragen jetzt
  `link_type: lan|wifi`, abgeleitet aus den LLDP-Interface-Namen. Ein Repeater, der
  lldpd betreibt, wird dadurch wieder als **WLAN Repeater** dargestellt statt als
  „Kabel"; umgekehrt gewinnt eine LLDP-verifizierte Kupferstrecke gegen die
  STA-Interface-Heuristik — genauso wie ein WAN-Port mit Carrier.
- **Switch-Erkennung berücksichtigt LLDP.** Zwei APs hinter einem unmanaged Switch
  wurden nicht mehr als Switch-Knoten erkannt, sobald lldpd lief, weil die Inferenz
  nur `lan_uplink`-Kanten gruppiert hat.
- **Client-Anreicherung erreicht das Panel.** `vendor`, `connection_type`,
  `confidence`, `source`, `web_url` und `last_seen` werden in die Client-Knoten
  übernommen; vorher hat das Frontend still auf seine eigene OUI-Tabelle
  zurückgegriffen und der server-seitige Lookup war wirkungslos.
- **Optionales LLDP verfälscht das ACL-Deploy-Ergebnis nicht mehr.** Fehlte nur
  `lldp_neighbors`, meldete ein erfolgreicher Deploy fälschlich „keine Änderung".
- **LLDP wird nicht mehr pro Poll über SSH abgefragt.** Nachbarn werden alle
  10 Minuten aufgefrischt; ein „unavailable" wird alle 30 Minuten (und nach jedem
  ACL-Redeploy) erneut geprüft, damit ein nachträglich installiertes `lldpd` ohne
  Reload des Config-Entry wirksam wird.

### Notes

- LLDP ist **optional** und ändert keine bestehenden ACL-Rechte (`ACL_VERSION` bleibt unverändert bei 5).
  Die LLDP-Abfrage löst **nicht** die „SSH-Fallback/degraded"-Warnung aus.
- **Empfehlung** für zuverlässige Router-zu-Router-Erkennung auf **allen** OpenWrt-Routern:
  `opkg update && opkg install lldpd && /etc/init.d/lldpd enable && /etc/init.d/lldpd start`
- Nach dem Update **Home Assistant neu starten** (neue Coordinator-Felder + Frontend-Bundle).

## [1.27.0] - 2026-09-06

> **Router-Neustart aus Home Assistant.** Bisher ließen sich nur einzelne
> Dienste neu starten — für einen vollständigen Geräteneustart musste man
> auf LuCI oder SSH ausweichen.

### Added

- **Reboot-Button pro Router** (`button.<router>_router_neu_starten`)
  Löst `system/reboot` über ubus aus. Blockiert die rpcd-ACL die Methode
  (oder ist sie nicht vorhanden), fällt der Button auf einen abgesetzten
  SSH-`reboot` zurück — dieselben Zugangsdaten wie der übrige SSH-Fallback.
  Ein Timeout des ubus-Calls gilt nicht als Fehlschlag: der Router kappt die
  Verbindung beim Herunterfahren, deshalb entscheidet in dem Fall der
  SSH-Fallback. Nach dem Druck wird bewusst kein Coordinator-Refresh
  ausgelöst — der nächste reguläre Poll holt den Router wieder ab.
  Neu: `OpenWrtAPI.reboot()`.

## [1.26.6] - 2026-08-23

> **Nachzügler zum SSH-Fallback-Fix aus 1.26.4.** Auf der Prod-Instanz zeigte
> sich nach dem ACL-Redeploy: 10.10.30.50 fiel trotz korrekter v5-ACL weiter
> in den SSH-Fallback — Ursache war der ACL-Block-Cache, nicht die ACL.

### Fixed

- **ACL-Block-Cache: uci-Denial einer Config blockierte ALLE Configs**
  rpcd erzwingt uci-ACLs pro Config-Datei, der `_acl_blocked`-Cache keyte
  aber nur auf `("uci", "get")`. Der (verweigerte) ddns-Probe vergiftete
  damit den uci-wireless-Fallback für den Rest der Session — jeder weitere
  Poll lief in den SSH-Fallback samt „SSH-Fallback aktiv“-Notification und
  300s-Intervall. Analog zum file-Pfad-Fix aus 1.26.3 enthält der Cache-Key
  für `uci` jetzt den Config-Namen.

## [1.26.5] - 2026-08-23

> **Blocking-Call-Warnung beim Setup behoben.** Der SSL-Kontext wird nicht
> mehr synchron im Event-Loop gebaut — HA Core warnte bei jedem Setup mit
> „Detected blocking call to set_default_verify_paths … inside the event loop".

### Fixed

- **`ssl.create_default_context()` blockierte den Event-Loop**
  `OpenWrtAPI.__init__` baute den SSL-Kontext synchron (das CA-Bundle wird
  dabei von der Platte geladen). Alle HA-Aufrufer — `async_setup_entry` und
  die drei Config-Flow-Stellen — injizieren jetzt Home Assistants prozessweit
  gecachte Kontexte (`homeassistant.util.ssl.client_context()` bzw.
  `client_context_no_verify()`) über den neuen Konstruktor-Parameter
  `ssl_context`. Die Protokoll-Auswahl kapselt das neue HA-seitige Modul
  `ssl_util.py`; `api.py` bleibt bewusst HA-frei. Der synchrone Aufbau
  existiert nur noch als Fallback für Standalone-/CLI-Nutzung außerhalb
  eines Event-Loops.

## [1.26.4] - 2026-08-23

> **Log-Hygiene auf Multi-Router-Setups.** Drei Dauerbrenner beseitigt: die
> minütliche root-Warnung, die unique_id-Kollision, wenn mehrere APs denselben
> WLAN-Client sehen, und der ewige SSH-Fallback (samt wiederkehrender
> HA-Notification) auf Routern mit einer prä-v5-ACL.

### Fixed

- **Router mit alter ACL blieben für immer im SSH-Fallback**
  Konnte `ensure_acl()` die deployte ACL-Datei nicht lesen (von alten ACLs
  blockiert), obwohl `file/stat` ihre Existenz zeigte, ließ es sie
  „unverifiable — as-is" liegen — der Router blieb dauerhaft im SSH-Fallback
  mit 300s-Polling, und die Notification „SSH-Fallback aktiv" kam nach jedem
  HA-Neustart wieder. Da jede ACL seit v5 das Lesen ihres eigenen Pfads
  erlaubt, ist eine unlesbare deployte ACL per Definition veraltet → sie wird
  jetzt neu deployt (transiente Lesefehler wie Timeouts deployen weiterhin
  NICHT, um rpcd-Restarts bei Netz-Blips zu vermeiden).

- **root-Warnung spammte ~66×/Stunde statt einmal**
  `reset_ssh_fallback_flag()` läuft am Anfang jedes Poll-Zyklus und setzte
  dabei auch das `_root_warning_logged`-Latch zurück — die Warnung
  „Using 'root' as rpcd user grants full router access" feuerte damit bei
  jedem Re-Login (~1×/Minute pro Router) erneut. Das Latch bleibt jetzt für
  die Lebensdauer der API-Instanz gesetzt (einmal pro Router und Start);
  die Meldung nennt zusätzlich den Router-Host.

- **„Platform openwrt_router does not generate unique IDs" bei Mesh-Clients**
  HA-Core leitet die unique_id von `ScannerEntity` zwingend aus
  `mac_address` ab (das bisherige entry-scoped `_attr_unique_id` wurde
  dadurch ignoriert). Sehen mehrere Router/APs denselben Client, versuchte
  jeder Eintrag eine Entity mit derselben MAC-unique_id anzulegen — HA
  verwarf die Duplikate mit einem ERROR pro Client und Neustart. Clients
  werden jetzt AP-übergreifend dedupliziert: Ein hass.data-Claim-Register
  sorgt dafür, dass genau EIN Config-Entry die Entity pro MAC anlegt
  (Claims werden beim Unload wieder freigegeben).

### Changed

- **Roaming-fähige Device-Tracker**: Die (eine) Tracker-Entity pro Client
  sucht die MAC jetzt auf ALLEN geladenen Routern — ein Client, der zwischen
  Mesh-APs roamt, bleibt `home` und meldet im neuen Attribut `connected_ap`
  den Hostnamen des APs, mit dem er gerade verbunden ist. Vorher meldete der
  Tracker `not_home`, sobald der Client den Router des besitzenden Entries
  verließ.

## [1.26.3] - 2026-08-16

> **ACL-Deployment repariert.** Das automatische rpcd-ACL-Deployment war auf
> ACL-restriktierten Routern komplett wirkungslos — betroffene Router blieben
> dauerhaft im SSH-Fallback mit reduziertem Poll-Intervall und erhöhter Last.

### Fixed

- **ACL-Auto-Deploy: `NameError` machte jeden Deploy-Versuch wirkungslos**
  `acl_provisioning.py` verwendete `OpenWrtAuthError`/`OpenWrtResponseError` in
  except-Klauseln, ohne sie zu importieren. Sobald der Router `file/read` oder
  `file/write` per ACL blockierte (genau der Fall, den das Deployment lösen
  soll), flog ein `NameError`, den `async_setup_entry` still als „provisioning
  skipped" verschluckte. Die ACL wurde nie geschrieben, der SSH-Fallback blieb
  dauerhaft aktiv. Die Exceptions werden jetzt auf Modulebene importiert;
  7 bestehende Tests, die genau diese Pfade abdecken, laufen wieder grün.

- **ACL-Deploy: SSH-Fallback wurde bei blockiertem `file/write` nie erreicht**
  Ein ACL-blockiertes `file/write` kommt aus `_call` als
  `OpenWrtMethodNotFoundError` an (Konvertierung nach bestätigtem Re-Login) —
  `_deploy_acl` fing aber nur `OpenWrtAuthError`/`OpenWrtResponseError` ab.
  Der Fehler propagierte, statt den SSH-Fallback-Deploy auszulösen. Gleiches
  galt für den (nicht-fatalen) rpcd-Neustart via `file/exec`.

- **ACL-Block-Cache blockierte alle `file`-Pfade statt nur den verbotenen**
  Der `_acl_blocked`-Cache arbeitete pro `(Objekt, Methode)`. rpcd erzwingt
  `file`-ACLs aber pro Pfad: Ein einziger nicht freigegebener Pfad (z.B.
  `/proc/net/nf_conntrack` bei alter ACL) schickte damit **alle** `file/read`-
  Aufrufe der Session in den SSH-Fallback — der Haupttreiber der erhöhten
  Router-Last. Für das `file`-Objekt enthält der Cache-Key jetzt den Pfad
  (bzw. das `command` bei `file/exec`).

### Changed

- **rpcd-ACL v5** (`RPCD_ACL_CONTENT`, wird beim nächsten Start automatisch
  deployt):
  - `/sys/class/net` → `list` — der Capability-Check probt `file/list` auf dem
    Verzeichnis selbst; der bestehende Glob `/sys/class/net/*` deckt das nicht ab.
  - `/usr/share/rpcd/acl.d/ha-openwrt-router.json` → `read` — `ensure_acl()`
    kann die deployte ACL jetzt via ubus verifizieren statt bei jedem Start
    per SSH neu zu schreiben. Bewusst nur `read`: `write` auf `acl.d` würde
    jeder rpcd-HTTP-Session erlauben, die eigenen Rechte zu erweitern.
  - `/etc/init.d/rpcd` → `exec` (write-Scope) — rpcd-Neustart nach einem
    ACL-Deploy funktioniert damit auch über ubus.

- **`scripts/ha-openwrt-router.json` mit `RPCD_ACL_CONTENT` synchronisiert**
  Die Datei für das manuelle scp-Deployment war auf einem alten Stand (ohne
  `file/stat`, `file/exec`, conntrack-/sysfs-Pfade) — ein manuelles Deployment
  nach Anleitung hat das SSH-Fallback-Problem daher nicht behoben. Ein neuer
  Test verhindert künftiges Auseinanderlaufen.

- **SSH-Fallback-Notification präzisiert** — verweist jetzt auf den
  Berechtigungs-Check im Options-Flow (automatisches Deployment) und nennt den
  korrekten Repo-Pfad `scripts/ha-openwrt-router.json` für den manuellen Weg.

### Fixed (CI / weitere durch den Lint-Gate aufgedeckte Bugs)

- **Update-Buttons: `NameError` statt Fehlerbehandlung** — `button.py` fing in
  den Check-/Perform-Updates-Handlern vier nie importierte Exception-Klassen
  (gleiche Bug-Klasse wie im ACL-Deploy). Ein Button-Press darf nie in HA
  hochschlagen: die Handler fangen jetzt breit und loggen mit Traceback.
  Die zwei zugehörigen, vorher roten Tests laufen wieder grün.

- **Coordinator: ACL-Block nach dem ersten Poll warf rohe Exception** —
  `OpenWrtMethodNotFoundError` wurde entgegen der dokumentierten Absicht von
  `_first_poll_optional` nicht in `UpdateFailed` gewrappt; HA loggte das als
  „unexpected error". Eigener except-Zweig ergänzt (Test wieder grün).

- **Topology: Router-ID mit trailing Underscore ohne MAC** — ohne MAC und ohne
  `host_ip` wurde die Node-ID als `"<hostname>_"` gebaut; die vier
  `TestRouterIdFallback`-Tests laufen wieder grün.

- **CI-Lint-Gate repariert** — `ruff check` (aktuelles ruff 0.16) fand 57
  Verstöße und brach den Test-Job vor dem Testlauf ab: Import-Sortierung,
  veraltete `noqa`, `ClassVar`-Annotationen für Klassen-Dicts, `startswith`-
  Tupel, `dict.values()`, gezielte `noqa` für bewusste best-effort-excepts.
  `ruff check` und `ruff format --check` laufen jetzt sauber durch.

- **Topology: Repeater-Override ignorierte den WAN-Carrier** — der von
  v1.26.x angelegte Helper `_has_wan_carrier()` wurde nie aufgerufen; der
  Override nutzte weiterhin die alte `gateway_port`-Ausnahme. Folgen: Ein
  verkabelter AP mit konfiguriertem STA-Interface wurde als „WLAN Repeater"
  gezeichnet, und ein 802.11s-Mesh-AP hinter einem Trunk-Port blieb als
  „Kabel" stehen (FDB-Sichtbarkeit ist kein Kabel-Beweis — Mesh-APs stehen
  genauso in der FDB). Jetzt entscheidet der Link-Carrier des WAN-Ports;
  die drei zugehörigen, vorher roten Tests laufen wieder grün.

- **Topology: Rolle „Gateway" trotz WAN-IP == eigener LAN-IP** — ein Dumb-AP,
  dessen gebridgter „WAN" die eigene Host-IP meldet, wird jetzt als AP
  klassifiziert statt als Gateway.

## [1.26.0] - 2026-08-15

> **Stabilitäts- und Bugfix-Release.** Über 30 Korrekturen in 12 Dateien —
> Topology-Darstellung, API-Zuverlässigkeit, Exception-Handling und ACL-Deployment.

### Fixed

- **Topology: Doppelte Verbindungen bei Switch-Erkennung**
  Wenn mehrere APs am gleichen Gateway-Port hingen, wurden die direkten
  Gateway→AP Edges nicht entfernt, obwohl ein Switch-Node eingefügt wurde.
  Die Topologie zeigte dann sowohl Gateway→AP als auch Gateway→Switch→AP.
  `_detect_switch_nodes` gibt jetzt `replaced_edge_ids` zurück, die in
  `build_mesh_snapshot` vor dem Hinzufügen der Switch-Edges entfernt werden.

- **Topology: Falsche WiFi-Uplink-Richtung in Mesh-Setups**
  Wenn ein AP den Gateway in seiner Client-Liste sah (möglich bei Mesh),
  wurde die Edge fälschlicherweise als `AP → Gateway` statt `Gateway → AP`
  erstellt. Die Richtung wird jetzt anhand der Router-Rolle (gateway/ap)
  korrekt bestimmt.

- **Topology: Gateways mit privater WAN-IP als AP klassifiziert**
  Router hinter ISP-Modems/FritzBoxen haben oft private WAN-IPs (z. B.
  192.168.178.2). `_detect_router_role` prüfte fälschlicherweise auf
  „public IP" und markierte diese als "ap". Jetzt gilt jeder Router mit funktionierender
  WAN-Verbindung (dhcp/pppoe/static) als Gateway.

- **Topology: Crash bei fehlendem Gateway in `_detect_switch_nodes`**
  Die Funktion gab bei fehlendem Gateway nur 2 statt 3 Werte zurueck,
  was einen `ValueError` ausloeste. Der Return-Wert ist jetzt immer
  `(switch_nodes, switch_edges, replaced_ids)`.

- **Topology: FDB-Key-Normalisierung verhindert doppelte Devices**
  `build_port_connections` mixte normalisierte und nicht-normalisierte
  MAC-Adressen. Geraete mit Bindestrich-MACs (z. B. "AA-BB-CC-DD-EE-FF")
  wurden als "unassigned" hinzugefuegt, obwohl sie bereits im FDB waren.
  FDB-Keys werden jetzt einmalig normalisiert.

- **Topology: Router-ID-Kollisionen bei identischem Hostname**
  Wenn zwei Router keine MAC hatten und denselben Hostname (z. B. "OpenWrt")
  verwendeten, kollidierten ihre IDs. Die ID enthält jetzt die Host-IP als
  Fallback: `{hostname}_{host_ip}`.

- **API: `_call_file_read_shell` war ein Stub**
  Die Methode gab immer `{}` zurueck, wodurch `get_disk_space()` und
  `get_tmpfs_stats()` nie echte Daten lieferten. Jetzt wird der SSH-Fallback
  verwendet, um Shell-Kommandos auszufuehren.

- **API: Race Condition bei `async_close`**
  Waehrend des Shutdowns konnten parallele `_call()`-Tasks noch laufen,
  was zu "Session expired"-Fehlern fuehrte. Ein `_closing`-Flag blockiert
  jetzt neue Calls waehrend des Shutdowns.

- **API: Doppelte UTF-8-Dekodierung in SSH-Fallbacks**
  `_asyncssh_run` mit `binary=False` dekodiert bereits in `str`. Die
  SSH-Fallback-Methoden dekodierten den Rueckgabewert ein zweites Mal.
  Die redundante Dekodierung wurde entfernt.

- **API: Falsche `enabled=True` bei procd Services**
  `service/list` liefert keine `enabled`-Info, aber der Code setzte
  hartcodiert `True`. Jetzt wird `None` verwendet (unbekannt).

- **ACL: `file/exec` fehlte in der ACL**
  Nach dem ACL-Deploy wird `file/exec` aufgerufen, um rpcd zu restarten —
  aber `exec` war nicht in der ACL erlaubt. Der Restart schlug immer fehl.
  `file` Permissions jetzt: `["read", "stat", "list", "exec"]`.

- **Exception-Handler: `asyncio.CancelledError` wurde verschluckt**
  In `coordinator.py`, `topology_panel.py` und `button.py` fingen
  `except Exception`-Bloecke auch `asyncio.CancelledError` ab, was
  HA-Shutdown blockieren konnte. Die Handler wurden auf spezifische
  Exception-Typen eingeschraenkt.

- **Sensor: 0 dBm als "unknown" klassifiziert**
  `_signal_quality` behandelte `0 dBm` als "unknown". 0 dBm ist ein
  extrem starkes Signal (direkt neben der Antenne) und wird jetzt
  korrekt als "good" bewertet.

- **Sensor: ISO-Zeitstempel mit `Z`-Suffix**
  `_seconds_since` konnte `2026-08-15T18:00:00Z` nicht parsen
  (Python < 3.11). Das `Z`-Suffix wird jetzt in `+00:00` umgewandelt.

### Changed

- `manifest.json`: Version 1.25.0 -> 1.26.0
- `acl_provisioning.py`: ACL_VERSION 3 -> 4
- `topology_panel.py`: Panel-Version auf 20260815-v1.26.0 aktualisiert

## [1.25.0] - 2026-07-04

> **Fokussierung auf OpenWrt.** Die optionalen Zusatz-Features **Fritz!Box (TR-064/DSL)**
> und **Managed Switch** wurden vollständig entfernt. Die Integration ist jetzt reine
> OpenWrt-Router-Funktionalität.

### Removed

- **Fritz!Box (TR-064/DSL-Modem):** SOAP/TR-064-Client (`fritzbox.py`), Coordinator-Polling,
  Config-/Options-Flow-Felder sowie die DSL-Kennzahlen (Sync-/Max-Rate, SNR-Marge,
  Leitungsdämpfung) und der DSL-Verlaufsgraph. DSL-Werte stammen vom vorgelagerten
  DSL-Modem und lassen sich nicht aus OpenWrt-Daten ableiten.
- **Managed Switch (externes Gerät):** der `switch_dev`-Config-Flow-Step und die
  `switch_*`-Konfigurationsfelder. Dieser Zweig war ein ungenutzter Setup-Stub (wurde nie
  gepollt oder als Entität ausgewertet).

### Changed

- **WAN-Durchsatz jetzt immer nativ:** Download-/Upload-Rate (`wan_traffic`) wird
  ausschließlich aus den OpenWrt-WAN-Interface-Zählern (rx/tx-Byte-Delta pro Poll)
  berechnet. Der bisherige Fritz!Box-Pfad entfällt; Live-Werte in „WAN Aktivität",
  Footer und Edge-Tooltip bleiben erhalten.
- **Config-Flow verkürzt:** `user → checklist` (der Zwischen-Step „Zusätzliche Geräte"
  entfällt). Optionen enthalten nur noch das Topology-Debug-Flag.

> **Hinweis:** Nach dem Update ist ein **Neustart von Home Assistant** empfohlen (entfernte
> Plattform-/Frontend-Assets). Bestehende Router-Einträge bleiben unverändert; verwaiste
> `fritzbox_*`/`switch_*`-Schlüssel in den Optionen werden ignoriert.

## [1.24.1] - 2026-07-03

> **Topology-Fix.** Ein per WLAN angebundener **Mesh-AP** (z. B. 10.10.30.50 in VLAN 30)
> wurde in der Topologie fälschlich als **„Kabel"** angezeigt.

### Fixed

- **Mesh-AP als „Kabel" statt WLAN:** Die Repeater-/WLAN-Erkennung
  (`topology_mesh._has_active_sta_interface`) verlangte eine Client-STA-Assoziation
  (BSSID **und** Signal). Ein 802.11s-**Mesh-Point**-Backhaul liefert beides nicht wie ein
  klassischer STA-Client — dadurch griff das „Repeater-Override" nicht und der über die
  Gateway-Bridge-FDB gelernte AP blieb ein `lan_uplink` („Kabel"). Ein Mesh-Point-Interface
  gilt jetzt allein durch seine (aktive) Präsenz als WLAN-Uplink.
- **Cross-Subnet-Mesh ohne Kante:** Ein Mesh-AP in einem **anderen** Subnetz/VLAN (VLAN 30
  unter einem VLAN-10-Gateway) wurde von keiner Erkennungsmethode erfasst (Subnetz-Fallback
  greift nur im gleichen /24) und fiel auf den Frontend-Default „Kabel" zurück. Ein
  unverbundener AP mit aktivem Mesh-/STA-Interface bekommt jetzt einen verifizierten
  `wifi_uplink` zum Gateway — auch über VLAN-Grenzen hinweg.
- **Härtung:** `get_sta_interface_details` (UCI-Fallback) überspringt jetzt **deaktivierte**
  wifi-ifaces, damit ein deaktivierter Mesh-/STA-Eintrag keinen kabelgebundenen AP
  fälschlich auf WLAN kippt.

> Hinweis: Der Mesh-AP erscheint danach als **„WLAN-Repeater"** (die UI unterscheidet aktuell
> `wired` / `mesh` / `repeater`; ein verifizierter WLAN-Uplink ist `repeater`). Wichtig ist:
> nicht mehr „Kabel".

### Tests

- `test_topology_mesh.py`: Mesh-AP (mode=mesh point, ohne bssid/signal) → `wifi_uplink`;
  gekabelter Mesh-fähiger AP (WAN-Carrier) bleibt `lan_uplink`; Cross-Subnet-Mesh-AP bekommt
  `wifi_uplink`-Fallback; Router ohne STA/Mesh in fremdem Subnetz bekommt weiterhin keine
  Kante. `_has_active_sta_interface`-Unit-Tests. `test_api.py`: UCI-Fallback überspringt
  deaktivierte ifaces. Gesamtsuite: 597 grün.

## [1.24.0] - 2026-07-03

> **Multi-Router-Release.** Mehrere OpenWrt-Router (z. B. 10.10.10.1, .2, .4 — baugleiche
> Cudy WR3000) ließen sich nicht zuverlässig parallel hinzufügen: Router 1 klappte, der
> zweite/dritte brach ab oder kam nach grüner Checklist nicht sauber hoch. Ursache waren
> die `unique_id`-Ableitung und die Reihenfolge des ACL-Deploys im Setup — beides ist jetzt
> gefixt. Neuer Multi-Router-Smoke-Test beweist: .1/.2/.4 existieren danach als eigene
> Einträge/Geräte, ohne falschen `already_configured`-Abbruch.

### Fixed

- **Zweiter/dritter Router wurde als „bereits konfiguriert" abgewiesen:** Die `unique_id`
  wurde aus dem Router-MAC gebildet (`config_flow.py`). OpenWrts `system board` liefert aber
  meist gar kein Top-Level-`mac`-Feld, und baugleiche Geräte können denselben Platzhalter-
  bzw. leeren MAC melden — dann kollidierten alle Router auf eine `unique_id` und der zweite
  brach mit `already_configured` ab. Die `unique_id` ist jetzt **host-basiert**
  (`host:port`, siehe neue Helper `_compute_unique_id`): unterschiedliche (feste) IPs sind
  immer getrennte Einträge, ein echtes erneutes Hinzufügen desselben Hosts wird weiterhin
  korrekt verhindert.
- **Router kam nach grüner Checklist nicht sauber hoch / erst nach Reload:** Der ACL-Deploy
  lief in `async_setup_entry` **nach** dem ersten Datenabruf. Dabei cachte der API-Client die
  vor dem Deploy noch ACL-geblockten ubus-Methoden dauerhaft (`_acl_blocked`) und schaltete
  sie auch nach dem Deploy weiter kurz — der Router lief bis zum nächsten Reload degradiert.
  Jetzt wird die ACL **vor** dem ersten Refresh deployt, danach neu eingeloggt und der
  Block-Cache geleert (neue Methode `api.reset_acl_blocked()`), sodass der erste Poll bereits
  die frisch freigegebenen Methoden nutzt.

### Changed

- **First-Refresh-Härtung:** Wird beim allerersten Poll (Setup) eine Kern-ubus-Methode noch
  durch die gerade erst deployte ACL blockiert (`OpenWrtMethodNotFoundError`), fällt der
  Coordinator auf leere Defaults zurück statt `ConfigEntryNotReady` zu werfen — der Router
  kommt hoch statt in „Wird wiederholt" zu hängen. Echte Verbindungs-/Timeout-/Auth-/
  Response-Fehler propagieren unverändert; im Dauerbetrieb bleibt das strikte Fail-Fast.
- **`network_wireless`-Capability** gilt jetzt auch als erfüllt, wenn Wireless über
  hostapd **oder** UCI erreichbar ist (nicht nur `network.wireless/status` oder `iwinfo`).
  Kein falscher „Kritisch"-Alarm mehr auf Stock-Cudy-Firmware, die für
  `network.wireless/status` rc 2 liefert und kein iwinfo hat.

### Tests

- Neuer Multi-Router-Smoke-Test (`test_config_flow.py`): fügt .1/.2/.4 nacheinander in
  dieselbe Domain ein, treibt das echte `_abort_if_unique_id_configured()` und beweist drei
  getrennte Einträge ohne Abbruch; erneutes Hinzufügen desselben Hosts bricht korrekt ab.
- `_compute_unique_id`-Unit-Tests (distinct hosts, geteilte/leere/all-zero MAC → trotzdem
  eindeutig), Setup-Reihenfolge-Test (ACL vor First-Refresh + `reset_acl_blocked`),
  First-Poll-Härtungs-Tests, `network_wireless`-via-UCI-Test. Gesamtsuite: 587 grün.

## [1.23.0] - 2026-07-03

> **Checklist-Release.** Nach einem erfolgreichen ACL-Deploy blieben „Datei-Lesezugriff" und
> „WLAN-Status" trotzdem rot (fälschlich als „Kritische Berechtigungen fehlen"), obwohl die
> Integration funktioniert. Am echten Cudy WR3000 (10.10.10.1) verifiziert: jetzt alle 9 Punkte grün.

### Fixed

- **Datei-Lesezugriff blieb rot:** Das rpcd-`file`-Objekt prüft Lesezugriff PRO PFAD. Die ACL
  gewährte unter `read.file` nur ddns-Pfade — `/etc/openwrt_release`, `/sys/class/net/*` (Bridge-FDB,
  Interface-Statistiken, Port-Nummern), `/proc/net/arp` und conntrack waren blockiert und fielen auf
  SSH zurück. Diese read-only System-Pfade sind jetzt in der ACL → file/read läuft direkt über ubus
  (schneller, kein SSH nötig). `ACL_VERSION` 2→3 löst beim nächsten Start ein automatisches Redeploy aus.
- **WLAN-Status blieb rot:** Manche Firmware (Cudy Stock) liefert für `network.wireless/status`
  ubus INVALID_ARGUMENT. Die WLAN-Daten kommen ohnehin über iwinfo/hostapd — die Capability gilt
  jetzt als erfüllt, wenn `network.wireless` ODER `iwinfo` funktioniert. Kein falscher „Kritisch"-Alarm mehr.
- **Manuelle Anleitung repariert:** Der Checklist-Hinweis zeigte `scp ha-openwrt-router.json root@…`,
  was auf eine Datei verweist, die der Nutzer nicht hat. Jetzt: Verweis auf die Auto-Deploy-Checkbox
  (inkl. der dropbear-`PasswordAuth`-Befehle, die der SSH-Fallback braucht) plus ein funktionierender
  manueller `cat > acl.d/… <<'EOF'`-Block, dynamisch aus dem echten ACL-Inhalt erzeugt.

### Notes

- Auto-Deploy der ACL (Checkbox) benötigt aktives SSH-Passwort-Login am Router
  (dropbear `PasswordAuth on`, bei manchen Geräten zusätzlich `RootPasswordAuth on`).

## [1.22.0] - 2026-07-03

> **Transport-Release.** Der SSH-Fallback läuft jetzt pure-Python über **asyncssh** —
> kein `sshpass`/`ssh`-Binary auf dem HA-Host mehr nötig. Auf HAOS und typischen
> Containern war der Fallback vorher faktisch tot (sshpass nicht installiert). Alle
> Wrapper-Signaturen und Rückgabe-Verträge bleiben unverändert.

### Fixed

- **SSH-Fallback auf Hosts ohne `sshpass` tot:** Die gesamte SSH-Fallback-Schicht
  (hostapd-Clients, WLAN-Status, Bridge-FDB, ARP, WAN-Statistiken, opkg-Update,
  ACL-Deploy) schlug auf HAOS/Containern still fehl, weil `sshpass` dort nicht
  existiert (Spawn-Fehler). Transport ist jetzt in-process asyncssh — das Passwort
  landet nur noch als asyncssh-`password`-Argument, nie in argv/env/Log.
  Am echten Cudy WR3000 verifiziert (6/6 Datenquellen inkl. SSH-Fallbacks).

### Changed

- `manifest.json`: `requirements: ["asyncssh>=2.22.0"]` (HA installiert die Abhängigkeit
  automatisch beim Update), `loggers: ["asyncssh"]`.
- Der Key-Auth-Retry (bei abgelehntem Passwort → `~/.ssh`-Keys/Agent) gilt jetzt auch
  für die sechs Direkt-Callsites und detachte Kommandos, nicht nur die Wrapper.
- `_safe_subprocess_exec` bleibt (regressionsgetestet), hat aber keine produktiven
  Aufrufer mehr.

### Tests

- `test_sshpass_security_v1179.py` → `test_ssh_transport.py` (11 Tests, asyncssh gemockt);
  die Detached-Wrapping-Tests aus `test_subprocess_lifecycle.py` dorthin portiert.

### Docs / Security

- README/SSH_SETUP: sshpass → asyncssh. **Klartext-Router-Passwort aus `SSH_SETUP.md`
  entfernt** (stand dort in Zeile 73 — bleibt in der Git-Historie; Passwort-Rotation empfohlen).

> **Router-Hinweis:** Der SSH-Fallback braucht `dropbear` mit aktivem `PasswordAuth`
> (bei manchen Geräten zusätzlich `RootPasswordAuth`). Ist er aus, meldet der
> Checklist-Schritt seit v1.20.1 einen klaren Fehler statt still zu scheitern.

## [1.21.0] - 2026-07-03

> **Port-Zuordnungs-Release.** Die Topology zeigte Geräte an falschen physischen Ports —
> Ursache war ein fehlerhaftes Binär-Parsing der Bridge-FDB (8 statt 16 Bytes pro Eintrag,
> `is_local` ignoriert) plus ein Case-Mismatch beim DHCP-Lease-Lookup. Jetzt gibt es ein
> echtes Port→Gerät-Datenmodell mit Confidence-Stufen — und die Port-Kacheln zeigen, was
> dranhängt.

### Fixed

- **brforward-Parsing korrigiert:** `/sys/class/net/br-lan/brforward` besteht aus
  16-Byte-`struct __fdb_entry`-Records — der alte 8-Byte-Parser las jeden zweiten
  Eintrag als Müll und ignorierte `is_local`, wodurch **Router-eigene MACs als
  angeschlossene Geräte an Ports erschienen**. Multicast/Broadcast/Null-MACs werden
  gefiltert, `port_hi` wird berücksichtigt, VLAN-Subinterface-Member (`lan1.10`)
  zählen zum physischen Port.
- **Lease-Lookup case-normalisiert:** DHCP-Leases sind UPPERCASE-gekeyt, FDB-MACs
  lowercase — der Hostname-Lookup lief dadurch immer ins Leere und Ports zeigten
  rohe MACs statt Gerätenamen.
- **Deterministische Gerätewahl:** `connected_device` folgte der zufälligen
  FDB-Reihenfolge und konnte bei jedem Poll wechseln. Geräte werden jetzt nach
  Confidence → Name → MAC sortiert.

### Added

- **Port→Gerät-Datenmodell** (`topology_ports.py`): pro Port `connected_devices[]`
  mit Name/IP/MAC/Quelle (`fdb+dhcp+arp`) und Confidence (`high`/`medium`/`low`/
  `none`), `primary_device`, `device_count`, `has_downstream_switch`, `web_url`.
  Keine Fake-Zuordnungen: Identitäten ohne verlässlichen FDB-Port landen im
  `unassigned`-Bucket (`unknown_port`), reine Lease-Geister werden verworfen,
  WLAN-Clients erscheinen nie auf LAN-Ports, der WAN-Port bekommt nie FDB-Geräte.
- **ARP-Tabelle als Datenquelle:** `get_arp_table()` (MAC→IPv4) via ubus
  `file/read /proc/net/arp` mit SSH-Fallback — löst Geräte mit statischer IP ohne
  DHCP-Lease auf; `get_trunk_port_map()` nutzt die vorgeholten Maps (kein doppelter
  FDB-Read pro Zyklus mehr).
- **Topology-UI — Port-Kacheln:** zweite Zeile mit Gerätename/IP, `n Geräte`,
  `Switch/AP`, `Internet` (WAN) oder `Unbekannt`; Hover-Tooltip listet bis zu
  6 Geräte mit Confidence-Punkt; **Klick öffnet ein Port-Detail-Panel** mit
  Status/Speed/VLANs und allen Geräten inkl. klickbarem `http://<ip>`-Link
  (neuer Tab, `rel="noopener noreferrer"`, IP wird client-seitig validiert).
- **Geräte-Icons pro Port:** unter der Port-Leiste erscheinen die kabelgebundenen
  Geräte als gruppierte Dots je LAN-Port (max. 4 + Overflow) — Mesh-APs am
  Trunk-Port mit Router-Icon und „Zum Access Point"-Sprung.
- **Mesh: Nearest-Switch-Regel:** Geräte, die ein AP selbst auf seiner
  Access-Seite sieht, werden dem AP zugerechnet und nicht mehr flach auf den
  Gateway-Trunk-Port gelegt; der AP selbst erscheint dort als primäres Gerät.
- **Debug-Option** (`topology_port_debug`, Optionen-Dialog): liefert im
  auth-geschützten Snapshot pro Port die Roh-Zuordnung (FDB-MACs, DHCP/ARP-Treffer,
  gefilterte MACs, finaler Stand, Begründung). HA-Diagnostics enthalten stattdessen
  eine **PII-freie `port_mapping`-Zusammenfassung** (Counts, Confidence, Quellen);
  die neue `arp_table` wird dort wie die DHCP-Leases als Count redacted.

### Changed

- Alte Snapshots ohne die neuen Felder rendert das Panel unverändert wie bisher
  (alle neuen Felder optional; Legacy-`connected_device`-String bleibt erhalten
  und zeigt am Trunk-Port weiterhin den AP-Hostnamen).

## [1.20.1] - 2026-07-03

> **Checklist-Fix-Release.** „Berechtigungen automatisch einrichten" im Setup zeigte bei
> Fehlschlag kommentarlos dieselbe Form erneut — und konnte auf ACL-restriktiven Routern
> (z. B. Cudy WR3000) prinzipbedingt nie funktionieren.

### Fixed

- **Feedback beim ACL-Deploy:** Der Checklist-Schritt zeigt jetzt das Ergebnis an —
  `acl_deploy_failed` (ubus **und** SSH abgelehnt), `acl_already_current` (ACL war schon
  aktuell — Ursache liegt woanders), `acl_deploy_no_change` (geschrieben, aber Rechte nach
  Re-Check unverändert) sowie eine grüne Erfolgszeile. Vor dem Re-Check: 2 s Karenz +
  ein Login-Retry (rpcd-Neustart-Race).
- **Phantom-Zeile entfernt:** „Datei-Ausführung (Bridge FDB, ARP)" wurde nie geprobt und war
  bei JEDEM Router dauerhaft rot — dadurch war der grüne Gesamtstatus unerreichbar und die
  Deploy-Checkbox erschien immer. `file/exec` wird seit 1.15.6 zur Laufzeit nicht mehr genutzt.
- **rpcd-Session-Leck im Checklist-Schritt:** Die Wegwerf-API-Instanzen (Deploy + Re-Check)
  werden jetzt via `async_close()` geschlossen.

### Added

- **SSH-Fallback für das ACL-Deploy:** Blockiert der Router ubus `file/write` (Henne-Ei:
  das Deploy braucht genau die file-Rechte, die die ACL erst gewähren würde), wird die ACL
  per SSH mit denselben Zugangsdaten geschrieben und rpcd neu gestartet (sshpass -e —
  Passwort nie in argv). *SemVer-Anmerkung: streng genommen ein Minor-Feature; als Patch
  veröffentlicht, weil es das seit 1.15.4 beworbene Auto-Deploy erst flächendeckend
  funktionsfähig macht.*

### Changed

- `ensure_acl`/`check_and_deploy_acl` werfen bei fehlgeschlagenem, aber nötigem Deploy jetzt
  `AclDeployError` statt still `False` (Setup bleibt unberührt — `async_setup_entry` fängt
  weiterhin alle Fehler best-effort ab).

## [1.20.0] - 2026-07-03

> **HA-Kompatibilitäts-Release.** Review gegen HA-Core-Standards Stand Juli 2026
> (aktuell HA 2026.7): eine harte Deadline behoben, CI ehrlich gemacht, Übersetzungen
> vervollständigt. Keine Verhaltensänderung auf HA ≥ 2026.2.

### Fixed

- **HA-2026.8-Deadline:** `DataUpdateCoordinator` erhält `config_entry=` jetzt explizit —
  die implizite ContextVar-Übergabe wird in HA 2026.8 entfernt; ohne den Fix bräche u. a.
  der Reauth-Start aus dem Coordinator.
- **Toter Code entfernt:** Sync-Fallback `hass.http.register_static_path` im Topology-Panel
  (durch den Modul-Import von `StaticPathConfig` ohnehin unerreichbar; seit HA 2024.6 obsolet).

### Changed

- **Mindest-HA-Version ehrlich deklariert:** hacs.json-Floor von 2024.1.0 auf **2026.2.0**
  (der Code benötigte real bereits ≥ 2024.11 — Options-/Reauth-Flow crashten auf älteren Cores).
- `manifest.json`: `integration_type: "hub"` ergänzt.
- README: dynamische Versions-/Test-Badges (Badge war bei 1.15.6 eingefroren),
  explizite Mindest-HA-Angabe.

### Added

- **Deutsche Übersetzung** (`translations/de.json`, 109 Keys). Die EN-Quelle
  (strings.json/en.json) ist jetzt durchgängig englisch — Checklist-Step und einige
  Entity-Namen waren zuvor deutsch im EN-Master.
- Blueprint „Router Ausfall-Benachrichtigung": moderne Plural-Syntax
  (`triggers:`/`actions:`, `action:` statt `service:`), `source_url`, `min_version`.
- CHANGELOG: fehlender [1.19.0]-Eintrag nachgetragen (Release war ohne Changelog erschienen).

### CI

- **Release-Gate:** `release.yaml` erstellt Releases nur noch nach grünen `test`- und
  `hassfest`-Jobs.
- **Test-Matrix 3.13/3.14** (vorher 3.12/3.13): Unter Python 3.12 löste pip nur HA 2024.x
  auf, unter 3.13 maximal HA 2026.2 — HA 2026.3+ verlangt Python ≥ 3.14. Der wöchentliche
  ha-compat-Check pinnt jetzt die tatsächlich neueste HA-Version statt still gegen eine
  ältere zu testen.

### Notes / Offen

- Geplant (siehe TODO.md): Migration der SSH-Fallback-/Outage-Notifications auf das
  Repairs-System (`issue_registry`) inkl. i18n der bisher hart deutschen Meldungstexte.
- Nicht betroffen von aktuellen Deprecations (verifiziert): Device-Tracker-Änderungen
  2026.6 (`battery_level`/`location_name`), `show_advanced_options`,
  Update-Listener+Reload-Pattern.

## [1.19.0] - 2026-05-28

> **Stabilitäts-Release nach rpcd-OOM-Forensik.** Adressiert die in der 24h-Production-Diagnose
> nachgewiesene Restursache: rpcd-Session-Leck auf dem Router durch Re-Login-Churn.

### Fixed

- **rpcd-Session-Leck:** Beim Re-Login wird die vorherige ubus-Session jetzt aktiv via
  `session.destroy` zerstört, statt auf dem Router zu verwaisen (Ursache des rpcd-OOM auf
  Produktiv-Hardware).
- **Re-Login-Churn gestoppt:** ACL-geblockte ubus-Methoden werden pro Session gecacht und nicht
  mehr bei jedem Poll erneut versucht — vorher provozierte jeder Poll neue Login-Zyklen.
- **ACL-Re-Validierung:** Die rpcd-ACL wird bei jedem Start gegen den Soll-Inhalt geprüft und bei
  Drift aktualisiert (vorher nur bei Erstinstallation deployed).
- **Setup-Robustheit:** Optionaler `topology_card`-Import ist geguardet — Setup übersteht das
  Fehlen des WIP-Moduls.

### CI / Tests

- `ruff format` über die Codebase (CI-Format-Check).
- Sync-Sensor-Tests nutzen `asyncio.run` (Fix für CI auf Python 3.12+).

### Docs / Diagnostics

- v1.19-Scope-Dokument nach v1.17.9-Crash-Forensik (`docs/v1.19-scope.md`).
- 24h-Production-Baseline als JSONL (`diagnostics/prod-24h-baseline.jsonl`).

## [1.18.0] - 2026-04-29

> **Hardening-Release.** Kein garantierter Fix für die sporadischen HA-Crashes unter Last — der Beweis kommt aus der parallel laufenden 24h-Production-Diagnose. v1.18.0 schließt nachweisbare Lecks im Subprocess- und Panel-Lifecycle und liefert das Mess-Tooling, mit dem v1.19 die Restursache adressieren kann.

### Hardening — Subprocess-Lifecycle (F4)

- **Zentraler Helper `_safe_subprocess_exec`** in `api.py`. Alle 11 vormals direkten `asyncio.create_subprocess_exec`-Aufrufe wurden durch `_run_ssh` / `_run_ssh_binary` / `_run_ssh_detached` ersetzt; alle drei Helper laufen über denselben leak-freien Spawn-Pfad. Garantierte Cleanup-Sequenz `terminate → shielded wait(2s) → kill → shielded wait(2s)` auf JEDEM Exit-Pfad: success, non-zero rc, timeout, spawn-fail (`OSError`/`ValueError`), generic exception, `CancelledError` mid-flight UND `CancelledError` mid-cleanup.
- **6 vormals leak-prone Stellen** in `api.py` migriert: `get_wan_status` rx/tx-Fallback, `_set_wifi_state_ssh`, `_get_wifi_status_ssh`, `_get_network_interfaces_ssh`, `get_bridge_fdb` (binär, NUL-safe), `perform_system_update` (opkg, detached).
- **Doppel-Cancel-Härte (Release-Gate-Fix)**: beide `proc.wait()` im finally-Block sind jetzt `asyncio.shield`-gewrappt; ein Cancel während des Cleanups markiert intern `cleanup_cancelled=True`, eskaliert aber trotzdem bis SIGKILL + finalem Reap und re-raised `CancelledError` erst danach. Resultat: keine Zombies und keine Pipe-FDs mehr offen, auch unter HA-Shutdown-Druck.
- **Sentinels** für nicht-OS-Returncodes: `SUBPROCESS_RC_TIMEOUT=-1`, `SUBPROCESS_RC_FAILED_TO_SPAWN=-2`, `SUBPROCESS_RC_CANCELLED=-3`. Caller distinguieren ohne `None`-Optional-Dance.

### Hardening — Panel-Lifecycle (F3)

- **Reference-Counting** in `topology_panel.py`: jede `async_setup_entry` bumpt `_PANEL_REFCOUNT_KEY`, jede `async_unload_entry` dekrementiert. Beim Last-Unload wird die Sidebar via `async_remove_panel` entfernt und der Snapshot-View **soft-disabled** — `OpenWrtMeshSnapshotView.get()` antwortet ab dann mit `HTTP 410 Gone`, bis ein neuer Entry den Flag zurücksetzt. Akzeptierter Trade-off: der statische Frontend-Pfad bleibt registriert (HA aiohttp router ist append-only, byte-konstant, kein Leak).
- **Setup-Failure-Recovery (Release-Gate-Fix)**: pro-Stage-Flags `_PANEL_STATIC_BOUND_KEY` / `_PANEL_VIEW_BOUND_KEY` lassen einen Retry nach partialer Failure die fehlende Stage ergänzen, ohne bereits gebundene Resources doppelt zu registrieren. Master-Flag `_PANEL_REGISTERED_KEY` wird nur nach vollständigem Erfolg gesetzt; Refcount wird bei Failure rolled-back. `asyncio.Lock` (`_PANEL_SETUP_LOCK_KEY`) serialisiert concurrent Setup-Calls bei HA-Boot mit mehreren Config-Entries.
- **`async_unload_entry`** ruft jetzt zusätzlich `async_teardown_topology_panel(hass)` und `entry.runtime_data.api.async_close()` (defensive try/except, beide nicht-blockierend bei Router-Ausfall — kein RPC).

### Fixed

- **opkg-Update Quote-Bug (pre-existing, jetzt behoben).** Der Filter-Command `grep -v -E '^addon-|^luci-' | cut -d' ' -f1` enthielt Single-Quotes, die das alte naive Wrapping `nohup sh -c '<cmd>' &` zerbrochen haben — die remote-Bash hat Pipe-Tokens statt Regex-OR interpretiert. `_run_ssh_detached` quoted `remote_cmd` jetzt POSIX-konform via `shlex.quote()`. Verifiziert mit `shlex.split(remote, posix=True)` round-trip-Test.

### Added

- **F5 Aggregator-Skeleton (deaktiviert).** Method `_call_aggregator()` und Schema-Version-Validator `_parse_aggregator_response()` in `api.py`; `CONF_USE_AGGREGATOR` / `DEFAULT_USE_AGGREGATOR=False` / `AGGREGATOR_SCHEMA_VERSION="1.18.0"` / `AGGREGATOR_REMOTE_SCRIPT_PATH="/root/ha-collect.sh"` in `const.py`. `_call_aggregator()` raises `NotImplementedError` bis das Remote-Script in v1.19+ deployed wird. Aktivierung erfolgt erst nach 24h-Diagnose-Auswertung.
- **24h-Production-Sampler** `scripts/_prod_24h_sample.sh`. Read-only, pure `/proc` + `ps` + `find` (kein `lsof` nötig — funktioniert in Containern). 60s-Intervall, JSONL-Output mit RSS / VmSize / Threads / FD-Total / FD-by-Type (socket / pipe / file) / Subprocess-Count / Zombie-Count. Auswertungs-Decision-Rules im Skript-Header dokumentiert.
- **API**: neue `OpenWrtAPI.async_close()` Methode dropped Session-Token + Caches ohne RPC. Wird von `async_unload_entry` aufgerufen.

### Tests

- **484 grün** (+36 neue gegenüber v1.17.9):
  - `tests/test_subprocess_lifecycle.py` — 11 Tests inkl. Cancel-during-cleanup-Eskalation, NUL-Bytes-Round-Trip, Quote-Round-Trip via `shlex.split`.
  - `tests/test_panel_lifecycle.py` — 13 Tests inkl. Refcount-Idempotenz, Re-Arm nach Last-Unload, Setup-Failure-Rollback (sowohl static-path als auch panel-register), Retry-überspringt-bereits-gebundene-Stages.
  - `tests/test_aggregator_skeleton.py` — 11 Tests für Feature-Flag-Defaults, Schema-Version-Drift, JSON-Parse-Validation.

### Notes & Disclaimer

- **Dies ist kein Crash-Fix-Release im strengen Sinn.** Wir haben echte Lecks in 6 Subprocess-Pfaden geschlossen und das Panel-Lifecycle gehärtet, aber ob die sporadischen HA-Crashes unter Last damit verschwinden, beweist erst die parallel laufende 24h-Production-Diagnose. Falls FD-Trend nach v1.18.0 weiterhin monoton steigt, geht es in v1.19 mit dem Aggregator-Pfad (F5) weiter.
- **Backward-compatible**: keine Migrations-Schritte nötig, keine Config-Entry-Schema-Änderung, kein Entity-Bruch.
- **F5 Aggregator** ist deaktiviert (Default-Off) — nur Skeleton-Code, raises `NotImplementedError` bei Aktivierung.

## [1.17.9] - 2026-04-29

### Security

- **🔴 sshpass-Passwort wurde via Kommandozeile exponiert.** Bis v1.17.8 wurden alle SSH-Fallback-Calls in `api.py` als `sshpass -p <password> ssh ...` ausgeführt. Damit landete das Klartext-Passwort in `/proc/<pid>/cmdline` und war für jeden Prozess auf demselben System (HA-Container, WSL2, Docker-Host) via `ps aux` sichtbar. Fix: alle 12 SSH-Aufrufstellen in `api.py` auf `sshpass -e` umgestellt; das Passwort wird jetzt via `SSHPASS`-Env-Variable an den Subprocess übergeben (neue Helper `_ssh_env()` + erweitertes `_build_ssh_cmd`). Affected paths: WAN-Status, RX/TX-Bytes, hostapd-Clients, iw station-dump, WiFi-Control, UCI-Show, Network-Interfaces, Bridge-FDB, opkg-Update.
- 4 neue Regressions-Tests (`tests/test_sshpass_security_v1179.py`): Quellcode-Scan auf `-p <pw>`-Pattern, `_ssh_env()`-Helper-Verträglichkeit, `_build_ssh_cmd`-Verifikation für Password- und Key-Auth-Pfad.

### Changed

- **`manifest.json`: `requirements` ist jetzt leer.** Der Eintrag `aiohttp>=3.9.0` war redundant — `aiohttp` ist von Home Assistant als Core-Dependency immer mitgeliefert. Externer pip-Eintrag konnte den HACS-Resolver verlangsamen und theoretisch zu Versionskonflikten mit der HA-internen aiohttp-Version führen. HA-Konvention: `requirements` listet nur Libraries die HA NICHT mitbringt.

### Tests

- 448 grün (+4 neu, +3 von v1.17.8 Memory-Suite).

## [1.17.8] - 2026-04-29

### Fixed

- **Wiring-View: Medium-Mapping war semantisch invertiert.** In `WiringView.tsx` wurde `uplinkType='mesh'` (Backend `mesh_member`, unverifizierter Subnet-Fallback) als "WLAN" angezeigt und `uplinkType='repeater'` (Backend `wifi_uplink`, per STA-MAC verifiziert) als "Mesh?". Korrektes Mapping: `wired→Kabel`, `repeater→WLAN`, `mesh→Mesh?`.
- **Wiring-View: "-60 dBm"-Default täuschte echtes Signal vor.** `api.ts` setzte `backhaulSignal: number` mit `?? -60` — `mesh_member`-Edges (kein Signal-Attribut) zeigten dadurch reproduzierbar "-60 dBm" als ob es ein Messwert wäre. Neues Flag `backhaulSignalKnown` markiert echte RSSI-Werte; Wiring-Status zeigt sonst `verbunden` (WLAN) oder `vermutet · <ip>` (Mesh?).
- **Wiring-View: Default-Hostname "OpenWrt" → unkonfigurierter Router.** Frisch geflashte Router (Hostname `openwrt`/`lede`) werden jetzt als kursiv-gedimmtes "`<ip>` (unkonfiguriert)" angezeigt, statt als gleichwertige Wiring-Zeile.
- **Wiring-View: STA-Port für WLAN-Repeater.** Backend setzt `ap_port=null` bei `wifi_uplink`-Edges (kein physischer Port). WiringView zeigt jetzt `STA` für Medium=WLAN, statt leerem `—`.

### Tests

- 441 Tests grün (unverändert — Bugs liegen ausschließlich im Frontend-Adapter und der View-Komponente; Backend-Edge-Schema ist korrekt).

## [1.17.7] - 2026-04-29

### Fixed

- **Topology: AP3 wurde fälschlich als "WLAN Repeater" angezeigt, obwohl er per Kabel angeschlossen war.** Der v1.17.5 Repeater-Override in `topology_mesh._detect_inter_router_edges()` löste sich bereits aus, sobald *irgendein* `sta_interfaces`-Eintrag für einen Router vorhanden war. UCI-Fallback in `api.get_sta_interface_details()` listet aber auch deaktivierte/abgemeldete Wireless-Sections — ohne `bssid` und ohne `signal`. Solche Stale-Einträge stempelten Kabel-APs zu Repeatern. Fix: zwei Helfer `_has_active_sta_interface(data)` (verlangt `bssid`+`signal`) und `_has_wan_carrier(data)` (prüft `port_stats[wan].up`); der Override greift jetzt nur, wenn die STA-Iface aktiv assoziiert ist *und* der WAN-Port keinen Link-Carrier hat. Echte WLAN-Repeater (z. B. OpenWrt) bleiben unverändert auf `wifi_uplink`.

### Added

- **Neue Sidebar-Ansicht "Verkabelung"** — strukturierte Tabelle aller Inter-Router-Verbindungen: Quelle/Port → Ziel/Port, Medium (Kabel/WLAN/Mesh?), VLAN-Tags und Status (Speed bzw. dBm). Sortiert nach Medium (Kabel zuerst). Klick auf eine Zeile öffnet das DetailPanel des Ziel-APs.
- **Farbige VLAN-Badges in Gateway- und AP-Karten** — jede VLAN-ID hat jetzt eine konsistente Farbe (gleiche 7-Farb-Palette wie Port-Chips und Edge-Labels). VLAN 30 sieht überall identisch aus.
- **Minimap-Header mit Titel "Übersicht"** — der Mini-Map-Container wirkte ohne Beschriftung wie ein orphanes Fragment am unteren rechten Rand. Jetzt klar als Übersichtsfenster erkennbar.

### Changed

- **Aktiv/inaktiv-Kontrast der LAN-Port-Chips deutlich erhöht.** Down-Ports erhalten gestrichelten Rahmen, opacity 0.45 und keinen LED-Glow. Die VLAN-Färbung greift nur noch auf Up-Ports — der Link-Status ist damit das dominante visuelle Signal, unabhängig vom konfigurierten VLAN.
- **Shared VLAN-Color-Utility:** `VLAN_COLORS` + `vlanColor()` aus `PortStrip.tsx` extrahiert nach `utils/vlanColor.ts`. Wird jetzt von PortStrip, GatewayNode, APNode und WiringView gemeinsam genutzt — garantiert deterministische Konsistenz pro VLAN-ID.

### Tests

- `tests/test_topology_mesh.py` um 3 neue Cases ergänzt:
  - `test_repeater_override_skipped_when_wan_carrier_up` — der eigentliche AP3-Fall
  - `test_repeater_override_skipped_when_sta_inactive` — UCI-Stale-Eintrag wird ignoriert
  - `test_repeater_override_active_when_sta_assoc_and_wan_down` — Regressionsschutz für echte Repeater
- Total: 441 Tests grün (+3).

## [1.17.6] - 2026-04-29

### Fixed

- **Hotfix für v1.17.5: Browser-Cache-Bust für Topology-Panel.** `_PANEL_VERSION` in `topology_panel.py` wurde seit 9 Tagen nicht inkrementiert (steckte auf `"20260420d"`). Der `?v=…`-Query-Parameter am Bundle-URL war damit konstant — Browser luden weiter das gecachte alte Bundle und WLAN-Repeater-Badge / Port-Inline-Label aus v1.17.5 wurden nicht sichtbar. Bump auf `"20260429a"`. Wer nach Update immer noch das alte UI sieht, einmal Hard-Reload (Strg+F5) im Topology-Panel.

## [1.17.5] - 2026-04-29

### Fixed

- **Topology: WLAN-Repeater wurden fälschlich als "Kabel" angezeigt.** Method 2 (WiFi-Client-Cross-Reference) in `topology_mesh.py` scheiterte, weil die STA-MAC eines Repeater-Routers nicht im Lookup landete — `router_macs` enthielt nur LAN-MAC + AP-Mode-BSSIDs. Method 1 (DHCP-Lease) hat den Edge dann als `lan_uplink` abgefangen → Frontend mappte das auf `'wired'` → Badge "Kabel". Fix: neue Methode `OpenWrtAPI.get_sta_interface_details()` (iwinfo + UCI-Fallback) sammelt STA-Interface-MACs; `topology_mesh._detect_inter_router_edges()` schreibt sie ins `router_macs`-Lookup. Zusätzlich: Repeater-Override stuft bestehende `lan_uplink`-Edges auf `wifi_uplink` um, sobald `sta_interfaces` für den Ziel-Router vorhanden ist (deckt den Fall ab, dass das Gateway zusätzlich einen DHCP-Lease vergibt).

### Changed

- **Topology-Edges tragen jetzt Port-Info zwischen Routern.** Inter-Router-Edges (`lan_uplink`) liefern in den Attributen zusätzlich `ap_port` (`"wan"`) und `vlan_tags` (Liste von VLAN-IDs am Gateway-Port via `port_vlan_map`). Frontend zeichnet daraus inline auf der Verbindung ein Label wie `LAN3 · V30 · 1G` (Untagged) bzw. `T:10,20,30` (Trunk) plus AP-seitig `WAN`. Tooltip zeigt VLAN strukturiert (`Trunk 10, 20, 30` oder einzelne ID).
- **Neuer UplinkType `'repeater'`** — Badge "WLAN Repeater" (amber) statt "Mesh"; `'mesh'` ist jetzt explizit Subnet-Fallback ("Mesh?", unverifiziert). MobileView und EdgeTooltip wurden synchron aktualisiert.

### Added

- `OpenWrtCoordinatorData.sta_interfaces` — Liste der STA-Mode-Wireless-Interfaces (für WLAN-Repeater-Erkennung).
- 4 neue Tests in `tests/test_topology_mesh.py` (STA-MAC-Lookup, Repeater-Override, VLAN-Tag-Anreicherung, Port-Info bei Subnet-Fallback) + 1 in `test_coordinator.py` (`as_dict` exportiert `sta_interfaces`). Total: 438 Tests grün.

## [1.17.4] - 2026-04-29

### Changed

- **Sensor-Explosion zurückgefahren:** Mit dem Fix in v1.17.3 kamen plötzlich ~180 Entitäten pro Router zum Vorschein — viele davon (per-VLAN, per-Switch-Port, per-Radio-Detail, per-AP-Metrik) sind für die meisten Setups unnötig und wurden daher zu Standard-Disabled umgestellt:
  - `OpenWrtInterfaceSensor`, `OpenWrtInterfaceRateSensor`: Per-Interface RX/TX/Rate
  - `OpenWrtPortSensor`: Per-Switch-Port Status/Speed/RX/TX
  - `OpenWrtRadioSensor`: Per-Radio Signal/Noise (dBm)
  - `OpenWrtAPInterfaceSensor`: Per-AP-Interface Channel/Frequency/TX-Power/Bitrate/HW-Mode/HT-Mode/Mode/Quality/Clients
- **VLAN-Bridge-Interfaces** (`br-lan.40`, `eth0.30` etc. — alles mit `.` im Namen) werden gar nicht mehr als Sensoren angelegt. Per-VLAN-Status liefert ohnehin `gateway.vlans` als Attribut.

### Fixed

- **One-shot Migration für bestehende Installationen:** Wer von v1.17.3 oder früher migriert, hatte alle dynamischen Sensoren bereits als enabled im Registry. Beim ersten Setup nach dem Update werden diese nun automatisch via `RegistryEntryDisabler.INTEGRATION` deaktiviert (Patterns: `_iface_`, `_rate`, `_radio_`, `_ap_`, `_port_`). Idempotent — manuell wieder aktivierte Sensoren bleiben aktiviert.

## [1.17.3] - 2026-04-29

### Fixed

- **Wahrer Grund für die "verschwundenen" Entitäten** (Folge zu v1.17.1/v1.17.2): Die Diagnose über zwei Releases hinweg war falsch — es gab keine doppelten Devices. Der echte Fehler: alle Entities mit `device_info.configuration_url` lieferten `https-insecure://host:port` zurück, was HA's `_validate_configuration_url` mit `ValueError: invalid configuration_url` ablehnt. Resultat: 25+ Sensoren scheiterten beim Hinzufügen, nur die 3 Entities ohne `configuration_url` (Connectivity, WAN Connectivity, Router Status) kamen durch. Fix: neuer Helper `url_scheme_for()` in `const.py` der den internen Marker `https-insecure` für URL-Generierung auf `https` collapsed; alle 18 `configuration_url`-Konstruktionen in `sensor.py`, `switch.py`, `button.py`, `device_tracker.py`, `topology_entities.py` umgestellt.

## [1.17.2] - 2026-04-29

### Fixed

- **Doppelte Geräte im HA-Registry nach v1.17.0** (Folge-Fix zu v1.17.1): v1.17.1 stellte den korrekten Device-Identifier wieder her, aber HA verschiebt bestehende Entity↔Device-Verknüpfungen nicht automatisch — Nutzer sahen weiterhin zwei OpenWrt-Geräte (eines mit 3 Entitäten, eines mit den restlichen ~30). Beim Setup läuft jetzt automatisch eine Device-Registry-Migration: Orphan-MAC-Devices werden erkannt, ihre Entitäten auf das kanonische `entry_id`-Device umgehängt, und das Orphan-Device gelöscht. Idempotent — auf neu installierten Systemen passiert nichts.

## [1.17.1] - 2026-04-28

### Fixed

- **Entitäten verschwinden nach Update auf v1.17.0** (`device_info` Inkonsistenz): Der neue `RouterStatusSensor` und beide `binary_sensor`-Entities verwendeten als Device-Identifier `(DOMAIN, mac)` statt `(DOMAIN, entry.entry_id)` wie alle anderen Plattformen. Folge: HA legte ein zweites Device im Registry an, das nur die 3 neuen Entities trug — die ~30 alten Sensors hingen weiter am ursprünglichen Device, wirkten aber im UI als wären sie verschwunden. Fix: alle Entities verwenden jetzt einheitlich `entry.entry_id`.
- **Topology: Repeater-Backhaul-Erkennung verbessert** (`topology_mesh.py`): Inter-Router-Edges nutzen jetzt zusätzlich alle Interface-IPs (`network_interfaces`) und AP-BSSIDs (`ap_interfaces`) als Match-Kandidaten. Dadurch werden APs auch dann als WiFi-Uplink erkannt, wenn sie sich über eine sekundäre IP/MAC (z.B. STA-Backhaul) am Gateway anmelden.
- **Topology: Client-Nodes liefern `is_wifi_client`-Flag** (`topology_diagnostic.py`): Clients aus hostapd erhalten jetzt explizit `is_wifi_client: true`, damit das Frontend WLAN- vs Kabel-Anbindung sicher unterscheiden kann.
- **Topology-Panel: Falsche "Nicht registrierter Router"-Warnungen** (`useAlerts.ts`): Severity von `warning` auf `info` herabgesetzt, Patterns enger gefasst (kein generisches `/router/i` und `/gateway/i` mehr — diese matchten Smart-Home-Hubs wie *BresserGateway*). Hersteller-Match alleine löst keine Warnung mehr aus. Persistente Whitelist via `localStorage.openwrt_topology_ignored_routers` hinzugefügt.

## [1.17.0] - 2026-04-28

### Added

- **Router Connectivity Binary Sensor** (`binary_sensor.*_connectivity`): Zeigt `ON` wenn der Router erreichbar ist, `OFF` wenn nicht. Immer verfügbar — auch wenn der Router offline ist. Attribute: `last_seen`, `consecutive_failures`, `error_type`.
- **WAN Connectivity Binary Sensor** (`binary_sensor.*_wan_connectivity`): Zeigt `ON` wenn das Internet verfügbar ist, `OFF` wenn der Router erreichbar ist aber WAN down ist.
- **Router Status Sensor** (`sensor.*_router_status`): Enum-Sensor mit States `online`, `offline`, `auth_error`, `timeout`, `response_error` — zeigt den genauen Fehlertyp bei Ausfällen.
- **Persistente HA-Notification**: Nach 3 aufeinanderfolgenden fehlgeschlagenen Polls erscheint eine Warnung im HA-Notification-Center. Wird automatisch gelöscht wenn der Router wieder erreichbar ist.
- **Automation Blueprint** (`blueprints/automation/openwrt_router_outage_notify.yaml`): Fertiger Blueprint für Push-Benachrichtigungen bei Router-Ausfall. Konfigurierbar: Wartezeit, Notify-Dienst, Nachrichtentext, optionale Wiederherstellungs-Meldung.

## [1.16.2] - 2026-04-28

### Added

- **ACL automatisch einrichten**: Im Checklist-Schritt des Setups erscheint eine Checkbox "Berechtigungen automatisch einrichten", wenn ubus-Permissions fehlen. Ein Klick schreibt die rpcd-ACL-Datei direkt via ubus auf den Router und startet rpcd neu — kein SSH, kein manuelles `scp` nötig. Danach werden die Berechtigungen sofort neu geprüft und die aktualisierte Liste angezeigt.

## [1.16.1] - 2026-04-28

### Fixed

- **Login-Absturz beim Setup** (`AttributeError: _root_warning_logged`): `_root_warning_logged`, `_auth_failure_count` und `_auth_backoff_until` wurden in `api.py` nur in `reset_ssh_fallback_flag()` initialisiert, nicht in `__init__`. Jeder erste `login()`-Aufruf auf einer frischen API-Instanz schlug mit einem `AttributeError` fehl — der Setup-Wizard zeigte einen generischen Fehler ohne Hinweis auf die Ursache.
- **Bestehende Integrationen → HTTPS-Fehler nach Update** (Migration v1→v2): `DEFAULT_PROTOCOL` wurde in v1.16.0 von `"http"` auf `"https-insecure"` geändert. Alte Config-Entries ohne gespeichertes `protocol`-Feld fielen auf den neuen Default zurück und versuchten HTTPS/443 statt HTTP/80 — Verbindungsfehler beim Laden bestehender Integrationen. Fix: `async_migrate_entry` ergänzt `protocol: http` automatisch in alten Entries.

## [1.16.0] - 2026-04-28

### Fixed

- **Standard-Port 443 / HTTPS Self-Signed**: Default-Port war fälschlicherweise 80 (HTTP). Da die meisten OpenWrt-Router HTTPS auf Port 443 nutzen, ist der neue Standard 443 + HTTPS Self-Signed.
- **Login-Bug bei HTTPS**: Die Protokollauswahl wurde bisher erst *nach* dem Verbindungstest angezeigt — der Test verwendete daher immer HTTP, was bei Port 443 unweigerlich scheiterte. Protokoll ist jetzt Teil des ersten Schritts.

### Added

- **Geräte-Auswahl im Setup**: Nach der Router-Verbindung erscheinen Checkboxen für zusätzliche Geräte:
  - ☐ **Fritz!Box DSL-Modem** — DSL-Statistiken, 24h-Speedchart, Ping
  - ☐ **Managed Switch (OpenWrt)** — Port-Statistiken eines separaten Switches
- **Paket-Installationshinweise**: Wenn ubus-Berechtigungen fehlen, zeigt der Checklist-Schritt fertige `opkg`-Befehle zum Kopieren an.

## [1.15.6] - 2026-04-22

### Fixed

- **rpcd Memory Leak (kritisch)**: `file/exec` wurde aus der ACL und aus `get_bridge_fdb` entfernt — rpcd akkumulierte pro Poll-Zyklus Speicher durch großen stdout-Output vom `bridge fdb show`-Befehl (136 MB statt <5 MB). Bridge FDB wird nun via `file/read` auf `/sys/class/net/br-lan/brforward` gelesen (kein Shell-Exec nötig).
- **ACL**: `file/exec` → `file/list` ersetzt; alle Router aktualisiert

## [1.15.5] - 2026-04-22

### Fixed

- **Topology: Polling bei abgelaufener Sitzung** — bei HTTP 401 wird der Refresh-Timer gestoppt statt weiter zu pollen; stattdessen erscheint eine "Sitzung abgelaufen — Seite neu laden"-Meldung. Sobald HA ein neues `hass`-Objekt liefert, wird das Polling automatisch wiederaufgenommen.

## [1.15.4] - 2026-04-21

### Added

- **Config-Flow-Checklist**: Nach Protokollauswahl werden alle ubus-Berechtigungen geprüft (system/info, network/wireless, file/read, file/exec, hostapd/clients, iwinfo, luci-rpc, UCI). Fehlende kritische Caps → rote Warnung mit Anleitung. Fehlende optionale Caps → Info-Hinweis. Setup ist trotzdem möglich.

## [1.15.3] - 2026-04-21

### Added

- **SSH-Fallback-Erkennung**: Wenn ein Router ubus-Calls via SSH auflöst (fehlende ACL-Berechtigungen), erscheint eine persistente HA-Benachrichtigung mit Anleitung + Poll-Intervall wird auf 5 Minuten reduziert bis das Problem behoben ist
- **rpcd-ACL erweitert**: `file/exec`, `file/stat`, `rc/list`, `service/list`, `network.device/status` hinzugefügt — eliminiert SSH-Fallbacks auf korrekt konfigurierten Routern

## [1.15.2] - 2026-04-21

### Changed

- **Polling-Intervall** erhöht von 30s auf 60s — reduziert Router-Last bei mehreren Instanzen
- **Gestaffeltes Polling** — mehrere Coordinatoren verteilen sich automatisch gleichmäßig über das Intervall (0/15/30/45s Offset), keine simultanen Bursts mehr

### Added

- **Adaptives Polling** — bei CPU-Last >100% (Linux Load Average) wird das Intervall automatisch auf 120s verdoppelt; bei Rückkehr unter 80% wird 60s wiederhergestellt

### Fixed

- **CPU-Anzeige** — Wert >100% wird als "Load" statt "CPU" beschriftet und pulsierend rot hervorgehoben (Linux Load Average kann auf Single-Core-Systemen 100% überschreiten)

## [1.15.1] - 2026-04-21

### Fixed

- **Topology: Memory-Leak** — `nodeRefs` Map entfernt jetzt Einträge beim Node-Unmount statt unbegrenzt zu wachsen
- **Topology: CPU-Spike bei mehreren Routern** — `recomputeEdges` (DOM-Layout-Reflow) wird nicht mehr bei jedem Coordinator-Update ausgelöst; stabilisiert durch `dataRef` + AP-ID-Fingerprint als Dependency statt des gesamten `data`-Objekts
- **Topology: Merge-Conflict-Artefakt** — duplizierter CPU-History-Block war fälschlicherweise im `zoomToNode`-Callback eingebettet; `zoomFlyTimerRef` wird jetzt korrekt für Animations-Cleanup verwendet

## [1.13.0] - 2026-04-19

### Fixed

- **Topology: VLAN-Badges bei Offline-Router** — `network_interfaces` und `port_vlan_map` werden jetzt gecacht; bei nicht erreichbarem Router bleiben die VLAN-Badges sichtbar (gedimmt + gestrichelt + ⚠-Icon statt leer)
- **Coordinator**: `_last_known_network_interfaces` + `_last_known_port_vlan_map` als Stale-Cache; `vlans_stale: bool` Flag in `OpenWrtCoordinatorData`
- **Frontend**: `vlansStale`-Prop in `Gateway`-Typ; `vlan-badge--stale` + `vlan-stale-hint` CSS; Tooltip erklärt gecachten Zustand

## [1.12.3] - 2026-04-19

### Fixed

- **Topology: VLAN-Badges** — `OpenWrtAuthError` (ACL-Block, Code -32002) wird jetzt im SSH-Fallback von `get_network_interfaces()` korrekt abgefangen

## [1.12.2] - 2026-04-19

### Fixed

- **Topology: VLAN-Badges** — SSH-Fallback für `get_network_interfaces()` wenn ubus ACL-beschränkt ist; liest VLANs direkt per `ip -o addr show` aus

## [1.12.1] - 2026-04-19

### Fixed

- **Topology: SSID-Badges** zeigen jetzt nur noch die Anzahl (`📶 N`) statt volle Namen — Hover-Tooltip listet alle SSIDs mit Band und Kanal
- **Topology: VLAN-Badges im AP-Node** ergänzt (fehlten komplett)
- **Topology: Uplink-Typ** — WiFi-Client-Erkennung hat Vorrang vor DHCP-Erkennung; WLAN-Repeater werden korrekt als "Mesh" statt "Kabel" angezeigt

## [1.12.0] - 2026-04-19

### Added

- **Minimap** — 160×100 canvas overview (bottom-right corner of topology). Shows all nodes as coloured status dots and the current viewport as a dashed blue rectangle. Click to pan the canvas. Only visible in Topology tab.
- **Right-click context menu** on Gateway and AP nodes — items: Focus, Zoom to node, Clients, VLAN-Overlay, Alerts tab.
- **AP client expansion** — click the client-count button on any AP card to reveal an inline list of connected clients with signal bars, band, and IP.
- **Health mode** (♥ toggle) — colours every node by system health: `ok` (green) → `caution` (amber) → `warning` (orange) → `critical` (red). Scoring based on CPU load, RAM usage, and backhaul signal.
- **Status-change flash animation** — when a node transitions between online/warning/offline states a 650 ms colour-flash plays on the card. The status dot cross-fades via `transition: background-color 300ms`.
- **Layout transition** — AP columns animate out (`max-width: 0, opacity: 0`) when hidden by a filter change, and animate back in when revealed.
- **Gruppen-Modus** (group selector in toolbar) — organise APs into visual groups: by uplink type, by primary VLAN, or by online status.
- **Double-click to zoom** — double-click any node to zoom to 2× centered on that node. Double-click again (or when zoom ≥ 1.75) to reset to fit-view. Transition uses `cubic-bezier(0.4, 0, 0.2, 1)`.
- **Firmware version** — shown in hover tooltip and Inspector "Allgemein" section for Gateway and APs. Backend already computed `release.version`; now surfaced to the frontend.
- **Mini traffic & resource bars in Inspector** — compact horizontal bars for WAN downstream/upstream (Mbps), CPU%, RAM%, and client session RX/TX bytes.
- **Context actions in Inspector** — action bar at the bottom of the Inspector panel: Focus, Clients, Alerts (Gateway adds VLANs button).
- **Event timeline per device** — chronological list of status changes in the Inspector panel. Backend tracks WAN connect/disconnect, CPU ≥ 80% spike, RAM ≥ 90% spike in a ring-buffer (`deque(maxlen=30)`); events survive between polls but reset on HA restart.

### Changed

- `TopologyView`: AP render replaced with `groupAPs()` IIFE supporting flat and grouped layouts.
- `StatusBar`: added Health toggle, VLAN toggle, Group selector.
- `DetailPanel`: added `EventTimeline`, `ResourceBars`, `WanTrafficBars`, `BytesBars`, `MiniBar`, `ActionBtn` components; `DetailPanelActions` interface exported.

### Technical

- New files: `Minimap.tsx`, `ContextMenu.tsx`, `APClientList.tsx`, `useStatusFlash.ts`
- `coordinator.py`: `events` field on `OpenWrtCoordinatorData`, `_record_events()` method, `_event_history` deque, WAN/CPU/RAM state tracking
- `topology_diagnostic.py`: `events` included in router node attributes
- `types.ts`: `RouterEvent`, `firmwareVersion?` on `Gateway`/`AccessPoint`, `events?` on both

---

## [1.11.2] - 2026-04-17

### Added

- **Topology canvas dot-grid**: `.topo-scroll` background uses `radial-gradient` dot pattern (28 px spacing) — scrolls fixed, does not move with pan/zoom
- **Edge glow on hover**: CSS `drop-shadow` per edge type (`gateway-wired` / `ap-mesh` / `internet`) applied via child class — no SVG filter needed
- **Internet node pulse animation**: `internet-pulse` keyframe (3.5s ease-in-out infinite) on the internet node
- **Edge tooltip accent line**: 2px colored `border-top` per edge type in `EdgeTooltip`

### Changed

- Edge background opacity increased: wired `0.12 → 0.18`, mesh `0.10 → 0.16`
- Panel version bump: `20260416d`

### Fixed

- Removed stale `.edge-highlighted .edge-mesh-bg { drop-shadow(...blue...) }` — was applying wrong color on mesh edge hover

---

## [1.11.1] - 2026-04-16

### Fixed

- **fritz1750e frequent re-logins**: `login()` now requests a 24-hour session timeout from rpcd (`"timeout": 86400`). Previously, rpcd used its firmware default (often 30–300 s), causing a new login on nearly every poll cycle.
- **DDNS log spam on devices without DDNS**: `get_ddns_status()` now tracks per-device availability. After the first failed attempt (both `file/read` and `uci/get` paths fail), subsequent poll cycles skip DDNS entirely instead of logging `"DDNS: config unavailable"` every 30 s.
- **Defensive `ipv4-address` parsing**: Added `isinstance` guard when reading the first entry of the `ipv4-address` list from `network.interface.wan/status` — prevents `AttributeError` if the router returns an unexpected non-dict entry.

### Technical

- 30 unused imports removed across 9 files (ruff F401) — CI `ruff check` would have failed on every push
- `topology_diagnostic.py`: misplaced module-level import moved to top of file (ruff E402)
- `topology_mesh.py`: removed dead `router_ids` assignment (ruff F841)
- `__init__.py`: explicit re-export `DOMAIN as DOMAIN` for ruff F401 compliance

### Tests

- 396 passing (no regressions)

---

## [1.11.0] - 2026-04-15

### Added

- **Client Detail Panel — new fields**:
  - **IP address** now shown prominently at the top of the Gerät section
  - **Band** (2.4 GHz / 5 GHz / 6 GHz) — derived from `wifi_radios` via `topology_diagnostic.py`
  - **Verbunden seit** — connection duration from `hostapd connected_time` (e.g. "2h 34m")
  - **Lease bis** — DHCP lease expiry formatted as "22:15 (noch 3h 12m)" or "Abgelaufen"
  - **Status badge** — dot + text label (● Online / ● Warnung / ● Offline)
  - **„In HA anzeigen →"** link — navigates to the device_tracker entity in HA

- **Mobile connector line animation** — animated light-dot flowing through the vertical connector bars in MobileView

### Fixed

- **Topology dark theme not rendering on HA light theme** (critical): CSS custom properties were defined on `:root {}` which does not work when HA renders the panel in a shadow-DOM context. All variables moved to `.topo-app {}` (component root) so they cascade to all descendants regardless of outer DOM context. Literal color fallbacks added before each `var()` reference.
- **StatusDot invisible in detail panel**: `<span class="status-dot">` had no `display: inline-block` — browsers ignore `width`/`height` on inline elements. Fixed in CSS; all status rows now use the new `StatusBadge` component (dot + text).
- **SVG connection lines and animations invisible**: Caused by the same `:root` CSS variable scoping bug — strokes using `var(--blue)` resolved to `undefined`. Fixed by the `.topo-app` variable move.

### Technical

- `topology_diagnostic.py`: Added `_radio_band_map` built from `data.wifi_radios`; `band` field added to client node attributes
- `api.py`: Extracts `connected_time` from `hostapd/get_clients` `sta_data`; stored as `CLIENT_KEY_CONNECTED_SINCE`
- `api.ts`: Added `formatBand()`, `formatConnectedSince()`, `formatLeaseExpiry()` helpers; `Client` type extended with `connectedSince?` and `dhcpExpires?`
- `topology_panel.py`: Version bumped to `20260415e` for cache-busting

## [1.10.1] - 2026-04-14

### Added

- **Panel integrated into openwrt_router**: The topology panel is now part of the `openwrt_router` integration — no separate `openwrt_topology` component needed. The panel registers automatically when the first router entry is set up.
  - `topology_panel.py` — registers sidebar panel, static frontend path, and `/api/openwrt_topology/snapshot` endpoint
  - Moved `frontend/topology-panel.js` into `openwrt_router/frontend/`
  - `manifest.json` updated with `"dependencies": ["frontend", "http", "panel_custom"]`

- **Auto-ACL provisioning**: When a new router is added, the integration automatically checks for the rpcd ACL file (`/usr/share/rpcd/acl.d/ha-openwrt-router.json`). If missing, it deploys it via SSH and restarts rpcd — fixing the common "Authentication failed" error when adding AP clients that have no ACL file.
  - `acl_provisioning.py` — SSH check + deploy + rpcd restart (best-effort, graceful skip if SSH unavailable)
  - Called from `async_setup_entry()` after first coordinator refresh

- **Multi-Router Mesh Topology**: `topology_mesh.py` aggregates per-router snapshots from all configured OpenWrt entries into a single unified mesh view (1 gateway + N AP clients).
  - Automatic role detection: `gateway` (WAN uplink, non-private IP) vs `ap`
  - Inter-router edge detection via DHCP lease cross-reference, WiFi client MAC, or subnet fallback
  - Client deduplication: roaming clients (same MAC on multiple APs) appear once — strongest signal wins

- **FritzBox-style panel redesign**: Topology panel now uses card-style nodes with iOS-inspired dark palette:
  - Card nodes with band-specific border colors (gateway: blue, AP: purple, 2.4 GHz: green, 5 GHz: purple, 6 GHz: magenta)
  - Status dots (green/red/grey) per card
  - Signal quality pills for WiFi clients: `gut` (>-65 dBm) / `mittel` / `schwach` (<-75 dBm)
  - WAN badge (✓/✗) on gateway card
  - Bezier SVG connector lines with per-type styling (dashed WLAN, solid LAN, thick uplinks)
  - CSS variable palette (`--cg`, `--cr`, `--cl`, `--good`, `--fair`, `--poor`)
  - Multi-router group labels + separator lines

### Removed

- **`openwrt_topology/` component**: Entire separate component deleted. Panel functionality moved into `openwrt_router`.

### Technical

- `topology_panel.py` (NEW): Panel registration, API view, idempotent setup
- `acl_provisioning.py` (NEW): `check_and_deploy_acl()`, `_check_acl_exists()`, `_deploy_acl()`, `_ssh_exec()`
- `topology_mesh.py` (NEW): `build_mesh_snapshot()`, `_detect_router_role()`, `_detect_inter_router_edges()`, `_deduplicate_clients()`
- `topology_diagnostic.py`: `build_topology_snapshot()` gains optional `role` and `host_ip` parameters. Router node attributes now include `host_ip`, `wan_proto`, `wan_connected`. Interface labels prefer SSID+band over raw ifname.
- `coordinator.py`: `get_wifi_status()` wrapped in try/except to prevent `ConfigEntryAuthFailed` on ACL-restricted AP routers.
- `api.py`: Post-relogin `-32002` raised as `OpenWrtMethodNotFoundError` (genuine ACL block), not `OpenWrtAuthError`.

### Tests

- 353 passing (+37 new: ACL provisioning, mesh aggregation, role detection, inter-router edges, client deduplication, topology role/host_ip parameters)

---

## [1.9.3] - 2026-04-09

### Fixed

- **DHCP leases empty on OpenWrt 25** (`dhcp_leases` key): `luci-rpc/getDHCPLeases` returns `{"dhcp_leases": [...]}` on OpenWrt 25 instead of `{"leases": [...]}`. All 33 clients now have correct IPs and hostnames. Older OpenWrt versions using `"leases"` or a direct list still work.
- **rpcd -32002 treated as permanent ACL block**: Error code `-32002` from rpcd was raised as `OpenWrtMethodNotFoundError`, which bypassed the re-login retry logic in `_call()`. In practice, `-32002` can also mean a stale session token (e.g. after an rpcd restart). Changing it to `OpenWrtAuthError` triggers the existing re-login-and-retry mechanism. If the retry also returns `-32002` it's a genuine ACL restriction and propagates to the caller.
- **Topology: Router-ID empty string when MAC unavailable**: OpenWrt 25 / Cudy WR3000 v1 does not return a `mac` field in `system board`. Router-ID fell back to `""` (empty string), causing all topology edges to have `"from": ""` and breaking the panel. Now falls back to `hostname`, then to `"router"` literal.
- **Duplicate sensor entity IDs for `wan_rx` / `wan_tx`** (HA log: _"Platform openwrt_router does not generate unique IDs. ID …_wan_rx already exists"_): The static WAN byte-count sensors (`SUFFIX_WAN_RX` / `SUFFIX_WAN_TX`) and the dynamically-created `OpenWrtInterfaceSensor` for the `wan` interface produced identical `unique_id` values. Fixed by adding an `_iface_` disambiguator to the dynamic sensor: `entry_id_iface_wan_rx` / `entry_id_iface_wan_tx`.

### Technical

- `api.py`: `_get_dhcp_leases_luci_rpc()` — try `dhcp_leases` key first, fall back to `leases`, then direct list.
- `api.py`: `_raw_call()` — error code `-32002` raises `OpenWrtAuthError` (was `OpenWrtMethodNotFoundError`).
- `topology_diagnostic.py`: `build_topology_snapshot()` — router_id uses `mac or hostname or "router"` (was `mac` only with literal `"router"` fallback, which didn't handle empty-string MAC).
- `sensor.py`: `OpenWrtInterfaceSensor._attr_unique_id` — changed to `entry_id_iface_{interface}_{direction}`.

### Tests

- 316 passing (+20 new tests: Fix 3, Fix 4, Fix B coverage; new `test_topology_diagnostic.py`)

---

## [1.9.3-patch1] - 2026-04-10

### Fixed

- **Topology sensor attributes exceed HA Recorder 16 KB limit** (WARNING: _"State attributes for sensor.beispiel_gateway_network_topology exceed maximum size of 16384 bytes"_): Topology snapshots with 40+ nodes and 33+ clients regularly exceed the recorder limit. The sensor _state_ (node count / active interface count) is still recorded. Attributes are excluded via `_unrecorded_attributes = frozenset({MATCH_ALL})` — they remain available in-memory at all times and the topology panel continues to read them from the live state object.

### Technical

- `topology_entities.py`: `_TopologyEntityBase._unrecorded_attributes = frozenset({MATCH_ALL})` — excludes all topology attributes from SQLite recorder without affecting in-memory availability.

---

## [1.9.2] - 2026-04-07

### Added
- **WiFi switch client list attribute**: Each WiFi switch now exposes a `clients` attribute containing a list of all connected clients on that SSID. Each entry shows:
  - `name` — hostname (falls back to MAC if no hostname)
  - `mac` — MAC address
  - `ip` — IP address (from DHCP lease enrichment)
  - `signal_dbm` — WiFi signal strength in dBm
  - `connected_since` — ISO-8601 timestamp of when the client first appeared
  - `dhcp_expires` — Remaining DHCP lease time (e.g. `"2h 14m"`, `"45m"`, `"<1m"`, `"expired"`)
- **DHCP lease expiry tracking**: `_parse_dhcp_leases()` and `luci-rpc/getDHCPLeases` now store the `expires` Unix timestamp. Expiry is propagated to connected client dicts and displayed as remaining time in switch attributes.

### Technical
- `const.py`: Added `CLIENT_KEY_DHCP_EXPIRES = "dhcp_expires"`.
- `api.py`: DHCP lease dicts now include `"expires"` (Unix timestamp). `_enrich_clients_with_ip()` propagates `CLIENT_KEY_DHCP_EXPIRES` to client dicts.
- `switch.py`: Replaced `_count_clients_for_ssid()` with `_get_clients_for_ssid()` returning full enriched list. Added `_format_dhcp_expires()` helper (converts epoch to human-readable remaining time).

### Tests
- 296 passing (no regressions)

---

## [1.9.1] - 2026-04-06

### Fixed
- **WiFi toggle: `uci/apply` fallback komplett übersprungen**: `uci/commit` blockiert via rpcd ACL → wirft `OpenWrtAuthError` → war NICHT in der except-Klausel → `uci/apply` wurde nie versucht. Fix: `OpenWrtAuthError` zu beiden except-Klauseln hinzugefügt.
- **Connected Clients = 0 bei read-only SSH**: SSH-Fallback lief `ubus call hostapd.*/get_clients` — erfordert ubus-Socket-Zugriff, schlägt bei read-only SSH-Usern fehl. Neuer Fallback: `iw dev {iface} station dump` (Kernel nl80211, rein lesend, kein ubus nötig).

### Technical
- `api.py`: `OpenWrtAuthError` in `set_wifi_state()` except-Klauseln ergänzt (commit + apply).
- `api.py`: Neue Methode `_get_clients_via_iw_ssh()` — parst `iw station dump` Output, wird automatisch aufgerufen wenn ubus SSH-Fallback fehlschlägt.

### Tests
- 294 passing (no regressions)

---

## [1.9.0] - 2026-04-06

### Fixed
- **WiFi switch shows only `(5 GHz)` instead of `OpenWrt (5 GHz)`**: Switch names were set statically at init time when the SSID was not yet available (UCI-method routers like Cudy WR3000 on OpenWrt 25). Replaced static `_attr_name` with a dynamic `name` property that always reads the current SSID and band from coordinator data.
- **2.4 GHz switch shows no band label**: `_detect_band()` returns `"2.4g"` for 2.4 GHz radios, but `_format_band()` only mapped `"2g"`. Added `"2.4g"` as an alias so 2.4 GHz switches correctly show `OpenWrt (2.4 GHz)`.
- **WiFi toggle fails with "uci/commit access denied"**: Replaced `network.wireless/up|down` with `uci/apply` as fallback when `uci/commit` is blocked by rpcd ACL. Staged UCI changes are reverted if both primary and fallback fail.
- **Connected Clients always 0**: rpcd ACL blocks `hostapd.*/get_clients` on Cudy WR3000 / OpenWrt 25. Added SSH fallback (`_get_clients_via_ssh()`) — connects once, runs `ubus call hostapd.<iface> get_clients` per interface.
- **DHCP enrichment disabled**: `file/read /tmp/dhcp.leases` blocked by rpcd ACL. Added `luci-rpc/getDHCPLeases` as automatic fallback. DHCP enrichment now works on ACL-restricted routers.
- **Client SSID empty**: `hostapd.*/get_status` blocked by rpcd ACL. Added `luci-rpc/getWirelessDevices` as cached fallback (fetched once per poll cycle).

### Technical
- `switch.py`: Dynamic `name` property with `_format_band()` alias for `"2.4g"`.
- `api.py`: `set_wifi_state()` → `uci/apply` fallback; `get_connected_clients()` SSH fallback; `get_dhcp_leases()` → `luci-rpc` fallback; SSID via `luci-rpc/getWirelessDevices`.

### Tests
- 294 passing (no regressions)

---

## [1.8.0] - 2026-04-06

### Added
- **AP Interface Sensors**: Per-radio channel, mode, HT mode, HW mode, and connected client count sensors.
  - `sensor.<section>_channel` — active WiFi channel (e.g. 1, 36)
  - `sensor.<section>_mode` — AP mode (`ap`, `client`, `monitor`)
  - `sensor.<section>_ap_clients` — number of currently associated clients
  - `sensor.<section>_ht_mode` — HT/VHT/HE mode (e.g. HE20, HE80, VHT80)
  - `sensor.<section>_hw_mode` — hardware mode or device type (e.g. mt7986, 11ax)
  - Optional (iwinfo only): `frequency` (MHz), `tx_power` (dBm), `bitrate` (Mbps), `signal_quality` (%)
- **UCI fallback** for AP interface discovery: Routers without `iwinfo` access via rpcd (e.g. Cudy WR3000 on OpenWrt 25) now expose AP sensors via UCI wireless config. UCI section names (e.g. `default_radio0`) are used as stable entity identifiers.

### Technical
- `const.py`: Added `RADIO_KEY_CHANNEL`, `RADIO_KEY_FREQUENCY`, `RADIO_KEY_TXPOWER`, `RADIO_KEY_BITRATE`, `RADIO_KEY_HWMODE`, `RADIO_KEY_HTMODE`, `RADIO_KEY_MODE`, `RADIO_KEY_BSSID`.
- `api.py`: New `get_ap_interface_details()` method — iwinfo primary path, UCI fallback. Extends `_parse_iwinfo_info()` and `_parse_wireless_status()` with new fields.
- `coordinator.py`: Added `data.ap_interfaces` field; fetched after clients each poll.
- `sensor.py`: New `OpenWrtAPInterfaceSensor` class; `_add_dynamic_sensors()` extended to iterate `ap_interfaces`.

### Tests
- 294 passing (no regressions)

---

## [1.7.0] - 2026-04-06

### Added
- **Service Management**: Monitor and control procd/rc system services directly from Home Assistant.
  - **Service Switches** (`switch.service_<name>`): Start/stop individual services — `dnsmasq`, `dropbear`, `firewall`, `network`, `uhttpd`, `wpad`. State reflects real-time running status.
  - **Service Restart Buttons** (`button.restart_<name>`): One-click restart per service with dedicated icons.
  - Auto-discovery: Uses `rc/list` (OpenWrt 19+) with `service/list` (procd) as fallback. Only services present on the router appear as entities.
  - Feature-gated: Service entities are only created when `rc/list` or `service/list` is accessible.

### Fixed
- **Active Connections = 0**: Now reads `/proc/sys/net/netfilter/nf_conntrack_count` (fast single-int file) with `/proc/net/nf_conntrack` as fallback.
- **WiFi Switch Access Denied**: Added `network.wireless/up` (or `/down`) as fallback when `uci/commit` is blocked by rpcd ACL.
- **Connected Clients = 0** (OpenWrt 25): Fixed hostapd interface name discovery — probes `phy{N}-ap{M}` naming used since OpenWrt 21+/25, caches result to avoid repeated probing.
- **SSID via hostapd**: Uses `hostapd.*/get_status` to retrieve SSID even when `iwinfo/info` is blocked by rpcd ACL.

### Technical
- `api.py`: Added `get_services()` (rc/list → service/list fallback) and `control_service(name, action)`.
- `const.py`: Added `UBUS_RC_OBJECT`, `UBUS_RC_INIT`, `UBUS_SERVICE_OBJECT`, `DEFAULT_SERVICES`, `KEY_SERVICES`, `FEATURE_HAS_SERVICES`.
- `coordinator.py`: Added `data.services` field; fetches service status each poll when `has_services` feature detected; service probed during feature detection.
- `switch.py`: Added `OpenWrtServiceSwitch` — start/stop toggle per service with per-service icons.
- `button.py`: Added `OpenWrtServiceRestartButton` — restart per service.

### Tests
- 275 passing (no regressions from new service management code)

---

## [1.6.0] - 2026-04-06

### Added
- **Bandwidth Rate Sensors**: Dynamic `sensor.<iface>_rx_rate` / `sensor.<iface>_tx_rate` entities (bytes/s) per network interface — created alongside existing byte-total sensors. Returns `unavailable` on the first poll (two data points needed); `0` on counter wraparound/reset.
- **Traffic Charts/History**: The existing cumulative byte sensors (`state_class: TOTAL_INCREASING`) already enable HA Long-Term Statistics — add them to a Statistics card or Energy Dashboard for per-interface traffic history.

### Technical
- `coordinator.py`: Added `_prev_interface_bytes` dict and `_prev_poll_time` timestamp; injects `rx_rate`/`tx_rate` (B/s) into each interface dict on every poll after the first.
- `sensor.py`: Added `OpenWrtInterfaceRateSensor` class (`DATA_RATE`, `MEASUREMENT`, `B/s`); registered in `_add_dynamic_sensors()` alongside byte-total sensors.

### Tests
- T-R1–R4: Rate is `None` on first poll, correctly calculated on second poll, `0` on counter wraparound, sensor returns `None` before rate is available
- T-S7–S9: `OpenWrtInterfaceRateSensor` unique_id format, device_class/unit, native_value
- **275 tests passing** (was 268)

---

## [1.5.0] - 2026-04-06

### Added
- **QA Strategy Document** (`Anweisungs.md`): Comprehensive 4-level test strategy covering static checks, unit tests, HA-environment integration tests, and manual E2E checklist
- **Test Fixtures** (`tests/fixtures/`): 5 versioned JSON router state fixtures — `router_healthy`, `router_wan_down`, `router_minimal`, `router_broken`, `router_high_traffic`
- **Regression Tests** (`tests/test_regressions.py`): REG-01–REG-05 covering WAN-down interface handling, string rx_bytes robustness, connected_since cleanup, unique_id stability, duplicate entity prevention
- **CI: Ruff Lint + Format Check**: Added `ruff check` and `ruff format --check` step to GitHub Actions workflow before pytest

### Tests
- Extended `test_sensor.py`: dynamic interface sensor creation, WAN-down edge case, None rx_bytes robustness, unique_id stability, radio sensor noise guard
- Extended `test_coordinator.py`: `_client_first_seen` tracking, stability on re-poll, cleanup on disconnect, connected_since propagation, missing MAC skip
- Extended `test_device_tracker.py`: `connected_since` in `extra_state_attributes`, offline state, ISO format validation
- **268 tests passing** (was 247)

---

## [1.4.0] - 2026-04-06

### Added
- **Per-Interface Bandwidth Sensors**: Dynamic `sensor.<iface>_rx` / `sensor.<iface>_tx` entities for every network interface (wan, loopback, br-lan, etc.) using existing `network.interface/dump` data
- **Per-Client Online Time**: `connected_since` ISO timestamp attribute in device tracker entities — tracks when each WiFi client first connected (resets on HA restart)
- **Radio Signal/Noise Sensors**: Dynamic `sensor.<iface>_signal` / `sensor.<iface>_noise` entities per WiFi radio (requires iwinfo support; only created when noise data available)

### Technical
- `coordinator.py`: Added `_client_first_seen` dict tracking UTC connection timestamps per MAC
- `api.py`: Extended `_parse_iwinfo_info()` to extract noise/signal/quality/quality_max from iwinfo response
- `const.py`: Added `CLIENT_KEY_CONNECTED_SINCE`

---

## [1.3.0] - 2026-04-05

### Fixed
- **Entity ID naming**: Sensors no longer include the config entry hash in their entity IDs (e.g. `sensor.openwrt_firmware_version` instead of `sensor.openwrt_router_01knfp2yyvf5j20wwpdze0sp99_firmware`)
- **P1**: `perform_update()` — replaced non-existent `file/write` ubus call with SSH subprocess
- **P2**: `get_network_interfaces()` now reads from `network.interface/dump`; `get_active_connections()` reads `/proc/net/nf_conntrack`
- **P3**: Button entity no longer mutates coordinator data directly (race condition)
- **P4**: `configuration_url` now uses the configured protocol (HTTP/HTTPS) in all entity platforms
- **P5**: Removed unreachable dead code in `get_wan_status()`
- **P6**: Exponential backoff on repeated auth failures (3 strikes → 30 s → 300 s max)
- **P7**: SSH JSON parse calls wrapped in `try/except ValueError`
- **P8**: Logging uses `%s` pattern instead of f-strings
- **WiFi SSH fallback**: Uses direct UCI commands instead of a helper script that may not be present on all routers

### Added
- **Memory Total sensor**: Expose total RAM as a standalone sensor (`memory_total`)
- **Memory Used sensor**: Expose used RAM as a standalone sensor (`memory_used`)

---

## [1.2.0] - 2026-03-24

### Added
- **Comprehensive Test Suite**: 247 tests across 11 files covering all modules
  - API parsing, error handling, session management (63 tests)
  - Coordinator polling, feature detection, error wrapping (33 tests)
  - Config flow host validation and setup steps (25 tests)
  - All entity platforms: sensor, switch, button, device_tracker, diagnostics
  - Integration setup/unload/reload lifecycle tests
- **CI/CD Pipelines**: GitHub Actions for automated quality checks
  - `hassfest.yaml`: Home Assistant manifest validation
  - `hacs.yaml`: HACS repository validation
  - `tests.yaml`: Pytest on Python 3.12 and 3.13
- **Brand Icon**: 256x256 PNG icon for HACS store listing
- **Translations**: English translation file (`translations/en.json`)

### Fixed
- Removed non-existent `entity.py` reference from documentation

---

## [1.1.0] - 2026-03-23

### Added
- **Extended System Monitoring**: Comprehensive metrics for advanced system oversight
  - **System Information**: Platform architecture, OpenWrt version, hostname, model detection
  - **CPU Metrics**: Extended load averages - 1-minute, 5-minute, and 15-minute load as percentage
  - **Memory Details**: Separate sensors for cached, shared, and buffered memory in addition to total/free
  - **Disk Space Monitoring**: Total, used, free capacity and usage percentage for all mounted filesystems
  - **Temporary Storage (tmpfs)**: Dedicated monitoring for /tmp, /run, /dev/shm with usage metrics
  - **Network Connection Tracking**: Active network connection count via nf_conntrack integration
  - **15+ New Sensors**: All metrics exposed as individual sensors for dashboards and automations

### Technical
- Enhanced API methods with graceful fallback for unsupported features
- Improved platform architecture detection from multiple sources
- Comprehensive error handling for missing system features
- Support for systems with/without nf_conntrack module

---

## [1.0.8] - 2026-03-20

### Added
- **Update Management Feature**: Check and perform system/addon package updates
  - "Check for Updates" button: Detects available system packages and addons
  - "Perform Updates" button: Triggers package updates on the router
  - "Update Status" sensor: Shows if updates are available with package counts as attributes
  - Support for selective updates: system packages, addons, or both
  - Proper categorization of updates by type (system vs addon/LuCI packages)

---

## [1.0.7] - 2026-03-20

### Added
- **SSL/HTTPS Support**: Secure connections to OpenWrt routers
  - Config Flow with Protocol Dropdown: HTTP, HTTPS, HTTPS Self-Signed
  - Automatic port adjustment (80 for HTTP, 443 for HTTPS)
  - Self-signed certificate support for private/lab networks
  - Proper SSL context with certificate validation for production use
  - Token transmission now protected over HTTPS when enabled

---

## [1.0.6] - 2026-03-20

### Changed
- **Sensor Visibility**: Move sensors from "Diagnose" to main "Sensoren" section
  - Uptime, Memory Free, WAN IP, Firmware now appear in Sensors (not Diagnostics)
  - Better UX: All important metrics visible without expanding Diagnostics
  - Devices in Home Assistant now show sub-entities under Sensors

---

## [1.0.5] - 2026-03-20

### Changed
- **WiFi Switch Display Enhanced**: Switches now show band information and connected client count
  - Switch names now display: "Beispiel-IoT (2.4 GHz)" instead of just "Beispiel-IoT"
  - Band information (2.4 GHz, 5 GHz, 6 GHz) automatically appended
  - Connected client count visible in switch attributes: "connected_clients"
  - Better UX for managing multiple WiFi networks

---

## [1.0.4] - 2026-03-19

### Fixed
- **Sensor Display Names**: Sensors now show their actual names instead of device hostname
  - Changed `_attr_has_entity_name` from True to False in sensor.py
  - Sensors now display: "WAN Status", "CPU Load", "Memory Usage", "Connected Clients" etc.
  - Previously all sensors showed "Beispiel-gateway" (the device name)

---

## [1.0.3] - 2026-03-19

### Fixed
- **WAN RX/TX Bytes Now Show Actual Data**: Fixed issue where WAN Download/Upload sensors showed "unavailable"
  - Changed from reading `network.interface/dump` to directly reading `/sys/class/net/{interface}/statistics/`
  - Uses kernel filesystem as source of truth for interface statistics
  - Works on routers like Cudy WR3000 where stats may not be included in network interface dump
  - Example: Now shows actual 93.9 GB RX / 1.9 GB TX instead of unavailable

---

## [1.0.2] - 2026-03-19

### Fixed
- **WAN Statistics Handling**: Show "unavailable" instead of "0 B" when router doesn't provide WAN statistics
  - WAN Download and WAN Upload sensors now properly display unavailable state
  - Added debug logging to identify routers without statistics support

---

## [1.0.1] - 2026-03-19

### Fixed
- **Entity Display Names**: WiFi switch entities now display only the SSID name (e.g., "Beispiel-IoT") instead of the device prefix + SSID. This provides a cleaner, more intuitive UI experience in Home Assistant.
  - Changed `_attr_has_entity_name=False` to remove redundant device name repetition in entity display names
  - Entity IDs remain unchanged (e.g., `switch.beispiel_gateway_beispiel_iot`)

### Changed
- Improved entity naming consistency with Home Assistant best practices

---

## [1.0.0] - 2026-03-11

### Added
- Initial release: Home Assistant custom integration for OpenWrt Router management
- **WiFi Switches**: One switch per detected WiFi SSID (2.4GHz, 5GHz, Guest networks)
- **Sensors**: Uptime, WAN status, connected client count
- **Device Tracker**: Track connected WiFi clients by MAC address
- **Button**: WiFi reload/reboot control
- **Security**: SSRF, token leak, and input validation hardening
- Configuration via Home Assistant UI setup wizard
- Automatic token refresh and retry logic for JSON-RPC API
- Diagnostics with redacted sensitive data

### Architecture
- Async-only design with proper error handling
- Polling coordinator with 30-second update intervals
- ubus/rpcd JSON-RPC communication via HTTP
- Per-SSID controls with UCI configuration backend
