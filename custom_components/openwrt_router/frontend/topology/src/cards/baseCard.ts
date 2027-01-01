/** baseCard.ts — what the dashboard cards share: life cycle, search box, device and problem rows. */

import { recordFacts } from '../records/recordModel';
import type { HassLike } from '../api';
import { installBrandFonts } from '../brand/owlBrand';
import { glossaryLang, termForLabel, termText } from '../glossary/terms';
import { CONNECTION_LABEL } from '../simple/simpleModel';
import type { TopologyData } from '../types';
import { formatBytes, num } from '../utils/format';
import tokensCss from 'virtual:owl-tokens';
import {
  ago, awayDevices, configuredEntries, deviceRows, effectiveSort, isWeak, loadListChoice, routerAsDevice, routerRows,
  saveListChoice, searchDevices, signalWord, sortDevices, sortsFor,
  type CardConfig, type DeviceRow, type DeviceShow, type DeviceSort, type HassRegistries, type Level, type ProblemRow, type RouterRow,
} from './cardModel';
import { CardStore, errorText } from './cardStore';
import cardsCss from './cards.css?inline';
import { h, icon, type Child } from './dom';

export type CardHass = HassLike & HassRegistries;

const store = new CardStore();
const LEVEL_ICON: Record<Level, string> = {
  ok: 'check-circle', warn: 'alert', bad: 'alert-circle', unknown: 'help-circle-outline',
};

const SORT_LABEL: Record<DeviceSort, string> = {
  name: 'Name', recent: 'Zuletzt verbunden', router: 'Router', signal: 'Empfang',
};

export const levelIcon = (level: Level): HTMLElement => icon(LEVEL_ICON[level], level);

/** Go to a page inside Home Assistant without a reload. */
export function navigate(path: string): void {
  history.pushState(null, '', path);
  window.dispatchEvent(new CustomEvent('location-changed', { detail: { replace: false } }));
}

export abstract class BaseCard<C extends CardConfig> extends HTMLElement {
  protected config!: C;
  protected query = '';
  /** Key of the device row that is folded open. */
  protected open = '';
  /** Key of the technical term that is explained right now. */
  private term = '';
  protected hassObject: CardHass | null = null;
  /** Which devices the list shows and in which order; remembered in this browser. */
  protected choice = loadListChoice();
  private unsubscribe: (() => void) | null = null;
  private readonly root = this.attachShadow({ mode: 'open' });
  private card: HTMLElement | null = null;
  private body = h('div', { class: 'body' });
  private results = h('div', { class: 'results', 'aria-live': 'polite' });

  protected abstract parse(raw: Record<string, unknown>): C;
  protected abstract hasSearch(): boolean;
  protected abstract renderBody(data: TopologyData): Child;
  protected abstract readonly kind: string;

  setConfig(raw: Record<string, unknown>): void {
    this.config = this.parse(raw); // throws → Home Assistant shows its error card
    this.build();
    this.update();
  }

  set hass(hass: CardHass) {
    const first = this.hassObject === null;
    this.hassObject = hass;
    store.setHass(hass);
    if (first) this.update(); // the router filter needs the device registry
  }

  connectedCallback(): void {
    this.unsubscribe ??= store.subscribe(() => this.update());
    this.update();
  }

  disconnectedCallback(): void {
    this.unsubscribe?.();
    this.unsubscribe = null;
  }

  /** Last touch on the snapshot before it is shown or searched. */
  protected prepare(data: TopologyData): TopologyData { return data; }

  /** Room for the content in px; 0 while the card is not laid out. */
  protected bodyWidth(): number { return this.body.clientWidth; }

  protected get expert(): boolean { return this.config.view === 'expert'; }

  protected routers(data: TopologyData): RouterRow[] {
    return routerRows(data, configuredEntries(this.hassObject, this.config.routers));
  }

  /** The frame is built once per configuration, so typing never loses the focus. */
  private build(): void {
    const { title, design } = this.config;
    if (design === 'owl') installBrandFonts();
    const input = h('input', {
      type: 'search', placeholder: 'Name oder MAC suchen', 'aria-label': 'Gerät suchen',
      autocomplete: 'off', spellcheck: 'false',
      onInput: (e: Event) => { this.query = (e.target as HTMLInputElement).value; this.open = ''; this.renderResults(); },
      onKeydown: (e: KeyboardEvent) => {
        if (e.key !== 'Escape' || !this.query) return;
        e.stopPropagation();
        this.query = (e.target as HTMLInputElement).value = '';
        this.renderResults();
      },
    }) as HTMLInputElement;
    input.value = this.query;
    this.card = h('ha-card', { class: `${this.kind} ${design === 'owl' ? 'owl owl-scope' : ''}`.trim() },
      title && h('h1', { class: 'title' }, title),
      this.hasSearch() && h('div', { class: 'search', role: 'search' }, icon('magnify'), input),
      this.hasSearch() && this.results,
      this.body);
    this.root.replaceChildren(h('style', null, `${tokensCss}\n${cardsCss}`), this.card);
  }

  protected update(): void {
    if (!this.card || !this.isConnected) return;
    const { data, error, at } = store.state;
    const focused = (this.root.activeElement as HTMLElement | null)?.dataset.k;
    if (!data) {
      this.body.replaceChildren(h('p', { class: 'note' }, error ? errorText(error.status) : 'Router-Daten werden geladen …'));
    } else if (data.noRouters) {
      this.body.replaceChildren(h('p', { class: 'note' }, 'Noch kein Router eingerichtet oder alle Router werden gerade geladen.'));
    } else {
      const nodes = h('div', null,
        error && h('p', { class: 'note warn', role: 'status' }, icon('clock-alert-outline'), `Keine neuen Daten, Stand ${ago((Date.now() - at) / 1000)}.`),
        this.renderBody(this.prepare(data)));
      this.body.replaceChildren(...nodes.childNodes);
    }
    this.renderResults();
    if (focused) this.root.querySelector<HTMLElement>(`[data-k="${CSS.escape(focused)}"]`)?.focus({ preventScroll: true });
  }

  /** Devices that are away, with the names of the device list as soon as it is there. */
  protected away(present: DeviceRow[], needed: boolean): DeviceRow[] {
    if (needed) void store.loadKnown();
    return awayDevices(this.hassObject, present, store.known);
  }

  protected choose(change: Partial<typeof this.choice>): void {
    this.choice = { ...this.choice, ...change };
    saveListChoice(this.choice);
    this.update();
  }

  /** The rows in the chosen order, and the buttons to change it. */
  protected ordered(rows: DeviceRow[], show: DeviceShow): { rows: DeviceRow[]; sort: DeviceSort; bar: Child } {
    const sort = effectiveSort(show, this.choice.sort);
    const unknown = rows.filter(d => d.kind === 'away' && d.lastSeen === undefined).length;
    return {
      rows: sortDevices(rows, sort),
      sort,
      bar: rows.length > 1 && [
        h('div', { class: 'sorts', role: 'group', 'aria-label': 'Geräte sortieren' },
          icon('sort'),
          sortsFor(show).map(key => h('button', {
            class: `sort ${sort === key ? 'on' : ''}`, 'aria-pressed': String(sort === key), 'data-k': `sort:${key}`,
            onClick: () => this.choose({ sort: key }),
          }, key === 'recent' && show === 'offline' ? 'Zuletzt gesehen' : SORT_LABEL[key]))),
        sort === 'recent' && unknown > 0 && h('p', { class: 'hint' },
          unknown === rows.length ? 'Wann diese Geräte zuletzt da waren, ist noch nicht bekannt. Ab jetzt merkt es sich die Integration.'
            : unknown === 1 ? 'Bei 1 Gerät ist noch keine Zeit bekannt, es steht am Ende.'
            : `Bei ${unknown} Geräten ist noch keine Zeit bekannt, sie stehen am Ende.`),
      ],
    };
  }

  /** What stands at the end of a line: the time when the list is ordered by it, else the reception. */
  protected sortValue(d: DeviceRow, sort: DeviceSort): string | undefined {
    return sort === 'recent' && d.kind === 'device' && d.since !== undefined && !d.stale ? ago(d.since) : undefined;
  }

  private renderResults(): void {
    const data = store.state.data && this.prepare(store.state.data);
    const query = this.query.trim();
    if (!this.hasSearch() || !query || !data) { this.results.replaceChildren(); return; }
    // Always the whole network, also when the card shows only some routers.
    const devices = deviceRows(data);
    const found = searchDevices(
      [...routerRows(data).map(routerAsDevice), ...devices, ...this.away(devices, true)], query);
    const max = this.kind === 'mini' ? 5 : 12;
    this.results.replaceChildren(
      h('div', { class: 'hint' }, found.length === 0
        ? 'Kein Gerät gefunden. Tipp: Ein Teil des Namens oder der MAC-Adresse reicht.'
        : `${found.length} Treffer${found.length > max ? `, die ersten ${max}` : ''}`),
      ...found.slice(0, max).map(d => this.deviceRow(d, 'find')));
  }

  protected toggle(key: string): void {
    this.open = this.open === key ? '' : key;
    this.update();
  }

  /** One device: a line, folded open on tap. `list` keeps the same device apart in two lists. */
  protected deviceRow(d: DeviceRow, list: string, value?: string): HTMLElement {
    const key = `${list}:${d.id}`;
    const open = this.open === key;
    const where = d.kind === 'away' ? d.lastSeen === undefined ? 'nicht verbunden'
      : `nicht verbunden, zuletzt gesehen ${ago((Date.now() - d.lastSeen) / 1000)}`
      : d.kind === 'router' ? `Router · ${d.where}`
      : `${CONNECTION_LABEL[d.link]} · ${d.where}${this.expert && d.band ? ` · ${d.band}` : ''}`;
    return h('div', { class: `row ${d.kind} ${d.stale ? 'stale' : ''}` },
      h('button', { class: 'line', 'data-k': key, 'aria-expanded': String(open), onClick: () => this.toggle(key) },
        icon(d.kind === 'router' ? 'router-wireless' : d.kind === 'away' ? 'lan-disconnect' : d.link === 'wlan' ? 'wifi' : d.link === 'kabel' ? 'ethernet' : 'devices'),
        h('span', { class: 'main' }, h('b', null, d.name), h('small', null, where)),
        value ? h('span', { class: 'value' }, value) : this.signal(d)),
      open && this.deviceDetails(d, key));
  }

  /** One problem; a spot with routers behind it folds their rows open on tap. */
  protected problemRow(p: ProblemRow): HTMLElement {
    const main = h('span', { class: 'main' }, h('b', null, p.name), h('small', null, this.expert && p.expert ? p.expert : p.text));
    if (!p.behind?.length) return h('div', { class: 'problem' }, levelIcon(p.level), main);
    const key = `problem:${p.id}`;
    const open = this.open === key;
    return h('div', { class: 'row shared' },
      h('button', { class: 'line', 'data-k': key, 'aria-expanded': String(open), onClick: () => this.toggle(key) },
        levelIcon(p.level), main, h('span', { class: 'value' }, open ? 'Weniger' : `${p.behind.length} einzeln`)),
      open && h('div', { class: 'behind' }, p.behind.map(b => this.problemRow(b))));
  }

  private signal(d: DeviceRow): Child {
    if (d.signal === undefined) return null;
    const s = signalWord(d.signal);
    return h('span', { class: `signal ${s.level}`, title: `Empfang ${s.word} (${d.signal} dBm)` },
      this.expert ? `${d.signal} dBm` : s.word,
      h('span', { class: 'bars', 'aria-hidden': 'true' }, [1, 2, 3, 4].map(i => h('i', { class: i <= s.bars ? 'on' : '' }))));
  }

  /**
   * Label and value pairs. A technical term is a button that opens its
   * explanation below the list, with the words of the panel's glossary.
   * `where` keeps the same label apart in two lists.
   */
  protected facts(where: string, rows: Array<[string, Child]>): Child {
    const shown = rows.filter(([, v]) => v || v === 0);
    const lang = glossaryLang(this.hassObject?.language);
    const id = shown.map(([k]) => (this.term === `${where}:${k}` ? termForLabel(k) : null)).find(Boolean);
    const text = id ? termText(id, lang) : null;
    return [
      h('dl', null, shown.map(([k, v]) => {
        const key = `${where}:${k}`;
        return h('div', null,
          h('dt', null, termForLabel(k)
            ? h('button', {
              class: 'term', 'data-k': `term:${key}`, 'aria-expanded': String(this.term === key),
              onClick: () => { this.term = this.term === key ? '' : key; this.update(); },
            }, k)
            : k),
          h('dd', null, v));
      })),
      text && h('div', { class: 'explain', role: 'note' }, h('b', null, text.title), h('p', null, text.text), text.tip && h('p', null, text.tip)),
    ];
  }

  private deviceDetails(d: DeviceRow, where: string): HTMLElement {
    const facts: Array<[string, Child]> = [
      ...recordFacts(d.record),
      ['IP-Adresse', d.ip],
      ['MAC-Adresse', d.mac && h('span', { class: 'mono' }, d.mac)],
      [d.kind === 'router' ? 'Modell' : 'Hersteller', d.manufacturer],
      ['Verbunden mit', d.where && d.kind === 'device' ? d.where : null],
      ['Zuletzt gesehen', d.kind === 'away' && (d.lastSeen === undefined ? 'noch nicht bekannt' : new Date(d.lastSeen).toLocaleString(this.hassObject?.language || undefined, { dateStyle: 'short', timeStyle: 'short' }))],
      ['Verbunden', d.since !== undefined && ago(d.since)],
      ['Daten seit Verbindung', d.bytes !== undefined && formatBytes(d.bytes)],
      ['Empfang', d.signal !== undefined && `${signalWord(d.signal).word}${this.expert ? ` (${d.signal} dBm)` : ''}`],
      ['Name im Netzwerk', this.expert && d.hostname !== d.name && d.hostname],
      ['Funkband', this.expert && d.band],
      ['VLAN', this.expert && d.vlan],
    ];
    return h('div', { class: 'details' },
      isWeak(d) && h('p', null, 'Der Empfang ist schwach. Näher am Router oder mit einem zusätzlichen Access Point wird es besser.'),
      d.stale && h('p', null, 'Alte Daten: Der Router dieses Geräts antwortet gerade nicht.'),
      this.facts(where, facts),
      d.webUrl && h('a', { class: 'button', href: d.webUrl, target: '_blank', rel: 'noopener noreferrer' },
        icon('open-in-new'), 'Oberfläche des Geräts öffnen'));
  }
}

export const percent = (v: number | null | undefined): string => (v == null ? '–' : `${num(v)} %`);
