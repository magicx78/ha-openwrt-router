/**
 * SwitchNodeCard — a switch in the topology (switch package 6).
 *
 * Managed switch (read over SNMP): a card with name, model, address and how
 * it hangs on the gateway, and a front panel with one jack per port in two
 * rows (odd numbers on top, even below, like the device). Each jack has an
 * LED whose state is told by shape and word as well as colour:
 *   ■ filled = Link · □ hollow = kein Link · × = abgeschaltet · ? = unbekannt
 * plus ▲ for the port facing the gateway, ▼ for a router entered on the
 * port and ! for a contradiction. Tapping a port shows its details below the
 * panel (works on touch screens, where tooltips do not).
 *
 * 1.57.0: with the switch's MAC table (contract 7.12) ▲ also marks the
 * measured uplink port, ▼ a router measured behind the port, and the port
 * details name measured routers and the number of known devices; hints of
 * the evaluation (unclear uplink or router) are listed under the panel.
 * Devices are only listed, never moved in the picture.
 *
 * Inferred switch (no SNMP, only guessed from the gateway's address table):
 * the small dashed card it always had, worded "vermutet".
 */

import React, { useMemo, useState } from 'react';
import type { AccessPoint, SwitchNode } from '../types';
import {
  LED_GLYPH,
  LED_TEXT,
  conflictText,
  fdbStatusText,
  portAssignments,
  hintText,
  ledState,
  portMarks,
  portNumber,
  portSummary,
  speedShort,
  switchConflictTexts,
  uplinkSummary,
  type LedState,
} from './switchModel';
import { TlSg3424Face } from '../devices/TlSg3424Face';
import { isTlSg3424, rateText, switchThroughputBps } from '../devices/deviceModel';
import { Sparkline, useSeries } from '../devices/Sparkline';

interface Props {
  sw: SwitchNode;
  gatewayId: string;
  accessPoints: AccessPoint[];
  routerName: (id: string) => string;
  dimmed?: boolean;
  onHover?: (id: string | null) => void;
  onDoubleClick?: () => void;
}

/** Ports per block of columns on the front panel (6 columns × 2 rows). */
const BLOCK = 12;

export function SwitchNodeCard({ sw, gatewayId, accessPoints, routerName, dimmed, onHover, onDoubleClick }: Props) {
  if (!sw.managed) return <InferredSwitchCard sw={sw} dimmed={dimmed} onHover={onHover} />;
  return (
    <ManagedSwitchCard
      sw={sw}
      gatewayId={gatewayId}
      accessPoints={accessPoints}
      routerName={routerName}
      dimmed={dimmed}
      onHover={onHover}
      onDoubleClick={onDoubleClick}
    />
  );
}

function InferredSwitchCard({ sw, dimmed, onHover }: Pick<Props, 'sw' | 'dimmed' | 'onHover'>) {
  const where = sw.gatewayPort ? `hinter ${sw.gatewayPort.toUpperCase()}` : 'Anschluss unbekannt';
  return (
    <div
      className={`switch-node${dimmed ? ' dimmed' : ''}`}
      title={`Vermuteter Switch ${where}: ${sw.apCount} Router teilen sich diesen Gateway-Port. Nicht gemessen.`}
      onMouseEnter={() => onHover?.(sw.id)}
      onMouseLeave={() => onHover?.(null)}
    >
      <div className="switch-node__icon" aria-hidden="true">⊕</div>
      <div className="switch-node__label">{sw.label}</div>
      <div className="switch-node__hint">? vermutet · {where}</div>
    </div>
  );
}

function ManagedSwitchCard({ sw, gatewayId, accessPoints, routerName, dimmed, onHover, onDoubleClick }: Props) {
  const [selected, setSelected] = useState<number | null>(null);
  const ports = sw.ports ?? [];
  const marks = useMemo(() => portMarks(sw, gatewayId, accessPoints), [sw, gatewayId, accessPoints]);
  const conflicts = useMemo(() => switchConflictTexts(sw, accessPoints), [sw, accessPoints]);
  const hints = useMemo(() => [...new Set((sw.hints ?? []).map(h => hintText(h, routerName)))], [sw, routerName]);
  const fdbState = fdbStatusText(sw);
  const assignments = useMemo(() => portAssignments(sw, gatewayId, routerName), [sw, gatewayId, routerName]);
  const reachable = sw.reachable !== false;
  const up = ports.filter(p => ledState(p, sw.reachable) === 'up').length;

  const describe = (ifIndex: number): string | null => {
    const p = ports.find(x => x.ifIndex === ifIndex);
    if (!p) return null;
    const m = marks.get(ifIndex);
    const extras: string[] = [];
    if (m?.gateway) extras.push('Richtung Gateway');
    if (m && m.conflicts.length > 0) extras.push(`${m.conflicts.length} Widerspruch`);
    // entered routers only: measured ones are named by the MAC table part
    const entered = p.routers.filter(r => r !== gatewayId);
    return portSummary({ ...p, routers: entered }, ledState(p, sw.reachable), routerName, extras);
  };
  const detail = selected != null ? describe(selected) : null;
  const selectedConflicts = selected != null
    ? [...new Set((marks.get(selected)?.conflicts ?? []).map(conflictText))]
    : [];
  const meta = [sw.model, sw.host].filter(Boolean).join(' · ');
  const device = isTlSg3424(sw.model);
  // The switch reports no CPU/memory over SNMP (firmware 2013): its own load
  // figure is the throughput summed over all ports, from its counters.
  const throughput = switchThroughputBps(ports, sw.reachable);
  const series = useSeries(`switch-throughput:${sw.id}`, throughput, sw);

  return (
    <div
      className={[
        'node-card switch-card',
        reachable ? 'switch-card--reachable' : 'switch-card--offline',
        dimmed ? 'dimmed' : '',
      ].filter(Boolean).join(' ')}
      role="group"
      aria-label={`Switch ${sw.label}`}
      onMouseEnter={() => onHover?.(sw.id)}
      onMouseLeave={() => onHover?.(null)}
      onDoubleClick={onDoubleClick}
    >
      <div className="switch-card__header">
        <SwitchIcon />
        <div className="switch-card__titles">
          <div className="switch-card__name">{sw.label}</div>
          {meta && <div className="switch-card__meta">{meta}</div>}
        </div>
        <span className={`switch-card__state switch-card__state--${reachable ? 'online' : 'offline'}`}>
          <span className="switch-card__state-icon" aria-hidden="true">{reachable ? '●' : '○'}</span>
          {reachable ? `${up}/${ports.length} Link` : 'nicht erreichbar'}
        </span>
      </div>

      <div className={`switch-card__uplink${sw.uplink ? '' : ' switch-card__uplink--unknown'}`}>
        {uplinkSummary(sw)}
      </div>

      {ports.length === 0 ? (
        <div className="switch-card__empty">Keine Ports gemeldet.</div>
      ) : device ? (
        <TlSg3424Face
          ports={ports}
          reachable={sw.reachable}
          marks={marks}
          selected={selected}
          onSelect={ifIndex => setSelected(s => (s === ifIndex ? null : ifIndex))}
          describe={describe}
          label={sw.label}
        />
      ) : (
        <div className="switch-face" role="group" aria-label="Ports">
          {ports.map((p, i) => {
            const state: LedState = ledState(p, sw.reachable);
            const m = marks.get(p.ifIndex);
            const label = describe(p.ifIndex) ?? '';
            const active = state === 'up' && ((p.rxBps ?? 0) + (p.txBps ?? 0)) > 0;
            return (
              <button
                key={p.ifIndex}
                type="button"
                className={[
                  'sw-port',
                  `sw-port--${state}`,
                  i % 2 === 1 ? 'sw-port--bottom' : 'sw-port--top',
                  i >= BLOCK && i % BLOCK < 2 ? 'sw-port--block' : '',
                  m && m.conflicts.length > 0 ? 'sw-port--conflict' : '',
                  selected === p.ifIndex ? 'sw-port--selected' : '',
                ].filter(Boolean).join(' ')}
                title={label}
                aria-label={label}
                aria-pressed={selected === p.ifIndex}
                data-port-anchor={`if:${p.ifIndex}`}
                onClick={e => {
                  e.stopPropagation();
                  setSelected(s => (s === p.ifIndex ? null : p.ifIndex));
                }}
              >
                {/* DOM order marks · number · jack; the bottom row reverses it, so
                    numbers and marks sit on the outer edge like on the device */}
                <span className="sw-port__marks" aria-hidden="true">
                  {m?.gateway && <span className="sw-port__mark-icon sw-port__mark-icon--gw">▲</span>}
                  {m && m.routers.length > 0 && <span className="sw-port__mark-icon sw-port__mark-icon--router">▼</span>}
                  {m && m.conflicts.length > 0 && <span className="sw-port__mark-icon sw-port__mark-icon--conflict">!</span>}
                </span>
                <span className="sw-port__num">{portNumber(p)}</span>
                <span className="sw-port__jack">
                  <span className={`sw-port__led${active ? ' sw-port__led--active' : ''}`}>
                    {LED_GLYPH[state] && <span className="sw-port__icon" aria-hidden="true">{LED_GLYPH[state]}</span>}
                  </span>
                </span>
              </button>
            );
          })}
        </div>
      )}

      {reachable && throughput != null && (
        <div className="dev-metrics" aria-label="Last des Switches">
          <div className="dev-metric">
            <span className="dev-metric__label" title="Summe RX + TX aller Ports, aus den SNMP-Zählern des Switches. CPU-Werte liefert diese Firmware nicht.">
              Last
            </span>
            <span className="dev-metric__value">{rateText(throughput)}</span>
            <Sparkline values={series} className="dev-spark--load" label={`Durchsatz-Verlauf, zuletzt ${rateText(throughput)}`} />
          </div>
        </div>
      )}

      {detail && (
        <div className="switch-card__detail" aria-live="polite">
          {detail}
          {selectedConflicts.length > 0 && (
            <ul className="switch-card__conflicts">
              {selectedConflicts.map(t => <li key={t}>{t}</li>)}
            </ul>
          )}
        </div>
      )}

      {/* 1.57.2: what sits on which port, always visible (phones have no tooltips) */}
      {assignments.length > 0 && (
        <div className="switch-card__assign">
          <div className="switch-card__assign-title">Port-Belegung</div>
          <ul className="switch-card__assign-list" aria-label="Port-Belegung">
            {assignments.map(row => (
              <li
                key={row.ifIndex}
                className={[
                  'sw-assign',
                  row.uplink ? 'sw-assign--uplink' : '',
                  selected === row.ifIndex ? 'sw-assign--selected' : '',
                ].filter(Boolean).join(' ')}
              >
                <button
                  type="button"
                  className="sw-assign__port"
                  aria-pressed={selected === row.ifIndex}
                  aria-label={`Port ${row.port} auswählen`}
                  onClick={e => {
                    e.stopPropagation();
                    setSelected(s => (s === row.ifIndex ? null : row.ifIndex));
                  }}
                >
                  {row.port}
                </button>
                <span className="sw-assign__text">
                  {[...(row.uplink ? ['Uplink (Richtung Gateway)'] : []), ...row.items].join(' · ')}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {(hints.length > 0 || fdbState) && selected == null && (
        <ul className="switch-card__hints" role="note" aria-label="Hinweise zur MAC-Tabelle">
          {fdbState && <li>{fdbState}</li>}
          {hints.map(t => <li key={t}>{t}</li>)}
        </ul>
      )}

      {conflicts.length > 0 && selected == null && (
        <div className="switch-card__warn" role="note">
          <span className="switch-card__warn-icon" aria-hidden="true">!</span>
          {conflicts.length === 1 ? conflicts[0] : `${conflicts.length} Widersprüche – Port antippen für Details`}
        </div>
      )}

      <div className="switch-card__legend" aria-hidden="true">
        {device ? (
          <>
            <span><i className="dev-legend-led" />Link/Act (flackert bei Verkehr)</span>
            <span><i className="dev-legend-led" />1000Mbps</span>
          </>
        ) : (
          <>
            <span><i className="sw-legend-icon sw-legend-icon--up" />{LED_TEXT.up}</span>
            <span><i className="sw-legend-icon sw-legend-icon--down" />{LED_TEXT.down}</span>
          </>
        )}
        <span><i className="sw-legend-icon sw-legend-icon--off">×</i>{LED_TEXT.off}</span>
        <span><i className="sw-legend-icon sw-legend-icon--unknown">?</i>{LED_TEXT.unknown}</span>
        <span><b className="sw-port__mark-icon sw-port__mark-icon--gw">▲</b>Gateway</span>
        <span><b className="sw-port__mark-icon sw-port__mark-icon--router">▼</b>Router</span>
      </div>
      {speedLegend(ports.map(p => (ledState(p, sw.reachable) === 'up' ? speedShort(p.speedMbps) : '')))}
    </div>
  );
}

/** One line "1G: 4 · 100M: 3" under the panel; nothing while no port is up. */
function speedLegend(speeds: string[]): React.ReactNode {
  const count = new Map<string, number>();
  for (const s of speeds) if (s) count.set(s, (count.get(s) ?? 0) + 1);
  if (count.size === 0) return null;
  const text = [...count.entries()].map(([s, n]) => `${s}: ${n}`).join(' · ');
  return <div className="switch-card__speeds">Geschwindigkeit {text}</div>;
}

function SwitchIcon() {
  return (
    <svg className="switch-card__icon" viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
      <rect x="2" y="7" width="20" height="10" rx="2" fill="none" stroke="currentColor" strokeWidth="1.6" />
      <rect x="5" y="11" width="2.4" height="3" fill="currentColor" />
      <rect x="9" y="11" width="2.4" height="3" fill="currentColor" />
      <rect x="13" y="11" width="2.4" height="3" fill="currentColor" />
      <rect x="17" y="11" width="2.4" height="3" fill="currentColor" />
    </svg>
  );
}
