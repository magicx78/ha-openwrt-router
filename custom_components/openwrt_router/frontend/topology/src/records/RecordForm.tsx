/**
 * RecordForm — name, kind, owner and note of one device: the same form in
 * "Einfach" and "Experte". The panel hands its client over once (context), so
 * a device can be edited wherever it is shown.
 */

import React, { createContext, useContext, useState } from 'react';
import { isLocallyAdministered } from '../utils/clientName';
import { saveErrorText, type DeviceRecord, type RecordApi } from './recordApi';
import { inputOf, KINDS, LIMITS } from './recordModel';

const RecordContext = createContext<RecordApi | undefined>(undefined);
export const RecordProvider = RecordContext.Provider;
export const useRecordApi = (): RecordApi | undefined => useContext(RecordContext);

interface FormProps {
  api: RecordApi;
  mac: string;
  record?: DeviceRecord | null;
  /** The name shown today, if nobody entered one. */
  shownName: string;
  onClose: (saved: boolean) => void;
}

export function RecordForm({ api, mac, record, shownName, onClose }: FormProps) {
  const [input, setInput] = useState(() => inputOf(record));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (field: keyof typeof input) => (e: { target: { value: string } }) =>
    setInput(old => ({ ...old, [field]: e.target.value }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.save(mac, input);
      onClose(true);
    } catch (err) {
      setError(saveErrorText(err));
      setBusy(false);
    }
  };

  return (
    <form className="record-form" onSubmit={e => void submit(e)}>
      <label>
        Name
        <input type="text" value={input.name} maxLength={LIMITS.name} placeholder={shownName} onChange={set('name')} />
      </label>
      <label>
        Art
        <select value={input.kind} onChange={set('kind')}>
          <option value="">Nicht angegeben</option>
          {KINDS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
      </label>
      <label>
        Besitzer
        <input type="text" value={input.owner} maxLength={LIMITS.owner} onChange={set('owner')} />
      </label>
      <label className="record-form__wide">
        Notiz
        <textarea rows={3} value={input.note} maxLength={LIMITS.note} onChange={set('note')} />
      </label>
      <p className="record-form__hint">
        Gespeichert wird nur in Home Assistant, nicht auf den Routern. Besitzer und Notiz sehen nur Administratoren.
        {isLocallyAdministered(mac) && ' Dieses Gerät nutzt eine private Adresse. Wechselt es sie, musst du den Namen neu eintragen.'}
      </p>
      {error && <p className="record-form__error" role="alert">{error}</p>}
      <div className="record-form__buttons">
        <button type="submit" className="record-form__save" disabled={busy}>{busy ? 'Speichert …' : 'Speichern'}</button>
        <button type="button" disabled={busy} onClick={() => onClose(false)}>Abbrechen</button>
      </div>
    </form>
  );
}

/** "Name und Notiz ändern" for administrators; nothing for everyone else. */
export function RecordEdit({ mac, record, shownName, onSaved }: {
  mac: string; record?: DeviceRecord | null; shownName: string; onSaved?: () => void;
}) {
  const api = useRecordApi();
  const [open, setOpen] = useState(false);
  if (!api?.isAdmin() || !mac) return null;
  if (!open) {
    return <button type="button" className="record-edit" onClick={() => setOpen(true)}>Name und Notiz ändern</button>;
  }
  return (
    <RecordForm
      api={api}
      mac={mac}
      record={record}
      shownName={shownName}
      onClose={saved => { setOpen(false); if (saved) onSaved?.(); }}
    />
  );
}
