/** DEV ONLY — an invented log for `npm run dev`; dropped from the production build. */
import type { InternetReport } from './ilTypes';

export function mockInternetLog(days: number): Promise<InternetReport> {
  const now = Math.floor(Date.now() / 1000);
  const since = now - 45 * 86_400;
  const from = Math.max(since, now - days * 86_400);
  const at = (d: number, h: number) => now - d * 86_400 + h * 3600;
  const base = { ongoing: false, start_unknown: false, end_unknown: false };
  const outages = [
    { ...base, start: at(38, 2), end: at(38, 2) + 9200, offline_s: 9200, cause: 'wan' as const },
    { ...base, start: at(21, 5), end: at(21, 5) + 125, offline_s: 125, cause: 'no_answer' as const },
    { ...base, start: at(16, 1), end: at(16, 1) + 60, offline_s: 60, cause: 'wan' as const },
    { ...base, start: at(12, 3), end: at(12, 3) + 1900, offline_s: 1900, cause: 'wan' as const, end_unknown: true },
    { ...base, start: at(5, 4), end: at(5, 4) + 480, offline_s: 480, cause: 'no_answer' as const },
    { ...base, start: at(3, 4), end: at(3, 4) + 40, offline_s: 40, cause: 'wan' as const },
    { ...base, start: at(1, 7), end: at(1, 7) + 3700, offline_s: 3700, cause: 'wan' as const },
  ].filter(o => o.start >= from);
  const others = [
    { start: at(12, 3) + 1900, end: at(12, 3) + 5500, state: 'unmeasured' as const, code: 'ha_off' },
    { start: at(9, 2), end: at(9, 2) + 240, state: 'router' as const, code: 'restart' },
    { start: at(2, 2), end: at(2, 2) + 130, state: 'unmeasured' as const, code: 'ha_off' },
  ].filter(o => o.start >= from);
  const sum = (state: string) => others.filter(o => o.state === state).reduce((s, o) => s + o.end - o.start, 0);
  const offline_s = outages.reduce((s, o) => s + o.offline_s, 0);
  const online_s = now - from - offline_s - sum('router') - sum('unmeasured');
  const list = Array.from({ length: Math.min(days, 45) }, (_, i) => ({
    day: new Date((now - i * 86_400) * 1000).toISOString().slice(0, 10),
    avg_ms: 14 + (i % 5), min_ms: 9, max_ms: 40 + 7 * (i % 9), tests: 1440, missed: i % 6 === 0 ? 9 : 0,
  })).reverse();
  const response = {
    avg_ms: 16, tests: 1440 * list.length, missed: list.reduce((s, d) => s + d.missed, 0), days: list,
  };
  return Promise.resolve({
    response,
    recording_since: since, from, until: now, now: 'online', online_s, offline_s,
    router_s: sum('router'), unmeasured_s: sum('unmeasured'),
    availability_pct: Math.floor((online_s / (online_s + offline_s)) * 10_000) / 100,
    outage_count: outages.length, longest_s: Math.max(0, ...outages.map(o => o.offline_s)), outages, others,
  });
}
