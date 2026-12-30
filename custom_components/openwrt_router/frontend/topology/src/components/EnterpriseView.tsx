/**
 * EnterpriseView — container for the Enterprise modules. Renders the
 * registered sub-tabs (see enterprise/registry.ts); no data of its own.
 * Another tab may switch it with openEnterpriseTab (1.52.0): it then shows
 * that tab and moves the focus to its button. The active tab is scrolled
 * into view when the row is wider than the screen (1.59.11). Since 1.73.0 a
 * row of groups stands above, and the tabs are those of one group.
 */

import React, { useEffect, useRef, useState } from 'react';
import { clearEnterpriseEntry, getEnterpriseGroups, getEnterpriseTabs, onEnterpriseOpen, pendingEnterpriseTab } from '../enterprise/registry';
import { simpleName } from '../simple/expertTargets';
import { observeRowWidth, revealInRow } from '../utils/revealInRow';

export function EnterpriseView() {
  const allTabs = getEnterpriseTabs();
  const groups = getEnterpriseGroups();
  const [selected, setSelected] = useState<string | null>(pendingEnterpriseTab);
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});
  const focusNext = useRef<string | null>(selected);

  useEffect(() => onEnterpriseOpen(entry => {
    focusNext.current = entry.tab;
    setSelected(entry.tab);
  }), []);
  useEffect(() => {
    if (selected !== null && focusNext.current === selected) {
      focusNext.current = null;
      refs.current[selected]?.focus();
      clearEnterpriseEntry(selected); // read by now: child effects and renders come first
    }
  }, [selected]);

  const activeId = (allTabs.find(t => t.id === selected) ?? allTabs[0])?.id;
  const group = groups.find(g => g.tabs.some(t => t.id === activeId));
  const tabs = group?.tabs ?? [];
  // The tab last open in each group: coming back does not start over.
  const lastIn = useRef<Record<string, string>>({});
  if (group && activeId) lastIn.current[group.id] = activeId;
  const rowRef = useRef<HTMLDivElement | null>(null);
  const revealed = useRef(false);
  // On a phone the tab row scrolls (1.59.11): keep the active tab on screen,
  // instantly on the first render, smoothly on a change (revealInRow).
  useEffect(() => {
    if (!activeId) return;
    revealInRow(rowRef.current, refs.current[activeId] ?? null, revealed.current);
    revealed.current = true;
  }, [activeId]);
  const activeRef = useRef(activeId);
  activeRef.current = activeId;
  // Rotation / resize: back into view, without animation; cleanup disconnects.
  // tabs.length: the row only exists once a module is registered.
  useEffect(() => observeRowWidth(
    rowRef.current,
    () => revealInRow(rowRef.current, activeRef.current ? refs.current[activeRef.current] ?? null : null, false),
  ), [tabs.length > 0]);

  if (tabs.length === 0) {
    return (
      <div className="topo-view ent">
        <div className="view-header"><span className="view-title">Enterprise</span></div>
        <div className="view-empty">Noch keine Enterprise-Module installiert.</div>
      </div>
    );
  }

  const active = tabs.find(t => t.id === activeId) ?? tabs[0];
  const Content = active.component;
  const simple = simpleName(active.id);

  const onKeyDown = (e: React.KeyboardEvent, index: number) => {
    const last = tabs.length - 1;
    const next =
      e.key === 'ArrowRight' ? (index === last ? 0 : index + 1)
      : e.key === 'ArrowLeft' ? (index === 0 ? last : index - 1)
      : e.key === 'Home' ? 0
      : e.key === 'End' ? last
      : null;
    if (next === null) return;
    e.preventDefault();
    setSelected(tabs[next].id);
    refs.current[tabs[next].id]?.focus();
  };

  return (
    <div className="topo-view ent">
      <div className="view-header"><span className="view-title">Enterprise</span></div>
      {groups.length > 1 && (
        <div className="ent-groups" role="group" aria-label="Bereiche">
          {groups.map(g => (
            <button
              key={g.id}
              type="button"
              className={`ent-group${g === group ? ' active' : ''}`}
              aria-pressed={g === group}
              onClick={() => setSelected(g.tabs.find(t => t.id === lastIn.current[g.id])?.id ?? g.tabs[0].id)}
            >
              {g.title}
            </button>
          ))}
        </div>
      )}
      <div className="ent-tabs" ref={rowRef} role="tablist" aria-label="Enterprise-Module">
        {tabs.map((t, i) => (
          <button
            key={t.id}
            ref={el => { refs.current[t.id] = el; }}
            type="button"
            role="tab"
            id={`ent-tab-${t.id}`}
            aria-selected={active.id === t.id}
            aria-controls="ent-panel"
            tabIndex={active.id === t.id ? 0 : -1}
            className={`ent-tab${active.id === t.id ? ' active' : ''}`}
            onClick={() => setSelected(t.id)}
            onKeyDown={e => onKeyDown(e, i)}
          >
            {t.icon && <t.icon size={14} />}
            {t.title}
          </button>
        ))}
      </div>
      <div className="ent-body" role="tabpanel" id="ent-panel" aria-labelledby={`ent-tab-${active.id}`}>
        {simple !== null && <p className="ent-simple-name">{`In „Einfach“ heißt das „${simple}“.`}</p>}
        <Content />
      </div>
    </div>
  );
}
