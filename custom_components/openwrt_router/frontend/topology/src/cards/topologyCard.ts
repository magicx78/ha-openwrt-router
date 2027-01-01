/** topologyCard.ts — the network as a map: who hangs on whom, by cable or Wi-Fi. */

import type { TopologyData } from '../types';
import { countLabel, formatBitRate, formatBytes, num } from '../utils/format';
import { BaseCard, levelIcon, navigate } from './baseCard';
import {
  configuredEntries, deviceRows, foldedProblemRows, internetState, problemRows, sortDevices, topDevices,
  type DeviceRow, type DeviceShow, type Level, type ProblemRow,
} from './cardModel';
import { mapForm, stub } from './configForm';
import { h, icon, s, type Child } from './dom';
import { buildTree, layoutMap, parseMapConfig, pathTo, withLabels, type Box, type Line, type MapConfig, type MapNode } from './mapModel';

type Tab = 'map' | 'devices' | 'problems';
const GLOW = { low: 0.4, normal: 1, high: 1.8 } as const;
const FIRST = 10;
const SHOW: Array<[DeviceShow, string]> = [['online', 'Online'], ['offline', 'Offline'], ['all', 'Alle']];

const STATUS: Record<MapNode['status'], string> = {
  online: 'läuft', warning: 'läuft mit Einschränkung', offline: 'antwortet nicht', unknown: 'unbekannt',
};

export class TopologyCard extends BaseCard<MapConfig> {
  protected readonly kind = 'map';
  private tab: Tab = 'map';
  private picked = '';
  private all = false;
  private width = 0;
  private resize: ResizeObserver | null = null;
  static getConfigForm = mapForm;
  static getStubConfig = () => stub(mapForm().schema);
  protected parse = parseMapConfig;
  protected hasSearch(): boolean { return true; }
  getCardSize(): number { return this.config.compact ? 8 : 12; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: 'auto' }; }

  connectedCallback(): void {
    super.connectedCallback();
    this.resize ??= new ResizeObserver(() => {
      if (Math.round(this.bodyWidth()) !== this.width) this.update();
    });
    this.resize.observe(this);
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    this.resize?.disconnect();
  }

  protected prepare(data: TopologyData): TopologyData {
    return withLabels(data, this.config.labels, this.hassObject);
  }

  protected renderBody(data: TopologyData): Child {
    const devices = deviceRows(data);
    const problems = problemRows(data);
    const tab = (key: Tab, label: string): HTMLElement => h('button', {
      class: `chip ${this.tab === key ? 'on' : ''}`, 'aria-pressed': String(this.tab === key), 'data-k': `tab:${key}`,
      onClick: () => { this.tab = key; this.all = false; this.update(); },
    }, label);
    return [
      h('div', { class: 'chips' }, tab('map', 'Karte'), tab('devices', `Geräte (${devices.length})`), tab('problems', `Probleme (${problems.length})`)),
      this.tab === 'devices' ? this.allDevices(devices)
        : this.tab === 'problems' ? this.problemList(foldedProblemRows(data, problems))
        : this.map(data, devices, problems),
    ];
  }

  // ── Map ────────────────────────────────────────────────────────────────

  private map(data: TopologyData, devices: DeviceRow[], problems: ProblemRow[]): Child {
    const tree = buildTree(data, configuredEntries(this.hassObject, this.config.routers), this.expert);
    this.width = Math.round(this.bodyWidth());
    const layout = layoutMap(tree, this.width || 440, n => this.boxHeight(n));
    if (this.picked && !layout.boxes.some(b => b.node.id === this.picked)) this.picked = '';
    const path = new Set(this.picked ? pathTo(tree, this.picked) : []);
    // Parallel lines share their first stretch: broken ones go underneath, the picked path on top.
    const order = (l: Line): number => (path.has(l.id) ? 2 : l.link.level === 'ok' ? 1 : 0);
    const lines = [...layout.lines].sort((a, b) => order(a) - order(b));
    return [
      h('div', {
        class: `canvas ${layout.mode} ${this.config.show_animations ? 'moving' : ''}`, role: 'group', 'aria-label': 'Netzwerk-Karte',
        style: `height:${Math.ceil(layout.height)}px;--glow:${GLOW[this.config.glow_intensity]}`,
      },
        s('svg', { width: layout.width, height: Math.ceil(layout.height), 'aria-hidden': 'true' }, ...lines.map(l => {
          const cls = `${l.link.kind} ${l.link.level} ${l.link.sure ? '' : 'guess'} ${path.has(l.id) ? 'picked' : ''}`;
          return s('g', { class: cls }, s('path', { class: 'wire', d: l.d }),
            l.link.level !== 'bad' && l.link.level !== 'unknown' && s('path', { class: 'flow', d: l.d }));
        })),
        layout.boxes.map(b => this.box(b, data))),
      this.legend(layout.lines),
      this.picked && this.pickedDetails(tree, devices),
      this.config.show_stats && this.stats(data, devices, problems),
    ];
  }

  /** Fixed heights: the lines are drawn without measuring the boxes. */
  private boxHeight(n: MapNode): number {
    if (n.kind === 'internet') return 54;
    if (this.config.compact) return 50;
    return n.kind === 'router' && this.expert ? 92 : 72;
  }

  private box({ node: n, x, y, w, h: height }: Box, data: TopologyData): HTMLElement {
    const at = `left:${x.toFixed(1)}px;top:${y}px;width:${w.toFixed(1)}px;height:${height}px`;
    if (n.kind === 'internet') {
      const wan = data.gateway.wanTraffic;
      return h('div', { class: `node internet ${n.status}`, style: at }, icon(n.status === 'offline' ? 'web-off' : 'web'),
        h('span', { class: 'main' }, h('b', null, n.name),
          h('small', null, this.expert && data.gateway.pingMs != null
            ? `${num(data.gateway.pingMs, 1)} ms${data.gateway.wanIp ? ` · ${data.gateway.wanIp}` : ''}`
            : wan ? `↓ ${formatBitRate(wan.downstream_bps)} · ↑ ${formatBitRate(wan.upstream_bps)}` : internetState(data).detail)));
    }
    const r = n.router;
    const ports = n.sw?.managed && n.sw.reachable !== false ? n.sw.ports ?? [] : [];
    const count = n.status === 'offline' ? 'antwortet nicht' : r ? countLabel(r.devices, 'Gerät', 'Geräte')
      : ports.length ? `${ports.filter(p => p.operUp).length} von ${ports.length} Anschlüssen belegt`
      : n.sw?.reachable === false ? 'nicht erreichbar' : 'Switch';
    const link = r?.main ? 'Hauptrouter' : n.link?.text ?? '';
    const state = n.kind === 'switch' ? '' : STATUS[n.status];
    const open = this.picked === n.id;
    return h('button', {
      class: `node ${n.status} ${r?.main ? 'gateway' : ''} ${open ? 'picked' : ''}`, style: at, 'data-k': `node:${n.id}`,
      'aria-expanded': String(open), title: [...new Set([n.name, state, link, count])].filter(Boolean).join(' · '),
      onClick: () => this.pick(n.id),
    },
      icon(n.kind === 'switch' ? 'switch' : r?.main ? 'router-network' : 'router-wireless'),
      h('span', { class: 'main' },
        h('b', null, n.name),
        h('small', null, this.config.compact ? [link, count].filter(Boolean).join(' · ') : link),
        !this.config.compact && h('small', { class: n.status === 'offline' ? 'down' : '' }, count),
        !this.config.compact && this.expert && r && h('small', null,
          n.status === 'offline' || (r.cpu === undefined && r.ram === undefined) ? 'CPU – · RAM –' : `CPU ${r.cpu === undefined ? '–' : num(r.cpu)} % · RAM ${r.ram === undefined ? '–' : num(r.ram)} %`)),
      n.kind === 'router' && h('i', { class: `dot ${n.status}` }));
  }

  private pick(id: string): void {
    this.picked = this.picked === id ? '' : id;
    this.all = false;
    this.update();
    if (this.picked) this.shadowRoot!.querySelector('.picked-details')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  private legend(lines: Line[]): Child {
    const has = (test: (l: Line) => boolean): boolean => lines.some(test);
    const key = (cls: string, text: string): HTMLElement => h('span', null,
      s('svg', { width: 28, height: 8, 'aria-hidden': 'true' }, s('g', { class: cls }, s('path', { class: 'wire', d: 'M1 4H27' }))), text);
    return h('div', { class: 'legend' },
      has(l => l.link.kind === 'kabel' && l.link.sure) && key('kabel ok', 'Kabel'),
      has(l => l.link.kind === 'wlan') && key('wlan ok', 'WLAN'),
      has(l => !l.link.sure) && key('kabel guess ok', 'vermutet oder unbekannt'),
      has(l => l.link.level === 'bad') && key('kabel bad', 'getrennt'));
  }

  private pickedDetails(tree: MapNode, devices: DeviceRow[]): Child {
    const find = (n: MapNode): MapNode | undefined => (n.id === this.picked ? n : n.children.map(find).find(Boolean));
    const n = find(tree)!;
    const r = n.router;
    const busy = (n.sw?.ports ?? []).filter(p => p.operUp);
    return h('div', { class: 'picked-details' },
      h('h2', null, n.name),
      this.facts('picked', [
        ['Zustand', n.kind === 'router' ? STATUS[n.status] : n.sw?.reachable === false ? 'nicht erreichbar' : 'läuft'],
        ['Verbunden über', r?.uplink ?? n.link?.text],
        ['Modell', r?.model || n.sw?.model], ['IP-Adresse', r?.ip || n.sw?.host], ['Läuft seit', r?.uptime],
        ['OpenWrt', this.expert && r?.firmware],
      ]),
      r && h('h3', null, countLabel(r.devices, 'Gerät', 'Geräte')),
      r && this.deviceList(sortDevices(devices.filter(d => d.routerId === r.id), 'name'), 'node'),
      n.sw?.reachable !== false && busy.map(p => h('div', { class: 'row static' }, icon('ethernet'),
        h('span', { class: 'main' }, h('b', null, `Anschluss ${p.ifIndex}${p.alias ? ` (${p.alias})` : ''}`),
          h('small', null, (p.devices ?? []).map(d => d.name ?? d.ip).filter(Boolean).join(', ') || 'verbunden')))),
      h('button', { class: 'more', 'data-k': 'panel', onClick: () => navigate('/openwrt-topology') }, 'Im Netzwerk-Panel öffnen'));
  }

  // ── Lists and figures ──────────────────────────────────────────────────

  /** Tab "Geräte": who is there, who is not, in the order the user picks. */
  private allDevices(online: DeviceRow[]): Child {
    const { show } = this.choice;
    const offline = this.away(online, show !== 'online');
    const lists: Record<DeviceShow, DeviceRow[]> = { online, offline, all: [...online, ...offline] };
    const { rows, sort, bar } = this.ordered(lists[show], show);
    return [
      h('div', { class: 'chips', role: 'group', 'aria-label': 'Welche Geräte' }, SHOW.map(([key, label]) => h('button', {
        class: `chip ${show === key ? 'on' : ''}`, 'aria-pressed': String(show === key), 'data-k': `show:${key}`,
        onClick: () => { this.all = false; this.choose({ show: key }); },
      }, `${label} (${lists[key].length})`))),
      bar,
      this.deviceList(rows, 'all', d => this.sortValue(d, sort)),
    ];
  }

  private deviceList(rows: DeviceRow[], list: string, value?: (d: DeviceRow) => string | undefined): Child {
    if (!rows.length) return h('p', { class: 'note' }, 'Keine Geräte.');
    return [
      h('div', { class: 'list' }, (this.all ? rows : rows.slice(0, FIRST)).map(d => this.deviceRow(d, list, value?.(d)))),
      rows.length > FIRST && h('button', {
        class: 'more', 'data-k': `more-${list}`, onClick: () => { this.all = !this.all; this.update(); },
      }, this.all ? 'Weniger anzeigen' : `Alle ${rows.length} anzeigen`),
    ];
  }

  private problemList(rows: ProblemRow[]): Child {
    return rows.length ? rows.map(p => this.problemRow(p))
      : h('p', { class: 'note good' }, levelIcon('ok'), 'Keine Probleme gefunden.');
  }

  private stats(data: TopologyData, devices: DeviceRow[], problems: ProblemRow[]): Child {
    const net = internetState(data);
    const level: Level = net.level === 'bad' || problems.some(p => p.level === 'bad') ? 'bad' : problems.length ? 'warn' : net.level;
    const top = topDevices(devices).slice(0, 3);
    const wan = data.gateway.wanTraffic;
    const tile = (label: string, ...content: Child[]): HTMLElement => h('div', { class: 'stat' }, h('small', null, label), content);
    return h('div', { class: 'stats' },
      tile('Zustand', h('p', { class: 'state' }, levelIcon(level),
        h('b', null, level === 'ok' ? 'Alles in Ordnung' : problems.length ? countLabel(problems.length, 'Problem', 'Probleme') : net.label)),
        problems[0] && h('small', null, `${problems[0].name}: ${this.expert ? problems[0].expert : problems[0].text}`)),
      tile('Internet-Datenrate', h('b', null, `↓ ${formatBitRate(wan?.downstream_bps)}`), h('b', null, `↑ ${formatBitRate(wan?.upstream_bps)}`)),
      tile('Meiste Daten (WLAN)', top.length ? top.map(d => h('p', { class: 'talker' }, h('span', null, d.name), h('span', null, formatBytes(d.bytes))))
        : h('small', null, 'Noch keine Datenmengen bekannt.')));
  }
}
