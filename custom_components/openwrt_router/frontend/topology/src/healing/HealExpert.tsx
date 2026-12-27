/**
 * HealExpert — the same choice in the expert tab, per router, with every
 * reason of the automatic, its limits and the dry-run log.
 */

import React, { useState } from 'react';
import { checkIdText } from '../enterprise/selfhealing/shLogic.ts';
import type { Automation, Choice, HealApi } from './healApi';
import { CHOICES, choiceTitle, isLocked, lockNote, mayChoose, nameOf, outcomeLine, reasonLine, routerOpen } from './healModel';
import { ChoicePicker, Consent } from './HealParts';
import { useHeal } from './useHeal';

const when = (ts: number): string => new Date(ts * 1000).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' });

function RouterChoices({ data, busy, choose }: {
  data: Automation; busy: boolean; choose: (c: Choice, consent?: boolean, routerId?: string) => Promise<boolean>;
}) {
  const [asking, setAsking] = useState<string | null>(null);
  const routers = data.routers ?? [];
  if (routers.length === 0) return <p className="simple-note">Kein Router geladen.</p>;
  return (
    <ul className="heal-routers">
      {routers.map(r => (
        <li key={r.router_id}>
          <label>
            <span>{nameOf(r.name)}</span>
            <select value={r.choice} disabled={!mayChoose(data) || !routerOpen(data, r) || busy}
              onChange={e => {
                const c = e.target.value as Choice;
                if (c === 'auto') setAsking(r.router_id);
                else { setAsking(null); void choose(c, false, r.router_id); }
              }}>
              {CHOICES.map(c => <option key={c.id} value={c.id} disabled={isLocked(data, c.id)}>{c.title}</option>)}
            </select>
          </label>
          {r.effective !== r.choice && <span className="heal-warn">Gilt gerade: {choiceTitle(r.effective)} (Sperre, Pause oder Modul aus)</span>}
          {asking === r.router_id && (
            <Consent busy={busy} onCancel={() => setAsking(null)}
              onYes={() => { void choose('auto', true, r.router_id).then(ok => { if (ok) setAsking(null); }); }} />
          )}
        </li>
      ))}
    </ul>
  );
}

export function HealExpert({ api, initial = null }: { api: HealApi; initial?: Automation | null }) {
  const { data, error, busy, choose } = useHeal(api, initial);
  if (!data) return error ? <p className="cfg-hint" role="status">Automatik: {error}</p> : null;
  if (data.status !== 'on') return null;
  const note = lockNote(data);
  const l = data.limits;
  return (
    <section className="cfg-section heal heal--expert" aria-labelledby="heal-expert">
      <h3 className="cfg-section__title" id="heal-expert">Automatik</h3>
      {error && <p className="heal-warn" role="alert">{error}</p>}
      <ChoicePicker data={data} busy={busy} choose={choose} />
      {data.choice === 'mixed' && <p className="simple-note">{choiceTitle('mixed')}.</p>}
      {note && <p className="heal-lock">{note}</p>}
      <h4 className="heal-sub">Je Router</h4>
      <RouterChoices data={data} busy={busy} choose={choose} />
      {l && (
        <p className="simple-note">
          Automatisch läuft nur der Neustart von dnsmasq auf einem Router ohne aktiven DHCP-Bereich, an dem nachweislich kein anderer Router und kein Gerät hängt.
          Die Störung muss {Math.round(l.min_fault_age_s / 60)} Minuten bestehen. Höchstens {l.per_router_24h} je Router und {l.fleet_24h} insgesamt in 24 Stunden, ein Versuch je Störung.
          Unbekanntes hält immer an. Einen automatischen Rückweg gibt es nicht.
        </p>
      )}
      <h4 className="heal-sub">Probelauf und Entscheidungen</h4>
      <p className="simple-note">So hätte die Automatik entschieden, auch solange sie gesperrt oder aus ist. Dafür wird kein Router angesprochen.</p>
      {(data.dry_run ?? []).length === 0
        ? <p className="simple-note">Noch keine Störung, die in Frage kommt.</p>
        : (
          <ul className="heal-log">
            {data.dry_run?.map(r => (
              <li key={`${r.router_id}-${r.first_at}`} data-outcome={r.outcome}>
                <strong>{nameOf(r.name)}: {outcomeLine(r.outcome)}</strong> <span>{when(r.first_at)}{r.last_at !== r.first_at && ` bis ${when(r.last_at)}`}</span>
                {r.reasons.length > 0 && <ul>{r.reasons.map(c => <li key={c}>{reasonLine(c)}</li>)}</ul>}
                {r.checks.length > 0 && <div>Prüfungen: {r.checks.map(checkIdText).join(', ')}</div>}
              </li>
            ))}
          </ul>
        )}
    </section>
  );
}
