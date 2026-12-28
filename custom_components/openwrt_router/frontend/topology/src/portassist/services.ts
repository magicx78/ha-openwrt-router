/**
 * services.ts — what the assistant can open, in plain words, with the ports
 * each service needs. Sources of the port numbers: docs/port-openings.md.
 */

import type { EditInfo, PortPart } from './assistApi';

export interface Service {
  id: string;
  /** The tile. */
  title: string;
  hint: string;
  /** The question for the device. */
  ask: string;
  /** Default name of the access. */
  name: string;
  parts: PortPart[];
  /** Risky: the safe way is offered first and the access closes by itself unless chosen otherwise. */
  why?: string;
  /** For the address to type in at the end. */
  scheme?: 'http' | 'https';
  /** Another outside port works too, because the address can name it. */
  /** A console: nobody opens an address from outside. */
  console?: boolean;
  movable?: boolean;
  /** What else belongs to it, said at the end. */
  after?: string;
}

const both = (port: string): PortPart => ({ protocols: ['tcp', 'udp'], outside: port });
const tcp = (port: string): PortPart => ({ protocols: ['tcp'], outside: port });
const udp = (port: string): PortPart => ({ protocols: ['udp'], outside: port });

const PASSWORD_ONLY = 'Jeder im Internet kann dann die Anmeldeseite öffnen und Passwörter ausprobieren.';

const LIST: Service[] = [
  {
    id: 'home_assistant', title: 'Home Assistant', hint: 'Dein Smart Home von unterwegs bedienen', ask: 'Auf welchem Gerät läuft Home Assistant?', name: 'Home Assistant',
    parts: [tcp('8123')], scheme: 'http', movable: true,
    why: 'Wer sich dort anmelden kann, schaltet dein Zuhause.',
    after: 'Trage diese Adresse in der Home-Assistant-App als externe Adresse ein und schalte in deinem Profil die Anmeldung in zwei Schritten ein.',
  },
  {
    id: 'website', title: 'Webseite oder Nextcloud', hint: 'Eine eigene Seite oder Cloud zu Hause', ask: 'Auf welchem Gerät läuft die Webseite?', name: 'Webseite',
    parts: [tcp('443'), tcp('80')], scheme: 'https',
    after: 'Halte die Software aktuell und benutze lange Passwörter.',
  },
  {
    id: 'plex', title: 'Plex', hint: 'Filme und Musik von unterwegs', ask: 'Auf welchem Gerät läuft Plex?', name: 'Plex', parts: [tcp('32400')],
    after: 'Öffne Plex und dort „Einstellungen“ → „Fernzugriff“. Dort steht, ob es klappt.',
  },
  {
    id: 'jellyfin', title: 'Jellyfin', hint: 'Filme und Musik von unterwegs', ask: 'Auf welchem Gerät läuft Jellyfin?', name: 'Jellyfin', parts: [tcp('8096')], scheme: 'http', movable: true,
    why: `Die Verbindung ist unverschlüsselt. ${PASSWORD_ONLY}`,
  },
  {
    id: 'playstation', console: true, title: 'PlayStation', hint: 'Online spielen und sprechen ohne Störung', ask: 'Welches Gerät ist die PlayStation?', name: 'PlayStation',
    parts: [tcp('3478-3480'), udp('3478-3479')], after: 'Starte die Internetverbindung auf der PlayStation neu und mache dort den Verbindungstest.',
  },
  {
    id: 'xbox', console: true, title: 'Xbox', hint: 'Online spielen und sprechen ohne Störung', ask: 'Welches Gerät ist die Xbox?', name: 'Xbox',
    parts: [both('3074'), udp('88'), udp('500'), udp('3544'), udp('4500')], after: 'Schalte die Xbox einmal ganz aus und wieder ein. In den Netzwerkeinstellungen sollte der NAT-Typ dann „Offen“ sein.',
  },
  {
    id: 'minecraft', title: 'Minecraft (Java)', hint: 'Eigener Server für PC-Spieler', ask: 'Auf welchem Gerät läuft der Minecraft-Server?', name: 'Minecraft Java', parts: [tcp('25565')], movable: true,
    after: 'Schalte im Server die Liste der erlaubten Spieler (Whitelist) ein.',
  },
  {
    id: 'minecraft_bedrock', title: 'Minecraft (Handy, Konsole)', hint: 'Eigener Bedrock-Server', ask: 'Auf welchem Gerät läuft der Minecraft-Server?', name: 'Minecraft Bedrock', parts: [udp('19132')], movable: true,
    after: 'Schalte im Server die Liste der erlaubten Spieler (Allowlist) ein.',
  },
  {
    id: 'teamspeak', title: 'TeamSpeak', hint: 'Eigener Server zum Sprechen', ask: 'Auf welchem Gerät läuft der TeamSpeak-Server?', name: 'TeamSpeak', parts: [udp('9987'), tcp('30033')],
    after: 'Setze im Server ein Passwort.',
  },
  {
    id: 'wireguard', title: 'WireGuard auf einem Gerät', hint: 'Ein VPN, das nicht auf dem Router läuft', ask: 'Auf welchem Gerät läuft WireGuard?', name: 'WireGuard Server', parts: [udp('51820')], movable: true,
  },
  {
    id: 'nas', title: 'NAS oder Dateien', hint: 'Eigene Dateien von unterwegs', ask: 'Welches Gerät ist das NAS?', name: 'NAS', parts: [tcp('5001')], scheme: 'https', movable: true,
    why: `Dort liegen deine Dateien, und solche Geräte werden gezielt angegriffen. ${PASSWORD_ONLY}`,
  },
  {
    id: 'remote_desktop', title: 'PC fernsteuern', hint: 'Den Bildschirm von unterwegs bedienen', ask: 'Welchen PC möchtest du fernsteuern?', name: 'PC fernsteuern', parts: [both('3389')], movable: true,
    why: 'Wer das Passwort errät, bedient den PC wie du selbst. Solche Zugänge sind einer der häufigsten Wege für Erpresser.',
  },
  {
    id: 'camera', title: 'Kamera', hint: 'Das Bild von unterwegs ansehen', ask: 'Welches Gerät ist die Kamera oder der Rekorder?', name: 'Kamera', parts: [tcp('554')], movable: true,
    why: 'Kameras haben oft Schwachstellen. Fremde könnten zusehen.',
  },
  {
    id: 'ssh', title: 'Textkonsole (SSH)', hint: 'Einen Rechner per Befehl bedienen', ask: 'Welchen Rechner möchtest du bedienen?', name: 'SSH', parts: [tcp('22')], movable: true,
    why: 'Fremde probieren dort rund um die Uhr Passwörter aus. Erlaube nur die Anmeldung mit Schlüssel.',
  },
];

export const OTHER: Service = {
  id: 'other', title: 'Etwas anderes', hint: 'Du kennst die Portnummer aus der Anleitung', ask: 'Auf welchem Gerät läuft der Dienst?', name: '', parts: [],
};

/** Tiles shown before "Mehr anzeigen". */
export const FIRST_TILES = 6;

/** The list with what this Home Assistant really uses. */
export function servicesFor(info: EditInfo): Service[] {
  const { port, https } = info.home_assistant;
  return [
    ...LIST.map(s => (s.id === 'home_assistant' ? {
      ...s, parts: [tcp(String(port ?? 8123))], scheme: https ? 'https' as const : 'http' as const,
      why: https ? `${s.why} ${PASSWORD_ONLY}` : `${s.why} Bei dir läuft Home Assistant ohne https: Dein Passwort ginge lesbar durchs Internet.`,
    } : s)),
    OTHER,
  ];
}
