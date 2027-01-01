/** WakeButton — "Aufwecken" for administrators: Home Assistant sends the wake signal, no router does. */

import React from 'react';
import { ActionNote } from '../brand/Controls';
import { useActionState } from '../brand/useActionState';
import { WAKE_UNCLEAR_TEXT, wakeErrorText, type KnownDevice } from './recordApi';
import { canWake, wakeText } from './recordModel';
import { useRecordApi } from './RecordForm';

export function WakeButton({ device }: { device: KnownDevice }) {
  const api = useRecordApi();
  const action = useActionState();
  if (!api?.isAdmin() || !canWake(device)) return null;

  const wake = () => void action.run(() => api.wake(device.mac), { text: 'Sendet …', done: wakeText, errorText: wakeErrorText, unclearText: WAKE_UNCLEAR_TEXT });

  return (
    <div className="record-wake">
      <button type="button" className="record-edit" disabled={action.busy} onClick={wake}>
        {action.busy ? 'Sendet …' : 'Aufwecken'}
      </button>
      {(!action.busy || action.state.slow) && <ActionNote state={action.state} onRetry={wake} />}
    </div>
  );
}
