// The cards with their own state: a write without an answer (502, 504, the
// connection broke) is "not confirmed yet", never "failed, send it again".
// A clear refusal keeps its own sentence (node:test).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/unconfirmed-cards-test/bundle.mjs');

/** card → name of its sentence function in the bundle */
const CARDS = {
  changes: 'changeErrorText',
  newcomers: 'newErrorText',
  nightrest: 'nightErrorText',
  portassist: 'editErrorText',
  vacation: 'vacationErrorText',
  vpn: 'deviceErrorText',
};

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export { TopologyFetchError } from '../api';",
        "export { UNCONFIRMED_TEXT } from './plainError';",
        "export { changeErrorText } from '../changes/changeApi';",
        "export { newErrorText } from '../newcomers/newApi';",
        "export { nightErrorText } from '../nightrest/nightApi';",
        "export { editErrorText } from '../portassist/assistApi';",
        "export { vacationErrorText } from '../vacation/vacationApi';",
        "export { deviceErrorText } from '../vpn/vpnModel';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const AGAIN = /noch einmal|erneut/;

for (const [card, name] of Object.entries(CARDS)) {
  const text = err => M[name](err);
  test(`${card}: no answer is not a failure and no advice to repeat`, () => {
    for (const lost of [new M.TopologyFetchError('HTTP 502', 502), new M.TopologyFetchError('HTTP 504', 504), new TypeError('Failed to fetch')]) {
      assert.equal(text(lost), M.UNCONFIRMED_TEXT);
      assert.doesNotMatch(text(lost), AGAIN);
    }
  });
  test(`${card}: a clear refusal keeps its own sentence`, () => {
    for (const refused of [new M.TopologyFetchError('HTTP 500', 500), new M.TopologyFetchError('HTTP 403', 403)]) {
      assert.notEqual(text(refused), M.UNCONFIRMED_TEXT);
    }
  });
}
