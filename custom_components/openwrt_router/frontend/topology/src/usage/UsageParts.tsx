/** Pieces both views share: the bars of the last days and the switch-on of the devices. */

import React from 'react';
import { formatBytes } from '../utils/format';
import type { UsageData } from './usageApi';
import { dayBars } from './usageModel';

/** Download per day; every bar carries its value, so nothing hides behind a hover. */
export function DayBars({ data }: { data: UsageData }) {
  const { bars, usual } = dayBars(data);
  if (!bars.some(b => b.known)) return null;
  return (
    <figure className="usage-chart">
      <figcaption>
        Geladen pro Tag in GB{usual !== null && `. Gestrichelt: ein üblicher Tag (${formatBytes(data.day?.down.median)})`}
      </figcaption>
      <ol className="usage-bars">
        {bars.map(b => (
          <li key={b.date} className={`usage-bar${b.today ? ' usage-bar--today' : ''}${b.complete ? '' : ' usage-bar--part'}`} title={b.spoken}>
            <span className="usage-sr">{b.spoken}</span>
            <span className="usage-bar__value" aria-hidden="true">{b.value}</span>
            <span className="usage-bar__plot" aria-hidden="true">
              {usual !== null && <span className="usage-bar__usual" style={{ bottom: `${usual}%` }} />}
              <span className="usage-bar__fill" style={{ height: `${b.height}%` }} />
            </span>
            <span className="usage-bar__label" aria-hidden="true">{b.label}</span>
          </li>
        ))}
      </ol>
      {bars.some(b => !b.complete && b.known) && <div className="usage-legend">Blasse Balken: nur ein Teil des Tages wurde gemessen.</div>}
    </figure>
  );
}

/** Offered while a router is not measured yet; nothing is changed on a router. */
export function EnableDevices({ data, isAdmin, onEnable, busy, buttonClass }: {
  data: UsageData; isAdmin: boolean; onEnable: () => void; busy: boolean; buttonClass: string;
}) {
  const { state, routers, routers_on: on } = data.devices;
  if (routers === 0 || on >= routers) return null;
  const off = state === 'off';
  return (
    <div className="usage-enable">
      {off && <p className="usage-text">Der Verbrauch je Gerät wird noch nicht gemessen.{!isAdmin && ' Ein Administrator kann es hier einschalten.'}</p>}
      {isAdmin && (
        <>
          <button type="button" className={`${buttonClass} btn-go`} disabled={busy} onClick={onEnable}>
            {busy ? 'Wird eingeschaltet …' : off ? 'Verbrauch je Gerät messen' : 'An allen Routern messen'}
          </button>
          <p className="usage-legend">
            An den Routern wird nichts geändert und keine zusätzliche Abfrage gestellt. In Home Assistant kommen einige
            Traffic-Sensoren dazu. Ausschalten geht je Router in den Optionen der Integration.
          </p>
        </>
      )}
    </div>
  );
}
