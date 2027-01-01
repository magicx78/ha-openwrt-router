/**
 * VacationCard — one tap before the journey, one after. Before it starts the
 * card says in plain words what changes and what keeps running. What has to
 * stay on is decided by the backend (vacation_views.py), never here.
 */

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useFreshLoad } from '../brand/useLatestRead';
import { serverText } from '../utils/serverText';
import { vacationErrorText, type VacationAdminData, type VacationApi, type VacationData, type VacationStart } from './vacationApi';
import { accessHint, changes, clock, networkWhy, newsText, portWhy, problemOf, samePort, startChoice, stays, summaryLines, vacationHead } from './vacationModel';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;

const toggled = <T,>(list: T[], item: T, on: boolean, same: (a: T, b: T) => boolean = (a, b) => a === b): T[] =>
  (on ? [...list, item] : list.filter(x => !same(x, item)));

function TestMessage({ api, notify }: { api: VacationApi; notify: string[] }) {
  const [state, setState] = useState<'' | 'busy' | 'ok' | 'bad'>('');
  useEffect(() => setState(''), [notify]);
  const send = () => {
    setState('busy');
    api.test(notify).then(r => setState(r.ok ? 'ok' : 'bad'), () => setState('bad'));
  };
  return (
    <>
      <button type="button" className="simple-link" disabled={notify.length === 0 || state === 'busy'} onClick={send}>Probe-Nachricht senden</button>
      <div className="simple-note" role="status">
        {state === 'ok' && 'Abgeschickt. Kommt sie auf deinem Handy an?'}
        {state === 'bad' && 'Die Nachricht ging nicht raus. Prüfe die Home-Assistant-App auf dem Handy.'}
      </div>
    </>
  );
}

function Choice({ data, api, s, busy, change }: {
  data: VacationAdminData; api: VacationApi; s: VacationStart; busy: boolean; change: (part: Partial<VacationStart>) => void;
}) {
  const free = data.networks.filter(n => n.blocked === null);
  const fixed = data.networks.filter(n => n.blocked !== null);
  const ports = data.ports.filter(p => p.blocked === null);
  const fixedPorts = data.ports.filter(p => p.blocked !== null);
  return (
    <>
      <fieldset disabled={busy}>
        <legend>Welche WLANs sollen aus sein?</legend>
        {free.map(n => (
          <div key={n.ssid}>
            <label>
              <input type="checkbox" checked={s.networks.includes(n.ssid)} onChange={e => change({ networks: toggled(s.networks, n.ssid, e.target.checked) })} />
              <span>{n.ssid}{n.guest && <span className="vacation-tag"> Gäste-WLAN</span>}</span>
            </label>
            {n.not_switchable.length > 0 && s.networks.includes(n.ssid) && (
              <div className="simple-note vacation-sub">Bleibt hier an, weil der Router das Schalten nicht erlaubt: {n.not_switchable.join(', ')}</div>
            )}
          </div>
        ))}
        {free.length === 0 && <div className="simple-note">Alle WLANs werden gebraucht und bleiben an.</div>}
        {fixed.length > 0 && (
          <details className="simple-help">
            <summary>{fixed.length === 1 ? '1 WLAN bleibt immer an' : `${fixed.length} WLANs bleiben immer an`}</summary>
            <ul className="vacation-list">{fixed.map(n => <li key={n.ssid}><strong>{n.ssid}</strong>: {networkWhy(n)}</li>)}</ul>
            <p>Stimmt das bei einem Gerät nicht, ändere unter „Geräte“ seine Art.</p>
          </details>
        )}
        <div className="simple-note">Geprüft werden nur Geräte, die gerade verbunden sind. Hängt an einem WLAN ein Melder, der nur selten sendet, lass es an.</div>
      </fieldset>
      {data.ports.length > 0 && (
        <fieldset disabled={busy}>
          <legend>Welche Portfreigaben sollen zu sein?</legend>
          <div className="simple-note">Schließe nur, was du unterwegs nicht brauchst.</div>
          {ports.map(p => (
            <label key={`${p.entry_id}/${p.key}`}>
              <input
                type="checkbox" checked={s.ports.some(c => samePort(c, p))}
                onChange={e => change({ ports: toggled(s.ports, { entry_id: p.entry_id, key: p.key }, e.target.checked, samePort) })}
              />
              <span>{p.name}<span className="vacation-tag"> {p.router}</span></span>
            </label>
          ))}
          {fixedPorts.length > 0 && (
            <details className="simple-help">
              <summary>{fixedPorts.length === 1 ? '1 Freigabe bleibt offen' : `${fixedPorts.length} Freigaben bleiben offen`}</summary>
              <ul className="vacation-list">{fixedPorts.map(p => <li key={`${p.entry_id}/${p.key}`}><strong>{p.name}</strong>: {portWhy(p)}</li>)}</ul>
            </details>
          )}
        </fieldset>
      )}
      <fieldset disabled={busy}>
        <legend>Wohin sollen wichtige Nachrichten?</legend>
        {data.targets.map(t => (
          <label key={t.id}>
            <input type="checkbox" checked={s.notify.includes(t.id)} onChange={e => change({ notify: toggled(s.notify, t.id, e.target.checked) })} />
            <span>{t.name}</span>
          </label>
        ))}
        {data.targets.length === 0
          ? <div className="simple-note">Kein Handy gefunden. Installiere dort die Home-Assistant-App und melde dich an, dann erscheint es hier.</div>
          : <TestMessage api={api} notify={s.notify} />}
      </fieldset>
    </>
  );
}

export function VacationForm({ data, api, busy, full, error = null, onStart, onCancel }: {
  data: VacationAdminData; api: VacationApi; busy: boolean;
  /** Open with every choice; else only the return and the preview. */
  full: boolean;
  /** Why the last try failed; next to the button, the form is long. */
  error?: string | null;
  onStart: (s: VacationStart) => void; onCancel: () => void;
}) {
  const [s, setS] = useState<VacationStart>(() => startChoice(data));
  const [all, setAll] = useState(full);
  const change = (part: Partial<VacationStart>) => setS(old => ({ ...old, ...part }));
  const problem = problemOf(data, s);
  const access = accessHint(data);
  return (
    <div className="vacation-form">
      {all && <Choice data={data} api={api} s={s} busy={busy} change={change} />}
      <fieldset disabled={busy}>
        <legend>Wann bist du zurück?</legend>
        <label>
          <input type="radio" name="vacation-until" checked={s.until === null} onChange={() => change({ until: null })} />
          Bis ich ihn beende
        </label>
        <label>
          <input type="radio" name="vacation-until" checked={s.until !== null} onChange={() => change({ until: '' })} />
          Er endet von selbst
        </label>
        {s.until !== null && (
          <label className="vacation-sub">Rückkehr am <input type="datetime-local" required value={s.until} onChange={e => change({ until: e.target.value })} /></label>
        )}
      </fieldset>
      <div className="vacation-preview">
        <h3>Das ändert sich</h3>
        <ul className="vacation-list">{changes(data, s).map(t => <li key={t}>{t}</li>)}</ul>
        <h3>Das läuft weiter</h3>
        <ul className="vacation-list">{stays(data, s).map(t => <li key={t}>{t}</li>)}</ul>
        <div className={access.tone === 'warn' ? 'vacation-warning' : 'simple-note'}>{access.text}</div>
      </div>
      {problem && <div className="simple-note" role="status">{problem}</div>}
      {error && <div className="guest-error" role="alert">{error}</div>}
      <div className="vacation-buttons">
        <button type="button" className="simple-link btn-go" disabled={busy || !!problem} onClick={() => onStart(s)}>
          {data.active ? 'Speichern' : 'Urlaub starten'}
        </button>
        {!all && <button type="button" className="simple-link" disabled={busy} onClick={() => setAll(true)}>Auswahl ändern</button>}
        <button type="button" className="simple-link" disabled={busy} onClick={onCancel}>Abbrechen</button>
      </div>
    </div>
  );
}

function News({ data }: { data: VacationAdminData }) {
  if (data.news.length === 0) return data.active ? <div className="simple-note">Bisher ist nichts Wichtiges passiert.</div> : null;
  return (
    <ul className="vacation-news">
      {data.news.map((n, i) => (
        <li key={`${n.at}-${i}`}>
          <time>{clock(n.at)}</time>
          <span>{n.kind === 'security' && typeof n.data.title === 'string' ? newsText({ ...n, data: { title: serverText(n.data.title) } }) : newsText(n)}{!n.sent && ' (Nachricht wartet noch)'}</span>
        </li>
      ))}
    </ul>
  );
}

export function VacationCard({ api, refreshKey, initial = null }: { api: VacationApi; refreshKey?: string; initial?: VacationData | null }) {
  const [data, setData] = useState<VacationData | null>(initial);
  const [edit, setEdit] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const alive = useRef(true);
  const working = useRef(false);

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);
  // Without an answer there is simply no card; the rest of the page works on.
  // One request at a time, the newest answer stays; a tap outdates an open one (brand/latestRead.ts).
  const load = useMemo(() => () => api.load(), [api]);
  const hold = useFreshLoad(load, refreshKey ?? '', d => { if (alive.current) setData(d); });

  const run = useCallback(async (work: () => Promise<VacationData>) => {
    if (working.current) return;
    working.current = true;
    const release = hold();
    setBusy(true);
    setError(null);
    try {
      const next = await work();
      if (alive.current) { setData(next); setEdit(false); }
    } catch (err) {
      if (alive.current) setError(vacationErrorText(err));
      const fresh = await api.load().catch(() => null);
      if (alive.current && fresh) setData(fresh);
    } finally {
      working.current = false;
      release();
      if (alive.current) setBusy(false);
    }
  }, [api, hold]);

  if (!data) return null;
  const head = vacationHead(data);
  if (!data.can_manage && !head) return null;
  const admin = data.can_manage ? data : null;
  const off = admin && data.active ? [...admin.off.networks, ...admin.off.ports] : [];
  return (
    <section className="simple-card vacation">
      <h2 className="view-title">Urlaubsmodus</h2>
      {head && (!edit || data.active) && (
        <div className={`vacation-head simple-tone--${head.tone}`}>
          <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
          <div>
            <div className="simple-problem__title">{head.title}</div>
            <div className="simple-problem__names">{head.sub}</div>
          </div>
        </div>
      )}
      {!head && !edit && (
        <div className="simple-note">
          Ein Tipp vor der Reise: Nicht gebrauchte WLANs gehen aus, und du bekommst nur Wichtiges gemeldet. Kameras, Melder, Home Assistant und dein Fernzugriff laufen weiter. Danach ist alles wieder wie vorher.
        </div>
      )}
      {error && !(admin && edit) && <div className="guest-error" role="alert">{error}</div>}
      {admin && !edit && (
        <>
          {off.length > 0 && <div className="simple-note">Gerade aus: {off.join(', ')}</div>}
          {!data.active && admin.last && <ul className="vacation-list">{summaryLines(admin.last).map(t => <li key={t}>{t}</li>)}</ul>}
          {(data.active || admin.last) && <News data={admin} />}
          <div className="vacation-buttons">
            {data.active
              ? <button type="button" className="simple-link btn-go" disabled={busy} onClick={() => void run(api.stop)}>Wir sind wieder da</button>
              : admin.last && <button type="button" className="simple-link" disabled={busy} onClick={() => void run(api.dismiss)}>Gelesen</button>}
            <button type="button" className={!data.active ? 'simple-link btn-go' : 'simple-link'} disabled={busy} onClick={() => { setError(null); setEdit(true); }}>
              {data.active ? 'Ändern' : 'Urlaub vorbereiten'}
            </button>
          </div>
        </>
      )}
      {admin && edit && (
        <VacationForm
          data={admin} api={api} busy={busy} full={!admin.set_up || data.active} error={error}
          onStart={s => void run(() => api.start(s))} onCancel={() => { setError(null); setEdit(false); }}
        />
      )}
      {admin && (
        <details className="simple-help">
          <summary>Gut zu wissen</summary>
          <p>War Home Assistant oder ein Router bei der Rückkehr aus, wird alles nachgeholt, sobald beide wieder laufen. Was schon vorher aus war, bleibt aus.</p>
          <p>Schaltest du unterwegs ein WLAN oder eine Freigabe von Hand ein, bleibt das so.</p>
          <p>Fällt zu Hause das Internet aus, kommt die Nachricht erst, wenn es wieder geht. Fällt der Strom aus, kommt gar keine Nachricht.</p>
          <p>Nach dem ersten Urlaub gibt es für Automationen einen Schalter „Urlaubsmodus im Netzwerk“.</p>
        </details>
      )}
    </section>
  );
}
