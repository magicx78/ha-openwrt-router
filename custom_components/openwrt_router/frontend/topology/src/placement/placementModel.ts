/** placementModel.ts — plain words for the walk with a phone (docs/router-placement.md). */

import { clientDisplayName, macTail } from '../utils/clientName';
import type { Tone } from '../simple/simpleModel';
import { numberText } from './tempo';
import type { Found, Overview, PlacementAdvice, Quality, Room, Sample, WalkDevice } from './placementApi';

/** The same three words as in the device list of "Einfach". */
export const QUALITY_WORD: Record<Quality, string> = {
  good: 'gut', fair: 'mittel', poor: 'schwach', unknown: 'unbekannt',
};

export const QUALITY_MEANING: Record<Quality, string> = {
  good: 'Reicht für alles, auch für Videoanrufe und Filme.',
  fair: 'Reicht für die meisten Dinge. Große Downloads dauern länger.',
  poor: 'Hier kann es stocken oder abbrechen.',
  unknown: '',
};

export const QUALITY_TONE: Record<Quality, Tone> = { good: 'ok', fair: 'ok', poor: 'warn', unknown: 'unknown' };

const BAND: Record<string, string> = { '2.4g': '2,4 GHz', '5g': '5 GHz', '6g': '6 GHz' };
export const bandText = (band: string | null | undefined): string => (band && BAND[band]) || 'Band unbekannt';

/** "Bad", "Bad und Keller", "Bad, Flur und Keller". */
export function joinNames(names: string[]): string {
  if (names.length < 2) return names[0] ?? '';
  return `${names.slice(0, -1).join(', ')} und ${names[names.length - 1]}`;
}

/** "Empfang gut"; a room without steady Wi-Fi says that instead. */
export const receptionText = (room: Pick<Room, 'quality' | 'lost'>): string =>
  room.lost ? 'Kein stabiles WLAN' : `Empfang ${QUALITY_WORD[room.quality]}`;

/** "210 Mbit/s · 4 ms": what was timed there, nothing when it was not. */
export function tempoText(room: Pick<Room, 'speed_mbps' | 'ping_ms'>): string {
  return [
    room.speed_mbps == null ? '' : `${numberText(room.speed_mbps)} Mbit/s`,
    room.ping_ms == null ? '' : `${numberText(room.ping_ms)} ms`,
  ].filter(Boolean).join(' · ');
}

const CHANGE = { better: 'Besser als vorher', same: 'Etwa wie vorher', worse: 'Schlechter als vorher' } as const;

export interface ChangeText { tone: Tone; title: string; from: string }

/** Before and after, once a room was measured again. */
export function changeText(room: Room, expert: boolean): ChangeText | null {
  const old = room.before;
  if (!old || !room.change) return null;
  const when = new Date(old.at * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  const facts = [receptionText(old), old.router, expert && !old.lost ? `${old.signal} dBm` : '', tempoText(old)].filter(Boolean).join(' · ');
  return { tone: room.change === 'better' ? 'ok' : room.change === 'worse' ? 'warn' : 'unknown', title: CHANGE[room.change], from: `Vorher (${when}): ${facts}` };
}

/** How fast router and phone may talk to each other; empty when the router does not say. */
export function linkText(sample: Sample): string {
  const { down_mbps: down, up_mbps: up } = sample;
  if (down == null && up == null) return '';
  if (down == null) return `Verbindung Handy – Router: ${up} Mbit/s zum Router`;
  if (up == null) return `Verbindung Handy – Router: ${down} Mbit/s zum Handy`;
  return `Verbindung Handy – Router: ${down} Mbit/s zum Handy, ${up} Mbit/s zurück`;
}

export interface Head { tone: Tone; title: string; sub: string }

/** The one sentence of the card. It only asks for attention when there is something to do. */
export function placementHead(data: Overview): Head {
  const { rooms, advice } = data;
  if (rooms.length === 0) {
    return { tone: 'unknown', title: 'Noch nicht gemessen', sub: 'Geh mit dem Handy durchs Haus und sieh, wo der Empfang schwach ist.' };
  }
  const place = advice.filter(a => a.kind !== 'recheck');
  if (place.length > 0) {
    const count = place.reduce((sum, a) => sum + a.rooms.length, 0);
    return {
      tone: 'warn',
      title: count === 1 ? 'Schwacher Empfang in 1 Raum' : `Schwacher Empfang in ${count} Räumen`,
      sub: 'Ein weiterer Router kann helfen. Unten steht, wo.',
    };
  }
  if (advice.length > 0) {
    return { tone: 'unknown', title: 'Bitte noch einmal messen', sub: 'Vielleicht hing dein Handy nur am falschen Router.' };
  }
  return {
    tone: 'ok',
    title: rooms.length === 1 ? 'Empfang reicht im gemessenen Raum' : `Empfang reicht in allen ${rooms.length} gemessenen Räumen`,
    sub: 'Dort brauchst du keinen weiteren Router.',
  };
}

export interface AdviceText { title: string; text: string }

export function adviceText(advice: PlacementAdvice, rooms: Room[]): AdviceText {
  const byId = new Map(rooms.map(r => [r.id, r]));
  const names = joinNames(advice.rooms.map(id => byId.get(id)?.name ?? '').filter(Boolean));
  if (advice.kind === 'recheck') {
    const better = byId.get(advice.rooms[0])?.better;
    return {
      title: `Noch einmal messen: ${names}`,
      text: better && advice.rooms.length === 1
        ? `Dein Handy hing noch an einem anderen Router, obwohl „${better}“ es besser hört. Schalte dort das WLAN am Handy kurz aus und wieder ein und miss dann neu.`
        : 'Handys bleiben oft am alten Router hängen, auch wenn ein anderer näher ist. Schalte dort das WLAN am Handy kurz aus und wieder ein und miss dann neu.',
    };
  }
  if (advice.kind === 'place_near') {
    return {
      title: `Kein stabiles WLAN: ${names}`,
      text: `Bis dorthin reicht kein Router richtig. Ein weiterer Router hilft, wenn er näher an ${names} steht, aber noch dort, wo der Empfang mindestens mittel ist. Miss dazu Stellen auf dem Weg dorthin.`,
    };
  }
  const place = advice.place ? byId.get(advice.place)?.name : undefined;
  if (place) {
    return {
      title: `Weiterer Router am besten hier: ${place}`,
      text: `Dort ist der Empfang noch gut genug, damit der neue Router selbst eine Verbindung bekommt. Er versorgt dann ${names}.`,
    };
  }
  return {
    title: `Weiterer Router: auf halbem Weg zwischen „${advice.router ?? ''}“ und ${names}`,
    text: `Stell ihn nicht direkt in den schwachen Raum, sonst hat er selbst kaum Verbindung.`,
  };
}

/** Rooms that can be next door to a weak one: everything measured with a better level. */
export function neighbours(room: Room, rooms: Room[]): Room[] {
  return rooms.filter(r => r.id !== room.id && r.signal > room.signal).sort((a, b) => b.signal - a.signal);
}

/** The line under the live level. */
export function sampleHint(sample: Sample | null): string {
  if (sample === null) return 'Wird gemessen …';
  if (sample.status === 'not_found') {
    return sample.unreadable
      ? 'Kein Router sieht dieses Gerät im WLAN, und mindestens ein Router antwortet nicht.'
      : 'Kein Router sieht dieses Gerät im WLAN. Schalte am Handy WLAN ein und die mobilen Daten aus.';
  }
  if (sample.status === 'stale') return 'Der Router hört gerade nichts Neues vom Handy. Lass diese Seite offen und den Bildschirm an.';
  return QUALITY_MEANING[sample.quality ?? 'unknown'];
}

/** What the walk has kept so far: the live level alone is not kept, and that must be plain. */
export function keptText(kept: string[], rooms: Room[], walking: boolean): string {
  const last = kept[kept.length - 1];
  if (last === undefined) {
    return walking
      ? 'Noch nichts gespeichert. Trag unten den Raum ein und tippe auf „Raum messen und speichern“.'
      : 'Bei diesem Rundgang wurde kein Raum gespeichert. Starte ihn noch einmal und tippe in jedem Raum auf „Raum messen und speichern“.';
  }
  if (!walking) return kept.length === 1 ? 'Rundgang beendet. 1 Raum gemessen.' : `Rundgang beendet. ${kept.length} Räume gemessen.`;
  const room = rooms.find(r => r.name.toLowerCase() === last.toLowerCase());
  return `Gespeichert: ${last}, ${room ? receptionText(room) : 'gemessen'}. Geh jetzt in den nächsten Raum.`;
}

/** Weakest first. */
export const sortedRooms = (rooms: Room[]): Room[] => [...rooms].sort((a, b) => a.signal - b.signal);

export function placementError(status: number | null, reason?: 'keep'): string {
  if (reason === 'keep' && status === 409) return 'Das waren zu wenige Messwerte. Bleib kurz stehen und miss noch einmal.';
  if (status === 403) return 'Das dürfen nur Administratoren.';
  return 'Home Assistant antwortet gerade nicht. Es geht von selbst weiter, sobald die Verbindung wieder da ist.';
}

export function addressError(status: number | null): string {
  if (status === 400) return 'Das ist keine gültige Adresse. Sie sieht zum Beispiel so aus: 192.168.1.23';
  if (status === 404) return 'Diese Adresse kennt kein Router. Prüfe, ob das Handy im WLAN ist, oder trag seine WLAN-Adresse (MAC) ein.';
  return placementError(status);
}

// ── Which device is in the hand? ─────────────────────────────────────────

/** A name to recognise; without one it says so, the end of the address tells two of them apart. */
export function deviceName(d: WalkDevice): string {
  if (d.name || d.vendor || !d.private) return clientDisplayName({ mac: d.mac, haName: d.name ?? undefined, manufacturer: d.vendor ?? undefined });
  return `Gerät ohne Namen (${macTail(d.mac)})`;
}

/** Where it is, so that two "iPhone" are not the same line. */
export function deviceWhere(d: WalkDevice): string {
  const near = d.quality === 'unknown' ? '' : `, Empfang ${QUALITY_WORD[d.quality]}`;
  const since = d.joined_s === undefined ? '' : `, seit ${d.joined_s} Sekunden`;
  return `am Router ${d.router}${near}${since}`;
}

export function foundText(found: Found): string {
  if (found.devices.length > 0) return 'Diese Geräte haben sich gerade neu verbunden. Tippe auf deins:';
  return found.unreadable > 0
    ? 'Kein neu verbundenes Gerät gefunden, und mindestens ein Router antwortet nicht. Versuche es noch einmal.'
    : 'Kein neu verbundenes Gerät gefunden. Schalte das WLAN am Handy aus, warte 5 Sekunden, schalte es ein und tippe dann noch einmal.';
}
