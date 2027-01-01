import { useMemo } from 'react';
import { TopologyData, Gateway, AccessPoint, Client, NodeStatus } from './types';

export type AlertSeverity = 'critical' | 'warning' | 'info';

export interface Alert {
  id: string;
  severity: AlertSeverity;
  message: string;
  nodeId: string;
  nodeName: string;
  nodeType: 'gateway' | 'ap' | 'client';
  /** Narrows the rule for the plain words of "Einfach"; the id stays the same. */
  variant?: 'traffic';
}

const CPU_CRITICAL = 85;
const RAM_CRITICAL = 90;
const PING_HIGH_MS = 100;
const AP_CLIENT_MAX = 30;
const BACKHAUL_POOR_DBM = -80;
const CLIENT_POOR_DBM = -80;
/**
 * "Full" from 90 % of the tariff or of the WAN socket's link speed on, the
 * limit itself included (docs/status-claims.md). In whole numbers: 0.9 has no
 * exact binary form.
 */
export const lineFull = (bps: number, mbit: number): boolean => bps * 10 >= mbit * 9_000_000;
/** Below this the line is idle: no proof that data flows (bit/s). */
export const WAN_FLOW_MIN_BPS = 100_000;

/**
 * Link speed of the WAN socket in Mbit/s; null when the router names none.
 * This is the cable to the modem, never the booked rate of the provider:
 * the panel does not know that one.
 */
export function wanPortSpeed(gw: Gateway): number | null {
  const port = (gw.portStats ?? []).find(p => p.role === 'wan' && p.up && p.speed_mbps != null && p.speed_mbps > 0)
    ?? (gw.portStats ?? []).find(p => /^wan\d*$/i.test(p.name) && p.up && p.speed_mbps != null && p.speed_mbps > 0);
  return port?.speed_mbps ?? null;
}

/**
 * The direction that fills the tariff the user entered to 90 % or more; null
 * when none does or none is entered. Download first.
 */
export function tariffFull(gw: Gateway): { direction: 'down' | 'up'; mbit: string; tariff: number } | null {
  const pairs = [
    ['down', gw.wanTraffic?.downstream_bps, gw.lineTariff?.down],
    ['up', gw.wanTraffic?.upstream_bps, gw.lineTariff?.up],
  ] as const;
  for (const [direction, bps, tariff] of pairs) {
    if (tariff && bps != null && lineFull(bps, tariff)) {
      return { direction, mbit: (bps / 1_000_000).toFixed(0), tariff };
    }
  }
  return null;
}

/** An answer from the Internet, measured in the current poll. */
export const internetAnswers = (gw: Gateway): boolean => gw.pingMs != null && gw.pingMs > 0;

export const GATEWAY_UNCHECKED = 'Home Assistant erreicht den Hauptrouter gerade nicht. Der Internetzugang ist ungeprüft.';
export const GATEWAY_SILENT = 'Home Assistant erreicht den Hauptrouter gerade nicht. Der Internet-Test von Home Assistant aus bekommt keine Antwort.';
export const GATEWAY_ANSWERED = 'Home Assistant erreicht den Hauptrouter gerade nicht. Der Internet-Test von Home Assistant aus bekommt aber Antwort.';

/** Threshold rules of the panel. Severity "info" is a hint, not a problem. */
export function collectAlerts(data: TopologyData): Alert[] {
  const alerts: Alert[] = [];
  const gw = data.gateway;

  // No router in the snapshot (none loaded / build error): the gateway is
  // only a placeholder — "WAN offline" or ping alerts would be false alarms.
  if (data.noRouters) return alerts;

  // Rule 9: the main router does not answer Home Assistant. That is all the
  // status says: the Internet is unchecked unless a current test answers.
  // (The id keeps its old name: saved links and the cards use it.)
  if (gw.status === 'offline') {
    alerts.push({
      id: 'gw-wan-offline',
      severity: 'critical',
      message: internetAnswers(gw) ? GATEWAY_ANSWERED : gw.pingMs === null ? GATEWAY_SILENT : GATEWAY_UNCHECKED,
      nodeId: gw.id,
      nodeName: gw.name,
      nodeType: 'gateway',
    });
  }

  // Rule 1: CPU überlastet (Access Points: same limits below)
  if (gw.cpuLoad != null && gw.cpuLoad > CPU_CRITICAL) {
    alerts.push({
      id: 'gw-cpu-high',
      severity: 'warning',
      message: `CPU überlastet: ${gw.cpuLoad.toFixed(0)}%`,
      nodeId: gw.id,
      nodeName: gw.name,
      nodeType: 'gateway',
    });
  }

  // Rule 2: RAM kritisch
  if (gw.memUsage != null && gw.memUsage > RAM_CRITICAL) {
    alerts.push({
      id: 'gw-ram-high',
      severity: 'warning',
      message: `RAM kritisch: ${gw.memUsage.toFixed(0)}%`,
      nodeId: gw.id,
      nodeName: gw.name,
      nodeType: 'gateway',
    });
  }

  // Rule 4: the Internet test got no answer; undefined = not measured now
  // (first poll after a start, or the router's poll failed), that is no
  // problem. While data flows over the line only the test address is silent.
  const wanBps = Math.max(
    gw.wanTraffic?.downstream_bps ?? 0,
    gw.wanTraffic?.upstream_bps ?? 0,
  );
  if (gw.pingMs === null) {
    // The router itself reports the line as down and nothing answers: that is
    // "Kein Internet" in "Einfach" and on the cards, so it is critical here
    // too. Counters on a line that is down are no sign of life.
    const lineDown = gw.wanConnected === false;
    const flows = !lineDown && wanBps >= WAN_FLOW_MIN_BPS;
    alerts.push({
      id: 'gw-ping-null',
      severity: lineDown ? 'critical' : 'warning',
      message: lineDown
        ? 'Kein Internet: Der Hauptrouter meldet keine Verbindung zum Anbieter (WAN getrennt)'
        : flows
        ? 'Internet-Test ohne Antwort, aber Daten fließen (Messpunkt: Home Assistant, Ziel 8.8.8.8)'
        : 'Internet nicht erreichbar (kein Ping)',
      ...(flows ? { variant: 'traffic' as const } : {}),
      nodeId: gw.id,
      nodeName: gw.name,
      nodeType: 'gateway',
    });
  }
  // Rule 3: Ping zu hoch
  else if (gw.pingMs != null && gw.pingMs > PING_HIGH_MS) {
    alerts.push({
      id: 'gw-ping-high',
      severity: 'warning',
      message: `Hohe Latenz: ${gw.pingMs} ms`,
      nodeId: gw.id,
      nodeName: gw.name,
      nodeType: 'gateway',
    });
  }

  // Rule 10: the line is nearly full. With a tariff entered by the user
  // (options) each entered direction is measured against it. Otherwise, and
  // when the tariff is not reached, against the link speed of the WAN socket
  // (100, 1000, 2500 Mbit/s …), not against a fixed number; without a link
  // speed there is nothing to compare with. While the router reports the line
  // as down, the rate is left over from the interval before.
  const lineUp = gw.wanConnected !== false;
  const wanSpeed = lineUp ? wanPortSpeed(gw) : null;
  const overTariff = lineUp ? tariffFull(gw) : null;
  if (overTariff) {
    alerts.push({
      id: 'gw-wan-traffic-high',
      severity: 'warning',
      message: overTariff.direction === 'down'
        ? `Anschluss fast voll: Download ${overTariff.mbit} von ${overTariff.tariff} Mbit/s (dein Tarif)`
        : `Anschluss fast voll: Upload ${overTariff.mbit} von ${overTariff.tariff} Mbit/s (dein Tarif)`,
      nodeId: gw.id,
      nodeName: gw.name,
      nodeType: 'gateway',
    });
  } else if (wanSpeed !== null && lineFull(wanBps, wanSpeed)) {
    alerts.push({
      id: 'gw-wan-traffic-high',
      severity: 'warning',
      message: `WAN-Buchse fast voll: ${(wanBps / 1_000_000).toFixed(0)} von ${wanSpeed} Mbit/s (Geschwindigkeit der Buchse, nicht des Tarifs)`,
      nodeId: gw.id,
      nodeName: gw.name,
      nodeType: 'gateway',
    });
  }

  for (const ap of data.accessPoints) {
    // Rule 5: AP offline
    if (ap.status === 'offline') {
      alerts.push({
        id: `ap-offline-${ap.id}`,
        severity: 'critical',
        message: 'AP offline',
        nodeId: ap.id,
        nodeName: ap.name,
        nodeType: 'ap',
      });
      continue; // skip further checks for offline APs
    }

    // Rules 1 and 2 for access points
    if (ap.cpuLoad != null && ap.cpuLoad > CPU_CRITICAL) {
      alerts.push({
        id: `ap-cpu-high-${ap.id}`,
        severity: 'warning',
        message: `CPU überlastet: ${ap.cpuLoad.toFixed(0)}%`,
        nodeId: ap.id,
        nodeName: ap.name,
        nodeType: 'ap',
      });
    }
    if (ap.memUsage != null && ap.memUsage > RAM_CRITICAL) {
      alerts.push({
        id: `ap-ram-high-${ap.id}`,
        severity: 'warning',
        message: `RAM kritisch: ${ap.memUsage.toFixed(0)}%`,
        nodeId: ap.id,
        nodeName: ap.name,
        nodeType: 'ap',
      });
    }

    // Rule 6: many devices. A number is no load: 31 sensors are quieter than
    // eight laptops. So this is a hint; load is warned where it is measured
    // (rules 1 and 2 here, airtime and retries in "WLAN-Analyse").
    if (ap.clientCount > AP_CLIENT_MAX) {
      alerts.push({
        id: `ap-overloaded-${ap.id}`,
        severity: 'info',
        message: `Viele Geräte: ${ap.clientCount} Geräte an diesem Router (kein Nachweis für Last)`,
        nodeId: ap.id,
        nodeName: ap.name,
        nodeType: 'ap',
      });
    }

    // Rule 7: Schlechter Backhaul
    if (ap.uplinkType === 'mesh' && ap.backhaulSignal < BACKHAUL_POOR_DBM) {
      alerts.push({
        id: `ap-backhaul-poor-${ap.id}`,
        severity: 'warning',
        message: `Schwaches Backhaul-Signal: ${ap.backhaulSignal} dBm`,
        nodeId: ap.id,
        nodeName: ap.name,
        nodeType: 'ap',
      });
    }
  }

  // Rule 8: Clients mit schlechtem Signal. Ein Hinweis, kein Problem: das
  // Netz läuft, und viele Geräte (Steckdosen, Sensoren) arbeiten so gut.
  // Only current readings: a client of a router that does not answer (stale)
  // or without a reading (placeholder value) has no signal to warn about.
  for (const client of data.clients) {
    if (client.stale || client.signalKnown === false) continue;
    if (client.signal < CLIENT_POOR_DBM) {
      alerts.push({
        id: `client-signal-poor-${client.id}`,
        severity: 'info',
        message: `Schwaches Signal: ${client.signal} dBm`,
        nodeId: client.id,
        nodeName: client.name,
        nodeType: 'client',
      });
    }
  }

  // Rule 9: Nicht registrierter Router erkannt (info-only)
  // Engere Patterns — generische Treffer wie /gateway/i und /router/i wurden entfernt,
  // weil sie zu viele Smart-Home-Hubs (Bresser, Bosch, etc.) fälschlich treffen.
  // Nur Patterns die wirklich auf Repeater/AP-Geräte hindeuten:
  const ROUTER_HOSTNAME_PATTERNS = [
    /repeater/i, /^fritz!?(box|repeater|wlan)/i, /mesh.?ap/i,
    /^ap[\-_]?\d/i, /extender/i, /^rt-ax/i, /wrt\d+$/i,
  ];
  // Persistente User-Whitelist — Geräte die der Nutzer als 'kein Router' markiert hat
  let ignoredIds = new Set<string>();
  try {
    const raw = localStorage.getItem('openwrt_topology_ignored_routers');
    if (raw) ignoredIds = new Set(JSON.parse(raw));
  } catch {
    // localStorage not available or corrupt — silently ignore
  }
  const knownApIds = new Set(data.accessPoints.map(ap => ap.id));
  for (const client of data.clients) {
    if (ignoredIds.has(client.id)) continue;
    const nameMatch = ROUTER_HOSTNAME_PATTERNS.some(p =>
      p.test(client.hostname) || p.test(client.haName ?? '')
    );
    // Hersteller-Match alleine reicht NICHT mehr — viele AVM/TP-Link Geräte
    // sind harmlose Endgeräte. Nur wenn auch der Hostname matcht.
    // Deshalb haName statt name: name kann aus dem Hersteller gebildet sein.
    if (nameMatch && !knownApIds.has(client.id)) {
      alerts.push({
        id: `unregistered-router-${client.id}`,
        severity: 'info',
        message: `Möglicher Router/Repeater: ${client.name || client.hostname}`,
        nodeId: client.id,
        nodeName: client.name || client.hostname,
        nodeType: 'client',
      });
    }
  }

  // Sort: critical first
  return alerts.sort((a, b) => {
    if (a.severity === b.severity) return 0;
    return a.severity === 'critical' ? -1 : 1;
  });
}

/** What the panel counts as a problem, split the way the "Alarme" tab lists it. */
export interface Problems {
  /** Rule alerts "critical" and "warning". */
  critical: Alert[];
  warning: Alert[];
  /** Devices whose status is not online and that no alert above covers. */
  statusGateway: Gateway | null;
  statusAPs: AccessPoint[];
  statusClients: Client[];
  /** Rule alerts "info": listed as hints, never counted. */
  hints: Alert[];
  /** Devices with fair reception and no alert: hints as well. */
  hintClients: Client[];
  /** Severity split of `total`: an offline device is critical. */
  criticalCount: number;
  warningCount: number;
  /** The one number for status bar, sidebar, footer and "Alarme" tab. */
  total: number;
}

/**
 * One problem = one row in the "Alarme" tab. A device's status counts only
 * when no rule alert covers it already. An "offline" status is covered only
 * by a critical alert. The reception of a single device is a hint and never
 * counts (1.73.0): seven running routers are no "10 Probleme".
 */
export function collectProblems(data: TopologyData): Problems {
  const alerts = collectAlerts(data);
  const critical = alerts.filter(a => a.severity === 'critical');
  const warning = alerts.filter(a => a.severity === 'warning');

  const key = (type: Alert['nodeType'], id: string) => `${type}:${id}`;
  const withCritical = new Set(critical.map(a => key(a.nodeType, a.nodeId)));
  const withWarning = new Set(warning.map(a => key(a.nodeType, a.nodeId)));
  const open = (type: Alert['nodeType'], n: { id: string; status: NodeStatus }): boolean => {
    if (n.status === 'online' || withCritical.has(key(type, n.id))) return false;
    return n.status === 'offline' || !withWarning.has(key(type, n.id));
  };

  // No router in the snapshot: one is set up (else there is no panel), but silent.
  const statusGateway = open('gateway', data.gateway) ? data.gateway : null;
  const statusAPs = data.accessPoints.filter(ap => open('ap', ap));
  // Old records (stale) are neither a current outage nor a current weak signal.
  const statusClients = data.clients.filter(c => !c.stale && c.status === 'offline' && open('client', c));
  const hints = alerts.filter(a => a.severity === 'info');
  const poor = new Set(hints.filter(a => a.id.startsWith('client-signal-poor-')).map(a => a.nodeId));
  const hintClients = data.clients.filter(c => !c.stale && c.status === 'warning' && !poor.has(c.id) && open('client', c));

  const byStatus = [...(statusGateway ? [statusGateway] : []), ...statusAPs, ...statusClients];
  const offline = byStatus.filter(n => n.status === 'offline').length;
  const criticalCount = critical.length + offline;
  const warningCount = warning.length + byStatus.length - offline;
  return {
    critical, warning, statusGateway, statusAPs, statusClients,
    hints, hintClients,
    criticalCount, warningCount, total: criticalCount + warningCount,
  };
}

export function useProblems(data: TopologyData): Problems {
  return useMemo(() => collectProblems(data), [data]);
}
