/**
 * DiagOverview — quality score with coverage, active findings, module state,
 * last run, and the diagnosis chain per measurement point (Home Assistant and
 * every router): Router → Gateway → WAN → Internet → DNS.
 *
 * Unknown / not measured is shown with its own neutral style and text; the
 * score always carries its coverage.
 */

import React from 'react';
import type { DiagApi, Overview, PointView } from './diagnosticsTypes';
import {
  chainChips, hintView, formatAge, formatMs, formatPct, formatTs, moduleView, pointFindingView, pointScoreView,
  pointName, pointStateView, routerTestHead, scoreView,
} from './diagnosticsLogic.ts';
import { DiagDetail } from './DiagDetail';
import { ChainRow, ErrorBox, Fact, SectionBox, ToneBadge, Unknown, useAction } from './diagUi';
import { TermLabel } from '../../glossary/Glossary';

function Kpi({ name, tone, children, sub }: { name: string; tone?: string; children: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="dg-kpi">
      <span className="dg-kpi__name"><TermLabel text={name} /></span>
      <span className={`dg-kpi__value${tone ? ` dg-tone-${tone}` : ''}`}>{children}</span>
      {sub && <span className="dg-kpi__sub">{sub}</span>}
    </div>
  );
}

/** The router's own test: 24-hour values in the order loss, latency, jitter. */
function RouterTest({ point, nowMs }: { point: PointView; nowMs: number }) {
  const head = routerTestHead(point.routerTest);
  const test = point.routerTest;
  if (!head || !test) return null;
  const age = formatAge(test.measuredAt, nowMs);
  return (
    <div className="dg-point__meta">
      <span>Test vom Router {head.target}{head.note ? `: ${head.note}` : ''}</span>
      {test.day && (
        <>
          <span>Verlust (24 Std.): {formatPct(test.day.lossPct)}</span>
          <span>Latenz: {formatMs(test.day.meanMs)}</span>
          <span>Jitter: {formatMs(test.day.jitterMs)}</span>
        </>
      )}
      {test.measuredAt !== null && test.sent !== null && test.received !== null && (
        <span>Letzter Test: {test.received} von {test.sent} beantwortet{age ? ` (${age})` : ''}</span>
      )}
    </div>
  );
}

/** Why points are grey, with the switch that fills them right here. */
function Hint({ point, api, admin, onChanged }: { point: PointView; api: DiagApi; admin: boolean; onChanged: () => void }) {
  const action = useAction();
  const hint = hintView(point);
  if (!hint) return null;
  const act = hint.action;
  const run = async () => {
    if (act && await action.run(async () => { await api.updateSettings(act.update); })) onChanged();
  };
  return (
    <div className="dg-hint">
      <span>{hint.text}</span>
      {act && (admin
        ? <button type="button" className="diag-btn diag-btn--primary cfg-btn" disabled={action.busy} onClick={() => void run()}>{action.busy ? 'Schaltet ein…' : act.label}</button>
        : <span className="dg-muted">Einschalten kann das ein Administrator.</span>)}
      {action.error !== null && <ErrorBox error={action.error} />}
    </div>
  );
}

interface PointProps { point: PointView; nowMs: number; api: DiagApi; rev: number; admin: boolean; onChanged: () => void }

function PointCard({ point, nowMs, api, rev, admin, onChanged }: PointProps) {
  const name = point.kind === 'ha' ? 'Home Assistant' : pointName(point.id);
  const state = pointStateView(point);
  const finding = pointFindingView(point);
  const score = point.kind === 'router' ? pointScoreView(point.score) : null;
  return (
    <li className="dg-point">
      <div className="dg-point__head">
        <span className="dg-point__name">{name}</span>
        <ToneBadge tone={state.tone}>{state.label}</ToneBadge>
        {point.settling && <ToneBadge tone="info">stabilisiert sich</ToneBadge>}
        {state.reasonText && state.tone === 'muted' && <span className="dg-muted">{state.reasonText}</span>}
      </div>
      <ChainRow chips={chainChips(point.chain)} label={`Diagnosekette ${name}`} />
      {finding ? (
        <div className="dg-finding">
          <ToneBadge tone={finding.tone}>{finding.text}</ToneBadge>
          {finding.causeText && (
            <span className="dg-muted">Ursache: <span className={`dg-tone-${finding.causeTone}`}>{finding.causeText}</span></span>
          )}
          {finding.unmeasuredText && <span className="dg-muted">{finding.unmeasuredText}</span>}
          {finding.recommendation && <span className="dg-finding__rec">{finding.recommendation}</span>}
        </div>
      ) : (
        <div className="dg-finding"><Unknown text="Noch keine Aussage (kein Befund geliefert)" /></div>
      )}
      <Hint point={point} api={api} admin={admin} onChanged={onChanged} />
      <div className="dg-point__meta">
        {score && (
          <span>
            Wert: {score.value === null ? <Unknown text="keine Bewertung" /> : <span className={`dg-tone-${score.tone}`}>{score.value}</span>}
            {' · '}{score.coverageText}{score.low && score.value !== null ? ' (geringe Aussagekraft)' : ''}
          </span>
        )}
        {point.restarts24h !== null && <span>Neustarts (24 Std.): {point.restarts24h}</span>}
        {point.downInterfaces !== null && point.downInterfaces > 0 && <span>Schnittstellen ohne Verbindung: {point.downInterfaces}</span>}
      </div>
      <RouterTest point={point} nowMs={nowMs} />
      <DiagDetail api={api} routerId={point.kind === 'ha' ? null : point.id} name={name} rev={rev} />
    </li>
  );
}

export function DiagOverview({ overview, nowMs, api, rev, admin, onChanged }: Omit<PointProps, 'point'> & { overview: Overview }) {
  const module = moduleView(overview.state, overview.reasons);
  const fleet = overview.fleet;
  const score = scoreView(fleet);
  const lastTs = overview.lastRun?.ts ?? null;
  const age = formatAge(lastTs, nowMs);
  const points: PointView[] = [...(overview.ha ? [overview.ha] : []), ...overview.routers];

  return (
    <div className="cfg-stack">
      <div className="dg-kpis">
        <Kpi name="Qualitätswert" tone={score.tone}
          sub={<>{score.coverageText}{score.note ? ` – ${score.note}` : ''}</>}>
          {score.value === null ? <Unknown text={score.text} /> : <>{score.value}<span className="dg-kpi__max"> / 100</span></>}
        </Kpi>
        <Kpi name="Aktive Befunde" sub={fleet && fleet.routersUnknown ? `${fleet.routersUnknown} Router ohne Daten` : undefined}>
          {fleet === null || fleet.findingsActive === null ? <Unknown /> : fleet.findingsActive}
        </Kpi>
        <Kpi name="Modul" tone={module.tone} sub={module.reasons.length > 0 ? module.reasons.join(' · ') : undefined}>
          {module.label}
        </Kpi>
        <Kpi name="Letzte Messung" sub={lastTs !== null && overview.lastRun?.probes !== null ? overview.lastRun?.probes === 1 ? '1 Messung' : `${overview.lastRun?.probes} Messungen` : undefined}>
          {lastTs === null ? <Unknown text="noch keine" /> : <>{formatTs(lastTs)}{age ? <span className="dg-kpi__max"> ({age})</span> : null}</>}
        </Kpi>
      </div>

      {fleet && (
        <SectionBox title="Home Assistant zum Internet" hint="Letzte Messrunde von Home Assistant aus. „k. A.“ heißt: nicht gemessen, nicht null.">
          <Fact name="Latenz">{formatMs(fleet.haLatencyMs)}</Fact>
          <Fact name="Paketverlust (24 Std.)">{formatPct(fleet.haLossPct)}</Fact>
          <Fact name="DNS-Antwortzeit">{fleet.dnsMs === null ? <Unknown text="nicht gemessen" /> : formatMs(fleet.dnsMs)}</Fact>
        </SectionBox>
      )}

      <SectionBox title="Diagnosekette" hint="Von innen nach außen: Router, Gateway, WAN, Internet, DNS. Grau heißt nicht gemessen oder nicht zutreffend, nie gesund. IPv6 ist „nicht zutreffend“, wenn es an dieser Stelle keines gibt.">
        {points.length === 0
          ? <Unknown text="Noch keine Messpunkte vorhanden" />
          : <ul className="dg-points">{points.map(p => <PointCard key={`${p.kind}-${p.id}`} point={p} nowMs={nowMs} api={api} rev={rev} admin={admin} onChanged={onChanged} />)}</ul>}
      </SectionBox>
    </div>
  );
}
