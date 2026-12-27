/** configForm.ts — the visual editor of the cards (Home Assistant's own form, no YAML needed). */

import { DEFAULT_MINI_ITEMS, DEFAULT_SECTIONS, MINI_ITEMS, SECTIONS } from './cardModel';
import { GLOW } from './mapModel';
import { PANEL_TABS } from './panelView';

interface Field { name: string; selector: Record<string, unknown>; default?: unknown }

const options = (labels: Record<string, string>) => Object.entries(labels).map(([value, label]) => ({ value, label }));
/** Chips: pick, remove, drag into order. */
const ordered = (name: string, labels: Record<string, string>, standard: string[]): Field =>
  ({ name, default: standard, selector: { select: { multiple: true, reorder: true, mode: 'dropdown', options: options(labels) } } });
const choice = (name: string, labels: Record<string, string>): Field =>
  ({ name, default: Object.keys(labels)[0], selector: { select: { mode: 'dropdown', options: options(labels) } } });

const TITLE: Field = { name: 'title', selector: { text: {} } };
const VIEW = choice('view', { simple: 'Einfach', expert: 'Experte' });
const DESIGN = choice('design', { ha: 'Wie mein Dashboard', owl: 'Neon (wie das Netzwerk-Panel)' });
const ROUTERS: Field = { name: 'routers', selector: { device: { multiple: true, filter: [{ integration: 'openwrt_router' }] } } };

const LABELS: Record<string, string> = {
  title: 'Überschrift', view: 'Ansicht', design: 'Aussehen', routers: 'Nur diese Router zeigen',
  sections: 'Was soll die Karte zeigen?', items: 'Was soll die Karte zeigen?',
  show_animations: 'Bewegte Linien', show_stats: 'Zahlen unter der Karte', compact: 'Kleine Kästen',
  glow_intensity: 'Leuchten',
  tab: 'Reiter (nur „Experte“)', height: 'Höhe in Pixeln',
  rows: 'Einträge je Liste', navigation_path: 'Beim Antippen öffnen',
};
const HELP: Record<string, string> = {
  view: '„Einfach“ nutzt Alltagswörter. „Experte“ zeigt auch dBm, CPU, Anschlüsse und WAN-IP.',
  sections: 'Entfernen mit ✕, hinzufügen über das Feld, Reihenfolge durch Ziehen.',
  items: 'Entfernen mit ✕, hinzufügen über das Feld, Reihenfolge durch Ziehen.',
  glow_intensity: 'Wirkt nur im Aussehen „Neon“.',
  height: 'Leer = so hoch wie der Bildschirm. Für Bilder der ganzen Seite einen großen Wert nehmen.',
  routers: 'Leer = alle Router. Die Suche findet immer Geräte im ganzen Netzwerk.',
};
const form = (schema: Field[]) => ({
  schema,
  computeLabel: (f: Field): string => LABELS[f.name] ?? f.name,
  computeHelper: (f: Field): string | undefined => HELP[f.name],
});

export const dashboardForm = () => form([
  VIEW, ordered('sections', SECTIONS, DEFAULT_SECTIONS), TITLE, DESIGN, ROUTERS,
  { name: 'rows', default: 5, selector: { number: { min: 1, max: 20, mode: 'box' } } },
]);
/**
 * What a card starts with. Every option is spelled out: the editor shows only
 * stored values, so with an unstored list the first pick would replace all.
 */
export const stub = (schema: Field[]): Record<string, unknown> =>
  Object.fromEntries(schema.filter(f => f.default !== undefined).map(f => [f.name, f.default]));
const toggle = (name: string, on: boolean): Field => ({ name, default: on, selector: { boolean: {} } });
export const mapForm = () => form([
  VIEW, { ...DESIGN, default: 'owl' }, TITLE, ROUTERS,
  toggle('show_stats', true), toggle('compact', false), toggle('show_animations', true),
  { ...choice('glow_intensity', GLOW), default: 'normal' },
]);
export const panelForm = () => form([
  VIEW, { ...choice('tab', PANEL_TABS), default: undefined },
  { name: 'height', selector: { number: { min: 300, max: 8000, mode: 'box', unit_of_measurement: 'px' } } },
]);
export const miniForm = () => form([
  VIEW, ordered('items', MINI_ITEMS, DEFAULT_MINI_ITEMS), TITLE, DESIGN, ROUTERS,
  { name: 'navigation_path', default: '/openwrt-topology', selector: { navigation: {} } },
]);
