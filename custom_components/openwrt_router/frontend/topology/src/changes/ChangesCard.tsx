/**
 * ChangesCard — everything that was changed on the network through Home
 * Assistant, newest first, each with a button that takes it back. "Einfach"
 * shows the last ones in plain words, "Experte" adds the routine changes, a
 * filter and the technical values. What can go back is decided by the
 * backend (change_log.py), never here.
 */

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useFreshLoad } from '../brand/useLatestRead';
import { changeErrorCode, changeErrorText, type ChangeApi, type ChangeRow } from './changeApi';
import { beforeText, changeTitle, clock, dayText, isRoutine, simpleRows, statusText, undoQuestion, whereText, whoText } from './changeText';

const FIRST_ROWS = 5;

/** The change that a tap would take back: the row itself, or its way back. */
interface Ask { row: string; target: ChangeRow }

function Technical({ row }: { row: ChangeRow }) {
  const facts: Array<[string, string]> = [
    ['Aktion', row.action],
    ['Vorher', JSON.stringify(row.before)],
    ['Nachher', JSON.stringify(row.after)],
    ['Kennung', row.refs.join(', ')],
    ['Zeit', new Date(row.ts * 1000).toLocaleString('de-DE')],
  ];
  return (
    <details className="change-tech">
      <summary>Technische Angaben</summary>
      <dl className="simple-facts">
        {facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
      </dl>
    </details>
  );
}

interface RowProps {
  row: ChangeRow;
  expert: boolean;
  /** False for a way back: its buttons are at the change it took back. */
  buttons?: boolean;
  /** The change behind "Doch wieder so", when there is one. */
  redo: ChangeRow | null;
  asking: Ask | null;
  busy: boolean;
  /** Why the last tap on this row did nothing. */
  problem?: string | null;
  onTap: (row: string, target: ChangeRow, confirmed: boolean) => void;
  onCancel: () => void;
}

export function ChangeItem({ row, expert, buttons = true, redo, asking, busy, problem = null, onTap, onCancel }: RowProps) {
  const title = changeTitle(row);
  const before = beforeText(row);
  const status = statusText(row);
  const mine = asking?.row === row.id ? asking : null;
  return (
    <li className="change-row">
      <div className="change-text">
        <div className="change-title">{title}</div>
        <div className="change-sub">
          {clock(row.ts)} Uhr, {whoText(row)}{whereText(row) && ` · ${whereText(row)}`}
        </div>
        {before && <div className="change-sub">Vorher: {before}</div>}
        {row.undo_of !== null && <div className="change-sub">Hat eine frühere Änderung zurückgenommen</div>}
        {!row.ok && row.status !== 'back' && <div className="change-sub">Der Router hat es nicht bestätigt</div>}
        {status && <div className="change-status">{status}</div>}
        {problem && <div className="guest-error" role="alert">{problem}</div>}
        {expert && <Technical row={row} />}
      </div>
      {buttons && !mine && row.status === 'undoable' && (
        <button type="button" className="simple-link" disabled={busy} aria-label={`Rückgängig: ${title}`} onClick={() => onTap(row.id, row, false)}>Rückgängig</button>
      )}
      {buttons && !mine && redo && (
        <button type="button" className="simple-link" disabled={busy} aria-label={`Doch wieder so: ${title}`} onClick={() => onTap(row.id, redo, false)}>Doch wieder so</button>
      )}
      {mine && (
        <div className="change-ask" role="group" aria-label="Wirklich zurücknehmen?">
          <p>{undoQuestion(mine.target)}</p>
          <button type="button" className="simple-link btn-go" disabled={busy} autoFocus onClick={() => onTap(row.id, mine.target, true)}>{busy ? 'Einen Moment …' : 'Ja, machen'}</button>
          <button type="button" className="simple-link" disabled={busy} onClick={onCancel}>Abbrechen</button>
        </div>
      )}
    </li>
  );
}

export function ChangesCard({ api, expert = false, refreshKey, initial = null, now = Date.now }: {
  api: ChangeApi;
  expert?: boolean;
  refreshKey?: string;
  initial?: ChangeRow[] | null;
  now?: () => number;
}) {
  const [rows, setRows] = useState<ChangeRow[] | null>(initial);
  const [asking, setAsking] = useState<Ask | null>(null);
  const [busy, setBusy] = useState(false);
  const [all, setAll] = useState(false);
  const [routine, setRoutine] = useState(false);
  const [router, setRouter] = useState('');
  const [message, setMessage] = useState<{ text: string; row: string | null } | null>(null);
  const alive = useRef(true);
  const working = useRef(false);

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);
  // Without an answer (no administrator, older backend) there is no card.
  // One request at a time, the newest answer stays; a tap outdates an open one (brand/latestRead.ts).
  const [tick, setTick] = useState(0);
  const load = useMemo(() => () => api.load(), [api]);
  const hold = useFreshLoad(load, `${refreshKey ?? ''}|${tick}`, r => { if (alive.current) setRows(r); });
  useEffect(() => {
    const timer = setInterval(() => setTick(t => t + 1), 60_000);
    return () => clearInterval(timer);
  }, []);

  const tap = useCallback(async (row: string, target: ChangeRow, confirmed: boolean) => {
    if (working.current) return;
    setMessage(null);
    if (target.confirm && !confirmed) { setAsking({ row, target }); return; }
    working.current = true;
    const release = hold();
    setBusy(true);
    try {
      const next = await api.undo(target.id, confirmed);
      if (alive.current) { setRows(next); setAsking(null); setMessage({ text: 'Erledigt. Es gilt wieder der Stand von vorher.', row: null }); }
    } catch (err) {
      const code = changeErrorCode(err);
      const fresh = await api.load().catch(() => null);
      if (!alive.current) return;
      if (fresh) setRows(fresh);
      if (code === 'confirm_required') setAsking({ row, target });
      else {
        // a tunnel in use is switched off by the second tap: leave the button
        if (code !== 'tunnel_in_use' && code !== 'vpn_access_in_use') setAsking(null);
        setMessage({ text: changeErrorText(err), row });
      }
    } finally {
      working.current = false;
      release();
      if (alive.current) setBusy(false);
    }
  }, [api, hold]);

  if (!rows) return null;
  const byId = new Map(rows.map(r => [r.id, r]));
  const routers = [...new Set(rows.flatMap(r => r.routers))].sort();
  const hasRoutine = rows.some(isRoutine);
  const fitting = expert
    ? rows.filter(r => (routine || !isRoutine(r)) && (!router || r.routers.includes(router)))
    : simpleRows(rows);
  const shown = all || expert ? fitting : fitting.slice(0, FIRST_ROWS);
  const days: Array<[string, ChangeRow[]]> = [];
  for (const r of shown) {
    const day = dayText(r.ts, now());
    if (days[days.length - 1]?.[0] === day) days[days.length - 1][1].push(r);
    else days.push([day, [r]]);
  }
  return (
    <section className="simple-card changes">
      <h2 className="view-title">Änderungen</h2>
      {expert && (hasRoutine || routers.length > 1) && (
        <div className="change-filter">
          {routers.length > 1 && (
            <label>Router{' '}
              <select value={router} onChange={e => setRouter(e.target.value)}>
                <option value="">Alle Router</option>
                {routers.map(n => <option key={n} value={n}>{n}</option>)}
              </select>
            </label>
          )}
          {hasRoutine && (
            <label><input type="checkbox" checked={routine} onChange={e => setRoutine(e.target.checked)} /> Auch Nachtruhe und automatische Kanalwahl zeigen</label>
          )}
        </div>
      )}
      <div role="status">
        {message && message.row === null && <div className="change-done">{message.text}</div>}
      </div>
      {fitting.length === 0 && (
        <div className="simple-note">Noch keine Änderungen. Sobald du hier etwas am Netz umstellst, steht es in dieser Liste und lässt sich mit einem Tipp zurücknehmen.</div>
      )}
      {days.map(([day, list]) => (
        <div key={day}>
          <h3 className="change-day">{day}</h3>
          <ul className="simple-list">
            {list.map(r => (
              <ChangeItem
                key={r.id} row={r} expert={expert} asking={asking} busy={busy}
                buttons={r.undo_of === null || !byId.has(r.undo_of)}
                problem={message?.row === r.id ? message.text : null}
                redo={r.redo ? byId.get(r.redo) ?? null : null}
                onTap={(id, target, sure) => void tap(id, target, sure)} onCancel={() => setAsking(null)}
              />
            ))}
          </ul>
        </div>
      ))}
      {!expert && fitting.length > FIRST_ROWS && (
        <button type="button" className="simple-link" aria-expanded={all} onClick={() => setAll(a => !a)}>
          {all ? 'Weniger anzeigen' : `Alle ${fitting.length} Änderungen anzeigen`}
        </button>
      )}
      <details className="simple-help">
        <summary>Gut zu wissen</summary>
        <p>Hier steht, was über Home Assistant geändert wurde: von dir, von Automationen oder von selbst. Was jemand direkt am Router einstellt, steht nicht hier, sondern in „Experte“ unter „Konfiguration“.</p>
        <p>Passwörter und Schlüssel werden nie gespeichert. Deshalb lassen sich Änderungen daran nicht zurücknehmen.</p>
        <p>Die Liste reicht höchstens ein halbes Jahr zurück.</p>
      </details>
    </section>
  );
}
