/**
 * diagTargets.ts — the forms for targets, internal networks and local domains.
 *
 * A target is changed one at a time (add / confirm / remove by id): the server
 * never sends a target's host back, so the panel could not repeat the list.
 * Only the obvious is checked here; the server decides (address class, scope,
 * limits) and answers with a reason code.
 */

import { isTargetId } from './diagnosticsLogic.ts';
import type { NewTarget, Settings, SettingsUpdate } from './diagnosticsTypes';

export const MAX_TARGETS = 16;
export const MAX_SCOPE_ENTRIES = 32;
export const DEFAULT_HTTP_PATH = '/generate_204';
export const DEFAULT_PORT: Record<string, string> = { tcp: '443', http: '80', dns: '53' };

export interface TargetDraft {
  id: string;
  kind: 'tcp' | 'http' | 'dns';
  scope: 'external' | 'internal';
  host: string;
  port: string;
  gateway: boolean;
  confirmed: boolean;
}

export const EMPTY_TARGET: TargetDraft = {
  id: '', kind: 'tcp', scope: 'external', host: '', port: DEFAULT_PORT.tcp, gateway: false, confirmed: false,
};

/** Another kind brings its usual port, unless a port of one's own was typed. */
export function withKind(d: TargetDraft, kind: TargetDraft['kind']): TargetDraft {
  return { ...d, kind, port: d.port.trim() === '' || d.port === DEFAULT_PORT[d.kind] ? DEFAULT_PORT[kind] : d.port };
}

export function buildTarget(d: TargetDraft, existing: readonly string[]): { target: NewTarget | null; error: string | null } {
  const fail = (error: string) => ({ target: null, error });
  const id = d.id.trim();
  if (!isTargetId(id)) return fail('Der Name darf nur kleine Buchstaben, Ziffern, „-“ und „_“ enthalten.');
  if (existing.includes(id)) return fail('Diesen Namen gibt es schon.');
  if (existing.length >= MAX_TARGETS) return fail(`Es sind höchstens ${MAX_TARGETS} Ziele möglich.`);
  const host = d.host.trim();
  if (host === '') return fail('Bitte eine Adresse oder einen Rechnernamen eintragen.');
  const port = /^\d{1,5}$/.test(d.port.trim()) ? Number(d.port) : 0;
  if (port < 1 || port > 65535) return fail('Der Port muss eine Zahl von 1 bis 65535 sein.');
  return {
    target: { id, kind: d.kind, scope: d.scope, host, port, confirmed: d.confirmed, ...(d.gateway ? { stage: 'gateway' } : {}) },
    error: null,
  };
}

export interface ScopeDraft {
  networks: string;
  domains: string;
  dnsName: string;
  httpPath: string;
}

/** One entry per line; commas and spaces also separate. */
export function splitList(text: string): string[] {
  return [...new Set(text.split(/[\s,;]+/).filter(Boolean))];
}

export function scopeDraft(s: Settings): ScopeDraft {
  return {
    networks: (s.internalNetworks ?? []).join('\n'),
    domains: (s.localDomains ?? []).join('\n'),
    dnsName: s.dnsQueryName ?? '',
    httpPath: s.httpPath ?? '',
  };
}

const same = (a: readonly string[], b: readonly string[]) => a.length === b.length && a.every((x, i) => x === b[i]);

/** Only what changed. */
export function buildScopeUpdate(s: Settings, d: ScopeDraft): { update: SettingsUpdate; error: string | null } {
  const update: SettingsUpdate = {};
  const networks = splitList(d.networks);
  const domains = splitList(d.domains);
  if (networks.length > MAX_SCOPE_ENTRIES || domains.length > MAX_SCOPE_ENTRIES) {
    return { update: {}, error: `Es sind höchstens ${MAX_SCOPE_ENTRIES} Einträge je Liste möglich.` };
  }
  if (!same(networks, s.internalNetworks ?? [])) update.internal_networks = networks;
  if (!same(domains, s.localDomains ?? [])) update.local_domains = domains;
  const name = d.dnsName.trim();
  if (name !== (s.dnsQueryName ?? '')) update.dns_query_name = name === '' ? null : name;
  const path = d.httpPath.trim() || DEFAULT_HTTP_PATH;
  if (path !== s.httpPath) update.http_path = path;
  return { update, error: null };
}
