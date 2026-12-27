/** WakeButton — "Aufwecken" for administrators: Home Assistant sends the wake signal, no router does. */

import React, { useState } from 'react';
import { wakeErrorText, type KnownDevice } from './recordApi';
import { canWake, wakeText } from './recordModel';
import { useRecordApi } from './RecordForm';

export function WakeButton({ device }: { device: KnownDevice }) {
  const api = useRecordApi();
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ text: string; failed: boolean } | null>(null);
  if (!api?.isAdmin() || !canWake(device)) return null;

  const wake = async () => {
    setBusy(true);
    setResult(null);
    try {
      setResult({ text: wakeText(await api.wake(device.mac)), failed: false });
    } catch (err) {
      setResult({ text: wakeErrorText(err), failed: true });
    }
    setBusy(false);
  };

  return (
    <div className="record-wake">
      <button type="button" className="record-edit" disabled={busy} onClick={() => void wake()}>
        {busy ? 'Sendet …' : 'Aufwecken'}
      </button>
      {result && <p className={result.failed ? 'record-form__error' : 'record-form__hint'} role={result.failed ? 'alert' : 'status'}>{result.text}</p>}
    </div>
  );
}
