/**
 * DiagTargets — targets, internal networks, local domains and what DNS and
 * HTTP probes ask for. Administrators only (part of DiagSettings).
 *
 * A stored target shows its name, kind and state; its address is never sent
 * back by the server, so changing one means removing it and adding a new one.
 * Everything goes to the own Home Assistant only.
 */

import React, { useEffect, useState } from 'react';
import type { DiagApi, SettingsUpdate, SettingsView, TargetStatus } from './diagnosticsTypes';
import { targetReasonText } from './diagnosticsLogic.ts';
import {
  EMPTY_TARGET, MAX_TARGETS, buildScopeUpdate, buildTarget, scopeDraft, withKind, type ScopeDraft, type TargetDraft,
} from './diagTargets.ts';
import { ErrorBox, Notice, SectionBox, ToneBadge, Unknown, useAction } from './diagUi';

const KIND_TEXT: Record<string, string> = { tcp: 'TCP', http: 'HTTP', dns: 'DNS', icmp: 'Ping' };
const SCOPE_TEXT: Record<string, string> = { external: 'im Internet', internal: 'im eigenen Netz' };

interface Props { api: DiagApi; view: SettingsView; onSaved: () => void }

function TargetRow({ target, busy, onConfirm, onRemove }: {
  target: TargetStatus; busy: boolean; onConfirm: () => void; onRemove: () => void;
}) {
  const [asking, setAsking] = useState(false);
  return (
    <li className="dg-row">
      <span className="dg-row__title">{target.id}</span>
      <span className="dg-muted">{[target.kind && KIND_TEXT[target.kind], target.scope && SCOPE_TEXT[target.scope]].filter(Boolean).join(' · ')}</span>
      <ToneBadge tone={target.usable ? 'ok' : 'muted'}>{target.usable ? 'nutzbar' : targetReasonText(target.reason)}</ToneBadge>
      {!target.confirmed && !asking && (
        <button type="button" className="diag-btn diag-btn--primary cfg-btn" disabled={busy} onClick={onConfirm} aria-label={`Ziel ${target.id} bestätigen`}>Bestätigen</button>
      )}
      {asking ? (
        <>
          <span>Auch der Verlauf dieses Ziels wird gelöscht.</span>
          <button type="button" className="diag-btn cfg-btn" disabled={busy} onClick={onRemove}>Endgültig entfernen</button>
          <button type="button" className="diag-btn cfg-btn" disabled={busy} onClick={() => setAsking(false)}>Abbrechen</button>
        </>
      ) : (
        <button type="button" className="diag-btn cfg-btn" disabled={busy} onClick={() => setAsking(true)} aria-label={`Ziel ${target.id} entfernen`}>Entfernen</button>
      )}
    </li>
  );
}

function TargetForm({ busy, onAdd, onCancel }: {
  busy: boolean; onAdd: (d: TargetDraft) => Promise<string | null>; onCancel: () => void;
}) {
  const [draft, setDraft] = useState<TargetDraft>(EMPTY_TARGET);
  const [error, setError] = useState<string | null>(null);
  const patch = (p: Partial<TargetDraft>) => { setDraft({ ...draft, ...p }); setError(null); };
  return (
    <form className="dg-form" onSubmit={e => { e.preventDefault(); void onAdd(draft).then(setError); }}>
      <label className="dg-field">
        <span>Name, zum Beispiel „internet-1“</span>
        <input type="text" autoComplete="off" autoCapitalize="none" maxLength={64} value={draft.id} disabled={busy} onChange={e => patch({ id: e.target.value })} />
      </label>
      <label className="dg-field">
        <span>Art der Messung</span>
        <select value={draft.kind} disabled={busy} onChange={e => setDraft(withKind(draft, e.target.value as TargetDraft['kind']))}>
          <option value="tcp">TCP (Verbindung aufbauen)</option>
          <option value="http">HTTP (Seite abrufen)</option>
          <option value="dns">DNS (Namen auflösen)</option>
        </select>
      </label>
      <label className="dg-field">
        <span>Wo steht das Ziel?</span>
        <select value={draft.scope} disabled={busy} onChange={e => patch({ scope: e.target.value as TargetDraft['scope'] })}>
          <option value="external">im Internet</option>
          <option value="internal">im eigenen Netz</option>
        </select>
      </label>
      <label className="dg-field">
        <span>Adresse oder Rechnername</span>
        <input type="text" autoComplete="off" autoCapitalize="none" spellCheck={false} maxLength={253} value={draft.host} disabled={busy} onChange={e => patch({ host: e.target.value })} />
      </label>
      <label className="dg-field">
        <span>Port</span>
        <input type="text" inputMode="numeric" autoComplete="off" maxLength={5} value={draft.port} disabled={busy} onChange={e => patch({ port: e.target.value })} />
      </label>
      <label className="diag-check cfg-confirm">
        <input type="checkbox" checked={draft.gateway} disabled={busy} onChange={e => patch({ gateway: e.target.checked })} />
        <span>Dieses Ziel ist mein Hauptrouter (zählt als „Gateway“).</span>
      </label>
      <label className="diag-check cfg-confirm">
        <input type="checkbox" checked={draft.confirmed} disabled={busy} onChange={e => patch({ confirmed: e.target.checked })} />
        <span>Home Assistant darf dieses Ziel messen. Ohne dieses Häkchen wird es nur gespeichert.</span>
      </label>
      {draft.scope === 'internal' && <div className="cfg-hint">Das Netz oder die Domain des Ziels muss unten bei „Eigene Netze und Namen“ stehen.</div>}
      {error !== null && <Notice tone="warn">{error}</Notice>}
      <div className="dg-actions">
        <button type="submit" className="diag-btn diag-btn--primary cfg-btn" disabled={busy}>{busy ? 'Speichert…' : 'Ziel hinzufügen'}</button>
        <button type="button" className="diag-btn cfg-btn" disabled={busy} onClick={onCancel}>Abbrechen</button>
      </div>
    </form>
  );
}

function ScopeForm({ api, view, onSaved }: Props) {
  const [draft, setDraft] = useState<ScopeDraft>(() => scopeDraft(view.settings));
  const [formError, setFormError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const action = useAction();
  useEffect(() => setDraft(scopeDraft(view.settings)), [view]);
  const built = buildScopeUpdate(view.settings, draft);
  const dirty = built.error !== null || Object.keys(built.update).length > 0;
  const patch = (p: Partial<ScopeDraft>) => { setDraft({ ...draft, ...p }); setFormError(null); setSaved(false); action.clear(); };
  const save = async () => {
    if (built.error !== null) { setFormError(built.error); return; }
    if (await action.run(async () => { await api.updateSettings(built.update); })) { setSaved(true); onSaved(); }
  };
  return (
    <form onSubmit={e => { e.preventDefault(); void save(); }}>
      <SectionBox title="Eigene Netze und Namen" hint="Ein Ziel im eigenen Netz wird nur gemessen, wenn sein Netz oder seine Domain hier steht. Ein Eintrag je Zeile.">
        <label className="dg-field">
          <span>Interne Netze, zum Beispiel 192.168.1.0/24</span>
          <textarea rows={3} spellCheck={false} autoCapitalize="none" value={draft.networks} disabled={action.busy} onChange={e => patch({ networks: e.target.value })} />
        </label>
        <label className="dg-field">
          <span>Lokale Domains, zum Beispiel lan</span>
          <textarea rows={2} spellCheck={false} autoCapitalize="none" value={draft.domains} disabled={action.busy} onChange={e => patch({ domains: e.target.value })} />
        </label>
        <label className="dg-field">
          <span>Name, den DNS-Messungen abfragen (ohne ihn wird kein DNS-Ziel gemessen)</span>
          <input type="text" autoComplete="off" autoCapitalize="none" spellCheck={false} maxLength={253} value={draft.dnsName} disabled={action.busy} onChange={e => patch({ dnsName: e.target.value })} />
        </label>
        <label className="dg-field">
          <span>Pfad, den HTTP-Messungen abrufen</span>
          <input type="text" autoComplete="off" autoCapitalize="none" spellCheck={false} maxLength={200} value={draft.httpPath} disabled={action.busy} onChange={e => patch({ httpPath: e.target.value })} />
        </label>
        <div className="dg-actions">
          <button type="submit" className="diag-btn diag-btn--primary cfg-btn" disabled={action.busy || !dirty}>{action.busy ? 'Speichert…' : 'Netze und Namen speichern'}</button>
          {saved && !dirty && <span className="dg-muted" role="status">Gespeichert.</span>}
        </div>
        {formError !== null && <Notice tone="warn">{formError}</Notice>}
        {action.error !== null && <ErrorBox error={action.error} />}
      </SectionBox>
    </form>
  );
}

export function DiagTargets({ api, view, onSaved }: Props) {
  const [adding, setAdding] = useState(false);
  const action = useAction();
  const ids = view.settings.targets.map(t => t.id);
  const change = async (update: SettingsUpdate) => {
    const ok = await action.run(async () => { await api.updateSettings(update); });
    if (ok) onSaved();
    return ok;
  };
  const add = async (d: TargetDraft): Promise<string | null> => {
    const built = buildTarget(d, ids);
    if (built.target === null) return built.error;
    if (await change({ add_targets: [built.target] })) setAdding(false);
    return null;
  };
  return (
    <>
      <SectionBox title="Messziele" hint="Diese Ziele misst Home Assistant. Die Adresse eines gespeicherten Ziels wird nicht mehr angezeigt. Zum Ändern das Ziel entfernen und unter einem neuen Namen anlegen.">
        {view.targets.length === 0
          ? <Unknown text="Noch keine eingerichtet" />
          : (
            <ul className="dg-rows">
              {view.targets.map(t => (
                <TargetRow key={t.id} target={t} busy={action.busy}
                  onConfirm={() => void change({ confirm_targets: [t.id] })} onRemove={() => void change({ remove_targets: [t.id] })} />
              ))}
            </ul>
          )}
        {adding
          ? <TargetForm busy={action.busy} onAdd={add} onCancel={() => { setAdding(false); action.clear(); }} />
          : (
            <div className="dg-actions">
              <button type="button" className="diag-btn diag-btn--primary cfg-btn" disabled={action.busy || ids.length >= MAX_TARGETS} onClick={() => { action.clear(); setAdding(true); }}>Ziel anlegen</button>
            </div>
          )}
        {action.error !== null && <ErrorBox error={action.error} />}
      </SectionBox>
      <ScopeForm api={api} view={view} onSaved={onSaved} />
    </>
  );
}
