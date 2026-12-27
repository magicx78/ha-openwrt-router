/**
 * configArchive.ts — pure logic for keeping stored versions in order:
 * describe, delete, compare two routers, encrypt archives (routes R21–R25).
 * Shared by the tab "Konfiguration" and the card in "Einfach". No React.
 */

import { ConfigApiError, num, obj, objList, parseApproval, parseChange, str } from './configLogic.ts';
import type {
  ComparedChange, ComparedSide, ConvertResult, DeletePlan, EncryptionStatus, Overview, RouterComparison, RouterSummary,
} from './configTypes';

// ── Parsers ──────────────────────────────────────────────────────────────

export function parseEncryption(raw: unknown): EncryptionStatus {
  const s = obj(raw) ?? {};
  return {
    active: s.active === true,
    damaged: s.damaged === true,
    unlocked: s.unlocked === true,
    unlockedUntil: str(s.unlocked_until),
    setupPending: s.setup_pending === true,
    keys: num(s.keys) ?? 0,
    archivesEncrypted: num(s.archives_encrypted) ?? 0,
    archivesPlain: num(s.archives_plain) ?? 0,
    archivesLocked: num(s.archives_locked) ?? 0,
    toConvert: num(s.to_convert) ?? 0,
  };
}

export function parseConvert(raw: unknown): ConvertResult {
  const s = obj(raw) ?? {};
  return {
    status: parseEncryption(raw),
    converted: num(s.converted) ?? 0,
    failed: num(s.failed) ?? 0,
    remaining: num(s.remaining) ?? 0,
  };
}

export function parseDeletePlan(raw: unknown): DeletePlan {
  const s = obj(raw) ?? {};
  return {
    approval: parseApproval(raw),
    // A missing answer warns rather than staying silent.
    lastVersion: s.last_version !== false,
    lastArchive: s.last_archive !== false,
    baseline: s.baseline === true,
  };
}

function parseSide(raw: unknown): ComparedSide {
  const s = obj(raw) ?? {};
  const routerId = str(s.router_id) ?? '';
  return {
    routerId,
    name: str(s.name) ?? routerId,
    backupId: str(s.backup_id) ?? '',
    createdAt: str(s.created_at),
    openwrtVersion: str(s.openwrt_version),
  };
}

export function parseComparison(raw: unknown): RouterComparison {
  const s = obj(raw) ?? {};
  const changes = objList(s.changes).map((c): ComparedChange => ({ ...parseChange(c), usual: c.usual === true }));
  return {
    left: parseSide(s.left),
    right: parseSide(s.right),
    truncated: s.truncated === true,
    usual: num(s.usual) ?? changes.filter(c => c.usual).length,
    notable: num(s.notable) ?? changes.filter(c => !c.usual).length,
    changes,
  };
}

// ── Delete ───────────────────────────────────────────────────────────────

/** What is lost with this version; the most serious first. */
export interface DeleteWarning { text: string; serious: boolean }

export function deleteWarnings(plan: DeletePlan): DeleteWarning[] {
  const out: DeleteWarning[] = [];
  if (plan.lastVersion) {
    out.push({ serious: true, text: 'Das ist die letzte brauchbare Sicherung dieses Routers. Danach gibt es keine mehr.' });
  } else if (plan.lastArchive) {
    out.push({ serious: true, text: 'Das ist die letzte Sicherung mit Archiv. Danach lässt sich dieser Router nicht mehr aus einer Sicherung wiederherstellen.' });
  }
  if (plan.baseline && !plan.lastVersion) {
    out.push({ serious: false, text: 'Änderungen am Router werden mit dieser Sicherung verglichen. Danach dient die nächstältere als Vergleich.' });
  }
  return out;
}

// ── Compare two routers ──────────────────────────────────────────────────

/** Routers with something to compare (option on, at least one version). */
export function comparableRouters(routers: readonly RouterSummary[]): RouterSummary[] {
  return routers.filter(r => r.enabled && r.versions > 0);
}

export interface SideTexts { left: string; right: string }

/** A whole section arrives as JSON; shown as "name: x, target: y". */
function readable(v: string | null, fallback: string): string {
  if (v === null) return fallback;
  if (!v.startsWith('{')) return v;
  try {
    const o = JSON.parse(v) as Record<string, unknown>;
    return Object.entries(o).map(([k, x]) => `${k}: ${Array.isArray(x) ? x.join(' ') : String(x)}`).join(', ') || fallback;
  } catch {
    return v;
  }
}

/** What each router has; a secret never shows a value. */
export function sideTexts(c: ComparedChange): SideTexts {
  if (c.op === 'added') return { left: 'nicht vorhanden', right: c.secret ? 'vorhanden (geheim)' : readable(c.newText, 'vorhanden') };
  if (c.op === 'removed') return { left: c.secret ? 'vorhanden (geheim)' : readable(c.oldText, 'vorhanden'), right: 'nicht vorhanden' };
  if (c.op === 'reordered') return { left: 'andere Reihenfolge', right: 'andere Reihenfolge' };
  if (c.op === 'not_comparable') return { left: 'nicht vergleichbar', right: 'nicht vergleichbar' };
  if (c.secret) return { left: 'geheim', right: 'geheim, aber anders' };
  return { left: c.oldText ?? '–', right: c.newText ?? '–' };
}

export function comparisonHeadline(c: RouterComparison): string {
  if (c.notable === 0 && c.usual === 0) return 'Beide Router sind gleich eingestellt.';
  if (c.notable === 0) return 'Keine auffälligen Unterschiede.';
  return c.notable === 1 ? '1 auffälliger Unterschied.' : `${c.notable} auffällige Unterschiede.`;
}

// ── Encryption ───────────────────────────────────────────────────────────

export const PASSPHRASE_MIN = 12;
export const PASSPHRASE_MAX = 200;

/** Same rules as config_crypto.passphrase_problem; null = usable. */
export function passphraseProblem(p: string): string | null {
  const chars = [...p];
  if (chars.length < PASSPHRASE_MIN) return `Noch ${PASSPHRASE_MIN - chars.length} Zeichen (mindestens ${PASSPHRASE_MIN}).`;
  if (chars.length > PASSPHRASE_MAX) return `Höchstens ${PASSPHRASE_MAX} Zeichen.`;
  if (new Set(chars).size < 5) return 'Zu einfach: mindestens 5 verschiedene Zeichen.';
  return null;
}

export type EncryptionMode = 'damaged' | 'off' | 'off_sealed' | 'locked' | 'open';

export function encryptionMode(s: EncryptionStatus): EncryptionMode {
  if (s.damaged) return 'damaged';
  if (!s.active) return s.archivesEncrypted > 0 ? 'off_sealed' : 'off';
  return s.unlocked ? 'open' : 'locked';
}

const archives = (n: number) => (n === 1 ? '1 Archiv' : `${n} Archive`);

/** One sentence on what is stored how. */
export function encryptionSummary(s: EncryptionStatus): string {
  const both = s.archivesEncrypted > 0 && s.archivesPlain > 0;
  if (s.archivesEncrypted + s.archivesPlain === 0) return 'Noch kein Archiv gespeichert.';
  if (both) return `${archives(s.archivesEncrypted)} verschlüsselt, ${archives(s.archivesPlain)} im Klartext.`;
  return s.archivesEncrypted > 0
    ? `${archives(s.archivesEncrypted)}, ${s.archivesEncrypted === 1 ? '' : 'alle '}verschlüsselt.`
    : `${archives(s.archivesPlain)}, im Klartext gespeichert.`;
}

/** Another batch? Stops when nothing moved, so a broken file never loops. */
export function convertAgain(r: ConvertResult): boolean {
  return r.remaining > 0 && r.converted > 0;
}

export function isArchiveLocked(error: unknown): boolean {
  return error instanceof ConfigApiError && error.code === 'archive_locked';
}

// ── Card in "Einfach" ────────────────────────────────────────────────────

export interface BackupHeadline { tone: 'ok' | 'warn' | 'bad' | 'unknown'; title: string; text: string }

export function backupHeadline(o: Overview): BackupHeadline {
  const on = o.routers.filter(r => r.enabled);
  if (on.length === 0) {
    return {
      tone: 'unknown', title: 'Sicherungen sind ausgeschaltet',
      text: 'Ein Administrator schaltet sie je Router ein: Einstellungen → Geräte & Dienste → OpenWrt Router → Konfigurieren → „Konfigurations-Backup“.',
    };
  }
  const without = on.filter(r => r.versions === 0);
  const failed = on.filter(r => r.versions > 0 && r.status === 'failed');
  const names = (list: RouterSummary[]) => list.map(r => r.name).join(', ');
  if (without.length > 0) {
    return { tone: 'bad', title: `${on.length - without.length} von ${on.length} Routern sind gesichert`, text: `Noch keine Sicherung: ${names(without)}.` };
  }
  if (failed.length > 0) {
    return { tone: 'warn', title: 'Alle Router haben eine Sicherung', text: `Der letzte Versuch ist fehlgeschlagen: ${names(failed)}.` };
  }
  const off = o.routers.length - on.length;
  return {
    tone: 'ok', title: on.length === 1 ? 'Der Router ist gesichert' : `Alle ${on.length} Router sind gesichert`,
    text: off > 0 ? `Ausgeschaltet ist die Sicherung bei ${off === 1 ? 'einem weiteren Router' : `${off} weiteren Routern`}.` : 'Es ist nichts zu tun.',
  };
}
