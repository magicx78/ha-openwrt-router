/** TaskList — "Was möchtest du tun?": one button per task, each opens a line of the page (tasks.ts). */

import React, { useState } from 'react';
import { TASKS, tasksFor, type Topic } from './tasks';

interface Props {
  /** The lines on the page: topic → the name they show. */
  lines: ReadonlyMap<string, string>;
  onOpen: (topic: Topic) => void;
}

export function TaskList({ lines, onOpen }: Props) {
  const [chosen, setChosen] = useState<string | null>(null);
  const tasks = tasksFor(new Set(lines.keys()));
  if (tasks.length === 0) return null;
  // None of them is there: the reader is no administrator.
  const others = !tasks.some(t => t.admin) && TASKS.some(t => t.admin);
  return (
    <section className="simple-card simple-tasks" aria-labelledby="simple-tasks-title">
      <h2 id="simple-tasks-title">Was möchtest du tun?</h2>
      <div className="simple-tasks__row">
        {tasks.map(t => (
          <React.Fragment key={t.id}>
            <button
              type="button"
              className="simple-link"
              aria-expanded={t.text ? t.id === chosen : undefined}
              onClick={() => (t.text ? setChosen(c => (c === t.id ? null : t.id)) : onOpen(t.topics[0]))}
            >
              {t.label}
            </button>
            {t.text && t.id === chosen && (
              <div className="simple-tasks__choice">
                <p>{t.text}</p>
                <div className="simple-tasks__row">
                  {t.topics.map(topic => (
                    <button key={topic} type="button" className="simple-link" onClick={() => onOpen(topic)}>{lines.get(topic)}</button>
                  ))}
                </div>
              </div>
            )}
          </React.Fragment>
        ))}
      </div>
      {others && <p className="simple-note">Passwort ändern, aktualisieren und sichern kann ein Administrator.</p>}
    </section>
  );
}
