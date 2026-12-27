/**
 * DiagDetail — "Einzelheiten" of one measurement point: what was measured,
 * what was not, and what else happened on the router at that time. Loaded only
 * when opened (for an administrator the core records that read).
 */

import React, { useState } from 'react';
import type { DiagApi } from './diagnosticsTypes';
import { outcomeView } from './diagnosticsLogic.ts';
import {
  detailNote, evidenceView, linkText, probeText, problemText, sourceNote, stageText, unmeasuredTexts,
  type ContextSource, type DetailView,
} from './diagDetail.ts';
import { ErrorBox, Skeleton, ToneBadge, Unknown, useResource } from './diagUi';

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="dg-detail__block">
      <div className="dg-series__title">{title}</div>
      {children}
    </div>
  );
}

function Source({ title, source, nothing }: { title: string; source: ContextSource; nothing: string }) {
  const note = sourceNote(source, nothing);
  return (
    <Block title={title}>
      {source.links !== null && source.links.length > 0 && (
        <ul className="dg-rows">{source.links.map((l, i) => <li key={i} className="dg-row">{linkText(l)}</li>)}</ul>
      )}
      {note && <span className="dg-muted">{note}</span>}
    </Block>
  );
}

function DetailBody({ view }: { view: DetailView }) {
  const note = detailNote(view.detail);
  const unmeasured = unmeasuredTexts(view.unmeasured);
  return (
    <div className="dg-detail">
      {!view.hasFinding && <Unknown text="Im Moment gibt es dazu keine Aussage." />}
      {view.evidence.length > 0 && (
        <Block title="Was gemessen wurde">
          <ul className="dg-rows">
            {view.evidence.map((e, i) => {
              const v = evidenceView(e);
              return (
                <li key={i} className="dg-row">
                  <span className="dg-row__title">{v.text}</span>
                  <span className="dg-muted">{v.place}</span>
                  <ToneBadge tone={v.tone}>{v.result}</ToneBadge>
                </li>
              );
            })}
          </ul>
        </Block>
      )}
      {view.probes.length > 0 && (
        <Block title="Letzte Messrunde">
          <ul className="dg-rows">
            {view.probes.map((p, i) => {
              const o = outcomeView(p.outcome);
              return (
                <li key={i} className="dg-row">
                  <span className="dg-row__title">{p.targetId}</span>
                  <ToneBadge tone={o.tone}>{o.text}</ToneBadge>
                  <span className="dg-muted">{probeText(p)}</span>
                </li>
              );
            })}
          </ul>
        </Block>
      )}
      {view.downInterfaces.length > 0 && (
        <Block title="Schnittstellen ohne Verbindung">
          <span>{view.downInterfaces.map(d => (d.vlan ? `${d.name} (VLAN)` : d.name)).join(', ')}</span>
        </Block>
      )}
      {view.also.length > 0 && (
        <Block title="Außerdem aufgefallen">
          <ul className="dg-rows">
            {view.also.map((a, i) => (
              <li key={i} className="dg-row">
                <span className="dg-row__title">{problemText(a.classification)}</span>
                <span className="dg-muted">{stageText(a.stage, a.family)}</span>
              </li>
            ))}
          </ul>
        </Block>
      )}
      {view.contradictions.length > 0 && (
        <Block title="Widersprüche">
          {view.contradictions.map((c, i) => (
            <span key={i}>{stageText(c.upstream, c.family)} gilt als ausgefallen, {stageText(c.downstream, c.family)} antwortet aber.</span>
          ))}
        </Block>
      )}
      {unmeasured.length > 0 && (
        <Block title="Nicht gemessen">
          <span className="dg-muted">{unmeasured.join(' · ')}</span>
        </Block>
      )}
      {view.config && <Source title="Geänderte Einstellungen in der halben Stunde davor und danach" source={view.config} nothing="Keine Änderung bekannt." />}
      {view.security && <Source title="Sicherheitsvorfälle in derselben Zeit" source={view.security} nothing="Kein Vorfall bekannt." />}
      {note && <span className="dg-muted">{note}</span>}
    </div>
  );
}

function DetailLoader({ api, routerId, rev }: { api: DiagApi; routerId: string | null; rev: number }) {
  const res = useResource<DetailView>(() => api.details(routerId), true, rev);
  if (res.data === null) return res.error !== null ? <ErrorBox error={res.error} onRetry={res.reload} /> : <Skeleton rows={3} />;
  return <DetailBody view={res.data} />;
}

export function DiagDetail({ api, routerId, name, rev }: { api: DiagApi; routerId: string | null; name: string; rev: number }) {
  const [open, setOpen] = useState(false);
  return (
    <details className="dg-details" onToggle={e => setOpen(e.currentTarget.open)}>
      <summary aria-label={`Einzelheiten zu ${name}`}>Einzelheiten</summary>
      {open && <DetailLoader api={api} routerId={routerId} rev={rev} />}
    </details>
  );
}
