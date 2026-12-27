/** miniCard.ts — the small card: is everything fine? One look, one tap to the panel. */

import type { TopologyData } from '../types';
import { countLabel, formatBitRate, num } from '../utils/format';
import { BaseCard, levelIcon, navigate } from './baseCard';
import {
  deviceRows, internetState, isWeak, parseMiniConfig, problemRows,
  type Level, type MiniConfig, type MiniItem,
} from './cardModel';
import { miniForm, stub } from './configForm';
import { h, icon, type Child } from './dom';

export class MiniCard extends BaseCard<MiniConfig> {
  protected readonly kind = 'mini';
  static getConfigForm = miniForm;
  static getStubConfig = () => stub(miniForm().schema);
  protected parse = parseMiniConfig;
  protected hasSearch(): boolean { return this.config.items.includes('search'); }
  getCardSize(): number { return this.config.items.length > 3 ? 3 : 2; }
  getGridOptions() { return { columns: 6, min_columns: 4, rows: 'auto' }; }

  protected renderBody(data: TopologyData): Child {
    const problems = problemRows(data);
    const net = internetState(data);
    const routers = this.routers(data);
    const down = routers.filter(r => r.status === 'offline').length;
    const devices = deviceRows(data);
    const weak = devices.filter(isWeak).length;
    const wan = data.gateway.wanTraffic;
    const level: Level = net.level === 'bad' || problems.some(p => p.level === 'bad') ? 'bad'
      : problems.length ? 'warn' : net.level;
    const headline = level === 'ok' ? 'Alles in Ordnung' : level === 'unknown' ? net.text
      : net.level === 'bad' ? net.text : countLabel(problems.length, 'Problem', 'Probleme');

    const tile = (name: string, value: string, label: string, state = ''): HTMLElement =>
      h('div', { class: `tile ${state}` }, icon(name), h('b', null, value), h('small', null, label));
    const items: Record<MiniItem, () => Child> = {
      search: () => null, // sits above the body
      internet: () => tile(net.level === 'bad' ? 'web-off' : 'web',
        this.expert && data.gateway.pingMs != null ? `${num(data.gateway.pingMs)} ms`
          : net.level === 'ok' ? 'läuft' : net.level === 'bad' ? 'weg' : net.level === 'warn' ? 'gestört' : '–',
        'Internet', net.level),
      routers: () => tile('router-wireless', `${routers.length - down}/${routers.length}`, 'Router an', down ? 'bad' : 'ok'),
      devices: () => tile('devices', String(devices.length), devices.length === 1 ? 'Gerät' : 'Geräte'),
      traffic: () => tile('swap-vertical', formatBitRate(wan?.downstream_bps),
        this.expert ? `↑ ${formatBitRate(wan?.upstream_bps)}` : 'Download'),
      weak: () => tile('wifi-strength-1-alert', String(weak), 'schwacher Empfang', weak ? 'warn' : 'ok'),
      problems: () => problems.length > 0 && h('div', { class: 'first-problem' },
        h('b', null, problems[0].name), ` ${this.expert ? problems[0].expert : problems[0].text}`,
        problems.length > 1 && h('small', null, ` und ${problems.length - 1} weitere`)),
    };
    const tiles = this.config.items.filter(i => i !== 'problems');
    return h('button', {
      class: 'overview', 'data-k': 'overview', 'aria-label': `${headline}. Netzwerk öffnen`,
      onClick: () => navigate(this.config.navigation_path),
    },
      h('div', { class: 'headline' }, levelIcon(level), h('b', null, headline), icon('chevron-right', 'go')),
      h('div', { class: 'tiles' }, tiles.map(i => items[i]())),
      this.config.items.includes('problems') && items.problems());
  }
}
