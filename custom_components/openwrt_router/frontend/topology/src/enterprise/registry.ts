/**
 * Enterprise sub-tab registry.
 *
 * Every Enterprise module (Configuration Manager, Security Center, Network
 * Diagnostics, WiFi Intelligence, ...) hangs exactly ONE sub-tab under the
 * "Enterprise" navigation entry by registering it here. EnterpriseView renders
 * whatever is registered; with nothing registered it shows a placeholder.
 *
 * Usage (in the module's own file, imported once for its side effect from
 * main.tsx / TopologyView.tsx):
 *
 *   import { registerEnterpriseTab } from './enterprise/registry';
 *   import { ConfigManagerView } from './components/ConfigManagerView';
 *
 *   registerEnterpriseTab({
 *     id: 'config',                 // unique, stable
 *     title: 'Konfiguration',       // tab label
 *     icon: IconSettings,           // optional, 14 px
 *     order: 10,                    // ascending; ties sorted by title
 *     component: ConfigManagerView, // rendered while the tab is active
 *     isAvailable: () => backendHasConfigApi(), // optional; false hides the tab
 *   });
 *
 * Rules: a duplicate id throws in dev builds and is ignored with a console
 * warning in production (the first registration wins). In dev, re-registering
 * an id from the SAME file (hot reload) replaces the old entry. The Enterprise
 * nav entry is shown only while hasEnterpriseTabs() is true. `isAvailable` is
 * evaluated on every render of EnterpriseView, so it must be cheap.
 */

import type React from 'react';

export interface EnterpriseTab {
  id: string;
  title: string;
  icon?: React.FC<{ size?: number; className?: string }>;
  /** Ascending sort key; equal orders fall back to the title. */
  order: number;
  component: React.ComponentType;
  /** Return false to hide the tab (e.g. backend capability missing). */
  isAvailable?: () => boolean;
}

const tabs = new Map<string, EnterpriseTab>();
/** Dev only: id -> file that registered it, so a hot reload may replace it. */
const sources = new Map<string, string | null>();

/** Dev only: URL of the file that called registerEnterpriseTab, without ?t=/line info. */
function callerFile(): string | null {
  const line = new Error().stack?.split('\n')[3] ?? '';
  const m = /((?:https?|file):\/\/[^\s)?]+|[A-Za-z]:[^\s)?]+?)(?:\?[^\s):]*)?:\d+:\d+/.exec(line);
  return m ? m[1] : null;
}

export function registerEnterpriseTab(tab: EnterpriseTab): void {
  if (tabs.has(tab.id)) {
    const src = import.meta.env.DEV ? callerFile() : null;
    if (src !== null && src === sources.get(tab.id)) {
      tabs.set(tab.id, tab); // hot reload of the same module: replace
      return;
    }
    const msg = `Enterprise tab "${tab.id}" is already registered`;
    if (import.meta.env.DEV) throw new Error(msg);
    console.warn(`${msg}; ignoring the duplicate.`);
    return;
  }
  tabs.set(tab.id, tab);
  if (import.meta.env.DEV) sources.set(tab.id, callerFile());
}

/** True when at least one tab is registered and available (drives the nav entry). */
export function hasEnterpriseTabs(): boolean {
  return getEnterpriseTabs().length > 0;
}

/** Registered tabs that are currently available, sorted by order then title. */
export function getEnterpriseTabs(): EnterpriseTab[] {
  return [...tabs.values()]
    .filter(t => (t.isAvailable ? t.isAvailable() : true))
    .sort((a, b) => a.order - b.order || a.title.localeCompare(b.title, 'de'));
}

// ── Groups (1.73.0) ──────────────────────────────────────────────────────
//
// Fifteen tabs in one row did not fit any tablet. EnterpriseView shows the
// groups first and below them only the tabs of the chosen one.

export interface EnterpriseGroup { id: string; title: string; tabs: EnterpriseTab[] }

const GROUPS: ReadonlyArray<{ id: string; title: string; tabs: readonly string[] }> = [
  { id: 'routers', title: 'Router', tabs: ['config', 'dhcp', 'firmware', 'replace', 'selfhealing', 'whatif'] },
  { id: 'wifi', title: 'WLAN und Empfang', tabs: ['wifi', 'wifitune', 'placement', 'nightrest', 'vacation', 'wifipass'] },
  { id: 'security', title: 'Sicherheit und Zugang', tabs: ['security', 'newdevices', 'openings', 'firewall', 'vpn'] },
  { id: 'insight', title: 'Diagnose und Verlauf', tabs: ['diagnostics', 'changes', 'traffic', 'timemachine', 'weekly'] },
];

/** The available tabs by group; a tab no group names is never lost. */
export function getEnterpriseGroups(): EnterpriseGroup[] {
  const all = getEnterpriseTabs();
  const named = new Set(GROUPS.flatMap(g => g.tabs));
  return [
    ...GROUPS.map(g => ({ id: g.id, title: g.title, tabs: g.tabs.flatMap(id => all.filter(t => t.id === id)) })),
    { id: 'more', title: 'Weitere', tabs: all.filter(t => !named.has(t.id)) },
  ].filter(g => g.tabs.length > 0);
}

// ── Entries from another tab (1.52.0) ────────────────────────────────────
//
// A tab may open another one and name an object to select there (the Time
// Machine's "Im Tab … öffnen"). The entry waits here until the target tab
// has read it: EnterpriseView switches to `tab`, the target tab reads its
// first state with peekEnterpriseEntry and clears it with
// clearEnterpriseEntry in an effect (StrictMode safe). A tab that knows no
// object only opens. Without an entry every tab starts exactly as before.

export interface EnterpriseEntry {
  tab: string;
  objectType: string | null;
  objectId: string | null;
  versionId: string | null;
  routerId: string | null;
  /** Opens the tab as its button does, on its first section: a jump to the topic, not to an event. */
  fresh?: true;
}

let pending: EnterpriseEntry | null = null;
const openListeners = new Set<(entry: EnterpriseEntry) => void>();

/** True when the tab is registered and available to this user now. */
export function isEnterpriseTabAvailable(id: string): boolean {
  return getEnterpriseTabs().some(t => t.id === id);
}

/** Switch EnterpriseView to `entry.tab` (false and nothing done when that tab is not available). */
export function openEnterpriseTab(entry: EnterpriseEntry): boolean {
  if (!isEnterpriseTabAvailable(entry.tab)) return false;
  pending = { ...entry };
  for (const listener of [...openListeners]) listener(pending);
  return true;
}

/** The entry waiting for `tab` (null: none; the tab starts as always). */
export function peekEnterpriseEntry(tab: string): EnterpriseEntry | null {
  return pending && pending.tab === tab ? pending : null;
}

/** The section a tab starts with: `target` when another tab sent the user here, else `usual`. */
export function entrySection<S>(tab: string, target: S, usual: S): S {
  const entry = peekEnterpriseEntry(tab);
  return entry && !entry.fresh ? target : usual;
}

/** The tab an entry waits for; EnterpriseView starts there when it was not on screen yet. */
export function pendingEnterpriseTab(): string | null {
  return pending?.tab ?? null;
}

/** The target tab has read its entry. */
export function clearEnterpriseEntry(tab: string): void {
  if (pending && pending.tab === tab) pending = null;
}

/** EnterpriseView listens here; returns the unsubscribe. */
export function onEnterpriseOpen(listener: (entry: EnterpriseEntry) => void): () => void {
  openListeners.add(listener);
  return () => { openListeners.delete(listener); };
}
