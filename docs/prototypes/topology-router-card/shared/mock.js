/* Mock fleet for the topology router-card prototypes (no real devices).
 * Shape follows the panel's types.ts where a field exists today:
 *   PortStat {name, up, speed_mbps, vlanIds, rxBytes, txBytes}
 *   LldpUplink {fromPort, toPort, confidence}, EdgeLayout {gatewayPort, apPort, switchPort}
 * Fields marked NEW do not exist in the snapshot yet (see README.md). */
(function () {
  'use strict';

  const VLANS = {
    10: { name: 'LAN', color: 'var(--vlan-10)' },
    20: { name: 'Server', color: 'var(--vlan-20)' },
    30: { name: 'IoT', color: 'var(--vlan-30)' },
    40: { name: 'Gäste', color: 'var(--vlan-40)' },
  };

  function hist(base, spread, n) {
    const out = [];
    let v = base;
    for (let i = 0; i < n; i++) {
      v = Math.max(1, Math.min(99, v + (Math.random() - 0.5) * spread));
      out.push(Math.round(v));
    }
    return out;
  }

  function switchPorts() {
    const ports = [];
    const upSet = { 1: [10, 20, 30, 40], 2: [10, 30], 3: [10], 5: [20], 6: [20], 8: [30], 11: [10], 17: [40] };
    for (let i = 1; i <= 24; i++) {
      const vl = upSet[i];
      ports.push({
        name: String(i),
        label: String(i),
        up: !!vl,
        speed_mbps: vl ? (i === 8 || i === 17 ? 100 : 1000) : null,
        vlanIds: vl || [],
        purpose: i === 1 ? 'Uplink Gateway' : i === 2 ? 'AP Werkstatt' : vl ? 'Client' : '',
      });
    }
    return ports;
  }

  window.TOPO_MOCK = {
    vlans: VLANS,
    world: { w: 1400, h: 1320 },
    nodes: [
      {
        id: 'inet', kind: 'internet', name: 'Internet', model: 'Glasfaser-Modem',
        pos: { x: 40, y: 540 }, status: 'online', pingMs: 12,
      },
      {
        id: 'gw', kind: 'gateway', name: 'SECUREaP-GATEWAY', model: 'Cudy WR3000 v1',
        pos: { x: 360, y: 40 }, status: 'online',
        lanIp: '10.10.10.1', wanIp: '172.20.16.1', uptime: '8d 9h',
        cpu: 7, mem: 48, cpuHist: hist(8, 10, 32), memHist: hist(46, 3, 32),
        clients: 12, vlans: [10, 20, 30, 40], rearSide: 'bottom',
        ports: [
          { name: 'wan', label: 'WAN', up: true, speed_mbps: 1000, vlanIds: [], purpose: 'Internet', role: 'wan' },
          { name: 'lan1', label: 'LAN1', up: true, speed_mbps: 1000, vlanIds: [10, 20, 30, 40], purpose: 'Switch/Uplink' },
          { name: 'lan2', label: 'LAN2', up: true, speed_mbps: 1000, vlanIds: [10, 20], purpose: 'AP Flur' },
          { name: 'lan3', label: 'LAN3', up: false, speed_mbps: null, vlanIds: [30, 40], purpose: 'IoT/Gäste' },
        ],
      },
      {
        id: 'sw', kind: 'switch', name: 'CORE-SWITCH', model: 'TP-Link TL-SG3424',
        pos: { x: 40, y: 660 }, status: 'online', uptime: '41d 2h', clients: 9, rearSide: 'top',
        ports: switchPorts(),
      },
      {
        id: 'ap3', kind: 'ap', name: 'AP-WERKSTATT', model: 'Cudy WR3000 v1',
        pos: { x: 700, y: 660 }, status: 'online', lanIp: '10.10.10.4', uptime: '3d 1h',
        cpu: 12, mem: 39, cpuHist: hist(12, 12, 32), memHist: hist(39, 3, 32), clients: 6, rearSide: 'top',
        ports: [
          { name: 'wan', label: 'WAN', up: true, speed_mbps: 1000, vlanIds: [10, 30], purpose: 'Uplink', role: 'wan' },
          { name: 'lan1', label: 'LAN', up: false, speed_mbps: null, vlanIds: [10], purpose: '' },
        ],
      },
      {
        id: 'ap2', kind: 'ap', name: 'AP-FLUR', model: 'Cudy WR3000 v1',
        pos: { x: 1040, y: 660 }, status: 'online', lanIp: '10.10.10.2', uptime: '8d 9h',
        cpu: 18, mem: 44, cpuHist: hist(18, 14, 32), memHist: hist(44, 3, 32), clients: 14, rearSide: 'top',
        ports: [
          { name: 'wan', label: 'WAN', up: true, speed_mbps: 1000, vlanIds: [10, 20], purpose: 'Uplink', role: 'wan' },
          { name: 'lan1', label: 'LAN', up: true, speed_mbps: 100, vlanIds: [10], purpose: 'Drucker' },
        ],
      },
      {
        id: 'ap4', kind: 'ap', name: 'AP-LADEN', model: 'FRITZ!Repeater 3000',
        pos: { x: 1040, y: 1020 }, status: 'warning', lanIp: '10.10.10.6', uptime: '0d 7h',
        cpu: 63, mem: 71, cpuHist: hist(55, 20, 32), memHist: hist(70, 4, 32), clients: 3, rearSide: 'top',
        ports: [
          { name: 'wan', label: 'WAN', up: false, speed_mbps: null, vlanIds: [], purpose: 'Mesh statt Kabel', role: 'wan' },
          { name: 'lan1', label: 'LAN', up: true, speed_mbps: 1000, vlanIds: [10], purpose: 'Kasse' },
        ],
      },
    ],
    /* from/to are "node:port"; a mesh edge names nodes only. rateDown/rateUp in bit/s
     * (NEW per port: today only WAN and LLDP uplink ports have a rate). */
    edges: [
      { id: 'e-wan', from: 'inet', to: 'gw:wan', kind: 'internet', speed: 1000, vlans: [],
        source: 'WAN-Status (gemessen)', rateDown: 48e6, rateUp: 6e6 },
      { id: 'e-sw', from: 'gw:lan1', to: 'sw:1', kind: 'wired', speed: 1000, vlans: [10, 20, 30, 40],
        source: 'Switch-SNMP + LLDP (bestätigt)', rateDown: 22e6, rateUp: 3e6 },
      { id: 'e-ap2', from: 'gw:lan2', to: 'ap2:wan', kind: 'wired', speed: 1000, vlans: [10, 20],
        source: 'LLDP (hoch)', rateDown: 14e6, rateUp: 1.2e6 },
      { id: 'e-ap3', from: 'sw:2', to: 'ap3:wan', kind: 'wired', speed: 1000, vlans: [10, 30],
        source: 'MAC-Tabelle Switch (abgeleitet)', inferred: true, rateDown: 5e6, rateUp: 0.6e6 },
      { id: 'e-mesh', from: 'ap2', to: 'ap4', kind: 'mesh', speed: 433, vlans: [10],
        source: '802.11s Mesh · −61 dBm', rateDown: 2e6, rateUp: 0.3e6 },
    ],
  };
})();
