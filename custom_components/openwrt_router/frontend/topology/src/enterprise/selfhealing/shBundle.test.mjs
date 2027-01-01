// The BUILT bundle (../dist/topology-bundle.js, made by `npm run build` and
// committed): the Self-Healing tab adds no HTTP method other than GET.
// The counts are pinned against main's bundle at 06da693 (before the tab):
// "POST" 12, "PUT"/"DELETE"/"PATCH" 0, "GET" 29. The tab adds exactly two
// "GET" (fetch's method and hass.callApi('GET', …) in shApi.ts) and, since
// C2-G, exactly one "POST" (the method of shWriteApi.ts, the tab's only
// writing file); when another tab changes these numbers on main, the pins
// move with that change. The guest Wi-Fi card (simple/guestApi.ts) added one
// "GET" (list) and three "POST" (show, release, withdraw). The internet log (createInternetLogApi)
// added one "GET", the weekly report one "GET" and one "POST" (notification),
// the Self-Healing choice (healing/healApi.ts) one "GET" and one "POST".
// Internet usage (src/usage/usageApi.ts) adds one GET (read) and one POST (switch the measuring on).
// The VPN status (src/vpn/vpnApi.ts) adds one GET.
// The internet pause (pause/pauseApi.ts) adds one GET and one POST.
// The router updates (firmware/firmwareApi.ts) one GET and one POST.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const bundle = readFileSync(join(here, '../../../../dist/topology-bundle.js'), 'utf8');

const count = word => (bundle.match(new RegExp(`["'\`]${word}["'\`]`, 'g')) ?? []).length;

// the last + 1 of GET and POST: Wi-Fi tuning (read the tuning, start a neighbour scan);
// Device records: + 1 GET (list) + 1 POST (save), Home Assistant's own store.
// Waking a device: + 1 POST (Home Assistant sends the signal).
// one more GET: the port openings (src/openings/openingsApi.ts)
// two more GET: router backups (compare two routers, read the encryption state)
// Router tests (src/links/linksApi.ts): + 1 GET (links) + 1 POST (the switch).
// Router positions for everyone (routercard/layoutApi.ts): + 1 GET + 1 POST.
// "I know this device" in the device form: + 1 POST (the Security Center's own route, Home Assistant only).
// Details per measuring point (diagnostics/diagnosticsApi.ts): + 1 GET (memory only, no router call).
// Automatic channel choice (wifitune/tuneApi.ts): + 2 POST (the switch, one run now).
// Devices at their best router (choice/choiceApi.ts): + 1 GET (memory only, no router call).
// Help with placing routers (placement/placementApi.ts): + 1 GET + 1 POST (its own store, readings only).
// "My internet does not work" (helpcheck/helpApi.ts): + 1 POST (starts the check, reads only).
// Wi-Fi password on all routers (wifipass/wifiPassApi.ts): + 1 GET (state) + 4 POST (change, dismiss; current and compare only read).
// A new device for the VPN (vpn/vpnApi.ts): + 2 POST (make an access, take it away).
// May the automatic channel choice narrow channels (wifitune/tuneApi.ts): + 1 POST.
// The Wi-Fi night rest (one GET, two POST).
// The emergency sheet (emergency/sheetApi.ts): + 1 GET + 1 POST, Home Assistant's own store.
// Devices that keep dropping out (trouble/, api.ts trouble()): + 1 GET.
// New devices (newcomers/newApi.ts): + 1 GET + 3 POST (settings, decide, test).
// What stops working without a router (whatif/whatifApi.ts): + 1 GET, read only.
// 1.75.0, on top of the 55 GET and 42 POST of 1.74.0, in this order: the list of changes (changes/), addresses (dhcp/),
// the assistant for port forwards (portassist/), the firewall (firewall/, 2 GET), the holiday mode (vacation/) and
// replacing a router (replace/): one GET and one POST each, but for the firewall's second GET.
// The limit for reads (api.ts requestOnce): + 1 GET, a comparison that picks the reads, no new request.
// The log (log/logApi.ts): + 2 GET (page, settings) + 2 POST (settings, delete), Home Assistant's own files, never a router.
// The limit for reads in the clients with their own fetch (config/, security/, diagnostics/, traffic/): + 4 GET,
// one comparison each that picks the reads (as in api.ts requestOnce), no new request.
test('the bundle has the tab, and no other method string than main had', () => {
  assert.ok(bundle.includes('/api/openwrt_router/enterprise/selfhealing/v1'), 'the tab is in the bundle');
  assert.deepEqual(
    { GET: count('GET'), POST: count('POST'), PUT: count('PUT'), DELETE: count('DELETE'), PATCH: count('PATCH') },
    { GET: 55 + 1 + 1 + 1 + 2 + 1 + 1 + 1 + 2 + 4, POST: 42 + 1 + 1 + 1 + 1 + 1 + 1 + 2 + 2, PUT: 0, DELETE: 0, PATCH: 0 },
  );
});

test('the dev mock and its fixture are not in the bundle', () => {
  assert.ok(!bundle.includes('mock: request failed'));
  assert.ok(!bundle.includes('rem_00000000000000000000000000000002'));
  // C2-G: the released fixture (dev mock only) stays out too
  const R = JSON.parse(readFileSync(join(here, 'shFixtureReleased.json'), 'utf8'));
  for (const id of [R.detail_waiting.body.action.action_id, R.detail_manual.body.action.action_id, R.detail_waiting.body.action.router_id]) {
    assert.ok(!bundle.includes(id), id);
  }
});

test('C2-G: the write routes are in the bundle only as shWriteApi.ts builds them', () => {
  assert.ok(bundle.includes('saved_config_is_running'));
  assert.doesNotMatch(bundle, /selfhealing\/v1\/(holds|fleet|actions\/[^"'`]*\/(cancel|escalate|execute))/);
});
