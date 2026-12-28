/** placementModel.ts — plain words for the walk with a phone (docs/router-placement.md). */

import type { Tone } from '../simple/simpleModel';
import type { Overview, PlacementAdvice, Quality, Room, Sample } from './placementApi';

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

/** Weakest first. */
export const sortedRooms = (rooms: Room[]): Room[] => [...rooms].sort((a, b) => a.signal - b.signal);

export function placementError(status: number | null, reason?: 'keep'): string {
  if (reason === 'keep' && status === 409) return 'Das waren zu wenige Messwerte. Bleib kurz stehen und miss noch einmal.';
  if (status === 403) return 'Das dürfen nur Administratoren.';
  return 'Home Assistant antwortet gerade nicht. Es geht von selbst weiter, sobald die Verbindung wieder da ist.';
}
