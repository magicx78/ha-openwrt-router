/** linksMock.ts — DEV ONLY: invented routers for the card (dropped from the build). */

import type { LinksApi, LinksData, LinkRouter } from './linksModel';

const router = (name: string, verdict: string, link = 'network', reason: string | null = null): LinkRouter =>
  ({ router_id: `rtr_${name}`, name, test: { verdict, link, reason, measured_at: 1_800_000_000 } });

export function mockLinks(scenario: string, admin = true): LinksData {
  const routers: Record<string, LinkRouter[]> = {
    good: [router('Hauptrouter', 'good', 'provider'), router('Flur', 'good'), router('Werkstatt', 'good')],
    stuck: [router('Hauptrouter', 'silent', 'provider'), router('Flur', 'good'), router('Werkstatt', 'lossy'),
      router('Garten', 'down'), router('Keller', 'unknown', 'network', 'low_memory')],
    waiting: [router('Hauptrouter', 'waiting', 'provider'), router('Flur', 'waiting')],
  };
  const off = scenario === 'off';
  return {
    state: off ? 'off' : 'ready', router_tests: !off, interval_s: 900, packets_per_test: 6, can_change: admin,
    routers: off ? [] : routers[scenario] ?? routers.stuck,
  };
}

export function createMockLinksApi(scenario: string, admin: boolean): LinksApi {
  let current = scenario;
  return {
    load: () => Promise.resolve(mockLinks(current, admin)),
    switchTests: on => { current = on ? 'waiting' : 'off'; return Promise.resolve({}); },
  };
}
