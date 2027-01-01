/**
 * mapModel.ts — the network as a tree, and where each box and line goes (pure
 * logic, no DOM). Who hangs on whom comes from the panel's TopologyData; the
 * card never takes a connection from its configuration.
 */

import type { AccessPoint, NodeStatus, SwitchNode, TopologyData } from '../types';
import {
  internetState, routerRows, signalWord, common, type CardConfig, type HassRegistries, type Level, type Raw, type RouterRow,
} from './cardModel';

// ── Configuration ────────────────────────────────────────────────────────

export const GLOW = { low: 'Schwach', normal: 'Normal', high: 'Stark' } as const;
export type Glow = keyof typeof GLOW;

export interface MapConfig extends CardConfig {
  /** Own names for routers: [entity prefix or slug of the router name, label]. */
  labels: Array<[string, string]>;
  show_animations: boolean;
  show_stats: boolean;
  compact: boolean;
  glow_intensity: Glow;
}

/**
 * The options of the older hand-installed card stay valid. `gateway_entity`
 * and `nodes[].connection_type` are accepted without effect: both are measured.
 */
export function parseMapConfig(raw: Raw): MapConfig {
  const base = common(raw);
  const { nodes, glow_intensity: glow } = raw;
  if (nodes != null && !Array.isArray(nodes)) throw new Error('„nodes“ muss eine Liste sein.');
  return {
    ...base,
    design: raw.design === 'ha' ? 'ha' : 'owl',
    labels: ((nodes ?? []) as Array<Raw | null>).flatMap((n): Array<[string, string]> =>
      typeof n?.id === 'string' && typeof n.label === 'string' && n.label.trim() ? [[n.id, n.label.trim()]] : []),
    show_animations: raw.show_animations !== false,
    show_stats: raw.show_stats !== false,
    compact: raw.compact === true,
    glow_intensity: typeof glow === 'string' && Object.keys(GLOW).includes(glow) ? glow as Glow : 'normal',
  };
}

const slug = (s: string): string => s.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '');

/** The snapshot with the configured names; a label without a matching router does nothing. */
export function withLabels(data: TopologyData, labels: MapConfig['labels'], hass: HassRegistries | null): TopologyData {
  if (!labels.length) return data;
  const byEntry = new Map<string, string>();
  const bySlug = new Map<string, string>();
  for (const [id, label] of labels) {
    bySlug.set(slug(id), label);
    // The old card built its entity ids as sensor.<id>_…; they lead to the router's config entry.
    for (const suffix of ['network_topology', 'uptime', 'cpu_load']) {
      const entity = hass?.entities?.[`sensor.${id}_${suffix}`];
      if (entity?.platform !== 'openwrt_router' || !entity.device_id) continue;
      for (const entry of hass?.devices?.[entity.device_id]?.config_entries ?? []) byEntry.set(entry, label);
    }
  }
  const named = <R extends { name: string; entryId?: string }>(r: R): R => {
    const name = (r.entryId !== undefined ? byEntry.get(r.entryId) : undefined) ?? bySlug.get(slug(r.name));
    return name ? { ...r, name } : r;
  };
  return { ...data, gateway: named(data.gateway), accessPoints: data.accessPoints.map(named) };
}

// ── Tree ─────────────────────────────────────────────────────────────────

export interface MapLink {
  kind: 'kabel' | 'wlan' | 'unknown';
  /** False: derived, not measured. */
  sure: boolean;
  level: Level;
  /** "Kabel · 1 Gbit/s", "WLAN · gut" */
  text: string;
}

export interface MapNode {
  id: string;
  kind: 'internet' | 'router' | 'switch';
  name: string;
  status: NodeStatus | 'unknown';
  /** Line to the parent; the internet has none. */
  link?: MapLink;
  router?: RouterRow;
  sw?: SwitchNode;
  children: MapNode[];
}

export const linkSpeed = (mbps: number | null | undefined): string =>
  !mbps ? '' : mbps >= 1000 ? `${(mbps / 1000).toLocaleString('de-DE', { maximumFractionDigits: 1 })} Gbit/s` : `${mbps} Mbit/s`;

const join = (...parts: Array<string | false | undefined>): string => parts.filter(Boolean).join(' · ');

function apLink(ap: AccessPoint, data: TopologyData, expert: boolean): MapLink {
  const offline = ap.status === 'offline';
  const old = (ap.uplinkStale || offline) && 'alte Daten';
  // Nobody can say who feeds this router (no link known, or a neighbour sees it without a direction): no cable is claimed.
  const vague = ap.uplinkGuess === 'none' || (ap.uplinkType === 'wired' && !ap.gatewayPort && !ap.apPort && ap.uplinkTo === data.gateway.id
    && (data.unknownDirectionLinks ?? []).some(l => l.a === ap.id || l.b === ap.id));
  if (vague) return { kind: 'unknown', sure: false, level: offline ? 'bad' : 'unknown', text: 'Verbindungsweg unbekannt' };
  if (ap.uplinkType === 'repeater' || ap.uplinkType === 'mesh') {
    const s = ap.backhaulSignalKnown ? signalWord(ap.backhaulSignal) : null;
    const sure = ap.uplinkType === 'repeater';
    return {
      kind: 'wlan', sure, level: offline ? 'bad' : s && s.level !== 'ok' ? 'warn' : 'ok',
      text: join(sure ? 'WLAN' : 'WLAN (vermutet)', !old && s ? (expert ? `${ap.backhaulSignal} dBm` : `Empfang ${s.word}`) : false, old),
    };
  }
  const sure = ap.uplinkProvenance !== 'inferred';
  return {
    kind: 'kabel', sure, level: offline ? 'bad' : 'ok',
    text: join(sure ? 'Kabel' : 'Kabel (vermutet)',
      expert && (ap.switchPort != null ? `Port ${ap.switchPort}` : ap.gatewayPort?.toUpperCase()),
      ap.uplinkTo === data.gateway.id && linkSpeed(ap.gatewayPortSpeed), old),
  };
}

/** Internet → main router → switches and routers. `shown` = entry ids of the wanted routers, null = all. */
export function buildTree(data: TopologyData, shown: ReadonlySet<string> | null, expert: boolean): MapNode {
  const rows = new Map(routerRows(data).map(r => [r.id, r]));
  const gw = data.gateway;
  const main: MapNode = { id: gw.id, kind: 'router', name: gw.name, status: gw.status, router: rows.get(gw.id), children: [] };
  const nodes = new Map<string, MapNode>([[gw.id, main]]);
  const parents = new Map<string, string>();

  for (const sw of data.switchNodes) {
    const provenance = sw.uplink?.provenance;
    const down = sw.reachable === false;
    const sure = sw.managed === true && provenance !== undefined && provenance !== 'inferred';
    nodes.set(sw.id, {
      id: sw.id, kind: 'switch', name: sw.label, status: down ? 'warning' : 'online', sw, children: [],
      // A managed switch without a known way to the main router: no cable is guessed.
      link: sw.managed && !sw.uplink ? { kind: 'unknown', sure: false, level: 'unknown', text: 'Anschluss unbekannt' } : {
        kind: 'kabel', sure, level: 'ok',
        text: join(sure ? 'Kabel' : 'Kabel (vermutet)', expert && (sw.uplink?.gatewayPort ?? sw.gatewayPort)?.toUpperCase()),
      },
    });
    parents.set(sw.id, gw.id);
  }
  for (const ap of data.accessPoints) {
    parents.set(ap.id, ap.uplinkTo);
    if (shown && !(ap.entryId !== undefined && shown.has(ap.entryId))) continue;
    nodes.set(ap.id, {
      id: ap.id, kind: 'router', name: ap.name, status: ap.status, router: rows.get(ap.id), children: [],
      link: apLink(ap, data, expert),
    });
  }

  // A hidden router in between is skipped; a loop or an unknown parent ends at the main router.
  const parentOf = (id: string): MapNode => {
    const seen = new Set([id]);
    for (let p = parents.get(id); p !== undefined && !seen.has(p); p = parents.get(p)) {
      if (nodes.has(p)) return reaches(p) ? nodes.get(p)! : main;
      seen.add(p);
    }
    return main;
  };
  const reaches = (id: string): boolean => {
    const seen = new Set<string>();
    for (let p: string | undefined = id; p !== undefined && !seen.has(p); p = parents.get(p)) {
      if (p === gw.id) return true;
      seen.add(p);
    }
    return false;
  };
  for (const node of nodes.values()) if (node !== main) parentOf(node.id).children.push(node);
  for (const node of nodes.values()) {
    // With a router filter, a switch nobody shown hangs on is only clutter.
    if (shown) node.children = node.children.filter(c => c.kind !== 'switch' || c.children.length > 0);
    node.children.sort((a, b) => Number(b.kind === 'switch') - Number(a.kind === 'switch')
      || a.name.localeCompare(b.name, 'de', { numeric: true }));
  }

  const net = internetState(data);
  main.link = { kind: 'kabel', sure: true, level: net.level, text: '' };
  return {
    id: 'internet', kind: 'internet', name: net.label, children: [main],
    status: net.level === 'ok' ? 'online' : net.level === 'warn' ? 'warning' : net.level === 'bad' ? 'offline' : 'unknown',
  };
}

/** Ids from the node up to the internet, itself included. */
export function pathTo(root: MapNode, id: string): string[] {
  if (root.id === id) return [id];
  for (const child of root.children) {
    const path = pathTo(child, id);
    if (path.length) return [...path, root.id];
  }
  return [];
}

// ── Layout ───────────────────────────────────────────────────────────────

export interface Box { node: MapNode; x: number; y: number; w: number; h: number }
export interface Line { id: string; link: MapLink; d: string }
export interface MapLayout { mode: 'tree' | 'list'; width: number; height: number; boxes: Box[]; lines: Line[] }

const MIN_W = 150;
const MAX_W = 230;
const TOP_W = 280;
const LIST_W = 560;
const GAP_X = 14;
const r1 = (n: number): number => Math.round(n * 10) / 10;

const leaves = (n: MapNode): number => (n.children.length ? n.children.reduce((sum, c) => sum + leaves(c), 0) : 1);
const depth = (n: MapNode): number => 1 + Math.max(0, ...n.children.map(depth));

/** Top-down tree when every box fits side by side, otherwise an indented list (phones, narrow columns). */
export function layoutMap(root: MapNode, width: number, heightOf: (n: MapNode) => number): MapLayout {
  const count = leaves(root);
  return count * MIN_W + (count - 1) * GAP_X <= width ? treeLayout(root, width, heightOf) : listLayout(root, width, heightOf);
}

function treeLayout(root: MapNode, width: number, heightOf: (n: MapNode) => number): MapLayout {
  const count = leaves(root);
  const w = Math.min(MAX_W, (width - (count - 1) * GAP_X) / count);
  const left = (width - count * w - (count - 1) * GAP_X) / 2;
  const levels: number[] = [];
  const measure = (n: MapNode, level: number): void => {
    levels[level] = Math.max(levels[level] ?? 0, heightOf(n));
    n.children.forEach(c => measure(c, level + 1));
  };
  measure(root, 0);
  const tops: number[] = [];
  let y = 0;
  levels.forEach((height, i) => { tops[i] = y; y += height + (i === 0 ? 30 : 48); });

  const boxes: Box[] = [];
  const lines: Line[] = [];
  let slot = 0;
  const place = (n: MapNode, level: number): Box => {
    const kids = n.children.map(c => place(c, level + 1));
    const center = kids.length
      ? (kids[0].x + kids[0].w / 2 + kids[kids.length - 1].x + kids[kids.length - 1].w / 2) / 2
      : left + slot++ * (w + GAP_X) + w / 2;
    // Internet and main router are alone in their row.
    const own = level < 2 ? Math.min(width, Math.max(w, TOP_W)) : w;
    const box = { node: n, x: Math.min(Math.max(0, center - own / 2), width - own), y: tops[level], w: own, h: heightOf(n) };
    boxes.push(box);
    for (const k of kids) {
      const [x1, y1, x2, y2] = [box.x + own / 2, box.y + box.h, k.x + k.w / 2, k.y].map(r1);
      const mid = r1((y1 + y2) / 2);
      lines.push({ id: k.node.id, link: k.node.link!, d: `M${x1} ${y1}C${x1} ${mid} ${x2} ${mid} ${x2} ${y2}` });
    }
    return box;
  };
  place(root, 0);
  return { mode: 'tree', width, height: Math.max(...boxes.map(b => b.y + b.h)), boxes, lines };
}

function listLayout(root: MapNode, width: number, heightOf: (n: MapNode) => number): MapLayout {
  const full = Math.min(width, LIST_W);
  const left = (width - full) / 2;
  const indent = Math.min(26, (full * 0.35) / Math.max(1, depth(root) - 2));
  const boxes: Box[] = [];
  const lines: Line[] = [];
  let y = 0;
  const place = (n: MapNode, level: number, parent: Box | null): void => {
    const inset = Math.max(0, level - 1) * indent;
    const box = { node: n, x: left + inset, y, w: full - inset, h: heightOf(n) };
    boxes.push(box);
    y += box.h + (level === 0 ? 26 : 12);
    if (parent && level === 1) {
      const x = r1(left + full / 2);
      lines.push({ id: n.id, link: n.link!, d: `M${x} ${parent.y + parent.h}V${box.y}` });
    } else if (parent) {
      const [x, mid] = [r1(parent.x + indent / 2), r1(box.y + box.h / 2)];
      lines.push({ id: n.id, link: n.link!, d: `M${x} ${parent.y + parent.h}V${mid - 8}Q${x} ${mid} ${r1(x + 8)} ${mid}H${r1(box.x)}` });
    }
    n.children.forEach(c => place(c, level + 1, box));
  };
  place(root, 0, null);
  return { mode: 'list', width, height: Math.max(...boxes.map(b => b.y + b.h)), boxes, lines };
}
