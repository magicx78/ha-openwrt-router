/**
 * Fold — one line per topic in "Einfach": sign, name, one sentence. The card
 * behind it opens on a tap.
 *
 * "Einfach" grew to seventeen cards, a page of several screens. A person who
 * only wants to know whether everything is fine reads the lines; a topic that
 * wants attention moves up under "Was ist los?" by itself.
 *
 * The card stays what it is and keeps loading in the background. Name, state
 * and sentence are read from what it shows (`h2`, the first element with a
 * `simple-tone--…` class, its title), so a card needs no extra code to appear
 * here, and a card that shows nothing has no line.
 */

import React, { createContext, useContext, useEffect, useId, useRef, useState } from 'react';
import type { Tone } from './simpleModel';
import { foldAttention, foldOrder, readTone, shortText } from './foldModel';

const SIGN: Record<Tone, string> = { ok: '✓', warn: '!', bad: '✕', unknown: '?' };

/** Told whenever a line starts or stops warning; SimpleView counts them for "Muss ich etwas tun?". */
export const AttentionContext = createContext<((id: string, attention: boolean) => void) | null>(null);

interface Seen {
  title: string;
  tone: Tone | null;
  status: string;
}

interface Props {
  children: React.ReactNode;
  /** For content that is no card of its own: name, state and sentence given here. */
  title?: string;
  tone?: Tone | null;
  status?: string;
  /** What the topic is, shown while the card has no verdict of its own. */
  hint?: string;
  /** Stays in its place even when it warns: the same thing is already said under "Was ist los?", or it is a look back. */
  quiet?: boolean;
  /** Opens the line when it becomes true (a message on the phone was tapped). */
  opened?: boolean;
}

function look(body: HTMLElement): Seen | null {
  const title = body.querySelector('h2')?.textContent?.trim();
  if (!title) return null;
  // the card's verdict: its head line, or a row written like a problem; plain list rows are items
  const head = [...body.querySelectorAll<HTMLElement>('[class*="simple-tone--"]')]
    .find(el => el.tagName !== 'LI' || el.classList.contains('simple-problem'));
  const tone = head ? readTone(head.className) : null;
  const line = head?.querySelector('[class*="__title"]');
  return { title, tone, status: tone === null ? '' : shortText(line?.textContent ?? '') };
}

export function Fold({ children, title, tone, status, hint, quiet = false, opened = false }: Props) {
  const body = useRef<HTMLDivElement>(null);
  const [seen, setSeen] = useState<Seen | null>(null);
  // While open, the line keeps the place it had: somebody is reading or pressing in it.
  const [heldUp, setHeldUp] = useState<boolean | null>(opened ? false : null);
  const open = heldUp !== null;
  const id = useId();
  const given = title !== undefined;

  useEffect(() => { if (opened) setHeldUp(prev => prev ?? false); }, [opened]);

  useEffect(() => {
    const el = body.current;
    if (!el || given) return undefined;
    const read = () => {
      const next = look(el);
      setSeen(prev => (prev?.title === next?.title && prev?.tone === next?.tone && prev?.status === next?.status ? prev : next));
    };
    read();
    const watch = new MutationObserver(read);
    watch.observe(el, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['class'] });
    return () => watch.disconnect();
  }, [given]);

  const shown: Seen | null = given ? { title, tone: tone ?? null, status: status ?? '' } : seen;
  const attention = !quiet && foldAttention(shown?.tone ?? null);
  const report = useContext(AttentionContext);
  useEffect(() => {
    if (!attention || !report) return undefined;
    report(id, true);
    return () => report(id, false);
  }, [attention, report, id]);

  return (
    <section
      className={`simple-fold${shown?.tone ? ` simple-tone--${shown.tone}` : ''}${attention ? ' simple-fold--attention' : ''}${open ? ' simple-fold--open' : ''}`}
      style={foldOrder(heldUp, attention)}
      hidden={shown === null}
    >
      <button type="button" className="simple-fold__head" aria-expanded={open} aria-controls={id} onClick={() => setHeldUp(open ? null : attention)}>
        <span className={`simple-sign${shown?.tone ? '' : ' simple-sign--none'}`} aria-hidden="true">{shown?.tone ? SIGN[shown.tone] : ''}</span>
        <span className="simple-fold__text">
          <span className="simple-fold__title">{shown?.title}</span>
          {(shown?.status || hint) && <span className="simple-fold__status">{shown?.status || hint}</span>}
        </span>
        <span className="simple-fold__more">{open ? 'Schließen' : 'Öffnen'}</span>
      </button>
      <div id={id} className="simple-fold__body" hidden={!open} ref={body}>{children}</div>
    </section>
  );
}
