/**
 * WifiChannelPlan — the "Kanalplan" section (1.59.12): avoidable and
 * unavoidable channel conflicts of the fleet, proven mesh pairs and a
 * computed channel suggestion per band with the width alternative.
 *
 * Shown with WiFi RF off too (the plan comes from the normal poll). Display
 * only: no apply button, the integration never changes a channel. The
 * numbers are the ones of the Home Assistant repair.
 */

import React from 'react';
import {
  CHANNEL_PLAN_TITLE, FINDING_TEXT, IN_SUGGESTION_TEXT, PLAN_COMPUTED, bandSummary, moveText, planKpis, radioNotes,
  suggestionNotes, suggestionSummary, type ChannelPlan, type PlanSuggestion,
} from './channelPlanLogic.ts';
import { DASH, bandLabel, fmtNum, scrub } from './wifiLogic.ts';
import { TermLabel } from '../../glossary/Glossary';
import { Fact, SectionBox, ToneBadge, Unknown } from './wifiUi';

function Suggestion({ s, label }: { s: PlanSuggestion; label: string }) {
  return (
    <div className="wifi-card">
      <div className="wifi-card__head">
        <span className="wifi-card__title">{suggestionSummary(s, label)}</span>
        {suggestionNotes(s).map(n => <ToneBadge key={n} tone="muted">{n}</ToneBadge>)}
      </div>
      <ul className="wifi-rows">
        {s.radios.map(r => (
          <li key={`${r.router} ${r.radio}`} className="wifi-row">
            <span className="wifi-row__title">{r.router} {r.radio}</span>
            <span className={r.changed ? 'wifi-val' : 'wifi-muted'}>{moveText(r)}</span>
            {radioNotes(r, s).map(n => <span key={n} className="wifi-muted">{n}</span>)}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function WifiChannelPlan({ plan }: { plan: ChannelPlan }) {
  const info = plan.findings.filter(f => f.bandAtMinimum === true);
  const onIssue = plan.findings.filter(f => f.bandAtMinimum === false);
  const kpis = planKpis(plan);
  return (
    <div className="cfg-stack">
      <SectionBox title={CHANNEL_PLAN_TITLE} hint={PLAN_COMPUTED}>
        <div className="wifi-kpis">
          <div className="wifi-kpi">
            <span className="wifi-kpi__name"><TermLabel text="Vermeidbar" /></span>
            <span className="wifi-kpi__value">{kpis.avoidable}</span>
            <span className="wifi-kpi__sub">{kpis.avoidableSub}</span>
          </div>
          <div className="wifi-kpi">
            <span className="wifi-kpi__name"><TermLabel text="Unvermeidbar" /></span>
            <span className="wifi-kpi__value">{kpis.unavoidable}</span>
            <span className="wifi-kpi__sub">{kpis.unavoidableSub}</span>
          </div>
          <div className="wifi-kpi">
            <span className="wifi-kpi__name"><TermLabel text="Mesh-Paare" /></span>
            <span className="wifi-kpi__value">{fmtNum(plan.meshPairs.length)}</span>
            <span className="wifi-kpi__sub">teilen ihren Kanal, kein Konflikt</span>
          </div>
        </div>
        {plan.meshPairs.length > 0 && (
          <Fact name="Mesh (802.11s)">{plan.meshPairs.map(p => p.join(' ↔ ')).join(' · ')}</Fact>
        )}
      </SectionBox>
      {plan.bands.length === 0 && <Unknown text={`${DASH} noch kein Funkmodul ausgewertet`} />}
      {plan.bands.map(b => (
        <SectionBox key={b.band} title={bandLabel(b.band)} hint={bandSummary(b)}>
          {b.suggestion
            ? <Suggestion s={b.suggestion} label="Vorschlag bei heutigen Breiten" />
            : <Unknown text={`${DASH} kein Vorschlag für dieses Band`} />}
          {b.resolved.length > 0 && <Fact name="Entfällt im Vorschlag">{b.resolved.join(' · ')}</Fact>}
          {b.added.length > 0 && <Fact name="Neu im Vorschlag">{b.added.join(' · ')}</Fact>}
          {b.widthVariant && (
            <Suggestion s={b.widthVariant} label={`Variante mit ${fmtNum(b.widthVariant.widthMhz)} MHz statt breiter`} />
          )}
        </SectionBox>
      ))}
      <SectionBox title="Befunde" hint="Alle betroffenen Paare der Bänder mit vermeidbaren Konflikten stehen in der Reparaturmeldung; welches einzelne Paar vermeidbar ist, hängt von der Kanalwahl ab. „Unvermeidbar“ gilt nur für ein Band am Minimum und ist Information.">
        {onIssue.length + info.length === 0
          ? <Unknown text="Keine Kanalkonflikte (nur eigene Radios geprüft)." />
          : (
            <ul className="wifi-cards">
              {[...onIssue, ...info].map((f, i) => (
                <li key={i} className="wifi-card">
                  <div className="wifi-card__head">
                    <span className="wifi-card__title">{FINDING_TEXT[f.type] ?? scrub(f.type)}</span>
                    <ToneBadge tone="muted">{bandLabel(f.band)}</ToneBadge>
                    <ToneBadge tone={f.bandAtMinimum ? 'info' : 'warn'}>{f.bandAtMinimum ? 'unvermeidbar (Band am Minimum)' : 'Band mit vermeidbaren Konflikten'}</ToneBadge>
                    {!f.bandAtMinimum && f.inSuggestion && (
                      <ToneBadge tone={f.inSuggestion === 'resolved' ? 'ok' : 'muted'}>{IN_SUGGESTION_TEXT[f.inSuggestion]}</ToneBadge>
                    )}
                  </div>
                  <Fact name="Radios">{f.radios.join(' + ') || `${DASH} keine`}</Fact>
                </li>
              ))}
            </ul>
          )}
      </SectionBox>
    </div>
  );
}
