/** OpeningsCard — view "Einfach": what can be reached from the internet, is it a risk, must I do anything? */

import React, { useState } from 'react';
import type { Opening, OpeningsApi, OpeningsData } from './openingsApi';
import {
  allOpenings, kindText, openingsHead, openingsNotes, readAtText, RISK_LABEL, RISK_TONE, targetName, whatText, whyText,
} from './openingsModel';
import { PortSwitches } from './PortSwitches';
import { useOpenings } from './useOpenings';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;
const FIRST = 5;

function Item({ opening }: { opening: Opening }) {
  const tone = RISK_TONE[opening.risk];
  return (
    <li className={`simple-problem simple-tone--${tone}`}>
      <span className="simple-sign" aria-hidden="true">{SIGN[tone]}</span>
      <div>
        <div className="simple-problem__title">{targetName(opening)}</div>
        <div className="simple-problem__names">
          <span className="openings-risk">{RISK_LABEL[opening.risk]}.</span> {whatText(opening)}
          {opening.name && ` · „${opening.name}“`}
        </div>
        <div className="simple-problem__advice">{whyText(opening)} {kindText(opening).advice}</div>
      </div>
    </li>
  );
}

function Content({ data, api, onDone }: { data: OpeningsData; api: OpeningsApi; onDone: () => void }) {
  const [all, setAll] = useState(false);
  const head = openingsHead(data);
  const open = allOpenings(data);
  // risky ones are never hidden behind "Alle anzeigen"
  const shown = all ? open : open.filter((o, i) => i < FIRST || o.risk !== 'low');
  const cut = data.routers.reduce((n, r) => n + (r.not_shown ?? 0), 0);
  const notes = openingsNotes(data);
  return (
    <>
      <div className={`simple-problem simple-tone--${head.tone}`}>
        <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
        <div>
          <div className="simple-problem__title">{head.title}</div>
          <div className="simple-problem__advice">{head.sub}</div>
        </div>
      </div>
      {open.length > 0 && (
        <ul className="simple-list openings-list">
          {shown.map((o, i) => <Item key={`${o.id}-${i}`} opening={o} />)}
        </ul>
      )}
      {(all || shown.length < open.length) && (
        <button type="button" className="simple-link" aria-expanded={all} onClick={() => setAll(a => !a)}>
          {all ? 'Weniger anzeigen' : `Alle ${open.length} Zugänge anzeigen`}
        </button>
      )}
      {cut > 0 && <div className="simple-note">{cut} weitere Zugänge sind nicht aufgeführt.</div>}
      {notes.map(n => <div key={n} className="simple-note">{n}</div>)}
      {open.length > 0 && (
        <details className="simple-help">
          <summary>Wie mache ich einen Zugang zu?</summary>
          <p>
            Öffne die Oberfläche des Routers und dort „Netzwerk“ → „Firewall“. Freigaben stehen unter
            „Portweiterleitungen“ oder „Verkehrsregeln“; nimm dort den Haken bei „Aktivieren“ weg und speichere.
            Hat ein Gerät den Zugang selbst geöffnet, schalte UPnP im Gerät oder am Router aus. Vorhandene
            Portfreigaben kannst du auch unten ein- und ausschalten.
          </p>
        </details>
      )}
      {data.routers.some(r => r.state === 'ok') && (
        <details className="simple-help">
          <summary>Portfreigaben ein- und ausschalten</summary>
          {data.routers.map(r => <PortSwitches key={r.id} router={r} api={api} onDone={onDone} />)}
        </details>
      )}
    </>
  );
}

export function OpeningsCard({ api, initial = null }: { api: OpeningsApi; initial?: OpeningsData | null }) {
  // Before the hook: nobody else may cause a request that is refused anyway.
  return api.isAdmin() ? <AdminCard api={api} initial={initial} /> : null;
}

function AdminCard({ api, initial }: { api: OpeningsApi; initial: OpeningsData | null }) {
  const { data, error, busy, refresh, reload } = useOpenings(api, initial);
  const readAt = data && data.routers.length > 0 ? Math.min(...data.routers.map(r => r.read_at)) : null;
  return (
    <section className="simple-card openings">
      <h2>Aus dem Internet erreichbar</h2>
      {error && <div className="simple-note" role="status">{error} {data && 'Angezeigt wird der letzte Stand.'}</div>}
      {!data && !error && <div className="simple-note" role="status">Wird geprüft …</div>}
      {data && <Content data={data} api={api} onDone={reload} />}
      {(data || error) && (
        <button type="button" className="simple-link" disabled={busy} onClick={refresh}>
          {busy ? 'Wird geprüft …' : 'Neu prüfen'}
        </button>
      )}
      {readAt !== null && <div className="simple-note">Geprüft am {readAtText(readAt)} Uhr. Nur Administratoren sehen diese Karte.</div>}
    </section>
  );
}
