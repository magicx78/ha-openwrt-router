import { TopologyData, SwitchPort, SwitchPortDevice } from './types';
import { clientDisplayName } from './utils/clientName';

const MOCK_PORT_DEVICES: Record<number, SwitchPortDevice[]> = {
  4: [{ name: 'nas', ip: '192.0.2.20' }],
  8: [{ name: 'drucker', ip: '192.0.2.30' }],
  9: [{ name: null, ip: '192.0.2.40' }],
  10: [{ name: 'kamera-hof', ip: '192.0.2.50' }, { name: 'kamera-tor', ip: '192.0.2.51' }],
  11: [{ name: 'homeassistant', ip: '192.0.2.60' }],
  14: [{ name: 'shelly-keller', ip: '192.0.2.70' }],
};

const MOCK_SWITCH_ID = 'switch:managed:mock_switch';

export const MOCK_DATA: TopologyData = {
  timestamp: new Date().toISOString(),
  gateway: {
    id: 'gw',
    name: 'sECUREaP-gATEWAy',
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
    })),
    ssids: [
      { ssid: 'secure-IoT', band: '2.4 GHz', channel: 1 },
      { ssid: 'secure-IoT-5G', band: '5 GHz', channel: 36 },
    ],
    pingMs: 87.2,
    // bit/s, averaged between two polls (backend wan_traffic)
    wanTraffic: { downstream_bps: 28_000_000, upstream_bps: 900_000, interval_s: 60, sampled_at: new Date().toISOString() },
    // v1.21 port-device model — exercises every badge/tooltip/popup branch
    portStats: [
      {
        name: 'wan', up: true, speed_mbps: 1000, duplex: 'full', jack: true,
        role: 'wan', connectedDevices: [], deviceCount: 0,
        mappingConfidence: 'none',
      },
      {
        // single device, full identity → high confidence + name badge
        name: 'lan1', up: true, speed_mbps: 100, duplex: 'full', vlanIds: [10], jack: true,
        role: 'lan',
        connectedDevices: [
          { mac: 'de:ad:be:ef:00:01', ip: '10.10.10.23', name: 'reolink-cam', source: 'fdb+dhcp+arp', confidence: 'high', webUrl: 'http://10.10.10.23' },
        ],
        primaryDevice: { mac: 'de:ad:be:ef:00:01', ip: '10.10.10.23', name: 'reolink-cam', source: 'fdb+dhcp+arp', confidence: 'high', webUrl: 'http://10.10.10.23' },
        deviceCount: 1, hasDownstreamSwitch: false,
        webUrl: 'http://10.10.10.23', mappingConfidence: 'high',
      },
      {
        // AP + extra device behind an unmanaged switch → "Switch/AP" badge
        name: 'lan2', up: true, speed_mbps: 1000, duplex: 'full', vlanIds: [10, 20], jack: true,
        role: 'lan', connectedDevice: 'aPclient1',
        connectedDevices: [
          { mac: 'de:ad:be:ef:00:02', ip: '10.10.10.2', name: 'aPclient1', source: 'trunk_map', confidence: 'high', webUrl: 'http://10.10.10.2', isRouter: true, routerNodeId: 'ap1' },
          { mac: 'de:ad:be:ef:00:03', ip: '10.10.10.40', name: undefined, source: 'fdb+arp', confidence: 'medium', webUrl: 'http://10.10.10.40' },
          { mac: 'de:ad:be:ef:00:04', ip: undefined, name: undefined, source: 'fdb', confidence: 'medium' },
        ],
        primaryDevice: { mac: 'de:ad:be:ef:00:02', ip: '10.10.10.2', name: 'aPclient1', source: 'trunk_map', confidence: 'high', webUrl: 'http://10.10.10.2', isRouter: true, routerNodeId: 'ap1' },
        deviceCount: 3, hasDownstreamSwitch: true,
        webUrl: 'http://10.10.10.2', mappingConfidence: 'high',
      },
      {
        // link up, no FDB entries → "Unbekannt"; trunk with four VLANs
        name: 'lan3', up: true, speed_mbps: 1000, duplex: 'full', vlanIds: [10, 20, 30, 40], jack: true,
        role: 'lan', connectedDevices: [], deviceCount: 0,
        mappingConfidence: 'none',
      },
      // What network.device also reports on a real Cudy WR3000 (2026-12-06):
      // the DSA conduit, Wi-Fi interfaces and the WireGuard tunnel. The
      // backend sends them with jack: false; none of them is a socket.
      { name: 'eth0', up: true, speed_mbps: 2500, duplex: 'full', jack: false, role: 'lan' },
      { name: 'phy0-ap0', up: true, speed_mbps: null, jack: false, role: 'lan' },
      { name: 'phy0-ap1', up: true, speed_mbps: null, jack: false, role: 'lan', vlanIds: [20] },
      { name: 'phy1-ap0', up: true, speed_mbps: null, jack: false, role: 'lan' },
      { name: 'wg0', up: true, speed_mbps: null, jack: false, role: 'lan' },
    ],
  },
  accessPoints: [
    {
      id: 'ap1',
      name: 'aPclient1',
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
        { name: 'lan1', up: true, speed_mbps: 100, duplex: 'full', connectedDevice: 'printer-og' },
        { name: 'lan2', up: false, speed_mbps: null },
      ],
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
        { name: 'eth0', up: true, speed_mbps: 1000, duplex: 'full', jack: true },
        { name: 'phy0-ap0', up: true, speed_mbps: null, jack: false },
        { name: 'phy1-ap0', up: true, speed_mbps: null, jack: false },
      ],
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
    { id: 'c3', name: 'Smart TV', hostname: 'samsung-tv', ip: '10.10.10.103', mac: 'AA:BB:CC:03', apId: 'ap1', category: 'iot', signal: -62, band: '2.4 GHz', status: 'online', manufacturer: 'Samsung' },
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
    { id: 'c14', name: clientDisplayName({ mac: 'dc:e5:5b:44:8d:9f', haName: 'Küche Display', hostname: 'fuchsia-7f3a' }), hostname: 'fuchsia-7f3a', haName: 'Küche Display', haNameSource: 'user', haModel: 'Nest Hub', ip: '10.10.10.114', mac: 'dc:e5:5b:44:8d:9f', apId: 'ap3', category: 'iot', signal: -58, band: '5 GHz', status: 'online', manufacturer: 'Google', rxBytes: 70_000_000, txBytes: 2_100_000 },
    { id: 'c15', name: clientDisplayName({ mac: 'dc:e5:5b:6c:8c:fc', hostname: 'dc:e5:5b:6c:8c:fc', manufacturer: 'Google' }), hostname: 'dc:e5:5b:6c:8c:fc', ip: '10.10.10.115', mac: 'dc:e5:5b:6c:8c:fc', apId: 'ap1', category: 'other', signal: -63, band: '2.4 GHz', status: 'online', manufacturer: 'Google', rxBytes: 60_000_000, txBytes: 3_200_000 },
    { id: 'c16', name: clientDisplayName({ mac: '26:a9:9e:ef:f6:34', hostname: '26:a9:9e:ef:f6:34', randomMac: true }), hostname: '26:a9:9e:ef:f6:34', randomMac: true, ip: '10.10.10.116', mac: '26:a9:9e:ef:f6:34', apId: 'ap1', category: 'other', signal: -60, band: '5 GHz', status: 'online', rxBytes: 230_000_000, txBytes: 25_900_000 },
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
