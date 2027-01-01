/**
 * TuneView — Enterprise tab "WLAN-Abstimmung" (view "Experte"): the same
 * answer as the card in "Einfach", with every step, its reasons, the order
 * of the automatic run and the neighbour networks per channel. The only
 * button that reaches a router starts a neighbour scan, after a warning.
 */

import React, { useEffect, useRef, useState } from 'react';
import configCSS from '../enterprise/config/config.css?inline';
import wifiCSS from '../enterprise/wifi/wifi.css?inline';
import { Notice } from '../enterprise/config/configUi';
import { Fact, SectionBox, ToneBadge } from '../enterprise/wifi/wifiUi';
import type { Advice, NeighbourChannel, RoamNetwork, RoamState, StepClass, TuneApi, TuneData, TuneStep } from './tuneModel';
import {
  AREA_EMPTY, AREA_TITLE, CLASS_HINT, CLASS_LABEL, HEARD_LABEL, adviceText, autoResult, autoState, autoText, AUTO_ON_WARNING, AUTO_WIDTH_WARNING, journalText, WIDTH_STEP_HINT, measuredLine, RF_OFF_TEXT, SCAN_WARNING, ageText, bandName, plural, reasonLong, reasonShort, roamCheckText, roamNetworkTitle, ROAM_OFF_TEXT, ROAM_STATE_LABEL, scanOutcome,
  stepText, tuneHeadline,
} from './tuneModel';
import { useTune } from './useTune';

const CLASS_TONE = { auto: 'ok', admin: 'warn', never: 'muted' } as const;
const HEAD_TONE = { ok: 'ok', warn: 'warn', bad: 'critical', unknown: 'muted' } as const;

function StepRow({ s }: { s: TuneStep }) {
  return (
    <li className="wifi-card">
      <div className="wifi-card__head">
        <span className="wifi-card__title">{s.order !== null && `${s.order}. `}{stepText(s)}</span>
        <ToneBadge tone="muted">{s.radio} · {s.width_mhz} MHz</ToneBadge>
        {s.source === 'neighbours' && <ToneBadge tone="info">wegen Nachbar-WLANs</ToneBadge>}
        {s.kind === 'width' && <ToneBadge tone="info">schmalerer Kanal</ToneBadge>}
        {s.reasons.map(r => <ToneBadge key={r} tone={CLASS_TONE[s.class]}>{reasonShort(r)}</ToneBadge>)}
      </div>
      {s.reasons.map(r => <div key={r} className="cfg-hint">{reasonLong(r)}</div>)}
      {s.conflicts_before !== null && s.conflicts_after !== null && (
        <Fact name="Überschneidungen im Band">{s.conflicts_before} → {s.conflicts_after}</Fact>
      )}
      {s.neighbours_now !== null && s.neighbours_target !== null && (
        <Fact name="Belegung durch Nachbarn">{s.neighbours_now} → {s.neighbours_target} Punkte</Fact>
      )}
      {s.kind === 'width' && <div className="cfg-hint">{WIDTH_STEP_HINT}</div>}
      {s.kind === 'width'
        ? <Fact name="Rückweg">zurück auf {s.rollback_width ?? s.width_now} MHz</Fact>
        : <Fact name="Rückweg">zurück auf Kanal {s.rollback_channel}</Fact>}
    </li>
  );
}

function Steps({ data, cls }: { data: TuneData; cls: StepClass }) {
  const steps = data.steps.filter(s => s.class === cls);
  return (
    <SectionBox title={`${CLASS_LABEL[cls]} (${steps.length})`} hint={CLASS_HINT[cls]}>
      {steps.length === 0
        ? <span className="wifi-unknown">Keine Änderung in dieser Gruppe.</span>
        : <ul className="wifi-cards">{steps.map(s => <StepRow key={`${s.router} ${s.radio} ${s.source}`} s={s} />)}</ul>}
    </SectionBox>
  );
}

const HEARD_TONE = { strong: 'warn', medium: 'warn', weak: 'ok', not_heard: 'ok', unknown: 'muted' } as const;

function Measured({ data }: { data: TuneData }) {
  const pairs = data.measured.pairs;
  return (
    <SectionBox
      title="Gemessene Überschneidungen"
      hint="Der Kanalplan rechnet nur mit Kanälen. Ob sich zwei Stationen auf einem Kanal wirklich stören, hängt davon ab, wie gut sie sich hören. Das zeigt die Suche nach Nachbar-WLANs, die auch die eigenen Stationen hört."
    >
      <div className="cfg-hint">{measuredLine(data)}</div>
      {pairs.length > 0 && (
        <ul className="wifi-rows">
          {pairs.map(p => (
            <li key={`${p.band} ${p.radios.join(' ')}`} className="wifi-row">
              <span className="wifi-row__title">{p.radios.join(' + ')} · {bandName(p.band)}</span>
              <ToneBadge tone={HEARD_TONE[p.heard]}>{HEARD_LABEL[p.heard]}{p.signal_dbm !== null && ` (${p.signal_dbm} dBm)`}</ToneBadge>
            </li>
          ))}
        </ul>
      )}
    </SectionBox>
  );
}

function AdviceItem({ a }: { a: Advice }) {
  const [title, text] = adviceText(a);
  return (
    <li className="wifi-card">
      <div className="wifi-card__head"><span className="wifi-card__title">{title}</span></div>
      <div className="cfg-hint">{text}</div>
      {a.moves && a.moves.length > 0
        ? (
          <ul className="wifi-rows">
            {a.moves.map(m => (
              <li key={`${m.router} ${m.radio}`} className="wifi-row">
                <span className="wifi-row__title">{m.router} {m.radio}</span>
                <span className="wifi-val">Kanal {m.channel_now} / {m.width_now} MHz → Kanal {m.channel} / {m.width_mhz} MHz</span>
                {m.dfs && <span className="wifi-muted">Radarkanal (DFS)</span>}
              </li>
            ))}
          </ul>
        )
        : a.radios && a.radios.length > 0 && <Fact name="Funkmodule">{a.radios.join(' · ')}</Fact>}
      {a.with && <Fact name={a.kind === 'usteer_partial' ? 'Antwortet' : 'Eingeschaltet'}>{a.with.join(' · ')}</Fact>}
      {a.without && <Fact name={a.kind === 'usteer_partial' ? 'Antwortet nicht' : 'Ausgeschaltet'}>{a.without.join(' · ')}</Fact>}
    </li>
  );
}

function AdviceArea({ data, area }: { data: TuneData; area: Advice['area'] }) {
  const items = data.advice.filter(a => a.area === area);
  return (
    <SectionBox title={AREA_TITLE[area]} hint="Hinweise für eine Fachperson. Nichts davon ändert die Integration, auch die Automatik nicht.">
      {items.length === 0
        ? <span className="wifi-unknown">{AREA_EMPTY[area]}</span>
        : <ul className="wifi-cards">{items.map((a, i) => <AdviceItem key={`${a.kind} ${a.band ?? ''} ${i}`} a={a} />)}</ul>}
    </SectionBox>
  );
}

const ROAM_TONE = { ok: 'ok', hint: 'warn', fault: 'critical', unknown: 'muted', off: 'muted' } as const;
const ROAM_SIGN: Record<RoamState, string> = { ok: '✓', hint: '!', fault: '✕', unknown: '?', off: '–' };

function RoamCard({ n }: { n: RoamNetwork }) {
  const open = n.checks.filter(c => c.state !== 'ok');
  const fine = n.checks.filter(c => c.state === 'ok');
  return (
    <li className="wifi-card">
      <div className="wifi-card__head">
        <span className="wifi-card__title">{roamNetworkTitle(n)}</span>
        <ToneBadge tone={ROAM_TONE[n.state]}>{ROAM_STATE_LABEL[n.state]}</ToneBadge>
      </div>
      <Fact name="Stationen">{n.senders} auf {n.routers.length} Routern: {n.routers.join(' · ')}</Fact>
      {n.unread.length > 0 && <Fact name="Einstellungen nicht lesbar">{n.unread.join(' · ')}</Fact>}
      {n.state === 'off' && <div className="cfg-hint">{ROAM_OFF_TEXT}</div>}
      {open.length > 0 && (
        <ul className="tune-roam">
          {open.map(c => {
            const [title, text] = roamCheckText(c);
            return (
              <li key={c.id} className={`tune-roam__item tune-roam__item--${c.state}`}>
                <span className="tune-roam__sign" aria-hidden="true">{ROAM_SIGN[c.state]}</span>
                <div>
                  <div className="tune-roam__title">{title}</div>
                  {text && <div className="cfg-hint">{text}</div>}
                  {c.routers.length > 0 && c.routers.length < n.routers.length && <div className="wifi-muted">Betrifft: {c.routers.join(' · ')}</div>}
                  {c.routers.length > 0 && c.routers.length === n.routers.length && <div className="wifi-muted">Betrifft alle Router dieses WLANs</div>}
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {fine.length > 0 && (
        <details className="tune-details">
          <summary>{fine.length === 1 ? '1 Regel geprüft und in Ordnung' : `${fine.length} Regeln geprüft und in Ordnung`}</summary>
          <ul className="tune-roam">
            {fine.map(c => (
              <li key={c.id} className="tune-roam__item tune-roam__item--ok">
                <span className="tune-roam__sign" aria-hidden="true">{ROAM_SIGN.ok}</span>
                <div className="tune-roam__title">{roamCheckText(c)[0]}</div>
              </li>
            ))}
          </ul>
        </details>
      )}
    </li>
  );
}

function RoamingCheck({ data }: { data: TuneData }) {
  const networks = data.roaming?.networks;
  if (!networks) return null;
  return (
    <SectionBox title="Roaming-Prüfung je WLAN" hint="Ob die Einstellungen für den Wechsel zwischen den Routern zusammenpassen (802.11r, k und v). Gelesen aus der WLAN-Konfiguration der normalen Abfrage. Die Integration ändert daran nichts.">
      {networks.length === 0
        ? <span className="wifi-unknown">Kein WLAN wird von zwei oder mehr Routern gesendet.</span>
        : <ul className="wifi-cards">{networks.map(n => <RoamCard key={n.number} n={n} />)}</ul>}
    </SectionBox>
  );
}

function Bars({ channels }: { channels: NeighbourChannel[] }) {
  const top = Math.max(1, ...channels.map(c => c.points));
  return (
    <ul className="tune-bars">
      {channels.map(c => (
        <li key={c.channel} className="tune-bar">
          <span className="tune-bar__name">Kanal {c.channel}</span>
          <span className="tune-bar__track" aria-hidden="true">
            <span className="tune-bar__fill" style={{ width: `${Math.round((c.points / top) * 100)}%` }} />
          </span>
          <span className="tune-bar__value">
            {plural(c.networks, 'WLAN', 'WLANs')}{c.strongest_dbm !== null && `, stärkstes ${c.strongest_dbm} dBm`}
          </span>
        </li>
      ))}
    </ul>
  );
}

/**
 * A question before a button reaches a router. The button that asks gets
 * `opener`; when the question goes away, the keyboard focus returns to it.
 */
function useAsk(): [boolean, (on: boolean) => void, React.RefObject<HTMLButtonElement>] {
  const [ask, setAsk] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  const asked = useRef(false);
  useEffect(() => {
    if (asked.current && !ask) opener.current?.focus();
    asked.current = ask;
  }, [ask]);
  return [ask, setAsk, opener];
}

/** The question itself: the focus starts on its last button ("Abbrechen"), Escape cancels. */
function AskBox({ label, onCancel, children }: { label: string; onCancel: () => void; children: React.ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const buttons = box.current?.querySelectorAll<HTMLButtonElement>('button');
    buttons?.[buttons.length - 1]?.focus();
  }, []);
  return (
    <div ref={box} className="cfg-notice cfg-notice--warn" role="alertdialog" aria-label={label}
      onKeyDown={e => { if (e.key === 'Escape') { e.stopPropagation(); onCancel(); } }}>
      {children}
    </div>
  );
}

function Neighbours({ data, busy, onScan }: { data: TuneData; busy: boolean; onScan: () => void }) {
  const [ask, setAsk, opener] = useAsk();
  const n = data.neighbours;
  const running = n.scan.running || busy;
  return (
    <SectionBox
      title="WLANs der Nachbarn"
      hint="Was die eigenen Router an fremden WLANs hören, je Kanal. Gezählt wird je Kanal der Router, der dort am meisten hört. Ohne Namen und ohne Adressen."
    >
      {!n.known && !running && <span className="wifi-unknown">Noch nicht gesucht. Ohne Suche plant die Abstimmung nur mit den eigenen Funkmodulen.</span>}
      {running && <Notice tone="info">Die Suche läuft, Router für Router. Das dauert einige Minuten.</Notice>}
      {n.bands.map(b => (
        <div key={b.band} className="tune-band">
          <div className="tune-band__title">{bandName(b.band)}</div>
          <Bars channels={b.channels} />
        </div>
      ))}
      {n.radios.some(r => r.scanned || r.failed) && (
        <ul className="wifi-rows">
          {n.radios.map(r => (
            <li key={`${r.router} ${r.radio}`} className="wifi-row">
              <span className="wifi-row__title">{r.router} {r.radio} · {bandName(r.band)} Kanal {r.channel}</span>
              {r.scanned
                ? <span className="wifi-val">{plural(r.networks ?? 0, 'fremdes WLAN', 'fremde WLANs')}, {r.on_own_channel ?? 0} Punkte auf dem eigenen Kanal · {ageText(r.age_s)}</span>
                : <span className="wifi-muted">{r.failed ? scanOutcome(r.failed) : 'nicht gesucht'}</span>}
            </li>
          ))}
        </ul>
      )}
      {n.scan.radios.length > 0 && !running && (
        <details className="tune-details">
          <summary>Ergebnis der letzten Suche je Funkmodul</summary>
          <ul className="wifi-rows">
            {n.scan.radios.map(r => (
              <li key={`${r.router} ${r.radio}`} className="wifi-row">
                <span className="wifi-row__title">{r.router} {r.radio} · {bandName(r.band)}</span>
                <span className="wifi-muted">{scanOutcome(r.outcome)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
      {data.can_scan && !running && !ask && (
        <button ref={opener} type="button" className="diag-btn diag-btn--primary cfg-btn" onClick={() => setAsk(true)}>Nachbar-WLANs suchen …</button>
      )}
      {data.can_scan && !running && ask && (
        <AskBox label="Suche bestätigen" onCancel={() => setAsk(false)}>
          <span>{SCAN_WARNING}</span>
          <span className="tune-actions">
            <button type="button" className="diag-btn diag-btn--primary cfg-btn" onClick={() => { setAsk(false); onScan(); }}>Jetzt suchen</button>
            <button type="button" className="diag-btn cfg-btn" onClick={() => setAsk(false)}>Abbrechen</button>
          </span>
        </AskBox>
      )}
      {!data.can_scan && <div className="cfg-hint">Die Suche kann nur ein Administrator starten.</div>}
    </SectionBox>
  );
}

const AUTO_TONE = { locked: 'muted', off: 'muted', on: 'ok', paused: 'warn', running: 'info' } as const;

function Automatic({ data, busy, onSwitch, onNarrow, onRun }: { data: TuneData; busy: boolean; onSwitch: (on: boolean) => void; onNarrow: (on: boolean) => void; onRun: () => void }) {
  const [ask, setAsk, opener] = useAsk();
  const a = data.automation;
  const tone = AUTO_TONE[a.state as keyof typeof AUTO_TONE] ?? 'muted';
  const runs = a.runs ?? [];
  const canSwitch = a.can_switch === true && a.released;
  return (
    <SectionBox title="Automatische Kanalwahl" hint="Ein Lauf macht höchstens einen Schritt der Gruppe „Sicher automatisch“, prüft danach, ob das Funkmodul auf dem neuen Kanal wieder da ist, und stellt sonst den alten Kanal zurück.">
      <div className="wifi-card__head">
        <ToneBadge tone={tone}>{autoState(a.state)}</ToneBadge>
      </div>
      <Notice tone={a.state === 'paused' ? 'warn' : 'info'}>{autoText(data)}</Notice>
      <Fact name="Nächtlicher Lauf">{a.state === 'on' ? `täglich um ${a.night ?? '03:30'} Uhr` : 'findet nicht statt'}</Fact>
      <Fact name="Sichere Schritte im Moment">{data.counts.auto}</Fact>
      <Fact name="Kanalbreite">{a.narrow === false ? 'bleibt, wie sie ist' : 'darf von 160 auf 80 MHz sinken'}</Fact>
      {runs.length > 0 && (
        <details className="tune-details">
          <summary>Letzte Läufe</summary>
          <ul className="wifi-rows">
            {runs.map(r => (
              <li key={`${r.at} ${r.result}`} className="wifi-row">
                <span className="wifi-row__title">{new Date(r.at * 1000).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' })}</span>
                <span className="wifi-val">
                  {autoResult(r.result)}
                  {r.journal.map(j => ` · ${journalText(j)}`).join('')}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
      {canSwitch && a.enabled !== true && !ask && (
        <button ref={opener} type="button" className="diag-btn diag-btn--primary cfg-btn" disabled={busy} onClick={() => setAsk(true)}>Automatische Kanalwahl einschalten …</button>
      )}
      {canSwitch && a.enabled !== true && ask && (
        <AskBox label="Einschalten bestätigen" onCancel={() => setAsk(false)}>
          <span>{AUTO_ON_WARNING}</span>
          {a.narrow !== false && <span>{AUTO_WIDTH_WARNING}</span>}
          <span className="tune-actions">
            <button type="button" className="diag-btn diag-btn--primary cfg-btn" onClick={() => { setAsk(false); onSwitch(true); }}>Einschalten</button>
            <button type="button" className="diag-btn cfg-btn" onClick={() => setAsk(false)}>Abbrechen</button>
          </span>
        </AskBox>
      )}
      {canSwitch && a.enabled === true && (
        <span className="tune-actions">
          {a.state === 'paused' && <button type="button" className="diag-btn diag-btn--primary cfg-btn" disabled={busy} onClick={() => onSwitch(true)}>Wieder einschalten</button>}
          {a.state === 'on' && data.counts.auto > 0 && <button type="button" className="diag-btn cfg-btn" disabled={busy} onClick={onRun}>Jetzt einen Schritt ausführen</button>}
          <button type="button" className="diag-btn cfg-btn" disabled={busy} onClick={() => onSwitch(false)}>Ausschalten</button>
        </span>
      )}
      {canSwitch && (
        <label className="tune-check">
          <input type="checkbox" checked={a.narrow !== false} disabled={busy} onChange={e => onNarrow(e.target.checked)} />
          <span>Die Automatik darf breite Kanäle schmaler machen (160 auf 80 MHz). Ohne Haken bleibt die Breite, und nur der Kanal wird gewählt. Schon verkleinerte Kanäle bleiben, wie sie sind.</span>
        </label>
      )}
      {a.can_switch !== true && <div className="cfg-hint">Ein- und ausschalten kann nur ein Administrator.</div>}
    </SectionBox>
  );
}

export function TuneView({ api, initial = null, below = null }: { api: TuneApi; initial?: TuneData | null; below?: React.ReactNode }) {
  const { data, error, busy, reload, scan, setAuto, setNarrow, runAuto } = useTune(api, initial);
  const head = data && tuneHeadline(data);
  return (
    <div className="cfg wifi tune-view">
      <style>{configCSS}</style>
      <style>{wifiCSS}</style>
      <div className="cfg-header">
        <span className="view-title">WLAN-Abstimmung</span>
        {head && <ToneBadge tone={HEAD_TONE[head.tone]}>{head.title}</ToneBadge>}
        <button type="button" className="diag-btn cfg-btn cfg-header__refresh" onClick={() => void reload()}>Aktualisieren</button>
      </div>
      <div className="cfg-hint">
        Alle Router werden als ein gemeinsames WLAN geplant. Aus dem Kanalplan wird eine Reihenfolge einzelner Schritte,
        nach denen es nie schlechter ist als vorher. Jeder Schritt hat eine Klasse und einen Rückweg.
      </div>
      {/* role="alert": a refused order is read out, not only shown */}
      {error && <div role="alert"><Notice tone="warn">{error}</Notice></div>}
      {data?.status === 'off' && <Notice tone="info">{RF_OFF_TEXT}</Notice>}
      {data && head && (
        <div className="cfg-stack">
          <SectionBox title="Stand" hint={head.text}>
            <div className="wifi-kpis">
              <div className="wifi-kpi">
                <span className="wifi-kpi__name">Überschneidungen heute</span>
                <span className="wifi-kpi__value">{data.conflicts}</span>
                <span className="wifi-kpi__sub">{data.routers === 1 ? '1 Router' : `${data.routers} Router`}, {plural(data.radios, 'Funkmodul', 'Funkmodule')}</span>
              </div>
              <div className="wifi-kpi">
                <span className="wifi-kpi__name">Nach dem automatischen Lauf</span>
                <span className="wifi-kpi__value">{data.after_auto}</span>
                <span className="wifi-kpi__sub">{plural(data.counts.auto, 'sicherer Schritt', 'sichere Schritte')}</span>
              </div>
              <div className="wifi-kpi">
                <span className="wifi-kpi__name">Nach allen Änderungen</span>
                <span className="wifi-kpi__value">{data.after_all}</span>
                <span className="wifi-kpi__sub">mehr geht bei heutigen Kanalbreiten nicht</span>
              </div>
            </div>
          </SectionBox>
          <Automatic data={data} busy={busy} onSwitch={on => void setAuto(on)} onNarrow={on => void setNarrow(on)} onRun={() => void runAuto()} />
          <Steps data={data} cls="auto" />
          <Steps data={data} cls="admin" />
          <Steps data={data} cls="never" />
          <Measured data={data} />
          <AdviceArea data={data} area="width" />
          <AdviceArea data={data} area="power" />
          <AdviceArea data={data} area="roaming" />
          <RoamingCheck data={data} />
          {below}
          <Neighbours data={data} busy={busy} onScan={() => void scan()} />
        </div>
      )}
    </div>
  );
}
