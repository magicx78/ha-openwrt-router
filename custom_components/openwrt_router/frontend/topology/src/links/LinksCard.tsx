/** LinksCard — view "Einfach": where is it stuck between the routers, and what can one do? */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { TopologyFetchError } from '../api';
import type { ReadTurn } from '../brand/latestRead';
import { useReadOrder } from '../brand/useLatestRead';
import { everyText, linkView, linksError, linksHead, routerName, sortedLinks, type LinksApi, type LinksData } from './linksModel';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;
const REFRESH_MS = 60_000;

function useLinks(api: LinksApi, initial: LinksData | null) {
  const [data, setData] = useState<LinksData | null>(initial);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const alive = useRef(true);
  // an answer asked before a change must not undo it
  const order = useReadOrder();

  const run = useCallback(async (work: () => Promise<unknown>) => {
    let turn: ReadTurn | null = null;
    try {
      await work();
      turn = order.ask();
      const next = await api.load();
      if (!alive.current || !turn.take()) return;
      setData(next);
      setError(null);
      setStatus(null);
    } catch (err) {
      if (!alive.current || turn?.overtaken()) return;
      const code = err instanceof TopologyFetchError ? err.status : null;
      setStatus(code);
      setError(linksError(code));
    }
  }, [api, order]);

  useEffect(() => {
    alive.current = true;
    const load = () => void run(() => Promise.resolve());
    load();
    const timer = setInterval(load, REFRESH_MS);
    return () => { alive.current = false; clearInterval(timer); };
  }, [run]);

  const switchTests = useCallback(async (on: boolean) => {
    setBusy(true);
    await run(() => api.switchTests(on).finally(() => order.written()));
    if (alive.current) setBusy(false);
  }, [api, run, order]);

  return { data, error, status, busy, switchTests };
}

export function LinksCard({ api, initial = null }: { api: LinksApi; initial?: LinksData | null }) {
  const { data, error, status, busy, switchTests } = useLinks(api, initial);
  // Not for this user, not there, or off and not theirs to switch: no card.
  if (data === null && status !== null && [403, 404, 410, 503].includes(status)) return null;
  if (data !== null && !data.router_tests && !data.can_change) return null;
  const head = data && linksHead(data.routers);
  return (
    <section className="simple-card links">
      <h2>Verbindung der Router</h2>
      {data === null && <div className="simple-note" role="status">{error ?? 'Wird geladen …'}</div>}
      {data !== null && error !== null && <div className="simple-note" role="status">{error}</div>}
      {data && !data.router_tests && (
        <>
          <p className="links-text">
            Jeder Router kann selbst prüfen, ob sein Weg ins Internet gut ist. Dann siehst du hier, wo es klemmt und was du tun kannst.
          </p>
          <p className="simple-note">
            Geprüft wird {everyText(data.interval_s)} mit {data.packets_per_test / 2} winzigen Anfragen je Router. Das bremst nichts, und auf den Routern
            wird nichts verändert. Du kannst es jederzeit wieder ausschalten.
          </p>
          <button type="button" className="simple-link btn-go" disabled={busy} onClick={() => void switchTests(true)}>
            {busy ? 'Wird eingeschaltet …' : 'Prüfung einschalten'}
          </button>
        </>
      )}
      {data && data.router_tests && head && (
        <>
          <div className={`links-head simple-tone--${head.tone}`} role="status">
            <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
            <span className="simple-problem__title">{head.title}</span>
          </div>
          {data.routers.length === 0 && <div className="simple-note">In ein bis zwei Minuten stehen hier die ersten Router.</div>}
          <ul className="simple-list">
            {sortedLinks(data.routers).map(r => {
              const view = linkView(r);
              return (
                <li key={r.router_id} className={`simple-problem simple-tone--${view.tone}`}>
                  <span className="simple-sign" aria-hidden="true">{SIGN[view.tone]}</span>
                  <div>
                    <div className="simple-problem__title">{routerName(r)}</div>
                    <div className="links-text">{view.text}</div>
                    {view.advice && <div className="simple-problem__advice"><strong>Was du tun kannst:</strong> {view.advice}</div>}
                  </div>
                </li>
              );
            })}
          </ul>
          <p className="simple-note">
            Jeder Router prüft {everyText(data.interval_s)}. Die Messwerte stehen in der Ansicht „Experte“ unter Enterprise, „Netzwerkdiagnose“.
          </p>
          {data.can_change && (
            <button type="button" className="simple-link" disabled={busy} onClick={() => void switchTests(false)}>
              {busy ? 'Wird ausgeschaltet …' : 'Prüfung ausschalten'}
            </button>
          )}
        </>
      )}
    </section>
  );
}
