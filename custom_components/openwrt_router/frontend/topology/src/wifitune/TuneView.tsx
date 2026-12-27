/**
 * TuneView — Enterprise tab "WLAN-Abstimmung" (view "Experte"): the same
 * answer as the card in "Einfach", with every step, its reasons, the order
 * of the automatic run and the neighbour networks per channel. The only
 * button that reaches a router starts a neighbour scan, after a warning.
 */

import React, { useState } from 'react';
import configCSS from '../enterprise/config/config.css?inline';
import wifiCSS from '../enterprise/wifi/wifi.css?inline';
import { Notice } from '../enterprise/config/configUi';
import { Fact, SectionBox, ToneBadge } from '../enterprise/wifi/wifiUi';
import type { Advice, NeighbourChannel, StepClass, TuneApi, TuneData, TuneStep } from './tuneModel';
import {
  AREA_EMPTY, AREA_TITLE, CLASS_HINT, CLASS_LABEL, HEARD_LABEL, adviceText, measuredLine, LOCKED_TEXT, RF_OFF_TEXT, SCAN_WARNING, ageText, bandName, plural, reasonLong, reasonShort, scanOutcome,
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
        {s.reasons.map(r => <ToneBadge key={r} tone={CLASS_TONE[s.class]}>{reasonShort(r)}</ToneBadge>)}
      </div>
      {s.reasons.map(r => <div key={r} className="cfg-hint">{reasonLong(r)}</div>)}
      {s.conflicts_before !== null && s.conflicts_after !== null && (
        <Fact name="Überschneidungen im Band">{s.conflicts_before} → {s.conflicts_after}</Fact>
      )}
      {s.neighbours_now !== null && s.neighbours_target !== null && (
        <Fact name="Belegung durch Nachbarn">{s.neighbours_now} → {s.neighbours_target} Punkte</Fact>
      )}
      <Fact name="Rückweg">zurück auf Kanal {s.rollback_channel}</Fact>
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

function Neighbours({ data, busy, onScan }: { data: TuneData; busy: boolean; onScan: () => void }) {
  const [ask, setAsk] = useState(false);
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
        <button type="button" className="diag-btn cfg-btn" onClick={() => setAsk(true)}>Nachbar-WLANs suchen …</button>
      )}
      {data.can_scan && !running && ask && (
        <div className="cfg-notice cfg-notice--warn" role="alertdialog" aria-label="Suche bestätigen">
          <span>{SCAN_WARNING}</span>
          <span className="tune-actions">
            <button type="button" className="diag-btn cfg-btn" onClick={() => { setAsk(false); onScan(); }}>Jetzt suchen</button>
            <button type="button" className="diag-btn cfg-btn" onClick={() => setAsk(false)}>Abbrechen</button>
          </span>
        </div>
      )}
      {!data.can_scan && <div className="cfg-hint">Die Suche kann nur ein Administrator starten.</div>}
    </SectionBox>
  );
}

export function TuneView({ api, initial = null }: { api: TuneApi; initial?: TuneData | null }) {
  const { data, error, busy, reload, scan } = useTune(api, initial);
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
      {error && <Notice tone="warn">{error}</Notice>}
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
          <SectionBox title="Automatik" hint="Der automatische Lauf macht höchstens einen Schritt, prüft danach, ob das Funkmodul auf dem neuen Kanal wieder da ist, und stellt sonst den alten Kanal zurück.">
            <Notice tone="info"><strong>Gesperrt.</strong> {LOCKED_TEXT} Der Lauf ist bisher nur mit simulierten Routern geprüft.</Notice>
            <Fact name="Schreibweg freigegeben">{data.automation.released ? 'ja' : 'nein'}</Fact>
            <Fact name="Anbindung an echte Router">{data.automation.writer ? 'vorhanden' : 'in dieser Version nicht enthalten'}</Fact>
          </SectionBox>
          <Steps data={data} cls="auto" />
          <Steps data={data} cls="admin" />
          <Steps data={data} cls="never" />
          <Measured data={data} />
          <AdviceArea data={data} area="width" />
          <AdviceArea data={data} area="power" />
          <AdviceArea data={data} area="roaming" />
          <Neighbours data={data} busy={busy} onScan={() => void scan()} />
        </div>
      )}
    </div>
  );
}
