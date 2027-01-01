/**
 * plainError.ts — one wording for a request that failed.
 *
 * Every card used to turn a failed request into its own sentence, and three
 * places showed the raw text ("HTTP 500: …"). This is the shared base: what
 * happened in plain words, and the technical line apart from it, to be shown
 * only on request ("Technische Angabe") or in the view "Experte".
 *
 * A card that knows more (its own reason codes) asks its own table first and
 * falls back to plainErrorText. Rules: docs/panel-look.md, "Fehlertexte".
 */

import { READ_LATE_TEXT } from './readLimit.ts';

/** A record had to be on disk before a change on the router and was refused (code `not_stored`). */
export const NOT_STORED_TEXT = 'Home Assistant kann gerade nicht speichern, vielleicht ist der Speicher voll. Am Router wurde nichts geändert.';

export type ErrorKind = 'session' | 'rights' | 'gone' | 'starting' | 'input' | 'busy' | 'slow' | 'offline' | 'failed';

export interface PlainError {
  kind: ErrorKind;
  /** One or two plain sentences: what happened and what to do. */
  text: string;
  /** The technical line ("HTTP 500: …"), null when there is none. */
  detail: string | null;
  status: number | null;
}

const TEXT: Record<ErrorKind, string> = {
  session: 'Die Anmeldung ist abgelaufen. Lade die Seite neu.',
  rights: 'Das dürfen nur Administratoren.',
  gone: 'Das ist gerade nicht verfügbar. Vielleicht startet Home Assistant oder die Integration neu. Versuche es in einer Minute noch einmal.',
  starting: 'Die Auswertung startet noch. Versuche es gleich noch einmal.',
  input: 'Diese Eingabe geht nicht. Prüfe die Felder.',
  busy: 'Das waren zu viele Versuche. Warte eine Minute.',
  slow: READ_LATE_TEXT,
  offline: 'Home Assistant antwortet nicht. Prüfe, ob dein Gerät mit dem Netz verbunden ist.',
  failed: 'Das hat nicht geklappt. Versuche es in einer Minute noch einmal.',
};

/** The HTTP status of a failed request, also where only the text carries it. */
export function errorStatus(err: unknown): number | null {
  if (err && typeof err === 'object') {
    const e = err as { status?: unknown; status_code?: unknown };
    if (typeof e.status === 'number') return e.status;
    if (typeof e.status_code === 'number') return e.status_code;
    if ('status' in e && e.status === null) return null;
  }
  const m = /\bHTTP (\d{3})\b/.exec(err instanceof Error ? err.message : String(err));
  return m ? Number(m[1]) : null;
}

export function errorKind(status: number | null, err?: unknown): ErrorKind {
  if (status === 401) return 'session';
  if (status === 403) return 'rights';
  if (status === 404 || status === 410) return 'gone';
  if (status === 503) return 'starting';
  if (status === 400 || status === 422) return 'input';
  if (status === 429) return 'busy';
  // 408: the panel gave a read up (api.withReadLimit); 504: a proxy in between did.
  if (status === 408 || status === 504) return 'slow';
  if (status !== null) return 'failed';
  // No answer at all: the browser reports a TypeError ("Failed to fetch",
  // "Load failed", "NetworkError …"). Any other TypeError is a bug, not the network.
  return err instanceof TypeError && /fetch|network|load failed/i.test(err.message) ? 'offline' : 'failed';
}

/**
 * A request that may have arrived although no answer came back: a proxy in
 * between gave up (502, 504) or the connection broke. For a read that is just
 * "too slow". For a write nobody knows whether it was carried out, so the
 * panel must neither call it failed nor tell the person to send it again.
 */
export function isUnconfirmed(err: unknown): boolean {
  const status = errorStatus(err);
  if (status === 502 || status === 504) return true;
  return status === null && errorKind(status, err) === 'offline';
}

/** The shared sentence for a write without a confirmation. */
export const UNCONFIRMED_TEXT = 'Home Assistant hat noch keine Bestätigung geliefert. Prüfe zuerst, ob die Änderung schon angekommen ist.';

/** The technical line of an error; null when it says nothing. */
export function errorDetail(err: unknown): string | null {
  const raw = err instanceof Error ? err.message : typeof err === 'string' ? err : '';
  const text = raw.trim();
  return text ? text.slice(0, 300) : null;
}

export function plainError(err: unknown): PlainError {
  const status = errorStatus(err);
  const kind = errorKind(status, err);
  return { kind, text: TEXT[kind], detail: errorDetail(err), status };
}

/** Only the plain sentence. */
export const plainErrorText = (err: unknown): string => plainError(err).text;
