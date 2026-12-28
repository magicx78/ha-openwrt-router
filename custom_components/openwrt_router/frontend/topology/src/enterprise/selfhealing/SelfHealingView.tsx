/**
 * SelfHealingView — Enterprise sub-tab "Self-Healing" (Self-Healing Center,
 * Phase 7). It shows what Self-Healing observes and proposes and, only when
 * the server says repairs are released (delivery latch, C2-G), lets an
 * administrator with a login session set a router's mode (Observe or
 * Approval), start a preflight and approve or reject a waiting repair.
 *
 * While the latch is shut (the shipped default) or its state is unknown,
 * the tab shows no control that changes anything; non-administrators never
 * see one. Every change goes through a confirmation dialog (shFlow.ts) and
 * the one writing client (shWriteApi.ts); an approval additionally needs
 * the ticked confirmation "Die gespeicherte Konfiguration ist die laufende".
 *
 * From top to bottom: the notice (latch shut or open), the alert for
 * records that need manual recovery, the overview, routers and modes,
 * breakers/holds/fleet pause (escalation), the records with the detail of
 * one record (history, preflight, approval, verification), the settings.
 *
 * Truth or unknown: a missing value reads "unbekannt", never 0, "nein" or
 * green; a status is never shown by colour alone. Everything the server
 * sends is rendered as React text, never as HTML.
 *
 * Polling: when opened, on "Aktualisieren", after every change, and then at
 * most every 60 s while the page is visible.
 */

import React, { useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import configCSS from '../config/config.css?inline';
import wifiCSS from '../wifi/wifi.css?inline';
import shCSS from './selfhealing.css?inline';
import {
  ACK_HINT, ACK_LABEL, ALL_STATES, CANDIDATE_LABEL, CANDIDATE_NOTE, DEFAULT_LIST_FILTERS, EMPTY_TEXT, EMPTY_TITLE,
  HOLD_OUTCOME_NOTE, LOADING_TEXT, MANUAL_TITLE, MASKED_TEXT, MODE_NOTE, NEIGHBOURS_HINT, NEIGHBOURS_UNKNOWN_TEXT, PLACEMENT_HINT,
  NO_CANDIDATE_TEXT, NO_ROLLBACK_TEXT,
  NO_SESSION_TEXT, OBSERVE_TEXT, OBSERVE_TITLE, OFF_HOW, OFF_TITLE, OUTCOME_HOLDS, POLL_MIN_MS, RELEASED_TEXT,
  RELEASED_TITLE, ROLLBACK_LINE, ROUTERS_MISSING_TEXT, SECURITY_FACT, SECURITY_UNKNOWN_TEXT, STALE_LABEL, TAB_TITLE, UNKNOWN,
  backupText, blockersView, checkIdText, checkStatusView, preflightVerdictView, controlsAllowed, escalationText, executionStoppers, isReleased, manualCount, manualText,
  neighbourAckText, neighboursTitle, routerName, verificationView, whatHappensText,
  actionText, actorText, approvalText, causeLevelText, causeStatusText, causeText, changeText, checkText, componentText,
  STATIC_DNS_TEXT, staticDnsHint,
  countText, cutText, durationText, errorInfo, factText, familyText, filterRows, holdText, impactLines, incidentText,
  isEmptyList, isoUtc, listNotes, modeText, modeWhy, needsModeNote, outcomeView, permissionText, playbookText,
  pointsText, reasonText, riskView, rollbackMechanismText, rollbackStatusText, routerIdsOf, routerText, scoreText,
  shouldPoll, standText, staleText, followPreflight, preflightBlockedView, PREFLIGHT_FOLLOW_MS, stateSummary, stateText, stateView, tiles, timeText, unknownStates, unknownStatus,
  verificationText, verifyingView, whyCodes, yesNo,
  type ListFilter, type ListFilters, type Tone,
} from './shLogic.ts';
import { createShLoader, type LoadHow, type LoadResult, type ShLoader } from './shLoader.ts';
import {
  FLOW_INIT, ackedNeighbours, canConfirm, createShFlow, mustCloseDialog, noticeInDetail, refusalView, ticketMatches, ticketOf,
  type DialogTarget, type FlowState,
} from './shFlow.ts';
import type { ShLang } from './shTexts.ts';
import type {
  ActionList, ActionRow, Candidate, Change, Detail, Escalation, Explanation, Gate, Hold, Neighbour, Opt, Overview, Plan, Policy,
  PlanPreflight, RecordDetail, RouterRow, Settings, ShApi, ShWriteApi,
} from './shTypes';
import { TermLabel } from '../../glossary/Glossary';

const PREFLIGHT_BLOCKED_TITLE = 'Die Vorabprüfung hat blockiert – der Vorgang ist beendet, nichts wurde ausgeführt.';
const PREFLIGHT_BLOCKED_NO_REASON = 'Der Grund wurde für diesen Eintrag nicht gespeichert.';
const PREFLIGHT_RUNNING_TEXT = 'Die Vorabprüfung läuft (Sicherung, Fakten, Prüfung; die Sicherung kann einige Minuten dauern). Die Anzeige lädt sich in den ersten 2 Minuten alle 2 s neu, danach mit der normalen Aktualisierung.';

/** What the screen may offer: given only when controlsAllowed() says yes (latch open, admin, session, writer). */
export interface Controls {
  flow: FlowState;
  onOpen: (t: DialogTarget) => void;
  onClose: () => void;
  onAck: (v: boolean) => void;
  /** Ticks a router box of an approval (docs 18.10) in the list the dialog shows. */
  onNeighbourAck: (token: string, v: boolean, list: readonly Neighbour[]) => void;
  onConfirm: () => void;
  /** Closes the visible notice of the last refused step (1.59.10). */
  onDismiss?: () => void;
  /** The language of that notice (German unless Home Assistant runs in another one). */
  lang?: ShLang;
}

/**
 * The visible notice of a refused or failed step (1.59.10): before, the
 * answer went only to the hidden live region and the click looked silent.
 * Title, reason, what to do; the buttons stay usable (the flow is not busy).
 */
export function FlowNotice({ controls, place }: { controls: Controls; place: 'detail' | 'top' }) {
  const m = controls.flow.result;
  const v = refusalView(m, controls.lang ?? 'de');
  if (v === null || m === null) return null;
  return (
    <div className="cfg-notice cfg-notice--warn sh-refusal" role="note" data-refusal={m.reason ?? 'unknown'}
      data-refusal-step={m.step ?? 'unknown'} data-refusal-place={place} lang={controls.lang ?? 'de'}>
      <strong><span aria-hidden="true">⚠ </span>{v.title}</strong>
      <span className="sh-refusal__reason">{v.reason}</span>
      <span className="sh-refusal__hint">{v.hint}</span>
      {controls.onDismiss && (
        <button type="button" className="diag-btn cfg-btn sh-refusal__close" onClick={controls.onDismiss}>{v.close}</button>
      )}
    </div>
  );
}

/** What every part of the screen needs to know: the latch, the overview (router names) and the controls (null: none). */
interface ShCtxValue {
  released: boolean;
  ov: Overview | null;
  controls: Controls | null;
}
const ShCtx = React.createContext<ShCtxValue>({ released: false, ov: null, controls: null });

const CHECK_MS = Math.min(15_000, POLL_MIN_MS);

export function pageVisible(): boolean {
  return typeof document === 'undefined' || document.visibilityState === 'visible';
}

// ── Small pieces ─────────────────────────────────────────────────────────

function Badge({ tone, children, title }: { tone: Tone; children: React.ReactNode; title?: string }) {
  return <span className={`cfg-badge cfg-badge--${tone} sh-badge`} title={title}>{children}</span>;
}

function Unknown({ why }: { why?: string | null }) {
  return <span className="sh-unknown">{UNKNOWN}{why ? ` – ${why}` : ''}</span>;
}

function ErrorBox({ error, of, onRetry }: { error: unknown; of: 'overview' | 'list' | 'record'; onRetry?: () => void }) {
  const info = errorInfo(error, of);
  return (
    <div className={`cfg-notice cfg-notice--${info.kind === 'failed' ? 'warn' : 'error'} sh-error`} role="alert">
      <span>{info.message}</span>
      {onRetry && info.retry && <button type="button" className="diag-btn cfg-btn" onClick={onRetry}>Erneut versuchen</button>}
    </div>
  );
}

function Spinner({ text }: { text: string }) {
  return <div className="cfg-spinner sh-loading" aria-busy="true"><span className="cfg-spinner__dot" />{text}</div>;
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" className={`wifi-nav__btn sh-chip${on ? ' active' : ''}`} aria-pressed={on} onClick={onClick}>
      {children}
    </button>
  );
}

function Time({ ts }: { ts: number | null | undefined }) {
  const iso = isoUtc(ts);
  return iso ? <time dateTime={iso} title={iso}>{timeText(ts)}</time> : <Unknown />;
}

/** A list of reason codes as German sentences (an unknown code stays raw). */
function Reasons({ codes, empty }: { codes: readonly string[]; empty: string }) {
  if (!codes.length) return <span className="sh-muted">{empty}</span>;
  return (
    <ul className="sh-reasons">
      {codes.map((c, i) => <li key={`${c}-${i}`} data-code={c}>{reasonText(c)}</li>)}
    </ul>
  );
}

/**
 * An answer kept from before a failed refresh: marked as outdated (dashed
 * amber frame, the word "Veraltet") with the time it is from, never as current.
 */
function Stale({ error, ts, onRetry, children }: {
  error: unknown; ts: number | null | undefined; onRetry?: () => void; children: React.ReactNode;
}) {
  if (error === null) return <>{children}</>;
  return (
    <div className="sh-stale" data-stale="true">
      <div className="cfg-notice cfg-notice--warn sh-error sh-stale__note" role="alert">
        <strong className="sh-stale__label">{STALE_LABEL}</strong>
        <span>{staleText(ts, error)}</span>
        {onRetry && errorInfo(error).retry && <button type="button" className="diag-btn cfg-btn" onClick={onRetry}>Erneut versuchen</button>}
      </div>
      {children}
    </div>
  );
}

/** A mode; any other than "observe" says next to it that nothing runs anyway. */
function ModeValue({ mode, strong }: { mode: string | null | undefined; strong?: boolean }) {
  const { released } = useContext(ShCtx);
  if (!mode) return <Unknown />;
  return (
    <>
      {strong ? <strong>{modeText(mode)}</strong> : modeText(mode)}
      {needsModeNote(mode) && !released && <span className="sh-note" data-note="mode"> – {MODE_NOTE}</span>}
    </>
  );
}

/** A hold; a reason that speaks of an action's outcome gets one line that this version ran none. */
function HoldValue({ hold, prefix = '' }: { hold: Hold; prefix?: string }) {
  return (
    <>
      <span className="sh-warn">{prefix}{holdText(hold)}</span>
      {hold.reason !== null && OUTCOME_HOLDS.includes(hold.reason) && (
        <span className="sh-note sh-note--line" data-note="hold">{HOLD_OUTCOME_NOTE}</span>
      )}
    </>
  );
}

/** A list the server may leave out (undefined: unknown) or send empty ("none"). */
function Changes({ changes, none }: { changes: Change[] | undefined; none: string }) {
  if (changes === undefined) return <Unknown why="nicht in der Antwort" />;
  if (!changes.length) return <span className="sh-muted">{none}</span>;
  return <ul className="sh-reasons">{changes.map((c, i) => <li key={i}>{changeText(c)}</li>)}</ul>;
}

/** An optional code: missing is unknown, an explicit null is `none`. */
function OptText({ value, none, text }: { value: Opt<string>; none: string; text: (c: string) => string }) {
  if (value === undefined) return <Unknown why="nicht in der Antwort" />;
  if (value === null) return <>{none}</>;
  return <>{text(value)}</>;
}

function Fact({ name, children }: { name: string; children: React.ReactNode }) {
  return (
    <div className="sh-fact">
      <dt><TermLabel text={name} /></dt>
      <dd>{children}</dd>
    </div>
  );
}

// ── The notice at the top (every state) ──────────────────────────────────

export function ObserveNotice({ overview }: { overview: Overview | null }) {
  // no answer yet (loading, error): the latch is UNKNOWN, neither "shut" nor "open" (nothing is offered either way)
  if (overview === null) {
    return (
      <div className="cfg-notice cfg-notice--info sh-observe" role="note" data-latch="unknown">
        <strong>{LATCH_UNKNOWN_TITLE}</strong>
        <span>{LATCH_UNKNOWN_TEXT}</span>
      </div>
    );
  }
  // the server's word on the latch decides; a missing or odd value counts as shut
  const released = isReleased(overview);
  const mixed = overview !== null && !released && (overview.writePathReleased === true || overview.writePath === true);
  return (
    <div className={`cfg-notice cfg-notice--${released ? 'warn' : 'info'} sh-observe`} role="note" data-latch={released ? 'open' : 'shut'}>
      <strong>{released ? RELEASED_TITLE : OBSERVE_TITLE}</strong>
      <span>{released ? RELEASED_TEXT : OBSERVE_TEXT}</span>
      {mixed && (
        <span className="sh-observe__other">
          Der Server meldet einen gemischten Stand (freigeschaltet {yesNo(overview.writePathReleased)}, Schreibweg {yesNo(overview.writePath)}).
          Dieser Tab zeigt deshalb nur an.
        </span>
      )}
    </div>
  );
}

export function Frame({ loading, onRefresh, overview, live, notice = null, children }: {
  loading: boolean; onRefresh: () => void; overview: Overview | null; live?: string | null; notice?: React.ReactNode; children: React.ReactNode;
}) {
  return (
    <div className="cfg wifi sh">
      <style>{configCSS}</style>
      <style>{wifiCSS}</style>
      <style>{shCSS}</style>
      <div className="cfg-header">
        <span className="view-title">{TAB_TITLE}</span>
        <button type="button" className="diag-btn cfg-btn cfg-header__refresh" disabled={loading} onClick={onRefresh}>
          Aktualisieren
        </button>
      </div>
      <ObserveNotice overview={overview} />
      {/* results of a change are read out (polite); the region is always there so a new text is announced */}
      <div className="sh-live" role="status" aria-live="polite" aria-atomic="true">{live ?? ''}</div>
      {notice}
      {overview?.generatedAt != null && <div className="cfg-hint sh-stand">{standText(overview.generatedAt)}</div>}
      {children}
    </div>
  );
}

export function OffBox() {
  return (
    <div className="cfg-notice cfg-notice--info sh-off" role="status">
      <strong>{OFF_TITLE}</strong>
      <span>{OFF_HOW}</span>
    </div>
  );
}

// ── Records that need a person (MANUAL_RECOVERY_REQUIRED) ────────────────

/** Unmistakable, above everything else: a record ended without a sure result. */
export function ManualAlert({ ov }: { ov: Overview }) {
  const n = manualCount(ov);
  if (n === null) {
    // the count is missing or unreadable: never silent, it may be one or more
    return (
      <div className="cfg-notice cfg-notice--warn sh-manual" role="note" data-manual="unknown">
        <strong><span aria-hidden="true">⚠ </span>{MANUAL_TITLE}: Anzahl unbekannt</strong>
        <span>{MANUAL_UNKNOWN_TEXT}</span>
      </div>
    );
  }
  if (n === 0) return null;
  return (
    <div className="cfg-notice cfg-notice--error sh-manual" role="alert" data-manual={n}>
      <strong><span aria-hidden="true">⚠ </span>{MANUAL_TITLE}</strong>
      <span>{manualText(n)}</span>
    </div>
  );
}

// ── Overview ─────────────────────────────────────────────────────────────

export function OverviewSection({ ov, masked }: { ov: Overview; masked: boolean }) {
  const summary = stateSummary(ov);
  const counts = summary.counts;
  const odd = unknownStates(ov);
  const unknownText = `unbekannt: ${summary.unknown.map(stateText).join(', ')}`;
  return (
    <section className="cfg-section sh-section" aria-labelledby="sh-overview">
      <h3 className="cfg-section__title" id="sh-overview">Übersicht</h3>
      <ul className="sh-tiles">
        {tiles(ov).map(t => (
          <li key={t.id} className={`sh-tile${t.value === null ? ' sh-tile--unknown' : ''}`} data-tile={t.id}>
            <span className="sh-tile__value">{t.value === null ? UNKNOWN : t.value}</span>
            <span className="sh-tile__label">{t.label}</span>
            <span className="sh-tile__note">{t.note}</span>
          </li>
        ))}
      </ul>
      <dl className="sh-facts">
        <Fact name="Letzte Aktivität">
          {ov.lastActivity !== null ? <Time ts={ov.lastActivity} /> : <Unknown why="noch kein Datensatz" />}
          {masked && ov.lastActivity !== null && <span className="sh-muted"> (auf die Minute)</span>}
        </Fact>
        <Fact name="Datensätze gespeichert">{countText(ov.counts.total)}</Fact>
        <Fact name="Router">
          {countText(ov.counts.routers)}
          {ov.counts.routersHeld === null ? ', davon gesperrt: unbekannt' : ov.counts.routersHeld > 0 ? `, davon gesperrt: ${ov.counts.routersHeld}` : ''}
        </Fact>
        {!masked && <Fact name="Wartende Vorfälle">{ov.pendingIncidents === null ? <Unknown /> : `${ov.pendingIncidents} (warten, bis ihr Router frei ist)`}</Fact>}
        <Fact name="Nach Zustand">
          {/* "alle anderen: 0" and "in keinem Zustand" only when all 17 states were read; the rest is named as unknown */}
          {summary.unknown.length === ALL_STATES.length
            ? <Unknown why={summary.unreadable > 0 ? 'keine Zahl lesbar' : 'Zahl vom Server nicht geliefert'} />
            : counts.length > 0
              ? (
                <span>
                  {counts.map(c => `${stateText(c.state)}: ${c.n}`).join(' · ')}{' '}
                  {summary.complete
                    ? <span className="sh-muted">(alle anderen: 0)</span>
                    : <span className="sh-warn" data-note="states-unknown">({unknownText})</span>}
                </span>
              )
              : summary.complete
                ? odd.every(o => o.n === 0) && <span className="sh-muted">in keinem Zustand ein Datensatz</span>
                : <span className="sh-warn" data-note="states-unknown">{unknownText}</span>}
          {summary.unreadable > 0 && (
            <span className="sh-warn sh-note--line" data-note="states-unreadable">
              {summary.unreadable === 1 ? '1 Zahl nach Zustand nicht lesbar' : `${summary.unreadable} Zahlen nach Zustand nicht lesbar`}
              {' '}(keine ganze Zahl ab 0 oder kein gültiger Zustand); sie {summary.unreadable === 1 ? 'wird' : 'werden'} nicht angezeigt.
            </span>
          )}
          {odd.length > 0 && (
            <span className="sh-warn sh-note--line" data-note="unknown-states">
              Zustände, die dieser Tab nicht kennt (roh vom Server): {odd.map(o => `${o.state}: ${o.n}`).join(' · ')}
            </span>
          )}
        </Fact>
      </dl>
      <div className="cfg-hint sh-rollback" role="note">
        {ov.automaticRollback === 'not_available' ? ROLLBACK_LINE : `Automatischer Rollback: ${ov.automaticRollback ?? UNKNOWN} (vom Server gemeldet).`}
      </div>
      {masked && <div className="cfg-hint sh-masked" role="note">{MASKED_TEXT}</div>}
    </section>
  );
}

// ── Routers and modes ────────────────────────────────────────────────────

const SWITCHABLE: { mode: 'observe' | 'approval'; label: string }[] = [
  { mode: 'observe', label: 'Beobachten' },
  { mode: 'approval', label: 'Freigabe' },
];

/** The mode of one router: two buttons, each opens the confirmation dialog (nothing is sent before it). */
function ModeSwitch({ r, name }: { r: RouterRow; name: string }) {
  const { controls } = useContext(ShCtx);
  if (!controls || r.released === false) return null;
  // only a running request disables: the modal dialog covers the buttons anyway, and the
  // button that opened it keeps its focus, so the focus can return to it (ConfirmDialog)
  const busy = controls.flow.busy;
  return (
    <div className="sh-modeswitch" role="group" aria-label={`Modus von ${name} ändern`}>
      {SWITCHABLE.map(m => {
        const current = r.configuredMode === m.mode;
        return (
          <button key={m.mode} type="button" className={`diag-btn cfg-btn sh-action${current ? ' active' : ''}`}
            aria-pressed={current} disabled={busy || current}
            onClick={() => controls.onOpen({ kind: 'mode', routerId: r.routerId, mode: m.mode })}>
            {m.label}
          </button>
        );
      })}
    </div>
  );
}

/**
 * One admin step (C2-H): a button that only opens the confirmation dialog,
 * shown only with controls (latch open, admin, login session).
 */
function StepButton({ target, children, hint }: { target: DialogTarget; children: React.ReactNode; hint?: string }) {
  const { controls } = useContext(ShCtx);
  if (!controls) return null;
  return (
    <div className="sh-actions" data-step={target.kind}>
      <button type="button" className="diag-btn cfg-btn sh-action" disabled={controls.flow.busy}
        onClick={() => controls.onOpen(target)}>
        {children}
      </button>
      {hint && <span className="sh-muted">{hint}</span>}
    </div>
  );
}

function RouterCard({ r, ov, settings }: { r: RouterRow; ov: Overview; settings: Settings | null }) {
  const why = modeWhy(r, ov);
  const allow = settings?.routers[r.routerId]?.allowlist ?? null;
  const name = routerName(r.routerId, ov);
  return (
    <li className="sh-card" data-router={r.routerId}>
      <h4 className="sh-card__title" title={r.routerId}>{name}</h4>
      <dl className="sh-facts">
        <Fact name="Eingestellt"><ModeValue mode={r.configuredMode} /></Fact>
        <Fact name="Gilt jetzt">
          <ModeValue mode={r.effectiveMode} strong />
          {why && <span className="sh-muted"> ({why})</span>}
        </Fact>
        <Fact name="Gesperrt">
          {r.held === null ? <Unknown /> : r.held
            ? (r.hold ? <HoldValue hold={r.hold} /> : <span className="sh-warn">ja (Sperre der Flotte)</span>)
            : 'nein'}
        </Fact>
        <Fact name="Geladen">{r.loaded === null ? <Unknown /> : r.loaded ? 'ja' : 'nein (nur gespeicherte Datensätze)'}</Fact>
        <Fact name="Offene Datensätze">{countText(r.open)}</Fact>
        {allow !== null && allow.length > 0 && (
          <Fact name="Allowlist">{allow.map(a => `${actionText(a.actionType)} bis ${riskView(a.maxRisk).label}`).join(' · ')}</Fact>
        )}
      </dl>
      <ModeSwitch r={r} name={name} />
      {r.held === true && r.hold && r.hold.fleet !== true && (
        <StepButton target={{ kind: 'hold_release', routerId: r.routerId }}>Sperre aufheben …</StepButton>
      )}
    </li>
  );
}

export function RoutersSection({ ov, settings }: { ov: Overview; settings: Settings | null }) {
  const routers = ov.routers;
  const f = ov.fleet;
  return (
    <section className="cfg-section sh-section" aria-labelledby="sh-routers">
      <h3 className="cfg-section__title" id="sh-routers">Router und Modus</h3>
      <dl className="sh-facts sh-fleet">
        <Fact name="Flotte pausiert">
          {f.paused === null ? <Unknown /> : f.paused
            ? <span className="sh-warn">
                ja – {reasonText(f.pauseReason)}{f.pauseRemainingS !== null ? ` – endet in ${durationText(f.pauseRemainingS)}` : ''}
              </span>
            : 'nein'}
        </Fact>
        <Fact name="Flotte gesperrt">
          {f.held === null ? <Unknown /> : f.held
            ? (f.hold ? <HoldValue hold={f.hold} prefix="ja – " /> : <span className="sh-warn">ja</span>)
            : 'nein'}
        </Fact>
      </dl>
      {f.held === true && <StepButton target={{ kind: 'fleet_release' }}>Sperre der Flotte aufheben …</StepButton>}
      {ov.routersUnreadable > 0 && (
        <div className="cfg-notice cfg-notice--warn sh-error" role="alert" data-notes="routers">
          {ov.routersUnreadable === 1
            ? '1 Router-Zeile nicht lesbar (in der Antwort, aber ohne gültige Kennung oder Form; sie wird nicht angezeigt).'
            : `${ov.routersUnreadable} Router-Zeilen nicht lesbar (in der Antwort, aber ohne gültige Kennung oder Form; sie werden nicht angezeigt).`}
        </div>
      )}
      {routers === null
        ? <div className="cfg-notice cfg-notice--warn sh-error" role="alert" data-missing="routers">{ROUTERS_MISSING_TEXT}</div>
        : routers.length === 0
        ? (ov.routersUnreadable > 0 ? null : <div className="cfg-hint">Kein Router in Self-Healing bekannt.</div>)
        : <ul className="sh-cards">{routers.map(r => <RouterCard key={r.routerId} r={r} ov={ov} settings={settings} />)}</ul>}
    </section>
  );
}

// ── Breakers, holds, fleet pause (heal_escalation) ───────────────────────

export function EscalationSection({ esc }: { esc: Escalation }) {
  const { ov } = useContext(ShCtx);
  const f = esc.fleet;
  return (
    <section className="cfg-section sh-section" aria-labelledby="sh-escalation">
      <h3 className="cfg-section__title" id="sh-escalation"><TermLabel text="Schutzschalter und Sperren" /></h3>
      <dl className="sh-facts">
        <Fact name="Schutzschalter offen">
          {esc.breakersOpen === null ? <Unknown /> : esc.breakersOpen > 0
            ? <span className="sh-warn">{esc.breakersOpen} – nur ein Administrator schließt sie</span> : '0'}
          {esc.breakersHalfOpen !== null && esc.breakersHalfOpen > 0 && <span className="sh-muted"> · halb offen (auf Probe): {esc.breakersHalfOpen}</span>}
        </Fact>
        <Fact name="Flottenpause">
          {f.paused === null ? <Unknown /> : f.paused
            ? <span className="sh-warn">ja – {reasonText(f.cause)}{f.endUnknown ? ' – Ende unbekannt' : f.remainingS !== null ? ` – endet in ${durationText(f.remainingS)}` : ''}</span>
            : 'nein'}
        </Fact>
        <Fact name="Fehlschläge der Flotte (24 h)">
          {f.failures24h === null ? <Unknown /> : `${f.failures24h}${f.threshold !== null ? ` von ${f.threshold} bis zur Pause` : ''}`}
        </Fact>
      </dl>
      {esc.items.length === 0
        ? <div className="cfg-hint">Nichts wartet auf einen Administrator.</div>
        : (
          <ul className="sh-escalation">
            {esc.items.map((i, n) => (
              <li key={`${i.kind}-${i.routerId}-${i.actionId}-${n}`} className="sh-escalation__item" data-kind={i.kind ?? 'unknown'}>
                <strong>{escalationText(i.kind)}</strong>
                <span>{i.routerId ? routerName(i.routerId, ov) : 'Flotte'}{i.actionType ? ` · ${actionText(i.actionType)}` : ''}</span>
                <span className="sh-muted">{reasonText(i.cause)}{i.remainingS !== null ? ` · endet in ${durationText(i.remainingS)}` : ''}</span>
                {i.kind === 'breaker_open' && i.routerId && i.actionType && i.component && (
                  <StepButton target={{ kind: 'breaker_ack', routerId: i.routerId, actionType: i.actionType, component: i.component }}>
                    Schutzschalter bestätigen …
                  </StepButton>
                )}
              </li>
            ))}
          </ul>
        )}
      {esc.itemsDropped !== null && esc.itemsDropped > 0 && (
        <div className="cfg-hint sh-warn" role="note">{esc.itemsDropped} weitere Einträge nicht angezeigt (Obergrenze der Antwort).</div>
      )}
    </section>
  );
}

// ── Records ──────────────────────────────────────────────────────────────

const SHOW: { id: ListFilter; label: string }[] = [
  { id: 'all', label: 'Alle' },
  { id: 'open', label: 'Offen' },
  { id: 'closed', label: 'Abgeschlossen' },
];

function RecordRow({ row, open, onToggle, children }: {
  row: ActionRow; open: boolean; onToggle: () => void; children?: React.ReactNode;
}) {
  const { ov } = useContext(ShCtx);
  const st = stateView(row.state);
  const risk = riskView(row.riskClass);
  const dec = outcomeView(row.decision);
  return (
    <li className={`sh-record${open ? ' sh-record--open' : ''}`} data-action={row.actionId}>
      <div className="sh-row">
        <span className="sh-row__time"><Time ts={row.createdAt} /></span>
        <span className="sh-row__state"><Badge tone={st.tone}>{st.label}</Badge></span>
        <span className="sh-row__main">
          <span className="sh-row__title">{incidentText(row.incidentType)}</span>
          <span className="sh-row__meta">
            {routerName(row.routerId, ov)} · Ursache: {causeText(row.causeCode)}
            {row.causeLevel ? ` (${causeLevelText(row.causeLevel)})` : ''}
          </span>
        </span>
        <span className="sh-row__decision">
          <Badge tone={dec.tone}>{dec.label}</Badge>
          <span className="sh-muted"> {actionText(row.actionType)}</span>
        </span>
        <span className="sh-row__risk"><Badge tone={risk.tone}>{risk.label}</Badge></span>
        <span className="sh-row__open">
          <button type="button" className="diag-btn cfg-btn sh-toggle" aria-expanded={open} onClick={onToggle}>
            {open ? 'Details schließen' : 'Details anzeigen'}
          </button>
        </span>
      </div>
      {open && children}
    </li>
  );
}

export interface ListProps {
  list: ActionList | null;
  listError: unknown;
  ov: Overview;
  filters: ListFilters;
  selected: string | null;
  onFilters: (f: ListFilters) => void;
  onSelect: (id: string | null) => void;
  onRetry: () => void;
  detail?: React.ReactNode;
}

export function RecordsSection({ list, listError, ov, filters, selected, onFilters, onSelect, onRetry, detail }: ListProps) {
  const rows = list ? filterRows(list.actions, filters) : [];
  const routers = list ? routerIdsOf(list.actions, ov) : [];
  const cut = list ? cutText(list) : null;
  const notes = list ? listNotes(list) : [];
  const noteBox = notes.length > 0 && (
    <div className="cfg-notice cfg-notice--warn sh-error" role="alert" data-notes="list">
      {notes.map(n => <span key={n}>{n}</span>)}
    </div>
  );
  const body = (() => {
    if (list === null) {
      if (listError !== null) return <ErrorBox error={listError} of="list" onRetry={onRetry} />;
      return <Spinner text={LOADING_TEXT} />;
    }
    if (isEmptyList(list)) {
      return (
        <div className="cfg-empty sh-empty" role="status">
          <strong>{EMPTY_TITLE}</strong>
          <span>{EMPTY_TEXT}</span>
        </div>
      );
    }
    if (list.actions.length === 0) {
      // no readable row, but the answer is not "nothing there": never the calm empty state
      return (
        <div className="cfg-notice cfg-notice--warn sh-error" role="alert" data-empty="unreadable">
          <strong>Keine lesbaren Datensätze in der Antwort.</strong>
          {notes.map(n => <span key={n}>{n}</span>)}
        </div>
      );
    }
    return (
      <>
        {noteBox}
        {rows.length === 0
          ? <div className="cfg-empty sh-empty">Keine Datensätze mit diesem Filter.</div>
          : (
            <ol className="sh-records">
              {rows.map(r => (
                <RecordRow key={r.actionId} row={r} open={selected === r.actionId}
                  onToggle={() => onSelect(selected === r.actionId ? null : r.actionId)}>
                  {detail}
                </RecordRow>
              ))}
            </ol>
          )}
        {cut && <div className="cfg-hint" role="note">{cut}</div>}
      </>
    );
  })();
  return (
    <section className="cfg-section sh-section" aria-labelledby="sh-records">
      <h3 className="cfg-section__title" id="sh-records">Datensätze</h3>
      <div className="cfg-hint">
        Ein Datensatz je Wurzelvorfall und Router, neueste zuerst.
        {isReleased(ov) ? '' : ' Solange Reparaturen nicht freigeschaltet sind, bleiben offene Datensätze bei „Vorgeschlagen“.'}
      </div>
      {/* the filters and the rows are one block: marked as outdated together after a failed refresh */}
      <Stale error={list !== null ? listError : null} ts={list?.generatedAt} onRetry={onRetry}>
        {list !== null && list.actions.length > 0 && (
          <div className="sh-filters" role="group" aria-label="Filter der Datensätze">
            <div className="sh-chips">
              {SHOW.map(s => <Chip key={s.id} on={filters.show === s.id} onClick={() => onFilters({ ...filters, show: s.id })}>{s.label}</Chip>)}
            </div>
            {routers.length > 1 && (
              <label className="sh-field">
                <span className="sh-field__name">Router</span>
                <select value={filters.routerId ?? ''} onChange={e => onFilters({ ...filters, routerId: e.target.value || null })}>
                  <option value="">Alle Router</option>
                  {routers.map(id => <option key={id} value={id}>{routerName(id, ov)}</option>)}
                </select>
              </label>
            )}
          </div>
        )}
        {body}
      </Stale>
    </section>
  );
}

// ── Detail of one record ─────────────────────────────────────────────────

function GateBlock({ gate }: { gate: Gate | null }) {
  if (!gate) return <Fact name="Erlaubnis"><Unknown why="keine Antwort des Gates" /></Fact>;
  return (
    <>
      <Fact name="Erlaubnis">{permissionText(gate.permission)}</Fact>
      <Fact name="Geltender Modus"><ModeValue mode={gate.effectiveMode} /></Fact>
      <Fact name="Ausführbar jetzt">{gate.executableNow === true ? 'ja' : gate.executableNow === false ? 'nein' : <Unknown />}</Fact>
      <Fact name="Gründe des Gates"><Reasons codes={gate.reasons} empty="keine genannt" /></Fact>
    </>
  );
}

function ScoreLines({ policy }: { policy: Policy }) {
  if (!policy.contributions.length) return null;
  return (
    <ul className="sh-score">
      {policy.contributions.map((c, i) => (
        <li key={`${c.factor}-${i}`}>
          <span className="sh-score__factor">{reasonText(c.factor)}</span>
          <span className="sh-score__points">{pointsText(c.points)}</span>
          <span className="sh-score__reason">{reasonText(c.reason)}</span>
        </li>
      ))}
    </ul>
  );
}

function PolicyBlock({ policy }: { policy: Policy }) {
  const risk = riskView(policy.riskClass);
  const impact = impactLines(policy.impact);
  return (
    <>
      <Fact name="Ergebnis"><Badge tone={outcomeView(policy.outcome).tone}>{outcomeView(policy.outcome).label}</Badge></Fact>
      <Fact name="Begründung"><Reasons codes={whyCodes(policy)} empty="keine genannt" /></Fact>
      <Fact name="Konfidenz">{policy.scoreTotal === null ? <Unknown /> : `${policy.scoreTotal} von 100`}</Fact>
      <Fact name="Risiko">
        <Badge tone={risk.tone}>{risk.label}</Badge>
        {policy.riskAssessed === false && <span className="sh-warn"> nicht bewertet</span>}
        <Reasons codes={policy.riskReasons} empty="keine Risikogründe genannt" />
        {policy.riskMissing.length > 0 && <span className="sh-muted">Fehlende Angaben: {policy.riskMissing.map(factText).join(', ')}</span>}
        {policy.riskMissing.includes(SECURITY_FACT) && (
          <span className="sh-warn sh-note--line" data-note="security-center">{SECURITY_UNKNOWN_TEXT}</span>
        )}
      </Fact>
      {impact.length > 0 && (
        <Fact name="Erwartete Auswirkung">
          <ul className="sh-reasons">{impact.map(l => <li key={l.key}>{l.label}: {l.value === UNKNOWN ? <Unknown /> : l.value}</li>)}</ul>
        </Fact>
      )}
      {policy.recovery && (
        <Fact name="Wiederherstellung">
          {reasonText(policy.recovery.statement)}
          {/* the rollback kind only when the statement does not already say it (read_only / read_only_nothing_changes) */}
          {policy.recovery.rollback && !(policy.recovery.statement ?? '').startsWith(policy.recovery.rollback) && (
            <span className="sh-muted"> ({reasonText(policy.recovery.rollback)})</span>
          )}
        </Fact>
      )}
    </>
  );
}

/** `candidate`: null when the plan's explanation names none; `unknownWhy`: the plan or its explanation is missing. */
export function CandidateBlock({ candidate, unknownWhy }: { candidate: Candidate | null; unknownWhy?: string }) {
  if (unknownWhy) {
    return (
      <div className="sh-candidate sh-candidate--none" data-candidate="unknown">
        <h5 className="sh-sub">{CANDIDATE_LABEL}</h5>
        <p className="sh-p"><Unknown why={unknownWhy} /></p>
      </div>
    );
  }
  if (!candidate) {
    return (
      <div className="sh-candidate sh-candidate--none" data-candidate="none">
        <h5 className="sh-sub">{CANDIDATE_LABEL}</h5>
        <p className="sh-p">{NO_CANDIDATE_TEXT}</p>
      </div>
    );
  }
  return (
    <div className="sh-candidate" data-candidate={candidate.actionType ?? 'unknown'}>
      <h5 className="sh-sub">
        <span className="cfg-badge cfg-badge--warn sh-candidate__label">{CANDIDATE_LABEL}</span>{' '}
        {actionText(candidate.actionType)}
      </h5>
      <p className="sh-p sh-muted">{CANDIDATE_NOTE}</p>
      {candidate.error ? (
        <p className="sh-p sh-warn">Die Bewertung des Kandidaten ist gescheitert ({candidate.error}). Am Datensatz ändert das nichts.</p>
      ) : (
        <dl className="sh-facts">
          <Fact name="Playbook">
            <OptText value={candidate.playbookId} none="keines"
              text={id => `${playbookText(id)}${candidate.playbookVersion !== null ? ` (Fassung ${candidate.playbookVersion})` : ''}`} />
          </Fact>
          {candidate.policy ? <PolicyBlock policy={candidate.policy} /> : <Fact name="Ergebnis">{outcomeView(candidate.outcome).label}</Fact>}
          <Fact name="Geplante Änderung (nicht ausgeführt)"><Changes changes={candidate.plannedChanges} none="keine" /></Fact>
          <GateBlock gate={candidate.gate} />
          {candidate.facts && candidate.facts.unknown.length > 0 && (
            <Fact name="Nicht bekannte Fakten">{candidate.facts.unknown.map(factText).join(', ')}</Fact>
          )}
        </dl>
      )}
      {candidate.policy && candidate.policy.contributions.length > 0 && (
        <>
          <h5 className="sh-sub">Beiträge zur Konfidenz</h5>
          <ScoreLines policy={candidate.policy} />
        </>
      )}
    </div>
  );
}

function Blockers({ plan, recordState }: { plan: Plan; recordState: string | null }) {
  const { planning, codes, unreadable } = blockersView(plan, recordState);
  return (
    <>
      {/* outside the planning the plan is never executable: the line would say nothing */}
      {planning && <p className="sh-p">
        Ausführbar: <strong>{plan.executable === true ? 'ja' : plan.executable === false ? 'nein' : UNKNOWN}</strong>
      </p>}
      {codes === undefined
        ? <Unknown why="nicht in der Antwort" />
        : <Reasons codes={codes} empty={unreadable > 0 ? 'Kein lesbarer Blocker.' : 'Der Server nennt nichts, das sperrt.'} />}
      {unreadable > 0 && (
        <span className="sh-warn sh-note--line" data-note="blockers-unreadable">
          {unreadable === 1 ? '1 Blocker nicht lesbar' : `${unreadable} Blocker nicht lesbar`} (kein gültiger Code; nicht angezeigt).
        </span>
      )}
    </>
  );
}

function ExplanationBlock({ explanation }: { explanation: Explanation | null }) {
  if (!explanation) return <Unknown why="keine Erklärung vom Server" />;
  return (
    <dl className="sh-facts">
      {explanation.policy ? <PolicyBlock policy={explanation.policy} /> : <Fact name="Richtlinie"><Unknown why="keine Entscheidung der Richtlinie" /></Fact>}
      <GateBlock gate={explanation.gate} />
      {explanation.facts && (
        <Fact name="Nicht bekannte Fakten">
          {explanation.facts.unknown.length ? explanation.facts.unknown.map(factText).join(', ') : <span className="sh-muted">keine</span>}
          <span className="sh-muted"> (bekannt: {explanation.facts.known.length})</span>
        </Fact>
      )}
    </dl>
  );
}

/** One check of a preflight: name, status as text and mark (never colour alone), reason. */
function CheckLine({ check, status, reason, blocks }: { check: string | null; status: string | null; reason: string | null; blocks?: boolean | null }) {
  const v = checkStatusView(status);
  return (
    <li className="sh-check" data-status={status ?? 'unknown'}>
      <span className={`sh-check__mark sh-check__mark--${v.tone}`} aria-hidden="true">{v.mark}</span>
      <span>
        {checkIdText(check)}: <strong className={`sh-tone--${v.tone}`}>{v.label}</strong>
        {reason ? ` – ${reasonText(reason)}` : ''}
        {blocks === true && <span className="sh-warn"> (sperrt)</span>}
      </span>
    </li>
  );
}

/** The plan's preflight (what the 13 checks would say now). */
function PlanPreflightBlock({ pre }: { pre: Opt<PlanPreflight> }) {
  if (pre === undefined) return <Unknown why="nicht in der Antwort" />;
  if (pre === null) return <span className="sh-muted">Der Plan enthält keine Vorabprüfung.</span>;
  const verdict = preflightVerdictView(pre.verdict);
  return (
    <div className="sh-preflight" data-verdict={pre.verdict ?? 'unknown'}>
      <p className="sh-p">
        Ergebnis: <strong className={`sh-tone--${verdict.tone}`}><span aria-hidden="true">{verdict.mark} </span>{verdict.label}</strong>
        {pre.reason ? ` – ${reasonText(pre.reason)}` : ''}
      </p>
      {pre.blocking.length > 0 && (
        <>
          <h6 className="sh-sub">Sperrende Gründe</h6>
          <Reasons codes={pre.blocking} empty="keine" />
        </>
      )}
      {pre.checks.length > 0 && (
        <ul className="sh-checks">
          {pre.checks.map((c, i) => <CheckLine key={`${c.check}-${i}`} check={c.check} status={c.status} reason={c.reason} blocks={c.blocks} />)}
        </ul>
      )}
    </div>
  );
}

/**
 * A repair that waits for an administrator: everything the decision needs
 * (router, action, why, preflight, backup, what happens, no rollback). The
 * buttons only open the confirmation dialog.
 */
export function ApprovalPanel({ a, controls, plan = null }: { a: RecordDetail; controls: Controls | null; plan?: Plan | null }) {
  const { ov } = useContext(ShCtx);
  const ticket = a.approvalBindingHash !== null && a.stateFingerprint !== null;
  const busy = controls ? controls.flow.busy : true;
  // C2-H: what stops the execution anyway (breaker, hold, fleet pause …): no approve button, the reason as text
  const stoppers = executionStoppers(plan, a, ov);
  return (
    <div className="sh-block sh-approval" data-approval={a.actionId}>
      <h4 className="sh-block__title">Wartet auf deine Freigabe</h4>
      <ApprovalFacts a={a} ov={ov} />
      {controls && (
        <div className="sh-actions">
          {stoppers.length === 0 && (
            <button type="button" className="diag-btn cfg-btn sh-action sh-action--primary" disabled={busy || !ticket}
              onClick={() => controls.onOpen({ kind: 'approve', actionId: a.actionId, bindingHash: a.approvalBindingHash, fingerprint: a.stateFingerprint })}>
              Freigeben …
            </button>
          )}
          <button type="button" className="diag-btn cfg-btn sh-action" disabled={busy}
            onClick={() => controls.onOpen({ kind: 'reject', actionId: a.actionId })}>
            Ablehnen …
          </button>
          {!ticket && stoppers.length === 0 && <span className="sh-warn">Die Freigabe-Daten fehlen in der Antwort: Freigeben ist nicht möglich.</span>}
        </div>
      )}
      {controls && noticeInDetail(controls.flow.result, a.actionId) && controls.flow.result?.step === 'approve' && (
        <FlowNotice controls={controls} place="detail" />
      )}
      {controls && stoppers.length > 0 && (
        <div className="cfg-notice cfg-notice--warn sh-error" role="note" data-stoppers={stoppers.join(' ')}>
          <strong><span aria-hidden="true">⚠ </span>{STOPPED_TITLE}</strong>
          <ul className="sh-reasons">{stoppers.map(c => <li key={c}>{reasonText(c)}</li>)}</ul>
          <span className="sh-muted">{STOPPED_HINT}</span>
        </div>
      )}
    </div>
  );
}

function ApprovalFacts({ a, ov }: { a: RecordDetail; ov: Overview | null }) {
  const failed = (a.preflight ?? []).filter(c => c.outcome !== 'pass' && c.outcome !== 'not_applicable' && c.check !== 'approval_valid');
  return (
    <dl className="sh-facts">
      <Fact name="Router">{routerName(a.routerId, ov)}</Fact>
      <Fact name="Aktion">{actionText(a.actionType)}</Fact>
      <Fact name="Anlass">
        {incidentText(a.incidentType)} <span className="sh-muted">({a.incidentId ?? UNKNOWN})</span>
        {a.cause ? <span> · Ursache: {causeText(a.cause.code)}</span> : null}
      </Fact>
      <Fact name="Vorabprüfung">
        {a.preflight === null ? <Unknown why="vom Server nicht geliefert" />
          : a.preflight.length === 0 ? <Unknown why="keine Prüfung gespeichert" />
          : failed.length === 0
            ? <span><span aria-hidden="true">✓ </span>alle Prüfungen bestanden (bis auf die Freigabe selbst)</span>
            : <span className="sh-warn"><span aria-hidden="true">? </span>{failed.length} Prüfung(en) nicht bestanden oder unbekannt – siehe unten</span>}
      </Fact>
      <Fact name="Sicherung">{backupText(a.backupVersionId, a.backupReason)}</Fact>
      <Fact name="Was passiert">{whatHappensText(a.actionType, a.params)}</Fact>
      {staticDnsHint(a) && <Fact name="Nicht sichtbar"><span data-hint="static-dns">{STATIC_DNS_TEXT}</span></Fact>}
      <Fact name="Rollback"><span className="sh-warn">{NO_ROLLBACK_TEXT}</span></Fact>
      <Fact name="Freigabe gültig bis">{a.approvalExpiresAt !== null ? <Time ts={a.approvalExpiresAt} /> : <Unknown />}</Fact>
    </dl>
  );
}

export const VERIFYING_TITLE = 'Nachprüfung läuft';
export const VERIFYING_NO_WINDOW = 'Das Messfenster beginnt beim nächsten Prüftakt; ein Urteil gibt es frühestens 10 Minuten danach.';
export const VERIFYING_NO_BEFORE = 'Ohne Vorher-Messung ist kein Vergleich möglich: Die Nachprüfung endet ohne klares Ergebnis.';
export const VERIFYING_HINT = 'Geprüft wird alle 5 Minuten; ein behobener Vorfall zählt erst, wenn er 5 Minuten behoben bleibt. Nur ein anhaltender Ausfall von Router oder WAN wird früher beurteilt.';
const VERIFYING_SHORT = 'läuft, noch kein Urteil';

/** The running verification: what is known, instead of its still empty result. */
function VerifyingPanel({ a }: { a: RecordDetail }) {
  const v = verifyingView(a);
  if (v === null) return null;
  return (
    <div className="sh-block" role="status" data-verifying={a.actionId}>
      <h4 className="sh-block__title">
        {VERIFYING_TITLE}{v.earliestAt !== null && <>, Urteil frühestens <Time ts={v.earliestAt} /></>}
      </h4>
      <dl className="sh-facts">
        <Fact name="Nachprüfung begonnen">
          <Time ts={v.startedAt} />
          {v.safetyStartedAt !== null && <span className="sh-muted"> (Sicherheitsuhr: <Time ts={v.safetyStartedAt} />)</span>}
        </Fact>
        <Fact name="Vorher-Messung vorhanden">
          {v.hasBefore === null ? <Unknown why="nicht lesbar" /> : v.hasBefore ? 'ja' : <span className="sh-warn">nein</span>}
        </Fact>
      </dl>
      {v.hasBefore === false ? <p className="sh-p sh-warn">{VERIFYING_NO_BEFORE}</p> : (
        <>
          {!v.windowOpen && <p className="sh-p">{VERIFYING_NO_WINDOW}</p>}
          <p className="sh-p sh-muted">{VERIFYING_HINT}</p>
        </>
      )}
    </div>
  );
}

export const PLAN_MISSING_TEXT = 'kein Plan in der Antwort – Erklärung, Kandidat und Blocker sind nicht verfügbar';
export const PLAN_LOADING_TEXT = 'Plan wird geladen …';

export interface DetailProps {
  detail: Detail | null;
  detailError: unknown;
  /** undefined: not loaded yet; null: the server listed no plan for this record. */
  plan: Plan | null | undefined;
  planError: unknown;
  loading: boolean;
  onRetry: () => void;
}

export function DetailPanel({ detail, detailError, plan, planError, loading, onRetry }: DetailProps) {
  // hooks first, before any early return (rules of hooks)
  const { ov, controls } = useContext(ShCtx);
  if (detail === null) {
    return (
      <div className="sh-detail">
        {detailError !== null ? <ErrorBox error={detailError} of="record" onRetry={onRetry} /> : <Spinner text="Datensatz wird geladen …" />}
      </div>
    );
  }
  const a = detail.action;
  const d = a.decisionDetail;
  const ended = a.terminal === true;
  const verified = verificationView(typeof a.verificationResult === 'string' ? a.verificationResult : null);
  const blocked = preflightBlockedView(a);
  const risk = riskView(a.risk?.riskClass ?? null);
  const explanation = plan?.explanation ?? null;
  // what the plan blocks show: an error, loading, no plan, no explanation, or the plan
  const planGap = planError !== null ? 'Plan nicht geladen'
    : plan === undefined ? null
    : plan === null ? PLAN_MISSING_TEXT
    : null;
  return (
    <div className="sh-detail" aria-busy={loading || undefined}>
      <Stale error={detailError} ts={detail.generatedAt} onRetry={onRetry}>

      {a.state === 'manual_recovery_required' && (
        <div className="cfg-notice cfg-notice--error sh-manual" role="alert" data-manual-record={a.actionId}>
          <strong><span aria-hidden="true">⚠ </span>{MANUAL_TITLE}</strong>
          <span>{manualText(1)}</span>
        </div>
      )}
      {blocked !== null && (
        <div className="cfg-notice cfg-notice--error" role="alert" data-preflight-blocked={a.actionId}>
          <strong><span aria-hidden="true">⚠ </span>{PREFLIGHT_BLOCKED_TITLE}</strong>
          {blocked.checks.length === 0
            ? <span>{PREFLIGHT_BLOCKED_NO_REASON}</span>
            : (
              <ul className="sh-checks">
                {blocked.checks.map((c, i) => <CheckLine key={i} check={c.check} status={c.outcome} reason={c.reason} blocks />)}
              </ul>
            )}
        </div>
      )}
      {a.state === 'preflight' && (
        <p className="sh-p sh-muted" role="status" data-preflight-running={a.actionId}>{PREFLIGHT_RUNNING_TEXT}</p>
      )}
      <VerifyingPanel a={a} />
      {a.state === 'waiting_approval' && <ApprovalPanel a={a} controls={controls} plan={plan ?? null} />}
      {a.state !== null && CANCELLABLE.has(a.state) && (
        <StepButton target={{ kind: 'cancel', actionId: a.actionId }}>Vorgang abbrechen …</StepButton>
      )}
      {a.state !== null && ESCALATABLE.has(a.state) && (
        <StepButton target={{ kind: 'escalate', actionId: a.actionId }}>An Handbearbeitung übergeben …</StepButton>
      )}
      {a.state !== null && IN_FLIGHT.has(a.state) && (
        <StepButton target={{ kind: 'release_stuck', actionId: a.actionId }} hint={STUCK_HINT}>Hängenden Vorgang beenden …</StepButton>
      )}
      {a.state === 'proposed' && a.actionType === 'observe.evaluate' && controls && detail.effectiveMode === 'approval' && (
        <div className="sh-block sh-actions">
          <button type="button" className="diag-btn cfg-btn sh-action" disabled={controls.flow.busy}
            onClick={() => controls.onOpen({ kind: 'preflight', actionId: a.actionId })}>
            Vorabprüfung starten …
          </button>
          <span className="sh-muted">Prüft den Router und fordert danach deine Freigabe an; am Router ändert sich dabei nichts.</span>
        </div>
      )}
      {controls && a.state === 'proposed' && noticeInDetail(controls.flow.result, a.actionId) && controls.flow.result?.step === 'preflight' && (
        <FlowNotice controls={controls} place="detail" />
      )}
      {ended && (
        <div className="sh-block" data-end={a.state ?? 'unknown'}>
          <h4 className="sh-block__title">Ergebnis</h4>
          <dl className="sh-facts">
            <Fact name="Endzustand"><Badge tone={stateView(a.state).tone}>{stateText(a.state)}</Badge></Fact>
            <Fact name="Nachprüfung">
              {a.verificationResult === undefined ? <Unknown why="nicht in der Antwort" />
                : a.verificationResult === null ? 'keine Nachprüfung'
                : <Badge tone={verified.tone}>{verified.label}</Badge>}
            </Fact>
            <Fact name="Letzter Schritt">{reasonText(a.history[a.history.length - 1]?.reason ?? null)}</Fact>
          </dl>
        </div>
      )}

      <div className="sh-block">
        <h4 className="sh-block__title">Vorfall und Ursache</h4>
        <dl className="sh-facts">
          <Fact name="Vorfall">{incidentText(a.incidentType)} <span className="sh-muted">({a.incidentId ?? UNKNOWN}{a.incidentReopen ? `, ${a.incidentReopen}-mal wieder geöffnet` : ''})</span></Fact>
          <Fact name="Router">{routerName(a.routerId, ov)}</Fact>
          <Fact name="Ursache">
            {a.cause === undefined ? <Unknown why="nicht in der Antwort" /> : a.cause ? (
              <span>
                {causeText(a.cause.code)} – Stufe {causeLevelText(a.cause.level)}, {causeStatusText(a.cause.status)}
                {a.cause.confidence !== null ? `, Konfidenz ${Math.round(a.cause.confidence * 100)} %` : ', Konfidenz unbekannt'}
                {a.cause.sourceFamilies.length > 0 && <span className="sh-muted"> · Quellen: {a.cause.sourceFamilies.map(familyText).join(', ')}</span>}
              </span>
            ) : 'keine Ursache gemeldet'}
          </Fact>
          <Fact name="Zustand"><Badge tone={stateView(a.state).tone}>{stateText(a.state)}</Badge></Fact>
          <Fact name="Geltender Modus"><ModeValue mode={detail.effectiveMode} /></Fact>
          <Fact name="Sperre des Routers">
            {detail.routerHold === undefined ? <Unknown why="nicht in der Antwort" /> : detail.routerHold === null ? 'keine' : <HoldValue hold={detail.routerHold} />}
          </Fact>
          {(a.flags.inMaintenance || a.flags.interrupted) && (
            <Fact name="Markierungen">
              {[a.flags.inMaintenance ? 'in Wartung' : null, a.flags.interrupted ? 'durch Neustart unterbrochen' : null].filter(Boolean).join(', ')}
            </Fact>
          )}
        </dl>
      </div>

      <div className="sh-block">
        <h4 className="sh-block__title">Entscheidung des Datensatzes</h4>
        <dl className="sh-facts">
          <Fact name="Aktion">{actionText(a.actionType)}</Fact>
          <Fact name="Ergebnis">{d ? <Badge tone={outcomeView(d.outcome).tone}>{outcomeView(d.outcome).label}</Badge> : <Unknown why="keine Entscheidung gespeichert" />}</Fact>
          {d && <Fact name="Begründung"><Reasons codes={whyCodes(d)} empty="keine genannt" /></Fact>}
          {d && <Fact name="Konfidenz bei der Entscheidung">{scoreText(d.score)}</Fact>}
          {d && d.factors.length > 0 && (
            <Fact name="Beiträge zur Konfidenz">
              <ul className="sh-score">
                {d.factors.map((f, i) => (
                  <li key={`${f.factor}-${i}`}>
                    <span className="sh-score__factor">{reasonText(f.factor)}</span>
                    <span className="sh-score__points">{pointsText(f.value === null ? null : Math.round(f.value * 100))}</span>
                    <span className="sh-score__reason">{reasonText(f.reason)}</span>
                  </li>
                ))}
              </ul>
            </Fact>
          )}
          <Fact name="Risiko"><Badge tone={risk.tone}>{risk.label}</Badge><Reasons codes={a.risk?.reasons ?? []} empty="keine Risikogründe genannt" /></Fact>
          <Fact name="Geplante Änderung"><Changes changes={a.plannedChanges} none="keine" /></Fact>
        </dl>
      </div>

      <div className="sh-block">
        <h4 className="sh-block__title">Erklärung der Richtlinie (mit den Fakten von jetzt)</h4>
        {planError !== null ? <ErrorBox error={planError} of="record" onRetry={onRetry} />
          : plan === undefined ? <Spinner text={PLAN_LOADING_TEXT} />
          : plan === null ? <Unknown why={PLAN_MISSING_TEXT} />
          : <ExplanationBlock explanation={explanation} />}
      </div>

      <div className="sh-block">
        {plan === undefined && planError === null
          ? <><h4 className="sh-block__title">{CANDIDATE_LABEL}</h4><Spinner text={PLAN_LOADING_TEXT} /></>
          : <CandidateBlock candidate={explanation?.candidate ?? null}
              unknownWhy={planGap ?? (explanation === null ? 'der Plan enthält keine Erklärung' : undefined)} />}
      </div>

      <div className="sh-block">
        <h4 className="sh-block__title">Was würde blockieren</h4>
        {planGap !== null ? <Unknown why={planGap} />
          : plan === undefined || plan === null ? <Spinner text={PLAN_LOADING_TEXT} />
          : <Blockers plan={plan} recordState={a.state} />}
        {plan !== undefined && plan !== null && (
          <>
            <h5 className="sh-sub">Vorabprüfung des Plans (mit den Fakten von jetzt)</h5>
            <PlanPreflightBlock pre={plan.preflight} />
          </>
        )}
        <h5 className="sh-sub">Vorabprüfungen des Datensatzes</h5>
        {a.preflight === null
          ? <Unknown why="vom Server nicht geliefert" />
          : a.preflight.length === 0
            ? <span className="sh-muted">Keine Vorabprüfung gespeichert.</span>
            : (
              <ul className="sh-checks">
                {a.preflight.map((c, i) => <CheckLine key={i} check={c.check} status={c.outcome} reason={c.reason} />)}
              </ul>
            )}
      </div>

      <div className="sh-block">
        <h4 className="sh-block__title">Zähler</h4>
        <dl className="sh-facts">
          <Fact name="Vorfall wieder geöffnet">{a.incidentReopen === null ? <Unknown /> : a.incidentReopen === 0 ? 'nie' : `${a.incidentReopen}-mal`}</Fact>
          <Fact name="Ausführungsversuche">{a.executionAttempt === null ? <Unknown /> : String(a.executionAttempt)}</Fact>
          <Fact name="Frühere Versuche (Richtlinie)">
            {(() => {
              const f = d?.factors.find(x => x.factor === 'prior_attempts');
              return f ? reasonText(f.reason) : <Unknown why="nicht in der Entscheidung" />;
            })()}
          </Fact>
          <Fact name="Schritte im Verlauf">{String(a.history.length)}</Fact>
          <Fact name="Versuche je Router in 24 h"><Unknown why="keine lesende Route liefert diese Zahl" /></Fact>
        </dl>
      </div>

      <div className="sh-block">
        <h4 className="sh-block__title">Verlauf</h4>
        {a.history.length === 0 ? <Unknown why="kein Verlauf geliefert" /> : (
          <ol className="sh-history">
            {a.history.map((h, i) => (
              <li key={i} className="sh-history__item">
                <span className="sh-history__time"><Time ts={h.ts} /></span>
                <span className="sh-history__step">{h.fromState ? `${stateText(h.fromState)} → ` : ''}{stateText(h.toState)}</span>
                <span className="sh-history__actor">{actorText(h.actor)}</span>
                <span className="sh-history__reason">{reasonText(h.reason)}</span>
              </li>
            ))}
          </ol>
        )}
      </div>

      <div className="sh-block">
        <h4 className="sh-block__title">Weitere Angaben</h4>
        <dl className="sh-facts">
          <Fact name="Playbook"><OptText value={a.playbookId} none="keines" text={playbookText} /></Fact>
          <Fact name="Freigabe">{approvalText(a.approvalStatus)}</Fact>
          <Fact name="Sicherung">
            {typeof a.backupVersionId === 'string' ? a.backupVersionId
              : typeof a.backupReason === 'string' ? reasonText(a.backupReason)
              : a.backupVersionId === null && a.backupReason === null ? 'keine Sicherung verknüpft'
              : <Unknown why="nicht in der Antwort" />}
          </Fact>
          <Fact name="Ausführung">{a.executionAttempt === 0 ? 'nie ausgeführt' : a.executionAttempt === null ? <Unknown /> : `Versuch ${a.executionAttempt}`}</Fact>
          <Fact name="Nachprüfung">
            {typeof a.verificationResult === 'string'
              ? <Badge tone={verified.tone}>{verified.label}</Badge>
              : <OptText value={a.verificationResult} none={a.state === 'verifying' ? VERIFYING_SHORT : 'keine Nachprüfung'} text={verificationText} />}
          </Fact>
          <Fact name="Rollback">
            {rollbackStatusText(a.rollbackStatus)} <span className="sh-muted">(Mechanismus: {rollbackMechanismText(a.rollbackMechanism)}{a.rollbackStatement ? `; ${reasonText(a.rollbackStatement)}` : ''})</span>
          </Fact>
          <Fact name="Erwartete Auswirkung">
            {impactLines(a.expectedImpact).length === 0
              ? <Unknown why="nicht erfasst" />
              : <ul className="sh-reasons">{impactLines(a.expectedImpact).map(l => <li key={l.key}>{l.label}: {l.value === UNKNOWN ? <Unknown /> : l.value}</li>)}</ul>}
          </Fact>
          <Fact name="Bauteile">
            {a.components === undefined ? <Unknown why="nicht in der Antwort" />
              : a.components.length ? a.components.map(c => `${componentText(c.kind)} ${c.name ?? ''}`.trim()).join(', ')
              : 'keine (der Router selbst)'}
          </Fact>
          <Fact name="Angelegt / geändert"><Time ts={a.createdAt} /> / <Time ts={a.updatedAt} /></Fact>
        </dl>
      </div>
      </Stale>
    </div>
  );
}

// ── Settings (display only) ──────────────────────────────────────────────

export function SettingsSection({ settings, error }: { settings: Settings | null; error: unknown }) {
  return (
    <section className="cfg-section sh-section" aria-labelledby="sh-settings">
      <h3 className="cfg-section__title" id="sh-settings">Einstellungen (nur Anzeige)</h3>
      {settings === null && error !== null && <ErrorBox error={error} of="list" />}
      {settings === null ? (error === null ? <Spinner text={LOADING_TEXT} /> : null) : (
        <Stale error={error} ts={settings.generatedAt}>
        <dl className="sh-facts">
          <Fact name="Schalter in den Optionen">{settings.moduleSwitch === null ? <Unknown /> : settings.moduleSwitch ? 'an' : 'aus'}</Fact>
          <Fact name="Modul im Speicher">{settings.enabled === null ? <Unknown /> : settings.enabled ? 'an' : 'aus'}</Fact>
          <Fact name="Abklingzeit">{durationText(settings.limits.cooldown_s ?? null)}</Fact>
          <Fact name="Versuche je 24 h">{countText(settings.limits.max_attempts_24h ?? null)}</Fact>
          <Fact name="Flotten-Pause nach Fehlern">{durationText(settings.limits.fleet_pause_s ?? null)}</Fact>
          <Fact name="Aufbewahrung abgeschlossener Datensätze">{durationText(settings.retentionS)}</Fact>
          <Fact name="Höchstens gespeichert">{countText(settings.maxActions)}</Fact>
        </dl>
        </Stale>
      )}
    </section>
  );
}

// ── The confirmation dialog ──────────────────────────────────────────────

const DIALOG_TITLE: Record<DialogTarget['kind'], string> = {
  mode: 'Modus ändern',
  preflight: 'Vorabprüfung starten',
  approve: 'Reparatur freigeben',
  reject: 'Reparatur ablehnen',
  cancel: 'Vorgang abbrechen',
  escalate: 'An Handbearbeitung übergeben',
  release_stuck: 'Hängenden Vorgang beenden',
  hold_release: 'Sperre des Routers aufheben',
  fleet_release: 'Sperre der Flotte aufheben',
  breaker_ack: 'Schutzschalter bestätigen',
};

/** C2-H: states of the admin steps (heal_engine _FLOW_CANCELLABLE, async_escalate, IN_FLIGHT_STATES). */
const CANCELLABLE: ReadonlySet<string> = new Set(['proposed', 'preflight', 'waiting_approval', 'approved']);
const ESCALATABLE: ReadonlySet<string> = new Set(['proposed', 'waiting_approval', 'failed']);
const IN_FLIGHT: ReadonlySet<string> = new Set(['executing', 'verifying', 'rolling_back']);
export const STOPPED_TITLE = 'Freigeben ist im Moment nicht möglich: die Ausführung wäre ohnehin gesperrt.';
export const STOPPED_HINT = 'Erst den Grund beheben (Schutzschalter bestätigen, Sperre aufheben oder das Ende der Pause abwarten), dann erscheint „Freigeben …“ wieder.';
export const STUCK_HINT = 'Nur verwenden, wenn der Vorgang hängt: er endet als „Wiederherstellung von Hand nötig“.';
/** The approval dialog when the record changed under it (gone, no longer waiting, new ticket or preflight). */
/** The latch before the first answer (or after a failed one). */
export const LATCH_UNKNOWN_TITLE = 'Stand unbekannt: ob Reparaturen freigeschaltet sind, ist noch nicht geladen.';
export const LATCH_UNKNOWN_TEXT = 'Bis der Server antwortet, zeigt dieser Tab nur an und bietet nichts zum Ändern an.';
/** MANUAL_RECOVERY_REQUIRED when the overview does not say how many. */
export const MANUAL_UNKNOWN_TEXT = 'Die Übersicht nennt nicht, wie viele Vorgänge eine Wiederherstellung von Hand brauchen. Bitte die Datensätze unten prüfen.';

export const DIALOG_CHANGED_TEXT = 'Die Daten haben sich geändert. Bitte den Dialog schließen und neu öffnen.';

const DIALOG_CONFIRM: Record<DialogTarget['kind'], string> = {
  mode: 'Modus setzen',
  preflight: 'Prüfung starten',
  approve: 'Freigeben und ausführen',
  reject: 'Ablehnen',
  cancel: 'Vorgang abbrechen',
  escalate: 'Übergeben',
  release_stuck: 'Vorgang beenden',
  hold_release: 'Sperre aufheben',
  fleet_release: 'Sperre aufheben',
  breaker_ack: 'Bestätigen',
};

/** The root (document or the panel's shadow root) whose active element is the focus. */
function activeIn(el: HTMLElement | null): Element | null {
  const root = el?.getRootNode() as Document | ShadowRoot | undefined;
  return root && 'activeElement' in root ? root.activeElement : null;
}

/**
 * What a key does in the dialog (pure, tested in shDialog.test.mjs): Esc
 * closes (not while a request runs), Tab and Shift+Tab wrap around the
 * focusable elements, and from outside the dialog Tab goes to the first.
 * `index`: the focused element among `count` (-1: outside).
 */
export type DialogKeyAction = { kind: 'close' } | { kind: 'focus'; index: number } | { kind: 'block' } | null;
export function dialogKey(key: string, shift: boolean, count: number, index: number, busy: boolean): DialogKeyAction {
  if (key === 'Escape') return busy ? { kind: 'block' } : { kind: 'close' };
  if (key !== 'Tab') return null;
  if (count === 0) return { kind: 'block' };
  if (index < 0) return { kind: 'focus', index: shift ? count - 1 : 0 };
  if (shift && index === 0) return { kind: 'focus', index: count - 1 };
  if (!shift && index === count - 1) return { kind: 'focus', index: 0 };
  return null; // the browser moves inside the dialog
}

/**
 * A modal dialog (role=dialog, aria-modal): focus moves in, onto "Abbrechen"
 * (a held Enter never sends), Tab stays in, Esc closes (not while the
 * request runs), the focus returns to the button that opened it. The
 * confirm button is disabled until canConfirm(): for an approval the ticked
 * confirmation, every router box ticked (docs 18.10: one per router Home
 * Assistant holds no data of; an unreadable list blocks) AND the record still
 * as the dialog shows it (waiting, same ticket and preflight); else the
 * dialog says the data changed.
 */
export function ConfirmDialog({ controls, detail, ov }: { controls: Controls; detail: Detail | null; ov: Overview | null }) {
  const t = controls.flow.dialog;
  const box = useRef<HTMLDivElement>(null);
  const cancel = useRef<HTMLButtonElement>(null);
  const live = useRef(controls);
  live.current = controls;
  useEffect(() => {
    const el = box.current;
    const opener = activeIn(el) as HTMLElement | null;
    const focusables = () => (el ? [...el.querySelectorAll<HTMLElement>('button:not([disabled]), input:not([disabled])')] : []);
    (cancel.current ?? el)?.focus();
    const onKey = (e: KeyboardEvent) => {
      const f = focusables();
      const now = activeIn(el);
      const act = dialogKey(e.key, e.shiftKey, f.length, el?.contains(now) ? f.indexOf(now as HTMLElement) : -1, live.current.flow.busy);
      if (!act) return;
      e.preventDefault();
      if (act.kind === 'close') live.current.onClose();
      else if (act.kind === 'focus') f[act.index]?.focus();
    };
    document.addEventListener('keydown', onKey, true);
    return () => {
      document.removeEventListener('keydown', onKey, true);
      if (opener && opener.isConnected) opener.focus();
    };
  }, []);
  if (!t) return null;
  const flow = controls.flow;
  const record = detail && detail.action.actionId === t.actionId ? detail.action : null;
  const ticket = record ? ticketOf(detail) : null;
  const name = t.routerId ? routerName(t.routerId, ov) : routerName(record?.routerId, ov);
  const changed = t.kind === 'approve' && !ticketMatches(t, record);
  return (
    <div className="sh-modal">
      <div className="sh-dialog" ref={box} role="dialog" aria-modal="true" aria-labelledby="sh-dialog-title"
        aria-describedby="sh-dialog-text" tabIndex={-1} data-dialog={t.kind}>
        <h3 className="sh-dialog__title" id="sh-dialog-title">{DIALOG_TITLE[t.kind]}</h3>
        <div id="sh-dialog-text" className="sh-dialog__text">
          {t.kind === 'mode' && (
            <p className="sh-p">
              {name}: Modus auf <strong>{modeText(t.mode)}</strong> setzen.{' '}
              {t.mode === 'approval'
                ? 'Self-Healing schlägt dann Reparaturen vor; jede läuft erst nach deiner ausdrücklichen Freigabe.'
                : 'Self-Healing beobachtet dann nur; wartende Freigaben dieses Routers laufen nicht weiter.'}
            </p>
          )}
          {t.kind === 'preflight' && (
            <p className="sh-p">{name}: Self-Healing prüft den Router und fordert danach deine Freigabe an. Am Router ändert sich dabei nichts.</p>
          )}
          {t.kind === 'reject' && (
            <p className="sh-p">{name}: Die Reparatur wird nicht ausgeführt; der Vorgang endet als abgelehnt.</p>
          )}
          {t.kind === 'cancel' && (
            <p className="sh-p">{name}: Der Vorgang endet als abgebrochen, bevor der Router angesprochen wird. Am Router ändert sich nichts.</p>
          )}
          {t.kind === 'escalate' && (
            <p className="sh-p">{name}: Der Vorgang endet als eskaliert und wird von Hand weiterbearbeitet. Self-Healing führt ihn nicht mehr aus; am Router ändert sich nichts.</p>
          )}
          {t.kind === 'release_stuck' && (
            <p className="sh-p">
              {name}: Der Vorgang wird beendet und als <strong>„Wiederherstellung von Hand nötig“</strong> markiert. Der Router bleibt gesperrt.
              Ob der Router-Aufruf gewirkt hat, bleibt unbekannt: bitte den Dienst am Router von Hand prüfen. Läuft der Schritt noch, lehnt der Server ab.
            </p>
          )}
          {t.kind === 'hold_release' && (
            <p className="sh-p">{name}: Die Sperre wird aufgehoben. Self-Healing darf für diesen Router danach wieder Reparaturen vorschlagen; jede braucht weiter deine Freigabe. Bitte vorher prüfen, dass der Grund der Sperre behoben ist.</p>
          )}
          {t.kind === 'fleet_release' && (
            <p className="sh-p">Flotte: Die Sperre aller Router wird aufgehoben. Sperren einzelner Router bleiben bestehen. Bitte vorher prüfen, dass der Grund der Sperre behoben ist.</p>
          )}
          {t.kind === 'breaker_ack' && (
            <p className="sh-p">
              {name} · {actionText(t.actionType ?? null)}: Der Schutzschalter wird bestätigt und geht auf Probe (halb offen). Self-Healing darf diese Aktion danach
              einmal wieder vorschlagen; schlägt sie wieder fehl, öffnet er erneut. Bitte vorher prüfen, warum sie fehlschlug.
            </p>
          )}
          {t.kind === 'approve' && (
            <>
              {changed && (
                <div className="cfg-notice cfg-notice--warn sh-error" role="alert" data-changed="">
                  <strong>{DIALOG_CHANGED_TEXT}</strong>
                </div>
              )}
              {record ? <ApprovalFacts a={record} ov={ov} /> : <Unknown why="der Vorgang ist nicht mehr geladen" />}
              <label className="sh-ack">
                <input type="checkbox" checked={flow.ack} disabled={flow.busy}
                  onChange={e => controls.onAck(e.target.checked)} />
                <span>{ACK_LABEL}</span>
              </label>
              <p className="sh-p sh-muted">{ACK_HINT}</p>
              {ticket && <NeighbourBoxes list={ticket.neighboursToConfirm ?? null} controls={controls} />}
            </>
          )}
        </div>
        <div className="sh-actions">
          <button type="button" className="diag-btn cfg-btn sh-action sh-action--primary" disabled={!canConfirm(flow, ticket)}
            aria-busy={flow.busy || undefined} onClick={() => controls.onConfirm()}>
            {flow.busy ? 'Wird gesendet …' : DIALOG_CONFIRM[t.kind]}
          </button>
          <button type="button" ref={cancel} className="diag-btn cfg-btn sh-action" disabled={flow.busy} onClick={() => controls.onClose()}>
            Abbrechen
          </button>
        </div>
      </div>
    </div>
  );
}

/** One box per router to confirm (docs 18.10: no data in Home Assistant; 18.12: might hang behind); an unreadable list: a note, no approval. */
function NeighbourBoxes({ list, controls }: { list: readonly Neighbour[] | null; controls: Controls }) {
  if (list === null) {
    return (
      <div className="cfg-notice cfg-notice--warn sh-error" role="alert" data-neighbours-unknown="">
        <strong><span aria-hidden="true">⚠ </span>{NEIGHBOURS_UNKNOWN_TEXT}</strong>
      </div>
    );
  }
  if (list.length === 0) return null;
  const acked = ackedNeighbours(controls.flow, list);
  return (
    <fieldset className="sh-neighbours" data-neighbours={list.length}>
      <legend className="sh-neighbours__title">{neighboursTitle(list)}</legend>
      {list.map(n => (
        <label key={n.token} className="sh-ack">
          <input type="checkbox" checked={acked.includes(n.token)} disabled={controls.flow.busy}
            onChange={e => controls.onNeighbourAck(n.token, e.target.checked, list)} />
          <span>{neighbourAckText(n)}</span>
        </label>
      ))}
      {list.some(n => n.reasons.includes('dns')) && <p className="sh-p sh-muted">{NEIGHBOURS_HINT}</p>}
      {list.some(n => n.reasons.includes('placement')) && <p className="sh-p sh-muted" data-placement="">{PLACEMENT_HINT}</p>}
    </fieldset>
  );
}

// ── The screen (pure: everything from props) ─────────────────────────────

export interface ShState {
  overview: Overview | null;
  overviewError: unknown;
  list: ActionList | null;
  listError: unknown;
  settings: Settings | null;
  settingsError: unknown;
  detail: Detail | null;
  detailError: unknown;
  /** The record `detailError` is about (null: none); an error of another record is never shown. */
  detailErrorFor: string | null;
  plan: Plan | null;
  /** The record the plan answer is for (null: no plan answer yet); `plan` null then means "no plan listed". */
  planFor: string | null;
  planError: unknown;
  /** The record `planError` is about (null: none). */
  planErrorFor: string | null;
  loading: boolean;
}

export const SH_INIT: ShState = {
  overview: null, overviewError: null, list: null, listError: null, settings: null, settingsError: null,
  detail: null, detailError: null, detailErrorFor: null, plan: null, planFor: null, planError: null, planErrorFor: null,
  loading: false,
};

export interface ScreenProps {
  state: ShState;
  isAdmin: boolean;
  /** The confirmation flow; shown only when controlsAllowed() (latch open, admin, session). */
  controls?: Controls | null;
  filters: ListFilters;
  selected: string | null;
  onRefresh: () => void;
  onFilters: (f: ListFilters) => void;
  onSelect: (id: string | null) => void;
  /** The choice of docs section 19 with its dry run (healing/HealExpert); administrators only. */
  automation?: React.ReactNode;
}

/** True when the tab must show "off": the route is missing or not running, or the module is off. */
export function isOff(state: ShState): boolean {
  if (state.overview?.status === 'module_disabled') return true;
  return state.overview === null && state.overviewError !== null && errorInfo(state.overviewError).kind === 'off';
}

export function SelfHealingScreen({ state, isAdmin, controls = null, filters, selected, onRefresh, onFilters, onSelect, automation = null }: ScreenProps) {
  const ov = state.overview;
  const released = isReleased(ov);
  // the one place that decides: no control unless the latch is open and an admin with a session reads
  const allowed = controls !== null && controlsAllowed(ov, isAdmin, true) ? controls : null;
  const ctx: ShCtxValue = { released, ov, controls: allowed };
  const body = (() => {
    if (isOff(state)) {
      // an "off" answer from before and a failed refresh: the box stays, marked as outdated (the reason once, in the note)
      if (ov !== null) return <Stale error={state.overviewError} ts={ov.generatedAt} onRetry={onRefresh}><OffBox /></Stale>;
      // no answer, but the route is missing or not running (kind 'off'): the box and that reason
      return (
        <>
          <OffBox />
          {state.overviewError !== null && <div className="cfg-hint" role="note">{errorInfo(state.overviewError).message}</div>}
        </>
      );
    }
    if (ov === null) {
      if (state.overviewError !== null) return <ErrorBox error={state.overviewError} of="overview" onRetry={onRefresh} />;
      return <Spinner text={LOADING_TEXT} />;
    }
    // an answer from before stays on screen, marked as outdated with its time (Stale)
    const odd = unknownStatus(ov);
    const status = odd !== null && (
      <div className="cfg-notice cfg-notice--warn sh-error" role="alert" data-status={odd}>
        Der Server meldet den Zustand „{odd}“, den dieser Tab nicht kennt. Die Werte unten stehen so, wie sie kommen.
      </div>
    );
    // the server decides what a reader sees; the tab hides the rest from non-admins (an admin is never told otherwise)
    if (!isAdmin) {
      return <>{status}<ManualAlert ov={ov} /><Stale error={state.overviewError} ts={ov.generatedAt} onRetry={onRefresh}><OverviewSection ov={ov} masked /></Stale></>;
    }
    const noSession = released && ov.viewer?.session !== true;
    const detail = selected ? (
      <DetailPanel detail={state.detail?.action.actionId === selected ? state.detail : null}
        detailError={state.detailErrorFor === selected ? state.detailError : null}
        plan={state.planFor === selected ? state.plan : undefined}
        planError={state.planErrorFor === selected ? state.planError : null} loading={state.loading} onRetry={onRefresh} />
    ) : null;
    return (
      <>
        {status}
        <ManualAlert ov={ov} />
        {noSession && <div className="cfg-notice cfg-notice--info sh-observe" role="note" data-note="no-session">{NO_SESSION_TEXT}</div>}
        <Stale error={state.overviewError} ts={ov.generatedAt} onRetry={onRefresh}>
          <OverviewSection ov={ov} masked={false} />
          {automation}
          <RoutersSection ov={ov} settings={state.settings} />
          {ov.escalation && <EscalationSection esc={ov.escalation} />}
        </Stale>
        <RecordsSection list={state.list} listError={state.listError} ov={ov} filters={filters} selected={selected}
          onFilters={onFilters} onSelect={onSelect} onRetry={onRefresh} detail={detail} />
        <SettingsSection settings={state.settings} error={state.settingsError} />
      </>
    );
  })();
  // the notice of a refused step: next to its button when that record is shown (DetailPanel), else here at the top
  const shownId = selected && state.detail?.action.actionId === selected ? selected : null;
  const shownStep = state.detail?.action.state ?? null;
  // a filter can hide the row and its detail: then the notice would be nowhere
  const rowShown = state.list !== null && filterRows(state.list.actions, filters).some(r => r.actionId === shownId);
  const inDetail = allowed !== null && rowShown && noticeInDetail(allowed.flow.result, shownId)
    && ((allowed.flow.result?.step === 'preflight' && shownStep === 'proposed')
      || (allowed.flow.result?.step === 'approve' && shownStep === 'waiting_approval'));
  const topNotice = allowed !== null && !inDetail ? <FlowNotice controls={allowed} place="top" /> : null;
  return (
    <ShCtx.Provider value={ctx}>
      <Frame loading={state.loading} onRefresh={onRefresh} overview={ov} live={controls?.flow.result?.text ?? null} notice={topNotice}>
        {state.loading && ov !== null && <Spinner text="Aktualisiere …" />}
        {body}
        {allowed && allowed.flow.dialog && <ConfirmDialog controls={allowed} detail={state.detail} ov={ov} />}
      </Frame>
    </ShCtx.Provider>
  );
}

// ── Container (fetching and polling; GET only, through ShApi) ────────────

/** Merge one load into the state: a new answer replaces, a failure keeps the last answer and says so. */
export function applyLoad(prev: ShState, r: LoadResult): ShState {
  const next: ShState = { ...prev, loading: false };
  if (r.overview.ok) { next.overview = r.overview.value; next.overviewError = null; } else {
    next.overviewError = r.overview.error;
    // off or gone: nothing from before is shown as current
    const kind = errorInfo(r.overview.error).kind;
    if (kind === 'off' || kind === 'forbidden' || kind === 'gone') next.overview = null;
  }
  if (r.list) { if (r.list.ok) { next.list = r.list.value; next.listError = null; } else next.listError = r.list.error; }
  if (r.settings) { if (r.settings.ok) { next.settings = r.settings.value; next.settingsError = null; } else next.settingsError = r.settings.error; }
  if (r.selected === null) {
    next.detail = null; next.detailError = null; next.detailErrorFor = null;
    next.plan = null; next.planFor = null; next.planError = null; next.planErrorFor = null;
  } else {
    if (r.detail) {
      if (r.detail.ok) { next.detail = r.detail.value; next.detailError = null; next.detailErrorFor = null; } else {
        next.detailError = r.detail.error;
        next.detailErrorFor = r.selected;
        if (prev.detail?.action.actionId !== r.selected) next.detail = null;
      }
    }
    if (r.plan) {
      if (r.plan.ok) { next.plan = r.plan.value; next.planFor = r.selected; next.planError = null; next.planErrorFor = null; } else {
        next.planError = r.plan.error;
        next.planErrorFor = r.selected;
        if (prev.planFor !== r.selected) { next.plan = null; next.planFor = null; }
      }
    }
  }
  return next;
}

export function SelfHealingView({ api, writeApi = null, isAdmin = false, lang = 'de', automation = null }: { api: ShApi; writeApi?: ShWriteApi | null; isAdmin?: boolean; lang?: ShLang; automation?: React.ReactNode }) {
  const [state, setState] = useState<ShState>(SH_INIT);
  const [flowState, setFlowState] = useState<FlowState>(FLOW_INIT);
  const [filters, setFilters] = useState<ListFilters>(DEFAULT_LIST_FILTERS);
  const [selected, setSelected] = useState<string | null>(null);
  const stateRef = useRef(state);
  stateRef.current = state;
  const selectedRef = useRef(selected);
  selectedRef.current = selected;
  const lastMs = useRef<number | null>(null);
  const loader = useRef<ShLoader | null>(null);

  // one loader per api: it aborts the running load on unmount (dispose) and before a load asked for by hand
  useEffect(() => {
    const l = createShLoader({
      api, isAdmin,
      onStart: () => setState(s => ({ ...s, loading: true })),
      onResult: r => setState(prev => applyLoad(prev, r)),
    });
    loader.current = l;
    return () => {
      l.dispose();
      if (loader.current === l) loader.current = null;
    };
  }, [api, isAdmin]);

  const load = useCallback((how: LoadHow) => {
    if (loader.current?.load(selectedRef.current, how)) lastMs.current = Date.now();
  }, [api, isAdmin]); // a new loader (new api or role) is a new load
  const refresh = useCallback(() => load('now'), [load]);

  // open: load now; a new selection loads its record (and everything else) at once
  useEffect(() => {
    if (pageVisible()) load('now');
    else lastMs.current = null;
  }, [load, selected]);

  // at most every 60 s while visible, never two at once; nothing while off, forbidden or gone
  useEffect(() => {
    const check = () => {
      const s = stateRef.current;
      const kind = s.overview === null && s.overviewError !== null ? errorInfo(s.overviewError).kind : null;
      const stopped = kind === 'forbidden' || kind === 'gone' || kind === 'off' || s.overview?.status === 'module_disabled';
      if (shouldPoll({ visible: pageVisible(), lastMs: lastMs.current, nowMs: Date.now(), stopped })) load('poll');
    };
    const id = setInterval(check, CHECK_MS);
    document.addEventListener('visibilitychange', check);
    return () => {
      clearInterval(id);
      document.removeEventListener('visibilitychange', check);
    };
  }, [load]);

  // a record in the preflight (just started): ask again every 2 s until it waits for the approval
  // or ended, at most 2 min; so a blocked preflight shows at once and never an old approval button
  const followSince = useRef<{ id: string; ms: number } | null>(null);
  const shown = state.detail?.action ?? null;
  useEffect(() => {
    if (shown === null || shown.state !== 'preflight') {
      followSince.current = null;
      return undefined;
    }
    if (followSince.current?.id !== shown.actionId) followSince.current = { id: shown.actionId, ms: Date.now() };
    if (!followPreflight({ state: shown.state, sinceMs: followSince.current.ms, nowMs: Date.now() })) return undefined;
    // hidden page: no follow-up (the 60 s poll takes over when it is visible again)
    const id = setTimeout(() => { if (pageVisible()) load('now'); }, PREFLIGHT_FOLLOW_MS);
    return () => clearTimeout(id);
    // a failed load keeps the old record object: its error re-arms the follow-up
  }, [shown, state.detailError, load]);

  // the confirmation flow: the only way to the writing client; after every answer the tab reloads,
  // and a started preflight selects its new record (its id comes with the answer)
  const flow = useMemo(
    () => (writeApi ? createShFlow({
      write: writeApi,
      onChange: setFlowState,
      onDone: (target, result) => {
        if (target.kind === 'preflight' && result?.ok && result.actionId && result.actionId !== selectedRef.current) {
          setSelected(result.actionId); // the selection effect loads it
        } else {
          load('now');
        }
      },
    }) : null),
    [writeApi, load],
  );
  const controls = useMemo<Controls | null>(() => (flow ? {
    flow: flowState,
    onOpen: t => flow.open(t),
    onClose: () => flow.close(),
    onAck: v => flow.setAck(v),
    onNeighbourAck: (token, v, list) => flow.setNeighbourAck(token, v, list),
    // the record as the tab holds it NOW (with its routers to confirm): an approval is sent only if it still matches the dialog
    onConfirm: () => { void flow.confirm(ticketOf(stateRef.current.detail)); },
    onDismiss: () => flow.dismiss(),
    lang,
  } : null), [flow, flowState, lang]);
  // the rights went away (latch shut, session gone, no admin): an open dialog closes
  const allowedNow = controlsAllowed(state.overview, isAdmin, writeApi !== null);
  useEffect(() => {
    if (flow && mustCloseDialog(flowState, allowedNow)) flow.close();
  }, [flow, flowState, allowedNow]);

  const onSelect = useCallback((id: string | null) => setSelected(id), []);
  return (
    <SelfHealingScreen state={state} isAdmin={isAdmin} controls={controls} filters={filters} selected={selected}
      onRefresh={refresh} onFilters={setFilters} onSelect={onSelect} automation={automation} />
  );
}
