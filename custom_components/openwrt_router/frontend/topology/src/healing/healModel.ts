/** healModel.ts — the words of the Self-Healing choice. No React, no network. */

import type { Automation, Choice, DryRunRow, Outcome, Repair } from './healApi';

export const CHOICES: readonly { id: Choice; title: string; text: string }[] = [
  { id: 'watch', title: 'Nur zuschauen', text: 'Störungen werden angezeigt. An den Routern ändert sich nichts.' },
  { id: 'ask', title: 'Vorher fragen', text: 'Es gibt einen Knopf „Reparieren“. Ohne dein Ja passiert nichts.' },
  { id: 'auto', title: 'Sicheres automatisch reparieren', text: 'Was sicher ist, wird von selbst repariert. Bei allem anderen wird gefragt.' },
];

export const choiceTitle = (c: Choice | 'mixed'): string =>
  c === 'mixed' ? 'Je Router verschieden' : CHOICES.find(x => x.id === c)?.title ?? c;

/** What the automatic does and does not do, before somebody says yes to it. */
export const CONSENT_FACTS: readonly string[] = [
  'Repariert wird nur eines: ein stehen gebliebener Dienst (dnsmasq) auf einem Router, den dort niemand braucht. Er wird neu gestartet.',
  'Höchstens einmal am Tag je Router und zweimal am Tag insgesamt. Nach einem Fehlschlag ist Schluss, dann wird gefragt.',
  'Ein Neustart lässt sich nicht zurücknehmen. Jede Reparatur steht danach hier und im Protokoll.',
];
export const CONSENT_LABEL = 'Ja, solche Reparaturen dürfen ohne Rückfrage laufen.';

export const isLocked = (a: Automation, c: Choice): boolean =>
  !a.write_path_released || (c === 'auto' && !a.auto_released);

/** The controls work: an administrator with a normal login, module on. */
export const mayChoose = (a: Automation): boolean =>
  a.status === 'on' && a.viewer?.admin === true && a.viewer.session === true;

/** Why (part of) the choice cannot be used yet; null: nothing to say. */
export function lockNote(a: Automation): string | null {
  if (!a.write_path_released) {
    return 'Reparieren ist in dieser Version noch gesperrt. Bis es an echten Routern geprüft und freigegeben ist, schaut das System nur zu.';
  }
  if (a.trial) {
    const names = (a.routers ?? []).filter(r => r.released).map(r => nameOf(r.name)).join(', ');
    return `Die Auswahl gilt zuerst nur für einen überwachten Test: ${names || 'einzelne Router'}. Alle anderen Router werden weiter nur beobachtet.`;
  }
  if (!a.auto_released) return 'Automatisch reparieren ist noch gesperrt. „Vorher fragen“ geht schon.';
  return null;
}

/** This router can be repaired at all (on trial: only some can). */
export const routerOpen = (a: Automation, r: { released?: boolean }): boolean =>
  a.write_path_released && r.released !== false;

/** Why a person is asked, in one sentence each (heal_auto.REASONS). */
export const AUTO_REASON: Readonly<Record<string, string>> = {
  auto_no_repair: 'Es ist nicht belegt, was die Störung behebt.',
  auto_not_in_set: 'Diese Reparatur läuft nie automatisch.',
  auto_not_approvable: 'Die Belege reichen für eine Reparatur nicht aus.',
  auto_risk_raised: 'Das Risiko ist höher als bei einer einfachen Reparatur.',
  auto_fault_unproven: 'Es ist nicht belegt, dass der Dienst wirklich steht.',
  auto_others_depend: 'Andere Geräte oder Router brauchen diesen Dienst, oder das ist unbekannt.',
  auto_routers_unclear: 'Bei einem anderen Router ist unklar, ob er von diesem abhängt.',
  auto_dhcp_server: 'Der Router verteilt Adressen im Netz, oder das ist unbekannt.',
  auto_config_changed: 'Die Einstellungen des Routers wurden kürzlich geändert.',
  auto_maintenance: 'Der Router ist in Wartung, oder das ist unbekannt.',
  auto_manual_change: 'Jemand hat gerade von Hand etwas am Router geändert.',
  auto_several_routers: 'Mehrere Router haben gleichzeitig dieselbe Störung.',
  auto_repair_running: 'Es läuft schon eine Reparatur.',
  auto_tried_already: 'Ein automatischer Versuch für diese Störung ist schon vorbei.',
  auto_limit_router: 'Heute wurde dieser Router schon einmal automatisch repariert.',
  auto_limit_fleet: 'Heute gab es schon zwei automatische Reparaturen.',
  auto_loop_blocked: 'Der Schutz vor Wiederholungen hält die Reparatur auf.',
  auto_security_finding: 'Es gibt einen offenen Sicherheitshinweis, oder das ist unbekannt.',
  auto_check_blocked: 'Eine Prüfung vor der Reparatur ist nicht grün.',
  auto_too_young: 'Die Störung ist noch keine 10 Minuten alt.',
};
export const reasonLine = (code: string): string => AUTO_REASON[code] ?? `Unbekannter Grund (${code}).`;

/** The dry run: `released`: the automatic could really have acted. */
export const OUTCOME_LINE: Readonly<Record<Outcome, string>> = {
  would_repair: 'Hätte die Automatik repariert',
  waiting: 'Wird noch beobachtet',
  ask: 'Hier würde gefragt',
  started: 'Automatisch gestartet',
  gone: 'Von selbst verschwunden',
};
export const outcomeLine = (o: Outcome | string): string => OUTCOME_LINE[o as Outcome] ?? `Unbekannt (${o})`;

export const nameOf = (name: string | null): string => name || 'Router ohne Namen';

/** The dry run in one sentence for "Einfach"; null: no log for this viewer. */
export function dryRunLine(rows: readonly DryRunRow[] | undefined): string | null {
  if (!rows) return null;
  const done = rows.filter(r => r.outcome !== 'waiting');
  if (done.length === 0) return 'Probelauf: Bisher gab es keine Störung, die in Frage kommt.';
  const would = done.filter(r => r.outcome === 'would_repair').length;
  const all = done.length === 1 ? 'Bei 1 Störung' : `Bei ${done.length} Störungen`;
  return `Probelauf: ${all} hätte die Automatik ${would === 0 ? 'nie' : `${would}-mal`} selbst repariert.`;
}

export type Tone = 'ok' | 'warn' | 'bad' | 'unknown';

/** One finished or running repair in plain words. */
export function repairLine(r: Pick<Repair, 'state' | 'automatic'>): { tone: Tone; text: string } {
  switch (r.state) {
    case 'resolved': return { tone: 'ok', text: r.automatic ? 'Automatisch repariert und geprüft' : 'Repariert und geprüft' };
    case 'waiting_approval': return { tone: 'warn', text: 'Wartet auf dein Ja' };
    case 'detected': case 'analyzed': case 'proposed': case 'preflight': return { tone: 'unknown', text: 'Wird vor der Reparatur geprüft' };
    case 'approved': case 'executing': case 'verifying': return { tone: 'unknown', text: 'Läuft, das Ergebnis wird geprüft' };
    case 'cancelled': case 'rejected': return { tone: 'unknown', text: 'Nicht ausgeführt' };
    case 'manual_recovery_required': case 'escalated': case 'failed': case 'rollback_pending': case 'rolling_back': case 'rolled_back':
      return { tone: 'bad', text: 'Bitte selbst nachsehen: Es ist nicht belegt, dass die Reparatur geholfen hat' };
    default: return { tone: 'unknown', text: 'Zustand unbekannt' };
  }
}

/** The first line of the card. */
export function headline(a: Automation): { tone: Tone; title: string; sub: string } {
  if (a.status !== 'on') return { tone: 'unknown', title: 'Selbstheilung ist ausgeschaltet', sub: 'Sie lässt sich in den Optionen der Integration einschalten.' };
  // a repair without a proven result holds its router until an administrator releases it
  const manual = a.repairs?.find(r => repairLine(r).tone === 'bad' && a.routers?.some(x => x.router_id === r.router_id && x.held));
  if (manual) {
    return { tone: 'bad', title: `Bitte nachsehen: ${nameOf(manual.name)}`, sub: 'Es ist nicht belegt, dass die Reparatur geholfen hat. Der Router bleibt für Reparaturen gesperrt, bis die Sperre in „Experte“ aufgehoben wird.' };
  }
  if (a.counts.waiting_approval > 0) return { tone: 'warn', title: 'Eine Reparatur wartet auf dein Ja', sub: 'Ohne dein Ja passiert nichts.' };
  if (a.counts.faults > 0) {
    return {
      tone: 'warn',
      title: a.counts.faults === 1 ? 'Ein Dienst ist gestört' : `${a.counts.faults} Dienste sind gestört`,
      sub: a.write_path_released ? 'Was zu tun ist, steht unten.' : 'Das System schaut nur zu.',
    };
  }
  const running = a.repairs?.find(r => ['approved', 'executing', 'verifying'].includes(r.state));
  if (running) return { tone: 'unknown', title: `Reparatur läuft: ${nameOf(running.name)}`, sub: 'Das Ergebnis steht in etwa einer Viertelstunde hier.' };
  return { tone: 'ok', title: 'Nichts zu reparieren', sub: `Eingestellt: ${choiceTitle(a.choice)}` };
}

/** Why a request failed, without technical words. */
export function healError(err: unknown): string {
  const e = err as { status?: number | null; code?: string } | null;
  if (e?.code === 'write_path_not_released') return 'Reparieren ist noch gesperrt. Es wurde nichts geändert.';
  if (e?.code === 'token_type_not_allowed') return 'Bitte normal bei Home Assistant anmelden. Es wurde nichts geändert.';
  if (e?.status === 403) return 'Das dürfen nur Administratoren.';
  if (e?.status === 404) return 'Die Selbstheilung gibt es hier erst nach einem Neustart von Home Assistant.';
  if (e?.status === 409) return 'Das geht gerade nicht. Es wurde nichts geändert.';
  if (e?.status === 429) return 'Bitte eine halbe Minute warten und noch einmal versuchen.';
  if (e?.status === 503) return 'Die Selbstheilung startet noch oder ist ausgeschaltet.';
  return 'Keine Antwort von Home Assistant.';
}

/** States of a repair before the question and after the yes. */
export const CHECKING: readonly string[] = ['detected', 'analyzed', 'proposed', 'preflight'];
