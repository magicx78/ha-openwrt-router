/**
 * KnownDevices — also the devices on a cable and those that are switched off.
 * "Einfach" shows them below the connected ones, "Experte" shows the whole
 * list. Loaded on tap only; a query filters it like the list above.
 */

import React, { useMemo } from 'react';
import { useLatestRead } from '../brand/useLatestRead';
import { manufacturerText } from '../utils/clientName';
import { countLabel, valueOrDash } from '../utils/format';
import type { KnownDevice, KnownDevices as Answer } from './recordApi';
import { findKnown, knownManufacturer, knownName, linkText, recordFacts } from './recordModel';
import { RecordEdit, useRecordApi } from './RecordForm';
import { WakeButton } from './WakeButton';

function KnownRow({ device: d, expert, onSaved }: { device: KnownDevice; expert: boolean; onSaved: () => void }) {
  const name = knownName(d);
  const facts: Array<[string, string]> = [
    ...recordFacts(d.record),
    ...(expert ? [['Name im Netzwerk', valueOrDash(d.hostname ?? '')] as [string, string]] : []),
    ['Hersteller', manufacturerText({ mac: d.mac, manufacturer: knownManufacturer(d), randomMac: d.random_mac })],
    ['IP-Adresse', valueOrDash(d.ip ?? '')],
    ['MAC-Adresse', d.mac],
  ];
  return (
    <li>
      <details className="simple-device">
        <summary>
          <span className="simple-device__text">
            <span className="simple-device__name">{name}</span>
            <span className="simple-device__sub">{linkText(d)}</span>
          </span>
        </summary>
        <dl className="simple-facts">
          {facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
        </dl>
        <RecordEdit mac={d.mac} record={d.record} shownName={name} onSaved={onSaved} />
        <WakeButton device={d} />
      </details>
    </li>
  );
}

interface ListProps {
  answer: Answer;
  query: string;
  hidden?: ReadonlySet<string>;
  expert?: boolean;
  onSaved: () => void;
}

export function KnownList({ answer, query, hidden, expert = false, onSaved }: ListProps) {
  const found = findKnown(answer.devices, query, hidden);
  return (
    <>
      <div className="simple-note" role="status">
        {found.length === 0
          ? query.trim() ? 'Kein weiteres Gerät passt dazu.' : 'Es gibt keine weiteren Geräte.'
          : `${countLabel(found.length, 'Gerät', 'Geräte')}${expert ? '' : ' am Kabel oder gerade nicht gesehen'}`}
        {answer.total > answer.devices.length && ` (gezeigt werden höchstens ${answer.devices.length} von ${answer.total})`}
      </div>
      <ul className="simple-list">
        {found.map(d => <KnownRow key={d.mac} device={d} expert={expert} onSaved={onSaved} />)}
      </ul>
    </>
  );
}

/**
 * `refreshKey` loads the list again with every new snapshot while it is open:
 * one request at a time, and the newest answer stays (brand/latestRead.ts).
 */
export function KnownDevices({ query, hidden, expert, refreshKey }: {
  query: string; hidden?: ReadonlySet<string>; expert?: boolean; refreshKey?: string;
}) {
  const api = useRecordApi();
  const read = useMemo(() => (api ? (stop: AbortSignal) => api.list(stop) : undefined), [api]);
  const { data: answer, error, reload } = useLatestRead<Answer>(read, refreshKey);

  if (!answer) {
    if (error === null) return <div className="simple-note" role="status">Einen Moment …</div>;
    return (
      <div className="simple-note known-retry" role="alert">
        <span>Die Liste lässt sich gerade nicht laden.</span>
        <button type="button" className="diag-btn error-note__retry" onClick={reload}>Erneut versuchen</button>
      </div>
    );
  }
  return (
    <>
      {error !== null && (
        <div className="simple-note known-retry" role="status">
          <span>Die Liste ließ sich gerade nicht neu laden. Du siehst den letzten Stand.</span>
          <button type="button" className="diag-btn error-note__retry" onClick={reload}>Erneut versuchen</button>
        </div>
      )}
      <KnownList answer={answer} query={query} hidden={hidden} expert={expert} onSaved={reload} />
    </>
  );
}
