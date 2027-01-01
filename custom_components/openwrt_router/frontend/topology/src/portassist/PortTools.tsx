/**
 * PortTools — what hangs the assistant into the two views: the button for a
 * new access with what was removed below it, and "Löschen" / "Ändern" for one
 * line of the list.
 */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useReadOrder } from '../brand/useLatestRead';
import type { PortSwitch } from '../openings/openingsApi';
import { onUndone } from '../changes/changeApi';
import { editErrorText, type EditApi, type EditInfo } from './assistApi';
import { accessOf, removedText } from './assistModel';
import { PortAssistant } from './PortAssistant';
import { PortForm } from './PortForm';

/** What the forms need. Null while loading and where the backend has no such route: then nothing is offered. */
export function useEditInfo(api: EditApi | undefined): { info: EditInfo | null; reload: () => void } {
  const [info, setInfo] = useState<EditInfo | null>(null);
  const alive = useRef(true);
  // reloaded after a change: the answer asked before it must not come last
  const order = useReadOrder();
  const reload = useCallback(() => {
    const turn = order.ask();
    api?.info().then(next => { if (alive.current && turn.take()) setInfo(next); }, () => { /* the list itself says what is wrong */ });
  }, [api, order]);
  useEffect(() => {
    alive.current = true;
    reload();
    const quiet = onUndone(reload);
    return () => { alive.current = false; quiet(); };
  }, [reload]);
  return { info, reload };
}

interface NewProps {
  api: EditApi;
  info: EditInfo;
  /** Also offer the form with every field. */
  expert?: boolean;
  onChanged: () => void;
}

export function NewAccess({ api, info, expert = false, onChanged }: NewProps) {
  const [open, setOpen] = useState<'assistant' | 'form' | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const alive = useRef(true);
  const start = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);
  if (info.routers.length === 0) return null;
  const close = () => { setOpen(null); setTimeout(() => start.current?.focus({ preventScroll: true }), 0); };
  // The form writes at once, so it waits for the permission; the assistant asks for it.
  const ready = info.routers.filter(r => r.allowed);
  const removed = info.routers.flatMap(r => r.removed.map(item => ({ router: r.id, item })));

  const restore = async (router: string, id: string) => {
    setBusy(id);
    setError(null);
    try {
      await api.restore(router, id);
      onChanged();
    } catch (err) {
      if (alive.current) setError(editErrorText(err));
    } finally {
      if (alive.current) setBusy(null);
    }
  };

  if (open === 'assistant') return <PortAssistant api={api} info={info} onChanged={onChanged} onClose={close} />;
  if (open === 'form') return <PortForm api={api} info={info} router={ready[0].id} line={null} onChanged={onChanged} onClose={close} />;
  return (
    <div className="assist-start">
      <button type="button" ref={start} className="simple-link btn-go" onClick={() => setOpen('assistant')}>
        {expert ? 'Neue Freigabe mit Assistent' : 'Neuen Zugang einrichten'}
      </button>
      {expert && ready.length > 0 && <button type="button" className="simple-link" onClick={() => setOpen('form')}>Selbst eintragen</button>}
      {removed.length > 0 && (
        <details className="simple-help">
          <summary>Gelöschte Zugänge ({removed.length})</summary>
          <ul className="assist-removed">
            {removed.map(({ router, item }) => (
              <li key={item.id}>
                <span>{item.name}<span className="assist-help">Gelöscht am {removedText(item.at)} Uhr</span></span>
                <button type="button" className="simple-link btn-go" disabled={busy !== null} aria-label={`${item.name} wiederherstellen`} onClick={() => void restore(router, item.id)}>
                  {busy === item.id ? 'Einen Moment …' : 'Wiederherstellen'}
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
      {error && <div className="guest-error" role="alert">{error}</div>}
    </div>
  );
}

export type Tool = 'remove' | 'change';

export function ToolButtons({ line, open, onOpen, change = false }: { line: PortSwitch; open: boolean; onOpen: (tool: Tool) => void; change?: boolean }) {
  return (
    <span className="assist-tools">
      {change && line.form && <button type="button" className="simple-link" disabled={open} aria-label={`${line.name} ändern`} onClick={() => onOpen('change')}>Ändern</button>}
      <button type="button" className="simple-link" disabled={open} aria-label={`${line.name} löschen`} onClick={() => onOpen('remove')}>Löschen</button>
    </span>
  );
}

interface LineProps {
  api: EditApi;
  router: string;
  line: PortSwitch;
  /** Every switch of this router: an access can have several. */
  all: PortSwitch[];
  onChanged: () => void;
}

/** The question before removing, or the form to change. */
export function ToolDialog({ tool, api, info, router, line, all, onChanged, onClose }: LineProps & { tool: Tool; info: EditInfo; onClose: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);
  if (tool === 'change') return <PortForm api={api} info={info} router={router} line={line} onChanged={onChanged} onClose={onClose} />;
  const access = accessOf(line, all);

  const remove = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.remove(router, access.sections, access.name);
      onChanged();
      if (alive.current) onClose();
    } catch (err) {
      if (alive.current) setError(editErrorText(err));
    } finally {
      if (alive.current) setBusy(false);
    }
  };
  return (
    <div className="remote-ask" role="alert">
      <p>
        <strong>„{access.name}“ löschen?</strong> Aus dem Internet ist der Dienst dahinter dann nicht mehr erreichbar.
        {access.sections.length > 1 && ` Dazu gehören ${access.sections.length} Einträge, sie werden zusammen gelöscht.`}
        {' '}Du kannst es unter „Gelöschte Zugänge“ zurückholen.
      </p>
      {!line.group && <p>Dieser Eintrag wurde nicht hier angelegt. Lösche ihn nur, wenn du weißt, wofür er da ist.</p>}
      {line.origin === 'rule' && <p>Er öffnet einen Dienst auf dem Router selbst, zum Beispiel das VPN. Bist du gerade darüber verbunden, sperrst du dich aus.</p>}
      <button type="button" className="simple-link btn-danger" disabled={busy} onClick={() => void remove()}>{busy ? 'Einen Moment …' : 'Ja, löschen'}</button>{' '}
      <button type="button" className="simple-link" disabled={busy} onClick={onClose}>Abbrechen</button>
      {error && <div className="guest-error" role="alert">{error}</div>}
    </div>
  );
}

/** "Einfach": the button to remove what was made here. */
export function LineTools({ info, ...rest }: LineProps & { info: EditInfo }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="assist-line">
      {open
        ? <ToolDialog {...rest} info={info} tool="remove" onClose={() => setOpen(false)} />
        : <ToolButtons line={rest.line} open={false} onOpen={() => setOpen(true)} />}
    </div>
  );
}
