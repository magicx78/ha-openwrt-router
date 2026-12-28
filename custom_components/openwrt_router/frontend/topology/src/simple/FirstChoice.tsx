/**
 * FirstChoice — asked once, in a browser that has no choice yet: the short
 * view or the full one? Whoever sets the integration up is an administrator
 * and used to land in "Experte" without knowing that "Einfach" exists.
 * Only a display choice; the switch at the top changes it at any time.
 */

import React from 'react';
import { VIEW_LABEL, type ViewMode } from './viewMode';

function Choice({ view, title, text, go, children, onChoose }: {
  view: ViewMode; title: string; text: string; go: string; children: React.ReactNode; onChoose: (view: ViewMode) => void;
}) {
  return (
    <button type="button" className={`first-choice__card first-choice__card--${view}`} onClick={() => onChoose(view)}>
      <span className="first-choice__name">{title}</span>
      <span className="first-choice__text">{text}</span>
      <ul>{children}</ul>
      <span className="first-choice__go">{go}</span>
    </button>
  );
}

export function FirstChoice({ onChoose }: { onChoose: (view: ViewMode) => void }) {
  return (
    <div className="topo-app simple-app">
      <main className="simple-main first-choice">
        <h1 className="first-choice__title">Wie möchtest du dein Netzwerk sehen?</h1>
        <p className="simple-note">Beide Ansichten zeigen dasselbe Netzwerk. Du kannst oben im Panel jederzeit wechseln.</p>
        <div className="first-choice__grid">
          <Choice view="simple" title={VIEW_LABEL.simple} text="Ich will nur wissen, ob alles läuft und was zu tun ist." go="Einfach wählen" onChoose={onChoose}>
            <li>Eine Seite in Alltagssprache</li>
            <li>Meldet sich, wenn etwas zu tun ist</li>
            <li>Keine Fachbegriffe nötig</li>
          </Choice>
          <Choice view="expert" title={VIEW_LABEL.expert} text="Ich kenne mich aus und will alles sehen und einstellen." go="Experte wählen" onChoose={onChoose}>
            <li>Netzwerkkarte mit allen Routern</li>
            <li>Alle Messwerte und Werkzeuge</li>
            <li>Alle Einstellungen</li>
          </Choice>
        </div>
      </main>
    </div>
  );
}
