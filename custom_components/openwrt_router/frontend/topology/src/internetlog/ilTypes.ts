/** Answer of GET openwrt_topology/internet_log (internet_log.py, report()); times in epoch seconds. */

export type LogState = 'online' | 'offline' | 'router' | 'unmeasured';

export interface Outage {
  start: number;
  /** null while it lasts. */
  end: number | null;
  /** Measured outage time inside the asked period. */
  offline_s: number;
  cause: 'wan' | 'no_answer';
  ongoing: boolean;
  /** Nobody measured right before / after it: it may have been longer. */
  start_unknown: boolean;
  end_unknown: boolean;
}

export interface OtherSpan { start: number; end: number; state: 'router' | 'unmeasured'; code: string }

export interface ResponseDay {
  /** Local day of Home Assistant, YYYY-MM-DD. */
  day: string;
  avg_ms: number | null;
  min_ms: number | null;
  max_ms: number | null;
  tests: number;
  missed: number;
}

/** Response time of the tests; a missed one had no answer although the router answered. */
export interface ResponseReport { avg_ms: number | null; tests: number; missed: number; days: ResponseDay[] }

export interface InternetReport {
  /** Absent with an older backend. */
  response?: ResponseReport;
  recording_since: number | null;
  from: number;
  until: number;
  now: LogState;
  online_s: number;
  offline_s: number;
  router_s: number;
  unmeasured_s: number;
  availability_pct: number | null;
  outage_count: number;
  longest_s: number;
  outages: Outage[];
  others: OtherSpan[];
}

/** Loads the report of the last `days` days. */
export type LoadInternetLog = (days: number) => Promise<InternetReport>;
