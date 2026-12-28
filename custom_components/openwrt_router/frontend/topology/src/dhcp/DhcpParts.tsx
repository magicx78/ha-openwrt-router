/** DhcpParts — what the DHCP card, the DHCP tab and a device's row share. */

import React, { useState } from 'react';
import type { DhcpApi, DhcpChange, DhcpDevice, DhcpState, Finding } from './dhcpApi';
import {
  PHASES, addressLine, deviceName, findingText, lineText, reasonText, runHead, runTitle, timeText, toneOf, warningText,
} from './dhcpModel';
import type { Tone } from '../simple/simpleModel';
import type { Dhcp } from './useDhcp';

const SIGN: Record<Tone, string> = { ok: '✓', warn: '!', bad: '✕', unknown: '·' };

export function Head({ tone, text }: { tone: Tone; text: string }) {
  return (
    <div className={`dhcp-head simple-tone--${tone}`} role="status">
      <span className="simple-sign" aria-hidden="true">{SIGN[tone]}</span>
      <strong className="dhcp-head__title">{text}</strong>
    </div>
  );
}

/** A real switch: the whole label is the target. */
export function Toggle({ on, label, disabled, onChange }: { on: boolean; label: string; disabled?: boolean; onChange: (on: boolean) => void }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={label} className="dhcp-switch" disabled={disabled} onClick={() => onChange(!on)}>
      <span className="dhcp-switch__track" aria-hidden="true"><span className="dhcp-switch__knob" /></span>
    </button>
  );
}

/** The question before a change, at the place where it was asked for. */
export function Ask({ at, dhcp }: { at: string; dhcp: Dhcp }) {
  const [sure, setSure] = useState(false);
  const error = dhcp.error?.at === at ? dhcp.error.text : null;
  const asking = dhcp.asking?.at === at ? dhcp.asking : null;
  if (!asking) return error ? <div className="dhcp-note dhcp-note--bad" role="alert">{error}</div> : null;
  const { preview } = asking;
  const { state } = dhcp;
  return (
    <div className="dhcp-panel" role="group" aria-label="Änderung bestätigen">
      <strong>Das ändert sich auf {preview.title}:</strong>
      <ul className="dhcp-facts">{preview.lines.map(l => <li key={l[0]}>{lineText(l)}</li>)}</ul>
      {preview.warnings.map(w => <p key={w.code} className="dhcp-warning">{warningText(w)}</p>)}
      <p className="simple-note">
        Der Router speichert erst, wenn alles läuft. Sonst stellt er sich nach zwei Minuten von selbst zurück. Kurz kann es beim
        Öffnen neuer Seiten haken.
      </p>
      {preview.confirm && (
        <label className="dhcp-check">
          <input type="checkbox" checked={sure} onChange={e => setSure(e.target.checked)} />
          <span>Ja, danach soll hier keiner meiner Router mehr Adressen verteilen</span>
        </label>
      )}
      {error && <div className="dhcp-note dhcp-note--bad" role="alert">{error}</div>}
      {(preview.locked || (state && !state.released)) && <p className="dhcp-warning">{reasonText('not_released')}</p>}
      {state?.released && !preview.locked && !state.enabled && <Permission dhcp={dhcp} />}
      <div className="dhcp-actions">
        <button type="button" className="simple-link dhcp-go" disabled={dhcp.busy || dhcp.locked || preview.locked || (preview.confirm && !sure)} onClick={() => void dhcp.confirm(sure)}>
          Jetzt ändern
        </button>
        <button type="button" className="simple-link" onClick={dhcp.cancel}>Abbrechen</button>
      </div>
    </div>
  );
}

/** "Änderungen erlauben", or why nothing can be changed yet. */
export function Permission({ dhcp }: { dhcp: Dhcp }) {
  const { state } = dhcp;
  if (!state) return null;
  if (!state.released) {
    return (
      <p className="dhcp-note" role="note">
        <strong>Noch gesperrt.</strong> Du kannst alles ansehen und Änderungen ausprobieren, ohne dass etwas passiert. Das Ändern
        selbst ist eingebaut, aber noch nicht freigegeben.
      </p>
    );
  }
  return (
    <div className="dhcp-row dhcp-permission">
      <div className="dhcp-row__text">
        <span className="dhcp-row__name">Änderungen erlauben</span>
        <span className="dhcp-row__sub">{state.enabled ? 'An. Jede Änderung lässt sich zurücknehmen.' : 'Aus. Du kannst alles nur ansehen.'}</span>
      </div>
      <Toggle on={state.enabled} label="Änderungen erlauben" disabled={dhcp.busy} onChange={on => void dhcp.send('page', api => api.setEnabled(on))} />
    </div>
  );
}

/** A running change with its steps, or how the last one ended. */
export function RunPanel({ dhcp }: { dhcp: Dhcp }) {
  const { state } = dhcp;
  const run = state?.run;
  if (!state || !run) return null;
  const head = runHead(run);
  const running = run.state === 'running';
  const at = PHASES.findIndex(p => p.id === run.phase);
  return (
    <div className="dhcp-panel dhcp-run">
      <Head tone={head.tone} text={head.text} />
      <p>{runTitle(run, state)}</p>
      {running && at >= 0 && (
        <ol className="dhcp-steps">
          {PHASES.map((p, i) => (
            <li key={p.id} className={i < at ? 'dhcp-steps--done' : i === at ? 'dhcp-steps--now' : undefined} aria-current={i === at ? 'step' : undefined}>{p.text}</li>
          ))}
        </ol>
      )}
      {run.reason && <p>{reasonText(run.reason)}</p>}
      {run.state === 'done' && run.asked_through && <p className="simple-note">Geprüft: {run.asked_through} hat danach nach einer Adresse gefragt, die Antwort war richtig.</p>}
      {dhcp.offline && running && <p className="simple-note">Gerade keine Verbindung zu Home Assistant. Der Router macht allein weiter.</p>}
      {!running && (
        <div className="dhcp-actions">
          {run.can_undo && <button type="button" className="simple-link" disabled={dhcp.busy || dhcp.locked} onClick={() => void dhcp.send('run', api => api.undo())}>Rückgängig machen</button>}
          <button type="button" className="simple-link" disabled={dhcp.busy} onClick={() => void dhcp.send('run', api => api.dismiss())}>Schließen</button>
        </div>
      )}
      <Ask at="run" dhcp={dhcp} />
    </div>
  );
}

export function Findings({ findings, state, dhcp, at }: { findings: Finding[]; state: DhcpState; dhcp: Dhcp; at: string }) {
  if (findings.length === 0) return null;
  return (
    <ul className="dhcp-findings">
      {findings.map((f, i) => {
        const text = findingText(f, state);
        const place = `${at}-finding-${i}`;
        return (
          <li key={place}><div className={`dhcp-finding simple-tone--${toneOf(f.tone)}`}>
            <span className="simple-sign" aria-hidden="true">{SIGN[toneOf(f.tone)]}</span>
            <div>
              <strong className="dhcp-finding__title">{text.title}</strong>
              <p>{text.advice}</p>
              {f.fix && text.action && (
                <button type="button" className="simple-link" disabled={dhcp.busy} onClick={() => void dhcp.propose(place, f.fix as DhcpChange)}>{text.action}</button>
              )}
              <Ask at={place} dhcp={dhcp} />
            </div>
          </div></li>
        );
      })}
    </ul>
  );
}

/** One device: name, address, and the switch in its row. */
export function DeviceLine({ device, served, dhcp, at, children }: {
  device: DhcpDevice; served: boolean; dhcp: Dhcp; at: string; children?: React.ReactNode;
}) {
  const name = deviceName(device);
  const fixed = device.reserved !== null;
  return (
    <li className="dhcp-device">
      <div className="dhcp-row">
        <div className="dhcp-row__text">
          <span className="dhcp-row__name">{name}</span>
          <span className="dhcp-row__ip">{device.ip ?? device.reserved}</span>
          <span className="dhcp-row__sub">{addressLine(device)}</span>
        </div>
        {device.kind !== 'router' && device.changeable && served && (
          <Toggle
            on={fixed} label={`${name}: immer dieselbe Adresse`} disabled={dhcp.busy || dhcp.state?.run?.state === 'running'}
            onChange={on => void dhcp.propose(at, on ? { kind: 'reserve', mac: device.mac } : { kind: 'release', mac: device.mac }, true)}
          />
        )}
      </div>
      {children}
      <Ask at={at} dhcp={dhcp} />
      {dhcp.state?.run?.key === device.mac && <RunPanel dhcp={dhcp} />}
    </li>
  );
}

/** Who else hands out addresses? */
export function SearchButton({ dhcp }: { dhcp: Dhcp }) {
  const [searching, setSearching] = useState(false);
  const { state } = dhcp;
  const search = async () => {
    setSearching(true);
    await dhcp.send('search', (api: DhcpApi) => api.search());
    setSearching(false);
  };
  const strangers = state?.networks.flatMap(n => n.findings).filter(f => f.kind === 'foreign_server' || f.kind === 'served_elsewhere').length ?? 0;
  return (
    <div className="dhcp-search">
      <button type="button" className="simple-link" disabled={dhcp.busy || state?.run?.state === 'running'} onClick={() => void search()}>
        {searching ? 'Suche läuft, etwa 10 Sekunden …' : 'Verteilt noch jemand Adressen? Nachsehen'}
      </button>
      {!searching && state?.searched_at != null && (
        <p className="simple-note" role="status">
          {strangers === 0 ? 'Kein anderes Gerät gefunden' : 'Ein anderes Gerät gefunden, siehe oben'} ({timeText(state.searched_at)}).
        </p>
      )}
      <Ask at="search" dhcp={dhcp} />
    </div>
  );
}
