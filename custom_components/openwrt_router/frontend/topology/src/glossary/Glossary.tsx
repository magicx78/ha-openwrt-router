/**
 * Glossary.tsx — technical terms that explain themselves when tapped.
 *
 * <GlossaryProvider> sits once at the top of the panel and owns the one
 * explanation window; <Term> and <TermLabel> open it. Without a provider both
 * render plain text, so a component can be used (and tested) on its own.
 *
 * The window is a native modal <dialog>: top layer (nothing clips it, no
 * transformed parent moves it), Escape and focus handling from the browser.
 */

import React, { createContext, useCallback, useContext, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { glossaryLang, relatedTerms, sortedTerms, termForLabel, termText, type Lang, type TermId } from './terms.ts';

interface GlossaryApi {
  lang: Lang;
  open: (id: TermId, trigger: HTMLElement) => void;
}

const GlossaryContext = createContext<GlossaryApi | null>(null);

const UI = {
  de: { hint: 'Erklärung anzeigen', close: 'Schließen', related: 'Dazu passt' },
  en: { hint: 'Show explanation', close: 'Close', related: 'Related' },
} as const;

/** Gap to the term and to the window edge, in px. */
const GAP = 8;

interface Opened {
  id: TermId;
  trigger: HTMLElement;
}

export function GlossaryProvider({ language, children }: { language?: string | null; children: React.ReactNode }) {
  const lang = glossaryLang(language);
  const [opened, setOpened] = useState<Opened | null>(null);
  const open = useCallback((id: TermId, trigger: HTMLElement) => setOpened({ id, trigger }), []);
  const api = useMemo(() => ({ lang, open }), [lang, open]);
  return (
    <GlossaryContext.Provider value={api}>
      {children}
      {opened && (
        <TermDialog
          id={opened.id}
          trigger={opened.trigger}
          lang={lang}
          onSelect={id => setOpened({ ...opened, id })}
          onClose={() => {
            setOpened(null);
            opened.trigger.focus();
          }}
        />
      )}
    </GlossaryContext.Provider>
  );
}

interface TermDialogProps {
  id: TermId;
  trigger: HTMLElement;
  lang: Lang;
  onSelect: (id: TermId) => void;
  onClose: () => void;
}

export function TermDialog({ id, trigger, lang, onSelect, onClose }: TermDialogProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const t = termText(id, lang);
  const ui = UI[lang];

  useLayoutEffect(() => {
    const d = dialog.current;
    if (!d) return;
    if (!d.open) d.showModal();
    heading.current?.focus();
    // Next to the term; a phone shows it at the bottom edge (glossary.css).
    const at = trigger.getBoundingClientRect();
    const below = at.bottom + GAP;
    const fits = below + d.offsetHeight + GAP <= window.innerHeight;
    const top = fits ? below : at.top - GAP - d.offsetHeight;
    const left = Math.min(at.left, window.innerWidth - d.offsetWidth - GAP);
    d.style.setProperty('--term-top', `${Math.max(GAP, top)}px`);
    d.style.setProperty('--term-left', `${Math.max(GAP, left)}px`);
  }, [id, trigger]);

  return (
    <dialog
      ref={dialog}
      className="term-dialog"
      lang={lang}
      aria-labelledby="term-dialog-title"
      aria-describedby="term-dialog-text"
      onClose={onClose}
      // The backdrop belongs to the dialog element, the content to .term-dialog__box.
      onClick={e => { if (e.target === e.currentTarget) e.currentTarget.close(); }}
      // Escape closes this window only, not a detail behind it.
      onKeyDown={e => e.stopPropagation()}
    >
      <div className="term-dialog__box">
        <h2 id="term-dialog-title" ref={heading} tabIndex={-1}>{t.title}</h2>
        <div id="term-dialog-text">
          <p>{t.text}</p>
          {t.tip && <p className="term-dialog__tip">{t.tip}</p>}
        </div>
        {relatedTerms(id).length > 0 && (
          <div className="term-dialog__related">
            <span>{ui.related}:</span>
            {relatedTerms(id).map(r => (
              <button key={r} type="button" className="term-chip" onClick={() => onSelect(r)}>{termText(r, lang).title}</button>
            ))}
          </div>
        )}
        <button type="button" className="term-dialog__close" onClick={() => dialog.current?.close()}>{ui.close}</button>
      </div>
    </dialog>
  );
}

function TermButton({ id, className, children }: { id: TermId; className: string; children: React.ReactNode }) {
  const api = useContext(GlossaryContext);
  if (!api) return <>{children}</>;
  return (
    <button
      type="button"
      className={className}
      aria-haspopup="dialog"
      title={UI[api.lang].hint}
      onClick={e => {
        // A term may stand in a row or a <summary> with a click of its own.
        e.preventDefault();
        e.stopPropagation();
        api.open(id, e.currentTarget);
      }}
    >
      {children}
    </button>
  );
}

/** One term in running text or next to a value. */
export function Term({ id, children }: { id: TermId; children: React.ReactNode }) {
  return <TermButton id={id} className="term">{children}</TermButton>;
}

/**
 * A label of the panel: tappable where the glossary knows it, else plain text.
 * "Band · SSID" becomes two terms.
 */
export function TermLabel({ text }: { text: string }) {
  const whole = termForLabel(text);
  if (whole) return <Term id={whole}>{text}</Term>;
  return (
    <>
      {text.split(' · ').map((part, i) => {
        const id = termForLabel(part);
        return <React.Fragment key={i}>{i > 0 && ' · '}{id ? <Term id={id}>{part}</Term> : part}</React.Fragment>;
      })}
    </>
  );
}

/**
 * All terms, A to Z; with `ids` one slim line of a few, for lists whose rows
 * are buttons themselves.
 */
export function TermList({ label, ids }: { label?: string; ids?: readonly TermId[] }) {
  const api = useContext(GlossaryContext);
  if (!api) return null;
  return (
    <div className={`term-list${ids ? ' term-list--line' : ''}`}>
      {label && <span>{label}</span>}
      {(ids ?? sortedTerms(api.lang)).map(id => (
        <TermButton key={id} id={id} className={ids ? 'term' : 'term-chip'}>{termText(id, api.lang).title}</TermButton>
      ))}
    </div>
  );
}
