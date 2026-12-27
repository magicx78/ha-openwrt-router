/**
 * dom.ts — tiny element builder for the dashboard cards.
 *
 * Device names come from DHCP, so anybody in the network chooses them: text
 * only ever enters the page as a text node or attribute, never as HTML.
 */

export type Child = Node | string | number | null | undefined | false | Child[];
type Props = Record<string, unknown>;

function append(el: Node, child: Child): void {
  if (child == null || child === false) return;
  if (Array.isArray(child)) child.forEach(c => append(el, c));
  else el.appendChild(child instanceof Node ? child : document.createTextNode(String(child)));
}

/** `on…` props are listeners, everything else is an attribute; true = empty attribute. */
export function h(tag: string, props: Props | null, ...children: Child[]): HTMLElement {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props ?? {})) {
    if (value == null || value === false) continue;
    if (key.startsWith('on')) el.addEventListener(key.slice(2).toLowerCase(), value as EventListener);
    else el.setAttribute(key, value === true ? '' : String(value));
  }
  append(el, children);
  return el;
}

/** Home Assistant's own icon element. */
export const icon = (name: string, cls = ''): HTMLElement =>
  h('ha-icon', { icon: `mdi:${name}`, class: `ic ${cls}`.trim(), 'aria-hidden': 'true' });

const SVG = 'http://www.w3.org/2000/svg';

/** The same for SVG elements (attributes only). */
export function s(tag: string, props: Props, ...children: Child[]): Element {
  const el = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(props)) el.setAttribute(key, String(value));
  append(el, children);
  return el;
}

/** Line of values 0–100, drawn over the full width. */
export function sparkline(values: number[], label: string): Element | null {
  if (values.length < 2) return null;
  const top = Math.max(20, ...values);
  const points = values
    .map((v, i) => `${((i / (values.length - 1)) * 100).toFixed(1)},${(24 - (v / top) * 22).toFixed(1)}`)
    .join(' ');
  return s('svg', { viewBox: '0 0 100 25', preserveAspectRatio: 'none', class: 'spark', role: 'img', 'aria-label': label },
    s('polyline', { points }));
}
