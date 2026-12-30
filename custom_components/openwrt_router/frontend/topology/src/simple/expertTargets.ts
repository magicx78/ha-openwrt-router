/**
 * expertTargets.ts — where a line of "Einfach" is found in "Experte": the
 * button "In Experte öffnen" goes there, and the tab says what the line is
 * called in "Einfach". Every line has its entry here, or says that it has none.
 */

import type { SidebarTab } from '../components/Sidebar';
import type { Topic } from './tasks';

/** Part of a tab the jump opens right away. */
export type ExpertSection = 'stability';

export interface ExpertTarget {
  tab: SidebarTab;
  /** Tab inside "Enterprise" (id in enterprise/registry.ts). */
  module?: string;
  section?: ExpertSection;
  /** Name of the line, given where the expert tab is called differently. */
  name?: string;
}

const module = (id: string, name?: string): ExpertTarget => ({ tab: 'enterprise', module: id, name });

/** "Stabilität" in the tab "Diagnose". */
export const TROUBLE_NAME = 'Sorgenkinder';

/** null: only "Einfach" has it, there is nothing more to see. */
export const EXPERT_TARGETS: Readonly<Record<Topic, ExpertTarget | null>> = {
  newdevices: module('newdevices'),
  changes: module('changes'),
  guest: null,
  wifipass: module('wifipass', 'WLAN-Passwort ändern'),
  dhcp: module('dhcp', 'Adressen im Netz'),
  night: module('nightrest'),
  vacation: module('vacation'),
  usage: module('traffic', 'Internet-Nutzung'),
  pause: { tab: 'clients' },
  routers: { tab: 'topology' },
  replace: module('replace'),
  placement: module('placement', 'Router richtig aufstellen'),
  links: module('diagnostics', 'Verbindung der Router'),
  trouble: { tab: 'diagnose', section: 'stability', name: TROUBLE_NAME },
  choice: module('wifitune'), // a section of the tab, under its own name
  sheet: null,
  happened: module('timemachine', 'Was ist passiert?'),
  internetlog: { tab: 'alerts' },
  weekly: module('weekly'),
  security: module('security', 'Sicherheit'),
  firewall: module('firewall', 'Netze trennen (Firewall)'),
  openings: module('openings', 'Aus dem Internet erreichbar'),
  vpn: module('vpn'),
  ddns: module('vpn'),
  firmware: module('firmware', 'Router-Updates'),
  backups: module('config', 'Router-Sicherungen'),
  heal: module('selfhealing', 'Selbstheilung'),
  tune: module('wifitune'),
};

const NAMES = new Map(Object.values(EXPERT_TARGETS).flatMap(t => (t?.module && t.name ? [[t.module, t.name] as const] : [])));

/** What an Enterprise tab is called in "Einfach"; null when the name is the same or it is not there. */
export function simpleName(moduleId: string): string | null {
  return NAMES.get(moduleId) ?? null;
}
