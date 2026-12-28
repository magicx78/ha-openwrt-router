/**
 * sheetPrint.ts — the sheet on paper or as a file.
 *
 * The panel sits deep inside Home Assistant's page, so the sheet is put
 * beside it, directly into the body, and everything else is hidden while
 * printing. No frame and no second window: Safari on iPhone and iPad prints
 * the page around a frame, and blocks windows.
 */

import { saveBlob } from '../utils/saveBlob';
import pageCSS from './page.css?inline';
import paperCSS from './paper.css?inline';

/** The id page.css prints. */
const HOST = 'owrt-print-sheet';

/** The Home Assistant app shows pages in a view that cannot print. */
export function isHomeAssistantApp(userAgent: string): boolean {
  return /\bHome Assistant\//.test(userAgent);
}

/** The whole page of the saved file; `article` is the rendered sheet. */
export function sheetFile(article: string): string {
  return `<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Notfallblatt</title>
<style>${paperCSS}</style></head><body style="margin:0">${article}</body></html>
`;
}

/** Opens the print dialog; returns the cleanup for when the card goes away. */
export function printSheet(article: string): () => void {
  document.getElementById(HOST)?.remove();
  const host = document.createElement('div');
  host.id = HOST;
  const style = document.createElement('style');
  style.textContent = pageCSS;
  // page rules count only in the document, the sheet's own style stays inside
  host.appendChild(style);
  const root = host.attachShadow({ mode: 'open' });
  root.innerHTML = `<style>${paperCSS}</style>${article}`;
  document.body.appendChild(host);
  // Safari on iOS returns from print() while its dialog is still open and may
  // lay the page out again: keep the sheet until somebody touches the page.
  const remove = () => {
    host.remove();
    window.removeEventListener('pointerdown', remove, true);
  };
  window.addEventListener('pointerdown', remove, true);
  window.print();
  return remove;
}

/**
 * Save the sheet as a file. In the app over the system's share dialog when
 * there is one: it offers printing and "save to files".
 */
export async function saveSheet(article: string, inApp: boolean): Promise<void> {
  const name = 'notfallblatt.html';
  const blob = new Blob([sheetFile(article)], { type: 'text/html;charset=utf-8' });
  if (inApp && typeof navigator.canShare === 'function') {
    const files = [new File([blob], name, { type: 'text/html' })];
    if (navigator.canShare({ files })) {
      try {
        await navigator.share({ files });
        return;
      } catch (err) {
        if ((err as DOMException)?.name === 'AbortError') return; // closed by the user
      }
    }
  }
  saveBlob(blob, name);
}
