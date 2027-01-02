// Is the panel in frontend/dist/ really built from the sources next to it?
//
//   node scripts/check_panel_build.mjs             clean build, then compare
//   node scripts/check_panel_build.mjs --built DIR compare with a finished build
//   … --dist DIR                                   check another folder than frontend/dist
//
// The sources are copied to an empty folder outside the repository, the
// packages come from package-lock.json (npm ci), the output folder starts
// empty.  Then the list of files and every byte must match.  Nothing in the
// repository is written.  Exit code: 0 same, 1 different, 2 could not check.
import { spawnSync } from 'node:child_process';
import { cpSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { basename, dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';

const FRONTEND = join(dirname(fileURLToPath(import.meta.url)), '..', 'custom_components', 'openwrt_router', 'frontend');
export const DIST = join(FRONTEND, 'dist');
const CI_NODE = '24'; // .github/workflows/tests.yaml, job "frontend"

/** What the integration serves: panel and dashboard cards, German and English, with their loaders. */
export const SHIPPED = [
  'index.html',
  'router-cards-loader.js',
  'router-cards.en.js',
  'router-cards.js',
  'topology-bundle.en.js',
  'topology-bundle.js',
  'topology-panel.js',
];

/** Every file below `dir`, hidden ones and subfolders included. */
function filesOf(dir) {
  return readdirSync(dir, { recursive: true, withFileTypes: true })
    .filter(entry => !entry.isDirectory())
    .map(entry => relative(dir, join(entry.parentPath, entry.name)).split(sep).join('/'))
    .sort();
}

/** One sentence per difference; an empty list means: the same files with the same bytes. */
export function compare(built, shipped) {
  const fresh = filesOf(built);
  const old = filesOf(shipped);
  const problems = [];
  // Without this, a build that drops a file would agree with a dist/ that lacks it too.
  for (const name of SHIPPED) if (!fresh.includes(name)) problems.push(`${name}: the build no longer makes this file`);
  for (const name of fresh) {
    if (!SHIPPED.includes(name)) problems.push(`${name}: new file, add it to SHIPPED in scripts/check_panel_build.mjs`);
    if (!old.includes(name)) {
      problems.push(`${name}: missing in dist/`);
      continue;
    }
    const a = readFileSync(join(built, name));
    const b = readFileSync(join(shipped, name));
    if (a.equals(b)) continue;
    let at = 0;
    while (at < a.length && at < b.length && a[at] === b[at]) at += 1;
    problems.push(`${name}: differs from byte ${at} on (built ${a.length} bytes, dist/ ${b.length} bytes)`);
  }
  for (const name of old) if (!fresh.includes(name)) problems.push(`${name}: in dist/, but no build makes it`);
  return problems;
}

/** Settings of this computer must not reach the build; ignored files (node_modules, *.local) do not either. */
const cleanEnv = () =>
  Object.fromEntries(Object.entries(process.env).filter(([key]) => key !== 'NODE_ENV' && !key.startsWith('VITE_')));
const isSource = path => !['node_modules', 'dist'].includes(basename(path)) && !path.endsWith('.local');

/** Builds the sources of `frontend` inside `work` (empty) and returns the output folder. */
export function buildClean(frontend, work) {
  const topology = join(work, 'topology');
  for (const part of ['topology', 'owl-brand']) {
    cpSync(join(frontend, part), join(work, part), { recursive: true, filter: isSource });
  }
  mkdirSync(join(work, 'dist'));
  for (const args of [['ci', '--include=dev', '--ignore-scripts', '--no-audit', '--no-fund'], ['run', 'build']]) {
    console.log(`> npm ${args.join(' ')}`);
    const { status, error } = spawnSync('npm', args, { cwd: topology, env: cleanEnv(), stdio: 'inherit' });
    if (status !== 0) throw new Error(`npm ${args[0]} failed (${error?.message ?? `exit code ${status}`})`);
  }
  return join(work, 'dist');
}

function main() {
  const { values } = parseArgs({ options: { built: { type: 'string' }, dist: { type: 'string', default: DIST } } });
  const dist = resolve(values.dist);
  if (!existsSync(dist)) throw new Error(`${dist} does not exist`);
  const work = values.built ? null : mkdtempSync(join(realpathSync(tmpdir()), 'panel-build-'));
  let problems;
  try {
    if (work && process.versions.node.split('.')[0] !== CI_NODE) {
      console.warn(`Note: this is Node ${process.versions.node}, GitHub builds with Node ${CI_NODE}.`);
    }
    problems = compare(work ? buildClean(FRONTEND, work) : resolve(values.built), dist);
  } finally {
    if (work) rmSync(work, { recursive: true, force: true });
  }
  if (problems.length === 0) {
    console.log(`The panel in dist/ matches its sources (${SHIPPED.length} files, byte for byte).`);
    return 0;
  }
  console.error('The panel in dist/ does not match its sources:');
  for (const problem of problems) console.error(`  - ${problem}`);
  console.error('Run "npm ci" and "npm run build" in frontend/topology, delete files no build makes,');
  console.error('and set a new _PANEL_VERSION or _CARDS_VERSION (docs/panel-language.md).');
  return 1;
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    process.exitCode = main();
  } catch (err) {
    console.error(`Could not check the panel: ${err.message}`);
    process.exitCode = 2;
  }
}
