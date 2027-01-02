/** logMock.ts — DEV ONLY: an invented log (?logmock[=off|empty|fail|full|lost|damaged]). `full`: the disk stores no setting; `lost`: the settings were lost once; `damaged`: two days cannot be read whole. */

import { TopologyFetchError } from '../api';
import type { LogApi } from './logApi';
import { parsePage, parseSettings, LOG_GROUPS, wordsOf, matchParam, type LogPage } from './logModel';

const ROUTERS = [
  { id: `rtr_${'1'.repeat(32)}`, name: 'Gateway' },
  { id: `rtr_${'2'.repeat(32)}`, name: 'AP Keller' },
  { id: `rtr_${'3'.repeat(32)}`, name: 'AP Dach' },
];

interface Raw { min: number; source: string; code: string; severity?: string; router?: number; text?: string; log?: object; kind?: string; device?: string; end?: number; params?: object; titleKey?: string }

const ROWS: Raw[] = [
  { min: 4, source: 'router_log', code: 'message', router: 0, text: 'pppd: LCP terminated by peer', log: { program: 'pppd' } },
  { min: 9, source: 'router_log', code: 'fw.reject', router: 0, log: { program: 'kernel', count: 214, last: 4, fields: { zone: 'guest', proto: 'UDP', dpt: 5353, from: 'local' } } },
  { min: 35, source: 'changes', code: 'wifi', router: 1, log: { action: 'wifi.disable', name: 'Beispiel-Gast', before: true, after: false, origin: 'user', ok: true } },
  { min: 80, source: 'router_log', code: 'auth.ssh_failed', severity: 'warning', router: 0, log: { program: 'dropbear', count: 12, last: 71, fields: { user: 'other', ip: '203.0.113.9', method: 'password' } } },
  { min: 130, source: 'router_log', code: 'message', severity: 'warning', router: 2, text: 'ath10k_pci: failed to flush transmit queue (skip # ar-state #): #', log: { program: 'kernel', count: 3, last: 120 } },
  { min: 190, source: 'internet_log', code: 'wan', severity: 'critical', end: 183, params: { offline_s: 420 } },
  { min: 191, source: 'ni_incidents', code: 'wan_down', severity: 'critical', kind: 'incident_opened', router: 0, titleKey: 'ni_incidents.wan_down' },
  { min: 300, source: 'router_log', code: 'wifi.psk_mismatch', severity: 'warning', router: 1, device: 'Tablet Küche', log: { program: 'hostapd', count: 6, last: 290, about_device: true, fields: { iface: 'phy1-ap0' } } },
  { min: 700, source: 'integration_log', code: 'message', severity: 'warning', text: 'Router AP Dach antwortet langsam', log: { program: 'coordinator' } },
  { min: 1500, source: 'changes', code: 'port', router: 0, log: { action: 'port.close', name: 'Kamera Hof', before: true, after: false, origin: 'automation', ok: false } },
  { min: 1700, source: 'router_log', code: 'system.boot', router: 2, log: { program: 'kernel', estimated: true } },
  { min: 1750, source: 'router_log', code: 'log.gap', router: 0, log: { count: 340 } },
  { min: 3100, source: 'router_log', code: 'dfs.radar_detected', severity: 'warning', router: 2, log: { program: 'hostapd', fields: { channel: 100 } } },
  { min: 4500, source: 'security_timeline', code: 'admin_login_repeat', severity: 'warning', router: 0, titleKey: 'security_timeline.admin_login_repeat', text: 'Wiederholt falsches Passwort am Router' },
  { min: 9000, source: 'router_log', code: 'system.oom_kill', severity: 'critical', router: 1, log: { program: 'kernel', fields: { name: 'collectd' } } },
];

const RANK: Record<string, number> = { info: 0, warning: 1, critical: 2 };

function pageOf(rows: readonly Raw[], recording: boolean, cursor: string | null, more: boolean, damaged: readonly string[] = []): LogPage {
  const now = Date.now() / 1000;
  const marks = rows.map((r, i) => ({
    id: `tmm_${String(r.min * 100 + i).padStart(16, '0')}`, ts: now - r.min * 60, source: r.source, kind: r.kind ?? 'router_message', group: 'log',
    severity: r.severity ?? 'info', router_id: r.router === undefined ? null : ROUTERS[r.router].id, router_name: r.router === undefined ? null : ROUTERS[r.router].name,
    fleet: r.router === undefined, title_key: r.titleKey ?? `${r.source}.${r.code}`, text: r.text ?? null, params: r.params ?? {}, code: r.code,
    end: r.end === undefined ? null : now - r.end * 60, end_state: r.end === undefined ? null : 'closed', client_name: r.device ?? null, ref: null,
    log: r.log && { ...r.log, last: 'last' in r.log ? now - Number(r.log.last) * 60 : null },
  }));
  return parsePage({
    marks, routers: ROUTERS, recording, next_cursor: more && cursor === null ? '1' : null, truncated: false,
    sources: LOG_GROUPS.flatMap(g => g.sources).map(id => ({ id, state: id.startsWith('tm_') || (id === 'router_log' && !recording) ? 'off' : 'ok', ...(id === 'router_log' && damaged.length ? { damaged_days: damaged } : {}) })),
  });
}

export function createMockLogApi(scenario = 'default'): LogApi {
  const filled = scenario === 'default' || scenario === 'full' || scenario === 'lost' || scenario === 'damaged';
  type Flags = { enabled: boolean; presence: boolean; assistant: boolean };
  let settings: Flags & Record<string, unknown> = {
    enabled: scenario !== 'off', presence: false, assistant: scenario === 'full', since: null, bytes: filled ? 1_840_000 : 0, oldest_day: filled ? '2026-10-04' : null, problem: null, receiving: scenario === 'default',
    problems: scenario === 'lost' ? ['mapping_lost'] : [], not_stored: [] as string[], unmapped_until: scenario === 'lost' ? '2026-12-20' : null,
  };
  let rows = scenario === 'empty' ? [] : ROWS;
  return {
    page: async (q, _now, _limit, cursor = null) => {
      if (scenario === 'fail') throw new TopologyFetchError('HTTP 500', 500);
      const sources = q.sources ?? LOG_GROUPS.find(g => g.id === q.group)?.sources;
      const match = matchParam(q.words).split(';').map(p => p.split(','));
      const found = rows.filter(r => r.min <= q.days * 1440 && (settings.enabled || r.source !== 'router_log')
        && (!sources || sources.includes(r.source)) && RANK[r.severity ?? 'info'] >= RANK[q.severity]
        && (!q.router || (r.router !== undefined && ROUTERS[r.router].id === q.router))
        && wordsOf(q.words).every((w, i) => (match[i] ?? []).includes(r.titleKey ?? `${r.source}.${r.code}`)
          || JSON.stringify([r, r.router !== undefined && ROUTERS[r.router].name]).toLowerCase().includes(w)));
      const more = found.length > 12;
      // Like the server: only days of the window, and only when the routers were asked at all.
      const damaged = scenario !== 'damaged' || (sources && !sources.includes('router_log')) ? []
        : [2, 5].filter(d => d <= q.days).map(d => new Date(Date.now() - d * 86_400_000).toISOString().slice(0, 10));
      return pageOf(more ? (cursor ? found.slice(12) : found.slice(0, 12)) : found, settings.enabled, cursor, more, damaged);
    },
    settings: async () => parseSettings(settings),
    change: async change => {
      if (scenario === 'full') {
        // Like the server: off holds and is named as not stored, on is not done.
        const off = (Object.keys(change) as Array<keyof Flags>).filter(k => change[k] === false);
        const notStored = [...new Set([...(settings.not_stored as string[]), ...off.filter(k => settings[k])])];
        settings = { ...settings, ...Object.fromEntries(off.map(k => [k, false])), not_stored: notStored, problems: notStored.length ? ['settings_not_stored'] : [] };
        // „Router-Meldungen aufheben“: written, but nobody could check it or take it back.
        if (change.enabled === true) {
          settings = { ...settings, not_stored: [...new Set([...notStored, 'enabled'])], problems: ['settings_not_stored'] };
          throw new TopologyFetchError('HTTP 507: not stored', 507, 'on_unclear');
        }
        throw new TopologyFetchError('HTTP 507: not stored', 507, 'not_stored');
      }
      settings = { ...settings, ...change };
      return parseSettings(settings);
    },
    forget: async mac => {
      if (mac === null) { rows = rows.filter(r => !r.source.endsWith('_log') || r.source === 'internet_log'); settings = { ...settings, bytes: 0, oldest_day: null }; return parseSettings(settings); }
      return parseSettings({ ...settings, deleted: scenario === 'lost' ? 0 : 1, complete: scenario !== 'lost' });
    },
  };
}
