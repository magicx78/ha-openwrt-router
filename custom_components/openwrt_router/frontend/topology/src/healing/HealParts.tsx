/** Parts both views of Self-Healing share: the choice and the consent. */

import React, { useId, useState } from 'react';
import type { Automation, Choice } from './healApi';
import { CHOICES, CONSENT_FACTS, CONSENT_LABEL, isLocked, mayChoose } from './healModel';

/** Asked once before the automatic is switched on. */
export function Consent({ busy, onYes, onCancel }: { busy: boolean; onYes: () => void; onCancel: () => void }) {
  const [ack, setAck] = useState(false);
  return (
    <div className="heal-consent" role="group" aria-label="Automatisch reparieren einschalten">
      <ul>{CONSENT_FACTS.map(f => <li key={f}>{f}</li>)}</ul>
      <label className="heal-check">
        <input type="checkbox" checked={ack} disabled={busy} onChange={e => setAck(e.target.checked)} />
        <span>{CONSENT_LABEL}</span>
      </label>
      <div className="heal-buttons">
        <button type="button" className="simple-link heal-main" disabled={!ack || busy} onClick={onYes}>Einschalten</button>
        <button type="button" className="simple-link" disabled={busy} onClick={onCancel}>Abbrechen</button>
      </div>
    </div>
  );
}

/** The three choices for the whole home; "auto" asks for the consent first. */
export function ChoicePicker({ data, busy, choose }: {
  data: Automation; busy: boolean; choose: (c: Choice, consent?: boolean) => Promise<boolean>;
}) {
  const group = useId();
  const [consent, setConsent] = useState(false);
  const may = mayChoose(data);
  return (
    <>
      <div className="heal-choices" role="radiogroup" aria-label="Was darf die Selbstheilung?">
        {CHOICES.map(c => {
          const locked = isLocked(data, c.id);
          const on = data.choice === c.id;
          return (
            <label key={c.id} className={`heal-choice${on ? ' heal-choice--on' : ''}${locked && !on ? ' heal-choice--locked' : ''}`}>
              <input type="radio" name={group} checked={on} disabled={!may || locked || busy}
                onChange={() => { if (c.id === 'auto') setConsent(true); else { setConsent(false); void choose(c.id); } }} />
              <span>
                <strong>{c.title}{locked && !on && <em> noch gesperrt</em>}</strong>
                <small>{c.text}</small>
              </span>
            </label>
          );
        })}
      </div>
      {consent && !isLocked(data, 'auto') && (
        <Consent busy={busy} onCancel={() => setConsent(false)}
          onYes={() => { void choose('auto', true).then(ok => { if (ok) setConsent(false); }); }} />
      )}
    </>
  );
}
