/** TuneCard — the fleet Wi-Fi tuning in the view "Einfach": plain words, nothing to press. */

import React from 'react';
import type { TuneApi, TuneData } from './tuneModel';
import { autoText, RF_OFF_TEXT, measuredLine, neighbourLine, plural, roamLine, tuneHeadline } from './tuneModel';
import { useTune } from './useTune';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;

export function TuneCard({ api, initial = null }: { api: TuneApi; initial?: TuneData | null }) {
  const { data, error, status } = useTune(api, initial);
  // Not for this user, or an older backend: the card is simply not there.
  if (data === null && (status === 403 || status === 404)) return null;
  const head = data && tuneHeadline(data);
  const avoidable = data ? Math.max(data.conflicts - data.after_all, 0) : 0;
  return (
    <section className="simple-card tune">
      <h2>WLAN-Abstimmung</h2>
      {data === null && <div className="simple-note" role="status">{error ?? 'Wird geladen …'}</div>}
      {data && head && (
        <>
          <div className={`tune-head simple-tone--${head.tone}`}>
            <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
            <div>
              <div className="tune-head__title">{head.title}</div>
              <div className="tune-head__text">{head.text}</div>
            </div>
          </div>
          {data.state !== 'unknown' && (
            <dl className="simple-facts tune-facts">
              <div><dt>WLAN-Stationen</dt>
              <dd>{data.routers === 1 ? '1 Router' : `${data.routers} Router`} mit {plural(data.radios, 'Funkmodul', 'Funkmodulen')}, als ein gemeinsames WLAN geplant</dd></div>
              <div><dt>Stationen, die sich gegenseitig stören</dt>
              <dd>
                {data.conflicts === 0 ? 'Keine' : plural(data.conflicts, 'Überschneidung', 'Überschneidungen')}
                {data.conflicts > 0 && (avoidable > 0 ? `, davon ${avoidable} vermeidbar` : ', keine davon vermeidbar')}
              </dd></div>
              <div><dt>Was das System sicher selbst erledigen könnte</dt>
              <dd>{data.counts.auto === 0 ? 'Im Moment nichts' : data.counts.auto === 1 ? '1 Änderung' : `${data.counts.auto} Änderungen`}</dd></div>
              <div><dt>Was eine Fachperson entscheiden muss</dt>
              <dd>{data.counts.admin + data.counts.never === 0 ? 'Nichts' : plural(data.counts.admin + data.counts.never, 'Änderung', 'Änderungen')}</dd></div>
              <div><dt>Wie stark sie sich wirklich stören</dt>
              <dd>{measuredLine(data)}</dd></div>
              <div><dt>Hinweise zu Kanalbreite, Sendeleistung und Roaming</dt>
              <dd>{data.advice.length === 0 ? 'Keine' : `${plural(data.advice.length, 'Hinweis', 'Hinweise')} für eine Fachperson`}</dd></div>
              {roamLine(data) !== null && (
                <div><dt>Wechsel zwischen den Routern (Roaming)</dt>
                <dd>{roamLine(data)}</dd></div>
              )}
              <div><dt>WLANs der Nachbarn</dt>
              <dd>{neighbourLine(data)}</dd></div>
            </dl>
          )}
          {data.status === 'off' && <p className="simple-note tune-note">{RF_OFF_TEXT}</p>}
          <p className="simple-note tune-note">
            {autoText(data)} Einzelheiten und Begründungen stehen in der Ansicht „Experte“ unter Enterprise, „WLAN-Abstimmung“.
          </p>
        </>
      )}
    </section>
  );
}
