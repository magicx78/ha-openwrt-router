/**
 * ConfigRouterCompare — the newest stored versions of two routers side by
 * side (R23). Reads storage only, never a router. What differs between any
 * two routers (name, address, channel …) is folded away under "Übliche
 * Unterschiede". Shared by "Experte" and "Einfach".
 */

import React, { useState } from 'react';
import type { ComparedChange, ConfigApi, RouterComparison, RouterSummary } from './configTypes';
import { formatTime, groupChangesByArea } from './configLogic.ts';
import { comparableRouters, comparisonHeadline, sideTexts } from './configArchive.ts';
import { ErrorBox, Notice, Skeleton } from './configUi';

function Row({ c, left, right }: { c: ComparedChange; left: string; right: string }) {
  const t = sideTexts(c);
  return (
    <li className="cfg-change">
      <span className="cfg-change__path diag-mono">{[c.config, c.section, c.option].filter(Boolean).join('.')}</span>
      <dl className="cfg-sides">
        <div><dt>{left}</dt><dd>{t.left}</dd></div>
        <div><dt>{right}</dt><dd>{t.right}</dd></div>
      </dl>
    </li>
  );
}

function Groups({ changes, left, right }: { changes: readonly ComparedChange[]; left: string; right: string }) {
  const groups = groupChangesByArea(changes);
  return (
    <div className="cfg-diff">
      {groups.map(g => (
        <details key={g.area} className="cfg-group" open={groups.length <= 2}>
          <summary className="cfg-group__head">
            <span className="cfg-group__title">{g.label}</span>
            <span className="cfg-group__counts">{g.changes.length}</span>
          </summary>
          <ul className="cfg-changes">
            {(g.changes as ComparedChange[]).map((c, i) => (
              <Row key={`${c.config}.${c.section}.${c.option}.${i}`} c={c} left={left} right={right} />
            ))}
          </ul>
        </details>
      ))}
    </div>
  );
}

export function ConfigRouterCompare({ api, routers }: { api: ConfigApi; routers: readonly RouterSummary[] }) {
  const usable = comparableRouters(routers);
  const [pick, setPick] = useState<{ left: string; right: string }>({ left: '', right: '' });
  const [result, setResult] = useState<RouterComparison | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(false);

  if (usable.length < 2) {
    return <div className="cfg-hint">Zum Vergleichen braucht es zwei Router mit je einer Sicherung.</div>;
  }
  const has = (id: string) => usable.some(r => r.routerId === id);
  const left = has(pick.left) ? pick.left : usable[0].routerId;
  const right = has(pick.right) ? pick.right : usable.find(r => r.routerId !== left)?.routerId ?? '';

  const load = async () => {
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      setResult(await api.compare(left, right));
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  };
  const choose = (side: 'left' | 'right', id: string) => {
    setPick({ left, right, [side]: id });
    setResult(null);
    setError(null);
  };
  const names = result && [result.left.name, result.right.name] as const;
  const usual = result?.changes.filter(c => c.usual) ?? [];
  const notable = result?.changes.filter(c => !c.usual) ?? [];

  return (
    <div className="cfg-stack">
      <div className="cfg-hint">Verglichen werden die neuesten gespeicherten Sicherungen. Die Router selbst werden dabei nicht gefragt.</div>
      <div className="diag-filters cfg-diff__pick">
        {([['left', 'Erster Router', left], ['right', 'Zweiter Router', right]] as const).map(([side, title, value]) => (
          <label key={side}>
            {title}
            <select value={value} disabled={loading} onChange={e => choose(side, e.target.value)}>
              {usable.map(r => <option key={r.routerId} value={r.routerId}>{r.name}</option>)}
            </select>
          </label>
        ))}
        <button type="button" className="diag-btn diag-btn--primary cfg-btn" disabled={loading || left === right} onClick={() => void load()}>
          Vergleichen
        </button>
      </div>
      {left === right && <div className="cfg-hint">Bitte zwei verschiedene Router wählen.</div>}
      {loading && <Skeleton rows={3} />}
      <ErrorBox error={error} onRetry={() => void load()} />
      {result && names && (
        <>
          <Notice tone={result.notable === 0 ? 'ok' : 'info'}><strong>{comparisonHeadline(result)}</strong></Notice>
          <div className="diag-kv">
            {[result.left, result.right].map(s => (
              <span key={s.routerId}><b>{s.name}</b>: Sicherung vom {formatTime(s.createdAt)}{s.openwrtVersion && `, OpenWrt ${s.openwrtVersion}`}</span>
            ))}
          </div>
          {result.truncated && <Notice tone="warn">Die Liste ist gekürzt, es gibt noch mehr Unterschiede.</Notice>}
          {notable.length > 0 && <Groups changes={notable} left={names[0]} right={names[1]} />}
          {usual.length > 0 && (
            <details className="cfg-group">
              <summary className="cfg-group__head">
                <span className="cfg-group__title">Übliche Unterschiede</span>
                <span className="cfg-group__counts">{usual.length}</span>
              </summary>
              <div className="cfg-changes">
                <div className="cfg-hint">Name, Adresse, Funkkanal und Anschlüsse sind bei jedem Router anders. Das ist normal.</div>
                <Groups changes={usual} left={names[0]} right={names[1]} />
              </div>
            </details>
          )}
        </>
      )}
    </div>
  );
}
