/** Controls.tsx — the panel's shared switch and state pill; look in controls.css, rules in docs/panel-look.md. */

import React from 'react';
import type { PlainError } from './plainError';
import { SLOW_TEXT, type ActionState } from './actionState';

/** A large switch that says "An" or "Aus". ``on`` null = the routers do not agree. */
export function BigSwitch({ on, label, disabled, onChange }: { on: boolean | null; label: string; disabled?: boolean; onChange: (on: boolean) => void }) {
  return (
    <button
      type="button" role="switch" aria-checked={on === true} aria-label={label} disabled={disabled}
      className={`big-switch${on ? ' big-switch--on' : on === null ? ' big-switch--mixed' : ''}`} onClick={() => onChange(on !== true)}
    >
      <span className="big-switch__text" aria-hidden="true">{on ? 'An' : on === null ? 'Teils' : 'Aus'}</span>
      <span className="big-switch__knob" aria-hidden="true" />
    </button>
  );
}

/** One short state as a pill: "on" glows, "off" is neutral, "warn" needs a look. */
export function StatePill({ tone, children }: { tone: 'on' | 'off' | 'warn'; children: React.ReactNode }) {
  return <span className={`state-pill state-pill--${tone}`}>{children}</span>;
}

/** The technical line of an error, folded away: plain words first, the code on request. */
export function TechDetail({ detail }: { detail: string | null }) {
  if (!detail) return null;
  return (
    <details className="tech-detail">
      <summary>Technische Angaben</summary>
      <code>{detail}</code>
    </details>
  );
}

/** A failed request as every card shows it: a plain sentence, the code on request, "Erneut versuchen". */
export function ErrorNote({ error, onRetry }: { error: PlainError; onRetry?: () => void }) {
  return (
    <div className="error-note" role="alert">
      <span className="error-note__text">{error.text}</span>
      {onRetry && <button type="button" className="diag-btn error-note__retry" onClick={onRetry}>Erneut versuchen</button>}
      <TechDetail detail={error.detail} />
    </div>
  );
}

/** The panel shows its last good state: says so, can be closed, and never blocks what lies below for long. */
export function StaleNote({ error }: { error: PlainError }) {
  const [closed, setClosed] = React.useState(false);
  if (closed) return null;
  return (
    <div role="status" className="owl-stale">
      <span>Die Anzeige ist nicht aktuell, du siehst den letzten Stand. {error.text}</span>
      <button type="button" className="owl-stale__close" aria-label="Hinweis schließen" onClick={() => setClosed(true)}>×</button>
      <TechDetail detail={error.detail} />
    </div>
  );
}

/**
 * How an action is going, in the shared words of actionState.ts: one line below the button.
 * A problem is an alert with the technical line below it; everything else is a quiet status.
 * "Erneut versuchen" stands only below a failure: not where trying again does not help,
 * and not where the order may have arrived (unclear).
 */
export function ActionNote({ state, onRetry }: { state: ActionState; onRetry?: () => void }) {
  if (state.phase === 'idle') return null;
  if (state.error) {
    return (
      <div className={`action-note action-note--${state.phase}`} role="alert">
        <span className="action-note__text">{state.text}</span>
        {onRetry && state.phase === 'failed' && <button type="button" className="diag-btn error-note__retry" onClick={onRetry}>Erneut versuchen</button>}
        <TechDetail detail={state.error.detail} />
      </div>
    );
  }
  return (
    <div className={`action-note action-note--${state.phase}`} role="status">
      <span className="action-note__text">{state.text}</span>
      {state.slow && <span className="action-note__slow">{SLOW_TEXT}</span>}
    </div>
  );
}
