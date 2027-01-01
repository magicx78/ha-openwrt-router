/**
 * NightRestCard — chosen Wi-Fi networks go off at night and on in the
 * morning. Everyone sees the state, administrators set it up. What the
 * routers do is decided by the backend (night_engine.py), never here.
 */

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useFreshLoad } from '../brand/useLatestRead';
import { nightErrorText, type NightApi, type NightData, type NightSettings } from './nightApi';
import { blockedText, DAYS, needsConfirm, nightHead, nightWarnings, problemOf, startSettings } from './nightModel';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;

const toggled = <T,>(list: T[], item: T, on: boolean): T[] => (on ? [...list, item] : list.filter(x => x !== item));

export function NightForm({ data, busy, onSave, onCancel }: {
  data: NightData;
  busy: boolean;
  onSave: (settings: NightSettings, confirmed: boolean) => void;
  onCancel: () => void;
}) {
  const [s, setS] = useState<NightSettings>(() => startSettings(data));
  const [sure, setSure] = useState(false);
  const change = (part: Partial<NightSettings>) => { setS(old => ({ ...old, ...part })); setSure(false); };
  const problem = problemOf(s);
  const ask = needsConfirm(data, s);
  return (
    <div className="night-form">
      <fieldset disabled={busy}>
        <legend>Welche WLANs sollen nachts aus sein?</legend>
        {data.networks.map(n => {
          const blocked = blockedText(n);
          const chosen = s.networks.includes(n.ssid);
          return (
            <div key={n.ssid} className="night-network">
              <label>
                <input type="checkbox" checked={chosen} disabled={!!blocked && !chosen} onChange={e => change({ networks: toggled(s.networks, n.ssid, e.target.checked) })} />
                <span>
                  {n.ssid}
                  {n.guest && <span className="night-tag"> Gäste-WLAN</span>}
                </span>
              </label>
              {blocked && <div className="simple-note">{blocked}</div>}
              {chosen && nightWarnings(n).map(w => <div key={w} className="night-warning">{w}</div>)}
              {chosen && (n.not_switchable?.length ?? 0) > 0 && (
                <div className="simple-note">Bleibt hier an, weil der Router das Schalten nicht erlaubt: {n.not_switchable?.join(', ')}</div>
              )}
            </div>
          );
        })}
        <div className="simple-note">Geprüft werden nur Geräte, die gerade verbunden sind. Melder, die nur kurz senden, können hier fehlen.</div>
      </fieldset>
      <fieldset disabled={busy} className="night-times">
        <legend>Wann?</legend>
        <label>Aus um <input type="time" required value={s.start} onChange={e => change({ start: e.target.value })} /></label>
        <label>Wieder an um <input type="time" required value={s.end} onChange={e => change({ end: e.target.value })} /></label>
      </fieldset>
      <fieldset disabled={busy} className="night-days">
        <legend>In welchen Nächten? Es zählt der Tag, an dem die Nacht beginnt.</legend>
        {DAYS.map(([short, long], i) => (
          <label key={short} title={long}>
            <input type="checkbox" aria-label={long} checked={s.days.includes(i)} onChange={e => change({ days: toggled(s.days, i, e.target.checked).sort((a, b) => a - b) })} />
            <span aria-hidden="true">{short}</span>
          </label>
        ))}
      </fieldset>
      {ask && (
        <label className="night-sure">
          <input type="checkbox" checked={sure} disabled={busy} onChange={e => setSure(e.target.checked)} />
          Ich weiß, dass diese Geräte nachts nicht verbunden sind
        </label>
      )}
      {problem && <div className="simple-note" role="status">{problem}</div>}
      <div className="night-buttons">
        <button type="button" className="simple-link btn-go" disabled={busy || !!problem || (ask && !sure)} onClick={() => onSave(s, ask && sure)}>
          {data.enabled ? 'Speichern' : 'Nachtruhe einschalten'}
        </button>
        <button type="button" className="simple-link" disabled={busy} onClick={onCancel}>Abbrechen</button>
      </div>
    </div>
  );
}

export function NightRestCard({ api, refreshKey, initial = null, always = false }: {
  api: NightApi; refreshKey?: string; initial?: NightData | null;
  /** The tab stays: without a night rest it says so, instead of an empty page. */
  always?: boolean;
}) {
  const [data, setData] = useState<NightData | null>(initial);
  const [edit, setEdit] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const alive = useRef(true);
  const working = useRef(false);

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);
  // Without an answer there is simply no card; the rest of the page works on.
  // One request at a time, the newest answer stays; a tap outdates an open one (brand/latestRead.ts).
  const load = useMemo(() => () => api.load(), [api]);
  const hold = useFreshLoad(load, refreshKey ?? '', d => { if (alive.current) setData(d); }, () => { if (alive.current) setFailed(true); });

  const run = useCallback(async (work: () => Promise<NightData>) => {
    if (working.current) return;
    working.current = true;
    const release = hold();
    setBusy(true);
    setError(null);
    try {
      const next = await work();
      if (alive.current) { setData(next); setEdit(false); }
    } catch (err) {
      if (alive.current) setError(nightErrorText(err));
      // the answer may be about devices that joined meanwhile: show them
      const fresh = await api.load().catch(() => null);
      if (alive.current && fresh) setData(fresh);
    } finally {
      working.current = false;
      release();
      if (alive.current) setBusy(false);
    }
  }, [api, hold]);

  if (!data) {
    return always && failed
      ? <section className="simple-card night-rest"><h2 className="view-title">WLAN-Nachtruhe</h2><div className="simple-note" role="status">Die Nachtruhe konnte gerade nicht geladen werden.</div></section>
      : null;
  }
  const head = nightHead(data);
  if (!data.can_manage && !head && !always) return null;
  const stored: NightSettings = {
    enabled: data.enabled, start: data.start, end: data.end, days: data.days,
    networks: data.networks.filter(n => n.selected).map(n => n.ssid),
  };
  return (
    <section className="simple-card night-rest">
      <h2 className="view-title">WLAN-Nachtruhe</h2>
      {head && (
        <div className={`night-head simple-tone--${head.tone}`}>
          <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
          <div>
            <div className="simple-problem__title">{head.title}</div>
            <div className="simple-problem__names">{head.sub}</div>
          </div>
        </div>
      )}
      {!head && <div className="simple-note">Ausgewählte WLANs gehen nachts aus und morgens von selbst wieder an, zum Beispiel das Gäste-WLAN.</div>}
      {!head && !data.can_manage && <div className="simple-note">Es ist keine Nachtruhe eingerichtet. Einrichten kann sie nur ein Administrator.</div>}
      {error && <div className="guest-error" role="alert">{error}</div>}
      {data.can_manage && !edit && (
        <div className="night-buttons">
          {data.until !== null && (
            <button type="button" className="simple-link" disabled={busy} onClick={() => void run(() => api.skip(!data.skipped))}>
              {data.skipped ? 'Nachtruhe doch jetzt beginnen' : 'WLAN jetzt einschalten, nur für diese Nacht'}
            </button>
          )}
          <button type="button" className={!data.enabled ? 'simple-link btn-go' : 'simple-link'} disabled={busy} onClick={() => { setError(null); setEdit(true); }}>
            {data.enabled ? 'Ändern' : 'Einrichten'}
          </button>
          {data.enabled && (
            <button type="button" className="simple-link" disabled={busy} onClick={() => void run(() => api.save({ ...stored, enabled: false }, false))}>Nachtruhe ausschalten</button>
          )}
        </div>
      )}
      {data.can_manage && edit && (
        <NightForm data={data} busy={busy} onSave={(s, sure) => void run(() => api.save(s, sure))} onCancel={() => { setError(null); setEdit(false); }} />
      )}
      <details className="simple-help">
        <summary>Gut zu wissen</summary>
        <p>Ein WLAN, das du selbst ausgeschaltet hast, bleibt morgens aus. Schaltest du nachts eines ein, bleibt es an.</p>
        <p>War Home Assistant oder ein Router am Morgen aus, geht das WLAN an, sobald beide wieder laufen. Solange Home Assistant aus ist, bleibt es aus.</p>
        <p>Geräte in diesen WLANs sind nachts offline. Automationen, die Handys im WLAN als „zu Hause“ erkennen, sehen sie dann als abwesend.</p>
      </details>
    </section>
  );
}
