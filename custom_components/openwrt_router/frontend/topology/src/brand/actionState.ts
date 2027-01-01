/**
 * actionState — one vocabulary for "what is this button doing right now".
 *
 * Every card used its own `busy` flag and its own words. A card that uses
 * this says the same thing in the same place: it checks, it waits for a yes,
 * it runs, it is done, it failed, it is not available, the rights are
 * missing, or nobody knows how it ended (no confirmation came back). Pure logic; the hook is in useActionState.ts, the line on the
 * screen is `ActionNote` in Controls.tsx.
 */

import { isUnconfirmed, plainError, UNCONFIRMED_TEXT, type PlainError } from './plainError';

export type ActionPhase = 'idle' | 'checking' | 'waiting' | 'running' | 'done' | 'failed' | 'unclear' | 'unavailable' | 'denied';

/** After this long a running action says that it takes longer than usual. */
export const SLOW_MS = 8_000;

export const PHASE_TEXT: Record<Exclude<ActionPhase, 'idle'>, string> = {
  checking: 'Wird geprüft …',
  waiting: 'Wartet auf deine Freigabe.',
  running: 'Läuft …',
  done: 'Erledigt.',
  failed: 'Das hat nicht geklappt.',
  unclear: UNCONFIRMED_TEXT,
  unavailable: 'Das ist gerade nicht verfügbar.',
  denied: 'Das dürfen nur Administratoren.',
};

export const SLOW_TEXT = 'Das dauert länger als sonst. Es läuft noch, bitte warte.';

export interface ActionState {
  phase: ActionPhase;
  /** The sentence for the person; empty while idle. */
  text: string;
  /** Running for longer than SLOW_MS. */
  slow: boolean;
  /** Set while the phase is failed, unclear, unavailable or denied. */
  error: PlainError | null;
}

export const IDLE: ActionState = { phase: 'idle', text: '', slow: false, error: null };

export const isBusy = (state: ActionState): boolean => state.phase === 'checking' || state.phase === 'running';
export const isProblem = (state: ActionState): boolean => state.error !== null;

export function started(phase: 'checking' | 'waiting' | 'running', text?: string): ActionState {
  return { phase, text: text ?? PHASE_TEXT[phase], slow: false, error: null };
}

/** Only a busy action can be slow; a finished one keeps its result. */
export function slowed(state: ActionState): ActionState {
  return isBusy(state) ? { ...state, slow: true } : state;
}

export function finished(text?: string): ActionState {
  return { phase: 'done', text: text ?? PHASE_TEXT.done, slow: false, error: null };
}

/** Missing rights and "not there right now" are not failures of the action: trying again does not help. */
export function failedPhase(error: PlainError): 'failed' | 'unavailable' | 'denied' {
  if (error.kind === 'rights') return 'denied';
  if (error.kind === 'gone' || error.kind === 'starting') return 'unavailable';
  return 'failed';
}

/** `text` is the card's own sentence for this error; without one the shared sentence is used. */
export function failed(err: unknown, text?: string): ActionState {
  const error = plainError(err);
  return { phase: failedPhase(error), text: text ?? error.text, slow: false, error };
}

/**
 * How an action that writes ended when it threw. Without a confirmation
 * (isUnconfirmed) it is "unclear": it may have been carried out, so there is
 * no "Erneut versuchen" and no sentence that says "failed". `unclearText` is
 * the card's own sentence for that (what to look at first).
 */
export function writeFailed(err: unknown, text?: string, unclearText?: string): ActionState {
  if (!isUnconfirmed(err)) return failed(err, text);
  return { phase: 'unclear', text: unclearText ?? UNCONFIRMED_TEXT, slow: false, error: plainError(err) };
}
