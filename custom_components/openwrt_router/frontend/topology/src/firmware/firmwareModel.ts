/** firmwareModel.ts — wording and small rules of the router updates. */

import { TopologyFetchError } from '../api';
import { countLabel } from '../utils/format';
import type { FirmwareRouter, FirmwareRun, FirmwareRunItem, FirmwareState, FirmwareStep } from './firmwareApi';

const BLOCKED: Record<string, string> = {
  current: 'Aktuell',
  new_series: 'Neue Hauptversion. Dieser Sprung geht nur von Hand.',
  too_old: 'Zu alt für das Update per Klick. Bitte einmal von Hand aktualisieren.',
  no_memory: 'Update vorhanden, aber nicht per Klick: Dieses Gerät hat zu wenig Arbeitsspeicher. Es geht nur von Hand.',
  not_released: 'Update vorhanden, noch nicht freigegeben',
  offline: 'Gerade nicht erreichbar',
  snapshot: 'Läuft mit einer Vorabversion, die sich nicht vergleichen lässt',
  release_candidate: 'Läuft mit einer Vorabversion, die sich nicht vergleichen lässt',
};

export const blockedText = (code: string): string => BLOCKED[code] ?? 'Version nicht geprüft';

/** What went wrong, and what to do. Codes: firmware_engine.py, firmware_shell.py. */
const REASONS: Record<string, string> = {
  not_released: 'Die Updates per Klick sind noch gesperrt.',
  trial_backup: 'Beim ersten Einsatz geht das Update nur mit Backup.',
  busy: 'Es läuft schon eine Prüfung oder ein Update.',
  router_replaced: 'Gerade wird ein Router ersetzt. Versuche es danach noch einmal.',
  no_check: 'Die Prüfung ist abgelaufen. Bitte noch einmal prüfen.',
  other_person: 'Diese Prüfung hat jemand anderes gestartet. Bitte selbst noch einmal prüfen.',
  not_updatable: 'Mindestens ein Router lässt sich gerade nicht aktualisieren.',
  order_unknown: 'Es ist nicht bekannt, welcher Router der Hauptrouter ist. Bitte einzeln aktualisieren, den Hauptrouter zuletzt.',
  unknown_router: 'Diesen Router gibt es nicht mehr.',
  not_admin: 'Das dürfen nur Administratoren.',
  core_not_running: 'Home Assistant ist noch nicht bereit. Bitte gleich noch einmal versuchen.',
  host_key_pending: 'Der SSH-Schlüssel des Routers ist noch nicht bestätigt. Das geht unter Enterprise, Konfiguration.',
  host_key: 'Der Router meldet sich mit einem anderen SSH-Schlüssel als bisher. Bitte erst klären, warum.',
  login_refused: 'Der Router hat die SSH-Anmeldung abgelehnt.',
  unreachable: 'Der Router war nicht erreichbar.',
  no_answer: 'Der Router hat nicht verständlich geantwortet.',
  not_root: 'Dafür muss Home Assistant als „root“ auf dem Router angemeldet sein.',
  no_owut: 'Auf dem Router fehlt das OpenWrt-Programm „owut“.',
  owut_failed: '„owut“ ließ sich nicht installieren.',
  owut_changes: '„owut“ würde andere Pakete auf dem Router ändern. Deshalb wurde es nicht installiert.',
  no_flash: 'Für „owut“ ist auf dem Router zu wenig Speicherplatz frei.',
  check_failed: 'OpenWrt kann für diesen Router gerade kein passendes Update bauen. Oft fehlt eines der Zusatzpakete.',
  downgrade: 'Ein Zusatzpaket wäre nach dem Update älter als jetzt.',
  no_space: 'Auf dem Router ist nicht genug Speicher frei. Ein Neustart hilft oft.',
  backup_unavailable: 'Für diesen Router ist das Backup nicht eingeschaltet. Das geht in den Optionen der Integration.',
  backup_failed: 'Das Backup ist nicht vollständig. Deshalb wurde nichts am Router geändert.',
  version_changed: 'Der Router läuft inzwischen mit einer anderen Version. Bitte neu prüfen.',
  build_failed: 'Das Update ließ sich nicht bauen oder herunterladen. Am Router wurde nichts geändert.',
  build_timeout: 'Der Bau des Updates hat zu lange gedauert. Am Router wurde nichts geändert.',
  no_image: 'Das heruntergeladene Update fehlt. Am Router wurde nichts geändert.',
  bad_image: 'Das heruntergeladene Update ist beschädigt oder passt nicht zum Gerät. Es wurde nicht eingespielt.',
  not_written: 'Der Router konnte das Update nicht vorbereiten. Es wurde nicht eingespielt.',
  install_refused: 'Der Router hat das Update abgelehnt und läuft mit der alten Version weiter.',
  old_version: 'Der Router ist neu gestartet, läuft aber noch mit der alten Version.',
  not_back: 'Der Router hat sich nach dem Update nicht zurückgemeldet. Bitte am Gerät nachsehen und nicht den Strom trennen, solange die Lampen blinken.',
  packages_missing: 'Der Router läuft mit der neuen Version, aber es fehlen Zusatzpakete.',
  not_polled: 'Der Router läuft mit der neuen Version, aber Home Assistant kann ihn noch nicht abfragen.',
  no_internet: 'Der Router läuft mit der neuen Version, aber das Internet ist noch nicht zurück.',
  repair_running: 'Auf diesem Router läuft gerade eine Selbstheilung.',
  interrupted: 'Home Assistant wurde währenddessen neu gestartet. Bitte nachsehen, ob der Router läuft.',
  stopped: 'Auf Wunsch nicht begonnen.',
  failed: 'Nicht begonnen, weil vorher etwas schiefging.',
};

export const reasonText = (code: string | null): string =>
  (code && REASONS[code]) || `Unerwarteter Fehler${code ? ` (${code})` : ''}.`;

export function skippedText(item: FirmwareRunItem): string {
  return item.reason === 'interrupted' ? 'Nicht begonnen, weil Home Assistant neu gestartet wurde.' : reasonText(item.reason);
}

export function errorText(err: unknown): string {
  if (err instanceof TopologyFetchError) {
    if (err.code && REASONS[err.code]) return REASONS[err.code];
    if (err.status === 403) return 'Router-Updates dürfen nur Administratoren sehen.';
    if (err.status === 404) return 'Die Router-Updates gibt es erst nach einem Neustart von Home Assistant.';
  }
  return 'Der Stand der Router-Updates lässt sich gerade nicht laden.';
}

const STEPS: Record<FirmwareStep, string> = {
  waiting: 'Wartet',
  checking: 'Wird geprüft',
  backup: 'Backup wird gemacht',
  building: 'Update wird gebaut und geladen',
  installing: 'Update wird eingespielt. Bitte nicht ausschalten!',
  restarting: 'Startet neu. Bitte nicht ausschalten!',
  verifying: 'Neue Version wird geprüft',
  done: 'Fertig',
  failed: 'Fehlgeschlagen',
  skipped: 'Nicht begonnen',
};

export const stepText = (step: FirmwareStep): string => STEPS[step] ?? step;

/** Steps shown as a bar; "backup" is left out of a run without one. */
const BAR: FirmwareStep[] = ['checking', 'backup', 'building', 'installing', 'restarting', 'verifying'];

export function progress(step: FirmwareStep, backup: boolean): { done: number; total: number } | null {
  const steps = BAR.filter(s => backup || s !== 'backup');
  const at = steps.indexOf(step);
  return at < 0 ? null : { done: at + 1, total: steps.length };
}

export const updatable = (state: FirmwareState): FirmwareRouter[] => state.routers.filter(r => r.blocked === null);

export const isBusy = (state: FirmwareState | null): boolean =>
  state?.check?.state === 'running' || state?.run?.state === 'running';

/** "3 von 7 Routern haben ein Update." */
export function headline(state: FirmwareState): string {
  if (state.routers.length === 0) return 'Es ist kein Router eingerichtet.';
  const open = updatable(state);
  const all = open.length + state.routers.filter(r => r.blocked === 'not_released' || r.blocked === 'no_memory').length;
  if (all === 0) {
    return state.routers.every(r => r.blocked === 'current')
      ? 'Alle Router sind aktuell.'
      : 'Gerade gibt es kein Update, das sich hier starten lässt.';
  }
  const verb = all === 1 ? 'hat' : 'haben';
  return `${all} von ${countLabel(state.routers.length, 'Router', 'Routern')} ${verb} ein Update.`;
}

/** Sign of the line in "Einfach"; null while a run shows its own, or there is nothing to say. */
export function headTone(state: FirmwareState): 'ok' | 'warn' | null {
  // a finished run has no sign of its own, and an answered check waits for the person: the routers count
  if (state.routers.length === 0 || (state.run && runHeadline(state.run).tone !== 'ok')) return null;
  if (state.routers.every(r => r.blocked === 'current')) return 'ok';
  return updatable(state).length > 0 || state.routers.some(r => r.blocked === 'not_released') ? 'warn' : null;
}

/** Rough span: 5 to 20 minutes for each router (build queue, flash, restart). */
export function durationText(count: number): string {
  if (count === 1) return 'Das dauert etwa 5 bis 20 Minuten.';
  return `Das dauert etwa ${count * 5} bis ${count * 20} Minuten, ein Router nach dem anderen.`;
}

export function runHeadline(run: FirmwareRun): { tone: 'ok' | 'warn' | 'bad'; text: string } {
  const done = run.items.filter(i => i.step === 'done').length;
  const all = countLabel(run.items.length, 'Router', 'Routern');
  switch (run.state) {
    case 'running':
      return run.stopping
        ? { tone: 'warn', text: 'Hält an, sobald es gefahrlos geht …' }
        : { tone: 'warn', text: `Update läuft: ${done} von ${all} fertig` };
    case 'done':
      return { tone: 'ok', text: run.items.length === 1 ? 'Update fertig' : `Alle ${run.items.length} Router sind aktualisiert` };
    case 'stopped':
      return { tone: 'warn', text: `Angehalten: ${done} von ${all} aktualisiert` };
    default:
      return { tone: 'bad', text: `Abgebrochen: ${done} von ${all} aktualisiert` };
  }
}
