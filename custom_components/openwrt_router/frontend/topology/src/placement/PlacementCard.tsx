/**
 * PlacementCard — walk through the home with a phone: how good is the Wi-Fi
 * in each room, and where does a further router help? Administrators only.
 * "Experte" shows the same card with levels, routers and bands.
 */

import React, { useState } from 'react';
import type { Overview, PlacementApi, Room, Sample } from './placementApi';
import {
  QUALITY_TONE, QUALITY_WORD, adviceText, bandText, neighbours, placementHead, sampleHint, sortedRooms,
} from './placementModel';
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
        <div className="simple-note">
          Verbunden mit {sample.router}{expert && ` · ${sample.signal} dBm · ${bandText(sample.band)}`}
        </div>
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
  const next = room.quality === 'poor' && room.confirmed ? neighbours(room, rooms) : [];
  return (
    <li className={`place-room simple-tone--${QUALITY_TONE[room.quality]}`}>
      <div className="place-room__line">
        <span className="simple-sign" aria-hidden="true">{SIGN[QUALITY_TONE[room.quality]]}</span>
        <span className="simple-device__text">
          <span className="simple-device__name">{room.name}</span>
          <span className="simple-device__sub">
            Empfang {QUALITY_WORD[room.quality]} · {room.router}
            {expert && ` · ${room.signal} dBm · ${bandText(room.band)}`}
          </span>
        </span>
        {onAgain && <button type="button" className="simple-link" disabled={busy} aria-label={`${room.name} noch einmal messen`} onClick={onAgain}>Neu messen</button>}
        <button type="button" className="simple-link" disabled={busy} aria-label={`${room.name} löschen`} onClick={onRemove}>Löschen</button>
      </div>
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

export function PlacementCard({ api, expert = false, initial = null }: { api: PlacementApi; expert?: boolean; initial?: Overview | null }) {
  const walk = useWalk(api, initial);
  const [name, setName] = useState('');
  const { data, sample, walking, measuring } = walk;
  if (data === null) return null;
  const head = placementHead(data);
  const busy = measuring !== null;
  const room = name.trim();
  const measured = new Set(data.rooms.map(r => r.name.toLowerCase()));
  return (
    <section className="simple-card place">
      <h2>Router richtig aufstellen</h2>
      <div className={`simple-problem simple-tone--${head.tone}`}>
        <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
        <div>
          <div className="simple-problem__title">{head.title}</div>
          <div className="simple-problem__advice">{head.sub}</div>
        </div>
      </div>

      {!walking && (
        <>
          <div className="simple-note">Öffne diese Seite auf dem Handy, mit dem du durchs Haus gehst. Es muss im WLAN sein. An den Routern wird nichts geändert.</div>
          <button type="button" className="simple-link" onClick={walk.start}>{data.rooms.length === 0 ? 'Rundgang starten' : 'Rundgang fortsetzen'}</button>
        </>
      )}

      {walking && (
        <div className="place-walk">
          <label className="place-field">
            Gerät in deiner Hand
            <select value={walk.device ?? ''} disabled={busy} onChange={e => walk.choose(e.target.value || null)}>
              <option value="">Bitte wählen</option>
              {data.devices.map(d => <option key={d.mac} value={d.mac}>{d.name ?? d.mac}</option>)}
            </select>
          </label>
          {walk.device === null
            ? <div className="simple-note">Home Assistant erkennt dein Handy hier nicht von selbst. Wähle es in der Liste aus.</div>
            : <LiveLevel sample={sample} expert={expert} />}
          {walk.device !== null && (
            <form className="place-measure" onSubmit={e => { e.preventDefault(); if (room && !busy) { walk.measure(room); setName(''); } }}>
              <label className="place-field">
                In welchem Raum bist du?
                <input type="text" list="place-rooms" maxLength={40} value={name} disabled={busy} placeholder="zum Beispiel Bad" onChange={e => setName(e.target.value)} />
              </label>
              <datalist id="place-rooms">
                {data.areas.filter(a => !measured.has(a.toLowerCase())).map(a => <option key={a} value={a} />)}
              </datalist>
              <button type="submit" className="simple-link" disabled={busy || !room}>Hier messen</button>
            </form>
          )}
          {busy && (
            <div className="place-progress" role="status">
              {`${measuring} wird gemessen. Bleib kurz stehen: ${Math.min(sample?.samples ?? 0, sample?.needed ?? 6)} von ${sample?.needed ?? 6}`}
            </div>
          )}
          <button type="button" className="simple-link" onClick={walk.stop}>Rundgang beenden</button>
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
