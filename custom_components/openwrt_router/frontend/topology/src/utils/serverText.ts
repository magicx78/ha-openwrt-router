/**
 * serverText.ts — sentences the backend stores in German (security_center.py, the
 * router events of coordinator.py) and the panel shows as they come. The English build
 * translates the right-hand side only (docs/panel-language.md), so its panel
 * finds the German sentence and shows the English one. Longer ones first: some
 * sentences contain a shorter one.
 */

const SERVER_TEXT: Record<string, string> = {
  'Das Gerät verbindet sich immer wieder neu. Meist ist der Empfang schlecht, oder es springt zwischen zwei Funkmodulen hin und her.': 'Das Gerät verbindet sich immer wieder neu. Meist ist der Empfang schlecht, oder es springt zwischen zwei Funkmodulen hin und her.',
  'Die Firewall hat gearbeitet und die Verbindungen blockiert. Meist sucht ein Gerät etwas, das es in seinem Netz nicht erreichen darf.': 'Die Firewall hat gearbeitet und die Verbindungen blockiert. Meist sucht ein Gerät etwas, das es in seinem Netz nicht erreichen darf.',
  'Ein Gerät fragt deutlich mehr Internetadressen ab als sonst. Meist steckt ein Update, ein Neustart oder ein Programm dahinter, das eine Adresse nicht erreicht.': 'Ein Gerät fragt deutlich mehr Internetadressen ab als sonst. Meist steckt ein Update, ein Neustart oder ein Programm dahinter, das eine Adresse nicht erreicht.',
  'Ein Gerät sucht viele Adressen, die es nicht gibt. Meist ist ein Programm falsch eingestellt oder sucht ein Gerät, das nicht mehr da ist.': 'Ein Gerät sucht viele Adressen, die es nicht gibt. Meist ist ein Programm falsch eingestellt oder sucht ein Gerät, das nicht mehr da ist.',
  'Bei diesem Gerät kamen in kurzer Zeit mehrere Auffälligkeiten zusammen. Welche das sind, steht unter „Belege“.': 'Bei diesem Gerät kamen in kurzer Zeit mehrere Auffälligkeiten zusammen. Welche das sind, steht unter „Belege“.',
  'Ein Sender, den Home Assistant nicht kennt, nutzt einen deiner WLAN-Namen. Ein eigener Zugangspunkt oder Repeater, der nicht in Home Assistant steht, ist harmlos; dann den Hinweis bestätigen.': 'Ein Sender, den Home Assistant nicht kennt, nutzt einen deiner WLAN-Namen. Ein eigener Zugangspunkt oder Repeater, der nicht in Home Assistant steht, ist harmlos; dann den Hinweis bestätigen.',
  'Obergrenze für WLAN-Hinweise erreicht: neue WLAN-Hinweise werden nicht gespeichert, bis erledigte Platz machen; 10 Plätze bleiben für Konfiguration und Geräte frei': 'Obergrenze für WLAN-Hinweise erreicht: neue WLAN-Hinweise werden nicht gespeichert, bis erledigte Platz machen; 10 Plätze bleiben für Konfiguration und Geräte frei',
  'Obergrenze für Hinweise aus WLAN, Konfiguration und Geräten erreicht: neue Hinweise dieser Quellen werden nicht gespeichert, bis erledigte Platz machen': 'Obergrenze für Hinweise aus WLAN, Konfiguration und Geräten erreicht: neue Hinweise dieser Quellen werden nicht gespeichert, bis erledigte Platz machen',
  'Wer sich hier angemeldet hat, kannte die Zugangsdaten. Warst du das nicht, ändere das Passwort des Routers und schließe den Zugang.': 'Wer sich hier angemeldet hat, kannte die Zugangsdaten. Warst du das nicht, ändere das Passwort des Routers und schließe den Zugang.',
  'Obergrenze erreicht: neue Hinweise werden nicht gespeichert, bis erledigte Hinweise Platz machen (offene und bestätigte bleiben)': 'Obergrenze erreicht: neue Hinweise werden nicht gespeichert, bis erledigte Hinweise Platz machen (offene und bestätigte bleiben)',
  'Obergrenze für Hinweise aus Logzeilen erreicht: neue Hinweise aus Logzeilen werden nicht gespeichert, bis erledigte Platz machen': 'Obergrenze für Hinweise aus Logzeilen erreicht: neue Hinweise aus Logzeilen werden nicht gespeichert, bis erledigte Platz machen',
  'Bitte prüfen, wem die Adresse gehört. Oft ist es ein gespeichertes altes Passwort, auch bei Home Assistant selbst (SSH-Zugang).': 'Bitte prüfen, wem die Adresse gehört. Oft ist es ein gespeichertes altes Passwort, auch bei Home Assistant selbst (SSH-Zugang).',
  'Kurz vorher gab es eine Konfigurationsänderung an diesem Router (zeitlicher Zusammenhang, keine belegte Ursache).': 'Kurz vorher gab es eine Konfigurationsänderung an diesem Router (zeitlicher Zusammenhang, keine belegte Ursache).',
  'Seit dem letzten Blick auf die Portfreigaben neu. Bitte prüfen, ob die Freigabe gewollt ist.': 'Seit dem letzten Blick auf die Portfreigaben neu. Bitte prüfen, ob die Freigabe gewollt ist.',
  'Traffic-Auffälligkeit (statistische Abweichung, kein Beleg für einen Angriff)': 'Traffic-Auffälligkeit (statistische Abweichung, kein Beleg für einen Angriff)',
  'Konfigurationsänderung in einem segmentierungsrelevanten Bereich (': 'Konfigurationsänderung in einem segmentierungsrelevanten Bereich (',
  'Bereits durch einen vorhandenen Netzwerk-Vorfall abgedeckt': 'Bereits durch einen vorhandenen Netzwerk-Vorfall abgedeckt',
  'Anmeldefehler eines Geräts an mehreren Zugangspunkten': 'Anmeldefehler eines Geräts an mehreren Zugangspunkten',
  'Wiederholt falsches Passwort an der Router-Verwaltung': 'Wiederholt falsches Passwort an der Router-Verwaltung',
  'Anmeldung an der Router-Verwaltung aus dem Internet': 'Anmeldung an der Router-Verwaltung aus dem Internet',
  'Anmeldefehler vieler Geräte an einem Zugangspunkt': 'Anmeldefehler vieler Geräte an einem Zugangspunkt',
  'Hinweis zur Prüfung; kein Beleg für eine Ursache.': 'Hinweis zur Prüfung; kein Beleg für eine Ursache.',
  'Gehäufte DNS-Anfragen an nicht vorhandene Namen': 'Gehäufte DNS-Anfragen an nicht vorhandene Namen',
  'Segmentierungsrelevante Konfigurationsänderung': 'Segmentierungsrelevante Konfigurationsänderung',
  'Eigener WLAN-Name von einem unbekannten Sender': 'Eigener WLAN-Name von einem unbekannten Sender',
  '). Bitte prüfen, ob die Änderung geplant war.': '). Bitte prüfen, ob die Änderung geplant war.',
  'Wiederholte WLAN-Anmeldefehler eines Geräts': 'Wiederholte WLAN-Anmeldefehler eines Geräts',
  'Ungewöhnlich viele blockierte Verbindungen': 'Ungewöhnlich viele blockierte Verbindungen',
  'Zugriffsversuche auf die Router-Verwaltung': 'Zugriffsversuche auf die Router-Verwaltung',
  'Verbindungsversuche zwischen Netzsegmenten': 'Verbindungsversuche zwischen Netzsegmenten',
  'Erneut beobachtet (Hinweis ist bestätigt)': 'Erneut beobachtet (Hinweis ist bestätigt)',
  'Auffällig viele WLAN-Verbindungsversuche': 'Auffällig viele WLAN-Verbindungsversuche',
  'Auffällig viele verschiedene DNS-Namen': 'Auffällig viele verschiedene DNS-Namen',
  'Neuer offener Zugang aus dem Internet': 'Neuer offener Zugang aus dem Internet',
  'Neues Gerät mit privater MAC-Adresse': 'Neues Gerät mit privater MAC-Adresse',
  'Gerät wechselt häufig die IP-Adresse': 'Gerät wechselt häufig die IP-Adresse',
  'Hinweis auf ungewöhnliche DNS-Namen': 'Hinweis auf ungewöhnliche DNS-Namen',
  'Gerät mit mehreren Auffälligkeiten': 'Gerät mit mehreren Auffälligkeiten',
  'Ungewöhnlich viele DNS-Anfragen': 'Ungewöhnlich viele DNS-Anfragen',
  'Konfigurationsänderung erkannt': 'Konfigurationsänderung erkannt',
  'Hinweis auf eine Port-Abfrage': 'Hinweis auf eine Port-Abfrage',
  'Gehäufte WLAN-Abmeldungen': 'Gehäufte WLAN-Abmeldungen',
  'Gerät ohne Verlaufsdaten': 'Gerät ohne Verlaufsdaten',
  'Geräteliste voll': 'Geräteliste voll',
  'Gerät bestätigt': 'Gerät bestätigt',
  'Gerät benannt': 'Gerät benannt',
  'Bestätigung zurückgenommen': 'Bestätigung zurückgenommen',
  'Neues Gerät': 'Neues Gerät',
  'WAN verbunden': 'WAN verbunden',
  'WAN getrennt': 'WAN getrennt',
  'CPU-Last erhöht': 'CPU-Last erhöht',
  'CPU-Last normalisiert': 'CPU-Last normalisiert',
  'RAM-Auslastung erhöht': 'RAM-Auslastung erhöht',
  'RAM-Auslastung normalisiert': 'RAM-Auslastung normalisiert',
};

/** A stored text in the language of the panel; joined sentences are found one by one. */
export function serverText(text: string | null): string | null {
  if (text === null) return null;
  return Object.entries(SERVER_TEXT).reduce((out, [stored, shown]) => out.split(stored).join(shown), text);
}
