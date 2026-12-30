/**
 * RouterCard.tsx — the one card for every router (gateway and access points),
 * drawn after the owner's picture: head, LAN | WAN | Uptime, CPU and RAM with
 * their lines, VLAN pills, one tile per port, the drawn rear panel (vents,
 * RJ45 jacks with link and activity LED, POWER, RESET) and the footer.
 *
 * Every jack carries data-port-anchor="<port>": TopologyView measures it and
 * the cables end there (layout.ts).
 */

import React, { useEffect, useRef, useState } from 'react';
import type { IncidentCounts, PortStat, SecurityHintCounts } from '../types';
import { IncidentBadge } from '../components/IncidentBadge';
import { SecurityBadge } from '../components/SecurityBadge';
import { vlanColor } from '../utils/vlanColor';
import {
  DASH, RouterCardModel, RouterCardPort, CounterSample,
  backendRates, blinkSeconds, counterSample, percentText, portBytes, portLeds, portRates, ratesStaleMs, sparkPoints,
} from './routerCardModel';

/** Bytes/s per port from the change of the counters between two polls. */
export function usePortRates(ports: readonly RouterCardPort[]): Record<string, number> {
  const prev = useRef<CounterSample | null>(null);
  const [rates, setRates] = useState<Record<string, number>>({});
  // one key per poll: the effect runs when a counter changed, not on every render
  const key = ports.map(p => `${p.key}=${portBytes(p.stat) ?? ''}`).join('|');
  const latest = useRef(ports);
  latest.current = ports;
  useEffect(() => {
    const cur = counterSample(latest.current.map(p => p.stat), Date.now());
    if (Object.keys(cur.bytes).length === 0) { prev.current = null; setRates({}); return; }
    const last = prev.current;
    setRates(portRates(last, cur));
    prev.current = cur;
    if (!last) return;
    // counters that stop changing (router unreachable, cached snapshot) end the blinking
    const t = setTimeout(() => setRates({}), ratesStaleMs(cur.at - last.at));
    return () => clearTimeout(t);
  }, [key]);
  return rates;
}

function RouterGlyph() {
  return (
    <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" className="rc-glyph">
      <path d="M7 12V5M17 12V5" />
      <rect x="3" y="12" width="18" height="7" rx="2" />
      <circle cx="8" cy="15.5" r="0.9" /><circle cx="11" cy="15.5" r="0.9" /><circle cx="14" cy="15.5" r="0.9" />
    </svg>
  );
}

function UsersGlyph() {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" className="rc-glyph">
      <circle cx="9" cy="8" r="3.2" /><path d="M3 20c0-3.6 2.7-6 6-6s6 2.4 6 6" />
      <circle cx="17" cy="9" r="2.6" /><path d="M16 14.2c2.9.2 5 2.3 5 5.8" />
    </svg>
  );
}

function TopologyGlyph() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" className="rc-glyph">
      <rect x="9" y="3" width="6" height="5" rx="1" /><rect x="3" y="16" width="6" height="5" rx="1" />
      <rect x="15" y="16" width="6" height="5" rx="1" /><path d="M12 8v4M6 16v-4h12v4" />
    </svg>
  );
}

function Spark({ values, area, max }: { values: number[]; area?: boolean; max?: number }) {
  const W = 120, H = 18;
  const pts = sparkPoints(values, W, H, max);
  if (!pts) return <span className="rc-spark rc-spark--empty" aria-hidden="true" />;
  return (
    <svg className={`rc-spark${area ? ' rc-spark--area' : ''}`} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" aria-hidden="true">
      {area && <polygon points={`0,${H} ${pts} ${W},${H}`} className="rc-spark__fill" />}
      <polyline points={pts} className="rc-spark__line" />
    </svg>
  );
}

function Jack({ port, rate, online, highlighted }: { port: RouterCardPort; rate?: number; online: boolean; highlighted: boolean }) {
  const led = portLeds(port, rate, online);
  const style = led.act === 'act' && rate != null
    ? ({ '--rc-blink': `${blinkSeconds(rate)}s` } as React.CSSProperties)
    : undefined;
  return (
    <span
      className={`rc-jack rc-jack--${led.link === 'on' ? 'up' : 'down'}${highlighted ? ' rc-jack--hi' : ''}`}
      data-port-anchor={port.key}
      title={`${port.label}: ${port.up ? `Verbindung ${port.speed}` : 'keine Verbindung'}`}
    >
      <span className="rc-jack__socket" style={style}>
        <i className={`rc-led rc-led--link rc-led--${led.link}`} />
        <i className={`rc-led rc-led--act rc-led--${led.act}`} />
        <span className="rc-jack__pins" />
        {led.link === 'on' && <span className="rc-plug" aria-hidden="true" />}
      </span>
      <span className="rc-jack__label">{port.label}</span>
    </span>
  );
}

/** Screen reader name of the focusable card head: what Enter and the arrow keys do. */
export function headLabel(name: string, movable: boolean): string {
  return `${name}: Enter öffnet die Details${movable ? ', Pfeiltasten verschieben die Karte' : ''}`;
}

export interface RouterCardProps {
  card: RouterCardModel;
  selected: boolean;
  dimmed: boolean;
  flashing?: boolean;
  /** Extra classes on the card root (heatmap, VLAN accent …). */
  extraClass?: string;
  dataAttrs?: Record<string, string | number | undefined>;
  incidents?: IncidentCounts;
  securityHints?: SecurityHintCounts;
  /** Ports whose cable is highlighted right now (lower-case names). */
  highlightedPorts?: ReadonlySet<string>;
  onSelect: () => void;
  onHover: (id: string | null) => void;
  onContextMenu?: (x: number, y: number) => void;
  onDoubleClick?: () => void;
  onSelectPort?: (port: PortStat) => void;
  onOpenDiagnose?: () => void;
  onOpenSecurity?: () => void;
  /** "Topologie" button: bring this router into view. */
  onTopology?: () => void;
  /** Access points: the client count opens the client list. */
  onToggleClients?: () => void;
  clientsExpanded?: boolean;
  /** Pointer down on the head: start moving the card (TopologyView). */
  onDragStart?: (e: React.PointerEvent<HTMLElement>) => void;
  onDragKey?: (e: React.KeyboardEvent<HTMLElement>) => void;
}

export function RouterCard({
  card, selected, dimmed, flashing, extraClass, dataAttrs, incidents, securityHints, highlightedPorts,
  onSelect, onHover, onContextMenu, onDoubleClick, onSelectPort, onOpenDiagnose, onOpenSecurity,
  onTopology, onToggleClients, clientsExpanded, onDragStart, onDragKey,
}: RouterCardProps) {
  // the backend's rate is there on the first look; the counters only help with an older backend
  const rates = { ...usePortRates(card.ports), ...backendRates(card.ports) };
  const online = card.status !== 'offline';
  const cols = Math.max(1, Math.min(card.ports.length, 5));
  const cls = [
    'node-card router-card',
    `router-card--${card.kind}`,
    `status-${card.status}`,
    selected ? 'selected' : '',
    dimmed ? 'dimmed' : '',
    flashing ? 'status-flash' : '',
    extraClass ?? '',
  ].filter(Boolean).join(' ');
  const style = { '--rc-cols': cols, '--rc-ports': Math.max(card.ports.length, 1) } as React.CSSProperties;
  const clientsText = card.clients == null ? DASH : String(card.clients);

  return (
    <div
      className={cls}
      style={style}
      {...dataAttrs}
      data-router-card={card.kind}
      onClick={onSelect}
      onMouseEnter={() => onHover(card.id)}
      onMouseLeave={() => onHover(null)}
      onContextMenu={e => { e.preventDefault(); onContextMenu?.(e.clientX, e.clientY); }}
      onDoubleClick={e => { e.stopPropagation(); onDoubleClick?.(); }}
    >
      <header
        className="rc-head"
        onPointerDown={onDragStart}
        onKeyDown={e => {
          // Enter / Space on the focused head open the details like a click;
          // arrow keys still move the card (onDragKey).
          if ((e.key === 'Enter' || e.key === ' ') && e.target === e.currentTarget) {
            e.preventDefault();
            onSelect();
            return;
          }
          onDragKey?.(e);
        }}
        tabIndex={0}
        // not role="button": the head can hold the problem button, and a
        // button must not contain another one; Enter is announced instead
        role="group"
        aria-keyshortcuts="Enter"
        aria-label={headLabel(card.name, !!onDragStart)}
      >
        <span className="rc-icon"><RouterGlyph /></span>
        <span className="rc-head__rule" aria-hidden="true" />
        <span className="rc-title">
          <span className="rc-name">{card.name}</span>
          <span className="rc-model">{card.model}</span>
        </span>
        <span className="rc-head__end">
          <IncidentBadge counts={incidents} onOpen={onOpenDiagnose} />
          <SecurityBadge hints={securityHints} onOpen={onOpenSecurity} />
          <span className={`rc-pill rc-pill--${card.status}`}><i aria-hidden="true" />{card.statusText}</span>
        </span>
      </header>

      <div className="rc-kv">
        <div><span className="rc-label">LAN</span><span className="rc-value">{card.lan}</span></div>
        <div><span className="rc-label">WAN</span><span className="rc-value">{card.wan}</span></div>
        <div><span className="rc-label">Uptime</span><span className="rc-value">{card.uptime}</span></div>
      </div>

      <div className="rc-perf">
        <div>
          <span className="rc-label">CPU</span>
          <span className="rc-pct">{percentText(card.cpu)}</span>
          <Spark values={card.cpuHistory} />
        </div>
        <div>
          <span className="rc-label">RAM</span>
          <span className="rc-pct">{percentText(card.mem)}</span>
          <Spark values={card.memHistory} area max={100} />
        </div>
      </div>

      <div className="rc-vlans">
        <span className="rc-label">VLAN</span>
        {card.vlans.length === 0 ? <span className="rc-value rc-value--none">{DASH}</span> : card.vlans.map(v => (
          <span
            key={v.id}
            className={`rc-vlan rc-vlan--${v.state}${card.vlansStale ? ' rc-vlan--stale' : ''}`}
            style={{ '--rc-vlan': vlanColor(v.id) } as React.CSSProperties}
            data-vlan={v.id}
            title={card.vlansStale ? `VLAN ${v.id} · gecachte Daten (Router kurzzeitig offline)` : `VLAN ${v.id}${v.state !== 'unknown' ? ` · ${v.state}` : ''}`}
          >VLAN {v.id}</span>
        ))}
      </div>

      {card.ports.length > 0 && (
        <div className="rc-tiles">
          {card.ports.map(p => (
            <button
              key={p.key}
              type="button"
              className={`rc-tile rc-tile--${p.up ? 'up' : 'down'}${p.role === 'wan' ? ' rc-tile--wan' : ''}`}
              onClick={e => { e.stopPropagation(); onSelectPort?.(p.stat); }}
              title={`${p.label} · Details`}
            >
              <span className="rc-tile__head"><b>{p.label}</b><i className="rc-tile__dot" aria-hidden="true" /></span>
              <span>Kabel: <em>{p.up ? 'aktiv' : 'getrennt'}</em></span>
              <span title="Geschwindigkeit">Tempo: <em>{p.speed}</em></span>
              <span className="rc-tile__vlan" title={p.vlanTitle || undefined}>VLAN: {p.vlan}</span>
            </button>
          ))}
        </div>
      )}

      <div className="rc-rear" aria-label="Rückseite">
        <span className="rc-vents rc-vents--left" aria-hidden="true" />
        {card.ports.length > 0 && (
          <span className="rc-jacks">
            {card.ports.map(p => (
              <Jack key={p.key} port={p} rate={rates[p.key]} online={online} highlighted={highlightedPorts?.has(p.key) ?? false} />
            ))}
          </span>
        )}
        <span className="rc-power" aria-hidden="true"><span className="rc-power__dc" /><span className="rc-jack__label">POWER</span></span>
        <span className="rc-reset" aria-hidden="true"><span className="rc-reset__pin" /><span className="rc-jack__label">RESET</span></span>
        <span className="rc-vents rc-vents--right" aria-hidden="true" />
      </div>

      <footer className="rc-foot">
        {onToggleClients ? (
          <button
            type="button"
            className={`rc-clients rc-clients--button${clientsExpanded ? ' expanded' : ''}`}
            onClick={e => { e.stopPropagation(); onToggleClients(); }}
            aria-expanded={clientsExpanded ?? false}
            title={clientsExpanded ? 'Clients einklappen' : 'Clients ausklappen'}
          >
            <UsersGlyph /><span><b>{clientsText}</b> Clients</span>
          </button>
        ) : (
          <span className="rc-clients"><UsersGlyph /><span><b>{clientsText}</b> Clients</span></span>
        )}
        {onTopology && (
          <button
            type="button"
            className="rc-topo-btn"
            onClick={e => { e.stopPropagation(); onTopology(); }}
            title="In der Topologie heranholen"
          >
            <TopologyGlyph />Topologie
          </button>
        )}
      </footer>
    </div>
  );
}
