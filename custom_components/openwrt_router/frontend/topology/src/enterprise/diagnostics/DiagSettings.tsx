/**
 * DiagSettings — module on/off, periodic measurement with its interval,
 * whether the HA resolver counts as internal, and the tests from the routers;
 * below that the targets and scope lists (DiagTargets). Administrators only
 * (DiagnosticsView renders it for admins only). Only changed fields are sent.
 */

import React, { useEffect, useState } from 'react';
import type { DiagApi, SettingsDraft, SettingsView } from './diagnosticsTypes';
import {
  INTERVAL_MAX_S, INTERVAL_MIN_S, ROUTER_TEST_MIN_S, buildSettingsUpdate, draftFromSettings, formatCount, formatWait, moduleView,
} from './diagnosticsLogic.ts';
import { DiagTargets } from './DiagTargets';
import { ErrorBox, Fact, Notice, SectionBox, Skeleton, ToneBadge, Unknown, useAction, useResource } from './diagUi';

export function DiagSettings({ api, rev, onChanged }: { api: DiagApi; rev: number; onChanged: () => void }) {
  const res = useResource<SettingsView>(() => api.settings(), true, rev);
  const [draft, setDraft] = useState<SettingsDraft | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const action = useAction();
  const view = res.data;

  useEffect(() => {
    if (view) setDraft(draftFromSettings(view.settings));
  }, [view]);

  if (view === null || draft === null) {
    return res.error !== null ? <ErrorBox error={res.error} onRetry={res.reload} /> : <Skeleton rows={4} />;
  }

  const s = view.settings;
  const built = buildSettingsUpdate(s, draft);
  const dirty = Object.keys(built.update).length > 0;
  const module = moduleView(view.state, view.reasons);
  const patch = (p: Partial<SettingsDraft>) => { setDraft({ ...draft, ...p }); setSaved(false); setFormError(null); action.clear(); };

  const save = async () => {
    if (built.error) { setFormError(built.error); return; }
    if (!dirty) return;
    const ok = await action.run(async () => { await api.updateSettings(built.update); });
    if (ok) {
      setSaved(true);
      res.reload();
      onChanged();
    }
  };

  return (
    <div className="cfg-stack">
      {res.error !== null && <ErrorBox error={res.error} onRetry={res.reload} />}
      <form className="cfg-stack" onSubmit={e => { e.preventDefault(); void save(); }}>
        <SectionBox title="Netzwerkdiagnose">
          <label className="diag-check cfg-confirm">
            <input type="checkbox" checked={draft.enabled} disabled={action.busy}
              onChange={e => patch({ enabled: e.target.checked })} />
            <span>
              Netzwerkdiagnose einschalten. Home Assistant misst dann die bestätigten Ziele und wertet die Daten der Router aus.
              Ist sie aus, wird nichts gemessen und kein Wert berechnet.
            </span>
          </label>
          <Fact name="Zustand"><ToneBadge tone={module.tone}>{module.label}</ToneBadge>{module.reasons.length > 0 ? ` ${module.reasons.join(' · ')}` : ''}</Fact>
        </SectionBox>

        <SectionBox title="Regelmäßige Messung">
          {s.autoChecks !== null && (
            <label className="diag-check cfg-confirm">
              <input type="checkbox" checked={draft.autoChecks} disabled={action.busy}
                onChange={e => patch({ autoChecks: e.target.checked })} />
              <span>
                Automatisch prüfen: Home Assistant sieht selbst nach, ob Hauptrouter, Internet und Namensauflösung (DNS) antworten.
                Dafür musst du nichts einrichten.
              </span>
            </label>
          )}
          <label className="diag-check cfg-confirm">
            <input type="checkbox" checked={draft.periodic} disabled={action.busy}
              onChange={e => patch({ periodic: e.target.checked })} />
            <span>Auch die eigenen Messziele von unten regelmäßig messen. Sonst geschieht das nur auf Knopfdruck („Manuelle Diagnose“).</span>
          </label>
          <label className="dg-field">
            <span>Intervall in Sekunden ({INTERVAL_MIN_S} bis {INTERVAL_MAX_S})</span>
            <input type="text" inputMode="numeric" autoComplete="off" value={draft.intervalS}
              disabled={action.busy || (!draft.periodic && !draft.autoChecks)} onChange={e => patch({ intervalS: e.target.value })} />
          </label>
          <label className="diag-check cfg-confirm">
            <input type="checkbox" checked={draft.haResolverInternal} disabled={action.busy}
              onChange={e => patch({ haResolverInternal: e.target.checked })} />
            <span>Der Namensserver von Home Assistant ist ein interner (lokaler) Server.</span>
          </label>
          {view.load && (
            <div className="cfg-hint">
              Last: {view.load.roundsPerDay === null ? <Unknown /> : `etwa ${formatCount(view.load.roundsPerDay)} Runden`}
              {' und '}{view.load.packetsPerDay === null ? <Unknown /> : `etwa ${formatCount(view.load.packetsPerDay)} Pakete`} pro Tag.
              {view.load.runLimitMax !== null && view.load.runLimitWindowS !== null
                && ` Manuelle Diagnosen: höchstens ${view.load.runLimitMax} in ${formatWait(view.load.runLimitWindowS)}.`}
            </div>
          )}
        </SectionBox>

        {s.routerTests !== null && (
          <SectionBox title="Tests vom Router aus">
            <label className="diag-check cfg-confirm">
              <input type="checkbox" checked={draft.routerTests} disabled={action.busy}
                onChange={e => patch({ routerTests: e.target.checked })} />
              <span>
                Jeder Router schickt regelmäßig drei Pings an seine nächste Station: ein Access Point an den Hauptrouter, der Hauptrouter
                an das Modem oder den Anbieter. So bekommen auch Access Points eine Bewertung. Auf den Routern wird nichts verändert;
                ein Router, der den Test nicht erlaubt, wird ausgelassen.
              </span>
            </label>
            <label className="dg-field">
              <span>Abstand in Sekunden ({ROUTER_TEST_MIN_S} bis {INTERVAL_MAX_S})</span>
              <input type="text" inputMode="numeric" autoComplete="off" value={draft.routerTestIntervalS}
                disabled={action.busy || !draft.routerTests} onChange={e => patch({ routerTestIntervalS: e.target.value })} />
            </label>
            {s.routerTests && view.load && view.load.routerRoundsPerDay !== null && view.load.routerPacketsPerDay !== null && (
              <div className="cfg-hint">
                Last je Router: etwa {formatCount(view.load.routerRoundsPerDay)} Tests und {formatCount(view.load.routerPacketsPerDay)} Pakete pro Tag, Antworten mitgezählt.
              </div>
            )}
          </SectionBox>
        )}

        <div className="dg-actions">
          <button type="submit" className="diag-btn diag-btn--primary cfg-btn" disabled={action.busy || !dirty}>
            {action.busy ? 'Speichert…' : 'Speichern'}
          </button>
          {saved && !dirty && <span className="dg-muted" role="status">Gespeichert.</span>}
        </div>
        {formError !== null && <Notice tone="warn">{formError}</Notice>}
        {action.error !== null && <ErrorBox error={action.error} />}
      </form>

      <DiagTargets api={api} view={view} onSaved={() => { res.reload(); onChanged(); }} />
    </div>
  );
}
