// Runs the browser tests of the panel: starts the dev server, opens the page
// once so that Vite has prepared everything, then starts node's test runner.
//
//   scripts/test.sh browser            all flows
//   scripts/test.sh browser experten   only files whose name contains the word
//
// Invented example data only, and nothing here ever talks to a router or to
// Home Assistant (docs/browser-tests.md).
import { spawn } from 'node:child_process';
import { readdirSync } from 'node:fs';
import { createServer as createNetServer } from 'node:net';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { launch } from './kit.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const PANEL = join(HERE, '..', '..', 'custom_components', 'openwrt_router', 'frontend', 'topology');
const { createServer } = await import(pathToFileURL(join(PANEL, 'node_modules', 'vite', 'dist', 'node', 'index.js')));

const wanted = process.argv.slice(2);
const files = readdirSync(HERE).filter(f => f.endsWith('.test.mjs') && (wanted.length === 0 || wanted.some(w => f.includes(w))));
if (files.length === 0) {
  console.error(`No browser test matches: ${wanted.join(' ')}`);
  process.exit(2);
}

const port = await new Promise((resolve, reject) => {
  const probe = createNetServer().on('error', reject).listen(0, '127.0.0.1', () => {
    const { port: free } = probe.address();
    probe.close(() => resolve(free));
  });
});
// no watching: a page must never reload in the middle of a flow
const server = await createServer({ root: PANEL, logLevel: 'warn', server: { host: '127.0.0.1', port, strictPort: true, watch: null } });
await server.listen();
const base = `http://127.0.0.1:${port}/`;
let code = 1;
try {
  const browser = await launch();
  const page = await browser.newPage();
  await page.goto(base);
  await page.locator('.topo-app, .simple-view, button').first().waitFor({ timeout: 60_000 });
  await browser.close();
  code = await new Promise((resolve, reject) => {
    const child = spawn(process.execPath, ['--test', ...files.map(f => join(HERE, f))], { stdio: 'inherit', env: { ...process.env, BASE: base } });
    child.on('error', reject);
    child.on('exit', c => resolve(c ?? 1));
  });
} finally {
  await server.close();
}
process.exit(code);
