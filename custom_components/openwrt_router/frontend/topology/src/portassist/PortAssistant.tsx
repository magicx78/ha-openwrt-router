/**
 * PortAssistant — make something at home reachable from the internet, one
 * question per page, for people who have never heard of ports: what, on which
 * device, for how long. The ports come with the choice. For risky services the
 * safe way comes first, and nothing is opened before the last "Ja".
 */

import React, { useEffect, useId, useRef, useState } from 'react';
import { FixedAddress } from '../dhcp/FixedAddress';
import { editErrorText, type CheckResult, type Draft, type EditApi, type EditInfo, type Protocol } from './assistApi';
import {
  devicesFor, findings, movedTo, outsideAddress, parsePorts, partsText, protocolName, stepsFor, timeText, TIMES, type Step,
} from './assistModel';
import { FIRST_TILES, servicesFor, type Service } from './services';

const SIGN = { ok: '✓', warn: '!', bad: '✕' } as const;
/** More devices than this get a search field. */
const SEARCH_FROM = 8;

export interface AssistantProps {
  api: EditApi;
  info: EditInfo;
  /** Something changed on the router: read the list again. */
  onChanged: () => void;
  onClose: () => void;
}

/** What to enter in the box of the provider, with the real numbers. */
export function UpstreamSteps({ draft, wanIp }: { draft: Draft; wanIp: string | null }) {
  return (
    <div className="assist-box">
      <h4>Noch ein Schritt: das Gerät davor</h4>
      <p>
        Vor deinem Router steht noch ein Gerät, zum Beispiel eine FRITZ!Box. Es muss die Anfragen durchlassen. Ist dort dein Router schon
        als „Exposed Host“ eingetragen, bist du fertig. Sonst so:
      </p>
      <ol className="assist-steps">
        <li>Öffne <strong>fritz.box</strong> und melde dich an.</li>
        <li>Gehe zu „Internet“ → „Freigaben“ → „Portfreigaben“ und drücke auf „Gerät für Freigaben hinzufügen“.</li>
        <li>Wähle als Gerät deinen OpenWrt-Router{wanIp && <> (<strong>{wanIp}</strong>)</>}.</li>
        <li>Drücke auf „Neue Freigabe“, wähle „Portfreigabe“ und als Anwendung „Andere Anwendung“.</li>
        <li>
          Trage ein und bestätige, für jede Zeile eine eigene Freigabe:
          <table className="assist-ports">
            <thead><tr><th scope="col">Protokoll</th><th scope="col">Port an Gerät</th><th scope="col">bis Port</th><th scope="col">Port extern gewünscht</th></tr></thead>
            <tbody>
              {draft.parts.flatMap(p => p.protocols.map(protocol => {
                const [from, to = from] = p.outside.split('-');
                return <tr key={`${protocol}-${p.outside}`}><td>{protocolName([protocol])}</td><td>{from}</td><td>{to}</td><td>{from}</td></tr>;
              }))}
            </tbody>
          </table>
        </li>
        <li>Speichere mit „OK“ und „Übernehmen“.</li>
      </ol>
      <p className="simple-note">Bei anderen Geräten heißen die Punkte ähnlich, oft „Portweiterleitung“. Je nach Version kann die Reihenfolge abweichen.</p>
    </div>
  );
}

/** Opens the VPN card of "Einfach" on the same page; false = it is not there. */
function showVpn(from: HTMLElement | null): boolean {
  const card = (from?.getRootNode() as ParentNode | undefined)?.querySelector<HTMLElement>('.simple-card.vpn');
  if (!card) return false;
  const head = card.closest('.simple-fold')?.querySelector<HTMLButtonElement>('.simple-fold__head[aria-expanded="false"]');
  head?.click();
  const add = card.querySelector<HTMLDetailsElement>('.vpn-devices');
  if (add) add.open = true;
  setTimeout(() => (add ?? card).scrollIntoView?.({ behavior: 'smooth', block: 'start' }), 60);
  return true;
}

/** Bring the top of a box into view. Not scrollIntoView: that also moves frames nobody can scroll back, and the header is gone. */
function showTop(box: HTMLElement) {
  let list = box.parentElement;
  while (list && !/auto|scroll/.test(getComputedStyle(list).overflowY)) list = list.parentElement;
  if (!list) return;
  const from = box.getBoundingClientRect();
  const to = list.getBoundingClientRect();
  if (from.top < to.top || from.bottom > to.bottom) list.scrollTop += from.top - to.top - 8;
}

export function PortAssistant({ api, info, onChanged, onClose }: AssistantProps) {
  const [routerId, setRouterId] = useState(info.routers[0].id);
  // The answer of "allow" arrives with the next info; until then this counts.
  const [allowedNow, setAllowedNow] = useState(false);
  const found = info.routers.find(r => r.id === routerId) ?? info.routers[0];
  const [startedAllowed, setStartedAllowed] = useState(found.allowed);
  const router = { ...found, allowed: startedAllowed };
  const [step, setStep] = useState<Step>(found.allowed ? 'service' : 'allow');
  const [service, setService] = useState<Service | null>(null);
  const [moreTiles, setMoreTiles] = useState(false);
  const [name, setName] = useState('');
  const [ports, setPorts] = useState('');
  const [protocols, setProtocols] = useState<'tcp' | 'udp' | 'both'>('tcp');
  const [ip, setIp] = useState('');
  const [manual, setManual] = useState(false);
  const [search, setSearch] = useState('');
  const [hours, setHours] = useState<number | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [check, setCheck] = useState<CheckResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [vpnMissing, setVpnMissing] = useState(false);
  const alive = useRef(true);
  const heading = useRef<HTMLHeadingElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const id = useId();

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);
  // Every page starts at its question, also for a screen reader and on a small phone.
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
    if (box.current) showTop(box.current);
  }, [step]);

  const steps = stepsFor(router, service);
  const at = steps.indexOf(step);
  const go = (to: Step) => { setError(null); setStep(to); };
  const back = () => go(steps[at - 1]);
  const next = (chosen: Service | null = service) => {
    const way = stepsFor(router, chosen);
    go(way[way.indexOf(step) + 1]);
  };

  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      if (alive.current) setError(editErrorText(err));
    } finally {
      if (alive.current) setBusy(false);
    }
  };

  const look = (wish: Draft) => {
    setDraft(wish);
    setCheck(null);
    void run(async () => {
      const result = await api.check(router.id, wish);
      if (alive.current) setCheck(result);
    });
  };

  const choose = (s: Service) => {
    setService(s);
    setName(s.name);
    setHours(s.why ? 4 : null);
    setManual(false);
    setSearch('');
    setVpnMissing(false);
    setIp(s.id === 'home_assistant' ? info.home_assistant.ip ?? '' : '');
    next(s);
  };

  const wish = (): Draft | null => {
    if (!service) return null;
    const kinds: Protocol[] = protocols === 'both' ? ['tcp', 'udp'] : [protocols];
    const parts = service.id === 'other' ? parsePorts(ports, kinds) : service.parts;
    return parts && { name: name.trim(), ip: ip.trim(), parts };
  };

  const devices = devicesFor(info);
  const chosenDevice = devices.find(d => d.ip === ip);
  const target = chosenDevice?.label ?? `Gerät ${ip}`;
  // "Home Assistant auf Home Assistant" says nothing
  const where = service?.id === 'home_assistant' && chosenDevice?.isHa ? null : <> auf <strong>{target}</strong></>;
  const list = check ? findings(check, service) : [];
  const blocked = check !== null && check.conflicts.length > 0;

  const create = () => run(async () => {
    if (!draft) return;
    await api.create(router.id, draft, hours);
    onChanged();
    if (alive.current) go('done');
  });

  const title: Record<Step, string> = {
    allow: 'Darf das Panel Zugänge anlegen?',
    service: 'Was möchtest du von unterwegs erreichen?',
    ports: 'Welcher Port steht in der Anleitung?',
    safe: 'Es gibt einen sicheren Weg',
    device: service?.ask ?? '',
    time: 'Wie lange soll der Zugang offen sein?',
    check: 'Stimmt alles?',
    done: 'Fertig, der Zugang ist offen',
  };

  const filtered = search ? devices.filter(d => `${d.label} ${d.ip}`.toLowerCase().includes(search.toLowerCase())) : devices;
  const tiles = servicesFor(info);
  const shownTiles = moreTiles ? tiles : [...tiles.slice(0, FIRST_TILES), tiles[tiles.length - 1]];
  const address = draft && outsideAddress(draft, service, router, check);
  const portsBad = ports.trim() !== '' && parsePorts(ports, ['tcp']) === null;

  return (
    <div className="assist" ref={box} role="group" aria-labelledby={`${id}-title`}>
      {step !== 'done' && <div className="assist-count">{service ? `Schritt ${at + 1} von ${steps.length - 1}` : `Schritt ${at + 1}`}</div>}
      <h3 id={`${id}-title`} ref={heading} tabIndex={-1}>{step === 'done' && '✓ '}{title[step]}</h3>

      {step === 'allow' && (
        <>
          <p>
            Bisher zeigt das Panel nur, was offen ist. Mit deinem Ja darf es auf {router.name} Zugänge anlegen, ändern, ausschalten und löschen.
            Es fragt vor jeder Änderung.
          </p>
          <p className="simple-note">Du kannst das in den Optionen des Routers wieder ausschalten: „Portfreigaben schalten, anlegen und löschen“.</p>
          <div className="assist-buttons">
            <button
              type="button" className="simple-link assist-main" disabled={busy}
              onClick={() => void run(async () => { await api.allow(router.id); onChanged(); if (alive.current) { setAllowedNow(true); next(); } })}
            >
              {busy ? 'Einen Moment, bis zu einer Minute …' : 'Ja, erlauben'}
            </button>
          </div>
        </>
      )}

      {step === 'service' && (
        <>
          {info.routers.length > 1 && (
            <label className="assist-field">
              Router mit dem Internet-Anschluss
              <select
                value={routerId}
                onChange={e => {
                  const r = info.routers.find(x => x.id === e.target.value)!;
                  setRouterId(r.id); setStartedAllowed(r.allowed); setAllowedNow(false); go(r.allowed ? 'service' : 'allow');
                }}
              >
                {info.routers.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}
              </select>
            </label>
          )}
          <p>Die passenden Ports trägt das Panel selbst ein.</p>
          <div className="assist-tiles">
            {shownTiles.map(s => (
              <button key={s.id} type="button" className={`assist-tile${service?.id === s.id ? ' assist-tile--on' : ''}`} onClick={() => choose(s)}>
                <span className="assist-tile__title">{s.title}</span>
                <span className="assist-tile__hint">{s.hint}</span>
              </button>
            ))}
          </div>
          {!moreTiles && <button type="button" className="simple-link" onClick={() => setMoreTiles(true)}>Mehr anzeigen</button>}
        </>
      )}

      {step === 'ports' && (
        <form className="assist-form" onSubmit={e => { e.preventDefault(); if (name.trim() && parsePorts(ports, ['tcp'])) next(); }}>
          <label className="assist-field">
            Wofür ist der Zugang?
            <input type="text" value={name} maxLength={40} required placeholder="Zum Beispiel: Wetterstation" onChange={e => setName(e.target.value)} />
          </label>
          <label className="assist-field">
            Port
            <input type="text" inputMode="text" value={ports} required placeholder="8080" aria-invalid={portsBad} onChange={e => setPorts(e.target.value)} />
            <span className="assist-help">Mehrere mit Komma, einen Bereich so: 5000-5010</span>
          </label>
          {portsBad && <div className="guest-error" role="alert">Das sind keine gültigen Ports. Erlaubt sind Zahlen von 1 bis 65535.</div>}
          <fieldset className="assist-field">
            <legend>Steht dort TCP oder UDP?</legend>
            {([['tcp', 'TCP, oder es steht nichts dabei'], ['udp', 'UDP'], ['both', 'Beides']] as const).map(([value, label]) => (
              <label key={value} className="assist-radio"><input type="radio" name={`${id}-proto`} checked={protocols === value} onChange={() => setProtocols(value)} />{label}</label>
            ))}
          </fieldset>
          <button type="submit" className="simple-link assist-main">Weiter</button>
        </form>
      )}

      {step === 'safe' && service && (
        <>
          <p>{service.why}</p>
          {service.id === 'home_assistant' && info.home_assistant.cloud ? (
            <p>
              <strong>Du brauchst hier keinen Zugang zu öffnen.</strong> Home Assistant Cloud ist bei dir schon eingerichtet und führt sicher zu dir
              nach Hause. Die Adresse steht in Home Assistant unter „Einstellungen“ → „Home Assistant Cloud“.
            </p>
          ) : (
            <p>
              <strong>Besser ist ein VPN.</strong> Dein Handy ist dann unterwegs so verbunden, als wärst du zu Hause, und Fremde sehen nichts davon.
              {router.vpn ? ' Dein Router hat schon eines. Ein neues Handy holst du mit einem QR-Code hinein.' : ' Dafür muss auf dem Router einmal WireGuard eingerichtet werden.'}
              {service.id === 'home_assistant' && ' Ohne eigene Technik geht es auch über Home Assistant Cloud.'}
            </p>
          )}
          {vpnMissing && <div className="simple-note" role="status">Das VPN findest du in der Ansicht „Einfach“ bei „VPN“ und in „Experte“ im Bereich „VPN“.</div>}
          <div className="assist-buttons">
            {service.id === 'home_assistant' && info.home_assistant.cloud
              ? <button type="button" className="simple-link assist-main" onClick={onClose}>Gut, ich öffne nichts</button>
              : router.vpn && (
                <button type="button" className="simple-link assist-main" onClick={() => (showVpn(box.current) ? onClose() : setVpnMissing(true))}>Sicheren Weg nehmen (VPN)</button>
              )}
            <button type="button" className="simple-link" onClick={() => next()}>Trotzdem einen Zugang öffnen</button>
          </div>
        </>
      )}

      {step === 'device' && (
        <form className="assist-form" onSubmit={e => { e.preventDefault(); if (ip.trim()) next(); }}>
          {!manual && (
            <>
              {devices.length > SEARCH_FROM && (
                <label className="assist-field">
                  Gerät suchen
                  <input type="search" value={search} placeholder="Name oder Adresse" onChange={e => setSearch(e.target.value)} />
                </label>
              )}
              <div className="assist-devices" role="radiogroup" aria-label="Gerät">
                {filtered.map(d => (
                  <label key={d.ip} className="assist-radio">
                    <input type="radio" name={`${id}-device`} checked={ip === d.ip} onChange={() => setIp(d.ip)} />
                    <span>{d.label}<span className="assist-help">{d.ip}</span></span>
                  </label>
                ))}
                {filtered.length === 0 && <div className="simple-note">Kein Gerät gefunden. Ist es eingeschaltet?</div>}
              </div>
              <button type="button" className="simple-link" onClick={() => { setManual(true); setIp(''); }}>Mein Gerät ist nicht dabei</button>
            </>
          )}
          {manual && (
            <>
              <label className="assist-field">
                IP-Adresse des Geräts
                <input type="text" inputMode="decimal" value={ip} required placeholder="192.168.1.20" onChange={e => setIp(e.target.value)} />
                <span className="assist-help">Sie steht am Gerät selbst, meist unter „Netzwerk“.</span>
              </label>
              <button type="button" className="simple-link" onClick={() => { setManual(false); setIp(''); }}>Doch aus der Liste wählen</button>
            </>
          )}
          <button type="submit" className="simple-link assist-main" disabled={!ip.trim()}>Weiter</button>
        </form>
      )}

      {step === 'time' && (
        <form className="assist-form" onSubmit={e => { e.preventDefault(); const w = wish(); if (w) { next(); look(w); } }}>
          <div role="radiogroup" aria-label="Dauer">
            {TIMES.map(t => (
              <label key={t.label} className="assist-radio">
                <input type="radio" name={`${id}-time`} checked={hours === t.hours} onChange={() => setHours(t.hours)} />
                <span>{t.label}{service?.why && t.hours === 4 && ' (empfohlen)'}<span className="assist-help">{t.hint}</span></span>
              </label>
            ))}
          </div>
          <button type="submit" className="simple-link assist-main">Weiter</button>
        </form>
      )}

      {step === 'check' && draft && (
        <>
          <p className="assist-sum">
            <strong>{draft.name}</strong>{where} wird {timeText(hours)} aus dem Internet erreichbar.
          </p>
          <div className="simple-note">Port außen: {partsText(draft.parts)}</div>
          {busy && !check && <div className="simple-note" role="status">Der Router wird gefragt …</div>}
          {check && (
            <ul className="assist-findings">
              {list.map(f => <li key={f.text} className={`assist-finding assist-finding--${f.tone}`}><span aria-hidden="true">{SIGN[f.tone]}</span>{f.text}</li>)}
            </ul>
          )}
          {blocked && (
            check?.free_port && service?.movable ? (
              <div className="assist-buttons">
                <button type="button" className="simple-link assist-main" disabled={busy} onClick={() => look(movedTo(draft, check.free_port!))}>Stattdessen Port {check.free_port} nehmen</button>
              </div>
            ) : <p>Lösche oder ändere zuerst den Eintrag, der den Port benutzt. Du findest ihn unten in der Liste.</p>
          )}
          <div className="assist-buttons">
            {check && !blocked && (
              <button type="button" className="simple-link assist-main" disabled={busy} onClick={() => void create()}>{busy ? 'Wird eingerichtet …' : 'Ja, Zugang öffnen'}</button>
            )}
            {!check && !busy && <button type="button" className="simple-link assist-main" onClick={() => look(draft)}>Noch einmal versuchen</button>}
          </div>
        </>
      )}

      {step === 'done' && draft && (
        <>
          <p className="assist-sum"><strong>{draft.name}</strong>{where} ist jetzt {timeText(hours)} offen.</p>
          {check?.fixed_address.state === 'changes' && !blocked && chosenDevice?.mac && <FixedAddress mac={chosenDevice.mac} />}
          {check?.upstream === 'router' && <UpstreamSteps draft={draft} wanIp={check.wan_ip} />}
          <div className="assist-box">
            <h4>{service?.console ? 'Zum Schluss' : 'So kommst du hinein'}</h4>
            {!service?.console && (address
              ? <p>Adresse von unterwegs: <strong className="assist-address">{address}</strong></p>
              : <p>Adresse von unterwegs: die Internet-Adresse deines Anschlusses{service?.scheme && `, dahinter „:${draft.parts[0].outside}“`}. Leichter zu merken ist ein fester Name (DynDNS).</p>)}
            {!service?.console && <p>Zum Testen am Handy das WLAN ausschalten. Zu Hause klappt diese Adresse nicht immer.</p>}
            {service?.after && <p>{service.after}</p>}
          </div>
          <p className="simple-note">
            {hours === null ? 'Brauchst du den Zugang nicht mehr, lösche ihn unten in der Liste.' : 'Danach schaltet Home Assistant den Zugang von selbst aus. Er bleibt in der Liste und lässt sich wieder einschalten.'}
          </p>
          <div className="assist-buttons"><button type="button" className="simple-link assist-main" onClick={onClose}>Fertig</button></div>
        </>
      )}

      {error && <div className="guest-error" role="alert">{error}</div>}
      {step !== 'done' && (
        <div className="assist-foot">
          {at > 0 && !(steps[at - 1] === 'allow' && allowedNow) && <button type="button" className="simple-link" disabled={busy && step === 'check' && check !== null} onClick={back}>Zurück</button>}
          <button type="button" className="simple-link" disabled={busy && step === 'check' && check !== null} onClick={onClose}>Abbrechen</button>
        </div>
      )}
    </div>
  );
}
