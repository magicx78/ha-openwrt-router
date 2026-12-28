/**
 * SwitchControl — one button to switch a service of the router on or off,
 * with a question first. useSwitchControl gives button and question apart, for
 * a line of a table (SwitchTable). What it shows as state comes from the router; a
 * press never changes the shown state by itself.
 */

import React, { useEffect, useRef, useState } from 'react';
import { switchErrorKey, switchErrorText, untilText, type SetSwitch } from './switchApi';

export interface SwitchProps {
  /** The switch entity. */
  entity: string;
  /** What is switched, for the button's label ("VPN wg0"). */
  name: string;
  on: boolean;
  /** What happens then; shown before the press counts. */
  offText: string;
  onText: string;
  /** Words on the button when there are also buttons for the single parts. */
  offLabel?: string;
  onLabel?: string;
  /** What is at stake when somebody is connected right now. */
  usedText?: string;
  setSwitch: SetSwitch;
  /** Offer to switch on for some hours only. */
  timed?: boolean;
  /** ISO time at which it switches off by itself. */
  openUntil?: string | null;
  /** Ask for the state again. */
  onDone: () => void;
}

const TUNNEL_USED = 'Gerade ist jemand über dieses VPN verbunden. Bist du das selbst, sperrst du dich aus, bis der Router neu startet.';
/** The choices beside "for good". */
const HOURS = [1, 4, 24];
/** A router needs a moment until its state is the new one. */
const ASK_AGAIN_MS = [0, 5_000, 20_000];

export function useSwitchControl({ entity, name, on, offText, onText, offLabel = 'Ausschalten', onLabel = 'Einschalten', usedText = TUNNEL_USED, setSwitch, timed = false, openUntil = null, onDone }: SwitchProps): { button: React.ReactNode; dialog: React.ReactNode; until: string | null; asking: boolean } {
  const [step, setStep] = useState<'idle' | 'ask' | 'busy' | 'used' | 'sent'>('idle');
  const [error, setError] = useState<string | null>(null);
  const alive = useRef(true);
  const timers = useRef<Array<ReturnType<typeof setTimeout>>>([]);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      timers.current.forEach(clearTimeout);
    };
  }, []);

  // The state followed: the note about waiting is over.
  useEffect(() => setStep(s => (s === 'sent' ? 'idle' : s)), [on, openUntil]);

  const press = async (hours?: number) => {
    setStep('busy');
    setError(null);
    try {
      await setSwitch(entity, !on, hours);
      if (!alive.current) return;
      setStep('sent');
      timers.current = [
        ...ASK_AGAIN_MS.map(ms => setTimeout(onDone, ms)),
        setTimeout(() => { if (alive.current) setStep(s => (s === 'sent' ? 'idle' : s)); }, 25_000),
      ];
    } catch (err) {
      if (!alive.current) return;
      // Somebody uses the tunnel: the entity takes a second press within a minute.
      if (['tunnel_in_use', 'vpn_access_in_use'].includes(switchErrorKey(err))) {
        setStep('used');
      } else {
        setStep('idle');
        setError(switchErrorText(err));
      }
    }
  };

  const asking = step === 'ask' || step === 'used';
  const button = (
    <button type="button" className={!on ? 'simple-link btn-go' : 'simple-link'} disabled={step === 'busy' || asking} aria-label={on ? `${name} ausschalten` : `${name} einschalten`} onClick={() => { setError(null); setStep('ask'); }}>
      {step === 'busy' ? 'Einen Moment …' : on ? offLabel : onLabel}
    </button>
  );
  const dialog = asking || step === 'sent' || error ? (
    <>
      {asking && (
        <div className="remote-ask" role="alert">
          <p>{step === 'used' ? usedText : on ? offText : onText}</p>
          {timed && !on && <p>Mit einer Zeit schaltet Home Assistant danach von selbst wieder aus.</p>}
          <button type="button" className={`simple-link ${on ? 'btn-danger' : 'btn-go'}`} onClick={() => void press()}>
            {step === 'used' ? 'Trotzdem ausschalten' : on ? 'Ja, ausschalten' : 'Ja, einschalten'}
          </button>
          {' '}
          {timed && !on && HOURS.map(h => (
            <React.Fragment key={h}>
              <button type="button" className="simple-link" onClick={() => void press(h)}>{h === 1 ? 'Nur 1 Stunde' : `Nur ${h} Stunden`}</button>{' '}
            </React.Fragment>
          ))}
          <button type="button" className="simple-link" onClick={() => setStep('idle')}>Abbrechen</button>
        </div>
      )}
      {step === 'sent' && <div className="simple-note" role="status">Der Router hat es übernommen. Die Anzeige folgt gleich.</div>}
      {error && <div className="guest-error" role="alert">{error}</div>}
    </>
  ) : null;
  return { button: step === 'sent' ? null : button, dialog, until: on && openUntil ? untilText(openUntil) : null, asking };
}

export function SwitchControl(props: SwitchProps) {
  const { button, dialog, until, asking } = useSwitchControl(props);
  return (
    <div className="remote-switch">
      {until && <div className="simple-note">Schaltet sich von selbst aus: {until} Uhr.</div>}
      {!asking && button}
      {dialog}
    </div>
  );
}
