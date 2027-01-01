/**
 * api.ts — Fetch topology snapshot from HA API and adapt to TopologyData.
 *
 * The /api/openwrt_topology/snapshot endpoint returns a mesh snapshot with
 * nodes (type=router|interface|client), edges, and a clients array.
 * This module maps that to the flat TopologyData shape consumed by TopologyView.
 */

import type { TroubleData } from './trouble/troubleModel';
import type { DeviceRecord } from './records/recordApi';
import { kindCategory } from './records/recordModel';
import type {
  TopologyData,
  Gateway,
  AccessPoint,
  Client,
  NodeStatus,
  DeviceCategory,
  UplinkType,
  CpuHistoryPoint,
  DdnsService,
  SsidInfo,
  PortStat,
  PortDevice,
  PortDeviceConfidence,
  VlanInfo,
  RouterEvent,
  TopologySnapshot,
  SwitchNode,
  LldpUplink,
  LldpConflict,
  LldpDuplicate,
  ConnectionType,
  ConfidenceLevel,
  WanTraffic,
  IncidentCounts,
  SecurityHintCounts,
  IntelSummary,
  IntelEventsPage,
  IntelIncidentsPage,
  IntelIncidentDetail,
  IntelSettingsResponse,
  ClientStabilityDetail,
  StabilityApView,
  StabilitySettingsResponse,
  StabilityTable,
  StabilityWindow,
  SwitchConflict,
  SwitchProvenance,
  UnknownDirectionLink,
} from './types';
import type { InternetReport, LoadInternetLog } from './internetlog/ilTypes';
import { limitRead, READ_LIMIT_MS } from './brand/readLimit';
import { setRouterNames } from './utils/routerNames';
import { clientDisplayName, clientVendor } from './utils/clientName';
import { parseRouterTraffic, parseUplinkTraffic, type UplinkTraffic } from './enterprise/traffic/trafficTopology';
import { adaptSwitchNodes, switchEdgeInfo, uplinkRank } from './switch/switchModel';

// ── Raw snapshot types ───────────────────────────────────────────────────

interface SnapshotNodeAttributes {
  cpu_usage?: number | null; // absent before the integration measured it
  cpu_load?: number;
  model?: string;
  board_name?: string;
  host_ip?: string;
  wan_proto?: string;
  wan_connected?: boolean;
  mac?: string;
  // interface attrs
  ssid?: string;
  band?: string;
  // client attrs
  ap_mac?: string;
  ip?: string;
  hostname?: string;
  radio?: string;
  signal?: number | null;
  is_wifi_client?: boolean;
  // richer client model (v1.22)
  vendor?: string | null;
  connection_type?: string;
  confidence?: string;
  source?: string;
  web_url?: string | null;
  last_seen?: string;
  link_speed?: number | null;
  interface?: string;
  // gateway WAN/connectivity attrs (native OpenWrt)
  wan_traffic?: WanTraffic;
  ping_ms?: number | null;
  ddns_status?: DdnsService[];
  [key: string]: unknown;
}

interface SnapshotNode {
  id: string;
  type: 'router' | 'interface' | 'client' | 'switch';
  label: string;
  managed?: boolean; // switch nodes: true = managed switch read over SNMP
  role?: string; // 'gateway' | 'ap' | 'unknown'
  ip?: string;   // WAN IP for routers
  status?: string;
  attributes: SnapshotNodeAttributes;
}

interface SnapshotEdge {
  id: string;
  from: string;
  to: string;
  relationship: string; // 'lan_uplink' | 'wifi_uplink' | 'mesh_member' | 'has_interface' | 'has_client'
  inferred?: boolean;
  stale?: boolean; // built from old data (an end router is offline); only present when true
  attributes?: {
    link_type?: string;
    signal?: number;
    [key: string]: unknown;
  };
}

interface SnapshotClient {
  mac: string;
  ap_mac: string; // router node id that owns this client
  signal: number | null;
  connected: boolean;
  last_seen?: string;
  stale?: boolean; // reporting router is offline; only present when true
}

interface Snapshot {
  generated_at: string;
  nodes: SnapshotNode[];
  edges: SnapshotEdge[];
  interfaces: unknown[];
  clients: SnapshotClient[];
  meta: Record<string, unknown>;
  router_names?: Record<string, string>; // Core router id -> name
  router_ids?: Record<string, string>; // config entry id -> Core router id
}

// ── Helpers ──────────────────────────────────────────────────────────────

/** Real CPU use in %; load average per core where the router does not give it. */
function cpuPercent(attributes?: SnapshotNodeAttributes): number | undefined {
  return attributes?.cpu_usage ?? attributes?.cpu_load;
}

function formatUptime(seconds: number): string {
  if (!seconds || seconds <= 0) return '';
  const d = Math.floor(seconds / 86400);
  const h = Math.floor((seconds % 86400) / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

/** Map internal band codes to display strings. */
function formatBand(raw: string): string {
  const b = raw.toLowerCase();
  if (b === '2.4g' || b === '2.4ghz' || b === '2g') return '2.4 GHz';
  if (b === '5g'   || b === '5ghz')                  return '5 GHz';
  if (b === '6g'   || b === '6ghz')                  return '6 GHz';
  return raw; // pass through anything else (e.g. "unknown" or empty)
}

/** Format seconds-since-connection as human duration: "5h 23m" or "42m". */
export function formatConnectedSince(seconds: number): string {
  if (!seconds || seconds <= 0) return '';
  const d = Math.floor(seconds / 86400);
  const h = Math.floor((seconds % 86400) / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h ${m}m`;
  if (m > 0) return `${m}m`;
  return `< 1m`;
}

/** Format a unix timestamp as "HH:MM (noch Xh Ym)" or "Abgelaufen". */
export function formatLeaseExpiry(unixTs: number): string {
  if (!unixTs || unixTs <= 0) return '';
  const expiry = new Date(unixTs * 1000);
  const now = Date.now();
  const diffMs = expiry.getTime() - now;
  if (diffMs <= 0) return 'Abgelaufen';
  const diffH = Math.floor(diffMs / 3_600_000);
  const diffM = Math.floor((diffMs % 3_600_000) / 60_000);
  const time = expiry.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
  if (diffH > 0) return `${time} (noch ${diffH}h ${diffM}m)`;
  return `${time} (noch ${diffM}m)`;
}

function guessCategory(hostname: string, ssid?: string): DeviceCategory {
  const h = (hostname || '').toLowerCase();
  const s = (ssid || '').toLowerCase();

  // Guest SSID or guest hostname → always guest
  if (s.includes('guest') || /guest/.test(h)) return 'guest';

  // Smartphones & tablets
  if (/iphone|ipad|ipod/.test(h)) return 'smartphone';
  if (/android|pixel[- ]?\d|oneplus|huawei|xiaomi|redmi|oppo|vivo|realme/.test(h)) return 'smartphone';
  if (/samsung|galaxy|sm-[a-z]\d{3}|sch-|sgh-/.test(h)) return 'smartphone';
  if (/motorola|moto[- g|z|e]|nokia|lg-|htc|sony.*xperia|fairphone/.test(h)) return 'smartphone';

  // Laptops & desktops
  if (/macbook|macmini|imac|mac-studio/.test(h)) return 'laptop';
  if (/thinkpad|thinkbook|ideapad|lenovo/.test(h)) return 'laptop';
  if (/latitude|xps|inspiron|optiplex|vostro/.test(h)) return 'laptop'; // Dell
  if (/elitebook|probook|pavilion|envy|omen/.test(h)) return 'laptop';  // HP
  if (/surface|msft/.test(h)) return 'laptop';
  if (/chromebook|acer|asus.*laptop|zenbook|vivobook/.test(h)) return 'laptop';
  if (/\bnotebook\b|\blaptop\b|\bdesktop\b|\bworkstation\b|\bpc\b/.test(h)) return 'laptop';

  // IoT / smart home / embedded
  if (/\b(shelly|tasmota|sonoff|wled|esphome|esp8266|esp32)\b/.test(h)) return 'iot';
  if (/\b(tuya|meross|govee|kasa|tplink|lifx|wemo|hue|ring|nest)\b/.test(h)) return 'iot';
  if (/\b(chromecast|firetv|appletv|shield|roku|fire-?tv|apple-?tv)\b/.test(h)) return 'iot';
  if (/\b(echo|alexa|homepod|google-home|nest-?hub)\b/.test(h)) return 'iot';
  if (/\b(synology|qnap|nas|diskstation)\b/.test(h)) return 'iot';
  if (/\b(printer|epson|canon|brother|hp.*deskjet|hp.*laserjet)\b/.test(h)) return 'iot';
  if (/\b(cam|camera|ipcam|doorbell|wyze|reolink|amcrest|hikvision|dahua)\b/.test(h)) return 'iot';
  if (/\b(sensor|bridge|hub|zigbee|zwave|z-wave|iot|smart)\b/.test(h)) return 'iot';
  if (/\b(plug|switch|bulb|strip|dimmer|relay|outlet)\b/.test(h)) return 'iot';
  if (/^(esp|shelly|tasmota|sonoff|wled|athom|blitzwolf)\d/.test(h)) return 'iot';

  return 'other';
}

function signalStatus(signal: number | null | undefined): NodeStatus {
  if (signal == null) return 'online';
  if (signal >= -70) return 'online';
  return 'warning';
}

// ── VLAN subnet matching ─────────────────────────────────────────────────

function ipToNum(ip: string): number {
  const p = ip.split('.').map(Number);
  return (((p[0] << 24) | (p[1] << 16) | (p[2] << 8) | p[3]) >>> 0);
}

function ipInSubnet(ip: string, gatewayIp: string, prefix: number): boolean {
  if (!ip || !gatewayIp || prefix <= 0) return false;
  const mask = prefix >= 32 ? 0xffffffff : (~0 << (32 - prefix)) >>> 0;
  return (ipToNum(ip) & mask) === (ipToNum(gatewayIp) & mask);
}

/** Return the VLAN ID for a client IP, or null if no match. */
function matchVlan(ip: string, vlans: import('./types').VlanInfo[]): number | null {
  if (!ip) return null;
  for (const v of vlans) {
    if (v.ipv4 && v.prefix != null && ipInSubnet(ip, v.ipv4, v.prefix)) return v.id;
  }
  return null;
}

/** Return the most-common VLAN ID among a list of vlanIds (null = unknown). */
function primaryVlan(vlanIds: (number | null | undefined)[]): number | undefined {
  const counts = new Map<number, number>();
  for (const id of vlanIds) {
    if (id != null) counts.set(id, (counts.get(id) ?? 0) + 1);
  }
  if (!counts.size) return undefined;
  return [...counts.entries()].sort((a, b) => b[1] - a[1])[0][0];
}

// ── Port adapter helpers ─────────────────────────────────────────────────

/** Strict IPv4 dotted-quad check → `http://<ip>` or undefined.
 *  Defense in depth: the link URL is always rebuilt client-side from a
 *  validated IP literal — never taken from a backend string. */
export function safeHttpUrl(ip: string | null | undefined): string | undefined {
  if (!ip) return undefined;
  const m = ip.match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/);
  if (!m) return undefined;
  for (let i = 1; i <= 4; i++) {
    const octet = parseInt(m[i], 10);
    if (octet > 255) return undefined;
  }
  return `http://${ip}`;
}

const PORT_CONFIDENCES: PortDeviceConfidence[] = ['high', 'medium', 'low', 'none'];

function adaptPortDevice(d: any): PortDevice {
  const confidence: PortDeviceConfidence = PORT_CONFIDENCES.includes(d?.confidence)
    ? d.confidence
    : 'none';
  return {
    mac: typeof d?.mac === 'string' ? d.mac : '',
    ip: typeof d?.ip === 'string' ? d.ip : undefined,
    name: typeof d?.name === 'string' && d.name ? d.name : undefined,
    vendor: typeof d?.vendor === 'string' && d.vendor ? d.vendor : undefined,
    source: typeof d?.source === 'string' ? d.source : undefined,
    confidence,
    webUrl: safeHttpUrl(d?.ip),
    isRouter: d?.is_router === true,
    routerNodeId:
      typeof d?.router_node_id === 'string' ? d.router_node_id : undefined,
    record: (d?.record as DeviceRecord | undefined) || undefined,
  };
}

/** Map one backend port_stats entry → PortStat.
 *  Every v1.21 field is optional; old snapshots yield undefined and the UI
 *  renders exactly the legacy view. */
export function adaptPortStat(p: any): PortStat {
  const devices = Array.isArray(p.connected_devices)
    ? p.connected_devices.map(adaptPortDevice)
    : undefined;
  const primary = p.primary_device ? adaptPortDevice(p.primary_device) : undefined;
  return {
    name: p.name,
    up: p.up,
    speed_mbps: p.speed_mbps,
    duplex: p.duplex,
    jack: typeof p.jack === 'boolean' ? p.jack : undefined,
    // byte counters (network.device statistics): the activity LED compares two snapshots
    rxBytes: typeof p.rx_bytes === 'number' && Number.isFinite(p.rx_bytes) ? p.rx_bytes : null,
    txBytes: typeof p.tx_bytes === 'number' && Number.isFinite(p.tx_bytes) ? p.tx_bytes : null,
    rxRate: typeof p.rx_rate === 'number' && Number.isFinite(p.rx_rate) ? p.rx_rate : null,
    txRate: typeof p.tx_rate === 'number' && Number.isFinite(p.tx_rate) ? p.tx_rate : null,
    vlanIds: p.vlan_ids ?? [],
    connectedDevice: p.connected_device ?? undefined,
    role: p.role === 'wan' || p.role === 'lan' ? p.role : undefined,
    connectedDevices: devices,
    primaryDevice: primary,
    deviceCount: typeof p.device_count === 'number' ? p.device_count : undefined,
    hasDownstreamSwitch: p.has_downstream_switch === true,
    webUrl: safeHttpUrl(primary?.ip),
    mappingConfidence: PORT_CONFIDENCES.includes(p.mapping_confidence)
      ? p.mapping_confidence
      : undefined,
  };
}

// ── LLDP router-uplink adapter ────────────────────────────────────────────

const CONFIDENCE_LEVELS: ConfidenceLevel[] = ['high', 'medium', 'low'];

function normConfidence(v: unknown): ConfidenceLevel | undefined {
  return typeof v === 'string' && (CONFIDENCE_LEVELS as string[]).includes(v)
    ? (v as ConfidenceLevel)
    : undefined;
}

function normConnectionType(v: unknown): ConnectionType | undefined {
  return v === 'wired' || v === 'wireless' || v === 'router_uplink' || v === 'unknown'
    ? v
    : undefined;
}

/** Map a router_uplink edge's attributes → LldpUplink. Every field is optional. */
function adaptLldp(attr: SnapshotEdge['attributes']): LldpUplink {
  const a = (attr ?? {}) as Record<string, unknown>;
  const str = (k: string): string | undefined =>
    typeof a[k] === 'string' && a[k] ? (a[k] as string) : undefined;
  const vlanTags = Array.isArray(a.vlan_tags)
    ? (a.vlan_tags as unknown[]).filter((n): n is number => typeof n === 'number')
    : undefined;
  const capabilities = Array.isArray(a.capabilities)
    ? (a.capabilities as unknown[]).filter((c): c is string => typeof c === 'string')
    : undefined;
  const conflicts = Array.isArray(a.conflicts)
    ? (a.conflicts as any[]).map((c): LldpConflict => ({
        source: typeof c?.source === 'string' ? c.source : 'unknown',
        fdb_port: typeof c?.fdb_port === 'string' ? c.fdb_port : undefined,
        lldp_port: typeof c?.lldp_port === 'string' ? c.lldp_port : undefined,
      }))
    : undefined;
  const duplicates = Array.isArray(a.lldp_duplicates)
    ? (a.lldp_duplicates as any[])
        .filter((d) => d && typeof d === 'object')
        .map((d): LldpDuplicate => ({
          observer: typeof d.observer === 'string' && d.observer ? d.observer : undefined,
          localInterface:
            typeof d.local_interface === 'string' && d.local_interface ? d.local_interface : undefined,
          localPort: typeof d.local_port === 'string' && d.local_port ? d.local_port : undefined,
          neighborPortId:
            typeof d.neighbor_port_id === 'string' && d.neighbor_port_id ? d.neighbor_port_id : undefined,
        }))
    : undefined;
  const direction = a.direction === 'one_way' ? 'one_way'
    : a.direction === 'bidirectional' ? 'bidirectional'
    : undefined;
  return {
    linkType: str('link_type'),
    detectionMethod: str('detection_method'),
    confidence: normConfidence(a.confidence),
    direction,
    fromPort: str('from_port') ?? str('from_interface'),
    toPort: str('to_port') ?? str('to_interface'),
    gatewayPort: str('gateway_port'),
    apPort: str('ap_port'),
    vlanTags: vlanTags && vlanTags.length ? vlanTags : undefined,
    neighborName: str('neighbor_name'),
    neighborHost: str('neighbor_host'),
    neighborMac: str('neighbor_mac'),
    neighborChassisId: str('neighbor_chassis_id'),
    neighborPortId: str('neighbor_port_id'),
    neighborPortDescription: str('neighbor_port_description'),
    managementIp: str('management_ip'),
    capabilities: capabilities && capabilities.length ? capabilities : undefined,
    conflicts: conflicts && conflicts.length ? conflicts : undefined,
    duplicates: duplicates && duplicates.length ? duplicates : undefined,
  };
}

// ── Gateway selection ─────────────────────────────────────────────────────

/** Minimal router-node shape needed to pick the gateway. */
export interface GatewayCandidate {
  id: string;
  role?: string;
  attributes?: { node_status?: unknown; wan_connected?: unknown; [key: string]: unknown } | null;
}

/**
 * Pick the router node to render as the gateway.
 *
 * Normally exactly one router has role=gateway. With zero or several the
 * choice must not depend on snapshot order:
 *   1. candidates = routers with role=gateway (all routers if there is none)
 *   2. prefer online ones (node_status !== 'offline')
 *   3. then the one with a connected WAN (wan_connected === true)
 *   4. stable tiebreak: lexicographically smallest node id
 * All other routers (including further gateways) are rendered as APs/peers.
 */
export function pickGatewayNode<T extends GatewayCandidate>(routerNodes: readonly T[]): T | undefined {
  if (routerNodes.length === 0) return undefined;
  const gateways = routerNodes.filter((n) => n.role === 'gateway');
  const candidates = gateways.length > 0 ? gateways : routerNodes;
  const rank = (n: T): number =>
    (n.attributes?.node_status === 'offline' ? 2 : 0) +
    (n.attributes?.wan_connected === true ? 0 : 1);
  return [...candidates].sort((a, b) => {
    const r = rank(a) - rank(b);
    if (r !== 0) return r;
    return a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
  })[0];
}

// ── Core adapter ─────────────────────────────────────────────────────────

/** Evidence behind one router uplink edge, same order as the backend
 *  (topology_mesh._uplink_rank): LLDP, cable (DHCP/ARP), the router seen as
 *  WLAN client of its parent, a WLAN uplink derived from its own mesh/STA
 *  interface, the subnet guess. */
export function edgeStrength(edge: { relationship: string; attributes?: Record<string, any> }): number {
  const method = String(edge.attributes?.detection_method ?? '');
  if (edge.relationship === 'router_uplink') return 5;
  if (method.startsWith('repeater_override(lldp')) return 4;
  if (edge.relationship === 'lan_uplink') return 3;
  if (edge.relationship === 'wifi_uplink' && method === 'wifi_client_mac') return 2;
  if (edge.relationship === 'wifi_uplink') return 1;
  return 0;
}

export function adaptSnapshot(snap: Snapshot): TopologyData {
  const routerNodes = snap.nodes.filter((n) => n.type === 'router');
  const clientNodes = snap.nodes.filter((n) => n.type === 'client');

  // Inter-router edges only
  const interRouterEdges = snap.edges.filter(
    (e) =>
      e.relationship === 'lan_uplink' ||
      e.relationship === 'wifi_uplink' ||
      e.relationship === 'mesh_member' ||
      e.relationship === 'router_uplink',
  );

  // Gateway: deliberate choice when zero or several routers claim the role.
  // Every other router (also a second "gateway") is rendered as an AP below.
  const gwNode = pickGatewayNode(routerNodes);

  if (!gwNode) {
    // A failed snapshot build arrives as HTTP 500 and is thrown by
    // fetchTopologyData before it gets here, so this is really "0 routers".
    return {
      gateway: {
        id: 'gw',
        name: 'Kein Router antwortet',
        model: '',
        ip: '',
        wanIp: '',
        uptime: '',
        status: 'offline',
      },
      accessPoints: [],
      clients: [],
      switchNodes: [],
      timestamp: snap.generated_at,
      noRouters: true,
    };
  }

  const gwAttr = gwNode.attributes ?? {};
  // The last poll of the main router failed: the backend still serves its
  // previous data. Old readings are no current ones (load, WAN flag, traffic).
  // The Internet test runs in Home Assistant; `ping_source` says the value is
  // current all the same: from the poll of another router (`fleet`) or from
  // the test Home Assistant ran by itself after the failed poll.
  const gwStale = gwAttr.node_status === 'offline';
  const pingCurrent = !gwStale || gwAttr.ping_source === 'fleet' || gwAttr.ping_source === 'home_assistant';
  const pingRaw = gwAttr.ping_ms as number | null | undefined;
  const gateway: Gateway = {
    id: gwNode.id,
    name: gwNode.label,
    model: gwAttr.model ?? '',
    ip: gwAttr.host_ip ?? '',
    wanIp: gwNode.ip ?? '',
    // The uptime of a router that does not answer is an old value.
    uptime: !gwStale && gwAttr.uptime != null ? formatUptime(gwAttr.uptime as number) : '',
    status: (gwAttr.node_status as NodeStatus | undefined) ?? 'online',
    wanConnected: !gwStale && typeof gwAttr.wan_connected === 'boolean' ? gwAttr.wan_connected : undefined,
    firmwareVersion: (gwAttr.firmware as string | undefined) || undefined,
    events: ((gwAttr.events as RouterEvent[] | undefined) ?? []).slice(0, 30),
    cpuLoad: gwStale ? undefined : cpuPercent(gwAttr),
    memUsage: gwStale ? undefined : gwAttr.mem_usage as number | undefined,
    // ping_pending: first poll after start, no ping yet → "unknown", not offline
    pingMs: gwAttr.ping_pending === true || !pingCurrent ? undefined : pingRaw,
    stale: gwStale || undefined,
    lastPingMs: !pingCurrent && typeof pingRaw === 'number' && pingRaw > 0 ? pingRaw : undefined,
    ddnsServices: (gwAttr.ddns_status as DdnsService[] | undefined) ?? [],
    wanTraffic: gwStale ? undefined : gwAttr.wan_traffic,
    lineTariff: adaptLineTariff(gwAttr.line_tariff),
    portStats: ((gwAttr.port_stats as any[] | undefined) ?? []).map(adaptPortStat),
    cpuHistoryBackend: (gwAttr.cpu_history as CpuHistoryPoint[] | undefined) ?? [],
    vlans: ((gwAttr.vlans as any[] | undefined) ?? []).map((v: any): VlanInfo => ({
      id: v.id,
      interface: v.interface,
      status: v.status ?? 'unknown',
      ipv4: v.ipv4_addr ?? undefined,
      prefix: v.prefix_len ?? undefined,
    })),
    vlansStale: (gwAttr.vlans_stale as boolean | undefined) ?? false,
    topologySnapshots: (gwAttr.topology_snapshots as TopologySnapshot[] | undefined) ?? [],
    entryId: (gwAttr.entry_id as string | undefined) || undefined,
    incidents: adaptIncidentCounts(gwAttr.incidents),
    securityHints: adaptSecurityHints(gwAttr.security_hints),
    traffic: parseRouterTraffic(gwAttr),
  };

  // AP nodes = all router nodes that are not the gateway
  const apRouterNodes = routerNodes.filter((n) => n.id !== gwNode.id);

  // Switch nodes (inferred and managed); an AP whose parent is one of them
  // gets a switch line, with the edge's provenance and switch port.
  const switchNodes: SwitchNode[] = adaptSwitchNodes(snap.nodes, snap.edges, gwNode.id);
  const switchIds = new Set(switchNodes.map((s) => s.id));
  const managedSwitchIds = new Set(switchNodes.filter((s) => s.managed).map((s) => s.id));

  // Build uplink map: ap_id → uplink info (from inter-router edges)
  const uplinkMap = new Map<string, {
    uplinkTo: string;
    uplinkType: UplinkType;
    backhaulSignal: number | null;
    backhaulSignalKnown: boolean;
    gatewayPort?: string;
    apPort?: string;
    vlanTags?: number[];
    lldp?: LldpUplink;
    stale: boolean;
    traffic?: UplinkTraffic;
    rank: number;
    provenance?: SwitchProvenance;
    switchPort?: number | null;
    conflict?: SwitchConflict[];
    configuredMatches?: boolean;
  }>();
  // Several incoming uplinks (contract 7.8): the owner's entry on a managed
  // switch wins over any other edge; then measured before derived
  // (edgeStrength); on a tie the first edge in the snapshot. The strongest
  // edges are placed first, so the result does not depend on the edge order,
  // and an edge that would close a loop is skipped (mesh peers list each
  // other as clients; the router keeps its next candidate).
  // A measured link without evidence for its direction (backend
  // `direction_known: false`) is no uplink candidate: it must not push aside a
  // backed uplink, and its from/to is only an order, never parent -> child.
  const unknownDirectionLinks: UnknownDirectionLink[] = interRouterEdges
    .filter((e) => e.attributes?.direction_known === false)
    .map((e) => ({
      id: e.id,
      a: e.from,
      b: e.to,
      aPort: (e.attributes?.from_port as string | undefined) || undefined,
      bPort: (e.attributes?.to_port as string | undefined) || undefined,
      vlanTags: Array.isArray(e.attributes?.vlan_tags) && e.attributes.vlan_tags.length
        ? (e.attributes.vlan_tags as number[]) : undefined,
      wireless: e.attributes?.link_type === 'wifi',
    }));
  const rankedEdges = interRouterEdges
    .filter((e) => e.attributes?.direction_known !== false)
    .map((edge, idx) => ({ edge, idx, rank: uplinkRank(edge, managedSwitchIds) * 10 + edgeStrength(edge) }))
    .sort((a, b) => b.rank - a.rank || a.idx - b.idx);
  const closesLoop = (from: string, apId: string): boolean => {
    let node: string | undefined = from;
    for (let steps = 0; node !== undefined && steps <= uplinkMap.size; steps++) {
      if (node === apId) return true;
      node = uplinkMap.get(node)?.uplinkTo;
    }
    return false;
  };
  for (const { edge, rank } of rankedEdges) {
    const apId = edge.to;
    if (apId === gwNode.id) continue;
    if (uplinkMap.has(apId) || closesLoop(edge.from, apId)) continue;
    const fromSwitch = switchIds.has(edge.from);
    const isRouterUplink = edge.relationship === 'router_uplink';
    // wifi_uplink  = WiFi backhaul (verified via STA-MAC or repeater override) → "WLAN Repeater"
    // lan_uplink   = ethernet uplink (DHCP / ARP / FDB-confirmed)              → "Kabel"
    // mesh_member  = subnet-fallback (unverified)                              → "Mesh?"
    // router_uplink = LLDP-verified router↔router link (high confidence)        → "Router-Uplink"
    const uplinkType: UplinkType =
      edge.relationship === 'wifi_uplink' ? 'repeater' :
      edge.relationship === 'mesh_member' ? 'mesh' :
      isRouterUplink ? 'router_uplink' :
      'wired';
    // Real signal value or null — never silently fall back to a sentinel that
    // looks like a measurement (was -60, which masqueraded as "real signal" in
    // the Wiring view). null lets the UI distinguish "no data" from "actual −60 dBm".
    const sigRaw = edge.attributes?.signal;
    const backhaulSignal: number | null =
      typeof sigRaw === 'number' && sigRaw < 0 ? sigRaw : null;
    const lldp = isRouterUplink ? adaptLldp(edge.attributes) : undefined;
    // Physical ports: for LLDP links prefer from_port/to_port; the gateway-side
    // port badge on the AP card comes from gateway_port (falls back to from_port).
    const gatewayPort =
      (edge.attributes?.gateway_port as string | undefined) ||
      lldp?.gatewayPort ||
      lldp?.fromPort ||
      undefined;
    const apPortRaw = edge.attributes?.ap_port as string | null | undefined;
    const apPort = apPortRaw ?? lldp?.apPort ?? lldp?.toPort ?? undefined;
    const vlanTagsRaw = edge.attributes?.vlan_tags as number[] | undefined;
    const vlanTags = Array.isArray(vlanTagsRaw) && vlanTagsRaw.length
      ? vlanTagsRaw
      : lldp?.vlanTags;
    uplinkMap.set(apId, {
      uplinkTo: edge.from,
      uplinkType,
      backhaulSignal,
      backhaulSignalKnown: backhaulSignal !== null,
      gatewayPort,
      apPort,
      vlanTags,
      lldp,
      stale: edge.stale === true,
      traffic: isRouterUplink ? parseUplinkTraffic(edge.attributes) : undefined,
      rank,
      ...(fromSwitch ? switchEdgeInfo(edge) : {}),
    });
  }

  // Count clients per router (from the clients array, ap_mac = router id)
  const clientCountMap = new Map<string, number>();
  // Only devices the router confirms in its current poll; those of a router
  // that does not answer (stale) are old records and counted apart.
  const staleCountMap = new Map<string, number>();
  for (const c of snap.clients) {
    const map = c.stale === true ? staleCountMap : clientCountMap;
    map.set(c.ap_mac, (map.get(c.ap_mac) ?? 0) + 1);
  }

  // Build ssids per router: has_interface edges → interface nodes with ssid+band
  const ssidsByRouter = new Map<string, SsidInfo[]>();
  const ifaceNodes = snap.nodes.filter((n) => n.type === 'interface');
  const ifaceById = new Map(ifaceNodes.map((n) => [n.id, n]));
  for (const edge of snap.edges) {
    if (edge.relationship !== 'has_interface') continue;
    const iface = ifaceById.get(edge.to);
    if (!iface) continue;
    const ssid = iface.attributes?.ssid as string | undefined;
    const band = iface.attributes?.band as string | undefined;
    const channel = iface.attributes?.channel as number | undefined;
    if (!ssid) continue;
    const list = ssidsByRouter.get(edge.from) ?? [];
    const formattedBand = band ? formatBand(band) : '';
    // The way a repeater joins another router is no network for devices, so it never counts as "on".
    const off = iface.attributes?.enabled === false || /^(sta|wds-sta|client|mesh)/i.test(String(iface.attributes?.mode ?? ''));
    const known = list.find((s) => s.ssid === ssid && s.band === formattedBand);
    if (!known) {
      list.push({ ssid, band: formattedBand, channel, ...(off ? { off } : {}) });
    } else if (!off && known.off) {
      // the network that is on wins, with its own channel: the other one sends nothing
      delete known.off;
      known.channel = channel;
    }
    ssidsByRouter.set(edge.from, list);
  }

  const accessPoints: AccessPoint[] = apRouterNodes.map((n) => {
    const uplink = uplinkMap.get(n.id);
    const gwPort = uplink?.gatewayPort;
    const gwPortStat = gwPort
      ? (gateway.portStats ?? []).find((p) => p.name === gwPort)
      : undefined;
    return {
      id: n.id,
      name: n.label,
      model: n.attributes?.model ?? '',
      ip: n.attributes?.host_ip ?? '',
      uplinkType: uplink?.uplinkType ?? 'wired',
      uplinkTo: uplink?.uplinkTo ?? gwNode.id,
      ...(!uplink ? { uplinkGuess: 'none' as const } : uplink.uplinkType === 'mesh' ? { uplinkGuess: 'subnet' as const } : {}),
      clientCount: clientCountMap.get(n.id) ?? 0,
      lastSeenCount: staleCountMap.get(n.id) || undefined,
      backhaulSignal: uplink?.backhaulSignal ?? -60,
      backhaulSignalKnown: uplink?.backhaulSignalKnown ?? false,
      uptime: n.attributes?.node_status !== 'offline' && n.attributes?.uptime != null ? formatUptime(n.attributes.uptime as number) : undefined,
      status: (n.attributes?.node_status as NodeStatus | undefined) ?? 'online',
      firmwareVersion: (n.attributes?.firmware as string | undefined) || undefined,
      events: ((n.attributes?.events as RouterEvent[] | undefined) ?? []).slice(0, 30),
      ssids: ssidsByRouter.get(n.id) ?? [],
      // a router that does not answer: its old load is no current one
      cpuLoad: n.attributes?.node_status === 'offline' ? undefined : cpuPercent(n.attributes),
      memUsage: n.attributes?.node_status === 'offline' ? undefined : n.attributes?.mem_usage as number | undefined,
      cpuHistoryBackend: (n.attributes?.cpu_history as CpuHistoryPoint[] | undefined) ?? [],
      gatewayPort: gwPort,
      gatewayPortSpeed: gwPortStat?.speed_mbps ?? null,
      gatewayPortUp: gwPortStat?.up ?? false,
      apPort: uplink?.apPort,
      vlanTags: uplink?.vlanTags,
      portStats: ((n.attributes?.port_stats as any[] | undefined) ?? []).map(adaptPortStat),
      lldpUplink: uplink?.lldp,
      uplinkStale: uplink?.stale || undefined,
      entryId: (n.attributes?.entry_id as string | undefined) || undefined,
      incidents: adaptIncidentCounts(n.attributes?.incidents),
      securityHints: adaptSecurityHints(n.attributes?.security_hints),
      traffic: parseRouterTraffic(n.attributes),
      uplinkTraffic: uplink?.traffic,
      uplinkProvenance: uplink?.provenance,
      switchPort: uplink?.provenance ? uplink.switchPort : undefined,
      uplinkConflict: uplink?.conflict,
      uplinkConfirmed: uplink?.configuredMatches || undefined,
    };
  });

  // Also extract SSIDs for gateway
  const gatewaySsids = ssidsByRouter.get(gwNode.id) ?? [];
  gateway.ssids = gatewaySsids.length > 0 ? gatewaySsids : undefined;

  // Stale client MACs from the clients array (fallback for client nodes
  // without attributes.stale).
  const staleClientMacs = new Set(
    snap.clients.filter((c) => c.stale === true).map((c) => c.mac.toLowerCase()),
  );

  // Build client list from client nodes
  const clients: Client[] = clientNodes.map((n) => {
    const attr = n.attributes;
    const rawSignal = attr?.signal as number | null | undefined;
    // A radio signal is below 0 dBm; drivers without a reading send 0.
    const signal = rawSignal != null && rawSignal < 0 ? rawSignal : null;
    const hostname = (attr?.hostname as string) || n.label || (attr?.mac as string) || '';
    const apId = (attr?.ap_mac as string) ?? gwNode.id;

    const connectedSince = attr?.connected_since as number | undefined;
    const dhcpExpires = attr?.dhcp_expires as number | undefined;
    const rawBand = (attr?.band as string) ?? '';

    const mac = (attr?.mac as string) ?? '';
    const ip = (attr?.ip as string) ?? '';
    // Manufacturer: the HA device registry, then the vendor the backend found
    // for the MAC (IEEE list). Private (randomised) MACs have no vendor.
    const { randomMac, manufacturer: vendor, vendor: serverVendor } = clientVendor({
      mac,
      randomMac: typeof attr?.random_mac === 'boolean' ? attr.random_mac : undefined,
      haManufacturer: (attr?.ha_manufacturer as string | undefined) || undefined,
      serverVendor: (attr?.vendor as string | null | undefined) || undefined,
    });
    const haName = (attr?.ha_name as string | undefined) || undefined;
    const record = (attr?.record as DeviceRecord | undefined) || undefined;
    const haNameSource = attr?.ha_name_source === 'record' || attr?.ha_name_source === 'user' || attr?.ha_name_source === 'device'
      ? attr.ha_name_source
      : undefined;
    const haModel = (attr?.ha_model as string | undefined) || undefined;
    const connectionType = normConnectionType(attr?.connection_type);
    const confidence = normConfidence(attr?.confidence);
    const source = (attr?.source as string | undefined) || undefined;
    // Defense in depth: only expose a web link when the server flagged the
    // client reachable (web_url present), and always rebuild the URL from the
    // validated IP literal — never trust the backend string directly.
    const webUrl = attr?.web_url ? safeHttpUrl(ip) : undefined;
    const lastSeen = (attr?.last_seen as string | undefined) || undefined;
    const linkSpeedRaw = attr?.link_speed;
    const linkSpeed = typeof linkSpeedRaw === 'number' && linkSpeedRaw > 0 ? linkSpeedRaw : undefined;
    const iface = (attr?.interface as string | undefined) || undefined;
    return {
      id: n.id,
      name: clientDisplayName({ mac, haName, hostname, manufacturer: vendor, randomMac }),
      hostname,
      ip,
      mac,
      apId,
      category: kindCategory(record?.kind) ?? guessCategory(hostname, attr?.ssid as string | undefined),
      signal: signal ?? -65,
      signalKnown: signal != null,
      band: rawBand ? formatBand(rawBand) : '',
      status: signalStatus(signal),
      manufacturer: vendor,
      connectedSince: connectedSince && connectedSince > 0 ? connectedSince : undefined,
      securityHints: adaptSecurityHints(attr?.security_hints),
      recentDrops: adaptRecentDrops(attr?.recent_drops),
      dhcpExpires: dhcpExpires && dhcpExpires > 0 ? dhcpExpires : undefined,
      rxBytes: attr?.rx_bytes as number | null | undefined,
      txBytes: attr?.tx_bytes as number | null | undefined,
      vlanId: matchVlan(ip, gateway.vlans ?? []) ?? undefined,
      isWifiClient: (attr?.is_wifi_client as boolean | undefined) ?? (rawSignal != null),
      vendor: serverVendor,
      connectionType,
      confidence,
      source,
      webUrl,
      lastSeen,
      linkSpeed,
      iface,
      haName,
      haNameSource,
      record,
      haModel,
      randomMac,
      stale: attr?.stale === true || (mac !== '' && staleClientMacs.has(mac.toLowerCase())) || undefined,
    };
  });

  // Assign primaryVlanId to APs now that clients are available
  for (const ap of accessPoints) {
    const apClients = clients.filter(c => c.apId === ap.id);
    ap.primaryVlanId = primaryVlan(apClients.map(c => c.vlanId ?? null));
  }

  return {
    gateway,
    accessPoints,
    clients,
    switchNodes,
    timestamp: snap.generated_at,
    ...(unknownDirectionLinks.length ? { unknownDirectionLinks } : {}),
    intelligence: adaptIntelligenceMeta(snap.meta?.intelligence),
    ...(typeof snap.meta?.devices_as_of === 'string' ? { devicesAsOf: snap.meta.devices_as_of } : {}),
  };
}

/** `attributes.incidents` of a router node (P7); undefined = engine not running. */
function adaptIncidentCounts(raw: unknown): IncidentCounts | undefined {
  if (!raw || typeof raw !== 'object') return undefined;
  const r = raw as Record<string, unknown>;
  const n = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : 0);
  return { critical: n(r.critical), warning: n(r.warning), info: n(r.info) };
}

/** `attributes.security_hints` of a router or client; undefined = nothing open. */
function adaptSecurityHints(raw: unknown): SecurityHintCounts | undefined {
  const c = adaptIncidentCounts(raw);
  return c && c.critical + c.warning > 0 ? { critical: c.critical, warning: c.warning } : undefined;
}

/** `attributes.line_tariff` of the gateway; undefined = the user entered none. */
function adaptLineTariff(raw: unknown): { down?: number; up?: number } | undefined {
  if (!raw || typeof raw !== 'object') return undefined;
  const r = raw as Record<string, unknown>;
  const n = (v: unknown) => (typeof v === 'number' && v > 0 ? v : undefined);
  const down = n(r.down_mbit), up = n(r.up_mbit);
  return down || up ? { ...(down ? { down } : {}), ...(up ? { up } : {}) } : undefined;
}

/** `attributes.recent_drops` of a client; undefined = none counted or module off. */
function adaptRecentDrops(raw: unknown): { count: number; since: string } | undefined {
  if (!raw || typeof raw !== 'object') return undefined;
  const r = raw as Record<string, unknown>;
  return typeof r.count === 'number' && r.count > 0 && typeof r.since === 'string'
    ? { count: Math.round(r.count), since: r.since } : undefined;
}

/** `meta.intelligence` of the snapshot (P7). */
function adaptIntelligenceMeta(raw: unknown): TopologyData['intelligence'] {
  if (!raw || typeof raw !== 'object') return undefined;
  const r = raw as Record<string, unknown>;
  return {
    fleetScore: typeof r.fleet_score === 'number' ? r.fleet_score : null,
    coverage: typeof r.coverage === 'number' ? r.coverage : 0,
  };
}

// ── HA API fetch ─────────────────────────────────────────────────────────

/** HA hass object — only the parts we need. */
export interface HassLike {
  callApi<T>(method: 'GET' | 'POST', path: string, parameters?: Record<string, unknown>): Promise<T>;
  /** Home Assistant's own way to call an action (used for switches only, remote/switchApi.ts). */
  callService?(domain: string, service: string, data?: Record<string, unknown>, target?: { entity_id: string }, notifyOnError?: boolean): Promise<unknown>;
  user?: { is_admin?: boolean };
  /** Language of the user's Home Assistant profile, e.g. "de" or "en-GB". */
  language?: string;
  // The real HA Auth object (home-assistant-js-websocket) exposes the token
  // under auth.data.access_token — there is no auth.accessToken property.
  auth?: {
    data?: { access_token?: string };
    expired?: boolean;
    refreshAccessToken?: () => Promise<void>;
  };
}

/** Ask HA for a new access token; false if not possible or it failed. */
async function refreshToken(hass: HassLike): Promise<boolean> {
  const refresh = hass.auth?.refreshAccessToken;
  if (typeof refresh !== 'function') return false;
  try {
    await refresh.call(hass.auth);
    return true;
  } catch {
    return false;
  }
}

/** Snapshot request failed with an HTTP status (401, 403, 410, 500, …). */
export class TopologyFetchError extends Error {
  readonly status: number | null;
  /** Error code of the backend, where the route sends one. */
  readonly code?: string;

  constructor(message: string, status: number | null, code?: string) {
    super(message);
    this.name = 'TopologyFetchError';
    this.status = status;
    this.code = code;
  }
}

export { READ_LIMIT_MS };
const READ_LIMIT_NOTE = 'timeout';

/**
 * Give a read at most `ms` (brand/readLimit.ts). Only for reads: an action
 * that writes may take long on a router, and giving it up would call a
 * running change "failed". `stop` is the caller's own signal (a card that closes).
 */
export function withReadLimit<T>(work: (signal: AbortSignal) => Promise<T>, ms: number = READ_LIMIT_MS, stop?: AbortSignal): Promise<T> {
  return limitRead(work, () => new TopologyFetchError(`HTTP 408: ${READ_LIMIT_NOTE}`, 408, 'timeout'), ms, stop);
}

/** Return the access token the panel would send (undefined = callApi path). */
export function hassAccessToken(hass: HassLike | null): string | undefined {
  return hass?.auth?.data?.access_token;
}

/** Pull a short error text out of a JSON error body (meta.error / message). */
function errorDetail(body: unknown): string | undefined {
  if (!body || typeof body !== 'object') return undefined;
  const b = body as { meta?: { error?: unknown }; message?: unknown };
  if (typeof b.meta?.error === 'string') return b.meta.error;
  if (typeof b.message === 'string') return b.message;
  return undefined;
}

/** The `code` of a JSON error body. */
function errorCode(body: unknown): string | undefined {
  const code = body && typeof body === 'object' ? (body as { code?: unknown }).code : undefined;
  return typeof code === 'string' ? code : undefined;
}

/**
 * Normalise an error from either fetch path into a TopologyFetchError.
 *
 * hass.callApi() rejects with a plain object `{ error, status_code, body }`
 * (not an Error), so the status has to be read from there; anything else
 * (network failure, AbortError) is passed through unchanged.
 */
function toFetchError(err: unknown): unknown {
  if (err instanceof TopologyFetchError) return err;
  if (err && typeof err === 'object' && !(err instanceof Error)) {
    const e = err as { status_code?: unknown; status?: unknown; body?: unknown; error?: unknown };
    const status =
      typeof e.status_code === 'number' ? e.status_code
      : typeof e.status === 'number' ? e.status
      : null;
    if (status !== null) {
      const detail = errorDetail(e.body) ?? (typeof e.error === 'string' ? e.error : undefined);
      return new TopologyFetchError(detail ? `HTTP ${status}: ${detail}` : `HTTP ${status}`, status, errorCode(e.body));
    }
  }
  return err;
}

/**
 * Fetch topology snapshot.
 *
 * Preferred: window.fetch() with Bearer token extracted from hass.auth.
 * This bypasses HA's navigation AbortController (which fires "Transition was
 * skipped" and cancels callApi calls during panel transitions).
 *
 * Fallback: hass.callApi() — used if no token is available.
 *
 * Both paths throw a TopologyFetchError carrying the HTTP status on a
 * non-2xx answer, so the caller can tell 401 / 403 / 500 apart.
 */
export async function fetchTopologyData(hass: HassLike): Promise<TopologyData> {
  // An access token that is known to be expired would only earn a 401.
  if (hass.auth?.expired) await refreshToken(hass);
  try {
    return adaptSnapshot(await fetchSnapshot(hass));
  } catch (err) {
    if (!(err instanceof TopologyFetchError) || err.status !== 401) throw err;
  }
  // First 401: retry exactly once with a refreshed token. Without a token
  // to refresh, use hass.callApi — it refreshes the token itself.
  const refreshed = await refreshToken(hass);
  return adaptSnapshot(await fetchSnapshot(hass, !refreshed));
}

async function fetchSnapshot(hass: HassLike, forceCallApi = false): Promise<Snapshot> {
  const snap = await withReadLimit(signal => readSnapshot(hass, forceCallApi, signal));
  setRouterNames(snap.router_names, snap.router_ids);
  return snap;
}

async function readSnapshot(hass: HassLike, forceCallApi: boolean, signal: AbortSignal): Promise<Snapshot> {
  const token = forceCallApi ? undefined : hassAccessToken(hass);
  let snap: Snapshot;

  try {
    if (token) {
      const response = await window.fetch('/api/openwrt_topology/snapshot', {
        headers: { Authorization: `Bearer ${token}` },
        signal,
      });
      if (!response.ok) {
        let detail: string | undefined;
        try {
          detail = errorDetail(await response.json());
        } catch {
          detail = undefined; // non-JSON body (e.g. 410 text)
        }
        throw new TopologyFetchError(
          detail ? `HTTP ${response.status}: ${detail}` : `HTTP ${response.status}`,
          response.status,
        );
      }
      snap = (await response.json()) as Snapshot;
    } else {
      snap = await hass.callApi<Snapshot>('GET', 'openwrt_topology/snapshot');
    }
  } catch (err) {
    throw toFetchError(err);
  }
  return snap;
}

// ── Network intelligence API (P7) ────────────────────────────────────────

/** Query values; undefined / '' entries are left out. */
export type IntelQuery = Record<string, string | number | undefined>;

function queryString(query?: IntelQuery): string {
  if (!query) return '';
  const parts = Object.entries(query)
    .filter(([, v]) => v !== undefined && v !== '')
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`);
  return parts.length ? `?${parts.join('&')}` : '';
}

function requestOnce<T>(hass: HassLike, method: 'GET' | 'POST', path: string, body: unknown, forceCallApi: boolean, stop?: AbortSignal): Promise<T> {
  if (method !== 'GET') return sendOnce<T>(hass, method, path, body, forceCallApi);
  return withReadLimit(signal => sendOnce<T>(hass, method, path, body, forceCallApi, signal), READ_LIMIT_MS, stop);
}

async function sendOnce<T>(
  hass: HassLike,
  method: 'GET' | 'POST',
  path: string,
  body: unknown,
  forceCallApi: boolean,
  signal?: AbortSignal,
): Promise<T> {
  const token = forceCallApi ? undefined : hassAccessToken(hass);
  try {
    if (token) {
      const response = await window.fetch(`/api/${path}`, {
        method,
        headers: {
          Authorization: `Bearer ${token}`,
          ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        },
        body: body !== undefined ? JSON.stringify(body) : undefined,
        signal,
      });
      if (!response.ok) {
        let detail: string | undefined;
        let code: string | undefined;
        try {
          const parsed = await response.json();
          code = errorCode(parsed);
          const errors = (parsed as { errors?: unknown }).errors;
          detail = Array.isArray(errors) && errors.length
            ? errors.map(String).join('; ')
            : errorDetail(parsed);
        } catch {
          detail = undefined;
        }
        throw new TopologyFetchError(
          detail ? `HTTP ${response.status}: ${detail}` : `HTTP ${response.status}`,
          response.status,
          code,
        );
      }
      return (await response.json()) as T;
    }
    return await hass.callApi<T>(
      method,
      path,
      body as Record<string, unknown> | undefined,
    );
  } catch (err) {
    throw toFetchError(err);
  }
}

/**
 * One JSON request to `/api/<path>`; a 401 is retried once with a refreshed token.
 * `stop` ends a read the caller no longer waits for; a write is never ended.
 */
export async function apiRequest<T>(
  getHass: () => HassLike | null,
  method: 'GET' | 'POST',
  path: string,
  body?: unknown,
  stop?: AbortSignal,
): Promise<T> {
  const hass = getHass();
  if (!hass) throw new TopologyFetchError('Home Assistant not connected', null);
  if (hass.auth?.expired) await refreshToken(hass);
  try {
    return await requestOnce<T>(hass, method, path, body, false, stop);
  } catch (err) {
    if (!(err instanceof TopologyFetchError) || err.status !== 401) throw err;
  }
  const refreshed = await refreshToken(hass);
  return requestOnce<T>(hass, method, path, body, !refreshed, stop);
}

/** One request below /api/openwrt_topology/. */
export const panelRequest = <T,>(getHass: () => HassLike | null, method: 'GET' | 'POST', path: string, body?: unknown): Promise<T> =>
  apiRequest<T>(getHass, method, `openwrt_topology/${path}`, body);

const intelRequest = <T,>(getHass: () => HassLike | null, method: 'GET' | 'POST', path: string, body?: unknown): Promise<T> =>
  panelRequest<T>(getHass, method, `intelligence/${path}`, body);

/** Client of /api/openwrt_topology/intelligence/* (reads engine memory only). */
export interface IntelApi {
  /** True when the HA user is an administrator (write actions are shown). */
  isAdmin(): boolean;
  summary(): Promise<IntelSummary>;
  events(query?: IntelQuery): Promise<IntelEventsPage>;
  incidents(query?: IntelQuery): Promise<IntelIncidentsPage>;
  incident(id: string): Promise<IntelIncidentDetail>;
  setIncidentStatus(
    id: string,
    status: 'acknowledged' | 'ignored' | 'active',
    ignoreDays?: number,
  ): Promise<IntelIncidentDetail>;
  settings(): Promise<IntelSettingsResponse>;
  saveSettings(patch: Record<string, unknown>): Promise<IntelSettingsResponse>;
  /** Client stability table (one page, worst first by default). */
  clients(query?: IntelQuery): Promise<StabilityTable>;
  client(mac: string, window: StabilityWindow): Promise<ClientStabilityDetail>;
  clientAps(window: StabilityWindow): Promise<StabilityApView>;
  /** Devices that keep dropping out, last seven days. */
  trouble(): Promise<TroubleData>;
  clientSettings(): Promise<StabilitySettingsResponse>;
  saveClientSettings(patch: Record<string, unknown>): Promise<StabilitySettingsResponse>;
}

/** Build the client; `getHass` is read on every call (HA swaps the object). */
export function createIntelApi(getHass: () => HassLike | null): IntelApi {
  return {
    isAdmin: () => getHass()?.user?.is_admin === true,
    summary: () => intelRequest(getHass, 'GET', 'summary'),
    events: (query) => intelRequest(getHass, 'GET', `events${queryString(query)}`),
    incidents: (query) => intelRequest(getHass, 'GET', `incidents${queryString(query)}`),
    incident: (id) => intelRequest(getHass, 'GET', `incidents/${encodeURIComponent(id)}`),
    setIncidentStatus: (id, status, ignoreDays) =>
      intelRequest(getHass, 'POST', `incidents/${encodeURIComponent(id)}`, {
        status,
        ...(ignoreDays !== undefined ? { ignore_days: ignoreDays } : {}),
      }),
    settings: () => intelRequest(getHass, 'GET', 'settings'),
    saveSettings: (patch) => intelRequest(getHass, 'POST', 'settings', patch),
    clients: (query) => intelRequest(getHass, 'GET', `clients${queryString(query)}`),
    client: (mac, window) =>
      intelRequest(getHass, 'GET', `clients/${encodeURIComponent(mac)}${queryString({ window })}`),
    clientAps: (window) => intelRequest(getHass, 'GET', `clients/aps${queryString({ window })}`),
    trouble: () => intelRequest(getHass, 'GET', 'clients/trouble'),
    clientSettings: () => intelRequest(getHass, 'GET', 'clients/settings'),
    saveClientSettings: (patch) => intelRequest(getHass, 'POST', 'clients/settings', patch),
  };
}

/**
 * Client of /api/openwrt_topology/internet_log; `getHass` is read on every call.
 * A read like every other: without an answer it is given up after `limitMs`.
 */
export function createInternetLogApi(getHass: () => HassLike | null, limitMs: number = READ_LIMIT_MS): LoadInternetLog {
  return async days => {
    const hass = getHass();
    if (!hass) throw new TopologyFetchError('Home Assistant not connected', null);
    try {
      return await withReadLimit(() => hass.callApi<InternetReport>('GET', `openwrt_topology/internet_log?days=${days}`), limitMs);
    } catch (err) {
      throw toFetchError(err);
    }
  };
}
