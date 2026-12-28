/** HealCard — Self-Healing in the view "Einfach": one choice, plain words. */

import React, { useState } from 'react';
import type { Neighbour } from '../enterprise/selfhealing/shTypes';
import type { Automation, HealApi } from './healApi';
import { choiceTitle, dryRunLine, headline, lockNote, mayChoose, nameOf, reasonLine, repairLine, routerOpen } from './healModel';
import { ChoicePicker } from './HealParts';
import { useHeal, useRepair } from './useHeal';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;
const REPAIRS = 3;
const when = (ts: number): string =>
  new Date(ts * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });

/** The question before a repair: what happens, and the confirmations the server needs. */
function Question({ router, neighbours, sending, onYes, onNo }: {
  router: string; neighbours: Neighbour[] | null; sending: boolean; onYes: (ack: boolean, tokens: string[]) => void; onNo: () => void;
}) {
  const [ack, setAck] = useState(false);
  const [ticked, setTicked] = useState<string[]>([]);
  const ready = ack && neighbours !== null && neighbours.every(n => ticked.includes(n.token));
  return (
    <div className="heal-consent" role="group" aria-label="Reparatur bestätigen">
      <p>Auf <strong>{router}</strong> wird der Dienst für Namen und Adressen (dnsmasq) neu gestartet. Das dauert wenige Sekunden. Das WLAN bleibt dabei an.</p>
      <label className="heal-check">
        <input type="checkbox" checked={ack} disabled={sending} onChange={e => setAck(e.target.checked)} />
        <span>Niemand hat an den DNS- oder DHCP-Einstellungen dieses Routers etwas geändert, das noch nicht aktiv ist.</span>
      </label>
      {neighbours === null && <p className="heal-warn">Es ist nicht lesbar, ob andere Router betroffen sind. Reparieren geht so nicht.</p>}
      {neighbours?.map(n => (
        <label key={n.token} className="heal-check">
          <input type="checkbox" checked={ticked.includes(n.token)} disabled={sending}
            onChange={e => setTicked(t => (e.target.checked ? [...t, n.token] : t.filter(x => x !== n.token)))} />
          <span>{n.name ?? `Router ${n.token.slice(0, 6)}`} braucht diesen Router nicht. (Von ihm gibt es gerade keine sicheren Daten.)</span>
        </label>
      ))}
      <div className="heal-buttons">
        <button type="button" className="simple-link btn-go" disabled={!ready || sending} aria-busy={sending || undefined}
          onClick={() => onYes(ack, ticked)}>{sending ? 'Wird gesendet …' : 'Ja, jetzt reparieren'}</button>
        <button type="button" className="simple-link" disabled={sending} onClick={onNo}>Nein, abbrechen</button>
      </div>
    </div>
  );
}

function Faults({ data, api, reload }: { data: Automation; api: HealApi; reload: () => void }) {
  const { state, start, approve, close } = useRepair(api, reload);
  const [active, setActive] = useState<string | null>(null);
  const waiting = (data.repairs ?? []).filter(r => r.state === 'waiting_approval');
  const items = [
    ...waiting.map(r => ({ id: r.action_id, router: r.router_id, name: nameOf(r.name), text: 'Geprüft und bereit.', waiting: true })),
    ...(data.faults ?? []).map(f => ({
      id: f.action_id, router: f.router_id, name: nameOf(f.name), waiting: false,
      text: f.reasons.length > 0 ? reasonLine(f.reasons[0]) : 'Diese Störung gilt als einfach zu reparieren.',
    })),
  ];
  const can = (router: string) => mayChoose(data)
    && data.routers?.some(r => r.router_id === router && routerOpen(data, r) && r.effective !== 'watch') === true;
  if (items.length === 0 && state.step === 'idle') return null;
  return (
    <div className="heal-faults">
      <ul className="simple-list">
        {items.map(i => (
          <li key={i.id} className="simple-problem simple-tone--warn">
            <span className="simple-sign" aria-hidden="true">!</span>
            <div>
              <div className="simple-problem__title">{i.name}: Dienst für Namen und Adressen steht</div>
              <div className="simple-problem__names">{i.text}</div>
              {can(i.router) && (state.step === 'idle' || state.step === 'message') && (
                <button type="button" className="simple-link btn-go" onClick={() => { setActive(i.name); void start(i.id, i.waiting); }}>
                  {i.waiting ? 'Ansehen und entscheiden' : 'Prüfen und reparieren'}
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>
      <div role="status" aria-live="polite">
        {state.step === 'checking' && <p className="simple-note">{active} wird geprüft. Dabei ändert sich nichts am Router …</p>}
        {state.step === 'message' && <p className="simple-note">{state.message}</p>}
      </div>
      {(state.step === 'question' || state.step === 'sending') && state.detail && (
        <Question router={active ?? nameOf(null)} neighbours={state.detail.neighboursToConfirm ?? null}
          sending={state.step === 'sending'} onYes={(ack, tokens) => void approve(ack, tokens)} onNo={close} />
      )}
    </div>
  );
}

export function HealCard({ api, initial = null }: { api: HealApi; initial?: Automation | null }) {
  const { data, error, busy, load, choose } = useHeal(api, initial);
  const head = data && headline(data);
  const note = data && lockNote(data);
  const dry = data && !data.auto_released ? dryRunLine(data.dry_run) : null;
  const past = (data?.repairs ?? []).filter(r => r.state !== 'waiting_approval').slice(0, REPAIRS);
  return (
    <section className="simple-card heal">
      <h2>Selbstheilung</h2>
      {error && (
        <div className="simple-note" role="status">
          {error} {!data && <button type="button" className="simple-link btn-go" onClick={() => void load()}>Noch einmal versuchen</button>}
        </div>
      )}
      {!data && !error && <div className="simple-note" role="status">Wird geladen …</div>}
      {data && head && (
        <>
          <div className={`heal-head simple-tone--${head.tone}`}>
            <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
            <div>
              <div className="simple-problem__title">{head.title}</div>
              <div className="simple-problem__names">{head.sub}</div>
            </div>
          </div>
          {data.status === 'on' && (
            <>
              <Faults data={data} api={api} reload={() => void load()} />
              {api.isAdmin() ? (
                <>
                  {data.choice === 'mixed' && <p className="simple-note">{choiceTitle('mixed')}. Eine Auswahl hier gilt danach für alle Router.</p>}
                  <ChoicePicker data={data} busy={busy} choose={choose} />
                  {note && <p className="heal-lock">{note}</p>}
                  {!note && !mayChoose(data) && <p className="heal-lock">Zum Ändern bitte normal bei Home Assistant anmelden.</p>}
                </>
              ) : <p className="simple-note">Ändern dürfen das nur Administratoren.</p>}
              {dry && <p className="simple-note">{dry}</p>}
              {past.length > 0 && (
                <>
                  <h3 className="heal-sub">Letzte Reparaturen</h3>
                  <ul className="heal-past">
                    {past.map(r => (
                      <li key={r.action_id}><span>{when(r.updated_at)}</span> {nameOf(r.name)}: {repairLine(r).text}</li>
                    ))}
                  </ul>
                </>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}
