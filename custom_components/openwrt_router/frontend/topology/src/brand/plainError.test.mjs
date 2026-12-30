// One wording for failed requests (plainError.ts): no code in the sentence,
// the technical line apart from it (node:test).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/plain-error-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './plainError';",
        "export { ErrorNote, StaleNote, TechDetail } from './Controls';",
        "export { TopologyFetchError } from '../api';",
        "export { errorMessage } from '../utils/intel';",
        "export { errorText as dhcpError } from '../dhcp/dhcpModel';",
        "export { errorText as wifiPassError } from '../wifipass/wifiPassModel';",
        "export { errorText as replaceError } from '../replace/replaceModel';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom', 'react/jsx-runtime'], jsx: 'automatic',
    loader: { '.css': 'empty' },
  });
  M = await import(`${pathToFileURL(outFile).href}?t=${Date.now()}`);
});

const fetchError = (status, detail, code) => new M.TopologyFetchError(detail ? `HTTP ${status}: ${detail}` : `HTTP ${status}`, status, code);

test('every status has a sentence without a code in it', () => {
  for (const status of [400, 401, 403, 404, 410, 422, 429, 500, 502, 503, 504, null]) {
    const plain = M.plainError(status === null ? new Error('boom') : fetchError(status, 'internal_error'));
    assert.ok(plain.text.length > 20, `${status}: ${plain.text}`);
    assert.doesNotMatch(plain.text, /HTTP|\d{3}|internal_error|boom/, `${status}: ${plain.text}`);
    assert.match(plain.text, /\.$/);
  }
});

test('the kinds: rights, gone, starting, input, session, busy, offline, failed', () => {
  const kind = e => M.plainError(e).kind;
  assert.equal(kind(fetchError(401)), 'session');
  assert.equal(kind(fetchError(403)), 'rights');
  assert.equal(kind(fetchError(404)), 'gone');
  assert.equal(kind(fetchError(410)), 'gone');
  assert.equal(kind(fetchError(503)), 'starting');
  assert.equal(kind(fetchError(400)), 'input');
  assert.equal(kind(fetchError(429)), 'busy');
  assert.equal(kind(fetchError(500)), 'failed');
  assert.equal(kind(new TypeError('Failed to fetch')), 'offline');
  assert.equal(kind(new Error('something')), 'failed');
  assert.equal(kind(new TypeError("Cannot read properties of undefined (reading 'nodes')")), 'failed', 'a bug is not the network');
  assert.equal(kind('HTTP 403'), 'rights', 'a status that only the text carries');
  assert.equal(kind({ status_code: 403 }), 'rights', 'the shape hass.callApi rejects with');
  assert.equal(kind(undefined), 'failed');
});

test('the technical line stays apart and is cut', () => {
  const plain = M.plainError(fetchError(500, 'x'.repeat(900)));
  assert.equal(plain.status, 500);
  assert.ok(plain.detail.startsWith('HTTP 500: x'));
  assert.equal(plain.detail.length, 300);
  assert.equal(M.plainError(undefined).detail, null);
});

test('ErrorNote: plain sentence, retry, the code only folded away', () => {
  const html = renderToStaticMarkup(React.createElement(M.ErrorNote, { error: M.plainError(fetchError(500, 'internal_error')), onRetry: () => {} }));
  assert.match(html, /role="alert"/);
  assert.match(html, /Erneut versuchen/);
  assert.match(html, /<details class="tech-detail"><summary>Technische Angaben<\/summary><code>HTTP 500: internal_error<\/code><\/details>/);
  const bare = renderToStaticMarkup(React.createElement(M.ErrorNote, { error: M.plainError(undefined) }));
  assert.doesNotMatch(bare, /details|button/);
});

test('the cards fall back to the shared sentences', () => {
  const rights = M.plainErrorText(fetchError(403));
  for (const f of [M.dhcpError, M.wifiPassError, M.replaceError]) {
    assert.equal(f(fetchError(403)), rights);
    assert.doesNotMatch(f(fetchError(500, 'internal_error')), /HTTP|internal_error/);
  }
  assert.doesNotMatch(M.errorMessage(fetchError(500, 'internal_error')), /HTTP|internal_error/);
  assert.equal(M.errorMessage(fetchError(400, 'weights must add up to 100')), 'weights must add up to 100', 'a refused entry keeps the reason, without the code');
  assert.match(M.errorMessage(fetchError(404, 'Unknown client')), /gibt es nicht mehr/, 'trying again does not bring a deleted entry back');
});

test('the panel element shows no raw error and no English loading text', () => {
  const main = readFileSync(join(here, '../main.tsx'), 'utf8');
  assert.doesNotMatch(main, /Topology load failed|Loading topology/);
  assert.doesNotMatch(main, /err\.message|String\(err\)\s*[;)]\s*\n\s*}\s*\n\s*class/);
  assert.match(main, /plainError\(err\)/);
});

test('the note "not up to date" can be closed and does not sit on the header', () => {
  const html = renderToStaticMarkup(React.createElement(M.StaleNote, { error: M.plainError(fetchError(500, 'internal_error')) }));
  assert.match(html, /role="status"/);
  assert.match(html, /<button type="button" class="owl-stale__close" aria-label="Hinweis schließen">/);
  assert.doesNotMatch(html.replace(/<details.*<\/details>/, ''), /HTTP|internal_error/);
  const css = readFileSync(join(here, 'owl-theme.css'), 'utf8');
  const rule = /\.owl-scope \.owl-stale \{[^}]*\}/.exec(css)[0];
  assert.match(rule, /bottom: 8px/);
  assert.doesNotMatch(rule, /top:/, 'at the top it covered the view switch and the search field');
});
