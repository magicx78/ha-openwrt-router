/**
 * shFlow.ts — the confirmation flow of the Self-Healing tab (no React, no
 * network of its own). Every change goes the same way:
 *
 *   open(target)  -> a dialog is open (nothing sent)
 *   setAck(true)  -> for an approval: "Die gespeicherte Konfiguration ist die laufende" ticked
 *   setNeighbourAck(token, true, list) -> for an approval: one box per router without data (docs 18.10)
 *   confirm()     -> ONE request through ShWriteApi, then the dialog closes
 *
 * confirm() sends nothing without an open dialog, while a request runs (no
 * second POST from a double click) or, for an approval, without the ticked
 * confirmation and the ticket of the record. An approval also needs the
 * record as it is NOW (confirm(current)): still waiting for approval, with
 * the same ticket and preflight fingerprint the dialog was opened with, so
 * what the dialog shows is what is sent (review of C2-G, P2-2). The tab's
 * buttons only call open(); shFlow.test.mjs drives this with a fake
 * ShWriteApi.
 */

import { ACTION_ID_RE, BREAKER_PART_RE, HASH_RE, ROUTER_ID_RE, ShApiError, routeText } from './shLogic.ts';
import { NOTICE_TEXT, REASON_TEXT_EN, REFUSAL_HINT, REFUSAL_HINT_EN, type ShLang } from './shTexts.ts';
import type { Detail, Neighbour, ShWriteApi, WriteResult } from './shTypes';

export type DialogKind =
  | 'mode' | 'preflight' | 'approve' | 'reject'
  // C2-H: admin steps
  | 'cancel' | 'escalate' | 'release_stuck' | 'hold_release' | 'fleet_release' | 'breaker_ack';

export interface DialogTarget {
  kind: DialogKind;
  /** The record (preflight, approve, reject). */
  actionId?: string;
  /** The router (mode, hold_release, breaker_ack). */
  routerId?: string;
  /** The breaker key (breaker_ack). */
  actionType?: string;
  component?: string;
  mode?: 'observe' | 'approval';
  /** The approval ticket and the preflight it was made for (approve). */
  bindingHash?: string | null;
  fingerprint?: string | null;
}

export interface FlowMessage {
  ok: boolean;
  /** The German sentence (the live region reads it out). */
  text: string;
  /** 1.59.10: which step of which record was answered (the visible notice sits next to its button). */
  step?: DialogKind;
  actionId?: string | null;
  /** The machine-readable reason of a refusal (the 409 reason, else the error code); null: none. */
  reason?: string | null;
}

export interface FlowState {
  dialog: DialogTarget | null;
  /** The confirmation of an approval (reset with every dialog). */
  ack: boolean;
  /**
   * The ticked router boxes of an approval (docs 18.10) and the list they were
   * ticked in (neighbourListKey). Ticks of another list count as none: a
   * reloaded, changed list starts unticked. Reset with every dialog.
   */
  neighbourKey: string | null;
  neighbourAcks: readonly string[];
  /** A request runs: every button that sends is disabled. */
  busy: boolean;
  /** The last result, for the live region (aria-live). */
  result: FlowMessage | null;
}

export const FLOW_INIT: FlowState = { dialog: null, ack: false, neighbourKey: null, neighbourAcks: [], busy: false, result: null };

type Neighbours = readonly Neighbour[] | null | undefined;

/** One list of routers to confirm, as a key (null: no readable list). */
export function neighbourListKey(list: Neighbours): string | null {
  return Array.isArray(list) ? list.map(n => n.token).join(',') : null;
}

/** The tokens of `list` that are ticked in this very list, in its order. */
export function ackedNeighbours(s: FlowState, list: Neighbours): string[] {
  if (!Array.isArray(list) || s.neighbourKey !== neighbourListKey(list)) return [];
  return list.map(n => n.token).filter(t => s.neighbourAcks.includes(t));
}

/** Every router of a readable list is ticked ([]: nothing to tick); an unreadable list never is. */
export function neighboursAcknowledged(s: FlowState, list: Neighbours): boolean {
  return Array.isArray(list) && ackedNeighbours(s, list).length === list.length;
}

/** The target can be sent at all (ids and, for an approval, the ticket in their exact form). */
export function targetComplete(t: DialogTarget | null): boolean {
  if (!t) return false;
  switch (t.kind) {
    case 'mode':
      return !!t.routerId && ROUTER_ID_RE.test(t.routerId) && (t.mode === 'observe' || t.mode === 'approval');
    case 'hold_release':
      return !!t.routerId && ROUTER_ID_RE.test(t.routerId);
    case 'fleet_release':
      return true;
    case 'breaker_ack':
      return !!t.routerId && ROUTER_ID_RE.test(t.routerId)
        && typeof t.actionType === 'string' && BREAKER_PART_RE.test(t.actionType)
        && typeof t.component === 'string' && BREAKER_PART_RE.test(t.component);
    case 'approve':
      return !!t.actionId && ACTION_ID_RE.test(t.actionId)
        && typeof t.bindingHash === 'string' && HASH_RE.test(t.bindingHash)
        && typeof t.fingerprint === 'string' && HASH_RE.test(t.fingerprint);
    default:
      return !!t.actionId && ACTION_ID_RE.test(t.actionId);
  }
}

/** What of the record an approval is checked against (RecordDetail has these fields). */
export interface TicketRecord {
  actionId: string;
  state: string | null;
  approvalBindingHash: string | null;
  stateFingerprint: string | null;
  /** The routers to confirm (Detail.neighboursToConfirm); null or missing: not readable, no approval. */
  neighboursToConfirm?: readonly Neighbour[] | null;
}

/** The record of a detail answer with its list of routers to confirm. */
export function ticketOf(d: Detail | null | undefined): TicketRecord | null {
  if (!d) return null;
  const a = d.action;
  return {
    actionId: a.actionId, state: a.state, approvalBindingHash: a.approvalBindingHash, stateFingerprint: a.stateFingerprint,
    neighboursToConfirm: d.neighboursToConfirm,
  };
}

/**
 * The record shown in an approval dialog is still the one the ticket was
 * made for: present, waiting for approval, same ticket, same preflight.
 * Anything else: the data changed, the dialog must be opened anew.
 */
export function ticketMatches(t: DialogTarget | null, current: TicketRecord | null | undefined): boolean {
  if (!t || t.kind !== 'approve') return true;
  return !!current
    && current.actionId === t.actionId
    && current.state === 'waiting_approval'
    && current.approvalBindingHash === t.bindingHash
    && current.stateFingerprint === t.fingerprint;
}

/** The confirm button of the dialog may be pressed (for an approval: with the record as it is now). */
export function canConfirm(s: FlowState, current: TicketRecord | null = null): boolean {
  if (!s.dialog || s.busy || !targetComplete(s.dialog)) return false;
  if (s.dialog.kind !== 'approve') return true;
  return s.ack === true && ticketMatches(s.dialog, current) && neighboursAcknowledged(s, current?.neighboursToConfirm);
}

/**
 * The rights went away while a dialog is open (latch shut, session or admin
 * gone): the dialog must close. A running request is not interrupted (close()
 * waits for it); the tab reloads after it anyway.
 */
export function mustCloseDialog(s: FlowState, allowed: boolean): boolean {
  return s.dialog !== null && !allowed;
}

/** An approval not sent because its record changed (or vanished) since the dialog opened. */
export const NOT_SENT_CHANGED = 'Nicht gesendet: der Vorgang hat sich seit dem Öffnen des Dialogs geändert. Bitte den Dialog schließen und den Eintrag neu prüfen.';

/** What a failed request means, in a sentence (the server's message is never shown). */
export function failureText(err: unknown): string {
  if (!(err instanceof ShApiError)) {
    return 'Keine Antwort vom Server. Ob der Schritt ausgeführt wurde, ist unklar; die Anzeige wird neu geladen.';
  }
  if (err.code === 'not_sent') return 'Nicht gesendet: die Angaben sind unvollständig oder nicht bestätigt.';
  if (err.code === 'not_connected') return 'Nicht gesendet: keine Anmeldung bei Home Assistant.';
  if (err.code === 'timeout') return 'Keine Antwort in 30 s. Ob der Schritt ausgeführt wurde, ist unklar; die Anzeige wird neu geladen.';
  if (err.status === 409 && err.details.reason) return `Abgelehnt: ${routeText(err.details.reason)}`;
  if (err.status === 429) return routeText(err.details.reason ?? (err.code || 'rate_limited'));
  if (err.status === 400) {
    const what = [err.details.field, err.details.reason ? routeText(err.details.reason) : null].filter(Boolean).join(': ');
    return `Die Anfrage war nicht gültig${what ? ` (${what})` : ''}.`;
  }
  if (err.code) return routeText(err.code);
  return err.status !== null ? `Fehler ${err.status}.` : 'Fehler ohne Antwort.';
}

function successText(r: WriteResult): FlowMessage {
  return { ok: r.ok, text: r.ok ? routeText(r.code) : `Nicht ausgeführt: ${routeText(r.code)}`, reason: r.ok ? null : r.code };
}

/** The machine-readable reason of a failed request (null: none to name). */
export function failureReason(err: unknown): string | null {
  if (!(err instanceof ShApiError)) return 'network';
  return err.details.reason ?? (err.code || null);
}

/** The language of the notice: German for a German Home Assistant (or none known), English otherwise. */
export function langOf(language: string | null | undefined): ShLang {
  return typeof language === 'string' && language !== '' && !/^de\b/i.test(language) ? 'en' : 'de';
}

export interface RefusalView {
  title: string;
  reason: string;
  hint: string;
  close: string;
}

/**
 * What the visible notice of a refused or failed step says (1.59.10): never
 * shown for a success. German: the sentence of the flow and the hint of the
 * code; English: the English text of the code, or "refused" with the code.
 */
export function refusalView(m: FlowMessage | null | undefined, lang: ShLang = 'de'): RefusalView | null {
  if (!m || m.ok) return null;
  const t = NOTICE_TEXT[lang];
  const code = m.reason ?? null;
  // the server refused (a 409, 403 …); not sent or no login: "not carried out"
  const refused = code !== null && !['network', 'timeout', 'not_connected', 'not_sent', 'not_sent_changed'].includes(code);
  // no answer: whether the step ran is not known (review P2-1)
  const title = code === 'network' || code === 'timeout' ? t.title_unclear
    : !refused ? t.title_failed
    : m.step === 'preflight' ? t.title_preflight
    : m.step === 'approve' ? t.title_approve
    : t.title_other;
  if (lang === 'en') {
    const reason = code !== null && REASON_TEXT_EN[code] ? REASON_TEXT_EN[code] : `${t.unknown_reason}${code ? ` (${code})` : ''}.`;
    return { title, reason, hint: (code !== null && REFUSAL_HINT_EN[code]) || t.hint_default, close: t.close };
  }
  return { title, reason: m.text, hint: (code !== null && REFUSAL_HINT[code]) || t.hint_default, close: t.close };
}

/** The notice belongs next to the button of the shown record (else at the top of the tab). */
export function noticeInDetail(m: FlowMessage | null | undefined, shownActionId: string | null | undefined): boolean {
  return !!m && !m.ok && !!m.actionId && m.actionId === shownActionId && (m.step === 'preflight' || m.step === 'approve');
}

export interface ShFlow {
  readonly state: FlowState;
  open(target: DialogTarget): void;
  close(): void;
  /** Clears the last result (the visible notice); nothing while a request runs. */
  dismiss(): void;
  setAck(value: boolean): void;
  /** Ticks or unticks the box of one router of `list` (the list the dialog shows now). */
  setNeighbourAck(token: string, value: boolean, list: readonly Neighbour[]): void;
  /**
   * Sends the one request of the open dialog; resolves when it ended (or at
   * once when nothing may be sent). `current`: the record as the tab holds
   * it now (needed for an approval).
   */
  confirm(current?: TicketRecord | null): Promise<void>;
}

export function createShFlow(o: {
  write: ShWriteApi;
  onChange: (s: FlowState) => void;
  /** After every answer (success or not): reload what the server stores now; `result` null: failed. */
  onDone?: (target: DialogTarget, result: WriteResult | null) => void;
}): ShFlow {
  let state: FlowState = FLOW_INIT;
  const set = (patch: Partial<FlowState>) => {
    state = { ...state, ...patch };
    o.onChange(state);
  };
  function send(t: DialogTarget, ack: boolean, neighbours: string[]): Promise<WriteResult> {
    switch (t.kind) {
      case 'mode': return o.write.setMode(t.routerId as string, t.mode as 'observe' | 'approval');
      case 'preflight': return o.write.preflight(t.actionId as string);
      case 'reject': return o.write.reject(t.actionId as string);
      case 'cancel': return o.write.cancel(t.actionId as string);
      case 'escalate': return o.write.escalate(t.actionId as string);
      case 'release_stuck': return o.write.releaseStuck(t.actionId as string);
      case 'hold_release': return o.write.releaseHold(t.routerId as string);
      case 'fleet_release': return o.write.releaseHold(null);
      case 'breaker_ack': return o.write.acknowledgeBreaker(t.routerId as string, t.actionType as string, t.component as string);
      case 'approve':
        return o.write.approve(t.actionId as string, {
          // the real state of the checkbox: shWriteApi refuses anything but true (E3)
          bindingHash: t.bindingHash as string, fingerprint: t.fingerprint as string, savedConfigIsRunning: ack,
          neighboursConfirmed: neighbours,
        });
    }
  }
  return {
    get state() {
      return state;
    },
    open(target) {
      if (state.busy) return;
      set({ dialog: { ...target }, ack: false, neighbourKey: null, neighbourAcks: [], result: null });
    },
    close() {
      if (state.busy) return;
      set({ dialog: null, ack: false, neighbourKey: null, neighbourAcks: [] });
    },
    dismiss() {
      if (state.busy || state.result === null) return;
      set({ result: null });
    },
    setAck(value) {
      if (state.busy || !state.dialog) return;
      set({ ack: value === true });
    },
    setNeighbourAck(token, value, list) {
      if (state.busy || state.dialog?.kind !== 'approve' || !list.some(n => n.token === token)) return;
      const key = neighbourListKey(list);
      // ticks of another list are dropped: a changed list starts unticked
      const base = state.neighbourKey === key ? state.neighbourAcks.filter(t => t !== token) : [];
      set({ neighbourKey: key, neighbourAcks: value === true ? [...base, token] : base });
    },
    async confirm(current = null) {
      if (!canConfirm(state, current)) {
        // 1.59.10: a click that sends nothing says so (the silent "Freigeben und ausführen" of
        // the TODO): an open approval whose record changed since the dialog opened, or is gone
        const t = state.dialog;
        if (t && !state.busy && t.kind === 'approve' && targetComplete(t) && state.ack && !ticketMatches(t, current)) {
          set({ result: { ok: false, text: NOT_SENT_CHANGED, reason: 'not_sent_changed', step: t.kind, actionId: t.actionId ?? null } });
        }
        return;
      }
      const target = state.dialog as DialogTarget;
      const ack = state.ack;
      const neighbours = ackedNeighbours(state, current?.neighboursToConfirm);
      set({ busy: true, result: null });
      let result: FlowMessage;
      let answer: WriteResult | null = null;
      try {
        answer = await send(target, ack, neighbours);
        result = successText(answer);
      } catch (err) {
        result = { ok: false, text: failureText(err), reason: failureReason(err) };
      }
      // which step of which record: the tab shows the notice next to its button
      result = { ...result, step: target.kind, actionId: target.actionId ?? null };
      set({ busy: false, dialog: null, ack: false, neighbourKey: null, neighbourAcks: [], result });
      o.onDone?.(target, answer);
    },
  };
}
