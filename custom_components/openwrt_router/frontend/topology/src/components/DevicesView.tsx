/**
 * DevicesView — list of all routers (gateway + APs) with status, uplink, signal.
 * Click any row to open the DetailPanel for that device.
 */

import React, { useMemo, useState } from 'react';
import { meanSignal } from '../layout';
import { TopologyData, AccessPoint, Client, Gateway, NodeStatus } from '../types';
import { StatusDot } from './StatusDot';
import { SignalBar } from './SignalBar';
import { IconRouter, IconAP } from './Icons';
import { TermList } from '../glossary/Glossary';
import { pressable } from '../utils/pressable';
import { ListTools, type SortOption } from './ListTools';
import { STATUS_RANK, sortRows, type Sort } from '../utils/listSort';
import { deviceTable, uplinkLabel, uplinkSignal } from '../utils/listExport';
import { saveCsv } from '../utils/csv';

interface Props {
  data: TopologyData;
  onSelectGateway: () => void;
  onSelectAP: (ap: AccessPoint) => void;
}

type Row = { gateway?: Gateway; ap?: AccessPoint; clients: number };

const SORTS: SortOption[] = [
  { key: '', label: 'Sortierung: nach Anbindung' },
  { key: 'name', label: 'Nach Name' },
  { key: 'status', label: 'Nach Status' },
  { key: 'clients', label: 'Nach Anzahl der Clients', desc: true },
  { key: 'signal', label: 'Nach Signal der Anbindung' },
  { key: 'ip', label: 'Nach IP-Adresse' },
];
const VALUE: Record<string, (r: Row) => string | number | undefined> = {
  name: r => (r.gateway ?? r.ap)?.name,
  status: r => STATUS_RANK[(r.gateway ?? r.ap)?.status ?? 'offline'],
  clients: r => r.clients,
  signal: r => r.ap && uplinkSignal(r.ap),
  ip: r => (r.gateway ?? r.ap)?.ip,
};

function avgSignal(clients: Client[]): number | null {
  return meanSignal(clients);
}

function signalColor(dbm: number): string {
  if (dbm >= -65) return 'signal-excellent';
  if (dbm >= -75) return 'signal-good';
  if (dbm >= -80) return 'signal-fair';
  return 'signal-poor';
}

export function DevicesView({ data, onSelectGateway, onSelectAP }: Props) {
  const { gateway, accessPoints } = data;
  const gwClients = data.clients.filter(c => c.apId === gateway.id).length;

  // Build clients-per-AP map for the distribution row
  const clientsByAp = useMemo(() => {
    const m = new Map<string, Client[]>();
    for (const c of data.clients) {
      const list = m.get(c.apId) ?? [];
      list.push(c);
      m.set(c.apId, list);
    }
    return m;
  }, [data.clients]);

  const maxClients = useMemo(
    () => Math.max(1, ...accessPoints.map(ap => ap.clientCount)),
    [accessPoints],
  );

  const [sort, setSort] = useState<Sort>({ key: '', desc: false });
  const rows = useMemo<Row[]>(() => {
    // own order: the gateway, then wired, then mesh; offline last
    const own = [...accessPoints].sort((a, b) =>
      Number(a.status === 'offline') - Number(b.status === 'offline')
      || Number(a.uplinkType !== 'wired') - Number(b.uplinkType !== 'wired')
      || a.name.localeCompare(b.name));
    const all: Row[] = [{ gateway, clients: gwClients }, ...own.map(ap => ({ ap, clients: ap.clientCount }))];
    return VALUE[sort.key] ? sortRows(all, VALUE[sort.key], sort.desc) : all;
  }, [gateway, accessPoints, gwClients, sort]);

  return (
    <div className="topo-view">
      <div className="view-header">
        <span className="view-title">Geräte</span>
        <span className="view-count">{1 + accessPoints.length} Geräte</span>
      </div>

      <TermList label="Begriffe:" ids={['gateway', 'access-point', 'uplink', 'mesh', 'dbm', 'ping']} />

      <ListTools options={SORTS} sort={sort} onSort={setSort} onCsv={() => saveCsv('geraete', deviceTable(rows))} />

      <div className="device-list">
        {rows.map(({ ap }) => {
            if (!ap) return (
              <DeviceRow
                key={gateway.id}
                type="gateway"
                name={gateway.name}
                model={gateway.model}
                ip={gateway.ip}
                status={gateway.status}
                badge="Gateway"
                badgeMod="gateway"
                detail={gwClients > 0 ? `${gwClients} direkte Clients` : gateway.uptime ? `Uptime: ${gateway.uptime}` : ''}
                extra={gateway.pingMs != null ? `Ping: ${gateway.pingMs} ms` : undefined}
                onClick={onSelectGateway}
              />
            );
            const apClients = clientsByAp.get(ap.id) ?? [];
            const avg = ap.status !== 'offline' ? avgSignal(apClients) : null;
            const loadPct = Math.round((ap.clientCount / maxClients) * 100);
            return (
              <DeviceRow
                key={ap.id}
                type="ap"
                name={ap.name}
                model={ap.model}
                ip={ap.ip}
                status={ap.status}
                badge={uplinkLabel(ap)}
                badgeMod={ap.uplinkType}
                signal={uplinkSignal(ap)}
                detail={`${ap.clientCount} Clients`}
                onClick={() => onSelectAP(ap)}
                clientDistribution={ap.status !== 'offline' ? { avg, loadPct } : undefined}
              />
            );
          })}
      </div>
    </div>
  );
}

interface RowProps {
  type: 'gateway' | 'ap';
  name: string;
  model: string;
  ip: string;
  status: NodeStatus;
  badge: string;
  badgeMod: string;
  signal?: number;
  detail: string;
  extra?: string;
  onClick: () => void;
  clientDistribution?: { avg: number | null; loadPct: number };
}

function DeviceRow({ type, name, model, ip, status, badge, badgeMod, signal, detail, extra, onClick, clientDistribution }: RowProps) {
  return (
    <div className={`device-row device-row--${status}`} {...pressable(onClick)}>
      <div className="device-row__icon">
        {type === 'gateway' ? <IconRouter size={18} /> : <IconAP size={16} />}
      </div>
      <div className="device-row__info">
        <div className="device-row__name">{name}</div>
        <div className="device-row__meta">{model} · {ip}</div>
      </div>
      <span className={`device-badge device-badge--${badgeMod}`}>{badge}</span>
      {signal != null && (
        <div className="device-row__signal">
          <SignalBar dbm={signal} />
          <span className="device-row__dbm">{signal} dBm</span>
        </div>
      )}
      <div className="device-row__right">
        <span className="device-row__detail">{detail}</span>
        {extra && <span className="device-row__extra">{extra}</span>}
      </div>
      <StatusDot status={status} named />
      {clientDistribution && (
        <div className="device-row__distribution">
          {clientDistribution.avg != null && (
            <span className={`dist-signal ${signalColor(clientDistribution.avg)}`}>
              Ø {clientDistribution.avg} dBm
            </span>
          )}
          <div className="dist-bar" title="Anzahl der Geräte im Vergleich zum Access Point mit den meisten Geräten">
            <div className="dist-bar__fill" style={{ width: `${clientDistribution.loadPct}%` }} />
          </div>
          <span className="dist-load">{clientDistribution.loadPct} % vom vollsten AP</span>
        </div>
      )}
    </div>
  );
}
