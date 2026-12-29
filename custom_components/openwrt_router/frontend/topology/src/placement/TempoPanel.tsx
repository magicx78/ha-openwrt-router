/** TempoPanel — speed, answer time and jitter while walking, each with its own small chart. */

import React from 'react';
import { TermLabel } from '../glossary/Glossary';
import { chartLines, numberText, type TempoPoint } from './tempo';

const W = 300;
const H = 56;

function TempoChart({ points, field, now, unit, label }: { points: TempoPoint[]; field: 'speed' | 'ping'; now: number; unit: string; label: string }) {
  const { lines, top } = chartLines(points, field, now, W, H);
  return (
    <figure className="place-chart">
      <div className="place-chart__top">{numberText(top)} {unit}</div>
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={label}>
        <line x1="0" x2={W} y1="0.5" y2="0.5" className="place-chart__grid" />
        <line x1="0" x2={W} y1={H / 2} y2={H / 2} className="place-chart__grid" />
        <line x1="0" x2={W} y1={H - 0.5} y2={H - 0.5} className="place-chart__grid" />
        {lines.map(l => (l.length === 1
          // A single value is a dot: round ends of a line without length.
          ? <polyline key={l[0]} points={`${l[0]} ${l[0]}`} className="place-chart__line place-chart__line--dot" />
          : (
            <React.Fragment key={l[0]}>
              <polygon points={`${l[0].split(',')[0]},${H} ${l.join(' ')} ${l[l.length - 1].split(',')[0]},${H}`} className="place-chart__area" />
              <polyline points={l.join(' ')} className="place-chart__line" />
            </React.Fragment>
          )))}
      </svg>
      <figcaption><span>vor 1 Minute</span><span>jetzt</span></figcaption>
    </figure>
  );
}

const value = (v: number | null | undefined, unit: string): string => (v == null ? '–' : `${numberText(v)} ${unit}`);

export function TempoPanel({ points, on, ready, onToggle, now = Date.now() }: {
  points: TempoPoint[];
  on: boolean;
  /** A router hears the phone; otherwise nothing is timed. */
  ready: boolean;
  onToggle: (on: boolean) => void;
  now?: number;
}) {
  const last = ready ? points[points.length - 1] : undefined;
  return (
    <div className="place-tempo">
      <label className="place-tempo__switch">
        <input type="checkbox" checked={on} onChange={e => onToggle(e.target.checked)} />
        <span>Tempo mitmessen</span>
      </label>
      {on && (
        <>
          <div className="place-tempo__row">
            <div className="place-tempo__name">Durchsatz</div>
            <div className="place-tempo__value">{value(last?.speed, 'Mbit/s')}</div>
          </div>
          <TempoChart points={points} field="speed" now={now} unit="Mbit/s" label="Durchsatz der letzten Minute" />
          <div className="place-tempo__row">
            <div className="place-tempo__name">Antwortzeit</div>
            <div className="place-tempo__value">{value(last?.ping, 'ms')}</div>
          </div>
          <TempoChart points={points} field="ping" now={now} unit="ms" label="Antwortzeit der letzten Minute" />
          <div className="place-tempo__row">
            <div className="place-tempo__name">Schwankung (<TermLabel text="Jitter" />)</div>
            <div className="place-tempo__value">{value(last?.jitter, 'ms')}</div>
          </div>
          <div className="simple-note">
            {ready
              ? 'Gemessen vom Handy bis Home Assistant. Je Messung werden höchstens 4 MB geladen. Öffnest du Home Assistant über eine Adresse im Internet, zählt der Weg dorthin mit.'
              : 'Pause: Das Tempo wird nur gemessen, solange ein Router dein Handy im WLAN hört. So kostet es keine mobilen Daten.'}
          </div>
        </>
      )}
    </div>
  );
}
