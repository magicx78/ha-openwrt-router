/**
 * modalFocus — the Tab key stays in a dialog of the panel (ConfigModal).
 *
 * The browser moves the focus inside the dialog by itself, so groups of radio
 * buttons and scrolling areas work as everywhere. Only the step that would
 * leave the dialog goes on at its other end.
 */

/** What the Tab key may reach; what is locked, hidden or not chosen in its group is taken out below. */
const REACHABLE = 'a[href], button, input, select, textarea, summary, [tabindex], [contenteditable="true"]';

/**
 * Where a step out of the dialog goes: 'first' or 'last'; null while the
 * browser still finds something inside. `before` and `after` say whether the
 * dialog has a stop before and after the element with the focus.
 */
export function wrapTo(shift: boolean, before: boolean, after: boolean): 'first' | 'last' | null {
  if (shift) return before ? null : 'last';
  return after ? null : 'first';
}

function visible(el: HTMLElement): boolean {
  return typeof el.checkVisibility === 'function' ? el.checkVisibility({ visibilityProperty: true }) : el.getClientRects().length > 0;
}

/** The stops of the Tab key inside `box`, in the order of the page. */
function stops(box: HTMLElement): HTMLElement[] {
  const all = [...box.querySelectorAll<HTMLElement>(REACHABLE)]
    .filter(el => el.tabIndex >= 0 && !el.matches(':disabled') && visible(el));
  const isRadio = (el: HTMLElement): el is HTMLInputElement => el instanceof HTMLInputElement && el.type === 'radio' && el.name !== '';
  // a group of radio buttons is one stop: the chosen one
  return all.filter(el => !isRadio(el) || el.checked
    || !all.some(other => isRadio(other) && other.checked && other.name === el.name && other.form === el.form));
}

/**
 * Handles the Tab key for the dialog `box`; `at` is the element with the
 * focus, null or outside when the focus got lost. True: handled, the browser
 * must not move the focus as well.
 */
export function keepTabInside(box: HTMLElement, at: Element | null, shift: boolean): boolean {
  const list = stops(box);
  if (list.length === 0) {
    box.focus();
    return true;
  }
  const inside = at !== null && box.contains(at);
  const lies = (el: HTMLElement, side: number) => el !== at && (at!.compareDocumentPosition(el) & side) !== 0;
  const before = inside && at !== box && list.some(el => lies(el, Node.DOCUMENT_POSITION_PRECEDING));
  const after = inside && list.some(el => lies(el, Node.DOCUMENT_POSITION_FOLLOWING));
  const end = wrapTo(shift, before, after);
  if (end === null) return false;
  (end === 'first' ? list[0] : list[list.length - 1]).focus();
  return true;
}
