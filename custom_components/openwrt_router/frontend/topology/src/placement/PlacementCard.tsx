/**
 * PlacementCard — walk through the home with a phone: how good is the Wi-Fi
 * in each room, and where does a further router help? Administrators only.
 * "Experte" shows the same card with levels, routers and bands.
 */

import React, { useRef, useState } from 'react';
import type { Found, Overview, PlacementApi, Room, Sample, WalkDevice } from './placementApi';
import {
  QUALITY_TONE, QUALITY_WORD, adviceText, bandText, changeText, deviceName, deviceWhere, foundText, joinNames, keptText, linkText, neighbours, receptionText, placementHead, sampleHint, sortedRooms, tempoText,
} from './placementModel';
import { TempoPanel } from './TempoPanel';
import { tempoSince, type TempoPoint } from './tempo';
import { useTempo } from './useTempo';
import { useWalk } from './useWalk';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;

export function LiveLevel({ sample, expert }: { sample: Sample | null; expert: boolean }) {
  const known = sample?.status === 'ok' && sample.signal !== undefined;
  const quality = known ? sample.quality ?? 'unknown' : 'unknown';
  // -90 dBm is empty, -40 dBm is full.
  const width = known ? Math.max(4, Math.min(100, ((sample.signal ?? -90) + 90) * 2)) : 0;
  return (
    <div className={`place-live place-live--${quality}`} role="status">
      <div className="place-live__word">{known ? `Empfang ${QUALITY_WORD[quality]}` : 'Kein aktueller Messwert'}</div>
      <div className="place-live__bar" aria-hidden="true"><span style={{ width: `${width}%` }} /></div>
      <div className="simple-note">{sampleHint(sample)}</div>
      {known && (
        <div className="place-live__facts">
          <div>Verbunden mit {sample.router}{expert && ` · ${sample.signal} dBm · ${bandText(sample.band)}`}</div>
          {sample.ssid && <div>{`WLAN: ${sample.ssid}`}</div>}
          {linkText(sample) && <div>{linkText(sample)}</div>}
        </div>
      )}
    </div>
  );
}

function DeviceButtons({ devices, onChoose }: { devices: WalkDevice[]; onChoose: (mac: string) => void }) {
  return (
    <ul className="simple-list place-devices">
      {devices.map(d => (
        <li key={d.mac}>
          <button type="button" className="place-device" onClick={() => onChoose(d.mac)}>
            <span className="simple-device__name">{deviceName(d)}</span>
            <span className="simple-device__sub">{deviceWhere(d)}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

/** The phone by hand: its own settings show the address. */
export function AddressForm({ onEnter }: { onEnter: (address: string) => Promise<string | null> }) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const typed = text.trim();
  const send = async () => {
    setBusy(true);
    const failed = await onEnter(typed);
    // Without an error the picker is gone by now.
    setError(failed);
    setBusy(false);
  };
  return (
    <details className="place-others">
      <summary>Handy nicht dabei? Von Hand eintragen</summary>
      <div className="simple-note">Die Adresse steht am Handy. iPhone und iPad: Einstellungen, WLAN, das „i“ neben deinem WLAN, dort „IP-Adresse“. Android: Einstellungen, WLAN, dein WLAN antippen, dort „IP-Adresse“.</div>
      <form onSubmit={e => { e.preventDefault(); if (typed && !busy) void send(); }}>
        <label className="place-field">
          IP-Adresse oder WLAN-Adresse (MAC)
          <input type="text" autoComplete="off" autoCapitalize="off" spellCheck={false} maxLength={45} value={text} disabled={busy} placeholder="192.168.1.23" onChange={e => { setText(e.target.value); setError(null); }} />
        </label>
        {error && <div className="guest-error" role="status">{error}</div>}
        <button type="submit" className="simple-link btn-go" disabled={busy || !typed}>Dieses Handy nehmen</button>
      </form>
    </details>
  );
}

/** "Which device is in your hand?" without a single MAC address to know. */
export function DevicePicker({ devices, found, finding, onFind, onChoose, onEnter }: {
  devices: WalkDevice[];
  found: Found | null;
  finding: boolean;
  onFind: () => void;
  onChoose: (mac: string) => void;
  onEnter: (address: string) => Promise<string | null>;
}) {
  const phones = devices.filter(d => d.group !== 'other');
  const others = devices.filter(d => d.group === 'other');
  return (
    <div className="place-pick">
      <h3>Welches Gerät hast du in der Hand?</h3>
      {phones.length > 0
        ? <DeviceButtons devices={phones} onChoose={onChoose} />
        : <div className="simple-note">Gerade ist kein Handy oder Tablet im WLAN zu erkennen.</div>}
      <h3>Nicht sicher? So findest du dein Handy</h3>
      <ol className="place-steps">
        <li>Schalte am Handy das WLAN aus und nach 5 Sekunden wieder ein.</li>
        <li>Komm auf diese Seite zurück und tippe auf „Mein Handy suchen“.</li>
      </ol>
      <button type="button" className="simple-link btn-go" disabled={finding} onClick={onFind}>{finding ? 'Wird gesucht …' : 'Mein Handy suchen'}</button>
      {found && (
        <div className="place-found" role="status">
          <div className="simple-note">{foundText(found)}</div>
          {found.devices.length > 0 && <DeviceButtons devices={found.devices} onChoose={onChoose} />}
        </div>
      )}
      <AddressForm onEnter={onEnter} />
      {others.length > 0 && (
        <details className="place-others">
          <summary>Alle anderen Geräte im WLAN ({others.length})</summary>
          <DeviceButtons devices={others} onChoose={onChoose} />
        </details>
      )}
    </div>
  );
}

export function RoomRow({ room, rooms, expert, busy, onNear, onAgain, onRemove }: {
  room: Room;
  rooms: Room[];
  expert: boolean;
  busy: boolean;
  onNear: (near: string | null) => void;
  /** Only while a walk runs. */
  onAgain?: () => void;
  onRemove: () => void;
}) {
  const change = changeText(room, expert);
  const next = room.quality === 'poor' && room.confirmed ? neighbours(room, rooms) : [];
  return (
    <li className={`place-room simple-tone--${QUALITY_TONE[room.quality]}`}>
      <div className="place-room__line">
        <span className="simple-sign" aria-hidden="true">{SIGN[QUALITY_TONE[room.quality]]}</span>
        <span className="simple-device__text">
          <span className="simple-device__name">{room.name}</span>
          <span className="simple-device__sub">
            {receptionText(room)}{room.router && ` · ${room.router}`}
            {expert && !room.lost && ` · ${room.signal} dBm · ${bandText(room.band)}`}
          </span>
          {tempoText(room) && <span className="simple-device__sub">{tempoText(room)}</span>}
        </span>
        {onAgain && <button type="button" className="simple-link" disabled={busy} aria-label={`${room.name} noch einmal messen`} onClick={onAgain}>Neu messen</button>}
        <button type="button" className="simple-link" disabled={busy} aria-label={`${room.name} löschen`} onClick={onRemove}>Löschen</button>
      </div>
      {change && (
        <div className={`place-change place-change--${room.change}`}>
          <div className="place-change__title">{change.title}</div>
          <div>{change.from}</div>
        </div>
      )}
      {next.length > 0 && (
        <label className="place-field">
          Welcher gemessene Raum liegt direkt daneben?
          <select value={room.near ?? ''} disabled={busy} onChange={e => onNear(e.target.value || null)}>
            <option value="">Weiß ich nicht</option>
            {next.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>
        </label>
      )}
    </li>
  );
}

export function AdviceList({ data }: { data: Overview }) {
  if (data.advice.length === 0) return null;
  const places = data.advice.some(a => a.kind !== 'recheck');
  return (
    <div className="place-advice">
      <h3>Das hilft</h3>
      <ul className="simple-list">
        {data.advice.map(a => {
          const { title, text } = adviceText(a, data.rooms);
          return (
            <li key={`${a.kind} ${a.rooms.join(' ')}`} className="place-advice__item">
              <div className="simple-problem__title">{title}</div>
              <div className="simple-problem__advice">{text}</div>
            </li>
          );
        })}
      </ul>
      {places && (
        <div className="simple-note">
          Hast du schon einen Router in der Nähe, stell zuerst ihn um: höher, frei und nicht hinter Metall. Das kostet nichts.
          Liegt im schwachen Raum ein Netzwerkkabel, kann der neue Router direkt dort stehen. Der Platz ist eine Schätzung: Miss danach noch einmal.
        </div>
      )}
    </div>
  );
}

export function KeptLine({ kept, rooms, walking }: { kept: string[]; rooms: Room[]; walking: boolean }) {
  return <div className={`place-kept${kept.length === 0 ? ' place-kept--none' : ''}`} role="status">{keptText(kept, rooms, walking)}</div>;
}

export function PlacementCard({ api, expert = false, initial = null }: { api: PlacementApi; expert?: boolean; initial?: Overview | null }) {
  const latest = useRef<TempoPoint[]>([]);
  const walk = useWalk(api, initial, since => (latest.current.length > 0 ? tempoSince(latest.current, since) : undefined));
  const [name, setName] = useState('');
  const { data, sample, walking, measuring } = walk;
  const heard = sample?.status === 'ok';
  const tempo = useTempo(api, walking && walk.device !== null, heard, latest);
  if (data === null) return null;
  const head = placementHead(data);
  const busy = measuring !== null;
  const room = name.trim();
  const chosen = data.devices.find(d => d.mac === walk.device);
  // The same room twice is one room.
  const kept = walk.kept && walk.kept.filter((n, i, all) => all.slice(i + 1).every(m => m.toLowerCase() !== n.toLowerCase()));
  const measured = new Set(data.rooms.map(r => r.name.toLowerCase()));
  return (
    <section className="simple-card place">
      <h2 className="view-title">Router richtig aufstellen</h2>
      <div className={`simple-problem simple-tone--${head.tone}`}>
        <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
        <div>
          <div className="simple-problem__title">{head.title}</div>
          <div className="simple-problem__advice">{head.sub}</div>
        </div>
      </div>

      {!walking && (
        <>
          {kept && <KeptLine kept={kept} rooms={data.rooms} walking={false} />}
          <div className="simple-note">Öffne diese Seite auf dem Handy, mit dem du durchs Haus gehst. Es muss im WLAN sein. An den Routern wird nichts geändert.</div>
          <button type="button" className="simple-link btn-go" onClick={walk.start}>{data.rooms.length === 0 ? 'Rundgang starten' : 'Rundgang fortsetzen'}</button>
        </>
      )}

      {walking && (
        <div className="place-walk">
          {walk.device === null
            ? <DevicePicker devices={data.devices} found={walk.found} finding={walk.finding} onFind={walk.find} onChoose={walk.choose} onEnter={walk.enter} />
            : (
              <>
                <div className="place-chosen">
                  <span>Gerät in deiner Hand: <strong>{chosen ? deviceName(chosen) : 'dein Handy'}</strong></span>
                  <button type="button" className="simple-link" disabled={busy} onClick={walk.forget}>Anderes Gerät</button>
                </div>
                <LiveLevel sample={sample} expert={expert} />
                {!busy && walk.pending.length === 0 && <KeptLine kept={kept ?? []} rooms={data.rooms} walking />}
              </>
            )}
          {walk.device !== null && (
            <form className="place-measure" onSubmit={e => { e.preventDefault(); if (room && !busy) { walk.measure(room); setName(''); } }}>
              <label className="place-field">
                In welchem Raum bist du?
                <input type="text" list="place-rooms" maxLength={40} value={name} disabled={busy} placeholder="zum Beispiel Bad" onChange={e => setName(e.target.value)} />
              </label>
              <datalist id="place-rooms">
                {data.areas.filter(a => !measured.has(a.toLowerCase())).map(a => <option key={a} value={a} />)}
              </datalist>
              <button type="submit" className="simple-link btn-go" disabled={busy || !room}>Raum messen und speichern</button>
            </form>
          )}
          {busy && (
            <div className="place-progress" role="status">
              {`${measuring} wird gemessen. Bleib kurz stehen: ${Math.min(sample?.samples ?? 0, sample?.needed ?? 6)} von ${sample?.needed ?? 6}`}
              {walk.slow && <div className="simple-note">Das dauert länger als sonst. Lass den Bildschirm an und bleib am selben Platz: Klappt es nicht, speichert die Karte gleich, dass hier kein stabiles WLAN ist.</div>}
            </div>
          )}
          {walk.device !== null && <TempoPanel points={tempo.points} on={tempo.on} ready={heard} onToggle={tempo.toggle} />}
          <button type="button" className="simple-link" onClick={walk.stop}>Rundgang beenden</button>
        </div>
      )}

      {walk.pending.length > 0 && (
        <div className="place-kept place-kept--none" role="status">
          {`${joinNames(walk.pending)}: kein stabiles WLAN. Auch das ist ein Ergebnis. Geh weiter, es wird gespeichert, sobald dein Gerät wieder verbunden ist.`}
        </div>
      )}

      {walk.error && <div className="guest-error" role="status">{walk.error}</div>}

      <AdviceList data={data} />

      {data.rooms.length > 0 && (
        <>
          <h3>Gemessene Räume</h3>
          <ul className="simple-list">
            {sortedRooms(data.rooms).map(r => (
              <RoomRow
                key={r.id}
                room={r}
                rooms={data.rooms}
                expert={expert}
                busy={busy}
                onNear={near => void walk.near(r.id, near)}
                onAgain={walking && walk.device !== null ? () => walk.measure(r.name) : undefined}
                onRemove={() => void walk.remove(r.id)}
              />
            ))}
          </ul>
          {data.rooms.length > 1 && <button type="button" className="simple-link" disabled={busy} onClick={() => void walk.remove(null)}>Alle Räume löschen</button>}
        </>
      )}
      {expert && (
        <div className="simple-note">
          Gemessen wird, wie der Router das Handy hört, nicht umgekehrt: Median aus mindestens 6 Werten, keiner älter als 2 Sekunden. Gut ab -65 dBm, mittel ab -75 dBm. Die Anzeige am Handy kann davon einige dB abweichen.
        </div>
      )}
    </section>
  );
}
