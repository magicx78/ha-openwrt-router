/** RuleForm — a new or changed rule: devices by name, everything else optional. */

import React, { useState } from 'react';
import { ROUTER, type KnownDevice, type RuleValues } from './firewallApi';
import {
  dayLabel, DAYS, draftProblem, draftValues, networkName, PROTO_CHOICES, VERDICT_LABEL, type RuleDraft, type Roles,
} from './firewallModel';

interface Props {
  draft: RuleDraft;
  editing: boolean;
  enabled: boolean;
  zones: string[];
  roles: Roles;
  devices: KnownDevice[];
  disabled: boolean;
  onSave: (values: RuleValues, first: boolean) => void;
  onCancel: () => void;
}

export function RuleForm({ draft: initial, editing, enabled, zones, roles, devices, disabled, onSave, onCancel }: Props) {
  const [draft, setDraft] = useState(initial);
  const [touched, setTouched] = useState(false);
  const set = (change: Partial<RuleDraft>) => setDraft(d => ({ ...d, ...change }));
  const problem = draftProblem(draft);
  const named = devices.filter(d => d.name !== null);
  const other = !PROTO_CHOICES.some(p => p.id === draft.proto);
  const mac = draft.srcMac[0] ?? '';
  const known = named.some(d => d.mac.toUpperCase() === mac.toUpperCase());
  return (
    <form className="wall-form" autoComplete="off" onSubmit={e => { e.preventDefault(); setTouched(true); if (!problem) onSave(draftValues(draft, enabled), draft.first); }}>
      <label className="wall-form__wide">Name<input type="text" maxLength={60} value={draft.name} onChange={e => set({ name: e.target.value })} /></label>
      <label>
        Aktion
        <select value={draft.target} onChange={e => set({ target: e.target.value as RuleDraft['target'] })}>
          {(['ACCEPT', 'REJECT', 'DROP'] as const).map(t => <option key={t} value={t}>{VERDICT_LABEL[t]}</option>)}
        </select>
      </label>
      <label>
        Von
        <select value={draft.src} onChange={e => set({ src: e.target.value })}>
          {zones.map(z => <option key={z} value={z}>{networkName(z, roles)} ({z})</option>)}
          <option value="*">Alle Netze</option>
        </select>
      </label>
      <label>
        Nach
        <select value={draft.dest} onChange={e => set({ dest: e.target.value })}>
          <option value={ROUTER}>Router selbst</option>
          {zones.map(z => <option key={z} value={z}>{networkName(z, roles)} ({z})</option>)}
          <option value="*">Alle Netze</option>
        </select>
      </label>
      <label>
        Nur von diesem Gerät
        <select value={mac} onChange={e => set({ srcMac: e.target.value ? [e.target.value] : [] })}>
          <option value="">Alle Geräte</option>
          {mac && !known && <option value={mac}>{draft.srcMac.join(', ')}</option>}
          {named.map(d => <option key={d.mac} value={d.mac.toUpperCase()}>{d.name}</option>)}
        </select>
      </label>
      <label>
        Nur zu diesem Gerät
        <select value={named.some(d => d.ip === draft.destIp) ? draft.destIp : ''} disabled={draft.dest === ROUTER} onChange={e => set({ destIp: e.target.value })}>
          <option value="">{draft.destIp ? 'Siehe Zieladresse' : 'Alle Geräte'}</option>
          {named.map(d => <option key={d.ip} value={d.ip}>{d.name}</option>)}
        </select>
      </label>
      <label>
        Protokoll
        <select value={draft.proto} onChange={e => set({ proto: e.target.value })}>
          {other && <option value={draft.proto}>{draft.proto.toUpperCase()}</option>}
          {PROTO_CHOICES.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
      </label>
      <label>Zielport (leer = alle)<input type="text" inputMode="text" placeholder="443 oder 5000-5010" value={draft.ports} onChange={e => set({ ports: e.target.value })} /></label>
      <details className="wall-form__wide simple-help">
        <summary>Weitere Bedingungen</summary>
        <div className="wall-form wall-form--inner">
          <label>Absenderadresse<input type="text" placeholder="192.0.2.0/24" value={draft.srcIp} onChange={e => set({ srcIp: e.target.value })} /></label>
          <label>Zieladresse<input type="text" placeholder="192.0.2.10" value={draft.destIp} disabled={draft.dest === ROUTER} onChange={e => set({ destIp: e.target.value })} /></label>
          <label>
            IP-Version
            <select value={draft.family} onChange={e => set({ family: e.target.value as RuleDraft['family'] })}>
              <option value="any">IPv4 und IPv6</option>
              <option value="ipv4">nur IPv4</option>
              <option value="ipv6">nur IPv6</option>
            </select>
          </label>
          <label>Ab<input type="time" value={draft.start} onChange={e => set({ start: e.target.value })} /></label>
          <label>Bis<input type="time" value={draft.stop} onChange={e => set({ stop: e.target.value })} /></label>
          <fieldset className="wall-form__wide wall-days">
            <legend>Nur an diesen Tagen (keiner = immer)</legend>
            {DAYS.map(d => (
              <label key={d}>
                <input type="checkbox" checked={draft.weekdays.includes(d)} onChange={e => set({ weekdays: DAYS.filter(x => (x === d ? e.target.checked : draft.weekdays.includes(x))) })} />
                {dayLabel(d)}
              </label>
            ))}
          </fieldset>
          <div className="simple-note wall-form__wide">Uhrzeiten nimmt der Router nach seiner eigenen Uhr und Zeitzone.</div>
        </div>
      </details>
      {!editing && (
        <label className="wall-form__wide wall-check">
          <input type="checkbox" checked={draft.first} onChange={e => set({ first: e.target.checked })} />
          Vor allen anderen Regeln prüfen
        </label>
      )}
      <div className="wall-form__wide wall-warning" role="status">{touched && problem}</div>
      <div className="wall-form__wide wall-buttons">
        <button type="submit" className="weekly-button btn-go" disabled={disabled}>Weiter</button>
        <button type="button" className="weekly-button" onClick={onCancel}>Abbrechen</button>
      </div>
    </form>
  );
}
