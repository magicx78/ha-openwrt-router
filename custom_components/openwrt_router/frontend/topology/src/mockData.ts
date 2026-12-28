import { TopologyData, SwitchPort, SwitchPortDevice } from './types';
import { clientDisplayName } from './utils/clientName';
import { adaptPortStat } from './api';

const MOCK_PORT_DEVICES: Record<number, SwitchPortDevice[]> = {
  4: [{ name: 'nas', ip: '192.0.2.20' }],
  8: [{ name: 'drucker', ip: '192.0.2.30' }],
  9: [{ name: null, ip: '192.0.2.40', vendor: 'AVM FRITZ!' }],
  10: [{ name: 'kamera-hof', ip: '192.0.2.50' }, { name: 'kamera-tor', ip: '192.0.2.51' }],
  11: [{ name: 'homeassistant', ip: '192.0.2.60' }],
  14: [{ name: 'shelly-keller', ip: '192.0.2.70' }],
};

const MOCK_SWITCH_ID = 'switch:managed:mock_switch';

const device = (mac: string, ip: string | null, name: string | null, source: string, confidence: string, extra: Record<string, unknown> = {}) =>
  ({ mac, ip, name, source, confidence, ...extra });
const CAM = device('de:ad:be:ef:00:01', '10.10.10.23', 'reolink-cam', 'fdb+dhcp+arp', 'high');
const AP1 = device('de:ad:be:ef:00:02', '10.10.10.2', 'aProuter2', 'trunk_map', 'high', { is_router: true, router_node_id: 'ap1' });

/**
 * Gateway port_stats as topology_diagnostic._slim_port_stats sends them for a
 * Cudy WR3000 (2026-12-06): DSA ports wan/lan1-3, and what network.device also
 * reports — the DSA conduit eth0, Wi-Fi interfaces, WireGuard (jack: false).
 */
export const MOCK_GATEWAY_PORT_STATS = [
  {
    name: 'wan', up: true, speed_mbps: 1000, duplex: 'full', vlan_ids: [], jack: true,
    rx_bytes: 9_400_000_000, tx_bytes: 1_200_000_000,
    role: 'wan', connected_devices: [], device_count: 0, mapping_confidence: 'none',
  },
  {
    // single device, full identity → high confidence + name badge
    name: 'lan1', up: true, speed_mbps: 100, duplex: 'full', vlan_ids: [10], jack: true,
    rx_bytes: 310_000_000, tx_bytes: 42_000_000,
    role: 'lan', connected_device: 'reolink-cam', connected_devices: [CAM], primary_device: CAM,
    device_count: 1, has_downstream_switch: false, mapping_confidence: 'high',
  },
  {
    // AP + extra device behind an unmanaged switch → "Switch/AP" badge
    name: 'lan2', up: true, speed_mbps: 1000, duplex: 'full', vlan_ids: [10, 20], jack: true,
    rx_bytes: 7_800_000_000, tx_bytes: 6_100_000_000,
    role: 'lan', connected_device: 'aProuter2',
    connected_devices: [
      AP1,
      device('de:ad:be:ef:00:03', '10.10.10.40', null, 'fdb+arp', 'medium', { vendor: 'Sonos' }),
      device('de:ad:be:ef:00:04', null, null, 'fdb', 'medium'),
    ],
    primary_device: AP1, device_count: 3, has_downstream_switch: true, mapping_confidence: 'high',
  },
  {
    // link up, no FDB entries → "Unbekannt"; trunk with four VLANs; quiet (counters never move)
    name: 'lan3', up: true, speed_mbps: 1000, duplex: 'full', vlan_ids: [10, 20, 30, 40], jack: true,
    rx_bytes: 1_000, tx_bytes: 2_000,
    role: 'lan', connected_devices: [], device_count: 0, mapping_confidence: 'none',
  },
  { name: 'eth0', up: true, speed_mbps: 2500, duplex: 'full', vlan_ids: [], jack: false, rx_bytes: 18_000_000_000, tx_bytes: 7_400_000_000, role: 'lan' },
  { name: 'phy0-ap0', up: true, speed_mbps: null, duplex: null, vlan_ids: [], jack: false, rx_bytes: 4_000_000, tx_bytes: 9_000_000, role: 'lan' },
  { name: 'phy0-ap1', up: true, speed_mbps: null, duplex: null, vlan_ids: [20], jack: false, rx_bytes: 1_000_000, tx_bytes: 2_000_000, role: 'lan' },
  { name: 'phy1-ap0', up: true, speed_mbps: null, duplex: null, vlan_ids: [], jack: false, rx_bytes: 6_000_000, tx_bytes: 8_000_000, role: 'lan' },
  { name: 'wg0', up: true, speed_mbps: null, duplex: null, vlan_ids: [], jack: false, rx_bytes: 500_000, tx_bytes: 700_000, role: 'lan' },
];

/** Ports whose counters move between two mock polls (the LED blinks there). */
const MOCK_BUSY_PORTS: Record<string, number> = { wan: 3_500_000, lan1: 40_000, lan2: 2_600_000 };

/**
 * The mock as the n-th poll (every 10 s) sees it: busy ports have moved on
 * by n × their rate × 10 s, lan3 and the AP ports stay put. Dev mode re-renders with it so
 * the activity LEDs can be watched.
 */
export function mockPoll(n: number): TopologyData {
  const ports = MOCK_GATEWAY_PORT_STATS.map(p => {
    const bps = MOCK_BUSY_PORTS[p.name];
    return bps
      ? { ...p, rx_bytes: p.rx_bytes + n * bps * 10, tx_bytes: p.tx_bytes + n * Math.round(bps / 6) * 10, rx_rate: bps, tx_rate: Math.round(bps / 6) }
      : p;
  });
  return { ...MOCK_DATA, gateway: { ...MOCK_DATA.gateway, portStats: ports.map(adaptPortStat) } };
}

export const MOCK_DATA: TopologyData = {
  timestamp: new Date().toISOString(),
  gateway: {
    id: 'gw',
    name: 'Beispiel-gateway',
    model: 'Cudy WR3000',
    ip: '10.10.10.1',
    wanIp: '93.184.216.34',
    uptime: '12d 4h 32m',
    status: 'online',
    wanConnected: true,
    cpuLoad: 23,
    memUsage: 41,
    // 1 h backend history: CPU, RAM and 5-min load (device-picture sparklines)
    cpuHistoryBackend: Array.from({ length: 30 }, (_, i) => ({
      ts: 1_700_000_000 + i * 120,
      cpu: Math.round(18 + 9 * Math.sin(i / 3) + (i % 5)),
      mem: 38 + (i % 7) / 2,
      load5: Math.round(16 + 5 * Math.sin(i / 5)),
      ...(i > 0 ? { down: Math.round(24e6 + 18e6 * Math.sin(i / 4)), up: 700_000 + (i % 6) * 90_000 } : {}),
    })),
    ssids: [
      { ssid: 'Beispiel-IoT', band: '2.4 GHz', channel: 1 },
      { ssid: 'Beispiel-IoT-5G', band: '5 GHz', channel: 36 },
    ],
    pingMs: 87.2,
    // bit/s, averaged between two polls (backend wan_traffic)
    wanTraffic: { downstream_bps: 28_000_000, upstream_bps: 900_000, interval_s: 60, sampled_at: new Date().toISOString() },
    // v1.21 port-device model — exercises every badge/tooltip/popup branch
    // Gateway ports in the backend's port_stats format (snake_case, byte
    // counters, jack flag) through the same adapter as a real snapshot, so
    // mock and live data cannot drift apart again. v1.21 port-device model
    // exercises every badge/tooltip/popup branch.
    portStats: MOCK_GATEWAY_PORT_STATS.map(adaptPortStat),
  },
  accessPoints: [
    {
      id: 'ap1',
      securityHints: { critical: 0, warning: 2 },
      name: 'aProuter2',
      model: 'Cudy WR3000',
      ip: '10.10.10.2',
      uplinkType: 'wired',
      uplinkTo: 'gw',
      clientCount: 4,
      backhaulSignal: -45,
      status: 'online',
      // LEGACY fixture on purpose: port_stats WITHOUT the v1.21 fields —
      // proves old snapshots render exactly like before (no badges/dots).
      portStats: [
        { name: 'wan', up: true, speed_mbps: 1000, duplex: 'full' },
        { name: 'lan1', up: true, speed_mbps: 100, duplex: 'full', connected_device: 'printer-og' },
        // feeds the repeater "aP-Eingang" below (LLDP lan2 -> its lan1)
        { name: 'lan2', up: true, speed_mbps: 1000 },
      ].map(adaptPortStat),
    },
    {
      id: 'ap2',
      name: 'aP-Mesh',
      model: 'Cudy WR3000',
      ip: '10.10.10.3',
      uplinkType: 'mesh',
      uplinkTo: 'ap1',
      clientCount: 3,
      backhaulSignal: -68,
      // Last update failed: old data is still shown, uplink + clients are stale
      status: 'offline',
      uplinkStale: true,
    },
    {
      id: 'ap3',
      name: 'aP4',
      model: 'Cudy WR3000',
      ip: '10.10.10.4',
      uplinkType: 'router_uplink',
      uplinkTo: 'gw',
      clientCount: 6,
      backhaulSignal: -42,
      status: 'online',
      gatewayPort: 'lan3',
      apPort: 'wan',
      // LLDP uplink with one parallel link (second cable between the same pair)
      lldpUplink: {
        linkType: 'lan',
        detectionMethod: 'lldp',
        confidence: 'high',
        direction: 'bidirectional',
        fromPort: 'lan3',
        toPort: 'wan',
        neighborName: 'aP4',
        neighborPortId: 'wan',
        duplicates: [
          { observer: 'gw', localInterface: 'lan4', localPort: 'lan4', neighborPortId: 'lan1' },
        ],
      },
    },
    // ── Real cases of the 1.59.1 browser check (2026-12-06) ──
    {
      // shop AP: hangs on aP4 over the 802.11s mesh, its only socket is empty
      id: 'ap7', name: 'aP-Laden', model: 'FRITZ!WLAN Repeater 1750E', ip: '10.10.10.6',
      uplinkType: 'repeater', uplinkTo: 'ap3', clientCount: 2,
      backhaulSignal: -65, backhaulSignalKnown: true, uptime: '3d 2h',
      status: 'online',
      portStats: [
        { name: 'eth0', up: false, speed_mbps: null, jack: true, rx_bytes: 0, tx_bytes: 0 },
        { name: 'mesh-laden', up: true, speed_mbps: null, jack: false, rx_bytes: 7_000_000, tx_bytes: 3_000_000 },
      ].map(adaptPortStat),
    },
    {
      // repeater without WAN port: cabled lan1 -> aProuter2 lan2 (LLDP), lan2 empty
      id: 'ap8', name: 'aP-Eingang', model: 'FRITZ!Repeater 3000', ip: '10.10.10.5',
      uplinkType: 'router_uplink', uplinkTo: 'ap1', clientCount: 1,
      backhaulSignal: -60, backhaulSignalKnown: false, uptime: '31d 8h',
      status: 'online', apPort: 'lan1', vlanTags: [10, 20, 30, 40],
      lldpUplink: {
        linkType: 'lan', detectionMethod: 'lldp', confidence: 'high', direction: 'one_way',
        fromPort: 'lan2', toPort: 'lan1', neighborName: 'aProuter2', neighborPortId: 'lan2',
      },
      portStats: [
        { name: 'lan1', up: true, speed_mbps: 1000, duplex: 'full', jack: true, rx_bytes: 40_000_000, tx_bytes: 9_000_000 },
        { name: 'lan2', up: false, speed_mbps: null, jack: true, rx_bytes: 0, tx_bytes: 0 },
        { name: 'phy1-ap0', up: true, speed_mbps: null, jack: false, rx_bytes: 2_000_000, tx_bytes: 1_000_000 },
      ].map(adaptPortStat),
    },
    // ── Behind the managed switch (switch package 6): all four line styles ──
    {
      // owner entry: solid line + "eingetragen"
      id: 'ap4', name: 'aP-Keller', model: 'Cudy WR3000', ip: '192.0.2.5',
      uplinkType: 'wired', uplinkTo: MOCK_SWITCH_ID, clientCount: 0, backhaulSignal: -60,
      status: 'online', uplinkProvenance: 'configured', switchPort: 2,
    },
    {
      // only "behind the switch's gateway port": dashed "?" line, port unknown
      id: 'ap5', name: 'aP-Garage', model: 'FRITZ!WLAN Repeater 1750E', ip: '192.0.2.6',
      uplinkType: 'wired', uplinkTo: MOCK_SWITCH_ID, clientCount: 0, backhaulSignal: -60,
      status: 'online', uplinkProvenance: 'inferred', switchPort: null,
      // one socket only: eth0 is the jack here (no DSA), Wi-Fi is not
      portStats: [
        { name: 'eth0', up: true, speed_mbps: 1000, duplex: 'full', jack: true, rx_bytes: 52_000_000, tx_bytes: 8_000_000 },
        { name: 'phy0-ap0', up: true, speed_mbps: null, jack: false, rx_bytes: 9_000_000, tx_bytes: 4_000_000 },
        { name: 'phy1-ap0', up: true, speed_mbps: null, jack: false, rx_bytes: 0, tx_bytes: 0 },
      ].map(adaptPortStat),
    },
    {
      // owner entry that contradicts the measured speed: "!" marker
      id: 'ap6', name: 'aP-Büro', model: 'Cudy WR3000', ip: '192.0.2.7',
      uplinkType: 'wired', uplinkTo: MOCK_SWITCH_ID, clientCount: 0, backhaulSignal: -60,
      status: 'online', uplinkProvenance: 'configured', switchPort: 3,
      uplinkConflict: [{ reason: 'speed_mismatch', switch_mbps: 100, router_mbps: 1000, router_port: 'wan' }],
    },
  ],
  clients: [
    // ap1
    { id: 'c1', name: "Sarah's iPhone", hostname: 'iphone-sarah', ip: '10.10.10.101', mac: 'AA:BB:CC:01', apId: 'ap1', category: 'smartphone', signal: -55, band: '5 GHz', status: 'online', manufacturer: 'Apple', rxBytes: 2100000000, txBytes: 800000000 },
    { id: 'c2', name: "Tom's MacBook", hostname: 'macbook-tom', ip: '10.10.10.102', mac: 'AA:BB:CC:02', apId: 'ap1', category: 'laptop', signal: -48, band: '5 GHz', status: 'online', manufacturer: 'Apple' },
    { id: 'c3', securityHints: { critical: 0, warning: 1 }, name: 'Smart TV', hostname: 'samsung-tv', ip: '10.10.10.103', mac: 'AA:BB:CC:03', apId: 'ap1', category: 'iot', signal: -62, band: '2.4 GHz', status: 'online', manufacturer: 'Samsung' },
    { id: 'c4', name: 'Nest Thermostat', hostname: 'nest-therm', ip: '10.10.10.104', mac: 'AA:BB:CC:04', apId: 'ap1', category: 'iot', signal: -71, band: '2.4 GHz', status: 'warning', manufacturer: 'Google' },
    // ap2 (mesh AP, router offline — stale clients, one client offline)
    { id: 'c5', name: "Max's Android", hostname: 'pixel-max', ip: '10.10.10.105', mac: 'AA:BB:CC:05', apId: 'ap2', category: 'smartphone', signal: -58, band: '5 GHz', status: 'online', manufacturer: 'Google', stale: true },
    { id: 'c6', name: 'Work Laptop', hostname: 'thinkpad', ip: '10.10.10.106', mac: 'AA:BB:CC:06', apId: 'ap2', category: 'laptop', signal: -65, band: '5 GHz', status: 'online', manufacturer: 'Lenovo', stale: true },
    { id: 'c7', name: 'Hue Bridge', hostname: 'hue-bridge', ip: '10.10.10.107', mac: 'AA:BB:CC:07', apId: 'ap2', category: 'iot', signal: -73, band: '2.4 GHz', status: 'offline', manufacturer: 'Philips' },
    // ap3
    { id: 'c8', name: 'Guest Phone', hostname: 'guest-1', ip: '10.10.20.10', mac: 'AA:BB:CC:08', apId: 'ap3', category: 'guest', signal: -61, band: '2.4 GHz', status: 'online' },
    { id: 'c9', name: 'Ring Doorbell', hostname: 'ring-door', ip: '10.10.10.109', mac: 'AA:BB:CC:09', apId: 'ap3', category: 'iot', signal: -54, band: '2.4 GHz', status: 'online', manufacturer: 'Ring' },
    { id: 'c10', name: "Lisa's iPad", hostname: 'ipad-lisa', ip: '10.10.10.110', mac: 'AA:BB:CC:0A', apId: 'ap3', category: 'smartphone', signal: -49, band: '5 GHz', status: 'online', manufacturer: 'Apple', rxBytes: 600000000, txBytes: 168300000 },
    { id: 'c11', name: 'Chromecast 4K', hostname: 'chromecast', ip: '10.10.10.111', mac: 'AA:BB:CC:0B', apId: 'ap3', category: 'iot', signal: -67, band: '5 GHz', status: 'online', manufacturer: 'Google' },
    { id: 'c12', name: 'Synology NAS', hostname: 'synology', ip: '10.10.10.112', mac: 'AA:BB:CC:0C', apId: 'ap3', category: 'other', signal: -44, band: '5 GHz', status: 'online', manufacturer: 'Synology', rxBytes: 50000000, txBytes: 22100000 },
    { id: 'c13', name: "Alex's MacBook", hostname: 'mbp-alex', ip: '10.10.10.113', mac: 'AA:BB:CC:0D', apId: 'ap3', category: 'laptop', signal: -52, band: '5 GHz', status: 'online', manufacturer: 'Apple' },
    // Name resolution fixtures: HA name, vendor + MAC tail, private MAC
    { id: 'c14', name: clientDisplayName({ mac: 'dc:e5:5b:00:00:01', haName: 'Küche Display', hostname: 'fuchsia-7f3a' }), hostname: 'fuchsia-7f3a', haName: 'Küche Display', haNameSource: 'user', haModel: 'Nest Hub', ip: '10.10.10.114', mac: 'dc:e5:5b:00:00:01', apId: 'ap3', category: 'iot', signal: -58, band: '5 GHz', status: 'online', manufacturer: 'Google', rxBytes: 70_000_000, txBytes: 2_100_000 },
    { id: 'c15', name: clientDisplayName({ mac: 'dc:e5:5b:00:00:02', hostname: 'dc:e5:5b:00:00:02', manufacturer: 'Google' }), hostname: 'dc:e5:5b:00:00:02', ip: '10.10.10.115', mac: 'dc:e5:5b:00:00:02', apId: 'ap1', category: 'other', signal: -63, band: '2.4 GHz', status: 'online', manufacturer: 'Google', rxBytes: 60_000_000, txBytes: 3_200_000 },
    { id: 'c16', name: clientDisplayName({ mac: '26:00:5e:00:53:34', hostname: '26:00:5e:00:53:34', randomMac: true }), hostname: '26:00:5e:00:53:34', randomMac: true, ip: '10.10.10.116', mac: '26:00:5e:00:53:34', apId: 'ap1', category: 'other', signal: -60, band: '5 GHz', status: 'online', rxBytes: 230_000_000, txBytes: 25_900_000 },
  ],
  // LLDP sees aP-Keller and aP-Büro cabled LAN to LAN, but nothing says which
  // one is upstream: shown as "Richtung unbekannt", never as a guessed uplink.
  unknownDirectionLinks: [
    { id: 'ap4--lldp--ap6', a: 'ap4', b: 'ap6', aPort: 'lan2', bPort: 'lan2', vlanTags: [10, 20] },
  ],
  switchNodes: [
    {
      // managed TL-SG3424 read over SNMP; gateway → switch measured (solid line)
      id: MOCK_SWITCH_ID,
      label: 'TL-SG3424',
      managed: true,
      entryId: 'mock_switch',
      host: '192.0.2.10',
      model: 'TL-SG3424',
      reachable: true,
      gatewayPort: 'lan2',
      apCount: 3,
      uplink: { gatewayPort: 'lan2', switchPort: 1, provenance: 'observed', detectionMethod: 'fdb', conflict: null },
      ports: mockSwitchPorts(),
    },
  ],
};

/** 24 ports in every LED state: link 1G/100M, no link, switched off, unknown. */
function mockSwitchPorts(): SwitchPort[] {
  const up: Record<number, number> = { 1: 1000, 2: 1000, 3: 100, 4: 1000, 8: 100, 9: 100, 10: 1000, 11: 1000, 14: 100 };
  return Array.from({ length: 24 }, (_, i) => {
    const n = i + 1;
    const speed = up[n];
    return {
      ifIndex: n,
      name: `port ${n}: Gigabit Copper`,
      alias: n === 11 ? 'NAS' : null,
      operUp: n === 20 ? null : speed != null,
      adminUp: n === 17 ? false : n === 20 ? null : true,
      speedMbps: speed ?? null,
      rxBps: speed ? (n * 1_700_000) % 40_000_000 : null,
      txBps: speed ? (n * 900_000) % 9_000_000 : null,
      routers: n === 1 ? ['gw'] : n === 2 ? ['ap4'] : n === 3 ? ['ap6'] : [],
      // 1.57.2: MAC-table view (invented names, documentation IPs): the
      // switch card lists these under "Port-Belegung".
      uplink: n === 1,
      routersObserved: [],
      clients: [],
      unknownMacCount: n === 1 ? null : (MOCK_PORT_DEVICES[n]?.length ?? 0) + (n === 10 ? 2 : 0),
      devices: MOCK_PORT_DEVICES[n] ?? [],
    };
  });
}

// One source for the number on the card and the list in the detail view.
for (const [i, c] of MOCK_DATA.clients.entries()) c.vlanId ??= i % 4 === 3 ? 20 : 10;
for (const ap of MOCK_DATA.accessPoints) {
  ap.clientCount = MOCK_DATA.clients.filter(c => c.apId === ap.id).length;
}
