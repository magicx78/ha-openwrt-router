/** OpeningsCard — view "Einfach": what can be reached from the internet, is it a risk, must I do anything? */

import React, { useState } from 'react';
import type { EditInfo } from '../portassist/assistApi';
import { LineTools, NewAccess, useEditInfo } from '../portassist/PortTools';
import { SwitchControl } from '../remote/SwitchControl';
import type { OpeningsApi, OpeningsData, OpeningsRouter } from './openingsApi';
import {
  kindText, openingsHead, openingsNotes, portLines, readAtText, RISK_LABEL, RISK_TONE, targetName, whatText, whyText, type PortLine,
} from './openingsModel';
import { portControl, PortSwitchHint, SILENT } from './PortSwitches';
import { useOpenings } from './useOpenings';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;
const FIRST = 5;

function Item({ line, router, api, info, onDone }: { line: PortLine; router: OpeningsRouter; api: OpeningsApi; info: EditInfo | null; onDone: () => void }) {
  const { opening: o, on } = line;
  const control = portControl(line.control, api, onDone);
  const tone = on && o ? RISK_TONE[o.risk] : 'unknown';
  return (
    <li className={`simple-problem simple-tone--${tone}`}>
      <span className="simple-sign" aria-hidden="true">{on ? SIGN[tone] : '–'}</span>
      <div>
        <div className="simple-problem__title">{o ? targetName(o) : line.name}</div>
        <div className="simple-problem__names">
          {on ? o && <><span className="openings-risk">{RISK_LABEL[o.risk]}.</span> {whatText(o)}</> : 'Ausgeschaltet'}
          {o && line.name && ` · „${line.name}“`}
        </div>
        {on && o && <div className="simple-problem__advice">{whyText(o)} {kindText(o).advice}</div>}
        {on && line.control?.silent && <div className="simple-problem__advice">{SILENT}</div>}
        {control && <SwitchControl {...control} />}
        {api.edit && info && line.control?.group && <LineTools api={api.edit} info={info} router={router.id} line={line.control} all={router.switches ?? []} onChanged={onDone} />}
      </div>
    </li>
  );
}

function Content({ data, api, info, onDone }: { data: OpeningsData; api: OpeningsApi; info: EditInfo | null; onDone: () => void }) {
  const [all, setAll] = useState(false);
  const head = openingsHead(data);
  const open = data.routers.flatMap(router => portLines(router).map(line => ({ router, line })));
  // risky ones are never hidden behind "Alle anzeigen"
  const shown = all ? open : open.filter(({ line: l }, i) => i < FIRST || !l.on || l.opening?.risk !== 'low');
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
      {api.edit && info && <NewAccess api={api.edit} info={info} onChanged={onDone} />}
      {open.length > 0 && (
        <ul className="simple-list openings-list">
          {shown.map(({ router, line }, i) => <Item key={`${router.id}-${line.id}-${i}`} line={line} router={router} api={api} info={info} onDone={onDone} />)}
        </ul>
      )}
      {(all || shown.length < open.length) && (
        <button type="button" className="simple-link" aria-expanded={all} onClick={() => setAll(a => !a)}>
          {all ? 'Weniger anzeigen' : `Alle ${open.length} Zugänge anzeigen`}
        </button>
      )}
      {cut > 0 && <div className="simple-note">{cut} weitere Zugänge sind nicht aufgeführt.</div>}
      {notes.map(n => <div key={n} className="simple-note">{n}</div>)}
      {data.routers.map(r => <PortSwitchHint key={r.id} router={r} assistant={!!api.edit && !!info} />)}
      {open.length > 0 && (
        <details className="simple-help">
          <summary>Wie mache ich einen Zugang zu?</summary>
          <p>
            Öffne die Oberfläche des Routers und dort „Netzwerk“ → „Firewall“. Freigaben stehen unter
            „Portweiterleitungen“ oder „Verkehrsregeln“; nimm dort den Haken bei „Aktivieren“ weg und speichere.
            Hat ein Gerät den Zugang selbst geöffnet, schalte UPnP im Gerät oder am Router aus. Vorhandene
            Portfreigaben kannst du auch hier mit dem Knopf beim Eintrag ein- und ausschalten.
          </p>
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
  const { info, reload: reloadInfo } = useEditInfo(api.edit);
  const changed = () => { reload(); reloadInfo(); };
  const readAt = data && data.routers.length > 0 ? Math.min(...data.routers.map(r => r.read_at)) : null;
  return (
    <section className="simple-card openings">
      <h2>Aus dem Internet erreichbar</h2>
      {error && <div className="simple-note" role="status">{error} {data && 'Angezeigt wird der letzte Stand.'}</div>}
      {!data && !error && <div className="simple-note" role="status">Wird geprüft …</div>}
      {data && <Content data={data} api={api} info={info} onDone={changed} />}
      {(data || error) && (
        <button type="button" className="simple-link" disabled={busy} onClick={refresh}>
          {busy ? 'Wird geprüft …' : 'Neu prüfen'}
        </button>
      )}
      {readAt !== null && <div className="simple-note">Geprüft am {readAtText(readAt)} Uhr. Nur Administratoren sehen diese Karte.</div>}
    </section>
  );
}
