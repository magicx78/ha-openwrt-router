/**
 * SheetCard — "Notfallblatt" in "Einfach": print the sheet, save it, and for
 * administrators enter what only the household knows. Nothing here talks to a
 * router.
 */

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import type { TopologyData } from '../types';
import { sheetErrorText, type SheetApi, type SheetData, type SheetNotes } from './sheetApi';
import { missingText, sheetDevices, TEXT_MAX, type SheetDevice } from './sheetModel';
import { SheetPaper } from './SheetPaper';
import paperCSS from './paper.css?inline';
import { isHomeAssistantApp, printSheet, saveSheet } from './sheetPrint';

type TextKey = Exclude<keyof SheetNotes, 'places' | 'no_modem'>;

export function SheetForm({ devices, data, busy, onSave, onCancel }: {
  devices: SheetDevice[];
  data: SheetData;
  busy: boolean;
  onSave: (notes: SheetNotes) => void;
  onCancel: () => void;
}) {
  const [n, setN] = useState<SheetNotes>(data.notes);
  const field = (key: TextKey, label: string, more: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <label>
      {label}
      <input type="text" maxLength={TEXT_MAX} disabled={busy} value={n[key]} onChange={e => setN({ ...n, [key]: e.target.value })} {...more} />
    </label>
  );
  return (
    <form className="record-form nsheet-form" onSubmit={e => { e.preventDefault(); onSave(n); }}>
      <p className="record-form__hint">Schreib so, dass es auch Besuch findet, zum Beispiel „Flur, oben auf dem Schrank“.</p>
      {devices.map(d => (
        <label key={d.key}>
          Wo steht „{d.name}“?
          <input
            type="text"
            maxLength={TEXT_MAX}
            disabled={busy}
            placeholder={data.areas[d.key] ?? ''}
            value={n.places[d.key] ?? ''}
            onChange={e => setN({ ...n, places: { ...n.places, [d.key]: e.target.value } })}
          />
        </label>
      ))}
      <label className="record-form__check record-form__wide">
        <input type="checkbox" disabled={busy} checked={n.no_modem} onChange={e => setN({ ...n, no_modem: e.target.checked })} />
        Es gibt kein Modem, der Hauptrouter hängt direkt am Anschluss
      </label>
      {!n.no_modem && field('modem_place', 'Wo steht das Modem (Kasten vom Anbieter)?')}
      {field('provider', 'Internet-Anbieter')}
      {field('provider_phone', 'Telefon des Anbieters bei Störungen', { inputMode: 'tel' })}
      {field('helper', 'Wer kann helfen?')}
      {field('helper_phone', 'Telefon dieser Person', { inputMode: 'tel' })}
      <p className="record-form__hint">Wer das Panel sehen darf, sieht auch diese Angaben. Schreib keine Passwörter hinein: Dafür ist auf dem Blatt ein leeres Feld zum Ausfüllen mit dem Stift.</p>
      <div className="record-form__buttons">
        <button type="submit" className="record-form__save" disabled={busy}>Speichern</button>
        <button type="button" disabled={busy} onClick={onCancel}>Abbrechen</button>
      </div>
    </form>
  );
}

/** The sheet in a shadow root of its own: no rule of the dark panel reaches the paper. */
function Preview({ onRoot, root, children }: { onRoot: (root: ShadowRoot) => void; root: ShadowRoot | null; children: React.ReactNode }) {
  const host = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (host.current) onRoot(host.current.shadowRoot ?? host.current.attachShadow({ mode: 'open' }));
  }, [onRoot]);
  return <div className="nsheet-preview" ref={host}>{root && createPortal(<><style>{paperCSS}</style>{children}</>, root)}</div>;
}

interface Props {
  api: SheetApi;
  topology: TopologyData;
  /** Tests render without a request. */
  initial?: SheetData | null;
  inApp?: boolean;
}

export function SheetCard({ api, topology, initial = null, inApp = isHomeAssistantApp(typeof navigator === 'undefined' ? '' : navigator.userAgent) }: Props) {
  const [data, setData] = useState<SheetData | null>(initial);
  const [edit, setEdit] = useState(false);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const devices = useMemo(() => sheetDevices(topology), [topology]);
  const [root, setRoot] = useState<ShadowRoot | null>(null);
  const cleanup = useRef<() => void>(() => {});
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    // Without an answer there is simply no card; the rest of the page works on.
    api.load().then(d => { if (alive.current) setData(d); }, () => {});
    return () => { alive.current = false; cleanup.current(); };
  }, [api]);

  if (!data || devices.length === 0) return null;

  const save = async (notes: SheetNotes) => {
    setBusy(true);
    setError(null);
    try {
      const next = await api.save(notes);
      if (alive.current) { setData(next); setEdit(false); }
    } catch (err) {
      if (alive.current) setError(sheetErrorText(err));
    } finally {
      if (alive.current) setBusy(false);
    }
  };
  const article = () => root?.querySelector('article')?.outerHTML ?? '';
  const file = () => void saveSheet(article(), inApp).then(() => { if (alive.current) setSaved(true); });
  const missing = missingText(devices, data);

  return (
    <section className="simple-card">
      <h2>Notfallblatt</h2>
      <p className="nsheet-note">Eine Seite auf Papier, die auch ohne Internet hilft: was neu zu starten ist, wo es steht und wen man anruft. Häng sie zum Beispiel neben den Hauptrouter.</p>
      {error && <div className="guest-error" role="alert">{error}</div>}
      {edit ? (
        <SheetForm devices={devices} data={data} busy={busy} onSave={n => void save(n)} onCancel={() => { setError(null); setEdit(false); }} />
      ) : (
        <>
          {missing && (
            <p className="nsheet-note">
              {missing} {data.can_edit ? 'Trag es hier ein oder später mit dem Stift auf dem Papier.' : 'Das geht mit dem Stift auf dem Papier.'}
            </p>
          )}
          <div className="nsheet-buttons">
            {!inApp && <button type="button" className="simple-link" onClick={() => { cleanup.current = printSheet(article()); }}>Drucken</button>}
            <button type="button" className="simple-link" onClick={file}>Als Datei speichern</button>
            {data.can_edit && <button type="button" className="simple-link" onClick={() => setEdit(true)}>Angaben eintragen</button>}
          </div>
          {inApp && <p className="nsheet-note">Die Home-Assistant-App kann nicht selbst drucken. Speichere das Blatt, öffne die Datei und wähle dort „Teilen“ und „Drucken“, oder öffne Home Assistant im Browser.</p>}
          <p className="nsheet-note" role="status">
            {saved && 'Die Datei liegt auf diesem Gerät und lässt sich auch ohne Internet öffnen.'}
          </p>
        </>
      )}
      <details className="simple-help" hidden={edit}>
        <summary>Blatt ansehen</summary>
        <Preview root={root} onRoot={setRoot}><SheetPaper devices={devices} data={data} now={new Date()} /></Preview>
      </details>
    </section>
  );
}
