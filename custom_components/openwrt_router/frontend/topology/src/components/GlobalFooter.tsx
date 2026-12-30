import React, { useId, useMemo, useState } from 'react';
import { TopologyData, Client } from '../types';
import { useProblems } from '../useAlerts';
import { countLabel, formatBitRate, formatBytes } from '../utils/format';
import { TermLabel } from '../glossary/Glossary';

interface Props {
  data: TopologyData;
  onHighlightClient: (clientId: string) => void;
}

function formatClock(iso: string | undefined): string | undefined {
  if (!iso) return undefined;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return undefined;
  return d.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

/** Tooltip lines for a top-talker row: where the name comes from and who it is. */
function talkerTitle(c: Client, total: number): string {
  const maker = [c.manufacturer, c.haModel].filter(Boolean).join(' ');
  return [
    c.name,
    c.ip,
    c.randomMac ? `${c.mac} (Privat-MAC)` : c.mac,
    maker,
    `${formatBytes(total)} seit Verbindung`,
  ].filter(Boolean).join('\n');
}

function classifyClient(c: Client): 'wired' | 'wifi-5' | 'wifi-24' | 'wifi-other' {
  // Without a band it is only cabled when the router did not list it as a Wi-Fi client.
  if (!c.band) return c.isWifiClient === true ? 'wifi-other' : 'wired';
  if (c.band.includes('6 GHz') || c.band.includes('6GHz')) return 'wifi-5';
  if (c.band.includes('5')) return 'wifi-5';
  return 'wifi-24';
}

interface DonutProps {
  wired: number;
  wifi5: number;
  wifi24: number;
  wifiOther: number;
}

function DonutChart({ wired, wifi5, wifi24, wifiOther }: DonutProps) {
  const total = wired + wifi5 + wifi24 + wifiOther;
  if (total === 0) return <div className="footer-donut-empty">—</div>;

  const r = 28;
  const cx = 36;
  const cy = 36;
  const circ = 2 * Math.PI * r;

  const segments = [
    { value: wired,  color: 'var(--teal)', label: 'Kabel' },
    { value: wifi5,  color: 'var(--text-strong)', label: '5 GHz' },
    { value: wifi24, color: 'var(--acid)', label: '2.4 GHz' },
    // only when a router does not name the band
    ...(wifiOther > 0 ? [{ value: wifiOther, color: 'var(--text-secondary)', label: 'WLAN, Band unbekannt' }] : []),
  ];

  let offset = 0;
  const arcs = segments.map(s => {
    const frac = s.value / total;
    const dash = frac * circ;
    const arc = { ...s, dasharray: `${dash} ${circ}`, dashoffset: -offset };
    offset += dash;
    return arc;
  });

  return (
    <div className="footer-donut">
      <svg width={72} height={72} viewBox="0 0 72 72">
        <circle cx={cx} cy={cy} r={r} fill="none" style={{ stroke: 'rgba(var(--rgb-ink), 0.06)' }} strokeWidth={10} />
        {arcs.map(a => (
          <circle
            key={a.label}
            cx={cx} cy={cy} r={r}
            fill="none"
            style={{ stroke: a.color }}
            strokeWidth={10}
            strokeDasharray={a.dasharray}
            strokeDashoffset={a.dashoffset}
            strokeLinecap="butt"
            transform={`rotate(-90 ${cx} ${cy})`}
          />
        ))}
        <text x={cx} y={cy + 5} textAnchor="middle" fontSize={11} style={{ fill: 'var(--text-primary)' }} fontWeight="600">
          {total}
        </text>
      </svg>
      <div className="footer-donut__legend">
        {arcs.map(a => (
          <div key={a.label} className="footer-donut__item">
            <span className="footer-donut__dot" style={{ background: a.color }} />
            <span>{a.label}</span>
            <span className="footer-donut__count">{a.value}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

const FOOTER_KEY = 'openwrt-topology-footer';

function loadOpen(): boolean {
  try { return localStorage.getItem(FOOTER_KEY) === 'open'; } catch { return false; }
}

export function GlobalFooter({ data, onHighlightClient }: Props) {
  // Only a phone folds the footer (CSS); there it starts as one line.
  const [open, setOpen] = useState(loadOpen);
  const gridId = useId();
  const toggle = () => {
    setOpen(!open);
    try { localStorage.setItem(FOOTER_KEY, open ? 'closed' : 'open'); } catch { /* not remembered */ }
  };
  const { criticalCount: critCount, warningCount: warnCount } = useProblems(data);

  const hasIssues = critCount > 0 || warnCount > 0;
  // Both parts, so they add up to the number in the status bar.
  const statusText = [
    critCount > 0 ? `${critCount} kritisch` : '',
    warnCount > 0 ? countLabel(warnCount, 'Warnung', 'Warnungen') : '',
  ].filter(Boolean).join(', ') || 'Alles in Ordnung';
  const statusDot = critCount > 0 ? 'critical' : warnCount > 0 ? 'warning' : 'ok';

  const wan = data.gateway.wanTraffic;
  const downBps = wan?.downstream_bps;
  const upBps = wan?.upstream_bps;
  const sampledAt = formatClock(wan?.sampled_at);
  const trafficSub = downBps == null
    ? 'Noch keine Messung'
    : [wan?.interval_s ? `Ø ${wan.interval_s} s` : undefined, sampledAt ? `Stand ${sampledAt}` : undefined]
        .filter(Boolean).join(' · ');

  const topTalkers = useMemo(() => {
    return [...data.clients]
      .filter(c => (c.rxBytes ?? 0) + (c.txBytes ?? 0) > 0)
      .sort((a, b) => ((b.rxBytes ?? 0) + (b.txBytes ?? 0)) - ((a.rxBytes ?? 0) + (a.txBytes ?? 0)))
      .slice(0, 5);
  }, [data.clients]);

  const maxBytes = topTalkers.length > 0
    ? (topTalkers[0].rxBytes ?? 0) + (topTalkers[0].txBytes ?? 0)
    : 1;

  const clientTypes = useMemo(() => {
    let wired = 0, wifi5 = 0, wifi24 = 0, wifiOther = 0;
    for (const c of data.clients) {
      const t = classifyClient(c);
      if (t === 'wired') wired++;
      else if (t === 'wifi-5') wifi5++;
      else if (t === 'wifi-24') wifi24++;
      else wifiOther++;
    }
    return { wired, wifi5, wifi24, wifiOther };
  }, [data.clients]);

  const tsLabel = data.timestamp
    ? new Date(data.timestamp).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
    : '—';

  return (
    <div className={`global-footer${open ? ' open' : ''}`}>
      <button type="button" className="global-footer__toggle" aria-expanded={open} aria-controls={gridId} onClick={toggle}>
        <span className={`footer-status__dot footer-status__dot--${statusDot}`} />
        <span className={`footer-status__text ${hasIssues ? 'footer-status__text--warn' : ''}`}>{statusText}</span>
        <span className="global-footer__rates">
          <span className="footer-traffic__down">↓ {formatBitRate(downBps)}</span>
          <span className="footer-traffic__up">↑ {formatBitRate(upBps)}</span>
        </span>
        <span aria-hidden="true">{open ? '▾' : '▴'}</span>
      </button>
      <div className="global-footer__grid" id={gridId}>
        {/* Sektion 1: Netzwerk Status */}
        <div className="footer-section footer-section--status">
          <div className="footer-section__title">NETZWERK STATUS</div>
          <div className="footer-status">
            <span className={`footer-status__dot footer-status__dot--${statusDot}`} />
            <span className={`footer-status__text ${hasIssues ? 'footer-status__text--warn' : ''}`}>
              {statusText}
            </span>
          </div>
          <div className="footer-status__sub">
            Letzte Akt. {tsLabel}
          </div>
          <div className="footer-status__sub">
            Alle Systeme {hasIssues ? 'mit Meldungen' : 'laufen normal'}
          </div>
        </div>

        {/* Sektion 2: WAN-Traffic (Mittel zwischen zwei Router-Abfragen) */}
        <div className="footer-section footer-section--traffic">
          <div
            className="footer-section__title"
            title="WAN-Durchsatz des Gateways, gemittelt zwischen zwei Abfragen des Routers"
          >
            <TermLabel text="WAN-TRAFFIC" />
          </div>
          <div className="footer-traffic__values">
            <span className="footer-traffic__down">↓ {formatBitRate(downBps)}</span>
            <span className="footer-traffic__up">↑ {formatBitRate(upBps)}</span>
          </div>
          <div className="footer-status__sub">{trafficSub}</div>
        </div>

        {/* Sektion 3: Top Talker */}
        <div className="footer-section footer-section--talkers">
          <div
            className="footer-section__title"
            title="Byte-Zähler des WLAN-Treibers seit der letzten Anmeldung am Access Point"
          >
            <TermLabel text="TOP TALKER (SEIT VERBINDUNG)" />
          </div>
          {topTalkers.length === 0 ? (
            <div className="footer-talkers__empty">Keine Traffic-Daten</div>
          ) : (
            <ol className="footer-talkers__list">
              {topTalkers.map((c, i) => {
                const total = (c.rxBytes ?? 0) + (c.txBytes ?? 0);
                const pct = Math.round((total / maxBytes) * 100);
                return (
                  <li key={c.id}>
                    <button
                      type="button"
                      className="footer-talkers__item"
                      title={talkerTitle(c, total)}
                      onClick={() => onHighlightClient(c.id)}
                    >
                      <span className="footer-talkers__rank">{i + 1}.</span>
                      <span className="footer-talkers__name">{c.name}</span>
                      <span className="footer-talkers__bar-wrap">
                        <span className="footer-talkers__bar" style={{ width: `${pct}%` }} />
                      </span>
                      <span className="footer-talkers__bytes">{formatBytes(total)}</span>
                    </button>
                  </li>
                );
              })}
            </ol>
          )}
        </div>

        {/* Sektion 4: Clients nach Typ */}
        <div className="footer-section footer-section--clients-wrap">
          <div className="footer-section__title"><TermLabel text="CLIENTS NACH TYP" /></div>
          <div className="footer-clients-body">
            <DonutChart
              wired={clientTypes.wired}
              wifi5={clientTypes.wifi5}
              wifi24={clientTypes.wifi24}
              wifiOther={clientTypes.wifiOther}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
