/** dashboardCard.ts — the large card: a whole page on the network, section by section. */

import type { PortStat, SwitchPort, TopologyData } from '../types';
import { formatBitRate, formatBytes, num } from '../utils/format';
import { BaseCard, levelIcon, navigate, percent } from './baseCard';
import {
  ago, deviceRows, internetState, isWeak, managedSwitches, parseDashboardConfig, problemRows,
  rateHistory, recentDevices, SECTIONS, topDevices, weakDevices, wifiRows,
  type DashboardConfig, type DeviceRow, type RouterRow, type SectionKey,
} from './cardModel';
import { dashboardForm, stub } from './configForm';
import { h, icon, sparkline, type Child } from './dom';

type DeviceFilter = 'all' | 'wifi' | 'cable' | 'weak' | 'away';
const FILTERS: Array<[DeviceFilter, string]> = [
  ['all', 'Alle'], ['wifi', 'WLAN'], ['cable', 'Kabel'], ['weak', 'Schwacher Empfang'], ['away', 'Offline'],
];
const WIDE: SectionKey[] = ['status', 'routers', 'devices', 'switches'];

const speed = (mbps: number | null | undefined): string =>
  !mbps ? '' : mbps >= 1000 ? `${num(mbps / 1000, mbps % 1000 ? 1 : 0)} Gbit/s` : `${mbps} Mbit/s`;

export class DashboardCard extends BaseCard<DashboardConfig> {
  protected readonly kind = 'dash';
  private filter: DeviceFilter = 'all';
  private routerFilter = '';
  private allDevices = false;
  private allProblems = false;
  static getConfigForm = dashboardForm;
  static getStubConfig = () => stub(dashboardForm().schema);
  protected parse = parseDashboardConfig;
  protected hasSearch(): boolean { return this.config.sections.includes('search'); }
  getCardSize(): number { return 12; }
  getGridOptions() { return { columns: 'full', min_columns: 6, rows: 'auto' }; }

  protected renderBody(data: TopologyData): Child {
    const devices = deviceRows(data);
    const routers = this.routers(data);
    const { rows } = this.config;
    const list = (items: DeviceRow[], key: string, empty: string, value?: (d: DeviceRow) => string): Child =>
      items.length ? items.slice(0, rows).map(d => this.deviceRow(d, key, value?.(d))) : h('p', { class: 'note' }, empty);
    const render: Record<SectionKey, () => Child> = {
      search: () => null, // sits above the body
      status: () => this.status(data, routers, devices),
      problems: () => this.problems(data),
      internet: () => this.internet(data),
      routers: () => h('div', { class: 'routers' }, routers.map(r => this.router(r))),
      weak: () => list(weakDevices(devices), 'weak', 'Kein Gerät mit schwachem Empfang.'),
      recent: () => list(recentDevices(devices), 'recent', 'Keine Angaben zu neuen Verbindungen.', d => ago(d.since!)),
      top: () => list(topDevices(devices), 'top', 'Noch keine Datenmengen bekannt.', d => formatBytes(d.bytes)),
      wifi: () => this.wifi(data),
      switches: () => this.switches(data),
      devices: () => this.devices(devices, data),
    };
    return h('div', { class: 'grid' }, this.config.sections.filter(s => s !== 'search').map(key => {
      const content = render[key]();
      if (content == null) return null;
      return h('section', { class: `sec sec-${key} ${WIDE.includes(key) ? 'wide' : ''}` },
        key !== 'status' && h('h2', null, SECTIONS[key]), content);
    }));
  }

  private status(data: TopologyData, routers: RouterRow[], devices: DeviceRow[]): Child {
    const net = internetState(data);
    const on = routers.filter(r => r.status !== 'offline').length;
    const wifi = devices.filter(d => d.link === 'wlan').length;
    const cable = devices.filter(d => d.link === 'kabel').length;
    const other = devices.length - wifi - cable;
    const problems = problemRows(data);
    const score = data.intelligence?.fleetScore;
    const tile = (name: string, value: string, label: string, state = '', sub = ''): HTMLElement =>
      h('div', { class: `kpi ${state}` }, icon(name), h('div', null, h('b', null, value), h('span', null, label), sub && h('small', null, sub)));
    return h('div', { class: 'kpis' },
      tile(net.level === 'bad' ? 'web-off' : 'web', net.short[0].toUpperCase() + net.short.slice(1),
        'Internet', net.level, this.expert && data.gateway.pingMs != null ? `${num(data.gateway.pingMs, 1)} ms` : ''),
      tile('router-wireless', `${on} von ${routers.length}`, 'Router an', on === routers.length ? 'ok' : 'bad'),
      tile('devices', String(devices.length), 'Geräte verbunden', '', `${wifi} WLAN · ${cable} Kabel${other ? ` · ${other} unbekannt` : ''}`),
      tile(problems.length ? 'alert' : 'check-circle', problems.length ? String(problems.length) : 'Keine',
        problems.length === 1 ? 'Problem' : 'Probleme',
        !problems.length ? 'ok' : problems.some(p => p.level === 'bad') ? 'bad' : 'warn'),
      this.expert && score != null && tile('heart-pulse', `${num(score)} / 100`, 'Netzwerk-Gesundheit'));
  }

  private problems(data: TopologyData): Child {
    const all = problemRows(data);
    if (!all.length) return h('p', { class: 'note good' }, levelIcon('ok'), 'Keine Probleme gefunden.');
    const shown = this.allProblems ? all : all.slice(0, this.config.rows);
    return [
      shown.map(p => this.problemRow(p)),
      all.length > this.config.rows && h('button', {
        class: 'more', 'data-k': 'more-problems', onClick: () => { this.allProblems = !this.allProblems; this.update(); },
      }, this.allProblems ? 'Weniger anzeigen' : `Alle ${all.length} anzeigen`),
    ];
  }

  private internet(data: TopologyData): Child {
    const gw = data.gateway;
    const net = internetState(data);
    return [
      h('p', { class: 'state' }, levelIcon(net.level), h('b', null, net.label)),
      h('p', { class: 'note' }, net.detail),
      h('div', { class: 'rates' },
        this.rate(data, 'down', 'Download', `↓ ${formatBitRate(gw.wanTraffic?.downstream_bps)}`),
        this.rate(data, 'up', 'Upload', `↑ ${formatBitRate(gw.wanTraffic?.upstream_bps)}`)),
      this.expert && this.facts('internet', [
        ['Antwortzeit', gw.pingMs != null && `${num(gw.pingMs, 1)} ms`],
        ['WAN-IP', gw.wanIp && h('span', { class: 'mono' }, gw.wanIp)],
        ['DynDNS', (gw.ddnsServices ?? []).filter(d => d.enabled).map(d => `${d.domain}${d.status === 'error' ? ' (Fehler)' : ''}`).join(', ')],
      ]),
    ];
  }

  /** The rate now, its line of the last hour and the highest value in it. */
  private rate(data: TopologyData, key: 'down' | 'up', name: string, now: string): Child {
    const history = rateHistory(data, key);
    const line = sparkline(history, `${name} der letzten Stunde, höchstens ${formatBitRate(Math.max(0, ...history))}`);
    return h('div', null, h('small', null, name), h('b', null, now), line,
      line && h('small', null, `letzte Stunde bis ${formatBitRate(Math.max(...history))}`));
  }

  private router(r: RouterRow): Child {
    const status = r.status === 'offline' ? 'antwortet nicht' : r.status === 'warning' ? 'läuft mit Einschränkung' : 'läuft';
    const pick = (): void => {
      if (!this.config.sections.includes('devices')) { navigate('/openwrt-topology'); return; }
      this.routerFilter = this.routerFilter === r.id ? '' : r.id;
      this.filter = 'all';
      this.update();
      if (this.routerFilter) {
        this.shadowRoot!.querySelector('.sec-devices')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    };
    return h('button', {
      class: `router ${r.status} ${this.routerFilter === r.id ? 'picked' : ''}`, 'data-k': `router:${r.id}`,
      title: 'Geräte an diesem Router zeigen', onClick: pick,
    },
      h('span', { class: 'head' }, h('i', { class: `dot ${r.status}` }), h('b', null, r.name), h('small', null, status)),
      h('span', { class: 'sub' }, r.main ? 'Hauptrouter' : `über ${r.uplink}`,
        this.expert && r.uplinkSignal !== undefined && ` (${r.uplinkSignal} dBm)`),
      h('span', { class: 'big' }, h('b', null, String(r.devices)), r.devices === 1 ? ' Gerät' : ' Geräte'),
      this.expert && [
        h('span', { class: 'meters' }, this.meter('CPU', r.cpu), this.meter('RAM', r.ram)),
        sparkline(r.cpuHistory, 'CPU-Last der letzten Stunde'),
        r.ports.length > 0 && h('span', { class: 'ports' }, r.ports.map(p => this.port(p))),
        h('span', { class: 'sub mono' }, [r.ip, r.model, r.firmware && `OpenWrt ${r.firmware}`, r.uptime && `läuft ${r.uptime}`].filter(Boolean).join(' · ')),
      ]);
  }

  private meter(label: string, value: number | undefined): Child {
    const level = value === undefined ? '' : value > 90 ? 'bad' : value > 75 ? 'warn' : '';
    return h('span', { class: `meter ${level}` }, h('small', null, `${label} ${percent(value)}`),
      h('span', { class: 'track' }, h('i', { style: `width:${Math.min(100, Math.max(0, value ?? 0))}%` })));
  }

  private port(p: PortStat): HTMLElement {
    const text = p.up ? `verbunden${p.speed_mbps ? `, ${speed(p.speed_mbps)}` : ''}${p.connectedDevice ? `, ${p.connectedDevice}` : ''}` : 'frei';
    return h('span', { class: `port ${p.up ? 'up' : ''}`, title: `${p.name}: ${text}` }, p.name);
  }

  private wifi(data: TopologyData): Child {
    const rows = wifiRows(data);
    if (!rows.length) return h('p', { class: 'note' }, 'Keine WLAN-Netze gefunden.');
    return rows.map(w => h('div', { class: 'row static' }, icon('wifi'),
      h('span', { class: 'main' }, h('b', null, w.ssid),
        h('small', null, `${w.routers === 1 ? '1 Router' : `${w.routers} Router`}${w.bands.length ? ` · ${w.bands.join(' + ')}` : ''}`)),
      this.expert && w.channels.length > 0 && h('span', { class: 'value' }, `Kanal ${w.channels.join(', ')}`)));
  }

  private switches(data: TopologyData): Child {
    const list = managedSwitches(data);
    if (!list.length) return h('p', { class: 'note' }, 'Kein verwalteter Switch eingerichtet.');
    return list.map(s => {
      const ports = s.ports ?? [];
      const up = ports.filter(p => p.operUp).length;
      const text = (p: SwitchPort): string => {
        const names = (p.devices ?? []).map(d => d.name ?? d.ip).filter(Boolean).join(', ');
        return `Port ${p.ifIndex}${p.alias ? ` (${p.alias})` : ''}: ${p.operUp === null ? 'unbekannt'
          : p.operUp ? `verbunden${p.speedMbps ? `, ${speed(p.speedMbps)}` : ''}${names ? `, ${names}` : ''}` : 'frei'}`;
      };
      return h('div', { class: 'switch' },
        h('p', { class: 'state' }, h('i', { class: `dot ${s.reachable === false ? 'offline' : 'online'}` }), h('b', null, s.label),
          h('small', null, s.reachable === false ? 'nicht erreichbar' : `${up} von ${ports.length} Anschlüssen belegt`)),
        s.reachable !== false && h('span', { class: 'ports' }, ports.map(p =>
          h('span', { class: `port ${p.operUp ? 'up' : ''}`, title: text(p) }, String(p.ifIndex)))));
    });
  }

  private devices(all: DeviceRow[], data: TopologyData): Child {
    const router = this.routers(data).find(r => r.id === this.routerFilter);
    if (!router) this.routerFilter = '';
    const here = router ? all.filter(d => d.routerId === router.id) : all;
    // An absent device belongs to no router.
    const pool = router ? here : [...here, ...this.away(all, this.filter === 'away')];
    const match: Record<DeviceFilter, (d: DeviceRow) => boolean> = {
      all: d => d.kind !== 'away', away: d => d.kind === 'away', wifi: d => d.link === 'wlan', cable: d => d.link === 'kabel', weak: isWeak,
    };
    const { rows, sort, bar } = this.ordered(pool.filter(match[this.filter]), this.filter === 'away' ? 'offline' : 'online');
    const first = this.config.rows * 2;
    const shown = this.allDevices ? rows : rows.slice(0, first);
    const chip = (key: string, label: string, on: boolean, act: () => void): HTMLElement =>
      h('button', { class: `chip ${on ? 'on' : ''}`, 'aria-pressed': String(on), 'data-k': `chip:${key}`, onClick: () => { act(); this.update(); } }, label);
    return [
      h('div', { class: 'chips' },
        FILTERS.filter(([key]) => key !== 'away' || !router).map(([key, label]) => chip(key, `${label} (${pool.filter(match[key]).length})`, this.filter === key, () => { this.filter = key; })),
        router && chip('router', `Nur ${router.name} ✕`, true, () => { this.routerFilter = ''; })),
      bar,
      rows.length ? h('div', { class: 'list' }, shown.map(d => this.deviceRow(d, 'all', this.sortValue(d, sort)))) : h('p', { class: 'note' }, 'Keine Geräte.'),
      rows.length > first && h('button', {
        class: 'more', 'data-k': 'more-devices', onClick: () => { this.allDevices = !this.allDevices; this.update(); },
      }, this.allDevices ? 'Weniger anzeigen' : `Alle ${rows.length} anzeigen`),
    ];
  }
}
