/** PortForm — "Experte": make or change one port forward with every field, on one page. */

import React, { useEffect, useRef, useState } from 'react';
import type { PortSwitch } from '../openings/openingsApi';
import { editErrorText, type Draft, type EditApi, type EditInfo, type Protocol } from './assistApi';
import { devicesFor, findings, parsePorts, TIMES, type Finding } from './assistModel';

interface Props {
  api: EditApi;
  info: EditInfo;
  router: string;
  /** The forward to change; null = a new one. */
  line: PortSwitch | null;
  onChanged: () => void;
  onClose: () => void;
}

const OTHER_DEVICE = '-';

export function PortForm({ api, info, router, line, onChanged, onClose }: Props) {
  const form = line?.form ?? null;
  const devices = devicesFor(info);
  const [name, setName] = useState(line?.name ?? '');
  const [ip, setIp] = useState(form?.ip ?? '');
  const [listed, setListed] = useState(() => !form || devices.some(d => d.ip === form.ip));
  const [protocols, setProtocols] = useState(form ? form.protocols.join(' ') : 'tcp');
  const [outside, setOutside] = useState(form?.outside ?? '');
  // Always filled in: whoever changes only the port outside keeps the one of the device.
  const [inside, setInside] = useState(form?.inside ?? '');
  const [source, setSource] = useState(form?.source ?? '');
  const [hours, setHours] = useState('');
  const [notes, setNotes] = useState<Finding[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  const save = async () => {
    setError(null);
    setNotes([]);
    const kinds = protocols.split(' ') as Protocol[];
    const parts = parsePorts(outside, kinds);
    const inner = inside.trim() ? parsePorts(inside, kinds) : null;
    if (!parts || (inside.trim() && !inner) || (inner && (inner.length > 1 || parts.length > 1))) {
      setError('Außen und innen ist je ein Port oder ein Bereich möglich, zum Beispiel 8123 oder 5000-5010. Mehrere Ports mit Komma gehen nur, wenn innen nichts steht.');
      return;
    }
    if (line && parts.length > 1) {
      setError('Beim Ändern ist nur ein Port oder ein Bereich möglich. Für weitere Ports lege eine neue Freigabe an.');
      return;
    }
    const draft: Draft = {
      name: name.trim(), ip: ip.trim(), parts: inner ? [{ ...parts[0], inside: inner[0].outside }] : parts, ...(source.trim() ? { source: source.trim() } : {}),
    };
    setBusy(true);
    try {
      const check = await api.check(router, draft, line?.section);
      if (check.conflicts.length > 0) {
        if (alive.current) {
          setNotes(findings(check, null).filter(f => f.tone === 'bad'));
          if (check.free_port) setError(`Der nächste freie Port außen ist ${check.free_port}.`);
        }
        return;
      }
      if (line) await api.change(router, line.section, draft);
      else await api.create(router, draft, hours ? Number(hours) : null);
      onChanged();
      if (alive.current) onClose();
    } catch (err) {
      if (alive.current) setError(editErrorText(err));
    } finally {
      if (alive.current) setBusy(false);
    }
  };

  return (
    <form className="assist assist-expert" onSubmit={e => { e.preventDefault(); void save(); }}>
      <h3>{line ? `„${line.name}“ ändern` : 'Neue Portfreigabe'}</h3>
      <div className="assist-grid">
        <label className="assist-field">Bezeichnung<input type="text" value={name} maxLength={40} required onChange={e => setName(e.target.value)} /></label>
        <label className="assist-field">
          Zielgerät
          <select
            value={listed ? ip : OTHER_DEVICE} required
            onChange={e => { const other = e.target.value === OTHER_DEVICE; setListed(!other); setIp(other ? '' : e.target.value); }}
          >
            <option value="" disabled>Bitte wählen</option>
            {devices.map(d => <option key={d.ip} value={d.ip}>{d.label} ({d.ip})</option>)}
            <option value={OTHER_DEVICE}>Andere Adresse …</option>
          </select>
        </label>
        {!listed && <label className="assist-field">IP-Adresse<input type="text" value={ip} required placeholder="192.168.1.20" onChange={e => setIp(e.target.value)} /></label>}
        <label className="assist-field">
          Protokoll
          <select value={protocols} onChange={e => setProtocols(e.target.value)}>
            <option value="tcp">TCP</option><option value="udp">UDP</option><option value="tcp udp">TCP + UDP</option>
          </select>
        </label>
        <label className="assist-field">Port außen<input type="text" value={outside} required placeholder="8123" onChange={e => setOutside(e.target.value)} /></label>
        <label className="assist-field">Port innen<input type="text" value={inside} placeholder="wie außen" onChange={e => setInside(e.target.value)} /></label>
        <label className="assist-field">Erlaubter Absender<input type="text" value={source} placeholder="alle" onChange={e => setSource(e.target.value)} /></label>
        {!line && (
          <label className="assist-field">
            Dauer
            <select value={hours} onChange={e => setHours(e.target.value)}>
              {[...TIMES].reverse().map(t => <option key={t.label} value={t.hours ?? ''}>{t.label}</option>)}
            </select>
          </label>
        )}
      </div>
      {line && !line.group && <div className="simple-note">Diese Freigabe wurde nicht hier angelegt. Prüfe, ob du weißt, wofür sie da ist.</div>}
      {notes.map(n => <div key={n.text} className="guest-error" role="alert">{n.text}</div>)}
      {error && <div className="guest-error" role="alert">{error}</div>}
      <div className="assist-buttons">
        <button type="submit" className="simple-link assist-main" disabled={busy}>{busy ? 'Der Router wird gefragt …' : line ? 'Speichern' : 'Anlegen'}</button>
        <button type="button" className="simple-link" disabled={busy} onClick={onClose}>Abbrechen</button>
      </div>
    </form>
  );
}
