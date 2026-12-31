/**
 * Pure logic for the device pictures in the topology (TL-SG3424 switch,
 * Cudy WR3000 gateway): which picture fits a model, which LED is lit and
 * which one flickers. No React here, so node:test can check it directly.
 */

import type { CpuHistoryPoint, Gateway, SwitchPort } from '../types';
import { num } from '../utils/format';

/** A switch port flickers above this rate (rx + tx), like the dashboard card. */
export const SWITCH_ACT_BPS = 50_000;
/** WAN LEDs of the gateway flicker above this rate (bit/s, either direction). */
export const WAN_ACT_BPS = 16_000;

export function isTlSg3424(model: string | null | undefined): boolean {
  return /\bTL-?SG3424\b/i.test(model ?? '');
}

export function isCudyWr3000(model: string | null | undefined): boolean {
  return /cudy[\s,_-]*wr3000/i.test(model ?? '');
}

// ── TL-SG3424 ──────────────────────────────────────────────────────────────

export type SwitchLed = 'off' | 'on' | 'act';

/** Link/Act LED of one port: dark without link, lit with link, flickering with traffic. */
export function switchActLed(port: SwitchPort, reachable: boolean | undefined): SwitchLed {
  if (reachable === false || port.adminUp === false || port.operUp !== true) return 'off';
  return (port.rxBps ?? 0) + (port.txBps ?? 0) > SWITCH_ACT_BPS ? 'act' : 'on';
}

/** 1000Mbps LED: lit while the port has a gigabit link. */
export function switchGigLed(port: SwitchPort, reachable: boolean | undefined): boolean {
  return reachable !== false && port.adminUp !== false && port.operUp === true && (port.speedMbps ?? 0) >= 1000;
}

/** Sum of rx + tx over all linked ports (bit/s); null when no port has a rate. */
export function switchThroughputBps(ports: readonly SwitchPort[], reachable: boolean | undefined): number | null {
  if (reachable === false) return null;
  let sum = 0;
  let seen = false;
  for (const p of ports) {
    if (p.rxBps == null && p.txBps == null) continue;
    seen = true;
    sum += (p.rxBps ?? 0) + (p.txBps ?? 0);
  }
  return seen ? sum : null;
}

/** "12,3 Mbit/s", "850 kbit/s", "0 bit/s". */
export function rateText(bps: number | null | undefined): string {
  if (bps == null || !Number.isFinite(bps)) return '–';
  if (bps >= 1e9) return `${num(bps / 1e9, 2)} Gbit/s`;
  if (bps >= 1e6) return `${num(bps / 1e6, 1)} Mbit/s`;
  if (bps >= 1e3) return `${Math.round(bps / 1e3)} kbit/s`;
  return `${Math.round(bps)} bit/s`;
}

// ── Cudy WR3000 ────────────────────────────────────────────────────────────

export type CudyLedKey = 'status' | 'internet' | 'wan' | 'wifi2' | 'wifi5' | 'lan';

/** The six blue LEDs in device order (read from /sys/class/leds on the gateway). */
export const CUDY_LEDS: ReadonlyArray<{ key: CudyLedKey; label: string; text: string }> = [
  { key: 'status', label: 'SYS', text: 'System' },
  { key: 'internet', label: 'Internet', text: 'Internet' },
  { key: 'wan', label: 'WAN', text: 'WAN' },
  { key: 'wifi2', label: '2.4G', text: 'WLAN 2,4 GHz' },
  { key: 'wifi5', label: '5G', text: 'WLAN 5 GHz' },
  { key: 'lan', label: 'LAN', text: 'LAN' },
];

/**
 * State of each gateway LED from what the panel already knows:
 * status = router online, internet/wan = WAN connected (flicker with WAN
 * traffic), 2.4G/5G = an SSID on that band (flicker: radio sends beacons),
 * LAN = any LAN port with link (or router online when no port data).
 */
export function cudyLeds(gw: Gateway): Record<CudyLedKey, SwitchLed> {
  const online = gw.status !== 'offline';
  const wanUp = online && gw.wanConnected === true;
  const wt = gw.wanTraffic;
  const wanBusy = Math.max(wt?.downstream_bps ?? 0, wt?.upstream_bps ?? 0) > WAN_ACT_BPS;
  const bands = (gw.ssids ?? []).filter(s => !s.off).map(s => s.band);
  const has = (re: RegExp) => online && bands.some(b => re.test(b));
  const lanPorts = (gw.portStats ?? []).filter(p => !/^wan/i.test(p.name));
  const lanUp = online && (lanPorts.length > 0 ? lanPorts.some(p => p.up) : true);
  const wan: SwitchLed = wanUp ? (wanBusy ? 'act' : 'on') : 'off';
  return {
    status: online ? 'on' : 'off',
    internet: wan,
    wan,
    wifi2: has(/2[.,]4/) ? 'act' : 'off',
    wifi5: has(/(^|\D)5\s*G/i) ? 'act' : 'off',
    lan: lanUp ? 'on' : 'off',
  };
}

/** Values of one series of the backend CPU history, skipping points without it. */
export function historySeries(points: readonly CpuHistoryPoint[] | undefined, key: 'cpu' | 'mem' | 'load5'): number[] {
  const out: number[] = [];
  for (const p of points ?? []) {
    const v = p[key];
    if (typeof v === 'number' && Number.isFinite(v)) out.push(v);
  }
  return out;
}
