/**
 * NewDevicesCard — "Neues Gerät klopft an": devices nobody has seen before,
 * and three answers: allow, guest Wi-Fi, block. The same card in "Einfach"
 * and as an Enterprise tab. It says plainly what a router cannot do: move a
 * device to another Wi-Fi, or keep out someone who knows the password.
 */

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useFreshLoad } from '../brand/useLatestRead';
import { useSecondTap } from '../brand/useSecondTap';
import { GuestWifiCard } from '../simple/GuestWifiCard';
import type { GuestApi } from '../simple/guestApi';
import { LIMITS } from '../records/recordModel';
import { errorCode, newErrorText, type DecideMore, type Decision, type NewApi, type NewDevice, type NewDevices, type NewSettings } from './newApi';
import { blockLabel, decidedDevices, deviceName, newHead, openDevices, placeText, stateText, whenText, type NewFocus, type Step } from './newModel';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;

type Decide = (id: string, decision: Decision, more?: DecideMore) => void;

function Facts({ d }: { d: NewDevice }) {
  const rows: Array<[string, string]> = [
    ['Hersteller', d.private ? 'Verborgen, weil das Gerät eine private Adresse nutzt' : d.vendor ?? 'Unbekannt'],
    ['WLAN', d.link === 'cable' ? '—' : d.ssid ?? '—'],
    ['IP-Adresse', d.ip ?? '—'],
    ['MAC-Adresse', d.mac],
    ['Zuletzt gesehen', whenText(d.last)],
  ];
  return (
    <details className="simple-help new-facts">
      <summary>Einzelheiten</summary>
      <dl className="simple-facts">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
    </details>
  );
}

export function AllowStep({ d, busy, decide, onCancel }: { d: NewDevice; busy: boolean; decide: Decide; onCancel: () => void }) {
  const [name, setName] = useState('');
  return (
    <form className="new-step" onSubmit={e => { e.preventDefault(); decide(d.id, 'allow', name.trim() ? { name: name.trim() } : {}); }}>
      <label>
        Wie soll es heißen? Du kannst das Feld auch leer lassen.
        <input type="text" value={name} maxLength={LIMITS.name} placeholder={d.name ?? 'zum Beispiel Handy von Anna'} disabled={busy} onChange={e => setName(e.target.value)} />
      </label>
      <div className="new-buttons">
        <button type="submit" className="simple-link btn-go" disabled={busy}>Erlauben</button>
        <button type="button" className="simple-link" disabled={busy} onClick={onCancel}>Abbrechen</button>
      </div>
    </form>
  );
}

export function GuestStep({ d, busy, guest, decide, onCancel }: { d: NewDevice; busy: boolean; guest?: GuestApi; decide: Decide; onCancel: () => void }) {
  return (
    <div className="new-step">
      <p>Umziehen muss das Gerät selbst, das kann kein Router. So geht es:</p>
      <ol>
        <li>Zeige deinem Gast den QR-Code des Gäste-WLANs. Der Gast scannt ihn mit dem Handy.</li>
        <li>Der Gast löscht dein normales WLAN aus dem Handy („Dieses Netzwerk ignorieren“ oder „Entfernen“).</li>
      </ol>
      {guest && <div className="new-guest"><GuestWifiCard api={guest} /></div>}
      <p className="simple-note">Dein Gast kennt das Passwort des normalen WLANs weiter. Sicher ausgeschlossen ist er erst, wenn du es änderst.</p>
      <div className="new-buttons">
        <button type="button" className="simple-link btn-go" disabled={busy} onClick={() => decide(d.id, 'guest')}>Als Gast merken</button>
        <button type="button" className="simple-link" disabled={busy} onClick={onCancel}>Abbrechen</button>
      </div>
    </div>
  );
}

export function BlockStep({ d, busy, canBlock, askMine, decide, onCancel }: {
  d: NewDevice; busy: boolean; canBlock: boolean; askMine: boolean; decide: Decide; onCancel: () => void;
}) {
  const [sure, setSure] = useState(false);
  return (
    <div className="new-step">
      {canBlock ? (
        <>
          <p>„{deviceName(d)}“ hat dann kein Internet mehr. Du kannst das jederzeit zurücknehmen.</p>
          <p className="simple-note">Im Heimnetz bleibt das Gerät, zum Beispiel sieht es weiter deinen Drucker. Ist Home Assistant länger als 30 Minuten aus, endet die Sperre von selbst.</p>
        </>
      ) : (
        <>
          <p>Das Gerät wird nur als nicht erlaubt vermerkt, und du bekommst Bescheid, wenn es wiederkommt. Gesperrt wird nichts: Es bleibt verbunden und hat weiter Internet.</p>
          <p className="simple-note">Das Internet sperren geht hier noch nicht.</p>
        </>
      )}
      <p className="simple-note">
        {d.link === 'cable'
          ? 'Ganz aussperren: Ziehe das Netzwerkkabel ab.'
          : 'Ganz aussperren: Ändere das WLAN-Passwort. Danach kommt nur noch hinein, wem du das neue gibst.'}
      </p>
      {askMine && (
        <label className="new-check">
          <input type="checkbox" checked={sure} disabled={busy} onChange={e => setSure(e.target.checked)} />
          Es ist nicht das Gerät, das ich gerade benutze
        </label>
      )}
      <div className="new-buttons">
        <button type="button" className="simple-link btn-danger" disabled={busy || (askMine && !sure)} onClick={() => decide(d.id, 'block', sure ? { not_mine: true } : {})}>
          {canBlock ? 'Internet sperren' : 'Nur vermerken'}
        </button>
        <button type="button" className="simple-link" disabled={busy} onClick={onCancel}>Abbrechen</button>
      </div>
    </div>
  );
}

interface RowProps {
  d: NewDevice;
  data: NewDevices;
  busy: boolean;
  guest?: GuestApi;
  step: Step | null;
  askMine: boolean;
  onStep: (step: Step | null) => void;
  decide: Decide;
}

export function OpenRow({ d, data, busy, guest, step, askMine, onStep, decide }: RowProps) {
  const cancel = () => onStep(null);
  // The row gives way to the step under the pointer: the second click of a
  // double click, or a second quick tap, must not answer a question nobody has read yet.
  const secondTap = useSecondTap();
  const once = (e: React.MouseEvent) => { if (e.detail > 1) { e.preventDefault(); e.stopPropagation(); } else secondTap(e); };
  return (
    <li className="new-row" data-device={d.id} onClickCapture={once}>
      <div className="new-row__name">{deviceName(d)}</div>
      <div className="simple-device__sub">{placeText(d)} · seit {whenText(d.first)}{!d.here && ' · gerade nicht verbunden'}</div>
      {d.own && <div className="new-hint">Das ist das Gerät, das du gerade benutzt.</div>}
      {d.like_blocked && <div className="new-hint new-hint--warn">Es heißt wie ein Gerät, das du nicht erlaubt hast.</div>}
      {step === null && d.guess && (
        <>
          <div className="new-hint">Der Name passt zu „{d.guess}“. Das ist eine Vermutung: Viele Handys wechseln ab und zu ihre Adresse, ein fremdes Gerät kann aber denselben Namen tragen. Deshalb kam keine Nachricht.</div>
          <div className="new-buttons">
            <button type="button" className="simple-link btn-go" disabled={busy} onClick={() => decide(d.id, 'allow', { same: true })}>Ja, das ist es</button>
          </div>
        </>
      )}
      {step === null && (
        <div className="new-buttons">
          <button type="button" className={!d.guess ? 'simple-link btn-go' : 'simple-link'} disabled={busy} onClick={() => onStep('allow')}>{d.guess ? 'Anderes Gerät, erlauben' : 'Erlauben'}</button>
          {d.link !== 'cable' && <button type="button" className="simple-link" disabled={busy} onClick={() => onStep('guest')}>Gäste-WLAN</button>}
          {!d.own && <button type="button" className="simple-link" disabled={busy} onClick={() => onStep('block')}>{blockLabel(data.can_block)}</button>}
        </div>
      )}
      {step === 'allow' && <AllowStep d={d} busy={busy} decide={decide} onCancel={cancel} />}
      {step === 'guest' && <GuestStep d={d} busy={busy} guest={guest} decide={decide} onCancel={cancel} />}
      {step === 'block' && !d.own && <BlockStep d={d} busy={busy} canBlock={data.can_block} askMine={askMine} decide={decide} onCancel={cancel} />}
      <Facts d={d} />
    </li>
  );
}

export function SettingsForm({ data, busy, onSave, onCancel }: { data: NewDevices; busy: boolean; onSave: (s: NewSettings) => void; onCancel: () => void }) {
  const [phones, setPhones] = useState(() => data.phones.filter(p => p.chosen || (!data.enabled && data.phones.length === 1)).map(p => p.id));
  const [strict, setStrict] = useState(data.strict);
  return (
    <form className="new-step" onSubmit={e => { e.preventDefault(); onSave({ enabled: true, strict, phones }); }}>
      <fieldset disabled={busy}>
        <legend>Welche Handys sollen gefragt werden?</legend>
        {data.phones.map(p => (
          <label key={p.id} className="new-check">
            <input type="checkbox" checked={phones.includes(p.id)} onChange={e => setPhones(old => (e.target.checked ? [...old, p.id] : old.filter(x => x !== p.id)))} />
            {p.name}
          </label>
        ))}
        {data.phones.length === 0 && <p>Kein Handy gefunden. Installiere die App „Home Assistant“ auf deinem Handy, melde dich dort als Administrator an und erlaube Mitteilungen.</p>}
        <p className="simple-note">
          {phones.length === 0 ? 'Ohne Handy erscheint die Frage in Home Assistant unter „Benachrichtigungen“.' : 'Die Nachricht enthält den Namen des Geräts und des Routers. Sie geht über den Nachrichtendienst der App.'}
        </p>
      </fieldset>
      <details className="simple-help">
        <summary>Für Experten</summary>
        <label className="new-check">
          <input type="checkbox" checked={strict} disabled={busy} onChange={e => setStrict(e.target.checked)} />
          Auch fragen, wenn ein bekanntes Handy wahrscheinlich nur seine Adresse gewechselt hat
        </label>
      </details>
      <div className="new-buttons">
        <button type="submit" className="simple-link btn-go" disabled={busy}>{data.enabled ? 'Speichern' : 'Einschalten'}</button>
        <button type="button" className="simple-link" disabled={busy} onClick={onCancel}>Abbrechen</button>
      </div>
    </form>
  );
}

export function NewDevicesCard({ api, guest, refreshKey, focus = null, initial = null }: {
  api: NewApi;
  guest?: GuestApi;
  refreshKey?: string;
  /** A message was tapped: this device, this answer. */
  focus?: NewFocus | null;
  initial?: NewDevices | null;
}) {
  const [data, setData] = useState<NewDevices | null>(initial);
  const [step, setStep] = useState<{ id: string; step: Step } | null>(null);
  const [edit, setEdit] = useState(false);
  const [busy, setBusy] = useState(false);
  const [askMine, setAskMine] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const alive = useRef(true);
  const working = useRef(false);
  const card = useRef<HTMLElement>(null);
  const loaded = data !== null;

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);
  // Without an answer (or without rights) there is simply no card.
  // One request at a time, the newest answer stays; a tap outdates an open one (brand/latestRead.ts).
  const load = useMemo(() => () => api.load(), [api]);
  const hold = useFreshLoad(load, refreshKey ?? '', d => { if (alive.current) setData(d); });
  useEffect(() => {
    if (!loaded || !focus) return;
    if (focus.step) setStep({ id: focus.id, step: focus.step });
    // The cards above still load and push this one down: look for the place afterwards.
    const timer = setTimeout(() => {
      const row = [...(card.current?.querySelectorAll<HTMLElement>('[data-device]') ?? [])].find(el => el.dataset.device === focus.id);
      (row ?? card.current)?.scrollIntoView({ block: 'start' });
    }, 600);
    return () => clearTimeout(timer);
  }, [focus, loaded]);

  const run = useCallback(async <T,>(work: () => Promise<T>, done: (result: T) => void) => {
    if (working.current) return;
    working.current = true;
    const release = hold();
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      const result = await work();
      if (alive.current) done(result);
    } catch (err) {
      if (!alive.current) return;
      setError(newErrorText(err));
      if (errorCode(err) === 'confirm_required') setAskMine(true);
    } finally {
      working.current = false;
      release();
      if (alive.current) setBusy(false);
    }
  }, [hold]);

  const accept = (next: NewDevices) => { setData(next); setStep(null); setEdit(false); };
  const decide: Decide = (id, decision, more) => void run(() => api.decide(id, decision, more), accept);

  if (!data) return null;
  const head = newHead(data);
  const open = openDevices(data);
  const decided = decidedDevices(data);
  // Back from a message on the phone whose device was decided meanwhile.
  const gone = focus && focus.id !== 'list' && !data.devices.some(d => d.id === focus.id);
  return (
    <section className="simple-card new-devices" ref={card}>
      <h2 className="view-title">Neue Geräte</h2>
      {head && (
        <div className={`new-head simple-tone--${head.tone}`}>
          <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
          <div>
            <div className="simple-problem__title">{head.title}</div>
            <div className="simple-problem__names">{head.sub}</div>
          </div>
        </div>
      )}
      {!data.enabled && <div className="simple-note">Meldet sich ein unbekanntes Gerät in deinem Netz, fragt dich dein Handy: Erlauben, Gäste-WLAN oder {blockLabel(data.can_block)}? Ab Werk ist das aus.</div>}
      {gone && <div className="simple-note" role="status">Das Gerät aus der Nachricht steht nicht mehr in der Liste.</div>}
      {error && <div className="guest-error" role="alert">{error}</div>}
      {note && <div className="simple-note" role="status">{note}</div>}
      {busy && <div className="simple-note" role="status">Einen Moment …</div>}
      {open.length > 0 && (
        <ul className="simple-list">
          {open.map(d => (
            <OpenRow key={d.id} d={d} data={data} busy={busy} guest={guest} askMine={askMine} decide={decide}
              step={step?.id === d.id ? step.step : null}
              onStep={next => { setError(null); setStep(next && { id: d.id, step: next }); }} />
          ))}
        </ul>
      )}
      {decided.length > 0 && (
        <details className="simple-help" open={decided.some(d => d.id === focus?.id) || undefined}>
          <summary>Schon entschieden ({decided.length})</summary>
          <ul className="simple-list">
            {decided.map(d => (
              <li key={d.id} className="new-row" data-device={d.id}>
                <div className="new-row__name">{deviceName(d)}</div>
                <div className="simple-device__sub">{stateText(d)}{d.decided !== null && ` · ${whenText(d.decided)}`}</div>
                <div className="new-buttons">
                  <button type="button" className="simple-link" disabled={busy} onClick={() => decide(d.id, 'open')}>Zurücknehmen</button>
                  {d.state === 'blocked' && d.internet_off === false && data.can_block && !d.own && (
                    <button type="button" className="simple-link" disabled={busy} onClick={() => decide(d.id, 'block', askMine ? { not_mine: true } : {})}>Internet sperren</button>
                  )}
                </div>
                <Facts d={d} />
              </li>
            ))}
          </ul>
        </details>
      )}
      {!edit && (
        <div className="new-buttons">
          <button type="button" className={!data.enabled ? 'simple-link btn-go' : 'simple-link'} disabled={busy} onClick={() => { setError(null); setEdit(true); }}>{data.enabled ? 'Handys wählen' : 'Einrichten'}</button>
          {data.enabled && data.phones.some(p => p.chosen) && (
            <button type="button" className="simple-link" disabled={busy} onClick={() => void run(() => api.test(), r => setNote(r.sent > 0 ? 'Testnachricht gesendet. Kommt sie nicht an, prüfe am Handy, ob Mitteilungen erlaubt sind.' : 'Kein Handy hat die Testnachricht angenommen.'))}>Testnachricht senden</button>
          )}
          {data.enabled && (
            <button type="button" className="simple-link" disabled={busy} onClick={() => void run(() => api.save({ enabled: false, strict: data.strict, phones: data.phones.filter(p => p.chosen).map(p => p.id) }), accept)}>Ausschalten</button>
          )}
        </div>
      )}
      {edit && <SettingsForm data={data} busy={busy} onSave={s => void run(() => api.save(s), accept)} onCancel={() => { setError(null); setEdit(false); }} />}
      <details className="simple-help">
        <summary>Gut zu wissen</summary>
        <p>Geräte, die beim Einschalten schon da sind, gelten als bekannt. In den ersten 10 Minuten lernt Home Assistant noch, dann beginnt das Fragen. Geräte im Gäste-WLAN werden nicht gemeldet.</p>
        <p>Handys nutzen oft eine private Adresse und wechseln sie manchmal. Trägt ein neues Gerät denselben eigenen Namen wie ein bekanntes, das gerade weg ist, kommt keine Nachricht, es steht nur hier. Heißt es bloß „iPhone“ oder gar nicht, wirst du höchstens einmal am Tag gefragt.</p>
        <p>Ein neues Gerät ist nicht gleich ein Einbruch: Oft ist es das neue Handy, der neue Fernseher oder Besuch.</p>
      </details>
    </section>
  );
}
