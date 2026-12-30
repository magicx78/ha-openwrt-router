/**
 * tasks.ts — "Was möchtest du tun?": what somebody wants to do, and the line
 * of "Einfach" that already does it. A task opens that line, it never brings a
 * way of its own. "Mein Internet geht nicht" is the eighth one; it has its
 * button above (helpcheck/).
 */

/** Names of the lines in SimpleView, given as `topic` to <Fold>. */
export type Topic =
  | 'newdevices' | 'changes' | 'guest' | 'wifipass' | 'dhcp' | 'night' | 'vacation' | 'usage' | 'pause' | 'routers'
  | 'replace' | 'placement' | 'links' | 'trouble' | 'choice' | 'sheet' | 'happened' | 'internetlog' | 'weekly' | 'security'
  | 'firewall' | 'openings' | 'vpn' | 'ddns' | 'firmware' | 'backups' | 'heal' | 'tune';

export interface Task {
  id: string;
  label: string;
  /** One line is opened at once; of several the reader picks one. */
  topics: readonly Topic[];
  /** Shown above the choice of several lines. */
  text?: string;
  /** The line shows itself to administrators only. */
  admin?: true;
}

export const TASKS: readonly Task[] = [
  {
    id: 'slow', label: 'Mein WLAN ist langsam', topics: ['placement', 'choice', 'tune', 'usage'],
    text: 'Suche zuerst dein Gerät unter „Geräte“. Steht dort „Empfang schwach“, geh näher an einen Router. Ist der Empfang gut, sieh hier nach:',
  },
  { id: 'drops', label: 'Ein Gerät verliert die Verbindung', topics: ['trouble'] },
  { id: 'new', label: 'Ein neues Gerät ist im Netz', topics: ['newdevices'], admin: true },
  { id: 'guest', label: 'Besuch ins WLAN lassen', topics: ['guest'] },
  { id: 'password', label: 'WLAN-Passwort ändern', topics: ['wifipass'], admin: true },
  { id: 'update', label: 'Router aktualisieren', topics: ['firmware'], admin: true },
  { id: 'backup', label: 'Router sichern', topics: ['backups'], admin: true },
];

/** The tasks whose line is on the page now, each with the lines that are there. */
export function tasksFor(shown: ReadonlySet<string>): Task[] {
  return TASKS
    .map(t => ({ ...t, topics: t.topics.filter(topic => shown.has(topic)) }))
    .filter(t => t.topics.length > 0);
}
