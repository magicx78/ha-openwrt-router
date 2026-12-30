/**
 * LogTab — the tab "Protokoll" in "Experte": "Meldungen" (the list) and
 * "Zeitreise" (timeline, state and comparison as before). Only administrators
 * may read the messages; everybody else has the "Zeitreise" alone.
 */

import React, { useState } from 'react';
import type { LogApi } from './logApi';
import { LogView } from './LogView';

type Section = 'messages' | 'past';

export function LogTab({ api, past, start }: { api: LogApi | null; past: React.ReactNode; start: Section }) {
  const [section, setSection] = useState<Section>(start);
  // Each part stays as it was left, and loads only once it was opened.
  const [opened, setOpened] = useState<ReadonlySet<Section>>(new Set([start]));
  if (!api) return <>{past}</>;
  const choose = (s: Section) => { setSection(s); setOpened(prev => new Set([...prev, s])); };
  const button = (s: Section, label: string) => (
    <button type="button" className={`view-switch__btn${s === section ? ' active' : ''}`} aria-pressed={s === section} onClick={() => choose(s)}>{label}</button>
  );
  return (
    <div className="log-tab">
      <div className="view-switch" role="group" aria-label="Bereich">
        {button('messages', 'Meldungen')}
        {button('past', 'Zeitreise')}
      </div>
      {opened.has('messages') && <div hidden={section !== 'messages'}><LogView api={api} /></div>}
      {opened.has('past') && <div hidden={section !== 'past'}>{past}</div>}
    </div>
  );
}
