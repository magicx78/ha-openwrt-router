/**
 * ClientsView — searchable, filterable list of all WiFi clients.
 * Click any row to open the DetailPanel for that client.
 */

import React, { useState, useMemo } from 'react';
import { signalText } from '../layout';
import { TopologyData, Client, AccessPoint } from '../types';
import { matchesClientStatus, type ClientStatusFilter } from '../utils/topologyFilter';
import { StatusDot } from './StatusDot';
import { SignalBar } from './SignalBar';
import { IconSearch, IconSmartphone, IconLaptop, IconIoT, IconGuest, IconOther } from './Icons';
import { KnownDevices } from '../records/KnownDevices';
import { useRecordApi } from '../records/RecordForm';
import { recordText } from '../records/recordModel';
import { TermList } from '../glossary/Glossary';
import { pressable } from '../utils/pressable';
import { FilterFold } from './FilterFold';
import { ListTools, type SortOption } from './ListTools';
import { STATUS_RANK, sortRows, type Sort } from '../utils/listSort';
import { clientTable, knownSignal, shownName } from '../utils/listExport';
import { saveCsv } from '../utils/csv';

interface Props {
  data: TopologyData;
  onSelectClient: (client: Client) => void;
  /** Shown below the list. */
  children?: React.ReactNode;
}

type BandFilter  = 'all' | '2.4' | '5' | '6';
type StatusFilter = 'all' | ClientStatusFilter;

const STATUS_FILTER_LABEL: Record<StatusFilter, string> = {
  all: 'Alle Status',
  online: 'Online',
  warning: 'Schwaches Signal',
  offline: 'Offline',
};

const SORTS: SortOption[] = [
  { key: '', label: 'Sortierung: wie gemeldet' },
  { key: 'name', label: 'Nach Name' },
  { key: 'ap', label: 'Nach Access Point' },
  { key: 'signal', label: 'Nach Signal' },
  { key: 'band', label: 'Nach Band' },
  { key: 'status', label: 'Nach Status' },
  { key: 'ip', label: 'Nach IP-Adresse' },
  { key: 'since', label: 'Nach Verbindungsdauer', desc: true },
];

function CategoryIcon({ category }: { category: Client['category'] }) {
  const s = 13;
  switch (category) {
    case 'smartphone': return <IconSmartphone size={s} />;
    case 'laptop':     return <IconLaptop size={s} />;
    case 'iot':        return <IconIoT size={s} />;
    case 'guest':      return <IconGuest size={s} />;
    default:           return <IconOther size={s} />;
  }
}

export function ClientsView({ data, onSelectClient, children }: Props) {
  const [search,     setSearch]     = useState('');
  const [bandFilter, setBandFilter] = useState<BandFilter>('all');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');
  const [vlanFilter, setVlanFilter] = useState<number | null>(null);

  const [allKnown, setAllKnown] = useState(false);
  const records = useRecordApi();
  const [sort, setSort] = useState<Sort>({ key: '', desc: false });

  // Build AP name lookup
  const apNames = useMemo<Map<string, string>>(() => {
    const m = new Map<string, string>();
    m.set(data.gateway.id, data.gateway.name);
    data.accessPoints.forEach(ap => m.set(ap.id, ap.name));
    return m;
  }, [data]);

  const filtered = useMemo(() => {
    const q = search.toLowerCase();
    return data.clients.filter(c => {
      if (bandFilter !== 'all') {
        const band = c.band.toLowerCase();
        if (bandFilter === '2.4' && !band.includes('2.4')) return false;
        if (bandFilter === '5'   && !band.includes('5g') && !band.includes('5 ')) return false;
        if (bandFilter === '6'   && !band.includes('6'))  return false;
      }
      if (statusFilter !== 'all' && !matchesClientStatus(c.status, statusFilter)) return false;
      if (vlanFilter !== null && c.vlanId !== vlanFilter) return false;
      if (q) {
        return (
          c.name.toLowerCase().includes(q) ||
          c.hostname.toLowerCase().includes(q) ||
          c.ip.includes(q) ||
          c.mac.toLowerCase().includes(q) ||
          (c.manufacturer ?? '').toLowerCase().includes(q) ||
          recordText(c.record).toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [data.clients, bandFilter, statusFilter, vlanFilter, search]);

  const shown = useMemo(() => {
    const value: Record<string, (c: Client) => string | number | undefined> = {
      name: shownName,
      ap: c => apNames.get(c.apId) ?? c.apId,
      signal: knownSignal,
      band: c => c.band,
      status: c => STATUS_RANK[c.status],
      ip: c => c.ip,
      since: c => c.connectedSince,
    };
    return value[sort.key] ? sortRows(filtered, value[sort.key], sort.desc) : filtered;
  }, [filtered, apNames, sort]);

  const bands = useMemo(() => {
    const set = new Set<string>();
    data.clients.forEach(c => {
      const b = c.band.toLowerCase();
      if (b.includes('2.4')) set.add('2.4');
      else if (b.includes('6')) set.add('6');
      else if (b.includes('5')) set.add('5');
    });
    return set;
  }, [data.clients]);

  // Offered with two or more VLANs; a chosen one stays selectable when it empties.
  const vlans = useMemo(() => {
    const set = new Set<number>(vlanFilter === null ? [] : [vlanFilter]);
    data.clients.forEach(c => { if (c.vlanId != null) set.add(c.vlanId); });
    return [...set].sort((a, b) => a - b);
  }, [data.clients, vlanFilter]);

  return (
    <div className="topo-view">
      {/* Header + search */}
      <div className="view-header">
        <span className="view-title">Clients</span>
        {!allKnown && <span className="view-count">{filtered.length} / {data.clients.length}</span>}
      </div>

      {/* Search */}
      <label className="view-search">
        <IconSearch size={13} />
        <input
          type="text"
          aria-label="Clients suchen"
          placeholder="Name, IP, MAC, Hersteller…"
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
      </label>

      {records && (
        <div className="view-filters">
          <button type="button" className={`filter-btn${allKnown ? '' : ' active'}`} aria-pressed={!allKnown} onClick={() => setAllKnown(false)}>Verbunden (WLAN)</button>
          <button type="button" className={`filter-btn${allKnown ? ' active' : ''}`} aria-pressed={allKnown} onClick={() => setAllKnown(true)}>Alle bekannten Geräte</button>
        </div>
      )}

      {allKnown ? <KnownDevices query={search} expert refreshKey={data.timestamp} /> : <>
      {/* Filters */}
      <div className="view-filters">
        <FilterFold active={[bandFilter !== 'all', statusFilter !== 'all', vlanFilter !== null].filter(Boolean).length}>
        {(['all', '2.4', '5', '6'] as BandFilter[])
          .filter(b => b === 'all' || bands.has(b))
          .map(b => (
            <button
              key={b}
              className={`filter-btn${bandFilter === b ? ' active' : ''}`}
              onClick={() => setBandFilter(b)}
            >
              {b === 'all' ? 'Alle Bänder' : `${b} GHz`}
            </button>
          ))}
        <span className="view-filters__sep" />
        {(['all', 'online', 'warning', 'offline'] as StatusFilter[]).map(s => (
          <button
            key={s}
            className={`filter-btn${statusFilter === s ? ' active' : ''}`}
            onClick={() => setStatusFilter(s)}
          >
            {STATUS_FILTER_LABEL[s]}
          </button>
        ))}
        {(vlans.length > 1 || vlanFilter !== null) && (
          <select className="status-bar__select" aria-label="VLAN" value={vlanFilter ?? ''}
            onChange={e => setVlanFilter(e.target.value === '' ? null : Number(e.target.value))}>
            <option value="">Alle VLANs</option>
            {vlans.map(v => <option key={v} value={v}>VLAN {v}</option>)}
          </select>
        )}
        </FilterFold>
      </div>

      <TermList label="Begriffe:" ids={['dbm', 'band', 'access-point', 'ip', 'mac']} />

      {filtered.length > 0 && (
        <ListTools options={SORTS} sort={sort} onSort={setSort}
          onCsv={() => saveCsv('clients', clientTable(shown, id => apNames.get(id) ?? id))} />
      )}

      {/* Client list */}
      {filtered.length === 0 ? (
        <div className="view-empty">Keine Clients gefunden</div>
      ) : (
        <div className="client-list">
          {shown.map(client => (
            <ClientRow
              key={client.id}
              client={client}
              apName={apNames.get(client.apId) ?? client.apId}
              onClick={() => onSelectClient(client)}
            />
          ))}
        </div>
      )}
      </>}

      {children}
    </div>
  );
}

interface ClientRowProps {
  client: Client;
  apName: string;
  onClick: () => void;
}

function ClientRow({ client, apName, onClick }: ClientRowProps) {
  return (
    <div className="client-row" {...pressable(onClick)}>
      <div className="client-row__icon">
        <CategoryIcon category={client.category} />
      </div>
      <div className="client-row__info">
        <div className="client-row__name">{shownName(client)}</div>
        <div className="client-row__sub">
          {client.ip || '—'}
          {client.manufacturer ? ` · ${client.manufacturer}` : client.randomMac ? ' · private Adresse' : ''}
        </div>
      </div>
      <div className="client-row__signal">
        {client.signalKnown !== false && <SignalBar dbm={client.signal} />}
        <span className="client-row__dbm">{signalText(client)}</span>
      </div>
      <span className="client-row__band">{client.band}</span>
      <span className="client-row__ap">{apName}</span>
      <StatusDot status={client.status} named />
    </div>
  );
}
