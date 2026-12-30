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
import type { Topic } from './tasks';
import { TermList } from '../glossary/Glossary';
import type { TermId } from '../glossary/terms.ts';
import { termsIn } from '../glossary/words.ts';
import { foldAttention, foldOrder, readTone, shortText } from './foldModel';

const SIGN: Record<Tone, string> = { ok: '✓', warn: '!', bad: '✕', unknown: '?' };

/** What a line tells SimpleView about itself; null when it is not on the page. */
export interface FoldState { topic?: Topic; title: string; attention: boolean }

export interface FoldPage {
  report: (id: string, state: FoldState | null) => void;
  /** The line a task wants open; `n` grows with every tap, so the same line opens again. */
  wanted: { topic: Topic; n: number } | null;
  /** The way to the same thing in "Experte"; null when this user has none there. */
  expert?: (topic: Topic) => (() => void) | null;
}

export const FoldContext = createContext<FoldPage | null>(null);

interface Seen {
  title: string;
  tone: Tone | null;
  status: string;
}

interface Props {
  children: React.ReactNode;
  /** Which line this is: a task or a jump can open it. */
  topic?: Topic;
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

/** Text in a closed <details>, other than its summary, is not on the screen. */
function inClosedDetails(el: Element | null | undefined): boolean {
  const closed = el?.closest('details:not([open])');
  return !!closed && !el?.closest('summary');
}

/** The technical words of the open card, without the line that explains them. */
function readTerms(body: HTMLElement): TermId[] {
  const texts: string[] = [];
  const walk = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const at = walk.currentNode.parentElement;
    if (!at?.closest('.simple-fold__foot') && !inClosedDetails(at)) texts.push(walk.currentNode.textContent ?? '');
  }
  return termsIn(texts.join('\n'));
}

export function Fold({ children, topic, title, tone, status, hint, quiet = false, opened = false }: Props) {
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

  const [terms, setTerms] = useState<readonly TermId[]>([]);
  useEffect(() => {
    const el = body.current;
    if (!el || !open) return undefined;
    const read = () => {
      const next = readTerms(el);
      setTerms(prev => (prev.join() === next.join() ? prev : next));
    };
    read();
    const watch = new MutationObserver(read);
    watch.observe(el, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['open'] });
    return () => watch.disconnect();
  }, [open]);

  const shown: Seen | null = given ? { title, tone: tone ?? null, status: status ?? '' } : seen;
  const attention = !quiet && foldAttention(shown?.tone ?? null);
  const page = useContext(FoldContext);
  const report = page?.report;
  const name = shown?.title;
  useEffect(() => {
    if (!report || name === undefined) return undefined;
    report(id, { topic, title: name, attention });
    return () => report(id, null);
  }, [report, id, topic, name, attention]);

  const toExpert = topic !== undefined ? page?.expert?.(topic) ?? null : null;
  const wanted = topic !== undefined && page?.wanted?.topic === topic ? page.wanted.n : 0;
  const head = useRef<HTMLButtonElement>(null);
  const toHead = useRef(false);
  const [jump, setJump] = useState(0);
  useEffect(() => {
    if (wanted === 0) return;
    toHead.current = true;
    setHeldUp(prev => prev ?? attention);
    setJump(wanted);
  }, [wanted]); // only a tap opens; a line that starts to warn later does not
  // After the render that opened it: the line is at its place by then.
  useEffect(() => {
    if (!toHead.current) return;
    toHead.current = false;
    const line = head.current;
    line?.focus({ preventScroll: true });
    // Only the page moves: scrollIntoView would also push the bar on top out of the frame around it.
    const page = line?.closest('.simple-main');
    if (line && page) page.scrollTop += line.getBoundingClientRect().top - page.getBoundingClientRect().top - 8;
  }, [jump]);

  return (
    <section
      className={`simple-fold${shown?.tone ? ` simple-tone--${shown.tone}` : ''}${attention ? ' simple-fold--attention' : ''}${open ? ' simple-fold--open' : ''}`}
      style={foldOrder(heldUp, attention)}
      hidden={shown === null}
    >
      <button ref={head} type="button" className="simple-fold__head" aria-expanded={open} aria-controls={id} onClick={() => setHeldUp(open ? null : attention)}>
        <span className={`simple-sign${shown?.tone ? '' : ' simple-sign--none'}`} aria-hidden="true">{shown?.tone ? SIGN[shown.tone] : ''}</span>
        <span className="simple-fold__text">
          <span className="simple-fold__title">{shown?.title}</span>
          {(shown?.status || hint) && <span className="simple-fold__status">{shown?.status || hint}</span>}
        </span>
        <span className="simple-fold__more">{open ? 'Schließen' : 'Öffnen'}</span>
      </button>
      <div id={id} className="simple-fold__body" hidden={!open} ref={body}>
        {children}
        {open && (terms.length > 0 || toExpert) && (
          <div className="simple-fold__foot">
            {terms.length > 0 && <TermList label="Begriffe:" ids={terms} />}
            {toExpert && <button type="button" className="simple-link" onClick={toExpert}>In „Experte“ öffnen</button>}
          </div>
        )}
      </div>
    </section>
  );
}
